"""Echtlauf-Beleg vor einer Stable-Fassung (x.y.0): Jede neue Hauptfunktion braucht einen Beleg (Belegordner aus ECHTLAUF_BELEGE).

Diese Tests MÜSSEN fehlschlagen, wenn:
  - ein Stable-Tag ohne Beleg für einen Eintrag „Neu“ durchginge,
  - ein ungültiger Beleg (Ergebnis nicht „bestanden“, ohne Datum, Umgebung oder Fundstelle) zählte,
  - ein Eintrag „Neu“ aus einer Zwischenfassung (x.y.z) vor der Stable übersehen würde,
  - die Neu-Einträge VOR der letzten Stable fälschlich mitgeprüft würden,
  - die volle Sperre ohne die Umgebungsvariable (oder mit einem Ordner, den es nicht gibt) grün würde,
  - ein fehlendes oder nach den Belegen geändertes Siegel durchginge,
  - die öffentliche Prüfung ohne Siegel oder mit einer unechten Prüfsumme grün würde,
  - der pre-push-Hook die Prüfung für Stable-Tags nicht aufriefe oder sie ohne die Variable durchließe.
"""
import os
import re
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


@pytest.mark.parametrize("version", ["1.7.2", "1.7.1", "1.8.7", "1.8.0-beta.1", "1.8.0-beta.10"])
def test_zwischenfassungen_werden_nicht_geprueft(version):
    assert eb.pruefen(CHANGELOG, KOPF, version) == []


def test_ohne_abschnitt_der_stable_zaehlen_alle_zwischenfassungen_bis_zur_letzten_stable():
    ohne = CHANGELOG.split("## v1.7.2")[1]
    fehlt = eb.pruefen("# Changelog\n\n## v1.7.2" + ohne, KOPF, "1.8.0")
    assert len(fehlt) == 2


def test_betas_zaehlen_bis_zur_letzten_stable():
    """„## v1.8.0-beta.2“ ist nicht die Stable 1.8.0 — sonst endete die Suche an der ersten Beta."""
    betas = CHANGELOG.replace("## v1.7.2 ", "## v1.8.0-beta.2 ").replace("## v1.7.1 ", "## v1.8.0-beta.1 ")
    fehlt = eb.pruefen(betas, KOPF, "1.8.0")
    assert [f.split(":")[0] for f in fehlt] == ["1.8.0-beta.2", "1.8.0-beta.1"]


@pytest.fixture
def ablage(monkeypatch, tmp_path):
    """Ein Arbeitsbaum mit Changelog, Siegelordner und (noch leerem) Belegordner."""
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    ordner = tmp_path / "belege"
    ordner.mkdir()
    monkeypatch.setattr(eb, "CHANGELOG", tmp_path / "CHANGELOG.md")
    monkeypatch.setattr(eb, "BELEGE", tmp_path / "nicht-da.tsv")
    monkeypatch.setattr(eb, "SIEGEL", tmp_path / "siegel")
    monkeypatch.setenv(eb.ORDNER_VARIABLE, str(ordner))
    return ordner


def test_ohne_die_variable_ist_die_sperre_rot_nicht_still_gruen(ablage, monkeypatch, capsys):
    monkeypatch.delenv(eb.ORDNER_VARIABLE)
    assert eb.main(["x", "v1.8.0"]) == 1
    assert eb.ORDNER_VARIABLE in capsys.readouterr().err
    monkeypatch.setenv(eb.ORDNER_VARIABLE, str(ablage / "gibt-es-nicht"))
    assert eb.main(["x", "v1.8.0"]) == 1


def test_fehlt_ein_beleg_ist_die_sperre_rot(ablage, capsys):
    (ablage / "a.tsv").write_text(KOPF + ZEILE_A, encoding="utf-8")
    assert eb.main(["x", "v1.8.0"]) == 1
    assert "Kein Echtlauf-Beleg" in capsys.readouterr().err
    assert eb.main(["x", "siegel", "1.8.0"]) == 1, "ohne vollständige Belege kein Siegel"


def test_belege_aus_mehreren_dateien_zaehlen_und_das_siegel_schliesst_die_sperre(ablage, capsys):
    (ablage / "a.tsv").write_text(KOPF + ZEILE_A, encoding="utf-8")
    (ablage / "b.tsv").write_text(KOPF + ZEILE_B, encoding="utf-8")
    assert eb.main(["x", "1.8.0"]) == 1, "Belege vollständig, aber das Siegel fehlt"
    assert eb.main(["x", "siegel", "1.8.0"]) == 0
    assert eb.main(["x", "v1.8.0"]) == 0
    text = (eb.SIEGEL / "1.8.0.txt").read_text(encoding="utf-8")
    assert re.fullmatch(r"1\.8\.0 [0-9a-f]{64}\n", text)
    assert "Messprotokoll" not in text and "Testumgebung" not in text, "das Siegel enthält keine Belegdaten"
    assert eb.main(["x", "1.8.3"]) == 0                  # Zwischenfassung: nichts zu prüfen


VERSCHOBEN_A = "Sende-Identitäten\t2027-01-08\tnoch kein Lauf\tverschoben auf {}\tEntscheidung vom 2027-01-08\n"


def test_verschoben_gilt_nur_fuer_diese_funktion_und_nur_bis_zur_genannten_fassung():
    assert eb.pruefen(CHANGELOG, VERSCHOBEN_A.format("1.9") + ZEILE_B, "1.8.0") == []
    assert len(eb.pruefen(CHANGELOG, VERSCHOBEN_A.format("1.9"), "1.8.0")) == 1, "die andere Funktion fehlt weiter"
    for zu_spaet in ("1.8", "1.7"):
        assert len(eb.pruefen(CHANGELOG, VERSCHOBEN_A.format(zu_spaet) + ZEILE_B, "1.8.0")) == 1, zu_spaet
    assert eb.pruefen(CHANGELOG, VERSCHOBEN_A.format("1.10") + ZEILE_B, "1.8.0") == [], "1.10 kommt nach 1.8"
    ohne_grund = VERSCHOBEN_A.format("1.9").replace("Entscheidung vom 2027-01-08", "")
    assert len(eb.pruefen(CHANGELOG, ohne_grund + ZEILE_B, "1.8.0")) == 1
    assert len(eb.pruefen(CHANGELOG, VERSCHOBEN_A.replace(" auf {}", "") + ZEILE_B, "1.8.0")) == 1, "ohne Fassung zählt es nicht"


def test_verschobenes_wird_bei_jeder_pruefung_genannt_und_steht_im_siegel(ablage, capsys):
    (ablage / "a.tsv").write_text(VERSCHOBEN_A.format("1.9") + ZEILE_B, encoding="utf-8")
    assert eb.main(["x", "siegel", "1.8.0"]) == 0
    capsys.readouterr()
    assert eb.main(["x", "v1.8.0"]) == 0
    aus = capsys.readouterr().err
    assert "OHNE Echtlauf, verschoben: Sende-Identitäten" in aus and "jede neue Funktion hat" not in aus
    (ablage / "a.tsv").write_text(VERSCHOBEN_A.format("1.10") + ZEILE_B, encoding="utf-8")
    assert eb.main(["x", "v1.8.0"]) == 1, "weiter verschoben: neues Siegel nötig"
    (ablage / "a.tsv").write_text(VERSCHOBEN_A.format("1.9") + ZEILE_A + ZEILE_B, encoding="utf-8")
    eb.main(["x", "siegel", "1.8.0"]); capsys.readouterr()
    assert eb.main(["x", "v1.8.0"]) == 0 and "OHNE Echtlauf" not in capsys.readouterr().err, "der nachgeholte Lauf geht vor"


def test_ein_nach_dem_siegel_geaenderter_beleg_macht_es_ungueltig(ablage):
    (ablage / "a.tsv").write_text(KOPF + ZEILE_A + ZEILE_B, encoding="utf-8")
    assert eb.main(["x", "siegel", "1.8.0"]) == 0
    (ablage / "a.tsv").write_text(KOPF + ZEILE_A.replace("Messprotokoll 1", "Messprotokoll 2") + ZEILE_B, encoding="utf-8")
    assert eb.main(["x", "1.8.0"]) == 1


def test_die_oeffentliche_pruefung_braucht_nur_das_siegel(ablage, monkeypatch, capsys):
    monkeypatch.delenv(eb.ORDNER_VARIABLE)
    assert eb.main(["x", "oeffentlich", "1.8.0"]) == 1
    assert "docs/echtlauf/1.8.0.txt" in capsys.readouterr().err
    eb.SIEGEL.mkdir()
    (eb.SIEGEL / "1.8.0.txt").write_text("1.8.0 " + "ab" * 32 + "\n", encoding="utf-8")
    assert eb.main(["x", "oeffentlich", "1.8.0"]) == 0
    (eb.SIEGEL / "1.8.0.txt").write_text("1.8.0 zu-kurz\n", encoding="utf-8")
    assert eb.main(["x", "oeffentlich", "1.8.0"]) == 1, "nur eine echte Prüfsumme zählt"


def test_fassung_ohne_neue_hauptfunktion_braucht_weder_belege_noch_siegel(ablage, monkeypatch):
    (ablage.parent / "CHANGELOG.md").write_text("# Changelog\n\n## v1.8.0 — 2027-01-10 — Stable\n- **Behoben: x.**\n",
                                               encoding="utf-8")
    monkeypatch.delenv(eb.ORDNER_VARIABLE)
    assert eb.main(["x", "1.8.0"]) == 0 and eb.main(["x", "oeffentlich", "1.8.0"]) == 0


def test_der_hook_ruft_das_echte_skript_und_bricht_ohne_variable_ab(tmp_path):
    """Hook gegen eine Kopie des echten Skripts (nicht den Stand-in) mit eigenem Changelog: ohne ECHTLAUF_BELEGE kein Push."""
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "echtlauf_beleg.py").write_text((WURZEL / "tools" / "echtlauf_beleg.py").read_text(encoding="utf-8"),
                                                          encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    hook = WURZEL / "tools" / "hooks" / "pre-push"
    eingabe = "refs/tags/v1.8.0 " + "a" * 40 + " refs/tags/v1.8.0 " + "0" * 40 + "\n"
    env = {k: v for k, v in os.environ.items() if k != eb.ORDNER_VARIABLE}
    env["ECHTLAUF_BELEG_SKRIPT"] = str(tmp_path / "tools" / "echtlauf_beleg.py")
    r = subprocess.run(["sh", str(hook)], input=eingabe, capture_output=True, text=True, env=env)
    assert r.returncode == 1 and eb.ORDNER_VARIABLE in r.stderr and "Echtlauf-Beleg fehlt" in r.stderr
    (tmp_path / "belege").mkdir()
    (tmp_path / "belege" / "a.tsv").write_text(KOPF + ZEILE_A + ZEILE_B, encoding="utf-8")
    env[eb.ORDNER_VARIABLE] = str(tmp_path / "belege")
    r = subprocess.run(["sh", str(hook)], input=eingabe, capture_output=True, text=True, env=env)
    assert r.returncode == 1 and "Siegel" in r.stderr, "Belege da, Siegel fehlt: der Push bleibt gesperrt"
    subprocess.run([sys.executable, env["ECHTLAUF_BELEG_SKRIPT"], "siegel", "1.8.0"], check=True, env=env,
                   capture_output=True)
    r = subprocess.run(["sh", str(hook)], input=eingabe, capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr


def test_die_belegdatei_und_der_hook_sind_da():
    assert (WURZEL / "tools" / "echtlaeufe.tsv").exists()
    hook = (WURZEL / "tools" / "hooks" / "pre-push").read_text(encoding="utf-8")
    assert "echtlauf_beleg.py" in hook and "refs/tags/v" in hook
    assert subprocess.run(["sh", "-n", str(WURZEL / "tools" / "hooks" / "pre-push")]).returncode == 0


def test_echtes_changelog_wird_gelesen():
    """Die Gateway-Überschriften (`## v1.17.0 — …`) werden erkannt; ein Neu-Eintrag steht in einer Zwischenfassung."""
    text = (WURZEL / "CHANGELOG.md").read_text(encoding="utf-8")
    fassungen = [f for f, _ in eb._abschnitte(text)]
    assert re.fullmatch(r"\d+\.\d+\.\d+(-beta\.\d+)?", fassungen[0]) and "1.17.0" in fassungen
    assert eb.neue_funktionen(text, "1.18.0") is not None
