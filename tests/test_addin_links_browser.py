"""Aufgabenbereich „S/MIME-Optionen“ (self.html): Links mit neuem Fenster gehen in Outlook (Windows, klassisch) über
Office.context.ui.openBrowserWindow in den Browser, statt in einem Outlook-Fenster, das hinter das Verfassen-Fenster
rutscht und sich bei jedem Klick vervielfacht. Wo Outlook die Anforderung OpenBrowserWindowApi 1.1 nicht kennt (im
Web, neues Outlook), bleibt der Link unverändert.

linksImBrowser() läuft in einer Node-Sandbox mit nachgebautem Office und DOM. Ohne Node übersprungen."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SELF = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates" / "self.html"

SKRIPT = r"""
const vm = require('vm');
const [quelle, fall] = process.argv.slice(-2);
const geoeffnet = [], eingefuegt = [];
let klick = null;
function link(href, target) {
  return { href, target, nextElementSibling: null,
           closest(sel) { return sel === 'a[target="_blank"]' && this.target === '_blank' ? this : null; },
           insertAdjacentElement(wo, k) { eingefuegt.push(k); this.nextElementSibling = k; } };
}
const ctx = {
  document: {
    addEventListener(art, f) { if (art === 'click') klick = f; },
    createElement() { return { classList: { contains: () => true }, setAttribute() {}, textContent: '' }; },
  },
  Office: { context: {
    requirements: { isSetSupported: (n, v) => fall !== 'ohne' && n === 'OpenBrowserWindowApi' && v === '1.1' },
    ui: { openBrowserWindow: (u) => { if (fall === 'wirft') throw new Error('kaputt'); geoeffnet.push(u); } },
  } },
};
vm.createContext(ctx);
vm.runInContext(quelle + '\nlinksImBrowser();', ctx);
const erg = { registriert: !!klick, geoeffnet, verhindert: [], hinweise: [] };
for (const a of [link('https://gw.firma.example/self?zeige=portal', '_blank'), link('https://gw.firma.example/self/hilfe', '_blank'),
                 link('https://gw.firma.example/self', ''), link('mailto:max@firma.example', '_blank')]) {
  let verhindert = false;
  if (klick) klick({ target: a, preventDefault() { verhindert = true; } });
  erg.verhindert.push(verhindert);
}
erg.hinweise = eingefuegt.map(k => k.textContent);
console.log(JSON.stringify(erg));
"""


def _funktion() -> str:
    s = SELF.read_text(encoding="utf-8")
    m = re.search(r"\n  function linksImBrowser\(\) \{.*?\n  \}\n", s, re.S)
    assert m, "linksImBrowser() fehlt in self.html"
    return m.group(0)


def _lauf(fall):
    if not shutil.which("node"):
        pytest.skip("node fehlt")
    r = subprocess.run(["node", "-e", SKRIPT, _funktion(), fall], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_outlook_windows_oeffnet_im_browser():
    erg = _lauf("mit")
    assert erg["geoeffnet"] == ["https://gw.firma.example/self?zeige=portal", "https://gw.firma.example/self/hilfe"]
    assert erg["verhindert"] == [True, True, False, False], "nur http(s)-Links mit neuem Fenster"
    assert erg["hinweise"] == ["(im Browser geöffnet)"] * 2


def test_ohne_anforderung_bleibt_der_link():
    erg = _lauf("ohne")
    assert not erg["registriert"] and erg["geoeffnet"] == []


def test_fehler_steht_am_link():
    erg = _lauf("wirft")
    assert erg["hinweise"][0] == "(ließ sich nicht öffnen: kaputt)"


def test_wird_im_aufgabenbereich_eingeschaltet():
    s = SELF.read_text(encoding="utf-8")
    assert "officeDesign(); linksImBrowser(); start();" in s
