"""Signierte docker-compose.yml je Release: Hash der Datei, Hashes aller früheren Fassungen, Signatur."""
from __future__ import annotations

import hashlib
import re
import subprocess

import pytest

from test_abbild import REPO, WF, _archiv, _schluessel, pytestmark  # noqa: F401

LISTE = REPO / "tools" / "compose-hashen.txt"


def _bekannt() -> list[str]:
    return [z.split()[0] for z in LISTE.read_text(encoding="utf-8").splitlines() if z and not z.startswith("#")]


def _hash(inhalt: bytes) -> str:
    return "sha256:" + hashlib.sha256(inhalt).hexdigest()


def test_jede_ausgelieferte_fassung_steht_in_der_liste():
    """Fehlt eine, hielte der Update-Dienst eine unveränderte Datei für angepasst."""
    bekannt = _bekannt()
    assert len(bekannt) == len(set(bekannt)) and all(re.fullmatch(r"sha256:[0-9a-f]{64}", h) for h in bekannt)
    assert _hash((REPO / "docker-compose.yml").read_bytes()) in bekannt, \
        "docker-compose.yml geändert: neuen Hash samt Fassung in tools/compose-hashen.txt ergänzen"
    commits = subprocess.run(["git", "log", "--format=%H", "--", "docker-compose.yml"], cwd=REPO, capture_output=True, text=True)
    for c in commits.stdout.split():                          # flacher Klon: was da ist
        inhalt = subprocess.run(["git", "show", f"{c}:docker-compose.yml"], cwd=REPO, capture_output=True)
        assert inhalt.returncode or _hash(inhalt.stdout) in bekannt, c


@pytest.fixture
def release(tmp_path):
    priv, pub = _schluessel(tmp_path)
    d = tmp_path / "dist"
    p = _archiv("compose", str(d), "1.2.0")
    assert p.returncode == 0, p.stderr
    p = _archiv("signieren-compose", str(d), env={"RELEASE_SIGNING_KEY": priv})
    assert p.returncode == 0, p.stderr
    return d, lambda version="1.2.0": _archiv("pruefen-compose", str(d), str(pub), version)


def test_datei_und_signatur_passen(release):
    d, pruefen = release
    assert pruefen().returncode == 0, pruefen().stderr
    zeilen = (d / "COMPOSE-DIGEST").read_text().splitlines()
    assert zeilen[:2] == ["version 1.2.0", "compose " + _hash((REPO / "docker-compose.yml").read_bytes())]
    assert [z.removeprefix("bekannt ") for z in zeilen[2:]] == _bekannt()


@pytest.mark.parametrize("datei, zusatz", [("docker-compose.yml", "# x\n"), ("COMPOSE-DIGEST", "bekannt sha256:" + "0" * 64 + "\n")])
def test_veraenderte_dateien_werden_abgelehnt(release, datei, zusatz):
    d, pruefen = release
    with open(d / datei, "a") as f:
        f.write(zusatz)
    assert pruefen().returncode != 0


def test_falsche_fassung_und_fehlender_schluessel(release, tmp_path):
    _, pruefen = release
    assert pruefen("1.3.0").returncode != 0
    assert _archiv("compose", str(tmp_path / "ohne"), "1.2.0").returncode == 0
    assert _archiv("signieren-compose", str(tmp_path / "ohne")).returncode != 0
    assert not (tmp_path / "ohne" / "COMPOSE-DIGEST.sig").exists()


def test_workflow_haengt_die_dateien_an():
    w = WF.read_text(encoding="utf-8")
    anhaengen = w[w.index("gh release upload"):].splitlines()[0]
    assert all(f"dist-bilder/{n}" in anhaengen for n in ("docker-compose.yml", "COMPOSE-DIGEST", "COMPOSE-DIGEST.sig"))
    assert w.index("compose dist-bilder") < w.index("signieren-compose") < w.index("pruefen-compose") < w.index("gh release upload")
