"""vorab_pruefen.sh: ein fehlendes Werkzeug bricht mit Exit 3 und „Werkzeug fehlt: X“ ab.

Es ist kein roter Schritt: „ROT“ würde einen Befund am Code behaupten, obwohl die Prüfung
nie gelaufen ist.
"""
import os, pathlib, stat, subprocess

SKRIPT = pathlib.Path(__file__).resolve().parent.parent / "tools/vorab_pruefen.sh"


def _lauf(tmp_path, py_inhalt, *args):
    py = tmp_path / "py"
    py.write_text(py_inhalt)
    py.chmod(py.stat().st_mode | stat.S_IEXEC)
    env = dict(os.environ, PY=str(py), TMPDIR=str(tmp_path))
    return subprocess.run(["sh", str(SKRIPT), *args], capture_output=True, text=True,
                          env=env, timeout=60)


def test_fehlendes_werkzeug_bricht_mit_exit_3_ab(tmp_path):
    r = _lauf(tmp_path, "#!/bin/sh\nexit 1\n", "--schnell")
    assert r.returncode == 3, r.stdout + r.stderr
    for name in ("pip_audit", "bandit", "ruff"):
        assert f"Werkzeug fehlt: {name}" in r.stdout
    assert "ROT" not in r.stdout and "Nichts geprüft" in r.stdout


def test_ohne_schnell_fehlt_auch_pytest(tmp_path):
    r = _lauf(tmp_path, "#!/bin/sh\nexit 1\n")
    assert r.returncode == 3 and "Werkzeug fehlt: pytest/xdist" in r.stdout


def test_vorhandene_werkzeuge_brechen_nicht_ab(tmp_path):
    """Gegenstück: sind die Module da (Attrappe antwortet auf -c mit 0), läuft die Prüfung weiter —
    hier scheitern die eigentlichen Schritte an der Attrappe als ROT (Exit 1), nicht als „fehlt“."""
    r = _lauf(tmp_path, "#!/bin/sh\n[ \"$1\" = \"-c\" ] && exit 0\nexit 1\n", "--schnell")
    assert "Werkzeug fehlt" not in r.stdout and r.returncode == 1
    assert "ROT" in r.stdout


def test_roter_testlauf_sichert_ausgabe_und_junit(tmp_path):
    """Ein Fehlschlag, der nur im vollen Lauf auftritt, braucht Ausgabe und JUnit-Datei zum Beheben:
    $LOG wird am Ende gelöscht, deshalb werden beide bei Rot gesichert."""
    shim = ("#!/bin/sh\n"
            "if [ \"$1\" = \"-m\" ] && [ \"$2\" = \"pytest\" ]; then\n"
            "  for a in \"$@\"; do case \"$a\" in --junitxml=*) echo '<x/>' > \"${a#--junitxml=}\";; esac; done\n"
            "  echo 'FAILED tests/test_x.py::test_y - boom'; echo '1 failed in 1s'; exit 1\n"
            "fi\nexit 0\n")
    sicher = tmp_path / "rot"
    py = tmp_path / "py"
    py.write_text(shim)
    py.chmod(py.stat().st_mode | stat.S_IEXEC)
    env = dict(os.environ, PY=str(py), TMPDIR=str(tmp_path), VORAB_ROT_DIR=str(sicher))
    r = subprocess.run(["sh", str(SKRIPT)], capture_output=True, text=True, env=env, timeout=170)
    assert r.returncode == 1 and "ROT    Tests" in r.stdout, r.stdout + r.stderr
    assert "Ausgabe des roten Laufs gesichert" in r.stdout
    (lauf,) = list(sicher.iterdir())
    assert "FAILED tests/test_x.py::test_y" in (lauf / "pytest.log").read_text()
    assert (lauf / "junit.xml").read_text().strip() == "<x/>"
