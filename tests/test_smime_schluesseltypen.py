"""S/MIME-Schlüsseltypen: eine Erzeugerstelle, Vorgabe RSA-3072, Rundlauf je Typ.

Schlüssel entstehen an EINER Stelle, `smime_schluessel.erzeugen()`, Vorgabe
RSA-3072 (nicht fest RSA-2048 in `ca_backends/csr.py`). EC wird erst
wählbar, wenn je CA belegt ist, dass sie EC annimmt und die Verschlüsselung
(ECDH, KeyAgreeRecipientInfo) trägt — der Rundlauf unten prüft die Gateway-Seite:
signieren (smime_signer), Signatur prüfen (openssl), an das Zertifikat
verschlüsseln (smime_encrypt) und mit dem Schlüssel entschlüsseln
(smime_decrypt), je Typ.
"""
import ast
import datetime
import email
import subprocess
from pathlib import Path

import pytest

import settings_store
import smime_schluessel

APP = Path(__file__).resolve().parent.parent / "app"


# ── Erzeugung ──────────────────────────────────────────────────────────────

def test_vorgabe_ist_rsa_3072(monkeypatch):
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: d)
    assert settings_store.DEFAULTS["SMIME_SCHLUESSELTYP"] == "rsa3072"
    from ca_backends import csr
    from cryptography.hazmat.primitives import serialization
    key_pem, _ = csr.generate_key_and_csr_pem("max@firma.at")
    key = serialization.load_pem_private_key(key_pem, None)
    assert key.key_size == 3072


def test_nicht_freigegebener_typ_faellt_auf_die_vorgabe(monkeypatch):
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None, *a, **kw: "ec_p384" if k == "SMIME_SCHLUESSELTYP" else d)
    if "ec_p384" in smime_schluessel.FREIGEGEBEN:
        pytest.skip("EC freigegeben")
    assert smime_schluessel.typ() == "rsa3072"


def test_csr_traegt_den_gewaehlten_schluessel():
    from ca_backends import csr
    from cryptography import x509
    for t, erwartet in (("rsa2048", "RSA 2048 Bit"), ("ec_p256", "EC P-256")):
        _, csr_pem = csr.generate_key_and_csr_pem("max@firma.at", t)
        assert smime_schluessel.beschreibung(x509.load_pem_x509_csr(csr_pem).public_key()) == erwartet


def test_smime_schluessel_entstehen_nur_in_smime_schluessel():
    """Keine zweite Stelle, die S/MIME-Schlüssel mit eigenem Typ erzeugt.
    Erlaubt außerhalb: ACME-Kontoschlüssel, TLS (DNS-01), DKIM, Zertifikat der
    Azure-DNS-App (Anmeldung an Azure, kein S/MIME)."""
    erlaubt = {("acme_state.py", "get_or_create_account_key"), ("tls_acme_dns.py", "*"),
               ("azure_einrichtung.py", "zertifikat_erzeugen"),
               ("dkim_signatur.py", "*"), ("smime_schluessel.py", "*")}
    funde = []
    for p in APP.rglob("*.py"):
        baum = ast.parse(p.read_text(encoding="utf-8"))
        for fn in [n for n in ast.walk(baum) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            for n in ast.walk(fn):
                if isinstance(n, ast.Attribute) and n.attr == "generate_private_key":
                    if (p.name, "*") not in erlaubt and (p.name, fn.name) not in erlaubt:
                        funde.append(f"{p.relative_to(APP)}:{fn.name}")
    assert not funde, funde


# ── Rundlauf je Typ ────────────────────────────────────────────────────────

def _ca():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test-CA")])
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(1)
            .not_valid_before(jetzt - datetime.timedelta(days=1))
            .not_valid_after(jetzt + datetime.timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
            .sign(key, hashes.SHA256()))
    return key, cert


def _zert(ca_key, ca_cert, typ, adresse):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    key = smime_schluessel.erzeugen(typ)
    ec = typ.startswith("ec")
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, adresse)]))
            .issuer_name(ca_cert.subject).public_key(key.public_key()).serial_number(2)
            .not_valid_before(jetzt - datetime.timedelta(days=1))
            .not_valid_after(jetzt + datetime.timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.RFC822Name(adresse)]), False)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False,
                                         key_encipherment=not ec, data_encipherment=False,
                                         key_agreement=ec, key_cert_sign=False, crl_sign=False,
                                         encipher_only=False, decipher_only=False), True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION]), False)
            .sign(ca_key, hashes.SHA256()))
    return key, cert


MAIL = (b"From: max@firma.at\r\nTo: erika@firma.at\r\nSubject: Rundlauf\r\n"
        b"MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nHallo Welt\r\n")


@pytest.mark.parametrize("typ", list(smime_schluessel.TYPEN))
def test_rundlauf_signieren_verschluesseln_entschluesseln(typ, tmp_path, monkeypatch):
    from cryptography.hazmat.primitives import serialization
    import smime_decrypt
    import smime_encrypt
    import smime_signer
    import smime_store
    ca_key, ca_cert = _ca()
    key, cert = _zert(ca_key, ca_cert, typ, "max@firma.at")
    k, c, ca = tmp_path / "k.pem", tmp_path / "c.pem", tmp_path / "ca.pem"
    k.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    c.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ca.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    monkeypatch.setattr(smime_store, "get_signing_paths", lambda *a, **kw: (c, k))
    monkeypatch.setattr(smime_store, "openssl_passin", lambda: ([], None))
    monkeypatch.setattr(smime_store, "verschluesselungs_cert_path", lambda r: c)
    monkeypatch.setattr(smime_store, "zeitlich_gueltig", lambda p: (True, ""))
    monkeypatch.setattr(settings_store, "get", lambda k_, d=None, *a, **kw:
                        False if k_ == "CRL_CHECK" else d)
    import loop_detector
    monkeypatch.setattr(loop_detector, "mark_as_signed", lambda m: None)

    # Signieren + Prüfen
    signiert = smime_signer.sign(MAIL, "max@firma.at")
    assert signiert, f"{typ}: nicht signiert"
    pruef = subprocess.run(["openssl", "smime", "-verify", "-CAfile", str(ca)],
                           input=signiert, capture_output=True)
    assert pruef.returncode == 0, f"{typ}: {pruef.stderr.decode()[:300]}"
    assert b"Hallo Welt" in pruef.stdout

    # Verschlüsseln an das Zertifikat, mit dem Schlüssel entschlüsseln
    verschl, fehlend = smime_encrypt.encrypt(MAIL, ["max@firma.at"])
    assert verschl and not fehlend, f"{typ}: nicht verschlüsselt"
    klar, fehler = smime_decrypt._decrypt_mit(verschl, "max@firma.at", c, k)
    assert klar and b"Hallo Welt" in klar, f"{typ}: {fehler}"
    if typ.startswith("ec"):                                   # ECDH, nicht KeyTrans
        info = subprocess.run(["openssl", "cms", "-cmsout", "-print", "-inform", "SMIME"],
                              input=verschl, capture_output=True).stdout
        assert b"kari" in info or b"KeyAgree" in info, info[:400]
