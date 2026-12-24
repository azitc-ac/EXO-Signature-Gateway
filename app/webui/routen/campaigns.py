"""Routen der Banner-Kampagnen — Seite + Verwaltung.

Eine Kampagne zeigt ein Banner zeitfenster-/gruppengesteuert (banner_campaigns.py).
Die Zuweisung ist ein Marketing-Vorgang und gehört der Rolle
`kampagnen-manager` (Wache `_require_kampagnen`).
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse

import banner_campaigns
import gruppen
import settings_store
import signature_engine

from webui.deps import templates, log, _gateway_name, _require_kampagnen

router = APIRouter()


def _beispieltext(name: str) -> bool:
    """Trägt der Banner noch den Text der mitgelieferten Vorlage? Dann ginge „Hier steht Ihr Banner-Text“ hinaus."""
    from pathlib import Path
    import config
    try:
        return bool(name) and "Hier steht Ihr Banner-Text" in (Path(config.TEMPLATE_DIR) / f"{Path(name).name}.html").read_text(encoding="utf-8")
    except OSError:
        return False


def _ansicht() -> dict:
    now = datetime.now(timezone.utc)
    # `fuer` immer ausgeschrieben — auch für Kampagnen, die es noch nicht
    # gespeichert haben; die Oberfläche zeigt dieselbe Lesart wie der Mailweg.
    reichweite = banner_campaigns.reichweite(now)
    camps = [{**c, "status": banner_campaigns.status(c, now),
              "reichweite": reichweite.get(c.get("id") or ""),
              "beispieltext": _beispieltext(c.get("banner") or ""),
              "fuer": banner_campaigns.fuer(c)}
             for c in banner_campaigns.liste()]
    return {
        "campaigns": camps,
        "banners": signature_engine.list_templates("banner"),
        "groups": sorted(gruppen.interne_gruppen().keys()),
    }


@router.get("/kampagnen", response_class=HTMLResponse)
async def kampagnen_page(request: Request, user: str = Depends(_require_kampagnen)):
    return templates.TemplateResponse(
        request=request, name="kampagnen.html",
        context={"active": "kampagnen", "gateway_name": _gateway_name()},
    )


@router.get("/api/campaigns")
async def api_campaigns(user: str = Depends(_require_kampagnen)):
    return JSONResponse({"ok": True, **_ansicht()})


@router.post("/api/campaigns")
async def api_campaigns_save(request: Request, user: str = Depends(_require_kampagnen)):
    daten = await request.json()
    try:
        rec = banner_campaigns.speichern(daten)
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    log.info("Banner-Kampagne %s (%s) durch %s gespeichert",
             rec["id"], rec["name"], user)
    return JSONResponse({"ok": True, "campaign": rec})


@router.post("/api/campaigns/delete")
async def api_campaigns_delete(request: Request, user: str = Depends(_require_kampagnen)):
    daten = await request.json()
    weg = banner_campaigns.loeschen(daten.get("id") or "")
    if weg:
        log.info("Banner-Kampagne %s durch %s entfernt", daten.get("id"), user)
    return JSONResponse({"ok": weg})


@router.post("/api/campaigns/move")
async def api_campaigns_move(request: Request, user: str = Depends(_require_kampagnen)):
    daten = await request.json()
    if not banner_campaigns.verschieben(daten.get("id") or "", daten.get("richtung") or ""):
        return JSONResponse({"ok": False, "error": "Die Liste hat sich inzwischen geändert. Lade die Seite neu."}, status_code=409)
    log.info("Rangfolge der Banner-Kampagnen durch %s geändert: %s %s", user, daten.get("id"), daten.get("richtung"))
    return JSONResponse({"ok": True})


@router.post("/api/campaigns/end")
async def api_campaigns_end(request: Request, user: str = Depends(_require_kampagnen)):
    daten = await request.json()
    if not banner_campaigns.beenden(daten.get("id") or ""):
        return JSONResponse({"ok": False, "error": "Diese Kampagne läuft nicht mehr. Lade die Seite neu."}, status_code=409)
    log.info("Banner-Kampagne %s durch %s beendet", daten.get("id"), user)
    return JSONResponse({"ok": True})
