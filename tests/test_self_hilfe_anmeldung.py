"""/self/hilfe nur mit Microsoft-Anmeldung, und danach zurück zur Hilfe, auch zum richtigen Abschnitt."""
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

import pkce as pkce_mod
import settings_store
import sso
import webui.app as wa
from webui.routen import selfservice

VORLAGEN = Path(wa.__file__).parent / "templates"


@pytest.fixture
def c(monkeypatch):
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: {"BOOTSTRAP_CLIENT_ID": "b-1", "SELF_SERVICE_ENABLED": False,
                                                              "ADMIN_USERS": [], "MAILBOX_CONFIG": {}}.get(k, echt(k, *a)))
    return TestClient(wa.app, base_url="https://testserver", follow_redirects=False)


def _anmelden(c, monkeypatch, ziel, claims=None):
    monkeypatch.setattr(pkce_mod, "pop_session", lambda s: {"nonce": "n", "next_url": ziel})
    monkeypatch.setattr(sso, "verify_id_token", lambda t, n: {"preferred_username": "a@firma.at", "oid": "o1"} if claims is None else claims)
    return c.post("/auth/id-callback", content=b"id_token=x&state=s", headers={"Content-Type": "application/x-www-form-urlencoded"})


@pytest.mark.parametrize("pfad, next_", [("/self/hilfe", "/self/hilfe"), ("/self/hilfe?zu=erneuern", "/self/hilfe?zu=erneuern"),
                                         ("/self/hilfe?zu=//fremd.example", "/self/hilfe")])
def test_ohne_sitzung_zur_microsoft_anmeldung(c, pfad, next_):
    r = c.get(pfad)
    assert r.status_code == 302 and "Der Betreff" not in r.text
    ziel = urlsplit(r.headers["location"])
    assert ziel.path == "/auth/login/microsoft" and parse_qs(ziel.query) == {"next": [next_]}


def test_ohne_eingerichtete_microsoft_anmeldung_zur_anmeldeseite(c, monkeypatch):
    monkeypatch.setattr(settings_store, "get", lambda k, *a: settings_store.DEFAULTS.get(k))
    assert urlsplit(c.get("/self/hilfe").headers["location"]).path == "/auth/login"


def test_mitarbeiter_ohne_rolle_liest_die_hilfe_und_sonst_nichts(c, monkeypatch):
    r = _anmelden(c, monkeypatch, "/self/hilfe?zu=erneuern")
    assert r.status_code == 302 and r.headers["location"] == "/self/hilfe?zu=erneuern"
    kekse = r.headers["set-cookie"]
    assert "Path=/self/hilfe" in kekse and "HttpOnly" in kekse and "Secure" in kekse and sso.SESSION_COOKIE + "=" not in kekse
    r = c.get("/self/hilfe?zu=erneuern")
    assert r.status_code == 302 and r.headers["location"] == "/self/hilfe#erneuern"
    assert "Der Betreff wird nicht verschlüsselt" in c.get("/self/hilfe").text
    # Derselbe Wert als Sitzung ausgegeben öffnet nichts.
    wert = re.search(selfservice.HILFE_COOKIE + r"=([^;]+)", kekse).group(1)
    assert sso.verify_session_cookie(wert) is None
    assert c.get("/api/self/context", cookies={selfservice.HILFE_COOKIE: wert}).status_code == 401


@pytest.mark.parametrize("ziel", ["/self", "/", "/self/hilfe/../..", "/self/hilfex"])
def test_andere_ziele_bleiben_ohne_rolle_abgewiesen(c, monkeypatch, ziel):
    r = _anmelden(c, monkeypatch, ziel)
    assert r.headers["location"].startswith("/auth/login?error=not_admin") and selfservice.HILFE_COOKIE not in r.headers.get("set-cookie", "")


def test_ungueltiges_token_oeffnet_die_hilfe_nicht(c, monkeypatch):
    r = _anmelden(c, monkeypatch, "/self/hilfe", claims={})
    assert "error=token_ungueltig" in r.headers["location"] and "set-cookie" not in r.headers


def test_gefaelschter_keks_oeffnet_die_hilfe_nicht(c):
    assert c.get("/self/hilfe", cookies={selfservice.HILFE_COOKIE: "hilfe"}).status_code == 302


def test_abschnitte_gibt_es_und_kein_verweis_nutzt_einen_anker():
    seite = (VORLAGEN / "self_hilfe.html").read_text(encoding="utf-8")
    assert set(re.findall(r'<div class="karte" id="(.+?)"', seite)) == selfservice.HILFE_ABSCHNITTE
    quellen = {p: p.read_text(encoding="utf-8") for p in (*VORLAGEN.glob("*.html"), *(VORLAGEN.parent / "routen").glob("*.py"))}
    verweise = [(p.name, v) for p, t in quellen.items() for v in re.findall(r'href="(/self/hilfe[^"]*)"', t)]
    assert len(verweise) >= 7
    for name, v in verweise:
        teile = urlsplit(v)
        assert not teile.fragment, f"{name}: der Anker ginge bei der Anmeldung verloren, ?zu= nehmen"
        assert set(parse_qs(teile.query).get("zu", [])) <= selfservice.HILFE_ABSCHNITTE, (name, v)
