"""Integrität: Was das Gateway an einer Mail verändert, ist die Signatur — sonst nichts.

Die Matrix schickt verschieden gebaute Mails durch den echten `handle_DATA` (Signatur einfügen) und
prüft am zugestellten Ergebnis: Anhänge byte-genau (Hash, Name, Typ, Content-ID), angehängte Mails
(message/rfc822) unverändert, Kopfzeilen erhalten, Text enthalten, keine MIME-Defekte, kein einzelnes
LF (Exchange lehnt sie ab). Testdaten erfunden.
"""
import asyncio
import email
import email.policy
import hashlib
import random
import re

import pytest

import handler
from test_verschluesselung_nie_klartext import ABS, EMPF, _Sitzung, anlage  # noqa: F401  (Fixture)

_ZUFALL = random.Random(20261211)
BINAER = bytes(_ZUFALL.randrange(256) for _ in range(70_000)) + b"\r\n\r\n--grenze--\r\n.\r\n\n"
PDFISCH = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<<>>\nendobj\n" + bytes(range(256)) * 40
LANGE_ZEILE = ("Zeile " + "x" * 3000 + "\n") * 3


def _basis(**kopf):
    m = email.message.EmailMessage(policy=email.policy.SMTP)
    m["From"] = ABS
    m["To"] = EMPF
    m["Subject"] = kopf.get("subject", "Angebot für Müller & Söhne — Rückfrage")
    m["Message-ID"] = "<integ1@firma.example>"
    m["Date"] = "Fri, 11 Dec 2026 10:00:00 +0100"
    m["Thread-Topic"] = "Angebot"
    return m


def _nur_text():
    m = _basis()
    m.set_content("Guten Tag,\n\nanbei das Angebot. Umlaute: äöüß €.\n\nGruß")
    return m


def _nur_html():
    m = _basis()
    m.set_content("<html><body><p>Guten Tag,</p><p>Umlaute: äöüß</p><table><tr><td>1</td></tr></table></body></html>",
                  subtype="html")
    return m


def _alternative():
    m = _basis()
    m.set_content("Klartextfassung äöü")
    m.add_alternative("<html><body><p>HTML-Fassung äöü</p></body></html>", subtype="html")
    return m


def _mit_anhaengen():
    m = _alternative()
    m.add_attachment(PDFISCH, maintype="application", subtype="pdf", filename="Angebot Müller (1).pdf")
    m.add_attachment(BINAER, maintype="application", subtype="octet-stream", filename="daten.bin")
    m.add_attachment(LANGE_ZEILE.encode(), maintype="text", subtype="plain", filename="lang.txt")
    return m


def _mit_inline_bild():
    m = _basis()
    m.set_content("Text")
    m.add_alternative('<html><body><p>Bild:</p><img src="cid:logo123"></body></html>', subtype="html")
    m.get_payload()[1].add_related(PDFISCH[:3000], maintype="image", subtype="png", cid="<logo123>")
    return m


def _mit_angehaengter_mail():
    innen = _basis(subject="Weitergeleitet")
    innen.replace_header("Message-ID", "<innen1@firma.example>") if False else None
    innen.set_content("Innerer Text — nicht verändern, enthält Signaturzeile\n-- \nMax")
    m = _alternative()
    m.add_attachment(innen)                        # message/rfc822
    return m


def _langer_betreff_und_zeilen():
    m = _basis(subject="Sehr langer Betreff " + "wort " * 60)
    m.set_content(LANGE_ZEILE)
    return m


def _latin1_und_8bit():
    m = _basis()
    m.set_content("Grüße aus Köln, Maße: 5 µm", charset="iso-8859-1", cte="8bit")
    m.add_attachment(BINAER[:5000], maintype="application", subtype="octet-stream", filename="roh8.bin", cte="binary")
    return m


def _inline_textdatei_nach_html():
    """Textdatei mit Disposition inline (kein „attachment“) — die Signatur gehört in den Mailtext, nicht dorthin."""
    m = _alternative()
    m.add_attachment("Protokoll\nZeile 2 äöü\n".encode("utf-8"), maintype="text", subtype="plain",
                     filename="protokoll.txt", disposition="inline")
    return m


def _html_mit_textanhang_ohne_textfassung():
    m = _basis()
    m.set_content("<html><body><p>Nur HTML</p></body></html>", subtype="html")
    m.add_attachment(b"a;b;c\n1;2;3\n", maintype="text", subtype="csv", filename="tabelle.csv")
    m.add_attachment("Notiz äöü\n".encode("utf-8"), maintype="text", subtype="plain", filename="notiz.txt",
                     disposition="inline")
    return m


def _html_mit_txt_und_html_anhang():
    """Outlook-Alltag: nur HTML-Text, dazu .txt- und .html-Dateien als echte Anhänge."""
    m = _basis()
    m.set_content("<html><body><p>Siehe Anlage</p></body></html>", subtype="html")
    m.add_attachment("Anhang eins äöü\n".encode("utf-8"), maintype="text", subtype="plain", filename="eins.txt")
    m.add_attachment(b"<html><body><p>Anhang zwei</p></body></html>", maintype="text", subtype="html",
                     filename="zwei.html")
    return m


VARIANTEN = [_html_mit_txt_und_html_anhang, _latin1_und_8bit, _inline_textdatei_nach_html, _html_mit_textanhang_ohne_textfassung, _nur_text, _nur_html, _alternative, _mit_anhaengen, _mit_inline_bild, _mit_angehaengter_mail,
             _langer_betreff_und_zeilen]


def _blaetter(msg):
    """Alle Teile, die KEIN Text-Hauptinhalt sind: Anhänge, Bilder, angehängte Mails."""
    erg = []
    for teil in msg.walk():
        if teil.is_multipart() and teil.get_content_type() != "message/rfc822":
            continue
        if teil.get_content_maintype() == "text" and teil.get_content_disposition() != "attachment" \
                and not teil.get_filename():
            continue
        erg.append(teil)
    return erg


def _kennzahl(teil):
    if teil.get_content_type() == "message/rfc822":
        inhalt = teil.get_payload(0).as_bytes(policy=email.policy.SMTP)
    else:
        inhalt = teil.get_payload(decode=True)
    return (teil.get_content_type(), teil.get_filename(), teil.get("Content-ID"),
            teil.get_content_disposition(), hashlib.sha256(inhalt).hexdigest())


def _lauf(anlage, msg):
    roh = msg.as_bytes(policy=email.policy.SMTP)
    class _U:
        mail_from, rcpt_tos, content = ABS, [EMPF], roh
    antwort = asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _U()))
    assert antwort.startswith("250")
    (args,) = anlage["zugestellt"]
    return roh, args[2]


@pytest.mark.parametrize("bauen", VARIANTEN, ids=lambda f: f.__name__)
def test_signatur_aendert_nur_die_signatur(anlage, bauen):
    msg = bauen()
    roh, aus = _lauf(anlage, msg)
    vorher = email.message_from_bytes(roh, policy=email.policy.default)
    nachher = email.message_from_bytes(aus, policy=email.policy.default)

    # Anhänge, Bilder, angehängte Mails: unverändert, in gleicher Reihenfolge
    assert [_kennzahl(t) for t in _blaetter(nachher)] == [_kennzahl(t) for t in _blaetter(vorher)]
    # Kopfzeilen
    for kopf in ("From", "To", "Subject", "Message-ID", "Date"):
        assert str(nachher[kopf]) == str(vorher[kopf]), kopf
    # Nutzer-Text bleibt vollständig erhalten; Signatur ist dazugekommen
    def text(m):
        teile = [t.get_content() for t in m.walk()
                 if t.get_content_maintype() == "text" and t.get_content_disposition() != "attachment"]
        return "\n".join(teile)
    def sichtbar(t):
        return " ".join(re.sub(r"<[^>]+>", " ", t).split())
    ursprung, danach = sichtbar(text(vorher)), sichtbar(text(nachher))
    assert ursprung.split(" Sig")[0] in danach or all(w in danach for w in ursprung.split()), \
        "Nutzertext nicht vollständig erhalten"
    for wort in ursprung.split():
        assert wort in danach, f"Wort verloren: {wort[:60]!r}"
    assert "[Sig]" in danach, "Signatur fehlt"
    # HTML: das Original bleibt als Ganzes erhalten (nur vor </body> kommt die Signatur dazu)
    def htmls(m):
        return [t.get_content() for t in m.walk()
                if t.get_content_type() == "text/html" and t.get_content_disposition() != "attachment"]
    for orig, neu in zip(htmls(vorher), htmls(nachher)):
        kopf = orig.split("</body>")[0].replace("\r\n", "\n").strip()
        assert kopf in neu.replace("\r\n", "\n"), "HTML des Absenders verändert"
    # kein MIME-Defekt, kein einzelnes LF
    for teil in nachher.walk():
        assert not teil.defects, (teil.get_content_type(), teil.defects)
    assert b"\n" not in aus.replace(b"\r\n", b""), "einzelnes LF im Ergebnis"


def _mit_kopf(msg, name, wert):
    msg[name] = wert
    return msg


def test_durchgereichte_post_bleibt_bis_auf_die_kennung_byte_gleich(anlage):
    """Auto-Submitted und nicht aktivierte Absender: kein Eingriff in den Inhalt, nur die Kennung kommt vorn dazu."""
    import loop_detector
    for vorbereiten in (lambda m: _mit_kopf(m, "Auto-Submitted", "auto-generated"), lambda m: m):
        anlage["zugestellt"].clear()
        anlage["werte"]["MAILBOX_CONFIG"] = {"andere@firma.example": {"sig": True}} \
            if vorbereiten(_basis()).get("Auto-Submitted") is None else anlage["werte"]["MAILBOX_CONFIG"]
        msg = vorbereiten(_mit_anhaengen())
        roh, aus = _lauf(anlage, msg)
        assert aus.endswith(roh), "Inhalt verändert"
        assert aus[:-len(roh)] == f"{loop_detector.header_name()}: {loop_detector.marker_wert()}\r\n".encode()


def test_verschluesselung_bekommt_anhaenge_unveraendert(anlage):
    """#enc: Das, was in die Verschlüsselung geht (innen), enthält alle Anhänge byte-genau."""
    from test_verschluesselung_nie_klartext import ENC, _verschluesselung
    _verschluesselung(anlage, (ENC, []))
    msg = _mit_anhaengen()
    msg.replace_header("Subject", "Vertrag #enc")
    roh, _aus = _lauf(anlage, msg)
    (innen,) = anlage["innen"]
    vorher = email.message_from_bytes(roh, policy=email.policy.default)
    drin = email.message_from_bytes(innen, policy=email.policy.default)
    assert [_kennzahl(t) for t in _blaetter(drin)] == [_kennzahl(t) for t in _blaetter(vorher)]
    for teil in drin.walk():
        assert not teil.defects
    assert b"\n" not in innen.replace(b"\r\n", b""), "einzelnes LF in der zu verschlüsselnden Mail"


def test_anhang_erkennung_haelt_den_nachrichtentext_vom_anhang_getrennt():
    """Disposition „attachment“ ODER Dateiname = Anhang. (get_param('attachment') lieferte '' — nie ausgeschlossen.)"""
    import mail_processor
    def teil(kopf):
        typ = "text/plain"
        if kopf.startswith("Content-Type: "):
            typ, kopf = kopf[len("Content-Type: "):], "X-Leer: 1"
        return email.message_from_bytes(f"Content-Type: {typ}\r\n{kopf}\r\n\r\nx\r\n".encode())
    assert mail_processor.ist_anhang(teil('Content-Disposition: attachment; filename="a.txt"'))
    assert mail_processor.ist_anhang(teil('Content-Disposition: inline; filename="a.txt"'))
    assert mail_processor.ist_anhang(teil('Content-Type: text/plain; name="a.txt"'))
    assert not mail_processor.ist_anhang(teil('Content-Disposition: inline'))
    assert not mail_processor.ist_anhang(teil('X-Leer: 1'))
