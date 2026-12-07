"""Banner und Disclaimer stehen auch im Textteil der Mail.

Hängt der Handler Banner und Disclaimer nur an sig_html, fehlen sie mit
S/MIME im text/plain: Ohne S/MIME baut Exchange den Textteil aus dem HTML neu
(daher steht der Banner dann dort), eine signierte Mail kann Exchange nicht
mehr ändern. Leser der Textfassung signierter Mails sähen den Disclaimer nie.
"""
import email
import re
from pathlib import Path

import handler
import mail_processor

HANDLER = (Path(__file__).resolve().parent.parent / "app/handler.py").read_text(encoding="utf-8")


def test_txt_anhaengen():
    assert handler._txt_anhaengen("Sig\n", "Banner") == "Sig\n\nBanner\n"
    assert handler._txt_anhaengen("", "Banner\n") == "Banner\n"
    assert handler._txt_anhaengen("Sig", "\nDiscl\n") == "Sig\n\nDiscl\n"


def test_handler_haengt_banner_und_disclaimer_an_den_textteil():
    # Banner und Disclaimer sammeln sich in _zusatz_txt — gebaut von EINER Stelle
    # (signature_engine.block_zusammensetzen, auch für Vorschau und Add-in), die
    # den Text mit anhängt; dann geht der Block an sig_txt.
    assert "signature_engine.block_zusammensetzen(" in HANDLER
    assert "sig_txt = _txt_anhaengen(sig_txt, _zusatz_txt)" in HANDLER
    engine = (Path(__file__).resolve().parent.parent / "app/signature_engine.py").read_text(encoding="utf-8")
    assert 'txt = text_anhaengen(txt, t["txt"])' in engine
    # und verwirft den Textteil nicht mehr
    assert "_banner_html, _ = signature_engine.render" not in HANDLER
    assert "_disclaimer_html, _ = signature_engine.render" not in HANDLER


def test_textteil_der_mail_traegt_den_banner():
    raw = (b"From: a@x.example\r\nTo: b@y.example\r\nSubject: t\r\nMIME-Version: 1.0\r\n"
           b'Content-Type: multipart/alternative; boundary="B"\r\n\r\n'
           b"--B\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nHallo\r\n"
           b"--B\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
           b"<html><body><p>Hallo</p></body></html>\r\n--B--\r\n")
    sig_txt = handler._txt_anhaengen("Max Muster\n", "Schon gewusst? BANNERTEXT")
    neu = mail_processor.inject(email.message_from_bytes(raw), "<p>Max</p><p>BANNER</p>",
                                sig_txt, use_cid_images=False)
    plain = [p.get_payload(decode=True).decode() for p in neu.walk()
             if p.get_content_type() == "text/plain"]
    assert plain and "BANNERTEXT" in plain[0] and "Max Muster" in plain[0]
