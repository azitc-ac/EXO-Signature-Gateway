"""Die Reiterleiste steht auf jedem Reiter an derselben Stelle.

Springt die Leiste beim Wechsel zwischen zwei Reitern um einige Pixel, weil nur
eine der Seiten über der Leiste eine Überschrift oder einen Hinweis trägt, wandert
das Ziel unter dem Zeiger davon: Man klickt auf „Signatur“, und „S/MIME“ steht
plötzlich dort, wo gerade der Mauszeiger war.

Gemessen wird nicht nach Augenmaß, sondern die Oberkante (`getBoundingClientRect().top`)
jeder Leiste. Welche Seiten zu einer Leiste gehören, wird ermittelt, nicht gepflegt:
Alle HTML-Seiten aus routes_snapshot.json werden geöffnet, jede `ul.nav-sub-tabs`
bildet über die Ziele ihrer Reiter eine Gruppe, und innerhalb einer Gruppe darf die
Oberkante um höchstens TOLERANZ_PX abweichen. Gemessen wird in der Breite für den
Schreibtisch und der für das Telefon, jeweils nach dem Laden.

Die Gegenprobe steht darunter: Ein Hinweis, der nur auf einer Seite über der Leiste
erscheint, MUSS den Test rot machen (sonst misst er nichts).
"""
import json
from pathlib import Path

import pytest

from test_ui_browser import _infrastruktur_fehlt, browser, server  # noqa: F401
from beispieldaten import beispieldaten_anlegen as _beispieldaten_anlegen  # noqa: E402

TOLERANZ_PX = 1
BREITEN = (1440, 393)
NICHT_AUFRUFEN = {"/log/stream", "/auth/logout", "/auth/callback", "/auth/start",
                  "/auth/start-redirect", "/auth/login/microsoft"}

# Seiten, die zu einer Leiste gehören, aber bewusst abweichen — NUR mit Grund.
# Leer ist der Sollzustand.
ABWEICHUNG_AKZEPTIERT: dict[str, str] = {
    "/debug": "Supportseite ohne Menüpunkt und ohne aktiven Reiter, trägt über der Leiste einen "
              "eigenen Titel und einen Warnhinweis; man erreicht sie nur über die Adresse, "
              "nie durch einen Reiterwechsel",
}

MESSUNG = """() => [...document.querySelectorAll('ul.nav-sub-tabs')].map(ul => {
  const r = ul.getBoundingClientRect();
  return { ziele: [...ul.querySelectorAll('a.nav-sub-tab')].map(a => a.getAttribute('href')),
           oben: r.top + window.scrollY, sichtbar: r.width > 0 && r.height > 0 };
})"""


def _seiten() -> list[str]:
    schnappschuss = Path(__file__).parent / "routes_snapshot.json"
    return sorted(r["pfad"] for r in json.loads(schnappschuss.read_text())
                  if "GET" in r["methoden"] and "{" not in r["pfad"]
                  and not r["pfad"].startswith(("/static", "/api"))
                  and r["pfad"] not in NICHT_AUFRUFEN)


def _baender_ausschalten(mp):
    """Betriebsbänder und Aufgaben-Banner stehen je nach Zustand des Prozesses über der Leiste
    (Scheduler-Stillstand, Zustellfehler, Aufgaben …) und schieben sie um ihre Höhe nach unten. Dieser
    Zustand hängt von Tests ab, die vorher im selben Prozess liefen, und von der Auslastung — die
    Messung wackelte unter `-n auto` (je Seite wurde einmal gemessen, auf einzelnen Seiten stand ein
    Band, auf anderen nicht). Gemessen wird die Lage der Leiste, nicht die Bänder: Sie fehlen hier
    deterministisch auf allen Seiten."""
    from webui import deps
    g = deps.templates.env.globals
    for name in ("bilanz_gemeldet", "bypass_gemeldet", "exo_abgewiesen_gemeldet", "gate_offen_gemeldet",
                 "notfall_gemeldet", "ooo_zugriff_gemeldet", "scheduler_steht", "waechter_gemeldet",
                 "wartung_gemeldet", "lernmodus_rest_min"):
        mp.setitem(g, name, lambda: None)
    mp.setitem(g, "ruecklauf_anzahl", lambda: 0)
    mp.setitem(g, "zustellfehler_stand", lambda: {"wiederholt": 0, "aufgegeben": 0})
    mp.setitem(g, "aufgaben_offen", lambda: [])


@pytest.fixture(scope="module")
def sitzung(browser, server):  # noqa: F811
    import sso
    mp = pytest.MonkeyPatch()
    mp.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-oberflaeche")
    mp.setattr(sso, "_noch_gueltig", lambda p: True)
    _beispieldaten_anlegen(mp)
    _baender_ausschalten(mp)
    yield sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    mp.undo()


def _ruhe_abwarten(pg, hoechstens_ms=8000):
    """Warten, bis das Layout steht: Seite geladen, Schriften da, und die Lage jeder Leiste hat sich in
    drei aufeinanderfolgenden Abfragen (80 ms) nicht mehr geändert. Statt fester 350 ms, die unter
    Last zu kurz sind."""
    try:
        pg.wait_for_load_state("load", timeout=hoechstens_ms)
        pg.evaluate("() => document.fonts ? document.fonts.ready.then(() => true) : true")
    except Exception:                                          # noqa: BLE001
        pass
    letzte, gleich = None, 0
    for _ in range(hoechstens_ms // 80):
        jetzt = pg.evaluate("() => [document.body.scrollHeight, ...[...document.querySelectorAll('ul.nav-sub-tabs')]"
                            ".map(u => u.getBoundingClientRect().top + window.scrollY)]")
        gleich = gleich + 1 if jetzt == letzte else 0
        if gleich >= 3:
            return
        letzte = jetzt
        pg.wait_for_timeout(80)


def _messen(browser, server, keks, breite, vorher=None):  # noqa: F811
    """{gruppe: {seite: oberkante}} über alle HTML-Seiten. `vorher(pg, pfad)` darf
    die Seite vor der Messung verändern (nur für die Gegenprobe)."""
    import sso
    ctx = browser.new_context(viewport={"width": breite, "height": 900})
    ctx.add_cookies([{"name": sso.SESSION_COOKIE, "value": keks, "domain": "127.0.0.1", "path": "/"}])
    pg = ctx.new_page()
    pg.on("dialog", lambda d: d.accept())
    gruppen: dict[str, dict[str, float]] = {}
    for pfad in _seiten():
        try:
            antwort = pg.goto(f"{server}{pfad}", wait_until="domcontentloaded", timeout=30000)
        except Exception:                                      # noqa: BLE001
            continue
        if not antwort or antwort.status != 200 or "html" not in (antwort.headers.get("content-type") or ""):
            continue
        _ruhe_abwarten(pg)
        if vorher:
            vorher(pg, pfad)
        for leiste in pg.evaluate(MESSUNG):
            if leiste["sichtbar"] and len(leiste["ziele"]) > 1:
                gruppen.setdefault("|".join(leiste["ziele"]), {})[pfad] = leiste["oben"]
    ctx.close()
    return gruppen


def _abweichungen(gruppen):
    fehler = []
    for ziele, seiten in gruppen.items():
        seiten = {p: y for p, y in seiten.items() if p not in ABWEICHUNG_AKZEPTIERT}
        if not seiten:
            continue
        ref = min(seiten.values())
        if max(seiten.values()) - ref > TOLERANZ_PX:
            fehler.append((ziele.split("|")[:2], {p: round(y, 1) for p, y in sorted(seiten.items())}))
    return fehler


@pytest.mark.parametrize("breite", BREITEN)
def test_oberkante_der_reiterleiste_ist_auf_allen_reitern_gleich(browser, server, sitzung, breite):  # noqa: F811
    gruppen = _messen(browser, server, sitzung, breite)
    # Ohne Leisten wäre der Test leer — die Einstellungen und die Signaturen haben je eine.
    assert len(gruppen) >= 2, f"Es wurden nur {len(gruppen)} Reiterleisten gefunden: {list(gruppen)}"
    assert sum(len(s) for s in gruppen.values()) >= 10, gruppen
    fehler = _abweichungen(gruppen)
    assert not fehler, (f"Bei {breite}px springt die Reiterleiste (Oberkante in px je Seite): "
                        + json.dumps(fehler, ensure_ascii=False))


def test_gegenprobe_hinweis_ueber_der_leiste_wird_erkannt(browser, server, sitzung):  # noqa: F811
    """Auf einer einzigen Seite einer Gruppe schiebt ein Block die Leiste nach unten —
    die Messung MUSS das als Abweichung melden."""
    def schieben(pg, pfad):
        if pfad == "/settings/smime":
            pg.evaluate("""() => { const ul = document.querySelector('ul.nav-sub-tabs');
              const d = document.createElement('div'); d.style.height = '50px';
              ul.parentNode.insertBefore(d, ul); }""")
    gruppen = _messen(browser, server, sitzung, 1440, vorher=schieben)
    fehler = _abweichungen(gruppen)
    assert fehler and any("/settings/smime" in seiten for _, seiten in fehler), fehler
