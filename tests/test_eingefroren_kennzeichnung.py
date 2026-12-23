"""Eingefrorene Funktionen (DigiCert-Direktanbindung, Weiterleitung für fremde Tenants) tragen an ihrer Stelle in der
Oberfläche und in der Dokumentation denselben Satz; die Funktionen selbst laufen unverändert weiter."""
from __future__ import annotations

from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
SATZ = "Eingefroren: Es kommen keine neuen Funktionen dazu; Fehler- und Sicherheitskorrekturen bleiben."


def _text(pfad: str) -> str:
    return (WURZEL / pfad).read_text(encoding="utf-8")


def test_oberflaeche_und_doku_tragen_den_satz():
    assert SATZ in _text("app/webui/templates/_karte_zertifikatsbezug.html")
    assert SATZ in _text("app/webui/templates/settings_routing.html")
    doku = _text("docs/hintergruende.md")
    for titel in ("## DigiCert mit eigenem CertCentral-Konto", "## Weiterleitung für fremde Tenants"):
        i = doku.index(titel)
        assert SATZ in doku[i:i + len(titel) + len(SATZ) + 8], titel


def test_funktionen_laufen_weiter_importierbar_und_gefuellt_wirksam():
    """Die Kennzeichnung entfernt nichts: Module und Einstellungen sind unverändert da."""
    import digicert_client       # noqa: F401
    import domain_routing
    import settings_store
    assert "DIGICERT_API_KEY" in settings_store.DEFAULTS and "TENANT_ROUTES" in settings_store.DEFAULTS
    assert callable(getattr(domain_routing, "ziele"))
