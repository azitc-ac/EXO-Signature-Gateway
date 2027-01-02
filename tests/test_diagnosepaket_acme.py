"""Diagnosepaket: Aus data/acme gehen nur benannte Dateien und Felder ins Paket.

Geprüft wird das FERTIGE Paket über alle Dateien, mit einem frisch erzeugten Wegwerfschlüssel, nicht die
Hilfsfunktion allein.
"""
import io
import json
import zipfile

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import settings_store
import support_upload

TOKEN1, TOKEN2, CSR = "tokenteil-eins-4711", "tokenteil-zwei-0815", "Y3NyLWRlci1iYXNlNjQtd2Vnd2VyZg"


def _wegwerf_pem() -> str:
    schluessel = ec.generate_private_key(ec.SECP256R1())
    return schluessel.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode()


def _pem_rumpf(pem: str) -> list[str]:
    """Die Base64-Zeilen des Schlüssels: Sie dürfen in keiner Form im Paket stehen, auch nicht ohne Kopfzeilen."""
    return [z for z in pem.splitlines() if z and not z.startswith("-----")]


@pytest.fixture
def acme_paket(monkeypatch, tmp_path):
    import config
    import log_manager
    import mail_audit
    monkeypatch.setattr(settings_store, "get_all", lambda: {"LOG_LEVEL": "INFO"})
    monkeypatch.setattr(log_manager, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(mail_audit, "query_events", lambda **kw: [])
    offen, gescheitert, konto = _wegwerf_pem(), _wegwerf_pem(), _wegwerf_pem()
    acme = tmp_path / "acme"
    acme.mkdir()
    gemeinsam = {"token_part1": TOKEN1, "token_part2": TOKEN2, "csr_der_b64": CSR,
                 "challenge_type": "email-reply-00", "directory_url": "https://acme-staging.example/directory",
                 "created": "2027-01-02T08:00:00+00:00", "expires": "2027-01-03T08:00:00+00:00",
                 "order_url": "https://acme-staging.example/order/1", "from_address": "acme@example.org"}
    (acme / "orders.json").write_text(json.dumps({
        "max@firma.at": {**gemeinsam, "status": "waiting_challenge", "flow_id": "ab12cd34", "cert_key_pem": offen},
        "erika@firma.at": {**gemeinsam, "status": "error", "error": "Finalize 500", "error_detail": "x",
                           "versuche": 3, "schritt": "finalize", "cert_key_pem": gescheitert},
    }), encoding="utf-8")
    (acme / "antworten.json").write_text(json.dumps({TOKEN1: {"stand": "ZUGESTELLT"}}), encoding="utf-8")
    (acme / "account_key_max_firma.at.pem").write_text(konto, encoding="utf-8")
    (acme / "account_url_max_firma.at.txt").write_text("https://acme-staging.example/acct/42", encoding="utf-8")
    (acme / "nebenbei.json").write_text(json.dumps({"irgendwas": konto}), encoding="utf-8")
    roh, _name = support_upload.build_bundle([])
    z = zipfile.ZipFile(io.BytesIO(roh))
    inhalt = {n: z.read(n).decode("utf-8", errors="replace") for n in z.namelist()}
    return inhalt, (offen, gescheitert, konto)


def test_nur_benanntes_im_ganzen_paket(acme_paket):
    inhalt, schluessel = acme_paket
    alles = "\n".join(inhalt.values())
    assert "PRIVATE KEY" not in alles
    for pem in schluessel:
        for zeile in _pem_rumpf(pem):
            assert zeile not in alles
            assert zeile not in alles.replace("\\n", "\n")
    for geheim in (TOKEN1, TOKEN2, CSR):
        assert geheim not in alles, geheim


def test_bestellungen_nur_mit_den_benannten_feldern(acme_paket):
    inhalt, _ = acme_paket
    bestellungen = json.loads(inhalt["acme/orders.json"])
    assert set(bestellungen) == {"max@firma.at", "erika@firma.at"}
    for zustand in bestellungen.values():
        assert set(zustand) <= set(support_upload.ACME_FELDER)
    assert bestellungen["max@firma.at"]["status"] == "waiting_challenge"
    assert bestellungen["erika@firma.at"] == {
        "status": "error", "error": "Finalize 500", "error_detail": "x", "versuche": 3, "schritt": "finalize",
        "challenge_type": "email-reply-00", "directory_url": "https://acme-staging.example/directory",
        "created": "2027-01-02T08:00:00+00:00", "expires": "2027-01-03T08:00:00+00:00"}


def test_nur_bekannte_acme_dateien(acme_paket):
    inhalt, _ = acme_paket
    assert sorted(n for n in inhalt if n.startswith("acme/")) == [
        "acme/account_url_max_firma.at.txt", "acme/orders.json"]


def test_zweites_netz_auch_mit_escape():
    """Steht ein Schlüssel in einer anderen Datei des Pakets, auch JSON-kodiert, fällt er trotzdem heraus."""
    pem = _wegwerf_pem()
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as zf:
        b = support_upload._Bereinigt(zf)
        b.writestr("a.txt", "vorher\n" + pem + "nachher")
        b.writestr("b.json", json.dumps({"k": pem}))
        b.writestr("c.bin", pem.encode())
    z = zipfile.ZipFile(io.BytesIO(puffer.getvalue()))
    for n in z.namelist():
        t = z.read(n).decode()
        assert "PRIVATE KEY" not in t, n
        assert all(zeile not in t for zeile in _pem_rumpf(pem)), n
    assert z.read("a.txt").decode().startswith("vorher\n<privater Schlüssel entfernt>")
