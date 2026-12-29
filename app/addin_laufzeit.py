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
* `ip`       — Adresse, von der er kam (hinter NAT die gemeinsame Adresse des Netzes)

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
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import secure_io
import settings_store
import sqlite_basis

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

# Ab hier gilt der Start des Verfassen-Add-ins (Ereignis bis Abruf, samt Anmeldung) als auffällig.
START_AUFFAELLIG_MS = 10_000

# Outlook nennt nur die Art des Programms (Office.PlatformType), nicht das Gerät; „OfficeOnline“ ist Outlook im
# Web UND das neue Outlook für Windows (MS Learn, Office.PlatformType).
# Art → (Name in der Anzeige, was gegen alten Code hilft, dasselbe in drei Worten).
_NEUSTART = ("Outlook ganz beenden und neu starten.", "Outlook neu starten")
_APP = ("Outlook-App ganz beenden und neu öffnen.", "Outlook-App neu öffnen")
CLIENTS = {
    "PC": ("PC", *_NEUSTART),
    "Mac": ("Mac", *_NEUSTART),
    "OfficeOnline": ("Web oder neues Outlook",
                     "Im Browser die Seite neu laden; das neue Outlook beenden und neu starten.", "Outlook neu laden"),
    "iOS": ("iPhone/iPad", *_APP),
    "Android": ("Android", *_APP),
}
TESTKOPIE = "-test"                # Testkopie des Senden-Add-ins (addin_senden.senden_testkopie_xml)


def _client(client: str) -> tuple[str, str, str]:
    ohne = client.removesuffix(SENDEN)
    kern = ohne.removesuffix(TESTKOPIE)
    name, abhilfe, kurz_ = CLIENTS.get(kern) or (kern, *_NEUSTART)
    return name + (", Testkopie" if kern != ohne else "") + (", Add-in „Senden & S/MIME“" if ohne != client else ""), abhilfe, kurz_


def client_name(client: str) -> str:
    return _client(client)[0]


def abhilfe(client: str) -> str:
    """Was der Nutzer tut, damit dieses Outlook den heutigen Code lädt."""
    return _client(client)[1]


_DU = {"Outlook neu starten": "Beende Outlook ganz und starte es neu.",
       "Outlook-App neu öffnen": "Beende die Outlook-App ganz und öffne sie neu.",
       "Outlook neu laden": "Lade im Browser die Seite neu. Das neue Outlook beendest du und startest es neu."}


def abhilfe_du(client: str) -> str:
    """Dasselbe wie `abhilfe`, als Anleitung für den Mitarbeiter im Aufgabenbereich."""
    return _DU[_client(client)[2]]


def abhilfe_kurz(client: str) -> str:
    return _client(client)[2]


def satz_veraltet(z: dict) -> str:
    """Der Befund zu EINEM Outlook mit altem Code. Beide Zahlen gelten für den Tag der Meldung: `gateway` ist die
    Fassung, die das Gateway DAMALS hatte, nicht die heutige — deshalb steht das Datum im selben Satz."""
    # Outlook nennt Add-ins den Rechnernamen nicht: Uhrzeit und IP-Adresse sind alles, woran sich das Gerät finden lässt.
    woher = f" Gemeldet um {settings_store.ortszeit(z['zuletzt'])[11:16]} von der IP-Adresse {z['ip']}." if z.get("ip") else ""
    return (f"Outlook ({client_name(z['client'])}) führte am {settings_store.ortsdatum(z['zuletzt'])[:6]} noch Code "
            f"der Fassung {z['js']} aus, das Gateway hatte da schon {z['gateway']}.{woher}")


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _gateway() -> str:
    import config
    return str(config.VERSION)


def _tupel(v) -> tuple[int, ...] | None:
    """Reihenfolge wie in der Update-Prüfung (1.18.7 < 1.19.0-beta.1 < 1.19.0); None, wenn unlesbar."""
    import update_core
    t = update_core._version_tuple(v)
    return None if t == (0,) else t


def fassung_bereinigt(js) -> str:
    """Fassung der Laufzeit, wie der Client sie meldet: X.Y.Z oder X.Y.Z-beta.N, von allem anderen nur Ziffern
    und Punkte. Eine Stelle für Messung und Protokoll."""
    if re.fullmatch(r"[0-9]{1,5}(\.[0-9]{1,5}){2}-beta\.[0-9]{1,5}", str(js or "")):
        return str(js)
    return "".join(z for z in str(js or "") if z.isascii() and (z.isdigit() or z == "."))[:20]


def _schluessel(adresse: str) -> str:
    """Postfach-Eintrag der Konfiguration (Haupt- oder Nebenadresse); leer, wenn das
    Gateway das Postfach nicht betreut."""
    import mailbox_match
    a = (adresse or "").strip().lower()
    if not a or "@" not in a or len(a) > 254:
        return ""
    return mailbox_match.match_sender_key(settings_store.get("MAILBOX_CONFIG") or {}, a) or ""


def anzeige(postfach: str) -> str:
    """Adresse zum Eintrag, unter dem gemessen wurde (meist die ExchangeGuid, nach der niemand sucht). Ein nicht mehr
    aktiviertes Postfach kennt noch die Postfachliste aus Exchange (nur der Zwischenspeicher); sonst bleibt die Kennung."""
    if "@" in postfach:
        return postfach
    e = (settings_store.get("MAILBOX_CONFIG") or {}).get(postfach)
    if isinstance(e, dict) and e.get("primary"):
        return str(e["primary"])
    import exo_mailboxes
    return str((exo_mailboxes.eintrag_per_guid(postfach) or {}).get("primary") or postfach)


def betreut(adresse: str) -> bool:
    """Wird für dieses Postfach überhaupt gemessen?"""
    return bool(_schluessel(adresse))


_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS laufzeit (
           postfach TEXT NOT NULL, client TEXT NOT NULL,
           js TEXT NOT NULL, gateway TEXT NOT NULL, zuletzt TEXT NOT NULL,
           PRIMARY KEY (postfach, client)) WITHOUT ROWID""",
    "CREATE INDEX IF NOT EXISTS laufzeit_zuletzt ON laufzeit (zuletzt)",
    # Postfächer, die wegen MAX_POSTFAECHER nicht aufgenommen wurden (Zähler für die Anzeige)
    """CREATE TABLE IF NOT EXISTS nicht_gemessen (
           postfach TEXT PRIMARY KEY, zuletzt TEXT NOT NULL) WITHOUT ROWID""",
    # Erste Meldung je Generation des Verfassen-Manifests: Beginn der Frist in addin_umstieg
    """CREATE TABLE IF NOT EXISTS generation_erste (
           gen INTEGER PRIMARY KEY, erste TEXT NOT NULL)""",
    # Zuletzt benutzt, je Postfach und Add-in (verfassen | knopf | senden). Ohne Verfall: „seit dem Hochladen benutzt“
    # soll nicht sinken, nur weil jemand länger im Urlaub ist.
    """CREATE TABLE IF NOT EXISTS benutzt (
           postfach TEXT NOT NULL, art TEXT NOT NULL, zuletzt TEXT NOT NULL,
           PRIMARY KEY (postfach, art)) WITHOUT ROWID""",
)
# Später dazugekommen. gen: Generation des Manifests im Postfach (ohne Angabe 1 — nur ältere Skripte melden
# keine); start_ms: letzte gemessene Startzeit oder NULL; ip: Adresse, von der die Meldung kam (leer = nicht bekannt).
_SPALTEN = {"gen": "INTEGER NOT NULL DEFAULT 1", "start_ms": "INTEGER", "ip": "TEXT NOT NULL DEFAULT ''"}
_sperre = threading.Lock()
_bereit: set[str] = set()
_init_sperre = threading.Lock()


_wal_einschalten = sqlite_basis.wal_einschalten      # gemeinsamer Baustein (Wiederholung bei „locked“)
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
                    da = {z[1] for z in con.execute("PRAGMA table_info(laufzeit)")}
                    for name, typ in _SPALTEN.items():
                        if name not in da:
                            con.execute(f"ALTER TABLE laufzeit ADD COLUMN {name} {typ}")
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


def _zahl(roh, hoechstens: int) -> int | None:
    """Zahl vom Client: nur Ziffern, begrenzt; sonst None."""
    t = str(roh if roh is not None else "")
    return min(int(t), hoechstens) if re.fullmatch(r"[0-9]{1,9}", t) else None


def gesehen(adresse: str, client: str, js, jetzt: datetime | None = None,
            gateway: str | None = None, gen=None, start_ms=None, ip: str = "") -> bool:
    """Ein Abruf eines Add-ins: `js` ist die Fassung der Laufzeit im Client.
    True = gespeichert. Ohne `js` (Laufzeit vor v1.15.x) wird nichts festgehalten —
    „unbekannt“ ist ehrlicher als ein erfundener Wert."""
    js = fassung_bereinigt(js)
    if not js or _tupel(js) is None:
        return False
    pf = _schluessel(adresse)
    if not pf:
        return False
    client = "".join(z for z in str(client or "unbekannt") if z.isascii() and (z.isalnum() or z in "._-"))[:30] \
        or "unbekannt"      # Platz für „OfficeOnline-test-senden“: gekürzt fehlte die Endung SENDEN
    jetzt = jetzt or _jetzt()
    benutzt(adresse, "senden" if client.endswith(SENDEN) else "verfassen", jetzt)
    gw = gateway or _gateway()
    heute = jetzt.date().isoformat()
    gen = _zahl(gen, 99) or 1
    start_ms = _zahl(start_ms, 600_000)
    erste_meldung = False
    with _verbinden() as con:
        alt = con.execute("SELECT js, gateway, zuletzt, gen, start_ms FROM laufzeit WHERE postfach=? AND client=?",
                          (pf, client)).fetchone()
        if (alt and alt[0] == js and alt[1] == gw and str(alt[2])[:10] == heute and alt[3] == gen
                and (start_ms is None or alt[4] is not None)):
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
                                        "gemessen (Zähler im Postfach-Status)", MAX_POSTFAECHER, anzeige(pf))
                        return False
                elif bekannt >= MAX_CLIENTS:
                    con.execute("ROLLBACK")
                    return False
            con.execute(
                "INSERT INTO laufzeit (postfach, client, js, gateway, zuletzt, gen, start_ms, ip) VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT (postfach, client) DO UPDATE SET js=excluded.js, gateway=excluded.gateway, "
                "zuletzt=excluded.zuletzt, gen=excluded.gen, start_ms=COALESCE(excluded.start_ms, start_ms), ip=excluded.ip",
                (pf, client, js, gw, jetzt.isoformat(), gen, start_ms, str(ip or "")[:45]))
            if gen > 1 and not client.endswith(SENDEN):
                erste_meldung = con.execute("INSERT OR IGNORE INTO generation_erste (gen, erste) VALUES (?,?)",
                                            (gen, jetzt.isoformat())).rowcount > 0
            con.execute("DELETE FROM nicht_gemessen WHERE postfach=?", (pf,))
            _pflegen(con, jetzt)
            con.execute("COMMIT")
        except Exception:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
    if erste_meldung:
        import addin_verteilung
        addin_verteilung.durch_postfach_belegt("verfassen", jetzt)
    return True


def benutzt(adresse: str, art: str, jetzt: datetime | None = None) -> None:
    """Outlook hat das Add-in `art` in diesem Postfach geladen. Geschrieben wird höchstens einmal am Tag, dazu beim ersten
    Mal nach dem Hochladen einer Fassung — sonst fehlte ein Postfach, das am selben Tag schon vorher aktiv war."""
    import addin_verteilung
    pf = _schluessel(adresse)
    if not pf:
        return
    zeit = (jetzt or _jetzt()).isoformat()
    seit = str(addin_verteilung.katalog(art).get("gesehen") or "")[:19]
    try:
        with _verbinden() as con:
            alt = con.execute("SELECT zuletzt FROM benutzt WHERE postfach=? AND art=?", (pf, art)).fetchone()
            if alt and alt[0][:10] == zeit[:10] and alt[0][:19] >= seit:
                return
            con.execute("INSERT INTO benutzt (postfach, art, zuletzt) VALUES (?,?,?) "
                        "ON CONFLICT (postfach, art) DO UPDATE SET zuletzt=excluded.zuletzt", (pf, art, zeit))
    except sqlite3.Error as exc:
        log.warning("Add-in-Laufzeit: Benutzung nicht vermerkt: %s", exc)


def benutzt_seit(art: str, seit: str) -> set[str]:
    """Postfächer (Schlüssel der Konfiguration), in denen Outlook das Add-in seit `seit` (ISO, UTC) geladen hat."""
    with _verbinden() as con:
        return {z[0] for z in con.execute("SELECT postfach FROM benutzt WHERE art=? AND substr(zuletzt,1,19) >= ?",
                                          (art, str(seit)[:19]))}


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
    {"zeilen": {Postfach: [(client, js, gateway, zuletzt, start_ms, ip, gen)]}, "schluessel": {Adresse: Konfigurationsschlüssel}}.
    Je Postfach einzeln abzurufen baute den Schlüsselindex der Konfiguration und eine
    Datenbankverbindung jedes Mal neu — Aufwand quadratisch in der Zahl der Postfächer.
    Wird an `stand_je_client(..., bestand=)` gegeben."""
    import mailbox_match
    jetzt = jetzt or _jetzt()
    with _verbinden() as con:
        rows = con.execute("SELECT postfach, client, js, gateway, zuletzt, start_ms, ip, gen FROM laufzeit WHERE zuletzt >= ?",
                           (_grenze(jetzt),)).fetchall()
    zeilen: dict[str, list] = {}
    for pf, *rest in rows:
        zeilen.setdefault(pf, []).append(tuple(rest))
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
            rows = con.execute("SELECT client, js, gateway, zuletzt, start_ms, ip, gen FROM laufzeit WHERE postfach=? AND zuletzt >= ?",
                               (pf, _grenze(jetzt))).fetchall()
    zeilen = []
    for client, js, gw, zuletzt, start_ms, ip, gen in rows:
        if client.endswith(SENDEN) != (art == "senden"):
            continue
        if art == "senden":
            client = client[:-len(SENDEN)]
        zeilen.append({"client": client, "js": js, "gateway": gw, "zuletzt": zuletzt,
                       "start_ms": start_ms, "ip": ip, "gen": gen, "lage": lage(js, gw, heute)})
    zeilen.sort(key=lambda z: z["zuletzt"], reverse=True)
    return zeilen


def veraltet(adresse: str, jetzt: datetime | None = None) -> list[dict]:
    return [z for z in stand_je_client(adresse, jetzt) if z["lage"] == VERALTET]


def kurz(zeilen: list[dict]) -> str:
    """„PC 1.15.67, Web 1.15.87“ — für die Statuszeile."""
    return ", ".join(f"{z['client']} {z['js']}" for z in zeilen)


def umgestellt(ziel: int) -> set[str]:
    """Postfächer (Schlüssel der Konfiguration), die das Verfassen-Add-in in der Generation `ziel` gemeldet haben."""
    with _verbinden() as con:
        return {z[0] for z in con.execute("SELECT DISTINCT postfach FROM laufzeit WHERE gen >= ? AND client NOT LIKE ?", (ziel, "%" + SENDEN))}


def generationen(ziel: int, jetzt: datetime | None = None) -> dict:
    """{aktiv, umgestellt, gemeldet, erste, ohne: [{adresse, clients}]}: Welche aktiven Postfächer (in den letzten
    AUFBEWAHRUNG_TAGE Tagen gemeldet) nutzen das Verfassen-Manifest der Generation `ziel`? Ein Postfach zählt erst
    als umgestellt, wenn JEDER seiner Clients es meldet. `gemeldet`: Postfächer, die es mit mindestens einem Client
    nutzen; `erste`: Zeitpunkt der ersten solchen Meldung (bleibt stehen, auch wenn sie erneuert wird)."""
    jetzt = jetzt or _jetzt()
    with _verbinden() as con:
        rows = con.execute("SELECT postfach, client, gen FROM laufzeit WHERE zuletzt >= ? ORDER BY postfach, client",
                           (_grenze(jetzt),)).fetchall()
        erste = con.execute("SELECT erste FROM generation_erste WHERE gen = ?", (ziel,)).fetchone()
    je_pf: dict[str, list[str]] = {}
    neu: set[str] = set()
    for pf, client, gen in rows:
        if client.endswith(SENDEN):
            continue
        alt = je_pf.setdefault(pf, [])
        if gen < ziel:
            alt.append(client)
        else:
            neu.add(pf)
    ohne = [{"adresse": pf, "clients": c} for pf, c in je_pf.items() if c]
    return {"aktiv": len(je_pf), "umgestellt": len(je_pf) - len(ohne), "ohne": ohne,
            "gemeldet": len(neu), "erste": erste[0] if erste else ""}


def uebersicht(jetzt: datetime | None = None) -> dict:
    """{postfaecher: N, eintraege: [...], gateway, tage, nicht_gemessen} — Postfächer, bei denen
    mindestens ein Client beim letzten Abruf veralteten Code ausführte, neueste zuerst."""
    jetzt = jetzt or _jetzt()
    heute = _gateway()
    with _verbinden() as con:
        rows = con.execute("SELECT postfach, client, js, gateway, zuletzt, ip FROM laufzeit WHERE zuletzt >= ?",
                           (_grenze(jetzt),)).fetchall()
        n_nicht = con.execute("SELECT COUNT(*) FROM nicht_gemessen WHERE zuletzt >= ?",
                              (_grenze(jetzt),)).fetchone()[0]
    je_pf: dict[str, list[dict]] = {}
    for pf, c, js, gw, zuletzt, ip in rows:
        if lage(js, gw, heute) == VERALTET:
            je_pf.setdefault(pf, []).append({"client": c, "js": js, "gateway": gw, "zuletzt": zuletzt, "ip": ip})
            je_pf[pf][-1]["satz"] = satz_veraltet(je_pf[pf][-1])
    zeilen = []
    for pf, alt in je_pf.items():
        alt.sort(key=lambda z: z["zuletzt"], reverse=True)
        zeilen.append({"adresse": pf, "clients": alt, "zuletzt": alt[0]["zuletzt"]})
    zeilen.sort(key=lambda z: z["zuletzt"], reverse=True)
    return {"postfaecher": len(zeilen), "eintraege": [{**z, "adresse": anzeige(z["adresse"])} for z in zeilen[:20]], "gateway": heute,
            "tage": AUFBEWAHRUNG_TAGE, "nicht_gemessen": n_nicht, "grenze": MAX_POSTFAECHER}
