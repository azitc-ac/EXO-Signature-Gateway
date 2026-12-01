"""Keine Interna in Texten, die Betreiber und Öffentlichkeit lesen.

Das Repository ist öffentlich, der Changelog erscheint zudem im „Was ist neu?“
der Oberfläche. Lehren, Anlässe, Prüfabläufe, Prüfkarten und Arbeitsweise
gehören in die Commit-Nachricht oder ins private Gedächtnis — Regel in
CLAUDE.md, Abschnitt „Changelog: was öffentlich wird — VERBINDLICH“.
Begriffe: tools/oeffentlich_verboten.txt (ergänzbar).

Einträge bis einschließlich v1.14.0 bleiben unangetastet; geprüft wird ab v1.14.1.
"""
from __future__ import annotations

import fnmatch
import importlib.util
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("auslieferung", REPO / "tools" / "auslieferung.py")
al = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(al)
DOK_ENDUNGEN = (".md", ".txt", ".rst", ".adoc", ".pdf", ".docx", ".odt")
AB_VERSION = (1, 14, 1)

# Bewusste Ausnahmen (Pfad → Grund). Prozessdoku gehört nicht hierher, sondern
# ins private Repository (so geschehen mit docs/release-test.md, 01.12.2026).
AUSNAHMEN: dict[str, str] = {}


def begriffe(text: str | None = None) -> list[re.Pattern]:
    if text is None:
        text = (REPO / "tools" / "oeffentlich_verboten.txt").read_text(encoding="utf-8")
    zeilen = [z.strip() for z in text.splitlines()]
    return [re.compile(z, re.I) for z in zeilen if z and not z.startswith("#")]


def changelog_ab(text: str, ab: tuple) -> str:
    teile = re.split(r"(?m)^(?=## v)", text)
    behalten = []
    for t in teile:
        m = re.match(r"## v(\d+)\.(\d+)\.(\d+)", t)
        if m and tuple(int(x) for x in m.groups()) >= ab:
            behalten.append(t)
    return "".join(behalten)


def funde(texte: dict[str, str], muster: list[re.Pattern]) -> list[str]:
    aus = []
    for name, text in texte.items():
        for nr, zeile in enumerate(text.splitlines(), 1):
            for m in muster:
                if m.search(zeile):
                    aus.append(f"{name}:{nr}: „{m.search(zeile).group(0)}“ — {zeile.strip()[:90]}")
    return aus


def oeffentliche_texte() -> dict[str, str]:
    dateien = [REPO / "README.md", REPO / "SECURITY.md", REPO / "UPDATE.md",
               *sorted((REPO / "docs").glob("*.md")),
               *sorted((REPO / "contrib").rglob("*.md")),
               *sorted((REPO / "azure").rglob("*.md"))]
    texte = {str(p.relative_to(REPO)): p.read_text(encoding="utf-8")
             for p in dateien if p.exists() and str(p.relative_to(REPO)) not in AUSNAHMEN}
    texte["CHANGELOG.md (ab v1.14.1)"] = changelog_ab(
        (REPO / "CHANGELOG.md").read_text(encoding="utf-8"), AB_VERSION)
    return texte


def test_keine_interna_in_oeffentlichen_texten():
    f = funde(oeffentliche_texte(), begriffe())
    assert not f, "Interna in kundensichtbaren Texten:\n" + "\n".join(f)


def test_gegenprobe():
    m = begriffe()
    cl = ("## v1.14.2 — x\n\nLehre aus dem Fehler: Prüfkarte S5 läuft.\n\n"
          "## v1.14.0 — alt\n\nAnlass war ein Vorfall.\n")
    f = funde({"c": changelog_ab(cl, AB_VERSION)}, m)
    assert len(f) == 3 and not any("Anlass" in x for x in f)
    assert not funde({"d": "Melde dich in einer neuen Sitzung an. S/MIME, M365."}, m)


# ── Freigabeliste: welche Dokumente überhaupt öffentlich liegen dürfen ───────
# Strukturell statt nach Wörtern: Eine neue Prüfliste, ein Entwurf, eine
# Planungsnotiz ist rot, egal wie sie heißt oder was darin steht.

def freigabe(text: str | None = None) -> list[str]:
    if text is None:
        text = (REPO / "tools" / "oeffentliche_dokumente.txt").read_text(encoding="utf-8")
    return [z.strip() for z in text.splitlines() if z.strip() and not z.lstrip().startswith("#")]


def _passt(pfad: str, muster: str) -> bool:
    a, b = pfad.split("/"), muster.split("/")
    return len(a) == len(b) and all(fnmatch.fnmatchcase(x, y) for x, y in zip(a, b))


def frei(pfad: str, liste: list[str]) -> bool:
    return any(_passt(pfad, m) for m in liste)


def nicht_freigegeben(dateien: list[str], liste: list[str]) -> list[str]:
    return [d for d in dateien
            if (d.lower().endswith(DOK_ENDUNGEN) or d.startswith("docs/")) and not frei(d, liste)]


def test_nur_freigegebene_dokumente_im_repository():
    dateien = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True,
                             text=True, check=True).stdout.splitlines()
    fremd = nicht_freigegeben(dateien, freigabe())
    assert not fremd, ("Nicht freigegebene Dokumente im öffentlichen Repository — Prozessdoku "
                       "gehört ins private claude-memory, Betreiberdoku in "
                       f"tools/oeffentliche_dokumente.txt: {fremd}")


def test_jedes_freigabemuster_trifft_etwas():
    dateien = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True,
                             text=True, check=True).stdout.splitlines()
    tot = [m for m in freigabe() if not any(_passt(d, m) for d in dateien)]
    assert not tot, f"Muster ohne Datei in tools/oeffentliche_dokumente.txt: {tot}"


def test_gegenprobe_freigabe():
    liste = ["README.md", "docs/installation.md", "legal/de/*.md"]
    assert nicht_freigegeben(["docs/release-test.md", "docs/plan.json", "notizen.txt",
                              "legal/de/x/y.md", "README.md", "legal/de/a.md", "app/x.py"],
                             liste) == ["docs/release-test.md", "docs/plan.json",
                                        "notizen.txt", "legal/de/x/y.md"]


# ── Pfade im Changelog: nur Ausgeliefertes oder freigegebene Betreiberdoku ───
# Nennt ein Eintrag tools/…, tests/…, .github/… oder ein nicht freigegebenes
# Dokument, beschreibt er etwas, das der Betreiber nicht bekommt.

_PFAD = re.compile(r"(?<![\w/.-])(\.?[\w-]+(?:/[\w.*-]+)+/?|[\w-]+\.(?:md|py|txt|yml|yaml|json|sh|ps1|js))(?![\w/])")


def interne_pfade(text: str, liste: list[str]) -> list[str]:
    aus = []
    for m in _PFAD.finditer(text):
        p = m.group(1).rstrip("/.")
        oben = p.split("/")[0]
        if "/" not in p and not (REPO / p).exists():
            continue                                  # Dateiname ohne Bezug zum Repository
        if "/" in p and not (REPO / oben).exists():
            continue                                  # „SMTP/TLS“, „Update/Backup“ …
        if al.ausgeliefert([p]) or frei(p, liste):
            continue
        aus.append(p)
    return aus


def test_changelog_nennt_keine_internen_pfade():
    cl = changelog_ab((REPO / "CHANGELOG.md").read_text(encoding="utf-8"), AB_VERSION)
    f = interne_pfade(cl, freigabe())
    assert not f, f"Changelog (ab v1.14.1) nennt Nicht-Ausgeliefertes: {sorted(set(f))}"


def test_gegenprobe_pfade():
    liste = ["README.md", "docs/installation.md"]
    t = ("`tools/release_karten.py` prüft, `tests/test_x.py` auch, `.github/workflows/ci.yml`, "
         "siehe `docs/release-test.md`. Erlaubt: `docs/installation.md`, README.md, "
         "`deploy/azure/cloud-init.yaml`, `app/handler.py`, SMTP/TLS.")
    assert sorted(interne_pfade(t, liste)) == [".github/workflows/ci.yml",
                                               "docs/release-test.md",
                                               "tests/test_x.py", "tools/release_karten.py"]
