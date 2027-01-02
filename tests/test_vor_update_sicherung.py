"""Sicherung vor dem Update und Rückspielen ohne laufendes Gateway (tools/vor_update_sicherung.py).

Nachgebaut: eine Installation mit getrennten Daten (<Ordner>-daten, Verweise im git-Ordner), zwei Stände in git, docker
als Skript, das seine Aufrufe mitschreibt. Echt: tar, gzip, git, die Zuordnung aus tools/vor_update_zuordnung.txt.
"""
import json
import os
import re
import subprocess
import sys
import tarfile
import time
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import vor_update_sicherung as vs  # noqa: E402

GEHEIM = ["CLIENT_SECRET", "ADMIN_PASSWORD_HASH"]


@pytest.fixture
def anlage(tmp_path, monkeypatch):
    gw, daten = tmp_path / "gw", tmp_path / "gw-daten"
    for d in (gw, daten / "data", daten / "certs", daten / "templates"):
        d.mkdir(parents=True)
    umg = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "HOME": str(tmp_path)}

    def git(*a):
        return subprocess.run(["git", "-C", str(gw), *a], env=umg, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "main")
    (gw / ".gitignore").write_text("data\ncerts\ntemplates\n.env\n")
    commits = []
    for v in ("1.5.0", "1.6.0"):
        (gw / "VERSION").write_text(v + "\n")
        git("add", "-A"), git("commit", "-qm", v)
        commits.append(git("rev-parse", "HEAD"))
    for r in ("data", "certs", "templates"):
        (gw / r).symlink_to(f"../gw-daten/{r}")
    (gw / ".env").write_text("WEBUI_PASSWORD=x\n")
    d = daten / "data"
    (d / "settings.json").write_text(json.dumps({"SIGNATUR_AN": True, "CLIENT_SECRET": "alt-geheim", "ADMIN_PASSWORD_HASH": "h1"}))
    (d / "geheimnis_namen.json").write_text(json.dumps(GEHEIM))
    (d / "relay_hosts.db").write_bytes(b"geraete-alt")
    for n in ("held_mails", "notbetrieb", "logs", "le-config", "mta/log", "smime/max_firma.at"):
        (d / n).mkdir(parents=True)
    (d / "held_mails" / "a.eml").write_text("zurueckgehalten-alt")
    (d / "notbetrieb" / "schatten.db").write_bytes(b"x" * 1000)
    (d / "logs" / "gateway.log").write_text("protokoll")
    (d / "le-config" / "konto").write_text("le")
    (d / "mta" / "main.cf").write_text("cf-alt")
    (d / "mta" / "log" / "mail.log").write_text("zustellung")
    (d / "smime" / "max_firma.at" / "key.pem").write_text("schluessel-alt")
    (d / "mailbox_health.db").write_bytes(b"h")
    (d / "mail_audit.db").write_bytes(b"audit-alt")
    import sqlite3
    db = sqlite3.connect(d / "portal.db")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE abruf (id INTEGER PRIMARY KEY, wer TEXT)")
    db.executemany("INSERT INTO abruf (wer) VALUES (?)", [(f"max{i}@firma.at",) for i in range(500)])
    db.commit()
    db.execute("INSERT INTO abruf (wer) VALUES ('erst im wal')")
    db.commit()
    (daten / "templates" / "standard.html").write_text("<p>alt</p>")
    (daten / "certs" / "web.pem").write_text("cert")
    log = tmp_path / "docker.log"
    docker = tmp_path / "docker"
    docker.write_text(f"""#!/bin/sh
echo "$*" >> {log}
case "$*" in
  "compose ps -q signature-gateway") echo cid-gw ;;
  "compose ps -q mta") echo cid-mta ;;
  "inspect -f {{{{.Image}}}} cid-gw") echo sha256:heute-gw ;;
  "inspect -f {{{{.Image}}}} cid-mta") echo sha256:heute-mta ;;
  "compose up"*) [ ! -f {tmp_path}/up_scheitert ] || exit 1 ;;
esac
""")
    docker.chmod(0o755)
    monkeypatch.setenv("DOCKER", str(docker))
    monkeypatch.setenv("UPDATE_DIENST_NEUSTART", f"echo dienst-neustart >> {log}")
    (gw / "stand-auschecken.sh").write_text(f'echo "besitz $1" >> {log}\n')

    class A:
        pass
    a = A()
    a.gw, a.daten, a.d, a.commits, a.git, a.log, a.db = gw, daten, d, commits, git, log, db
    a.aufrufe = lambda: log.read_text() if log.exists() else ""
    return a


def _inhalt(datei: Path) -> dict[str, tarfile.TarInfo]:
    with tarfile.open(datei, "r:gz") as t:
        return {m.name: m for m in t}


def test_sicherung_nur_das_noetige_mit_rechten_und_pruefsumme(anlage):
    b = vs.sichern(anlage.gw, "1.6.0", anlage.commits[1], "main", "1.7.0-beta.1")
    datei = vs.ablage(anlage.gw) / b["datei"]
    namen = _inhalt(datei)
    for soll in ("data/settings.json", "data/held_mails/a.eml", "data/mta/main.cf", "data/smime/max_firma.at/key.pem",
                 "templates/standard.html", "certs/web.pem", ".env", "data/portal.db"):
        assert soll in namen, soll
    for nicht in ("data/notbetrieb", "data/logs/gateway.log", "data/le-config/konto", "data/mta/log/mail.log", "data/mailbox_health.db",
                  "data/mail_audit.db", "data/portal.db-wal", "data/portal.db-shm"):
        assert not any(n == nicht or n.startswith(nicht + "/") for n in namen), nicht
    assert oct(datei.stat().st_mode & 0o777) == "0o600" and oct(vs.ablage(anlage.gw).stat().st_mode & 0o777) == "0o700"
    assert namen["data/settings.json"].uid == anlage.d.joinpath("settings.json").stat().st_uid, "Besitzer bleibt im Archiv"
    assert b["sha256"] == vs._sha256(datei) and b["commit"] == anlage.commits[1] and b["eintraege"] == len(namen)
    assert not list(vs.ablage(anlage.gw).glob("*.teil"))


def test_zu_wenig_platz_sagt_wie_viel_und_schreibt_nichts(anlage, monkeypatch):
    class Voll:
        f_bavail, f_frsize = 10, 4096
    monkeypatch.setattr(vs.os, "statvfs", lambda p: Voll)
    with pytest.raises(vs.Abbruch, match=r"fehlen \d+ MB .*frei 0 MB, nötig \d+ MB"):
        vs.sichern(anlage.gw, "1.6.0", anlage.commits[1], "main")
    assert not vs._liste(anlage.gw)


def test_ohne_schreibrecht_abbruch_vor_allem(anlage, monkeypatch):
    echt = Path.write_bytes

    def verweigert(self, *a, **k):
        if self.name.startswith(".probe-"):
            raise PermissionError(13, "Permission denied")
        return echt(self, *a, **k)
    monkeypatch.setattr(Path, "write_bytes", verweigert)
    with pytest.raises(vs.Abbruch, match="lässt sich nicht schreiben"):
        vs.vorpruefen(anlage.gw)


def test_aufraeumen_drei_und_dreissig_tage_neueste_bleibt(anlage):
    o = vs.ablage(anlage.gw)
    o.mkdir(mode=0o700)
    jetzt = time.time()

    def lege(tage_alt):
        z = time.strftime("%Y%m%d-%H%M%S", time.localtime(jetzt - tage_alt * 86400))
        p = o / f"vor-update-1.6.0-{z}.tar.gz"
        p.write_bytes(b"x")
        vs._begleit(p).write_text("{}")
        return p
    neu, a1, a2, a3 = lege(1), lege(2), lege(3), lege(4)
    fremd = o / "meine-eigene.tar.gz"
    fremd.write_bytes(b"f")
    (o / (a1.name + ".teil")).write_bytes(b"rest")
    vs.aufraeumen(anlage.gw, jetzt)
    assert sorted(p.name for p in vs._liste(anlage.gw)) == sorted([neu.name, a1.name, a2.name]) and fremd.exists()
    assert not list(o.glob("*.teil")) and not vs._begleit(a3).exists()
    # älter als die Frist: weg, außer der neuesten
    for p in list(o.glob("vor-update-*")):
        p.unlink()
    alt_neueste, alt = lege(40), lege(45)
    vs.aufraeumen(anlage.gw, jetzt)
    assert [p.name for p in vs._liste(anlage.gw)] == [alt_neueste.name] and not alt.exists()
    assert (vs.HALTEN, vs.FRIST_TAGE) == (3, 30)


def _nach_der_sicherung(anlage):
    """Sicherung auf 1.5.0, danach das Update auf 1.6.0 und Betrieb: alles, was seither geschah."""
    anlage.git("reset", "-q", "--hard", anlage.commits[0])
    b = vs.sichern(anlage.gw, "1.5.0", anlage.commits[0], "release", "1.6.0")
    anlage.git("reset", "-q", "--hard", anlage.commits[1])
    time.sleep(1.1)
    d = anlage.d
    (d / "settings.json").write_text(json.dumps({"SIGNATUR_AN": False, "NEU_IN_16": 1, "CLIENT_SECRET": "neu-geheim",
                                                 "ADMIN_PASSWORD_HASH": "h2"}))
    (d / "geheimnis_namen.json").write_text(json.dumps(GEHEIM + ["NEU_GEHEIM"]))
    (d / "relay_hosts.db").write_bytes(b"geraete-neu")
    (d / "held_mails" / "a.eml").unlink()                          # seither zugestellt
    (d / "held_mails" / "b.eml").write_text("neu zurueckgehalten")
    (d / "smime" / "max_firma.at" / "key2.pem").write_text("bezahlt")
    (d / "notbetrieb" / "schatten.db").write_bytes(b"y" * 1000)
    (d / "mail_audit.db").write_bytes(b"audit-neu")
    (d / "mta" / "main.cf").write_text("cf-neu")
    (anlage.daten / "templates" / "standard.html").write_text("<p>neu</p>")
    return b


def test_zurueckspielen_einstellungen_alt_alles_andere_von_heute(anlage):
    b = _nach_der_sicherung(anlage)
    s = vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    d = anlage.d
    einst = json.loads((d / "settings.json").read_text())
    assert einst["SIGNATUR_AN"] is True and "NEU_IN_16" not in einst, "Einstellungen aus der Sicherung"
    assert einst["CLIENT_SECRET"] == "neu-geheim" and einst["ADMIN_PASSWORD_HASH"] == "h2", "Geheimnisse von heute"
    assert (d / "relay_hosts.db").read_bytes() == b"geraete-alt"
    assert (anlage.daten / "templates" / "standard.html").read_text() == "<p>alt</p>"
    assert sorted(p.name for p in (d / "held_mails").iterdir()) == ["b.eml"], "kein Zugestelltes doppelt, nichts Neues verloren"
    assert (d / "smime" / "max_firma.at" / "key2.pem").read_text() == "bezahlt"
    assert (d / "notbetrieb" / "schatten.db").read_bytes() == b"y" * 1000 and (d / "logs" / "gateway.log").exists()
    assert (d / "le-config" / "konto").exists() and (d / "mta" / "log" / "mail.log").exists()
    assert (d / "mail_audit.db").read_bytes() == b"audit-neu" and (d / "mta" / "main.cf").read_text() == "cf-neu"
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[0], "Code auf dem Stand der Sicherung"
    vorher = anlage.daten / f"data.vor-zurueck-{s['zeit']}"
    assert json.loads((vorher / "settings.json").read_text())["NEU_IN_16"] == 1, "der heutige Bestand bleibt liegen"
    assert "stop" in anlage.aufrufe() and "up -d --build" in anlage.aufrufe()
    assert (anlage.gw / "data").is_symlink(), "die Verweise bleiben"


def test_geheimnis_nur_in_einer_liste_kommt_trotzdem_von_heute(anlage):
    b = _nach_der_sicherung(anlage)
    d = anlage.d
    (d / "settings.json").write_text(json.dumps({"SIGNATUR_AN": False, "CLIENT_SECRET": "neu-geheim", "ADMIN_PASSWORD_HASH": "h2"}))
    (d / "geheimnis_namen.json").write_text(json.dumps(["ADMIN_PASSWORD_HASH"]))     # heutige Fassung kennt CLIENT_SECRET nicht
    vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert json.loads((d / "settings.json").read_text())["CLIENT_SECRET"] == "neu-geheim"


def test_ohne_liste_der_geheimnisse_wird_nicht_zusammengefuehrt(anlage):
    (anlage.d / "geheimnis_namen.json").unlink()
    b = _nach_der_sicherung(anlage)
    (anlage.d / "geheimnis_namen.json").unlink()
    with pytest.raises(vs.Abbruch, match="weder heute noch in der Sicherung"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert json.loads((anlage.d / "settings.json").read_text())["NEU_IN_16"] == 1
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[1]


def test_vorher_sagen_was_passiert_und_ohne_ja_nichts(anlage, capsys):
    b = _nach_der_sicherung(anlage)
    with pytest.raises(vs.Abbruch, match="Nicht bestätigt"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=False, fortsetzen=False, heute=False, frage=lambda _: "ja")
    text = capsys.readouterr().out
    assert "von v1.6.0 auf v1.5.0" in text and "data/settings.json" in text and "data/relay_hosts.db" in text
    assert "templates/standard.html" in text and "held_mails" not in text.split("verloren:")[1].split(".\n")[0]
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[1] and "stop" not in anlage.aufrufe()
    assert json.loads((anlage.d / "settings.json").read_text())["NEU_IN_16"] == 1
    assert not list(vs.ablage(anlage.gw).glob("zurueck-*")), "der Stapel ist wieder weg"


def test_veraenderte_sicherung_wird_nicht_zurueckgespielt(anlage):
    b = _nach_der_sicherung(anlage)
    datei = vs.ablage(anlage.gw) / b["datei"]
    inhalt = bytearray(datei.read_bytes())
    inhalt[-30] ^= 1
    datei.write_bytes(bytes(inhalt))
    with pytest.raises(vs.Abbruch, match="Prüfsumme"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[1] and "stop" not in anlage.aufrufe()


@pytest.mark.parametrize("name", ["../weg", "/etc/x", "anders/x"])
def test_unzulaessige_eintraege_werden_nicht_entpackt(tmp_path, name):
    archiv = tmp_path / "a.tar.gz"
    quelle = tmp_path / "f"
    quelle.write_text("x")
    with tarfile.open(archiv, "w:gz") as t:
        t.add(quelle, arcname=name)
    with tarfile.open(archiv, "r:gz") as t, pytest.raises(vs.Abbruch, match="unzulässig"):
        for m in t:
            vs._eintrag_pruefen(m)
    with pytest.raises(vs.Abbruch, match="unzulässig"):
        vs._pruefen_archiv(archiv)                  # dieselbe Regel schon beim Prüfen nach dem Sichern


def test_abbruch_beim_umschalten_fortsetzen_oder_zurueck_auf_heute(anlage, monkeypatch):
    b = _nach_der_sicherung(anlage)
    echt = os.rename

    def bricht(a, z):
        if Path(a).name == "data" and Path(a).parent.name.startswith(".zurueck-"):
            raise KeyboardInterrupt("Strom weg")    # heute → .vor-zurueck ging, der Stapel kommt nicht mehr an seinen Platz
        return echt(a, z)
    monkeypatch.setattr(vs.os, "rename", bricht)
    with pytest.raises(KeyboardInterrupt):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    monkeypatch.setattr(vs.os, "rename", echt)
    assert not anlage.d.exists(), "genau der Zustand mitten im Umschalten"
    with pytest.raises(vs.Abbruch, match="unterbrochen"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    vs.zurueckspielen(anlage.gw, None, ja=True, fortsetzen=True, heute=False)
    assert json.loads((anlage.d / "settings.json").read_text())["SIGNATUR_AN"] is True
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[0] and "up -d" in anlage.aufrufe()


def test_abbruch_und_zurueck_auf_heute(anlage, monkeypatch):
    b = _nach_der_sicherung(anlage)
    echt = os.rename

    def bricht(a, z):
        if Path(a).name == "data" and Path(a).parent.name.startswith(".zurueck-"):
            raise KeyboardInterrupt("Strom weg")    # heute → .vor-zurueck ging, der Stapel kommt nicht mehr an seinen Platz
        return echt(a, z)
    monkeypatch.setattr(vs.os, "rename", bricht)
    with pytest.raises(KeyboardInterrupt):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    monkeypatch.setattr(vs.os, "rename", echt)
    s = vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    assert s["heute"] and json.loads((anlage.d / "settings.json").read_text())["NEU_IN_16"] == 1
    assert sorted(p.name for p in (anlage.d / "held_mails").iterdir()) == ["b.eml"]
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[1]
    # verschoben, nicht kopiert, und wieder an seinem Platz
    assert (anlage.d / "logs" / "gateway.log").read_text() == "protokoll"
    assert (anlage.d / "mail_audit.db").read_bytes() == b"audit-neu"
    assert (anlage.d / "notbetrieb" / "schatten.db").read_bytes() == b"y" * 1000


def test_nie_leere_daten_starten(anlage, monkeypatch):
    b = _nach_der_sicherung(anlage)
    echt = vs._uebernehmen

    def leert(repo, stapel, plan, stand):
        erg = echt(repo, stapel, plan, stand)
        for p in (stapel / "data").iterdir():
            (vs.shutil.rmtree if p.is_dir() else Path.unlink)(p)
        return erg
    monkeypatch.setattr(vs, "_uebernehmen", leert)
    with pytest.raises(vs.Abbruch, match="leer"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert "up -d" not in anlage.aufrufe()


# ── Zuordnung: vollständig und im Einklang mit dem Backup der Anwendung ─────────────────────────────────────────────────

def _pfade_im_code() -> set[str]:
    erg = set()
    for p in (REPO / "app").rglob("*.py"):
        for m in re.finditer(r'(?:DATA_DIR|DATEN|data_dir)\)?\s*/\s*"([A-Za-z0-9_.-]+)"', p.read_text(encoding="utf-8")):
            erg.add(m.group(1))
    return erg


def test_jeder_pfad_unter_data_ist_zugeordnet():
    zu = vs.zuordnung()
    fehlt = sorted(n for n in _pfade_im_code() if f"data/{n}" not in zu)
    assert not fehlt, f"in tools/vor_update_zuordnung.txt einordnen: {fehlt}"
    assert len(_pfade_im_code()) > 50, "die Suche im Code findet nichts mehr"


def test_held_mails_und_schluessel_kommen_von_heute():
    zu = vs.zuordnung()
    for p in ("data/held_mails", "data/smime", "data/acme", "data/hub_orders", "data/eingang_schutz.json", "data/portal",
              "data/mta", "data/auth.pfx", "data/sitzungen_beendet.json", "data/legal_consent.db"):
        assert vs.herkunft_von(p, zu) == "heute", p
    assert vs.herkunft_von("data/hub_orders/ca_mails/x.json", zu) == "heute"
    assert vs.herkunft_von("data/mta/log/mail.log", zu) == "nicht_gesichert"
    assert vs.herkunft_von("data/ganz_neu.json", zu) == "heute", "Unbekanntes geht nie verloren"
    assert vs.herkunft_von("data/settings.json", zu) == "einstellungen"


def test_ausgeschlossenes_wie_im_backup_der_anwendung():
    sys.path.insert(0, str(REPO / "app"))
    import backup_manager as bm
    zu = vs.zuordnung()
    for n in bm._EXCLUDE_DATA_SUBDIRS:
        assert zu.get(f"data/{n}", ("",))[0] == "nicht_gesichert", n
    for t in bm._EXCLUDE_DATA_PFADE:
        assert zu.get("data/" + "/".join(t), ("",))[0] == "nicht_gesichert", t
    for n in bm.NICHT_GESICHERTE_DATENBANKEN:
        assert zu.get(f"data/{n}", ("",))[0] == "nicht_gesichert", n
    # bewusst anders als im Backup der Anwendung: Die Sicherung verlässt den Host nicht
    assert zu["data/sicherung.json"][0] == "heute"
    # settings.bak trägt alle, auch seither gelöschte Geheimnisse: nie aus der Sicherung zurück
    assert zu["data/settings.bak"][0] == "heute"


def test_anwendung_legt_die_namen_der_geheimnisse_ab():
    sys.path.insert(0, str(REPO / "app"))
    import settings_store
    quelle = (REPO / "app" / "main.py").read_text(encoding="utf-8")
    assert "settings_store.GEHEIMNIS_NAMEN" in quelle and "sorted(settings_store.SECRET_KEYS)" in quelle
    assert Path(vs.GEHEIM_LISTE).name == settings_store.GEHEIMNIS_NAMEN
    assert set(settings_store.DNS01_GEHEIM) <= set(settings_store.SECRET_KEYS)



def test_datenbank_stimmig_samt_wal_und_ohne_begleitdateien(anlage, tmp_path):
    assert (anlage.d / "portal.db-wal").exists(), "Voraussetzung: der letzte Eintrag steht noch in der WAL"
    b = vs.sichern(anlage.gw, "1.6.0", anlage.commits[1], "main")
    with tarfile.open(vs.ablage(anlage.gw) / b["datei"], "r:gz") as t:
        t.extract("data/portal.db", tmp_path / "aus", filter="tar") if hasattr(tarfile, "tar_filter") else t.extract("data/portal.db", tmp_path / "aus")
    import sqlite3
    k = sqlite3.connect(tmp_path / "aus" / "data" / "portal.db")
    assert k.execute("SELECT count(*) FROM abruf").fetchone()[0] == 501
    assert k.execute("SELECT wer FROM abruf ORDER BY id DESC LIMIT 1").fetchone()[0] == "erst im wal"
    anlage.db.execute("INSERT INTO abruf (wer) VALUES ('danach')")
    anlage.db.commit()                                   # die Anwendung schreibt danach weiter


def _sperre_halten(db: Path, sekunden: float) -> subprocess.Popen:
    """Exklusive Sperre in einem EIGENEN Prozess, wie der Container sie hält. Im Testprozess selbst ginge das nicht:
    Jedes close() einer Datei gibt unter POSIX alle fcntl-Sperren des Prozesses auf diese Datei frei."""
    p = subprocess.Popen([sys.executable, "-I", "-c", (
        "import sqlite3, sys, time\n"
        "k = sqlite3.connect(sys.argv[1], isolation_level=None)\n"
        "k.execute('BEGIN EXCLUSIVE'); print('gesperrt', flush=True)\n"
        "time.sleep(float(sys.argv[2])); k.execute('COMMIT')\n"), str(db), str(sekunden)],
        stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "gesperrt"
    return p


def test_gesperrte_datenbank_wird_wiederholt_und_sonst_mit_grund_abgelehnt(anlage, monkeypatch):
    import sqlite3
    import time
    monkeypatch.setattr(vs, "DB_FRIST_S", 0.2)
    db = anlage.d / "smime_optionen.db"
    db.unlink(missing_ok=True)
    k = sqlite3.connect(db)
    k.execute("CREATE TABLE o (k TEXT)")
    k.commit()
    k.close()
    halter = _sperre_halten(db, 1.5)                    # ohne WAL: Schreiber hält alles
    t0 = time.monotonic()
    b = vs.sichern(anlage.gw, "1.6.0", anlage.commits[1], "main")        # wartet, versucht neu, gelingt
    halter.wait(10)
    assert time.monotonic() - t0 >= 1.4, "die Sicherung muss auf die Sperre gewartet haben"
    assert "data/smime_optionen.db" in _inhalt(vs.ablage(anlage.gw) / b["datei"])
    monkeypatch.setattr(vs, "DB_VERSUCHE", 2)
    halter = _sperre_halten(db, 8)
    try:
        t0 = time.monotonic()
        with pytest.raises(vs.Abbruch, match=r"smime_optionen.db ließ sich nicht sichern \(.*locked"):
            vs.sichern(anlage.gw, "1.6.0", anlage.commits[1], "main")
        assert time.monotonic() - t0 < 7, "mit Frist abgebrochen, nicht endlos gewartet"
    finally:
        halter.kill()
        halter.wait(10)
    assert len(vs._liste(anlage.gw)) == 1 and not list(vs.ablage(anlage.gw).glob("*.teil"))
    assert not list((anlage.gw / ".git").glob("vor-update-stapel-*")), "der Stapel ist weg"


def test_kopie_als_root_mit_den_rechten_des_besitzers(tmp_path, monkeypatch):
    """Läuft das Werkzeug als root, startet es die Kopie mit UID/GID des Besitzers der Datei, ohne Zusatzgruppen.
    (SQLite übergibt als root angelegte -wal/-shm zwar selbst an den Besitzer; die Senkung gilt unabhängig davon.)"""
    import sqlite3
    db = tmp_path / "x.db"
    k = sqlite3.connect(db)
    k.execute("CREATE TABLE t (a)")
    k.commit()
    k.close()
    gesehen = {}
    echt = vs.subprocess.run

    def spion(befehl, *a, **k):
        gesehen.update({n: k.get(n) for n in ("user", "group", "extra_groups")})
        return echt(befehl, *a, **{n: w for n, w in k.items() if n not in ("user", "group", "extra_groups")})
    monkeypatch.setattr(vs.subprocess, "run", spion)
    monkeypatch.setattr(vs.os, "geteuid", lambda: 0)
    monkeypatch.setattr(vs.os, "chown", lambda *a, **k: None)
    vs._db_kopieren(db, tmp_path / "st" / "x.db")
    st = db.stat()
    assert gesehen == {"user": st.st_uid, "group": st.st_gid, "extra_groups": []}


def test_geheimnis_seither_dazu_bleibt_seither_geloescht_kommt_nicht_wieder(anlage, capsys):
    b = _nach_der_sicherung(anlage)
    d = anlage.d
    (d / "settings.json").write_text(json.dumps({"SIGNATUR_AN": False, "ADMIN_PASSWORD_HASH": "h2", "NEU_GEHEIM": "frisch"}))
    vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    e = json.loads((d / "settings.json").read_text())
    assert e["NEU_GEHEIM"] == "frisch", "seither dazugekommen: bleibt"
    assert "CLIENT_SECRET" not in e, "seither gelöscht: kommt nicht wieder"
    assert e["SIGNATUR_AN"] is True and e["ADMIN_PASSWORD_HASH"] == "h2"
    aus = capsys.readouterr()
    for wert in ("frisch", "alt-geheim", "neu-geheim", "h1", "h2"):
        assert wert not in aus.out + aus.err, "kein Wert eines Geheimnisses in der Ausgabe"


def test_aus_sicherung_nur_ausdruecklich_mit_warnung(anlage, capsys):
    b = _nach_der_sicherung(anlage)
    vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False, aus_sicherung=["smime"])
    text = capsys.readouterr().out
    assert "AUS DER SICHERUNG statt von heute: data/smime" in text and "data/smime/max_firma.at/key2.pem" in text
    assert not (anlage.d / "smime" / "max_firma.at" / "key2.pem").exists()
    assert (anlage.d / "smime" / "max_firma.at" / "key.pem").read_text() == "schluessel-alt"
    assert sorted(p.name for p in (anlage.d / "held_mails").iterdir()) == ["b.eml"], "alles andere weiter von heute"


def test_unterwegs_aus_der_sicherung_nur_mit_zweiter_bestaetigung(anlage):
    b = _nach_der_sicherung(anlage)
    with pytest.raises(vs.Abbruch, match="held_mails aus der Sicherung nicht bestätigt .*--ja-unterwegs"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False, aus_sicherung=["held_mails"])
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[1] and "stop" not in anlage.aufrufe()
    antworten = iter(["JA", "ja"])
    with pytest.raises(vs.Abbruch, match="nicht bestätigt"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=False, fortsetzen=False, heute=False,
                          aus_sicherung=["held_mails"], frage=lambda _: next(antworten))
    vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False, aus_sicherung=["held_mails"],
                      ja_unterwegs=True)
    assert sorted(p.name for p in (anlage.d / "held_mails").iterdir()) == ["a.eml"]


@pytest.mark.parametrize("name, satz", [("mail_audit.db", "nicht in der Sicherung, es gilt immer"),
                                        ("settings.json", "ohnehin aus der Sicherung"), ("gibt_es_nicht", "nicht in dieser Sicherung")])
def test_aus_sicherung_nur_fuer_sinnvolle_eintraege(anlage, name, satz):
    b = _nach_der_sicherung(anlage)
    with pytest.raises(vs.Abbruch, match=satz):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False, aus_sicherung=[name])
    assert "stop" not in anlage.aufrufe() and not list(vs.ablage(anlage.gw).glob("zurueck-*"))


def test_dauerschreiber_haelt_die_sicherung_nicht_auf(anlage):
    """Normalbetrieb: Der Container schreibt laufend kleine Transaktionen (ohne WAL). Die Kopie kommt zwischen zwei
    Schreibvorgängen zum Zug und ist stimmig; der Schreiber läuft danach weiter."""
    import sqlite3
    import time
    db = anlage.d / "smime_optionen.db"
    db.unlink(missing_ok=True)
    k = sqlite3.connect(db)
    k.execute("CREATE TABLE o (n INTEGER)")
    k.commit()
    k.close()
    schreiber = subprocess.Popen([sys.executable, "-I", "-c", (
        "import sqlite3, sys, time\n"
        "k = sqlite3.connect(sys.argv[1], timeout=5)\n"
        "print('los', flush=True)\n"
        "for i in range(100000):\n"
        "    k.execute('INSERT INTO o VALUES (?)', (i,)); k.commit(); time.sleep(0.005)\n"), str(db)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert schreiber.stdout.readline().strip() == "los"
        time.sleep(0.3)
        t0 = time.monotonic()
        vs._db_kopieren(db, anlage.gw / ".git" / "st" / "o.db")
        dauer = time.monotonic() - t0
        time.sleep(0.3)
        assert schreiber.poll() is None, "der Schreiber darf nicht an einer Sperre gescheitert sein: " + schreiber.stderr.read()
    finally:
        schreiber.kill()
        schreiber.wait(10)
    assert dauer < vs.DB_FRIST_S, f"{dauer:.2f} s"
    n = sqlite3.connect(anlage.gw / ".git" / "st" / "o.db").execute("SELECT count(*), max(n) FROM o").fetchone()
    assert n[0] > 0 and n[0] == n[1] + 1, n


# ── Laufender Betrieb und Fehlerfälle ───────────────────────────────────────────────────────────

def test_verschwindende_und_schrumpfende_dateien_werden_uebersprungen(anlage, monkeypatch):
    echt, aufrufe = vs._ausgewaehlt, []

    def danach_zugestellt(repo, zu):
        erg = echt(repo, zu)
        aufrufe.append(1)
        if len(aufrufe) < 2:                                         # der erste Aufruf ist die Platzprüfung
            return erg
        (anlage.d / "held_mails" / "a.eml").unlink()                # zwischen Auswahl und Packen zugestellt
        (anlage.daten / "templates" / "standard.html").write_text("")  # kürzer geworden
        return erg
    monkeypatch.setattr(vs, "_ausgewaehlt", danach_zugestellt)
    b = vs.sichern(anlage.gw, "1.6.0", anlage.commits[1], "main")
    namen = _inhalt(vs.ablage(anlage.gw) / b["datei"])
    assert b["verschwunden"] == 1 and "data/held_mails/a.eml" not in namen
    assert namen["templates/standard.html"].size == 0 and b["eintraege"] == len(namen)


def test_sicherung_waehrend_dateien_kommen_und_gehen(anlage, capsys):
    """Ein eigener Prozess legt laufend Dateien an und löscht sie (Zustellung, atomare Schreiber)."""
    wirbel = subprocess.Popen([sys.executable, "-I", "-c", (
        "import os, sys, time\n"
        "d = sys.argv[1]\n"
        "print('los', flush=True)\n"
        "for i in range(1000000):\n"
        "    p = os.path.join(d, f'm{i % 50}.eml')\n"
        "    t = p + '.tmp'\n"
        "    open(t, 'w').write('x' * (i % 5000)); os.replace(t, p)\n"
        "    q = os.path.join(d, f'm{(i + 25) % 50}.eml')\n"
        "    os.path.exists(q) and os.unlink(q)\n"), str(anlage.d / "held_mails")], stdout=subprocess.PIPE, text=True)
    try:
        assert wirbel.stdout.readline().strip() == "los"
        for _ in range(3):
            assert vs.main(["sichern", str(anlage.gw), "1.6.0", anlage.commits[1], "main"]) == 0, capsys.readouterr().out
    finally:
        wirbel.kill()
        wirbel.wait(10)


def test_jeder_dateifehler_wird_ein_satz(anlage, monkeypatch, capsys):
    def voll(*a, **k):
        raise OSError(28, "No space left on device", "/opt/gw-sicherung/x.teil")
    monkeypatch.setattr(vs, "sichern", voll)
    assert vs.main(["sichern", str(anlage.gw), "1.6.0", anlage.commits[1], "main"]) == 1
    aus = capsys.readouterr()
    letzte = json.loads(aus.out.strip().splitlines()[-1])
    assert letzte["ok"] is False and letzte["text"].startswith("Die Sicherung vor dem Update ist gescheitert: No space left")
    assert "Traceback" not in aus.out + aus.err


def test_fifo_hardlink_und_verweis_nach_aussen(anlage, tmp_path):
    os.mkfifo(anlage.d / "rohr")
    os.link(anlage.d / "relay_hosts.db", anlage.d / "relay_hosts_kopie.db")
    (anlage.daten / "certs" / "le").symlink_to("/etc/letsencrypt/live/gw")
    (anlage.daten / "certs" / "innen").symlink_to("web.pem")
    b = vs.sichern(anlage.gw, "1.5.0", anlage.commits[0], "release")
    namen = _inhalt(vs.ablage(anlage.gw) / b["datei"])
    assert "data/rohr" not in namen and b["ausgelassen"] == ["data/rohr"]
    assert namen["data/relay_hosts_kopie.db"].isfile() and namen["data/relay_hosts.db"].isfile(), "Hardlink als Datei"
    assert "certs/le" not in namen and b["verweise_aussen"] == ["certs/le"]
    assert namen["certs/innen"].issym()
    (anlage.d / "rohr").unlink()
    vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert os.readlink(anlage.daten / "certs" / "le") == "/etc/letsencrypt/live/gw", "Verweis nach außen von heute"


def test_beschaedigte_datenbank_roh_mit_warnung(anlage, capsys):
    (anlage.d / "smime_optionen.db").write_bytes(vs.SQLITE_KOPF + b"\x10\x00" + b"kaputt" * 200)
    assert vs.main(["sichern", str(anlage.gw), "1.6.0", anlage.commits[1], "main"]) == 0
    satz = capsys.readouterr().out.splitlines()[0]
    assert "WARNUNG: beschädigte Datenbank roh gesichert: data/smime_optionen.db" in satz
    b = vs.liste(anlage.gw)[0]
    assert "data/smime_optionen.db" in _inhalt(Path(b["pfad"]))


def test_compose_v1_wenn_v2_fehlt(anlage, tmp_path, monkeypatch):
    alt = tmp_path / "docker-alt"
    alt.write_text(f'#!/bin/sh\necho "$*" >> {anlage.log}\n[ "$1 $2" != "compose version" ] || exit 1\n')
    alt.chmod(0o755)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "docker-compose").write_text(f'#!/bin/sh\necho "v1 $*" >> {anlage.log}\n')
    (bin_ / "docker-compose").chmod(0o755)
    monkeypatch.setenv("DOCKER", str(alt))
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    b = _nach_der_sicherung(anlage)
    vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    a = anlage.aufrufe()
    assert "v1 stop" in a and "v1 up -d" in a


def test_fehler_nach_dem_anhalten_startet_das_gateway_wieder(anlage, monkeypatch):
    b = _nach_der_sicherung(anlage)
    echt = vs._kopieren

    def voll(q, z):
        if q.name == "held_mails":
            raise OSError(28, "No space left on device", str(z))
        return echt(q, z)
    monkeypatch.setattr(vs, "_kopieren", voll)
    with pytest.raises(vs.Abbruch, match="No space left.*nichts umgeschaltet; das Gateway läuft wieder"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    a = anlage.aufrufe()
    assert "up -d --no-build" in a[a.index("compose stop"):]
    assert not vs._stand_datei(anlage.gw).exists() and not list(anlage.daten.glob(".zurueck-*"))
    assert (anlage.d / "logs" / "gateway.log").read_text() == "protokoll", "Verschobenes liegt wieder an seinem Platz"
    assert (anlage.d / "mail_audit.db").read_bytes() == b"audit-neu"
    assert json.loads((anlage.d / "settings.json").read_text())["NEU_IN_16"] == 1
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[1]


def test_pruefbares_vor_dem_anhalten(anlage, monkeypatch):
    b = _nach_der_sicherung(anlage)
    (anlage.d / "settings.json").write_text("{kaputt")
    with pytest.raises(vs.Abbruch, match="data/settings.json ist nicht lesbar"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert "stop" not in anlage.aufrufe()
    (anlage.d / "settings.json").write_text("{}")

    class Knapp:
        f_bavail, f_frsize = 1, 4096
    monkeypatch.setattr(vs.os, "statvfs", lambda p: Knapp)
    with pytest.raises(vs.Abbruch, match="Zum Zurückspielen fehlen .* MB"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert "stop" not in anlage.aufrufe() and not list(anlage.daten.glob(".zurueck-*"))


def test_grosses_ohne_sicherung_wird_verschoben_nicht_kopiert(anlage):
    b = _nach_der_sicherung(anlage)
    ino = (anlage.d / "mail_audit.db").stat().st_ino
    s = vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert (anlage.d / "mail_audit.db").stat().st_ino == ino, "dieselbe Datei, nicht kopiert"
    vorher = anlage.daten / f"data.vor-zurueck-{s['zeit']}"
    assert not (vorher / "mail_audit.db").exists() and not (vorher / "logs").exists()
    assert (anlage.d / "logs" / "gateway.log").read_text() == "protokoll"


def test_heute_setzt_programmstand_und_abbilder_zurueck(anlage):
    b = _nach_der_sicherung(anlage)
    (anlage.daten.parent / "up_scheitert").write_text("")
    with pytest.raises(vs.Abbruch, match="ließ sich nicht starten"):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[0], "Voraussetzung: der Programmstand war schon zurück"
    (anlage.daten.parent / "up_scheitert").unlink()
    s = vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    assert anlage.git("rev-parse", "HEAD") == anlage.commits[1] and s["code"].startswith("zurück auf")
    a = anlage.aufrufe()
    assert "tag sha256:heute-gw exo-signature-gateway:latest" in a and "tag sha256:heute-mta exo-signature-gateway-mta:latest" in a
    assert a.rindex("tag sha256:heute-gw") < a.rindex("compose up -d --no-build")
    assert a.count("besitz besitz") == 2, "nach dem Zurückspielen des Codes und nach dem Weg auf heute"
    assert a.count("dienst-neustart") == 1, "nur nach einem gelungenen Start, hier nach dem Weg auf heute"
    assert (anlage.d / "logs" / "gateway.log").read_text() == "protokoll"


def test_nach_dem_zurueckspielen_besitz_und_dienst(anlage):
    b = _nach_der_sicherung(anlage)
    vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    a = anlage.aufrufe()
    assert a.index("besitz besitz") < a.index("compose up -d") < a.index("dienst-neustart")


def test_git_immer_mit_safe_directory(anlage, monkeypatch):
    gesehen = []
    echt = vs.subprocess.run

    def spion(befehl, *a, **k):
        if befehl and befehl[0] == "git":
            gesehen.append(befehl)
        return echt(befehl, *a, **k)
    b = _nach_der_sicherung(anlage)
    monkeypatch.setattr(vs.subprocess, "run", spion)
    vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    assert gesehen and all(g[1:3] == ["-c", f"safe.directory={anlage.gw}"] for g in gesehen), gesehen


def _sperre_in_anderem_prozess(repo: Path) -> subprocess.Popen:
    p = subprocess.Popen([sys.executable, "-I", "-c", (
        "import fcntl, os, sys, time\n"
        "fd = os.open(sys.argv[1], os.O_CREAT | os.O_WRONLY, 0o600); fcntl.flock(fd, fcntl.LOCK_EX)\n"
        "print('gesperrt', flush=True); time.sleep(60)\n"), str(repo / ".git" / vs.SPERRE)], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "gesperrt"
    return p


def test_nicht_gleichzeitig_mit_einem_update(anlage):
    b = _nach_der_sicherung(anlage)
    halter = _sperre_in_anderem_prozess(anlage.gw)
    try:
        with pytest.raises(vs.Abbruch, match="Update-Dienst spielt gerade ein Update ein"):
            vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    finally:
        halter.kill()
        halter.wait(10)
    assert "stop" not in anlage.aufrufe()
    vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)


def test_messen_ueberspringt_verschwundenes(anlage, monkeypatch):
    echt = vs._ausgewaehlt

    def danach_weg(repo, zu):
        erg = echt(repo, zu)
        (anlage.d / "held_mails" / "a.eml").unlink(missing_ok=True)
        return erg
    monkeypatch.setattr(vs, "_ausgewaehlt", danach_weg)
    assert vs.vorpruefen(anlage.gw)["bedarf"] > 0


def test_nie_eine_sicherung_ueberschreiben(anlage):
    namen = {vs.sichern(anlage.gw, "1.6.0", anlage.commits[1], "main")["datei"] for _ in range(3)}
    assert len(namen) == 3 and len(vs._liste(anlage.gw)) == 3


# ── Abbrüche, fortgesetzt oder zurück auf heute ──────────────────────────────────────────────────────────────────────

def test_stapel_mit_verschobenem_wird_nie_geloescht(anlage, tmp_path):
    stapel = tmp_path / ".zurueck-x"
    (stapel / "data").mkdir(parents=True)
    (stapel / "data" / "mail_audit.db").write_bytes(b"audit")
    (anlage.d / "mail_audit.db").unlink()
    stand = {"verschoben": ["data/mail_audit.db"]}
    assert vs._stapel_weg(anlage.gw, stand, stapel) is False and (stapel / "data" / "mail_audit.db").exists()
    (anlage.d / "mail_audit.db").write_bytes(b"")           # ein neu gestartetes Gateway legt ein leeres an
    assert vs._stapel_weg(anlage.gw, stand, stapel) is False and (stapel / "data" / "mail_audit.db").read_bytes() == b"audit"
    assert stand["stapel_rest"] == ["data/mail_audit.db (heute liegt auch eines)"]
    (stapel / "data" / "mail_audit.db").unlink()
    assert vs._stapel_weg(anlage.gw, {}, stapel) is True and not stapel.exists()


def test_fortsetzen_haelt_vor_dem_umschalten_an(anlage, monkeypatch):
    b = _nach_der_sicherung(anlage)
    echt = os.rename

    def strom_weg(a, z):
        if ".vor-zurueck-" in str(z):
            raise KeyboardInterrupt("Strom weg")
        return echt(a, z)
    monkeypatch.setattr(vs.os, "rename", strom_weg)
    with pytest.raises(KeyboardInterrupt):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    monkeypatch.setattr(vs.os, "rename", echt)
    vor = len(anlage.aufrufe().splitlines())
    s = vs.zurueckspielen(anlage.gw, None, ja=True, fortsetzen=True, heute=False)
    danach = anlage.aufrufe().splitlines()[vor:]
    assert s["phase"] == "fertig" and danach and "stop" in danach[0], danach


def test_heute_haelt_nicht_an_dann_wird_nichts_umbenannt(anlage, monkeypatch):
    b = _nach_der_sicherung(anlage)
    (anlage.daten.parent / "up_scheitert").write_text("")
    with pytest.raises(vs.Abbruch):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    echt = vs._docker
    monkeypatch.setattr(vs, "_docker", lambda repo, *a: subprocess.CompletedProcess(a, 1, "", "haengt") if a[0] == "stop"
                        else echt(repo, *a))
    vorher = sorted(p.name for p in anlage.daten.iterdir())
    with pytest.raises(vs.Abbruch, match="nichts umbenannt"):
        vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    assert sorted(p.name for p in anlage.daten.iterdir()) == vorher


def test_heute_nach_halbem_start_nennt_was_von_dort_kommt(anlage, capsys):
    b = _nach_der_sicherung(anlage)
    (anlage.daten.parent / "up_scheitert").write_text("")
    assert vs.main(["zurueckspielen", str(anlage.gw), b["datei"], "--ja"]) == 1
    (anlage.daten.parent / "up_scheitert").unlink()
    (anlage.d / "held_mails" / "neu.eml").write_text("angenommen")       # das Gateway der Sicherung nahm Post an
    capsys.readouterr()
    assert vs.main(["zurueckspielen", str(anlage.gw), "--heute"]) == 0
    satz = capsys.readouterr().out.splitlines()[0]
    held = anlage.d / "held_mails"
    assert sorted(p.name for p in held.iterdir()) == ["b.eml", "neu.eml"], "nichts verloren, nichts doppelt"
    assert "data/held_mails" in satz and ".ersetzt-" in satz, satz
    weg = next(anlage.daten.glob("data.ersetzt-*"))
    assert (weg / "held_mails" / "b.eml").exists(), "der vorige heutige Stand bleibt liegen"


def test_heute_vor_dem_start_uebernimmt_nichts_aus_dem_abgebrochenen(anlage, monkeypatch):
    b = _nach_der_sicherung(anlage)
    echt = vs._git
    monkeypatch.setattr(vs, "_git", lambda repo, *a: subprocess.CompletedProcess(a, 1, "", "kaputt") if a[0] == "reset"
                        else echt(repo, *a))
    with pytest.raises(vs.Abbruch):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    monkeypatch.setattr(vs, "_git", echt)
    s = vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    assert s["aus_dem_start"] == []


@pytest.mark.parametrize("fehler", [tarfile.ReadError("kaputt"), EOFError(), zlib.error("crc"), ValueError("x"),
                                    subprocess.TimeoutExpired("docker", 1800)])
def test_jeder_fehler_wird_ein_satz(anlage, monkeypatch, capsys, fehler):
    b = _nach_der_sicherung(anlage)

    def wirft(*a, **k):
        raise fehler
    monkeypatch.setattr(vs.tarfile, "open", wirft)
    assert vs.main(["zurueckspielen", str(anlage.gw), b["datei"], "--ja"]) == 1
    aus = capsys.readouterr().out
    assert "ist gescheitert" in aus and "Es wurde nichts geändert." in aus and "--fortsetzen" not in aus, aus
    assert not list(anlage.daten.glob(".zurueck-*")), "kein entpackter Stapel bleibt liegen"


def test_fehler_bei_der_verlustliste_raeumt_den_stapel(anlage, monkeypatch, capsys):
    b = _nach_der_sicherung(anlage)

    def wirft(*a, **k):
        raise PermissionError(13, "Permission denied", "data/x")
    monkeypatch.setattr(vs, "_veraendert_seit", wirft)
    assert vs.main(["zurueckspielen", str(anlage.gw), b["datei"], "--ja"]) == 1
    aus = capsys.readouterr().out
    assert "Es wurde nichts geändert." in aus and "--fortsetzen" not in aus, aus
    assert not list(anlage.daten.glob(".zurueck-*"))


def test_zeitueberschreitung_beim_anhalten_startet_wieder(anlage, monkeypatch, capsys):
    b = _nach_der_sicherung(anlage)
    monkeypatch.setattr(vs.subprocess, "run", _zeitgrenze_bei_stop(vs.subprocess.run))
    assert vs.main(["zurueckspielen", str(anlage.gw), b["datei"], "--ja"]) == 1
    aus = capsys.readouterr().out
    assert "nicht binnen 30 Minuten" in aus and "nichts umgeschaltet" in aus, aus
    assert anlage.aufrufe().splitlines()[-1].startswith("compose up"), "das Gateway läuft wieder"


def _zeitgrenze_bei_stop(echt):
    def run(befehl, *a, **k):
        if isinstance(befehl, list) and befehl[-1:] == ["stop"]:
            raise subprocess.TimeoutExpired(befehl, 1800)
        return echt(befehl, *a, **k)
    return run


def test_verwaiste_stapel_werden_geraeumt(anlage):
    daten = anlage.daten
    frei = daten / ".zurueck-20270101-000000"
    (frei / "data").mkdir(parents=True)
    (frei / "data" / "settings.json").write_text("{}")
    mit_verschobenem = daten / ".zurueck-20270101-000001"
    (mit_verschobenem / "data").mkdir(parents=True)
    (mit_verschobenem / "data" / "mail_audit.db").write_bytes(b"einzig")
    (anlage.d / "mail_audit.db").unlink()
    offen = daten / ".zurueck-20270101-000002"
    offen.mkdir()
    vs.ablage(anlage.gw).mkdir(exist_ok=True)
    vs._stand_schreiben(anlage.gw, {"phase": "code", "stapel": str(offen)})
    weg = vs.aufraeumen(anlage.gw)
    assert frei.name in weg and not frei.exists()
    assert mit_verschobenem.exists() and offen.exists()
