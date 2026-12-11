"""Postfix-Protokoll des Direktversands: Aufbewahrung an den Postfix-Container weitergeben.

Der Postfix-Container schreibt sein Zustellprotokoll nach `data/mta/log/postfix.log` (täglich rotiert,
mta/entrypoint.sh) und löscht rotierte Dateien nach der Aufbewahrung. Die Aufbewahrung ist die
vorhandene Einstellung „Aufbewahrung (Tage)“ (`LOG_RETENTION_DAYS`, Vorgabe 30), die das Gateway als
`data/mta/log_tage` ablegt. Außerhalb von Docker gibt es das Verzeichnis nicht; dann geschieht nichts."""
from __future__ import annotations

from pathlib import Path

import config
import secure_io
import settings_store


def mta_verzeichnis() -> Path:
    """Gemeinsames Verzeichnis mit dem Postfix-Container (wie direktversand.mta_verzeichnis; dieses Modul
    importiert den Direktversand bewusst nicht — er ist nur in der Docker-Variante zugelassen)."""
    return Path(config.DATA_DIR) / "mta"


def tage() -> int:
    """Aufbewahrung in Tagen (Einstellung „Aufbewahrung (Tage)“); 0 = Postfix schreibt nicht dauerhaft."""
    try:
        return max(0, int(settings_store.get("LOG_RETENTION_DAYS") or 0))
    except (TypeError, ValueError):
        return 0


def tage_schreiben(ziel: Path | None = None) -> None:
    """Dem Postfix-Container die Aufbewahrung mitteilen (`data/mta/log_tage`, übernimmt er bei der Rotation).
    Ohne `ziel` nur, wenn das Verzeichnis schon da ist (also nicht ausserhalb von Docker)."""
    if ziel is None:
        ziel = mta_verzeichnis()
        if not ziel.is_dir():
            return
    secure_io.write_secret_text(secure_io.ensure_dir(ziel) / "log_tage", f"{tage()}\n")
