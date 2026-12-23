"""Tenant-Kennung einer Mail aus Exchange Online (`X-MS-Exchange-CrossTenant-Id`) — die EINE Lesestelle.

Exchange schreibt den Kopf genau einmal. Steht er mehrfach mit verschiedenen Werten da, ist keiner davon zu gebrauchen:
Das Ergebnis ist dann MEHRDEUTIG, und das ist weder der eigene noch ein bekannter fremder Tenant.
"""
from __future__ import annotations

KOPF = "X-MS-Exchange-CrossTenant-Id"
MEHRDEUTIG = "mehrdeutig"


def lesen(msg) -> str:
    """Kennung in Kleinschreibung, "" ohne Kopf, MEHRDEUTIG bei widersprüchlichen Werten."""
    werte = {str(w or "").strip().lower() for w in (msg.get_all(KOPF) or [])}
    if len(werte) > 1:
        return MEHRDEUTIG
    return werte.pop() if werte else ""
