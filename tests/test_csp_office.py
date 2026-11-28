"""Geplante CSP: Office.js-Quellen nur auf den Seiten, die in Outlook/Teams laufen."""
from __future__ import annotations

from webui import app as webapp


def _direktive(csp: str, name: str) -> str:
    return next((t.strip() for t in csp.split(";") if t.strip().startswith(name + " ")), "")


def test_addin_seiten_erlauben_office_js():
    for pfad in ("/addin/compose", "/addin/verfassen/laufzeit.html", "/addin/auth-complete", "/self"):
        csp = webapp.geplante_csp(pfad)
        skript = _direktive(csp, "script-src")
        for quelle in ("https://appsforoffice.microsoft.com", "https://ajax.aspnetcdn.com",
                       "https://res.cdn.office.net", "'unsafe-eval'"):
            assert quelle in skript, (pfad, quelle)
        assert "https://res.cdn.office.net" in _direktive(csp, "connect-src"), pfad
        assert "frame-ancestors" in csp and "report-uri /api/csp-bericht" in csp


def test_uebrige_seiten_bleiben_streng():
    for pfad in ("/", "/settings", "/mailboxes", "/selfservice"):
        csp = webapp.geplante_csp(pfad)
        assert "unsafe-eval" not in csp and "appsforoffice" not in csp, pfad
        assert "connect-src" not in csp, pfad


def test_middleware_nutzt_die_eine_quelle():
    from hilfen import webui_quelltext
    assert 'geplante_csp(request.url.path))' in webui_quelltext()
