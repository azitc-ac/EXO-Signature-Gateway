"""Der EINE Weg, eine Mail per smtplib an mehrere Empfänger abzuliefern.

`smtplib.SMTP.sendmail()` wirft nur, wenn ALLE Empfänger abgelehnt werden. Lehnt der
Server einzelne ab, kehrt es normal zurück und liefert ein Wörterbuch der abgelehnten
Empfänger — die Mail geht an die übrigen. Ein nackter Aufruf verwirft dieses Wörterbuch,
und die abgelehnten Empfänger gehen still verloren.

`senden()` wertet den Rückgabewert aus und merkt die Ablehnungen im laufenden Kontext
(wie `reinject._eingereiht`); `reinject.send()` entscheidet danach: vorläufig abgelehnt
(4xx) → Warteschlange, endgültig abgelehnt (5xx) → Ergebnis „abgewiesen“ mit Audit je
Empfänger und höchstens einer Unzustellbarkeitsmeldung je Mail.

Erzwungen von `tests/test_smtp_senden.py`: kein nacktes `.sendmail(` außerhalb dieses Moduls.
"""
from __future__ import annotations

import contextvars
import logging
import smtplib

import stats

log = logging.getLogger(__name__)

class ZustellstatusUnklar(Exception):
    """Die Verbindung brach ab, NACHDEM der Inhalt gesendet wurde und BEVOR der Server das Ende der Daten
    quittierte. Die Mail kann angenommen sein oder nicht. Nie blind erneut senden (doppelte Zustellung) und
    nie auf einen anderen Weg ausweichen — zurückhalten, der Admin entscheidet.

    Absichtlich KEINE `smtplib.SMTPException`: Die Aufrufer fangen die als „Weg gescheitert, nächster Weg“
    ab, genau das wäre hier falsch."""


# Ergebnisse des laufenden `reinject.send()`: {"abgelehnt": {adresse(klein): (code, text)},
# "unklar": Beschreibung oder None}.
_laufend: contextvars.ContextVar = contextvars.ContextVar("smtp_senden_laufend", default=None)


def beginnen():
    """Vor einem Zustellversuch: leeres Sammelbecken anlegen. Liefert die Marke für `beenden()`."""
    return _laufend.set({"abgelehnt": {}, "unklar": None})


def beenden(marke) -> dict:
    """Nach dem Zustellversuch: gesammelte Ablehnungen holen und das Sammelbecken freigeben."""
    ergebnis = dict((_laufend.get() or {}).get("abgelehnt") or {})
    _laufend.reset(marke)
    return ergebnis


def abgelehnte() -> dict:
    """Bisher gesammelte Ablehnungen des laufenden Zustellversuchs (ohne ihn zu beenden)."""
    return dict((_laufend.get() or {}).get("abgelehnt") or {})


def unklar_grund():
    """Hat der laufende Zustellversuch einen Abbruch mit unklarem Zustellstatus erlebt? (Text oder None)"""
    return (_laufend.get() or {}).get("unklar")


def senden(smtp, von: str, empfaenger: list[str], inhalt: bytes) -> dict:
    """`smtp.sendmail()` mit ausgewertetem Rückgabewert.

    Gibt {adresse: (code, text)} der abgelehnten Empfänger zurück (leer = alle angenommen).
    Lehnt der Server alle ab, wirft `smtplib.SMTPRecipientsRefused` wie bisher.
    """
    # Phase verfolgen: Nach der Antwort 354 auf DATA ist der Inhalt unterwegs. Bricht die Verbindung danach
    # ab, ohne dass die Schlussantwort kam, ist unklar, ob die Mail angenommen wurde.
    phase = {"daten": False}
    antwort_alt = getattr(smtp, "getreply", None)
    if antwort_alt is not None:
        def getreply():
            antwort = antwort_alt()
            if antwort and antwort[0] == 354:
                phase["daten"] = True
            return antwort
        smtp.getreply = getreply
    try:
        abgelehnt = smtp.sendmail(von, empfaenger, inhalt) or {}
    except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused):
        raise                               # der Server hat geantwortet: Ergebnis ist bekannt
    except Exception as exc:
        if phase["daten"]:
            beschreibung = f"{type(exc).__name__}: {exc}"
            becken = _laufend.get()
            if becken is not None:
                becken["unklar"] = beschreibung
            stats.increment("zustellstatus_unklar")
            log.error("SMTP: Verbindung brach nach dem Senden des Inhalts ab (%s) — Zustellstatus UNKLAR "
                      "für %s; kein erneuter Versuch", beschreibung, empfaenger)
            raise ZustellstatusUnklar(beschreibung) from exc
        raise
    finally:
        if antwort_alt is not None:
            try:
                del smtp.getreply
            except AttributeError:
                pass
    ergebnis: dict = {}
    for adresse, antwort in abgelehnt.items():
        code, text = antwort if isinstance(antwort, tuple) and len(antwort) == 2 else (0, str(antwort))
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        ergebnis[str(adresse).strip().lower()] = (int(code or 0), str(text))
    if ergebnis:
        stats.increment_um("rcpt_abgelehnt", len(ergebnis))
        log.error("SMTP: %d von %d Empfängern abgelehnt (Mail ging an die übrigen): %s",
                  len(ergebnis), len(empfaenger),
                  "; ".join(f"{a} → {c} {t[:80]}" for a, (c, t) in ergebnis.items()))
        becken = _laufend.get()
        if becken is not None:
            becken["abgelehnt"].update(ergebnis)
    return ergebnis
