"""Adressen, Kennungen und Dateinamen von außen bleiben in ihrem Ordner."""
import datetime as dt
import re
from pathlib import Path

import pytest

import pfade
import smime_store

APP = Path(__file__).resolve().parent.parent / "app"
UNZULAESSIG = ["../../x@firma.example", "a/b@firma.example", "..", ".", "", "x\\y@firma.example", "a\0b@firma.example", "/tmp/x@y",
               "@ungueltig", "a\nb@firma.example", "x" * 300 + "@firma.example", "keine-adresse"]


@pytest.fixture
def speicher(tmp_path, monkeypatch):
    basis = tmp_path / "data" / "smime"
    monkeypatch.setattr(smime_store, "SMIME_DIR", basis)
    monkeypatch.setattr(smime_store, "RECIPIENT_DIR", basis / "recipients")
    return tmp_path


def _paar():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    from cryptography.x509.oid import NameOID
    k = ec.generate_private_key(ec.SECP256R1())
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test")])
    jetzt = dt.datetime.now(dt.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(7)
         .not_valid_before(jetzt).not_valid_after(jetzt + dt.timedelta(days=9)).sign(k, hashes.SHA256()))
    return c.public_bytes(Encoding.PEM), k.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())


@pytest.mark.parametrize("adresse", UNZULAESSIG)
def test_schreiben_abgelehnt_lesen_leer(speicher, adresse):
    cert, key = _paar()
    for schreiben in (lambda: smime_store.store_recipient_cert(adresse, cert, herkunft="hochgeladen"),
                      lambda: smime_store.import_signing_pem(adresse, cert, key),
                      lambda: smime_store.store_pem_slot(adresse, cert, key),
                      lambda: smime_store.herkunft_setzen(adresse, "hochgeladen")):
        with pytest.raises(ValueError):
            schreiben()
    assert not [p for p in speicher.rglob("*") if p.is_file()]
    assert smime_store.get_recipient_cert_path(adresse) is None and smime_store.get_signing_cert_path(adresse) is None
    assert smime_store.zertifikat_zustand(adresse) == "fehlt", "eine solche Adresse in fremder Post hält die Zustellung nicht an"


@pytest.mark.parametrize("adresse", ["max.mustermann@firma.example", "o'neil+test@firma.example", "MÜLLER@firma.example",
                                     "a=b_c&d@firma.example"])
def test_gewoehnliche_adressen_gehen_weiter(speicher, adresse):
    cert, key = _paar()
    smime_store.store_recipient_cert(adresse, cert, herkunft="hochgeladen")
    smime_store.import_signing_pem(adresse, cert, key)
    assert smime_store.get_recipient_cert_path(adresse).parent == smime_store.RECIPIENT_DIR / adresse.lower()
    assert smime_store.get_signing_cert_path(adresse)


def test_slot_kennung_verlaesst_den_ordner_nicht(speicher):
    cert, key = _paar()
    smime_store.import_signing_pem("a@firma.example", cert, key)
    (smime_store.SMIME_DIR / "a@firma.example" / "cert.pem").write_bytes(cert)
    for slot in ("..", "../..", "", "../../b@firma.example/certs/x"):
        smime_store.delete_cert_slot("a@firma.example", slot)
        assert smime_store.get_signing_cert_path_for_slot("a@firma.example", slot) is None
        with pytest.raises(ValueError):
            smime_store.set_default_slot("a@firma.example", slot)
    assert (smime_store.SMIME_DIR / "a@firma.example" / "cert.pem").exists()


def test_zusammensetzen():
    assert pfade.unter(Path("/b"), "x", "y.pem") == Path("/b/x/y.pem")
    for n in ("../x", "a/b", "/tmp/x", ".."):
        with pytest.raises(pfade.UngueltigerName):
            pfade.unter(Path("/b"), n)


def test_kein_ordner_aus_einem_wert_am_gemeinsamen_weg_vorbei():
    """basis / <Variable> gibt es für diese Ordner nur in `pfade.unter`."""
    for p in APP.rglob("*.py"):
        text = p.read_text(encoding="utf-8")
        treffer = re.findall(r"(?:SMIME_DIR|RECIPIENT_DIR|smime_dir|ACME_DIR|tpl_dir) / (?!f?[\"'])[^\n]*", text)
        assert not treffer, (p.name, treffer)
