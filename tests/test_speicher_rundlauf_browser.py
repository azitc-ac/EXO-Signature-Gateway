"""Speichern-Knöpfe im Browser, auf jeder Seite: beim Öffnen gesperrt, nach einer Änderung frei, nach dem Sichern wieder zu.

Die Antworten auf schreibende Anfragen sind nachgebaut (ok), gespeichert wird nichts. Lesende Anfragen beantwortet der Server
des Tests, verzögert: Werte, die erst per Abruf kommen, dürfen nicht als Änderung des Benutzers gelten.
"""
from test_ui_browser import browser, server  # noqa: F401 — überspringt ohne Browser

from playwright.sync_api import Error as PlaywrightError  # noqa: E402
from test_mobil_alle_seiten import html_seiten, sitzung  # noqa: E402,F401

# Seite → Antworten lesender Abrufe, ohne die eine Karte in der Testumgebung leer bliebe
ANTWORTEN = {
    "**/api/hub/config": {"ok": True, "base_url": "https://hub.example", "email": "max@firma.example", "name": "Max", "company": "Firma"},
    "**/api/hub/billing/me": {"ok": True, "billing_mode": "invoice", "billing_company": "Firma", "billing_address": "Weg 1", "billing_contact": "Max",
                              "billing_vat": "", "billing_website": "", "balance_cents": 0, "ledger": []},
    "**/api/digicert/config": {"ok": True, "configured": True, "org_id": "77", "validity_days": "365", "payment_method": "balance"},
}

# Knopf → Grund, warum der Rundlauf für ihn nicht gilt
AUSNAHMEN: dict[str, str] = {}

VORBEREITEN = """window.confirm = () => true; window.alert = () => {}; window.prompt = () => 'x'; window.__posts = 0;
const echt = window.fetch;
window.fetch = (u, o) => (o && o.method && o.method !== 'GET')
  ? (window.__posts++, new Promise(r => setTimeout(() => r(new Response('{"ok":true}', {status: 200, headers: {'Content-Type': 'application/json'}})), 30)))
  : echt(u, o);"""

KNOEPFE = "[...document.querySelectorAll('button[data-wache],button[data-wache-container]')].map(b => b.id).filter(Boolean)"

RUNDLAUF = """async id => {
  const warte = ms => new Promise(r => setTimeout(r, ms));
  const b = document.getElementById(id);
    if (!b) return '';
    if (!b.disabled) return 'beim Öffnen frei';
    const felder = (b.dataset.wache || '').split(',').map(s => document.getElementById(s.trim())).filter(Boolean);
    const box = b.dataset.wacheContainer && document.querySelector(b.dataset.wacheContainer);
    if (box) felder.push(...box.querySelectorAll('input,select,textarea'));
    let geaendert = false;
    for (const e of felder) {
      if (e.disabled || ['hidden', 'file', 'radio'].includes(e.type)) continue;
      if (e.type === 'checkbox') e.checked = !e.checked;
      else if (e.tagName === 'SELECT') { const o = [...e.options].find(o => o.value !== e.value && !o.disabled && !o.value.startsWith('__')); if (!o) continue; e.value = o.value; }
      else if (e.type === 'number' || e.type === 'range') { const v = parseInt(e.value, 10) || 0; e.value = String(v + 1); if (e.value === String(v)) e.value = String(v - 1); }
      else if (e.type === 'time') e.value = '06:31';
      else if (e.type === 'email') e.value = 'neu@firma.example';
      else if (e.type === 'password') e.value = 'Geaendert-12345';
      else e.value = 'neu.firma.example';
      e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true}));
      geaendert = true; break;
    }
    if (!geaendert) return '';
    await warte(40);
    if (b.disabled) return 'nach der Änderung gesperrt';
    const n = window.__posts;
    b.click();
    await warte(1100);
    if (window.__posts === n) return '';                 // Eingabe abgelehnt (Pflichtfeld, Format): nichts gesendet
    return document.contains(b) && !b.disabled ? 'nach dem Speichern noch frei' : '';
}"""


def _beantworten(antwort):
    def tun(route):
        route.fulfill(json=antwort)
    return tun


def test_jeder_speichern_knopf_macht_den_rundlauf(browser, server, html_seiten, sitzung):  # noqa: F811
    import sso
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": sitzung, "domain": "127.0.0.1", "path": "/"}])
    for muster, antwort in ANTWORTEN.items():
        ctx.route(muster, _beantworten(antwort))
    fehler = []
    geprueft = 0
    for pfad in html_seiten:
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.accept())
        pg.add_init_script(VORBEREITEN)

        def oeffnen():
            pg.goto(server + pfad, wait_until="domcontentloaded", timeout=20000)
            pg.wait_for_timeout(500)
        oeffnen()
        for knopf in pg.evaluate(KNOEPFE):
            geprueft += 1
            if knopf in AUSNAHMEN:
                continue
            try:
                was = pg.evaluate(RUNDLAUF, knopf)
            except PlaywrightError:                    # Seite lädt nach dem Speichern neu: auch das ist ein neuer Ausgangsstand
                oeffnen()
                continue
            if was:
                fehler.append(f"{pfad}: {knopf} {was}")
        pg.close()
    ctx.close()
    assert geprueft > 40, "Knöpfe nicht gefunden"
    assert not fehler, "\n".join(fehler)


def test_offene_eingabe_ueberlebt_das_speichern_nebenan(browser, server, sitzung):  # noqa: F811
    """Mailfluss lädt nach jedem Speichern die ganze Seite neu. Halb Ausgefülltes in einer anderen Karte bleibt."""
    import sso
    ctx = browser.new_context(viewport={"width": 390, "height": 850})
    ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": sitzung, "domain": "127.0.0.1", "path": "/"}])
    pg = ctx.new_page()
    pg.add_init_script(VORBEREITEN)
    pg.goto(server + "/settings/routing#direkt-helo", wait_until="load", timeout=20000)
    pg.wait_for_timeout(500)
    pg.check("#direkt-aktiv")
    pg.fill("#direkt-helo", "neu.firma.example")
    pg.evaluate("laden()")
    pg.wait_for_timeout(400)
    assert pg.input_value("#direkt-helo") == "neu.firma.example" and pg.is_enabled("#direkt-btn")
    pg.click("#direkt-btn")
    pg.wait_for_timeout(600)
    assert pg.is_disabled("#direkt-btn"), "gespeichert"
    pg.evaluate("zeichneDirekt({helo: 'vom.server.example'}, {})")
    assert pg.input_value("#direkt-helo") == "vom.server.example" and pg.is_disabled("#direkt-btn")
    ctx.close()
