"""Aufbewahrung: eigene Frist fürs Mailprotokoll, Größendeckel der Protokolldateien, Abbrüche im Protokoll, begrenzte Container-Ausgabe."""
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

import fristen  # noqa: E402
import log_manager  # noqa: E402
import settings_store  # noqa: E402


# ── Umstellung über init(): Dort liegen die Vorgaben schon unter der Datei ──────────────────────────────────────

@pytest.fixture
def start(tmp_path, monkeypatch):
    datei = tmp_path / "settings.json"
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", datei)
    monkeypatch.setattr(settings_store, "_data", {})

    def _start(inhalt):
        datei.write_text(json.dumps(inhalt), encoding="utf-8")
        settings_store._data = {}
        settings_store.init()
        return fristen.tage("LOG_RETENTION_DAYS"), fristen.tage("NACHWEIS_RETENTION_DAYS")
    return _start


@pytest.mark.parametrize("bisher,erwartet", [(30, (30, 90)), ("30", (30, 90)), (7, (7, 7)), ("700", (700, 700)), (None, (30, 90))])
def test_update_uebernimmt_einen_selbst_gewaehlten_wert_fuer_beide_fristen(start, bisher, erwartet):
    alt = {"_SCHEMA_VERSION": 15, "TENANT_ID": "t"}
    if bisher is not None:
        alt["LOG_RETENTION_DAYS"] = bisher
    assert start(alt) == erwartet


def test_nach_der_umstellung_sind_beide_fristen_unabhaengig(start):
    assert start({"_SCHEMA_VERSION": settings_store.SETTINGS_SCHEMA_VERSION, "LOG_RETENTION_DAYS": 7,
                  "NACHWEIS_RETENTION_DAYS": 365}) == (7, 365)


def test_mailprotokoll_und_portal_folgen_ihrer_eigenen_frist():
    for datei in ("main.py", "portal_store.py", "webui/routen/betrieb.py"):
        assert 'fristen.tage("NACHWEIS_RETENTION_DAYS")' in (WURZEL / "app" / datei).read_text(encoding="utf-8"), datei
    assert 'fristen.tage("LOG_RETENTION_DAYS")' not in (WURZEL / "app/portal_store.py").read_text(encoding="utf-8")


# ── Protokolldateien ────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(log_manager, "LOG_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def datei(ordner):
    h = log_manager._Protokolldatei(str(ordner / "app.log"), when="midnight", backupCount=30, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(message)s"))
    yield h
    h.close()


def _satz(text):
    return logging.LogRecord("t", logging.INFO, "", 0, text, None, None)


def test_grosse_dateien_werden_geteilt_und_keine_zeile_geht_verloren(ordner, datei, monkeypatch):
    monkeypatch.setattr(log_manager, "TEIL_BYTES", 500)
    for i in range(200):
        datei.emit(_satz(f"zeile-{i:04d}"))
    teile = log_manager.rotierte_dateien()
    assert len(teile) >= 3, "mehrere Wechsel am selben Tag"
    alles = "".join(f.read_text(encoding="utf-8") for f in [*reversed(teile), ordner / "app.log"])
    assert alles.split() == [f"zeile-{i:04d}" for i in range(200)], "vollständig und in der richtigen Reihenfolge"


def test_auch_ueber_mitternacht_ersetzt_nichts_die_teile_des_tages(ordner, datei, monkeypatch):
    monkeypatch.setattr(log_manager, "TEIL_BYTES", 100)
    for i in range(30):
        datei.emit(_satz(f"tag-{i:04d}"))
    monkeypatch.setattr(log_manager, "TEIL_BYTES", 10**9)
    vorher = len(log_manager.rotierte_dateien())
    datei.rolloverAt = int(time.time()) - 1                    # Mitternacht ist vorbei
    datei.emit(_satz("neuer-tag"))
    assert len(log_manager.rotierte_dateien()) == vorher + 1
    alles = "".join(f.read_text(encoding="utf-8") for f in ordner.iterdir())
    assert all(f"tag-{i:04d}" in alles for i in range(30))


def test_teil_zehn_kommt_nach_teil_zwei(ordner):
    for n in ("app.log.2027-01-02", "app.log.2027-01-02.2", "app.log.2027-01-02.10", "app.log.2027-01-01", "app.log.2027-01-02.gz"):
        (ordner / n).write_text("x", encoding="utf-8")
    assert [f.name for f in log_manager.rotierte_dateien()] == [
        "app.log.2027-01-02.10", "app.log.2027-01-02.2", "app.log.2027-01-02", "app.log.2027-01-01"]


def test_ueber_der_gesamtgroesse_gehen_die_aeltesten(ordner, monkeypatch):
    monkeypatch.setattr(log_manager, "GESAMT_BYTES", 250)
    for t in (1, 2, 3, 4):
        (ordner / f"app.log.2027-01-0{t}").write_bytes(b"x" * 100)
    (ordner / "app.log").write_bytes(b"x" * 40)
    log_manager._cleanup(3650)
    assert sorted(f.name for f in ordner.iterdir()) == ["app.log", "app.log.2027-01-03", "app.log.2027-01-04"]


def test_nach_tagen_geht_nur_was_zu_alt_ist_nie_die_laufende_datei(ordner):
    for name, alter in (("app.log", 99), ("app.log.2027-01-01", 40), ("app.log.2027-01-02", 5)):
        (ordner / name).write_text("x", encoding="utf-8")
        os.utime(ordner / name, (time.time() - alter * 86400,) * 2)
    log_manager._cleanup(30)
    assert sorted(f.name for f in ordner.iterdir()) == ["app.log", "app.log.2027-01-02"]


# ── Abbrüche ────────────────────────────────────────────────────────────────────────────────────────────────────

_PROBE = """
import sys, pathlib
sys.path.insert(0, {app!r})
import log_manager
log_manager.LOG_DIR = pathlib.Path({ordner!r})
log_manager.abstuerze_festhalten()
{rest}
"""


def _probe(ordner, rest):
    return subprocess.run([sys.executable, "-c", _PROBE.format(app=str(WURZEL / "app"), ordner=str(ordner), rest=rest)],
                          capture_output=True, text=True, timeout=60)


def test_abbruch_beim_start_steht_im_protokoll_bevor_es_eingerichtet_ist(tmp_path):
    p = _probe(tmp_path, "import gibt_es_nicht_xyz")
    text = (tmp_path / "app.log").read_text(encoding="utf-8")
    assert p.returncode == 1
    assert "CRITICAL" in text and "Das Gateway ist abgebrochen" in text and "gibt_es_nicht_xyz" in text and "Traceback" in text


def test_abbruch_in_einem_hintergrundfaden_steht_im_protokoll(tmp_path):
    _probe(tmp_path, "import threading\nt = threading.Thread(target=lambda: 1/0, name='probe-faden'); t.start(); t.join()")
    text = (tmp_path / "app.log").read_text(encoding="utf-8")
    assert "probe-faden" in text and "ZeroDivisionError" in text


def test_main_faengt_abbrueche_vor_den_uebrigen_importen_ab():
    text = (WURZEL / "app/main.py").read_text(encoding="utf-8")
    assert text.index("log_manager.abstuerze_festhalten()") < text.index("import scheduler") < text.index("from webui.app import")


# ── Container-Ausgabe ───────────────────────────────────────────────────────────────────────────────────────────

def test_jeder_dienst_begrenzt_seine_ausgabe():
    dienste = yaml.safe_load((WURZEL / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
    assert len(dienste) >= 2
    for name, d in dienste.items():
        assert d.get("logging") == {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}}, name
