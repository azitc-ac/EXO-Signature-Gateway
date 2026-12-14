"""Postfachprüfung: Senden-Add-in ausgeliefert ja/nein, Fassung, gemessener Code in Outlook.

Das Senden-Add-in hat wie die anderen eine Fassung (_ADDIN_SENDEN_STAND). Die Prüfung liest per Get-App,
ob Exchange es dem Postfach ausgeliefert hat, und stellt daneben, welchen Code Outlook
gemeldet hat (addin_laufzeit, Client „<Client>-senden“) — getrennt vom Verfassen-Add-in.
"""
import asyncio
from datetime import datetime, timezone

import pytest

import addin_laufzeit as al
import config
import health_check
import settings_store
from webui.routen import addin_senden as asn

VERF = "00000000-0000-0000-0000-000000000033"
KNOPF = "11111111-2222-3333-4444-555555555555"
SEN = "99999999-8888-7777-6666-555555555555"
MAIL = "max@firma.example"
SENDEN_V = "1.16.34"


@pytest.fixture
def werte(monkeypatch):
    w = {"ADDIN_ENABLED": True,
         "_ADDIN_VERFASSEN_STAND": {"hash": "h", "version": "1.15.100", "seit": "2026-12-01"},
         "_ADDIN_MANIFEST_STAND": {"hash": "h", "version": "1.9.163"},
         "_ADDIN_SENDEN_STAND": {"hash": "h", "version": SENDEN_V, "seit": "2026-12-15"},
         "_ADDIN_VERTEILUNG": {}, "_ADDIN_LAUFZEIT": {},
         "MAILBOX_CONFIG": {MAIL: {"email": MAIL, "sig": True}}}
    monkeypatch.setattr(health_check, "_addin_id_aus_adresse",
                        lambda art: {"verfassen": VERF, "knopf": KNOPF, "senden": SEN}[art])
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w[k] if k in w else alt(k, *a, **kw))
    monkeypatch.setattr(settings_store, "force_update", lambda d: w.update(d))
    return w


def _pruefen(installiert_senden, **kw):
    return health_check._check_addins({VERF: "1.15.100", KNOPF: "1.9.163", SEN: installiert_senden}, **kw)


def test_ausgeliefert_in_der_festen_fassung_ist_aktuell(werte):
    r = _pruefen(SENDEN_V)["senden"]
    assert r["status"] == "ok" and "aktuell" in r["detail"] and SENDEN_V in r["detail"], r
    assert r["ist"] == SENDEN_V and r["soll"] == SENDEN_V


def test_nicht_ausgeliefert_wird_als_solches_gemeldet(werte):
    r = _pruefen("")["senden"]
    assert r["status"] == "skip" and "Von Exchange nicht gemeldet" in r["detail"], r


def test_andere_fassung_ist_nicht_aktuell(werte):
    r = _pruefen("0.9.0.0")["senden"]
    assert r["status"] != "ok" and "0.9.0.0" in r["detail"], r


def test_name_wie_im_admin_center(werte):
    assert _pruefen(SENDEN_V)["senden"]["name"].endswith("S/MIME-Optionen")


def test_senden_wird_bei_get_app_mitgefragt(werte):
    assert SEN in {a["id"] for a in health_check._addin_soll() if a["art"] == "senden"}


def _melden(werte, client, js, gateway):
    assert al.gesehen(MAIL, client, js, gateway=gateway)


def test_gemessener_code_je_add_in_getrennt(werte):
    jetzt = config.VERSION
    _melden(werte, "PC", jetzt, jetzt)                      # Verfassen: aktuell
    _melden(werte, "PC" + al.SENDEN, "1.0.1", "1.0.2")      # Senden: Outlook führt ältere Fassung aus
    r = _pruefen(SENDEN_V, email=MAIL)
    assert r["senden"]["status"] == "warn" and "veralteten Code" in r["senden"]["detail"], r["senden"]
    assert "PC 1.0.1" in r["senden"]["detail"]
    assert r["verfassen"]["status"] != "warn" or "veralteten Code" not in r["verfassen"]["detail"]
    assert [z["client"] for z in r["senden"]["laufzeit"]] == ["PC"]
    assert all(not z["client"].endswith("senden") for z in r["verfassen"].get("laufzeit", []))


def test_gemessener_aktueller_code_wird_genannt(werte):
    _melden(werte, "OfficeOnline" + al.SENDEN, config.VERSION, config.VERSION)
    d = _pruefen(SENDEN_V, email=MAIL)["senden"]["detail"]
    assert "Code in Outlook gemessen: OfficeOnline " + config.VERSION in d, d


def test_verfassen_zeigt_den_senden_code_nicht(werte):
    _melden(werte, "PC" + al.SENDEN, config.VERSION, config.VERSION)
    assert "laufzeit" not in _pruefen(SENDEN_V, email=MAIL)["verfassen"]


class _Req:
    def __init__(self, kopf=None, abfrage=None):
        self.headers = kopf or {}
        self.query_params = abfrage or {}


def _gemessen():
    """Alle gespeicherten Messungen als (Postfach, Client, js)."""
    with al._verbinden() as con:
        return con.execute("SELECT postfach, client, js FROM laufzeit ORDER BY 1, 2").fetchall()


def _melde_route(monkeypatch, kopf, abfrage, claims):
    import sso
    monkeypatch.setattr(sso, "verify_access_token", lambda t: claims if t == "gut" else None)
    r = asyncio.run(asn.senden_laufzeit_melden(_Req(kopf, abfrage)))
    import json
    return r.status_code, json.loads(r.body)


def test_route_merkt_die_fassung_unter_dem_senden_client(werte, monkeypatch):
    code, body = _melde_route(monkeypatch, {"authorization": "Bearer gut"}, {"client": "PC", "js": "1.15.103"},
                              {"preferred_username": MAIL})
    assert code == 200 and body == {"gemerkt": True}
    assert _gemessen() == [(MAIL, "PC-senden", "1.15.103")]


@pytest.mark.parametrize("kopf", [{}, {"authorization": "Bearer schlecht"}])
def test_route_verlangt_eine_anmeldung(werte, monkeypatch, kopf):
    code, _ = _melde_route(monkeypatch, kopf, {"client": "PC", "js": "1.15.103"}, {"preferred_username": MAIL})
    assert code == 401 and _gemessen() == []


def test_route_merkt_nur_betreute_postfaecher(werte, monkeypatch):
    code, body = _melde_route(monkeypatch, {"authorization": "Bearer gut"}, {"client": "PC", "js": "1.15.103"},
                              {"preferred_username": "fremd@example.invalid"})
    assert code == 200 and body == {"gemerkt": False} and _gemessen() == []
