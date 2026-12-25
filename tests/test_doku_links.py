"""Relative Links in README und docs/ zeigen auf vorhandene Dateien und Anker.

Seit v1.10.3 ist das README ein Schaufenster, die Details liegen in docs/.
Querverweise zwischen den Dateien brechen still, wenn eine Überschrift
umbenannt wird — GitHub zeigt dann einfach den Seitenanfang.
"""
import re
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
DATEIEN = [WURZEL / "README.md", *sorted((WURZEL / "docs").glob("*.md"))]


def _anker(datei: Path) -> set[str]:
    """Anker wie GitHub: klein, Satzzeichen weg, Leerzeichen → Bindestrich."""
    text = re.sub(r"```.*?```", "", datei.read_text(encoding="utf-8"), flags=re.S)
    return {re.sub(r"[^\w\- ]", "", k.strip().lower()).replace(" ", "-")
            for k in re.findall(r"^#{1,6} (.+)$", text, re.M)}


def _links(datei: Path):
    text = re.sub(r"```.*?```", "", datei.read_text(encoding="utf-8"), flags=re.S)
    for ziel in re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'src="([^"]+)"', text):
        if not re.match(r"[a-z]+:", ziel):
            yield ziel


@pytest.mark.parametrize("datei", DATEIEN, ids=lambda p: p.name)
def test_relative_links_und_anker(datei):
    kaputt = []
    for ziel in _links(datei):
        pfad, _, anker = ziel.partition("#")
        zieldatei = (datei.parent / pfad).resolve() if pfad else datei
        if not zieldatei.exists():
            kaputt.append(ziel)
        elif anker and zieldatei.suffix == ".md" and anker not in _anker(zieldatei):
            kaputt.append(ziel)
    assert not kaputt, f"{datei.name}: {kaputt}"


def test_pruefung_greift():
    """Ohne einen einzigen Anker-Link wäre der Test oben still grün."""
    assert any("#" in z for d in DATEIEN for z in _links(d))


def test_html_zeile_nicht_direkt_vor_markdown():
    """Auf GitHub reicht ein HTML-Block bis zur nächsten Leerzeile. Steht direkt
    unter einem <img> ein Listenpunkt, erscheint er roh, mit sichtbaren ** und -."""
    import re
    html = re.compile(r"^\s*</?(img|p|div|br|table|details|summary)\b")
    fehler = []
    for p in [WURZEL / "README.md", *sorted((WURZEL / "docs").glob("*.md"))]:
        zeilen = p.read_text(encoding="utf-8").splitlines()
        im_code = False
        for i in range(1, len(zeilen)):
            if zeilen[i - 1].lstrip().startswith("```"):
                im_code = not im_code
            if im_code:
                continue
            z = zeilen[i]
            if html.match(zeilen[i - 1]) and z.strip() and not z.lstrip().startswith("<"):
                fehler.append(f"{p.relative_to(WURZEL)}:{i + 1}: {z[:60]}")
    assert not fehler, "Leerzeile zwischen HTML und Markdown fehlt:\n" + "\n".join(fehler)


def test_zertifikate_ueber_den_hub_haben_ueberall_denselben_stand():
    """README, Funktionsliste und Hintergründe sagen dasselbe: „in Vorbereitung“ überall oder nirgends."""
    import re
    from pathlib import Path
    wurzel = Path(__file__).resolve().parent.parent
    absaetze = {}
    for datei, anfang in (("README.md", "**Kostenpflichtige Zertifikate über den Signature Hub:**"),
                          ("docs/funktionen.md", "*Kostenpflichtige Zertifikate über den Signature Hub"),
                          ("docs/hintergruende.md", "Der Bezug von Zertifikaten kommerzieller Anbieter über EXO Signature HUB"),
                          ("docs/hintergruende.md", "## Zertifikatsbezug über den Hub"),
                          ("docs/hintergruende.md", "Alternative zum Zertifikatsbezug über den HUB")):
        text = (wurzel / datei).read_text(encoding="utf-8")
        assert text.count(anfang) == 1, (datei, anfang)
        absaetze[datei, anfang] = bool(re.search("in Vorbereitung", text[text.index(anfang):][:200], re.I))
    assert len(set(absaetze.values())) == 1, absaetze


def test_fristen_in_der_doku_sind_die_aus_dem_code():
    """Jede Zahl steht nur in `fristen.WERTE`; die Doku nennt sie, also wird sie hier gegen den Code gehalten."""
    import re
    from pathlib import Path
    import fristen
    import settings_store
    wurzel = Path(__file__).resolve().parent.parent
    doku = {p.name: p.read_text(encoding="utf-8") for p in (*sorted((wurzel / "docs").glob("*.md")), wurzel / "README.md")}
    genannt = {}
    for name, text in doku.items():
        for schluessel, zahl in re.findall(r"`([A-Z_]+_DAYS)` \(Vorgabe \*{0,2}(\d+) Tage", text):
            genannt.setdefault(schluessel, []).append((name, int(zahl)))
    assert {k for k in fristen.WERTE if k.endswith("RETENTION_DAYS")} <= set(genannt), "jede Aufbewahrung steht mit Vorgabe in der Doku"
    # Stellen, die die Frist umschreiben, statt den Schlüssel zu nennen
    for schluessel, name, muster in (
            ("SECURE_PORTAL_RETENTION_DAYS", "funktionen.md", r"Portal-Kopie wird nach der Aufbewahrungsfrist gelöscht \(Vorgabe (\d+) Tage"),
            ("AENDERUNGEN_RETENTION_DAYS", "funktionen.md", r"Aufbewahrung einstellbar \(Vorgabe (\d+) Tage"),
            ("AENDERUNGEN_RETENTION_DAYS", "betrieb.md", r"Änderungsprotokoll aufbewahren \(Tage\), Vorgabe (\d+)"),
            ("LE_RENEW_DAYS", "installation.md", r"\(Vorgabe (\d+) Tage, am HTTP-Weg")):
        treffer = re.findall(muster, doku[name])
        assert treffer, (name, muster)
        genannt.setdefault(schluessel, []).extend((name, int(z)) for z in treffer)
    falsch = [(k, stelle, fristen.WERTE[k][0]) for k, stellen in genannt.items() for stelle in stellen if stelle[1] != fristen.WERTE[k][0]]
    assert not falsch, falsch
    assert {k: settings_store.DEFAULTS[k] for k in fristen.WERTE} == {k: v[0] for k, v in fristen.WERTE.items()}
