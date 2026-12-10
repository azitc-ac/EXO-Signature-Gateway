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


def _harness(verzoegerung_ms: int, abruf_scheitert: bool = False) -> str:
    h = HARNESS
    scheitern = 'nein(new Error("x")); return;' if abruf_scheitert else ''
    for alt, neu in [
        ("to: { getAsync: function (cb) { ok(cb, []); } },",
         "to: { getAsync: function (cb) { ok(cb, [{ emailAddress: 'fremd@example.org' }]); } },"),
        ("from: { getAsync:", "subject: { getAsync: function (cb) { ok(cb, 'Angebot #enc'); } },\n        from: { getAsync:"),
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
         "{ trigger: '#enc', portal: true, status: { 'fremd@example.org': 'fehlt' } }); } }); }, "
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
    out = subprocess.run([node, "-e", _harness(**kw), json.dumps(f)], capture_output=True,
                         text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def test_completed_erst_nach_der_zertifikatszeile():
    p = _lauf(verzoegerung_ms=300)            # der Abruf ist langsamer als die Signatur
    assert p["reihenfolge"] == ["hinweis", "completed"]
    assert "ohne Zertifikat" in p["hinweis"]


def test_scheiternder_abruf_haelt_completed_nicht_auf():
    p = _lauf(verzoegerung_ms=50, abruf_scheitert=True)
    assert p["reihenfolge"] == ["completed"]   # still, kein Hinweis, aber beendet
