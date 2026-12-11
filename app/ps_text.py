"""Werte in PowerShell-Skripttext einsetzen — ein Weg, immer als Literal.

WOZU
----
Die Skripte für Exchange Online entstehen als Python-f-Strings. Roh
eingesetzte Einstellungswerte (Gateway-Name, Mitgliederliste, Regelnamen) in
doppelten Anführungszeichen wertet PowerShell aus (`$(...)`, `$variable`); ein
Gateway-Name mit `$(...)` liefe als Befehl, mit den Rechten der
Exchange-Anmeldung. Ein Apostroph in einfachen Anführungszeichen bräche das
Skript.

REGEL
-----
* Jeder Wert steht in EINFACHEN Anführungszeichen und geht durch `lit()`
  (bzw. `quoted()` / `array()`, die die Anführungszeichen mitliefern).
  In einfachen Anführungszeichen ist `'` das einzige Sonderzeichen.
* Zeilenumbrüche werden zu Leerzeichen, damit ein Wert keine Zeile einschiebt
  (auch nicht aus einem Kommentar heraus).
* Erzwungen von `tests/test_ps_text.py` über alle Skript-f-Strings.
"""
from __future__ import annotations

import contextlib
import os
import tempfile


def lit(wert) -> str:
    """Inhalt für `'…'` — ohne die Anführungszeichen selbst."""
    return str(wert or "").replace("\r", " ").replace("\n", " ").replace("'", "''")


def quoted(wert) -> str:
    """Vollständiges Single-Quote-Literal: `'…'`."""
    return "'" + lit(wert) + "'"


def kommentar(wert) -> str:
    """Für eine `#`-Kommentarzeile: nur ohne Zeilenumbruch."""
    return str(wert or "").replace("\r", " ").replace("\n", " ")


def array(werte) -> str:
    """PowerShell-Array aus Literalen: `@('a', 'b')`."""
    return "@(" + ", ".join(quoted(w) for w in werte) + ")"


_FARBCODE = __import__("re").compile(r"\x1b\[[0-9;]*[A-Za-z]")


def ausgabe(proc) -> str:
    """stdout + stderr eines PowerShell-Laufs, ohne ANSI-Farbcodes.

    pwsh färbt Warnungen auch bei umgeleiteter Ausgabe; in der Oberfläche
    erschienen sie roh („[33;1mWARNING: The command completed successfully
    but no settings … have been modified“). EIN Weg für alle
    Aufrufer — tests/test_ps_ausgabe.py verbietet das Zusammensetzen von Hand."""
    return _FARBCODE.sub("", ((proc.stdout or "") + "\n" + (proc.stderr or ""))).strip()


# ── Listen und Skripte an PowerShell übergeben ───────────────────────────────
# Eine Mitgliederliste gehört NIE als Kommandozeilenargument an `pwsh`: Unter Linux darf ein einzelnes
# Argument höchstens 131.072 Bytes lang sein (MAX_ARG_STRLEN), 5.000 Adressen à 26 Zeichen sind schon
# mehr — `subprocess.run` scheitert dann mit „Argument list too long“, bevor Exchange etwas sieht.
# Dasselbe gilt für ein Skript, das Adressen enthält und mit `-Command` übergeben wird. Deshalb: Liste
# bzw. Skript in eine Datei (600, danach gelöscht) und deren Pfad übergeben.
# Erzwungen von `tests/test_ps_argumente.py`.

@contextlib.contextmanager
def listendatei(werte):
    """Liste als Textdatei, eine Zeile je Wert (UTF-8); liefert den Pfad, löscht die Datei danach.
    Das Skript liest sie mit `Get-Content` und fügt die Zeilen zu seinem bisherigen Komma-Wert zusammen."""
    fd, pfad = tempfile.mkstemp(prefix="ps-liste-", suffix=".txt")      # mkstemp: Modus 600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(str(w) for w in werte))
        yield pfad
    finally:
        with contextlib.suppress(OSError):
            os.unlink(pfad)


@contextlib.contextmanager
def skriptdatei(text):
    """Skripttext als `.ps1` (UTF-8 mit Kennung, 600) für `pwsh -File`; löscht die Datei danach."""
    fd, pfad = tempfile.mkstemp(prefix="ps-skript-", suffix=".ps1")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig") as f:
            f.write(text)
        yield pfad
    finally:
        with contextlib.suppress(OSError):
            os.unlink(pfad)

