"""Notbetrieb-Kopie: Dateien einer früheren Fassung (Klartext) werden gemeldet, im entsperrten Zustand verschlüsselt
und lassen sich verwerfen — nie still, nie mit Verlust von Post, die nur in der Kopie liegt.

Altstand-Fixture: Mails ohne Kennung „NBE1“ und eine Datenbank mit dem SQLite-Kopf, wie sie vor v1.17.9 entstanden."""
from __future__ import annotations

import sqlite3

import pytest

import abnahme
import aufgaben
import config
import notbetrieb
import notbetrieb_schluessel as nbs
import settings_store

GEHEIM = b"Streng vertraulicher Inhalt der Altlast 4711"


@pytest.fixture
def wurzel(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    werte = {"NOTBETRIEB_AKTIV": True}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    monkeypatch.setattr(nbs, "_kv_aufruf", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("kein Vault")))
    nbs.vergessen()
    yield tmp_path / "notbetrieb", werte
    nbs.vergessen()


def _altstand(w, mails=3, lokal_offen=0, lokal_zurueck=0):
    """Klartext-Kopie wie vor v1.17.9: Mails ohne Kennung, Datenbank im Klartext."""
    (w / "mime" / "k").mkdir(parents=True, exist_ok=True)
    for i in range(mails):
        (w / "mime" / "k" / f"{i}.eml").write_bytes(b"Subject: x\r\n\r\n" + GEHEIM)
    con = sqlite3.connect(w / "schatten.db")
    con.execute("CREATE TABLE mails (postfach TEXT, graph_id TEXT, herkunft TEXT, zurueck TEXT)")
    for i in range(lokal_offen):
        con.execute("INSERT INTO mails VALUES ('a@firma.example', ?, 'lokal', NULL)", (f"lokal:o{i}",))
    for i in range(lokal_zurueck):
        con.execute("INSERT INTO mails VALUES ('a@firma.example', ?, 'lokal', '2026-12-01T00:00:00Z')", (f"lokal:z{i}",))
    con.execute("INSERT INTO mails VALUES ('a@firma.example', 'g1', 'exo', NULL)")
    con.commit()
    con.close()


def _alle(w):
    return {p: p.read_bytes() for p in w.rglob("*") if p.is_file() and p.name != "klartext_stand.json"}


def test_altstand_nicht_eingerichtet_wird_gemeldet_und_nicht_veraendert(wurzel):
    w, _ = wurzel
    w.mkdir()
    _altstand(w)
    vorher = _alle(w)
    assert abnahme._notbetrieb_kopie_verschluesselt()["zustand"] == abnahme.UNBEKANNT      # Takt noch nicht gelaufen
    nbs.klartext_takt()                                    # nicht eingerichtet: zählt, verändert nichts
    p = abnahme._notbetrieb_kopie_verschluesselt()
    assert p["zustand"] == abnahme.OFFEN and "Datenträger: 4" in p["befund"] and "Einrichten" in p["zu_tun"], p
    assert _alle(w) == vorher
    # Aufgabe: dringend und offen
    a = next(x for x in aufgaben.AUFGABEN if x.kennung == "notbetrieb-kopie-verschluesselt")
    assert a.dringend and a.pruefung == abnahme._notbetrieb_kopie_verschluesselt


def test_ohne_kopie_entfaellt_der_punkt(wurzel):
    assert abnahme._notbetrieb_kopie_verschluesselt()["zustand"] == abnahme.ENTFAELLT


def test_gesperrt_bleibt_klartext_liegen_und_wird_gemeldet(wurzel):
    w, _ = wurzel
    nbs.einrichten()
    nbs.vergessen()                                       # gesperrt
    _altstand(w)
    vorher = _alle(w)
    stand = nbs.klartext_takt()
    assert stand["anzahl"] == 4 and stand["datenbank"] and stand["mails"] == 3
    assert _alle(w) == vorher                              # nichts angefasst
    p = abnahme._notbetrieb_kopie_verschluesselt()
    assert p["zustand"] == abnahme.OFFEN and "Passphrase" in p["zu_tun"]


def test_entsperrt_verschluesselt_der_takt_den_rest(wurzel):
    w, _ = wurzel
    nbs.einrichten()
    _altstand(w)
    assert nbs.klartext_takt()["anzahl"] == 0
    assert all(p.read_bytes()[:4] == nbs.MAGIE for p in (w / "mime").rglob("*.eml"))
    assert (w / "schatten.db").read_bytes()[:16] != nbs.SQLITE_KOPF
    assert all(GEHEIM not in b for b in _alle(w).values())
    assert abnahme._notbetrieb_kopie_verschluesselt()["zustand"] == abnahme.OK


def test_gegenprobe_ohne_takt_bleibt_der_rest_klartext(wurzel):
    """Wer den automatischen Schritt entfernt, sieht diesen Test rot: Entsperrt, aber ohne Takt, liegt Klartext da."""
    w, _ = wurzel
    nbs.einrichten()
    _altstand(w)
    assert len(nbs.klartext_dateien()) == 4                # ohne klartext_takt() bleibt alles Klartext
    assert nbs.klartext_pruefen()["anzahl"] == 4


def test_verwerfen_loescht_kopie_behaelt_umschlaege(wurzel):
    w, _ = wurzel
    nbs.einrichten()
    _altstand(w, lokal_zurueck=1)
    nbs.vergessen()
    nbs._dek = None
    nbs.klartext_pruefen()
    # verschlüsselt-gesperrt? Hier liegt Klartext: ohne Schlüssel prüfbar, ob Post nur dort liegt.
    erg = nbs.verwerfen()
    assert erg["mails"] == 3 and erg["datenbank"] and erg["stand"]["anzahl"] == 0
    assert not (w / "schatten.db").exists() and not (w / "mime").exists()
    assert (w / "schluessel.json").is_file()
    assert abnahme._notbetrieb_kopie_verschluesselt()["zustand"] == abnahme.ENTFAELLT


def test_verwerfen_verweigert_bei_post_die_nur_in_der_kopie_liegt(wurzel):
    w, _ = wurzel
    w.mkdir()
    _altstand(w, lokal_offen=2)
    vorher = _alle(w)
    with pytest.raises(RuntimeError, match="2 im Notbetrieb entstandene"):
        nbs.verwerfen()
    assert _alle(w) == vorher


def test_verwerfen_verweigert_bei_ausgerufenem_notfall(wurzel):
    w, werte = wurzel
    w.mkdir()
    _altstand(w)
    werte["NOTBETRIEB_AUSGERUFEN"] = True
    vorher = _alle(w)
    with pytest.raises(RuntimeError, match="ausgerufen"):
        nbs.verwerfen()
    assert _alle(w) == vorher


def test_verwerfen_verweigert_wenn_verschluesselt_und_gesperrt(wurzel):
    w, _ = wurzel
    nbs.einrichten()
    with notbetrieb._conn() as c:                          # verschlüsselte Datenbank anlegen
        c.commit()
    nbs.vergessen()
    vorher = _alle(w)
    with pytest.raises(RuntimeError, match="gesperrt"):
        nbs.verwerfen()
    assert _alle(w) == vorher


def test_takt_laeuft_auch_bei_ausgeschaltetem_notbetrieb(wurzel, monkeypatch):
    """Der Scheduler zählt unabhängig vom Schalter: sonst bliebe eine Altlast bei ausgeschaltetem Notbetrieb unbemerkt."""
    import scheduler
    w, werte = wurzel
    werte["NOTBETRIEB_AKTIV"] = False
    w.mkdir()
    _altstand(w)
    scheduler._sync_notbetrieb()
    assert nbs.klartext_stand()["anzahl"] == 4


# ── Passphrase neu setzen und bestätigen ──────────────────────────────────────

def test_neue_passphrase_ersetzt_nur_den_passphrase_umschlag(wurzel):
    import json
    w, _ = wurzel
    erg = nbs.einrichten()
    alt = erg["passphrase"]
    datei = json.loads((w / "schluessel.json").read_text(encoding="utf-8"))
    datei["keyvault"] = {"kid": "https://v.example/keys/notbetrieb-kek/v1", "ct": "AAAA"}       # Altstand mit KV-Umschlag
    (w / "schluessel.json").write_text(json.dumps(datei), encoding="utf-8")
    neu = nbs.passphrase_neu_setzen()
    nach = json.loads((w / "schluessel.json").read_text(encoding="utf-8"))
    assert nach["keyvault"] == datei["keyvault"], "der Key-Vault-Umschlag darf nie verschwinden"
    assert nach["passphrase"] != datei["passphrase"] and not nach["passphrase_bestaetigt"]
    assert neu != alt and nbs.pruefen_passphrase(neu) and not nbs.pruefen_passphrase(alt)
    nbs.vergessen()
    assert nbs.entsperren(neu) and nbs.zustand() == "entsperrt"          # der Datenschlüssel ist derselbe geblieben
    assert neu not in (w / "schluessel.json").read_text(encoding="utf-8")


def test_neue_passphrase_nur_im_entsperrten_zustand(wurzel):
    nbs.einrichten()
    nbs.vergessen()
    with pytest.raises(RuntimeError, match="gesperrt"):
        nbs.passphrase_neu_setzen()


def test_bestaetigen_nur_mit_richtiger_passphrase_und_loest_die_aufgabe(wurzel):
    w, _ = wurzel
    pp = nbs.einrichten()["passphrase"]
    assert abnahme._notbetrieb_passphrase()["zustand"] == abnahme.OFFEN                 # nie bestätigt
    assert not nbs.passphrase_bestaetigen("FALSCH-FALSCH")
    assert abnahme._notbetrieb_passphrase()["zustand"] == abnahme.OFFEN
    assert nbs.passphrase_bestaetigen(pp)
    assert abnahme._notbetrieb_passphrase()["zustand"] == abnahme.OK
    nbs.passphrase_neu_setzen()                                                         # neue Passphrase: wieder offen
    assert abnahme._notbetrieb_passphrase()["zustand"] == abnahme.OFFEN


def test_gesperrt_ist_eine_dringende_aufgabe(wurzel):
    nbs.einrichten()
    nbs.vergessen()
    p = abnahme._notbetrieb_passphrase()
    assert p["zustand"] == abnahme.OFFEN and "gesperrt" in p["befund"]
    a = next(x for x in aufgaben.AUFGABEN if x.kennung == "notbetrieb-passphrase")
    assert a.dringend and a.pruefung == abnahme._notbetrieb_passphrase
