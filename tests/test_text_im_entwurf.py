"""Nur-Text-Entwurf: Hat das Verfassen-Add-in den Text-Block gesetzt (Kopf
X-Exo-Sig-Text), hängt das Gateway keinen zweiten an. Die HTML-Erkennung der
Signatur (Markierung, Div) findet in einer Textmail nichts.
"""
import asyncio
import email
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))
sys.path.insert(0, str(WURZEL / "tests"))

import handler  # noqa: E402
import sig_thread  # noqa: E402
from test_richtlinienergebnis import anlage, _Sitzung, _Umschlag, ABS, EXTERN  # noqa: E402,F401
import pytest

pytestmark = pytest.mark.usefixtures("gateway_signiert")


def _text_mail(kopf: str = "", block: str = "[StdSig]") -> bytes:
    return (f"From: {ABS}\r\nTo: {EXTERN}\r\nSubject: Hallo\r\nMessage-ID: <m1@firma.example>\r\n"
            f"{kopf}MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
            f"Hallo\r\n\r\n{block}\r\n").encode()


def _senden(anlage, kopf: str = "", block: str = "[StdSig]") -> email.message.Message:
    anlage["_zugestellt"].clear()
    asyncio.run(handler.SignatureHandler().handle_DATA(
        None, _Sitzung(), _Umschlag(ABS, [EXTERN], _text_mail(kopf, block))))
    roh = next(a for a in anlage["_zugestellt"][-1] if isinstance(a, (bytes, bytearray)))
    return email.message_from_bytes(roh)


def _text(msg) -> str:
    teil = next(p for p in msg.walk() if p.get_content_type() == "text/plain")
    return teil.get_payload(decode=True).decode()


def test_ohne_kopf_haengt_das_gateway_den_text_block_an(anlage):
    assert _text(_senden(anlage)).count("[StdSig]") == 2     # der eine im Entwurf + der angehängte


def test_mit_kopf_bleibt_es_bei_einem_block_und_der_kopf_geht_nicht_hinaus(anlage):
    msg = _senden(anlage, kopf=f"{sig_thread.TEXT_KOPF}: 1\r\n")
    assert _text(msg).count("[StdSig]") == 1
    assert sig_thread.TEXT_KOPF not in msg


def test_kopf_mit_anderem_wert_gilt_nicht(anlage):
    assert _text(_senden(anlage, kopf=f"{sig_thread.TEXT_KOPF}: 0\r\n")).count("[StdSig]") == 2


def test_kopf_allein_schaltet_den_rueckfall_nicht_ab(anlage):
    """Löscht die Nutzerin den eingesetzten Block, bleibt der Kopf stehen — das
    Gateway fügt die Signatur dann wie früher an."""
    msg = _senden(anlage, kopf=f"{sig_thread.TEXT_KOPF}: 1\r\n", block="")
    assert _text(msg).count("[StdSig]") == 1
    assert sig_thread.TEXT_KOPF not in msg


def test_kopf_mit_anderer_vorlage_im_text_gilt(anlage):
    """Das Add-in darf die Antwort-Signatur gewählt haben: Zeilen JEDER Vorlage zählen."""
    msg = _senden(anlage, kopf=f"{sig_thread.TEXT_KOPF}: 1\r\n", block="[StdMin]")
    assert _text(msg).count("[StdSig]") == 0 and _text(msg).count("[StdMin]") == 1


def test_textprobe_schwelle_und_zitat():
    import email as _e
    import mail_processor
    def mail(text):
        return _e.message_from_string("Content-Type: text/plain\r\n\r\n" + text)
    sig = "Max Mustermann\nFirma GmbH\nMusterweg 1\nTel 0123456"
    assert mail_processor.text_block_im_entwurf(mail("Hallo\n\n" + sig), [sig]) is True
    assert mail_processor.text_block_im_entwurf(mail("Hallo\n\nMax Mustermann"), [sig]) is False
    # nur im Zitat zählt nicht
    assert mail_processor.text_block_im_entwurf(mail("Hallo\n\n> " + sig.replace("\n", "\n> ")), [sig]) is False
    # nichts Prüfbares (alle Zeilen zu kurz) → Kopf gilt
    assert mail_processor.text_block_im_entwurf(mail("Hallo"), ["Max\nFa"]) is True
