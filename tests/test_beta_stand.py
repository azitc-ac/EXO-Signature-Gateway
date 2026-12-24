"""Kanal Beta: Der Update-Dienst holt den jüngsten GEPRÜFTEN Stand, nicht die Spitze von main. Echtes git, echte Signatur."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
GW, MTA = "sha256:" + "a" * 64, "sha256:" + "b" * 64
pytestmark = pytest.mark.skipif(not all(shutil.which(p) for p in ("openssl", "git", "bash", "curl")), reason="openssl/git/bash/curl fehlen")


@pytest.fixture
def beta(tmp_path):
    """Server mit 1.0.0, 1.1.0, 1.2.0 auf main; Installation auf 1.0.0. `freigeben(n)`: Prüfungen von 1.n.0 bestanden."""
    server, ordner, liste = (tmp_path / n for n in ("server", "gateway", "beta-abbild"))
    (server / "tools").mkdir(parents=True)
    liste.mkdir()
    priv = tmp_path / "k.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", priv], check=True)
    subprocess.run(["openssl", "pkey", "-in", priv, "-pubout", "-out", server / "tools/release-schluessel.pem"], check=True)
    umg = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "HOME": str(tmp_path), "ABBILD_BASIS": f"file://{tmp_path}"}

    def git(*a, in_=server):
        return subprocess.run(["git", "-C", str(in_), *a], env=umg, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "main")
    for n in ("stand-auschecken.sh", "tools/abbild_holen.sh"):
        shutil.copy(REPO / n, server / n)
    commits = []
    for n in range(3):
        (server / "VERSION").write_text(f"1.{n}.0\n")
        git("add", "-A"), git("commit", "-qm", str(n))
        commits.append(git("rev-parse", "HEAD"))
    subprocess.run(["git", "clone", "-q", str(server), str(ordner)], env=umg, check=True, capture_output=True)
    git("reset", "-q", "--hard", commits[0], in_=ordner)

    class B:
        pass
    b = B()
    b.commits, b.git, b.ordner, b.liste, b.server = commits, git, ordner, liste, server

    def freigeben(n, commit=None):
        for a, k in ((("bilder", str(liste), f"1.{n}.0", GW, MTA, "beta", commit or commits[n]), {}),
                     (("signieren-bilder", str(liste)), {"RELEASE_SIGNING_KEY": priv.read_text()})):
            subprocess.run(["sh", str(REPO / "tools/release_archiv.sh"), *a], env={**umg, **k}, check=True, capture_output=True)
    b.freigeben = freigeben
    b.holen = lambda ziel="": subprocess.run(["bash", str(ordner / "stand-auschecken.sh"), "main", ziel], env=umg, capture_output=True, text=True, timeout=60)
    b.kopf = lambda: git("rev-parse", "HEAD", in_=ordner)
    return b


def test_die_spitze_von_main_wartet_auf_ihre_pruefungen(beta):
    beta.freigeben(1)
    r = beta.holen()
    assert r.returncode == 0 and beta.kopf() == beta.commits[1] and "Beta v1.1.0" in r.stdout
    beta.freigeben(2)
    assert beta.holen().returncode == 0 and beta.kopf() == beta.commits[2]


def test_nie_zurueck_wenn_der_host_schon_weiter_ist(beta):
    beta.git("reset", "-q", "--hard", beta.commits[2], in_=beta.ordner)
    beta.freigeben(1)
    assert beta.holen().returncode == 0 and beta.kopf() == beta.commits[2]


def test_von_einer_stable_auf_eigenem_zweig(beta):
    """Die Korrektur einer Stable liegt nicht auf main; Beta führt trotzdem auf den geprüften Stand."""
    beta.git("checkout", "-q", "-b", "stable-1.0", in_=beta.ordner)
    (beta.ordner / "VERSION").write_text("1.0.1\n")
    beta.git("commit", "-qam", "Korrektur", in_=beta.ordner)
    beta.freigeben(1)
    assert beta.holen().returncode == 0 and beta.kopf() == beta.commits[1]


@pytest.mark.parametrize("ziel, geht", [("1.1.0", True), ("v1.1.0", True), ("1.2.0", False), ("1.0.0", False)])
def test_genanntes_ziel_wird_nicht_uebergangen(beta, ziel, geht):
    beta.freigeben(1)
    r = beta.holen(ziel)
    assert (r.returncode == 0) is geht and beta.kopf() == beta.commits[1 if geht else 0]
    assert geht or "das ist v1.1.0" in r.stdout


def test_ohne_lesbare_liste_gilt_die_spitze_mit_ansage(beta):
    r = beta.holen()
    assert r.returncode == 0 and beta.kopf() == beta.commits[2] and "nicht abrufbar" in r.stdout


@pytest.mark.parametrize("wie", ["signatur", "fremder_commit"])
def test_untergeschobene_liste_lenkt_nicht_um(beta, wie):
    if wie == "signatur":
        beta.freigeben(1)
        p = beta.liste / "IMAGE-DIGESTS"
        p.write_text(p.read_text().replace(beta.commits[1], beta.commits[0]))
    else:
        beta.freigeben(1, commit="d" * 40)
    r = beta.holen()
    assert r.returncode == 0 and beta.kopf() == beta.commits[2] and "Spitze von main" in r.stdout


def test_beta_liste_ohne_commit_entsteht_nicht(tmp_path):
    for commit in ((), ("abc",), ("",)):
        r = subprocess.run(["sh", str(REPO / "tools/release_archiv.sh"), "bilder", str(tmp_path), "1.2.3", GW, MTA, "beta", *commit], capture_output=True)
        assert r.returncode == 1
    assert '"$KANAL" "$STAND"' in (REPO / ".github/workflows/abbild.yml").read_text(encoding="utf-8")


def test_oberflaeche_bietet_denselben_stand_an(monkeypatch):
    import updater
    liste = f"version 1.17.146\nkanal beta\ngateway {GW}\nmta {MTA}\ncommit {'e' * 40}\n"
    gefragt = []
    monkeypatch.setattr(updater._updater, "_get", lambda url: gefragt.append(url) or liste)
    monkeypatch.setattr(updater._updater, "_result", lambda kanal, jetzt, neu, **k: {"latest": neu, **k})
    assert updater.check_update("main", "1.17.145") == {"latest": "1.17.146", "ref": "e" * 40}
    assert gefragt[0].endswith("/releases/download/beta-abbild/IMAGE-DIGESTS")
    monkeypatch.setattr(updater._updater, "_get", lambda url: "<html>nicht da</html>")
    monkeypatch.setattr(updater._updater, "read_remote_version", lambda: "1.17.147")
    assert updater.check_update("main", "1.17.145")["latest"] == "1.17.147", "sonst wie bisher"
