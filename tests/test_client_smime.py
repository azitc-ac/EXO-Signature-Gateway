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


# ── Grund nach dem Inhalt der Hülle (TNEF und .p7m ohne smime-type) ───────────

def _cms(art, tmp_path, klar=b"Content-Type: text/plain\r\n\r\nInhalt\r\n"):
    """Echte CMS-Hülle (DER): „enveloped“ verschlüsselt an ein Wegwerf-Zertifikat, „signed“ signiert damit."""
    import subprocess
    from datetime import datetime, timedelta, timezone
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Wegwerf")])
    jetzt = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(jetzt - timedelta(days=1))
            .not_valid_after(jetzt + timedelta(days=5)).sign(key, hashes.SHA256()))
    c, k = tmp_path / "c.pem", tmp_path / "k.pem"
    c.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    k.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    cmd = (["openssl", "cms", "-encrypt", "-outform", "DER", "-aes256", str(c)] if art == "enveloped"
           else ["openssl", "cms", "-sign", "-nodetach", "-outform", "DER", "-signer", str(c), "-inkey", str(k)])
    return subprocess.run(cmd, input=klar, capture_output=True, check=True).stdout


@pytest.mark.parametrize("art,erwartet", [("enveloped", client_smime.VERSCHLUESSELT),
                                          ("signed", client_smime.SIGNIERT)])
def test_tnef_anhang_wird_nach_inhalt_benannt(monkeypatch, tmp_path, art, erwartet):
    """Exchange liefert beides als smime.p7m im TNEF: Der Grund muss „verschlüsselt“ und „signiert“ trennen."""
    import tnefparse
    daten = _cms(art, tmp_path)

    class _Anhang:
        name = "smime.p7m"
        data = daten

    class _Tnef:
        def __init__(self, d):
            self.attachments = [_Anhang()]
    monkeypatch.setattr(tnefparse, "TNEF", _Tnef)
    tnef = (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n'
            b'--M\r\nContent-Type: application/ms-tnef; name="winmail.dat"\r\n'
            b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--M--\r\n")
    assert client_smime.grund(message_from_bytes(_mail(tnef))) == erwartet


@pytest.mark.parametrize("art,erwartet", [("enveloped", client_smime.VERSCHLUESSELT),
                                          ("signed", client_smime.SIGNIERT)])
def test_p7m_anhang_ohne_smime_type_wird_nach_inhalt_benannt(tmp_path, art, erwartet):
    import base64
    b64 = base64.encodebytes(_cms(art, tmp_path))
    koerper = (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n'
               b"--M\r\nContent-Type: text/plain\r\n\r\nSiehe Anlage\r\n"
               b'--M\r\nContent-Type: application/octet-stream; name="smime.p7m"\r\n'
               b"Content-Transfer-Encoding: base64\r\n\r\n" + b64 + b"--M--\r\n")
    assert client_smime.grund(message_from_bytes(_mail(koerper))) == erwartet


def test_unlesbare_huelle_bleibt_allgemeiner_grund(monkeypatch):
    """Gegenprobe: Ist der Inhalt kein CMS, bleibt der Sammeltext (die Mail wird trotzdem nicht angefasst)."""
    koerper = (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n'
               b"--M\r\nContent-Type: text/plain\r\n\r\nSiehe Anlage\r\n"
               b'--M\r\nContent-Type: application/octet-stream; name="smime.p7m"\r\n'
               b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--M--\r\n")
    assert client_smime.grund(message_from_bytes(_mail(koerper))) == client_smime.SMIME


# ── Ausdrücklicher Verschlüsselungswunsch bei vom Absender signierter Post ───

def _wunsch(koerper, betreff="Vertraulich #enc", knopf=None, an="erika@extern.example"):
    kopf = f"From: max@firma.example\r\nTo: {an}\r\nSubject: {betreff}\r\nMIME-Version: 1.0\r\n"
    if knopf:
        kopf += f"X-Exo-Smime: {knopf}\r\n"
    return kopf.encode() + koerper


def _mit_meldung(anlage):
    meldungen = []
    anlage["mp"].setattr(handler, "_send_ndr", lambda s, m=None, override_body=None, **k: meldungen.append((s, override_body)))
    return meldungen


def test_signiert_mit_enc_im_betreff_bekommt_meldung_statt_unverschluesselt(anlage):
    meldungen = _mit_meldung(anlage)
    assert _lauf("max@firma.example", "erika@extern.example", _wunsch(SIGNIERT_KOERPER)).startswith("250")
    assert anlage["zugestellt"] == []
    (s, text), = meldungen
    assert s == "max@firma.example" and "schon digital signiert" in text and "Erneut senden" in text
    assert _zeilen(anlage)[0][0] == "smime_encrypt_fehler"


def test_signiert_mit_knopf_verschluesseln_bekommt_meldung(anlage):
    meldungen = _mit_meldung(anlage)
    inhalt = _wunsch(SIGNIERT_KOERPER, betreff="Vertraulich", knopf="verschluesseln")
    assert _lauf("max@firma.example", "erika@extern.example", inhalt).startswith("250")
    assert anlage["zugestellt"] == [] and len(meldungen) == 1


def test_signiert_ohne_wunsch_wird_wie_bisher_durchgereicht(anlage):
    # Gegenprobe zu den Tests oben: ohne #enc und ohne Knopf bleibt es beim Durchreichen.
    meldungen = _mit_meldung(anlage)
    inhalt = _wunsch(SIGNIERT_KOERPER, betreff="Vertraulich")
    assert _lauf("max@firma.example", "erika@extern.example", inhalt).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1
    assert _zeilen(anlage) == [("durchgereicht", client_smime.SIGNIERT)]


def test_vom_absender_verschluesselt_mit_enc_bleibt_unberuehrt(anlage):
    meldungen = _mit_meldung(anlage)
    assert _lauf("max@firma.example", "erika@extern.example", _wunsch(HUELLE)).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1
    assert _zeilen(anlage) == [("durchgereicht", client_smime.VERSCHLUESSELT)]


def test_signiert_mit_enc_an_nur_interne_mit_schalter_bleibt_normal(anlage):
    anlage["werte"]["ENC_INTERN_NORMAL"] = True
    meldungen = _mit_meldung(anlage)
    inhalt = _wunsch(SIGNIERT_KOERPER, an="erika@firma.example")
    assert _lauf("max@firma.example", "erika@firma.example", inhalt).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1


SIGNIERT_IM_TEIL = (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n'
                    b"--M\r\nContent-Type: text/plain\r\n\r\nSiehe Anlage\r\n"
                    b'--M\r\nContent-Type: application/pkcs7-mime; smime-type=signed-data; name="smime.p7m"\r\n'
                    b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--M--\r\n")


def test_allgemeiner_zweig_signiertes_teil_mit_enc_bekommt_meldung(anlage):
    """Absender mit aktiviertem Postfach, aber nicht „intern“ (etwa Hybrid): Die Hülle liegt in einem Teil, also
    greift der allgemeine Durchreich-Zweig, nicht der für interne Absender."""
    anlage["werte"]["MAILBOX_CONFIG"]["lisa@hybrid.example"] = {"sig": True, "smime": True}
    meldungen = _mit_meldung(anlage)
    inhalt = (b"From: lisa@hybrid.example\r\nTo: erika@extern.example\r\nSubject: Vertraulich #enc\r\n"
              b"MIME-Version: 1.0\r\n") + SIGNIERT_IM_TEIL
    assert _lauf("lisa@hybrid.example", "erika@extern.example", inhalt).startswith("250")
    assert anlage["zugestellt"] == []
    (s, _), = meldungen
    assert s == "lisa@hybrid.example"
    assert _zeilen(anlage)[0][0] == "smime_encrypt_fehler"


def test_allgemeiner_zweig_signiertes_teil_ohne_wunsch_wird_durchgereicht(anlage):
    # Gegenprobe zum Test oben.
    anlage["werte"]["MAILBOX_CONFIG"]["lisa@hybrid.example"] = {"sig": True, "smime": True}
    meldungen = _mit_meldung(anlage)
    inhalt = (b"From: lisa@hybrid.example\r\nTo: erika@extern.example\r\nSubject: Vertraulich\r\n"
              b"MIME-Version: 1.0\r\n") + SIGNIERT_IM_TEIL
    assert _lauf("lisa@hybrid.example", "erika@extern.example", inhalt).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1
    assert _zeilen(anlage) == [("durchgereicht", client_smime.SIGNIERT)]


def _hybrid_oberste_ebene(anlage, betreff):
    anlage["werte"]["MAILBOX_CONFIG"]["lisa@hybrid.example"] = {"sig": True, "smime": True}
    meldungen = _mit_meldung(anlage)
    inhalt = (f"From: lisa@hybrid.example\r\nTo: erika@extern.example\r\nSubject: {betreff}\r\n"
              "MIME-Version: 1.0\r\n").encode() + SIGNIERT_KOERPER
    return meldungen, _lauf("lisa@hybrid.example", "erika@extern.example", inhalt)


def test_eingangsbehandlung_signierte_huelle_oben_mit_enc_bekommt_meldung(anlage):
    """Eigener, aber nicht „interner“ Absender: Die Eingangsbehandlung nähme die Hülle ab und stellte die Mail
    unverschlüsselt zu — mit Verschlüsselungswunsch gibt es stattdessen die Meldung."""
    meldungen, antwort = _hybrid_oberste_ebene(anlage, "Vertraulich #enc")
    assert antwort.startswith("250")
    assert anlage["zugestellt"] == [] and anlage["aufrufe"]["abnehmen"] == 0
    (s, _), = meldungen
    assert s == "lisa@hybrid.example" and _zeilen(anlage)[0][0] == "smime_encrypt_fehler"


def test_eingangsbehandlung_signierte_huelle_oben_ohne_wunsch_bleibt_wie_bisher(anlage):
    # Gegenprobe: ohne Wunsch läuft die Eingangsbehandlung unverändert (Hülle wird abgenommen).
    meldungen, antwort = _hybrid_oberste_ebene(anlage, "Vertraulich")
    assert antwort.startswith("250")
    assert meldungen == [] and anlage["aufrufe"]["abnehmen"] == 1


def test_eingehende_post_von_aussen_mit_enc_wird_nicht_angehalten(anlage):
    # Fremder Absender (nicht in der Konfiguration, nicht intern): „#enc“ im Betreff ändert nichts.
    meldungen = _mit_meldung(anlage)
    inhalt = (b"From: extern@fremd.example\r\nTo: erika@firma.example\r\nSubject: Rabatt #enc\r\n"
              b"MIME-Version: 1.0\r\n") + SIGNIERT_KOERPER
    assert _lauf("extern@fremd.example", "erika@firma.example", inhalt).startswith("250")
    assert meldungen == [] and anlage["aufrufe"]["abnehmen"] == 1


# ── Verschlüsselungswunsch: was das Gateway unverändert weitergibt, geht damit nie im Klartext hinaus ──

KLAR_SIGNIERT_ALS_ANHANG = (b'Content-Type: multipart/signed; protocol="application/pkcs7-signature"; micalg=sha-256; boundary="S"\r\n\r\n'
                            b"--S\r\nContent-Type: text/plain\r\n\r\nGehalt\r\n"
                            b'--S\r\nContent-Type: application/pkcs7-signature; name="smime.p7s"\r\n'
                            b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--S--\r\n")


def _tnef(monkeypatch, daten, name="smime.p7m"):
    """Exchange verpackt S/MIME-Post je nach Weg als winmail.dat; eine klar signierte steht darin samt ihren Kopfzeilen."""
    import tnefparse
    anhang = type("A", (), {"name": name, "data": daten})()
    monkeypatch.setattr(tnefparse, "TNEF", lambda d: type("T", (), {"attachments": [anhang]})())
    return (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n'
            b'--M\r\nContent-Type: application/ms-tnef; name="winmail.dat"\r\n'
            b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--M--\r\n")


def test_klar_signierte_mail_im_tnef_wird_erkannt(monkeypatch):
    koerper = _tnef(monkeypatch, KLAR_SIGNIERT_ALS_ANHANG)
    assert client_smime.grund(message_from_bytes(_mail(koerper))) == client_smime.SIGNIERT


@pytest.mark.parametrize("angabe,art,erwartet", [
    ("", "signed", client_smime.SIGNIERT), ("; smime-type=multipart-signed", "signed", client_smime.SIGNIERT),
    ("", "enveloped", client_smime.VERSCHLUESSELT), ("; smime-type=x", "enveloped", client_smime.VERSCHLUESSELT)])
def test_huelle_ohne_eindeutige_angabe_wird_nach_inhalt_benannt(tmp_path, angabe, art, erwartet):
    """Eine nur signierte Hülle darf nicht als verschlüsselt gelten, sonst ginge sie trotz #enc lesbar hinaus."""
    import base64
    koerper = (f'Content-Type: application/pkcs7-mime{angabe}; name="smime.p7m"\r\n'.encode()
               + b"Content-Transfer-Encoding: base64\r\n\r\n" + base64.encodebytes(_cms(art, tmp_path)))
    assert client_smime.oberste_ebene(message_from_bytes(_mail(koerper))) == erwartet


UNKLAR = (b'Content-Type: application/pkcs7-mime; smime-type=unbekannt; name="smime.p7m"\r\n'
          b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n")
KALENDER = (b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n--M\r\nContent-Type: text/plain\r\n\r\nGehalt\r\n'
            b"--M\r\nContent-Type: text/calendar; method=REQUEST\r\n\r\nBEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n--M--\r\n")
AUTOMATISCH = b"Auto-Submitted: auto-generated\r\nContent-Type: text/plain\r\n\r\nGehalt\r\n"


@pytest.mark.parametrize("art", ["tnef", "unklar", "kalender", "automatisch"])
@pytest.mark.parametrize("wunsch", ["betreff", "knopf"])
def test_mit_wunsch_geht_nichts_im_klartext_weiter(anlage, art, wunsch):
    koerper = {"unklar": UNKLAR, "kalender": KALENDER, "automatisch": AUTOMATISCH}.get(art) or _tnef(
        anlage["mp"], KLAR_SIGNIERT_ALS_ANHANG)
    meldungen = _mit_meldung(anlage)
    inhalt = _wunsch(koerper) if wunsch == "betreff" else _wunsch(koerper, betreff="Vertraulich", knopf="verschluesseln")
    assert _lauf("max@firma.example", "erika@extern.example", inhalt).startswith("250")
    assert anlage["zugestellt"] == [], "trotz verlangter Verschlüsselung weitergegeben"
    assert len(meldungen) == 1 and meldungen[0][0] == "max@firma.example" and meldungen[0][1].startswith("Grund: ")
    assert _zeilen(anlage)[0][0] == "smime_encrypt_fehler"


@pytest.mark.parametrize("koerper", [UNKLAR, KALENDER, AUTOMATISCH], ids=["unklar", "kalender", "automatisch"])
def test_ohne_wunsch_geht_dieselbe_post_weiter(anlage, koerper):
    meldungen = _mit_meldung(anlage)
    assert _lauf("max@firma.example", "erika@extern.example", _wunsch(koerper, betreff="Termin")).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1


@pytest.mark.parametrize("koerper", [KALENDER, AUTOMATISCH], ids=["kalender", "automatisch"])
def test_enc_in_fremder_post_haelt_nichts_an(anlage, koerper):
    meldungen = _mit_meldung(anlage)
    inhalt = _wunsch(koerper).replace(b"From: max@firma.example", b"From: kunde@extern.example")
    assert _lauf("kunde@extern.example", "max@firma.example", inhalt).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1


def test_abwesenheitsantwort_mit_enc_im_fremden_betreff_geht_weiter(anlage):
    meldungen = _mit_meldung(anlage)
    antwort = AUTOMATISCH.replace(b"auto-generated", b"auto-replied")
    assert _lauf("max@firma.example", "kunde@extern.example", _wunsch(antwort, betreff="Automatische Antwort: #enc Angebot")).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1


# ── S/MIME-Regel „verschlüsseln“ und eine Mail, die Outlook schon selbst signiert hat ──

REGEL = [{"action": "encrypt", "sender": "", "recipient": "@extern.example", "mode": "and"}]


@pytest.mark.parametrize("art", ["oben", "tnef", "teil", "unklar"])
def test_regel_haelt_selbst_signierte_mail_an_und_sagt_warum(anlage, art):
    koerper = {"oben": SIGNIERT_KOERPER, "teil": SIGNIERT_IM_TEIL, "unklar": UNKLAR}.get(art) or _tnef(anlage["mp"], KLAR_SIGNIERT_ALS_ANHANG)
    anlage["werte"]["SMIME_AUTO_RULES"] = REGEL
    meldungen = _mit_meldung(anlage)
    assert _lauf("max@firma.example", "erika@extern.example", _wunsch(koerper, betreff="Vertrag")).startswith("250")
    assert anlage["zugestellt"] == [], "trotz Regel lesbar hinausgegangen"
    (s, text), = meldungen
    assert s == "max@firma.example" and text.startswith("Deine IT hat festgelegt") and "schon digital signiert" in text
    assert "Wähle „Verschlüsseln“" not in text, "bei einer Regel muss niemand etwas wählen"
    assert _zeilen(anlage)[0][0] == "smime_encrypt_fehler"


@pytest.mark.parametrize("regeln", [[], [{**REGEL[0], "recipient": "@anders.example"}], [{**REGEL[0], "action": "sign"}]],
                         ids=["keine Regel", "Regel für andere", "Regel signieren"])
def test_ohne_passende_regel_geht_dieselbe_mail_durch(anlage, regeln):
    anlage["werte"]["SMIME_AUTO_RULES"] = regeln
    meldungen = _mit_meldung(anlage)
    assert _lauf("max@firma.example", "erika@extern.example", _wunsch(SIGNIERT_KOERPER, betreff="Vertrag")).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1


def test_regel_laesst_vom_absender_verschluesselte_mail_durch(anlage):
    anlage["werte"]["SMIME_AUTO_RULES"] = REGEL
    meldungen = _mit_meldung(anlage)
    assert _lauf("max@firma.example", "erika@extern.example", _wunsch(HUELLE, betreff="Vertrag")).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1


def _signierter_termin(art, anlage, tmp_path):
    klar = (b'Content-Type: multipart/signed; protocol="application/pkcs7-signature"; micalg=sha-256; boundary="S"\r\n\r\n--S\r\n'
            + KALENDER + b'\r\n--S\r\nContent-Type: application/pkcs7-signature; name="smime.p7s"\r\n'
            b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--S--\r\n")
    if art == "klar signiert":
        return klar
    if art == "tnef":
        return _tnef(anlage["mp"], klar)
    if art == "kopf":
        return b"Content-Class: urn:content-classes:calendarmessage\r\n" + SIGNIERT_KOERPER
    import base64
    huelle = base64.encodebytes(_cms("signed", tmp_path, KALENDER)).replace(b"\n", b"\r\n")
    return (b'Content-Type: application/pkcs7-mime; smime-type=signed-data; name="smime.p7m"\r\n'
            b"Content-Transfer-Encoding: base64\r\n\r\n" + huelle)


@pytest.mark.parametrize("art", ["unsigniert", "klar signiert", "huelle", "tnef", "kopf"])
def test_termin_geht_trotz_regel_durch(anlage, tmp_path, art):
    """Sonst käme beim Partner keine Einladung mehr an."""
    koerper = KALENDER if art == "unsigniert" else _signierter_termin(art, anlage, tmp_path)
    anlage["werte"]["SMIME_AUTO_RULES"] = REGEL
    meldungen = _mit_meldung(anlage)
    assert _lauf("max@firma.example", "erika@extern.example", _wunsch(koerper, betreff="Besprechung")).startswith("250")
    assert meldungen == [] and len(anlage["zugestellt"]) == 1


_VCAL = b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n"
_ICS = b'Content-Type: text/calendar; name="t.ics"\r\nContent-Disposition: attachment; filename="t.ics"\r\n\r\n' + _VCAL
_GEMISCHT = b'Content-Type: multipart/mixed; boundary="M"\r\n\r\n--M\r\nContent-Type: text/plain\r\n\r\nGehalt\r\n--M\r\n%s--M--\r\n'
ICS_ANHANG = _GEMISCHT % _ICS
EINLADUNG_ALS_EML = _GEMISCHT % (b"Content-Type: message/rfc822\r\nContent-Disposition: attachment\r\n\r\nSubject: x\r\n"
                                 + KALENDER.replace(b'"M"', b'"K"').replace(b"--M", b"--K") + b"\r\n")


@pytest.mark.parametrize("koerper", [ICS_ANHANG, EINLADUNG_ALS_EML], ids=["ics", "eml"])
@pytest.mark.parametrize("wunsch", ["regel", "enc"])
def test_kalenderdatei_im_anhang_umgeht_die_verschluesselung_nicht(anlage, koerper, wunsch):
    """Eine angehängte Kalenderdatei macht aus der Mail keinen Termin. Ohne Zertifikat des Empfängers: nicht zugestellt."""
    anlage["werte"]["SMIME_AUTO_RULES"] = REGEL if wunsch == "regel" else []
    _mit_meldung(anlage)
    inhalt = _wunsch(koerper, betreff="Unterlagen") if wunsch == "regel" else _wunsch(koerper)
    assert _lauf("max@firma.example", "erika@extern.example", inhalt).startswith("250")
    assert not any(b"Gehalt" in z for z in (a[2] for a in anlage["zugestellt"])), "offen hinausgegangen"
    assert "calendar" not in [z[0] for z in _zeilen(anlage)]


def test_signierte_mail_mit_kalenderdatei_wird_von_der_regel_angehalten(anlage):
    """Klar signiert, wie Outlook es tut, mit einer .ics-Datei als Anhang: Das Gateway kann nicht zusätzlich verschlüsseln."""
    anlage["werte"]["SMIME_AUTO_RULES"] = REGEL
    meldungen = _mit_meldung(anlage)
    klar = (b'Content-Type: multipart/signed; protocol="application/x-pkcs7-signature"; micalg=SHA1; boundary="S"\r\n\r\n--S\r\n'
            + ICS_ANHANG + b'\r\n--S\r\nContent-Type: application/x-pkcs7-signature; name="smime.p7s"\r\n'
            b"Content-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--S--\r\n")
    assert _lauf("max@firma.example", "erika@extern.example", _wunsch(klar, betreff="Unterlagen")).startswith("250")
    assert anlage["zugestellt"] == [] and len(meldungen) == 1


@pytest.mark.parametrize("koerper,erwartet", [
    (KALENDER, True), (ICS_ANHANG, False), (EINLADUNG_ALS_EML, False),
    (b"Content-Type: text/calendar; charset=utf-8; method=REPLY\r\n\r\n" + _VCAL, True),
    (b"Content-Type: text/calendar\r\n\r\n" + _VCAL, True),
    # Buchungssysteme: Einladung nur als Anhang, aber mit method
    (_GEMISCHT % _ICS.replace(b"calendar;", b"calendar; method=REQUEST;"), True),
    # Einladung mit derselben Datei zusätzlich als Anhang
    (_GEMISCHT % (b'Content-Type: multipart/alternative; boundary="A"\r\n\r\n--A\r\nContent-Type: text/calendar; '
                  b"method=REQUEST\r\n\r\n" + _VCAL + b"--A--\r\n--M\r\n" + _ICS), True),
    (_ICS, False),
], ids=["einladung", "ics", "eml", "antwort", "nackt", "anhang mit method", "beides", "nur datei"])
def test_was_als_einladung_gilt(koerper, erwartet):
    assert client_smime.hat_einladung(message_from_bytes(_mail(koerper))) is erwartet
    assert client_smime.ist_termin(message_from_bytes(_mail(koerper))) is erwartet


def test_signierter_termin_mit_ausdruecklichem_wunsch_wird_angehalten(anlage, tmp_path):
    """Die Ausnahme gilt nur gegenüber der Regel, nicht gegenüber #enc."""
    anlage["werte"]["SMIME_AUTO_RULES"] = REGEL
    meldungen = _mit_meldung(anlage)
    assert _lauf("max@firma.example", "erika@extern.example", _wunsch(_signierter_termin("huelle", anlage, tmp_path))).startswith("250")
    assert anlage["zugestellt"] == [] and len(meldungen) == 1


@pytest.mark.parametrize("fall", ["nicht eingeschaltet", "fremder absender", "rein intern"])
def test_regel_haelt_nur_post_eingeschalteter_postfaecher_an(anlage, fall):
    """Die Prüfung läuft vor dem Postfach-Filter. Normale Post solcher Absender wendet auch keine Regel an."""
    anlage["werte"]["SMIME_AUTO_RULES"] = [{**REGEL[0], "recipient": ""}]
    anlage["werte"]["ENC_INTERN_NORMAL"] = True
    von, an = {"nicht eingeschaltet": ("erika@firma.example", "kunde@extern.example"),
               "fremder absender": ("kunde@extern.example", "max@firma.example"),
               "rein intern": ("max@firma.example", "erika@firma.example")}[fall]
    meldungen = _mit_meldung(anlage)
    inhalt = _wunsch(SIGNIERT_KOERPER, betreff="Vertrag", an=an).replace(b"From: max@firma.example", b"From: " + von.encode())
    assert _lauf(von, an, inhalt).startswith("250")
    assert meldungen == [], "Mail eines Postfachs angehalten, für das keine Regel gilt"
