"""Wiederherstellung: gestreamt, geprüft vor dem ersten Eingriff, atomar mit Rückfall."""
import io
import os
import sys
import zipfile
from pathlib import Path

import pytest

import backup_manager as bm_modul


@pytest.fixture
def bm(tmp_path, monkeypatch):
    import settings_store
    daten = tmp_path / "data"
    daten.mkdir()
    vorlagen = tmp_path / "templates"
    vorlagen.mkdir()
    monkeypatch.setattr(bm_modul, "DATA_DIR", daten)
    monkeypatch.setattr(bm_modul, "TEMPLATE_DIR", vorlagen)
    monkeypatch.setattr(settings_store, "init", lambda *a, **k: None)
    (daten / "settings.json").write_text('{"STAND": "alt"}')
    (daten / "mail_audit.db").write_bytes(b"alt-datenbank")
    (vorlagen / "a.html").write_text("alt")
    return bm_modul, daten, vorlagen


def _stand(daten, vorlagen):
    aus = {}
    for wurzel in (daten, vorlagen):
        for f in sorted(wurzel.rglob("*")):
            if f.is_file() and "backup-tmp" not in f.parts:
                aus[str(f)] = (f.read_bytes(), f.stat().st_mode & 0o777)
    return aus


def _backup_aus_neuem_stand(bm, daten, vorlagen, passwort=""):
    """Backup eines ANDEREN Stands erzeugen, danach den laufenden Stand zurücksetzen."""
    (daten / "settings.json").write_text('{"STAND": "neu"}')
    (daten / "mail_audit.db").write_bytes(b"neue-datenbank")
    (vorlagen / "a.html").write_text("neu")
    pfad, name = bm.create_backup_datei(passwort)
    inhalt = pfad.read_bytes()
    bm.backup_aufraeumen(pfad)
    (daten / "settings.json").write_text('{"STAND": "alt"}')
    (daten / "mail_audit.db").write_bytes(b"alt-datenbank")
    (vorlagen / "a.html").write_text("alt")
    return inhalt


def _hochladen(bm, inhalt, passwort=""):
    return bm.upload_uebernehmen(io.BytesIO(inhalt), passwort)


def test_rundlauf_gestreamt_stellt_den_anderen_stand_her(bm):
    bm, daten, vorlagen = bm
    inhalt = _backup_aus_neuem_stand(bm, daten, vorlagen, "richtig-langes-pw")
    pfad = _hochladen(bm, inhalt, "richtig-langes-pw")
    erg = bm.restore_backup(pfad)
    bm.backup_aufraeumen(pfad)
    assert erg["ok"], erg
    assert (daten / "settings.json").read_text() == '{"STAND": "neu"}'
    assert (daten / "mail_audit.db").read_bytes() == b"neue-datenbank"
    assert (vorlagen / "a.html").read_text() == "neu"
    assert (daten / "settings.json").stat().st_mode & 0o777 == 0o600
    assert not list((daten / "backup-tmp").glob("*")), "Zwischendateien bleiben liegen"
    assert not list(vorlagen.glob(".restore-*"))


@pytest.mark.parametrize("schaden", ["abgeschnitten", "byte_geaendert", "falsches_passwort"])
def test_beschaedigtes_verschluesseltes_backup_wird_vor_dem_eingriff_abgelehnt(bm, schaden):
    bm, daten, vorlagen = bm
    inhalt = _backup_aus_neuem_stand(bm, daten, vorlagen, "richtig-langes-pw")
    vorher = _stand(daten, vorlagen)
    pw = "richtig-langes-pw"
    if schaden == "abgeschnitten":
        inhalt = inhalt[:-20]
    elif schaden == "byte_geaendert":
        mitte = len(inhalt) // 2
        inhalt = inhalt[:mitte] + bytes([inhalt[mitte] ^ 1]) + inhalt[mitte + 1:]
    else:
        pw = "ganz-anderes-pw"
    with pytest.raises(bm.PasswortFehler):
        _hochladen(bm, inhalt, pw)
    assert _stand(daten, vorlagen) == vorher
    assert not list((daten / "backup-tmp").glob("*")), "beschädigte Datei bleibt liegen"


@pytest.mark.parametrize("schaden", ["abgeschnitten", "byte_geaendert"])
def test_beschaedigtes_zip_wird_vor_dem_eingriff_abgelehnt(bm, schaden):
    bm, daten, vorlagen = bm
    (daten / "gross.bin").write_bytes(os.urandom(300_000))
    inhalt = _backup_aus_neuem_stand(bm, daten, vorlagen)
    vorher = _stand(daten, vorlagen)
    if schaden == "abgeschnitten":
        inhalt = inhalt[:-100]
    else:      # ein Byte mitten in den Daten des großen Eintrags
        with zipfile.ZipFile(io.BytesIO(inhalt)) as zf:
            e = zf.getinfo("data/gross.bin")
        stelle = e.header_offset + 30 + len(e.filename) + 5000
        inhalt = inhalt[:stelle] + bytes([inhalt[stelle] ^ 1]) + inhalt[stelle + 1:]
    with pytest.raises(bm.BackupFehler):
        _hochladen(bm, inhalt)
    assert _stand(daten, vorlagen) == vorher
    assert not list((daten / "backup-tmp").glob("*"))


def test_scheitert_ein_schritt_beim_einsetzen_bleibt_der_alte_stand(bm, monkeypatch):
    bm, daten, vorlagen = bm
    (daten / "weitere.json").write_text("alt-weitere")
    inhalt = _backup_aus_neuem_stand(bm, daten, vorlagen)
    vorher = _stand(daten, vorlagen)
    pfad = _hochladen(bm, inhalt)
    echt = os.replace
    aufrufe = []

    def kaputt(a, b, *x, **k):
        aufrufe.append((a, b))
        if len(aufrufe) == 5:                       # mitten im Einsetzen (Beiseitelegen und Einsetzen zählen)
            raise OSError("Platte voll")
        return echt(a, b, *x, **k)
    monkeypatch.setattr(bm.os, "replace", kaputt)
    erg = bm.restore_backup(pfad)
    bm.backup_aufraeumen(pfad)
    assert not erg["ok"] and "Platte voll" in erg["error"]
    assert len(aufrufe) >= 5, "der Fehler wurde nicht ausgelöst — der Test prüft nichts"
    assert _stand(daten, vorlagen) == vorher


def _spitze_mb(funktion):
    import tracemalloc
    tracemalloc.start()
    try:
        funktion()
        return tracemalloc.get_traced_memory()[1] / 2**20
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("passwort", ["", "richtig-langes-pw"])
def test_speicherbedarf_der_wiederherstellung_ist_unabhaengig_von_der_groesse(bm, passwort):
    bm, daten, vorlagen = bm
    zufall = os.urandom(1 << 20)
    with open(daten / "gross.bin", "wb") as f:                # 48 MB, kaum komprimierbar
        for _ in range(48):
            f.write(zufall)
    pfad, _n = bm.create_backup_datei(passwort)
    grosses_backup = pfad.parent.parent / "mitgebracht.bin"
    os.replace(pfad, grosses_backup)
    (daten / "gross.bin").unlink()

    def lauf():
        with open(grosses_backup, "rb") as quelle:
            klar = bm.upload_uebernehmen(quelle, passwort)
        try:
            erg = bm.restore_backup(klar)
            assert erg["ok"], erg
        finally:
            bm.backup_aufraeumen(klar)
    spitze = _spitze_mb(lauf)
    assert (daten / "gross.bin").stat().st_size == 48 * 2**20
    assert spitze < 12, f"{spitze:.0f} MB Speicherspitze — die Datei wird im RAM gehalten"


def test_die_oberflaeche_liest_den_upload_nie_ganz_in_den_speicher():
    quelle = (Path(__file__).resolve().parent.parent / "app/webui/routen/backup.py").read_text("utf-8")
    assert "await file.read()" not in quelle, "Upload wird komplett in den Speicher gelesen"
    assert "file.file" in quelle


# ── data/ und templates/ getrennt eingehängt (docker-compose.yml) ─────────────

# Ein zweites Dateisystem zum Schreiben hat nur Linux ohne Weiteres; dort ist der echte Fall Pflicht (skip_grenze).
@pytest.fixture(params=["nachgestellt"] + ["echt"] * sys.platform.startswith("linux"))
def getrennt(request, bm, monkeypatch):
    """Zwei Dateisysteme: Umbenennen zwischen data/ und templates/ scheitert mit EXDEV."""
    import errno
    modul, daten, vorlagen = bm
    if request.param == "echt":
        import shutil
        import tempfile
        if not Path("/dev/shm").is_dir() or os.stat("/dev/shm").st_dev == daten.stat().st_dev:
            pytest.skip("kein zweites Dateisystem zum Schreiben da")
        neu = Path(tempfile.mkdtemp(dir="/dev/shm"))
        request.addfinalizer(lambda: shutil.rmtree(neu, ignore_errors=True))
        shutil.copy2(vorlagen / "a.html", neu / "a.html")
        monkeypatch.setattr(modul, "TEMPLATE_DIR", neu)
        return modul, daten, neu
    echt = os.replace

    def replace(a, b, *x, **k):
        if (vorlagen in Path(a).parents) != (vorlagen in Path(b).parents):
            raise OSError(errno.EXDEV, "Invalid cross-device link", str(a), None, str(b))
        return echt(a, b, *x, **k)
    monkeypatch.setattr(modul.os, "replace", replace)
    return bm


def test_wiederherstellen_mit_getrennt_eingehaengten_vorlagen(getrennt):
    bm, daten, vorlagen = getrennt
    inhalt = _backup_aus_neuem_stand(bm, daten, vorlagen)
    pfad = _hochladen(bm, inhalt)
    erg = bm.restore_backup(pfad)
    bm.backup_aufraeumen(pfad)
    assert erg["ok"], erg
    assert (vorlagen / "a.html").read_text() == "neu" and (daten / "settings.json").read_text() == '{"STAND": "neu"}'
    assert not list(vorlagen.glob(".restore-*")) and not list((daten / "backup-tmp").glob("*"))


def test_rueckfall_mit_getrennt_eingehaengten_vorlagen(getrennt, monkeypatch):
    """Scheitert ausgerechnet die letzte Datei, liegen auch die Vorlagen wieder in der alten Fassung da."""
    bm, daten, vorlagen = getrennt
    inhalt = _backup_aus_neuem_stand(bm, daten, vorlagen)
    vorher = _stand(daten, vorlagen)
    pfad = _hochladen(bm, inhalt)
    echt, neu_da = bm._verschieben, []

    def kaputt(quelle, ziel):
        if Path(ziel) == daten / "settings.json" and quelle.name == "settings.neu":
            neu_da.append((vorlagen / "a.html").read_text())
            raise OSError("Platte voll")
        return echt(quelle, ziel)
    monkeypatch.setattr(bm, "_verschieben", kaputt)
    erg = bm.restore_backup(pfad)
    bm.backup_aufraeumen(pfad)
    assert not erg["ok"] and neu_da == ["neu"], "die Vorlage war schon ausgetauscht"
    assert _stand(daten, vorlagen) == vorher


def test_nicht_zurueckgelegte_datei_wird_nicht_geloescht(bm, monkeypatch):
    """Scheitert auch das Zurücklegen, ist die beiseitegelegte Datei die einzige alte Kopie."""
    bm, daten, vorlagen = bm
    inhalt = _backup_aus_neuem_stand(bm, daten, vorlagen)
    pfad = _hochladen(bm, inhalt)
    echt = bm._verschieben

    def kaputt(quelle, ziel):
        if Path(ziel) == daten / "settings.json":            # weder die neue noch die alte lässt sich dorthin legen
            raise OSError("Platte voll")
        return echt(quelle, ziel)
    monkeypatch.setattr(bm, "_verschieben", kaputt)
    erg = bm.restore_backup(pfad)
    alt = Path(erg["error"].split("settings.json: ")[1])
    assert not erg["ok"] and alt.read_text() == '{"STAND": "alt"}'


def test_verschieben_ueber_dateisysteme_behaelt_die_rechte(getrennt):
    bm, daten, vorlagen = getrennt
    (daten / "x.bin").write_text("vertraulich")
    (daten / "x.bin").chmod(0o600)
    bm._verschieben(daten / "x.bin", vorlagen / "x.bin")
    assert (vorlagen / "x.bin").stat().st_mode & 0o777 == 0o600 and not (daten / "x.bin").exists()
    assert [f.name for f in vorlagen.iterdir() if "umzug" in f.name] == []
