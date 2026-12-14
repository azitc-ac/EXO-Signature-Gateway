"""Der Reiter „S/MIME-Optionen“ in /self ruft die Endpunkte des Senden-Add-ins mit der Sitzung der Seite
(Cookie oder X-Addin-Session). Nur eine Adresse zählt; ohne Sitzung 401; das Notfall-Login scheidet aus."""
import pytest

URL = "/api/addin/senden/optionen"


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient
    from webui import app as app_modul, deps
    from webui.routen import addin_verfassen as av

    async def _keine_addin_anmeldung(request):
        return ""
    monkeypatch.setattr(av, "anmelde_adresse", _keine_addin_anmeldung)
    monkeypatch.setattr(deps, "_get_session_user", lambda request: request.headers.get("x-test-sitzung", ""))
    import smime_optionen as so
    monkeypatch.setattr(so, "aktiv", lambda: True)
    return TestClient(app_modul.app)


def test_sitzung_der_selfservice_seite_genuegt(client):
    r = client.get(URL, headers={"x-test-sitzung": "Erika@Firma.Example"})
    assert r.status_code == 200 and r.json()["aktiv"] is True


@pytest.mark.parametrize("benutzer", ["", "admin", "keine-adresse"])
def test_ohne_adresse_keine_anmeldung(client, benutzer):
    assert client.get(URL, headers={"x-test-sitzung": benutzer}).status_code == 401
    assert client.post(URL, json={"signieren": False}, headers={"x-test-sitzung": benutzer}).status_code == 401
