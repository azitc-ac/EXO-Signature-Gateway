"""cloud-init: jede runcmd-/bootcmd-Zeile ist ein Befehl, kein YAML-Dict.

Anlass (30.11.2026): In deploy/azure/cloud-init.yaml stand seit v1.12.155
`- bash …/stand-auschecken.sh release || echo "exo-gateway: kein Release …" >&2`.
Das „: “ in der ungequoteten Zeile macht YAML daraus ein Dict; cloud-init meldet
„Unable to shellify type 'dict'“ und bricht das GANZE runcmd ab — kein Docker,
kein Gateway, eine leere VM. Betroffen waren alle drei Azure-Wege (Vorlage im
Portal, Knopf „Deploy to Azure“, azure-vm-setup.ps1), denn alle lesen diese Datei.

Die übrigen Tests der Vorlage führen die runcmd-Zeilen als Bash aus und sahen
die Struktur nicht. Dieser Test liest die Datei so, wie cloud-init es tut
(YAML), und prüft die Typen nach dem cloud-config-Schema: runcmd/bootcmd-
Einträge sind String oder Liste.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

if os.environ.get("CI"):
    import yaml  # in der CI Pflicht (ci.yml installiert pyyaml) — nie still überspringen
else:
    yaml = pytest.importorskip("yaml")


def _cloud_configs() -> list[Path]:
    """Alle VERSIONIERTEN Dateien, die mit #cloud-config beginnen (git ls-files:
    lokale Arbeitsbäume, .venv oder Worktrees unter .claude/ zählen nicht)."""
    import subprocess
    namen = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True,
                           check=True).stdout.splitlines()
    treffer = []
    for p in (REPO / n for n in namen):
        if not p.is_file():
            continue
        if p.suffix.lower() not in (".yaml", ".yml", ".cfg", ".txt", ""):
            continue
        try:
            with p.open("rb") as f:
                if f.read(13) == b"#cloud-config":
                    treffer.append(p)
        except OSError:
            pass
    return treffer


def befunde(text: str) -> list[str]:
    daten = yaml.safe_load(text)
    if not isinstance(daten, dict):
        return [f"oberste Ebene ist {type(daten).__name__}, kein Dict"]
    fehler = []
    for modul in ("runcmd", "bootcmd"):
        eintraege = daten.get(modul) or []
        if not isinstance(eintraege, list):
            fehler.append(f"{modul} ist {type(eintraege).__name__}, keine Liste")
            continue
        for i, e in enumerate(eintraege):
            if isinstance(e, list):
                if not all(isinstance(x, str) for x in e):
                    fehler.append(f"{modul}[{i}]: Liste mit Nicht-Strings")
            elif not isinstance(e, str):
                fehler.append(f"{modul}[{i}] ist {type(e).__name__} (cloud-init: „Unable to "
                              f"shellify“): {str(e)[:80]}")
    return fehler


def test_es_gibt_die_azure_cloud_config():
    assert REPO / "deploy" / "azure" / "cloud-init.yaml" in _cloud_configs()


def test_jede_cloud_config_hat_nur_befehle_als_eintraege():
    alle = {p.relative_to(REPO).as_posix(): befunde(p.read_text(encoding="utf-8"))
            for p in _cloud_configs()}
    assert {k: v for k, v in alle.items() if v} == {}


def test_eingebettete_fassung_in_der_arm_vorlage():
    """azuredeploy.json bettet die Datei ein (tools/azure-vorlage.py); geprüft
    wird auch der eingebettete Text, falls die Erzeugung einmal abweicht."""
    vorlage = json.loads((REPO / "deploy" / "azure" / "azuredeploy.json").read_text(encoding="utf-8"))
    text = vorlage["variables"]["cloudInit"]
    assert text.startswith("#cloud-config")
    assert befunde(text) == []


def test_gegenprobe_doppelpunkt_macht_ein_dict():
    kaputt = ('#cloud-config\nruncmd:\n  - echo ok\n'
              '  - bash x.sh || echo "exo-gateway: kein Release" >&2\n')
    f = befunde(kaputt)
    assert len(f) == 1 and "runcmd[1] ist dict" in f[0]


def test_marketplace_paket_enthaelt_parsebare_cloud_init(tmp_path):
    """Das Paket für den Marketplace (tools/azure-vorlage.py --paket) bettet die
    cloud-init in mainTemplate.json ein — genau das, was Kunden ausrollen."""
    import importlib.util
    import zipfile
    spec = importlib.util.spec_from_file_location("azure_vorlage", REPO / "tools" / "azure-vorlage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ziel = tmp_path / "paket.zip"
    mod.paket(ziel)
    with zipfile.ZipFile(ziel) as z:
        text = json.loads(z.read("mainTemplate.json"))["variables"]["cloudInit"]
    assert text.startswith("#cloud-config")
    assert befunde(text) == []


def _skriptweg_text(cloud_init: str) -> str:
    """Was azure-vm-setup.ps1 an `az vm create --custom-data` gibt: die Datei
    neben dem Skript, CRLF→LF, Platzhalter per .Replace(). Die Platzhalter
    werden aus dem Skript gelesen, nicht hier nachgeschrieben."""
    import re
    ps1 = (REPO / "azure-vm-setup.ps1").read_text(encoding="utf-8")
    assert 'Join-Path $PSScriptRoot "deploy/azure/cloud-init.yaml"' in ps1
    zeile = next(z for z in ps1.splitlines() if z.lstrip().startswith("$cloudInit = (") and ".Replace(" in z)
    platzhalter = re.findall(r"\.Replace\('(__[A-Z_]+__)'", zeile)
    assert set(platzhalter) == {"__ADMIN_USER__", "__REPO_URL__", "__KENNWORT_WARTEN__"}, platzhalter
    werte = {"__ADMIN_USER__": "azureuser",
             "__REPO_URL__": "https://github.com/azitc-ac/EXO-Signature-Gateway.git",
             "__KENNWORT_WARTEN__": "0"}
    text = cloud_init.replace("\r\n", "\n")
    for p in platzhalter:
        text = text.replace(p, werte[p])
    return text


def test_skriptweg_azure_vm_setup_liefert_gueltige_cloud_init():
    """Skript-Weg (docs/installation.md §1: Release auschecken, dann
    azure-vm-setup.ps1): die Datei, die das Skript neben sich findet, nach der
    Ersetzung der Platzhalter."""
    text = _skriptweg_text((REPO / "deploy" / "azure" / "cloud-init.yaml").read_text(encoding="utf-8"))
    import re
    befehle = "\n".join(z for z in text.splitlines() if not z.lstrip().startswith("#"))
    assert not re.search(r"__[A-Z_]+__", befehle), "Platzhalter nicht ersetzt"
    assert befunde(text) == []


def test_gegenprobe_skriptweg_mit_kaputter_zeile():
    kaputt = (REPO / "deploy" / "azure" / "cloud-init.yaml").read_text(encoding="utf-8") + \
        '  - bash x.sh || echo "exo-gateway: kein Release" >&2\n'
    assert any("ist dict" in f for f in befunde(_skriptweg_text(kaputt)))
