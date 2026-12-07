"""Quelle der Bausteine: Was die Oberfläche zu „Gateway: nein“ sagen muss.

Das Add-in setzt Signatur (und, wenn gewählt, Banner und Disclaimer) beim
Verfassen ein. Wer „Das Gateway fügt die Signatur an“ abschaltet, verzichtet
auf den Rückfall beim Versand. `LUECKEN` nennt die Fälle, die dann OFFEN sind —
genau die, für die der Rückfall bislang noch fehlt. Die Oberfläche zeigt die Liste
vor dem Abschalten; wird eine Lücke geschlossen, fällt ihr Eintrag hier weg
(tests/test_bausteinquelle_ui.py prüft, dass jeder Eintrag angezeigt wird).
"""
from __future__ import annotations

# (Kennung, Text für den Betreiber). Keine Lücke ohne Text, kein Text ohne Lücke.
LUECKEN: list[tuple[str, str]] = [
    ("ohne_outlook",
     "Post, die nicht in Outlook geschrieben wird (Drucker, Skripte, andere Mailprogramme), "
     "bekommt keine Signatur."),
    ("client_ohne_ereignis",
     "Outlook-Versionen ohne automatisches Einfügen beim Verfassen (ältere Versionen, "
     "manche Handy-Apps) setzen die Signatur nicht von selbst."),
    ("nachtraegliche_aenderung",
     "Ändern sich Absender oder Empfänger nach dem Einfügen (interne oder externe Signatur, "
     "Senden als), wird die Signatur nicht nachgezogen."),
    ("pflicht_disclaimer",
     "Ein Pflicht-Disclaimer lässt sich so nicht erzwingen: Wer das Add-in nicht lädt, "
     "sendet ohne ihn. Dafür bleibt „Disclaimer: Gateway“ an."),
]

BAUSTEINE = (
    ("sig", "Signatur"),
    ("banner", "Banner"),
    ("disclaimer", "Disclaimer"),
)

ABSCHNITT = "Quelle der Bausteine"     # Überschrift der Karte — Texte verweisen darauf


def zustand(baustein: str) -> tuple[bool, bool]:
    """(Add-in baut, Gateway baut) — dieselbe Quelle wie der Mailweg."""
    import policies
    return policies.addin_baut(baustein), policies.gateway_baut(baustein)


def zeile() -> str:
    """Eine Zeile für die Statusanzeige: wer baut was."""
    teile = []
    for b, name in BAUSTEINE:
        a, g = zustand(b)
        wer = "Add-in und Gateway" if a and g else "Add-in" if a else "Gateway" if g else "niemand"
        teile.append(f"{name}: {wer}")
    return " · ".join(teile)
