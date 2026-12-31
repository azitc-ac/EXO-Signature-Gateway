"""Update-Dienst und Trennung von Programm und Daten: Der echte update-watcher.sh zieht beim Start um, ein Update hält die
Verweise, und mit kaputtem Verweis startet er nichts. Echter git-Ordner, nur docker ist nachgebaut (Aufrufe in $LAGE)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

DOCKER = r"""#!/bin/bash
echo "$*" >> "$LAGE/aufrufe"
case "$*" in
  "compose version") exit 0 ;;
  "compose ps -q signature-gateway") [ ! -s "$LAGE/container" ] || echo cid ;;
  "compose ps -q mta") echo mta ;;
  "inspect -f {{.Image}} cid") cat "$LAGE/container" ;;
  "inspect -f {{.Image}} mta") echo mta-alt ;;
  "inspect -f {{if"*) [ -f "$LAGE/krank" ] && echo unhealthy || echo healthy ;;
  "exec cid cat /app/VERSION") cat "$LAGE/container" ;;
  "tag mta-alt "*) ;;
  "tag "*) echo "$2" > "$LAGE/tag" ;;
  "compose up -d --build"*) cat VERSION > "$LAGE/tag"; cp "$LAGE/tag" "$LAGE/container"; ls -la data/ > "$LAGE/data_beim_start" ;;
  "compose up -d --no-build"*) [ -s "$LAGE/tag" ] && cp "$LAGE/tag" "$LAGE/container"; ls -la data/ > "$LAGE/data_beim_start" ;;
  "compose stop")                                       # wie Docker: danach zeigt „compose ps -q“ nichts mehr
    : > "$LAGE/container"
    if [ -f "$LAGE/abbruch_nach_stop" ]; then rm -f "$LAGE/abbruch_nach_stop"; kill -9 -- "-$(ps -o pgid= -p $$ | tr -d ' ')"; fi ;;
esac
"""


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
    shutil.copy(REPO / "tools" / "daten_trennung.py", server / "tools" / "daten_trennung.py")
    shutil.copy(REPO / ".gitignore", server / ".gitignore")
    (server / "templates").mkdir()
    (server / "templates" / ".gitkeep").write_text("")
    (server / "VERSION").write_text("1.0.0\n")
    git("add", "-A"), git("add", "-f", "templates/.gitkeep"), git("commit", "-qm", "1.0.0")
    subprocess.run(["git", "clone", "-q", str(server), str(ordner)], env=umgebung, check=True, capture_output=True)
    (server / "VERSION").write_text("1.1.0\n")
    git("commit", "-qam", "1.1.0")
    (ordner / "data").mkdir()
    (ordner / "data" / "settings.json").write_text('{"a": 1}')
    (ordner / "certs").mkdir()
    (ordner / "certs" / "key.pem").write_text("KEY")
    (ordner / "templates" / "vorlage.html").write_text("<p>Max Mustermann</p>")
    (lage / "container").write_text("1.0.0\n")
    (lage / "tag").write_text("1.0.0\n")
    (bin_ / "docker").write_text(DOCKER)
    (bin_ / "docker").chmod(0o755)

    class Host:
        pass
    h = Host()
    h.ordner, h.lage, h.daten = ordner, lage, tmp_path / "exo-gateway-daten"
    h.git = lambda *a: git(*a, in_=ordner)

    def lauf(auftrag=None, abgebrochen=False):
        if auftrag:
            (ordner / "data" / ".update-trigger").write_text(json.dumps(auftrag))
        r = subprocess.run(["bash", str(ordner / "update-watcher.sh")], env=umgebung, capture_output=True, text=True,
                           timeout=60, start_new_session=True)     # eigene Prozessgruppe: das Abbrechen trifft nur ihn
        assert (r.returncode != 0) if abgebrochen else (r.returncode == 0), r.stderr
        return r
    h.lauf = lauf
    h.aufrufe = lambda: (lage / "aufrufe").read_text().splitlines() if (lage / "aufrufe").exists() else []
    return h


def _dateien(h):
    return {p: (h.ordner / p).read_text() for p in ("data/settings.json", "certs/key.pem", "templates/vorlage.html")}


def test_dienst_zieht_beim_start_um_und_startet_wieder(host):
    vorher = _dateien(host)
    host.lauf()
    for n in ("data", "certs", "templates"):
        assert (host.ordner / n).is_symlink(), n
    assert _dateien(host) == vorher
    assert (host.daten / "data" / "settings.json").read_text() == '{"a": 1}'
    status = json.loads((host.ordner / "data" / ".daten-trennung").read_text())
    assert status["zustand"] == "getrennt"
    a = host.aufrufe()
    assert "compose stop" in a and any(x.startswith("compose up -d --no-build") for x in a[a.index("compose stop"):])


def test_update_nach_dem_umzug_haelt_die_verweise(host):
    host.lauf()
    vorher = _dateien(host)
    host.lauf({"channel": "main"})
    st = json.loads((host.ordner / "data" / ".update-status").read_text())
    assert st["state"] == "success", st
    assert (host.ordner / "VERSION").read_text().strip() == "1.1.0"
    assert all((host.ordner / n).is_symlink() for n in ("data", "certs", "templates"))
    assert _dateien(host) == vorher
    assert "settings.json" in (host.lage / "data_beim_start").read_text()


def test_kaputter_verweis_kein_start_mit_leeren_daten(host):
    host.lauf()
    (host.ordner / "data" / ".update-trigger").write_text(json.dumps({"channel": "main"}))
    (host.ordner / "certs").unlink()
    (host.ordner / "certs").mkdir()
    (host.ordner / "certs" / "fremd.pem").write_text("?")               # Ordner mit Inhalt statt Verweis
    vor = len(host.aufrufe())
    host.lauf()
    st = json.loads((host.ordner / "data" / ".update-status").read_text())
    assert st["state"] == "error"
    assert "fremd" not in "".join(host.aufrufe()[vor:]) and (host.ordner / "certs" / "fremd.pem").exists()
    assert not any(x.startswith("compose up") for x in host.aufrufe()[vor:]), host.aufrufe()[vor:]
    assert (host.daten / "certs" / "key.pem").read_text() == "KEY"


def test_umzug_blockiert_gateway_laeuft_weiter(host, monkeypatch):
    """Ziel mit Fremdinhalt: nichts verschoben, nichts angehalten, Zustand blockiert für die Aufgabe."""
    (host.daten / "data").mkdir(parents=True)
    (host.daten / "data" / "anderes.json").write_text("{}")
    host.lauf()
    assert not (host.ordner / "data").is_symlink()
    assert json.loads((host.ordner / "data" / ".daten-trennung").read_text())["zustand"] == "blockiert"
    assert "compose stop" not in host.aufrufe(), "abgelehnter Umzug darf das laufende Gateway nicht anhalten"


def test_abbruch_mitten_im_umzug_startet_nichts(host):
    """Scheitert der Verweis nach dem Verschieben (hier: der Hilfsname ist belegt), fehlt certs im Programmordner. Dann
    darf der Dienst nicht starten — Docker legte certs sonst leer an. Der nächste Lauf setzt fort."""
    (host.ordner / ".certs.verweis-neu").mkdir()
    (host.ordner / ".certs.verweis-neu" / "x").write_text("belegt")
    host.lauf()
    assert not (host.ordner / "certs").exists() and (host.daten / "certs" / "key.pem").read_text() == "KEY"
    a = host.aufrufe()
    assert not any(x.startswith("compose up") for x in a[a.index("compose stop"):]), a
    assert json.loads((host.ordner / "data" / ".daten-trennung").read_text())["zustand"] == "blockiert"
    (host.ordner / ".certs.verweis-neu" / "x").unlink()
    (host.ordner / ".certs.verweis-neu").rmdir()
    host.lauf()
    assert all((host.ordner / n).is_symlink() for n in ("data", "certs", "templates"))
    assert (host.ordner / "certs" / "key.pem").read_text() == "KEY"


def test_abbruch_nach_stop_naechster_lauf_startet_wieder(host):
    """Der Dienst stirbt direkt nach „compose stop“. Der nächste Lauf sieht keinen laufenden Container mehr; ohne
    Merker zöge er um und ließe das Gateway aus (restart: unless-stopped holt es auch beim Neustart nicht zurück)."""
    (host.lage / "abbruch_nach_stop").write_text("")
    host.lauf(abgebrochen=True)
    assert not (host.lage / "container").read_text().strip(), "Gateway sollte nach dem Abbruch stehen"
    vor = len(host.aufrufe())
    host.lauf()
    assert any(x.startswith("compose up -d --no-build") for x in host.aufrufe()[vor:]), host.aufrufe()[vor:]
    assert (host.lage / "container").read_text().strip()
    assert all((host.ordner / n).is_symlink() for n in ("data", "certs", "templates"))
    assert not (host.ordner / ".git" / "daten_trennung.lief").exists()


def test_abbruch_nach_umzug_startet_auch_wenn_schon_getrennt(host):
    """Umzug fertig, aber der Dienst starb vor dem up: Der nächste Lauf sieht „getrennt“ und muss trotzdem starten."""
    host.lauf()
    (host.ordner / ".git" / "daten_trennung.lief").write_text("")
    (host.lage / "container").write_text("")
    vor = len(host.aufrufe())
    host.lauf()
    assert any(x.startswith("compose up -d --no-build") for x in host.aufrufe()[vor:])
    assert not (host.ordner / ".git" / "daten_trennung.lief").exists()


def test_start_nach_umzug_nicht_gesund_steht_im_status(host):
    """up läuft durch, aber das Gateway wird nicht gesund: drei Versuche, dann Satz im Status, Merker bleibt."""
    (host.lage / "krank").write_text("")
    r = host.lauf()
    st = json.loads((host.ordner / "data" / ".daten-trennung").read_text())
    assert st["zustand"] == "start_gescheitert", st
    assert "nicht gesund" in r.stderr
    assert sum(x.startswith("compose up -d --no-build") for x in host.aufrufe()) == 3
    assert (host.ordner / ".git" / "daten_trennung.lief").exists()


def test_blockierter_umzug_danach_laeuft_ein_update(host):
    """Fremdinhalt am Ziel → Umzug abgelehnt. Das folgende Update muss trotzdem gelingen (auch Sicherheitsupdates)."""
    (host.daten / "data").mkdir(parents=True)
    (host.daten / "data" / "anderes.json").write_text("{}")
    host.lauf()
    host.lauf({"channel": "main"})
    st = json.loads((host.ordner / "data" / ".update-status").read_text())
    assert st["state"] == "success", st
    assert (host.ordner / "VERSION").read_text().strip() == "1.1.0"
    assert (host.ordner / "data" / "settings.json").read_text() == '{"a": 1}'
