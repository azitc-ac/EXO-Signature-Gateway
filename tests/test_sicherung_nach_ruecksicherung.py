"""War die automatische Sicherung an der Quelle an, fehlt sie nach der Rücksicherung: Aufgabe und Abnahme sagen das, statt
„entfällt“. War sie aus, keine Meldung. Der Vermerk im Backup trägt weder Zugang noch Kennwort noch Ordner."""
import io
import json
import zipfile

import pytest
from test_backup_passwort import bm, client  # noqa: F401
from test_gateway_sicherung import WORT, an  # noqa: F401

VERMERK = "data/sicherung_vorher.json"


def _aufgabe():
    import aufgaben
    return next(a for a in aufgaben.AUFGABEN if a.kennung == "sicherung").pruefung()


def _neuer_server(gs, daten: bytes):
    """Wie ein leerer Server: keine eigene Sicherung, dann alles aus dem Backup eingespielt."""
    gs._pfad().unlink()
    gs.backup_manager.restore_backup(daten)


def test_an_der_quelle_an_gibt_nach_der_ruecksicherung_eine_aufgabe(an):  # noqa: F811
    client, _, frei, gs = an
    import abnahme
    daten, _ = gs.backup_manager.create_backup()
    with zipfile.ZipFile(io.BytesIO(daten)) as zf:
        roh = zf.read(VERMERK).decode()
    assert json.loads(roh) == {"ein": True, "ziel": "ordner"} and WORT not in roh and str(frei) not in roh
    _neuer_server(gs, daten)
    for p in (abnahme._automatische_sicherung(), _aufgabe()):
        assert p["zustand"] == abnahme.OFFEN and "Ordner" in p["befund"] and "Aus lassen" in p["zu_tun"], p
    assert client.get("/api/sicherung/stand").json()["vorher"] == "Ordner"
    # Ein Backup des neuen Servers trägt den alten Vermerk nicht weiter: Hier ist die Sicherung aus.
    with zipfile.ZipFile(io.BytesIO(gs.backup_manager.create_backup()[0])) as zf:
        assert VERMERK not in zf.namelist()


def test_aus_lassen_beendet_die_meldung(an):  # noqa: F811
    client, _, _, gs = an
    import abnahme
    _neuer_server(gs, gs.backup_manager.create_backup()[0])
    d = client.post("/api/sicherung/aus-lassen").json()
    assert d["ok"] and d["vorher"] == "" and abnahme._automatische_sicherung()["zustand"] == abnahme.ENTFAELLT


def test_neu_eingerichtet_beendet_die_meldung(an, tmp_path):  # noqa: F811
    client, _, frei, gs = an
    import abnahme
    _neuer_server(gs, gs.backup_manager.create_backup()[0])
    r = client.post("/api/sicherung/einschalten", json={"ziel": "ordner", "ordner": str(frei), "uhrzeit": "03:15", "kennwort": WORT})
    assert r.status_code == 200 and r.json()["vorher"] == ""
    assert abnahme._automatische_sicherung()["zustand"] == abnahme.OK
    client.post("/api/sicherung/ausschalten")
    assert abnahme._automatische_sicherung()["zustand"] == abnahme.ENTFAELLT, "bewusst ausgeschaltet: keine alte Meldung"


def test_an_der_quelle_aus_keine_meldung(an):  # noqa: F811
    client, _, _, gs = an
    import abnahme
    client.post("/api/sicherung/ausschalten")
    daten, _ = gs.backup_manager.create_backup()
    with zipfile.ZipFile(io.BytesIO(daten)) as zf:
        assert VERMERK not in zf.namelist()
    _neuer_server(gs, daten)
    assert abnahme._automatische_sicherung()["zustand"] == abnahme.ENTFAELLT and _aufgabe()["zustand"] == abnahme.ENTFAELLT


@pytest.mark.parametrize("inhalt", ["kaputt", "[]", '{"ein": false, "ziel": "ordner"}'])
def test_unlesbarer_vermerk_meldet_nichts(an, inhalt):  # noqa: F811
    client, _, _, gs = an
    import abnahme
    client.post("/api/sicherung/ausschalten")
    (gs.backup_manager.DATA_DIR / "sicherung_vorher.json").write_text(inhalt)
    assert abnahme._automatische_sicherung()["zustand"] == abnahme.ENTFAELLT
