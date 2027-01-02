"""Automatische Sicherung im Gateway: Einschalten, Takt, Aufgabe, Wiederherstellen der verschlüsselten Datei."""
import json
import threading
import zipfile

import pytest
from test_backup_passwort import bm, client  # noqa: F401

WORT = "ein langes Kennwort"


@pytest.fixture
def an(client, bm, monkeypatch, tmp_path):  # noqa: F811
    import gateway_sicherung as gs
    import sicherung_ziele
    frei = tmp_path / "frei"
    frei.mkdir()
    monkeypatch.setattr(gs.backup_manager, "DATA_DIR", bm.DATA_DIR)
    monkeypatch.setattr(sicherung_ziele.Ordner, "pruefen", lambda self: self.ordner.mkdir(parents=True, exist_ok=True))
    r = client.post("/api/sicherung/einschalten", json={"ziel": "ordner", "ordner": str(frei), "uhrzeit": "03:15", "kennwort": WORT})
    assert r.status_code == 200, r.text
    return client, r.json(), frei, gs


def _dateien(frei):
    return sorted(frei.rglob("*.sicherung"))


def test_einschalten_sichert_gleich_und_raeumt_auf(an):
    client, stand, frei, gs = an                                # noqa: F811
    assert stand["lage"] == "ok" and stand["uhrzeit"] == "03:15" and len(_dateien(frei)) == 1 and WORT not in json.dumps(stand)
    assert not [p for p in (gs.backup_manager.DATA_DIR / "backup-tmp").rglob("*") if p.is_file()], "keine Zwischendatei bleibt liegen"
    assert gs._pfad().stat().st_mode & 0o77 == 0
    pfad = gs.backup_manager.create_backup_datei()[0]
    zf = zipfile.ZipFile(pfad)
    assert [n for n in zf.namelist() if "sicherung" in n] == ["data/sicherung_vorher.json"], "der Zugang steht in keinem Backup"
    assert json.loads(zf.read("data/sicherung_vorher.json")) == {"ein": True, "ziel": "ordner"}, "nur der Vermerk, kein Geheimnis"


def test_wiederherstellen_braucht_das_wort(an):
    client, _, frei, _ = an                                     # noqa: F811
    for wort, ok in (("", False), ("falsch falsch falsch", False), (WORT, True)):
        with open(_dateien(frei)[0], "rb") as f:
            d = client.post("/api/backup/inspect", files={"file": ("x.sicherung", f)}, data={"passwort": wort}).json()
        assert bool(d.get("ok")) is ok and bool(d.get("passwort_noetig")) is not ok, d
    assert client.post("/api/sicherung/probe", json={"kennwort": WORT}).status_code == 200


def test_aufgabe_nur_bei_stoerung(an, monkeypatch):
    import abnahme
    gs = an[3]
    assert abnahme._automatische_sicherung()["zustand"] == abnahme.OK
    monkeypatch.setattr(gs, "stand", lambda: {"ein": True, "lage": "ueberfaellig", "fehler": {}, "verschwunden": {}})
    p = abnahme._automatische_sicherung()
    assert p["zustand"] == abnahme.OFFEN and "älter als zwei Tage" in p["befund"]
    monkeypatch.setattr(gs, "stand", lambda: {"ein": False, "lage": "aus", "fehler": {}, "verschwunden": {}})
    assert abnahme._automatische_sicherung()["zustand"] == abnahme.ENTFAELLT


def test_takt_haelt_den_planer_nicht_auf_und_laeuft_nur_einmal(an, monkeypatch):
    gs, frei, gestartet = an[3], threading.Event(), []
    monkeypatch.setattr(gs.sicherung, "lauf", lambda app: (gestartet.append(1), frei.wait(10))[0] or "fertig")
    gs.takt(), gs.takt()
    assert gs._lauf_da.is_alive()
    frei.set()
    gs._lauf_da.join(10)
    assert gestartet == [1]


def test_ohne_einrichtung_passiert_nichts(client, bm, monkeypatch):  # noqa: F811
    import gateway_sicherung as gs
    monkeypatch.setattr(gs.backup_manager, "DATA_DIR", bm.DATA_DIR)
    monkeypatch.setattr(gs, "_lauf_da", None)
    gs.takt()
    assert gs._lauf_da is None and gs.stoerung() == "" and client.get("/api/sicherung/stand").json()["ein"] is False


def test_tagesbericht_nennt_die_letzte_sicherung(an, monkeypatch):
    import notification
    gs = an[3]
    zeile = notification._sicherung_row()
    assert "Letzte Sicherung" in zeile and "geprüft, 1 am Ziel" in zeile and "#e74c3c" not in zeile
    monkeypatch.setattr(gs, "stand", lambda: {"ein": True, "lage": "ueberfaellig", "fehler": {}, "verschwunden": {}, "letzte": {}})
    assert "noch keine" in notification._sicherung_row() and "#e74c3c" in notification._sicherung_row()
    monkeypatch.setattr(gs, "eingerichtet", lambda: False)
    assert notification._sicherung_row() == "", "ohne Einrichtung keine Zeile"


def test_mailprotokoll_wird_taeglich_aufgeraeumt(monkeypatch):
    import fristen
    import mail_audit
    import scheduler
    rufe = []
    monkeypatch.setattr(fristen, "tage", lambda k: {"NACHWEIS_RETENTION_DAYS": 90, "KRYPTO_LOG_RETENTION_DAYS": 730}.get(k, 30))
    monkeypatch.setattr(mail_audit, "prune_old_events", lambda **k: rufe.append(k))
    scheduler._aufraeumen_taeglich()
    assert rufe == [{"retention_days": 90, "langzeit_days": 730}]


def test_azure_erneuern_einmal_am_tag_fehler_bleibt_sichtbar(client, bm, monkeypatch):  # noqa: F811
    import datetime as dt
    import azure_sicherung
    import gateway_sicherung as gs
    monkeypatch.setattr(gs.backup_manager, "DATA_DIR", bm.DATA_DIR)
    monkeypatch.setattr(__import__("sicherung_ziele"), "AZURE_FREI", True)
    bald = (dt.date.today() + dt.timedelta(days=5)).isoformat()
    gs.speichern({"ziel": "azure", "ein": True, "kennwort": WORT, "azure": {"konto": "k", "zertifikat": "PEM", "bis": bald}})
    rufe = []

    def scheitert(a, heute):
        rufe.append(heute)
        raise azure_sicherung.Fehler("Microsoft lehnt ab")
    monkeypatch.setattr(azure_sicherung, "erneuern", scheitert)
    gs.azure_erneuern()
    gs.azure_erneuern()                                         # derselbe Tag: kein zweiter Versuch
    assert len(rufe) == 1
    assert gs.laden()["azure"]["erneuern_fehler"] == "Microsoft lehnt ab"
    monkeypatch.setattr(gs, "stand", lambda: {"ziel": "azure", "ein": True, "lage": "ok", "verschwunden": {}, "fehler": {}})
    assert "Microsoft lehnt ab" in gs.stoerung() and "läuft am" in gs.stoerung()

    monkeypatch.setattr(azure_sicherung, "erneuern", lambda a, heute: {**a, "bis": "2099-01-01"})
    gs.azure_erneuern(dt.date.today() + dt.timedelta(days=1))
    a = gs.laden()["azure"]
    assert a["bis"] == "2099-01-01" and "erneuern_fehler" not in a and gs.stoerung() == ""
