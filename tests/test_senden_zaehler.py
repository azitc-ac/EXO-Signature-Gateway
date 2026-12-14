"""Senden-Add-in: Ereigniszähler gehen beim vorzeitigen Ende der Laufzeit nicht verloren; die Infoleiste meldet
ihre Teilzeiten, wenn sie spät erscheint; der unangemeldete Zähler-Endpunkt hat eine Grenze je Quelle.

Echter Skripttext in Node mit VIRTUELLER Uhr (Date.now und setTimeout): Eine Ereignislaufzeit endet zu einem
festen Zeitpunkt, alles, was danach geschehen sollte, geschieht nicht mehr.

Mengengerüst des Zählers: 1000 Nutzer × ~20 Verfassen am Tag × ~5 Ereignisse ≈ 100.000 Meldungen am Tag, im
Mittel ≈ 1,2 je Sekunde; je Laufzeit höchstens eine Meldung je Sekunde.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time

import pytest

from webui.routen import addin_senden as asn

BASE = "https://sig.example"

HARNESS = r"""
var f = JSON.parse(require('fs').readFileSync(0, 'utf8'));
var jetzt = 1000000, timer = [], start0 = 1000000, posts = [], diag = [], h = {};
var echtesSetTimeout = setTimeout;
Date.now = function () { return jetzt; };
globalThis.setTimeout = function (fn, ms) { timer.push({ t: jetzt + (ms || 0), fn: fn }); return timer.length; };
globalThis.clearTimeout = function () {};
var leer = { getAsync: function (cb) { cb({ status: 'ok', value: [] }); } };
globalThis.Office = { AsyncResultStatus: { Succeeded: 'ok' }, MailboxEnums: { ItemNotificationMessageType: { InformationalMessage: 'i' } },
  actions: { associate: function (n, fn) { h[n] = fn; } },
  context: { requirements: { isSetSupported: function () { return true; } }, diagnostics: { platform: 'PC' },
    mailbox: { userProfile: { accountType: 'office365', emailAddress: 'a@firma.example' }, item: {
      subject: { getAsync: function (cb) { cb({ status: 'ok', value: '' }); } }, to: leer, cc: leer, bcc: leer,
      getComposeTypeAsync: function (cb) { cb({ status: 'ok', value: { composeType: 'newMail' } }); },
      sessionData: { getAsync: function (k, cb) { cb({ status: 'ok', value: '' }); }, setAsync: function (k, v, cb) { cb({ status: 'ok' }); } },
      internetHeaders: { getAsync: function (k, cb) { cb({ status: 'ok', value: {} }); }, setAsync: function (o, cb) { cb({ status: 'ok' }); } },
      notificationMessages: { replaceAsync: function () {}, removeAsync: function () {} } } } } };
globalThis.EXO_SENDEN = { einstellung: 'https://x/e', kopf: 'X-Exo-Smime', clientId: 'c', scope: 's',
  optionen: 'https://x/o', zertifikate: 'https://x/z', smimeOpt: f.smimeOpt };
globalThis.fetch = function (url, o) {
  url = String(url);
  if (url.indexOf('https://x/zaehler') === 0) { posts.push({ t: jetzt - start0, z: JSON.parse(o.body).z }); return Promise.resolve({ ok: true }); }
  if (url.indexOf('https://x/meldung') === 0) { diag.push(JSON.parse(o.body).text); return Promise.resolve({ ok: true }); }
  var rumpf = url.indexOf('https://x/o') === 0 ? f.optionen : url.indexOf('https://x/z') === 0 ? f.zert : {};
  return Promise.resolve({ ok: true, json: function () { return Promise.resolve(rumpf); } });
};
var nachsatz = ";Object.assign(EXO_SENDEN, " + JSON.stringify({ einstellung: 'https://x/e', clientId: 'c', scope: 's', zaehler: 'https://x/zaehler', meldung: 'https://x/meldung',
  optionen: 'https://x/o', zertifikate: 'https://x/z', smimeOpt: !!f.smimeOpt, laufzeit: '' }) + ");"
  + "var msal = { createNestablePublicClientApplication: function () { return Promise.resolve({ acquireTokenSilent: function () {"
  + " return new Promise(function (ok) { setTimeout(function () { ok({ accessToken: 'tok' }); }, " + (f.anmeldungMs || 0) + "); }); } }); } };";
(0, eval)(f.quelltext + nachsatz);
function mikro() { return new Promise(function (r) { echtesSetTimeout(r, 0); }); }
async function bis(ende) {
  await mikro();
  for (;;) {
    var due = timer.filter(function (x) { return x.t <= ende; }).sort(function (a, b) { return a.t - b.t; })[0];
    if (!due) break;
    timer.splice(timer.indexOf(due), 1); jetzt = Math.max(jetzt, due.t); due.fn(); await mikro();
  }
  jetzt = ende; await mikro();
}
(async function () {
  for (var i = 0; i < f.ablauf.length; i++) {
    var s = f.ablauf[i];
    await bis(start0 + s.t);
    h[s.handler]({ completed: function () {} });
    await mikro();
  }
  await bis(start0 + f.ende);           // so lange lebt die Laufzeit; danach geschieht nichts mehr
  process.stdout.write(JSON.stringify({ posts: posts, diag: diag }));
  process.exit(0);
})();
"""

AN = {"aktiv": True, "optionen": {"signieren": {"wert": True, "aenderbar": True},
                                  "zertifikatshinweis": {"wert": True, "aenderbar": True},
                                  "verschluesseln": {"wert": False, "aenderbar": False}}}


def _lauf(ablauf, ende, **kw):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    f = {"ablauf": ablauf, "ende": ende, "optionen": AN, "zert": {"status": {}, "portal": False, "trigger": "#enc"},
         "quelltext": asn.laufzeit_quelltext(BASE), **kw}
    out = subprocess.run([node, "-e", HARNESS], input=json.dumps(f), capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def _summe(posts):
    s = {}
    for p in posts:
        for k, v in p["z"].items():
            s[k] = s.get(k, 0) + v
    return s


def test_zaehler_gehen_beim_vorzeitigen_ende_der_laufzeit_nicht_verloren():
    """Neue Mail, dann zwei Empfängeränderungen innerhalb der ersten Sekunde; die Laufzeit endet nach 1,5 s.
    Nichts davon darf fehlen — ein Zähler, der länger im Speicher bliebe, ginge mit der Laufzeit verloren."""
    r = _lauf([{"t": 0, "handler": "smimeNeueMail"}, {"t": 100, "handler": "smimeEmpfaenger"},
               {"t": 300, "handler": "smimeEmpfaenger"}], ende=1500)
    assert _summe(r["posts"]) == {"neueMail": 1, "empfaenger": 2}, r["posts"]


def test_zaehler_meldet_hoechstens_einmal_je_sekunde():
    """Mengengerüst: ein Dauerfeuer von Ereignissen ergibt je Laufzeit höchstens eine Meldung je Sekunde."""
    ablauf = [{"t": 50 * i, "handler": "smimeEmpfaenger"} for i in range(40)]      # 40 Ereignisse in 2 s
    r = _lauf(ablauf, ende=4000)
    assert _summe(r["posts"]) == {"empfaenger": 40}
    zeiten = [p["t"] for p in r["posts"]]
    assert all(b - a >= 1000 for a, b in zip(zeiten, zeiten[1:])), zeiten
    assert len(zeiten) <= 3


def test_langsame_leiste_meldet_ihre_teilzeiten():
    """Die Anmeldung dauert 1,5 s: eine Zeile mit allen Teilzeiten geht ins Protokoll."""
    r = _lauf([{"t": 0, "handler": "smimeNeueMail"}], ende=6000, smimeOpt=True, anmeldungMs=1500)
    zeilen = [d for d in r["diag"] if d.startswith("Leiste nach")]
    assert len(zeilen) == 1, r["diag"]
    assert "Anmeldung 1500 ms" in zeilen[0] and "Optionen 1500 ms" in zeilen[0] and "Zertifikate" in zeilen[0], zeilen


def test_schnelle_leiste_meldet_nichts():
    r = _lauf([{"t": 0, "handler": "smimeNeueMail"}], ende=6000, smimeOpt=True, anmeldungMs=0)
    assert [d for d in r["diag"] if d.startswith("Leiste nach")] == []


# ── Obergrenze des unangemeldeten Endpunkts ────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from webui import app as app_modul
    return TestClient(app_modul.app)


def test_zaehlerendpunkt_begrenzt_je_quelle(client):
    """Eine Quelladresse darf den Zähler nicht fluten, auch wenn das ganze Gateway noch weit unter seiner Grenze liegt."""
    aus = asn
    minute = int(time.time() // 60)
    aus._zaehler_minute.update(minute=minute, n=0, quellen={"testclient": aus.ZAEHLER_JE_QUELLE_MINUTE - 1})
    assert client.post(aus.ZAEHLER_API, json={"z": {"neueMail": 1}}).status_code == 204
    assert client.post(aus.ZAEHLER_API, json={"z": {"neueMail": 1}}).status_code == 429
    aus._zaehler_minute.update(minute=0, n=0, quellen={})


def test_grenzen_des_zaehlerendpunkts_passen_zum_mengengeruest():
    """Gesamtgrenze über der erwarteten Spitze (~15 je Sekunde), Quellgrenze unter der Gesamtgrenze."""
    assert asn.ZAEHLER_JE_MINUTE >= 15 * 60 * 2
    assert 0 < asn.ZAEHLER_JE_QUELLE_MINUTE < asn.ZAEHLER_JE_MINUTE
