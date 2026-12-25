"""Einrichtung: Eine unsinnige Client-ID gilt nicht als „konfiguriert“, ein Moduswechsel nennt die Folge für S/MIME."""
import pytest

import settings_store
from test_ui_browser import browser, seite, server  # noqa: F401


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient
    from webui import deps
    from webui.app import app
    monkeypatch.setitem(app.dependency_overrides, deps._require_admin, lambda: "admin")
    return TestClient(app)


@pytest.mark.parametrize("wert, ok", [("keine-guid", False), ("00000000-0000-0000-0000", False), ("https://portal.azure.com", False),
                                      (" 11111111-2222-3333-4444-555555555555 ", True)])
def test_client_id_wird_geprueft(client, monkeypatch, wert, ok):
    gespeichert = {}
    monkeypatch.setattr(settings_store, "update", gespeichert.update)
    r = client.post("/api/setup/bootstrap-client", json={"client_id": wert})
    assert (r.status_code == 200) is ok, r.text
    if ok:
        assert gespeichert["BOOTSTRAP_CLIENT_ID"] == wert.strip()
    else:
        assert not gespeichert and "Client-ID" in r.json()["detail"]


@pytest.mark.parametrize("modus, fragt", [("graph", True), ("addin", True), ("graph_plus", False)])
def test_moduswechsel_warnt_vor_smime(seite, monkeypatch, modus, fragt):  # noqa: F811
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG", {"max@firma.at": {"smime": True}, "erika@firma.at": {"sig": True}})
    pg = seite("/setup")
    gesendet = []
    pg.evaluate("() => { window._fragen = []; window.confirm = t => { _fragen.push(t); return false; }; }")
    pg.route("**/settings", lambda r: (gesendet.append(r.request.post_data_json), r.fulfill(json={"ok": False, "error": "x"}))
             if r.request.method == "POST" else r.fallback())
    pg.evaluate("""m => { document.querySelector('input[name="reinject-mode-wizard"][value="' + m + '"]').checked = true;
      return saveModeSelection(); }""", modus)
    fragen = pg.evaluate("_fragen")
    assert bool(fragen) is fragt and bool(gesendet) is not fragt
    if fragt:
        assert "Bei 1 Postfach" in fragen[0] and "kein S/MIME" in fragen[0]
