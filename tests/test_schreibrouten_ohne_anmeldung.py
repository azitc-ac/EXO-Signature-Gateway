"""Eine schreibende Anfrage ohne Anmeldung bekommt 401/403 — nie 200 und nie eine Umleitung.

Folgt ein Skript oder `fetch` der Umleitung zur Anmeldeseite, bekommt es dort 200 mit
Anmelde-HTML und hält die Änderung für gespeichert. Umleitungen gibt es nur für Seiten,
die ein Browser per GET lädt (deps.ist_api_anfrage).

`tests/test_wachen.py` prüft statisch, dass jede Route eine Wache hat; hier wird das
Verhalten gemessen, über ALLE schreibenden Routen mit Wache.
"""
from __future__ import annotations

import re

import pytest

from test_wachen import _alle_routen, _hat_wache

SCHREIBEND = {"POST", "PUT", "PATCH", "DELETE"}


def _wachen_anmeldung():
    from webui.deps import _check_auth, _require_self
    return {_check_auth, _require_self}


def _ziele():
    wachen = _wachen_anmeldung()
    ziele = set()
    for r in _alle_routen():
        if not (set(r.methods or []) & SCHREIBEND) or not _hat_wache(r.dependant, wachen):
            continue
        for m in sorted(set(r.methods) & SCHREIBEND):
            ziele.add((m, r.path))
    return sorted(ziele)


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from webui.app import app
    import notbetrieb
    # Die Notbetrieb-Verwaltung antwortet bei ausgeschalteter Vorschau mit 404 (Schalter
    # vor der Anmeldung). Gemessen wird hier die Anmeldung, nicht der Schalter.
    mp = pytest.MonkeyPatch()
    mp.setattr(notbetrieb, "sichtbar", lambda: True)
    yield TestClient(app, follow_redirects=False, raise_server_exceptions=False)
    mp.undo()


def test_es_werden_schreibrouten_geprueft():
    assert len(_ziele()) > 100, "Aufzählung der Schreibrouten liefert zu wenig"


@pytest.mark.parametrize("methode, pfad", _ziele(), ids=lambda v: str(v))
def test_schreibroute_ohne_anmeldung_wird_abgewiesen(client, methode, pfad):
    url = re.sub(r"\{[^}]+\}", "x", pfad)
    r = client.request(methode, url, json={})
    assert r.status_code in (401, 403), (
        f"{methode} {pfad} ohne Anmeldung: {r.status_code} "
        f"(Location: {r.headers.get('location')!r}) — erwartet 401/403")


def test_browserseite_leitet_weiter_schreibende_anfrage_nicht(client):
    """Der Unterschied, auf dem die Regel beruht: GET einer Seite → Umleitung."""
    seite = client.get("/settings", headers={"accept": "text/html"})
    assert seite.status_code == 302 and "/auth/login" in seite.headers["location"]
    assert client.post("/settings", json={}).status_code == 401
    assert client.get("/settings", headers={"accept": "application/json"}).status_code == 401
