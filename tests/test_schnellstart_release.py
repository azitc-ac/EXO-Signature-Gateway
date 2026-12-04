"""Schnellstart-Anleitungen klonen das Repository und wechseln auf das Release.

Ein `git clone` landet auf `main`, dem Entwicklungsstand. Neue Installationen
stehen aber im Kanal Stabil; ihr erster Stand muss ein freigegebenes Release
sein. Die Azure-Vorlage ruft dafür `stand-auschecken.sh release` (cloud-init);
fehlt der Schritt in der Anleitung für Docker, läuft eine Installation nach
README bis zum ersten Update auf einem ungeprüften Stand.

Ebenso gehört der Update-Dienst (`install-update-watcher.sh`) zum Schnellstart:
ohne ihn wirkt der Knopf „Jetzt aktualisieren“ nicht.

Geprüft wird jeder Codeblock in README.md und docs/*.md, der das Repository
klont.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KLON = re.compile(r"^\s*git clone\s+\S*EXO-Signature-Gateway", re.M)
RELEASE = re.compile(r"^\s*(sudo\s+)?bash\s+stand-auschecken\.sh\s+release\b", re.M)
COMPOSE_UP = re.compile(r"^\s*(sudo\s+)?docker[ -]compose\s+up\b", re.M)
WATCHER = re.compile(r"^\s*sudo\s+bash\s+install-update-watcher\.sh\b", re.M)


def _dateien() -> list[Path]:
    return [REPO / "README.md", *sorted((REPO / "docs").glob("*.md"))]


def _bloecke(text: str) -> list[str]:
    return re.findall(r"^```[^\n]*\n(.*?)^```", text, re.M | re.S)


def befunde(dateien: list[Path] | None = None) -> list[str]:
    fehler = []
    for datei in dateien or _dateien():
        for block in _bloecke(datei.read_text(encoding="utf-8")):
            k = KLON.search(block)
            if not k:
                continue
            name = datei.relative_to(REPO) if datei.is_relative_to(REPO) else datei
            r = RELEASE.search(block, k.end())
            if not r:
                fehler.append(f"{name}: git clone ohne folgendes `bash stand-auschecken.sh release`")
            u = COMPOSE_UP.search(block, k.end())
            if r and u and u.start() < r.start():
                fehler.append(f"{name}: `stand-auschecken.sh release` erst nach `docker compose up`")
            if u and not WATCHER.search(block, u.end()):
                fehler.append(f"{name}: `docker compose up` ohne folgendes "
                              f"`sudo bash install-update-watcher.sh`")
    return fehler


def test_schnellstart_klont_auf_release_und_installiert_watcher():
    assert befunde() == []


def test_es_gibt_ueberhaupt_schnellstarts():
    """Sonst wäre der Test oben leer grün (etwa nach Umbenennen der Repo-URL)."""
    treffer = [d for d in _dateien()
               if any(KLON.search(b) for b in _bloecke(d.read_text(encoding="utf-8")))]
    assert REPO / "README.md" in treffer
    assert REPO / "docs" / "installation.md" in treffer


def test_gegenprobe_ohne_release_zeile_ist_rot(tmp_path):
    md = tmp_path / "x.md"
    md.write_text("```bash\ngit clone https://github.com/azitc-ac/EXO-Signature-Gateway.git\n"
                  "cd EXO-Signature-Gateway\ndocker compose up -d --build\n"
                  "sudo bash install-update-watcher.sh\n```\n", encoding="utf-8")
    assert any("stand-auschecken" in f for f in befunde([md]))


def test_gegenprobe_ohne_watcher_ist_rot(tmp_path):
    md = tmp_path / "x.md"
    md.write_text("```bash\ngit clone https://github.com/azitc-ac/EXO-Signature-Gateway.git\n"
                  "cd EXO-Signature-Gateway\nbash stand-auschecken.sh release\n"
                  "docker compose up -d --build\n```\n", encoding="utf-8")
    assert any("install-update-watcher" in f for f in befunde([md]))


def test_skripte_existieren():
    assert (REPO / "stand-auschecken.sh").is_file()
    assert (REPO / "install-update-watcher.sh").is_file()
