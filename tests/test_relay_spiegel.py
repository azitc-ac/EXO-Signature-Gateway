"""Gespiegelte Dateien Gateway ↔ EXO SMTP Relay — wenn das Relay daneben liegt.

Die Liste, WAS gespiegelt ist, führt das Relay (tools/driftcheck.py dort);
das Gateway liest sie von da. Liegt kein Relay-Klon neben dem Gateway, wird
übersprungen — in der CI checkt der Workflow ihn aus.
"""
import subprocess
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "tools"))

import driftcheck  # noqa: E402


def test_relay_spiegelung():
    if not (driftcheck.RELAY / "tools" / "driftcheck.py").is_file():
        pytest.skip("kein Relay-Klon neben dem Gateway")
    r = subprocess.run([sys.executable, str(WURZEL / "tools" / "driftcheck.py"),
                        "--gateway-only", "--relay", str(driftcheck.RELAY)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "identisch mit dem Relay" in r.stdout


def test_ohne_relay_nur_hinweis(tmp_path):
    """Fehlt der Baum, ist das kein Fehler — sonst wäre jeder Lauf ohne den
    zweiten Klon rot, und die Prüfung würde abgeschaltet statt gepflegt."""
    rep = driftcheck.Report()
    driftcheck.check_relay_mirrored(rep, tmp_path / "gibts-nicht")
    assert not rep.problems
    assert any("uebersprungen" in n for n in rep.notes)


def test_abweichung_wird_gemeldet(tmp_path):
    relay = tmp_path / "exo-smtp-relay"
    (relay / "tools").mkdir(parents=True)
    (relay / "tools" / "driftcheck.py").write_text(
        'MIRRORED = [("app/smtp_relay.py", "Regeln")]\n', encoding="utf-8")
    (relay / "app").mkdir()
    (relay / "app" / "smtp_relay.py").write_text("# andere Fassung\n", encoding="utf-8")
    rep = driftcheck.Report()
    driftcheck.check_relay_mirrored(rep, relay)
    assert len(rep.problems) == 1
    assert "weicht vom Relay ab" in rep.problems[0]


def _git(ort, *args):
    subprocess.run(["git", "-C", str(ort), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                   check=True, capture_output=True)


def test_verglichen_wird_origin_main_nicht_der_arbeitsbaum(tmp_path):
    """Der Relay-Arbeitsbaum kann auf einem lokalen Zweig mit nicht veröffentlichter Arbeit stehen.
    Verglichen wird, was `origin/main` veröffentlicht hat."""
    relay = tmp_path / "relay"
    (relay / "tools").mkdir(parents=True)
    (relay / "tools" / "driftcheck.py").write_text('MIRRORED = [("x.txt", "Test")]\n', encoding="utf-8")
    (relay / "x.txt").write_text("veroeffentlicht\n", encoding="utf-8")
    _git(relay, "init", "-q", "-b", "main")
    _git(relay, "add", "-A")
    _git(relay, "commit", "-q", "-m", "a")
    _git(relay, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(relay, "checkout", "-q", "-b", "nach-stable")
    (relay / "x.txt").write_text("lokal, nicht gepusht\n", encoding="utf-8")
    _git(relay, "commit", "-q", "-am", "lokal")
    with driftcheck.relay_stand(relay) as (baum, herkunft):
        assert herkunft.startswith("origin/main")
        assert (baum / "x.txt").read_text(encoding="utf-8") == "veroeffentlicht\n"
    assert (relay / "x.txt").read_text(encoding="utf-8") == "lokal, nicht gepusht\n", "Arbeitsbaum unberührt"


def test_ohne_git_klon_gilt_der_baum_wie_er_ist(tmp_path):
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    with driftcheck.relay_stand(tmp_path) as (baum, herkunft):
        assert baum == tmp_path and "Arbeitsbaum" in herkunft
