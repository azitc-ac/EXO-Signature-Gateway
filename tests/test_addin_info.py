"""Bereich „Info“ der Aufgabenbereiche (routen/addin_info.py): Zustände, und nur das EIGENE Postfach.

Anmeldung über die echten Prüfungen (signiertes Token, signiertes Sitzungsmerkmal), nicht über ersetzte Funktionen."""
from datetime import datetime, timedelta, timezone

import pytest

import addin_laufzeit as al
import settings_store
import sso
from webui.routen import addin_info as info

from test_addin_verfassen import _token, umgebung  # noqa: F401

URL = "/api/addin/info"
ERIKA = "erika@firma-test.example"
MAX = "max@firma-test.example"
HEUTE = "1.17.64"


@pytest.fixture
def stand(umgebung, monkeypatch):
    umgebung["MAILBOX_CONFIG"] = {ERIKA: {"sig": True}, MAX: {"sig": True}}
    umgebung["SSO_SESSION_SECRET"] = "nur-fuer-tests"
    umgebung["_ADDIN_VERFASSEN_STAND"] = {"version": "1.17.40"}
    umgebung["_ADDIN_SENDEN_STAND"] = {"version": "1.17.41"}
    monkeypatch.setattr(al, "_gateway", lambda: HEUTE)
    return umgebung


@pytest.fixture
def client(stand):
    from fastapi.testclient import TestClient
    from webui.app import app
    return TestClient(app)


def _tag(z=None):
    return settings_store.ortsdatum((z or datetime.now(timezone.utc)).isoformat())


# ── Zustände ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("client_, js, damals, lage, kopf, satz", [
    ("PC", HEUTE, HEUTE, al.AKTUELL, "aktuell", "Das Add-in ist auf dem neuesten Stand."),
    ("PC", "1.17.44", "1.17.60", al.VERALTET, "Outlook neu starten", "Das Add-in ist nicht aktuell. Beende Outlook ganz und starte es neu."),
    ("OfficeOnline", "1.17.44", "1.17.60", al.VERALTET, "Outlook neu laden", "Lade im Browser die Seite neu."),
    ("iOS", "1.17.44", "1.17.60", al.VERALTET, "Outlook-App neu öffnen", "Beende die Outlook-App ganz und öffne sie neu."),
    ("PC", "1.17.60", "1.17.60", al.SEIT_UPDATE, "noch keine Angabe", "sobald du mit diesem Outlook eine Mail schreibst."),
    ("PC", "1.17.70", "1.17.60", al.NEUER, "aktuell", "Das Add-in ist auf dem neuesten Stand."),
])
def test_zustand_und_satz(stand, client_, js, damals, lage, kopf, satz):
    al.gesehen(ERIKA, client_, js, gateway=damals)
    z, = info.info_antwort(ERIKA, "verfassen")["outlooks"]
    assert (z["lage"], z["kopf"], z["fassung"], z["zuletzt"]) == (lage, kopf, js, _tag())
    assert satz in z["satz"]


def test_satz_oben_nennt_keine_fassung(stand):
    """Fassungen helfen nur der IT, sie stehen in den zugeklappten Angaben."""
    al.gesehen(ERIKA, "PC", "1.17.44", gateway="1.17.60")
    z, = info.info_antwort(ERIKA, "verfassen")["outlooks"]
    assert not any(c.isdigit() for c in z["kopf"] + z["satz"]) and z["fassung"] == "1.17.44"


@pytest.mark.parametrize("gen, text", [(None, "noch das alte Add-in"), (1, "noch das alte Add-in"), (2, "neues Add-in")])
def test_altes_oder_neues_add_in_steht_je_outlook_dabei(stand, gen, text):
    """Der neue Code allein ist kein Zeichen: Nach einem Neustart lädt ihn auch das alte Add-in."""
    al.gesehen(ERIKA, "PC", HEUTE, gateway=HEUTE, gen=gen)
    al.gesehen(ERIKA, "PC-senden", HEUTE, gateway=HEUTE)
    assert [z["addin"] for z in info.info_antwort(ERIKA, "verfassen")["outlooks"]] == [text]
    assert [z["addin"] for z in info.info_antwort(ERIKA, "senden")["outlooks"]] == [""], "meldet es nicht, also keine Aussage"


def test_verfassen_und_senden_getrennt_mit_eigenem_manifest(stand):
    al.gesehen(ERIKA, "PC", "1.17.44", gateway="1.17.60")
    al.gesehen(ERIKA, "PC" + al.SENDEN, HEUTE, gateway=HEUTE)
    v, s = info.info_antwort(ERIKA, "verfassen"), info.info_antwort(ERIKA, "senden")
    assert [z["fassung"] for z in v["outlooks"]] == ["1.17.44"] and [z["fassung"] for z in s["outlooks"]] == [HEUTE]
    assert (v["manifest"], s["manifest"]) == ("1.17.40", "1.17.41")
    assert v["gateway"] == s["gateway"] == HEUTE


def test_ohne_meldung_nennt_die_frist_statt_noch_nie(stand):
    al.gesehen(ERIKA, "PC", HEUTE, datetime.now(timezone.utc) - timedelta(days=al.AUFBEWAHRUNG_TAGE + 1), gateway=HEUTE)
    d = info.info_antwort(ERIKA, "verfassen")
    assert d["outlooks"] == [] and d["ohne_kopf"] == "noch keine Angabe" and "sobald du mit diesem Outlook" in d["ohne_meldung"]


def test_nicht_betreutes_postfach_verspricht_keine_meldung(stand):
    d = info.info_antwort("gast@firma-test.example", "verfassen")
    assert d["outlooks"] == [] and d["ohne_kopf"] == "nicht eingerichtet" and "nicht eingerichtet" in d["ohne_meldung"] and "sobald" not in d["ohne_meldung"]


def test_lesen_vergibt_keine_manifest_fassung(stand):
    vorher = {k: dict(v) for k, v in stand.items() if isinstance(v, dict)}
    del stand["_ADDIN_SENDEN_STAND"]
    assert info.info_antwort(ERIKA, "senden")["manifest"] == ""
    assert "_ADDIN_SENDEN_STAND" not in stand and stand["_ADDIN_VERFASSEN_STAND"] == vorher["_ADDIN_VERFASSEN_STAND"]


def test_texte_in_alltagssprache(stand):
    for i, (c, js, gw) in enumerate((("PC", "1.17.44", "1.17.60"), ("Mac", HEUTE, HEUTE), ("iOS", "1.17.60", "1.17.60"),
                                     ("Android", "1.17.70", "1.17.60"))):
        al.gesehen(ERIKA, c, js, gateway=gw)
    texte = str(info.info_antwort(ERIKA, "verfassen"))
    for wort in ("JS", "Laufzeit", "Bundle", "Client"):
        assert wort not in texte.replace("'client'", ""), wort


# ── Nur das eigene Postfach ──────────────────────────────────────────────────

@pytest.fixture
def gemessen(client):
    al.gesehen(ERIKA, "PC", "1.17.44", gateway="1.17.60")
    al.gesehen(MAX, "Mac", "1.17.55", gateway="1.17.60")
    return client


def _sitzung(adresse):
    return {"X-Addin-Session": sso.create_session_cookie(adresse, role=sso.ROLE_SELF)}


@pytest.mark.parametrize("kopf", [
    {}, {"Authorization": "Bearer kaputt"}, {"X-Addin-Session": "kaputt"},
    {"Authorization": "Basic YWRtaW46YWRtaW4="},
])
def test_ohne_gueltige_anmeldung_401(gemessen, kopf):
    r = gemessen.get(URL, params={"art": "verfassen", "email": ERIKA}, headers=kopf)
    assert r.status_code == 401 and "outlooks" not in r.text


def test_ungueltiges_token_faellt_nicht_auf_die_sitzung_zurueck(gemessen):
    r = gemessen.get(URL, params={"art": "verfassen"}, headers={"Authorization": "Bearer kaputt", **_sitzung(MAX)})
    assert r.status_code == 401


def test_token_liefert_nur_das_eigene_postfach_trotz_fremder_adresse(gemessen):
    r = gemessen.get(URL, params={"art": "verfassen", "email": MAX, "postfach": MAX, "user": MAX},
                     headers={"Authorization": "Bearer " + _token()})
    assert r.status_code == 200 and r.headers["cache-control"].startswith("no-store")
    assert [z["fassung"] for z in r.json()["outlooks"]] == ["1.17.44"]
    assert "1.17.55" not in r.text


def test_sitzung_liefert_nur_das_eigene_postfach_trotz_fremder_adresse(gemessen):
    r = gemessen.get(URL, params={"art": "verfassen", "email": ERIKA}, headers=_sitzung(MAX))
    assert r.status_code == 200 and [z["fassung"] for z in r.json()["outlooks"]] == ["1.17.55"]


def test_unbekannte_art_400(gemessen):
    for art in ("", "knopf", "../x"):
        assert gemessen.get(URL, params={"art": art}, headers=_sitzung(ERIKA)).status_code == 400


# ── Kasten auf der Signaturseite ─────────────────────────────────────────────

def test_kasten_trennt_fassung_am_meldetag_von_der_heutigen(monkeypatch):
    from fastapi.testclient import TestClient
    from webui import app as app_modul, deps
    monkeypatch.setitem(app_modul.app.dependency_overrides, deps._check_auth, lambda: "admin")
    monkeypatch.setitem(app_modul.app.dependency_overrides, deps._require_admin, lambda: "admin")
    monkeypatch.setattr(al, "_gateway", lambda: HEUTE)
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: {ERIKA: {"sig": True}} if k == "MAILBOX_CONFIG"
                        else alt(k, *a, **kw))
    al.gesehen(ERIKA, "PC", "1.17.44", gateway="1.17.60")
    html = TestClient(app_modul.app).get("/settings/signature").text
    kasten = " ".join(html[html.index('id="addin-laufzeit"'):].split("</div>")[0].split())
    assert f"Outlook (PC) führte am {_tag()[:6]} noch Code der Fassung 1.17.44 aus, das Gateway hatte da schon 1.17.60." in kasten
    assert f"Heute hat das Gateway {HEUTE}." in kasten and "Laufzeit" not in kasten.split(">", 1)[1]
