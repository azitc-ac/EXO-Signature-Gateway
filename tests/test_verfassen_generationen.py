"""Verfassen-Add-in: EIN Skript läuft unter jedem Manifest, das ein Postfach noch hat.

Outlook übernimmt ein neues Manifest je Postfach bis zu drei Tage später, das Skript dagegen sofort. Was das Skript
aus dem Manifest benutzt (Bilder, Funktionsnamen), muss deshalb in jeder Generation im Feld vorhanden sein.
Die Dateien in daten/manifeste stammen aus den Generatoren der jeweiligen Fassung, nicht von Hand.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import addin_umstieg
import settings_store
from webui.routen import addin as ad
from webui.routen import addin_verfassen as av

BASE, HOST = "https://gw.firma.at", "gw.firma.at"
HIER = Path(__file__).resolve().parent
STATIC = HIER.parent / "app" / "webui" / "static"
ALT = ("1.11.59", "1.17.18")


def _bauen(gen: int, monkeypatch) -> str:
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"GATEWAY_NAME": "EXO Signature Gateway"}.get(k, d))
    return av._verfassen_bauen(BASE, HOST, av.addin_id(HOST), ad._manifest_texte(gen=gen))[0]


@pytest.fixture
def generationen(monkeypatch) -> dict[str, str]:
    alt = {v: (HIER / "daten" / "manifeste" / f"verfassen-{v}.xml").read_text(encoding="utf-8") for v in ALT}
    return {**alt, "heute": _bauen(1, monkeypatch), "neu": _bauen(2, monkeypatch)}


def _bilder(xml: str) -> set[str]:
    return set(re.findall(r'<bt:Image id="([^"]+)"', xml))


def vertragsbruch(skript: str, generationen: dict[str, str]) -> list[str]:
    fehler = []
    m = re.search(r"HINWEIS_BILD = (\[[^\]]*\]|'[^']*')", skript)
    rangfolge = re.findall(r"'([^']+)'", m.group(1)) if m else []
    funktionen = set(re.findall(r"Office\.actions\.associate\('(\w+)'", skript))
    if not rangfolge or not funktionen:
        return ["Muster trifft das Skript nicht mehr"]
    for name, xml in generationen.items():
        if not set(rangfolge) & _bilder(xml):
            fehler.append(f"{name}: keins der Bilder {rangfolge} im Manifest")
        for f in sorted(set(re.findall(r'FunctionName="(\w+)"', xml)) - funktionen):
            fehler.append(f"{name}: Manifest ruft {f}, das Skript kennt es nicht")
    return fehler


def test_skript_passt_zu_jeder_generation(generationen):
    skript = (STATIC / "verfassen_ereignis.js").read_text(encoding="utf-8")
    assert vertragsbruch(skript, generationen) == []
    # Gegenproben: eine ID, die nur neuere Manifeste kennen; eine umbenannte Ereignisfunktion.
    assert [f.split(":")[0] for f in vertragsbruch(skript.replace("['verf16', 'icon16']", "'verf16'"), generationen)] == ["1.11.59"]
    assert len(vertragsbruch(skript.replace("associate('beimVerfassen'", "associate('anders'"), generationen)) == 4


def test_ausgeliefert_wird_die_heutige_generation(monkeypatch, generationen):
    monkeypatch.setattr(settings_store, "force_update", lambda d: None)
    xml = av.verfassen_manifest_xml(BASE)
    assert addin_umstieg.MANIFEST_GENERATION == 1 and "/g2/" not in xml and "exo.verf.btn" not in xml


def test_neue_generation_hat_genau_einen_knopf_und_dieselben_ereignisse(generationen):
    neu, heute = generationen["neu"], generationen["heute"]
    ET.fromstring(neu)
    # Reihenfolge laut Schema: FunctionFile vor den ExtensionPoints.
    assert re.search(r"<DesktopFormFactor>\s*<FunctionFile resid=\"laufzeitHtml\"/>\s*<ExtensionPoint", neu)
    assert neu.count('xsi:type="Button"') == 1 and "MessageComposeCommandSurface" not in neu.split("<MobileFormFactor>")[1]
    knopf = neu[neu.index("exo.verf.btn"):neu.index("</Control>")]
    assert re.findall(r'<bt:Image size="(\d+)" resid="verf(\d+)"', knopf) == [("16", "16"), ("32", "32"), ("80", "80")]
    ereignis = r'<LaunchEvent Type="(\w+)" FunctionName="(\w+)"'
    assert re.findall(ereignis, neu) == re.findall(ereignis, heute) and len(re.findall(ereignis, neu)) == 6
    for gleich in (r"<Id>[^<]+", r"<Permissions>[^<]+", r"<FormSettings>.*?</FormSettings>", r"<bt:Images>.*?</bt:Images>"):
        assert re.findall(gleich, neu, re.S) == re.findall(gleich, heute, re.S), gleich
    # Jede benutzte Ressource ist deklariert, jede deklarierte wird benutzt (Bilder benutzt auch das Skript).
    assert set(re.findall(r'resid="([^"]+)"', neu)) == set(re.findall(r'<bt:(?:Image|Url|String) id="([^"]+)"', neu))
    assert f'id="verfBereich" DefaultValue="{BASE}{ad.KNOPF_FORM_PFAD}"' in neu
    assert f'id="laufzeitJs" DefaultValue="{BASE}{av.LAUFZEIT_JS_G2}"' in neu
    assert f'id="laufzeitHtml" DefaultValue="{BASE}{av.LAUFZEIT_HTML_G2}"' in neu
    assert all(len(s) <= 125 for s in re.findall(r'<bt:String id="[^"]+" DefaultValue="([^"]*)"', neu))


def test_beide_pfade_liefern_dasselbe_skript_bis_auf_die_generation():
    from fastapi.testclient import TestClient
    from webui.app import app
    c = TestClient(app, base_url=BASE)
    eins, zwei = c.get(av.LAUFZEIT_JS), c.get(av.LAUFZEIT_JS_G2)
    assert eins.status_code == zwei.status_code == 200
    assert eins.text.count("var EXO_MANIFEST_GEN = 1;\n") == 1 and "EXO_MANIFEST_GEN = 2" not in eins.text
    assert eins.text.replace("var EXO_MANIFEST_GEN = 1;", "var EXO_MANIFEST_GEN = 2;") == zwei.text
    assert "no-store" in zwei.headers["cache-control"]
    assert f'src="{av.LAUFZEIT_JS_G2}"' in c.get(av.LAUFZEIT_HTML_G2).text
    assert f'src="{av.LAUFZEIT_JS}"' in c.get(av.LAUFZEIT_HTML).text
    erlaubt = c.get("/.well-known/microsoft-officeaddins-allowed.json").json()["allowed"]
    assert {BASE + av.LAUFZEIT_JS, BASE + av.LAUFZEIT_JS_G2} <= set(erlaubt)      # Classic: SSO nur für gelistete Skripte


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
@pytest.mark.parametrize("bekannt, gezeigt, versuche", [
    (["verf16"], "verf16", 1), (["icon16"], "icon16", 2), ([], None, 2)])
def test_hinweis_nimmt_das_bild_das_dieses_manifest_kennt(bekannt, gezeigt, versuche):
    js = f"""var bekannt = {json.dumps(bekannt)}, z = {{ n: 0, bild: null }};
    var Office = {{ MailboxEnums: {{ ItemNotificationMessageType: {{ InformationalMessage: 'i' }} }},
      context: {{ mailbox: {{ item: {{ notificationMessages: {{ replaceAsync: function (id, m, cb) {{
        z.n++; var ok = bekannt.indexOf(m.icon) >= 0; if (ok) z.bild = m.icon;
        cb({{ status: ok ? 'succeeded' : 'failed' }}); }} }} }} }} }} }};
    (0, eval)({json.dumps((STATIC / "addin_anmeldung.js").read_text(encoding="utf-8"))});
    ExoAnmeldung.hinweisSetzen('Text', 'k', ['verf16', 'icon16']); console.log(JSON.stringify(z));"""
    js = js.replace("var Office", "globalThis.Office")
    aus = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=20)
    assert aus.returncode == 0, aus.stderr
    assert json.loads(aus.stdout) == {"n": versuche, "bild": gezeigt}


@pytest.mark.parametrize("gen", [1, 2])
def test_abruf_meldet_die_generation_des_manifests(gen):
    from test_verfassen_rueckfall_js import _lauf, _signatur_abrufe
    p = _lauf(quelltext=f"var EXO_MANIFEST_GEN = {gen};" + av.handler_quelltext())
    (a,) = _signatur_abrufe(p)
    assert re.search(rf"&gen={gen}&ms=\d+", a["url"]), a["url"]
