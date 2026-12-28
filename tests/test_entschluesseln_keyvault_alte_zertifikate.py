"""Key-Vault-Entschlüsselung nach einer Zertifikatserneuerung.

Jeder Import legt unter demselben Schlüsselnamen eine NEUE Version an; ohne
Versionsangabe rechnet der Vault mit der jüngsten. Post, die Partner noch an das
frühere Zertifikat verschlüsseln, braucht die ältere Version — und im strict-Modus
gibt es keinen lokalen Schlüssel als Rückfall. Der Vault ist hier ein Fake, der
wie Azure versioniert und mit dem jeweils gewählten Schlüssel entschlüsselt."""
import asyncio
import base64
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import keyvault  # noqa: E402
import smime_decrypt  # noqa: E402
import smime_store  # noqa: E402

EMAIL = "max.mustermann@firma.example"
VAULT = "https://vault.example.invalid"


def _b64(zahl: int) -> str:
    return base64.urlsafe_b64encode(zahl.to_bytes((zahl.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()


class _Antwort:
    def __init__(self, status, daten):
        self.status_code, self._daten, self.text = status, daten, str(daten)

    def json(self):
        return self._daten


class _FakeVault:
    """Versionierter Schlüssel `smime-…`: Liste der Versionen (alt → neu)."""

    def __init__(self):
        self.versionen: list[tuple[str, rsa.RSAPrivateKey]] = []
        self.aufrufe: list[str] = []
        self.gesperrt: set[str] = set()          # Versionen ohne das Recht zu entschlüsseln

    def importieren(self, key):
        self.versionen.append((f"v{len(self.versionen) + 1:02d}", key))

    def _name(self):
        return keyvault._email_to_key_name(EMAIL)

    def client(self, **_):
        vault = self

        class Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def get(self, url, headers=None):
                vault.aufrufe.append("GET " + url)
                basis = f"{VAULT}/keys/{vault._name()}"
                if url.startswith(basis + "/versions"):
                    return _Antwort(200, {"value": [{"kid": f"{basis}/{v}"} for v, _ in vault.versionen]})
                for v, key in vault.versionen[-1:] + vault.versionen:            # ohne Version: die jüngste
                    if url.startswith((f"{basis}/{v}?", f"{basis}?") if key is vault.versionen[-1][1] else f"{basis}/{v}?"):
                        n = key.public_key().public_numbers()
                        return _Antwort(200, {"key": {"kid": f"{basis}/{v}", "n": _b64(n.n), "e": _b64(n.e)}})
                return _Antwort(404, {})

            async def patch(self, url, headers=None, json=None):
                vault.aufrufe.append("PATCH " + url)
                vault.gesperrt.discard(url.split("?")[0].rsplit("/", 1)[-1])
                return _Antwort(200, {})

            async def post(self, url, headers=None, json=None):
                vault.aufrufe.append("POST " + url)
                basis = f"{VAULT}/keys/{vault._name()}"
                rest = url[len(basis):].split("?")[0]            # "/decrypt" oder "/v01/decrypt"
                teile = [t for t in rest.split("/") if t]
                if teile[-1] != "decrypt":
                    return _Antwort(404, {})
                if len(teile) == 2 and teile[0] in vault.gesperrt:
                    return _Antwort(403, {"error": "KeyOperationForbidden"})
                if len(teile) == 2:
                    key = dict(vault.versionen)[teile[0]]
                else:
                    key = vault.versionen[-1][1]                  # ohne Version: die jüngste
                roh = base64.urlsafe_b64decode(json["value"] + "==")
                try:
                    klar = key.decrypt(roh, padding.PKCS1v15())
                except ValueError:
                    return _Antwort(400, {"error": "falscher Schlüssel"})
                return _Antwort(200, {"value": base64.urlsafe_b64encode(klar).rstrip(b"=").decode()})

        return Client()


def _slot(basis: Path, vault: _FakeVault, standard: bool):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jetzt = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.EMAIL_ADDRESS, EMAIL)])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(jetzt - timedelta(days=1)).not_valid_after(jetzt + timedelta(days=300))
            .sign(key, hashes.SHA256()))
    slot = cert.fingerprint(hashes.SHA256()).hex()[:16]
    d = basis / EMAIL / "certs" / slot
    d.mkdir(parents=True)
    (d / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    # strict-Modus: nach der Migration liegt KEIN lokaler Schlüssel mehr da
    vault.importieren(key)
    if standard:
        (basis / EMAIL / "default").write_text(slot)
    return d / "cert.pem"


def _lesen(mail: bytes):
    return asyncio.run(smime_decrypt._decrypt_keyvault(mail, EMAIL))


def _verschluesselt_an(cert: Path) -> bytes:
    klar = b"Content-Type: text/plain\r\n\r\nGeheimer Inhalt\r\n"
    r = subprocess.run(["openssl", "cms", "-encrypt", "-aes256", str(cert)],
                       input=klar, capture_output=True, check=True)
    return b"From: a@b.example\r\nTo: " + EMAIL.encode() + b"\r\nSubject: x\r\n" + r.stdout


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    import httpx
    vault = _FakeVault()
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path)
    monkeypatch.setattr(smime_store, "schluessel_passwort", lambda: "")
    monkeypatch.setattr(keyvault, "vault_url", lambda: VAULT)
    monkeypatch.setattr(keyvault, "is_configured", lambda: True)

    async def _token(kv_url=None):
        return "token"
    monkeypatch.setattr(keyvault, "_get_kv_token", _token)
    monkeypatch.setattr(httpx, "AsyncClient", vault.client)
    keyvault._versions_cache.clear()
    keyvault._ohne_version.clear()
    return tmp_path, vault


def test_mail_an_das_alte_zertifikat_nach_erneuerung_strict(umgebung):
    basis, vault = umgebung
    alt = _slot(basis, vault, standard=False)
    neu = _slot(basis, vault, standard=True)                 # Erneuerung: neue Version, neues Standard-Zertifikat
    assert b"Geheimer Inhalt" in _lesen(_verschluesselt_an(alt))
    assert b"Geheimer Inhalt" in _lesen(_verschluesselt_an(neu))


def test_strict_ohne_lokalen_schluessel_aktuelles_zertifikat(umgebung):
    """Auch ohne Erneuerung: im strict-Modus liegt kein lokaler Schlüssel, das
    Zertifikat muss trotzdem gefunden werden."""
    basis, vault = umgebung
    neu = _slot(basis, vault, standard=True)
    assert b"Geheimer Inhalt" in _lesen(_verschluesselt_an(neu))


def test_aeltere_version_wird_gezielt_angesprochen(umgebung):
    basis, vault = umgebung
    alt = _slot(basis, vault, standard=False)
    _slot(basis, vault, standard=True)
    _lesen(_verschluesselt_an(alt))
    posts = [a for a in vault.aufrufe if a.startswith("POST")]
    assert "/v01/decrypt" in posts[-1], posts


def test_drei_zertifikate_jede_post_wird_gelesen(umgebung):
    basis, vault = umgebung
    certs = [_slot(basis, vault, standard=False), _slot(basis, vault, standard=False),
             _slot(basis, vault, standard=True)]
    for c in certs:
        assert b"Geheimer Inhalt" in _lesen(_verschluesselt_an(c))


def test_fremdes_zertifikat_und_fehlende_version_bleiben_verschlossen(umgebung, tmp_path_factory):
    basis, vault = umgebung
    alt = _slot(basis, vault, standard=False)
    _slot(basis, vault, standard=True)
    fremd_vault = _FakeVault()
    fremd = _slot(tmp_path_factory.mktemp("fremd"), fremd_vault, standard=True)
    assert _lesen(_verschluesselt_an(fremd)) is None
    # Die ältere Version ist im Vault nicht mehr da (endgültig gelöscht): keine Fehlentschlüsselung
    vault.versionen = vault.versionen[1:]
    keyvault._versions_cache.clear()
    assert _lesen(_verschluesselt_an(alt)) is None


def test_version_wird_je_zertifikat_nur_einmal_gesucht(umgebung):
    basis, vault = umgebung
    alt = _slot(basis, vault, standard=False)
    _slot(basis, vault, standard=True)
    for _ in range(3):
        _lesen(_verschluesselt_an(alt))
    assert len([a for a in vault.aufrufe if "/versions" in a]) == 1


def test_das_benutzte_zertifikat_wird_gemerkt(umgebung):
    """Fürs Mailprotokoll zählt das Zertifikat der Mail, nicht der Standard."""
    import smime_spur
    basis, vault = umgebung
    alt = _slot(basis, vault, standard=False)
    _slot(basis, vault, standard=True)
    smime_spur.beginnen()
    assert _lesen(_verschluesselt_an(alt)) is not None
    serie = format(x509.load_pem_x509_certificate(alt.read_bytes()).serial_number, "X")
    assert [(e["art"], e["serie"], e["schluessel"]) for e in smime_spur.eintraege("smime_decrypted")] == [("entschluesselt", serie, "Key Vault")]


def test_recht_zum_entschluesseln_kommt_an_die_gebrauchte_version(umgebung):
    """Rechte hängen im Vault an der einzelnen Version, nicht am Namen."""
    basis, vault = umgebung
    alt = _slot(basis, vault, standard=False)
    _slot(basis, vault, standard=True)
    vault.gesperrt = {"v01"}
    assert b"Geheimer Inhalt" in (_lesen(_verschluesselt_an(alt)) or b"")
    assert ["/v01?" in a for a in vault.aufrufe if a.startswith("PATCH")] == [True]


def test_schluessel_nur_auf_dem_gateway_ist_kein_fehler(umgebung, caplog):
    """Nach einer Erneuerung liegt der Schlüssel des Standard-Zertifikats noch nicht im Vault: Der lokale liest die Mail."""
    import logging
    basis, vault = umgebung
    _slot(basis, vault, standard=False)
    neu = _slot(basis, vault, standard=True)
    key = vault.versionen.pop()[1]                                              # nicht übertragen
    (neu.parent / "key.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                           serialization.NoEncryption()))
    with caplog.at_level(logging.INFO):
        klar = asyncio.run(smime_decrypt.decrypt(_verschluesselt_an(neu), EMAIL))
    assert b"Geheimer Inhalt" in klar
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING], [r.getMessage() for r in caplog.records]
    assert "liegt nicht im Key Vault" in caplog.text and not [a for a in vault.aufrufe if a.startswith("POST")]
