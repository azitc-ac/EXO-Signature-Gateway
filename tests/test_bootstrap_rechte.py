"""Die Rechte der Administrator-Anmeldung stehen VOR dem Klick da.

Microsofts Zustimmungsseite fragt vier weitreichende delegierte Rechte ab; der
Assistent sagte vorher nur „Main-App und EXO-Konfiguration werden eingerichtet“
(Klicktest Relay 03.12.2026, M13 — dieselbe Form im Gateway). Eine Quelle:
`pkce.BOOTSTRAP_ZWECK`; Oberfläche und Doku müssen ihr folgen.
"""
from __future__ import annotations

import re
from pathlib import Path

import pkce

WURZEL = Path(__file__).resolve().parents[1]


def test_jedes_angefragte_recht_hat_einen_zweck():
    assert set(pkce.BOOTSTRAP_ZWECK) == set(pkce.BOOTSTRAP_SCOPES)
    assert all(z.strip() for z in pkce.BOOTSTRAP_ZWECK.values())


def test_vorlage_listet_alle_rechte():
    from webui import deps
    html = deps.templates.env.get_template("_bootstrap_rechte.html").render()
    for name, zweck in pkce.bootstrap_rechte():
        assert f"<code>{name}</code> — {zweck}" in html


def test_liste_steht_vor_beiden_anmeldeknoepfen():
    """Direkt davor: zwischen Liste und Knopf kein anderer Knopf."""
    s = (WURZEL / "app/webui/templates/setup.html").read_text(encoding="utf-8")
    for knopf in ('id="btn-azure-login"', 'id="btn-azure-login-retry"'):
        k = s.index(knopf)
        davor = s.rfind('{% include "_bootstrap_rechte.html" %}', 0, k)
        assert davor != -1, knopf
        assert s.count("<button", davor, k) == 1, knopf       # nur der Knopf selbst


def test_doku_nennt_dieselben_rechte_und_zwecke():
    doku = (WURZEL / "docs/installation.md").read_text(encoding="utf-8")
    abschnitt = doku[doku.index("Bei dieser Anmeldung fragt Microsoft"):]
    abschnitt = abschnitt[:abschnitt.index("\n\n", abschnitt.index("|---|"))]
    zeilen = dict(re.findall(r"^\| `([^`]+)` \| (.+?) \|$", abschnitt, re.M))
    assert zeilen == dict(pkce.bootstrap_rechte())
