"""In legal/ steht nur Vertragstext — keine Arbeitsvermerke aus der Vorbereitung.

Die Rechtstexte entstehen aus einem Änderungspaket, das neben dem neuen
Wortlaut Begründungen, Annahmen und Fragen für die anwaltliche Prüfung enthält.
Was davon versehentlich mit übernommen wird, steht danach öffentlich im
Vertrag (Hub /legal/…, Gateway „Rechtliche Dokumente“) und wird mit der
Prüfsumme Teil der Zustimmung. Dieser Test schlägt an, bevor das passiert.

„Annahme“ ist im Vertragstext als Rechtsbegriff erlaubt („Annahme der
Anfrage“, „Annahme einer Bestellung“) — verboten ist es als Vermerk
(„Annahme:“, „(Annahme …)“, „Annahme zur …“).
"""
from __future__ import annotations

import re
from pathlib import Path

LEGAL = Path(__file__).resolve().parent.parent / "legal"

VERMERKE = {
    "ENTWURF": re.compile(r"\bentwurf", re.I),
    "Anwalt": re.compile(r"anwalt|anwält", re.I),
    "Frage an": re.compile(r"\bFrage an\b|\bFrage A-\d", re.I),
    "Annahme (als Vermerk)": re.compile(r"\bAnnahme\b(?!\s+(?:der|einer|eines|des|neuer|von)\b)"),
    "[prüfen]": re.compile(r"\[prüfen\]", re.I),
    "Begründung:": re.compile(r"\*\*Begründung:\*\*|^Begründung:", re.M),
    "BISHER/NEU": re.compile(r"\*\*(BISHER|NEU):\*\*"),
    "[Datum …]": re.compile(r"\[Datum", re.I),
}


def befunde(text: str) -> list[str]:
    aus = []
    for name, rx in VERMERKE.items():
        for m in rx.finditer(text):
            zeile = text.count("\n", 0, m.start()) + 1
            aus.append(f"Z. {zeile}: {name}")
    return aus


def test_vertragstexte_ohne_arbeitsvermerke():
    dateien = sorted(LEGAL.rglob("*.md"))
    assert any(d.parent.name == "de" for d in dateien)
    alle = {d.relative_to(LEGAL).as_posix(): befunde(d.read_text(encoding="utf-8")) for d in dateien}
    assert {k: v for k, v in alle.items() if v} == {}


def test_gegenprobe_vermerke_werden_erkannt():
    probe = ("> **ENTWURF, NICHT ANWALTLICH GEPRÜFT.**\n"
             "Dies gilt (Annahme: anwendbar), siehe Frage A-3 [prüfen].\n"
             "**Begründung:** weil.\n**NEU:**\nVersion 4.0 — Stand [Datum der Freigabe]\n")
    namen = {b.split(": ", 1)[1] for b in befunde(probe)}
    assert namen == set(VERMERKE)


def test_annahme_als_rechtsbegriff_bleibt_erlaubt():
    assert befunde("Ein Anspruch auf Annahme der Anfrage besteht nicht. "
                   "Die Annahme einer Bestellung erfolgt in Textform.") == []
