"""Verfassen-Add-in (Start-Ereignis + NAA): Token-Prüfung, Endpunkt, Manifest.

Der Signatur-Endpunkt nimmt ein Bearer-Token OHNE Sitzung und ohne nonce an —
das Token ist die ganze Anmeldung. Deshalb muss jede einzelne Bedingung greifen
(Signatur, Aussteller, Audience, azp, Bereich, Tenant, Version, Ablauf), und die
Adresse kommt aus dem Token, nie aus einem Parameter.
"""
import asyncio
import json
import re
import time
import xml.etree.ElementTree as ET

import pytest

import config

import graph_client
import settings_store
import signature_engine
import sso
from webui.routen import addin, addin_verfassen as av


# ── Token ───────────────────────────────────────────────────────────────────────

def _keypair():
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key, key.public_key()


class _JWKS:
    def __init__(self, pub):
        self._pub = pub

    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": self._pub})()


_PRIV, _PUB = _keypair()


def _token(priv=_PRIV, **over):
    import jwt
    now = int(time.time())
    claims = {"aud": "CID", "iss": "https://login.microsoftonline.com/TID/v2.0",
              "tid": "TID", "ver": "2.0", "azp": "CID", "scp": "access_as_user",
              "exp": now + 300, "iat": now, "oid": "OID-1",
              "preferred_username": "Erika@firma-test.example"}
    claims.update(over)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, priv, algorithm="RS256")


@pytest.fixture
def umgebung(monkeypatch):
    daten = {"BOOTSTRAP_CLIENT_ID": "CID", "TENANT_ID": "TID",
             "ADDIN_BASE_URL": "https://sig.example",
             "MAILBOX_CONFIG": {"erika@firma-test.example": {"sig": True, "template": "default"}}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", lambda patch: daten.update(patch))
    monkeypatch.setattr(sso, "_jwks_client", lambda uri: _JWKS(_PUB))
    return daten


def ohne_messung(url: str) -> str:
    """Abrufadresse ohne Manifest-Generation und Startzeit — die beim Öffnen einer Mail immer dabei sind."""
    kern, n = re.subn(r"&gen=1&ms=[0-9]{1,5}(?=&|$)", "", url)
    assert n == 1, url
    return kern


def test_gueltiges_token_wird_angenommen(umgebung):
    c = sso.verify_access_token(_token())
    assert c and c["preferred_username"] == "Erika@firma-test.example"


@pytest.mark.parametrize("abweichung", [
    {"aud": "FREMD"},
    {"aud": "api://CID"},                                   # v1-Form der Audience
    {"iss": "https://sts.windows.net/TID/"},                 # v1-Aussteller
    {"iss": "https://login.microsoftonline.com/ANDERER/v2.0"},
    {"tid": "ANDERER"},
    {"ver": "1.0"},
    {"ver": None},
    {"azp": "FREMDE-APP"},
    {"azp": None},
    {"scp": "User.Read"},
    {"scp": "access_as_user_x"},                            # Teilwort reicht nicht
    {"scp": None},
    {"exp": int(time.time()) - 300},
# Kennung ohne die Uhrzeit: Sonst sammeln parallele Läufe (pytest -n) je Arbeiter
# eine andere Kennung, und xdist bricht mit „Different tests were collected“ ab.
], ids=lambda d: ",".join(f"{k}={'abgelaufen' if k == 'exp' else v}" for k, v in d.items()))
def test_jede_abweichung_wird_abgewiesen(umgebung, abweichung):
    assert sso.verify_access_token(_token(**abweichung)) is None


def test_fremder_schluessel_wird_abgewiesen(umgebung):
    fremd, _ = _keypair()
    assert sso.verify_access_token(_token(priv=fremd)) is None


def test_ohne_tenant_kein_rueckfall_auf_organizations(umgebung):
    umgebung["TENANT_ID"] = ""
    import config
    if getattr(config, "TENANT_ID", ""):
        pytest.skip("TENANT_ID aus der Umgebung gesetzt")
    # Ein Token, das zum leeren Tenant „passt“ — ohne den Wächter ginge es durch.
    leer = _token(iss="https://login.microsoftonline.com//v2.0", tid="")
    assert sso.verify_access_token(leer) is None


# ── Endpunkt ────────────────────────────────────────────────────────────────────

class _Req:
    def __init__(self, auth=None):
        self.headers = {"authorization": auth} if auth else {}
        self.url = type("U", (), {"scheme": "https", "netloc": "sig.example",
                                  "hostname": "sig.example"})()


@pytest.fixture
def rendern(monkeypatch):
    aufrufe = []

    async def _user(email):
        aufrufe.append(email)
        return graph_client.UserData(mail=email)
    monkeypatch.setattr(graph_client, "get_user", _user)
    monkeypatch.setattr(signature_engine, "render", lambda u, t, extra=None: (f"<p>SIG {u.mail} {t}</p>", ""))
    return aufrufe


def _abruf(auth):
    r = asyncio.run(av.verfassen_signatur(_Req(auth)))
    return r.status_code, json.loads(r.body), r.headers


def test_signatur_des_token_inhabers_markiert(umgebung, rendern):
    code, body, kopf = _abruf("Bearer " + _token())
    assert code == 200
    assert rendern == ["erika@firma-test.example"]                  # aus dem Token, kleingeschrieben
    assert body["html"] == addin.markiert("<p>SIG erika@firma-test.example default</p>")
    assert body["vorlage"] == "default"                      # für den Hinweis auf dem Handy
    assert 'id="exo-sig-s"' in body["html"]                  # Gateway erkennt sie wieder
    assert kopf["access-control-allow-origin"] == "*"


@pytest.mark.parametrize("auth", [None, "Bearer ", "Basic abc", "Bearer kaputt"])
def test_ohne_gueltiges_token_401(umgebung, rendern, auth):
    code, _body, kopf = _abruf(auth)
    assert code == 401 and rendern == []
    assert kopf["access-control-allow-origin"] == "*"        # sonst sieht das Skript nur „Netzfehler“


def test_falsches_token_401_auch_mit_bekannter_adresse(umgebung, rendern):
    code, _b, _k = _abruf("Bearer " + _token(azp="FREMDE-APP"))
    assert code == 401 and rendern == []


def test_nicht_betreutes_postfach_bekommt_nichts(umgebung, rendern):
    umgebung["MAILBOX_CONFIG"] = {"andere@firma-test.example": {}}
    code, body, _k = _abruf("Bearer " + _token())
    assert code == 200 and body == {"html": ""} and rendern == []


def test_vorabanfrage_erlaubt_authorization(umgebung):
    r = asyncio.run(av.verfassen_signatur_vorab())
    assert r.status_code == 204
    assert "Authorization" in r.headers["access-control-allow-headers"]


# ── Manifest, Laufzeit, well-known ──────────────────────────────────────────────

NS = {"o": "http://schemas.microsoft.com/office/appforoffice/1.1",
      "bt": "http://schemas.microsoft.com/office/officeappbasictypes/1.0"}


def _manifest():
    return ET.fromstring(asyncio.run(av.verfassen_manifest(_Req())).body)


def _urls(root):
    return {e.get("id"): e.get("DefaultValue") for e in root.iter() if e.tag.endswith("}Url")}


def test_eigene_kennung_nicht_die_des_einstell_addins(umgebung):
    root = _manifest()
    eigene = root.find("o:Id", NS).text
    assert eigene == av.addin_id("sig.example")
    bisher = ET.fromstring(asyncio.run(addin.addin_manifest(_Req())).body).find("o:Id", NS).text
    assert eigene != bisher


def test_start_ereignis_und_laufzeit(umgebung, manifest_gen):
    root = _manifest()
    ereignisse = [e for e in root.iter() if e.tag.endswith("}LaunchEvent")]
    assert [(e.get("Type"), e.get("FunctionName")) for e in ereignisse] == [
        ("OnNewMessageCompose", "beimVerfassen"),
        ("OnMessageRecipientsChanged", "beiEmpfaengern"),
        ("OnMessageFromChanged", "beiAbsender")] * 2       # Desktop + Mobil
    handler = av.HANDLER_DATEI.read_text(encoding="utf-8")
    for name in ("beimVerfassen", "beiEmpfaengern", "beiAbsender"):
        assert f"Office.actions.associate('{name}'" in handler
    override = next(e for e in root.iter() if e.tag.endswith("}Override"))
    assert override.get("type") == "javascript"
    assert _urls(root)[override.get("resid")] == "https://sig.example" + {1: av.LAUFZEIT_JS, 2: av.LAUFZEIT_JS_G2}[manifest_gen]


V11 = "{http://schemas.microsoft.com/office/mailappversionoverrides/1.1}"


@pytest.mark.parametrize("formfaktor", ["DesktopFormFactor", "MobileFormFactor"])
def test_beide_formfaktoren_starten_dieselbe_laufzeit(umgebung, formfaktor):
    """Outlook mobil (iOS/Android) braucht einen eigenen MobileFormFactor; ohne
    ihn passiert auf dem Handy beim Verfassen nichts."""
    root = _manifest()
    ff = next(e for e in root.iter() if e.tag == V11 + formfaktor)
    punkt = ff.find(V11 + "ExtensionPoint")
    assert punkt.get("{http://www.w3.org/2001/XMLSchema-instance}type") == "LaunchEvent"
    ereignis = punkt.find(f"{V11}LaunchEvents/{V11}LaunchEvent")
    assert (ereignis.get("Type"), ereignis.get("FunctionName")) == (
        "OnNewMessageCompose", "beimVerfassen")
    laufzeit = next(e for e in root.iter() if e.tag == V11 + "Runtime")
    assert punkt.find(V11 + "SourceLocation").get("resid") == laufzeit.get("resid")


def test_mindestversion_laesst_outlook_mobil_zu(umgebung):
    """Outlook mobil meldet nur Mailbox 1.5. Verlangt das Manifest mehr, wird
    das Add-in dort nie geladen — trotz MobileFormFactor."""
    root = _manifest()
    v11 = next(e for e in root.iter() if e.tag == V11 + "VersionOverrides")
    sets = v11.find(f"{V11}Requirements/{{{NS['bt']}}}Sets")
    assert sets.get("DefaultMinVersion") == "1.5"


def test_well_known_nennt_genau_das_skript_aus_dem_manifest(umgebung, manifest_gen):
    """Classic Outlook gibt SSO nur für Skripte frei, die dort aufgeführt sind —
    weicht die Adresse ab, scheitert die Anmeldung still."""
    root = _manifest()
    override = next(e for e in root.iter() if e.tag.endswith("}Override"))
    erlaubt = json.loads(asyncio.run(av.officeaddins_allowed(_Req())).body)["allowed"]
    assert _urls(root)[override.get("resid")] == erlaubt[manifest_gen - 1]
    assert len(erlaubt) == 3 and erlaubt[2].endswith("/addin/senden/laufzeit.js")   # Senden & S/MIME meldet sich ebenfalls an


def test_laufzeit_skript_ist_eine_datei_mit_msal_konfig_und_handler(umgebung, manifest_gen):
    inhalt = asyncio.run(av.verfassen_laufzeit_js(_Req())).body.decode("utf-8")
    assert inhalt.startswith("/*! @azure/msal-browser v3.30.0")
    assert "createNestablePublicClientApplication" in inhalt
    konf = json.loads(inhalt.split("var EXO_VERFASSEN = ", 1)[1].split(";\n", 1)[0])
    assert konf == {"clientId": "CID",
                    "authority": "https://login.microsoftonline.com/TID",
                    "scope": "api://CID/access_as_user",
                    "api": "https://sig.example" + av.SIGNATUR_API,
                    "meldung": "https://sig.example" + av.MELDUNG_API,
                    "zertifikate": "https://sig.example" + av.ZERTIFIKATE_API,
                    "kettenkopf": "X-Exo-Sig-Kette", "zusatzkopf": "X-Exo-Sig-Zusatz",
                    "textkopf": "X-Exo-Sig-Text", "vorlagekopf": "X-Exo-Sig-Vorlage",
                    "handkopf": "X-Exo-Sig-Hand",
                    "identkopf": "X-Exchange-Identitaet",
                    "app": {1: "Signatur", 2: "Meine Signatur"}[manifest_gen],      # Abwesenheit aus
                    "fassung": config.VERSION, "hinweis_pc": False}
    assert "\nimport " not in inhalt and "\nexport " not in inhalt   # Classic: keine Importe


def test_msal_datei_unveraendert():
    """Abgelegt aus dem npm-Paket @azure/msal-browser 3.30.0 (Integrität laut
    Register geprüft). Eine stille Änderung der Datei soll auffallen."""
    import hashlib
    assert hashlib.sha256(av.MSAL_DATEI.read_bytes()).hexdigest() == \
        "273d446b381814e563442267a072904fb3b7fd0164f4a688ede80f0d74565b3e"


def test_handler_beendet_immer():
    """Statisch, weil Office.js hier nicht läuft: Abschluss über
    event.completed() am Ende der Kette. Antworten: tests/test_addin_antwort.py."""
    js = av.HANDLER_DATEI.read_text(encoding="utf-8")
    assert js.count("event.completed();") == 2          # Kommentar oben nennt es ohne „;“
    # Abschluss nur über beenden(): am Ende der Kette UND nach der Zeitgrenze, nie doppelt
    assert ".then(beenden);" in js and "function beenden()" in js
    assert "acquireTokenPopup(" not in js and "loginPopup(" not in js   # kein Fenster im Ereignis


def _handler_lauf(item_js: str, plattform: str = "iOS", antwort: str = "{html: '<p>SIG</p>'}",
                  konf: str = "", ereignis: str = "beimVerfassen") -> dict:
    """Den echten Handler in Node ausführen, mit nachgebautem Office-Objekt."""
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    js = """
var protokoll = {fertig: 0, abrufe: 0, hinweise: [], gesetzt: null};
var handler = null;
var item = %s;
item.notificationMessages = {replaceAsync: function (id, m) { protokoll.hinweise.push(m.message); }};
var handlers = {};
globalThis.Office = {
  AsyncResultStatus: {Succeeded: 'succeeded', Failed: 'failed'},
  CoercionType: {Html: 'html', Text: 'text'},
  MailboxEnums: {ItemNotificationMessageType: {InformationalMessage: 'info'}},
  context: {mailbox: {item: item}, diagnostics: {platform: PLATTFORM}},
  actions: {associate: function (n, f) { handlers[n] = f; if (n === 'beimVerfassen') handler = f; }}
};
globalThis.msal = {createNestablePublicClientApplication: function () {
  return Promise.resolve({acquireTokenSilent: function () {
    return Promise.resolve({accessToken: 'T'}); }}); }};
globalThis.EXO_VERFASSEN = {clientId: 'C', authority: 'A', scope: 'S', api: 'https://x/api', app: 'Signatur & Abwesenheit'KONF};
globalThis.fetch = function (url) { protokoll.abrufe++; protokoll.url = url;
  return Promise.resolve({ok: true, json: function () { return Promise.resolve(ANTWORT); }}); };
""".replace("PLATTFORM", json.dumps(plattform)).replace("ANTWORT", antwort).replace("KONF", konf) % item_js + av.handler_quelltext() + """
handlers[EREIGNIS]({completed: function () { protokoll.fertig++; }});
setTimeout(function () { process.stdout.write(JSON.stringify(protokoll)); }, 50);
"""
    js = js.replace("EREIGNIS", json.dumps(ereignis))
    out = subprocess.run([node, "-"], input=js, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


_OK = "function (cb) { cb({status: 'succeeded', value: %s}); }"
_VOLL = ("{getComposeTypeAsync: " + _OK % "{composeType: 'newMail'}" +
         ", disableClientSignatureAsync: " + _OK % "null" +
         ", body: {setSignatureAsync: function (h, o, cb) { protokoll.gesetzt = h; "
         "cb({status: 'succeeded'}); }}}")


def test_handler_setzt_die_signatur_und_meldet_die_plattform():
    p = _handler_lauf(_VOLL)
    assert p["gesetzt"] == "<p>SIG</p>" and p["fertig"] == 1 and not p["hinweise"]
    assert ohne_messung(p["url"]) == "https://x/api?client=iOS&anlass=start&js="


@pytest.mark.parametrize("item", [
    "{body: {}}",                                                    # beides fehlt
    "{getComposeTypeAsync: " + _OK % "{composeType: 'newMail'}" + ", body: {}}",
    "{body: {setSignatureAsync: function () {}}}",
])
def test_ohne_signatur_apis_still_beenden(item):
    """Das Manifest verlangt nur Mailbox 1.5 (Outlook mobil). Fehlen die APIs,
    beendet der Handler sofort — ohne Abruf der Signatur und ohne Fehlerhinweis;
    gemeldet wird der stille Weg einmal ans Meldungsziel (kein Signatur-Abruf)."""
    p = _handler_lauf(item)
    assert p["fertig"] == 1 and p["hinweise"] == [] and p["gesetzt"] is None
    assert p["abrufe"] == 1 and p.get("url") != "https://x/api"      # nur die Meldung, nie die Signatur


def _mit_koerper(art: str) -> str:
    return _VOLL[:-2] + ", getTypeAsync: " + _OK % repr(art) + "}}"


def _text_item(mit_kopf: bool = True) -> str:
    kopf = (", internetHeaders: {setAsync: function (k, cb) { protokoll.kopf = k; "
            "cb({status: 'succeeded'}); }}") if mit_kopf else ""
    return ("{getComposeTypeAsync: " + _OK % "{composeType: 'newMail'}" +
            ", disableClientSignatureAsync: " + _OK % "null" + kopf +
            ", body: {getTypeAsync: " + _OK % "'text'" +
            ", setSignatureAsync: function (h, o, cb) { protokoll.gesetzt = h; protokoll.art = o.coercionType; "
            "cb({status: 'succeeded'}); }}}")


_TEXT_KONF = ", textkopf: 'X-Exo-Sig-Text'"


def test_nur_text_entwurf_bekommt_den_text_block_und_den_kopf():
    """Nur-Text-Entwurf (Explorer → Senden an): HTML scheitert dort mit
    InvalidFormatError. Das Add-in setzt den Text-Block mit Text-Format und
    kennzeichnet den Entwurf, damit das Gateway ihn nicht ein zweites Mal anhängt."""
    p = _handler_lauf(_text_item(), plattform="PC", konf=_TEXT_KONF,
                      antwort="{html: '<p>SIG</p>', text: 'Max Mustermann'}")
    assert p["gesetzt"] == "Max Mustermann" and p["art"] == "text"
    assert p["kopf"] == {"X-Exo-Sig-Text": "1"}
    assert p["fertig"] == 1 and not p["hinweise"]


def test_nur_text_ohne_kopf_api_setzt_nichts():
    """Ohne Kopf könnte das Gateway den Block nicht erkennen und hängte ihn ein
    zweites Mal an — dann bleibt der Entwurf unberührt (Gateway signiert beim Versand)."""
    p = _handler_lauf(_text_item(mit_kopf=False), plattform="PC", konf=_TEXT_KONF,
                      antwort="{html: '<p>SIG</p>', text: 'Max Mustermann'}")
    assert p["gesetzt"] is None and p["fertig"] == 1 and not p["hinweise"]


def test_nur_text_ohne_text_in_der_antwort_setzt_nichts():
    p = _handler_lauf(_text_item(), plattform="PC", konf=_TEXT_KONF,
                      antwort="{html: '<p>SIG</p>'}")
    assert p["gesetzt"] is None and "kopf" not in p and p["fertig"] == 1


@pytest.mark.parametrize("ereignis", ["beiEmpfaengern", "beiAbsender"])
def test_nur_text_wechsel_setzt_keine_zweite_signatur_sondern_meldet(ereignis):
    """OWA: setSignatureAsync ersetzt im Text-Format keinen vorhandenen Block. Beim
    Wechsel von Empfänger oder Absender setzt das Add-in dort nichts neu und sagt es."""
    p = _handler_lauf(_text_item(), plattform="PC", konf=_TEXT_KONF,
                      antwort="{html: '<p>SIG</p>', text: 'Max Mustermann'}", ereignis=ereignis)
    assert p["gesetzt"] is None and "kopf" not in p
    assert p["hinweise"] == ["Im Nur-Text-Format wechselt die Signatur nicht automatisch."]
    assert p["abrufe"] == 0 and p["fertig"] == 1


def test_nur_text_start_setzt_weiter_den_text_block():
    p = _handler_lauf(_text_item(), plattform="PC", konf=_TEXT_KONF,
                      antwort="{html: '<p>SIG</p>', text: 'Max Mustermann'}",
                      ereignis="beimVerfassen")
    assert p["gesetzt"] == "Max Mustermann" and not p["hinweise"]


def test_html_wechsel_setzt_die_signatur_weiter():
    p = _handler_lauf(_mit_koerper("html"), plattform="PC", ereignis="beiEmpfaengern")
    assert p["gesetzt"] == "<p>SIG</p>" and not p["hinweise"]


def test_html_entwurf_bekommt_die_signatur_weiter():
    p = _handler_lauf(_mit_koerper("html"), plattform="PC")
    assert p["gesetzt"] == "<p>SIG</p>" and p["fertig"] == 1 and not p["hinweise"]


def test_scheiternde_typabfrage_gilt_als_html():
    item = _VOLL[:-2] + ", getTypeAsync: function (cb) { cb({status: 'failed', error: {}}); }}}"
    p = _handler_lauf(item, plattform="PC")
    assert p["gesetzt"] == "<p>SIG</p>" and p["fertig"] == 1


@pytest.mark.parametrize("roh, erwartet", [
    ("iOS", "iOS"), ("Android", "Android"), ("PC", "PC"), (None, "unbekannt"),
    ("iOS\nFAKE 200 OK", "iOSFAKE200OK"), ("<script>", "script"), ("x" * 50, "x" * 20),
])
def test_plattform_im_protokoll_beschnitten(umgebung, rendern, caplog, roh, erwartet):
    req = _Req("Bearer " + _token())
    req.query_params = {"client": roh} if roh is not None else {}
    import logging
    with caplog.at_level(logging.INFO):
        asyncio.run(av.verfassen_signatur(req))
    zeile = next(r.getMessage() for r in caplog.records if "geliefert" in r.getMessage())
    assert f"({erwartet}, Ereignis: " in zeile


# ── Welche Fassung läuft im Client? Ereignis und Laufzeit im Protokoll ─────────

@pytest.mark.parametrize("q, steht, fehlt", [
    ({"anlass": "start"}, "Ereignis: Start", "Zwischenspeicher"),
    ({"anlass": "empfaenger"}, "Ereignis: Empfänger geändert", "Zwischenspeicher"),
    ({"anlass": "absender"}, "Ereignis: Absender geändert", "Zwischenspeicher"),
    ({}, "Ereignis: unbekannt", "Zwischenspeicher"),                 # alte Laufzeit
    ({"anlass": "<x>\n200"}, "Ereignis: unbekannt", "<x>"),
    ({"anlass": "start", "js": "1.0.1"}, "Laufzeit 1.0.1 aus dem Zwischenspeicher", "\n"),
    ({"anlass": "start", "js": "1.0.1<b>\n"}, "Laufzeit 1.0.1 aus", "<b>"),
])
def test_ereignis_und_laufzeit_im_protokoll(umgebung, rendern, caplog, q, steht, fehlt):
    req = _Req("Bearer " + _token())
    req.query_params = {"client": "PC", **q}
    import logging
    with caplog.at_level(logging.INFO):
        asyncio.run(av.verfassen_signatur(req))
    zeile = next(r.getMessage() for r in caplog.records if "geliefert" in r.getMessage())
    assert steht in zeile and fehlt not in zeile


def test_eigene_laufzeit_wird_nicht_als_zwischenspeicher_gemeldet(umgebung, rendern, caplog):
    req = _Req("Bearer " + _token())
    req.query_params = {"client": "PC", "anlass": "start", "js": config.VERSION}
    import logging
    with caplog.at_level(logging.INFO):
        asyncio.run(av.verfassen_signatur(req))
    assert not any("Zwischenspeicher" in r.getMessage() for r in caplog.records)


def test_hinweis_am_pc_nur_wenn_eingeschaltet():
    aus = _handler_lauf(_VOLL, plattform="PC", antwort=_MIT_VORLAGE)
    an = _handler_lauf(_VOLL, plattform="PC", antwort=_MIT_VORLAGE, konf=", hinweis_pc: true")
    assert aus["gesetzt"] == an["gesetzt"] == "<p>SIG</p>"
    assert aus["hinweise"] == []
    assert an["hinweise"] == ["Signatur \u201eKompakt\u201c eingef\u00fcgt"]    # am PC ohne „Apps →“


def test_laufzeit_meldet_ihre_fassung():
    p = _handler_lauf(_VOLL, plattform="PC", konf=", fassung: '9.9.9'")
    assert ohne_messung(p["url"]).endswith("&anlass=start&js=9.9.9")


# ── Tab: NAA-Token gegen Sitzungsmerkmal ───────────────────────────────────────

def _tab(auth, monkeypatch, self_service=True, admins=None):
    from webui import deps
    daten_get = settings_store.get

    def get(k, d=None):
        if k == "SELF_SERVICE_ENABLED":
            return self_service
        if k == "ADMIN_USERS":
            return admins or []
        return daten_get(k, d)
    monkeypatch.setattr(settings_store, "get", get)
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis")
    r = asyncio.run(av.tab_sitzung(_Req(auth)))
    return r.status_code, json.loads(r.body), r.headers, deps


def test_tab_tauscht_naa_token_gegen_self_sitzung(umgebung, monkeypatch):
    code, body, kopf, deps = _tab("Bearer " + _token(), monkeypatch)
    assert code == 200
    sitzung = sso.verify_session_cookie(body["token"])
    assert sitzung["u"] == "erika@firma-test.example"                 # aus dem Token, klein
    assert sitzung["r"] == sso.ROLE_SELF
    assert "no-store" in kopf["cache-control"]


def test_tab_gibt_auch_verwaltern_nur_self(umgebung, monkeypatch):
    """Ein Bearer-Token eröffnet keine Verwaltungssitzung."""
    code, body, _k, _d = _tab("Bearer " + _token(), monkeypatch,
                              admins=[{"upn": "erika@firma-test.example", "role": "admin"}])
    assert code == 200 and sso.verify_session_cookie(body["token"])["r"] == sso.ROLE_SELF


@pytest.mark.parametrize("auth", [None, "Bearer ", "Basic abc", "Bearer kaputt"])
def test_tab_ohne_gueltiges_token_401(umgebung, monkeypatch, auth):
    code, body, _k, _d = _tab(auth, monkeypatch)
    assert code == 401 and "token" not in body


def test_tab_fremde_app_401(umgebung, monkeypatch):
    code, _b, _k, _d = _tab("Bearer " + _token(azp="FREMD"), monkeypatch)
    assert code == 401


def test_tab_ohne_self_service_403(umgebung, monkeypatch):
    code, body, _k, _d = _tab("Bearer " + _token(), monkeypatch, self_service=False)
    assert code == 403 and "token" not in body


def test_tab_nicht_betreutes_postfach_403(umgebung, monkeypatch):
    code, body, _k, _d = _tab("Bearer " + _token(preferred_username="fremd@firma-test.example"), monkeypatch)
    assert code == 403 and "token" not in body


def test_tab_sitzung_ist_eine_post_route():
    routen = {(r.path, m) for r in av.router.routes for m in getattr(r, "methods", ())}
    assert (av.TAB_SITZUNG_API, "POST") in routen


_MIT_VORLAGE = "{html: '<p>SIG</p>', vorlage: 'Kompakt'}"


def test_handy_meldet_eingefuegte_signatur_und_wo_man_sie_aendert():
    """Auf dem Handy gibt es keinen Knopf beim Verfassen — die Zeile ist der
    einzige Hinweis, welche Signatur kam und wo man sie ändert."""
    for plattform in ("iOS", "Android"):
        p = _handler_lauf(_VOLL, plattform, _MIT_VORLAGE)
        assert p["gesetzt"] == "<p>SIG</p>" and p["fertig"] == 1
        assert p["hinweise"] == ["Signatur \u201eKompakt\u201c eingef\u00fcgt \u2013 "
                                 "\u00e4ndern unter Apps \u2192 Signatur & Abwesenheit"], plattform


@pytest.mark.parametrize("plattform", ["PC", "OfficeOnline", "Mac"])
def test_am_pc_kein_hinweis(plattform):
    """Dort steht der Knopf bereit — keine Zeile bei jeder neuen Mail (Vorgabe;
    einschaltbar über VERFASSEN_HINWEIS_PC)."""
    p = _handler_lauf(_VOLL, plattform, _MIT_VORLAGE)
    assert p["gesetzt"] == "<p>SIG</p>" and p["hinweise"] == []


def test_kein_hinweis_ohne_eingefuegte_signatur():
    leer = _handler_lauf(_VOLL, "iOS", "{html: '', vorlage: ''}")
    assert leer["gesetzt"] is None and leer["hinweise"] == []
    fehl = _VOLL.replace("cb({status: 'succeeded'}); }}}", "cb({status: 'failed', error: {message: 'X'}}); }}}")
    assert fehl != _VOLL
    p = _handler_lauf(fehl, "iOS", _MIT_VORLAGE)
    assert len(p["hinweise"]) == 1 and "nicht einfügen" in p["hinweise"][0]


def test_taskpane_knopf_prueft_nur_text_vor_dem_schreiben():
    """Der Knopf „Signatur einfügen“ (addin_compose.html) schreibt HTML wie das
    Start-Ereignis — in einem Nur-Text-Entwurf scheitert das ebenso. Die
    Typabfrage muss vor jedem schreibenden Aufruf stehen."""
    from pathlib import Path
    seite = (Path(__file__).resolve().parent.parent / "app/webui/templates/addin_compose.html").read_text(encoding="utf-8")
    start = seite.index("function replaceSig()")
    pruefung = seite.index("getTypeAsync", start)
    schreiben = [seite.index(s, start) for s in ("setSignatureAsync(", "body.setAsync(")]
    assert pruefung < min(schreiben)
    assert "Office.CoercionType.Text" in seite[pruefung:min(schreiben)]


def test_postfach_nur_mit_smime_bekommt_keine_signatur(umgebung, rendern):
    """Haken „Signatur“ aus, nur S/MIME: auch das Verfassen-Add-in setzt nichts
    (policies.ohne_signatur)."""
    umgebung["MAILBOX_CONFIG"] = {"erika@firma-test.example": {"smime": True, "template": "default"}}
    code, body, _k = _abruf("Bearer " + _token())
    assert code == 200 and body == {"html": ""} and rendern == []


# ── Bilder als Inline-Anhang (v1.12.136, signatur_bilder.py) ─────────────────────

_MIT_ANHANG = ("{getComposeTypeAsync: " + _OK % "{composeType: 'newMail'}" +
               ", disableClientSignatureAsync: " + _OK % "null" +
               ", getAttachmentsAsync: function (cb) { cb({status: 'succeeded', value: "
               "(protokoll.anhaenge || []).map(function (a) { return {name: a.name}; })}); }"
               ", addFileAttachmentFromBase64Async: function (b, n, o, cb) {"
               " protokoll.anhaenge = (protokoll.anhaenge || []).concat([{name: n, inline: o.isInline, b: b}]);"
               " protokoll.reihenfolge = (protokoll.reihenfolge || []).concat(['anhang']); cb({status: 'succeeded', value: 1}); }"
               ", body: {setSignatureAsync: function (h, o, cb) { protokoll.gesetzt = h;"
               " protokoll.reihenfolge = (protokoll.reihenfolge || []).concat(['signatur']); cb({status: 'succeeded'}); }}}")
_ANTWORT_BILD = ("{html: '<p>SIG</p><img src=\"cid:gwsig-ab.png\">', vorlage: 'Logo', "
                 "bilder: [{name: 'gwsig-ab.png', typ: 'image/png', base64: 'QUJD'}]}")


def test_handler_haengt_bilder_inline_an_bevor_er_die_signatur_setzt():
    """Logos sollen nicht bis zur Unkenntlichkeit verkleinert werden müssen —
    Outlook nimmt in setSignatureAsync höchstens 30.000 Zeichen. MS-Weg: Bild als Inline-Anhang, HTML verweist per cid."""
    p = _handler_lauf(_MIT_ANHANG, plattform="PC", antwort=_ANTWORT_BILD)
    assert "&inline=1" in p["url"]
    assert p["anhaenge"] == [{"name": "gwsig-ab.png", "inline": True, "b": "QUJD"}]
    assert p["reihenfolge"] == ["anhang", "signatur"]
    assert 'cid:gwsig-ab.png' in p["gesetzt"] and p["fertig"] == 1 and not p["hinweise"]


def test_handler_haengt_vorhandenes_bild_nicht_doppelt_an():
    item = _MIT_ANHANG.replace("var item", "var item")
    vorher = "(function () { protokoll.anhaenge = [{name: 'gwsig-ab.png'}]; return %s; })()" % item
    p = _handler_lauf(vorher, plattform="PC", antwort=_ANTWORT_BILD)
    assert p["anhaenge"] == [{"name": "gwsig-ab.png"}] and p["gesetzt"]


def test_ohne_anhang_api_kein_inline_wunsch():
    """Alte Clients (ohne Mailbox 1.8): Abruf ohne inline=1 — das Gateway liefert
    dann wie bisher die Signatur mit eingebetteten Bildern."""
    p = _handler_lauf(_VOLL, plattform="PC")
    assert "inline=1" not in p["url"]


_MIT_KOPF = ("{getComposeTypeAsync: " + _OK % "{composeType: 'newMail'}" +
             ", disableClientSignatureAsync: " + _OK % "null" +
             ", internetHeaders: {setAsync: function (k, cb) { protokoll.kopf = k; "
             "cb({status: 'succeeded'}); }}"
             ", body: {setSignatureAsync: function (h, o, cb) { protokoll.gesetzt = h; "
             "cb({status: 'succeeded'}); }}}")


def test_handler_meldet_die_gesetzten_zusaetze_im_kopf():
    p = _handler_lauf(_MIT_KOPF, antwort="{html: '<p>SIG</p>', zusatz: ['banner','disclaimer']}",
                      konf=", zusatzkopf: 'X-Z'")
    assert p["kopf"] == {"X-Z": "banner,disclaimer"} and p["gesetzt"] == "<p>SIG</p>"


def test_handler_setzt_ohne_zusatz_keinen_kopf():
    p = _handler_lauf(_MIT_KOPF, konf=", zusatzkopf: 'X-Z'")
    assert "kopf" not in p and p["gesetzt"] == "<p>SIG</p>"


def test_handler_ohne_kopf_api_setzt_trotzdem_die_signatur():
    p = _handler_lauf(_VOLL, antwort="{html: '<p>SIG</p>', zusatz: ['banner']}", konf=", zusatzkopf: 'X-Z'")
    assert p["gesetzt"] == "<p>SIG</p>" and p["fertig"] == 1


def test_antwort_liefert_den_text_block_fuer_nur_text_entwuerfe(umgebung, monkeypatch):
    """Dieselbe Signatur als Text, für Entwürfe im Nur-Text-Format; ohne Textfassung kein Feld."""
    async def _user(email):
        return graph_client.UserData(mail=email)
    monkeypatch.setattr(graph_client, "get_user", _user)
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, t, extra=None: ("<p>SIG</p>", "Max Mustermann\nFirma AG"))
    status, body, _ = _abruf("Bearer " + _token())
    assert status == 200 and body["text"] == "Max Mustermann\nFirma AG"
    monkeypatch.setattr(signature_engine, "render", lambda u, t, extra=None: ("<p>SIG</p>", ""))
    assert "text" not in _abruf("Bearer " + _token())[1]


def test_handler_haelt_die_gesetzte_vorlage_als_kennung_im_kopf_fest():
    """Das Add-in „Senden & S/MIME“ liest sie beim Senden; im Kopf steht nur die Kennung."""
    p = _handler_lauf(_MIT_KOPF, antwort="{html: '<p>SIG</p>', vorlage: 'V', vorlage_kennung: 'abc1234567'}",
                      konf=", vorlagekopf: 'X-V'")
    assert p["kopf"] == {"X-V": "abc1234567"} and p["gesetzt"] == "<p>SIG</p>"


def test_handler_setzt_ohne_kennung_keinen_vorlagekopf():
    p = _handler_lauf(_MIT_KOPF, konf=", vorlagekopf: 'X-V'")
    assert "kopf" not in p and p["gesetzt"] == "<p>SIG</p>"
