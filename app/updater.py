"""Selbst-Update des Gateways — Adapter auf den gemeinsamen Kern.

Die Logik steckt in `update_core.py`, dem gemeinsamen Kern für Gateway und Hub.
Hier stehen nur die
anwendungsspezifischen Werte und die bisherige Modul-API, damit die
Aufrufstellen unverändert bleiben.

Host-Seite: `exo-gateway-updater.service` liest `data/.update-trigger`, führt
`git pull` (bzw. `git checkout <tag>` im Release-Kanal) plus
`docker compose up -d --build` aus und schreibt `data/.update-status`.
"""

import json
import re
from pathlib import Path

import config
import secure_io
from update_core import (              # noqa: F401  (Teil der Modul-API)
    HEARTBEAT_MAX_AGE_S,
    WATCHER_TIMEOUT_S,
    Updater,
)

GITHUB_REPO = "azitc-ac/EXO-Signature-Gateway"

_updater = Updater(repo=GITHUB_REPO, user_agent="EXO-Gateway/1")

# Pfade — nur zur Diagnose von außen; die Schreibvorgänge laufen über die
# Methoden unten.
TRIGGER = _updater.trigger
STATUS = _updater.status_file
HEARTBEAT = _updater.heartbeat
RESTART_TRIGGER = _updater.restart_trigger

# Bisherige Funktionsnamen unverändert weiterreichen.
check_update = _updater.check_update
list_release_tags = _updater.list_release_tags
ziele = _updater.ziele
get_status = _updater.get_status
request_update = _updater.request_update
request_container_restart = _updater.request_container_restart
watcher_ok = _updater.watcher_ok

LETZTES = Path(config.DATA_DIR) / "update_letztes.json"


def weg(log: str) -> str:
    """Wie die neue Fassung auf den Host kam, in einem Satz; "" bei einem Protokoll ohne Angabe (älterer Update-Dienst)."""
    if re.search(r"^Fertiges Abbild v\S+ von \S+ verwendet", log or "", re.M):
        return "Fertiges Abbild geladen."
    if re.search(r"^Fertiges Abbild v\S+ aus dem Offline-Paket verwendet", log or "", re.M):
        return "Aus dem Offline-Paket eingespielt."
    if m := re.search(r"^Fertiges Abbild nicht verwendet: (.*?) — Selbstbau$", log or "", re.M | re.S):
        if re.search(r"gehört zu Fassung|nicht abrufbar", m.group(1)):
            return "Auf dem Host selbst gebaut: Das fertige Abbild dieser Version gab es noch nicht."
        return "Auf dem Host selbst gebaut, weil kein fertiges Abbild zu holen war: " + " ".join(m.group(1).split())[-200:]
    return ""


def clear_status() -> None:
    """Der Dialog ist gelesen. Das Ergebnis bleibt als „Letztes Update“ stehen, die Statusdatei räumt den Platz fürs nächste."""
    d = get_status()
    if d.get("state") in ("success", "error"):
        merken = {k: d.get(k) for k in ("state", "finished", "version_before", "version_after", "channel")}
        secure_io.write_secret_json(LETZTES, {**merken, "log": str(d.get("log") or "")[-20000:]})
    _updater.clear_status()


def letztes() -> dict | None:
    """Das zuletzt abgeschlossene Update für die Anzeige, None ohne Aufzeichnung."""
    import settings_store
    try:
        d = json.loads(LETZTES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    return {**d, "zeit": settings_store.ortszeit(d.get("finished")), "weg": weg(d.get("log") or "")}
