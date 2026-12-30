"""Jede Seite der Oberfläche auf Telefonbreite — gemessen, nicht fotografiert.

Typischer Fehler: Knöpfe per `nowrap` neben einem Text lassen dem Text auf
dem Telefon nur wenige Zeichen, er steht Wort für Wort untereinander. Zwei
Dinge machen ihn unsichtbar:

* Bildschirmfotos ohne Urteil prüfen nichts.
* Listen, die per JavaScript aus einer API entstehen, sind in der
  Testumgebung leer („— noch keiner —“). Eine leere Liste kann nicht umbrechen.

Deshalb hier: Seitenliste aus der Routen-Momentaufnahme (eine neue Seite wird
automatisch mitgeprüft), Listen mit Beispieldaten gefüllt, und zwei Messungen
je Seite bei 320 und 393 px:

a) nichts ragt rechts aus dem Fenster, ausser in einem eigenen Rollbereich
   (`.tabellen-rollbereich`, wischbare Reiter). Weil `main` per `overflow-x:
   clip` abschneidet, rollt die Seite nie — die Dokumentbreite allein misst
   deshalb nichts; gemessen wird je Element.
b) kein zusammengequetschter Text: In einer waagerechten Flex-Zeile, in der
   ein Kind Knöpfe trägt, darf ein Kind mit Text (ohne Knöpfe) nicht unter
   GRENZE_PX schrumpfen. Genau die Form der Wächterzeile.

Beispieldaten: wo es geht über die echten Speicher (Setter der Module) — dann
liefert der echte Endpunkt das echte Format. Nur was Azure/EXO braucht, wird
nachgespielt.
"""
import json

import pytest

from test_ui_browser import _infrastruktur_fehlt, browser, server  # noqa: F401

GRENZE_PX = 120
# Ab so vielen Zeilen gilt ein schmaler Textblock als gequetscht.
# Kurzbeschriftungen in engen Spalten (1–2 Zeilen) sind kein Befund, ein Name
# Wort für Wort untereinander bricht auf 8+ Zeilen.
ZEILEN_MIN = 3
BREITEN = (393, 320)

# Routen, die keine Seite sind oder die man nicht aufrufen darf. Alles andere
# aus routes_snapshot.json, das mit 200 und text/html antwortet, wird geprüft.
NICHT_AUFRUFEN = {
    "/log/stream": "Server-Sent Events — die Antwort endet nie",
    "/auth/logout": "beendet die Sitzung des Tests",
    "/auth/callback": "Rücksprung von Entra, braucht einen Code",
    "/auth/start": "Weiterleitung zu Entra",
    "/auth/start-redirect": "Weiterleitung zu Entra",
    "/auth/login/microsoft": "Weiterleitung zu Entra",
}

# Seiten, die gemessen werden, deren Befund aber bewusst hingenommen wird —
# NUR mit Grund. Leer ist der Sollzustand.
BEFUND_AKZEPTIERT: dict[str, str] = {}


def _seiten() -> list[str]:
    from pathlib import Path
    schnappschuss = Path(__file__).parent / "routes_snapshot.json"
    return sorted(r["pfad"] for r in json.loads(schnappschuss.read_text())
                  if "GET" in r["methoden"] and "{" not in r["pfad"]
                  and not r["pfad"].startswith(("/static", "/api"))
                  and r["pfad"] not in NICHT_AUFRUFEN)


from beispieldaten import LANGER_NAME, WAECHTER, beispieldaten_anlegen as _beispieldaten_anlegen  # noqa: E402,F401


@pytest.fixture(scope="module")
def sitzung(browser, server):  # noqa: F811
    import sso
    mp = pytest.MonkeyPatch()
    mp.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    mp.setattr(sso, "_noch_gueltig", lambda p: True)
    _beispieldaten_anlegen(mp)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    yield keks
    mp.undo()


@pytest.fixture(scope="module")
def html_seiten(server, sitzung):  # noqa: F811
    """Die Seiten, die tatsächlich HTML liefern — ermittelt, nicht gepflegt."""
    import httpx
    import sso
    seiten = []
    with httpx.Client(base_url=server, cookies={sso.SESSION_COOKIE: sitzung},
                      timeout=15, follow_redirects=False) as c:
        for pfad in _seiten():
            r = c.get(pfad)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("text/html"):
                seiten.append(pfad)
    if len(seiten) < 15:
        _infrastruktur_fehlt(f"nur {len(seiten)} HTML-Seiten ermittelt: {seiten}")
    return seiten


# ── Messung ──────────────────────────────────────────────────────────────────

_MESSUNG = """([grenze, zeilenMin]) => {
  const sichtbar = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const name = e => (e.id ? '#' + e.id : e.tagName.toLowerCase()
                     + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\\s+/).join('.') : ''));
  // a) Abgeschnitten oder seitlich rollend. `main` hat `overflow-x: clip` als
  // Netz (style.css) — die Seite rollt dann nie, zu Breites wird still
  // abgeschnitten und ist unerreichbar. Gemessen wird deshalb nicht die
  // Dokumentbreite, sondern jedes Element in `main`, das rechts aus dem
  // Fenster ragt, ohne in einem EIGENEN Roll-/Schneidebereich zu stecken
  // (.tabellen-rollbereich, wischbare Reiter, Ellipsen). Das Netz von `main`
  // selbst zählt nicht als solcher Bereich.
  const ueberlauf = [];
  const haupt = document.querySelector('main') || document.body;
  const eingeschlossen = e => { for (let p = e.parentElement; p && p !== haupt; p = p.parentElement)
      if (getComputedStyle(p).overflowX !== 'visible') return true; return false; };
  // Gemeldet wird das ÄUSSERSTE Element, das hinausragt (sein Elternelement
  // passt noch) — nicht nur Blätter: Eine Tabelle mit `overflow: hidden`
  // schliesst ihre eigenen Zellen ein, ragt aber selbst hinaus.
  const ragt = e => e.getBoundingClientRect().right > innerWidth + 1;
  for (const e of haupt.querySelectorAll('*')) {
    if (!sichtbar(e) || !ragt(e) || eingeschlossen(e)) continue;
    if (e.parentElement && e.parentElement !== haupt && ragt(e.parentElement)) continue;
    ueberlauf.push(name(e) + ' bis x=' + Math.round(e.getBoundingClientRect().right));
    if (ueberlauf.length >= 5) break;
  }
  if (document.documentElement.scrollWidth > innerWidth + 1)
    ueberlauf.push('Dokument ' + document.documentElement.scrollWidth + ' px breit');
  const gequetscht = [];
  for (const c of document.body.querySelectorAll('*')) {
    const s = getComputedStyle(c);
    if (!s.display.includes('flex') || !s.flexDirection.startsWith('row') || !sichtbar(c)) continue;
    const kinder = [...c.children].filter(sichtbar);
    const knopf = k => k.matches('button, .btn') || k.querySelector('button, .btn');
    if (!kinder.some(knopf)) continue;
    for (const k of kinder) {
      if (knopf(k)) continue;
      const text = (k.innerText || '').trim();
      if (text.length < 12) continue;                       // Kurzbeschriftung, Symbol
      const r = k.getBoundingClientRect();
      if (r.width >= grenze) continue;
      // Schmal allein ist kein Fehler („nur bei Bedarf“ in einer engen Spalte).
      // Gequetscht heisst: der Text bricht auf ZEILEN_MIN+ Zeilen um, oder ein
      // Wort läuft über. Gemessen an der ersten Textzeile (Schrift des Blocks).
      const ks = getComputedStyle(k);
      const zeile = parseFloat(ks.lineHeight) || parseFloat(ks.fontSize) * 1.25;
      const zeilen = Math.round(r.height / zeile);
      if (zeilen < zeilenMin && k.scrollWidth <= k.clientWidth + 1) continue;
      gequetscht.push(name(k) + ' ' + Math.round(r.width) + ' px, ' + zeilen + ' Zeilen: „'
                      + text.replace(/\\s+/g, ' ').slice(0, 40) + '“');
    }
  }
  return {ueberlauf, gequetscht};
}"""


def _messen(browser, server, keks, pfad, breite):  # noqa: F811
    import sso
    ctx = browser.new_context(viewport={"width": breite, "height": 850})
    try:
        ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks,
                          "domain": "127.0.0.1", "path": "/"}])
        ctx.route("**/api/watchdog/status*",
                  lambda r: r.fulfill(status=200, content_type="application/json",
                                      body=json.dumps(WAECHTER)))
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.dismiss())
        pg.goto(f"{server}{pfad}", wait_until="domcontentloaded", timeout=30000)
        try:
            pg.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass                                            # Seiten mit Dauerabfrage
        pg.wait_for_timeout(300)
        return pg.evaluate(_MESSUNG, [GRENZE_PX, ZEILEN_MIN])
    finally:
        ctx.close()


@pytest.mark.parametrize("breite", BREITEN)
def test_keine_seite_laeuft_seitlich_ueber_oder_quetscht_text(browser, server, sitzung,  # noqa: F811
                                                              html_seiten, breite):
    befunde = []
    for pfad in html_seiten:
        m = _messen(browser, server, sitzung, pfad, breite)
        if (m["ueberlauf"] or m["gequetscht"]) and pfad not in BEFUND_AKZEPTIERT:
            befunde.append(f"{pfad}: " + "; ".join(
                [f"ragt hinaus ({', '.join(m['ueberlauf'])})"] * bool(m["ueberlauf"])
                + [f"gequetscht: {g}" for g in m["gequetscht"]]))
    assert not befunde, f"Bei {breite} px:\n  " + "\n  ".join(befunde)


def test_seitenliste_ist_vollstaendig(html_seiten):
    """Die Ermittlung muss die Hauptseiten finden — sonst prüft der Test still
    weniger, als er vorgibt."""
    for pfad in ("/", "/settings/betrieb", "/settings/exchange-lokal", "/log/warteschlange", "/relay", "/settings/routing", "/mailboxes", "/settings"):
        assert pfad in html_seiten, f"{pfad} fehlt in der ermittelten Seitenliste: {html_seiten}"


def test_beispieldaten_kommen_an(browser, server, sitzung):  # noqa: F811
    """Ohne gefüllte Listen misst der Test nur leere Platzhalter."""
    import sso
    ctx = browser.new_context(viewport={"width": 393, "height": 850})
    try:
        ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": sitzung,
                          "domain": "127.0.0.1", "path": "/"}])
        ctx.route("**/api/watchdog/status*",
                  lambda r: r.fulfill(status=200, content_type="application/json",
                                      body=json.dumps(WAECHTER)))
        pg = ctx.new_page()
        pg.goto(f"{server}/settings/betrieb", wait_until="domcontentloaded")
        pg.wait_for_function("() => document.querySelector('#wd-liste strong')", timeout=10000)
        assert LANGER_NAME in pg.inner_text("#wd-liste")
        pg.goto(f"{server}/settings/routing", wait_until="domcontentloaded")
        pg.wait_for_function("() => document.body.innerText.includes('onprem-beispiel')", timeout=10000)
        pg.goto(f"{server}/relay", wait_until="domcontentloaded")
        pg.wait_for_function("() => document.body.innerText.includes('10.99.0.21')", timeout=10000)
        pg.goto(f"{server}/mailboxes", wait_until="domcontentloaded")
        pg.wait_for_function("() => document.body.innerText.includes('postfach1@beispiel-firma.example')",
                             timeout=15000)
    finally:
        ctx.close()


# ── Knöpfe gerendert: eine Linie auf jeder Seite ─────────────────────────────
#
# Die Klassen allein (test_knopf_linie) sagen nicht, wie ein Knopf aussieht:
# Der Browser gibt <button> eine eigene Schrift, eine fehlende Dunkel-Regel
# lässt einen hellen Knopf aufleuchten, ein Inline-Stil ändert die Höhe. Hier
# wird gerendert gemessen, je Seite bei 1024 und 1280 px, hell und dunkel.

KNOPF_BREITEN = (1024, 1280)
# Höhe je Größenklasse in px (einzeilige Beschriftung). Eine Beschriftung, die
# umbricht, ist selbst ein Befund: Sie steht dann in einer zu schmalen Spalte.
KNOPF_HOEHE = {"btn-sm": 22, "btn": 32}
KNOPF_TOLERANZ = 3
# Seite → Grund. Leer ist der Sollzustand.
KNOPF_AKZEPTIERT: dict[str, str] = {}

_KNOPF_MESSUNG = """([hoehe, toleranz]) => {
  const sichtbar = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const name = e => (e.id ? '#' + e.id : e.tagName.toLowerCase()
      + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\\s+/).join('.') : ''))
      + ' „' + (e.innerText || e.value || '').trim().slice(0, 25) + '“';
  // Seiten mit eigenem Stylesheet (Add-in-Aufgabenbereich, Self-Service) haben
  // eigene Klassen; die Linie gilt für Seiten mit style.css.
  if (!document.querySelector('link[href*="/static/style.css"]')) return {schrift: [], hoehen: [], leuchtet: []};
  const erste = f => f.split(',')[0].replace(/["']/g, '').trim();
  // Feste Breite für Schlüssel, Kennungen und Konfigurationstext ist Absicht.
  const code = f => /mono|consolas|menlo|courier/i.test(f);
  const seite = erste(getComputedStyle(document.body).fontFamily);
  const hell = farbe => { const m = farbe.match(/\\d+(\\.\\d+)?/g); if (!m) return false;
    const [r, g, b, a] = m.map(Number); if (a === 0 || farbe === 'transparent') return false;
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 > 0.6; };
  const dunkel = document.documentElement.getAttribute('data-theme') === 'dark';
  const schrift = [], hoehen = [], leuchtet = [];
  for (const e of document.querySelectorAll('button, input, select, textarea, a.btn, label.btn')) {
    if (!sichtbar(e)) continue;
    const s = getComputedStyle(e);
    if (erste(s.fontFamily) !== seite && !code(s.fontFamily)) schrift.push(name(e) + ': ' + erste(s.fontFamily));
    if (e.classList.contains('btn') && !e.classList.contains('btn-toggle')) {
      const soll = e.classList.contains('btn-sm') ? hoehe['btn-sm'] : hoehe['btn'];
      const ist = Math.round(e.getBoundingClientRect().height);
      if (Math.abs(ist - soll) > toleranz) hoehen.push(name(e) + ': ' + ist + ' px statt ' + soll);
      if (dunkel && hell(s.backgroundColor)) leuchtet.push(name(e) + ': ' + s.backgroundColor);
    }
    if (dunkel && e.type === 'file') {
      const k = getComputedStyle(e, '::file-selector-button').backgroundColor;
      if (hell(k)) leuchtet.push(name(e) + ' Dateiknopf: ' + k);
    }
  }
  return {schrift: schrift.slice(0, 6), hoehen: hoehen.slice(0, 6), leuchtet: leuchtet.slice(0, 6)};
}"""


def _knoepfe_messen(browser, server, keks, pfad, breite):  # noqa: F811
    import sso
    ctx = browser.new_context(viewport={"width": breite, "height": 900})
    try:
        ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks,
                          "domain": "127.0.0.1", "path": "/"}])
        ctx.route("**/api/watchdog/status*",
                  lambda r: r.fulfill(status=200, content_type="application/json",
                                      body=json.dumps(WAECHTER)))
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.dismiss())
        pg.goto(f"{server}{pfad}", wait_until="domcontentloaded", timeout=30000)
        try:
            pg.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass                                            # Seiten mit Dauerabfrage
        pg.wait_for_timeout(300)
        erg = {}
        for thema in ("light", "dark"):
            pg.evaluate("t => document.documentElement.setAttribute('data-theme', t)", thema)
            pg.wait_for_timeout(50)
            erg[thema] = pg.evaluate(_KNOPF_MESSUNG, [KNOPF_HOEHE, KNOPF_TOLERANZ])
        return erg
    finally:
        ctx.close()


@pytest.mark.parametrize("breite", KNOPF_BREITEN)
def test_knoepfe_gerendert_einheitlich(browser, server, sitzung, html_seiten, breite):  # noqa: F811
    befunde = []
    for pfad in html_seiten:
        if pfad in KNOPF_AKZEPTIERT:
            continue
        for thema, m in _knoepfe_messen(browser, server, sitzung, pfad, breite).items():
            for art, liste in (("fremde Schrift", m["schrift"]), ("Höhe", m["hoehen"]),
                               ("hell im Dunkelmodus", m["leuchtet"])):
                if liste:
                    befunde.append(f"{pfad} [{thema}] {art}: " + "; ".join(liste))
    assert not befunde, f"Bei {breite} px:\n  " + "\n  ".join(befunde)


# ── Einstellungszeilen gerendert: Beschriftung über dem Feld ─────────────────
#
# Eine Einstellungszeile zeigt die Beschriftung ÜBER der Eingabe, auf jeder
# Breite. Erklärtexte laufen über die volle Breite ihrer Karte, nur das Feld
# ist begrenzt (höchstens 560 px); der „mehr“-Schalter steht links unter seinem Text. Und ein
# Speichern-Knopf hat überall dieselbe Größe. Klassen allein sagen das nicht —
# eine `max-width` am Elternteil verengt einen Text, ohne dass eine Klasse
# fehlt. Deshalb gerendert, je Seite bei 1280 und 390 px.

ZEILEN_BREITEN = (1280, 390)
ZEILEN_TOLERANZ = 3
# Seite → Grund. Leer ist der Sollzustand.
ZEILEN_AKZEPTIERT: dict[str, str] = {}

_ZEILEN_MESSUNG = """(tol) => {
  const sichtbar = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const text = e => '„' + (e.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 40) + '“';
  if (!document.querySelector('link[href*="/static/style.css"]')) return {oben: [], schmal: [], mehr: [], speichern: [], breit: [], kaestchen: []};
  const oben = [], schmal = [], mehr = [], speichern = [], breit = [], kaestchen = [];
  // Kästchen-Zeile (Beschriftung, dahinter ein Kästchen): Kästchen links neben der
  // Beschriftung auf derselben Höhe, Knöpfe rechts daneben, Erklärtext darunter bündig.
  for (const z of document.querySelectorAll('.settings-row')) {
    const l = z.firstElementChild, k = l && l.nextElementSibling;
    if (!l || l.tagName !== 'LABEL' || !k || !k.matches('input[type=checkbox]')) continue;
    if (!sichtbar(l) || !sichtbar(k)) continue;
    const lr = l.getBoundingClientRect(), kr = k.getBoundingClientRect(), km = (kr.top + kr.bottom) / 2;
    if (km < lr.top - tol || km > lr.bottom + tol || kr.right > lr.left + tol)
      kaestchen.push(text(l) + ': Kästchen nicht links neben der Beschriftung');
    for (const b of z.querySelectorAll(':scope > .btn')) {
      if (!sichtbar(b)) continue;
      const br = b.getBoundingClientRect(), bm = (br.top + br.bottom) / 2;
      if (Math.abs(bm - km) > br.height / 2 || br.left < lr.right - tol)
        kaestchen.push(text(l) + ': Knopf ' + text(b) + ' nicht rechts daneben');
    }
    for (const h of z.querySelectorAll(':scope > .hint')) {
      if (!sichtbar(h)) continue;
      const hr = h.getBoundingClientRect();
      if (hr.top < lr.bottom - tol || Math.abs(hr.left - lr.left) > tol)
        kaestchen.push(text(l) + ': Erklärtext nicht darunter bündig zur Beschriftung');
    }
  }
  // Felder einer Zeile höchstens 560 px (style.css, Feldgrenze).
  for (const f of document.querySelectorAll(':is(.settings-row, .settings-control) > :is(input:not([type=checkbox]):not([type=radio]), select, textarea)')) {
    if (!sichtbar(f)) continue;
    const w = Math.round(f.getBoundingClientRect().width);
    if (w > 560 + tol) breit.push((f.id ? '#' + f.id : f.tagName.toLowerCase()) + ': ' + w + ' px');
  }
  // Ein Knopf in der Zeile behält seine eigene Breite; gestreckt über die ganze
  // Zeile sieht er gesperrt aus wie ein gestrichelter Balken.
  for (const b of document.querySelectorAll(':is(.settings-row, .settings-control) > .btn')) {
    if (!sichtbar(b)) continue;
    const zw = b.parentElement.getBoundingClientRect().width, bw = b.getBoundingClientRect().width;
    if (zw > 300 && bw >= zw - tol) breit.push((b.id ? '#' + b.id : text(b)) + ': Knopf über die ganze Zeile (' + Math.round(bw) + ' px)');
  }
  for (const z of document.querySelectorAll('.settings-row')) {
    const l = z.firstElementChild, f = l && l.nextElementSibling;
    if (!l || l.tagName !== 'LABEL' || l.classList.contains('checkbox-label') || !f
        || f.matches('input[type=checkbox]')) continue;
    if (!sichtbar(l) || !sichtbar(f)) continue;
    if (l.getBoundingClientRect().bottom > f.getBoundingClientRect().top + tol)
      oben.push(text(l) + ' steht neben, nicht über dem Feld');
  }
  // Erklärtexte einer Zeile: in ihr oder direkt unter ihr.
  const hinweise = new Set();
  for (const z of document.querySelectorAll('.settings-row')) {
    z.querySelectorAll('.hint').forEach(h => hinweise.add(h));
    const n = z.nextElementSibling; if (n && n.classList.contains('hint')) hinweise.add(n);
  }
  for (const h of hinweise) {
    if (!sichtbar(h) || getComputedStyle(h).display === 'inline') continue;
    const k = h.closest('.settings-card, .card'); if (!k) continue;
    const ks = getComputedStyle(k), kr = k.getBoundingClientRect();
    const rechts = kr.left + parseFloat(ks.borderLeftWidth) + k.clientWidth - parseFloat(ks.paddingRight);
    const hr = h.getBoundingClientRect();
    if (hr.right < rechts - tol) schmal.push(text(h) + ': endet ' + Math.round(rechts - hr.right) + ' px vor dem Kartenrand');
  }
  for (const t of document.querySelectorAll('.hint-toggle')) {
    const h = t.previousElementSibling;
    if (!sichtbar(t) || !h || !sichtbar(h)) continue;
    const d = Math.round(t.getBoundingClientRect().left - h.getBoundingClientRect().left);
    if (Math.abs(d) > tol) mehr.push('„mehr“ unter ' + text(h) + ': ' + d + ' px eingerückt');
  }
  const groessen = {};
  for (const b of document.querySelectorAll('button, a.btn')) {
    if (!sichtbar(b) || (b.innerText || '').trim() !== 'Speichern' || b.closest('table, .modal, dialog')) continue;
    const h = Math.round(b.getBoundingClientRect().height);
    (groessen[h] = groessen[h] || []).push(b.id ? '#' + b.id : text(b.parentElement));
  }
  if (Object.keys(groessen).length > 1)
    speichern.push(Object.entries(groessen).map(([h, l]) => h + ' px: ' + l.slice(0, 4).join(', ')).join(' | '));
  return {oben: oben.slice(0, 6), schmal: schmal.slice(0, 6), mehr: mehr.slice(0, 6), speichern, breit: breit.slice(0, 6),
          kaestchen: kaestchen.slice(0, 6)};
}"""


def _zeilen_messen(browser, server, keks, pfad, breite):  # noqa: F811
    import sso
    ctx = browser.new_context(viewport={"width": breite, "height": 900})
    try:
        ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks,
                          "domain": "127.0.0.1", "path": "/"}])
        ctx.route("**/api/watchdog/status*",
                  lambda r: r.fulfill(status=200, content_type="application/json",
                                      body=json.dumps(WAECHTER)))
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.dismiss())
        pg.goto(f"{server}{pfad}", wait_until="domcontentloaded", timeout=30000)
        try:
            pg.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass                                            # Seiten mit Dauerabfrage
        pg.wait_for_timeout(300)
        return pg.evaluate(_ZEILEN_MESSUNG, ZEILEN_TOLERANZ)
    finally:
        ctx.close()


@pytest.mark.parametrize("breite", ZEILEN_BREITEN)
def test_einstellungszeilen_gerendert(browser, server, sitzung, html_seiten, breite):  # noqa: F811
    befunde = []
    for pfad in html_seiten:
        if pfad in ZEILEN_AKZEPTIERT:
            continue
        m = _zeilen_messen(browser, server, sitzung, pfad, breite)
        for art, liste in (("Beschriftung", m["oben"]), ("Erklärtext schmaler als die Karte", m["schmal"]),
                           ("„mehr“", m["mehr"]), ("Speichern-Knöpfe verschieden groß", m["speichern"]),
                           ("Feld breiter als 560 px", m["breit"]), ("Kästchen-Zeile", m["kaestchen"])):
            if liste:
                befunde.append(f"{pfad} {art}: " + "; ".join(liste))
    assert not befunde, f"Bei {breite} px:\n  " + "\n  ".join(befunde)


# ── Eingaben in einer Reihe stehen auf einer Höhe ────────────────────────────
#
# Felder und Knopf nebeneinander sind unten ausgerichtet. Steht in einer Zelle noch Text UNTER dem Feld, rückt genau
# dieses Feld nach oben, die anderen nicht. Der Hinweis gehört deshalb unter die ganze Reihe. Verborgene Reihen (Abo,
# Anbindung) werden zum Messen eingeblendet: Im Testbetrieb erscheinen sie sonst nie.

_REIHEN_MESSUNG = """(tol) => {
  const befunde = [];
  for (const z of document.querySelectorAll('[style*="flex-end"], [style*="align-items:end"]')) {
    if (!z.querySelector('input, select, button')) continue;
    for (let e = z; e && e !== document.body; e = e.parentElement) {
      if (e.tagName === 'DETAILS') e.open = true;
      if (e.hidden) e.hidden = false;
      if (getComputedStyle(e).display === 'none') e.style.setProperty('display', 'block', 'important');
    }
    if (!getComputedStyle(z).alignItems.endsWith('end')) continue;
    for (const zelle of z.children) {
      const felder = [...zelle.querySelectorAll('input:not([type=checkbox]):not([type=radio]):not([type=hidden]), select')]
        .filter(f => f.getBoundingClientRect().height > 0);
      if (!felder.length) continue;
      const unten = Math.max(...felder.map(f => f.getBoundingClientRect().bottom));
      const rest = Math.round(zelle.getBoundingClientRect().bottom - unten);
      if (rest > tol) befunde.push('#' + felder[0].id + ': ' + rest + ' px Text unter dem Feld');
    }
  }
  return befunde;
}"""


def test_eingaben_in_einer_reihe_stehen_auf_einer_hoehe(browser, server, sitzung, html_seiten):  # noqa: F811
    import sso
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    try:
        ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": sitzung, "domain": "127.0.0.1", "path": "/"}])
        befunde = []
        for pfad in html_seiten:
            pg = ctx.new_page()
            pg.goto(f"{server}{pfad}", wait_until="domcontentloaded", timeout=30000)
            pg.wait_for_timeout(300)
            befunde += [f"{pfad} {b}" for b in pg.evaluate(_REIHEN_MESSUNG, 4)]
            pg.close()
        assert not befunde, "\n  ".join(befunde)
    finally:
        ctx.close()
