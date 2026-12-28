"""Test-Mail: ein Baustein für Einrichtung und Erweitert, Vorgabe HTML.

EIN Formular für beide Stellen, mit Formatwahl. Ohne Angabe fällt das Backend
nicht auf Nur-Text zurück — die Signaturprüfung liefe sonst an einer Form, die
Outlook nie sendet.
"""
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.usefixtures("gateway_signiert")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"


@pytest.mark.parametrize("seite", ["setup.html", "betrieb.html"])
def test_beide_seiten_nutzen_den_baustein(seite):
    text = (VORLAGEN / seite).read_text(encoding="utf-8")
    assert '{% from "_testmail.html" import testmail %}' in text
    assert "{{ testmail(" in text
    # Keine eigene Fassung mehr daneben
    assert "function sendTestMail" not in text
    assert 'id="test-from"' not in text


def test_baustein_waehlt_html_vor_und_schickt_das_format():
    text = (VORLAGEN / "_testmail.html").read_text(encoding="utf-8")
    assert '<option value="html" selected>' in text
    assert "mail_type" in text.split("postJSON('/api/test-mail'", 1)[1].split(")", 1)[0]


def test_vorgabe_im_backend_ist_html():
    from webui import app as wa
    import inspect
    quelle = inspect.getsource(wa.api_test_mail)
    assert 'data.get("mail_type") or "html"' in quelle


@pytest.mark.parametrize("art, typ, teile", [
    ("html", "text/html", None),
    ("plain", "text/plain", None),
    ("alternative", "multipart/alternative", ["text/plain", "text/html"]),
])
def test_rumpf_je_format(art, typ, teile):
    from webui import app as wa
    msg = wa._testmail_rumpf(art)
    assert msg.get_content_type() == typ
    if teile:
        assert [t.get_content_type() for t in msg.get_payload()] == teile


def test_jede_auswahl_kennt_das_backend():
    import re
    from webui import app as wa
    text = (VORLAGEN / "_testmail.html").read_text(encoding="utf-8")
    angeboten = re.findall(r'<option value="(\w+)"', text)
    assert sorted(angeboten) == sorted(wa._TESTMAIL_ARTEN)


def test_unbekanntes_format_wird_abgewiesen(monkeypatch):
    pytest.importorskip("starlette.testclient")
    from starlette.testclient import TestClient
    from webui import app as wa
    wa.app.dependency_overrides[wa._require_admin] = lambda: "chefin@example.org"
    try:
        with TestClient(wa.app) as c:
            r = c.post("/api/test-mail", json={"from_email": "a@firma.at",
                                               "to_email": "b@firma.at", "mail_type": "rtf"})
        assert r.status_code == 400
        assert "Unbekanntes Format" in r.text
    finally:
        wa.app.dependency_overrides.clear()


# ── Ergebnis nennt die erwartete Signatur oder den Grund ───────────────────────

@pytest.fixture
def anlage(monkeypatch):
    werte = {"MAILBOX_CONFIG": {"max@firma.example": {"sig": True, "smime": False, "template": "Sig",
                                                 "use_policy": False}},
             "SIGN_INTERNAL_ONLY_MAIL": False, "BAUSTEIN_INTERN_GATEWAY": False}
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    import intern
    monkeypatch.setattr(intern, "_postfaecher", lambda: {"max@firma.example", "erika@firma.example"})
    monkeypatch.setattr(intern, "_domaenen", lambda: {"firma.example"})
    return werte


def test_interner_empfaenger_ohne_signatur_mit_grund(anlage):
    from webui import app as wa
    e = wa.testmail_erwartung("max@firma.example", "erika@firma.example")
    assert e["signatur"] == ""
    assert "Rein interne Mails auch signieren" in e["hinweis"]
    assert "externen Empfänger" in e["hinweis"]


def test_externer_empfaenger_nennt_die_signatur(anlage):
    from webui import app as wa
    e = wa.testmail_erwartung("max@firma.example", "kunde@extern.example")
    assert e["signatur"] and e["hinweis"] == ""


def test_nicht_aktivierter_absender_nennt_den_grund(anlage):
    from webui import app as wa
    e = wa.testmail_erwartung("niemand@firma.example", "kunde@extern.example")
    assert e["signatur"] == "" and "nicht aktiviert" in e["hinweis"]


def test_schalter_an_dann_auch_intern_signiert(anlage):
    from webui import app as wa
    anlage["SIGN_INTERNAL_ONLY_MAIL"] = True
    e = wa.testmail_erwartung("max@firma.example", "erika@firma.example")
    assert e["signatur"] and e["hinweis"] == ""
