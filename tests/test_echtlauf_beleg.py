"""Echtlauf-Beleg vor einer Stable-Fassung (x.y.0): Jede neue Hauptfunktion braucht einen Beleg in tools/echtlaeufe.tsv.

Diese Tests MÜSSEN fehlschlagen, wenn:
  - ein Stable-Tag ohne Beleg für einen Eintrag „Neu“ durchginge,
  - ein ungültiger Beleg (Ergebnis nicht „bestanden“, ohne Datum, Umgebung oder Fundstelle) zählte,
  - ein Eintrag „Neu“ aus einer Zwischenfassung (x.y.z) vor der Stable übersehen würde,
  - die Neu-Einträge VOR der letzten Stable fälschlich mitgeprüft würden,
  - der pre-push-Hook die Prüfung für Stable-Tags nicht aufriefe.
"""
import subprocess
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "tools"))

import echtlauf_beleg as eb  # noqa: E402

CHANGELOG = """# Changelog

## v1.8.0 — 2027-01-10 — Stabil-Release: Zusammenfassung seit v1.7.0
- **Behoben: Kleinkram.**

## v1.7.2 — 2027-01-05 — B
- **Neu (Windows): Der Dienst startet schneller.** Text.
- **Behoben: etwas.**

## v1.7.1 — 2027-01-01 — A
- **Neu: Sende-Identitäten für Geräte mit Login.** Text.

## v1.7.0 — 2026-12-01 — Alte Stable
- **Neu: Etwas, das schon belegt veröffentlicht wurde.** Text.
"""

KOPF = "# Kopf\n"
ZEILE_A = "Sende-Identitäten\t2027-01-08\tTestumgebung A\tbestanden\tMessprotokoll 1\n"
ZEILE_B = "Dienst startet schneller\t2027-01-09\tTestumgebung B\tbestanden\tmessung.txt\n"


def test_ohne_belege_fehlen_beide_neuen_funktionen_aber_nicht_die_der_alten_stable():
    fehlt = eb.pruefen(CHANGELOG, KOPF, "1.8.0")
    assert len(fehlt) == 2
    assert any("Sende-Identitäten" in z for z in fehlt) and any("startet schneller" in z for z in fehlt)
    assert not any("schon belegt" in z for z in fehlt)        # vor der letzten Stable


def test_mit_belegen_ist_alles_gut():
    assert eb.pruefen(CHANGELOG, KOPF + ZEILE_A + ZEILE_B, "1.8.0") == []


def test_ein_fehlender_beleg_wird_genannt():
    fehlt = eb.pruefen(CHANGELOG, KOPF + ZEILE_A, "1.8.0")
    assert len(fehlt) == 1 and fehlt[0].startswith("1.7.2:") and "startet schneller" in fehlt[0]


@pytest.mark.parametrize("zeile", [
    "Sende-Identitäten\t2027-01-08\tWindows\tgescheitert\tMessprotokoll 2\n",       # nicht bestanden
    "Sende-Identitäten\t8.1.2027\tWindows\tbestanden\tMessprotokoll 2\n",           # kein ISO-Datum
    "Sende-Identitäten\t2027-01-08\t\tbestanden\tMessprotokoll 2\n",                # ohne Umgebung
    "Sende-Identitäten\t2027-01-08\tWindows\tbestanden\t\n",                        # ohne Fundstelle
    "Sende\t2027-01-08\tWindows\tbestanden\tMessprotokoll 2\n",                     # Name zu kurz
])
def test_ein_ungueltiger_beleg_zaehlt_nicht(zeile):
    fehlt = eb.pruefen(CHANGELOG, KOPF + zeile + ZEILE_B, "1.8.0")
    assert len(fehlt) == 1 and "Sende-Identitäten" in fehlt[0]


@pytest.mark.parametrize("version", ["1.7.2", "1.7.1", "1.8.7"])
def test_zwischenfassungen_werden_nicht_geprueft(version):
    assert eb.pruefen(CHANGELOG, KOPF, version) == []


def test_ohne_abschnitt_der_stable_zaehlen_alle_zwischenfassungen_bis_zur_letzten_stable():
    ohne = CHANGELOG.split("## v1.7.2")[1]
    fehlt = eb.pruefen("# Changelog\n\n## v1.7.2" + ohne, KOPF, "1.8.0")
    assert len(fehlt) == 2


def test_aufruf_liefert_exit_1_ohne_beleg_und_0_mit(tmp_path, monkeypatch, capsys):
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    (tmp_path / "echtlaeufe.tsv").write_text(KOPF, encoding="utf-8")
    monkeypatch.setattr(eb, "CHANGELOG", tmp_path / "CHANGELOG.md")
    monkeypatch.setattr(eb, "BELEGE", tmp_path / "echtlaeufe.tsv")
    assert eb.main(["x", "v1.8.0"]) == 1
    assert "Kein Echtlauf-Beleg" in capsys.readouterr().err
    (tmp_path / "echtlaeufe.tsv").write_text(KOPF + ZEILE_A + ZEILE_B, encoding="utf-8")
    assert eb.main(["x", "v1.8.0"]) == 0
    assert eb.main(["x", "v1.8.3"]) == 0                  # Zwischenfassung: nichts zu prüfen


def test_die_belegdatei_und_der_hook_sind_da():
    assert (WURZEL / "tools" / "echtlaeufe.tsv").exists()
    hook = (WURZEL / "tools" / "hooks" / "pre-push").read_text(encoding="utf-8")
    assert "echtlauf_beleg.py" in hook and "refs/tags/v" in hook
    assert subprocess.run(["sh", "-n", str(WURZEL / "tools" / "hooks" / "pre-push")]).returncode == 0


def test_echtes_changelog_wird_gelesen():
    """Die Gateway-Überschriften (`## v1.17.0 — …`) werden erkannt; ein Neu-Eintrag steht in einer Zwischenfassung."""
    text = (WURZEL / "CHANGELOG.md").read_text(encoding="utf-8")
    fassungen = [f for f, _ in eb._abschnitte(text)]
    assert fassungen[0].count(".") == 2 and "1.17.0" in fassungen
    assert eb.neue_funktionen(text, "1.18.0") is not None
