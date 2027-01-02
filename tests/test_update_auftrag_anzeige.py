"""Vom Knopf bis zur Anzeige: Zwischen Auftrag und erstem „läuft“ des Update-Dienstes darf die Seite weder „kein Vorgang“
noch einen alten Erfolg sehen. Echter update-watcher.sh, Auftrag über den Schreibweg der Anwendung, Anzeige über
status_fuer(), wie die Route sie liefert."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

import updater

sys.path.insert(0, str(Path(__file__).resolve().parent))
from update_dienst_umgebung import host  # noqa: E402,F401


@pytest.fixture
def seite(tmp_path, monkeypatch):
    daten = tmp_path / "daten"
    daten.mkdir()
    monkeypatch.setattr(updater._updater, "trigger", daten / ".update-trigger")
    monkeypatch.setattr(updater._updater, "status_file", daten / ".update-status")
    monkeypatch.setattr(updater, "LETZTES", daten / "update_letztes.json")
    return daten


def test_liegender_auftrag_zaehlt_als_laufend_auch_vor_einem_alten_erfolg(seite):
    (seite / ".update-status").write_text(json.dumps({"state": "success", "version_before": "1.0.0",
                                                      "version_after": "1.1.0", "log": "ok"}))
    (seite / ".update-trigger").write_text('{"channel": "main"}')
    d = updater.status_fuer("1.1.0")
    assert d["state"] == "running" and "Update-Dienst" in d["log"], d


def test_nicht_abgeholter_auftrag_wird_nach_der_frist_zurueckgezogen(seite):
    t = seite / ".update-trigger"
    t.write_text('{"channel": "main"}')
    alt = time.time() - updater.AUFTRAG_FRIST_S - 5
    os.utime(t, (alt, alt))
    d = updater.status_fuer("1.1.0")
    assert d["state"] == "error" and "nicht abgeholt" in d["log"] and "nichts geändert" in d["log"], d
    assert not t.exists()


def test_neuer_auftrag_legt_das_alte_ergebnis_ab(seite):
    (seite / ".update-status").write_text(json.dumps({"state": "success", "version_before": "1.0.0",
                                                      "version_after": "1.1.0", "finished": "2027-01-01T10:00:00Z"}))
    assert updater._updater._write_trigger(updater._updater.trigger, {"channel": "main"})["ok"]
    assert not (seite / ".update-status").exists()
    assert json.loads(updater.LETZTES.read_text())["version_after"] == "1.1.0"


def test_vom_auftrag_bis_zur_anzeige_nie_ohne_vorgang(host, monkeypatch):
    """GitHub antwortet langsam (die Erreichbarkeitsprüfung darf bis 30 s dauern). Die ganze Zeit über zeigt die Seite
    „läuft“, und am Ende den Erfolg der neuen Fassung."""
    host.lauf()                                                # erster Start: Trennung, Sicherungswerkzeug
    echt = shutil.which("git")
    (host.bin / "git").write_text(f'#!/bin/bash\ncase " $* " in *" ls-remote "*) sleep 3;; esac\nexec "{echt}" "$@"\n')
    (host.bin / "git").chmod(0o755)
    daten = host.ordner / "data"
    monkeypatch.setattr(updater._updater, "trigger", daten / ".update-trigger")
    monkeypatch.setattr(updater._updater, "status_file", daten / ".update-status")
    monkeypatch.setattr(updater, "LETZTES", daten / "update_letztes.json")
    (daten / ".update-status").write_text(json.dumps({"state": "success", "version_before": "0.9.0",
                                                      "version_after": "1.0.0", "log": "alt"}))
    assert updater._updater._write_trigger(updater._updater.trigger, {"channel": "main"})["ok"]
    dienst = subprocess.Popen(["bash", str(host.ordner / "update-watcher.sh")], env=host.umgebung,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, start_new_session=True)
    gesehen = []
    try:
        while dienst.poll() is None:
            laufend = (host.lage / "container").read_text().strip()    # die Fassung, mit der der Server gerade läuft
            gesehen.append(updater.status_fuer(laufend)["state"])
            time.sleep(0.05)
    finally:
        if dienst.poll() is None:
            dienst.kill()
        fehler = dienst.communicate(timeout=30)[1]
    assert dienst.returncode == 0, fehler
    folge = [z for i, z in enumerate(gesehen) if i == 0 or gesehen[i - 1] != z]
    assert folge in (["running"], ["running", "success"]), folge
    ende = updater.status_fuer("1.1.0")
    assert ende["state"] == "success" and ende["version_after"] == "1.1.0", ende
    assert json.loads(updater.LETZTES.read_text())["version_after"] == "1.0.0"


def test_seite_fuehrt_das_letzte_update_beim_abfragen_mit():
    quelle = (Path(__file__).resolve().parent.parent / "app/webui/templates/_betrieb_aktualisierung.html").read_text()
    i = quelle.index("async function _updPoll()")
    rumpf = quelle[i:quelle.index("\n}\n", i)]
    assert re.search(r"(?m)^\s*_updLetztesZeigen\(d\.letztes\);", rumpf), "vor der Fallunterscheidung, nicht auskommentiert"
