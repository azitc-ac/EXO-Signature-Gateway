"""Vom Absender selbst verschlüsselte oder S/MIME-signierte Post bleibt unangetastet.

Das Gateway darf sie weder mit Vorlage und Signatur versehen noch neu signieren noch (bei INTERNEN Absendern)
entschlüsseln oder die Signatur abnehmen. Jeder Durchreich-Zweig schreibt eine Protokollzeile mit Grund.
Außerdem: Ein Empfänger ohne Zertifikat im Gateway ist kein Entschlüsselungs-Kandidat (kein Fehler, nur Hinweis).
"""
import asyncio
import logging
import sys
from email import message_from_bytes
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import client_smime  # noqa: E402
import handler  # noqa: E402

KOPF = ("From: {von}\r\nTo: {an}\r\nSubject: Vertraulich\r\nMIME-Version: 1.0\r\n")
HUELLE = (b'Content-Type: application/pkcs7-mime; smime-type=enveloped-data; name="smime.p7m"\r\n'
          b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n")
SIGNIERT_KOERPER = (b'Content-Type: multipart/signed; protocol="application/pkcs7-signature"; '
                    b'micalg=sha-256; boundary="B"\r\n\r\n'
                    b"--B\r\nContent-Type: text/plain\r\n\r\nHallo\r\n"
                    b"--B\r\nContent-Type: application/pkcs7-signature\r\n\r\nAAAA\r\n--B--\r\n")
MIT_P7M_TEIL = (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n'
                b"--M\r\nContent-Type: text/plain\r\n\r\nSiehe Anlage\r\n"
                b'--M\r\nContent-Type: application/pkcs7-mime; smime-type=enveloped-data; name="smime.p7m"\r\n'
                b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--M--\r\n")
NORMAL = (b'Content-Type: multipart/alternative; boundary="A"\r\n\r\n'
          b"--A\r\nContent-Type: text/plain\r\n\r\nHallo\r\n"
          b"--A\r\nContent-Type: text/html\r\n\r\n<p>Hallo</p>\r\n--A--\r\n")
MIT_PDF = (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n'
           b"--M\r\nContent-Type: text/plain\r\n\r\nSiehe Anlage\r\n"
           b'--M\r\nContent-Type: application/pdf; name="a.pdf"\r\n'
           b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--M--\r\n")


def _mail(koerper, von="max@firma.example", an="erika@extern.example"):
    return KOPF.format(von=von, an=an).encode() + koerper


@pytest.mark.parametrize("koerper,erwartet", [
    (HUELLE, client_smime.VERSCHLUESSELT),
    (SIGNIERT_KOERPER, client_smime.SIGNIERT),
    (MIT_P7M_TEIL, client_smime.VERSCHLUESSELT),
    (NORMAL, ""),
    (MIT_PDF, ""),
])
def test_erkennung(koerper, erwartet):
    assert client_smime.grund(message_from_bytes(_mail(koerper))) == erwartet


def test_tnef_mit_huelle_im_anhang(monkeypatch):
    """Exchange liefert die Hülle als winmail.dat mit smime.p7m-Anhang."""
    import tnefparse

    class _Anhang:
        name = "smime.p7m"
        data = b"x"

    class _Tnef:
        def __init__(self, daten):
            self.attachments = [_Anhang()]
    monkeypatch.setattr(tnefparse, "TNEF", _Tnef)
    tnef = (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n'
            b"--M\r\nContent-Type: text/plain\r\n\r\n \r\n"
            b'--M\r\nContent-Type: application/ms-tnef; name="winmail.dat"\r\n'
            b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--M--\r\n")
    assert client_smime.grund(message_from_bytes(_mail(tnef))) == client_smime.SMIME


def test_tnef_ohne_huelle_wird_bearbeitet(monkeypatch):
    import tnefparse

    class _Anhang:
        name = "bild.png"
        data = b"x"

    class _Tnef:
        def __init__(self, daten):
            self.attachments = [_Anhang()]
    monkeypatch.setattr(tnefparse, "TNEF", _Tnef)
    tnef = (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n'
            b'--M\r\nContent-Type: application/ms-tnef; name="winmail.dat"\r\n'
            b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--M--\r\n")
    assert client_smime.grund(message_from_bytes(_mail(tnef))) == ""


# ── Handler ──────────────────────────────────────────────────────────────────

class _Sitzung:
    peer = ("40.92.0.1", 5000)
    ssl = {"cipher": "x"}


class _Umschlag:
    def __init__(self, von, an, inhalt):
        self.mail_from = von
        self.rcpt_tos = [an]
        self.content = inhalt


@pytest.fixture
def anlage(monkeypatch):
    werte = {"REINJECT_MODE": "smtp", "TENANT_DOMAIN": "firma.onmicrosoft.com", "SMIME_STRIP_INBOUND": True,
             "MAILBOX_CONFIG": {"max@firma.example": {"sig": True, "smime": True}}}
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))
    import smtp_acl
    monkeypatch.setattr(smtp_acl, "is_allowed", lambda ip: True)
    import exo_mailboxes
    monkeypatch.setattr(exo_mailboxes, "known_addresses",
                        lambda: {"max@firma.example", "erika@firma.example"})
    import intern
    monkeypatch.setattr(intern, "_postfaecher", lambda: {"max@firma.example", "erika@firma.example"})
    monkeypatch.setattr(intern, "_domaenen", lambda: {"firma.example"})
    import reinject
    zugestellt = []
    monkeypatch.setattr(reinject, "send", lambda *a, **kw: zugestellt.append(a))
    import mail_audit
    ereignisse = []
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: ereignisse.append(kw))
    import smime_decrypt
    import smime_harvest
    aufrufe = {"entschluesseln": 0, "abnehmen": 0}

    async def _entschluesseln(raw, rcpt):
        aufrufe["entschluesseln"] += 1
        return b"Subject: x\r\n\r\nKlartext\r\n"

    def _abnehmen(msg, s, raw=None):
        aufrufe["abnehmen"] += 1
        return (b"Subject: x\r\n\r\nHallo\r\n", "Max Mustermann", None)
    monkeypatch.setattr(smime_decrypt, "decrypt", _entschluesseln)
    monkeypatch.setattr(smime_harvest, "strip_and_harvest", _abnehmen)
    import smime_store
    import keyvault
    monkeypatch.setattr(smime_store, "get_signing_paths", lambda *a, **kw: ("k", "c"))
    monkeypatch.setattr(keyvault, "is_configured", lambda: False)
    return {"werte": werte, "zugestellt": zugestellt, "ereignisse": ereignisse, "aufrufe": aufrufe, "mp": monkeypatch}


def _lauf(von, an, inhalt):
    h = handler.SignatureHandler()
    return asyncio.run(h.handle_DATA(None, _Sitzung(), _Umschlag(von, an, inhalt)))


def _zeilen(anlage):
    return [(e["action"], e.get("error")) for e in anlage["ereignisse"]]


@pytest.mark.parametrize("koerper,grund_", [(HUELLE, client_smime.VERSCHLUESSELT),
                                            (SIGNIERT_KOERPER, client_smime.SIGNIERT)])
def test_interner_absender_wird_nicht_entschluesselt_und_nicht_abgenommen(anlage, koerper, grund_):
    inhalt = _mail(koerper, von="max@firma.example", an="erika@firma.example")
    assert _lauf("max@firma.example", "erika@firma.example", inhalt).startswith("250")
    assert anlage["aufrufe"] == {"entschluesseln": 0, "abnehmen": 0}
    assert _zeilen(anlage) == [("durchgereicht", grund_)]
    (_, _, zugestellt, *_), = anlage["zugestellt"]
    assert koerper.split(b"\r\n\r\n", 1)[1] in zugestellt         # Inhalt der Hülle unverändert


@pytest.mark.parametrize("koerper,schluessel", [(HUELLE, "entschluesseln"), (SIGNIERT_KOERPER, "abnehmen")])
def test_externer_absender_bleibt_beim_alten_weg(anlage, koerper, schluessel):
    """Gegenprobe: Post von außen wird weiter entschlüsselt bzw. die Signatur abgenommen."""
    inhalt = _mail(koerper, von="extern@fremd.example", an="erika@firma.example")
    assert _lauf("extern@fremd.example", "erika@firma.example", inhalt).startswith("250")
    assert anlage["aufrufe"][schluessel] == 1


@pytest.mark.parametrize("koerper", [MIT_P7M_TEIL])
def test_ausgang_mit_huelle_im_teil_wird_nicht_bearbeitet(anlage, koerper):
    inhalt = _mail(koerper, von="max@firma.example", an="erika@extern.example")
    assert _lauf("max@firma.example", "erika@extern.example", inhalt).startswith("250")
    assert _zeilen(anlage) == [("durchgereicht", client_smime.VERSCHLUESSELT)]
    (_, _, zugestellt, *_), = anlage["zugestellt"]
    assert b"Siehe Anlage" in zugestellt and b"pkcs7-mime" in zugestellt
    assert b"Intern" not in zugestellt                              # keine Vorlage eingesetzt


def test_ausgang_normale_mail_wird_weiter_bearbeitet(anlage):
    """Gegenprobe: Ohne Hülle läuft der normale Weg (kein Durchreichen aus diesem Grund)."""
    inhalt = _mail(MIT_PDF, von="max@firma.example", an="erika@extern.example")
    _lauf("max@firma.example", "erika@extern.example", inhalt)
    assert not any(a == "durchgereicht" and g in (client_smime.VERSCHLUESSELT, client_smime.SMIME)
                   for a, g in _zeilen(anlage))


def test_empfaenger_ohne_zertifikat_ist_kein_entschluesselungskandidat(anlage, caplog):
    """Key Vault bereit, aber kein Zertifikat des Empfängers: erwarteter Fall → Hinweis und Protokollzeile,
    kein ERROR und kein Entschlüsselungsversuch."""
    import smime_store
    import keyvault
    anlage["mp"].setattr(smime_store, "get_signing_paths", lambda *a, **kw: None)
    anlage["mp"].setattr(smime_store, "entschluessel_zertifikate", lambda e: [])
    anlage["mp"].setattr(keyvault, "is_configured", lambda: True)
    inhalt = _mail(HUELLE, von="extern@fremd.example", an="adele@firma.example")
    with caplog.at_level(logging.INFO):
        assert _lauf("extern@fremd.example", "adele@firma.example", inhalt).startswith("250")
    assert anlage["aufrufe"]["entschluesseln"] == 0
    (aktion, grund_), = _zeilen(anlage)
    assert aktion == "durchgereicht" and "kein Schlüssel" in grund_
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


def test_empfaenger_mit_zertifikat_im_key_vault_bleibt_kandidat(anlage):
    import smime_store
    import keyvault
    anlage["mp"].setattr(smime_store, "get_signing_paths", lambda *a, **kw: None)
    anlage["mp"].setattr(smime_store, "entschluessel_zertifikate", lambda e: [Path("cert.pem")])
    anlage["mp"].setattr(keyvault, "is_configured", lambda: True)
    inhalt = _mail(HUELLE, von="extern@fremd.example", an="adele@firma.example")
    assert _lauf("extern@fremd.example", "adele@firma.example", inhalt).startswith("250")
    assert anlage["aufrufe"]["entschluesseln"] == 1
