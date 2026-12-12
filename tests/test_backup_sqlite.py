"""Backup: jede SQLite-Datenbank kommt als konsistente Momentaufnahme ins ZIP, ohne -wal/-shm.

Ein Schreiber läuft während des Sicherns; danach besteht jede Datenbank im ZIP `integrity_check`, und die
Zeilenzahl liegt zwischen dem Stand vor und nach dem Sichern. Rundlauf: sichern → leeres data → zurück.
"""
import io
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
        f.unlink()
    ergebnis = backup_manager.restore_backup(zip_bytes)
    assert ergebnis.get("ok", True) is not False, ergebnis
    assert (daten / "settings.json").read_text() == '{"X": 1}'
    k = sqlite3.connect(daten / "mail_audit.db")
    assert k.execute("pragma integrity_check").fetchone()[0] == "ok"
    assert k.execute("select count(*) from t").fetchone()[0] == 123
