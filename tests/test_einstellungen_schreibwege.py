"""Beide Schreibwege der Oberfläche prüfen gleich streng.

Jeder Schreibweg für Einstellungen filtert gegen `settings_store.DEFAULTS`.
Dass der Aufrufer angemeldet ist, ist kein Grund, ungeprüft zu schreiben.

Zwei Wege zur selben Datei mit unterschiedlicher Strenge sind ein Versehen —
der laxere gewinnt, weil er der bequemere ist. Ungefiltert liesse sich jeder
erfundene Schlüssel dauerhaft in `settings.json` schreiben; aufgeräumt wird nur,
was in `OBSOLETE_KEYS` steht, und dort steht nur, was jemand kannte.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import settings_store  # noqa: E402


# ── Die gemeinsame Funktion ──────────────────────────────────────────────────

def test_unbekannte_schluessel_kommen_nicht_durch():
    clean, verworfen = settings_store.nur_bekannte(
        {"SMIME_AUTO_ENROLL": True, "VOELLIG_ERFUNDEN": "x"})
    assert clean == {"SMIME_AUTO_ENROLL": True}
    assert verworfen == ["VOELLIG_ERFUNDEN"]


def test_verworfenes_wird_gemeldet_nicht_geschluckt():
    """⚠️ Ein Tippfehler sieht sonst aus wie „gespeichert, wirkt aber nicht"."""
    _clean, verworfen = settings_store.nur_bekannte({"SMIE_TAG_SIGNED": "x"})
    assert verworfen == ["SMIE_TAG_SIGNED"]


def test_leere_und_kaputte_eingaben_werfen_nicht():
    assert settings_store.nur_bekannte({}) == ({}, [])
    assert settings_store.nur_bekannte(None) == ({}, [])
    assert settings_store.nur_bekannte([1, 2]) == ({}, [])


# ── Beide Endpunkte, echte Aufrufe ───────────────────────────────────────────

pytest.importorskip("starlette.testclient", reason="httpx wird für TestClient benötigt")


@pytest.fixture
def klient(monkeypatch):
    """Verwaltungssitzung; Schreibvorgänge werden aufgezeichnet statt ausgeführt."""
    from starlette.testclient import TestClient
    from webui import app as wa
    from webui.routen import settings as sr

    geschrieben = []
    monkeypatch.setattr(sr.settings_store, "update", lambda d: geschrieben.append(dict(d)))
    wa.app.dependency_overrides[wa._require_admin] = lambda: "testadmin"
    with TestClient(wa.app) as c:
        yield c, geschrieben
    wa.app.dependency_overrides.clear()


# Der EINE Schreibweg (/api/settings/partial ist entfallen).
WEGE = ["/settings"]


@pytest.mark.parametrize("weg", WEGE)
def test_bekannte_einstellung_kommt_an(klient, weg):
    c, geschrieben = klient
    antwort = c.post(weg, json={"SMIME_AUTO_ENROLL": True})
    assert antwort.status_code == 200, antwort.text[:200]
    assert geschrieben == [{"SMIME_AUTO_ENROLL": True}]


@pytest.mark.parametrize("weg", WEGE)
def test_erfundener_schluessel_landet_nirgends(klient, weg):
    """⚠️ Der Kern: BEIDE Wege müssen gleich streng sein."""
    c, geschrieben = klient
    c.post(weg, json={"SMIME_AUTO_ENROLL": True, "ERFUNDEN_XYZ": "hallo"})
    assert geschrieben, "gar nichts geschrieben"
    assert "ERFUNDEN_XYZ" not in geschrieben[0], f"{weg} schreibt Unbekanntes"


@pytest.mark.parametrize("weg", WEGE)
def test_nur_unbekanntes_schreibt_gar_nichts(klient, weg):
    c, geschrieben = klient
    c.post(weg, json={"ERFUNDEN_XYZ": "hallo"})
    assert not any(g for g in geschrieben), "Unbekanntes wurde geschrieben"


def test_zweiter_schreibweg_bleibt_weg(klient):
    """Ein zweiter allgemeiner Schreibweg entsteht nicht wieder unbemerkt."""
    c, geschrieben = klient
    antwort = c.post("/api/settings/partial", json={"SMIME_AUTO_ENROLL": True})
    assert antwort.status_code in (404, 405), antwort.status_code
    assert geschrieben == []


@pytest.mark.parametrize("schluessel", ["MAILBOX_CONFIG", "CA_USER_CONFIG", "ADMIN_USERS"])
def test_post_settings_nimmt_schluessel_mit_mehreren_schreibern_nicht_an(klient, schluessel):
    """Ein ganzer, veralteter Wert (offener Browser-Tab) überschriebe Änderungen, die inzwischen anderswo
    geschahen. Diese Schlüssel gehen nur über `aendern()`; der allgemeine Weg nimmt sie heraus."""
    c, geschrieben = klient
    c.post("/settings", json={"SMIME_AUTO_ENROLL": True, schluessel: {"alt@firma.example": {"sig": True}}})
    assert geschrieben == [{"SMIME_AUTO_ENROLL": True}], geschrieben


def test_update_und_force_update_lehnen_diese_schluessel_zur_laufzeit_ab(tmp_path, monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.aendern("MAILBOX_CONFIG", lambda _a: {"a@firma.example": {"sig": True}}, nur_bei_aenderung=False)
    for schluessel in sorted(settings_store.NUR_AENDERN):
        for weg in (settings_store.update, settings_store.force_update):
            with pytest.raises(ValueError, match="aendern"):
                weg({schluessel: {}})
    assert settings_store.get("MAILBOX_CONFIG") == {"a@firma.example": {"sig": True}}, "Bestand angetastet"
    settings_store.update({"SMIME_AUTO_ENROLL": True})            # andere Schlüssel bleiben schreibbar
    # und aendern() selbst darf schreiben — danach ist die Sperre wieder scharf
    settings_store.aendern("MAILBOX_CONFIG", lambda a: a.update({"b@firma.example": {}}))
    with pytest.raises(ValueError):
        settings_store.update({"MAILBOX_CONFIG": {}})


def test_von_hand_eingetragener_hub_schluessel_verwirft_den_offenen_claim(klient):
    """Sonst überschriebe `poll_claim` den Schlüssel später mit dem aus dem Claim."""
    c, geschrieben = klient
    assert c.post("/api/hub/api-key", json={"api_key": "von-hand"}).status_code == 200
    assert geschrieben == [{"HUB_API_KEY": "von-hand", "HUB_CLAIM_TOKEN": ""}], geschrieben
