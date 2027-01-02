"""Benannte Beta, Seite des Gateways: Was der Knopf annimmt und was im Auftrag an den Update-Dienst steht.

Der Update-Dienst prüft selbst (tests/test_benannte_beta.py). Hier geht es um die Rückmeldung am Knopf und darum, dass
„zurück“ nur in den Auftrag kommt, wenn die Fassung älter ist und die Oberfläche es ausdrücklich geschickt hat.
"""
import json

import pytest

import settings_store
import updater

COMMIT = "c" * 40


def _liste(version, kanal="beta", commit=COMMIT):
    return f"version {version}\nkanal {kanal}\ngateway sha256:{'a' * 64}\nmta sha256:{'b' * 64}\ncommit {commit}\n"


@pytest.fixture
def gw(tmp_path, monkeypatch):
    u = updater._GatewayUpdater(repo="x/y", user_agent="t", data_dir=str(tmp_path))
    dateien = {}
    u.dateien = dateien

    def _get(url, *a, **k):
        name = url.rsplit("/", 1)[1]
        if name not in dateien:
            raise RuntimeError("404")
        return dateien[name]
    monkeypatch.setattr(u, "_get", _get)
    monkeypatch.setattr(updater, "_signatur_pruefen", lambda text, sig: None if sig == "gut" else (_ for _ in ()).throw(ValueError("sig")))
    monkeypatch.setattr(updater, "stufe", lambda: 9)
    monkeypatch.setitem(settings_store._data, "UPDATE_QUELLE", "github")
    monkeypatch.setitem(settings_store._data, "UPDATE_SELBST_BAUEN", False)

    def freigeben(version, name=None, sig="gut", **k):
        name = name or f"IMAGE-DIGESTS-{version}"
        dateien[name], dateien[name + ".sig"] = _liste(version, **k), sig
    u.freigeben = freigeben
    u.auftrag = lambda: json.loads(u.trigger.read_text())
    return u


def test_neuere_benannte_beta_geht_ohne_zurueck(gw):
    gw.freigeben("1.20.0-beta.52")
    r = gw.request_update("max", "1.20.0-beta.50", channel="main", target_version="v1.20.0-beta.52")
    assert r["ok"], r
    a = gw.auftrag()
    assert a["target_version"] == "1.20.0-beta.52" and a["channel"] == "main" and "zurueck" not in a


def test_aeltere_nur_ausdruecklich(gw):
    gw.freigeben("1.20.0-beta.50")
    r = gw.request_update("max", "1.20.0-beta.52", channel="main", target_version="1.20.0-beta.50")
    assert not r["ok"] and "Zurück auf v1.20.0-beta.50" in r["error"] and not gw.trigger.exists()
    assert gw.request_update("max", "1.20.0-beta.52", channel="main", target_version="1.20.0-beta.50", zurueck=True)["ok"]
    assert gw.auftrag()["zurueck"] is True


def test_zurueck_wird_bei_neuerer_nicht_mitgeschickt(gw):
    gw.freigeben("1.20.0-beta.52")
    assert gw.request_update("max", "1.20.0-beta.50", channel="main", target_version="1.20.0-beta.52", zurueck=True)["ok"]
    assert "zurueck" not in gw.auftrag()


def test_ohne_benannte_liste_traegt_die_juengste_mit_passender_fassung(gw):
    gw.freigeben("1.20.0-beta.51", name="IMAGE-DIGESTS")
    assert gw.request_update("max", "1.20.0-beta.50", channel="main", target_version="1.20.0-beta.51")["ok"]


@pytest.mark.parametrize("wie", ["fehlt", "signatur", "andere_fassung", "kanal_stable", "ohne_commit"])
def test_ohne_gueltige_liste_kein_auftrag(gw, wie):
    if wie == "signatur":
        gw.freigeben("1.20.0-beta.52", sig="falsch")
    elif wie == "andere_fassung":
        gw.freigeben("1.20.0-beta.53", name="IMAGE-DIGESTS-1.20.0-beta.52")
        gw.freigeben("1.20.0-beta.53", name="IMAGE-DIGESTS")
    elif wie == "kanal_stable":
        gw.freigeben("1.20.0-beta.52", kanal="stable")
    elif wie == "ohne_commit":
        gw.freigeben("1.20.0-beta.52", commit="")
    r = gw.request_update("max", "1.20.0-beta.50", channel="main", target_version="1.20.0-beta.52")
    assert not r["ok"] and "für diese Fassung nicht verfügbar" in r["error"] and not gw.trigger.exists()


@pytest.mark.parametrize("ziel, teil", [("1.20.0", "heißt etwa"), ("beta.52", "heißt etwa"), ("1.20.0-beta.52; x", "heißt etwa"),
                                        ("1.20.0-beta.50", "läuft bereits")])
def test_falsche_oder_laufende_fassung(gw, ziel, teil):
    gw.freigeben("1.20.0-beta.50")
    r = gw.request_update("max", "1.20.0-beta.50", channel="main", target_version=ziel)
    assert not r["ok"] and teil in r["error"] and not gw.trigger.exists()


def test_aelterer_update_dienst_bekommt_keinen_auftrag(gw, monkeypatch):
    gw.freigeben("1.20.0-beta.52")
    monkeypatch.setattr(updater, "stufe", lambda: 8)
    r = gw.request_update("max", "1.20.0-beta.50", channel="main", target_version="1.20.0-beta.52")
    assert not r["ok"] and "Update-Dienst" in r["error"] and not gw.trigger.exists()


def test_nur_von_github(gw, monkeypatch):
    gw.freigeben("1.20.0-beta.52")
    monkeypatch.setitem(settings_store._data, "UPDATE_QUELLE", "spiegel")
    r = gw.request_update("max", "1.20.0-beta.50", channel="main", target_version="1.20.0-beta.52")
    assert not r["ok"] and "nur bei GitHub" in r["error"]


def test_ohne_ziel_wie_bisher(gw):
    assert gw.request_update("max", "1.20.0-beta.50", channel="main")["ok"]
    a = gw.auftrag()
    assert "target_version" not in a and "zurueck" not in a


def test_kanal_stabil_unveraendert_nur_aus_ziele(gw, monkeypatch):
    monkeypatch.setattr(gw, "ziele", lambda laufend: [{"version": "1.19.0", "zurueck": False}])
    assert not gw.request_update("max", "1.18.0", channel="release", target_version="1.18.5")["ok"]
    assert gw.request_update("max", "1.18.0", channel="release", target_version="1.19.0")["ok"]


def test_route_nimmt_zurueck_nur_als_echtes_true():
    import inspect
    from webui.routen import aktualisierung
    quelle = inspect.getsource(aktualisierung.api_system_update)
    assert 'zurueck = body.get("zurueck") is True' in quelle and "zurueck=zurueck" in quelle
