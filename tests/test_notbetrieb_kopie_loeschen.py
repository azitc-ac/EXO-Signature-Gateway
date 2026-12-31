"""„Kopie löschen“ und unlesbare Kopien des Ausfallschutzes (notbetrieb_schluessel).

Geprüft: „Kopie löschen“ lässt die Schlüsseldatei stehen, sodass die neu aufgebaute Kopie nach einem Neustart mit
derselben Passphrase lesbar ist; die Zustände ungesichert, verwaist und unlesbar mit ihrem Ausweg; keine Route antwortet
mit 500; nur „file is not a database“ gilt als unlesbar."""
from __future__ import annotations

import shutil

import pytest

import abnahme
import notbetrieb
import notbetrieb_schluessel as nbs
from test_notbetrieb_seite_gesperrt import _admin
from test_notbetrieb_webmail import TEXT_MAIL, schatten  # noqa: F401


def _neu_starten():
    """Wie ein Neustart: Schlüssel und Probe-Ergebnisse sind aus dem Speicher."""
    nbs.vergessen()
    nbs._probe.clear()


def _einrichten() -> str:
    """Einrichten (übernimmt den Schlüssel, mit dem das Fixture die Kopie angelegt hat) und eine Mail ablegen."""
    passphrase = nbs.einrichten()["passphrase"]
    notbetrieb.lokal_ablegen("a@firma.at", "inbox", TEXT_MAIL)
    return passphrase


def _lesbar(postfach="a@firma.at") -> int:
    with notbetrieb._conn() as c:
        return c.execute("SELECT COUNT(*) FROM mails WHERE postfach=?", (postfach,)).fetchone()[0]


# ── Kopie löschen ────────────────────────────────────────────────────────────

def test_kopie_loeschen_behaelt_schluessel_und_ueberlebt_den_neustart(schatten):  # noqa: F811
    passphrase = nbs.einrichten()["passphrase"]
    notbetrieb.lokal_ablegen("a@firma.at", "inbox", TEXT_MAIL)
    with notbetrieb._conn() as c:
        c.execute("UPDATE mails SET zurueck='2026-12-31T00:00:00Z' WHERE herkunft=?", (notbetrieb.LOKAL,))
        c.commit()
    erg = notbetrieb.schatten_loeschen()
    assert erg["ok"], erg
    assert (notbetrieb._wurzel() / "schluessel.json").is_file()
    assert not (notbetrieb._wurzel() / "schatten.db").exists()
    assert nbs.zustand() == "entsperrt"
    # Neu aufbauen, neu starten, mit DERSELBEN Passphrase entsperren: lesbar.
    notbetrieb.lokal_ablegen("a@firma.at", "inbox", TEXT_MAIL)
    _neu_starten()
    assert nbs.zustand() == "gesperrt"
    assert nbs.entsperren(passphrase)
    assert nbs.zustand() == "entsperrt" and _lesbar() == 1


def test_kopie_loeschen_verweigert_bei_lokaler_post_und_im_notfall(schatten, monkeypatch):  # noqa: F811
    erg = notbetrieb.schatten_loeschen()
    assert not erg["ok"] and (notbetrieb._wurzel() / "schatten.db").exists()
    monkeypatch.setattr(notbetrieb, "ausgerufen", lambda: True)
    erg = notbetrieb.schatten_loeschen()
    assert not erg["ok"] and "ausgerufen" in erg["error"]


def test_menue_verschwindet_wenn_aus_und_nur_die_schluesseldatei_bleibt(schatten):  # noqa: F811
    nbs.einrichten()
    with notbetrieb._conn() as c:
        c.execute("UPDATE mails SET zurueck='2026-12-31T00:00:00Z'")
        c.commit()
    schatten["NOTBETRIEB_AKTIV"] = False
    assert notbetrieb.sichtbar()                       # Kopie liegt noch: Seite bleibt erreichbar
    assert notbetrieb.schatten_loeschen()["ok"]
    assert (notbetrieb._wurzel() / "schluessel.json").is_file()
    assert not notbetrieb.sichtbar()                   # nur die Schlüsseldatei: kein Menüpunkt mehr
    schatten["NOTBETRIEB_AKTIV"] = True                # wieder an: dieselbe Verschlüsselung gilt
    assert notbetrieb.sichtbar() and nbs.zustand() == "entsperrt"


# ── ungesichert: Schlüssel im Speicher, Datei fehlt ─────────────────────────

def test_ungesichert_rettung_ueber_neue_passphrase_mit_lokaler_post(schatten, monkeypatch):  # noqa: F811
    """Der Mailverlust-Fall: Im Notbetrieb angenommene Post liegt nur in der Kopie, die Schlüsseldatei ist weg."""
    nbs.einrichten()
    notbetrieb.lokal_ablegen("a@firma.at", "inbox", TEXT_MAIL.replace(b"Nur Text", b"Nur hier"))
    vorher = _lesbar()
    (notbetrieb._wurzel() / "schluessel.json").unlink()
    assert nbs.zustand() == "ungesichert"
    p = abnahme._notbetrieb_kopie_lesbar()
    assert p["zustand"] == abnahme.OFFEN and "Neue Passphrase erzeugen" in p["zu_tun"]
    import aufgaben
    monkeypatch.setattr(aufgaben, "_eingerichtet", lambda: True)
    aufgaben.vergessen()
    assert any(a["kennung"] == "notbetrieb-kopie-lesbar" for a in aufgaben.offene())
    neu = nbs.passphrase_neu_setzen()
    assert nbs.zustand() == "entsperrt"
    _neu_starten()
    assert nbs.entsperren(neu)
    assert _lesbar() == vorher


def test_ungesichert_einrichten_wird_verweigert(schatten):  # noqa: F811
    """Neu einrichten erzeugte einen neuen Schlüssel — die Kopie wäre verloren."""
    _einrichten()
    (notbetrieb._wurzel() / "schluessel.json").unlink()
    with pytest.raises(RuntimeError, match="neue Passphrase"):
        nbs.einrichten()
    assert _lesbar() >= 1


def test_abgleich_laeuft_auch_ungesichert(schatten, monkeypatch):  # noqa: F811
    import notbetrieb_rechte
    import scheduler
    gerufen = []
    monkeypatch.setattr(notbetrieb, "abgleich_alle", lambda *a, **k: gerufen.append(1))
    monkeypatch.setattr(notbetrieb, "profile_sichern", lambda *a, **k: None)
    monkeypatch.setattr(notbetrieb_rechte, "abgleichen", lambda *a, **k: None)
    monkeypatch.setattr(notbetrieb_rechte, "stand", lambda: {"ts": ""})
    nbs.einrichten()
    (notbetrieb._wurzel() / "schluessel.json").unlink()
    scheduler._sync_notbetrieb()
    assert gerufen == [1]


# ── verwaist: verschlüsselte Reste ohne Schlüsseldatei und Schlüssel ─────────

def test_verwaist_einrichten_legt_zur_seite_statt_500(schatten, monkeypatch):  # noqa: F811
    _einrichten()
    _neu_starten()
    (notbetrieb._wurzel() / "schluessel.json").unlink()
    assert nbs.zustand() == "verwaist"
    c = _admin(monkeypatch)
    seite = c.get("/notbetrieb")
    assert seite.status_code == 200 and 'id="nb-gefahr-zeile"' in seite.text and "Zur Seite legen und neu einrichten" in seite.text
    erg = nbs.einrichten()
    assert erg["beiseite"]["mails"] >= 1
    ordner = notbetrieb._wurzel() / erg["beiseite"]["ordner"].rsplit("/", 1)[-1]
    assert (ordner / "schatten.db").is_file() and (ordner / "mime").is_dir()
    assert nbs.zustand() == "entsperrt"
    notbetrieb.lokal_ablegen("a@firma.at", "inbox", TEXT_MAIL)
    assert _lesbar() == 1
    assert c.get("/notbetrieb").status_code == 200


# ── unlesbar: Datei passt nicht zum Schlüssel ────────────────────────────────

def _fremde_kopie_einsetzen(tmp_path):
    """Die Datenbank durch eine mit einem ANDEREN Schlüssel ersetzen (neue Datei, neuer Inode)."""
    db = notbetrieb._wurzel() / "schatten.db"
    alt = nbs._dek
    nbs._dek = b"\x01" * 32
    nbs._probe.clear()
    fremd = tmp_path / "fremd.db"
    import sqlcipher3
    con = sqlcipher3.connect(str(fremd))
    con.execute(f"PRAGMA key = \"x'{nbs.datenbank_schluessel()}'\"")
    con.execute("CREATE TABLE t (x)")
    con.commit()
    con.close()
    nbs._dek = alt
    for z in ("-wal", "-shm"):
        (notbetrieb._wurzel() / f"schatten.db{z}").unlink(missing_ok=True)
    shutil.copy(fremd, tmp_path / "fremd2.db")
    (tmp_path / "fremd2.db").replace(db)


def test_unlesbar_kein_500_und_zur_seite_legen_nur_auf_knopfdruck(schatten, monkeypatch, tmp_path):  # noqa: F811
    nbs.einrichten()
    _fremde_kopie_einsetzen(tmp_path)
    assert nbs.zustand() == "unlesbar"
    with pytest.raises(nbs.KopieUnlesbar):
        notbetrieb._conn()
    c = _admin(monkeypatch)
    seite = c.get("/notbetrieb")
    assert seite.status_code == 200 and 'id="nb-kopie-beiseite"' in seite.text
    assert (notbetrieb._wurzel() / "schatten.db").is_file()          # Seitenaufruf legt nichts zur Seite
    assert c.get("/api/notbetrieb/rechte").status_code == 423
    # Takt und Bereitschaft fassen sie nicht an und melden rot, nicht „Prüfung gescheitert“.
    import notbetrieb_bereitschaft
    punkte = notbetrieb_bereitschaft.pruefen(mit_netz=False)["punkte"]
    assert not any(p["name"] == "Prüfung gescheitert" for p in punkte)
    v = next(p for p in punkte if p["name"] == "Verschlüsselung der Kopie")
    assert v["zustand"] == abnahme.OFFEN and "Zur Seite legen" in v["zu_tun"] and "Lösch den Ordner erst, wenn" in v["zu_tun"]
    a = abnahme._notbetrieb_lokal()
    assert a["zustand"] == abnahme.OFFEN and "passt nicht zum Schlüssel" in a["befund"]
    assert (notbetrieb._wurzel() / "schatten.db").is_file()
    # Verwerfen leitet um, statt eine unlesbare Kopie zu löschen.
    with pytest.raises(RuntimeError, match="zur Seite"):
        nbs.verwerfen()
    r = c.post("/api/notbetrieb/verschluesselung/beiseite", json={})
    assert r.status_code == 200 and r.json()["ok"], r.text
    assert nbs.zustand() == "entsperrt" and not (notbetrieb._wurzel() / "schatten.db").exists()
    notbetrieb.lokal_ablegen("a@firma.at", "inbox", TEXT_MAIL)
    assert _lesbar() == 1


def test_zur_seite_legen_auch_im_notfall_und_nie_bei_lesbarer_kopie(schatten, monkeypatch, tmp_path):  # noqa: F811
    nbs.einrichten()
    with pytest.raises(RuntimeError, match="lesbar"):
        nbs.zur_seite_legen()
    _fremde_kopie_einsetzen(tmp_path)
    monkeypatch.setattr(notbetrieb, "ausgerufen", lambda: True)
    assert nbs.zur_seite_legen()["ordner"]


def test_keine_route_antwortet_mit_500(schatten, monkeypatch, tmp_path):  # noqa: F811
    """Jede GET-Route unter /notbetrieb und /api/notbetrieb, in den Zuständen unlesbar, verwaist und ungesichert."""
    from test_routes import _alle_route_objekte
    c = _admin(monkeypatch)
    pfade = sorted({r.path for r in _alle_route_objekte() if getattr(r, "methods", None) and "GET" in r.methods
                    and (r.path == "/notbetrieb" or r.path.startswith("/api/notbetrieb")) and "{" not in r.path})
    assert len(pfade) > 5
    nbs.einrichten()

    def alle(lage):
        schlecht = [(p, s) for p in pfade if (s := c.get(p).status_code) >= 500]
        assert not schlecht, (lage, schlecht)
    _fremde_kopie_einsetzen(tmp_path)
    alle("unlesbar")
    _neu_starten()
    (notbetrieb._wurzel() / "schluessel.json").unlink()
    assert nbs.zustand() == "verwaist"
    alle("verwaist")
    nbs.einrichten()
    (notbetrieb._wurzel() / "schluessel.json").unlink()
    assert nbs.zustand() == "ungesichert"
    alle("ungesichert")


# ── Nur „file is not a database“ ist unlesbar ────────────────────────────────

def test_nur_notadb_gilt_als_unlesbar():
    import sqlcipher3
    assert nbs._passt_nicht(sqlcipher3.DatabaseError("file is not a database"))
    for text in ("database is locked", "disk I/O error", "database or disk is full", "unable to open database file",
                 "attempt to write a readonly database"):
        assert not nbs._passt_nicht(sqlcipher3.OperationalError(text)), text
    assert not nbs._passt_nicht(sqlcipher3.DatabaseError("database disk image is malformed"))


def test_belegte_datei_ist_ein_eigener_fehler(schatten, monkeypatch, tmp_path):  # noqa: F811
    import sqlcipher3
    nbs.einrichten()
    _fremde_kopie_einsetzen(tmp_path)

    class Belegt:
        def execute(self, sql, *a):
            if sql.startswith("SELECT"):
                raise sqlcipher3.OperationalError("database is locked")
            return self

        def close(self):
            pass
    monkeypatch.setattr(sqlcipher3, "connect", lambda *a, **k: Belegt())
    with pytest.raises(sqlcipher3.OperationalError):
        nbs.db_passt()
    assert nbs._probe == {}                            # nichts gemerkt: der nächste Aufruf prüft erneut


def test_probe_einmal_je_dateistand(schatten, monkeypatch, tmp_path):  # noqa: F811
    import sqlcipher3
    _einrichten()
    nbs._probe.clear()
    echt, zaehler = sqlcipher3.connect, []

    def zaehlen(*a, **k):
        zaehler.append(1)
        return echt(*a, **k)
    monkeypatch.setattr(sqlcipher3, "connect", zaehlen)
    for _ in range(3):
        assert nbs.db_passt() is True
    assert len(zaehler) == 1
    monkeypatch.setattr(sqlcipher3, "connect", echt)
    _fremde_kopie_einsetzen(tmp_path)                  # neue Datei → neue Probe
    assert nbs.db_passt() is False


def test_beiseite_gelegt_heisst_nie_ohne_bedingung_loeschen():
    """Ob in der alten Kopie Post aus einem Notbetrieb liegt, ist ohne ihren Schlüssel nicht feststellbar."""
    for z in ("verwaist", "unlesbar"):
        assert nbs.BEISEITE_HINWEIS in nbs.GEFAHR[z][1]
    assert "erst, wenn du sicher bist" in nbs.BEISEITE_HINWEIS
    from pathlib import Path
    seite = (Path(__file__).resolve().parent.parent / "app/webui/templates/notbetrieb.html").read_text(encoding="utf-8")
    assert "darfst den Ordner löschen" not in seite and seite.count("NB_BEISEITE_HINWEIS") == 3


def test_kopie_loeschen_ungesichert_meldet_fehlende_schluesseldatei(schatten):  # noqa: F811
    _einrichten()
    with notbetrieb._conn() as c:
        c.execute("UPDATE mails SET zurueck='2026-12-31T00:00:00Z'")
        c.commit()
    (notbetrieb._wurzel() / "schluessel.json").unlink()
    erg = notbetrieb.schatten_loeschen()
    assert erg["ok"] and erg["schluessel_bleibt"] is False


def test_aufgabe_nennt_keinen_weg_der_nur_in_einem_zustand_hilft():
    """„Zur Seite legen“ wäre bei „ungesichert“ falsch; der Schritt steht je Zustand im Text der Prüfung."""
    import aufgaben
    titel = next(a.titel for a in aufgaben.AUFGABEN if a.kennung == "notbetrieb-kopie-lesbar")
    assert "Seite" not in titel and "Passphrase" not in titel


def test_verwaist_protokoll_verlangt_keine_passphrase(schatten):  # noqa: F811
    _einrichten()
    _neu_starten()
    with pytest.raises(nbs.Gesperrt, match="Passphrase eingeben"):
        nbs.datenbank_schluessel()
    (notbetrieb._wurzel() / "schluessel.json").unlink()
    assert nbs.zustand() == "verwaist"
    with pytest.raises(nbs.Gesperrt) as e:
        nbs.datenbank_schluessel()
    assert "Passphrase" not in str(e.value) and "zur Seite legen" in str(e.value)


def _zwischenstand():
    import aufgaben
    aufgaben._zwischen = (__import__("time").monotonic(), [{"kennung": "alt"}])
    return aufgaben


@pytest.mark.parametrize("schritt", ["einrichten", "entsperren", "neue_passphrase", "bestaetigen", "beiseite", "verwerfen", "vergessen"])
def test_jeder_zustandswechsel_verwirft_den_zwischenstand_der_aufgaben(schatten, schritt):  # noqa: F811
    """Sonst zeigen Sammelpunkt und Banner bis zu zehn Sekunden den alten Zustand, auch nach dem Neuladen."""
    if schritt == "einrichten":
        a = _zwischenstand()
        nbs.einrichten()
    else:
        pw = _einrichten()
        if schritt in ("entsperren", "beiseite"):
            _neu_starten()
        if schritt == "beiseite":
            (notbetrieb._wurzel() / "schluessel.json").unlink()
            assert nbs.zustand() == "verwaist"
        if schritt == "verwerfen":
            with notbetrieb._conn() as c:
                c.execute("UPDATE mails SET zurueck='2026-12-31T00:00:00Z'")
                c.commit()
        a = _zwischenstand()
        {"entsperren": lambda: nbs.entsperren(pw), "neue_passphrase": nbs.passphrase_neu_setzen,
         "bestaetigen": lambda: nbs.passphrase_bestaetigen(pw), "beiseite": nbs.zur_seite_legen,
         "verwerfen": nbs.verwerfen, "vergessen": nbs.vergessen}[schritt]()
    assert a._zwischen is None


@pytest.mark.parametrize("schritt", ["einrichten", "entsperren"])
def test_lesbar_geworden_stoesst_den_abgleich_gleich_an(schatten, schritt, monkeypatch):  # noqa: F811
    """Sonst wartet das erste Lesen der Kontenliste bis zum nächsten Viertelstundentakt; bis dahin scheitert die
    Anmeldung mit einer abweichenden Microsoft-Adresse."""
    import scheduler
    pw = None if schritt == "einrichten" else _einrichten()
    if pw:
        _neu_starten()
    monkeypatch.setattr(scheduler, "_last_notbetrieb_run", 12345.0)
    nbs.einrichten() if schritt == "einrichten" else nbs.entsperren(pw)
    assert scheduler._last_notbetrieb_run == scheduler._NIE


def test_falsche_passphrase_stoesst_nichts_an(schatten, monkeypatch):  # noqa: F811
    import scheduler
    _einrichten()
    _neu_starten()
    monkeypatch.setattr(scheduler, "_last_notbetrieb_run", 12345.0)
    assert not nbs.entsperren("falsch")
    assert scheduler._last_notbetrieb_run == 12345.0
