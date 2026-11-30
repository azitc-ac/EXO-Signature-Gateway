"""Bedingte Pflichtkarten vor einem Stable-Tag (tools/release_karten.py).

Ist VERSION ein Stable-Release (1.Y.0) — also der Release-Commit —, muss die
Tabelle „## Release 1.Y.0“ in docs/release-test.md jede Karte, die
release_karten.py verlangt, mit „grün“ führen. Getaggt wird nur auf grüner CI;
fehlt die Karte, ist die CI des Release-Commits rot und es gibt kein Tag.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("release_karten", REPO / "tools" / "release_karten.py")
rk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rk)


def fehlende_karten(version: str, doku: str, dateien: list[str]) -> list[str]:
    """Verlangte Karten, die in der Release-Tabelle nicht grün stehen."""
    m = re.search(rf"^## Release {re.escape(version)}\b.*?(?=^## |\Z)", doku, re.M | re.S)
    abschnitt = m.group(0) if m else ""
    fehlt = []
    for karte in rk.pflichtkarten(dateien):
        zeile = re.search(rf"^\| {karte} \|([^|]*)\|", abschnitt, re.M)
        if not zeile or "grün" not in zeile.group(1):
            fehlt.append(karte)
    return fehlt


def test_release_commit_hat_die_bedingten_karten():
    version = (REPO / "VERSION").read_text().strip()
    if not re.fullmatch(r"\d+\.\d+\.0", version):
        return                          # kein Release-Commit: nichts zu verlangen
    vorher = rk.letzter_stable_tag(vor=version)
    assert vorher, "kein früheres Stable-Tag gefunden (fetch-depth 0 in der CI?)"
    doku = (REPO / "docs" / "release-test.md").read_text(encoding="utf-8")
    fehlt = fehlende_karten(version, doku, rk.geaenderte_dateien(vorher))
    assert not fehlt, (f"Release {version}: Pflichtkarte(n) {fehlt} nicht grün in "
                       f"docs/release-test.md (seit {vorher} geändert, siehe "
                       f"tools/release_karten.py) — ohne grüne Karte kein Tag")


def test_azure_weg_loest_s5_aus():
    assert set(rk.pflichtkarten(["deploy/azure/cloud-init.yaml"])) == {"S5"}
    assert set(rk.pflichtkarten(["stand-auschecken.sh"])) == {"S5"}
    assert rk.pflichtkarten(["app/handler.py", "docs/installation.md"]) == {}


def test_gegenprobe_fehlende_und_vorhandene_karte():
    dateien = ["deploy/azure/cloud-init.yaml"]
    ohne = "## Release 9.9.0\n\n| Karte | Stand | Weg |\n|---|---|---|\n| S1 | grün | x |\n"
    mit_offen = ohne + "| S5 | offen | HV1 |\n"
    mit_gruen = ohne + "| S5 | grün (HV1, 01.12.) | HV1 |\n"
    assert fehlende_karten("9.9.0", ohne, dateien) == ["S5"]
    assert fehlende_karten("9.9.0", mit_offen, dateien) == ["S5"]
    assert fehlende_karten("9.9.0", mit_gruen, dateien) == []
    # S5 aus einem ANDEREN Release-Abschnitt zählt nicht
    anderes = "## Release 9.8.0\n\n| S5 | grün | x |\n\n" + ohne
    assert fehlende_karten("9.9.0", anderes, dateien) == ["S5"]


def test_heute_waere_s5_faellig():
    """Seit v1.14.0 hat sich deploy/azure geändert (cloud-init-Fix 75fb1ed):
    Das nächste Stable-Release braucht S5. Bleibt das grün, obwohl der Fix
    im Diff liegt, misst release_karten.py nichts."""
    dateien = rk.geaenderte_dateien("v1.14.0")
    assert "deploy/azure/cloud-init.yaml" in dateien
    assert "S5" in rk.pflichtkarten(dateien)
