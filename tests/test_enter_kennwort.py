"""Enter in einem Kennwortfeld löst den Knopf daneben aus, in jedem Kennwortfeld der Oberfläche."""
import re
from pathlib import Path

import pytest

from test_ui_browser import browser, seite, server  # noqa: F401

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
TEXTE = {p.name: p.read_text("utf-8") for p in VORLAGEN.glob("*.html")}
ALLES = "\n".join(TEXTE.values())
MINDESTENS = 25


def _attr(tag, name):
    m = re.search(r'(?<![\w-])' + name + r'="([^"]*)"', tag)
    return m[1] if m else ""


def _im_formular(text, pos):
    return text.rfind("<form", 0, pos) > text.rfind("</form", 0, pos)


def test_jedes_kennwortfeld_kennt_seinen_knopf():
    ueberwacht = {i.strip() for liste in re.findall(r'data-wache="([^"]*)"', ALLES) for i in liste.split(",")}
    behaelter = {b.lstrip("#") for b in re.findall(r'data-wache-container="([^"]*)"', ALLES)}
    ohne, n = [], 0
    for name, text in TEXTE.items():
        for m in re.finditer(r'<input\b[^>]*type="password"[^>]*>', text):
            n += 1
            feld, ziel = _attr(m[0], "id"), _attr(m[0], "data-enter")
            if ziel == "{{ knopf }}":                                    # gemeinsamer Baustein: Die Knöpfe nennen seine Aufrufer
                ziel = ",".join(re.findall(r"\{\{ " + name[1:-5] + r"\('[^']+', '([^']+)'", ALLES))
                assert ziel, f"{name} wird nirgends eingesetzt"
            if ziel:
                fehlt = [k for k in ziel.split(",") if f'id="{k.strip()}"' not in ALLES]
                assert not fehlt, f"{name}: {feld} nennt einen Knopf, den es nicht gibt: {fehlt}"
            elif not ("Enter" in _attr(m[0], "onkeydown") or feld in ueberwacht or _im_formular(text, m.start())
                      or any(0 <= text.rfind(f'id="{b}"', 0, m.start()) for b in behaelter)):
                ohne.append(f"{name}: {feld}")
    assert n >= MINDESTENS, f"nur {n} Felder gefunden, Suchmuster veraltet?"
    assert not ohne, ohne


def test_enter_drueckt_den_richtigen_knopf(seite):  # noqa: F811
    pg = seite("/settings/betrieb", breite=1000)
    pg.wait_for_load_state("load")
    pg.evaluate("""() => {
      document.querySelector('main').insertAdjacentHTML('afterbegin', `<div id="probe">
        <input type="password" id="p1" data-enter="k1,k2"><button id="k1">A</button><button id="k2">B</button>
        <input type="password" id="p2"><button id="k3" data-wache="p2">C</button>
        <input type="password" id="p3"><input type="text" id="t1" data-enter="k1"></div>`);
      window.__klicks = [];
      document.querySelectorAll('#probe button').forEach(k => { k.onclick = () => window.__klicks.push(k.id); }); }""")

    def enter(feld):
        pg.evaluate("window.__klicks = []")
        pg.press("#" + feld, "Enter")
        return pg.evaluate("window.__klicks")
    assert enter("p1") == ["k1"]
    pg.evaluate("document.getElementById('k1').style.display = 'none'")
    assert enter("p1") == ["k2"], "der erste sichtbare Knopf gilt"
    pg.evaluate("document.getElementById('k2').disabled = true")
    assert enter("p1") == [], "ein gesperrter Knopf bleibt gesperrt"
    assert enter("p2") == ["k3"], "der überwachende Knopf"
    assert enter("p3") == [] and enter("t1") == []


@pytest.mark.parametrize("zustand,knopf,weg", [("gesperrt", "Entsperren", "entsperren"), ("entsperrt", "Passphrase bestätigen", "pruefen")])
def test_ein_knopf_je_zustand_und_enter_loest_ihn_aus(seite, monkeypatch, zustand, knopf, weg):  # noqa: F811
    import notbetrieb_schluessel as nbs
    import settings_store
    monkeypatch.setitem(settings_store._data, "NOTBETRIEB_AKTIV", True)
    monkeypatch.setattr(nbs, "zustand", lambda: zustand)
    monkeypatch.setattr(nbs, "passphrase_bestaetigt", lambda: False)
    rufe = []

    def vorher(p):
        p.route("**/api/notbetrieb/verschluesselung/*", lambda r: (
            rufe.append((r.request.url.rsplit("/", 1)[1], r.request.post_data_json["passphrase"])),
            r.fulfill(status=200, content_type="application/json", body='{"ok": true}')))
    pg = seite("/notbetrieb#vorbereiten" if zustand == "entsperrt" else "/notbetrieb", breite=1200, vorher=vorher)
    pg.wait_for_load_state("load")
    knoepfe = [t for t in pg.locator("#nb-verschl-eingabe-block button").all_inner_texts() if t != "Neue Passphrase erzeugen"]
    assert knoepfe == [knopf]
    assert pg.locator("#nb-verschl-bestaetigen-hinweis").count() == (zustand == "entsperrt")
    pg.fill("#nb-verschl-eingabe", "eins zwei drei")
    pg.press("#nb-verschl-eingabe", "Enter")
    pg.wait_for_function("() => !document.getElementById('nb-verschl-msg').hidden")
    assert rufe == [(weg, "eins zwei drei")]


def test_entsperren_zaehlt_als_bestaetigung(monkeypatch):
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    import notbetrieb_schluessel as nbs
    from webui.routen import notbetrieb as route
    bestaetigt = []
    monkeypatch.setattr(nbs, "entsperren", lambda p: p == "richtig")
    monkeypatch.setattr(nbs, "zustand", lambda: "entsperrt")
    monkeypatch.setattr(nbs, "passphrase_bestaetigt", lambda: bool(bestaetigt))
    monkeypatch.setattr(nbs, "passphrase_bestaetigen", lambda p: bestaetigt.append(p) or True)

    class Anfrage:
        def __init__(self, wert):
            self.wert = wert

        async def json(self):
            return {"passphrase": self.wert}
    for wert in ("falsch", "richtig", "richtig"):
        with ThreadPoolExecutor(1) as faden:               # eigener Faden: Im Haupt-Faden läuft die Schleife des Browsers
            faden.submit(asyncio.run, route.api_verschluesselung_entsperren(Anfrage(wert), _user="admin")).result()
    assert bestaetigt == ["richtig"], "nur die richtige, und nur einmal"
