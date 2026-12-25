"""Seiten für Mitarbeiter am Telefon: Ablehnen fragt auf der Seite nach, Speichern bleibt in Sicht."""
from pathlib import Path

import pytest
from jinja2 import Environment, FileSystemLoader

from test_ui_browser import browser, server  # noqa: F401

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"


def _offen(browser, vorlage, breite=375, **werte):  # noqa: F811
    env = Environment(loader=FileSystemLoader(VORLAGEN), autoescape=True)
    ctx = browser.new_context(viewport={"width": breite, "height": 700}, has_touch=True, is_mobile=True)
    pg = ctx.new_page()
    gesendet = []

    def antworten(route):
        if route.request.method == "POST":
            gesendet.append(route.request.post_data)
            return route.fulfill(status=200, content_type="text/html", body="ok")
        if route.request.url.endswith("/seite"):
            return route.fulfill(status=200, content_type="text/html; charset=utf-8",
                                 body=env.get_template(vorlage).render(email="max@firma.at", token="t", **werte))
        return route.fulfill(status=404, body="")
    pg.route("**/*", antworten)
    pg.goto("http://seite.example/seite")
    return pg, gesendet


def test_ablehnen_fragt_ohne_browserfenster_nach(browser):  # noqa: F811
    pg, gesendet = _offen(browser, "einwilligung.html", zustand="frage", ca="Muster", firma="")
    pg.on("dialog", lambda d: pytest.fail("confirm() erscheint in Mail-Apps nicht verlässlich"))
    pg.click("#nein")
    assert pg.locator("#nein-frage").is_visible() and not pg.locator("#wahl").is_visible() and not gesendet
    pg.click("#nein-zurueck")
    assert pg.locator("#wahl").is_visible() and not pg.locator("#nein-frage").is_visible() and not gesendet
    pg.click("#nein")
    pg.click("#nein-ja")
    pg.wait_for_load_state()
    assert len(gesendet) == 1 and "antwort=nein" in gesendet[0]


@pytest.mark.parametrize("breite", [320, 375])
def test_karte_laesst_am_handy_platz_fuer_text(browser, breite):  # noqa: F811
    pg, _ = _offen(browser, "erneuerung_abwahl.html", breite, zustand="frage", ablauf="01.02.2027", ab="", anbieter="", firma="")
    assert pg.locator(".karte p").first.bounding_box()["width"] >= breite - 52
    assert "ja" not in (pg.locator("#abschalten").get_attribute("class") or ""), "Abschalten ist nicht der empfohlene Schritt"


class _Telefon:
    """Browser, dessen Fenster sich wie ein Telefon verhalten (Finger statt Maus)."""

    def __init__(self, browser):  # noqa: F811
        self._b = browser

    def new_context(self, **kw):
        return self._b.new_context(**{**kw, "has_touch": True, "is_mobile": True})


@pytest.mark.parametrize("breite", [320, 375])
def test_speichern_bleibt_am_handy_in_sicht_und_ziele_sind_gross(browser, server, breite):  # noqa: F811
    from test_ui_browser import _self_kontext, _self_seite
    ctx, pg = _self_seite(_Telefon(browser), server, _self_kontext(), breite, [])
    pg.set_viewport_size({"width": breite, "height": 560})
    pg.evaluate("window.scrollTo(0, 0)")
    pg.locator('input[name=status][value=alwaysEnabled]').check()
    sicht = pg.evaluate("innerHeight")
    for wahl in ("#speichern", "#speicher-hinweis"):
        k = pg.locator(wahl).bounding_box()
        assert 0 <= k["y"] and k["y"] + k["height"] <= sicht + 1, f"{wahl} liegt außer Sicht: {k}, Fenster {sicht}"
    assert "Noch nicht gespeichert" in pg.text_content("#speicher-hinweis")
    for wahl in ("#r-abw", "#r-sig", "#hilfe-oben", "#thema-knopf", "#speichern"):
        assert pg.locator(wahl).bounding_box()["height"] >= 43.5, wahl
    assert pg.evaluate("document.documentElement.scrollWidth") <= breite
    ctx.close()
