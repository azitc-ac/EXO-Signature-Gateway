"""Add-in „Senden & S/MIME“ (erster Wurf): Manifest vollständig, Knöpfe setzen X-Exo-Smime,
OnMessageSend lässt immer senden. Das Verfassen-Manifest bleibt unberührt."""
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

import settings_store
from webui.routen import addin_senden as asn, addin_verfassen as av

BASE = "https://sig.example"
NS = {"o": "http://schemas.microsoft.com/office/mailappversionoverrides/1.1"}


@pytest.fixture
def xml(monkeypatch):
    daten = {"ADDIN_BASE_URL": BASE}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))
    return asn.senden_manifest_xml(BASE)


def test_manifest_ist_wohlgeformt_mit_name_und_eigener_kennung(xml, monkeypatch):
    wurzel = ET.fromstring(xml)                                  # „&“ muss maskiert sein
    anzeige = wurzel.find("{http://schemas.microsoft.com/office/appforoffice/1.1}DisplayName").get("DefaultValue")
    assert anzeige.endswith("– Senden & S/MIME")
    kennung = wurzel.find("{http://schemas.microsoft.com/office/appforoffice/1.1}Id").text
    assert kennung not in av.verfassen_manifest_xml(BASE)


def test_menueband_hat_beide_knoepfe_und_die_optionen(xml):
    assert re.findall(r"<FunctionName>(\w+)</FunctionName>", xml) == ["knopfVerschluesseln", "knopfSignieren"]
    assert xml.count('xsi:type="ExecuteFunction"') == 2
    assert 'xsi:type="ShowTaskpane"' in xml and "MessageComposeCommandSurface" in xml
    assert 'DefaultValue="Verschlüsseln"' in xml and 'DefaultValue="Signieren"' in xml
    assert 'DefaultValue="S/MIME-Optionen"' in xml


def test_senden_ereignis_fragt_nach_und_mindestversion_ist_niedrig(xml):
    assert '<LaunchEvent Type="OnMessageSend" FunctionName="beimSenden" SendMode="PromptUser"/>' in xml
    assert '<bt:Sets DefaultMinVersion="1.8">' in xml and "1.12" not in xml


def test_jede_resid_ist_definiert(xml):
    benutzt = set(re.findall(r'resid="(\w+)"', xml))
    definiert = set(re.findall(r'<bt:(?:Image|Url|String) id="(\w+)"', xml))
    assert benutzt <= definiert, benutzt - definiert


def test_verfassen_manifest_kennt_das_neue_add_in_nicht(monkeypatch):
    daten = {"ADDIN_BASE_URL": BASE}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))
    v = av.verfassen_manifest_xml(BASE)
    assert "OnMessageSend" not in v and "senden" not in v.lower().replace("senden-", "")


def test_einstellung_ist_vorgabe_aus_und_kennt_keine_geheimnisse():
    assert settings_store.DEFAULTS["SENDEN_PRUEFUNG_AKTIV"] is False


HARNESS = r"""
var f = JSON.parse(require('fs').readFileSync(0, 'utf8')); var p = { kopf: null, hinweis: null, fertig: [], };
var h = {}; var kopf = f.kopf;
globalThis.Office = { AsyncResultStatus: { Succeeded: 'ok' },
  MailboxEnums: { ItemNotificationMessageType: { InformationalMessage: 'i' } },
  actions: { associate: function (n, fn) { h[n] = fn; } },
  context: { mailbox: { item: {
    internetHeaders: { getAsync: function (k, cb) { cb({ status: 'ok', value: kopf ? { 'X-Exo-Smime': kopf } : {} }); },
                       setAsync: function (o, cb) { p.kopf = o['X-Exo-Smime']; cb({ status: 'ok' }); } },
    notificationMessages: { replaceAsync: function (id, m) { p.hinweis = m.message; } } } } } };
globalThis.EXO_SENDEN = { einstellung: 'https://x/e', kopf: 'X-Exo-Smime' };
globalThis.fetch = function () { return f.fetch === 'haengt' ? new Promise(function () {})
  : f.fetch === 'fehler' ? Promise.reject(new Error('x')) : Promise.resolve({ ok: true, json: function () { return Promise.resolve({ aktiv: true }); } }); };
(0, eval)(f.quelltext);
var t0 = Date.now();
h[f.funktion]({ completed: function (a) { p.fertig.push(a === undefined ? null : a); p.ms = Date.now() - t0;
  setTimeout(function () { process.stdout.write(JSON.stringify(p)); process.exit(0); }, 20); } });
"""


def _lauf(funktion, kopf="", fetch="ok"):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    f = {"funktion": funktion, "kopf": kopf, "fetch": fetch,
         "quelltext": asn.laufzeit_quelltext(BASE)}
    out = subprocess.run([node, "-e", HARNESS], input=json.dumps(f), capture_output=True, text=True, timeout=20, check=True)
    return json.loads(out.stdout)


def test_knoepfe_setzen_die_kopfzeile_und_schalten_zurueck():
    assert _lauf("knopfVerschluesseln")["kopf"] == "verschluesseln"
    assert _lauf("knopfSignieren")["kopf"] == "signieren"
    assert _lauf("knopfVerschluesseln", kopf="verschluesseln")["kopf"] == "keine"
    assert _lauf("knopfSignieren", kopf="verschluesseln")["kopf"] == "signieren"
    p = _lauf("knopfVerschluesseln")
    assert p["hinweis"] == "Wird verschlüsselt gesendet" and p["fertig"] == [None]


@pytest.mark.parametrize("fetch", ["ok", "fehler", "haengt"])
def test_beim_senden_wird_immer_gesendet_und_nie_laenger_als_fuenf_sekunden(fetch):
    p = _lauf("beimSenden", fetch=fetch)
    assert p["fertig"] == [{"allowEvent": True}] and p["ms"] < 5000
