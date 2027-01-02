"""Stromausfall an jeder Stelle: Zurückspielen und der Weg zurück auf heute werden nach einer Umbenennung unterbrochen
und müssen mit --fortsetzen bzw. --heute ohne Verlust zu Ende gehen."""
import os, sqlite3
from pathlib import Path
import pytest
from test_vor_update_sicherung import anlage, _nach_der_sicherung, vs  # noqa

class Strom(BaseException): pass

# Obergrenzen der Abbruchstellen je Ablauf. Die Zahl hängt von der Plattform ab (macOS zählt mehr als Linux); ein Fall
# hinter der letzten Stelle prüft den ununterbrochenen Lauf (kein Skip, tests/skip_grenze.py).
# test_zahl_der_stellen_stimmt wird rot, sobald eine Stelle hinter der Obergrenze läge.
UMBENENNUNGEN_ZURUECK, UMBENENNUNGEN_HEUTE, STELLEN_ZURUECK, STELLEN_HEUTE = 11, 25, 21, 41

def _bei(monkeypatch, k):
    """Strom weg unmittelbar nach dem k-ten os.rename/os.replace."""
    er, n = os.rename, {"n": 0}
    def r(a, z):
        x = er(a, z); n["n"] += 1
        if n["n"] == k: raise Strom()
        return x
    monkeypatch.setattr(vs.os, "rename", r)
    return er, n

def _pruef(a):
    """Nichts Unwiederbringliches fehlt am heutigen Ort."""
    f = []
    for rel, soll in (("mail_audit.db", b"audit-neu"), ("logs/gateway.log", b"protokoll"), ("notbetrieb/schatten.db", b"y"*1000)):
        p = a.d / rel
        if not p.exists() or p.read_bytes() != soll: f.append(rel)
    if not (a.d / "held_mails" / "b.eml").exists(): f.append("held_mails/b.eml")
    return f

def _halb(anlage):
    b = _nach_der_sicherung(anlage)
    (anlage.daten.parent / "up_scheitert").write_text("")
    with pytest.raises(vs.Abbruch):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    (anlage.daten.parent / "up_scheitert").unlink()
    return b

@pytest.mark.parametrize("weg", ["fortsetzen", "heute"])
@pytest.mark.parametrize("k", range(1, UMBENENNUNGEN_ZURUECK + 1))
def test_strom_beim_zurueckspielen(anlage, monkeypatch, k, weg):
    b = _nach_der_sicherung(anlage)
    er, n = _bei(monkeypatch, k)
    try:
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
        assert _pruef(anlage) == [], "ohne Abbruch (k hinter der letzten Stelle) fehlt nichts"
        return
    except Strom: pass
    monkeypatch.setattr(vs.os, "rename", er)
    vs.zurueckspielen(anlage.gw, None, ja=True, fortsetzen=weg == "fortsetzen", heute=weg == "heute")
    assert _pruef(anlage) == []

@pytest.mark.parametrize("k", range(1, UMBENENNUNGEN_HEUTE + 1, 3))
def test_strom_waehrend_heute(anlage, monkeypatch, k):
    _halb(anlage)
    (anlage.d / "held_mails" / "neu.eml").write_text("angenommen")
    er, n = _bei(monkeypatch, k)
    try:
        vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
        assert _pruef(anlage) == [] and (anlage.d / "held_mails" / "neu.eml").exists(), "ohne Abbruch (k hinter der letzten Stelle) fehlt nichts"
        return
    except Strom: pass
    monkeypatch.setattr(vs.os, "rename", er)
    vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    assert _pruef(anlage) == [] and (anlage.d / "held_mails" / "neu.eml").exists()

def test_wal_gehoert_zur_datenbank(anlage):
    _halb(anlage)
    jung = sqlite3.connect(anlage.d / "portal.db")
    jung.execute("PRAGMA wal_autocheckpoint=0")
    jung.execute("INSERT INTO abruf (wer) VALUES ('im halben start')"); jung.commit()   # nur im -wal, wie nach kill
    import shutil
    for p in anlage.d.glob("portal.db*"): shutil.copy2(p, anlage.d.parent / ("x" + p.name))
    jung.close()
    for p in anlage.d.glob("portal.db*"): p.unlink()
    for p in anlage.d.parent.glob("xportal.db*"): os.replace(p, anlage.d / p.name[1:])
    vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    c = sqlite3.connect(anlage.d / "portal.db")
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert c.execute("SELECT count(*) FROM abruf WHERE wer='im halben start'").fetchone()[0] == 1

def test_neuer_ordner_aus_halbem_start(anlage):
    import shutil
    b = _nach_der_sicherung(anlage)
    _h = anlage.d / "sammel_festhalten.jsonl"
    (anlage.daten.parent / "up_scheitert").write_text("")
    with pytest.raises(vs.Abbruch):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    (anlage.daten.parent / "up_scheitert").unlink()
    (anlage.d / "portal").mkdir(exist_ok=True); (anlage.d / "portal" / "m.eml").write_text("neu")
    s = vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    assert (anlage.d / "portal" / "m.eml").exists(), s.get("aus_dem_start")


def _bei_jedem(monkeypatch, k):
    """Strom weg unmittelbar nach dem k-ten os.rename ODER os.replace. os.replace trägt auch jedes Schreiben des Standes
    (zurueck.json), damit ist jede dieser Stellen eine Abbruchstelle."""
    er, ep, n = os.rename, os.replace, {"n": 0}

    def zaehlen(echt):
        def f(a, z):
            x = echt(a, z)
            n["n"] += 1
            if n["n"] == k:
                raise Strom()
            return x
        return f
    monkeypatch.setattr(vs.os, "rename", zaehlen(er))
    monkeypatch.setattr(vs.os, "replace", zaehlen(ep))
    return (er, ep), n


def _strom_zurueck(monkeypatch, echt):
    monkeypatch.setattr(vs.os, "rename", echt[0])
    monkeypatch.setattr(vs.os, "replace", echt[1])


@pytest.mark.parametrize("weg", ["fortsetzen", "heute"])
@pytest.mark.parametrize("k", range(1, STELLEN_ZURUECK + 1))
def test_strom_an_jeder_stelle_beim_zurueckspielen(anlage, monkeypatch, k, weg):
    b = _nach_der_sicherung(anlage)
    echt, n = _bei_jedem(monkeypatch, k)
    try:
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
        assert _pruef(anlage) == [], "ohne Abbruch (k hinter der letzten Stelle) fehlt nichts"
        return
    except Strom:
        pass
    _strom_zurueck(monkeypatch, echt)
    try:
        vs.zurueckspielen(anlage.gw, None, ja=True, fortsetzen=weg == "fortsetzen", heute=weg == "heute")
    except vs.Abbruch as exc:
        # Vor dem ersten Schreiben des Standes ist nichts begonnen: dann gibt es nichts fortzusetzen.
        assert "kein unterbrochenes" in str(exc), exc
    assert _pruef(anlage) == []


@pytest.mark.parametrize("k", range(1, STELLEN_HEUTE + 1))
def test_strom_an_jeder_stelle_waehrend_heute(anlage, monkeypatch, k):
    _halb(anlage)
    (anlage.d / "held_mails" / "neu.eml").write_text("angenommen")
    (anlage.d / "portal").mkdir(exist_ok=True)
    (anlage.d / "portal" / "m.eml").write_text("neu im halben Start")
    echt, n = _bei_jedem(monkeypatch, k)
    try:
        vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
        assert _pruef(anlage) == [] and (anlage.d / "held_mails" / "neu.eml").exists(), "ohne Abbruch (k hinter der letzten Stelle) fehlt nichts"
        return
    except Strom:
        pass
    _strom_zurueck(monkeypatch, echt)
    import json
    s = json.loads(vs._stand_datei(anlage.gw).read_text(encoding="utf-8"))
    if s["phase"] == "fertig":                 # nach dem letzten Schreiben: schon zu Ende, samt Start
        assert s["gestartet"] is True
        with pytest.raises(vs.Abbruch, match="kein unterbrochenes"):
            vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    else:
        with pytest.raises(vs.Abbruch, match="mit --heute fort"):
            vs.zurueckspielen(anlage.gw, None, ja=True, fortsetzen=True, heute=False)
        s = vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    assert _pruef(anlage) == []
    assert (anlage.d / "held_mails" / "neu.eml").exists() and (anlage.d / "portal" / "m.eml").exists()
    assert not list(anlage.d.rglob("*.tausch")), "kein halber Tausch bleibt liegen"
    assert {"data/held_mails", "data/portal"} <= set(s["aus_dem_start"]), s["aus_dem_start"]
    assert s["phase"] == "fertig" and s["gestartet"] is True


def _heute_vorbereiten(anlage, mit_portal):
    """Wie in test_strom_waehrend_heute (ohne Portal) bzw. test_strom_an_jeder_stelle_waehrend_heute (mit)."""
    _halb(anlage)
    (anlage.d / "held_mails" / "neu.eml").write_text("angenommen")
    if mit_portal:
        (anlage.d / "portal").mkdir(exist_ok=True)
        (anlage.d / "portal" / "m.eml").write_text("neu im halben Start")


@pytest.mark.parametrize("fall", ["umbenennungen_zurueck", "umbenennungen_heute", "stellen_zurueck", "stellen_heute"])
def test_zahl_der_stellen_stimmt(anlage, monkeypatch, fall):
    """Ohne Abbruch gezählt: Jede Stelle des Ablaufs liegt innerhalb der Fälle, die die Tests oben prüfen."""
    soll = {"umbenennungen_zurueck": UMBENENNUNGEN_ZURUECK, "umbenennungen_heute": UMBENENNUNGEN_HEUTE,
            "stellen_zurueck": STELLEN_ZURUECK, "stellen_heute": STELLEN_HEUTE}[fall]
    zurueck = fall.endswith("zurueck")
    b = _nach_der_sicherung(anlage) if zurueck else None
    if not zurueck:
        _heute_vorbereiten(anlage, mit_portal=fall == "stellen_heute")
    _, n = (_bei(monkeypatch, 0) if fall.startswith("umbenennungen") else _bei_jedem(monkeypatch, 0))
    if zurueck:
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    else:
        vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    assert 0 < n["n"] <= soll, f"{fall}: {n['n']} Stellen, die Fälle decken nur {soll} ab"
