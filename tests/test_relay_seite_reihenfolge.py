"""Reihenfolge der Karten auf der SMTP-Relay-Seite.

Oben steht, was man bearbeitet: Geräte (mit Lernmodus), Abgewiesen,
Sende-Identitäten; das Protokoll zum Nachschlagen am Ende. Die Statistik steht in
der Übersicht (_relay_statistik.html), Domänen-Routing, Direktversand und
Hybrid-Koexistenz unter Einstellungen → Mail-Routing. Dieser Test hält die
Reihenfolge fest, damit nichts vor die Geräte rutscht.
"""
import re
from pathlib import Path

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
SEITE = VORLAGEN / "relay.html"


def _karten(datei):
    karten = re.findall(r"^<!-- ── ([^─]+?) ─", (VORLAGEN / datei).read_text(encoding="utf-8"), re.M)
    return [k.split(" (")[0].strip() for k in karten]


def test_reihenfolge_der_karten():
    karten = _karten("relay.html")
    assert karten == ["Geräte", "Abgewiesen", "Sende-Identitäten", "Protokoll"], karten


def test_routing_karten_stehen_unter_einstellungen():
    """Die Einrichtung des Routings ist eine Einstellung, keine Relay-Funktion."""
    assert _karten("settings_routing.html") == ["Zielserver", "Regeln", "Selbst zustellen",
                                                "Lokaler Exchange", "Verlauf"]
