"""Produktion oder Test: bei jedem Hub-Anbieter sichtbar, vor jeder Bestellung bestätigt.

Invarianten:

1. `hub_catalog.umgebung()` ist die EINE Entscheidung: „test“ nur, wenn der Hub es
   sagt (`umgebung` oder `test`), sonst „prod“ — auch bei älterem Hub ohne Feld.
2. Die Beschriftung jedes Hub-Anbieters nennt die Umgebung; ein Test-Anbieter heißt
   nie wie ein kostenpflichtiger und trägt „[TEST]“ genau einmal.
3. `list_backends()` liefert `umgebung`, `umgebung_text` und `preis_text`, damit die
   Oberfläche den Bestelldialog füttern kann.
4. Alle drei Bestellwege (Einzel, Sammel, Standardbezugsweg) rufen den Dialog auch
   dann, wenn der Anbieter keinen Bedingungs-Link hat, und geben die Umgebung mit.
   Der Dialog nennt Produktion (kostenpflichtig) bzw. Test in Hinweis und Zustimmung.

Namen und Beträge sind Platzhalter.
"""
import re
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

import hub_catalog  # noqa: E402
from ca_backends import registry  # noqa: E402
from ca_backends.hub_provider import HubProviderBackend  # noqa: E402

PROD = {"id": "anbieter_a", "label": "Anbieter A S/MIME", "price_cents": 1990,
        "validity_months": 12, "available": True, "umgebung": "prod"}
TEST = {"id": "anbieter_a_test", "label": "Anbieter A S/MIME [TEST]", "price_cents": 0,
        "validity_months": 12, "available": True, "umgebung": "test", "test": True}


def _quelle(name):
    return (WURZEL / name).read_text(encoding="utf-8")


# ── 1. Entscheidung ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("anbieter,erwartet", [
    ({"umgebung": "test"}, "test"),
    ({"umgebung": "prod"}, "prod"),
    ({"test": True}, "test"),               # älterer Hub: nur das Feld `test`
    ({}, "prod"),                           # kein Feld: im Zweifel kostenpflichtig
    ({"umgebung": "TEST"}, "test"),
    (None, "prod"),
])
def test_umgebung_wird_entschieden(anbieter, erwartet):
    assert hub_catalog.umgebung(anbieter) == erwartet


# ── 2. Beschriftung ──────────────────────────────────────────────────────────

def test_prod_label_nennt_produktion_und_preis():
    label = HubProviderBackend(PROD).get_label()
    assert "Produktion (kostenpflichtig)" in label
    assert "19,90" in label and "[TEST]" not in label


def test_test_label_nennt_test_einmal_und_nie_produktion():
    label = HubProviderBackend(TEST).get_label()
    assert label.count("[TEST]") >= 1 and "nicht vertrauenswürdig" in label
    assert "Produktion" not in label and "kostenpflichtig" not in label
    # Heißt der Anbieter im Hub schon „[TEST]“, wird es nicht verdoppelt:
    assert label.split(" — ")[0].count("[TEST]") == 1


def test_test_label_ohne_test_im_namen_bekommt_praefix():
    label = HubProviderBackend(dict(TEST, label="Anbieter A S/MIME")).get_label()
    assert label.startswith("[TEST] Anbieter A S/MIME")


def test_vorschau_bleibt_sichtbar_neben_der_umgebung():
    label = HubProviderBackend(dict(PROD, preview=True)).get_label()
    assert "Produktion (kostenpflichtig)" in label and "Vorschau" in label


# ── 3. Liste für die Oberfläche ──────────────────────────────────────────────

def test_list_backends_liefert_umgebung_und_preis(monkeypatch):
    monkeypatch.setattr(hub_catalog, "enabled", lambda: [PROD, TEST])
    eintraege = {b["name"]: b for b in registry.list_backends() if b.get("hub")}
    p, t = eintraege["hub:anbieter_a"], eintraege["hub:anbieter_a_test"]
    assert p["umgebung"] == "prod" and p["preis_text"] == "19,90 €"
    assert "kostenpflichtig" in p["umgebung_text"]
    assert t["umgebung"] == "test" and t["preis_text"] == ""
    assert "nicht vertrauenswürdig" in t["umgebung_text"]


# ── 4. Bestellwege und Dialog ────────────────────────────────────────────────

def test_alle_drei_bestellwege_geben_die_umgebung_an_den_dialog():
    smime = _quelle("app/webui/templates/smime.html")
    einst = _quelle("app/webui/templates/settings_smime.html")
    # Einzel- und Sammelbestellung: Dialog auch ohne Bedingungs-Link, Umgebung mit
    assert "if (termsUrl || info.umgebung)" in smime
    assert "if (wegInfo.terms_url || wegInfo.umgebung)" in smime
    assert smime.count("bestellungBestaetigen(") == 2
    assert smime.count("_umgebungVon(") >= 3          # Definition + zwei Aufrufe
    # Standardbezugsweg: Option trägt die Umgebung, der Dialog bekommt sie
    assert 'data-umgebung="{{ b.umgebung' in einst
    assert "if (an && (terms || umgebung))" in einst
    assert "bestellungBestaetigen(" in einst and "'Zustimmen und einschalten', umgebung)" in einst
    # Kein Bestellweg ruft den Dialog ohne Umgebung (altes Verhalten) auf:
    assert "caBedingungenZeigen(" not in einst
    assert "await caBedingungenZeigen(" not in smime


def test_dialog_nennt_umgebung_in_hinweis_und_zustimmung():
    js = _quelle("app/webui/static/umgebung_dialog.js")
    assert "Produktion (kostenpflichtig)" in js and "[TEST]" in js
    assert "nicht vertrauenswürdig" in js
    assert "Ich bestelle in der Produktion" in js
    assert "caBedingungenZeigen(" in js               # baut auf der gemeinsamen Fassung auf
    assert "if (!umgebung) return ergebnis;" in js     # lokale Bezugswege unverändert


def test_dialogdatei_und_stile_sind_eingebunden():
    base = _quelle("app/webui/templates/base.html")
    assert "/static/umgebung_dialog.js" in base and "/static/umgebung.css" in base
    css = _quelle("app/webui/static/umgebung.css")
    assert '[data-theme="dark"] .umgebung-hinweis' in css
