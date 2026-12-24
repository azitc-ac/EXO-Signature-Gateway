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
import logging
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


class _GatewayUpdater(Updater):
    """Kanal Beta: Neu ist erst, was die Prüfungen bestanden hat. Das steht in der Liste am Vorab-Release `beta-abbild`;
    dieselbe nimmt der Update-Dienst (stand-auschecken.sh). Hier dient sie nur der Anzeige, geprüft wird sie dort."""

    def check_update(self, channel: str, current_version: str) -> dict:
        if channel == "main":
            try:
                liste = self._get(f"https://github.com/{self.repo}/releases/download/beta-abbild/IMAGE-DIGESTS")
                if isinstance(liste, bytes):
                    liste = liste.decode("utf-8", "replace")
                werte = dict(z.split(" ", 1) for z in liste.splitlines() if " " in z)
                if re.fullmatch(r"\d+(\.\d+)+(-beta\.\d+)?", werte.get("version", "")) and re.fullmatch(r"[0-9a-f]{40}", werte.get("commit", "")):
                    return self._result(channel, current_version, werte["version"], ref=werte["commit"])
            except Exception as exc:                            # noqa: BLE001 — dann wie bisher die Spitze von main
                logging.getLogger(__name__).info("Geprüfter Beta-Stand nicht lesbar: %s", exc)
        ergebnis = super().check_update(channel, current_version)
        if "rate limit" in str(ergebnis.get("error", "")).lower():
            ergebnis["error"] = ("GitHub beantwortet von deiner Internet-Adresse aus gerade keine weiteren Abfragen. "
                                 "Versuch es in einer Stunde noch einmal.")
        return ergebnis


_updater = _GatewayUpdater(repo=GITHUB_REPO, user_agent="EXO-Gateway/1")

# Pfade — nur zur Diagnose von außen; die Schreibvorgänge laufen über die
# Methoden unten.
TRIGGER = _updater.trigger
STATUS = _updater.status_file
HEARTBEAT = _updater.heartbeat
HELFER_STUFE = 3                    # wie in update-watcher.sh: ab 3 prüft der Dienst den Start und nimmt sonst zurück


def dienst_veraltet() -> bool:
    """Läuft auf dem Host noch ein älterer Update-Dienst? Er liest sein Skript nur beim Start; nach einem Wechsel des
    Stands von Hand arbeitet der alte weiter. Der heutige schreibt mit jedem Lebenszeichen auch seine Stufe. Ein
    älterer lässt eine vorhandene Datei liegen, sie wird dann älter als das Lebenszeichen."""
    leben = _updater.heartbeat
    marke = leben.with_name(".update-helfer")
    try:
        if int(marke.read_text(encoding="utf-8").strip()) < HELFER_STUFE:
            return True
        return leben.stat().st_mtime - marke.stat().st_mtime > HEARTBEAT_MAX_AGE_S
    except (OSError, ValueError):
        return True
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
