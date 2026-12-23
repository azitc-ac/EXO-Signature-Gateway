"""Laufender Betrieb: Zustand, Wartung, zurückgehaltene Post, Protokolle.

Was hier steht, betrifft die Maschine und nicht die Fachlichkeit: Ist der
Dienst gesund? Läuft der Wartungsmodus? Was liegt zurückgehalten? Was steht im
Protokoll? Alles davon verlangt die Verwaltungsrolle — bis auf `/health`, das
der Container selbst abfragt, bevor es überhaupt eine Anmeldung gibt.

"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import (HTMLResponse, JSONResponse, PlainTextResponse,
                               RedirectResponse, Response, StreamingResponse)

import asyncio
import os
import queue as _queue_mod
import sys
import threading

import config
import held_mails as _held_mails_mod
import gesundheit_store
import settings_store

from webui.deps import (
    templates, log, _gateway_name, _check_auth, _require_admin,
    _LOG_BUFFER, _LOG_SUBSCRIBERS, _LOG_SUBSCRIBERS_LOCK,
    _make_log_token, _check_log_token,
)

router = APIRouter()


def _sent_items_nach_freigabe_aufraeumen(sender: str, empfaenger: list[str],
                                         roh: bytes, kopien: list) -> None:
    """Nach dem Freigeben dieselbe Aufräumung wie im normalen Weg anstossen.

    Der normale Weg (handler.py, nach „Mail processed OK") plant
    `_cleanup_sent_item` ein: Exchange legt ein gesendetes Element an, wenn der
    Nutzer sendet, und ein weiteres, wenn das Gateway die Mail neu einspeist —
    der Aufräumer behält davon genau eines.

    Die Freigabe aus dem Wartungsmodus braucht diesen Schritt ebenso, und
    hier besonders, weil Exchange
    eine Mail an mehrere Empfänger in getrennte Vorgänge aufteilt: Jeder
    Vorgang wird einzeln zurückgehalten, einzeln freigegeben und legt sein
    eigenes gesendetes Element an — eine Mail an zwei Empfänger stünde sonst
    dreifach in „Gesendete Elemente": das Original des Absenders und zwei
    Fassungen des Gateways.

    `_is_first_for_mid()` sorgt dafür, dass die Aufräumung je Nachricht nur
    einmal läuft, auch wenn mehrere Vorgänge derselben Mail freigegeben werden.
    """
    import email as _em
    import gesendete_kopie
    import handler as _handler
    import mail_processor as _mp

    if not settings_store.get("SENT_ITEMS_UPDATE"):
        gesendete_kopie.aufraeumen(kopien, sender)      # das Original bleibt, eine zweite Kopie nicht
        return
    try:
        msg = _em.message_from_bytes(roh)
    except Exception as exc:                      # pragma: no cover
        log.warning("Freigabe: Mail nicht lesbar, keine Aufräumung: %s", exc)
        return

    mid = (msg.get("Message-ID") or "").strip()
    if not mid:
        return

    # Verschlüsselte Mail: nicht mit dieser Fassung ersetzen. Der Aufräumer behielte die jüngste, also die
    # Chiffre, und der Absender könnte seine eigene Mail nicht mehr lesen. gesendete_kopie behält das Original.
    if gesendete_kopie.ist_verschluesselt(msg):
        gesendete_kopie.aufraeumen(kopien, sender)
        return

    # Wie im Handler: Nur-Text bleibt Nur-Text (sonst ginge eine freigegebene
    # Nur-Text-Mail hier leer aus).
    rumpf, art = _mp.extract_html(msg), "html"
    if not rumpf:
        rumpf, art = _mp.extract_text(msg), "text"
    if not rumpf:
        gesendete_kopie.aufraeumen(kopien, sender)
        return
    if not _handler._is_first_for_mid(sender, mid):
        return
    asyncio.create_task(_handler._cleanup_sent_item(
        sender, mid, rumpf,
        subject=msg.get("Subject", "") or "",
        to_recipients=list(empfaenger or []),
        replace_all=False,
        rumpf_art=art,
    ))


@router.get("/favicon.ico", include_in_schema=False)
async def favicon():
    # Browser fragen /favicon.ico auch ohne <link> an (JSON-Antworten, Fehlerseiten).
    from fastapi.responses import FileResponse
    from webui.deps import _STATIC_DIR
    return FileResponse(_STATIC_DIR / "favicon.ico", media_type="image/x-icon",
                        headers={"Cache-Control": "public, max-age=604800"})


@router.get("/health")
async def health():
    # `echo`: pro Prozess erzeugtes Token, mit dem die Abnahme prüft, ob der
    # öffentliche Name zu GENAU dieser Instanz führt (siehe abnahme._aussenadresse).
    import abnahme
    import health_check
    liv = health_check.liveness()
    # Status hängt am SMTP-Listener — das ist der Weg, auf dem ausgehende Post
    # staut. `graph_token` wird berichtet, steuert den Bypass aber NICHT
    # (ein abgelaufenes Secret ist ein Konfig-Fehler, kein Listener-Ausfall).
    status = "ok" if liv["smtp_listener"] else "degraded"
    body = {"status": status, "service": "exo-signature-gateway",
            "echo": abnahme.echo_token(), **liv}
    return JSONResponse(body, status_code=200 if status == "ok" else 503)

@router.get("/api/health/mailboxes")
async def api_health_mailboxes(_=Depends(_require_admin)):
    """Return current cached health data of all mailboxes (gesundheit_store)."""
    return await asyncio.to_thread(gesundheit_store.alle)

@router.post("/api/health/mailboxes")
async def api_health_run(_=Depends(_require_admin)):
    """Run health checks for all configured mailboxes and return results."""
    import health_check
    results = await health_check.run_all_checks()
    return {"ok": True, "results": results}

@router.get("/api/health/audit-log")
async def api_health_audit_log(_=Depends(_require_admin)):
    """Return GATEWAY_AUDIT_LOG entries."""
    return settings_store.get("GATEWAY_AUDIT_LOG") or []

@router.get("/log/warteschlange", response_class=HTMLResponse)
async def warteschlange_page(request: Request, user: str = Depends(_require_admin)):
    """Protokolle → Warteschlange: was noch nicht an Exchange übergeben ist."""
    return templates.TemplateResponse(
        request=request, name="warteschlange.html",
        context={"active": "log", "gateway_name": _gateway_name(), "version": config.VERSION},
    )


@router.get("/api/maintenance/mails")
async def api_held_mails_list(_: str = Depends(_require_admin)):
    return JSONResponse({
        "maintenance_mode": bool(settings_store.get("MAINTENANCE_MODE")),
        "mails": _held_mails_mod.list_all(),
    })

@router.get("/api/maintenance/mails/{mail_id}/preview", response_class=HTMLResponse)
async def api_held_mail_preview(mail_id: str, _: str = Depends(_require_admin)):
    html = _held_mails_mod.get_preview_html(mail_id)
    if html is None:
        raise HTTPException(404, "Mail not found")
    return HTMLResponse(html or "<em>(kein HTML-Inhalt)</em>")

@router.delete("/api/maintenance/mails/{mail_id}")
async def api_held_mail_delete(mail_id: str, _: str = Depends(_require_admin)):
    if not _held_mails_mod.delete(mail_id):
        raise HTTPException(404, "Mail not found")
    return JSONResponse({"ok": True})

@router.post("/api/maintenance/mails/{mail_id}/release")
async def api_held_mail_release(mail_id: str, _: str = Depends(_require_admin)):
    result = _held_mails_mod.get_raw(mail_id)
    if result is None:
        raise HTTPException(404, "Mail not found")
    sperre = _held_mails_mod.freigabe_sperre(mail_id)
    if sperre:
        return JSONResponse({"ok": False, "error": sperre}, status_code=409)
    from_addr, to_addrs, raw_bytes = result
    import absender_echt
    if _held_mails_mod.grund(mail_id) == absender_echt.GRUND:
        antwort = await _held_mails_mod.unbestaetigte_freigeben(mail_id)
        if not antwort.startswith("2"):
            return JSONResponse({"ok": False, "error": f"Verarbeitung abgelehnt: {antwort}"}, status_code=502)
        return JSONResponse({"ok": True})
    try:
        kopien = await asyncio.to_thread(_held_mails_mod.zustellen, mail_id)
    except Exception as exc:
        # 502, nicht 500: Nicht das Gateway ist kaputt, der Zustellweg hat
        # abgelehnt. Der Grund steht im Text (graph_reinject.fehlergrund).
        log.warning("Freigabe von %s gescheitert: %s", mail_id, exc)
        _held_mails_mod.nach_teilzustellung_kuerzen(mail_id, exc)
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=502)
    _held_mails_mod.zustellung_protokollieren(mail_id)
    _held_mails_mod.delete(mail_id)
    _sent_items_nach_freigabe_aufraeumen(from_addr, to_addrs, raw_bytes, kopien)
    return JSONResponse({"ok": True})

@router.post("/api/maintenance/mails/{mail_id}/reprocess")
async def api_held_mail_reprocess(mail_id: str, _: str = Depends(_require_admin)):
    """Gesperrte Mail (Verschlüsselung verlangt) noch einmal durch den normalen Handler schicken."""
    if _held_mails_mod.get_raw(mail_id) is None:
        raise HTTPException(404, "Mail not found")
    if not _held_mails_mod.neu_verarbeiten_erlaubt(mail_id):
        return JSONResponse({"ok": False, "error": "Diese Mail kann nicht neu verarbeitet werden."},
                            status_code=409)
    antwort = await _held_mails_mod.neu_verarbeiten(mail_id)
    if not antwort.startswith("2"):
        return JSONResponse({"ok": False, "error": f"Verarbeitung abgelehnt: {antwort}"}, status_code=502)
    return JSONResponse({"ok": True})

@router.post("/api/maintenance/mode")
async def api_set_maintenance_mode(request: Request, _: str = Depends(_require_admin)):
    body = await request.json()
    enabled = bool(body.get("enabled", False))
    settings_store.update({"MAINTENANCE_MODE": enabled})
    return JSONResponse({"ok": True, "maintenance_mode": enabled})

@router.post("/api/restart")
async def api_restart(user: str = Depends(_require_admin)):
    log.info("Service restart requested by %s", user)

    def _do_restart():
        import time
        time.sleep(1)
        os.execv(sys.executable, [sys.executable] + sys.argv)

    threading.Thread(target=_do_restart, daemon=True).start()
    return JSONResponse({"ok": True})

LOG_KEKS = "log_strom"


@router.get("/log", response_class=HTMLResponse)
async def log_page(request: Request, user: str = Depends(_require_admin)):
    antwort = templates.TemplateResponse(
        request=request, name="log.html", context={"active": "log", "gateway_name": _gateway_name()})
    # Als Keks, nicht in der Adresse: Adressen landen in Protokollen von Proxys und im Verlauf. Eine eigene Marke statt
    # der Sitzung, weil der Protokollstrom auch beim Notzugang mit Kennwort (ohne Sitzung) laufen muss.
    antwort.set_cookie(LOG_KEKS, _make_log_token(), max_age=3600, path="/log/stream", httponly=True, samesite="strict",
                       secure=request.url.scheme == "https")
    return antwort

@router.get("/log/stream")
async def log_stream(request: Request):
    import json as _json
    if not _check_log_token(request.cookies.get(LOG_KEKS, "")):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    q: _queue_mod.Queue = _queue_mod.Queue(maxsize=200)
    with _LOG_SUBSCRIBERS_LOCK:
        _LOG_SUBSCRIBERS.append(q)

    async def generate():
        for line in list(_LOG_BUFFER):
            yield f"data: {_json.dumps(line)}\n\n"
        try:
            while True:
                try:
                    line = q.get_nowait()
                    yield f"data: {_json.dumps(line)}\n\n"
                except _queue_mod.Empty:
                    await asyncio.sleep(0.4)
                    yield ": keepalive\n\n"
        finally:
            with _LOG_SUBSCRIBERS_LOCK:
                try:
                    _LOG_SUBSCRIBERS.remove(q)
                except ValueError:
                    pass

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@router.get("/api/logs/search")
async def api_logs_search(q: str = "", time_from: str = "", time_to: str = "",
                          user: str = Depends(_require_admin)):
    if not q and not (time_from or time_to):
        raise HTTPException(400, "Suchbegriff oder Zeitraum fehlt")
    import log_manager
    results = log_manager.search(q, max_lines=500,
                                 time_from=time_from, time_to=time_to)
    return JSONResponse({"results": results, "count": len(results)})


@router.get("/mails", response_class=HTMLResponse)
async def mails_page(request: Request, user: str = Depends(_require_admin)):
    """Protokolle → Mails: die einzelnen Mails mit Suche. Lädt ihre Zeilen über /api/audit/suche."""
    from datetime import datetime, timedelta
    heute = datetime.now(settings_store.anzeige_zone())
    tage = int(settings_store.get("LOG_RETENTION_DAYS") or 90)
    return templates.TemplateResponse(
        request=request, name="mails.html", context={
            "active": "mails", "gateway_name": _gateway_name(),
            "heute": heute.strftime("%Y-%m-%d"),
            "vor_7": (heute - timedelta(days=6)).strftime("%Y-%m-%d"),
            "vor_30": (heute - timedelta(days=29)).strftime("%Y-%m-%d"),
            "tage": tage,
            "tage_lang": max(tage, int(settings_store.get("KRYPTO_LOG_RETENTION_DAYS") or 0)),
        })


def _tagesgrenze(tag: str, plus: int = 0) -> str:
    """„2026-12-23“ in der Anzeige-Zeitzone → Beginn des Tages als UTC-Zeitpunkt. Leer bleibt leer."""
    from datetime import datetime, timedelta, timezone
    if not tag:
        return ""
    t = datetime.strptime(tag, "%Y-%m-%d") + timedelta(days=plus)
    return t.replace(tzinfo=settings_store.anzeige_zone()).astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _aenderungen_filter(von: str, bis: str, bereich: str, wer: str, q: str) -> dict:
    try:
        return {"von": _tagesgrenze(von), "bis": _tagesgrenze(bis, 1), "bereich": bereich, "wer": wer, "text": q[:200]}
    except (ValueError, OverflowError):
        raise HTTPException(400, "Datum ungültig")


@router.get("/log/aenderungen", response_class=HTMLResponse)
async def aenderungen_page(request: Request, user: str = Depends(_require_admin)):
    """Protokolle → Änderungen: wer hat wann was geändert."""
    import aenderungen_routen
    import aenderungsprotokoll
    return templates.TemplateResponse(request=request, name="aenderungen.html", context={
        "active": "mails", "gateway_name": _gateway_name(),
        "namen": aenderungen_routen.NAMEN, "felder": aenderungen_routen.FELDER,
        "tage": int(settings_store.get("AENDERUNGEN_RETENTION_DAYS") or 365),
        "auswahl": await asyncio.to_thread(aenderungsprotokoll.auswahl)})


@router.get("/api/aenderungen")
async def api_aenderungen(von: str = "", bis: str = "", bereich: str = "", wer: str = "", q: str = "", vor: int = 0,
                          _user: str = Depends(_require_admin)):
    import aenderungsprotokoll
    f = _aenderungen_filter(von, bis, bereich, wer, q)
    d = await asyncio.to_thread(lambda: aenderungsprotokoll.lesen(vor=vor, **f))
    for z in d["zeilen"]:
        z["zeit"] = settings_store.ortszeit(z["ts"], sekunden=True)
    return {"ok": True, **d}


@router.get("/api/aenderungen.csv")
async def api_aenderungen_csv(von: str = "", bis: str = "", bereich: str = "", wer: str = "", q: str = "",
                              _user: str = Depends(_require_admin)):
    """Dieselbe Auswahl als CSV für Excel (Semikolon, UTF-8 mit BOM), höchstens 50.000 Zeilen."""
    import csv
    import io

    import aenderungsprotokoll
    f = _aenderungen_filter(von, bis, bereich, wer, q)

    def _zelle(w) -> str:
        t = "" if w is None else str(w)
        return "'" + t if t[:1] in ("=", "+", "-", "@", "\t", "\r") else t      # Excel führt solche Zellen als Formel aus

    def _bauen() -> str:
        aus = io.StringIO()
        w = csv.writer(aus, delimiter=";")
        w.writerow(["Zeitpunkt", "Wer", "IP", "Bereich", "Was", "Ziel", "Feld", "Art", "Vorher", "Nachher", "Anzahl"])
        for z in aenderungsprotokoll.lesen(anzahl=50_000, **f)["zeilen"]:
            verdeckt = "(verdeckt)" if z["geheim"] else None
            w.writerow([_zelle(x) for x in (settings_store.ortszeit(z["ts"], sekunden=True), z["wer"], z["ip"], z["bereich"],
                                            z["was"], z["ziel"], z["feld"], z["art"], verdeckt or z["alt"], verdeckt or z["neu"],
                                            z["anzahl"])])
        return "\ufeff" + aus.getvalue()
    return Response(await asyncio.to_thread(_bauen), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="aenderungen.csv"', "Cache-Control": "no-store"})


@router.get("/api/audit/suche")
async def api_audit_suche(q: str = "", von: str = "", bis: str = "", tag: str = "", stunde: int | None = None,
                          ergebnis: str = "", vor: str = "", _user: str = Depends(_require_admin)):
    """Eine Seite des Reiters „Mails“ (mail_audit.suchen). `gesamt` nur auf der ersten Seite und ohne Suchwort —
    dann zählt ein Index; mit Suchwort müsste jede Zeile des Zeitraums gelesen werden."""
    import json as _json
    import mail_audit as _audit_mod
    zeit = {"date": tag, "date_from": von, "date_to": bis,
            "stunde": stunde if stunde is not None and 0 <= stunde <= 23 else None}

    def _lesen():
        d = _audit_mod.suchen(text=q[:200], action=ergebnis, vor=vor, **zeit)
        d["gesamt"] = None if (q.strip() or vor) else _audit_mod.count_events(action=ergebnis, **zeit)
        return d
    try:
        # Im Thread: Eine Suche ohne Treffer liest bis zu zwei Sekunden lang.
        d = await asyncio.to_thread(_lesen)
    except ValueError:
        raise HTTPException(400, "Datum ungültig")
    for e in d["events"]:
        try:
            e["recipients"] = _json.loads(e["recipients"] or "[]")
        except ValueError:
            e["recipients"] = []
    return d


@router.get("/api/audit/events")
async def api_audit_events(
    request: Request,
    _user: str = Depends(_require_admin),
    date: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    action: str | None = None,
    sender: str | None = None,
    nur_relay: bool = False,
    relay_ip: str | None = None,
    stunde: int | None = None,
    limit: int = 200,
    offset: int = 0,
):
    import mail_audit as _audit_mod
    if stunde is not None and not (0 <= stunde <= 23):
        stunde = None
    import json as _json
    events = _audit_mod.query_events(
        date=date, date_from=date_from, date_to=date_to,
        action=action, sender=sender, nur_relay=nur_relay, relay_ip=relay_ip,
        stunde=stunde, limit=min(limit, 500), offset=offset,
    )
    total = _audit_mod.count_events(date=date, date_from=date_from, date_to=date_to,
                                    action=action, sender=sender,
                                    nur_relay=nur_relay, relay_ip=relay_ip, stunde=stunde)
    for e in events:
        try:
            e["recipients"] = _json.loads(e["recipients"] or "[]")
        except Exception:
            e["recipients"] = []
    return {"events": events, "total": total, "offset": offset, "limit": limit}


@router.get("/api/abnahme")
async def api_abnahme(_=Depends(_require_admin)):
    """Ist diese Installation betriebsbereit? Punkt für Punkt.

    Bewusst eine EIGENE Sicht neben `setup_wizard.verify_*` (Einzelschritte der
    Einrichtung) und `health_check` (je Postfach): Wer alle Häkchen im
    Assistenten hat, weiss damit noch nicht, ob Post durchläuft.

    Auch von aussen abfragbar, etwa am Ende einer automatisierten
    Installation. Die einzelnen Punkte und ihre Grenzen: `abnahme.py`.
    """
    import asyncio
    import abnahme
    # Im Thread: bericht() wartet bis zu ~20 s auf Exchange — direkt in der
    # Ereignisschleife stünde so lange die ganze Oberfläche still.
    return JSONResponse(await asyncio.to_thread(abnahme.bericht))


@router.get("/api/betriebsbaender")
async def api_betriebsbaender(request: Request, user: str = Depends(_require_admin)):
    """Die Betriebsbänder (Lernmodus, Bypass, Wartung, Zustellfehler, Wächter)
    frisch gerendert — für betriebsbaenderAuffrischen() in base.html. Dieselbe
    Teilvorlage wie beim Seitenaufbau, kein zweiter Nachbau in JavaScript."""
    html = templates.env.get_template("_betriebsbaender.html").render(request=request)
    return JSONResponse({"ok": True, "html": html})
