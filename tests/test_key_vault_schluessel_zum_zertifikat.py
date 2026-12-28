"""Signieren mit Key Vault: Der Schlüssel gehört zum Standard-Zertifikat, nicht bloß zur Adresse.

Jeder Import legt unter dem Namen der Adresse eine neue Version an, ohne Versionsangabe nimmt Azure die jüngste. Der
nachgestellte Vault verhält sich so und signiert mit echten Schlüsseln; jede Signatur prüft openssl wie ein Empfänger."""
import asyncio
import base64
import subprocess
from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import Prehashed, decode_dss_signature
from cryptography.x509.oid import NameOID

import cms_sign
import health_check
import keyvault
import settings_store
import smime_signer
import smime_store

EMAIL, VAULT = "max@firma.at", "https://vault.example.invalid"
MAIL = b"From: max@firma.at\r\nTo: a@b.example\r\nSubject: x\r\nContent-Type: text/plain\r\n\r\nHallo\r\n"


def _b64(z):
    return base64.urlsafe_b64encode(z.to_bytes((z.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()


class _Antwort:
    def __init__(self, status, daten=None):
        self.status_code, self._daten, self.text = status, daten or {}, str(daten)

    def json(self):
        return self._daten


class _Vault:
    def __init__(self):
        self.versionen, self.rufe, self.liste_status, self.einzel_status, self.sign_status = [], [], 200, {}, 200
        self.basis = f"{VAULT}/keys/{keyvault._email_to_key_name(EMAIL)}"

    def importieren(self, key):
        self.versionen.append((f"v{len(self.versionen) + 1}", key))

    def _jwk(self, v, key):
        z = key.public_key().public_numbers()
        teil = {"kty": "EC", "x": _b64(z.x), "y": _b64(z.y)} if isinstance(key, ec.EllipticCurvePrivateKey) else \
            {"kty": "RSA", "n": _b64(z.n), "e": _b64(z.e)}
        return {"key": {"kid": f"{self.basis}/{v}", **teil}}

    def client(self, **_):
        vault = self

        class C:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def get(self, url, headers=None):
                pfad = url.split("?")[0]
                vault.rufe.append("GET " + pfad[len(vault.basis):])
                if not vault.versionen:
                    return _Antwort(404)
                if pfad == vault.basis:
                    return _Antwort(200, vault._jwk(*vault.versionen[-1]))
                if pfad.endswith("/versions"):
                    return _Antwort(vault.liste_status, {"value": [{"kid": f"{vault.basis}/{v}"} for v, _ in vault.versionen]})
                v = pfad.rsplit("/", 1)[-1]
                return _Antwort(vault.einzel_status.get(v, 200), vault._jwk(v, dict(vault.versionen)[v]))

            async def post(self, url, headers=None, json=None):
                teile = url.split("?")[0][len(vault.basis):].strip("/").split("/")
                vault.rufe.append("POST " + "/".join(teile))
                if vault.sign_status != 200:
                    return _Antwort(vault.sign_status)
                key = dict(vault.versionen)[teile[0]] if len(teile) == 2 else vault.versionen[-1][1]
                digest = base64.urlsafe_b64decode(json["value"] + "==")
                if isinstance(key, ec.EllipticCurvePrivateKey):
                    r, s = decode_dss_signature(key.sign(digest, ec.ECDSA(Prehashed(hashes.SHA256()))))
                    sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
                else:
                    sig = key.sign(digest, padding.PKCS1v15(), Prehashed(hashes.SHA256()))
                return _Antwort(200, {"value": base64.urlsafe_b64encode(sig).rstrip(b"=").decode()})
        return C()


@pytest.fixture
def vault(tmp_path, monkeypatch):
    v = _Vault()
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path / "smime")
    monkeypatch.setattr(smime_store, "schluessel_passwort", lambda: "")
    for k, w in {"KEYVAULT_URL": VAULT, "KV_KEY_MODE": "fallback", "KV_ZUGRIFF": {"zustand": "nutzbar", "url": VAULT}}.items():
        monkeypatch.setitem(settings_store._data, k, w)

    async def token(*_a):
        return "tok"
    monkeypatch.setattr(keyvault, "_get_kv_token", token)
    monkeypatch.setattr(keyvault.httpx, "AsyncClient", v.client)
    monkeypatch.setattr(keyvault, "_versions_cache", {})
    monkeypatch.setattr(keyvault, "_ohne_version", {})
    return v


def _slot(lokal=None, kurve=False):
    """Zertifikat ablegen; `lokal`: Name der Schlüsseldatei oder None. Rückgabe (Slot, Schlüssel)."""
    key = ec.generate_private_key(ec.SECP256R1()) if kurve else rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jetzt = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.EMAIL_ADDRESS, EMAIL)])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(jetzt - timedelta(days=1))
            .not_valid_after(jetzt + timedelta(days=300)).sign(key, hashes.SHA256()))
    slot = cert.fingerprint(hashes.SHA256()).hex()[:16]
    d = smime_store.SMIME_DIR / EMAIL / "certs" / slot
    d.mkdir(parents=True)
    (d / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    if lokal:
        (d / lokal).write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                  serialization.NoEncryption()))
    _standard(slot)
    return slot, key


def _standard(slot):
    (smime_store.SMIME_DIR / EMAIL / "default").write_text(slot)


def _signiert_mit(tmp_path):
    """Slot, dessen Zertifikat die Signatur trägt — None, wenn unsigniert. Ungültige Signatur: der Test scheitert."""
    aus = asyncio.run(smime_signer.sign_async(MAIL, EMAIL))
    if aus is None:
        return None
    wer = tmp_path / "wer.pem"
    r = subprocess.run(["openssl", "smime", "-verify", "-noverify", "-signer", str(wer)], input=aus, capture_output=True)
    assert r.returncode == 0, "ungültige Signatur: " + r.stderr.decode()
    return x509.load_pem_x509_certificate(wer.read_bytes()).fingerprint(hashes.SHA256()).hex()[:16]


@pytest.mark.parametrize("modus", ["fallback", "strict"])
def test_nach_der_erneuerung_signiert_der_neue_lokale_schluessel(vault, tmp_path, monkeypatch, modus):
    monkeypatch.setitem(settings_store._data, "KV_KEY_MODE", modus)
    _, alt = _slot("key.pem.bak")
    vault.importieren(alt)
    neu, _ = _slot("key.pem")
    assert _signiert_mit(tmp_path) == neu
    assert not [r for r in vault.rufe if r.startswith("POST")], "der Schlüssel des alten Zertifikats bleibt ungenutzt"


def test_standard_bestimmt_zertifikat_und_schluessel(vault, tmp_path):
    """Hin- und herschalten: altes Zertifikat im Vault, neues nur auf dem Gateway."""
    alt, key = _slot()
    vault.importieren(key)
    neu, _ = _slot("key.pem")
    for slot in (neu, alt, neu, alt):
        _standard(slot)
        assert _signiert_mit(tmp_path) == slot


def test_beide_im_vault_aeltere_version_wird_gefunden(vault, tmp_path):
    alt, k1 = _slot()
    vault.importieren(k1)
    neu, k2 = _slot()
    vault.importieren(k2)
    assert _signiert_mit(tmp_path) == neu
    _standard(alt)
    assert _signiert_mit(tmp_path) == alt
    assert [r for r in vault.rufe if r.startswith("POST")] == ["POST v2/sign", "POST v1/sign"]


def test_nach_dem_uebertragen_signiert_der_vault(vault, tmp_path):
    _, alt = _slot()
    vault.importieren(alt)
    neu, key = _slot("key.pem")
    assert _signiert_mit(tmp_path) == neu
    vault.importieren(key)
    assert _signiert_mit(tmp_path) == neu and vault.rufe[-1] == "POST v2/sign", "die gemerkte Fehlanzeige gilt nicht weiter"


def test_fehlanzeige_gilt_nur_bis_zum_naechsten_import(vault, tmp_path):
    """Übertragen wurden seither zwei Schlüssel; der gesuchte ist nicht der jüngste."""
    _, alt = _slot()
    vault.importieren(alt)
    neu, key = _slot("key.pem")
    assert _signiert_mit(tmp_path) == neu
    _, dritter = _slot()
    vault.importieren(key)
    vault.importieren(dritter)
    _standard(neu)
    assert _signiert_mit(tmp_path) == neu and vault.rufe[-1] == "POST v2/sign"


def test_elliptische_kurve(vault, tmp_path):
    _, alt = _slot(kurve=True)
    vault.importieren(alt)
    neu, key = _slot(kurve=True)
    vault.importieren(key)
    assert _signiert_mit(tmp_path) == neu


@pytest.mark.parametrize("status", [403, 500])
@pytest.mark.parametrize("modus,lokal", [("fallback", True), ("strict", False)])
def test_liste_nicht_lesbar_ist_eine_stoerung(vault, tmp_path, monkeypatch, status, modus, lokal):
    monkeypatch.setitem(settings_store._data, "KV_KEY_MODE", modus)
    _, alt = _slot()
    vault.importieren(alt)
    neu, _ = _slot("key.pem")
    vault.liste_status = status
    assert _signiert_mit(tmp_path) == (neu if lokal else None)


def test_einzelne_version_nicht_lesbar_wird_nicht_als_fehlt_gemerkt(vault):
    alt, k1 = _slot()
    vault.importieren(k1)
    _, k2 = _slot()
    vault.importieren(k2)
    pem = (smime_store.SMIME_DIR / EMAIL / "certs" / alt / "cert.pem").read_bytes()
    vault.einzel_status["v1"] = 503
    assert asyncio.run(keyvault.version_zum_zertifikat(EMAIL, pem)) == (keyvault.KEY_FEHLER, None)
    vault.einzel_status.clear()
    assert asyncio.run(keyvault.version_zum_zertifikat(EMAIL, pem)) == (keyvault.KEY_VORHANDEN, "v1")


def test_dauerhaft_gemischt_liest_die_liste_nur_einmal(vault, tmp_path):
    _, alt = _slot()
    vault.importieren(alt)
    _slot("key.pem")
    for _ in range(4):
        _signiert_mit(tmp_path)
    assert vault.rufe.count("GET /versions") == 1


def test_unpassende_signatur_geht_nie_hinaus(vault):
    """Zweites Netz: Auch wenn die Zuordnung einmal falsch wäre, prüft der Bau der Nachricht die Signatur."""
    _, fremd = _slot()
    vault.importieren(fremd)
    neu, _ = _slot()
    pem = (smime_store.SMIME_DIR / EMAIL / "certs" / neu / "cert.pem").read_bytes()
    assert asyncio.run(cms_sign.sign_smime_keyvault(MAIL, EMAIL, pem)) is None


def test_postfach_status_prueft_den_schluessel_zum_zertifikat(vault):
    _, alt = _slot()
    vault.importieren(alt)
    assert asyncio.run(health_check._check_kv_sign(EMAIL))["status"] == "ok"
    _slot("key.pem.bak")
    r = asyncio.run(health_check._check_kv_sign(EMAIL))
    assert r["status"] == "error" and "kein Schlüssel zum aktuellen Zertifikat" in str(r)


def test_status_wird_je_zertifikat_geprueft(vault, monkeypatch):
    """Unter der Adresse liegt ein Schlüssel, aber nicht der zum Standard-Zertifikat. Gemerkte Antworten zählen dabei nicht."""
    from webui.routen import smime as route
    alt, key = _slot("key.pem.bak")
    vault.importieren(key)
    neu, _ = _slot("key.pem.bak")
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG", {})
    monkeypatch.setattr(settings_store, "update", lambda w: settings_store._data.update(w))
    monkeypatch.setitem(settings_store._data, "KV_KEY_STATUS", {})

    def pruefen():
        import json
        return json.loads(asyncio.run(route.api_smime_kv_status_refresh()).body)["results"][EMAIL]
    d = pruefen()
    assert d["slots"] == {alt: "vorhanden", neu: "fehlt"} and d["exists"] is False
    vault.versionen.clear()
    assert pruefen()["slots"] == {alt: "fehlt", neu: "fehlt"}
