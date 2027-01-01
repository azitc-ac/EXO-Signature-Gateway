"""Notbetrieb-Webmail (/notfall): Lesen aus dem Schatten, Rechte, sichere Anzeige.

Was hier nicht brechen darf: Niemand liest ein Postfach ohne Vollzugriff, und
HTML aus fremden Mails läuft nie im Kontext des Gateways (durchgesetzte CSP,
Anhänge nur als Download).
"""
from __future__ import annotations

import asyncio

import json
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

import config  # noqa: E402
import notbetrieb_schluessel
import notbetrieb  # noqa: E402
import notbetrieb_lesen  # noqa: E402
import notbetrieb_rechte  # noqa: E402
import settings_store  # noqa: E402

HTML_MAIL = (
    b"From: =?utf-8?q?M=C3=BCller?= <kunde@extern.example>\r\nTo: a@firma.at\r\nCc: team@firma.at\r\n"
    b"Subject: =?utf-8?q?Angebot_f=C3=BCr_Sie?=\r\nMessage-ID: <h1@extern.example>\r\n"
    b"Date: Fri, 13 Nov 2026 10:00:00 +0100\r\nMIME-Version: 1.0\r\n"
    b"Content-Type: multipart/mixed; boundary=\"AA\"\r\n\r\n"
    b"--AA\r\nContent-Type: multipart/related; boundary=\"BB\"\r\n\r\n"
    b"--BB\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
    b"<p>Hallo <b>Welt</b> Rabattcode XK42</p><img src=\"cid:logo@x\"><img src=\"https://tracker.example/p.gif\">"
    b"<script>alert(1)</script>\r\n"
    b"--BB\r\nContent-Type: image/png\r\nContent-ID: <logo@x>\r\nContent-Transfer-Encoding: base64\r\n\r\n"
    b"iVBORw0KGgo=\r\n--BB--\r\n"
    b"--AA\r\nContent-Type: text/html; name=\"boese.html\"\r\nContent-Disposition: attachment; filename=\"boese.html\"\r\n\r\n"
    b"<script>document.cookie</script>\r\n--AA--\r\n")
TEXT_MAIL = (b"From: b@firma.at\r\nTo: a@firma.at\r\nSubject: Nur Text 100%_echt\r\nMessage-ID: <t1@firma.at>\r\n"
             b"\r\nZeile eins\r\nZeile zwei\r\n")
ROH = json.dumps({
    "konten": [{"primary": "a@firma.at", "upn": "a@firma.at", "typ": "UserMailbox"},
               {"primary": "b@firma.at", "upn": "b@firma.at", "typ": "UserMailbox"},
               {"primary": "team@firma.at", "upn": "team@firma.at", "typ": "SharedMailbox"},
               {"primary": "chef@firma.at", "upn": "chef@firma.at", "typ": "UserMailbox"}],
    "rechte": [{"postfach": "team@firma.at", "nutzer": "a@firma.at", "recht": "voll"},
               {"postfach": "chef@firma.at", "nutzer": "a@firma.at", "recht": "auftrag"}]})


@pytest.fixture
def schatten(monkeypatch, tmp_path):
    werte = {"NOTBETRIEB_AKTIV": True, "SSO_SESSION_SECRET": "s" * 64,
             "MAILBOX_CONFIG": {"a@firma.at": {"sig": True}},
             # Inhalte vor dem Notfall nur für die Probegruppe — a@ gehört dazu.
             "NOTBETRIEB_PROBEGRUPPE": ["a@firma.at"],
             # Zweiter Faktor: eigene Tests in test_notbetrieb_faktor.py.
             "NOTBETRIEB_ZWEITFAKTOR": False}
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", lambda p: werte.update(p))
    notbetrieb_rechte.speichern(notbetrieb_rechte.parse(ROH))
    ids = {}
    for pf, gid, ordner, mime, zeit in [("a@firma.at", "g-html", "ord-in", HTML_MAIL, "2026-11-13T09:00:00Z"),
                                        ("a@firma.at", "g-text", "ord-in", TEXT_MAIL, "2026-11-13T08:00:00Z"),
                                        ("team@firma.at", "g-team", "ord-t", TEXT_MAIL, "2026-11-13T07:00:00Z"),
                                        ("b@firma.at", "g-b", "ord-b", TEXT_MAIL, "2026-11-13T07:00:00Z")]:
        pfad = notbetrieb._schreiben(pf, gid, mime)
        with notbetrieb._conn() as conn:
            conn.execute("INSERT INTO mails (postfach, graph_id, ordner, imid, empfangen, gelesen, datei, herkunft)"
                         " VALUES (?,?,?,?,?,0,?,'exo')", (pf, gid, ordner, "<x>", zeit, str(pfad)))
        ids[gid] = gid
    with notbetrieb._conn() as conn:
        conn.executemany("INSERT INTO ordner (postfach, id, eltern, name, wk) VALUES (?,?,?,?,?)",
                         [("a@firma.at", "ord-in", "root", "Posteingang", "inbox"),
                          ("a@firma.at", "ord-x", "root", "Archiv", None),
                          ("team@firma.at", "ord-t", "root", "Posteingang", "inbox")])
    # Lokal im Notbetrieb angenommen: liegt unter dem bekannten Namen „inbox“.
    notbetrieb.lokal_ablegen("a@firma.at", "inbox", TEXT_MAIL.replace(b"Nur Text", b"Lokal angekommen"))
    return werte


# ── Lesen ───────────────────────────────────────────────────────────────────

def test_ordner_zaehlt_lokale_post_zum_posteingang(schatten):
    o = {x["name"]: x for x in notbetrieb_lesen.ordner("a@firma.at")}
    assert o["Posteingang"]["anzahl"] == 3 and o["Archiv"]["anzahl"] == 0
    assert notbetrieb_lesen.ordner("a@firma.at")[0]["wk"] == "inbox"


def test_liste_dekodiert_kopf_und_sortiert(schatten):
    l = notbetrieb_lesen.liste("a@firma.at", "ord-in")
    assert l["gesamt"] == 3
    betreffe = [m["betreff"] for m in l["mails"]]
    assert "Angebot für Sie" in betreffe and "Lokal angekommen 100%_echt" in betreffe
    html = next(m for m in l["mails"] if m["graph_id"] == "g-html")
    assert html["von"].startswith("Müller") and html["anhang"] == 1


def test_suche_findet_text_im_rumpf_und_maskiert_platzhalter(schatten):
    assert [m["graph_id"] for m in notbetrieb_lesen.liste("a@firma.at", suche="XK42")["mails"]] == ["g-html"]
    # „%“ und „_“ sind in LIKE Platzhalter — gesucht wird aber der Text selbst.
    assert notbetrieb_lesen.liste("a@firma.at", suche="100%_echt")["gesamt"] == 2
    assert notbetrieb_lesen.liste("a@firma.at", suche="%")["gesamt"] == 2
    # Suche bleibt im Postfach.
    assert all(m["graph_id"] != "g-team" for m in notbetrieb_lesen.liste("a@firma.at", suche="Zeile")["mails"])


def test_filter_ungelesen_und_anhang(schatten):
    alle = {m["graph_id"] for m in notbetrieb_lesen.liste("a@firma.at", "ord-in")["mails"]}
    assert {"g-html", "g-text"} <= alle
    # g-html hat einen Anhang, g-text keinen.
    assert {m["graph_id"] for m in notbetrieb_lesen.liste("a@firma.at", "ord-in", mit_anhang=True)["mails"]} == {"g-html"}
    with notbetrieb._conn() as conn:
        conn.execute("UPDATE mails SET gelesen=1 WHERE graph_id='g-html'")
    ungelesen = {m["graph_id"] for m in notbetrieb_lesen.liste("a@firma.at", "ord-in", ungelesen=True)["mails"]}
    assert "g-html" not in ungelesen and "g-text" in ungelesen
    assert notbetrieb_lesen.liste("a@firma.at", "ord-in", ungelesen=True, mit_anhang=True)["gesamt"] == 0


@pytest.mark.parametrize("betreff, schluessel", [
    ("Angebot", "angebot"), ("AW: Angebot", "angebot"), ("Re: AW:  WG: angebot ", "angebot"),
    ("AW[2]: Angebot", "angebot"), ("Fwd: Re: Angebot", "angebot"), ("Angebot: Re", "angebot: re"),
    ("", ""), (None, ""),
])
def test_unterhaltung_schluessel(betreff, schluessel):
    assert notbetrieb_lesen.unterhaltung(betreff) == schluessel


def test_unterhaltungen_nur_als_option(schatten):
    """Vorgabe: jede Mail einzeln. Mit Option: je Unterhaltung die neueste,
    die übrigen als „weitere“."""
    # Der Betreff kommt aus dem MIME (die Kopfspalten trägt das Gateway selbst nach).
    for gid, betreff, zeit in (("u1", "Projekt X", "2026-11-13T06:00:00Z"), ("u2", "AW: Projekt X", "2026-11-13T06:30:00Z")):
        mime = (f"From: b@firma.at\r\nTo: a@firma.at\r\nSubject: {betreff}\r\nMessage-ID: <{gid}@x>\r\n\r\nText\r\n").encode()
        pfad = notbetrieb._schreiben("a@firma.at", gid, mime)
        with notbetrieb._conn() as conn:
            conn.execute("INSERT INTO mails (postfach, graph_id, ordner, imid, empfangen, gelesen, datei, herkunft)"
                         " VALUES ('a@firma.at',?,'ord-in',?,?,0,?,'exo')", (gid, f"<{gid}@x>", zeit, str(pfad)))
    einzeln = notbetrieb_lesen.liste("a@firma.at", "ord-in")
    assert {"u1", "u2"} <= {m["graph_id"] for m in einzeln["mails"]} and "anzahl" not in einzeln["mails"][0]
    gruppiert = notbetrieb_lesen.liste("a@firma.at", "ord-in", unterhaltungen=True)
    projekt = [m for m in gruppiert["mails"] if m["graph_id"] in ("u1", "u2")]
    assert len(projekt) == 1 and projekt[0]["graph_id"] == "u2" and projekt[0]["anzahl"] == 2
    assert [w["graph_id"] for w in projekt[0]["weitere"]] == ["u1"]
    assert gruppiert["gesamt"] == einzeln["gesamt"] - 1


def test_mail_und_inhalt(schatten):
    m = notbetrieb_lesen.mail("a@firma.at", "g-html")
    assert m["betreff"] == "Angebot für Sie" and m["html"] and m["cc"][0]["adresse"] == "team@firma.at"
    assert [a["name"] for a in m["anhaenge"]] == ["boese.html"]
    inhalt = notbetrieb_lesen.inhalt_html("a@firma.at", "g-html")
    assert "data:image/png;base64,iVBORw0KGgo=" in inhalt and "cid:logo@x" not in inhalt
    t = notbetrieb_lesen.mail("a@firma.at", "g-text")
    assert t["html"] is False and "Zeile zwei" in t["text"]


def test_nur_postfaecher_mit_vollzugriff(schatten):
    assert notbetrieb_lesen.darf_lesen("a@firma.at", "a@firma.at")
    assert notbetrieb_lesen.darf_lesen("a@firma.at", "TEAM@firma.at")
    assert not notbetrieb_lesen.darf_lesen("a@firma.at", "chef@firma.at")     # nur „im Auftrag“
    assert not notbetrieb_lesen.darf_lesen("a@firma.at", "b@firma.at")


# ── Endpunkte ───────────────────────────────────────────────────────────────

@pytest.fixture
def client(schatten, monkeypatch):
    from fastapi.testclient import TestClient
    import notbetrieb_anmeldung
    from webui.app import app

    def anmelden(benutzer, passwort, quelle=""):
        if passwort != "richtig":
            return {"ok": False, "error": "Name oder Kennwort falsch."}
        return {"ok": True, "benutzer": benutzer, "postfach": "a@firma.at", "zugriff": []}

    monkeypatch.setattr(notbetrieb_anmeldung, "anmelden", anmelden)
    return TestClient(app, base_url="https://testserver")


def _anmelden(c):
    r = c.post("/notfall/anmelden", json={"benutzer": "a.ad@firma.local", "passwort": "richtig"})
    assert r.status_code == 200
    return r


def test_ohne_anmeldung_kein_zugriff(client):
    assert client.get("/notfall/api/ich").status_code == 401
    assert client.get("/notfall/api/liste", params={"postfach": "a@firma.at"}).status_code == 401
    assert client.post("/notfall/anmelden", json={"benutzer": "x", "passwort": "falsch"}).status_code == 401


def test_sitzungscookie_ist_eng_gefasst(client):
    kopf = _anmelden(client).headers["set-cookie"].lower()
    for teil in ("httponly", "secure", "samesite=strict", "path=/notfall"):
        assert teil in kopf


def test_gefaelschtes_cookie_wird_abgewiesen(client):
    client.cookies.set("nb_sitzung", "eyJiIjoiYkBmaXJtYS5hdCJ9.falsch.signiert", path="/notfall")
    assert client.get("/notfall/api/ich").status_code == 401


def test_fremdes_postfach_403(client):
    _anmelden(client)
    for pf in ("b@firma.at", "chef@firma.at"):
        assert client.get("/notfall/api/liste", params={"postfach": pf}).status_code == 403
        assert client.get("/notfall/api/mail", params={"postfach": pf, "id": "g-b"}).status_code == 403
        assert client.get("/notfall/inhalt", params={"postfach": pf, "id": "g-b"}).status_code == 403
    # Eigene Kennung in fremdem Postfach erfragen: nicht gefunden statt Inhalt.
    assert client.get("/notfall/api/mail", params={"postfach": "team@firma.at", "id": "g-html"}).status_code == 404


def test_ich_listet_eigenes_und_geteiltes(client):
    _anmelden(client)
    d = client.get("/notfall/api/ich").json()
    assert [p["postfach"] for p in d["zugriff"]] == ["a@firma.at", "team@firma.at"]


def test_inhalt_mit_durchgesetzter_csp(client):
    _anmelden(client)
    r = client.get("/notfall/inhalt", params={"postfach": "a@firma.at", "id": "g-html"})
    csp = r.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "sandbox" in csp and "script-src" not in csp
    assert "img-src data:" in csp          # externe Bilder (Tracker) bleiben draußen
    assert r.headers["x-frame-options"] == "SAMEORIGIN"
    # Links im neuen Tab: <base target> im Dokument, Sandbox NUR um Popups erweitert.
    assert r.text.count('<base target="_blank">') == 1
    assert "sandbox allow-popups allow-popups-to-escape-sandbox;" in csp + ";"



def test_inhalt_markiert_suchwoerter_nur_im_text(client):
    _anmelden(client)
    r = client.get("/notfall/inhalt", params={"postfach": "a@firma.at", "id": "g-html", "markieren": "xk42 welt"})
    assert '<mark style="background:#fde68a;color:#1e293b">XK42</mark>' in r.text      # Schreibung der Mail
    assert '<b><mark style="background:#fde68a;color:#1e293b">Welt</mark></b>' in r.text
    assert "default-src 'none'" in r.headers["content-security-policy"]                  # weiter mit CSP
    ohne = client.get("/notfall/inhalt", params={"postfach": "a@firma.at", "id": "g-html"}).text
    assert "<mark" not in ohne


@pytest.mark.parametrize("roh, wort, erwartet", [
    # Tag-Namen, Attribute, Entitäten, Kommentare bleiben unberührt.
    ('<a href="mark.html" title="Angebot">x</a>', "angebot", '<a href="mark.html" title="Angebot">x</a>'),
    ('<p>A &amp; B</p>', "amp", '<p>A &amp; B</p>'),
    ('<p>&#252;ber</p>', "252", '<p>&#252;ber</p>'),
    ('<!-- Angebot --><p>x</p>', "angebot", '<!-- Angebot --><p>x</p>'),
    # Kein sichtbarer Text: head, style, title.
    ('<head><title>Angebot</title><style>.angebot{}</style></head><p>Angebot</p>', "angebot",
     '<head><title>Angebot</title><style>.angebot{}</style></head><p><mark style="background:#fde68a;'
     'color:#1e293b">Angebot</mark></p>'),
    # Sonderzeichen im Suchwort sind Text, kein Muster.
    ('<p>a.b axb</p>', "a.b", '<p><mark style="background:#fde68a;color:#1e293b">a.b</mark> axb</p>'),
])
def test_markieren_html_greift_nie_ins_markup(roh, wort, erwartet):
    assert notbetrieb_lesen.markieren_html(roh, [wort]) == erwartet


def test_suche_zeigt_den_treffer_in_der_vorschau(schatten):
    lang = TEXT_MAIL.replace(b"Zeile eins", b"Vorrede " * 40 + b"Rabatt QW77 gilt bis Freitag")
    _ablegen("g-lang", lang)
    for gruppiert in (False, True):
        m = next(z for z in notbetrieb_lesen.liste("a@firma.at", suche="qw77", unterhaltungen=gruppiert)["mails"]
                 if z["graph_id"] == "g-lang")
        assert m["vorschau"].startswith("…") and "QW77" in m["vorschau"], m["vorschau"]
    # Ohne Suche: Textanfang wie bisher.
    m = next(z for z in notbetrieb_lesen.liste("a@firma.at", "ord-x")["mails"] if z["graph_id"] == "g-lang")
    assert m["vorschau"].startswith("Vorrede")


PNG_1x1 = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f"
           b"\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


@pytest.mark.parametrize("daten, typ", [
    (PNG_1x1, "image/png"), (b"\xff\xd8\xff\xe0rest", "image/jpeg"), (b"GIF89a...", "image/gif"),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"), (b"%PDF-1.7\n", "application/pdf"),
    (b"<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>", None),
    (b"<html><script>alert(1)</script>", None), (b"", None),
])
def test_vorschau_typ_aus_den_bytes(daten, typ):
    assert notbetrieb_lesen.vorschau_typ(daten) == typ


def test_anhang_vorschau_nur_fuer_erkannte_typen(client, schatten):
    """Der angegebene Typ zählt nicht: HTML, das sich als image/png ausgibt,
    bekommt keine Vorschau. Ein echtes Bild schon — in eigener Sandbox."""
    import base64
    mime = (b"From: b@firma.at\r\nTo: a@firma.at\r\nSubject: Bild\r\nMessage-ID: <bild@x>\r\n"
            b"Content-Type: multipart/mixed; boundary=B\r\n\r\n--B\r\nContent-Type: text/plain\r\n\r\nHier.\r\n"
            b"--B\r\nContent-Type: image/png; name=\"echt.png\"\r\nContent-Disposition: attachment; filename=\"echt.png\"\r\n"
            b"Content-Transfer-Encoding: base64\r\n\r\n" + base64.b64encode(PNG_1x1) + b"\r\n"
            b"--B\r\nContent-Type: image/png; name=\"falsch.png\"\r\nContent-Disposition: attachment; filename=\"falsch.png\"\r\n\r\n"
            b"<html><script>alert(1)</script></html>\r\n--B--\r\n")
    pfad = notbetrieb._schreiben("a@firma.at", "g-bild", mime)
    with notbetrieb._conn() as conn:
        conn.execute("INSERT INTO mails (postfach, graph_id, ordner, imid, empfangen, gelesen, datei, herkunft)"
                     " VALUES ('a@firma.at','g-bild','ord-in','<bild@x>','2026-11-13T10:00:00Z',0,?,'exo')", (str(pfad),))
    _anmelden(client)
    m = client.get("/notfall/api/mail", params={"postfach": "a@firma.at", "id": "g-bild"}).json()
    assert [(a["name"], a["vorschau"]) for a in m["anhaenge"]] == [("echt.png", "image/png"), ("falsch.png", "")]
    q = {"postfach": "a@firma.at", "id": "g-bild"}
    r = client.get("/notfall/anhang/ansehen", params={**q, "nr": 0})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content == PNG_1x1
    assert r.headers["content-security-policy"].startswith("sandbox") and r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-disposition"].startswith("inline;")
    assert client.get("/notfall/anhang/ansehen", params={**q, "nr": 1}).status_code == 415
    # Fremdes Postfach ohne Recht: wie beim Download.
    assert client.get("/notfall/anhang/ansehen", params={"postfach": "b@firma.at", "id": "g-b", "nr": 0}).status_code == 403


def test_anhang_nur_als_download(client):
    _anmelden(client)
    r = client.get("/notfall/anhang", params={"postfach": "a@firma.at", "id": "g-html", "nr": 0})
    assert r.status_code == 200 and r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"].startswith("attachment;")
    assert client.get("/notfall/anhang", params={"postfach": "a@firma.at", "id": "g-html", "nr": 5}).status_code == 404


def test_lesen_markiert_als_gelesen(client):
    _anmelden(client)
    client.get("/notfall/api/mail", params={"postfach": "a@firma.at", "id": "g-text"})
    m = {x["graph_id"]: x for x in notbetrieb_lesen.liste("a@firma.at", "ord-in")["mails"]}
    assert m["g-text"]["gelesen"] == 1 and m["g-html"]["gelesen"] == 0


def test_ausgeschaltet_gibt_es_kein_webmail(client, schatten):
    _anmelden(client)
    schatten["NOTBETRIEB_AKTIV"] = False
    assert client.get("/notfall").status_code == 404
    assert client.get("/notfall/api/ich").status_code == 404



# ── Echte Strukturen (durchs Gateway signierte Testmails) ─────────────────────

SIG_HTML = (b"--ALT\r\nContent-Type: text/plain\r\n\r\nText\r\n"
            b"--ALT\r\nContent-Type: multipart/related; boundary=\"REL\"\r\n\r\n"
            b"--REL\r\nContent-Type: text/html\r\n\r\n<p>Hallo</p><img src=\"cid:sig-img-1@gw\">\r\n"
            b"--REL\r\nContent-Type: image/png\r\nContent-Disposition: inline\r\nContent-ID: <sig-img-1@gw>\r\n"
            b"Content-Transfer-Encoding: base64\r\n\r\niVBORw0KGgo=\r\n--REL--\r\n--ALT--\r\n")
SIGNIERT_MIT_PDF = (
    b"From: adelev@firma.at\r\nTo: a@firma.at\r\nSubject: PDF signiert\r\nMessage-ID: <s1@firma.at>\r\n"
    b"Content-Type: multipart/signed; protocol=\"application/pkcs7-signature\"; boundary=\"SIG\"\r\n\r\n"
    b"--SIG\r\nContent-Type: multipart/mixed; boundary=\"MIX\"\r\n\r\n"
    b"--MIX\r\nContent-Type: multipart/alternative; boundary=\"ALT\"\r\n\r\n" + SIG_HTML +
    b"--MIX\r\nContent-Type: application/pdf\r\nContent-Disposition: attachment; filename=\"nb-test.pdf\"\r\n"
    b"Content-Transfer-Encoding: base64\r\n\r\nJVBERi0=\r\n--MIX--\r\n"
    b"--SIG\r\nContent-Type: application/pkcs7-signature; name=\"smime.p7s\"\r\n"
    b"Content-Disposition: attachment; filename=\"smime.p7s\"\r\nContent-Transfer-Encoding: base64\r\n\r\nMIIB\r\n"
    b"--SIG--\r\n")
SIGNIERT_NUR_TEXT = SIGNIERT_MIT_PDF.replace(b"PDF signiert", b"Text signiert").replace(
    b"--MIX\r\nContent-Type: application/pdf\r\nContent-Disposition: attachment; filename=\"nb-test.pdf\"\r\n"
    b"Content-Transfer-Encoding: base64\r\n\r\nJVBERi0=\r\n", b"")


def _ablegen(gid, mime):
    pfad = notbetrieb._schreiben("a@firma.at", gid, mime)
    with notbetrieb._conn() as conn:
        conn.execute("INSERT INTO mails (postfach, graph_id, ordner, imid, empfangen, gelesen, datei, herkunft)"
                     " VALUES ('a@firma.at',?,'ord-x','<s>','2026-11-14T12:28:00Z',0,?,'exo')", (gid, str(pfad)))


def test_pdf_in_signierter_huelle_wird_gefunden_signatur_nicht(schatten):
    _ablegen("g-sig-pdf", SIGNIERT_MIT_PDF)
    m = notbetrieb_lesen.mail("a@firma.at", "g-sig-pdf")
    assert [a["name"] for a in m["anhaenge"]] == ["nb-test.pdf"]
    assert m["signiert"] is True and m["verschluesselt"] is False
    daten, name, _ = notbetrieb_lesen.anhang("a@firma.at", "g-sig-pdf", 0)
    assert name == "nb-test.pdf" and daten.startswith(b"%PDF")
    # Das Signatur-Logo (cid, inline) ist kein Anhang, sondern Bild im Text.
    assert "data:image/png;base64," in notbetrieb_lesen.inhalt_html("a@firma.at", "g-sig-pdf")


def test_signierte_textmail_hat_keinen_anhang(schatten):
    _ablegen("g-sig-text", SIGNIERT_NUR_TEXT)
    assert notbetrieb_lesen.mail("a@firma.at", "g-sig-text")["anhaenge"] == []
    zeile = next(z for z in notbetrieb_lesen.liste("a@firma.at", "ord-x")["mails"] if z["graph_id"] == "g-sig-text")
    assert zeile["anhang"] == 0


def test_alte_kopfdaten_werden_nach_regelwechsel_neu_gelesen(schatten):
    _ablegen("g-sig-text", SIGNIERT_NUR_TEXT)
    notbetrieb_lesen.liste("a@firma.at", "ord-x")
    with notbetrieb._conn() as conn:                     # Stand einer früheren Fassung vortäuschen
        conn.execute("UPDATE mails SET anhang=1 WHERE graph_id='g-sig-text'")
        conn.execute("UPDATE meta SET v='1' WHERE k='kopf_stand'")
    zeile = next(z for z in notbetrieb_lesen.liste("a@firma.at", "ord-x")["mails"] if z["graph_id"] == "g-sig-text")
    assert zeile["anhang"] == 0


def test_kopfzeile_lesbar_und_auf_der_anmeldeseite_leer():
    """Postfachwahl und „Abmelden“ dürfen im hellen Modus nicht weiß auf
    weiß stehen (Flächenfarbe in der dunklen Kopfzeile) und nicht schon auf der
    Anmeldeseite erscheinen (display:flex schlägt sonst das hidden-Attribut)."""
    html = (WURZEL / "app/webui/templates/notfall.html").read_text(encoding="utf-8")
    assert "[hidden] { display: none !important; }" in html
    assert "header button, header select { background: transparent; color: #fff;" in html
    assert 'id="kopf-rechts" hidden' in html


def test_ungelesen_kommt_aus_exchange(schatten, monkeypatch):
    """isRead aus dem Delta landet als gelesen=0/1 in der Kopie."""
    import test_notbetrieb as t
    werte = schatten
    werte["MAILBOX_CONFIG"] = {"a@firma.at": {"sig": True}}
    werte["NOTBETRIEB_UMFANG"] = "aktivierte"
    g = t.Graph()
    g.seiten["mailFolders/ord-in/messages/delta"] = {"value": [
        {"id": "u-neu", "internetMessageId": "<u@x>", "receivedDateTime": t._iso(t.JETZT), "isRead": False},
        {"id": "r-neu", "internetMessageId": "<r@x>", "receivedDateTime": t._iso(t.JETZT), "isRead": True}],
        "@odata.deltaLink": "https://graph/d?x=1"}
    g.mime.update({"u-neu": TEXT_MAIL, "r-neu": TEXT_MAIL})
    monkeypatch.setattr(notbetrieb.httpx, "Client", g.client)
    monkeypatch.setattr(notbetrieb.graph_client, "_acquire_token", lambda: "tok")
    notbetrieb.abgleich_alle()
    m = {z["graph_id"]: z for z in notbetrieb_lesen.liste("a@firma.at", "ord-in")["mails"]}
    assert m["u-neu"]["gelesen"] == 0 and m["r-neu"]["gelesen"] == 1
    zahl = next(o for o in notbetrieb_lesen.ordner("a@firma.at") if o["id"] == "ord-in")
    assert zahl["ungelesen"] >= 1


# ── Senden ──────────────────────────────────────────────────────────────────

import email as _email
import email.policy as _policy

import notbetrieb_senden as ns
import mail_audit as _mail_audit  # noqa: E402
import sig_thread as _sig_thread  # noqa: E402

# Die echten Funktionen — die Fixture `postfix` ersetzt sie (test_vorschau_haelt_nichts_fest).
_ECHT_LOG_EVENT, _ECHT_MERKEN = _mail_audit.log_event, _sig_thread.merken


@pytest.fixture
def postfix(monkeypatch, schatten):
    """Direktversand eingerichtet; die Übergabe an Postfix wird mitgeschrieben."""
    import direktversand
    import reinject
    uebergeben = []
    monkeypatch.setattr(direktversand, "aktiv", lambda: True)
    monkeypatch.setattr(reinject, "_an_postfix",
                        lambda von, empf, inhalt, host, port: uebergeben.append((von, empf, inhalt)))
    monkeypatch.setattr(ns, "_gesendet", {})
    # Der echte Handler läuft mit — Graph, Vorlagen und Protokoll ersetzt.
    # Erreicht eine Mail den Weg nach Exchange, greift die Umleitung nicht.
    monkeypatch.setattr(reinject, "_senden",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("Exchange-Weg im Notbetrieb")))
    import graph_client
    import mail_audit
    import sig_thread
    import signature_engine

    async def _user(e):
        return graph_client.UserData(mail=e, displayName="Anna Muster")
    monkeypatch.setattr(graph_client, "get_user", _user)
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, **kw: (
        f"<p>SIG {u.displayName}</p>", f"SIG {u.displayName}"))
    monkeypatch.setattr(sig_thread, "kennt", lambda *a: False)
    monkeypatch.setattr(sig_thread, "merken", lambda *a: None)
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: None)
    return uebergeben


def _senden(*a, **k):
    return asyncio.run(ns.senden(*a, **k))


def _lokal(postfach, ordner):
    with notbetrieb._conn() as conn:
        return [dict(z) for z in conn.execute(
            "SELECT * FROM mails WHERE postfach=? AND ordner=? AND herkunft='lokal'", (postfach, ordner))]


def _mime(zeile):
    return _email.message_from_bytes(notbetrieb_schluessel.lesen(zeile["datei"]), policy=_policy.default)


def test_senderecht_aus_dem_abbild(schatten):
    assert ns.senderecht("a@firma.at", "a@firma.at") == "eigen"
    assert ns.senderecht("a@firma.at", "chef@firma.at") == "auftrag"
    assert ns.senderecht("a@firma.at", "team@firma.at") is None      # nur Vollzugriff
    assert ns.senderecht("a@firma.at", "b@firma.at") is None


def test_intern_landet_in_der_kopie_des_empfaengers_extern_bei_postfix(postfix):
    erg = _senden("a@firma.at", "a@firma.at", "b@firma.at, Kunde <kunde@extern.example>", bcc="geheim@extern.example",
                    betreff="Hallo Ü", text="Grüße")
    assert (erg["intern"], erg["extern"]) == (1, 2)
    # Postfix bekommt nur die externen, OHNE Bcc-Kopf
    von, empf, inhalt = postfix[0]
    assert von == "a@firma.at" and sorted(empf) == ["geheim@extern.example", "kunde@extern.example"]
    assert b"geheim@extern.example" not in inhalt.split(b"\r\n\r\n", 1)[0]
    # Empfänger b: Posteingang, ungelesen; Absender: Gesendete, gelesen, MIT Bcc
    eingang = _lokal("b@firma.at", "inbox")
    assert len(eingang) == 1 and eingang[0]["gelesen"] == 0
    gesendet = _lokal("a@firma.at", "sentitems")
    assert len(gesendet) == 1 and gesendet[0]["gelesen"] == 1
    assert _mime(gesendet[0])["Bcc"] == "geheim@extern.example"
    assert _mime(eingang[0])["Bcc"] is None
    assert gesendet[0]["imid"] == eingang[0]["imid"] == erg["message_id"]


def test_ohne_direktversand_geht_nichts_raus_auch_nicht_intern(schatten, monkeypatch):
    import direktversand
    monkeypatch.setattr(direktversand, "aktiv", lambda: False)
    monkeypatch.setattr(ns, "_gesendet", {})
    with pytest.raises(ns.SendeFehler, match="Direktversand"):
        _senden("a@firma.at", "a@firma.at", "b@firma.at, kunde@extern.example", betreff="x")
    assert _lokal("b@firma.at", "inbox") == [] and _lokal("a@firma.at", "sentitems") == []
    # Rein intern braucht keinen Direktversand
    assert _senden("a@firma.at", "a@firma.at", "b@firma.at", betreff="x")["intern"] == 1


def test_webmail_an_onprem_braucht_keinen_direktversand(schatten, monkeypatch):
    """Nur an ein On-Prem-Postfach: über das Notfall-Ziel, ohne
    Direktversand. Ohne Ziel: klare Meldung statt „Direktversand fehlt“."""
    import direktversand
    import reinject
    roh = json.loads(ROH) | {"extern": [{"adresse": "vor.ort@firma.at", "aliase": ["vor.ort@firma.at"],
                                         "name": "Vor Ort", "art": "extern", "versteckt": False,
                                         "ziel": "vor.ort@firma.at"}]}
    notbetrieb_rechte.speichern(notbetrieb_rechte.parse(json.dumps(roh)))
    monkeypatch.setattr(direktversand, "aktiv", lambda: False)
    monkeypatch.setattr(ns, "_gesendet", {})
    weiter = []
    monkeypatch.setattr(reinject, "_relay_to_target", lambda zid, von, empf, inhalt, *a: weiter.append((zid, empf)))
    with pytest.raises(ns.SendeFehler, match="on-prem"):
        _senden("a@firma.at", "a@firma.at", "vor.ort@firma.at", betreff="x")
    assert weiter == [] and _lokal("a@firma.at", "sentitems") == []
    schatten["RELAY_TARGETS"] = {"onprem": {"host": "192.0.2.25", "port": 25}}
    schatten["NOTBETRIEB_ONPREM_ZIEL"] = "onprem"
    _senden("a@firma.at", "a@firma.at", "vor.ort@firma.at", betreff="x")
    assert weiter == [("onprem", ["vor.ort@firma.at"])]
    assert len(_lokal("a@firma.at", "sentitems")) == 1


def test_im_auftrag_setzt_sender(postfix):
    _senden("a@firma.at", "chef@firma.at", "kunde@extern.example", betreff="Termin")
    kopf = _email.message_from_bytes(postfix[0][2], policy=_policy.default)
    assert kopf["From"] == "chef@firma.at" and kopf["Sender"] == "a@firma.at"
    assert len(_lokal("chef@firma.at", "sentitems")) == 1


def test_nur_vollzugriff_darf_nicht_senden(postfix):
    with pytest.raises(ns.SendeFehler):
        _senden("a@firma.at", "team@firma.at", "kunde@extern.example", betreff="x")
    assert postfix == []


@pytest.mark.parametrize("an, betreff", [("keine-adresse", "x"), ("a@b", "x"), ("x@firma.at\r\nBcc: y@z.example", "x"),
                                         ("kunde@extern.example", "Hallo\r\nBcc: boese@x.example"), ("", "x")])
def test_ungueltiges_wird_abgewiesen(postfix, an, betreff):
    with pytest.raises(ns.SendeFehler):
        _senden("a@firma.at", "a@firma.at", an, betreff=betreff)
    assert postfix == []


def test_antwort_und_weiterleiten(postfix):
    v = ns.vorlage("a@firma.at", "a@firma.at", "g-html", "allen")
    assert v["betreff"] == "AW: Angebot für Sie" and v["an"] == "kunde@extern.example"
    # Das Original steht nicht mehr als „> “-Text im Feld, sondern kommt beim Senden als HTML dazu.
    assert v["cc"] == "team@firma.at" and v["text"] == ""
    assert v["zitat"]["html"] is True and {"feld": "Betreff", "wert": "Angebot für Sie"} in v["zitat"]["kopf"]
    _senden("a@firma.at", "a@firma.at", v["an"], v["cc"], betreff=v["betreff"], text="Danke!",
            bezug_id="g-html", art="antwort")
    antwort = _email.message_from_bytes(postfix[-1][2], policy=_policy.default)
    assert antwort["In-Reply-To"] == "<h1@extern.example>"
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="WG: x", bezug_id="g-html", art="weiterleiten")
    wg = _email.message_from_bytes(postfix[-1][2], policy=_policy.default)
    # Wie Outlook: Original im Text, seine Anhänge als Anhänge — keine .eml mehr.
    namen = [t.get_filename() for t in wg.iter_attachments()]
    assert "boese.html" in namen and not any((n or "").endswith(".eml") for n in namen), namen
    assert "Rabattcode XK42" in wg.get_body(preferencelist=("html",)).get_content()
    assert wg["In-Reply-To"] is None


# ── Antworten wie aus Outlook ───────────────────────────────────────────────

def _roh_kopf(inhalt: bytes) -> str:
    return inhalt.split(b"\r\n\r\n", 1)[0].decode()


def test_antwort_hat_html_zitat_mit_signatur_darueber_und_bildern(postfix):
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="AW: Angebot", text="Danke!\nBis bald",
            bezug_id="g-html", art="antwort")
    m = _email.message_from_bytes(postfix[-1][2], policy=_policy.default)
    html = m.get_body(preferencelist=("html",)).get_content()
    trenner = html.index("border-top:solid #E1E1E1 1.0pt")
    sig, eigen, original = html.index("SIG Anna Muster"), html.index("Danke!"), html.index("Rabattcode XK42")
    assert eigen < sig < trenner < original, (eigen, sig, trenner, original)
    assert "<div>Danke!</div><div>Bis bald</div>" in html and "pre-wrap" not in html
    kopf = html[trenner:original]
    assert "<b>Von:</b> Müller &lt;kunde@extern.example&gt;" in kopf and "<b>Betreff:</b> Angebot für Sie" in kopf
    assert "<b>Gesendet:</b> Freitag, 13. November 2026 10:00" in kopf     # 10:00 +0100 = Berliner Zeit
    assert "alert(1)" not in html                                            # Skript des Originals entfernt
    # cid-Bild des Originals als eigener Teil (related), nicht als data:-URI.
    assert 'src="cid:logo@x"' in html and "data:image" not in html
    bilder = [t for t in m.walk() if t.get("Content-ID") == "<logo@x>"]
    assert len(bilder) == 1 and bilder[0].get_content_type() == "image/png"
    text = m.get_body(preferencelist=("plain",)).get_content()
    assert text.index("Danke!") < text.index("SIG Anna Muster") < text.index("Von: Müller <kunde@extern.example>")
    assert "Hallo Welt Rabattcode XK42" in text


def test_antwort_auf_textmail_zitiert_zeilenweise(postfix):
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="AW", text="", bezug_id="g-text", art="antwort")
    html = _email.message_from_bytes(postfix[-1][2], policy=_policy.default).get_body(
        preferencelist=("html",)).get_content()
    assert "<div>Zeile eins</div><div>Zeile zwei</div>" in html
    assert "<div><br></div>" in html                                     # leerer eigener Text bleibt eine Zeile


def test_eigener_text_als_zeilen_mit_entitaeten_und_leerraum():
    html = ns._als_html("a < b & c\n\n  eingerückt\tTab\n" + "x" * 3000)
    assert "<div>a &lt; b &amp; c</div><div><br></div>" in html
    assert "<div> &nbsp;eingerückt &nbsp;&nbsp;&nbsp;Tab</div>" in html      # Leerraum bleibt sichtbar
    assert "x" * 3000 in html and "pre-wrap" not in html


LANGE_MID = "<AAAPR00MB0000010123456789ABCDEF0123@AAAPR00MB00000.eurprd00.prod.outlook.com>"


def test_lange_message_id_bleibt_unkodiert(postfix, schatten):
    _ablegen("g-lang-mid", TEXT_MAIL.replace(b"<t1@firma.at>", LANGE_MID.encode()))
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="AW", text="x", bezug_id="g-lang-mid",
            art="antwort")
    for roh in (postfix[-1][2], notbetrieb_schluessel.lesen(_lokal("a@firma.at", "sentitems")[-1]["datei"])):
        kopf = _roh_kopf(roh)
        assert f"In-Reply-To: {LANGE_MID}\r\n" in kopf, kopf
        assert f"References: {LANGE_MID}\r\n" in kopf
        assert "=?utf-8?q?=3C" not in kopf


def test_weiterleiten_verschluesselt_bleibt_eml(postfix, schatten):
    huelle = (b"From: kunde@extern.example\r\nTo: a@firma.at\r\nSubject: Geheim\r\nMessage-ID: <v1@extern.example>\r\n"
              b"MIME-Version: 1.0\r\nContent-Type: application/pkcs7-mime; smime-type=enveloped-data; "
              b"name=smime.p7m\r\nContent-Transfer-Encoding: base64\r\n\r\nMIAGCSqGSIb3DQEHA6CAMIA=\r\n")
    _ablegen("g-verschl", huelle)
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="WG", bezug_id="g-verschl", art="weiterleiten")
    wg = _email.message_from_bytes(postfix[-1][2], policy=_policy.default)
    assert [t.get_content_type() for t in wg.iter_attachments()] == ["message/rfc822"]


def test_alter_entwurf_mit_textzitat_bekommt_kein_zweites(postfix):
    alt = "Danke\n\n\nAm 13.11.2026 09:00 schrieb kunde@extern.example:\n> Hallo Welt"
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="AW", text=alt, bezug_id="g-html", art="antwort")
    html = _email.message_from_bytes(postfix[-1][2], policy=_policy.default).get_body(
        preferencelist=("html",)).get_content()
    assert "border-top:solid #E1E1E1" not in html and "&gt; Hallo Welt" in html


def test_antwort_aus_geteiltem_postfach_mit_eigenem_absender(postfix):
    """Bezug liegt in team@ (Vollzugriff), gesendet wird aus dem eigenen Postfach."""
    with pytest.raises(ns.SendeFehler, match="nicht gefunden"):
        _senden("a@firma.at", "a@firma.at", "b@firma.at", betreff="AW", bezug_id="g-team", art="antwort")
    _senden("a@firma.at", "a@firma.at", "b@firma.at", betreff="AW", bezug_id="g-team", art="antwort",
            bezug_postfach="team@firma.at")
    gesendet = _mime(_lokal("a@firma.at", "sentitems")[-1])
    assert "Zeile eins" in gesendet.get_body(preferencelist=("html",)).get_content()


def test_zitat_traegt_die_antwort_signatur_logik():
    """Steht die eigene Signatur im Zitat, erkennt der Handler die Kette
    (mail_processor.sender_already_in_thread) — wie bei einer Antwort aus Outlook."""
    import mail_processor
    zitat = {"von": [{"name": "", "adresse": "kunde@extern.example"}], "an": [{"name": "", "adresse": "a@firma.at"}],
             "cc": [], "datum": "2026-11-13T09:00:00+00:00", "betreff": "x", "bilder": [],
             "html_rumpf": "<html><body><p>Frage</p><p>Anna Muster Vertrieb<br>Musterweg 1 Musterstadt</p>"
                           "</body></html>"}
    msg = ns._bauen("a@firma.at", None, ["kunde@extern.example"], [], "AW: x", "Antwort", [], None, zitat)
    zeilen = [["Anna Muster Vertrieb", "Musterweg 1 Musterstadt"]]
    assert mail_processor.sender_already_in_thread(_email.message_from_bytes(msg.as_bytes()), {"a@firma.at"}, zeilen)
    ohne = ns._bauen("a@firma.at", None, ["kunde@extern.example"], [], "x", "Anna Muster Vertrieb\n"
                     "Musterweg 1 Musterstadt", [], None, None)
    assert not mail_processor.sender_already_in_thread(_email.message_from_bytes(ohne.as_bytes()), {"a@firma.at"},
                                                       zeilen)


def test_weiterleiten_nur_aus_lesbarem_postfach(postfix):
    with pytest.raises(ns.SendeFehler):
        _senden("a@firma.at", "a@firma.at", "kunde@extern.example", bezug_id="g-b", art="weiterleiten")


def test_drossel_je_person(postfix, monkeypatch):
    monkeypatch.setattr(ns, "JE_STUNDE", 2)
    _senden("a@firma.at", "a@firma.at", "b@firma.at", betreff="1")
    _senden("a@firma.at", "a@firma.at", "b@firma.at", betreff="2")
    with pytest.raises(ns.SendeFehler, match="Zu viele"):
        _senden("a@firma.at", "a@firma.at", "b@firma.at", betreff="3")


def test_dateiname_und_typ_werden_entschaerft(postfix):
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="Anhang",
              anhaenge=[("../../etc/passwd\r\nX: y", "text/html; evil=1\r\n", b"<b>x</b>")])
    m = _email.message_from_bytes(postfix[-1][2], policy=_policy.default)
    a = next(m.iter_attachments())
    assert "/" not in a.get_filename() and "\n" not in a.get_filename()
    assert a.get_content_type() == "application/octet-stream"


def test_gesendetes_wird_ins_gesendete_zurueckgespielt(postfix, monkeypatch):
    _senden("a@firma.at", "a@firma.at", "b@firma.at", betreff="zurück")
    import test_notbetrieb as t
    g = t.Graph()
    monkeypatch.setattr(notbetrieb.httpx, "Client", g.client)
    monkeypatch.setattr(notbetrieb.graph_client, "_acquire_token", lambda: "tok")
    erg = notbetrieb.zurueckspielen()
    ziele = sorted(a[1].split("/v1.0")[-1] for a in g.aufrufe if a[0] == "POST")
    assert "/users/a@firma.at/mailFolders/sentitems/messages" in ziele
    assert "/users/b@firma.at/mailFolders/inbox/messages" in ziele
    # 2 aus dem Senden plus die lokale Mail, die das Fixture ablegt.
    assert erg["fehler"] == 0 and erg["eingespielt"] == 3


def test_senden_endpunkt(client, postfix):
    _anmelden(client)
    d = client.get("/notfall/api/ich").json()
    assert {(a["postfach"], a["recht"]) for a in d["absender"]} == {("a@firma.at", "eigen"), ("chef@firma.at", "auftrag")}
    r = client.post("/notfall/api/senden", json={"postfach": "team@firma.at", "an": "kunde@extern.example", "betreff": "x"})
    assert r.status_code == 400
    r = client.post("/notfall/api/senden", json={"postfach": "a@firma.at", "an": "kunde@extern.example", "betreff": "x",
                                                 "anhaenge": [{"name": "a.txt", "typ": "text/plain", "daten": "aGFsbG8="}]})
    assert r.status_code == 200 and r.json()["extern"] == 1
    r = client.post("/notfall/api/senden", json={"postfach": "a@firma.at", "an": "kunde@extern.example",
                                                 "anhaenge": [{"name": "a", "daten": "kein base64!"}]})
    assert r.status_code == 400


# ── Signatur: derselbe Handler wie im Normalbetrieb ─────────────────────────

def _teile(inhalt):
    m = _email.message_from_bytes(inhalt, policy=_policy.default)
    return (m.get_body(preferencelist=("plain",)).get_content(),
            m.get_body(preferencelist=("html",)).get_content())


def test_senden_traegt_gateway_signatur_in_text_und_html(postfix):
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example, b@firma.at", betreff="Sig", text="Hallo <Welt>")
    (von, empf, inhalt), = postfix
    text, html = _teile(inhalt)
    assert "SIG Anna Muster" in text and "SIG Anna Muster" in html
    assert "Hallo &lt;Welt&gt;" in html                # Text wird maskiert, nicht als HTML gelesen
    intern, = _lokal("b@firma.at", "inbox")
    assert "SIG Anna Muster" in _teile(notbetrieb_schluessel.lesen(intern["datei"]))[1]
    # Gesendet-Kopie = was hinausging, plus Bcc.
    gesendet, = _lokal("a@firma.at", "sentitems")
    assert "SIG Anna Muster" in _teile(notbetrieb_schluessel.lesen(gesendet["datei"]))[0]


def test_senden_ohne_freigabe_bleibt_ohne_signatur(postfix, schatten):
    """Wie im Normalbetrieb: nicht in MAILBOX_CONFIG → unverändert durchgereicht."""
    schatten["MAILBOX_CONFIG"] = {"b@firma.at": {"sig": True}}
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="ohne", text="Hallo")
    assert "SIG" not in _teile(postfix[-1][2])[0]


def test_senden_verschluesselung_ohne_zertifikat_meldet_und_sendet_nichts(postfix, schatten):
    """Der Handler weist ab und schreibt eine Rückmeldung — im Notbetrieb geht
    sie an die Umleitung und erscheint als Fehlermeldung, nicht per Graph."""
    import smime_store
    schatten["MAILBOX_CONFIG"] = {"a@firma.at": {"sig": True, "smime": True}}
    _monkey = pytest.MonkeyPatch()
    _monkey.setattr(smime_store, "get_recipient_cert_path", lambda r: None)
    try:
        with pytest.raises(ns.SendeFehler, match="liegt kein S/MIME-Zertifikat vor"):
            _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="geheim #enc", text="x")
    finally:
        _monkey.undo()
    assert postfix == [] and _lokal("a@firma.at", "sentitems") == []


def test_senden_bessert_keine_gesendeten_elemente_in_exchange_nach(postfix, schatten, monkeypatch):
    """SENT_ITEMS_UPDATE greift im Normalbetrieb per Graph ins Postfach — im
    Notbetrieb führt die Kopie die Gesendet-Fassung."""
    import handler
    schatten["SENT_ITEMS_UPDATE"] = True
    aufrufe = []

    async def _merken(*a, **k):
        aufrufe.append(a)
    monkeypatch.setattr(handler, "_cleanup_sent_item", _merken)
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="x", text="x")
    assert postfix and aufrufe == []


def test_handler_weist_einlieferung_ohne_adresse_ab(postfix):
    """Die Zugangsprüfungen fragen alle `if peer_ip` — ohne Adresse liefen sie
    leer. Nur der gekennzeichnete Aufruf aus dem Webmail darf ohne."""
    import handler

    class _Ohne:
        peer = None
        ssl = None
    antwort = asyncio.run(handler.SignatureHandler().handle_DATA(
        None, _Ohne(), ns._Umschlag("a@firma.at", ["kunde@extern.example"], b"Subject: x\r\n\r\nx\r\n")))
    assert antwort.startswith("554") and postfix == []


def test_im_auftrag_signiert_mit_der_person_als_bearbeiter(postfix, schatten, monkeypatch):
    """Wie bei Exchange: Umschlag = Person, From = Postfach, Sender = Person.
    Nur so kennt der Handler die Person ({{ bearbeiter.* }}) — mit dem
    Postfach als Umschlag stand dort das Postfach selbst."""
    import signature_engine
    schatten["MAILBOX_CONFIG"] = {"chef@firma.at": {"sig": True}}
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, extra=None, **kw: (
        f"<p>SIG {u.mail} BEARB {(extra or {}).get('bearbeiter').mail}</p>",
        f"SIG {u.mail} BEARB {(extra or {}).get('bearbeiter').mail}"))
    _senden("a@firma.at", "chef@firma.at", "kunde@extern.example", betreff="Termin", text="x")
    von, _empf, inhalt = postfix[-1]
    assert von == "a@firma.at"
    assert "SIG chef@firma.at BEARB a@firma.at" in _teile(inhalt)[1]


def test_senden_als_signiert_mit_der_person_aus_dem_webmail(postfix, schatten, monkeypatch):
    """„Senden als“: Exchange setzt keinen Sender-Kopf, der Handler kennt die
    Person nicht — in Outlook füllt sie das Add-in. Das Webmail kennt sie und
    gibt sie mit (notbetrieb.webmail_bearbeiter)."""
    import notbetrieb as _nb
    import signature_engine
    schatten["MAILBOX_CONFIG"] = {"chef@firma.at": {"sig": True}}
    echt = ns.senderecht
    monkeypatch.setattr(ns, "senderecht", lambda b, pf: "als" if pf == "chef@firma.at" else echt(b, pf))
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, extra=None, **kw: (
        f"<p>SIG {u.mail} BEARB {(extra or {}).get('bearbeiter').mail}</p>",
        f"SIG {u.mail} BEARB {(extra or {}).get('bearbeiter').mail}"))
    _senden("a@firma.at", "chef@firma.at", "kunde@extern.example", betreff="Termin", text="x")
    von, _empf, inhalt = postfix[-1]
    kopf = _email.message_from_bytes(inhalt, policy=_policy.default)
    assert von == "chef@firma.at" and kopf["Sender"] is None          # wie „Senden als“ bei Exchange
    assert "SIG chef@firma.at BEARB a@firma.at" in _teile(inhalt)[1]
    assert _nb.webmail_bearbeiter.get() == ""                           # nach dem Aufruf zurückgesetzt


def test_bearbeiter_aus_dem_webmail_gilt_nur_im_prozess(postfix, schatten, monkeypatch):
    """Eine Verbindung von außen (Sitzung ohne notbetrieb_intern) bekommt den
    Bearbeiter nie aus der Markierung — auch wenn sie zufällig gesetzt wäre."""
    import handler
    import notbetrieb as _nb
    import reinject
    import signature_engine
    schatten["MAILBOX_CONFIG"] = {"chef@firma.at": {"sig": True}}
    gesehen = []
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, extra=None, **kw: (
        gesehen.append((extra or {}).get("bearbeiter").mail) or "<p>S</p>", "S"))

    import smtp_acl
    monkeypatch.setattr(smtp_acl, "is_allowed", lambda ip: True)     # Verbindung von Exchange

    class _Aussen(ns._Sitzung):
        notbetrieb_intern = False
        peer = ("192.0.2.9", 25)
    marke = _nb.webmail_bearbeiter.set("a@firma.at")
    try:
        with reinject.umleiten(lambda *a: None):
            asyncio.run(handler.SignatureHandler().handle_DATA(None, _Aussen(), ns._Umschlag(
                "chef@firma.at", ["kunde@extern.example"],
                b"From: chef@firma.at\r\nTo: kunde@extern.example\r\nSubject: x\r\nMessage-ID: <m@firma.at>\r\n"
                b"Content-Type: text/html\r\n\r\n<p>x</p>\r\n")))
    finally:
        _nb.webmail_bearbeiter.reset(marke)
    assert gesehen and "a@firma.at" not in gesehen                   # signiert — ohne die Markierung


# ── Signatur-Vorschau: Probelauf durch denselben Handler ────────────────────

def _vorschau(*a, **k):
    return asyncio.run(ns.vorschau(*a, **k))


def test_vorschau_zeigt_was_angehaengt_wird(postfix):
    v = _vorschau("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="AW: Angebot",
                  bezug_id="g-html", art="antwort")
    assert v["zustand"] == "angehaengt" and not v["ohne_empfaenger"]
    html = v["html"]
    assert "SIG Anna Muster" in html and ns.VORSCHAU_TEXT in html
    # Das Original ersetzt ein Hinweis; die Signatur steht davor.
    assert "Rabattcode XK42" not in html and html.index("SIG Anna Muster") < html.index("[Ursprüngliche Nachricht]")
    # Nichts ging hinaus, nichts liegt unter „Gesendet“.
    assert postfix == [] and _lokal("a@firma.at", "sentitems") == []


def test_vorschau_ohne_empfaenger_rechnet_wie_extern(postfix):
    v = _vorschau("a@firma.at", "a@firma.at")
    assert v["zustand"] == "angehaengt" and v["ohne_empfaenger"] and "SIG Anna Muster" in v["html"]


def test_vorschau_ohne_freigabe_haengt_nichts_an(postfix, schatten):
    schatten["MAILBOX_CONFIG"] = {"b@firma.at": {"sig": True}}
    assert _vorschau("a@firma.at", "a@firma.at", "kunde@extern.example")["zustand"] == "nichts"


def test_vorschau_verschluesselung_ohne_zertifikat_sagt_warum(postfix, schatten, monkeypatch):
    import smime_store
    schatten["MAILBOX_CONFIG"] = {"a@firma.at": {"sig": True, "smime": True}}
    monkeypatch.setattr(smime_store, "get_recipient_cert_path", lambda r: None)
    v = _vorschau("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="geheim #enc")
    assert v["zustand"] == "nicht_gesendet" and "liegt kein S/MIME-Zertifikat vor" in v["meldung"]
    assert "Gesendete Elemente" not in v["meldung"], "im Notfall-Webmail wurde nichts abgeschickt"
    assert postfix == []


def test_vorschau_haelt_nichts_fest(postfix, monkeypatch):
    """Mailprotokoll, Zähler und „von dir signiert“ an ihrem Ausgang
    beobachtet — mit den ECHTEN Funktionen (die Fixture ersetzt sie sonst).
    Gegenprobe: Der echte Versand hinterlässt dieselben Spuren."""
    import mail_audit
    import sig_thread
    import stats
    spur = []

    class _Aus:
        def __init__(self, wer):
            self.wer = wer

        def __call__(self, *a, **k):
            spur.append(self.wer)
            raise RuntimeError("Spur")
    monkeypatch.setattr(mail_audit, "log_event", _ECHT_LOG_EVENT)
    monkeypatch.setattr(sig_thread, "merken", _ECHT_MERKEN)
    monkeypatch.setattr(mail_audit, "_initialised", True)
    monkeypatch.setattr(mail_audit, "_conn", _Aus("protokoll"))
    monkeypatch.setattr(sig_thread, "_conn", _Aus("signiert"))
    monkeypatch.setattr(stats, "_persist_total", lambda: spur.append("zaehler"))
    monkeypatch.setattr(stats, "_increment_daily", lambda k: None)
    v = _vorschau("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="x")
    assert v["zustand"] == "angehaengt" and spur == []
    _senden("a@firma.at", "a@firma.at", "kunde@extern.example", betreff="x", text="x")
    assert {"protokoll", "signiert", "zaehler"} <= set(spur), spur


def test_vorschau_und_gelesen_endpunkte(client, postfix):
    _anmelden(client)
    d = client.post("/notfall/api/vorschau", json={"postfach": "a@firma.at", "an": "kunde@extern.example"}).json()
    assert d["ok"] and d["zustand"] == "angehaengt" and "html" not in d
    r = client.get(d["url"])
    assert r.status_code == 200 and "SIG Anna Muster" in r.text
    assert r.text.count('<base target="_blank">') == 1      # Links der Vorschau im neuen Tab
    assert "sandbox" in r.headers["content-security-policy"] and "img-src data:" in r.headers["content-security-policy"]
    assert client.get("/notfall/vorschau", params={"k": "erfunden"}).status_code == 404
    assert client.post("/notfall/api/vorschau", json={"postfach": "team@firma.at"}).status_code == 400
    # Gelesen/ungelesen in der Kopie
    for gelesen in (True, False):
        r = client.post("/notfall/api/gelesen", json={"postfach": "a@firma.at", "id": "g-text", "gelesen": gelesen})
        assert r.status_code == 200
        m = {x["graph_id"]: x for x in notbetrieb_lesen.liste("a@firma.at", "ord-in")["mails"]}
        assert m["g-text"]["gelesen"] == (1 if gelesen else 0)
    assert client.post("/notfall/api/gelesen", json={"postfach": "a@firma.at", "id": "gibtsnicht",
                                                     "gelesen": True}).status_code == 404
    assert client.post("/notfall/api/gelesen", json={"postfach": "b@firma.at", "id": "g-b",
                                                     "gelesen": True}).status_code == 403


# ── Kalender, Kontakte, Adresshilfe ─────────────────────────────────────────

import notbetrieb_pim as pim  # noqa: E402

pytestmark = pytest.mark.usefixtures("gateway_signiert")


class _Antwort:
    def __init__(self, status, daten):
        self.status_code, self._d = status, daten

    def json(self):
        return self._d


class _Graph:
    def __init__(self, seiten):
        self.seiten, self.aufrufe = seiten, []

    def get(self, url, params=None, headers=None):
        self.aufrufe.append((url, params, headers))
        for k, v in self.seiten.items():
            if k in url:
                return v if isinstance(v, _Antwort) else _Antwort(200, v)
        return _Antwort(200, {"value": []})


TERMIN = {"id": "t1", "subject": "Planung", "start": {"dateTime": "2026-11-16T09:00:00.0000000"},
          "end": {"dateTime": "2026-11-16T10:00:00.0000000"}, "isAllDay": False,
          "location": {"displayName": "Raum 3"}, "organizer": {"emailAddress": {"name": "B", "address": "b@firma.at"}},
          "attendees": [{"emailAddress": {"name": "A", "address": "a@firma.at"}, "status": {"response": "accepted"}}],
          "body": {"content": "Agenda"}, "sensitivity": "normal"}


def test_kalender_wird_ersetzt_und_privates_nur_fuer_den_inhaber(schatten):
    privat = {**TERMIN, "id": "t2", "subject": "Arzt", "sensitivity": "private"}
    g = _Graph({"/calendarView": {"value": [TERMIN, privat]}})
    assert pim.kalender_abgleichen(g, "tok", "team@firma.at", 3, 3) == 2
    url, params, kopf = g.aufrufe[0]
    assert "UTC" in kopf["Prefer"] and params["startDateTime"] < params["endDateTime"]
    alle = pim.termine("team@firma.at", "2026-11-16T00:00:00Z", "2026-11-17T00:00:00Z", eigen=True)
    assert [t["betreff"] for t in alle] == ["Planung", "Arzt"] and alle[0]["teilnehmer"][0]["antwort"] == "accepted"
    fremd = pim.termine("team@firma.at", "2026-11-16T00:00:00Z", "2026-11-17T00:00:00Z", eigen=False)
    assert fremd[1]["betreff"] == "Privater Termin" and fremd[1]["text"] == "" and fremd[1]["teilnehmer"] == []
    # Kennzeichen „privat“ nur beim Inhaber; beim Geschwärzten trägt es der Betreff.
    assert alle[1]["privat"] and not alle[1].get("geschwaerzt") and fremd[1]["geschwaerzt"] is True
    # Erneuter Abgleich ersetzt (abgesagter Termin verschwindet).
    pim.kalender_abgleichen(_Graph({"/calendarView": {"value": [TERMIN]}}), "tok", "team@firma.at", 3, 3)
    assert len(pim.termine("team@firma.at", "2026-11-16T00:00:00Z", "2026-11-17T00:00:00Z", True)) == 1


def test_kalender_folgt_dem_hauptschalter(schatten):
    schatten["OOO_CALENDAR_READ"] = False
    g = _Graph({"/calendarView": {"value": [TERMIN]}})
    assert pim.kalender_abgleichen(g, "tok", "a@firma.at", 3, 3) == 0 and g.aufrufe == []


def test_kontakte_ohne_recht_vermerkt_und_takt(schatten):
    g = _Graph({"/contacts": _Antwort(403, {})})
    assert pim.kontakte_abgleichen(g, "tok", "a@firma.at", jetzt=1000.0) == 0 and pim.kontakte_recht_fehlt()
    g = _Graph({"/contacts": {"value": [{"id": "k1", "displayName": "Erika Muster",
                                          "emailAddresses": [{"address": "erika@kunde.example"}], "mobilePhone": "0170"}]}})
    assert pim.kontakte_abgleichen(g, "tok", "a@firma.at", jetzt=2000.0) == 1 and not pim.kontakte_recht_fehlt()
    assert pim.kontakte_abgleichen(g, "tok", "a@firma.at", jetzt=2000.0 + 3600) is None      # nicht fällig
    assert pim.kontakte("a@firma.at")[0]["telefon"] == ["0170"]


class _Antwort403(_Antwort):
    def __init__(self, text):
        super().__init__(403, {})
        self.text = text


_ZUSTIMMUNG_FEHLT = '{"error":{"code":"ErrorAccessDenied","message":"Access is denied. Check credentials and try again."}}'
_RICHTLINIE = ('{"error":{"code":"ErrorAccessDenied","message":"Access to OData is disabled: [RAOP] : Blocked by tenant '
               'configured AppOnly AccessPolicy settings."}}')


def test_kalender_403_nennt_das_recht_und_wo_man_es_nachholt(schatten):
    """Protokoll „Kalender/Kontakte … fehlgeschlagen: …“ nennt bei 403 Calendars.Read und den Weg in der Oberfläche."""
    g = _Graph({"/calendarView": _Antwort403(_ZUSTIMMUNG_FEHLT)})
    with pytest.raises(PermissionError) as exc:
        pim.kalender_abgleichen(g, "tok", "a@firma.at", 3, 3)
    text = str(exc.value)                              # so steht es in notbetrieb.abgleichen im Protokoll
    assert text.startswith("403") and "Calendars.Read" in text and pim.NACHHOLEN in text, text
    # Sperrt statt dessen die Zugriffsrichtlinie, fehlt kein Recht — und das steht da, nicht „Calendars.Read“.
    g = _Graph({"/calendarView": _Antwort403(_RICHTLINIE)})
    with pytest.raises(PermissionError) as exc:
        pim.kalender_abgleichen(g, "tok", "a@firma.at", 3, 3)
    assert "Zugriffsrichtlinie" in str(exc.value) and "Calendars.Read" not in str(exc.value)


def test_andere_fehler_bleiben_wie_sie_sind(schatten):
    g = _Graph({"/calendarView": _Antwort(500, {})})
    with pytest.raises(RuntimeError) as exc:
        pim.kalender_abgleichen(g, "tok", "a@firma.at", 3, 3)
    assert str(exc.value) == "HTTP 500"


def test_kontakte_403_nennt_das_recht_und_wo_man_es_nachholt(schatten, caplog):
    import logging
    g = _Graph({"/contacts": _Antwort403(_ZUSTIMMUNG_FEHLT)})
    with caplog.at_level(logging.WARNING):
        assert pim.kontakte_abgleichen(g, "tok", "a@firma.at", jetzt=1000.0) == 0
    zeile = next(r.getMessage() for r in caplog.records if "Kontakte von a@firma.at" in r.getMessage())
    assert "Contacts.Read" in zeile and pim.NACHHOLEN in zeile, zeile


def test_der_genannte_weg_steht_so_in_der_oberflaeche():
    """„Nachholen: …“ muss auf einen echten Ort zeigen: Schritt „Modus & Funktionen“ der Einrichtung mit dem
    Berechtigungsbaustein, der Calendars.Read und Contacts.Read prüft und den Knopf trägt."""
    import re
    from pathlib import Path
    import setup_schritte
    titel = {k: t for k, _, t in setup_schritte.SCHRITTE}
    vorlagen = Path(__file__).resolve().parents[1] / "app" / "webui" / "templates"
    setup = (vorlagen / "setup.html").read_text(encoding="utf-8")
    assert f"Schritt {titel['step-mode']} →" in pim.NACHHOLEN
    start = setup.index('id="step-mode-inhalt"')
    ende = setup.index('class="wizard-step', start)
    m = re.search(r'berechtigungen\("nb-wizard", "([^"]+)"\)', setup[start:ende])
    assert m and {"Calendars.Read", "Contacts.Read"} <= set(m.group(1).split(","))
    assert "„Fehlende Berechtigungen erteilen“" in pim.NACHHOLEN
    assert ">Fehlende Berechtigungen erteilen<" in (vorlagen / "_berechtigungen.html").read_text(encoding="utf-8")
    assert 'href="/setup"' in (vorlagen / "_nav_einstellungen.html").read_text(encoding="utf-8")


def test_adresshilfe_kontakte_zuerst_dann_adressliste(schatten):
    g = _Graph({"/contacts": {"value": [{"id": "k1", "displayName": "Bernd Kunde",
                                          "emailAddresses": [{"address": "bernd@kunde.example"}]}]}})
    pim.kontakte_abgleichen(g, "tok", "a@firma.at", jetzt=1.0)
    with notbetrieb._conn() as conn:
        conn.execute("INSERT INTO profile (adresse, daten) VALUES (?,?)",
                     ("b@firma.at", json.dumps({"displayName": "Bernd Kollege", "mail": "b@firma.at"})))
    treffer = pim.adressen_suchen("a@firma.at", "bern")
    assert [(t["adresse"], t["quelle"]) for t in treffer] == [("bernd@kunde.example", "kontakt"), ("b@firma.at", "gal")]
    assert pim.adressen_suchen("a@firma.at", "b") == []                      # zu kurz
    # Wortanfang, nicht mitten im Wort (wie Outlook): „er“ findet Erika, nicht Wilber.
    with notbetrieb._conn() as conn:
        conn.executemany("INSERT INTO profile (adresse, daten) VALUES (?,?)",
                         [(m, json.dumps({"displayName": n, "mail": m})) for n, m in
                          (("Erika Muster", "erika.muster@firma.at"), ("Wilber Foster", "w.foster@firma.at"))])
    assert [t["adresse"] for t in pim.adressen_suchen("a@firma.at", "er")] == ["erika.muster@firma.at"]
    assert [t["adresse"] for t in pim.adressen_suchen("a@firma.at", "fos")] == ["w.foster@firma.at"]   # zweites Wort
    # Kontakte eines ANDEREN Postfachs erscheinen nicht.
    assert all(t["quelle"] != "kontakt" for t in pim.adressen_suchen("b@firma.at", "bern"))


def test_kalender_endpunkt_nur_fuer_erlaubte_postfaecher(client, schatten):
    _anmelden(client)
    pim.kalender_abgleichen(_Graph({"/calendarView": {"value": [TERMIN]}}), "tok", "b@firma.at", 3, 3)
    r = client.get("/notfall/api/kalender", params={"postfach": "b@firma.at", "von": "2026-11-01T00:00:00Z",
                                                    "bis": "2026-12-01T00:00:00Z"})
    assert r.status_code == 403
    r = client.get("/notfall/api/adressen", params={"q": "fi"})
    assert r.status_code == 200 and r.json()["ok"] is True


# ── Vor dem Notfall: anmelden ja, Inhalte nur für die Probegruppe ───────────

def test_vor_dem_notfall_jede_inhaltsroute_gesperrt(client, schatten):
    """Struktur: JEDE Route des Webmails außer Hülle, Anmelden, Abmelden und
    „ich“ hängt an _leser — eine neue Route, die das vergisst, fällt hier auf."""
    from webui.routen import notfall
    schatten["NOTBETRIEB_PROBEGRUPPE"] = []
    _anmelden(client)
    d = client.get("/notfall/api/ich").json()
    assert d["ok"] and d["bereit_modus"] is True and d["zugriff"] == []
    frei = {"/notfall", "/notfall/anmelden", "/notfall/abmelden", "/notfall/api/ich", "/notfall/app.webmanifest",
            # Zweiter Faktor: Anmeldeschritt und Einrichten — vor jeder Sitzung, eigene Wachen
            # (Vorgang bzw. Entra-Bescheinigung), geprüft in test_notbetrieb_faktor.py.
            "/notfall/anmelden/faktor", "/notfall/einrichten", "/notfall/api/faktor",
            "/notfall/api/faktor/beginnen", "/notfall/api/faktor/bestaetigen", "/notfall/api/faktor/codes",
            # Passkeys: dieselben Wachen, geprüft in test_notbetrieb_passkey.py.
            "/notfall/anmelden/passkey/optionen", "/notfall/anmelden/passkey",
            "/notfall/api/faktor/passkey/beginnen", "/notfall/api/faktor/passkey/bestaetigen",
            "/notfall/api/faktor/passkey/entfernen"}
    parameter = {"postfach": "a@firma.at", "id": "g-text", "art": "antwort", "von": "2026-01-01T00:00:00Z",
                 "bis": "2026-12-31T00:00:00Z", "nr": 0, "q": "ab", "ordner": "ord-in"}
    geprueft = 0
    for r in notfall.router.routes:
        if r.path in frei:
            continue
        for m in r.methods:
            antwort = (client.get(r.path, params=parameter) if m == "GET"
                       else client.request(m, r.path, json={"postfach": "a@firma.at", "an": "b@firma.at"}))
            assert antwort.status_code == 403, (m, r.path, antwort.status_code)
            geprueft += 1
    assert geprueft >= 10
    # Ausgerufen → alles wieder offen; Probegruppe ebenso.
    schatten["NOTBETRIEB_AUSGERUFEN"] = True
    assert client.get("/notfall/api/ordner", params={"postfach": "a@firma.at"}).status_code == 200
    schatten["NOTBETRIEB_AUSGERUFEN"] = False
    schatten["NOTBETRIEB_PROBEGRUPPE"] = ["A@Firma.at"]
    assert client.get("/notfall/api/ordner", params={"postfach": "a@firma.at"}).status_code == 200
    assert client.get("/notfall/api/ich").json()["bereit_modus"] is False


def test_lesen_alle_heisst_nicht_senden(client, postfix, schatten):
    """Schalter „für alle lesbar“: Inhalte für jeden, Senden weiter nur für die
    Probegruppe (es liefe am Exchange vorbei)."""
    import notbetrieb
    schatten["NOTBETRIEB_PROBEGRUPPE"] = []
    schatten["NOTBETRIEB_LESEN_ALLE"] = True
    schatten[notbetrieb._LAST_KEY] = {"ts": "2026-11-15T10:00:00+00:00"}
    _anmelden(client)
    d = client.get("/notfall/api/ich").json()
    assert d["bereit_modus"] is False and d["senden"] is False and d["absender"] == []
    assert d["vorschau"]["stand"] == "2026-11-15T10:00:00+00:00" and "a@firma.at" in d["vorschau"]["tage"]
    assert client.get("/notfall/api/ordner", params={"postfach": "a@firma.at"}).status_code == 200
    r = client.post("/notfall/api/senden", json={"postfach": "a@firma.at", "an": "kunde@extern.example", "betreff": "x"})
    assert r.status_code == 403 and postfix == []
    # Probegruppe darf senden; im ausgerufenen Notfall alle, ohne Vorschau-Hinweis.
    schatten["NOTBETRIEB_PROBEGRUPPE"] = ["a@firma.at"]
    assert client.get("/notfall/api/ich").json()["senden"] is True
    schatten["NOTBETRIEB_PROBEGRUPPE"] = []
    schatten["NOTBETRIEB_AUSGERUFEN"] = True
    d = client.get("/notfall/api/ich").json()
    assert d["senden"] is True and d["vorschau"] is None
    r = client.post("/notfall/api/senden", json={"postfach": "a@firma.at", "an": "kunde@extern.example", "betreff": "x"})
    assert r.status_code == 200


# ── Dauerbetrieb: Senden im Normalbetrieb über Exchange ─────────────────────

@pytest.fixture
def exchange(postfix, schatten, monkeypatch):
    """Normalbetrieb, beide Schalter an, a@ NICHT in der Probegruppe; der
    Weg nach Exchange (reinject._senden) wird mitgeschrieben."""
    import reinject
    schatten["NOTBETRIEB_PROBEGRUPPE"] = []
    schatten["NOTBETRIEB_LESEN_ALLE"] = True
    schatten["NOTBETRIEB_SENDEN_ALLE"] = True
    weg = {"rueckgabe": None, "aufrufe": [], "bald": 0}
    monkeypatch.setattr(reinject, "_senden", lambda von, empf, inhalt, *a, **k: (
        weg["aufrufe"].append((von, list(empf), inhalt)), weg["rueckgabe"])[1])
    monkeypatch.setattr(notbetrieb, "rueckspielen_bald", lambda: weg.__setitem__("bald", weg["bald"] + 1))
    return weg


def test_sendeweg_eine_stelle(schatten):
    schatten["NOTBETRIEB_PROBEGRUPPE"] = []
    assert notbetrieb.sendeweg("a@firma.at") is None
    schatten["NOTBETRIEB_SENDEN_ALLE"] = True
    assert notbetrieb.sendeweg("a@firma.at") is None                # ohne „für alle lesbar“ nicht
    schatten["NOTBETRIEB_LESEN_ALLE"] = True
    assert notbetrieb.sendeweg("a@firma.at") == notbetrieb.WEG_EXCHANGE
    schatten["NOTBETRIEB_PROBEGRUPPE"] = ["a@firma.at"]               # Probealarm: Notfallweg
    assert notbetrieb.sendeweg("a@firma.at") == notbetrieb.WEG_NOTFALL
    schatten["NOTBETRIEB_PROBEGRUPPE"] = []
    schatten["NOTBETRIEB_AUSGERUFEN"] = True
    assert notbetrieb.sendeweg("a@firma.at") == notbetrieb.WEG_NOTFALL


def test_normalbetrieb_sendet_ueber_exchange(client, exchange):
    _anmelden(client)
    assert client.get("/notfall/api/ich").json()["sendeweg"] == "exchange"
    r = client.post("/notfall/api/senden", json={"postfach": "a@firma.at", "an": "kunde@extern.example, b@firma.at",
                                                 "bcc": "c@firma.at", "betreff": "Dauer", "text": "Hallo"})
    assert r.status_code == 200 and r.json()["ueber"] == "exchange"
    (von, empf, inhalt), = exchange["aufrufe"]
    assert set(empf) == {"kunde@extern.example", "b@firma.at", "c@firma.at"}
    assert "SIG Anna Muster" in _teile(inhalt)[0]                  # durch den Handler
    assert _lokal("b@firma.at", "inbox") == []                      # interne Post bringt Exchange
    gesendet, = _lokal("a@firma.at", "sentitems")
    assert gesendet["zurueck"] is None and exchange["bald"] == 1   # Kopie geht per Rückspielen
    assert "c@firma.at" in str(_mime(gesendet)["Bcc"])


def test_exchange_legt_kopie_selbst_an(client, exchange):
    """Graph sendMail mit MIME legt die Gesendet-Kopie selbst an
    (reinject.WEG_GRAPH_MIT_KOPIE) — dann nicht noch einmal einspielen."""
    import reinject
    exchange["rueckgabe"] = reinject.WEG_GRAPH_MIT_KOPIE
    _anmelden(client)
    assert client.post("/notfall/api/senden", json={"postfach": "a@firma.at", "an": "kunde@extern.example",
                                                    "betreff": "x"}).status_code == 200
    gesendet, = _lokal("a@firma.at", "sentitems")
    assert str(gesendet["zurueck"]).startswith("exchange_kopie") and exchange["bald"] == 0


def test_rueckspielen_wartet_auf_junge_post(schatten, monkeypatch):
    import graph_client
    monkeypatch.setattr(graph_client, "_acquire_token", lambda: (_ for _ in ()).throw(AssertionError("zu früh")))
    notbetrieb.lokal_ablegen("a@firma.at", "sentitems", TEXT_MAIL, gelesen=True)
    assert notbetrieb.zurueckspielen(min_alter_s=notbetrieb.RUECKSPIEL_WARTEN_S)["eingespielt"] == 0
    monkeypatch.setattr(graph_client, "_acquire_token", lambda: None)
    with notbetrieb._conn() as conn:
        offen = conn.execute("SELECT COUNT(*) FROM mails WHERE herkunft='lokal' AND zurueck IS NULL").fetchone()[0]
    assert offen >= 1 and notbetrieb.zurueckspielen()["offen"] == offen   # ohne Wartezeit alle


def test_abgleich_spielt_zurueck_ausser_im_notfall(schatten, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(notbetrieb, "zurueckspielen", lambda **k: aufrufe.append(k) or {})
    monkeypatch.setattr(notbetrieb, "_postfaecher", lambda: [])
    notbetrieb.abgleich_alle()
    assert aufrufe == [{"min_alter_s": notbetrieb.RUECKSPIEL_WARTEN_S}]
    schatten["NOTBETRIEB_AUSGERUFEN"] = True
    notbetrieb.abgleich_alle()
    assert len(aufrufe) == 1


def test_loeschen_und_verschieben(client, schatten, monkeypatch):
    """Nur wer im Webmail arbeitet; Ziel muss ein Ordner des Postfachs sein;
    Löschen = „Gelöschte Elemente“, auch wenn die Kopie den Ordner nicht führt."""
    import notbetrieb_aenderungen
    monkeypatch.setattr(notbetrieb_aenderungen, "bald", lambda: None)
    _anmelden(client)
    r = client.post("/notfall/api/verschieben", json={"postfach": "a@firma.at", "id": "g-text", "ziel": "gibtsnicht"})
    assert r.status_code == 400
    r = client.post("/notfall/api/verschieben", json={"postfach": "a@firma.at", "id": "g-text", "ziel": "deleteditems"})
    assert r.status_code == 200
    with notbetrieb._conn() as conn:
        assert conn.execute("SELECT ordner FROM mails WHERE graph_id='g-text'").fetchone()[0] == "deleteditems"
    assert client.post("/notfall/api/verschieben", json={"postfach": "a@firma.at", "id": "fehlt",
                                                         "ziel": "deleteditems"}).status_code == 404
    assert client.post("/notfall/api/verschieben", json={"postfach": "team@firma.at", "id": "g-text",
                                                         "ziel": "deleteditems"}).status_code == 404  # fremde Kennung
    # Reine Vorschau: kein Verschieben.
    schatten["NOTBETRIEB_PROBEGRUPPE"] = []
    schatten["NOTBETRIEB_LESEN_ALLE"] = True
    assert client.post("/notfall/api/verschieben", json={"postfach": "a@firma.at", "id": "g-text",
                                                         "ziel": "ord-in"}).status_code == 403


def test_entwuerfe_sichern_oeffnen_senden(client, postfix, schatten):
    """Entwurf je angemeldeter Person; Senden mit Entwurf räumt ihn weg;
    ohne Senderecht gibt es keine Entwürfe (sie wären nicht absendbar)."""
    import notbetrieb_entwuerfe as ne
    _anmelden(client)
    r = client.post("/notfall/api/entwurf", json={"postfach": "a@firma.at", "an": "kunde@extern.example",
                                                 "betreff": "Angebot", "text": "Hallo", "unbekannt": "x"})
    assert r.status_code == 200
    eid = r.json()["id"]
    r = client.post("/notfall/api/entwurf", json={"id": eid, "postfach": "a@firma.at", "an": "kunde@extern.example",
                                                 "betreff": "Angebot 2", "text": "Hallo Welt"})
    assert r.json()["id"] == eid                                    # überschrieben, nicht neu
    liste = client.get("/notfall/api/entwuerfe").json()["entwuerfe"]
    assert [(e["id"], e["betreff"]) for e in liste] == [(eid, "Angebot 2")]
    e = client.get("/notfall/api/entwurf", params={"id": eid}).json()
    assert e["text"] == "Hallo Welt" and "unbekannt" not in e
    # Fremde Person sieht ihn nicht, auch mit der Kennung nicht.
    assert ne.laden("b@firma.at", eid) is None and ne.loeschen("b@firma.at", eid) is False
    with pytest.raises(ne.EntwurfFehler):
        ne.speichern("b@firma.at", eid, {"betreff": "gekapert"})
    # Senden mit Entwurf löscht ihn.
    r = client.post("/notfall/api/senden", json={"postfach": "a@firma.at", "an": "kunde@extern.example",
                                                 "betreff": "Angebot 2", "entwurf": eid})
    assert r.status_code == 200 and client.get("/notfall/api/entwuerfe").json()["entwuerfe"] == []
    # Verwerfen.
    eid = client.post("/notfall/api/entwurf", json={"betreff": "weg"}).json()["id"]
    assert client.post("/notfall/api/entwurf/loeschen", json={"id": eid}).status_code == 200
    assert client.get("/notfall/api/entwurf", params={"id": eid}).status_code == 404
    # Ohne Senderecht (nur „für alle lesbar“) keine Entwürfe.
    schatten["NOTBETRIEB_PROBEGRUPPE"] = []
    schatten["NOTBETRIEB_LESEN_ALLE"] = True
    assert client.get("/notfall/api/entwuerfe").status_code == 403
    assert client.post("/notfall/api/entwurf", json={"betreff": "x"}).status_code == 403


def test_entwuerfe_obergrenze(schatten):
    import notbetrieb_entwuerfe as ne
    for i in range(ne.MAX_JE_BENUTZER):
        ne.speichern("a@firma.at", "", {"betreff": str(i)})
    with pytest.raises(ne.EntwurfFehler):
        ne.speichern("a@firma.at", "", {"betreff": "zu viel"})
    assert len(ne.liste("a@firma.at")) == ne.MAX_JE_BENUTZER


def test_manifest_der_homescreen_app(client, schatten):
    r = client.get("/notfall/app.webmanifest")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/manifest+json")
    m = r.json()
    assert m["start_url"] == "/notfall" and m["scope"] == "/notfall" and m["display"] == "standalone"
    # Feste Kennung: ändert sich start_url, bleibt es dieselbe installierte App.
    assert m["id"] == "/notfall"
    # Windows schneidet den Namen im Startmenü nach rund 25 Zeichen ab
    # (Edge: „Notfall-Mail Gateway Signature…“) — der Gateway-Name gehört
    # in die Beschreibung, nicht in den Namen.
    assert len(m["name"]) <= 20 and len(m["short_name"]) <= 12
    # Kein SVG: Edge lädt favicon.svg als App-Symbol nicht.
    assert all(s["type"] == "image/png" for s in m["icons"])
    import struct
    for symbol in m["icons"]:                                       # jedes Symbol wird auch ausgeliefert …
        r = client.get(symbol["src"])
        assert r.status_code == 200, symbol["src"]
        if symbol["type"] == "image/png":                           # … in der angegebenen Größe
            assert "%dx%d" % struct.unpack(">II", r.content[16:24]) == symbol["sizes"], symbol["src"]
    # Android: ein maskable Symbol in 512 (sonst verkleinert auf weißer Scheibe).
    assert any(s.get("purpose") == "maskable" and s["sizes"] == "512x512" for s in m["icons"])
    assert '<link rel="manifest" href="/notfall/app.webmanifest">' in client.get("/notfall").text
    schatten["NOTBETRIEB_AKTIV"] = False
    assert client.get("/notfall/app.webmanifest").status_code == 404


@pytest.mark.parametrize("kopf, erwartet", [
    ("{k}; spf=fail smtp.mailfrom=x.example; dkim=none; dmarc=fail header.from=bank.example policy.dmarc=quarantine", "unbestaetigt"),
    ("{k}; spf=pass smtp.mailfrom=x.example; dkim=pass header.d=x.example; dmarc=pass header.from=x.example", "bestaetigt"),
    ("{k}; spf=none smtp.mailfrom=x.example; dkim=none; dmarc=none header.from=x.example", None),
    # Fremde Kennung zählt nicht — jeder Absender kann sie selbst setzen.
    ("anderer.example; dmarc=pass header.from=bank.example", None),
])
def test_echtheit_nur_aus_der_eigenen_kopfzeile(schatten, kopf, erwartet):
    import notbetrieb_echtheit
    roh = (f"Authentication-Results: {kopf.format(k=notbetrieb_echtheit.kennung())}\r\n").encode() + TEXT_MAIL
    notbetrieb.lokal_ablegen("a@firma.at", "inbox", roh.replace(b"<t1@firma.at>", b"<echt@firma.at>"))
    with notbetrieb._conn() as conn:
        gid = conn.execute("SELECT graph_id FROM mails WHERE imid='<echt@firma.at>'").fetchone()["graph_id"]
    assert notbetrieb_lesen.mail("a@firma.at", gid)["echtheit"] == erwartet


# ── Last: Kopfdaten beim Ablegen, Zerlegen nie unter der Sperre ────────────

def test_kopfdaten_gleich_beim_ablegen(schatten):
    """Die Kopfdaten werden beim Ablegen gespeichert. Läse erst der Listenabruf
    sie aus dem MIME, wäre der erste Abruf je Postfach unter Last ein Vielfaches
    teurer."""
    import notbetrieb
    notbetrieb.lokal_ablegen("a@firma.at", "inbox", TEXT_MAIL.replace(b"Nur Text", b"Sofort da"))
    with notbetrieb._conn() as conn:
        z = conn.execute("SELECT betreff, von FROM mails WHERE herkunft='lokal' ORDER BY rowid DESC LIMIT 1").fetchone()
    assert z[0] is not None and z[1]


def test_liste_zerlegt_nicht_unter_der_sperre(schatten, monkeypatch):
    import notbetrieb
    with notbetrieb._conn() as conn:
        conn.execute("UPDATE mails SET betreff=NULL")                  # Altbestand ohne Kopfdaten
    import threading

    class _Besitz:
        """Sperre, die ihren Besitzer kennt. `locked()` der echten Sperre ist auch
        wahr, wenn ein anderer Thread (Hintergrundarbeit) sie gerade hält — geprüft
        wird hier nur, ob DIESER Aufruf beim Zerlegen die Sperre hält."""
        def __init__(self):
            self._l, self.besitzer = threading.Lock(), None

        def acquire(self, *a, **k):
            ok = self._l.acquire(*a, **k)
            if ok:
                self.besitzer = threading.get_ident()
            return ok

        def release(self):
            self.besitzer = None
            self._l.release()

        def locked(self):
            return self._l.locked()

        __enter__ = acquire

        def __exit__(self, *a):
            self.release()

    sperre = _Besitz()
    monkeypatch.setattr(notbetrieb, "_lock", sperre)
    echt, gesehen = notbetrieb_lesen._laden, []

    def laden(datei):
        gesehen.append(sperre.besitzer == threading.get_ident())
        return echt(datei)
    monkeypatch.setattr(notbetrieb_lesen, "_laden", laden)
    erg = notbetrieb_lesen.liste("a@firma.at", "ord-in")
    assert gesehen and not any(gesehen), gesehen                     # zerlegt, aber nie mit Sperre
    assert all(m["betreff"] for m in erg["mails"])


def test_hintergrund_traegt_altbestand_nach(schatten):
    import notbetrieb
    with notbetrieb._conn() as conn:
        conn.execute("UPDATE mails SET betreff=NULL")
    assert notbetrieb_lesen.kopf_auffuellen_offen() >= 3
    with notbetrieb._conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM mails WHERE betreff IS NULL").fetchone()[0] == 0
    assert notbetrieb_lesen.kopf_auffuellen_offen() == 0


# ── Adressbuch (Tipp auf An/Cc/Bcc) und Handy ──────────────────────────────

def test_adressbuch_ohne_suchtext_alles_kontakte_zuerst_mit_grenze(client, schatten, monkeypatch):
    g = _Graph({"/contacts": {"value": [{"id": "k1", "displayName": "Zora Kundin",
                                          "emailAddresses": [{"address": "zora@kunde.example"}]}]}})
    pim.kontakte_abgleichen(g, "tok", "a@firma.at", jetzt=1.0)
    with notbetrieb._conn() as conn:
        conn.executemany("INSERT INTO profile (adresse, daten) VALUES (?,?)",
                         [(f"p{i}@firma.at", json.dumps({"displayName": f"Person {i:02d}", "mail": f"p{i}@firma.at"}))
                          for i in range(5)])
    _anmelden(client)
    d = client.get("/notfall/api/adressbuch").json()
    assert d["ok"] and d["treffer"][0]["adresse"] == "zora@kunde.example"        # Kontakt zuerst, trotz „Z“
    assert {"p0@firma.at", "p4@firma.at"} <= {t["adresse"] for t in d["treffer"]} and d["mehr"] is False
    assert [t["adresse"] for t in client.get("/notfall/api/adressbuch", params={"q": "p"}).json()["treffer"]
            if t["adresse"].startswith("p")] == [f"p{i}@firma.at" for i in range(5)]   # schon ab 1 Zeichen
    monkeypatch.setattr(pim, "ADRESSBUCH_MAX", 3)
    d = client.get("/notfall/api/adressbuch").json()
    assert len(d["treffer"]) == 3 and d["mehr"] is True
    assert pim.adressen_suchen("a@firma.at", "") == []                           # Adresshilfe bleibt ab 2 Zeichen


def test_name_mit_komma_nur_in_anfuehrungszeichen(schatten):
    """Adressbuch und Vorschlag setzen den Namen in Anführungszeichen
    (adressText) — ohne zerfällt „Mustermann, Max <…>“ beim Senden."""
    import notbetrieb_senden
    assert notbetrieb_senden._adressen('"Mustermann, Max" <max@firma.at>') == ["max@firma.at"]
    with pytest.raises(notbetrieb_senden.SendeFehler):
        notbetrieb_senden._adressen("Mustermann, Max <max@firma.at>")
    html = (Path(notbetrieb_lesen.__file__).parent / "webui/templates/notfall.html").read_text("utf-8")
    # Definition, Vorschlagsliste, Adressbuch (dort als .map(adressText)).
    assert html.count("adressText") >= 3 and "t.name + ' <' + t.adresse" not in html


def test_handy_eingabefelder_16px_gegen_zoom(schatten):
    """Unter 16 px zoomt Safari (iOS) beim Fokussieren heran; „Neue Mail“
    fokussiert sofort „An“ — die linke Spalte lag danach außerhalb des Bildes."""
    import re
    html = (Path(notbetrieb_lesen.__file__).parent / "webui/templates/notfall.html").read_text("utf-8")
    block = html[html.index("@media (max-width: 800px)"):]
    block = block[:block.index("\n}\n")]
    assert re.search(r"input, select, textarea \{ font-size: 16px; \}", block), block[:400]


def test_ausgeblendete_postfaecher_nicht_vorgeschlagen_aber_erreichbar(client, schatten):
    """HiddenFromAddressListsEnabled — Outlook schlägt solche Postfächer
    nicht vor, das Webmail darum auch nicht."""
    import notbetrieb_rechte
    abbild = notbetrieb_rechte.parse(json.dumps({
        "konten": [{"primary": "a@firma.at", "upn": "a@firma.at", "typ": "UserMailbox"},
                   {"primary": "geheim@firma.at", "upn": "geheim@firma.at", "typ": "SharedMailbox", "versteckt": True},
                   {"primary": "gesehen@firma.at", "upn": "gesehen@firma.at", "typ": "SharedMailbox", "versteckt": False}],
        "rechte": [{"postfach": "geheim@firma.at", "nutzer": "a@firma.at", "recht": "voll"}]}))
    assert {k["primary"]: k["versteckt"] for k in abbild["konten"]}["geheim@firma.at"] is True
    notbetrieb_rechte.speichern(abbild)
    with notbetrieb._conn() as conn:
        conn.execute("INSERT INTO profile (adresse, daten) VALUES (?,?)",
                     ("geheim@firma.at", json.dumps({"displayName": "Geheim Team", "mail": "geheim@firma.at"})))
    gefunden = {t["adresse"] for t in pim.adressen_suchen("a@firma.at", "ge")}
    assert "gesehen@firma.at" in gefunden and "geheim@firma.at" not in gefunden
    _anmelden(client)
    assert "geheim@firma.at" not in {t["adresse"] for t in client.get("/notfall/api/adressbuch").json()["treffer"]}
    # Erreichbar bleibt es: Zugriff und Postfachliste unverändert.
    assert "geheim@firma.at" in notbetrieb_rechte.alle_postfaecher()
    assert any(p["postfach"] == "geheim@firma.at" for p in notbetrieb_rechte.zugriff("a@firma.at"))


def test_bestandsdatenbank_bekommt_spalte_versteckt(schatten):
    with notbetrieb._conn() as conn:
        assert "versteckt" in {z[1] for z in conn.execute("PRAGMA table_info(konten)")}


def test_adressbuch_zeigt_verteiler_und_externe_nicht_versteckte(client, schatten):
    import notbetrieb_rechte
    roh = json.loads(ROH) | {
        "gruppen": [{"adresse": "alle@firma.at", "aliase": ["alle@firma.at", "jeder@firma.at"], "name": "Alle",
                     "art": "verteiler", "versteckt": False, "mitglieder": ["a@firma.at", "b@firma.at"]},
                    {"adresse": "teams@firma.at", "name": "Teams-Gruppe", "art": "gruppe", "versteckt": True,
                     "mitglieder": ["b@firma.at"]}],
        "extern": [{"adresse": "partner@firma.at", "name": "Partner", "art": "extern", "ziel": "p@anderswo.example"},
                   {"adresse": "l@lieferant.example", "name": "Lieferant", "art": "kontakt", "ziel": "l@lieferant.example"}]}
    notbetrieb_rechte.speichern(notbetrieb_rechte.parse(json.dumps(roh)))
    _anmelden(client)
    treffer = {t["adresse"]: t for t in client.get("/notfall/api/adressbuch").json()["treffer"]}
    assert treffer["alle@firma.at"]["art"] == "Verteiler" and treffer["alle@firma.at"]["name"] == "Alle"
    assert treffer["partner@firma.at"]["art"] == "Extern" and treffer["l@lieferant.example"]["art"] == "Extern"
    assert "teams@firma.at" not in treffer and "jeder@firma.at" not in treffer
    assert {t["adresse"] for t in pim.adressen_suchen("a@firma.at", "all")} == {"alle@firma.at"}
    # Beide Anzeigen (Adressbuch und Vorschlagsliste) nennen die Art.
    html = (Path(__file__).resolve().parent.parent / "app/webui/templates/notfall.html").read_text()
    assert "esc(adressArt(t))" in html and "esc(adressArt(t) || 'Adressliste')" in html


def test_senden_an_verteiler_geht_an_die_mitglieder(postfix):
    import notbetrieb_rechte
    roh = json.loads(ROH) | {"gruppen": [{"adresse": "alle@firma.at", "name": "Alle", "art": "verteiler",
                                          "mitglieder": ["b@firma.at", "chef@firma.at"]}]}
    notbetrieb_rechte.speichern(notbetrieb_rechte.parse(json.dumps(roh)))
    erg = _senden("a@firma.at", "a@firma.at", "Alle <alle@firma.at>", betreff="Rundmail", text="x")
    assert (erg["intern"], erg["extern"]) == (2, 0) and postfix == []
    assert len(_lokal("b@firma.at", "inbox")) == 1 and len(_lokal("chef@firma.at", "inbox")) == 1


def test_edge_richtlinie_installiert_die_notfall_mail_als_fenster():
    """WebAppInstallForceList (learn.microsoft.com, Edge ≥ 80): eine Liste von
    Objekten mit Pflichtfeld `url`; „window“ öffnet ohne Browserleiste. Nur
    dokumentierte Felder — ein Tippfehler im Schlüssel bliebe still wirkungslos."""
    import json as _json
    from webui.routen.notbetrieb import edge_richtlinie
    wert = _json.loads(edge_richtlinie("https://gw.firma.at/notfall"))
    assert isinstance(wert, list) and len(wert) == 1
    app = wert[0]
    assert app["url"] == "https://gw.firma.at/notfall"
    assert app["default_launch_container"] == "window"
    assert set(app) <= {"url", "default_launch_container", "create_desktop_shortcut", "fallback_app_name",
                        "custom_name", "custom_icon", "install_as_shortcut"}


def test_notbetrieb_seite_zeigt_richtlinie_zum_kopieren_und_faktor_abdeckung():
    from pathlib import Path as _P
    wurzel = _P(__file__).resolve().parent.parent
    html = (wurzel / "app/webui/templates/notbetrieb.html").read_text("utf-8")
    route = (wurzel / "app/webui/routen/notbetrieb.py").read_text("utf-8")
    # Wert im Codeblock, Kopierknopf liest ihn über data-copy-target (base.html).
    assert '<pre id="nb-edge-richtlinie" class="code-block">{{ edge_richtlinie }}</pre>' in html
    assert 'data-copy-target="nb-edge-richtlinie"' in html
    # Richtlinie entfernt → Edge deinstalliert die App von selbst. Wer das nicht weiß, räumt sie weg.
    assert "Lass die Richtlinie dauerhaft stehen" in html
    assert '"edge_richtlinie": edge_richtlinie(webmail_url)' in route
    # Zweiter Faktor mit Bezugsgröße und Weg zum Einrichten unter demselben Link.
    assert "{{ faktor_abdeckung.eingerichtet }} von {{ faktor_abdeckung.nutzer }}" in html
    # Nicht aus dem EHLO-Hostnamen gebaut (der darf ein anderer Name sein).
    assert "{{ webmail_url }}/einrichten" in html and "}}/notfall/einrichten" not in html


# ── Roter Faden: Zugang, Teams-Reiter, Teams-App „Notfall-Mail“ ──────────────

def test_anmeldung_im_teams_reiter_bekommt_partitioniertes_cookie(client):
    """Im fremden Rahmen ginge ein SameSite=Strict-Cookie nie mit — dort
    SameSite=None + Partitioned, sonst unverändert Strict."""
    r = client.post("/notfall/anmelden", json={"benutzer": "a.ad@firma.local", "passwort": "richtig",
                                               "rahmen": True})
    kopf = r.headers["set-cookie"].lower()
    for teil in ("httponly", "secure", "samesite=none", "partitioned", "path=/notfall"):
        assert teil in kopf, kopf
    # Nur ein echtes true schaltet um — kein „true“ als Text, kein Fehlen.
    for rahmen in ("true", 1, None):
        kopf = client.post("/notfall/anmelden", json={"benutzer": "a", "passwort": "richtig",
                                                      "rahmen": rahmen}).headers["set-cookie"].lower()
        assert "samesite=strict" in kopf and "partitioned" not in kopf, (rahmen, kopf)


def test_abmelden_loescht_auch_das_cookie_des_reiters(client):
    koepfe = [v.lower() for k, v in client.post("/notfall/abmelden", json={}).headers.multi_items()
              if k.lower() == "set-cookie"]
    assert any("partitioned" in k and "max-age=0" in k for k in koepfe), koepfe
    assert any("partitioned" not in k for k in koepfe), koepfe


def test_notfall_nur_von_microsoft_365_einrahmbar(client):
    """Teams-Reiter: X-Frame-Options DENY wäre das Aus; stattdessen eine
    DURCHGESETZTE frame-ancestors-Liste — nur Microsoft-365-Hosts."""
    r = client.get("/notfall")
    assert "x-frame-options" not in r.headers
    csp = r.headers["content-security-policy"]
    assert csp.startswith("frame-ancestors 'self' ") and "https://teams.microsoft.com" in csp
    assert "*" not in csp.replace("https://*.", "")              # kein Platzhalter für beliebige Seiten
    # Andere Seiten bleiben gesperrt.
    assert client.get("/auth/login").headers.get("x-frame-options") == "DENY"
    # Inhalt der Mail: eigene CSP behält Sandbox UND kennt die Kette bis Teams.
    _anmelden(client)
    inhalt = client.get("/notfall/inhalt", params={"postfach": "a@firma.at", "id": "g-html"})
    csp = inhalt.headers["content-security-policy"]
    assert "sandbox" in csp and "default-src 'none'" in csp and "https://teams.microsoft.com" in csp


def test_berichtende_csp_nutzt_dieselbe_liste():
    from webui import hilfen
    for host in hilfen.M365_RAHMEN:
        assert host in hilfen.frame_ancestors()


def test_seite_kennt_lage_und_teams(client, schatten):
    normal = client.get("/notfall").text
    assert "const AUSGERUFEN = false" in normal and "Notfall-Anmeldung" in normal
    assert "Deinen Notfall-Zugang einrichten" in normal and "MicrosoftTeams.min.js" not in normal
    schatten["NOTBETRIEB_AUSGERUFEN"] = True
    notfall = client.get("/notfall").text
    assert "const AUSGERUFEN = true" in notfall and "Outlook ist gerade gestört" in notfall
    teams = client.get("/notfall", params={"host": "teams"}).text
    assert "const IM_TEAMS = true" in teams and 'integrity="sha384-' in teams
    # Im Reiter führen Einrichten und Konto in den Browser.
    assert 'id="konto-link" href="/notfall/einrichten" target="_blank" rel="noopener" data-extern' in teams
    assert "Im Browser einrichten" in teams


def _einrichten(client, postfach):
    from webui.routen import notfall
    client.cookies.set(notfall.EINRICHTEN_COOKIE, notfall._einrichten_signierer().dumps({"u": postfach}),
                       path="/notfall")


def test_zugang_nennt_den_weg_ins_webmail(client):
    _einrichten(client, "a@firma.at")                       # Probegruppe → darf lesen
    assert client.get("/notfall/api/faktor").json()["webmail"] is True
    client.cookies.clear()
    _einrichten(client, "b@firma.at")
    assert client.get("/notfall/api/faktor").json()["webmail"] is False


def test_ohne_faktor_im_notfall_eigene_meldung(client, schatten):
    schatten["NOTBETRIEB_ZWEITFAKTOR"] = True
    normal = client.post("/notfall/anmelden", json={"benutzer": "a", "passwort": "richtig"}).json()
    assert normal["einrichten"] and "einmalig" in normal["error"]
    schatten["NOTBETRIEB_AUSGERUFEN"] = True
    notfall = client.post("/notfall/anmelden", json={"benutzer": "a", "passwort": "richtig"}).json()
    assert notfall["einrichten"] and "IT" in notfall["error"] and "einmalig" not in notfall["error"]


def test_zugang_fuer_self_service(schatten):
    import notbetrieb_faktor
    assert notbetrieb_faktor.zugang("niemand@firma.at") is None
    assert notbetrieb_faktor.zugang("a@firma.at") == {"bereit": False, "gesperrt": False, "passkeys": 0,
                                                       "totp": False}
    schatten["NOTBETRIEB_AKTIV"] = False
    assert notbetrieb_faktor.zugang("a@firma.at") is None


def test_teams_app_notfall_mail(schatten):
    import io, zipfile
    from webui.routen import addin
    paket, m = addin.notfall_teams_paket("https://gw.firma.at")
    tab = m["staticTabs"][0]
    assert tab["contentUrl"] == "https://gw.firma.at/notfall?host=teams"
    assert tab["websiteUrl"] == "https://gw.firma.at/notfall" and tab["scopes"] == ["personal"]
    assert m["validDomains"] == ["gw.firma.at"] and m["manifestVersion"] == "1.17"
    assert m["name"]["short"] == "Notfall-Mail" and len(m["version"].split(".")) == 3
    # Eigene, stabile Kennung — nicht die der Self-Service-App.
    assert m["id"] == addin.notfall_teams_id("gw.firma.at")
    assert m["id"] != addin._teams_manifest("https://gw.firma.at")["id"]
    assert set(zipfile.ZipFile(io.BytesIO(paket)).namelist()) == {"manifest.json", "color.png", "outline.png"}
    # Fassung steigt nur bei inhaltlicher Änderung.
    assert addin.notfall_teams_paket("https://gw.firma.at")[1]["version"] == m["version"]
    assert "_TEAMS_NOTFALL_STAND" in settings_store.INTERNAL_KEYS


def test_katalog_laedt_das_gewaehlte_paket(schatten, monkeypatch):
    import graph_client
    from webui.routen import addin, anmeldung
    gesehen = {}

    async def fake(token, externe_id, paket):
        gesehen["id"] = externe_id
        return {"ok": True, "msg": "", "version": "1.0.0"}
    monkeypatch.setattr(graph_client, "teams_katalog_aktualisieren", fake)
    asyncio.run(anmeldung.nachlauf("teams_katalog", {"extra": {"base": "https://gw.firma.at",
                                                               "app": "notfall"}}, "T"))
    assert gesehen["id"] == addin.notfall_teams_id("gw.firma.at")
    asyncio.run(anmeldung.nachlauf("teams_katalog", {"extra": {"base": "https://gw.firma.at"}}, "T"))
    assert gesehen["id"] == addin._teams_manifest("https://gw.firma.at")["id"]     # ohne app: wie bisher
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        asyncio.run(anmeldung.setup_teams_katalog_aktualisieren(request=None, app="fremd", _="admin"))


# ── Quelle der Bausteine: im Webmail gibt es kein Add-in ─────────────────────

@pytest.mark.parametrize("an", ["kunde@extern.example", "b@firma.at"])
def test_webmail_setzt_die_signatur_auch_wenn_sie_sonst_vom_addin_kommt(postfix, schatten, an):
    schatten.update(BAUSTEIN_SIG_GATEWAY=False, BAUSTEIN_SIG_ADDIN=True, SIGN_INTERNAL_ONLY_MAIL=True)
    v = _vorschau("a@firma.at", "a@firma.at", an)
    assert v["zustand"] == "angehaengt" and "SIG Anna Muster" in v["html"]
    _senden("a@firma.at", "a@firma.at", an, betreff="Sig", text="Hallo")
    gesendet, = _lokal("a@firma.at", "sentitems")
    text, html = _teile(notbetrieb_schluessel.lesen(gesendet["datei"]))
    assert "SIG Anna Muster" in text and "SIG Anna Muster" in html
    import policies
    assert policies.baustein_quelle("sig") == (True, False), "gilt nur im Webmail"


def test_was_niemand_setzt_bleibt_auch_im_webmail_weg(postfix, schatten):
    schatten.update(BAUSTEIN_SIG_GATEWAY=False, BAUSTEIN_SIG_ADDIN=False)
    assert _vorschau("a@firma.at", "a@firma.at", "kunde@extern.example")["zustand"] == "nichts"


def test_kontakte_auch_wenn_kalender_scheitert(schatten, monkeypatch):
    """Kalender und Kontakte sind getrennte Versuche: Ein 403 beim Kalender darf die Kontakte nicht überspringen,
    und jeder Fehler zählt in pim_fehler, das der letzte Lauf mitführt."""
    import test_notbetrieb as t
    import notbetrieb_pim
    schatten["MAILBOX_CONFIG"] = {"a@firma.at": {"sig": True}}
    schatten["NOTBETRIEB_UMFANG"] = "aktivierte"
    g = t.Graph()
    monkeypatch.setattr(notbetrieb.httpx, "Client", g.client)
    monkeypatch.setattr(notbetrieb.graph_client, "_acquire_token", lambda: "tok")
    gerufen = []

    def kalender(*a, **k):
        gerufen.append("kalender")
        raise PermissionError("403, der App fehlt Calendars.Read")

    def kontakte(*a, **k):
        gerufen.append("kontakte")
        raise RuntimeError("HTTP 500")

    monkeypatch.setattr(notbetrieb_pim, "kalender_abgleichen", kalender)
    monkeypatch.setattr(notbetrieb_pim, "kontakte_abgleichen", kontakte)
    gespeichert = {}
    monkeypatch.setattr(notbetrieb, "_persist_last", lambda e: gespeichert.update(e))
    erg = notbetrieb.abgleich_alle()
    # je Postfach erst der Kalender, dann trotz dessen Fehler die Kontakte
    assert gerufen and gerufen == ["kalender", "kontakte"] * (len(gerufen) // 2)
    assert erg["pim_fehler"] == len(gerufen) and gespeichert["pim_fehler"] == len(gerufen)


def test_pim_fehler_in_abschlusszeile_und_anzeige(schatten, monkeypatch, caplog):
    import logging
    import notbetrieb_pim
    monkeypatch.setattr(notbetrieb, "_postfaecher", lambda: [])
    with caplog.at_level(logging.INFO):
        erg = notbetrieb.abgleich_alle()
    assert erg["pim_fehler"] == 0
    assert any("Fehler bei Kalender/Kontakten" in r.getMessage() for r in caplog.records)
    html = (WURZEL / "app/webui/templates/notbetrieb.html").read_text(encoding="utf-8")
    assert "nbZahl(l.pim_fehler || 0, 'Fehler bei Kalender/Kontakten', true)" in html
    assert notbetrieb_pim.NACHHOLEN


def test_kontakte_hinweis_nennt_vorhandenen_schritt(monkeypatch):
    """Der Weg im Hinweis „Kontakte“ nennt einen Schritt, den es in der Einrichtung gibt."""
    import notbetrieb_bereitschaft
    import notbetrieb_pim
    import setup_schritte
    monkeypatch.setattr(notbetrieb_pim, "kontakte_recht_fehlt", lambda: True)
    p = notbetrieb_bereitschaft._kontakte()
    text = " ".join(str(v) for v in p.values())
    titel = [t for _, _, t in setup_schritte.SCHRITTE]
    nach = text.split("Einrichtung → ", 1)[1]
    assert any(nach.startswith(t) or nach.startswith("Schritt " + t) for t in titel), text
