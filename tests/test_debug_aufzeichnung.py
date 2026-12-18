"""Debug-Aufzeichnung (aus dem MIME-Observatorium): ab Werk aus, Filter Pflicht, zeitlich und mengenmäßig
begrenzt, nur Arbeitsspeicher. Aufgezeichnet werden beide Fassungen: wie angekommen und Ergebnis nach dem Gateway."""
import asyncio
import email
import time

import pytest

import handler
import mime_observatory as obs
from test_zusatz_ohne_signatur import ABS, _Sitzung, _Umschlag, _mail, anlage  # noqa: F401

T0 = time.time()


@pytest.fixture(autouse=True)
def sauber():
    obs.beenden(leeren=True)
    yield
    obs.beenden(leeren=True)


def _msg(betreff="Hallo", extra=""):
    return email.message_from_string(f"From: a@x.example\r\nTo: b@y.example\r\nSubject: {betreff}\r\n{extra}\r\n\r\nText")


# ── Altstand: ohne Aufzeichnung löst weder Betreff noch Kopf etwas aus ──────────
@pytest.mark.parametrize("betreff,extra", [("Re: ACME: TEST-abc123", ""), ("Hallo", "X-ACME-Observatory: x\r\n")])
def test_ohne_aufzeichnung_wird_nichts_gespeichert(anlage, betreff, extra):
    inhalt = (extra + f"From: {ABS}\r\nTo: kunde@extern.example\r\nSubject: {betreff}\r\n"
              "Message-ID: <m1@firma.example>\r\nMIME-Version: 1.0\r\nContent-Type: text/plain\r\n\r\nText\r\n").encode()
    asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(inhalt)))
    assert obs.get_captures() == [] and not obs.aktiv()


def test_mit_aufzeichnung_und_filter_wird_im_handler_gespeichert(anlage):
    obs.starten({"betreff": "ACME: TEST-"}, 15)
    for betreff in ("Re: ACME: TEST-abc", "Etwas ganz anderes"):
        inhalt = (f"From: {ABS}\r\nTo: kunde@extern.example\r\nSubject: {betreff}\r\n"
                  "Message-ID: <m1@firma.example>\r\nMIME-Version: 1.0\r\nContent-Type: text/plain\r\n\r\nText\r\n").encode()
        asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(inhalt)))
    caps = obs.get_captures()
    assert len(caps) == 1 and "ACME: TEST-abc" in caps[0]["eingang"]["raw"]


# ── Filter ────────────────────────────────────────────────────────────────────
def test_leerer_filter_wird_abgelehnt():
    for f in ({}, {"weg": "relay"}, {"kopf_wert": "x"}, {"betreff": "  "}):
        with pytest.raises(ValueError):
            obs.starten(f, 15)
    assert not obs.aktiv()


@pytest.mark.parametrize("f,passt", [
    ({"absender": "a@x.example"}, True), ({"absender": "*@x.example"}, True), ({"absender": "z@x.example"}, False),
    ({"empfaenger": "b@y.example"}, True), ({"empfaenger": "*@z.example"}, False),
    ({"betreff": "hall"}, True), ({"betreff": "nein"}, False),
    ({"kopf_name": "X-Test"}, True), ({"kopf_name": "X-Test", "kopf_wert": "wert"}, True),
    ({"kopf_name": "X-Test", "kopf_wert": "anders"}, False), ({"kopf_name": "X-Fehlt"}, False),
    ({"absender": "a@x.example", "betreff": "nein"}, False),           # UND
    ({"absender": "a@x.example", "weg": "relay"}, False), ({"absender": "a@x.example", "weg": "exchange"}, True),
])
def test_filter(f, passt):
    msg = _msg("Hallo", "X-Test: Mein Wert\r\n")
    fp = obs.filter_pruefen(f)
    assert obs.passt(fp, "a@x.example", ["b@y.example"], "Hallo", msg, "exchange") is passt


# ── Zeit ──────────────────────────────────────────────────────────────────────
def test_dauergrenzen():
    for minuten in (0, -1, obs.HOECHST_MIN + 1, "abc"):
        with pytest.raises(ValueError):
            obs.starten({"betreff": "x"}, minuten, jetzt=T0)
    assert obs.starten({"betreff": "x"}, None, jetzt=T0)["bis"] == T0 + obs.STANDARD_MIN * 60
    assert obs.starten({"betreff": "x"}, obs.HOECHST_MIN, jetzt=T0)["aktiv"]


def test_ablauf_stoppt_aufzeichnung_und_leert_nach_karenz():
    obs.starten({"betreff": "x"}, 5, jetzt=T0)
    obs.eingang(b"Message-ID: <a@x>\r\n\r\nText")
    assert obs.aktiv(T0 + 60) and not obs.aktiv(T0 + 301)
    assert len(obs.get_captures()) == 1            # Karenz: noch ansehbar
    assert obs.stand(T0 + 301 + obs.KARENZ_S - 5)["anzahl"] == 1
    assert obs.stand(T0 + 300 + obs.KARENZ_S + 5)["anzahl"] == 0


def test_neustart_ist_aus():
    import importlib
    obs.starten({"betreff": "x"}, 5)
    neu = importlib.reload(obs)
    assert not neu.aktiv() and neu.get_captures() == []


# ── Grenzen ───────────────────────────────────────────────────────────────────
def test_je_fassung_gekuerzt():
    obs.starten({"betreff": "x"}, 5)
    obs.eingang(b"Message-ID: <g@x>\r\n\r\n" + b"A" * (obs.MAX_JE_FASSUNG * 2))
    f = obs.get_captures()[0]["eingang"]
    assert f["gekuerzt"] is True and len(f["raw"]) <= obs.MAX_JE_FASSUNG and f["groesse"] > obs.MAX_JE_FASSUNG


def test_hoechstens_20_mails_aelteste_faellt_weg():
    obs.starten({"betreff": "x"}, 5)
    for i in range(obs.MAX_MAILS + 5):
        obs.eingang(f"Message-ID: <{i}@x>\r\n\r\nText".encode(), label=str(i))
    caps = obs.get_captures()
    assert len(caps) == obs.MAX_MAILS and caps[0]["label"] == str(obs.MAX_MAILS + 4) and caps[-1]["label"] == "5"


def test_summe_nie_ueber_grenze_neueste_bleibt():
    obs.starten({"betreff": "x"}, 5)
    for i in range(18):
        obs.eingang(f"Message-ID: <{i}@x>\r\n\r\n".encode() + b"A" * obs.MAX_JE_FASSUNG)
    summe = sum(len(c["eingang"]["raw"]) for c in obs.get_captures())
    assert summe <= obs.MAX_SUMME and obs.get_captures()[0]["label"] == ""
    assert len(obs.get_captures()) < 18


# ── Beide Fassungen ───────────────────────────────────────────────────────────
def test_ergebnis_nach_dem_gateway_wird_angehaengt_ueber_reinject():
    import reinject
    obs.starten({"betreff": "x"}, 5)
    obs.eingang(b"Message-ID: <m9@x>\r\nSubject: x\r\n\r\nVorher")
    reinject._umleitung.set(lambda *a: None)
    try:
        reinject.send("a@x.example", ["b@y.example"], b"Message-ID: <m9@x>\r\nSubject: x\r\n\r\nNachher [Sig]")
    finally:
        reinject._umleitung.set(None)
    c = obs.get_captures()[0]
    assert "Vorher" in c["eingang"]["raw"] and "Nachher [Sig]" in c["ergebnisse"][0]["raw"]


def test_ohne_aufzeichnung_haengt_reinject_nichts_an():
    import reinject
    reinject._umleitung.set(lambda *a: None)
    try:
        reinject.send("a@x.example", ["b@y.example"], b"Message-ID: <m8@x>\r\n\r\nText")
    finally:
        reinject._umleitung.set(None)
    assert obs.get_captures() == []


# ── Aufgabe / Banner ──────────────────────────────────────────────────────────
def test_aufgabe_nur_waehrend_die_aufzeichnung_laeuft():
    import abnahme
    import aufgaben
    assert abnahme._debug_aufzeichnung()["zustand"] == abnahme.OK
    obs.starten({"betreff": "x"}, 5)
    assert abnahme._debug_aufzeichnung()["zustand"] == abnahme.OFFEN
    a = next(x for x in aufgaben.AUFGABEN if x.kennung == "debug-aufzeichnung")
    assert a.dringend and a.pruefung == abnahme._debug_aufzeichnung


# ── Routen ────────────────────────────────────────────────────────────────────
@pytest.fixture
def admin(monkeypatch):
    from starlette.testclient import TestClient
    import sso
    from webui import app as wa
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-aufzeichnung")
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    with TestClient(wa.app) as c:
        c.cookies.set(sso.SESSION_COOKIE, keks)
        yield c


def test_routen_start_abruf_ende(admin, caplog):
    import logging
    assert admin.post("/api/debug/aufzeichnung", json={"filter": {}}).status_code == 400
    assert admin.post("/api/test/send-graph-acme", json={"from_email": "a@x.example"}).status_code == 409
    r = admin.post("/api/debug/aufzeichnung", json={"filter": {"betreff": "geheim"}, "minuten": 15})
    assert r.status_code == 200 and r.json()["stand"]["aktiv"]
    obs.eingang(b"Message-ID: <r1@x>\r\nSubject: geheim\r\n\r\nInhalt")
    with caplog.at_level(logging.INFO):
        d = admin.get("/api/debug/aufzeichnung").json()
    assert d["captures"] and "Inhalt" in d["captures"][0]["raw"]
    assert any("abgerufen" in m and "Inhalt" not in m and "geheim" not in m for m in caplog.messages), \
        "der Abruf wird ohne Inhalt protokolliert"
    assert admin.get("/api/test/acme-capture").json()["captures"], "alter Pfad bleibt als Alias"
    assert admin.delete("/api/debug/aufzeichnung").json()["ok"]
    assert obs.get_captures() == [] and not obs.aktiv()


def test_mail_von_nicht_erlaubter_quelle_wird_nie_aufgezeichnet(anlage, monkeypatch):
    """Die Aufzeichnung steht hinter der Quell-IP-Prüfung: Wer nicht einliefern darf, landet auch nicht im Puffer."""
    import smtp_acl
    monkeypatch.setattr(smtp_acl, "is_allowed", lambda ip: False)
    obs.starten({"betreff": "Hallo"}, 15)
    asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(_mail(betreff="Hallo"))))
    assert obs.get_captures() == []
