"""Abgebrochene Hintergrundläufe werden sichtbar (scheduler._job / scheduler.abgebrochen) — auch der Schutz
gegen Schreibwege an settings_store.aendern() vorbei."""
import inspect
import logging
import re
from types import SimpleNamespace

import pytest

import aufgaben
import scheduler
import settings_store
from webui import deps


@pytest.fixture(autouse=True)
def _sauber(monkeypatch):
    monkeypatch.setattr(scheduler, "_abgebrochen", {})
    monkeypatch.setattr(settings_store, "_verstoesse", {})


def test_ein_abgebrochener_lauf_wird_gemeldet_und_beim_erfolg_gelöscht(caplog):
    def probejob():
        raise RuntimeError("kaputt")
    with caplog.at_level(logging.ERROR, logger="scheduler"):
        scheduler._job("_probejob", probejob)
    assert [a["name"] for a in scheduler.abgebrochen()] == ["probejob"]   # ohne Anzeigenamen: der Name selbst
    assert "kaputt" in scheduler.abgebrochen()[0]["grund"]
    assert any("probejob abgebrochen" in r.getMessage() for r in caplog.records)
    scheduler._job("_probejob", lambda: None)
    assert scheduler.abgebrochen() == []


def test_meldung_verschwindet_nach_24_stunden():
    scheduler._job("_probejob", lambda: 1 / 0)
    t = scheduler._abgebrochen["probejob"][0]
    assert scheduler.abgebrochen(t + 23 * 3600)
    assert scheduler.abgebrochen(t + 25 * 3600) == []


def test_gesperrter_schreibversuch_im_scheduler_wird_auch_gemeldet_wenn_der_lauf_ihn_abfaengt(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()

    def lauf_der_selbst_abfaengt():
        try:
            settings_store.update({"CA_USER_CONFIG": {}})
        except Exception:                                       # noqa: BLE001
            pass
    import threading
    t = threading.Thread(target=lambda: scheduler._job("_probe", lauf_der_selbst_abfaengt), name="scheduler")
    t.start()
    t.join()
    meldungen = scheduler.abgebrochen()
    assert [m["name"] for m in meldungen] == ["lauf_der_selbst_abfaengt"], meldungen   # ohne Anzeigenamen
    assert "CA_USER_CONFIG" in meldungen[0]["grund"]


def test_jeder_lauf_der_schleife_geht_durch_job():
    """Struktur: im Fadenrumpf steht kein Lauf mehr als nacktes `_name()`."""
    rumpf = inspect.getsource(scheduler._loop)
    nackt = re.findall(r"^\s+(_[a-z_]+)\(\)\s*$", rumpf, flags=re.M)
    assert nackt == [], nackt
    assert rumpf.count("_job(") >= 20


def test_band_zeigt_abgebrochene_laeufe(monkeypatch):
    monkeypatch.setattr(aufgaben, "offene", lambda: [])
    g = deps.templates.env.globals
    for name, wert in (("wartung_gemeldet", None), ("waechter_gemeldet", None), ("lernmodus_rest_min", 0),
                       ("bypass_gemeldet", None), ("exo_abgewiesen_gemeldet", None), ("scheduler_steht", None)):
        monkeypatch.setitem(g, name, lambda w=wert: w)
    monkeypatch.setitem(g, "zustellfehler_stand", lambda: {"wiederholt": 0, "aufgegeben": 0})
    req = SimpleNamespace(state=SimpleNamespace(user_role="admin", angemeldet=True), url=SimpleNamespace(path="/"))

    def seite():
        return deps.templates.env.get_template("base.html").render(request=req, active="")
    assert 'id="scheduler-abbruch-banner"' not in seite()
    monkeypatch.setitem(g, "scheduler_abgebrochen", lambda: [{"name": "owa_signatur", "seit": 0, "grund": "x"}])
    html = seite()
    assert 'id="scheduler-abbruch-banner"' in html and "owa_signatur" in html


def test_jeder_lauf_hat_einen_anzeigenamen():
    rumpf = inspect.getsource(scheduler._loop) + inspect.getsource(scheduler._nachfass_schleife)
    namen = set(re.findall(r"_job\('_([a-z_]+)'", rumpf))
    assert len(namen) >= 20
    assert namen == set(scheduler.LAUF_NAMEN), namen ^ set(scheduler.LAUF_NAMEN)


def test_das_band_nennt_den_anzeigenamen():
    scheduler._job("_sync_ooo", lambda: 1 / 0)
    assert scheduler.abgebrochen()[0]["name"] == "Abwesenheitsabgleich"
