"""Aufgabenbereich „S/MIME-Optionen“ im echten Browser, in allen Zuständen.

Eigene Datei, weil die Browser-Tests in einem eigenen Job mit Chromium laufen; sonst Überspringen.
Die Seite wird über den echten Server geladen, Office.js (CDN) gibt es nicht; die Zustände kommen
über `exoOptionenZeigen`, das Speichern über einen ersetzten `fetch`.
"""
import pytest

AN = {"aktiv": True, "stand": 0, "optionen": {
    "signieren": {"wert": True, "aenderbar": True},
    "zertifikatshinweis": {"wert": False, "aenderbar": True},
    "hinweis_art": {"wert": True, "aenderbar": True},
    "hinweis_ohne": {"wert": True, "aenderbar": True},
    "verschluesseln": {"wert": False, "aenderbar": False, "hinweis": "Nur verfügbar bei aktiviertem Gateway-Portal, Beispieltext."}}}
MIT_PORTAL = {**AN, "optionen": {**AN["optionen"], "verschluesseln": {
    "wert": True, "aenderbar": True, "hinweis": "Achtung: Beispieltext zum Portal."}}}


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
              art: [k('o-hinweis_art').checked, k('o-hinweis_art').disabled],
              ohne: [k('o-hinweis_ohne').checked, k('o-hinweis_ohne').disabled],
              festgelegt: s('z-signieren'), warn: k('t-verschluesseln').textContent}; }""")


def test_ausgeschaltet_zeigt_keine_schalter_nur_den_satz():
    def pruefen(seite):
        z = _zustand(seite, {**AN, "aktiv": False})
        assert z["aus"] and not z["rahmen"], z
        assert "deine IT noch nicht freigeschaltet" in seite.inner_text("#aus-hinweis")
        assert "„Verschlüsseln“" in seite.inner_text("body"), "der Weg je Mail steht immer da"
    _seite(pruefen)


def test_an_zeigt_schalter_verschluesseln_bleibt_gesperrt():
    def pruefen(seite):
        z = _zustand(seite, AN)
        assert z["rahmen"] and not z["aus"], z
        assert z["signieren"] == [True, False] and z["hinweis"] == [False, False], z
        # ohne Gateway-Portal: ausgegraut, mit Erklärung (grau, kein Warnzeichen)
        assert z["verschluesseln"] == [False, True] and "Nur verfügbar bei aktiviertem Gateway-Portal" in z["warn"], z
        assert z["art"] == [True, False] and z["ohne"] == [True, False], z
        assert seite.get_attribute("#t-verschluesseln", "class") == "erklaerung"
        assert seite.is_visible("#t-verschluesseln")
    _seite(pruefen)


def test_mit_portal_ist_verschluesseln_waehlbar_und_warnt_gelb():
    def pruefen(seite):
        z = _zustand(seite, MIT_PORTAL)
        assert z["verschluesseln"] == [True, False] and z["warn"].startswith("Achtung"), z
        assert seite.get_attribute("#t-verschluesseln", "class") == "warnung"
        assert seite.evaluate("getComputedStyle(document.getElementById('t-verschluesseln'), '::before').content").strip('"').startswith("\u26a0"), "Warnsymbol"
        aus = _zustand(seite, {**MIT_PORTAL, "optionen": {**MIT_PORTAL["optionen"], "verschluesseln": {
            "wert": False, "aenderbar": True, "hinweis": "Achtung: Beispieltext zum Portal."}}})
        assert aus["verschluesseln"] == [False, False] and "wirklich jede Mail" in aus["warn"], aus
        assert seite.get_attribute("#t-verschluesseln", "class") == "erklaerung"      # die Achtung erst beim Einschalten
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
        seite.click("#mehr summary")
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
        assert "Deine IT" in seite.inner_text("#m-signieren")
    _seite(pruefen)


def test_alle_verschluesseln_fragt_vor_dem_speichern():
    """Der erste Klick speichert nichts; „Abbrechen“ lässt alles beim Alten, erst „Ja“ speichert. Ausschalten fragt nicht."""
    def pruefen(seite):
        aus = {**MIT_PORTAL, "optionen": {**MIT_PORTAL["optionen"], "verschluesseln": {
            "wert": False, "aenderbar": True, "hinweis": "Achtung: Beispieltext zum Portal."}}}
        _zustand(seite, aus)
        seite.evaluate("""(d) => {
          window.gesendet = [];
          ExoAnmeldung.erstelle = () => ({anmeldung: () => Promise.resolve({}), kopf: () => ({})});
          window.fetch = (u, o) => { const k = JSON.parse(o.body); window.gesendet.push(k);
            d.optionen.verschluesseln.wert = k.verschluesseln;
            return Promise.resolve(new Response(JSON.stringify(d), {status: 200})); };
        }""", aus)
        seite.click("#o-verschluesseln")
        assert "Beispieltext zum Portal" in seite.inner_text("#m-verschluesseln")
        assert not seite.is_checked("#o-verschluesseln")
        seite.click("#m-verschluesseln button:has-text('Abbrechen')")
        assert seite.inner_text("#m-verschluesseln") == "" and seite.is_enabled("#o-verschluesseln")
        seite.wait_for_timeout(100)
        assert seite.evaluate("gesendet") == []
        seite.click("#o-verschluesseln")
        seite.click("#m-verschluesseln button:has-text('Ja')")
        seite.wait_for_function("document.getElementById('m-verschluesseln').getAttribute('data-zustand') === 'ok'")
        assert seite.evaluate("gesendet") == [{"verschluesseln": True}] and seite.is_checked("#o-verschluesseln")
        seite.click("#o-verschluesseln")
        seite.wait_for_function("gesendet.length === 2")
        assert seite.evaluate("gesendet")[1] == {"verschluesseln": False}
    _seite(pruefen)


# ── Dunkelmodus der Aufgabenbereiche ─────────────────────────────────────────────────────────

def _farbe(pfad, thema, officefarbe=None):
    """Hintergrundfarbe des <body> einer Seite im Browser: Systemdesign `thema`, optional meldet
    Outlook (Office.context.officeTheme) eine eigene Hintergrundfarbe."""
    sync_api = pytest.importorskip("playwright.sync_api")
    from fastapi.testclient import TestClient
    from webui.app import app
    c = TestClient(app, base_url="http://testserver")

    def weiter(route):
        url = route.request.url
        if not url.startswith("http://testserver"):
            return route.abort()
        r = c.get(url.replace("http://testserver", ""), auth=("admin", "admin"), follow_redirects=False)
        route.fulfill(status=r.status_code, body=r.content,
                      headers={"content-type": r.headers.get("content-type", "text/html")})
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:                                  # noqa: BLE001
            pytest.skip(f"Chromium fehlt: {exc}")
        ctx = b.new_context(color_scheme=thema)
        ctx.route("**/*", weiter)
        seite = ctx.new_page()
        seite.goto("http://testserver" + pfad)
        seite.wait_for_load_state("load")
        if officefarbe:
            seite.evaluate("""(f) => { window.Office = {context: {officeTheme: {bodyBackgroundColor: f}}};
                                       window.exoThemaOffice(); }""", officefarbe)
        try:
            return seite.evaluate("() => [document.documentElement.getAttribute('data-theme'), "
                                  "getComputedStyle(document.body).backgroundColor]")
        finally:
            b.close()


SEITEN = ["/addin/senden/optionen", "/addin/compose"]


@pytest.mark.parametrize("pfad", SEITEN)
def test_dunkel_unterscheidet_sich_von_hell(pfad):
    hell, dunkel = _farbe(pfad, "light"), _farbe(pfad, "dark")
    assert hell[0] == "light" and dunkel[0] == "dark", (hell, dunkel)
    assert hell[1] != dunkel[1], f"{pfad}: im Dunkelmodus gleicher Hintergrund {hell[1]}"


@pytest.mark.parametrize("pfad", SEITEN)
def test_outlook_design_geht_dem_system_vor(pfad):
    """Meldet Outlook einen dunklen Hintergrund, ist die Seite dunkel — auch bei hellem System; und umgekehrt."""
    assert _farbe(pfad, "light", "#1f1f1f")[0] == "dark"
    assert _farbe(pfad, "dark", "#ffffff")[0] == "light"
    assert _farbe(pfad, "dark", "kaputt")[0] == "dark", "ungültige Farbe: Systemdesign gilt"


def test_jeder_aufgabenbereich_fragt_das_outlook_design_nach_office_onready():
    """Ohne diesen Aufruf bliebe es beim Systemdesign: ein heller Kasten in dunklem Outlook."""
    from pathlib import Path
    app = Path(__file__).resolve().parent.parent / "app" / "webui"
    for datei in ("templates/addin_compose.html", "static/senden_optionen.js"):
        quelle = (app / datei).read_text(encoding="utf-8")
        assert "exoThemaOffice()" in quelle, datei
    for datei in ("templates/addin_compose.html", "routen/addin_senden.py"):
        quelle = (app / datei).read_text(encoding="utf-8")
        assert "addin_thema.js" in quelle and "dark-mode.css" in quelle, datei


def test_laden_gescheitert_zeigt_weder_schalter_noch_aus_satz_nur_alltagssprache():
    """Mit Vorgabewerten zu antworten wäre falsch: Sie sind nicht die echten. Das Technische steht unter „Details“."""
    def pruefen(seite):
        seite.evaluate("""() => {
          ExoAnmeldung.erstelle = () => ({anmeldung: () => Promise.reject(new Error('NAA nicht eingerichtet')), kopf: () => ({})});
          window.fetch = () => Promise.resolve(new Response('{}', {status: 200}));   // das Protokoll nimmt es an
          exoOptionenStart();
        }""")
        seite.wait_for_function("document.getElementById('status').getAttribute('data-zustand') === 'fehler'")
        z = seite.evaluate(f"""() => {{ const s = id => {{ const e = document.getElementById(id);
            return !!e && getComputedStyle(e).display !== 'none' && e.offsetParent !== null; }};
          return {{rahmen: s('rahmen'), aus: s('aus-hinweis'), details: s('details'),
                  haupt: document.getElementById('status').textContent,
                  tech: document.getElementById('details-text').textContent}}; }}""")
        assert not z["rahmen"] and not z["aus"], z
        assert "konnten gerade nicht geladen werden" in z["haupt"] and "NAA" not in z["haupt"], z
        assert z["details"] and "NAA nicht eingerichtet" in z["tech"], z
    _seite(pruefen)


def test_ohne_naa_erscheint_anmelden_und_danach_stehen_die_optionen():
    """Cloud-Konto, NAA scheitert, kein Sitzungsmerkmal: Knopf „Anmelden“, weder Schalter noch Aus-Satz.
    Nach dem Anmeldefenster (hier ersetzt) geht das Merkmal als X-Addin-Session ans Gateway und die Optionen stehen."""
    def pruefen(seite):
        seite.evaluate("""() => {
          localStorage.removeItem('exo_addin_session');
          window.__kopf = null;
          ExoAnmeldung.erstelle = () => ({anmeldung: () => Promise.reject(new Error('NAA nicht eingerichtet')), kopf: () => ({})});
          ExoDialog.verfuegbar = () => true;
          ExoDialog.anmelden = () => Promise.resolve('merkmal-1');
          window.fetch = (u, o) => { if (String(u).indexOf('/senden/optionen') > -1) window.__kopf = (o && o.headers) || null;
            return Promise.resolve(new Response(JSON.stringify({aktiv: true, stand: 0, optionen: {
              signieren: {wert: true, aenderbar: true}, zertifikatshinweis: {wert: true, aenderbar: true},
              hinweis_art: {wert: true, aenderbar: true}, hinweis_ohne: {wert: true, aenderbar: true},
              verschluesseln: {wert: false, aenderbar: false, hinweis: 'x'}}}), {status: 200})); };
          exoOptionenStart();
        }""")
        seite.wait_for_function("getComputedStyle(document.getElementById('anmelden')).display !== 'none'")
        assert not seite.evaluate(_SICHT, "rahmen") and not seite.evaluate(_SICHT, "aus-hinweis")
        assert seite.evaluate("window.__kopf") is None            # ohne Anmeldung ging nichts ans Gateway (außer Protokoll)
        seite.click("#anmelden")
        seite.wait_for_function("getComputedStyle(document.getElementById('rahmen')).display !== 'none'")
        assert seite.evaluate("window.__kopf") == {"X-Addin-Session": "merkmal-1"}
        assert not seite.evaluate(_SICHT, "anmelden")
    _seite(pruefen)


def test_ohne_dialog_kein_anmelden_knopf_sondern_alltagssatz():
    def pruefen(seite):
        seite.evaluate("""() => {
          localStorage.removeItem('exo_addin_session');
          ExoAnmeldung.erstelle = () => ({anmeldung: () => Promise.reject(new Error('x')), kopf: () => ({})});
          ExoDialog.verfuegbar = () => false;
          window.fetch = () => Promise.resolve(new Response('{}', {status: 200}));
          exoOptionenStart();
        }""")
        seite.wait_for_function("document.getElementById('status').getAttribute('data-zustand') === 'fehler'")
        assert not seite.evaluate(_SICHT, "anmelden")
        assert "konnten gerade nicht geladen werden" in seite.inner_text("#status")
    _seite(pruefen)


def test_fehlermeldung_ist_eine_abgesetzte_zeile_hell_und_dunkel():
    """„Nicht gespeichert: …“ steht als Zeile mit eigenem Hintergrund und Rahmen, nicht als Fließtext."""
    def pruefen(seite):
        for thema in ("light", "dark"):
            seite.evaluate("(t) => document.documentElement.setAttribute('data-theme', t)", thema)
            seite.evaluate("""() => { const m = document.getElementById('m-signieren');
                m.textContent = 'Nicht gespeichert: Beispiel'; m.setAttribute('data-zustand', 'fehler'); }""")
            st = seite.evaluate("""() => { const c = getComputedStyle(document.getElementById('m-signieren'));
                return {bg: c.backgroundColor, rand: c.borderTopWidth, farbe: c.color}; }""")
            assert st["bg"] != "rgba(0, 0, 0, 0)" and st["rand"] == "1px", (thema, st)
        hell = seite.evaluate("() => { document.documentElement.setAttribute('data-theme','light'); return getComputedStyle(document.getElementById('m-signieren')).backgroundColor; }")
        dunkel = seite.evaluate("() => { document.documentElement.setAttribute('data-theme','dark'); return getComputedStyle(document.getElementById('m-signieren')).backgroundColor; }")
        assert hell != dunkel
    _seite(pruefen)
