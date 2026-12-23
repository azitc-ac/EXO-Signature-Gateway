"""S/MIME-Seiten im Browser: sofort speichernde Schalter je Postfach, Bezugswege unter Erweitert, Add-in-Karte."""
import pytest

from test_ui_browser import browser, seite, server  # noqa: F401

import ca_backends
import settings_store
import smime_store

ADRESSE = "max@firma.at"
WEGE = [{"name": "assisted_manual", "label": "Selbst besorgen", "auto": False, "ready": True, "liest_postfach": False},
        {"name": "castle_acme", "label": "CASTLE", "auto": True, "ready": True, "liest_postfach": True},
        {"name": "castle_acme_staging", "label": "Testserver", "auto": True, "ready": True, "liest_postfach": True},
        {"name": "hub:a", "label": "Anbieter A", "auto": True, "ready": True, "hub": True, "umgebung": "prod",
         "preis_text": "19,90 €", "liest_postfach": True}]


@pytest.fixture
def postfach(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    werte = {"MAILBOX_CONFIG": {"g": {"primary": ADRESSE, "smime": True}}, "SMIME_AUTO_ENROLL_CA": "", "SMIME_OPT_AKTIV": False,
             "CA_USER_CONFIG": {ADRESSE: {"backend": "assisted_manual", "portal_url": "https://alt.example/"}}}
    for k, v in werte.items():
        monkeypatch.setitem(settings_store._data, k, v)
    monkeypatch.setattr(smime_store, "list_certs", lambda: [])

    async def wege():
        return [dict(w) for w in WEGE]
    monkeypatch.setattr(ca_backends, "list_backends_aktuell", wege)
    return lambda: settings_store.get("CA_USER_CONFIG")[ADRESSE]


def _offen(seite, **mehr):  # noqa: F811
    pg = seite("/smime", breite=mehr.pop("breite", 1280), **mehr)
    pg.locator(".smime-user .zeile-mehr").click()
    return pg


def test_schalter_speichert_sofort_ohne_halb_getippte_adresse(seite, postfach):  # noqa: F811
    pg = _offen(seite)
    knopf = pg.locator(".lc-portal-btn")
    assert knopf.is_disabled(), "nichts geändert, nichts zu speichern"
    pg.fill(".lc-portal", "https://halb")
    pg.check(".lc-notify")
    pg.locator(".lc-feld", has=pg.locator(".lc-notify")).locator(".lc-stand", has_text="gespeichert").wait_for()
    assert postfach()["notify_user"] is True and postfach()["portal_url"] == "https://alt.example/"
    assert knopf.is_enabled(), "die Adresse ist weiter offen"
    pg.fill(".lc-portal", "https://neu.example/")
    with pg.expect_response("**/api/smime/ca-config/**"):      # der Knopf ist schon während des Speicherns gesperrt
        knopf.click()
    pg.wait_for_function("document.querySelector('.lc-portal-btn').disabled")
    assert postfach()["portal_url"] == "https://neu.example/" and postfach()["notify_user"] is True


def test_abgelehntes_speichern_stellt_auswahl_und_schalter_zurueck(seite, postfach):  # noqa: F811
    pg = _offen(seite)
    pg.route("**/api/smime/ca-config/**", lambda r: r.fulfill(status=500, json={"detail": "Platte voll"}))
    pg.check(".lc-notify")
    pg.locator(".lc-stand", has_text="nicht gespeichert").wait_for()
    assert not pg.locator(".lc-notify").is_checked()
    pg.select_option(".lc-backend", "castle_acme")
    pg.locator(".lc-feld", has=pg.locator(".lc-backend")).locator(".lc-stand", has_text="Platte voll").wait_for()
    assert pg.locator(".lc-backend").input_value() == "assisted_manual"
    assert not pg.locator(".einwilligung").is_visible() and pg.locator(".lc-portal-row").is_visible()


def test_umstellen_zeigt_satz_und_einwilligung_passend_zum_weg(seite, postfach):  # noqa: F811
    pg = _offen(seite)
    assert not pg.locator(".einwilligung").is_visible()
    pg.select_option(".lc-backend", "castle_acme")
    pg.locator(".lc-stand", has_text="gespeichert").first.wait_for()
    assert postfach()["backend"] == "castle_acme"
    assert pg.locator(".einwilligung").is_visible() and "erst vertrauen" in pg.inner_text(".lc-satz")


def test_kostenpflichtiger_weg_bei_automatischer_erneuerung_fragt_nach(seite, postfach, monkeypatch):  # noqa: F811
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {ADRESSE: {"backend": "castle_acme", "auto_renew": True}})
    pg = _offen(seite)
    pg.evaluate("window.confirm = t => { window._frage = t; return false; }")
    pg.select_option(".lc-backend", "hub:a")
    assert "19,90 €" in pg.evaluate("window._frage")
    assert pg.locator(".lc-backend").input_value() == "castle_acme" and postfach()["backend"] == "castle_acme"


def test_automatisch_erneuern_mit_kosten_fragt_vorher(seite, postfach, monkeypatch):  # noqa: F811
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {ADRESSE: {"backend": "hub:a", "auto_renew": False}})
    pg = _offen(seite)
    pg.evaluate("window.confirm = t => { window._frage = t; return false; }")
    pg.locator(".lc-auto-renew").click()
    assert "19,90 €" in pg.evaluate("window._frage")
    assert not pg.locator(".lc-auto-renew").is_checked() and not postfach()["auto_renew"]
    pg.evaluate("window.confirm = () => true")
    pg.locator(".lc-auto-renew").click()
    pg.locator(".lc-stand", has_text="gespeichert").first.wait_for()
    assert postfach()["auto_renew"] is True


@pytest.mark.parametrize("pfad, feld", [("/smime", ".lc-backend"), ("/settings/smime", "#auto-enroll-weg")])
def test_testserver_nur_mit_erweiterten_einstellungen(seite, postfach, pfad, feld):  # noqa: F811
    pg = seite(pfad, breite=1280)
    werte = lambda: pg.evaluate("f => [...document.querySelector(f).options].map(o => o.value)", feld)
    vorher = pg.input_value(feld) if pfad != "/smime" else pg.evaluate("document.querySelector('.lc-backend').value")
    assert "castle_acme_staging" not in werte() and "castle_acme" in werte()
    pg.check("#adv-cb-einstellungen")
    assert "castle_acme_staging" in werte()
    pg.uncheck("#adv-cb-einstellungen")
    assert "castle_acme_staging" not in werte()
    assert pg.evaluate("f => document.querySelector(f).value", feld) == vorher


def test_gewaehlter_testserver_bleibt_sichtbar(seite, postfach, monkeypatch):  # noqa: F811
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {ADRESSE: {"backend": "castle_acme_staging"}})
    pg = _offen(seite)
    assert pg.locator(".lc-backend").input_value() == "castle_acme_staging"


def test_add_in_schalter_erst_nach_dem_einschalten(seite, postfach):  # noqa: F811
    pg = seite("/settings/smime", breite=1280)
    assert not pg.locator("#smime-opt-signieren").is_visible() and not pg.locator("#smime-ereignisse").is_visible()
    pg.check("#smime-opt-aktiv")
    pg.locator("#smime-opt-signieren").wait_for()
    pg.uncheck("#smime-opt-aktiv")
    pg.locator("#smime-opt-signieren").wait_for(state="hidden")


def test_portal_zeigt_firmenname_und_logo_ohne_erweitert(seite, postfach, monkeypatch):  # noqa: F811
    monkeypatch.setitem(settings_store._data, "SECURE_PORTAL_ENABLED", False)
    pg = seite("/settings/smime", breite=1280)
    assert not pg.locator("#portal-brand-name").is_visible()
    pg.check("#portal-enabled")
    assert pg.locator("#portal-brand-name").is_visible() and pg.get_by_text("Logo hochladen…").is_visible()
    assert not pg.locator("#portal-base-url").is_visible()


@pytest.mark.parametrize("ziel", ["enc-trigger", "smime"])
def test_verweis_auf_erweiterte_stelle_schaltet_sie_ein(seite, postfach, ziel):  # noqa: F811
    pg = seite("/settings/smime#" + ziel, breite=1280)
    assert pg.locator("#" + ziel).is_visible() and pg.locator("#adv-cb-einstellungen").is_checked()


@pytest.mark.parametrize("breite", [393, 1280])
def test_bezug_und_erneuerung_passt_in_die_breite(seite, postfach, breite):  # noqa: F811
    pg = _offen(seite, breite=breite)
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    rechts = pg.evaluate("""() => { const k = document.querySelector('.lifecycle-section'), r = k.getBoundingClientRect().right;
        return [...k.querySelectorAll('select, input, button')].filter(e => e.getClientRects().length)
            .filter(e => e.getBoundingClientRect().right > r).map(e => e.className); }""")
    assert rechts == []
