"""Kehrt ein früherer Manifest-Inhalt zurück (Gateway umbenannt und zurück) und liegt genau dessen Fassung im Admin Center,
gilt sie wieder: keine neue Nummer, kein Hochladen, das nichts Neues brächte."""
import pytest

import addin_verteilung
from webui.routen import addin

SCHLUESSEL = "_ADDIN_VERFASSEN_STAND"


@pytest.fixture
def umgebung(monkeypatch):
    werte, katalog = {}, {}
    monkeypatch.setattr(addin.settings_store, "get", lambda k, d=None: werte.get(k, d))
    monkeypatch.setattr(addin.settings_store, "force_update", lambda d: werte.update(d))
    monkeypatch.setattr(addin, "_gateway_version_als_manifest", lambda: "1.20.0")
    monkeypatch.setattr(addin_verteilung, "katalog", lambda art: katalog.get(art, {}))

    def fassung(inhalt, schluessel=SCHLUESSEL):
        return addin._manifest_version(inhalt, schluessel, abdruck=lambda: "sym")
    return werte, katalog, fassung


def test_zurueck_zum_namen_im_katalog_behaelt_die_fassung(umgebung):
    werte, katalog, fassung = umgebung
    assert fassung("Name A") == "1.20.0"
    katalog["verfassen"] = {"version": "1.20.0.0"}          # so hochgeladen
    assert fassung("Name B") == "1.20.0.1"                  # umbenannt: neuer Inhalt, neue Fassung
    assert fassung("Name A") == "1.20.0", "zurück: die Fassung im Admin Center gilt wieder"
    assert werte[SCHLUESSEL]["hash"] and werte[SCHLUESSEL]["version"] == "1.20.0"
    assert fassung("Name A") == "1.20.0", "und bleibt stehen"
    assert addin_verteilung.im_katalog_aktuell("verfassen", "1.20.0") is True


def test_hochgeladene_zwischenfassung_zaehlt_weiter(umgebung):
    """Wurde die Fassung zu B schon hochgeladen, ist A wieder neu für das Admin Center."""
    werte, katalog, fassung = umgebung
    fassung("Name A")
    fassung("Name B")
    katalog["verfassen"] = {"version": "1.20.0.1"}
    assert fassung("Name A") == "1.20.0.2"


def test_teams_und_ungelesener_katalog_zaehlen_wie_bisher(umgebung):
    werte, katalog, fassung = umgebung
    assert [fassung(x, "_TEAMS_APP_STAND") for x in ("A", "B", "A")] == ["1.20.0", "1.20.0.1", "1.20.0.2"]
    assert [fassung(x) for x in ("A", "B", "A")] == ["1.20.0", "1.20.0.1", "1.20.0.2"], "Katalog nie gelesen"


def test_verlauf_bleibt_begrenzt(umgebung):
    werte, katalog, fassung = umgebung
    for i in range(20):
        fassung(f"Inhalt {i}")
    assert len(werte[SCHLUESSEL]["frueher"]) <= addin._FRUEHER_HOECHSTENS
    assert all("frueher" not in e for e in werte[SCHLUESSEL]["frueher"].values())
