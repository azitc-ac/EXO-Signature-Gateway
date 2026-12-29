"""Bereich „Info“ in beiden Aufgabenbereichen im echten Browser: echter Server, echte Messung, echte Anmeldung
(Sitzungsmerkmal im Speicher des Aufgabenbereichs); ersetzt ist nur Office.js.

Läuft im Browser-Job der CI; ohne Chromium wird übersprungen."""
from datetime import datetime, timedelta, timezone

import pytest

import addin_laufzeit as al
import settings_store
import sso

ERIKA = "erika@firma-test.example"
HEUTE = "1.17.64"
SEITEN = {"verfassen": "/addin/compose", "senden": "/addin/senden/optionen"}
BEIDE = pytest.mark.parametrize("art", list(SEITEN))

OFFICE = """(() => { const [plattform, sitzung] = %s;
  if (sitzung) localStorage.setItem('exo_addin_session', sitzung);
  const ja = {status: 'succeeded', value: ''};
  window.Office = {HostType: {Outlook: 'Outlook'}, AsyncResultStatus: {Succeeded: 'succeeded'}, EventType: {},
    onReady: cb => window.addEventListener('load', () => cb({host: 'Outlook'})),
    context: {diagnostics: {platform: plattform}, requirements: {isSetSupported: () => false},
      ui: {displayDialogAsync: () => {}},
      mailbox: {userProfile: {emailAddress: '%s'}, getUserIdentityTokenAsync: cb => cb({status: 'failed', error: {message: 'x'}}),
                item: {body: {getTypeAsync: cb => cb(ja)}}}}}; })()"""


@pytest.fixture
def werte(monkeypatch):
    w = {"MAILBOX_CONFIG": {ERIKA: {"sig": True, "template": "default"}}, "BOOTSTRAP_CLIENT_ID": "",
         "_ADDIN_VERFASSEN_STAND": {"version": "1.17.40"}, "_ADDIN_SENDEN_STAND": {"version": "1.17.41"}}
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w[k] if k in w else alt(k, *a, **kw))
    monkeypatch.setattr(al, "_gateway", lambda: HEUTE)
    import graph_client
    import signature_engine

    async def _person(email):
        return graph_client.UserData(mail=email, displayName="Erika Mustermann")
    monkeypatch.setattr(graph_client, "get_user", _person)
    monkeypatch.setattr(signature_engine, "render", lambda u, t, extra=None: ("<p>Erika Mustermann, Beratung</p>", ""))
    import smime_optionen
    monkeypatch.setattr(smime_optionen, "aktiv", lambda: True)
    return w


def _messen(art, client, js, gateway, tage=0):
    assert al.gesehen(ERIKA, client + (al.SENDEN if art == "senden" else ""), js,
                      datetime.now(timezone.utc) - timedelta(days=tage), gateway=gateway)


def _oeffnen(art, pruefen, plattform="PC", angemeldet=True, thema="light", breite=320, status=None):
    """Aufgabenbereich öffnen und prüfen. `status`: veränderliches [Statuscode] für den Info-Abruf (None = echt)."""
    import json
    sync_api = pytest.importorskip("playwright.sync_api")
    from fastapi.testclient import TestClient
    from webui.app import app
    c = TestClient(app, base_url="http://testserver")
    sitzung = sso.create_session_cookie(ERIKA, role=sso.ROLE_SELF) if angemeldet else ""

    def weiter(route):
        q = route.request
        if not q.url.startswith("http://testserver"):
            return route.abort()
        if status and status[0] and "/api/addin/info" in q.url:
            return route.fulfill(status=status[0], body="<html>kaputt</html>")
        c.cookies.clear()
        kopf = {k: v for k, v in q.headers.items() if k in ("authorization", "x-addin-session", "content-type")}
        r = c.request(q.method, q.url.replace("http://testserver", ""), headers=kopf, content=q.post_data,
                      follow_redirects=False)
        route.fulfill(status=r.status_code, body=r.content,
                      headers={"content-type": r.headers.get("content-type", "text/html")})
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:                                  # noqa: BLE001
            pytest.skip(f"Chromium fehlt: {exc}")
        ctx = b.new_context(color_scheme=thema, viewport={"width": breite, "height": 900})
        ctx.add_init_script(OFFICE % (json.dumps([plattform, sitzung]), ERIKA))
        ctx.route("**/*", weiter)
        seite = ctx.new_page()
        fehler = []
        seite.on("pageerror", lambda e: fehler.append(str(e)))
        seite.goto("http://testserver" + SEITEN[art])
        seite.wait_for_function("""() => { const k = document.querySelector('.exo-info-kopf');
            return k && k.textContent && !k.textContent.includes('geladen'); }""")
        try:
            pruefen(seite)
            assert not fehler, fehler
        finally:
            b.close()


def _kopf(seite):
    return seite.inner_text(".exo-info > summary").strip()


def _auf(seite):
    seite.click(".exo-info > summary")
    return seite.inner_text(".exo-info-inhalt")


def _it(seite) -> str:
    """Die zugeklappten Angaben für die IT aufklappen und lesen."""
    seite.evaluate("document.querySelector('.exo-info-it').open = true")
    return seite.inner_text(".exo-info-it")


@BEIDE
def test_aktuell(werte, art):
    _messen(art, "PC", HEUTE, HEUTE)

    def pruefen(seite):
        assert _kopf(seite) == "Info: aktuell"
        assert not seite.is_visible(".exo-info-inhalt"), "zugeklappt"
        t = _auf(seite)
        assert "Das Add-in ist auf dem neuesten Stand." in t and HEUTE not in t, "Fassungen erst nach dem Aufklappen"
        t = _it(seite)
        assert f"Code {HEUTE}, gemeldet am " in t and f"Gateway: {HEUTE}" in t
        assert "Add-in-Fassung im Gateway: " + {"verfassen": "1.17.40", "senden": "1.17.41"}[art] in t
        assert ("noch das alte Add-in, Code " in t) == (art == "verfassen")
    _oeffnen(art, pruefen)


@BEIDE
def test_veraltet_schon_zugeklappt_erkennbar(werte, art):
    _messen(art, "PC", "1.17.44", "1.17.60", tage=2)

    def pruefen(seite):
        assert _kopf(seite) == "Info: Outlook neu starten"
        t = _auf(seite)
        assert "Das Add-in ist nicht aktuell. Beende Outlook ganz und starte es neu." in t
        assert "Code 1.17.44, gemeldet am " in _it(seite) and f"Gateway: {HEUTE}" in _it(seite)
    _oeffnen(art, pruefen)


@BEIDE
def test_nie_gemeldet(werte, art):
    def pruefen(seite):
        assert _kopf(seite) == "Info: noch keine Angabe"
        assert "Der Stand wird angezeigt, sobald du" in _auf(seite) and "Outlook (" not in _it(seite)
    _oeffnen(art, pruefen)


def test_der_kopf_gilt_dem_benutzten_outlook_alle_stehen_darunter(werte):
    _messen("verfassen", "OfficeOnline", HEUTE, HEUTE)
    _messen("verfassen", "PC", "1.17.44", "1.17.60")                    # später gemeldet, stünde sonst oben

    def pruefen(seite):
        assert _kopf(seite) == "Info: aktuell"
        _auf(seite)
        zeilen = [z for z in _it(seite).splitlines() if z.startswith("Outlook (")]
        assert len(zeilen) == 2 and "Web" in zeilen[0], "das benutzte steht oben"
    _oeffnen("verfassen", pruefen, plattform="OfficeOnline")


def test_benutztes_outlook_ohne_meldung_zeigt_nicht_den_stand_eines_anderen(werte):
    _messen("verfassen", "PC", HEUTE, HEUTE)

    def pruefen(seite):
        assert _kopf(seite) == "Info: noch keine Angabe"
        assert "Der Stand wird angezeigt" in _auf(seite) and _it(seite).count("Outlook (") == 1
    _oeffnen("verfassen", pruefen, plattform="Mac")


@pytest.mark.parametrize("plattform", ["", "Universal"])
def test_unbestimmbares_outlook_wird_nicht_gekennzeichnet_der_dringendste_zustand_zaehlt(werte, plattform):
    _messen("verfassen", "OfficeOnline", HEUTE, HEUTE)
    _messen("verfassen", "PC", "1.17.44", "1.17.60", tage=1)

    def pruefen(seite):
        assert _kopf(seite) == "Info: Outlook neu starten"
        _auf(seite)
        assert seite.locator(".exo-info-hier").count() == 0
    _oeffnen("verfassen", pruefen, plattform=plattform)


def test_neben_einer_testkopie_ist_offen_welches_add_in_es_ist(werte):
    _messen("senden", "PC", HEUTE, HEUTE)
    _messen("senden", "PC-test", "1.17.44", "1.17.60")

    def pruefen(seite):
        _auf(seite)
        assert "PC, Testkopie" in _it(seite)
    _oeffnen("senden", pruefen)


@BEIDE
@pytest.mark.parametrize("code", [500, 200])                      # 200 mit HTML: ein vorgeschalteter Proxy antwortet
def test_abruf_gescheitert_laesst_den_rest_bedienbar_und_laesst_sich_wiederholen(werte, art, code):
    _messen(art, "PC", HEUTE, HEUTE)
    status = [code]

    def pruefen(seite):
        assert _kopf(seite) == "Info: gerade nicht abrufbar"
        if art == "senden":
            seite.wait_for_selector("#o-signieren:enabled")
        else:
            seite.wait_for_selector("#btn-insert:enabled")
        status[0] = 0
        seite.click(".exo-info > summary")
        seite.wait_for_function("document.querySelector('.exo-info-kopf').textContent === ': aktuell'")
    _oeffnen(art, pruefen, status=status)


@BEIDE
def test_ohne_anmeldung_steht_dort_kein_stand(werte, art):
    _messen(art, "PC", HEUTE, HEUTE)

    def pruefen(seite):
        assert _kopf(seite) == "Info: nicht angemeldet"
        assert "Melde dich oben an" in _auf(seite) and HEUTE not in seite.inner_text(".exo-info")
    _oeffnen(art, pruefen, angemeldet=False)


def test_abmelden_leert_den_stand(werte):
    _messen("verfassen", "PC", HEUTE, HEUTE)

    def pruefen(seite):
        seite.click("#abmelden-zeile a")
        assert _kopf(seite) == "Info: nicht angemeldet"
    _oeffnen("verfassen", pruefen)


@BEIDE
def test_schmal_ohne_ueberlauf_und_farben_je_zustand_hell_und_dunkel(werte, art):
    _messen(art, "PC", "1.17.44", "1.17.60")
    _messen(art, "OfficeOnline", HEUTE, HEUTE)
    farben = {}

    def pruefen(seite):
        _auf(seite)
        _it(seite)
        breit = seite.evaluate("""() => [...document.querySelectorAll('.exo-info, .exo-info *')]
            .filter(e => e.getBoundingClientRect().right > innerWidth || e.scrollWidth > e.clientWidth + 1 && e.clientWidth)
            .map(e => e.className)""")
        assert not breit, breit
        thema = seite.evaluate("document.documentElement.dataset.theme")
        farben[thema] = seite.evaluate("""() => { const s = document.querySelector('.exo-info-satz');
            return ['veraltet', 'aktuell'].map(z => { s.dataset.zustand = z; return getComputedStyle(s).color; })
              .concat(getComputedStyle(document.querySelector('.exo-info-it > summary')).color); }""")
    for thema in ("light", "dark"):
        _oeffnen(art, pruefen, thema=thema)
    assert farben["light"][0] != farben["light"][1] and farben["dark"][0] != farben["dark"][1], farben
    assert all(h != d for h, d in zip(farben["light"], farben["dark"])), farben
