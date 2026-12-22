"""Eingehende S/MIME-Post: Nach dem Abnehmen der Hülle gelten die äußeren Kopfzeilen — alle.

1. Zustellweg, Prüfergebnis und die Kennzeichen automatischer Post bleiben erhalten; darauf verlässt sich die
   Abwesenheitsantwort des Gateways (oof_ablage).
2. Was den Inhalt beschreibt (Content-*, MIME-Version, DKIM/ARC), kommt nicht von der Hülle.
3. Kopfzeilen im signierten Inhalt ersetzen keine äußeren und schleusen keine ein: Geprüft wird das Zertifikat gegen
   den äußeren Absender, also muss der Empfänger genau diesen sehen.
"""
import email
import re
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs7

import huelle
import loop_detector
import oof_ablage
from test_smime_signatur_pruefung import _mk, _signiert, handler_lauf, umgebung  # noqa: F401

AUSSEN = (b"Received: from mx.partner.example (192.0.2.7)\r\n by gw.firma.example with ESMTPS;\r\n"
          b"\tTue, 22 Dec 2026 15:21:00 +0000\r\n"
          b"Received: from pc.partner.example by mx.partner.example; Tue, 22 Dec 2026 15:20:59 +0000\r\n"
          b"Authentication-Results: spf=pass smtp.mailfrom=partner.example; dkim=pass\r\n"
          b"Return-Path: <bounce@partner.example>\r\nReply-To: antwort@partner.example\r\n"
          b"Precedence: bulk\r\nList-Unsubscribe: <mailto:ab@partner.example>\r\n"
          b"X-Auto-Response-Suppress: All\r\nX-Eigen: eins\r\nX-Umlaut: gr\xfc\xdfe\r\n"
          b"DKIM-Signature: v=1; bh=alt\r\nARC-Seal: i=1\r\nMessage-ID: <1@partner.example>\r\n"
          b"Date: Tue, 22 Dec 2026 16:20:58 +0100\r\n")


@pytest.fixture
def paula(umgebung):                                                              # noqa: F811
    return _mk("Paula Partner", umgebung["ca"], umgebung["ca_key"], san="paula@partner.example")


def test_alle_aeusseren_koepfe_bleiben_bei_signierter_post(umgebung, handler_lauf, paula):    # noqa: F811
    raus = handler_lauf(_signiert("paula@partner.example", *paula, [umgebung["ca"]], envelope_kopf=AUSSEN),
                        "bounce@partner.example")
    assert raus.get_content_type() == "text/plain" and "signiert von Paula" in raus["Subject"]
    vorher = email.message_from_bytes(AUSSEN + b"\r\n")
    for name in ("Received", "Authentication-Results", "Return-Path", "Reply-To", "Precedence",
                 "List-Unsubscribe", "X-Auto-Response-Suppress", "X-Eigen", "Message-ID", "Date"):
        assert [str(w) for w in raus.get_all(name, [])] == [str(w) for w in vorher.get_all(name)], name
    assert "X-Umlaut" in raus and b"Bitte 50.000" in raus.get_payload(decode=True), "Rohbytes im Kopf stören die Mail nicht"
    assert raus.keys()[:4] == ["From", "To", "Received", "Received"], "Reihenfolge der äußeren Köpfe"
    for weg in ("DKIM-Signature", "ARC-Seal"):
        assert weg not in raus, weg
    assert raus.get_all("MIME-Version") == ["1.0"] and len(raus.get_all("Content-Type")) == 1
    assert raus.get_all("X-Sig-Applied") == [loop_detector.marker_wert()]


def test_abwesenheitsantwort_erkennt_automatische_post(umgebung, handler_lauf, paula):        # noqa: F811
    """Die Prüfung von oof_ablage auf genau dem, was das Gateway ablegt. `Auto-Submitted` fehlt hier: Solche Post
    reicht der Handler vor jeder Bearbeitung unverändert durch."""
    for kopf, grund in ((b"Precedence: bulk\r\n", "precedence"), (b"List-Id: <l.partner.example>\r\n", "liste"),
                        (b"X-Auto-Response-Suppress: All\r\n", "x-auto-response-suppress"), (b"", "")):
        raus = handler_lauf(_signiert("paula@partner.example", *paula, [umgebung["ca"]], envelope_kopf=kopf),
                            "paula@partner.example")
        assert raus.get_content_type() == "text/plain", "Hülle nicht abgenommen — die Prüfung sagte nichts"
        assert oof_ablage.automatisch_erzeugt(raus) == grund


def _signiert_mit_innerem_kopf(von, cert, key, ca, innen: bytes) -> bytes:
    inhalt = innen + b"Content-Type: text/plain\r\n\r\nHallo\r\n"
    p7 = pkcs7.PKCS7SignatureBuilder().set_data(inhalt).add_signer(cert, key, hashes.SHA256()).add_certificate(ca)
    roh = p7.sign(serialization.Encoding.SMIME, [pkcs7.PKCS7Options.DetachedSignature])
    return (b"From: " + von.encode() + b"\r\nTo: chefin@firma.example\r\nSubject: Angebot\r\n"
            + roh.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))


def test_absender_im_signierten_inhalt_ersetzt_den_geprueften_nicht(umgebung, handler_lauf, paula):  # noqa: F811
    innen = (b"From: Geschaeftsleitung <chef@firma.example>\r\nReply-To: x@boese.example\r\n"
             b"Authentication-Results: spf=pass smtp.mailfrom=firma.example\r\n"
             b"X-MS-Exchange-Organization-AuthAs: Internal\r\nX-Sig-Applied: fremd\r\n")
    raus = handler_lauf(_signiert_mit_innerem_kopf("Paula <paula@partner.example>", *paula, umgebung["ca"], innen),
                        "paula@partner.example")
    assert raus.get_all("From") == ["Paula <paula@partner.example>"]
    assert "Authentication-Results" not in raus and "X-MS-Exchange-Organization-AuthAs" not in raus
    assert raus.get_all("X-Sig-Applied") == [loop_detector.marker_wert()]


def test_innere_koepfe_ergaenzen_nur_was_aussen_fehlt():
    innen = email.message_from_bytes(b"Subject: innen\r\nThread-Topic: innen\r\nX-Fremd: 1\r\nMIME-Version: 1.0\r\n"
                                     b"Content-Type: text/html; charset=utf-8\r\nContent-Transfer-Encoding: base64\r\n\r\nPGI+\r\n")
    aussen = email.message_from_bytes(b"From: a@x.example\r\nSubject: aussen\r\nMIME-Version: 1.0\r\n"
                                      b"Content-Type: application/pkcs7-mime; name=smime.p7m\r\n"
                                      b"Content-Transfer-Encoding: base64\r\nContent-Disposition: attachment\r\n\r\nx")
    huelle.abnehmen(innen, aussen)
    assert innen.items() == [("From", "a@x.example"), ("Subject", "aussen"), ("MIME-Version", "1.0"), ("Thread-Topic", "innen"),
                             ("Content-Type", "text/html; charset=utf-8"), ("Content-Transfer-Encoding", "base64")]
    assert innen.get_payload(decode=True) == b"<b>"


def test_jeder_eingangsweg_nimmt_alle_koepfe_mit():
    """Entschlüsselt, innen signiert (zwei Formen), eigene weitergeleitete und signierte Post."""
    quelle = (Path(huelle.__file__).parent / "handler.py").read_text(encoding="utf-8")
    assert len(re.findall(r"huelle\.abnehmen\((?:inner|body)_msg, msg\)", quelle)) == 5
    assert re.findall(r"_restore_envelope_headers\((\w+), msg\)", quelle) == ["enc_msg"]      # nur beim Verschlüsseln
