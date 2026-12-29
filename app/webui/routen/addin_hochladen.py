"""Outlook-Add-ins aus der Einrichtung hochladen (addin_hochladen.py): Lauf anstoßen, Stand lesen, abbrechen."""
from __future__ import annotations

import asyncio
import html

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

import addin_hochladen
import addin_postfaecher
import aussenadresse
from webui.deps import _require_admin, log
from webui.hilfen import _addin_base_url

router = APIRouter()


def auswahl(base: str, arten: list[str]) -> list[dict]:
    """Die gewünschten Add-ins samt Manifest. Kennung, Name und Reihenfolge wie bei den Befehlen für den Handweg; ein
    zurückgehaltenes Add-in (addin_umstieg) fehlt dort und damit auch hier."""
    from webui.routen import addin, addin_senden, addin_verfassen
    bauen = {"verfassen": addin_verfassen.verfassen_manifest_xml, "knopf": addin.knopf_manifest_xml,
             "senden": addin_senden.senden_manifest_xml}
    xml = {art: f(base) for art, f in bauen.items()}         # setzt zugleich die Fassung, die unten gelesen wird
    return [{"art": a["art"], "name": a["name"], "kennung": a["kennung"], "fassung": a["fassung"], "xml": xml[a["art"]]}
            for a in addin.zentral_bereitstellung(base) if a["art"] in arten]


@router.post("/api/setup/addin/hochladen")
async def api_hochladen(request: Request, user: str = Depends(_require_admin)):
    daten = await request.json()
    # Der eingestellte Name vor der Adresse im Browser: Ein Manifest mit internem Namen könnte Outlook nicht laden.
    base = (aussenadresse.konfiguriert() or _addin_base_url(request)).rstrip("/")
    if not base.startswith("https://"):
        return JSONResponse({"ok": False, "error": "Outlook braucht eine Gateway-Adresse mit https. Trag sie oben ein."}, status_code=400)
    try:
        stand = await addin_hochladen.starten(auswahl(base, [str(a) for a in daten.get("arten") or []]))
    except addin_hochladen.Abbruch as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=409)
    log.info("Add-ins hochladen durch %s angestoßen: %s", user, ", ".join(a["art"] for a in stand["addins"]))
    return JSONResponse({"ok": True, "lauf": stand})


def uebersicht(base: str) -> dict:
    import addin_verteilung
    from webui.routen import addin
    # In der Tabelle ohne den Namen des Gateways davor; der Dienst steht schon über der Seite.
    vorsatz = html.unescape(addin._manifest_texte()["anzeige"]) + " – "
    return addin_verteilung.uebersicht([{**a, "name": a["name"].removeprefix(vorsatz)}
                                        for a in addin.zentral_bereitstellung(base)])


@router.get("/api/setup/addin/uebersicht")
async def api_uebersicht(request: Request, _: str = Depends(_require_admin)):
    """Je Add-in: Fassung hier und im Admin Center, nötig oder nicht, benutzt in X von Y Postfächern."""
    base = (aussenadresse.konfiguriert() or _addin_base_url(request)).rstrip("/")
    return JSONResponse({"ok": True, **await asyncio.to_thread(uebersicht, base)})


@router.get("/api/setup/addin/hochladen")
async def api_hochladen_stand(_: str = Depends(_require_admin)):
    return JSONResponse({"ok": True, "lauf": addin_hochladen.stand()})


@router.post("/api/setup/addin/postfaecher")
async def api_postfaecher_pruefen(_: str = Depends(_require_admin)):
    """„Verteilung prüfen“: welche Postfächer das neue Add-in schon haben (addin_postfaecher)."""
    return JSONResponse({"ok": True, "lauf": await asyncio.to_thread(addin_postfaecher.starten)})


@router.get("/api/setup/addin/postfaecher")
async def api_postfaecher_stand(_: str = Depends(_require_admin)):
    return JSONResponse({"ok": True, "lauf": addin_postfaecher.stand()})


@router.post("/api/setup/addin/hochladen/abbrechen")
async def api_hochladen_abbrechen(_: str = Depends(_require_admin)):
    return JSONResponse({"ok": True, "lauf": addin_hochladen.abbrechen()})
