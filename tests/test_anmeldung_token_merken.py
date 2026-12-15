"""Der Anmelde-Baustein holt das Token je Ereignis nur einmal (Kaltstart der Infoleiste).

Optionen, Zertifikatsabruf und Prüfung rufen `anmeldung()` nacheinander; jeder Aufruf wartete
einzeln auf MSAL. Jetzt teilen gleichzeitige Aufrufe eine Anfrage, spätere Aufrufe innerhalb
einer Minute nutzen das Ergebnis, Fehler werden nicht gemerkt.
"""
import json, pathlib, shutil, subprocess
import pytest

BAUSTEIN = pathlib.Path(__file__).resolve().parent.parent / "app/webui/static/addin_anmeldung.js"

HARNESS = r"""
var fall = JSON.parse(require('fs').readFileSync(0, 'utf8'));
var holen = 0, jetzt = 1000000;
Date.now = function () { return jetzt; };
globalThis.msal = { createNestablePublicClientApplication: function () {
  return Promise.resolve({ acquireTokenSilent: function () { holen++;
    if (fall.fehlerErst && holen === 1) return Promise.reject({ errorCode: 'boese' });
    return new Promise(function (ok) { setTimeout(function () { ok({ accessToken: 'T' + holen }); }, 5); }); } }); } };
(0, eval)(fall.baustein);
var weg = ExoAnmeldung.erstelle({ clientId: 'C', authority: 'A', scope: 'S', sitzung: '/s', identkopf: 'X-I' });
var erg = {};
function ende() { process.stdout.write(JSON.stringify(erg)); }
if (fall.art === 'gleichzeitig') {
  Promise.all([weg.anmeldung(), weg.anmeldung()]).then(function (w) { erg = { holen: holen, gleich: w[0] === w[1] || w[0].wert === w[1].wert }; ende(); });
} else if (fall.art === 'nacheinander') {
  weg.anmeldung().then(function () { jetzt += 30000; return weg.anmeldung(); })
    .then(function () { erg.holen30 = holen; jetzt += 31000; return weg.anmeldung(); })
    .then(function (a) { erg.holen61 = holen; erg.wert = a.wert; ende(); });
} else {
  weg.anmeldung().then(function () { erg.erstes = 'ok'; }, function () { erg.erstes = 'fehler'; })
    .then(function () { return weg.anmeldung(); })
    .then(function (a) { erg.zweites = a.wert; erg.holen = holen; ende(); }, function (e) { erg.zweites = 'fehler'; ende(); });
}
"""


def _lauf(**fall):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    fall["baustein"] = BAUSTEIN.read_text("utf-8")
    out = subprocess.run([node, "-e", HARNESS], input=json.dumps(fall), capture_output=True,
                         text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def test_gleichzeitige_aufrufe_teilen_eine_anfrage():
    p = _lauf(art="gleichzeitig")
    assert p["holen"] == 1 and p["gleich"]


def test_token_gilt_eine_minute_dann_wird_neu_geholt():
    p = _lauf(art="nacheinander")
    assert p["holen30"] == 1, "zweiter Aufruf nach 30 s holt das Token erneut"
    assert p["holen61"] == 2 and p["wert"] == "T2", "nach einer Minute wird frisch geholt"


def test_fehler_wird_nicht_gemerkt():
    p = _lauf(art="fehler", fehlerErst=True)
    assert p["erstes"] == "fehler" and p["zweites"] == "T2" and p["holen"] == 2
