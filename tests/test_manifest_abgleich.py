"""Abgleich von Manifest und Laufzeit je Add-in.

Eine Funktion, die im Laufzeit-Skript steht, braucht ihre Voraussetzungen an drei Stellen:
Manifest (Berechtigung), Laufzeit-Datei (Anmeldung) und Freigabeliste für Classic Outlook.

1. Ruft das Skript eine angemeldete Gateway-Route, enthält die ausgelieferte Laufzeit-Datei MSAL und den
   gemeinsamen Anmelde-Baustein (`ExoAnmeldung`) und ruft ihn auf.
2. Dieselbe Laufzeit-Adresse steht in `/.well-known/microsoft-officeaddins-allowed.json`
   (Classic Outlook gibt die stille Anmeldung nur für dort genannte Skripte frei).
3. Die Berechtigung im Manifest deckt die verwendeten Schreib-Aufrufe von Office.js
   (`setSignatureAsync`, `internetHeaders.setAsync`, …) ab.

Die NAA-Anmeldung braucht keinen `WebApplicationInfo`-Block im Manifest: Sie läuft im Skript über MSAL
und die Bootstrap-App, die Umleitung `brk-multihub://<Host>` hängt am Host.
"""
import asyncio
import json
import re

import pytest

import settings_store
from webui.routen import addin_probe as ap, addin_senden as asn, addin_verfassen as av

BASE = "https://sig.example"


class _Req:
    headers: dict = {}

    def __init__(self):
        self.url = type("U", (), {"scheme": "https", "netloc": "sig.example", "hostname": "sig.example"})()


@pytest.fixture(autouse=True)
def umgebung(monkeypatch):
    daten = {"BOOTSTRAP_CLIENT_ID": "CID", "TENANT_ID": "TID", "ADDIN_BASE_URL": BASE,
             "EXO_PROBE_ONMESSAGESEND": True}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))
    monkeypatch.setenv("EXO_PROBE_ONMESSAGESEND", "1")


def _handler_verfassen():
    return av.HANDLER_DATEI.read_text(encoding="utf-8")


def _laufzeit_verfassen():
    return asyncio.run(av.verfassen_laufzeit_js(_Req())).body.decode("utf-8")


def _laufzeit_senden():
    return asn.laufzeit_quelltext(BASE)


def _laufzeit_probe():
    return ap.laufzeit_quelltext(BASE)


# (Name, Manifest, Handler-Datei, ausgelieferte Laufzeit, Adresse der Laufzeit im Manifest)
ADDINS = [
    ("verfassen", lambda: av.verfassen_manifest_xml(BASE), lambda: av.HANDLER_DATEI.read_text(encoding="utf-8"),
     _laufzeit_verfassen, av.LAUFZEIT_JS),
    ("senden", lambda: asn.senden_manifest_xml(BASE), lambda: asn.HANDLER_DATEI.read_text(encoding="utf-8"),
     _laufzeit_senden, asn.LAUFZEIT_JS),
    ("probe", lambda: ap.probe_manifest_xml(BASE), lambda: ap.HANDLER_DATEI.read_text(encoding="utf-8"),
     _laufzeit_probe, ap.LAUFZEIT_JS),
]

# Aufrufe, die eine angemeldete Gateway-Route ansprechen
_ANGEMELDET = re.compile(r"anmeldeWeg\.(?:anmeldung|kopf)\s*\(|Authorization|Bearer ")
# Office.js-Aufrufe, die den Entwurf ändern (Berechtigung ReadWriteItem; ReadItem genügt nicht)
_SCHREIBEND = re.compile(
    r"setSignatureAsync|internetHeaders\.setAsync|\.setSelectedDataAsync|body\.(?:setAsync|prependAsync|appendAsync)"
    r"|addFileAttachment\w*Async|disableClientSignatureAsync|subject\.setAsync|(?:to|cc|bcc)\.(?:setAsync|addAsync)")
_STUFEN = {"Restricted": 0, "ReadItem": 1, "ReadWriteItem": 2, "ReadWriteMailbox": 3}


def ruft_angemeldet(handler: str) -> bool:
    return bool(_ANGEMELDET.search(handler))


def anmeldung_fehlt(handler: str, laufzeit: str) -> list[str]:
    """Befunde, wenn `handler` angemeldet ruft, die ausgelieferte `laufzeit` aber den Baustein nicht trägt."""
    if not ruft_angemeldet(handler):
        return []
    fehlt = []
    if "@azure/msal-browser" not in laufzeit:      # Kennung der Bibliothek (der Baustein nennt nur ihre Funktion)
        fehlt.append("MSAL fehlt in der Laufzeit-Datei")
    if "var ExoAnmeldung =" not in laufzeit:
        fehlt.append("addin_anmeldung.js (ExoAnmeldung) fehlt in der Laufzeit-Datei")
    return fehlt


def berechtigung_fehlt(handler: str, xml: str) -> list[str]:
    stufe = re.search(r"<Permissions>\s*(\w+)\s*</Permissions>", xml)
    hat = _STUFEN.get(stufe.group(1) if stufe else "Restricted", 0)
    if _SCHREIBEND.search(handler) and hat < _STUFEN["ReadWriteItem"]:
        return [f"schreibende Office.js-Aufrufe, aber Berechtigung nur {stufe.group(1) if stufe else 'keine'}"]
    return []


@pytest.mark.parametrize("name,manifest,handler,laufzeit,adresse", ADDINS, ids=[a[0] for a in ADDINS])
def test_laufzeit_traegt_die_anmeldung_wenn_das_skript_sie_braucht(name, manifest, handler, laufzeit, adresse):
    assert anmeldung_fehlt(handler(), laufzeit()) == []


@pytest.mark.parametrize("name,manifest,handler,laufzeit,adresse", ADDINS, ids=[a[0] for a in ADDINS])
def test_berechtigung_deckt_die_schreibenden_aufrufe(name, manifest, handler, laufzeit, adresse):
    assert berechtigung_fehlt(handler(), manifest()) == []


@pytest.mark.parametrize("name,manifest,handler,laufzeit,adresse", ADDINS, ids=[a[0] for a in ADDINS])
def test_laufzeit_adresse_steht_in_allowed_json_wenn_angemeldet_wird(name, manifest, handler, laufzeit, adresse, manifest_gen):
    if not ruft_angemeldet(handler()):
        return          # nichts zu prüfen: ohne angemeldete Route braucht das Skript keinen Eintrag
    erlaubt = json.loads(asyncio.run(av.officeaddins_allowed(_Req())).body)["allowed"]
    if name == "verfassen" and manifest_gen == 2:
        adresse = av.LAUFZEIT_JS_G2
    assert BASE + adresse in erlaubt


@pytest.mark.parametrize("name,manifest,handler,laufzeit,adresse", ADDINS, ids=[a[0] for a in ADDINS])
def test_manifest_verweist_auf_genau_diese_laufzeit(name, manifest, handler, laufzeit, adresse, manifest_gen):
    if name == "verfassen" and manifest_gen == 2:
        assert f"{BASE}{adresse}" not in manifest()
        adresse = av.LAUFZEIT_JS_G2
    assert f"{BASE}{adresse}" in manifest()


# ── Der Prüfer selbst: er muss anschlagen, sonst ist er wertlos ──────────────────────────────

def test_pruefer_erkennt_angemeldeten_aufruf_ohne_baustein():
    handler = "fetch(url, { headers: anmeldeWeg.kopf(a) });"
    assert anmeldung_fehlt(handler, "var EXO_SENDEN = {};") == [
        "MSAL fehlt in der Laufzeit-Datei", "addin_anmeldung.js (ExoAnmeldung) fehlt in der Laufzeit-Datei"]
    assert anmeldung_fehlt("nur senden", "var EXO_SENDEN = {};") == []


def test_pruefer_erkennt_schreibenden_aufruf_ohne_berechtigung():
    handler = "item.body.setSignatureAsync(x, o, cb);"
    assert berechtigung_fehlt(handler, "<Permissions>ReadItem</Permissions>")
    assert not berechtigung_fehlt(handler, "<Permissions>ReadWriteItem</Permissions>")
    assert berechtigung_fehlt("item.internetHeaders.setAsync(o, cb)", "<OfficeApp/>")


def test_senden_laufzeit_ohne_baustein_wuerde_rot(monkeypatch):
    """Gegenprobe am echten Skript: Ruft der Senden-Handler angemeldet und fehlt der Baustein in der
    ausgelieferten Datei, schlägt die Prüfung an."""
    handler = asn.HANDLER_DATEI.read_text(encoding="utf-8") + "\nfetch(u, {headers: anmeldeWeg.kopf(a)});"
    ohne = _laufzeit_senden().replace("var ExoAnmeldung =", "var Anderes =")
    assert anmeldung_fehlt(handler, ohne)
