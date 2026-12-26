"""Doppelte Bausteine: Hat das Verfassen-Add-in Banner/Disclaimer schon in den
Entwurf gesetzt (Add-in UND Gateway auf „ja“), hängt das Gateway sie nicht noch
einmal an. Drei Wege, jeder allein: Kopf, Markierung (Marker/id), Textprobe.
"""
import asyncio
import email
import re
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))
sys.path.insert(0, str(WURZEL / "tests"))

import handler  # noqa: E402
import mail_processor  # noqa: E402
from test_richtlinienergebnis import anlage, _Sitzung, _Umschlag, _namen, ABS, EXTERN  # noqa: E402,F401


def _mail(html: str, kopf: str = "") -> bytes:
    return (f"From: {ABS}\r\nTo: {EXTERN}\r\nSubject: Hallo\r\nMessage-ID: <m1@firma.example>\r\n"
            f"{kopf}MIME-Version: 1.0\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
            f"<html><body>{html}</body></html>\r\n").encode()


def _senden(anlage, html, kopf="") -> list[str]:
    anlage["_zugestellt"].clear()
    asyncio.run(handler.SignatureHandler().handle_DATA(
        None, _Sitzung(), _Umschlag(ABS, [EXTERN], _mail(html, kopf))))
    roh = next(a for a in anlage["_zugestellt"][-1] if isinstance(a, (bytes, bytearray)))
    msg = email.message_from_bytes(roh)
    teil = next(p for p in msg.walk() if p.get_content_type() == "text/html")
    return _namen(teil.get_payload(decode=True).decode()), msg


ENTWURF_MARKER = ('<p>Text</p><!-- exo-zusatz-start --><div id="exo-zusatz-s" class="exo-gateway-zusatz">'
                  '<p>[StdBan]</p><p>[StdDis]</p></div><!-- exo-zusatz-end -->')
ENTWURF_ID = ('<p>Text</p><div id="exo-zusatz-s"><p>[StdBan]</p><p>[StdDis]</p></div>')   # Classic: ohne Kommentar
ENTWURF_TEXT = '<p>Text</p><div><p>[StdBan]</p><p>[StdDis]</p></div>'                       # ohne jede Markierung


@pytest.fixture
def beide(anlage):
    anlage["BAUSTEIN_BANNER_ADDIN"] = True
    anlage["BAUSTEIN_DISCLAIMER_ADDIN"] = True
    anlage["BAUSTEIN_SIG_GATEWAY"] = False        # nur der Zusatz ist Thema
    return anlage


def test_ohne_zusatz_im_entwurf_haengt_das_gateway_ihn_an(beide):
    namen, _ = _senden(beide, "<p>Text</p>")
    assert namen == ["StdBan", "StdDis"]


@pytest.mark.parametrize("entwurf,weg", [(ENTWURF_MARKER, "marker"), (ENTWURF_ID, "marker"),
                                         (ENTWURF_TEXT, "text")])
def test_zusatz_im_entwurf_wird_nicht_verdoppelt(beide, entwurf, weg):
    namen, _ = _senden(beide, entwurf)
    assert namen == ["StdBan", "StdDis"], namen          # genau einmal, nicht viermal


def test_kopf_allein_genuegt_wo_gelöschtes_wegbleibt(beide):
    beide["BAUSTEIN_BANNER_WIEDER_EINFUEGEN"] = False
    beide["BAUSTEIN_DISCLAIMER_WIEDER_EINFUEGEN"] = False
    namen, msg = _senden(beide, "<p>Text</p>", kopf="X-Exo-Sig-Zusatz: banner,disclaimer\r\n")
    assert namen == []                                    # nichts im Text, Kopf sagt „gesetzt“
    assert "X-Exo-Sig-Zusatz" not in msg                  # und er geht nicht nach außen


def test_nur_der_gesetzte_teil_entfaellt(beide):
    namen, _ = _senden(beide, '<p>Text</p><div><p>[StdBan]</p></div>')
    assert namen == ["StdBan", "StdDis"]                  # Banner steht schon, Disclaimer kommt


def test_erkennung_je_weg_einzeln():
    teile = [{"slot": "banner", "vorlage": "B", "html": "<p>Zeile eins des Banners</p>", "txt": ""}]
    def msg(html, kopf=""):
        return email.message_from_bytes(_mail(html, kopf))
    assert mail_processor.zusatz_im_entwurf(msg("<p>x</p>", "X-Exo-Sig-Zusatz: banner\r\n"), teile,
                                            geloescht_lassen={"banner"}) == {"banner": "kopf"}
    assert mail_processor.zusatz_im_entwurf(msg("<p>x</p>", "X-Exo-Sig-Zusatz: banner\r\n"), teile) == {}
    assert mail_processor.zusatz_im_entwurf(
        msg('<div id="exo-zusatz-s"><p>Zeile eins des Banners</p></div>'), teile) == {"banner": "marker"}
    assert mail_processor.zusatz_im_entwurf(msg("<p>Zeile eins des Banners</p>"), teile) == {"banner": "text"}
    assert mail_processor.zusatz_im_entwurf(msg("<p>ganz anderer Text</p>"), teile) == {}


def test_zitat_zaehlt_nicht(beide):
    zitat = ('<p>Neu</p><blockquote><p>[StdBan]</p><p>[StdDis]</p></blockquote>')
    namen, _ = _senden(beide, zitat)
    assert namen.count("StdBan") >= 1 and namen.count("StdDis") >= 1


_LANG = ("<p>Diese Nachricht kann vertrauliche Informationen enthalten. Wenn Sie nicht der vorgesehene Empfänger sind, "
         "informieren Sie bitte den Absender.</p>")


@pytest.mark.parametrize("umbruch", ["\r\n", "\n", "\r\n    "])
def test_umbruch_im_quelltext_ist_keine_neue_zeile(umbruch):
    """Outlook bricht lange Absätze im Quelltext um; zu sehen ist davon nichts."""
    entwurf = _LANG.replace("Wenn Sie", f"Wenn{umbruch}Sie").replace("bitte den", f"bitte{umbruch}den")
    msg = email.message_from_bytes(_mail(f"<p>Text</p>{entwurf}"))
    teil = {"slot": "disclaimer", "html": _LANG, "txt": "", "vorlage": "D"}
    assert mail_processor.zusatz_im_entwurf(msg, [teil]) == {"disclaimer": "text"}
    teil["html"], roh = entwurf, _mail(f"<p>Text</p>{_LANG}")                   # umgebrochen ist die Vorlage
    assert mail_processor.zusatz_im_entwurf(email.message_from_bytes(roh), [teil]) == {"disclaimer": "text"}
    # Derselbe Vergleich erkennt, welche Signatur im Entwurf steht.
    assert mail_processor.ist_vorlage(entwurf, _LANG, "<p>Eine ganz andere Zeile</p>")
    # Sichtbare Zeilen bleiben getrennt.
    assert mail_processor.sichtbare_zeilen("<p>eins</p>\r\n<p>zwei<br>drei</p>")[:3] == ["eins", "zwei", "drei"]
