"""Automatische Sicherung des Gateways: Anschluss von sicherung.py an Backup, Planer und Aufgaben.

Zustand, Zugang und Verschlüsselungswort liegen in `data/sicherung.json` (600). Die Datei steht in keinem Backup: Das von Hand
heruntergeladene kann unverschlüsselt sein und trüge sonst den Schlüssel zu allen anderen Sicherungen bei sich.
"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import re
import secrets
import threading
from pathlib import Path

import backup_manager
import secure_io
import settings_store
import sicherung

log = logging.getLogger("gateway_sicherung")
_lauf_da: threading.Thread | None = None


def _pfad() -> Path:
    return backup_manager.DATA_DIR / backup_manager.SICHERUNG_DATEI


def _geraet() -> str:
    """Name in den Dateinamen am Ziel. Zwei Gateways dürfen dieselbe Ablage nutzen, ohne einander aufzuräumen."""
    kurz = re.sub(r"[^a-z0-9]+", "-", (settings_store.get("GATEWAY_NAME") or "").lower()).strip("-")[:28].strip("-")
    return "gw-" + (kurz + "-" if kurz else "") + secrets.token_hex(2)


def laden() -> dict:
    try:
        d = json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        d = {}
    except (OSError, ValueError) as exc:
        raise sicherung.SicherungFehler("Die Einstellungen der Sicherung sind nicht lesbar. Richte sie neu ein.") from exc
    return {"uhrzeit": "02:30", **d, "geraet": d.get("geraet") or _geraet()}


def speichern(d: dict) -> None:
    secure_io.write_secret_json(_pfad(), d)
    if d.get("ein"):
        vorher_verwerfen()


def _vorher_pfad() -> Path:
    return backup_manager.DATA_DIR / backup_manager.VORHER_DATEI


def vermerk() -> dict | None:
    """Für das Backup: Ist die Sicherung eingeschaltet, das Ziel (Art, kein Zugang, kein Ordner). Sonst None."""
    try:
        d = laden()
    except sicherung.SicherungFehler:
        return None
    return {"ein": True, "ziel": str(d["ziel"])} if d.get("ein") and d.get("ziel") else None


ZIEL_NAMEN = {"onedrive": "OneDrive", "dropbox": "Dropbox", "ordner": "Ordner", "azure": "Azure Storage"}


def vorher() -> str:
    """Name des Ziels, wenn die Sicherung der eingespielten Installation an war und hier noch nicht wieder läuft, sonst leer."""
    try:
        v = json.loads(_vorher_pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(v, dict) or not v.get("ein"):
        return ""
    if eingerichtet() and stand()["ein"]:
        return ""
    art = str(v.get("ziel") or "")
    return ZIEL_NAMEN.get(art, "unbekannt")


def vorher_verwerfen() -> None:
    """Eingeschaltet oder bewusst aus gelassen: Der Vermerk aus der Rücksicherung hat seine Aufgabe erfüllt."""
    _vorher_pfad().unlink(missing_ok=True)


def _arbeit() -> Path:
    """Auf der Platte der Daten: Ein Backup kann mehrere GB haben. Der Ordner gehört zu backup-tmp und damit in kein Backup."""
    ordner = backup_manager.DATA_DIR / "backup-tmp" / "sicherung"
    ordner.mkdir(mode=0o700, parents=True, exist_ok=True)
    return ordner


def _erstellen() -> Path:
    fertig = backup_manager.create_backup_datei()[0]
    pfad = _arbeit() / "gateway.zip"
    os.replace(fertig, pfad)
    pfad.chmod(0o600)
    return pfad


def anwendung() -> sicherung.Anwendung:
    return sicherung.Anwendung("EXO Signature Gateway", backup_manager.DATA_DIR, _arbeit(), _erstellen, laden, speichern,
                               lambda: settings_store.get("LOG_TIMEZONE") or "Europe/Berlin")


def eingerichtet() -> bool:
    try:
        return bool(laden().get("ziel"))
    except sicherung.SicherungFehler:
        return True                                        # nicht lesbar ist eine Störung, kein „aus“


def ziele_frei() -> bool:
    import sicherung_ziele
    return sicherung_ziele.AZURE_FREI


def azure_erneuern(heute: _dt.date | None = None) -> None:
    """Einmal am Tag: Zertifikat der Sicherungs-App rechtzeitig erneuern (azure_sicherung.erneuern). Scheitert es, steht der
    Fehler im Zustand und in `stoerung()`; der nächste Versuch kommt am nächsten Tag."""
    import azure_sicherung
    heute = heute or _dt.date.today()
    d = laden()
    a = d.get("azure") or {}
    if not ziele_frei() or d.get("ziel") != "azure" or not a or a.get("geprueft") == heute.isoformat():
        return
    try:
        neu = azure_sicherung.erneuern(a, heute) or dict(a)
        neu.pop("erneuern_fehler", None)
    except Exception as exc:                               # noqa: BLE001
        log.error("Azure-Sicherung: Zertifikat der App nicht erneuert: %s", exc)
        neu = {**a, "erneuern_fehler": str(exc)[:300]}
    neu["geprueft"] = heute.isoformat()
    speichern({**laden(), "azure": neu})


def _lauf() -> None:
    try:
        azure_erneuern()
    except Exception as exc:                               # noqa: BLE001
        log.error("Azure-Sicherung: %s", exc)
    try:
        ergebnis = sicherung.lauf(anwendung())
        if ergebnis != "nicht fällig":
            log.info("Automatische Sicherung: %s", ergebnis)
    except Exception as exc:                               # noqa: BLE001
        log.error("Automatische Sicherung: %s", exc)


def takt() -> None:
    """Aufruf des Planers jede Minute. Eigener Faden: Ein großes Backup hochzuladen hielte sonst alle anderen Takte auf."""
    global _lauf_da
    if not eingerichtet() or (_lauf_da and _lauf_da.is_alive()):
        return
    _lauf_da = threading.Thread(target=_lauf, name="sicherung", daemon=True)
    _lauf_da.start()


def stand() -> dict:
    try:
        return sicherung.stand(anwendung())
    except sicherung.SicherungFehler as exc:
        return {"lage": "gescheitert", "ein": True, "ziel": "", "ordner": "", "geraet": "", "uhrzeit": "02:30", "kennwort_da": False,
                "verbunden": False, "letzte": {}, "fehler": {"text": str(exc), "neu_verbinden": True}, "verschwunden": {},
                "tage": sicherung.TAGE, "monate": sicherung.MONATE}


def stoerung() -> str:
    """Satz für den Administrator, wenn er etwas tun muss, sonst leer."""
    if not eingerichtet():
        return ""
    s = stand()
    weg = s["verschwunden"].get("namen") or []
    if weg:
        return (f"Am Ziel {'fehlt eine Sicherung' if len(weg) == 1 else f'fehlen {len(weg)} Sicherungen'}, "
                "die das Gateway nicht selbst gelöscht hat. Sieh dort nach, wer sie entfernt hat.")
    a = (laden().get("azure") or {}) if s.get("ziel") == "azure" and ziele_frei() else {}
    if s["ein"] and a.get("bis") and _dt.date.fromisoformat(a["bis"]) - _dt.date.today() < _dt.timedelta(days=14):
        return (f"Das Zertifikat der Sicherungs-App in Azure läuft am {_dt.date.fromisoformat(a['bis']):%d.%m.%Y} ab und ließ sich nicht "
                f"erneuern ({a.get('erneuern_fehler') or 'ohne Angabe'}). Richte Azure unter Einstellungen → Betrieb → Automatische Sicherung neu ein.")
    if s["ein"] and s["lage"] not in ("ok", "aus"):
        return s["fehler"].get("text") or "Die letzte geprüfte Sicherung ist älter als zwei Tage."
    return ""


def pruefen(pfad: Path) -> list[str]:
    return backup_manager.validate_backup(pfad)
