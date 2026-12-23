"""Karte „Zugriff der App auf Postfächer“ im Browser: Rückfrage, Fehler am Ort, Zustand nach dem Neuladen."""
import os
from pathlib import Path

import pytest

import setup_wizard
from test_ui_browser import browser, seite, server  # noqa: F401  (Fixtures)


@pytest.mark.parametrize("breite, thema", [(1280, "light"), (393, "dark")])
def test_zugriff_der_app_einschraenken(seite, monkeypatch, breite, thema):  # noqa: F811
    import app_bereich
    import webui.routen.setup as routen
    zert, echt = setup_wizard._AUTH_CERT_PATH.name, Path.exists
    monkeypatch.setattr(Path, "exists", lambda p, *a, **k: True if p.name == zert else echt(p, *a, **k))
    ansicht = routen.settings_store.public_view
    monkeypatch.setattr(routen.settings_store, "public_view", lambda: {**ansicht(), "AZURE_APP_CREATED": True})
    lage = {"an": False, "zustand": "aus", "befund": "Aus: Die App darf auf jedes Postfach im Tenant zugreifen.",
            "zu_tun": "", "anzahl": 12}
    monkeypatch.setattr(app_bereich, "karte", lambda: dict(lage))
    rufe, fragen = [], []

    def schalten(an):
        rufe.append(an)
        if len(rufe) == 1:
            return {"ok": False, "text": "Nicht eingeschränkt: Zugriff verweigert"}
        lage.update(an=an, zustand="offen",
                    befund="Ein Postfach fehlt in der Liste, dort scheitert der Zugriff: neu@firma.example")
        return {"ok": True, "text": "Eingeschränkt auf 12 Postfächer."}
    monkeypatch.setattr(app_bereich, "schalten", schalten)
    pg = seite("/setup#app-bereich", breite=breite, hoehe=1000, thema=thema)
    pg.on("dialog", lambda d: fragen.append(d.message))
    karte = pg.locator("#app-bereich")
    karte.locator(".actions button").first.click()
    pg.wait_for_function("document.getElementById('app-bereich-result').textContent.includes('verweigert')")
    assert "12" in fragen[0] and karte.locator(".actions button").count() == 1 and karte.locator(".actions button").first.is_enabled()
    ziel = os.environ.get("ANSICHT_ZIEL")
    if ziel:
        karte.screenshot(path=str(Path(ziel) / f"app_bereich_aus_{thema}.png"))
    karte.locator(".actions button").first.click()
    pg.wait_for_function("document.querySelectorAll('#app-bereich .actions button').length === 2", timeout=15000)
    assert rufe == [True, True] and "neu@firma.example" in pg.locator("#app-bereich-stand").inner_text()
    if ziel:
        pg.evaluate("t => document.documentElement.dataset.theme = t", thema)
        pg.locator("#app-bereich").screenshot(path=str(Path(ziel) / f"app_bereich_an_{thema}.png"))
