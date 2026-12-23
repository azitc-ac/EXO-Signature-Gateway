"""Einrichtung, Erweitert, EXO-Ausfallschutz im Browser: Verweise, Sofort-Schalter, Passphrase-Feld."""
import json

import pytest

import config
import notbetrieb_schluessel
import settings_store
from test_ui_browser import browser, seite, server  # noqa: F401  (Fixtures)


@pytest.fixture
def einstellungen(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    settings_store.init()
    settings_store.update({"SETUP_COMPLETE": False, "NOTBETRIEB_AKTIV": True})


def test_gespeicherte_vorgabe_hakt_den_schritt_ab(einstellungen, seite):  # noqa: F811
    pg = seite("/setup#step-mode", breite=1200)
    klassen = "document.getElementById('step-mode').classList.contains('done')"
    assert pg.evaluate(klassen) is False
    with pg.expect_navigation(timeout=15000):
        pg.locator("#step-mode button", has_text="Modus speichern").click()
    assert pg.evaluate(klassen) is True


def test_smime_verweis_ist_nur_ein_link_wenn_der_schritt_da_ist(einstellungen, seite):  # noqa: F811
    # Der Schritt richtet sich nach der gespeicherten Wahl: Der Haken allein bringt weder Schritt noch Link.
    pg = seite("/setup#step-mode", breite=1200)
    link, schritt = pg.locator("#smime-verweis-link"), pg.locator("#step-smime")
    assert not link.is_visible() and not schritt.is_visible()
    pg.locator("#smime-enabled-wizard").check()
    assert not link.is_visible() and not schritt.is_visible()
    settings_store.update({"SMIME_ENABLED": True})
    pg = seite("/setup#step-mode", breite=1200)
    link, schritt = pg.locator("#smime-verweis-link"), pg.locator("#step-smime")
    assert link.is_visible() and schritt.is_visible()
    pg.locator("#smime-enabled-wizard").uncheck()
    assert not link.is_visible()


@pytest.mark.parametrize("feld,schluessel", [("graph-smtp-fallback", "GRAPH_SMTP_FALLBACK"),
                                             ("ident-graph", "IDENT_DELIVER_VIA_GRAPH")])
def test_haken_speichert_sofort_und_geht_bei_fehler_zurueck(einstellungen, seite, feld, schluessel):  # noqa: F811
    settings_store.update({"REINJECT_MODE": "graph"})
    pg = seite(("/settings/routing#" if feld == "graph-smtp-fallback" else "/relay?erweitert#") + feld, breite=1200)
    pg.wait_for_load_state("load")
    vorher = settings_store.get(schluessel)
    haken = pg.locator("#" + feld)
    pg.locator("#adv-cb-einstellungen").check()
    with pg.expect_response("**/settings"):
        haken.click()
    assert settings_store.get(schluessel) is not vorher
    pg.route("**/settings", lambda r: r.fulfill(status=400, content_type="application/json",
                                                body=json.dumps({"ok": False, "error": "abgelehnt"})))
    haken.click()
    pg.wait_for_function("([id, soll]) => document.getElementById(id).checked === soll",
                         arg=[feld, not vorher], timeout=5000)
    assert settings_store.get(schluessel) is not vorher


def test_passphrase_feld_erscheint_mit_dem_einrichten(einstellungen, seite):  # noqa: F811
    notbetrieb_schluessel.vergessen()
    pg = seite("/notbetrieb", breite=1200)
    feld = pg.locator("#nb-verschl-eingabe")
    assert not feld.is_visible()
    pg.locator("#nb-verschl-einrichten").click()
    feld.wait_for(state="visible", timeout=15000)
    assert pg.locator("#nb-verschl-passphrase").inner_text().strip()
    notbetrieb_schluessel.vergessen()
