"""Kopfleiste und Betriebsbänder: Menü bei wenig Platz, Zustand des Gateways, Ziel des Speicherplatz-Bands."""
import json

import pytest

from test_betriebsbaender import _seite
from test_ui_browser import browser, seite, server  # noqa: F401

ALLE_FUNKTIONEN = ("abwesenheit_aktiv", "smtp_relay_aktiv", "notbetrieb_sichtbar")


@pytest.fixture
def alle_menuepunkte(monkeypatch):
    from webui import deps
    for name in ALLE_FUNKTIONEN:
        monkeypatch.setitem(deps.templates.env.globals, name, lambda: True)


def _health(status, rumpf):
    """Antwort auf /health; rumpf=None: gar keine Verbindung."""
    def vorher(pg):
        def antwort(route):
            if rumpf is None:
                route.abort()
            else:
                typ = "application/json" if rumpf.startswith("{") else "text/html"
                route.fulfill(status=status, content_type=typ, body=rumpf)
        pg.route("**/health", antwort)
    return vorher


OK = _health(200, json.dumps({"status": "ok", "smtp_listener": True}))
STEHT = _health(503, json.dumps({"status": "degraded", "smtp_listener": False}))

_MENUE = """() => {
  const links = document.getElementById('nav-links');
  const punkte = [...links.querySelectorAll('ul a')];
  const drin = a => { const r = a.getBoundingClientRect(), b = links.getBoundingClientRect();
    return r.width > 0 && r.left >= b.left - 1 && r.right <= b.right + 1 && r.right <= innerWidth + 1; };
  return {zahl: punkte.length, sichtbar: punkte.filter(drin).length,
          symbol: document.getElementById('nav-toggle').getClientRects().length > 0,
          breite: document.documentElement.scrollWidth,
          konto: document.getElementById('user-initials-btn').getBoundingClientRect().right};
}"""


# ── Menü ─────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("breite", [320, 393, 601, 768, 1100, 1280])
def test_kein_menuepunkt_wird_ohne_menuesymbol_abgeschnitten(seite, alle_menuepunkte, breite):  # noqa: F811
    pg = seite("/log", breite=breite, vorher=OK)
    m = pg.evaluate(_MENUE)
    assert m["zahl"] == 9
    assert m["symbol"], f"{breite}px: kein Menüsymbol, {m}"
    pg.click("#nav-toggle")
    m = pg.evaluate(_MENUE)
    assert m["sichtbar"] == 9, m
    assert m["konto"] <= breite, m


def test_menue_bleibt_eine_zeile_wenn_alles_passt_und_folgt_der_fensterbreite(seite, alle_menuepunkte):  # noqa: F811
    pg = seite("/log", breite=1700, vorher=OK)
    m = pg.evaluate(_MENUE)
    assert not m["symbol"] and m["sichtbar"] == 9, m
    pg.set_viewport_size({"width": 900, "height": 850})
    pg.wait_for_function("document.getElementById('nav-toggle').getClientRects().length > 0")
    pg.set_viewport_size({"width": 1700, "height": 850})
    pg.wait_for_function("document.getElementById('nav-toggle').getClientRects().length === 0")


def test_offenes_menue_ist_im_querformat_ganz_erreichbar(seite, alle_menuepunkte):  # noqa: F811
    pg = seite("/log", breite=844, hoehe=300, vorher=OK)
    pg.click("#nav-toggle")
    letzter = pg.locator("#nav-links ul a").last
    letzter.scroll_into_view_if_needed()
    r = letzter.bounding_box()
    assert r["y"] + r["height"] <= 300, r


# ── Zustand des Gateways ─────────────────────────────────────────────────────

@pytest.mark.parametrize("breite", [320, 393, 1280])
def test_mailannahme_steht_wird_benannt_und_als_band_gezeigt(seite, breite):  # noqa: F811
    pg = seite("/settings", breite=breite, vorher=STEHT)
    assert pg.locator("#annahme-banner").is_hidden(), "erst nach der Bestätigung melden"
    pg.wait_for_selector("#annahme-banner", state="visible", timeout=15000)
    text = pg.locator("#nav-status-text")
    assert text.is_visible() is (breite > 350)
    assert text.text_content() == ("Mailannahme steht" if breite > 600 else "gestört")
    name = pg.evaluate("(() => { const n = document.querySelector('.nav-brand'); return [n.offsetWidth, n.offsetHeight]; })()")
    assert name[0] >= 90 and name[1] < 60, "der Name des Gateways bleibt lesbar"
    assert "nimmt gerade keine Mails an" in pg.locator("#annahme-banner").inner_text()
    assert pg.locator("#annahme-banner a").get_attribute("href") == "/log"
    assert pg.evaluate(_MENUE)["konto"] <= breite


@pytest.mark.parametrize("vorher", [_health(0, None), _health(502, "<html>Bad Gateway</html>")],
                         ids=["kein-netz", "proxyfehler"])
def test_ohne_antwort_des_gateways_steht_keine_verbindung(seite, vorher):  # noqa: F811
    pg = seite("/settings", breite=1280, vorher=vorher)
    pg.wait_for_function("document.getElementById('nav-dot').dataset.online === '0'")
    assert pg.locator("#nav-status-text").is_visible()
    assert pg.locator("#nav-status-text").inner_text() == "keine Verbindung"
    assert pg.locator("#annahme-banner").is_hidden()


def test_host_der_gar_nicht_antwortet_bleibt_nicht_online(seite):  # noqa: F811
    """Startet der Host neu, wird die Verbindung nicht abgelehnt, der Abruf hängt."""
    def vorher(pg):
        pg.add_init_script("window.HEALTH_GRENZE_MS = 300")
        pg.route("**/health", lambda route: None)                      # nie beantwortet
    pg = seite("/settings", breite=1280, vorher=vorher)
    pg.wait_for_function("document.getElementById('nav-status-text').textContent === 'keine Verbindung'", timeout=5000)


def test_kurzer_ausfall_beim_start_meldet_nichts(seite):  # noqa: F811
    """Beim Start antwortet die Oberfläche, bevor der SMTP-Listener bedient."""
    rufe = []

    def vorher(pg):
        def antwort(route):
            rufe.append(1)
            bereit = len(rufe) > 1
            route.fulfill(status=200 if bereit else 503, content_type="application/json",
                          body=json.dumps({"smtp_listener": bereit}))
        pg.route("**/health", antwort)
    pg = seite("/settings", vorher=vorher)
    pg.wait_for_timeout(6000)
    assert len(rufe) == 2
    assert pg.locator("#annahme-banner").is_hidden()
    assert pg.locator("#nav-status-text").text_content() == "online"


def test_band_zur_mailannahme_nur_fuer_die_verwaltung(monkeypatch):
    assert 'id="annahme-banner"' in _seite(monkeypatch)
    assert 'id="annahme-banner"' not in _seite(monkeypatch, rolle="editor")
    assert 'id="annahme-banner"' not in _seite(monkeypatch, angemeldet=False)


def test_health_trennt_oberflaeche_und_mailannahme(monkeypatch):
    """Der Vertrag, auf den sich Kopfleiste, Container-Prüfung und Wächter stützen."""
    from fastapi.testclient import TestClient

    import health_check
    from webui.app import app
    c = TestClient(app)
    for bedient, code, status in ((True, 200, "ok"), (False, 503, "degraded")):
        monkeypatch.setattr(health_check, "_smtp_listener_ok", lambda b=bedient: b)
        r = c.get("/health")
        assert (r.status_code, r.json()["status"], r.json()["smtp_listener"]) == (code, status, bedient)


# ── Speicherplatz ────────────────────────────────────────────────────────────

def _platzband(monkeypatch, posten):
    html = _seite(monkeypatch, platz={"grund": "belegung", "pct": 93.0, "free_mb": 100.0, "prognose": None,
                                      "posten": [{"name": posten, "mb": 5000.0, "hebel": ""}] if posten else []})
    band = html[html.index('id="plattenplatz-banner"'):]
    return band[:band.index("</div>")]


@pytest.mark.parametrize("posten,ziel", [
    (None, "/settings/betrieb#log-retention"),
    ("logs", "/settings/betrieb#log-retention"),
    ("mta", "/settings/betrieb#log-retention"),
    ("mail_audit.db", "/settings/betrieb#nachweis-retention"),
    ("portal", "/settings/smime#portal"),
    ("portal.db", "/settings/smime#portal"),
    ("held_mails", "/log/warteschlange"),
    ("notbetrieb", "/notbetrieb"),
])
def test_platzband_fuehrt_zum_hebel_des_groessten_postens(monkeypatch, posten, ziel):
    band = _platzband(monkeypatch, posten)
    assert f'href="{ziel}"' in band
    assert 'href="/"' not in band


@pytest.mark.parametrize("pfad,feld", [("/settings/betrieb", "log-retention"), ("/settings/smime", "portal"),
                                       ("/settings/betrieb", "maintenance")])
def test_ziele_des_platzbands_gibt_es(seite, pfad, feld):  # noqa: F811
    pg = seite(f"{pfad}#{feld}", breite=1280, vorher=OK)
    pg.wait_for_timeout(500)
    r = pg.locator(f"#{feld}").bounding_box()
    assert r and 0 <= r["y"] < 850, r


# ── ACME-Schlüssel ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("nutzer,gesperrt", [([], True), ([{"email": "max@firma.at", "key_exists": True}], False)])
def test_acme_schluessel_knopf_nur_mit_auswaehlbarem_postfach(seite, nutzer, gesperrt):  # noqa: F811
    def vorher(pg):
        OK(pg)
        pg.route("**/api/acme/account-users", lambda r: r.fulfill(
            status=200, content_type="application/json", body=json.dumps({"ok": True, "users": nutzer})))
    pg = seite("/debug", breite=1280, vorher=vorher)
    pg.wait_for_function("!document.getElementById('acme-reset-user').textContent.includes('wird geladen')")
    assert pg.locator("#acme-reset-btn").is_disabled() is gesperrt
