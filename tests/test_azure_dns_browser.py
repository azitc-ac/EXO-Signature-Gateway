"""Azure DNS einrichten im echten Browser: vom Knopf bis zur Statuszeile.

Eigene Datei, weil die Browser-Tests in einem eigenen Job mit Chromium laufen
(BROWSER_PFLICHT=1); im übrigen Testlauf ist dieser Test als Überspringen erlaubt.
Attrappe und Vorbereitung kommen aus test_azure_dns_app.py.
"""
import pytest

from test_azure_dns_app import einst, ms  # noqa: F401 — Fixtures
from test_azure_dns_app import APP_ID, ZONE_ID
from test_ui_browser import browser, seite, server  # noqa: F401 — Fixtures


def test_browser_einrichten_vom_knopf_bis_zur_statuszeile(ms, einst, monkeypatch):
    """Knopf → Anmeldefenster → Adresse einfügen (geht von selbst weiter) → Zone vorgewählt →
    einrichten (im Hintergrund, Stand per Abfrage) → Felder gesetzt, PEM-Feld nirgends,
    Geheimnis-Zeile weg, Statuszeile grün; danach Speichern ohne Fehler."""
    sync_api = pytest.importorskip("playwright.sync_api")
    from fastapi.testclient import TestClient
    import azure_dns_app
    import config
    from webui.app import app
    from webui.deps import _check_auth, _require_admin
    monkeypatch.setattr(azure_dns_app, "TEST_ABSTAND_S", 0)
    einst.update({"LE_METHODE": "dns01", "DNS01_PROVIDER": "azure", "DNS01_AZURE_AUTH": "app",
                  "DNS01_AZURE_CLIENT_SECRET": "altes-geheimnis", "ADMIN_PASSWORD_HASH": ""})
    app.dependency_overrides[_check_auth] = lambda: "testadmin"
    app.dependency_overrides[_require_admin] = lambda: "testadmin"
    c = TestClient(app, base_url="http://testserver")
    anmeldung = ("admin", config.WEBUI_PASSWORD or "admin")

    def weiter(route):
        anfrage = route.request
        url = anfrage.url.replace("http://testserver", "")
        r = (c.post(url, content=anfrage.post_data_buffer, headers={"content-type": "application/json"})
             if anfrage.method == "POST" else c.get(url, auth=anmeldung, follow_redirects=False))
        route.fulfill(status=r.status_code, body=r.content,
                      headers={"content-type": r.headers.get("content-type", "text/html")})
    try:
        with sync_api.sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception as exc:                          # noqa: BLE001
                pytest.skip(f"Chromium fehlt: {exc}")
            ctx = b.new_context()
            ctx.route("https://login.microsoftonline.com/**",
                      lambda route: route.fulfill(status=200, body="<p>Anmeldung</p>", content_type="text/html"))
            ctx.route("http://testserver/**", weiter)
            seite = ctx.new_page()
            konsole = []
            seite.on("pageerror", lambda e: konsole.append(f"Fehler: {e}"))
            seite.goto("http://testserver/setup#step-le")
            seite.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
            assert seite.locator("#DNS01_AZURE_CLIENT_SECRET").is_visible()
            assert not seite.locator("#azure-app-zeile").is_visible(), "Statuszeile nur bei zertifikat"
            with ctx.expect_page() as fenster:
                seite.click("#azure-einrichten-btn")
            assert "login.microsoftonline.com" in fenster.value.url or fenster.value.url == "about:blank"
            seite.wait_for_selector("#azure-paste-url", state="visible")
            state = next(iter(azure_dns_app._sitzungen))
            seite.fill("#azure-paste-url", f"http://localhost/?code=CODE-1&state={state}")
            seite.wait_for_selector("#azure-zonen", state="visible", timeout=10000)
            assert seite.eval_on_selector("#azure-zone", "e => e.value") == ZONE_ID
            assert not seite.locator("#dns01-save-btn").is_enabled(), "Einfügen/Zone ändern keine Einstellung"
            # Telefonbreite: der Block mit Knöpfen, Einfügefeld und Zonenwahl ragt nicht über den Rand.
            seite.set_viewport_size({"width": 393, "height": 850})
            ueber = seite.evaluate("""() => [...document.querySelectorAll('#azure-einrichten *')]
                .filter(e => e.offsetParent && e.getBoundingClientRect().right > window.innerWidth + 1)
                .map(e => e.id || e.tagName)""")
            assert not ueber, f"ragt bei 393 px über den Rand: {ueber}"
            seite.set_viewport_size({"width": 1280, "height": 900})
            seite.click("#azure-einrichten-los")
            seite.wait_for_function("document.getElementById('azure-meldung').textContent.includes('Eingerichtet')",
                                    timeout=20000)
            assert seite.eval_on_selector("#DNS01_AZURE_AUTH", "e => e.value") == "zertifikat"
            assert seite.eval_on_selector("#DNS01_AZURE_CLIENT_ID", "e => e.value") == APP_ID
            assert seite.eval_on_selector("#DNS01_AZURE_ZONE", "e => e.value") == "firma.at"
            assert not seite.locator("#DNS01_AZURE_CLIENT_SECRET").is_visible(), "nur bei Anmeldung app"
            status = seite.locator("#azure-app-status")
            assert status.is_visible() and "gültig bis" in status.inner_text()
            assert status.get_attribute("data-zustand") == "ok"
            assert seite.locator("#DNS01_AZURE_ZERTIFIKAT").count() == 0
            assert not seite.locator("#dns01-save-btn").is_enabled(), "Stand ist gespeichert"
            html = seite.content()
            assert "PRIVATE KEY" not in html and "BEGIN CERTIFICATE" not in html
            # Speichern danach: kein Zugriff auf das fehlende PEM-Feld, PEM bleibt unberührt.
            pem = einst.get("DNS01_AZURE_ZERTIFIKAT")
            seite.fill("#DNS01_AZURE_RESOURCE_GROUP", "rg-dns-2")
            seite.click("#dns01-save-btn")
            seite.wait_for_function("document.getElementById('dns01-save-btn').disabled", timeout=10000)
            assert einst.get("DNS01_AZURE_RESOURCE_GROUP") == "rg-dns-2"
            assert einst.get("DNS01_AZURE_ZERTIFIKAT") == pem
            assert not konsole, konsole
            b.close()
    finally:
        app.dependency_overrides.pop(_check_auth, None)
        app.dependency_overrides.pop(_require_admin, None)


def test_browser_zone_im_anderen_tenant(seite, monkeypatch):  # noqa: F811
    """Anmeldung im Heimat-Tenant findet keine Zone → das Feld klappt auf und schlägt die übrigen Tenants vor; der
    nächste Klick meldet im gewählten an."""
    import json

    import azure_dns_app
    fremd, angefragt = "bbbbbbbb-0000-0000-0000-000000000002", []

    def anmelden(route):
        angefragt.append(route.request.url.split("tenant=")[1])
        route.fulfill(status=200, content_type="application/json",
                      body=json.dumps({"ok": True, "auth_url": "https://login.microsoftonline.com/x"}))

    def vorher(pg):
        pg.context.route("https://login.microsoftonline.com/**", lambda r: r.fulfill(status=200, body="Anmeldung"))
        pg.route("**/api/setup/tls/azure/anmelden*", anmelden)
        pg.route("**/api/setup/tls/azure/einloesen", lambda r: r.fulfill(
            status=404, content_type="application/json", body=json.dumps(azure_dns_app.fehlerantwort({
                "tenant": "aaaaaaaa-0000-0000-0000-000000000001",
                "meldung": "Im Tenant … ist keine DNS-Zone sichtbar, auf die du Zugriff hast.",
                "andere_tenants": [{"id": fremd, "name": "<b>Zonen GmbH</b>", "domaene": "zonen.example"}]}))))
    s = seite("/setup#step-le", vorher=vorher)
    # Den Block für Azure zeigen, ohne die Einstellung zu ändern.
    s.evaluate("""() => { document.querySelectorAll('details').forEach(d => d.open = d.id !== 'azure-tenant-box');
        for (let e = document.getElementById('azure-einrichten'); e && e !== document.body; e = e.parentElement) {
            e.hidden = false; if (e.style.display === 'none') e.style.display = ''; e.classList.add('open'); } }""")
    assert not s.locator("#azure-tenant").is_visible() and s.locator("#azure-tenant-box").is_visible()
    with s.context.expect_page():
        s.click("#azure-einrichten-btn")
    s.fill("#azure-paste-url", "http://localhost/?code=C&state=S")
    s.wait_for_selector("#azure-tenant", state="visible", timeout=8000)
    assert s.eval_on_selector_all("#azure-tenant-liste option", "o => o.map(x => [x.value, x.label])") == \
        [[fremd, "<b>Zonen GmbH</b> · zonen.example"]]
    assert "keine DNS-Zone sichtbar" in s.locator("#azure-meldung").inner_text()
    s.fill("#azure-tenant", "zonen.example")
    with s.expect_request("**/api/setup/tls/azure/anmelden*"):        # dasselbe Fenster, keine neue Seite
        s.click("#azure-einrichten-btn")
    assert angefragt == ["", "zonen.example"]
    ueber = s.evaluate("""() => [...document.querySelectorAll('#azure-einrichten *')]
        .filter(e => e.offsetParent && e.getBoundingClientRect().right > innerWidth + 1).map(e => e.id || e.tagName)""")
    assert not ueber
