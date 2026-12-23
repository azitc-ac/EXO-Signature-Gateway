"""Pfade aus Werten zusammensetzen, die von außen kommen (Adressen, Kennungen, Dateinamen) — der EINE Weg.

Ein solcher Wert wird genau EIN Name unterhalb des Basisordners. Alles, was einen anderen Ordner erreichen könnte, wird
abgelehnt. Für ganze relative Pfade (Wiederherstellung aus einem Backup) gibt es `secure_io.safe_join`.
"""
from __future__ import annotations

from pathlib import Path


class UngueltigerName(ValueError):
    """Der Wert taugt nicht als einzelner Datei- oder Ordnername."""


def einzelname(wert: str) -> str:
    w = str(wert or "")
    if not w or w in (".", "..") or len(w.encode("utf-8", "surrogatepass")) > 255 \
            or any(z in "/\\" or ord(z) < 32 or ord(z) == 127 for z in w):
        raise UngueltigerName(f"Ungültiger Name: {w[:60]!r}")
    return w


def unter(basis: Path, *teile: str) -> Path:
    """basis/teil/teil… mit geprüften Teilen."""
    p = Path(basis)
    for t in teile:
        p = p / einzelname(t)
    return p
