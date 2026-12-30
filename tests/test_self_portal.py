"""Self-Service: Der Absender sieht den Verlauf seiner Portal-Nachrichten, und nur seiner."""

import pytest

import portal_store
import settings_store
from webui import deps

ICH, ANDERE, ALIAS = "max@firma.at", "erna@firma.at", "m.mustermann@firma.at"


@pytest.fixture
def portal(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from webui import app as wa
    monkeypatch.setattr(portal_store, "_DB_PATH", tmp_path / "portal.db")
    monkeypatch.setattr(portal_store, "_BLOB_DIR", tmp_path / "portal")
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: {
        "MAILBOX_CONFIG": {"g-1": {"primary": ICH, "known_addresses": [ICH, ALIAS], "sig": True}, ANDERE: {"sig": True}}}.get(k))
    wer = [ICH]
    wa.app.dependency_overrides[deps._require_self] = lambda: wer[0]
    with TestClient(wa.app) as c:
        yield c, wer
    wa.app.dependency_overrides.clear()


def _senden(von, betreff):
    return portal_store.create_message(von, "X", "kunde@extern.example", betreff, {})[0]


def _betreffe(c):
    return [n["betreff"] for n in c.get("/api/self/portal").json()["nachrichten"]]


def test_nur_eigene_nachrichten_auch_unter_alias(portal):
    c, wer = portal
    _senden(ICH, "Mein")
    _senden(ALIAS.upper(), "Alias")
    _senden(ANDERE, "Fremd")
    assert sorted(_betreffe(c)) == ["Alias", "Mein"]
    wer[0] = ANDERE
    assert _betreffe(c) == ["Fremd"]
    wer[0] = "niemand@firma.at"
    assert _betreffe(c) == []


def test_mehr_als_fuenfzig_nennt_die_gesamtzahl(portal):
    c, _ = portal
    for i in range(52):
        _senden(ICH, f"Nr. {i}")
    _senden(ANDERE, "Fremd")
    d = c.get("/api/self/portal").json()
    assert (len(d["nachrichten"]), d["gesamt"]) == (50, 52), "fremde zählen nicht mit"


def test_kein_anderes_postfach_per_parameter(portal):
    c, _ = portal
    _senden(ANDERE, "Fremd")
    for q in ("email", "postfach", "sender", "sender_email", "user"):
        assert c.get(f"/api/self/portal?{q}={ANDERE}").json()["nachrichten"] == []


def test_verlauf_ohne_zugangsdaten(portal):
    c, _ = portal
    t = _senden(ICH, "Mein")
    portal_store.ereignis(t, "benachrichtigung_fehler", "HTTPStatusError: interner Pfad")
    portal_store.delete_message(t)
    r = c.get("/api/self/portal")
    (n,) = r.json()["nachrichten"]
    assert [e["text"] for e in n["verlauf"]] == ["Zum Lesen bereitgelegt", "Benachrichtigung gescheitert", "Gelöscht"]
    assert n["verlauf"][-1]["detail"] == "widerrufen" and n["beendet"]
    assert t not in r.text and "interner Pfad" not in r.text and "no-store" in r.headers["cache-control"]


def test_ohne_anmeldung_nichts(monkeypatch):
    from fastapi.testclient import TestClient

    from webui import app as wa
    wa.app.dependency_overrides.clear()
    with TestClient(wa.app) as c:
        assert c.get("/api/self/portal").status_code == 401


def test_ohne_portal_entsteht_keine_datenbank(portal):
    c, _ = portal
    assert _betreffe(c) == [] and not portal_store._DB_PATH.exists()

