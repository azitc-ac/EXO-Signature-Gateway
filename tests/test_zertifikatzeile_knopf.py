"""Die Zertifikatszeile des Senden-Add-ins nennt den Knopf „Verschlüsseln“, nicht #enc.

Das Verfassen-Add-in (ohne Knopf) behält den Auslöser im Betreff.
"""
import json, pathlib, shutil, subprocess
import pytest

BAUSTEIN = pathlib.Path(__file__).resolve().parent.parent / "app/webui/static/addin_anmeldung.js"
HARNESS = r"""
var fall = JSON.parse(require('fs').readFileSync(0, 'utf8'));
globalThis.msal = {};
(0, eval)(fall.baustein);
var d = { status: { 'a@x.example': 'fehlt' }, portal: true, trigger: '#enc' };
process.stdout.write(JSON.stringify({
  verfassen: ExoAnmeldung.zertifikatText(d, 'Angebot').text,
  verfassen_verlangt: ExoAnmeldung.zertifikatText(d, 'Angebot #enc').text,
  knopf: ExoAnmeldung.zertifikatText(d, 'Angebot', { gewaehlt: false }).text,
  knopf_gewaehlt: ExoAnmeldung.zertifikatText(d, 'Angebot', { gewaehlt: true }).text,
  regel_portal: ExoAnmeldung.zertifikatText(Object.assign({ regel: true }, d), 'Angebot', { gewaehlt: false }).text,
  regel_alle_da: ExoAnmeldung.zertifikatText({ status: { 'a@x.example': 'da' }, portal: true, trigger: '#enc', regel: true }, '').text,
  regel_ohne_portal: ExoAnmeldung.zertifikatText({ status: d.status, portal: false, trigger: '#enc', regel: true }, '').text,
  knopf_ohne_portal: ExoAnmeldung.zertifikatText({ status: d.status, portal: false, trigger: '#enc' }, '', { gewaehlt: false }).text,
}));
"""


def _text():
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    out = subprocess.run([node, "-e", HARNESS], input=json.dumps({"baustein": BAUSTEIN.read_text("utf-8")}),
                         capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def test_knopf_nennt_verschluesseln_statt_enc():
    p = _text()
    assert p["knopf"] == "Zertifikat: 1 von 1 Empfängern ohne – mit „Verschlüsseln“ geht die Mail über das E-Mail-Portal"
    assert "#enc" not in p["knopf"] and "#enc" not in p["knopf_gewaehlt"]


def test_schon_gewaehlt_sagt_nicht_mehr_mit():
    assert _text()["knopf_gewaehlt"] == "Zertifikat: 1 von 1 Empfängern ohne – die Mail geht über das E-Mail-Portal"


def test_ohne_portal_kein_hinweis_auf_den_weg():
    assert _text()["knopf_ohne_portal"] == "Zertifikat: 1 von 1 Empfängern ohne"


def test_verfassen_behaelt_den_ausloeser():
    p = _text()
    assert p["verfassen"].endswith("mit #enc geht die Mail über das E-Mail-Portal")
    assert p["verfassen_verlangt"].endswith("– die Mail geht über das E-Mail-Portal")


def test_regel_im_gateway_steht_in_der_leiste():
    t = _text()
    assert t["regel_portal"] == "Zertifikat: 1 von 1 Empfängern ohne – Regel deiner IT: Die Mail geht über das E-Mail-Portal"
    assert t["regel_alle_da"] == "Alle Empfänger haben ein Zertifikat – Regel deiner IT: Die Mail wird verschlüsselt"
    assert t["regel_ohne_portal"].endswith("Regel deiner IT: Unverschlüsselt wird sie nicht zugestellt")
    assert max(len(v) for v in t.values()) <= 110, "Outlook kürzt die Leiste bei 150 Zeichen, davor steht noch die Art des Sendens"
