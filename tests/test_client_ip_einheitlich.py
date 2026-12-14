"""Echte Client-Adresse hinter Proxys: nur von eingetragenen Proxys, an EINER Stelle gelesen.

Hinter einem Proxy sähe das Gateway alle Anfragen als eine Adresse; `X-Forwarded-For` darf aber nur gelten, wenn die
Verbindung von einem vertrauten Proxy kommt — sonst setzt jeder Client seine Adresse selbst und umgeht Begrenzungen und
Sperren. uvicorn wertet den Kopf aus (`forwarded_allow_ips`); das Gateway übergibt ihm die eingetragenen Proxys."""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest

import settings_store
import web_proxys

WURZEL = Path(__file__).resolve().parent.parent


def _client_nach_proxy(peer: str, xff: str | None, vertraut: list[str], monkeypatch) -> str:
    """Adresse, die die Anwendung sieht, wenn eine Anfrage von `peer` mit dem Kopf `xff` eintrifft."""
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: vertraut if k == web_proxys.SCHLUESSEL else d)
    gesehen = {}

    async def app(scope, receive, send):
        gesehen["client"] = scope["client"][0]
    mw = ProxyHeadersMiddleware(app, trusted_hosts=web_proxys.forwarded_allow_ips())
    kopf = [(b"x-forwarded-for", xff.encode())] if xff else []
    asyncio.run(mw({"type": "http", "client": (peer, 5000), "headers": kopf}, None, None))
    return gesehen["client"]


def test_vertrauter_proxy_gibt_die_echte_adresse_weiter(monkeypatch):
    assert _client_nach_proxy("10.0.0.5", "203.0.113.9", ["10.0.0.5"], monkeypatch) == "203.0.113.9"


def test_netz_eintrag_gilt_fuer_alle_adressen_darin(monkeypatch):
    assert _client_nach_proxy("10.0.0.77", "203.0.113.9", ["10.0.0.0/24"], monkeypatch) == "203.0.113.9"


def test_fremde_verbindung_kann_ihre_adresse_nicht_vortaeuschen(monkeypatch):
    """Gegenprobe zur Sicherheit: ein Client, der kein eingetragener Proxy ist, bleibt unter seiner eigenen Adresse."""
    assert _client_nach_proxy("198.51.100.7", "203.0.113.9", ["10.0.0.5"], monkeypatch) == "198.51.100.7"
    assert _client_nach_proxy("198.51.100.7", "203.0.113.9", [], monkeypatch) == "198.51.100.7"


def test_vom_client_vorangestellte_adressen_zaehlen_nicht(monkeypatch):
    """Ein Client hinter dem Proxy setzt selbst einen Kopf mit falscher Adresse: maßgeblich ist, was der Proxy angehängt hat."""
    assert _client_nach_proxy("10.0.0.5", "6.6.6.6, 203.0.113.9", ["10.0.0.5"], monkeypatch) == "203.0.113.9"


def test_eigene_maschine_gilt_immer_ohne_eintrag(monkeypatch):
    assert _client_nach_proxy("127.0.0.1", "203.0.113.9", [], monkeypatch) == "203.0.113.9"


def test_ungueltiger_eintrag_wird_nie_zu_alle(monkeypatch):
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: ["*", "kein-netz"] if k == web_proxys.SCHLUESSEL else d)
    assert "*" not in web_proxys.forwarded_allow_ips().split(",")


def test_eingabe_wird_geprueft():
    assert web_proxys.normalisieren("10.0.0.5, 10.1.0.0/16") == ["10.0.0.5/32", "10.1.0.0/16"]
    with pytest.raises(ValueError):
        web_proxys.normalisieren("*")


def test_webserver_bekommt_die_vertrauten_proxys():
    """Beide Wege, die uvicorn starten (mit und ohne TLS-Weiche), teilen sich dieselben Argumente."""
    text = (WURZEL / "app" / "main.py").read_text(encoding="utf-8")
    assert "forwarded_allow_ips=web_proxys.forwarded_allow_ips()" in text
    assert len(re.findall(r"\*\*allgemein", text)) >= 2


def test_adresse_wird_nur_ueber_client_ip_gelesen():
    """Strukturtest: `request.client` ohne die gemeinsame Funktion umgeht die Proxy-Auswertung und die Ersatzwerte."""
    verstoesse = []
    for p in (WURZEL / "app" / "webui").rglob("*.py"):
        for nr, zeile in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\.client\.host|request\.client\b|getattr\(request\.client", zeile) and "def client_ip" not in zeile:
                code = zeile.split("#")[0]
                if re.search(r"request\.client|\.client\.host", code) and "c = getattr(request, \"client\"" not in zeile \
                        and not zeile.strip().startswith(('"""', "web_proxys", "Verbindungsadresse", "Beispiel")):
                    verstoesse.append(f"{p.relative_to(WURZEL)}:{nr}: {zeile.strip()[:80]}")
    assert not verstoesse, verstoesse


def test_einstellung_hat_oberflaeche_und_register():
    from einstellungen_register import REGISTER
    assert "WEBUI_VERTRAUTE_PROXYS" in REGISTER
    assert "WEBUI_VERTRAUTE_PROXYS" in settings_store.DEFAULTS
    html = (WURZEL / "app" / "webui" / "templates" / "advanced.html").read_text(encoding="utf-8")
    assert "vertraute-proxys-feld" in html and "WEBUI_VERTRAUTE_PROXYS" in html
