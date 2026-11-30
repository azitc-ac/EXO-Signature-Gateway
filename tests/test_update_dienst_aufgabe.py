"""Aufgabe „Update-Dienst auf dem Host einrichten“ (v1.14.5).

Bis v1.14.4 richtete nur die Azure-Vorlage den Update-Dienst ein; wer nach der
Docker-Anleitung installierte, hatte einen Knopf „Jetzt aktualisieren“ ohne
Wirkung. Die Prüfung liest den Heartbeat, den der Dienst jede Minute schreibt.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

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


def test_aufgabe_und_abnahme_nutzen_dieselbe_pruefung():
    a = {x.kennung: x for x in aufgaben.AUFGABEN}["update-dienst"]
    assert a.pruefung is abnahme._update_dienst
    assert a.seit == "1.14.5"
    assert abnahme._update_dienst in abnahme.PRUEFUNGEN
