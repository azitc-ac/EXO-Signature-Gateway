"""Einstellungen → Signatur im Browser: Aufklappen, Sprungziele, Speichern."""
import json

import pytest

from test_ui_browser import browser, seite, server  # noqa: F401  (Fixtures)

import settings_store

PFAD = "/settings/signature"


@pytest.fixture(autouse=True)
def eigene_datei(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    vorher = settings_store.get_all()
    yield
    settings_store.update({k: vorher.get(k) for k in (
        "WEBSITE_URL", "LOOP_HEADER", "SKIP_DUPLICATE_SIG", "SKIP_SIG_IN_THREAD",
        "SIGN_INTERNAL_ONLY_MAIL", "INTERN_OHNE_ADDIN", "CUSTOM_TEMPLATE_VARS")})


def _sichtbar(pg, id_):
    return pg.evaluate("i => !!document.getElementById(i).getClientRects().length", id_)


def test_interne_auswahl_erscheint_mit_dem_schalter(seite):  # noqa: F811
    settings_store.update({"SIGN_INTERNAL_ONLY_MAIL": False, "INTERN_OHNE_ADDIN": False})
    pg = seite(PFAD, breite=1280)
    assert not _sichtbar(pg, "intern-behaelt")
    pg.check("#sign-internal-only")
    assert _sichtbar(pg, "intern-behaelt") and _sichtbar(pg, "regel-bedingung-pruefen")
    pg.uncheck("#sign-internal-only")
    assert not _sichtbar(pg, "intern-behaelt")
    pg.context.close()


def test_verweis_klappt_die_erweiterten_einstellungen_auf(seite):  # noqa: F811
    pg = seite(PFAD, breite=1280)
    assert not _sichtbar(pg, "intern-ohne-addin")
    pg.click("a[href='#interne-mails-erweitert']")
    pg.wait_for_function("document.getElementById('intern-ohne-addin').getClientRects().length > 0")
    assert pg.is_checked("#adv-cb-einstellungen")
    pg.context.close()


@pytest.mark.parametrize("anker", ["eigene-variablen", "overrides", "variablen-uebersicht", "loop-kennung", "senden-pruefung"])
def test_adresse_mit_anker_zeigt_das_ziel(seite, anker):  # noqa: F811
    pg = seite(f"{PFAD}#{anker}", breite=1280)
    pg.wait_for_load_state("load")
    pg.wait_for_timeout(400)
    oben, hoehe = pg.evaluate("i => [document.getElementById(i).getBoundingClientRect().top, innerHeight]", anker)
    assert _sichtbar(pg, anker) and 0 < oben < hoehe
    pg.context.close()


def test_speichern_laesst_eine_eigene_kopfzeile_stehen(seite):  # noqa: F811
    settings_store.update({"LOOP_HEADER": "X-Firma-Sig", "WEBSITE_URL": ""})
    pg = seite(PFAD, breite=1280)
    pg.fill("#website-url", "https://www.firma.at")
    pg.click("#signatur-btn")
    pg.wait_for_function("document.getElementById('signatur-btn-result').dataset.zustand === 'fertig'")
    assert settings_store.get("WEBSITE_URL") == "https://www.firma.at"
    assert settings_store.get("LOOP_HEADER") == "X-Firma-Sig"
    pg.context.close()


@pytest.mark.parametrize("feld,name", [("skip-duplicate-sig", "SKIP_DUPLICATE_SIG"),
                                       ("skip-sig-in-thread", "SKIP_SIG_IN_THREAD")])
def test_schutzschalter_speichert_sofort_und_springt_bei_fehler_zurueck(seite, feld, name):  # noqa: F811
    settings_store.update({name: True})
    pg = seite(f"{PFAD}#technik", breite=1280)
    pg.uncheck(f"#{feld}")
    pg.wait_for_function(f"document.getElementById('{feld}-result').dataset.zustand === 'fertig'")
    assert settings_store.get(name) is False
    pg.route("**/settings", lambda r: r.fulfill(status=500, body="{}") if r.request.method == "POST" else r.continue_())
    pg.click(f"#{feld}")
    pg.wait_for_function(f"document.getElementById('{feld}-result').dataset.zustand === 'fehler'")
    assert not pg.is_checked(f"#{feld}") and settings_store.get(name) is False
    pg.context.close()


def test_neue_eigene_variable_ist_gleich_als_angabe_waehlbar(seite):  # noqa: F811
    settings_store.update({"CUSTOM_TEMPLATE_VARS": []})
    pg = seite(f"{PFAD}#eigene-variablen", breite=1280)
    pg.click("text=+ Zeile")
    pg.click("text=+ Variable hinzufügen")
    pg.fill(".cv-name", "vertreter")
    pg.click("#custom-vars-btn")
    pg.wait_for_function("document.querySelector('.or-var option[value=\"custom.vertreter\"]')")
    assert json.dumps(settings_store.get("CUSTOM_TEMPLATE_VARS")).count("vertreter") == 1
    pg.context.close()
