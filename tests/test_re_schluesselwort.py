"""re.split/re.sub/re.subn: maxsplit und count nur als Schlüsselwort.

Seit Python 3.13 sind sie als Positionsargument veraltet (DeprecationWarning) und
sollen später entfallen. Wer `re.sub(muster, ersatz, text, re.I)` schreibt, meint
oft die Flags und setzt stattdessen count=2 — als Schlüsselwort fällt das auf.
"""
import ast
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent


def fundstellen(quelle: str, name: str = "<code>") -> list[str]:
    aus = []
    for n in ast.walk(ast.parse(quelle)):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "re"
                and n.func.attr in ("split", "sub", "subn")
                and len(n.args) >= (3 if n.func.attr == "split" else 4)):
            aus.append(f"{name}:{n.lineno} re.{n.func.attr}")
    return aus


def test_keine_positionellen_zaehler():
    aus = []
    for p in sorted((WURZEL / "app").rglob("*.py")) + sorted((WURZEL / "tools").rglob("*.py")):
        aus += fundstellen(p.read_text("utf-8"), str(p.relative_to(WURZEL)))
    assert not aus, aus


def test_gegenprobe():
    assert fundstellen('import re\nre.split(r":", t, 1)')
    assert fundstellen('import re\nre.sub("a", "b", t, re.I)')
    assert not fundstellen('import re\nre.split(r":", t, maxsplit=1)\nre.sub("a", "b", t, flags=re.I)')
