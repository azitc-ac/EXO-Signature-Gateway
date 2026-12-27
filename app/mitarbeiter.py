"""Was in Texten an Mitarbeiter überall gleich heißen muss: Name der eigenen Seite, Fußzeile.

Nur für Mails an eigene Postfachinhaber. Externe Empfänger des Portals bekommen `notification._portal_footer`:
kein Du, keine Durchwahl der IT, kein Verweis auf Outlook.
"""
from __future__ import annotations

import settings_store


def seite() -> str:
    """Name der eigenen Seite, zugleich des Knopfs in Outlook (routen/addin.py)."""
    try:
        import abwesenheit
        mit_abwesenheit = abwesenheit.funktion_aktiv()
    except Exception:                                              # noqa: BLE001
        mit_abwesenheit = False
    return "Meine Abwesenheit & Signatur" if mit_abwesenheit else "Meine Signatur"


def seite_wo() -> str:
    """„in Outlook unter „…““, wenn das Add-in ausgeliefert wird, sonst „auf der Seite „…““. "" = es gibt sie nicht."""
    if settings_store.get("ADDIN_ENABLED"):
        return f"in Outlook unter „{seite()}“"
    return f"auf der Seite „{seite()}“" if settings_store.get("SELF_SERVICE_ENABLED") is True else ""


def kontakt() -> str:
    """Freitext „Helpdesk, Durchwahl 100“ in einer Zeile, sonst ""."""
    return " ".join(str(settings_store.get("IT_KONTAKT") or "").split())[:200].rstrip(".")


def fusszeile(mit_kontakt: bool = True) -> str:
    """Als reiner Text; wer HTML baut, maskiert selbst."""
    firma = (settings_store.get("PORTAL_BRAND_NAME") or "").strip().rstrip(".")
    teile = [f"Automatische Nachricht {'von ' + firma if firma else 'deiner IT'}."]
    if mit_kontakt and kontakt():
        teile.append(f"IT: {kontakt()}.")
    if seite_wo():
        teile.append(f"Hilfe: {seite_wo()}.")
    return " ".join(teile)
