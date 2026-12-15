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
