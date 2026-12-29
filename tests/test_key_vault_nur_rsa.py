"""EC-Schlüssel dürfen nie in den Key Vault: Er kann damit nicht entschlüsseln, im Modus „Strikt“ wäre die Post verloren."""
import asyncio
import datetime
import json

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID

import keyvault
import settings_store
import smime_store
from webui.routen import smime as routen

EC, RSA = "ec@firma.at", "rsa@firma.at"


def _pem(key) -> bytes:
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def _slot(adresse, key):
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, adresse)])
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(7)
            .not_valid_before(jetzt - datetime.timedelta(days=1)).not_valid_after(jetzt + datetime.timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.RFC822Name(adresse)]), False).sign(key, hashes.SHA256()))
    ordner = smime_store.SMIME_DIR / adresse / "certs" / "s1"
    ordner.mkdir(parents=True)
    (ordner / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (ordner / "key.pem").write_bytes(_pem(key))
    return ordner


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path / "smime")
    monkeypatch.setattr(keyvault, "is_configured", lambda: True)
    monkeypatch.setitem(settings_store._data, "KV_KEY_MODE", "strict")
    importiert = []

    async def holen(email, pem):
        importiert.append(email)
        return "https://tresor.example/keys/k/1"
    monkeypatch.setattr(keyvault, "import_rsa_key", holen)
    return {"ec": _slot(EC, ec.generate_private_key(ec.SECP256R1())),
            "rsa": _slot(RSA, rsa.generate_private_key(65537, 2048)), "importiert": importiert}


@pytest.mark.parametrize("slot", ["s1", None])
def test_ec_schluessel_bleibt_auch_im_strikten_modus(ablage, slot):
    erg = asyncio.run(smime_store.migrate_key_to_keyvault(EC, slot))
    assert erg["ok"] is False and erg["nur_lokal"] and "entschlüsseln" in erg["error"]
    assert (ablage["ec"] / "key.pem").exists() and ablage["importiert"] == []


def test_alle_migrieren_ueberspringt_ec_und_nennt_die_zahl(ablage):
    d = json.loads(asyncio.run(routen.api_smime_migrate_all(None, "a")).body)
    assert (d["migrated"], d["total"], d["lokal"]) == (1, 1, 1) and ablage["importiert"] == [RSA]
    assert (ablage["ec"] / "key.pem").exists() and not (ablage["rsa"] / "key.pem").exists()


def test_liste_kennzeichnet_ec(ablage):
    assert smime_store.list_user_certs(EC)[0]["nur_lokal"] is True
    assert smime_store.list_user_certs(RSA)[0]["nur_lokal"] is False


def test_import_selbst_lehnt_ec_ab(monkeypatch):
    """Zweite Sicherung, falls ein anderer Weg den Import direkt ruft."""
    async def nie(*a, **k):
        raise AssertionError("kein Abruf")
    monkeypatch.setattr(keyvault, "_get_kv_token", nie)
    with pytest.raises(ValueError, match="EC-Schlüssel"):
        asyncio.run(keyvault.import_rsa_key(EC, _pem(ec.generate_private_key(ec.SECP384R1()))))
