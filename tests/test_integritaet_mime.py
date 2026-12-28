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

pytestmark = pytest.mark.usefixtures("gateway_signiert")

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


def _text_erhalten(vorher, nachher, marke):
    """Jedes sichtbare Wort des Nutzertexts steht noch da (Textteile ohne Anhänge), und `marke` ist dazugekommen."""
    def text(m):
        teile = [t.get_content() for t in m.walk()
                 if t.get_content_maintype() == "text" and t.get_content_disposition() != "attachment"
                 and not t.get_filename()]
        return "\n".join(teile)

    def sichtbar(t):
        return " ".join(re.sub(r"<[^>]+>", " ", t).split())
    ursprung, danach = sichtbar(text(vorher)), sichtbar(text(nachher))
    for wort in ursprung.split():
        assert wort in danach, f"Wort verloren: {wort[:60]!r}"
    assert marke in danach, f"{marke} fehlt"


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
    _text_erhalten(vorher, nachher, "[Sig]")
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


# ── S/MIME-signiert: die Signatur bleibt gültig, der Inhalt darunter unverändert ──

@pytest.fixture
def echtes_zertifikat(anlage, tmp_path):
    """Test-CA und von ihr ausgestelltes Absenderzertifikat (openssl). Liefert den Pfad der CA zum Prüfen."""
    import subprocess
    import smime_store

    def openssl(*args):
        subprocess.run(["openssl", *args], check=True, capture_output=True, cwd=tmp_path)
    (tmp_path / "ext.cnf").write_text(
        "basicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\n"
        f"extendedKeyUsage=emailProtection\nsubjectAltName=email:{ABS}\n")
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem",
            "-days", "1", "-subj", "/CN=Test-CA")
    openssl("req", "-newkey", "rsa:2048", "-nodes", "-keyout", "k.pem", "-out", "c.csr", "-subj", f"/CN={ABS}")
    openssl("x509", "-req", "-in", "c.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial",
            "-out", "c.pem", "-days", "1", "-extfile", "ext.cnf")
    schluessel, zert = tmp_path / "k.pem", tmp_path / "c.pem"
    anlage["mp"].setattr(smime_store, "get_signing_paths", lambda s, **_k: (zert, schluessel))
    anlage["mp"].setattr(smime_store, "openssl_passin", lambda: ([], None))
    anlage["mp"].setattr(smime_store, "get_signing_cert_path", lambda s, **_k: zert)
    return tmp_path / "ca.pem"


def _verifizieren(tmp_path, ca, daten):
    import subprocess
    datei = tmp_path / "pruefen.eml"
    datei.write_bytes(daten)
    return subprocess.run(["openssl", "smime", "-verify", "-CAfile", str(ca), "-in", str(datei)],
                          capture_output=True)


@pytest.mark.parametrize("bauen", [_alternative, _mit_anhaengen, _mit_angehaengter_mail,
                                   _html_mit_txt_und_html_anhang, _nur_text], ids=lambda f: f.__name__)
def test_smime_signierte_mail_ist_gueltig_und_der_inhalt_darunter_unveraendert(anlage, echtes_zertifikat,
                                                                             tmp_path, bauen):
    roh, aus = _lauf(anlage, bauen())
    aussen = email.message_from_bytes(aus, policy=email.policy.default)
    assert aussen.get_content_type() == "multipart/signed", "nicht signiert — der Test prüft nichts"
    # Gültig gegen die Test-CA (Kette, Zweck, Hash über den gesendeten Inhalt)
    pruefung = _verifizieren(tmp_path, echtes_zertifikat, aus)
    assert pruefung.returncode == 0, pruefung.stderr.decode()[:300]
    # Ein verändertes Byte im signierten Inhalt macht die Signatur ungültig (sonst prüft sie nichts)
    signierter_teil = aussen.get_payload(0).as_bytes(policy=email.policy.SMTP)
    grenze = aussen.get_boundary().encode()
    anfang = aus.find(b"--" + grenze)
    stelle = aus.find(b"Content-Type: ", anfang)           # erste Kopfzeile des signierten Inhalts
    assert 0 < anfang < stelle < aus.rfind(b"Content-Type: application/pkcs7-signature"), \
        "signierter Inhalt nicht gefunden"
    kaputt = aus[:stelle] + b"content-Type: " + aus[stelle + 14:]
    assert _verifizieren(tmp_path, echtes_zertifikat, kaputt).returncode != 0, "manipulierter Inhalt gilt als gültig"
    assert signierter_teil, "kein signierter Teil"
    # Der signierte Inhalt trägt dieselben Anhänge wie das Original
    inhalt = aussen.get_payload(0)
    vorher = email.message_from_bytes(roh, policy=email.policy.default)
    assert [_kennzahl(t) for t in _blaetter(inhalt)] == [_kennzahl(t) for t in _blaetter(vorher)]
    for teil in aussen.walk():
        assert not teil.defects, (teil.get_content_type(), teil.defects)
    assert b"\n" not in aus.replace(b"\r\n", b""), "einzelnes LF"


# ── Graph-Weg: sendMail bekommt dasselbe, nur base64-kodiert ─────────────────

@pytest.mark.parametrize("bauen", VARIANTEN, ids=lambda f: f.__name__)
def test_graph_sendmail_uebertraegt_den_inhalt_unveraendert(anlage, monkeypatch, bauen):
    """Was `send_via_graph_mime` hinausschickt (nach base64-Rückwandlung), trägt dieselben Anhänge und
    denselben Text wie das, was ihm übergeben wurde — nur To/Cc dürfen sich ändern (Anzeigenamen)."""
    import base64
    import graph_reinject
    gesendet = []

    class _Antwort:
        status_code = 202
        text = ""

    class _Client:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, content=None, headers=None, **k):
            gesendet.append(content)
            return _Antwort()
    monkeypatch.setattr(graph_reinject.graph_client, "_acquire_token", lambda: "tok")
    monkeypatch.setattr(graph_reinject.httpx, "Client", _Client)
    monkeypatch.setattr(graph_reinject, "_sendmail_pruefen", lambda *a, **k: (None, None))
    monkeypatch.setattr(graph_reinject, "_sendmail_vormerken", lambda *a, **k: None)
    _roh, bearbeitet = _lauf(anlage, bauen())
    assert graph_reinject.send_via_graph_mime(ABS, [EMPF], bearbeitet) is True
    (rumpf,) = gesendet
    aus = base64.b64decode(rumpf)
    vorher = email.message_from_bytes(bearbeitet, policy=email.policy.default)
    nachher = email.message_from_bytes(aus, policy=email.policy.default)
    assert [_kennzahl(t) for t in _blaetter(nachher)] == [_kennzahl(t) for t in _blaetter(vorher)]
    for kopf in ("From", "Subject", "Message-ID", "Date"):
        assert str(nachher[kopf]) == str(vorher[kopf]), kopf
    for t_vorher, t_nachher in zip(vorher.walk(), nachher.walk()):
        if t_vorher.get_content_maintype() == "text" and not t_vorher.get_filename():
            assert t_nachher.get_content() == t_vorher.get_content(), "Text verändert"
        assert not t_nachher.defects
    assert b"\n" not in aus.replace(b"\r\n", b""), "einzelnes LF"


# ── Banner/Disclaimer (zusatz) und TNEF ──────────────────────────────────────

@pytest.mark.parametrize("bauen", VARIANTEN, ids=lambda f: f.__name__)
def test_banner_und_disclaimer_veraendern_nur_den_text(bauen):
    """`inject(..., zusatz=True)` (Banner/Disclaimer) hält sich an dieselben Regeln wie die Signatur."""
    import mail_processor
    roh = bauen().as_bytes(policy=email.policy.SMTP)
    msg = email.message_from_bytes(roh)
    neu = mail_processor.inject(msg, "<p>[Banner]</p>", "[Banner]", zusatz=True)
    aus = neu.as_bytes(policy=email.policy.SMTP)
    vorher = email.message_from_bytes(roh, policy=email.policy.default)
    nachher = email.message_from_bytes(aus, policy=email.policy.default)
    assert [_kennzahl(t) for t in _blaetter(nachher)] == [_kennzahl(t) for t in _blaetter(vorher)]
    _text_erhalten(vorher, nachher, "[Banner]")
    for teil in nachher.walk():
        assert not teil.defects
    assert b"\n" not in aus.replace(b"\r\n", b"")


def _tnef_mit_anhaengen(anhaenge):
    """winmail.dat mit HTML-Text und gewöhnlichen Anhängen (ohne Content-ID)."""
    import struct
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent / "daten"))
    import tnef_testmail_erzeugen as g
    teile = [struct.pack("<IH", 0x223E9F78, 0x0001)]
    teile.append(g._attribut(g.EBENE_NACHRICHT, g.ATT_TNEFVERSION, struct.pack("<I", 0x00010000)))
    teile.append(g._attribut(g.EBENE_NACHRICHT, g.ATT_OEMCODEPAGE, struct.pack("<II", 1252, 0)))
    teile.append(g._attribut(g.EBENE_NACHRICHT, g.ATT_MAPIPROPS, g._mapi([
        (g.PT_LONG, 0x3FDE, 65001),
        (g.PT_BINARY, 0x1013, "<html><body><p>Mit Anlagen</p></body></html>".encode("utf-8"))])))
    for name, typ, daten in anhaenge:
        teile.append(g._attribut(g.EBENE_ANHANG, g.ATT_ATTACHRENDDATA,
                                 struct.pack("<HIHHI", 1, 0xFFFFFFFF, 0xFFFF, 0xFFFF, 1)))
        teile.append(g._attribut(g.EBENE_ANHANG, g.ATT_ATTACHTITLE, name.encode("cp1252") + b"\x00"))
        teile.append(g._attribut(g.EBENE_ANHANG, g.ATT_ATTACHDATA, daten))
        teile.append(g._attribut(g.EBENE_ANHANG, g.ATT_ATTACHMENT, g._mapi([
            (g.PT_STRING8, 0x3707, name), (g.PT_STRING8, 0x370E, typ)])))
    return b"".join(teile)


def test_tnef_anhaenge_kommen_byte_genau_an():
    """Outlook-TNEF (winmail.dat): Die entpackten Anhänge haben dieselben Bytes wie in der TNEF-Hülle —
    auch nach dem Einfügen der Signatur — und die Signatur steht im Text, nicht in einem Anhang."""
    import mail_processor
    anhaenge = [("angebot.pdf", "application/pdf", PDFISCH),
                ("daten.bin", "application/octet-stream", BINAER[:4000]),
                ("notiz.txt", "text/plain", "Notiz äöü\r\nZeile 2\r\n".encode("cp1252"))]
    m = email.message.EmailMessage(policy=email.policy.SMTP)
    m["From"], m["To"], m["Subject"] = ABS, EMPF, "TNEF"
    m.set_content("hallo")
    m.add_attachment(_tnef_mit_anhaengen(anhaenge), maintype="application", subtype="ms-tnef",
                     filename="winmail.dat")
    neu = mail_processor.inject(email.message_from_bytes(m.as_bytes(policy=email.policy.SMTP)),
                                "<p>[Sig]</p>", "[Sig]")
    ergebnis = email.message_from_bytes(neu.as_bytes(policy=email.policy.SMTP), policy=email.policy.default)
    gefunden = {t.get_filename(): t.get_payload(decode=True) for t in ergebnis.walk() if t.get_filename()}
    for name, _typ, daten in anhaenge:
        assert gefunden.get(name) == daten, f"Anhang {name} verändert oder fehlt"
    assert "winmail.dat" not in gefunden
    text = mail_processor.extract_html(ergebnis) or ""
    assert "[Sig]" in text and "Mit Anlagen" in text
