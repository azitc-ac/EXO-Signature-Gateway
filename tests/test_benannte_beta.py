"""Benannte Beta: genau eine bestimmte Beta einspielen, nicht nur die jüngste. Echtes git, echte Signatur.

Der Commit kommt allein aus der signierten Liste dieser Fassung (IMAGE-DIGESTS-<version>, sonst IMAGE-DIGESTS mit
passender Fassung), er muss auf dem Zweig beta liegen, und zurück geht es nur mit ZURUECK=ja.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not all(shutil.which(p) for p in ("openssl", "git", "bash", "curl")), reason="openssl/git/bash/curl fehlen")
FASSUNGEN = ["1.5.0-beta.1", "1.5.0-beta.2", "1.5.0-beta.3"]


def _digest(n: int, art: str) -> str:
    return "sha256:" + (f"{art}{n}" * 64)[:64]


@pytest.fixture
def beta(tmp_path):
    """Server mit drei Betas auf dem Zweig beta, Installation auf der ersten. `freigeben(n)` legt die Liste der Beta n
    an (wie das Abbild: IMAGE-DIGESTS und, mit benannt, IMAGE-DIGESTS-<version>)."""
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
    git("init", "-q", "-b", "beta")
    for n in ("stand-auschecken.sh", "tools/abbild_holen.sh"):
        shutil.copy(REPO / n, server / n)
    commits = []
    for v in FASSUNGEN:
        (server / "VERSION").write_text(v + "\n")
        git("add", "-A"), git("commit", "-qm", v)
        commits.append(git("rev-parse", "HEAD"))
    subprocess.run(["git", "clone", "-q", str(server), str(ordner)], env=umg, check=True, capture_output=True)
    git("reset", "-q", "--hard", commits[0], in_=ordner)

    class B:
        pass
    b = B()
    b.commits, b.git, b.ordner, b.liste, b.server, b.umg = commits, git, ordner, liste, server, umg

    def freigeben(n, benannt=True, commit=None, kanal="beta"):
        for a, k in ((("bilder", str(liste), FASSUNGEN[n], _digest(n, "a"), _digest(n, "b"), kanal, commit or commits[n]), {}),
                     (("signieren-bilder", str(liste)), {"RELEASE_SIGNING_KEY": priv.read_text()})):
            subprocess.run(["sh", str(REPO / "tools/release_archiv.sh"), *a], env={**umg, **k}, check=True, capture_output=True)
        if benannt:
            for endung in ("", ".sig"):
                shutil.copy(liste / f"IMAGE-DIGESTS{endung}", liste / f"IMAGE-DIGESTS-{FASSUNGEN[n]}{endung}")
    b.freigeben = freigeben
    b.holen = lambda ziel, **e: subprocess.run(["bash", str(ordner / "stand-auschecken.sh"), "main", ziel], env={**umg, **e},
                                               capture_output=True, text=True, timeout=60)
    b.kopf = lambda: git("rev-parse", "HEAD", in_=ordner)
    return b


def test_aeltere_beta_aus_ihrer_benannten_liste(beta):
    """Die jüngste Liste nennt beta.3; beta.2 kommt trotzdem, aus ihrer eigenen Liste."""
    for n in (1, 2):
        beta.freigeben(n)
    r = beta.holen("1.5.0-beta.2")
    assert r.returncode == 0, r.stdout + r.stderr
    assert beta.kopf() == beta.commits[1] and "Beta v1.5.0-beta.2 ausgecheckt (gezielt gewählt)" in r.stdout


def test_ohne_benannte_liste_gilt_die_juengste_nur_fuer_ihre_fassung(beta):
    """Betas vor der Einführung der benannten Listen: IMAGE-DIGESTS trägt, wenn seine Fassung passt."""
    beta.freigeben(1, benannt=False)
    assert beta.holen("1.5.0-beta.2").returncode == 0 and beta.kopf() == beta.commits[1]
    r = beta.holen("1.5.0-beta.3")
    assert r.returncode == 1 and beta.kopf() == beta.commits[1] and "für diese Fassung nicht verfügbar" in r.stdout


@pytest.mark.parametrize("wie", ["signatur", "falsche_fassung", "fremder_commit", "kanal_stable"])
def test_untergeschobene_benannte_liste_wird_abgewiesen(beta, wie):
    """Kein Ausweichen auf die Spitze oder die jüngste Liste: Der Stand bleibt, und die Meldung sagt warum."""
    beta.freigeben(2)
    p = beta.liste / "IMAGE-DIGESTS-1.5.0-beta.2"
    if wie == "signatur":
        beta.freigeben(1)
        p.write_text(p.read_text().replace(beta.commits[1], beta.commits[2]))
    elif wie == "falsche_fassung":                     # Liste von beta.3 unter dem Namen von beta.2
        for endung in ("", ".sig"):
            shutil.copy(beta.liste / f"IMAGE-DIGESTS-1.5.0-beta.3{endung}", beta.liste / f"IMAGE-DIGESTS-1.5.0-beta.2{endung}")
    elif wie == "fremder_commit":
        beta.freigeben(1, commit="d" * 40)
    else:
        beta.freigeben(1, kanal="stable")
    r = beta.holen("1.5.0-beta.2")
    assert r.returncode == 1 and beta.kopf() == beta.commits[0], r.stdout
    assert ("liegt nicht auf dem Zweig beta" if wie == "fremder_commit" else "für diese Fassung nicht verfügbar") in r.stdout


def test_commit_der_liste_mit_anderer_fassung_wird_abgewiesen(beta):
    """Signiert und auf beta, aber der Commit trägt eine andere Fassung: nicht auschecken."""
    beta.freigeben(1, commit=beta.commits[2])
    r = beta.holen("1.5.0-beta.2")
    assert r.returncode == 1 and beta.kopf() == beta.commits[0] and "ist nicht v1.5.0-beta.2" in r.stdout


def test_zurueck_nur_ausdruecklich(beta):
    for n in (1, 2):
        beta.freigeben(n)
    beta.git("reset", "-q", "--hard", beta.commits[2], in_=beta.ordner)
    r = beta.holen("1.5.0-beta.2")
    assert r.returncode == 1 and beta.kopf() == beta.commits[2] and "ausdrücklich" in r.stdout
    for wert in ("", "nein", "JA", "ja; x"):
        assert beta.holen("1.5.0-beta.2", ZURUECK=wert).returncode == 1 and beta.kopf() == beta.commits[2]
    assert beta.holen("1.5.0-beta.2", ZURUECK="ja").returncode == 0 and beta.kopf() == beta.commits[1]


def test_selbstbau_nimmt_genau_die_benannte(beta):
    beta.freigeben(1)
    beta.freigeben(2)
    r = beta.holen("1.5.0-beta.2", SELBST_BAUEN="ja")
    assert r.returncode == 0 and beta.kopf() == beta.commits[1]


def test_abbild_der_benannten_beta_wird_geladen(beta, tmp_path):
    """Der Update-Dienst lädt nach dem Auschecken das Abbild von VERSION: das der benannten Beta, nicht das jüngste."""
    beta.freigeben(1)
    beta.freigeben(2)
    docker = tmp_path / "docker"
    docker.write_text(f"#!/bin/sh\necho \"$*\" >> {tmp_path}/docker.log\n")
    docker.chmod(0o755)
    r = subprocess.run(["bash", str(beta.ordner / "tools/abbild_holen.sh"), "1.5.0-beta.2", "beta"],
                       env={**beta.umg, "DOCKER": str(docker)}, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    log = (tmp_path / "docker.log").read_text()
    assert _digest(1, "a") in log and _digest(2, "a") not in log


def test_stand_ohne_fassung_bleibt_die_juengste(beta):
    beta.freigeben(1)
    beta.freigeben(2)
    r = subprocess.run(["bash", str(beta.ordner / "tools/abbild_holen.sh"), "stand"], env=beta.umg,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout.strip() == f"1.5.0-beta.3 {beta.commits[2]}"


@pytest.mark.parametrize("wert, soll", [(True, "ja"), (False, "nein"), (None, "nein"), ("ja", "nein"), (1, "nein")])
def test_dienst_liest_zurueck_nur_als_echtes_ja(tmp_path, wert, soll):
    import json
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"channel": "main", "target_version": "1.5.0-beta.2", **({} if wert is None else {"zurueck": wert})}))
    fn = subprocess.run(["sed", "-n", "/^auftrag_lesen()/,/^}/p", str(REPO / "update-watcher.sh")], capture_output=True, text=True).stdout
    r = subprocess.run(["bash", "-c", fn + '\nread -r K S Z Q V <<< "$(auftrag_lesen "$1")"; echo "$K|$S|$Z|$Q|$V"', "x", str(p)],
                       capture_output=True, text=True)
    assert r.stdout.strip() == f"main|nein|{soll}|auto|1.5.0-beta.2"


def test_dienst_gibt_zurueck_an_das_auschecken_weiter(tmp_path):
    (tmp_path / "stand-auschecken.sh").write_text(f'echo "ZURUECK=$ZURUECK $*" > {tmp_path}/aufruf\n')
    fn = subprocess.run(["sed", "-n", "/^do_git_update()/,/^}/p", str(REPO / "update-watcher.sh")], capture_output=True, text=True).stdout
    kopf = f'REPO="{tmp_path}"; OFFLINE_PAKET=""; CHANNEL=main; TARGET_VERSION=1.5.0-beta.2; SELBST_BAUEN=nein; ZURUECK=ja\n'
    r = subprocess.run(["bash", "-c", kopf + fn + "\ndo_git_update"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "aufruf").read_text().strip() == "ZURUECK=ja main 1.5.0-beta.2"


def _container_aktualisieren(beta, tmp_path, kopie=True):
    """container_aktualisieren() des Update-Dienstes nach dem Auschecken der Beta 2. Deren Baum trägt das Holskript von
    vor den benannten Listen und einen fremden Schlüssel; die Kopien in .git/ stammen aus dem laufenden Stand."""
    o = beta.ordner
    beta.git("reset", "-q", "--hard", beta.commits[1], in_=o)
    alt = subprocess.run(["git", "-C", str(REPO), "show", "8bcc3a52:tools/abbild_holen.sh"], capture_output=True, text=True, check=True).stdout
    assert "IMAGE-DIGESTS-$VERSION" not in alt, "das Vergleichsskript muss von vor den benannten Listen sein"
    (o / "tools/abbild_holen.sh").write_text(alt)
    fremd = tmp_path / "fremd.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", fremd], check=True)
    subprocess.run(["openssl", "pkey", "-in", fremd, "-pubout", "-out", o / "tools/release-schluessel.pem"], check=True)
    if kopie:
        shutil.copy(REPO / "tools/abbild_holen.sh", o / ".git/abbild_holen.sh")
        shutil.copy(beta.server / "tools/release-schluessel.pem", o / ".git/release-schluessel.pem")
    log = tmp_path / "docker.log"
    docker = tmp_path / "docker"
    docker.write_text(f"#!/bin/sh\necho \"$*\" >> {log}\n")
    docker.chmod(0o755)
    q = (REPO / "update-watcher.sh").read_text(encoding="utf-8")
    fn = q[q.index("container_aktualisieren() {"):q.index("\n}\n", q.index("container_aktualisieren() {")) + 3]
    kopf = (f'REPO="{o}"; CHANNEL=main; OFFLINE_PAKET=""; SELBST_BAUEN=nein; export DOCKER="{docker}"; DC=("$DOCKER" compose)\n'
            f'ABBILD_KOPIE="{o}/.git/abbild_holen.sh"; SCHLUESSEL_KOPIE="{o}/.git/release-schluessel.pem"\n')
    r = subprocess.run(["bash", "-c", kopf + fn + "container_aktualisieren"], env=beta.umg, capture_output=True, text=True, timeout=60)
    return r, log.read_text() if log.exists() else ""


def test_aeltere_benannte_beta_laedt_ihr_abbild_mit_dem_laufenden_holskript(beta, tmp_path):
    beta.freigeben(1)
    beta.freigeben(2)
    r, log = _container_aktualisieren(beta, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _digest(1, "a") in log and "up -d --no-build" in log and " --build" not in log, log + r.stdout


def test_ohne_kopie_bliebe_nur_der_selbstbau(beta, tmp_path):
    """Gegenprobe: Mit dem Holskript und Schlüssel des Ziels fände die alte Beta ihr Abbild nicht."""
    beta.freigeben(1)
    beta.freigeben(2)
    r, log = _container_aktualisieren(beta, tmp_path, kopie=False)
    assert "up -d --build" in log and _digest(1, "a") not in log, log


def test_dienst_legt_die_kopien_beim_start_an():
    q = (REPO / "update-watcher.sh").read_text(encoding="utf-8")
    start = q[q.index("write_heartbeat  # sofort beim Start"):q.index("daten_trennen", q.index("write_heartbeat  # sofort beim Start"))]
    assert "abbild_kopieren" in start
