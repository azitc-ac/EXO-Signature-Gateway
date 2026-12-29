"""Bypass-Wächter in der Oberfläche: ohne Wächter kein grünes „Aktiv“, Reste in Azure stehen in der Liste."""
import pytest

from test_ui_browser import browser, seite, server  # noqa: F401

REST = "Speicherkonto st1 (noch vorhanden)"


@pytest.mark.parametrize("breite", [1280, 393])
@pytest.mark.parametrize("liste, an, text, zustand", [
    ([], True, "Kein Wächter eingerichtet", "warnung"), ([], False, "Deaktiviert", ""),
    ([{"id": "w", "name": "az1", "kind": "azure", "azure": {"app_name": "a", "resource_group": "rg", "rest": REST}}], True, "Kein Wächter eingerichtet", "warnung"),
    ([{"id": "w", "name": "az1", "kind": "azure", "azure": {"app_name": "a", "resource_group": "rg"}}], True, "Aktiv", "ok")])
def test_haken_und_reste(seite, breite, liste, an, text, zustand):  # noqa: F811
    antwort = {"ok": True, "enabled": an, "watchers": liste, "count": len(liste), "rule_state": "Enabled", "abgewiesen": []}
    pg = seite("/settings/betrieb#watchdog", breite=breite, vorher=lambda p: p.route("**/api/watchdog/status", lambda r: r.fulfill(json=antwort)))
    pg.wait_for_function("t => document.getElementById('watchdog-enabled-text').textContent.startsWith(t)", arg=text)
    assert (pg.get_attribute("#watchdog-enabled-text", "data-zustand") or "") == zustand and pg.is_checked("#watchdog-enabled") is an
    assert (REST in pg.inner_text("#wd-liste")) is ("rest" in str(liste))
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pg.context.close()
