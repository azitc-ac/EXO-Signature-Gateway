"""Erstes Neuladen nach einem Update beginnt oben, damit ein neues Banner zu sehen ist; jedes andere bleibt an seiner Stelle."""
from test_ui_browser import browser, seite, server  # noqa: F401

STELLE = "/settings/betrieb#update-karte"


def _neu_laden(pg, fassung):
    pg.evaluate("f => f === null ? localStorage.removeItem('gwFassung') : f && localStorage.setItem('gwFassung', f)", fassung)
    pg.evaluate("() => window.scrollTo(0, 600)")
    pg.wait_for_timeout(150)
    assert pg.evaluate("scrollY") > 300, "die Seite ist zu kurz für die Probe"
    pg.reload(wait_until="load")
    pg.wait_for_timeout(500)
    return pg.evaluate("scrollY")


def test_nach_dem_update_oben_sonst_an_derselben_stelle(seite):  # noqa: F811
    pg = seite(STELLE, breite=1280, hoehe=600)
    assert _neu_laden(pg, "1.17.14") == 0
    assert _neu_laden(pg, "") > 300, "ein gewöhnliches Neuladen bleibt, wo es war"
    assert _neu_laden(pg, None) == 0, "ältere Fassungen haben nichts gemerkt"
