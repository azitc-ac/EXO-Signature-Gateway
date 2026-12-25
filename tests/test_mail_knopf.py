"""Knöpfe und Absätze in den Mails des Gateways, gerendert in Handybreite."""
import ast
import re
from pathlib import Path

import pytest

from test_ui_browser import browser, server  # noqa: F401

import notification
import usermail

APP = Path(__file__).resolve().parent.parent / "app"
LINK = "https://gateway.firma.at/erneuerung/abwahl/" + "x9" * 60


def test_nur_ein_baustein_baut_knoepfe():
    """Ein farbig hinterlegter Link außerhalb von notification._knopf liefe wieder eigene Wege (Größe, Umbruch)."""
    fremd = []
    for datei in APP.rglob("*.py"):
        text = datei.read_text(encoding="utf-8")
        if "text-decoration:none" not in text:
            continue
        for f in ast.walk(ast.parse(text)):
            if not isinstance(f, ast.FunctionDef) or f.name == "_knopf":
                continue
            stuecke = "".join(k.value for k in ast.walk(f) if isinstance(k, ast.Constant) and isinstance(k.value, str))
            if re.search(r"<a [^>]*background[^>]*text-decoration:none|<a [^>]*text-decoration:none[^>]*background", stuecke):
                fremd.append(f"{datei.name}:{f.name}")
    assert not fremd, f"eigener Mailknopf statt notification._knopf: {fremd}"


def _seite(browser, breite, html):  # noqa: F811
    pg = browser.new_context(viewport={"width": breite, "height": 800}).new_page()
    pg.set_content('<meta name="viewport" content="width=device-width">' + html)
    return pg


@pytest.mark.parametrize("breite", [320, 375])
def test_knopf_ist_am_handy_ein_block_und_die_mail_bleibt_schmal(browser, breite):  # noqa: F811
    html = notification._html_wrap("Titel", "#1e40af", notification._link_knopf(LINK, "Automatische Verlängerung abschalten"))
    pg = _seite(browser, breite, html)
    masse = pg.evaluate("""() => { const a = document.querySelector('a'); return {
        teile: a.getClientRects().length, hoch: a.getBoundingClientRect().height,
        flaeche: a.getBoundingClientRect().width / a.closest('td').getBoundingClientRect().width,
        breit: document.documentElement.scrollWidth}; }""")
    assert masse["teile"] == 1 and masse["hoch"] >= 48 and masse["flaeche"] > 0.98
    assert masse["breit"] <= breite, "der Ersatzlink macht die Mail breiter als das Handy"


def test_absaetze_an_mitarbeiter_haben_abstand_und_signaturen_nicht():
    import template_builder
    intern = [k for k, v in usermail.VORLAGEN.items() if v["gruppe"] == "intern"]
    assert "einwilligung" in intern
    html = usermail.rendern("einwilligung", empfaenger="max@firma.at", ca="Muster")[1]
    assert html.count("padding:0 0 12px") >= 4
    assert "padding:0 0 12px" not in template_builder.render_html({"blocks": [{"type": "text", "text": "Max"}]})


def test_kleine_graue_schrift_kommt_in_mitarbeitermails_nicht_mehr_vor():
    from ca_backends import get_backend
    texte = [usermail.rendern(k, empfaenger="max@firma.at", ca="Muster", **{
        a: b for a, b in v["beispiel"].items() if a not in ("empfaenger", "ca")})[1]
        for k, v in usermail.VORLAGEN.items() if v["gruppe"] == "intern"]
    texte += [get_backend(n).get_instructions_html("max@firma.at", 5, "01.01.2027", LINK, {})
              for n in ("assisted_manual", "castle_acme")]
    texte.append(notification._link_knopf(LINK, "Ansehen"))
    for t in texte:
        t = re.sub(r"font-size:(\d+)px;line-height:\1px", "", t)          # Abstandszeilen ohne Text
        assert not re.search(r"font-size:(1[0-3]px|[6-9]pt|10pt)", t), t[:200]
