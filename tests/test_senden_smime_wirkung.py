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
from pathlib import Path

import pytest

from webui.routen import addin_senden as asn

BASE = "https://sig.example"

HARNESS = r"""
var f = JSON.parse(require('fs').readFileSync(0, 'utf8'));
var p = { hinweise: {}, symbole: {}, entfernt: [], fertig: [], abrufe: [], gesetzt: [] }, h = {}, kopf = f.kopf || '', sitzung = f.sitzung || '';
var mail = function (liste) { return { getAsync: function (cb) { cb({ status: 'ok', value: liste.map(function (a) { return { emailAddress: a }; }) }); } }; };
globalThis.Office = { AsyncResultStatus: { Succeeded: 'ok' },
  MailboxEnums: Object.assign({ ItemNotificationMessageType: { InformationalMessage: 'i' } }, f.ohneOverride ? {} : { SendModeOverride: { PromptUser: 'promptUser' } }),
  actions: { associate: function (n, fn) { h[n] = fn; } },
  context: { requirements: { isSetSupported: function () { return true; } }, diagnostics: { platform: 'PC' },
    mailbox: { userProfile: { accountType: 'office365' }, item: {
      subject: { getAsync: function (cb) { cb({ status: 'ok', value: f.betreff || '' }); },
                 setAsync: function (v, cb) { p.betreffNeu = v; cb({ status: 'ok' }); } },
      to: mail(f.empfaenger), cc: mail([]), bcc: mail([]),
      getComposeTypeAsync: function (cb) { cb({ status: 'ok', value: { composeType: f.art || 'newMail' } }); },
      sessionData: { getAsync: function (k, cb) { cb({ status: 'ok', value: sitzung }); },
                     setAsync: function (k, v, cb) { sitzung = v; cb({ status: 'ok' }); } },
      internetHeaders: { getAsync: function (k, cb) { var v = {}; if (kopf && !f.kopfLeer) v[f.kopfSchluessel || 'X-Exo-Smime'] = kopf; cb({ status: 'ok', value: v }); },
                         setAsync: function (o, cb) { kopf = o['X-Exo-Smime']; p.gesetzt.push(kopf); cb({ status: 'ok' }); } },
      notificationMessages: { replaceAsync: function (id, m) { p.hinweise[id] = m.message; p.symbole[id] = m.icon; },
                              removeAsync: function (id) { p.entfernt.push(id); delete p.hinweise[id]; } } } } } };
globalThis.EXO_SENDEN = { einstellung: 'https://x/e', kopf: 'X-Exo-Smime', clientId: 'c', scope: 's',
  optionen: 'https://x/o', zertifikate: 'https://x/z', smimeOpt: f.smimeOpt };
globalThis.fetch = function (url, o) {
  p.abrufe.push(String(url).split('?')[0]);
  if (o && o.body) { try { var b = JSON.parse(o.body); if (b.text) (p.diag = p.diag || []).push(b.text), (p.fehler = p.fehler || []).push.apply(p.fehler, b.art === 'messung' ? [] : [b.text]); } catch (e) { /* kein JSON */ } }
  if (f.haengt) return new Promise(function () {});
  var u = String(url);
  if (u.indexOf('https://x/o') === 0) p.optionenAbrufe = (p.optionenAbrufe || 0) + 1;
  var rumpf = u.indexOf('https://x/o') === 0 ? (p.optionenAbrufe > 1 && f.optionenDanach || f.optionen) : u.indexOf('https://x/z') === 0 ? f.zert : { aktiv: false };
  if (f.fehler && u.indexOf('https://x/o') === 0) return Promise.resolve({ ok: false, json: function () { return Promise.resolve({}); } });
  return Promise.resolve({ ok: true, json: function () { return Promise.resolve(rumpf); } });
};
// Das ausgelieferte Skript setzt EXO_SENDEN und bringt MSAL mit — beides lebt im Gültigkeitsbereich des
// Skripts. Die Werte der Probe müssen deshalb IM Skript nachgesetzt werden (nicht von außen).
var nachsatz = ";Object.assign(EXO_SENDEN, " + JSON.stringify({ einstellung: 'https://x/e', clientId: 'c', scope: 's',
  optionen: 'https://x/o', zertifikate: 'https://x/z', smimeOpt: f.smimeOpt, laufzeit: f.laufzeit || '' }) + ");"
  + "var msal = " + (f.angemeldet ? "{ createNestablePublicClientApplication: function () { return Promise.resolve({ acquireTokenSilent: "
      + "function () { return Promise.resolve({ accessToken: 'tok' }); } }); } }"
      : "{ createNestablePublicClientApplication: function () { return Promise.reject(new Error('keine Anmeldung')); } }") + ";";
(0, eval)(f.quelltext + nachsatz);
var echteUhr = Date.now, versatz = 0;
Date.now = function () { return echteUhr() + versatz; };
var t0 = Date.now(), schritte = [f.funktion].concat(f.folge || []);
function lauf(i) {
  h[schritte[i]]({ completed: function (a) { p.fertig.push(a === undefined ? null : a); p.ms = Date.now() - t0;
    if (i + 1 < schritte.length) { versatz += f.pause || 0; lauf(i + 1); return; }
    setTimeout(function () { process.stdout.write(JSON.stringify(p)); process.exit(0); }, 30); } });
}
lauf(0);
"""

AN = {"aktiv": True, "optionen": {"signieren": {"wert": True, "aenderbar": True},
                                  "zertifikatshinweis": {"wert": True, "aenderbar": True},
                                  "hinweis_art": {"wert": True, "aenderbar": True},
                                  "hinweis_ohne": {"wert": True, "aenderbar": True},
                                  "verschluesseln": {"wert": False, "aenderbar": False}}}


def _mit(**werte):
    """Optionen der Probe mit geänderten Werten ({name: wert})."""
    return {**AN, "optionen": {**AN["optionen"], **{n: {**AN["optionen"][n], "wert": w} for n, w in werte.items()}}}
ZERT = {"status": {"a@extern.example": "da", "b@extern.example": "fehlt", "i@firma.example": "intern"},
        "portal": False, "trigger": "#enc"}


def _lauf(funktion, **kw):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    f = {"funktion": funktion, "smimeOpt": True, "angemeldet": True, "optionen": AN, "zert": ZERT,
         "empfaenger": ["a@extern.example", "b@extern.example", "i@firma.example"], "kopf": "", **kw,
         "quelltext": asn.laufzeit_quelltext(BASE)}
    if not kw.get("intern_wie_eingestellt"):                   # sonst: interne Mails werden signiert
        f["quelltext"] = f["quelltext"].replace('"internUnsigniert": true', '"internUnsigniert": false')
    out = subprocess.run([node, "-e", HARNESS], input=json.dumps(f), capture_output=True, text=True, timeout=20, check=True)
    return json.loads(out.stdout)


def test_neue_mail_nennt_die_signatur_nur_eingeschaltet():
    """Eine Leiste „exo-smime“: Art des Sendens · Zertifikatszeile."""
    p = _lauf("smimeNeueMail", empfaenger=[])
    assert p["hinweise"] == {"exo-smime": "Wird digital signiert gesendet"} and p["fertig"] == [None]
    mit_zert = _lauf("smimeNeueMail")
    assert mit_zert["hinweise"] == {"exo-smime": "Wird digital signiert gesendet \u00b7 Zertifikat: 1 von 2 Empf\u00e4ngern ohne"}
    aus = _lauf("smimeNeueMail", smimeOpt=False)
    assert aus["hinweise"] == {} and not [x for x in aus["abrufe"] if x.endswith(("/o", "/z"))]   # ab Werk: kein Abruf der Optionen
    nein = _lauf("smimeNeueMail", empfaenger=[], optionen={**AN, "optionen": {**AN["optionen"], "signieren": {"wert": False, "aenderbar": True}}})
    assert nein["hinweise"] == {} and "exo-smime" in nein["entfernt"]
    # Standard „nicht signieren“ MIT Zertifikatszeile: die Art des Sendens steht davor, nie „Zertifikat: …“ allein.
    ohne_art = _lauf("smimeNeueMail", optionen={**AN, "optionen": {**AN["optionen"], "signieren": {"wert": False, "aenderbar": True}}})
    assert ohne_art["hinweise"] == {"exo-smime": "Wird ohne S/MIME gesendet \u00b7 Zertifikat: 1 von 2 Empf\u00e4ngern ohne"}
    admin_aus = _lauf("smimeNeueMail", optionen={**AN, "aktiv": False})
    assert admin_aus["hinweise"] == {}


@pytest.mark.parametrize("smime_opt", [True, False])
def test_neue_mail_meldet_die_fassung(smime_opt):
    """Ohne das zeigte „Info“ nach einem Neustart von Outlook bis zum nächsten Senden den alten Stand."""
    p = _lauf("smimeNeueMail", laufzeit="https://x/l", smimeOpt=smime_opt)
    assert p["abrufe"].count("https://x/l") == 1 and p["fertig"] == [None]
    p = _lauf("smimeNeueMail", laufzeit="https://x/l", smimeOpt=smime_opt, haengt=True)
    assert p["fertig"] == [None] and p["ms"] < 5000


def test_empfaenger_zeile_zaehlt_externe_ohne_zertifikat():
    p = _lauf("smimeEmpfaenger")
    assert p["hinweise"] == {"exo-smime": "Wird digital signiert gesendet \u00b7 Zertifikat: 1 von 2 Empf\u00e4ngern ohne"}          # intern zählt nicht
    pt = _lauf("smimeEmpfaenger", zert={**ZERT, "portal": True}, betreff="Vertrag")
    assert "mit „Verschlüsseln“ geht die Mail über das E-Mail-Portal" in pt["hinweise"]["exo-smime"]
    assert "#enc" not in pt["hinweise"]["exo-smime"]
    aus = _lauf("smimeEmpfaenger", optionen={**AN, "optionen": {**AN["optionen"], "zertifikatshinweis": {"wert": False, "aenderbar": True}}})
    assert aus["hinweise"] == {"exo-smime": "Wird digital signiert gesendet"} and not [a for a in aus["abrufe"] if a.endswith("/z")]   # kein Abruf, wenn aus
    nur_intern = _lauf("smimeEmpfaenger", zert={"status": {"i@firma.example": "intern"}, "portal": False, "trigger": "#enc"})
    assert nur_intern["hinweise"] == {"exo-smime": "Wird digital signiert gesendet"}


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


ANTWORT = "RE: [verschlüsselt] Vertrag"


@pytest.mark.parametrize("smime_opt", [True, False])
def test_antwort_mit_vermerk_schaltet_verschluesseln_sichtbar_vor(smime_opt):
    """Antwort/Weiterleitung mit dem Vermerk der entschlüsselten Mail: Kopf gesetzt, die Leiste sagt es — auch
    ohne die S/MIME-Optionen. Eine neue Mail mit Vermerk im Betreff und eine Antwort ohne Vermerk bleiben unberührt."""
    for art in ("reply", "forward"):
        p = _lauf("smimeNeueMail", smimeOpt=smime_opt, art=art, betreff=ANTWORT, empfaenger=[])
        assert p["gesetzt"] == ["verschluesseln"] and p["hinweise"] == {"exo-smime": "Wird verschlüsselt gesendet (nur an Kollegen: normal)"}, (art, p)
        assert p["fertig"] == [None]
    assert _lauf("smimeNeueMail", smimeOpt=smime_opt, art="newMail", betreff=ANTWORT)["gesetzt"] == []
    assert _lauf("smimeNeueMail", smimeOpt=smime_opt, art="reply", betreff="RE: Vertrag")["gesetzt"] == []


def test_vorgeschaltet_kann_mit_dem_knopf_abgewaehlt_werden():
    p = _lauf("smimeNeueMail", art="reply", betreff=ANTWORT, empfaenger=[], folge=["knopfVerschluesseln"])
    # Standard „Alle Mails signieren“ ist an: Abwählen führt dorthin zurück, nicht zu „ohne S/MIME“.
    assert p["gesetzt"] == ["verschluesseln", "signieren"]
    assert p["hinweise"] == {"exo-smime": "Wird digital signiert gesendet"}


def test_vorschalten_ueberschreibt_keine_gewaehlte_signatur():
    assert _lauf("smimeNeueMail", art="reply", betreff=ANTWORT, kopf="signieren")["gesetzt"] == []


def test_enc_im_betreff_zeigt_die_infoleiste_verschluesselt():
    assert _lauf("smimeNeueMail", betreff="Vertrag #enc", empfaenger=[])["hinweise"]["exo-smime"] == "Wird verschlüsselt gesendet (nur an Kollegen: normal)"
    assert _lauf("smimeNeueMail", betreff="Vertrag", empfaenger=[])["hinweise"]["exo-smime"] == "Wird digital signiert gesendet"


def test_vermerk_abgeschaltet_gibt_dem_add_in_keinen_tag(monkeypatch):
    import settings_store
    import smime_kopf
    monkeypatch.setattr(settings_store, "get", lambda k, *a: False if k == "SMIME_TAG_ENCRYPTED_ENABLED" else None)
    assert smime_kopf.betreff_ausloeser()["tag"] == ""


def test_nie_mehr_als_zwei_leisten_vom_senden_add_in_und_drei_mit_dem_verfassen_add_in():
    """Outlook klappt ab vier Leisten alle zusammen — dann ist gerade die Zertifikatszeile nur nach einem Klick
    sichtbar. Die Leisten, die das Senden-Add-in überhaupt setzen kann, und die des Verfassen-Add-ins
    (mit eingeschalteten S/MIME-Optionen entfällt dessen Zertifikatszeile) ergeben höchstens drei."""
    import re
    from pathlib import Path
    static = Path(asn.__file__).parents[1] / "static"
    senden_ids = set(re.findall(r"'(exo-[a-z-]+)'", (static / "senden_ereignis.js").read_text("utf-8")))
    verfassen_ids = set(re.findall(r"'(exo[A-Za-z-]+)'", (static / "verfassen_ereignis.js").read_text("utf-8")))
    verfassen_ids = {i for i in verfassen_ids if i in ("exoVerfassen", "exo-zertifikate")}
    assert senden_ids >= {"exo-smime", "exo-senden"} and len(senden_ids) == 2, senden_ids
    assert verfassen_ids == {"exoVerfassen", "exo-zertifikate"}, verfassen_ids
    from webui.routen import addin_verfassen as v
    import smime_optionen
    # Mit eingeschalteten Optionen setzt das Verfassen-Add-in seine Zertifikatszeile nicht (leere Adresse).
    orig = smime_optionen.aktiv
    smime_optionen.aktiv = lambda: True
    try:
        assert v._konfiguration(BASE)["zertifikate"] == ""
    finally:
        smime_optionen.aktiv = orig
    assert len(senden_ids) + len(verfassen_ids - {"exo-zertifikate"}) <= 3


def test_alle_ereignisse_zusammen_lassen_hoechstens_eine_senden_leiste_stehen():
    """Neue Mail, Empfänger geändert, Knopf: die Zustandsangaben stehen in EINER Leiste, nie widersprüchlich nebeneinander."""
    p = _lauf("smimeNeueMail", art="reply", betreff=ANTWORT, folge=["smimeEmpfaenger", "knopfSignieren", "knopfVerschluesseln"])
    assert list(p["hinweise"]) == ["exo-smime"]


def test_sperre_liest_den_kopf_schreibweisenunabhaengig():
    """Gibt Outlook den Kopf mit anderer Schreibweise des Schlüssels zurück, greift die Sperre trotzdem."""
    for schluessel in ("x-exo-smime", "X-EXO-SMIME"):
        p = _lauf("beimSenden", kopf="verschluesseln", kopfSchluessel=schluessel)
        assert _sperre(p), schluessel


def test_sperre_nutzt_die_sitzungsablage_wenn_der_kopf_nicht_lesbar_ist():
    p = _lauf("beimSenden", kopf="", kopfLeer=True, sitzung="verschluesseln")
    assert _sperre(p)
    assert not _sperre(_lauf("beimSenden", kopf="", kopfLeer=True, sitzung=""))      # ohne Wahl: frei


def test_knopf_schreibt_den_zustand_auch_in_die_sitzungsablage_und_die_sperre_greift():
    p = _lauf("knopfVerschluesseln", folge=["beimSenden"], kopfLeer=True)
    assert p["gesetzt"] == ["verschluesseln"] and _sperre({"fertig": p["fertig"][-1:]})


def test_jeder_ausstieg_der_sperrpruefung_meldet_sich_mit_festem_text():
    """Ein stiller Ausstieg im Sendekontext bliebe sonst unsichtbar. Gemeldet werden feste Texte und der Kopfwert."""
    assert "Sperrprüfung: Wahl keine (keine, Kopf=)" in _lauf("beimSenden", kopf="")["diag"]
    assert "Sperrprüfung: Hinweis gesetzt (1 ohne Zertifikat)" in _lauf("beimSenden", kopf="verschluesseln")["diag"]
    assert "Sperrprüfung: Portal vorhanden" in _lauf("beimSenden", kopf="verschluesseln", zert={**ZERT, "portal": True})["diag"]
    assert "Sperrprüfung: keine Empfänger" in _lauf("beimSenden", kopf="verschluesseln", empfaenger=[])["diag"]
    assert "Sperrprüfung: keine Konfiguration" in _lauf("beimSenden", kopf="verschluesseln", fehler=True)["diag"]
    # Als Fehler zählt nur, was einer ist: Ohne gewähltes „Verschlüsseln“ stünde sonst bei jedem Senden eine Warnung im Protokoll.
    for fall in ({"kopf": ""}, {"kopf": "verschluesseln"}, {"kopf": "verschluesseln", "empfaenger": []},
                 {"kopf": "verschluesseln", "zert": {**ZERT, "portal": True}}):
        assert not [t for t in _lauf("beimSenden", **fall)["fehler"] if "Sperrprüfung" in t], fall
    assert "Sperrprüfung: keine Konfiguration" in _lauf("beimSenden", kopf="verschluesseln", fehler=True)["fehler"]
    nur_adresse_frei = _lauf("beimSenden", kopf="verschluesseln")["diag"]
    assert not any("@" in t for t in nur_adresse_frei)


def test_sperre_bietet_trotzdem_senden_ueber_den_laufzeit_wechsel_der_sendeart():
    """SoftBlock zeigt nur „Nicht senden“; „Trotzdem senden“ kommt mit sendModeOverride=PromptUser (Mailbox 1.14), ohne
    neues Manifest. Ältere Clients ohne die Aufzählung blocken weiter."""
    p = _lauf("beimSenden", kopf="verschluesseln")
    assert p["fertig"][0]["allowEvent"] is False and p["fertig"][0]["sendModeOverride"] == "promptUser"
    alt = _lauf("beimSenden", kopf="verschluesseln", ohneOverride=True)
    assert alt["fertig"][0]["allowEvent"] is False and "sendModeOverride" not in alt["fertig"][0]
    frei = _lauf("beimSenden", kopf="")
    assert frei["fertig"] == [{"allowEvent": True}]


def test_knopf_in_frischer_umgebung_behaelt_den_zertifikatsteil_der_leiste():
    """Der Knopf läuft in einer eigenen Umgebung (Funktionsdatei) ohne den Zertifikatsteil: Er wird neu bestimmt."""
    p = _lauf("knopfVerschluesseln")
    assert p["hinweise"] == {"exo-smime": "Wird verschlüsselt gesendet (nur an Kollegen: normal) \u00b7 Zertifikat: 1 von 2 Empf\u00e4ngern ohne"}
    aus = _lauf("knopfVerschluesseln", smimeOpt=False)
    assert aus["hinweise"] == {"exo-smime": "Wird verschlüsselt gesendet (nur an Kollegen: normal)"}


NICHT_SIGNIEREN = {**AN, "optionen": {**AN["optionen"], "signieren": {"wert": False, "aenderbar": True}}}


def test_verschluesseln_abwaehlen_fuehrt_auf_den_standard_des_nutzers_zurueck():
    """Standard signieren: an → aus ergibt „signieren“; Standard nicht signieren: ergibt „keine“; Optionen aus: heutiges
    Verhalten (signieren). Nur wer „Signieren“ selbst abwählt, sendet ausdrücklich ohne S/MIME."""
    zwei = ["knopfVerschluesseln"]
    assert _lauf("knopfVerschluesseln", folge=zwei)["gesetzt"] == ["verschluesseln", "signieren"]
    assert _lauf("knopfVerschluesseln", folge=zwei, optionen=NICHT_SIGNIEREN)["gesetzt"] == ["verschluesseln", "keine"]
    assert _lauf("knopfVerschluesseln", folge=zwei, optionen={**AN, "aktiv": False})["gesetzt"] == ["verschluesseln", "signieren"]
    assert _lauf("knopfSignieren", folge=["knopfSignieren"])["gesetzt"] == ["signieren", "keine"]
    ohne_auskunft = _lauf("knopfVerschluesseln", folge=zwei, smimeOpt=False)
    assert ohne_auskunft["gesetzt"] == ["verschluesseln", "signieren"]


def test_hinweise_tragen_ihr_eigenes_symbol():
    """Schloss für verschlüsselt, Siegel für signiert, (i) nur für „ohne S/MIME“ — und jedes Symbol steht als Bild im
    Manifest des Add-ins, sonst fällt Outlook still auf das Standardzeichen zurück."""
    import re
    manifest = asn.senden_manifest_xml(BASE)
    ids = set(re.findall(r'<bt:Image id="([^"]+)"', manifest))
    sig = _lauf("smimeNeueMail", empfaenger=[])
    enc = _lauf("smimeNeueMail", empfaenger=[], kopf="verschluesseln")
    ohne = _lauf("smimeNeueMail", optionen=_mit(signieren=False))        # „ohne“ steht mit der Zertifikatszeile
    assert (sig["symbole"]["exo-smime"], enc["symbole"]["exo-smime"], ohne["symbole"]["exo-smime"]) == (
        "siegel16", "schloss16", "info16")
    assert {"siegel16", "schloss16", "info16"} <= ids


def test_hinweise_einzeln_abwaehlbar():
    """Jede Zeile der Leiste schaltet der Nutzer für sich ab; was bleibt, bleibt unverändert."""
    art_aus = _lauf("smimeEmpfaenger", optionen=_mit(hinweis_art=False))
    assert art_aus["hinweise"] == {"exo-smime": "Zertifikat: 1 von 2 Empf\u00e4ngern ohne"}
    ohne_aus = _lauf("smimeNeueMail", empfaenger=[], optionen=_mit(signieren=False, hinweis_ohne=False))
    assert ohne_aus["hinweise"] == {} and "exo-smime" in ohne_aus["entfernt"]
    # „ohne S/MIME“ aus, Zertifikat an: nur die Zertifikatszeile
    nur_zert = _lauf("smimeEmpfaenger", optionen=_mit(signieren=False, hinweis_ohne=False))
    assert nur_zert["hinweise"] == {"exo-smime": "Zertifikat: 1 von 2 Empf\u00e4ngern ohne"}
    # die beiden Hinweise der Art sind unabhängig voneinander: „ohne“ aus berührt „signiert“ nicht
    assert _lauf("smimeNeueMail", empfaenger=[], optionen=_mit(hinweis_ohne=False))["hinweise"] == {
        "exo-smime": "Wird digital signiert gesendet"}
    alles_aus = _lauf("smimeEmpfaenger", optionen=_mit(hinweis_art=False, hinweis_ohne=False, zertifikatshinweis=False))
    assert alles_aus["hinweise"] == {}


def test_geaenderte_option_steht_bei_der_naechsten_mail_in_der_leiste():
    """Der Schalter wurde inzwischen auf der eigenen Seite umgelegt. Die Leiste darf keine 15 Minuten lang das Alte zusagen."""
    an, aus = _mit(verschluesseln=True), AN
    ausser_intern = "Wird verschlüsselt gesendet (nur an Kollegen: normal)"
    for vorher, nachher, erwartet in ((an, aus, "Wird digital signiert gesendet"), (aus, an, ausser_intern)):
        p = _lauf("smimeNeueMail", folge=["smimeNeueMail"], empfaenger=[], optionen=vorher, optionenDanach=nachher, pause=61_000)
        assert p["hinweise"]["exo-smime"] == erwartet and p["optionenAbrufe"] == 2
    gleich = _lauf("smimeNeueMail", folge=["smimeNeueMail"], empfaenger=[], optionen=an, optionenDanach=aus, pause=5_000)
    assert gleich["optionenAbrufe"] == 1, "nicht bei jeder Mail nachfragen"


def test_leiste_sagt_keine_verschluesselung_zu_die_das_gateway_nicht_macht(monkeypatch):
    """Rein interne Mails gehen beim Standard des Nutzers immer normal, bei Knopf und #enc je nach ENC_INTERN_NORMAL."""
    import settings_store
    ausser_intern, jede = "Wird verschlüsselt gesendet (nur an Kollegen: normal)", "Wird verschlüsselt gesendet"
    alt = settings_store.get
    for schalter, knopf in ((True, ausser_intern), (False, jede)):
        monkeypatch.setattr(settings_store, "get", lambda k, *a: schalter if k == "ENC_INTERN_NORMAL" else alt(k, *a))
        assert _lauf("smimeNeueMail", empfaenger=[], kopf="verschluesseln")["hinweise"]["exo-smime"] == knopf
        assert _lauf("smimeNeueMail", empfaenger=[], betreff="Vertrag #enc")["hinweise"]["exo-smime"] == knopf
        assert _lauf("smimeNeueMail", empfaenger=[], optionen=_mit(verschluesseln=True))["hinweise"]["exo-smime"] == ausser_intern


@pytest.mark.parametrize("sign_intern,ohne_addin,unsigniert", [(False, False, True), (True, False, False), (False, True, False)])
def test_leiste_und_seiten_sagen_interner_post_keine_signatur_zu(monkeypatch, sign_intern, ohne_addin, unsigniert):
    """„Rein interne Mails auch signieren“ ist ab Werk aus: Eine Mail nur an Kollegen kommt dann unsigniert an."""
    import settings_store
    from fastapi.testclient import TestClient
    from webui.app import app
    werte = {"SIGN_INTERNAL_ONLY_MAIL": sign_intern, "BAUSTEIN_INTERN_GATEWAY": ohne_addin}
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: werte[k] if k in werte else alt(k, *a))
    p = _lauf("smimeNeueMail", empfaenger=[], intern_wie_eingestellt=True)
    assert p["hinweise"]["exo-smime"] == "Wird digital signiert gesendet" + (" (nur an Kollegen: nicht)" if unsigniert else "")
    p = _lauf("smimeNeueMail", optionen=_mit(zertifikatshinweis=True), intern_wie_eingestellt=True)      # Externe dabei
    assert p["hinweise"]["exo-smime"].startswith("Wird digital signiert gesendet · Zertifikat")
    text = TestClient(app).get(asn.OPTIONEN_HTML).text
    assert ("Mails nur an Kollegen gehen ohne digitale Signatur." in text) is unsigniert and "{SIGNIEREN" not in text
    assert "{{ signieren_intern() }}" in (Path(__file__).resolve().parent.parent / "app/webui/templates/self.html").read_text("utf-8")


@pytest.mark.parametrize("portal", [True, False], ids=["portal an", "portal aus"])
def test_link_und_code_nur_mit_portal_versprochen(monkeypatch, portal):
    import settings_store
    from fastapi.testclient import TestClient
    from webui.app import app
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: portal if k == "SECURE_PORTAL_ENABLED" else alt(k, *a))
    text = TestClient(app).get(asn.OPTIONEN_HTML).text
    assert ("einen Link und einen Code" in text) is portal and ("wird sie nicht zugestellt" in text) is not portal
    assert "{OHNE" not in text and "{{ ohne_zertifikat() }}" in (
        Path(__file__).resolve().parent.parent / "app/webui/templates/self.html").read_text("utf-8")


@pytest.mark.parametrize("schalter", [True, False], ids=["intern normal", "auch intern"])
def test_jede_erklaerung_zu_verschluesseln_nennt_die_ausnahme(monkeypatch, schalter):
    import settings_store
    from fastapi.testclient import TestClient
    from webui.app import app
    client = TestClient(app)
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: schalter if k == "ENC_INTERN_NORMAL" else alt(k, *a))
    from test_mitarbeiter_texte import hilfe_lesen
    satz = "Geht die Mail nur an Kollegen, wird sie nicht verschlüsselt."
    seiten = {"Aufgabenbereich": client.get(asn.OPTIONEN_HTML).text, "Hilfe": hilfe_lesen()}
    for name, text in seiten.items():
        assert (satz in text) is schalter, name
        assert "{INTERN}" not in text, name
        assert "Termine und Einladungen" in text, f"{name}: Termine laufen am Gateway vorbei, das muss dastehen"
    assert "verschluesseln_intern()" in (Path(__file__).resolve().parent.parent / "app/webui/templates/self.html").read_text("utf-8")


def test_rueckfrage_und_erklaerung_nennen_die_ausnahme():
    import smime_optionen
    app = Path(__file__).resolve().parent.parent / "app"
    assert "nur an Kollegen gehen weiter normal" in smime_optionen.VERSCHLUESSELN_ACHTUNG
    assert "nach au\\u00dfen geht?" in (app / "webui/static/hinweis_schalter.js").read_text("utf-8")
    for datei in ("webui/static/senden_optionen.js", "webui/templates/self.html"):
        assert "Mails nur an Kollegen gehen normal." in (app / datei).read_text("utf-8"), datei


def test_standard_verschluesseln_zeigt_schloss_bis_zur_ausdruecklichen_wahl():
    std = _mit(verschluesseln=True)
    p = _lauf("smimeNeueMail", empfaenger=[], optionen=std)
    assert p["hinweise"] == {"exo-smime": "Wird verschlüsselt gesendet (nur an Kollegen: normal)"} and p["symbole"]["exo-smime"] == "schloss16"
    # ausdrücklich „Signieren“ bzw. abgewählt: der Standard gilt nicht (das Gateway verfährt ebenso)
    assert _lauf("smimeNeueMail", empfaenger=[], optionen=std, kopf="signieren")["hinweise"] == {"exo-smime": "Wird digital signiert gesendet"}
    assert _lauf("smimeNeueMail", empfaenger=[], optionen=std, kopf="keine")["hinweise"] == {"exo-smime": "Wird ohne S/MIME gesendet"}
    # Knopf „Verschlüsseln“ bei Standard „verschlüsseln“: Abwahl, nicht noch einmal einschalten
    assert _lauf("knopfVerschluesseln", empfaenger=[], optionen=std)["gesetzt"] == ["signieren"]


def test_antwort_betreff_wird_vom_vermerk_befreit_nach_dem_vorschalten():
    """„RE: [verschlüsselt] Vertrag“ → „RE: Vertrag“. Der Vermerk ist das Erkennungszeichen für das Vorschalten und
    wird deshalb erst danach entfernt: Das Vorschalten geschieht trotzdem, die Mail bleibt verschlüsselt."""
    p = _lauf("smimeNeueMail", art="reply", betreff=ANTWORT, empfaenger=[])
    assert p["gesetzt"] == ["verschluesseln"] and p["betreffNeu"] == "RE: Vertrag", p
    mehrere = _lauf("smimeNeueMail", art="forward", empfaenger=[],
                    betreff="WG: [verschlüsselt, signiert von Max Mustermann] Vertrag [Signatur nicht bestätigt]")
    assert mehrere["betreffNeu"] == "WG: Vertrag"
    # ohne Vermerk, bei neuer Mail ohne Vermerk, ohne S/MIME-Optionen: nichts geschrieben bzw. gleich verfahren
    assert "betreffNeu" not in _lauf("smimeNeueMail", art="reply", betreff="RE: Vertrag", empfaenger=[])
    assert _lauf("smimeNeueMail", smimeOpt=False, art="reply", betreff=ANTWORT, empfaenger=[])["betreffNeu"] == "RE: Vertrag"


def test_betreff_bleibt_wenn_der_betreiber_das_entfernen_abschaltet(monkeypatch):
    import settings_store
    vorher = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: False if k == "STRIP_SUBJECT_TAGS" else vorher(k, *a))
    p = _lauf("smimeNeueMail", art="reply", betreff=ANTWORT, empfaenger=[])
    assert "betreffNeu" not in p and p["gesetzt"] == ["verschluesseln"]
