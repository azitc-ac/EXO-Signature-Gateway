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


def test_kaputtes_und_grosses_html_haengt_nicht():
    import time
    t = time.monotonic()
    ie.spanne("<div>" * 3000 + "<p>Raum 3.14</p>" * 5000, INTERN)
    ie.spanne("<" * 100000, INTERN)
    ie.spanne("</div></p>" + INTERN + "<table><tr>", INTERN)
    assert time.monotonic() - t < 3
