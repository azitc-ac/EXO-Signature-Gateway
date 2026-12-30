"""
S/MIME certificate store — per-user cert + private key management.

Storage layout (new):
    /app/data/smime/{email}/certs/{slot_id}/cert.pem
    /app/data/smime/{email}/certs/{slot_id}/key.pem
    /app/data/smime/{email}/default           ← active slot_id

Legacy layout (auto-migrated on first access):
    /app/data/smime/{email}/cert.pem
    /app/data/smime/{email}/key.pem
"""

import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

import ausgang
import pfade
import secure_io

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.serialization import (
    Encoding, NoEncryption, PrivateFormat, pkcs12, BestAvailableEncryption,
    load_pem_private_key,
)

import config

log = logging.getLogger(__name__)
SMIME_DIR = Path(config.DATA_DIR) / "smime"
RECIPIENT_DIR = Path(config.DATA_DIR) / "smime" / "recipients"


def _adressordner(basis: Path, email: str, schreiben: bool) -> Path:
    """Ordner einer Adresse. Adressen kommen auch aus fremder Post und aus Formularen: Eine, die keinen einzelnen
    Ordnernamen ergibt, hat hier nichts. Beim Lesen heißt das „kein Zertifikat“ (die Zustellung läuft weiter), beim
    Schreiben ein Fehler."""
    name = str(email or "").lower().strip()
    try:
        if "@" not in name[1:]:                 # auch „@irgendwas“ ist keine Adresse
            raise pfade.UngueltigerName(f"Keine E-Mail-Adresse: {name[:60]!r}")
        return pfade.unter(basis, name)
    except pfade.UngueltigerName:
        if schreiben:
            raise
        return basis / "@ungueltig"          # wird nie angelegt


def eigener_ordner(email: str, schreiben: bool = False) -> Path:
    return _adressordner(SMIME_DIR, email, schreiben)


def empfaenger_ordner(email: str, schreiben: bool = False) -> Path:
    return _adressordner(RECIPIENT_DIR, email, schreiben)


def slot_ordner(email: str, slot_id: str, schreiben: bool = False) -> Path:
    try:
        return pfade.unter(eigener_ordner(email, schreiben) / "certs", slot_id)
    except pfade.UngueltigerName:
        if schreiben:
            raise
        return SMIME_DIR / "@ungueltig" / "certs" / "x"


def schluessel_passwort() -> str:
    """Das EINE Passwort der abgelegten S/MIME-Privatschlüssel.

    Oberfläche vor Umgebung (`.env`) — dieselbe Rangfolge wie überall. Läse
    das Signieren nur die Umgebung, das Neuverschlüsseln nach dem Setzen in der
    Oberfläche aber die Einstellungen, entstünden verschlüsselte Schlüssel, die
    `openssl smime -sign` nicht öffnen kann. Jeder Leser holt es deshalb HIER
    (`tests/test_smime_schluessel_passwort.py` erzwingt das)."""
    import settings_store
    return settings_store.get("SMIME_KEY_PASSWORD") or config.SMIME_KEY_PASSWORD or ""


def schluessel_laden(pem: bytes):
    """Privatschlüssel laden — mit dem Passwort, sonst ohne.

    Beide Versuche sind nötig: Ein Schlüssel kann aus der Zeit vor dem Passwort
    stammen, oder `SMIME_KEY_ENCRYPT` war aus. `cryptography` wirft TypeError,
    wenn ein Passwort auf einen unverschlüsselten Schlüssel trifft."""
    pw = schluessel_passwort()
    for kandidat in ([pw.encode()] if pw else []) + [None]:
        try:
            return load_pem_private_key(pem, password=kandidat)
        except (ValueError, TypeError):
            continue
    raise ValueError("Privater Schlüssel nicht lesbar (falsches Passwort?)")


def openssl_passin() -> tuple[list[str], dict]:
    """`-passin`-Argumente samt Umgebung für openssl.

    Über die Umgebung statt `pass:` auf der Kommandozeile — die ist für jeden
    Prozess auf der Maschine in `ps` lesbar. Immer gesetzt, auch leer: ohne
    `-passin` fragt openssl bei verschlüsseltem Schlüssel interaktiv."""
    import os
    return (["-passin", "env:EXO_SMIME_PASSIN"],
            {**os.environ, "EXO_SMIME_PASSIN": schluessel_passwort()})


def unverschluesselte_schluessel() -> list[Path]:
    """Abgelegte Privatschlüssel (key.pem, key.pem.bak), die im Klartext liegen.

    Geprüft wird die DATEI, nicht die Einstellung — ein gesetztes Passwort
    sagt nichts über Schlüssel, die vor dem Setzen abgelegt wurden."""
    if not SMIME_DIR.exists():
        return []
    roh = []
    for p in SMIME_DIR.rglob("key.pem*"):
        if p.name not in SCHLUESSELDATEIEN or "recipients" in p.parts:
            continue
        try:
            if b"ENCRYPTED" not in p.read_bytes():
                roh.append(p)
        except OSError:
            continue
    return sorted(roh)


def _key_encryption():
    import settings_store
    if settings_store.get("SMIME_KEY_ENCRYPT") is False:
        return NoEncryption()
    pw = schluessel_passwort()
    if pw:
        return BestAvailableEncryption(pw.encode())
    return NoEncryption()


SCHLUESSELDATEIEN = ("key.pem", "key.pem.bak")


def reencrypt_all_keys(old_password: str = "") -> list:
    """Re-encrypt all stored private keys with current _key_encryption().

    Called after a key-password change so existing keys stay usable.
    Tries old_password first, then falls back to no password (handles
    previously unencrypted keys). Returns list of paths that failed.
    """
    new_enc = _key_encryption()
    failed = []
    # Auch die Kopien aus der Key-Vault-Migration: Mit dem alten Passwort wäre der Ersatzweg bei einem Ausfall tot.
    for kp in sorted(p for p in SMIME_DIR.rglob("key.pem*") if p.name in SCHLUESSELDATEIEN):
        try:
            raw = kp.read_bytes()
            # Try old password, then no password (unencrypted)
            key = None
            for pw in ([old_password.encode()] if old_password else []) + [None]:
                try:
                    key = load_pem_private_key(raw, password=pw)
                    break
                except Exception:
                    continue
            if key is None:
                raise ValueError("Kein passendes Passwort gefunden")
            secure_io.write_secret_bytes(kp, key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, new_enc))
            log.info("Re-encrypted %s", kp)
        except Exception as exc:
            log.error("Re-encrypt failed for %s: %s", kp, exc)
            failed.append(str(kp))
    return failed


def _get_expiry(cert) -> datetime:
    try:
        return cert.not_valid_after_utc
    except AttributeError:
        return cert.not_valid_after.replace(tzinfo=timezone.utc)


def zeitlich_gueltig(cert_path, jetzt: datetime | None = None) -> tuple[bool, str]:
    """Ist das Zertifikat unter *cert_path* JETZT zeitlich gültig?

    Liefert `(True, "")` oder `(False, Grund)`. Der Grund nennt das Datum — er
    landet im Protokoll, und dort sucht man sonst erst danach.

    WARUM DAS BEIM VERSCHLÜSSELN GEPRÜFT WERDEN MUSS
    ------------------------------------------------
    Empfängerzertifikate kommen zum Teil automatisch in den Bestand:
    `smime_harvest` zieht sie aus eingehenden signierten Mails. Was einmal
    eingesammelt ist, darf nicht ungeprüft in Gebrauch bleiben — die
    Ablaufdaten aus `_cert_info` dienen nicht nur der Anzeige und der Warnung
    im Tagesbericht; auch der Verschlüsselungspfad muss sie prüfen, sonst
    verschlüsselte er an abgelaufene Zertifikate.

    ⚠️ FAIL CLOSED: Ein Zertifikat, das sich nicht lesen lässt, gilt als
    ungültig. Verschlüsseln heisst, dem Inhaber des zugehörigen Schlüssels zu
    vertrauen; wer die Datei nicht einmal lesen kann, weiss nicht, wem.

    NICHT hier geprüft wird der WIDERRUF (CRL/OCSP).

    Grundsatz für eine Widerrufsprüfung: Ist das Trustcenter nicht
    erreichbar, wird das Zertifikat wie ein ungültiges behandelt und die
    Nachricht geht über das Portal hinaus. Hart abweisen würde den Versand bei
    einer fremden Störung anhalten, durchwinken machte die Prüfung wertlos.
    Mit dem Portal als sicherem Ersatzweg kommt die Nachricht trotzdem an.

    Die zeitliche Prüfung braucht dagegen kein Netz und kann nicht ausfallen.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    try:
        cert = x509.load_pem_x509_certificate(Path(cert_path).read_bytes())
    except Exception as exc:
        return False, f"nicht lesbar ({exc.__class__.__name__})"

    try:
        ab = cert.not_valid_before_utc
    except AttributeError:
        ab = cert.not_valid_before.replace(tzinfo=timezone.utc)
    bis = _get_expiry(cert)

    if jetzt < ab:
        return False, f"noch nicht gültig (ab {ab:%d.%m.%Y})"
    if jetzt > bis:
        return False, f"abgelaufen am {bis:%d.%m.%Y}"
    return True, ""


def _friendly_subject(cert: x509.Certificate) -> str:
    from cryptography.x509.oid import NameOID
    for oid in (NameOID.COMMON_NAME, NameOID.EMAIL_ADDRESS):
        attrs = cert.subject.get_attributes_for_oid(oid)
        if attrs:
            return attrs[0].value
    return cert.subject.rfc4514_string()


def _friendly_issuer(cert: x509.Certificate, full: bool = False) -> str:
    """Human-readable issuer — CN, Organization, Country (e.g. 'IRE1, CASTLE
    Platform, ES') rather than the raw DN. A short CA-internal CN alone
    (e.g. just 'IRE1') doesn't say which CA that actually is, so we prefer
    the fuller combo whenever it's still reasonably short.

    full=True (detail modal, plenty of room): always the full combo.
    full=False (list view, tight space): full combo if <=100 chars, else
    just the CN, so long Organization/Country values don't blow up the row."""
    from cryptography.x509.oid import NameOID
    parts = []
    for oid in (NameOID.COMMON_NAME, NameOID.ORGANIZATION_NAME, NameOID.COUNTRY_NAME):
        attrs = cert.issuer.get_attributes_for_oid(oid)
        if attrs:
            parts.append(attrs[0].value)
    combined = ", ".join(parts)
    if not combined:
        return cert.issuer.rfc4514_string()
    if full or len(combined) <= 100:
        return combined
    cn_attrs = cert.issuer.get_attributes_for_oid(NameOID.COMMON_NAME)
    return cn_attrs[0].value if cn_attrs else combined


def _cert_info(cert: x509.Certificate, email: str) -> dict:
    now = datetime.now(timezone.utc)
    expiry = _get_expiry(cert)
    days_left = (expiry - now).days
    return {
        "email": email,
        "subject": _friendly_subject(cert),
        "issuer": _friendly_issuer(cert),
        "expiry": expiry.strftime("%d.%m.%Y"),
        "days_left": days_left,
        "expired": days_left < 0,
        "warning": 0 <= days_left < 30,
        "gilt_ab": cert.not_valid_before_utc.strftime("%d.%m.%Y") if cert.not_valid_before_utc > now else "",
        "fremde_adresse": _fremde_adresse(cert, email),
    }


def _fremde_adresse(cert: x509.Certificate, email: str) -> str:
    """Adressen des Zertifikats, wenn keine davon zum Postfach bzw. Empfänger gehört, sonst ""."""
    import trust_store
    try:
        lautet = trust_store.zertifikat_adressen(cert)
        # Der Regelfall zuerst: Die Postfachliste je Zertifikat zu lesen, wäre bei tausenden n².
        return "" if not lautet or email.lower().strip() in lautet or _eigene_adressen(email) & set(lautet) else ", ".join(sorted(lautet))[:200]
    except Exception:                                       # noqa: BLE001 — nur Anzeige
        return ""


def _slot_id(cert: x509.Certificate) -> str:
    """Stable 16-char hex ID derived from cert SHA-256 fingerprint."""
    return cert.fingerprint(hashes.SHA256()).hex()[:16]


def _migrate_legacy(email: str) -> None:
    """Move old cert.pem/key.pem in user dir into new certs/{slot}/ structure."""
    user_dir = eigener_ordner(email)
    cert_path = user_dir / "cert.pem"
    key_path = user_dir / "key.pem"
    if not cert_path.exists():
        return
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        slot = _slot_id(cert)
        slot_dir = user_dir / "certs" / slot
        slot_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cert_path, slot_dir / "cert.pem")
        if key_path.exists():
            shutil.copy2(key_path, slot_dir / "key.pem")
        (user_dir / "default").write_text(slot)
        cert_path.unlink()
        if key_path.exists():
            key_path.unlink()
        log.info("Migrated legacy S/MIME cert for %s → slot %s", email, slot)
    except Exception as exc:
        log.warning("Legacy S/MIME cert migration failed for %s: %s", email, exc)


# ── Widerruf ──────────────────────────────────────────────────────────────────
# Ein widerrufenes Zertifikat bleibt mit Schlüssel liegen — damit lassen sich an
# es verschlüsselte Mails weiter öffnen. Signiert wird damit NICHT mehr
# Signierwege fragen `nur_unwiderrufen=True`.
# Entschlüsseln fragt bewusst ohne — dort zählt der Schlüssel, nicht die
# Gültigkeit.
WIDERRUF_DATEI = "widerrufen.json"


def widerruf(email: str, slot_id: str) -> dict | None:
    """Vermerk des Widerrufs eines Slots ({grund, am, wer}) oder None."""
    p = slot_ordner(email, slot_id) / WIDERRUF_DATEI
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except (OSError, ValueError):
        return {"grund": "unbekannt", "am": "", "wer": ""}   # Vermerk da, aber unlesbar: gilt als widerrufen


def widerruf_vermerken(email: str, slot_id: str, grund: str, wer: str) -> None:
    slot_dir = slot_ordner(email, slot_id)
    if not (slot_dir / "cert.pem").exists():
        raise ValueError(f"Slot {slot_id} nicht gefunden für {email}")
    secure_io.write_secret_text(slot_dir / WIDERRUF_DATEI, json.dumps(
        {"grund": grund, "am": datetime.now(timezone.utc).isoformat(timespec="seconds"), "wer": wer},
        ensure_ascii=False))
    log.info("S/MIME-Zertifikat %s von %s als widerrufen vermerkt (%s, %s)", slot_id, email, grund, wer)


def _widerrufen(slot_dir: Path) -> bool:
    return (slot_dir / WIDERRUF_DATEI).exists()


def _ablauf_von(cert_path: Path) -> datetime | None:
    try:
        return _get_expiry(x509.load_pem_x509_certificate(cert_path.read_bytes()))
    except Exception:                                        # noqa: BLE001
        return None


def gueltige_paare(email: str) -> list[tuple[Path, Path]]:
    """(cert, key) ALLER Slots des Postfachs, die weder abgelaufen noch widerrufen
    sind (key.pem, sonst key.pem.bak). Für den Widerruf vor einer Neuausstellung.
    Der Schlüssel darf fehlen: Widerrufen wird zuerst mit dem Konto-Schlüssel."""
    certs_dir = eigener_ordner(email) / "certs"
    if not certs_dir.is_dir():
        return []
    jetzt, paare = datetime.now(timezone.utc), []
    for slot_dir in sorted(certs_dir.iterdir()):
        c = slot_dir / "cert.pem"
        ablauf = _ablauf_von(c) if c.exists() else None
        if ablauf is None or ablauf <= jetzt or _widerrufen(slot_dir):
            continue
        k = slot_dir / "key.pem"
        paare.append((c, k if k.exists() else slot_dir / "key.pem.bak"))
    return paare


# ── Multi-cert API ────────────────────────────────────────────────────────────

def list_user_certs(email: str) -> list[dict]:
    """Return all cert slots for a user; each dict includes slot_id and is_default."""
    email = email.lower().strip()
    user_dir = eigener_ordner(email)
    if not user_dir.exists():
        return []
    if (user_dir / "cert.pem").exists() and not (user_dir / "certs").exists():
        _migrate_legacy(email)
    certs_dir = user_dir / "certs"
    if not certs_dir.exists():
        return []
    default_file = user_dir / "default"
    default = default_file.read_text().strip() if default_file.exists() else ""
    result = []
    for slot_dir in sorted(certs_dir.iterdir()):
        if not slot_dir.is_dir():
            continue
        cert_path = slot_dir / "cert.pem"
        if not cert_path.exists():
            continue
        try:
            cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
            info = _cert_info(cert, email)
            info["slot_id"] = slot_dir.name
            info["is_default"] = (slot_dir.name == default)
            info["has_local_key"] = (slot_dir / "key.pem").exists()
            info["has_kv_backup"] = (slot_dir / "key.pem.bak").exists()
            info["nur_lokal"] = bleibt_lokal(cert)
            info["widerrufen"] = widerruf(email, slot_dir.name)
            result.append(info)
        except Exception as exc:
            result.append({
                "email": email, "slot_id": slot_dir.name, "error": str(exc),
                "subject": "–", "expiry": "–", "days_left": 0,
                "expired": True, "warning": False, "is_default": (slot_dir.name == default),
                "has_local_key": (slot_dir / "key.pem").exists(),
                "has_kv_backup": (slot_dir / "key.pem.bak").exists(),
            })
    # Ensure exactly one default is set
    if result and not any(c.get("is_default") for c in result):
        result[0]["is_default"] = True
        (user_dir / "default").write_text(result[0]["slot_id"])
    return result


# ── Zwischenzertifikate (Kette) ───────────────────────────────────────────────
# Alle Speicherwege (store_p12_slot, store_pem_slot für ACME, Hub, DigiCert)
# behalten die Zertifikate neben dem Blatt. Signiert man nur mit dem Blatt,
# kann Outlook die Kette offline nicht bilden und zeigt die Signatur zuerst „ungültig“,
# bis eine Online-Kettenbildung sie nachholt. RFC 8551 §2.4.1: Der Signierende soll die Zertifikate
# mitschicken, die der Empfänger zur Prüfung braucht — Zwischenzertifikate, die
# Wurzel nicht. Gespeichert wird je Slot `chain.pem` (nur Zwischenzertifikate).

KETTE = "chain.pem"
KETTE_VERSUCHT = "chain.versucht"
_KETTE_TIEFE = 4


def _selbstsigniert(c) -> bool:
    return c.issuer == c.subject


def _kette_schreiben(slot_dir: Path, blatt, zertifikate) -> int:
    """Zwischenzertifikate aus `zertifikate` (beliebige Reihenfolge, Blatt und
    Wurzel dürfen dabei sein) als chain.pem ablegen. Rückgabe: Anzahl."""
    blatt_fp = blatt.fingerprint(hashes.SHA256())
    zwischen, gesehen = [], set()
    for c in zertifikate or []:
        fp = c.fingerprint(hashes.SHA256())
        if fp == blatt_fp or fp in gesehen or _selbstsigniert(c):
            continue
        gesehen.add(fp)
        zwischen.append(c)
    if not zwischen:
        return 0
    secure_io.write_secret_bytes(slot_dir / KETTE, b"".join(c.public_bytes(Encoding.PEM) for c in zwischen))
    (slot_dir / KETTE_VERSUCHT).unlink(missing_ok=True)
    return len(zwischen)


def kette_pfad(cert_path: Path) -> Path | None:
    """chain.pem neben cert.pem — None, wenn keine gespeichert ist."""
    k = Path(cert_path).parent / KETTE
    return k if k.is_file() and k.stat().st_size else None


def _aia_laden(cert, zeitlimit: float):
    """Ausstellerzertifikat über AIA caIssuers (DER, PEM oder PKCS#7) — None bei Fehlschlag."""
    from cryptography.hazmat.primitives.serialization import pkcs7
    from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID
    try:
        aia = cert.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
    except x509.ExtensionNotFound:
        return None
    for d in aia:
        if d.access_method != AuthorityInformationAccessOID.CA_ISSUERS:
            continue
        url = d.access_location.value
        if not url.lower().startswith("http"):
            continue
        try:
            daten = ausgang.holen(url, hoechstens=ausgang.ZERTIFIKAT_BYTES, zeitlimit=zeitlimit, gesamt=2 * zeitlimit)
        except Exception as exc:                              # noqa: BLE001
            log.info("Kette: AIA %s nicht ladbar: %s", url, exc)
            continue
        for laden in (x509.load_der_x509_certificate, x509.load_pem_x509_certificate):
            try:
                return laden(daten)
            except Exception:                                 # noqa: BLE001
                pass
        for laden in (pkcs7.load_der_pkcs7_certificates, pkcs7.load_pem_pkcs7_certificates):
            try:
                kandidaten = laden(daten)
            except Exception:                                 # noqa: BLE001
                continue
            for k in kandidaten:
                if k.subject == cert.issuer:
                    return k
    return None


def kette_ergaenzen(slot_dir: Path, zeitlimit: float = 10.0) -> int:
    """Fehlende Kette eines Slots über AIA caIssuers nachladen (bis zur Wurzel,
    ohne sie). Fehlschlag nur protokollieren; ein Versuch wird vermerkt, damit
    nicht jeder Lauf erneut lädt. Rückgabe: Anzahl gespeicherter Zertifikate."""
    slot_dir = Path(slot_dir)
    if kette_pfad(slot_dir / "cert.pem"):
        return 0
    try:
        blatt = x509.load_pem_x509_certificate((slot_dir / "cert.pem").read_bytes())
    except Exception:                                         # noqa: BLE001
        return 0
    kette, aktuell = [], blatt
    for _ in range(_KETTE_TIEFE):
        if _selbstsigniert(aktuell):
            break
        aussteller = _aia_laden(aktuell, zeitlimit)
        if aussteller is None:
            break
        kette.append(aussteller)
        aktuell = aussteller
    n = _kette_schreiben(slot_dir, blatt, kette)
    if n:
        log.info("Kette: %d Zwischenzertifikat(e) für %s nachgeladen", n, slot_dir)
    else:
        (slot_dir / KETTE_VERSUCHT).write_text(datetime.now(timezone.utc).isoformat())
    return n


def ketten_nachtragen(zeitlimit: float = 10.0, alle_tage: int = 7) -> int:
    """Bestand: Für jeden Slot ohne chain.pem einmal (danach höchstens alle
    `alle_tage`) die Kette über AIA nachladen. Läuft im Zeitplaner, nicht im
    Mailweg. Rückgabe: Anzahl ergänzter Slots."""
    if not SMIME_DIR.exists():
        return 0
    jetzt, n = datetime.now(timezone.utc), 0
    for slot_dir in SMIME_DIR.glob("*/certs/*"):
        if not (slot_dir / "cert.pem").is_file() or kette_pfad(slot_dir / "cert.pem"):
            continue
        versucht = slot_dir / KETTE_VERSUCHT
        if versucht.is_file():
            try:
                zuletzt = datetime.fromisoformat(versucht.read_text().strip())
                if (jetzt - zuletzt).days < alle_tage:
                    continue
            except ValueError:
                pass
        try:
            if kette_ergaenzen(slot_dir, zeitlimit):
                n += 1
        except Exception as exc:                              # noqa: BLE001
            log.warning("Kette: %s nicht ergänzt: %s", slot_dir, exc)
    return n


class Abgelaufen(ValueError):
    """Das Zertifikat ist schon abgelaufen: zum Öffnen alter Mails brauchbar, zum Unterschreiben nicht."""
    adressen: list[str] = []

    def __init__(self, bis):
        super().__init__(f"Das Zertifikat ist am {bis.strftime('%d.%m.%Y')} abgelaufen. Zum Öffnen alter Mails taugt es noch, "
                         "zum Signieren nicht.")


class NochNichtGueltig(Abgelaufen):
    """Das Zertifikat gilt erst später: hinterlegen ja, unterschreiben erst dann."""

    def __init__(self, ab):
        ValueError.__init__(self, f"Das Zertifikat gilt erst ab {ab.strftime('%d.%m.%Y')}. Bis dahin wird damit nicht signiert; "
                            "ein schon hinterlegtes gültiges bleibt solange der Standard.")


class AndereAdresse(ValueError):
    """Das Zertifikat lautet nicht auf das Postfach (`adressen`: worauf es lautet)."""

    def __init__(self, email: str, adressen: list[str]):
        self.adressen = adressen
        super().__init__(f"Das Zertifikat ist ausgestellt für {', '.join(adressen)}, nicht für {email}." if adressen else
                         f"Im Zertifikat steht keine E-Mail-Adresse. Es müsste für {email} ausgestellt sein.")


def _eigene_adressen(email: str) -> set[str]:
    """Alle Adressen des Postfachs: Ein Zertifikat auf eine seiner Zweitadressen gehört ihm auch."""
    import mailbox_match
    import settings_store
    eintrag = mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, email) or {}
    return {str(a).lower() for a in (email, eintrag.get("primary"), *(eintrag.get("known_addresses") or [])) if a}


def _p12_fehler(p12_bytes: bytes, password: str) -> str:
    # Eine PKCS#12-Datei ist eine ASN.1-Folge, deren erstes Element die Fassung 3 ist (RFC 7292, PFX).
    kopf = p12_bytes[:12]
    if kopf[:1] != b"\x30" or b"\x02\x01\x03" not in kopf:
        return "Das ist keine Zertifikatsdatei. Sie endet auf .p12 oder .pfx."
    if not password:
        return "Diese Datei braucht ein Kennwort. Du bekommst es von dort, woher die Datei ist."
    return "Das Kennwort passt nicht zu dieser Datei. Du bekommst es von dort, woher die Datei ist."


def store_p12_slot(email: str, p12_bytes: bytes, password: str = "", andere_adresse: bool = False) -> dict:
    """Import a PKCS12 bundle as a new cert slot. Returns cert info dict with slot_id.

    Lautet es auf eine fremde Adresse, hielten Empfänger jede Signatur damit für ungültig: AndereAdresse, außer mit
    `andere_adresse=True` (ausdrücklich bestätigt)."""
    email = email.lower().strip()
    pw = password.encode() if password else None
    try:
        private_key, cert, kette = pkcs12.load_key_and_certificates(p12_bytes, pw)
    except Exception as exc:
        log.info("Zertifikatsdatei für %s nicht lesbar: %s", email, exc)
        raise ValueError(_p12_fehler(p12_bytes, password)) from exc
    if not private_key or not cert:
        raise ValueError("In der Datei fehlt der private Schlüssel oder das Zertifikat.")
    jetzt = datetime.now(timezone.utc)
    if not andere_adresse:
        import trust_store
        lautet = trust_store.zertifikat_adressen(cert)
        bedenken = ([] if _eigene_adressen(email) & set(lautet) else [AndereAdresse(email, lautet)]) \
            + ([Abgelaufen(cert.not_valid_after_utc)] if cert.not_valid_after_utc < jetzt else []) \
            + ([NochNichtGueltig(cert.not_valid_before_utc)] if cert.not_valid_before_utc > jetzt else [])
        if bedenken:
            # Alles in EINER Rückfrage: Nach der Bestätigung kommt keine zweite.
            bedenken[0].args = ("\n\n".join(str(b) for b in bedenken),)
            raise bedenken[0]
    slot = _slot_id(cert)
    user_dir = eigener_ordner(email, schreiben=True)
    if (user_dir / "cert.pem").exists() and not (user_dir / "certs").exists():
        _migrate_legacy(email)
    slot_dir = user_dir / "certs" / slot
    slot_dir.mkdir(parents=True, exist_ok=True)
    secure_io.write_secret_bytes(slot_dir / "cert.pem", cert.public_bytes(Encoding.PEM))
    _kette_schreiben(slot_dir, cert, kette)
    secure_io.write_secret_bytes(
        slot_dir / "key.pem",
        private_key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, _key_encryption()))
    # Ein hochgeladenes/erneuertes Zert wird IMMER der neue Default — wie bei den
    # ACME-Erneuerungen (store_pem_slot, "always become the new default"). Ein
    # Default "nur wenn keiner existiert" ließe eine Erneuerung per Upload
    # wirkungslos: neuer Slot angelegt, aber der Default zeigte nie um → das
    # Gateway signierte weiter mit dem alten, ablaufenden Zert.
    # Ausnahme: Es gilt noch nicht, und ein gültiges ist da. Signiert wird dann weiter damit; ist es abgelaufen, nimmt
    # get_signing_paths das neue.
    default_file = user_dir / "default"
    bisher = default_file.read_text().strip() if default_file.exists() else ""
    if not (cert.not_valid_before_utc > jetzt and bisher and bisher != slot and _zeit_ok(user_dir / "certs" / bisher / "cert.pem")):
        default_file.write_text(slot)
    log.info("S/MIME cert stored for %s — slot %s — %s", email, slot, cert.subject.rfc4514_string())
    info = _cert_info(cert, email)
    info["slot_id"] = slot
    info["is_default"] = (default_file.read_text().strip() == slot)
    _protokoll("Zertifikat gespeichert", email, slot, info)
    info["herkunft"] = __import__("zertifikat_herkunft").aktuell()      # für die Meldung an die Administration
    return info


def import_signing_pem(email: str, cert_pem: bytes, key_pem: bytes) -> None:
    """Ein exportiertes Signatur-Zertifikat (rohe PEM-Bytes) in einen Slot
    übernehmen und als Default setzen — für den Konfigurations-Import.

    Schreibt in die SLOT-Struktur (`certs/{slot}/`), NICHT ins Altlayout
    `cert.pem` flach, und setzt den Default. Sonst lädt der Listener das
    importierte Zert nie (Import ins Altlayout landet am aktiven Slot vorbei).
    Bewahrt die Bytes exakt (kein Re-Encrypt), damit es unabhängig vom
    Key-Passwort round-trippt — symmetrisch zum Export über `get_signing_paths`."""
    email = email.lower().strip()
    cert = x509.load_pem_x509_certificate(cert_pem)
    slot = _slot_id(cert)
    slot_dir = slot_ordner(email, slot, schreiben=True)
    slot_dir.mkdir(parents=True, exist_ok=True)
    secure_io.write_secret_bytes(slot_dir / "cert.pem", cert_pem)
    if key_pem:
        secure_io.write_secret_bytes(slot_dir / "key.pem", key_pem)
    (eigener_ordner(email) / "default").write_text(slot)
    log.info("S/MIME cert imported (config) for %s — slot %s", email, slot)
    import zertifikat_herkunft
    with zertifikat_herkunft.als(zertifikat_herkunft.aktuell() or zertifikat_herkunft.IMPORT):
        _protokoll("Zertifikat gespeichert", email, slot, _cert_info(cert, email))


def _protokoll(was: str, email: str, slot_id: str = "", info: dict | None = None) -> None:
    """Auch Läufe ohne Anfrage (Erneuerung, Hub, CASTLE) stehen so im Änderungsprotokoll, mit ihrer Herkunft."""
    import aenderungsprotokoll
    import zertifikat_herkunft
    teile = [email, slot_id]
    if info:
        teile += [f"Aussteller {info.get('issuer') or '?'}", f"gültig bis {info.get('expiry') or '?'}"]
        if info.get("fremde_adresse"):
            teile.append(f"ausgestellt für {info['fremde_adresse']}")
    aenderungsprotokoll.merke("Zertifikate", zertifikat_herkunft.satz(was), " · ".join(t for t in teile if t))


def widerruf_protokollieren(email: str, slot_id: str, vermerkt: bool = True) -> None:
    """Widerruf vor einer Neuausstellung. Der Knopf „Widerrufen“ hat seine eigene Zeile (aenderungen_routen)."""
    _protokoll("Altes Zertifikat widerrufen (ersetzt)" + ("" if vermerkt else ", Vermerk gescheitert"), email, slot_id)


def set_default_slot(email: str, slot_id: str) -> None:
    """Set the default signing cert slot for a user."""
    email = email.lower().strip()
    slot_dir = slot_ordner(email, slot_id)
    if not (slot_dir / "cert.pem").exists():
        raise ValueError(f"Slot {slot_id} nicht gefunden für {email}")
    (eigener_ordner(email) / "default").write_text(slot_id)
    log.info("Default S/MIME cert → slot %s for %s", slot_id, email)
    _protokoll("Standard-Zertifikat gesetzt", email, slot_id)


def delete_cert_slot(email: str, slot_id: str) -> None:
    """Delete a single cert slot; picks a new default if needed."""
    email = email.lower().strip()
    user_dir = eigener_ordner(email)
    slot_dir = slot_ordner(email, slot_id)
    _protokoll("Zertifikat entfernt", email, slot_id)
    # Der ganze Ordner: Darin liegen auch die Kette, der Widerrufsvermerk und bei
    # Azure Key Vault die Schlüsselkopie (key.pem.bak). Ein gelöschtes Zertifikat
    # lässt keinen privaten Schlüssel zurück.
    if slot_dir.exists():
        shutil.rmtree(slot_dir)
    default_file = user_dir / "default"
    if default_file.exists() and default_file.read_text().strip() == slot_id:
        default_file.unlink()
        remaining = list_user_certs(email)
        if remaining:
            default_file.write_text(remaining[0]["slot_id"])
    for d in (user_dir / "certs", user_dir):
        if d.exists() and not any(d.iterdir()):
            d.rmdir()
    log.info("S/MIME cert slot %s deleted for %s", slot_id, email)


def _lautet_fremd(cert_path: Path, email: str) -> bool:
    try:
        return bool(_fremde_adresse(x509.load_pem_x509_certificate(cert_path.read_bytes()), email))
    except (OSError, ValueError):
        return False


def _zeit_ok(cert_path: Path) -> bool:
    return zeitlich_gueltig(cert_path)[0]


def get_signing_cert_path(email: str, nur_unwiderrufen: bool = False,
                          nur_gueltig: bool = False) -> Path | None:
    """Return cert.pem path for the default slot (for details/export use).

    `nur_unwiderrufen` (Key-Vault-Signatur): Ist der Standard-Slot widerrufen,
    gibt es KEIN Zertifikat zum Signieren, auch kein anderes. Welcher Vault-Schlüssel
    dazugehört, sagt keyvault.version_zum_zertifikat. `nur_gueltig`:
    ebenso, wenn der Standard abgelaufen oder noch nicht gültig ist."""
    email_low = email.lower().strip()
    user_dir = eigener_ordner(email_low)
    certs_dir = user_dir / "certs"
    if certs_dir.exists():
        default_file = user_dir / "default"
        default = default_file.read_text().strip() if default_file.exists() else ""
        if default and (certs_dir / default / "cert.pem").exists():
            if nur_unwiderrufen and _widerrufen(certs_dir / default):
                return None
            if nur_gueltig and not _zeit_ok(certs_dir / default / "cert.pem"):
                return None
            return certs_dir / default / "cert.pem"
        if nur_unwiderrufen or nur_gueltig:
            return None
        for slot_dir in sorted(certs_dir.iterdir()):
            p = slot_dir / "cert.pem"
            if p.exists():
                return p
    p = user_dir / "cert.pem"
    return p if p.exists() and not (nur_gueltig and not _zeit_ok(p)) else None


def get_signing_cert_path_for_slot(email: str, slot_id: str) -> Path | None:
    p = slot_ordner(email, slot_id) / "cert.pem"
    return p if p.exists() else None


# ── Signing paths (used by handler + signer) ──────────────────────────────────

def get_signing_paths(email: str, allow_backup: bool = False,
                      nur_unwiderrufen: bool = False,
                      nur_gueltig: bool = False) -> tuple[Path, Path] | None:
    """Return (cert_path, key_path) for the default cert slot, or None.
    If allow_backup=True, also considers key.pem.bak when no key.pem is present.
    `nur_unwiderrufen=True` (Signieren, Widerruf vor Neuausstellung): widerrufene
    Slots überspringen. Entschlüsseln ruft OHNE — der Schlüssel bleibt nutzbar.
    `nur_gueltig=True` (Signieren): nur zeitlich gültige
    Zertifikate. Mit einem abgelaufenen signiert, sähe jeder Empfänger eine
    ungültige Signatur; die Mail geht dann unsigniert."""
    email_low = email.lower().strip()
    user_dir = eigener_ordner(email_low)
    certs_dir = user_dir / "certs"
    if certs_dir.exists():
        default_file = user_dir / "default"
        default = default_file.read_text().strip() if default_file.exists() else ""
        if default and not (nur_unwiderrufen and _widerrufen(certs_dir / default)) \
                and not (nur_gueltig and not _zeit_ok(certs_dir / default / "cert.pem")):
            slot_dir = certs_dir / default
            c, k = slot_dir / "cert.pem", slot_dir / "key.pem"
            if c.exists() and k.exists():
                return c, k
            if allow_backup and c.exists() and (slot_dir / "key.pem.bak").exists():
                return c, slot_dir / "key.pem.bak"
        # Standard widerrufen → nur auf ein NEUERES, noch gültiges Zertifikat
        # ausweichen. Bei CASTLE wird vor jeder Neuausstellung widerrufen; Slots
        # aus Fassungen vor v1.12.125 tragen dafür keinen Vermerk — „nicht
        # vermerkt“ heißt bei ihnen nicht „gültig“.
        mindest_ablauf = None
        if nur_unwiderrufen and default and _widerrufen(certs_dir / default):
            mindest_ablauf = _ablauf_von(certs_dir / default / "cert.pem")
        jetzt = datetime.now(timezone.utc)
        first_bak: tuple[Path, Path] | None = None
        for slot_dir in sorted(certs_dir.iterdir()):
            if not slot_dir.is_dir() or (nur_unwiderrufen and _widerrufen(slot_dir)):
                continue
            if nur_gueltig and (not _zeit_ok(slot_dir / "cert.pem") or _lautet_fremd(slot_dir / "cert.pem", email_low)):
                continue                            # eine fremde Adresse nur, wenn sie ausdrücklich der Standard ist
            if mindest_ablauf is not None:
                ablauf = _ablauf_von(slot_dir / "cert.pem")
                if ablauf is None or ablauf <= mindest_ablauf or ablauf <= jetzt:
                    continue
            c, k = slot_dir / "cert.pem", slot_dir / "key.pem"
            if c.exists() and k.exists():
                return c, k
            if allow_backup and first_bak is None and c.exists():
                bak = slot_dir / "key.pem.bak"
                if bak.exists():
                    first_bak = (c, bak)
        if first_bak:
            return first_bak
    # Legacy fallback
    c, k = user_dir / "cert.pem", user_dir / "key.pem"
    if nur_gueltig and c.exists() and not _zeit_ok(c):
        return None
    if c.exists() and k.exists():
        return c, k
    if allow_backup:
        bak = user_dir / "key.pem.bak"
        if c.exists() and bak.exists():
            return c, bak
    return None


def entschluessel_paare(email: str) -> list[tuple[Path, Path]]:
    """ALLE (cert, key) eines Postfachs zum Entschlüsseln — der Standard-Slot zuerst.

    Nach einer Erneuerung ist der Standard das neue Zertifikat; Partner
    verschlüsseln aber noch eine Weile an das alte. Widerrufene zählen mit:
    Widerrufen heisst nicht mehr signieren, nicht nicht mehr lesen. Je Slot
    `key.pem`, sonst `key.pem.bak` (Key-Vault-Rückfall)."""
    erste = get_signing_paths(email, allow_backup=True)
    paare: list[tuple[Path, Path]] = [erste] if erste else []
    certs_dir = eigener_ordner(email) / "certs"
    if certs_dir.exists():
        for slot_dir in sorted(certs_dir.iterdir()):
            c = slot_dir / "cert.pem"
            k = slot_dir / "key.pem" if (slot_dir / "key.pem").exists() else slot_dir / "key.pem.bak"
            if c.exists() and k.exists() and (c, k) not in paare:
                paare.append((c, k))
    return paare


def entschluessel_zertifikate(email: str) -> list[Path]:
    """ALLE Zertifikatsdateien eines Postfachs, der Standard-Slot zuerst — OHNE zu
    verlangen, dass lokal ein Schlüssel liegt. Im strict-Modus liegt der Schlüssel
    nur im Key Vault (kein key.pem, kein key.pem.bak); trotzdem muss die Entschlüsselung
    das Zertifikat finden, um den Empfängereintrag zu erkennen."""
    user_dir = eigener_ordner(email)
    certs_dir = user_dir / "certs"
    ergebnis: list[Path] = []
    if certs_dir.exists():
        default_file = user_dir / "default"
        standard = default_file.read_text().strip() if default_file.exists() else ""
        namen = sorted(d.name for d in certs_dir.iterdir() if d.is_dir())
        if standard in namen:
            namen.remove(standard)
            namen.insert(0, standard)
        ergebnis = [certs_dir / n / "cert.pem" for n in namen if (certs_dir / n / "cert.pem").exists()]
    legacy = user_dir / "cert.pem"
    if legacy.exists() and legacy not in ergebnis:
        ergebnis.append(legacy)
    return ergebnis


def default_key_location(email: str) -> str:
    """Where the DEFAULT signing slot's private key lives — the slot that
    actually signs. Returns one of:
        'local'      — real key.pem present (signs locally)
        'kv_backup'  — no key.pem but key.pem.bak present (migrated to Key Vault,
                       local backup retained → signs via KV)
        'kv'         — no local key file at all, cert present (key in KV only)
        'none'       — no cert for this mailbox
    ONLY the default slot is considered: a leftover local key in ANOTHER slot
    must not make a KV-backed mailbox look purely local (the health check would
    otherwise misleadingly report 'Lokaler Schlüssel — nicht in Key Vault' for
    kv+backup mailboxes)."""
    email_low = email.lower().strip()
    user_dir = eigener_ordner(email_low)
    certs_dir = user_dir / "certs"
    slot_dir: Path | None = None
    if certs_dir.exists():
        default_file = user_dir / "default"
        default = default_file.read_text().strip() if default_file.exists() else ""
        if default and (certs_dir / default / "cert.pem").exists():
            slot_dir = certs_dir / default
        else:
            for d in sorted(certs_dir.iterdir()):
                if d.is_dir() and (d / "cert.pem").exists():
                    slot_dir = d
                    break
    if slot_dir is None:  # legacy flat layout
        if (user_dir / "cert.pem").exists():
            slot_dir = user_dir
        else:
            return "none"
    if (slot_dir / "key.pem").exists():
        return "local"
    if (slot_dir / "key.pem.bak").exists():
        return "kv_backup"
    return "kv"


# ── Aggregate list (dashboard / notifications) ────────────────────────────────

def list_certs() -> list[dict]:
    """Return default cert info for all users that have at least one cert."""
    result = []
    if not SMIME_DIR.exists():
        return result
    for user_dir in sorted(SMIME_DIR.iterdir()):
        if not user_dir.is_dir():
            continue
        email = user_dir.name
        if email == "recipients":
            continue
        certs = list_user_certs(email)
        if certs:
            default = next((c for c in certs if c.get("is_default")), certs[0])
            result.append(default)
        elif (user_dir / "cert.pem").exists():
            try:
                cert = x509.load_pem_x509_certificate((user_dir / "cert.pem").read_bytes())
                result.append(_cert_info(cert, email))
            except Exception as exc:
                result.append({"email": email, "error": str(exc),
                               "subject": "–", "expiry": "–", "days_left": 0,
                               "expired": True, "warning": False})
    return result


def store_pem_slot(email: str, cert_chain_pem: bytes, key_pem: bytes) -> dict:
    """
    Import a (PEM cert chain, PEM private key) pair as a new slot.
    The leaf cert (first in chain) is stored as cert.pem, the remaining
    certificates (minus a self-signed root) as chain.pem. Used by ACME, Hub and
    DigiCert.
    The new cert always becomes the default for this user.
    """
    # Extract leaf cert (first PEM block)
    pem_str = cert_chain_pem.decode(errors="replace")
    begin = pem_str.find("-----BEGIN CERTIFICATE-----")
    end = pem_str.find("-----END CERTIFICATE-----")
    if begin == -1 or end == -1:
        raise ValueError("Kein Zertifikat in der PEM-Kette gefunden")
    leaf_pem = pem_str[begin : end + len("-----END CERTIFICATE-----")].encode()

    cert = x509.load_pem_x509_certificate(leaf_pem)
    private_key = schluessel_laden(key_pem)

    email = email.lower().strip()
    slot = _slot_id(cert)
    user_dir = eigener_ordner(email, schreiben=True)
    if (user_dir / "cert.pem").exists() and not (user_dir / "certs").exists():
        _migrate_legacy(email)
    slot_dir = user_dir / "certs" / slot
    slot_dir.mkdir(parents=True, exist_ok=True)
    secure_io.write_secret_bytes(slot_dir / "cert.pem", leaf_pem)
    try:
        alle = x509.load_pem_x509_certificates(cert_chain_pem)
    except Exception:                                          # noqa: BLE001
        alle = []
    _kette_schreiben(slot_dir, cert, alle[1:])
    secure_io.write_secret_bytes(
        slot_dir / "key.pem",
        private_key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, _key_encryption()))
    # ACME renewals always become the new default
    (user_dir / "default").write_text(slot)
    log.info("S/MIME cert (ACME) stored for %s — slot %s", email, slot)
    info = _cert_info(cert, email)
    _protokoll("Zertifikat gespeichert", email, slot, info)
    info["herkunft"] = __import__("zertifikat_herkunft").aktuell()      # für die Meldung an die Administration
    info["slot_id"] = slot
    info["is_default"] = True
    return info


# ── Compat wrappers (used by config export/import) ────────────────────────────

def store_p12(email: str, p12_bytes: bytes, password: str = "") -> dict:
    return store_p12_slot(email, p12_bytes, password)


def delete_cert(email: str) -> None:
    """Delete ALL cert slots for a user."""
    email_low = email.lower().strip()
    user_dir = eigener_ordner(email_low)
    _protokoll("Alle Zertifikate entfernt", email_low)
    certs_dir = user_dir / "certs"
    if certs_dir.exists():
        shutil.rmtree(certs_dir)
    default_file = user_dir / "default"
    if default_file.exists():
        default_file.unlink()
    for name in ("cert.pem", *SCHLUESSELDATEIEN):
        p = user_dir / name
        if p.exists():
            p.unlink()
    if user_dir.exists() and not any(user_dir.iterdir()):
        user_dir.rmdir()
    log.info("All S/MIME certs deleted for %s", email_low)


# ── Recipient public key store (encryption) ───────────────────────────────────

# Woher ein Empfängerzertifikat stammt (Datei `herkunft` neben `cert.pem`).
# Bestand aus Fassungen vor v1.10.115 hat keine. Daran erkennt
# `smime_harvest.bestand_nachpruefen`, was vor der Signaturprüfung
# eingesammelt worden sein KANN — ein Hochladen ist dagegen eine bewusste
# Entscheidung des Administrators.
HERKUENFTE = ("eingesammelt", "freigegeben", "hochgeladen", "wiederhergestellt",
              "bestaetigt")


def store_recipient_cert(email: str, cert_pem: bytes, *, herkunft: str) -> dict:
    from cryptography import x509 as _x509
    if herkunft not in HERKUENFTE:
        raise ValueError(f"unbekannte Herkunft {herkunft!r}")
    cert = _x509.load_pem_x509_certificate(cert_pem)
    user_dir = empfaenger_ordner(email, schreiben=True)
    user_dir.mkdir(parents=True, exist_ok=True)
    existing_path = user_dir / "cert.pem"
    if existing_path.exists():
        try:
            existing = _x509.load_pem_x509_certificate(existing_path.read_bytes())
            if existing.fingerprint(hashes.SHA256()) == cert.fingerprint(hashes.SHA256()):
                log.debug("Recipient S/MIME cert unchanged for %s — skipping", email)
                herkunft_setzen(email, herkunft)
                return _cert_info(cert, email.lower().strip())
        except Exception:
            pass  # korrupte gespeicherte Cert → überschreiben
    secure_io.write_secret_bytes(user_dir / "cert.pem", cert_pem)
    herkunft_setzen(email, herkunft)
    import stats
    stats.increment("certs_harvested")
    log.info("Recipient S/MIME cert stored for %s (new/updated)", email)
    return _cert_info(cert, email.lower().strip())


def herkunft_setzen(email: str, herkunft: str) -> None:
    if herkunft not in HERKUENFTE:
        raise ValueError(f"unbekannte Herkunft {herkunft!r}")
    (empfaenger_ordner(email, schreiben=True) / "herkunft").write_text(herkunft + "\n",
                                                                     encoding="utf-8")


def herkunft(email: str) -> str | None:
    """Herkunft des Empfängerzertifikats; None = vor v1.10.115 gespeichert."""
    p = empfaenger_ordner(email) / "herkunft"
    try:
        return p.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def get_recipient_cert_path(email: str) -> Path | None:
    p = empfaenger_ordner(email) / "cert.pem"
    return p if p.exists() else None


def hat_eigenes_zertifikat(email: str) -> bool:
    """Hält DIESES Gateway für die Adresse selbst ein Signaturzertifikat (samt
    Schlüssel)? Dann ist es ein eigenes Postfach, dessen Schlüssel nur hier liegt."""
    d = eigener_ordner(email)
    return (d / "certs").is_dir() and any((s / "cert.pem").exists() for s in (d / "certs").iterdir()) \
        or (d / "cert.pem").exists()


def verschluesselungs_cert_path(email: str) -> Path | None:
    """Empfängerzertifikat für das VERSCHLÜSSELN — oder None (dann Portal bzw.
    normale Zustellung, wie ohne Zertifikat).

    Für eigene Postfächer, deren Signaturschlüssel dieses Gateway hält, gibt es
    hier KEIN Zertifikat, auch wenn eines im Empfängerbestand liegt (eingesammelt,
    freigegeben, importiert). Grund: Die Eingangsregel
    entschlüsselt nur Post von AUSSEN (FromScope NotInOrganization), und den
    Schlüssel hat der Nutzer auf keinem Gerät — eine intern verschlüsselte Mail
    wäre für ihn nirgends lesbar. Nur hier gebraucht: handler (frühe Prüfung) und
    smime_encrypt; Anzeige und Pflege nutzen get_recipient_cert_path."""
    if hat_eigenes_zertifikat(email):
        return None
    return get_recipient_cert_path(email)


def zertifikat_zustand(email: str, jetzt=None) -> str:
    """EINE Antwort auf „hat Empfänger X ein Zertifikat zum Verschlüsseln“, für Gateway und Add-in:

    * `intern`     — eigenes Postfach, dessen Schlüssel dieses Gateway hält: wird nicht verschlüsselt
    * `fehlt`      — kein Empfängerzertifikat
    * `abgelaufen` — liegt vor, ist aber abgelaufen
    * `da`         — liegt vor und ist gültig

    `da` und `abgelaufen` heißen genau: `verschluesselungs_cert_path` liefert einen Pfad. Handler und
    `smime_encrypt` fragen diesen Pfad, das Add-in diese Funktion."""
    from datetime import datetime, timezone
    if hat_eigenes_zertifikat(email):
        return "intern"
    pfad = verschluesselungs_cert_path(email)
    if pfad is None:
        return "fehlt"
    ablauf = _ablauf_von(pfad)
    if ablauf is not None and ablauf < (jetzt or datetime.now(timezone.utc)):
        return "abgelaufen"
    return "da"


def alle_empfaenger_cert_pfade() -> list[Path]:
    """Pfade aller hinterlegten Empfängerzertifikate.

    Für den CRL-Vorlauf im Tageslauf: Daraus werden die Sperrlisten-Adressen
    gelesen und die Listen im Voraus geholt. Bewusst nur die Pfade — die
    Auswertung gehört nach `crl_check`, nicht hierher.
    """
    if not RECIPIENT_DIR.exists():
        return []
    return [p for p in sorted(RECIPIENT_DIR.glob("*/cert.pem")) if p.is_file()]


def list_recipient_certs() -> list[dict]:
    result = []
    if not RECIPIENT_DIR.exists():
        return result
    for user_dir in sorted(RECIPIENT_DIR.iterdir()):
        cert_path = user_dir / "cert.pem"
        if not cert_path.exists():
            continue
        try:
            from cryptography import x509 as _x509
            cert = _x509.load_pem_x509_certificate(cert_path.read_bytes())
            result.append(_cert_info(cert, user_dir.name))
        except Exception as exc:
            result.append({"email": user_dir.name, "error": str(exc),
                           "subject": "–", "expiry": "–", "days_left": 0,
                           "expired": True, "warning": False})
    return result


def delete_recipient_cert(email: str) -> None:
    p = empfaenger_ordner(email) / "cert.pem"
    for datei in (p, p.parent / "herkunft"):
        if datei.exists():
            datei.unlink()
    d = p.parent
    if d.exists() and not any(d.iterdir()):
        d.rmdir()
    log.info("Recipient S/MIME cert deleted for %s", email)


NUR_LOKAL_GRUND = ("Dieses Zertifikat hat einen EC-Schlüssel, zum Beispiel von CASTLE. Damit kann Azure Key Vault nur signieren, "
                   "keine Mails entschlüsseln. Der Schlüssel bleibt deshalb auf dem Gateway.")


def bleibt_lokal(cert) -> bool:
    """EC-Schlüssel dürfen nicht in den Key Vault: Er kennt für sie nur sign und verify. Danach ließe sich keine Mail an dieses
    Postfach mehr entschlüsseln, im Modus „Strikt“ für immer."""
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
    return not isinstance(cert.public_key(), RSAPublicKey)


async def migrate_key_to_keyvault(email: str, slot_id: str | None = None) -> dict:
    """
    Import the local private key for email into Azure Key Vault,
    then remove the local key file (cert is kept for signing operations).
    If slot_id is given, migrate that specific cert slot; otherwise use the active signing slot.
    Returns {"ok": True, "key_id": "...", "slot_id": "..."} or {"ok": False, "error": "..."}.
    """
    import keyvault as _kv

    if not _kv.is_configured():
        return {"ok": False, "error": "Azure Key Vault ist nicht konfiguriert (KEYVAULT_URL fehlt)"}

    if slot_id:
        email_low = email.lower().strip()
        slot_dir = slot_ordner(email_low, slot_id)
        cert_path = slot_dir / "cert.pem"
        key_path = slot_dir / "key.pem"
        if not cert_path.exists():
            return {"ok": False, "error": f"Zertifikat-Slot '{slot_id}' nicht gefunden"}
        if not key_path.exists():
            return {"ok": False, "error": f"Kein lokaler Schlüssel in Slot '{slot_id}' — bereits migriert?"}
    else:
        paths = get_signing_paths(email)
        if not paths:
            return {"ok": False, "error": "Kein lokaler Schlüssel gefunden"}
        cert_path, key_path = paths
        slot_id = key_path.parent.name
    try:
        if bleibt_lokal(x509.load_pem_x509_certificate(cert_path.read_bytes())):
            return {"ok": False, "nur_lokal": True, "error": NUR_LOKAL_GRUND}
        key_pem = key_path.read_bytes()
    except Exception as exc:
        return {"ok": False, "error": f"Schlüsseldatei konnte nicht gelesen werden: {exc}"}

    try:
        key_id = await _kv.import_rsa_key(email, key_pem)
    except Exception as exc:
        return {"ok": False, "error": f"Key Vault Import fehlgeschlagen: {exc}"}

    import settings_store as _ss
    fallback_mode = _ss.get("KV_KEY_MODE") != "strict"
    if fallback_mode:
        bak_path = key_path.parent / "key.pem.bak"
        try:
            secure_io.write_secret_bytes(bak_path, key_pem)
            bak_path.chmod(0o600)
            log.info("Backup key saved to %s before KV migration", bak_path)
        except Exception as exc:
            log.warning("Could not save backup key for %s slot %s: %s", email, slot_id, exc)

    try:
        key_path.unlink()
        log.info("Local key removed after KV migration for %s slot %s", email, slot_id)
    except Exception as exc:
        log.warning("Could not remove local key for %s slot %s after KV migration: %s", email, slot_id, exc)
        # Migration succeeded — don't fail over cleanup issue
    return {"ok": True, "key_id": key_id, "slot_id": slot_id, "backup_saved": fallback_mode}


def migrate_keys_encryption() -> int:
    """Re-encrypt existing unencrypted key.pem files with SMIME_KEY_PASSWORD."""
    import settings_store
    if settings_store.get("SMIME_KEY_ENCRYPT") is False:
        return 0
    pw = schluessel_passwort()
    if not pw:
        return 0
    count = 0
    if not SMIME_DIR.exists():
        return 0
    for user_dir in SMIME_DIR.iterdir():
        if not user_dir.is_dir():
            continue
        # Check both legacy and new slot locations
        key_paths = [user_dir / n for n in SCHLUESSELDATEIEN]
        certs_dir = user_dir / "certs"
        if certs_dir.exists():
            key_paths += [sd / n for sd in certs_dir.iterdir() if sd.is_dir() for n in SCHLUESSELDATEIEN]
        for key_path in key_paths:
            if not key_path.exists():
                continue
            try:
                key_bytes = key_path.read_bytes()
                try:
                    private_key = load_pem_private_key(key_bytes, password=None)
                except (ValueError, TypeError):
                    continue
                secure_io.write_secret_bytes(
                    key_path,
                    private_key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8,
                                              BestAvailableEncryption(pw.encode()))
                )
                log.info("Migrated key to encrypted storage: %s", key_path)
                count += 1
            except Exception as exc:
                log.warning("Failed to migrate key %s: %s", key_path, exc)
    return count
