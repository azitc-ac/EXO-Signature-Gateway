"""smtp-Reinject strippt veraltete DKIM-/ARC-Kopfzeilen, ohne den Body zu ändern.

Hintergrund: beim smtp-Reinject läuft die Mail zurück durch Exchange (neue
DKIM/ARC beim finalen Ausgang). Die vor dem Gateway gesetzte DKIM passt nach dem
Body-Umbau nicht mehr → `dkim=fail`, ARC `cv=fail`. Diese kaputten Signaturen
müssen vor dem Reinject raus. Der Body darf NICHT angefasst werden, sonst bräche
eine S/MIME-Signatur, die den Inhalt deckt.
"""
import base64

import pytest

import graph_reinject
import reinject


def test_strippt_dkim_und_arc_mit_faltung_body_intakt():
    raw = (
        b"From: a@x.example\r\n"
        b"To: b@y.example\r\n"
        b"DKIM-Signature: v=1; a=rsa-sha256; d=x.example; s=selector1;\r\n"
        b"\th=From:To; bh=abc;\r\n"
        b" b=STALESIG==\r\n"
        b"ARC-Seal: i=1; a=rsa-sha256; cv=fail;\r\n"
        b" b=ARCSEAL==\r\n"
        b"ARC-Message-Signature: i=1; a=rsa-sha256;\r\n"
        b" b=ARCMSG==\r\n"
        b"ARC-Authentication-Results: i=1; mx; dkim=fail\r\n"
        b"X-Sig-Applied: 1\r\n"
        b'Content-Type: multipart/signed; boundary="X"\r\n'
        b"\r\n"
        b"------X\r\n<S/MIME-signierter Inhalt, byte-genau>\r\n------X--\r\n"
    )
    out = reinject._strip_stale_signatures(raw)
    low = out.lower()
    for weg in (b"dkim-signature", b"arc-seal", b"arc-message-signature",
                b"arc-authentication-results", b"stalesig", b"arcseal", b"arcmsg"):
        assert weg not in low, weg
    # Andere Kopfzeilen bleiben
    assert b"From: a@x.example" in out
    assert b"To: b@y.example" in out
    assert b"X-Sig-Applied: 1" in out
    assert b'Content-Type: multipart/signed; boundary="X"' in out
    # Body byte-GENAU unverändert (S/MIME-Signatur bleibt intakt)
    assert out.split(b"\r\n\r\n", 1)[1] == raw.split(b"\r\n\r\n", 1)[1]


def test_lf_only_zeilenenden():
    raw = b"From: a@x.example\nDKIM-Signature: v=1; b=X\nSubject: hi\n\nkorpus"
    out = reinject._strip_stale_signatures(raw)
    assert b"DKIM-Signature" not in out
    assert b"Subject: hi" in out
    assert out.split(b"\n\n", 1)[1] == b"korpus"


def test_ohne_body_trenner_unveraendert():
    # Sicherheitsnetz: ohne klaren Kopf/Body-Trenner nichts anfassen.
    raw = b"From: a@x.example\nDKIM-Signature: v=1; b=X"
    assert reinject._strip_stale_signatures(raw) == raw


def test_ohne_dkim_arc_unveraendert():
    raw = b"From: a@x.example\r\nSubject: hi\r\n\r\nkorpus"
    assert reinject._strip_stale_signatures(raw) == raw


def test_587_weg_strippt_ebenfalls(monkeypatch):
    """Port 587 (Graph++, aufgeteilte Mails) liefert ebenfalls zurück an Exchange,
    das neu signiert. Bliebe dort die gebrochene Signatur von vor dem Gateway
    stehen, sähe der Empfänger „dkim=pass; fail“."""
    import smtplib
    import smtp_submit
    gesendet = []

    class _SMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def starttls(self, context=None): pass
        def auth(self, *a, **k): pass
        def sendmail(self, f, r, d): gesendet.append(d)

    monkeypatch.setattr(smtplib, "SMTP", _SMTP)
    monkeypatch.setattr(smtp_submit, "_acquire_smtp_token", lambda: "T")
    roh = (b"DKIM-Signature: v=1; a=rsa-sha256; d=firma.at;\r\n\tb=ALT\r\n"
           b"ARC-Seal: i=1; cv=none\r\nFrom: max@firma.at\r\nTo: a@x.example\r\n\r\nInhalt\r\n")
    assert smtp_submit.deliver_outbound_as_sender("max@firma.at", ["a@x.example"], roh)
    (d,) = gesendet
    assert b"DKIM-Signature" not in d and b"ARC-Seal" not in d
    assert d.endswith(b"From: max@firma.at\r\nTo: a@x.example\r\n\r\nInhalt\r\n")



def test_direktversand_strippt_ebenfalls(monkeypatch):
    """Auch der Direktversand (eigener Postfix) darf die gebrochene
    Exchange-DKIM/ARC nicht neben der eigenen Signatur ausliefern. Die eigene
    (dkim_signatur.signieren) kommt danach und bleibt."""
    import smtplib
    import dkim_signatur
    gesendet = []

    class _SMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def sendmail(self, f, r, d): gesendet.append(d)

    monkeypatch.setattr(smtplib, "SMTP", _SMTP)
    monkeypatch.setattr(dkim_signatur, "signieren",
                        lambda b: (b"DKIM-Signature: v=1; d=firma.at; b=NEU\r\n" + b, "signiert"))
    roh = (b"DKIM-Signature: v=1; a=rsa-sha256; d=firma.at;\r\n\tb=ALT\r\n"
           b"ARC-Seal: i=1; cv=none\r\nFrom: max@firma.at\r\nTo: a@x.example\r\n"
           b"Date: Sat, 21 Nov 2026 10:00:00 +0000\r\nMessage-ID: <1@firma.at>\r\n\r\nInhalt\r\n")
    reinject._an_postfix("max@firma.at", ["a@x.example"], roh, "mta", 25)
    (d,) = gesendet
    assert b"b=ALT" not in d and b"ARC-Seal" not in d
    assert d.count(b"DKIM-Signature") == 1 and b"b=NEU" in d
    assert d.endswith(b"\r\n\r\nInhalt\r\n")


# ── Rückweg über Graph sendMail (fertige Mail) ────────────────────────────────

ALT = (b"DKIM-Signature: v=1; a=rsa-sha256; d=firma.example; s=selector1;\r\n\th=From:To; bh=abc;\r\n b=ALTDKIM==\r\n"
       b"ARC-Seal: i=1; cv=none;\r\n b=ALTSEAL==\r\nARC-Message-Signature: i=1;\r\n b=ALTMSG==\r\n"
       b"ARC-Authentication-Results: i=1; mx; dkim=pass\r\n")
RUEMPFE = {
    "text/plain": b"Hallo\r\n\r\nDKIM-Signature: im Text zitiert\r\n",
    "text/html": b"<p>Hallo</p>\r\n",
    'multipart/alternative; boundary="B"': b"--B\r\nContent-Type: text/plain\r\n\r\nHallo\r\n--B--\r\n",
    'multipart/signed; protocol="application/pkcs7-signature"; boundary="B"':
        b"--B\r\nContent-Type: text/plain\r\n\r\nbyte-genau  \r\n--B\r\nContent-Type: application/pkcs7-signature\r\n\r\nAAAA\r\n--B--\r\n",
}


@pytest.fixture
def graph(monkeypatch):
    """Nachgebautes Graph; liefert die Mails, wie sie bei sendMail ankommen."""
    angekommen = []

    class Antwort:
        status_code, text = 202, ""

    class Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, content=None, **k):
            assert url.endswith("/sendMail")
            angekommen.append(base64.b64decode(content))
            return Antwort()
    monkeypatch.setattr(graph_reinject.graph_client, "_acquire_token", lambda: "tok")
    monkeypatch.setattr(graph_reinject.httpx, "Client", Client)
    monkeypatch.setattr(graph_reinject, "_sendmail_dedup", {})
    return angekommen


@pytest.mark.parametrize("typ", RUEMPFE)
def test_graph_sendmail_ohne_alte_dkim_und_arc_koepfe(graph, typ):
    kopf = (b"From: a@firma.example\r\nTo: B <b@fremd.example>\r\nSubject: x\r\nMessage-ID: <1@x>\r\n" + ALT
            + b"X-Sig-Applied: 1\r\nContent-Type: " + typ.encode())
    assert graph_reinject.send_via_graph_mime("a@firma.example", ["b@fremd.example"], kopf + b"\r\n\r\n" + RUEMPFE[typ])
    ist_kopf, ist_rumpf = graph[0].split(b"\r\n\r\n", 1)
    for weg in (b"dkim-signature", b"arc-", b"altdkim", b"altseal", b"altmsg"):
        assert weg not in ist_kopf.lower(), weg
    for bleibt in (b"From: a@firma.example", b"Message-ID: <1@x>", b"X-Sig-Applied: 1", b"Content-Type: " + typ.encode()):
        assert bleibt in ist_kopf, bleibt
    assert ist_rumpf == RUEMPFE[typ], "der Inhalt bleibt Byte für Byte gleich, sonst bräche S/MIME"


def test_ablage_im_posteingang_behaelt_die_koepfe_des_fremden_absenders(graph, monkeypatch):
    """Fremder Absender: sendMail lehnt ab, die Mail wird abgelegt. Sie verlässt Exchange nicht mehr, ihre Signatur bleibt."""
    abgelegt = []
    import smtp_submit
    monkeypatch.setattr(graph_reinject, "_post_with_429_retry", lambda *a, **k: type("A", (), {
        "status_code": 404, "text": "", "json": lambda self: {"error": {"code": "ErrorInvalidUser"}}})())
    monkeypatch.setattr(smtp_submit, "deliver_inbound", lambda *a: False)
    monkeypatch.setattr(graph_reinject, "_deliver_via_recipient_sendmail", lambda *a: False)
    monkeypatch.setattr(graph_reinject, "deliver_to_mailbox_mime", lambda v, an, roh: abgelegt.append(roh) or True)
    roh = b"From: a@fremd.example\r\nTo: b@firma.example\r\nMessage-ID: <2@x>\r\n" + ALT + b"\r\nHallo"
    assert graph_reinject.send_via_graph_mime("a@fremd.example", ["b@firma.example"], roh)
    assert abgelegt == [roh]
