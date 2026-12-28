"""Woher kommt ein Baustein? (BAUSTEIN_<SLOT>_ADDIN / _GATEWAY)

* Vorgaben = Stand vor den Schaltern (Bestandsinstallationen ändern sich nicht).
* Der Mailweg lässt weg, was das Gateway nicht bauen soll — Signatur, Banner,
  Disclaimer je für sich; die Vorschau sagt dasselbe.
* `entscheiden(fuer="addin")` ist dieselbe Entscheidung mit dem Filter des Add-ins.
"""
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))
sys.path.insert(0, str(WURZEL / "tests"))

import policies  # noqa: E402
import settings_store  # noqa: E402
from test_richtlinienergebnis import anlage, _versand, _vorschau  # noqa: E402,F401


def test_vorgaben_signatur_vom_addin_banner_und_disclaimer_vom_gateway():
    assert policies.baustein_quelle.__doc__
    d = settings_store.DEFAULTS
    assert (d["BAUSTEIN_SIG_ADDIN"], d["BAUSTEIN_SIG_GATEWAY"]) == (True, False)
    assert (d["BAUSTEIN_INTERN_ADDIN"], d["BAUSTEIN_INTERN_GATEWAY"]) == (True, False)
    assert (d["BAUSTEIN_BANNER_ADDIN"], d["BAUSTEIN_BANNER_GATEWAY"]) == (False, True)
    assert (d["BAUSTEIN_DISCLAIMER_ADDIN"], d["BAUSTEIN_DISCLAIMER_GATEWAY"]) == (False, True)


def test_fehlender_schluessel_gilt_als_vorgabe(anlage):
    # Die Fixture liefert für nicht gesetzte Schlüssel None.
    assert policies.baustein_quelle("sig") == (True, False)
    assert policies.baustein_quelle("intern") == (True, False)
    assert policies.baustein_quelle("banner") == (False, True)
    assert policies.baustein_quelle("disclaimer") == (False, True)


@pytest.mark.parametrize("fall", ["neu", "antwort"])
def test_ab_werk_haengt_das_gateway_keine_signatur_an(anlage, fall):
    assert _versand(anlage, fall) == (["StdBan", "StdDis"] if fall == "neu" else [])


@pytest.mark.usefixtures("gateway_signiert")
def test_gateway_nein_laesst_je_baustein_weg(anlage):
    voll = _versand(anlage, "neu")
    assert voll == ["StdSig", "StdBan", "StdDis"]
    anlage["BAUSTEIN_SIG_GATEWAY"] = False
    assert _versand(anlage, "neu") == ["StdBan", "StdDis"]
    anlage["BAUSTEIN_SIG_GATEWAY"] = True
    anlage["BAUSTEIN_BANNER_GATEWAY"] = False
    assert _versand(anlage, "neu") == ["StdSig", "StdDis"]
    anlage["BAUSTEIN_BANNER_GATEWAY"] = True
    anlage["BAUSTEIN_DISCLAIMER_GATEWAY"] = False
    assert _versand(anlage, "neu") == ["StdSig", "StdBan"]


def test_gateway_nein_fuer_alles_haengt_nichts_an(anlage):
    for b in ("SIG", "BANNER", "DISCLAIMER"):
        anlage[f"BAUSTEIN_{b}_GATEWAY"] = False
    assert _versand(anlage, "neu") == []


def test_vorschau_sagt_dasselbe_wie_der_mailweg(anlage):
    anlage["BAUSTEIN_BANNER_GATEWAY"] = False
    anlage["BAUSTEIN_SIG_GATEWAY"] = False
    erg = _vorschau("neu")
    namen = [t["vorlage"] for t in erg["teile"]]
    assert namen == ["StdDis"], namen
    assert erg["grund"] == policies.GRUND_ADDIN_ALLEIN
    assert "Banner kommt nicht vom Gateway" in erg["zusatz_text"]


@pytest.mark.usefixtures("gateway_signiert")
def test_entscheiden_fuer_addin_filtert_nach_addin_quelle(anlage):
    anlage["BAUSTEIN_BANNER_ADDIN"] = True
    anlage["BAUSTEIN_SIG_ADDIN"] = False
    kw = dict(in_kette=False, alle_intern=False)
    gw = policies.entscheiden("max@firma.example", **kw)
    ad = policies.entscheiden("max@firma.example", fuer="addin", **kw)
    assert gw["signatur_unterdrueckt"] is False and gw["banner"] and gw["disclaimer"]
    assert ad["signatur_unterdrueckt"] is True and ad["grund"] == policies.GRUND_GATEWAY_ALLEIN
    assert ad["banner"]["vorlage"] == "StdBan"
    assert ad["disclaimer"] is None and "disclaimer" not in ad["zusatz"]


def test_zusatzblock_ist_eine_stelle(anlage):
    """Banner dann Disclaimer, leere Teile entfallen, Text mit Leerzeile getrennt."""
    import signature_engine
    import graph_client
    entscheid = policies.entscheiden("max@firma.example", in_kette=False, alle_intern=False)
    teile = signature_engine.zusatz_teile(entscheid, graph_client.UserData(mail="max@firma.example"))
    assert [t["slot"] for t in teile] == ["banner", "disclaimer"]
    html, txt = signature_engine.block_zusammensetzen("<p>S</p>", "S\n", teile)
    assert html == "<p>S</p><p>[StdBan]</p><p>[StdDis]</p>"
    assert txt == "S\n\n[StdBan]\n\n[StdDis]\n"


# ── Interne Signatur: Übernahme des früheren Einzelschalters ─────────────────

@pytest.mark.parametrize("alt, gateway, addin", [
    ({"INTERN_OHNE_ADDIN": True}, True, True),
    ({"INTERN_OHNE_ADDIN": False}, False, True),
    ({}, False, True),
    # Bisher setzte das Gateway sie auch hier. Ohne Übernahme verlören diese Mails ihre Signatur.
    ({"INTERN_OHNE_ADDIN": False, "SIGN_INTERNAL_ONLY_MAIL": True}, True, True),
    ({"SIGN_INTERNAL_ONLY_MAIL": True, "BAUSTEIN_SIG_GATEWAY": False}, False, True),
    ({"BAUSTEIN_SIG_ADDIN": False}, False, False)])
def test_uebernahme_des_alten_schalters(alt, gateway, addin):
    neu, geaendert = settings_store._run_migrations({"_SCHEMA_VERSION": 13, **alt})
    assert geaendert and "INTERN_OHNE_ADDIN" not in neu
    d = {**settings_store.DEFAULTS, **neu}
    assert (d["BAUSTEIN_INTERN_GATEWAY"], d["BAUSTEIN_INTERN_ADDIN"]) == (gateway, addin)
    assert "INTERN_OHNE_ADDIN" not in settings_store.DEFAULTS and "INTERN_OHNE_ADDIN" in settings_store.OBSOLETE_KEYS


@pytest.mark.usefixtures("gateway_signiert")
def test_wieder_einfuegen_folgt_bei_der_internen_ihrer_quelle(anlage):
    anlage.update(BAUSTEIN_INTERN_GATEWAY=False)
    assert not policies.wieder_einfuegen("intern") and policies.wieder_einfuegen("sig")
    anlage.update(BAUSTEIN_INTERN_GATEWAY=True)
    assert policies.wieder_einfuegen("intern")
    anlage.update(BAUSTEIN_SIG_WIEDER_EINFUEGEN=False)
    assert not policies.wieder_einfuegen("intern")
