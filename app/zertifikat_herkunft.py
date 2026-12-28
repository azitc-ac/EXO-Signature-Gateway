"""Woher ein S/MIME-Zertifikat kommt: fürs Änderungsprotokoll („Automatische Erneuerung: Zertifikat gespeichert“).

Zwischen Bestellung und Zertifikat liegen Aufgaben, Abfragetakte und womöglich ein Neustart. Deshalb gilt die Herkunft im
laufenden Kontext UND steht im Vorgang auf der Platte (acme_state, hub_orders); wer das Zertifikat ablegt, setzt sie von dort.
"""
from __future__ import annotations

import contextlib
import contextvars

AUTOMATISCH = "Automatische Erneuerung"
VON_HAND = "Von Hand bestellt"
SAMMEL = "Sammelbestellung"
NACH_ZUSTIMMUNG = "Nach Zustimmung des Inhabers bestellt"
HOCHGELADEN = "Von Hand hochgeladen"
UEBER_LINK = "Vom Inhaber über den Link hochgeladen"
IMPORT = "Aus einer Sicherung eingespielt"
UNBEKANNT = "Herkunft unbekannt"              # Bestellung aus einer Fassung, die sie noch nicht vermerkte

_jetzt: contextvars.ContextVar[str] = contextvars.ContextVar("zertifikat_herkunft", default="")


@contextlib.contextmanager
def als(herkunft: str):
    """Alles im Block, auch Aufgaben, die darin starten, hat diese Herkunft."""
    marke = _jetzt.set(herkunft)
    try:
        yield
    finally:
        _jetzt.reset(marke)


def aktuell() -> str:
    return _jetzt.get()


def satz(was: str) -> str:
    h = aktuell()
    return f"{h}: {was}" if h else was


def bestellung_gestartet(email: str, anbieter: str) -> None:
    """Jeder Bezugsweg ruft das, sobald feststeht, dass wirklich bestellt wird: nach Einwilligung und Anbindung, vor dem Widerruf."""
    import aenderungsprotokoll
    import smime_store
    alt = next((c for c in smime_store.list_user_certs(email) if c.get("is_default")), None)
    teile = [email, anbieter] + ([f"bisheriges Zertifikat gültig bis {alt['expiry']}"] if alt and alt.get("expiry") else [])
    aenderungsprotokoll.merke("Zertifikate", satz("Erneuerung gestartet" if alt else "Bestellung gestartet"),
                              " · ".join(t for t in teile if t))
