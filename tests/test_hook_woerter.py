"""commit-msg-Hook: Begriffe der Wortliste gelten nur als ganzes Wort.

Kurze Namen stecken in gewöhnlichen Wörtern (z. B. „zorkig“); die Teilzeichenfolgen-
Liste kann sie darum nicht tragen. Die zweite Liste prüft mit grep -w. Die Liste
der Teilzeichenfolgen bleibt unverändert wirksam.
"""
import os
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "tools" / "hooks" / "commit-msg"


def _lauf(tmp_path, inhalt, nachricht="Ordentliche Nachricht", teil="", woerter="zork\n"):
    repo = tmp_path / "r"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "datei.txt").write_text(inhalt, encoding="utf-8")
    subprocess.run(["git", "add", "datei.txt"], cwd=repo, check=True)
    (tmp_path / "vertraulich.txt").write_text(teil, encoding="utf-8")
    (tmp_path / "vertraulich_woerter.txt").write_text(woerter, encoding="utf-8")
    msg = tmp_path / "msg"
    msg.write_text(nachricht + "\n", encoding="utf-8")
    env = {**os.environ, "EXO_VERTRAULICH": str(tmp_path / "vertraulich.txt")}
    env.pop("EXO_VERTRAULICH_WOERTER", None)
    return subprocess.run(["bash", str(HOOK), str(msg)], cwd=repo, env=env,
                          capture_output=True, text=True).returncode


@pytest.mark.parametrize("text,soll", [
    ("eine zorkig läuft\n", 0),        # Teil eines Wortes: kein Treffer
    ("Zorkig und Zorks\n", 0),
    ("Kunde ZORK meldet sich\n", 1),         # ganzes Wort, Großschreibung egal
    ("zork, bitte\n", 1),
    ("Firma (zork)\n", 1),
])
def test_wort_im_inhalt(tmp_path, text, soll):
    assert _lauf(tmp_path, text) == soll


@pytest.mark.parametrize("nachricht,soll", [
    ("zorkig sauber", 0),
    ("Kunde ZORK genannt", 1),
])
def test_wort_in_nachricht(tmp_path, nachricht, soll):
    assert _lauf(tmp_path, "harmlos\n", nachricht=nachricht) == soll


def test_teilzeichenfolgenliste_bleibt_wirksam(tmp_path):
    assert _lauf(tmp_path, "Musterfirmagruppe\n", teil="musterfirma\n") == 1
    (tmp_path / "b").mkdir()
    assert _lauf(tmp_path / "b", "harmlos\n", teil="musterfirma\n") == 0


def test_nur_wortliste_ohne_teilliste(tmp_path):
    assert _lauf(tmp_path, "Kunde zork\n", teil="") == 1
