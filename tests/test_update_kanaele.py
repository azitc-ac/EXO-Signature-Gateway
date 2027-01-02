"""Update-Kanäle: Stabil (release) und Beta (intern main, Zweig beta).

Merkt sich nur der Browser den Kanal (localStorage), bekommt main jeden Push —
auch einen, dessen CI noch läuft oder rot ist. Deshalb:

1. Der Kanal ist die Einstellung UPDATE_CHANNEL. Neue Installationen: der Kanal ihrer Fassung (Beta → main, sonst release);
   Bestand ohne gewählten Kanal und `nightly`: main (Beta) — per Migration v6 und v11.
2. „nightly“ ist nur noch ein alter Name für Beta.
3. Unbekannte Kanäle werden abgelehnt — auch im Watcher, der sie sonst als
   main behandeln würde.
"""
import json
import os
import shutil
import subprocess
import urllib.error
from pathlib import Path

import pytest

import settings_store
import update_core

WURZEL = Path(__file__).resolve().parent.parent


@pytest.fixture
def upd(data_dir):
    return update_core.Updater(repo="beispiel/repo", user_agent="Test/1",
                               data_dir=str(data_dir))


# ── update_core ───────────────────────────────────────────────────────────────

def test_main_liest_weiter_main(upd):
    urls = []
    upd._get = lambda url, timeout=10, accept=None: urls.append(url) or "2.0.0"
    upd.check_update("main", "1.0.0")
    assert urls[0].endswith("?ref=main")


def test_unbekannter_kanal_wird_abgelehnt(upd):
    upd._get = lambda *a, **kw: pytest.fail("kein Abruf für einen unbekannten Kanal")
    assert upd.check_update("beta", "1.0.0")["available"] is False
    assert upd.request_update("admin", "1.0.0", channel="beta")["ok"] is False
    assert not upd.trigger.exists()


def test_update_anfrage_traegt_den_kanal(upd):
    """Der Auftrag trägt weiter „main“: Einen älteren Update-Dienst auf dem Host erreicht nur dieser Name."""
    assert upd.request_update("admin", "1.0.0", channel="main")["ok"] is True
    assert json.loads(upd.trigger.read_text())["channel"] == "main"


# ── Einstellung und Migration ────────────────────────────────────────────────

@pytest.mark.parametrize("fassung, soll", [("1.20.0", "release"), ("1.20.0-beta.63", "main")])
def test_neue_installation_steht_auf_dem_kanal_ihrer_fassung(monkeypatch, tmp_path, fassung, soll):
    """Über init() wie beim ersten Start: Aus einer Beta aufgesetzt (stand-auschecken.sh main) bleibt sie auf Beta, sonst
    holte das nächste Update das Stabil-Release."""
    import config
    assert settings_store.DEFAULTS["UPDATE_CHANNEL"] == "release"
    monkeypatch.setattr(config, "VERSION", fassung)
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    assert settings_store.get("UPDATE_CHANNEL") == soll
    monkeypatch.setattr(settings_store, "_data", {})
    monkeypatch.setattr(config, "VERSION", "1.21.0")
    settings_store.init()
    assert settings_store.get("UPDATE_CHANNEL") == soll, "einmal gesetzt, bleibt er beim nächsten Start"


@pytest.mark.parametrize("merkmal", [{"SETUP_COMPLETE": True}, {"TENANT_ID": "t"},
                                     {"CLIENT_ID": "c"}])
def test_bestand_ohne_gewaehlten_kanal_kommt_auf_beta(merkmal):
    daten = {**settings_store.DEFAULTS, "_SCHEMA_VERSION": 5, **merkmal}
    daten, geaendert = settings_store._run_migrations(daten)
    assert geaendert and daten["UPDATE_CHANNEL"] == "main"


def test_nightly_wird_beta_und_der_alte_wert_bleibt_gemerkt():
    daten, _ = settings_store._run_migrations({**settings_store.DEFAULTS, "_SCHEMA_VERSION": 10, "UPDATE_CHANNEL": "nightly"})
    assert daten["UPDATE_CHANNEL"] == "main" and daten["_UPDATE_KANAL_VORHER"] == "nightly"
    for kanal in ("release", "main"):
        daten, _ = settings_store._run_migrations({**settings_store.DEFAULTS, "_SCHEMA_VERSION": 10, "UPDATE_CHANNEL": kanal})
        assert daten["UPDATE_CHANNEL"] == kanal and "_UPDATE_KANAL_VORHER" not in daten


@pytest.mark.parametrize("wert, soll", [("nightly", "main"), ("main", "main"), ("release", "release"), ("", "release"),
                                        (None, "release"), ("x", "release")])
def test_kanal_aus_eingelesenen_einstellungen(wert, soll):
    """Ein Import oder Backup kann den alten Wert zurückbringen, ohne dass die Migration noch einmal läuft."""
    assert update_core.kanal(wert) == soll


# ── Zielversionen ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("laufend, soll", [
    ("1.17.0", [("1.18.1", False), ("1.18.0", False)]),        # stabil: nur vorwärts
    ("1.18.1", []),                                            # neueste stabile: nirgendwohin
    ("1.18.0", [("1.18.1", False)]),                           # nie zurück auf 1.17.0
    ("1.19.0-beta.3", [("1.18.1", True)]),                     # Beta: zurück auf die jüngste stabile
    ("1.18.0-beta.2", [("1.18.1", False), ("1.18.0", False)]),
])
def test_zurueck_nur_von_einer_beta_auf_die_letzte_stabile(upd, laufend, soll):
    upd.list_release_tags = lambda: [{"version": v} for v in ("1.17.0", "1.18.1", "1.18.0")]
    assert [(z["version"], z["zurueck"]) for z in upd.ziele(laufend)] == soll
    assert upd.request_update("admin", laufend, channel="release", target_version="1.17.0")["ok"] is False
    assert not upd.trigger.exists()
    for v, _ in soll[:1]:
        assert upd.request_update("admin", laufend, channel="release", target_version=v)["ok"] is True


def test_gewaehlter_kanal_bleibt_nach_der_migration():
    daten = {**settings_store.DEFAULTS, "_SCHEMA_VERSION": 6, "SETUP_COMPLETE": True,
             "UPDATE_CHANNEL": "main"}
    daten, _ = settings_store._run_migrations(daten)
    assert daten["UPDATE_CHANNEL"] == "main"


def test_kanal_ist_kein_browserwert_mehr():
    seite = (WURZEL / "app/webui/templates/_betrieb_aktualisierung.html").read_text(encoding="utf-8")
    assert "exo_upd_channel" not in seite and "localStorage" not in seite.split("_updSaveChannel")[1][:400]
    assert "savePartial({UPDATE_CHANNEL:" in seite
    for wert in update_core.KANAELE:
        assert f'<option value="{wert}"' in seite


# ── Watcher ──────────────────────────────────────────────────────────────────

def _git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _watcher_lauf(repo: Path, kanal: str) -> subprocess.CompletedProcess:
    funktion = subprocess.run(
        ["sed", "-n", "/^do_git_update()/,/^}/p", str(WURZEL / "update-watcher.sh")],
        capture_output=True, text=True, check=True).stdout
    # Die Regel je Kanal liegt seit v1.11.63 in stand-auschecken.sh neben dem
    # Watcher; im Test-Repo steht sie als unversionierte Datei daneben.
    shutil.copy(WURZEL / "stand-auschecken.sh", repo / "stand-auschecken.sh")
    skript = f'REPO="{repo}"\nCHANNEL="{kanal}"\n{funktion}\ndo_git_update'
    return subprocess.run(["bash", "-c", skript], capture_output=True, text=True)


@pytest.fixture
def klon(tmp_path):
    """Ursprung mit beta (v1) und nightly (v2), dazu ein Klon auf beta."""
    quelle = tmp_path / "quelle"
    quelle.mkdir()
    _git("init", "-q", "-b", "beta", cwd=quelle)
    _git("config", "user.email", "t@t", cwd=quelle)
    _git("config", "user.name", "t", cwd=quelle)
    (quelle / "VERSION").write_text("1\n")
    _git("add", "VERSION", cwd=quelle)
    _git("commit", "-qm", "v1", cwd=quelle)
    _git("branch", "nightly", cwd=quelle)
    _git("checkout", "-q", "nightly", cwd=quelle)
    (quelle / "VERSION").write_text("2\n")
    _git("commit", "-qam", "v2", cwd=quelle)
    _git("checkout", "-q", "beta", cwd=quelle)
    ziel = tmp_path / "klon"
    _git("clone", "-q", str(quelle), str(ziel), cwd=tmp_path)
    return ziel


def test_auftrag_mit_dem_alten_namen_nightly_meint_beta(klon):
    """Den Auftrag schreibt das Gateway in data/. Der Zweig nightly wird nicht mehr gepflegt,
    und was erlaubt ist, entscheidet der Host."""
    r = _watcher_lauf(klon, "nightly")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (klon / "VERSION").read_text().strip() == "1" and "Beta v1" in r.stdout


def test_watcher_lehnt_unbekannten_kanal_ab(klon):
    r = _watcher_lauf(klon, "beta")
    assert r.returncode != 0 and "Unbekannter Kanal" in r.stdout
    assert (klon / "VERSION").read_text().strip() == "1"


# ── Erstinstallation und Release-Kanal: stand-auschecken.sh ──────────────────

@pytest.fixture
def mit_releases(tmp_path):
    """beta mit drei Ständen: v1.9.0, v1.10.0 (Tags) und ein unveröffentlichter.
    Die Reihenfolge der Tags ist absichtlich nicht alphabetisch (1.10 > 1.9)."""
    quelle = tmp_path / "quelle"
    quelle.mkdir()
    _git("init", "-q", "-b", "beta", cwd=quelle)
    _git("config", "user.email", "t@t", cwd=quelle)
    _git("config", "user.name", "t", cwd=quelle)
    for inhalt, tag in (("1.9.0", "v1.9.0"), ("1.10.0", "v1.10.0"), ("1.11.0-entw", None)):
        (quelle / "VERSION").write_text(inhalt + "\n")
        _git("add", "VERSION", cwd=quelle)
        _git("commit", "-qm", inhalt, cwd=quelle)
        if tag:
            _git("tag", tag, cwd=quelle)
    ziel = tmp_path / "klon"
    _git("clone", "-q", str(quelle), str(ziel), cwd=tmp_path)
    shutil.copy(WURZEL / "stand-auschecken.sh", ziel / "stand-auschecken.sh")
    return ziel


def _stand(repo, *args):
    return subprocess.run(["bash", str(repo / "stand-auschecken.sh"), *args],
                          capture_output=True, text=True)


def test_release_nimmt_das_hoechste_tag(mit_releases):
    r = _stand(mit_releases, "release")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (mit_releases / "VERSION").read_text().strip() == "1.10.0"   # nicht 1.9.0, nicht main


def test_release_nimmt_nie_eine_beta(mit_releases):
    _git("tag", "v1.11.0-beta.2", cwd=mit_releases)
    assert _stand(mit_releases, "release").returncode == 0
    assert (mit_releases / "VERSION").read_text().strip() == "1.10.0"


def _auf(repo, tag):
    _git("reset", "-q", "--hard", tag, cwd=repo)


@pytest.mark.parametrize("von, ziel, geht", [
    ("v1.9.0", "1.10.0", True),            # vorwärts
    ("v1.10.0", "1.10.0", True),           # dieselbe noch einmal
    ("origin/beta", "1.10.0", True),       # von einer Beta zurück auf das jüngste Release
    ("v1.10.0", "1.9.0", False),           # Stable → ältere Stable
    ("origin/beta", "1.9.0", False),       # auch nicht über den Umweg Beta
])
def test_release_mit_zielversion_nie_auf_eine_aeltere(mit_releases, von, ziel, geht):
    _auf(mit_releases, von)
    vorher = (mit_releases / "VERSION").read_text().strip()
    r = _stand(mit_releases, "release", ziel)
    assert (r.returncode == 0) is geht, r.stdout + r.stderr
    assert (mit_releases / "VERSION").read_text().strip() == (ziel if geht else vorher)
    assert geht or "älter als der laufende Stand" in r.stdout


@pytest.mark.parametrize("ziel", ["7.7.7", "1.11.0-beta.2", "1.10.0^{commit}", "1.10.0~1"])
def test_ziel_ist_nur_ein_vorhandenes_release(mit_releases, ziel):
    _git("tag", "v1.11.0-beta.2", cwd=mit_releases)
    r = _stand(mit_releases, "release", ziel)
    assert r.returncode != 0 and "nicht gefunden" in r.stdout


def test_host_und_oberflaeche_lassen_dieselben_ziele_zu(mit_releases, monkeypatch):
    tags = [{"version": "1.9.0"}, {"version": "1.10.0"}]
    import updater
    monkeypatch.setattr(updater._updater, "list_release_tags", lambda *a, **k: [dict(t) for t in tags])
    for von in ("v1.9.0", "v1.10.0", "origin/beta"):
        _auf(mit_releases, von)
        laufend = (mit_releases / "VERSION").read_text().strip().split("-")[0]
        angeboten = {z["version"] for z in updater.ziele(laufend)}
        for t in tags:
            _auf(mit_releases, von)
            if t["version"] in angeboten:
                assert _stand(mit_releases, "release", t["version"]).returncode == 0, (von, t)
            elif t["version"] != laufend:
                assert _stand(mit_releases, "release", t["version"]).returncode != 0, (von, t)


def test_watcher_reicht_die_zielversion_durch(mit_releases):
    _auf(mit_releases, "v1.9.0~0")
    funktion = subprocess.run(
        ["sed", "-n", "/^do_git_update()/,/^}/p", str(WURZEL / "update-watcher.sh")],
        capture_output=True, text=True, check=True).stdout
    skript = (f'REPO="{mit_releases}"\nCHANNEL=release\nTARGET_VERSION=1.10.0\n'
              f'{funktion}\ndo_git_update')
    r = subprocess.run(["bash", "-c", skript], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (mit_releases / "VERSION").read_text().strip() == "1.10.0"


# ── Besitzer: git läuft als root, der Ordner gehört dem Betreiber ─────────────

def _mit_fremdem_besitzer(repo, tmp_path, *args, ordner="4242:4343"):
    """Das ausführende Konto spielt root; der Ordner gehört laut `stat` einem anderen. `chown` wird mitgeschrieben."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    log = tmp_path / "chown.log"
    log.write_text("")
    (bin_ / "stat").write_text(f"#!/bin/sh\necho {ordner}\n")
    (bin_ / "chown").write_text(f'#!/bin/sh\nfor a in "$@"; do echo "$a" >> "{log}"; done\n')
    for f in bin_.iterdir():
        f.chmod(0o755)
    r = subprocess.run(["bash", str(repo / "stand-auschecken.sh"), *args], capture_output=True, text=True,
                       env={**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"})
    return r, log.read_text().splitlines()


@pytest.fixture
def mit_containerordnern(mit_releases):
    for o in ("data", "certs", "templates", "app/tief"):
        (mit_releases / o).mkdir(parents=True)
        (mit_releases / o / "mit leer.txt").write_text("x")
    _git("add", "templates", "app", cwd=mit_releases)
    _git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x", cwd=mit_releases)
    (mit_releases / "eigene-notiz.txt").write_text("nicht versioniert")
    return mit_releases


@pytest.mark.parametrize("args, code", [(["besitz"], 0), (["main"], 0), (["release", "7.7.7"], 1)])
def test_dateien_gehen_an_den_besitzer_des_ordners(mit_containerordnern, tmp_path, args, code):
    r, ziele = _mit_fremdem_besitzer(mit_containerordnern, tmp_path, *args)
    assert r.returncode == code, r.stdout + r.stderr              # der Abgleich ändert den Ausgang nie
    assert "WARNUNG: Besitzer" not in r.stdout
    assert "4242:4343" in ziele and "-h" in ziele                 # Verknüpfungen nicht folgen
    assert str(mit_containerordnern / ".git" / "HEAD") in ziele and "VERSION" in ziele
    assert not [z for z in ziele if z.startswith(("data", "certs", "templates", "eigene"))], ziele
    if args != ["main"]:                                          # main setzt den Zusatz-Commit zurück
        assert {"app", "app/tief", "app/tief/mit leer.txt"} <= set(ziele)


def test_eigener_ordner_bleibt_wie_er_ist(mit_containerordnern, tmp_path):
    r, ziele = _mit_fremdem_besitzer(mit_containerordnern, tmp_path, "besitz", ordner=f"{os.getuid()}:1")
    assert r.returncode == 0 and ziele == []


def test_update_dienst_gleicht_beim_start_an():
    """Bestehende Installationen: Der Dienst startet nach dem Update neu und repariert dann."""
    text = (WURZEL / "update-watcher.sh").read_text(encoding="utf-8")
    assert text.index('stand-auschecken.sh" besitz || true') < text.index("while true; do")
    assert 'exec "$0"' in text
    assert os.access(WURZEL / "update-watcher.sh", os.X_OK), "exec braucht das Ausführrecht"


def test_erstinstallation_startet_auf_dem_letzten_release():
    """cloud-init (Azure-Vorlage, Marketplace, azure-vm-setup.ps1): nach dem
    Klonen den Stand des Kanals Stabil auschecken — vor dem Bauen, und über
    das Skript im Repository, nicht mit eigener Regel."""
    text = (WURZEL / "deploy/azure/cloud-init.yaml").read_text(encoding="utf-8")
    klonen = text.index("git clone __REPO_URL__ /opt/exo-gateway")
    auschecken = text.index("bash /opt/exo-gateway/stand-auschecken.sh release")
    bauen = text.index("docker compose up -d --build")
    eigentum = text.index("chown -R __ADMIN_USER__:__ADMIN_USER__ /opt/exo-gateway")
    assert klonen < auschecken < eigentum < bauen
    assert "git tag" not in text and "sort -V" not in text      # keine zweite Regel


# ── Suche nach Updates ohne Verbindung: sagen, was zu tun ist ────────────────

@pytest.mark.parametrize("quelle, fehler, drin, nicht", [
    ("auto", "GitHub nicht erreichbar: [Errno 111] Connection refused", ("exogateway.zarenko.net", "Port 443", "läuft unverändert"), "Errno"),
    ("github", "GitHub nicht erreichbar: timed out", ("api.github.com", "„Automatisch“", "läuft unverändert"), "timed out"),
    ("auto", "GitHub: HTTP 403 rate limit exceeded", ("in einer Stunde",), "403"),
])
def test_fehler_bei_der_suche_ist_verstaendlich_und_steht_genau_im_protokoll(monkeypatch, caplog, quelle, fehler, drin, nicht):
    import updater
    monkeypatch.setattr(updater, "quelle", lambda: quelle)
    monkeypatch.setattr(updater._updater, "_github", lambda *a: {"ok": False, "error": fehler, "channel": "main"})
    monkeypatch.setattr(updater._updater, "_download_seite", lambda *a: {"ok": False, "error": "x"})
    text = updater.check_update("main", "1.19.0")["error"]
    assert all(t in text for t in drin) and nicht not in text, text
    assert fehler in caplog.text


def test_andere_fehler_bei_der_suche_bleiben_wie_sie_sind(monkeypatch):
    import updater
    monkeypatch.setattr(updater, "quelle", lambda: "github")
    monkeypatch.setattr(updater._updater, "_github", lambda *a: {"ok": False, "error": "GitHub: HTTP 500 Internal Server Error"})
    assert updater.check_update("main", "1.19.0")["error"] == "GitHub: HTTP 500 Internal Server Error"
