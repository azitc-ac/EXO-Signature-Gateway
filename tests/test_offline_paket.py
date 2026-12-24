"""Offline-Paket: bauen, signieren, einspielen. Echtes git, echtes openssl, echte Skripte; nachgebaut ist nur docker."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from test_update_ruecknahme import DOCKER

REPO = Path(__file__).resolve().parent.parent
GW, MTA = "sha256:" + "a" * 64, "sha256:" + "b" * 64
SKRIPTE = ("update-watcher.sh", "stand-auschecken.sh", "offline-einspielen.sh", "tools/offline_paket.sh", "tools/release_archiv.sh")
pytestmark = pytest.mark.skipif(not all(shutil.which(p) for p in ("openssl", "git", "bash", "sha256sum")), reason="openssl/git/bash/sha256sum fehlen")

# `docker load` bringt die Fassung aus dem Paket auf :latest, wie der echte Befehl.
LADEN = r'''  "load -i "*) gzip -dc "$3" > "$LAGE/tag" ;;
  "save "*) cat "$LAGE/paket_fassung" ;;
  "pull "*) ;;
'''
FAKE = DOCKER.replace('  "tag mta-alt "*) ;;\n', '  "tag mta-alt "*|"tag ghcr"*) ;;\n' + LADEN)


@pytest.fixture
def welt(tmp_path):
    quelle, ziel, lage, bin_, aus = (tmp_path / n for n in ("quelle", "gateway", "lage", "bin", "aus"))
    for d in (quelle / "tools", lage, bin_):
        d.mkdir(parents=True)
    priv, pub = tmp_path / "k.pem", quelle / "tools" / "release-schluessel.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", priv], check=True)
    subprocess.run(["openssl", "pkey", "-in", priv, "-pubout", "-out", pub], check=True)
    umg = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "HOME": str(tmp_path), "PATH": f"{bin_}:{os.environ['PATH']}", "LAGE": str(lage),
           "HEALTH_FRIST_S": "0", "HEALTH_TAKT_S": "0", "OFFLINE_ARCH": "amd64"}

    def git(*a, in_=quelle):
        return subprocess.run(["git", "-C", str(in_), *a], env=umg, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "main")
    for n in SKRIPTE:
        shutil.copy(REPO / n, quelle / n)
    (quelle / ".gitignore").write_text("data/\n")
    (quelle / "docker-compose.yml").write_text("services: {}\n")
    (quelle / "templates").mkdir()
    (quelle / "templates" / ".gitkeep").write_text("")
    for fassung in ("1.0.0", "1.1.0"):
        (quelle / "VERSION").write_text(fassung + "\n")
        git("add", "-A"), git("commit", "-qm", fassung), git("tag", "v" + fassung)
    (bin_ / "docker").write_text(FAKE)
    (bin_ / "docker").chmod(0o755)
    for n in ("chown", "systemctl"):                       # Rechte und Dienst gehören dem echten Host
        (bin_ / n).write_text("#!/bin/sh\nexit 0\n")
        (bin_ / n).chmod(0o755)
    (lage / "container").write_text("1.0.0\n")
    (lage / "tag").write_text("1.0.0\n")
    (lage / "krank").write_text("")
    (lage / "paket_fassung").write_text("1.1.0\n")

    class Welt:
        pass
    w = Welt()
    w.lage, w.ziel, w.aus, w.git = lage, ziel, aus, git

    def bauen(schluessel=priv.read_text()):
        return subprocess.run(["bash", str(quelle / "tools/offline_paket.sh"), "1.1.0", "amd64", GW, MTA, str(aus)],
                              env={**umg, "RELEASE_SIGNING_KEY": schluessel}, capture_output=True, text=True, timeout=60)
    w.bauen = bauen

    def auspacken():
        r = bauen()
        assert r.returncode == 0, r.stderr
        subprocess.run(["tar", "xf", str(aus / "exo-gateway-offline-1.1.0-amd64.tar"), "-C", str(tmp_path)], check=True)
        return tmp_path / "exo-gateway-offline-1.1.0-amd64"
    w.auspacken = auspacken

    def bestand():
        subprocess.run(["git", "clone", "-q", str(quelle), str(ziel)], env=umg, check=True, capture_output=True)
        git("reset", "-q", "--hard", "v1.0.0", in_=ziel), git("tag", "-d", "v1.1.0", in_=ziel)
        git("remote", "set-url", "origin", str(tmp_path / "gibt-es-nicht"), in_=ziel)      # kein Netz
        (ziel / "data").mkdir()
        (ziel / "data" / "settings.json").write_text("MEINS")
        (ziel / ".env").write_text("MEINS")
    w.bestand = bestand
    w.einspielen = lambda paket, **k: subprocess.run(["bash", str(paket / "offline-einspielen.sh"), str(ziel)], env={**umg, **k},
                                                     capture_output=True, text=True, timeout=60)
    w.fassung = lambda: ((ziel / "VERSION").read_text().strip(), (lage / "container").read_text().strip())
    return w


def test_update_ohne_netz(welt):
    welt.bestand()
    r = welt.einspielen(welt.auspacken())
    assert r.returncode == 0 and "es läuft v1.1.0" in r.stdout, r.stdout + r.stderr
    assert welt.fassung() == ("1.1.0", "1.1.0")
    assert (welt.ziel / "data/settings.json").read_text() == (welt.ziel / ".env").read_text() == "MEINS"
    d = json.loads((welt.ziel / "data/.update-status").read_text())
    import updater
    assert d["state"] == "success" and updater.weg(d["log"]) == "Aus dem Offline-Paket eingespielt."
    assert "--build" not in (welt.lage / "aufrufe").read_text().replace("--no-build", "")


def test_kranke_fassung_wird_auch_offline_zurueckgenommen(welt):
    welt.bestand()
    (welt.lage / "krank").write_text("1.1.0\n")
    r = welt.einspielen(welt.auspacken())
    assert r.returncode == 1 and "läuft wieder mit v1.0.0" in r.stdout
    assert welt.fassung() == ("1.0.0", "1.0.0")


def test_neue_installation(welt):
    (welt.lage / "container").write_text("")
    r = welt.einspielen(welt.auspacken())
    assert r.returncode == 0 and "Schlüssel aus dem Paket, SHA-256:" in r.stdout and "install-update-watcher.sh" in r.stdout, r.stderr
    assert welt.fassung() == ("1.1.0", "1.1.0") and (welt.ziel / "data").is_dir()


@pytest.mark.parametrize("datei", ["bilder.tar.gz", "stand.bundle", "paket.txt", "SHA256SUMS"])
def test_veraendertes_paket_aendert_nichts(welt, datei):
    welt.bestand()
    paket = welt.auspacken()
    with open(paket / datei, "ab") as f:
        f.write(b"x")
    r = welt.einspielen(paket)
    assert r.returncode == 1 and "Es wurde nichts geändert." in r.stderr and welt.fassung() == ("1.0.0", "1.0.0")


def test_fremder_schluessel_wird_abgelehnt_auch_wenn_er_im_paket_liegt(welt, tmp_path):
    """Bei einer vorhandenen Installation gilt deren Schlüssel, nicht der mitgelieferte."""
    welt.bestand()
    fremd = tmp_path / "fremd.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", fremd], check=True)
    assert welt.bauen(fremd.read_text()).returncode == 0
    subprocess.run(["tar", "xf", str(welt.aus / "exo-gateway-offline-1.1.0-amd64.tar"), "-C", str(tmp_path)], check=True)
    paket = tmp_path / "exo-gateway-offline-1.1.0-amd64"
    subprocess.run(["openssl", "pkey", "-in", fremd, "-pubout", "-out", paket / "release-schluessel.pem"], check=True)
    r = welt.einspielen(paket)
    assert r.returncode == 1 and "Signatur des Pakets stimmt nicht" in r.stderr and welt.fassung() == ("1.0.0", "1.0.0")


def test_falsche_architektur_und_fehlende_signatur(welt):
    welt.bestand()
    r = welt.einspielen(welt.auspacken(), OFFLINE_ARCH="arm64")
    assert r.returncode == 1 and "Das Paket ist für amd64" in r.stderr and welt.fassung() == ("1.0.0", "1.0.0")
    assert welt.bauen("").returncode == 1, "ohne Schlüssel kein Paket"


def test_workflow_baut_das_paket_nur_fuer_stabil():
    import yaml
    jobs = yaml.safe_load((REPO / ".github/workflows/abbild.yml").read_text(encoding="utf-8"))["jobs"]
    assert jobs["offline"]["if"] == "github.event_name != 'workflow_run'" and "manifest" in jobs["offline"]["needs"]
    assert set(jobs["offline"]["strategy"]["matrix"]["arch"]) == {"amd64", "arm64"}
    doku = (REPO / "docs/installation.md").read_text(encoding="utf-8")
    import hashlib
    assert hashlib.sha256((REPO / "tools/release-schluessel.pem").read_bytes()).hexdigest() in doku, "Fingerabdruck zum Vergleichen"
