"""Notbetrieb-Seite bei gesperrter Kopie.

Nach jedem Neustart ist die verschlüsselte Kopie gesperrt. Die Passphrase wird
auf der Seite /notbetrieb eingegeben — die Seite muss in diesem Zustand also
antworten (200, mit Passphrase-Feld), nicht mit 423 abbrechen.
"""
from __future__ import annotations

import pytest

import notbetrieb_schluessel
from test_notbetrieb_webmail import schatten  # noqa: F401


def _admin(monkeypatch):
    from starlette.testclient import TestClient
    import sso
    from webui import app as wa
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-gesperrt")
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    c = TestClient(wa.app, base_url="https://testserver", follow_redirects=False)
    c.cookies.set(sso.SESSION_COOKIE, sso.create_session_cookie("x@example.org", role=sso.ROLE_ADMIN))
    return c


def _sperren():
    """Eingerichtet, aber nach einem Neustart ohne Schlüssel im Speicher."""
    notbetrieb_schluessel.einrichten()
    notbetrieb_schluessel.vergessen()
    assert notbetrieb_schluessel.zustand() == "gesperrt"


def test_seite_bei_gesperrter_kopie_ist_erreichbar(schatten, monkeypatch):  # noqa: F811
    c = _admin(monkeypatch)
    _sperren()
    r = c.get("/notbetrieb")
    assert r.status_code == 200, r.text[:300]
    assert 'id="nb-verschl-entsperren"' in r.text and 'id="nb-verschl-eingabe"' in r.text
    assert "erst nach Eingabe der Passphrase" in r.text          # statt einer Zahl


def test_abdeckung_gesperrt_ist_kein_abbruch(schatten):  # noqa: F811
    from webui.routen import notbetrieb as r
    _sperren()
    assert r._abdeckung_oder_leer() == {"eingerichtet": 0, "nutzer": 0, "gesperrt": True}


def test_api_bei_gesperrter_kopie_423_mit_zeichensatz(schatten, monkeypatch):  # noqa: F811
    c = _admin(monkeypatch)
    _sperren()
    r = c.get("/api/notbetrieb/rechte")
    assert r.status_code == 423 and r.json()["gesperrt"] is True
    assert r.headers["content-type"].lower().replace(" ", "") == "application/json;charset=utf-8"


def test_seite_entsperrt_zaehlt_wie_bisher(schatten, monkeypatch):  # noqa: F811
    c = _admin(monkeypatch)
    assert notbetrieb_schluessel.zustand() == "entsperrt"
    r = c.get("/notbetrieb")
    assert r.status_code == 200
    assert "Benutzerpostfächern eingerichtet" in r.text and "erst nach Eingabe der Passphrase" not in r.text


def test_entsperren_ueber_die_route_hebt_die_sperre_auf(schatten, monkeypatch):  # noqa: F811
    c = _admin(monkeypatch)
    passphrase = notbetrieb_schluessel.einrichten()["passphrase"]
    notbetrieb_schluessel.vergessen()
    assert "nb-gesperrt-zeile" in c.get("/notbetrieb").text
    falsch = c.post("/api/notbetrieb/verschluesselung/entsperren", json={"passphrase": "falsch"})
    assert falsch.json()["ok"] is False and notbetrieb_schluessel.zustand() == "gesperrt"
    r = c.post("/api/notbetrieb/verschluesselung/entsperren", json={"passphrase": passphrase})
    assert r.json()["ok"] is True and r.json()["zustand"] == "entsperrt"
    # Die Seite baut das Banner aus `zustand()`; danach aktualisiert die Oberfläche sich selbst
    # (nbZustandNeuLaden, geprüft im letzten Test dieser Datei).
    assert notbetrieb_schluessel.zustand() == "entsperrt"


def test_pruefen_entsperrt_nichts(schatten, monkeypatch):  # noqa: F811
    c = _admin(monkeypatch)
    passphrase = notbetrieb_schluessel.einrichten()["passphrase"]
    notbetrieb_schluessel.vergessen()
    r = c.post("/api/notbetrieb/verschluesselung/pruefen", json={"passphrase": passphrase})
    assert r.json()["ok"] is True
    assert notbetrieb_schluessel.zustand() == "gesperrt"      # die Oberfläche muss das sagen


def test_oberflaeche_baut_den_zustand_nach_entsperren_neu_auf():
    from pathlib import Path
    quelle = (Path(__file__).resolve().parent.parent / "app/webui/templates/notbetrieb.html"
              ).read_text(encoding="utf-8")
    assert quelle.count("nbZustandNeuLaden()") >= 3           # Definition + Entsperren + Bestätigen
    assert "location.reload()" in quelle
    # Je Zustand ein Knopf: Bei gesperrter Kopie gibt es nur „Entsperren“ (tests/test_enter_kennwort.py).
    assert "Passphrase prüfen" not in quelle


@pytest.mark.parametrize("wie", ["gesperrt", "unlesbar"])
def test_selbstbedienung_oeffnet_trotz_gesperrter_kopie(schatten, monkeypatch, wie):  # noqa: F811
    """Der Hinweis auf den Notfall-Zugang liest die Kopie; ohne sie fehlt nur er, nicht die Seite."""
    import notbetrieb
    import sso
    from webui.routen import selfservice
    c = _admin(monkeypatch)
    adresse = "a@firma.at"
    assert notbetrieb.postfach_fuer(adresse), "das Postfach liegt in der Kopie, sonst wird sie gar nicht gelesen"
    monkeypatch.setattr(selfservice.abwesenheit, "funktion_aktiv", lambda: False)
    c.cookies.set(sso.SESSION_COOKIE, sso.create_session_cookie(adresse, role=sso.ROLE_SELF))
    assert c.get("/api/self/context").json()["notfall"], "entsperrt erscheint der Hinweis"
    if wie == "gesperrt":
        _sperren()
    else:
        import sqlite3

        def kaputt(_a):
            raise sqlite3.DatabaseError("file is not a database")
        monkeypatch.setattr(notbetrieb, "postfach_fuer", kaputt)
    r = c.get("/api/self/context")
    assert r.status_code == 200, r.text[:300]
    assert r.json()["notfall"] is None and "vorlagen" in r.text
