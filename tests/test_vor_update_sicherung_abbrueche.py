"""Zurückspielen mit Abbrüchen: Strom weg mitten im Verschieben, halber Start, Zeitüberschreitung von docker, Dateien,
die im laufenden Betrieb verschwinden, lange Pfade und Reste früherer Läufe."""
import os, subprocess
from pathlib import Path
import pytest
from test_vor_update_sicherung import anlage, _nach_der_sicherung, vs  # noqa

def _zweimal_strom(anlage, monkeypatch):
    """Strom weg, nachdem verschoben, aber bevor kopiert ist; --fortsetzen; dann scheitert etwas."""
    b = _nach_der_sicherung(anlage)
    echt_k, echt_r = vs._kopieren, os.rename
    zahl = {"n": 0}
    def r(a, z):
        x = echt_r(a, z)
        if Path(a).name == "mail_audit.db":
            raise KeyboardInterrupt("Strom weg")
        return x
    monkeypatch.setattr(vs.os, "rename", r)
    with pytest.raises(KeyboardInterrupt):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    monkeypatch.setattr(vs.os, "rename", echt_r)
    def voll(q, z):
        raise OSError(28, "No space left on device", str(z))
    monkeypatch.setattr(vs, "_kopieren", voll)
    with pytest.raises(vs.Abbruch):
        vs.zurueckspielen(anlage.gw, None, ja=True, fortsetzen=True, heute=False)

def test_mailprotokoll_bleibt_nach_abbruch_und_fehler_beim_fortsetzen(anlage, monkeypatch):
    _zweimal_strom(anlage, monkeypatch)
    rest = [str(p.relative_to(anlage.daten)) for p in anlage.daten.rglob("mail_audit.db")]
    assert rest == ["data/mail_audit.db"], f"Mailprotokoll: {rest}"

def test_heute_haelt_laufende_container_an(anlage):
    b = _nach_der_sicherung(anlage)
    (anlage.daten.parent / "up_scheitert").write_text("")
    with pytest.raises(vs.Abbruch):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    (anlage.daten.parent / "up_scheitert").unlink()
    # halb gestartet: das alte Gateway lief und hat eine Mail zurückgehalten
    (anlage.d / "held_mails" / "neu.eml").write_text("angenommen")
    vor = len(anlage.aufrufe().splitlines())
    vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    danach = anlage.aufrufe().splitlines()[vor:]
    assert any("compose stop" in z for z in danach), "kein Anhalten vor dem Umbenennen"

def test_heute_behaelt_mail_aus_halbem_start(anlage):
    b = _nach_der_sicherung(anlage)
    (anlage.daten.parent / "up_scheitert").write_text("")
    with pytest.raises(vs.Abbruch):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)
    (anlage.daten.parent / "up_scheitert").unlink()
    (anlage.d / "held_mails" / "neu.eml").write_text("angenommen")
    s = vs.zurueckspielen(anlage.gw, None, ja=False, fortsetzen=False, heute=True)
    assert (anlage.d / "held_mails" / "neu.eml").exists() or "neu.eml" in str(s), "zurückgehaltene Mail liegt unerwähnt beiseite"

def test_zurueckspielen_mit_verschwindender_datei(anlage, monkeypatch, capsys):
    b = _nach_der_sicherung(anlage)
    echt = os.walk
    def walk(o, *a, **k):
        for w, ds, fs in echt(o, *a, **k):
            yield w, ds, fs + (["gerade_zugestellt.eml"] if Path(w).name == "held_mails" else [])
    monkeypatch.setattr(vs.os, "walk", walk)
    rc = vs.main(["zurueckspielen", str(anlage.gw), b["datei"], "--ja"])
    assert rc == 0

def test_zeitueberschreitung_beim_anhalten_ist_ein_abbruch(anlage, monkeypatch):
    b = _nach_der_sicherung(anlage)
    echt = vs._docker
    def d(repo, *a):
        if a[0] == "stop":
            raise subprocess.TimeoutExpired("docker", 1800)
        return echt(repo, *a)
    monkeypatch.setattr(vs, "_docker", d)
    with pytest.raises(vs.Abbruch):
        vs.zurueckspielen(anlage.gw, Path(b["datei"]), ja=True, fortsetzen=False, heute=False)

def test_sicherung_mit_langem_pfad(anlage):
    p = anlage.d / "smime" / ("o" * 120)
    p.mkdir()
    (p / ("d" * 150 + ".pem")).write_text("x")
    vs.sichern(anlage.gw, "1.6.0", anlage.commits[1], "release")

def test_stapelrest_frueherer_sicherung_wird_geraeumt(anlage):
    alt = anlage.gw / ".git" / "vor-update-stapel-99999999"
    alt.mkdir(); (alt / "data__settings.json").write_text("geheim")
    vs.sichern(anlage.gw, "1.6.0", anlage.commits[1], "release")
    assert not alt.exists()
