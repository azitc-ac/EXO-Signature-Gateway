"""Verfassen-Add-in: Banner und Disclaimer kommen aus DERSELBEN Entscheidung wie im
Mailweg (policies.entscheiden), gefiltert nach „kommt vom Add-in“.

Die Vorgaben (Banner/Disclaimer nur Gateway) lassen die Antwort des Add-ins
unverändert; sonst liegt der Zusatz mit eigenen Markierungen hinter der Signatur.
"""
import re
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))
sys.path.insert(0, str(WURZEL / "tests"))

import policies  # noqa: E402
from test_addin_verfassen import umgebung, rendern, _abruf, _token  # noqa: E402,F401

ERIKA = "erika@firma-test.example"


def _namen(html: str) -> list[str]:
    return re.findall(r"<p>SIG \S+ (\S+)</p>", html)


@pytest.fixture
def richtlinie(umgebung):
    umgebung["TEMPLATE_POLICIES"] = {"sig": "default", "banner": "Ban", "disclaimer": "Dis"}
    return umgebung


def _abrufen():
    code, body, _k = _abruf("Bearer " + _token())
    assert code == 200
    return body


def test_vorgaben_aendern_die_antwort_nicht(richtlinie, rendern):
    body = _abrufen()
    assert _namen(body["html"]) == ["default"]
    assert "zusatz" not in body and "exo-zusatz" not in body["html"]


def test_zusatz_vom_addin_liegt_hinter_der_signatur_mit_eigenen_markierungen(richtlinie, rendern):
    richtlinie.update(BAUSTEIN_BANNER_ADDIN=True, BAUSTEIN_DISCLAIMER_ADDIN=True)
    body = _abrufen()
    assert _namen(body["html"]) == ["default", "Ban", "Dis"]
    assert body["zusatz"] == ["banner", "disclaimer"]
    assert body["html"].index("exo-sig-start") < body["html"].index("exo-zusatz-start")
    assert 'id="exo-zusatz-s"' in body["html"]
    # die Markierung der Signatur steht NUR um die Signatur
    assert body["html"].count('id="exo-sig-s"') == 1


def test_route_und_mailweg_sehen_dieselben_bausteine(richtlinie, rendern):
    richtlinie.update(BAUSTEIN_BANNER_ADDIN=True, BAUSTEIN_DISCLAIMER_ADDIN=True)
    e = policies.entscheiden(ERIKA, in_kette=False, alle_intern=False, fuer="gateway")
    gw = [e[s]["vorlage"] for s in ("banner", "disclaimer") if e[s]]
    assert gw == ["Ban", "Dis"]
    assert _namen(_abrufen()["html"])[1:] == gw


def test_nur_zusatz_ohne_signatur_vom_addin(richtlinie, rendern):
    richtlinie.update(BAUSTEIN_SIG_ADDIN=False, BAUSTEIN_BANNER_ADDIN=True)
    body = _abrufen()
    assert _namen(body["html"]) == ["Ban"]
    assert "exo-sig-s" not in body["html"]          # kein Signaturmerkmal ohne Signatur
    assert body["vorlage"] == ""


def test_alles_nein_liefert_nichts(richtlinie, rendern):
    richtlinie.update(BAUSTEIN_SIG_ADDIN=False)
    assert _abrufen()["html"] == ""


def test_addin_nein_bei_banner_laesst_ihn_weg(richtlinie, rendern):
    richtlinie.update(BAUSTEIN_BANNER_ADDIN=False, BAUSTEIN_DISCLAIMER_ADDIN=True)
    assert _namen(_abrufen()["html"]) == ["default", "Dis"]


def test_interne_signatur_folgt_ihrem_eigenen_haken(richtlinie, rendern, monkeypatch):
    import intern
    richtlinie["TEMPLATE_POLICIES"] = {"sig": "default", "intern": "Kurz"}
    for alle_intern in (True, False):
        monkeypatch.setattr(intern, "alle_intern", lambda *a, w=alle_intern: w)
        for haken, erwartet in (({}, ["Kurz"] if alle_intern else ["default"]),
                                ({"BAUSTEIN_INTERN_ADDIN": False}, [] if alle_intern else ["default"]),
                                ({"BAUSTEIN_SIG_ADDIN": False}, ["Kurz"] if alle_intern else [])):
            richtlinie.update({"BAUSTEIN_INTERN_ADDIN": True, "BAUSTEIN_SIG_ADDIN": True, **haken})
            assert _namen(_abrufen()["html"]) == erwartet, (alle_intern, haken)
