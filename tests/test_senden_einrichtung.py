"""Add-in „Senden & S/MIME“: Gegenstück in der Einrichtung (Abschnitt, Schalter, Aufgabe).

Geprüft wird der Abschnitt in der Einrichtung (Manifest-Adresse, Fassung), der Schalter der
Prüfung beim Senden samt Speicherweg und die Aufgabe, die bei eingeschalteter Prüfung auf das
fehlende Add-in im Admin Center hinweist.
"""
import re
from pathlib import Path

from test_addin_verteilung import T0, _uhr, stand  # noqa: F401

import abnahme
import addin_verteilung as av
import aufgaben
import settings_store
from webui.routen import addin_senden as asn

APP = Path(__file__).resolve().parent.parent / "app"
SETUP = (APP / "webui/templates/setup.html").read_text(encoding="utf-8")


def _offen(kennung):
    aufgaben.vergessen()
    return any(a["kennung"] == kennung for a in aufgaben.offene())


# ── Abschnitt und Schalter in der Einrichtung ────────────────────────────────────────────────

def test_abschnitt_zeigt_manifest_adresse_und_fassung():
    assert 'id="addin-senden"' in SETUP
    assert "manifest_zeile(addin_senden.url" in SETUP and "{{ addin_senden.fassung }}" in SETUP
    kontext = (APP / "webui/routen/setup.py").read_text(encoding="utf-8")
    assert '"/addin/senden/manifest.xml"' in kontext


def test_schalter_speichert_ueber_den_gemeinsamen_weg():
    """Der Schalter steht unter Einstellungen → Signatur und speichert sofort."""
    seite = (APP / "webui/templates/settings_signature.html").read_text(encoding="utf-8")
    m = re.search(r"async function saveSendenPruefung\(feld\) \{(.*?)\n\}", seite, re.S)
    assert m, "Umschalter fehlt"
    assert "savePartial({ SENDEN_PRUEFUNG_AKTIV: feld.checked }" in m.group(1)
    assert "feld.checked = !feld.checked" in m.group(1), "bei Fehlschlag muss der Haken zurück"
    assert 'id="senden-pruefung" onchange="saveSendenPruefung(this)"' in seite
    assert "{% if s.SENDEN_PRUEFUNG_AKTIV %}checked{% endif %}" in seite
    smime = (APP / "webui/templates/settings_smime.html").read_text(encoding="utf-8")
    assert 'id="senden-pruefung"' not in SETUP + smime, "der Schalter steht nur an einer Stelle"


def test_schluessel_ist_speicherbar():
    assert settings_store.DEFAULTS["SENDEN_PRUEFUNG_AKTIV"] is False
    angenommen, verworfen = settings_store.nur_bekannte({"SENDEN_PRUEFUNG_AKTIV": True})
    assert angenommen == {"SENDEN_PRUEFUNG_AKTIV": True} and not verworfen


# ── Abnahme und Aufgabe ──────────────────────────────────────────────────────────────────────

def test_ohne_schalter_entfaellt_die_pruefung(stand):
    assert abnahme._addin_senden_bereitgestellt()["zustand"] == abnahme.ENTFAELLT
    assert not _offen("addin-senden-bereitstellen")


def test_schalter_an_und_katalog_ohne_add_in_ist_eine_aufgabe(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    stand["SENDEN_PRUEFUNG_AKTIV"] = True
    av.katalog_gelesen("senden", "")
    p = abnahme._addin_senden_bereitgestellt()
    assert p["zustand"] == abnahme.OFFEN, p
    assert "S/MIME-Optionen" in p["zu_tun"]
    assert _offen("addin-senden-bereitstellen")


def test_schalter_an_und_add_in_im_katalog_ist_erledigt(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    stand["SENDEN_PRUEFUNG_AKTIV"] = True
    av.katalog_gelesen("senden", stand["_ADDIN_SENDEN_STAND"]["version"])
    assert abnahme._addin_senden_bereitgestellt()["zustand"] == abnahme.OK
    assert not _offen("addin-senden-bereitstellen")


def test_katalog_nie_gelesen_ist_unbekannt_und_keine_behauptung(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    stand["SENDEN_PRUEFUNG_AKTIV"] = True
    assert abnahme._addin_senden_bereitgestellt()["zustand"] == abnahme.UNBEKANNT


def test_pruefung_steht_in_der_abnahme():
    assert abnahme._addin_senden_bereitgestellt in abnahme.PRUEFUNGEN
    assert any(a.kennung == "addin-senden-bereitstellen" for a in aufgaben.AUFGABEN)
