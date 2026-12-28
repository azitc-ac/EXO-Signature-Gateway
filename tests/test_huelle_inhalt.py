"""In den signierten und den verschlüsselten Teil gehen nur Inhaltsköpfe.

Vorher stand dort der ganze Kopfblock, auch Received, X-MS-Exchange-*, ARC und DKIM: Jeder Empfänger konnte ihn lesen.
Geprüft mit echten Signaturen (openssl) auf beiden Signierwegen und mit echtem Entschlüsseln."""
import asyncio
import email
import re
import subprocess

import pytest

import huelle

INTERN = ("ARC-Seal: i=1; a=rsa-sha256; d=microsoft.com; cv=none;\r\n b=AAAA\r\n"
          "DKIM-Signature: v=1; a=rsa-sha256; d=firma.at;\r\n\ts=selector1; bh=ALT; b=BBBB\r\n"
          "Received: from a.prod.outlook.com by b.prod.outlook.com; Wed, 23 Dec 2026 11:03:00 +0000\r\n"
          "X-MS-Exchange-CrossTenant-id: 1111\r\nx-ms-exchange-antispam-relay: 0\r\nContent-ID: <x@y>\r\nX-Mailer: iPhone Mail\r\n"
          "Bcc: geheim@firma.at\r\n")
KOPF = ("From: Max <max@firma.at>\r\nTo: x@extern.example\r\nSubject: Test\r\nMessage-ID: <1@firma.at>\r\n"
        "Date: Wed, 23 Dec 2026 12:03:00 +0100\r\nMIME-Version: 1.0\r\n")
EINFACH = (INTERN + KOPF + "Content-Type: text/plain;\r\n\tcharset=utf-8\r\nContent-Transfer-Encoding: base64\r\n\r\nSGFsbG8gR3LDvMOfZQ==\r\n").encode()
MEHRTEILIG = (INTERN + KOPF + 'Content-Type: multipart/mixed; boundary="g"\r\n\r\n--g\r\nContent-Type: text/plain\r\n\r\nHallo\r\n--g\r\n'
              'Content-Type: text/plain\r\nContent-Disposition: attachment; filename="a.txt"\r\n\r\nReceived: im Anhang\r\n--g--\r\n').encode()
ERLAUBT = set(huelle.INHALTSKOEPFE)


@pytest.fixture
def zert(tmp_path):
    key, crt = tmp_path / "k.pem", tmp_path / "c.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(crt), "-days", "1",
                    "-subj", "/CN=max@firma.at"], check=True, capture_output=True)
    return key, crt


def _lokal(mail, zert, monkeypatch):
    import smime_signer
    import smime_store
    monkeypatch.setattr(smime_store, "get_signing_paths", lambda s, **_k: (zert[1], zert[0]))
    monkeypatch.setattr(smime_store, "openssl_passin", lambda: ([], None))
    return smime_signer.sign(mail, "max@firma.at")


def _tresor(mail, zert, monkeypatch):
    import cms_sign
    import keyvault
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, utils
    key = serialization.load_pem_private_key(zert[0].read_bytes(), None)

    async def sign(_e, digest, algorithm="RS256", version=None):
        return key.sign(digest, padding.PKCS1v15(), utils.Prehashed(hashes.SHA256()))
    monkeypatch.setattr(keyvault, "sign", sign)
    return asyncio.run(cms_sign.sign_smime_keyvault(mail, "max@firma.at", zert[1].read_bytes()))


@pytest.mark.parametrize("weg", [_lokal, _tresor])
@pytest.mark.parametrize("mail", [EINFACH, MEHRTEILIG, EINFACH.replace(b"\r\n", b"\n")])
def test_signierter_teil_ohne_interne_koepfe_und_signatur_gueltig(weg, mail, zert, monkeypatch, tmp_path):
    aus = weg(mail, zert, monkeypatch)
    m = email.message_from_bytes(aus)
    innen, p7s = m.get_payload()
    assert {k.lower() for k in innen.keys()} <= ERLAUBT and innen["Content-Type"]
    assert b"X-MS-Exchange" not in aus and b"geheim@" not in aus and b"bh=ALT" not in aus
    assert m["Subject"] == "Test" and m["From"] == "Max <max@firma.at>", "außen muss alles Nötige stehen"
    assert len(p7s.get_payload(decode=True)) > 500
    datei = tmp_path / "s.eml"
    datei.write_bytes(aus)
    pruef = subprocess.run(["openssl", "cms", "-verify", "-noverify", "-in", str(datei)], capture_output=True)
    assert pruef.returncode == 0, pruef.stderr
    drin = email.message_from_bytes(pruef.stdout)
    ohne = lambda x: re.sub(rb"\s+", b"", x)                                                    # noqa: E731
    assert ohne(drin.as_bytes().split(b"\n\n", 1)[1]) == ohne(mail.replace(b"\r\n", b"\n").split(b"\n\n", 1)[1]), "Rumpf verändert"


def test_verschluesselter_teil_ohne_interne_koepfe(zert, monkeypatch, tmp_path):
    import settings_store
    import smime_encrypt
    import smime_store
    monkeypatch.setattr(smime_store, "verschluesselungs_cert_path", lambda r: zert[1])
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: False if k == "CRL_CHECK" else echt(k, d))
    aus, fehlt = smime_encrypt.encrypt(MEHRTEILIG, ["x@extern.example"])
    assert aus and not fehlt
    datei = tmp_path / "e.eml"
    datei.write_bytes(aus)
    klar = subprocess.run(["openssl", "cms", "-decrypt", "-in", str(datei), "-recip", str(zert[1]), "-inkey", str(zert[0])],
                          capture_output=True, check=True).stdout
    m = email.message_from_bytes(klar)
    assert {k.lower() for k in m.keys()} <= ERLAUBT and len(m.get_payload()) == 2
    assert b"Received: im Anhang" in klar, "der Rumpf bleibt unangetastet"


@pytest.mark.parametrize("roh, erwartet", [
    (b"Subject: x\r\n\r\nHallo\r\n", b"Content-Type: text/plain; charset=us-ascii\r\n\r\nHallo\r\n"),
    (b"Content-Type: text/html;\r\n charset=utf-8\r\nX-A: 1\r\n folge\r\n\r\n<p>\r\n\r\nA</p>", b"Content-Type: text/html;\r\n charset=utf-8\r\n\r\n<p>\r\n\r\nA</p>"),
    (b"Content-Type: text/plain\nX-A: 1\n\nzwei\r\n\r\nArten", b"Content-Type: text/plain\n\nzwei\r\n\r\nArten"),
    (b"ohne Kopf", b"ohne Kopf")])
def test_inhalt_byte_genau(roh, erwartet):
    assert huelle.inhalt(roh) == erwartet
