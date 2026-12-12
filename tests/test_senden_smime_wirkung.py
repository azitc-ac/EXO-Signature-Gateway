"""S/MIME-Optionen im Senden-Add-in: was die Ereignis-Handler bewirken — und was nie.

Echter Handler-Quelltext in Node, Outlook und Gateway durch Attrappen ersetzt. Die Regel: Hinweise nur,
wenn die Optionen eingeschaltet sind; blockiert wird NUR beim Senden mit dem Knopf „Verschlüsseln“, bei
Empfängern ohne Zertifikat und ohne Portal — und selbst dann nur als SoftBlock. Alles andere gibt frei:
kein Fehler, keine Zeitüberschreitung, keine fehlende Anmeldung hält eine Mail auf.
"""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from webui.routen import addin_senden as asn

BASE = "https://sig.example"

HARNESS = r"""
var f = JSON.parse(require('fs').readFileSync(0, 'utf8'));
var p = { hinweise: {}, entfernt: [], fertig: [], abrufe: [] }, h = {};
var mail = function (liste) { return { getAsync: function (cb) { cb({ status: 'ok', value: liste.map(function (a) { return { emailAddress: a }; }) }); } }; };
globalThis.Office = { AsyncResultStatus: { Succeeded: 'ok' },
  MailboxEnums: { ItemNotificationMessageType: { InformationalMessage: 'i' } },
  actions: { associate: function (n, fn) { h[n] = fn; } },
  context: { requirements: { isSetSupported: function () { return true; } }, diagnostics: { platform: 'PC' },
    mailbox: { userProfile: { accountType: 'office365' }, item: {
      subject: { getAsync: function (cb) { cb({ status: 'ok', value: f.betreff || '' }); } },
      to: mail(f.empfaenger), cc: mail([]), bcc: mail([]),
      internetHeaders: { getAsync: function (k, cb) { cb({ status: 'ok', value: f.kopf ? { 'X-Exo-Smime': f.kopf } : {} }); },
                         setAsync: function (o, cb) { cb({ status: 'ok' }); } },
      notificationMessages: { replaceAsync: function (id, m) { p.hinweise[id] = m.message; },
                              removeAsync: function (id) { p.entfernt.push(id); } } } } } };
globalThis.EXO_SENDEN = { einstellung: 'https://x/e', kopf: 'X-Exo-Smime', clientId: 'c', scope: 's',
  optionen: 'https://x/o', zertifikate: 'https://x/z', smimeOpt: f.smimeOpt };
globalThis.fetch = function (url) {
  p.abrufe.push(String(url).split('?')[0]);
  if (f.haengt) return new Promise(function () {});
  var u = String(url);
  var rumpf = u.indexOf('https://x/o') === 0 ? f.optionen : u.indexOf('https://x/z') === 0 ? f.zert : { aktiv: false };
  if (f.fehler && u.indexOf('https://x/o') === 0) return Promise.resolve({ ok: false, json: function () { return Promise.resolve({}); } });
  return Promise.resolve({ ok: true, json: function () { return Promise.resolve(rumpf); } });
};
// Das ausgelieferte Skript setzt EXO_SENDEN und bringt MSAL mit — beides lebt im Gültigkeitsbereich des
// Skripts. Die Werte der Probe müssen deshalb IM Skript nachgesetzt werden (nicht von außen).
var nachsatz = ";Object.assign(EXO_SENDEN, " + JSON.stringify({ einstellung: 'https://x/e', clientId: 'c', scope: 's',
  optionen: 'https://x/o', zertifikate: 'https://x/z', smimeOpt: f.smimeOpt, laufzeit: '' }) + ");"
  + "var msal = " + (f.angemeldet ? "{ createNestablePublicClientApplication: function () { return Promise.resolve({ acquireTokenSilent: "
      + "function () { return Promise.resolve({ accessToken: 'tok' }); } }); } }"
      : "{ createNestablePublicClientApplication: function () { return Promise.reject(new Error('keine Anmeldung')); } }") + ";";
(0, eval)(f.quelltext + nachsatz);
var t0 = Date.now();
h[f.funktion]({ completed: function (a) { p.fertig.push(a === undefined ? null : a); p.ms = Date.now() - t0;
  setTimeout(function () { process.stdout.write(JSON.stringify(p)); process.exit(0); }, 30); } });
"""

AN = {"aktiv": True, "optionen": {"signieren": {"wert": True, "aenderbar": True},
                                  "zertifikatshinweis": {"wert": True, "aenderbar": True},
                                  "verschluesseln": {"wert": False, "aenderbar": False}}}
ZERT = {"status": {"a@extern.example": "da", "b@extern.example": "fehlt", "i@firma.example": "intern"},
        "portal": False, "trigger": "#enc"}


def _lauf(funktion, **kw):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    f = {"funktion": funktion, "smimeOpt": True, "angemeldet": True, "optionen": AN, "zert": ZERT,
         "empfaenger": ["a@extern.example", "b@extern.example", "i@firma.example"], "kopf": "", **kw,
         "quelltext": asn.laufzeit_quelltext(BASE)}
    out = subprocess.run([node, "-e", HARNESS], input=json.dumps(f), capture_output=True, text=True, timeout=20, check=True)
    return json.loads(out.stdout)


def test_neue_mail_nennt_die_signatur_nur_eingeschaltet():
    p = _lauf("smimeNeueMail")
    assert p["hinweise"]["exo-smime"] == "S/MIME: Diese Mail wird signiert gesendet" and p["fertig"] == [None]
    aus = _lauf("smimeNeueMail", smimeOpt=False)
    assert aus["hinweise"] == {} and not [x for x in aus["abrufe"] if x.endswith(("/o", "/z"))]   # ab Werk: kein Abruf der Optionen
    nein = _lauf("smimeNeueMail", optionen={**AN, "optionen": {**AN["optionen"], "signieren": {"wert": False, "aenderbar": True}}})
    assert nein["hinweise"] == {} and "exo-smime" in nein["entfernt"]
    admin_aus = _lauf("smimeNeueMail", optionen={**AN, "aktiv": False})
    assert admin_aus["hinweise"] == {}


def test_empfaenger_zeile_zaehlt_externe_ohne_zertifikat():
    p = _lauf("smimeEmpfaenger")
    assert p["hinweise"]["exo-zertifikate-smime"] == "Zertifikat: 1 von 2 Empfängern ohne"          # intern zählt nicht
    pt = _lauf("smimeEmpfaenger", zert={**ZERT, "portal": True}, betreff="Vertrag")
    assert "mit #enc geht die Mail über das Portal" in pt["hinweise"]["exo-zertifikate-smime"]
    aus = _lauf("smimeEmpfaenger", optionen={**AN, "optionen": {**AN["optionen"], "zertifikatshinweis": {"wert": False, "aenderbar": True}}})
    assert aus["hinweise"] == {} and not [a for a in aus["abrufe"] if a.endswith("/z")]        # kein Abruf, wenn aus
    nur_intern = _lauf("smimeEmpfaenger", zert={"status": {"i@firma.example": "intern"}, "portal": False, "trigger": "#enc"})
    assert nur_intern["hinweise"] == {}


def _sperre(p):
    return p["fertig"] and p["fertig"][0].get("allowEvent") is False


def test_senden_sperrt_nur_verschluesseln_ohne_zertifikat_und_ohne_portal():
    p = _lauf("beimSenden", kopf="verschluesseln")
    assert _sperre(p) and "b@extern.example" in p["fertig"][0]["errorMessage"] and len(p["fertig"][0]["errorMessage"]) <= 500
    assert [a for a in p["abrufe"] if a.endswith("/z")] == ["https://x/z"]                  # EIN gebündelter Abruf
    # jede andere Lage gibt frei
    freigabe = {"allowEvent": True}
    assert _lauf("beimSenden", kopf="verschluesseln", zert={**ZERT, "portal": True})["fertig"] == [freigabe]
    assert _lauf("beimSenden", kopf="signieren")["fertig"] == [freigabe]
    assert _lauf("beimSenden", kopf="")["fertig"] == [freigabe]
    alle_da = {**ZERT, "status": {"a@extern.example": "da", "b@extern.example": "da"}}
    assert _lauf("beimSenden", kopf="verschluesseln", zert=alle_da)["fertig"] == [freigabe]
    assert _lauf("beimSenden", kopf="verschluesseln", smimeOpt=False)["fertig"] == [freigabe]
    assert _lauf("beimSenden", kopf="verschluesseln", optionen={**AN, "aktiv": False})["fertig"] == [freigabe]


def test_senden_wird_nie_aufgehalten_wenn_die_pruefung_ausfaellt():
    """Nie angemeldet, Gateway antwortet mit Fehler, Gateway hängt: Freigabe — und rechtzeitig."""
    freigabe = {"allowEvent": True}
    for kw in ({"angemeldet": False}, {"fehler": True}):
        assert _lauf("beimSenden", kopf="verschluesseln", **kw)["fertig"] == [freigabe], kw
    p = _lauf("beimSenden", kopf="verschluesseln", haengt=True)
    assert p["fertig"] == [freigabe] and p["ms"] < 3500


@pytest.mark.parametrize("funktion", ["smimeNeueMail", "smimeEmpfaenger"])
def test_ereignisse_enden_rechtzeitig_auch_wenn_das_gateway_haengt_oder_niemand_angemeldet_ist(funktion):
    p = _lauf(funktion, haengt=True)
    assert p["fertig"] == [None] and p["ms"] < 3000
    q = _lauf(funktion, angemeldet=False)
    assert q["fertig"] == [None] and q["hinweise"] == {}


ZAEHLER_HARNESS = r"""
var f = JSON.parse(require('fs').readFileSync(0, 'utf8')), h = {}, posts = [];
globalThis.Office = { actions: { associate: function (n, fn) { h[n] = fn; } },
  context: { diagnostics: { platform: 'PC' }, requirements: { isSetSupported: function () { return true; } } } };
globalThis.fetch = function (url, o) { posts.push(JSON.parse(o.body).z); return Promise.resolve({ ok: true }); };
(0, eval)(f.quelltext + ";Object.assign(EXO_SENDEN, { zaehler: 'https://x/z', smimeOpt: false });");
var tut = { completed: function () {} };
h.smimeNeueMail(tut); h.smimeEmpfaenger(tut); h.smimeEmpfaenger(tut);
setTimeout(function () { process.stdout.write(JSON.stringify(posts)); process.exit(0); }, 2600);
"""


def test_zaehler_geht_auch_dann_nicht_verloren_wenn_die_laufzeit_vor_dem_abstand_endet():
    """Ereignisse innerhalb des 30-s-Abstands werden nach kurzer Frist nachgemeldet, nicht erst beim
    nächsten Ereignis."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    out = subprocess.run([node, "-e", ZAEHLER_HARNESS], input=json.dumps({"quelltext": asn.laufzeit_quelltext(BASE)}),
                         capture_output=True, text=True, timeout=20, check=True)
    posts = json.loads(out.stdout)
    assert posts == [{"neueMail": 1}, {"empfaenger": 2}]
