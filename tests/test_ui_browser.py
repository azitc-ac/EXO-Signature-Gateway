"""Oberflächen-Tests im echten Browser.

WOFÜR
-----
Die übrigen Tests lesen Quelltext. Das genügt für Verträge und Rechenwege, aber
nicht für die Oberfläche: Ob ein Kästchen neben seiner Beschriftung steht, ob
ein Knopf sichtbar ist, ob eine Zeilenbegrenzung greift — das entscheidet sich
erst aus HTML, CSS und JavaScript zusammen, und keine dieser Fragen lässt sich
aus einer Datei beantworten.

Die Tests sichern Fehlerbilder, die nur im Zusammenspiel sichtbar werden, etwa:

* `flex-wrap` lässt ein Ankreuzfeld bei schmaler Anzeige unter seine
  Beschriftung rutschen.
* Eine Zeilenbegrenzung für lange Erklärtexte, die im CSS nur für `p` und `div`
  gilt, lässt einen `span` unbegrenzt; die Überlaufmessung fällt dann immer
  negativ aus.
* Zwischen geändertem Feld und Speichern-Knopf liegen mehrere Bildschirmhöhen.
* Ein Auswahlfeld ist mit einem Bezugsweg vorbelegt, über den sich gar nicht
  sammelbestellen lässt.

AUSFÜHRUNG
----------
Braucht `playwright` (Fassung in tests/requirements-browser.txt) und einen
Chromium. Fehlt eines, werden die Tests übersprungen — lokal bequem.
Lokal:  .venv/bin/python -m pytest tests/test_ui_browser.py

⚠️ In der CI läuft ein eigener Job mit BROWSER_PFLICHT=1. Dann ist fehlende
Infrastruktur (kein playwright, kein Chromium, Server nicht hoch) ein FEHLER,
kein Überspringen — sonst wäre der Lauf grün, weil alles übersprungen wurde.
"""
import re
from beispieldaten import setze  # noqa: E402
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

PFLICHT = os.environ.get("BROWSER_PFLICHT") == "1"


def _infrastruktur_fehlt(grund: str):
    """Überspringen — außer im Pflichtmodus der CI, dort ist es ein Fehler."""
    if PFLICHT:
        pytest.fail(f"BROWSER_PFLICHT: {grund}", pytrace=False)
    pytest.skip(grund)


try:
    import playwright  # noqa: F401
    import uvicorn  # noqa: F401
except ImportError as exc:
    if PFLICHT:
        raise RuntimeError(f"BROWSER_PFLICHT, aber {exc}") from exc
    pytest.skip(f"playwright/uvicorn nicht installiert: {exc}", allow_module_level=True)

from playwright.sync_api import sync_playwright  # noqa: E402


def _freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server():
    """Die Anwendung als echter HTTP-Server, damit ein Browser sie laden kann.

    Bewusst kein Zugriff auf den laufenden Container: Ein Test, der eine
    bestimmte Maschine voraussetzt, läuft nirgends sonst — und er könnte
    Produktivdaten verändern.
    """
    import uvicorn
    from webui.app import app

    port = _freier_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical",
                            lifespan="off")
    server = uvicorn.Server(config)
    faden = threading.Thread(target=server.run, daemon=True)
    faden.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    else:
        _infrastruktur_fehlt("Server ist nicht hochgekommen")
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    faden.join(timeout=5)


@pytest.fixture(scope="module")
def browser():
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            yield b
            b.close()
    except Exception as exc:                       # kein Browser installiert
        _infrastruktur_fehlt(f"Chromium nicht startbar: {str(exc)[:80]}")


@pytest.fixture
def seite(browser, server, monkeypatch):
    """Angemeldete Sitzung als Verwaltung, Fenstergrösse wie ein Telefon."""
    import sso

    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)

    offen = []

    def oeffnen(pfad, breite=393, hoehe=850, thema="light", vorher=None):
        ctx = browser.new_context(viewport={"width": breite, "height": hoehe})
        offen.append(ctx)
        ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks,
                          "domain": "127.0.0.1", "path": "/"}])
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.accept())
        if vorher:
            vorher(pg)          # Antworten vorbereiten, bevor die Seite lädt
        pg.goto(f"{server}{pfad}", wait_until="domcontentloaded", timeout=30000)
        pg.evaluate("t => document.documentElement.setAttribute('data-theme', t)", thema)
        pg.wait_for_timeout(400)
        return pg

    yield oeffnen
    for ctx in offen:            # eine offene Seite fragt sonst im nächsten Test weiter ab
        ctx.close()


# ── Ankreuzfelder stehen neben ihrer Beschriftung ────────────────────────────

@pytest.mark.parametrize("breite,schrift", [(393, None), (393, 20), (320, 24)])
def test_kaestchen_bleibt_neben_seiner_beschriftung(seite, breite, schrift):
    """⚠️ `flex-wrap:wrap` liess das Kästchen in eine eigene Zeile rutschen; die
    Beschriftung stand darunter wie eine Überschrift, die Zugehörigkeit war
    nicht mehr zu sehen. Bei grosser Schrift auf schmaler Anzeige tritt es
    zuerst auf — genau der Fall, den ein Blick auf einen 1280er Bildschirm
    nicht zeigt.
    """
    pg = seite("/settings/smime", breite=breite)
    if schrift:
        pg.add_style_tag(content=f"body{{font-size:{schrift}px!important}}")
        pg.wait_for_timeout(200)
    kaputt = pg.evaluate("""() => {
      const fehler = [];
      document.querySelectorAll('input[type=checkbox][id]').forEach(cb => {
        const lb = document.querySelector(`label[for="${CSS.escape(cb.id)}"]`);
        if (!lb) return;
        const a = cb.getBoundingClientRect(), b = lb.getBoundingClientRect();
        if (!a.height || !b.height) return;               // unsichtbar
        if (b.left < a.right - 2) fehler.push(cb.id);     // Beschriftung nicht rechts daneben
      });
      return fehler;
    }""")
    assert not kaputt, f"Kästchen und Beschriftung getrennt bei {breite}px: {kaputt}"


# ── Lange Erklärtexte ────────────────────────────────────────────────────────

def test_lange_erklaertexte_bekommen_einen_schalter_der_wirkt(seite):
    """Zwei Fehler in einem: Der Schalter fehlte (CSS-Selektor auf `p`/`div`
    verengt), und ein Schalter, der nichts aufklappt, wäre schlimmer als keiner.
    """
    pg = seite("/settings/smime")
    pg.wait_for_timeout(700)
    zu_lang = pg.evaluate("""() => [...document.querySelectorAll('.hint')]
        .filter(el => {
          const r = el.getBoundingClientRect();
          if (!r.height) return false;
          const zh = parseFloat(getComputedStyle(el).lineHeight) || 16;
          const hatSchalter = !!(el.nextElementSibling &&
                el.nextElementSibling.classList.contains('hint-toggle'));
          return !hatSchalter && Math.round(r.height / zh) >= 3;
        })
        .map(el => (el.textContent || '').trim().slice(0, 60))""")
    assert not zu_lang, ("Erklärtexte über zwei Zeilen ohne Schalter:\n  "
                         + "\n  ".join(zu_lang))

    # Und der Schalter muss etwas bewirken
    hat = pg.evaluate("""() => {
      const s = document.querySelector('.hint-toggle');
      if (!s) return null;
      const p = s.previousElementSibling;
      const vorher = p.getBoundingClientRect().height;
      s.click();
      return {vorher, nachher: p.getBoundingClientRect().height};
    }""")
    if hat:
        assert hat["nachher"] > hat["vorher"] + 4, (
            f"Schalter klappt nichts auf: {hat}")


def test_nachtraeglich_gesetzter_hinweis_bekommt_einen_schalter(seite):
    """Ein Hinweis, der beim Seitenaufbau leer ist und dessen Text ein Skript
    erst danach setzt (DMARC-Ziel, „Letzter Abruf …“), darf beim nächsten resize
    nicht OHNE Schalter auf zwei Zeilen gekürzt werden (abgeschnitten, nicht
    aufklappbar). `data-clamp="nie"` aus der Vorlage muss dabei ungekürzt bleiben."""
    pg = seite("/log/dmarc")
    pg.evaluate("""() => {
      const karte = document.querySelector('.settings-card') || document.body;
      for (const [id, nie] of [['t-leer', false], ['t-nie', true]]) {
        const d = document.createElement('div');
        d.id = id; d.className = 'hint';
        if (nie) d.dataset.clamp = 'nie';
        karte.appendChild(d);
      }
    }""")
    pg.wait_for_timeout(400)                                # leer bewertet: „passt“
    lang = "Ein langer Hinweis, der nachträglich gesetzt wird. " * 12
    pg.evaluate("t => { for (const id of ['t-leer', 't-nie']) "
                "document.getElementById(id).textContent = t; }", lang)
    pg.wait_for_timeout(400)
    pg.set_viewport_size({"width": 380, "height": 850})    # Adressleiste o. ä.
    pg.wait_for_timeout(500)
    stand = pg.evaluate("""() => {
      const h = id => document.getElementById(id);
      const s = h('t-leer').nextElementSibling;
      const schalter = !!(s && s.classList.contains('hint-toggle') && s.style.display !== 'none');
      const zu = h('t-leer').getBoundingClientRect().height;
      if (schalter) s.click();
      return {schalter, zu, auf: h('t-leer').getBoundingClientRect().height,
              nie: h('t-nie').dataset.clamp,
              nieZeilen: h('t-nie').scrollHeight > h('t-nie').clientHeight + 4};
    }""")
    assert stand["schalter"], f"gekürzt ohne Schalter: {stand}"
    assert stand["auf"] > stand["zu"] + 4, f"Schalter klappt nichts auf: {stand}"
    assert stand["nie"] == "nie" and not stand["nieZeilen"], f"„nie“ wurde gekürzt: {stand}"


# ── Speicherwache und Leiste ─────────────────────────────────────────────────

def test_speicherknopf_ist_erst_nach_einer_aenderung_bedienbar(seite):
    pg = seite("/settings/smime")
    stand = pg.evaluate("""() => {
      const b = document.getElementById('auto-enroll-btn');
      return {gesperrt: b.disabled, hinweis: (b.nextElementSibling||{}).textContent || ''};
    }""")
    assert stand["gesperrt"] is True, "Knopf ist ohne Änderung bedienbar"
    assert not stand["hinweis"].strip(), "meldet etwas, obwohl nichts offen ist"

    danach = pg.evaluate("""() => {
      const cb = document.getElementById('auto-enroll');
      cb.checked = !cb.checked;
      cb.dispatchEvent(new Event('change', {bubbles: true}));
      const b = document.getElementById('auto-enroll-btn');
      return {gesperrt: b.disabled, hinweis: (b.nextElementSibling||{}).textContent || ''};
    }""")
    assert danach["gesperrt"] is False, "Knopf bleibt nach einer Änderung gesperrt"
    assert "nicht gespeichert" in danach["hinweis"], danach


def test_leiste_erscheint_nur_bei_offenen_aenderungen(seite):
    """⚠️ Zwischen Feld und Knopf lagen bis zu zwei Bildschirmhöhen."""
    pg = seite("/settings/smime")
    pg.check("#adv-cb-einstellungen")
    sichtbar = lambda: pg.evaluate(
        "() => { const el = document.getElementById('speicher-leiste');"
        "        return !!el && !el.hidden; }")
    assert not sichtbar(), "Leiste ist ohne Änderung da"

    pg.evaluate("""() => {
      const el = document.getElementById('smime-tag-encrypted');
      el.value = (el.value || '') + '!';
      el.dispatchEvent(new Event('input', {bubbles: true}));
    }""")
    pg.wait_for_timeout(200)
    assert sichtbar(), "Leiste erscheint nicht"
    text = pg.evaluate("() => document.querySelector('.speicher-leiste-text').textContent")
    assert "nicht gespeichert" in text, text


_ABRUF_ANHALTEN = """() => {
  window._offen = [];
  window.fetch = () => new Promise(r => window._offen.push(() =>
    r(new Response('{"ok": true}', {status: 200, headers: {'Content-Type': 'application/json'}}))));
  const el = document.getElementById('smime-tag-encrypted');
  el.value = (el.value || '') + '!';
  el.dispatchEvent(new Event('input', {bubbles: true}));
}"""
_KNOPF_ZUSTAND = """() => { const b = document.getElementById('smime-betreff-btn');
  return {gesperrt: b.disabled, laeuft: 'laeuft' in b.dataset, offen: window._offen.length}; }"""


@pytest.mark.parametrize("weg", ["knopf", "leiste"])
def test_speichern_sperrt_den_knopf_und_zeigt_den_pfeil(seite, weg):
    """savePartial() läuft über knopfAktion(): Während des Abrufs ist der
    auslösende Knopf gesperrt und dreht den Pfeil — sonst klickt man ein
    zweites Mal, weil nichts passiert. Auch über die Speicherleiste, die den
    Knopf per b.click() auslöst."""
    pg = seite("/settings/smime", breite=1280)
    pg.check("#adv-cb-einstellungen")
    pg.evaluate(_ABRUF_ANHALTEN)
    pg.wait_for_timeout(200)
    ziel = "#smime-betreff-btn" if weg == "knopf" else "#speicher-leiste button"
    pg.click(ziel)
    pg.wait_for_function("() => window._offen.length > 0", timeout=5000)
    waehrend = pg.evaluate(_KNOPF_ZUSTAND)
    assert waehrend["gesperrt"] and waehrend["laeuft"], f"während des Abrufs: {waehrend}"

    pg.evaluate("() => window._offen.forEach(f => f())")
    pg.wait_for_function(
        "() => !('laeuft' in document.getElementById('smime-betreff-btn').dataset)", timeout=5000)
    hinweis = pg.evaluate("() => document.getElementById('smime-betreff-btn-result').textContent")
    assert "gespeichert" in hinweis and "nicht" not in hinweis, hinweis


_PFEILE = """() => {
  const ul = document.querySelector('.nav-sub-tabs');
  const sicht = r => { const b = document.querySelector('.nav-sub-pfeil[data-richtung="' + r + '"]');
                       return !!b && getComputedStyle(b).display !== 'none'; };
  return {links: sicht('links'), rechts: sicht('rechts'), pos: ul.scrollLeft,
          rollt: ul.scrollWidth > ul.clientWidth + 1, y: getComputedStyle(ul).overflowY};
}"""


def test_reiterleiste_hat_pfeile_in_rollrichtung(seite):
    """Auf dem Desktop gibt es keine Wischgeste: Pfeile zeigen, dass es weitergeht,
    und rollen die Leiste. Sichtbar nur in der Richtung, in die sie weiterrollt."""
    pg = seite("/settings", breite=393)
    vor = pg.evaluate(_PFEILE)
    assert vor["rollt"] and vor["rechts"] and not vor["links"], vor
    assert vor["y"] == "hidden", f"Leiste rollt senkrecht: {vor}"
    pg.click('.nav-sub-pfeil[data-richtung="rechts"]')
    pg.wait_for_timeout(600)
    nach = pg.evaluate(_PFEILE)
    assert nach["pos"] > vor["pos"] + 50 and nach["links"], nach


def test_reiterleiste_ohne_pfeile_wenn_alles_passt(seite):
    """Passen die Reiter in die Zeile, gibt es nichts zu rollen — dann kein Pfeil.
    Bei Desktopbreite rollt die Leiste der Einstellungen (Inhaltsbreite begrenzt),
    deshalb bleiben hier nur zwei Reiter stehen."""
    pg = seite("/settings", breite=1280)
    pg.evaluate("""() => {
      [...document.querySelectorAll('.nav-sub-tabs li')].slice(2).forEach(li => li.remove());
      window.dispatchEvent(new Event('resize'));
    }""")
    pg.wait_for_timeout(200)
    d = pg.evaluate(_PFEILE)
    assert not d["rollt"], d
    assert not d["links"] and not d["rechts"], d


def test_die_leiste_liegt_im_blick_nicht_am_seitenende(seite):
    """Eine Leiste, die mitscrollt statt zu stehen, wäre nur ein weiterer Knopf
    weit unten."""
    pg = seite("/settings/smime")
    pg.evaluate("""() => {
      const el = document.getElementById('smime-tag-encrypted');
      el.value = (el.value || '') + '!';
      el.dispatchEvent(new Event('input', {bubbles: true}));
    }""")
    pg.wait_for_timeout(200)
    pg.evaluate("window.scrollTo(0, 1500)")
    pg.wait_for_timeout(300)
    lage = pg.evaluate("""() => {
      const el = document.getElementById('speicher-leiste');
      const r = el.getBoundingClientRect();
      return {position: getComputedStyle(el).position, unten: window.innerHeight - r.bottom};
    }""")
    assert lage["position"] == "fixed", f"Leiste scrollt mit: {lage}"
    assert lage["unten"] < 60, f"Leiste nicht am unteren Rand: {lage}"


# ── Auswahlfelder ────────────────────────────────────────────────────────────

def test_sammelauswahl_bietet_nur_taugliche_bezugswege(seite, monkeypatch):
    """⚠️ Das Feld darf nicht mit „assistiert manuell" vorbelegt sein — ein
    Weg, über den sich nicht sammelbestellen lässt; der erste Klick quittierte
    sonst mit einer Meldung über den Katalog.

    Die Bezugswege werden vorgegeben: In der Testumgebung ist keiner
    einsatzbereit, ohne Vorgabe fehlte der Sammelbereich, und der Test
    übersprünge sich in jedem CI-Lauf."""
    import ca_backends

    async def _wege():
        return [
            {"name": "castle", "label": "CASTLE", "auto": True, "ready": True,
             "not_ready_reason": "", "hub": False},
            {"name": "assisted_manual", "label": "Assistiert manuell", "auto": False,
             "ready": True, "not_ready_reason": "", "hub": False},
            {"name": "hub:test", "label": "Katalog-CA", "auto": True, "ready": False,
             "not_ready_reason": "nicht eingerichtet", "hub": True},
        ]
    monkeypatch.setattr(ca_backends, "list_backends_aktuell", _wege)
    # Der Bereich erscheint nur, wenn es S/MIME-Postfächer gibt.
    import smime_store
    monkeypatch.setattr(smime_store, "list_certs", lambda: [{"email": "max@firma.at"}])
    pg = seite("/smime", breite=1280)
    pg.wait_for_timeout(500)
    optionen = pg.evaluate("""() => {
      const sel = document.getElementById('sammel-anbieter');
      return sel ? [...sel.options].map(o => o.value) : null;
    }""")
    assert optionen is not None, "Sammelbereich fehlt trotz einsatzbereitem Bezugsweg"
    assert optionen == ["castle"], optionen
    assert "assisted_manual" not in optionen, (
        "Handbetrieb steht zur Wahl, obwohl er je Postfach einen Schritt von "
        "Hand verlangt")


# ── Rolle ────────────────────────────────────────────────────────────────────

def test_bearbeiter_sieht_nur_die_signaturen_in_der_navigation(browser, server, monkeypatch):
    """Die Rechte greifen serverseitig (siehe test_rollen.py). Hier geht es um
    das Gegenstück: Ein Menüpunkt, der zu 403 führt, ist eine Einladung ins
    Leere."""
    import sso
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("bearbeiter@example.org", role=sso.ROLE_EDITOR)
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks,
                      "domain": "127.0.0.1", "path": "/"}])
    pg = ctx.new_page()
    pg.goto(f"{server}/template", wait_until="domcontentloaded", timeout=30000)
    ziele = pg.evaluate(
        "() => [...document.querySelectorAll('#nav-links a')].map(a => a.getAttribute('href'))")
    ctx.close()
    assert ziele, "Navigation ist leer"
    verboten = [z for z in ziele if z in ("/", "/mailboxes", "/smime", "/settings", "/log")]
    assert not verboten, f"Bearbeiter sieht Menüpunkte, die er nicht öffnen darf: {verboten}"


# ── Wachen über Bereiche mit wechselndem Inhalt ──────────────────────────────

@pytest.mark.parametrize("pfad,knopf", [
    ("/settings/signature", "overrides-btn"),
    ("/settings/signature", "custom-vars-btn"),
    ("/settings/smime", "smime-rules-btn"),
    ("/settings/smime", "kv-mode-btn"),
])
def test_container_wachen_sind_eingerichtet_und_gesperrt(seite, pfad, knopf):
    """⚠️ Vier Knöpfe liessen sich nicht mit festen Feldern überwachen: Ihre
    Zeilen entstehen zur Laufzeit (Overrides, eigene Variablen, S/MIME-Regeln),
    und die Key-Vault-Wahl ist eine Radiogruppe ohne id.

    `wacheEinrichten()` muss deshalb auch Knöpfe mit `data-wache-container`
    erfassen, nicht nur `button[data-wache]`. Ein Knopf ohne Wache sieht aus wie einer, bei dem
    gerade nichts zu tun ist.
    """
    pg = seite(pfad, breite=1280)
    pg.evaluate("""() => document.querySelectorAll('input[id^=adv-cb-]').forEach(cb => {
        if (!cb.checked) { cb.checked = true; cb.dispatchEvent(new Event('change', {bubbles:true})); }
    })""")
    pg.wait_for_timeout(400)
    d = pg.evaluate("""(id) => {
      const b = document.getElementById(id);
      if (!b) return {fehlt: true};
      const c = document.querySelector(b.dataset.wacheContainer || '');
      return {gesperrt: b.disabled, container: !!c};
    }""", knopf)
    assert not d.get("fehlt"), f"Knopf {knopf} nicht gefunden"
    assert d["container"], f"{knopf}: data-wache-container zeigt ins Leere"
    assert d["gesperrt"] is True, f"{knopf} ist ohne Änderung bedienbar"


@pytest.mark.parametrize("pfad,knopf", [
    ("/settings/signature", "custom-vars-btn"),
    ("/settings/smime", "smime-rules-btn"),
])
def test_neue_zeile_zaehlt_als_aenderung(seite, pfad, knopf):
    """⚠️ Die ANZAHL der Zeilen gehört in den Vergleich: Wer eine leere Zeile
    hinzufügt, hat etwas geändert. Ohne sie wäre „drei leere Felder" derselbe
    Stand wie „keine Felder" — und der Knopf bliebe grau."""
    pg = seite(pfad, breite=1280)
    pg.evaluate("""() => document.querySelectorAll('input[id^=adv-cb-]').forEach(cb => {
        if (!cb.checked) { cb.checked = true; cb.dispatchEvent(new Event('change', {bubbles:true})); }
    })""")
    pg.wait_for_timeout(400)
    pg.evaluate("""(id) => {
      const b = document.getElementById(id);
      const c = document.querySelector(b.dataset.wacheContainer);
      const el = document.createElement('div');
      el.innerHTML = '<input type="text" value="neu">';
      c.appendChild(el);
    }""", knopf)
    pg.wait_for_timeout(400)
    assert pg.evaluate("(id) => !document.getElementById(id).disabled", knopf), (
        "eine neue Zeile hat den Knopf nicht freigegeben")


# ── Beschriftung über dem Eingabefeld ────────────────────────────────────────

@pytest.mark.parametrize("pfad", [
    "/settings/smime", "/settings/signature", "/settings/betrieb", "/settings/routing",
])
def test_eingabefeld_steht_unter_seiner_beschriftung(seite, pfad):
    """Die Beschriftung steht ÜBER dem Feld, auch auf breitem Bildschirm
    (Aufbau der Einstellungszeilen). Hier mit aufgeklappten erweiterten
    Bereichen, die test_mobil_alle_seiten nicht öffnet."""
    pg = seite(pfad, breite=1280)
    # Erweiterte Bereiche aufklappen, sonst sind mehrere Zeilen unsichtbar
    pg.evaluate("""() => document.querySelectorAll('input[id^=adv-cb-]').forEach(cb => {
        if (!cb.checked) { cb.checked = true; cb.dispatchEvent(new Event('change', {bubbles:true})); }
    })""")
    pg.wait_for_timeout(400)

    daneben = pg.evaluate("""() => {
      const fehler = [];
      document.querySelectorAll('.settings-row').forEach(row => {
        // ⚠️ NUR die Feld-Form. Es gibt zwei Formen (Aufbau der
        // Einstellungszeilen): Beim SCHALTER steht das Kästchen
        // oben und der Erklärtext ABSICHTLICH darunter — dort ist der Umbruch
        // kein Fehler, sondern die Form. Ohne diese Einschränkung meldete der
        // Test richtig gebaute Zeilen als Fehler.
        const lb = row.querySelector(':scope > label:not(.checkbox-label)');
        const ctl = row.querySelector(':scope > .settings-control');
        if (!lb || !ctl) return;
        const a = lb.getBoundingClientRect(), b = ctl.getBoundingClientRect();
        if (!a.height || !b.height) return;                 // eingeklappt
        // Daneben = die Spalte beginnt, bevor die Beschriftung endet
        if (b.top < a.bottom - 2) fehler.push((lb.textContent || '').trim().slice(0, 40));
      });
      return fehler;
    }""")
    assert not daneben, (
        f"Bei 1280px steht das Feld neben der Beschriftung: {daneben}\n"
        "Meist setzt ein Stilattribut der Zeile die Richtung oder Ausrichtung.")


@pytest.mark.parametrize("pfad", [
    "/settings/betrieb", "/settings", "/settings/smime", "/settings/signature", "/settings/routing",
])
def test_knopf_und_auswahl_in_der_feldspalte_nicht_gedehnt(seite, pfad):
    """`.settings-control` ist eine Flex-Spalte; ohne eigene Regel dehnte sie
    Speichern-Knöpfe und Auswahllisten auf die ganze Breite (Firewall-Feld,
    Log-Level, Zeitzone, Exchange-Erkennung)."""
    pg = seite(pfad, breite=1280)
    pg.evaluate("""() => document.querySelectorAll('input[id^=adv-cb-]').forEach(cb => {
        if (!cb.checked) { cb.checked = true; cb.dispatchEvent(new Event('change', {bubbles:true})); }
    })""")
    pg.wait_for_timeout(300)
    befund = pg.evaluate("""() => {
      const r = {gemessen: 0, gedehnt: []};
      document.querySelectorAll('.settings-control > .btn, .settings-control > select').forEach(el => {
        const b = el.getBoundingClientRect(), s = el.parentElement.getBoundingClientRect();
        if (!b.width || s.width < 400) return;
        r.gemessen++;
        // Volle Breite allein ist kein Befund: Eine Auswahl mit langen Optionen
        // (Signaturbilder) braucht sie. Gedehnt ist, was sie über `stretch` bekommt.
        const dehnt = !['flex-start', 'start', 'center', 'flex-end', 'end']
          .includes(getComputedStyle(el).alignSelf);
        if (b.width >= s.width - 2 && dehnt) r.gedehnt.push(el.id || el.textContent.trim().slice(0, 30));
      });
      return r;
    }""")
    if pfad == "/settings/signature":
        assert befund["gemessen"] >= 2, befund                # der Suchlauf greift
    assert not befund["gedehnt"], f"Über die ganze Spalte gedehnt: {befund['gedehnt']}"


@pytest.mark.parametrize("breite", [1280, 393])
@pytest.mark.parametrize("pfad, ziel", [
    ("/setup#exo-auto-ausnahme", "exo-auto-ausnahme"),
    ("/settings/betrieb#watchdog", "watchdog"),
    ("/settings/betrieb#maintenance", "maintenance"),
    ("/settings/signature#festschreiben", "festschreiben"),
])
def test_ankersprung_zeigt_die_karte_ab_ihrem_kopf(seite, monkeypatch, pfad, ziel, breite):
    """Ein Ankerziel tief in einer Karte landete unter der festen Navigation,
    Kopf und Schritt-Nummer lagen ausser Sicht. Jetzt steht der Kartenkopf
    direkt unter der Navigation und das Ziel darunter im Bild."""
    import settings_store
    # Der Abschnitt mit der Auto-Antwort-Ausnahme steht erst nach eingerichtetem Connector da.
    vorher = bool(settings_store.get("EXO_CONNECTOR_CREATED"))
    settings_store.update({"EXO_CONNECTOR_CREATED": True})
    try:
        pg = seite(pfad, breite=breite, hoehe=850)
    finally:
        settings_store.update({"EXO_CONNECTOR_CREATED": vorher})
    # Erst nach `load` steht die endgültige Lage (ankerZeigen zieht dort nach);
    # auf einem ausgelasteten Rechner kam die Messung sonst davor.
    pg.wait_for_load_state("load")
    pg.wait_for_timeout(600)
    lage = pg.evaluate("""z => {
      const nav = document.querySelector('nav').getBoundingClientRect().bottom;
      const el = document.getElementById(z);
      if (!el) return null;
      const karte = el.closest('.wizard-step, .settings-card, .card') || el;
      return {nav, karte: karte.getBoundingClientRect().top,
              ziel: el.getBoundingClientRect().top, hoehe: innerHeight,
              ende: scrollY + innerHeight >= document.documentElement.scrollHeight - 1,
              y: scrollY, eigen: karte === el};
    }""", ziel)
    assert lage, f"Ziel {ziel} fehlt auf der Seite"
    assert lage["y"] > 0, lage                                  # es wurde überhaupt gescrollt
    passt = lage["ziel"] - lage["karte"] + 80 <= lage["hoehe"] - lage["nav"]
    if passt:      # Kopf direkt unter der Navigation, Ziel darunter im Bild
        # Am Seitenende lässt sich nicht weiter rollen; dann genügt, dass Kopf und Ziel im Bild stehen.
        assert lage["nav"] <= lage["karte"] and (lage["ende"] or lage["karte"] <= lage["nav"] + 16), lage
        assert lage["ziel"] < lage["hoehe"], lage
    else:          # Karte zu hoch (Telefon): dann das Ziel selbst, nicht darunter versteckt
        assert lage["nav"] <= lage["ziel"] <= lage["nav"] + 16, lage


@pytest.mark.parametrize("ziel", ["exo-auto-ausnahme", "step-4"])
def test_neu_laden_bei_landet_am_ziel(seite, ziel):
    """neuLadenBei(anker) (base.html): nach dem Neuladen steht das Ziel unter der
    Navigation — auch wenn man vorher ganz woanders stand. Mit location.hash +
    location.reload() blieb die alte Scrollhöhe stehen (ankersprungEinrichten
    springt beim Neuladen bewusst nicht)."""
    import settings_store
    vorher = {k: settings_store.get(k) for k in ("EXO_CONNECTOR_CREATED", "AZURE_APP_CREATED")}
    settings_store.update({"EXO_CONNECTOR_CREATED": True, "AZURE_APP_CREATED": True})
    try:
        pg = seite("/setup", breite=1280, hoehe=850)
        pg.wait_for_load_state("load")
        # Wie nach einer Anmeldung: Über dem Ziel steht vor dem Neuladen mehr
        # Inhalt als danach (ein Hinweiskasten verschwindet). Die vom Browser
        # wiederhergestellte Scrollhöhe zeigt dann auf etwas anderes.
        pg.evaluate("""() => {
          const d = document.createElement('div');
          d.style.height = '1500px';
          document.querySelector('main').prepend(d);
          window.scrollTo(0, document.body.scrollHeight);
        }""")
        with pg.expect_navigation():
            pg.evaluate("z => neuLadenBei(z)", ziel)
        pg.wait_for_load_state("load")
        pg.wait_for_timeout(600)
        lage = pg.evaluate("""z => {
          const nav = document.querySelector('nav').getBoundingClientRect().bottom;
          const el = document.getElementById(z);
          const karte = el.closest('.wizard-step, .settings-card, .card') || el;
          return {nav, karte: karte.getBoundingClientRect().top,
                  ziel: el.getBoundingClientRect().top, hoehe: innerHeight};
        }""", ziel)
    finally:
        setze(settings_store, vorher)
    # Die Karte beginnt direkt unter der Navigation (Kopf mit Schritt-Nummer sichtbar).
    assert lage["nav"] <= lage["karte"] <= lage["nav"] + 16, lage
    assert lage["ziel"] < lage["hoehe"], lage


# ── Lizenzmenge: kostenpflichtig eingeben, Gesamtzahl senden ─────────────────

def test_lizenzfeld_meint_kostenpflichtige_postfaecher(seite):
    """Das Feld trägt die kostenpflichtigen Postfächer — der Hub die Gesamtzahl.

    ⚠️ Ein Feld „Postfächer insgesamt (einschliesslich der freien)", vorbelegt
    mit `frei + 1`, unterstellte eine Kaufabsicht, und wer 20 zusätzliche
    Postfächer will, müsste 120 eintragen und selbst umrechnen.

    Hier hängt echtes Geld dran: Die Umrechnung liegt deshalb an genau EINER
    Stelle (`_gesamt()`), und dieser Test hält sie fest. Der Kauf selbst wird
    nicht ausgelöst — geprüft werden die reinen Rechenfunktionen im geladenen
    Dokument.
    """
    pg = seite("/settings/connect", breite=1280)
    pg.evaluate("() => { _licPreise = {frei_postfaecher: 100, monat_cents: 100, "
                "jahr_cents: 1080, vat_percent: 19}; }")

    assert pg.evaluate("() => _gesamt(0)") == 100, (
        "0 kostenpflichtige = 100 gesamt (nur die freien)")
    assert pg.evaluate("() => _gesamt(20)") == 120, "20 kostenpflichtige = 120 gesamt"
    assert pg.evaluate("() => _gesamt(-5)") == 100, (
        "negative Eingabe darf die Gesamtzahl nicht unter die Freigrenze drücken")

    # Der Preistext bekommt jetzt die Lizenzen direkt, nicht die Gesamtzahl
    assert "kein Abo nötig" in pg.evaluate("() => _preisText(0, 'monatlich')"), (
        "bei 0 kostenpflichtigen darf kein Abo verlangt werden")
    text = pg.evaluate("() => _preisText(3, 'monatlich')")
    assert text.startswith("3 Lizenzen"), f"erwartet »3 Lizenzen …«, bekommen: {text}"


def test_lizenzfeld_ist_mit_null_vorbelegt(seite):
    """Wer nichts eintippt, kauft nichts.

    ⚠️ Geprüft wird die RECHNUNG, nicht das HTML-Attribut. Ein Test, der nur
    `value` aus dem geladenen Dokument liest, bliebe auch bei einer Vorbelegung
    `frei + 1` grün (Gegentest): Die eigentliche Vorbelegung läuft in
    `licAboLaden()` und damit nur bei bestehender Hub-Anbindung. Deshalb steht
    die Rechnung in `_kaufVorbelegung()`.
    """
    pg = seite("/settings/connect", breite=1280)
    assert pg.evaluate("() => document.getElementById('lic-buy-mailboxes').value") in ("", "0")
    # Unter der Freigrenze: nichts zu kaufen
    assert pg.evaluate("() => _kaufVorbelegung(12, 100)") == 0
    assert pg.evaluate("() => _kaufVorbelegung(100, 100)") == 0
    # Darüber: genau der überziehende Teil
    assert pg.evaluate("() => _kaufVorbelegung(112, 100)") == 12


# ── Verbinden mit dem Hub ────────────────────────────────────────────────────

def _hub_antwort(pg, claim):
    import json
    pg.route("**/api/hub/claim", lambda r: r.fulfill(content_type="application/json", body=json.dumps({"ok": True, "connected": False, **claim})))


def test_pruefcode_steht_gross_in_eigener_zeile(seite):
    pg = seite("/settings/connect", breite=393)
    _hub_antwort(pg, {"status": "pending_confirmation"})
    assert "Prüfcode" in " ".join(pg.locator(".settings-card:has(#hub-verbinden-btn) .hint").all_inner_texts()), "schon vor dem Klick erklärt"
    pg.evaluate("() => { HUB_PRUEFCODE = '1A2B-3C4D'; _startHubPoll('admin@example.com'); }")
    code = pg.locator("#hub-pruefcode")
    assert code.inner_text() == "1A2B-3C4D" and pg.locator("#hub-pruefcode + .copy-btn").get_attribute("data-copy") == "1A2B-3C4D"
    assert pg.evaluate("() => parseFloat(getComputedStyle(document.getElementById('hub-pruefcode')).fontSize)") >= 24
    assert pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("status, wort", [("not_approved", "gesperrt oder nicht freigegeben"), ("expired", "abgelaufen"),
                                          ("invalid", "nicht abgeschlossen")])
def test_abgelehnte_abholung_nennt_den_grund(seite, status, wort):
    pg = seite("/settings/connect", breite=1100)
    _hub_antwort(pg, {"status": status})
    pg.route("**/api/hub/config", lambda r: r.fulfill(content_type="application/json", body='{"ok": true, "registered": false}'))
    assert pg.evaluate("() => _hubClaimTick()") == "terminal"
    text = pg.inner_text("#hub-result")
    assert wort in text and ("Verbinden" in text) is (status != "not_approved"), text


# ── Sammelbestellung ─────────────────────────────────────────────────────────

def test_sammelbestellung_zugeklappt_und_nach_dem_aufklappen_vollstaendig(seite, monkeypatch):
    """Die Bestellung liegt hinter einem Klick, und dieser Klick genügt: Die Zeile sagt, was sie tut."""
    # Der Bereich steht unter `{% if smime_users %}` — ohne ein Postfach mit
    # S/MIME gibt es ihn gar nicht. Statt die Elemente im Test selbst zu bauen
    # (das prüfte nur die eigene Annahme) wird ein echter Eintrag gestellt, aus
    # dem die Route ihre Liste bildet.
    import settings_store
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: (
        {"probe-guid": {"smime": True, "sig": True, "primary": "probe@example.org",
                        "known_addresses": ["probe@example.org"]}}
        if k == "MAILBOX_CONFIG" else echt(k, *a, **kw)))

    pg = seite("/smime", breite=1280)
    assert not pg.locator("#sammel-anbieter").is_visible(), "Bestellbereich steht ungefragt offen"
    pg.get_by_text("Zertifikate für mehrere Postfächer bestellen").click()
    assert pg.locator("#sammel-anbieter").is_visible()
    assert pg.get_by_role("button", name="Vorschau anzeigen").is_visible()


# ── Stand einer CASTLE-Bestellung ────────────────────────────────────────────

@pytest.mark.parametrize("breite,thema", [(1280, "light"), (393, "dark")])
def test_castle_bestellung_nennt_grund_und_naechsten_schritt(seite, monkeypatch, breite, thema):
    """Gescheitert: deutscher Grund, die Knöpfe beim Namen, Rohtext nur zugeklappt. Antwort in der Warteschlange: kein Fehler."""
    import acme_state
    import settings_store
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: (
        {"probe-guid": {"smime": True, "sig": True, "primary": "probe@example.org",
                        "known_addresses": ["probe@example.org"]}}
        if k == "MAILBOX_CONFIG" else echt(k, *a, **kw)))
    order = {"email": "probe@example.org", "status": "error", "flow_id": "t", "error": "CASTLE war nicht erreichbar.",
             "error_detail": "connection <b>refused</b>"}
    monkeypatch.setattr(acme_state, "get_order", lambda e: order if e == "probe@example.org" else None)
    pg = seite("/smime", breite=breite, thema=thema)
    pg.evaluate("async () => _renderAcmeStatus('probe@example.org', await _fetchAcmeStatus('probe@example.org'))")
    feld = pg.locator("#acme-status-probe_example_org")
    text = feld.inner_text()
    assert "CASTLE war nicht erreichbar." in text and "„Zertifikat bestellen“" in text and "refused" not in text, text
    assert feld.get_by_role("button", name="Zurücksetzen").is_visible()
    feld.get_by_text("Technische Einzelheiten").click()
    assert "connection <b>refused</b>" in feld.inner_text()
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    order.update(status="antwort_wartet")
    pg.evaluate("async () => _renderAcmeStatus('probe@example.org', await _fetchAcmeStatus('probe@example.org'))")
    text = feld.inner_text()
    assert "noch nicht zugestellt" in text and "Zurücksetzen" not in text and "Technische" not in text, text


# ── Hinweis auf nicht erprobte Bereiche ──────────────────────────────────────

# /mailboxes trägt keinen solchen Hinweis mehr (Gruppen und Richtlinien gelten
# als erprobt).
@pytest.mark.parametrize("pfad,anzahl", [("/settings/smime", 1)])
@pytest.mark.parametrize("thema", ["light", "dark"])
def test_preview_hinweis_steht_und_leuchtet_nicht(seite, thema, pfad, anzahl):
    """Gruppen und Richtlinien tragen einen Hinweis — auch im Dunkelmodus lesbar.

    ⚠️ Die Farben stehen als KLASSE in `style.css`, nicht als style-Attribut.
    `darkcheck.py` sieht nur Inline-Styles und hätte den Kasten deshalb nicht
    gemeldet — ohne eigene Regel in `dark-mode.css` leuchtete er im Dunkelmodus
    hell auf. Dieser Test prüft das dort, wo es sichtbar wird: im Browser.
    """
    pg = seite(pfad, breite=1280, thema=thema)
    # Erweiterte Bereiche aufklappen — sonst sind Hinweise darin unsichtbar
    pg.evaluate("""() => document.querySelectorAll('input[id^=adv-cb-]').forEach(cb => {
        if (!cb.checked) { cb.checked = true; cb.dispatchEvent(new Event('change', {bubbles:true})); }
    })""")
    pg.wait_for_timeout(300)
    gefunden = pg.evaluate("() => document.querySelectorAll('.preview-hinweis').length")
    assert gefunden == anzahl, (
        f"{pfad}: erwartet {anzahl} Hinweis(e), gefunden: {gefunden}")

    hell = pg.evaluate("""() => {
      const el = document.querySelector('.preview-hinweis');
      const bg = getComputedStyle(el).backgroundColor;
      const m = bg.match(/\\d+/g).slice(0, 3).map(Number);
      return m.reduce((a, b) => a + b, 0) / 3;      // mittlere Helligkeit
    }""")
    if thema == "dark":
        assert hell < 90, (
            f"Der Hinweis leuchtet im Dunkelmodus (Helligkeit {hell:.0f}) — "
            "es fehlt die Regel in dark-mode.css.")
    else:
        assert hell > 200, f"Im hellen Modus zu dunkel (Helligkeit {hell:.0f})"


# ── Unterreiter: eine Zeile, wischbar ────────────────────────────────────────

@pytest.mark.parametrize("breite", [1280, 393, 320])
def test_unterreiter_bleiben_einzeilig_und_wischbar(seite, breite):
    """Die Unterreiter der Einstellungen stehen in EINER Zeile.

    ⚠️ Dreht eine Medienabfrage die Grundregel für schmale Anzeigen von
    `nowrap` auf `wrap`, werden es bei 393px drei Zeilen, bei 320px vier — die
    Reiter nähmen mehr Platz ein als der Inhalt darunter.

    Die Grundregel kann das Wischen (`overflow-x`, `nowrap`,
    `-webkit-overflow-scrolling`); sie darf nicht überschrieben werden. Zusätzlich
    braucht es `flex-shrink: 0` auf den Einträgen: Ohne das staucht Flexbox sie
    auf die verfügbare Breite, statt überzulaufen — dann steht zwar alles in
    einer Zeile, aber wischen lässt sich nichts.
    """
    pg = seite("/settings", breite=breite)
    d = pg.evaluate("""() => {
      const ul = document.querySelector('.nav-sub-tabs');
      const tabs = [...ul.querySelectorAll('.nav-sub-tab')].filter(t => t.getClientRects().length);   // ohne verborgene
      return {
        zeilen: new Set(tabs.map(t => Math.round(t.getBoundingClientRect().top))).size,
        wischbar: ul.scrollWidth > ul.clientWidth + 1,
        // Platz, den die Reiter ungestaucht brauchen (Inhaltsbreite, auch wenn
        // sie gestaucht wären). Passt alles in die Zeile, gibt es nichts zu
        // wischen — und das ist richtig.
        bedarf: tabs.reduce((s, t) => s + Math.max(t.getBoundingClientRect().width, t.scrollWidth), 0),
        platz: ul.clientWidth,
        gestaucht: tabs.filter(t => t.scrollWidth > t.clientWidth + 1)
                       .map(t => t.textContent.trim()),
      };
    }""")
    assert d["zeilen"] == 1, (
        f"Bei {breite}px stehen die Unterreiter in {d['zeilen']} Zeilen.")
    # Wischen nur verlangen, wo die Reiter nicht in die Zeile passen — bei
    # 1280px passt je nach Schrift alles in die Zeile.
    if breite <= 393:
        assert d["bedarf"] > d["platz"], (
            f"Bei {breite}px passen die Reiter in die Zeile — dann prüft dieser "
            "Test das Wischen gar nicht. Breite oder Reiter haben sich geändert.")
    if d["bedarf"] > d["platz"] + 1:
        assert d["wischbar"], (
            f"Bei {breite}px brauchen die Reiter {d['bedarf']:.0f}px bei "
            f"{d['platz']}px Platz, lassen sich aber nicht wischen — sie werden "
            "gestaucht statt überzulaufen.")
    assert not d["gestaucht"], f"Gestauchte Beschriftungen: {d['gestaucht']}"


# ── Live-Protokoll: Auswahl überlebt neue Zeilen ─────────────────────────────

def test_auswahl_im_protokoll_ueberlebt_neue_zeilen(seite):
    """Markierter Text darf nicht verschwinden, sobald eine Zeile eintrifft.

    ⚠️ Auf dem Telefon setzt Long-Press die Auswahl — trifft im selben Moment
    die nächste Zeile ein und springt `autoScroll` ans Ende, ist die Auswahl
    weg. Läuft die markierte Zeile zusätzlich aus dem Puffer, wird ihr Element
    entfernt.

    Geprüft wird der Kern: Besteht eine Auswahl im Protokoll, setzt
    `appendLine()` weder das Scrollen noch das Wegwerfen alter Zeilen fort.
    """
    pg = seite("/log", breite=393)
    if not pg.evaluate("() => typeof appendLine === 'function'"):
        pytest.skip("Protokollseite nicht erreichbar")

    pg.evaluate("""() => {
      for (let i = 0; i < 40; i++) appendLine('2026-08-25 INFO  Zeile ' + i);
      const ziel = pre.children[5];
      const r = document.createRange();
      r.selectNodeContents(ziel);
      const s = getSelection(); s.removeAllRanges(); s.addRange(r);
    }""")
    vorher = pg.evaluate("() => ({text: getSelection().toString(), pos: wrap.scrollTop})")
    assert vorher["text"].strip(), "Testaufbau: es wurde nichts markiert"

    pg.evaluate("() => { for (let i = 0; i < 20; i++) appendLine('INFO  neu ' + i); }")
    pg.wait_for_timeout(150)
    nachher = pg.evaluate("() => ({text: getSelection().toString(), pos: wrap.scrollTop})")

    assert nachher["text"] == vorher["text"], (
        "Die Auswahl ist verlorengegangen, als neue Zeilen eintrafen.")
    assert nachher["pos"] == vorher["pos"], (
        "Es wurde nachgescrollt, obwohl eine Auswahl bestand — auf dem Telefon "
        "reisst genau das die Auswahl weg.")


def test_kopieren_nimmt_die_markierung(seite):
    """Besteht eine Markierung im Kasten, kopiert der Knopf genau sie.

    ⚠️ iOS legt im Protokollkasten eine echte Auswahl an,
    zeichnet sie aber nicht — kein Menü, kein „Kopieren". Der Knopf ist dort der
    einzige Weg; kopierte er weiter den ganzen Kasten, wäre Markieren nutzlos.
    """
    pg = seite("/log", breite=393)
    if not pg.evaluate("() => typeof appendLine === 'function'"):
        pytest.skip("Protokollseite nicht erreichbar")
    pg.context.grant_permissions(["clipboard-read", "clipboard-write"])
    pg.evaluate("""() => {
      for (let i = 0; i < 30; i++) appendLine('2026-10-06 INFO  Zeile ' + i);
      const r = document.createRange(); r.selectNodeContents(pre.children[pre.children.length - 3]);
      const s = getSelection(); s.removeAllRanges(); s.addRange(r);
    }""")
    pg.wait_for_timeout(200)
    knopf = pg.locator("#btnKopieren")
    assert "Markierung kopieren" in knopf.inner_text(), knopf.inner_text()
    # Wie auf iOS: das Tippen hebt die Auswahl auf, bevor der Klick ankommt.
    pg.evaluate("() => getSelection().removeAllRanges()")
    knopf.click()
    pg.wait_for_timeout(200)
    inhalt = pg.evaluate("() => navigator.clipboard.readText()")
    assert inhalt.strip().endswith("Zeile 27"), f"kopiert wurde: {inhalt[-80:]!r}"
    assert "Zeile 0" not in inhalt, "der ganze Kasten wurde kopiert, nicht die Markierung"


def test_protokoll_diagnose_nur_auf_wunsch(seite):
    """?diag=1 blendet die Messanzeige ein, sonst bleibt sie weg."""
    pg = seite("/log", breite=393)
    if not pg.evaluate("() => typeof appendLine === 'function'"):
        pytest.skip("Protokollseite nicht erreichbar")
    assert pg.evaluate("() => !document.getElementById('log-diag')")
    pg.goto(pg.url.split("?")[0] + "?diag=1")
    pg.wait_for_timeout(500)
    text = pg.evaluate("() => (document.getElementById('log-diag') || {}).textContent || ''")
    assert "Diagnose aktiv" in text and "PRE#logPre" in text, text[:300]


# ── Abwesenheits-Seite: normale Breite, versteckte Knöpfe bleiben versteckt ────

def test_abwesenheit_normal_breit_und_hidden_wirkt(seite):
    """Zwei Anforderungen an die Seite:
    1. Normale Breite statt `weit` (1600px) — sonst ziehen sich die
       Einstellungs-Karten auseinander, Auswahlfelder über 1200px breit.
    2. „Fehlende Berechtigungen erteilen" bleibt verborgen, wenn nichts fehlt:
       `hidden` darf nicht von `.btn { display:inline-flex }` überstimmt werden.
    Ohne App-Zugangsdaten liefert die Prüfung „nicht prüfbar" — der Knopf muss
    dann ebenfalls verborgen sein (es fehlt nichts Bekanntes)."""
    import settings_store
    vorher = settings_store.get("ABWESENHEIT_AKTIV")
    settings_store.update({"ABWESENHEIT_AKTIV": True})
    try:
        pg = seite("/abwesenheit", breite=1800, hoehe=1000)
        pg.wait_for_timeout(600)
        breite = pg.evaluate("() => document.querySelector('main').getBoundingClientRect().width")
        assert breite <= 960, f"Seite {breite}px breit — erwartet normale Breite (≤960px)"
        sichtbar = pg.evaluate("""() => [...document.querySelectorAll('.ber-erteilen')]
            .filter(b => b.hidden && getComputedStyle(b).display !== 'none').length""")
        assert sichtbar == 0, "ein Knopf mit `hidden` ist trotzdem sichtbar"
        assert pg.evaluate("() => document.querySelectorAll('.ber-erteilen').length") >= 1, \
            "Prüf-Baustein fehlt — der Test prüfte sonst nichts"
    finally:
        settings_store.update({"ABWESENHEIT_AKTIV": vorher})


def test_abwesenheit_filter_und_status_knopf(browser, server, monkeypatch):
    """Freitextfilter mit ×, Knopf „Status = an" (nur eingeschaltete Abwesenheiten),
    und der Knopfzustand überlebt ein Neuladen (localStorage)."""
    import json
    import settings_store
    import sso
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    daten = {"ts": None, "gesamt": 3, "abwesend": 1, "kein_token": False, "ooo_enabled": True,
             "items": [
                 {"upn": "anna@x.example", "name": "Anna", "status": "alwaysEnabled", "abwesend": True},
                 {"upn": "bert@x.example", "name": "Bert", "status": "disabled"},
                 {"upn": "carla@x.example", "name": "Carla", "status": "scheduled", "abwesend": False},
             ]}
    vorher = settings_store.get("ABWESENHEIT_AKTIV")
    settings_store.update({"ABWESENHEIT_AKTIV": True})
    try:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks, "domain": "127.0.0.1", "path": "/"}])
        ctx.route("**/api/abwesenheit/uebersicht*",
                  lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(daten)))
        pg = ctx.new_page()
        pg.goto(f"{server}/abwesenheit", wait_until="domcontentloaded")
        pg.wait_for_selector("#ab-tbody tr[data-search]")

        def sichtbar():
            return pg.evaluate("""() => [...document.querySelectorAll('#ab-tbody tr[data-search]')]
                .filter(t => t.style.display !== 'none').map(t => t.cells[0].textContent)""")

        assert sichtbar() == ["Anna", "Bert", "Carla"]
        assert not pg.is_visible("#ab-filter-x"), "× ohne Eingabe sichtbar"
        pg.fill("#ab-filter", "gibtesnicht")
        assert "nur Postfächer, bei denen Signatur oder S/MIME eingeschaltet ist" in pg.inner_text("#ab-filter-count")
        pg.fill("#ab-filter", "bert")
        assert sichtbar() == ["Bert"] and pg.is_visible("#ab-filter-x")
        pg.click("#ab-filter-x")
        assert sichtbar() == ["Anna", "Bert", "Carla"] and pg.input_value("#ab-filter") == ""

        pg.click("#ab-nur-an")
        assert sichtbar() == ["Anna", "Carla"], "„Status = an“ muss aus-Postfächer ausblenden"
        assert pg.get_attribute("#ab-nur-an", "aria-pressed") == "true"
        pg.reload(wait_until="domcontentloaded")
        pg.wait_for_selector("#ab-tbody tr[data-search]")
        assert sichtbar() == ["Anna", "Carla"], "Knopfzustand ging beim Neuladen verloren"
        ctx.close()
    finally:
        settings_store.update({"ABWESENHEIT_AKTIV": vorher})


def test_abwesenheit_ladefehler_behaelt_nicht_das_vorige_postfach(browser, server, monkeypatch):
    """Anna geöffnet, dann Bert mit Ladefehler: Annas Zeitraum darf nicht in Berts Postfach zu speichern sein."""
    import json
    import settings_store
    import sso
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    liste = {"ok": True, "gesamt": 2, "abwesend": 0, "ooo_enabled": True,
             "items": [{"upn": "anna@x.example", "name": "Anna", "status": "scheduled"},
                       {"upn": "bert@x.example", "name": "Bert", "status": "disabled"}]}
    anna = {"ok": True, "zugriff": True, "ooo": {"status": "scheduled", "start": "2026-10-13", "ende": "2026-10-31"}}
    geschrieben = []

    def postfach(r):
        if r.request.method == "POST":
            geschrieben.append(r.request.post_data)
            return r.fulfill(status=200, content_type="application/json", body='{"ok": true}')
        if "anna" in r.request.url:
            return r.fulfill(status=200, content_type="application/json", body=json.dumps(anna))
        return r.fulfill(status=502, content_type="application/json", body='{"detail": "nicht erreichbar"}')
    vorher = settings_store.get("ABWESENHEIT_AKTIV")
    settings_store.update({"ABWESENHEIT_AKTIV": True})
    try:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks, "domain": "127.0.0.1", "path": "/"}])
        ctx.route("**/api/abwesenheit/uebersicht*",
                  lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(liste)))
        ctx.route("**/api/abwesenheit/postfach*", postfach)
        pg = ctx.new_page()
        pg.goto(f"{server}/abwesenheit", wait_until="domcontentloaded")
        pg.wait_for_selector("#ab-tbody tr[data-search]")
        pg.click("#ab-tbody tr:nth-child(1) button")
        pg.wait_for_selector("#abm-save:enabled")
        assert pg.input_value("#abm-von") == "2026-10-13" and pg.is_visible("#abm-felder")
        pg.evaluate("abSchliesse()")
        pg.click("#ab-tbody tr:nth-child(2) button")
        pg.wait_for_function("document.getElementById('abm-result').textContent.includes('nicht geladen')")
        assert pg.is_disabled("#abm-save") and not pg.is_visible("#abm-felder")
        pg.evaluate("document.getElementById('abm-save').click()")
        assert geschrieben == []
        # Gelesen, aber ohne Stand: Vorbelegt ist „Aus“, gespeichert schaltete das eine laufende Abwesenheit ab.
        anna.update(zugriff=False, zugriff_meldung="Der aktuelle Stand ließ sich nicht lesen.")
        pg.evaluate("abSchliesse()")
        pg.click("#ab-tbody tr:nth-child(1) button")
        pg.wait_for_function("document.getElementById('abm-kein-zugriff').textContent.includes('nicht lesen')")
        assert pg.is_disabled("#abm-save") and not pg.is_visible("#abm-felder") and pg.is_visible("#abm-kein-zugriff")
        ctx.close()
    finally:
        settings_store.update({"ABWESENHEIT_AKTIV": vorher})


@pytest.mark.parametrize("ausgang", ["fehler", "kein_zugriff", "ohne_token"])
def test_abwesenheit_ohne_gelesenen_stand_gibt_kein_aus_vor(server, monkeypatch, ausgang):
    import asyncio
    import json

    import abwesenheit
    import graph_client
    import settings_store
    from webui.routen import abwesenheit as r

    async def _token():
        return None if ausgang == "ohne_token" else "T"

    async def _lesen(email, token):
        return ausgang, None
    monkeypatch.setattr(graph_client, "_acquire_token_async", _token)
    monkeypatch.setattr(abwesenheit, "_get_setting", _lesen)
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG", {"max@firma.example": {"sig": True, "primary": "max@firma.example"}})
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(1) as faden:                       # in diesem Faden läuft schon die Schleife des Browsers
        antwort = faden.submit(lambda: asyncio.run(r.api_abwesenheit_postfach("max@firma.example", _user="x"))).result(20)
    d = json.loads(antwort.body)
    assert d["zugriff"] is False and len(d["zugriff_meldung"]) > 20, "ohne Grund wüsste niemand, warum gesperrt ist"


# /smime fehlt bewusst: Das Feld erscheint dort nur mit S/MIME-Nutzern (die die
# Testumgebung nicht hat). Dass es das Makro nutzt, prüft der Quelltext-Test unten;
# das Makro-Verhalten samt Autofill-Schutz deckt /mailboxes ab.
@pytest.mark.parametrize("pfad,feld", [("/abwesenheit", "ab-filter"),
                                       ("/mailboxes", "mb-filter")])
def test_filterfeld_loeschkreuz(seite, pfad, feld):
    """Gemeinsames Filterfeld (_filterfeld.html): × nur bei Eingabe, Klick leert
    und löst `input` aus (damit die Seite neu filtert)."""
    import settings_store
    vorher = settings_store.get("ABWESENHEIT_AKTIV")
    settings_store.update({"ABWESENHEIT_AKTIV": True})
    try:
        pg = seite(pfad, breite=1280)
        # Die Postfach-Tabelle (samt Filter) erscheint erst nach dem Laden — sichtbar machen.
        pg.evaluate("() => { const w = document.getElementById('mb-table-wrap'); if (w) w.style.display = 'block'; }")
        x = f"#{feld}-x"
        assert not pg.is_visible(x), "× ohne Eingabe sichtbar"
        pg.click(f"#{feld}")          # wie ein Nutzer: Fokus hebt den Autofill-Schutz (readonly) auf
        pg.fill(f"#{feld}", "abc")
        assert pg.is_visible(x), "× erscheint nicht bei Eingabe"
        pg.evaluate(f"() => {{ window._eingaben = 0; document.getElementById('{feld}')"
                    f".addEventListener('input', () => window._eingaben++); }}")
        pg.click(x)
        assert pg.input_value(f"#{feld}") == ""
        assert pg.evaluate("() => window._eingaben") == 1, "Löschen filtert nicht neu"
        assert not pg.is_visible(x)
    finally:
        settings_store.update({"ABWESENHEIT_AKTIV": vorher})


def test_filterfelder_nur_ueber_das_makro():
    """Executable statt Prosa: Ein von Hand gebautes Filterfeld hätte kein ×."""
    import re
    from pathlib import Path
    vorlagen = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
    treffer = [f"{p.name}:{i}" for p in vorlagen.glob("*.html") if p.name != "_filterfeld.html"
               for i, z in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
               if re.search(r'<input[^>]*placeholder="Filter', z)]
    assert not treffer, f"Filterfeld am Makro vorbei: {treffer}"


# ── /self: Zeitraum-Prüfung, Hinweise, Meldung nach Status ──

def test_self_zeitraum_pruefung_und_meldungen(browser, server):
    """/self bei 393 px mit nachgebildeten APIs:
    * „Bis" vor „Von" → Hinweis sichtbar, Speichern gesperrt; korrigiert → frei.
    * „Aus" → die Vorschau sagt, dass sie zeigt, wie die Antwort AUSSÄHE.
    * Die Erfolgsmeldung nennt den gespeicherten Zustand (beim Ausschalten
      nicht „Abwesenheit … gesetzt").
    * Keine waagerechte Rollleiste.
    """
    import json
    kontext = {"email": "a@x.example", "freigeschaltet": True, "abwesenheit_aktiv": True,
               "darf_vorlagen": False, "waehlbar": {"sig": False, "min": False, "oof": False},
               "oof_template": "K", "sig_template": "S", "standard": {}, "wahl": {}, "listen": {},
               "ooo": {"status": "scheduled", "start": "2099-10-11", "ende": "2099-10-12",
                       "start_zeit": "09:00", "ende_zeit": "17:00", "ganztaegig": True},
               "announce_supported": False,
               "announce": {"an": False, "mode": "anzahl", "x": 3, "privat": True, "extern": False},
               "zugriff": True}
    gesendet = []
    ctx = browser.new_context(viewport={"width": 393, "height": 850})
    ctx.route("**/api/self/context", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps(kontext)))
    ctx.route("**/api/self/preview*", lambda r: r.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"oof_html": "<p>OOF</p>", "sig_html": "", "banner_html": "",
                         "disclaimer_html": ""})))

    def save(r):
        gesendet.append(json.loads(r.request.post_data))
        r.fulfill(status=200, content_type="application/json", body='{"ok": true}')
    ctx.route("**/api/self/save", save)
    pg = ctx.new_page()
    pg.goto(f"{server}/self", wait_until="domcontentloaded")
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=10000)

    pg.fill("#bis", "2099-10-09")
    pg.dispatch_event("#bis", "change")
    pg.wait_for_timeout(100)
    assert pg.is_visible("#zeitraum-hinweis"), "Hinweis „Ende vor Beginn“ fehlt"
    assert pg.is_disabled("#speichern"), "Speichern muss bei Ende vor Beginn gesperrt sein"
    pg.fill("#bis", "2099-10-12")
    pg.dispatch_event("#bis", "change")
    pg.wait_for_timeout(100)
    assert not pg.is_visible("#zeitraum-hinweis") and not pg.is_disabled("#speichern")

    pg.check("input[name=status][value=disabled]")
    pg.dispatch_event("input[name=status][value=disabled]", "change")
    pg.wait_for_timeout(100)
    assert "bekäme" in pg.text_content("#vorschau-hinweis"), "noch gilt der alte Stand"
    pg.click("#speichern")
    pg.wait_for_selector("#speicher-hinweis:not([hidden])", timeout=5000)
    assert gesendet[-1]["oof_status"] == "disabled"
    assert pg.text_content("#speicher-hinweis") == "✓ Gespeichert. Deine Abwesenheit ist aus."

    breit = pg.evaluate("document.documentElement.scrollWidth")
    assert breit <= 393, f"Waagerechte Rollleiste bei 393 px: {breit}"
    ctx.close()


# ── /self: Reiter Abwesenheit · Signatur · Antwort-Signatur ──────────────────

def _self_kontext(**ueber):
    k = {"email": "a@x.example", "freigeschaltet": True, "abwesenheit_aktiv": True,
         "oof_mit_signatur": True, "darf_vorlagen": True,
         "waehlbar": {"sig": True, "min": True, "oof": False},
         "oof_template": "K", "sig_template": "S",
         "standard": {"sig": "S", "min": "Kurz", "oof": "K"},
         "wahl": {"sig": "__standard__", "min": "__standard__", "oof": "__standard__"},
         "listen": {"sig": ["S", "Lang"], "min": ["Kurz"], "oof": []},
         "ooo": {"status": "disabled", "start": "", "ende": "", "start_zeit": "09:00",
                 "ende_zeit": "17:00", "ganztaegig": True},
         "announce_supported": False,
         "announce": {"an": False, "mode": "anzahl", "x": 3, "privat": True, "extern": False},
         "zugriff": True}
    k.update(ueber)
    return k


def _self_seite(browser, server, kontext, breite, gesendet):
    import json
    from urllib.parse import urlparse, parse_qs
    ctx = browser.new_context(viewport={"width": breite, "height": 900})
    ctx.route("**/api/self/context", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps(kontext)))

    def vorschau(r):
        # Seit v1.12.104 entscheidet der Server, was wirkt: Die Seite schickt
        # die rohe Auswahl (STANDARD/""/Name) und zeigt `neu`/`antwort` fertig an.
        # keep_blank_values: „min=“ heißt „keine Antwort-Signatur“, nicht „fehlt“.
        q = parse_qs(urlparse(r.request.url).query, keep_blank_values=True)
        mn = (q.get("min") or ["__standard__"])[0]
        mn = "Kurz" if mn == "__standard__" else mn
        sig = (q.get("sig") or [""])[0]
        r.fulfill(status=200, content_type="application/json", body=json.dumps({
            "oof_html": "<p>OOF</p>",
            "sig_html": f'<p class="sig-test">SIG {sig}</p>',
            "banner_html": "<p>BAN</p>", "disclaimer_html": "<p>DISC</p>",
            "neu": {"html": f'<p class="sig-test">SIG {sig}</p><p>BAN</p><p>DISC</p>',
                    "signatur_unterdrueckt": False},
            "antwort": {"html": f'<p class="min-test">MIN {mn}</p>' if mn else "",
                        "signatur_unterdrueckt": not mn}}))
    ctx.route("**/api/self/preview*", vorschau)

    def save(r):
        gesendet.append(json.loads(r.request.post_data))
        r.fulfill(status=200, content_type="application/json", body='{"ok": true}')
    ctx.route("**/api/self/save", save)
    pg = ctx.new_page()
    pg.goto(f"{server}/self", wait_until="domcontentloaded")
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=10000)
    return ctx, pg


@pytest.mark.parametrize("breite", [320, 393])
def test_self_reiter_vorschau_und_speichern_je_reiter(browser, server, breite):
    """Drei Reiter in EINER Zeile (Aufgabenbereich ≈ 320 px), je Reiter eine
    Vorschau mit Beispiel-Mail und MUSTER-Stempel nur über dem Blindtext, und
    ein Speichern-Knopf, der NUR seinen Bereich schickt."""
    gesendet = []
    ctx, pg = _self_seite(browser, server, _self_kontext(), breite, gesendet)
    pg.evaluate("localStorage.removeItem('self_reiter')")

    leiste = pg.locator("#reiter-leiste")
    assert leiste.is_visible()
    hoehen = pg.evaluate("[...document.querySelectorAll('#reiter-leiste button:not([hidden])')]"
                         ".map(b => Math.round(b.getBoundingClientRect().top))")
    assert len(hoehen) == 3 and len(set(hoehen)) == 1, f"Reiter brechen um: {hoehen}"
    assert pg.is_visible("#p-abw") and not pg.is_visible("#p-sig")

    # Reiter Signatur
    pg.click("#r-sig")
    assert pg.is_visible("#p-sig") and not pg.is_visible("#p-abw")
    pg.frame_locator("#sig-vorschau iframe").locator(".sig-test").wait_for(timeout=5000)
    stempel = pg.evaluate("getComputedStyle(document.querySelector('#p-sig .muster'), '::after').content")
    assert "MUSTER" in stempel
    assert pg.evaluate("!document.querySelector('#sig-vorschau').closest('.muster')"), \
        "Stempel liegt über der Signatur"
    assert pg.is_visible("#sig-auch-oof"), "Hinweis „auch unter der Abwesenheitsnotiz“ fehlt"
    assert pg.is_disabled("#sig-speichern"), "Knopf ohne Änderung muss grau sein"
    pg.select_option("#sig-sel", "Lang")
    _vorschau_enthaelt(pg, "#sig-vorschau", "Lang")
    assert not pg.is_disabled("#sig-speichern")
    assert "Noch nicht gespeichert" in pg.text_content("#sig-hinweis")
    pg.select_option("#sig-sel", "__standard__")          # zurück zum gespeicherten Stand
    assert pg.is_disabled("#sig-speichern") and not pg.is_visible("#sig-hinweis")
    pg.select_option("#sig-sel", "Lang")
    pg.click("#sig-speichern")
    pg.wait_for_function("document.querySelector('#sig-hinweis').textContent.startsWith('✓')")
    assert gesendet[-1] == {"bereich": "signatur", "wahl": {"sig": "Lang"}}
    assert pg.is_disabled("#sig-speichern")

    # Reiter Antwort-Signatur: „— keine —“
    pg.click("#r-min")
    pg.frame_locator("#min-vorschau iframe").locator(".min-test").wait_for(timeout=5000)
    pg.select_option("#min-sel", "")
    pg.wait_for_selector("#min-vorschau .keine-sig", timeout=5000)
    pg.click("#min-speichern")
    pg.wait_for_function("document.querySelector('#min-hinweis').textContent.startsWith('✓')")
    assert gesendet[-1] == {"bereich": "antwort", "wahl": {"min": ""}}
    assert pg.text_content("#min-hinweis") == "✓ Gespeichert."

    # Abwesenheit schickt ihren Bereich, ohne die Signaturwahl
    pg.click("#r-abw")
    assert pg.is_disabled("#speichern"), "nichts geändert"
    pg.check("input[name=status][value=alwaysEnabled]")
    pg.click("#speichern")
    pg.wait_for_function("document.querySelector('#speicher-hinweis').textContent.startsWith('✓')")
    assert pg.is_disabled("#speichern"), "nach dem Speichern ist nichts mehr offen"
    assert gesendet[-1]["bereich"] == "abwesenheit" and gesendet[-1]["wahl"] == {}

    breit = pg.evaluate("document.documentElement.scrollWidth")
    assert breit <= breite, f"Waagerechte Rollleiste bei {breite} px: {breit}"

    # Gemerkter Reiter nach dem Neuladen
    pg.click("#r-min")
    pg.reload(wait_until="domcontentloaded")
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=10000)
    assert pg.is_visible("#p-min")
    ctx.close()


# Vorschauen auf /self stehen seit v1.12.132 in einem abgeschotteten Rahmen
# (sig_preview.js): Text der Box samt Inhalt ihrer iframes.
_VORSCHAU_TEXT = ("(sel) => { const b = document.querySelector(sel); if (!b) return '';"
                  " let t = b.textContent; b.querySelectorAll('iframe').forEach(f => {"
                  " try { t += f.contentDocument.body.textContent; } catch (e) {} }); return t; }")


def _vorschau_enthaelt(pg, sel, text, timeout=5000):
    pg.wait_for_function(f"({_VORSCHAU_TEXT})({sel!r}).includes({text!r})", timeout=timeout)


@pytest.mark.parametrize("mit_sig,mit_ban,mit_disc",
                         [(True, False, True), (False, True, False), (False, False, False)])
def test_self_abwesenheits_vorschau_wie_in_exchange(browser, server, mit_sig, mit_ban, mit_disc):
    """Die Vorschau der Abwesenheitsnotiz trägt Signatur, Banner und Disclaimer
    nur, wenn das Gateway sie anhängt (OOO_APPEND_SIGNATURE/_BANNER/_DISCLAIMER)
    — weder immer alles noch pauschal ohne Disclaimer."""
    ctx, pg = _self_seite(browser, server, _self_kontext(
        oof_mit_signatur=mit_sig, oof_mit_banner=mit_ban, oof_mit_disclaimer=mit_disc), 393, [])
    _vorschau_enthaelt(pg, "#vorschau", "OOF")
    text = pg.evaluate(f"({_VORSCHAU_TEXT})('#vorschau')")
    assert ("SIG" in text) is mit_sig
    assert ("BAN" in text) is mit_ban
    assert ("DISC" in text) is mit_disc
    assert pg.is_visible("#abw-mit-sig") is mit_sig
    ctx.close()


def test_self_nur_ein_reiter_ohne_leiste(browser, server):
    """Darf der Nutzer nichts wählen und ist die Abwesenheit aus, bleibt nur die
    Signatur zur Ansicht — ohne Reiterleiste, ohne Auswahl, ohne Knopf-Wirkung."""
    gesendet = []
    k = _self_kontext(abwesenheit_aktiv=False, oof_mit_signatur=False,
                      waehlbar={"sig": False, "min": False, "oof": False})
    ctx, pg = _self_seite(browser, server, k, 393, gesendet)
    assert not pg.is_visible("#reiter-leiste")
    assert pg.is_visible("#p-sig") and not pg.is_visible("#sig-block")
    assert pg.is_visible("#sig-fest") and not pg.is_visible("#sig-auch-oof")
    pg.frame_locator("#sig-vorschau iframe").locator(".sig-test").wait_for(timeout=5000)
    ctx.close()


def test_self_antwort_signatur_als_reine_ansicht(browser, server):
    """Weder wählbar noch festgeschrieben, aber eine Antwort-Signatur wirkt:
    Reiter als Ansicht — ohne Auswahl und Knopf, mit Hinweis, statt verborgen."""
    gesendet = []
    k = _self_kontext(waehlbar={"sig": True, "min": False, "oof": False}, min_template="Kurz")
    ctx, pg = _self_seite(browser, server, k, 393, gesendet)
    assert pg.is_visible("#r-min")
    pg.click("#r-min")
    assert pg.is_visible("#p-min") and not pg.is_visible("#min-block")
    assert not pg.is_visible("#min-speichern")
    assert "Von deiner Organisation vorgegeben: Kurz" in pg.text_content("#min-org")
    assert not pg.is_visible("#min-keine-hinweis")      # verweist auf eine Auswahl, die fehlt
    ctx.close()


def test_self_ohne_antwort_signatur_kein_ansichts_reiter(browser, server):
    gesendet = []
    k = _self_kontext(waehlbar={"sig": True, "min": False, "oof": False}, min_template="")
    ctx, pg = _self_seite(browser, server, k, 393, gesendet)
    assert not pg.is_visible("#r-min")
    ctx.close()


# ── Self-Service im Aufgabenbereich des Add-ins ──────────────────────────────
#
# Der Lese-Knopf öffnet /self?et= im Aufgabenbereich von Outlook im Web. Startet
# die Seite per Zeitgeber vor Office.onReady, ist imOffice() beim 401 noch
# falsch, und anmelden() leitet IM RAHMEN zu /auth/login um — die Seite trägt
# X-Frame-Options: DENY, der Bereich zeigt nur das Sperrsymbol. Hier wird
# office.js durch einen Nachbau ersetzt, der sich erst nach 3 s meldet.

_OFFICE_LANGSAM = """
window.__dialoge = [];
window.Office = { AsyncResultStatus: { Succeeded: 'succeeded' },
  EventType: { DialogMessageReceived: 'm', DialogEventReceived: 'e' },
  onReady: function (cb) { setTimeout(function () {
    if (%(mit_dialog)s) {
      Office.context = { mailbox: {}, officeTheme: %(thema)s, ui: { displayDialogAsync: function (url, opt, cb) {
        window.__dialoge.push(url);
        // Erster Versuch wie „Ignorieren“ im Office-Hinweis (Fehler 12009).
        if (%(ablehnen)s && window.__dialoge.length === 1 && cb) {
          cb({ status: 'failed', error: { code: 12009, message: 'ignoriert' } });
        }
      } } };
    }
    cb({ host: %(host)s });
  }, %(verzoegerung)d); } };
"""


def _office_nachbau(ctx, mit_dialog=True, host="'Outlook'", verzoegerung=3000, ablehnen=False,
                    thema="undefined"):
    js = _OFFICE_LANGSAM % {"mit_dialog": "true" if mit_dialog else "false", "thema": thema,
                            "host": host, "verzoegerung": verzoegerung,
                            "ablehnen": "true" if ablehnen else "false"}
    ctx.route("https://appsforoffice.microsoft.com/**",
              lambda r: r.fulfill(status=200, content_type="application/javascript", body=js))


def _im_rahmen(browser, server, **nachbau):
    ctx = browser.new_context()
    _office_nachbau(ctx, **nachbau)
    pg = ctx.new_page()
    pg.set_content(f'<iframe id="r" src="{server}/self?et=" width="320" height="440"></iframe>')
    pg.wait_for_function("() => window.frames.length === 1")
    rahmen = next(f for f in pg.frames if "/self" in f.url or "/auth" in f.url)
    return ctx, pg, rahmen


def test_aufgabenbereich_wartet_auf_office_und_oeffnet_den_dialog(browser, server):
    ctx, pg, rahmen = _im_rahmen(browser, server)
    try:
        rahmen.wait_for_function("() => window.__dialoge && window.__dialoge.length > 0", timeout=8000)
        assert "/auth/login/microsoft" in rahmen.evaluate("() => window.__dialoge[0]")
        assert "/auth/login?" not in rahmen.url, rahmen.url
    finally:
        ctx.close()


def test_aufgabenbereich_nach_ignorieren_bietet_erneuten_versuch(browser, server):
    """„Ignorieren“ (12009): Knopf statt „Seite neu laden“, sein Klick öffnet den Dialog erneut."""
    ctx, pg, rahmen = _im_rahmen(browser, server, ablehnen=True)
    try:
        rahmen.wait_for_selector("#fehler:not([hidden])", timeout=8000)
        assert "Allow" in rahmen.inner_text("#fehler")
        assert rahmen.is_visible("#tab-anmelden-btn")
        rahmen.click("#tab-anmelden-btn")
        rahmen.wait_for_function("() => window.__dialoge.length === 2", timeout=3000)
        assert "/auth/login/microsoft" in rahmen.evaluate("() => window.__dialoge[1]")
    finally:
        ctx.close()


def test_aufgabenbereich_ohne_dialog_leitet_nicht_um(browser, server):
    """Fehlt die Dialog-Schnittstelle, Meldung statt Weiterleitung in den Rahmen."""
    ctx, pg, rahmen = _im_rahmen(browser, server, mit_dialog=False)
    try:
        rahmen.wait_for_selector("#fehler:not([hidden])", timeout=8000)
        assert "kein Anmeldefenster" in rahmen.inner_text("#fehler")
        assert rahmen.is_visible("#im-browser")
        assert "/self" in rahmen.url and "/auth/login" not in rahmen.url, rahmen.url
    finally:
        ctx.close()


def test_aufgabenbereich_meldet_sich_wenn_office_nie_antwortet(browser, server):
    ctx, pg, rahmen = _im_rahmen(browser, server, verzoegerung=10 ** 9)
    try:
        rahmen.wait_for_selector("#fehler:not([hidden])", timeout=15000)
        assert "Outlook hat nicht geantwortet" in rahmen.inner_text("#fehler")
        assert "/auth/login" not in rahmen.url
    finally:
        ctx.close()


def test_eigenes_fenster_leitet_weiter_zur_anmeldung(browser, server):
    """Gegenstück: Ohne Rahmen bleibt der gewohnte Weg über /auth/login."""
    ctx = browser.new_context()
    _office_nachbau(ctx, mit_dialog=False, host="null", verzoegerung=10)
    pg = ctx.new_page()
    try:
        pg.goto(f"{server}/self", wait_until="domcontentloaded")
        pg.wait_for_url("**/auth/login?next=/self", timeout=8000)
    finally:
        ctx.close()


# ── Tab: stille Anmeldung per NAA ────────────────────────────────────────────
#
# `authentication.authenticate` ist eine Webanmeldung ohne Broker und fragt im
# Tab auf dem iPhone nach dem Benutzernamen, statt das Konto des
# Authenticators zu nehmen. Deshalb versucht der Tab zuerst still NAA; das
# Fenster bleibt der Rückfall.
# TeamsJS und MSAL werden hier nachgebaut.

_TEAMS_NACHBAU = """
window.__fenster = [];
window.microsoftTeams = { app: { initialize: function () { return Promise.resolve(); },
    getContext: function () { return Promise.resolve({ app: { theme: window.__teamsThema } }); },
    registerOnThemeChangeHandler: function (h) { window.__themaWechsel = h; } },
  authentication: { authenticate: function (o) { window.__fenster.push(o.url);
    return new Promise(function () {}); } } };
"""

_MSAL_NACHBAU = """
window.__naa = [];
window.msal = { createNestablePublicClientApplication: function (konf) {
  window.__naa.push(konf.auth.clientId);
  return Promise.resolve({ acquireTokenSilent: function (a) {
    window.__naa.push(a.scopes[0]);
    return %(still)s ? Promise.resolve({ accessToken: 'ZUGRIFF' })
                     : Promise.reject(new Error('InteractionRequired'));
  } });
} };
"""

_TAB_KONTEXT = {"email": "a@x.example", "freigeschaltet": True, "abwesenheit_aktiv": True,
                "darf_vorlagen": False, "waehlbar": {"sig": False, "min": False, "oof": False},
                "oof_template": "K", "sig_template": "S", "standard": {}, "wahl": {}, "listen": {},
                "ooo": {"status": "scheduled", "start": "2026-10-11", "ende": "2026-10-12",
                        "start_zeit": "09:00", "ende_zeit": "17:00", "ganztaegig": False},
                "announce_supported": False,
                "announce": {"an": False, "mode": "anzahl", "x": 3, "privat": True, "extern": False},
                "zugriff": True}


def _tab(browser, server, monkeypatch, still=True, sitzung=200, system="light",
         teams_thema=None, wahl=None):
    import json
    import settings_store
    echt = settings_store.get
    fest = {"BOOTSTRAP_CLIENT_ID": "CID", "TENANT_ID": "TID"}
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: fest[k] if k in fest else echt(k, *a, **kw))
    from webui.routen import addin
    tausch, kontext = [], []
    ctx = browser.new_context(viewport={"width": 393, "height": 850}, color_scheme=system)
    ctx.add_init_script(f"window.__teamsThema = {json.dumps(teams_thema)};"
                        + (f"localStorage.setItem('exo-theme', {json.dumps(wahl)});" if wahl else ""))
    # TeamsJS trägt eine Integritätsprüfung — ein Nachbau unter seiner Adresse
    # würde blockiert. Deshalb vorab einsetzen und das CDN leer antworten lassen.
    ctx.add_init_script(_TEAMS_NACHBAU)
    ctx.route(addin.TEAMSJS_URL, lambda r: r.fulfill(status=404, body=""))
    ctx.route("**/static/vendor/msal-browser-*.js", lambda r: r.fulfill(
        status=200, content_type="application/javascript",
        body=_MSAL_NACHBAU % {"still": "true" if still else "false"}))

    def tauschen(r):
        tausch.append(r.request.headers.get("authorization"))
        r.fulfill(status=sitzung, content_type="application/json",
                  body=json.dumps({"token": "SITZUNG"} if sitzung == 200 else {"detail": "x"}))
    ctx.route("**/addin/tab/sitzung*", tauschen)

    def ctx_abruf(r):
        kopf = r.request.headers.get("x-addin-session")
        kontext.append(kopf)
        if kopf == "SITZUNG":
            r.fulfill(status=200, content_type="application/json", body=json.dumps(_TAB_KONTEXT))
        else:
            r.fulfill(status=401, content_type="application/json", body='{"detail":"x"}')
    ctx.route("**/api/self/context", ctx_abruf)
    ctx.route("**/api/self/preview*", lambda r: r.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"oof_html": "", "sig_html": "", "banner_html": "", "disclaimer_html": ""})))
    pg = ctx.new_page()
    pg.goto(f"{server}/self?host=teams", wait_until="domcontentloaded")
    return ctx, pg, tausch, kontext


def test_tab_meldet_sich_still_per_naa_an(browser, server, monkeypatch):
    ctx, pg, tausch, kontext = _tab(browser, server, monkeypatch)
    try:
        pg.wait_for_selector("#inhalt:not([hidden])", timeout=8000)
        assert pg.evaluate("() => window.__naa") == ["CID", "api://CID/access_as_user"]
        assert tausch == ["Bearer ZUGRIFF"]
        assert kontext == [None, "SITZUNG"]                    # 401, dann mit Sitzung
        assert not pg.is_visible("#tab-anmelden")
        assert pg.evaluate("() => window.__fenster") == []      # kein Fenster
        assert pg.evaluate("() => localStorage.getItem('exo_addin_session')") == "SITZUNG"
    finally:
        ctx.close()


@pytest.mark.parametrize("still,sitzung", [(False, 200), (True, 403), (True, 401)])
def test_tab_ohne_naa_bietet_das_fenster(browser, server, monkeypatch, still, sitzung):
    """Scheitert NAA (kein stilles Token, Gateway lehnt ab): Knopf, Klick → Fenster.
    Und nur EIN Versuch — sonst drehte sich die Seite im Kreis."""
    ctx, pg, tausch, kontext = _tab(browser, server, monkeypatch, still=still, sitzung=sitzung)
    try:
        pg.wait_for_selector("#tab-anmelden:not([hidden])", timeout=8000)
        assert pg.evaluate("() => window.__fenster") == []      # erst auf Klick
        pg.wait_for_timeout(300)
        assert len(tausch) == (1 if still else 0)
        assert kontext == [None]
        pg.click("#tab-anmelden-btn")
        pg.wait_for_function("() => window.__fenster.length === 1", timeout=3000)
        assert "/auth/login/microsoft" in pg.evaluate("() => window.__fenster[0]")
    finally:
        ctx.close()



# ── Self-Service: Hell/Dunkel ────────────────────────────────────────────────
#
# Rangfolge: eigene Wahl (Knopf, „exo-theme“ wie in der Verwaltung) → Design
# von Teams/Outlook → System/Browser. Die Vorschau bleibt hell.

_FLAECHEN_PRUEFUNG = """() => {
  const lum = c => { const m = c.match(/\\d+(\\.\\d+)?/g); if (!m || (m.length > 3 && +m[3] === 0)) return null;
                     return (+m[0] * 299 + +m[1] * 587 + +m[2] * 114) / 1000; };
  const funde = [];
  for (const e of document.querySelectorAll('body *')) {
    if (e.closest('.vorschau') || !e.offsetParent) continue;
    const st = getComputedStyle(e), g = lum(st.backgroundColor);
    if (g !== null && g > 200) funde.push('hell: ' + (e.id || e.className || e.tagName));
    const hatText = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (hatText && lum(st.color) !== null && lum(st.color) < 110) funde.push('dunkler Text: ' + (e.id || e.className || e.tagName));
  }
  return funde;
}"""


def _thema(pg):
    return pg.evaluate("() => document.documentElement.getAttribute('data-theme')")


@pytest.mark.parametrize("breite", [393, 320])
def test_self_folgt_dem_system_und_die_vorschau_bleibt_hell(browser, server, monkeypatch, breite):
    ctx, pg, _t, _k = _tab(browser, server, monkeypatch, system="dark")
    try:
        pg.set_viewport_size({"width": breite, "height": 850})
        pg.wait_for_selector("#inhalt:not([hidden])", timeout=8000)
        assert _thema(pg) == "dark"
        assert pg.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(15, 23, 42)"
        assert pg.evaluate("() => getComputedStyle(document.querySelector('.vorschau')).backgroundColor") \
            == "rgb(255, 255, 255)"
        pg.evaluate("() => { document.getElementById('nur-anzeige').hidden = false; }")
        assert pg.evaluate("() => [...document.querySelectorAll('input[type=date], select')]"
                           ".filter(e => e.offsetParent).length") >= 2   # Felder sind im Bild
        assert pg.evaluate(_FLAECHEN_PRUEFUNG) == []
        assert pg.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
        assert pg.inner_text("#thema-knopf") == "☀"
    finally:
        ctx.close()


def test_self_hell_hat_keine_dunklen_reste(browser, server, monkeypatch):
    ctx, pg, _t, _k = _tab(browser, server, monkeypatch, system="light")
    try:
        pg.wait_for_selector("#inhalt:not([hidden])", timeout=8000)
        assert _thema(pg) == "light"
        assert pg.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(248, 250, 252)"
    finally:
        ctx.close()


def test_self_teams_design_geht_vor_dem_system_und_folgt_dem_wechsel(browser, server, monkeypatch):
    ctx, pg, _t, _k = _tab(browser, server, monkeypatch, system="light", teams_thema="dark")
    try:
        pg.wait_for_selector("#inhalt:not([hidden])", timeout=8000)
        pg.wait_for_function("() => document.documentElement.getAttribute('data-theme') === 'dark'", timeout=3000)
        pg.evaluate("() => window.__themaWechsel('default')")
        assert _thema(pg) == "light"
        pg.evaluate("() => window.__themaWechsel('contrast')")
        assert _thema(pg) == "dark"
    finally:
        ctx.close()


def test_self_eigene_wahl_geht_vor_teams_und_knopf_merkt_sie(browser, server, monkeypatch):
    ctx, pg, _t, _k = _tab(browser, server, monkeypatch, system="dark", teams_thema="dark", wahl="light")
    try:
        pg.wait_for_selector("#inhalt:not([hidden])", timeout=8000)
        pg.wait_for_timeout(300)
        assert _thema(pg) == "light"
        pg.evaluate("() => window.__themaWechsel('dark')")
        assert _thema(pg) == "light"
        pg.click("#thema-knopf")
        assert _thema(pg) == "dark"
        assert pg.evaluate("() => localStorage.getItem('exo-theme')") == "dark"
    finally:
        ctx.close()


@pytest.mark.parametrize("farbe,erwartet", [("'#1f1f1f'", "dark"), ("'#ffffff'", "light")])
def test_self_im_aufgabenbereich_folgt_dem_outlook_design(browser, server, farbe, erwartet):
    ctx = browser.new_context(color_scheme="light" if erwartet == "dark" else "dark")
    _office_nachbau(ctx, verzoegerung=10, thema="{ bodyBackgroundColor: %s }" % farbe)
    pg = ctx.new_page()
    try:
        pg.set_content(f'<iframe id="r" src="{server}/self?et=" width="320" height="440"></iframe>')
        pg.wait_for_function("() => window.frames.length === 1")
        rahmen = next(f for f in pg.frames if "/self" in f.url)
        rahmen.wait_for_function(
            f"() => document.documentElement.getAttribute('data-theme') === '{erwartet}'", timeout=5000)
    finally:
        ctx.close()


def test_signatur_und_smime_erst_nach_bereitschaft(seite):
    """Stufe „Verarbeitung“ (v1.12.188, verarbeitung.py): Signatur und S/MIME
    sind gesperrt, bis die gespeicherte Verarbeitung belegt ist; Abwählen der
    Verarbeitung nimmt beide Haken heraus."""
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_load_state("networkidle")
    pg.evaluate("""() => {
      document.getElementById('mb-table-wrap').style.display = 'block';
      renderMailboxTable([
        {email: 'neu@contoso.example', name: 'N', type: 'user', sig: false, smime: false},
        {email: 'wartet@contoso.example', name: 'W', type: 'shared', sig: false, smime: false,
         verarbeiten: true, bereit: false},
        {email: 'bereit@contoso.example', name: 'B', type: 'user', sig: false, smime: false,
         verarbeiten: true, bereit: true},
        {email: 'aktiv@contoso.example', name: 'A', type: 'user', sig: true, smime: true},
      ]); }""")

    def zustand():
        return pg.evaluate("""() => Array.from(document.querySelectorAll('#mb-tbody tr')).map(tr => [
            tr.dataset.search.split(' ')[0],
            tr.querySelector('.mb-verarb').checked,
            tr.querySelector('.mb-sig').disabled, tr.querySelector('.mb-smime').disabled])""")
    z = {r[0]: r[1:] for r in zustand()}
    assert z["neu@contoso.example"] == [False, True, True]
    assert z["wartet@contoso.example"] == [True, True, True]
    assert z["bereit@contoso.example"] == [True, False, False]
    assert z["aktiv@contoso.example"] == [True, False, False]
    assert "wartet auf Exchange" in pg.inner_text("#mb-tbody tr:nth-child(2)")
    # Frisch angehakte Verarbeitung gibt NICHTS frei — erst speichern, dann belegen
    pg.locator("#mb-tbody tr:nth-child(1) .mb-verarb").check()
    assert pg.locator("#mb-tbody tr:nth-child(1) .mb-sig").is_disabled()
    # Verarbeitung ab → Haken eines aktiven Postfachs gehen mit
    pg.locator("#mb-tbody tr:nth-child(4) .mb-verarb").uncheck()
    assert not pg.locator("#mb-tbody tr:nth-child(4) .mb-sig").is_checked()
    assert not pg.locator("#mb-tbody tr:nth-child(4) .mb-smime").is_checked()


def test_statuszelle_einzeilig_auf_dem_telefon(seite):
    """● bzw. ✗ und ℹ stehen in der Statusspalte nebeneinander. Auf dem iPhone
    (Safari, breiteres ●) rutschte das ℹ in eine zweite Zeile; Chromium setzt die
    Zeichen schmaler und bricht hier nicht um. Geprüft wird deshalb, dass die
    Zelle nicht umbrechen DARF — und dass beide in einer Zeile stehen."""
    pg = seite("/mailboxes", breite=393)
    pg.wait_for_load_state("networkidle")
    pg.evaluate("""() => {
      document.getElementById('mb-table-wrap').style.display = 'block';
      document.getElementById('th-status').style.display = '';
      _hasHealthData = true;
      renderMailboxTable([
        {email: 'gesund@contoso.example', name: 'G', type: 'user', sig: true, smime: false,
         health_overall: 'ok', health_checks: {}},
        {email: 'krank@contoso.example', name: 'K', type: 'shared', sig: true, smime: false,
         health_overall: 'error', health_checks: {}},
      ]); }""")
    zellen = pg.evaluate("""() => Array.from(document.querySelectorAll('.mb-status-zelle')).map(td => {
        const z = td.querySelector('span'), k = td.querySelector('button');
        return [getComputedStyle(td).whiteSpace,
                Math.round(z.getBoundingClientRect().top), Math.round(k.getBoundingClientRect().top)];
      })""")
    for umbruch, zeichen, knopf in zellen:
        assert umbruch == "nowrap", zellen
        assert abs(zeichen - knopf) <= 4, zellen


def _mb_serverantwort(zeilen, zustand=None):
    """Antwort von /api/mailboxes?seite=… wie der Server sie baut (derselbe filter_zeilen).
    `zustand["abteilungen_bekannt"] = False` spielt nicht lesbare Abteilungen nach (dieselbe Prüfung wie der Server)."""
    from urllib.parse import parse_qs, urlparse
    from webui.routen import mailboxes as mbroute

    def antwort(route):
        q = {k: v[0] for k, v in parse_qs(urlparse(route.request.url).query).items()}
        treffer = mbroute.filter_zeilen(zeilen, q.get("q", ""), q.get("typ", ""), q.get("sig", ""),
                                        q.get("smime", ""), q.get("ausnahme") == "true",
                                        q.get("ruhend") == "true", q.get("aktiv") == "true",
                                        q.get("abteilung", ""))
        je, nr = int(q.get("je_seite", 100)), int(q.get("seite", 1))
        extra = {}
        if mbroute._abteilung_unbekannt({"abteilungen_bekannt": (zustand or {}).get("abteilungen_bekannt", True)},
                                        q.get("abteilung", "")):
            treffer, extra = [], {"abteilung_unbekannt": mbroute.ABTEILUNG_UNBEKANNT}
        route.fulfill(json={"ok": True, **extra, "mailboxes": treffer[(nr - 1) * je: nr * je], "gesamt": len(zeilen),
                            "abteilungen": sorted({z["abteilung"] for z in zeilen if z.get("abteilung")}),
                            "treffer": len(treffer), "seite": nr, "je_seite": je,
                            "seiten": max(1, -(-len(treffer) // je))})
    return antwort


def _mb_seite_oeffnen(seite, zeilen, **kw):
    pg = seite("/mailboxes", breite=kw.get("breite", 1280), thema=kw.get("thema", "light"),
               vorher=lambda p: p.route("**/api/mailboxes?*", _mb_serverantwort(zeilen, kw.get("zustand"))))
    pg.wait_for_load_state("networkidle")
    pg.wait_for_selector("#mb-tbody tr")
    return pg


def _mb_adressen(pg):
    return pg.evaluate("() => Array.from(document.querySelectorAll('#mb-tbody tr'))"
                       ".map(tr => tr.dataset.search.split(' ')[0])")


_MB_DREI = [{"email": "a@contoso.example", "name": "A", "type": "user", "sig": True, "smime": True},
            {"email": "b@contoso.example", "name": "B", "type": "user", "sig": True, "smime": False},
            {"email": "c@contoso.example", "name": "C", "type": "shared", "sig": False, "smime": False}]


def test_postfachfilter_signatur_und_smime(seite):
    """Filter „Signatur“ und „S/MIME“: die Seite fragt den Server (filter_zeilen) mit den
    Filterwerten; Zähler „x von y“, Filtermarke."""
    pg = _mb_seite_oeffnen(seite, _MB_DREI)
    assert _mb_adressen(pg) == ["a@contoso.example", "b@contoso.example", "c@contoso.example"]
    pg.click("#mb-filter-knopf")
    pg.select_option("#mb-sig-filter", "an")
    pg.wait_for_function("() => document.querySelectorAll('#mb-tbody tr').length === 2")
    assert _mb_adressen(pg) == ["a@contoso.example", "b@contoso.example"]
    assert pg.inner_text("#mb-filter-count") == "2 von 3 Postfächern"
    assert pg.inner_text("#mb-filter-knopf").startswith("Filter (1)")
    pg.select_option("#mb-smime-filter", "an")
    pg.wait_for_function("() => document.querySelectorAll('#mb-tbody tr').length === 1")
    assert _mb_adressen(pg) == ["a@contoso.example"]
    pg.select_option("#mb-sig-filter", "aus")
    pg.select_option("#mb-smime-filter", "aus")
    pg.wait_for_function("() => document.querySelector('#mb-tbody tr')?.dataset.search?.startsWith('c@')")
    assert _mb_adressen(pg) == ["c@contoso.example"]
    pg.context.close()


_MB_ABT = [{"email": "max@firma.example", "name": "Max Mustermann", "type": "user", "sig": True, "smime": False,
            "abteilung": "Vertrieb"},
           {"email": "erika@firma.example", "name": "Erika Musterfrau", "type": "user", "sig": False, "smime": False,
            "abteilung": "Vertrieb"},
           {"email": "tom@firma.example", "name": "Tom Beispiel", "type": "user", "sig": True, "smime": False,
            "abteilung": "Technik"},
           {"email": "info@firma.example", "name": "Info", "type": "shared", "sig": False, "smime": False}]


@pytest.mark.parametrize("breite,thema", [(1280, "light"), (1280, "dark"), (393, "light")])
def test_postfachliste_abteilung_und_filter(seite, breite, thema):
    """Abteilung unter dem Namen (ohne Eintrag keine Zeile) und Filter danach, zusammen mit Suche und Signaturfilter;
    die Sammelaktion schickt den Filter mit."""
    pg = _mb_seite_oeffnen(seite, _MB_ABT, breite=breite, thema=thema)
    zellen = pg.evaluate("""() => Array.from(document.querySelectorAll('#mb-tbody td.mb-postfach')).map(td => {
        const a = td.querySelector('[data-feld=abteilung]'); return a ? a.textContent : null; })""")
    assert zellen == ["Vertrieb", "Vertrieb", "Technik", None]
    pg.click("#mb-filter-knopf")
    assert pg.evaluate("() => Array.from(document.getElementById('mb-abt-filter').options).map(o => o.text)") \
        == ["Abteilung: alle", "Abteilung: keine", "Abteilung: Technik", "Abteilung: Vertrieb"]
    pg.select_option("#mb-abt-filter", "Vertrieb")
    pg.wait_for_function("() => document.querySelectorAll('#mb-tbody tr').length === 2")
    assert _mb_adressen(pg) == ["max@firma.example", "erika@firma.example"]
    assert pg.inner_text("#mb-filter-knopf").startswith("Filter (1)")
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Seite läuft über"
    ziel = os.environ.get("DURCHSICHT_DIR")
    if ziel:
        Path(ziel).mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(Path(ziel) / f"abteilung_{thema}_{breite}.png"), full_page=False)
    pg.select_option("#mb-sig-filter", "an")
    pg.wait_for_function("() => document.querySelectorAll('#mb-tbody tr').length === 1")
    assert _mb_adressen(pg) == ["max@firma.example"]
    pg.select_option("#mb-sig-filter", "")
    pg.select_option("#mb-abt-filter", "(ohne)")
    pg.wait_for_function("() => document.querySelector('#mb-tbody tr')?.dataset.search?.startsWith('info@')")
    assert pg.locator("#mb-tbody tr").count() == 1
    pg.context.close()


def test_postfachliste_abteilungen_nicht_lesbar_zeigt_grund_statt_treffer(seite):
    """Auswahl „Abteilung: keine“ steht noch, die Abteilungen sind aber nicht lesbar (Neustart, Entra-Fehler):
    Die Liste zeigt den Grund, keine Zeile, die wie ein Treffer aussieht."""
    zustand = {"abteilungen_bekannt": True}
    pg = _mb_seite_oeffnen(seite, _MB_ABT, zustand=zustand)
    pg.click("#mb-filter-knopf")
    pg.select_option("#mb-abt-filter", "(ohne)")
    pg.wait_for_function("() => document.querySelectorAll('#mb-tbody td.mb-postfach').length === 1")
    zustand["abteilungen_bekannt"] = False
    pg.select_option("#mb-sig-filter", "aus")       # irgendein neuer Abruf der Liste
    pg.wait_for_function("() => document.getElementById('mb-tbody').textContent.includes('nicht lesbar')")
    assert pg.locator("#mb-tbody td.mb-postfach").count() == 0
    bild = os.environ.get("DURCHSICHT_DIR")
    if bild:
        Path(bild).mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=os.path.join(bild, "abteilung_unbekannt_light_1280.png"))
    pg.context.close()


def test_postfachliste_ohne_abteilungen_keine_auswahl(seite):
    pg = _mb_seite_oeffnen(seite, _MB_DREI)
    assert pg.locator("#mb-abt-filter").is_hidden()
    assert pg.locator("#mb-tbody [data-feld=abteilung]").count() == 0
    pg.context.close()


def test_postfachliste_blaettert_bei_5000_postfaechern(seite):
    zeilen = [{"email": f"p{i:04d}@contoso.example", "name": f"P{i}", "type": "user", "sig": i % 2 == 0,
               "smime": False} for i in range(5000)]
    pg = _mb_seite_oeffnen(seite, zeilen)
    assert pg.inner_text("#mb-seite-text") == "1–100 von 5.000 Postfächern · Seite 1 von 50"
    assert pg.locator("#mb-tbody tr").count() == 100
    assert pg.is_disabled("#mb-seite-zurueck") and not pg.is_disabled("#mb-seite-weiter")
    pg.click("#mb-seite-weiter")
    pg.wait_for_function("() => document.querySelector('#mb-tbody tr')?.dataset.search?.startsWith('p0100@')")
    assert pg.inner_text("#mb-seite-text") == "101–200 von 5.000 Postfächern · Seite 2 von 50"
    pg.select_option("#mb-je-seite", "500")
    pg.wait_for_function("() => document.querySelectorAll('#mb-tbody tr').length === 500")
    assert pg.inner_text("#mb-seite-text") == "1–500 von 5.000 Postfächern · Seite 1 von 10"
    # Die Sammelaktion sagt, wie viele Postfächer „alle“ und „diese Seite“ sind.
    assert pg.evaluate("() => Array.from(document.getElementById('mb-massen-umfang').options).map(o => o.text)") \
        == ["alle Postfächer (5.000)", "diese Seite (500)"]
    pg.context.close()


def test_ungespeicherte_aenderung_fragt_vor_dem_blaettern(seite):
    zeilen = [{"email": f"p{i:03d}@contoso.example", "name": f"P{i}", "type": "user", "sig": False,
               "smime": False} for i in range(150)]
    pg = _mb_seite_oeffnen(seite, zeilen)
    pg.click("#mb-tbody tr:first-child .mb-verarb")
    pg.click("#mb-seite-weiter")
    assert pg.is_visible("#mb-verlassen-dialog")
    assert pg.evaluate("() => document.activeElement.id") == "mb-verlassen-speichern"
    # Abbrechen: bleibt auf Seite 1, Änderung bleibt stehen
    pg.click("#mb-verlassen-dialog [data-antwort=abbrechen]")
    assert not pg.is_visible("#mb-verlassen-dialog")
    assert pg.inner_text("#mb-seite-text").startswith("1–100")
    assert pg.is_checked("#mb-tbody tr:first-child .mb-verarb")
    # Verwerfen: weiter auf Seite 2
    pg.click("#mb-seite-weiter")
    pg.click("#mb-verlassen-dialog [data-antwort=verwerfen]")
    pg.wait_for_function("() => document.querySelector('#mb-tbody tr')?.dataset.search?.startsWith('p100@')")
    assert pg.inner_text("#mb-seite-text").startswith("101–150")
    pg.context.close()


def test_filterwechsel_mit_offener_aenderung_stellt_den_filter_bei_abbruch_zurueck(seite):
    pg = _mb_seite_oeffnen(seite, _MB_DREI)
    pg.click("#mb-tbody tr:first-child .mb-verarb")
    pg.click("#mb-filter-knopf")
    pg.select_option("#mb-sig-filter", "an")
    pg.wait_for_selector("#mb-verlassen-dialog", state="visible")
    pg.click("#mb-verlassen-dialog [data-antwort=abbrechen]")
    assert pg.input_value("#mb-sig-filter") == ""
    assert len(_mb_adressen(pg)) == 3
    pg.context.close()


# Postfachliste mit einer festgelegten Zeile (Gruppe, Standardrichtlinie, Add-in
# aus zwei Gruppen) — für Höhe und Chips.
_MB_FEST = """[
  {email: 'a@contoso.example', name: 'A', type: 'user', sig: true, smime: false, template: 'x',
   standard: {sig: 'default', min: 'kurz', addin: ['A', 'B']},
   fest: {sig: 'Vertrieb', min: '', addin: 'Vertrieb, Technik'}},
  {email: 'b@contoso.example', name: 'B', type: 'user', sig: true, smime: false}]"""


def _postfaecher_zeichnen(pg):
    pg.wait_for_load_state("networkidle")
    pg.evaluate("""() => {
      // Schlechtester Fall: Lizenzzähler sichtbar.
      document.getElementById('fairuse-counter').style.display = '';
      document.getElementById('mb-table-wrap').style.display = '';
      renderMailboxTable(%s); }""" % _MB_FEST)


@pytest.mark.parametrize("breite,hoehe", [(393, 800), (320, 700)])
def test_erste_postfachzeile_ohne_rollen_sichtbar(seite, breite, hoehe):
    """Stünden über der Liste Erklärtext, sechs Filter und sechs Sammelaktionen
    offen, läge bei 393 px die erste Postfachzeile unter dem Bildschirmrand.
    Deshalb eine Leiste (Suche, „Filter“, „Aktionen“)."""
    pg = seite("/mailboxes", breite=breite, hoehe=hoehe)
    _postfaecher_zeichnen(pg)
    r = pg.evaluate("""() => {
      const tr = document.querySelector('#mb-tbody tr');
      const leiste = document.querySelector('.mb-werkzeug');
      const kinder = Array.from(leiste.children).filter(e => e.offsetParent !== null);
      return {oben: tr.getBoundingClientRect().top + scrollY,
              breit: document.documentElement.scrollWidth,
              // Eine Zeile = jedes Element beginnt oberhalb der Unterkante des
              // obersten. Gleiche Oberkante zu verlangen wäre falsch: Suchfeld
              // und Knöpfe sind verschieden hoch und mittig ausgerichtet.
              zeilen: (() => { const r = kinder.map(e => e.getBoundingClientRect());
                               const unten = Math.min(...r.map(x => x.bottom));
                               return r.some(x => x.top >= unten) ? 2 : 1; })()}; }""")
    assert r["oben"] < hoehe - 100, f"erste Postfachzeile erst bei {r['oben']:.0f} px"
    assert r["breit"] <= breite, f"waagerechte Rollleiste: {r['breit']} px"
    assert r["zeilen"] == 1, "Suche, Filter und Aktionen brechen um"
    # Aufgeklappt sind alle Funktionen erreichbar; immer nur ein Bereich offen.
    pg.check("#adv-cb-einstellungen")
    pg.click("#mb-aktionen-knopf")
    pg.select_option("#mb-massen-aktion", "vorlage")
    assert pg.is_visible("#regel-probe-alle-btn") and pg.is_visible("#mb-massen-vorlage")
    pg.click("#mb-filter-knopf")
    assert pg.is_visible("#mb-ruhend-filter") and not pg.is_visible("#regel-probe-alle-btn")
    assert pg.get_attribute("#mb-filter-knopf", "aria-expanded") == "true"
    assert pg.evaluate("() => document.documentElement.scrollWidth") <= breite


@pytest.mark.parametrize("thema", ["light", "dark"])
def test_festgelegte_auswahl_zeigt_nur_die_quelle_als_farbchip(seite, thema):
    pg = seite("/mailboxes", breite=1280, thema=thema)
    _postfaecher_zeichnen(pg)
    r = pg.evaluate("""() => {
      const tr = document.querySelector('#mb-tbody tr');
      const zelle = sel => tr.querySelector(sel).closest('td');
      const hell = el => { const m = getComputedStyle(el).backgroundColor.match(/\\d+/g).slice(0, 3).map(Number);
                           return m.reduce((a, b) => a + b, 0) / 3; };
      const chips = sel => Array.from(zelle(sel).querySelectorAll('.wahl-fest .gruppen-chip'))
        .map(c => ({text: c.textContent, farbe: c.dataset.gruppenfarbe, hell: hell(c),
                    bg: getComputedStyle(c).backgroundColor}));
      const s = tr.querySelector('select.mb-template');
      return {option: s.options[s.selectedIndex].text, gesperrt: s.disabled, titel: s.title,
              sig: chips('select.mb-template'), min: chips('select.mb-min-sig'),
              addin: chips('select.mb-addin-modus'), soll: gruppenFarbe('Vertrieb'),
              ruht: zelle('select.mb-template').querySelector('.wahl-ruht').textContent}; }""")
    assert r["option"] == "Standard" and r["gesperrt"] is True
    assert r["titel"] == "Festgelegt durch Gruppe „Vertrieb“"
    assert [c["text"] for c in r["sig"]] == ["Vertrieb"]
    assert r["sig"][0]["farbe"] == str(r["soll"])
    assert [(c["text"], c["farbe"]) for c in r["min"]] == [("Standardrichtlinie", "standard")]
    assert [c["text"] for c in r["addin"]] == ["Vertrieb", "Technik"]
    assert r["addin"][0]["farbe"] == r["sig"][0]["farbe"], "gleiche Gruppe, gleiche Farbe"
    assert r["ruht"].startswith("Zuweisung „x“ ruht")
    for c in r["sig"] + r["min"] + r["addin"]:
        if thema == "dark":
            assert c["hell"] < 90, f"Chip leuchtet im Dunkelmodus: {c}"
        else:
            assert c["hell"] > 200, f"Chip ohne helle Farbe: {c}"
    # Gruppe und Standardrichtlinie sind unterscheidbar.
    assert r["sig"][0]["bg"] != r["min"][0]["bg"]


def test_sammellauf_anzeige_mit_echten_zustaenden(seite):
    """Das Backend liefert 'laeuft'/'fertig' klein. Verglicht die Anzeige mit
    'LAEUFT', bleibt der Text roh („laeuft“), ohne Knöpfe und OHNE Nachladen —
    „0 von 1 erledigt“ bis zum Neuladen der Seite."""
    import sammelbestellung as sb
    import json
    stand = {"lauf": None}
    # Antwort am Netz statt einer ersetzten Funktion: Sie gilt auch, wenn die Seite zwischendurch neu lädt.
    pg = seite("/smime", breite=1280, vorher=lambda p: p.route("**/api/smime/sammel/lauf", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps({"ok": True, "lauf": stand["lauf"]}))))
    pg.wait_for_load_state("networkidle")

    def zeige(lauf):
        # In EINEM Schritt anzeigen und ablesen: Dazwischen kann eine andere Abfrage der Seite antworten. textContent, weil der
        # Bereich zugeklappt ist: innerText ist dort je nach Stand des Layouts leer.
        stand["lauf"] = lauf
        return pg.evaluate("""async () => {
          if (!document.getElementById('sammel-lauf')) {
            const d = document.createElement('div'); d.id = 'sammel-lauf'; d.className = 'sammel-lauf'; document.body.appendChild(d);
          }
          await sammelLaufPollen();
          const z = document.getElementById('sammel-lauf');
          return [z.textContent, z.dataset.zustand, _sammelTimer !== null && _sammelTimer !== undefined]; }""")

    text, zustand, timer = zeige({"status": sb.LAEUFT, "gesamt": 2, "aktuell": "b@x.example", "meldung": "",
                                  "erledigt": [{"email": "a@x.example", "ok": True, "phase": "waiting_challenge"}]})
    assert "Läuft" in text and "laeuft" not in text
    assert "1 von 2 aufgegeben" in text and "Wird bestellt: b@x.example" in text
    assert "Warte auf Challenge" in text
    assert "Abbrechen" in text and zustand == "LAEUFT" and timer

    pg.evaluate("() => { clearTimeout(_sammelTimer); _sammelTimer = null; }")
    text, zustand, timer = zeige({"status": sb.FERTIG, "gesamt": 1, "aktuell": "", "meldung": "1 von 1 bestellt.",
                                  "erledigt": [{"email": "a@x.example", "ok": True, "phase": "validating"}]})
    assert "Abgeschlossen" in text and zustand == "FERTIG"
    assert timer, "Bestellung noch unterwegs — die Anzeige muss weiter nachfragen"

    pg.evaluate("() => { clearTimeout(_sammelTimer); _sammelTimer = null; }")
    # Ausgestellt, ohne dass die Seite den Lauf vorher gesehen hat: kein Neuladen
    text, zustand, timer = zeige({"status": sb.FERTIG, "gesamt": 1, "aktuell": "", "meldung": "",
                                  "erledigt": [{"email": "neu@x.example", "ok": True, "phase": "ausgestellt"}]})
    assert "Zertifikat ausgestellt" in text and not timer
    assert "Seite wird aktualisiert" not in text

    pg.evaluate("() => { clearTimeout(_sammelTimer); _sammelTimer = null; }")
    text, zustand, timer = zeige({"status": sb.PAUSIERT, "gesamt": 2, "aktuell": "", "meldung": "Die Zahlung ist gescheitert.",
                                  "erledigt": []})
    assert "Angehalten" in text and "Fortsetzen" in text and zustand == "PAUSIERT"



def test_sammellauf_laedt_nach_ausstellung_neu(seite):
    """Sah die Seite eine Bestellung unterwegs und dann ausgestellt, lädt sie
    neu — sonst zeigen die Zeilen darunter weiter „kein Zertifikat“."""
    import sammelbestellung as sb
    pg = seite("/smime", breite=1280)
    pg.wait_for_load_state("networkidle")
    pg.evaluate("""() => {
      if (!document.getElementById('sammel-lauf')) {
        const d = document.createElement('div'); d.id = 'sammel-lauf'; document.body.appendChild(d);
      }
      const echt = getJSON;
      window.getJSON = async (url) => url.includes('/api/smime/sammel/lauf')
        ? {ok: true, lauf: window.__lauf} : echt(url);
      window.__markiert = true;
    }""")
    unterwegs = {"status": sb.FERTIG, "gesamt": 1, "aktuell": "", "meldung": "",
                 "erledigt": [{"email": "a@x.example", "ok": True, "phase": "validating"}]}
    pg.evaluate("l => { window.__lauf = l; return sammelLaufPollen(); }", unterwegs)
    pg.evaluate("() => { clearTimeout(_sammelTimer); }")
    fertig = {**unterwegs, "erledigt": [{"email": "a@x.example", "ok": True, "phase": "ausgestellt"}]}
    with pg.expect_navigation(timeout=5000):
        pg.evaluate("l => { window.__lauf = l; return sammelLaufPollen(); }", fertig)
    assert pg.evaluate("() => window.__markiert") is None, "Seite wurde neu geladen"


def test_zeile_laedt_nach_erfolgreicher_ausstellung_neu(seite):
    """Nach Erfolg räumt das Gateway die Bestellung ab (active:false). Die Zeile
    muss dann neu laden, sonst zeigt sie weiter den alten Stand."""
    pg = seite("/smime", breite=1280)
    pg.wait_for_load_state("networkidle")
    pg.evaluate("""() => {
      window.__antworten = [{active: true, status: 'validating'}, {active: false}];
      window._fetchAcmeStatus = async () => window.__antworten.shift() || {active: false};
      window.__markiert = true;
    }""")
    with pg.expect_navigation(timeout=9000):
        pg.evaluate("() => _startAcmePolling('zeile@x.example')")
    assert pg.evaluate("() => window.__markiert") is None


def test_zeile_ohne_laufende_bestellung_laedt_nicht_neu(seite):
    pg = seite("/smime", breite=1280)
    pg.wait_for_load_state("networkidle")
    pg.evaluate("""() => { window._fetchAcmeStatus = async () => ({active: false});
                          window.__markiert = true; _startAcmePolling('ruhig@x.example'); }""")
    pg.wait_for_timeout(1500)
    assert pg.evaluate("() => window.__markiert") is True, "keine Ladeschleife"


@pytest.mark.parametrize("modus", ["graph", "graph_plus"])
def test_assistent_relay_auch_ausserhalb_von_smtp_waehlbar(seite, modus):
    """Die Seite „SMTP-Relay“ trägt auch die Einlieferung mit Login auf 587
    (Sende-Identitäten), die in JEDEM Modus läuft. Ihr Menüpunkt hängt an
    SMTP_RELAY_ENABLED. Der Assistent darf den Haken ausserhalb des Modus smtp
    nicht sperren und als false schreiben — in Azure gäbe es sonst keinen Weg
    für Geräte. Deshalb: wählbar, mit Hinweis, und er wird gespeichert."""
    import json
    pg = seite("/setup#step-mode", breite=1100)
    gesendet = []

    def abfangen(r):
        if r.request.method == "POST":
            gesendet.append(json.loads(r.request.post_data))
            r.fulfill(status=200, content_type="application/json", body='{"ok": false, "error": "Test"}')
        else:
            r.continue_()
    pg.route("**/settings", abfangen)
    pg.check(f'input[name="reinject-mode-wizard"][value="{modus}"]', force=True)
    pg.evaluate("updateModeSelection()")
    assert pg.is_enabled("#relay-enabled-wizard")
    assert pg.is_visible("#relay-nur-smtp")
    assert "587" in pg.text_content("#relay-nur-smtp")
    pg.check("#relay-enabled-wizard", force=True)
    pg.evaluate("saveModeSelection()")
    pg.wait_for_timeout(500)
    assert gesendet and gesendet[-1]["SMTP_RELAY_ENABLED"] is True, gesendet
    pg.context.close()


@pytest.mark.parametrize("breite", [393, 320])
def test_waechterzeile_quetscht_den_namen_nicht(browser, server, monkeypatch, breite):
    """Bypass-Wächter auf dem Handy: Drei Knöpfe per nowrap neben dem Text
    liessen dem Namen wenige Zeichen — er stünde Wort für Wort untereinander.
    Deshalb rutschen die Knöpfe darunter; der Textblock behält eine brauchbare
    Breite."""
    import json
    import sso
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    daten = {"ok": True, "enabled": True, "code_stand": "neu", "rule_state": "an",
             "watchers": [{"id": "w1", "kind": "azure", "name": "Azure – rg-waechter/waechter-funktion2",
                           "last_seen": None, "azure": {"app_name": "waechter-funktion2",
                                                        "code_stand": "alt", "resource_group": "rg-waechter",
                                                        "location": "westeurope", "grants_done": True}}]}
    ctx = browser.new_context(viewport={"width": breite, "height": 850})
    ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks, "domain": "127.0.0.1", "path": "/"}])
    ctx.route("**/api/watchdog/status*",
              lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(daten)))
    pg = ctx.new_page()
    pg.goto(f"{server}/settings/betrieb", wait_until="domcontentloaded")
    pg.evaluate("() => window.loadWatchdogStatus && window.loadWatchdogStatus()")
    pg.wait_for_function("() => document.querySelector('#wd-liste strong')")
    masse = pg.evaluate("""() => {
        const s = document.querySelector('#wd-liste strong');
        const block = s.parentElement;
        const knopf = [...document.querySelectorAll('#wd-liste button')].find(b => b.textContent.includes('Code aktualisieren'));
        return {block: block.getBoundingClientRect().width,
                liste: document.getElementById('wd-liste').getBoundingClientRect().width,
                knopf: !!knopf};
    }""")
    ctx.close()
    assert masse["knopf"], "Testaufbau: der Knopf „Code aktualisieren“ fehlt"
    assert masse["block"] >= 0.8 * masse["liste"], (
        f"Textblock nur {masse['block']:.0f} px von {masse['liste']:.0f} px — die Knöpfe quetschen den Namen")


def test_code_aktualisieren_ohne_azure_login_bietet_die_anmeldung_an(browser, server, monkeypatch):
    """Fehlt die Azure-Anmeldung, erscheint am Wächter ein Knopf (ein Verweis
    auf „Wächter hinzufügen → Azure-Zugriff holen“ führte ins Leere, weil es den
    Knopf dort erst nach Wahl von „Azure Function“ gibt), und nach der Anmeldung
    läuft „Code aktualisieren“ von selbst weiter."""
    import json
    import sso
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    daten = {"ok": True, "enabled": True, "code_stand": "neu", "rule_state": "an",
             "watchers": [{"id": "w1", "kind": "azure", "name": "Azure – rg/wd",
                           "last_seen": None, "azure": {"app_name": "wd", "code_stand": "alt",
                                                        "resource_group": "rg", "grants_done": True}}]}
    aufrufe = []

    def _code(route):
        aufrufe.append(1)
        if len(aufrufe) == 1:
            route.fulfill(status=400, content_type="application/json",
                          body=json.dumps({"ok": False, "detail": "Kein Azure-Zugriff — erst per Azure-Login."}))
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks, "domain": "127.0.0.1", "path": "/"}])
    ctx.route("**/api/watchdog/status*",
              lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(daten)))
    ctx.route("**/api/watchdog/code-aktualisieren", _code)
    pg = ctx.new_page()
    meldungen = []
    pg.on("dialog", lambda d: (meldungen.append(d.message), d.accept()))
    pg.goto(f"{server}/settings/betrieb", wait_until="domcontentloaded")
    pg.evaluate("() => window.loadWatchdogStatus && window.loadWatchdogStatus()")
    pg.wait_for_function("() => [...document.querySelectorAll('#wd-liste button')].some(b => b.textContent.includes('Code aktualisieren'))")
    pg.evaluate("() => [...document.querySelectorAll('#wd-liste button')].find(b => b.textContent.includes('Code aktualisieren')).click()")
    pg.wait_for_function("() => !document.getElementById('wd-arm-nachholen').hidden")
    knopf_sichtbar = pg.is_visible("#wd-arm-nachholen button")
    # Rückmeldung des Anmeldefensters nachspielen → Aktion läuft weiter.
    pg.evaluate("() => window.postMessage({type: 'arm-auth-done'}, location.origin)")
    pg.wait_for_function("() => document.getElementById('wd-arm-nachholen').hidden")
    pg.wait_for_timeout(300)
    ctx.close()
    assert knopf_sichtbar
    assert not any("Wächter hinzufügen" in m for m in meldungen), meldungen
    assert len(aufrufe) == 2, "nach der Anmeldung lief „Code aktualisieren“ nicht erneut"


# ── Mail-Routing: Port 25 wird vor „Selbst per MX“ gemessen ──────────────────

@pytest.mark.parametrize("modus,port25_offen,antwort,gespeichert,getestet", [
    ("mx", False, "ablehnen", False, True),    # gesperrt + Nein → nichts gespeichert
    ("mx", False, "annehmen", True, True),     # gesperrt + Ja   → bewusst gespeichert
    ("mx", True, None, True, True),            # offen           → ohne Rückfrage
    ("smarthost", False, None, True, False),   # Smarthost braucht Port 25 nicht
])
def test_selbst_zustellen_prueft_port25_vor_dem_speichern(browser, server, monkeypatch, modus,
                                                          port25_offen, antwort, gespeichert,
                                                          getestet):
    """In Azure, AWS und vielen Netzen ist Port 25 ausgehend gesperrt. Wer
    „Selbst per MX zustellen“ speichert, bekommt vorher den echten Test; ist der
    Port zu, fragt die Seite nach, und ein Nein speichert nichts."""
    import json
    import sso
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    aufrufe = {"port25": 0, "speichern": 0}
    dialoge = []

    def _port25(route):
        aufrufe["port25"] += 1
        body = ({"ok": True, "host": "mx.example.net", "antwort": "220 bereit"} if port25_offen
                else {"ok": False, "error": "Zeitüberschreitung"})
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    def _speichern(route):
        aufrufe["speichern"] += 1
        route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))

    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks, "domain": "127.0.0.1", "path": "/"}])
    ctx.route("**/api/direkt/port25-test*", _port25)
    ctx.route("**/api/direkt/einstellungen*", _speichern)
    pg = ctx.new_page()

    def _dialog(d):
        dialoge.append(d.message)
        d.accept() if antwort == "annehmen" else d.dismiss()
    pg.on("dialog", _dialog)
    try:
        pg.goto(f"{server}/settings/routing", wait_until="domcontentloaded")
        pg.wait_for_timeout(600)
        pg.evaluate("""m => { document.getElementById('direkt-aktiv').checked = true;
                              document.getElementById('direkt-modus').value = m;
                              direktModusZeigen(); }""", modus)
        pg.evaluate("() => direktSpeichern(document.querySelector('[onclick^=\"direktSpeichern\"]'))")
        pg.wait_for_timeout(800)
    finally:
        ctx.close()
    assert aufrufe["port25"] == (1 if getestet else 0), aufrufe
    assert aufrufe["speichern"] == (1 if gespeichert else 0), (aufrufe, dialoge)
    if getestet and not port25_offen:
        assert dialoge and "Port 25 ausgehend ist von hier gesperrt" in dialoge[0], dialoge
    else:
        assert not dialoge, dialoge


# ── DKIM: Wechsel in zwei Schritten ───────────────────────────────────────────

def test_dkim_wechsel_zeigt_bereitliegenden_schluessel_und_ablehnung_am_ort(browser, server,
                                                                          monkeypatch):
    """Liegt ein neuer Schlüssel bereit, zeigt die Zeile seinen Eintrag, „Jetzt
    umstellen“ und „Verwerfen“, aber kein zweites „Neuer Schlüssel“. Lehnt das
    Gateway das Umstellen ab (Eintrag nicht im DNS), steht der Grund in der Zeile."""
    import json
    import sso
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    fehler = []
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks, "domain": "127.0.0.1", "path": "/"}])
    ctx.route("**/api/direkt/dkim/umstellen*", lambda r: r.fulfill(
        status=409, content_type="application/json",
        body=json.dumps({"ok": False, "error": "Der Eintrag gw20261206._domainkey.firma.at "
                                                "ist noch nicht zu finden"})))
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: fehler.append(str(e)))
    try:
        pg.goto(f"{server}/settings/routing#dkim", wait_until="domcontentloaded")
        pg.wait_for_load_state("networkidle")               # sonst überschreibt das eigene Laden der Seite die Testzeilen
        pg.evaluate("""() => zeichneDkim([
          {domain: 'firma.at', selektor: 'gw202612', name: 'gw202612._domainkey.firma.at',
           wert: 'v=DKIM1; k=rsa; p=ALT',
           wechsel: {domain: 'firma.at', selektor: 'gw20261206', seit: '06.12.2026 03:00 UTC',
                     name: 'gw20261206._domainkey.firma.at', wert: 'v=DKIM1; k=rsa; p=NEU'}},
          {domain: 'example.com', selektor: 'gw20261201', name: 'gw20261201._domainkey.example.com',
           wert: 'v=DKIM1; k=rsa; p=X',
           alt: {selektor: 'gw202611', name: 'gw202611._domainkey.example.com', loeschen_ab: '08.12.2026'}}])""")
        zeilen = pg.locator("#dkim-body tr")
        erste, zweite = zeilen.nth(0), zeilen.nth(1)
        assert "gw20261206._domainkey.firma.at" in erste.inner_text()
        assert erste.get_by_role("button", name="Jetzt umstellen").count() == 1
        assert erste.get_by_role("button", name="Verwerfen").count() == 1
        assert erste.get_by_role("button", name="Neuer Schlüssel").count() == 0
        assert zweite.get_by_role("button", name="Neuer Schlüssel").count() == 1
        assert "frühestens am 08.12.2026" in zweite.inner_text()
        erste.get_by_role("button", name="Jetzt umstellen").click()
        pg.wait_for_timeout(500)
        ort = pg.locator('[id="dkim-wechsel-firma.at"]')
        assert "noch nicht zu finden" in ort.inner_text()
    finally:
        ctx.close()
    assert not fehler, fehler


# ── Webmail im Notbetrieb: verschiebbare Spalten, einzeilige breite Liste ────

def _notfall_seite(browser, server, monkeypatch, breite, speicher=None, zusatz=None):
    """Webmail mit nachgespielter API: angemeldet, ein Postfach, zwei Mails."""
    import json as _json
    import notbetrieb

    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    antworten = {
        "ich": {"ok": True, "benutzer": "max@firma.at", "senden": False,
                "zugriff": [{"postfach": "max@firma.at", "eigen": True}]},
        "ordner": {"ok": True, "ordner": [{"id": "e", "wk": "inbox", "name": "Posteingang",
                                           "anzahl": 2, "ungelesen": 1}]},
        "liste": {"ok": True, "gesamt": 2, "je_seite": 50, "mails": [
            {"graph_id": "m1", "von": "Erika Musterfrau", "betreff": "Angebot", "empfangen":
             "2026-11-16T09:00:00Z", "gelesen": False, "vorschau": "Hallo Max, anbei das Angebot"},
            {"graph_id": "m2", "von": "Hans Beispiel", "betreff": "Termin", "empfangen":
             "2026-11-16T08:00:00Z", "gelesen": True, "vorschau": "Passt Donnerstag?",
             "an": "Vertrieb <vertrieb@firma.at>"}]},
        "mail": {"ok": True, "betreff": "Termin", "von": [{"name": "Hans Beispiel", "adresse": "hans@firma.at"}],
                 "an": [{"name": "Vertrieb", "adresse": "vertrieb@firma.at"}], "cc": [], "anhaenge": [],
                 "datum": "2026-11-16T08:00:00Z", "html": False, "text": "Passt Donnerstag?"},
    } | (zusatz or {})
    gesendet = []
    ctx = browser.new_context(viewport={"width": breite, "height": 900})
    if speicher:
        ctx.add_init_script("localStorage.setItem('nf-spalten', %s)" % _json.dumps(_json.dumps(speicher)))

    def api(route):
        teil = route.request.url.split("/notfall/api/")[1].split("?")[0]
        if route.request.method == "POST":
            gesendet.append((teil, route.request.post_data_json))
        route.fulfill(status=200, content_type="application/json",
                      body=_json.dumps(antworten.get(teil, {"ok": True})))

    ctx.route("**/notfall/api/**", api)
    pg = ctx.new_page()
    pg.goto(f"{server}/notfall", wait_until="domcontentloaded", timeout=30000)
    pg.wait_for_selector("#liste .eintrag", timeout=10000)
    pg.gesendet = gesendet
    return pg


def _hoehe(pg, sel):
    return pg.eval_on_selector(sel, "e => e.getBoundingClientRect().height")


def test_notfall_liste_wird_einzeilig_wenn_breit_gezogen(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1600)
    zweizeilig = _hoehe(pg, "#liste .eintrag")
    assert pg.eval_on_selector("#listenspalte", "e => e.offsetWidth") == 360

    # Trenner zwischen Liste und Lesebereich mit der Maus nach rechts ziehen.
    box = pg.locator('.trenner[data-spalte="liste"]').bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + 200
    pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 500, y, steps=5); pg.mouse.up()

    assert pg.eval_on_selector("#listenspalte", "e => e.offsetWidth") > 800
    einzeilig = _hoehe(pg, "#liste .eintrag")
    assert einzeilig < zweizeilig * 0.6, (zweizeilig, einzeilig)
    # Von, Betreff und Datum stehen auf einer Höhe.
    oben = [pg.eval_on_selector(f"#liste .eintrag {s}", "e => Math.round(e.getBoundingClientRect().top)")
            for s in (".von", ".betreff", ".datum")]
    assert max(oben) - min(oben) <= 4, oben
    # Gemerkt: neu laden behält die Breite.
    gemerkt = pg.evaluate("JSON.parse(localStorage.getItem('nf-spalten')).liste")
    assert gemerkt > 800
    pg.context.close()


def test_notfall_spalten_lassen_dem_lesebereich_platz(browser, server, monkeypatch):
    # Gemerkte Breite aus einem großen Bildschirm, jetzt am kleinen Notebook.
    pg = _notfall_seite(browser, server, monkeypatch, 1100, speicher={"ordner": 240, "liste": 2000})
    assert pg.eval_on_selector("#lesen", "e => e.offsetWidth") >= 320
    # Pfeiltaste verkleinert, Doppelklick setzt zurück.
    t = pg.locator('.trenner[data-spalte="liste"]')
    vorher = pg.eval_on_selector("#listenspalte", "e => e.offsetWidth")
    t.focus(); pg.keyboard.press("ArrowLeft")
    assert pg.eval_on_selector("#listenspalte", "e => e.offsetWidth") == vorher - 20
    t.dblclick()
    assert pg.eval_on_selector("#listenspalte", "e => e.offsetWidth") == 360
    pg.context.close()


def test_notfall_mobil_ohne_trenner_und_zweizeilig(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 393, speicher={"liste": 900})
    assert pg.eval_on_selector('.trenner[data-spalte="liste"]', "e => getComputedStyle(e).display") == "none"
    assert pg.evaluate("document.documentElement.scrollWidth") <= 393
    kopf = pg.eval_on_selector("#liste .eintrag .von", "e => Math.round(e.getBoundingClientRect().top)")
    betreff = pg.eval_on_selector("#liste .eintrag .betreff", "e => Math.round(e.getBoundingClientRect().top)")
    assert betreff > kopf   # Betreff unter dem Absender, nicht daneben
    pg.context.close()


def test_notfall_suche_beim_tippen_und_markiert(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1300)
    anfragen = []
    pg.on("request", lambda r: anfragen.append(r.url) if "/notfall/api/liste" in r.url and "suche=" in r.url
          and "suche=&" not in r.url else None)
    pg.fill("#suche", "")
    pg.type("#suche", "an", delay=30)           # zwei Zeichen: noch keine Suche
    pg.wait_for_timeout(700)
    assert anfragen == []
    pg.type("#suche", "gebot", delay=30)        # zügig weitergetippt: EINE Suche nach der Pause
    pg.wait_for_timeout(900)
    assert len(anfragen) == 1 and "suche=angebot" in anfragen[0], anfragen
    # Markiert, in der Schreibung der Mail, und nur das Wort.
    assert pg.eval_on_selector("#liste .eintrag .betreff mark", "e => e.textContent") == "Angebot"
    assert pg.eval_on_selector("#liste .eintrag .vorschau mark", "e => e.textContent") == "Angebot"
    farbe = pg.eval_on_selector("#liste mark", "e => getComputedStyle(e).backgroundColor")
    assert farbe == "rgb(253, 230, 138)", farbe
    pg.context.close()


def test_notfall_suche_markiert_absender_und_empfaenger(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1300)
    # Treffer nur beim Empfänger: Die Liste zeigt dafür eine An-Zeile, markiert.
    pg.fill("#suche", "vertrieb"); pg.press("#suche", "Enter")
    pg.wait_for_timeout(500)
    assert pg.eval_on_selector('#liste .eintrag[data-id="m2"] .an mark', "e => e.textContent") == "Vertrieb"
    assert pg.locator('#liste .eintrag[data-id="m1"] .an').count() == 0     # kein Fund im An: keine Zeile
    # Geöffnete Mail: An-Feld markiert.
    pg.click('#liste .eintrag[data-id="m2"]')
    pg.wait_for_selector("#lesen-betreff")
    assert "vertrieb" in pg.inner_html("#lesen .kopfbereich").lower().split("<mark>")[1].split("</mark>")[0]
    # Absender: in Liste und Kopf der Mail.
    pg.fill("#suche", "hans"); pg.press("#suche", "Enter")
    pg.wait_for_timeout(500)
    assert pg.eval_on_selector('#liste .eintrag[data-id="m2"] .von mark', "e => e.textContent") == "Hans"
    pg.click('#liste .eintrag[data-id="m2"]')
    pg.wait_for_timeout(300)
    marken = pg.eval_on_selector_all("#lesen .kopfbereich mark", "es => es.map(e => e.textContent)")
    assert "Hans" in marken and "hans" in marken, marken      # Name und Adresse
    pg.context.close()


def test_notfall_antwort_zeigt_zitat_statt_textzitat(browser, server, monkeypatch):
    """Das Original steht nicht mehr als „> “-Text im Feld; es ist eingeklappt
    darunter zu sehen, und beim Senden geht der Bezug samt Postfach mit."""
    zusatz = {
        "ich": {"ok": True, "benutzer": "max@firma.at", "senden": True, "sendeweg": "notfall",
                "zugriff": [{"postfach": "max@firma.at", "eigen": True}],
                "absender": [{"postfach": "max@firma.at", "recht": "eigen"}]},
        "vorlage": {"ok": True, "an": "hans@firma.at", "cc": "", "betreff": "AW: Termin", "text": "",
                    "zitat": {"kopf": [{"feld": "Von", "wert": "Hans Beispiel <hans@firma.at>"},
                                       {"feld": "Betreff", "wert": "Termin"}],
                              "html": False, "text": "Passt Donnerstag?"}},
        "senden": {"ok": True, "ueber": "notfall"},
    }
    pg = _notfall_seite(browser, server, monkeypatch, 393, zusatz=zusatz)
    pg.click('#liste .eintrag[data-id="m2"]')
    pg.wait_for_selector("#lesen-betreff")
    pg.evaluate("verfassen('antwort')")
    pg.wait_for_selector("#verfassen .zitat")
    assert pg.input_value("#vf-text") == ""
    assert "unten angefügt" in pg.inner_text("#verfassen .zitat summary")
    pg.click("#verfassen .zitat summary")
    assert pg.inner_text("#verfassen .zitat pre") == "Passt Donnerstag?"
    assert "Hans Beispiel <hans@firma.at>" in pg.inner_text("#verfassen .zitat .kopf")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 393
    pg.fill("#vf-text", "Ja, passt.")
    pg.click("#vf-senden")
    pg.wait_for_selector("#lesen .ok")
    teil, rumpf = next(x for x in pg.gesendet if x[0] == "senden")
    assert (rumpf["bezug"], rumpf["art"], rumpf["bezug_postfach"]) == ("m2", "antwort", "max@firma.at")
    pg.context.close()


# ── Webmail-Layout: Befehlsleiste, Gruppen, Initialen ───────────────────────

_SENDER = {"ich": {"ok": True, "benutzer": "max@firma.at", "senden": True, "sendeweg": "notfall",
                   "zugriff": [{"postfach": "max@firma.at", "eigen": True}],
                   "absender": [{"postfach": "max@firma.at", "recht": "eigen"}]}}


def test_notfall_befehlsleiste_loescht_nur_die_geoeffnete_mail(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1300, zusatz=_SENDER)
    assert _sichtbar(pg, "#befehle")
    # Ohne geöffnete Mail gibt es nichts zu löschen oder zu verschieben.
    assert pg.is_disabled("#b-loeschen") and pg.is_disabled("#b-verschieben")
    pg.click('#liste .eintrag[data-id="m2"]')
    pg.wait_for_selector("#lesen .mailansicht")
    assert not pg.is_disabled("#b-loeschen") and not pg.is_disabled("#b-verschieben")
    # Die Antwort-Symbole sitzen am Absender der Mail.
    assert pg.locator('#lesen .symbole button[title="Antworten"]').count() == 1
    pg.click("#b-loeschen")
    pg.wait_for_function("() => !document.querySelector('#lesen .mailansicht')")
    teil, rumpf = next(x for x in pg.gesendet if x[0] == "verschieben")
    assert (rumpf["id"], rumpf["ziel"]) == ("m2", "deleteditems")
    # Mail weg: wieder gesperrt.
    pg.wait_for_function("() => document.getElementById('b-loeschen').disabled")
    pg.context.close()


def test_notfall_ohne_senderecht_keine_befehlsleiste(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1300)
    assert not _sichtbar(pg, "#befehle")
    pg.context.close()


def test_notfall_liste_gruppen_initialen_und_ordnerzahl(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1300)
    # Vor der ersten Mail steht ihre Datumsgruppe.
    assert pg.evaluate("document.querySelector('#liste').firstElementChild.className") == "gruppe"
    assert pg.inner_text('#liste .eintrag[data-id="m1"] .avatar') == "EM"
    assert pg.inner_text('#liste .eintrag[data-id="m2"] .avatar') == "HB"
    gruppen = pg.evaluate("""() => { const t = n => new Date(Date.now() - n * 864e5).toISOString();
        return [datumGruppe(t(0)), datumGruppe(t(1)), datumGruppe(t(60))]; }""")
    assert gruppen[:2] == ["Heute", "Gestern"] and gruppen[2] not in ("Heute", "Gestern", "Diese Woche", "Letzte Woche")
    initialen = pg.evaluate("""() => ['Mustermann, Max', 'max.mustermann@firma.at', '"Erika Musterfrau" <e@x.example>']
        .map(n => avatar(n).match(/>([^<]*)</)[1])""")
    assert initialen == ["MM", "MM", "EM"], initialen
    # Gleicher Name, gleiche Farbe — die Farbe kommt als Attribut, nie als Stil.
    farben = pg.evaluate("() => [avatar('Hans Beispiel'), avatar('Hans Beispiel')].map(h => h.match(/data-farbe=\"(\\d)\"/)[1])")
    assert farben[0] == farben[1]
    assert "style" not in pg.evaluate("avatar('Hans Beispiel')")
    # Ordner zeigen sichtbar nur die ungelesenen (1 von 2), die Gesamtzahl im Tooltip.
    assert pg.inner_text('#ordner .eintrag[data-id="e"] .zahl') == "1"
    assert "1 ungelesen von 2" in pg.get_attribute('#ordner .eintrag[data-id="e"]', "title")
    pg.context.close()


def test_notfall_termine_ohne_leere_kreisspalte(browser, server, monkeypatch):
    """Kalender und Entwürfe haben keinen Absender — ihre Zeilen dürfen die
    Spalte für die Initialen nicht freilassen."""
    zusatz = {"kalender": {"ok": True, "termine": [
        {"betreff": "Jour fixe", "beginn": "2026-11-16T09:00:00Z", "ende": "2026-11-16T10:00:00Z",
         "ort": "Raum 1", "teilnehmer": [], "ganztag": False}]},
        "kontakte": {"ok": True, "kontakte": [{"name": "Erika Musterfrau", "mails": ["erika@firma.at"],
                                               "telefon": [], "firma": ""}]}}
    pg = _notfall_seite(browser, server, monkeypatch, 1300, zusatz=zusatz)
    links = pg.eval_on_selector("#liste", "e => e.getBoundingClientRect().left")
    pg.evaluate("ordnerWaehlen('__kalender')")
    pg.wait_for_selector("#liste .eintrag .betreff")
    abstand = pg.eval_on_selector("#liste .eintrag .betreff", "e => e.getBoundingClientRect().left") - links
    assert abstand < 30, abstand
    assert pg.inner_text("#listentitel") == "Kalender"
    pg.evaluate("ordnerWaehlen('__kontakte')")
    pg.wait_for_selector("#liste .eintrag .avatar")
    assert pg.inner_text("#liste .eintrag .avatar") == "EM"
    pg.context.close()


_VERFASSEN = _SENDER | {
    "vorlage": {"ok": True, "an": "hans@firma.at", "cc": "", "bcc": "", "betreff": "AW: Termin", "text": "",
                "zitat": None},
    "vorschau": {"ok": True, "zustand": "angehaengt", "smime": True, "ohne_empfaenger": False, "meldung": "",
                 "url": "/notfall/vorschau?k=probe"}}


def test_notfall_befehlsleiste_antworten_und_ungelesen(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1300, zusatz=_VERFASSEN)
    for k in ("#b-antworten", "#b-allen", "#b-weiterleiten", "#b-gelesen"):
        assert pg.is_disabled(k), k
    pg.click('#liste .eintrag[data-id="m1"]')
    pg.wait_for_selector("#lesen .mailansicht")
    assert not pg.is_disabled("#b-antworten") and pg.inner_text("#b-gelesen") == "Als ungelesen markieren"
    pg.click("#b-gelesen")
    pg.wait_for_function("() => document.querySelector('#b-gelesen').innerText === 'Als gelesen markieren'")
    assert pg.get_attribute('#liste .eintrag[data-id="m1"]', "data-ungelesen") == "1"
    pg.click("#b-gelesen")
    pg.wait_for_function("() => document.querySelector('#b-gelesen').innerText === 'Als ungelesen markieren'")
    assert [(r["id"], r["gelesen"]) for t, r in pg.gesendet if t == "gelesen"] == [("m1", False), ("m1", True)]
    # Antworten aus der Leiste: Formular mit Vorschau dessen, was angehängt wird.
    pg.click("#b-antworten")
    pg.wait_for_function("() => (document.getElementById('vf-sig-titel') || {textContent: ''}).textContent.startsWith('Diese')")
    assert pg.inner_text("#vf-sig-titel") == "Diese Signatur, Banner und Disclaimer werden angehängt · S/MIME-signiert"
    assert pg.get_attribute("#vf-sig iframe", "src") == "/notfall/vorschau?k=probe"
    assert pg.get_attribute("#vf-sig iframe", "sandbox") == "allow-popups allow-popups-to-escape-sandbox"
    erste = [r for t, r in pg.gesendet if t == "vorschau"]
    assert erste[0]["art"] == "antwort" and erste[0]["bezug"] == "m1"
    # Text tippen rechnet nicht neu, Empfänger ändern schon.
    pg.fill("#vf-text", "Danke!")
    pg.wait_for_timeout(1400)
    assert len([1 for t, _ in pg.gesendet if t == "vorschau"]) == 1
    pg.fill("#vf-cc", "erika@firma.at")
    pg.wait_for_timeout(1400)
    zweite = [r for t, r in pg.gesendet if t == "vorschau"]
    assert len(zweite) == 2 and zweite[1]["cc"] == "erika@firma.at"
    pg.context.close()


def test_notfall_befehlsleiste_passt_aufs_handy(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 393, zusatz=_VERFASSEN)
    pg.click('#liste .eintrag[data-id="m2"]')
    pg.wait_for_selector("#lesen .mailansicht")
    assert _sichtbar(pg, "#b-gelesen") and _sichtbar(pg, "#b-antworten")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 393
    pg.context.close()


def test_notfall_listenspalten_ziehbar_und_vorschautext(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1600, speicher={"liste": 1000},
                        zusatz=_SENDER | {"kalender": {"ok": True, "termine": []}})
    assert _sichtbar(pg, "#spaltenkopf")
    links = lambda sel: pg.eval_on_selector(sel, "e => Math.round(e.getBoundingClientRect().left)")
    breite = lambda sel: pg.eval_on_selector(sel, "e => Math.round(e.getBoundingClientRect().width)")
    # Kopfzeile und Mails teilen das Gitter: Spalten stehen bündig.
    assert abs(links("#spaltenkopf .sk:nth-child(3)") - links('#liste .eintrag[data-id="m1"] .betreff')) <= 1
    assert breite("#spaltenkopf .sk:nth-child(2)") == 170
    griff = pg.locator('.griff[data-s="von"]').bounding_box()
    x, y = griff["x"] + griff["width"] / 2, griff["y"] + griff["height"] / 2
    pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 80, y, steps=4); pg.mouse.up()
    assert 245 <= breite("#spaltenkopf .sk:nth-child(2)") <= 262     # Griff sitzt mitten im Spaltenabstand
    assert abs(breite('#liste .eintrag[data-id="m1"] .von') - breite("#spaltenkopf .sk:nth-child(2)")) <= 1
    assert abs(links("#spaltenkopf .sk:nth-child(3)") - links('#liste .eintrag[data-id="m1"] .betreff')) <= 1
    assert "von" in pg.evaluate("localStorage.getItem('nf-listenspalten')")
    pg.dblclick('.griff[data-s="von"]')
    assert breite("#spaltenkopf .sk:nth-child(2)") == 170
    # Vorschautext aus: weg, und gemerkt.
    assert _sichtbar(pg, '#liste .eintrag[data-id="m1"] .vorschau')
    pg.click("label:has(#f-vorschautext)")
    assert not _sichtbar(pg, '#liste .eintrag[data-id="m1"] .vorschau')
    assert pg.evaluate("localStorage.getItem('nf-vorschautext')") == "0"
    # Kalender & Co. haben keine Von/Betreff-Spalten.
    pg.evaluate("ordnerWaehlen('__kalender')")
    assert not _sichtbar(pg, "#spaltenkopf")
    pg.context.close()


def test_notfall_schmale_liste_ohne_spaltenkopf(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1100)
    assert not _sichtbar(pg, "#spaltenkopf")
    pg.context.close()


# ── Notbetrieb-Seite: Lage, Abläufe, Geräte ─────────────────────────────────

def test_notbetrieb_lage_knopf_und_vollstaendige_ablaeufe(seite, monkeypatch):
    """Der Notfall ist ein Knopf mit Rückfrage, kein Kästchen wie jedes andere;
    die Abläufe stehen nummeriert und vollständig da (nicht nach zwei Zeilen
    gekürzt); „Auch senden“ ist ohne „für alle lesbar“ gesperrt; die Geräte
    sind zugeklappt, ein Anker öffnet seinen Abschnitt."""
    import notbetrieb
    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    pg = seite("/notbetrieb#ernstfall", breite=1280)
    assert pg.get_attribute("#nb-lage", "data-lage") == "normal"
    assert pg.inner_text("#nb-ausrufen-btn").strip() == "Notfall ausrufen …"
    gespeichert = []
    pg.route("**/settings", lambda r: (gespeichert.append(r.request.post_data_json),
                                       r.fulfill(status=200, content_type="application/json", body='{"ok": true}')))
    pg.evaluate("window.location.reload = () => {}")
    # location.reload lässt sich in Chromium nicht überschreiben: Die Seite lädt nach dem Speichern neu.
    # Auf das Neuladen selbst warten — der Knopf ist schon VOR dem Neuladen wieder bedienbar, und eine
    # Abfrage mitten in der Navigation sähe eine leere Seite (0 Schritte).
    with pg.expect_navigation():
        pg.click("#nb-ausrufen-btn")                           # Rückfrage: die Fixture bestätigt
    pg.wait_for_function("() => { const b = document.getElementById('nb-ausrufen-btn');"
                         " return !!b && b.disabled === false; }")
    pg.locator(".nb-schritte li").first.wait_for()
    assert gespeichert and gespeichert[-1].get("NOTBETRIEB_AUSGERUFEN") is True, gespeichert
    schritte = pg.locator(".nb-schritte li")
    assert schritte.count() == 8
    assert pg.locator(".nb-ablauf .hint-toggle").count() == 0
    assert "Zurückspielen" in schritte.nth(7).inner_text()
    assert pg.is_disabled("#nb-senden-alle") != pg.is_checked("#nb-lesen-alle")
    for k in ("nb-geraete-windows", "nb-teams-app", "nb-geraete-handys"):
        assert pg.get_attribute(f"#{k}", "open") is None, k
    pg.evaluate("location.hash = '#nb-teams-app'")
    pg.wait_for_function("() => document.getElementById('nb-teams-app').open")
    pg.context.close()


def test_notbetrieb_stand_als_uebersicht_bleibt_nach_dem_abgleich(seite, monkeypatch):
    """Der Stand der Kopie steht als Übersicht Bezeichnung │ Wert, Fehler über 0
    gelb. Und: Nach „Jetzt abgleichen“ bleibt die Zeile stehen — sie dient nicht
    als Fortschrittsanzeige, die am Ende versteckt und geleert würde."""
    import json as _json
    import notbetrieb
    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    status = {"ok": True, "mails": 143, "postfaecher_im_schatten": 4, "lokal_offen": 0, "profile": 36,
              "profile_stand": "2026-11-17T20:35:44Z",
              "letzter_lauf": {"ts": "2026-11-17T21:12:37Z", "neu": 0, "entfernt": 0, "abgelaufen": 0,
                               "fehler": 2, "postfaecher_fehler": 0, "postfaecher": 21},
              "eingang": {"angenommen": 5, "unbekannt": 1}}

    def api(route):
        teil = route.request.url.split("/api/notbetrieb/")[1].split("?")[0]
        antwort = {"status": status, "abgleich": {"ok": True, "neu": 0, "entfernt": 0}}.get(teil, {"ok": True, "items": []})
        route.fulfill(status=200, content_type="application/json", body=_json.dumps(antwort))
    pg = seite("/notbetrieb", breite=1280)
    pg.context.route("**/api/notbetrieb/**", api)
    pg.reload(wait_until="domcontentloaded")
    pg.wait_for_function("() => document.querySelectorAll('#nb-stand dt').length === 3")
    zeilen = pg.eval_on_selector_all("#nb-stand dt", "e => e.map(x => x.innerText)")
    assert zeilen == ["Kopie", "Profile für Signaturen", "Letzter Abgleich"], zeilen
    assert pg.inner_text("#nb-stand dd:nth-of-type(1)") == "143 Mails aus 4 Postfächern"
    fehler = pg.locator('#nb-stand [data-zustand="warnung"]')
    assert fehler.count() == 1 and fehler.inner_text() == "2 Fehler"
    assert "21 Postfächer" in pg.inner_text("#nb-stand dd:nth-of-type(3)")
    assert pg.eval_on_selector_all("#nb-eingang-stand dt", "e => e.length") == 5
    pg.click("#nb-abgleich-btn")
    pg.wait_for_function("() => !document.getElementById('nb-abgleich-btn').disabled")
    pg.wait_for_timeout(300)
    assert _sichtbar(pg, "#nb-stand") and pg.eval_on_selector_all("#nb-stand dt", "e => e.length") == 3
    pg.context.close()


def test_notbetrieb_platz_was_waere_wenn_und_verwerfen(seite, monkeypatch):
    """Platzbedarf steht bei den Feldern: ändern → sofort gerechnet (ohne
    Speichern), als „noch nicht gespeichert“ markiert; „Änderungen verwerfen“
    stellt den gespeicherten Stand her und sperrt Speichern wieder."""
    import json as _json
    import notbetrieb
    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    gerechnet = []

    def api(route):
        teil = route.request.url.split("/api/notbetrieb/")[1].split("?")[0]
        if teil == "platz-rechnen":
            gerechnet.append(route.request.post_data_json)
            antwort = {"ok": True, "gemessen": True, "bedarf": 1_000_000, "verfuegbar": 10_000_000, "anteil": 0.1,
                       "frei": 9_000_000, "belegt": 1_000_000, "mess_ts": "2026-11-17T20:00:00Z", "mess_mails": 10,
                       "mess_tage": 30, "mess_dauer_s": 1, "nach_herkunft": {}, "geeicht": False}
        else:
            antwort = {"ok": True, "items": []}
        route.fulfill(status=200, content_type="application/json", body=_json.dumps(antwort))
    pg = seite("/notbetrieb", breite=1280)
    pg.context.route("**/api/notbetrieb/**", api)
    pg.reload(wait_until="domcontentloaded")
    pg.wait_for_function("() => !document.getElementById('nb-platz-urteil').hidden")
    alt = pg.input_value("#nb-std-mail")
    assert not _sichtbar(pg, "#nb-fenster-verwerfen") and pg.is_disabled("#nb-fenster-btn")
    pg.fill("#nb-std-mail", str(int(alt) + 7))
    pg.wait_for_function("() => document.getElementById('nb-platz-urteil').innerText.includes('noch nicht gespeichert')")
    assert gerechnet[-1]["fenster"]["mail"] == int(alt) + 7                  # gerechnet, nicht gespeichert
    assert _sichtbar(pg, "#nb-fenster-verwerfen") and not pg.is_disabled("#nb-fenster-btn")
    pg.click("#nb-fenster-verwerfen")
    pg.wait_for_function("() => document.getElementById('nb-fenster-verwerfen').hidden")
    assert pg.input_value("#nb-std-mail") == alt
    pg.wait_for_function("() => document.getElementById('nb-fenster-btn').disabled")
    assert "noch nicht gespeichert" not in pg.inner_text("#nb-platz-urteil")
    pg.context.close()


# ── Roter Faden: „Dein Notfall-Zugang“ statt Anmeldemaske ────────────────────

_FAKTOR_NUR_APP = {"ok": True, "postfach": "max@firma.at", "aktiv": True, "totp": True, "seit": "2026-11-01",
                   "passkeys": [], "codes_uebrig": 8, "gesperrt": False, "webmail": False}


def _notfall_start(browser, server, monkeypatch, faktor, ausgerufen=False, pfad="/notfall", breite=1100):
    """Nicht angemeldet (/api/ich 401); `faktor` = Antwort von /api/faktor
    (None = keine frische Microsoft-Anmeldung, 401)."""
    import json as _json
    import notbetrieb

    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    monkeypatch.setattr(notbetrieb, "ausgerufen", lambda: ausgerufen)
    ctx = browser.new_context(viewport={"width": breite, "height": 900})

    def api(route):
        teil = route.request.url.split("/notfall/api/")[1].split("?")[0]
        if teil == "faktor" and faktor is not None:
            route.fulfill(status=200, content_type="application/json", body=_json.dumps(faktor))
            return
        route.fulfill(status=401, content_type="application/json", body='{"detail": "Nicht angemeldet."}')

    ctx.route("**/notfall/api/**", api)
    pg = ctx.new_page()
    pg.goto(f"{server}{pfad}", wait_until="domcontentloaded", timeout=30000)
    _zugang_geladen(pg)
    return pg


# Fertig ist die Seite, wenn die Anmeldemaske steht oder der Zugang seinen
# Stand zeigt (beides nach einer Antwort von /api/ich bzw. /api/faktor).
_GELADEN = """() => { const z = id => !document.getElementById(id).hidden;
  return z('anmeldung') || (z('einrichten') && (z('ein-stand') || z('ein-anmelden'))); }"""


def _zugang_geladen(pg):
    pg.wait_for_function(_GELADEN, timeout=10000)


def _sichtbar(pg, sel):
    return pg.eval_on_selector(sel, "e => !e.closest('[hidden]') && e.offsetParent !== null")


def test_notfall_normalbetrieb_startet_beim_zugang(browser, server, monkeypatch):
    pg = _notfall_start(browser, server, monkeypatch, faktor=None)
    assert _sichtbar(pg, "#einrichten") and not _sichtbar(pg, "#anmeldung")
    assert pg.inner_text("#einrichten h1") == "Deinen Notfall-Zugang einrichten"
    assert "/auth/login/microsoft?next=/notfall/einrichten" in pg.get_attribute("#ein-anmelden a", "href")
    # Anmeldung ausprobieren: ohne Sitzung zur Anmeldemaske, mit Weg zurück.
    pg.click("#ein-weiter")
    pg.wait_for_selector("#anmeldung:not([hidden])", timeout=5000)     # weiter() fragt erst /api/ich
    assert _sichtbar(pg, "#anmeldung") and not _sichtbar(pg, "#einrichten")
    assert pg.inner_text("#anmeldung h1") == "Notfall-Anmeldung"
    assert _sichtbar(pg, "#zum-zugang")
    pg.context.close()


def test_notfall_ausprobieren_setzt_die_adresse_des_webmails(browser, server, monkeypatch):
    """Ein Favorit nach „ausprobieren“ muss auf /notfall zeigen — die
    Einrichtung braucht die Microsoft-Anmeldung, die im Notfall fehlt."""
    pg = _notfall_start(browser, server, monkeypatch, faktor=None, pfad="/notfall/einrichten?host=teams")
    pg.click("#ein-weiter")
    pg.wait_for_selector("#anmeldung:not([hidden])", timeout=5000)
    assert pg.url.endswith("/notfall?host=teams"), pg.url
    pg.context.close()


def test_notfall_passkey_nur_wo_der_rahmen_ihn_erlaubt(browser, server, monkeypatch):
    """Ein Rahmen ohne publickey-credentials-get lässt navigator.credentials
    hängen (Teams-Desktop-Reiter) — dann bietet die Seite keinen Passkey an."""
    pg = _notfall_start(browser, server, monkeypatch, faktor=None)
    assert pg.evaluate("pkMoeglich()") is True
    for erlaubt, erwartet in (("publickey-credentials-get 'none'; publickey-credentials-create 'none'", False),
                              ("publickey-credentials-get 'self'; publickey-credentials-create 'self'", True)):
        pg.evaluate("""([url, allow]) => new Promise(fertig => { const f = document.createElement('iframe');
            f.setAttribute('allow', allow); f.onload = fertig; f.src = url; document.body.appendChild(f); })""",
                    [pg.url, erlaubt])
        rahmen = pg.frames[-1]
        rahmen.wait_for_function("typeof pkMoeglich === 'function'")
        assert rahmen.evaluate("[pkMoeglich('get'), pkMoeglich('create')]") == [erwartet, erwartet], erlaubt
    pg.context.close()


def test_notfall_zugang_nur_app_schlaegt_passkey_vor(browser, server, monkeypatch):
    pg = _notfall_start(browser, server, monkeypatch, faktor=_FAKTOR_NUR_APP)
    stand = pg.locator("#ein-zustand")
    assert stand.inner_text().startswith("Bereit ✓") and stand.get_attribute("data-zustand") == "bereit"
    assert "Authenticator-App" in stand.inner_text() and "8 Wiederherstellungscodes" in stand.inner_text()
    assert _sichtbar(pg, "#ein-pk-hinweis") and pg.inner_text("#ein-pk-hinweis").startswith("Tipp")
    assert pg.inner_text("#ein-weiter") == "Notfall-Anmeldung ausprobieren"
    pg.context.close()


def test_notfall_zugang_offen_und_weiter_zur_post(browser, server, monkeypatch):
    offen = _FAKTOR_NUR_APP | {"aktiv": False, "totp": False, "codes_uebrig": 0, "webmail": True}
    pg = _notfall_start(browser, server, monkeypatch, faktor=offen, breite=393)
    assert pg.get_attribute("#ein-zustand", "data-zustand") == "offen"
    assert pg.inner_text("#ein-zustand").startswith("Noch nicht eingerichtet")
    assert not _sichtbar(pg, "#ein-pk-hinweis")            # kein „Tipp“ ohne Faktor
    assert pg.inner_text("#ein-weiter") == "Weiter zur Post"
    assert pg.evaluate("document.documentElement.scrollWidth") <= 393
    pg.context.close()


def test_notfall_ausgerufen_startet_bei_der_anmeldung(browser, server, monkeypatch):
    pg = _notfall_start(browser, server, monkeypatch, faktor=None, ausgerufen=True)
    assert _sichtbar(pg, "#anmeldung") and not _sichtbar(pg, "#einrichten")
    assert pg.inner_text("#anmeldung h1") == "Anmelden"
    # /notfall/einrichten zeigt auch im Notfall den Zugang (alte Links, Konto-Menü).
    pg.goto(pg.url.split("/notfall")[0] + "/notfall/einrichten", wait_until="domcontentloaded")
    _zugang_geladen(pg)
    assert _sichtbar(pg, "#einrichten")
    pg.context.close()


def test_notfall_im_teams_reiter_richtet_im_browser_ein(browser, server, monkeypatch):
    pg = _notfall_start(browser, server, monkeypatch, faktor=None, pfad="/notfall?host=teams")
    link = pg.locator("#ein-anmelden a")
    assert link.inner_text() == "Im Browser einrichten"
    assert link.get_attribute("target") == "_blank" and link.get_attribute("data-extern") is not None
    assert "login.microsoftonline" not in (link.get_attribute("href") or "")
    pg.context.close()


def test_notfall_teams_konto_geht_als_anmeldehinweis_mit(browser, server, monkeypatch):
    """Teams-Reiter → „Im Browser einrichten“ trägt das Teams-Konto mit; die
    Einrichtung im Browser gibt es an die Microsoft-Anmeldung weiter (dort
    kann sonst ein anderes Konto angemeldet sein)."""
    import json as _json
    import notbetrieb
    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    monkeypatch.setattr(notbetrieb, "ausgerufen", lambda: False)
    ctx = browser.new_context(viewport={"width": 1100, "height": 900})
    ctx.add_init_script("""window.microsoftTeams = {app: {
        initialize: async () => {}, getContext: async () => ({user: {loginHint: 'nb.cloud@firma.at'}}),
        openLink: async u => { window._geoeffnet = u; }}};""")
    ctx.route("**/*teams-js*", lambda r: r.abort())
    ctx.route("**/*MicrosoftTeams*", lambda r: r.abort())
    ctx.route("**/notfall/api/**", lambda r: r.fulfill(status=401, content_type="application/json",
                                                        body=_json.dumps({"detail": "x"})))
    pg = ctx.new_page()
    pg.goto(f"{server}/notfall?host=teams", wait_until="domcontentloaded", timeout=30000)
    _zugang_geladen(pg)
    pg.wait_for_function("() => nb.teamsOk && nb.teamsKonto")
    pg.click("#ein-anmelden a")
    pg.wait_for_function("() => window._geoeffnet")
    ziel = pg.evaluate("window._geoeffnet")
    assert "/notfall/einrichten" in ziel and "login_hint=nb.cloud%40firma.at" in ziel, ziel
    # Im Browser angekommen: der Hinweis geht an die Microsoft-Anmeldung.
    pg.goto(f"{server}/notfall/einrichten?login_hint=nb.cloud%40firma.at", wait_until="domcontentloaded")
    _zugang_geladen(pg)
    href = pg.get_attribute("#ein-anmelden a", "href")
    assert href.startswith("/auth/login/microsoft?") and "login_hint=nb.cloud%40firma.at" in href, href
    ctx.close()


def test_webmail_hat_konto_menue(browser, server, monkeypatch):
    pg = _notfall_seite(browser, server, monkeypatch, 1300)
    assert _sichtbar(pg, "#konto-link")
    assert pg.get_attribute("#konto-link", "href") == "/notfall/einrichten"
    assert pg.inner_text("#konto-link") == "Anmeldung & Sicherheit"
    pg.context.close()


# ── Baukasten: lange Eingaben (Freitext, HTML-Code) ──────────────────────────
# 60px hohe Felder neben einer 110px-Beschriftung in einer rund 400px breiten
# Spalte machen längere Texte kaum bearbeitbar.

@pytest.mark.parametrize("typ,feld", [("text", "text"), ("freetext", "html")])
@pytest.mark.parametrize("breite", [1280, 393])
def test_lange_eingabe_breit_hoch_und_gross_bearbeitbar(seite, typ, feld, breite):
    pg = seite("/template", breite=breite)
    pg.evaluate("t => addBlock(t)", typ)
    karte = pg.locator(".block-card").last
    ta = karte.locator(f"textarea[name={feld}]")
    mass = ta.evaluate("""el => {
        const k = el.closest('.block-card-body').getBoundingClientRect();
        const r = el.getBoundingClientRect();
        return {anteil: r.width / k.width, hoehe: r.height};
    }""")
    assert mass["anteil"] > 0.85, f"Feld nutzt nur {mass['anteil']:.0%} der Kartenbreite"
    assert mass["hoehe"] >= 100, f"Feld nur {mass['hoehe']:.0f}px hoch"

    # Höhe wächst mit dem Inhalt
    ta.fill("\n".join(f"Zeile {i}" for i in range(14)))
    assert ta.evaluate("el => el.getBoundingClientRect().height") > mass["hoehe"] + 40

    # Groß bearbeiten: deckt fast das Fenster, jede Eingabe landet sofort im Baustein
    karte.get_by_role("button", name="Groß bearbeiten").click()
    gross = pg.locator("#gross-feld")
    assert gross.is_visible()
    flaeche = gross.evaluate("el => el.getBoundingClientRect().width * el.getBoundingClientRect().height"
                             " / (innerWidth * innerHeight)")
    assert flaeche > 0.5, f"großes Feld deckt nur {flaeche:.0%} des Fensters"
    gross.fill("Neu\nZweite Zeile")
    # Die Kopfzeile der Karte wird aus dem Baustein-Objekt gebildet
    # (blockSummary) — steht der neue Text dort, ist er im Baustein angekommen.
    assert "Neu" in karte.locator(".block-card-header").inner_text()
    pg.keyboard.press("Escape")
    assert not gross.is_visible()
    assert ta.input_value() == "Neu\nZweite Zeile"
    pg.context.close()


# ── Kampagnen: „Übernahme erzwingen für“ kommt beim Speichern an ─────────────
# Fehlt `fuer` in der Anfrage, greift still die Vorgabe (Postfächer mit
# Banner) — ein gewähltes „ohne Banner“ ginge ohne Meldung verloren.

def test_kampagne_mit_fehlender_zielgruppe_wird_nie_zu_alle(seite):
    """Die Liste lädt nach jeder Aktion neu und baut die Auswahl dabei neu auf. Der nachgetragene Eintrag muss bleiben."""
    pg = seite("/kampagnen", breite=1280)
    lage = pg.evaluate("""() => { _groups = ['Vertrieb']; _banners = ['Sommer'];
        fuelleAuswahl();
        kampagneBearbeiten({id: 'k1', name: 'A', banner: 'Altes', group: 'Gibtsnichtmehr', fuer: ['eigen'], enabled: true});
        fuelleAuswahl(); fuelleAuswahl();
        const g = document.getElementById('k-group'), b = document.getElementById('k-banner');
        return {gruppe: g.value, text: g.selectedOptions[0].textContent, anzahl: g.options.length, banner: b.value}; }""")
    assert lage == {"gruppe": "Gibtsnichtmehr", "text": "Gibtsnichtmehr (gibt es nicht mehr)", "anzahl": 3, "banner": "Altes"}
    gesendet = pg.evaluate("""() => { let n = 0; postJSON = async () => { n++; return {ok: true, campaign: {id: 'k1'}}; };
        return kampagneSpeichern(document.createElement('button')).then(() => [n, document.getElementById('k-result').innerText]); }""")
    assert gesendet[0] == 0 and "Zielgruppe gibt es nicht mehr" in gesendet[1]


def test_kampagne_meldung_ueberschreibt_keine_neuere(seite):
    """Die Liste lädt nach dem Speichern nach. Was der Nutzer inzwischen gemeldet bekam, bleibt stehen; sonst kommt die Warnung."""
    pg = seite("/kampagnen", breite=1280)
    zeige = """neuer => { ladenK = async () => { if (neuer) showAlert(document.getElementById('k-result'), 'error', 'Neuere Meldung.');
          return [{id: 'k1', reichweite: {erreicht: 0, grund: 'x'}}]; };
        postJSON = async () => ({ok: true, campaign: {id: 'k1'}});
        document.getElementById('k-name').value = 'A';
        const b = document.getElementById('k-banner'); b.innerHTML = '<option value="x">x</option>'; b.value = 'x';
        return kampagneSpeichern(document.createElement('button')).then(() => document.getElementById('k-result').innerText); }"""
    assert "Neuere Meldung" in pg.evaluate(zeige, True)
    assert "erreicht aber kein Postfach" in pg.evaluate(zeige, False)


def test_kampagne_speichert_die_gewaehlten_postfacharten(seite):
    import settings_store
    vorher = settings_store.get("BANNER_CAMPAIGNS")
    settings_store.update({"BANNER_CAMPAIGNS": [
        {"id": "kmp_alt001", "name": "Alt", "banner": "x", "start": "", "end": "",
         "group": "", "enabled": True}]})
    try:
        pg = seite("/kampagnen", breite=1280)
        pg.wait_for_selector("#kampagnen-body button")
        # Altkampagne ohne `fuer`: zeigt die Lesart des Mailwegs
        assert "Richtlinien-Banner, individueller Banner" in pg.inner_text("#kampagnen-body")
        pg.get_by_role("button", name="Bearbeiten").click()
        gesetzt = pg.eval_on_selector_all(".k-fuer", "l => l.filter(c => c.checked).map(c => c.value)")
        assert gesetzt == ["richtlinie", "eigen"]
        pg.locator(".k-fuer[value=richtlinie]").uncheck()
        pg.locator(".k-fuer[value=eigen]").uncheck()
        pg.locator(".k-fuer[value=ohne]").check()
        if not pg.locator("#k-banner option[value=x]").count():
            pg.evaluate("""() => { const o = document.createElement('option');
                o.value = o.textContent = 'x'; document.getElementById('k-banner').appendChild(o);
                document.getElementById('k-banner').value = 'x'; }""")
        pg.get_by_role("button", name="Speichern").click()
        pg.wait_for_function("() => /Gespeichert/.test(document.getElementById('k-result').innerText)")
        gespeichert = settings_store.get("BANNER_CAMPAIGNS")
        assert [c.get("fuer") for c in gespeichert] == [["ohne"]]
        # keine Auswahl: abgelehnt, nichts geschrieben
        pg.get_by_role("button", name="Bearbeiten").click()
        pg.locator(".k-fuer[value=ohne]").uncheck()
        pg.get_by_role("button", name="Speichern").click()
        pg.wait_for_function("() => /mindestens eine/i.test(document.getElementById('k-result').innerText)")
        assert [c.get("fuer") for c in settings_store.get("BANNER_CAMPAIGNS")] == [["ohne"]]
        pg.context.close()
    finally:
        settings_store.update({"BANNER_CAMPAIGNS": vorher or []})


@pytest.mark.parametrize("thema", ["light", "dark"])
def test_gruppen_punkt_in_der_textfarbe_des_chips(seite, thema):
    """Der Farbpunkt vor Gruppennamen trägt die Textfarbe des Chips — mit dem
    blassen Chip-Hintergrund gefüllt wäre er hell kaum, dunkel fast nicht zu
    sehen."""
    pg = seite("/mailboxes", breite=1280, thema=thema)
    pg.wait_for_load_state("networkidle")
    r = pg.evaluate("""() => {
      const d = document.createElement('div');
      d.innerHTML = _gruppenPunktHtml('Vertrieb') + _gruppenPunktHtml('Technik');
      document.body.appendChild(d);
      return Array.from(d.children).map(p => {
        const cs = getComputedStyle(p);
        return {bg: cs.backgroundColor, fg: cs.color}; }); }""")
    for p in r:
        assert p["bg"] == p["fg"], f"Punkt nicht in der Textfarbe gefüllt: {p}"


def test_farbfeld_bekommt_nie_base(seite, monkeypatch, tmp_path):
    """Ein Textbaustein mit Farbe „base“ darf den Wert nicht an
    <input type=color> weitergeben — Konsolenwarnung „does not conform“."""
    import json
    import config
    import signature_engine
    (tmp_path / "farbe.html").write_text("<p>x</p>", encoding="utf-8")
    (tmp_path / "farbe.meta.json").write_text(json.dumps({
        "version": 1, "kind": "signatur", "global": {},
        "blocks": [{"id": "1", "type": "text", "text": "eins", "color": "base"}]}), encoding="utf-8")
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    signature_engine._reload_env()
    pg = seite("/template?name=farbe", breite=1280)
    warnungen = []
    pg.on("console", lambda m: warnungen.append(m.text) if "does not conform" in m.text else None)
    pg.wait_for_selector(".block-card")
    pg.locator(".block-card").first.locator(".block-type-badge").click()
    pg.wait_for_selector(".block-card input[type=color]")
    pg.wait_for_timeout(200)
    # Rohes Attribut, nicht .value: Der Browser bereinigt .value still zu
    # #000000 — ein ungültiger Wert wäre daran nicht zu erkennen.
    werte = pg.evaluate("() => Array.from(document.querySelectorAll('.block-card input[type=color]'))"
                        ".map(i => i.getAttribute('value'))")
    import re as _re
    assert werte and all(_re.fullmatch(r"#[0-9a-fA-F]{6}", v or "") for v in werte), werte
    assert not warnungen, warnungen
    # Auch der Baukasten sagt, woher die Angaben kommen, und führt zu den Variablen
    assert pg.is_visible("#baukasten-variablen-hilfe")
    assert "Microsoft Entra" in pg.text_content("#baukasten-variablen-hilfe")
    ziele = pg.eval_on_selector_all("#baukasten-variablen-hilfe a", "l => l.map(a => a.getAttribute('href'))")
    assert ziele[0] == "/settings/signature#variablen-uebersicht" and ziele[1].endswith("hintergruende.md#signatur-variablen")


# ── Baukasten: Schriftart-Auswahl, bearbeiter.-Vorschläge, Vorschau „Schreibt“ ──

def test_schriftart_auswahl_mit_freitext(seite, monkeypatch, tmp_path):
    """Gespeicherte Werte erscheinen richtig (Ladeweg), die Auswahl landet beim
    Speichern im Baustein und in den globalen Einstellungen (Speicherweg)."""
    import json
    import config
    import signature_engine
    (tmp_path / "schrift.html").write_text("<p>x</p>", encoding="utf-8")
    (tmp_path / "schrift.meta.json").write_text(json.dumps({
        "version": 1, "kind": "signatur",
        "global": {"font_family": "Lato, sans-serif"},
        "blocks": [{"id": "1", "type": "text", "text": "eins", "font": "verdana,geneva , sans-serif"},
                   {"id": "2", "type": "text", "text": "zwei", "font": ""}],
    }), encoding="utf-8")
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    signature_engine._reload_env()

    pg = seite("/template?name=schrift", breite=1280)
    gesendet = []

    def speichern(route):
        if route.request.method == "POST":
            gesendet.append(json.loads(route.request.post_data))
            route.fulfill(json={"ok": True})
        else:
            route.continue_()
    pg.route("**/api/templates/schrift/meta", speichern)
    pg.wait_for_selector(".block-card")

    # global: gespeicherter Wert ohne Vorgabe → „Eigene …“ mit dem Wert
    pg.evaluate("() => document.getElementById('g-font-wahl').closest('details').open = true")
    wahl, feld = pg.locator("#g-font-wahl"), pg.locator("#g-font")
    assert wahl.input_value() == "__eigen" and feld.is_visible()
    assert feld.input_value() == "Lato, sans-serif"
    wahl.select_option("Georgia, serif")
    assert not feld.is_visible() and feld.input_value() == "Georgia, serif"

    # Baustein 1: Schreibweise egal, trifft die Vorgabe; Baustein 2: leer = wie global
    karten = pg.locator(".block-card")
    karten.nth(0).locator(".block-type-badge").click()
    karten.nth(1).locator(".block-type-badge").click()
    w1, f1 = karten.nth(0).locator(".schrift-wahl select"), karten.nth(0).locator("input[name=font]")
    w2, f2 = karten.nth(1).locator(".schrift-wahl select"), karten.nth(1).locator("input[name=font]")
    assert w1.input_value() == "Verdana, Geneva, sans-serif" and not f1.is_visible()
    assert w2.input_value() == "" and not f2.is_visible()
    w1.select_option("Tahoma, Geneva, sans-serif")
    w2.select_option("__eigen")
    assert f2.is_visible()
    f2.fill("Lato, Arial, sans-serif")
    f2.dispatch_event("change")

    pg.locator("#save-builder-btn").click()
    for _ in range(50):
        if gesendet:
            break
        pg.wait_for_timeout(100)
    assert gesendet, "nichts gespeichert"
    meta = gesendet[-1]
    assert meta["global"]["font_family"] == "Georgia, serif"
    assert [b.get("font") for b in meta["blocks"]] == ["Tahoma, Geneva, sans-serif",
                                                       "Lato, Arial, sans-serif"]
    pg.context.close()
    signature_engine._reload_env()


def test_vorschlag_kennt_bearbeiter(seite):
    pg = seite("/template", breite=1280)
    pg.evaluate("() => addBlock('text')")
    ta = pg.locator(".block-card").last.locator("textarea[name=text]")
    ta.click()
    ta.press_sequentially("{{ bearbeiter.disp")
    box = pg.locator("#var-ac")
    box.wait_for(state="visible")
    assert box.inner_text().strip() == "bearbeiter.displayName"
    pg.keyboard.press("Enter")
    assert ta.input_value() == "{{ bearbeiter.displayName"
    pg.context.close()


def test_vorschlag_setzt_klammern(seite):
    """Außerhalb eines Ausdrucks setzt der Vorschlag `{{ … }}` selbst (v1.12.106)."""
    pg = seite("/template", breite=1280)
    pg.evaluate("() => addBlock('text')")
    ta = pg.locator(".block-card").last.locator("textarea[name=text]")
    ta.click()
    ta.press_sequentially("Von: bearbeiter.disp")
    pg.locator("#var-ac").wait_for(state="visible")
    pg.keyboard.press("Enter")
    assert ta.input_value() == "Von: {{ bearbeiter.displayName }}"
    pg.context.close()


def test_vorschau_schickt_wer_schreibt(seite):
    pg = seite("/template", breite=1280)
    def abfangen(route):
        route.fulfill(json={"html": "<p>x</p>", "banner_html": "", "disclaimer_html": ""})
    pg.route("**/api/preview-data*", abfangen)
    pg.evaluate("""() => {
        for (const id of ['preview-email-sel', 'preview-bearbeiter-sel']) {
            const s = document.getElementById(id);
            for (const a of ['info@example.org', 'max@example.org']) {
                const o = document.createElement('option'); o.value = o.textContent = a; s.appendChild(o);
            }
        }
        document.getElementById('preview-email-sel').value = 'info@example.org';
    }""")
    # Die Vorschau steht in einem iframe (sigVorschau) — auf die Anfrage warten
    with pg.expect_request("**/api/preview-data*") as anfrage:
        pg.locator("#preview-bearbeiter-sel").select_option("max@example.org")
    assert "bearbeiter=max%40example.org" in anfrage.value.url
    with pg.expect_request("**/api/preview-data*") as anfrage:
        pg.locator("#preview-bearbeiter-sel").select_option("")
    assert "email=info%40example.org" in anfrage.value.url
    assert "bearbeiter=" not in anfrage.value.url
    # Nur die bearbeitete Vorlage: kein Fall, keine Herkunft.
    assert "fall=" not in anfrage.value.url
    assert pg.locator("#vorschau-fall, #vorschau-herkunft, #preview-override-box").count() == 0
    link = pg.locator("#richtlinie-link").get_attribute("href")
    assert link.startswith("/richtlinienergebnis?email=info%40example.org")
    pg.context.close()


# ── Richtlinienergebnis: eigene Seite ────────────────────────────────────────

@pytest.mark.parametrize("breite,thema", [(1280, "light"), (393, "light"), (393, "dark")])
def test_richtlinienergebnis_zeigt_teile_mit_herkunft(seite, breite, thema):
    """Je Fall die Teile mit Herkunft (festgeschrieben / Kampagne über
    data-art), Gründe als Hinweis, gerenderte Vorschau; bei 393 px ohne
    Querrollen, im Dunkelmodus ohne leuchtende Chips."""
    pg = seite("/richtlinienergebnis", breite=breite, thema=thema)
    teil = lambda slot, name, vorlage, quelle, fest=False, kampagne="": {
        "slot": slot, "name": name, "vorlage": vorlage, "quelle": quelle,
        "fest": fest, "kampagne": kampagne}
    antwort = {"faelle": [
        {"schluessel": "neu", "titel": "Neue Mail", "html": "<p>SIG</p><p>BAN</p>",
         "teile": [teil("sig", "Signatur", "GrpSig", "Gruppe Vertrieb", fest=True),
                   teil("banner", "Banner", "KmpBan", "Kampagne Sommer", kampagne="Sommer")],
         "grund_text": "", "zusatz_text": "", "override": None},
        {"schluessel": "intern", "titel": "Rein interne Mail", "html": "", "teile": [],
         "grund_text": "Rein interne Post leitet das Gateway unverändert weiter.",
         "zusatz_text": "", "override": None}],
        "error": None, "vorlage": ""}
    pg.route("**/api/richtlinienergebnis*", lambda r: r.fulfill(json=antwort))
    pg.evaluate("""() => {
        const s = document.getElementById('rl-email-sel');
        const o = document.createElement('option'); o.value = o.textContent = 'info@example.org';
        s.appendChild(o);
    }""")
    with pg.expect_request("**/api/richtlinienergebnis*") as anfrage:
        pg.locator("#rl-email-sel").select_option("info@example.org")
    assert "email=info%40example.org" in anfrage.value.url
    pg.locator('.rl-fall[data-fall="intern"]').wait_for()
    chips = pg.locator('.rl-fall[data-fall="neu"] .herkunft-chip')
    assert chips.count() == 2
    assert chips.nth(0).inner_text() == "Signatur „GrpSig“ · Gruppe Vertrieb · festgeschrieben"
    assert chips.nth(0).get_attribute("data-art") == "fest"
    assert chips.nth(1).get_attribute("data-art") == "kampagne"
    assert "unverändert" in pg.locator('.rl-fall[data-fall="intern"] .rl-hinweis').inner_text()
    assert "nichts an" in pg.locator('.rl-fall[data-fall="intern"] .rl-leer').inner_text()
    assert pg.locator('.rl-fall[data-fall="neu"] iframe').count() == 1
    assert pg.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
    hell = pg.evaluate("""() => {
        const m = getComputedStyle(document.querySelector('.herkunft-chip[data-art=fest]'))
          .backgroundColor.match(/\\d+/g).map(Number);
        return 0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2];
    }""")
    assert (hell < 90) if thema == "dark" else (hell > 200), hell
    pg.context.close()


# ── Dynamische Gruppen: Regel-Editor auf dem Telefon (v1.12.96) ──────────────

def test_regel_editor_vorschau_und_keine_querrolle(seite, monkeypatch, tmp_path):
    """Regel-Editor bei 393 px: Bedingung anlegen → die Vorschau zählt und nennt
    je Mitglied den Grund; die Seite rollt dabei nicht quer."""
    import dynamische_gruppen as dg
    import settings_store
    mc = {"g-1": {"sig": True, "primary": "anna@firma.at", "known_addresses": ["anna@firma.at"]},
          "g-2": {"sig": True, "primary": "bert@firma.at", "known_addresses": ["bert@firma.at"]}}
    werte = {"MAILBOX_CONFIG": mc, "INTERNAL_GROUPS": {"Vertrieb": []},
             "DYNAMIC_GROUPS": {"Vertrieb": {"regel": {"verknuepfung": "alle", "bedingungen": []},
                                             "immer": [], "nie": []}}}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: werte[k] if k in werte else echt(k, *a, **kw))
    monkeypatch.setattr(dg, "SCHNAPPSCHUSS", tmp_path / "snap.json")
    monkeypatch.setattr(dg, "STAND", tmp_path / "stand.json")
    nutzer = [{"id": "1", "mail": "anna@firma.at", "department": "Vertrieb"},
              {"id": "2", "mail": "bert@firma.at", "department": "Technik"}]
    dg.secure_io.write_secret_json(dg.SCHNAPPSCHUSS,
                                   {"stand": dg._jetzt_iso(), **dg.zuordnen(nutzer, mc, [])})
    dg.zuruecksetzen()
    try:
        pg = seite("/mailboxes", breite=393)
        knopf = pg.locator('button[data-group="Vertrieb"]', has_text="Regel")
        knopf.wait_for(state="attached", timeout=10000)
        knopf.click()
        pg.locator("#regel-modal-overlay").wait_for(state="visible")
        pg.locator("#regel-modal-overlay button", has_text="+ Bedingung").first.click()
        zeile = pg.locator("#regel-baum .regel-zeile").first
        zeile.locator("select.regel-feld").select_option("department")
        zeile.locator("input.regel-wert").fill("vertrieb")
        pg.wait_for_function(
            "() => /^1 Mitglied /.test(document.getElementById('regel-vorschau-zahl').textContent)",
            timeout=10000)
        assert "anna@firma.at" in pg.locator("#regel-vorschau-liste").inner_text()
        pg.locator("#regel-vorschau-liste summary").first.click()
        assert "Vertrieb" in pg.locator("#regel-vorschau-liste li").first.inner_text()
        breite = pg.evaluate("() => document.documentElement.scrollWidth")
        assert breite <= 393, f"Seite rollt quer: {breite} px"
        pg.context.close()
    finally:
        dg.zuruecksetzen()


# ── Dynamische Gruppen: Personenauswahl für „Immer/Nie dabei“ ───────────────
# personenAuswahl() in mailboxes.html statt einer <datalist>: die ist auf
# iOS/Teams-Webview kaum bedienbar und zeigt Name und Adresse nicht zusammen.

_PA_POSTFAECHER = [
    {"email": "erika.mustermann@firma.at", "name": "Erika Mustermann", "config_key": "g-1", "sig": True},
    {"email": "max.mueller@firma.at", "name": "Max Müller", "config_key": "g-2", "sig": True},
    {"email": "e.beispiel@firma.at", "name": "Eva Beispiel", "config_key": "g-3", "smime": True},
    {"email": "aus@firma.at", "name": "Nicht Aktiviert", "config_key": "g-4"},
] + [{"email": f"sehr.lange.adresse.nummer.{i}@abteilung-mit-langem-namen.firma.at",
      "name": f"Testperson Mit Langem Namen {i}", "config_key": f"l-{i}", "sig": True}
     for i in range(12)]


def _pa_oeffnen(seite, breite=393, thema="light"):
    pg = seite("/mailboxes", breite=breite, thema=thema)
    pg.route("**/api/gruppen/dynamisch/vorschau", lambda r: r.fulfill(
        json={"ok": True, "anzahl": 0, "neu": 0, "weg": 0, "mitglieder": [], "schnappschuss": {}}))
    pg.wait_for_load_state("networkidle")
    pg.evaluate("""p => {
      _mbAktive = p.filter(m => m.sig || m.smime);   // der Server liefert nur aktive (aktiv=true)
      _dynGroups = {Vertrieb: {regel: {verknuepfung: 'alle', bedingungen: []}, immer: [], nie: []}};
      openRegelModal('Vertrieb'); }""", _PA_POSTFAECHER)
    pg.locator("#regel-modal-overlay").wait_for(state="visible")
    return pg


def _pa_treffer(pg, art):
    return pg.evaluate("""a => Array.from(document.querySelectorAll('#regel-' + a + '-neu-liste .pa-eintrag'))
        .map(e => ({name: (e.querySelector('.pa-name') || {}).textContent,
                    gesperrt: e.getAttribute('aria-disabled') === 'true'}))""", art)


def _chips(pg, art):
    return pg.evaluate("""a => Array.from(document.querySelectorAll('#regel-' + a + ' .regel-chip'))
        .map(c => c.firstChild.textContent)""", art)


def test_personenauswahl_filtert_nach_name_und_adresse(seite):
    pg = _pa_oeffnen(seite)
    feld = pg.locator("#regel-immer-neu")
    feld.fill("MULLER")                    # Name, ohne Umlaut, groß geschrieben
    assert [t["name"] for t in _pa_treffer(pg, "immer")] == ["Max Müller"]
    assert pg.inner_text("#regel-immer-neu-liste .pa-adresse") == "max.mueller@firma.at"
    feld.fill("müll")                      # mit Umlaut
    assert [t["name"] for t in _pa_treffer(pg, "immer")] == ["Max Müller"]
    feld.fill("x mue")                     # Umlaut als ue, über die Leerstelle (Adresse hat dort einen Punkt)
    assert [t["name"] for t in _pa_treffer(pg, "immer")] == ["Max Müller"]
    feld.fill("e.beisp")                   # Teil der Adresse, nicht des Namens
    assert [t["name"] for t in _pa_treffer(pg, "immer")] == ["Eva Beispiel"]
    feld.fill("nicht aktiviert")           # weder Signatur noch S/MIME → nicht wählbar
    assert _pa_treffer(pg, "immer") == []
    pg.context.close()


def test_personenauswahl_enter_waehlt_markierten_eintrag(seite):
    pg = _pa_oeffnen(seite)
    feld = pg.locator("#regel-immer-neu")
    feld.fill("firma.at")                  # viele Treffer: kein Einzeltreffer-Kurzweg
    feld.press("ArrowDown")
    feld.press("ArrowDown")
    feld.press("Enter")
    assert _chips(pg, "immer") == ["max.mueller@firma.at"]
    assert feld.input_value() == ""
    assert pg.is_hidden("#regel-immer-neu-liste")
    # Esc und Klick daneben schließen die Liste, der Dialog bleibt offen
    feld.fill("eva")
    assert pg.is_visible("#regel-immer-neu-liste")
    feld.press("Escape")
    assert pg.is_hidden("#regel-immer-neu-liste")
    assert pg.is_visible("#regel-modal-overlay")
    feld.fill("eva")
    pg.click("#regel-modal-title")
    assert pg.is_hidden("#regel-immer-neu-liste")
    # Tipp auf einen Eintrag
    feld.fill("eva")
    pg.locator("#regel-immer-neu-liste .pa-eintrag").first.click()
    assert _chips(pg, "immer") == ["max.mueller@firma.at", "e.beispiel@firma.at"]
    pg.context.close()


def test_personenauswahl_bereits_gewaehlte_nicht_doppelt(seite):
    pg = _pa_oeffnen(seite)
    immer = pg.locator("#regel-immer-neu")
    immer.fill("erika")
    immer.press("Enter")                   # einziger Treffer → gewählt
    assert _chips(pg, "immer") == ["erika.mustermann@firma.at"]
    # Dieselbe Liste: gesperrt, kein Doppel — weder per Pfeil+Enter, Klick noch Adresse.
    feld = pg.locator("#regel-immer-neu")
    feld.fill("erika")
    assert _pa_treffer(pg, "immer") == [{"name": "Erika Mustermann", "gesperrt": True}]
    feld.press("ArrowDown")
    feld.press("Enter")
    feld.fill("erika")
    pg.locator("#regel-immer-neu-liste .pa-eintrag").first.click(force=True)   # aria-disabled
    feld.fill("erika.mustermann@firma.at")
    feld.press("Enter")
    assert _chips(pg, "immer") == ["erika.mustermann@firma.at"] and _chips(pg, "nie") == []
    # Andere Liste: wählbar, mit Hinweis — und VERSCHIEBT (wie „Hinzufügen“).
    nie = pg.locator("#regel-nie-neu")
    nie.fill("erika")
    treffer = _pa_treffer(pg, "nie")
    assert len(treffer) == 1 and treffer[0]["gesperrt"] is False and "wechselt von" in treffer[0]["name"]
    nie.press("Enter")
    assert _chips(pg, "immer") == [] and _chips(pg, "nie") == ["erika.mustermann@firma.at"]
    pg.context.close()


@pytest.mark.parametrize("thema", ["light", "dark"])
def test_personenauswahl_bei_393_ohne_querrollen(seite, thema):
    pg = _pa_oeffnen(seite, breite=393, thema=thema)
    feld = pg.locator("#regel-nie-neu")
    feld.fill("langem")
    r = pg.evaluate("""() => {
      const l = document.getElementById('regel-nie-neu-liste');
      const h = l.parentNode.getBoundingClientRect(), b = l.getBoundingClientRect();
      const box = document.querySelector('#regel-modal-overlay > div');
      const eintrag = l.querySelector('.pa-eintrag').getBoundingClientRect().height;
      const m = getComputedStyle(l).backgroundColor.match(/\\d+/g).map(Number);
      return {links: b.left, rechts: b.right, hl: h.left, hr: h.right,
              seite: document.documentElement.scrollWidth,
              box: box.scrollWidth - box.clientWidth, liste: l.scrollWidth - l.clientWidth,
              sichtbar: l.clientHeight / eintrag, rollt: l.scrollHeight > l.clientHeight,
              hell: 0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2]}; }""")
    assert r["links"] >= r["hl"] - 1 and r["rechts"] <= r["hr"] + 1, r
    assert r["rechts"] <= 393, r
    assert r["seite"] <= 393 and r["box"] <= 0 and r["liste"] <= 0, r
    assert 7 <= r["sichtbar"] <= 9 and r["rollt"], r
    assert (r["hell"] < 90) if thema == "dark" else (r["hell"] > 200), r
    pg.context.close()


# ── Personenauswahl als gemeinsamer Baustein (static/personen_auswahl.js) ────
# Auch für statische Gruppen und die zwei Suchfelder in den Einstellungen:
# Bei Enter muss ein Eintrag gefunden werden (Auswahl über Klassen, nicht über
# `div[style*="cursor:pointer"]`).

def test_statische_gruppe_mitglieder_ueber_personenauswahl(seite):
    pg = seite("/mailboxes", breite=393)
    pg.wait_for_load_state("networkidle")
    pg.evaluate("""p => {
      _mbAktive = p.filter(m => m.sig || m.smime);   // der Server liefert nur aktive (aktiv=true)
      _groups = {Vertrieb: ['g-1', 'alt-weg']};      // 'alt-weg': nicht mehr aktiviert
      window._gespeichert = null;
      saveGroups = async () => { window._gespeichert = JSON.parse(JSON.stringify(_groups)); return true; };
      const b = document.createElement('button'); b.dataset.group = 'Vertrieb';
      openMembersModal(b); }""", _PA_POSTFAECHER)
    pg.locator("#members-modal-overlay").wait_for(state="visible")
    chips = lambda: pg.evaluate("""() => Array.from(document.querySelectorAll('#members-modal-list .regel-chip'))
        .map(c => c.firstChild.textContent)""")
    assert chips() == ["erika.mustermann@firma.at", "alt-weg"]   # Bestand bleibt sichtbar
    feld = pg.locator("#members-modal-neu")
    feld.fill("erika")
    assert pg.evaluate("""() => Array.from(document.querySelectorAll('#members-modal-neu-liste .pa-eintrag'))
        .map(e => e.getAttribute('aria-disabled'))""") == ["true"]       # schon Mitglied
    feld.fill("x mue")
    feld.press("Enter")
    assert chips() == ["erika.mustermann@firma.at", "alt-weg", "max.mueller@firma.at"]
    pg.locator("#members-modal-list .regel-chip button").first.click()   # Erika entfernen
    pg.evaluate("saveMembersModal()")
    pg.wait_for_function("window._gespeichert !== null")
    assert pg.evaluate("window._gespeichert.Vertrieb") == ["alt-weg", "g-2"]
    breite = pg.evaluate("() => document.documentElement.scrollWidth")
    assert breite <= 393
    pg.context.close()


@pytest.mark.parametrize("fenster", ["members", "vars"])
def test_gruppenfenster_nennt_den_grund_und_behaelt_nichts_im_puffer(seite, fenster):
    """Scheitert das Speichern: Grund im Fenster (kein alert), Fenster bleibt offen, und „Abbrechen“ verwirft
    die Änderung wirklich — sonst nähme sie der nächste Speichervorgang mit."""
    pg = seite("/mailboxes")
    pg.wait_for_load_state("networkidle")
    dialoge = []
    pg.on("dialog", lambda d: (dialoge.append(d.message), d.dismiss()))
    pg.evaluate("""f => {
      _groups = {Vertrieb: ['g-1']}; _groupVars = {}; _customVarNames = ['Vertreter'];
      _dynGroups = {};
      postJSON = async () => ({ok: false, error: 'Platte voll'});
      const b = document.createElement('button'); b.dataset.group = 'Vertrieb';
      if (f === 'members') { openMembersModal(b); _memberArbeit.push('g-2'); }
      else { openVarsModal(b); document.getElementById('vars-modal-list').innerHTML =
        '<div class="vars-row"><input class="vars-name" value="Vertreter"><input class="vars-wert" value="Max"></div>'; } }""", fenster)
    pg.locator(f"#{fenster}-modal-overlay button", has_text="Speichern").click()
    pg.wait_for_function("f => document.getElementById(f + '-save-result').textContent.includes('Platte voll')", arg=fenster)
    assert pg.is_visible(f"#{fenster}-modal-overlay") and dialoge == []
    assert pg.evaluate("[_groups, _groupVars]") == [{"Vertrieb": ["g-1"]}, {}]
    pg.context.close()


def test_einstellungen_empfaenger_ueber_personenauswahl(seite):
    pg = seite("/settings", breite=393)
    pg.wait_for_load_state("networkidle")
    pg.evaluate("""() => {
      _notifAllMailboxes = [
        {email: 'info@firma.at', name: 'Info', type: 'shared'},
        {email: 'max.mueller@firma.at', name: 'Max Müller', type: 'user'},
        {email: 'erika.mustermann@firma.at', name: 'Erika Mustermann', type: 'user'}];
      _notifRecipients = ['info@firma.at']; _renderNotifPicker(); }""")
    feld = pg.locator("#notif-search-input")
    feld.click()                                    # beimFokus: Liste ohne Tippen
    liste = "#notif-search-input-liste"
    assert pg.is_visible(liste)
    assert pg.evaluate(f"""() => Array.from(document.querySelectorAll('{liste} .pa-kopf')).map(e => e.textContent)""") \
        == ["Freigegebene Postfächer", "Benutzer-Postfächer"]
    feld.press("ArrowDown")                         # Info ist schon Empfänger → übersprungen
    feld.press("Enter")
    assert pg.evaluate("_notifRecipients") == ["info@firma.at", "max.mueller@firma.at"]
    feld.fill("erika")
    feld.press("Enter")                             # einziger Treffer
    assert pg.evaluate("_notifRecipients")[-1] == "erika.mustermann@firma.at"
    # Jede Zeile genau einmal: Das Neuzeichnen entfernte die alten Zeilen über
    # eine Klasse, die eine zweite className-Zuweisung überschrieb.
    zeilen = pg.evaluate("""() => Array.from(document.querySelectorAll('#notif-recipients-list .empfaenger-zeile span'))
        .map(e => e.textContent)""")
    assert zeilen == ["info@firma.at", "max.mueller@firma.at", "erika.mustermann@firma.at"]
    pg.context.close()


def test_einstellungen_verwaltung_sucht_auch_in_entra(seite):
    pg = seite("/settings", breite=393)
    pg.route("**/api/entra/users?q=*", lambda r: r.fulfill(
        json={"ok": True, "users": [{"upn": "neu.person@firma.at", "name": "Neue Person"}]}))
    pg.wait_for_load_state("networkidle")
    pg.evaluate("() => { _adminAllUsers = [{upn: 'erika.mustermann@firma.at', name: 'Erika Mustermann'}]; }")
    feld = pg.locator("#admin-search-input")
    feld.click()
    feld.type("neu")
    pg.wait_for_selector("#admin-search-input-liste .pa-eintrag", timeout=3000)
    assert pg.inner_text("#admin-search-input-liste .pa-name") == "Neue Person"
    feld.press("ArrowDown")
    feld.press("Enter")
    assert pg.is_visible("#admin-selected")
    assert pg.inner_text("#admin-selected-name") == "Neue Person"
    assert feld.input_value() == "neu.person@firma.at"
    pg.context.close()


@pytest.mark.parametrize("breite", [1280, 393])
def test_personenauswahl_huelle_so_hoch_wie_das_feld(seite, breite):
    """Die Hülle darf nicht höher sein als ihr Feld: sonst hängt ▼ in einer Lücke
    und die Liste (top:100%) öffnet darunter. Falle: `flex:1 1 150px` in der
    Spalte `.settings-control` wirkt als HÖHE (150 px statt 34 px)."""
    pg = seite("/settings", breite=breite)
    pg.wait_for_load_state("networkidle")
    masse = pg.evaluate("""() => Array.from(document.querySelectorAll('.pa-huelle')).map(h => {
        const sichtbar = !!(h.offsetParent);
        if (!sichtbar) { let e = h; while (e && e !== document.body) { e.hidden = false; e.style.display = e.style.display === 'none' ? '' : e.style.display; e = e.parentElement; } }
        const f = h.querySelector('input');
        return {id: f && f.id, huelle: Math.round(h.getBoundingClientRect().height),
                feld: Math.round(f.getBoundingClientRect().height)}; })""")
    ids = {m["id"] for m in masse}
    assert {"notif-search-input", "admin-search-input"} <= ids, masse
    for m in masse:
        assert m["feld"] > 0 and m["huelle"] == m["feld"], m
    pg.context.close()


def test_postfachzeile_auswahlen_auf_einer_linie(seite):
    """Eine Auswahl mit Marke „Ausnahme“ darunter macht die Zelle höher. Säßen
    die Auswahlen je Zelle mittig, stünden sie in einer Zeile auf verschiedenen
    Höhen. Deshalb: alle Auswahlen einer Zeile oben bündig, Kästchen auf ihrer
    Mitte."""
    pg = seite("/mailboxes", breite=1600)
    pg.wait_for_load_state("networkidle")
    pg.check("#adv-cb-einstellungen")
    pg.evaluate("""() => {
      document.getElementById('mb-table-wrap').style.display = '';
      renderMailboxTable([
        {email: 'a@contoso.example', name: 'A', type: 'user', sig: true, smime: true,
         template: 'Privat', min_template: '', standard: {sig: 'default', min: 'kurz'}},
        {email: 'b@contoso.example', name: 'B', type: 'user', sig: true, smime: false}]); }""")
    m = pg.evaluate("""() => { const tr = document.querySelector('#mb-tbody tr');
        const sels = Array.from(tr.querySelectorAll('select')).filter(s => s.offsetParent);
        const mitte = r => r.top + r.height / 2;
        return {ausnahmen: sels.filter(s => s.dataset.ausnahme === '1').length,
                anzahl: sels.length,
                tops: sels.map(s => Math.round(s.getBoundingClientRect().top)),
                selMitte: mitte(sels[0].getBoundingClientRect()),
                innen: sels.map(s => { const c = getComputedStyle(s);
                    return [s.getBoundingClientRect().height - parseFloat(c.paddingTop) - parseFloat(c.paddingBottom)
                            - parseFloat(c.borderTopWidth) - parseFloat(c.borderBottomWidth), parseFloat(c.fontSize)]; }),
                kaestchen: Array.from(tr.querySelectorAll('input.mb-sig, input.mb-smime'))
                    .map(c => mitte(c.getBoundingClientRect()))}; }""")
    assert m["ausnahmen"] >= 1 and m["anzahl"] - m["ausnahmen"] >= 1, m   # beide Fälle in der Zeile
    assert max(m["tops"]) - min(m["tops"]) <= 1, m
    # Unterstrich und Unterlängen (g, p, y) dürfen nicht abgeschnitten sein: Die
    # feste Höhe mit dem globalen Innenabstand (7 px) liesse nur 14 px Platz für
    # 12-px-Schrift — „Mit_Logo“ erschiene als „Mit Logo“.
    for innen, schrift in m["innen"]:
        assert innen >= schrift * 1.4, m["innen"]
    for k in m["kaestchen"]:
        assert abs(k - m["selMitte"]) <= 2, m
    pg.context.close()


@pytest.mark.parametrize("breite", [1280, 393])
def test_gruppenknoepfe_kleben_nicht_aneinander(seite, breite):
    """Die Knöpfe einer Gruppenzeile (Regel, Variablen, Umwandeln) dürfen in der
    auf 520 px begrenzten Tabelle nicht untereinander umbrechen und sich
    berühren: breit auf einer Linie, schmal mit Abstand."""
    pg = seite("/mailboxes", breite=breite)
    pg.wait_for_load_state("networkidle")
    pg.check("#adv-cb-einstellungen")
    pg.evaluate("""() => {
      _groups = {'UserMBX': ['a', 'b'], 'SharedMBX': ['c']};
      _dynGroups = {'UserMBX': {regeln: []}};
      _renderGroupsTable(); }""")
    zeilen = pg.evaluate("""() => Array.from(document.querySelectorAll('#groups-tbody tr')).map(tr =>
        Array.from(tr.querySelectorAll('td:nth-child(2) button')).map(b => {
          const r = b.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom), Math.round(r.left), Math.round(r.right)]; }))
        .filter(k => k.length > 1)""")
    assert zeilen, "keine Gruppenzeile mit mehreren Knöpfen"
    for knoepfe in zeilen:
        if breite >= 1280:
            assert len({k[0] for k in knoepfe}) == 1, knoepfe            # eine Linie
        for a in knoepfe:
            for b in knoepfe:
                if a is b:
                    continue
                ueberlappt_waagrecht = a[2] < b[3] and b[2] < a[3]
                if ueberlappt_waagrecht and a[1] <= b[0]:              # a über b
                    assert b[0] - a[1] >= 4, knoepfe
                if a[0] == b[0] and a[3] <= b[2]:                      # a links von b
                    assert b[2] - a[3] >= 4, knoepfe
    pg.context.close()


def test_gruppenregel_addin_in_derselben_zeile(seite):
    """Breite Regelkarte: Die Add-in-Auswahl steht neben Disclaimer & Co., nicht
    allein in einer zweiten Zeile, wenn Platz ist."""
    pg = seite("/mailboxes", breite=1600)
    pg.wait_for_load_state("networkidle")
    pg.check("#adv-cb-einstellungen")
    pg.evaluate("""() => {
      _groups = {'UserMBX': ['a']};
      _customPolicies = [{condition_type: 'group', group_name: 'UserMBX', vorlagen: {}}];
      _renderCustomPoliciesTable(); }""")
    tops = pg.evaluate("""() => Array.from(document.querySelectorAll('.cpol-karte .cpol-slots > .cpol-zeile'))
        .filter(z => z.offsetParent).map(z => [z.dataset.slot, Math.round(z.getBoundingClientRect().top)])""")
    assert any(s == "addin" for s, _ in tops), tops
    assert len({t for _, t in tops}) == 1, tops
    pg.context.close()


def test_postfaecher_hinweistexte_einheitlich_breit(seite):
    """Erklärtexte auf /mailboxes folgen einer Regel für Breite und
    Zeilenhöhe — nicht mal über die ganze Breite, mal fest auf 640 px."""
    pg = seite("/mailboxes", breite=1600)
    pg.wait_for_load_state("networkidle")
    werte = pg.evaluate("""() => Array.from(document.querySelectorAll('.settings-card p.hint'))
        .filter(p => !p.closest('[style*="position:fixed"]'))
        .map(p => { const c = getComputedStyle(p);
                    return [c.maxWidth, c.lineHeight, (p.textContent || '').trim().slice(0, 30)]; })""")
    assert len(werte) >= 8, werte
    assert len({w[0] for w in werte}) == 1, werte
    assert len({w[1] for w in werte}) == 1, werte
    pg.context.close()


def test_postfachfilter_bleiben_nach_neuladen(seite):
    """Gesetzte Filter (Bereich „Filter“) überstehen das Neuladen — je Browser
    gemerkt. Der Suchtext bewusst nicht."""
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_load_state("networkidle")
    pg.click("#mb-filter-knopf")
    pg.select_option("#mb-sig-filter", "an")
    pg.check("#mb-ausnahme-filter")
    pg.reload()
    pg.wait_for_load_state("networkidle")
    assert pg.input_value("#mb-sig-filter") == "an"
    assert pg.is_checked("#mb-ausnahme-filter")
    assert pg.input_value("#mb-smime-filter") == ""
    assert pg.inner_text("#mb-filter-knopf").startswith("Filter (2)")
    # Aktive gemerkte Filter klappen den Bereich auf — sonst wirkten sie unbemerkt.
    assert pg.is_visible("#mb-sig-filter")
    # Zurücksetzen wirkt ebenso über das Neuladen hinaus.
    pg.select_option("#mb-sig-filter", "")
    pg.uncheck("#mb-ausnahme-filter")
    pg.reload()
    pg.wait_for_load_state("networkidle")
    assert pg.input_value("#mb-sig-filter") == ""
    assert not pg.is_checked("#mb-ausnahme-filter")
    pg.context.close()


def test_gruppenregel_beschriftung_auf_hoehe_der_auswahl_schmal(seite):
    """393 px: Ist die Add-in-Liste („▶ Alle“) aufgeklappt, stand die Beschriftung
    „Add-in-Auswahl“ mittig neben dem ganzen Block statt neben ihrer Auswahl."""
    pg = seite("/mailboxes", breite=393)
    pg.wait_for_load_state("networkidle")
    pg.check("#adv-cb-einstellungen")
    pg.evaluate("""() => {
      _groups = {'UserMBX': ['a']};
      _customPolicies = [{condition_type: 'group', group_name: 'UserMBX', vorlagen: {addin: '*'}}];
      _renderCustomPoliciesTable();
      document.querySelectorAll('.cpol-karte details').forEach(d => d.open = true); }""")
    m = pg.evaluate("""() => Array.from(document.querySelectorAll('.cpol-karte .cpol-zeile'))
        .filter(z => z.offsetParent && z.querySelector('select')).map(z => {
          const l = z.querySelector(':scope > label').getBoundingClientRect();
          const s = z.querySelector('select').getBoundingClientRect();
          return [z.dataset.slot, Math.round((l.top + l.bottom) / 2 - (s.top + s.bottom) / 2)]; })""")
    assert any(slot == "addin" for slot, _ in m), m
    for slot, abstand in m:
        assert abs(abstand) <= 4, m
    pg.context.close()


@pytest.mark.parametrize("breite", [1280, 393])
def test_vorlagen_importieren_mit_auswahl(seite, monkeypatch, tmp_path, breite):
    """Import: Paket prüfen, vorhandene Vorlage wird per Vorgabe
    umbenannt statt überschrieben, fehlerhafte ist nicht wählbar, Ergebnis am Ort."""
    import io
    import json
    import zipfile
    import config
    import signature_engine
    (tmp_path / "signature.html").write_text("<p>Standard</p>", encoding="utf-8")
    (tmp_path / "Kompakt.html").write_text("ALT", encoding="utf-8")
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    signature_engine._reload_env()
    paket = io.BytesIO()
    with zipfile.ZipFile(paket, "w") as z:
        z.writestr("templates/Kompakt.html", "<p>NEU</p>")
        z.writestr("templates/Neu.html", "<p>{{ user.displayName }}</p>")
        z.writestr("templates/Neu.meta.json", json.dumps({"version": 1, "kind": "banner", "blocks": []}))
        z.writestr("templates/Kaputt.html", "{% if %}")
        z.writestr("templates/sub/x.html", "x")
    datei = tmp_path.parent / f"paket-{breite}.zip"
    datei.write_bytes(paket.getvalue())
    pg = seite("/template?name=default", breite=breite)
    pg.click("#weitere-aktionen > summary")
    pg.click("#import-knopf")
    pg.set_input_files("#import-dateien", str(datei))
    pg.wait_for_selector("#import-tbody tr")
    zeilen = pg.evaluate("""() => Array.from(document.querySelectorAll('#import-tbody tr')).map(tr => ({
        name: tr.dataset.name, an: tr.querySelector('.import-an').checked,
        aus: tr.querySelector('.import-an').disabled,
        aktion: (tr.querySelector('.import-aktion') || {}).value || null,
        ziel: (tr.querySelector('.import-ziel') || {}).value || null}))""")
    z = {r["name"]: r for r in zeilen}
    assert z["Kaputt"]["aus"] and not z["Kaputt"]["an"]
    assert z["Kompakt"]["aktion"] == "umbenennen" and z["Kompakt"]["ziel"] == "Kompakt-2"
    assert z["Neu"]["an"] and z["Neu"]["aktion"] is None
    assert "Unterordner" in pg.inner_text("#import-uebersprungen")
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    pg.click("#import-los")
    pg.wait_for_function("document.getElementById('import-ergebnis').textContent.includes('Importiert')")
    assert (tmp_path / "Kompakt.html").read_text() == "ALT"
    assert (tmp_path / "Kompakt-2.html").read_text() == "<p>NEU</p>"
    assert json.loads((tmp_path / "Neu.meta.json").read_text())["kind"] == "banner"
    assert not (tmp_path / "Kaputt.html").exists()
    pg.context.close()


def test_vorlagen_exportieren_als_zip(seite, monkeypatch, tmp_path):
    import io
    import zipfile
    import config
    import signature_engine
    (tmp_path / "signature.html").write_text("<p>Standard</p>", encoding="utf-8")
    (tmp_path / "Kompakt.html").write_text("<p>K</p>", encoding="utf-8")
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    signature_engine._reload_env()
    pg = seite("/template?name=default", breite=1280)
    pg.click("#weitere-aktionen > summary")
    pg.click("#export-knopf")
    pg.click("#export-modal button:has-text('Keine')")
    pg.check("#export-liste .export-an[value='Kompakt']")
    with pg.expect_download() as dl:
        pg.click("#export-los")
    pfad = dl.value.path()
    with zipfile.ZipFile(io.BytesIO(open(pfad, "rb").read())) as zf:
        assert sorted(zf.namelist()) == ["LIESMICH.txt", "templates/Kompakt.html"]
    pg.wait_for_function("document.getElementById('export-stand').textContent.includes('1 Vorlage')")
    pg.context.close()


# Basis gegen Erweitert: was im einfachen Fall zu
# entscheiden ist, steht ohne den Schalter da; Technik erst mit ihm.
_BASIS_ERWEITERT = {
    "/settings/signature": (["website-url", "nosig-trigger", "nosig-behaelt", "kette-behaelt", "sign-internal-only",
                             "sent-items", "antwort-letztes-wort"],
                            ["fallback", "loop-header", "sig-image-mode", "skip-duplicate-sig",
                             "skip-sig-in-thread", "intern-vor-antwort"], "einstellungen"),
    "/settings/smime": (["auto-enroll-weg", "smime-key-encrypt", "smime-signing-enabled", "portal-enabled"],
                        ["crl-check", "kv-url", "enc-trigger", "nodigsig-trigger", "smime-schluesseltyp",
                         "smime-tag-encrypted", "smime-rules-btn", "trust-ms-roots", "smime-ereignisse"], "einstellungen"),
    "/settings": (["notif-search-input", "daily-report-time", "gateway-name"], ["notif-mailbox", "notify-smime", "notify-startup"], "einstellungen"),
    "/settings/routing": (["hybrid-postfaecher", "ausnahme-btn", "direkt-aktiv", "acl-enabled"], ["exo-erkennung", "smtp-pfx", "hosts-text"], "einstellungen"),
    "/settings/betrieb": (["upd-check-btn", "maintenance-toggle", "logging-btn"], ["upd-channel", "log-level", "vertraute-proxys-feld"], "einstellungen"),
}


@pytest.mark.parametrize("url", list(_BASIS_ERWEITERT))
def test_basis_und_erweitert(seite, url, monkeypatch):
    import settings_store
    # Mit einer Regel oder einem Zielserver entfällt „Ausnahme anlegen“: Der Test setzt den leeren Stand selbst.
    for k, leer in (("DOMAIN_ROUTES", {}), ("TENANT_ROUTES", {}), ("RELAY_TARGETS", {}), ("EXTERN_ROUTE", "")):
        monkeypatch.setitem(settings_store._data, k, leer)
    basis, erweitert, adv = _BASIS_ERWEITERT[url]
    pg = seite(url, breite=1280)
    pg.wait_for_load_state("domcontentloaded")
    pg.evaluate(f"() => {{ try {{ localStorage.removeItem('advsec_{adv}'); }} catch (e) {{}} _initAdv('{adv}'); }}")
    sichtbar = lambda i: pg.evaluate(f"() => {{ const e = document.getElementById('{i}'); return !!(e && e.getClientRects().length); }}")
    assert [i for i in basis if not sichtbar(i)] == [], "fehlt in der Basis"
    assert [i for i in erweitert if sichtbar(i)] == [], "gehört unter Erweitert"
    pg.check(f"#adv-cb-{adv}")
    assert [i for i in erweitert if not sichtbar(i)] == [], "mit Schalter nicht zu sehen"
    pg.context.close()


def test_ews_zugriffsbereich_zugeklappt_bis_eingerichtet(seite):
    """Zustand ausdrücklich setzen: Andere Tests (test_ews_bereich) tragen einen
    Domänencontroller in dieselben Einstellungen ein."""
    import settings_store
    vorher = {k: settings_store.get(k) for k in ("EWS_LDAP_SERVER", "EWS_BEREICH_AUTO")}
    offen = "() => { const d = document.getElementById('ews-bereich'); return d && d.tagName === 'DETAILS' ? d.open : null; }"
    try:
        settings_store.update({"EWS_LDAP_SERVER": "", "EWS_BEREICH_AUTO": False})
        pg = seite("/settings/exchange-lokal", breite=1280)
        pg.wait_for_load_state("domcontentloaded")
        assert pg.evaluate(offen) is False
        pg.context.close()
        settings_store.update({"EWS_LDAP_SERVER": "dc.firma.at"})
        pg = seite("/settings/exchange-lokal", breite=1280)
        pg.wait_for_load_state("domcontentloaded")
        assert pg.evaluate(offen) is True               # eingerichtet: offen
        pg.context.close()
    finally:
        setze(settings_store, vorher)


def test_uebersicht_zeigt_nur_zeilen_die_hier_gelten(seite):
    """Zeilen für Funktionen, die nicht an sind, entfallen (sie stünden überall
    auf 0); die Spalte „Vorjahr“ ebenso. Schutzzeilen bleiben."""
    import settings_store
    import stats
    schluessel = ("SETUP_COMPLETE", "ADDIN_ENABLED", "MAILBOX_CONFIG", "REINJECT_MODE",
                  "ANTWORT_LETZTES_WORT")
    vorher = {k: settings_store.get(k) for k in schluessel}
    alt_period = stats.get_period
    zeilen = """() => Array.from(document.querySelectorAll('table tbody tr td:first-child')).map(t => t.textContent.trim())"""
    try:
        setze(settings_store, {"SETUP_COMPLETE": True, "ADDIN_ENABLED": False,
                               "MAILBOX_CONFIG": {}, "REINJECT_MODE": "smtp",
                               "ANTWORT_LETZTES_WORT": "add-in"})
        stats.get_period = lambda *a: {}
        pg = seite("/", breite=1280)
        pg.wait_for_load_state("domcontentloaded")
        z = pg.evaluate(zeilen)
        assert "davon doppelte Signatur verhindert\xa0ⓘ" in z and "Verarbeitet" in z and "Fehler (Gateway)" in z
        # v1.12.149: Graph sendMail nur in Graph-Modi, Key Vault nur mit Vault
        for weg in ("S/MIME signiert", "Add-in-Signatur ersetzt", "Abwesenheitsantworten (Gateway)",
                    "Graph sendMail (zugestellt)", "davon über Key Vault"):
            assert weg not in z, weg
        assert pg.evaluate("() => !document.querySelector('th.col-py').getClientRects().length")
        assert pg.evaluate("groesseMb(15151.6)") == "14,8 GB" and pg.evaluate("groesseMb(512)") == "512 MB"
        assert pg.evaluate("groesseMb(376 / 1024)") == "376 KB"
        pg.context.close()
        # Funktion an → Zeilen da; Vorjahr mit Daten → Spalte da
        setze(settings_store, {"ADDIN_ENABLED": True, "REINJECT_MODE": "graph_plus",
                               "MAILBOX_CONFIG": {"x": {"smime": True}},
                               "ANTWORT_LETZTES_WORT": "gateway"})
        from datetime import datetime as _dt
        stats.get_period = lambda jahr, monat=None: {"processed": 3} if jahr < _dt.now().year or monat else {}
        pg = seite("/", breite=1280)
        pg.wait_for_load_state("domcontentloaded")
        z = pg.evaluate(zeilen)
        for da in ("S/MIME signiert", "Add-in-Signatur ersetzt", "Abwesenheitsantworten (Gateway)",
                   "Graph sendMail (zugestellt)"):
            assert da in z, da
        assert pg.evaluate("() => !!document.querySelector('th.col-py').getClientRects().length")
        pg.context.close()
    finally:
        stats.get_period = alt_period
        setze(settings_store, vorher)


def test_self_vorschau_fuehrt_kein_skript_aus(browser, server):
    """/self setzt die gerenderte Signatur nicht per innerHTML in die Seite: Da
    Vorlagen auch aus Paketen importiert werden, liefe ein <img onerror=…> darin
    im Ursprung der Oberfläche. Stattdessen im abgeschotteten Rahmen
    (sig_preview.js, sandbox ohne allow-scripts)."""
    ctx, pg = _self_seite(browser, server, _self_kontext(), 393, [])
    boese = '<p class="sig-test">SIG</p><img src="x" onerror="window.top.__xss=(window.top.__xss||0)+1">'
    pg.unroute("**/api/self/preview*")
    pg.route("**/api/self/preview*", lambda r: r.fulfill(json={
        "ok": True, "oof_html": "<p>OOF</p>" + boese, "sig_html": boese, "banner_html": "", "disclaimer_html": "",
        "neu": {"html": boese}, "antwort": {"html": boese}}))
    pg.reload(wait_until="domcontentloaded")
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=10000)
    pg.click("#r-sig")
    _vorschau_enthaelt(pg, "#sig-vorschau", "SIG")          # gleich, ob im Rahmen oder in der Seite
    pg.wait_for_timeout(800)
    assert pg.evaluate("window.__xss || 0") == 0
    ctx.close()



def test_ohne_gemerkten_filter_bleibt_der_bereich_zu(seite):
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_load_state("networkidle")
    assert not pg.is_visible("#mb-sig-filter")
    pg.context.close()


def _png(breite, hoehe, rgba=False, rauschen=True):
    """Kleiner PNG-Kodierer (kein Pillow in der Testumgebung)."""
    import os
    import struct
    import zlib
    kanaele = 4 if rgba else 3
    zeilen = bytearray()
    for y in range(hoehe):
        zeilen.append(0)
        if rauschen:
            zeilen += os.urandom(breite * kanaele)
        else:
            px = bytes([30, 80, 160, 0 if (y // 20) % 2 else 255][:kanaele])
            zeilen += px * breite

    def chunk(typ, daten):
        return struct.pack(">I", len(daten)) + typ + daten + struct.pack(">I", zlib.crc32(typ + daten) & 0xffffffff)
    kopf = struct.pack(">IIBBBBB", breite, hoehe, 8, 6 if rgba else 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", kopf)
            + chunk(b"IDAT", zlib.compress(bytes(zeilen), 6)) + chunk(b"IEND", b""))


@pytest.mark.parametrize("art", ["foto", "transparent"])
def test_baukasten_verkleinert_hochgeladene_bilder(seite, monkeypatch, tmp_path, art):
    """Der Baukasten verkleinert hochgeladene Bilder selbst, statt große
    abzulehnen und Handarbeit zu verlangen: doppelte Anzeigebreite,
    Foto → JPG, Transparenz → PNG."""
    import json
    import config
    import signature_engine
    (tmp_path / "bild.html").write_text("<p>x</p>", encoding="utf-8")
    (tmp_path / "bild.meta.json").write_text(json.dumps({
        "version": 1, "kind": "signatur", "global": {},
        "blocks": [{"id": "1", "type": "logo", "url": "", "width": 150}]}), encoding="utf-8")
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    signature_engine._reload_env()
    if art == "foto":
        daten, name = _png(1600, 800), "logo.png"            # ~3,8 MB Rauschen
    else:
        daten, name = _png(900, 300, rgba=True, rauschen=False), "logo.png"
    pg = seite("/template?name=bild", breite=1280)
    pg.wait_for_selector(".block-card")
    pg.locator(".block-card").first.locator(".block-type-badge").click()
    pg.set_input_files(".block-card input[type=file][data-bid]",
                       files=[{"name": name, "mimeType": "image/png", "buffer": daten}])
    pg.wait_for_function("(document.querySelector('[data-bild-hinweis]') || {}).textContent"
                         " && document.querySelector('[data-bild-hinweis]').textContent.includes('Verkleinert')",
                         timeout=15000)
    m = pg.evaluate("""async () => { const u = document.querySelector('.block-card img[src^="data:"]').src;
        const i = new Image(); await new Promise(r => { i.onload = r; i.src = u; });
        return {typ: u.slice(5, u.indexOf(';')), breite: i.naturalWidth, hoehe: i.naturalHeight, laenge: u.length}; }""")
    assert m["breite"] == 300, m                          # 2 × Anzeigebreite 150
    assert m["typ"] == ("image/jpeg" if art == "foto" else "image/png"), m
    assert m["laenge"] < 512 * 1024 * 4 / 3, m
    pg.context.close()


@pytest.mark.parametrize("breite", [320, 393])
def test_zeitraum_je_zeile_datum_und_uhrzeit(browser, breite):
    """Abwesenheit, Zeitraum mit Uhrzeit (schmal wie Outlook iOS): je Zeile
    „Von: Datum + Uhrzeit“ und „Bis: Datum + Uhrzeit“, Beschriftungen bündig;
    die Bis-Uhrzeit rutscht nicht allein in die nächste Zeile. Gemessen am
    Baustein selbst, mit der Beschriftungsregel von self.html."""
    from test_zeitraum_felder import baustein
    html = ("<style>body{margin:0;padding:16px;font:16px sans-serif}"
            "label{display:block;font-size:13px;margin:10px 0 4px}</style>"
            + baustein("von", "bis"))
    ctx = browser.new_context(viewport={"width": breite, "height": 600})
    pg = ctx.new_page()
    try:
        pg.set_content(html)
        pg.evaluate("['von-zeit-box','bis-zeit-box'].forEach(i => document.getElementById(i).hidden = false)")
        box = {s: pg.locator(s).bounding_box() for s in
               ("label[for=von]", "#von", "#von-zeit", "label[for=bis]", "#bis", "#bis-zeit")}
        mitte = {s: b["y"] + b["height"] / 2 for s, b in box.items()}
        for feld in ("von", "bis"):
            assert abs(mitte[f"#{feld}"] - mitte[f"#{feld}-zeit"]) < 4, (feld, box)
            assert abs(mitte[f"label[for={feld}]"] - mitte[f"#{feld}"]) < 6, (feld, box)
        assert box["#bis"]["y"] >= box["#von"]["y"] + box["#von"]["height"], box
        assert abs(box["label[for=von]"]["x"] - box["label[for=bis]"]["x"]) < 1, box
        assert abs(box["#von"]["x"] - box["#bis"]["x"]) < 1, box
        rechts = max(b["x"] + b["width"] for b in box.values())
        assert rechts <= breite - 16 + 1, f"ragt über den Rand: {rechts} > {breite - 16}"
    finally:
        ctx.close()


# ── Links in Vorschauen: neuer Tab, Sandbox bleibt dicht ────────────────────

def test_vorschau_zeigt_auch_die_letzte_zeile(seite):
    """Beginnt die Vorlage mit einem Absatz, zählte dessen Außenabstand nicht zur Höhe: Die letzte Zeile war abgeschnitten."""
    pg = seite("/richtlinienergebnis")
    pg.evaluate("""() => { const b = document.createElement('div'); b.id = 'hoehenprobe'; document.body.appendChild(b);
        sigVorschau(b, '<p style="margin:40px 0 0">Oben</p>' + '<p style="margin:0">Zeile</p>'.repeat(8)); }""")
    pg.wait_for_function("() => parseInt(document.querySelector('#hoehenprobe iframe').style.height) > 60")
    masse = pg.evaluate("""() => { const d = document.querySelector('#hoehenprobe iframe'); const p = d.contentDocument.body.lastElementChild;
        return [p.getBoundingClientRect().bottom, d.clientHeight]; }""")
    assert masse[0] <= masse[1], masse


def test_vorschau_links_oeffnen_im_neuen_tab(seite):
    """Klick auf einen http-Link in der Vorschau öffnet einen neuen Tab (vorher:
    Navigation im Rahmen); ein javascript:-Link öffnet nichts und führt nichts aus.
    Zweiter Rahmen wie im Notbetrieb: ohne Ursprung, Inhalt vom Server mit
    INHALT_CSP (base-uri 'none'!) und <base target="_blank">."""
    import notbetrieb_lesen as nl
    pg = seite("/preview", breite=1280)
    ctx = pg.context
    ctx.route("https://ziel.example/**", lambda r: r.fulfill(body="<p>Ziel</p>", content_type="text/html"))
    ctx.route("**/probe-notbetrieb", lambda r: r.fulfill(
        body=nl.mit_neuem_tab('<html><head></head><body><a id="nb" href="https://ziel.example/nb">nb</a>'
                              '<a id="js" href="javascript:top.__xss=1">js</a></body></html>'),
        content_type="text/html",
        headers={"Content-Security-Policy": nl.INHALT_CSP}))
    pg.evaluate("""() => {
      const box = document.createElement('div'); box.id = 'probe-vorschau'; document.body.prepend(box);
      sigVorschau(box, '<a id="l" href="https://ziel.example/sig">sig</a> '
                     + '<a id="js" target="_top" href="javascript:top.__xss=1">js</a>');
      const nb = document.createElement('div'); nb.innerHTML =
        '<iframe id="nb-rahmen" sandbox="allow-popups allow-popups-to-escape-sandbox" src="/probe-notbetrieb"></iframe>';
      document.body.prepend(nb);
    }""")
    rahmen = pg.frame_locator("#probe-vorschau iframe")
    pg.wait_for_function("() => { const f = document.querySelector('#probe-vorschau iframe');"
                         " return f && f.contentDocument && f.contentDocument.querySelector('#l[target=\"_blank\"]'); }")
    with ctx.expect_page(timeout=5000) as neu:
        rahmen.locator("#l").click()
    assert neu.value.url == "https://ziel.example/sig"
    neu.value.close()
    seiten = len(ctx.pages)
    rahmen.locator("#js").click()
    pg.wait_for_timeout(600)
    assert len(ctx.pages) == seiten and pg.evaluate("window.__xss || 0") == 0
    # Notbetrieb-Weg
    nb = pg.frame_locator("#nb-rahmen")
    with ctx.expect_page(timeout=5000) as neu:
        nb.locator("#nb").click()
    assert neu.value.url == "https://ziel.example/nb"
    neu.value.close()
    ctx.close()


# ── Mail-Protokoll: einzeilig, Spaltenbreite ziehbar und gemerkt ────────────

def test_mail_protokoll_einzeilig_und_spalten_ziehbar(seite):
    """Kein Umbruch im Absender („max.mustermann@bei / spiel.at“): jede Zeile
    gleich hoch (einzeilig), Langes gekürzt mit
    vollem Text im title; die Absenderspalte lässt sich ziehen, die Breite gilt
    nach dem Neuladen weiter (localStorage)."""
    lang = "max.mustermann.mit.einem.sehr.langen.namen@beispiel-firma-mit-langem-namen.example"
    an = ", ".join(f"empfaenger{i}.mit.langer.adresse@firma.at" for i in range(6))
    events = [
        {"ts": "2026-01-02T10:00:00Z", "sender": lang, "recipients": an.split(", "),
         "subject": "Ein sehr langer Betreff " * 8, "error": "Zustellung fehlgeschlagen: " + "x" * 120,
         "action": "signed", "processing_ms": 12},
        {"ts": "2026-01-02T10:01:00Z", "sender": "a@firma.at", "recipients": ["b@firma.at"],
         "subject": "kurz", "action": "signed", "processing_ms": 3},
        {"ts": "2026-01-02T10:02:00Z", "sender": "c@firma.at", "recipients": [], "subject": "",
         "action": "passthrough", "processing_ms": 1},
    ]

    def oeffnen(pg):
        pg.wait_for_selector("#mail-zeilen tr:nth-child(3)")

    pg = seite("/mails", breite=1280, vorher=lambda pg: pg.route("**/api/audit/suche*", lambda r: r.fulfill(
        json={"events": events, "gesamt": 3, "weiter": "", "durchsucht_ab": ""})))
    oeffnen(pg)
    hoehen = pg.evaluate("() => [...document.querySelectorAll('#mail-zeilen tr')]"
                         ".map(tr => tr.getBoundingClientRect().height)")
    assert max(hoehen) <= min(hoehen) + 2, f"Zeilen unterschiedlich hoch (Umbruch?): {hoehen}"
    zelle = pg.evaluate("""() => { const td = document.querySelector('#mail-zeilen tr td:nth-child(3)');
      return {gekuerzt: td.scrollWidth > td.clientWidth, title: td.title}; }""")
    assert zelle["gekuerzt"] and zelle["title"] == lang
    assert pg.get_attribute("#mail-zeilen tr td:nth-child(4)", "title") == an

    th = "#mail-tabelle th[data-spalte=absender]"
    vorher = pg.evaluate(f"() => document.querySelector('{th}').getBoundingClientRect().width")
    griff = pg.locator(f"{th} .spalten-griff").bounding_box()
    pg.mouse.move(griff["x"] + griff["width"] / 2, griff["y"] + griff["height"] / 2)
    pg.mouse.down()
    pg.mouse.move(griff["x"] + 140, griff["y"] + griff["height"] / 2, steps=6)
    pg.mouse.up()
    nachher = pg.evaluate(f"() => document.querySelector('{th}').getBoundingClientRect().width")
    assert nachher >= vorher + 100, (vorher, nachher)
    gemerkt = pg.evaluate("() => JSON.parse(localStorage.getItem('protokollSpalten:mail-protokoll'))")
    assert abs(gemerkt["absender"] - nachher) <= 2

    pg.reload(wait_until="domcontentloaded")
    oeffnen(pg)
    wieder = pg.evaluate(f"() => document.querySelector('{th}').getBoundingClientRect().width")
    assert abs(wieder - nachher) <= 2, (nachher, wieder)
    hoehen = pg.evaluate("() => [...document.querySelectorAll('#mail-zeilen tr')]"
                         ".map(tr => tr.getBoundingClientRect().height)")
    assert max(hoehen) <= min(hoehen) + 2, hoehen
    pg.context.close()


# ── Übersicht: Zahlentabelle eingeklappt, Diagramme „Heute …“ ───────────────

def _uebersicht(seite, monkeypatch, verteilung, smime_im_jahr=True):
    import heute_verteilung
    import settings_store
    import stats
    echte_periode = stats.get_period
    if smime_im_jahr:                                   # sonst gibt es nichts einzuklappen
        monkeypatch.setattr(stats, "get_period", lambda *a: (
            {**echte_periode(*a), "smime_signed": 1} if len(a) == 1 else echte_periode(*a)))
    else:
        # Ausdrücklich null: Die echten Zähler teilen sich alle Tests eines
        # Laufs; ein paralleler Test könnte sonst eine einklappbare Zeile
        # erzeugen.
        def _alles_null(*a):
            d = echte_periode(*a)
            return {k: (0 if isinstance(v, (int, float)) else v) for k, v in d.items()} \
                if isinstance(d, dict) else d
        monkeypatch.setattr(stats, "get_period", _alles_null)
    fest = {"SETUP_COMPLETE": True}
    if not smime_im_jahr:
        # Die Zeilen erscheinen auch bei einem Postfach mit S/MIME oder einem vorhandenen Zertifikat, und der
        # Datenordner gehört allen parallelen Tests: beides hier ausdrücklich leer.
        import smime_store
        fest["MAILBOX_CONFIG"] = {}
        monkeypatch.setattr(smime_store, "list_certs", lambda: [])
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: fest[k] if k in fest else echt(k, *a, **kw))
    monkeypatch.setattr(heute_verteilung, "verteilung", lambda datum=None: verteilung)
    return seite("/", breite=1280)


def _teile(stuecke, zahlen):
    summe, start, aus = sum(zahlen), 0.0, []
    for (k, b, a), n in zip(stuecke, zahlen):
        anteil = 100.0 * n / summe if summe else 0.0
        aus.append({"schluessel": k, "beschriftung": b, "aktion": ",".join(a), "anzahl": n,
                    "anteil": anteil, "start": start})
        start += anteil
    return {"summe": summe, "teile": aus}


def test_uebersicht_eingeklappt_und_diagramme(seite, monkeypatch):
    import heute_verteilung as hv
    v = {"datum": "2026-01-02", "gesendet": _teile(hv.GESENDET, [2, 3, 0, 5, 0]),
         "empfangen": _teile(hv.EMPFANGEN, [0, 0])}
    pg = _uebersicht(seite, monkeypatch, v)
    pg.evaluate("() => { try { localStorage.removeItem('uebersichtAlleZeilen'); } catch (e) {} }")
    pg.reload(wait_until="domcontentloaded")
    # eingeklappt: nur immer-Zeilen sichtbar
    sichtbar = pg.evaluate("""() => [...document.querySelectorAll('#kz-tabelle tbody tr')]
        .filter(tr => tr.offsetParent !== null).map(tr => tr.cells[0].innerText.trim())""")
    assert "Verarbeitet" in sichtbar and "Fehler (Gateway)" in sichtbar
    assert "S/MIME signiert" in sichtbar and "S/MIME verschlüsselt" in sichtbar
    # Die Schutzzahlen bleiben mit ihrer Bezugsgröße sichtbar, ihre Einzelzeilen nicht.
    selbst = next(z for z in sichtbar if z.startswith("Selbstprüfung"))
    assert "geprüft" in selbst and "ohne Ergebnis" in selbst and "verhindert" in selbst
    assert not [z for z in sichtbar if z.startswith("Antworten in Ketten")]
    assert pg.evaluate("() => document.querySelectorAll('#kz-tabelle tr.kz-mehr').length") > 0
    assert all(pg.evaluate("() => [...document.querySelectorAll('#kz-tabelle tr.kz-mehr')].map(tr => tr.offsetParent === null)"))
    pg.click("#kz-alle-btn")
    assert pg.inner_text("#kz-alle-btn") == "Weniger Zeilen"
    assert not any(pg.evaluate("() => [...document.querySelectorAll('#kz-tabelle tr.kz-mehr:not(.kz-hilfe-zeile)')].map(tr => tr.offsetParent === null)"))
    pg.reload(wait_until="domcontentloaded")                    # Zustand gemerkt
    assert pg.inner_text("#kz-alle-btn") == "Weniger Zeilen"
    # Diagramm gesendet: 3 Stücke (Nullen ohne Bogen), Legende mit Zahlen, Summe
    karte = '[data-diagramm="Heute gesendet"]'
    assert pg.locator(f"{karte} circle.donut-teil").count() == 3
    # Farbe je Stück aus dem Stylesheet (data-teil), nicht schwarz/leer
    assert pg.evaluate(f"""() => [...document.querySelectorAll('{karte} circle.donut-teil')]
        .every(c => getComputedStyle(c).stroke !== 'none' && getComputedStyle(c).stroke !== 'rgb(0, 0, 0)')""")
    assert pg.text_content(f"{karte} .donut-summe") == "10"
    assert pg.inner_text(f'{karte} strong[data-teil="signatur"]') == "5"
    # empfangen: leerer Zustand statt leerer Torte
    assert pg.locator('[data-diagramm="Heute empfangen (nur S/MIME)"] svg').count() == 0
    assert "keine S/MIME-Mail" in pg.inner_text('[data-diagramm="Heute empfangen (nur S/MIME)"]')
    # Klick auf ein Stück führt zu „Mails“, gefiltert auf genau diese Aktionen
    anfragen = []
    pg.route("**/api/audit/suche*", lambda r: (anfragen.append(r.request.url),
                                               r.fulfill(json={"events": [], "gesamt": 0, "weiter": "", "durchsucht_ab": ""})))
    # Auf den Bogen klicken, nicht in die Mitte: „verschlüsselt“ beginnt bei 12 Uhr
    # (20 % → 0°…72°), Punkt bei 18° auf dem Ring (viewBox 42, Radius 15.915).
    import math
    # Die Seite baut sich unter Last noch um (Zahlen, Diagramme laden nach): Position erst nehmen, wenn sie
    # zweimal hintereinander gleich ist — sonst trifft der Klick danebenliegende Pixel.
    pg.locator(f"{karte} svg.donut").scroll_into_view_if_needed()
    box = pg.locator(f"{karte} svg.donut").bounding_box()
    for _ in range(40):
        pg.wait_for_timeout(100)
        neu = pg.locator(f"{karte} svg.donut").bounding_box()
        if neu == box:
            break
        box = neu
    s = box["width"] / 42
    x, y = 21 + 15.915 * math.sin(math.radians(18)), 21 - 15.915 * math.cos(math.radians(18))
    pg.mouse.click(box["x"] + x * s, box["y"] + y * s)
    pg.wait_for_url("**/mails?**")
    pg.wait_for_function("() => document.getElementById('mail-zeilen').children.length > 0")
    assert "ergebnis=smime_encrypted%2Csmime_signiert_verschluesselt" in anfragen[-1]
    assert "von=2026-01-02&bis=2026-01-02" in anfragen[-1]
    assert pg.input_value("#mail-ergebnis") == "smime_encrypted,smime_signiert_verschluesselt"
    pg.context.close()


def test_uebersicht_ohne_smime_zeigt_keine_smime_zeilen(seite, monkeypatch):
    import heute_verteilung as hv
    v = {"datum": "2026-01-02", "gesendet": _teile(hv.GESENDET, [0] * 5),
         "empfangen": _teile(hv.EMPFANGEN, [0, 0])}
    pg = _uebersicht(seite, monkeypatch, v, smime_im_jahr=False)
    # Die Einzelzeilen der Schutzzahlen gibt es immer, der Knopf hat also immer etwas aufzuklappen.
    assert pg.locator("#kz-tabelle tr", has_text="S/MIME signiert").count() == 0
    assert pg.is_visible("#kz-alle-btn") and pg.is_visible("#kz-selbst")
    pg.click("#kz-alle-btn")
    assert pg.locator("#kz-tabelle tr", has_text="Empfänger-Bilanz: geprüfte Mails").is_visible()
    assert "keine Mail gesendet" in pg.inner_text('[data-diagramm="Heute gesendet"]')
    pg.context.close()


def test_uebersicht_diagramme_mobil_ohne_quer_scrollen(seite, monkeypatch):
    import heute_verteilung as hv
    v = {"datum": "2026-01-02", "gesendet": _teile(hv.GESENDET, [2, 3, 1, 5, 1]),
         "empfangen": _teile(hv.EMPFANGEN, [4, 7])}
    import settings_store
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: True if k == "SETUP_COMPLETE" else echt(k, *a, **kw))
    monkeypatch.setattr(hv, "verteilung", lambda datum=None: v)
    pg = seite("/", breite=393)
    breiten = pg.evaluate("""() => [...document.querySelectorAll('.donut-karte')].map(k => {
        const r = k.getBoundingClientRect(); return [r.left, r.right, k.scrollWidth, k.clientWidth]; })""")
    assert len(breiten) == 2
    for links, rechts, sw, cw in breiten:
        assert links >= 0 and rechts <= 393 + 0.5 and sw <= cw + 1, breiten
    pg.context.close()


# ── Speicher-Hinweis verschiebt nichts in der Knopfzeile ─────────────────────

_COMMON_JS = Path(__file__).resolve().parent.parent / "app" / "webui" / "static" / "common.js"


def _wache_zeile(browser):
    ctx = browser.new_context(viewport={"width": 900, "height": 400})
    pg = ctx.new_page()
    pg.set_content(
        "<style>.actions{display:flex;flex-wrap:wrap;gap:12px;align-items:center}"
        ".speicher-hinweis{font-size:12px}</style>"
        '<input id="f" value="a">'
        '<div class="actions"><button id="b">Speichern</button>'
        '<button id="t">Verbindung testen</button><span id="erg">Verbunden — 4 Zone(n)</span></div>')
    pg.add_script_tag(path=str(_COMMON_JS))
    pg.evaluate("window._w = speicherWache('b', ['f'])")
    return ctx, pg


def test_speicher_hinweis_verschiebt_keine_nachbarn(browser):
    """Stünde „✓ gespeichert“ direkt hinter dem Knopf, schöbe Ein- und
    Ausblenden den Testknopf und dessen Ergebnis seitlich. Der Hinweis steht
    deshalb am Ende der Zeile."""
    ctx, pg = _wache_zeile(browser)
    try:
        vorher = {s: pg.locator(s).bounding_box()["x"] for s in ("#t", "#erg")}
        pg.fill("#f", "b")
        pg.evaluate("document.getElementById('f').dispatchEvent(new Event('input', {bubbles:true}))")
        pg.evaluate("window._w.erledigt()")
        assert pg.evaluate("document.querySelector('.speicher-hinweis').textContent.length") > 0
        nachher = {s: pg.locator(s).bounding_box()["x"] for s in ("#t", "#erg")}
        assert nachher == vorher, (vorher, nachher)
        assert pg.evaluate("document.querySelector('.actions').lastElementChild.classList.contains('speicher-hinweis')")
    finally:
        ctx.close()


def test_aenderung_waehrend_des_speicherns_bleibt_offen(browser):
    """Der Klick schickt „b“, während der Antwort tippt jemand „c“: Das ist nicht gespeichert, der Knopf bleibt
    bedienbar. Gleicht die Seite das Feld selbst an (kein input), gilt es als gespeichert."""
    ctx, pg = _wache_zeile(browser)
    try:
        frei = "!document.getElementById('b').disabled"
        hinweis = "document.querySelector('.speicher-hinweis').textContent"
        pg.fill("#f", "b")
        pg.click("#b")
        pg.fill("#f", "c")
        pg.evaluate("window._w.erledigt()")
        assert pg.evaluate(frei) and "noch nicht gespeichert" in pg.evaluate(hinweis)
        # Zurück auf den gesicherten Stand: nichts mehr offen
        pg.fill("#f", "b")
        assert not pg.evaluate(frei)
        pg.fill("#f", "geheim")
        pg.click("#b")
        pg.evaluate("document.getElementById('f').value = ''")
        pg.evaluate("window._w.erledigt()")
        assert not pg.evaluate(frei) and "✓" in pg.evaluate(hinweis)
    finally:
        ctx.close()


def test_entfernte_zeile_waehrend_des_speicherns_bleibt_offen(browser):
    """Bereich mit Zeilen: Entfernen löst kein input aus und muss trotzdem als Änderung zählen."""
    ctx = browser.new_context()
    pg = ctx.new_page()
    try:
        pg.set_content('<div id="k"><p><input id="f" value="a"></p><p><input value="z">'
                       '<button id="weg" onclick="this.parentNode.remove()">x</button></p></div>'
                       '<button id="b">Speichern</button>')
        pg.add_script_tag(path=str(_COMMON_JS))
        pg.evaluate("window._w = speicherWache('b', [], {container: '#k'})")
        pg.fill("#f", "b")
        pg.click("#b")
        pg.click("#weg")
        pg.evaluate("window._w.erledigt()")
        assert not pg.evaluate("document.getElementById('b').disabled")
    finally:
        ctx.close()


def _fenster_merkmale(browser, popup):
    ctx = browser.new_context(viewport={"width": 900, "height": 400})
    pg = ctx.new_page()
    pg.set_content("<p>x</p>")
    pg.add_script_tag(path=str(_COMMON_JS))
    pg.evaluate("window._args = null; window.open = (u, n, f) => { window._args = [u, n, f]; return {focus(){}}; }")
    pg.evaluate(f"fensterImKlick('w', {popup})")
    args = pg.evaluate("window._args")
    ctx.close()
    return args


def test_fenster_links_am_rand_nur_auf_wunsch(browser):
    """Erstanmeldung mit Anleitung: Das Anmeldefenster soll Anleitung und
    Einfügefeld nicht verdecken. Mit popup='links' sitzt es am linken Rand;
    popup=true (Gateway) bleibt ohne Lage, wie bisher."""
    links = _fenster_merkmale(browser, "'links'")
    assert links[0] == "about:blank" and links[1] == "w"
    assert links[2].startswith("width=520,height=700,left=") and ",top=" in links[2], links
    assert _fenster_merkmale(browser, "true")[2] == "width=520,height=700"
    assert _fenster_merkmale(browser, "false")[2] == ""


# ── Update: die Seite zeigt nach dem Abschluss den neuen Stand ───────────────

def test_nach_update_zeigt_seite_neue_version_ohne_neuladen(seite):
    """Nach „Update erfolgreich!“ und „Später“ dürfen nicht bis F5 die alte
    Fassung und „▲ Update verfügbar“ auf der Seite stehen."""
    pg = seite("/settings/betrieb", breite=1280)
    pg.evaluate("""() => {
      document.getElementById('upd-check-result').innerHTML = '▲ Update verfügbar: 9.9.9';
      _updShowSuccess({version_before: '1.0.0', version_after: '9.9.9', log: 'fertig'});
    }""")
    pg.click("#upd-modal-later")
    stand = pg.evaluate("""() => ({
      aktuell: document.getElementById('upd-current-version').textContent,
      nav: document.querySelector('.nav-version').textContent,
      weitere: [...document.querySelectorAll('#backup-dl-version, #ueber-version')].map(e => e.textContent),
      hinweis: document.getElementById('upd-check-result').textContent,
      knopf: document.getElementById('upd-btn').disabled,
      dialog: getComputedStyle(document.getElementById('upd-modal')).display})""")
    assert stand["dialog"] == "none", stand
    assert stand["aktuell"] == "9.9.9" and stand["nav"] == "v9.9.9", stand
    assert stand["weitere"] == ["v9.9.9", "v9.9.9"], stand
    assert "Update verfügbar" not in stand["hinweis"] and stand["knopf"] is True, stand


DOCKER_LOG = "→ Abruf\\n Container exo-signature-gateway Recreate\\n Container exo-signature-gateway Recreated\\n Container mta Started"


@pytest.mark.parametrize("weg, log, satz, aufklapper", [
    ("Fertiges Abbild geladen.", DOCKER_LOG, "Fertiges Abbild geladen.", True),
    ("", DOCKER_LOG, "Die neue Version läuft.", True),
    ("Fertiges Abbild geladen.", "", "Fertiges Abbild geladen.", False)])
def test_update_dialog_zeigt_keine_docker_zeilen(seite, weg, log, satz, aufklapper):
    """Oben Versionen und ein Satz; was Docker und git schreiben, steht nur im aufklappbaren Protokoll."""
    pg = seite("/settings/betrieb")
    pg.evaluate(f"_updShowSuccess({{version_before: '1.0.0', version_after: '9.9.9', weg: '{weg}', log: '{log}'}})")
    text = pg.inner_text("#upd-modal")
    assert satz in text and "9.9.9" in text and "Container" not in text, text
    assert pg.is_visible("#upd-modal-details summary") is aufklapper
    if aufklapper:
        pg.click("#upd-modal-details summary")
        assert "Container mta Started" in pg.inner_text("#upd-modal-log")
        assert "Container mta Started" in pg.evaluate("_updModalText"), "Kopieren nimmt weiter alles mit"


def test_debug_frist_steht_am_feld_und_folgt_dem_speichern(seite, monkeypatch):
    import settings_store
    monkeypatch.setitem(settings_store._data, "LOG_LEVEL", "DEBUG")
    monkeypatch.setitem(settings_store._data, "LOG_DEBUG_BIS", "2026-12-31T00:10:00+00:00")
    pg = seite("/settings/betrieb")
    assert pg.text_content("#log-debug-bis").startswith("DEBUG läuft bis 31.12.")
    pg.evaluate("document.querySelectorAll('[data-adv]').forEach(e => e.style.display = '')")
    for stufe, text in (("INFO", ""), ("DEBUG", "DEBUG läuft jetzt 24 Stunden.")):
        pg.select_option("#log-level", stufe)
        with pg.expect_response("**/settings"):
            pg.click("#logging-btn")
        pg.wait_for_function("t => document.getElementById('log-debug-bis').textContent === t", arg=text)
        assert bool(settings_store.get("LOG_DEBUG_BIS")) is (stufe == "DEBUG")


# ── Ortszeit: der Helfer steht auf den Seiten bereit, die ihn rufen ──────────

@pytest.mark.parametrize("pfad", ["/", "/settings", "/settings/routing"])
def test_ortszeit_auf_der_seite(seite, pfad):
    """Die Zeitangaben dort laufen über ortszeit() aus base.html (vorher rohes
    UTC). Fehlt der Helfer, bricht die Anzeige mit ReferenceError ab."""
    pg = seite(pfad, breite=1280)
    fehler = []
    pg.on("pageerror", lambda e: fehler.append(str(e)))
    wert = pg.evaluate("() => typeof ortszeit === 'function' ? ortszeit('2026-12-02T23:53:00Z') : null")
    assert wert and re.fullmatch(r"\d\d\.\d\d\.\d{4}, \d\d:\d\d", wert), wert
    assert "UTC" not in pg.inner_text("body"), pfad
    assert not fehler, fehler


# ── Relay-Geräte: Beschriftung und Fehlermeldung, die beim Tippen geht ───────

def test_relay_meldung_verschwindet_beim_tippen(seite):
    """„Ohne Adresse geht es nicht.“ verschwindet, sobald das Feld ausgefüllt
    ist; das Bemerkungsfeld hat eine Beschriftung, nicht nur einen Platzhalter
    (dieselbe Form wie im Relay)."""
    pg = seite("/relay", breite=1280)
    assert pg.locator("label[for='neu-kommentar']").inner_text().strip() == "Name / Bemerkung"
    pg.click("#neu-oeffnen")
    pg.click("button[onclick^='geraetHinzufuegen']")
    box = pg.locator("#neu-result")
    box.wait_for(state="visible")
    assert "Adresse" in box.inner_text()
    pg.locator("#neu-ip").press_sequentially("10.99.0.5")
    box.wait_for(state="hidden", timeout=2000)
    # Erfolgs- oder Hinweismeldungen bleiben stehen — nur Fehler gehen.
    pg.evaluate("showAlert(document.getElementById('neu-result'), 'success', 'gespeichert')")
    pg.locator("#neu-kommentar").press_sequentially("x")
    assert pg.locator("#neu-result").is_visible()


def test_schluesseltyp_waehlbar_ec_gesperrt_mit_grund(seite):
    """Schlüsselstärke: Vorgabe RSA 3072; EC steht da, ist
    aber gesperrt und nennt den Grund, solange es nicht freigegeben ist. Das
    Speichern schickt den Typ mit."""
    import smime_schluessel
    pg = seite("/settings/smime", breite=1280, hoehe=900)
    gesendet = []
    pg.route("**/settings", lambda r: (gesendet.append(r.request.post_data_json),
                                       r.fulfill(json={"ok": True}))
             if r.request.method == "POST" else r.continue_())
    m = pg.evaluate("""() => Array.from(document.querySelectorAll('#smime-schluesseltyp option'))
        .map(o => ({wert: o.value, aus: o.disabled, gewaehlt: o.selected, text: o.textContent}))""")
    werte = {o["wert"]: o for o in m}
    assert werte["rsa3072"]["gewaehlt"] and not werte["rsa3072"]["aus"], m
    for name in smime_schluessel.TYPEN:
        if name not in smime_schluessel.FREIGEGEBEN:
            assert werte[name]["aus"] and "nicht freigegeben" in werte[name]["text"], m
    pg.check("#adv-cb-einstellungen")
    pg.select_option("#smime-schluesseltyp", "rsa2048")
    pg.click("#auto-enroll-btn")
    pg.wait_for_timeout(500)
    assert any(g and g.get("SMIME_SCHLUESSELTYP") == "rsa2048" for g in gesendet), gesendet


def test_update_seite_rueckmeldungen(seite):
    """Update & Backup: Kanalwechsel mit sichtbarer Rückmeldung, „Neuerungen
    in …“ nicht nur per ✕ zu schließen, während des Updates der angezeigte
    Kanalname statt „Kanal main“, Reiterleiste beginnt nicht mitten im Wort
    („MIME“)."""
    pg = seite("/settings/betrieb#upd-channel", breite=500, hoehe=800)
    pg.route("**/settings", lambda r: r.fulfill(json={"ok": True})
             if r.request.method == "POST" else r.continue_())
    pg.wait_for_timeout(300)
    # Reiterleiste: rastet auf den Anfang eines Reiters ein
    m = pg.evaluate("""() => { const ul = document.querySelector('.nav-sub-tabs');
      const b = ul.getBoundingClientRect().left - ul.scrollLeft;
      const starts = Array.from(ul.querySelectorAll('.nav-sub-tab')).map(a => a.getBoundingClientRect().left - b);
      return {links: ul.scrollLeft, starts, rollt: ul.scrollWidth > ul.clientWidth}; }""")
    assert m["rollt"] and m["links"] > 0, m                 # bei 500 px rollt die Leiste
    assert any(abs(m["links"] - x) <= 1 for x in m["starts"]), m
    # Kanal: bleibende Rückmeldung mit Namen
    pg.select_option("#upd-channel", "main")
    pg.wait_for_timeout(500)
    assert "Beta" in pg.locator("#upd-channel-result").inner_text()
    # Kanalname im Update-Status
    pg.evaluate("_updShowRunning('Kanal main: wird aktualisiert...')")
    assert "Beta" in pg.locator("#upd-status").inner_text()
    # Fehler: der Satz steht offen, das Protokoll eingeklappt darunter
    pg.evaluate("_updShowError('Läuft wieder mit v1.\\n\\nKanal main: x\\nTraceback')")
    offen = pg.locator("#upd-status").inner_text()
    assert "Läuft wieder mit v1." in offen and "Traceback" not in offen
    pg.click("#upd-status summary")
    assert "Kanal „Beta“: x" in pg.locator("#upd-status pre").inner_text()


def test_neustart_meldet_sich_und_laedt_nach_rueckkehr_neu(seite):
    """Nach „Jetzt neu starten“ in der TLS-Karte: Meldung am Ort, warten, bis der Dienst weg war und wieder
    antwortet, dann neu laden."""
    pg = seite("/setup#step-le", breite=1280, hoehe=900)
    zaehler = {"n": 0}
    pg.route("**/api/restart", lambda r: r.fulfill(json={"ok": True}))

    def whoami(r):
        zaehler["n"] += 1
        if zaehler["n"] <= 2:
            r.abort()                                     # Dienst kurz weg
        else:
            r.fulfill(json={"upn": "chefin@example.org", "role": "admin"})
    pg.route("**/api/whoami", whoami)
    pg.evaluate("""() => { window.NEUSTART_TAKT_MS = 50;
      document.getElementById('tls-neustart').hidden = false; }""")
    with pg.expect_navigation(timeout=15000):
        pg.click("#tls-neustart-btn")
        pg.wait_for_function("""() => /startet neu|läuft wieder/.test(
            document.getElementById('tls-neustart-text').textContent)""", timeout=5000)
    assert zaehler["n"] >= 3


def test_dns_provider_speichern_laesst_keinen_offenen_hinweis_stehen(seite):
    """Nach „Speichern“ der DNS-Anbieter-Daten darf „← noch nicht gespeichert“
    nicht stehen bleiben — käme das Leeren des Geheimnisfelds NACH wacheFertig,
    gälte es der Wache als neue Änderung."""
    import tls_acme_dns
    geheim = next(f["id"] for p in tls_acme_dns.katalog() if p["name"] == "ionos"
                  for f in p["felder"] if f["geheim"])
    pg = seite("/setup#step-le", breite=1280, hoehe=900)
    pg.route("**/settings", lambda r: r.fulfill(json={"ok": True})
             if r.request.method == "POST" else r.continue_())
    pg.evaluate("""() => { document.querySelectorAll('details').forEach(d => d.open = true); }""")
    pg.select_option("#dns01-provider", "ionos")
    pg.fill(f"#{geheim}", "geheimes-token-123")
    pg.click("#dns01-save-btn")
    pg.wait_for_timeout(600)
    m = pg.evaluate("""g => ({zustand: document.getElementById('dns01-save-result').dataset.zustand,
                              text: document.getElementById('dns01-save-result').textContent,
                              gesperrt: document.getElementById('dns01-save-btn').disabled,
                              wert: document.getElementById(g).value})""", geheim)
    assert m["wert"] == "" and m["zustand"] != "offen" and m["gesperrt"], m


@pytest.mark.parametrize("stand, art, text", [
    ({"automatisch": False, "grund": "DNS-01 von Hand", "fehler": "",
      "tun": "DNS-Provider eintragen oder bis 01.02.2027 von Hand erneuern.",
      "ablauf": "15.02.2027", "spaetestens": "01.02.2027", "tage": 14},
     "von_hand", "NICHT automatisch"),
    ({"automatisch": True, "grund": "", "tun": "", "fehler": "401 vom DNS-Provider",
      "ablauf": "15.02.2027", "spaetestens": "01.02.2027", "tage": 14},
     "fehler", "fehlgeschlagen"),
    ({"automatisch": True, "grund": "", "tun": "", "fehler": "",
      "ablauf": "15.02.2027", "spaetestens": "01.02.2027", "tage": 14},
     "automatisch", "automatisch erneuert"),
])
def test_tls_karte_sagt_ehrlich_ob_automatisch_erneuert_wird(seite, monkeypatch, tmp_path,
                                                            stand, art, text):
    """„Die Erneuerung erfolgt automatisch“ darf bei DNS-01 von Hand nicht
    stehen. Die Karte zeigt, was tls_erneuerung.stand() sagt."""
    import config
    import tls_erneuerung
    pem = tmp_path / "c.pem"
    pem.write_text("x")
    monkeypatch.setattr(config, "SMTP_TLS_CERT", str(pem))
    monkeypatch.setattr(tls_erneuerung, "stand", lambda cert=None: stand)
    pg = seite("/setup#step-le", breite=1280, hoehe=900)
    box = pg.locator("#tls-erneuerung")
    assert box.get_attribute("data-erneuerung") == art
    assert text in box.inner_text()
    if art != "automatisch":
        assert "erfolgt automatisch" not in box.inner_text()


def test_protokollkasten_hat_feste_leiste(seite):
    """Zeilen brechen nicht um; die waagerechte Leiste muss deshalb fest stehen.
    Chrome/Edge unter Windows 11 blenden Überlagerungs-Leisten aus — der eigene
    ::-webkit-scrollbar-Stil schaltet auf feste 12 px. Gemessen wird die Höhe der
    Leiste als berechneter Stil des Pseudo-Elements — Playwright startet Chromium mit
    --hide-scrollbars, die Leiste selbst ist hier nie zu messen."""
    pg = seite("/log", breite=1280, hoehe=900)
    m = pg.evaluate("""() => { const w = document.getElementById('logWrap');
      const c = getComputedStyle(w, '::-webkit-scrollbar');
      return {hoehe: c.height, breite: c.width}; }""")
    assert m == {"hoehe": "12px", "breite": "12px"}, m


def test_protokollseite_kopieren_knoepfe_eindeutig(seite):
    """Zwei Knöpfe „Kopieren“ auf einer Seite wären nicht zu unterscheiden; wie
    im Relay heißen sie „Treffer kopieren“ und „Protokoll kopieren“,
    auch nachdem _knoepfeBeschriften sie zurückgesetzt hat."""
    pg = seite("/log", breite=1280, hoehe=900)
    pg.evaluate("_knoepfeBeschriften()")
    texte = pg.evaluate("""() => ['btnKopierenSuche', 'btnKopieren'].map(
        id => document.getElementById(id).textContent.trim())""")
    assert texte == ["Treffer kopieren", "Protokoll kopieren"], texte


def test_protokollseite_felder_ueber_beschriftung_erreichbar(seite):
    """Wie im Relay: Suchfeld, Live-Filter, Von/Bis sind über ihre Beschriftung
    ansprechbar (Bildschirmleser, Testwerkzeuge)."""
    pg = seite("/log", breite=1280, hoehe=900)
    for name in ("Suchbegriff", "Live-Filter", "Von", "Bis"):
        assert pg.get_by_label(name, exact=True).count() == 1, name


def test_feste_schrift_der_durchsicht_gilt_vor_den_skripten_der_seite(browser):
    """Seitenskripte messen beim Laden (Pfeile der Reiterleiste: scrollWidth gegen clientWidth).
    Die feste Schrift muss deshalb schon da sein, wenn sie laufen — nicht erst nach dem Laden."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "durchsicht_gate", Path(__file__).resolve().parents[1] / "tools" / "durchsicht_gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    html = "<html><body><script>window.__schrift = getComputedStyle(document.body).fontFamily;</script></body></html>"

    def schrift(mit_init_skript):
        ctx = browser.new_context()
        if mit_init_skript:
            ctx.add_init_script(gate.STIL_FRUEH)
        pg = ctx.new_page()
        pg.route("http://frueh.test/**", lambda r: r.fulfill(status=200, content_type="text/html", body=html))
        pg.goto("http://frueh.test/x")
        wert = pg.evaluate("window.__schrift")
        ctx.close()
        return wert

    assert "DejaVu" in schrift(True), "Die feste Schrift gilt nicht, wenn die Skripte der Seite laufen"
    assert "DejaVu" not in schrift(False), "Gegenprobe: ohne das Init-Skript darf die Schrift nicht schon gelten"


def test_protokollkasten_gleicht_nachtraeglich_erscheinende_leiste_aus(seite):
    """Erscheint oberhalb des Kastens nach der ersten Messung etwas (Hinweisleiste, nachgeladene
    Schrift), misst die Seite neu: Gesamthöhe und Kasten bleiben, wie sie ohne die Leiste wären.
    Sonst hängt die Höhe der Seite davon ab, ob die Leiste vor oder nach der ersten Messung kam."""
    # Hoch genug, dass der Kasten über seiner Mindesthöhe liegt und nachgeben kann.
    pg = seite("/log", breite=393, hoehe=1000)
    pg.wait_for_timeout(400)
    vorher = pg.evaluate("() => document.documentElement.scrollHeight")
    pg.evaluate("""() => { const d = document.createElement('div'); d.id = 'spaeter-leiste';
      d.style.cssText = 'height:25px'; document.body.insertBefore(d, document.body.firstChild); }""")
    pg.wait_for_timeout(500)
    m = pg.evaluate("""() => { const w = document.getElementById('logWrap');
      return {gesamt: document.documentElement.scrollHeight, hoehe: parseFloat(w.style.height),
              top: w.getBoundingClientRect().top + scrollY, fenster: innerHeight}; }""")
    assert abs(m["hoehe"] - max(200, m["fenster"] - m["top"] - 20)) < 2, m
    assert abs(m["gesamt"] - vorher) < 2, (vorher, m)


def test_protokollkasten_gleicht_statuspille_aus_die_nach_der_messung_erscheint(seite):
    """Die Statuspille „Verbinde…“ kann im schmalen Fenster eine eigene Zeile oberhalb des Kastens
    belegen. Erscheint sie nach der ersten Messung, wird der Kasten neu bemessen: Kasten und
    Seite bleiben innerhalb der Fensterhöhe."""
    pg = seite("/log", breite=393, hoehe=844)
    pg.wait_for_timeout(400)
    # Die Pille bricht je nach Schrift in eine eigene Zeile um; die Lage wird hier erzwungen.
    pg.evaluate("() => { document.getElementById('connStatus').style.flexBasis = '100%'; }")
    pg.wait_for_timeout(200)
    pg.evaluate("() => { document.getElementById('connStatus').style.display = 'none'; _resizeLog(); }")
    pg.wait_for_timeout(300)
    ohne = pg.evaluate("() => document.getElementById('logWrap').getBoundingClientRect().top + scrollY")
    pg.evaluate("() => { document.getElementById('connStatus').style.display = ''; }")
    pg.wait_for_timeout(500)
    m = pg.evaluate("""() => { const w = document.getElementById('logWrap');
      return {hoehe: parseFloat(w.style.height), top: w.getBoundingClientRect().top + scrollY,
              fenster: innerHeight}; }""")
    assert m["top"] - ohne > 10, ("die Pille verschiebt den Kasten hier nicht — Test misst nichts", ohne, m)
    assert abs(m["hoehe"] - max(200, m["fenster"] - m["top"] - 20)) < 2, m


def test_protokollkasten_bleibt_im_fenster_wenn_suchergebnisse_aufgehen(seite):
    """Ohne Nachmessen rutschte der Kasten samt Leiste unter den Fensterrand,
    sobald die Suchergebnisse aufgingen (ResizeObserver auf der Suchkarte)."""
    pg = seite("/log", breite=1280, hoehe=900)
    pg.wait_for_timeout(300)
    pg.evaluate("""() => { const r = document.getElementById('searchResults');
      document.getElementById('searchPre').textContent = 'x'.repeat(40).split('').join(String.fromCharCode(10));
      r.style.display = 'block'; }""")
    pg.wait_for_timeout(400)
    m = pg.evaluate("""() => { const w = document.getElementById('logWrap');
      return {hoehe: parseFloat(w.style.height),
              top: w.getBoundingClientRect().top + scrollY, fenster: innerHeight}; }""")
    assert abs(m["hoehe"] - max(200, m["fenster"] - m["top"] - 20)) < 2, m


def test_protokoll_laedt_neu_wenn_der_stream_nach_neustart_abgelehnt_wird(seite):
    """Nach einem Dienstneustart ist das Stream-Token ungültig. Scheitert die
    Verbindung zweimal und /health antwortet, lädt die Seite neu, statt bei
    „Verbinde…“ stehen zu bleiben."""
    pg = seite("/log", breite=1280, hoehe=900)
    pg.route("**/log/stream**", lambda r: r.fulfill(status=403, body="nein"))
    meldungen = []
    pg.on("console", lambda m: meldungen.append(m.text))
    with pg.expect_navigation(timeout=20000):
        pg.evaluate("connect()")


def test_protokollseite_nutzt_die_volle_breite(seite):
    """Protokollzeilen sind lang: main.weit, bis 1600 px. Die Postfachliste ist nur mit „Erweiterten
    Einstellungen“ so breit (tests/test_umbau_postf_browser.py)."""
    pg = seite("/log", breite=1600, hoehe=900)
    assert pg.evaluate("document.querySelector('main').getBoundingClientRect().width") == 1600


@pytest.mark.parametrize("thema", ["light", "dark"])
def test_grauer_knopf_aktiv_und_gesperrt_unterscheidbar(seite, thema):
    """Ein aktiver grauer Knopf („Speichern“) und ein gesperrter sahen fast gleich
    aus: Hellgrau mit 45 % Deckkraft bleibt hellgrau. Jetzt: aktiv gefüllt mit
    Rand, gesperrt durchsichtig mit gestricheltem Rand — gemessen, nicht geschätzt."""
    pg = seite("/settings", breite=1280, thema=thema)
    m = pg.evaluate("""() => {
      const box = document.createElement('div');
      box.innerHTML = '<button class="btn secondary" id="k-an">Speichern</button>' +
                      '<button class="btn secondary" id="k-aus" disabled>Speichern</button>';
      document.querySelector('main, .container, body').appendChild(box);
      const st = id => { const c = getComputedStyle(document.getElementById(id));
        return {bg: c.backgroundColor, rand: c.outlineStyle, schatten: c.boxShadow,
                deck: c.opacity, h: document.getElementById(id).offsetHeight}; };
      return {an: st('k-an'), aus: st('k-aus')};
    }""")
    an, aus = m["an"], m["aus"]
    durchsichtig = aus["bg"] in ("transparent", "rgba(0, 0, 0, 0)")
    assert durchsichtig and an["bg"] not in ("transparent", "rgba(0, 0, 0, 0)"), m
    assert aus["rand"] == "dashed" and an["schatten"] != "none", m
    assert an["h"] == aus["h"], m                     # gleiche Größe, kein Springen


def test_nach_kennwortwechsel_sagt_die_anmeldeseite_warum(browser, server):
    """„Passwort setzen“ führt auf die Anmeldeseite, und dort steht, dass das
    Kennwort geändert wurde — nicht kommentarlos."""
    ctx = browser.new_context()
    pg = ctx.new_page()
    pg.goto(f"{server}/auth/logout?hinweis=kennwort", wait_until="domcontentloaded")
    text = pg.locator("#login-hinweis").inner_text() if pg.locator("#login-hinweis").count() else ""
    pg.goto(f"{server}/auth/logout?hinweis=<b>x</b>", wait_until="domcontentloaded")
    fremd = pg.locator("#login-hinweis").count()
    ctx.close()
    assert "Kennwort geändert" in text
    assert fremd == 0                                   # nur bekannte Kennungen


@pytest.mark.parametrize("konfiguriert, offen", [(False, True), (True, False)])
def test_erstanmeldung_zeigt_das_kennwortfeld_offen(browser, server, monkeypatch,
                                                    konfiguriert, offen):
    """Ohne Entra-Admins ist das Kennwort der einzige Weg und steht deshalb
    offen, nicht zugeklappt unter „Notfall-Zugang“. Mit Entra-Admins bleibt es
    der zugeklappte Notfall-Zugang."""
    import sso
    import settings_store
    monkeypatch.setattr(sso, "sso_configured", lambda: konfiguriert)
    alt = settings_store.get("BOOTSTRAP_CLIENT_ID")
    settings_store.update({"BOOTSTRAP_CLIENT_ID": "11111111-2222-3333-4444-555555555555"})
    try:
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        pg = ctx.new_page()
        pg.goto(f"{server}/auth/login", wait_until="domcontentloaded", timeout=30000)
        sichtbar = pg.locator("#local-pw").is_visible()
        titel = pg.locator("#lokal-zugang summary").inner_text()
        ctx.close()
    finally:
        settings_store.update({"BOOTSTRAP_CLIENT_ID": alt or ""})
    assert sichtbar is offen, titel
    assert titel.strip() == "Anmeldung für die IT", titel


@pytest.mark.parametrize("breite, hoehe", [(1366, 768), (393, 850)])
def test_notfall_kennwort_so_breit_wie_der_knopf(browser, server, breite, hoehe):
    """Das Kennwortfeld unter „Notfall-Zugang“ war fest 200 px breit, der Knopf
    „Anmelden“ darunter füllte die Karte — Feld und Knopf wirkten wie zwei
    Formulare. Jetzt reichen Feld (samt Augen-Knopf) und Knopf gleich weit."""
    ctx = browser.new_context(viewport={"width": breite, "height": hoehe})
    pg = ctx.new_page()
    pg.goto(f"{server}/auth/login", wait_until="domcontentloaded", timeout=30000)
    pg.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
    pg.wait_for_timeout(200)
    m = pg.evaluate("""() => {
      const r = el => { const b = el.getBoundingClientRect(); return [b.left, b.right]; };
      const feld = document.getElementById('local-pw');
      const knopf = feld.closest('details').querySelector('button.btn');
      const auge = feld.parentElement.querySelector('.pw-eye');
      return {feld: r(feld), knopf: r(knopf), auge: r(auge)};
    }""")
    ctx.close()
    assert abs(m["feld"][0] - m["knopf"][0]) <= 2, m
    assert abs(m["feld"][1] - m["knopf"][1]) <= 2, m
    assert m["feld"][0] < m["auge"][0] and m["auge"][1] <= m["feld"][1] + 1, m   # Auge im Feld


@pytest.mark.parametrize("breite", [1280, 393])
@pytest.mark.parametrize("pfad", ["/settings/betrieb#watchdog", "/settings/betrieb#maintenance",
                                  "/settings/signature#festschreiben"])
def test_neuladen_mit_anker_bleibt_an_der_stelle(seite, pfad, breite):
    """Viele Aktionen laden die Seite neu (location.reload). Trug die Adresse
    noch einen Anker, sprang ankerZeigen nach dem Neuladen dorthin zurück und
    überschrieb die Stelle, die der Browser wiederherstellt — man stand nach
    jeder Aktion wieder oben beim Einstiegsziel."""
    pg = seite(pfad, breite=breite, hoehe=850)
    pg.wait_for_load_state("load")
    pg.wait_for_timeout(600)
    anker_y = pg.evaluate("scrollY")
    unten = pg.evaluate("document.documentElement.scrollHeight - innerHeight")
    ziel_y = 0 if anker_y > unten - anker_y else unten     # das weiter entfernte Ende
    assert abs(ziel_y - anker_y) > 300, (anker_y, unten)   # Seite lang genug für die Probe
    pg.evaluate(f"scrollTo(0, {ziel_y})")
    pg.wait_for_timeout(200)
    vorher = pg.evaluate("scrollY")
    with pg.expect_navigation():
        pg.evaluate("location.reload()")
    pg.wait_for_load_state("load")
    pg.wait_for_timeout(600)
    nachher = pg.evaluate("scrollY")
    assert abs(nachher - vorher) < 60, (anker_y, vorher, nachher)


@pytest.mark.parametrize("breite", [1280, 393])
def test_ziel_nach_der_anmeldung_steht_unter_der_navigation(seite, breite):
    """Nach der Anmeldung landet man auf /setup#step-1 (app.py). Das Ziel samt
    Seitentitel darf nicht unter der festen Kopfleiste liegen: Kopf von
    Schritt 1 sichtbar unter der Navigation."""
    pg = seite("/setup#step-1", breite=breite, hoehe=850)
    pg.wait_for_load_state("load")
    pg.wait_for_timeout(600)
    lage = pg.evaluate("""() => {
      const nav = document.querySelector('nav').getBoundingClientRect().bottom;
      const el = document.getElementById('step-1');
      if (!el) return null;
      return {nav, oben: el.getBoundingClientRect().top, hoehe: innerHeight,
              polster: getComputedStyle(document.documentElement).scrollPaddingTop};
    }""")
    assert lage, "step-1 fehlt"
    assert lage["nav"] <= lage["oben"] < lage["hoehe"], lage
    assert lage["polster"] not in ("", "auto", "0px"), lage


def test_speichern_schickt_nur_geaenderte_zeilen_als_teilspeicherung(seite):
    """Nur die geänderte Zeile geht mit teil:true an den Server — die übrigen Einträge und
    Exchange bleiben unberührt."""
    import json as _json
    zeilen = [{"email": f"p{i:03d}@contoso.example", "name": f"P{i}", "type": "user", "sig": False,
               "smime": False} for i in range(30)]
    bodies = []

    def speichern(route):
        bodies.append(_json.loads(route.request.post_data))
        route.fulfill(json={"ok": True})
    pg = seite("/mailboxes", breite=1280, vorher=lambda p: (
        p.route("**/api/mailboxes?*", _mb_serverantwort(zeilen)), p.route("**/api/mailboxes/save", speichern)))
    pg.wait_for_selector("#mb-tbody tr")
    pg.click("#mb-tbody tr:nth-child(3) .mb-verarb")
    pg.click("#mb-save-btn")
    pg.wait_for_function("() => document.getElementById('mb-result').textContent.includes('Gespeichert')")
    assert len(bodies) == 1 and bodies[0]["teil"] is True
    assert [m["email"] for m in bodies[0]["mailboxes"]] == ["p002@contoso.example"]
    pg.context.close()


def _mb_massen_seite(seite, vorschau_antwort, anfragen, breite=1280, thema="light"):
    """Postfachliste mit 30 Zeilen; /api/mailboxes/massen zeichnet die Anfragen auf."""
    import json as _json
    zeilen = [{"email": f"p{i:03d}@contoso.example", "name": f"P{i}", "type": "user", "sig": False,
               "smime": False} for i in range(30)]

    def massen(route):
        body = _json.loads(route.request.post_data)
        anfragen.append(body)
        if body.get("vorschau"):
            route.fulfill(json=vorschau_antwort)
        else:
            route.fulfill(json={"ok": True, "saved": True, "gespeichert": True,
                                "aenderungen": vorschau_antwort["aenderungen"], "dg_running": bool(vorschau_antwort.get("dg_running")),
                                "auto_enrollment": {"ausgeloest": bool(vorschau_antwort["zertifikate"]),
                                                    "anzahl": vorschau_antwort["aenderungen"]}})
    pg = seite("/mailboxes", breite=breite, thema=thema, vorher=lambda p: (
        p.route("**/api/mailboxes?*", _mb_serverantwort(zeilen)), p.route("**/api/mailboxes/massen", massen)))
    pg.wait_for_selector("#mb-tbody tr")
    pg.click("#mb-aktionen-knopf")
    return pg


_MB_ZERT = {"aktiv": True, "bestellbar": 30, "kosten_cents": 3000, "einzug_cents": 3000, "auf_rechnung": False,
            "abrechnung": "katalog", "startbereit": True, "hindernisse": [], "anbieter": "Beispiel-CA"}


def test_alle_treffer_smime_verlangt_ab_zwanzig_die_zahl(seite):
    anfragen: list = []
    vor = {"ok": True, "treffer": 30, "aenderungen": 30, "uebersprungen": {"Exchange hat das Postfach noch nicht erfasst": 2},
           "zertifikate": _MB_ZERT, "tippschutz": 30}
    pg = _mb_massen_seite(seite, vor, anfragen)
    pg.focus("#mb-filter")
    pg.fill("#mb-filter", "p0")
    pg.wait_for_function("() => document.querySelector('#mb-seite-text').textContent.includes('Treffern')")
    assert pg.evaluate("() => document.getElementById('mb-massen-umfang').options[0].text") == "alle Treffer (30)"
    pg.select_option("#mb-massen-aktion", "smime_an")
    pg.click("#mb-massen-vorschau")
    pg.wait_for_selector("#mb-massen-dialog[open]")
    text = pg.inner_text("#mb-massen-text")
    assert "30 Zertifikate werden" in text and "Kosten: 30,00 €" in text and "Eine Abbuchung je Sammellauf" in text
    assert "2 × Exchange hat das Postfach noch nicht erfasst" in text
    assert pg.is_disabled("#mb-massen-ok")
    pg.fill("#mb-massen-zahl", "29")
    assert pg.is_disabled("#mb-massen-ok")
    pg.fill("#mb-massen-zahl", "30")
    assert not pg.is_disabled("#mb-massen-ok")
    pg.click("#mb-massen-ok")
    pg.wait_for_function("() => document.getElementById('mb-massen-status').textContent.includes('geändert')")
    assert "Zertifikatsbestellung für 30 Postfächer gestartet" in pg.inner_text("#mb-massen-status")
    assert [bool(a.get("vorschau")) for a in anfragen] == [True, False]
    assert anfragen[1]["bestaetigung"] == 30 and anfragen[1]["aktion"] == "smime_an"
    assert anfragen[1]["filter"]["q"] == "p0"
    pg.context.close()


def test_alle_treffer_ohne_tippschutz_und_abbrechen_schreibt_nichts(seite):
    anfragen: list = []
    vor = {"ok": True, "treffer": 30, "aenderungen": 5, "uebersprungen": {}, "zertifikate": None, "tippschutz": 0}
    pg = _mb_massen_seite(seite, vor, anfragen)
    pg.select_option("#mb-massen-aktion", "sig_an")
    pg.click("#mb-massen-vorschau")
    pg.wait_for_selector("#mb-massen-dialog[open]")
    assert pg.is_hidden("#mb-massen-tipp") and not pg.is_disabled("#mb-massen-ok")
    pg.click("#mb-massen-dialog >> text=Abbrechen")
    assert [bool(a.get("vorschau")) for a in anfragen] == [True]
    pg.context.close()


# ── Band der Warteschlange + Zeilen der Empfänger-Bilanz ──

@pytest.mark.parametrize("thema,breite", [("light", 1280), ("dark", 1280), ("light", 320), ("dark", 320)])
def test_bilanz_band_und_zeilen_sichtbar_ohne_ueberlauf(seite, thema, breite, monkeypatch):
    """Das Band steht oben, ist lesbar, läuft bei schmaler Anzeige nicht über; die Zusammenfassung der
    Empfänger-Bilanz erscheint immer, auch mit 0, die Einzelzeilen hinter „Alle Zeilen“. Mit DURCHSICHT_DIR=<Ordner> entstehen Bilder."""
    import held_mails
    import settings_store
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: True if k == "SETUP_COMPLETE" else echt(k, *a, **kw))
    roh = b"From: a@firma.example\r\nTo: b@firma.example\r\nSubject: Hallo\r\n\r\nText\r\n"
    ids = [held_mails.hold("a@firma.example", ["b@firma.example"], roh, reason=g)
           for g in ("zustellstatus_unklar", "schleife_vermutet", "bilanz_luecke")]
    try:
        pg = seite("/", breite=breite, thema=thema)
        assert "/setup" not in pg.url, "Übersicht nicht erreicht"
        band = pg.locator("#warteschlange-banner")
        assert band.is_visible()
        assert "unklarem Zustellstatus" in band.inner_text()
        assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Seite läuft über"
        selbst = pg.locator("#kz-selbst")
        assert selbst.is_visible() and "ohne Ergebnis" in selbst.inner_text()
        pg.click("#kz-alle-btn")
        for zeile in ("Empfänger-Bilanz: geprüfte Mails", "davon Empfänger ohne Ergebnis"):
            assert pg.locator("#kz-tabelle tr", has_text=zeile).first.is_visible(), f"Zeile fehlt: {zeile}"
        ziel = os.environ.get("DURCHSICHT_DIR")
        if ziel:
            Path(ziel).mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(Path(ziel) / f"bilanz_band_{thema}_{breite}.png"), full_page=False)
            pg.locator("#kz-tabelle tr", has_text="Empfänger-Bilanz: geprüfte Mails").first.scroll_into_view_if_needed()
            pg.screenshot(path=str(Path(ziel) / f"bilanz_zeilen_{thema}_{breite}.png"), full_page=False)
    finally:
        for i in ids:
            held_mails.delete(i)


@pytest.mark.parametrize("thema,breite", [("light", 1280), ("dark", 393)])
def test_warteschlange_zeigt_neu_verarbeiten_und_nur_loeschen(seite, thema, breite, monkeypatch):
    """Gesperrte Mails (Verschlüsselung verlangt) tragen statt „Zustellen“ den Knopf „Neu verarbeiten“,
    bei vermuteter Schleife den Hinweis „nur Löschen“; normale Mails behalten „Zustellen“."""
    import held_mails
    import settings_store
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: True if k == "SETUP_COMPLETE" else echt(k, *a, **kw))
    monkeypatch.setattr(held_mails, "_WARNSCHWELLE", 2)
    roh = b"From: a@firma.example\r\nTo: b@extern.example\r\nSubject: Vertrag\r\n\r\nText\r\n"
    ids = [held_mails.hold("a@firma.example", ["b@extern.example"], roh, reason=g, verschluesselung_verlangt=v)
           for g, v in (("bilanz_luecke", True), ("schleife_vermutet", True), ("maintenance", False))]
    try:
        pg = seite("/log/warteschlange", breite=breite, thema=thema)
        pg.wait_for_selector("text=Neu verarbeiten", timeout=8000)
        text = pg.locator("body").inner_text()
        assert "Neu verarbeiten" in text and "nur Löschen" in text and "Zustellen" in text
        assert "Warteschlange fast voll: 3 von 2000" in text, "Füllstand-Hinweis im Band fehlt"
        assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1") or breite < 500
        ziel = os.environ.get("DURCHSICHT_DIR")
        if ziel:
            Path(ziel).mkdir(parents=True, exist_ok=True)
            pg.locator("text=Neu verarbeiten").first.scroll_into_view_if_needed()
            pg.screenshot(path=str(Path(ziel) / f"warteschlange_{thema}_{breite}.png"))
    finally:
        for i in ids:
            held_mails.delete(i)


def test_abwesenheit_abgleichzeile_nennt_dauer_postfaecher_und_drosselung(seite):
    """Die Zeile unter „Kalender jetzt lesen“ trägt die laufende Zahl mit Bezugsgröße: Dauer, Zahl der
    Postfächer, Drosselung durch Microsoft — und lässt sie weg, solange kein Lauf gemessen wurde."""
    import settings_store
    vorher = settings_store.get("ABWESENHEIT_AKTIV")
    settings_store.update({"ABWESENHEIT_AKTIV": True})
    try:
        pg = seite("/abwesenheit", breite=1280)
        pg.wait_for_load_state("networkidle")

        def zeile(a):
            pg.evaluate("a => abAbgleichZeigen(a)", a)
            return pg.inner_text("#ab-abgleich")
        basis = {"takt_min": 10, "letzter_lauf": "2026-12-14T10:00:00+00:00", "kalender_lesen": False}
        t = zeile({**basis, "letzte_dauer_s": 81.5, "letzte_postfaecher": 5000, "letzte_drosselung": 0})
        assert "81.5 s für 5000 Postfächer" in t and "gedrosselt" not in t
        t = zeile({**basis, "letzte_dauer_s": 81.5, "letzte_postfaecher": 5000, "letzte_drosselung": 3})
        assert "3× von Microsoft gedrosselt" in t
        t = zeile({**basis, "letzte_dauer_s": None, "letzte_postfaecher": None, "letzte_drosselung": None})
        assert "Abgleich alle 10 Min., zuletzt" in t and " s für " not in t and t.endswith(".")
    finally:
        settings_store.update({"ABWESENHEIT_AKTIV": vorher})


@pytest.mark.parametrize("thema", ["light", "dark"])
@pytest.mark.parametrize("breite", [393, 1280])
def test_dashboard_zahlenzeile_erklaerung_klappt_beim_klick_auf(seite, thema, breite, monkeypatch):
    """„Empfänger-Bilanz: geprüfte Mails“ trägt eine Erklärung: zu Beginn verborgen, nach dem Klick auf den
    Zeilentext in einer eigenen Zeile über die volle Tabellenbreite sichtbar, im Dunkelmodus nicht grell,
    und sie sprengt die Seite nicht."""
    import settings_store
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: True if k == "SETUP_COMPLETE" else echt(k, *a, **kw))
    # Alle Zeilen mit großen Zahlen: Manche erscheinen erst, wenn sie vorkamen.
    import stats
    for name in ("get_today", "get_last_n_days", "get_period"):
        monkeypatch.setattr(stats, name, lambda *a, _echt=getattr(stats, name), **k: {
            w: 12345 if isinstance(z, int) else z for w, z in _echt(*a, **k).items()})
    pg = seite("/", breite=breite, thema=thema)
    pg.wait_for_load_state("networkidle")
    assert pg.evaluate("() => document.querySelectorAll('.kz-hilfe-knopf').length") >= 2
    assert "Fehler: Verschlüsselung gescheitert" in pg.text_content("#kz-tabelle")
    kopf = pg.locator(".kz-hilfe-knopf", has_text="Empfänger-Bilanz: geprüfte Mails")
    pg.click("#kz-alle-btn")
    text = pg.locator("tr.kz-hilfe-zeile .kz-hilfe-text", has_text="Steht hier 0, obwohl Post läuft")
    assert not text.is_visible(), "Erklärung muss zu Beginn verborgen sein"
    assert kopf.get_attribute("aria-expanded") == "false"
    kopf.click()
    assert text.is_visible(), "Klick auf den Zeilentext klappt die Erklärung nicht auf"
    assert kopf.get_attribute("aria-expanded") == "true"
    r = pg.evaluate("""() => {
      const t = [...document.querySelectorAll('tr.kz-hilfe-zeile:not([hidden]) .kz-hilfe-text')][0];
      const tab = document.getElementById('kz-tabelle').getBoundingClientRect();
      const c = getComputedStyle(t).color.match(/\\d+/g).map(Number);
      return {hell: (c[0] + c[1] + c[2]) / 3, breite: t.getBoundingClientRect().width, tabelle: tab.width,
              rechts: t.getBoundingClientRect().right, fenster: document.documentElement.clientWidth,
              seite: document.documentElement.scrollWidth};
    }""")
    assert r["rechts"] <= r["fenster"] + 1 and r["seite"] <= r["fenster"] + 1, f"Seite läuft über: {r}"
    assert r["breite"] >= min(r["tabelle"], 44 * 12) - 2, f"Erklärung nutzt die Tabellenbreite nicht: {r}"
    if thema == "dark":
        assert r["hell"] > 120, f"Erklärung im Dunkelmodus zu dunkel: {r}"
    else:
        assert r["hell"] < 160, f"Erklärung im Hellmodus zu hell: {r}"
    kopf.click()
    assert not text.is_visible(), "zweiter Klick klappt wieder zu"



@pytest.mark.parametrize("thema", ["light", "dark"])
def test_dashboard_schutzzeilen_gruen_bei_null_rot_bei_treffern(seite, thema, monkeypatch):
    """Grün = gut, rot = Fehler, schwarz = neutral: In den Schutzzeilen ist die Null grün, eine Zahl über 0 rot;
    „Verarbeitet“ bleibt neutral."""
    import settings_store
    import stats
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: True if k == "SETUP_COMPLETE" else echt(k, *a, **kw))

    def farben(pg):
        return pg.evaluate("""() => {
          const zeile = t => [...document.querySelectorAll('#kz-tabelle tr')]
            .find(tr => tr.cells[0] && tr.cells[0].innerText.trim().startsWith(t));
          const f = t => { const tr = zeile(t); return tr && {
            label: getComputedStyle(tr.cells[0]).color, heute: getComputedStyle(tr.cells[1]).color,
            drei: getComputedStyle(tr.cells[2]).color}; };
          return {luecke: f('davon Empfänger ohne Ergebnis'), fehler: f('Fehler (Gateway)'), verarbeitet: f('Verarbeitet')};
        }""")

    def rgb(s):
        return tuple(int(x) for x in re.findall(r"\d+", s)[:3])

    def gruen(c): return c[1] > c[0] + 40 and c[1] > c[2]
    def rot(c): return c[0] > c[1] + 60 and c[0] > c[2] + 60
    heute = dict(stats.get_today())
    # 3-Tage-Spalte ebenfalls festlegen: sie liest den echten Zählerstand, den andere Tests mitschreiben.
    # „Fehler (Gateway)“ summiert das Dashboard aus mehreren Zählern: alle auf 0 setzen.
    fehler0 = {k: 0 for k in ("errors", "smime_encrypt_fehler", "smime_decrypt_fehler", "tenant_fehler",
                                 "delivery_queued")}
    drei = dict(stats.get_last_n_days(3))
    monkeypatch.setattr(stats, "get_last_n_days",
                        lambda n: {**drei, **fehler0, "bilanz_luecke": 0})
    monkeypatch.setattr(stats, "get_today", lambda: {**heute, **fehler0, "bilanz_luecke": 0, "processed": 8})
    pg = seite("/", breite=1280, thema=thema)
    pg.wait_for_load_state("networkidle")
    f = farben(pg)
    for name in ("luecke", "fehler"):
        for spalte in ("label", "heute", "drei"):
            assert gruen(rgb(f[name][spalte])), f"{name}/{spalte} bei 0 nicht grün: {f[name]}"
    for spalte in ("label", "heute", "drei"):
        c = rgb(f["verarbeitet"][spalte])
        assert not gruen(c) and not rot(c), f"Verarbeitet muss neutral bleiben: {f['verarbeitet']}"
    monkeypatch.setattr(stats, "get_today", lambda: {**heute, **fehler0, "bilanz_luecke": 2, "processed": 8})
    pg = seite("/", breite=1280, thema=thema)
    pg.wait_for_load_state("networkidle")
    f = farben(pg)
    assert rot(rgb(f["luecke"]["heute"])) and rot(rgb(f["luecke"]["label"])), f["luecke"]
    assert gruen(rgb(f["fehler"]["heute"])), "die andere Schutzzeile bleibt grün"


# ── /self: Reiter „S/MIME-Optionen“ (dieselben Endpunkte wie das Senden-Add-in) ──

def _self_mit_optionen(browser, server, optionen, post=None, breite=393, halten=None, **kontext_ueber):
    """/self mit nachgebildeten APIs; `optionen` ist die Antwort von GET …/senden/optionen,
    `post(koerper)` liefert (status, antwort) für das Speichern. Gibt (Seite, gesendet) zurück."""
    import json
    kontext = _self_kontext(**kontext_ueber)
    gesendet = []
    ctx = browser.new_context(viewport={"width": breite, "height": 850})
    ctx.route("**/api/self/context", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps(kontext)))
    ctx.route("**/api/self/preview*", lambda r: r.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"oof_html": "", "sig_html": "", "banner_html": "", "disclaimer_html": ""})))

    def optionen_route(r):
        if r.request.method == "POST":
            koerper = json.loads(r.request.post_data)
            gesendet.append(koerper)
            status, antwort = post(koerper) if post else (200, optionen)
            r.fulfill(status=status, content_type="application/json", body=json.dumps(antwort))
        elif halten is not None:
            halten.append((r, json.dumps(optionen)))           # Antwort erst später (Test gibt sie frei)
        else:
            r.fulfill(status=200, content_type="application/json", body=json.dumps(optionen))
    ctx.route("**/api/addin/senden/optionen", optionen_route)
    pg = ctx.new_page()
    pg.goto(f"{server}/self", wait_until="domcontentloaded")
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=10000)
    return pg, gesendet


_OPT_AN = {"aktiv": True, "stand": 1, "optionen": {
    "signieren": {"wert": True, "aenderbar": True},
    "zertifikatshinweis": {"wert": False, "aenderbar": True},
    "verschluesseln": {"wert": False, "aenderbar": False, "hinweis": "Beispielhinweis zum Verschlüsseln."}}}


@pytest.mark.parametrize("schrift", ["", "font-family: monospace !important; letter-spacing: .6px !important"])
@pytest.mark.parametrize("breite", [320, 393])
def test_self_smime_reiter_vier_reiter_bleiben_in_einer_zeile(browser, server, breite, schrift):
    """`schrift`: breitere Ersatzschrift, damit das Ergebnis nicht an den Systemschriften des Rechners hängt."""
    pg, _ = _self_mit_optionen(browser, server, _OPT_AN, breite=breite)
    if schrift:
        pg.add_style_tag(content=f".reiter button {{ {schrift} }}")
    hoehen = pg.evaluate("[...document.querySelectorAll('#reiter-leiste button:not([hidden])')]"
                         ".map(b => Math.round(b.getBoundingClientRect().top))")
    assert len(hoehen) == 4 and len(set(hoehen)) == 1, f"Reiter brechen um: {hoehen}"
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "waagerechte Rollleiste"
    ueber = pg.evaluate("""() => [...document.querySelectorAll('#reiter-leiste button:not([hidden])')]
        .filter(b => b.scrollWidth > b.clientWidth).map(b => b.textContent)""")
    assert not ueber, f"Text läuft in den Nachbarreiter: {ueber}"


def test_self_smime_reiter_aus_ist_nicht_da(browser, server):
    pg, _ = _self_mit_optionen(browser, server, {**_OPT_AN, "aktiv": False})
    assert pg.is_hidden("#r-smime"), "Reiter darf ohne Freigabe des Betreibers nicht erscheinen"


def test_self_smime_reiter_schalter_speichert_sofort_und_meldet_am_ort(browser, server):
    import copy
    pg, gesendet = _self_mit_optionen(browser, server, _OPT_AN)
    pg.locator("#r-smime").wait_for(state="visible", timeout=10000)      # erscheint erst mit der Antwort des Servers
    pg.click("#r-smime")
    assert pg.is_visible("#so-signieren") and pg.is_checked("#so-signieren")
    assert not pg.is_visible("#so-verschluesseln") and not pg.is_visible("#so-nachfrage"), "nicht wählbar, also nicht da"
    pg.uncheck("#so-signieren")
    pg.wait_for_selector("#so-signieren-m[data-zustand=ok]", timeout=5000)
    assert gesendet == [{"signieren": False}]
    assert pg.text_content("#so-signieren-m") == "✓ Gespeichert, ab jetzt ausgeschaltet."
    pg.click("#so-hinweise")
    pg.wait_for_selector("#so-hinweise-m[data-zustand=ok]", timeout=5000)
    assert not pg.text_content("#so-signieren-m"), "die Meldung steht nur am zuletzt benutzten Schalter"


def test_self_alle_verschluesseln_fragt_vor_dem_speichern(browser, server):
    waehlbar = {**_OPT_AN, "optionen": {**_OPT_AN["optionen"], "verschluesseln": {
        "wert": False, "aenderbar": True, "hinweis": "Achtung: Beispieltext zum Portal."}}}
    pg, gesendet = _self_mit_optionen(browser, server, waehlbar)
    pg.locator("#r-smime").wait_for(state="visible", timeout=10000)
    pg.click("#r-smime")
    pg.click("#so-verschluesseln")
    assert "Beispieltext zum Portal" in pg.inner_text("#so-verschluesseln-m")
    pg.click("#so-verschluesseln-m button:has-text('Abbrechen')")
    assert not pg.is_checked("#so-verschluesseln") and pg.is_enabled("#so-verschluesseln")
    pg.wait_for_timeout(100)
    assert gesendet == []
    pg.click("#so-verschluesseln")
    pg.click("#so-verschluesseln-m button:has-text('Ja')")
    pg.wait_for_selector("#so-verschluesseln-m[data-zustand=ok]", timeout=5000)
    assert gesendet == [{"verschluesseln": True}]


def test_self_smime_reiter_fehler_setzt_den_schalter_zurueck(browser, server):
    pg, gesendet = _self_mit_optionen(browser, server, _OPT_AN,
                                      post=lambda k: (403, {"detail": "Vom Betreiber nicht freigegeben"}))
    pg.click("#r-smime")
    pg.click("#p-smime summary")
    pg.check("#so-zertifikatshinweis")
    pg.wait_for_selector("#so-zertifikatshinweis-m[data-zustand=fehler]", timeout=5000)
    assert not pg.is_checked("#so-zertifikatshinweis"), "Anzeige muss auf den Stand des Servers zurück"
    assert "nicht freigegeben" in pg.text_content("#so-zertifikatshinweis-m")
    assert pg.is_enabled("#so-zertifikatshinweis")


def test_self_smime_reiter_vom_betreiber_festgelegt_ist_gesperrt(browser, server):
    fest = {**_OPT_AN, "optionen": {**_OPT_AN["optionen"], "signieren": {"wert": True, "aenderbar": False}}}
    pg, gesendet = _self_mit_optionen(browser, server, fest)
    pg.click("#r-smime")
    assert pg.is_disabled("#so-signieren") and pg.is_visible("#so-signieren-fest")
    assert pg.is_enabled("#so-zertifikatshinweis") and pg.is_hidden("#so-zertifikatshinweis-fest")
    assert not gesendet


def test_self_reiter_stehen_vor_der_antwort_der_smime_optionen(browser, server):
    """Die S/MIME-Optionen dürfen den Aufbau nicht aufhalten: Solange die Antwort fehlt, ist schon ein Reiter
    gewählt und sein Inhalt zu sehen; der S/MIME-Reiter kommt danach dazu."""
    halten = []
    pg, _ = _self_mit_optionen(browser, server, _OPT_AN, halten=halten)
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=8000)
    # gewählt ist ein Reiter, wenn genau einer aria-selected trägt (das HTML selbst setzt es nicht)
    pg.wait_for_function("() => document.querySelectorAll('#reiter-leiste [aria-selected=true]').length === 1",
                         timeout=8000)
    assert len(halten) == 1, "Anfrage nach den S/MIME-Optionen fehlt"
    assert pg.locator("#r-smime").is_hidden()
    assert pg.evaluate("() => ['p-abw','p-sig','p-min'].filter(i => !document.getElementById(i).hidden).length") == 1
    route, body = halten[0]
    route.fulfill(status=200, content_type="application/json", body=body)
    pg.wait_for_selector("#r-smime:not([hidden])", timeout=8000)
    pg.click("#r-smime")
    pg.wait_for_selector("#p-smime:not([hidden])", timeout=5000)


# ── Einrichtung: Befehle zum Einspielen der Add-in-Fassungen ─────────────────

@pytest.mark.parametrize("thema,breite", [("light", 1280), ("dark", 1280), ("light", 320), ("dark", 320)])
def test_setup_add_in_befehle_sichtbar_ohne_ueberlauf(seite, thema, breite):
    """Der aufklappbare Abschnitt zeigt Anmeldung und je Add-in einen Befehl mit Kopieren-Knopf, ohne dass die
    Seite quer rollt. Mit DURCHSICHT_DIR=<Ordner> entstehen Bilder."""
    import settings_store
    schluessel = ("ADDIN_ENABLED", "ADDIN_BASE_URL")
    vorher = {k: settings_store.get(k) for k in schluessel}
    settings_store.update({"ADDIN_ENABLED": True, "ADDIN_BASE_URL": "https://sig.example"})
    try:
        pg = seite("/setup#addin-powershell", breite=breite, thema=thema)
        assert "/setup" in pg.url
        abschnitt = pg.locator("#addin-powershell")
        abschnitt.scroll_into_view_if_needed()
        if not abschnitt.evaluate("e => e.open"):          # der Anker öffnet ihn bereits; ein Klick schlösse ihn
            abschnitt.locator("summary").click()
        for art in ("verfassen", "knopf", "senden"):
            assert pg.locator(f"#addin-ps-{art}").is_visible(), art
            assert "Set-OrganizationAddIn" in pg.locator(f"#addin-ps-{art}").inner_text()
        assert "Connect-OrganizationAddInService" in pg.locator("#addin-ps-anmeldung").inner_text()
        assert abschnitt.locator("button", has_text="Kopieren").count() == 4
        assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Seite läuft über"
        ziel = os.environ.get("DURCHSICHT_DIR")
        if ziel:
            Path(ziel).mkdir(parents=True, exist_ok=True)
            abschnitt.screenshot(path=str(Path(ziel) / f"add_in_befehle_{thema}_{breite}.png"))
    finally:
        settings_store.update(vorher)


# ── Notbetrieb: Klartext-Reste der Kopie ──────────────────────────────────────

@pytest.mark.parametrize("thema,breite", [("light", 1280), ("dark", 1280), ("light", 320), ("dark", 320)])
def test_notbetrieb_klartext_hinweis_und_verwerfen_sichtbar(seite, thema, breite, monkeypatch):
    """Liegen unverschlüsselte Dateien der Kopie vor, steht der rote Hinweis mit Zahl und Knopf „Kopie verwerfen“ in
    der Karte; die Seite läuft nicht über. Mit DURCHSICHT_DIR=<Ordner> entstehen Bilder."""
    import notbetrieb
    import notbetrieb_schluessel as nbs
    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    monkeypatch.setattr(nbs, "kopie_vorhanden", lambda: True)
    monkeypatch.setattr(nbs, "klartext_stand", lambda: {"ts": 1.0, "anzahl": 1786, "mails": 1785, "datenbank": True})
    pg = seite("/notbetrieb#nb-verschl-karte", breite=breite, thema=thema)
    box = pg.locator("#nb-klartext-box")
    box.scroll_into_view_if_needed()
    assert box.is_visible()
    assert "Datenträger: 1786" in box.inner_text() and "Unverschlüsselte" in box.inner_text()
    assert pg.locator("#nb-kopie-verwerfen").is_visible()
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Seite läuft über"
    ziel = os.environ.get("DURCHSICHT_DIR")
    if ziel:
        Path(ziel).mkdir(parents=True, exist_ok=True)
        pg.locator("#nb-verschl-karte").screenshot(path=str(Path(ziel) / f"notbetrieb_klartext_{thema}_{breite}.png"))


@pytest.mark.parametrize("zustand,zeile", [("gesperrt", "nb-gesperrt-zeile"), ("entsperrt", "nb-passphrase-zeile")])
@pytest.mark.parametrize("thema,breite", [("light", 1280), ("dark", 320)])
def test_notbetrieb_statuszeile_gesperrt_und_unbestaetigt(seite, thema, breite, zustand, zeile, monkeypatch):
    """Ganz oben auf der Seite Notbetrieb steht, wenn die Kopie gesperrt ist oder die Passphrase nie bestätigt wurde,
    eine Zeile mit Sprung zur Eingabe. Mit DURCHSICHT_DIR=<Ordner> entstehen Bilder."""
    import notbetrieb
    import notbetrieb_schluessel as nbs
    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    monkeypatch.setattr(nbs, "zustand", lambda: zustand)
    monkeypatch.setattr(nbs, "passphrase_bestaetigt", lambda: False)
    pg = seite("/notbetrieb", breite=breite, thema=thema)
    z = pg.locator(f"#{zeile}")
    assert z.is_visible()
    assert pg.locator("#nb-gesperrt-zeile, #nb-passphrase-zeile").count() == 1
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Seite läuft über"
    ziel = os.environ.get("DURCHSICHT_DIR")
    if ziel:
        Path(ziel).mkdir(parents=True, exist_ok=True)
        z.screenshot(path=str(Path(ziel) / f"notbetrieb_{zeile}_{thema}_{breite}.png"))


@pytest.mark.parametrize("thema,breite", [("light", 1280), ("dark", 1280), ("light", 320), ("dark", 320)])
def test_debug_aufzeichnung_karte_sichtbar_ohne_ueberlauf(seite, thema, breite):
    """Karte „Aufzeichnung“ im Debug-Tab: Felder und Knöpfe sichtbar, Seite läuft nicht über.
    Mit DURCHSICHT_DIR=<Ordner> entstehen Bilder."""
    pg = seite("/debug", breite=breite, thema=thema)
    k = pg.locator("#obs-aufzeichnung")
    assert k.is_visible()
    for el in ("#aufz-betreff", "#aufz-minuten", "#aufz-start-btn", "#aufz-stop-btn"):
        assert pg.locator(el).is_visible(), el
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Seite läuft über"
    ziel = os.environ.get("DURCHSICHT_DIR")
    if ziel:
        Path(ziel).mkdir(parents=True, exist_ok=True)
        k.screenshot(path=str(Path(ziel) / f"debug_aufzeichnung_{thema}_{breite}.png"))



# ── S/MIME: Bezugsweg umstellen ──────────────────────────────────────────────

def test_umstellen_des_bezugswegs_wechselt_die_felder_sofort(seite, monkeypatch):
    """Portal-Adresse und Upload-Link gehören zum manuellen Bezug, „Automatisch erneuern“ zu Wegen, die selbst
    bestellen — ohne Speichern und Neuladen, in beide Richtungen."""
    import ca_backends
    import settings_store
    werte = {"MAILBOX_CONFIG": {"g1": {"primary": "neu@x.example", "smime": True}}, "CA_USER_CONFIG": {},
             "SMIME_AUTO_ENROLL_CA": "castle_acme"}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: werte[k] if k in werte else echt(k, *a))

    async def wege():
        return [{"name": "castle_acme", "label": "CASTLE", "auto": True, "ready": True},
                {"name": "assisted_manual", "label": "Assistiert manuell", "auto": False, "ready": True}]
    monkeypatch.setattr(ca_backends, "list_backends_aktuell", wege)
    pg = seite("/smime", breite=1280)
    pg.locator(".smime-user .zeile-mehr").first.click()                     # „…“: Bezug und Erneuerung

    def sichtbar():
        return {k: pg.locator(f'.{k}[data-email="neu@x.example"]').is_visible()
                for k in ("lc-portal-row", "lc-selfservice-box", "lc-auto-opts")}
    manuell = {"lc-portal-row": True, "lc-selfservice-box": True, "lc-auto-opts": False}
    selbst = {k: not v for k, v in manuell.items()}
    assert sichtbar() == selbst                                             # so kommt die Seite vom Server
    pg.select_option('select.lc-backend', "assisted_manual")
    assert sichtbar() == manuell
    pg.select_option('select.lc-backend', "castle_acme")
    assert sichtbar() == selbst


# ── Nachrichten an Postfachinhaber: Speichern ohne Änderung ──────────────────

def test_editor_speichert_unveraenderte_nachricht_nicht_als_datei(seite, monkeypatch, tmp_path):
    """Was der Editor wirklich schickt, für jede Nachricht: keine Datei, sonst fröre sie den Text ein. Mit einer
    Änderung entsteht eine, und die Seite sagt es."""
    import config
    import usermail
    verz = tmp_path / "templates"
    verz.mkdir()
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(verz))
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path / "data"))
    falsch = []
    for k in usermail.VORLAGEN:
        pg = seite(f"/template?name=usermail_{k}", breite=1280)
        pg.wait_for_function("() => document.getElementById('um-betreff').value.length > 0")
        with pg.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/meta")) as antwort:
            pg.evaluate("() => saveBuilder()")
        assert antwort.value.ok, k
        if list(verz.iterdir()):
            falsch.append(k)
            for p in verz.iterdir():
                p.unlink()
        if k == "cert_pending":
            pg.fill("#um-betreff", "Eigener Betreff")
            with pg.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/meta")):
                pg.evaluate("() => saveBuilder()")
            assert (verz / f"usermail_{k}.meta.json").exists() and not usermail.ist_standard(k)
            for p in verz.iterdir():
                p.unlink()
        pg.context.close()
    assert not falsch, f"unverändert gespeichert, trotzdem Datei: {falsch}"


# ── Neue Fassung der Bedingungen für den Zertifikatsbezug ────────────────────

def test_neue_zertifikatsbedingungen_banner_lesen_zustimmen(seite, monkeypatch, tmp_path):
    """Banner auf Übersicht und S/MIME-Seite; der Dialog zeigt den Text des Hubs und nimmt die Zustimmung an."""
    import aufgaben
    import config
    import hub_client
    import legal_consent
    import zert_bedingungen as zb
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(legal_consent, "_DB_PATH", tmp_path / "consent.db")
    monkeypatch.setattr(aufgaben, "_eingerichtet", lambda: True)
    aufgaben.vergessen()
    monkeypatch.setattr(hub_client, "is_registered", lambda: True)
    angenommen = []

    async def _text():
        return {"ok": True, "version": "3", "text": "Nutzungsbedingungen\nStand: Version 3\n\n1. Kosten\nJe <b>Bestellung</b>.\n"}

    async def _annehmen(version="1"):
        angenommen.append(version)
        return {"ok": True}

    async def _berechtigung():
        zb.merken({"terms_current_version": "3", "terms_accepted_version": "3", "terms_accepted": True})
        return {"ok": True}
    monkeypatch.setattr(hub_client, "cert_terms", _text)
    monkeypatch.setattr(hub_client, "cert_accept_terms", _annehmen)
    monkeypatch.setattr(hub_client, "cert_eligibility", _berechtigung)
    zb.merken({"terms_current_version": "3", "terms_accepted_version": "2", "terms_accepted": False})
    banner = '.aufgabe-banner[data-aufgabe^="vertragsbedingungen:"]'
    try:
        for pfad in ("/", "/smime"):
            pg = seite(pfad, breite=1100)
            assert "Zertifikatsbezug (Fassung 3)" in pg.locator(banner).inner_text()
        pg.locator(banner).get_by_text("Lesen und zustimmen").click()
        pg.wait_for_function("() => document.getElementById('rc-text').innerText.includes('Kosten')")
        assert "Je <b>Bestellung</b>." in pg.locator("#rc-text").inner_text()
        assert pg.locator("#rc-confirm-btn").is_disabled()
        pg.check("#rc-cb-0")
        with pg.expect_navigation():
            pg.click("#rc-confirm-btn")
        assert angenommen == ["3"] and pg.locator(banner).count() == 0
    finally:
        aufgaben.vergessen()


# ── Preisliste: Verweis auf den Katalog ──────────────────────────────────────

def test_preisliste_fuehrt_zum_katalog(seite, monkeypatch):
    """Der Verweis im Text springt zum Zertifikatsbezug und das Fenster verdeckt das Ziel nicht, auch beim zweiten Mal."""
    import legal_consent
    monkeypatch.setattr(legal_consent, "_LEGAL_DIR", WURZEL / "legal")
    for _ in range(2):
        pg = seite("/settings/connect", breite=1100)
        pg.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
        pg.evaluate("() => legalViewDoc('price-list')")
        verweis = pg.locator("#terms-text a", has_text="Zertifikatsbezug")
        verweis.wait_for()
        text = pg.locator("#terms-text").inner_text()
        assert "12,90 €" in text and "19,90 €" in text and "](/" not in text
        verweis.click()
        # Der Zertifikatsbezug steht unter Einstellungen → S/MIME; der Anker im Rechtstext führt dorthin.
        pg.wait_for_url("**/settings/smime#zertifikatskatalog")
        pg.wait_for_function("""() => { const k = document.getElementById('zertifikatskatalog');
          const o = k ? k.getBoundingClientRect().top : -1; return o >= 0 && o < innerHeight; }""")


def test_rechtstext_verweist_nur_auf_eigene_pfade(seite):
    pg = seite("/settings/connect", breite=1100)
    html = pg.evaluate("""() => _rechtstextHtml('[a](/settings#x) [b](javascript:alert(1)) [c](//fremd.example) [<img src=x>](/y)')""")
    assert html.count("<a ") == 2 and 'href="/settings#x"' in html and "<img" not in html


# ── Relay-Seite: Kacheln und Zahlen je Gerät ─────────────────────────────────

@pytest.fixture
def relay_daten(monkeypatch, tmp_path):
    import exo_mailboxes
    import mail_audit
    import relay_hosts
    import relay_stats
    monkeypatch.setattr(relay_stats, "DB_PATH", tmp_path / "rs.db")
    monkeypatch.setattr(relay_hosts, "DB_PATH", tmp_path / "rh.db")
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "ma.db")
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: {"max@firma.example"})
    mail_audit.init_db()
    for ip, name, tls, extern in (("10.99.0.7", "Scanner", True, False), ("10.99.0.8", "Etikettendrucker", False, True)):
        relay_hosts.speichern(ip, kommentar=name, extern=extern)
        for _ in range(3):
            relay_hosts.merke_zustellung(ip, tls=tls)
            relay_stats.merke(ip, "geraet@firma.example", ["max@firma.example"], 2048, tls=tls, extern=extern)
            mail_audit.log_event(sender="geraet@firma.example", recipients=["max@firma.example"], subject="Scan",
                                 message_id="", action="durchgereicht", relay_ip=ip, tls=tls)
    relay_stats.merke_abgelehnt("10.99.0.8")
    relay_hosts.merke_abweisung("10.99.0.9", "x@firma.example", ["max@firma.example"], "nicht in der Geräteliste")
    return relay_stats


def test_relay_zahlen_je_geraet(seite, relay_daten):
    pg = seite("/relay", breite=1280)
    pg.wait_for_function("() => { const z = document.querySelector('[data-relay-ip=\"10.99.0.8\"] [data-zahl=tls]'); return z && z.textContent !== '–'; }")
    zelle = lambda ip, art: pg.locator(f'tr[data-relay-ip="{ip}"] [data-zahl="{art}"]')          # noqa: E731
    assert [zelle("10.99.0.8", a).inner_text() for a in ("tls", "ziel", "abgelehnt")] == ["0 / 3", "0 / 3", "1"]
    assert zelle("10.99.0.8", "tls").get_attribute("data-zustand") == "warnung"
    assert zelle("10.99.0.7", "tls").inner_text() == "3 / 0" and zelle("10.99.0.7", "tls").get_attribute("data-zustand") is None
    assert pg.locator("#proto-body .zustand-text", has_text="Klartext").count() == 3
    assert "seit dem" in pg.locator("#zahlen-erfasst").inner_text()
    # Alle Spalten je Gerät ohne Rollen sichtbar
    assert pg.evaluate("() => { const e = document.getElementById('geraete-scroll'); return e.scrollWidth <= e.clientWidth; }")


def test_zeitraumwechsel_laesst_angefangene_eingaben_stehen(seite, relay_daten):
    pg = seite("/relay", breite=1280)
    feld = pg.locator('tr[data-relay-ip="10.99.0.7"] input').first
    feld.fill("Scanner Keller")
    with pg.expect_response(lambda r: "/api/relay/stats?tage=7" in r.url):
        pg.select_option("#geraete-zeitraum", "7")
    pg.wait_for_timeout(200)
    assert feld.input_value() == "Scanner Keller"


# ── Portal-Verwaltung: Verlauf und offene Zustellungen ───────────────────────

def test_portal_verlauf_und_probleme(seite, monkeypatch, tmp_path):
    from datetime import datetime, timedelta, timezone

    import handler
    import notification
    import portal_store
    import portal_zustellung as pz
    monkeypatch.setattr(portal_store, "_DB_PATH", tmp_path / "p.db")
    monkeypatch.setattr(portal_store, "_BLOB_DIR", tmp_path / "p")
    monkeypatch.setattr(handler, "_send_ndr", lambda *a, **k: None)
    monkeypatch.setattr(notification, "send_portal_notification", lambda *a, **k: False)
    monkeypatch.setattr(notification, "send_portal_reply", lambda *a, **k: False)
    beide = [portal_store.create_message("max@firma.at", "Max", an, "Angebot <b>1</b>", {})[0]
             for an in ("erna@partner.example", "karl@partner.example")]
    pz.antworten(portal_store.get_message(beide[0]), "x", "Erna", [])
    pz.benachrichtigen(beide[1], "l", "max@firma.at", "Max", "karl@partner.example", "Angebot", 30)
    uhr = [datetime.now(timezone.utc)]
    monkeypatch.setattr(pz, "_jetzt", lambda: uhr[0])
    for _ in range(8):
        uhr[0] += timedelta(minutes=61)
        pz.lauf()
    fehler = []
    pg = seite("/smime", breite=1100, vorher=lambda p: p.on("pageerror", lambda e: fehler.append(str(e))))
    pg.wait_for_selector("#portal-probleme .alert")
    assert pg.locator("#portal-probleme .alert").count() == 2 and pg.locator("#portal-msg-tbody tr").count() == 1
    pg.check("#portal-beendete")
    pg.wait_for_function("() => document.querySelectorAll('#portal-msg-tbody tr').length === 2")
    knopf = pg.locator("#portal-msg-tbody tr", has_text="karl@").locator("button", has_text="Verlauf")
    knopf.click()
    verlauf = pg.locator("tr[data-verlauf]")
    verlauf.wait_for()
    assert "Benachrichtigung gescheitert" in verlauf.inner_text() and "Gelöscht" in verlauf.inner_text()
    knopf.click()
    pg.wait_for_function("() => !document.querySelector('tr[data-verlauf]')")
    pg.locator("#portal-probleme button", has_text="Zur Kenntnis genommen").click()
    pg.wait_for_function("() => document.querySelectorAll('#portal-probleme .alert').length === 1")
    assert not fehler, fehler


# ── Neue Preisliste: Banner, ansehen, erledigt ───────────────────────────────

def test_neue_preisliste_banner_ohne_zustimmung(seite, monkeypatch, tmp_path):
    import aufgaben
    import legal_consent
    monkeypatch.setattr(legal_consent, "_LEGAL_DIR", WURZEL / "legal")
    monkeypatch.setattr(legal_consent, "_DB_PATH", tmp_path / "consent.db")
    monkeypatch.setattr(aufgaben, "_eingerichtet", lambda: True)
    with legal_consent._conn() as c:
        c.execute("INSERT INTO consents (document_id, version, content_hash) VALUES ('hub-terms', '1.0', 'x')")
    aufgaben.vergessen()
    banner = '.aufgabe-banner[data-aufgabe^="preisliste-neu:"]'
    try:
        pg = seite("/", breite=1100)
        if pg.is_visible("#meldungen-mehr"):          # weitere Meldungen der Testumgebung
            pg.click("#meldungen-mehr")
        assert "Zustimmen musst du nicht" in pg.locator(banner).inner_text()
        pg.locator(banner + " a").click()
        pg.wait_for_function("() => document.getElementById('rc-text').innerText.includes('19,90 €')")
        assert pg.locator("#rc-checks input").count() == 0 and "stimme" not in pg.locator("#reconsent-modal").inner_text()
        with pg.expect_navigation():
            pg.locator("#rc-confirm-btn", has_text="Gelesen").click()
        aufgaben.vergessen()
        pg.reload()
        assert pg.locator(banner).count() == 0
    finally:
        aufgaben.vergessen()


# ── Benachrichtigungen: Speichern direkt am geänderten Feld ──────────────────

@pytest.fixture
def benachrichtigungen(seite, monkeypatch):
    import exo_mailboxes
    import settings_store
    liste = [{"email": "Meldung@firma.example", "name": "Meldung", "type": "shared"},
             {"email": "max@firma.example", "name": "Max", "type": "user"}]
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda *a, **k: [])
    monkeypatch.setattr(exo_mailboxes, "as_sender_list", lambda: liste)
    echt = settings_store.public_view

    def oeffnen(absender="alt@firma.example", empfaenger=("max@firma.example",)):
        monkeypatch.setattr(settings_store, "public_view", lambda *a, **k: {
            **echt(*a, **k), "NOTIFICATION_MAILBOX": absender, "NOTIFICATION_RECIPIENTS": list(empfaenger),
            "NOTIFICATIONS_ENABLED": True, "NOTIFICATION_DG_EMAIL": "gruppe@firma.example"})
        gesendet = []

        def vorher(pg):
            def annehmen(route):
                gesendet.append((route.request.url.rsplit("/", 1)[-1], route.request.post_data_json))
                route.fulfill(json={"ok": True, "email": "gruppe-neu@firma.example", "fehler": 0})
            pg.route("**/api/mailboxes*", lambda r: r.fulfill(json={"ok": True, "mailboxes": liste}))
            pg.route("**/settings", lambda r: annehmen(r) if r.request.method == "POST" else r.continue_())
            pg.route("**/api/setup/notification-dg", annehmen)
        pg = seite("/settings", breite=390, vorher=vorher)
        pg.wait_for_function("_notifAllMailboxes.length > 0")
        return pg, gesendet
    return oeffnen


def _frei(pg):
    return pg.evaluate("""() => ['notif-dg-btn', 'tagesbericht-btn', 'gateway-name-btn']
        .filter(id => !document.getElementById(id).disabled)""")


@pytest.mark.parametrize("aendern,knopf,inhalt", [
    ("const e = document.getElementById('notif-mailbox'); e.value = 'Meldung@firma.example'; e.dispatchEvent(new Event('change'))",
     "notif-dg-btn", {"NOTIFICATION_MAILBOX": "Meldung@firma.example"}),
    ("addNotifRecipient('Meldung@firma.example')", "notif-dg-btn",
     {"recipients": ["max@firma.example", "Meldung@firma.example"], "accept_external": True, "name": "", "adresse": ""}),
    ("removeNotifRecipient('max@firma.example')", "notif-dg-btn", {"recipients": [], "accept_external": True, "name": "", "adresse": ""}),
    ("const e = document.getElementById('daily-report-time'); e.value = '06:30'; e.dispatchEvent(new Event('input'))",
     "tagesbericht-btn", None),
])
def test_benachrichtigungen_speichern_am_feld(benachrichtigungen, aendern, knopf, inhalt):
    pg, gesendet = benachrichtigungen()
    assert _frei(pg) == [], "beim Öffnen gibt es nichts zu sichern"
    pg.evaluate(aendern)
    assert _frei(pg) == [knopf], "genau der Knopf dieses Abschnitts"
    pg.click("#" + knopf)
    pg.wait_for_function("id => document.getElementById(id).disabled", arg=knopf)
    assert len(gesendet) == 1 and _frei(pg) == []
    if inhalt:
        assert gesendet[0][1] == inhalt
    feld = {"notif-dg-btn": "notif-recipients-list", "tagesbericht-btn": "daily-report-time"}[knopf]
    abstand = pg.evaluate("([a, b]) => document.getElementById(a).getBoundingClientRect().top - document.getElementById(b)"
                          ".getBoundingClientRect().bottom", [knopf, feld])
    assert 0 <= abstand < 300, f"{knopf} steht {abstand} px unter seinem Feld"


def test_benachrichtigungen_absender_ausserhalb_der_liste_bleibt_sichtbar(benachrichtigungen):
    pg, _ = benachrichtigungen()
    assert pg.input_value("#notif-mailbox") == "alt@firma.example"
    pg, _ = benachrichtigungen(absender="meldung@firma.example")
    assert pg.input_value("#notif-mailbox") == "Meldung@firma.example", "Groß- und Kleinschreibung ist kein Unterschied"
    assert pg.locator("#notif-mailbox option").count() == 4


def test_benachrichtigungen_neu_angelegter_absender_ist_speicherbar(benachrichtigungen):
    pg, _ = benachrichtigungen()
    pg.evaluate("_populateNotifMailboxSelect([], 'frisch@firma.example')")
    assert pg.input_value("#notif-mailbox") == "frisch@firma.example" and _frei(pg) == ["notif-dg-btn"]


def test_benachrichtigungen_hauptschalter_speichert_sofort(benachrichtigungen):
    pg, gesendet = benachrichtigungen()
    pg.uncheck("#notif-enabled")
    pg.wait_for_function("document.getElementById('notif-config-block').style.display === 'none'")
    assert gesendet == [("settings", {"NOTIFICATIONS_ENABLED": False})]


def test_benachrichtigungen_absender_nur_ohne_empfaenger_als_empfaenger(benachrichtigungen):
    pg, _ = benachrichtigungen()
    assert pg.evaluate("_notifRecipients") == ["max@firma.example"]
    pg, _ = benachrichtigungen(empfaenger=())
    assert pg.evaluate("_notifRecipients") == ["alt@firma.example"] and _frei(pg) == []
