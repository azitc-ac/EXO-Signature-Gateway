"""Jede App zeigt auf das Symbol ihrer Rolle — und das S/MIME-Manifest bleibt, wie es ist.

  sammel   = das komplette Zeichen des Gateways (favicon.svg: Umschlag, Unterschrift, Siegel, Schloss)
             → App „S/MIME-Optionen“ (Symbol der App und Gruppenkopf)
  umschlag = Umschlag mit Unterschrift, ohne Siegel und Schloss
             → Knopf-Add-in „Signatur & Abwesenheit“ (beide Fassungen) und Teams-App
  verfassen = Umschlag mit Unterschrift und rundem Abzeichen „Einfügen“ (Pfeil auf Linie)
             → Verfassen-Add-in (hinter /addin/icon/<n>.png) und Diagnose-Add-in

Das S/MIME-Manifest ist ein Event-Add-in: Jede Änderung seines Textes verlangt eine neue Zustimmung im
Admin Center und sperrt die Nutzer bis dahin. Ein Symbol wird deshalb NUR über die Bilddatei hinter der
Adresse getauscht, nie über das Manifest.
"""
from __future__ import annotations

import hashlib
import io
import re
import zipfile
from pathlib import Path

import pytest

import settings_store
from webui.routen import addin as ad
from webui.routen import addin_senden as asn

STATIC = Path(__file__).resolve().parent.parent / "app" / "webui" / "static"
BASE = "https://sig.example"
# Prüfsumme des S/MIME-Manifests (Basis https://sig.example, sonst Vorgaben) (ohne die Versionszeile).
# Rot heißt: das Manifest wurde geändert → neue Fassung UND Zustimmung der Administratoren nötig.
SENDEN_MANIFEST_SHA256 = {1: "7f070bcba0507e862f0d2df0f04a9c55b20fc49e7835c3b032bfc69841ea5f67",
                          2: "34f952f298eb5c3a8cf1453068ead4a3344ad96a46d60f88a386efbccc873870"}


@pytest.fixture
def einstellungen(monkeypatch):
    daten = {"ADDIN_BASE_URL": BASE}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))


def _symbole(xml: str) -> set[str]:
    """Namen der Bildordner unter /addin/symbol/<name>/, auf die das Manifest zeigt."""
    return set(re.findall(r"/addin/symbol/([a-z]+)/\d+\.png", xml))


def test_sammel_ist_das_komplette_zeichen_umschlag_ohne_siegel_und_schloss():
    assert (STATIC / "symbole" / "sammel.svg").read_bytes() == (STATIC / "favicon.svg").read_bytes()
    umschlag = (STATIC / "symbole" / "umschlag.svg").read_text(encoding="utf-8")
    assert "#b91c1c" not in umschlag and "#059669" not in umschlag          # weder Siegel noch Schloss
    assert "#fbbf24" in umschlag                                            # aber die Unterschrift


def test_s_mime_manifest_zeigt_auf_das_komplette_zeichen_und_bleibt_wortgleich(einstellungen, manifest_gen):
    xml = asn.senden_manifest_xml(BASE)
    assert f'<IconUrl DefaultValue="{BASE}/addin/symbol/sammel/32.png"/>' in xml
    assert "umschlag" not in _symbole(xml)
    # Die Fassung ist die Gateway-Version der letzten Änderung und gehört nicht zur Prüfsumme.
    ohne_fassung = re.sub(r"<Version>[^<]*</Version>", "<Version>X</Version>", xml)
    assert hashlib.sha256(ohne_fassung.encode()).hexdigest() == SENDEN_MANIFEST_SHA256[manifest_gen]


def test_knopf_manifeste_zeigen_auf_den_umschlag(einstellungen):
    for lokal in (False, True):
        xml = ad.knopf_manifest_xml(BASE, lokal=lokal)
        assert f'<IconUrl DefaultValue="{BASE}/addin/symbol/umschlag/32.png"/>' in xml, lokal
        assert "sammel" not in _symbole(xml), lokal                         # nie das komplette Zeichen


def test_teams_app_traegt_den_umschlag(einstellungen):
    paket, _ = ad.teams_app_paket(BASE)
    z = zipfile.ZipFile(io.BytesIO(paket))
    assert z.read("color.png") == ad.befehl_png("umschlag", 192)
    assert z.read("color.png") != ad.befehl_png("sammel", 192)


def test_beide_bilder_sind_unter_ihren_adressen_erreichbar():
    from fastapi.testclient import TestClient
    from webui.app import app
    c = TestClient(app)
    a = c.get("/addin/symbol/sammel/80.png")
    b = c.get("/addin/symbol/umschlag/80.png")
    assert a.status_code == b.status_code == 200 and a.content != b.content
    assert a.content == (STATIC / "symbol" / "80.png").read_bytes()         # = das gerenderte Zeichen des Gateways


def test_gegenprobe_falsches_symbol_wird_erkannt(einstellungen):
    xml = ad.knopf_manifest_xml(BASE).replace("/umschlag/", "/sammel/")
    assert "sammel" in _symbole(xml)



def test_verfassen_bild_liegt_hinter_der_unveraenderten_adresse():
    """Das Verfassen-Manifest zeigt weiter auf /addin/icon/<n>.png; dahinter liegt jetzt das eigene Symbol.
    Der Text des Manifests (und damit seine Fassung) bleibt unberührt."""
    import asyncio
    for angefragt, geliefert in ((16, 16), (32, 32), (64, 64), (80, 80), (128, 192), (999, 192)):
        r = asyncio.run(ad.addin_icon(f"{angefragt}.png"))
        assert r.body == ad.befehl_png("verfassen", geliefert), angefragt
    # eigenes Bild: weder der Umschlag noch das komplette Zeichen
    assert ad.befehl_png("verfassen", 32) not in (ad.befehl_png("umschlag", 32), ad.befehl_png("sammel", 32))
    svg = (STATIC / "symbole" / "verfassen.svg").read_text(encoding="utf-8")
    assert "#0369a1" in svg and "#b91c1c" not in svg           # Abzeichen ja, Siegel nein


def test_verfassen_symbole_ausserhalb_der_fassungsbildung_des_verfassen_add_ins():
    """Die Fassung des Verfassen-Add-ins hängt an static/symbol/<n>.png; die neuen Bilder liegen in symbole/."""
    quelle = ad._symbol_abdruck.__code__.co_names
    assert "befehl_png" not in quelle and "BEFEHL_NAMEN" not in quelle
