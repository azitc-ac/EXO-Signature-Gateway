"""Kanal Beta bietet das Neuere von Beta und Stabil an (1.20.0 folgt auf 1.20.0-beta.x), auf beiden Wegen.

Oberfläche (updater.check_update), GitHub-Weg (stand-auschecken.sh), Webseiten-Weg (tools/spiegel_holen.sh) und die
Wahl der signierten Abbild-Liste (update-watcher.sh). Der Kanal bleibt dabei Beta.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

import updater
from test_spiegel import welt  # noqa: F401

WURZEL = Path(__file__).resolve().parent.parent


# ── Oberfläche ───────────────────────────────────────────────────────────────

def _ergebnis(v):
    return {"ok": True, "channel": "x", "latest": v, "available": True} if v else {"ok": False, "error": "weg"}


@pytest.fixture
def anzeige(monkeypatch):
    stand = {"main": "1.20.0-beta.17", "release": "1.20.0", "stufe": 7}
    monkeypatch.setattr(updater, "stufe", lambda: stand["stufe"])
    monkeypatch.setattr(updater._updater, "_einzeln", lambda ch, cur: _ergebnis(stand[ch]))
    return stand


def test_oberflaeche_bietet_die_neuere_stabil_fassung_im_kanal_beta(anzeige):
    e = updater.check_update("main", "1.20.0-beta.16")
    assert e["latest"] == "1.20.0" and e["stabil"] is True and e["channel"] == "main"


@pytest.mark.parametrize("beta, stabil, soll", [("1.21.0-beta.1", "1.20.0", "1.21.0-beta.1"), ("1.20.0", "1.20.0", "1.20.0"),
                                                (None, "1.20.0", "1.20.0"), ("1.20.0-beta.17", None, "1.20.0-beta.17")])
def test_oberflaeche_nimmt_das_neuere_und_bei_ausfall_das_andere(anzeige, beta, stabil, soll):
    anzeige["main"], anzeige["release"] = beta, stabil
    assert updater.check_update("main", "1.19.0")["latest"] == soll


def test_aelterer_update_dienst_bekommt_keine_stabil_fassung_angeboten(anzeige):
    anzeige["stufe"] = 6
    assert updater.check_update("main", "1.20.0-beta.16")["latest"] == "1.20.0-beta.17"
    assert "Stabil-Fassung" in updater.dienst_fehlt()


def test_kanal_stabil_bleibt_beim_stabil_tag(anzeige):
    anzeige["release"] = "1.19.0"
    assert updater.check_update("release", "1.18.0")["latest"] == "1.19.0"


# ── GitHub-Weg: stand-auschecken.sh ──────────────────────────────────────────

def _git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def github(tmp_path):
    """Zweig beta auf 1.20.0-beta.2; die Stabil-Fassung 1.20.0 liegt auf einem eigenen Zweig mit Tag v1.20.0."""
    q = tmp_path / "quelle"
    q.mkdir()
    _git("init", "-q", "-b", "beta", cwd=q)
    _git("config", "user.email", "t@t", cwd=q), _git("config", "user.name", "t", cwd=q)

    def stand(fassung, tag=None):
        (q / "VERSION").write_text(fassung + "\n")
        _git("add", "VERSION", cwd=q), _git("commit", "-qm", fassung, cwd=q)
        if tag:
            _git("tag", tag, cwd=q)
    stand("1.19.0", "v1.19.0"), stand("1.20.0-beta.1"), stand("1.20.0-beta.2")
    _git("checkout", "-q", "-b", "freigabe", "HEAD~1", cwd=q), stand("1.20.0", "v1.20.0"), _git("checkout", "-q", "beta", cwd=q)
    k = tmp_path / "klon"
    _git("clone", "-q", "-b", "beta", str(q), str(k), cwd=tmp_path)
    _git("reset", "-q", "--hard", "HEAD~1", cwd=k)                       # hier läuft 1.20.0-beta.1
    shutil.copy(WURZEL / "stand-auschecken.sh", k / "stand-auschecken.sh")
    # Freigabe des Stabil-Releases (tools/abbild_holen.sh liste): hier eine Liste veröffentlichter Fassungen.
    frei = tmp_path / "freigegeben"
    frei.write_text("1.19.0\n1.20.0\n")
    (k / "tools").mkdir()
    (k / "tools/abbild_holen.sh").write_text(f'#!/bin/bash\n[ "$1" = liste ] && grep -qxF "$2" "{frei}" && echo "$2"\n')

    class G:
        quelle, klon, freigegeben = q, k, frei
    G.stand = staticmethod(stand)
    return G


def _auschecken(k, *a):
    r = subprocess.run(["bash", str(k / "stand-auschecken.sh"), "main", *a], capture_output=True, text=True,
                       env={**__import__("os").environ, "SELBST_BAUEN": "ja"})
    return r, (k / "VERSION").read_text().strip()


def test_github_kanal_beta_nimmt_das_neuere_stabil_tag(github):
    r, v = _auschecken(github.klon)
    assert r.returncode == 0 and v == "1.20.0", r.stdout + r.stderr
    assert _git("tag", "--points-at", "HEAD", cwd=github.klon) == "v1.20.0"


def test_github_neuere_beta_schlaegt_das_stabil_tag(github):
    github.stand("1.21.0-beta.1")
    r, v = _auschecken(github.klon)
    assert r.returncode == 0 and v == "1.21.0-beta.1", r.stdout


def test_github_auf_der_stabil_fassung_geht_es_nicht_zurueck_auf_die_beta(github):
    _git("fetch", "-q", "--tags", cwd=github.klon), _git("reset", "-q", "--hard", "v1.20.0", cwd=github.klon)
    r, v = _auschecken(github.klon)
    assert r.returncode == 0 and v == "1.20.0", r.stdout


def test_github_getaggt_aber_nicht_freigegeben_bleibt_die_beta(github):
    github.freigegeben.write_text("1.19.0\n")
    r, v = _auschecken(github.klon)
    assert r.returncode == 0 and v == "1.20.0-beta.2" and "noch nicht freigegeben" in r.stdout, r.stdout


def test_github_nicht_freigegebenes_tag_setzt_eine_stabil_fassung_nicht_zurueck(github):
    _git("fetch", "-q", "--tags", cwd=github.klon), _git("reset", "-q", "--hard", "v1.20.0", cwd=github.klon)
    _git("checkout", "-q", "freigabe", cwd=github.quelle), github.stand("1.21.0", "v1.21.0"), _git("checkout", "-q", "beta", cwd=github.quelle)
    r, v = _auschecken(github.klon)
    assert r.returncode == 0 and v == "1.20.0", r.stdout


def test_github_ziel_muss_zum_angebot_passen(github):
    r, v = _auschecken(github.klon, "1.20.0-beta.2")
    assert r.returncode != 0 and v == "1.20.0-beta.1" and "v1.20.0" in r.stdout


# ── Abbild: Liste des richtigen Kanals ───────────────────────────────────────

@pytest.mark.parametrize("tag, soll", [("v1.20.0", "1.20.0 stable"), (None, "1.20.0-beta.2 beta"), ("beta-abbild", "1.20.0-beta.2 beta"),
                                       ("v1.20.0-beta.2", "1.20.0-beta.2 beta")])
def test_abbild_kommt_auf_einem_stabil_tag_aus_der_stabil_liste(tmp_path, tag, soll):
    r = tmp_path / "r"
    (r / "tools").mkdir(parents=True)
    _git("init", "-q", cwd=r), _git("config", "user.email", "t@t", cwd=r), _git("config", "user.name", "t", cwd=r)
    (r / "VERSION").write_text(soll.split()[0] + "\n")
    _git("add", "VERSION", cwd=r), _git("commit", "-qm", "x", cwd=r)
    if tag:
        _git("tag", tag, cwd=r)
    (r / "tools/abbild_holen.sh").write_text('#!/bin/bash\necho "ABBILD $1 $2"\n')
    (r / "tools/abbild_holen.sh").chmod(0o755)
    funktion = subprocess.run(["sed", "-n", "/^container_aktualisieren()/,/^}/p", str(WURZEL / "update-watcher.sh")],
                              capture_output=True, text=True, check=True).stdout
    skript = f'REPO="{r}"\nCHANNEL=main\nSELBST_BAUEN=nein\nOFFLINE_PAKET=""\nDC=(true)\n{funktion}\ncontainer_aktualisieren'
    aus = subprocess.run(["bash", "-c", skript], capture_output=True, text=True).stdout
    assert f"ABBILD {soll}" in aus, aus


# ── Webseiten-Weg: tools/spiegel_holen.sh ────────────────────────────────────

def _stabil_130(w):
    q = w.tmp / "quelle"
    (q / "VERSION").write_text("1.3.0\n")
    w.git("add", "-A"), w.git("commit", "-qm", "1.3.0"), w.git("tag", "v1.3.0")
    w.commits["1.3.0"] = w.git("rev-parse", "HEAD")


def test_webseite_kanal_beta_nimmt_die_neuere_stabil_fassung(welt):  # noqa: F811
    _stabil_130(welt)
    welt.anbieten("1.3.0-beta.1"), welt.anbieten("1.3.0")
    welt.github_weg()
    d = welt.update("main")
    assert d["state"] == "success" and welt.fassung() == ("1.3.0", "1.3.0"), d["log"]
    assert "Die Stabil-Fassung v1.3.0 ist neuer als die Beta, sie gilt" in d["log"]


def test_webseite_neuere_beta_bleibt(welt):  # noqa: F811
    welt.anbieten("1.3.0-beta.1"), welt.anbieten("1.2.0")
    welt.github_weg()
    d = welt.update("main")
    assert d["state"] == "success" and welt.fassung()[0] == "1.3.0-beta.1", d["log"]


def test_webseite_ohne_beta_liste_gilt_die_stabil_liste(welt):  # noqa: F811
    welt.anbieten("1.2.0")
    welt.github_weg()
    d = welt.update("main")
    assert d["state"] == "success" and welt.fassung()[0] == "1.2.0", d["log"]


def test_webseite_falsch_signierte_stabil_liste_zaehlt_nicht(welt, tmp_path):  # noqa: F811
    _stabil_130(welt)
    fremd = tmp_path / "fremd.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", fremd], check=True)
    welt.anbieten("1.3.0-beta.1"), welt.anbieten("1.3.0", schluessel=fremd.read_text())
    welt.github_weg()
    d = welt.update("main")
    assert d["state"] == "success" and welt.fassung()[0] == "1.3.0-beta.1", d["log"]


def test_webseite_kanal_stabil_fragt_die_beta_liste_nicht(welt):  # noqa: F811
    welt.anbieten("1.3.0-beta.1"), welt.anbieten("1.2.0")
    welt.github_weg()
    d = welt.update("release")
    assert d["state"] == "success" and welt.fassung()[0] == "1.2.0", d["log"]


def test_webseite_ungueltige_beta_liste_haelt_die_stabil_fassung_nicht_auf(welt, tmp_path):  # noqa: F811
    """Eine falsch signierte Beta-Liste mit hoher Fassung darf die gültige Stabil-Liste nicht verdrängen."""
    fremd = tmp_path / "fremd.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", fremd], check=True)
    welt.anbieten("1.3.0-beta.1", schluessel=fremd.read_text(), liste=lambda t: t.replace("version 1.3.0-beta.1", "version 9.9.9-beta.1"))
    welt.anbieten("1.2.0")
    welt.github_weg()
    d = welt.update("main")
    assert d["state"] == "success" and welt.fassung()[0] == "1.2.0", d["log"]
