"""Kanal Beta: Der Update-Dienst holt den jüngsten GEPRÜFTEN Stand, nicht die Spitze des Zweigs. Echtes git, echte Signatur."""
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
    """Server mit 1.0.0, 1.1.0, 1.2.0 auf beta; Installation auf 1.0.0. `freigeben(n)`: Prüfungen von 1.n.0 bestanden."""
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
    b.selbst = lambda ziel="": subprocess.run(["bash", str(ordner / "stand-auschecken.sh"), "main", ziel], env={**umg, "SELBST_BAUEN": "ja"},
                                              capture_output=True, text=True, timeout=60)
    b.kopf = lambda: git("rev-parse", "HEAD", in_=ordner)
    return b


def test_die_spitze_von_beta_wartet_auf_ihre_pruefungen(beta):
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
    """Die Korrektur einer Stable liegt nicht auf beta; Beta führt trotzdem auf den geprüften Stand."""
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
    assert r.returncode == 0 and beta.kopf() == beta.commits[2] and ("der neueste Stand" if wie == "signatur" else "gilt dessen Spitze") in r.stdout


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


# ── „Immer auf diesem Rechner bauen“ ─────────────────────────────────────────

def test_selbstbau_nimmt_die_spitze_auch_ohne_bestandene_pruefungen(beta):
    beta.freigeben(1)
    r = beta.selbst()
    assert r.returncode == 0 and beta.kopf() == beta.commits[2] and "so eingestellt" not in r.stdout and "eingestellt" in r.stdout


def test_selbstbau_geht_nie_zurueck(beta):
    (beta.ordner / "VERSION").write_text("1.3.0\n")
    beta.git("reset", "-q", "--hard", beta.commits[2], in_=beta.ordner)
    (beta.ordner / "VERSION").write_text("1.3.0\n")
    beta.git("commit", "-qam", "weiter", in_=beta.ordner)
    vorher = beta.kopf()
    assert beta.selbst().returncode == 0 and beta.kopf() == vorher


@pytest.fixture
def oberflaeche(tmp_path, monkeypatch):
    import settings_store
    import updater
    u = updater._GatewayUpdater(repo="x/y", user_agent="t", data_dir=str(tmp_path))
    monkeypatch.setattr(u, "_get", lambda url, *a, **k: f"version 1.1.0\nkanal beta\ncommit {'a' * 40}\n")
    monkeypatch.setattr(u, "_repo_datei", lambda pfad, ref="main": "1.2.0" if pfad == "VERSION" else "")

    def stellen(an):
        monkeypatch.setitem(settings_store._data, "UPDATE_SELBST_BAUEN", an)
        return u
    return stellen


def test_anzeige_und_auftrag_folgen_der_einstellung(oberflaeche):
    import json
    for an, fassung in ((False, "1.1.0"), (True, "1.2.0")):
        u = oberflaeche(an)
        assert u.check_update("main", "1.0.0")["latest"] == fassung
        assert u.request_update("max", "1.0.0", channel="main")["ok"]
        assert json.loads(u.trigger.read_text()).get("selbst_bauen", False) is an
        assert u.request_container_restart("max")["ok"] and "selbst_bauen" not in u.restart_trigger.read_text()


@pytest.mark.parametrize("wert, soll", [(True, "ja"), (False, "nein"), (None, "nein"), ("ja; rm -rf /", "nein"), (1, "nein")])
def test_der_host_liest_nur_ein_echtes_ja(tmp_path, wert, soll):
    import json
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"channel": "main", "target_version": "1.2.0", **({} if wert is None else {"selbst_bauen": wert})}))
    fn = subprocess.run(["sed", "-n", "/^auftrag_lesen()/,/^}/p", str(REPO / "update-watcher.sh")], capture_output=True, text=True).stdout
    r = subprocess.run(["bash", "-c", fn + '\nread -r A B Z C <<< "$(auftrag_lesen "$1")"; echo "$A|$B|$Z|$C"', "x", str(p)], capture_output=True, text=True)
    assert r.stdout.strip() == f"main|{soll}|nein|auto 1.2.0"


@pytest.mark.parametrize("selbst, erwartet", [("ja", ["--build"]), ("nein", ["holen", "--no-build"])])
def test_dienst_laedt_dann_kein_abbild(tmp_path, selbst, erwartet):
    import updater
    (tmp_path / "tools").mkdir()
    (tmp_path / "VERSION").write_text("1.2.0\n")
    (tmp_path / "tools/abbild_holen.sh").write_text(f"#!/bin/bash\necho holen >> {tmp_path}/rufe\necho 'Fertiges Abbild v1.2.0 von ghcr.io verwendet (x)'\n")
    (tmp_path / "tools/abbild_holen.sh").chmod(0o755)
    fn = subprocess.run(["sed", "-n", "/^container_aktualisieren()/,/^}/p", str(REPO / "update-watcher.sh")], capture_output=True, text=True).stdout
    kopf = f'set -euo pipefail; REPO="{tmp_path}"; CHANNEL=main; OFFLINE_PAKET=""; SELBST_BAUEN={selbst}; dc() {{ echo "$*" >> "{tmp_path}/rufe"; }}; DC=(dc)\n'
    r = subprocess.run(["bash", "-c", kopf + fn + "\ncontainer_aktualisieren"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rufe = (tmp_path / "rufe").read_text().split()
    assert [w for w in rufe if w in ("holen", "--build", "--no-build")] == erwartet
    assert updater.weg(r.stdout) == ("Auf dem Host selbst gebaut, wie eingestellt." if selbst == "ja" else "Fertiges Abbild geladen.")


# ── Eigener Zweig: Auf main bleibt eine Fassung für Gateways bis 1.17 liegen ──

def test_was_auf_main_liegt_geht_den_kanal_beta_nichts_an(beta, tmp_path):
    """Auch bei einem Klon, der nur main kennt, und auch ohne lesbare Liste."""
    beta.git("branch", "main", beta.commits[0])
    nur_main = tmp_path / "nur-main"
    subprocess.run(["git", "clone", "-q", "--single-branch", "-b", "main", f"file://{beta.server}", str(nur_main)], check=True, capture_output=True)
    r = subprocess.run(["bash", str(nur_main / "stand-auschecken.sh"), "main"], capture_output=True, text=True, timeout=60,
                       env={**os.environ, "ABBILD_BASIS": f"file://{tmp_path}"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert beta.git("rev-parse", "HEAD", in_=nur_main) == beta.commits[2]


@pytest.mark.parametrize("ref, zweig", [("main", "beta"), ("v1.19.0", "v1.19.0"), ("a" * 40, "a" * 40)])
def test_auch_die_suche_liest_den_zweig_beta(monkeypatch, ref, zweig):
    import updater
    adressen = []
    monkeypatch.setattr(updater._updater, "_get", lambda url, **k: adressen.append(url) or "")
    updater._updater._repo_datei("VERSION", ref=ref)
    assert adressen[0].endswith(f"?ref={zweig}")
