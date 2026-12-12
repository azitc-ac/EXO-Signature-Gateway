"""Die Frist der Add-in-Verteilung steht an EINER Stelle (addin_verteilung.STUNDEN).

Microsoft nennt für das Erscheinen eines im Admin Center bereitgestellten
Add-ins 24 bis 72 Stunden; Texte und Prüfungen sollen dieselbe Zahl nennen
wie die Konstante, nicht eine eigene Ziffer.
"""
import ast
import re
from pathlib import Path

import addin_verteilung as av

APP = Path(__file__).resolve().parent.parent / "app"
DATEIEN = ["addin_verteilung.py", "health_check.py", "abnahme.py", "webui/routen/addin.py",
           "webui/routen/setup.py", "setup_schritte.py"]
# „24 bis 72 Stunden“ ist die Angabe von Microsoft selbst und darf wörtlich stehen.
FRIST = re.compile(r"(?<!bis )(?<!–)\b72\s*(Stunden|h)\b")




def test_kein_text_nennt_die_frist_als_feste_zahl():
    gefunden = []
    for d in DATEIEN:
        pfad = APP / d
        baum = ast.parse(pfad.read_text(encoding="utf-8"))
        docstrings = {id(n.body[0].value) for n in ast.walk(baum)
                      if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                      and n.body and isinstance(n.body[0], ast.Expr)
                      and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(baum):
            if (isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings
                    and FRIST.search(n.value)):
                gefunden.append(f"{d}:{n.lineno}")
    assert not gefunden, "Feste Frist im Text — addin_verteilung.STUNDEN nutzen: " + ", ".join(gefunden)


def test_vorlage_nennt_die_frist_nicht_fest():
    html = (APP / "webui/templates/setup.html").read_text(encoding="utf-8")
    assert not FRIST.search(html)
    assert "{{ verteil_stunden }} Stunden" in html


def test_texte_nennen_die_zahl_der_konstante():
    stand = {"zustand": av.BEREIT_VERTEILUNG, "seit": ""}
    assert f"{av.STUNDEN} Stunden" in av.bereitstellung_text(stand)[1]
    assert f"{av.STUNDEN} Stunden" in av.bereitstellung_text({"zustand": av.BEREIT_FERTIG})[1]
    assert f"{av.STUNDEN} Stunden" in av.ZUWEISUNG_WEG and f"{av.STUNDEN} Stunden" in av.AKTUALISIEREN_WEG
    assert av.FENSTER.total_seconds() == av.STUNDEN * 3600


def test_texte_folgen_einer_geaenderten_konstante(monkeypatch):
    monkeypatch.setattr(av, "STUNDEN", 48)
    assert "48 Stunden" in av.bereitstellung_text({"zustand": av.BEREIT_FERTIG})[1]


def test_aktualisieren_weg_nennt_den_abschnitt_des_jeweiligen_add_ins():
    assert "Verfassen-Add-in" in av.aktualisieren_weg("verfassen")
    assert "Outlook Add-in → Knopf" in av.aktualisieren_weg("knopf")
    senden = av.aktualisieren_weg("senden")
    assert "S/MIME-Optionen" in senden and "Verfassen-Add-in" not in senden
