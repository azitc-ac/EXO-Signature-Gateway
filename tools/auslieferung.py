#!/usr/bin/env python3
"""Welche Pfade gehen an Betreiber aus — und welche nicht?

Eine neue Version und ein Changelog-Eintrag gibt es nur für Änderungen am
ausgelieferten Produkt. Doku, Tests, Werkzeuge, CI und Prüfabläufe ändern für
den Betreiber nichts und bekommen weder eine Versionsnummer noch einen Eintrag.

Was NICHT ausgeliefert wird, steht in `tools/nicht_ausgeliefert.txt` — je
Repository eigen, eine Zeile je Muster:

    docs/              Verzeichnis (endet auf /)
    README.md          einzelne Datei
    !tools/x.py        Ausnahme: doch ausgeliefert (gilt vor allen anderen)

Alles, was dort nicht steht, gilt als ausgeliefert. Im Zweifel also Version und
Eintrag — ein vergessener Eintrag in der Liste kostet einen überflüssigen
Changelog-Eintrag, ein zu breites Muster dagegen eine stille Produktänderung.

Benutzt von `tools/hooks/pre-commit` und `tests/test_auslieferung.py`.

Aufruf (Hook): Pfade zeilenweise auf stdin, Ausgabe = die ausgelieferten.

Ausnahme für reine Kommentaränderungen: `--nur-kommentare` prüft je Pfad den
Stand im Index gegen HEAD. Ändern sich ausschließlich Kommentare (Python-
Kommentare und Docstrings, Jinja- und HTML-Kommentare, JS-/CSS-Block- und
Zeilenkommentare), ändert sich am ausgelieferten Verhalten nichts — dann ist
keine neue Version nötig. Sichtbarer Text in Vorlagen zählt NICHT als
Kommentar: Er ist Produkt. Ausgabe = die Pfade, bei denen mehr als Kommentare
geändert ist (leer = alles nur Kommentar).
"""
from __future__ import annotations

import sys
from pathlib import Path

LISTE = Path(__file__).resolve().parent / "nicht_ausgeliefert.txt"


def muster(text: str | None = None) -> tuple[list[str], list[str]]:
    """(nicht ausgeliefert, Ausnahmen) aus der Liste."""
    if text is None:
        text = LISTE.read_text(encoding="utf-8")
    weg, doch = [], []
    for zeile in text.splitlines():
        zeile = zeile.split("#", 1)[0].strip()
        if not zeile:
            continue
        (doch if zeile.startswith("!") else weg).append(zeile.lstrip("!"))
    return weg, doch


def _trifft(pfad: str, m: str) -> bool:
    return pfad.startswith(m) if m.endswith("/") else pfad == m


def ausgeliefert(pfade: list[str], text: str | None = None) -> list[str]:
    weg, doch = muster(text)
    return [p for p in pfade
            if any(_trifft(p, m) for m in doch) or not any(_trifft(p, m) for m in weg)]


# ── Nur Kommentare geändert? ─────────────────────────────────────────────────

def _ohne_docstrings(baum):
    import ast
    for knoten in ast.walk(baum):
        if isinstance(knoten, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            rumpf = knoten.body
            if rumpf and isinstance(rumpf[0], ast.Expr) and isinstance(rumpf[0].value, ast.Constant) \
                    and isinstance(rumpf[0].value.value, str):
                knoten.body = rumpf[1:] or [ast.Pass()]
    return baum


def _ps_ohne_kommentare(text: str) -> str:
    """PowerShell ohne ganze Kommentarzeilen und <# … #>-Blöcke. Zeilen in
    Here-Strings (@" … "@, @' … '@) sind Inhalt und bleiben stehen."""
    import re
    raus, im_string, im_block = [], None, False
    for zeile in text.splitlines():
        rumpf = zeile.strip()
        if im_string:
            raus.append(zeile)
            if rumpf.startswith(im_string):
                im_string = None
            continue
        if im_block:
            if "#>" in zeile:
                im_block = False
            continue
        if rumpf.startswith("<#"):
            im_block = "#>" not in rumpf[2:]
            continue
        if rumpf.startswith("#"):
            continue
        m = re.search(r"@([\"'])\s*$", zeile)
        if m:
            im_string = m.group(1) + "@"
        raus.append(zeile)
    return "\n".join(raus)


def kern(pfad: str, text: str) -> str | None:
    """Inhalt ohne Kommentare — None, wenn der Dateityp nicht unterstützt ist
    (dann gilt jede Änderung als Produktänderung)."""
    import re
    # Begleitdokumente und Katalog-Metadaten ändern das Verhalten nicht: Text
    # für Leser bzw. Fassung und Prüfsummen eines Katalogs, dessen Code eigens
    # geprüft wird.
    if pfad.endswith(".md") or Path(pfad).name in ("FASSUNGEN", "KATALOG_VERSION"):
        return ""
    if pfad.endswith(".py"):
        import ast
        try:
            return ast.dump(_ohne_docstrings(ast.parse(text)))
        except SyntaxError:
            return None
    if pfad.endswith((".html", ".j2")):
        text = re.sub(r"\{#.*?#\}", "", text, flags=re.S)
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        # Skript- und Stilblöcke der Vorlage: Block- und ganze Zeilenkommentare
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        text = re.sub(r"(?m)^\s*//.*$", "", text)
    elif pfad.endswith((".js", ".css")):
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        if pfad.endswith(".js"):
            text = re.sub(r"(?m)^\s*//.*$", "", text)
    elif pfad.endswith(".sh") or Path(pfad).name in ("Dockerfile",):
        text = re.sub(r"(?m)^\s*#(?!!).*$", "", text)
    elif pfad.endswith((".lock", "requirements.txt")):
        text = re.sub(r"(?m)^\s*#.*$", "", text)
    elif pfad.endswith(".ps1"):
        text = _ps_ohne_kommentare(text)
    else:
        return None
    return "\n".join(z.rstrip() for z in text.splitlines() if z.strip())


def mehr_als_kommentare(pfade: list[str], alt, neu) -> list[str]:
    """Pfade, bei denen sich mehr als Kommentare ändert. `alt`/`neu`: Funktionen
    Pfad -> Text oder None (neu angelegt bzw. gelöscht zählt immer)."""
    raus = []
    for p in pfade:
        a, n = alt(p), neu(p)
        if a is None or n is None:
            raus.append(p)
            continue
        ka, kn = kern(p, a), kern(p, n)
        if ka is None or kn is None or ka != kn:
            raus.append(p)
    return raus


def _git_text(rev_pfad: str) -> str | None:
    import subprocess
    r = subprocess.run(["git", "show", rev_pfad], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


if __name__ == "__main__":
    pfade = [z.strip() for z in sys.stdin if z.strip()]
    if "--nur-kommentare" in sys.argv:
        print("\n".join(mehr_als_kommentare(pfade, lambda p: _git_text(f"HEAD:{p}"),
                                             lambda p: _git_text(f":{p}"))))
    else:
        print("\n".join(ausgeliefert(pfade)))
