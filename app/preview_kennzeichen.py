"""Welche Funktionen als „Vorschau“ gekennzeichnet sind — EINE Quelle für jedes Abzeichen in der Oberfläche.

In Vorlagen: {{ preview_marke('ausfallschutz') }} für das Abzeichen, {{ preview_hinweis('ausfallschutz') }} für den Satz an der Karte.
Aussehen und Regeln: preview_marke.py.
"""
from __future__ import annotations

from markupsafe import Markup

from preview_marke import MARKE, ZEILE, wenn_preview

# Kennung → Name der Funktion, wie sie in der Oberfläche heißt
PREVIEW: dict[str, str] = {
    "ausfallschutz": "EXO-Ausfallschutz",
    "azure-dns-anderer-tenant": "Azure DNS mit der Zone in einem anderen Tenant",
    "dmarc": "DMARC",
    "exchange-organisationen": "Weitere Exchange-Organisation",
    "graph-eingang": "Eingang per Graph statt IMAP",
    "graph-only": "Rückweg Graph-only",
    "relay-lernmodus": "Geräte automatisch erkennen (Lernmodus)",
    "sende-identitaeten": "Sende-Identitäten",
}
# Früher gekennzeichnet, inzwischen erprobt. Der Aufruf in der Vorlage darf stehen bleiben, er zeigt nichts mehr.
ERPROBT: frozenset[str] = frozenset()


def marke(kennung: str) -> Markup:
    return wenn_preview(kennung, MARKE, PREVIEW, ERPROBT)


def hinweis(kennung: str) -> Markup:
    return wenn_preview(kennung, ZEILE, PREVIEW, ERPROBT)
