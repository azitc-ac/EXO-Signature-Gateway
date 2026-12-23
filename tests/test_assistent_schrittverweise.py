"""Verweise auf Schritte des Einrichtungsassistenten nennen die richtige Nummer.

Feste Nummern im Fließtext driften bei jeder neuen Karte, und welche Nummer ein
Schritt trägt, hängt von der Betriebsart ab. Deshalb:

* In der Vorlage des Assistenten steht keine Nummer, jeder Verweis kommt aus
  setup_schritte.verweis(); gerendert passt er zur Karte, auf die er zeigt.
* Andere Seiten und Meldungen des Servers nennen den Titel des Schritts.
"""
import html as _html
import re
from pathlib import Path

import pytest

import setup_schritte
from test_seiten import client  # noqa: F401  (Fixture)
from test_setup_schritte import _seite

APP = Path(__file__).resolve().parent.parent / "app"
SETUP = APP / "webui" / "templates" / "setup.html"


def _karten(text: str) -> dict[str, str]:
    """Nummer → Titel der nummerierten Karten, wie sie auf der Seite stehen."""
    return {n: _html.unescape(t) for n, t in re.findall(
        r'<span class="step-badge">(\d+)</span>\s*<span class="step-title">([^<]+)</span>', text)}


def _sichtbar(text: str) -> str:
    text = re.sub(r"\{#.*?#\}", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return "\n".join(z for z in text.splitlines() if not z.strip().startswith("//"))


def test_vorlage_enthaelt_keine_feste_nummer():
    text = _sichtbar(SETUP.read_text(encoding="utf-8"))
    assert not re.findall(r"Schritt\s+\d+[^\n]{0,40}", text)
    assert not re.findall(r'class="step-badge"[^>]*>\d', text)


@pytest.mark.parametrize("smime", [True, False])
@pytest.mark.parametrize("modus", setup_schritte.MODI)
def test_jeder_schrittverweis_nennt_den_passenden_titel(client, monkeypatch, modus, smime):  # noqa: F811
    seite = _seite(client, monkeypatch, modus, smime)
    karten = _karten(seite)
    assert len(karten) >= 9 and "Entra-Login" in karten.values(), karten
    verweise = re.findall(r"Schritt\s+(\d+)\s*\(([^)]*)\)", _sichtbar(seite))
    assert verweise, "Suchlauf findet nichts"
    fehler = [(n, t) for n, t in verweise if karten.get(n) != _html.unescape(t)]
    assert not fehler, (modus, fehler)
    for ziel, n in re.findall(r'<a href="#(step-[\w-]+)">Schritt\s+(\d+)', seite):
        assert setup_schritte.nummern(modus, smime)[ziel] == int(n), (modus, ziel, n)


def test_andere_stellen_nennen_den_titel_statt_der_nummer():
    fehler = {}
    muster = re.compile(r"(?:Einrichtung|Einrichtungs-?[Aa]ssistent\w*)[^.<\n]{0,20}?Schritt\s+\d+"
                        r"|Schritt\s+\d+[^.<\n]{0,5}im Einrichtungs|Schritt\s+\d+\s*\((?:Entra|EXO|Connector)")
    for datei in [*SETUP.parent.glob("*.html"), *APP.glob("*.py"), *(APP / "webui").rglob("*.py")]:
        # Schritt 1 (Kennwort) steht in jeder Betriebsart vorn und bleibt es.
        treffer = [m for m in muster.findall(_sichtbar(datei.read_text(encoding="utf-8")))
                   if not re.search(r"Schritt\s+1\b", m)]
        if treffer:
            fehler[datei.name] = treffer
    assert not fehler, fehler
