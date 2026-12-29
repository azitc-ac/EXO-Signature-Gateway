"""„Verteilung prüfen“: fragt Exchange nur nach den Add-ins, nur für offene Postfächer, und schreibt nur deren Ergebnis fort."""
import subprocess
from pathlib import Path

import pytest

import addin_postfaecher as ap
import addin_verteilung as av
import exo_mailboxes
import gesundheit_store
import health_check
import settings_store
from test_addin_umstieg import A, B, anlage  # noqa: F401
from test_ui_browser import browser, seite, server  # noqa: F401

SOLL = [{"id": "v", "art": "verfassen", "version": "1.19.0"}, {"id": "s", "art": "senden", "version": "1.19.0"}]


@pytest.fixture
def lage(anlage, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(gesundheit_store, "_DB", tmp_path / "g.db")
    gesundheit_store._zuruecksetzen()
    monkeypatch.setattr(health_check, "_addin_soll", lambda: SOLL)
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    monkeypatch.setattr(exo_mailboxes, "ist_geteilt", lambda a: a.startswith("info"))
    ap._lauf.update(zustand="", geprueft=0, gesamt=0, text="")
    for art in ("verfassen", "senden"):
        av.katalog_gelesen(art, "1.19.0")
    for a in (A, B):
        gesundheit_store.schreiben({a: {"last_checked": "x", "overall": "error",
                                        "checks": {"dg_member": {"status": "error", "detail": "fehlt"}}}})
    yield anlage
    gesundheit_store._zuruecksetzen()


def _exchange(monkeypatch, fassungen):
    gefragt = []

    def batch(emails, nur_addins=False):
        assert nur_addins, "Verteilerliste und Rechte bleiben unberührt"
        gefragt.append(list(emails))
        return {e.lower(): {"addins": fassungen.get(e, {"v": "", "s": ""}), "error": None} for e in emails}
    monkeypatch.setattr(health_check, "_check_exo_batch_sync", batch)
    return gefragt


def _verteilt():
    addins = [{"art": s["art"], "name": "x", "fassung": "1.19.0"} for s in SOLL]
    return [(z["verteilt"], z["gesamt"]) for z in av.uebersicht(addins)["zeilen"]]


def test_ergebnis_steht_danach_in_der_spalte(lage, monkeypatch):
    gefragt = _exchange(monkeypatch, {A: {"v": "1.19.0", "s": "1.19.0"}, B: {"v": "1.17.14", "s": "1.19.0"}})
    ap._pruefen([A, B], 0)
    assert _verteilt() == [(1, 2), (2, 2)] and gefragt == [[A, B]]
    assert ap.stand()["zustand"] == "fertig" and "Geprüft um" in ap.stand()["text"] and "keine Fassung" not in ap.stand()["text"]
    e = gesundheit_store.holen(A)
    assert e["checks"]["dg_member"]["detail"] == "fehlt" and e["overall"] == "error" and e["last_checked"] == "x"
    assert ap.auswahl() == ([B], 0), "wer alles hat, wird nicht noch einmal gefragt"


def test_schweigt_exchange_steht_es_dabei(lage, monkeypatch):
    _exchange(monkeypatch, {A: {"v": "!429 zu viele Anfragen", "s": ""}})
    ap._pruefen([B], 0)
    assert "Bei 1 von 1 Postfächern nennt Exchange keine Fassung" in ap.stand()["text"]
    ap._pruefen([A], 4800)
    assert "antwortete Exchange nicht" in ap.stand()["text"] and "4800 weitere" in ap.stand()["text"]


def test_fehler_wird_gemeldet_und_aendert_nichts(lage, monkeypatch):
    monkeypatch.setattr(health_check, "_check_exo_batch_sync", lambda e, nur_addins: {x: {"error": "keine Anmeldung"} for x in e})
    ap._pruefen([A], 0)
    assert ap.stand()["zustand"] == "fehler" and "keine Anmeldung" in ap.stand()["text"]
    assert gesundheit_store.holen(A)["checks"].keys() == {"dg_member"}


def test_postfach_ohne_ergebnis_bekommt_keinen_halben_eintrag(lage):
    neu = "neu@firma.example"
    lage["MAILBOX_CONFIG"] = {**lage["MAILBOX_CONFIG"], neu: {"sig": True}}
    health_check.addins_uebernehmen([neu], {neu: {"addins": {"v": "1.19.0", "s": "1.19.0"}}})
    assert gesundheit_store.holen(neu) == {}


def test_grosse_umgebung_wird_begrenzt_und_geteilte_bleiben_aussen_vor(lage):
    lage["MAILBOX_CONFIG"] = {**{f"n{i}@firma.example": {"sig": True} for i in range(1000)}, "info@firma.example": {"sig": True}}
    emails, rest = ap.auswahl()
    assert (len(emails), rest) == (ap.HOECHSTENS, 1000 - ap.HOECHSTENS) and "info@firma.example" not in emails
    assert _verteilt()[0] == (0, 1000)


def test_abfrage_aendert_in_exchange_nichts(lage, monkeypatch, tmp_path):
    lage.update({"CLIENT_ID": "x", "TENANT_DOMAIN": "firma.example", "REINJECT_MODE": "graph_plus"})
    vorhanden = tmp_path / "vorhanden"
    vorhanden.touch()
    monkeypatch.setattr(health_check, "_AUTH_CERT_PATH", vorhanden)
    skripte = []

    def run(cmd, **k):
        skripte.append(Path(cmd[-1]).read_text(encoding="utf-8"))
        return subprocess.CompletedProcess(cmd, 1, "", "")
    monkeypatch.setattr(health_check.subprocess, "run", run)
    health_check._check_exo_batch_sync([A], nur_addins=True)
    health_check._check_exo_batch_sync([A])
    assert "$dgPruefen = [int]'0'" in skripte[0] and "$checkImap = [int]'0'" in skripte[0]
    assert "$checkImap = [int]'1'" in skripte[1]


@pytest.mark.parametrize("zustand, text", [("fertig", "Geprüft um 15:10 Uhr."), ("fehler", "Exchange ließ sich nicht abfragen: x")])
def test_knopf_zeigt_fortschritt_und_ergebnis(seite, monkeypatch, tmp_path, zustand, text):  # noqa: F811
    # Eigene Einstellungen: Der Aufbau der Seite merkt sich die Fassungen der Add-ins, das träfe sonst spätere Tests.
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {
        **settings_store.get_all(), "CLIENT_ID": "x", "TENANT_ID": "t", "TENANT_DOMAIN": "firma.example", "ADDIN_ENABLED": True,
        "ADDIN_BASE_URL": "https://gateway.firma.at"})
    zeile = {"art": "verfassen", "name": "V", "gateway": "1", "admin": "1", "status": "aktuell", "hinweis": "", "verteilt": 0, "gesamt": 6}
    abrufe = []

    def lauf(route):
        abrufe.append(route.request.method)
        fertig = len(abrufe) > 2
        zeile["verteilt"] = 1 if fertig else 0
        route.fulfill(json={"ok": True, "lauf": {"zustand": zustand if fertig else "laeuft", "geprueft": 3, "gesamt": 6,
                                                 "text": text if fertig else ""}})

    def vorher(pg):
        pg.route("**/api/setup/addin/postfaecher", lauf)
        pg.route("**/api/setup/addin/stand", lambda r: r.fulfill(json={"ok": True, "farbe": "aus", "text": "–"}))
        pg.route("**/api/setup/addin/uebersicht", lambda r: r.fulfill(json={
            "ok": True, "zeilen": [zeile], "noetig": 0, "unbekannt": 0, "gelesen": "29.12.2026 12:37"}))
    pg = seite("/setup#addin-hochladen", breite=1280, vorher=vorher)
    assert pg.inner_text("#addin-stand-btn") == "Verteilung prüfen"
    pg.click("#addin-stand-btn")
    pg.wait_for_function("document.getElementById('addin-pruef-ergebnis').textContent.includes('3 von 6 Postfächern geprüft')")
    pg.wait_for_function("t => document.getElementById('addin-pruef-ergebnis').textContent.includes(t)", arg=text)
    assert "1 / 6" in pg.inner_text("#addin-zeilen") and pg.is_enabled("#addin-stand-btn") and abrufe == ["POST", "GET", "GET"]
    assert pg.inner_text("#addin-gelesen") == "Stand des Admin Centers: 29.12.2026 12:37"
