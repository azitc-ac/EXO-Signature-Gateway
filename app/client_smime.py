"""Post, die der Absender selbst verschlüsselt oder S/MIME-signiert hat.

Das Gateway darf sie weder mit Vorlage und Signatur versehen noch neu signieren: Eine Änderung zerstört die
Signatur des Absenders, und eine Verschlüsselung ist für den Empfänger nur lesbar, solange die Hülle
(`application/pkcs7-mime`) die Nachricht bleibt. Exchange liefert solche Post je nach Weg als eigene Hülle,
als multipart mit `smime.p7m`-Teil oder als TNEF (winmail.dat) mit der Hülle als Anhang an.
"""
from __future__ import annotations

import email
import email.message

VERSCHLUESSELT = "vom Absender verschlüsselt"
SIGNIERT = "vom Absender S/MIME-signiert"
SMIME = "vom Absender mit S/MIME versehen"

_PKCS7 = ("application/pkcs7-mime", "application/x-pkcs7-mime")


def _name(teil) -> str:
    try:
        return (teil.get_filename() or "").lower()
    except Exception:                                       # noqa: BLE001
        return ""


def _huelle_grund(content_type: str, smime_type: str, name: str) -> str:
    """Grund für einen einzelnen Teil (leer: keine S/MIME-Hülle)."""
    if content_type in _PKCS7:
        if smime_type == "enveloped-data":
            return VERSCHLUESSELT
        if smime_type in ("signed-data", "certs-only"):
            return SIGNIERT
        return VERSCHLUESSELT if (name.endswith(".p7m") or not smime_type) else SMIME
    if name.endswith(".p7m"):
        return SMIME
    return ""


def _teil_grund(teil, content_type: str) -> str:
    """Grund für einen Teil einer multipart-Mail; ein .p7m-Anhang ohne smime-type wird nach seinem Inhalt benannt."""
    g = _huelle_grund(content_type, (teil.get_param("smime-type") or "").lower(), _name(teil))
    if g == SMIME:
        try:
            daten = teil.get_payload(decode=True)
        except Exception:                                   # noqa: BLE001
            daten = None
        if daten:
            return _cms_art(daten)
    return g


def _cms_art(daten) -> str:
    """Grund nach dem Inhalt einer CMS-Hülle (DER): enveloped → verschlüsselt, signed → signiert, sonst SMIME.
    Klar signierte Mails legt Exchange als Anhang smime.p7m ab, der keine CMS-Hülle ist, sondern der ganze
    multipart/signed-Teil samt Kopfzeilen (MS-OXOSMIME)."""
    try:
        teil = email.message_from_bytes(bytes(daten))
        if teil.get_content_type() == "multipart/signed":
            return SIGNIERT
    except Exception:                                       # noqa: BLE001
        pass
    try:
        from asn1crypto import cms
        art = cms.ContentInfo.load(bytes(daten))["content_type"].native
    except Exception:                                       # noqa: BLE001
        return SMIME
    if art == "enveloped_data":
        return VERSCHLUESSELT
    if art == "signed_data":
        return SIGNIERT
    return SMIME


def _tnef_grund(teil) -> str:
    """TNEF-Anhang mit S/MIME-Hülle (smime.p7m, Typ pkcs7-mime)?"""
    try:
        from tnefparse import TNEF
        daten = teil.get_payload(decode=True)
        if not daten:
            return ""
        for att in TNEF(daten).attachments or []:
            name = (getattr(att, "name", None) or "").lower()
            mime = ""
            try:
                import mail_processor
                mime = (mail_processor._tnef_attr(att, 0x370E) or "").strip().lower()
                name = name or (mail_processor._tnef_attr(att, 0x3707) or "").lower()
            except Exception:                               # noqa: BLE001
                pass
            if mime in _PKCS7 or mime == "multipart/signed" or name.endswith(".p7m"):
                daten = getattr(att, "data", None)
                return _cms_art(daten) if daten else SMIME
    except Exception:                                       # noqa: BLE001
        return ""
    return ""


def oberste_ebene(msg: email.message.Message) -> str:
    """Nur die oberste Ebene: pkcs7-mime oder multipart/signed (pkcs7). Für Post ohne weitere Struktur."""
    ct = msg.get_content_type().lower()
    if ct in _PKCS7:
        art = (msg.get_param("smime-type") or "").lower()
        if art not in ("enveloped-data", "signed-data", "certs-only"):
            try:                                            # ohne eindeutige Angabe zählt der Inhalt
                return _cms_art(msg.get_payload(decode=True) or b"")
            except Exception:                               # noqa: BLE001
                return SMIME
        return _huelle_grund(ct, art, _name(msg))
    if ct == "multipart/signed" and "pkcs7" in (msg.get_param("protocol") or "").lower():
        return SIGNIERT
    return ""


def grund(msg: email.message.Message) -> str:
    """Leer, wenn die Post vom Gateway bearbeitet werden darf. Sonst der Grund fürs Durchreichen:
    pkcs7-mime oben, multipart/signed oben, ein Teil mit pkcs7-mime/.p7m oder ein TNEF-Anhang mit Hülle."""
    oben = oberste_ebene(msg)
    if oben:
        return oben
    for teil in msg.walk():
        if teil is msg:
            continue
        ct = teil.get_content_type().lower()
        if ct == "application/ms-tnef":
            g = _tnef_grund(teil)
        elif ct == "multipart/signed":
            g = SIGNIERT if "pkcs7" in (teil.get_param("protocol") or "").lower() else ""
        else:
            g = _teil_grund(teil, ct)
        if g:
            return g
    return ""


def hat_einladung(msg: email.message.Message) -> bool:
    """Ist die Mail SELBST eine Einladung, Absage oder Antwort darauf? Eine nur angehängte Kalenderdatei oder eine
    Einladung in einer angehängten Mail zählt nicht: Das ist gewöhnliche Post mit Anhang, für sie gelten Signatur und
    Verschlüsselungsregeln. Eine Einladung nennt den Vorgang im Kopf (`method=REQUEST`, RFC 6047) oder steht als Fassung
    des Textes da; Mailprogramme hängen eine Datei ohne `method` und mit `Content-Disposition: attachment` an."""
    if msg.get_content_type().lower() == "text/calendar":
        return bool(msg.get_param("method")) or msg.get_content_disposition() != "attachment"
    if msg.get_content_maintype().lower() == "message" or not msg.is_multipart():
        return False
    return any(hat_einladung(t) for t in msg.get_payload())


def ist_termin(msg: email.message.Message) -> bool:
    """Termin, Einladung oder Antwort darauf, auch in einer Signatur des Absenders verpackt: offen, in der CMS-Hülle oder als
    TNEF-Anhang. Im Zweifel (nicht lesbar) False."""
    if "calendarmessage" in str(msg.get("Content-Class") or "").lower() or hat_einladung(msg):
        return True
    for teil in msg.walk():
        ct = teil.get_content_type().lower()
        if ct not in (*_PKCS7, "application/ms-tnef") and not _name(teil).endswith(".p7m"):
            continue
        try:
            daten = teil.get_payload(decode=True) or b""
            if ct == "application/ms-tnef":
                from tnefparse import TNEF
                huellen = [bytes(getattr(a, "data", None) or b"") for a in TNEF(daten).attachments or []]
            else:
                huellen = [daten]
        except Exception:                                   # noqa: BLE001
            continue
        if any(hat_einladung(email.message_from_bytes(h)) for roh in huellen for h in (roh, _cms_inhalt(roh))):
            return True
    return False


def _cms_inhalt(daten: bytes) -> bytes:
    """Der signierte Inhalt einer CMS-Hülle, leer ohne lesbaren."""
    try:
        from asn1crypto import cms
        h = cms.ContentInfo.load(daten)
        return bytes(h["content"]["encap_content_info"]["content"].native or b"") if h["content_type"].native == "signed_data" else b""
    except Exception:                                       # noqa: BLE001
        return b""
