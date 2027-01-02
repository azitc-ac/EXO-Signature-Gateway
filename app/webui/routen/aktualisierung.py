"""Systemzustand, Selbst-Aktualisierung und Unterstützungspaket.

Hier steht, was das Gateway über sich selbst weiss und wie es sich erneuert:
Fassung, Betriebsdaten, verfügbare Ausgaben, der Aktualisierungslauf samt
Zustand, sowie das Paket für den Fernzugriff durch die Betreuung.

⚠️ Der Aktualisierungslauf ersetzt den laufenden Dienst. Er gehört deshalb
sichtbar an einen Ort und nicht verstreut zwischen Fachlogik.

"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import (HTMLResponse, JSONResponse, PlainTextResponse,
                               RedirectResponse, StreamingResponse)

import os
from datetime import datetime, timezone
from pathlib import Path

import config
import absender_echt as _absender_echt
import held_mails as _held_mails_mod
import settings_store

from webui.deps import (
    templates, log, _gateway_name, _check_auth, _require_admin, _LOG_BUFFER,
)

router = APIRouter()


@router.get("/api/system/info")
async def api_system_info(user: str = Depends(_require_admin)):
    import time as _time_mod
    import mail_audit as _audit_mod
    import handler as _handler_mod

    # Belegung des Datenvolumens — dieselbe Messung und dieselben Schwellen wie
    # die Warnmail (plattenplatz.py), kein fester Pfad und keine eigenen
    # Schwellen im JavaScript der Übersicht.
    import plattenplatz
    _m = plattenplatz.messen()
    disk_total_mb, disk_used_mb, disk_free_mb, disk_pct = (
        (_m["total_mb"], _m["used_mb"], _m["free_mb"], _m["pct"]) if _m else (None, None, None, None))

    # SQLite DB size
    db_path = _audit_mod.DB_PATH
    try:
        db_size_kb = round(db_path.stat().st_size / 1024, 1)
    except Exception:
        db_size_kb = None

    # Log files total size
    logs_path = Path(config.DATA_DIR) / "logs"
    try:
        logs_size_kb = round(sum(f.stat().st_size for f in logs_path.iterdir() if f.is_file()) / 1024, 1)
    except Exception:
        logs_size_kb = None

    # Process RSS memory from /proc/self/status
    rss_mb = None
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                rss_mb = round(int(line.split()[1]) / 1024, 1)
                break
    except Exception:
        pass

    # Process uptime
    uptime_s = None
    try:
        pid_stat = Path("/proc/self/stat").read_text().split()
        # field 22 (0-indexed 21) = starttime in clock ticks
        clk_tck = os.sysconf("SC_CLK_TCK")
        uptime_total = float(Path("/proc/uptime").read_text().split()[0])
        proc_start_ticks = int(pid_stat[21])
        uptime_s = int(uptime_total - proc_start_ticks / clk_tck)
    except Exception:
        pass

    # In-flight mail count
    in_flight = _handler_mod._in_flight

    # Avg processing time last 24h
    since_24h = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # rewind 24h
    from datetime import timedelta
    since_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    avg_ms = _audit_mod.avg_processing_ms(since_24h)

    # Peak hour today
    # Lokaler Tag und lokale Stunde (LOG_TIMEZONE), nicht UTC
    today_str = datetime.now(settings_store.anzeige_zone()).strftime("%Y-%m-%d")
    peak = _audit_mod.peak_hour(today_str)

    return {
        "disk_total_mb":    disk_total_mb,
        "disk_used_mb":     disk_used_mb,
        "disk_free_mb":     disk_free_mb,
        "disk_pct":         disk_pct,
        "disk_warn_pct":    plattenplatz.WARN_PCT,
        "disk_krit_pct":    plattenplatz.KRIT_PCT,
        "disk_prognose":    plattenplatz.prognose(_m),
        "disk_prognose_warn_tage": plattenplatz.PROGNOSE_WARN_TAGE,
        "einstellungsdatei": __import__("einstellungsgroesse").messen(),
        "db_size_kb":       db_size_kb,
        "logs_size_kb":     logs_size_kb,
        "rss_mb":           rss_mb,
        "uptime_s":         uptime_s,
        "in_flight":        in_flight,
        "avg_ms_24h":       avg_ms,
        "peak_hour":        peak[0] if peak else None,
        "peak_hour_cnt":    peak[1] if peak else None,
        "maintenance_mode": bool(settings_store.get("MAINTENANCE_MODE")),
        "held_mail_count":  _held_mails_mod.count(),
        "delivery_failed_count": _held_mails_mod.count("delivery_failed"),
        # Der Rest ist nicht nur „Wartungsmodus“ — auch der Graph-Rücklauf liegt
        # hier (Grund „ruecklauf“). Die Kachel nennt die Gründe getrennt.
        "maintenance_count": _held_mails_mod.count("maintenance"),
        "ruecklauf_count": _held_mails_mod.count("ruecklauf"),
        # Zurückgehalten, weil das Gateway selbst nicht sicher ist (nie automatisch wiederholt): der
        # Admin entscheidet — zustellen oder löschen.
        "unklar_count": (_held_mails_mod.count("zustellstatus_unklar")
                         + _held_mails_mod.count(_absender_echt.GRUND)
                         + _held_mails_mod.count("schleife_vermutet")
                         + _held_mails_mod.count("bilanz_luecke")),
        # Teilmenge: nach 2 Tagen aufgegeben, wartet auf Entscheidung (keine Wiederholung mehr).
        "delivery_failed_aufgegeben": _held_mails_mod.zustellfehler_stand()["aufgegeben"],
    }

@router.get("/api/system/mail-hourly")
async def api_mail_hourly(user: str = Depends(_require_admin)):
    """Stündliche Mail-Statistik für heute aus mail_audit.db."""
    import mail_audit as _audit_mod
    today = datetime.now(settings_store.anzeige_zone()).strftime("%Y-%m-%d")
    return _audit_mod.get_mail_hourly(today)

@router.get("/api/system/log-tail")
async def api_log_tail(n: int = 150, user: str = Depends(_require_admin)):
    """Letzte N Zeilen aus dem In-Memory-Log-Buffer."""
    lines = list(_LOG_BUFFER)[-n:]
    return {"lines": lines}

@router.post("/api/system/restart-container")
async def api_restart_container(user: str = Depends(_require_admin)):
    """Trigger-Datei schreiben → Host-Watcher führt docker compose restart aus."""
    import updater
    result = updater.request_container_restart(user)
    if not result["ok"]:
        return JSONResponse(result, status_code=409)
    log.info("Container restart requested by %s", user)
    return JSONResponse(result)

def _kanal() -> str:
    """Eingestellter Update-Kanal — Vorgabe „release“ (settings_store.DEFAULTS)."""
    import update_core
    return update_core.kanal(settings_store.get("UPDATE_CHANNEL"))


@router.get("/api/system/update/check")
async def api_update_check(channel: str = "", user: str = Depends(_require_admin)):
    """GitHub-Prüfung: gibt es eine neuere Version im gewählten Kanal?
    Ohne Angabe gilt der eingestellte Kanal (UPDATE_CHANNEL)."""
    import update_stand
    import updater
    ergebnis = await asyncio.to_thread(updater.check_update, channel or _kanal(), config.VERSION)
    update_stand.merken(ergebnis)      # für die Aufgabe „Update auf v… verfügbar“
    return JSONResponse(ergebnis)

@router.get("/api/system/update/releases")
async def api_update_releases(user: str = Depends(_require_admin)):
    """Wählbare Zielversionen im Kanal Stabil: neuere, und von einer Beta zurück auf die letzte stabile."""
    import updater
    return JSONResponse({"releases": await asyncio.to_thread(updater.ziele, config.VERSION)})

@router.post("/api/system/update")
async def api_system_update(request: Request, user: str = Depends(_require_admin)):
    """Trigger-Datei schreiben → Host-Watcher führt git pull + docker compose up --build aus."""
    import updater
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    channel = body.get("channel") or _kanal()
    target_version = (body.get("target_version") or "").strip() or None
    zurueck = body.get("zurueck") is True
    result = await asyncio.to_thread(updater.request_update, user, config.VERSION, channel=channel, target_version=target_version,
                                     zurueck=zurueck)
    if not result["ok"]:
        return JSONResponse(result, status_code=409)
    log.info("Update requested by %s (channel: %s, current version: %s, target: %s)",
              user, channel, config.VERSION, target_version or "latest")
    return JSONResponse(result)

@router.get("/api/system/update/status")
async def api_system_update_status(user: str = Depends(_require_admin)):
    """Aktuellen Update-Status aus data/.update-status lesen."""
    import updater
    d = updater.status_fuer(config.VERSION)
    return JSONResponse({**d, "weg": updater.weg(d.get("log") or ""), "letztes": updater.letztes()})

@router.post("/api/system/update/clear")
async def api_system_update_clear(user: str = Depends(_require_admin)):
    """Status-Datei löschen (nach erfolgreichem Update oder Fehler)."""
    import updater
    updater.clear_status()
    return JSONResponse({"ok": True})

@router.get("/api/system/update/watcher-status")
async def api_watcher_status(user: str = Depends(_require_admin)):
    """Läuft der Update-Dienst des Hosts, und ist es der heutige? Auch der ältere nimmt Updates an."""
    import updater
    lebt = updater.watcher_ok()
    return JSONResponse({"ok": lebt, "veraltet": lebt and updater.dienst_veraltet(), "fehlt": updater.dienst_fehlt(),
                         "sicherung": updater.sicherung_vor_update()})


@router.get("/api/system/os")
async def api_system_os(user: str = Depends(_require_admin)):
    """Betriebssystem des Docker-Hosts: Inventar vom Update-Dienst gegen den erprobten Stand, dazu, ob der Host
    neu gestartet werden muss und ob das von hier aus geht."""
    import host_neustart
    import os_inventar
    import updater
    return JSONResponse({**os_inventar.anzeige(Path(config.DATA_DIR), helfer_lebt=updater.watcher_ok()),
                         "host_neustart": host_neustart.lage()})


@router.get("/api/system/komponenten")
async def api_komponenten(user: str = Depends(_require_admin)):
    """Ist/Soll der Komponenten (Abbild, MTA, Host). Format: komponenten.py."""
    import komponenten
    return JSONResponse(await asyncio.to_thread(komponenten.stand))


@router.post("/api/system/komponenten/abfragen")
async def api_komponenten_abfragen(user: str = Depends(_require_admin)):
    """Soll-Stand sofort neu abfragen (sonst einmal am Tag)."""
    import komponenten
    await asyncio.to_thread(komponenten.abfragen)
    log.info("Soll-Stand der Komponenten neu abgefragt von %s", user)
    return JSONResponse({"ok": True, **await asyncio.to_thread(komponenten.stand)})


@router.post("/api/system/host-neustart")
async def api_host_neustart(user: str = Depends(_require_admin)):
    """Auftrag an den Update-Dienst: Host neu starten (host_neustart.py)."""
    import host_neustart
    ergebnis = host_neustart.anfordern(user)
    if not ergebnis["ok"]:
        return JSONResponse(ergebnis, status_code=409)
    log.info("Neustart des Hosts angefordert von %s", user)
    return JSONResponse(ergebnis)


@router.get("/api/system/host-neustart")
async def api_host_neustart_stand(user: str = Depends(_require_admin)):
    import host_neustart
    return JSONResponse(host_neustart.stand())


@router.post("/api/system/os-update")
async def api_os_update(user: str = Depends(_require_admin)):
    """Auftrag an den Update-Dienst: Pakete des Betriebssystems einspielen (os_update.py)."""
    import os_update
    ergebnis = os_update.anfordern(user)
    if not ergebnis["ok"]:
        return JSONResponse(ergebnis, status_code=409)
    log.info("Pakete des Betriebssystems angefordert von %s", user)
    return JSONResponse(ergebnis)


@router.get("/api/system/os-update")
async def api_os_update_stand(user: str = Depends(_require_admin)):
    import os_update
    return JSONResponse(await asyncio.to_thread(os_update.lage))


@router.get("/api/system/changelog")
async def api_changelog(n: int = 10, user: str = Depends(_require_admin)):
    """Letzte N Einträge aus CHANGELOG.md."""
    try:
        text = (Path("/app/CHANGELOG.md")).read_text(encoding="utf-8")
    except FileNotFoundError:
        return JSONResponse({"entries": [], "error": "CHANGELOG.md nicht gefunden"})
    entries = []
    current: list[str] = []
    for line in text.splitlines():
        if line.startswith("## ") and current:
            entries.append("\n".join(current).strip())
            current = [line]
            if len(entries) >= n:
                break
        elif line.startswith("## "):
            current = [line]
        elif current:
            current.append(line)
    if current and len(entries) < n:
        entries.append("\n".join(current).strip())
    return JSONResponse({"entries": entries})

@router.get("/api/support/download")
async def api_support_download(user: str = Depends(_require_admin)):
    """Support-Bundle als ZIP herunterladen (lokal speichern)."""
    import support_upload as _sup
    import asyncio as _aio
    from fastapi.responses import Response as _Resp
    zip_bytes, blob_name = await _aio.get_event_loop().run_in_executor(
        None, _sup.build_bundle, list(_LOG_BUFFER)
    )
    return _Resp(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{blob_name}"'},
    )

@router.post("/api/support/upload")
async def api_support_upload(request: Request, user: str = Depends(_require_admin)):
    """Support-Bundle (Logs, Settings, Audit) an den Provider-Hub hochladen."""
    import hub_client
    import legal_consent
    # Einwilligung „support_upload“ — Art. 28 Abs. 3 DSGVO: Die Verarbeitung
    # muss durch einen Vertrag geregelt SEIN, bevor sie beginnt. Das Bundle enthält Mail-Metadaten
    # (Absender/Empfänger/Betreff) Dritter — ohne AVV darf es nicht übertragen
    # werden.
    if not legal_consent.context_consented("support_upload"):
        raise HTTPException(
            403, "Für die Übermittlung von Diagnosepaketen muss zuerst der "
                 "Auftragsverarbeitungsvertrag abgeschlossen werden "
                 "(Einstellungen → Lizenz & Konto → Rechtliche Dokumente).")
    try:
        body = await request.json()
    except Exception:
        body = {}
    note = str((body or {}).get("note") or "").strip()[:2000]
    result = await hub_client.upload_bundle(list(_LOG_BUFFER), note=note)
    return JSONResponse(result)
