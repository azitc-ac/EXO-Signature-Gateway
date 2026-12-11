"""Postfach-Gesundheit in eigener sqlite-Datei (gesundheit_store): Schreibweg, Übernahme aus
settings.json und die Regel, dass nichts mehr aus settings.json liest oder dorthin schreibt."""
import re
import sqlite3
import threading
from pathlib import Path

import pytest

import gesundheit_store as gs
import settings_store

APP = Path(__file__).resolve().parent.parent / "app"
TOOLS = Path(__file__).resolve().parent.parent / "tools"


def test_schreiben_holen_und_kopien():
    gs.schreiben({"a@firma.example": {"overall": "ok", "checks": {"x": {"status": "ok"}}}})
    e = gs.holen("a@firma.example")
    assert e["overall"] == "ok"
    e["overall"] = "error"                       # eine Kopie: der Bestand bleibt
    assert gs.holen("a@firma.example")["overall"] == "ok"
    assert gs.holen("fehlt@firma.example") == {}
    assert set(gs.holen_viele(["a@firma.example", "fehlt@firma.example"])) == {"a@firma.example"}


def test_holen_viele_ueber_die_blockgrenze():
    viele = {f"p{i}@firma.example": {"overall": "ok"} for i in range(gs._BLOCK * 2 + 7)}
    gs.schreiben(viele)
    assert gs.anzahl() == len(viele)
    assert len(gs.holen_viele(list(viele))) == len(viele)
    assert gs.entfernen(list(viele)) == len(viele) and gs.anzahl() == 0


def test_aendern_verliert_keine_gleichzeitige_aenderung():
    """Lesen-Ändern-Schreiben ist EINE Transaktion: acht Fäden zählen je 25 hoch, nichts geht verloren."""
    gs.schreiben({"z@firma.example": {"n": 0}})
    fehler = []

    def lauf():
        try:
            for _ in range(25):
                gs.aendern(["z@firma.example"],
                           lambda alt: {"z@firma.example": {"n": alt["z@firma.example"]["n"] + 1}})
        except Exception as e:                    # noqa: BLE001
            fehler.append(e)
    faeden = [threading.Thread(target=lauf) for _ in range(8)]
    [t.start() for t in faeden]
    [t.join() for t in faeden]
    assert not fehler, fehler
    assert gs.holen("z@firma.example")["n"] == 200


def test_aendern_schreibt_nichts_wenn_die_funktion_wirft():
    gs.schreiben({"a@firma.example": {"n": 1}})

    def kaputt(alt):
        raise RuntimeError("x")
    with pytest.raises(RuntimeError):
        gs.aendern(["a@firma.example"], kaputt)
    assert gs.holen("a@firma.example") == {"n": 1}


def test_behalten_entfernt_nicht_mehr_konfigurierte_ohne_auf_die_schreibweise_zu_achten():
    gs.schreiben({"A@Firma.example": {"o": 1}, "b@firma.example": {"o": 2}, "weg@firma.example": {"o": 3}})
    weg = gs.behalten({"a@firma.example", "b@firma.example"})
    assert weg == ["weg@firma.example"] and set(gs.alle()) == {"A@Firma.example", "b@firma.example"}


def test_defekte_zeile_zaehlt_als_leer(tmp_path):
    gs.schreiben({"a@firma.example": {"o": 1}})
    con = sqlite3.connect(str(gs._DB))
    con.execute("UPDATE gesundheit SET daten='{kaputt' WHERE postfach='a@firma.example'")
    con.commit()
    con.close()
    assert gs.holen("a@firma.example") == {}


def test_zusammenfassung_zaehlt_und_kuerzt():
    gs.schreiben({**{f"ok{i}@firma.example": {"overall": "ok"} for i in range(30)},
                  **{f"f{i}@firma.example": {"overall": "error"} for i in range(5)}})
    z = gs.zusammenfassung(max_eintraege=3)
    assert z["anzahl"] == 35 and z["je_status"] == {"ok": 30, "error": 5}
    assert z["auffaellig_gesamt"] == 5 and len(z["eintraege"]) == 3
    assert all(e["overall"] == "error" for e in z["eintraege"].values())


# ── Übernahme aus settings.json ────────────────────────────────────────────────

@pytest.fixture
def alter_bestand(monkeypatch):
    stand = {"MAILBOX_HEALTH": {"a@firma.example": {"overall": "ok", "checks": {}},
                                "b@firma.example": {"overall": "error", "checks": {}}}}
    entfernt = []
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: stand.get(k, d))
    monkeypatch.setattr(settings_store, "entfernen", lambda k: entfernt.append(k) or stand.pop(k, None) is not None)
    return stand, entfernt


def test_uebernahme_aus_settings_json_und_schluessel_wird_entfernt(alter_bestand):
    stand, entfernt = alter_bestand
    assert set(gs.alle()) == {"a@firma.example", "b@firma.example"}
    assert entfernt == ["MAILBOX_HEALTH"] and "MAILBOX_HEALTH" not in stand


def test_uebernahme_ist_wiederholbar_und_die_datenbank_gewinnt(alter_bestand):
    stand, entfernt = alter_bestand
    gs._DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(gs._DB))
    con.execute("CREATE TABLE gesundheit (postfach TEXT PRIMARY KEY, daten TEXT NOT NULL) WITHOUT ROWID")
    con.execute("INSERT INTO gesundheit VALUES ('a@firma.example', '{\"overall\": \"neu\"}')")
    con.commit()
    con.close()
    assert gs.holen("a@firma.example") == {"overall": "neu"}, "ein vorhandener Eintrag wird nicht überschrieben"
    assert "b@firma.example" in gs.alle()
    # zweites Öffnen (Neustart): nichts mehr zu übernehmen, nichts doppelt
    gs._zuruecksetzen()
    stand["MAILBOX_HEALTH"] = {"a@firma.example": {"overall": "alt"}}
    assert gs.holen("a@firma.example") == {"overall": "neu"}


def test_uebernahme_entfernt_den_schluessel_nicht_vor_dem_festschreiben(monkeypatch):
    """Scheitert das Schreiben, bleibt der alte Bestand in settings.json."""
    stand = {"MAILBOX_HEALTH": {"a@firma.example": {"overall": "ok"}}}
    entfernt = []
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: stand.get(k, d))
    monkeypatch.setattr(settings_store, "entfernen", lambda k: entfernt.append(k))

    def kaputt(sql, *a):
        raise sqlite3.OperationalError("disk I/O error")
    echt = sqlite3.connect

    class _Verb:
        def __init__(self, con):
            self._c = con

        def execute(self, sql, *a):
            if sql.startswith("BEGIN"):
                raise sqlite3.OperationalError("disk I/O error")
            return self._c.execute(sql, *a)

        def __getattr__(self, n):
            return getattr(self._c, n)
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: _Verb(echt(*a, **k)))
    with pytest.raises(sqlite3.OperationalError):
        gs.alle()
    assert entfernt == [] and "MAILBOX_HEALTH" in stand


# ── nichts liest oder schreibt den alten Ort ───────────────────────────────────

ERLAUBT = {"gesundheit_store.py": "Quelle der Übernahme", "settings_store.py": "INTERNAL_KEYS (bis zur Übernahme)"}


def test_kein_code_liest_oder_schreibt_mailbox_health_in_settings_json():
    treffer = []
    for wurzel in (APP, TOOLS):
        for p in wurzel.rglob("*.py"):
            if "__pycache__" in p.parts or p.name in ERLAUBT:
                continue
            for n, zeile in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"""["']MAILBOX_HEALTH["']""", zeile):
                    treffer.append(f"{p.relative_to(APP.parent)}:{n}: {zeile.strip()[:90]}")
    assert not treffer, "Gesundheit liegt in gesundheit_store, nicht in settings.json:\n" + "\n".join(treffer)


def test_der_alte_schluessel_bleibt_bis_zur_uebernahme_deklariert():
    """In OBSOLETE_KEYS würde die Bereinigung beim Start den Bestand VOR der Übernahme löschen."""
    assert "MAILBOX_HEALTH" in settings_store.INTERNAL_KEYS
    assert "MAILBOX_HEALTH" not in settings_store.OBSOLETE_KEYS


def test_gesundheit_gehoert_nicht_in_die_sicherung():
    """Abgeleiteter Zustand (der nächste Prüflauf erzeugt ihn neu); eine im Betrieb kopierte
    WAL-Datenbank wäre zudem nicht konsistent."""
    import backup_manager
    for name in ("mailbox_health.db", "mailbox_health.db-wal", "mailbox_health.db-shm"):
        assert name in backup_manager._EXCLUDE_DATA_FILES
