"""Zeitpunkte, die ein Betreiber liest, stehen in der Anzeige-Zeitzone — nie roh in UTC."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import settings_store

APP = Path(__file__).resolve().parent.parent / "app"


def test_ortszeit_rechnet_in_die_anzeige_zone(monkeypatch):
    monkeypatch.setattr(settings_store, "anzeige_zone", lambda: __import__("zoneinfo").ZoneInfo("Europe/Berlin"))
    assert settings_store.ortszeit("2026-12-07T19:18:22Z") == "07.12.2026 20:18"
    assert settings_store.ortszeit("2026-07-01T23:30:00Z") == "02.07.2026 01:30"        # Tageswechsel + Sommerzeit
    assert settings_store.ortszeit(datetime.fromisoformat("2026-12-07T19:18:22+00:00"), sekunden=True) == "07.12.2026 20:18:22"
    assert settings_store.ortszeit("2026-12-07T19:18:22") == "07.12.2026 20:18"          # ohne Zone gilt UTC


def test_ortszeit_leer_und_unlesbar():
    assert settings_store.ortszeit("") == "" and settings_store.ortszeit(None) == ""
    assert settings_store.ortszeit("gestern") == ""


def test_kein_roher_utc_zeitstempel_in_texten_fuer_betreiber():
    """Muster: ISO-Text mit ersetztem „T“ oder ein angehängtes „UTC“ in einem Anzeigetext."""
    muster = re.compile(r"""replace\(['"]T['"], ['"] ['"]\)|['"]%d\.%m\.%Y %H:%M(:%S)? UTC['"]""")
    # ortszeit selbst; log_manager normiert nur die EINGABE eines Zeitfilters (keine Anzeige)
    # dkim_signatur.py: inhaltsgleiche Spiegeldatei (driftcheck); die UTC-Angabe dort ist ausgenommen.
    ausnahmen = {"settings_store.py", "log_manager.py", "dkim_signatur.py"}
    funde = []
    for datei in sorted(APP.rglob("*.py")):
        if datei.name in ausnahmen:
            continue
        for n, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if muster.search(zeile) and not zeile.lstrip().startswith("#"):
                funde.append(f"{datei.relative_to(APP)}:{n}: {zeile.strip()[:90]}")
    assert not funde, "Roher UTC-Zeitstempel für den Betreiber — settings_store.ortszeit() nutzen:\n  " + "\n  ".join(funde)


def test_kein_roher_utc_zeitstempel_in_vorlagen():
    """Gleiche Regel für Jinja-Vorlagen und Skripte: `[:16]|replace('T',' ')` oder ein
    angehängtes „UTC“ hinter einem Zeitpunkt. Stattdessen `{{ ts|ortszeit }}`."""
    muster = re.compile(r"""replace\(['"]T['"],\s*['"] ['"]\)|\}\}\s*UTC\b""")
    funde = []
    for datei in sorted((APP / "webui").rglob("*")):
        if datei.suffix not in {".html", ".js"}:
            continue
        for n, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if muster.search(zeile) and not zeile.lstrip().startswith("//"):
                funde.append(f"{datei.relative_to(APP)}:{n}: {zeile.strip()[:90]}")
    assert not funde, "Roher UTC-Zeitstempel in Vorlage — |ortszeit nutzen:\n  " + "\n  ".join(funde)


def test_bereitstellungssatz_nennt_ortszeit(monkeypatch):
    import addin_verteilung as av
    monkeypatch.setattr(settings_store, "anzeige_zone", lambda: __import__("zoneinfo").ZoneInfo("Europe/Berlin"))
    farbe, satz = av.bereitstellung_text({"zustand": av.BEREIT_VERTEILUNG, "seit": "2026-12-07T19:18:22Z"})
    assert "seit 07.12.2026 20:18" in satz and "UTC" not in satz


def test_ortsdatum_nur_datum_und_zeitpunkt(monkeypatch):
    monkeypatch.setattr(settings_store, "anzeige_zone", lambda: __import__("zoneinfo").ZoneInfo("Europe/Berlin"))
    assert settings_store.ortsdatum("2026-12-08") == "08.12.2026"                 # reines Datum bleibt
    assert settings_store.ortsdatum("2026-12-07T23:30:00Z") == "08.12.2026"       # Zeitpunkt zählt in der Anzeige-Zone
    assert settings_store.ortsdatum("") == "" and settings_store.ortsdatum("x") == ""


def test_fassung_seit_im_assistenten_ist_formatiert():
    q = (APP / "webui/templates/setup.html").read_text(encoding="utf-8")
    assert "seit {{ av.seit|ortsdatum }}" in q and "seit {{ addin_knopf.seit|ortsdatum }}" in q
    assert "seit {{ av.seit }}" not in q and "seit {{ teams_app.seit }}" not in q
