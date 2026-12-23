"""Ergebnis der letzten Update-Prüfung — für die Aufgabe „Update auf v… verfügbar“ (aufgaben.py).

Gemerkt wird, was die Prüfung bei GitHub ergeben hat: Kanal, Fassung, Zeitpunkt. So zeigt der Sammelpunkt ein
Update auf jeder Seite, ohne selbst nach außen zu gehen.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import config
import secure_io

log = logging.getLogger(__name__)



def _datei() -> Path:
    return Path(config.DATA_DIR) / "update-stand.json"


def _lesen() -> dict:
    try:
        d = json.loads(_datei().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _kanal() -> str:
    import settings_store
    return settings_store.get("UPDATE_CHANNEL") or "release"


def merken(ergebnis: dict) -> None:
    """Ergebnis von updater.check_update festhalten. Eine gescheiterte Prüfung ändert den bekannten Stand nicht."""
    neu = {**_lesen(), "geprueft": int(time.time())}
    if ergebnis.get("ok"):
        neu.update(kanal=ergebnis.get("channel", ""), fassung=ergebnis.get("latest") or "")
    try:
        secure_io.write_secret_json(_datei(), neu)
    except OSError as exc:
        log.warning("Update-Stand nicht gespeichert: %s", exc)


def verfuegbar() -> str:
    """Neuere Fassung im eingestellten Kanal laut letzter Prüfung, sonst ""."""
    from update_core import _version_tuple
    d = _lesen()
    fassung = str(d.get("fassung") or "")
    if not fassung or d.get("kanal") != _kanal():
        return ""
    return fassung if _version_tuple(fassung) > _version_tuple(config.VERSION) else ""
