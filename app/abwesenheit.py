"""Zentrale Abwesenheitsnotiz (Out-of-Office) — native OOF normalisieren.

MODELL: „User schaltet nativ, Gateway normalisiert Text".
Der Postfachinhaber schaltet seine Abwesenheit wie gewohnt in Outlook/OWA ein
(inkl. Zeitraum). Das Gateway pollt periodisch, liest je Postfach
`automaticRepliesSetting` und legt den intern/extern-Text auf den einheitlichen
Firmentext (eine Vorlage der Art `oof`, zugewiesen über dieselbe Richtlinien-/
Gruppen-Mechanik wie Signatur/Banner). Status, Zeitraum und Empfängerkreis
(`externalAudience`) bleiben unangetastet — nur der TEXT wird vereinheitlicht.

⚠️ Der Text wird für ALLE aktivierten Postfächer hinterlegt, UNABHÄNGIG davon, ob
die Abwesenheit gerade an oder aus ist. So sieht der Postfachinhaber beim
Einschalten in Outlook sofort den fertigen Firmentext. Bei ausgeschalteter
Abwesenheit wird dadurch nichts versendet — nur der hinterlegte Text ist gesetzt.

⚠️ IDEMPOTENZ IST PFLICHT. Exchange sendet die Abwesenheit „einmal je Absender".
Jedes PATCH setzt diese Dedup zurück → der Empfänger bekäme bei jedem Poll eine
weitere Auto-Antwort. Deshalb: nur PATCHen, wenn der aktuelle Text WIRKLICH vom
zuletzt gesetzten abweicht. Verglichen wird gegen die von Exchange
zurückgegebene (kanonische) Fassung, die wir nach jedem PATCH merken — sonst
triebe Exchanges eigene HTML-Neukodierung den Vergleich bei jedem Poll auf
„abweichend".

⚠️ BERECHTIGUNG: braucht `MailboxSettings.ReadWrite` (Anwendung). Ohne
Admin-Consent liefert Graph 403 — dann wird sauber gemeldet und übersprungen,
nichts bricht.

KALENDER-AUTOMATIK (opt-in, `OOO_CALENDAR_AUTO`): Ist sie an, aktiviert das
Gateway die native Abwesenheit selbsttätig für Kalendertermine mit Status
„Abwesend" (showAs=oof) ab `OOO_CALENDAR_MIN_HOURS` Dauer. Braucht zusätzlich
`Calendars.Read`. Nur EINMAL je Terminfenster (Merker `auto_win` im State), damit
ein manuelles Wieder-Ausschalten durch den Nutzer respektiert wird.
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import html as _html
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone

import httpx

import config
import secure_io
import graph_client
import policies as _policies
import settings_store
import signature_engine

log = logging.getLogger("abwesenheit")

_GRAPH = "https://graph.microsoft.com/v1.0"

# Ergebniskennungen je Postfach (für die Zusammenfassung/den Tagesbericht).
GESETZT = "gesetzt"
UNVERAENDERT = "unveraendert"
KEINE_VORLAGE = "keine_vorlage"  # dem Postfach ist keine oof-Vorlage zugewiesen
KEIN_ZUGRIFF = "kein_zugriff"  # 403 — Ursache: zugriff_ursache() (Richtlinie oder Zustimmung)
FEHLER = "fehler"
# Die Anbindung an die lokale Exchange (EWS) ist als Ganzes nicht erreichbar (Ausfallsperre): kein Fehler JEDES
# Postfachs, sondern EIN Zustand — Dashboard und Protokoll nennen die Zahl der übersprungenen Postfächer einmal.
UEBERSPRUNGEN = "uebersprungen"
_ausfall_codes: dict[str, int] = {}     # Code des Ausfalls (ews_onprem.EwsFehler.code) → Zahl im laufenden Poll


def ausfall_text(code: str | None) -> str:
    """Die EINE Ursachenformulierung für übersprungene Hybrid-Postfächer (Protokoll, Dashboard, Tagesbericht).
    Falsche Zugangsdaten verlangen eine Handlung des Admins, ein Netz- oder Lastproblem meist nicht."""
    if code == "anmeldung":
        return "On-Prem-Exchange: Anmeldung abgelehnt (Zugangsdaten prüfen)"
    return "On-Prem-Exchange nicht erreichbar (Verbindung/TLS/ausgelastet)"

_STATE_KEY = "_OOO_STATE"       # {mailbox_key: {"intern": <kanonisch>, "extern": <kanonisch>}}
_LAST_KEY = "_OOO_LAST"         # Zählung des letzten Poll-Laufs (für Tagesbericht/Übersicht)
# Zahl der Antworten HTTP 429 (Microsoft drosselt) seit Beginn des laufenden Polls; poll_alle setzt sie zurück.
_drosselung = {"n": 0}
# Gemeinsame Pause nach HTTP 429: Alle parallelen Abfragen des Polls warten bis zum selben Zeitpunkt (monotone Uhr),
# statt weiter in die Drosselung hinein zu fragen; je Aufruf bis zu _WIEDERHOLUNGEN erneute Versuche.
_pause_bis = {"t": 0.0}
_PAUSE_STANDARD_S, _PAUSE_MAX_S, _WIEDERHOLUNGEN = 5.0, 60.0, 3


async def _mit_drosselung(aufruf):
    """`aufruf` ist ein Coroutine-Erzeuger, der eine Graph-Antwort liefert. Bei 429 wartet der ganze Poll
    (Retry-After, höchstens _PAUSE_MAX_S) und der Aufruf wird wiederholt; bleibt es bei 429, geht die letzte
    Antwort an den Aufrufer (Ergebnis „fehler“, nächster Takt versucht es erneut)."""
    for _versuch in range(_WIEDERHOLUNGEN + 1):
        warte = _pause_bis["t"] - time.monotonic()
        if warte > 0:
            await asyncio.sleep(warte)
        resp = await aufruf()
        if resp.status_code != 429:
            return resp
        _drosselung["n"] += 1
        try:
            dauer = float((getattr(resp, "headers", None) or {}).get("Retry-After", _PAUSE_STANDARD_S))
        except (TypeError, ValueError):
            dauer = _PAUSE_STANDARD_S
        neu = time.monotonic() + min(max(dauer, 0.0), _PAUSE_MAX_S)
        if neu > _pause_bis["t"]:
            log.info("OOO: Microsoft drosselt (HTTP 429, Retry-After %s) — Pause für alle Abfragen %.0f s",
                     (getattr(resp, "headers", None) or {}).get("Retry-After", "ohne Angabe"), neu - time.monotonic())
            _pause_bis["t"] = neu
    return resp

# Gemeinsamer HTTP-Client EINES Polls (Verbindungspool): poll_alle öffnet ihn, die Graph-Abfragen darin nutzen
# ihn über _http(); außerhalb eines Polls (Einzelaufruf aus der Oberfläche) gilt ein eigener kurzlebiger Client.
# Je Poll statt je Prozess, weil ein Client an die Ereignisschleife gebunden ist und der Scheduler jeden Poll in
# einer neuen Schleife (asyncio.run) ausführt; das Schließen am Pollende (auch bei Abbruch/Herunterfahren)
# geschieht im selben `async with`.
_poll_client: contextvars.ContextVar = contextvars.ContextVar("ooo_poll_client", default=None)


@contextlib.asynccontextmanager
async def _http():
    gemeinsam = _poll_client.get()
    if gemeinsam is not None:
        yield gemeinsam
        return
    async with httpx.AsyncClient() as einzeln:
        yield einzeln
_UEBERSICHT_KEY = "_OOO_UEBERSICHT"   # gecachter Status-Scan fürs Admin-Dashboard
_UEBERSICHT_TTL_S = 300               # 5 Minuten — Dashboard bedient sich daraus

# Begrenzte Nebenläufigkeit im Poll: sequenziell (ein Postfach nach dem
# anderen) würde bei Tausenden Postfächern das 10-Min-Fenster sprengen.
# Der App-Pool + die 429-Drosselbehandlung in graph_client fangen
# gleichzeitige Graph-Aufrufe ab; der Deckel hält die Spitze beherrschbar.
_POLL_PARALLEL = 16


# ── Gebündeltes Lesen (Graph $batch) ──────────────────────────────────────────
# Je Postfach wären es im Lauf ein bis drei GET-Aufrufe (Abwesenheit, Profil, Kalender); bei Tausenden Postfächern
# bestimmt die Zahl der Rundreisen die Laufzeit. Graph nimmt bis zu 20 GET in einer Anfrage ($batch): Der Poll liest
# Abwesenheit und fehlende Profile vorab so und legt sie ab; `_get_setting` und `get_user` bedienen sich daraus und
# fragen nur dort einzeln, wo das Bündeln nichts geliefert hat. Die Drosselung bleibt dieselbe: Teilantworten mit 429
# setzen EINE gemeinsame Pause (größtes Retry-After) und gehen im nächsten Bündel erneut hinaus, nie einzeln.
_BATCH_GROESSE = 20
_batch_vorab: dict[str, tuple[int, dict]] = {}     # upn → (Status, Rumpf) der Abwesenheitsabfrage dieses Polls


def _retry_after(kopf) -> float:
    try:
        return float((kopf or {}).get("Retry-After", _PAUSE_STANDARD_S))
    except (TypeError, ValueError):
        return _PAUSE_STANDARD_S


async def _batch_lesen(client, token: str, pfade: list[str],
                       kopf: dict | None = None) -> dict[str, tuple[int, dict]]:
    """GET `pfade` (relativ zu v1.0) gebündelt → {pfad: (status, rumpf)} für alle ENDGÜLTIGEN Antworten. Bei 429
    wartet der ganze Poll auf das größte Retry-After der Bündelantwort und die betroffenen Pfade kommen in die nächste
    Runde (höchstens _WIEDERHOLUNGEN); bei 5xx genau eine Wiederholung. Was danach offen bleibt, fehlt im Ergebnis
    (der Aufrufer fragt es einzeln)."""
    offen = list(dict.fromkeys(pfade))
    fertig: dict[str, tuple[int, dict]] = {}
    fehl_5xx: set[str] = set()
    for _runde in range(_WIEDERHOLUNGEN + 2):
        if not offen:
            break
        warte = _pause_bis["t"] - time.monotonic()
        if warte > 0:
            await asyncio.sleep(warte)
        gruppen = [offen[i:i + _BATCH_GROESSE] for i in range(0, len(offen), _BATCH_GROESSE)]
        sem = asyncio.Semaphore(_POLL_PARALLEL)
        wieder: list[str] = []
        pause = 0.0

        async def _eine(gruppe: list[str]) -> None:
            nonlocal pause
            rumpf = {"requests": [{"id": str(i), "method": "GET", "url": p, **({"headers": kopf} if kopf else {})}
                                  for i, p in enumerate(gruppe)]}
            async with sem:
                try:
                    resp = await client.post(f"{_GRAPH}/$batch", json=rumpf, timeout=30,
                                             headers={"Authorization": f"Bearer {token}"})
                except Exception as exc:                           # noqa: BLE001
                    log.warning("OOO-Bündel fehlgeschlagen: %s", exc)
                    return
            if resp.status_code == 429:
                _drosselung["n"] += 1
                pause = max(pause, _retry_after(getattr(resp, "headers", None)))
                wieder.extend(gruppe)
                return
            if not resp.is_success:
                return
            antworten = {a.get("id"): a for a in (resp.json().get("responses") or [])}
            for i, p in enumerate(gruppe):
                a = antworten.get(str(i))
                if not a:
                    continue
                st = int(a.get("status") or 0)
                if st == 429:
                    _drosselung["n"] += 1
                    pause = max(pause, _retry_after(a.get("headers")))
                    wieder.append(p)
                elif st >= 500:
                    if p in fehl_5xx:
                        continue                                   # zweiter Fehlschlag: Einzelweg
                    fehl_5xx.add(p)
                    wieder.append(p)
                else:
                    fertig[p] = (st, a.get("body") or {})

        await asyncio.gather(*[_eine(g) for g in gruppen])
        if pause > 0:
            neu = time.monotonic() + min(pause, _PAUSE_MAX_S)
            if neu > _pause_bis["t"]:
                log.info("OOO: Microsoft drosselt (HTTP 429, Retry-After %.0f) — Pause für alle Abfragen %.0f s",
                         pause, neu - time.monotonic())
                _pause_bis["t"] = neu
        offen = wieder
    return fertig


async def _vorab_lesen(upns: list[str], token: str, kalender: list[str] | None = None,
                       jetzt=None) -> None:
    """Abwesenheit aller Graph-Postfächer, die noch nicht gemerkten Profile und die Kalender der genannten Postfächer
    (`kalender`: die, deren Cache abgelaufen ist und die ihn brauchen) gebündelt lesen (siehe oben)."""
    from datetime import datetime, timezone
    _batch_vorab.clear()
    _batch_kalender.clear()
    if not upns:
        return
    felder = graph_client._build_select_fields()
    pfad_abw = {u: f"/users/{u}/mailboxSettings/automaticRepliesSetting" for u in upns}
    pfad_prof = {u: f"/users/{u}?$select={felder}" for u in upns if not graph_client.profil_im_speicher(u)}
    jetzt = jetzt or datetime.now(timezone.utc)
    pfad_kal = {u: _kalender_pfad(u, jetzt) for u in (kalender or [])}
    async with _http() as client:
        erg = await _batch_lesen(client, token, list(pfad_abw.values()) + list(pfad_prof.values()))
        erg_kal = (await _batch_lesen(client, token, list(pfad_kal.values()), kopf={"Prefer": 'outlook.timezone="UTC"'})
                   if pfad_kal else {})
    for u, p in pfad_kal.items():
        if p in erg_kal and erg_kal[p][0] in (200, 403):
            _batch_kalender[u.lower()] = erg_kal[p]
    for u, p in pfad_abw.items():
        if p in erg and erg[p][0] in (200, 403):
            _batch_vorab[u.lower()] = erg[p]
    for u, p in pfad_prof.items():
        if p in erg and erg[p][0] == 200:
            graph_client.profile_vorbelegen(u, erg[p][1])


# ── Zustand (zuletzt gesetzter Text je Postfach) ──────────────────────────────

_TEXTFELDER = ("intern", "extern", "render", "render_extern")


def _marke(text) -> str | None:
    """Kurze Kennung eines Abwesenheitstextes. Der Zustand merkt sich je Postfach nur, OB ein Text sich geändert hat
    (Gleichheitsprüfung), nie den Text selbst: bei Tausenden Postfächern wären die HTML-Fassungen der größte Teil der
    Einstellungsdatei, und jede Speicherung der Oberfläche schriebe sie mit."""
    import hashlib
    return None if text is None else hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:20]


def _gemerkt(merk: dict, feld: str):
    """Kennung des zuletzt gesetzten Textes `feld` (intern/extern/render/render_extern); None, wenn keine gemerkt ist.
    Ein Eintrag im älteren Aufbau trägt den Text selbst: seine Kennung wird bei Bedarf berechnet."""
    if feld in merk:
        return _marke(merk[feld])
    return merk.get(feld + "_h")


def _schlank(merk: dict) -> dict:
    """Eintrag im Kennungs-Aufbau (Texte durch Kennungen ersetzt); Kalender-Cache und Fenstermarke bleiben."""
    neu = {k: v for k, v in merk.items() if k not in _TEXTFELDER}
    for feld in _TEXTFELDER:
        if feld in merk:
            neu[feld + "_h"] = _marke(merk[feld])
    return neu


def _state() -> dict:
    return dict(settings_store.get(_STATE_KEY) or {})


def _state_arbeitskopie() -> tuple[dict, dict]:
    """(Arbeitskopie, Fingerabdrücke) des Zustands für einen Poll. Die Kopie ist tief: Der Poll ändert Einträge an Ort
    und Stelle, und die gespeicherten Einträge dürfen dabei nicht schon vor dem Schreiben mitwandern — sonst lässt sich
    „geändert“ nicht von „gleich“ trennen. Die Fingerabdrücke halten fest, was der Poll VORFAND; nur Einträge, die er
    selbst verändert hat, schreibt er zurück (ein Eintrag, den währenddessen die Oberfläche geändert hat, bleibt)."""
    import copy
    gespeichert = _state()
    return copy.deepcopy(gespeichert), {u: _fingerabdruck(e) for u, e in gespeichert.items()}


def _fingerabdruck(eintrag) -> bytes:
    import hashlib
    return hashlib.sha1(json.dumps(eintrag, sort_keys=True, default=str).encode("utf-8"), usedforsecurity=False).digest()


def _state_geaendert(state: dict, vorher: dict) -> dict:
    """Die Einträge, die der Poll gegenüber dem Vorgefundenen geändert oder neu angelegt hat."""
    return {u: e for u, e in state.items() if vorher.get(u) != _fingerabdruck(e)}


def _state_speichern(state: dict, nur: list[str] | None = None) -> None:
    """Einträge des Zustands speichern — NUR die genannten (`nur`, Kleinschreibung), ohne `nur` alle von `state`.
    Fremde Einträge, die ein anderer Faden geändert hat, bleiben (settings_store.sammelschreiben). Wer nur EINEN
    Postfach-Eintrag geändert hat (Self-Service), nennt ihn."""
    eintraege = state if nur is None else {u: state[u] for u in nur if u in state}
    settings_store.sammelschreiben(zusammenfuehren={_STATE_KEY: eintraege})


# ── Zeitraum-Text ─────────────────────────────────────────────────────────────

def _dt(wert: dict | None) -> datetime | None:
    """Graph dateTimeTimeZone → datetime (naiv, lokale Anzeige reicht)."""
    if not isinstance(wert, dict):
        return None
    roh = (wert.get("dateTime") or "").strip()
    if not roh:
        return None
    try:
        # Graph liefert z.B. "2026-10-01T00:00:00.0000000"
        return datetime.fromisoformat(roh.split(".")[0])
    except ValueError:
        return None


def _lokal_datum(wert: dict | None) -> datetime | None:
    """Eine Graph-dateTimeTimeZone in die konfigurierte Anzeige-Zeitzone
    (`LOG_TIMEZONE`, Vorgabe Europe/Berlin) umrechnen — als naive lokale Zeit.

    ⚠️ Grund: Kalendertermine kommen in UTC (Prefer=UTC), native Abwesenheiten in
    ihrer gespeicherten Zone. Ohne Umrechnung stünde nahe Mitternacht das falsche
    Datum im Text (ein Termin 22:00 UTC ist in Berlin bereits der nächste Tag).
    Windows-Zonennamen (z.B. „W. Europe Standard Time") sind nicht per ZoneInfo
    auflösbar; in dem Fall gilt die Angabe als bereits lokal und wird unverändert
    formatiert.
    """
    d = _dt(wert)
    if not d:
        return None
    from datetime import timezone
    from zoneinfo import ZoneInfo
    quelle = (wert.get("timeZone") or "").strip() if isinstance(wert, dict) else ""
    anzeige = settings_store.get("LOG_TIMEZONE") or "UTC"
    try:
        ziel = ZoneInfo(anzeige)
    except Exception:                                              # noqa: BLE001
        return d   # unbekannte Anzeige-Zone → so lassen
    if quelle.upper() == "UTC" or quelle == "":
        aware = d.replace(tzinfo=timezone.utc)
    else:
        try:
            aware = d.replace(tzinfo=ZoneInfo(quelle))
        except Exception:                                         # noqa: BLE001
            return d   # Windows-Name o.ä. → bereits lokal, unverändert lassen
    return aware.astimezone(ziel).replace(tzinfo=None)


@dataclass(frozen=True)
class Zeitraum:
    """Ein Abwesenheitsfenster in Worten: `de` für {{ oof.zeitraum }}, `en` für
    {{ oof.period }}, `ab`/`bis` als reine Daten (TT.MM.JJJJ) für
    {{ oof.abwesend_ab }}/{{ oof.abwesend_bis }}. Alles leer ohne Zeitplan."""
    de: str = ""
    en: str = ""
    ab: str = ""
    bis: str = ""


def _zeitraum_aus(start: datetime | None, ende: datetime | None) -> Zeitraum:
    """EINE Stelle, die aus Start/Ende (lokal, naiv) den Text baut — für die
    native Abwesenheit, Kalendertermine, die Ankündigung, Self-Service und Admin.

    Zwei Regeln:

    * **Uhrzeit nennen, wo der Tag nicht ganz gemeint ist.** Bei 01:30–12:00
      wäre „am 11.10.2026 abwesend" falsch — wer um 13:00 schreibt, läse
      etwas Falsches. Ganztägig heißt: Beginn 00:00, Ende 23:59.
    * **Ende um 00:00 ist das Ende des Vortags.** So enden ganztägige
      Kalendertermine und viele Outlook-Abwesenheiten. Ohne die Regel hieß ein
      eintägiger Termin am 10.10. „vom 10.10. bis 11.10.".
    """
    from datetime import timedelta
    if (ende is not None and (ende.hour, ende.minute) == (0, 0)
            and (start is None or ende.date() > start.date())):
        ende = ende - timedelta(minutes=1)
    zs = f"{start:%H:%M}" if start and (start.hour, start.minute) != (0, 0) else ""
    ze = (f"{ende:%H:%M}" if ende and (ende.hour, ende.minute) not in ((23, 59), (0, 0))
          else "")      # 00:00 hier nur noch bei leerem Fenster (Start = Ende) → ganztägig
    ab = f"{start:%d.%m.%Y}" if start else ""
    bis = f"{ende:%d.%m.%Y}" if ende else ""
    if ab and ab == bis:
        if zs and ze:
            return Zeitraum(f"am {ab} von {zs} bis {ze} Uhr", f"on {ab} from {zs} to {ze}", ab, bis)
        if zs:
            return Zeitraum(f"am {ab} ab {zs} Uhr", f"on {ab} from {zs}", ab, bis)
        if ze:
            return Zeitraum(f"am {ab} bis {ze} Uhr", f"on {ab} until {ze}", ab, bis)
        return Zeitraum(f"am {ab}", f"on {ab}", ab, bis)

    def de(d: str, z: str) -> str:
        return f"{d}, {z} Uhr" if z else d

    def en(d: str, z: str) -> str:
        return f"{d}, {z}" if z else d
    if ab and bis:
        return Zeitraum(f"vom {de(ab, zs)} bis {de(bis, ze)}",
                        f"from {en(ab, zs)} to {en(bis, ze)}", ab, bis)
    if bis:
        return Zeitraum(f"bis {de(bis, ze)}", f"until {en(bis, ze)}", ab, bis)
    if ab:
        return Zeitraum(f"ab {de(ab, zs)}", f"from {en(ab, zs)}", ab, bis)
    return Zeitraum()


def zeitraum(setting: dict) -> Zeitraum:
    """Zeitraum aus einem automaticRepliesSetting. Nur bei `status == "scheduled"`
    gibt es Start/Ende; bei `alwaysEnabled` (unbefristet) bleibt alles leer —
    die Vorlage muss das aushalten."""
    if setting.get("status") != "scheduled":
        return Zeitraum()
    return _zeitraum_aus(_lokal_datum(setting.get("scheduledStartDateTime")),
                         _lokal_datum(setting.get("scheduledEndDateTime")))


def zeitraum_text(setting: dict) -> str:
    """Deutscher Zeitraum aus dem OOF-Setting, oder "" ohne Zeitplan."""
    return zeitraum(setting).de


def start_ende_text(setting: dict) -> tuple[str, str]:
    """(ab, bis) als einzelne Datumsstrings (TT.MM.JJJJ) für die Platzhalter
    `{abwesend_ab}`/`{abwesend_bis}`. Leer, wenn ohne Zeitplan."""
    z = zeitraum(setting)
    return z.ab, z.bis


# ── Zeitraum-Eingabe ↔ Graph-Setting (geteilt von Self-Service UND Admin) ──────

def als_utc(datum: str, uhrzeit: str) -> dict:
    """Ein lokales Datum (YYYY-MM-DD) + Uhrzeit (HH:MM:SS) → Graph-dateTimeTimeZone
    in UTC. „Lokal" = Anzeige-Zeitzone (LOG_TIMEZONE). Wir rechnen die lokale
    Wand-Uhrzeit in einen eindeutigen UTC-Zeitpunkt um und senden timeZone=UTC
    (Graph-sicher; Windows-/IANA-Namen sind beim Schreiben heikel)."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    try:
        tz = ZoneInfo(settings_store.get("LOG_TIMEZONE") or "UTC")
    except Exception:                                              # noqa: BLE001
        tz = timezone.utc
    lokal = datetime.fromisoformat(f"{datum}T{uhrzeit}").replace(tzinfo=tz)
    utc = lokal.astimezone(timezone.utc)
    return {"dateTime": utc.strftime("%Y-%m-%dT%H:%M:%S.0000000"), "timeZone": "UTC"}


def synth_setting(status: str, start: str, ende: str,
                  start_zeit: str = "", ende_zeit: str = "") -> dict:
    """Ein automaticRepliesSetting-ähnliches dict aus Nutzereingaben bauen, damit
    zeitraum_text()/start_ende_text() denselben Text liefern wie im Betrieb.
    `start`/`ende` sind ISO-Datumsangaben (YYYY-MM-DD). Ohne Uhrzeiten (ganztägig)
    gilt lokal `start` 00:00 bis `ende` 23:59."""
    s: dict = {"status": status}
    if status == "scheduled":
        if start:
            s["scheduledStartDateTime"] = als_utc(start, f"{start_zeit}:00" if start_zeit else "00:00:00")
        if ende:
            s["scheduledEndDateTime"] = als_utc(ende, f"{ende_zeit}:00" if ende_zeit else "23:59:59")
    return s


def bestehende_texte(setting: dict) -> tuple[str, str]:
    """(intern, extern), wie sie in Exchange stehen. Ohne zugewiesene Vorlage bleiben sie, geschaltet wird nur der Status."""
    intern = setting.get("internalReplyMessage") or ""
    return intern, setting.get("externalReplyMessage") or intern


def text_fehlt(status: str, *texte: str) -> str:
    """Warum sich die Abwesenheit so nicht einschalten lässt, oder "": Ohne Text ginge eine leere Antwort hinaus. Exchange
    liefert für „kein Text“ ein leeres HTML-Gerüst, deshalb zählt nur, was ohne Auszeichnung übrig bleibt."""
    if status == "disabled" or any(_html.unescape(re.sub(r"<[^>]+>", "", t or "")).strip() or "<img" in (t or "").lower() for t in texte):
        return ""
    return ("Für dich ist noch kein Antworttext hinterlegt, Absender bekämen eine leere Antwort. "
            "Bitte melde dich bei der IT oder trag den Text in Outlook unter „Automatische Antworten“ ein.")


def zeitraum_fehler(setting: dict) -> str:
    """Warum dieser Zeitplan nicht gespeichert werden darf, oder "".

    EINE Prüfung für Self-Service und Admin-Dashboard. Ohne sie nähme /self
    „bis 09.10. — von 11.10." ohne Widerspruch an, und die Vorschau zeigte
    „vom 11.10.2026 bis 09.10.2026 abwesend"."""
    if setting.get("status") != "scheduled":
        return ""
    start = _dt(setting.get("scheduledStartDateTime"))
    ende = _dt(setting.get("scheduledEndDateTime"))
    if not start or not ende:
        return "Bitte wähle Von und Bis."
    if ende <= start:
        return "„Bis“ liegt nicht nach „Von“. Bitte prüfe die beiden Angaben."
    if ende <= datetime.now(timezone.utc).replace(tzinfo=None):
        return "Dieser Zeitraum ist schon vorbei."
    return ""


def datum_zeit(d: dict | None) -> tuple[str, str]:
    """(YYYY-MM-DD, HH:MM) in lokaler Anzeigezeit aus einer Graph-dateTimeTimeZone."""
    dt = _lokal_datum(d)
    return (f"{dt:%Y-%m-%d}", f"{dt:%H:%M}") if dt else ("", "")


def ankuendigung_ins_eintrag(eintrag: dict, ann: dict) -> None:
    """Ankündigungs-Einstellungen aus der Oberfläche in einen Postfach-Eintrag
    schreiben — serverseitig validiert/geklemmt, dem Client nie geglaubt. `ann` ist
    das `announce`-Objekt (Self-Service UND Admin nutzen denselben Weg)."""
    eintrag["oof_announce"] = (ann.get("an") is not False)
    eintrag["oof_announce_mode"] = "tage" if ann.get("mode") == "tage" else "anzahl"
    try:
        x = int(ann.get("x") or 3)
    except (TypeError, ValueError):
        x = 3
    eintrag["oof_announce_x"] = min(50, max(1, x))
    eintrag["oof_announce_privat"] = (ann.get("privat") is not False)
    eintrag["oof_announce_extern"] = bool(ann.get("extern"))


# ── Vorlagenauswahl ───────────────────────────────────────────────────────────

def oof_vorlage_fuer(sender: str, mailbox_cfg: dict, sender_cfg: dict) -> str:
    """Name der oof-Vorlage für einen Absender, oder "" wenn keine.

    Dieselbe Auflösung wie die Signatur (policies.aufloesen): die Wahl des
    Postfachs (`oof_template`, auch "" = keine), sonst der Gruppen-, sonst der
    globale Default; fest geschrieben gilt der Standard (policies.py).
    """
    return _policies.vorlage_fuer(sender, "oof", mailbox_cfg, sender_cfg)


# ── Text rendern ──────────────────────────────────────────────────────────────

_TABELLE_RE = re.compile(r'<table\b[^>]*style="([^"]*)"[^>]*>(.*?)</table>', re.DOTALL | re.I)
_ROW_RE = re.compile(r'<tr\b[^>]*>(.*?)</tr>', re.DOTALL | re.I)
_CELL_RE = re.compile(r'<td\b[^>]*>(.*?)</td>', re.DOTALL | re.I)
_FONT_KEYS = ("font-family", "font-size", "color")


def _nachricht_als_absatz(html: str) -> str:
    """Wandelt die einspaltige Baukasten-Tabelle der OOF-Nachricht in <p>-Absätze.

    Grund: Outlooks Word-Engine
    vergibt BREITENLOSEN Tabellenzellen `width:24pt` und kollabiert den Text auf ein
    Wort pro Zeile. Ein echter Absatz entgeht dem. Betrifft NUR den Nachrichtentext
    — die Signatur (separat angehängt) bleibt Baukasten.

    Konservativ: greift nur bei GENAU EINER, nicht verschachtelten Tabelle. Bei
    etwas Komplexerem bleibt das HTML unverändert — eine mehrspaltige/verschachtelte
    Vorlage soll nicht zerlegt werden. Inline-Auszeichnung (Links, <strong>) im
    Zellinhalt bleibt erhalten."""
    if html.count("<table") != 1 or "<td" not in html:
        return html
    m = _TABELLE_RE.search(html)
    if not m:
        return html
    tbl_style, inner = m.group(1), m.group(2)
    font = ";".join(p.strip() for p in tbl_style.split(";")
                    if any(p.strip().lower().startswith(k) for k in _FONT_KEYS))
    absaetze: list[str] = []
    for row in _ROW_RE.findall(inner):
        zelle = _CELL_RE.search(row)
        if not zelle:
            continue
        text = zelle.group(1).strip()
        if not text or text.replace("&nbsp;", "").strip() == "":
            continue  # Abstandszeile des Baukastens
        stil = "margin:0 0 10px 0" + (";" + font if font else "")
        absaetze.append(f'<p style="{stil}">{text}</p>')
    return "".join(absaetze) if absaetze else html


def _period_en(ab: str, bis: str) -> str:
    """Englische Entsprechung zu zeitraum_text, als Baustein {{ oof.period }}:
    'from X to Y' / 'on X' (Ein-Tages) / 'until Y' / 'from X'; leer ohne Daten.
    Das Datumsformat bleibt wie in der deutschen Fassung (TT.MM.JJJJ) — nur die
    Bindewörter sind englisch."""
    if ab and bis:
        return f"on {ab}" if ab == bis else f"from {ab} to {bis}"
    if bis:
        return f"until {bis}"
    if ab:
        return f"from {ab}"
    return ""


def render_oof(user_data, template_name: str, zeitraum: str,
               ab: str = "", bis: str = "",
               anhang_html: str = "", anhang_txt: str = "",
               ankuendigung: str = "", announcement: str = "",
               period: str | None = None) -> tuple[str, str]:
    """(html, txt) der Abwesenheitsnotiz aus der oof-Vorlage.

    Die Vorlage kennt alle Signatur-Variablen (`{{ user.x }}`, `{{ custom_u.x }}`,
    `{{ custom.x }}` …) — derselbe Kontext wie beim Versand (signature_engine._kontext).
    Die abwesenheitsspezifischen Werte stehen in ZWEI Formen bereit — bewusst
    redundant, damit beide Bedienweisen funktionieren:

      bevorzugt, mit oof-Präfix:  {{ oof.name }} {{ oof.zeitraum }}
                                  {{ oof.abwesend_ab }} {{ oof.abwesend_bis }} {{ oof.period }}
      als Kurzform:               {oof.name} {oof.zeitraum} {oof.period} …
      Rückwärtskompatibel (alt):  {{ name }} {{ zeitraum }} {{ abwesend_ab }}
                                  {{ abwesend_bis }} bzw. {name} {zeitraum} …

    `{{ oof.period }}` ist die englische Fassung von `{{ oof.zeitraum }}`
    (from … to …). Datumsangaben gibt es nur bei geplanter Abwesenheit
    (`scheduled`); sonst sind sie leer, und die Vorlage sollte das aushalten.

    `anhang_html`/`anhang_txt` werden ANGEHÄNGT (Signatur/Banner, siehe
    _oof_anhang) — nach dem oof-Text, wie bei normaler Mail.
    """
    name = getattr(user_data, "displayName", "") or ""
    # `period` kommt aus Zeitraum.en (mit Uhrzeit). Nur wer ohne ruft — die
    # Vorlagen-Vorschau mit Beispieldaten —, bekommt die reine Datumsfassung.
    if period is None:
        period = _period_en(ab, bis)
    # oof-Namensraum (bevorzugt) + alte unpräfixierte Form (Bestandsvorlagen
    # nutzen {{ zeitraum }}) — beide als echte Template-Variablen.
    oof_ns = {"name": name, "zeitraum": zeitraum, "period": period,
              "abwesend_ab": ab, "abwesend_bis": bis,
              "ankuendigung": ankuendigung, "announcement": announcement}
    extra = {"oof": oof_ns,
             "name": name, "zeitraum": zeitraum, "abwesend_ab": ab, "abwesend_bis": bis}
    html, txt = signature_engine.render(user_data, template_name=template_name, extra=extra)
    # Kurzform {…} als Alias: Textersetzung nach dem Rendern — mit und ohne Präfix.
    ersetzungen = {"{oof.name}": name, "{oof.zeitraum}": zeitraum, "{oof.period}": period,
                   "{oof.abwesend_ab}": ab, "{oof.abwesend_bis}": bis,
                   "{oof.ankuendigung}": ankuendigung, "{oof.announcement}": announcement,
                   "{name}": name, "{zeitraum}": zeitraum,
                   "{abwesend_ab}": ab, "{abwesend_bis}": bis}
    for marke, wert in ersetzungen.items():
        html = html.replace(marke, _html.escape(wert))
        txt = txt.replace(marke, wert)
    # Nachrichtentext als Absatz statt Tabelle (Outlook-robust, siehe Funktion).
    html = _nachricht_als_absatz(html)
    if anhang_html:
        html = html + anhang_html
    if anhang_txt:
        txt = (txt + "\n" + anhang_txt) if txt else anhang_txt
    return html, txt


def _oof_anhang(user_data, sender: str, mailbox_cfg: dict, sender_cfg: dict) -> tuple[str, str]:
    """(html, txt) der optional unter die Abwesenheit gehängten Signatur, Banner
    und Disclaimer — in dieser Reihenfolge, wie im Mailweg.

    Gesteuert über OOO_APPEND_SIGNATURE / OOO_APPEND_BANNER / OOO_APPEND_DISCLAIMER. Nutzt dieselbe
    Richtlinien-/Postfach-Auflösung wie der normale Mailweg, damit dieselbe
    Signatur erscheint, die der Absender sonst trägt.

    ⚠️ Statischer Schnappschuss. Bilder bleiben hier `data:`-URIs —
    anders als im Mailweg wandelt nichts sie in CID-Anhänge um (eine native
    Abwesenheitsantwort hat keine Anhänge). Outlook & Co. zeigen sie an; Gmail
    blendet `data:`-Bilder aus.
    """
    schalter = {"sig": settings_store.get("OOO_APPEND_SIGNATURE"),
                "banner": settings_store.get("OOO_APPEND_BANNER"),
                "disclaimer": settings_store.get("OOO_APPEND_DISCLAIMER")}
    if not any(schalter.values()):
        return "", ""       # nichts anzuhängen — Richtlinien-Auflösung gar nicht nötig
    teile = oof_anhang_teile(user_data, sender, mailbox_cfg, sender_cfg,
                             [slot for slot, an in schalter.items() if an])
    parts_html = [h for h, _t in teile.values() if h.strip()]
    parts_txt = [t for _h, t in teile.values() if t.strip()]
    return "".join(parts_html), "\n".join(parts_txt)


def oof_anhang_teile(user_data, sender: str, mailbox_cfg: dict | None, sender_cfg: dict | None,
                     slots=("sig", "banner", "disclaimer")) -> dict[str, tuple[str, str]]:
    """{slot: (html, txt)} der Teile, die unter eine Abwesenheitsnotiz gehören
    können — in der Reihenfolge Signatur, Banner, Disclaimer. EINE Quelle für
    `_oof_anhang` und die Vorschau der Self-Service-Seite. Ohne Kampagne: Die
    Notiz ist ein Schnappschuss (tests/test_banner_campaigns.py,
    _BANNER_OHNE_KAMPAGNE)."""
    teile: dict[str, tuple[str, str]] = {}
    if sender_cfg is None:
        import mailbox_match
        sender_cfg = mailbox_match.match_sender(
            mailbox_cfg if mailbox_cfg is not None else (settings_store.get("MAILBOX_CONFIG") or {}),
            sender) or {}
    if _policies.ohne_signatur(sender_cfg):
        return teile        # nur S/MIME: auch unter der Notiz nichts (policies.ohne_signatur)
    vorlagen = _policies.aufloesen(sender, mailbox_cfg, sender_cfg)
    for slot in ("sig", "banner", "disclaimer"):
        if slot in slots and vorlagen[slot]:
            teile[slot] = (signature_engine.render(user_data, template_name=vorlagen[slot]) if slot == "sig"
                           else signature_engine.render_zusatz(user_data, vorlagen[slot]))
    return teile


# ── Kein Zugriff: Ursache und Dauer ───────────────────────────────────────────
# Ein 403 heißt nicht automatisch „MailboxSettings.ReadWrite ist nicht per
# Admin-Consent erteilt“. Nach dem Aktivieren eines Postfachs antwortet Graph
# auch `ErrorAccessDenied … [RAOP] : Blocked by tenant configured AppOnly
# AccessPolicy settings`, obwohl das Postfach korrekt in der Scope-Gruppe der
# App steht (Test-ApplicationAccessPolicy: Granted): Graph hält App-Berechtigungen 30 Minuten bis
# 2 Stunden im Zwischenspeicher (Microsoft, „RBAC for Applications“, Limitations).
# Deshalb: Ursache aus dem Fehlertext, und erst nach ZUGRIFF_GEDULD_STUNDEN als
# Band (webui/deps.py) — vorher ist es der normale Übergang.
ZUGRIFF_GEDULD_STUNDEN = 2
RICHTLINIE = "richtlinie"      # Zugriffsrichtlinie der App (Scope-Gruppe)
ZUSTIMMUNG = "zustimmung"      # Berechtigung fehlt (Admin-Zustimmung)
EWS_IMPERSONATION = "ews"      # lokale Exchange: Dienstkonto darf das Postfach nicht


def _zugriff_datei():
    from pathlib import Path
    return Path(config.DATA_DIR) / "ooo_kein_zugriff.json"


def _zugriff_laden() -> dict:
    import json
    try:
        d = json.loads(_zugriff_datei().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _zugriff_schreiben(d: dict) -> None:
    import json
    ziel = _zugriff_datei()
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        secure_io.write_secret_text(ziel, json.dumps(d))
    except OSError as exc:
        log.warning("Zugriffsstand der Abwesenheit nicht gespeichert: %s", exc)


def zugriff_ursache(fehlertext: str) -> str:
    t = fehlertext or ""
    return RICHTLINIE if ("RAOP" in t or "AccessPolicy" in t) else ZUSTIMMUNG


def _zugriff_merken(upn: str, fehlertext: str, grund: str | None = None) -> None:
    from datetime import datetime, timezone
    grund = grund or zugriff_ursache(fehlertext)
    d = _zugriff_laden()
    e = d.get(upn.lower())
    if e and e.get("grund") == grund:
        return                                   # „seit" bleibt stehen
    d[upn.lower()] = {"seit": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "grund": grund}
    _zugriff_schreiben(d)


def _zugriff_ok(upn: str) -> None:
    d = _zugriff_laden()
    if upn.lower() in d:
        del d[upn.lower()]
        _zugriff_schreiben(d)


def zugriff_stand() -> list[dict]:
    """[{upn, grund, seit, stunden, lange}] der aktiven Postfächer ohne Zugriff."""
    from datetime import datetime, timezone
    aktiv = {u.lower() for u, _c in _aktive_postfaecher(settings_store.get("MAILBOX_CONFIG") or {})}
    jetzt = datetime.now(timezone.utc)
    stand = []
    for upn, e in sorted(_zugriff_laden().items()):
        if upn not in aktiv or not isinstance(e, dict):
            continue
        try:
            stunden = (jetzt - datetime.fromisoformat(e.get("seit", ""))).total_seconds() / 3600
        except ValueError:
            stunden = 0.0
        stand.append({"upn": upn, "grund": e.get("grund", ZUSTIMMUNG), "seit": e.get("seit", ""),
                      "stunden": round(stunden, 1),
                      "lange": stunden >= ZUGRIFF_GEDULD_STUNDEN})
    return stand


def zugriff_meldung(upn: str) -> str:
    """Kurzer Text für eine 403 beim Lesen/Speichern — nach der erkannten Ursache.
    EINE Quelle für Admin-Seite und Self-Service — „Consent fehlt“ wäre falsch,
    wenn es die Zugriffsrichtlinie ist."""
    e = _zugriff_laden().get(upn.lower()) or {}
    if e.get("grund") == EWS_IMPERSONATION:
        return ("Kein Zugriff auf die Abwesenheit: Das Dienstkonto der lokalen Exchange darf "
                "dieses Postfach nicht (Management Scope/ApplicationImpersonation).")
    if e.get("grund") == RICHTLINIE:
        return ("Kein Zugriff auf die Postfacheinstellungen: Die Zugriffsrichtlinie der "
                "Gateway-App sperrt dieses Postfach. Nach einer neuen Freigabe dauert es bei "
                "Microsoft bis zu 2 Stunden, bis sie wirkt.")
    return ("Kein Zugriff auf die Postfacheinstellungen: Die Berechtigung "
            "MailboxSettings.ReadWrite fehlt (Admin-Zustimmung).")


def zugriff_gemeldet() -> dict | None:
    """Für das Band: Postfächer, auf die seit mindestens ZUGRIFF_GEDULD_STUNDEN
    kein Zugriff besteht — {anzahl, postfaecher, richtlinie, zustimmung} oder None."""
    if not zentral_aktiv():
        return None
    lange = [e for e in zugriff_stand() if e["lange"]]
    if not lange:
        return None
    # Derselbe Name wie setup_wizard.run_app_access_policy_sync ihn vergibt.
    gruppe = f"{settings_store.get('GATEWAY_NAME') or 'EXO Signature Gateway'} - App Scope"
    return {"anzahl": len(lange), "postfaecher": [e["upn"] for e in lange[:3]], "gruppe": gruppe,
            "richtlinie": sum(e["grund"] == RICHTLINIE for e in lange),
            "zustimmung": sum(e["grund"] == ZUSTIMMUNG for e in lange),
            "ews": sum(e["grund"] == EWS_IMPERSONATION for e in lange)}


# ── Graph: lesen / schreiben ──────────────────────────────────────────────────

def ews_verfuegbar() -> bool:
    """Ist die Anbindung an die lokale Exchange (EWS) eingerichtet? Dann bekommen
    Hybrid-Nutzer dieselbe Abwesenheitsfunktion wie EXO-Postfächer."""
    import ews_onprem
    return ews_onprem.konfiguriert()


def _ueber_ews(upn: str) -> bool:
    """DIE Weiche: Geht die Abwesenheit dieses Postfachs über EWS statt Graph?

    Nur für Hybrid-Nutzer (Postfach in der lokalen Organisation) UND nur bei
    eingerichteter Anbindung. Ein EXO-Postfach geht NIE über EWS
    (exo_mailboxes.ist_hybrid ist für jedes bekannte EXO-Postfach falsch). Ohne
    Anbindung wird ist_hybrid gar nicht erst befragt — es bleibt beim reinen
    Graph-Weg. Alle Lese-/Schreibwege der Abwesenheit (Abgleich,
    Übersicht, Admin-Editor, Self-Service, Gesundheitsprüfung) laufen über
    _get_setting/_patch_setting und damit über diese eine Stelle.

    Die Entscheidung selbst steht in `ews_onprem.zustaendig` —
    dieselbe Weiche gilt dort auch für das Lesen der CA-Mails beim
    Zertifikatsbezug (`ews_onprem.postfach_weg`)."""
    import ews_onprem
    return ews_onprem.zustaendig(upn)


async def _ews_get(upn: str) -> tuple[str, dict | None]:
    import ews_onprem
    try:
        oof = await asyncio.to_thread(ews_onprem.oof_lesen, upn)
    except ews_onprem.EwsFehler as exc:
        if exc.kein_zugriff:
            _zugriff_merken(upn, exc.detail, grund=EWS_IMPERSONATION)
            return "kein_zugriff", None
        if exc.ausfall:
            _ausfall_codes[exc.code] = _ausfall_codes.get(exc.code, 0) + 1
            return "ausfall", None     # betrifft die Anbindung, nicht dieses Postfach
        return "fehler", None          # ews_onprem hat den Ausgang bereits protokolliert
    except Exception as exc:                                       # noqa: BLE001
        log.warning("OOO lesen (EWS) für %s fehlgeschlagen: %s", upn, exc)
        return "fehler", None
    _zugriff_ok(upn)
    return "ok", ews_onprem.als_graph(oof)


async def _ews_patch(upn: str, setting: dict, inner: dict) -> dict | None:
    """Wie der Graph-PATCH: nur die genannten Felder ändern. EWS ersetzt die
    Einstellung als Ganzes, darum wird mit dem gelesenen Stand zusammengeführt.
    Zurück kommt der von Exchange gespeicherte Stand (Rücklesen) — kanonisch."""
    import ews_onprem
    voll = ews_onprem.aus_graph(setting, inner)
    oof = await asyncio.to_thread(ews_onprem.oof_setzen, upn, **voll)
    return ews_onprem.als_graph(oof)


async def _get_setting(upn: str, token: str) -> tuple[str, dict | None]:
    """(status, automaticRepliesSetting) lesen. status ∈ {ok, kein_zugriff, fehler}."""
    if _ueber_ews(upn):
        return await _ews_get(upn)
    vorab = _batch_vorab.pop(upn.lower(), None)
    if vorab is not None:
        if vorab[0] == 403:
            _zugriff_merken(upn, json.dumps(vorab[1]))
            return "kein_zugriff", None
        _zugriff_ok(upn)
        return "ok", vorab[1]
    url = f"{_GRAPH}/users/{upn}/mailboxSettings/automaticRepliesSetting"
    try:
        async with _http() as client:
            resp = await _mit_drosselung(
                lambda: client.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=15))
        if resp.status_code == 403:
            _zugriff_merken(upn, resp.text)
            return "kein_zugriff", None
        resp.raise_for_status()
        _zugriff_ok(upn)
        return "ok", resp.json()
    except Exception as exc:                                       # noqa: BLE001
        log.warning("OOO lesen für %s fehlgeschlagen: %s", upn, exc)
        return "fehler", None


async def _patch_setting(upn: str, token: str, setting: dict, html: str,
                         html_extern: str | None = None,
                         status: str | None = None,
                         start: dict | None = None, ende: dict | None = None) -> dict | None:
    """intern/extern-Text setzen; optional auch Status + Zeitplan (für die
    Kalender-Automatik). Übergebene Felder werden gesetzt, alle anderen bleiben
    unangetastet. Gibt das von Graph zurückgegebene (kanonische) Setting.

    `html_extern` erlaubt einen abweichenden externen Text (Ankündigung nur intern);
    fehlt er, gilt `html` für beide."""
    extern = html if html_extern is None else html_extern
    inner: dict = {"internalReplyMessage": html, "externalReplyMessage": extern}
    if status:
        inner["status"] = status
    if start:
        inner["scheduledStartDateTime"] = start
    if ende:
        inner["scheduledEndDateTime"] = ende
    if _ueber_ews(upn):
        return await _ews_patch(upn, setting, inner)
    rumpf = {"automaticRepliesSetting": inner}
    url = f"{_GRAPH}/users/{upn}/mailboxSettings"
    async with _http() as client:
        resp = await _mit_drosselung(lambda: client.patch(
            url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=rumpf, timeout=15,
        ))
        resp.raise_for_status()
        daten = resp.json()
    return (daten or {}).get("automaticRepliesSetting")


# ── Kalender-Automatik (opt-in) ────────────────────────────────────────────────

_LOOKAHEAD_TAGE = 120
_KAL_STAND = 2          # Aufbau des Kalender-Caches; 2 = ganztägige Termine in lokaler Mitternacht   # so weit vorausschauen für „Abwesend"-Kalendertermine


def _fenster_texte(start_raw: dict, end_raw: dict) -> Zeitraum:
    """Zeitraum aus den Roh-Datumsangaben eines Kalendertermins — in lokaler
    Anzeigezeit (Kalenderfenster kommt in UTC). Derselbe Text wie für die
    native Abwesenheit (_zeitraum_aus)."""
    return _zeitraum_aus(_lokal_datum(start_raw), _lokal_datum(end_raw))


_batch_kalender: dict[str, tuple[int, dict]] = {}     # upn → (Status, Rumpf) der gebündelt gelesenen Kalenderabfrage


def _kalender_pfad(upn: str, jetzt) -> str:
    """Pfad der Kalenderabfrage (relativ zu v1.0) — die EINE Fassung für Einzel- und Bündelabruf."""
    from datetime import timedelta
    von = jetzt.strftime("%Y-%m-%dT%H:%M:%S")
    bis = (jetzt + timedelta(days=_LOOKAHEAD_TAGE)).strftime("%Y-%m-%dT%H:%M:%S")
    return (f"/users/{upn}/calendarView?startDateTime={von}&endDateTime={bis}"
            f"&$select=start,end,showAs,sensitivity,isAllDay&$top=100&$orderby=start/dateTime")


async def _kalender_oof_events(upn: str, token: str) -> list[dict]:
    """Alle qualifizierenden „Abwesend"-Kalendertermine, sortiert nach Start.

    Qualifizierend = Status `showAs == "oof"` ab der Mindestdauer
    (`OOO_CALENDAR_MIN_HOURS`). Jeder Eintrag ist JSON-serialisierbar (passt in den
    Cache): `{"start": <dateTimeTimeZone>, "end": <…>, "privat": <bool>}`. Rein
    lesend (Calendars.Read). EIN Read für beide Verbraucher — Auto-OOF nimmt daraus
    das maßgebliche Fenster, die Ankündigung die kommenden Termine.

    ⚠️ Rückgabe-Vertrag für den Cache: Eine Liste (auch leer) heißt „zuverlässig
    gelesen". 403 wird als PermissionError geworfen; kalender_events
    speichert dann eine leere Liste MIT Fehlermarke — cachebar, aber
    nicht mit „keine Termine" zu verwechseln. Ein ECHTER Fehler (Netzwerk, 5xx) wird GEWORFEN — sonst würde
    der Cache ein vorübergehendes Problem als „keine Termine" für Stunden
    festschreiben."""
    from datetime import datetime, timezone, timedelta
    min_h = float(settings_store.get("OOO_CALENDAR_MIN_HOURS") or 8)
    jetzt = datetime.now(timezone.utc)
    if _ueber_ews(upn):
        # Hybrid-Nutzer: Kalender in der lokalen Organisation. Dieselben Felder in
        # derselben Form wie Graph — die Auswertung unten bleibt EINE.
        events = await _ews_kalender(upn, jetzt, jetzt + timedelta(days=_LOOKAHEAD_TAGE))
        return _qualifizierende(events, min_h)
    vorab = _batch_kalender.pop(upn.lower(), None)
    url = _kalender_pfad(upn, jetzt)
    try:
        if vorab is not None:
            status, rumpf, fehlertext = vorab[0], vorab[1], json.dumps(vorab[1])
        else:
            async with _http() as client:
                resp = await client.get(f"{_GRAPH}{url}", headers={
                    "Authorization": f"Bearer {token}",
                    "Prefer": 'outlook.timezone="UTC"'}, timeout=20)   # → start/end kommen in UTC
            status, fehlertext = resp.status_code, getattr(resp, "text", "")
            rumpf = resp.json() if 200 <= status < 300 else {}
        if status == 403:
            grund = ("Zugriffsrichtlinie der App" if zugriff_ursache(fehlertext) == RICHTLINIE
                     else "Berechtigung Calendars.Read fehlt")
            log.warning("OOO-Kalender: kein Zugriff auf %s (%s)", upn, grund)
            # NICHT [] liefern: Das hieße „keine Termine“, und die Rücknahme einer
            # Auto-Abwesenheit (setze_fuer_postfach) hielte es für einen gelöschten
            # Termin. kalender_events speichert es mit Fehlermarke.
            raise PermissionError(f"Kalender {upn}: {grund}")
        if not 200 <= status < 300:
            raise RuntimeError(f"HTTP {status}")
        events = rumpf.get("value", [])
    except Exception as exc:                                       # noqa: BLE001
        log.warning("OOO-Kalender lesen für %s fehlgeschlagen: %s", upn, exc)
        raise      # echter Fehler → NICHT cachen (siehe Docstring)
    return _qualifizierende(events, min_h)


async def _ews_kalender(upn: str, von, bis) -> list[dict]:
    """Kalender eines Hybrid-Nutzers per EWS, übersetzt in die Graph-Form.
    Fehlerverhalten wie der Graph-Weg: verweigerter Zugriff → PermissionError
    (gecacht mit Fehlermarke), alles andere wird geworfen (nicht gecacht)."""
    import ews_onprem
    from zoneinfo import ZoneInfo
    try:
        zone = ZoneInfo(settings_store.get("LOG_TIMEZONE") or "UTC")
    except Exception:                                              # noqa: BLE001
        from datetime import timezone
        zone = timezone.utc
    try:
        termine = await asyncio.to_thread(ews_onprem.kalender_lesen, upn, von, bis)
    except ews_onprem.EwsFehler as exc:
        if exc.kein_zugriff:
            raise PermissionError(f"Kalender {upn}: {exc.detail}") from None
        raise              # ews_onprem hat den Ausgang bereits protokolliert
    return ews_onprem.kalender_als_graph(termine, zone)


def _qualifizierende(events: list[dict], min_h: float) -> list[dict]:
    """Aus calendarView-Einträgen (Graph-Form) die „Abwesend“-Termine ab der
    Mindestdauer — für Graph und EWS dieselbe Auswertung."""
    out: list[dict] = []
    for ev in events:
        if ev.get("showAs") != "oof":
            continue
        s, e = _dt(ev.get("start")), _dt(ev.get("end"))
        if not s or not e or (e - s).total_seconds() < min_h * 3600:
            continue
        start, ende = ev.get("start"), ev.get("end")
        if ev.get("isAllDay"):
            start, ende = _ganztaegig_utc(start), _ganztaegig_utc(ende)
        out.append({"start": start, "end": ende,
                    "privat": (ev.get("sensitivity") in ("private", "confidential"))})
    out.sort(key=lambda ev: _dt(ev["start"]) or datetime.max)
    return out


def _ganztaegig_utc(wert: dict | None) -> dict | None:
    """Grenze eines GANZTÄGIGEN Termins → UTC-Zeitpunkt der lokalen Mitternacht.

    Ganztägige Termine haben keine Zeitzone: Graph liefert sie als Mitternacht in
    der angefragten Zone, hier also „00:00 UTC" (Prefer outlook.timezone="UTC").
    Als echter UTC-Zeitpunkt gelesen, begann ein ganztägiger Termin in Berlin um
    02:00 und endete am Folgetag um 02:00 — so stand er in der Ankündigung, und
    die Kalender-Automatik hätte die Abwesenheit zwei Stunden zu spät gestartet.
    Gemeint ist die Mitternacht der Anzeige-Zeitzone (`LOG_TIMEZONE`)."""
    d = _dt(wert)
    if not d:
        return wert
    return als_utc(f"{d:%Y-%m-%d}", "00:00:00")


def _fenster_schluessel(start: dict | None, ende: dict | None) -> str:
    """Kennung eines Auto-Abwesenheitsfensters (auto_win) — EINE Bildungsregel."""
    return f"{(start or {}).get('dateTime')}|{(ende or {}).get('dateTime')}"


def _von_uns_geplant(setting: dict, auto_win: str | None) -> bool:
    """Entspricht die geplante Abwesenheit in Exchange genau dem Fenster, das die
    Kalender-Automatik gesetzt hat? Nur dann darf sie es zurücknehmen — einen von
    Hand geänderten Zeitraum rührt das Gateway nicht an. Verglichen auf die Sekunde
    (Exchange hängt Nachkommastellen an); andere Zeitzone → nicht gleich."""
    if not auto_win or "|" not in auto_win:
        return False
    a_start, a_ende = auto_win.split("|", 1)
    s = setting.get("scheduledStartDateTime") or {}
    e = setting.get("scheduledEndDateTime") or {}
    if any((x.get("timeZone") or "UTC") != "UTC" for x in (s, e)):
        return False
    return ((s.get("dateTime") or "")[:19] == a_start[:19]
            and (e.get("dateTime") or "")[:19] == a_ende[:19])


def _fenster_aus_events(events: list[dict]) -> tuple[dict, dict] | None:
    """Maßgebliches Auto-OOF-Fenster aus der Terminliste: ein gerade laufender
    Termin hat Vorrang, sonst der nächste kommende. (start_raw, end_raw) oder None."""
    from datetime import datetime, timezone
    jetzt_naiv = datetime.now(timezone.utc).replace(tzinfo=None)   # _dt liefert naiv
    kand = []
    for ev in events:
        s, e = _dt(ev.get("start")), _dt(ev.get("end"))
        if s and e:
            kand.append((s, e, ev))
    if not kand:
        return None
    laufend = [k for k in kand if k[0] <= jetzt_naiv <= k[1]]
    wahl = min(laufend or kand, key=lambda k: k[0])
    return wahl[2]["start"], wahl[2]["end"]


def kalender_lesen() -> bool:
    """Hauptschalter `OOO_CALENDAR_READ`: Darf das Gateway Kalender lesen?

    Steht VOR allem anderen: Aus schlägt den Tenant-Default, das Opt-in je
    Postfach und die Ankündigungs-Variable. `is not False`, damit ein fehlender
    Wert (Bestand, Vorgabe) als „an“ gilt."""
    return settings_store.get("OOO_CALENDAR_READ") is not False


def _kalender_auto_an(sender_cfg: dict) -> bool:
    """Ist die Kalender-Automatik für DIESES Postfach aktiv?

    Per-Postfach-Opt-in (`ooo_calendar`, True/False) übersteuert den Tenant-Default
    `OOO_CALENDAR_AUTO`. Fehlt das Feld (der Regelfall), gilt der Default — so
    bleibt die bisherige rein globale Schaltung rückwärtskompatibel, und ein
    Betreiber kann zugleich einzelne Postfächer gezielt ein- oder ausnehmen.
    Über allem steht der Hauptschalter (kalender_lesen)."""
    if not kalender_lesen():
        return False
    v = sender_cfg.get("ooo_calendar")
    if v is None:
        return bool(settings_store.get("OOO_CALENDAR_AUTO"))
    return bool(v)


def _kal_faktor(upn: str) -> float:
    """Je Postfach fester Faktor in [0,8; 1,0] auf die Cache-Laufzeit: Die Kalender liefen sonst alle im selben Takt
    ab (nach einem Neustart oder dem Knopf „Kalender jetzt lesen“ lesen alle Postfächer zugleich). Nur VERKÜRZT, damit
    „spätestens nach OOO_CALENDAR_REFRESH_HOURS“ gilt."""
    import hashlib
    return 0.8 + 0.2 * (hashlib.sha1(upn.lower().encode("utf-8"), usedforsecurity=False).digest()[0] / 255.0)


def _kal_abgelaufen(upn: str, kal: dict, jetzt) -> bool:
    """Ist der Kalender-Cache dieses Postfachs abgelaufen (oder fehlt er)?"""
    from datetime import datetime
    if kal.get("v") != _KAL_STAND or not kal.get("ts"):
        return True
    refresh_h = float(settings_store.get("OOO_CALENDAR_REFRESH_HOURS") or 6)
    try:
        alter = (jetzt - datetime.fromisoformat(kal["ts"])).total_seconds()
    except ValueError:
        return True        # unlesbarer Zeitstempel → als abgelaufen behandeln
    return alter >= refresh_h * 3600 * _kal_faktor(upn)


async def kalender_events(upn: str, token: str, state: dict,
                          *, force: bool = False) -> list[dict]:
    """Qualifizierende „Abwesend"-Termine — aus dem Cache bedient.

    Graph (`calendarView`) wird nur WIRKLICH gelesen, wenn der gecachte Wert älter
    als `OOO_CALENDAR_REFRESH_HOURS` ist oder `force=True` (on-demand beim
    Self-Save). Das ist der Kern der Skalierung: Der OOO-Poll läuft alle 10 Minuten,
    aber der Kalender ändert sich selten — ohne Cache liefe pro Postfach bei jedem
    Poll ein calendarView-Aufruf. EIN gecachter Read speist beide Verbraucher
    (Auto-OOF-Fenster und Ankündigung).

    Gecacht wird je Postfach unter `state[upn]["kal"] = {"ts", "events"}`. Auch eine
    leere Liste (keine Termine) wird gemerkt, damit sie zwischenzeitlich nicht erneut
    abgefragt wird. Ein echter Lesefehler aktualisiert den Cache NICHT (dann gilt der
    vorige Wert weiter, und der nächste Poll versucht es erneut) — nur so wird ein
    vorübergehendes Problem nicht für Stunden als „keine Termine" festgeschrieben.
    Mutiert `state` in-place.

    Hauptschalter aus (kalender_lesen): leere Liste, KEIN Read und kein
    Cache-Eintrag — ein späteres Einschalten liest frisch."""
    from datetime import datetime, timezone
    if not kalender_lesen():
        return []
    merk = state.get(upn.lower())
    if merk is None:
        merk = {}
        state[upn.lower()] = merk
    kal = merk.get("kal") or {}
    if kal.get("v") != _KAL_STAND:
        kal = {}          # älteres Cache-Format (ganztägige Termine anders berechnet)
    jetzt = datetime.now(timezone.utc)
    if not force and not _kal_abgelaufen(upn, kal, jetzt):
        return list(kal.get("events") or [])
    try:
        events = await _kalender_oof_events(upn, token)
    except PermissionError:
        # 403: ändert sich nicht in Minuten → wie bisher zwischenspeichern (sonst
        # jeder Poll ein calendarView-Aufruf), aber als FEHLER markiert — die
        # Rücknahme einer Auto-Abwesenheit darf das nicht als „Termin gelöscht" lesen.
        merk["kal"] = {"ts": jetzt.isoformat(), "events": [], "v": _KAL_STAND, "fehler": "403"}
        return []
    except Exception:                                              # noqa: BLE001
        # Echter Fehler: Cache NICHT anfassen; vorige (ggf. veraltete) Liste liefern.
        return list(kal.get("events") or [])
    merk["kal"] = {"ts": jetzt.isoformat(), "events": events, "v": _KAL_STAND}
    return events


async def kalender_fenster(upn: str, token: str, state: dict,
                           *, force: bool = False) -> tuple[dict, dict] | None:
    """Maßgebliches Auto-OOF-Kalenderfenster, aus dem gecachten Terminlauf
    abgeleitet (ein laufender Termin hat Vorrang, sonst der nächste). Löst nur den
    Cache aus — der eigentliche Read passiert einmal in `kalender_events`."""
    return _fenster_aus_events(await kalender_events(upn, token, state, force=force))


def _vorlage_nutzt_ankuendigung(template_name: str) -> bool:
    """Steht die Ankündigungs-Variable (`oof.ankuendigung`/`oof.announcement`) im
    Quelltext der oof-Vorlage? Das ist das „Vorlagen-Nutzungs-Gate": nur dann wird
    überhaupt der Kalender nach künftigen Abwesenheiten gefragt."""
    if not template_name:
        return False
    import os
    datei = "signature" if template_name in ("", "default") else template_name
    pfad = os.path.join(config.TEMPLATE_DIR, f"{datei}.html")
    try:
        with open(pfad, encoding="utf-8") as f:
            src = f.read()
    except OSError:
        return False
    return "oof.ankuendigung" in src or "oof.announcement" in src


def ankuendigung_moeglich(template_name: str) -> bool:
    """Kann die Ankündigung erscheinen? Nur wenn die Vorlage sie nutzt UND der
    Kalender gelesen werden darf. Dieselbe Frage für Abgleich und Oberfläche
    (Self-Service, Abwesenheits-Seite) — sonst böte die Oberfläche eine
    Einstellung an, die nie wirkt."""
    return kalender_lesen() and _vorlage_nutzt_ankuendigung(template_name)


def _braucht_kalender(sender_cfg: dict, template_name: str = "") -> bool:
    """Braucht dieses Postfach überhaupt einen Kalender-Read?

    Grundlage des „Vorlagen-Nutzungs-Gates": Wo weder die Kalender-Automatik läuft
    noch die zugewiesene Vorlage Kalenderdaten verwendet, wird Graph erst gar nicht
    nach dem Kalender gefragt — der entscheidende Graph-Last-Deckel neben dem Cache."""
    return _kalender_auto_an(sender_cfg) or ankuendigung_moeglich(template_name)


# ── Ankündigung künftiger Abwesenheiten (Variable {{ oof.ankuendigung }}) ──────

def _ankuendigung_einstellungen(sender_cfg: dict) -> dict:
    """Umfang/Filter der Ankündigung. Rangfolge je Feld: Postfach-eigener Wert
    (Self-Service) ÜBER betreiberweiter Vorgabe (`OOO_ANNOUNCE_*`). `an` ob der
    Nutzer die Ankündigung will (Vorgabe ja, sobald die Vorlage die Variable nutzt —
    opt-out je Postfach über `oof_announce=false`), `mode` ∈ {anzahl, tage}, `x` die
    Zahl, `privat` ob private Termine zählen, `extern` ob die Zeile auch im externen
    Text erscheint (Vorgabe nein → nur intern)."""
    g_mode = settings_store.get("OOO_ANNOUNCE_MODE") or "anzahl"
    g_x = settings_store.get("OOO_ANNOUNCE_X")
    g_privat = settings_store.get("OOO_ANNOUNCE_PRIVAT")
    g_extern = settings_store.get("OOO_ANNOUNCE_EXTERN")
    # Postfach-eigener Wert hat Vorrang; fehlt er, gilt die betreiberweite Vorgabe.
    mode = sender_cfg.get("oof_announce_mode") or g_mode
    x_roh = sender_cfg.get("oof_announce_x")
    if x_roh in (None, ""):
        x_roh = g_x if g_x is not None else 3
    privat = sender_cfg.get("oof_announce_privat",
                            g_privat if g_privat is not None else True)
    extern = sender_cfg.get("oof_announce_extern",
                            g_extern if g_extern is not None else False)
    return {
        "an": sender_cfg.get("oof_announce", True) is not False,
        "mode": mode if mode in ("anzahl", "tage") else "anzahl",
        "x": max(1, int(x_roh or 3)),
        "privat": privat is not False,
        "extern": bool(extern),
    }


def _tage(ab: str, bis: str) -> tuple[date, date] | None:
    """(erster, letzter Tag) aus TT.MM.JJJJ-Angaben, oder None."""
    try:
        return (datetime.strptime(ab, "%d.%m.%Y").date(),
                datetime.strptime(bis, "%d.%m.%Y").date())
    except ValueError:
        return None


def _ankuendigung_auswahl(events: list[dict], cfg: dict,
                          oben: tuple[str, str] = ("", "")) -> list[dict]:
    """Aus der (gecachten) Terminliste die anzukündigenden Termine wählen: die
    aktuell LAUFENDE Abwesenheit wird ausgenommen (sie steht schon im OOF-Text),
    vergangene ebenso; danach greift der Umfang (x Termine ODER x Tage) und der
    Privat-Filter. Reine Auswahl-Logik, ohne Graph — damit testbar.

    `oben` = (ab, bis) der Abwesenheit, die der Text selbst nennt (TT.MM.JJJJ).
    Ein Termin, der sich mit diesen Tagen überschneidet, IST diese Abwesenheit
    und wird nicht noch einmal als „weitere" angekündigt — das gilt auch für
    eine geplante, noch nicht begonnene, nicht nur für eine gerade laufende."""
    from datetime import datetime, timezone, timedelta
    jetzt = datetime.now(timezone.utc).replace(tzinfo=None)   # _dt liefert naiv (UTC)
    oben_tage = _tage(*oben)
    kommend: list[tuple[datetime, dict]] = []
    for ev in events:
        s, e = _dt(ev.get("start")), _dt(ev.get("end"))
        if not s or not e:
            continue
        if s <= jetzt <= e:
            continue                 # läuft gerade → steht schon im OOF-Text
        if oben_tage:
            z = _fenster_texte(ev.get("start"), ev.get("end"))
            ev_tage = _tage(z.ab, z.bis)
            if ev_tage and ev_tage[0] <= oben_tage[1] and ev_tage[1] >= oben_tage[0]:
                continue             # dieselbe Abwesenheit wie im Text oben
        if e < jetzt:
            continue                 # vergangen
        if ev.get("privat") and not cfg["privat"]:
            continue
        kommend.append((s, ev))
    kommend.sort(key=lambda t: t[0])
    if cfg["mode"] == "tage":
        grenze = jetzt + timedelta(days=cfg["x"])
        return [ev for s, ev in kommend if s <= grenze]
    return [ev for _s, ev in kommend[:cfg["x"]]]


def _ankuendigung_formatieren(auswahl: list[dict], sprache: str) -> str:
    """Eine fertige Zeile aus den gewählten Terminen. Leer, wenn nichts zu melden.
    Datumsformat wie überall (TT.MM.JJJJ); nur die Bindewörter sind sprachabhängig."""
    teile: list[str] = []
    for ev in auswahl:
        z = _fenster_texte(ev.get("start"), ev.get("end"))
        if not z.ab and not z.bis:
            continue
        teile.append(z.en if sprache == "en" else z.de)
    teile = [t for t in teile if t]
    if not teile:
        return ""
    if sprache == "en":
        return "Further planned absences: " + "; ".join(teile) + "."
    return "Weitere geplante Abwesenheiten: " + "; ".join(teile) + "."


async def ankuendigung_fuer_render(upn: str, token: str, template_name: str,
                                   sender_cfg: dict, state: dict,
                                   oben: tuple[str, str] = ("", "")) -> tuple[str, str]:
    """(de, en) Ankündigungszeilen für die Render-Variablen — oder ("",""), wenn die
    Vorlage die Variable nicht nutzt. Liest den Kalender über den gemeinsamen Cache
    (ein Read speist Auto-OOF und Ankündigung)."""
    if not token or not ankuendigung_moeglich(template_name):
        return "", ""
    cfg = _ankuendigung_einstellungen(sender_cfg)
    if not cfg["an"]:
        return "", ""        # Nutzer hat die Ankündigung für sein Postfach abgeschaltet
    events = await kalender_events(upn, token, state)
    auswahl = _ankuendigung_auswahl(events, cfg, oben)
    return (_ankuendigung_formatieren(auswahl, "de"),
            _ankuendigung_formatieren(auswahl, "en"))


async def render_intern_extern(user_data, upn: str, token: str, template: str,
                               sender_cfg: dict, state: dict, zeitraum: str,
                               ab: str = "", bis: str = "",
                               mit_anhang: bool = True, sender: str = "",
                               period: str | None = None) -> tuple[str, str]:
    """(html_intern, html_extern) der Abwesenheit inkl. Ankündigung und — nach
    OOO_APPEND_SIGNATURE/_BANNER/_DISCLAIMER — Signatur, Banner, Disclaimer darunter.

    Den Anhang berechnet DIESE Funktion, nicht der Aufrufer: Riefe Self-Service
    oder Admin-Dashboard ohne ihn auf, stünde der Text ohne Signatur da, der
    nächste Poll fände ihn abweichend und schriebe ihn neu — und jedes
    Neuschreiben setzt bei Exchange „einmal je Absender" zurück. `mit_anhang=False` nur für eine Vorschau, die Signatur,
    Banner und Disclaimer selbst darunter setzt.

    Die Ankündigung steht standardmäßig NUR im internen Text; ist nichts
    anzukündigen oder „auch extern" gesetzt, sind beide Fassungen gleich (ein
    Render). GEMEINSAM genutzt von Poll (`setze_fuer_postfach`) und Self-Service,
    damit beide Wege denselben Text erzeugen (sonst re-PATCHt der Poll nach jedem
    Self-Save und setzt die Dedup zurück)."""
    anhang_html, anhang_txt = ("", "")
    if mit_anhang:
        anhang_html, anhang_txt = _oof_anhang(
            user_data, sender or upn, settings_store.get("MAILBOX_CONFIG") or {}, sender_cfg)
    ank_de, ank_en = await ankuendigung_fuer_render(upn, token, template, sender_cfg, state,
                                                    oben=(ab, bis))
    html = render_oof(user_data, template, zeitraum, ab, bis,
                      anhang_html, anhang_txt, ank_de, ank_en, period=period)[0]
    if (ank_de or ank_en) and not _ankuendigung_einstellungen(sender_cfg)["extern"]:
        html_extern = render_oof(user_data, template, zeitraum, ab, bis,
                                 anhang_html, anhang_txt, period=period)[0]
    else:
        html_extern = html
    return html, html_extern


# ── Ein Postfach normalisieren ────────────────────────────────────────────────

async def setze_fuer_postfach(upn: str, sender: str, mailbox_cfg: dict,
                              sender_cfg: dict, token: str, state: dict) -> str:
    """Ein Postfach idempotent normalisieren. Gibt eine Ergebniskennung zurück
    und mutiert `state` (in-place) bei Änderungen."""
    template = oof_vorlage_fuer(sender, mailbox_cfg, sender_cfg)
    if not template:
        return KEINE_VORLAGE

    status_lese, setting = await _get_setting(upn, token)
    if status_lese == "kein_zugriff":
        return KEIN_ZUGRIFF
    if status_lese == "ausfall":
        return UEBERSPRUNGEN
    if status_lese != "ok" or setting is None:
        return FEHLER

    # Der Firmentext wird IMMER hinterlegt — auch wenn die Abwesenheit gerade AUS
    # ist. Vorteil: Beim Einschalten in Outlook/OWA steht der einheitliche Text
    # schon da, man sieht sofort, wie die Antwort aussieht. Status und Zeitplan
    # rührt der PATCH nicht an (_patch_setting setzt nur die beiden Texte) — eine
    # ausgeschaltete Abwesenheit bleibt ausgeschaltet, es wird nichts versendet.
    # zeitraum_text() liefert bei ausgeschalteter/unbefristeter Abwesenheit "".
    user_data = await graph_client.get_user(upn)
    z = zeitraum(setting)

    # merk MUSS mit state verknüpft sein: kalender_fenster() legt den Cache unter
    # state[upn]["kal"] ab. Wäre merk eine lose Kopie, ginge dieser Cache verloren.
    merk = state.get(upn.lower())
    if merk is None:
        merk = {}
        state[upn.lower()] = merk
    auto_win = merk.get("auto_win")

    # Kalender-Automatik (opt-in): Ist die Abwesenheit AUS und liegt ein
    # qualifizierender „Abwesend"-Termin vor, aktivieren wir die native Abwesenheit
    # für dessen Fenster — aber nur EINMAL je Fenster (auto_win). Schaltet der
    # Nutzer sie danach von Hand wieder aus, wird NICHT erneut aktiviert.
    # Der Kalender wird über den gecachten Helfer gelesen (Refresh alle N h), und
    # die Automatik gilt per Postfach (ooo_calendar) bzw. per Tenant-Default.
    setze_status = setze_start = setze_ende = None
    if (_kalender_auto_an(sender_cfg)
            and setting.get("status") in (None, "disabled")):
        fenster = await kalender_fenster(upn, token, state)
        if fenster:
            win_key = _fenster_schluessel(*fenster)
            if auto_win != win_key:
                setze_status, setze_start, setze_ende = "scheduled", fenster[0], fenster[1]
                auto_win = win_key
                z = _fenster_texte(fenster[0], fenster[1])
    elif (_kalender_auto_an(sender_cfg) and setting.get("status") == "scheduled"
            and _von_uns_geplant(setting, auto_win)):
        # Rücknahme (Termin gelöscht → Abwesenheit darf nicht anbleiben):
        # Gehört das vom Gateway
        # gesetzte Fenster zu keinem Termin mehr, folgt die Abwesenheit dem
        # nächsten Termin — oder wird ausgeschaltet. NUR nach einem erfolgreichen
        # Kalenderlesen (Cache mit Zeitstempel): Ein Lesefehler ist kein
        # gelöschter Termin.
        events = await kalender_events(upn, token, state)
        _kal = merk.get("kal") or {}
        if _kal.get("ts") and not _kal.get("fehler"):
            vorhanden = {_fenster_schluessel(ev.get("start"), ev.get("end")) for ev in events}
            if auto_win not in vorhanden:
                fenster = _fenster_aus_events(events)
                if fenster:
                    setze_status, setze_start, setze_ende = "scheduled", fenster[0], fenster[1]
                    auto_win = _fenster_schluessel(*fenster)
                    z = _fenster_texte(fenster[0], fenster[1])
                else:
                    setze_status, auto_win = "disabled", None
                    z = zeitraum({**setting, "status": "disabled"})
                log.info("OOO-Kalender: Termin für %s entfallen — Abwesenheit %s", upn,
                         "auf den nächsten Termin verlegt" if fenster else "ausgeschaltet")

    # Intern/extern getrennt rendern (Ankündigung ggf. nur intern) — gemeinsamer Weg
    # mit dem Self-Service, damit beide denselben Text erzeugen.
    html, html_extern = await render_intern_extern(
        user_data, upn, token, template, sender_cfg, state, z.de, z.ab, z.bis,
        sender=sender, period=z.en)

    # Neu setzen, wenn EINES zutrifft:
    #  (a) UNSER gerenderter Text hat sich geändert (Vorlage/Signatur/Variable/
    #      Einstellung) — verglichen gegen den zuletzt von uns erzeugten Render;
    #  (b) der Text in Exchange weicht vom zuletzt gesetzten ab (jemand hat ihn
    #      von Hand geändert → wieder normalisieren);
    #  (c) ein Statuswechsel steht an (Kalender-Automatik).
    # Sonst nichts tun.
    # ⚠️ Ohne (a) propagierte eine Vorlagen-/Signaturänderung NIE: der Vergleich
    # „Exchange-aktuell == zuletzt-gesetzt" ist dann wahr, obwohl der neue Render
    # anders aussieht. Verglichen wird gegen unseren gemerkten Render (nicht gegen
    # Exchanges kanonische Fassung), weil Exchange das HTML umkodiert und ein
    # direkter Vergleich sonst immer „ungleich" wäre (Dauer-PATCH).
    # render = interner Text; render_extern nur gemerkt, wenn er abweicht (Divergenz
    # durch „Ankündigung nur intern") — sonst gilt render für beide.
    extern_marke = (_gemerkt(merk, "render_extern") if ("render_extern" in merk or "render_extern_h" in merk)
                    else _gemerkt(merk, "render"))
    render_gleich = (_marke(html) == _gemerkt(merk, "render") and _marke(html_extern) == extern_marke)
    exchange_gleich = (_marke(setting.get("internalReplyMessage")) == _gemerkt(merk, "intern")
                       and _marke(setting.get("externalReplyMessage")) == _gemerkt(merk, "extern"))
    if render_gleich and exchange_gleich and setze_status is None:
        # ⚠️ Diese Prüfung verhindert das Zurücksetzen der „einmal je Absender"-Dedup.
        if any(f in merk for f in _TEXTFELDER):
            state[upn.lower()] = _schlank(merk)      # älterer Aufbau: Texte durch Kennungen ersetzen
        return UNVERAENDERT

    kanonisch = await _patch_setting(upn, token, setting, html, html_extern=html_extern,
                                     status=setze_status, start=setze_start, ende=setze_ende)
    # Zwei Dinge merken: die von Graph zurückgegebene (kanonische) Fassung — Exchange
    # kann HTML neu kodieren, ein Vergleich dagegen erkennt Fremdänderungen — UND
    # unseren erzeugten Render, um eigene Vorlagen-/Signaturänderungen zu erkennen.
    if kanonisch:
        neu = {"intern_h": _marke(kanonisch.get("internalReplyMessage")),
               "extern_h": _marke(kanonisch.get("externalReplyMessage"))}
    else:
        neu = {"intern_h": _marke(html), "extern_h": _marke(html_extern)}
    neu["render_h"] = _marke(html)
    if html_extern != html:
        neu["render_extern_h"] = _marke(html_extern)
    if auto_win:
        neu["auto_win"] = auto_win
    # Den Kalender-Cache über den State-Neubau retten (kalender_fenster hat ihn
    # evtl. gerade aufgefrischt) — sonst liefe beim nächsten Poll wieder ein
    # calendarView-Aufruf, als gäbe es keinen Cache. Hauptschalter aus: Cache
    # verwerfen — Termindaten bleiben nicht liegen, wenn der Kalender nicht
    # gelesen werden soll (beim nächsten Poll für jedes aktive Postfach).
    kal = merk.get("kal")
    if kal and kalender_lesen():
        neu["kal"] = kal
    # In-Memory mutieren; poll_alle persistiert den gesamten State EINMAL am Ende
    # (statt je Postfach einen vollen settings.json-Schreibvorgang — das skaliert
    # nicht). Verschiedene Postfächer schreiben verschiedene Keys → nebenläufig sicher.
    state[upn.lower()] = neu
    return GESETZT


# ── Alle Postfächer pollen ────────────────────────────────────────────────────

def _aktive_postfaecher(mailbox_cfg: dict) -> list[tuple[str, dict]]:
    """(upn, sender_cfg) je aktiviertem Postfach (sig oder smime).

    Postfach-Schlüssel ist entweder die E-Mail (klassisch) oder eine ExchangeGuid
    (mit `primary`). Der UPN für den Graph-Aufruf ist `primary` bzw. der Schlüssel.
    """
    out: list[tuple[str, dict]] = []
    for key, cfg in mailbox_cfg.items():
        if not isinstance(cfg, dict):
            continue
        if not (cfg.get("sig") or cfg.get("smime")):
            continue
        if cfg.get("hybrid") and not ews_verfuegbar():
            continue    # Postfach in der lokalen Organisation: ohne EWS kein Zugriff
        upn = (cfg.get("primary") or key or "").strip()
        if upn and "@" in upn:
            out.append((upn, cfg))
    return out


_LAST_FACHLICH = ("aktiv", GESETZT, UNVERAENDERT, KEINE_VORLAGE, KEIN_ZUGRIFF, FEHLER, UEBERSPRUNGEN, "gesamt",
                  "kein_token", "uebersprungen_code")


def _kalender_faellig(graph_upns: list[str], postfaecher: list, mailbox_cfg: dict, state: dict) -> list[str]:
    """Graph-Postfächer, deren Kalender dieser Poll lesen wird: Kalenderlesen an, Postfach braucht ihn (Vorlage bzw.
    Automatik) und der Cache ist abgelaufen."""
    from datetime import datetime, timezone
    if not kalender_lesen():
        return []
    jetzt = datetime.now(timezone.utc)
    graph = set(graph_upns)
    faellig = []
    for upn, cfg in postfaecher:
        if upn not in graph:
            continue
        vorlage = oof_vorlage_fuer(upn, mailbox_cfg, cfg)
        if not vorlage or not _braucht_kalender(cfg, vorlage):
            continue
        if _kal_abgelaufen(upn, (state.get(upn.lower()) or {}).get("kal") or {}, jetzt):
            faellig.append(upn)
    return faellig


def _persist_last(summary: dict, state: dict | None = None, vorher: dict | None = None) -> None:
    """Zählung des letzten Laufs merken — für die laufende Zahl in Tagesbericht und Übersicht (Sichtbarkeit gegen
    stillen Ausfall) — zusammen mit den geänderten Zustandseinträgen in EINEM Schreibvorgang.

    Geschrieben wird nur, wenn sich etwas ändert: der Zustand (Einträge, die der Poll geändert hat) oder die Zählung.
    Zeitpunkt und Dauer ändern sich bei jedem Lauf; sie stehen dann nur im Speicher (der Lesestand für die Oberfläche
    stimmt) und gelangen mit dem nächsten echten Schreiben auf die Platte. Ein Lauf ohne Änderung schreibt nichts."""
    from datetime import datetime, timezone
    neu = {**summary, "ts": datetime.now(timezone.utc).isoformat()}
    alt = settings_store.get(_LAST_KEY) or {}
    fachlich_gleich = all(alt.get(k) == neu.get(k) for k in _LAST_FACHLICH)
    aenderungen = _state_geaendert(state, vorher) if state is not None else {}
    kw = {"zusammenfuehren": {_STATE_KEY: aenderungen}} if aenderungen else {}
    if fachlich_gleich:
        settings_store.sammelschreiben(fluechtig={_LAST_KEY: neu}, **kw)
    else:
        settings_store.sammelschreiben(ersetzen={_LAST_KEY: neu}, **kw)


def funktion_aktiv() -> bool:
    """Ist die Funktion „Zentrale Abwesenheiten verwalten" eingeschaltet
    (Assistent → Modus & Funktionen)? Steuert Menü, Spalte und Self-Service."""
    return settings_store.get("ABWESENHEIT_AKTIV") is True


def fuer_postfach(upn: str) -> bool:
    """Funktion an UND das Postfach für die Abwesenheit erreichbar? EINE Prüfung
    für den Self-Service (Reiter, Speichern, Vorlagenwahl). Ein Hybrid-Nutzer
    nur mit Anbindung an Exchange lokal — ohne sie scheiterte jeder Graph-Abruf
    (das Postfach liegt nicht in EXO), der Reiter zeigte trotzdem „Abwesenheit“
    (der Hybrid-Nutzer erreicht /self auch über das Add-in). Ein EXO-Postfach:
    wie funktion_aktiv()."""
    if not funktion_aktiv():
        return False
    if ews_verfuegbar():
        return True
    import exo_mailboxes
    return not exo_mailboxes.ist_hybrid(upn)


def zentral_aktiv() -> bool:
    """Läuft der zentrale Abgleich (Text normalisieren, Kalender-Automatik)?

    EINE Prüfung für Scheduler, Poll, Tagesbericht und Übersicht: Funktion an UND
    zentrale Notiz an. Ist die Funktion aus, ist ihre Oberfläche ausgeblendet —
    ein Abgleich liefe dann unsichtbar weiter, ohne dass jemand ihn abschalten kann.
    """
    return funktion_aktiv() and bool(settings_store.get("OOO_ENABLED"))


async def poll_alle(kalender_frisch: bool = False) -> dict:
    """Alle aktivierten Postfächer normalisieren. Gibt eine Zählung je Ergebnis
    zurück (mit Bezugsgröße für den Tagesbericht).

    `kalender_frisch=True` (Knopf „Kalender jetzt lesen“): Der Kalender-Cache der
    aktiven Postfächer gilt als abgelaufen — sonst wirkt ein neuer
    Abwesend-Termin erst nach OOO_CALENDAR_REFRESH_HOURS (Vorgabe 6 h) plus Takt."""
    start = time.monotonic()
    _drosselung["n"] = 0
    _ausfall_codes.clear()
    zaehlung = {k: 0 for k in (GESETZT, UNVERAENDERT, KEINE_VORLAGE, KEIN_ZUGRIFF, FEHLER, UEBERSPRUNGEN)}
    if not zentral_aktiv():
        return {"aktiv": False, **zaehlung, "gesamt": 0}

    mailbox_cfg = settings_store.get("MAILBOX_CONFIG") or {}
    postfaecher = _aktive_postfaecher(mailbox_cfg)
    zaehlung_gesamt = len(postfaecher)
    if not postfaecher:
        ergebnis = {"aktiv": True, **zaehlung, "gesamt": 0}
        _persist_last(ergebnis)
        return ergebnis

    token = await graph_client._acquire_token_async()
    if not token:
        log.warning("OOO-Poll: kein Graph-Token — übersprungen")
        ergebnis = {"aktiv": True, **zaehlung, "gesamt": zaehlung_gesamt, "kein_token": True}
        _persist_last(ergebnis)
        return ergebnis

    state, state_vorher = _state_arbeitskopie()
    if kalender_frisch:
        for upn, _cfg in postfaecher:
            kal = (state.get(upn.lower()) or {}).get("kal")
            if kal:
                kal["ts"] = ""       # leer = abgelaufen (kalender_events liest neu)
    sem = asyncio.Semaphore(_POLL_PARALLEL)

    async def _einen(upn: str, sender_cfg: dict) -> str:
        async with sem:
            try:
                return await setze_fuer_postfach(upn, upn, mailbox_cfg, sender_cfg, token, state)
            except Exception as exc:                               # noqa: BLE001
                log.warning("OOO für %s fehlgeschlagen: %s", upn, exc)
                return FEHLER

    abbruch = True
    try:
        # Ein Client mit Verbindungspool für alle Abfragen dieses Polls (statt je Abruf neuer TLS-Aufbau).
        async with httpx.AsyncClient(limits=httpx.Limits(
                max_connections=_POLL_PARALLEL, max_keepalive_connections=_POLL_PARALLEL)) as gemeinsam:
            marke = _poll_client.set(gemeinsam)
            try:
                try:
                    graph_upns = [u for u, _c in postfaecher if not _ueber_ews(u)]
                    await _vorab_lesen(graph_upns, token, kalender=_kalender_faellig(
                        graph_upns, postfaecher, mailbox_cfg, state))
                except Exception as exc:                           # noqa: BLE001
                    log.warning("OOO-Poll: gebündeltes Lesen fehlgeschlagen, Einzelabfragen: %s", exc)
                ergebnisse = await asyncio.gather(*[_einen(u, c) for u, c in postfaecher])
            finally:
                _poll_client.reset(marke)
        for ergebnis in ergebnisse:
            zaehlung[ergebnis] = zaehlung.get(ergebnis, 0) + 1
        abbruch = False
    finally:
        # Bei Abbruch (Ausnahme, Herunterfahren) den bisherigen Zustand noch sichern, damit bereits gesetzte Postfächer
        # ihre „zuletzt gesetzt"-Marke behalten und beim nächsten Poll nicht erneut gePATCHt werden. Im Normalfall
        # schreibt unten EIN Vorgang Zustand und Zählung zusammen (_persist_last).
        _batch_vorab.clear()
        _batch_kalender.clear()
        if abbruch:
            _state_speichern(state, nur=list(_state_geaendert(state, state_vorher)))

    if zaehlung[KEIN_ZUGRIFF]:
        _stand = zugriff_stand()
        log.warning("OOO: %d von %d Postfächern ohne Zugriff (%d Zugriffsrichtlinie der App, "
                    "%d fehlende Berechtigung)", zaehlung[KEIN_ZUGRIFF], zaehlung_gesamt,
                    sum(e["grund"] == RICHTLINIE for e in _stand),
                    sum(e["grund"] == ZUSTIMMUNG for e in _stand))
    # Häufigster Ausfallcode des Laufs; bei Anmeldefehlern gewinnt „anmeldung“ (verlangt eine Handlung).
    ursache_code = ("anmeldung" if _ausfall_codes.get("anmeldung") else
                    max(_ausfall_codes, key=_ausfall_codes.get, default=None))
    if zaehlung[UEBERSPRUNGEN]:
        log.warning("OOO: %s, %d von %d Postfächern übersprungen", ausfall_text(ursache_code),
                    zaehlung[UEBERSPRUNGEN], zaehlung_gesamt)
    dauer = time.monotonic() - start
    log.info("OOO-Poll: von %d Postfächern %d Text gesetzt, %d unverändert, "
             "%d ohne Vorlage, %d kein Zugriff, %d übersprungen, %d Fehler (%.1f s, %d× gedrosselt)",
             zaehlung_gesamt, zaehlung[GESETZT], zaehlung[UNVERAENDERT],
             zaehlung[KEINE_VORLAGE], zaehlung[KEIN_ZUGRIFF], zaehlung[UEBERSPRUNGEN], zaehlung[FEHLER],
             dauer, _drosselung["n"])
    # Dauer gegen den Takt: dauert ein Lauf länger als der halbe Takt, reicht der Takt bei weiterem Wachstum nicht.
    try:
        import scheduler
        takt_s = float(scheduler._OOO_INTERVAL)
    except Exception:                                              # noqa: BLE001
        takt_s = 600.0
    if dauer > takt_s / 2:
        log.warning("OOO-Poll: Lauf dauerte %.0f s bei einem Takt von %.0f s (%d Postfächer)",
                    dauer, takt_s, zaehlung_gesamt)
    ergebnis = {"aktiv": True, **zaehlung, "gesamt": zaehlung_gesamt,
                "dauer_s": round(dauer, 1), "drosselung": _drosselung["n"]}
    if zaehlung[UEBERSPRUNGEN]:
        ergebnis["uebersprungen_code"] = ursache_code
    # Einträge im älteren Aufbau, die dieser Lauf nicht berührt hat (z. B. übersprungene Postfächer), auf Kennungen
    # umstellen — ohne Zugriff auf Exchange.
    for u, e in state.items():
        if isinstance(e, dict) and any(f in e for f in _TEXTFELDER):
            state[u] = _schlank(e)
    _persist_last(ergebnis, state, state_vorher)
    return ergebnis


def abgleich_stand() -> dict:
    """Wann lief der Abgleich, wann wurde der Kalender gelesen, wann wieder?

    Damit ist nachvollziehbar, wann ein neuer Abwesend-Termin wirkt: Der
    Abgleich läuft im Takt des Schedulers, den
    Kalender liest er aber nur alle OOO_CALENDAR_REFRESH_HOURS. Maßgeblich für
    „spätestens wieder" ist der ÄLTESTE Kalenderstand unter den aktiven
    Postfächern."""
    from datetime import datetime, timedelta
    refresh_h = float(settings_store.get("OOO_CALENDAR_REFRESH_HOURS") or 6)
    letzte = settings_store.get(_LAST_KEY) or {}
    letzter = letzte.get("ts") or ""
    state = _state()
    staende = []
    for upn, _cfg in _aktive_postfaecher(settings_store.get("MAILBOX_CONFIG") or {}):
        ts = ((state.get(upn.lower()) or {}).get("kal") or {}).get("ts") or ""
        if ts:
            try:
                staende.append(datetime.fromisoformat(ts))
            except ValueError:
                pass
    aeltester = min(staende) if staende else None
    try:
        import scheduler
        takt_min = int(scheduler._OOO_INTERVAL // 60)
    except Exception:                                              # noqa: BLE001
        takt_min = 10
    return {
        "takt_min": takt_min,
        "letzter_lauf": letzter,
        # Bezugsgröße zur Dauer: Postfächer des letzten Laufs; Drosselung = Antworten HTTP 429.
        "letzte_dauer_s": letzte.get("dauer_s"),
        "letzte_postfaecher": letzte.get("gesamt"),
        "letzte_drosselung": letzte.get("drosselung"),
        "kalender_lesen": kalender_lesen(),
        "kalender_refresh_h": refresh_h,
        "kalender_aeltester": aeltester.isoformat() if aeltester else "",
        "kalender_spaetestens": (aeltester + timedelta(hours=refresh_h)).isoformat()
                                if aeltester else "",
    }


# ── Status-Übersicht fürs Admin-Dashboard ─────────────────────────────────────

def _abwesend_jetzt(setting: dict) -> bool:
    """Ist das Postfach GERADE abwesend? `alwaysEnabled` immer; `scheduled` nur im
    Fenster. In der Anzeige-Zeitzone verglichen (konsistent mit zeitraum_text)."""
    status = setting.get("status")
    if status == "alwaysEnabled":
        return True
    if status != "scheduled":
        return False
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    try:
        jetzt = datetime.now(ZoneInfo(settings_store.get("LOG_TIMEZONE") or "UTC")).replace(tzinfo=None)
    except Exception:                                              # noqa: BLE001
        jetzt = datetime.now(timezone.utc).replace(tzinfo=None)
    s = _lokal_datum(setting.get("scheduledStartDateTime"))
    e = _lokal_datum(setting.get("scheduledEndDateTime"))
    return (s is None or s <= jetzt) and (e is None or jetzt <= e)


async def _uebersicht_eintrag(upn: str, token: str) -> dict:
    status_lese, setting = await _get_setting(upn, token)
    if status_lese == "kein_zugriff":
        return {"upn": upn, "zugriff": False, "status": "?", "zeitraum": "", "abwesend": False}
    if status_lese != "ok" or setting is None:
        return {"upn": upn, "zugriff": True, "status": "?", "zeitraum": "", "abwesend": False, "fehler": True}
    return {"upn": upn, "zugriff": True,
            "status": setting.get("status", "disabled"),
            "zeitraum": zeitraum_text(setting),
            "abwesend": _abwesend_jetzt(setting)}


async def status_uebersicht(force: bool = False) -> dict:
    """Status (an/aus/Zeitraum, gerade abwesend?) je aktiviertem Postfach — gecacht.

    Bedient das Admin-Dashboard. Graph wird nur gelesen, wenn der Cache älter als
    `_UEBERSICHT_TTL_S` ist oder `force=True` (Knopf „aktualisieren"). Nebenläufig
    mit demselben Deckel wie der Poll, damit auch viele Postfächer das Fenster nicht
    sprengen. Läuft im Web-Prozess (kein Subprozess) → force_update ist sicher."""
    from datetime import datetime, timezone
    cache = settings_store.get(_UEBERSICHT_KEY) or {}
    jetzt = datetime.now(timezone.utc)
    if not force and cache.get("ts"):
        try:
            if (jetzt - datetime.fromisoformat(cache["ts"])).total_seconds() < _UEBERSICHT_TTL_S:
                return cache
        except ValueError:
            pass
    mailbox_cfg = settings_store.get("MAILBOX_CONFIG") or {}
    postfaecher = _aktive_postfaecher(mailbox_cfg)
    token = await graph_client._acquire_token_async()
    if not token:
        return cache or {"ts": jetzt.isoformat(), "items": [], "gesamt": 0,
                         "abwesend": 0, "kein_token": True}
    sem = asyncio.Semaphore(_POLL_PARALLEL)

    async def _einen(upn: str) -> dict:
        async with sem:
            try:
                return await _uebersicht_eintrag(upn, token)
            except Exception as exc:                               # noqa: BLE001
                log.warning("OOO-Übersicht für %s fehlgeschlagen: %s", upn, exc)
                return {"upn": upn, "zugriff": True, "status": "?", "zeitraum": "",
                        "abwesend": False, "fehler": True}

    items = list(await asyncio.gather(*[_einen(u) for u, _ in postfaecher]))
    erg = {"ts": jetzt.isoformat(), "items": items, "gesamt": len(items),
           "abwesend": sum(1 for i in items if i.get("abwesend"))}
    settings_store.force_update({_UEBERSICHT_KEY: erg})
    return erg
