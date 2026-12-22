"""Einstellungsdatei: Größe, größte Schlüssel, Stufen (5 MB Hinweis, 10 MB Warnung), Warnzeile im Protokoll."""
from __future__ import annotations

import json
import logging

import pytest

import einstellungsgroesse as eg
import settings_store


@pytest.fixture
def datei(monkeypatch, tmp_path):
    p = tmp_path / "settings.json"
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", p)
    monkeypatch.setattr(settings_store, "letzter_schreibvorgang", {})     # sonst die Dauer aus einem früheren Test
    eg._cache.clear()
    eg._gewarnt["tag"] = ""

    def schreiben(daten):
        p.write_text(json.dumps(daten))
    return schreiben


def test_stufen_an_den_grenzen():
    assert eg.stufe(eg.HINWEIS_BYTES - 1) == "ok" and eg.stufe(eg.HINWEIS_BYTES) == "hinweis"
    assert eg.stufe(eg.WARNUNG_BYTES - 1) == "hinweis" and eg.stufe(eg.WARNUNG_BYTES) == "warnung"


def test_drei_groesste_schluessel_in_der_reihenfolge(datei):
    datei({"klein": "x", "a": "y" * 500, "b": "y" * 5000, "c": "y" * 50, "d": "y" * 20000})
    assert [k for k, _ in eg.groesste_schluessel()] == ["d", "b", "a"]


def test_cache_folgt_der_datei(datei):
    datei({"a": "y" * 100})
    assert eg.groesste_schluessel()[0][0] == "a"
    datei({"neu": "y" * 9000, "a": "y"})
    assert eg.groesste_schluessel()[0][0] == "neu"


def test_kachel_ok_nennt_groesse_ohne_warnzusatz(datei):
    datei({"a": "y" * 1000})
    m = eg.messen()
    assert m["stufe"] == "ok" and m["text"] == ""          # im Normalzustand: nur die Größe, kein Schlüsselname


def test_langsames_schreiben_steht_auch_im_normalzustand(datei):
    datei({"a": "y"})
    settings_store.letzter_schreibvorgang["dauer_s"] = 0.13
    assert eg.messen()["text"] == "Schreiben 130 ms"
    settings_store.letzter_schreibvorgang["dauer_s"] = eg.SCHREIBDAUER_ANZEIGE_S / 2
    assert eg.messen()["text"] == ""


def test_warnung_nennt_drei_namen_und_protokolliert_einmal_am_tag(datei, caplog):
    datei({"gross1": "y" * (eg.WARNUNG_BYTES // 2), "gross2": "y" * (eg.WARNUNG_BYTES // 3),
           "gross3": "y" * (eg.WARNUNG_BYTES // 4), "klein": "y"})
    m = eg.messen()
    assert m["stufe"] == "warnung"
    assert all(n in m["text"] for n in ("gross1", "gross2", "gross3")) and "klein" not in m["text"]
    assert "ganze Datei" in m["text"]
    with caplog.at_level(logging.WARNING, logger="einstellungsgroesse"):
        eg.pruefen()
        eg.pruefen()
    zeilen = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(zeilen) == 1 and "gross1" in zeilen[0].getMessage() and "gross3" in zeilen[0].getMessage()


def test_hinweisstufe_schreibt_nichts_ins_protokoll(datei, caplog):
    datei({"a": "y" * (eg.HINWEIS_BYTES + 10)})
    assert eg.messen()["stufe"] == "hinweis"
    with caplog.at_level(logging.WARNING, logger="einstellungsgroesse"):
        eg.pruefen()
    assert not caplog.records


def test_fehlende_datei_keine_kachel(datei):
    assert eg.messen() is None


def test_schreibdauer_wird_beim_speichern_festgehalten(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.letzter_schreibvorgang.clear()
    settings_store.sammelschreiben(ersetzen={"_OOO_LAST": {"gesamt": 1}})
    assert settings_store.letzter_schreibvorgang["dauer_s"] >= 0
    assert eg.messen()["dauer_s"] == settings_store.letzter_schreibvorgang["dauer_s"]


def test_verdrahtung_kachel_und_scheduler():
    from pathlib import Path
    app = Path(__file__).resolve().parent.parent / "app"
    assert "einstellungsgroesse" in (app / "webui/routen/aktualisierung.py").read_text()
    assert "einstellungsgroesse.pruefen()" in (app / "scheduler.py").read_text()
    html = (app / "webui/templates/dashboard.html").read_text()
    assert "d.einstellungsdatei" in html and "sys-disk-crit" in html


def test_schwellen_sind_5_und_10_mb():
    assert eg.HINWEIS_BYTES == 5 * 1024 * 1024 and eg.WARNUNG_BYTES == 10 * 1024 * 1024


def test_schreibdauer_erst_ab_100_ms_und_verstaendliche_namen(datei, monkeypatch):
    datei({"_OOO_STATE": "y" * (eg.HINWEIS_BYTES + 10), "x": "y"})
    monkeypatch.setitem(settings_store.letzter_schreibvorgang, "dauer_s", 0.02)
    m = eg.messen()
    assert "ms" not in m["text"] and "Abwesenheit (_OOO_STATE" in m["text"]
    monkeypatch.setitem(settings_store.letzter_schreibvorgang, "dauer_s", 0.25)
    assert "Schreiben 250 ms" in eg.messen()["text"]


def test_durchsicht_gate_gibt_die_kachel_fest_vor():
    from pathlib import Path
    q = (Path(__file__).parent.parent / "tools" / "durchsicht_gate.py").read_text(encoding="utf-8")
    assert '"einstellungsdatei"' in q.split('pfad == "/api/system/info"')[1].split("elif pfad")[0]
