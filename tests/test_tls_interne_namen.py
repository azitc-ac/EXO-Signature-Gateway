"""Let's Encrypt für interne Namen: sofort ablehnen und auf PFX verweisen.

Vorher lief die Anfrage für z. B. `relay.firma.local` bis zur CA und scheiterte
dort mit einer Fehlermeldung, die den Ausweg (PFX der internen CA) nicht nannte
(Klicktest Relay 03.12.2026, M10 — dieselbe Form im Gateway). Geprüft: die
Regel, beide Ausstellwege (certbot, DNS-01) und die drei Eingänge der API.
"""
from __future__ import annotations

import asyncio

import pytest

import tls_cert


@pytest.mark.parametrize("name", ["relay.firma.local", "gw.firma.lan", "server", "gw.corp",
                                  "x.home.arpa", "*.firma.internal", "gw.firma.local."])
def test_interne_namen_werden_erkannt(name):
    grund = tls_cert.intern_grund(name)
    assert "kein öffentlicher Name" in grund and "PFX" in grund


@pytest.mark.parametrize("name", ["gw.firma.at", "*.firma.de", "sig.firma.co.uk", "",
                                  "local.firma.at"])
def test_oeffentliche_namen_bleiben_frei(name):
    assert tls_cert.intern_grund(name) == ""


def test_certbot_wird_fuer_internen_namen_nicht_gestartet(monkeypatch):
    import le_certbot
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("certbot gestartet"))
    ok, text = le_certbot.ausstellen("gw.firma.local", "admin@firma.at")
    assert ok is False and "PFX" in text


def test_dns01_lehnt_internen_namen_ab():
    import tls_acme_dns
    with pytest.raises(ValueError, match="kein öffentlicher Name"):
        asyncio.run(tls_acme_dns.start("gw.firma.local", "admin@firma.at"))
    with pytest.raises(ValueError, match="kein öffentlicher Name"):
        asyncio.run(tls_acme_dns.automatisch(["gw.firma.lan"], "admin@firma.at"))


pytest.importorskip("starlette.testclient", reason="httpx wird für TestClient benötigt")


@pytest.fixture
def klient(monkeypatch):
    from starlette.testclient import TestClient
    import settings_store
    from webui import app as wa
    werte = {"DNS01_PROVIDER": "cloudflare"}
    monkeypatch.setattr(settings_store, "update", lambda d: None)
    monkeypatch.setattr(settings_store, "get", lambda k, *a: werte.get(k))
    import tls_auftrag
    monkeypatch.setattr(tls_auftrag, "starten_antwort",
                        lambda *a, **k: pytest.fail("Auftrag gestartet"))
    wa.app.dependency_overrides[wa._require_admin] = lambda: "testadmin"
    with TestClient(wa.app) as c:
        yield c
    wa.app.dependency_overrides.clear()


@pytest.mark.parametrize("pfad", ["/api/letsencrypt", "/api/setup/tls/dns01/start",
                                  "/api/setup/tls/dns01/auto"])
def test_api_weist_internen_namen_mit_400_ab(klient, pfad):
    r = klient.post(pfad, json={"domain": "relay.firma.local", "email": "admin@firma.at"})
    assert r.status_code == 400, r.text
    assert "kein öffentlicher Name" in r.text
