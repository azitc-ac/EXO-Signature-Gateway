"""Texte, die dem Anwender zusagen, das Gateway füge die Signatur „beim Versand“ an,
müssen vom Stand der Baustein-Quelle abhängen (`policies.gateway_baut`): Ist das
Gateway dafür nicht zuständig, wäre die Zusage falsch."""
import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app" / "webui"
ZUSAGE = re.compile(r"(?=.*Gateway)(?=.*beim Versand)|beim Senden.*(darunter|von selbst)", re.I)
BEDINGUNG = re.compile(r"gateway_signiert|d\.gateway\b|von-selbst|von_selbst")
# Beschreibung der Einstellung selbst („Das Gateway fügt die Signatur beim Versand an“ als
# Beschriftung der Wahl) — dort steht kein Zustand, sondern die Option.
OPTION = re.compile(r"^\s*(Das Gateway fügt (die|den) (interne )?\w+ beim Versand an\s*$|.*das <b>Gateway</b> fügt sie beim Versand an|.*<li><strong>Gateway:</strong> fügt sie erst beim Versand an|.*Das Gateway kennt sie beim Versand genau|\s*Hat jemand .* fügt das Gateway (sie|ihn) beim Versand wieder ein\s*$)")


def _dateien():
    yield from (APP / "templates").glob("*.html")
    yield from (APP / "static").glob("*.js")


def _treffer():
    for pfad in _dateien():
        zeilen = pfad.read_text(encoding="utf-8").splitlines()
        for i, z in enumerate(zeilen):
            if z.lstrip().startswith(("//", "*", "/*")) or not ZUSAGE.search(z) or OPTION.match(z):
                continue
            yield pfad.name, i + 1, "\n".join(zeilen[max(0, i - 4): i + 4])


def test_zusagen_haengen_am_stand_der_baustein_quelle():
    ohne = [(n, i) for n, i, kontext in _treffer() if not BEDINGUNG.search(kontext)]
    assert not ohne, f"Zusage ohne Bedingung auf gateway_baut: {ohne}"


def test_suche_findet_die_bekannten_stellen():
    """Gegenprobe der Suche selbst: ohne diese Treffer prüfte der Test nichts."""
    namen = {n for n, _, _ in _treffer()}
    assert {"addin_compose.html", "template_editor.html", "setup.html", "verfassen_ereignis.js"} <= namen
