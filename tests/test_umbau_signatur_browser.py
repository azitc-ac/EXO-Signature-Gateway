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
    # Ein früherer Test kann die Betriebsart „Add-in“ stehen lassen; darin baut das Gateway keinen Baustein.
    settings_store.update({"REINJECT_MODE": "graph_plus"})
    yield
    settings_store.update({"REINJECT_MODE": vorher.get("REINJECT_MODE")})
    settings_store.update({k: vorher.get(k) for k in (
        "WEBSITE_URL", "LOOP_HEADER", "SKIP_DUPLICATE_SIG", "SKIP_SIG_IN_THREAD",
        "SIGN_INTERNAL_ONLY_MAIL", "BAUSTEIN_INTERN_GATEWAY", "CUSTOM_TEMPLATE_VARS")})


def _sichtbar(pg, id_):
    return pg.evaluate("i => !!document.getElementById(i).getClientRects().length", id_)


def test_interne_auswahl_erscheint_mit_dem_schalter(seite):  # noqa: F811
    settings_store.update({"SIGN_INTERNAL_ONLY_MAIL": False, "BAUSTEIN_INTERN_GATEWAY": False})
    pg = seite(PFAD, breite=1280)
    assert not _sichtbar(pg, "intern-behaelt")
    pg.check("#sign-internal-only")
    assert _sichtbar(pg, "intern-behaelt") and _sichtbar(pg, "regel-bedingung-pruefen")
    pg.uncheck("#sign-internal-only")
    assert not _sichtbar(pg, "intern-behaelt")
    pg.context.close()


def test_quelle_der_internen_signatur_wird_gespeichert(seite):  # noqa: F811
    settings_store.update({"SIGN_INTERNAL_ONLY_MAIL": False, "BAUSTEIN_INTERN_GATEWAY": False, "BAUSTEIN_SIG_GATEWAY": True})
    pg = seite(PFAD, breite=1280)
    assert "Interne Signatur: Add-in ·" in pg.inner_text("#bq-stand") and not pg.is_visible("#bq-luecken"), "die interne allein ist keine Warnung wert"
    pg.check("#bq-intern-gateway")
    assert _sichtbar(pg, "intern-behaelt"), "das Gateway bearbeitet jetzt interne Mails"
    pg.click("#bq-btn")
    pg.wait_for_function("document.getElementById('bq-result').dataset.zustand === 'fertig'")
    assert settings_store.get("BAUSTEIN_INTERN_GATEWAY") is True and "Interne Signatur: Add-in und Gateway" in pg.inner_text("#bq-stand")
    # Abschalten fragt nach, wie bei den anderen Bausteinen.
    pg.uncheck("#bq-intern-gateway")
    pg.click("#bq-btn")
    assert "Interne Signatur nur noch vom Add-in?" in pg.inner_text("#bq-rueckfrage")
    pg.click("#bq-abbrechen")
    assert pg.is_checked("#bq-intern-gateway") and _sichtbar(pg, "intern-behaelt") and settings_store.get("BAUSTEIN_INTERN_GATEWAY") is True
    pg.context.close()


def test_verweis_klappt_die_erweiterten_einstellungen_auf(seite):  # noqa: F811
    pg = seite(PFAD, breite=1280)
    assert not _sichtbar(pg, "intern-vor-antwort")
    pg.click("a[href='#interne-mails-erweitert']")
    pg.wait_for_function("document.getElementById('intern-vor-antwort').getClientRects().length > 0")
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


@pytest.mark.parametrize("knopf, feld, schluessel", [
    ("signatur-btn", "kette-behaelt", "KETTE_BEHAELT"), ("intern-btn", "sign-internal-only", "SIGN_INTERNAL_ONLY_MAIL"),
    ("weitere-btn", "sent-items", "SENT_ITEMS_UPDATE")])
def test_jede_karte_speichert_nur_ihre_felder(seite, knopf, feld, schluessel):  # noqa: F811
    vorher = settings_store.get(schluessel)
    pg = seite(PFAD, breite=1280)
    gesendet = []
    pg.on("request", lambda r: gesendet.append(json.loads(r.post_data)) if r.method == "POST" and r.url.endswith("/settings") else None)
    if pg.locator(f"#{feld}").get_attribute("type") == "checkbox":
        pg.set_checked(f"#{feld}", not vorher)
    else:
        pg.select_option(f"#{feld}", "beide")
    offen = pg.evaluate("['signatur-btn','intern-btn','weitere-btn'].filter(i => !document.getElementById(i).disabled)")
    assert offen == [knopf]
    pg.click(f"#{knopf}")
    pg.wait_for_function("i => document.getElementById(i + '-result').dataset.zustand === 'fertig'", arg=knopf)
    assert len(gesendet) == 1 and settings_store.get(schluessel) != vorher
    pg.context.close()
    settings_store.update({schluessel: vorher})


def test_abgelehntes_speichern_nennt_den_grund_neben_dem_knopf(seite):  # noqa: F811
    pg = seite(PFAD, breite=1280, vorher=lambda p: p.route("**/settings", lambda r: r.fulfill(
        status=400, content_type="application/json", body='{"error": "Wert nicht erlaubt"}') if r.request.method == "POST" else r.continue_()))
    pg.set_checked("#sent-items", not pg.is_checked("#sent-items"))
    pg.click("#weitere-btn")
    pg.wait_for_function("document.getElementById('weitere-btn-result').textContent.includes('Wert nicht erlaubt')", timeout=4000)
    pg.context.close()
