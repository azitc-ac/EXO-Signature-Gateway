"""Neustart des Hosts aus der Oberfläche: Auftrag, Sperren, Host-Dienst, Ablauf im Browser."""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

import config
import host_neustart as hn
import updater
from test_ui_browser import browser, seite, server  # noqa: F401
from webui.routen import backup

REPO = Path(__file__).resolve().parent.parent


# ── Host-Dienst: das echte update-watcher.sh, nur docker und systemctl sind nachgebaut ──────────────────────────────
@pytest.fixture
def dienst(tmp_path):
    ordner, bin_ = tmp_path / "gateway", tmp_path / "bin"
    (ordner / "data").mkdir(parents=True)
    bin_.mkdir()
    for n in ("update-watcher.sh", "stand-auschecken.sh"):
        shutil.copy(REPO / n, ordner / n)
    (bin_ / "docker").write_text("#!/bin/sh\nexit 0\n")
    # is-active wie systemd bei einer Einheit, die nicht läuft (Sperre der Pakete des Betriebssystems, os_update.py)
    (bin_ / "systemctl").write_text('#!/bin/sh\n[ "$1" != is-active ] || exit 3\necho "$*" >> "$RUFE"\n[ ! -e "$RUFE.kaputt" ] || { echo "Access denied"; exit 1; }\n')
    for n in ("docker", "systemctl"):
        (bin_ / n).chmod(0o755)
    verlangt, rufe, auftrag = tmp_path / "reboot-required", tmp_path / "rufe", ordner / "data" / hn.AUFTRAG

    class Dienst:
        def lauf(self):
            r = subprocess.run(["bash", str(ordner / "update-watcher.sh")], capture_output=True, text=True, timeout=60,
                               env={**os.environ, "HOME": str(tmp_path), "PATH": f"{bin_}:{os.environ['PATH']}", "EINMAL": "1",
                                    "RUFE": str(rufe), "NEUSTART_DATEI": str(verlangt), "NEUSTART_FRIST_S": "0"})
            assert r.returncode == 0, r.stderr
            datei = ordner / "data" / hn.ERGEBNIS
            return (rufe.read_text().split("\n")[:-1] if rufe.exists() else [],
                    json.loads(datei.read_text()) if datei.exists() else None)
    d = Dienst()
    d.verlangt, d.auftrag, d.rufe = verlangt, auftrag, rufe
    return d


def test_dienst_startet_neu_wenn_der_host_es_verlangt(dienst):
    dienst.verlangt.touch()
    dienst.auftrag.write_text("{}")
    rufe, _ = dienst.lauf()
    assert rufe == ["reboot"] and not dienst.auftrag.exists(), "Auftrag weg, sonst startete er nach dem Neustart erneut"


def test_dienst_ohne_auftrag_tut_nichts(dienst):
    dienst.verlangt.touch()
    assert dienst.lauf() == ([], None)


def test_dienst_lehnt_ab_wenn_kein_neustart_verlangt_ist(dienst):
    """Wer den Container beherrscht, kann den Auftrag schreiben, den Host aber nicht beliebig neu starten."""
    dienst.auftrag.write_text("{}")
    rufe, stand = dienst.lauf()
    assert rufe == [] and stand["state"] == "abgelehnt" and not dienst.auftrag.exists()


@pytest.mark.parametrize("art", ["alt", "verweis"])
def test_dienst_lehnt_liegen_gebliebenen_auftrag_ab(dienst, tmp_path, art):
    dienst.verlangt.touch()
    if art == "alt":
        dienst.auftrag.write_text("{}")
        os.utime(dienst.auftrag, (time.time() - 3600,) * 2)
    else:
        (tmp_path / "ziel").write_text("bleibt")
        dienst.auftrag.symlink_to(tmp_path / "ziel")
    rufe, stand = dienst.lauf()
    assert rufe == [] and stand["state"] == "abgelehnt" and not dienst.auftrag.is_symlink()
    assert art == "alt" or (tmp_path / "ziel").read_text() == "bleibt"


def test_dienst_nennt_den_grund_wenn_der_neustart_scheitert(dienst):
    dienst.verlangt.touch()
    dienst.auftrag.write_text("{}")
    Path(f"{dienst.rufe}.kaputt").touch()
    _, stand = dienst.lauf()
    assert stand["state"] == "fehler" and "Access denied" in stand["text"]


# ── Anwendung ───────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def host(tmp_path, monkeypatch):
    """Host, der einen Neustart verlangt, mit heutigem Update-Dienst."""
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    for name in ("heartbeat", "trigger", "status_file"):
        monkeypatch.setattr(updater._updater, name, tmp_path / getattr(updater._updater, name).name)
    monkeypatch.setattr(updater, "TRIGGER", updater._updater.trigger)
    monkeypatch.setattr(hn, "BOOT_ID", tmp_path / "boot_id")
    (tmp_path / "boot_id").write_text("eins\n")
    # Die Seite sieht beim Laden nach Updates. Eine neue Installation aus einer Beta steht im Kanal Beta und fragte GitHub.
    monkeypatch.setattr(updater, "check_update", lambda kanal, fassung: {"ok": False, "error": "ohne Netz", "channel": kanal})

    def inventar(noetig):
        (tmp_path / ".os-inventar.json").write_text(json.dumps({
            "format": 1, "os": {"id": "debian", "version_id": "13", "pretty": "Debian 13"}, "arch": "arm64", "kernel": "6", "docker": "28",
            "pakete": {"dbus": "1"}, "zusatz": {"neustart": {"noetig": noetig, "pakete": ["dbus"] if noetig else [], "seit": "2026-12-24"}}}))
    tmp_path.joinpath(".update-heartbeat").write_text("x")
    tmp_path.joinpath(".update-helfer").write_text(f"{updater.HELFER_STUFE}\n")
    inventar(True)
    return tmp_path, inventar


def test_auftrag_wird_geschrieben(host):
    ordner, _ = host
    (ordner / hn.ERGEBNIS).write_text('{"state": "fehler", "text": "vom letzten Mal"}')
    assert hn.lage() == {"noetig": True, "hindernis": "", "dienst_alt": False}
    assert hn.anfordern("admin") == {"ok": True, "boot": "eins"}
    assert json.loads((ordner / hn.AUFTRAG).read_text())["requested_by"] == "admin"
    assert hn.stand()["state"] == "", "das Ergebnis vom letzten Mal gilt nicht mehr"


def _nicht_noetig(o, inventar):
    inventar(False)


def _dienst_tot(o, _):
    os.utime(o / ".update-heartbeat", (1, 1))


def _dienst_alt(o, _):
    (o / ".update-helfer").write_text("3\n")


def _update_laeuft(o, _):
    (o / ".update-status").write_text('{"state": "running"}')


def _update_beauftragt(o, _):
    (o / ".update-trigger").write_text("{}")


@pytest.mark.parametrize("stoeren, wort", [(_nicht_noetig, "keinen Neustart"), (_dienst_tot, "läuft nicht"), (_dienst_alt, "älter"),
                                           (_update_laeuft, "Update"), (_update_beauftragt, "Update")])
def test_gesperrt(host, stoeren, wort):
    stoeren(*host)
    d = hn.anfordern("admin")
    assert d["ok"] is False and wort in d["error"] and not (host[0] / hn.AUFTRAG).exists()


def test_gesperrt_waehrend_eines_backups(host):
    with pytest.raises(RuntimeError), backup._arbeit():
        assert "Backup" in hn.anfordern("admin")["error"]
        raise RuntimeError
    assert hn.anfordern("admin")["ok"], "nach einem gescheiterten Backup bleibt nichts gesperrt"


def test_jeder_backup_lauf_sperrt():
    quelle = Path(backup.__file__).read_text(encoding="utf-8").splitlines()
    zeilen = [i for i, z in enumerate(quelle) if "_bm.create_backup_datei" in z or "_bm.restore_backup" in z]
    assert len(zeilen) == 3
    for i in zeilen:
        assert any("with _arbeit():" in z for z in quelle[i - 3:i]), quelle[i]


def test_aelterer_dienst_nennt_was_fehlt(host):
    ordner, _ = host
    (ordner / ".update-helfer").write_text("3\n")
    assert updater.dienst_veraltet() and "Host" in updater.dienst_fehlt()
    (ordner / ".update-helfer").write_text("2\n")
    assert "nimmt er sie nicht zurück" in updater.dienst_fehlt()
    (ordner / ".update-helfer").write_text(f"{updater.HELFER_STUFE}\n")
    assert not updater.dienst_veraltet() and updater.dienst_fehlt() == "", "ein aktueller Dienst hat keinen Mangel"


# ── Oberfläche ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _oeffnen(seite):  # noqa: F811
    pg = seite("/settings/betrieb")
    pg.evaluate("window.NEUSTART_TAKT_MS = 50")
    fragen = []
    pg.on("dialog", lambda d: fragen.append(d.message))          # angenommen wird sie schon von `seite`
    pg.locator("#upd-os .alert").wait_for()
    return pg, fragen


def test_knopf_startet_neu_und_sagt_wann_es_fertig_ist(seite, host):  # noqa: F811
    ordner, inventar = host
    pg, fragen = _oeffnen(seite)
    text = pg.locator("#upd-os").inner_text()
    assert "bereits installiert" in text and "dbus" in text and "seit 24.12.2026" in text
    pg.click("#host-neustart-btn")
    pg.locator("#host-neustart-status", has_text="startet gleich neu").wait_for()
    assert "ganze Rechner" in fragen[0] and (ordner / hn.AUFTRAG).exists()
    meldung, knopf = pg.locator("#host-neustart-status").bounding_box(), pg.locator("#host-neustart-btn").bounding_box()
    assert 0 < knopf["y"] - meldung["y"] < 200, "die Rückmeldung steht direkt über dem Hinweis mit dem Knopf"
    (ordner / "boot_id").write_text("zwei\n")
    pg.locator("#host-neustart-status", has_text="Der Host läuft wieder").wait_for()
    inventar(False)
    pg.locator("#host-neustart-status", has_text="ist neu gestartet, das Gateway läuft wieder").wait_for()
    assert pg.locator("#host-neustart-status").get_attribute("data-laeuft") is None, "fertig, der Pfeil dreht nicht weiter"
    pg.wait_for_function("!document.getElementById('host-neustart-btn')")
    assert "Neustart des Hosts nötig" not in pg.locator("#upd-os").inner_text()


def test_abbrechen_tut_nichts(seite, host):  # noqa: F811
    pg, _ = _oeffnen(seite)
    # `seite` nimmt jede Rückfrage an, ein zweiter Zuhörer kann sie nicht mehr ablehnen.
    pg.evaluate("window.confirm = t => { window._frage = t; return false; }")
    abrufe = []
    pg.on("request", lambda r: abrufe.append(r.url) if r.method == "POST" else None)
    pg.click("#host-neustart-btn")
    pg.wait_for_timeout(300)
    assert "ganze Rechner" in pg.evaluate("window._frage")
    assert abrufe == [] and not (host[0] / hn.AUFTRAG).exists()


def test_ablehnung_des_dienstes_steht_am_knopf(seite, host):  # noqa: F811
    pg, _ = _oeffnen(seite)
    pg.click("#host-neustart-btn")
    pg.locator("#host-neustart-status", has_text="startet gleich neu").wait_for()
    (host[0] / hn.ERGEBNIS).write_text('{"state": "fehler", "text": "Der Host ließ sich nicht neu starten: Access denied"}')
    pg.locator("#host-neustart-status", has_text="Access denied").wait_for()
    pg.locator("#host-neustart-btn:enabled").wait_for()


def test_aelterer_dienst_zeigt_grund_statt_knopf(seite, host):  # noqa: F811
    (host[0] / ".update-helfer").write_text("3\n")
    pg, _ = _oeffnen(seite)
    assert pg.locator("#host-neustart-btn").count() == 0
    assert "noch nicht neu starten" in pg.locator("#upd-os").inner_text() and pg.locator("#upd-os a[href='/setup#step-watcher']").count() == 1


@pytest.mark.parametrize("fassung, stand, da", [("12", "lts", True), ("12", "abgelaufen", True), ("12", "bald", True), ("13", "bald", False)])
def test_hinweis_auf_debian_12_fuehrt_zur_anleitung(seite, host, monkeypatch, fassung, stand, da):  # noqa: F811
    """In jeder Lage, in der die Karte vor Debian 12 warnt: bald Ende der regulären Unterstützung, LTS, abgelaufen."""
    from datetime import date, timedelta

    import os_inventar
    heute, tage = date.today(), {"bald": (30, 900), "lts": (-30, 900), "abgelaufen": (-900, -30)}[stand]
    monkeypatch.setitem(os_inventar.DEBIAN, fassung, {**os_inventar.DEBIAN[fassung], "regulaer": heute + timedelta(days=tage[0]),
                                                      "lts": heute + timedelta(days=tage[1])})
    ordner, _ = host
    p = ordner / ".os-inventar.json"
    d = json.loads(p.read_text())
    d["os"] = {"id": "debian", "version_id": fassung, "pretty": f"Debian {fassung}"}
    p.write_text(json.dumps(d))
    pg = seite("/settings/betrieb", breite=393)
    pg.locator("#upd-os .alert", has_text=f"Debian {fassung} (").wait_for()
    link = pg.locator("#upd-os a", has_text="So geht der Umstieg")
    assert link.count() == (1 if da else 0)
    if da:
        datei = link.get_attribute("href").split("/blob/HEAD/")[1]
        assert (Path(__file__).resolve().parent.parent / datei).is_file(), "der Link führt ins Leere"
    assert pg.evaluate("document.documentElement.scrollWidth") <= 393
