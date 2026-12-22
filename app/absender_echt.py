"""Trägt Post von außen eine eigene Absenderadresse? — EINE Stelle für Einstufung und Behandlung.

Die Adresse allein sagt nicht, woher eine Mail kommt. Exchange weiß es und schreibt es in die Mail:

  X-MS-Exchange-CrossTenant-FromEntityHeader   „Internet“ = von außen angenommen, auch bei eigener Domäne;
                                               „Hosted“ und „HybridOnPrem“ = aus der eigenen Organisation
  Authentication-Results                       Ergebnis der Echtheitsprüfung (compauth, dmarc)

Beides setzt Exchange beim Empfang selbst: Mitgebrachte Kopfzeilen dieser Namen verwirft es oder benennt sie um
(Authentication-Results-Original). Fehlt die Kopfzeile, gilt die Mail wie bisher als intern.

Folge einer Einstufung als „von außen“ (Kontextvariable, gilt für die ganze Verarbeitung dieser Mail):
  * Sie läuft den Weg eingehender Post, nicht den für Post des eigenen Postfachs (handler).
  * Sie wird beim Empfänger ABGELEGT und nie als das Postfach neu versandt (reinject): Der Versand machte aus ihr
    eine echte interne Mail samt Kopie in den Gesendeten Elementen.
  * Ist die Echtheitsprüfung durchgefallen, wartet sie in der Warteschlange (GRUND) auf eine Entscheidung.
"""
from __future__ import annotations

import contextlib
import contextvars
import email.utils
import re

GRUND = "absender_unbestaetigt"
KOPF_HERKUNFT = "X-MS-Exchange-CrossTenant-FromEntityHeader"

INTERN, AUSSEN, UNBESTAETIGT = "intern", "aussen", "unbestaetigt"

von_aussen: contextvars.ContextVar[bool] = contextvars.ContextVar("absender_von_aussen", default=False)
# Über den Connector gekommen und nicht von außen: Nur solche Post darf der Rückweg im Modus smtp per Graph als das
# Postfach neu versenden (Gruppen). Geräte und angemeldete Einlieferungen setzen ihren Absender selbst.
aus_exchange: contextvars.ContextVar[bool] = contextvars.ContextVar("absender_aus_exchange", default=False)
# Ein Administrator hat die zurückgehaltene Mail freigegeben: nicht noch einmal anhalten.
freigegeben: contextvars.ContextVar[bool] = contextvars.ContextVar("absender_freigegeben", default=False)


@contextlib.contextmanager
def gilt(variable: contextvars.ContextVar, wert: bool):
    marke = variable.set(wert)
    try:
        yield
    finally:
        variable.reset(marke)


def _eigene_adresse(umschlag: str, msg) -> bool:
    import intern
    adressen = [umschlag] + [a for _n, a in email.utils.getaddresses([str(k) for k in msg.get_all("From") or []])]
    return any(intern.ist_intern(a) for a in adressen if a)


def _durchgefallen(msg) -> bool:
    """compauth=fail; nennt kein Ergebnis compauth, entscheidet dmarc=fail."""
    ergebnisse = [" ".join(str(k).lower().split()) for k in msg.get_all("Authentication-Results") or []]
    werte = [w for e in ergebnisse for w in re.findall(r"\bcompauth=(\w+)", e)]
    if werte:
        return "fail" in werte
    return any(re.search(r"\bdmarc=fail\b", e) for e in ergebnisse)


def einstufen(umschlag: str, msg) -> str:
    """INTERN = keine eigene Adresse oder nicht von außen; sonst AUSSEN bzw. UNBESTAETIGT."""
    herkunft = {str(k).strip().lower() for k in msg.get_all(KOPF_HERKUNFT) or []}
    if "internet" not in herkunft or not _eigene_adresse(umschlag, msg):
        return INTERN
    return UNBESTAETIGT if _durchgefallen(msg) else AUSSEN
