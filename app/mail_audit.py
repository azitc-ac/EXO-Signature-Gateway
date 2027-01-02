"""
Per-message audit log stored in SQLite.

Each processed SMTP transaction writes one row. The log is queried by the
dashboard to show details behind the aggregate stats numbers.

Storage: /app/data/mail_audit.db
Retention: configurable via NACHWEIS_RETENTION_DAYS (default 90), pruned on startup and daily (scheduler).
"""

import json
import logging
import re
import sqlite3
import secure_io
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import config
import mail_trace
import probelauf
import smime_spur

log = logging.getLogger(__name__)

DB_PATH = Path(config.DATA_DIR) / "mail_audit.db"
_lock = threading.Lock()
_initialised = False


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    # SQLite legt die Datei mit der umask des Prozesses an (im Container 644).
    # `harden_tree()` beim Start räumt das auf — eine zur Laufzeit ENTSTEHENDE
    # Datenbank bliebe bis zum nächsten Neustart mitlesbar.
    secure_io.harden_file(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    global _initialised
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _lock, _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS mail_log (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                ts            TEXT    NOT NULL,
                sender        TEXT,
                recipients    TEXT,
                subject       TEXT,
                message_id    TEXT,
                action        TEXT,
                size_bytes    INTEGER,
                processing_ms INTEGER,
                error         TEXT,
                relay_ip      TEXT,
                relay_id      TEXT,
                tls           INTEGER,
                smime         TEXT
            )
        """)
        # Bestands-DBs kennen die Spalten noch nicht — `CREATE TABLE IF NOT EXISTS`
        # legt sie nicht nachtraeglich an. Ohne diese Wanderung schluege jeder
        # INSERT mit relay_ip/relay_id fehl (und der Relay-Filter faende nie etwas).
        # relay_ip = Quell-IP (IP-Relay), relay_id = authentifizierte Sende-Identitaet
        # (Submission 587); je nach Auth-Stufe ist mal das eine, mal das andere die
        # aussagekraeftige Groesse.
        spalten = {r["name"] for r in conn.execute("PRAGMA table_info(mail_log)")}
        if "relay_ip" not in spalten:
            conn.execute("ALTER TABLE mail_log ADD COLUMN relay_ip TEXT")
        if "relay_id" not in spalten:
            conn.execute("ALTER TABLE mail_log ADD COLUMN relay_id TEXT")
        # Nur bei Relay-Post: 1 = mit STARTTLS, 0 = Klartext, NULL = nicht erfasst (Exchange-Weg, ältere Zeilen)
        if "tls" not in spalten:
            conn.execute("ALTER TABLE mail_log ADD COLUMN tls INTEGER")
        # Benutzte Zertifikate als JSON (smime_spur); NULL = kein S/MIME oder ältere Zeile
        if "smime" not in spalten:
            conn.execute("ALTER TABLE mail_log ADD COLUMN smime TEXT")
        # Interne Kennung der Mail (mail_trace, „[mail:…]“ im technischen Protokoll); verknüpft mit der Tabelle
        # `zustellung` (zustellnachweis.py). NULL = ältere Zeile.
        if "kennung" not in spalten:
            conn.execute("ALTER TABLE mail_log ADD COLUMN kennung TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_kennung ON mail_log(kennung)")
        import zustellnachweis
        zustellnachweis.init_tabelle(conn)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ts     ON mail_log(ts)")
        # (action, ts) statt action allein: Mit dem einfachen Index läse eine Abfrage „diese Aktion in diesem
        # Zeitraum“ ALLE Zeilen der Aktion. Der zusammengesetzte deckt den einfachen mit ab.
        conn.execute("CREATE INDEX IF NOT EXISTS idx_action_ts ON mail_log(action, ts)")
        conn.execute("DROP INDEX IF EXISTS idx_action")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sender ON mail_log(sender)")
        # Der Relay-Filter fragt "relay_ip gesetzt?" — ein Index darauf haelt die
        # gefilterte Protokollansicht schnell, auch wenn Relay-Post die Ausnahme ist.
        conn.execute("CREATE INDEX IF NOT EXISTS idx_relay  ON mail_log(relay_ip)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS graph_api_calls (
                app_id  TEXT    NOT NULL,
                date    TEXT    NOT NULL,
                hour    INTEGER NOT NULL,
                count   INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (app_id, date, hour)
            )
        """)
    _initialised = True
    log.info("mail_audit: DB ready at %s", DB_PATH)


@probelauf.ohne_wirkung()
def log_event(
    *,
    sender: str,
    recipients: list[str],
    subject: str,
    message_id: str,
    action: str,
    size_bytes: int = 0,
    processing_ms: int = 0,
    error: str | None = None,
    relay_ip: str = "",
    relay_id: str = "",
    tls: bool | None = None,
    smime: list[dict] | None = None,
    kennung: str | None = None,
) -> None:
    if not _initialised:
        log.warning("mail_audit: log_event(%s) dropped — DB not yet initialised", action)
        return
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        with _lock, _conn() as conn:
            conn.execute(
                "INSERT INTO mail_log "
                "(ts, sender, recipients, subject, message_id, action, size_bytes, processing_ms, error, relay_ip, relay_id, tls, smime, "
                "kennung) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    ts,
                    sender,
                    json.dumps(recipients, ensure_ascii=False),
                    subject,
                    message_id,
                    action,
                    size_bytes,
                    processing_ms,
                    error,
                    relay_ip or None,
                    relay_id or None,
                    None if tls is None else int(bool(tls)),
                    json.dumps(smime[:smime_spur.HOECHSTENS] + ([{"weitere": len(smime) - smime_spur.HOECHSTENS}]
                                                                if len(smime) > smime_spur.HOECHSTENS else []),
                               ensure_ascii=False) if smime else None,
                    (kennung if kennung is not None else mail_trace.lang()) or None,
                ),
            )
    except Exception as exc:
        log.warning("mail_audit: write failed: %s", exc)


def _utc(lokal: datetime, zone) -> str:
    return lokal.replace(tzinfo=zone).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def zeitraum_utc(date: str, zone=None, stunde: int | None = None) -> tuple[str, str]:
    """UTC-Grenzen [start, ende) von Tag/Monat/Jahr (YYYY-MM-DD | YYYY-MM | YYYY)
    in der ANZEIGE-Zeitzone, wahlweise nur einer lokalen Stunde des Tags.

    Lokal wie Peak und Stundenansicht, damit ein Klick auf „Mail-Peak 10 Uhr“
    genau diese lokale Stunde zeigt. Die Tageszahlen (stats) zählen ebenfalls
    lokal."""
    if zone is None:
        import settings_store
        zone = settings_store.anzeige_zone()
    if len(date) == 10:
        beginn = datetime.strptime(date, "%Y-%m-%d")
        if stunde is not None:
            beginn = beginn.replace(hour=stunde)
            ende = beginn + timedelta(hours=1)
        else:
            ende = beginn + timedelta(days=1)
    elif len(date) == 7:
        y, m = int(date[:4]), int(date[5:])
        beginn = datetime(y, m, 1)
        ende = datetime(y + 1, 1, 1) if m == 12 else datetime(y, m + 1, 1)
    else:
        beginn, ende = datetime(int(date), 1, 1), datetime(int(date) + 1, 1, 1)
    return _utc(beginn, zone), _utc(ende, zone)


def _add_date_condition(date: str, conditions: list, params: list,
                        stunde: int | None = None) -> None:
    """Zeitbereich (lokal, siehe zeitraum_utc) als Bedingung auf mail_log.ts (UTC)."""
    if len(date) not in (4, 7, 10):
        return
    start, ende = zeitraum_utc(date, stunde=stunde)
    conditions.append("ts >= ? AND ts < ?")
    params += [start, ende]


def _filter(date, date_from, date_to, action, sender, nur_relay, relay_ip,
            stunde=None) -> tuple[str, list]:
    conditions: list[str] = []
    params: list = []
    if date:
        _add_date_condition(date, conditions, params, stunde)
    elif date_from or date_to:
        if date_from:
            conditions.append("ts >= ?")
            params.append(zeitraum_utc(date_from)[0])
        if date_to:
            conditions.append("ts < ?")
            params.append(zeitraum_utc(date_to)[1])
    liste = aktionen(action)
    if len(liste) == 1:
        conditions.append("action = ?")
        params.append(liste[0])
    elif liste:
        conditions.append("action IN (" + ",".join("?" * len(liste)) + ")")
        params += list(liste)
    if sender:
        conditions.append("sender = ?")
        params.append(sender)
    if relay_ip:
        conditions.append("relay_ip = ?")
        params.append(relay_ip)
    elif nur_relay:
        # Relay-Post ist beides: IP-Relay (relay_ip) UND authentifizierte
        # Submission (relay_id). Der relay-fokussierte Filter erfasst beide.
        conditions.append("((relay_ip IS NOT NULL AND relay_ip != '') "
                          "OR (relay_id IS NOT NULL AND relay_id != ''))")
    return ("WHERE " + " AND ".join(conditions)) if conditions else "", params


def query_events(
    *,
    date: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    action: str | None = None,
    sender: str | None = None,
    nur_relay: bool = False,
    relay_ip: str | None = None,
    stunde: int | None = None,
    limit: int = 200,
    offset: int = 0,
) -> list[dict]:
    """Return events as a list of dicts, newest first. `action` darf eine
    Gruppe („@verarbeitet“) oder Liste („a,b“) sein; `stunde` (lokal) grenzt
    einen Tag auf eine Stunde ein."""
    if not _initialised:
        return []
    where, params = _filter(date, date_from, date_to, action, sender, nur_relay, relay_ip, stunde)
    params += [limit, offset]
    try:
        with _conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM mail_log {where} ORDER BY ts DESC LIMIT ? OFFSET ?",
                params,
            ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
        log.warning("mail_audit: query failed: %s", exc)
        return []


# Suche im Reiter „Mails“. Gelesen wird in Tagesscheiben, neueste zuerst: Jede Scheibe ist eine eigene, kurze Abfrage.
# Ein Lesevorgang über den ganzen Zeitraum hielte die Datenbank gesperrt, solange er läuft — und so lange könnte
# log_event() im Mailpfad nicht schreiben.
SUCHE_BUDGET_S = 2.0
_MARKE_RE = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\|(\d{1,18})")
_ZEIT = "%Y-%m-%dT%H:%M:%SZ"


def _suchbedingung(conn: sqlite3.Connection, text: str) -> tuple[list[str], list]:
    """Jedes Wort muss im Absender, in den Empfängern oder im Betreff vorkommen; Groß-/Kleinschreibung egal."""
    bed: list[str] = []
    params: list = []
    felder = ("sender", "recipients", "subject")
    for wort in text.split():
        if wort.isascii():
            muster = "%" + wort.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            bed.append("(" + " OR ".join(f"{f} LIKE ? ESCAPE '\\'" for f in felder) + ")")
            params += [muster] * len(felder)
        else:
            # LIKE vergleicht nur ASCII ohne Groß-/Kleinschreibung — „Ä“ und „ä“ wären verschieden.
            conn.create_function("falten", 1, lambda x: (x or "").casefold(), deterministic=True)
            bed.append("(" + " OR ".join(f"instr(falten({f}), ?) > 0" for f in felder) + ")")
            params += [wort.casefold()] * len(felder)
    return bed, params


def suchen(*, text: str = "", date: str = "", date_from: str = "", date_to: str = "", action: str = "",
           stunde: int | None = None, vor: str = "", limit: int = 100,
           budget_s: float | None = None) -> dict:
    """Mails für den Reiter „Mails“, neueste zuerst, seitenweise über eine Marke statt über OFFSET.

    {events, weiter, durchsucht_ab}: `weiter` ist die Marke der nächsten Seite ("" = nichts mehr). Ist die Zeit
    abgelaufen, bevor die Seite voll ist, nennt `durchsucht_ab` den Zeitpunkt (UTC), bis zu dem gesucht wurde;
    mit `weiter` geht es dort weiter. Sonst ist `durchsucht_ab` leer."""
    leer = {"events": [], "weiter": "", "durchsucht_ab": ""}
    if not _initialised:
        return leer
    budget_s = SUCHE_BUDGET_S if budget_s is None else budget_s
    beginn = time.monotonic()
    von, bis = "", "9999"
    if date:
        von, bis = zeitraum_utc(date, stunde=stunde)
    else:
        if date_from:
            von = zeitraum_utc(date_from)[0]
        if date_to:
            bis = zeitraum_utc(date_to)[1]
    marke = _MARKE_RE.fullmatch(vor or "")
    events: list[dict] = []
    conn = _conn()
    try:
        grenzen = conn.execute("SELECT (SELECT MIN(ts) FROM mail_log), (SELECT MAX(ts) FROM mail_log)").fetchone()
        if not grenzen[0]:
            return leer
        nach_letzter = (datetime.strptime(grenzen[1], _ZEIT) + timedelta(seconds=1)).strftime(_ZEIT)
        von, bis = max(von, grenzen[0]), min(bis, nach_letzter)
        where, fest = _filter(None, None, None, action, None, False, None)
        bed, worte = _suchbedingung(conn, text)
        zusatz = "".join(f" AND {b}" for b in ([where[len("WHERE "):]] if where else []) + bed)
        if marke:
            bis = min(bis, (datetime.strptime(marke[1], _ZEIT) + timedelta(seconds=1)).strftime(_ZEIT))
            zusatz += " AND (ts < ? OR id < ?)"
            worte = worte + [marke[1], int(marke[2])]
        while bis > von:
            ab = max(von, (datetime.strptime(bis, _ZEIT) - timedelta(days=1)).strftime(_ZEIT))
            fehlt = limit + 1 - len(events)
            rows = conn.execute(
                f"SELECT * FROM mail_log WHERE ts >= ? AND ts < ?{zusatz} ORDER BY ts DESC, id DESC LIMIT ?",
                [ab, bis, *fest, *worte, fehlt]).fetchall()
            events += [dict(r) for r in rows]
            if len(events) > limit:
                letzte = events[limit - 1]
                return {"events": events[:limit], "weiter": f"{letzte['ts']}|{letzte['id']}", "durchsucht_ab": ""}
            bis = ab
            if bis > von and time.monotonic() - beginn > budget_s:
                return {"events": events, "weiter": f"{bis}|0", "durchsucht_ab": bis}
        return {"events": events, "weiter": "", "durchsucht_ab": ""}
    finally:
        conn.close()


def von_domaene_im_zeitraum(domain: str, von_iso: str, bis_iso: str,
                            limit: int = 200) -> tuple[list[dict], int]:
    """Mails mit Absender @*domain* zwischen *von_iso* und *bis_iso* (UTC, ISO),
    neueste zuerst, höchstens *limit* — und die Gesamtzahl. Für den Abgleich der
    DMARC-Befunde mit dem eigenen Protokoll (dmarc_berichte.protokoll_abgleich)."""
    if not _initialised or not domain:
        return [], 0
    muster = "%@" + domain.lower().replace("\\", "").replace("%", "").replace("_", "\\_")
    bed = "lower(sender) LIKE ? ESCAPE '\\' AND ts >= ? AND ts < ?"
    try:
        with _conn() as conn:
            n = conn.execute(f"SELECT COUNT(*) FROM mail_log WHERE {bed}",
                             (muster, von_iso, bis_iso)).fetchone()[0]
            rows = conn.execute(
                f"SELECT ts, sender, recipients, subject, action FROM mail_log WHERE {bed} "
                "ORDER BY ts DESC LIMIT ?", (muster, von_iso, bis_iso, limit)).fetchall()
        return [dict(r) for r in rows], n
    except Exception as exc:                                  # noqa: BLE001
        log.warning("mail_audit: Abgleich fehlgeschlagen: %s", exc)
        return [], 0


def count_events(
    *,
    date: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    action: str | None = None,
    sender: str | None = None,
    nur_relay: bool = False,
    relay_ip: str | None = None,
    stunde: int | None = None,
) -> int:
    if not _initialised:
        return 0
    where, params = _filter(date, date_from, date_to, action, sender, nur_relay, relay_ip, stunde)
    try:
        with _conn() as conn:
            return conn.execute(
                f"SELECT COUNT(*) FROM mail_log {where}", params
            ).fetchone()[0]
    except Exception as exc:
        log.warning("mail_audit: count failed: %s", exc)
        return 0


def gibt_es(message_id: str, action: str, minuten: int) -> bool:
    """Gibt es in den letzten `minuten` eine Zeile mit dieser Kennung und Aktion?"""
    if not _initialised or not message_id:
        return False
    ab = (datetime.now(timezone.utc) - timedelta(minutes=minuten)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with _conn() as conn:
        return conn.execute("SELECT 1 FROM mail_log WHERE message_id = ? AND action = ? AND ts >= ? LIMIT 1",
                            (message_id, action, ab)).fetchone() is not None


def avg_processing_ms(since_iso: str) -> float | None:
    """Return average processing_ms for rows with ts >= since_iso, or None if no rows."""
    if not _initialised:
        return None
    try:
        with _conn() as conn:
            row = conn.execute(
                "SELECT AVG(processing_ms) FROM mail_log WHERE ts >= ? AND processing_ms > 0",
                (since_iso,),
            ).fetchone()
        val = row[0] if row else None
        return round(val, 1) if val is not None else None
    except Exception as exc:
        log.warning("mail_audit: avg_processing_ms failed: %s", exc)
        return None


def _lokaler_tag(date: str, zone=None) -> tuple[str, str, object]:
    """UTC-Grenzen [start, ende) des Kalendertags *date* (YYYY-MM-DD) in der
    Anzeige-Zeitzone. mail_log.ts ist UTC; ohne diese Umrechnung erschien die
    Stunde 9 UTC als „9–10 Uhr“, obwohl es in Berlin 10–11 Uhr war."""
    if zone is None:
        import settings_store
        zone = settings_store.anzeige_zone()
    beginn = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=zone)
    ende = (beginn + timedelta(days=1)).replace(tzinfo=zone)
    f = "%Y-%m-%dT%H:%M:%SZ"
    return (beginn.astimezone(timezone.utc).strftime(f),
            ende.astimezone(timezone.utc).strftime(f), zone)


def _stunden_lokal(date: str, zone=None) -> dict[int, list]:
    """Mails des lokalen Tags *date*, nach LOKALER Stunde gruppiert:
    {stunde: [processing_ms, …]}."""
    start, ende, zone = _lokaler_tag(date, zone)
    with _conn() as conn:
        rows = conn.execute(
            # Eigene Post des Gateways (eigene_post.py) ist kein Postverkehr, den es bearbeitet hat.
            "SELECT ts, processing_ms FROM mail_log WHERE ts >= ? AND ts < ? AND (action IS NULL OR action != 'eigene_meldung')",
            (start, ende),
        ).fetchall()
    stunden: dict[int, list] = {}
    for ts, ms in rows:
        try:
            t = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        stunden.setdefault(t.astimezone(zone).hour, []).append(ms)
    return stunden


def peak_hour(date: str, zone=None) -> tuple[str, int] | None:
    """(Stunde "HH", Anzahl) der geschäftigsten LOKALEN Stunde am lokalen Tag
    *date* (YYYY-MM-DD, Anzeige-Zeitzone), oder None."""
    if not _initialised:
        return None
    try:
        stunden = _stunden_lokal(date, zone)
        if not stunden:
            return None
        h = max(sorted(stunden), key=lambda k: len(stunden[k]))
        return (f"{h:02d}", len(stunden[h]))
    except Exception as exc:
        log.warning("mail_audit: peak_hour failed: %s", exc)
        return None


def flush_graph_calls(records: list[tuple]) -> None:
    """Upsert Graph API call counts. records = [(app_id, date, hour, count)]."""
    if not _initialised or not records:
        return
    try:
        with _lock, _conn() as conn:
            conn.executemany(
                "INSERT INTO graph_api_calls (app_id, date, hour, count) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(app_id, date, hour) DO UPDATE SET count = excluded.count",
                records,
            )
    except Exception as exc:
        log.warning("mail_audit: flush_graph_calls failed: %s", exc)


def get_graph_calls_hours(app_id: str, date: str) -> list[int]:
    """Return 24-element list of call counts for app_id on date."""
    if not _initialised:
        return [0] * 24
    try:
        with _conn() as conn:
            rows = conn.execute(
                "SELECT hour, count FROM graph_api_calls WHERE app_id=? AND date=?",
                (app_id, date),
            ).fetchall()
        result = [0] * 24
        for r in rows:
            result[r["hour"]] = r["count"]
        return result
    except Exception as exc:
        log.warning("mail_audit: get_graph_calls_hours failed: %s", exc)
        return [0] * 24


def get_graph_calls_range(app_id: str, days: int) -> list[dict]:
    """Return [{date, total}] for the last N days, oldest first."""
    if not _initialised:
        return []
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
        with _conn() as conn:
            rows = conn.execute(
                "SELECT date, SUM(count) AS total FROM graph_api_calls "
                "WHERE app_id=? AND date >= ? GROUP BY date ORDER BY date",
                (app_id, cutoff),
            ).fetchall()
        return [{"date": r["date"], "total": r["total"]} for r in rows]
    except Exception as exc:
        log.warning("mail_audit: get_graph_calls_range failed: %s", exc)
        return []


def get_mail_hourly(date: str, zone=None) -> list[dict]:
    """Stundenwerte aus mail_log für den lokalen Tag *date* (Anzeige-Zeitzone),
    Stunden in Ortszeit."""
    if not _initialised:
        return []
    try:
        stunden = _stunden_lokal(date, zone)
        aus = []
        for h in sorted(stunden):
            ms = [m for m in stunden[h] if m is not None]
            pos = [m for m in ms if m > 0]
            aus.append({"hour": f"{h:02d}", "count": len(stunden[h]),
                        "avg_ms": int(sum(pos) / len(pos)) if pos else None,
                        "peak_ms": max(ms) if ms else None})
        return aus
    except Exception as exc:
        log.warning("mail_audit: get_mail_hourly failed: %s", exc)
        return []


# Kategorien, deren Detailzeilen laenger aufbewahrt werden als der uebrige,
# hochvolumige Postverkehr — genau die, hinter denen man in der Uebersicht spaeter
# noch nachsehen will: Krypto (S/MIME), Fehler/Abweisungen und die Warteschlange.
# Reine HTML-Signatur ("signed") und Durchlaeufe zaehlen NICHT dazu (Massenware,
# kurze Aufbewahrung). Diese Zeilen sind niedrigvolumig; sie lange zu halten kostet
# fast nichts (grobe Schaetzung: 100 Krypto-Mails/Tag * ~200 B * 730 Tage ~= 15 MB).
LANGZEIT_ACTIONS = (
    "smime_encrypted", "smime_signed", "smime_decrypted",     # Krypto
    "smime_signiert_empfangen", "smime_signiert_verschluesselt",
    "error", "fallback", "tenant_fremd", "relay_abgelehnt",   # Fehler/Abweisung
    "smime_encrypt_fehler", "smime_decrypt_fehler", "tenant_fehler", "ohne_zertifikat",
    "zustellfehler",
    "held",                                                    # Warteschlange
)


# Gruppen von Aktionen hinter je EINER Zahl der Übersicht: Zahl und Liste
# meinen damit dieselben Mails. Die Zähler dazu stehen
# in stats (siehe test_uebersicht_zahlen.py: je Gruppe Zähler ↔ Aktionen).
AKTIONSGRUPPEN: dict[str, tuple[str, ...]] = {
    # bearbeitet oder geprüft: Signatur, S/MIME, Portal, eingehende Prüfung
    "@verarbeitet": ("signed", "smime_signed", "smime_encrypted", "smime_signiert_verschluesselt",
                     "smime_decrypted", "smime_signiert_empfangen", "portal", "zustellfehler"),
    "@smime_signiert": ("smime_signed", "smime_signiert_verschluesselt"),
    "@smime_verschluesselt": ("smime_encrypted", "smime_signiert_verschluesselt"),
    # echte Ausfälle des Gateways (nicht: Bedienfälle wie fehlendes Zertifikat)
    # „fallback“ NICHT: ein Fallback-Fall schreibt zuerst „error“, dann
    # „fallback“ — die Mail stünde doppelt in der Liste.
    "@fehler": ("error", "smime_encrypt_fehler", "smime_decrypt_fehler",
                "tenant_fehler", "zustellfehler"),
}


# Ein Satz je Aktion für die Einzelheiten einer Mail (Protokolle → Mails). Den Grund im Einzelfall nennt die Spalte `error`.
ERKLAERUNG: dict[str, str] = {
    "signed": "Das Gateway hat die Signatur aus der Vorlage angehängt und die Mail zugestellt.",
    "smime_signed": "Das Gateway hat die Mail mit dem Zertifikat des Absenders signiert und zugestellt.",
    "smime_encrypted": "Das Gateway hat die Mail für die Empfänger verschlüsselt und zugestellt.",
    "smime_signiert_verschluesselt": "Das Gateway hat die Mail signiert, verschlüsselt und zugestellt.",
    "smime_decrypted": "Die Mail kam verschlüsselt an. Das Gateway hat sie entschlüsselt und zugestellt.",
    "smime_signiert_empfangen": "Die Mail kam signiert an. Das Gateway hat die Signatur geprüft.",
    "portal": "Ein Empfänger hat kein Zertifikat. Er bekam einen Link und liest die Nachricht im E-Mail-Portal.",
    "durchgereicht": "Das Gateway hat die Mail unverändert weitergegeben, ohne Signatur und S/MIME.",
    "eigene_meldung": "Diese Mail hat das Gateway selbst geschrieben, etwa eine Meldung, einen Bericht oder eine Nachricht des "
                      "E-Mail-Portals. Die Spalte daneben sagt, ob und auf welchem Weg sie hinausging.",
    "auto_submitted": "Automatische Mails gibt das Gateway unverändert weiter.",
    "calendar": "Termine und Einladungen gibt das Gateway unverändert weiter.",
    "internal_only_skip": "Das Gateway hat die Mail unverändert weitergegeben.",
    "nogw_durchgereicht": "Das Gateway hat die Mail unverändert weitergegeben.",
    "held": "Die Mail wartet unter Protokolle → Warteschlange auf deine Freigabe.",
    "fallback": "Beim Bearbeiten trat ein Fehler auf. Zugestellt wurde das Original.",
    "error": "Beim Bearbeiten trat ein Fehler auf, der Grund steht darunter. Steht dieselbe Mail auch mit „Fehler, Original "
             "zugestellt“ in der Liste, kam sie unbearbeitet an. Sonst hat der Absender eine Meldung bekommen, oder Exchange "
             "versucht es erneut. Beginnt der Grund mit 5, hat der Mailserver des Empfängers abgelehnt: Lass den Absender die "
             "Adresse prüfen.",
    "ohne_zertifikat": "Verschlüsselung war verlangt, aber ein Empfänger hat kein Zertifikat. Die Mail wurde nicht gesendet, der Absender hat eine Meldung bekommen.",
    "smime_encrypt_fehler": "Die Mail wurde nicht gesendet, damit nichts unverschlüsselt hinausgeht.",
    "zustellfehler": "Die Mail ist bearbeitet, ließ sich aber nicht zustellen. Sie wartet unter Protokolle → Warteschlange.",
    "duplikat_unterdrueckt": "Exchange hat dieselbe Mail noch einmal eingeliefert. Das Gateway hat sie kein zweites Mal zugestellt.",
}


def aktionen(action: str | None) -> tuple[str, ...]:
    """„@gruppe“ → ihre Aktionen; „a,b“ → (a, b); einzelne Aktion → (a,)."""
    if not action:
        return ()
    if action in AKTIONSGRUPPEN:
        return AKTIONSGRUPPEN[action]
    return tuple(a for a in action.split(",") if a)


def _cutoff_iso(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def prune_old_events(retention_days: int = 90, langzeit_days: int | None = None) -> int:
    """Alte Detailzeilen loeschen. Hochvolumige Zeilen (normale Signatur, Durchlauf)
    nach *retention_days*; die verdichtungswuerdigen Kategorien (LANGZEIT_ACTIONS)
    erst nach *langzeit_days* — damit die Klick-Liste hinter den Uebersichtszahlen
    fuer genau diese Faelle lange erhalten bleibt. `langzeit_days=None` faellt auf
    *retention_days* zurueck (altes Verhalten); nie kuerzer als *retention_days*.
    Gibt die Zahl geloeschter Zeilen zurueck."""
    if not _initialised:
        return 0
    langzeit_days = retention_days if langzeit_days is None else max(langzeit_days, retention_days)
    cutoff = _cutoff_iso(retention_days)
    lang_cutoff = _cutoff_iso(langzeit_days)
    ph = ",".join("?" * len(LANGZEIT_ACTIONS))
    try:
        with _lock, _conn() as conn:
            deleted = conn.execute(
                f"DELETE FROM mail_log WHERE ts < ? "
                f"AND (action IS NULL OR action NOT IN ({ph}))",
                (cutoff, *LANGZEIT_ACTIONS),
            ).rowcount
            deleted += conn.execute(
                f"DELETE FROM mail_log WHERE ts < ? AND action IN ({ph})",
                (lang_cutoff, *LANGZEIT_ACTIONS),
            ).rowcount
            # Zustellnachweis (zustellnachweis.py) lebt so lange wie die Zeile seiner Mail: Fehler und S/MIME
            # behalten ihn über die Langzeitfrist, alles andere nach der normalen Frist.
            weg = conn.execute(
                "DELETE FROM zustellung WHERE ts < ? OR (ts < ? AND kennung NOT IN "
                "(SELECT kennung FROM mail_log WHERE kennung IS NOT NULL))",
                (lang_cutoff, cutoff),
            ).rowcount
            if weg:
                log.info("mail_audit: %d Zeilen des Zustellnachweises gelöscht", weg)
        if deleted:
            log.info("mail_audit: pruned %d events (retention %d d, Langzeit %d d)",
                     deleted, retention_days, langzeit_days)
        return deleted
    except Exception as exc:
        log.warning("mail_audit: prune failed: %s", exc)
        return 0


def detail_zeitfenster() -> dict:
    """Pro action-Wert das Fenster (min_ts, max_ts) der NOCH vorhandenen
    Detailzeilen, plus "*" ueber alle. Grundlage fuer die Klickbarkeit der
    Uebersichtszahlen: die aggregierte Zahl ueberlebt das Pruning, die Zeilen
    dahinter nicht — also nur verlinken, wo noch Zeilen liegen."""
    if not _initialised:
        return {}
    try:
        with _conn() as conn:
            rows = conn.execute(
                "SELECT action, MIN(ts) AS mn, MAX(ts) AS mx FROM mail_log "
                "WHERE ts IS NOT NULL GROUP BY action"
            ).fetchall()
        fenster: dict = {}
        gmin = gmax = None
        for r in rows:
            if not r["mn"]:
                continue
            fenster[r["action"]] = (r["mn"], r["mx"])
            gmin = r["mn"] if gmin is None or r["mn"] < gmin else gmin
            gmax = r["mx"] if gmax is None or r["mx"] > gmax else gmax
        if gmin:
            fenster["*"] = (gmin, gmax)
        return fenster
    except Exception as exc:
        log.warning("mail_audit: detail_zeitfenster failed: %s", exc)
        return {}


def zeitraum_hat_detail(fenster: dict, action: str, date_str: str) -> bool:
    """Ueberlappt der Zeitraum (YYYY | YYYY-MM | YYYY-MM-DD) mit dem Fenster
    vorhandener Detailzeilen fuer *action* ("*" = alle)? Reine Zeichenketten-
    Vergleiche auf ISO-Zeitstempeln — lexikografisch = chronologisch."""
    if not action:
        return False
    if action == "*":
        w = fenster.get("*")
    else:
        teile = [fenster[a] for a in aktionen(action) if a in fenster]
        w = (min(t[0] for t in teile), max(t[1] for t in teile)) if teile else None
    if not w:
        return False
    mn, mx = w
    if len(date_str) == 4:          # Jahr
        start, end = f"{date_str}-01-01", f"{date_str}-12-31T23:59:59Z"
    elif len(date_str) == 7:        # Monat
        start, end = f"{date_str}-01", f"{date_str}-31T23:59:59Z"
    else:                           # Tag
        start, end = date_str, f"{date_str}T23:59:59Z"
    return mn <= end and mx >= start
