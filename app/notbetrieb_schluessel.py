"""Verschlüsselung der Notbetrieb-Kopie (Schatten) auf der Platte.

Die Kopie (`notbetrieb/schatten.db` und je Mail eine `.eml`) enthält Mails, Kontakte, Termine. Dateirechte
(600/700) schützen nicht vor einem gestohlenen Datenträger, einem Abbild der VM oder einem Backup des Hosts.
Deshalb liegt nichts davon im Klartext auf der Platte:

* **Datenschlüssel** (32 Zufallsbytes) — nur im Arbeitsspeicher (`_dek`). Er steht nie auf der Platte, in
  keinem Protokoll, in keinem Backup (`notbetrieb/` ist ohnehin vom Backup ausgenommen).
* **Umschläge** in `notbetrieb/schluessel.json` (600): derselbe Datenschlüssel, einmal von der
  **Passphrase** (scrypt + AES-GCM) und — wenn ein Key Vault eingerichtet ist — einmal vom **Key-Vault-Schlüssel**
  `notbetrieb-kek` (RSA-OAEP-256, wrapKey/unwrapKey) umhüllt. Beim Start entpackt das Gateway ihn selbst über den
  Key Vault. Geht das nicht (Vault weg, Zugriff entzogen), bleibt die Kopie **gesperrt**: Es wird nichts mehr
  geschrieben, auch nicht still unverschlüsselt (fail-closed); die Aufgabe „Passphrase eingeben“ erscheint.
* **Mails**: je `.eml` AES-256-GCM (`NBE1` + Nonce + Chiffrat, der Dateiname ist authentifizierte Zusatzdaten —
  eine vertauschte Datei fällt auf).
* **Datenbank**: SQLCipher (AES-256), Schlüssel per HKDF aus dem Datenschlüssel.

Die Passphrase wird beim Einrichten einmal angezeigt (zum Ausdrucken/Ablegen) und nirgends gespeichert; geprüft
wird sie mit `pruefen_passphrase` (Probe-Entschlüsselung, ändert nichts).
"""
from __future__ import annotations

import base64
import json
import logging
import os
import secrets
import threading
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

import config
import secure_io

log = logging.getLogger(__name__)

MAGIE = b"NBE1"
SQLITE_KOPF = b"SQLite format 3\x00"
KEK_NAME = "notbetrieb-kek"
_SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}

_lock = threading.RLock()
_dek: bytes | None = None


class Gesperrt(RuntimeError):
    """Die Kopie ist verschlüsselt und der Datenschlüssel liegt nicht im Speicher."""


def _wurzel() -> Path:
    return Path(config.DATA_DIR) / "notbetrieb"


def _pfad() -> Path:
    return _wurzel() / "schluessel.json"


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


# ── Zustand ──────────────────────────────────────────────────────────────────

def eingerichtet() -> bool:
    return _pfad().is_file()


def entsperrt() -> bool:
    return _dek is not None


def zustand() -> str:
    """`nicht_eingerichtet` | `gesperrt` | `entsperrt` — EINE Quelle für Aufgabe, Abnahme und Oberfläche."""
    if entsperrt():
        return "entsperrt"            # der Schlüssel ist nur nach Einrichten oder Entsperren im Speicher
    return "gesperrt" if eingerichtet() else "nicht_eingerichtet"


def vergessen() -> None:
    """Datenschlüssel aus dem Speicher nehmen (Tests, Beenden)."""
    global _dek
    with _lock:
        _dek = None


def _umschlaege() -> dict:
    return json.loads(_pfad().read_text(encoding="utf-8"))


def hat_keyvault_umschlag() -> bool:
    return eingerichtet() and bool(_umschlaege().get("keyvault"))


# ── Umhüllen ─────────────────────────────────────────────────────────────────

def _kdf(passphrase: str, salz: bytes) -> bytes:
    return Scrypt(salt=salz, length=32, **_SCRYPT).derive(passphrase.encode("utf-8"))


def _mit_passphrase_umhuellen(dek: bytes, passphrase: str) -> dict:
    salz, nonce = os.urandom(16), os.urandom(12)
    return {"salz": _b64(salz), "nonce": _b64(nonce), "n": _SCRYPT["n"],
            "ct": _b64(AESGCM(_kdf(passphrase, salz)).encrypt(nonce, dek, b"nbe-dek"))}


def _passphrase_oeffnen(umschlag: dict, passphrase: str) -> bytes:
    salz = _unb64(umschlag["salz"])
    schluessel = Scrypt(salt=salz, length=32, n=int(umschlag.get("n", _SCRYPT["n"])),
                        r=_SCRYPT["r"], p=_SCRYPT["p"]).derive(passphrase.strip().encode("utf-8"))
    return AESGCM(schluessel).decrypt(_unb64(umschlag["nonce"]), _unb64(umschlag["ct"]), b"nbe-dek")


def neue_passphrase() -> str:
    """Sechs Gruppen zu je fünf Zeichen ohne Verwechslungszeichen — zum Abtippen von Papier."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(6))


# ── Key Vault (wrapKey/unwrapKey) ────────────────────────────────────────────

def _kv_aufruf(pfad: str, koerper: dict | None = None, methode: str = "POST") -> dict:
    """Synchroner Aufruf an den Key Vault; wirft RuntimeError mit lesbarem Text."""
    import asyncio

    import httpx

    import keyvault

    if not keyvault.is_configured():
        raise RuntimeError("Kein Key Vault eingerichtet")
    token = asyncio.run(keyvault._get_kv_token())
    if not token:
        raise RuntimeError("Key-Vault-Token nicht erhältlich")
    r = httpx.request(methode, f"{keyvault.vault_url()}/{pfad}?api-version={keyvault._KV_API}", json=koerper,
                      headers={"Authorization": f"Bearer {token}"}, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"Key Vault HTTP {r.status_code}: {r.text[:200]}")
    return r.json()


def _kv_schluessel_sichern() -> None:
    """Legt `notbetrieb-kek` an, wenn es ihn nicht gibt. `create` auf einen vorhandenen Namen erzeugte jedes Mal
    eine neue Version — deshalb erst nachsehen."""
    try:
        _kv_aufruf(f"keys/{KEK_NAME}", methode="GET")
        return
    except RuntimeError as exc:
        if "HTTP 404" not in str(exc):
            raise RuntimeError(f"Key-Vault-Schlüssel nicht lesbar: {exc}") from exc
    try:
        _kv_aufruf(f"keys/{KEK_NAME}/create", {"kty": "RSA", "key_size": 2048, "key_ops": ["wrapKey", "unwrapKey"]})
    except RuntimeError as exc:
        raise RuntimeError(f"Key-Vault-Schlüssel nicht anlegbar: {exc}") from exc


def _kv_umhuellen(dek: bytes) -> dict:
    """Legt bei Bedarf den Schlüssel `notbetrieb-kek` an (wrapKey/unwrapKey, nicht exportierbar) und umhüllt."""
    _kv_schluessel_sichern()
    antwort = _kv_aufruf(f"keys/{KEK_NAME}/wrapkey", {"alg": "RSA-OAEP-256", "value": base64.urlsafe_b64encode(dek).decode().rstrip("=")})
    return {"kid": antwort["kid"], "ct": antwort["value"]}


def _kv_oeffnen(umschlag: dict) -> bytes:
    kid = umschlag["kid"].split("/keys/", 1)[1]
    antwort = _kv_aufruf(f"keys/{kid}/unwrapkey", {"alg": "RSA-OAEP-256", "value": umschlag["ct"]})
    wert = antwort["value"]
    return base64.urlsafe_b64decode(wert + "=" * (-len(wert) % 4))


# ── Einrichten / Entsperren ──────────────────────────────────────────────────

def _umschlaege_schreiben(daten: dict) -> None:
    secure_io.ensure_dir(_wurzel())
    secure_io.write_secret_json(_pfad(), daten)


def einrichten() -> dict:
    """Erzeugt den Datenschlüssel, umhüllt ihn und schaltet die Kopie frei. Gibt `{passphrase, keyvault}` zurück —
    die Passphrase wird NUR hier sichtbar. Bereits Eingerichtetes wird nie überschrieben (die Kopie wäre sonst
    unlesbar)."""
    global _dek
    with _lock:
        if eingerichtet():
            raise RuntimeError("Die Verschlüsselung ist bereits eingerichtet")
        dek = os.urandom(32)
        passphrase = neue_passphrase()
        daten = {"version": 1, "passphrase": _mit_passphrase_umhuellen(dek, passphrase), "keyvault": None}
        kv_fehler = ""
        try:
            daten["keyvault"] = _kv_umhuellen(dek)
        except Exception as exc:                                  # noqa: BLE001 — ohne Vault bleibt die Passphrase
            kv_fehler = str(exc)[:200]
            log.info("notbetrieb: Key-Vault-Umschlag nicht angelegt — %s", kv_fehler)
        _umschlaege_schreiben(daten)
        _dek = dek
        migrieren()
    return {"passphrase": passphrase, "keyvault": daten["keyvault"] is not None, "keyvault_fehler": kv_fehler}


def entsperren_keyvault() -> bool:
    global _dek
    with _lock:
        if _dek is not None:
            return True
        if not eingerichtet():
            return False
        kv = _umschlaege().get("keyvault")
        if not kv:
            return False
        try:
            _dek = _kv_oeffnen(kv)
        except Exception as exc:                                  # noqa: BLE001
            log.warning("notbetrieb: Datenschlüssel über den Key Vault nicht entpackbar — %s", str(exc)[:200])
            return False
        migrieren()
        return True


def entsperren(passphrase: str) -> bool:
    global _dek
    with _lock:
        if not eingerichtet():
            return False
        try:
            _dek = _passphrase_oeffnen(_umschlaege()["passphrase"], passphrase)
        except Exception:                                         # noqa: BLE001 — falsche Passphrase
            return False
        migrieren()
        return True


def passphrase_bestaetigt() -> bool:
    """Hat jemand die Passphrase schon einmal eingegeben und damit gezeigt, dass er sie hat?"""
    return eingerichtet() and bool(_umschlaege().get("passphrase_bestaetigt"))


def passphrase_bestaetigen(passphrase: str) -> bool:
    """Probe-Entschlüsselung wie `pruefen_passphrase`; gelingt sie, wird das mit Zeitpunkt festgehalten (nur die
    Tatsache, nie die Passphrase). Die übrigen Umschläge der Datei bleiben unangetastet."""
    import time
    if not pruefen_passphrase(passphrase):
        return False
    with _lock:
        daten = _umschlaege()
        daten["passphrase_bestaetigt"] = time.time()
        _umschlaege_schreiben(daten)
    return True


def passphrase_neu_setzen() -> str:
    """Neue Passphrase für den vorhandenen Datenschlüssel — nur im entsperrten Zustand (sonst gibt es den Schlüssel
    nicht, den sie umhüllen soll). Ersetzt NUR den Passphrase-Umschlag und setzt „bestätigt“ zurück; alle anderen
    Einträge der Datei (auch ein früherer Key-Vault-Umschlag) bleiben unverändert. Die neue Passphrase steht nur
    im Rückgabewert."""
    global _dek
    with _lock:
        if not eingerichtet():
            raise RuntimeError("Die Verschlüsselung ist noch nicht eingerichtet")
        if _dek is None:
            raise RuntimeError("Die Kopie ist gesperrt: Erst die bisherige Passphrase eingeben")
        passphrase = neue_passphrase()
        daten = _umschlaege()
        daten["passphrase"] = _mit_passphrase_umhuellen(_dek, passphrase)
        daten["passphrase_bestaetigt"] = None
        _umschlaege_schreiben(daten)
    return passphrase


def pruefen_passphrase(passphrase: str) -> bool:
    """Probe-Entschlüsselung: stimmt die abgelegte Passphrase? Ändert den Zustand nicht."""
    try:
        return len(_passphrase_oeffnen(_umschlaege()["passphrase"], passphrase)) == 32
    except Exception:                                             # noqa: BLE001
        return False


def automatisch_entsperren() -> str:
    """Beim Start und im Takt: über den Key Vault versuchen. Gibt den Zustand zurück."""
    if eingerichtet() and not entsperrt():
        entsperren_keyvault()
    return zustand()


# ── Nutzung ──────────────────────────────────────────────────────────────────

def _schluessel() -> bytes:
    if _dek is None:
        raise Gesperrt("Die Kopie des Ausfallschutzes ist gesperrt — Passphrase eingeben")
    return _dek


def datenbank_schluessel() -> str:
    """Hex-Schlüssel für SQLCipher (`PRAGMA key = "x'…'"`)."""
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"nbe-db").derive(_schluessel()).hex()


def verschluesseln(pfad: Path | str, daten: bytes) -> bytes:
    nonce = os.urandom(12)
    return MAGIE + nonce + AESGCM(_schluessel()).encrypt(nonce, daten, Path(pfad).name.encode())


def entschluesseln(pfad: Path | str, blob: bytes) -> bytes:
    if not blob.startswith(MAGIE):
        return blob                                    # Altbestand im Klartext: wird beim Einrichten umgestellt
    return AESGCM(_schluessel()).decrypt(blob[4:16], blob[16:], Path(pfad).name.encode())


def lesen(pfad: Path | str) -> bytes:
    return entschluesseln(pfad, Path(pfad).read_bytes())


def schreiben(pfad: Path | str, daten: bytes) -> None:
    secure_io.write_secret_bytes(Path(pfad), verschluesseln(pfad, daten))


def klartext_dateien() -> list[Path]:
    """Dateien der Kopie, die NICHT verschlüsselt sind (Altbestand oder Fehler) — für Migration und Abnahme."""
    w = _wurzel()
    aus: list[Path] = []
    for p in sorted((w / "mime").rglob("*.eml")) if (w / "mime").is_dir() else []:
        with open(p, "rb") as f:
            if f.read(4) != MAGIE:
                aus.append(p)
    db = w / "schatten.db"
    if db.is_file():
        with open(db, "rb") as f:
            if f.read(16) == SQLITE_KOPF:
                aus.append(db)
    return aus


def kopie_vorhanden() -> bool:
    """Liegt überhaupt eine Kopie (Datenbank oder Mails) auf dem Datenträger? Billig: bricht beim ersten Fund ab."""
    w = _wurzel()
    return (w / "schatten.db").is_file() or ((w / "mime").is_dir() and any((w / "mime").rglob("*.eml")))


def _stand_klartext_pfad() -> Path:
    return _wurzel() / "klartext_stand.json"


def klartext_stand() -> dict:
    """Ergebnis der letzten Zählung: `{ts, anzahl, mails, datenbank}` oder `{}`. Enthält keinen Schlüssel."""
    try:
        return json.loads(_stand_klartext_pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def klartext_pruefen() -> dict:
    """Takt: zählt die unverschlüsselten Dateien der Kopie und hält das Ergebnis fest; Abnahme und Aufgabe LESEN es
    nur (sie laufen bei jedem Seitenaufbau, die Zählung öffnet jede Datei). Ohne Kopie wird nichts geschrieben."""
    import time
    dateien = klartext_dateien()
    stand = {"ts": time.time(), "anzahl": len(dateien),
             "mails": sum(1 for p in dateien if p.suffix == ".eml"),
             "datenbank": any(p.name == "schatten.db" for p in dateien)}
    if _wurzel().is_dir():
        secure_io.write_secret_json(_stand_klartext_pfad(), stand)
    return stand


def klartext_takt() -> dict:
    """Ein Durchgang des Takts: im entsperrten Zustand Klartext-Reste verschlüsseln (idempotent), danach zählen.
    Gesperrt oder nicht eingerichtet bleibt der Klartext liegen — er wird gemeldet, nie still verändert."""
    if entsperrt() and klartext_dateien():
        try:
            migrieren()
        except Exception as exc:                                  # noqa: BLE001 — gemeldet über die Zählung
            log.warning("notbetrieb: Klartext-Reste nicht verschlüsselt: %s", str(exc)[:200])
    return klartext_pruefen()


def _lokale_ungesichert() -> int:
    """Im Notbetrieb entstandene Mails, die noch nicht nach Exchange zurückgespielt sind — sie gibt es NUR in der
    Kopie. Wirft `Gesperrt`, wenn die Datenbank verschlüsselt und nicht entsperrt ist (dann ist es unbekannt)."""
    import sqlite3
    db = _wurzel() / "schatten.db"
    if not db.is_file():
        return 0
    abfrage = "SELECT COUNT(*) FROM mails WHERE herkunft = 'lokal' AND zurueck IS NULL"
    with open(db, "rb") as f:
        klar = f.read(16) == SQLITE_KOPF
    try:
        if klar:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        else:
            import sqlcipher3
            con = sqlcipher3.connect(str(db))
            con.execute(f"PRAGMA key = \"x'{datenbank_schluessel()}'\"")
        try:
            return int(con.execute(abfrage).fetchone()[0])
        finally:
            con.close()
    except (sqlite3.OperationalError, sqlite3.DatabaseError) as exc:
        if "no such table" in str(exc):
            return 0
        raise


def verwerfen() -> dict:
    """Kopie (Datenbank und Mails) löschen; sie baut sich beim nächsten Abgleich aus Exchange neu auf. Die
    Schlüssel-Umschläge (`schluessel.json`) bleiben. Verweigert, solange der Notfall ausgerufen ist oder Mails
    in der Kopie liegen, die nur dort existieren (noch nicht nach Exchange zurückgespielt), und wenn das nicht
    feststellbar ist (verschlüsselt und gesperrt)."""
    import shutil
    import notbetrieb
    with _lock:
        if notbetrieb.ausgerufen():
            raise RuntimeError("Der Notfall ist ausgerufen: Die Kopie wird gebraucht und nicht verworfen.")
        try:
            offen = _lokale_ungesichert()
        except Gesperrt:
            raise RuntimeError("Die Kopie ist gesperrt: Erst die Passphrase eingeben, damit geprüft werden kann, ob "
                               "sie Post enthält, die nur dort liegt.") from None
        if offen:
            raise RuntimeError(f"In der Kopie liegen {offen} im Notbetrieb entstandene Mails, die noch nicht nach "
                               "Exchange zurückgespielt sind. Erst zurückspielen, dann verwerfen.")
        with notbetrieb._lock:
            w = _wurzel()
            n_mails = sum(1 for _ in (w / "mime").rglob("*.eml")) if (w / "mime").is_dir() else 0
            if (w / "mime").is_dir():
                shutil.rmtree(w / "mime")
            db = w / "schatten.db"
            hatte_db = db.is_file()
            for name in ("", "-wal", "-shm", "-journal"):
                db.with_name(db.name + name).unlink(missing_ok=True)
        stand = klartext_pruefen()
    log.warning("notbetrieb: Kopie verworfen (%d Mails, Datenbank %s)", n_mails, "ja" if hatte_db else "nein")
    return {"mails": n_mails, "datenbank": hatte_db, "stand": stand}


def migrieren() -> dict:
    """Bestehende Klartext-Kopien verschlüsseln: erst die Mails (je Datei atomar), dann die Datenbank
    (`sqlcipher_export` in eine neue Datei, die die alte ersetzt). Idempotent; wirft `Gesperrt` ohne Schlüssel."""
    import sqlcipher3

    _schluessel()
    mails = 0
    for p in klartext_dateien():
        if p.suffix == ".eml":
            schreiben(p, p.read_bytes())
            mails += 1
    db = _wurzel() / "schatten.db"
    db_umgestellt = False
    if db in klartext_dateien():
        neu = db.with_name("schatten.db.neu")
        neu.unlink(missing_ok=True)
        alt = sqlcipher3.connect(str(db))
        try:
            version = alt.execute("PRAGMA user_version").fetchone()[0]
            alt.execute(f"ATTACH DATABASE '{neu}' AS enc KEY \"x'{datenbank_schluessel()}'\"")
            alt.execute("SELECT sqlcipher_export('enc')")
            alt.execute(f"PRAGMA enc.user_version = {int(version)}")
            alt.execute("DETACH DATABASE enc")
        finally:
            alt.close()
        secure_io.harden_file(neu)
        neu.replace(db)
        for zusatz in ("-wal", "-shm", "-journal"):
            db.with_name(db.name + zusatz).unlink(missing_ok=True)
        db_umgestellt = True
    return {"mails": mails, "datenbank": db_umgestellt}


# ── Key-Vault-Recht: Probe und Nachrüsten ────────────────────────────────────

def _probe_pfad() -> Path:
    return _wurzel() / "kv_probe.json"


def kv_stand() -> dict:
    """Ergebnis der letzten Probe: `{ts, ok, text}` oder `{}` — liegt neben der Kopie, enthält keinen Schlüssel."""
    try:
        return json.loads(_probe_pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def kv_probe() -> tuple[bool, str]:
    """Probe wrap/unwrap mit `notbetrieb-kek`: Besitzt die App das Recht, und stimmt, was zurückkommt? Nutzt
    Zufallsbytes, nie den Datenschlüssel. Legt den Schlüssel an, wenn er fehlt (Recht „create“ gehört dazu).
    Das Ergebnis wird für Abnahme und Aufgabe festgehalten."""
    import time
    try:
        _kv_schluessel_sichern()
        probe = os.urandom(32)
        umschlag = _kv_umhuellen_roh(probe)
        ok = _kv_oeffnen(umschlag) == probe
        text = "Schlüssel wrap/unwrap erfolgreich." if ok else "Rückgabe weicht ab."
    except Exception as exc:                                      # noqa: BLE001
        ok, text = False, str(exc)[:200]
    secure_io.ensure_dir(_wurzel())
    secure_io.write_secret_json(_probe_pfad(), {"ts": time.time(), "ok": ok, "text": text})
    return ok, text


def _kv_umhuellen_roh(daten: bytes) -> dict:
    antwort = _kv_aufruf(f"keys/{KEK_NAME}/wrapkey", {"alg": "RSA-OAEP-256",
                                                       "value": base64.urlsafe_b64encode(daten).decode().rstrip("=")})
    return {"kid": antwort["kid"], "ct": antwort["value"]}


def kv_nachruesten() -> dict:
    """Bei entsperrter Kopie den Key-Vault-Umschlag nachholen (oder erneuern) — der Weg für Installationen, die ohne
    Vault oder ohne Recht eingerichtet wurden. Wirft RuntimeError, wenn der Vault nicht erreichbar ist."""
    with _lock:
        if not eingerichtet() or _dek is None:
            raise RuntimeError("Erst die Verschlüsselung einrichten bzw. mit der Passphrase entsperren")
        daten = _umschlaege()
        daten["keyvault"] = _kv_umhuellen(_dek)
        _umschlaege_schreiben(daten)
    ok, text = kv_probe()
    return {"ok": ok, "text": text}


def kv_probe_faellig(max_alter_h: float = 24.0) -> bool:
    import time
    st = kv_stand()
    return not st or time.time() - float(st.get("ts") or 0) > max_alter_h * 3600
