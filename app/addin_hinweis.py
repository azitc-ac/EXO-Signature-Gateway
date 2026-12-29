"""Outlook-Add-ins hochzuladen: einmal per E-Mail melden, nach sieben Tagen erinnern und das Banner gelb machen.

Die Aufgabe entsteht oft Tage nach dem Update (das zweite Add-in folgt, wenn das erste verteilt ist). Dann öffnet niemand die
Oberfläche, um nachzusehen. Gemeldet wird je Add-in und Fassung EINMAL: Lädt jemand nur eins von zweien hoch, ist das Übrige
nichts Neues. Der Stand liegt in den Einstellungen und übersteht einen Neustart; ohne offene Aufgabe ist er leer.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import settings_store

log = logging.getLogger(__name__)

STAND = "_ADDIN_HINWEIS"          # {"seit": iso, "gemeldet": ["verfassen@1.19.0"], "erinnert": bool}
GEDULD = timedelta(days=7)


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _stand() -> dict:
    d = settings_store.get(STAND)
    return d if isinstance(d, dict) else {}


def _seit(d: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(d["seit"])
    except (KeyError, TypeError, ValueError):
        return None


def ueberfaellig(jetzt: datetime | None = None) -> bool:
    """Wartet das Hochladen seit sieben Tagen? Dann ist das Banner gelb und kommt auch nach „Ausblenden“ wieder."""
    seit = _seit(_stand())
    return bool(seit) and (jetzt or _jetzt()) - seit >= GEDULD


def pruefen(jetzt: datetime | None = None) -> None:
    """Takt des Schedulers. Scheitert der Versand, bleibt der Schritt ungemeldet und der nächste Takt versucht es wieder."""
    import aufgaben
    import notification
    jetzt = jetzt or _jetzt()
    offen = aufgaben.addins_offen()
    alt = _stand()
    if not offen:
        if alt:
            settings_store.force_update({STAND: {}})
        return
    kennungen = [f"{art}@{fassung}" for art, fassung in offen.items()]
    gemeldet = list(alt.get("gemeldet") or [])
    neu = [k for k in kennungen if k not in gemeldet]
    d = {"seit": alt.get("seit") or "", "gemeldet": gemeldet, "erinnert": bool(alt.get("erinnert"))}
    if neu or not _seit(alt):
        d.update(seit=jetzt.isoformat(), erinnert=False)
    if neu:
        if notification.send_addins_hochladen(list(offen), erinnerung=False):
            d["gemeldet"] = kennungen
        else:
            d["seit"] = alt.get("seit") or d["seit"]          # die Frist läuft auch, wenn keine Mail hinausgeht
    elif not d["erinnert"] and jetzt - _seit(d) >= GEDULD and notification.send_addins_hochladen(list(offen), erinnerung=True):
        d["erinnert"] = True
    if d != alt:
        settings_store.force_update({STAND: d})
        aufgaben.vergessen()
