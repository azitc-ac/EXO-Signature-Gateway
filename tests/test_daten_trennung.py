"""Programm und Daten trennen (tools/daten_trennung.py), mit echtem git in einem Wegwerf-Ordner.

Fälle: Umzug abgebrochen und fortgesetzt, anderes Dateisystem, Ordner mit Fremdinhalt, Wechsel auf eine ältere Fassung
unter deren Update-Dienst (ein `reset --hard` auf einen Stand mit templates/.gitkeep, ohne dass jemand die Verweise
prüft). Maßstab „kein Datenverlust“: jede Datei liegt danach mit gleichem Inhalt und gleichen Rechten im Datenordner.
"""
import hashlib
import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("daten_trennung", WURZEL / "tools" / "daten_trennung.py")
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)

UMGEBUNG = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1"}


def git(repo, *a):
    r = subprocess.run(["git", "-C", str(repo), *a], env=UMGEBUNG, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r


def bestand(ordner: Path) -> dict:
    """Pfad → (Rechte, Prüfsumme) aller Dateien unter data/certs/templates — über Verweise hinweg."""
    aus = {}
    for n in dt.ORDNER:
        basis = ordner / n
        for p in sorted(basis.rglob("*")) if basis.exists() else []:
            if p.is_file() and p.name != ".gitkeep":
                aus[f"{n}/{p.relative_to(basis)}"] = (oct(p.stat().st_mode & 0o777), hashlib.sha256(p.read_bytes()).hexdigest())
    return aus


@pytest.fixture
def anlage(tmp_path, monkeypatch):
    """Installation wie bis 1.20.0: Stand A (templates/.gitkeep versioniert), Stand B (eine Programmdatei mehr),
    Daten in data/, certs/, templates/ im git-Ordner."""
    monkeypatch.setenv("HOME", str(tmp_path))
    repo = tmp_path / "exo-gateway"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / ".gitignore").write_text("certs/\ndata/\ntemplates/*\n!templates/.gitkeep\n/data\n/certs\n/templates\n")
    (repo / "templates").mkdir()
    (repo / "templates" / ".gitkeep").write_text("")
    (repo / "app.py").write_text("print('a')\n")
    git(repo, "add", "-A")
    git(repo, "add", "-f", "templates/.gitkeep")                 # versioniert wie im echten Repository
    git(repo, "commit", "-qm", "A")
    git(repo, "tag", "A")
    (repo / "neu.py").write_text("print('b')\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "B")
    git(repo, "tag", "B")
    (repo / "data").mkdir(mode=0o700)
    (repo / "data" / "settings.json").write_text('{"x": 1}')
    (repo / "data" / "settings.json").chmod(0o600)
    (repo / "data" / "mta").mkdir()
    (repo / "data" / "mta" / "queue").write_text("q")
    (repo / "certs").mkdir()
    (repo / "certs" / "key.pem").write_text("KEY")
    (repo / "certs" / "key.pem").chmod(0o600)
    (repo / "templates" / "vorlage.html").write_text("<p>Max Mustermann</p>")
    return repo


def test_umzug_alle_dateien_gleich_und_verweise(anlage):
    vorher = bestand(anlage)
    erg = dt.umziehen(anlage)
    assert erg["zustand"] == "getrennt", erg
    daten = dt.daten_von(anlage.resolve())
    for n in dt.ORDNER:
        assert (anlage / n).is_symlink() and os.readlink(anlage / n) == f"../{daten.name}/{n}"
        assert (daten / n).is_dir() and not (daten / n).is_symlink()
    assert bestand(anlage) == vorher
    assert bestand(daten.parent / daten.name) == vorher          # liegen wirklich dort, nicht nur über den Verweis
    assert not (daten / "templates" / ".gitkeep").exists()
    assert dt.umziehen(anlage)["zustand"] == "getrennt"          # zweiter Lauf: nichts mehr zu tun, nichts doppelt
    assert bestand(anlage) == vorher


@pytest.mark.parametrize("abbruch_bei", list(dt.ORDNER))
def test_abgebrochener_umzug_wird_fortgesetzt(anlage, abbruch_bei):
    vorher = bestand(anlage)

    class Abbruch(Exception):
        pass

    def abbrechen(name):
        if name == abbruch_bei:
            raise Abbruch("Dienst beendet")
    with pytest.raises(Abbruch):
        dt.umziehen(anlage, _nach_verschieben=abbrechen)
    assert not (anlage / abbruch_bei).exists(), "Lage nach dem Abbruch: verschoben, Verweis fehlt"
    assert dt.stand(anlage)["zustand"] == "offen"
    erg = dt.umziehen(anlage)
    assert erg["zustand"] == "getrennt", erg
    assert bestand(anlage) == vorher


def test_anderes_dateisystem_verschiebt_nichts(anlage, monkeypatch):
    vorher = bestand(anlage)
    echt = dt._geraet
    monkeypatch.setattr(dt, "_geraet", lambda p: echt(p) + (1 if Path(p) == anlage.resolve().parent else 0))
    erg = dt.umziehen(anlage)
    assert erg["zustand"] == "blockiert" and "anderen Dateisystem" in erg["text"]
    for n in dt.ORDNER:
        assert (anlage / n).is_dir() and not (anlage / n).is_symlink()
    assert not dt.daten_von(anlage.resolve()).exists()
    assert bestand(anlage) == vorher


def test_ziel_mit_fremdinhalt_wird_nicht_ueberschrieben(anlage):
    vorher = bestand(anlage)
    daten = dt.daten_von(anlage.resolve())
    (daten / "certs").mkdir(parents=True)
    (daten / "certs" / "fremd.pem").write_text("FREMD")
    erg = dt.umziehen(anlage)
    assert erg["zustand"] == "blockiert" and "beide Dateien" in erg["text"]
    assert bestand(anlage) == vorher                             # nichts verschoben, auch data/ nicht
    assert (daten / "certs" / "fremd.pem").read_text() == "FREMD"
    assert not (daten / "data").exists()


def test_verweise_echter_ordner_mit_inhalt_bleibt_und_blockiert(anlage):
    dt.umziehen(anlage)
    vorher = bestand(anlage)
    (anlage / "templates").unlink()
    (anlage / "templates").mkdir()
    (anlage / "templates" / "von-hand.html").write_text("x")
    erg = dt.verweise(anlage)
    assert erg["zustand"] == "blockiert"
    assert (anlage / "templates" / "von-hand.html").read_text() == "x"
    assert bestand(dt.daten_von(anlage.resolve()).parent / dt.daten_von(anlage.resolve()).name) == vorher


def test_verweise_stellt_fehlenden_und_leeren_ordner_her(anlage):
    dt.umziehen(anlage)
    vorher = bestand(anlage)
    (anlage / "data").unlink()                                    # git clean -fd o. ä.
    (anlage / "templates").unlink()
    (anlage / "templates").mkdir()
    (anlage / "templates" / ".gitkeep").write_text("")           # git hat den Verweis durch den Platzhalter ersetzt
    erg = dt.verweise(anlage)
    assert erg["zustand"] == "getrennt", erg
    assert bestand(anlage) == vorher


def test_verweise_vor_dem_umzug_aendert_nichts(anlage):
    vorher = bestand(anlage)
    assert dt.verweise(anlage)["zustand"] == "offen"
    assert all((anlage / n).is_dir() and not (anlage / n).is_symlink() for n in dt.ORDNER)
    assert bestand(anlage) == vorher


def test_zurueck_unter_altem_dienst_reset_hard_haelt_den_verweis(anlage):
    """Nach „Zurück“ läuft der alte Dienst: nur `git reset --hard`, keine Prüfung der Verweise. Das sparse-checkout im
    Klon hält templates/.gitkeep draußen, also bleibt der Verweis — in beide Richtungen, mehrmals."""
    vorher = bestand(anlage)
    dt.umziehen(anlage)
    for ziel in ("A", "B", "A", "B", "A"):
        r = git(anlage, "reset", "--hard", ziel)
        assert "not uptodate" not in r.stderr, r.stderr
        for n in dt.ORDNER:
            assert (anlage / n).is_symlink(), (ziel, n)
        assert bestand(anlage) == vorher, ziel
        assert not (dt.daten_von(anlage.resolve()) / "templates" / ".gitkeep").exists()
    git(anlage, "checkout", "-qf", "B")
    assert (anlage / "templates").is_symlink()


def test_gegenprobe_ohne_sparse_ersetzt_reset_den_verweis(anlage, monkeypatch):
    """Rückbau: ohne sparse-checkout macht `reset --hard` auf einen Stand mit .gitkeep aus dem Verweis einen leeren
    Ordner — die Vorlagen wären für den Container weg. Belegt, dass der Test oben das sparse-checkout prüft."""
    monkeypatch.setattr(dt, "sparse_setzen", lambda repo: "")
    dt.umziehen(anlage)
    git(anlage, "rm", "-q", "--cached", "templates/.gitkeep")
    git(anlage, "commit", "-qm", "ohne gitkeep")
    git(anlage, "reset", "--hard", "A")
    assert not (anlage / "templates").is_symlink()


def test_eigenes_sparse_des_betreibers_bleibt_unberuehrt(anlage):
    git(anlage, "sparse-checkout", "init", "--cone")
    eigen = (anlage / ".git" / "info" / "sparse-checkout").read_text()
    erg = dt.umziehen(anlage)
    assert erg["zustand"] == "getrennt"
    assert any("eigenes sparse-checkout" in h for h in erg["hinweise"])
    assert (anlage / ".git" / "info" / "sparse-checkout").read_text() == eigen
    git(anlage, "reset", "--hard", "B")
    assert (anlage / "app.py").exists() and (anlage / "neu.py").exists()


def test_kommandozeile_json_und_exit(anlage):
    skript = WURZEL / "tools" / "daten_trennung.py"
    r = subprocess.run(["python3", "-I", str(skript), "umziehen", str(anlage)], capture_output=True, text=True, env=UMGEBUNG)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout.splitlines()[-1])["zustand"] == "getrennt"
    (anlage / "data").unlink()
    (anlage / "data").mkdir()
    (anlage / "data" / "x").write_text("1")
    r = subprocess.run(["python3", "-I", str(skript), "verweise", str(anlage)], capture_output=True, text=True, env=UMGEBUNG)
    assert r.returncode == 2 and json.loads(r.stdout.splitlines()[-1])["zustand"] == "blockiert"


def test_startzeile_bei_nicht_beschreibbarem_datenordner(tmp_path):
    import main
    ordner = tmp_path / "data"
    ordner.mkdir()
    assert main.datenordner_pruefen(str(ordner)) == ""
    ordner.chmod(0o500)
    try:
        satz = main.datenordner_pruefen(str(ordner))
    finally:
        ordner.chmod(0o700)
    assert "nicht beschreibbar" in satz and "Verweis data" in satz
    assert "fehlt" in main.datenordner_pruefen(str(tmp_path / "gibt-es-nicht"))


def test_abgelehnter_umzug_sperrt_keine_updates(anlage):
    """Fremdinhalt am Ziel: Der Umzug wird abgelehnt und hat nie begonnen. Dann darf „verweise“ nach dem Auschecken
    nicht blockieren, sonst käme kein Update mehr an."""
    daten = dt.daten_von(anlage.resolve())
    (daten / "data").mkdir(parents=True)
    (daten / "data" / "anderes.json").write_text("{}")
    assert dt.umziehen(anlage)["zustand"] == "blockiert"
    git(anlage, "reset", "-q", "--hard", "A")
    erg = dt.verweise(anlage)
    assert erg["zustand"] == "offen", erg
    assert (anlage / "data" / "settings.json").exists() and (daten / "data" / "anderes.json").exists()


def test_eingehaengtes_laufwerk_wird_nicht_verschoben(anlage, monkeypatch):
    """certs ist ein eigenes Laufwerk (laut mountinfo, auch bind auf demselben Dateisystem): nichts verschieben, auch
    data nicht. Ein rename scheiterte dort mit EBUSY, und data wäre dann schon umgezogen."""
    certs = os.path.realpath(anlage / "certs")
    monkeypatch.setattr(dt, "_einhaengepunkte", lambda: ["/", certs])
    vorher = bestand(anlage)
    erg = dt.umziehen(anlage, nur_pruefen=True)
    assert erg["zustand"] == "blockiert" and "eingehängtes Laufwerk" in erg["text"], erg
    assert dt.umziehen(anlage)["zustand"] == "blockiert"
    assert not any((anlage / n).is_symlink() for n in dt.ORDNER) and bestand(anlage) == vorher


def test_laufwerk_tiefer_in_data_wird_erkannt(anlage, monkeypatch):
    tief = os.path.realpath(anlage / "data" / "mta")
    monkeypatch.setattr(dt, "_einhaengepunkte", lambda: ["/", tief])
    assert dt.umziehen(anlage)["zustand"] == "blockiert"
    assert not (anlage / "data").is_symlink()


def test_rename_scheitert_mitten_im_umzug_updates_laufen(anlage, monkeypatch):
    """Scheitert das Verschieben des zweiten Ordners trotzdem (EBUSY), liegt certs noch im Programmordner und nur dort.
    Dann gilt der Ordner, und „verweise“ blockiert kein Update."""
    echt = os.rename

    def rename(a, b):
        if str(a).endswith("/certs"):
            raise OSError(16, "Device or resource busy")
        echt(a, b)
    monkeypatch.setattr(dt.os, "rename", rename)
    with pytest.raises(OSError):
        dt.umziehen(anlage)
    monkeypatch.setattr(dt.os, "rename", echt)
    assert (anlage / "data").is_symlink() and not (anlage / "certs").is_symlink()
    assert dt.verweise(anlage)["zustand"] != "blockiert"
    assert dt.umziehen(anlage)["zustand"] == "getrennt"
    assert (anlage / "certs" / "key.pem").read_text() == "KEY"


def test_sparse_abbruch_vor_read_tree_wird_nachgeholt(anlage):
    """Brach ein Lauf zwischen git config und read-tree ab, steht templates/.gitkeep ohne skip-worktree im Index."""
    datei = anlage / ".git" / "info" / "sparse-checkout"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(dt.SPARSE_INHALT)
    git(anlage, "config", "core.sparseCheckout", "true")
    assert git(anlage, "ls-files", "-v", "templates/.gitkeep").stdout.startswith("H ")
    assert dt.umziehen(anlage)["zustand"] == "getrennt"
    assert git(anlage, "ls-files", "-v", "templates/.gitkeep").stdout.startswith("S "), "read-tree nicht nachgeholt"
    git(anlage, "reset", "-q", "--hard", "A")
    assert (anlage / "templates").is_symlink()


@pytest.mark.parametrize("name", list(dt.ORDNER))
def test_datei_statt_ordner_wird_nicht_ersetzt(anlage, name):
    import shutil
    shutil.rmtree(anlage / name)
    (anlage / name).write_text("wichtig")
    erg = dt.umziehen(anlage)
    assert erg["zustand"] == "blockiert", erg
    assert (anlage / name).read_text() == "wichtig"


def test_neuer_klon_neben_vorhandenen_daten_bekommt_die_verweise(anlage, tmp_path):
    """Programmordner gelöscht und neu geklont: kein Merker, keine Verweise, templates nur mit .gitkeep. „verweise“
    legt alle drei an, sparse vorher, damit reset --hard den Verweis auf templates hält."""
    import shutil
    vorher = bestand(anlage)
    assert dt.umziehen(anlage)["zustand"] == "getrennt"
    quelle = tmp_path / "quelle.git"
    git(tmp_path, "clone", "-q", "--bare", str(anlage), str(quelle))
    shutil.rmtree(anlage)
    git(tmp_path, "clone", "-q", str(quelle), str(anlage))
    assert not (anlage / "data").exists() and (anlage / "templates" / ".gitkeep").exists()
    erg = dt.verweise(anlage)
    assert erg["zustand"] == "getrennt", erg
    assert bestand(anlage) == vorher
    git(anlage, "reset", "-q", "--hard", "origin/HEAD")
    git(anlage, "checkout", "-q", "-f", "A")
    assert all((anlage / n).is_symlink() for n in dt.ORDNER) and bestand(anlage) == vorher


def test_neuer_klon_leerer_ziel_ordner_wird_nicht_verlinkt(anlage):
    """Ohne Merker: templates mit nur .gitkeep und leerem Ziel bleibt (nichts, worauf es sich lohnt zu zeigen)."""
    daten = dt.daten_von(anlage.resolve())
    (daten / "templates").mkdir(parents=True)
    (anlage / "templates" / "vorlage.html").unlink()
    assert dt.verweise(anlage)["zustand"] == "offen"
    assert not (anlage / "templates").is_symlink()


def test_programmordner_selbst_eingehaengt(anlage, monkeypatch):
    monkeypatch.setattr(dt, "_einhaengepunkte", lambda: ["/", os.path.realpath(anlage)])
    vorher = bestand(anlage)
    erg = dt.umziehen(anlage)
    assert erg["zustand"] == "blockiert" and "selbst ein eingehängtes Laufwerk" in erg["text"], erg
    assert not any((anlage / n).is_symlink() for n in dt.ORDNER) and bestand(anlage) == vorher
    assert not (anlage / ".git" / dt.BEGONNEN).exists()


def test_anlage_mit_daten_und_alter_kopie_daneben_zwei_updates(anlage):
    """data/ mit Inhalt, templates nur .gitkeep, daneben eine alte Handkopie von data und templates. Der Umzug lehnt ab;
    zwei Updates hintereinander dürfen weder templates auf die alte Kopie zeigen lassen noch danach blockieren."""
    (anlage / "templates" / "vorlage.html").unlink()
    daten = dt.daten_von(anlage.resolve())
    for n, datei in (("data", "settings.json"), ("templates", "alt.html")):
        (daten / n).mkdir(parents=True)
        (daten / n / datei).write_text("alt")
    vorher = bestand(anlage)
    assert dt.umziehen(anlage)["zustand"] == "blockiert"
    for stand_ in ("A", "B"):                                   # zwei Updates: Auschecken, dann „verweise“
        git(anlage, "reset", "-q", "--hard", stand_)
        erg = dt.verweise(anlage)
        assert erg["zustand"] == "offen", (stand_, erg)
        assert not any((anlage / n).is_symlink() for n in dt.ORDNER), stand_
    assert bestand(anlage) == vorher and not (anlage / "templates" / "alt.html").exists()
