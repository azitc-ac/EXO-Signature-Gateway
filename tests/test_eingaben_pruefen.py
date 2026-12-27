"""Eingaben, die still Schaden anrichten: Hostname, doppeltes Relay-Gerät, fremdes Empfänger-Zertifikat, unschreibbare Vorlage."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import aussenadresse
import config
import settings_store
from webui.app import app
from webui.deps import _check_auth, _require_admin


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    for wache in (_require_admin, _check_auth):
        app.dependency_overrides[wache] = lambda: "admin"
    yield TestClient(app, raise_server_exceptions=False)
    for wache in (_require_admin, _check_auth):
        app.dependency_overrides.pop(wache, None)


# ── Hostname ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text, name", [("sig.firma.at", "sig.firma.at"), ("https://SIG.firma.at:8443/pfad", "sig.firma.at"),
                                        (" sig.firma.at. ", "sig.firma.at"), ("müller.at", "xn--mller-kva.at")])
def test_hostname_wird_auf_den_namen_gekuerzt(client, text, name):
    r = client.post("/api/setup/hostname", json={"hostname": text})
    assert r.status_code == 200 and r.json()["hostname"] == name == settings_store.get("PUBLIC_HOSTNAME")


@pytest.mark.parametrize("text", ["müll name", "sig", "", "10.99.0.5", "-sig.firma.at", "a_b.firma.at", "x" * 64 + ".at", "a..at", "<b>.at"])
def test_unbrauchbarer_hostname_wird_nicht_gespeichert(client, text):
    settings_store._data["PUBLIC_HOSTNAME"] = "alt.firma.at"
    assert client.post("/api/setup/hostname", json={"hostname": text}).status_code == 400
    if text:                                    # leer heißt über die Einstellungen „nicht gesetzt“
        assert client.post("/settings", json={"PUBLIC_HOSTNAME": text}).status_code == 400
    assert settings_store.get("PUBLIC_HOSTNAME") == "alt.firma.at"


def test_einrichtungsseite_prueft_denselben_weg():
    quelle = (Path(aussenadresse.__file__).parent / "main.py").read_text(encoding="utf-8")
    pruefung = quelle.index("aussenadresse.hostname_lesen(hostname)")
    assert pruefung < quelle.index('settings_store.update({"PUBLIC_HOSTNAME": hostname})')


# ── Relay-Gerät ──────────────────────────────────────────────────────────────

def test_vorhandenes_geraet_wird_beim_hinzufuegen_nicht_ueberschrieben(client, monkeypatch, tmp_path):
    import relay_hosts
    import smtp_relay
    monkeypatch.setattr(relay_hosts, "_DB_PATH", tmp_path / "relay.db", raising=False)
    monkeypatch.setattr(smtp_relay, "verfuegbar", lambda *a, **k: True, raising=False)
    ip = "10.99.7.21"
    relay_hosts.speichern(ip, kommentar="Scanner im Obergeschoss")
    try:
        r = client.post("/api/relay/geraet", json={"ip": ip, "kommentar": "K", "neu": True})
        assert r.status_code == 409 and "schon eingetragen" in r.json()["error"]
        assert relay_hosts.host(ip)["kommentar"] == "Scanner im Obergeschoss"
        assert client.post("/api/relay/geraet", json={"ip": ip, "kommentar": "Neu"}).status_code == 200, "Ändern in der Liste"
        assert relay_hosts.host(ip)["kommentar"] == "Neu"
    finally:
        relay_hosts.entfernen(ip)


# ── Empfänger-Zertifikat ─────────────────────────────────────────────────────

def _zertifikat(*adressen):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    k, n, t = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test")]), datetime.now(timezone.utc)
    b = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(1)
         .not_valid_before(t - timedelta(days=1)).not_valid_after(t + timedelta(days=30)))
    if adressen:
        b = b.add_extension(x509.SubjectAlternativeName([x509.RFC822Name(a) for a in adressen]), False)
    return b.sign(k, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)


def test_zertifikat_einer_anderen_person_erst_nach_rueckfrage(client, monkeypatch):
    import smime_store
    gespeichert = []
    monkeypatch.setattr(smime_store, "store_recipient_cert", lambda e, c, herkunft: gespeichert.append(e) or {"expiry": "x"})

    def senden(adresse, pem, **k):
        return client.post("/api/smime/recipient/upload", data={"email": adresse, **k}, files={"cert_file": ("a.pem", pem)})
    erika = _zertifikat("Erika@partner.example")
    r = senden("max@partner.example", erika)
    assert r.status_code == 409 and r.json()["andere_adresse"] == ["erika@partner.example"] and not gespeichert
    assert "keine E-Mail-Adresse" in senden("max@partner.example", _zertifikat()).json()["error"]
    assert senden("ERIKA@partner.example ", erika).status_code == 200
    assert senden("max@partner.example", erika, trotzdem="1").status_code == 200
    assert gespeichert == ["erika@partner.example", "max@partner.example"]


# ── Vorlagen ─────────────────────────────────────────────────────────────────

@pytest.fixture
def vorlagen(monkeypatch, tmp_path):
    ordner = tmp_path / "vorlagen"
    ordner.mkdir()
    (ordner / "signature.html").write_text("<p>alt</p>")
    (ordner / "Firma.html").write_text("<p>alt</p>")
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(ordner))
    return ordner


def test_schreibfehler_behaelt_den_editor_samt_eingabe(client, vorlagen, monkeypatch):
    echt = Path.write_text

    def voll(self, *a, **k):
        if self.parent == vorlagen:
            raise PermissionError(13, "Permission denied")
        return echt(self, *a, **k)
    monkeypatch.setattr(Path, "write_text", voll)
    r = client.post("/template", data={"template_name": "Firma", "html_content": "<p>MEIN NEUER TEXT</p>"})
    assert "MEIN NEUER TEXT" in r.text and "Zugriffsrechte" in r.text and "Internal Server Error" not in r.text
    r = client.post("/api/templates/Neu/create", json={"kind": "signatur"})
    assert r.status_code == 500 and "Zugriffsrechte" in r.json()["detail"]


@pytest.mark.parametrize("weg", ["create", "rename", "duplicate"])
def test_zu_langer_name_wird_abgewiesen(client, vorlagen, weg):
    lang = "N" * 300
    pfad, rumpf = (f"/api/templates/{lang}/create", {"kind": "signatur"}) if weg == "create" else (f"/api/templates/Firma/{weg}", {"ziel": lang})
    r = client.post(pfad, json=rumpf)
    assert r.status_code == 400 and "zu lang" in r.json()["detail"]
    assert sorted(p.name for p in vorlagen.iterdir()) == ["Firma.html", "signature.html"]


# ── Abnahme und Betreff ──────────────────────────────────────────────────────

def test_abnahme_behauptet_ohne_zertifikat_keinen_betrieb(monkeypatch):
    import abnahme
    import tls_stand
    monkeypatch.setattr(tls_stand, "stand", lambda: {"datei": None, "geladen": None, "neustart_noetig": False})
    assert abnahme._tls_neustart()["zustand"] == abnahme.ENTFAELLT


def test_betreff_nennt_die_interne_signatur_nicht_verschluesselung(monkeypatch):
    import email
    import email.policy

    import graph_reinject
    import handler
    gesendet = []
    monkeypatch.setattr(handler, "_ist_eigener_absender", lambda a: True)
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "graph")
    monkeypatch.setattr(graph_reinject, "send_via_graph_mime", lambda a, b, roh, *r: gesendet.append(
        str(email.message_from_bytes(roh, policy=email.policy.default)["Subject"])) or True)
    handler._send_ndr("a@firma.at", ["x@y.example"], override_body="x", grund="interne Signatur an externe Empfänger")
    handler._send_ndr("a@firma.at", ["x@y.example"], override_body="x")
    assert gesendet == ["Nicht zugestellt: interne Signatur an externe Empfänger", "Nicht zugestellt: Verschlüsseln nicht möglich"]
    quelle = Path(handler.__file__).read_text(encoding="utf-8")
    stelle = quelle.index("Grund: Unter der Mail steht die Signatur für Kollegen")
    assert 'grund="Signatur für Kollegen' in quelle[stelle - 250:stelle]


# ── Zertifikat eines eigenen Postfachs ───────────────────────────────────────

def _p12(*adressen):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import pkcs12
    k, n, t = ec.generate_private_key(ec.SECP256R1()), x509.Name([]), datetime.now(timezone.utc)
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(1)
         .not_valid_before(t - timedelta(days=1)).not_valid_after(t + timedelta(days=30))
         .add_extension(x509.SubjectAlternativeName([x509.RFC822Name(a) for a in adressen]), False).sign(k, hashes.SHA256()))
    return pkcs12.serialize_key_and_certificates(b"x", k, c, None, serialization.NoEncryption())


def test_eigenes_zertifikat_muss_auf_das_postfach_lauten(client, monkeypatch, tmp_path):
    import selfservice
    import smime_store
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path / "smime", raising=False)
    monkeypatch.setattr(selfservice, "validate_token", lambda t: "max@firma.at")
    settings_store._data["NOTIFY_CERT_RENEWAL"] = False
    settings_store._data["MAILBOX_CONFIG"] = {"g": {"primary": "max@firma.at", "known_addresses": ["max@firma.at", "m.muster@firma.at"], "smime": True}}

    def senden(p12, weg="/api/smime/upload", **k):
        return client.post(weg, data={"email": "max@firma.at", **k}, files={"p12_file": ("a.p12", p12)})
    fremd = _p12("anna@firma.at")
    r = senden(fremd)
    assert r.status_code == 409 and r.json()["andere_adresse"] == ["anna@firma.at"] and not smime_store.list_user_certs("max@firma.at")
    r = senden(fremd, "/api/smime/renew/t")
    assert r.status_code == 400 and "anna@firma.at" in r.json()["detail"], "der Postfachinhaber kann es nicht erzwingen"
    assert senden(_p12("M.Muster@firma.at")).status_code == 200, "Zweitadresse desselben Postfachs"
    assert senden(fremd, trotzdem="1").status_code == 200
