"""Senden-Add-in: Ein Knopfdruck endet in JEDEM Pfad mit event.completed(), und die Handler sind
registriert, auch wenn beim Laden etwas wirft.

Der Handler-Quelltext läuft in einer Node-Sandbox mit nachgebauten Office-Schnittstellen; Zeitgrenzen
werden dort auf ein Hundertstel verkürzt. Ohne Node übersprungen."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "app" / "webui" / "static"

SKRIPT = r"""
const fs = require('fs'), vm = require('vm');
const fall = process.argv[2], dir = process.argv[3];
const anmeldung = fs.readFileSync(dir + '/addin_anmeldung.js', 'utf8');
const handler = fs.readFileSync(dir + '/senden_ereignis.js', 'utf8');
const beobachtet = { completed: 0, associate: [], meldungen: [], ladefehler: null };
const nie = new Promise(function () {});
const ctx = {
  console, Promise, JSON, String, Date, Object, Array, encodeURIComponent,
  setTimeout: function (f, ms) { return setTimeout(f, (ms === undefined ? 0 : ms) / 100); },
  clearTimeout,
  fetch: function (url, o) { beobachtet.meldungen.push(JSON.parse(o.body)); return Promise.resolve({ ok: true }); },
  window: { localStorage: { getItem: function () { return null; }, setItem: function () {},
                            addEventListener: function () {} }, addEventListener: function () {} },
};
const hangend = { getAsync: function () {}, setAsync: function () {} };      // Rückruf kommt nie
ctx.Office = {
  AsyncResultStatus: { Succeeded: 'succeeded' },
  MailboxEnums: { ItemNotificationMessageType: { InformationalMessage: 'x' } },
  context: {
    requirements: { isSetSupported: function () { return true; } },
    diagnostics: { platform: 'PC' },
    mailbox: { userProfile: { accountType: 'enterprise', emailAddress: 'max@firma.example' },
               getUserIdentityTokenAsync: function () {},                      // Rückruf kommt nie
               item: { internetHeaders: hangend, notificationMessages: { replaceAsync: function () {} } } },
  },
  actions: { associate: function (n, f) { beobachtet.associate.push(n); ctx['h_' + n] = f; } },
  onReady: function () {},
};
if (fall === 'token_nie') {
  ctx.msal = { createNestablePublicClientApplication: function () { return nie; } };
} else if (fall === 'msal_wirft') {
  ctx.msal = { createNestablePublicClientApplication: function () { throw new Error('crypto_nonexistent'); } };
}
ctx.EXO_SENDEN = { kopf: 'X-Exo-Smime', identkopf: 'X-Id', clientId: 'c', authority: 'a', scope: 's',
                   meldung: 'https://gw.example/m', laufzeit: 'https://gw.example/l', fassung: 't',
                   einstellung: 'https://gw.example/e', api: 'https://gw.example/a', vorlagekopf: 'X-V' };
vm.createContext(ctx);
try {
  if (fall !== 'ohne_anmeldung') vm.runInContext(anmeldung, ctx);
  vm.runInContext(handler, ctx);
} catch (e) { beobachtet.ladefehler = String(e); }
const ereignis = { completed: function () { beobachtet.completed++; } };
try { ctx.h_knopfSignieren(ereignis); } catch (e) { beobachtet.wurf = String(e); }
setTimeout(function () { console.log(JSON.stringify(beobachtet)); process.exit(0); }, 120);
"""


def _lauf(fall, tmp_path):
    skript = tmp_path / "lauf.js"
    skript.write_text(SKRIPT, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(skript), fall, str(STATIC)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.fixture(autouse=True)
def _node():
    if not shutil.which("node"):
        pytest.skip("node nicht installiert")


@pytest.mark.parametrize("fall", ["token_nie", "msal_wirft", "ohne_msal"])
def test_knopf_endet_mit_completed_trotz_haengender_anmeldung(fall, tmp_path):
    b = _lauf(fall, tmp_path)
    assert "knopfSignieren" in b["associate"] and "knopfVerschluesseln" in b["associate"]
    assert "wurf" not in b, b.get("wurf")
    assert b["completed"] == 1, b


def test_handler_sind_registriert_auch_wenn_das_laden_wirft(tmp_path):
    b = _lauf("ohne_anmeldung", tmp_path)       # ExoAnmeldung fehlt: das Laden wirft
    assert b["ladefehler"], "Voraussetzung des Falls: das Laden muss werfen"
    assert set(b["associate"]) == {"knopfVerschluesseln", "knopfSignieren", "beimSenden", "smimeNeueMail",
                                    "smimeEmpfaenger", "smimeAbsender", "smimeInfoleiste"}
    assert b["completed"] == 1, b


def test_haenger_wird_ans_gateway_gemeldet(tmp_path):
    b = _lauf("token_nie", tmp_path)
    assert any(m["quelle"] == "senden" and "Zeitgrenze" in m["text"] for m in b["meldungen"]), b["meldungen"]
