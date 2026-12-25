"""IT-Kontakt auf der Einstellungsseite: eigener Knopf, Rückmeldung am Ort, auch bei ausgeschalteten Benachrichtigungen."""
from test_ui_browser import browser, seite, server  # noqa: F401

import settings_store


def test_kontakt_speichern_und_leeren(seite, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setitem(settings_store._data, "IT_KONTAKT", "")
    monkeypatch.setitem(settings_store._data, "NOTIFICATIONS_ENABLED", False)
    pg = seite("/settings")
    knopf = pg.locator("#it-kontakt-btn")
    assert pg.locator("#it-kontakt").is_visible() and knopf.is_disabled()
    for wert in ("Helpdesk, Durchwahl 100", ""):
        pg.fill("#it-kontakt", wert)
        with pg.expect_response("**/settings"):
            knopf.click()
        pg.locator("#it-kontakt-result", has_text="gespeichert").wait_for()
        assert settings_store.get("IT_KONTAKT") == wert
