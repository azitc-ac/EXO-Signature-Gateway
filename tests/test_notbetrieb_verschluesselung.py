"""Verschlüsselung der Notbetrieb-Kopie (notbetrieb_schluessel): nichts im Klartext auf der Platte, der Datenschlüssel
nur im Speicher, gesperrt heißt: nichts wird geschrieben."""
from __future__ import annotations

import base64
import logging
import sqlite3
from pathlib import Path

import pytest

import config
import notbetrieb
import notbetrieb_schluessel as nbs
import settings_store

GEHEIM = b"Streng vertraulicher Inhalt der Testmail 4711"


@pytest.fixture
def wurzel(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    werte = {"NOTBETRIEB_AKTIV": True}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    nbs.vergessen()
    yield tmp_path
    nbs.vergessen()


def _mail_ablegen(postfach="a@firma.example", gid="m1"):
    pfad = notbetrieb._schreiben(postfach, gid, b"Subject: x\r\n\r\n" + GEHEIM)
    with notbetrieb._conn() as c:
        c.execute("INSERT INTO mails (postfach, graph_id, ordner, imid, empfangen, gelesen, datei, herkunft)"
                  " VALUES (?,?,?,?,?,?,?,?)", (postfach, gid, "inbox", "i", "2026-01-01T00:00:00Z", 0, str(pfad), "exo"))
        c.commit()
    return pfad


def _alle_dateien(wurzel: Path):
    return [p for p in wurzel.rglob("*") if p.is_file()]


def test_nichts_im_klartext_auf_der_platte(wurzel):
    nbs.einrichten()
    pfad = _mail_ablegen()
    assert notbetrieb_schluessel_lesen(pfad) .endswith(GEHEIM)
    for p in _alle_dateien(wurzel):
        roh = p.read_bytes()
        assert GEHEIM not in roh, f"Klartext in {p.name}"
        assert b"a@firma.example" not in roh or p.name == "schluessel.json", f"Adresse im Klartext in {p.name}"
    assert nbs.klartext_dateien() == []
    assert not nbs.SQLITE_KOPF in (wurzel / "notbetrieb" / "schatten.db").read_bytes()[:16]


def notbetrieb_schluessel_lesen(pfad):
    return nbs.lesen(pfad)


def test_gesperrt_wird_nichts_geschrieben_und_nichts_geoeffnet(wurzel):
    nbs.einrichten()
    nbs.vergessen()
    vorher = {p: p.read_bytes() for p in _alle_dateien(wurzel)}
    with pytest.raises(nbs.Gesperrt):
        notbetrieb._conn()
    with pytest.raises(nbs.Gesperrt):
        notbetrieb._schreiben("a@firma.example", "m2", GEHEIM)
    assert {p: p.read_bytes() for p in _alle_dateien(wurzel)} == vorher
    assert nbs.zustand() == "gesperrt"


def test_passphrase_entsperrt_falsche_nicht_und_pruefen_aendert_nichts(wurzel):
    erg = nbs.einrichten()
    pfad = _mail_ablegen()
    nbs.vergessen()
    assert nbs.pruefen_passphrase(erg["passphrase"]) is True
    assert nbs.zustand() == "gesperrt", "die Probe darf nicht entsperren"
    assert nbs.pruefen_passphrase("FALSCH") is False
    assert nbs.entsperren("FALSCH") is False and nbs.zustand() == "gesperrt"
    assert nbs.entsperren(erg["passphrase"].lower()) is False, "die Passphrase unterscheidet Großschreibung"
    assert nbs.entsperren("  " + erg["passphrase"] + " ") is True
    assert nbs.lesen(pfad).endswith(GEHEIM)


def test_einrichten_nie_zweimal(wurzel):
    nbs.einrichten()
    with pytest.raises(RuntimeError):
        nbs.einrichten()


def test_datenschluessel_steht_nie_auf_der_platte_oder_im_protokoll(wurzel, caplog):
    caplog.set_level(logging.DEBUG)
    erg = nbs.einrichten()
    _mail_ablegen()
    nbs.entsperren(erg["passphrase"]) if not nbs.entsperrt() else None
    dek = nbs._dek
    muster = [dek, dek.hex().encode(), base64.b64encode(dek), base64.urlsafe_b64encode(dek).rstrip(b"="),
              bytes.fromhex(nbs.datenbank_schluessel()), nbs.datenbank_schluessel().encode()]
    for p in _alle_dateien(wurzel):
        roh = p.read_bytes()
        for m in muster:
            assert m not in roh, f"Datenschlüssel in {p.name}"
        assert erg["passphrase"].encode() not in roh, f"Passphrase in {p.name}"
    text = caplog.text
    assert dek.hex() not in text and erg["passphrase"] not in text


def test_kopie_und_schluessel_sind_vom_backup_ausgenommen():
    import backup_manager
    ausgenommen = next(v for v in vars(backup_manager).values()
                       if isinstance(v, (set, frozenset)) and "backup-tmp" in v)
    assert "notbetrieb" in ausgenommen


def test_vertauschte_datei_faellt_auf(wurzel):
    nbs.einrichten()
    a = notbetrieb._schreiben("a@firma.example", "m1", b"A" * 40)
    b = notbetrieb._schreiben("a@firma.example", "m2", b"B" * 40)
    b.write_bytes(a.read_bytes())                    # Datei m1 unter dem Namen von m2
    with pytest.raises(Exception):
        nbs.lesen(b)


def test_migration_verschluesselt_klartext_kopien(wurzel):
    w = wurzel / "notbetrieb"
    (w / "mime" / "k1").mkdir(parents=True)
    eml = w / "mime" / "k1" / "alt.eml"
    eml.write_bytes(b"Subject: alt\r\n\r\n" + GEHEIM)
    db = w / "schatten.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE t (x TEXT)")
    c.execute("INSERT INTO t VALUES ('Geheimzeile')")
    c.execute("PRAGMA user_version = 7")
    c.commit()
    c.close()
    assert set(p.name for p in nbs.klartext_dateien()) == {"alt.eml", "schatten.db"}
    nbs.einrichten()                                 # migriert
    assert nbs.klartext_dateien() == []
    assert GEHEIM not in eml.read_bytes() and b"Geheimzeile" not in db.read_bytes()
    assert nbs.lesen(eml).endswith(GEHEIM)
    c = notbetrieb._verschluesselte_db_oeffnen(db)
    assert c.execute("SELECT x FROM t").fetchone()[0] == "Geheimzeile"
    assert c.execute("PRAGMA user_version").fetchone()[0] == 7
    c.close()
    assert not list(w.glob("schatten.db.*")), "Reste der Umstellung"


def test_ohne_schluessel_ist_migration_gesperrt(wurzel):
    with pytest.raises(nbs.Gesperrt):
        nbs.migrieren()


# ── Aufgabe und Abgleich ─────────────────────────────────────────────────────

def test_bereitschaft_nennt_die_passphrase_aufgabe(wurzel):
    import abnahme
    import notbetrieb_bereitschaft as nb
    p = nb._verschluesselung()
    assert p["zustand"] == abnahme.OFFEN and "Einrichten" in p["zu_tun"]
    nbs.einrichten()
    nbs.vergessen()
    p = nb._verschluesselung()
    assert p["zustand"] == abnahme.OFFEN and "Passphrase eingeben" in p["zu_tun"]


@pytest.mark.parametrize("lage, befund, schritt", [
    ("nie_eingerichtet", "Noch nicht eingerichtet", "Einrichten"),
    ("passphrase_fehlt", "Kopie gesperrt", "Passphrase eingeben"),
    ("schluesseldatei_fehlt", "Noch nicht eingerichtet", "Einrichten"),
])
def test_aufgabe_notbetrieb_bereit_ohne_schluessel(wurzel, monkeypatch, lage, befund, schritt):
    """Fehlt Passphrase oder Schlüssel, steht „Notbetrieb bereit machen“ unter den offenen Aufgaben und nennt genau
    das, auch wenn weitere Lücken offen sind. Der Weg ist der echte: Aufgabe → Abnahmeprüfung → Bereitschaft."""
    import aufgaben
    aufgabe = next(a for a in aufgaben.AUFGABEN if a.kennung == "notbetrieb-bereit")
    monkeypatch.setattr(aufgaben, "AUFGABEN", (aufgabe,))
    monkeypatch.setattr(aufgaben, "_eingerichtet", lambda: True)

    def offen():
        aufgaben.vergessen()
        return aufgaben.offene()
    if lage != "nie_eingerichtet":
        passphrase = nbs.einrichten()["passphrase"]
        nbs.vergessen()
    if lage == "schluesseldatei_fehlt":
        (wurzel / "notbetrieb" / "schluessel.json").unlink()
    (a,) = offen()
    assert a["kennung"] == "notbetrieb-bereit"
    assert a["befund"].startswith("Verschlüsselung der Kopie: ") and befund in a["befund"]
    assert schritt in a["zu_tun"]
    # Gegenrichtung: Mit entpacktem Schlüssel verschwindet genau diese Lücke.
    if lage == "passphrase_fehlt":
        nbs.entsperren(passphrase)
        assert not any("Verschlüsselung der Kopie" in x["befund"] for x in offen())
    aufgaben.vergessen()


def test_abgleich_ruht_solange_die_kopie_gesperrt_ist(wurzel, monkeypatch):
    import scheduler
    gerufen = []
    monkeypatch.setattr(notbetrieb, "abgleich_alle", lambda *a, **k: gerufen.append(1))
    monkeypatch.setattr(notbetrieb, "profile_sichern", lambda *a, **k: None)
    import notbetrieb_rechte
    monkeypatch.setattr(notbetrieb_rechte, "abgleichen", lambda *a, **k: None)
    monkeypatch.setattr(notbetrieb_rechte, "stand", lambda: {"ts": ""})
    scheduler._sync_notbetrieb()                     # nicht eingerichtet
    assert gerufen == []
    erg = nbs.einrichten()
    nbs.vergessen()
    scheduler._sync_notbetrieb()                     # gesperrt
    assert gerufen == []
    nbs.entsperren(erg["passphrase"])
    try:
        scheduler._sync_notbetrieb()
    except Exception:
        pass
    assert gerufen == [1]
