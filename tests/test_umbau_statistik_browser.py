"""Relay-Statistik in der Übersicht im Browser."""
import pytest

import settings_store
from test_ui_browser import browser, relay_daten, seite, server  # noqa: F401  (Fixtures)


@pytest.fixture(autouse=True)
def einstellungen(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.update({"SETUP_COMPLETE": True, "SMTP_RELAY_ENABLED": True})


def _werte(pg):
    return pg.evaluate("() => [...document.querySelectorAll('#relay-kacheln .stat-value')].map(e => e.textContent)")


@pytest.mark.parametrize("breite,je_zeile", [(1200, 6), (393, 2)])
def test_kacheln_offen_ranglisten_eingeklappt(seite, relay_daten, breite, je_zeile):  # noqa: F811
    fehler = []
    pg = seite("/", breite=breite, vorher=lambda p: p.on("pageerror", lambda e: fehler.append(str(e))))
    pg.wait_for_function("() => document.getElementById('k-tls').textContent !== '–'")
    assert _werte(pg) == ["6", "3", "3", "1", "2", "1"]
    assert "(50 %)" in pg.inner_text("#c-tls") and pg.locator("#c-tls.warn").count() == 1
    assert "seit dem" in pg.inner_text("#stats-erfasst")
    oben = pg.evaluate("() => [...document.querySelectorAll('#relay-kacheln > *')].map(e => e.offsetTop)")
    assert oben.count(oben[0]) == je_zeile
    assert not pg.locator("#stats-geraete").is_visible()
    pg.click("#relay-ranglisten summary")
    assert "10.99.0.7" in pg.inner_text("#stats-geraete") and "max@firma.example" in pg.inner_text("#stats-empfaenger")
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    assert not fehler, fehler


def test_zeitraum_und_fehlschlag(seite, relay_daten):  # noqa: F811
    pg = seite("/", breite=1200)
    with pg.expect_response(lambda r: "/api/relay/stats?tage=7" in r.url):
        pg.select_option("#stats-zeitraum", "7")
    pg.route("**/api/relay/stats*", lambda r: r.fulfill(status=500, json={"ok": False, "error": "kaputt"}))
    pg.select_option("#stats-zeitraum", "90")
    pg.locator("#stats-fehler").wait_for(state="visible")
    assert "kaputt" in pg.inner_text("#stats-fehler")


def test_lange_rangliste_laesst_sich_aufklappen(seite, relay_daten):  # noqa: F811
    for i in range(12):
        relay_daten.merke(f"10.99.1.{i}", f"g{i}@firma.example", ["max@firma.example"], 1, tls=True, extern=False)
    pg = seite("/", breite=1200)
    pg.click("#relay-ranglisten summary")
    pg.wait_for_function("() => document.querySelectorAll('#stats-geraete tr').length === 15")
    sichtbar = "() => [...document.querySelectorAll('#stats-geraete tr')].filter(z => z.offsetHeight).length"
    assert pg.evaluate(sichtbar) == 11                          # zehn und der Umschalter
    pg.click("#stats-geraete a")
    assert pg.evaluate(sichtbar) == 14
