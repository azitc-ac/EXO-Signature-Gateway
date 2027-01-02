"""Pakete des Betriebssystems einspielen, aus der Oberfläche oder der Automatik.

Der Container kann keine Pakete des Hosts einspielen. Er legt einen Auftrag nach data/, der Update-Dienst des Hosts
(update-watcher.sh, ab Stufe 11) startet dafür eine eigene systemd-Einheit mit festen Befehlen (tools/os_update.sh). Den
Inhalt des Auftrags liest der Dienst nicht: Wer den Container beherrscht, kann keine Pakete oder Optionen einschleusen.
Ein Auftrag, der älter als zehn Minuten ist, wird abgelehnt.

Für Pakete des Betriebssystems gibt es keine sichere Rücknahme: apt kann nicht verlässlich zurückstufen. Es wird deshalb
nichts entfernt, die Konfiguration bleibt, und ein Fehler wird gemeldet.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import config
import updater

STUFE = 11
AUFTRAG = ".os-update-trigger"
ERGEBNIS = ".os-update-status"
OHNE_RUECKNAHME = ("Für Pakete des Betriebssystems gibt es keine Rücknahme. Es wird nichts entfernt, deine Konfigurationsdateien "
                   "bleiben, ein Fehler wird gemeldet.")
DOCKER_PAKETE = ("docker-ce", "docker-ce-cli", "containerd.io", "docker.io", "containerd", "runc", "docker-compose-plugin")


def stand() -> dict:
    """state "" (noch nie) | laeuft | fertig | abgelehnt | fehler, dazu was der Dienst meldet."""
    try:
        d = json.loads((Path(config.DATA_DIR) / ERGEBNIS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    liste = [e for e in (d.get("eingespielt") or []) if isinstance(e, dict)][:500]
    return {"state": str(d.get("state") or ""), "text": str(d.get("text") or "")[:500],
            "beginn": str(d.get("beginn") or ""), "ende": str(d.get("ende") or ""),
            "eingespielt": [{k: str(e.get(k) or "")[:100] for k in ("name", "alt", "neu")} for e in liste],
            "zurueckgehalten": [str(p)[:100] for p in (d.get("zurueckgehalten") or [])][:200],
            "neustart_noetig": bool(d.get("neustart_noetig")), "docker_betroffen": bool(d.get("docker_betroffen")),
            "gateway_gesund": d.get("gateway_gesund"), "protokoll": str(d.get("protokoll") or "")[-8000:],
            "auftrag_liegt": (Path(config.DATA_DIR) / AUFTRAG).exists()}


def laeuft() -> bool:
    s = stand()
    return s["state"] == "laeuft" or s["auftrag_liegt"]


def hindernis() -> str:
    """Warum es jetzt nicht geht, in einem Satz; "" = nichts im Weg."""
    from webui.routen import backup
    if not updater.watcher_ok():
        return "Der Update-Dienst auf dem Host läuft nicht."
    if updater.stufe() < STUFE:
        return "Der Update-Dienst auf dem Host ist älter und kann noch keine Pakete des Betriebssystems einspielen."
    if updater.get_status().get("state") == "running" or updater.TRIGGER.exists():
        return "Gerade läuft ein Update des Gateways. Warte, bis es fertig ist."
    if laeuft():
        return "Die Pakete werden bereits eingespielt."
    if backup.laeuft():
        return "Gerade wird ein Backup erstellt oder eingespielt. Warte, bis es fertig ist."
    return ""


def docker_dabei() -> bool:
    """Steht ein Paket der Docker-Engine unter den veralteten (Simulation im Inventar)? Dann stehen Gateway und Versand
    beim Einspielen kurz."""
    import os_inventar
    inv = os_inventar.inventar_lesen(Path(config.DATA_DIR)) or {}
    apt = inv.get("apt") if isinstance(inv.get("apt"), dict) else {}
    return any(p["name"] in DOCKER_PAKETE for p in os_inventar.pakete_veraltet(str(apt.get("simulation") or "")))


def lage() -> dict:
    """Für die Karte „Betriebssystem“."""
    import auto_update
    return {**stand(), "hindernis": hindernis(), "docker_dabei": docker_dabei(), "ohne_ruecknahme": OHNE_RUECKNAHME,
            "dienst_alt": updater.watcher_ok() and updater.stufe() < STUFE, "automatik": auto_update.lage()}


def anfordern(user: str) -> dict:
    if grund := hindernis():
        return {"ok": False, "error": grund}
    daten = Path(config.DATA_DIR)
    try:
        (daten / ERGEBNIS).unlink(missing_ok=True)       # vom letzten Mal
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    return updater.auftrag_schreiben(daten / AUFTRAG, {"requested_by": user, "requested_at": datetime.now(timezone.utc).isoformat()})
