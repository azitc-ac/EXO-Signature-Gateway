"""Pfad zum Baum der Betreiber-Anwendung (Hub) für Prüfungen über beide Anwendungen.

Gesetzt über die Umgebungsvariable HUB_BAUM (absoluter Pfad). Ohne sie gibt es
keinen Hub-Teil; die Prüfungen laufen dann nur über das Gateway und sagen das.
"""
import os
from pathlib import Path


def pfad() -> Path | None:
    """Pfad aus HUB_BAUM, wenn gesetzt und vorhanden; sonst None."""
    wert = os.environ.get("HUB_BAUM", "").strip()
    if not wert:
        return None
    p = Path(wert)
    return p if p.is_dir() else None


def uebersprungen() -> str:
    """Meldung, warum der Hub-Teil fehlt."""
    wert = os.environ.get("HUB_BAUM", "").strip()
    if not wert:
        return "-- HUB_BAUM nicht gesetzt — Hub-Teil übersprungen"
    return f"-- HUB_BAUM={wert} ist kein Verzeichnis — Hub-Teil übersprungen"
