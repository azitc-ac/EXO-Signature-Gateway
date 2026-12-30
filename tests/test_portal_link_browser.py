"""Vom Add-in „S/MIME-Optionen“ zu den eigenen Portal-Nachrichten: Der Link öffnet eine Seite nur mit der Liste, auch wenn sie leer ist."""
import re

import pytest

import settings_store
from test_endbenutzer_rueckmeldung import _self_kontext
from test_ui_browser import _office_nachbau, browser, seite, server  # noqa: F401

NACHRICHT = {"empfaenger": "kunde@extern.example", "betreff": "Angebot", "erstellt": "28.12.2026 10:00", "ablauf": "27.01.2027 10:00", "beendet": False,
             "gelesen": True, "beantwortet": False, "gelesen_am": "28.12.2026 11:00", "beantwortet_am": "",
             "verlauf": [{"zeit": "28.12.2026 10:00", "text": "Zum Lesen bereitgelegt", "detail": "", "falsch": False}]}


def _optionen_seite(an, monkeypatch):
    from fastapi.testclient import TestClient

    from webui.app import app
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: an if k == "SECURE_PORTAL_ENABLED" else echt(k, *a, **kw))
    return TestClient(app).get("/addin/senden/optionen").text


def test_link_nur_mit_portal(monkeypatch):
    mit = _optionen_seite(True, monkeypatch)
    assert re.search(r'<a href="/self\?zeige=portal" target="_blank" rel="noopener">Meine verschlüsselten Portal-Nachrichten</a>', mit)
    ohne = _optionen_seite(False, monkeypatch)
    assert "zeige=portal" not in ohne and "{PORTAL_LINK}" not in ohne


@pytest.fixture
def self_seite(seite):  # noqa: F811
    def oeffnen(anhang, nachrichten, breite=393, thema="light", gesamt=None):
        def vorher(pg):
            pg.context.route("**/api/self/context", lambda r: r.fulfill(json=_self_kontext()))
            pg.context.route("**/api/self/preview**", lambda r: r.fulfill(json={"oof_html": "<p>Text</p>"}))
            pg.context.route("**/api/self/portal", lambda r: r.fulfill(status=500, json={}) if nachrichten is None
                             else r.fulfill(json={"ok": True, "nachrichten": nachrichten, "gesamt": gesamt or len(nachrichten)}))
        pg = seite("/self" + anhang, breite=breite, thema=thema, vorher=vorher)
        pg.wait_for_selector("#portal-karte" if anhang else "#abw-stand b")
        pg.wait_for_timeout(300)
        return pg
    return oeffnen


def test_link_zeigt_nur_die_liste(self_seite):
    pg = self_seite("?zeige=portal", [NACHRICHT])
    assert "Angebot" in pg.inner_text("#portal-liste") and not pg.is_visible("#portal-leer")
    assert pg.inner_text("h1") == pg.title() == "Meine verschlüsselten Portal-Nachrichten"
    text = pg.inner_text("body")
    assert "Abwesenheit" not in text and "Vorschau" not in text and not pg.is_visible("#reiter-leiste"), text
    assert pg.evaluate("document.documentElement.scrollWidth") <= 393


def test_gekuerzte_liste_sagt_es(self_seite):
    assert not self_seite("?zeige=portal", [NACHRICHT]).is_visible("#portal-mehr")
    pg = self_seite("?zeige=portal", [NACHRICHT], gesamt=52)
    assert pg.inner_text("#portal-mehr") == "Hier stehen deine neuesten 1 von 52 Nachrichten."


@pytest.mark.parametrize("nachrichten, satz", [([], "noch keine Nachricht über das E-Mail-Portal"), (None, "gerade nicht geladen")])
def test_link_ohne_liste_sagt_warum(self_seite, nachrichten, satz):
    pg = self_seite("?zeige=portal", nachrichten)
    assert pg.is_visible("#portal-leer") and satz in pg.inner_text("#portal-leer")


def test_neben_der_abwesenheit_steht_nur_der_weg_zur_liste(self_seite):
    pg = self_seite("", [NACHRICHT])
    assert pg.is_visible("#portal-weg a") and "Angebot" not in pg.inner_text("body") and pg.query_selector("#portal-karte") is None
    assert pg.get_attribute("#portal-weg a", "href") == "/self?zeige=portal"
    for nachrichten in ([], None):
        assert not self_seite("", nachrichten).is_visible("#portal-weg")


def test_anmeldung_fuehrt_zur_liste_zurueck(browser, server):  # noqa: F811
    from webui.routen.anmeldung import _sicheres_ziel
    ctx = browser.new_context()
    _office_nachbau(ctx, mit_dialog=False, host="null", verzoegerung=10)
    pg = ctx.new_page()
    try:
        pg.goto(f"{server}/self?zeige=portal", wait_until="domcontentloaded")
        pg.wait_for_url(re.compile("/auth/login"), timeout=8000)
        assert pg.evaluate("ANMELDE_ZIEL") == "/self?zeige=portal" == _sicheres_ziel("/self?zeige=portal")
    finally:
        ctx.close()
