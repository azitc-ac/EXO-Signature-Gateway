"""Alles, was Mitarbeiter lesen, duzt und kommt ohne Technikwörter in Betreff und Überschrift aus. Externe werden gesiezt."""
import ast
import re
from pathlib import Path

import pytest

import handler
import template_builder
import usermail
from ca_backends import assisted_manual, castle_acme, digicert_direct, hub_provider

APP = Path(handler.__file__).parent
# „Sie“ am Satzanfang kann „die Unterschrift“ meinen; eindeutig sind Ihnen/Ihr… und „Sie“ nach einem Verb oder Komma.
SIEZT = re.compile(r"\bIhnen\b|\bIhre?[mnrs]?\b(?! Name endet)|(?<=[a-zäöüß,] )Sie\b")
TECHNIK = re.compile(r"S/MIME|Zertifi|Gateway|PKCS|\bCA\b|Portal|Administrator")
INTERN = [k for k, v in usermail.VORLAGEN.items() if v["gruppe"] == "intern"]


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


@pytest.mark.parametrize("k", INTERN)
def test_nachrichten_an_mitarbeiter(k):
    m = usermail.standard_meta(k)
    text = _text(str(template_builder.render_html(m)))
    assert not SIEZT.search(text), SIEZT.search(text)[0]
    assert not TECHNIK.search(m["betreff"]), m["betreff"]


def test_nachrichten_an_externe_siezen_und_verraten_den_betreff_nicht():
    for k in ("portal_notification", "portal_otp"):
        assert SIEZT.search(_text(str(template_builder.render_html(usermail.standard_meta(k)))))
    betreff, html = usermail.rendern("portal_notification", **{**usermail.beispielwerte("portal_notification"),
                                                               "betreff": "Gehalt Frau Muster"})
    assert "Gehalt" not in betreff + str(html), "der Betreff ist vertraulich und stünde offen in der Hinweismail"


def _ndr_texte() -> list[str]:
    """Alle Zeichenketten in Aufrufen von _send_ndr und in _send_ndr selbst (ohne Docstring und Protokollzeilen)."""
    baum, aus = ast.parse((APP / "handler.py").read_text(encoding="utf-8")), []
    for k in ast.walk(baum):
        ziel = None
        if isinstance(k, ast.Call) and getattr(k.func, "id", "") == "_send_ndr":
            ziel = k
        elif isinstance(k, ast.FunctionDef) and k.name == "_send_ndr":
            ziel = ast.Module([b for b in k.body if not isinstance(b, ast.Expr)], [])
        if ziel is not None:
            aus += [c.value for c in ast.walk(ziel) if isinstance(c, ast.Constant) and isinstance(c.value, str)]
    return aus


def test_meldungen_nicht_angekommen():
    texte = _ndr_texte()
    lang = [t for t in texte if "NICHT angekommen" in t]
    assert len(lang) >= 8, "Suche greift nicht mehr"
    assert not [t for t in texte if SIEZT.search(t)]


def test_seiten_und_anleitungen_duzen():
    for name in ("smime_selfservice", "einwilligung", "erneuerung_abwahl", "self", "self_hilfe", "self_rechtliches"):
        roh = (APP / f"webui/templates/{name}.html").read_text(encoding="utf-8")
        roh = re.sub(r"\{#.*?#\}|<style.*?</style>|^\s*//.*?$", " ", roh, flags=re.S | re.M)
        text = _text(roh).replace("Sehr geehrte Frau Mustermann", "")
        assert not SIEZT.search(text), (name, text[max(0, SIEZT.search(text).start() - 60):SIEZT.search(text).end() + 30])
    for modul in (assisted_manual, castle_acme, digicert_direct, hub_provider):
        quelle = Path(modul.__file__).read_text(encoding="utf-8")
        for html in re.findall(r'return f?"""(\n<.*?)"""', quelle, re.S):
            assert not SIEZT.search(_text(html)), modul.__name__


def test_infoseite_nennt_die_echten_betreffzeilen():
    """Wer eine Mail prüft, vergleicht den Betreff. Stimmt er dort nicht, hält man die echte für eine Fälschung."""
    seite = (APP / "webui/templates/self_hilfe.html").read_text(encoding="utf-8")
    genannt = [re.sub(r"\s*…\s*", "…", g) for zeile in re.findall(r"<li><b>„.+", seite) for g in re.findall(r"<b>„(.+?)“</b>", zeile)]
    assert len(genannt) == 10
    echt = [usermail.rendern(k, **usermail.beispielwerte(k))[0].lstrip("✓⚠ ") for k in INTERN] + ["Nicht angekommen: x"]
    for g in genannt:
        muster = re.compile(".*".join(map(re.escape, g.split("…"))))
        assert any(muster.match(b) for b in echt), (g, echt)


def test_infoseite_ohne_anmeldung():
    from fastapi.testclient import TestClient
    import webui.app as wa
    r = TestClient(wa.app).get("/self/hilfe")
    assert r.status_code == 200 and "Der Betreff ist nicht geschützt" in r.text


def test_antwort_aus_dem_portal_sagt_was_geschuetzt_ist(monkeypatch):
    import notification
    da = []
    monkeypatch.setattr(notification, "_graph_send", lambda to, subject, html, **k: da.append(html) or True)
    assert notification.send_portal_reply({"sender_email": "a@firma.example", "recipient_email": "b@x.example", "subject": "Vertrag"}, "Danke")
    assert "wird wieder geschützt zugestellt, auch vom Handy" in da[0] and "Leitest du die Mail an jemand anderen weiter" in da[0]


@pytest.mark.parametrize("text, soll", [
    ("5.1.1 Recipient address rejected: User unknown in virtual mailbox table", "Diese Adresse gibt es dort nicht."),
    ("5.4.1 Recipient address rejected: Access denied", "Diese Adresse gibt es dort nicht."), ("5.2.2 mailbox full", "Das Postfach ist voll."),
    ("5.3.4 too big", "Die Mail ist zu groß."), ("5.7.1 blocked", "lässt diese Mail nicht zu"), ("", "hat die Mail abgelehnt"), ("rejected", "hat die Mail abgelehnt")])
def test_ablehnung_in_worten(text, soll):
    assert soll in handler._ablehnung_in_worten(text)


def test_mail_an_mitarbeiter_fuehrt_zur_hilfe(monkeypatch):
    import aussenadresse
    import notification
    monkeypatch.setattr(aussenadresse, "basis", lambda: "https://gw.firma.example")
    da = []
    monkeypatch.setattr(notification, "_graph_send", lambda to, subject, html, *a, **k: da.append(html) or True)
    assert notification.send_user_cert_ready("a@firma.example", "CASTLE")
    # Der Weg zur Hilfe führt nicht über die Mail, die jemand gerade anzweifelt.
    assert "Klick hier nichts an" in da[0] and "Hilfe" in da[0] and "/self/hilfe" not in da[0]
