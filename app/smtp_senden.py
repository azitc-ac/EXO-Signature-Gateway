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

import stats

log = logging.getLogger(__name__)

# Ablehnungen des laufenden `reinject.send()`: {adresse(klein): (code, text)}.
_laufend: contextvars.ContextVar[dict | None] = contextvars.ContextVar("smtp_senden_laufend", default=None)


def beginnen() -> contextvars.Token:
    """Vor einem Zustellversuch: leeres Sammelbecken anlegen."""
    return _laufend.set({})


def beenden(marke: contextvars.Token) -> dict:
    """Nach dem Zustellversuch: gesammelte Ablehnungen holen und das Sammelbecken freigeben."""
    ergebnis = dict(_laufend.get() or {})
    _laufend.reset(marke)
    return ergebnis


def senden(smtp, von: str, empfaenger: list[str], inhalt: bytes) -> dict:
    """`smtp.sendmail()` mit ausgewertetem Rückgabewert.

    Gibt {adresse: (code, text)} der abgelehnten Empfänger zurück (leer = alle angenommen).
    Lehnt der Server alle ab, wirft `smtplib.SMTPRecipientsRefused` wie bisher.
    """
    abgelehnt = smtp.sendmail(von, empfaenger, inhalt) or {}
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
            becken.update(ergebnis)
    return ergebnis
