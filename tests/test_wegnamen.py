"""Ein Weg in der Oberfläche heißt überall so, wie der Knopf beschriftet ist.

Derselbe Weg unter zwei Namen (Meldung „Erneut anmelden“, Knopf
„App-Registrierung neu einrichten“) schickt den Leser auf die Suche nach einem
Knopf, den es so nicht gibt. Geprüft wird: jeder in Meldungen
genannte Weg der Form `→ „Beschriftung“` steht als Beschriftung eines
Bedienelements in den Vorlagen.
"""
import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
VORLAGEN = APP / "webui" / "templates"

# Ende der Beschriftung: `(?!\w)` statt `\b` — `\b` verlangt nach einem „)“ ein Wortzeichen und ließe jede
# Beschriftung wie „Log-Aufbewahrung (Tage)“ durchfallen.
# Kurz, einzeilig, ohne Ziffern: eine Beschriftung, kein Zitat oder Datum.
_VERWEIS = re.compile(r"→ „([^“\"\n\d]{1,50})“")


def _verweise() -> dict[str, list[str]]:
    aus: dict[str, list[str]] = {}
    for p in APP.rglob("*.py"):
        # Der DNS-Provider-Katalog (gemeinsamer Baustein) beschreibt die
        # Oberflächen der PROVIDER („API Keys“ → „Create New Key“ bei IONOS),
        # nicht die des Gateways.
        if "dns_provider" in p.parts:
            continue
        for name in _VERWEIS.findall(p.read_text("utf-8")):
            aus.setdefault(name, []).append(p.relative_to(APP).as_posix())
    return aus


def _beschriftungen() -> str:
    # Eine laufende Schrittnummer vor der Überschrift gehört nicht zu ihrem Namen.
    return "\n".join(p.read_text("utf-8") for p in VORLAGEN.rglob("*.html")).replace("{{ nummer() }}", "")


def test_es_gibt_verweise():
    assert "Erneut anmelden" in _verweise(), "Muster greift nicht — Test wäre still grün"


def test_jeder_verweis_hat_ein_bedienelement():
    html = _beschriftungen()
    fehlt = {name: orte for name, orte in _verweise().items()
             # `>Text<` im HTML, `'Text</a>` in einem Skript-Baustein oder `%}Text{%` in einer Bedingung
             if not re.search(r"(?:[>']|%\})\s*(?:↩\s*)?" + re.escape(name) + r"(?!\w)", html)}
    assert not fehlt, f"Weg genannt, aber kein Knopf/Link mit dieser Beschriftung: {fehlt}"


def test_schritt5_knopf_heisst_wie_die_anleitung():
    html = (VORLAGEN / "setup.html").read_text("utf-8")
    assert 'onclick="rerunAzureSetup()">Erneut anmelden</button>' in html
