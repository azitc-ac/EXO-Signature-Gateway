"""Speicher der Add-in-Laufzeitmessung: eigene sqlite-Datei statt settings.json.

Die Messung wächst mit Postfächern × Clients × Add-ins. Geprüft wird, was beim Wachsen
und beim Umzug schiefgehen kann: eine Übernahme, die zweimal läuft oder mittendrin
scheitert; zwei Schreiber gleichzeitig; die Obergrenze, die nie still abschneiden darf;
die Aufbewahrung von 14 Tagen. Testdaten erfunden (firma.example).
"""
from __future__ import annotations

import logging
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

import addin_laufzeit as al
import settings_store

T0 = datetime.now(timezone.utc).replace(hour=2, minute=0, second=0, microsecond=0)


@pytest.fixture
def betreut(monkeypatch):
    """Jede Adresse @firma.example gilt als betreutes Postfach; die Einstellungen liegen in einem Wörterbuch."""
    werte: dict = {}
    monkeypatch.setattr(al, "_schluessel", lambda a: (a or "").strip().lower() if (a or "").endswith("@firma.example") else "")
    monkeypatch.setattr(al, "_gateway", lambda: "1.15.107")
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte[k] if k in werte else alt(k, *a, **kw))
    monkeypatch.setattr(settings_store, "entfernen", lambda k: werte.pop(k, None) is not None)
    return werte


def _zeilen():
    with al._verbinden() as con:
        return con.execute("SELECT postfach, client, js, zuletzt FROM laufzeit ORDER BY 1, 2").fetchall()


def _melden(i, client="PC", zeit=T0, js="1.15.107"):
    return al.gesehen(f"person{i:05d}@firma.example", client, js, zeit, "1.15.107")


# ── Grundverhalten ───────────────────────────────────────────────────────────────────────────

def test_zweiter_abruf_am_selben_tag_schreibt_nichts(betreut):
    assert _melden(1) is True
    assert _melden(1, zeit=T0 + timedelta(hours=3)) is False
    assert len(_zeilen()) == 1


def test_neue_fassung_oder_neuer_tag_aktualisiert_dieselbe_zeile(betreut):
    _melden(1, js="1.15.100")
    assert _melden(1, js="1.15.107", zeit=T0 + timedelta(hours=1)) is True
    assert _melden(1, js="1.15.107", zeit=T0 + timedelta(days=1)) is True
    z = _zeilen()
    assert len(z) == 1 and z[0][2] == "1.15.107"                  # UPSERT: eine Zeile, nicht drei


def test_unbetreutes_postfach_und_leere_fassung_werden_nicht_gemerkt(betreut):
    assert al.gesehen("fremd@example.invalid", "PC", "1.15.107", T0) is False
    assert _melden(1, js="") is False
    assert _zeilen() == []


def test_aufbewahrung_vierzehn_tage(betreut):
    _melden(1, zeit=T0 - timedelta(days=20))
    _melden(2, zeit=T0 - timedelta(days=2))
    assert al.stand_je_client("person00001@firma.example", T0) == []
    assert len(al.stand_je_client("person00002@firma.example", T0)) == 1
    # beim Schreiben, höchstens einmal je Stunde, werden abgelaufene Zeilen gelöscht
    al._zuruecksetzen()
    _melden(3, zeit=T0)
    assert [z[0] for z in _zeilen()] == ["person00002@firma.example", "person00003@firma.example"]


def test_erste_pflege_laeuft_auch_kurz_nach_dem_systemstart(betreut, monkeypatch):
    """monotonic() zählt ab Systemstart; kurz nach dem Start (unter einer Stunde) darf die erste Pflege
    nicht an einem Startwert 0 scheitern."""
    monkeypatch.setattr(al.time, "monotonic", lambda: 120.0)
    _melden(1, zeit=T0 - timedelta(days=20))
    al._zuruecksetzen()
    _melden(3, zeit=T0)
    assert [z[0] for z in _zeilen()] == ["person00003@firma.example"]


def test_pflege_hoechstens_einmal_je_stunde_und_je_datenbank(betreut, monkeypatch):
    uhr = [10_000.0]
    monkeypatch.setattr(al.time, "monotonic", lambda: uhr[0])
    _melden(1, zeit=T0 - timedelta(days=20))
    al._zuruecksetzen()
    _melden(2, zeit=T0)                          # Pflege läuft (erste)
    _melden(3, zeit=T0 - timedelta(days=30))
    uhr[0] += 60
    _melden(4, zeit=T0)                          # innerhalb der Stunde: keine Pflege
    assert "person00003@firma.example" in [z[0] for z in _zeilen()]
    uhr[0] += al.PFLEGE_ABSTAND_S
    _melden(5, zeit=T0)                          # nach der Stunde: Pflege
    assert "person00003@firma.example" not in [z[0] for z in _zeilen()]


def test_je_postfach_hoechstens_max_clients(betreut):
    for i in range(al.MAX_CLIENTS + 3):
        _melden(1, client=f"c{i}")
    assert len(_zeilen()) == al.MAX_CLIENTS


# ── Obergrenze: sichtbar gezählt und protokolliert ───────────────────────────────────────────────────────────────

def test_ueber_der_grenze_wird_gezaehlt_und_protokolliert(betreut, monkeypatch, caplog):
    monkeypatch.setattr(al, "MAX_POSTFAECHER", 3)
    al._gemeldet.clear()
    with caplog.at_level(logging.WARNING, logger=al.log.name):
        ergebnis = [_melden(i) for i in range(1, 6)]
    assert ergebnis == [True, True, True, False, False]
    assert al.nicht_gemessen(T0) == {"anzahl": 2, "grenze": 3}
    assert al.uebersicht(T0)["nicht_gemessen"] == 2
    zeilen = [r for r in caplog.records if "Grenze" in r.getMessage()]
    assert len(zeilen) == 2, "je nicht gemessenes Postfach eine Zeile — nicht bei jeder Meldung erneut"
    _melden(4)                                                     # wiederholte Meldung: kein weiteres Protokoll
    assert len([r for r in caplog.records if "Grenze" in r.getMessage()]) == 2


def test_bekanntes_postfach_wird_auch_an_der_grenze_weiter_gemessen(betreut, monkeypatch):
    monkeypatch.setattr(al, "MAX_POSTFAECHER", 2)
    _melden(1); _melden(2)
    assert _melden(1, client="Web") is True                        # eigenes Postfach, neuer Client: erlaubt
    assert _melden(3) is False


def test_postfach_verschwindet_aus_dem_zaehler_sobald_es_gemessen_wird(betreut, monkeypatch):
    monkeypatch.setattr(al, "MAX_POSTFAECHER", 1)
    _melden(1); _melden(2)
    assert al.nicht_gemessen(T0)["anzahl"] == 1
    with al._verbinden() as con:                                   # Platz entsteht (Zeile abgelaufen)
        con.execute("DELETE FROM laufzeit")
    assert _melden(2) is True
    assert al.nicht_gemessen(T0)["anzahl"] == 0


# ── Übernahme aus settings.json ──────────────────────────────────────────────────────────────

ALT = {"anna@firma.example": {"PC": {"js": "1.15.90", "gateway": "1.15.90", "zuletzt": T0.isoformat()},
                              "Web": {"js": "1.15.91", "gateway": "1.15.91", "zuletzt": T0.isoformat()}},
       "bert@firma.example": {"PC-senden": {"js": "1.0.0", "gateway": "1.15.103", "zuletzt": T0.isoformat()}}}


def test_uebernahme_holt_den_alten_bestand_und_entfernt_den_schluessel(betreut):
    betreut[al.ALTER_ORT] = {p: {c: dict(e) for c, e in cl.items()} for p, cl in ALT.items()}
    assert len(_zeilen()) == 3
    assert al.ALTER_ORT not in betreut


def test_uebernahme_ist_wiederholbar_ohne_doppel(betreut):
    betreut[al.ALTER_ORT] = {p: {c: dict(e) for c, e in cl.items()} for p, cl in ALT.items()}
    _zeilen()
    betreut[al.ALTER_ORT] = {p: {c: dict(e) for c, e in cl.items()} for p, cl in ALT.items()}   # Schlüssel kommt wieder
    al._zuruecksetzen()                                            # zweiter Start
    assert len(_zeilen()) == 3 and al.ALTER_ORT not in betreut


def test_uebernahme_ueberschreibt_keine_neuere_messung(betreut):
    _melden(7, js="1.15.107", zeit=T0 + timedelta(hours=5))
    betreut[al.ALTER_ORT] = {"person00007@firma.example": {"PC": {"js": "1.15.50", "gateway": "1.15.50",
                                                         "zuletzt": T0.isoformat()}}}
    al._zuruecksetzen()
    z = _zeilen()
    assert len(z) == 1 and z[0][2] == "1.15.107"


def test_schluessel_bleibt_wenn_die_uebernahme_scheitert(betreut, monkeypatch):
    betreut[al.ALTER_ORT] = {p: {c: dict(e) for c, e in cl.items()} for p, cl in ALT.items()}
    echt = sqlite3.connect

    class _Platte:                                                 # Schreiben schlägt fehl, Rest wie echt
        def __init__(self, con):
            self._c = con

        def __getattr__(self, name):
            return getattr(self._c, name)

        def executemany(self, *a, **k):
            raise RuntimeError("Platte voll")
    monkeypatch.setattr(al.sqlite3, "connect", lambda *a, **k: _Platte(echt(*a, **k)))
    with pytest.raises(RuntimeError):
        _zeilen()
    assert al.ALTER_ORT in betreut, "der alte Bestand darf erst nach erfolgreicher Übernahme verschwinden"
    monkeypatch.setattr(al.sqlite3, "connect", echt)
    al._zuruecksetzen()
    assert len(_zeilen()) == 3 and al.ALTER_ORT not in betreut


# ── gleichzeitige Schreiber ──────────────────────────────────────────────────────────────────

def test_gleichzeitige_schreiber_verlieren_nichts_und_erzeugen_keine_doppel(betreut):
    # Verbindungen werden je Aufruf geöffnet: acht Fäden, die sich um dieselben und um eigene Zeilen streiten
    def lauf(faden):
        fehler = 0
        for i in range(40):
            try:
                _melden(i, client="PC", js="1.15.107")                       # alle Fäden: dieselben 40 Postfächer
                _melden(1000 + faden * 100 + i, client="Web")                 # je Faden eigene Postfächer
            except Exception:
                fehler += 1
        return fehler
    with ThreadPoolExecutor(max_workers=8) as pool:
        fehler = sum(pool.map(lauf, range(8)))
    assert fehler == 0, "kein „database is locked“ unter gleichzeitigen Schreibern"
    z = _zeilen()
    gemeinsam = [r for r in z if r[1] == "PC"]
    assert len(gemeinsam) == 40 and len({(r[0], r[1]) for r in z}) == len(z)
    assert len([r for r in z if r[1] == "Web"]) == 8 * 40


def test_zwei_gleichzeitige_uebernahmen_ergeben_keine_doppel(betreut):
    betreut[al.ALTER_ORT] = {p: {c: dict(e) for c, e in cl.items()} for p, cl in ALT.items()}
    start = threading.Barrier(4)

    def versuch(_):
        start.wait()
        return len(al.stand_je_client("anna@firma.example", T0))
    # `_schluessel` des Fixtures lässt anna@firma.example zu; jede Verbindung wäre „erste“ ihres Fadens
    al._zuruecksetzen()
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(versuch, range(4))) == [2, 2, 2, 2]
    assert len(_zeilen()) == 3


# ── Anzeige im Postfach-Status ───────────────────────────────────────────────────────────────

def test_postfach_status_zeigt_den_zaehler_nur_wenn_postfaecher_fehlen():
    from pathlib import Path
    html = (Path(__file__).resolve().parent.parent / "app/webui/templates/mailboxes.html").read_text(encoding="utf-8")
    assert "{% if laufzeit_nicht_gemessen.anzahl %}" in html
    assert "Postfächer nicht gemessen (Grenze {{ laufzeit_nicht_gemessen.grenze }})" in html
    route = (Path(__file__).resolve().parent.parent / "app/webui/routen/mailboxes.py").read_text(encoding="utf-8")
    assert '"laufzeit_nicht_gemessen": __import__("addin_laufzeit").nicht_gemessen()' in route


def test_messdatei_gehoert_nicht_ins_backup():
    import backup_manager
    for name in ("addin_laufzeit.db", "addin_laufzeit.db-wal", "addin_laufzeit.db-shm"):
        assert name in backup_manager._EXCLUDE_DATA_FILES


def test_datenbank_und_wal_sind_nur_fuer_den_besitzer_lesbar(betreut):
    import stat
    _melden(1)
    for datei in (al._DB, al._DB.with_name(al._DB.name + "-wal")):
        if datei.exists():
            assert stat.S_IMODE(datei.stat().st_mode) & 0o077 == 0, datei.name


# ── Sammelabruf für Läufe über viele Postfächer ──────────────────────────────────────────────

def test_sammelabruf_liefert_dasselbe_wie_der_einzelabruf(betreut, monkeypatch):
    monkeypatch.setattr(al, "_schluessel", lambda a: (a or "").strip().lower() if (a or "").endswith("@firma.example") else "")
    for i in range(1, 6):
        _melden(i, client="PC", js="1.15.100" if i % 2 else "1.15.107")
        _melden(i, client="PC" + al.SENDEN, js="1.0.0")
    _melden(2, client="Web")
    bestand = al.bestand_laden(T0)
    # der Sammelabruf ordnet über den Schlüsselindex der Konfiguration zu
    bestand["schluessel"] = {f"person{i:05d}@firma.example": f"person{i:05d}@firma.example" for i in range(1, 7)}
    for art in ("verfassen", "senden"):
        for i in range(1, 7):                                       # 6 hat nie gemeldet
            a = f"person{i:05d}@firma.example"
            assert al.stand_je_client(a, T0, art, bestand=bestand) == al.stand_je_client(a, T0, art), (art, a)


def test_sammelabruf_fragt_die_datenbank_nicht_je_postfach(betreut, monkeypatch):
    _melden(1)
    bestand = al.bestand_laden(T0)
    bestand["schluessel"] = {"person00001@firma.example": "person00001@firma.example"}

    def verboten(*a, **k):
        raise AssertionError("Datenbankzugriff trotz geladenem Bestand")
    monkeypatch.setattr(al, "_verbinden", verboten)
    monkeypatch.setattr(al, "_schluessel", verboten)
    assert len(al.stand_je_client("person00001@firma.example", T0, bestand=bestand)) == 1
    assert al.stand_je_client("unbekannt@firma.example", T0, bestand=bestand) == []
    assert al.stand_je_client("", T0, bestand=bestand) == []


def test_sammelabruf_zeigt_keine_abgelaufenen_zeilen(betreut):
    _melden(1, zeit=T0 - timedelta(days=30))
    bestand = al.bestand_laden(T0)
    assert bestand["zeilen"] == {}


def test_gesundheitslauf_laedt_die_messung_einmal_und_reicht_sie_weiter():
    """run_all_checks lädt den Bestand EINMAL und gibt ihn an jedes Postfach; _check_addins und
    _laufzeit_dazu reichen ihn an die Abfrage weiter (sonst bliebe es bei einer Verbindung und einem
    Indexaufbau je Postfach und Add-in)."""
    from pathlib import Path
    q = (Path(__file__).resolve().parent.parent / "app/health_check.py").read_text(encoding="utf-8")
    assert q.count("run_in_executor(None, addin_laufzeit.bestand_laden)") == 1
    assert "_laufzeit=laufzeit)" in q
    assert "laufzeit=_laufzeit," in q
    assert "_laufzeit_dazu(ergebnis[art], email, art, laufzeit)" in q
    assert "al.stand_je_client(email, art=art, bestand=bestand)" in q
