"""Letztes Update: Ergebnis und Weg (fertiges Abbild oder Selbstbau samt Grund) bleiben nach dem Schließen des Dialogs sichtbar."""
import json
import re
from pathlib import Path

import pytest

import updater

WURZEL = Path(__file__).resolve().parent.parent
GELADEN = "Kanal main\nPulling …\nFertiges Abbild v1.17.145 von ghcr.io verwendet (sha256:aa)\n Container gestartet"
GEBAUT = "Fertiges Abbild nicht verwendet: IMAGE-DIGESTS gehört zu Fassung '1.17.144', nicht zu 1.17.145 — Selbstbau\n#1 building"


@pytest.fixture
def stand(monkeypatch, tmp_path):
    status = tmp_path / ".update-status"
    monkeypatch.setattr(updater._updater, "status_file", status)
    monkeypatch.setattr(updater, "LETZTES", tmp_path / "update_letztes.json")
    return lambda **d: status.write_text(json.dumps({"finished": "2026-12-24T03:42:00Z", "version_before": "1.17.141", "version_after": "1.17.145", **d}))


@pytest.mark.parametrize("log, satz", [(GELADEN, "Fertiges Abbild geladen."), (GEBAUT, "gab es noch nicht"), ("git pull …", "")])
def test_ergebnis_bleibt_nach_dem_schliessen(stand, log, satz):
    assert updater.letztes() is None
    stand(state="success", log=log)
    updater.clear_status()
    l = updater.letztes()
    assert updater.get_status() == {"state": "idle"} and l["version_after"] == "1.17.145" and l["log"] == log
    assert (satz in l["weg"]) if satz else l["weg"] == ""


@pytest.mark.parametrize("ursache, fehlte", [
    ("curl: (22) The requested URL returned error: 404", True), ("python3: HTTP Error 404: Not Found", True),
    ("curl: (6) Could not resolve host: github.com", False), ("tools/abbild_holen.sh: line 33: curl: command not found", False)])
def test_nur_ein_404_heisst_dass_es_das_abbild_nicht_gab(ursache, fehlte):
    satz = updater.weg(f"Fertiges Abbild nicht verwendet: {ursache}\nIMAGE-DIGESTS zu v1.2.3 nicht abrufbar (kein fertiges Abbild?) — Selbstbau")
    assert ("gab es noch nicht" in satz) is fehlte
    assert fehlte or ursache in satz, satz


def test_laufendes_update_wird_nicht_als_letztes_vermerkt(stand):
    stand(state="success", log=GELADEN)
    updater.clear_status()
    stand(state="running", log="x")
    updater.clear_status()
    assert updater.letztes()["log"] == GELADEN


def test_saetze_stammen_aus_den_skripten_des_hosts():
    """Ändert jemand den Wortlaut im Update-Dienst, bliebe die Anzeige sonst still leer."""
    holen = re.search(r'echo "(Fertiges Abbild .*verwendet.*)"', (WURZEL / "tools/abbild_holen.sh").read_text(encoding="utf-8")).group(1)
    bauen = re.search(r'echo "(Fertiges Abbild nicht verwendet.*)"', (WURZEL / "update-watcher.sh").read_text(encoding="utf-8")).group(1)
    assert updater.weg(holen.replace("$VERSION", "1.2.3").replace("$gw", "sha256:aa")) == "Fertiges Abbild geladen."
    assert "GRUND" in updater.weg(bauen.replace("$abbild_log", "GRUND"))
