"""Das Verfassen-Add-in gibt vor dem Abruf auf: Es meldet es, der Server zählt es.

* Zeitgrenze: hängt die Anmeldung, kommt nach der Grenze eine Meldung mit dem
  letzten erreichten Schritt, `event.completed()` läuft, und ein verspätet
  eintreffender Abruf setzt nichts mehr (Node, echtes Skript).
* Stille Wege (API fehlt, keine Art des Entwurfs): einmal je Laufzeit gemeldet,
  ohne Token.
* Server: nur bekannte Postfächer zählen, erfolgreicher Abruf löscht den
  Eintrag, Bestand ist begrenzt, Seite zeigt Zähler.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

import addin_abbruch as ab
from webui.routen import addin_verfassen as av

HARNESS = r"""
var fall = JSON.parse(require('fs').readFileSync(0, 'utf8'));
var p = { meldungen: [], gesetzt: 0, fertig: 0, abrufe: 0 };
function ok(cb, v) { cb({ status: 'succeeded', value: v }); }
var handler = {};
var item = {
  getComposeTypeAsync: fall.ohneTyp ? function (cb) { ok(cb, null); } : function (cb) { ok(cb, { composeType: 'newMail' }); },
  disableClientSignatureAsync: function (cb) { ok(cb); },
  body: { getTypeAsync: function (cb) { ok(cb, 'html'); },
          setSignatureAsync: function (h, o, cb) { p.gesetzt++; ok(cb); } },
  from: { getAsync: function (cb) { ok(cb, { emailAddress: 'max.mustermann@firma.at' }); } },
  to: { getAsync: function (cb) { ok(cb, []); } }, cc: { getAsync: function (cb) { ok(cb, []); } },
  bcc: { getAsync: function (cb) { ok(cb, []); } },
  notificationMessages: { replaceAsync: function () {} }
};
if (fall.ohneApi) delete item.getComposeTypeAsync;
globalThis.Office = {
  AsyncResultStatus: { Succeeded: 'succeeded' }, CoercionType: { Html: 'html', Text: 'text' },
  MailboxEnums: { ItemNotificationMessageType: { InformationalMessage: 'info' } },
  actions: { associate: function (n, f) { handler[n] = f; } },
  context: { diagnostics: { platform: 'PC' },
    requirements: { isSetSupported: function () { return true; } },
    mailbox: { userProfile: { accountType: 'office365', emailAddress: 'max.mustermann@firma.at' }, item: item } }
};
var spaeter = null;
globalThis.msal = { createNestablePublicClientApplication: function () {
  return Promise.resolve({ acquireTokenSilent: function () {
    if (fall.haengt) return new Promise(function (res) { spaeter = function () { res({ accessToken: 'T' }); }; });
    return Promise.resolve({ accessToken: 'T' }); } });
} };
globalThis.EXO_VERFASSEN = { api: 'https://g/api', meldung: 'https://g/meldung', identkopf: 'X-I',
  clientId: 'C', authority: 'A', scope: 'S', kettenkopf: 'X-K', fassung: '1', grenze_ms: fall.grenze };
globalThis.fetch = function (url, opt) {
  if (url.indexOf('meldung') >= 0) { p.meldungen.push({ kopf: (opt && opt.headers) || {}, body: JSON.parse(opt.body) });
    return Promise.resolve({ ok: true, status: 204 }); }
  p.abrufe++;
  return Promise.resolve({ ok: true, status: 200, json: function () { return Promise.resolve({ html: '<p>S</p>', vorlage: 'V' }); } });
};
(0, eval)(fall.quelltext);
function fertig() { p.fertig++; }
handler.beimVerfassen({ completed: fertig });
if (fall.spaeter) setTimeout(function () { if (spaeter) spaeter(); }, fall.spaeter);
setTimeout(function () { process.stdout.write(JSON.stringify(p)); process.exit(0); }, (fall.warte || 400));
"""


def _lauf(**fall):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    f = {"grenze": 100, "quelltext": av.handler_quelltext()}
    f.update(fall)
    out = subprocess.run([node, "-e", HARNESS], input=json.dumps(f), capture_output=True,
                         text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def test_haengende_anmeldung_meldet_schritt_und_beendet():
    p = _lauf(haengt=True)
    assert p["fertig"] == 1 and p["abrufe"] == 0 and p["gesetzt"] == 0
    (m,) = p["meldungen"]
    assert m["body"]["art"] == "zeitgrenze" and m["body"]["schritt"] == "Anmeldung"
    assert "vor Route-Aufruf, Schritt: Anmeldung" in m["body"]["text"]
    assert m["body"]["postfach"] == "max.mustermann@firma.at"
    assert "Authorization" not in m["kopf"]            # Meldung hängt an keinem Token


def test_verspaetete_anmeldung_setzt_nach_der_grenze_nichts():
    p = _lauf(haengt=True, spaeter=250, warte=700)
    assert p["gesetzt"] == 0 and p["fertig"] == 1       # nur EIN completed, keine späte Signatur
    assert p["abrufe"] <= 1        # Abruf möglich, Wirkung (Signatur setzen) nicht


def test_schneller_lauf_meldet_nichts():
    p = _lauf(grenze=5000, warte=300)
    assert p["gesetzt"] == 1 and p["fertig"] == 1 and p["meldungen"] == []


def test_ohne_api_einmal_gemeldet_ohne_token():
    p = _lauf(ohneApi=True)
    (m,) = p["meldungen"]
    assert m["body"]["art"] == "ohne_api" and p["fertig"] == 1
    assert "Authorization" not in m["kopf"]


def test_ohne_art_des_entwurfs_gemeldet():
    p = _lauf(ohneTyp=True, grenze=5000)
    (m,) = p["meldungen"]
    assert m["body"]["art"] == "ohne_typ" and p["fertig"] == 1 and p["gesetzt"] == 0


# ── Server ────────────────────────────────────────────────────────────────────
@pytest.fixture
def stand(monkeypatch):
    daten = {}
    monkeypatch.setattr(ab.settings_store, "get", lambda k, d=None: daten.get(k, d))
    monkeypatch.setattr(ab.settings_store, "force_update", lambda u: daten.update(u))
    monkeypatch.setattr(ab, "_bekannt", lambda a: a.endswith("@firma.at"))
    return daten


def test_bekanntes_postfach_zaehlt_fremdes_nicht(stand):
    assert ab.merken("Max.Mustermann@firma.at", "zeitgrenze", "Anmeldung") is True
    assert ab.merken("erfunden@anders.example", "zeitgrenze", "Anmeldung") is False
    u = ab.uebersicht()
    assert u["postfaecher"] == 1 and u["eintraege"][0]["adresse"] == "max.mustermann@firma.at"


def test_ungueltige_adresse_und_art_zaehlen_nicht(stand):
    for a in ("", "ohne-at", "a@b@c.at", "x y@firma.at", "x@firma"):
        assert ab.merken(a, "zeitgrenze") is False
    assert ab.merken("max@firma.at", "unbekannt") is False
    assert ab.uebersicht()["postfaecher"] == 0


def test_erfolgreicher_abruf_loescht_den_eintrag(stand):
    ab.merken("max@firma.at", "zeitgrenze", "Anmeldung")
    assert ab.erledigt("MAX@firma.at") is True
    assert ab.uebersicht()["postfaecher"] == 0
    assert ab.erledigt("max@firma.at") is False


def test_wiederholung_zaehlt_hoch_und_alte_fallen_weg(stand):
    jetzt = datetime.now(timezone.utc)
    ab.merken("max@firma.at", "zeitgrenze", "A", jetzt=jetzt)
    ab.merken("max@firma.at", "zeitgrenze", "A", jetzt=jetzt)
    assert ab.uebersicht(jetzt)["eintraege"][0]["anzahl"] == 2
    assert ab.uebersicht(jetzt + timedelta(days=ab.AUFBEWAHRUNG_TAGE + 1))["postfaecher"] == 0


def test_bestand_ist_begrenzt(stand, monkeypatch):
    monkeypatch.setattr(ab, "MAX_EINTRAEGE", 3)
    for i in range(5):
        ab.merken(f"u{i}@firma.at", "zeitgrenze")
    assert ab.uebersicht()["postfaecher"] == 3


def test_route_ruft_erledigt_vor_dem_abruf_der_signatur():
    import inspect
    quelle = inspect.getsource(av.verfassen_signatur)
    assert quelle.index("addin_abbruch.erledigt(email)") < quelle.index("policies.ohne_signatur")


def test_meldung_route_merkt_abbruch():
    import inspect
    quelle = inspect.getsource(av.addin_meldung)
    assert "addin_abbruch.merken(" in quelle and "angemeldet=bool(wer)" in quelle


def test_fehler_und_clientgrenze_getrennt(stand):
    ab.merken("a@firma.at", "zeitgrenze", "Anmeldung", client="PC")
    ab.merken("b@firma.at", "ohne_api", "Schnittstellen prüfen", client="iOS")
    u = ab.uebersicht()
    assert u["postfaecher"] == 1 and [z["adresse"] for z in u["eintraege"]] == ["a@firma.at"]
    assert [(z["adresse"], z["client"]) for z in u["hinweise"]] == [("b@firma.at", "iOS")]


def _seite(abbruch, gateway_signiert):
    from jinja2 import Environment
    from webui.deps import templates
    quelle = (Path(av.__file__).parents[1] / "templates" / "settings_signature.html").read_text(encoding="utf-8")
    i = quelle.index("{% if addin_abbruch.postfaecher %}")
    j = quelle.index("</p>\n  {% endif %}", quelle.index('id="addin-clientgrenze"')) + len("</p>\n  {% endif %}")
    return templates.env.from_string(quelle[i:j]).render(
        addin_abbruch=abbruch, gateway_signiert=gateway_signiert,
        addin_laufzeit={"postfaecher": 0, "eintraege": [], "gateway": "", "tage": 14})


EINTRAG = {"adresse": "a@firma.at", "art": "zeitgrenze", "text": "hing", "schritt": "Anmeldung",
           "zuletzt": "2026-12-08T17:02:00+00:00", "anzahl": 1, "client": "PC"}


def test_folge_haengt_am_stand_der_baustein_quelle():
    u = {"postfaecher": 1, "eintraege": [EINTRAG], "hinweise": [EINTRAG | {"art": "ohne_api"}]}
    mit = _seite(u, True)
    ohne = _seite(u, False)
    assert "fügt sie beim Versand an" in mit and "ohne Signatur hinaus" not in mit
    assert "ohne Signatur hinaus" in ohne and "fügt sie beim Versand an" not in ohne
    assert "Das Gateway fügt die Signatur beim Versand an." in mit


def test_clientgrenze_loest_keine_warnbox_aus():
    u = {"postfaecher": 0, "eintraege": [], "hinweise": [EINTRAG | {"art": "ohne_api", "client": "iOS"}]}
    html = _seite(u, True)
    assert 'id="addin-abbruch"' not in html and 'id="addin-clientgrenze"' in html and "(iOS)" in html


def test_zeitpunkt_in_ortszeit_nicht_utc(monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "anzeige_zone", lambda: __import__("zoneinfo").ZoneInfo("Europe/Berlin"))
    html = _seite({"postfaecher": 1, "eintraege": [EINTRAG], "hinweise": []}, True)
    assert "zuletzt" in html and "UTC" not in html and "18:02" in html
