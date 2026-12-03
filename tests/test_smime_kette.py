"""Signaturen tragen die Zwischenzertifikate mit (RFC 8551 §2.4.1).

Signierte Mails erschienen bei Empfängern in Outlook zuerst „ungültig“, erst
nach „Zertifikat anzeigen“ grün. Ursache: Alle Speicherwege verwarfen die Kette (store_p12_slot ignorierte sie,
store_pem_slot behielt nur den ersten PEM-Block), und signiert wurde nur mit
dem Blatt — Outlook konnte die Kette offline nicht bilden.

Maßstab hier: `openssl cms -verify` gelingt mit NUR der Wurzel als CAfile, ohne
-certfile — wie ein Empfänger, der die Zwischenzertifikate nicht kennt.
"""
import datetime
import subprocess

import pytest

import smime_store

MAIL = (b"From: max@firma.at\r\nTo: kunde@extern.de\r\nSubject: Kette\r\n"
        b"MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nHallo\r\n")
AIA_URL = "http://ca.firma.at/zwischen.cer"


def _pki(mit_aia=False):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import AuthorityInformationAccessOID, ExtendedKeyUsageOID, NameOID
    jetzt = datetime.datetime.now(datetime.timezone.utc)

    def bau(name, aussteller_name, aussteller_key, key, ca, extra=()):
        b = (x509.CertificateBuilder()
             .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
             .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, aussteller_name)]))
             .public_key(key.public_key()).serial_number(x509.random_serial_number())
             .not_valid_before(jetzt - datetime.timedelta(days=1))
             .not_valid_after(jetzt + datetime.timedelta(days=30))
             .add_extension(x509.BasicConstraints(ca=ca, path_length=None), True))
        for e in extra:
            b = b.add_extension(*e)
        return b.sign(aussteller_key, hashes.SHA256())

    k_root, k_zw, k_blatt = (rsa.generate_private_key(public_exponent=65537, key_size=2048)
                             for _ in range(3))
    root = bau("Test Root", "Test Root", k_root, k_root, True)
    zw = bau("Test Zwischen-CA", "Test Root", k_root, k_zw, True)
    extra = [(x509.SubjectAlternativeName([x509.RFC822Name("max@firma.at")]), False),
             (x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION]), False)]
    if mit_aia:
        extra.append((x509.AuthorityInformationAccess([x509.AccessDescription(
            AuthorityInformationAccessOID.CA_ISSUERS, x509.UniformResourceIdentifier(AIA_URL))]), False))
    blatt = bau("max@firma.at", "Test Zwischen-CA", k_zw, k_blatt, False, extra)
    return {"root": root, "zw": zw, "blatt": blatt, "key": k_blatt}


@pytest.fixture
def speicher(tmp_path, monkeypatch):
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path / "smime")
    monkeypatch.setattr(smime_store, "_key_encryption", lambda: __import__(
        "cryptography.hazmat.primitives.serialization", fromlist=["NoEncryption"]).NoEncryption())
    return tmp_path


def _pem(c):
    from cryptography.hazmat.primitives.serialization import Encoding
    return c.public_bytes(Encoding.PEM)


def _slot(tmp_path):
    return next((tmp_path / "smime" / "max@firma.at" / "certs").iterdir())


def test_p12_speichert_zwischenzertifikat_ohne_wurzel(speicher):
    from cryptography.hazmat.primitives.serialization import NoEncryption, pkcs12
    p = _pki()
    p12 = pkcs12.serialize_key_and_certificates(b"t", p["key"], p["blatt"], [p["zw"], p["root"]],
                                                NoEncryption())
    smime_store.store_p12_slot("max@firma.at", p12)
    kette = (_slot(speicher) / "chain.pem").read_bytes()
    assert kette == _pem(p["zw"])                          # Zwischen-CA, nicht die Wurzel


def test_pem_kette_aus_acme_hub_digicert(speicher):
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    p = _pki()
    key_pem = p["key"].private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    smime_store.store_pem_slot("max@firma.at", _pem(p["blatt"]) + _pem(p["zw"]) + _pem(p["root"]), key_pem)
    assert (_slot(speicher) / "chain.pem").read_bytes() == _pem(p["zw"])
    assert (_slot(speicher) / "cert.pem").read_bytes().strip() == _pem(p["blatt"]).strip()


def test_signatur_pruefbar_nur_mit_der_wurzel(speicher, monkeypatch):
    from cryptography.hazmat.primitives.serialization import NoEncryption, pkcs12
    import smime_signer
    import loop_detector
    monkeypatch.setattr(loop_detector, "mark_as_signed", lambda m: None)
    monkeypatch.setattr(smime_store, "openssl_passin", lambda: ([], None))
    p = _pki()
    smime_store.store_p12_slot("max@firma.at", pkcs12.serialize_key_and_certificates(
        b"t", p["key"], p["blatt"], [p["zw"]], NoEncryption()))
    monkeypatch.setattr(smime_store, "get_signing_paths",
                        lambda *a, **k: (_slot(speicher) / "cert.pem", _slot(speicher) / "key.pem"))
    signiert = smime_signer.sign(MAIL, "max@firma.at")
    wurzel = speicher / "root.pem"
    wurzel.write_bytes(_pem(p["root"]))
    r = subprocess.run(["openssl", "cms", "-verify", "-CAfile", str(wurzel), "-out", "/dev/null"],
                       input=signiert, capture_output=True)
    assert r.returncode == 0, r.stderr.decode()[:300]


def test_key_vault_cms_traegt_die_kette():
    import cms_sign
    from cryptography.hazmat.primitives.serialization import Encoding
    p = _pki()
    der = cms_sign._build_pkcs7(p["blatt"].public_bytes(Encoding.DER), cms_sign._set(b""), b"\x00" * 256,
                                kette_der=[p["zw"].public_bytes(Encoding.DER)])
    r = subprocess.run(["openssl", "pkcs7", "-inform", "DER", "-print_certs", "-noout"],
                       input=der, capture_output=True)
    subjekte = [z.replace(" = ", "=") for z in r.stdout.decode().splitlines() if z.startswith("subject")]
    assert subjekte == ["subject=CN=max@firma.at", "subject=CN=Test Zwischen-CA"], subjekte


def test_bestand_laedt_fehlende_kette_ueber_aia(speicher, monkeypatch):
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, pkcs12
    p = _pki(mit_aia=True)
    smime_store.store_p12_slot("max@firma.at", pkcs12.serialize_key_and_certificates(
        b"t", p["key"], p["blatt"], None, NoEncryption()))            # ohne Kette importiert
    assert not (_slot(speicher) / "chain.pem").exists()
    aufrufe = []

    class _Antwort:
        content = p["zw"].public_bytes(Encoding.DER)
        def raise_for_status(self): pass
    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, **k: aufrufe.append(url) or _Antwort())
    assert smime_store.ketten_nachtragen() == 1
    assert aufrufe == [AIA_URL]
    assert (_slot(speicher) / "chain.pem").read_bytes() == _pem(p["zw"])
    assert smime_store.ketten_nachtragen() == 0                       # schon da, kein Abruf
    assert aufrufe == [AIA_URL]


def test_fehlgeschlagenes_nachladen_wird_vermerkt_nicht_wiederholt(speicher, monkeypatch):
    from cryptography.hazmat.primitives.serialization import NoEncryption, pkcs12
    p = _pki(mit_aia=True)
    smime_store.store_p12_slot("max@firma.at", pkcs12.serialize_key_and_certificates(
        b"t", p["key"], p["blatt"], None, NoEncryption()))
    aufrufe = []
    import httpx

    def kaputt(url, **k):
        aufrufe.append(url)
        raise httpx.ConnectError("weg")
    monkeypatch.setattr(httpx, "get", kaputt)
    assert smime_store.ketten_nachtragen() == 0
    assert smime_store.ketten_nachtragen() == 0
    assert len(aufrufe) == 1                                          # Vermerk hält 7 Tage
