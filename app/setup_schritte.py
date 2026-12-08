"""Schritte des Einrichtungsassistenten: Reihenfolge und Sichtbarkeit je Betriebsart.

EINE Quelle. Die Vorlage setzt `hidden` an Schritte, die in der gewählten
Betriebsart nicht zutreffen (`sichtbar`); tests/test_setup_schritte.py prüft
gegen die gerenderte Seite, dass jeder Schritt hier steht, in dieser Reihenfolge
erscheint und nur dort sichtbar ist, wo er zutrifft.

Der Add-in-Schritt steht in ALLEN Betriebsarten direkt hinter der
App-Registrierung: Microsoft verteilt ein Add-in bis zu 72 Stunden lang, und
diese Zeit soll parallel zur übrigen Einrichtung laufen. Seine Voraussetzungen
(öffentlicher Name, Zertifikat, App mit NAA-Einträgen) sind in jeder Betriebsart
dieselben und entstehen davor.
"""
from __future__ import annotations

MODI = ("smtp", "graph", "graph_plus", "addin")
ALLE = MODI
OHNE_ADDIN_MODUS = ("smtp", "graph", "graph_plus")     # Mailfluss durchs Gateway

# (Schritt, Betriebsarten, in denen er zutrifft) — in der Reihenfolge der Seite.
SCHRITTE: list[tuple[str, tuple[str, ...]]] = [
    ("step-1", ALLE),                 # Passwort
    ("step-2", ALLE),                 # öffentlicher Name
    ("step-le", ALLE),                # Zertifikat (HTTPS; bei smtp auch für den Listener)
    ("step-mode", ALLE),              # Betriebsart
    ("step-gateway-name", ALLE),
    ("step-3", ALLE),                 # Entra-Login
    ("step-4", ALLE),                 # App-Registrierung (Zertifikat, ManageAsApp, Rolle, NAA)
    ("step-addin", ALLE),             # Add-in bereitstellen — die 72-Stunden-Uhr läuft ab hier
    ("step-app-pool", ALLE),          # Zugriffsfreigabe (Least Privilege)
    ("step-keyvault", OHNE_ADDIN_MODUS),   # Schlüssel für S/MIME
    ("step-7", OHNE_ADDIN_MODUS),     # Connector und Transportregeln
    ("step-smime", OHNE_ADDIN_MODUS),
    ("step-imap", ("graph_plus",)),
    ("step-10", ALLE),                # Abschluss
    ("step-entra-users", ALLE),
    ("step-watcher", ALLE),
]
SICHTBAR = dict(SCHRITTE)
REIHENFOLGE = [s for s, _ in SCHRITTE]


def sichtbar(schritt: str, modus: str) -> bool:
    """Trifft der Schritt in dieser Betriebsart zu? Unbekannte Schritte: ja."""
    return modus in SICHTBAR.get(schritt, ALLE)
