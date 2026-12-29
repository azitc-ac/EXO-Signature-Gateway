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
    _version_tuple,
)

GITHUB_REPO = "azitc-ac/EXO-Signature-Gateway"


def selbst_bauen() -> bool:
    """„Immer auf diesem Rechner bauen“: Der Update-Dienst lädt nie ein fertiges Abbild, im Kanal Beta gilt der neueste Stand."""
    import settings_store
    return settings_store.get("UPDATE_SELBST_BAUEN") is True


# Woher Updates kommen. Dieselben Werte prüft update-watcher.sh; die Adresse steht dort fest (tools/spiegel_holen.sh).
QUELLEN = ("auto", "github", "spiegel")
DOWNLOAD_SEITE = "https://exogateway.zarenko.net/download"


def quelle() -> str:
    """„auto“: GitHub, und die Webseite nur, wenn GitHub nicht antwortet."""
    import settings_store
    wert = settings_store.get("UPDATE_QUELLE")
    return wert if wert in QUELLEN else "auto"


class _GatewayUpdater(Updater):
    """Kanal Beta: Neu ist erst, was die Prüfungen bestanden hat. Das steht in der Liste am Vorab-Release `beta-abbild`;
    dieselbe nimmt der Update-Dienst (stand-auschecken.sh). Hier dient sie nur der Anzeige, geprüft wird sie dort."""

    def _write_trigger(self, path, payload: dict) -> dict:
        if path == self.trigger:
            payload = {**payload, "quelle": quelle(), **({"selbst_bauen": True} if selbst_bauen() else {})}
        return super()._write_trigger(path, payload)

    def list_release_tags(self, limit: int = 30) -> list:
        """Eine bestimmte Version gibt es nur bei GitHub; die Webseite bietet je Kanal die neueste."""
        return [] if quelle() == "spiegel" else super().list_release_tags(limit)

    def _download_seite(self, channel: str, current_version: str) -> dict:
        """Was die Webseite anbietet, nur zur Anzeige: Die Signatur prüft der Update-Dienst vor dem Einspielen."""
        ordner, kanal = ("stabil", "stable") if channel == "release" else ("beta", "beta")
        try:
            liste = self._get(f"{DOWNLOAD_SEITE}/{ordner}/SPIEGEL")
            werte = dict(z.split(" ", 1) for z in liste.splitlines() if " " in z)
            version = werte.get("version", "")
            if werte.get("kanal") != kanal or not re.fullmatch(r"\d+(\.\d+)+(-beta\.\d+)?", version):
                raise ValueError("Liste unvollständig")
        except Exception as exc:                            # noqa: BLE001
            logging.getLogger(__name__).info("Webseite nicht lesbar: %s", exc)
            return {"ok": False, "error": "Die Webseite ist nicht erreichbar oder bietet in diesem Kanal nichts an.", "channel": channel}
        neuer = _version_tuple(version) > _version_tuple(current_version)
        # Ohne Neuerungen: Der Changelog liegt bei GitHub. `available` erst danach, sonst fragte _result dort nach.
        return {**self._result(channel, current_version, version, available=False), "available": neuer, "herkunft": "spiegel"}

    def check_update(self, channel: str, current_version: str) -> dict:
        if quelle() == "spiegel":
            return self._download_seite(channel, current_version)
        ergebnis = self._github(channel, current_version)
        if not ergebnis.get("ok") and quelle() == "auto":
            ersatz = self._download_seite(channel, current_version)
            if ersatz.get("ok"):
                return ersatz
        return ergebnis

    def _github(self, channel: str, current_version: str) -> dict:
        if channel == "main" and not selbst_bauen():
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
# Wie in update-watcher.sh: ab 3 prüft der Dienst den Start und nimmt sonst zurück, ab 4 startet er den Host neu,
# ab 5 baut er auf Wunsch immer selbst, ab 6 holt er Updates auch von der Webseite.
HELFER_STUFE = 6


def stufe() -> int:
    """Stufe des Update-Dienstes auf dem Host, 0 = unbekannt oder älter als die Angabe. Er liest sein Skript nur beim
    Start; nach einem Wechsel des Stands von Hand arbeitet der alte weiter. Der heutige schreibt mit jedem Lebenszeichen
    auch seine Stufe. Ein älterer lässt eine vorhandene Datei liegen, sie wird dann älter als das Lebenszeichen."""
    leben = _updater.heartbeat
    marke = leben.with_name(".update-helfer")
    try:
        if leben.stat().st_mtime - marke.stat().st_mtime > HEARTBEAT_MAX_AGE_S:
            return 0
        return int(marke.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


def dienst_veraltet() -> bool:
    """Läuft auf dem Host noch ein älterer Update-Dienst?"""
    return stufe() < HELFER_STUFE


def dienst_fehlt() -> str:
    """Was der ältere Update-Dienst nicht kann, in einem Satz."""
    return ("Startet eine neue Fassung nicht, nimmt er sie nicht zurück." if stufe() < 3
            else "Er kann den Host noch nicht neu starten." if stufe() < 4
            else "Er holt Updates nur von GitHub, nicht von der Webseite.")


RESTART_TRIGGER = _updater.restart_trigger

# Bisherige Funktionsnamen unverändert weiterreichen.
check_update = _updater.check_update
list_release_tags = _updater.list_release_tags
ziele = _updater.ziele
get_status = _updater.get_status
request_update = _updater.request_update
request_container_restart = _updater.request_container_restart
auftrag_schreiben = _updater._write_trigger      # weitere Aufträge an den Update-Dienst (host_neustart)
watcher_ok = _updater.watcher_ok

LETZTES = Path(config.DATA_DIR) / "update_letztes.json"


def weg(log: str) -> str:
    """Wie die neue Fassung auf den Host kam, in einem Satz; "" bei einem Protokoll ohne Angabe (älterer Update-Dienst)."""
    if re.search(r"^Fertiges Abbild v\S+ von \S+ verwendet", log or "", re.M):
        return "Fertiges Abbild geladen."
    if re.search(r"^Fertiges Abbild v\S+ aus dem Offline-Paket verwendet", log or "", re.M):
        return "Aus dem Offline-Paket eingespielt."
    if re.search(r"^Fertiges Abbild v\S+ von der Webseite verwendet", log or "", re.M):
        return "Von der Webseite geladen."
    if m := re.search(r"^Fertiges Abbild nicht verwendet: (.*?) — Selbstbau$", log or "", re.M | re.S):
        if m.group(1) == "so eingestellt":
            return "Auf dem Host selbst gebaut, wie eingestellt."
        # „nicht abrufbar“ allein kann auch am Netz oder am Host liegen: Nur ein 404 heißt, dass es das Abbild nicht gab.
        if re.search(r"gehört zu Fassung|\berror: 404\b|HTTP Error 404", m.group(1)):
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
