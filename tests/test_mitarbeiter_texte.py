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
    lang = [t for t in texte if "Grund: " in t or "nicht zugestellt" in t or "NICHT angekommen" in t]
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
    assert len(genannt) == 11
    echt = [usermail.rendern(k, **usermail.beispielwerte(k))[0].lstrip("✓⚠ ") for k in INTERN] + ["Nicht angekommen: x", "Nicht zugestellt: x"]
    echt += [usermail.rendern(k, **{**usermail.beispielwerte(k), z: True})[0] for k, z in (("cert_mails_ersetzt", "fertig"), ("cert_renewal", "abgelaufen"))]
    echt = [b.replace("Antwort von", "[{{ verschluesselt }}] Antwort von") for b in echt]
    for g in genannt:
        muster = re.compile(".*".join(map(re.escape, g.split("…"))))
        assert any(muster.match(b) for b in echt), (g, echt)


def hilfe_lesen() -> str:
    """Die Hilfeseite als angemeldeter Mitarbeiter."""
    from fastapi.testclient import TestClient
    import sso
    import webui.app as wa
    c = TestClient(wa.app, base_url="https://testserver", cookies={sso.SESSION_COOKIE: sso.create_session_cookie("a@firma.at", role=sso.ROLE_SELF)})
    r = c.get("/self/hilfe", follow_redirects=False)
    assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
    return r.text


def test_infoseite_mit_sitzung():
    text = hilfe_lesen()
    assert "Der Betreff wird nicht verschlüsselt" in text and 'id="erneuern"' in text


def test_antwort_aus_dem_portal_sagt_was_geschuetzt_ist(monkeypatch):
    import notification
    da = []
    monkeypatch.setattr(notification, "_graph_send", lambda to, subject, html, **k: da.append(html) or True)
    assert notification.send_portal_reply({"sender_email": "a@firma.example", "recipient_email": "b@x.example", "subject": "Vertrag"}, "Danke")
    assert "geht an b@x.example und wird verschlüsselt, eine Weiterleitung nicht. Der Betreff wird nie verschlüsselt." in da[0]


@pytest.mark.parametrize("text, soll", [
    ("5.1.1 Recipient address rejected: User unknown in virtual mailbox table", "Diese Adresse gibt es dort nicht."),
    ("5.4.1 Recipient address rejected: Access denied", "Diese Adresse gibt es dort nicht."), ("5.2.2 mailbox full", "Das Postfach ist voll."),
    ("5.3.4 too big", "Die Mail ist zu groß."), ("5.7.1 blocked", "lässt diese Mail nicht zu"), ("", "hat die Mail abgelehnt"), ("rejected", "hat die Mail abgelehnt")])
def test_ablehnung_in_worten(text, soll):
    assert soll in handler._ablehnung_in_worten(text)


def _werte(monkeypatch, **mehr):
    import settings_store
    echt = settings_store.get
    w = {"IT_KONTAKT": "Helpdesk, Durchwahl 100", "PORTAL_BRAND_NAME": "Musterfirma", "ADDIN_ENABLED": True, **mehr}
    monkeypatch.setattr(settings_store, "get", lambda k, *a: w[k] if k in w else echt(k, *a))


def test_mail_an_mitarbeiter_fuehrt_zur_hilfe(monkeypatch):
    import notification
    _werte(monkeypatch)
    da = []
    monkeypatch.setattr(notification, "_graph_send", lambda to, subject, html, *a, **k: da.append(html) or True)
    assert notification.send_user_cert_ready("a@firma.example", "CASTLE")
    # Der Weg zur Hilfe führt nicht über die Mail, die jemand gerade anzweifelt.
    assert "Hilfe: in Outlook unter „Meine" in da[0] and "/self/hilfe" not in da[0]


INTERNES = ("Durchwahl", "Automatische Nachricht", "in Outlook unter", " du ", "dein", "Dein")


@pytest.mark.parametrize("otp", [False, True])
def test_externe_bekommen_nie_die_fusszeile_fuer_mitarbeiter(monkeypatch, otp):
    """Durchwahl der IT und Du-Form gehören nicht in Mails an Geschäftspartner."""
    import notification
    _werte(monkeypatch)
    da = []
    monkeypatch.setattr(notification, "_graph_send", lambda to, subject, html, *a, **k: da.append(subject + html) or True)
    if otp:
        notification.send_portal_otp({"recipient_email": "e@partner.example", "sender_email": "c@firma.example"}, "123456")
    else:
        notification.send_portal_notification("c@firma.example", "Clara Muster", "e@partner.example", "Vertrag", "https://gw.firma.example/portal/m/x", 30)
    text = _text(da[0])
    assert "Sicher zugestellt für Musterfirma" in text and not [w for w in INTERNES if w in text], text


def test_antwort_aus_dem_portal_nennt_keine_durchwahl(monkeypatch):
    """Mitarbeiter antworten auf diese Mail nach außen: Zitiert stünde die Durchwahl beim Geschäftspartner."""
    import notification
    _werte(monkeypatch)
    da = []
    monkeypatch.setattr(notification, "_graph_send", lambda to, subject, html, **k: da.append(html) or True)
    notification.send_portal_reply({"sender_email": "a@firma.example", "recipient_email": "b@x.example", "subject": "Vertrag"}, "Danke")
    assert "Durchwahl" not in da[0] and "Automatische Nachricht von Musterfirma." in da[0]


def _meldung(monkeypatch, betreff, *a, **k):
    import email
    import email.policy
    import graph_reinject
    import handler
    import settings_store
    _werte(monkeypatch)
    da = []
    monkeypatch.setattr(handler, "_ist_eigener_absender", lambda adr: adr.endswith("@firma.example"))
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "graph")
    monkeypatch.setattr(graph_reinject, "send_via_graph_mime", lambda von, an, roh, *r: da.append((an, email.message_from_bytes(roh, policy=email.policy.default))) or True)
    marke = handler._mail_in_arbeit.set((betreff, ["e@partner.example"]))
    try:
        handler._send_ndr(*a, **k)
    finally:
        handler._mail_in_arbeit.reset(marke)
    return da


def test_meldungen_an_absender_haben_alle_dieselbe_fusszeile(monkeypatch):
    faelle = [dict(missing_certs=["e@partner.example"]), dict(override_body="Grund: x\n"), dict(override_body="x", liste=["e@partner.example"]),
              dict(override_body="Ganzer Text\n", ganz=True, grund="Link"), dict(abgelehnt={"e@partner.example": (550, "5.1.1 unknown")})]
    for fall in faelle:
        ((an, m),) = _meldung(monkeypatch, "Unterlagen", "c@firma.example", **fall)
        teil = m.get_body(("plain",)) or m
        text = teil.get_content().rstrip()
        assert an == ["c@firma.example"]
        assert text.endswith("Automatische Nachricht von Musterfirma. IT: Helpdesk, Durchwahl 100. Hilfe: in Outlook unter „Meine Signatur“."
                             if "Meine Signatur" in text else "Hilfe: in Outlook unter „Meine Abwesenheit & Signatur“."), text
        assert m["Subject"].startswith("Nicht angekommen: " if fall.get("ganz") or fall.get("abgelehnt") else "Nicht zugestellt: ")


def test_meldung_mit_durchwahl_geht_nie_an_fremde(monkeypatch):
    assert _meldung(monkeypatch, "x", "fremd@partner.example", override_body="Grund: x\n") == []


@pytest.mark.parametrize("betreff, erklaert", [("Unterlagen #enc", True), ("Unterlagen", False)])
def test_kuerzel_wird_nur_erklaert_wenn_es_im_betreff_steht(monkeypatch, betreff, erklaert):
    ((_, m),) = _meldung(monkeypatch, betreff, "c@firma.example", ["e@partner.example"])
    assert ("In deinem Betreff steht #enc." in m.get_content()) is erklaert




def test_lokal_statt_oertlich():
    """„Lokal“ ist der geläufige Ausdruck: lokales Kennwort, lokales Konto, lokale Anmeldung. Gilt für alles, was Nutzer und
    Betreiber lesen. „wörtlich“ ist nicht gemeint."""
    wurzel = APP.parent
    muster = re.compile(r"\börtlich\w*", re.I)
    dateien = [p for o in ("app", "docs", "deploy") for p in (wurzel / o).rglob("*")
               if p.suffix in {".py", ".html", ".js", ".md", ".json", ".yaml", ".yml", ".sh", ".ps1"}] + [wurzel / "README.md", wurzel / "UPDATE.md"]
    assert len(dateien) > 200
    funde = [f"{p.relative_to(wurzel)}: {m.group(0)}" for p in dateien for m in muster.finditer(p.read_text(encoding="utf-8", errors="replace"))]
    assert funde == []
    assert "mit dem lokalen Kennwort" in (APP / "webui/routen/anmeldung.py").read_text(encoding="utf-8")
    for form in ("örtliches Kennwort", "Örtliche Freigaben", "nicht örtlich ein"):
        assert muster.search(form), form
    assert not muster.search("steht wörtlich da")
