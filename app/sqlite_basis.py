"""Gemeinsame sqlite-Hilfen für die Laufzeit-Datenbanken des Gateways."""
from __future__ import annotations

import sqlite3
import time


def wal_einschalten(con, versuche: int = 100, pause: float = 0.1) -> None:
    """`PRAGMA journal_mode=WAL` mit Wiederholung: Beim gleichzeitigen Öffnen aus einem anderen
    Faden oder Prozess meldet sqlite „database is locked“, ohne die eingestellte Wartezeit
    abzuwarten (der Wechsel des Journal-Modus beachtet `busy_timeout` nicht)."""
    for i in range(versuche):
        try:
            con.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError as e:
            if "locked" not in str(e).lower() or i == versuche - 1:
                raise
            time.sleep(pause)
