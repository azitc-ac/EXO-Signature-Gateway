"""Zustellnachweis: Jede Antwort einer Gegenstelle landet je Empfänger unter der Kennung der Mail.

Invarianten:
- `smtp_senden.senden` trägt die Schlussantwort nach dem Datenende ein (darin Exchanges InternalId), Ablehnungen je
  Empfänger mit ihrem Code, einen Abbruch nach dem Inhalt als „unklar“.
- Jeder Aufruf im Code nennt einen Weg aus `zustellnachweis.WEGE`.
- Die Warteschlange merkt sich die Kennung; die spätere Zustellung steht unter derselben.
- Der Nachweis lebt so lange wie die Zeile seiner Mail in `mail_log`.
Testdaten erfunden.
"""
import ast
import smtplib
import socket
from pathlib import Path

import pytest

import mail_audit
import mail_trace
import smtp_senden
import zustellnachweis
from smtp_helfer import neuer_controller

WURZEL = Path(__file__).resolve().parent.parent
A, B = "a@firma.example", "b@firma.example"
ROH = b"From: x@firma.example\r\nTo: a@firma.example\r\nSubject: Hallo\r\nMessage-ID: <1@firma.example>\r\n\r\nText\r\n"
K = "ab12cd34" + "0" * 24                                       # volle Kennung; im Protokoll steht ab12cd34
EXCHANGE_SCHLUSS = "2.6.0 <1@firma.example> [InternalId=1236950581249, Hostname=AM0PR01MB0001.eurprd01.prod.exchangelabs.com] Queued mail for delivery"


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "mail_audit.db")
    monkeypatch.setattr(mail_audit, "_initialised", False)
    mail_audit.init_db()
    mail_trace.setzen(K)
    yield
    mail_trace.setzen("")


def _freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def server():
    """Echter SMTP-Server (aiosmtpd): lehnt B mit 550 ab und antwortet nach DATA wie Exchange."""
    from aiosmtpd.controller import Controller

    class Annahme:
        async def handle_RCPT(self, server, session, envelope, address, rcpt_options):
            if address == B:
                return "550 5.1.10 RESOLVER.ADR.RecipientNotFound; Recipient not found by SMTP address lookup"
            envelope.rcpt_tos.append(address)
            return "250 OK"

        async def handle_DATA(self, server, session, envelope):
            return "250 " + EXCHANGE_SCHLUSS

    port = _freier_port()
    c = neuer_controller(Controller, Annahme(), hostname="127.0.0.1", port=port)
    c.start()
    yield port
    c.stop()


def test_schlussantwort_und_teilablehnung_je_empfaenger(db, server):
    with smtplib.SMTP("127.0.0.1", server, timeout=10, local_hostname="localhost") as smtp:
        abgelehnt = smtp_senden.senden(smtp, "x@firma.example", [A, B], ROH, weg="exchange_smtp")
    assert set(abgelehnt) == {B}
    zeilen = {z["empfaenger"]: z for z in zustellnachweis.fuer_kennung(K)}
    assert zeilen[A]["ergebnis"] == "uebergeben"
    assert "Queued mail for delivery" in zeilen[A]["antwort"]
    assert zeilen[A]["fremd"] == "InternalId 1236950581249"
    assert zeilen[A]["ziel"] == f"127.0.0.1:{server}"
    assert zeilen[A]["weg_text"] == "Exchange (SMTP)"
    assert zeilen[B]["ergebnis"] == "abgewiesen" and zeilen[B]["antwort"].startswith("550 ")


class _Smtp:
    def __init__(self, fehler=None):
        self.fehler = fehler

    def sendmail(self, von, rcpts, inhalt):
        raise self.fehler


def test_vorlaeufig_abgelehnt_heisst_aufgeschoben(db):
    with pytest.raises(smtplib.SMTPRecipientsRefused):
        smtp_senden.senden(_Smtp(smtplib.SMTPRecipientsRefused({A: (451, b"4.4.4 try later")})),
                           "x@firma.example", [A], ROH, weg="submit_587")
    z, = zustellnachweis.fuer_kennung(K)
    assert (z["ergebnis"], z["weg"], z["antwort"]) == ("aufgeschoben", "submit_587", "451 4.4.4 try later")


def test_data_abgelehnt_gilt_fuer_alle(db):
    with pytest.raises(smtplib.SMTPDataError):
        smtp_senden.senden(_Smtp(smtplib.SMTPDataError(554, b"5.6.11 BareLinefeedsAreIllegal")),
                           "x@firma.example", [A, B], ROH, weg="exchange_smtp")
    assert {(z["empfaenger"], z["ergebnis"]) for z in zustellnachweis.fuer_kennung(K)} == {
        (A, "abgewiesen"), (B, "abgewiesen")}


def test_abbruch_nach_dem_inhalt_ist_unklar(db):
    class Abbruch:
        def getreply(self):
            return (354, b"go ahead")

        def sendmail(self, von, rcpts, inhalt):
            self.getreply()
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")

    with pytest.raises(smtp_senden.ZustellstatusUnklar):
        smtp_senden.senden(Abbruch(), "x@firma.example", [A], ROH, weg="exchange_smtp")
    z, = zustellnachweis.fuer_kennung(K)
    assert z["ergebnis"] == "unklar"


def test_ohne_kennung_nichts(db):
    mail_trace.setzen("")
    zustellnachweis.eintragen([A], "graph", "uebergeben")
    assert zustellnachweis.fuer_kennung("") == []


def test_mail_log_traegt_kennung(db):
    mail_audit.log_event(sender="x@firma.example", recipients=[A], subject="s", message_id="<1@firma.example>",
                         action="signed")
    z, = mail_audit.query_events(limit=5)
    assert z["kennung"] == K


def test_graph_antwort_mit_request_id(db):
    class Antwort:
        status_code = 202
        headers = {"request-id": "0f1e2d3c-0000-4000-8000-000000000001"}
    zustellnachweis.graph(Antwort(), [A], "graph")
    z, = zustellnachweis.fuer_kennung(K)
    assert (z["ergebnis"], z["antwort"], z["fremd"]) == ("uebergeben", "HTTP 202",
                                                         "request-id 0f1e2d3c-0000-4000-8000-000000000001")

    class Abgelehnt:
        status_code = 403
        headers = {}
        text = ""

        def json(self):
            return {"error": {"code": "ErrorSendAsDenied"}}
    zustellnachweis.graph(Abgelehnt(), [B], "graph")
    assert zustellnachweis.fuer_kennung(K)[1]["antwort"] == "HTTP 403 ErrorSendAsDenied"


def test_frist_folgt_der_zeile_in_mail_log(db, monkeypatch):
    """Normale Mail: Nachweis geht mit ihr. Fehler (Langzeit): Nachweis bleibt, solange ihre Zeile bleibt."""
    import sqlite3
    alt = "2020-01-01T00:00:00Z"
    with sqlite3.connect(mail_audit.DB_PATH) as conn:
        conn.execute("INSERT INTO mail_log (ts, action, kennung) VALUES (?, 'signed', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa')", (alt,))
        conn.execute("INSERT INTO mail_log (ts, action, kennung) VALUES (?, 'error', 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb')", (alt,))
        for k in ("a" * 32, "b" * 32):
            conn.execute("INSERT INTO zustellung (kennung, ts, weg, ergebnis) VALUES (?, ?, 'graph', 'uebergeben')",
                         (k, alt))
    monkeypatch.setattr(mail_audit, "_cutoff_iso", lambda tage: "2020-06-01T00:00:00Z" if tage < 1000 else "2019-01-01T00:00:00Z")
    mail_audit.prune_old_events(retention_days=90, langzeit_days=1500)
    assert zustellnachweis.fuer_kennung("a" * 32) == []
    assert len(zustellnachweis.fuer_kennung("b" * 32)) == 1


def test_warteschlange_behaelt_kennung(db, tmp_path, monkeypatch):
    import held_mails
    import reinject
    monkeypatch.setattr(held_mails, "_HELD_DIR", tmp_path / "held")
    mid = held_mails.hold("x@firma.example", [A], ROH, reason="delivery_failed")
    assert zustellnachweis.fuer_kennung(K)[0]["ergebnis"] == "aufgeschoben"
    mail_trace.setzen("")                                  # später, im Takt: keine laufende Mail
    gesehen = []
    monkeypatch.setattr(reinject, "send", lambda *a, **k: gesehen.append((mail_trace.get(), mail_trace.lang())))
    held_mails.zustellen(mid)
    assert gesehen == [(K[:8], K)]


def test_jeder_smtp_aufruf_nennt_einen_bekannten_weg():
    treffer = []
    for datei in (WURZEL / "app").rglob("*.py"):
        for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Attribute)
                    and knoten.func.attr == "senden" and getattr(knoten.func.value, "id", "") == "smtp_senden"):
                weg = next((k.value for k in knoten.keywords if k.arg == "weg"), None)
                treffer.append((datei.name, getattr(weg, "value", None)))
    assert len(treffer) >= 7, treffer
    unbekannt = [t for t in treffer if t[1] not in zustellnachweis.WEGE]
    assert not unbekannt, f"Weg fehlt oder ist nicht in zustellnachweis.WEGE: {unbekannt}"


def test_jeder_weg_hat_text_und_unbekannter_wird_verworfen(db):
    zustellnachweis.eintragen([A], "erfunden", "uebergeben")
    assert zustellnachweis.fuer_kennung(K) == []
    assert all(isinstance(t, str) and t for t in zustellnachweis.WEGE.values())


def test_gleicher_anfang_ist_nicht_dieselbe_mail(db):
    """Zwei Mails mit denselben ersten 8 Zeichen (im Protokoll gleich): Jede sieht nur ihren eigenen Weg."""
    zweite = "ab12cd34" + "f" * 24
    zustellnachweis.eintragen([A], "graph", "uebergeben", antwort="HTTP 202")
    mail_trace.setzen(zweite)
    zustellnachweis.eintragen([B], "graph", "abgewiesen", antwort="HTTP 403")
    assert mail_trace.get() == "ab12cd34"
    assert [z["empfaenger"] for z in zustellnachweis.fuer_kennung(K)] == [A]
    assert [z["empfaenger"] for z in zustellnachweis.fuer_kennung(zweite)] == [B]


def test_abfrage_verlangt_die_volle_kennung(db, monkeypatch):
    import asyncio
    from fastapi import HTTPException
    from webui.routen import betrieb
    zustellnachweis.eintragen([A], "graph", "uebergeben")
    with pytest.raises(HTTPException):
        asyncio.run(betrieb.api_audit_weg(kennung="ab12cd34", _user="admin"))
    assert asyncio.run(betrieb.api_audit_weg(kennung=K, _user="admin"))["zeilen"][0]["empfaenger"] == A


def test_diagnosepaket_enthaelt_keine_serverantworten(db, monkeypatch, tmp_path):
    """Datenschutzerklärung 4.5: ins Paket kommt das Mailprotokoll, nicht der Zustellnachweis."""
    import io
    import zipfile
    import config
    import log_manager
    import settings_store
    import support_upload
    zustellnachweis.eintragen([A], "exchange_smtp", "uebergeben", ziel="mx.firma.example:25",
                              antwort="250 2.6.0 Antwort-nur-im-Nachweis-4711 Queued", fremd="InternalId 4711")
    mail_audit.log_event(sender="x@firma.example", recipients=[A], subject="s", message_id="<1@firma.example>", action="signed")
    monkeypatch.setattr(settings_store, "get_all", lambda: {"PUBLIC_HOSTNAME": "gw.firma.example"})
    monkeypatch.setattr(log_manager, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    (tmp_path / log_manager._LOG_FILENAME).write_text("INFO x\n", encoding="utf-8")
    roh, _ = support_upload.build_bundle([])
    z = zipfile.ZipFile(io.BytesIO(roh))
    alles = "\n".join(z.read(n).decode("utf-8", "replace") for n in z.namelist())
    assert K in z.read("audit_events.jsonl").decode(), "das Mailprotokoll ist drin"
    assert "Antwort-nur-im-Nachweis-4711" not in alles and "mx.firma.example" not in alles
