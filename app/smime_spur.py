"""Welches Zertifikat hat eine Mail signiert, entschlüsselt oder verschlüsselt? Für die Einzelheiten im Mailprotokoll.

Der Vorgang meldet das Zertifikat dort, wo er es wirklich benutzt hat, und erst nach dem Gelingen. `mail_audit` legt die
Angaben zur Zeile der Mail. Ohne laufende Mail (Zeitplaner, Tests) wird nur die Protokollzeile geschrieben.
"""
from __future__ import annotations

import contextvars
import logging

log = logging.getLogger("smime")

SIGNIERT, ENTSCHLUESSELT, VERSCHLUESSELT = "signiert", "entschluesselt", "verschluesselt"
VAULT, LOKAL, KOPIE = "Key Vault", "Gateway", "Kopie auf dem Gateway"
HOECHSTENS = 20            # je Mail; ein Verteiler mit hunderten Empfängern macht die Zeile sonst riesig

# Hier ging nichts Signiertes oder Verschlüsseltes hinaus, auch wenn ein Schritt davor schon gelungen war.
OHNE_WIRKUNG = frozenset({"portal", "ohne_zertifikat", "smime_encrypt_fehler"})

_mail: contextvars.ContextVar[list | None] = contextvars.ContextVar("smime_spur", default=None)


def beginnen() -> None:
    """Am Anfang jeder Mail (handler.handle_DATA)."""
    _mail.set([])


def ort(key_path) -> str:
    return KOPIE if str(key_path).endswith(".bak") else LOKAL


def merken(art: str, adresse: str, cert_pem: bytes, schluessel: str = "") -> None:
    """Darf eine Mail nie aufhalten: Ein unlesbares Zertifikat ergibt nur keinen Eintrag."""
    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        laden = x509.load_pem_x509_certificate if b"-----BEGIN" in cert_pem else x509.load_der_x509_certificate
        cert = laden(cert_pem)
        name = cert.issuer.get_attributes_for_oid(NameOID.COMMON_NAME)
        e = {"art": art, "adresse": adresse, "bis": cert.not_valid_after_utc.strftime("%Y-%m-%d"),
             "serie": format(cert.serial_number, "X"), "aussteller": str(name[0].value) if name else "", "schluessel": schluessel}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("smime_spur: Zertifikat für %s nicht lesbar: %s", adresse, exc)
        return
    liste = _mail.get()
    viele = liste is not None and len(liste) >= HOECHSTENS
    log.log(logging.DEBUG if viele else logging.INFO, "S/MIME %s: Zertifikat von %s, gültig bis %s, Aussteller %s, Seriennummer %s%s",
             {"entschluesselt": "entschlüsselt", "verschluesselt": "verschlüsselt"}.get(art, art), adresse, e["bis"], e["aussteller"] or "?",
             e["serie"], f", Schlüssel: {schluessel}" if schluessel else "")
    if liste is not None and e not in liste:
        liste.append(e)


def eintraege(aktion: str) -> list[dict]:
    """Angaben für die Protokollzeile dieser Mail."""
    return [] if aktion in OHNE_WIRKUNG else list(_mail.get() or [])
