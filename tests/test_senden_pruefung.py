"""Schlussprüfung beim Senden (Add-in „Senden & S/MIME“, Schalter SENDEN_PRUEFUNG_AKTIV).

Der Handler tauscht die Signatur nur, wenn

* der Schalter an ist,
* es eine neue Mail im HTML-Format ist (keine Antwort, keine Weiterleitung, kein Nur-Text),
* das Verfassen-Add-in eine Vorlagen-Kennung im Kopf hinterlassen hat und
* die Route inzwischen eine ANDERE Kennung nennt,

und er tauscht EINMAL. In jedem Fall wird gesendet (`allowEvent: true`), spätestens nach der
Zeitgrenze; nach der Grenze schreibt er nichts mehr. Kein Outlook nötig: Office.js und fetch
sind Doubles, MSAL liefert ein festes Token.
"""
import json
import shutil
import subprocess

import pytest

import addin_block
import settings_store
import sig_thread
from webui.routen import addin_senden as asn

BASE = "https://sig.example"

HARNESS = r"""
var f = JSON.parse(require('fs').readFileSync(0, 'utf8'));
var p = { sigGesetzt: [], kopfGesetzt: [], abrufe: [], hinweis: null, fertig: [], ms: null, gespeichert: null };
var h = {};
var K = f.vorlagekopf;
function ok(v) { return { status: 'ok', value: v }; }
globalThis.Office = { AsyncResultStatus: { Succeeded: 'ok' }, CoercionType: { Html: 'html', Text: 'text' },
  MailboxEnums: { ItemNotificationMessageType: { InformationalMessage: 'i' } },
  actions: { associate: function (n, fn) { h[n] = fn; } },
  context: { diagnostics: { platform: 'PC' }, mailbox: { item: {
    getComposeTypeAsync: function (cb) { cb(ok({ composeType: f.art })); },
    body: { getTypeAsync: function (cb) { cb(ok(f.typ)); },
            getAsync: function (t, cb) { cb(ok('<p>ALT</p>')); },
            setSignatureAsync: function (html, o, cb) { p.sigGesetzt.push(html); cb(ok(null)); } },
    internetHeaders: {
      getAsync: function (k, cb) { var v = {}; if (f.kennung) { v[K] = f.kennung; v['X-Exo-Sig-Zusatz'] = 'keine; stand=s1; block=' + f.abdruck; } cb(ok(v)); },
      setAsync: function (o, cb) { p.kopfGesetzt.push(o[K]); cb(ok(null)); } },
    from: { getAsync: function (cb) { cb(ok({ emailAddress: 'max@firma.example' })); } },
    to: { getAsync: function (cb) { cb(ok([{ emailAddress: 'a@extern.example' }])); } },
    cc: { getAsync: function (cb) { cb(ok([])); } }, bcc: { getAsync: function (cb) { cb(ok([])); } },
    notificationMessages: { replaceAsync: function (id, m) { p.hinweis = m.message; } } } } } };
if (f.speicher !== undefined) globalThis.window = { localStorage: {
  getItem: function () { return f.speicher; }, setItem: function (k, v) { p.gespeichert = v; } } };
globalThis.fetch = function (url, o) {
  if (url.indexOf('/einstellung') >= 0) return Promise.resolve({ ok: true, json: function () { return Promise.resolve({ aktiv: f.aktiv }); } });
  p.abrufe.push({ url: url, auth: o && o.headers && o.headers.Authorization });
  if (f.route === 'haengt') return new Promise(function () {});
  if (f.route === 'fehler') return Promise.reject(new Error('x'));
  if (f.route === 'spaet') return new Promise(function (r) { setTimeout(function () {
    r({ ok: true, json: function () { return Promise.resolve(f.antwort); } }); }, 4700); });
  if (f.route === '500') return Promise.resolve({ ok: false, status: 500 });
  return Promise.resolve({ ok: true, json: function () { return Promise.resolve(f.antwort); } });
};
(0, eval)(f.quelltext);
globalThis.msal = { createNestablePublicClientApplication: function () {
  if (f.token === 'fehlt') return Promise.reject(new Error('kein NAA'));
  return Promise.resolve({ acquireTokenSilent: function () { return Promise.resolve({ accessToken: 'T0K' }); } }); } };
var t0 = Date.now();
h[f.handler || 'beimSenden']({ completed: function (a) { p.fertig.push(a === undefined ? null : a); p.ms = Date.now() - t0;
  setTimeout(function () { process.stdout.write(JSON.stringify(p)); process.exit(0); }, f.nachlauf || 30); } });
"""


@pytest.fixture(autouse=True)
def _einstellungen(monkeypatch):
    daten = {"BOOTSTRAP_CLIENT_ID": "CID", "TENANT_ID": "TID", "ADDIN_BASE_URL": BASE}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))


def _lauf(**kw):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    f = {"art": "newMail", "typ": "html", "kennung": "alt1234567", "aktiv": True, "route": "ok", "token": "ok",
         "antwort": {"html": "<p>NEU</p>", "vorlage": "Neu", "vorlage_kennung": "neu1234567"},
         "abdruck": addin_block.abdruck("<p>ALT</p>"), "vorlagekopf": sig_thread.VORLAGE_KOPF, "quelltext": asn.laufzeit_quelltext(BASE)}
    f.update(kw)
    out = subprocess.run([node, "-e", HARNESS], input=json.dumps(f), capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def test_abweichende_kennung_tauscht_die_signatur_einmal_und_sendet():
    p = _lauf()
    assert p["sigGesetzt"] == ["<p>NEU</p>"]
    assert p["kopfGesetzt"] == ["neu1234567"]
    assert p["fertig"] == [{"allowEvent": True}]
    pruef = [a for a in p["abrufe"] if "anlass=senden" in a["url"]]
    assert len(pruef) == 1
    url = pruef[0]["url"]
    assert "von=max%40firma.example" in url and "empfaenger=a%40extern.example" in url
    assert pruef[0]["auth"] == "Bearer T0K"


def test_gleiche_kennung_aendert_nichts():
    p = _lauf(kennung="neu1234567")
    assert p["sigGesetzt"] == [] and p["kopfGesetzt"] == [] and p["fertig"] == [{"allowEvent": True}]


@pytest.mark.parametrize("fall", [
    {"kennung": ""},                       # Verfassen-Add-in hat nichts gesetzt (Handy, Client ohne Ereignis)
    {"art": "reply"}, {"art": "forward"},  # dort entscheidet die Konversation
    {"typ": "text"},                       # Nur-Text: kein HTML setzbar
    {"aktiv": False},                      # Schalter aus
    {"antwort": {"html": "", "vorlage": "", "vorlage_kennung": ""}},   # Route: nichts einzufügen
    {"antwort": {"html": "<p>x</p>", "vorlage": "x", "vorlage_kennung": ""}},
])
def test_ohne_bekannte_abweichung_wird_nichts_geschrieben(fall):
    p = _lauf(**fall)
    assert p["sigGesetzt"] == [] and p["kopfGesetzt"] == []
    assert p["fertig"] == [{"allowEvent": True}]


@pytest.mark.parametrize("fall", [{"route": "500"}, {"route": "fehler"}, {"token": "fehlt"}])
def test_fehler_unterwegs_schreibt_nichts_und_sendet(fall):
    p = _lauf(**fall)
    assert p["sigGesetzt"] == [] and p["fertig"] == [{"allowEvent": True}]


def test_ohne_token_wird_die_route_nicht_gerufen():
    p = _lauf(token="fehlt")
    assert p["abrufe"] == []


def test_fassung_wird_mit_client_und_js_gemeldet():
    """Das Gateway sieht so, ob und wann Outlook das Add-in ausführt."""
    p = _lauf(aktiv=False)
    meld = [a for a in p["abrufe"] if "/api/addin/senden/laufzeit" in a["url"]]
    assert len(meld) == 1, p["abrufe"]
    assert "client=PC" in meld[0]["url"] and f"js={asn.config_version()}" in meld[0]["url"]
    assert meld[0]["auth"] == "Bearer T0K"
    assert p["fertig"] == [{"allowEvent": True}]


def test_fassung_wird_einmal_je_tag_gemeldet():
    from datetime import date
    d = date.today()
    heute = f"{d.year}-{d.month}-{d.day}"           # Ortszeit, ungepolstert wie im Skript
    # schon gemeldet (gleicher Tag, gleiche Fassung, gleicher Client): kein Abruf
    p = _lauf(aktiv=False, speicher=f"{heute}|{asn.config_version()}|PC")
    assert not [a for a in p["abrufe"] if "/api/addin/senden/laufzeit" in a["url"]]
    # gestern gemeldet: wieder melden, und merken
    p = _lauf(aktiv=False, speicher="2000-01-01|x|PC")
    assert [a for a in p["abrufe"] if "/api/addin/senden/laufzeit" in a["url"]]
    assert p["gespeichert"] == f"{heute}|{asn.config_version()}|PC"


@pytest.mark.parametrize("fall", [{"route": "500"}, {"route": "fehler"}, {"route": "haengt"}])
def test_meldung_der_fassung_haelt_das_senden_nicht_auf(fall):
    p = _lauf(aktiv=False, **fall)
    assert p["fertig"] == [{"allowEvent": True}] and p["ms"] < 3500


def test_haengende_route_sendet_vor_fuenf_sekunden():
    p = _lauf(route="haengt")
    assert p["fertig"] == [{"allowEvent": True}] and p["ms"] < 5000 and p["sigGesetzt"] == []


def test_nach_der_zeitgrenze_schreibt_der_handler_nichts_mehr():
    """Antwort der Route kommt nach 4,7 s, die Grenze liegt bei 4,5 s: gesendet wird ohne Tausch."""
    p = _lauf(route="spaet", nachlauf=600)
    assert p["fertig"] == [{"allowEvent": True}] and p["ms"] < 5000
    assert p["sigGesetzt"] == [] and p["kopfGesetzt"] == []


def test_kopf_traegt_nur_eine_neutrale_kennung():
    k = sig_thread.vorlage_kennung("Klassisch_Logo")
    assert len(k) == 10 and all(z in "0123456789abcdef" for z in k)
    assert "Klassisch" not in k and sig_thread.vorlage_kennung("") == ""
    assert sig_thread.vorlage_kennung("A") != sig_thread.vorlage_kennung("B")


@pytest.mark.parametrize("knopf", ["knopfVerschluesseln", "knopfSignieren"])
def test_auch_ein_knopfdruck_meldet_die_fassung(knopf):
    """Wer nur klickt und nie sendet, bleibt sonst ungemessen."""
    p = _lauf(handler=knopf, aktiv=False)
    meld = [a for a in p["abrufe"] if "/api/addin/senden/laufzeit" in a["url"]]
    assert len(meld) == 1 and "client=PC" in meld[0]["url"], p["abrufe"]
    assert p["fertig"] == [None]                # der Knopf beendet ohne Argument, wie bisher


@pytest.mark.parametrize("knopf", ["knopfVerschluesseln", "knopfSignieren"])
@pytest.mark.parametrize("route", ["500", "fehler", "haengt"])
def test_meldung_haelt_den_knopf_nicht_auf(knopf, route):
    p = _lauf(handler=knopf, route=route)
    assert p["fertig"] == [None] and p["ms"] < 3500
