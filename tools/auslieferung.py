#!/usr/bin/env python3
"""Welche Pfade gehen an Betreiber aus — und welche nicht?

Eine neue Version und ein Changelog-Eintrag gibt es nur für Änderungen am
ausgelieferten Produkt. Doku, Tests, Werkzeuge, CI und Prüfabläufe ändern für
den Betreiber nichts und bekommen weder eine Versionsnummer noch einen Eintrag.

Was NICHT ausgeliefert wird, steht in `tools/nicht_ausgeliefert.txt` — je
Repository eigen, eine Zeile je Muster:

    docs/              Verzeichnis (endet auf /)
    README.md          einzelne Datei
    !tools/x.py        Ausnahme: doch ausgeliefert (gilt vor allen anderen)

Alles, was dort nicht steht, gilt als ausgeliefert. Im Zweifel also Version und
Eintrag — ein vergessener Eintrag in der Liste kostet einen überflüssigen
Changelog-Eintrag, ein zu breites Muster dagegen eine stille Produktänderung.

Benutzt von `tools/hooks/pre-commit` und `tests/test_auslieferung.py`.
DIESE DATEI IST IN GATEWAY UND HUB INHALTSGLEICH (tools/driftcheck.py).

Aufruf (Hook): Pfade zeilenweise auf stdin, Ausgabe = die ausgelieferten.
"""
from __future__ import annotations

import sys
from pathlib import Path

LISTE = Path(__file__).resolve().parent / "nicht_ausgeliefert.txt"


def muster(text: str | None = None) -> tuple[list[str], list[str]]:
    """(nicht ausgeliefert, Ausnahmen) aus der Liste."""
    if text is None:
        text = LISTE.read_text(encoding="utf-8")
    weg, doch = [], []
    for zeile in text.splitlines():
        zeile = zeile.split("#", 1)[0].strip()
        if not zeile:
            continue
        (doch if zeile.startswith("!") else weg).append(zeile.lstrip("!"))
    return weg, doch


def _trifft(pfad: str, m: str) -> bool:
    return pfad.startswith(m) if m.endswith("/") else pfad == m


def ausgeliefert(pfade: list[str], text: str | None = None) -> list[str]:
    weg, doch = muster(text)
    return [p for p in pfade
            if any(_trifft(p, m) for m in doch) or not any(_trifft(p, m) for m in weg)]


if __name__ == "__main__":
    pfade = [z.strip() for z in sys.stdin if z.strip()]
    print("\n".join(ausgeliefert(pfade)))
