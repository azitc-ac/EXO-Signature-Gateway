"""Automatisch aktualisieren (app/auto_update.py): Fenster, Reihenfolge Gateway → Betriebssystem, zweiter Schritt nur nach
Erfolg, Restzeit, Fortsetzen über den Neustart des Containers."""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import auto_update  # noqa: E402
import config  # noqa: E402
import os_update  # noqa: E402
import settings_store  # noqa: E402
import update_stand  # noqa: E402
import updater  # noqa: E402

Z = ZoneInfo("Europe/Berlin")


@pytest.fixture
def welt(monkeypatch, tmp_path):
    werte = {"AUTO_UPDATE_GATEWAY": True, "AUTO_UPDATE_OS": True, "AUTO_UPDATE_BEGINN": "03:00", "AUTO_UPDATE_DAUER_MIN": 180,
             "LOG_TIMEZONE": "Europe/Berlin"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    monkeypatch.setattr(settings_store, "update", lambda u: werte.update(u))
    w = type("W", (), {})()
    w.werte, w.neu, w.gw_status, w.os_status = werte, "9.9.9", {"state": "success"}, {"state": "", "auftrag_liegt": False}
    w.auftraege, w.mails, w.os_an = [], [], True
    monkeypatch.setattr(updater, "TRIGGER", tmp_path / ".update-trigger")
    monkeypatch.setattr(updater, "check_update", lambda k, v: {"ok": True})
    monkeypatch.setattr(update_stand, "merken", lambda e: None)
    monkeypatch.setattr(update_stand, "_kanal", lambda: "release")
    monkeypatch.setattr(update_stand, "verfuegbar", lambda: w.neu)
    monkeypatch.setattr(updater, "get_status", lambda: w.gw_status)
    monkeypatch.setattr(updater, "watcher_ok", lambda: True)

    def req(von, ver, channel):
        w.auftraege.append(("gateway", von, channel))
        w.gw_status = {"state": "running"}
        return {"ok": True}
    monkeypatch.setattr(updater, "request_update", req)

    def os_anf(von):
        w.auftraege.append(("os", von))
        w.os_status = {"state": "laeuft", "auftrag_liegt": True}
        return {"ok": True}
    monkeypatch.setattr(os_update, "anfordern", os_anf)
    monkeypatch.setattr(os_update, "stand", lambda: {"text": "", "eingespielt": [], "neustart_noetig": False, **w.os_status})
    monkeypatch.setattr(auto_update, "_os_steht_an", lambda: w.os_an)
    monkeypatch.setattr(auto_update, "_mail", lambda d: w.mails.append(dict(d)))
    monkeypatch.setattr(config, "VERSION", "9.9.8")
    return w


# Bezugstag relativ zu heute (kein fester Zeitpunkt, tests/test_keine_zeitbomben.py); tag=3 ist „morgen“, 2 „heute“.
_HEUTE = datetime.now(Z).replace(hour=12, minute=0, second=0, microsecond=0)


def _t(h, m=0, tag=3):
    return (_HEUTE + timedelta(days=tag - 2)).replace(hour=h, minute=m)


def _nacht(tag=2):
    return (_HEUTE + timedelta(days=tag - 2)).strftime("%Y-%m-%d")


def test_fenster_ueber_mitternacht_ist_eine_nacht(welt):
    welt.werte.update(AUTO_UPDATE_BEGINN="23:00", AUTO_UPDATE_DAUER_MIN=180)
    assert auto_update.fenster(_t(23, 30, 2)) == (_nacht(), 150)
    assert auto_update.fenster(_t(1, 0, 3)) == (_nacht(), 60)
    assert auto_update.fenster(_t(2, 0, 3)) is None and auto_update.fenster(_t(22, 59, 2)) is None


def test_aus_ab_werk():
    assert settings_store.DEFAULTS["AUTO_UPDATE_GATEWAY"] is False and settings_store.DEFAULTS["AUTO_UPDATE_OS"] is False
    assert "_AUTO_UPDATE" in settings_store.INTERNAL_KEYS


def test_ausserhalb_des_fensters_nichts(welt):
    auto_update.takt(_t(12))
    assert welt.auftraege == []


def test_erst_gateway_dann_os_nach_erfolg(welt):
    auto_update.takt(_t(3, 5))
    assert welt.auftraege == [("gateway", "Automatik", "release")]
    auto_update.takt(_t(3, 6))                                   # läuft noch
    assert len(welt.auftraege) == 1
    welt.gw_status = {"state": "success"}                        # neuer Container, gesund
    config.VERSION = "9.9.9"
    auto_update.takt(_t(3, 20))
    assert welt.auftraege[1] == ("os", "Automatik")
    welt.os_status = {"state": "fertig", "auftrag_liegt": False, "text": "ok", "eingespielt": [{}, {}]}
    auto_update.takt(_t(3, 40))
    d = welt.werte["_AUTO_UPDATE"]
    assert d["schritt"] == "fertig" and d["gateway"] == "eingespielt" and d["os"] == "eingespielt" and d["os_pakete"] == 2
    assert len(welt.mails) == 1
    auto_update.takt(_t(4))                                       # dieselbe Nacht: nicht noch einmal
    assert len(welt.auftraege) == 2 and len(welt.mails) == 1


def test_gateway_gescheitert_kein_os(welt):
    auto_update.takt(_t(3, 5))
    welt.gw_status = {"state": "error", "log": "Die neue Fassung startete nicht gesund.\n…"}
    auto_update.takt(_t(3, 20))
    d = welt.werte["_AUTO_UPDATE"]
    assert d["gateway"] == "gescheitert" and "gesund" in d["gateway_text"] and d["schritt"] == "fertig"
    assert [a[0] for a in welt.auftraege] == ["gateway"] and welt.mails


def test_kein_gateway_update_noetig_dann_os(welt):
    welt.neu = ""
    auto_update.takt(_t(3, 5))
    assert welt.auftraege == [("os", "Automatik")]


def test_nichts_ansteht_keine_mail(welt):
    welt.neu, welt.os_an = "", False
    auto_update.takt(_t(3, 5))
    assert welt.auftraege == [] and welt.mails == [] and welt.werte["_AUTO_UPDATE"]["schritt"] == "fertig"


def test_zu_wenig_restzeit_beginnt_nichts(welt):
    auto_update.takt(_t(5, 40))                                  # 20 Minuten übrig
    assert welt.auftraege == []


def test_os_nur_mit_genug_restzeit_nach_dem_gateway(welt):
    auto_update.takt(_t(3, 5))
    welt.gw_status = {"state": "success"}
    auto_update.takt(_t(5, 30))                                  # 30 Minuten übrig: Gateway fertig, OS nicht mehr
    assert [a[0] for a in welt.auftraege] == ["gateway"] and welt.werte["_AUTO_UPDATE"]["schritt"] == "fertig"


def test_nur_os_eingeschaltet(welt):
    welt.werte["AUTO_UPDATE_GATEWAY"] = False
    auto_update.takt(_t(3, 5))
    assert welt.auftraege == [("os", "Automatik")]


def test_laufender_schritt_endet_auch_nach_dem_fenster(welt):
    auto_update.takt(_t(3, 5))
    welt.werte["AUTO_UPDATE_GATEWAY"] = welt.werte["AUTO_UPDATE_OS"] = False
    welt.gw_status = {"state": "error", "log": "x"}
    auto_update.takt(_t(9))
    assert welt.werte["_AUTO_UPDATE"]["gateway"] == "gescheitert" and welt.mails


def test_mail_maskiert_und_nennt_ergebnis(monkeypatch):
    import notification
    gesendet = []
    monkeypatch.setattr(notification, "_get_notify_to", lambda: "it@firma.at")
    monkeypatch.setattr(notification, "_should_notify", lambda k: k == "NOTIFY_AUTO_UPDATE")
    monkeypatch.setattr(notification, "_graph_send", lambda to, betreff, html: gesendet.append((betreff, html)) or True)
    assert notification.send_auto_update({"gateway": "gescheitert", "gateway_text": "<b>x</b>", "os": "", "neustart_noetig": True})
    betreff, html = gesendet[0]
    assert betreff == "Automatisches Update: gescheitert" and "&lt;b&gt;" in html and "Neustart" in html
