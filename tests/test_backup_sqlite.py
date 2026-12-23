"""Backup: jede SQLite-Datenbank kommt als konsistente Momentaufnahme ins ZIP, ohne -wal/-shm.

Ein Schreiber läuft während des Sicherns; danach besteht jede Datenbank im ZIP `integrity_check`, und die
Zeilenzahl liegt zwischen dem Stand vor und nach dem Sichern. Rundlauf: sichern → leeres data → zurück.
"""
import io
import os
from pathlib import Path
import sqlite3
import threading
import time
import zipfile

import pytest


@pytest.fixture
def bm(tmp_path, monkeypatch):
    import backup_manager
    import settings_store
    daten = tmp_path / "data"
    daten.mkdir()
    vorlagen = tmp_path / "templates"
    vorlagen.mkdir()
    monkeypatch.setattr(backup_manager, "DATA_DIR", daten)
    monkeypatch.setattr(backup_manager, "TEMPLATE_DIR", vorlagen)
    monkeypatch.setattr(settings_store, "init", lambda *a, **k: None)
    (daten / "settings.json").write_text('{"X": 1}')
    return backup_manager, daten


def _datenbank(pfad, zeilen=50):
    con = sqlite3.connect(pfad, check_same_thread=False, isolation_level=None)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("create table t(i integer primary key, v text)")
    for _ in range(zeilen):
        con.execute("insert into t(v) values ('x')")
    return con


def _entpacken(zip_bytes, ziel):
    namen = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for n in zf.namelist():
            if n.startswith("data/"):
                namen.append(n[5:])
                (ziel / n[5:]).parent.mkdir(parents=True, exist_ok=True)
                (ziel / n[5:]).write_bytes(zf.read(n))
    return namen


def test_konsistent_waehrend_geschrieben_wird_ohne_wal(bm, tmp_path):
    backup_manager, daten = bm
    verbindungen = [_datenbank(daten / "mail_audit.db"), _datenbank(daten / "portal.db"),
                    _datenbank(daten / "neue_datenbank.db")]    # neue DB: nicht in einer festen Liste
    stop = threading.Event()

    def schreiber():
        while not stop.is_set():
            for c in verbindungen:
                c.execute("insert into t(v) values (?)", ("y" * 4000,))
    th = threading.Thread(target=schreiber, daemon=True)
    th.start()
    try:
        for _ in range(5):
            vorher = [c.execute("select count(*) from t").fetchone()[0] for c in verbindungen]
            zip_bytes, _n = backup_manager.create_backup()
            nachher = [c.execute("select count(*) from t").fetchone()[0] for c in verbindungen]
            ziel = tmp_path / f"aus{time.monotonic_ns()}"
            ziel.mkdir()
            namen = _entpacken(zip_bytes, ziel)
            assert not [n for n in namen if n.endswith(("-wal", "-shm", "-journal"))], namen
            for c, name, v, nn in zip(verbindungen, ("mail_audit.db", "portal.db", "neue_datenbank.db"),
                                      vorher, nachher):
                assert name in namen, f"{name} fehlt im Backup"
                k = sqlite3.connect(ziel / name)
                assert k.execute("pragma integrity_check").fetchone()[0] == "ok"
                zeilen = k.execute("select count(*) from t").fetchone()[0]
                k.close()
                assert v <= zeilen <= nn, (name, v, zeilen, nn)
    finally:
        stop.set()
        th.join()


def test_nicht_lesbare_db_wird_roh_gesichert_statt_das_backup_zu_kippen(bm, tmp_path):
    backup_manager, daten = bm
    (daten / "kaputt.db").write_bytes(b"das ist keine Datenbank" * 50)
    zip_bytes, _n = backup_manager.create_backup()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        assert zf.read("data/kaputt.db").startswith(b"das ist keine")


def test_rundlauf_sichern_leeren_zurueckspielen(bm, tmp_path):
    backup_manager, daten = bm
    con = _datenbank(daten / "mail_audit.db", zeilen=123)
    zip_bytes, _n = backup_manager.create_backup()
    con.close()
    for f in daten.iterdir():
        if f.is_file():
            f.unlink()
    ergebnis = backup_manager.restore_backup(zip_bytes)
    assert ergebnis.get("ok", True) is not False, ergebnis
    assert (daten / "settings.json").read_text() == '{"X": 1}'
    k = sqlite3.connect(daten / "mail_audit.db")
    assert k.execute("pragma integrity_check").fetchone()[0] == "ok"
    assert k.execute("select count(*) from t").fetchone()[0] == 123


# ── jede Datenbank ist im ZIP oder in der benannten Ausnahmeliste ─────────────

def test_jede_datenbank_ist_im_zip_oder_ausdruecklich_ausgenommen(bm):
    backup_manager, daten = bm
    namen = ["mail_audit.db", "portal.db", "ganz_neu_und_nirgends_eingetragen.db",
             *backup_manager.NICHT_GESICHERTE_DATENBANKEN]
    for n in namen:
        _datenbank(daten / n, zeilen=3).close()
    zip_bytes, _n = backup_manager.create_backup()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        im_zip = {Path(n).name for n in zf.namelist() if n.endswith(".db")}
    ausgenommen = set(backup_manager.NICHT_GESICHERTE_DATENBANKEN)
    for n in (p.name for p in daten.glob("*.db")):
        assert (n in im_zip) != (n in ausgenommen), f"{n}: weder im ZIP noch ausdrücklich ausgenommen"
    assert "ganz_neu_und_nirgends_eingetragen.db" in im_zip
    assert not im_zip & ausgenommen


def test_ausnahmen_haben_grund_und_stehen_in_der_oberflaeche():
    import backup_manager
    vorlage = (Path(__file__).resolve().parent.parent / "app/webui/templates/_betrieb_backup.html").read_text("utf-8")
    for name, grund in backup_manager.NICHT_GESICHERTE_DATENBANKEN.items():
        assert len(grund) > 20, name
        assert name in vorlage, f"{name} fehlt unter „Nicht enthalten“ in der Oberfläche"
        assert any(name in q.read_text("utf-8") for q in (Path(__file__).resolve().parent.parent / "app").glob("*.py")
                   if q.name != "backup_manager.py"), f"{name}: Eintrag ohne Datenbank im Code"


# ── Speicher: das ZIP liegt nie im RAM ────────────────────────────────────────

def _spitze_mb(funktion):
    import tracemalloc
    tracemalloc.start()
    try:
        ergebnis = funktion()
        return ergebnis, tracemalloc.get_traced_memory()[1] / 2**20
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("passwort", ["", "richtig-langes-pw"])
def test_speicherbedarf_unabhaengig_von_der_groesse(bm, tmp_path, passwort):
    backup_manager, daten = bm
    zufall = os.urandom(1 << 20)
    with open(daten / "grosse_datenbank.db.bin", "wb") as f:        # 48 MB, kaum komprimierbar
        for _ in range(48):
            f.write(zufall)
    con = _datenbank(daten / "mail_audit.db", zeilen=20000)
    con.close()
    (pfad, name), spitze = _spitze_mb(lambda: backup_manager.create_backup_datei(passwort))
    try:
        assert pfad.stat().st_size > 40 * 2**20
        assert spitze < 12, f"{spitze:.0f} MB Speicherspitze — das ZIP wird im RAM gehalten"
        assert pfad.parent == daten / "backup-tmp"
        assert name.endswith(".gwbak" if passwort else ".zip")
        if passwort:       # gestreamtes Format ist das alte: vorhandene Entschlüsselung liest es
            klar = backup_manager.entschluesseln(pfad.read_bytes(), passwort)
        else:
            klar = pfad.read_bytes()
        with zipfile.ZipFile(io.BytesIO(klar)) as zf:
            assert zf.testzip() is None and "data/settings.json" in zf.namelist()
    finally:
        backup_manager.backup_aufraeumen(pfad)
    assert not pfad.exists()


def test_zu_wenig_platz_gibt_klare_meldung_statt_halbem_backup(bm, monkeypatch):
    import shutil
    backup_manager, daten = bm
    (daten / "etwas.bin").write_bytes(b"x" * 100_000)
    monkeypatch.setattr(shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10**9, 10**9 - 1000, 1000))
    with pytest.raises(backup_manager.BackupFehler, match="Speicherplatz"):
        backup_manager.create_backup_datei()
    assert not list((daten / "backup-tmp").glob("*")) if (daten / "backup-tmp").exists() else True


def test_backup_verzeichnis_gehoert_nicht_ins_backup(bm):
    backup_manager, daten = bm
    (daten / "backup-tmp").mkdir()
    (daten / "backup-tmp" / "alt.zip").write_bytes(b"PK")
    zip_bytes, _n = backup_manager.create_backup()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        assert not [n for n in zf.namelist() if "backup-tmp" in n]
