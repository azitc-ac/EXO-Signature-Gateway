"""Rückgabewert 0 von `openssl cms -decrypt` heißt nicht, dass die Nachricht entschlüsselt ist.

Bei falschem Sitzungsschlüssel rechnet OpenSSL mit einem zufälligen weiter; in etwa einem von 256 Fällen stimmen die
Füllbytes zufällig, und es kommen Zufallsbytes ohne Fehlermeldung heraus. Die Mails hier sind so gebaut, dass genau das
JEDES MAL eintritt."""
import asyncio
import base64
import email
import logging
import os
import subprocess

import pytest
from asn1crypto import cms
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

import smime_decrypt
from test_entschluesseln_keyvault_alte_zertifikate import _lesen, _slot, _verschluesselt_an, umgebung  # noqa: F401
from test_entschluesseln_log_stufe import EMAIL, _ablegen, _lauf, _mail_an, _paar, post  # noqa: F401

KOPF = (b"From: a@fremd.example\r\nTo: " + EMAIL.encode() + b"\r\nSubject: x\r\nMIME-Version: 1.0\r\n"
        b"Content-Type: application/pkcs7-mime; smime-type=enveloped-data; name=smime.p7m\r\n"
        b"Content-Transfer-Encoding: base64\r\n\r\n")


def _umbauen(mail: bytes, sitzungsschluessel, oeffentlich) -> bytes:
    """Den verschlüsselten Sitzungsschlüssel austauschen; der Empfängereintrag nennt weiter dasselbe Zertifikat."""
    ci = cms.ContentInfo.load(email.message_from_bytes(mail).get_payload(decode=True))
    env = ci["content"]
    neu = sitzungsschluessel(env["encrypted_content_info"])
    env["recipient_infos"][0].chosen["encrypted_key"] = oeffentlich.encrypt(neu, padding.PKCS1v15())
    return KOPF + base64.encodebytes(ci.dump(force=True))


def _scheinbar_gueltig(eci) -> bytes:
    """Falscher Sitzungsschlüssel, mit dem die Füllbytes zufällig stimmen."""
    iv, daten = eci["content_encryption_algorithm"]["parameters"].native, eci["encrypted_content"].native
    while True:
        k = os.urandom(32)
        d = Cipher(algorithms.AES(k), modes.CBC(iv)).decryptor()
        klar = d.update(daten) + d.finalize()
        if 1 <= klar[-1] <= 16 and klar.endswith(bytes([klar[-1]]) * klar[-1]):
            return k


@pytest.fixture
def beschaedigt(post):                                                                              # noqa: F811
    smime_dir, tmp = post
    key, cert = _paar()
    _ablegen(smime_dir, key, cert)
    return _umbauen(_mail_an(cert, tmp), _scheinbar_gueltig, cert.public_key()), smime_dir


def test_zufallsbytes_mit_rueckgabe_0_gelten_nicht_als_entschluesselt(beschaedigt, caplog):
    mail, smime_dir = beschaedigt
    slot = smime_dir / EMAIL / "certs" / "slot1"
    r = subprocess.run(["openssl", "cms", "-decrypt", "-recip", str(slot / "cert.pem"), "-inkey", str(slot / "key.pem")],
                       input=mail, capture_output=True)
    assert r.returncode == 0 and r.stdout and b"Geheim" not in r.stdout          # der Fall liegt wirklich vor
    with caplog.at_level(logging.INFO):
        assert asyncio.run(smime_decrypt.decrypt(mail, EMAIL)) is None
    assert any(e.levelno >= logging.ERROR and "keine lesbare Nachricht" in e.getMessage() for e in caplog.records)


def test_handler_stellt_das_verschluesselte_original_zu(beschaedigt, post, monkeypatch):            # noqa: F811
    mail, _ = beschaedigt
    gesendet = []
    (aktion, _), = _lauf(post, monkeypatch, mail, gesendet)
    assert aktion == "smime_decrypt_fehler" and len(gesendet) == 1
    vorher, nachher = (email.message_from_bytes(m).get_payload(decode=True) for m in (mail, gesendet[0]))
    assert vorher and vorher == nachher


def test_fremder_schluessel_wird_nicht_benutzt(post, caplog):                                       # noqa: F811
    """Der Sitzungsschlüssel ist an den falschen Schlüssel gerichtet: openssl käme damit durch, das Paar bleibt trotzdem
    außen vor und wird beim Namen genannt."""
    smime_dir, tmp = post
    key, cert = _paar()
    falscher, _ = _paar()
    _ablegen(smime_dir, key, cert, schluessel_key=falscher)
    klar = _mail_an(cert, tmp)

    def _sitzung(_eci):
        ktri = cms.ContentInfo.load(email.message_from_bytes(klar).get_payload(decode=True))["content"]["recipient_infos"][0]
        return key.decrypt(ktri.chosen["encrypted_key"].native, padding.PKCS1v15())
    mail = _umbauen(klar, _sitzung, falscher.public_key())
    with caplog.at_level(logging.INFO):
        assert asyncio.run(smime_decrypt.decrypt(mail, EMAIL)) is None
    assert "slot1: Schlüssel passt nicht zum Zertifikat" in caplog.text


def test_verschluesselter_passender_schluessel_wird_benutzt(post, monkeypatch):                     # noqa: F811
    import smime_store
    smime_dir, tmp = post
    key, cert = _paar()
    _ablegen(smime_dir, key, cert)
    (smime_dir / EMAIL / "certs" / "slot1" / "key.pem").write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(b"pw")))
    monkeypatch.setattr(smime_store, "schluessel_passwort", lambda: "pw")
    assert b"Geheim" in asyncio.run(smime_decrypt.decrypt(_mail_an(cert, tmp), EMAIL))


def test_key_vault_liefert_keine_zufallsbytes(umgebung, caplog):                                     # noqa: F811
    from cryptography import x509
    basis, vault = umgebung
    pfad = _slot(basis, vault, standard=True)
    cert = x509.load_pem_x509_certificate(pfad.read_bytes())
    mail = _verschluesselt_an(pfad)
    assert b"Geheimer Inhalt" in _lesen(mail)
    assert _lesen(_umbauen(mail, _scheinbar_gueltig, cert.public_key())) is None
    assert "keine lesbare Nachricht" in caplog.text


@pytest.mark.parametrize("inhalt", [
    b"Content-Type: text/plain\r\n\r\nGeheim", b"Content-Type: application/octet-stream\r\n\r\n\x00\x01\xff",
    b"X-Kopf : x\r\n\r\n", b"\r\nNur Text ohne Kopf", "Grüße ohne Kopf\r\n\tEingerückt".encode(), b""])
def test_echte_inhalte_bleiben_gueltig(inhalt):
    assert smime_decrypt.ist_nachricht(inhalt)


def test_zufallsbytes_fallen_auf():
    import random
    z = random.Random(1)
    assert sum(smime_decrypt.ist_nachricht(z.randbytes(47)) for _ in range(20000)) <= 5
