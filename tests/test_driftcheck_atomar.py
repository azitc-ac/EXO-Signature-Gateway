"""driftcheck „chmod vor replace“ prüft die REIHENFOLGE im Syntaxbaum, nicht einen Zeichenabstand.

Die Prüfung muss auch den Fall tragen, dass die Temp-Datei als Parameter in eine Hilfsfunktion geht
(secure_io._ersetzen): dann zählt das chmod beim Aufrufer, vor dem Aufruf."""
import importlib.util
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "driftcheck", Path(__file__).resolve().parent.parent / "tools" / "driftcheck.py")
drift = importlib.util.module_from_spec(_SPEC)
sys.modules["driftcheck"] = drift
_SPEC.loader.exec_module(drift)


def _pruefen(tmp_path, quelle):
    (tmp_path / "app").mkdir(exist_ok=True)
    (tmp_path / "app" / "m.py").write_text(quelle, encoding="utf-8")
    rep = drift.Report()
    drift.check_atomic_writes(rep, [("T", tmp_path)])
    return rep.problems


GUT = "def f(p):\n    tmp = p\n    tmp.chmod(0o600)\n    tmp.replace(p)\n"


def test_chmod_vor_replace_ist_in_ordnung(tmp_path):
    assert _pruefen(tmp_path, GUT) == []


def test_chmod_hinter_replace_ist_rot(tmp_path):
    assert _pruefen(tmp_path, "def f(p):\n    tmp = p\n    tmp.replace(p)\n    tmp.chmod(0o600)\n")


def test_ohne_chmod_ist_rot(tmp_path):
    assert _pruefen(tmp_path, "def f(p):\n    tmp = p\n    tmp.replace(p)\n")


def test_langer_abstand_ist_kein_kriterium(tmp_path):
    """Früher zählte ein Fenster von 800 Zeichen: ein weit entferntes chmod galt nicht."""
    fueller = "".join(f"    x{i} = {i}  # " + "-" * 60 + "\n" for i in range(30))
    assert _pruefen(tmp_path, "def f(p):\n    tmp = p\n    tmp.chmod(0o600)\n" + fueller + "    tmp.replace(p)\n") == []


PARAM = ("def _ersetzen(tmp, p):\n    tmp.replace(p)\n\n\n"
         "def schreiben(p):\n    tmp = p\n{vor}    _ersetzen(tmp, p)\n{nach}")


def test_parameter_chmod_beim_aufrufer_vor_dem_aufruf_ist_in_ordnung(tmp_path):
    assert _pruefen(tmp_path, PARAM.format(vor="    tmp.chmod(0o600)\n", nach="")) == []


def test_parameter_ohne_chmod_beim_aufrufer_ist_rot(tmp_path):
    assert _pruefen(tmp_path, PARAM.format(vor="", nach=""))


def test_parameter_chmod_erst_nach_dem_aufruf_ist_rot(tmp_path):
    assert _pruefen(tmp_path, PARAM.format(vor="", nach="    tmp.chmod(0o600)\n"))


def test_parameter_ohne_aufrufer_ist_rot(tmp_path):
    assert _pruefen(tmp_path, "def _ersetzen(tmp, p):\n    tmp.replace(p)\n")


def test_die_wichtigste_stelle_wird_geprueft(tmp_path):
    """secure_io selbst: chmod hinter das Ersetzen verschoben → rot (Gegenprobe der Anwendung)."""
    quelle = (Path(drift.GATEWAY) / "app" / "secure_io.py").read_text(encoding="utf-8")
    zeile = "        tmp.chmod(mode)                          # ZWINGEND vor replace()\n"
    assert quelle.count(zeile) == 1
    assert _pruefen(tmp_path, quelle) == []
    kaputt = quelle.replace(zeile, "")
    kaputt = kaputt.replace("            _ersetzen(tmp, path)\n",
                            "            _ersetzen(tmp, path)\n        tmp.chmod(mode)\n")
    assert kaputt != quelle and _pruefen(tmp_path, kaputt), "chmod nach dem Ersetzen muss rot sein"
