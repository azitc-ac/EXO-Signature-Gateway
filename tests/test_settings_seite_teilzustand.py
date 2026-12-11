"""/settings antwortet auch, wenn der Einstellungsspeicher nur einen Teil der Schlüssel hält.

`{{ s.NOTIFICATION_MAILBOX | tojson }}` ergibt bei fehlendem Schlüssel Undefined und damit einen Fehler
(„not JSON serializable“). `get()` fällt bei einem fehlenden Schlüssel auf DEFAULTS zurück; die Ansicht
für Vorlagen (`get_all()`, `public_view()`) muss dasselbe tun."""
import pytest

pytest.importorskip("starlette.testclient")


@pytest.fixture
def klient(monkeypatch):
    from fastapi import Request
    from starlette.testclient import TestClient
    from webui import app as wa

    def _angemeldet(request: Request) -> str:
        request.state.angemeldet = True
        return "testadmin"
    wa.app.dependency_overrides[wa._check_auth] = _angemeldet
    wa.app.dependency_overrides[wa._require_admin] = _angemeldet
    with TestClient(wa.app, raise_server_exceptions=True) as c:
        yield c
    wa.app.dependency_overrides.clear()


def test_settings_seite_mit_teilzustand(klient, monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "_data", {"LOG_LEVEL": "INFO"})
    r = klient.get("/settings")
    assert r.status_code == 200


def test_public_view_und_get_all_haben_jeden_schluessel(monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "_data", {"LOG_LEVEL": "INFO"})
    for ansicht in (settings_store.get_all(), settings_store.public_view()):
        assert set(settings_store.DEFAULTS) <= set(ansicht)
        assert ansicht["NOTIFICATION_MAILBOX"] == settings_store.DEFAULTS["NOTIFICATION_MAILBOX"]
        assert ansicht["LOG_LEVEL"] == "INFO"
