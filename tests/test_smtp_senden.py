"""Teilablehnung beim SMTP-Einliefern: kein Empfänger geht still verloren.

`smtplib.sendmail()` wirft nur, wenn ALLE Empfänger abgelehnt werden; bei Teilablehnung gibt es ein
Wörterbuch der abgelehnten zurück, die Mail geht an die übrigen. Wer den Rückgabewert verwirft,
verliert die abgelehnten Empfänger still. Testdaten erfunden.

Invariante: Jeder abgelehnte Empfänger hat ein Ergebnis — 5xx „abgewiesen“ (Audit je Empfänger,
genau eine Meldung je Mail, nie an leeren Absender oder automatische Post), 4xx Warteschlange.
"""
import ast
import re
from pathlib import Path

import pytest

import reinject
import smtp_senden

WURZEL = Path(__file__).resolve().parent.parent
A, B, C = "a@firma.example", "b@firma.example", "c@firma.example"
ROH = b"From: x@firma.example\r\nTo: a@firma.example\r\nSubject: Hallo\r\nMessage-ID: <1@firma.example>\r\n\r\nText\r\n"


class _Smtp:
    """Wie smtplib.SMTP.sendmail: liefert das Wörterbuch der abgelehnten, wirft nur bei ALLEN."""
    def __init__(self, abgelehnt):
        self.abgelehnt = abgelehnt
        self.gesendet = []

    def sendmail(self, von, rcpts, inhalt):
        import smtplib
        self.gesendet.append(list(rcpts))
        if len(self.abgelehnt) == len(rcpts):
            raise smtplib.SMTPRecipientsRefused(self.abgelehnt)
        return dict(self.abgelehnt)


@pytest.fixture
def lauf(monkeypatch):
    erg = {"audit": [], "ndr": [], "hold": []}
    import mail_audit
    import handler
    import held_mails
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: erg["audit"].append(kw))
    monkeypatch.setattr(handler, "_send_ndr", lambda s, m=None, override_body=None, abgelehnt=None:
                        erg["ndr"].append((s, abgelehnt)))
    monkeypatch.setattr(held_mails, "hold", lambda s, r, c, reason="": erg["hold"].append(list(r)) or "id1")
    monkeypatch.setattr(held_mails, "merke_zugestellt", lambda *a, **k: None)
    monkeypatch.setattr(reinject, "_notfall_ausgerufen", lambda: False)

    def zustellen(abgelehnt, rcpts=(A, B, C)):
        smtp = _Smtp(abgelehnt)
        monkeypatch.setattr(reinject, "_senden",
                            lambda f, r, c, *a, **k: smtp_senden.senden(smtp, f, r, c) and None)
        reinject.send("absender@firma.example", list(rcpts), ROH)
        erg["smtp"] = smtp
    erg["zustellen"] = zustellen
    return erg


def test_helfer_liefert_abgelehnte_normalisiert():
    ab = smtp_senden.senden(_Smtp({"B@Firma.example": (550, b"no such user")}),
                            "x@firma.example", [A, "B@Firma.example"], ROH)
    assert ab == {"b@firma.example": (550, "no such user")}


def test_endgueltig_abgelehnt_audit_je_empfaenger_und_eine_meldung(lauf):
    lauf["zustellen"]({B: (550, b"unknown"), C: (553, b"bad mailbox")})
    assert [z["recipients"] for z in lauf["audit"]] == [[B], [C]]
    assert {z["action"] for z in lauf["audit"]} == {"abgewiesen"}
    (absender, ab), = lauf["ndr"]                        # genau EINE Meldung für beide
    assert absender == "absender@firma.example" and set(ab) == {B, C}
    assert lauf["hold"] == []
    assert set(reinject.zuletzt_abgewiesen()) == {B, C}


def test_vorlaeufig_abgelehnt_nur_diese_in_die_warteschlange(lauf):
    lauf["zustellen"]({B: (450, b"try later")})
    assert lauf["hold"] == [[B]]                          # nur B, nicht A und C
    assert lauf["ndr"] == [] and lauf["audit"] == []
    assert reinject.zuletzt_eingereiht() is True and reinject.zuletzt_abgewiesen() == {}


def test_gemischt_4xx_und_5xx(lauf):
    lauf["zustellen"]({B: (450, b"later"), C: (550, b"no")})
    assert lauf["hold"] == [[B]] and [z["recipients"] for z in lauf["audit"]] == [[C]]
    assert len(lauf["ndr"]) == 1


def test_alle_angenommen_kein_ergebnis_ausser_zustellung(lauf):
    lauf["zustellen"]({})
    assert lauf["audit"] == [] and lauf["ndr"] == [] and lauf["hold"] == []
    assert reinject.zuletzt_abgewiesen() == {}


@pytest.mark.parametrize("absender,extra", [("", ""), ("<>", ""), ("x@firma.example", "Auto-Submitted: auto-replied\r\n")])
def test_keine_meldung_an_leeren_absender_oder_automatische_post(lauf, monkeypatch, absender, extra):
    smtp = _Smtp({B: (550, b"no")})
    monkeypatch.setattr(reinject, "_senden", lambda f, r, c, *a, **k: smtp_senden.senden(smtp, f, r, c) and None)
    reinject.send(absender, [A, B], extra.encode() + ROH)
    assert lauf["ndr"] == []                              # keine Meldung
    assert [z["recipients"] for z in lauf["audit"]] == [[B]]   # aber das Ergebnis steht im Audit


def test_meldung_ist_multipart_report(monkeypatch):
    import email
    import handler
    import intern
    monkeypatch.setattr(intern, "_postfaecher", lambda: {"absender@firma.example"})
    monkeypatch.setattr(intern, "_domaenen", lambda: {"firma.example"})
    gesendet = []
    import reinject as _r
    orig = _r.umgeleitet
    _r.umgeleitet = lambda: True
    real = _r.send
    _r.send = lambda von, an, roh, *a, **k: gesendet.append(roh)
    try:
        handler._send_ndr("absender@firma.example", None, abgelehnt={B: (550, "unknown")})
    finally:
        _r.umgeleitet, _r.send = orig, real
    msg = email.message_from_bytes(gesendet[0])
    assert msg.get_content_type() == "multipart/report" and msg.get_param("report-type") == "delivery-status"
    teile = [p.get_content_type() for p in msg.get_payload()]
    assert teile == ["text/plain", "message/delivery-status"]
    assert "Final-Recipient: rfc822; b@firma.example" in msg.get_payload()[1].as_string()


# ── Struktur: kein nacktes `.sendmail(` mehr ─────────────────────────────────

# Einzelempfänger-Aufrufe: eine Teilablehnung ist unmöglich (alle abgelehnt = Ausnahme, wird gefangen).
EINZELEMPFAENGER = {
    "acme_state.py": "ein Empfänger (Antwort an die CA)",
    "webui/app.py": "ein Empfänger (Testmail)",
    "handler.py": "ein Empfänger (Meldung an den Absender)",
}


def test_kein_nacktes_sendmail_ausser_einzelempfaenger():
    treffer = []
    for f in sorted((WURZEL / "app").rglob("*.py")):
        rel = str(f.relative_to(WURZEL / "app"))
        if rel == "smtp_senden.py":
            continue
        baum = ast.parse(f.read_text(encoding="utf-8"))
        for n in ast.walk(baum):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "sendmail":
                if rel not in EINZELEMPFAENGER:
                    treffer.append(f"{rel}:{n.lineno}")
    assert not treffer, f"smtp.sendmail() ohne Auswertung — smtp_senden.senden() nutzen: {treffer}"


def test_mehrempfaenger_stellen_nutzen_den_helfer():
    for datei, mindestens in (("reinject.py", 3), ("smtp_submit.py", 2)):
        text = (WURZEL / "app" / datei).read_text(encoding="utf-8")
        assert len(re.findall(r"smtp_senden\.senden\(", text)) >= mindestens, datei


# ── Zustellstatus: vor DATA / nach DATA / unklar ────────────────────────────

class _SmtpAbbruch:
    """Verbindung bricht ab: `wann` = 'vor_daten' (vor der Antwort 354) oder 'nach_inhalt'
    (Inhalt gesendet, Schlussantwort fehlt)."""
    def __init__(self, wann):
        self.wann = wann
        self.gesendet = 0

    def getreply(self):
        return (354, b"go ahead")

    def sendmail(self, von, rcpts, inhalt):
        import smtplib
        self.gesendet += 1
        if self.wann == "vor_daten":
            raise smtplib.SMTPServerDisconnected("Verbindung vor DATA getrennt")
        self.getreply()                      # Antwort 354: Inhalt geht jetzt hinaus
        raise smtplib.SMTPServerDisconnected("Verbindung nach Inhalt getrennt")


@pytest.fixture
def abbruch(monkeypatch):
    erg = {"hold": [], "audit": []}
    import held_mails
    import mail_audit
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: erg["audit"].append(kw))
    monkeypatch.setattr(held_mails, "hold",
                        lambda s, r, c, reason="": erg["hold"].append((list(r), reason)) or "id1")
    monkeypatch.setattr(reinject, "_notfall_ausgerufen", lambda: False)

    def los(wann):
        smtp = _SmtpAbbruch(wann)
        monkeypatch.setattr(reinject, "_senden", lambda f, r, c, *a, **k: smtp_senden.senden(smtp, f, r, c))
        reinject.send("absender@firma.example", [A, B], ROH)
        erg["smtp"] = smtp
    erg["los"] = los
    return erg


def test_abbruch_nach_dem_inhalt_haelt_zurueck_mit_eigenem_grund(abbruch):
    abbruch["los"]("nach_inhalt")
    assert abbruch["hold"] == [([A, B], "zustellstatus_unklar")]
    assert abbruch["smtp"].gesendet == 1                 # kein zweiter Versuch


def test_abbruch_vor_daten_bleibt_zustellfehler_mit_wiederholung(abbruch):
    abbruch["los"]("vor_daten")
    assert abbruch["hold"] == [([A, B], "delivery_failed")]


def test_unklar_wird_gezaehlt_und_die_ausnahme_ist_keine_smtp_ausnahme():
    import smtplib
    assert not issubclass(smtp_senden.ZustellstatusUnklar, smtplib.SMTPException)


def test_zweige_mit_ausweichweg_lassen_unklar_durch():
    """smtp_submit darf bei unklarem Zustellstatus nie auf den nächsten Weg (Graph) ausweichen."""
    quelle = (WURZEL / "app" / "smtp_submit.py").read_text(encoding="utf-8")
    assert quelle.count("except smtp_senden.ZustellstatusUnklar:") >= 2
