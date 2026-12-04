"""App-Registrierung im Tenant gelöscht (Entra AADSTS700016).

Ohne eigene Erkennung meldete die Einrichtung „Keine Graph-Zugangsdaten
konfiguriert“, obwohl alles konfiguriert war — und nannte keinen Ausweg.
Geprüft: graph_client merkt sich die fehlende App und vergisst sie nach dem
nächsten erfolgreichen Token; die Prüfung in der Einrichtung nennt dann den Weg.
"""
from __future__ import annotations

import pytest

import graph_client

FEHLT = {"error": "unauthorized_client", "error_codes": [700016],
         "error_description": "AADSTS700016: Application with identifier 'cid-1' was not found"}


@pytest.fixture
def pool(monkeypatch):
    e = {"client_id": "cid-1", "label": "App 1", "msal": object(), "tenant": "tid"}
    monkeypatch.setattr(graph_client, "_rebuild_pool_if_needed", lambda: None)
    monkeypatch.setattr(graph_client, "_pool_entries", [e])
    monkeypatch.setattr(graph_client, "_app_fehlt", set())
    monkeypatch.setattr(graph_client, "_auf_secret_zurueckfallen", lambda *a: False)
    return e


def test_fehlende_app_wird_gemerkt_und_nach_erfolg_vergessen(pool, monkeypatch):
    antworten = [FEHLT, {"access_token": "tok"}]
    monkeypatch.setattr(graph_client, "token_holen", lambda *a, **k: antworten.pop(0))
    assert graph_client._acquire_token() is None
    assert graph_client.app_fehlt() == "cid-1"
    assert graph_client._acquire_token() == "tok"
    assert graph_client.app_fehlt() == ""


def test_anderer_fehler_ist_keine_fehlende_app(pool, monkeypatch):
    monkeypatch.setattr(graph_client, "token_holen",
                        lambda *a, **k: {"error": "invalid_client", "error_codes": [7000215]})
    assert graph_client._acquire_token() is None
    assert graph_client.app_fehlt() == ""


def test_pruefung_nennt_den_ausweg(pool, monkeypatch):
    import settings_store
    monkeypatch.setattr(graph_client, "token_holen", lambda *a, **k: FEHLT)
    graph_client._acquire_token()
    grund = graph_client.ohne_token_grund()
    assert "cid-1" in grund and "Erneut anmelden" in grund and "Anmelde-App" in grund
    assert "Keine Graph-Zugangsdaten" not in grund

    graph_client._app_fehlt.clear()
    monkeypatch.setattr(graph_client, "_verteilungsfrist_laeuft", lambda: True)
    assert "verteilt das neue Zertifikat" in graph_client.ohne_token_grund()
    monkeypatch.setattr(graph_client, "_verteilungsfrist_laeuft", lambda: False)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: "" if k == "CLIENT_ID" else d)
    assert graph_client.ohne_token_grund() == "Keine Graph-Zugangsdaten konfiguriert"
