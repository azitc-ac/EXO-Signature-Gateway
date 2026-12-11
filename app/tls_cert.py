"""TLS-Zertifikat des Listeners bereitstellen — Import aus PFX/PKCS#12.

Der Web-/SMTP-Listener bedient TLS, sobald `cert.pem` existiert (siehe main.py).
Neben Let's Encrypt (HTTP-01, Port 80) soll ein bestehendes Zertifikat
importierbar sein — für Betreiber, die Port 80 nicht öffnen wollen, aber schon
ein passendes Zertifikat haben (auch Wildcard oder interne CA).

Geschrieben werden `cert.pem` (Leaf + Kette) und `key.pem` (Rechte 600), atomar.
Ein importiertes Zertifikat wird gegen den konfigurierten Hostnamen geprüft —
ein Zertifikat, das nicht zum Namen passt, würde beim TLS-Handshake ohnehin
abgelehnt und ist fast immer ein Versehen.
"""
from __future__ import annotations

import functools
from pathlib import Path

import config
import secure_io


def cert_hostnames(cert) -> list[str]:
    """Alle DNS-Namen eines Zertifikats (SAN dNSName + Common Name), klein."""
    from cryptography import x509
    from cryptography.x509.oid import ExtensionOID, NameOID

    namen: list[str] = []
    try:
        san = cert.extensions.get_extension_for_oid(
            ExtensionOID.SUBJECT_ALTERNATIVE_NAME)
        namen += san.value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        pass
    try:
        cn = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
        if cn:
            namen.append(cn[0].value)
    except Exception:                                       # noqa: BLE001
        pass

    out: list[str] = []
    for n in namen:
        n = (n or "").strip().lower()
        if n and n not in out:
            out.append(n)
    return out


# Endungen ohne öffentliches DNS (RFC 6761/6762/8375 und verbreitete interne
# Namen): Let's Encrypt kann dafür nie ausstellen.
_INTERNE_ENDUNGEN = {"local", "lan", "internal", "intranet", "corp", "home", "localdomain",
                     "localhost", "test", "invalid", "example", "home.arpa", "private"}


def intern_grund(host: str) -> str:
    """'' für einen Namen, für den Let's Encrypt ausstellen kann, sonst der
    Hinweis, warum nicht — mit dem Weg, der stattdessen trägt (PFX)."""
    name = (host or "").strip().lower().rstrip(".")
    if name.startswith("*."):
        name = name[2:]
    if not name:
        return ""
    teile = name.split(".")
    intern = (len(teile) < 2
              or teile[-1] in _INTERNE_ENDUNGEN
              or ".".join(teile[-2:]) in _INTERNE_ENDUNGEN)
    if not intern:
        return ""
    return (f"„{host.strip()}“ ist kein öffentlicher Name — dafür stellt Let's Encrypt "
            f"nicht aus. Nimm stattdessen „Vorhandenes Zertifikat importieren (PFX)“, "
            f"etwa von deiner internen CA, oder einen öffentlichen Namen.")


@functools.lru_cache(maxsize=1)
def _oeffentliche_ca_namen() -> frozenset:
    """Subjects der öffentlich vertrauten Stammzertifikate (certifi — dieselbe
    Liste, gegen die requests im Gateway prüft; Browser haben eigene, im Kern
    gleiche Listen)."""
    import certifi
    import warnings
    from cryptography import x509
    with open(certifi.where(), "rb") as f, warnings.catch_warnings():
        warnings.simplefilter("ignore")        # Altbestand mit negativer Seriennummer
        return frozenset(c.subject for c in x509.load_pem_x509_certificates(f.read()))


def _name(n) -> str:
    from cryptography.x509.oid import NameOID
    werte = n.get_attributes_for_oid(NameOID.COMMON_NAME) or \
        n.get_attributes_for_oid(NameOID.ORGANIZATION_NAME)
    return str(werte[0].value) if werte else n.rfc4514_string()


def aussteller(cert, kette=()) -> dict:
    """Wer hat ausgestellt, und kennt ein Browser diese CA von sich aus?

    Öffentlich, wenn der Aussteller des Zertifikats oder eines Kettenglieds
    ein öffentlich vertrautes Stammzertifikat ist. Selbst signiert oder eine
    interne CA → nicht öffentlich: Browser und prüfende Geräte warnen, bis das
    Stammzertifikat dort verteilt ist.
    """
    bekannt = _oeffentliche_ca_namen()
    glieder = [cert, *kette]
    oeffentlich = any(g.issuer in bekannt or g.subject in bekannt for g in glieder) \
        and cert.issuer != cert.subject
    wurzel = glieder[-1]
    return {"aussteller": _name(cert.issuer),
            "stamm": _name(wurzel.issuer),
            "oeffentlich": bool(oeffentlich)}


def ca_hinweis(info: dict) -> str:
    """Hinweistext für eine nicht öffentliche CA, sonst ''."""
    if info.get("oeffentlich", True):
        return ""
    return (f"Ausgestellt von {info.get('aussteller')} — keine öffentlich vertraute CA. "
            f"Verteile das Stammzertifikat ({info.get('stamm')}) an die Arbeitsplätze "
            f"(z. B. per Gruppenrichtlinie), sonst zeigt der Browser nach dem Wechsel "
            f"auf HTTPS eine Zertifikatswarnung.")


def host_matches(host: str, namen: list[str]) -> bool:
    """Passt der Hostname zu einem der Zertifikatsnamen? Wildcard genau eine Ebene."""
    host = (host or "").strip().lower()
    if not host:
        return False
    for n in namen:
        if n == host:
            return True
        if n.startswith("*.") and "." in host and host.split(".", 1)[1] == n[2:]:
            return True
    return False


def _write_atomar(pfad: Path, daten: bytes, rechte: int) -> None:
    """Atomar über secure_io (eindeutige Temp-Datei je Aufruf, Rechte VOR dem Umbenennen):
    das Zertifikat öffentlich (644), alles andere als Geheimnis (600)."""
    if rechte == 0o644:
        secure_io.write_public_bytes(pfad, daten)
    else:
        secure_io.write_secret_bytes(pfad, daten)


def install_pfx(pfx_bytes: bytes, password: str, expected_host: str = "",
                allow_mismatch: bool = False) -> dict:
    """PFX entpacken, gegen `expected_host` prüfen und als cert.pem/key.pem ablegen.

    Der Hostname-Abgleich (`host_matches`) folgt RFC 6125: ein Wildcard `*.x`
    deckt genau EINE Ebene ab (`a.x`, nicht `a.b.x`) — dieselbe Regel, nach der
    ein Browser das Zertifikat später akzeptiert oder ablehnt. Passt es nicht,
    wird der Import abgelehnt, ES SEI DENN `allow_mismatch` — dann importiert der
    Betreiber bewusst (z.B. Zugriff hinter einem Proxy oder per IP) und die
    Nichtübereinstimmung kommt als `warnung` zurück statt als Fehler.

    Wirft `ValueError` bei ungültigem PFX, fehlendem Schlüssel oder (ohne
    Übergehen) Hostname-Nichtübereinstimmung. Gibt `{hostnames, not_after,
    warnung, aussteller, stamm, oeffentlich, ca_hinweis}` zurück.
    """
    from cryptography.hazmat.primitives.serialization import (
        pkcs12, Encoding, PrivateFormat, NoEncryption)

    pw = password.encode() if password else None
    try:
        key, cert, chain = pkcs12.load_key_and_certificates(pfx_bytes, pw)
    except Exception as exc:                                # noqa: BLE001
        raise ValueError(f"PFX nicht lesbar (falsches Passwort?): {exc}") from exc
    if key is None or cert is None:
        raise ValueError("PFX enthält kein Zertifikat mit privatem Schlüssel.")

    namen = cert_hostnames(cert)
    warnung = ""
    if expected_host and not host_matches(expected_host, namen):
        meldung = (f"Zertifikat passt nicht zum Hostnamen {expected_host!r} "
                   f"(enthält: {', '.join(namen) or 'keine DNS-Namen'}).")
        if not allow_mismatch:
            raise ValueError(meldung + " Ein Browser würde es hier ebenfalls "
                             "ablehnen. Ist der Import trotzdem gewollt, die "
                             "Option 'Prüfung übergehen' aktivieren.")
        warnung = meldung

    cert_pem = cert.public_bytes(Encoding.PEM) + b"".join(
        c.public_bytes(Encoding.PEM) for c in (chain or []))
    key_pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())

    _write_atomar(Path(config.SMTP_TLS_CERT), cert_pem, 0o644)
    _write_atomar(Path(config.SMTP_TLS_KEY), key_pem, 0o600)

    herkunft = aussteller(cert, chain or [])
    return {"hostnames": namen, "warnung": warnung,
            "not_after": cert.not_valid_after_utc.isoformat(),
            **herkunft, "ca_hinweis": ca_hinweis(herkunft)}
