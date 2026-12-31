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

# Wartezeiten auf die Antworten des Servers, EINE Stelle für alle SMTP-Rückwege (reinject, 587-Wege, Meldungen).
# Verbindung, EHLO und STARTTLS bleiben bei der kurzen Frist des Aufrufers (ein nicht erreichbares Ziel soll
# schnell als Fehler gelten); `senden()` stellt danach auf diese Fristen um.
#
# RFC 5321 §4.5.3.2 nennt 5 Minuten für Befehle und 10 Minuten für die Antwort nach dem Datenende. Die Obergrenze
# liegt hier tiefer, weil die eigene Annahmeseite sie setzt: aiosmtpd schließt die Verbindung des Absenders 300 s
# nach seinem DATA-Befehl (der Zähler läuft nicht während handle_DATA weiter), und der Rückweg wird aus
# handle_DATA heraus aufgerufen, in der einen Ereignisschleife des Listeners. Wartete er länger, ginge das „250“
# an Exchange verloren und Exchange lieferte erneut ein. 240 s nach dem Datenende lassen Raum für Übertragung und
# Prüfung; für die Befehle genügt eine Minute — Exchange beantwortet sie auch unter Last in Sekunden.
BEFEHL_WARTE_S = 60
DATA_ENDE_WARTE_S = 240


def _frist(smtp, sekunden: float) -> None:
    """Wartezeit des Sockets umstellen (Fassungen ohne Socket, etwa in Tests, bleiben unberührt)."""
    sock = getattr(smtp, "sock", None)
    if sock is not None:
        try:
            sock.settimeout(sekunden)
        except OSError:                                            # Socket schon geschlossen
            pass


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


def _code_text(antwort) -> tuple[int, str]:
    """(code, text) aus einer smtplib-Antwort (Tupel aus Zahl und Bytes), robust gegen andere Formen."""
    code, text = antwort if isinstance(antwort, tuple) and len(antwort) == 2 else (0, str(antwort))
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    try:
        return int(code or 0), str(text)
    except (TypeError, ValueError):
        return 0, str(text)


def senden(smtp, von: str, empfaenger: list[str], inhalt: bytes,
           befehl_s: float | None = None, daten_ende_s: float | None = None, *, weg: str) -> dict:
    """`smtp.sendmail()` mit ausgewertetem Rückgabewert.

    Stellt die Wartezeit des Sockets um: `befehl_s` (Vorgabe BEFEHL_WARTE_S) bis zur Antwort 354 auf DATA,
    danach `daten_ende_s` (Vorgabe DATA_ENDE_WARTE_S) auf die Antwort nach dem Datenende.

    Gibt {adresse: (code, text)} der abgelehnten Empfänger zurück (leer = alle angenommen).
    Lehnt der Server alle ab, wirft `smtplib.SMTPRecipientsRefused` wie bisher.

    `weg` (Schlüssel aus zustellnachweis.WEGE) ist Pflicht: Jede Antwort des Servers landet je Empfänger im
    Zustellnachweis, die Annahme mit der Schlussantwort nach dem Datenende (darin Exchanges InternalId bzw.
    die Queue-ID von Postfix).
    """
    import zustellnachweis
    ziel = zustellnachweis.smtp_ziel(smtp)
    # Phase verfolgen: Nach der Antwort 354 auf DATA ist der Inhalt unterwegs. Bricht die Verbindung danach
    # ab, ohne dass die Schlussantwort kam, ist unklar, ob die Mail angenommen wurde.
    phase = {"daten": False, "schluss": None}
    befehl_s = BEFEHL_WARTE_S if befehl_s is None else befehl_s
    daten_ende_s = DATA_ENDE_WARTE_S if daten_ende_s is None else daten_ende_s
    _frist(smtp, befehl_s)
    antwort_alt = getattr(smtp, "getreply", None)
    if antwort_alt is not None:
        def getreply():
            antwort = antwort_alt()
            if phase["daten"]:
                phase["schluss"] = antwort                # die Antwort nach dem Datenende
            if antwort and antwort[0] == 354:
                phase["daten"] = True
                _frist(smtp, daten_ende_s)
            return antwort
        smtp.getreply = getreply
    try:
        abgelehnt = smtp.sendmail(von, empfaenger, inhalt) or {}
    except smtplib.SMTPRecipientsRefused as exc:      # der Server hat geantwortet: Ergebnis ist bekannt
        for adresse, antwort in (exc.recipients or {}).items():
            code, text = _code_text(antwort)
            zustellnachweis.eintragen([str(adresse)], weg, zustellnachweis.ergebnis_aus_code(code), ziel=ziel,
                                      antwort=f"{code} {text}")
        raise
    except smtplib.SMTPResponseException as exc:
        text = exc.smtp_error.decode("utf-8", "replace") if isinstance(exc.smtp_error, bytes) else str(exc.smtp_error)
        zustellnachweis.eintragen(list(empfaenger), weg, zustellnachweis.ergebnis_aus_code(int(exc.smtp_code or 0)),
                                  ziel=ziel, antwort=f"{exc.smtp_code} {text}")
        raise
    except Exception as exc:
        if phase["daten"]:
            beschreibung = f"{type(exc).__name__}: {exc}"
            becken = _laufend.get()
            if becken is not None:
                becken["unklar"] = beschreibung
            stats.increment("zustellstatus_unklar")
            zustellnachweis.eintragen(list(empfaenger), weg, "unklar", ziel=ziel,
                                      antwort=f"Verbindung brach nach dem Inhalt ab: {beschreibung}")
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
        code, text = _code_text(antwort)
        ergebnis[str(adresse).strip().lower()] = (code, text)
        zustellnachweis.eintragen([str(adresse)], weg, zustellnachweis.ergebnis_aus_code(code), ziel=ziel,
                                  antwort=f"{code} {text}")
    angenommen = [a for a in empfaenger if str(a).strip().lower() not in ergebnis]
    if angenommen:
        code, text = _code_text(phase["schluss"]) if phase["schluss"] else (250, "")
        zustellnachweis.eintragen(angenommen, weg, "uebergeben", ziel=ziel, antwort=f"{code} {text}".strip())
    if ergebnis:
        stats.increment_um("rcpt_abgelehnt", len(ergebnis))
        log.error("SMTP: %d von %d Empfängern abgelehnt (Mail ging an die übrigen): %s",
                  len(ergebnis), len(empfaenger),
                  "; ".join(f"{a} → {c} {t[:80]}" for a, (c, t) in ergebnis.items()))
        becken = _laufend.get()
        if becken is not None:
            becken["abgelehnt"].update(ergebnis)
    return ergebnis
