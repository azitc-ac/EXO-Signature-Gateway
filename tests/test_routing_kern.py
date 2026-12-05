"""Routing-Kern (gespiegelt mit dem Relay): Entscheidung je Empfänger über Nähte.

Der Kern kennt kein Postfachverzeichnis und keine Ziel-Liste eines Produkts;
beides kommt als Funktion herein. Geprüft wird die Rangfolge — ausdrückliche
Domänen-Route (auch `exo`) vor der Externroute —, die Ausfallrichtung bei
unbekannter Postfachliste und dass der Kern nichts ausser settings_store
importiert (im Relay gäbe es die Gateway-Module nicht).
"""
import ast
from pathlib import Path

import pytest

import routing_kern
import settings_store

KERN = Path(routing_kern.__file__)
ZIELE = {"onprem", "direkt"}


def _gueltig(z):
    return z in ZIELE


def _intern(adresse):
    return routing_kern.domain(adresse) == "firma.example"


def _unbekannt(adresse):
    return None


@pytest.fixture
def werte(monkeypatch):
    w = {"DOMAIN_ROUTES": {}, "EXTERN_ROUTE": ""}
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w.get(k))
    monkeypatch.setattr(settings_store, "update", lambda d: w.update(d))
    return w


def test_kern_importiert_nur_settings_store():
    """Naht statt Import: exo_mailboxes, exo_mailusers, config, smtp_relay
    gibt es nicht in jedem Produkt — ein Import wäre im Relay ein Laufzeitfehler."""
    erlaubt = {"logging", "collections", "settings_store"}
    baum = ast.parse(KERN.read_text("utf-8"))
    fremd = []
    for k in ast.walk(baum):
        if isinstance(k, ast.Import):
            fremd += [a.name for a in k.names if a.name.split(".")[0] not in erlaubt]
        elif isinstance(k, ast.ImportFrom) and (k.module or "").split(".")[0] not in erlaubt:
            fremd.append(k.module)
    assert not fremd, fremd
    assert "config." not in KERN.read_text("utf-8")


def test_externroute_fuer_externe_interne_bleiben_bei_exo(werte):
    werte["EXTERN_ROUTE"] = "direkt"
    g = routing_kern.gruppiere(["a@firma.example", "b@extern.example"], _gueltig, _intern)
    assert g == {"exo": ["a@firma.example"], "direkt": ["b@extern.example"]}


def test_ausdrueckliche_exo_route_geht_vor_externroute(werte):
    werte["EXTERN_ROUTE"] = "direkt"
    werte["DOMAIN_ROUTES"] = {"partner.example": "exo"}
    assert routing_kern.route_fuer_empfaenger("x@partner.example", _gueltig, _intern) == "exo"
    assert routing_kern.route_fuer_empfaenger("x@extern.example", _gueltig, _intern) == "direkt"


def test_unbekannte_postfachliste_heisst_intern(werte):
    werte["EXTERN_ROUTE"] = "direkt"
    assert routing_kern.route_fuer_empfaenger("b@extern.example", _gueltig, _unbekannt) == "exo"


def test_route_auf_ungueltiges_ziel_faellt_auf_exo(werte):
    werte["DOMAIN_ROUTES"] = {"contoso.example": "weg"}
    werte["EXTERN_ROUTE"] = "weg"
    assert routing_kern.route_fuer_empfaenger("a@contoso.example", _gueltig, _intern) == "exo"


def test_vor_ort_nur_fuer_ziele_mit_postfaechern(werte):
    werte["DOMAIN_ROUTES"] = {"contoso.example": "onprem", "neu.example": "direkt"}
    dort = {"da@contoso.example"}.__contains__
    assert routing_kern.route_fuer_empfaenger("da@contoso.example", _gueltig, _intern, dort) == "onprem"
    assert routing_kern.route_fuer_empfaenger("weg@contoso.example", _gueltig, _intern, dort) == "exo"
    assert routing_kern.route_fuer_empfaenger("x@neu.example", _gueltig, _intern, dort) == "direkt"
    assert routing_kern.route_fuer_empfaenger("weg@contoso.example", _gueltig, _intern) == "onprem"


def test_setze_route_leer_entfernt_exo_bleibt_stehen(werte):
    routing_kern.setze_route("@Partner.Example", "exo", _gueltig)
    assert werte["DOMAIN_ROUTES"] == {"partner.example": "exo"}
    routing_kern.setze_route("partner.example", "", _gueltig)
    assert werte["DOMAIN_ROUTES"] == {}
    with pytest.raises(ValueError):
        routing_kern.setze_route("partner.example", "unbekannt", _gueltig)
    with pytest.raises(ValueError):
        routing_kern.setze_route("ohnepunkt", "exo", _gueltig)


def test_setze_extern_route_exo_heisst_keine(werte):
    routing_kern.setze_extern_route("direkt", _gueltig)
    assert werte["EXTERN_ROUTE"] == "direkt"
    routing_kern.setze_extern_route("exo", _gueltig)
    assert werte["EXTERN_ROUTE"] == ""


def test_ohne_ziel_nimmt_routen_und_externroute_mit(werte):
    werte["DOMAIN_ROUTES"] = {"a.example": "onprem", "b.example": "exo"}
    werte["EXTERN_ROUTE"] = "onprem"
    assert routing_kern.ohne_ziel("onprem") == {"DOMAIN_ROUTES": {"b.example": "exo"},
                                                "EXTERN_ROUTE": ""}


def test_gateway_nutzt_den_kern(monkeypatch, werte):
    """domain_routing reicht seine Nähte an den Kern — eine ausdrückliche
    EXO-Route wirkt auch über den Gateway-Weg."""
    import domain_routing
    werte["EXTERN_ROUTE"] = "direkt"
    werte["DOMAIN_ROUTES"] = {"partner.example": "exo"}
    monkeypatch.setattr(domain_routing, "ziel_gueltig", _gueltig)
    monkeypatch.setattr(domain_routing, "_intern", _intern)
    g = domain_routing.gruppiere(["x@partner.example", "y@extern.example", "a@firma.example"])
    assert g == {"exo": ["x@partner.example", "a@firma.example"], "direkt": ["y@extern.example"]}
