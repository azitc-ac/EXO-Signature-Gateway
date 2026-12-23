"""Seite „Diagnose“ und der Proxy für Zertifizierungsstellen unter Einstellungen → S/MIME."""
import json

import pytest

from test_ui_browser import browser, seite, server  # noqa: F401


def test_diagnose_ist_unter_betrieb_verlinkt_und_ohne_proxy(seite):  # noqa: F811
    pg = seite("/settings/betrieb", breite=1200)
    pg.wait_for_load_state("load")
    link = pg.locator('#diagnose a[href="/debug"]')
    assert not link.is_visible()
    pg.locator("#adv-cb-einstellungen").check()
    link.click()
    pg.wait_for_url("**/debug")
    assert pg.locator("h1").inner_text() == "Diagnose"
    assert pg.locator("#remote-domain-castle").is_visible() and pg.locator("#acme-proxy-input").count() == 0


@pytest.mark.parametrize("gespeichert,verbunden", [(True, True), (True, False), (False, None)])
def test_proxy_speichern_und_testen(seite, gespeichert, verbunden):  # noqa: F811
    """Geprüft wird die gespeicherte Adresse; was nicht gespeichert ist, wird nicht geprüft."""
    rufe = []

    def antwort(r):
        u = r.request.url
        if r.request.method == "GET":
            d, status = {"ok": True, "proxy": ""}, 200
        elif u.endswith("/test"):
            rufe.append("test")
            d, status = {"ok": verbunden, "message": "Verbindung erfolgreich" if verbunden else "Zeitlimit"}, 200
        else:
            rufe.append(r.request.post_data_json["proxy"])
            d, status = ({"ok": True}, 200) if gespeichert else ({"ok": False, "error": "falsche Adresse"}, 400)
        r.fulfill(status=status, content_type="application/json", body=json.dumps(d))
    pg = seite("/settings/smime#acme-proxy", breite=1200, vorher=lambda p: p.route("**/api/acme/http-proxy**", antwort))
    pg.wait_for_load_state("load")
    knopf = pg.locator("#acme-proxy-btn")
    pg.wait_for_function("() => document.getElementById('acme-proxy-btn').disabled")
    pg.fill("#acme-proxy-input", "http://proxy.example.com:8080")
    knopf.click()
    pg.wait_for_function("() => /gespeichert/i.test(document.getElementById('acme-proxy-result').textContent)")
    text = pg.locator("#acme-proxy-result").inner_text()
    assert rufe == ["http://proxy.example.com:8080"] + (["test"] if gespeichert else [])
    assert ("Verbindung erfolgreich" if verbunden else "Zeitlimit" if gespeichert else "falsche Adresse") in text
    assert knopf.is_disabled() is gespeichert
