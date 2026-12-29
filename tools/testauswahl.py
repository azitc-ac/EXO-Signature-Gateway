#!/usr/bin/env python3
"""Welche Tests vor dem Push laufen müssen, wenn die volle Suite nicht läuft.

Aufruf:
    python3 tools/testauswahl.py                 # Änderungen gegenüber origin/main
    python3 tools/testauswahl.py --basis HEAD~3  # gegenüber einem anderen Stand
    python3 tools/testauswahl.py app/x.py …      # für genannte Dateien
    .venv/bin/python -m pytest -q $(python3 tools/testauswahl.py)

Ausgabe: Testdateien, durch Leerzeichen getrennt — nur solche, die es gibt (eine
fehlende Datei bricht den ganzen pytest-Lauf ab).

Ausgewählt werden:
1. IMMER — Tests, die das Ganze prüfen und keinen Dateinamen nennen. Eine Suche
   nach dem geänderten Dateinamen findet sie nie: Das Einstellungsregister liest
   alle Schlüssel aus `settings_store.DEFAULTS`, die Routentabelle alle Endpunkte,
   die Auslieferungsprüfung VERSION gegen Changelog. Zusammen rund 25 s, deshalb
   laufen sie immer, statt dass eine Erkennung über sie entscheidet.
2. geänderte Testdateien selbst;
3. Tests, die eine geänderte Datei nennen — Pfad, Dateiname oder Modulname;
4. bei Änderungen an Vorlagen oder statischen Dateien alle Tests, die diese
   Ordner per glob/iterdir durchgehen (sie nennen ebenfalls keinen Namen).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TESTS = REPO / "tests"

IMMER = [
    "tests/test_einstellungen_register.py",
    "tests/test_routes.py",
    "tests/test_auslieferung.py",
    "tests/test_skip_grenze.py",                 # jede Browser-Testdatei steht im Browser-Job
    "tests/test_kein_blockieren_in_routen.py",   # folgt Aufrufen durch alle Module
]

_DURCHLAUF = re.compile(r"glob\(|rglob\(|iterdir\(")
_UI_ORDNER = re.compile(r"templates|static")


def _git(*args: str) -> list[str]:
    r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)
    return [z for z in r.stdout.splitlines() if z.strip()]


def geaenderte_dateien(basis: str = "origin/main") -> list[str]:
    """Gegenüber `basis` geändert: Commits, Index und Arbeitskopie, dazu neue Dateien."""
    return sorted(set(_git("diff", "--name-only", basis))
                  | set(_git("ls-files", "--others", "--exclude-standard")))


def _suchbegriffe(pfad: str) -> set[str]:
    p = Path(pfad)
    begriffe = {pfad, p.name}
    if p.suffix == ".py" and p.stem != "__init__":
        begriffe.add(p.stem)          # import dkim_signatur, routen.mail_routing
    return {b for b in begriffe if len(b) >= 4}


def auswahl(geaendert: list[str], tests_ordner: Path = TESTS) -> list[str]:
    testdateien = sorted(tests_ordner.glob("test_*.py"))
    inhalt = {t: t.read_text("utf-8", errors="replace") for t in testdateien}
    rel = {t: str(t.relative_to(tests_ordner.parent)) for t in testdateien}
    gewaehlt = {x for x in IMMER if (tests_ordner.parent / x).exists()}

    for pfad in geaendert:
        if pfad.startswith("tests/") and Path(pfad).name.startswith("test_") \
                and (tests_ordner.parent / pfad).exists():
            gewaehlt.add(pfad)
        begriffe = _suchbegriffe(pfad)
        for t, text in inhalt.items():
            if any(b in text for b in begriffe):
                gewaehlt.add(rel[t])

    if any(p.startswith(("app/webui/templates/", "app/webui/static/")) for p in geaendert):
        for t, text in inhalt.items():
            if _DURCHLAUF.search(text) and _UI_ORDNER.search(text):
                gewaehlt.add(rel[t])
    return sorted(gewaehlt)


def main(argv: list[str]) -> int:
    basis = "origin/main"
    if argv[:1] == ["--basis"]:
        basis, argv = argv[1], argv[2:]
    geaendert = argv or geaenderte_dateien(basis)
    print(" ".join(auswahl(geaendert)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
