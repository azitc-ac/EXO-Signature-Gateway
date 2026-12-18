"""Betreff-Kürzel #nogw: die Mail geht unberührt durch das Gateway (EINE Quelle für Erkennung und Entfernen).

Fest `#nogw`, Groß-/Kleinschreibung egal, überall im Betreff, aber nur als ganzes Wort: „#nogwxyz“ zählt
nicht. Gilt nur für die eine Mail; das Kürzel wird vor dem Versand aus dem Betreff entfernt.
"""
import re

KUERZEL = "#nogw"
_MUSTER = re.compile(r"(?<![\w#])" + re.escape(KUERZEL) + r"(?!\w)", re.IGNORECASE)


def im_betreff(betreff: str) -> bool:
    return bool(_MUSTER.search(betreff or ""))


def entfernen(betreff: str) -> str:
    """Kürzel samt umgebendem Leerraum durch ein Leerzeichen ersetzen, Ränder abschneiden."""
    return re.sub(r"\s*" + _MUSTER.pattern + r"\s*", " ", betreff or "", flags=re.IGNORECASE).strip()
