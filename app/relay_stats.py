"""Gateway-eigene Relay-Statistik: Volumen + Top-Absender/-Empfänger.

Getrennt von `relay_hosts.py`, das die Geräteliste führt: Die Statistik hat
einen eigenen Speicher und eigene Aufbewahrung.

Die Kacheln (`kacheln`) zählen wie das Dashboard des EXO SMTP Relay: gleitend über N × 24 Stunden, eine Mail je
positiv quittierter Einlieferung, jede andere Antwort auf eine Einlieferung zugelassener Geräte und Logins als
abgelehnt. Dafür steht in `empfang` der Zeitpunkt (ohne Adressen), nach FEIN_TAGE nur noch der Tag.

Alles andere verdichtet PRO TAG (nicht pro Mail): klein und retention-freundlich, und es
entsteht kein zweiter langlebiger Speicher voller einzelner Nachrichten. Die
Pro-Gerät-Zähler je Zeitfenster führt weiterhin `relay_hosts` (`tage`); hier
kommen Volumen (Bytes) und die Top-Listen dazu.

Rechte: 600, wie jede Datei mit potenziell personenbezogenen Adressen.
"""
from __future__ import annotations

import logging
import sqlite3
import secure_io
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import probelauf

log = logging.getLogger(__name__)

DB_PATH = Path(config.DATA_DIR) / "relay_stats.db"
FEIN_TAGE = 91                   # `empfang` sekundengenau; reicht für den 90-Tage-Zeitraum
AUFBEWAHRUNG_TAGE = 400          # wie relay_hosts, damit die 360-Tage-Sicht am Rand vollständig ist
_lock = threading.Lock()


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    secure_io.harden_file(DB_PATH)          # sonst 644 bis zum nächsten harden_tree
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS tage (
        ip     TEXT NOT NULL, tag TEXT NOT NULL,
        anzahl INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (ip, tag)) WITHOUT ROWID""")
    c.execute("""CREATE TABLE IF NOT EXISTS absender (
        absender TEXT NOT NULL, tag TEXT NOT NULL,
        anzahl INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (absender, tag)) WITHOUT ROWID""")
    c.execute("""CREATE TABLE IF NOT EXISTS empfaenger (
        empfaenger TEXT NOT NULL, tag TEXT NOT NULL,
        anzahl INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (empfaenger, tag)) WITHOUT ROWID""")
    # Volumen je Sende-Identität (Login), sofern die Einlieferung über Port 587
    # authentifiziert war. Getrennt von `ip`, weil sich ein Login mehrere Geräte
    # (IPs) teilen darf und die aussagekräftige Grösse dann die Identität ist.
    c.execute("""CREATE TABLE IF NOT EXISTS identitaet (
        identitaet TEXT NOT NULL, tag TEXT NOT NULL,
        anzahl INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (identitaet, tag)) WITHOUT ROWID""")
    # Wie und wohin eingeliefert wurde, je Gerät (art „ip“) und je Login (art „login“). Jede Mail hat eine IP;
    # Summen kommen deshalb nur aus „ip“. Eigene Tabelle: Tage vor ihrer Einführung sind „nicht erfasst“, nicht 0.
    # `tag` ist der Zeitpunkt (…T12:00:00Z), bei älteren und verdichteten Zeilen nur der Tag. Beide Formen lassen sich
    # mit einem Zeitpunkt vergleichen; der angeschnittene erste Tag zählt dann nicht mit.
    c.execute("""CREATE TABLE IF NOT EXISTS empfang (
        art TEXT NOT NULL, quelle TEXT NOT NULL, tag TEXT NOT NULL,
        tls INTEGER NOT NULL DEFAULT 0, klartext INTEGER NOT NULL DEFAULT 0,
        intern INTEGER NOT NULL DEFAULT 0, extern INTEGER NOT NULL DEFAULT 0,
        abgelehnt INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (art, quelle, tag)) WITHOUT ROWID""")
    c.execute("CREATE INDEX IF NOT EXISTS empfang_tag ON empfang (tag)")
    # Domänen-Routing / Hybrid-Koexistenz: an ein Next-Hop-Ziel (≠ EXO) geroutete
    # Post, je Ziel und Tag. `fehler` zählt die Transaktionen, die das Ziel nicht
    # annahm; `zuletzt` merkt den letzten Zeitpunkt (ISO) für „zuletzt aktiv".
    # Das Gateway reicht diese Post byte-genau durch — Betreff/Inhalt werden nicht
    # gelesen, deshalb hier nur Anzahl/Volumen/Ziel/Zeit, keine Absender/Empfänger.
    c.execute("""CREATE TABLE IF NOT EXISTS routing (
        ziel TEXT NOT NULL, tag TEXT NOT NULL,
        anzahl INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0,
        fehler INTEGER NOT NULL DEFAULT 0, zuletzt TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (ziel, tag)) WITHOUT ROWID""")
    # Einzelvorgänge derselben gerouteten Post — damit die Zahlen oben
    # aufklappbar sind („was war Sache"). Nur Umschlagdaten aus der SMTP-
    # Sitzung (MAIL FROM / RCPT TO), Grösse, Ergebnis und Fehlertext; Betreff
    # und Inhalt werden weiterhin nicht gelesen. `kennung` ist ein Präfix der
    # SHA-256 über die Bytes: Wiederholungen DERSELBEN Mail (Warteschlange,
    # Exchange-Kadenz) tragen dieselbe Kennung, ohne dass man hineinsieht.
    # Kürzer aufbewahrt als die Tagessummen (EREIGNIS_TAGE), weil Adressen.
    c.execute("""CREATE TABLE IF NOT EXISTS routing_ereignis (
        zeit TEXT NOT NULL, ziel TEXT NOT NULL, ok INTEGER NOT NULL,
        bytes INTEGER NOT NULL DEFAULT 0, absender TEXT NOT NULL DEFAULT '',
        empfaenger TEXT NOT NULL DEFAULT '', kennung TEXT NOT NULL DEFAULT '',
        fehler TEXT NOT NULL DEFAULT '')""")
    c.execute("CREATE INDEX IF NOT EXISTS routing_ereignis_zeit ON routing_ereignis (zeit)")
    return c


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _heute() -> str:
    return _jetzt().strftime("%Y-%m-%d")


def _seit(tage_zurueck: int) -> str:
    """Beginn eines gleitenden Zeitraums von N × 24 Stunden."""
    return (_jetzt() - timedelta(days=max(1, tage_zurueck))).strftime("%Y-%m-%dT%H:%M:%SZ")


def geht_nach_aussen(empfaenger: list[str]) -> bool | None:
    """Mindestens ein Empfänger außerhalb? None, solange die Postfachliste unbekannt ist (dann nicht zählen)."""
    import exo_mailboxes
    import smtp_relay
    adressen = exo_mailboxes.known_addresses()
    if not adressen:
        return None
    return any(not smtp_relay.ist_intern(e, adressen) for e in empfaenger)


EMPFANG_FELDER = ("tls", "klartext", "intern", "extern", "abgelehnt")


def _empfang_zaehlen(c: sqlite3.Connection, ip: str, login: str, felder: tuple[str, ...]) -> None:
    """`felder` um 1 erhöhen, je Gerät und (bei Anmeldung) je Login. Namen nur aus EMPFANG_FELDER."""
    felder = tuple(f for f in felder if f in EMPFANG_FELDER)
    if not felder:
        return
    for art, quelle in (("ip", ip), ("login", login)):
        if quelle:
            c.execute(f"INSERT INTO empfang (art, quelle, tag, {', '.join(felder)}) "
                      f"VALUES (?,?,?{',1' * len(felder)}) ON CONFLICT(art, quelle, tag) DO UPDATE SET "
                      + ", ".join(f"{f} = {f} + 1" for f in felder),
                      (art, quelle, _jetzt().strftime("%Y-%m-%dT%H:%M:%SZ")))


@probelauf.ohne_wirkung()
def merke_abgelehnt(ip: str, identitaet: str = "") -> None:
    """Eine Einlieferung eines zugelassenen Geräts oder Logins wurde nicht angenommen: Absender- oder Zielgrenze,
    oder ein Fehler bei der Verarbeitung (4xx/5xx auf DATA). Wiederholt das Gerät, zählt jeder Versuch."""
    try:
        with _lock, _conn() as c:
            _empfang_zaehlen(c, (ip or "").strip(), (identitaet or "").strip().lower()[:200], ("abgelehnt",))
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.merke_abgelehnt fehlgeschlagen: %s", exc)


def empfang(tage_zurueck: int = 30) -> dict:
    """{geraete: {ip: {...}}, logins: {login: {...}}, gesamt: {...}, erfasst_seit: Tag | ""} mit EMPFANG_FELDER."""
    ab = _seit(tage_zurueck)
    aus = {"geraete": {}, "logins": {}, "gesamt": dict.fromkeys(EMPFANG_FELDER, 0), "erfasst_seit": ""}
    try:
        with _conn() as c:
            for z in c.execute("SELECT art, quelle, " + ", ".join(f"SUM({f}) {f}" for f in EMPFANG_FELDER)
                               + " FROM empfang WHERE tag >= ? GROUP BY art, quelle", (ab,)):
                werte = {f: z[f] for f in EMPFANG_FELDER}
                aus["geraete" if z["art"] == "ip" else "logins"][z["quelle"]] = werte
                if z["art"] == "ip":
                    for f in EMPFANG_FELDER:
                        aus["gesamt"][f] += werte[f]
            aus["erfasst_seit"] = (c.execute("SELECT MIN(tag) t FROM empfang").fetchone()["t"] or "")[:10]
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.empfang fehlgeschlagen: %s", exc)
    return aus


def kacheln(tage_zurueck: int = 30, e: dict | None = None) -> dict:
    """Die Zahlen der Kacheln (static/relay_kacheln.js) — dieselben Definitionen wie im EXO SMTP Relay.

    Angenommen ist jede Mail mit bekannter Übertragung (tls + klartext). Für Tage vor der Einführung von `empfang`
    gilt der Tageszähler, sonst fielen sie weg. Geräte und Abweisungen zeigen den jetzigen Stand. `e`: schon gelesenes empfang()."""
    import relay_hosts
    e = e or empfang(tage_zurueck)
    g = e["gesamt"]
    frueher = 0
    try:
        with _conn() as c:
            frueher = c.execute("SELECT COALESCE(SUM(anzahl),0) FROM tage WHERE tag >= ? AND tag < ?",
                                (_seit(tage_zurueck), e["erfasst_seit"] or "9999")).fetchone()[0]
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.kacheln fehlgeschlagen: %s", exc)
    return {"zugestellt": g["tls"] + g["klartext"] + frueher, "tls": g["tls"], "klartext": g["klartext"],
            "extern": g["extern"], "abgelehnt": g["abgelehnt"],
            "geraete": len(relay_hosts.liste()), "abgewiesen": len(relay_hosts.abgewiesene())}


def erfasst_hinweis(tage_zurueck: int, seit: str) -> str:
    """Satz für die Oberfläche, solange der Zeitraum weiter zurückreicht als die Erfassung (`erfasst_seit`); sonst leer."""
    if not seit:
        return "TLS, Ziel und Ablehnungen werden ab jetzt gezählt."
    if seit <= _seit(tage_zurueck)[:10]:
        return ""
    return (f"TLS, Ziel und Ablehnungen werden seit dem {seit[8:]}.{seit[5:7]}.{seit[:4]} gezählt, "
            "frühere Tage sind darin nicht erfasst.")


@probelauf.ohne_wirkung()
def merke(ip: str, absender: str = "", empfaenger: list | None = None,
          bytes_: int = 0, identitaet: str = "", tls: bool | None = None, extern: bool | None = None) -> None:
    """Eine angenommene Relay-Mail verbuchen (Tag/Volumen + Absender-/Empfänger-
    Aggregat, bei Login-Einlieferung zusätzlich je Identität). Best-effort:
    Zählen darf den Mailfluss nie aufhalten."""
    ip = (ip or "").strip()
    tag = _heute()
    groesse = max(0, int(bytes_ or 0))
    absender = (absender or "").strip().lower()[:200]
    identitaet = (identitaet or "").strip().lower()[:200]
    ziele = [(e or "").strip().lower()[:200] for e in (empfaenger or []) if (e or "").strip()]
    try:
        with _lock, _conn() as c:
            if ip:
                c.execute("INSERT INTO tage (ip, tag, anzahl, bytes) VALUES (?,?,1,?) "
                          "ON CONFLICT(ip, tag) DO UPDATE SET anzahl = anzahl + 1, "
                          "bytes = bytes + excluded.bytes", (ip, tag, groesse))
            if absender:
                c.execute("INSERT INTO absender (absender, tag, anzahl, bytes) VALUES (?,?,1,?) "
                          "ON CONFLICT(absender, tag) DO UPDATE SET anzahl = anzahl + 1, "
                          "bytes = bytes + excluded.bytes", (absender, tag, groesse))
            if identitaet:
                c.execute("INSERT INTO identitaet (identitaet, tag, anzahl, bytes) VALUES (?,?,1,?) "
                          "ON CONFLICT(identitaet, tag) DO UPDATE SET anzahl = anzahl + 1, "
                          "bytes = bytes + excluded.bytes", (identitaet, tag, groesse))
            _empfang_zaehlen(c, ip, identitaet, tuple(
                f for f, gilt in (("tls", tls is True), ("klartext", tls is False),
                                  ("extern", extern is True), ("intern", extern is False)) if gilt))
            for ziel in ziele:
                c.execute("INSERT INTO empfaenger (empfaenger, tag, anzahl, bytes) VALUES (?,?,1,?) "
                          "ON CONFLICT(empfaenger, tag) DO UPDATE SET anzahl = anzahl + 1, "
                          "bytes = bytes + excluded.bytes", (ziel, tag, groesse))
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.merke fehlgeschlagen: %s", exc)


EREIGNIS_TAGE = 30              # Einzelvorgänge: so lange, wie die Ansicht reicht


@probelauf.ohne_wirkung()
def merke_routing(ziel: str, bytes_: int = 0, ok: bool = True, *,
                  absender: str = "", empfaenger: list | None = None,
                  inhalt: bytes = b"", fehler_text: str = "") -> None:
    """Eine an ein Next-Hop-Ziel (Hybrid) geroutete Transaktion verbuchen —
    Tagessumme UND Einzelvorgang. Best-effort: Zählen darf den Mailfluss nie
    aufhalten."""
    import hashlib
    ziel = (ziel or "").strip().lower()[:100]
    if not ziel:
        return
    tag = _heute()
    groesse = max(0, int(bytes_ or 0))
    fehler = 0 if ok else 1
    jetzt = _jetzt().strftime("%Y-%m-%dT%H:%M:%SZ")
    kennung = hashlib.sha256(inhalt).hexdigest()[:12] if inhalt else ""
    an = ", ".join((e or "").strip().lower() for e in (empfaenger or []) if (e or "").strip())[:1000]
    try:
        with _lock, _conn() as c:
            c.execute(
                "INSERT INTO routing (ziel, tag, anzahl, bytes, fehler, zuletzt) "
                "VALUES (?,?,1,?,?,?) "
                "ON CONFLICT(ziel, tag) DO UPDATE SET anzahl = anzahl + 1, "
                "bytes = bytes + excluded.bytes, fehler = fehler + excluded.fehler, "
                "zuletzt = excluded.zuletzt",
                (ziel, tag, groesse, fehler, jetzt))
            c.execute(
                "INSERT INTO routing_ereignis (zeit, ziel, ok, bytes, absender, "
                "empfaenger, kennung, fehler) VALUES (?,?,?,?,?,?,?,?)",
                (jetzt, ziel, 0 if fehler else 1, groesse,
                 (absender or "").strip().lower()[:200], an, kennung,
                 "" if ok else (fehler_text or "")[:500]))
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.merke_routing fehlgeschlagen: %s", exc)


def routing_statistik(tage_zurueck: int = 30) -> dict:
    """Gesamt-Anzahl/-Volumen/-Fehler + je Ziel für die an on-prem-Ziele geroutete
    (Hybrid-)Post über die letzten *tage_zurueck* Tage. `zuletzt` = letzter
    Zeitpunkt je Ziel (für „zuletzt aktiv")."""
    ab = (_jetzt() - timedelta(days=max(1, tage_zurueck))).strftime("%Y-%m-%d")
    leer = {"tage": tage_zurueck, "gesamt_anzahl": 0, "gesamt_bytes": 0,
            "gesamt_fehler": 0, "je_ziel": []}
    try:
        with _conn() as c:
            g = c.execute(
                "SELECT COALESCE(SUM(anzahl),0) a, COALESCE(SUM(bytes),0) b, "
                "COALESCE(SUM(fehler),0) f FROM routing WHERE tag >= ?", (ab,)).fetchone()
            je_ziel = [
                {"ziel": z["ziel"], "anzahl": z["a"], "bytes": z["b"],
                 "fehler": z["f"], "zuletzt": z["z"]}
                for z in c.execute(
                    "SELECT ziel, SUM(anzahl) a, SUM(bytes) b, SUM(fehler) f, "
                    "MAX(zuletzt) z FROM routing WHERE tag >= ? "
                    "GROUP BY ziel ORDER BY a DESC", (ab,))]
            return {"tage": tage_zurueck, "gesamt_anzahl": g["a"],
                    "gesamt_bytes": g["b"], "gesamt_fehler": g["f"],
                    "je_ziel": je_ziel}
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.routing_statistik fehlgeschlagen: %s", exc)
        return leer


def routing_ereignisse(ziel: str = "", nur_fehler: bool = False,
                       tage_zurueck: int = 30, grenze: int = 500) -> dict:
    """Einzelvorgänge der gerouteten Post, neueste zuerst.

    `versuch` zählt je Kennung (gleiche Mail) aufsteigend durch, damit die
    Oberfläche Wiederholungen derselben Mail als solche zeigt. `seit` ist der
    älteste Vorgang überhaupt: Liegen Tagessummen vor diesem Zeitpunkt, gibt es
    für sie keine Einzelheiten (aufgezeichnet erst seit v1.9.152)."""
    ab = (_jetzt() - timedelta(days=max(1, tage_zurueck))).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        with _conn() as c:
            bed, werte = ["zeit >= ?"], [ab]
            if ziel:
                bed.append("ziel = ?"); werte.append(ziel.strip().lower())
            alle = [dict(z) for z in c.execute(
                "SELECT zeit, ziel, ok, bytes, absender, empfaenger, kennung, fehler "
                f"FROM routing_ereignis WHERE {' AND '.join(bed)} ORDER BY zeit, rowid",
                werte)]
            seit = c.execute("SELECT MIN(zeit) m FROM routing_ereignis").fetchone()["m"] or ""
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.routing_ereignisse fehlgeschlagen: %s", exc)
        return {"ereignisse": [], "seit": "", "gekuerzt": False}
    zaehler: dict = {}
    for e in alle:
        if e["kennung"]:
            zaehler[e["kennung"]] = zaehler.get(e["kennung"], 0) + 1
            e["versuch"] = zaehler[e["kennung"]]
        else:
            e["versuch"] = 1
        e["ok"] = bool(e["ok"])
    if nur_fehler:
        alle = [e for e in alle if not e["ok"]]
    alle.reverse()
    return {"ereignisse": alle[:grenze], "seit": seit, "gekuerzt": len(alle) > grenze}


def statistik(tage_zurueck: int = 30, grenze_top: int = 100) -> dict:
    """Gesamt-Anzahl/-Volumen + Top-Geräte/-Absender/-Empfänger/-Identitäten (je
    Anzahl + Bytes) über die letzten *tage_zurueck* Tage.

    `grenze_top` großzügig (100), damit die Oberfläche „Top 10 + Rest ausklappen"
    anbieten kann, ohne nachzuladen."""
    ab = (_jetzt() - timedelta(days=max(1, tage_zurueck))).strftime("%Y-%m-%d")
    leer = {"tage": tage_zurueck, "gesamt_anzahl": 0, "gesamt_bytes": 0,
            "geraete": 0, "top_geraete": [], "top_absender": [], "top_empfaenger": [],
            "top_identitaeten": []}
    try:
        with _conn() as c:
            g = c.execute("SELECT COALESCE(SUM(anzahl),0) a, COALESCE(SUM(bytes),0) b, "
                          "COUNT(DISTINCT ip) g FROM tage WHERE tag >= ?", (ab,)).fetchone()

            def _top(tabelle, spalte):
                return [{"name": z[spalte], "anzahl": z["a"], "bytes": z["b"]}
                        for z in c.execute(
                            f"SELECT {spalte}, SUM(anzahl) a, SUM(bytes) b FROM {tabelle} "
                            f"WHERE tag >= ? GROUP BY {spalte} ORDER BY a DESC, b DESC LIMIT ?",
                            (ab, grenze_top))]
            return {
                "tage": tage_zurueck,
                "gesamt_anzahl": g["a"], "gesamt_bytes": g["b"], "geraete": g["g"],
                "top_geraete": _top("tage", "ip"),
                "top_absender": _top("absender", "absender"),
                "top_empfaenger": _top("empfaenger", "empfaenger"),
                "top_identitaeten": _top("identitaet", "identitaet"),
            }
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.statistik fehlgeschlagen: %s", exc)
        return leer


def letzte_aktivitaet(tage_zurueck: int = AUFBEWAHRUNG_TAGE) -> dict:
    """{identitaet(login): letzter Tag mit Einlieferung} über den Zeitraum.

    Aus den Tagesaggregaten der Identitäts-Tabelle — kein zusätzlicher Schreibweg
    je Mail (das „zuletzt aktiv" der Oberfläche fällt so nebenbei ab)."""
    ab = (_jetzt() - timedelta(days=max(1, tage_zurueck))).strftime("%Y-%m-%d")
    try:
        with _conn() as c:
            return {z["identitaet"]: z["m"] for z in c.execute(
                "SELECT identitaet, MAX(tag) m FROM identitaet "
                "WHERE tag >= ? GROUP BY identitaet", (ab,))}
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.letzte_aktivitaet fehlgeschlagen: %s", exc)
        return {}


def identitaet_zaehler(tage_zurueck: int = 30) -> dict:
    """Sendezähler je Sende-Identität (Login): `heute` und `zeitraum` (Summe über
    die letzten *tage_zurueck* Tage). Für die Kontingent-/Transparenzanzeige.

    Der Tag ist wie überall in diesem Modul der UTC-Tag — das „heute" folgt also
    UTC-Mitternacht, konsistent mit den gespeicherten Aggregaten.
    """
    heute = _heute()
    ab = (_jetzt() - timedelta(days=max(1, tage_zurueck))).strftime("%Y-%m-%d")
    ergebnis: dict = {}
    try:
        with _conn() as c:
            for z in c.execute(
                    "SELECT identitaet, "
                    "COALESCE(SUM(CASE WHEN tag = ? THEN anzahl ELSE 0 END),0) heute, "
                    "COALESCE(SUM(anzahl),0) zeitraum "
                    "FROM identitaet WHERE tag >= ? GROUP BY identitaet",
                    (heute, ab)):
                ergebnis[z["identitaet"]] = {"heute": z["heute"], "zeitraum": z["zeitraum"]}
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.identitaet_zaehler fehlgeschlagen: %s", exc)
    return ergebnis


def heute_zaehler(login: str) -> int:
    """Heutige Sendeanzahl einer Identität (UTC-Tag); 0 bei Fehler/unbekannt.

    Schlanker Einzelabruf für die weiche Kontingent-Warnung im Einlieferungspfad.
    """
    login = (login or "").strip().lower()
    if not login:
        return 0
    try:
        with _conn() as c:
            r = c.execute("SELECT COALESCE(SUM(anzahl),0) a FROM identitaet "
                          "WHERE identitaet = ? AND tag = ?", (login, _heute())).fetchone()
            return int(r["a"]) if r else 0
    except Exception:                                 # pragma: no cover
        return 0


def _empfang_verdichten(c: sqlite3.Connection) -> None:
    """Zeitpunkte jenseits von FEIN_TAGE zu einer Zeile je Quelle und Tag zusammenfassen."""
    alt = (_jetzt() - timedelta(days=FEIN_TAGE)).strftime("%Y-%m-%d")
    felder = ", ".join(EMPFANG_FELDER)
    c.execute(f"INSERT INTO empfang (art, quelle, tag, {felder}) "
              f"SELECT art, quelle, SUBSTR(tag, 1, 10), {', '.join(f'SUM({f})' for f in EMPFANG_FELDER)} "
              "FROM empfang WHERE tag < ? AND LENGTH(tag) > 10 GROUP BY art, quelle, SUBSTR(tag, 1, 10) "
              "ON CONFLICT(art, quelle, tag) DO UPDATE SET "
              + ", ".join(f"{f} = {f} + excluded.{f}" for f in EMPFANG_FELDER), (alt,))
    c.execute("DELETE FROM empfang WHERE tag < ? AND LENGTH(tag) > 10", (alt,))


def aufraeumen(tage: int = AUFBEWAHRUNG_TAGE) -> int:
    """Aggregate jenseits der Aufbewahrung löschen."""
    grenze = (_jetzt() - timedelta(days=tage)).strftime("%Y-%m-%d")
    try:
        with _lock, _conn() as c:
            weg = c.execute("DELETE FROM tage WHERE tag < ?", (grenze,)).rowcount
            weg += c.execute("DELETE FROM absender WHERE tag < ?", (grenze,)).rowcount
            weg += c.execute("DELETE FROM empfaenger WHERE tag < ?", (grenze,)).rowcount
            weg += c.execute("DELETE FROM identitaet WHERE tag < ?", (grenze,)).rowcount
            weg += c.execute("DELETE FROM empfang WHERE tag < ?", (grenze,)).rowcount
            _empfang_verdichten(c)
            weg += c.execute("DELETE FROM routing WHERE tag < ?", (grenze,)).rowcount
            frueh = (_jetzt() - timedelta(days=EREIGNIS_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
            weg += c.execute("DELETE FROM routing_ereignis WHERE zeit < ?", (frueh,)).rowcount
            return weg
    except Exception as exc:                          # pragma: no cover
        log.warning("relay_stats.aufraeumen fehlgeschlagen: %s", exc)
        return 0
