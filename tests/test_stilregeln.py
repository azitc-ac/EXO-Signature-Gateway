"""Stilregeln, die still brechen können.

Hängt die feste Kopfzeile der Postfachtabelle allein an `min-width: 1100px`,
fällt ein verkleinertes Browserfenster am Rechner in die Telefon-Behandlung —
schmal, aber mit Maus, und dort ist der waagerechte Rollbalken genauso schwer
zu erreichen; die Titelleiste scrollt heraus.

Die eigentliche Falle steckt aber tiefer und ist die, gegen die hier geprüft
wird: `position: sticky` bezieht sich auf den nächsten Rollbereich. Der Wrapper
IST einer, weil er `overflow-x: auto` trägt. Ohne eigene Höhe rollt er senkrecht
nicht — dann klebt dort nichts, ganz gleich wie richtig die `sticky`-Regel
aussieht. Trennt jemand später `max-height` und `position: sticky` in
verschiedene Media-Blöcke, ist die Kopfzeile lautlos wieder weg.

Das ist eine Textprüfung und kein Ersatz für den Blick in den Browser. Sie
fängt genau den Rückbau, der niemandem auffällt: Bei 900x700 rutscht die
Kopfzeile ohne die Regel auf y=-39, mit ihr bleibt sie stehen.
"""
import re
from pathlib import Path

import pytest

STIL = Path(__file__).resolve().parent.parent / "app" / "webui" / "static" / "style.css"


@pytest.fixture(scope="module")
def css() -> str:
    """OHNE Kommentare.

    Eine Suche im Rohtext nach `max-height` bliebe grün, wenn die Eigenschaft
    aus der Regel verschwindet und nur noch im erklärenden Kommentar steht —
    sie spräche auf den Kommentar an.
    """
    return re.sub(r"/\*.*?\*/", "", STIL.read_text(encoding="utf-8"), flags=re.S)


def _block(css: str, bedingung: str) -> str:
    """Inhalt des @media-Blocks mit dieser Bedingung."""
    i = css.index("@media " + bedingung)
    tiefe, start = 0, css.index("{", i)
    for j in range(start, len(css)):
        if css[j] == "{":
            tiefe += 1
        elif css[j] == "}":
            tiefe -= 1
            if tiefe == 0:
                return css[start:j]
    raise AssertionError("Block nicht geschlossen: " + bedingung)


def test_kopfzeile_und_ausschnitt_stehen_im_selben_block(css):
    """Getrennt wirkt die klebende Kopfzeile nicht — siehe Modulkopf."""
    block = _block(css, "(pointer: fine), (min-width: 1100px)")
    assert "overflow: auto" in block, "ohne senkrechtes Rollen klebt nichts"
    assert "position: sticky" in block, "die Kopfzeile klebt nicht"
    assert ".tabellen-rollbereich thead th" in block


def test_keine_untergrenze_fuer_den_ausschnitt(css):
    """Eine `min-height` schiebt die Unterkante in niedrigen Fenstern wieder
    aus dem Bild — und damit den waagerechten Rollbalken ausser Reichweite,
    also genau das, was die Regel verhindern soll.

    Bei 900x540: mit `min-height: 300px` endet der Ausschnitt bei 661 in einem
    540 hohen Fenster, ohne bei 524.
    """
    block = _block(css, "(pointer: fine), (min-width: 1100px)")
    assert "min-height" not in block, \
        "Untergrenze wieder da — der Rollbalken rutscht in niedrigen Fenstern raus"


def test_die_hoehe_wird_gemessen_und_nicht_geraten(css):
    """Der Abstand von der Seitenoberkante bis zur Tabelle hängt davon ab, was
    darüber steht. In CSS ist er nicht auszudrücken; ein geratenes
    `calc(100vh - 240px)` liegt um 90 bis 120px daneben. Die Höhe kommt deshalb aus dem Skript
    — und die Stelle, die sie setzt, muss es auch geben."""
    # Ein gemeinsamer Baustein in base.html (rollbereichHoehe),
    # den die Postfachliste beim Zeichnen ruft; er hängt sich selbst an resize.
    vorlagen = STIL.parent.parent / "templates"
    basis = (vorlagen / "base.html").read_text(encoding="utf-8")
    seite = (vorlagen / "mailboxes.html").read_text(encoding="utf-8")
    assert "function rollbereichHoehe(box, rueckfall)" in basis, "die Messung fehlt"
    kern = basis[basis.index("function rollbereichHoehe"):]
    assert "addEventListener('resize'" in kern[:kern.index("box.style.maxHeight = platz")], \
        "die Messung muss auch beim Fensterwechsel laufen"
    assert "rollbereichHoehe(document.querySelector('.tabellen-rollbereich'))" in seite, \
        "die Postfachliste ruft die Messung nicht"
    assert "max-height" not in _block(css, "(pointer: fine), (min-width: 1100px)"), \
        "feste Hoehe im Stil — sie ueberschreibt die gemessene nicht, aber sie raet wieder"


def test_tabelle_haengt_nicht_allein_an_der_fensterbreite(css):
    """Ein verkleinertes Fenster am Rechner ist schmal, aber kein Telefon."""
    stelle = css.index(".tabellen-rollbereich thead th")
    davor = css[:stelle]
    bedingung = davor[davor.rindex("@media"):].splitlines()[0]
    assert "pointer: fine" in bedingung, \
        f"Tabelle wieder allein an die Breite gebunden: {bedingung.strip()}"


def test_vorschau_klebt_ab_der_gemessenen_umbruchschwelle(css):
    """Die beiden Baukasten-Spalten stehen bis 760px nebeneinander. Eine
    höhere Grenze liesse die Vorschau davonrollen, obwohl daneben Platz ist."""
    stelle = css.index(".baukasten-vorschau")
    davor = css[:stelle]
    bedingung = davor[davor.rindex("@media"):].splitlines()[0]
    treffer = re.findall(r"min-width:\s*(\d+)px", bedingung)
    assert treffer, f"keine Breitengrenze gefunden: {bedingung.strip()}"
    assert min(int(t) for t in treffer) <= 760, \
        f"Vorschau klebt erst ab {min(treffer)}px, die Spalten stehen ab 760px nebeneinander"


def test_fliesstext_bleibt_schmal(css):
    """`main.weit` gilt nur für Seiten, die es anfordern. Würde die Breite auf
    `main` selbst gehoben, liefen Einstellungs- und Rechtstexte über die volle
    Bildschirmbreite."""
    assert re.search(r"^main\s*\{[^}]*max-width:\s*960px", css, re.M), \
        "die Grundbreite von 960px wurde verändert"
    assert "main.weit" in css


def test_seitenbreite_je_seitentyp():
    """Die volle Breite ist die Ausnahme: nur Seiten, deren Tabellen sie füllen. Alles andere wirkt darauf leer."""
    vorlagen = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
    klasse = {p.name: m[1] for p in vorlagen.glob("*.html")
              if (m := re.search(r"block main_klasse %\}(\w+)\{%", p.read_text("utf-8")))}
    assert {n for n, k in klasse.items() if k == "weit"} == {"mails.html", "log.html", "relay.html", "aenderungen.html"}
    assert {n for n, k in klasse.items() if k == "mittel"} == {"mailboxes.html", "template_editor.html", "kampagnen.html"}
    assert set(klasse.values()) == {"weit", "mittel"}
    assert re.search(r"main\.mittel \{ max-width: 1280px", (vorlagen / "base.html").read_text("utf-8"))
