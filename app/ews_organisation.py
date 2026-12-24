"""Mehrere lokale Exchange-Organisationen an einem Tenant — welche gehört zu welchem Postfach?

WOFÜR
-----
Hybrid-Nutzer eines Tenants können in verschiedenen lokalen Exchange-Organisationen liegen, jede mit eigenem Active
Directory, eigenem Dienstkonto und eigener EWS-Adresse. `ews_onprem` und `ews_bereich` lesen ihre Einstellungen über
`wert()` — für die Organisation, die gerade gilt (`mit(org)`).

ABLAGE
------
Die ERSTE Organisation sind die Schlüssel EWS_ONPREM_* und EWS_BEREICH_* selbst. Weitere liegen unter KEY_WEITERE
({id: {Schlüssel: Wert}}), ihre Kennwörter getrennt unter KEY_GEHEIM (SECRET_KEYS). Mit nur einer Organisation ändert
sich nichts: kein Nachweis, kein zusätzlicher Aufruf.

ZUORDNUNG
---------
Adresse und Domäne belegen nichts: Dieselbe Adresse kann es in zwei Organisationen geben (Altpostfach nach einem Umzug,
Mail-User der jeweils anderen). Maßgeblich ist die ExchangeGuid, die Exchange Online für den Hybrid-Nutzer nennt. Ein
Postfach gehört zu der Organisation, die selbst ein Postfach mit GENAU dieser GUID nachweist (`_beleg`). Weist es keine
nach oder mehrere, gibt es keinen Zugriff (`Unklar`) — nie die erste, nie die zuletzt benutzte.

Der Nachweis bleibt Pflicht, sobald es je eine zweite Organisation MIT EWS-Adresse gab (KEY_NACHWEIS): Nach dem
Entfernen einer Organisation gingen deren Postfächer sonst an die übrige. Eine Organisation, die nur ein Verzeichnis für
die Anmeldung im Notfall einträgt, ändert am Zugriff auf Exchange nichts.

Er gilt für die Verbindung, mit der er entstand (`marke`): Zeigt die EWS-Adresse danach auf einen anderen Server, wird
neu nachgewiesen. Meldet Exchange „Postfach nicht gefunden“, verfällt er (`vergessen`, Umzug zwischen Organisationen).
"""
from __future__ import annotations

import contextvars
import hashlib
import logging
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import config
import secure_io
import settings_store
import sqlite_basis

log = logging.getLogger(__name__)

ERSTE = "1"
KEY_WEITERE = "EWS_ORGANISATIONEN"
KEY_GEHEIM = "EWS_ORGANISATION_GEHEIMNISSE"
KEY_NAME = "EWS_ONPREM_NAME"
KEY_NACHWEIS = "EWS_ORGANISATION_NACHWEIS"

# Einstellungen je Organisation. Ein neuer Schlüssel von ews_onprem/ews_bereich gehört hierher, sonst läse eine weitere
# Organisation den Wert der ersten (tests/test_ews_organisation.py gleicht die Listen ab).
GEHEIM = ("EWS_ONPREM_KENNWORT", "EWS_BEREICH_NEU_KENNWORT")
FELDER = (KEY_NAME, "EWS_ONPREM_URL", "EWS_ONPREM_KONTO", "EWS_ONPREM_VERBINDEN", "EWS_ONPREM_CA",
          "EWS_LDAP_SERVER", "EWS_LDAP_BASIS", "EWS_BEREICH_OU", "EWS_BEREICH_GRUPPE", "EWS_BEREICH_AUTO",
          "EWS_BEREICH_NEU_KONTO", "_EWS_BEREICH_STAND",
          # Notbetrieb: Verzeichnis für die Anmeldung und Ziel für lokale Postfächer
          "NOTBETRIEB_LDAP_SERVER", "NOTBETRIEB_LDAP_BASIS", "NOTBETRIEB_LDAP_CA", "NOTBETRIEB_LDAP_DOMAENEN",
          "NOTBETRIEB_ONPREM_ZIEL",
          # Mail-Domänen der Firma und wie ihre Post an die anderen Firmen gilt (intern.alle_intern)
          "ORGANISATION_DOMAENEN", "ORGANISATION_ANDERE")
MAX_ORGANISATIONEN = 50

_DB = Path(config.DATA_DIR) / "ews_zuordnung.db"
# Ein Treffer, während eine andere Organisation nicht antwortete, gilt nur kurz: Sie könnte dasselbe Postfach haben.
VORLAEUFIG_S = 3600
# Nach einem gescheiterten Nachweis nicht bei jedem Aufruf alle Organisationen erneut fragen.
PAUSE_S = 300

_aktuell: contextvars.ContextVar = contextvars.ContextVar("ews_organisation", default=None)
_sperre = threading.Lock()
_bereit: set[str] = set()
_gescheitert: dict[str, tuple[float, str, str]] = {}      # guid → (bis, Stand der Verbindungen, Grund)


class Unklar(Exception):
    """Zu diesem Postfach ist keine Organisation nachgewiesen. Der Text ist für Oberfläche und Protokoll."""


# ── Welche Organisation gilt gerade ───────────────────────────────────────────

def aktuelle() -> str | None:
    return _aktuell.get()


@contextmanager
def mit(org: str | None):
    """Innerhalb gelten Einstellungen, Ausfallsperre und Zugriffsbereich von `org`."""
    if org is not None and org not in alle():
        raise Unklar(f"Die Organisation {org} gibt es nicht (mehr)")
    marke = _aktuell.set(org)
    try:
        yield org
    finally:
        _aktuell.reset(marke)


def _weitere() -> dict:
    d = settings_store.get(KEY_WEITERE)
    return d if isinstance(d, dict) else {}


def alle() -> list[str]:
    """Kennungen aller Organisationen; die erste gibt es immer, auch leer."""
    return [ERSTE, *_weitere()]


def wert(key: str, org: str | None = None):
    """Rohwert eines Schlüssels für `org`, sonst für die aktuelle, sonst für die erste Organisation."""
    org = org or aktuelle() or ERSTE
    if org == ERSTE or key not in FELDER + GEHEIM:
        return settings_store.get(key)
    if key in GEHEIM:
        g = settings_store.get(KEY_GEHEIM)
        return ((g if isinstance(g, dict) else {}).get(org) or {}).get(key, "")
    return (_weitere().get(org) or {}).get(key, settings_store.DEFAULTS.get(key))


def schreiben(felder: dict, org: str | None = None) -> None:
    """Einstellungen EINER Organisation speichern (Vorgabe: der aktuellen). Unbekannte Schlüssel gehen den üblichen Weg."""
    org = org or aktuelle() or ERSTE
    if org == ERSTE:
        settings_store.update(felder)
        return
    offen = {k: v for k, v in felder.items() if k in FELDER}
    geheim = {k: v for k, v in felder.items() if k in GEHEIM}
    fremd = {k: v for k, v in felder.items() if k not in FELDER + GEHEIM}
    with settings_store._lock:
        if org not in _weitere():
            raise Unklar(f"Die Organisation {org} gibt es nicht (mehr)")
        patch = dict(fremd)
        if offen:
            patch[KEY_WEITERE] = {**_weitere(), org: {**_weitere()[org], **offen}}
            if str(offen.get("EWS_ONPREM_URL") or "").strip():
                patch[KEY_NACHWEIS] = True
        if geheim:
            alt = settings_store.get(KEY_GEHEIM)
            alt = alt if isinstance(alt, dict) else {}
            patch[KEY_GEHEIM] = {**alt, org: {**(alt.get(org) or {}), **geheim}}
        if patch:
            settings_store.update(patch)


def eingerichtet(org: str) -> bool:
    return bool(_text("EWS_ONPREM_URL", org) and _text("EWS_ONPREM_KONTO", org) and _text("EWS_ONPREM_KENNWORT", org))


def eingerichtete() -> list[str]:
    return [o for o in alle() if eingerichtet(o)]


def _text(key: str, org: str) -> str:
    v = wert(key, org)
    return v.strip() if isinstance(v, str) else ""


def name(org: str | None = None) -> str:
    """Anzeigename: eigener Name, sonst der Host der EWS-Adresse, sonst „Organisation N“."""
    org = org or aktuelle() or ERSTE
    return (_text(KEY_NAME, org) or (urlsplit(_text("EWS_ONPREM_URL", org)).hostname or "") or f"Organisation {org}")


def mehrere() -> bool:
    return bool(_weitere())


def nachweis_noetig() -> bool:
    return settings_store.get(KEY_NACHWEIS) is True or any(_text("EWS_ONPREM_URL", o) for o in _weitere())


def zusatz(org: str | None = None) -> str:
    """„ (Name)“ für Meldungen — leer, solange es nur eine Organisation gibt."""
    return f" ({name(org)})" if mehrere() else ""


# ── Verwalten ─────────────────────────────────────────────────────────────────

def hinzufuegen(anzeigename: str) -> str:
    n = name_pruefen(anzeigename)
    with settings_store._lock:
        w = _weitere()
        if len(w) + 1 >= MAX_ORGANISATIONEN:
            raise ValueError(f"Höchstens {MAX_ORGANISATIONEN} Organisationen")
        # Eine Kennung wird nie wiederverwendet: Ein alter Nachweis träfe sonst die neue Organisation.
        hoechste = max([int(k) for k in w if str(k).isdigit()] + [1, int(settings_store.get("EWS_ORGANISATION_ZAEHLER") or 1)])
        org = str(hoechste + 1)
        settings_store.update({KEY_WEITERE: {**w, org: {KEY_NAME: n}}, "EWS_ORGANISATION_ZAEHLER": hoechste + 1})
    log.info("Exchange lokal: Organisation %s (%s) angelegt", org, n)
    return org


def entfernen(org: str) -> None:
    """Zugang und Nachweise dieser Organisation löschen. Ihre Postfächer gehen danach an KEINE andere."""
    if org == ERSTE:
        raise ValueError("Die erste Organisation lässt sich leeren, aber nicht entfernen")
    with settings_store._lock:
        if org not in _weitere():
            raise ValueError("Diese Organisation gibt es nicht")
        alt = settings_store.get(KEY_GEHEIM)
        settings_store.update({KEY_WEITERE: {k: v for k, v in _weitere().items() if k != org},
                               KEY_GEHEIM: {k: v for k, v in (alt if isinstance(alt, dict) else {}).items() if k != org},
                               KEY_NACHWEIS: nachweis_noetig()})
    with _verbinden() as con:
        con.execute("DELETE FROM zuordnung WHERE org=?", (org,))
    _gescheitert.clear()
    log.info("Exchange lokal: Organisation %s entfernt", org)


def name_pruefen(roh: str, org: str = "") -> str:
    n = " ".join(str(roh or "").split())
    if not n or len(n) > 60:
        raise ValueError("Bitte einen Namen mit höchstens 60 Zeichen eingeben")
    if any(n.lower() == name(o).lower() for o in alle() if o != org and (o != ERSTE or _text("EWS_ONPREM_URL", o))):
        raise ValueError(f"Eine Organisation „{n}“ gibt es schon")
    return n


def host_doppelt(url: str, org: str) -> str:
    """Name der Organisation, die denselben EWS-Host schon nutzt, oder "". Zwei mit demselben Host wären beim
    Exchange-Identitätstoken nicht zu unterscheiden: Dessen Aussteller ist der Host."""
    h = (urlsplit(url).hostname or "").lower()
    for o in alle():
        if h and o != org and (urlsplit(_text("EWS_ONPREM_URL", o)).hostname or "").lower() == h:
            return name(o)
    return ""


# ── Speicher der Nachweise ────────────────────────────────────────────────────

@contextmanager
def _verbinden():
    pfad = _DB
    pfad.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(pfad), timeout=15, isolation_level=None, check_same_thread=False)
    try:
        con.execute("PRAGMA busy_timeout=15000")
        with _sperre:
            if str(pfad) not in _bereit:
                sqlite_basis.wal_einschalten(con)
                con.execute("CREATE TABLE IF NOT EXISTS zuordnung (guid TEXT PRIMARY KEY, org TEXT NOT NULL, "
                            "marke TEXT NOT NULL, weg TEXT NOT NULL, seit TEXT NOT NULL, bis TEXT NOT NULL DEFAULT '')")
                _bereit.add(str(pfad))
        for datei in (pfad, Path(str(pfad) + "-wal"), Path(str(pfad) + "-shm")):
            if datei.exists():
                secure_io.harden_file(datei)
        yield con
    finally:
        con.close()


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def verbindung_marke(org: str) -> str:
    """Prüfsumme dessen, was den Server bestimmt. Konto und Kennwort gehören nicht dazu: Sie ändern nicht, WELCHE
    Organisation antwortet."""
    return hashlib.sha256("\x00".join((_text("EWS_ONPREM_URL", org), _text("EWS_ONPREM_VERBINDEN", org))).encode()).hexdigest()


def _gemerkt(guid: str) -> str | None:
    with _verbinden() as con:
        z = con.execute("SELECT org, marke, bis FROM zuordnung WHERE guid=?", (guid,)).fetchone()
    if not z or z[0] not in alle() or not eingerichtet(z[0]) or z[1] != verbindung_marke(z[0]):
        return None
    if z[2] and z[2] <= _jetzt().isoformat():
        return None
    return z[0]


def bekannte(adressen) -> dict[str, str]:
    """{Adresse: Organisation} der gültig zugeordneten — wie `bekannt`, aber in EINER Abfrage."""
    import exo_mailboxes
    if not nachweis_noetig():
        return {a: ERSTE for a in adressen}
    guids = exo_mailboxes.hybrid_guids()
    marken = {o: verbindung_marke(o) for o in eingerichtete()}
    jetzt = _jetzt().isoformat()
    with _verbinden() as con:
        gilt = {g: o for g, o, m, bis in con.execute("SELECT guid, org, marke, bis FROM zuordnung")
                if marken.get(o) == m and (not bis or bis > jetzt)}
    return {a: gilt[g] for a in adressen if (g := guids.get(a, "")) in gilt}


def _merken(guid: str, org: str, weg: str, vorlaeufig: bool) -> None:
    jetzt = _jetzt()
    bis = (jetzt + timedelta(seconds=VORLAEUFIG_S)).isoformat() if vorlaeufig else ""
    with _verbinden() as con:
        con.execute("INSERT INTO zuordnung (guid, org, marke, weg, seit, bis) VALUES (?,?,?,?,?,?) ON CONFLICT (guid) "
                    "DO UPDATE SET org=excluded.org, marke=excluded.marke, weg=excluded.weg, seit=excluded.seit, "
                    "bis=excluded.bis", (guid, org, verbindung_marke(org), weg, jetzt.isoformat(), bis))


def vergessen(adresse: str = "") -> None:
    """Nachweis eines Postfachs verwerfen (ohne Angabe: aller)."""
    guid = _guid(adresse) if adresse else ""
    if adresse and not guid:
        return
    with _verbinden() as con:
        con.execute("DELETE FROM zuordnung" + (" WHERE guid=?" if guid else ""), (guid,) if guid else ())
    if guid:
        _gescheitert.pop(guid, None)
    else:
        _gescheitert.clear()


def erneut_versuchen() -> None:
    """Die Pause nach gescheiterten Nachweisen aufheben (Knopf „Neu zuordnen“, geänderte Einstellungen)."""
    _gescheitert.clear()


# ── Zuordnen ──────────────────────────────────────────────────────────────────

def _guid(adresse: str) -> str:
    import exo_mailboxes
    return exo_mailboxes.guid_von_hybrid(adresse)


def bekannt(adresse: str) -> str | None:
    """Zugeordnete Organisation ohne Netzaufruf; None = (noch) nicht nachgewiesen."""
    if not nachweis_noetig():
        return ERSTE
    guid = _guid(adresse)
    return _gemerkt(guid) if guid else None


def fuer(adresse: str) -> str:
    """Organisation des Postfachs. Fragt bei Bedarf alle eingerichteten Organisationen; `Unklar`, wenn sie es nicht
    eindeutig nachweisen."""
    if not nachweis_noetig():
        return ERSTE
    guid = _guid(adresse)
    if not guid:
        raise Unklar("Zu diesem Postfach ist keine Kennung (ExchangeGuid) aus Exchange Online bekannt. "
                     "Lade die Postfachliste neu und speichere sie")
    org = _gemerkt(guid)
    if org:
        return org
    stand = "|".join(o + verbindung_marke(o) for o in eingerichtete())
    e = _gescheitert.get(guid)
    if e and time.monotonic() < e[0] and e[1] == stand:
        raise Unklar(e[2])
    try:
        return _nachweisen(adresse, guid)
    except Unklar as exc:
        _gescheitert[guid] = (time.monotonic() + PAUSE_S, stand, str(exc))
        log.warning("Exchange lokal: %s keiner Organisation zugeordnet — %s", adresse, exc)
        raise


def _nachweisen(adresse: str, guid: str, verzeichnis: dict | None = None) -> str:
    """`verzeichnis`: {Organisation: GUIDs mit Postfach} aus einer gebündelten LDAPS-Abfrage (`alle_zuordnen`)."""
    treffer: list[tuple[str, str]] = []
    gruende: list[str] = []
    stumm = False
    for org in eingerichtete():
        with mit(org):
            ja, text = _beleg(adresse, guid, (verzeichnis or {}).get(org))
        if ja:
            treffer.append((org, text))
        else:
            gruende.append(f"{name(org)}: {text}")
            stumm = stumm or ja is None
    if len(treffer) > 1:
        raise Unklar("Mehrere Organisationen haben ein Postfach mit derselben Kennung ("
                     + ", ".join(name(o) for o, _ in treffer) + "). Entferne das alte Postfach")
    if not treffer:
        raise Unklar("Keine Organisation weist dieses Postfach nach. " + "; ".join(gruende)
                     if gruende else "Keine Organisation ist eingerichtet")
    org, weg = treffer[0]
    _merken(guid, org, weg, vorlaeufig=stumm)
    log.info("Exchange lokal: %s gehört zu %s (Nachweis per %s%s)", adresse, name(org), weg,
             ", vorläufig" if stumm else "")
    return org


def _beleg(adresse: str, guid: str, da: set[str] | None = None) -> tuple[bool | None, str]:
    """Hat die AKTUELLE Organisation ein Postfach mit dieser GUID? (True, Weg) | (False, Grund) | (None, Grund):
    False ist eine Aussage der Organisation, None heißt, sie konnte nicht antworten."""
    import ews_bereich
    import ews_onprem
    grund_ldap = ""
    if _text("EWS_LDAP_SERVER", aktuelle() or ERSTE):
        try:
            return ((True, "LDAPS") if guid in (ews_bereich.postfaecher_mit_guids({guid}) if da is None else da)
                    else (False, "kein Postfach mit dieser Kennung im Verzeichnis"))
        except ews_bereich.BereichFehler as exc:
            grund_ldap = f"Verzeichnis nicht lesbar ({exc.detail}); "
    try:
        gefunden = ews_onprem.postfach_guid(adresse)
    except ews_onprem.EwsFehler as exc:
        if exc.code == "ErrorNonExistentMailbox":
            return False, "Postfach nicht vorhanden"
        return None, grund_ldap + exc.detail
    if not gefunden:
        return None, grund_ldap + "Exchange nennt keine Kennung des Postfachs"
    return (True, "EWS") if gefunden == guid else (False, "unter dieser Adresse liegt dort ein anderes Postfach")


# ── Kennung aus einer EWS-Id ──────────────────────────────────────────────────

_GUID_RE = re.compile(rb"^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")


def guid_aus_ews_id(kennung: str) -> str:
    """GUID des Postfachs aus einer Element- oder Ordner-Id von EWS, "" wenn sie keine trägt.

    Aufbau (Exchange ab 2010, MS-OXWSITEMID): ein Byte Kompression (0 keine, 1 Lauflänge), ein Byte Ablageart
    (3: über die Postfach-GUID), Länge des Postfachteils (16 Bit, little endian), dann die GUID als Text. Jede andere
    Form ergibt "" — dann gilt das Postfach als nicht nachgewiesen."""
    import base64
    import binascii
    try:
        roh = base64.b64decode((kennung or "").strip(), validate=True)
    except (binascii.Error, ValueError):
        return ""
    if len(roh) < 2 or roh[0] not in (0, 1):
        return ""
    d = _entpacken(roh[1:], 64) if roh[0] == 1 else roh[1:]
    if len(d) < 39 or d[0] != 3 or int.from_bytes(d[1:3], "little") != 36:
        return ""
    text = bytes(d[3:39])
    return text.decode("ascii").lower() if _GUID_RE.match(text) else ""


def _entpacken(d: bytes, hoechstens: int) -> bytes:
    """Lauflängen: Nach zwei gleichen Bytes folgt die Zahl der weiteren Wiederholungen."""
    aus = bytearray()
    i = 0
    while i < len(d) and len(aus) < hoechstens:
        if i + 1 < len(d) and d[i] == d[i + 1]:
            aus += bytes([d[i]]) * (2 + (d[i + 2] if i + 2 < len(d) else 0))
            i += 3
        else:
            aus.append(d[i])
            i += 1
    return bytes(aus)


# ── Übersicht ─────────────────────────────────────────────────────────────────

def uebersicht() -> dict:
    """Für die Karte: Organisationen mit Zahl der zugeordneten Postfächer und die ohne Zuordnung. Kein Netzaufruf."""
    import ews_bereich
    zahl = {o: 0 for o in alle()}
    offen: list[dict] = []
    if nachweis_noetig():
        import exo_mailboxes
        soll = ews_bereich.soll_alle()
        guids, da = exo_mailboxes.hybrid_guids(), bekannte(soll)
        for a in sorted(soll):
            guid, org = guids.get(a, ""), da.get(a)
            if org:
                zahl[org] += 1
            else:
                g = _gescheitert.get(guid) if guid else None
                offen.append({"adresse": a, "grund": g[2] if g else
                              ("noch nicht geprüft" if guid else "keine Kennung aus Exchange Online bekannt")})
    return {"mehrere": mehrere(), "nachweis": nachweis_noetig(), "offen": offen[:50], "offen_zahl": len(offen),
            "liste": [{"id": o, "name": name(o), "eingerichtet": eingerichtet(o), "zahl": zahl[o],
                       "host": (urlsplit(_text("EWS_ONPREM_URL", o)).hostname or "").lower()} for o in alle()]}


def alle_zuordnen() -> dict:
    """„Neu zuordnen“ und Scheduler: Jedes Hybrid-Postfach ohne gültigen Nachweis prüfen. Blockierend."""
    import ews_bereich
    import exo_mailboxes
    if not nachweis_noetig():
        return {"neu": 0, "offen": 0}
    soll, guids = ews_bereich.soll_alle(), exo_mailboxes.hybrid_guids()
    offen = {a: guids[a] for a in soll - set(bekannte(soll)) if guids.get(a)}
    stand = "|".join(o + verbindung_marke(o) for o in eingerichtete())
    jetzt = time.monotonic()
    offen = {a: g for a, g in offen.items()
             if not ((e := _gescheitert.get(g)) and jetzt < e[0] and e[1] == stand)}
    verzeichnis: dict[str, set[str]] = {}
    for org in eingerichtete() if offen else []:
        if _text("EWS_LDAP_SERVER", org):
            with mit(org):
                try:
                    verzeichnis[org] = ews_bereich.postfaecher_mit_guids(set(offen.values()))
                except ews_bereich.BereichFehler as exc:
                    log.warning("Exchange lokal%s: Verzeichnis nicht lesbar — %s", zusatz(), exc.detail)
    neu = 0
    for a, g in sorted(offen.items()):
        try:
            _nachweisen(a, g, verzeichnis)
            neu += 1
        except Unklar as exc:
            _gescheitert[g] = (time.monotonic() + PAUSE_S, stand, str(exc))
    if offen:
        log.info("Exchange lokal: %d von %d Postfächern einer Organisation zugeordnet", neu, len(offen))
    return {"neu": neu, "offen": len(soll) - len(bekannte(soll))}
