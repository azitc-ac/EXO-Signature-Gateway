"""Neustart des Hosts aus der Oberfläche — nur, wenn das Betriebssystem ihn verlangt.

Der Container kann den Host nicht neu starten. Er legt einen Auftrag nach data/, der Update-Dienst des Hosts
(update-watcher.sh, ab Stufe 4) führt ihn aus. Dieser prüft selbst noch einmal, ob /run/reboot-required besteht:
Wer nur den Container beherrscht, kann den Host damit nicht beliebig neu starten. Nach dem Neustart ist die Datei
weg, ein liegen gebliebener Auftrag kann also auch keine Schleife auslösen.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import config
import os_inventar
import updater

STUFE = 4                                      # ab dieser Stufe kennt der Update-Dienst den Auftrag
AUFTRAG = ".host-neustart-trigger"
ERGEBNIS = ".host-neustart-status"
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")   # im Container dieselbe wie auf dem Host


def noetig(daten: Path | None = None) -> bool:
    inv = os_inventar.inventar_lesen(daten or Path(config.DATA_DIR)) or {}
    zusatz = inv.get("zusatz") if isinstance(inv.get("zusatz"), dict) else {}
    n = zusatz.get("neustart")
    return isinstance(n, dict) and bool(n.get("noetig"))


def hindernis() -> str:
    """Warum der Neustart jetzt nicht geht, in einem Satz; "" = nichts im Weg."""
    from webui.routen import backup
    if not updater.watcher_ok():
        return "Der Update-Dienst auf dem Host läuft nicht."
    if updater.stufe() < STUFE:
        return "Der Update-Dienst auf dem Host ist älter und kann den Host noch nicht neu starten."
    if updater.get_status().get("state") == "running" or updater.TRIGGER.exists():
        return "Gerade läuft ein Update. Warte, bis es fertig ist."
    if backup.laeuft():
        return "Gerade wird ein Backup erstellt oder eingespielt. Warte, bis es fertig ist."
    return ""


def lage() -> dict:
    """Für die Karte „Betriebssystem“."""
    n = noetig()
    return {"noetig": n, "hindernis": hindernis() if n else "", "dienst_alt": updater.watcher_ok() and updater.stufe() < STUFE}


def anfordern(user: str) -> dict:
    if not noetig():
        return {"ok": False, "error": "Der Host verlangt gerade keinen Neustart."}
    if grund := hindernis():
        return {"ok": False, "error": grund}
    daten = Path(config.DATA_DIR)
    try:
        (daten / ERGEBNIS).unlink(missing_ok=True)      # vom letzten Mal
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    erg = updater.auftrag_schreiben(daten / AUFTRAG, {
        "requested_by": user, "requested_at": datetime.now(timezone.utc).isoformat()})
    return {**erg, "boot": boot()} if erg["ok"] else erg


def boot() -> str:
    """Kennung des laufenden Starts. Ändert sie sich, ist der Host wirklich neu gestartet."""
    try:
        return BOOT_ID.read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        return ""


def stand() -> dict:
    """Was der Update-Dienst zum Auftrag sagt: state "" (noch nichts) | laeuft | abgelehnt | fehler."""
    try:
        d = json.loads((Path(config.DATA_DIR) / ERGEBNIS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"state": str(d.get("state") or ""), "text": str(d.get("text") or "")[:400], "boot": boot(), "noetig": noetig()}
