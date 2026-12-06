"""tools/testauswahl.py: Die Prüfungen, die keinen Dateinamen nennen, sind immer dabei."""
import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("testauswahl", REPO / "tools" / "testauswahl.py")
testauswahl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(testauswahl)


def test_routenaenderung_nimmt_routentabelle_und_register_mit():
    """Neuer Endpunkt in einer Routendatei: Die Momentaufnahme aller Routen und das
    Einstellungsregister nennen die Datei nicht — sie müssen trotzdem laufen."""
    t = testauswahl.auswahl(["app/webui/routen/mail_routing.py"])
    assert "tests/test_routes.py" in t
    assert "tests/test_einstellungen_register.py" in t
    assert "tests/test_mail_routing_seite.py" in t, "nennt das Modul mail_routing"


def test_neuer_einstellungsschluessel_nimmt_register_mit():
    t = testauswahl.auswahl(["app/settings_store.py"])
    assert "tests/test_einstellungen_register.py" in t


def test_auch_reine_doku_laesst_die_ganzheitspruefungen_laufen():
    t = testauswahl.auswahl(["docs/azure-dns.md"])
    assert {"tests/test_einstellungen_register.py", "tests/test_routes.py",
            "tests/test_auslieferung.py"} <= set(t)


def test_vorlagenaenderung_nimmt_durchlaufende_tests_mit():
    """Tests, die alle Vorlagen per glob prüfen, nennen keinen Dateinamen."""
    t = testauswahl.auswahl(["app/webui/templates/settings_routing.html"])
    assert "tests/test_knopf_linie.py" in t


def test_modulname_genuegt():
    """`import dkim_signatur` nennt weder Pfad noch .py — der Modulname trifft."""
    t = testauswahl.auswahl(["app/dkim_signatur.py"])
    assert "tests/test_direktversand.py" in t


def test_nur_vorhandene_dateien():
    t = testauswahl.auswahl(["tests/test_gibt_es_nicht.py", "app/dkim_signatur.py"])
    assert "tests/test_gibt_es_nicht.py" not in t
    assert all((REPO / x).exists() for x in t)
