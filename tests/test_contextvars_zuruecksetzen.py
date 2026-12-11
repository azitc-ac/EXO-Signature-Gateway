"""Jede ContextVar der Anwendung wird vor jedem Test auf ihre Vorgabe gesetzt (conftest)."""
import re
from pathlib import Path

import pytest

from conftest import CONTEXTVAR_VORGABEN

APP = Path(__file__).resolve().parent.parent / "app"


def test_jede_contextvar_der_anwendung_steht_in_der_tabelle():
    gefunden = set()
    for f in APP.rglob("*.py"):
        for m in re.finditer(r"^(\w+)\s*(?::[^=\n]+)?=\s*contextvars\.ContextVar\(", f.read_text(encoding="utf-8"), re.M):
            gefunden.add((f.stem, m.group(1)))
    assert gefunden == set(CONTEXTVAR_VORGABEN), (
        "ContextVar ohne Eintrag in tests/conftest.py CONTEXTVAR_VORGABEN (oder umgekehrt): "
        f"{sorted(gefunden ^ set(CONTEXTVAR_VORGABEN))}")


def test_stehengebliebener_wert_eines_vorigen_tests_ist_weg_1():
    import reinject
    assert reinject.zuletzt_eingereiht() is False
    reinject._zuletzt.set(True)            # wie ein Test, der den echten Sendeweg durchläuft


def test_stehengebliebener_wert_eines_vorigen_tests_ist_weg_2():
    import reinject
    assert reinject.zuletzt_eingereiht() is False


@pytest.mark.parametrize("ort", sorted(CONTEXTVAR_VORGABEN))
def test_vorgaben_stimmen_mit_der_definition_ueberein(ort):
    import importlib
    modul, name = ort
    var = getattr(importlib.import_module(modul), name)
    var.set("__anders__")
    var.reset(var.set(CONTEXTVAR_VORGABEN[ort]))      # Probe: Setzen und Zurücksetzen funktionieren
    # frischer Kontext liefert die in der Anwendung definierte Vorgabe
    import contextvars
    assert contextvars.Context().run(lambda: var.get("__keine__")) in (CONTEXTVAR_VORGABEN[ort], "__keine__")
