"""Auswahlfelder tragen einen Namen, und lange Postfachlisten lassen sich durchsuchen."""
import re
from pathlib import Path

import pytest

from test_ui_browser import browser, seite, server  # noqa: F401 — Fixtures

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
SEITEN = [("/richtlinienergebnis", "rl-email-sel"), ("/preview", "email-sel")]


def _postfaecher(n):
    return {"ok": True, "mailboxes": [{"email": f"person{i}@firma.example", "name": f"Person {i}"} for i in range(n - 1)] + [
        {"email": "j.mueller@firma.example", "name": "Jörg Müller"}]}


def ohne_namen(quelle: str) -> list[str]:
    """<select> ohne Beschriftung: weder aria-label noch label for noch innerhalb eines label. Zeilen über
    `row(`/`beschriftet(` verknüpft der Editor selbst."""
    fuer, aus = set(re.findall(r'for="([^"]+)"', quelle)), []
    for m in re.finditer(r"<select\b(?=[ >])[^>]*>", quelle):
        t, vor = m.group(0), quelle[max(0, m.start() - 260):m.start()]
        i = re.search(r'\bid="([^"]+)"', t)
        zeile = quelle[quelle.rfind("\n", 0, m.start()) + 1:m.start()]
        if ("aria-label" in t or (i and i.group(1) in fuer) or vor.rfind("<label") > vor.rfind("</label")
                or zeile.lstrip().startswith(("//", "*")) or re.search(r"\brow\([^\n]*$|\brow\('[^']+', `<span[^\n]*\n\s*$", vor)
                or "blockPropChange(this)" in t and "${" in t and "return `" in zeile):
            continue
        aus.append(t[:90])
    return aus


def test_jedes_auswahlfeld_hat_einen_namen():
    funde = {p.name: f for p in sorted(VORLAGEN.glob("*.html")) if (f := ohne_namen(p.read_text(encoding="utf-8")))}
    assert funde == {}
    assert ohne_namen('<label>Art</label><select id="x">') == ['<select id="x">']


@pytest.mark.parametrize("pfad, feld", SEITEN)
def test_suchfeld_bei_vielen_postfaechern(seite, pfad, feld):  # noqa: F811
    def vorher(pg):
        pg.route("**/api/mailboxes/namen*", lambda r: r.fulfill(json=_postfaecher(40)))
    pg = seite(pfad, vorher=vorher)
    suche = pg.get_by_role("combobox", name="Postfach suchen")
    suche.wait_for(timeout=8000)
    suche.fill("mueller")
    pg.locator(f"#{feld}-suche-liste [role=option]").first.click()
    assert pg.eval_on_selector(f"#{feld}", "e => e.value") == "j.mueller@firma.example"
    assert suche.input_value() == ""
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "Telefonbreite"


def test_kein_suchfeld_bei_wenigen(seite):  # noqa: F811
    pg = seite("/richtlinienergebnis", vorher=lambda p: p.route(
        "**/api/mailboxes/namen*", lambda r: r.fulfill(json=_postfaecher(4))))
    pg.wait_for_function("document.querySelectorAll('#rl-email-sel option').length === 5")
    assert not pg.locator("#rl-email-sel-suche").is_visible()


def test_editorzeile_beschriftung_gehoert_zum_feld(seite):  # noqa: F811
    """Die zwei Hilfsfunktionen aus der Vorlage, im Browser ausgeführt."""
    quelle = (VORLAGEN / "template_editor.html").read_text(encoding="utf-8")
    a = quelle.index("let _feldNr = 0;")
    skript = quelle[a:quelle.index("function bedingungZeile", a)]
    pg = seite("/template")
    r = pg.evaluate("""(skript) => { const d = document.createElement('div'); document.body.appendChild(d);
        const f = new Function('esc', skript + '; return beschriftet;')(esc);
        d.innerHTML = f('Ecken', '<select name="radius"><option>1</option></select>')
                    + f('Breite', '<input type="text" name="w">') + f('Eigen', '<input id="x1" name="e">') + f('Text', 'nur Text');
        return [...d.querySelectorAll('label')].map(l => [l.textContent, l.control && l.control.name]); }""", skript)
    assert r == [["Ecken", "radius"], ["Breite", "w"], ["Eigen", "e"], ["Text", None]]


def test_im_editor_trifft_jede_beschriftung_ihr_feld(seite, monkeypatch, tmp_path):  # noqa: F811
    import json

    import config
    import signature_engine
    (tmp_path / "probe.html").write_text("<p>x</p>", encoding="utf-8")
    (tmp_path / "probe.meta.json").write_text(json.dumps({"version": 1, "kind": "signatur", "global": {}, "blocks": [
        {"id": "1", "type": "text", "text": "eins"}, {"id": "2", "type": "text", "text": "zwei"},
        {"id": "3", "type": "box", "blocks": []}]}), encoding="utf-8")
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    signature_engine._reload_env()
    pg = seite("/template?name=probe", breite=1280)
    pg.wait_for_selector(".block-card")
    for i in range(pg.locator(".block-card .block-type-badge").count()):
        pg.locator(".block-card .block-type-badge").nth(i).click()
    pg.wait_for_selector(".prop-row label")
    r = pg.evaluate("""() => { const zeilen = [...document.querySelectorAll('.prop-row')];
        const ohne = zeilen.filter(z => z.querySelector('input:not([type=file]),select,textarea')
            && !z.querySelector('input:not([type=file]),select,textarea').labels.length
            && !z.querySelector('[aria-label]')).map(z => z.textContent.trim().slice(0, 40));
        const falsch = zeilen.map(z => z.querySelector('label')).filter(l => l && l.control && !l.closest('.prop-row').contains(l.control))
            .map(l => l.textContent);
        const ids = [...document.querySelectorAll('[id]')].map(e => e.id);
        return {n: zeilen.length, ohne, falsch, doppelt: ids.filter((x, i) => ids.indexOf(x) !== i)}; }""")
    assert r["n"] >= 6 and r["ohne"] == [] and r["falsch"] == [] and r["doppelt"] == [], r
