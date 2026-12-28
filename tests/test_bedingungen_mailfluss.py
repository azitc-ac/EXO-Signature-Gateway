"""Eine noch nicht bestätigte Fassung der Bedingungen sperrt kostenpflichtige Vorgänge, nie den Mailfluss."""
import ast
from pathlib import Path

import pytest

import handler
import legal_consent
from test_intern_und_auftrag import EXTERN, MAX, _lauf, _text, _sig, anlage  # noqa: F401

pytestmark = pytest.mark.usefixtures("gateway_signiert")

APP = Path(__file__).resolve().parent.parent / "app"


@pytest.fixture
def offen(monkeypatch):
    """Neue Fassung liegt vor, zugestimmt ist keiner."""
    gefragt = []
    monkeypatch.setattr(legal_consent, "fassung", lambda d: "99.0")
    monkeypatch.setattr(legal_consent, "has_valid_consent", lambda d: gefragt.append(d) or False)
    return gefragt


def test_mail_laeuft_mit_offener_zustimmung_signiert_durch(anlage, offen):  # noqa: F811
    assert not legal_consent.context_consented("billing_charge")        # die Sperre ist wirklich aktiv
    offen.clear()
    assert _lauf(MAX, [EXTERN]).startswith("250")
    assert _sig("Sig", MAX, MAX) in _text(anlage)
    assert offen == [], "der Mailfluss fragt nach der Zustimmung"


def test_gegenprobe_eine_sperre_im_mailfluss_faellt_auf(anlage, offen, monkeypatch):  # noqa: F811
    echt = handler.SignatureHandler.handle_DATA

    async def gesperrt(self, *a, **kw):
        return "451 gesperrt" if not legal_consent.context_consented("billing_charge") else await echt(self, *a, **kw)
    monkeypatch.setattr(handler.SignatureHandler, "handle_DATA", gesperrt)
    assert not _lauf(MAX, [EXTERN]).startswith("250") and offen


def test_neue_hub_bedingungen_sperren_den_lizenzkauf_nicht_die_kuendigung(monkeypatch):
    from fastapi.testclient import TestClient

    import hub_client
    from webui import app as wa, deps
    gerufen = []

    async def hub(aktion, daten):
        gerufen.append(aktion)
        return {"ok": True}
    monkeypatch.setattr(hub_client, "_license_json", hub)
    monkeypatch.setattr(legal_consent, "has_valid_consent", lambda d: d != "hub-terms")
    wa.app.dependency_overrides[deps._require_admin] = lambda: "chefin"
    try:
        with TestClient(wa.app) as c:
            for aktion in ("checkout", "quantity", "zahlungsweise"):
                assert c.post(f"/api/license/hub/{aktion}", json={}).status_code == 403, aktion
            for aktion in ("cancel", "portal"):
                assert c.post(f"/api/license/hub/{aktion}", json={}).status_code == 200, aktion
            assert gerufen == ["cancel", "portal"]
            monkeypatch.setattr(legal_consent, "has_valid_consent", lambda d: True)
            assert c.post("/api/license/hub/checkout", json={}).status_code == 200
    finally:
        wa.app.dependency_overrides.clear()


def test_sperre_nur_in_oberflaeche_und_hub_anbindung():
    """Wer die Zustimmung als Bedingung abfragt, steht hier. Ein Modul des Mailflusses gehört nicht dazu."""
    aus = set()
    for f in APP.rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Attribute) and n.attr in ("context_consented", "has_valid_consent"):
                aus.add(str(f.relative_to(APP)))
    assert aus == {"webui/app.py", "webui/routen/hub.py", "webui/routen/aktualisierung.py"}
