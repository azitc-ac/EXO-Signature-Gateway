"""Update-Dienst auf dem Host: Eine Fassung, die nicht gesund startet, wird zurückgenommen.

Das echte update-watcher.sh läuft in einem echten git-Ordner; nur docker ist nachgebaut.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

# Zustand in $LAGE: container (Abbild des laufenden Containers), tag (Abbild unter :latest). Ein Abbild heißt wie seine Fassung.
DOCKER = r"""#!/bin/bash
echo "$*" >> "$LAGE/aufrufe"
case "$*" in
  "compose version") exit 0 ;;
  "compose ps -q signature-gateway") [ ! -s "$LAGE/container" ] || echo cid ;;
  "compose ps -q mta") echo mta ;;
  "inspect -f {{.Image}} cid") cat "$LAGE/container" ;;
  "inspect -f {{.Image}} mta") echo mta-alt ;;
  "inspect -f {{if"*) grep -qx "$(cat "$LAGE/container")" "$LAGE/krank" && echo unhealthy || echo healthy ;;
  "exec cid cat /app/VERSION") cat "$LAGE/container" ;;
  "tag mta-alt "*) ;;
  "tag "*) echo "$2" > "$LAGE/tag" ;;
  "compose up -d --build"*)
    if [ -e "$LAGE/bau_scheitert" ]; then echo "failed to solve"; exit 1; fi
    cat VERSION > "$LAGE/tag"; cp "$LAGE/tag" "$LAGE/container" ;;
  "compose up -d --no-build"*) cp "$LAGE/tag" "$LAGE/container" ;;
  "compose logs"*) echo "Traceback: kaputt" ;;
esac
"""


@pytest.fixture
def host(tmp_path):
    """Installation auf 1.0.0, auf dem Server liegt 1.1.0."""
    server, ordner, lage, bin_ = (tmp_path / n for n in ("server", "gateway", "lage", "bin"))
    for d in (server, lage, bin_):
        d.mkdir()
    umgebung = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@example.invalid", "HOME": str(tmp_path), "PATH": f"{bin_}:{os.environ['PATH']}",
                "LAGE": str(lage), "EINMAL": "1", "HEALTH_FRIST_S": "0", "HEALTH_TAKT_S": "0"}

    def git(*a, in_=server):
        return subprocess.run(["git", "-C", str(in_), *a], env=umgebung, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "beta")
    for n in ("update-watcher.sh", "stand-auschecken.sh"):
        shutil.copy(REPO / n, server / n)
    (server / ".gitignore").write_text("data/\n")
    (server / "VERSION").write_text("1.0.0\n")
    git("add", "-A"), git("commit", "-qm", "alt")
    subprocess.run(["git", "clone", "-q", str(server), str(ordner)], env=umgebung, check=True, capture_output=True)
    (server / "VERSION").write_text("1.1.0\n")
    git("commit", "-qam", "neu")
    (ordner / "data").mkdir()
    (lage / "container").write_text("1.0.0\n")
    (lage / "tag").write_text("1.0.0\n")
    (lage / "krank").write_text("")
    (bin_ / "docker").write_text(DOCKER)
    (bin_ / "docker").chmod(0o755)

    class Host:
        pass
    h = Host()
    h.lage, h.ordner, h.server = lage, ordner, server
    h.lies = lambda n: (lage / n).read_text().strip()
    h.baum = lambda: ((ordner / "VERSION").read_text().strip(), git("rev-parse", "HEAD", in_=ordner))
    h.vorher = h.baum()

    def update(kanal="main", **mehr):
        (ordner / "data" / ".update-trigger").write_text(json.dumps({"channel": kanal, **mehr}))
        r = subprocess.run(["bash", str(ordner / "update-watcher.sh")], env=umgebung, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        assert not (ordner / "data" / ".update-trigger").exists()
        return json.loads((ordner / "data" / ".update-status").read_text())
    h.update = update
    return h


def test_gesundes_update_bleibt(host):
    d = host.update()
    assert (d["state"], d["version_before"], d["version_after"]) == ("success", "1.0.0", "1.1.0")
    assert host.lies("container") == "1.1.0" and host.baum()[0] == "1.1.0"
    assert "image prune -f" in host.lies("aufrufe")


def test_kranke_fassung_wird_zurueckgenommen(host):
    (host.lage / "krank").write_text("1.1.0\n")
    d = host.update()
    assert d["state"] == "error" and d["rolled_back"] is True and d["version_after"] == "1.0.0" and d["target_version"] == "1.1.0"
    assert d["log"].startswith("v1.1.0 ist nach dem Update nicht gesund gestartet. Das Gateway läuft wieder mit v1.0.0.")
    assert "Traceback: kaputt" in d["log"], "ohne die letzten Zeilen ist die Ursache verloren: Der Container ist ersetzt"
    assert host.lies("container") == "1.0.0" and host.baum() == host.vorher
    assert "image prune" not in host.lies("aufrufe"), "das vorige Abbild darf nicht aufgeräumt werden"


def test_gescheiterter_bau_laesst_ordner_und_container_zusammenpassen(host):
    (host.lage / "bau_scheitert").touch()
    d = host.update()
    assert d["state"] == "error" and d["rolled_back"] is True and "failed to solve" in d["log"]
    assert host.lies("container") == "1.0.0" and host.baum() == host.vorher


def test_kranke_installation_laesst_sich_per_update_reparieren(host):
    (host.lage / "krank").write_text("1.0.0\n")
    assert host.update()["state"] == "success" and host.lies("container") == "1.1.0"


def test_vorher_schon_krank_wird_nicht_zurueckgenommen(host):
    (host.lage / "krank").write_text("1.0.0\n1.1.0\n")
    d = host.update()
    assert d["state"] == "error" and d["rolled_back"] is False and "Schon vorher" in d["log"]
    assert host.lies("container") == "1.1.0" and host.baum()[0] == "1.1.0"


def test_nicht_erreichbarer_server_aendert_nichts(host):
    host.server.rename(host.server.with_name("weg"))
    d = host.update()
    assert d["state"] == "error" and d["rolled_back"] is False and "Es wurde nichts geändert." in d["log"]
    assert host.lies("container") == "1.0.0" and "compose up" not in host.lies("aufrufe")


def test_auch_die_alte_fassung_krank_nennt_den_naechsten_schritt(host):
    """Nach der Rücknahme kommt auch die alte Fassung nicht hoch (etwa: Datenträger voll)."""
    (host.lage / "krank").write_text("1.1.0\n")
    docker = host.ordner.parent / "bin" / "docker"
    docker.write_text(DOCKER.replace('"compose up -d --no-build"*) ', '"compose up -d --no-build"*) echo 1.0.0 >> "$LAGE/krank"; '))
    d = host.update()
    assert d["state"] == "error" and "docker compose logs signature-gateway" in d["log"]


def test_unlesbarer_auftrag(host):
    (host.ordner / "data" / ".update-trigger").write_text("{")
    d = host.update("main; rm -rf /")
    assert d["state"] == "error" and "nicht lesbar" in d["log"] and host.baum() == host.vorher


def test_gesunder_container_mit_alter_fassung_ist_kein_erfolg(host):
    """`up -d` lief durch, der Container wurde aber nicht ersetzt."""
    docker = host.ordner.parent / "bin" / "docker"
    docker.write_text(DOCKER.replace('cat VERSION > "$LAGE/tag"; cp "$LAGE/tag" "$LAGE/container" ;;', ":;;"))
    d = host.update()
    assert d["state"] == "error" and d["version_after"] == "1.0.0" and host.baum() == host.vorher


@pytest.mark.parametrize("selbst, fassung, bau", [(False, "1.1.0", "--no-build"), (True, "1.2.0", "--build")])
def test_immer_selbst_bauen_im_ganzen_ablauf(host, selbst, fassung, bau):
    """Geprüft und als fertiges Abbild vorhanden ist 1.1.0, auf beta liegt schon 1.2.0."""
    def git(*a):
        return subprocess.run(["git", "-C", str(host.server), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], check=True,
                              capture_output=True, text=True).stdout.strip()
    geprueft = git("rev-parse", "HEAD")
    holen = (f'#!/bin/bash\n[ "$1" != stand ] || {{ echo "1.1.0 {geprueft}"; exit 0; }}\n'
             'echo "$1" > "$LAGE/tag"; echo "Fertiges Abbild v$1 von ghcr.io verwendet (x)"\n')
    (host.server / "VERSION").write_text("1.2.0\n")
    git("commit", "-qam", "neuer")
    (host.ordner / "tools").mkdir()
    (host.ordner / "tools" / "abbild_holen.sh").write_text(holen)
    (host.ordner / "tools" / "abbild_holen.sh").chmod(0o755)
    d = host.update(target_version=fassung, **({"selbst_bauen": True} if selbst else {}))
    assert d["state"] == "success" and d["version_after"] == fassung == host.lies("container"), d["log"]
    hoch = [z for z in host.lies("aufrufe").splitlines() if z.startswith("compose up")]
    assert len(hoch) == 1 and bau in hoch[0].split()
