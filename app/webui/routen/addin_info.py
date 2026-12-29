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
import addin_umstieg
import settings_store
from webui.routen.addin import _NO_STORE, _ZENTRAL_STAND
from webui.routen.addin_senden import _optionen_nutzer

router = APIRouter()

INFO_API = "/api/addin/info"
# Wodurch sich ein Outlook meldet: beide beim Beginn einer Mail, das Senden-Add-in auch beim Senden
# und beim Klick auf seine Knöpfe.
_ANLASS = {"verfassen": "eine Mail schreibst", "senden": "eine Mail beginnst"}


def _stand_kommt(art: str) -> str:
    return f"Der Stand wird angezeigt, sobald du mit diesem Outlook {_ANLASS[art]}."


def _addin(z: dict, art: str) -> str:
    """Welches Add-in dieses Outlook hat. Die Fassung des Codes sagt das nicht: Auch das alte Add-in lädt nach einem
    Neustart den neuen Code. Nur das Verfassen-Add-in meldet es; beim S/MIME-Add-in bleibt die Angabe weg."""
    if art != "verfassen":
        return ""
    return "neues Add-in" if z["gen"] >= addin_umstieg.MANIFEST_GENERATION else "noch das alte Add-in"


def _zeile(z: dict, art: str) -> dict:
    """Ein Outlook des Postfachs: Name, Fassung, Tag der letzten Meldung, Zustand und der Satz dazu."""
    tag = settings_store.ortsdatum(z["zuletzt"])
    if z["lage"] == al.VERALTET:
        kopf, satz = al.abhilfe_kurz(z["client"]), f"Das Add-in ist nicht aktuell. {al.abhilfe_du(z['client'])}"
    elif z["lage"] in (al.AKTUELL, al.NEUER):
        kopf, satz = "aktuell", "Das Add-in ist auf dem neuesten Stand."
    else:
        kopf, satz = "noch keine Angabe", _stand_kommt(art)
    return {"client": z["client"], "name": al.client_name(z["client"]), "fassung": z["js"], "addin": _addin(z, art), "zuletzt": tag,
            "lage": z["lage"], "kopf": kopf, "satz": satz}


def info_antwort(email: str, art: str) -> dict:
    """Stand des Add-ins `art` in allen Outlooks EINES Postfachs. Liest nur: Die Manifest-Fassung ist die zuletzt
    gemerkte, hier wird keine neue vergeben."""
    stand = settings_store.get(_ZENTRAL_STAND[art]) or {}
    betreut = al.betreut(email)
    return {
        "gateway": al._gateway(),
        "manifest": str(stand.get("version") or "") if isinstance(stand, dict) else "",
        "outlooks": [_zeile(z, art) for z in al.stand_je_client(email, art=art)],
        # Kopf und Satz, wenn sich das benutzte Outlook nicht gemeldet hat.
        "ohne_kopf": "noch keine Angabe" if betreut else "nicht eingerichtet",
        "ohne_meldung": _stand_kommt(art) if betreut else
                        "Das Add-in ist für dein Postfach nicht eingerichtet. Wende dich an deine IT, wenn du es brauchst.",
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
