"""Pakete des Betriebssystems einspielen: tools/os_update.sh (feste Befehle in eigener systemd-Einheit), der Auftrag im
Update-Dienst (update-watcher.sh) und die Seite des Containers (app/os_update.py). apt-get, dpkg, df, systemd-run und
systemctl sind nachgebaut; ein echter Lauf gehört auf eine Testmaschine."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from update_dienst_umgebung import host  # noqa: E402,F401

REPO = Path(__file__).resolve().parent.parent
SKRIPT = REPO / "tools" / "os_update.sh"

APT = r"""#!/bin/bash
echo "apt-get $* | LC_ALL=$LC_ALL NEEDRESTART_MODE=$NEEDRESTART_MODE DEBIAN_FRONTEND=$DEBIAN_FRONTEND" >> "$LAGE/apt"
case " $* " in
  *" update "*) [ -f "$LAGE/listen_belegt" ] && { echo "E: Could not get lock /var/lib/apt/lists/lock. It is held by process 7"; exit 100; }
                [ -f "$LAGE/codename" ] && { echo "E: Repository 'http://deb.debian.org/debian stable InRelease' changed its 'Codename' value from 'trixie' to 'forky'"; exit 100; }
                [ -f "$LAGE/listen_kaputt" ] && { echo "E: The repository does not have a Release file."; exit 100; }
                echo "Reading package lists..." ;;
  *" -s "*) printf 'Inst openssl [3.0.15-1~deb12u1] (3.0.16-1~deb12u1 Debian-Security:12/stable-security [amd64])\nInst docker-ce [5:29.1.0-1] (5:29.1.2-1 Docker CE:bookworm [amd64])\nInst linux-image-6.1.0-31-amd64 (6.1.128-1 Debian:12.10/stable [amd64])\n' ;;
  *" upgrade "*) [ -f "$LAGE/dpkg_belegt" ] && { echo "E: Could not get lock /var/lib/dpkg/lock-frontend. It is held by process 9"; exit 100; }
                 printf 'The following packages have been kept back:\n  foo-bar baz\n0 upgraded\n'
                 [ -f "$LAGE/upgrade_kaputt" ] && exit 100 ;;
esac
exit 0
"""
DPKG = '#!/bin/bash\necho "dpkg $*" >> "$LAGE/apt"\n[ -f "$LAGE/dpkg_offen" ] && echo "The following packages are only half configured"\nexit 0\n'
DF = r"""#!/bin/bash
ziel=${@: -1}
frei=$(cat "$LAGE/frei_$(echo "$ziel" | tr / _)" 2>/dev/null || echo 99999999)
mount=$ziel; [ "$ziel" = /boot ] && [ ! -f "$LAGE/boot_eigen" ] && mount=/
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
echo "/dev/x 100 1 $frei 1% $mount"
"""


def _bin(tmp_path, **werkzeuge):
    b = tmp_path / "bin"
    b.mkdir(exist_ok=True)
    for name, inhalt in werkzeuge.items():
        (b / name.replace("_", "-")).write_text(inhalt)
        (b / name.replace("_", "-")).chmod(0o755)
    return b


@pytest.fixture
def lauf(tmp_path):
    lage, repo = tmp_path / "lage", tmp_path / "repo"
    lage.mkdir(), (repo / ".git").mkdir(parents=True)
    b = _bin(tmp_path, apt_get=APT, dpkg=DPKG, df=DF)
    env = {**os.environ, "PATH": f"{b}:{os.environ['PATH']}", "LAGE": str(lage), "LC_ALL": "de_DE.UTF-8",
           "NEUSTART_DATEI": str(lage / "reboot-required")}

    def starten():
        r = subprocess.run(["bash", str(SKRIPT), str(repo)], env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        erg = json.loads((repo / ".git" / "os-update-ergebnis.json").read_text())
        apt = (lage / "apt").read_text().splitlines() if (lage / "apt").exists() else []
        return erg, apt
    starten.lage = lage
    return starten


def test_feste_befehle_ohne_rueckfrage_englisch(lauf):
    erg, apt = lauf()
    assert erg["state"] == "fertig", erg
    up = [z for z in apt if " upgrade " in z + " " and " -s " not in z]
    assert len(up) == 1 and "upgrade --with-new-pkgs" in up[0] and "--force-confold" in up[0] and "-y" in up[0], up
    for z in (z for z in apt if z.startswith("apt-get")):
        assert "LC_ALL=C " in z and "NEEDRESTART_MODE=l " in z and "DEBIAN_FRONTEND=noninteractive" in z, z
        assert not any(w in z for w in ("full-upgrade", "dist-upgrade", "allow-releaseinfo-change", "autoremove", " remove ",
                                         " install ")), z
    assert [e["name"] for e in erg["eingespielt"]] == ["openssl", "docker-ce", "linux-image-6.1.0-31-amd64"]
    assert erg["eingespielt"][0] == {"name": "openssl", "alt": "3.0.15-1~deb12u1", "neu": "3.0.16-1~deb12u1"}
    assert erg["docker_betroffen"] is True and erg["zurueckgehalten"] == ["foo-bar", "baz"]
    assert erg["neustart_noetig"] is False


def test_neustart_noetig_wird_gemeldet(lauf):
    (lauf.lage / "reboot-required").write_text("")
    assert lauf()[0]["neustart_noetig"] is True


@pytest.mark.parametrize("datei", ["listen_belegt", "dpkg_belegt"])
def test_belegte_paketverwaltung_abgelehnt_nicht_entsperrt(lauf, datei):
    (lauf.lage / datei).write_text("")
    erg, apt = lauf()
    assert erg["state"] == "abgelehnt" and "belegt" in erg["text"], erg
    assert not any("rm " in z or "lock" in z.split("|")[0] for z in apt), apt


@pytest.mark.parametrize("datei,satz", [("listen_kaputt", "Paketlisten"), ("upgrade_kaputt", "gescheitert")])
def test_fehler_gemeldet(lauf, datei, satz):
    (lauf.lage / datei).write_text("")
    erg, _ = lauf()
    assert erg["state"] == "fehler" and satz in erg["text"] and erg["eingespielt"] == []


def test_neue_hauptversion_in_den_quellen_kein_sprung(lauf):
    (lauf.lage / "codename").write_text("")
    erg, apt = lauf()
    assert erg["state"] == "fehler" and "Codenamen" in erg["text"], erg
    assert not any(" upgrade " in z + " " for z in apt if z.startswith("apt-get")), apt


def test_unterbrochene_installation_nicht_selbst_repariert(lauf):
    (lauf.lage / "dpkg_offen").write_text("")
    erg, apt = lauf()
    assert erg["state"] == "fehler" and "dpkg --configure -a" in erg["text"]
    assert not any(z.startswith("apt-get") for z in apt) and not any("--configure" in z for z in apt), apt


@pytest.mark.parametrize("ziel,eigen", [("/", False), ("/boot", True)])
def test_zu_wenig_platz(lauf, ziel, eigen):
    (lauf.lage / f"frei_{ziel.replace('/', '_')}").write_text("1000")
    if eigen:
        (lauf.lage / "boot_eigen").write_text("")
    erg, apt = lauf()
    assert erg["state"] == "abgelehnt" and f"Platz auf {ziel}" in erg["text"], erg
    assert not any(z.startswith("apt-get") for z in apt)


def test_boot_ohne_eigene_partition_nicht_geprueft(lauf):
    (lauf.lage / "frei__boot").write_text("1000")                # /boot liegt auf /: zählt dort
    assert lauf()[0]["state"] == "fertig"


# ── Update-Dienst ─────────────────────────────────────────────────────────────────────────────────────────────────
SYSTEMD_RUN = '#!/bin/bash\necho "systemd-run $*" >> "$LAGE/aufrufe"\n[ -f "$LAGE/run_kaputt" ] && { echo "Failed to start"; exit 1; }\ntouch "$LAGE/os_aktiv"\n'
SYSTEMCTL = ('#!/bin/bash\necho "systemctl $*" >> "$LAGE/aufrufe"\n'
             'case "$1" in is-active) [ -f "$LAGE/os_aktiv" ] ;; *) exit 0 ;; esac\n')


def _dienst(host):
    for n, inhalt in (("systemd-run", SYSTEMD_RUN), ("systemctl", SYSTEMCTL)):
        (host.bin / n).write_text(inhalt)
        (host.bin / n).chmod(0o755)
    d = host.ordner / "data"
    return d / ".os-update-trigger", d / ".os-update-status", host.ordner / ".git" / "os-update-ergebnis.json"


def test_frischer_auftrag_startet_die_einheit_inhalt_zaehlt_nicht(host):
    auftrag, status, _ = _dienst(host)
    auftrag.write_text('{"pakete": "evil", "optionen": "--allow-releaseinfo-change"}')
    host.lauf()
    runs = [z for z in host.aufrufe() if z.startswith("systemd-run")]
    assert len(runs) == 1 and "--unit=exo-gateway-os-update" in runs[0], runs
    assert runs[0].endswith(f"{host.ordner}/.git/os_update.sh {host.ordner}") and "evil" not in runs[0] and "allow" not in runs[0]
    assert json.loads(status.read_text())["state"] == "laeuft" and not auftrag.exists()


@pytest.mark.parametrize("fall", ["frisch", "alt", "gateway_update", "werkzeug_fehlt", "start_scheitert"])
def test_nie_ohne_auftrag_und_ohne_status(host, fall):
    """Die Anwendung hält einen Lauf für gescheitert, wenn weder Auftrag noch Status dasteht (os_update.laeuft):
    Der Dienst schreibt den Status, bevor er den Auftrag wegnimmt, auf jedem Weg."""
    auftrag, status, _ = _dienst(host)
    if status.exists():
        status.unlink()
    rm = host.bin / "rm"
    rm.write_text(f'#!/bin/bash\nfor a in "$@"; do [ "$a" = "{auftrag}" ] && [ -f "$a" ] && {{ [ -s "{status}" ] || echo LUECKE >> "{host.lage}/aufrufe"; }}; done\nexec /bin/rm "$@"\n')
    rm.chmod(0o755)
    auftrag.write_text("{}")
    if fall == "alt":
        alt = time.time() - 11 * 60
        os.utime(auftrag, (alt, alt))
    elif fall == "gateway_update":
        (host.ordner / "data" / ".update-trigger").write_text("{}")
    elif fall == "werkzeug_fehlt":
        (host.ordner / "tools" / "os_update.sh").unlink()
    elif fall == "start_scheitert":
        (host.lage / "run_kaputt").write_text("")
    host.lauf()
    assert "LUECKE" not in host.aufrufe() and not auftrag.exists()
    assert json.loads(status.read_text())["state"] in ("laeuft", "abgelehnt", "fehler")


def test_alter_auftrag_abgelehnt(host):
    auftrag, status, _ = _dienst(host)
    auftrag.write_text("{}")
    alt = time.time() - 11 * 60
    os.utime(auftrag, (alt, alt))
    host.lauf()
    assert json.loads(status.read_text())["state"] == "abgelehnt"
    assert not [z for z in host.aufrufe() if z.startswith("systemd-run")]


def test_beide_auftraege_nacheinander_gateway_zuerst(host):
    """Ein laufendes Gateway-Update sieht der OS-Auftrag nie: Der Dienst arbeitet nacheinander, das Update zuerst."""
    auftrag, status, _ = _dienst(host)
    host.lauf()                                                # erster Start: Trennung, Sicherungswerkzeug
    auftrag.write_text("{}")
    host.lauf({"channel": "main"})
    assert host.status()["state"] == "success" and (host.ordner / "VERSION").read_text().strip() == "1.1.0"
    a = host.aufrufe()
    assert any("--build" in z for z in a) and json.loads(status.read_text())["state"] == "laeuft"
    assert max(i for i, z in enumerate(a) if "--build" in z) < min(i for i, z in enumerate(a) if z.startswith("systemd-run"))


def test_gateway_update_nicht_waehrend_os_lauf(host):
    _, status, _ = _dienst(host)
    (host.lage / "os_aktiv").write_text("")
    status.write_text('{"state": "laeuft"}')
    host.lauf({"channel": "release"})
    s = host.status()
    assert s["state"] == "error" and "Pakete des Betriebssystems" in s["log"], s
    assert (host.ordner / "VERSION").read_text().strip() == "1.0.0" and not any("--build" in z for z in host.aufrufe())


def test_host_neustart_nicht_waehrend_os_lauf(host):
    _dienst(host)
    (host.lage / "os_aktiv").write_text("")
    (host.ordner / "data" / ".host-neustart-trigger").write_text("{}")
    host.umgebung["NEUSTART_DATEI"] = str(host.lage / "reboot")
    (host.lage / "reboot").write_text("")
    host.lauf()
    assert "Pakete" in json.loads((host.ordner / "data" / ".host-neustart-status").read_text())["text"]
    assert not any("reboot" in z for z in host.aufrufe() if z.startswith("systemctl"))


def test_container_neustart_wartet_auf_os_lauf(host):
    _, status, _ = _dienst(host)
    (host.lage / "os_aktiv").write_text("")
    status.write_text('{"state": "laeuft"}')
    (host.ordner / "data" / ".restart-trigger").write_text("{}")
    host.lauf()
    assert not any("compose restart" in z for z in host.aufrufe()) and (host.ordner / "data" / ".restart-trigger").exists()
    (host.lage / "os_aktiv").unlink()
    host.lauf()
    assert any("compose restart" in z for z in host.aufrufe()) and not (host.ordner / "data" / ".restart-trigger").exists()


def test_nach_dem_lauf_gesund_pruefen_und_abschliessen(host):
    _, status, ergebnis = _dienst(host)
    status.write_text('{"state": "laeuft", "beginn": "x"}')
    ergebnis.write_text(json.dumps({"state": "fertig", "text": "Eingespielt.", "eingespielt": [{"name": "a", "alt": "1", "neu": "2"}]}))
    host.lauf()
    s = json.loads(status.read_text())
    assert s["state"] == "fertig" and s["gateway_gesund"] is True and s["eingespielt"][0]["name"] == "a", s


def test_gateway_nach_dem_lauf_krank_ist_fehler(host):
    _, status, ergebnis = _dienst(host)
    (host.lage / "krank").write_text("")
    status.write_text('{"state": "laeuft"}')
    ergebnis.write_text(json.dumps({"state": "fertig", "text": "Eingespielt."}))
    host.lauf()
    s = json.loads(status.read_text())
    assert s["state"] == "fehler" and s["gateway_gesund"] is False and "nicht gesund" in s["text"], s
    assert any("compose up -d --no-build" in z for z in host.aufrufe()), "einmal starten"


def test_lauf_ohne_ergebnis_ist_fehler(host):
    _, status, _ = _dienst(host)
    status.write_text('{"state": "laeuft"}')
    host.lauf()
    s = json.loads(status.read_text())
    assert s["state"] == "fehler" and "dpkg --audit" in s["text"]


def test_einheit_laeuft_noch_status_bleibt(host):
    _, status, _ = _dienst(host)
    (host.lage / "os_aktiv").write_text("")
    status.write_text('{"state": "laeuft"}')
    host.lauf()
    assert json.loads(status.read_text())["state"] == "laeuft"


# ── Container ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def daten(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO / "app"))
    import config
    import os_update
    import updater
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(updater, "watcher_ok", lambda: True)
    monkeypatch.setattr(updater, "stufe", lambda: 11)
    monkeypatch.setattr(updater, "get_status", lambda: {"state": "success"})
    monkeypatch.setattr(updater, "TRIGGER", tmp_path / ".update-trigger")
    geschrieben = []
    monkeypatch.setattr(updater, "auftrag_schreiben", lambda p, d: (geschrieben.append(p), p.write_text(json.dumps(d)), {"ok": True})[2])
    from webui.routen import backup
    monkeypatch.setattr(backup, "laeuft", lambda: False)
    return tmp_path, os_update, updater, geschrieben


def test_container_schreibt_auftrag(daten):
    tmp_path, os_update, _, geschrieben = daten
    assert os_update.anfordern("admin")["ok"] and geschrieben == [tmp_path / ".os-update-trigger"]
    assert os_update.hindernis() == "Die Pakete werden bereits eingespielt."


@pytest.mark.parametrize("fall", ["alt", "update", "laeuft"])
def test_container_hindernisse(daten, monkeypatch, fall):
    tmp_path, os_update, updater, geschrieben = daten
    if fall == "alt":
        monkeypatch.setattr(updater, "stufe", lambda: 10)
    elif fall == "update":
        (tmp_path / ".update-trigger").write_text("{}")
    else:
        (tmp_path / ".os-update-status").write_text('{"state": "laeuft"}')
    assert not os_update.anfordern("admin")["ok"] and not geschrieben


def test_docker_dabei_aus_dem_inventar(daten, monkeypatch):
    _, os_update, _, _ = daten
    import os_inventar
    sim = "Inst docker-ce [5:29.1.0-1] (5:29.1.2-1 Docker CE:bookworm [amd64])\n"
    monkeypatch.setattr(os_inventar, "inventar_lesen", lambda d: {"apt": {"simulation": sim}})
    assert os_update.docker_dabei()
    monkeypatch.setattr(os_inventar, "inventar_lesen", lambda d: {"apt": {"simulation": sim.replace("docker-ce", "openssl")}})
    assert not os_update.docker_dabei()
