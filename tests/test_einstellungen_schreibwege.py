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


# ── Die Sperre darf im Betrieb nicht selbst zum Ausfall werden ───────────────

def test_verstoss_steht_als_error_mit_schluessel_und_aufrufer_im_protokoll(tmp_path, monkeypatch, caplog):
    import logging
    import settings_store
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()

    def ein_schreiber_der_die_sperre_umgeht():
        settings_store.update({"CA_USER_CONFIG": {}})
    with caplog.at_level(logging.ERROR, logger="settings_store"):
        with pytest.raises(settings_store.NurAendernFehler):
            ein_schreiber_der_die_sperre_umgeht()
    zeilen = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert any("CA_USER_CONFIG" in z and "ein_schreiber_der_die_sperre_umgeht" in z
               and "test_einstellungen_schreibwege.py" in z for z in zeilen), zeilen


def test_die_oberflaeche_zeigt_eine_klare_meldung_statt_eines_500(klient):
    from webui import app as wa
    from fastapi import APIRouter
    import settings_store
    probe = APIRouter()

    @probe.post("/api/_probe_sperre")
    async def _probe():
        settings_store.force_update({"MAILBOX_CONFIG": {}})
        return {"ok": True}
    wa.app.include_router(probe)
    c, _geschrieben = klient
    antwort = c.post("/api/_probe_sperre")
    assert antwort.status_code == 409, antwort.status_code
    d = antwort.json()
    assert d["ok"] is False and "nicht gespeichert" in d["error"]


def test_einstellungs_import_setzt_auch_werte_mit_mehreren_schreibern(tmp_path, monkeypatch):
    """Der Import ersetzt bewusst ganze Werte — über den benannten Ausnahmeweg, nicht an der Sperre vorbei."""
    import settings_store
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.uebernehmen({
        "MAILBOX_CONFIG": {"a@firma.example": {"sig": True}},
        "CA_USER_CONFIG": {"a@firma.example": {"backend": "x"}},
        "ADMIN_USERS": [{"upn": "chef@firma.example", "role": "admin"}],
        "SMIME_AUTO_ENROLL": True})
    assert settings_store.get("MAILBOX_CONFIG") == {"a@firma.example": {"sig": True}}
    assert settings_store.get("CA_USER_CONFIG") == {"a@firma.example": {"backend": "x"}}
    assert settings_store.get("ADMIN_USERS")[0]["upn"] == "chef@firma.example"
    assert settings_store.get("SMIME_AUTO_ENROLL") is True
    with pytest.raises(settings_store.NurAendernFehler):         # und die Sperre bleibt scharf
        settings_store.update({"MAILBOX_CONFIG": {}})


def test_der_import_weg_nutzt_den_ausnahmeweg():
    """Struktur: `/api/config/import` schreibt über `uebernehmen`, nie mit update(patch)."""
    from hilfen import webui_quelltext
    quelle = webui_quelltext()
    abschnitt = quelle[quelle.index("async def api_config_import"):]
    abschnitt = abschnitt[:abschnitt.index("# ── Restore S/MIME certs")]
    assert "settings_store.uebernehmen(patch)" in abschnitt
    assert "settings_store.update(patch)" not in abschnitt


def test_einstellungs_import_ueber_den_endpunkt_mit_postfachliste_und_admin_liste(tmp_path, monkeypatch):
    """Echter Speicher (kein Mitschnitt): sonst prüfte der Test die Sperre nicht mit."""
    import json
    import config
    import settings_store
    from starlette.testclient import TestClient
    from webui import app as wa
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path / "templates"))
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    xml = ('<?xml version="1.0" encoding="utf-8"?><exo-signature-config>'
           f'<setting key="MAILBOX_CONFIG" type="json" value=\'{json.dumps({"a@firma.example": {"sig": True}})}\'/>'
           f'<setting key="ADMIN_USERS" type="json" value=\'{json.dumps([{"upn": "chef@firma.example", "role": "admin"}])}\'/>'
           '<setting key="SMIME_AUTO_ENROLL" type="bool" value="true"/>'
           '</exo-signature-config>').encode()
    wa.app.dependency_overrides[wa._require_admin] = lambda: "testadmin"
    try:
        with TestClient(wa.app) as c:
            antwort = c.post("/api/config/import", files={"xml_file": ("c.xml", xml, "application/xml")})
    finally:
        wa.app.dependency_overrides.clear()
    assert antwort.status_code == 200, antwort.text[:300]
    assert settings_store.get("MAILBOX_CONFIG") == {"a@firma.example": {"sig": True}}
    assert settings_store.get("ADMIN_USERS")[0]["upn"] == "chef@firma.example"
    assert settings_store.get("SMIME_AUTO_ENROLL") is True
