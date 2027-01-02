"""Einrichtungsdaten zum Hub übermitteln (freiwillig, ab Werk aus; Datenschutzerklärung Ziffer 3.5).

Genau sieben Merkmale, fest hier, in derselben Reihenfolge wie im Text am Schalter. Jedes ist eine Auswahl oder ja/nein,
nie eine Zahl, nie ein Name. Sie gehen als Kopfzeile `X-Gateway-Einrichtung` mit der Abfrage der Berechtigung
(hub_client.cert_eligibility, alle 6 Stunden und nach dem Start) an den Hub, kein eigener Aufruf. Ausgeschaltet fehlt die
Kopfzeile ganz. Beim Ausschalten geht einmal `zurueckgezogen`, der Hub löscht dann sofort; gelingt das nicht gleich, geht
es mit der nächsten Abfrage, bis der Hub es angenommen hat.

Die Einwilligung hält das Gateway mit Zeitpunkt und angemeldeter Person fest (`_EINRICHTUNG_EINWILLIGUNG`), dazu kommt
der Eintrag im Änderungsprotokoll.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import settings_store

KOPF = "X-Gateway-Einrichtung"
ZURUECK = "zurueckgezogen"
KEY = "EINRICHTUNG_TEILEN"
EINWILLIGUNG = "_EINRICHTUNG_EINWILLIGUNG"
OFFEN = "_EINRICHTUNG_ZURUECK_OFFEN"

MERKMALE = ("kanal", "betriebsart", "nutzung", "abwesenheit", "exchange_lokal", "ausfallschutz", "smtp_relay")
NAMEN = {"kanal": "Update-Kanal", "betriebsart": "Betriebsart", "nutzung": "nur Signaturen oder auch S/MIME",
         "abwesenheit": "zentrale Abwesenheit", "exchange_lokal": "Exchange lokal", "ausfallschutz": "EXO-Ausfallschutz",
         "smtp_relay": "SMTP-Relay"}
BETRIEBSARTEN = ("smtp", "graph", "graph_plus", "addin")
# Text am Schalter. tests/test_einrichtung_hub.py prüft, dass er dieselben sieben nennt.
TEXT = ("Es hilft sehr zu sehen, wie dein Gateway eingerichtet ist: Update-Kanal, Betriebsart, ob du nur Signaturen oder "
        "auch S/MIME nutzt, die zentrale Abwesenheit, Exchange lokal, EXO-Ausfallschutz und SMTP-Relay. Mehr wird nicht "
        "übertragen, keine Mails, keine Namen, keine Zahlen zu Postfächern. Wenn du die Weiterentwicklung unterstützen "
        "möchtest, schalte es gern ein. Du kannst es jederzeit wieder ausschalten, dann werden die Angaben gelöscht.")


def werte() -> dict:
    """Die sieben Angaben, so wie sie gesendet würden."""
    import update_core
    art = settings_store.reinject_mode()
    mbx = settings_store.get("MAILBOX_CONFIG") or {}
    return {
        "kanal": update_core.kanal(settings_store.get("UPDATE_CHANNEL")),
        "betriebsart": art if art in BETRIEBSARTEN else "smtp",      # Unbekanntes behandelt reinject.send wie smtp
        "nutzung": "smime" if any(isinstance(e, dict) and e.get("smime") for e in mbx.values()) else "signatur",
        "abwesenheit": settings_store.get("ABWESENHEIT_AKTIV") is True,
        "exchange_lokal": settings_store.get("HYBRID_POSTFAECHER") is True or bool(str(settings_store.get("EWS_ONPREM_URL") or "").strip()),
        "ausfallschutz": settings_store.get("NOTBETRIEB_AKTIV") is True,
        "smtp_relay": settings_store.get("SMTP_RELAY_ENABLED") is True,
    }


def kopf() -> str | None:
    """Wert der Kopfzeile für die nächste Abfrage, None = keine Kopfzeile."""
    if settings_store.get(KEY) is True:
        return json.dumps(werte(), separators=(",", ":"))
    if settings_store.get(OFFEN) is True:
        return ZURUECK
    return None


def angenommen(gesendet: str | None) -> None:
    """Nach einer erfolgreichen Abfrage: ein angenommenes `zurueckgezogen` nicht noch einmal schicken."""
    if gesendet == ZURUECK and settings_store.get(OFFEN) is True:
        settings_store.update({OFFEN: False})


def schalten(an: bool, von: str) -> None:
    jetzt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    neu = {KEY: bool(an), EINWILLIGUNG: {"an": bool(an), "seit": jetzt, "von": von}}
    if not an and settings_store.get(KEY) is True:
        neu[OFFEN] = True
    if an:
        neu[OFFEN] = False
    settings_store.update(neu)


def lage() -> dict:
    e = settings_store.get(EINWILLIGUNG)
    return {"an": settings_store.get(KEY) is True, "werte": werte(), "namen": NAMEN, "merkmale": list(MERKMALE), "text": TEXT,
            "einwilligung": e if isinstance(e, dict) else None, "loeschen_offen": settings_store.get(OFFEN) is True}
