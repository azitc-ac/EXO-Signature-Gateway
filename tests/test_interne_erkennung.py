"""Interne Signatur ohne Kennung (Outlook „Erneut senden“, winmail.dat) geht nicht an Externe."""
import asyncio
import email

import pytest

import handler
import interne_erkennung as ie
import mail_processor as mp
from test_interne_signatur_vertraulich import (GEHEIM, INTERN, _block, _sauber, _senden, firma)  # noqa: F401
from test_richtlinienergebnis import ABS, EXTERN, _Sitzung, _Umschlag, anlage  # noqa: F401
from test_umbau_bausteine import kampagne  # noqa: F401

pytestmark = pytest.mark.usefixtures("gateway_signiert")

TABELLE = ('<div align=left><table class=MsoNormalTable><tr><td><p class=MsoNormal><img src="cid:logo@1"></p></td><td>'
           '<p class=MsoNormal><b>Max</b> Muster<o:p></o:p></p><p class=MsoNormal>Raum&nbsp;3.14<br>\r\nDurchwahl 123</p></td></tr></table></div>')
OHNE_TABELLE = "<p class=MsoNormal>Max Muster<o:p></o:p></p><p class=MsoNormal>Raum 3.14<o:p></o:p></p><p class=MsoNormal>Durchwahl 123</p>"


@pytest.mark.parametrize("block", [
    INTERN, TABELLE, OHNE_TABELLE,
    "<div class=WordSection1>" + TABELLE + "<p>&nbsp;</p></div>",
    "<pre>Bis dann\r\n\r\nMax Muster\r\nRaum 3.14\r\nDurchwahl 123\r\n</pre>",
    "<p>Max Muster<br>Raum 3.14<br>Durchwahl 123</p>",
    INTERN + "<p>Dazwischen</p>" + INTERN,
    _block() + INTERN,
], ids=["p", "Tabelle", "Outlook", "WordSection", "winmail.dat", "br", "zweimal", "mit und ohne Kennung"])
def test_ohne_kennung_ersetzt(firma, block):  # noqa: F811
    aus = _senden(firma, block, {})
    _sauber(aus)
    assert aus[1].count("StdSig") == 1 and "cid:logo@1" not in aus[1]
    assert ("Bis dann" in aus[1]) is ("Bis dann" in block) and ("Dazwischen" in aus[1]) is ("Dazwischen" in block)


def test_eigene_zeile_in_der_signatur_bleibt(firma):  # noqa: F811
    aus = _senden(firma, INTERN.replace("</p>", "</p><p>Bin ab Montag wieder da</p>", 1), {})
    _sauber(aus)
    assert all(t.count("Bin ab Montag wieder da") == 1 for t in aus)


@pytest.mark.parametrize("text", [
    "<p>Wir treffen uns in Raum 3.14, Max Muster kommt auch.</p>",
    "<p>Durchwahl 123</p>",
    "<p>Max Muster</p><p>eins</p><p>zwei</p><p>drei</p><p>vier</p><p>Raum 3.14</p><p>eins</p><p>zwei</p><p>drei</p><p>vier</p><p>Durchwahl 123</p>",
    '<p>siehe unten</p><div id="divRplyFwdMsg">Von: Max</div><div>' + INTERN + "</div>",
    "<p>siehe unten</p><blockquote>" + INTERN + "</blockquote>",
    "<pre>siehe unten\r\n-----Ursprüngliche Nachricht-----\r\nMax Muster\r\nRaum 3.14\r\nDurchwahl 123</pre>",
], ids=["Satz", "eine Zeile", "verstreut", "Zitat Outlook", "Zitat blockquote", "Zitat Text"])
def test_gewoehnlicher_text_und_zitate_bleiben(firma, text):  # noqa: F811
    msg = email.message_from_bytes(("Content-Type: text/html; charset=utf-8\r\n\r\n<html><body>" + text + "</body></html>").encode())
    vorher = msg.as_bytes()
    assert not ie.kennzeichnen(msg, INTERN) and msg.as_bytes() == vorher


def test_externe_signatur_ist_nicht_die_interne():
    extern = "<p>Max Muster</p><p>Firma Muster GmbH</p><p>Hauptplatz 1</p><p>+43 1 234567</p>"
    intern = "<p>Max Muster</p><p>Firma Muster GmbH</p><p>Hauptplatz 1</p>"
    assert ie.spanne("<body>" + extern + "</body>", intern, extern) is None
    assert ie.spanne("<body>" + intern + "</body>", intern, extern) is not None
    raum = intern + "<p>Raum 3.14 im Hof</p>"
    assert ie.spanne("<body>" + raum + extern + "</body>", raum, extern) is not None      # beide stehen da


def test_stelle_ist_ein_geschlossenes_stueck():
    html = "<html><body><p>Hallo</p>" + TABELLE + "<p>PS: ruf an</p></body></html>"
    a, b = ie.spanne(html, INTERN)
    assert html[a:b].startswith("<table") and html[a:b].endswith("</table>")


def test_nur_text_mail(firma):  # noqa: F811
    roh = (f"From: {ABS}\r\nTo: {EXTERN}\r\nSubject: Hallo\r\nMessage-ID: <m2@firma.example>\r\nMIME-Version: 1.0\r\n"
           "Content-Type: text/plain; charset=utf-8\r\n\r\nGrüß dich\r\n\r\nMax Muster\r\nRaum 3.14\r\nBin <bald> da\r\nDurchwahl 123\r\n").encode()
    firma["_zugestellt"].clear()
    asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(ABS, [EXTERN], roh)))
    aus = next(a for a in firma["_zugestellt"][-1] if isinstance(a, (bytes, bytearray)))
    text = mp.extract_text(email.message_from_bytes(aus))
    assert "Grüß dich" in text and "Bin <bald> da" in text and "StdSig" in text and not [g for g in GEHEIM if g in text], text


def test_lange_liste_mit_signaturzeilen_bleibt_schnell():
    """Jede Zeile enthält eine Signaturzeile: Der Aufwand wächst mit der Länge, nicht mit ihrem Quadrat."""
    import time
    t = time.monotonic()
    assert ie.spanne("<p>Raum 3.14</p>" * 60000, INTERN) is None
    assert time.monotonic() - t < 15


def test_signatur_nach_langer_liste_wird_gefunden():
    html = "<p>Raum 3.14</p>" * 200 + "<p>eigener Text</p>" * 5 + INTERN
    s = ie.spanne(html, INTERN)
    assert s and html[s[0]:s[1]] == INTERN


def test_kaputtes_und_grosses_html_haengt_nicht():
    import time
    t = time.monotonic()
    ie.spanne("<div>" * 3000 + "<p>Raum 3.14</p>" * 5000, INTERN)
    ie.spanne("<" * 100000, INTERN)
    ie.spanne("</div></p>" + INTERN + "<table><tr>", INTERN)
    assert time.monotonic() - t < 3


# ── Empfängerwechsel intern → extern: beide Signaturen im Entwurf ──

_INTERN = "<p>Viele Grüße</p><p><b>Erika Mustermann</b><br>Vertrieb<br>Durchwahl 101</p>"
_EXTERN = ("<p>Mit freundlichen Grüßen</p><table><tr><td><img src='https://x.example/l.png'></td><td><b>Erika Mustermann</b><br>Vertriebsleiterin<br>"
           "Firma GmbH<br>+43 1 555 101<br>erika.mustermann@firma.example<br>www.firma.example</td></tr></table>")


def _entwurf(rumpf, mehrteilig):
    from email.message import EmailMessage
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "erika.mustermann@firma.example", "kunde@extern.example", "Angebot"
    html = f"<html><body><p>Hallo, anbei das Angebot.</p>{rumpf}<p>PS: bis Montag</p></body></html>"
    if mehrteilig:
        from signature_engine import html_zu_text
        m.set_content(html_zu_text(html))
        m.add_alternative(html, subtype="html")
    else:
        m.set_content(html, subtype="html")
    return m


def _mk(h):
    return f"<div {mp._SIG_DIV_ATTR_S}>{h}</div>"


@pytest.mark.parametrize("mehrteilig", [False, True])
@pytest.mark.parametrize("rumpf", [_INTERN + _EXTERN, _EXTERN + _INTERN, _mk(_INTERN) + _mk(_EXTERN), _mk(_EXTERN), _INTERN + _mk(_EXTERN),
                                   _mk(_INTERN) + _EXTERN, _EXTERN], ids=["ohne", "ohne-vertauscht", "beide", "nur-extern", "intern-ohne", "extern-ohne", "nur-extern-ohne"])
def test_nach_dem_empfaengerwechsel_steht_genau_eine_signatur_da(rumpf, mehrteilig):
    from signature_engine import html_zu_text
    m = _entwurf(rumpf, mehrteilig)
    if rumpf != _EXTERN:
        if not mp._has_own_sig_in_compose_area(m):
            ie.kennzeichnen(m, _INTERN, _EXTERN)
        assert mp.interne_signatur_entfernen(m, _INTERN, _EXTERN)
    m = mp.inject(m, _EXTERN, html_zu_text(_EXTERN), force=True)
    texte = [mp.extract_html(m)] + ([m.get_body(("plain",)).get_content()] if mehrteilig else [])
    for t in texte:
        for zeile, n in (("Vertriebsleiterin", 1), ("www.firma.example", 1), ("freundlichen Gr", 1), ("Durchwahl 101", 0), ("Viele Gr", 0),
                         ("anbei das Angebot", 1), ("bis Montag", 1)):
            assert t.count(zeile) == n, (zeile, t.count(zeile))


@pytest.mark.parametrize("rumpf", [_mk(_INTERN) + _mk(_EXTERN), _INTERN + _mk(_EXTERN), _mk(_INTERN) + _EXTERN])
def test_setzt_das_gateway_keine_bleibt_die_externe_des_add_ins(rumpf):
    m = _entwurf(rumpf, False)
    if not mp._has_own_sig_in_compose_area(m):
        ie.kennzeichnen(m, _INTERN, _EXTERN)
    assert mp.interne_signatur_entfernen(m, _INTERN, _EXTERN, externe_behalten=True)
    html = mp.extract_html(m)
    assert html.count("Vertriebsleiterin") == 1 and "l.png" in html and "Durchwahl" not in html and "gwbleibt" not in html


def test_signatur_im_zitat_und_gewoehnlicher_text_bleiben():
    zitat = '<div id="appendonsend"></div><div id="divRplyFwdMsg"><b>Von:</b> Kunde</div><div>' + _EXTERN + "</div>"
    m = mp.inject(_entwurf("<p>Unsere Firma GmbH erreichst du unter +43 1 555 101.</p>" + zitat, False), _EXTERN, "x", force=True)
    html = mp.extract_html(m)
    assert html.count("Vertriebsleiterin") == 2 and "erreichst du unter" in html
