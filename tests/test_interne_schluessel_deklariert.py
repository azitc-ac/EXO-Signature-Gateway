"""Jeder Laufzeit-Schlüssel, den der Code in settings.json schreibt, ist deklariert.

Schlüssel der Form `_NAME` sind Laufzeitzustand (Merker, Fassungsstände). Fehlt
einer in `settings_store.INTERNAL_KEYS`, meldet `main` bei jedem Start
„Nicht deklarierte Einstellungen in settings.json“ — auf JEDER Installation,
die den Schlüssel einmal geschrieben hat. Drei Schlüssel (`_ADDIN_KATALOG`,
`_ADDIN_MANIFEST_LOKAL_STAND`, `_TEAMS_KATALOG`) waren bis v1.13.0 nicht
eingetragen; aufgefallen beim Update einer Installation von v1.12.155.

Gesucht wird nach der CODE-FORM (jede Zeichenkettenkonstante `_GROSS_…` im
Anwendungscode), nicht nach einzelnen Namen — so fällt auch ein Schlüssel auf,
der über eine Modulkonstante oder ein Tupel geschrieben wird.
"""
import ast
import re
from pathlib import Path

import settings_store

APP = Path(__file__).resolve().parent.parent / "app"
FORM = re.compile(r"_[A-Z][A-Z0-9_]{3,}")


def _kandidaten() -> dict[str, set[str]]:
    fund: dict[str, set[str]] = {}
    for p in APP.rglob("*.py"):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and FORM.fullmatch(n.value):
                fund.setdefault(n.value, set()).add(str(p.relative_to(APP)))
    return fund


def test_jeder_unterstrich_schluessel_ist_deklariert():
    bekannt = (set(settings_store.DEFAULTS) | set(settings_store.INTERNAL_KEYS)
               | set(getattr(settings_store, "OBSOLETE_KEYS", {}) or {}))
    fehlt = {k: sorted(v) for k, v in _kandidaten().items() if k not in bekannt}
    assert not fehlt, f"nicht deklariert (INTERNAL_KEYS oder OBSOLETE_KEYS): {fehlt}"


def test_suche_findet_die_schreibstellen():
    """Gegenprobe, dass die Suche greift: die drei Schlüssel aus v1.13.0 werden gefunden."""
    k = _kandidaten()
    for name in ("_ADDIN_KATALOG", "_ADDIN_MANIFEST_LOKAL_STAND", "_TEAMS_KATALOG"):
        assert name in k, name


def test_155_settings_ohne_warnung(tmp_path, monkeypatch):
    """Eine settings.json, wie v1.12.155 sie schreibt, ergibt keine unbekannten Schlüssel."""
    import json
    datei = tmp_path / "settings.json"
    datei.write_text(json.dumps({"_ADDIN_MANIFEST_LOKAL_STAND": {"hash": "x", "version": "1.0.0.1"},
                                 "_ADDIN_KATALOG": {}, "_TEAMS_KATALOG": {}}))
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", datei, raising=False)
    monkeypatch.setattr(settings_store, "_data", json.loads(datei.read_text()), raising=False)
    assert not settings_store.unknown_keys()
