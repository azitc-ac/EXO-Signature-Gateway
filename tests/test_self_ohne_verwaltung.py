"""Self-Service-Nutzer sehen keine Verwaltungsseite — auch keine, die ihre Anmeldung selbst prüft."""
import re

import pytest
from fastapi.testclient import TestClient

import sso

# Ohne Anmeldung oder mit eigenem Merkmal erreichbar; zeigen nichts aus der Verwaltung.
FREI = re.compile(r"^/(self|addin|auth|portal|notfall|einwilligung|erneuerung/abwahl|smime/renew|health|favicon|"
                  r"api/(self|addin|auth|portal|whoami|health|smime/renew)|\.well-known|static)")


def _seiten(routen):
    for r in routen:
        if hasattr(r, "original_router"):
            yield from _seiten(r.original_router.routes)
        elif "GET" in (getattr(r, "methods", None) or ()):
            yield r.path


@pytest.fixture
def c(monkeypatch):
    from webui.app import app
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    with TestClient(app, base_url="https://gw.firma.example", follow_redirects=False, raise_server_exceptions=False) as c:
        c.cookies.set(sso.SESSION_COOKIE, sso.create_session_cookie("max@firma.example", role=sso.ROLE_SELF))
        yield c


def test_keine_verwaltungsseite_antwortet(c):
    pfade = sorted({p for p in _seiten(c.app.routes) if not FREI.match(p)})
    assert len(pfade) > 100
    offen = [p for p in pfade if c.get(re.sub(r"\{[^}]+\}", "x", p)).status_code not in (302, 401, 403, 404, 422)]
    assert offen == []


def test_einrichtung_fuehrt_zum_self_service(c):
    r = c.get("/setup")
    assert r.status_code == 302 and r.headers["location"] == "/self"
