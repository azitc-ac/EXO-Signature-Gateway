"""Bild-IDs und Bild-Adressen des Verfassen-Manifests sind eigen und nie zuvor benutzt.

Microsoft Learn („Image element“): „To force the use of new icons on your end-user's computers, you must give
the new icons different URLs from the old ones.“ Teilen zwei Manifeste oder Fassungen dieselbe Bild-ID oder
Adresse, kann Classic Outlook in der Infoleiste das Standardzeichen statt des Bildes zeigen — kein Funktionstest sieht das.

Erzwungen wird hier: (1) keine Bild-ID und keine Bild-Adresse des Verfassen-Manifests kommt in einem anderen
Manifest oder in der Liste der je benutzten vor, (2) jede im Verfassen-Skript benutzte Bild-ID steht im
Manifest dieses Add-ins, (3) die neuen Adressen liefern das Bild ohne Cache-Control, die alten bleiben erreichbar.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import settings_store
from webui.routen import addin as ad
from webui.routen import addin_probe as ap
from webui.routen import addin_senden as asn
from webui.routen import addin_verfassen as av

BASE = "https://sig.example"
STATIC = Path(__file__).resolve().parent.parent / "app" / "webui" / "static"

# IDs und Adressen, die eine ausgelieferte Fassung je benutzt hat — im Verfassen-Manifest nie wieder.
VERBRAUCHT_ID = re.compile(r"^(icon\d+|(sammel|umschlag|verfassen|schloss|siegel|zahnrad|info)\d+)$")
VERBRAUCHT_URL = re.compile(r"/addin/(icon|symbol)/")


@pytest.fixture
def manifeste(monkeypatch):
    daten = {"ADDIN_BASE_URL": BASE}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", lambda d: daten.update(d))
    return {
        "verfassen": av.verfassen_manifest_xml(BASE),
        "andere": [ad.knopf_manifest_xml(BASE), ad.knopf_manifest_xml(BASE, lokal=True),
                   asn.senden_manifest_xml(BASE), asn.senden_testkopie_xml(BASE), ap.probe_manifest_xml(BASE)],
    }


def _ids(xml: str) -> set[str]:
    return set(re.findall(r'<bt:Image id="([^"]+)"', xml))


def _urls(xml: str) -> set[str]:
    return (set(re.findall(r'<bt:Image id="[^"]+" DefaultValue="([^"]+)"', xml))
            | set(re.findall(r'<(?:IconUrl|HighResolutionIconUrl) DefaultValue="([^"]+)"', xml)))


def verstoesse(verfassen: str, andere: list[str]) -> list[str]:
    fehler = []
    for i in sorted(_ids(verfassen)):
        if VERBRAUCHT_ID.match(i):
            fehler.append(f"Bild-ID {i} wurde schon einmal benutzt")
        if any(i in _ids(x) for x in andere):
            fehler.append(f"Bild-ID {i} steht auch in einem anderen Manifest")
    for u in sorted(_urls(verfassen)):
        if VERBRAUCHT_URL.search(u):
            fehler.append(f"Adresse {u} gehört zu einer älteren Fassung")
        if any(u in _urls(x) for x in andere):
            fehler.append(f"Adresse {u} steht auch in einem anderen Manifest")
    return fehler


def test_verfassen_bilder_sind_eigen_und_neu(manifeste):
    xml = manifeste["verfassen"]
    assert _ids(xml) == {"verf16", "verf32", "verf80"}
    assert len(_urls(xml)) == 4 and all("/addin/bild/v2/verfassen/" in u for u in _urls(xml))
    assert verstoesse(xml, manifeste["andere"]) == []


def test_gegenprobe_alte_id_adresse_und_doppelte_werden_erkannt(manifeste):
    xml, andere = manifeste["verfassen"], manifeste["andere"]
    assert any("icon16" in f and "schon einmal" in f for f in verstoesse(xml.replace('"verf16"', '"icon16"'), andere))
    assert any("älteren" in f for f in verstoesse(
        xml.replace(f"{BASE}/addin/bild/v2/verfassen/16.png", f"{BASE}/addin/icon/16.png"), andere))
    # dieselbe ID in einem anderen Manifest (z. B. kopiert)
    assert any("anderen Manifest" in f for f in verstoesse(xml, andere + [xml.replace("<Id>", "<Id>x")]))
    # dieselbe Adresse in einem anderen Manifest
    fremd = andere[2].replace(f"{BASE}/addin/bild/v2/", f"{BASE}/addin/bild/v2/") + \
        f'\n<bt:Image id="zz1" DefaultValue="{BASE}/addin/bild/v2/verfassen/16.png"/>'
    assert any("Adresse" in f and "anderen" in f for f in verstoesse(xml, [fremd]))


JS_ID = re.compile(r"'(verf\d+)'")


def test_jede_im_skript_benutzte_bild_id_steht_im_verfassen_manifest(manifeste):
    benutzt = set(JS_ID.findall((STATIC / "verfassen_ereignis.js").read_text(encoding="utf-8")))
    assert benutzt, "verfassen_ereignis.js: keine Bild-ID gefunden — Muster oder Skript geändert?"
    assert benutzt <= _ids(manifeste["verfassen"]), sorted(benutzt - _ids(manifeste["verfassen"]))
    # Der gemeinsame Baustein erbt dem Verfassen-Add-in kein Symbol mehr und fällt nicht auf `icon16` zurück.
    anm = (STATIC / "addin_anmeldung.js").read_text(encoding="utf-8")
    assert "icon: bilder[0]," in anm and "'icon16'" not in anm


def test_gegenprobe_nicht_deklarierte_skript_id_faellt_auf(manifeste):
    benutzt = set(JS_ID.findall("hinweisSetzen(t, k, 'verf99')"))
    assert benutzt - _ids(manifeste["verfassen"]) == {"verf99"}


def test_neue_adressen_liefern_das_bild_ohne_cache_control_und_alte_bleiben_erreichbar():
    from fastapi.testclient import TestClient
    from webui.app import app
    c = TestClient(app)
    paare = {
        "/addin/bild/v2/verfassen/16.png": ad.befehl_png("verfassen", 16),
        "/addin/bild/v2/verfassen/64.png": ad.befehl_png("verfassen", 64),
        "/addin/bild/v2/verfassen/80.png": ad.befehl_png("verfassen", 80),
        "/addin/bild/v2/verfassen/999.png": ad.befehl_png("verfassen", 192),
        "/addin/icon/16.png": ad.befehl_png("verfassen", 16),                 # alte Adresse: Manifeste im Feld
        "/addin/symbol/schloss/16.png": ad.befehl_png("schloss", 16),
    }
    for pfad, soll in paare.items():
        r = c.get(pfad)
        assert r.status_code == 200 and r.headers["content-type"] == "image/png", pfad
        assert r.content == soll, pfad
        assert "cache-control" not in r.headers, pfad          # Learn: sonst ersetzt Office das Bild durch ein Standardbild
    assert c.get("/addin/bild/v2/verfassen/abc.png").status_code == 404
