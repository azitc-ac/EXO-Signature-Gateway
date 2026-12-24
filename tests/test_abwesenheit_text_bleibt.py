"""Selbstbedienung: Ohne zugewiesene Vorlage bleibt der Abwesenheitstext in Exchange stehen."""

import pytest
from fastapi.testclient import TestClient

import abwesenheit
import settings_store
from webui.app import app
from webui.deps import _require_self
from webui.routen import selfservice as route

ICH = "erika@firma.at"


@pytest.fixture
def abw(monkeypatch, tmp_path):
    """Selbstbedienung ohne Netz. `lage`: {"exchange": Stand, "vorlage": Name, "geschrieben": [(intern, extern, status)]}"""
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store._data.update({"SELF_SERVICE_ENABLED": True, "ABWESENHEIT_AKTIV": True, "MAILBOX_CONFIG": {ICH: {"primary": ICH, "sig": True}}})
    lage = {"exchange": {"status": "disabled", "internalReplyMessage": "<p>Mich vertritt Max.</p>", "externalReplyMessage": "<p>Extern</p>"},
            "vorlage": "", "geschrieben": []}

    async def lesen(upn, token):
        return "ok", lage["exchange"]

    async def setzen(upn, token, setting, html, html_extern=None, status=None, start=None, ende=None):
        lage["geschrieben"].append((html, html_extern, status))

    async def token():
        return "t"

    async def rendern(*a, **k):
        return "<p>Vorlage</p>", "<p>Vorlage</p>", "Vorlage"
    monkeypatch.setattr(abwesenheit, "_get_setting", lesen)
    monkeypatch.setattr(abwesenheit, "_patch_setting", setzen)
    monkeypatch.setattr(route.graph_client, "_acquire_token_async", token)
    monkeypatch.setattr(route, "_effektive_vorlagen", lambda e: (lage["vorlage"], ""))
    monkeypatch.setattr(route, "_render_oof_fuer", rendern)
    app.dependency_overrides[_require_self] = lambda: ICH
    lage["senden"] = lambda **k: TestClient(app).post("/api/self/save", json={"bereich": "abwesenheit", **k})
    yield lage
    app.dependency_overrides.pop(_require_self, None)


@pytest.mark.parametrize("status", ["disabled", "alwaysEnabled"])
def test_ohne_vorlage_bleibt_der_eigene_text(abw, status):
    assert abw["senden"](oof_status=status).status_code == 200
    assert abw["geschrieben"] == [("<p>Mich vertritt Max.</p>", "<p>Extern</p>", status)]


def test_mit_vorlage_gilt_die_vorlage(abw):
    abw["vorlage"] = "Abwesenheit"
    assert abw["senden"](oof_status="alwaysEnabled").status_code == 200 and abw["geschrieben"][0][0] == "<p>Vorlage</p>"
