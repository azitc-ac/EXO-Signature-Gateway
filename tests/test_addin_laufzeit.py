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
    tag = settings_store.ortsdatum(al.stand_je_client(PF)[0]["zuletzt"])[:6]
    # Die zweite Zahl ist die Gateway-Fassung am Tag der Meldung, nicht die heutige (hier 1.15.87).
    assert r["detail"] == (f"Manifest 1.11.59. Outlook (PC) führte am {tag} noch Code der Fassung 1.15.67 aus, das "
                           "Gateway hatte da schon 1.15.84. Outlook ganz beenden und neu starten."), r["detail"]
    assert "— aktuell" not in r["detail"], "die alte OK-Aussage darf nicht neben der Warnung stehen"


def test_status_nennt_je_outlook_datum_und_damalige_gateway_fassung(stand):
    jetzt = datetime.now(timezone.utc)
    al.gesehen(PF, "PC", "1.15.60", jetzt - timedelta(days=3), gateway="1.15.80")
    al.gesehen(PF, "Mac", "1.15.67", jetzt, gateway="1.15.84")
    d = health_check._laufzeit_dazu(_ok(), PF)["detail"]
    assert "Outlook (Mac)" in d and "1.15.67 aus, das Gateway hatte da schon 1.15.84." in d
    assert "Outlook (PC)" in d and "1.15.60 aus, das Gateway hatte da schon 1.15.80." in d
    assert d.count("Outlook ganz beenden und neu starten.") == 1, d


def test_status_ohne_manifestfassung_nennt_kein_manifest(stand):
    al.gesehen(PF, "PC", "1.15.67", gateway="1.15.84")
    r = health_check._laufzeit_dazu(health_check._make_result("info", "Exchange meldet dem Postfach keine Fassung"), PF)
    assert r["detail"].startswith("Exchange meldet dem Postfach keine Fassung. Outlook (PC) führte am ")


def test_testkopie_des_senden_add_ins_im_web_bleibt_beim_senden(stand):
    """„OfficeOnline-test-senden“ hat 24 Zeichen; gekürzt erschiene die Meldung beim Verfassen-Add-in."""
    al.gesehen(PF, "OfficeOnline" + al.TESTKOPIE + al.SENDEN, "1.15.87", gateway="1.15.87")
    assert al.stand_je_client(PF) == []
    assert [z["client"] for z in al.stand_je_client(PF, art="senden")] == ["OfficeOnline-test"]
    assert al.client_name("OfficeOnline-test") == "Web oder neues Outlook, Testkopie"


def test_status_bleibt_ok_mit_gemessenem_stand_wenn_aktuell(stand):
    al.gesehen(PF, "PC", "1.15.87", gateway="1.15.87")
    r = health_check._laufzeit_dazu(_ok(), PF)
    assert r["status"] == "ok" and "PC 1.15.87" in r["detail"]


@pytest.fixture
def heute(stand, monkeypatch):
    monkeypatch.setattr(al, "_gateway", lambda: "1.18.0")
    import addin_abbruch
    monkeypatch.setattr(addin_abbruch, "offener_fehler", lambda a: "")
    return addin_abbruch


def test_status_nennt_lauf_code_und_startzeit(heute):
    al.gesehen(PF, "PC", "1.18.0", gateway="1.18.0", start_ms="850")
    r = health_check._laufzeit_dazu(_ok(), PF)
    assert r["status"] == "ok" and r["detail"].startswith("Add-in läuft, Code aktuell, Startzeit 850 ms · ")


@pytest.mark.parametrize("ms, status", [("9999", "ok"), ("10000", "warn")])
def test_status_warnt_bei_auffaelliger_startzeit(heute, ms, status):
    al.gesehen(PF, "PC", "1.18.0", gateway="1.18.0", start_ms=ms)
    al.gesehen(PF, "OfficeOnline", "1.18.0", gateway="1.18.0", start_ms="200")      # der langsamste Client zählt
    r = health_check._laufzeit_dazu(_ok(), PF)
    assert r["status"] == status and (("startet aber langsam: 10,0 s (PC)" in r["detail"]) is (status == "warn"))


def test_status_warnt_nach_abbruch(heute, monkeypatch):
    al.gesehen(PF, "PC", "1.18.0", gateway="1.18.0", start_ms="850")
    monkeypatch.setattr(heute, "offener_fehler", lambda a: "Anmeldung kam nicht zustande")
    r = health_check._laufzeit_dazu(_ok(), PF)
    assert r["status"] == "warn" and "zuletzt abgebrochen: Anmeldung kam nicht zustande" in r["detail"]
    assert "läuft" not in r["detail"]


def test_seit_dem_update_ungenutztes_outlook_verdeckt_die_startzeit_nicht(heute):
    al.gesehen(PF, "PC", "1.18.0", gateway="1.18.0", start_ms="850")
    al.gesehen(PF, "OfficeOnline", "1.17.9", gateway="1.17.9", start_ms="20000")    # alte Messung zählt nicht mehr
    r = health_check._laufzeit_dazu(_ok(), PF)
    assert r["status"] == "ok" and r["detail"].startswith("Add-in läuft, Code aktuell, Startzeit 850 ms · ")
    assert "OfficeOnline 1.17.9" in r["detail"]


@pytest.mark.parametrize("gemessen", [True, False], ids=["vor dem Update", "nie"])
def test_abbruch_nach_dem_update_wird_gemeldet_auch_ohne_neue_messung(heute, monkeypatch, gemessen):
    """Wer abbricht, ruft nichts ab: Eine neue Messung gibt es dann nie."""
    if gemessen:
        al.gesehen(PF, "PC", "1.17.9", gateway="1.17.9", start_ms="850")
    assert "Add-in" not in health_check._laufzeit_dazu(_ok(), PF)["detail"].split("·")[0]
    monkeypatch.setattr(heute, "offener_fehler", lambda a: "Anmeldung kam nicht zustande")
    r = health_check._laufzeit_dazu(_ok(), PF)
    assert r["status"] == "warn" and r["detail"].startswith("Add-in zuletzt abgebrochen: ") and not r["detail"].endswith("· ")


def test_offener_fehler_endet_mit_dem_naechsten_abruf(stand, monkeypatch):
    import addin_abbruch as ab
    monkeypatch.setattr(ab, "_bekannt", lambda a: True)
    art = sorted(ab.FEHLER)[0]
    ab.merken(PF, art, "Anmeldung", angemeldet=True)
    assert ab.offener_fehler(PF) and not ab.offener_fehler("andere@firma.at")
    ab.erledigt(PF)
    assert ab.offener_fehler(PF) == ""


# ── Generation des Manifests ─────────────────────────────────────────────────

def test_generation_zaehlt_je_postfach_erst_wenn_jeder_client_umgestellt_ist(stand):
    al.gesehen(PF, "PC", "1.18.0", T0, gen="2")
    al.gesehen(PF, "OfficeOnline", "1.18.0", T0)                       # ohne Angabe: altes Manifest
    al.gesehen(PF, "PC" + al.SENDEN, "1.18.0", T0)                     # anderes Add-in, zählt nicht
    g = al.generationen(2, T0)
    assert g == {"aktiv": 1, "umgestellt": 0, "ohne": [{"adresse": PF, "clients": ["OfficeOnline"]}],
                 "gemeldet": 1, "erste": T0.isoformat()}
    al.gesehen(PF, "OfficeOnline", "1.18.0", T0, gen="2")              # am selben Tag: der Wechsel wird geschrieben
    g = al.generationen(2, T0 + timedelta(hours=1))
    assert (g["aktiv"], g["umgestellt"], g["ohne"]) == (1, 1, [])
    assert al.generationen(2, T0 + timedelta(days=al.AUFBEWAHRUNG_TAGE, seconds=1))["aktiv"] == 0
    assert al.generationen(2, T0 + timedelta(days=al.AUFBEWAHRUNG_TAGE))["aktiv"] == 1
    al.gesehen(PF, "PC", "1.18.0", T0 + timedelta(days=2), gen="2")
    assert al.generationen(2, T0 + timedelta(days=2))["erste"] == T0.isoformat()      # erste, nicht letzte Meldung


@pytest.mark.parametrize("gen, ms", [("2; DROP", "-5"), ("", ""), ("x", "1e9"), (None, None)])
def test_unlesbare_angaben_vom_client(stand, gen, ms):
    assert al.gesehen(PF, "PC", "1.18.0", T0, gen=gen, start_ms=ms)
    assert al.generationen(2, T0)["umgestellt"] == 0 and al.stand_je_client(PF, T0)[0]["start_ms"] is None


def test_startzeit_bleibt_bei_abruf_ohne_angabe(stand):
    al.gesehen(PF, "PC", "1.18.0", T0)
    al.gesehen(PF, "PC", "1.18.0", T0, start_ms="700")                 # erster Start nach einem anderen Ereignis
    al.gesehen(PF, "PC", "1.18.0", T0 + timedelta(days=1))
    assert al.stand_je_client(PF, T0 + timedelta(days=1))[0]["start_ms"] == 700


def test_bestehende_datenbank_bekommt_die_spalten(stand):
    """Update einer Installation: Die Tabelle ist da, die Spalten fehlen — kein Datenverlust."""
    import sqlite3
    al._DB.parent.mkdir(parents=True, exist_ok=True)
    al._DB.unlink(missing_ok=True)
    al._zuruecksetzen()
    con = sqlite3.connect(al._DB)
    con.execute(al._SCHEMA[0])
    con.execute("INSERT INTO laufzeit VALUES (?,?,?,?,?)", (PF, "PC", "1.17.0", "1.17.0", T0.isoformat()))
    con.commit()
    con.close()
    assert al.stand_je_client(PF, T0)[0]["js"] == "1.17.0"
    assert al.generationen(2, T0)["ohne"] == [{"adresse": PF, "clients": ["PC"]}]
    al._zuruecksetzen()                                                # zweiter Start: nichts doppelt
    assert al.generationen(2, T0)["aktiv"] == 1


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
    assert "1.15.67 aus, das Gateway hatte da schon 1.15.84." in u["eintraege"][0]["clients"][0]["satz"]
    al.gesehen(PF, "PC", "1.15.87", gateway="1.15.87")
    assert al.uebersicht()["postfaecher"] == 0


def test_uebersicht_nennt_die_adresse_statt_der_kennung(stand, monkeypatch):
    """Gespeichert ist unter der ExchangeGuid; damit kann niemand den Menschen dahinter finden."""
    import exo_mailboxes
    guid, weg, fremd = "11111111-2222-3333-4444-555555555555", "22222222-2222-3333-4444-555555555555", "33333333-2222-3333-4444-555555555555"
    echt = settings_store.get
    cfg = {guid: {"primary": "max@firma.at", "sig": True}, weg: {"primary": "frueher@firma.at"}, fremd: {"primary": "nie@firma.at"}}
    monkeypatch.setattr(settings_store, "get", lambda k, *a: cfg if k == "MAILBOX_CONFIG" else echt(k, *a))
    for a in ("max@firma.at", "frueher@firma.at", "nie@firma.at"):
        assert al.gesehen(a, "PC-senden", "1.15.67")
    del cfg[weg], cfg[fremd]                              # inzwischen nicht mehr aktiviert
    monkeypatch.setattr(exo_mailboxes, "_cache", [{"guid": weg, "primary": "umbenannt@firma.at", "addresses": []}])
    assert {z["adresse"] for z in al.uebersicht()["eintraege"]} == {"max@firma.at", "umbenannt@firma.at", fremd}


def test_meldung_nennt_uhrzeit_und_ip(stand):
    wann = T0.replace(hour=3, minute=7)
    assert al.gesehen(PF, "PC-senden", "1.15.67", jetzt=wann, ip="203.0.113.7")
    satz = al.uebersicht(jetzt=wann)["eintraege"][0]["clients"][0]["satz"]
    assert satz.endswith(f"Gemeldet um {settings_store.ortszeit(wann)[11:16]} von der IP-Adresse 203.0.113.7."), satz
    for bestand in (None, al.bestand_laden(jetzt=wann)):
        assert al.stand_je_client(PF, jetzt=wann, art="senden", bestand=bestand)[0]["ip"] == "203.0.113.7"
    # Neue Meldung von anderswo: Es gilt die letzte.
    assert al.gesehen(PF, "PC-senden", "1.15.68", jetzt=wann, ip="2001:db8::7")
    assert "2001:db8::7" in al.uebersicht(jetzt=wann)["eintraege"][0]["clients"][0]["satz"]


def test_datenbank_ohne_ip_spalte_wird_ergaenzt(stand):
    import sqlite3
    con = sqlite3.connect(al._DB)
    con.execute("CREATE TABLE laufzeit (postfach TEXT NOT NULL, client TEXT NOT NULL, js TEXT NOT NULL, gateway TEXT NOT NULL, "
                "zuletzt TEXT NOT NULL, gen INTEGER NOT NULL DEFAULT 1, start_ms INTEGER, PRIMARY KEY (postfach, client)) WITHOUT ROWID")
    con.execute("INSERT INTO laufzeit (postfach, client, js, gateway, zuletzt) VALUES (?,?,?,?,?)", (PF, "PC", "1.15.67", "1.15.84", al._jetzt().isoformat()))
    con.commit()
    con.close()
    al._zuruecksetzen()
    satz = al.uebersicht()["eintraege"][0]["clients"][0]["satz"]
    assert "Gemeldet" not in satz and "1.15.67" in satz


@pytest.mark.parametrize("datei, stelle", [("addin_verfassen.py", 'q.get("js")'), ("addin_senden.py", 'request.query_params.get("js")')])
def test_beide_add_ins_melden_die_ip(datei, stelle):
    q = (WURZEL / "app/webui/routen" / datei).read_text(encoding="utf-8")
    i = q.index("addin_laufzeit.gesehen")
    assert stelle in q[i:i + 300] and 'ip=client_ip(request, "")' in q[i:i + 300]


def test_das_senden_add_in_heisst_nicht_wie_sein_speicherplatz():
    assert al.client_name("PC-senden") == "PC, Add-in „Senden & S/MIME“"
    assert al.client_name("OfficeOnline-test-senden") == "Web oder neues Outlook, Testkopie, Add-in „Senden & S/MIME“"
    assert al.abhilfe("OfficeOnline-senden") == al.abhilfe("OfficeOnline") and al.client_name("PC") == "PC"
