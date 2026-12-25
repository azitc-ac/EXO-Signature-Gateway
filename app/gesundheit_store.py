"""Ergebnis der Postfachprüfung je Postfach (Gesundheit) — eigene sqlite-Datei statt settings.json.

Ein Eintrag je Postfach: `{"last_checked", "overall", "checks": {…}, "regel_probe"?}`
(Form von `health_check._ergebnis_speichern`). Er wächst mit der Zahl der Postfächer und wird bei
jedem Prüflauf (alle 30 Minuten) für alle Postfächer neu geschrieben. In settings.json hing er an
der Einstellungsdatei: Gemessen mit 5.000 Postfächern waren das 16,75 MiB von 26,26 MiB, und jeder
Schreibvorgang der Einstellungen (407 ms) trug sie mit. Hier schreibt der Lauf je Postfach eine
Zeile; die Einstellungen bleiben klein.

Speicher: `mailbox_health.db` unter data/ (WAL, Zeile je Postfach, JSON-Text), geschrieben per UPSERT in
EINER Transaktion je Aufruf. Gleichzeitige Schreiber (Sammellauf, Regelprobe, Einzelprüfung)
serialisiert sqlite (`BEGIN IMMEDIATE`, Wartezeit 15 s) — ein Lesen-Ändern-Schreiben geht über
`aendern()`, nie über `alle()` und `schreiben()` getrennt.

Der Zustand ist abgeleitet: Ein Prüflauf erzeugt ihn neu. Er gehört deshalb nicht in die Sicherung
(Datei mit Einstellungen) und nur zusammengefasst ins Diagnosepaket (`zusammenfassung()`).

Übernahme: Beim ersten Öffnen je Datei wird ein alter Bestand `MAILBOX_HEALTH` aus settings.json
übernommen (wiederholbar; ein vorhandener Datenbankeintrag gewinnt) und der Schlüssel erst danach
entfernt. Er bleibt bis dahin in `settings_store.INTERNAL_KEYS` — in `OBSOLETE_KEYS` würde ihn die
Bereinigung beim Start vor der Übernahme löschen.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

import config
import secure_io
import settings_store
import sqlite_basis

log = logging.getLogger(__name__)

ALTER_ORT = "MAILBOX_HEALTH"           # alter Ablageort in settings.json — nur noch Quelle der Übernahme
_DB = Path(config.DATA_DIR) / "mailbox_health.db"

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS gesundheit (postfach TEXT PRIMARY KEY, daten TEXT NOT NULL) WITHOUT ROWID",
)
_sperre = threading.Lock()
_bereit: set[str] = set()
_init_sperre = threading.Lock()
_aenderung = 0                         # zählt Schreibvorgänge; Zwischenspeicher vergleichen `revision()`
_BLOCK = 500                           # Adressen je IN-Abfrage (sqlite-Grenze für Platzhalter)


def _zuruecksetzen() -> None:
    """Für Tests: Schema- und Übernahmemerker vergessen."""
    with _sperre:
        _bereit.clear()


@contextmanager
def _verbinden():
    """Verbindung im Autocommit-Modus (Transaktionen ausdrücklich), WAL, Wartezeit bei gleichzeitigen
    Schreibern. Beim ersten Öffnen je Datei: Schema und einmalige Übernahme aus settings.json."""
    pfad = _DB
    pfad.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(pfad), timeout=15, isolation_level=None, check_same_thread=False)
    try:
        con.execute("PRAGMA busy_timeout=15000")
        con.execute("PRAGMA synchronous=NORMAL")
        with _sperre:
            erster = str(pfad) not in _bereit
        if erster:
            with _init_sperre:                  # nur ein Faden richtet eine frische Datei ein
                with _sperre:
                    erster = str(pfad) not in _bereit
                if erster:
                    sqlite_basis.wal_einschalten(con)
                    for sql in _SCHEMA:
                        con.execute(sql)
                    _uebernehmen(con)
                    with _sperre:
                        _bereit.add(str(pfad))
        for datei in (pfad, Path(str(pfad) + "-wal"), Path(str(pfad) + "-shm")):
            if datei.exists():
                secure_io.harden_file(datei)
        yield con
    finally:
        con.close()


def _uebernehmen(con) -> int:
    """Einmalige, wiederholbare Übernahme des alten Bestands aus settings.json. Ein vorhandener
    Datenbankeintrag gewinnt (er ist jünger als der Bestand beim Start); der alte Schlüssel wird erst
    entfernt, wenn alles festgeschrieben ist."""
    alt = settings_store.get(ALTER_ORT)
    if alt is None:
        return 0
    zeilen = []
    if isinstance(alt, dict):
        zeilen = [(str(p), json.dumps(e, ensure_ascii=False)) for p, e in alt.items() if isinstance(e, dict)]
    if zeilen:
        con.execute("BEGIN IMMEDIATE")
        try:
            con.executemany("INSERT OR IGNORE INTO gesundheit (postfach, daten) VALUES (?,?)", zeilen)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    settings_store.entfernen(ALTER_ORT)          # erst nach erfolgreicher Übernahme
    if zeilen:
        log.info("Postfach-Gesundheit: %d Einträge aus settings.json in die Datenbank übernommen", len(zeilen))
    return len(zeilen)


def _lesen(text: str) -> dict:
    try:
        wert = json.loads(text)
    except ValueError:
        return {}
    return wert if isinstance(wert, dict) else {}


def alle() -> dict:
    """Alle Einträge: {adresse: eintrag}. Frische Kopien — der Aufrufer darf sie ändern."""
    with _verbinden() as con:
        return {p: _lesen(d) for p, d in con.execute("SELECT postfach, daten FROM gesundheit")}


def holen(adresse: str) -> dict:
    return holen_viele([adresse]).get(adresse, {})


def holen_viele(adressen) -> dict:
    """Nur die genannten Postfächer: {adresse: eintrag} (fehlende fehlen)."""
    adressen = list(dict.fromkeys(str(a) for a in adressen))
    erg: dict = {}
    with _verbinden() as con:
        for i in range(0, len(adressen), _BLOCK):
            block = adressen[i:i + _BLOCK]
            sql = "SELECT postfach, daten FROM gesundheit WHERE postfach IN (%s)" % ",".join("?" * len(block))
            for p, d in con.execute(sql, block):
                erg[p] = _lesen(d)
    return erg


def revision() -> int:
    """Ändert sich mit jedem Schreiben. Wer aus dem Prüfstand Berechnetes zwischenspeichert, vergleicht den Wert."""
    return _aenderung


def _geaendert() -> None:
    global _aenderung
    _aenderung += 1


def _upsert(con, eintraege: dict) -> None:
    con.executemany(
        "INSERT INTO gesundheit (postfach, daten) VALUES (?,?) "
        "ON CONFLICT (postfach) DO UPDATE SET daten=excluded.daten",
        [(str(p), json.dumps(e, ensure_ascii=False)) for p, e in eintraege.items()])


def schreiben(eintraege: dict) -> None:
    """Einträge ersetzen (je Postfach), in EINER Transaktion. Für ein Lesen-Ändern-Schreiben
    `aendern()` verwenden."""
    if not eintraege:
        return
    with _verbinden() as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            _upsert(con, eintraege)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    _geaendert()


def aendern(adressen, fn) -> dict:
    """Lesen, ändern, schreiben als EIN Schritt: `fn(alt)` bekommt {adresse: eintrag} der genannten
    Postfächer (frische Kopien) und gibt die zu schreibenden Einträge zurück ({} = nichts schreiben).
    Gleichzeitige Schreiber warten (`BEGIN IMMEDIATE`) — kein verlorenes Update. Wirft `fn`, wird
    nichts geschrieben."""
    adressen = list(dict.fromkeys(str(a) for a in adressen))
    with _verbinden() as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            alt: dict = {}
            for i in range(0, len(adressen), _BLOCK):
                block = adressen[i:i + _BLOCK]
                sql = "SELECT postfach, daten FROM gesundheit WHERE postfach IN (%s)" % ",".join("?" * len(block))
                for p, d in con.execute(sql, block):
                    alt[p] = _lesen(d)
            neu = fn(alt) or {}
            if neu:
                _upsert(con, neu)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    _geaendert()
    return neu


def entfernen(adressen) -> int:
    """Einträge löschen. → Zahl der gelöschten Zeilen."""
    adressen = list(dict.fromkeys(str(a) for a in adressen))
    n = 0
    with _verbinden() as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            for i in range(0, len(adressen), _BLOCK):
                block = adressen[i:i + _BLOCK]
                n += con.execute("DELETE FROM gesundheit WHERE postfach IN (%s)" % ",".join("?" * len(block)),
                                 block).rowcount
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    _geaendert()
    return n


def behalten(adressen_klein: set[str]) -> list[str]:
    """Alle Einträge löschen, deren Adresse (klein geschrieben) NICHT in der Menge steht.
    → die gelöschten Adressen."""
    with _verbinden() as con:
        vorhanden = [p for (p,) in con.execute("SELECT postfach FROM gesundheit")]
    weg = [p for p in vorhanden if p.lower() not in adressen_klein]
    if weg:
        entfernen(weg)
    return weg


def anzahl() -> int:
    with _verbinden() as con:
        return con.execute("SELECT COUNT(*) FROM gesundheit").fetchone()[0]


def ersetzen(eintraege: dict) -> None:
    """Den ganzen Bestand durch `eintraege` ersetzen (Tests, Beispieldaten)."""
    with _verbinden() as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            con.execute("DELETE FROM gesundheit")
            _upsert(con, eintraege)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    _geaendert()


def zusammenfassung(max_eintraege: int = 200) -> dict:
    """Für das Diagnosepaket: Zahl je Gesamtstatus und die Einträge OHNE Status „ok“ (höchstens
    `max_eintraege`) — der volle Bestand wäre bei vielen Postfächern zig MiB groß und ist ohnehin
    nach dem nächsten Prüflauf neu."""
    bestand = alle()
    je_status: dict[str, int] = {}
    for e in bestand.values():
        s = str(e.get("overall") or "unbekannt")
        je_status[s] = je_status.get(s, 0) + 1
    auffaellig = {p: e for p, e in sorted(bestand.items()) if e.get("overall") != "ok"}
    return {"anzahl": len(bestand), "je_status": je_status,
            "auffaellig_gezeigt": min(len(auffaellig), max_eintraege), "auffaellig_gesamt": len(auffaellig),
            "eintraege": dict(list(auffaellig.items())[:max_eintraege])}
