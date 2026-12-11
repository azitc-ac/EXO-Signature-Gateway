"""Welchen Add-in-Code führt Outlook TATSÄCHLICH aus? — gemessen, nicht angenommen.

Die Postfachprüfung kennt die Fassung des MANIFESTS, die Exchange einem Postfach
ausgeliefert hat (Get-App). Der Code, den Outlook ausführt, ist etwas anderes:
Das klassische Outlook legt die Laufzeit (bundle.js) im Wef-Ordner ab und
erneuert sie nur beim Start von Outlook (MS Learn, „Troubleshoot event-based
add-ins“). Ein aktuelles Manifest sagt daher nicht, dass auch der Code aktuell ist.

Der Beleg liegt im Abruf selbst: Die Laufzeit schickt mit jedem Abruf ihre
eigene Fassung (`js`, aus `EXO_VERFASSEN.fassung`) und die Plattform (`client`).
Das Gateway kennt zugleich seine eigene Fassung. Dieses Modul hält je Postfach
und Client fest, was zuletzt gesehen wurde:

* `js`       — Fassung des Codes im Client
* `gateway`  — Fassung des Gateways ZUM ZEITPUNKT des Abrufs
* `zuletzt`  — Zeitpunkt des Abrufs

Die Gegenüberstellung `js` gegen `gateway` (nicht gegen die heutige Fassung) ist
der Beleg: Ein Client, der beim Abruf eine ältere Fassung als das Gateway lief,
hat sie damals wirklich ausgeführt. Trug er genau die Fassung des Gateways, das
Gateway wurde seither aber aktualisiert, ist der Stand NICHT MEHR GEMESSEN
(`SEIT_UPDATE`) — weder „aktuell“ noch „veraltet“.

Gemerkt wird nur für Postfächer, die das Gateway betreut (sonst ließe sich der
Bestand mit erfundenen Adressen füllen), und höchstens einmal je Tag, solange sich
Stand und Client nicht ändern.

Speicher: eine eigene sqlite-Datei (`addin_laufzeit.db` unter data/), eine Zeile je
Postfach und Client, geschrieben per UPSERT. Die Messung wächst mit Postfächern ×
Clients × Add-ins; in settings.json hätte jede Tagesmeldung die ganze Einstellungsdatei
neu geschrieben. Eine Obergrenze (MAX_POSTFAECHER) schützt die Datei; ein Postfach
darüber wird nicht gemessen, aber gezählt (`nicht_gemessen()`) und protokolliert.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import secure_io
import settings_store

log = logging.getLogger(__name__)

ALTER_ORT = "_ADDIN_LAUFZEIT"            # alter Ablageort in settings.json — nur noch Quelle der Übernahme
_DB = Path(config.DATA_DIR) / "addin_laufzeit.db"

AKTUELL = "aktuell"            # js == Gateway beim Abruf, und das Gateway ist seither unverändert
VERALTET = "veraltet"          # js < Gateway beim Abruf: Outlook führte alten Code aus
SEIT_UPDATE = "seit_update"    # js == Gateway beim Abruf, Gateway seither aktualisiert: nicht neu gemessen
NEUER = "neuer"                # js > Gateway beim Abruf (Rückbau des Gateways) — kein Befund

AUFBEWAHRUNG_TAGE = 14
MAX_POSTFAECHER = 50_000
MAX_CLIENTS = 8
PFLEGE_ABSTAND_S = 3600            # abgelaufene Zeilen höchstens einmal je Stunde und Prozess löschen

# Das Senden-Add-in meldet sich unter „<Client>-senden“ im selben Speicher; die Anzeige trennt beide.
SENDEN = "-senden"

NEUSTART = "Outlook ganz beenden und neu starten; der Stand ändert sich beim nächsten Abruf."


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _gateway() -> str:
    import config
    return str(config.VERSION)


def _tupel(v) -> tuple[int, ...] | None:
    try:
        return tuple(int(t) for t in str(v).strip().split("."))
    except ValueError:
        return None


def _bereinigt(js) -> str:
    """Nur Ziffern und Punkte, wie `_herkunft` — der Wert kommt vom Client."""
    return "".join(z for z in str(js or "") if z.isascii() and (z.isdigit() or z == "."))[:20]


def _schluessel(adresse: str) -> str:
    """Postfach-Eintrag der Konfiguration (Haupt- oder Nebenadresse); leer, wenn das
    Gateway das Postfach nicht betreut."""
    import mailbox_match
    a = (adresse or "").strip().lower()
    if not a or "@" not in a or len(a) > 254:
        return ""
    return mailbox_match.match_sender_key(settings_store.get("MAILBOX_CONFIG") or {}, a) or ""


_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS laufzeit (
           postfach TEXT NOT NULL, client TEXT NOT NULL,
           js TEXT NOT NULL, gateway TEXT NOT NULL, zuletzt TEXT NOT NULL,
           PRIMARY KEY (postfach, client)) WITHOUT ROWID""",
    "CREATE INDEX IF NOT EXISTS laufzeit_zuletzt ON laufzeit (zuletzt)",
    # Postfächer, die wegen MAX_POSTFAECHER nicht aufgenommen wurden (Zähler für die Anzeige)
    """CREATE TABLE IF NOT EXISTS nicht_gemessen (
           postfach TEXT PRIMARY KEY, zuletzt TEXT NOT NULL) WITHOUT ROWID""",
)
_sperre = threading.Lock()
_bereit: set[str] = set()
_init_sperre = threading.Lock()


def _wal_einschalten(con, versuche: int = 100, pause: float = 0.1) -> None:
    """`PRAGMA journal_mode=WAL` mit Wiederholung: bei gleichzeitigem Öffnen aus einem anderen
    Prozess meldet sqlite „database is locked“ ohne die eingestellte Wartezeit abzuwarten."""
    for i in range(versuche):
        try:
            con.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError as e:
            if "locked" not in str(e).lower() or i == versuche - 1:
                raise
            time.sleep(pause)
_letzte_pflege: dict[str, float] = {}      # je Datenbankdatei: Zeitpunkt (monotonic) der letzten Pflege


def _zuruecksetzen() -> None:
    """Für Tests: Schema-, Übernahme- und Pflegemerker vergessen."""
    with _sperre:
        _bereit.clear()
        _letzte_pflege.clear()


@contextmanager
def _verbinden():
    """Verbindung im Autocommit-Modus (Transaktionen ausdrücklich: BEGIN IMMEDIATE), WAL, Wartezeit
    bei gleichzeitigen Schreibern. Beim ersten Öffnen je Datei: Schema und einmalige Übernahme
    aus settings.json."""
    pfad = _DB
    pfad.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(pfad), timeout=15, isolation_level=None, check_same_thread=False)
    try:
        con.execute("PRAGMA busy_timeout=15000")
        con.execute("PRAGMA synchronous=NORMAL")
        with _sperre:
            erster = str(pfad) not in _bereit
        if erster:
            # Erstes Öffnen je Datei: nur ein Faden richtet sie ein. Der Wechsel in den WAL-Modus
            # beachtet die Wartezeit nicht und scheitert sofort mit „database is locked“, wenn
            # andere Verbindungen die frische Datei gleichzeitig öffnen (auch aus anderen Prozessen).
            with _init_sperre:
                with _sperre:
                    erster = str(pfad) not in _bereit
                if erster:
                    _wal_einschalten(con)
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
    """Einmalige, wiederholbare Übernahme des alten Bestands aus settings.json. Je Zeile gewinnt der
    jüngere Zeitpunkt (zweimal ausgeführt entsteht nichts doppelt); der alte Schlüssel wird erst
    entfernt, wenn alles übernommen und festgeschrieben ist."""
    alt = settings_store.get(ALTER_ORT)
    if alt is None:
        return 0
    zeilen = []
    if isinstance(alt, dict):
        for pf, clients in alt.items():
            if not isinstance(clients, dict):
                continue
            for c, e in clients.items():
                if isinstance(e, dict) and e.get("js") and e.get("zuletzt"):
                    zeilen.append((str(pf), str(c), str(e["js"]), str(e.get("gateway", "")), str(e["zuletzt"])))
    n = 0
    if zeilen:
        con.execute("BEGIN IMMEDIATE")
        try:
            con.executemany(
                "INSERT INTO laufzeit (postfach, client, js, gateway, zuletzt) VALUES (?,?,?,?,?) "
                "ON CONFLICT (postfach, client) DO UPDATE SET js=excluded.js, gateway=excluded.gateway, "
                "zuletzt=excluded.zuletzt WHERE excluded.zuletzt > laufzeit.zuletzt", zeilen)
            n = len(zeilen)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    settings_store.entfernen(ALTER_ORT)          # erst nach erfolgreicher Übernahme
    if n:
        log.info("Add-in-Laufzeit: %d Einträge aus settings.json in die Datenbank übernommen", n)
    return n


def _grenze(jetzt: datetime) -> str:
    return (jetzt - timedelta(days=AUFBEWAHRUNG_TAGE)).isoformat()


def _pflegen(con, jetzt: datetime) -> None:
    """Abgelaufene Zeilen entfernen — beim Schreiben, höchstens einmal je Stunde."""
    t = time.monotonic()
    ort = str(_DB)
    with _sperre:
        # „Noch nie gepflegt“ ist KEIN Zahlenwert: monotonic() zählt ab Systemstart, auf einem frisch
        # gestarteten Rechner liegt t unter dem Abstand und ein Startwert 0.0 sperrte die erste Pflege.
        letzte = _letzte_pflege.get(ort)
        if letzte is not None and t - letzte < PFLEGE_ABSTAND_S:
            return
        _letzte_pflege[ort] = t
    g = _grenze(jetzt)
    con.execute("DELETE FROM laufzeit WHERE zuletzt < ?", (g,))
    con.execute("DELETE FROM nicht_gemessen WHERE zuletzt < ?", (g,))


def gesehen(adresse: str, client: str, js, jetzt: datetime | None = None,
            gateway: str | None = None) -> bool:
    """Ein Abruf eines Add-ins: `js` ist die Fassung der Laufzeit im Client.
    True = gespeichert. Ohne `js` (Laufzeit vor v1.15.x) wird nichts festgehalten —
    „unbekannt“ ist ehrlicher als ein erfundener Wert."""
    js = _bereinigt(js)
    if not js or _tupel(js) is None:
        return False
    pf = _schluessel(adresse)
    if not pf:
        return False
    client = "".join(z for z in str(client or "unbekannt") if z.isascii() and (z.isalnum() or z in "._-"))[:20] \
        or "unbekannt"
    jetzt = jetzt or _jetzt()
    gw = gateway or _gateway()
    heute = jetzt.date().isoformat()
    with _verbinden() as con:
        alt = con.execute("SELECT js, gateway, zuletzt FROM laufzeit WHERE postfach=? AND client=?",
                          (pf, client)).fetchone()
        if alt and alt[0] == js and alt[1] == gw and str(alt[2])[:10] == heute:
            return False                    # höchstens ein Schreibvorgang je Tag und unverändertem Stand
        con.execute("BEGIN IMMEDIATE")
        try:
            if not alt:
                bekannt = con.execute("SELECT COUNT(*) FROM laufzeit WHERE postfach=?", (pf,)).fetchone()[0]
                if bekannt == 0:
                    n = con.execute("SELECT COUNT(DISTINCT postfach) FROM laufzeit").fetchone()[0]
                    if n >= MAX_POSTFAECHER:
                        schon = con.execute("SELECT 1 FROM nicht_gemessen WHERE postfach=?", (pf,)).fetchone()
                        con.execute("INSERT INTO nicht_gemessen (postfach, zuletzt) VALUES (?,?) "
                                    "ON CONFLICT (postfach) DO UPDATE SET zuletzt=excluded.zuletzt",
                                    (pf, jetzt.isoformat()))
                        con.execute("COMMIT")
                        if not schon and _zuerst_gemeldet(pf):
                            log.warning("Add-in-Laufzeit: Grenze von %d Postfächern erreicht — %s wird nicht "
                                        "gemessen (Zähler im Postfach-Status)", MAX_POSTFAECHER, pf)
                        return False
                elif bekannt >= MAX_CLIENTS:
                    con.execute("ROLLBACK")
                    return False
            con.execute(
                "INSERT INTO laufzeit (postfach, client, js, gateway, zuletzt) VALUES (?,?,?,?,?) "
                "ON CONFLICT (postfach, client) DO UPDATE SET js=excluded.js, gateway=excluded.gateway, "
                "zuletzt=excluded.zuletzt", (pf, client, js, gw, jetzt.isoformat()))
            con.execute("DELETE FROM nicht_gemessen WHERE postfach=?", (pf,))
            _pflegen(con, jetzt)
            con.execute("COMMIT")
        except Exception:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
    return True


_gemeldet: set[str] = set()


def _zuerst_gemeldet(pf: str) -> bool:
    """Eine Protokollzeile je Postfach und Prozess — nicht bei jeder Meldung erneut."""
    with _sperre:
        if pf in _gemeldet or len(_gemeldet) >= 1000:
            return False
        _gemeldet.add(pf)
        return True


def nicht_gemessen(jetzt: datetime | None = None) -> dict:
    """{anzahl, grenze}: Postfächer, die wegen der Obergrenze in den letzten AUFBEWAHRUNG_TAGE Tagen
    nicht aufgenommen wurden."""
    jetzt = jetzt or _jetzt()
    with _verbinden() as con:
        n = con.execute("SELECT COUNT(*) FROM nicht_gemessen WHERE zuletzt >= ?", (_grenze(jetzt),)).fetchone()[0]
    return {"anzahl": n, "grenze": MAX_POSTFAECHER}


def lage(js: str, gateway_damals: str, gateway_jetzt: str) -> str:
    """Einordnung EINES gemessenen Stands. Zahlen werden als Tupel verglichen
    (1.15.9 < 1.15.10), nie als Text."""
    j, g, h = _tupel(js), _tupel(gateway_damals), _tupel(gateway_jetzt)
    if j is None or g is None or h is None:
        return SEIT_UPDATE
    if j < g:
        return VERALTET
    if j > g:
        return NEUER
    return AKTUELL if g == h else SEIT_UPDATE


def bestand_laden(jetzt: datetime | None = None) -> dict:
    """Gesamte Messung in EINEM Abruf, für Läufe über viele Postfächer (Gesundheitsprüfung):
    {"zeilen": {Postfach: [(client, js, gateway, zuletzt)]}, "schluessel": {Adresse: Konfigurationsschlüssel}}.
    Je Postfach einzeln abzurufen baute den Schlüsselindex der Konfiguration und eine
    Datenbankverbindung jedes Mal neu — Aufwand quadratisch in der Zahl der Postfächer.
    Wird an `stand_je_client(..., bestand=)` gegeben."""
    import mailbox_match
    jetzt = jetzt or _jetzt()
    with _verbinden() as con:
        rows = con.execute("SELECT postfach, client, js, gateway, zuletzt FROM laufzeit WHERE zuletzt >= ?",
                           (_grenze(jetzt),)).fetchall()
    zeilen: dict[str, list] = {}
    for pf, client, js, gw, zuletzt in rows:
        zeilen.setdefault(pf, []).append((client, js, gw, zuletzt))
    return {"zeilen": zeilen,
            "schluessel": mailbox_match.build_key_index(settings_store.get("MAILBOX_CONFIG") or {})}


def stand_je_client(adresse: str, jetzt: datetime | None = None, art: str = "verfassen",
                    bestand: dict | None = None) -> list[dict]:
    """Gemessener Stand je Client des Postfachs, neueste zuerst. Leer = nie gemessen.
    `art`: "verfassen" (Standard) oder "senden" — jedes Add-in führt eigenen Code aus.
    `bestand`: Ergebnis von `bestand_laden()` — dann kein eigener Datenbankabruf."""
    jetzt = jetzt or _jetzt()
    heute = _gateway()
    if bestand is not None:
        a = (adresse or "").strip().lower()
        pf = bestand["schluessel"].get(a, "") if a and "@" in a and len(a) <= 254 else ""
        rows = bestand["zeilen"].get(pf, []) if pf else []
    else:
        pf = _schluessel(adresse)
        if not pf:
            return []
        with _verbinden() as con:
            rows = con.execute("SELECT client, js, gateway, zuletzt FROM laufzeit WHERE postfach=? AND zuletzt >= ?",
                               (pf, _grenze(jetzt))).fetchall()
    zeilen = []
    for client, js, gw, zuletzt in rows:
        if client.endswith(SENDEN) != (art == "senden"):
            continue
        if art == "senden":
            client = client[:-len(SENDEN)]
        zeilen.append({"client": client, "js": js, "gateway": gw, "zuletzt": zuletzt,
                       "lage": lage(js, gw, heute)})
    zeilen.sort(key=lambda z: z["zuletzt"], reverse=True)
    return zeilen


def veraltet(adresse: str, jetzt: datetime | None = None) -> list[dict]:
    return [z for z in stand_je_client(adresse, jetzt) if z["lage"] == VERALTET]


def kurz(zeilen: list[dict]) -> str:
    """„PC 1.15.67, Web 1.15.87“ — für die Statuszeile."""
    return ", ".join(f"{z['client']} {z['js']}" for z in zeilen)


def uebersicht(jetzt: datetime | None = None) -> dict:
    """{postfaecher: N, eintraege: [...], gateway, tage, nicht_gemessen} — Postfächer, bei denen
    mindestens ein Client beim letzten Abruf veralteten Code ausführte, neueste zuerst."""
    jetzt = jetzt or _jetzt()
    heute = _gateway()
    with _verbinden() as con:
        rows = con.execute("SELECT postfach, client, js, gateway, zuletzt FROM laufzeit WHERE zuletzt >= ?",
                           (_grenze(jetzt),)).fetchall()
        n_nicht = con.execute("SELECT COUNT(*) FROM nicht_gemessen WHERE zuletzt >= ?",
                              (_grenze(jetzt),)).fetchone()[0]
    je_pf: dict[str, list[dict]] = {}
    for pf, c, js, gw, zuletzt in rows:
        if lage(js, gw, heute) == VERALTET:
            je_pf.setdefault(pf, []).append({"client": c, "js": js, "gateway": gw, "zuletzt": zuletzt})
    zeilen = []
    for pf, alt in je_pf.items():
        alt.sort(key=lambda z: z["zuletzt"], reverse=True)
        zeilen.append({"adresse": pf, "clients": alt, "zuletzt": alt[0]["zuletzt"]})
    zeilen.sort(key=lambda z: z["zuletzt"], reverse=True)
    return {"postfaecher": len(zeilen), "eintraege": zeilen[:20], "gateway": heute,
            "tage": AUFBEWAHRUNG_TAGE, "nicht_gemessen": n_nicht, "grenze": MAX_POSTFAECHER}
