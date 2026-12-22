"""Mails der Zertifizierungsstelle ersetzen: eine Erfolgsmail statt der Originale.

Bestätigt das Gateway eine Bestellung mit Zustimmung des Postfachinhabers, hat
dieser nichts zu tun — die Mails der Zertifizierungsstelle (oft englisch, mit
Bestätigungslink) wären nur Verwirrung. Dieses Modul sammelt sie, schickt dem
Inhaber EINE Erfolgsmail mit den Originalen als .eml-Anhang und entfernt die
Originale danach aus dem Posteingang (Verschieben nach „Gelöschte Elemente“, dort bleiben sie
lesbar).

Ablauf je bestätigter Bestellung (Zustand in `data/hub_orders/ca_mails/`, vom
Takt `nachholen` vorangetrieben — nicht an die Bestellung gebunden, weil diese
nach der Ausstellung verschwindet, Nachzügler aber noch kommen können):

1. Sammeln: ab der Bestätigung (bei ACME: ab der Ausstellung) `SAMMELFENSTER_MIN`
   Minuten, oder bis die je Mail-Art erwartete Zahl verschiedener Mails da ist. Certum schickt zwei Mails je
   Bestellung im Abstand von 15 s bis 2 min — das Fenster ist ein Schätzwert.
2. Erfolgsmail senden. NUR wenn der Versand True meldet, werden die Originale
   gelöscht — scheitert der Versand, bleibt alles stehen.
3. Nachzügler (Mail trifft nach der Erfolgsmail ein): still entfernen, keine
   neue Mail, nur bis `NACHZUEGLER_H` Stunden nach der Bestätigung.

⚠️ POSITIVLISTE statt „alles von der CA“: entfernt wird nur eine genau
beschriebene Mail-Art (Absender UND Betreffmuster UND Referenz einer eigenen
bestätigten Bestellung). Erinnerungen, Fehlermeldungen, Widerruf, Mails mit
fremdem Absender und Mails anderer Anbieter bleiben unberührt — der Mensch muss
sie sehen. Der Absender wird als Adresse verglichen, nie als Teilstring.

Nur Graph-Postfächer. Hybrid-Postfächer (Exchange lokal) werden nicht angefasst.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import secure_io
import settings_store
import threading

log = logging.getLogger(__name__)

SAMMELFENSTER_MIN = 5       # Abstand der zweiten Mail laut Beobachtung: 15 s bis 2 min
NACHZUEGLER_H = 24
# In der ersten Stunde wird bei jedem Lauf nachgesehen, danach je Bestellung seltener: Der Zustand
# bleibt für Nachzügler 24 h liegen und soll das Postfach nicht alle zwei Minuten abfragen.
EILIG_MIN = 60
RUHIG_ABSTAND_MIN = 15
SEITEN_MAX = 20             # Graph: je Seite 50 Mails
_zuletzt: dict[str, datetime] = {}      # Dateiname → letzter Durchgang (nur im Speicher)
MAX_ANHANG_BYTES = 3 * 1024 * 1024   # Graph-Anfrage ~4 MB gesamt; Base64 wächst um ein Drittel

# Sperre für das Anlegen eines Zustands: Bestätigung aus dem Webserver und aus dem Takt
# laufen in verschiedenen Fäden.
_zustand_sperre = threading.Lock()

_DIR = Path(config.DATA_DIR) / "hub_orders" / "ca_mails"

# Positivliste: je Mail-Art Absenderdomänen (Adresse = lokaler Teil @ Domäne),
# Muster des lokalen Teils und Betreffmuster mit {ref}.
POSITIVLISTE = [
    {
        "art": "certum_email_verification",
        "domaenen": ("certum.pl", "certum.eu"),
        "lokal": re.compile(r"^autoresponder\d*$"),
        # Der Signaturvermerk „[signiert von …]“ steht je nach Fassung vorn oder hinten.
        "betreff": r"^\s*(\[[^\]]{1,80}\]\s*)?E-mail verification\s*-\s*{ref}(\s*\[[^\]]{1,80}\])?\s*$",
        "erwartet": 2,          # Certum schickt zwei Mails je Bestellung
    },
    {
        # „Zertifikat ausgestellt“: kommt rund sechs Minuten NACH der Bestätigung, also
        # meist als Nachzügler; `folgt` = gehört zur Bestellung dieser Mail-Art.
        "art": "certum_zertifikat_erstellt",
        "folgt": "certum_email_verification",
        "domaenen": ("certum.pl", "certum.eu"),
        "lokal": re.compile(r"^autoresponder\d*$"),
        "betreff": r"^\s*(\[[^\]]{1,80}\]\s*)?Certificate has been created\s*-\s*{ref}(\s*\[[^\]]{1,80}\])?\s*$",
        "erwartet": 1,
    },
    {
        # Challenge-Mail der ACME-Ausstellung; `ref` ist hier der Token aus dem Betreff.
        # Das „Re: ACME: …“ des Gateways liegt in „Gesendet“ und passt nicht auf `^ACME:`.
        "art": "castle_acme_challenge",
        "domaenen": ("castle.cloud",),
        "lokal": re.compile(r"^acme$"),
        "betreff": r"^ACME:\s*{ref}\s*$",
        "erwartet": 1,
    },
]
ART_VORGABE = "certum_email_verification"


def arten(art: str) -> list[str]:
    """Die Mail-Art einer Bestellung und die Arten, die zu ihr folgen."""
    return [art] + [e["art"] for e in POSITIVLISTE if e.get("folgt") == art]


def aktiv() -> bool:
    return bool(settings_store.get("CA_MAILS_ERSETZEN"))


def passt(mail: dict, ref: str, art: str = ART_VORGABE) -> bool:
    """Gehört die Mail zur Positivliste (Mail-Art `art`) UND zu dieser Referenz?"""
    ref = (ref or "").strip()
    if not ref:
        return False
    adresse = (((mail.get("from") or {}).get("emailAddress") or {}).get("address") or "").strip().lower()
    lokal, at, domaene = adresse.rpartition("@")
    if not at:
        return False
    betreff = mail.get("subject") or ""
    for eintrag in POSITIVLISTE:
        if eintrag["art"] != art:
            continue
        if domaene not in eintrag["domaenen"] or not eintrag["lokal"].match(lokal):
            continue
        if re.match(eintrag["betreff"].replace("{ref}", re.escape(ref)), betreff, re.IGNORECASE):
            return True
    return False


# ── Zustand ──────────────────────────────────────────────────────────────────

def _pfad(order_id: str) -> Path:
    return _DIR / f"{order_id}.json"


def vormerken(order_id: str, email: str, ref: str, ca: str = "", art: str = ART_VORGABE,
              bestellt_am: str = "") -> None:
    """Nach erfolgreicher Bestätigung aufrufen — legt den Sammelzustand an
    (nur einmal je Bestellung; nur wenn die Funktion eingeschaltet ist).
    `bestellt_am`: Ab dann können Mails zu dieser Bestellung im Postfach liegen (_ab)."""
    if not aktiv() or not order_id or not ref:
        return
    with _zustand_sperre:
        if _pfad(order_id).exists():
            return
        try:
            _DIR.mkdir(parents=True, exist_ok=True)
            secure_io.write_secret_json(_pfad(order_id), {
                "order_id": order_id, "email": (email or "").lower(), "ref": ref, "ca": ca, "art": art,
                "bestellt_am": bestellt_am or "", "bestaetigt_am": datetime.now(timezone.utc).isoformat(),
                "erfolg_gesendet_am": "", "behandelt": {},
            })
        except Exception as exc:                                   # noqa: BLE001
            log.warning("ca_mails: Zustand für %s nicht geschrieben: %s", order_id, exc)


def _speichern(z: dict) -> None:
    secure_io.write_secret_json(_pfad(z["order_id"]), z)


# ── Postfach lesen und löschen: Graph (EXO) oder EWS (Hybrid) ───────────────

def _ueber_ews(email: str) -> bool:
    import ews_onprem
    return ews_onprem.postfach_weg(email) == ews_onprem.WEG_EWS


def ews_onprem_posteingang(email: str, seit: datetime, ref: str = "") -> list:
    import ews_onprem
    ab = seit - timedelta(minutes=15)
    return ews_onprem.posteingang_als_graph(email, ab, ref, 50)


def ews_onprem_mime(email: str, kennung: str) -> bytes:
    import ews_onprem
    return ews_onprem.mime_holen(email, kennung)


def ews_onprem_loeschen(email: str, kennung: str) -> bool:
    import ews_onprem
    return ews_onprem.nachricht_loeschen(email, kennung)


async def _ews(funktion, *args):
    """EWS blockiert — im Thread. Fehler: None (der Aufrufer behandelt es wie
    einen Graph-Fehler); ews_onprem protokolliert den Ausgang je Aufruf."""
    import ews_onprem
    try:
        return await asyncio.to_thread(funktion, *args)
    except ews_onprem.EwsFehler as exc:
        log.warning("ca_mails: Postfach (Exchange lokal) nicht bearbeitet: %s", exc.detail)
    except Exception as exc:                                       # noqa: BLE001
        log.warning("ca_mails: Postfach (Exchange lokal) nicht bearbeitet: %s", exc)
    return None


# ── Graph ────────────────────────────────────────────────────────────────────

async def _kopf() -> dict | None:
    import graph_client
    token = await graph_client._acquire_token_async()
    return {"Authorization": f"Bearer {token}"} if token else None


async def _liste(email: str, seit: datetime, ref: str = "") -> list | None:
    """Mails des Posteingangs seit `seit` (id, Betreff, Absender, Eingang) — None bei Fehler.
    Zwischen Bestellung und Bestätigung können Tage liegen: Graph wird deshalb geblättert, EWS sucht
    gleich nach der Referenz im Betreff. Was davon zur Bestellung gehört, entscheidet immer `passt`."""
    import httpx
    if _ueber_ews(email):
        return await _ews(ews_onprem_posteingang, email, seit, ref)
    kopf = await _kopf()
    if not kopf:
        return None
    ab = (seit - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
    url = (f"https://graph.microsoft.com/v1.0/users/{email}/mailFolders/inbox/messages"
           f"?$select=id,subject,from,receivedDateTime&$top=50"
           f"&$orderby=receivedDateTime desc&$filter=receivedDateTime ge {ab}")
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            mails: list = []
            for _seite in range(SEITEN_MAX):
                r = await c.get(url, headers=kopf)
                if r.status_code != 200:
                    log.warning("ca_mails: Postfach %s nicht lesbar (HTTP %s)", email, r.status_code)
                    return None
                d = r.json()
                mails += d.get("value", [])
                url = d.get("@odata.nextLink") or ""
                if not url.startswith("https://graph.microsoft.com/"):
                    return mails
        log.warning("ca_mails: Posteingang von %s hat seit der Bestellung mehr als %d Mails — ältere bleiben "
                    "ungeprüft", email, len(mails))
        return mails
    except Exception as exc:                                       # noqa: BLE001
        log.warning("ca_mails: Postfach %s nicht lesbar: %s", email, exc)
        return None


async def _original(email: str, kennung: str) -> bytes | None:
    """Die Mail als MIME (.eml) — None bei Fehler."""
    import httpx
    if _ueber_ews(email):
        roh = await _ews(ews_onprem_mime, email, kennung)
        return roh or None
    kopf = await _kopf()
    if not kopf:
        return None
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"https://graph.microsoft.com/v1.0/users/{email}/messages/{kennung}/$value",
                            headers=kopf)
        return r.content if r.status_code == 200 and r.content else None
    except Exception as exc:                                       # noqa: BLE001
        log.warning("ca_mails: Original von %s nicht lesbar: %s", email, exc)
        return None


async def _loeschen(email: str, kennung: str) -> bool:
    """Verschiebt die Mail nach „Gelöschte Elemente“ (nicht Graph DELETE: das legt sie in die
    „Wiederherstellbaren Elemente“). 404 gilt als erledigt."""
    import httpx
    if _ueber_ews(email):
        return bool(await _ews(ews_onprem_loeschen, email, kennung))
    kopf = await _kopf()
    if not kopf:
        return False
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"https://graph.microsoft.com/v1.0/users/{email}/messages/{kennung}/move",
                             headers=kopf, json={"destinationId": "deleteditems"})
        if r.is_success or r.status_code == 404:
            return True
        log.warning("ca_mails: Löschen in %s fehlgeschlagen: HTTP %s", email, r.status_code)
    except Exception as exc:                                       # noqa: BLE001
        log.warning("ca_mails: Löschen in %s fehlgeschlagen: %s", email, exc)
    return False


def _versenden(email: str, ca: str, anhaenge: list[dict]) -> bool:
    import notification
    return bool(notification.send_user_ca_mails_ersetzt(email, ca, anhaenge))


def _dateiname(betreff: str, nr: int) -> str:
    sauber = re.sub(r"[^A-Za-z0-9._ -]+", "_", betreff or "").strip(" ._")[:60] or "Nachricht"
    return f"{nr}-{sauber}.eml"


# ── Ein Durchgang je Bestellung ──────────────────────────────────────────────

def _seit(z: dict) -> datetime:
    return datetime.fromisoformat(z["bestaetigt_am"])


def _ab(z: dict) -> datetime:
    """Beginn der Suche: die Bestellung, nicht die Bestätigung. Fehlt zunächst die Einwilligung, liegen die
    Mails der Zertifizierungsstelle schon lange da, wenn bestätigt wird. Ohne lesbare Angabe (ältere
    Zustände) die Bestätigung. Fristen zählen weiter ab der Bestätigung (_seit)."""
    seit = _seit(z)
    try:
        bestellt = datetime.fromisoformat(z.get("bestellt_am") or "")
    except (TypeError, ValueError):
        return seit
    if bestellt.tzinfo is None:
        bestellt = bestellt.replace(tzinfo=timezone.utc)
    return min(bestellt, seit)


async def _bearbeiten(z: dict, jetzt: datetime) -> bool:
    """Einen Zustand weiterbringen. True, wenn er abgeschlossen ist (Datei kann weg)."""
    import einwilligung
    import ews_onprem
    email = z["email"]
    seit = _seit(z)
    ende = seit + timedelta(hours=NACHZUEGLER_H)
    if jetzt > ende:
        return True
    if not einwilligung.liegt_vor(email):
        return False
    if ews_onprem.postfach_weg(email) == ews_onprem.WEG_GESPERRT:
        return False                                   # Hybrid ohne Anbindung: nicht erreichbar

    liste = await _liste(email, _ab(z), z["ref"])
    if liste is None:
        return False
    art = z.get("art") or ART_VORGABE
    erwartet = next(e["erwartet"] for e in POSITIVLISTE if e["art"] == art)
    eigene = [m for m in liste if m.get("id") and any(passt(m, z["ref"], a) for a in arten(art))
              and (m.get("receivedDateTime") or "") <= ende.strftime("%Y-%m-%dT%H:%M:%SZ")]
    neu = [m for m in eigene if m["id"] not in z["behandelt"]]
    if not neu:
        return False
    haupt = [m for m in neu if passt(m, z["ref"], art)]

    if not z["erfolg_gesendet_am"]:
        fenster_zu = jetzt >= seit + timedelta(minutes=SAMMELFENSTER_MIN)
        if not fenster_zu and len(haupt) < erwartet:
            return False
        anhaenge, zu_loeschen, groesse = [], [], 0
        for nr, m in enumerate(neu, 1):
            roh = await _original(email, m["id"])
            if roh is None or groesse + len(roh) > MAX_ANHANG_BYTES:
                continue                               # was nicht anhängt, wird nicht gelöscht
            groesse += len(roh)
            anhaenge.append({"name": _dateiname(m.get("subject", ""), nr), "type": "application/octet-stream",
                             "data": base64.b64encode(roh).decode()})
            zu_loeschen.append(m)
        if not anhaenge:
            return False
        if not await asyncio.to_thread(_versenden, email, z.get("ca", ""), anhaenge):
            log.warning("ca_mails: Erfolgsmail an %s nicht versendet — Originale bleiben", email)
            return False
        z["erfolg_gesendet_am"] = jetzt.isoformat()
        for m in zu_loeschen:
            if await _loeschen(email, m["id"]):
                z["behandelt"][m["id"]] = {"am": jetzt.isoformat(), "art": "mit_erfolgsmail"}
        _speichern(z)
        log.info("ca_mails: Erfolgsmail an %s mit %d Original(en)", email, len(anhaenge))
        return False

    # Nachzügler: still entfernen, keine neue Mail.
    for m in neu:
        if await _loeschen(email, m["id"]):
            z["behandelt"][m["id"]] = {"am": jetzt.isoformat(), "art": "nachgezogen"}
            log.info("ca_mails: Nachzügler in %s entfernt", email)
    _speichern(z)
    return False


def _dran(name: str, z: dict, jetzt: datetime) -> bool:
    if jetzt < _seit(z) + timedelta(minutes=EILIG_MIN):
        return True
    zuletzt = _zuletzt.get(name)
    return zuletzt is None or jetzt >= zuletzt + timedelta(minutes=RUHIG_ABSTAND_MIN)


async def nachholen() -> int:
    """Takt: alle Sammelzustände weiterbringen. Gibt die Zahl der Durchgänge zurück."""
    if not aktiv() or not _DIR.is_dir():
        return 0
    n = 0
    jetzt = datetime.now(timezone.utc)
    for datei in sorted(_DIR.glob("*.json")):
        try:
            z = json.loads(datei.read_text())
            if not _dran(datei.name, z, jetzt):
                continue
            _zuletzt[datei.name] = jetzt
            if await _bearbeiten(z, jetzt):
                datei.unlink(missing_ok=True)
                _zuletzt.pop(datei.name, None)
            n += 1
        except Exception as exc:                                   # noqa: BLE001
            log.warning("ca_mails: %s nicht bearbeitet: %s", datei.name, exc)
    return n
