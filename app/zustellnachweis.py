"""Zustellnachweis: wohin eine Mail ging und was die Gegenstelle antwortete, je Empfänger.

`mail_log` hält fest, was das Gateway mit einer Mail TAT (signiert, verschlüsselt, abgewiesen). Diese Tabelle
hält fest, WOHIN sie danach ging: Weg, Zielserver, Ergebnis und Antwort der Gegenstelle, dazu deren eigene
Kennung (Exchange `InternalId`, Postfix-Queue-ID, Graph `request-id`, IMAP `APPENDUID`). Verknüpft wird über die
interne Kennung der Mail (`mail_trace`), nicht über die Message-ID: Die stammt vom Absender, kann fehlen und
kommt bei aufgeteilter Post (Bifurkation) mehrfach vor.

Drei Wörter für das Ergebnis, weil unser Wissen an der Gegenstelle endet:
  uebergeben   die Gegenstelle hat angenommen (Exchange, Graph, Postfix): danach weiß das Gateway nichts mehr
  aufgeschoben vorläufig abgelehnt (4xx), die Mail liegt in der Warteschlange
  abgewiesen   endgültig abgelehnt (5xx) oder ein Weg, der scheiterte
  unklar       Verbindung brach nach dem Inhalt ab, bevor die Antwort kam

Eingetragen wird an wenigen Stellen: `smtp_senden.senden` (alle SMTP-Wege, Pflichtangabe `weg`), die
Graph-Versandstellen, die IMAP-Ablage und die Warteschlange. `tests/test_zustellnachweis.py` verlangt für
jeden SMTP-Aufruf einen Weg aus `WEGE`.

Frist: wie `mail_log` (mail_audit.prune_old_events löscht beide gemeinsam).
"""
from __future__ import annotations

import contextlib
import logging
import re
from datetime import datetime, timezone

import mail_trace
import probelauf

log = logging.getLogger(__name__)

# Schlüssel → Anzeige. Ein neuer Zustellweg kommt hier hinzu (und in die Oberfläche, die diese Liste liest).
WEGE = {
    "exchange_smtp": "Exchange (SMTP)",
    "submit_587": "Exchange (Port 587)",
    "graph": "Microsoft Graph",
    "graph_empfaenger": "Microsoft Graph, als Empfänger",
    "ablage_graph": "Ablage im Postfach (Graph)",
    "ablage_imap": "Ablage im Postfach (IMAP)",
    "direktversand": "Direktversand (Postfix)",
    "weiterleitung": "Weiterleitung an ein Ziel",
    "direkt_mx": "Direkt zum Zielserver",
    "warteschlange": "Warteschlange des Gateways",
}
ERGEBNISSE = ("uebergeben", "aufgeschoben", "abgewiesen", "unklar")
ANTWORT_HOECHSTENS = 300

# Exchange nach DATA: „250 2.6.0 <mid> [InternalId=123, Hostname=AM0P…] … Queued mail for delivery“ (Exchange
# Online, Stand 30.12.2026). Postfix: „250 2.0.0 Ok: queued as 4ZpQ1x2y3z“.
_INTERNAL_ID = re.compile(r"InternalId=(\d+)")
_QUEUED_AS = re.compile(r"queued as ([0-9A-Za-z]+)")
_APPENDUID = re.compile(r"APPENDUID (\d+ \d+)")


def fremde_kennung(antwort: str) -> str:
    """Kennung der Gegenstelle aus ihrer Antwort, sonst ''."""
    for muster, vorsatz in ((_INTERNAL_ID, "InternalId "), (_QUEUED_AS, "Queue-ID "), (_APPENDUID, "APPENDUID ")):
        treffer = muster.search(antwort or "")
        if treffer:
            return vorsatz + treffer.group(1)
    return ""


def ergebnis_aus_code(code: int) -> str:
    if 200 <= code < 300:
        return "uebergeben"
    if 400 <= code < 500:
        return "aufgeschoben"
    return "abgewiesen"


def init_tabelle(conn) -> None:
    """Aus mail_audit.init_db (gleiche Datenbank, gleiche Sperre)."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS zustellung (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            kennung    TEXT    NOT NULL,
            ts         TEXT    NOT NULL,
            empfaenger TEXT,
            weg        TEXT    NOT NULL,
            ziel       TEXT,
            ergebnis   TEXT    NOT NULL,
            antwort    TEXT,
            fremd      TEXT
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_zustellung_kennung ON zustellung(kennung)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_zustellung_ts ON zustellung(ts)")


@probelauf.ohne_wirkung()
def eintragen(empfaenger: list[str], weg: str, ergebnis: str, *, ziel: str = "", antwort: str = "",
              fremd: str = "", kennung: str | None = None) -> None:
    """Je Empfänger eine Zeile. Ohne Kennung (keine laufende Mail, etwa ein Test der Verbindung) nichts.
    Scheitert das Schreiben, geht die Mail trotzdem weiter: nur eine Warnung."""
    import mail_audit
    kennung = kennung if kennung is not None else mail_trace.lang()
    if not kennung or not mail_audit._initialised:
        return
    if weg not in WEGE or ergebnis not in ERGEBNISSE:
        log.warning("zustellnachweis: unbekannter Weg %r oder Ergebnis %r — nicht eingetragen", weg, ergebnis)
        return
    antwort = " ".join(str(antwort or "").split())[:ANTWORT_HOECHSTENS]
    fremd = fremd or fremde_kennung(antwort)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        with mail_audit._lock, mail_audit._conn() as conn:
            conn.executemany(
                "INSERT INTO zustellung (kennung, ts, empfaenger, weg, ziel, ergebnis, antwort, fremd) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(kennung, ts, str(a or "").strip().lower(), weg, ziel or None, ergebnis, antwort or None,
                  fremd or None) for a in (empfaenger or [""])])
    except Exception as exc:                                      # noqa: BLE001
        log.warning("zustellnachweis: Schreiben fehlgeschlagen: %s", exc)


def fuer_kennung(kennung: str) -> list[dict]:
    """Alle Zeilen einer Mail, älteste zuerst."""
    import mail_audit
    if not kennung or not mail_audit._initialised:
        return []
    with mail_audit._conn() as conn:
        zeilen = conn.execute(
            "SELECT ts, empfaenger, weg, ziel, ergebnis, antwort, fremd FROM zustellung "
            "WHERE kennung = ? ORDER BY id LIMIT 500", (kennung,)).fetchall()
    return [dict(z) | {"weg_text": WEGE.get(z["weg"], z["weg"])} for z in zeilen]


@contextlib.contextmanager
def fuer_mail(kennung: str):
    """Spätere Zustellung derselben Mail (Warteschlange): Einträge und Protokollzeilen unter ihrer Kennung."""
    if not kennung:
        yield
        return
    marken = mail_trace._lang.set(kennung), mail_trace._current.set(kennung[:8])
    try:
        yield
    finally:
        mail_trace._lang.reset(marken[0])
        mail_trace._current.reset(marken[1])


def smtp_ziel(smtp) -> str:
    """„host:port“ einer smtplib-Sitzung, so gut es geht."""
    host = getattr(smtp, "_host", "") or ""
    port = ""
    try:
        port = str(smtp.sock.getpeername()[1])
    except Exception:                                             # noqa: BLE001
        pass
    return f"{host}:{port}" if host and port else host


def graph(resp, empfaenger: list[str], weg: str, erfolg: tuple = (200, 201, 202), ziel: str = "graph.microsoft.com"):
    """Antwort eines Graph-Aufrufs eintragen. `request-id` ist die Kennung, die Microsoft im Support verlangt."""
    try:
        code = int(getattr(resp, "status_code", 0) or 0)
        kopf = getattr(resp, "headers", {}) or {}
        rid = kopf.get("request-id") or kopf.get("client-request-id") or ""
        if code in erfolg:
            text = f"HTTP {code}"
        else:
            fehler = ""
            try:
                fehler = (resp.json().get("error") or {}).get("code", "")
            except Exception:                                     # noqa: BLE001
                fehler = (getattr(resp, "text", "") or "")[:120]
            text = f"HTTP {code} {fehler}".strip()
        eintragen(empfaenger, weg, "uebergeben" if code in erfolg else "abgewiesen", ziel=ziel, antwort=text,
                  fremd=f"request-id {rid}" if rid else "")
    except Exception as exc:                                      # noqa: BLE001
        log.warning("zustellnachweis: Graph-Antwort nicht eingetragen: %s", exc)
