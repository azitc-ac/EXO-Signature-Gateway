"""EXO-Ausfallschutz und SMTP-Relay im Browser: Reiter, Anker, aufklappbare Bereiche."""
import json

import pytest

import config
import notbetrieb
import notbetrieb_schluessel
import settings_store
from test_ui_browser import browser, seite, server  # noqa: F401  (Fixtures)


@pytest.fixture(autouse=True)
def einstellungen(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    settings_store.init()
    settings_store.update({"SETUP_COMPLETE": True, "NOTBETRIEB_AKTIV": True})
    notbetrieb_schluessel.vergessen()
    yield
    notbetrieb_schluessel.vergessen()


def _offen(pg):
    return pg.evaluate("() => ['ernstfall', 'vorbereiten'].filter(n => !document.getElementById('nb-teil-' + n).hidden)")


@pytest.mark.parametrize("breite", [1200, 393])
def test_reiter_wechseln_und_bleiben_beim_neuladen(seite, breite):  # noqa: F811
    fehler = []
    pg = seite("/notbetrieb", breite=breite, vorher=lambda p: p.on("pageerror", lambda e: fehler.append(str(e))))
    assert _offen(pg) == ["vorbereiten"]
    pg.click("#ernstfall")
    assert _offen(pg) == ["ernstfall"] and pg.locator("#nb-ausrufen-btn").is_visible()
    assert pg.get_attribute("#ernstfall", "aria-selected") == "true"
    pg.reload(wait_until="domcontentloaded")
    assert _offen(pg) == ["ernstfall"]
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    assert not fehler, fehler


@pytest.mark.parametrize("anker,reiter", [("nb-verschl-karte", "vorbereiten"), ("nb-teams-app", "vorbereiten"),
                                          ("nb-fenster-karte", "vorbereiten"), ("nb-zurueck-karte", "ernstfall"),
                                          ("nb-eingang-karte", "vorbereiten")])
def test_anker_oeffnet_reiter_und_ziel(seite, anker, reiter):  # noqa: F811
    pg = seite(f"/notbetrieb#{anker}", breite=1200)
    pg.wait_for_load_state("load")
    assert _offen(pg) == [reiter]
    pg.locator(f"#{anker}").wait_for(state="visible", timeout=5000)
    # Auch von der schon offenen Seite aus, aus dem anderen Reiter und ein zweites Mal.
    for _ in range(2):
        pg.click("#ernstfall" if reiter == "vorbereiten" else "#vorbereiten")
        assert not pg.locator(f"#{anker}").is_visible()
        pg.evaluate("a => { location.hash = a; }", anker)
        pg.locator(f"#{anker}").wait_for(state="visible", timeout=5000)
        pg.wait_for_function("a => { const r = document.getElementById(a).getBoundingClientRect(); return r.top >= 0 && r.top < innerHeight; }",
                             arg=anker, timeout=5000)


def test_ausrufen_fragt_nach_und_bleibt_im_ernstfall(seite):  # noqa: F811
    pg = seite("/notbetrieb#ernstfall", breite=1200)
    gesendet = []
    pg.route("**/settings", lambda r: (gesendet.append(r.request.post_data_json), r.continue_()))
    pg.evaluate("() => { window.confirm = f => { window._frage = f; return false; }; }")
    pg.click("#nb-ausrufen-btn")
    assert "Notfall ausrufen? Post geht dann NICHT mehr an Exchange" in pg.evaluate("window._frage")
    pg.wait_for_timeout(200)
    assert not gesendet and settings_store.get("NOTBETRIEB_AUSGERUFEN") is not True
    pg.evaluate("() => { window.confirm = () => true; }")
    with pg.expect_navigation():
        pg.click("#nb-ausrufen-btn")
    assert gesendet == [{"NOTBETRIEB_AUSGERUFEN": True}]
    assert _offen(pg) == ["ernstfall"] and pg.get_attribute("#nb-lage", "data-lage") == "notfall"
    # Der Zustand öffnet den Reiter auch ohne Anker.
    pg.goto(pg.url.split("#")[0] + "?x=1", wait_until="domcontentloaded")
    assert _offen(pg) == ["ernstfall"]


def test_offene_post_steht_im_ernstfall_und_ueber_den_reitern(seite, monkeypatch):  # noqa: F811
    bestand = {**notbetrieb._bestand(), "lokal_offen": 3, "lokal_stau": 1}
    monkeypatch.setattr(notbetrieb, "_bestand", lambda: bestand)
    pg = seite("/notbetrieb", breite=1200)
    zeile = pg.locator("#nb-rueckstau")
    zeile.wait_for(state="visible")
    assert "1 Mail aus dem Notbetrieb noch nicht in Exchange" in zeile.inner_text()
    zeile.locator("a").click()
    pg.locator("#nb-zurueck-btn").wait_for(state="visible")
    assert "3 Mails noch nicht zurückgespielt" in pg.inner_text("#nb-zurueck-stand")
    pg.route("**/api/notbetrieb/zurueckspielen", lambda r: r.fulfill(json={"ok": True, "eingespielt": 3, "schon_da": 0, "fehler": 0}))
    pg.click("#nb-zurueck-btn")
    pg.wait_for_function("() => document.getElementById('nb-zurueck-msg').innerText.includes('3 eingespielt')")


def test_erweitert_zeigt_grenzwerte_und_abweichungen(seite):  # noqa: F811
    pg = seite("/notbetrieb", breite=1200)
    for s in ("#nb-eingang-karte", "#nb-abweichungen"):
        assert not pg.locator(s).is_visible(), s
    pg.check("#adv-cb-einstellungen")
    for s in ("#nb-eingang-grey", "#nb-regel-neu-btn"):
        assert pg.locator(s).is_visible(), s


def test_relay_bereiche_auf_knopfdruck(seite):  # noqa: F811
    pg = seite("/relay", breite=1200)
    for name, feld in (("neu", "#neu-ip"), ("lern", "#lern-bereiche")):
        assert not pg.locator(feld).is_visible()
        pg.click(f"#{name}-oeffnen")
        assert pg.locator(feld).is_visible() and pg.get_attribute(f"#{name}-oeffnen", "aria-expanded") == "true"
        pg.click(f"#{name}-oeffnen")
        assert not pg.locator(feld).is_visible()


def test_relay_laufender_lernmodus_steht_offen_da(seite):  # noqa: F811
    antwort = {"ok": True, "relay_an": True, "modus": "smtp", "submission_an": False, "geraete": [], "abgewiesen": [],
               "identitaeten": [], "lernmodus": {"aktiv": True, "rest_sek": 600, "bereiche": ["10.99.0.0/24"],
                                                 "extern_vorgabe": False, "max_minuten": 120}}
    pg = seite("/relay", breite=1200, vorher=lambda p: p.route(
        "**/api/relay/liste*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(antwort))))
    pg.locator("#lern-restzeit").wait_for(state="visible")
    assert "10 Minuten" in pg.inner_text("#lern-restzeit")
    pg.click("#lern-oeffnen")                        # zugeklappt bleibt zugeklappt, auch bei der nächsten Abfrage
    pg.evaluate("() => laden(false)")
    assert not pg.locator("#lern-restzeit").is_visible()
