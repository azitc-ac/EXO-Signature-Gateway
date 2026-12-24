"""Aufgabe „Update-Dienst auf dem Host einrichten“.

Die Azure-Vorlage richtet den Update-Dienst selbst ein; bei einer Installation
nach der Docker-Anleitung fehlt er, und „Jetzt aktualisieren“ bliebe ohne
Wirkung. Die Prüfung liest den Heartbeat, den der Dienst jede Minute schreibt.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import pytest  # noqa: E402

import abnahme  # noqa: E402
import aufgaben  # noqa: E402
import update_core  # noqa: E402
import updater  # noqa: E402


def _heartbeat(tmp_path, monkeypatch, alter_s: float | None):
    hb = tmp_path / ".update-heartbeat"
    if alter_s is not None:
        hb.write_text("x")
        t = time.time() - alter_s
        os.utime(hb, (t, t))
        (tmp_path / ".update-helfer").write_text(f"{updater.HELFER_STUFE}\n")
        os.utime(tmp_path / ".update-helfer", (t, t))
    monkeypatch.setattr(updater._updater, "heartbeat", hb)


def test_frischer_heartbeat_ist_ok(tmp_path, monkeypatch):
    _heartbeat(tmp_path, monkeypatch, 30)
    assert abnahme._update_dienst()["zustand"] == abnahme.OK


def test_ohne_heartbeat_ist_offen(tmp_path, monkeypatch):
    _heartbeat(tmp_path, monkeypatch, None)
    p = abnahme._update_dienst()
    assert p["zustand"] == abnahme.OFFEN
    assert "install-update-watcher.sh" in p["zu_tun"]


def test_alter_heartbeat_ist_offen(tmp_path, monkeypatch):
    _heartbeat(tmp_path, monkeypatch, update_core.HEARTBEAT_MAX_AGE_S + 60)
    assert abnahme._update_dienst()["zustand"] == abnahme.OFFEN


@pytest.mark.parametrize("marke", [None, "2\n", "", "liegengeblieben"])
def test_aelterer_dienst_ist_offen(tmp_path, monkeypatch, marke):
    """Er lebt, prüft aber den Start der neuen Fassung nicht."""
    _heartbeat(tmp_path, monkeypatch, 30)
    datei = tmp_path / ".update-helfer"
    if marke is None:
        datei.unlink()
    elif marke == "liegengeblieben":            # von einem neueren Dienst, der nicht mehr läuft
        t = time.time() - update_core.HEARTBEAT_MAX_AGE_S - 120
        os.utime(datei, (t, t))
    else:
        datei.write_text(marke)
    p = abnahme._update_dienst()
    assert p["zustand"] == abnahme.OFFEN and "älterer Update-Dienst" in p["befund"]
    assert "install-update-watcher.sh" in p["zu_tun"]


def test_stufe_ist_die_des_dienstes():
    dienst = (Path(__file__).resolve().parent.parent / "update-watcher.sh").read_text(encoding="utf-8")
    assert re.search(r"^HELFER_STUFE=(\d+)", dienst, re.M).group(1) == str(updater.HELFER_STUFE)


def test_einrichten_startet_einen_laufenden_dienst_neu():
    """`enable --now` lässt einen laufenden Dienst, wie er ist."""
    skript = (Path(__file__).resolve().parent.parent / "install-update-watcher.sh").read_text(encoding="utf-8")
    assert re.search(r"^systemctl restart exo-gateway-updater$", skript, re.M)


def test_aufgabe_und_abnahme_nutzen_dieselbe_pruefung():
    a = {x.kennung: x for x in aufgaben.AUFGABEN}["update-dienst"]
    assert a.pruefung is abnahme._update_dienst
    assert a.seit == "1.14.5"
    assert abnahme._update_dienst in abnahme.PRUEFUNGEN


@pytest.mark.parametrize("lage, dienst, schritt", [("heutiger", (True, False), "Aktiv"), ("alter", (True, True), "Veraltet"),
                                                   ("keiner", (False, False), "Nicht erkannt")])
def test_einrichtung_und_betrieb_sagen_dasselbe_wie_die_abnahme(tmp_path, monkeypatch, lage, dienst, schritt):
    import sso
    from starlette.testclient import TestClient
    from webui import app as wa
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-update-dienst")
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    _heartbeat(tmp_path, monkeypatch, None if lage == "keiner" else 30)
    if lage == "alter":
        (tmp_path / ".update-helfer").unlink()
    c = TestClient(wa.app, base_url="https://testserver", follow_redirects=False)
    c.cookies.set(sso.SESSION_COOKIE, sso.create_session_cookie("x@example.org", role=sso.ROLE_ADMIN))
    d = c.get("/api/system/update/watcher-status").json()
    assert (d["ok"], d["veraltet"]) == dienst
    seite = c.get("/setup").text
    kopf = seite[seite.index('id="step-watcher"'):seite.index('id="step-watcher-inhalt"')]
    assert re.search(r'class="step-status [a-z]+">([^<]+)<', kopf).group(1) == schritt
    assert ('id="watcher-installer"' in seite) is (lage != "heutiger")
    assert (abnahme._update_dienst()["zustand"] == abnahme.OK) is (lage == "heutiger")


def test_abruflimit_von_github_ist_verstaendlich(monkeypatch):
    import urllib.error

    def limit(*a, **k):
        raise urllib.error.HTTPError("https://api.github.com/x", 403, "rate limit exceeded", {}, None)
    monkeypatch.setattr(updater._updater, "_get", limit)
    monkeypatch.setattr(updater._updater, "read_remote_version", lambda: None)
    for kanal in ("release", "main"):
        d = updater.check_update(kanal, "1.17.0")
        assert d["ok"] is False and "in einer Stunde" in d["error"] and "403" not in d["error"]
