"""Update-Dienst und Sicherung vor dem Update: Der echte update-watcher.sh sichert vor dem Wechsel des Stands, im
laufenden Betrieb, und ohne Sicherung kein Update. Echter git-Ordner, nur docker ist nachgebaut (Aufrufe in $LAGE)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from update_dienst_umgebung import host  # noqa: E402,F401

REPO = Path(__file__).resolve().parent.parent


def test_update_sichert_vorher_im_laufenden_betrieb(host):
    host.lauf()                                         # erster Start: Trennung von Programm und Daten
    vor = len(host.aufrufe())
    host.lauf({"channel": "main"})
    st = host.status()
    assert st["state"] == "success", st
    assert (host.ordner / "VERSION").read_text().strip() == "1.1.0"
    begleit = [json.loads(p.read_text()) for p in host.ablage.glob("vor-update-*.json")]
    assert len(begleit) == 1, list(host.ablage.iterdir())
    b = begleit[0]
    assert (b["von"], b["commit"], b["kanal"]) == ("1.0.0", host.alt, "main"), "gesichert wird der Stand VOR dem Wechsel"
    assert "Sicherung vor dem Update:" in st["log"]
    assert "compose stop" not in host.aufrufe()[vor:], "die Sicherung hält das Gateway nicht an"
    anzeige = json.loads((host.ordner / "data" / ".vor-update-sicherung").read_text())
    assert anzeige["ok"] and [e["datei"] for e in anzeige["liste"]] == [b["datei"]]
    assert anzeige["ordner"] == str(host.ablage) and anzeige["halten"] == 3


def test_ohne_sicherung_kein_update(host):
    host.lauf()
    if host.ablage.exists():
        shutil.rmtree(host.ablage)
    host.ablage.write_text("kein Ordner")               # Ablage unbrauchbar: die Sicherung scheitert
    vor = len(host.aufrufe())
    host.lauf({"channel": "main"})
    st = host.status()
    assert st["state"] == "error", st
    assert "Ohne Sicherung kein Update. Es wurde nichts geändert." in st["log"]
    assert st["rolled_back"] is False
    assert (host.ordner / "VERSION").read_text().strip() == "1.0.0"
    assert not any(x.startswith("compose up") for x in host.aufrufe()[vor:])


def test_dienst_kopiert_werkzeug_und_raeumt_beim_start_auf(host):
    host.lauf()
    assert (host.ordner / ".git" / "vor_update_sicherung.py").is_file()
    assert (host.ordner / ".git" / "vor_update_zuordnung.txt").is_file()
    anzeige = json.loads((host.ordner / "data" / ".vor-update-sicherung").read_text())
    assert anzeige["ok"] and anzeige["liste"] == [] and "aufgeräumt" in anzeige["text"]


def test_helfer_stufe_gleich_in_dienst_und_anwendung():
    import re
    text = (REPO / "update-watcher.sh").read_text(encoding="utf-8")
    stufe = re.search(r"^HELFER_STUFE = (\d+)$", (REPO / "app" / "updater.py").read_text(encoding="utf-8"), re.M)[1]
    assert f"HELFER_STUFE={stufe} " in text and int(stufe) >= 10
    assert "10 = Sicherung vor jedem Update" in text


def test_anzeige_ein_satz_aus_der_liste_des_dienstes(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO / "app"))
    import updater
    monkeypatch.setattr(updater, "SICHERUNG_STAND", tmp_path / ".vor-update-sicherung")
    assert updater.sicherung_vor_update() == "", "ohne Angabe (älterer Dienst) kein Satz"
    (tmp_path / ".vor-update-sicherung").write_text("kaputt")
    assert updater.sicherung_vor_update() == ""
    stand = {"ok": True, "ordner": "/opt/exo-gateway-sicherung", "halten": 3, "frist_tage": 30, "liste": []}
    (tmp_path / ".vor-update-sicherung").write_text(json.dumps(stand))
    assert updater.sicherung_vor_update().endswith("Noch keine Sicherung.")
    stand["liste"] = [{"datei": "vor-update-1.20.0-beta.57-20270102-063033.tar.gz", "von": "1.20.0-beta.57", "zeit": "20270102-063033"},
                      {"datei": "x", "von": "1.20.0-beta.56", "zeit": "20261230-101010"}]
    (tmp_path / ".vor-update-sicherung").write_text(json.dumps(stand))
    satz = updater.sicherung_vor_update()
    assert "in /opt/exo-gateway-sicherung (höchstens 3, je höchstens 30 Tage alt)" in satz
    assert "Zuletzt am 02.01.2027 06:30 vor dem Update von v1.20.0-beta.57, 2 vorhanden." in satz
    (tmp_path / ".vor-update-sicherung").write_text(json.dumps({"ok": False, "text": "x"}))
    assert updater.sicherung_vor_update() == ""


def test_oberflaeche_zeigt_den_satz_und_den_weg_zurueck():
    t = (REPO / "app" / "webui" / "templates" / "_betrieb_aktualisierung.html").read_text(encoding="utf-8")
    assert 'id="upd-sicherung" hidden' in t and "docs/betrieb.md#zurück-auf-den-stand-vor-dem-update" in t
    assert "getElementById('upd-sicherung-text').textContent = d.sicherung" in t, "Text, nie innerHTML"
    r = (REPO / "app" / "webui" / "routen" / "aktualisierung.py").read_text(encoding="utf-8")
    assert '"sicherung": updater.sicherung_vor_update()' in r
    assert "## Zurück auf den Stand vor dem Update" in (REPO / "docs" / "betrieb.md").read_text(encoding="utf-8")


def test_kein_update_waehrend_zurueckgespielt_wird(host):
    host.lauf()
    halter = subprocess.Popen([sys.executable, "-I", "-c", (
        "import fcntl, os, sys, time\n"
        "fd = os.open(sys.argv[1], os.O_CREAT | os.O_WRONLY, 0o600); fcntl.flock(fd, fcntl.LOCK_EX)\n"
        "print('gesperrt', flush=True); time.sleep(60)\n"), str(host.ordner / ".git" / "vor-update.sperre")],
        stdout=subprocess.PIPE, text=True)
    try:
        assert halter.stdout.readline().strip() == "gesperrt"
        host.lauf({"channel": "main"})
    finally:
        halter.kill()
        halter.wait(10)
    st = host.status()
    assert st["state"] == "error" and "gerade eine Sicherung zurückgespielt" in st["log"], st
    assert (host.ordner / "VERSION").read_text().strip() == "1.0.0" and not list(host.ablage.glob("vor-update-*.tar.gz"))
    host.lauf({"channel": "main"})                       # Sperre frei: das Update läuft, und die Sperre bleibt nicht hängen
    assert host.status()["state"] == "success"


def test_fehlt_nur_die_kopie_des_werkzeugs_kein_update(host):
    host.lauf()
    kopie = host.ordner / ".git" / "vor_update_sicherung.py"
    kopie.unlink()
    kopie.mkdir()                                         # die Kopie lässt sich nicht anlegen (wie bei voller Platte)
    host.lauf({"channel": "main"})
    st = host.status()
    assert st["state"] == "error" and "ließ sich nicht" in st["log"] and "Ohne Sicherung kein Update" in st["log"], st
    assert (host.ordner / "VERSION").read_text().strip() == "1.0.0"
