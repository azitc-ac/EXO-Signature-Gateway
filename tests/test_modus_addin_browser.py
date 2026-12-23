"""Modus-Schritt im echten Browser: Sperren und Hinweise gelten schon beim Öffnen der Seite.

Eigene Datei, weil die Browser-Tests in einem eigenen Job mit Chromium laufen
(BROWSER_PFLICHT=1); im übrigen Testlauf ist dieser Test als Überspringen erlaubt.
"""
import pytest


def _gemessen(modus):
    sync_api = pytest.importorskip("playwright.sync_api")
    from fastapi.testclient import TestClient
    import config
    import settings_store
    from webui.app import app
    from webui.deps import _check_auth, _require_admin
    settings_store.update({"REINJECT_MODE": modus, "ADMIN_PASSWORD_HASH": "", "AZURE_APP_CREATED": True,
                           "SMTP_RELAY_ENABLED": True, "NOTBETRIEB_AKTIV": True})
    app.dependency_overrides[_check_auth] = lambda: "testadmin"
    app.dependency_overrides[_require_admin] = lambda: "testadmin"
    c = TestClient(app, base_url="http://testserver")
    anmeldung = ("admin", config.WEBUI_PASSWORD or "admin")

    def weiter(route):
        url = route.request.url.replace("http://testserver", "")
        r = c.get(url, auth=anmeldung, follow_redirects=False)
        route.fulfill(status=r.status_code, body=r.content,
                      headers={"content-type": r.headers.get("content-type", "text/html")})
    try:
        with sync_api.sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception as exc:                          # noqa: BLE001
                pytest.skip(f"Chromium fehlt: {exc}")
            ctx = b.new_context()
            ctx.route("http://testserver/**", weiter)
            seite = ctx.new_page()
            seite.goto("http://testserver/setup#step-mode")
            seite.wait_for_selector("#relay-enabled-wizard", state="attached")
            m = seite.evaluate("""() => {
                const sicht = id => { const e = document.getElementById(id);
                    return !!e && !e.hidden && getComputedStyle(e).display !== 'none' && e.offsetParent !== null; };
                return {
                  relayHinweisSmtp: sicht('relay-nur-smtp'), relayHinweisAddin: sicht('relay-nur-addin'),
                  nbHinweisAddin: sicht('notbetrieb-nur-addin'),
                  relayGesperrt: document.getElementById('relay-enabled-wizard').disabled,
                  nbGesperrt: document.getElementById('notbetrieb-wizard').disabled,
                  relayAn: document.getElementById('relay-enabled-wizard').checked,
                  nbAn: document.getElementById('notbetrieb-wizard').checked};
            }""")
            b.close()
            return m
    finally:
        app.dependency_overrides.clear()


def test_addin_modus_sperrt_beim_oeffnen_und_zeigt_nur_den_passenden_satz():
    m = _gemessen("addin")
    assert m["relayGesperrt"] and m["nbGesperrt"], m
    assert not m["relayAn"] and not m["nbAn"], m
    assert m["relayHinweisAddin"] and m["nbHinweisAddin"], m
    assert not m["relayHinweisSmtp"], "der Relay-Satz für andere Modi darf hier nicht erscheinen"


def test_andere_modi_sperren_nicht():
    m = _gemessen("graph")
    assert not m["relayGesperrt"] and not m["nbGesperrt"], m
    assert not m["relayHinweisAddin"] and not m["nbHinweisAddin"], m
    assert m["relayHinweisSmtp"], "in Graph-only erscheint der Relay-Hinweis weiter"
