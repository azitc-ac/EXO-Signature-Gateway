"""Riegel gegen HTML, an dem Suchmuster quadratisch lange laufen.

Muster wie `<div[^>]*>` oder `<style.*?</style>` suchen von JEDEM Anfang bis zum nächsten Ende. Fehlt das Ende, läuft
die Suche jedes Mal bis zum Schluss: 40.000 nicht geschlossene Tags (rund 160 KB) halten den Prozess über zehn Sekunden
fest, und Python lässt währenddessen keinen anderen Faden an die Reihe. Gemessen wird deshalb nicht die Größe, sondern
der Aufwand: überzählige Anfänge mal Länge der Strecke ohne Ende. Echte Mails, auch sehr große, liegen nahe null.

Vor jeder Verarbeitung fremden HTMLs mit Suchmustern aufrufen: `pruefen` im Mailfluss, `entschaerfen` beim Anzeigen.
"""
from __future__ import annotations

import re

GRENZE = 20_000_000

# Bereiche, deren Ende die Suchmuster verlangen: Anfang → Ende
_BEREICHE = [(re.compile(r"<!--"), re.compile(r"-->"))] + [
    (re.compile(rf"<{n}\b", re.I), re.compile(rf"</{n}\b", re.I))
    for n in ("style", "script", "head", "title", "textarea")]


class ZuAufwendig(ValueError):
    """Der HTML-Teil wird nicht bearbeitet."""


def aufwand(html: str) -> int:
    summe = 0
    for strecke in html.split(">"):
        n = strecke.count("<")
        if n > 1:
            summe += (n - 1) * len(strecke)
    for anfang, ende in _BEREICHE:
        letztes = 0
        for m in ende.finditer(html):
            letztes = m.end()
        n = sum(1 for _ in anfang.finditer(html, letztes))
        if n > 1:
            summe += (n - 1) * (len(html) - letztes)
    return summe


def zu_aufwendig(html: str) -> bool:
    return aufwand(html or "") > GRENZE


def entschaerfen(html: str) -> str:
    """Unverändert, wenn unbedenklich; sonst ohne Tags lesbar gemacht (jedes „<“ wird zum Leerzeichen)."""
    return html.replace("<", " ") if zu_aufwendig(html) else html


def pruefen(msg) -> None:
    """Wirft ZuAufwendig, wenn ein HTML-Teil der Mail über der Grenze liegt."""
    for teil in msg.walk():
        if teil.get_content_type() != "text/html":
            continue
        roh = teil.get_payload(decode=True) or b""
        # latin-1 ist verlustfrei für die Zählung und kennt keinen unbekannten Zeichensatz.
        if zu_aufwendig(roh.decode("latin-1")):
            raise ZuAufwendig("HTML-Teil mit sehr vielen nicht geschlossenen Tags")
