"""PFX-Import: Aussteller nennen und vor einer nicht öffentlichen CA warnen.

Vorher hieß es nach dem Import nur „Zertifikat ausgestellt“ (auch auf der
Port-80-Seite, wo gar nichts ausgestellt wurde), und der Browser leitete auf
HTTPS um — direkt in eine Zertifikatswarnung, wenn eine interne CA ausgestellt
hatte. Jetzt: Aussteller in der Meldung, Hinweis zum Verteilen des
Stammzertifikats, und auf der Port-80-Seite keine automatische Weiterleitung,
solange der Hinweis gilt.
"""
import datetime as _dt
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

from cryptography import x509                                        # noqa: E402
from cryptography.x509.oid import NameOID                           # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization    # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec           # noqa: E402
from cryptography.hazmat.primitives.serialization import pkcs12    # noqa: E402

import tls_cert  # noqa: E402

HOST = "gw.firma.at"


def _name(cn, o=None):
    attr = [x509.NameAttribute(NameOID.COMMON_NAME, cn)]
    if o:
        attr.append(x509.NameAttribute(NameOID.ORGANIZATION_NAME, o))
    return x509.Name(attr)


def _zert(subject, issuer, key, signer, san=None):
    jetzt = _dt.datetime.now(_dt.timezone.utc)
    b = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(jetzt - _dt.timedelta(days=1))
         .not_valid_after(jetzt + _dt.timedelta(days=30)))
    if san:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName(san)]), False)
    return b.sign(signer, hashes.SHA256())


def _pfx_von(issuer_name, mit_kette=True):
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = _zert(issuer_name, issuer_name, ca_key, ca_key)
    key = ec.generate_private_key(ec.SECP256R1())
    leaf = _zert(_name(HOST), issuer_name, key, ca_key, san=HOST)
    return pkcs12.serialize_key_and_certificates(
        b"t", key, leaf, [ca] if mit_kette else None, serialization.NoEncryption())


def _oeffentlicher_name():
    return sorted(tls_cert._oeffentliche_ca_namen(), key=lambda n: n.rfc4514_string())[0]


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "SMTP_TLS_CERT", str(tmp_path / "cert.pem"))
    monkeypatch.setattr(config, "SMTP_TLS_KEY", str(tmp_path / "key.pem"))


def test_interne_ca_wird_erkannt_und_genannt(ablage):
    info = tls_cert.install_pfx(_pfx_von(_name("Firma Test-CA")), "", HOST)
    assert info["aussteller"] == "Firma Test-CA" and info["oeffentlich"] is False
    assert "Firma Test-CA" in info["ca_hinweis"] and "Stammzertifikat" in info["ca_hinweis"]


def test_interne_ca_auch_ohne_mitgelieferte_kette(ablage):
    info = tls_cert.install_pfx(_pfx_von(_name("Firma Test-CA"), mit_kette=False), "", HOST)
    assert info["oeffentlich"] is False and info["ca_hinweis"]


def test_selbst_signiert_ist_nicht_oeffentlich(ablage):
    key = ec.generate_private_key(ec.SECP256R1())
    cert = _zert(_name(HOST), _name(HOST), key, key, san=HOST)
    pfx = pkcs12.serialize_key_and_certificates(b"t", key, cert, None, serialization.NoEncryption())
    info = tls_cert.install_pfx(pfx, "", HOST)
    assert info["oeffentlich"] is False and info["ca_hinweis"]


def test_oeffentliche_ca_ohne_hinweis(ablage):
    """Erkennung nach Name des Ausstellers in der öffentlichen Stammliste."""
    info = tls_cert.install_pfx(_pfx_von(_oeffentlicher_name(), mit_kette=False), "", HOST)
    assert info["oeffentlich"] is True and info["ca_hinweis"] == ""


# ── Port-80-Seite ────────────────────────────────────────────────────────────

@pytest.fixture
def _kein_neustart(monkeypatch):
    import main
    monkeypatch.setattr(main, "_schedule_self_restart", lambda: None)


def test_port80_interne_ca_hinweis_statt_weiterleitung(ablage, _kein_neustart):
    import main
    msg = main._bootstrap_import_pfx(HOST, _pfx_von(_name("Firma Test-CA")), "")
    assert "Zertifikat importiert" in msg and "ausgestellt" not in msg.lower().replace("ausgestellt von", "")
    assert "Firma Test-CA" in msg and "location.href" not in msg
    assert f'href="https://{HOST}/"' in msg


def test_port80_oeffentliche_ca_leitet_weiter(ablage, _kein_neustart):
    import main
    msg = main._bootstrap_import_pfx(HOST, _pfx_von(_oeffentlicher_name(), mit_kette=False), "")
    assert "Zertifikat importiert" in msg and "location.href" in msg


def test_port80_seite_nennt_version():
    import config
    import main
    assert f"Version {config.VERSION}" in main._setup_page().decode()
