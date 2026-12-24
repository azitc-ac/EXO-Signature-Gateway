"""Beendete Sitzungen: Ein Sitzungsmerkmal ist signiert und gälte sonst bis zu acht Stunden weiter, auch nach dem Abmelden.

Gespeichert wird nur der SHA-256-Wert samt Zeitpunkt, ab dem das Merkmal ohnehin verfallen ist. Die Datei übersteht einen
Neustart; lässt sie sich nicht schreiben, gilt das Ende bis zum nächsten Neustart."""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from pathlib import Path

import config

log = logging.getLogger(__name__)
DATEI = Path(config.DATA_DIR) / "sitzungen_beendet.json"
_sperre = threading.Lock()
_beendet: dict[str, float] | None = None


def _wert(merkmal: str) -> str:
    return hashlib.sha256(merkmal.encode("utf-8", "replace")).hexdigest()


def _laden() -> dict[str, float]:
    global _beendet
    if _beendet is None:
        try:
            roh = json.loads(DATEI.read_text(encoding="utf-8"))
            _beendet = {str(k): float(v) for k, v in roh.items()}
        except FileNotFoundError:
            _beendet = {}
        except Exception as exc:                            # noqa: BLE001
            log.warning("Liste beendeter Sitzungen nicht lesbar: %s", exc)
            _beendet = {}
    return _beendet


def beenden(merkmal: str | None, dauer_s: int) -> None:
    """`merkmal` gilt ab jetzt nicht mehr. `dauer_s`: Höchstdauer einer Sitzung."""
    if not merkmal:
        return
    import secure_io
    with _sperre:
        liste, jetzt = _laden(), time.time()
        for alt in [k for k, bis in liste.items() if bis < jetzt]:
            del liste[alt]
        liste[_wert(merkmal)] = jetzt + dauer_s
        try:
            secure_io.write_secret_json(DATEI, liste)
        except OSError as exc:
            log.warning("Beendete Sitzung nicht gespeichert, gilt bis zum Neustart: %s", exc)


def ist_beendet(merkmal: str) -> bool:
    with _sperre:
        return _wert(merkmal) in _laden()
