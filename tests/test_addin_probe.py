"""Diagnose-Add-in „Senden-Prüfung“ (OnMessageSend): eigenes Manifest, nur mit Umgebungsvariable.

Das reguläre Verfassen-Manifest darf KEIN OnMessageSend tragen: Ein statisches
Ereignis mit SendMode SoftBlock/Block hielte den Versand an, sobald Add-in oder
Gateway nicht erreichbar sind, und jede Manifest-Änderung verlangt bei allen
Installationen eine neue Bereitstellung.
"""
import asyncio
import json
import re
import xml.etree.ElementTree as ET

import pytest

import settings_store
from webui.routen import addin, addin_probe as ap, addin_verfassen as av


class _Req:
    def __init__(self, text=b""):
        self.headers = {}
        self._text = text
        self.url = type("U", (), {"scheme": "https", "netloc": "sig.example",
                                  "hostname": "sig.example"})()

    async def body(self):
        return self._text


@pytest.fixture
def umgebung(monkeypatch):
    daten = {"ADDIN_BASE_URL": "https://sig.example"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))
    ap._eingaenge.clear()
    return monkeypatch


def _an(umgebung):
    umgebung.setenv(ap.UMGEBUNGSVARIABLE, "1")


def test_ohne_umgebungsvariable_antworten_alle_adressen_mit_404(umgebung):
    umgebung.delenv(ap.UMGEBUNGSVARIABLE, raising=False)
    for aufruf in (ap.probe_manifest(_Req()), ap.probe_laufzeit_html(_Req()),
                   ap.probe_laufzeit_js(_Req()), ap.probe_ergebnis(_Req(b"{}"))):
        assert asyncio.run(aufruf).status_code == 404


def test_manifest_hat_onmessagesend_mit_promptuser_und_eigener_kennung(umgebung):
    _an(umgebung)
    xml = asyncio.run(ap.probe_manifest(_Req())).body.decode("utf-8")
    root = ET.fromstring(xml)
    ereignisse = [e for e in root.iter() if e.tag.endswith("}LaunchEvent")]
    assert [(e.get("Type"), e.get("SendMode"), e.get("FunctionName")) for e in ereignisse] \
        == [("OnMessageSend", "PromptUser", "beimSenden")]
    assert "SoftBlock" not in xml and 'SendMode="Block"' not in xml
    assert "Mobile" not in xml                       # kein OnMessageSend auf dem Handy
    assert 'DefaultMinVersion="1.12"' in xml
    assert ap.NAME in xml
    kennung = root.find("{http://schemas.microsoft.com/office/appforoffice/1.1}Id").text
    fremd = av.addin_id("sig.example")
    assert kennung == ap.probe_id("sig.example") != fremd


def test_verfassen_manifest_enthaelt_kein_onmessagesend(umgebung):
    umgebung.setenv(ap.UMGEBUNGSVARIABLE, "1")       # auch bei eingeschalteter Probe
    xml = av.verfassen_manifest_xml("https://sig.example")
    assert "OnMessageSend" not in xml and "SendMode" not in xml


def test_probe_hat_keinen_fassungsstand(umgebung):
    """Die Probe steht nicht in den gemerkten Manifest-Ständen und wird von
    `manifest_staende_auffrischen` nicht angefasst."""
    import inspect
    assert not any("PROBE" in s.upper() for s in addin.MANIFEST_STAENDE)
    assert "probe" not in inspect.getsource(addin.manifest_staende_auffrischen).lower()
    quelle = inspect.getsource(ap)
    assert "mit_fassung" not in quelle and "force_update" not in quelle


def test_laufzeit_ruft_alle_vier_wege_und_sendet_immer(umgebung):
    _an(umgebung)
    js = asyncio.run(ap.probe_laufzeit_js(_Req())).body.decode("utf-8")
    konf = json.loads(js.split("var EXO_PROBE = ", 1)[1].split(";\n", 1)[0])
    assert konf == {"api": "https://sig.example" + ap.ERGEBNIS_API}
    for aufruf in ("body.setAsync", "body.setSignatureAsync", "body.prependAsync",
                   "body.setSelectedDataAsync"):
        assert "item." + aufruf in js
    assert "appendOnSendAsync" not in js and "prependOnSendAsync" not in js
    assert "allowEvent: true" in js and "allowEvent: false" not in js
    assert re.search(r"Office\.actions\.associate\('beimSenden'", js)
    assert "\nimport " not in js and "\nexport " not in js        # Classic: keine Importe


def test_ergebnis_wird_protokolliert_und_gekuerzt(umgebung, caplog):
    _an(umgebung)
    daten = {"phase": "ende", "marke": "PROBE-1\n2",
             "client": {"host": "Outlook", "version": "16.0.1", "plattform": "PC",
                        "mailbox": {"1.12": True, "1.13": False}},
             "schritte": [{"weg": "SET", "ok": True, "zurueckgelesen": True},
                          {"weg": "SIG", "ok": False, "fehler": "X" * 500, "zurueckgelesen": None}],
             "dauer_ms": 812}
    with caplog.at_level("WARNING"):
        r = asyncio.run(ap.probe_ergebnis(_Req(json.dumps(daten).encode())))
    assert r.status_code == 204
    zeile = [m for m in caplog.messages if "Senden-Prüfung" in m]
    assert len(zeile) == 1
    z = zeile[0]
    assert "Outlook 16.0.1 (PC)" in z and "1.12=ja,1.13=nein" in z
    assert "SET: Aufruf=ok, zurückgelesen=True" in z and "SIG: Aufruf=FEHLER" in z
    assert "\n" not in z and "X" * 101 not in z


def test_unbrauchbarer_rumpf_und_grenze_je_stunde(umgebung, caplog):
    _an(umgebung)
    with caplog.at_level("WARNING"):
        assert asyncio.run(ap.probe_ergebnis(_Req(b"kein json"))).status_code == 204
        assert asyncio.run(ap.probe_ergebnis(_Req(b"[1]"))).status_code == 204
        for _ in range(ap.ERGEBNIS_JE_STUNDE + 5):
            asyncio.run(ap.probe_ergebnis(_Req(b'{"marke":"m"}')))
    assert len([m for m in caplog.messages if "Senden-Prüfung" in m]) == ap.ERGEBNIS_JE_STUNDE


# ── Handler gegen eine nachgebaute Office-Umgebung ───────────────────────────────

_NODE_RAHMEN = r"""
const vm = require('vm'), fs = require('fs');
const modus = process.argv[3];                 // 'ok' | 'sperrt' | 'haengt'
const format = process.argv[4] || 'html';      // 'html' | 'text'
const betreff = process.argv[5] || 'Hallo';
let text = format === 'text' ? 'Hallo' : '<p>Hallo</p><div id="exo-sig-s">ALT</div><div id="divRplyFwdMsg">Zitat</div>';
const aufrufe = [], coercions = [];
const gesendet = [];
const erlaubt = new Set();
const item = {subject: {getAsync: (cb) => cb({status: 'Succeeded', value: betreff})}, body: {
  getTypeAsync: (cb) => cb({status: 'Succeeded', value: format}),
  getAsync: (t, cb) => { coercions.push(t); cb({status: 'Succeeded', value: text}); },
  setAsync: (h, o, cb) => { aufrufe.push('setAsync'); coercions.push(o.coercionType); if (modus === 'sperrt') return cb({status: 'Failed', error: {code: 9020, message: 'GenericResponseError'}});
                            if (modus === 'haengt') return; text = h; cb({status: 'Succeeded'}); },
  setSignatureAsync: (h, o, cb) => { aufrufe.push('setSignatureAsync'); coercions.push(o.coercionType);
                                     text = text.replace(/<div id="exo-sig-s">ALT<\/div>/, '') + h; cb({status: 'Succeeded'}); },
  prependAsync: (h, o, cb) => { aufrufe.push('prependAsync'); coercions.push(o.coercionType); text = h + text; cb({status: 'Succeeded'}); },
  setSelectedDataAsync: (h, o, cb) => { aufrufe.push('setSelectedDataAsync'); coercions.push(o.coercionType); text += h; cb({status: 'Succeeded'}); },
}};
let handler = null, ergebnis = null;
const ctx = {
  console, setTimeout, clearTimeout, Promise, JSON, Date, String,
  EXO_PROBE: {api: 'https://x/api'},
  XMLHttpRequest: function () { this.open = () => {}; this.setRequestHeader = () => {};
    this.send = (b) => { gesendet.push(JSON.parse(b)); setTimeout(() => this.onloadend(), 1); }; },
  Office: {onReady: () => {}, actions: {associate: (n, f) => { handler = f; }},
    AsyncResultStatus: {Succeeded: 'Succeeded'}, CoercionType: {Html: 'html', Text: 'text'},
    context: {mailbox: {item}, diagnostics: {hostName: 'Outlook', hostVersion: '16.0', platform: 'PC'},
              requirements: {isSetSupported: (n, v) => v !== '1.15'}}},
};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx);
const t0 = Date.now();
handler({completed: (o) => { console.log(JSON.stringify({o, ms: Date.now() - t0, gesendet, text, aufrufe, coercions})); process.exit(0); }});
setTimeout(() => { console.log('KEIN completed'); process.exit(1); }, 9000);
"""


def _node(tmp_path, modus, format="html", betreff="Hallo"):
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node nicht installiert")
    rahmen = tmp_path / "rahmen.js"
    rahmen.write_text(_NODE_RAHMEN, encoding="utf-8")
    r = subprocess.run(["node", str(rahmen), str(ap.HANDLER_DATEI), modus, format, betreff],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout)


def test_handler_probiert_alle_wege_liest_zurueck_und_sendet(tmp_path):
    erg = _node(tmp_path, "ok")
    assert erg["o"] == {"allowEvent": True}
    ende = [g for g in erg["gesendet"] if g["phase"] == "ende"][0]
    assert [s["weg"] for s in ende["schritte"]] == ["SET", "SIG", "PREPEND", "SEL"]
    assert all(s["ok"] and s["zurueckgelesen"] for s in ende["schritte"])
    assert ende["client"]["host"] == "Outlook" and ende["client"]["mailbox"]["1.12"] is True
    assert any(g["phase"] == "start" for g in erg["gesendet"])


def test_handler_meldet_gesperrten_weg_und_sendet_trotzdem(tmp_path):
    erg = _node(tmp_path, "sperrt")
    assert erg["o"] == {"allowEvent": True}
    ende = [g for g in erg["gesendet"] if g["phase"] == "ende"][0]
    set_ = ende["schritte"][0]
    assert set_["ok"] is False and "9020" in set_["fehler"]
    assert [s["weg"] for s in ende["schritte"]] == ["SET", "SIG", "PREPEND", "SEL"]


def test_handler_haengender_aufruf_haelt_den_versand_nicht_auf(tmp_path):
    erg = _node(tmp_path, "haengt")
    assert erg["o"] == {"allowEvent": True}
    assert erg["ms"] < 5000                           # unter der Stillgrenze von Outlook
    ende = [g for g in erg["gesendet"] if g["phase"] == "ende"][0]
    assert ende["schritte"][0]["fehler"] == "Zeitüberschreitung"


def test_nur_text_entwurf_bekommt_text_coercion_und_typ_im_ergebnis(tmp_path):
    erg = _node(tmp_path, "ok", format="text")
    ende = [g for g in erg["gesendet"] if g["phase"] == "ende"][0]
    assert ende["typ"] == "text" and ende["modus"] == "alle"
    assert [s["weg"] for s in ende["schritte"]] == ["SET", "SIG", "PREPEND", "SEL"]
    assert set(erg["coercions"]) == {"text"}              # nie Html bei einem Text-Entwurf
    assert "<p>" not in erg["text"]                        # Markierungen ohne HTML


def test_html_entwurf_bleibt_bei_html_coercion(tmp_path):
    erg = _node(tmp_path, "ok")
    assert set(erg["coercions"]) == {"html"}
    ende = [g for g in erg["gesendet"] if g["phase"] == "ende"][0]
    assert ende["typ"] == "html" and ende["modus"] == "alle"


@pytest.mark.parametrize("betreff", ["RE: Angebot nur-sig", "NUR-SIG test"])
def test_nur_sig_macht_genau_einen_schreibaufruf_mit_befund(tmp_path, betreff):
    erg = _node(tmp_path, "ok", betreff=betreff)
    assert erg["aufrufe"] == ["setSignatureAsync"]         # kein SET/PREPEND/SEL
    ende = [g for g in erg["gesendet"] if g["phase"] == "ende"][0]
    assert ende["modus"] == "nur-sig" and [s["weg"] for s in ende["schritte"]] == ["SIG"]
    s = ende["schritte"][0]
    assert s["vorher"]["exoId"] == 1 and s["danach"]["exoId"] == 0     # Block ersetzt
    assert s["danach"]["markePos"] >= 0 and s["zurueckgelesen"] is True
    assert s["vorher"]["zitatPos"] >= 0


def test_befund_steht_in_der_protokollzeile(umgebung):
    daten = {"phase": "ende", "marke": "PROBE-1", "typ": "html", "modus": "nur-sig",
             "client": {"host": "Outlook", "version": "16", "plattform": "PC", "mailbox": {}},
             "schritte": [{"weg": "SIG", "ok": True, "zurueckgelesen": True,
                           "vorher": {"laenge": 900, "exoId": 1}, "danach": {"laenge": 700, "exoId": 0, "markePos": 650}}]}
    z = ap.zeile(daten)
    assert "Format html, Betriebsart nur-sig" in z and "vorher[laenge=900 exoId=1]" in z
    assert "danach[laenge=700 exoId=0 markePos=650]" in z
