"""Outlook-Add-ins aus dem Gateway in „Integrierte Apps“ hochladen oder auf die neue Fassung bringen.

Der Betreiber meldet sich dafür jedes Mal mit einem Code als Administrator an. Der Zugang gilt für beliebige Add-ins
und alle Postfächer des Tenants, deshalb wird er nie gespeichert: Er liegt nur für die Dauer eines Laufs im Speicher, und
ein Erneuerungsrecht (offline_access) wird gar nicht erst angefordert.

Die Aufrufe sind die des Microsoft-Moduls O365CentralizedAddInDeployment (New-, Set-, Get-OrganizationAddIn). Microsoft
hat sie nicht dokumentiert, sie können sich ohne Ankündigung ändern. Der Weg von Hand im Admin Center bleibt deshalb
immer daneben bestehen, und jeder Fehler hier verweist auf ihn. Eine eigene App kann diese Rechte nicht bekommen: Der
Dienstprinzipal des Portals bietet keine an. Deshalb steht hier die Client-ID des Moduls.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time

import httpx

log = logging.getLogger(__name__)

CLIENT_ID = "a7d8b517-ace2-4c65-b0b7-38f9a2a8e9d8"
SCOPE = "https://portal.office.com/.default openid profile"
ANMELDUNG = "https://login.microsoftonline.com"
KATALOG = "https://portal.office.com/admin/api/privatecatalog/"

WARTET, LAEUFT, FERTIG, FEHLER = "wartet", "laeuft", "fertig", "fehler"
HANDWEG = "Lade die Add-ins im Admin Center von Hand hoch, die Adressen stehen unten."

# Was die Schnittstelle meldet, in Worten. Alles Übrige erscheint mit dem Originalwort.
ERGEBNIS_TEXT = {
    "InsufficientPrivileges": "Dein Konto darf keine Add-ins bereitstellen. Melde dich mit einem globalen Administrator an.",
    "UpdateVersionSameOrLower": "Im Admin Center liegt schon diese oder eine neuere Fassung.",
    "FailedManifestValidation": "Microsoft lehnt das Manifest ab.",
    "UnableToParseManifest": "Microsoft lehnt das Manifest ab.",
    "TenantNotYetProvisioned": "Microsoft hat die Bereitstellung von Add-ins für diesen Tenant noch nicht eingerichtet. Versuche es später noch einmal.",
    "MaximumAddInsAllowedDetected": "Der Tenant hat die Höchstzahl an Add-ins erreicht.",
}
ANMELDE_TEXT = {
    "authorization_declined": "Die Anmeldung wurde abgelehnt.",
    "expired_token": "Der Code ist abgelaufen. Starte noch einmal.",
    "access_denied": "Die Anmeldung wurde abgelehnt.",
}


class Abbruch(Exception):
    """Endet den Lauf; der Text ist für den Betreiber."""


# Höchstens ein Lauf zur Zeit. Enthält NIE den Zugang, nur was die Oberfläche zeigt.
_lauf: dict = {}
_aufgabe: asyncio.Task | None = None


def stand() -> dict:
    return {k: v for k, v in _lauf.items()} or {"zustand": ""}


def _tenant() -> str:
    import config
    import settings_store
    return (config.TENANT_ID or settings_store.get("TENANT_ID") or "").strip()


def _fassung(text: str) -> tuple[int, ...]:
    """„1.17.0“ und „1.17.0.0“ sind dieselbe Fassung."""
    teile = [int(z) for z in re.findall(r"\d+", text or "")]
    while teile and teile[-1] == 0:
        teile.pop()
    return tuple(teile)


def _angaben(zugang: str) -> dict:
    """Angaben aus dem Zugang (ohne Prüfung der Signatur: Er kommt direkt von Microsoft und geht nur dorthin zurück)."""
    try:
        teil = zugang.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(teil + "=" * (-len(teil) % 4)))
    except (IndexError, ValueError):
        return {}


async def starten(auswahl: list[dict]) -> dict:
    """Code für die Anmeldung holen und den Lauf anstoßen. `auswahl`: je Add-in art, name, kennung, fassung, xml."""
    global _aufgabe
    if _aufgabe and not _aufgabe.done():
        raise Abbruch("Es läuft schon ein Hochladen. Warte, bis es fertig ist, oder brich es ab.")
    tenant = _tenant()
    if not tenant:
        raise Abbruch("Der Tenant ist noch nicht bekannt. Schließe erst die Anmeldung in der Einrichtung ab.")
    if not auswahl:
        raise Abbruch("Es gibt kein Add-in zum Hochladen.")
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{ANMELDUNG}/{tenant}/oauth2/v2.0/devicecode", data={"client_id": CLIENT_ID, "scope": SCOPE})
        d = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Add-ins hochladen: Anmeldecode nicht erhalten: %s", type(exc).__name__)
        raise Abbruch("Microsoft ist nicht erreichbar. Versuche es noch einmal.") from exc
    if r.status_code != 200 or not d.get("device_code"):
        log.warning("Add-ins hochladen: Anmeldecode abgelehnt: %s %s", d.get("error"), d.get("error_codes"))
        raise Abbruch(f"Microsoft gibt keinen Anmeldecode aus ({d.get('error') or r.status_code}). {HANDWEG}")
    _lauf.clear()
    _lauf.update(zustand=WARTET, code=d.get("user_code") or "", adresse=d.get("verification_uri") or "https://microsoft.com/devicelogin",
                 bis=int(time.time()) + int(d.get("expires_in", 900)), konto="", text="", addins=[
                     {"art": a["art"], "name": a["name"], "fassung": a["fassung"], "zustand": "", "text": ""} for a in auswahl])
    import arbeiter_pool
    _aufgabe = arbeiter_pool.hintergrund(_ablauf(tenant, d["device_code"], int(d.get("interval", 5)), auswahl))
    return stand()


def abbrechen() -> dict:
    """Nur während auf die Anmeldung gewartet wird. Ein angefangenes Hochladen läuft zu Ende."""
    if _lauf.get("zustand") == WARTET and _aufgabe and not _aufgabe.done():
        _aufgabe.cancel()
        _lauf.clear()
    return stand()


async def _ablauf(tenant: str, geraetecode: str, takt: int, auswahl: list[dict]) -> None:
    try:
        async with httpx.AsyncClient(timeout=60) as c:
            zugang = await _auf_anmeldung_warten(c, tenant, geraetecode, takt)
            angaben = _angaben(zugang)
            if angaben.get("tid") and re.fullmatch(r"[0-9a-fA-F-]{36}", tenant) and angaben["tid"].lower() != tenant.lower():
                raise Abbruch("Das Konto gehört zu einem anderen Tenant. Melde dich mit einem Administrator dieses Tenants an.")
            _lauf.update(zustand=LAEUFT, code="", konto=str(angaben.get("upn") or angaben.get("unique_name") or ""))
            neu, alle_gut = await _hochladen(c, zugang, auswahl)
        del zugang                                          # zum Nachlesen genügt die App des Gateways
        await _abschliessen(neu, alle_gut)
    except asyncio.CancelledError:
        raise
    except Abbruch as exc:
        _lauf.update(zustand=FEHLER, code="", text=str(exc))
        log.warning("Add-ins hochladen: %s", exc)
    except Exception as exc:                                                       # noqa: BLE001
        # Der Text einer httpx-Ausnahme kann die Anfrage nennen — nur die Art protokollieren.
        _lauf.update(zustand=FEHLER, code="", text=f"Hochladen abgebrochen ({type(exc).__name__}). {HANDWEG}")
        log.error("Add-ins hochladen abgebrochen: %s", type(exc).__name__)


async def _auf_anmeldung_warten(c: httpx.AsyncClient, tenant: str, geraetecode: str, takt: int) -> str:
    while time.time() < _lauf["bis"]:
        await asyncio.sleep(takt)
        try:
            r = await c.post(f"{ANMELDUNG}/{tenant}/oauth2/v2.0/token", data={
                "client_id": CLIENT_ID, "grant_type": "urn:ietf:params:oauth:grant-type:device_code", "device_code": geraetecode})
            d = r.json()
        except (httpx.HTTPError, ValueError):
            continue                                                                # kurzer Netzfehler: weiter warten
        if d.get("access_token"):
            return d["access_token"]
        fehler = d.get("error") or ""
        if fehler == "slow_down":
            takt += 5
        elif fehler != "authorization_pending":
            codes = d.get("error_codes") or []
            if 53003 in codes or 50097 in codes or 53000 in codes:
                raise Abbruch(f"Eine Richtlinie für bedingten Zugriff verbietet diese Anmeldung. {HANDWEG}")
            raise Abbruch(ANMELDE_TEXT.get(fehler) or f"Die Anmeldung ist gescheitert ({fehler or r.status_code}). {HANDWEG}")
    raise Abbruch(ANMELDE_TEXT["expired_token"])


async def _ruf(c: httpx.AsyncClient, zugang: str, was: str, koerper: dict, methode: str = "POST") -> dict:
    r = await c.request(methode, KATALOG + was, json=koerper, headers={"Authorization": f"Bearer {zugang}", "User-Agent": "PowerShell"})
    try:
        d = r.json()
    except ValueError:
        d = {}
    if r.status_code != 200 or not isinstance(d, dict) or "ResponseResult" not in d:
        log.warning("Add-ins hochladen: %s → HTTP %s", was, r.status_code)
        if r.status_code in (401, 403):
            raise Abbruch(ERGEBNIS_TEXT["InsufficientPrivileges"])
        raise Abbruch(f"Microsoft hat unerwartet geantwortet (HTTP {r.status_code}). Vielleicht gibt es diesen Weg nicht mehr. {HANDWEG}")
    log.info("Add-ins hochladen: %s → %s", was, d.get("ResponseResult"))
    return d


def _grund(d: dict) -> str:
    wort = str(d.get("ResponseResult") or "")
    dazu = " ".join(str(x) for x in d.get("ErrorMessages") or [])[:200]
    return ERGEBNIS_TEXT.get(wort) or f"Microsoft meldet: {wort}{' – ' + dazu if dazu else ''}"


def _katalog_merken(art: str, fassung: str, zuweisung: dict | None = None) -> None:
    """Der Stand ist damit bekannt: Die Aufgabe erledigt sich sofort und nicht erst mit der nächsten Prüfung."""
    import addin_verteilung
    try:
        addin_verteilung.katalog_gelesen(art, fassung, zuweisung=zuweisung)
    except Exception as exc:                                                       # noqa: BLE001
        log.warning("Add-ins hochladen: Stand von %s nicht gemerkt: %s", art, exc)


GESENDET = "hochgeladen, die Zuweisung an alle ist gesendet, aber noch nicht bestätigt"


async def _abschliessen(neu: list[tuple[str, dict]], alle_gut: bool) -> None:
    """„Allen zugewiesen“ steht erst da, wenn Exchange es so zurückgibt: Der Erfolg des Hochladens belegt nur die Annahme.
    `neu`: (Art, Zeile) der erstmals hochgeladenen Add-ins; bei neuen Fassungen bleibt die Zuweisung, wie sie war."""
    import addin_verteilung as av
    try:
        from webui.routen import addin as _addin
        _addin.manifest_staende_auffrischen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Add-in-Fassungen nicht aufgefrischt: %s", exc)
    offen, falsch = [], []
    if neu:
        _lauf["text"] = "Die Zuweisung wird nachgelesen."
        try:
            import health_check
            erg = await asyncio.to_thread(health_check.katalog_lesen_sync)
            if not erg["ok"]:
                log.warning("Add-ins hochladen: Zuweisung nicht nachgelesen: %s", erg["fehler"][:200])
        except Exception as exc:                            # noqa: BLE001
            log.warning("Add-ins hochladen: Zuweisung nicht nachgelesen: %s", exc)
        for art, zeile in neu:
            an = av.zuweisung_text(art)
            if an == "alle":
                zeile["text"] = "hochgeladen und allen Benutzern zugewiesen"
            elif an:
                falsch.append(art)
                zeile.update(zustand=FEHLER, text=f"hochgeladen, aber nicht allen zugewiesen, sondern: {an}")
            else:
                offen.append(art)
    if not alle_gut:
        text = f"Nicht alles hat geklappt. {HANDWEG}"
    elif falsch:
        text = ("Hochgeladen, aber nicht allen Benutzern zugewiesen. Weise es im Admin Center unter „Integrierte Apps“ allen zu.")
    else:
        text = "Outlook übernimmt die Add-ins innerhalb von bis zu 3 Tagen."
        if offen:
            text += " Ob sie allen Benutzern zugewiesen sind, ist noch nicht bestätigt. Im Admin Center steht es unter „Integrierte Apps“."
    _lauf.update(zustand=FERTIG if alle_gut and not falsch else FEHLER, text=text)
    log.info("Add-ins hochladen beendet durch %s: %s", _lauf["konto"] or "?",
             ", ".join(f"{z['art']}={z['zustand']}" for z in _lauf["addins"])
             + (f"; Zuweisung unbestätigt: {', '.join(offen)}" if offen else ""))


async def _hochladen(c: httpx.AsyncClient, zugang: str, auswahl: list[dict]) -> tuple[list[tuple[str, dict]], bool]:
    """Liefert (erstmals hochgeladene Add-ins als (Art, Zeile), alles geklappt)."""
    neu: list[tuple[str, dict]] = []
    d = await _ruf(c, zugang, "GetAddInDetails", {"ProductIds": None, "GetFullDetails": False})
    if d["ResponseResult"] != "Success":
        raise Abbruch(_grund(d))
    da = {str(x.get("ProductId") or "").lower(): x for x in d.get("AddInDetails") or []}
    alle_gut = True
    for a, zeile in zip(auswahl, _lauf["addins"]):
        zeile["zustand"] = LAEUFT
        vorhanden = da.get(a["kennung"].lower())
        inhalt = base64.b64encode(a["xml"].encode("utf-8")).decode()
        if vorhanden and _fassung(vorhanden.get("Version") or "") >= _fassung(a["fassung"]):
            zeile.update(zustand=FERTIG, text="ist schon aktuell")
            _katalog_merken(a["art"], vorhanden["Version"])
            continue
        try:                                                # ein Fehler hält die übrigen Add-ins nicht auf
            if vorhanden:
                d = await _ruf(c, zugang, "UpdateAddIn", {"ProductId": a["kennung"], "AddInContents": inhalt, "Locale": "de-DE"}, "PUT")
                text = "aktualisiert, die Zuweisung bleibt"
            else:
                # An alle: Welche Postfächer eine Signatur bekommen, entscheidet das Gateway, nicht die Verteilung.
                d = await _ruf(c, zugang, "UploadAddIn", {"AddInContents": inhalt, "LimitedAvailability": False, "Members": None,
                                                         "DefaultStateForUser": "Mandatory", "Locale": "de-DE"})
                text = GESENDET
            fehler = "" if d["ResponseResult"] == "Success" else _grund(d)
        except Abbruch as exc:
            fehler = str(exc)
        except httpx.HTTPError as exc:
            fehler = f"Microsoft ist nicht erreichbar ({type(exc).__name__})."
        if fehler:
            alle_gut = False
            zeile.update(zustand=FEHLER, text=fehler)
        else:
            zeile.update(zustand=FERTIG, text=text)
            _katalog_merken(a["art"], a["fassung"], None if vorhanden else {"gesendet": True})
            if not vorhanden:
                neu.append((a["art"], zeile))
    return neu, alle_gut
