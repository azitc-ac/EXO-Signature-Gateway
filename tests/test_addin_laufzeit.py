"""Gemessener Add-in-Code in Outlook (addin_laufzeit): Der Postfach-Status leitet
„aktuell“ nicht allein aus dem Manifest ab, sondern aus dem Code, den Outlook ausführt.

Geprüft:
* Der Abruf des Verfassen-Add-ins hält `js` je Postfach und Client fest — nur
  für betreute Postfächer, bereinigt, höchstens einmal je Tag.
* Einordnung gegen das Gateway ZUM ZEITPUNKT des Abrufs (nicht gegen heute),
  Zahlen als Tupel (1.15.9 < 1.15.10).
* Der Postfach-Status wird bei veraltetem Code zur Warnung — nie umgekehrt —
  und zeigt den gemessenen Stand.
* Die Einstellungsseite zählt die Postfächer mit veraltetem Code.

Testdaten erfunden (firma.at).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import addin_laufzeit as al
import health_check
import settings_store
from webui.routen import addin_verfassen as av

from test_addin_verfassen import _Req, _token, umgebung, rendern  # noqa: F401

PF = "erika@firma-test.example"
# Berechnet statt fest verdrahtet (tests/test_keine_zeitbomben); früh am Tag, damit +3 h am selben Tag bleibt.
T0 = datetime.now(timezone.utc).replace(hour=2, minute=0, second=0, microsecond=0)
WURZEL = Path(__file__).resolve().parent.parent


@pytest.fixture
def stand(umgebung, monkeypatch):
    import config
    monkeypatch.setattr(config, "VERSION", "1.15.87")
    return umgebung


# ── Einordnung ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("js, damals, heute, erwartet", [
    ("1.15.67", "1.15.84", "1.15.84", al.VERALTET),       # Client weit hinter dem Gateway
    ("1.15.67", "1.15.84", "1.15.90", al.VERALTET),       # bleibt veraltet, auch wenn das Gateway weiterzog
    ("1.15.84", "1.15.84", "1.15.84", al.AKTUELL),
    ("1.15.84", "1.15.84", "1.15.87", al.SEIT_UPDATE),    # nach dem Update nicht neu gemessen: weder ok noch alt
    ("1.15.9", "1.15.10", "1.15.10", al.VERALTET),        # Tupel, nicht Text („9“ > „10“)
    ("1.15.100", "1.15.99", "1.15.99", al.NEUER),
    ("", "1.15.84", "1.15.84", al.SEIT_UPDATE),           # unlesbar → kein Urteil
])
def test_einordnung(js, damals, heute, erwartet):
    assert al.lage(js, damals, heute) == erwartet


# ── Merken ───────────────────────────────────────────────────────────────────

def test_abruf_wird_je_postfach_und_client_gemerkt(stand):
    assert al.gesehen(PF, "PC", "1.15.67", T0, gateway="1.15.84")
    assert al.gesehen(PF, "OfficeOnline", "1.15.84", T0, gateway="1.15.84")
    zeilen = {z["client"]: z for z in al.stand_je_client(PF, T0)}
    assert zeilen["PC"]["js"] == "1.15.67" and zeilen["OfficeOnline"]["js"] == "1.15.84"
    assert [z["client"] for z in al.veraltet(PF, T0)] == ["PC"]


def test_fremdes_postfach_und_ohne_js_werden_nicht_gemerkt(stand):
    assert not al.gesehen("fremd@anderswo.example", "PC", "1.15.67", T0)
    assert not al.gesehen(PF, "PC", "", T0)
    assert not al.gesehen(PF, "PC", "abc", T0)
    with al._verbinden() as con:
        assert con.execute("SELECT COUNT(*) FROM laufzeit").fetchone()[0] == 0


@pytest.mark.parametrize("roh, sauber", [
    ("1.19.0-beta.2", "1.19.0-beta.2"), ("1.18.7", "1.18.7"), ("1.19.0-beta.2<x>", "1.19.0.2"),
    ("1.19.0-beta.", "1.19.0."), ("<b>1.2.3", "1.2.3"), (None, "")])
def test_gemeldete_beta_fassung_bleibt_erhalten(roh, sauber):
    assert al.fassung_bereinigt(roh) == sauber


@pytest.mark.parametrize("js, gateway, erwartet", [
    ("1.19.0-beta.2", "1.19.0-beta.2", al.AKTUELL), ("1.19.0-beta.9", "1.19.0-beta.10", al.VERALTET),
    ("1.19.0-beta.10", "1.19.0", al.VERALTET), ("1.18.1", "1.19.0-beta.1", al.VERALTET)])
def test_einordnung_mit_beta(js, gateway, erwartet):
    assert al.lage(js, gateway, gateway) == erwartet


def test_ein_schreibvorgang_je_tag_bei_gleichem_stand(stand):
    assert al.gesehen(PF, "PC", "1.15.67", T0, gateway="1.15.84")
    assert not al.gesehen(PF, "PC", "1.15.67", T0 + timedelta(hours=3), gateway="1.15.84")
    assert al.gesehen(PF, "PC", "1.15.84", T0 + timedelta(hours=3), gateway="1.15.84")   # Stand geändert
    assert al.gesehen(PF, "PC", "1.15.84", T0 + timedelta(days=1), gateway="1.15.84")    # nächster Tag


def test_neuer_stand_ersetzt_den_veralteten(stand):
    al.gesehen(PF, "PC", "1.15.67", T0, gateway="1.15.84")
    assert al.veraltet(PF, T0)
    al.gesehen(PF, "PC", "1.15.84", T0 + timedelta(minutes=5), gateway="1.15.84")
    assert not al.veraltet(PF, T0 + timedelta(minutes=5))


def test_alte_eintraege_verfallen_und_die_menge_ist_begrenzt(stand):
    al.gesehen(PF, "PC", "1.15.67", T0, gateway="1.15.84")
    assert al.stand_je_client(PF, T0 + timedelta(days=al.AUFBEWAHRUNG_TAGE + 1)) == []
    for i in range(al.MAX_CLIENTS + 3):
        al.gesehen(PF, f"Client{i}", "1.15.67", T0, gateway="1.15.84")
    assert len(al.stand_je_client(PF, T0)) == al.MAX_CLIENTS


def test_client_und_js_vom_client_werden_bereinigt(stand):
    al.gesehen(PF, "PC\nFAKE 200 OK<script>", "1.15.67; DROP", T0, gateway="1.15.84")
    z = al.stand_je_client(PF, T0)[0]
    assert z["client"] == "PCFAKE200OKscript" and z["js"] == "1.15.67"


# ── Abruf des Add-ins ────────────────────────────────────────────────────────

def test_signaturabruf_merkt_den_js_stand(stand, rendern):
    req = _Req("Bearer " + _token())
    req.query_params = {"client": "PC", "anlass": "start", "js": "1.15.67"}
    asyncio.run(av.verfassen_signatur(req))
    z = al.stand_je_client(PF)[0]
    assert (z["client"], z["js"], z["gateway"]) == ("PC", "1.15.67", "1.15.87")
    assert z["lage"] == al.VERALTET


def test_fehler_beim_merken_haelt_die_signatur_nicht_auf(stand, rendern, monkeypatch):
    def kaputt(*a, **k):
        raise RuntimeError("Speicher voll")
    monkeypatch.setattr(al, "gesehen", kaputt)
    req = _Req("Bearer " + _token())
    req.query_params = {"client": "PC", "js": "1.15.67"}
    r = asyncio.run(av.verfassen_signatur(req))
    assert r.status_code == 200


# ── Postfach-Status ──────────────────────────────────────────────────────────

def _ok():
    return health_check._make_result("ok", "1.11.59 — aktuell")


def test_status_wird_bei_veraltetem_code_zur_warnung(stand):
    al.gesehen(PF, "PC", "1.15.67", gateway="1.15.84")
    r = health_check._laufzeit_dazu(_ok(), PF)
    assert r["status"] == "warn"
    assert "PC 1.15.67" in r["detail"] and "1.15.84" in r["detail"] and "neu starten" in r["detail"]
    assert "— aktuell" not in r["detail"], "die alte OK-Aussage darf nicht neben der Warnung stehen"


def test_status_bleibt_ok_mit_gemessenem_stand_wenn_aktuell(stand):
    al.gesehen(PF, "PC", "1.15.87", gateway="1.15.87")
    r = health_check._laufzeit_dazu(_ok(), PF)
    assert r["status"] == "ok" and "PC 1.15.87" in r["detail"]


def test_status_ohne_messung_bleibt_unveraendert(stand):
    r = health_check._laufzeit_dazu(_ok(), PF)
    assert (r["status"], r["detail"]) == ("ok", "1.11.59 — aktuell") and "laufzeit" not in r


def test_schlechteres_ergebnis_wird_nicht_beschoenigt(stand):
    al.gesehen(PF, "PC", "1.15.67", gateway="1.15.84")
    r = health_check._laufzeit_dazu(health_check._make_result("error", "kaputt"), PF)
    assert r["status"] == "error"


def test_check_addins_reicht_die_adresse_durch(stand):
    """Strukturprobe: health_check ruft _check_addins mit der Postfachadresse auf — ohne sie
    bliebe die Messung ohne Wirkung."""
    quelle = (WURZEL / "app" / "health_check.py").read_text(encoding="utf-8")
    assert "email=email,\n                               laufzeit=_laufzeit," in quelle
    assert 'in_liste=None if err else data.get("in_liste")' in quelle, "Zuweisung je Postfach wird nicht weitergereicht"


# ── Einstellungsseite ────────────────────────────────────────────────────────

def test_uebersicht_zaehlt_nur_veraltete_postfaecher(stand):
    al.gesehen(PF, "PC", "1.15.67", gateway="1.15.84")
    al.gesehen(PF, "OfficeOnline", "1.15.84", gateway="1.15.84")
    u = al.uebersicht()
    assert u["postfaecher"] == 1 and [c["client"] for c in u["eintraege"][0]["clients"]] == ["PC"]
    al.gesehen(PF, "PC", "1.15.87", gateway="1.15.87")
    assert al.uebersicht()["postfaecher"] == 0
