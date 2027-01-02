"""Gemeinsame Umgebung für Tests des echten update-watcher.sh: ein git-Ordner als Quelle, ein Klon als Installation,
docker nachgebaut (Aufrufe in $LAGE). Als Fixture `host` importieren."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_update_daten_trennung import DOCKER  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
WERKZEUGE = ("daten_trennung.py", "vor_update_sicherung.py", "vor_update_zuordnung.txt", "os_update.sh")


@pytest.fixture
def host(tmp_path):
    server, lage, bin_ = (tmp_path / n for n in ("server", "lage", "bin"))
    ordner = tmp_path / "exo-gateway"
    for d in (server, lage, bin_):
        d.mkdir()
    umgebung = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@example.invalid", "HOME": str(tmp_path), "PATH": f"{bin_}:{os.environ['PATH']}",
                "LAGE": str(lage), "EINMAL": "1", "HEALTH_FRIST_S": "0", "HEALTH_TAKT_S": "0", "SELBST_BAUEN": "ja"}

    def git(*a, in_=server):
        return subprocess.run(["git", "-C", str(in_), *a], env=umgebung, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "beta")
    for n in ("update-watcher.sh", "stand-auschecken.sh"):
        shutil.copy(REPO / n, server / n)
    (server / "tools").mkdir()
    for n in WERKZEUGE:                                   # was der Update-Dienst aus tools/ mitnimmt, soweit vorhanden
        if (REPO / "tools" / n).exists():
            shutil.copy(REPO / "tools" / n, server / "tools" / n)
    shutil.copy(REPO / ".gitignore", server / ".gitignore")
    (server / "templates").mkdir()
    (server / "templates" / ".gitkeep").write_text("")
    (server / "VERSION").write_text("1.0.0\n")
    git("add", "-A"), git("add", "-f", "templates/.gitkeep"), git("commit", "-qm", "1.0.0")
    subprocess.run(["git", "clone", "-q", str(server), str(ordner)], env=umgebung, check=True, capture_output=True)
    (server / "VERSION").write_text("1.1.0\n")
    git("commit", "-qam", "1.1.0")
    (ordner / "data").mkdir()
    (ordner / "data" / "settings.json").write_text('{"SIGNATUR_AN": true}')
    (ordner / "certs").mkdir()
    (ordner / "templates" / "vorlage.html").write_text("<p>Max Mustermann</p>")
    (lage / "container").write_text("1.0.0\n")
    (lage / "tag").write_text("1.0.0\n")
    (bin_ / "docker").write_text(DOCKER)
    (bin_ / "docker").chmod(0o755)

    class Host:
        pass
    h = Host()
    h.ordner, h.lage, h.ablage = ordner, lage, tmp_path / "exo-gateway-sicherung"
    h.umgebung, h.bin = umgebung, bin_
    h.alt = git("rev-parse", "HEAD~1")

    def lauf(auftrag=None):
        if auftrag:
            (ordner / "data" / ".update-trigger").write_text(json.dumps(auftrag))
        r = subprocess.run(["bash", str(ordner / "update-watcher.sh")], env=umgebung, capture_output=True, text=True,
                           timeout=120, start_new_session=True)
        assert r.returncode == 0, r.stderr
        return r
    h.lauf = lauf
    h.aufrufe = lambda: (lage / "aufrufe").read_text().splitlines() if (lage / "aufrufe").exists() else []
    h.status = lambda: json.loads((ordner / "data" / ".update-status").read_text())
    return h
