"""Siegel und Schloss der Knopf-Symbole sind die Formen des Gateway-Zeichens.

static/favicon.svg ist die EINE Quelle des Zeichens. static/symbole/siegel.svg und
schloss.svg übernehmen deren Elemente unverändert (nur skaliert und zentriert über ein
umgebendes <g transform>); neu gezeichnet werden sie nicht. Der Test vergleicht die
Elementzeilen wörtlich.
"""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "app" / "webui" / "static"


def _elemente(svg: str, muster: str) -> list[str]:
    """Die (ggf. zweizeiligen) Elemente <path|circle|rect …/> in Quelltextform, Leerraum vereinheitlicht."""
    return [re.sub(r"\s+", " ", m) for m in re.findall(r"<(?:path|circle|rect)\b[^>]*?/>", svg, re.S)
            if re.search(muster, m)]


def uebernommen(symbol_svg: str, favicon_svg: str, muster: str) -> bool:
    quelle = _elemente(favicon_svg, muster)
    return bool(quelle) and all(e in _elemente(symbol_svg, muster) for e in quelle)


FAVICON = (STATIC / "favicon.svg").read_text(encoding="utf-8")
# Siegel: Wachssiegel-Pfad (rot, weißer Rand) und heller Haken; Schloss: Kreis, Körper, Bügel.
SIEGEL = r'fill="#b91c1c"|stroke="#fecaca"'
SCHLOSS = r'cx="50" cy="48"|x="44.5" y="47"|M46\.5,47'


def test_siegel_hat_pfad_und_haken_des_zeichens():
    svg = (STATIC / "symbole" / "siegel.svg").read_text(encoding="utf-8")
    assert len(_elemente(FAVICON, SIEGEL)) == 2
    assert uebernommen(svg, FAVICON, SIEGEL)


def test_schloss_hat_kreis_koerper_und_buegel_des_zeichens():
    svg = (STATIC / "symbole" / "schloss.svg").read_text(encoding="utf-8")
    assert len(_elemente(FAVICON, SCHLOSS)) == 3
    assert uebernommen(svg, FAVICON, SCHLOSS)


def test_gegenprobe_geaenderte_form_faellt_auf():
    siegel = (STATIC / "symbole" / "siegel.svg").read_text(encoding="utf-8")
    schloss = (STATIC / "symbole" / "schloss.svg").read_text(encoding="utf-8")
    assert not uebernommen(siegel.replace("M32.00,18.90", "M32.00,18.95", 1), FAVICON, SIEGEL)
    assert not uebernommen(schloss.replace('r="13"', 'r="12"', 1), FAVICON, SCHLOSS)
    assert not uebernommen(schloss.replace('stroke-width="2.2"', 'stroke-width="2"', 1), FAVICON, SCHLOSS)


def test_png_sind_aus_den_aktuellen_svg_gerendert():
    """Wer ein SVG ändert, rendert neu (tools/symbole_rendern.py): sonst liefert das Gateway das alte Bild."""
    import hashlib
    erwartet = dict(reversed(z.split("  ", 1)) for z in
                    (STATIC / "symbole" / "quellen.sha256").read_text().splitlines())
    namen = {"sammel", "umschlag", "abwesenheit", "abwesenheit-umriss", "verfassen", "schloss", "siegel", "zahnrad", "info"}
    assert {n.removesuffix(".svg") for n in erwartet} == namen
    for datei, summe in erwartet.items():
        assert hashlib.sha256((STATIC / "symbole" / datei).read_bytes()).hexdigest() == summe, datei
