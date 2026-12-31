"""Azure als Sicherungsziel ausgeblendet (sicherung_ziele.AZURE_FREI): nicht wählbar, nicht einrichtbar, und eine schon
eingerichtete Sicherung scheitert sichtbar statt still. Mit Schalter an ist alles wieder da."""
import pytest
from test_backup_passwort import bm, client  # noqa: F401

import sicherung_ziele

WORT = "ein langes Kennwort"
ROUTEN = [("post", "anmelden"), ("post", "einloesen"), ("post", "anlegen"), ("get", "stand"), ("post", "rechte")]


@pytest.fixture
def gs(client, bm, monkeypatch):  # noqa: F811
    import gateway_sicherung
    monkeypatch.setattr(gateway_sicherung.backup_manager, "DATA_DIR", bm.DATA_DIR)
    return gateway_sicherung


def test_schalter_ist_aus():
    assert sicherung_ziele.AZURE_FREI is False


@pytest.mark.parametrize("frei", [False, True])
def test_auswahl_zeigt_azure_nur_mit_schalter(client, monkeypatch, frei):  # noqa: F811
    monkeypatch.setattr(sicherung_ziele, "AZURE_FREI", frei)
    seite = client.get("/settings/betrieb")
    assert seite.status_code == 200 and 'id="sich-ziel"' in seite.text
    assert ('<option value="azure">' in seite.text) is frei
    assert ('id="sich-azure"' in seite.text) is frei


@pytest.mark.parametrize("frei", [False, True])
@pytest.mark.parametrize("art, pfad", ROUTEN)
def test_einrichtung_antwortet_404_nur_ohne_schalter(client, monkeypatch, frei, art, pfad):  # noqa: F811
    monkeypatch.setattr(sicherung_ziele, "AZURE_FREI", frei)
    import azure_sicherung
    for name in ("anmelden", "einloesen", "anlegen", "stand", "rechte_pruefen", "rechte"):
        if hasattr(azure_sicherung, name):
            monkeypatch.setattr(azure_sicherung, name, lambda *a, **k: {"ok": True})
    r = getattr(client, art)(f"/api/sicherung/azure/{pfad}", **({"json": {}} if art == "post" else {}))
    assert (r.status_code == 404) is not frei, (pfad, r.status_code, r.text[:200])


def test_einschalten_mit_ziel_azure_abgelehnt(client, gs):  # noqa: F811
    r = client.post("/api/sicherung/einschalten", json={"ziel": "azure", "uhrzeit": "03:15", "kennwort": WORT})
    assert r.status_code == 400 and "Azure steht als Ziel" in r.text
    assert not gs.laden().get("ein")


def test_eingerichtete_azure_sicherung_faellt_nicht_still_aus(gs, monkeypatch):
    """Nichts wird gelöscht; der tägliche Lauf scheitert mit Grund, die Oberfläche und der Hinweis nennen ihn."""
    import azure_sicherung
    gerufen = []
    monkeypatch.setattr(azure_sicherung, "erneuern", lambda *a, **k: gerufen.append(1))
    gs.speichern({"ziel": "azure", "ein": True, "kennwort": WORT, "uhrzeit": "00:00", "geraet": "gw-test",
                  "azure": {"konto": "k", "container": "sicherungen", "zertifikat": "PEM", "tage": 90}})
    import sicherung
    assert sicherung.lauf(gs.anwendung()) == "gescheitert"
    d = gs.laden()
    assert d.get("azure", {}).get("konto") == "k", "die Einrichtung bleibt liegen"
    st = gs.stand()
    assert st["lage"] in ("gescheitert", "ueberfaellig") and "Azure steht als Ziel" in (st["fehler"].get("text") or "")
    assert "Azure steht als Ziel" in gs.stoerung()
    gs.azure_erneuern()
    assert gerufen == [], "ohne Schalter kein Aufruf bei Azure"
