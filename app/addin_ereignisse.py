"""Zähler der Ereignisse des Senden-Add-ins (Neue Mail, Empfänger geändert, Absender geändert,
Infoleiste), je Tag und Client.

Zweck: sichtbar machen, ob und wie oft Outlook die Ereignis-Handler tatsächlich ausführt, BEVOR sie
etwas bewirken (eine Schutz- oder Komfortfunktion, deren Wirken nirgends zu sehen ist, fällt unbemerkt
aus). Keine Adressen, keine Inhalte — nur Zähler je (Tag, Ereignis, Client).

Mengengerüst: Die Handler zählen im Speicher und melden gebündelt (höchstens alle 30 s je Laufzeit);
je Meldung EIN Schreibvorgang (UPSERT, höchstens 4 Zeilen). Je Tag höchstens EREIGNISSE × MAX_CLIENTS
Zeilen, 30 Tage Aufbewahrung. Gehört nicht ins Backup (baut sich binnen eines Tages neu auf).
"""
from __future__ import annotations

import re
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config

EREIGNISSE = ("neueMail", "empfaenger", "absender", "infoleiste")
MAX_CLIENTS = 20             # verschiedene Clients je Tag; weitere zählen unter „andere“
MAX_ZAHL = 100000            # je Meldung und Ereignis
AUFBEWAHRUNG_TAGE = 30
_DB = Path(config.DATA_DIR) / "addin_ereignisse.db"
_sperre = threading.Lock()


def _verbinden() -> sqlite3.Connection:
    con = sqlite3.connect(_DB, timeout=5)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE IF NOT EXISTS ereignisse (tag TEXT, ereignis TEXT, client TEXT, n INTEGER, "
                "PRIMARY KEY (tag, ereignis, client)) WITHOUT ROWID")
    return con


def _client(wert) -> str:
    s = re.sub(r"[^a-z0-9 ._-]", "", str(wert or "").lower())[:20].strip()
    return s or "unbekannt"


def _tag(jetzt: datetime | None = None) -> str:
    return (jetzt or datetime.now(timezone.utc)).strftime("%Y-%m-%d")


def zaehlen(client, zaehler, jetzt: datetime | None = None) -> int:
    """Addiert die gemeldeten Zähler; unbekannte Ereignisse und unsinnige Zahlen werden verworfen.
    Gibt die Summe der übernommenen Zahlen zurück."""
    if not isinstance(zaehler, dict):
        return 0
    zahlen = {}
    for name in EREIGNISSE:
        v = zaehler.get(name)
        if isinstance(v, int) and not isinstance(v, bool) and 0 < v <= MAX_ZAHL:
            zahlen[name] = v
    if not zahlen:
        return 0
    tag = _tag(jetzt)
    c = _client(client)
    with _sperre:
        con = _verbinden()
        try:
            bekannt = {r[0] for r in con.execute("SELECT DISTINCT client FROM ereignisse WHERE tag=?", (tag,))}
            if c not in bekannt and len(bekannt) >= MAX_CLIENTS:
                c = "andere"
            for name, n in zahlen.items():
                con.execute("INSERT INTO ereignisse (tag, ereignis, client, n) VALUES (?,?,?,?) "
                            "ON CONFLICT(tag, ereignis, client) DO UPDATE SET n = n + excluded.n",
                            (tag, name, c, n))
            grenze = _tag((jetzt or datetime.now(timezone.utc)) - timedelta(days=AUFBEWAHRUNG_TAGE))
            con.execute("DELETE FROM ereignisse WHERE tag < ?", (grenze,))
            con.commit()
        finally:
            con.close()
    return sum(zahlen.values())


def heute(jetzt: datetime | None = None) -> dict:
    """{"tag", "summe": {ereignis: n}, "clients": {client: {ereignis: n}}} für den laufenden Tag."""
    tag = _tag(jetzt)
    out = {"tag": tag, "summe": {e: 0 for e in EREIGNISSE}, "clients": {}}
    if not _DB.exists():
        return out
    with _sperre:
        con = _verbinden()
        try:
            for ereignis, client, n in con.execute("SELECT ereignis, client, n FROM ereignisse WHERE tag=?", (tag,)):
                out["summe"][ereignis] = out["summe"].get(ereignis, 0) + n
                out["clients"].setdefault(client, {})[ereignis] = n
        finally:
            con.close()
    return out


def _zuruecksetzen() -> None:
    for s in ("", "-wal", "-shm"):
        try:
            Path(str(_DB) + s).unlink()
        except FileNotFoundError:
            pass
