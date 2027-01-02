"""Ein alter Erfolg in .update-status wird nicht als „Update erfolgreich“ gezeigt, wenn eine andere Fassung läuft.

Maßgeblich ist die Fassung des Servers: Direkt nach dem Update trägt die offene Seite noch die alte, die Meldung muss
trotzdem kommen.
"""
import json

import pytest

import config
import updater


@pytest.fixture
def status(tmp_path, monkeypatch):
    datei = tmp_path / ".update-status"
    monkeypatch.setattr(updater._updater, "status_file", datei)
    monkeypatch.setattr(updater, "LETZTES", tmp_path / "update_letztes.json")

    def schreiben(**d):
        datei.write_text(json.dumps(d))
        return datei
    return schreiben


def test_erfolg_der_laufenden_fassung_kommt(status):
    """Der Fall direkt nach dem Update: Die Seite trug 1.20.0-beta.50, der Server läuft schon mit beta.52."""
    datei = status(state="success", version_before="1.20.0-beta.50", version_after="1.20.0-beta.52", log="ok")
    d = updater.status_fuer("1.20.0-beta.52")
    assert d["state"] == "success" and d["version_after"] == "1.20.0-beta.52" and datei.exists()


@pytest.mark.parametrize("laufend", ["1.20.0-beta.56", "1.20.0-beta.40"])
def test_alter_erfolg_einer_anderen_fassung_wird_still_abgelegt(status, laufend):
    """Ungelesener Erfolg 39 → 47 in der Statusdatei, es läuft eine andere Fassung."""
    datei = status(state="success", version_before="1.20.0-beta.39", version_after="1.20.0-beta.47", log="ok")
    assert updater.status_fuer(laufend) == {"state": "idle"} and not datei.exists()
    assert json.loads(updater.LETZTES.read_text())["version_after"] == "1.20.0-beta.47"


def test_v_vorn_und_leerzeichen_zaehlen_nicht(status):
    status(state="success", version_after="v1.20.0-beta.52 ")
    assert updater.status_fuer("1.20.0-beta.52")["state"] == "success"


@pytest.mark.parametrize("d", [{"state": "running", "version_after": "1.0.0"}, {"state": "error", "version_after": "1.0.0"},
                               {"state": "success"}, {"state": "idle"}])
def test_andere_zustaende_bleiben(status, d):
    datei = status(**d)
    assert updater.status_fuer("1.20.0-beta.52") == d and datei.exists()


def test_route_prueft_gegen_die_fassung_des_servers(status, monkeypatch):
    from fastapi.testclient import TestClient
    from webui.app import app
    from webui.routen import aktualisierung
    monkeypatch.setattr(config, "VERSION", "1.20.0-beta.56")
    app.dependency_overrides[aktualisierung._require_admin] = lambda: "max"
    try:
        status(state="success", version_before="1.20.0-beta.39", version_after="1.20.0-beta.47")
        assert TestClient(app).get("/api/system/update/status").json()["state"] == "idle"
        status(state="success", version_before="1.20.0-beta.47", version_after="1.20.0-beta.56")
        assert TestClient(app).get("/api/system/update/status").json()["state"] == "success"
    finally:
        app.dependency_overrides.clear()
