"""Ergebnisdialog des Updates: „vorher“ auch nach einem Neuladen der Seite richtig."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

VORLAGE = (Path(__file__).resolve().parents[1] / "app/webui/templates/_betrieb_aktualisierung.html").read_text(encoding="utf-8")


def _funktion(name):
    i = VORLAGE.index(f"function {name}(")
    j = VORLAGE.index("{", i)
    tiefe = 0
    for k in range(j, len(VORLAGE)):
        tiefe += {"{": 1, "}": -1}.get(VORLAGE[k], 0)
        if tiefe == 0:
            return VORLAGE[i:k + 1]
    raise AssertionError(name)


def _vorher(seite, d):
    js = _funktion("_updVorher") + f"\nconsole.log(JSON.stringify(_updVorher({json.dumps(seite)}, {json.dumps(d)})));"
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


def test_seite_vor_dem_update_geladen():
    assert _vorher("1.12.155", {"version_before": "1.12.155", "version_after": "1.13.6"}) == "1.12.155"


def test_seite_nach_dem_update_neu_geladen():
    # F5 nach dem Update: Die Seite liefert schon 1.13.6 — sonst „unverändert“
    assert _vorher("1.13.6", {"version_before": "1.12.155", "version_after": "1.13.6"}) == "1.12.155"


def test_repository_schon_gepullt_aber_nicht_gebaut():
    # Watcher meldet before == after (VERSION im Repo), der Container lief noch alt
    assert _vorher("1.7.54", {"version_before": "1.7.55", "version_after": "1.7.55"}) == "1.7.54"


def test_wirklich_unveraendert():
    assert _vorher("1.13.6", {"version_before": "1.13.6", "version_after": "1.13.6"}) == "1.13.6"


def test_dialog_nutzt_die_regel():
    assert "const vorher  = _updVorher(UPD_CURRENT_VERSION, d);" in VORLAGE
