"""Portal: Benachrichtigungen und Antworten, bis sie nachweislich zugestellt sind.

* **Benachrichtigung** an den Empfänger („eine sichere Nachricht liegt bereit“). Kommt sie nicht an, erfährt er nichts
  von der Nachricht. Deshalb: mehrere Versuche, danach Unzustellbarkeitsmeldung an den Absender, die Nachricht wird
  zurückgezogen, und die Verwaltung bekommt eine Aufgabe.
* **Antwort** des Empfängers an den Absender. Sie ist Geschäftspost des Absenders und gehört in sein Postfach, das
  Portal ist kein Archiv. Ihr Inhalt bleibt hier gespeichert, bis die Ablage im Postfach BELEGT ist. „Von Graph
  angenommen“ (202) ist kein Beleg, die SMTP-Annahme durch Exchange (250) schon. Nach einem Graph-Versand liest das
  Gateway im Postfach nach, ob die Mail da ist. Ohne Beleg wird nichts gelöscht, die Verwaltung bekommt eine Aufgabe.

Ein Auftrag je Zustellung in `portal.db` (Rechte 600). Er überlebt den Widerruf und den Ablauf der Nachricht. Der Link
der Benachrichtigung enthält den Schlüssel der Nachricht; er steht hier nur, solange sie nicht zugestellt ist.
"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone

import portal_bezug
import portal_store

log = logging.getLogger(__name__)

BENACHRICHTIGUNG, ANTWORT = "benachrichtigung", "antwort"
OFFEN, GESENDET, AUFGEGEBEN = "offen", "gesendet", "aufgegeben"

ABSTAENDE_MIN = (1, 5, 15, 30, 60)          # zwischen den Versuchen; Benachrichtigung danach aufgeben
NACHLESEN_MIN = (1, 2, 5, 10, 20)           # nach dem Versand der Antwort; danach stündlich
ALARM_AB = len(NACHLESEN_MIN)               # so oft erfolglos → Aufgabe für die Verwaltung
KOPF = "X-Portal-Antwort"                   # trägt die Auftragskennung, daran erkennt das Nachlesen die Mail

_lauf_sperre = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS portal_auftraege (
    id TEXT PRIMARY KEY, art TEXT NOT NULL, token TEXT NOT NULL, erstellt TEXT NOT NULL,
    zustand TEXT NOT NULL, versuche INTEGER NOT NULL DEFAULT 0, naechster TEXT NOT NULL,
    gesendet_am TEXT NOT NULL DEFAULT '', fehler TEXT NOT NULL DEFAULT '',
    absender TEXT NOT NULL, empfaenger TEXT NOT NULL, betreff TEXT NOT NULL, nutzlast TEXT NOT NULL
)
"""


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _db():
    portal_store._init()
    with portal_store._conn() as c:
        c.execute(_SCHEMA)
    return portal_store._conn()


def _anlegen(art: str, token: str, absender: str, empfaenger: str, betreff: str, nutzlast: dict) -> str:
    kennung, jetzt = uuid.uuid4().hex, _jetzt().isoformat()
    # `naechster` liegt in der Zukunft: Den ersten Versuch macht der Aufrufer, der Takt soll ihm nicht zuvorkommen.
    with _db() as c:
        c.execute("INSERT INTO portal_auftraege (id, art, token, erstellt, zustand, naechster, absender, empfaenger, "
                  "betreff, nutzlast) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (kennung, art, token, jetzt, OFFEN, _in(2), absender, empfaenger, betreff,
                   json.dumps(nutzlast, ensure_ascii=False)))
    return kennung


def _holen(kennung: str) -> dict | None:
    with _db() as c:
        z = c.execute("SELECT * FROM portal_auftraege WHERE id=?", (kennung,)).fetchone()
    return dict(z) if z else None


def _aendern(kennung: str, **felder) -> None:
    with _db() as c:
        c.execute(f"UPDATE portal_auftraege SET {', '.join(f'{f}=?' for f in felder)} WHERE id=?",
                  (*felder.values(), kennung))


def _loeschen(kennung: str) -> None:
    with _db() as c:
        c.execute("DELETE FROM portal_auftraege WHERE id=?", (kennung,))


def _in(minuten: int) -> str:
    return (_jetzt() + timedelta(minutes=minuten)).isoformat()


# ── Aufträge anlegen ─────────────────────────────────────────────────────────

def benachrichtigen(token: str, link: str, absender: str, absender_name: str, empfaenger: str, betreff: str,
                    tage: int) -> bool:
    """Empfänger benachrichtigen. False = noch nicht zugestellt, die Wiederholung ist eingeplant."""
    a = _anlegen(BENACHRICHTIGUNG, token, absender, empfaenger, betreff,
                 {"link": link, "name": absender_name, "tage": tage})
    return _versuch(a)


def antworten(msg: dict, text: str, name: str, anhaenge: list[dict]) -> None:
    """Antwort an den Absender. Ab der Rückkehr ist sie gespeichert und geht nicht mehr verloren."""
    a = _anlegen(ANTWORT, msg["token"], msg["sender_email"], msg["recipient_email"], msg["subject"],
                 {"text": text, "name": name, "anhaenge": anhaenge})
    portal_store.ereignis(msg["token"], "beantwortet")
    _versuch(a)


# ── Versuche ─────────────────────────────────────────────────────────────────

def _versuch(kennung: str) -> bool:
    a = _holen(kennung)
    if not a or a["zustand"] != OFFEN:
        return False
    import notification
    n = json.loads(a["nutzlast"])
    weg: list[str] = []
    try:
        if a["art"] == BENACHRICHTIGUNG:
            ok = notification.send_portal_notification(a["absender"], n["name"], a["empfaenger"], a["betreff"],
                                                       n["link"], n["tage"])
        else:
            ok = notification.send_portal_reply(
                {"sender_email": a["absender"], "recipient_email": a["empfaenger"], "subject": a["betreff"]},
                n["text"], n["name"], n["anhaenge"], kennung=kennung, weg=weg)
        fehler = "" if ok else "Versand nicht angenommen"
    except Exception as exc:                                        # noqa: BLE001
        ok, fehler = False, f"{type(exc).__name__}: {exc}"[:300]
    if ok and a["art"] == BENACHRICHTIGUNG:
        portal_store.ereignis(a["token"], "benachrichtigt")
        _loeschen(kennung)
        return True
    if ok and "smtp" in weg:                                        # Exchange hat mit 250 übernommen
        _belegt(a, "von Exchange übernommen")
        return True
    if ok:
        _aendern(kennung, zustand=GESENDET, versuche=0, gesendet_am=_jetzt().isoformat(), naechster=_in(NACHLESEN_MIN[0]),
                 fehler="")
        return True
    versuche = a["versuche"] + 1
    portal_store.ereignis(a["token"], "benachrichtigung_fehler" if a["art"] == BENACHRICHTIGUNG else "antwort_fehler", fehler)
    log.warning("Portal: %s an %s gescheitert (Versuch %d): %s", a["art"],
                a["empfaenger"] if a["art"] == BENACHRICHTIGUNG else a["absender"], versuche, fehler)
    if a["art"] == BENACHRICHTIGUNG and versuche > len(ABSTAENDE_MIN):
        _aufgeben(a, versuche, fehler)
    else:
        _aendern(kennung, versuche=versuche, fehler=fehler, naechster=_in(ABSTAENDE_MIN[min(versuche, len(ABSTAENDE_MIN)) - 1]))
    return False


def _aufgeben(a: dict, versuche: int, fehler: str) -> None:
    """Der Empfänger wird nichts erfahren: Nachricht zurückziehen, Absender informieren, Aufgabe stehen lassen."""
    # Erst der Zustand, dann die Meldung: Scheitert sie, folgt keine zweite Aufgabe und keine zweite Meldung.
    _aendern(a["id"], zustand=AUFGEGEBEN, versuche=versuche, fehler=fehler, nutzlast="{}")
    portal_store.delete_message(a["token"], "Benachrichtigung nicht zustellbar")
    import handler
    handler._send_ndr(a["absender"], [a["empfaenger"]], override_body=(
        "Deine geschützte Nachricht ist bei diesem Empfänger NICHT angekommen:\n\n"
        f"  - {a['empfaenger']}\n\nBetreff: {a['betreff']}\n\n"
        "Die Mail mit dem Link zu ihr ließ sich nicht zustellen. Der Empfänger hat nichts erhalten, die Nachricht wurde "
        "zurückgezogen. Es ist nichts ungeschützt hinausgegangen.\n\n"
        "Das kannst du tun: Prüfe die Adresse auf Tippfehler und sende die Mail noch einmal."),
        grund="Der Link zu deiner geschützten Nachricht ließ sich nicht zustellen")
    log.error("Portal: Benachrichtigung an %s nach %d Versuchen aufgegeben, Absender %s informiert", a["empfaenger"],
              versuche, a["absender"])


def _belegt(a: dict, wie: str) -> None:
    portal_store.ereignis(a["token"], "antwort_im_postfach", wie)
    _loeschen(a["id"])


def _nachlesen(a: dict) -> None:
    import graph_client
    grund = ""
    try:
        mid = graph_client.mail_mit_kopf(a["absender"], KOPF, a["id"], a["gesendet_am"])
        if mid is not None:
            try:
                portal_bezug.merken(mid, a["empfaenger"])
            except Exception as exc:                                # noqa: BLE001
                log.error("Portal: Message-ID der Antwort an %s nicht gemerkt: %s", a["absender"], exc)
            _belegt(a, "im Postfach nachgelesen")
            return
        grund = "im Postfach nicht gefunden"
    except Exception as exc:                                        # noqa: BLE001
        grund = f"Postfach nicht lesbar: {exc}"[:300]
    versuche = a["versuche"] + 1
    warten = NACHLESEN_MIN[versuche] if versuche < len(NACHLESEN_MIN) else 60
    _aendern(a["id"], versuche=versuche, fehler=grund, naechster=_in(warten))
    if versuche == ALARM_AB:
        portal_store.ereignis(a["token"], "antwort_unbelegt", grund)
        log.error("Portal: Antwort von %s an %s ist versandt, im Postfach aber nicht belegt (%s). Sie bleibt gespeichert.",
                  a["empfaenger"], a["absender"], grund)


def lauf() -> int:
    """Fällige Aufträge abarbeiten (Zeitplaner, jede Minute). Rückgabe: Zahl der bearbeiteten."""
    if not _lauf_sperre.acquire(blocking=False):
        return 0
    try:
        with _db() as c:
            faellig = [dict(z) for z in c.execute(
                "SELECT * FROM portal_auftraege WHERE zustand IN (?,?) AND naechster <= ? ORDER BY naechster LIMIT 200",
                (OFFEN, GESENDET, _jetzt().isoformat()))]
        for a in faellig:
            if a["zustand"] == OFFEN:
                _versuch(a["id"])
            else:
                _nachlesen(a)
        return len(faellig)
    finally:
        _lauf_sperre.release()


# ── Für Oberfläche und Aufgabe ───────────────────────────────────────────────

def probleme() -> list[dict]:
    """Was die Verwaltung ansehen muss: aufgegebene Benachrichtigungen, nicht zustellbare und unbelegte Antworten."""
    if not portal_store._DB_PATH.exists():
        return []
    with _db() as c:
        zeilen = c.execute(
            "SELECT id, art, token, erstellt, zustand, versuche, naechster, fehler, absender, empfaenger, betreff "
            "FROM portal_auftraege WHERE zustand=? OR (art=? AND zustand=? AND versuche>=?) OR (zustand=? AND versuche>=?) "
            "ORDER BY erstellt", (AUFGEGEBEN, ANTWORT, OFFEN, len(ABSTAENDE_MIN), GESENDET, ALARM_AB)).fetchall()
    return [dict(z) for z in zeilen]


def erneut_senden(kennung: str) -> bool:
    """Antwort noch einmal senden (Knopf). Bewusst nie von selbst: Ist sie doch angekommen, käme sie doppelt an."""
    a = _holen(kennung)
    if not a or a["art"] != ANTWORT:
        return False
    _aendern(kennung, zustand=OFFEN, versuche=0, naechster=_in(2), fehler="")
    _versuch(kennung)
    return True


def zur_kenntnis(kennung: str) -> bool:
    """Aufgegebene Benachrichtigung aus der Aufgabe nehmen. Für Antworten nicht möglich, ihr Inhalt ist nicht belegt."""
    a = _holen(kennung)
    if not a or a["zustand"] != AUFGEGEBEN:
        return False
    _loeschen(kennung)
    return True
