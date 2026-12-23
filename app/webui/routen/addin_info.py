"""Bereich „Info“ in den Aufgabenbereichen der Outlook-Add-ins: Ist das Add-in in MEINEM Outlook aktuell?

Ein Baustein für alle Aufgabenbereiche: `static/addin_info.js` + `static/addin_info.css` in der Seite, hier die
Daten. Welches Add-in gemeint ist, sagt `art` (verfassen | senden) — ein weiterer Aufgabenbereich bindet beides
ein und nennt seine Art, mehr nicht.

Maßgeblich ist die Messung (addin_laufzeit), nicht die Fassung des Aufgabenbereichs: Der wird bei jedem Öffnen
frisch geladen und wäre immer „aktuell“, während das klassische Outlook den Code seiner Ereignisse bis zum
Neustart behält. Die Sätze entstehen hier, damit Aufgabenbereich und Postfach-Status dasselbe sagen.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import addin_laufzeit as al
import settings_store
from webui.routen.addin import _NO_STORE, _ZENTRAL_STAND, addin_namen
from webui.routen.addin_senden import _optionen_nutzer

router = APIRouter()

INFO_API = "/api/addin/info"
# Wodurch sich ein Outlook meldet: das Verfassen-Add-in beim Öffnen eines Entwurfs, das Senden-Add-in beim Senden
# und beim Klick auf seine Knöpfe.
_ANLASS = {"verfassen": "eine Mail schreibst", "senden": "eine Mail sendest"}


def _zeile(z: dict) -> dict:
    """Ein Outlook des Postfachs: Name, Fassung, Tag der letzten Meldung, Zustand und der Satz dazu."""
    tag = settings_store.ortsdatum(z["zuletzt"])
    if z["lage"] == al.VERALTET:
        kopf, satz = al.abhilfe_kurz(z["client"]), f"{al.satz_veraltet(z)} {al.abhilfe(z['client'])}"
    elif z["lage"] == al.AKTUELL:
        kopf, satz = "aktuell", "Aktuell: Das ist auch die heutige Fassung des Gateways."
    elif z["lage"] == al.NEUER:
        kopf, satz = "nichts zu tun", (f"Neuer als das Gateway an diesem Tag ({z['gateway']}). Nichts zu tun.")
    else:
        kopf, satz = "seit dem Update nicht gemeldet", (
            f"Am {tag[:6]} passte die Fassung zum Gateway. Seitdem wurde das Gateway aktualisiert, "
            "und dieses Outlook hat sich noch nicht wieder gemeldet.")
    return {"client": z["client"], "name": al.client_name(z["client"]), "fassung": z["js"], "zuletzt": tag,
            "lage": z["lage"], "kopf": kopf, "satz": satz}


def info_antwort(email: str, art: str) -> dict:
    """Stand des Add-ins `art` in allen Outlooks EINES Postfachs. Liest nur: Die Manifest-Fassung ist die zuletzt
    gemerkte, hier wird keine neue vergeben."""
    stand = settings_store.get(_ZENTRAL_STAND[art]) or {}
    name = addin_namen()[art]
    anlass = _ANLASS[art]
    return {
        "gateway": al._gateway(),
        "manifest": str(stand.get("version") or "") if isinstance(stand, dict) else "",
        "addin": name,
        "outlooks": [_zeile(z) for z in al.stand_je_client(email, art=art)],
        # Älteres als AUFBEWAHRUNG_TAGE ist gelöscht: „noch nie“ wäre mehr, als bekannt ist.
        "ohne_meldung": (
            f"Dieses Outlook hat sich in den letzten {al.AUFBEWAHRUNG_TAGE} Tagen nicht gemeldet. Das geschieht, "
            f"sobald du {anlass}. Bleibt es dabei, frag deine IT, ob das Add-in „{name}“ bei dir ankommt."
            if al.betreut(email) else
            "Dein Postfach wird vom Gateway nicht betreut. Deshalb gibt es hier keine Meldungen."),
        "hinweis": (f"Outlook meldet seine Fassung, wenn du {anlass}. Erst danach ändert sich die Anzeige. "
                    "Benutzt du mehrere Geräte derselben Art, steht hier das zuletzt gemeldete."),
    }


@router.get(INFO_API)
async def addin_info(request: Request, art: str = ""):
    """Nur das eigene Postfach: Die Adresse stammt aus der Anmeldung des Aufgabenbereichs (Token, Exchange-Identität
    oder Sitzungsmerkmal), nie aus einem Parameter. Ohne Anmeldung 401."""
    email = await _optionen_nutzer(request)
    if "@" not in email:
        return JSONResponse({"detail": "Nicht angemeldet"}, status_code=401, headers={"Cache-Control": _NO_STORE})
    if art not in _ANLASS:
        return JSONResponse({"detail": "Unbekanntes Add-in"}, status_code=400, headers={"Cache-Control": _NO_STORE})
    return JSONResponse(await asyncio.to_thread(info_antwort, email, art), headers={"Cache-Control": _NO_STORE})
