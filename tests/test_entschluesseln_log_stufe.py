"""Log-Stufe und Protokollzeile, wenn die Entschlüsselung scheitert.

Nennt die Mail einen Empfänger (Aussteller + Seriennummer bzw. SKI), den das Gateway für das Postfach NICHT führt,
ist sie an ein fremdes Zertifikat verschlüsselt: erwartbar → WARNING und „durchgereicht“. Passt der Empfänger zu
einem unserer Zertifikate und die Entschlüsselung scheitert trotzdem, ist bei uns etwas kaputt → ERROR."""
import asyncio
import logging
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import handler  # noqa: E402
import smime_decrypt  # noqa: E402
import smime_store  # noqa: E402

EMAIL = "erika.mustermann@firma.example"


def _paar(art="rsa"):
    key = (ec.generate_private_key(ec.SECP256R1()) if art == "ec"
           else rsa.generate_private_key(public_exponent=65537, key_size=2048))
    jetzt = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.EMAIL_ADDRESS, EMAIL)])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(jetzt - timedelta(days=1)).not_valid_after(jetzt + timedelta(days=300))
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    return key, cert


def _ablegen(basis: Path, key, cert, schluessel_key=None):
    d = basis / EMAIL / "certs" / "slot1"
    d.mkdir(parents=True, exist_ok=True)
    (d / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (d / "key.pem").write_bytes((schluessel_key or key).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (basis / EMAIL / "default").write_text("slot1")


def _mail_an(cert, tmp_path, *schalter) -> bytes:
    pfad = tmp_path / f"{cert.serial_number}.pem"
    pfad.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    r = subprocess.run(["openssl", "cms", "-encrypt", "-aes256", *schalter, str(pfad)],
                       input=b"Content-Type: text/plain\r\n\r\nGeheim\r\n", capture_output=True, check=True)
    return b"From: a@fremd.example\r\nTo: " + EMAIL.encode() + b"\r\nSubject: x\r\n" + r.stdout


@pytest.fixture
def post(tmp_path, monkeypatch):
    smime_dir = tmp_path / "smime"
    smime_dir.mkdir()
    monkeypatch.setattr(smime_store, "SMIME_DIR", smime_dir)
    monkeypatch.setattr(smime_store, "schluessel_passwort", lambda: "")
    import keyvault
    monkeypatch.setattr(keyvault, "is_configured", lambda: False)
    return smime_dir, tmp_path


@pytest.mark.parametrize("schalter", [(), ("-keyid",)])           # Aussteller + Seriennummer bzw. SKI
@pytest.mark.parametrize("art", ["rsa", "ec"])
def test_empfaenger_passt_zu_eigenem_und_nicht_zu_fremdem_zertifikat(post, art, schalter):
    smime_dir, tmp = post
    key, cert = _paar(art)
    _ablegen(smime_dir, key, cert)
    _, fremd = _paar(art)
    assert smime_decrypt.empfaenger_passt(_mail_an(cert, tmp, *schalter), EMAIL) is True
    assert smime_decrypt.empfaenger_passt(_mail_an(fremd, tmp, *schalter), EMAIL) is False
    assert smime_decrypt.empfaenger_passt(b"Subject: x\r\n\r\nkein CMS\r\n", EMAIL) is None


def test_fremdes_zertifikat_ist_warnung_kein_fehler(post, caplog):
    smime_dir, tmp = post
    key, cert = _paar()
    _ablegen(smime_dir, key, cert)
    _, fremd = _paar()
    with caplog.at_level(logging.INFO):
        assert asyncio.run(smime_decrypt.decrypt(_mail_an(fremd, tmp), EMAIL)) is None
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR], caplog.text
    assert any("fremdes" in r.getMessage() or "nicht führt" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("art", ["rsa", "ec"])
def test_passendes_zertifikat_mit_kaputtem_schluessel_bleibt_fehler(post, caplog, art):
    """Gegenprobe: Das Zertifikat passt, der Schlüssel dazu nicht — dann ist bei uns etwas kaputt."""
    smime_dir, tmp = post
    key, cert = _paar(art)
    falscher, _ = _paar(art)
    _ablegen(smime_dir, key, cert, schluessel_key=falscher)
    with caplog.at_level(logging.INFO):
        assert asyncio.run(smime_decrypt.decrypt(_mail_an(cert, tmp), EMAIL)) is None
    assert [r for r in caplog.records if r.levelno >= logging.ERROR], caplog.text
    assert "Schlüssel passt nicht zum Zertifikat" in caplog.text


# ── Protokollzeile im Handler ────────────────────────────────────────────────

class _Sitzung:
    peer = ("40.92.0.1", 5000)
    ssl = {"cipher": "x"}


class _Umschlag:
    def __init__(self, inhalt):
        self.mail_from = "a@fremd.example"
        self.rcpt_tos = [EMAIL]
        self.content = inhalt


def _lauf(post_, monkeypatch, inhalt, gesendet=None):
    import exo_mailboxes
    import mail_audit
    import reinject
    import settings_store
    import smtp_acl
    werte = {"REINJECT_MODE": "smtp", "TENANT_DOMAIN": "firma.onmicrosoft.com", "SMIME_STRIP_INBOUND": True}
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))
    monkeypatch.setattr(smtp_acl, "is_allowed", lambda ip: True)
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: {EMAIL})
    monkeypatch.setattr(reinject, "send", lambda s, r, roh, **kw: gesendet.append(roh) if gesendet is not None else None)
    ereignisse = []
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: ereignisse.append(kw))
    h = handler.SignatureHandler()
    assert asyncio.run(h.handle_DATA(None, _Sitzung(), _Umschlag(inhalt))).startswith("250")
    return [(e["action"], e.get("error")) for e in ereignisse]


def test_handler_fremdes_zertifikat_ist_durchgereicht(post, monkeypatch):
    smime_dir, tmp = post
    key, cert = _paar()
    _ablegen(smime_dir, key, cert)
    _, fremd = _paar()
    (aktion, grund), = _lauf(post, monkeypatch, _mail_an(fremd, tmp))
    assert aktion == "durchgereicht" and "fremdes Zertifikat" in grund


@pytest.mark.parametrize("art", ["rsa", "ec"])
def test_handler_passendes_zertifikat_mit_kaputtem_schluessel_ist_entschluesselungsfehler(post, monkeypatch, art):
    smime_dir, tmp = post
    key, cert = _paar(art)
    falscher, _ = _paar(art)
    _ablegen(smime_dir, key, cert, schluessel_key=falscher)
    (aktion, _), = _lauf(post, monkeypatch, _mail_an(cert, tmp))
    assert aktion == "smime_decrypt_fehler"
