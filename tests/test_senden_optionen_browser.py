"""Aufgabenbereich „S/MIME-Optionen“ im echten Browser, in allen Zuständen.

Eigene Datei, weil die Browser-Tests in einem eigenen Job mit Chromium laufen; sonst Überspringen.
Die Seite wird über den echten Server geladen, Office.js (CDN) gibt es nicht; die Zustände kommen
über `exoOptionenZeigen`, das Speichern über einen ersetzten `fetch`.
"""
import pytest

AN = {"aktiv": True, "stand": 0, "optionen": {
    "signieren": {"wert": True, "aenderbar": True},
    "zertifikatshinweis": {"wert": False, "aenderbar": True},
    "verschluesseln": {"wert": False, "aenderbar": False, "hinweis": "Noch nicht verfügbar: Beispieltext."}}}


def _seite(pruefen):
    sync_api = pytest.importorskip("playwright.sync_api")
    from fastapi.testclient import TestClient
    from webui.app import app
    c = TestClient(app, base_url="http://testserver")

    def weiter(route):
        url = route.request.url
        if not url.startswith("http://testserver"):
            return route.abort()
        r = c.get(url.replace("http://testserver", ""), follow_redirects=False)
        route.fulfill(status=r.status_code, body=r.content,
                      headers={"content-type": r.headers.get("content-type", "text/html")})
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:                                  # noqa: BLE001
            pytest.skip(f"Chromium fehlt: {exc}")
        ctx = b.new_context()
        ctx.route("**/*", weiter)
        seite = ctx.new_page()
        seite.goto("http://testserver/addin/senden/optionen")
        seite.wait_for_function("typeof exoOptionenZeigen === 'function'")
        try:
            return pruefen(seite)
        finally:
            b.close()


_SICHT = """(id) => { const e = document.getElementById(id);
  return !!e && getComputedStyle(e).display !== 'none' && e.offsetParent !== null; }"""


def _zustand(seite, d):
    seite.evaluate("(d) => exoOptionenZeigen(d)", d)
    return seite.evaluate("""() => { const s = id => { const e = document.getElementById(id);
        return !!e && getComputedStyle(e).display !== 'none' && e.offsetParent !== null; };
      const k = id => document.getElementById(id);
      return {aus: s('aus-hinweis'), rahmen: s('rahmen'),
              signieren: [k('o-signieren').checked, k('o-signieren').disabled],
              hinweis: [k('o-zertifikatshinweis').checked, k('o-zertifikatshinweis').disabled],
              verschluesseln: [k('o-verschluesseln').checked, k('o-verschluesseln').disabled],
              festgelegt: s('z-signieren'), warn: k('t-verschluesseln').textContent}; }""")


def test_ausgeschaltet_zeigt_keine_schalter_nur_den_satz():
    def pruefen(seite):
        z = _zustand(seite, {**AN, "aktiv": False})
        assert z["aus"] and not z["rahmen"], z
        assert "deine IT noch nicht freigeschaltet" in seite.inner_text("#aus-hinweis")
        assert "Knöpfen" in seite.inner_text("body"), "der Weg je Mail steht immer da"
    _seite(pruefen)


def test_an_zeigt_schalter_verschluesseln_bleibt_gesperrt():
    def pruefen(seite):
        z = _zustand(seite, AN)
        assert z["rahmen"] and not z["aus"], z
        assert z["signieren"] == [True, False] and z["hinweis"] == [False, False], z
        assert z["verschluesseln"] == [False, True] and "Beispieltext" in z["warn"], z
    _seite(pruefen)


def test_nicht_aenderbar_sperrt_den_schalter_und_nennt_den_grund():
    def pruefen(seite):
        d = {**AN, "optionen": {**AN["optionen"], "signieren": {"wert": True, "aenderbar": False}}}
        z = _zustand(seite, d)
        assert z["signieren"] == [True, True] and z["festgelegt"], z
        assert z["hinweis"][1] is False
    _seite(pruefen)


def test_fehler_beim_speichern_setzt_den_schalter_zurueck_und_meldet_am_ort():
    def pruefen(seite):
        _zustand(seite, AN)
        seite.evaluate("""() => {
          ExoAnmeldung.erstelle = () => ({anmeldung: () => Promise.resolve({}), kopf: () => ({})});
          window.fetch = () => Promise.resolve(new Response('{"detail":"kaputt"}', {status: 500}));
        }""")
        seite.click("#o-zertifikatshinweis")
        seite.wait_for_function("document.getElementById('m-zertifikatshinweis').getAttribute('data-zustand') === 'fehler'")
        assert not seite.is_checked("#o-zertifikatshinweis"), "Haken muss zurück"
        assert "kaputt" in seite.inner_text("#m-zertifikatshinweis")
        assert seite.is_enabled("#o-zertifikatshinweis")
    _seite(pruefen)


def test_nicht_freigegeben_403_meldet_den_grund():
    def pruefen(seite):
        _zustand(seite, AN)
        seite.evaluate("""() => {
          ExoAnmeldung.erstelle = () => ({anmeldung: () => Promise.resolve({}), kopf: () => ({})});
          window.fetch = () => Promise.resolve(new Response('{"detail":"x"}', {status: 403}));
        }""")
        seite.click("#o-signieren")
        seite.wait_for_function("document.getElementById('m-signieren').getAttribute('data-zustand') === 'fehler'")
        assert "Administrator" in seite.inner_text("#m-signieren")
    _seite(pruefen)
