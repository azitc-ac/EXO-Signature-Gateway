"""Das Zustellprotokoll des Postfix (data/mta/log, mta/entrypoint.sh) ist ein nachwachsendes
Protokoll, keine Einstellung: weder im Backup noch im Diagnose-Paket. Der Rest von data/mta
(Konfiguration des Direktversands) bleibt im Backup."""
import io
import zipfile

import pytest

PROTOKOLL = "Dec  1 10:00:00 mta postfix/smtp[1]: to=<a@firma.example>, status=sent"


@pytest.fixture
def bm(tmp_path, monkeypatch, data_dir):
    import backup_manager
    import settings_store
    vorlagen = tmp_path / "templates"
    vorlagen.mkdir()
    monkeypatch.setattr(backup_manager, "DATA_DIR", data_dir)
    monkeypatch.setattr(backup_manager, "TEMPLATE_DIR", vorlagen)
    monkeypatch.setattr(settings_store, "init", lambda *a, **k: None)
    (data_dir / "mta" / "log").mkdir(parents=True)
    (data_dir / "mta" / "log" / "postfix.log").write_text(PROTOKOLL)
    (data_dir / "mta" / "log" / "postfix.log.20261201").write_text(PROTOKOLL)
    (data_dir / "mta" / "postconf.cf").write_text("relayhost =\n")
    (data_dir / "settings.json").write_text("{}")
    return backup_manager, data_dir


def _namen(daten: bytes) -> list[str]:
    return zipfile.ZipFile(io.BytesIO(daten)).namelist()


def test_backup_nimmt_das_zustellprotokoll_nicht_mit_aber_die_mta_konfiguration(bm):
    backup_manager, _d = bm
    daten, _name = backup_manager.create_backup()
    namen = _namen(daten)
    assert "data/mta/postconf.cf" in namen                      # Gegenprobe: der Rest von mta bleibt
    assert not [n for n in namen if n.startswith("data/mta/log")], namen


def test_inhaltsansicht_und_wiederherstellung_ignorieren_das_protokoll(bm):
    """Ein Backup aus einer Fassung, die das Protokoll noch mitnahm, bringt es nicht zurück."""
    backup_manager, d = bm
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("README.txt", "x")
        zf.writestr("data/settings.json", "{}")
        zf.writestr("data/mta/postconf.cf", "relayhost = neu\n")
        zf.writestr("data/mta/log/postfix.log", "ALT")
    roh = buf.getvalue()
    info = backup_manager.inspect_backup(roh)
    alle = [e["name"] for g in info["bereiche"].values() for e in g] if isinstance(info.get("bereiche"), dict) else str(info)
    assert "data/mta/log/postfix.log" not in str(alle) and "data/mta/log/postfix.log" not in str(info)
    (d / "mta" / "log" / "postfix.log").write_text("BLEIBT")
    backup_manager.restore_backup(roh)
    assert (d / "mta" / "log" / "postfix.log").read_text() == "BLEIBT"
    assert (d / "mta" / "postconf.cf").read_text() == "relayhost = neu\n"


def test_diagnosepaket_enthaelt_nichts_aus_mta(monkeypatch, tmp_path):
    import config
    import log_manager
    import mail_audit
    import settings_store
    import support_upload
    monkeypatch.setattr(settings_store, "get_all", lambda: {})
    monkeypatch.setattr(log_manager, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(mail_audit, "query_events", lambda **kw: [])
    (tmp_path / "mta" / "log").mkdir(parents=True)
    (tmp_path / "mta" / "log" / "postfix.log").write_text(PROTOKOLL)
    roh, _n = support_upload.build_bundle(["INFO x"])
    z = zipfile.ZipFile(io.BytesIO(roh))
    assert not [n for n in z.namelist() if "postfix" in n or n.startswith("mta")], z.namelist()
    assert "postfix.log" not in "\n".join(z.read(n).decode("utf-8", "replace") for n in z.namelist())


def test_ausschlussliste_nennt_den_pfad():
    import backup_manager
    assert ("mta", "log") in backup_manager._EXCLUDE_DATA_PFADE
    assert backup_manager._ausgeschlossen(("mta", "log", "postfix.log"))
    assert not backup_manager._ausgeschlossen(("mta", "postconf.cf"))
    assert not backup_manager._ausgeschlossen(("mta",))


# ── Aufbewahrung an den Postfix-Container weitergeben ───────────────────────

def test_aufbewahrung_geht_als_datei_an_den_postfix(monkeypatch, tmp_path):
    import postfix_protokoll
    import settings_store
    monkeypatch.setattr(postfix_protokoll.config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: 14 if k == "LOG_RETENTION_DAYS" else d)
    postfix_protokoll.tage_schreiben()                 # ohne Verzeichnis (nicht Docker): nichts
    assert not (tmp_path / "mta").exists()
    (tmp_path / "mta").mkdir()
    postfix_protokoll.tage_schreiben()
    assert (tmp_path / "mta" / "log_tage").read_text() == "14\n"
    assert oct((tmp_path / "mta" / "log_tage").stat().st_mode & 0o777) == "0o600"


def test_ungueltige_aufbewahrung_gilt_als_vorgabe(monkeypatch):
    import postfix_protokoll
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: "abc")
    assert postfix_protokoll.tage() == 30
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: -5)
    assert postfix_protokoll.tage() == 30


def test_speichern_der_aufbewahrung_und_direktversand_schreiben_die_datei():
    """Beide Wege, die den Wert ändern, geben ihn weiter: der Speicherweg der Einstellungen
    und `direktversand.schreiben()` (beim Start und bei jeder Änderung des Direktversands)."""
    from pathlib import Path
    app = Path(__file__).resolve().parent.parent / "app"
    assert "postfix_protokoll.tage_schreiben()" in (app / "webui" / "routen" / "settings.py").read_text("utf-8")
    assert "postfix_protokoll.tage_schreiben(d)" in (app / "direktversand.py").read_text("utf-8")
