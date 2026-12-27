"""Einstellungen → Mailfluss, Karte „Ausnahmen“: je Betriebsart nur, was dort wirkt; gewarnt wird nur bei einer gespeicherten
Ausnahme ohne Wirkung. Der Satz unter „Selbst zustellen“ nennt nur Zielserver, an die wirklich Post geht."""
import pytest

import abnahme
import aufgaben
import settings_store
from test_ui_browser import browser, seite, server  # noqa: F401
from test_umbau_gliederung_browser import _relay

ZIEL = {"id": "lokal", "host": "mail.firma.at", "port": 25}
ZWEI = {"id": "partner", "host": "mx.partner.example", "port": 25}
TENANT = "11111111-2222-3333-4444-555555555555"


@pytest.fixture
def karte(seite, monkeypatch):  # noqa: F811
    def _auf(modus, breite=1200, **stand):
        monkeypatch.setattr(settings_store, "reinject_mode", lambda: modus)
        monkeypatch.setitem(settings_store._data, "REINJECT_MODE", modus)
        pg = seite("/settings/routing", breite=breite)
        pg.evaluate("localStorage.removeItem('advsec_einstellungen')")
        _relay(pg, **stand)
        return pg
    return _auf


def _sieht(pg, *ids):
    return [i for i in ids if pg.locator("#" + i).count() and pg.locator("#" + i).is_visible()]


@pytest.mark.parametrize("modus", ["graph", "graph_plus"])
def test_graph_ohne_ausnahme_keine_warnung_und_nur_die_tenant_art(karte, modus):
    pg = karte(modus)
    assert not pg.locator("#ausnahmen .statuszeile:visible").count(), "Warnung ohne Anlass"
    satz = pg.locator("#ausnahmen-nur-smtp")
    assert "nur in der Betriebsart „SMTP Port 25“" in satz.inner_text()
    assert satz.locator("a").get_attribute("href") == "/setup#step-mode"
    pg.click("#ausnahme-btn")
    assert _sieht(pg, "ausnahme-domaene", "ausnahme-extern", "neu-route-domain", "extern-ziel", "neu-tenant-id", "weiterleitungsziele") == ["neu-tenant-id", "weiterleitungsziele"]
    assert "Post eines fremden Tenants weiterreichen" in pg.locator("#tenant-regel").inner_text()
    pg.context.close()


def test_smtp_bietet_alle_arten_ohne_hinweis(karte):
    pg = karte("smtp")
    assert pg.locator("#ausnahmen-nur-smtp").count() == 0 and not pg.locator("#ausnahmen .statuszeile:visible").count()
    pg.click("#ausnahme-btn")
    assert _sieht(pg, "neu-route-domain", "extern-ziel", "neu-tenant-id") == ["neu-route-domain", "extern-ziel"]
    pg.check("#adv-cb-einstellungen")
    assert _sieht(pg, "neu-tenant-id")
    pg.context.close()


def test_nur_add_in_bleibt_beim_hinweis(karte):
    pg = karte("addin")
    assert "Es läuft keine Post durch das Gateway" in pg.locator("#regeln-rueckweg").inner_text()
    pg.context.close()


def test_graph_nennt_genau_die_wirkungslosen_und_laesst_sie_entfernen(karte):
    pg = karte("graph_plus", ziele=[ZIEL], routen={"partner.example": "lokal", "bleibt.example": "exo"}, extern_route="lokal")
    text = pg.locator("#ausnahmen-wirkungslos").inner_text()
    assert "ohne Wirkung: partner.example, externe Empfänger. Die Post geht an Exchange Online." in text, text
    assert "bleibt.example" not in text and pg.locator("#ausnahmen-wirkungslos").get_attribute("data-zustand") == "warnung"
    assert pg.locator("#ausnahmen-satz").inner_text() == "Alle Post geht an Exchange Online."
    assert pg.locator("#routen-body button", has_text="Entfernen").first.is_visible() and _sieht(pg, "extern-ziel", "neu-route-domain") == ["extern-ziel"]
    # Entfernt: Die Warnung geht ohne neues Laden der Seite weg.
    pg.evaluate("wirkungsloseZeigen({routen: {}, extern_route: ''}, [])")
    assert not pg.locator("#ausnahmen-wirkungslos").is_visible()
    pg.context.close()


def test_dieselben_regeln_wirken_mit_smtp_und_warnen_nicht(karte):
    pg = karte("smtp", ziele=[ZIEL], routen={"partner.example": "lokal"}, extern_route="lokal")
    assert pg.locator("#ausnahmen-satz").inner_text().startswith("2 Regeln schicken") and not _sieht(pg, "ausnahmen-wirkungslos")
    pg.context.close()


@pytest.mark.parametrize("modus, stand, satz", [
    ("smtp", {}, "Aus. Alle Post geht an Exchange Online."),
    ("smtp", {"ziele": [ZIEL]}, "Aus. Alle Post geht an Exchange Online."),                  # angelegt, aber ohne Regel
    ("smtp", {"ziele": [ZIEL], "extern_route": "lokal"}, "Aus. Alle Post geht an Exchange Online oder an Zielserver: lokal."),
    ("smtp", {"ziele": [ZIEL, ZWEI], "routen": {"a.example": "partner"}, "extern_route": "lokal"},
     "Aus. Alle Post geht an Exchange Online oder an Zielserver: lokal, partner."),
    ("graph", {"ziele": [ZIEL], "extern_route": "lokal"}, "Aus. Alle Post geht an Exchange Online."),
    ("graph", {"ziele": [ZIEL], "tenant_routen": {TENANT: "lokal"}}, "Aus. Alle Post geht an Exchange Online oder an Zielserver: lokal."),
])
def test_selbst_zustellen_aus_nennt_nur_benutzte_zielserver(karte, modus, stand, satz):
    pg = karte(modus, **stand)
    assert pg.locator("#direkt-status").inner_text() == satz
    pg.context.close()


@pytest.mark.parametrize("modus, routen, extern, zustand", [
    ("graph_plus", {}, "", abnahme.OK), ("graph_plus", {"a.example": "exo"}, "", abnahme.OK), ("smtp", {"a.example": "lokal"}, "lokal", abnahme.OK),
    ("graph", {"a.example": "lokal"}, "", abnahme.OFFEN), ("graph_plus", {}, "lokal", abnahme.OFFEN)])
def test_aufgabe_nur_bei_wirkungsloser_ausnahme(monkeypatch, modus, routen, extern, zustand):
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: modus)
    monkeypatch.setitem(settings_store._data, "DOMAIN_ROUTES", routen)
    monkeypatch.setitem(settings_store._data, "EXTERN_ROUTE", extern)
    assert abnahme._ausnahmen_wirkungslos()["zustand"] == zustand
    assert any(a.pruefung is abnahme._ausnahmen_wirkungslos for a in aufgaben.AUFGABEN)
