"""Verfassen-Add-in: event.completed() erst NACH der Zertifikats-Zeile.

signaturSetzen beendete den Ereignishandler (event.completed()), bevor der eigene
Abruf des Zertifikats-Hinweises zurück war; Outlook beendet die Laufzeit danach, die
Zeile erschien nie. Geprüft im echten Skript gegen nachgespielte Office-Schnittstellen
(Harness aus test_verfassen_rueckfall_js): Der Hinweis kommt aus einem verzögerten
Abruf, und die Reihenfolge der Ereignisse wird aufgezeichnet.
"""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from webui.routen import addin_verfassen as av
from test_verfassen_rueckfall_js import HARNESS


def _harness(verzoegerung_ms: int, abruf_scheitert: bool = False, betreff: str = "Angebot #enc",
             status: dict | None = None, portal: bool = True) -> str:
    status = {"fremd@example.org": "fehlt"} if status is None else status
    h = HARNESS
    scheitern = 'nein(new Error("x")); return;' if abruf_scheitert else ''
    for alt, neu in [
        ("to: { getAsync: function (cb) { ok(cb, []); } },",
         "to: { getAsync: function (cb) { ok(cb, [{ emailAddress: 'fremd@example.org' }]); } },"),
        ("from: { getAsync:", "subject: { getAsync: function (cb) { ok(cb, " + json.dumps(betreff) + "); } },\n        from: { getAsync:"),
        ("notificationMessages: { replaceAsync: function (id, m) { protokoll.hinweis = m.message; } }",
         "notificationMessages: { removeAsync: function () {}, replaceAsync: function (id, m) {"
         " protokoll.hinweis = m.message; protokoll.reihenfolge.push('hinweis'); } }"),
        ("var protokoll = { abrufe: [],", "var protokoll = { reihenfolge: [], abrufe: [],"),
        ("kettenkopf: 'X-K', fassung: '1' };",
         "kettenkopf: 'X-K', fassung: '1', zertifikate: 'https://sig.firma.at/api/addin/verfassen/zertifikate' };"),
        ("globalThis.fetch = function (url, opt) {\n  protokoll.abrufe.push({ url: url, kopf: (opt && opt.headers) || {} });",
         "globalThis.fetch = function (url, opt) {\n  protokoll.abrufe.push({ url: url, kopf: (opt && opt.headers) || {} });\n"
         "  if (url.indexOf('/zertifikate') >= 0) {\n"
         "    return new Promise(function (ok, nein) { setTimeout(function () { " + scheitern +
         "ok({ ok: true, status: 200, json: function () { return Promise.resolve("
         "{ trigger: '#enc', portal: " + json.dumps(portal) + ", status: " + json.dumps(status) + " }); } }); }, "
         f"{verzoegerung_ms}); }});\n  }}"),
        ("handler.beimVerfassen({ completed: function () {\n  process.stdout.write(JSON.stringify(protokoll));",
         "handler.beiEmpfaengern({ completed: function () {\n  protokoll.reihenfolge.push('completed');\n"
         "  process.stdout.write(JSON.stringify(protokoll));"),
    ]:
        assert h.count(alt) == 1, alt[:50]
        h = h.replace(alt, neu)
    return h


def _lauf(**kw):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    f = {"naaSet": True, "naaFehler": None, "accountType": "office365", "quelltext": av.handler_quelltext()}
    out = subprocess.run([node, "-e", _harness(**kw)], input=json.dumps(f), capture_output=True,
                         text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def test_completed_erst_nach_der_zertifikatszeile():
    p = _lauf(verzoegerung_ms=300)            # der Abruf ist langsamer als die Signatur
    assert p["reihenfolge"] == ["hinweis", "completed"]
    assert p["hinweis"] == "Zertifikat: 1 von 1 Empf\u00e4ngern ohne \u2013 die Mail geht \u00fcber das Portal"


def test_scheiternder_abruf_haelt_completed_nicht_auf():
    p = _lauf(verzoegerung_ms=50, abruf_scheitert=True)
    assert p["reihenfolge"] == ["completed"]   # still, kein Hinweis, aber beendet


# ── Hinweis unabhängig vom Auslöser im Betreff ───────────────────────────────

def test_hinweis_auch_ohne_ausloeser_nennt_den_weg_ueber_das_portal():
    p = _lauf(verzoegerung_ms=50, betreff="Angebot")
    assert p["hinweis"] == "Zertifikat: 1 von 1 Empf\u00e4ngern ohne \u2013 mit #enc geht die Mail \u00fcber das Portal"


def test_alle_empfaenger_mit_zertifikat():
    p = _lauf(verzoegerung_ms=50, betreff="Angebot", status={"a@example.org": "da", "b@example.org": "da"})
    assert p["hinweis"] == "Alle Empf\u00e4nger haben ein Zertifikat"


def test_teilweise_ohne_zertifikat_ohne_portal_zaehlt_nur_externe():
    p = _lauf(verzoegerung_ms=50, betreff="Angebot", portal=False,
              status={"a@example.org": "da", "b@example.org": "fehlt", "c@example.org": "abgelaufen", "i@firma.at": "intern"})
    assert p["hinweis"] == "Zertifikat: 2 von 3 Empf\u00e4ngern ohne"


def test_rein_interne_mail_zeigt_keine_zeile():
    p = _lauf(verzoegerung_ms=50, betreff="Angebot", status={"i@firma.at": "intern"})
    assert p["reihenfolge"] == ["completed"] and not p.get("hinweis")


def test_ohne_smime_am_postfach_zeigt_keine_zeile():
    p = _lauf(verzoegerung_ms=50, betreff="Angebot", status={})
    assert p["reihenfolge"] == ["completed"] and not p.get("hinweis")


def test_hinweistext_bleibt_kurz():
    p = _lauf(verzoegerung_ms=50, betreff="Angebot")
    assert len(p["hinweis"]) <= 150           # Grenze von notificationMessages
