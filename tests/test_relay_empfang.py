"""Relay-Seite: Wer liefert im Klartext, wer nach außen, wer wird abgelehnt? Als Zahl je Gerät und Login.

Geprüft am echten Handler: gezählt wird an der Einlieferung, nicht erst in der Oberfläche.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import handler
import mail_audit
import relay_hosts
import relay_stats
import smtp_relay
from test_zusatz_ohne_signatur import _Umschlag, anlage  # noqa: F401

VON, INNEN, AUSSEN, IP = "scanner@firma.example", "max@firma.example", "kunde@extern.example", "10.99.0.7"
ROH = (f"From: {VON}\r\nTo: {INNEN}\r\nSubject: Scan\r\nMessage-ID: <s1@firma.example>\r\n\r\nHallo\r\n").encode()


@pytest.fixture
def relay(anlage, tmp_path, monkeypatch):                                            # noqa: F811
    import exo_mailboxes
    monkeypatch.setattr(relay_stats, "DB_PATH", tmp_path / "relay_stats.db")
    monkeypatch.setattr(relay_hosts, "DB_PATH", tmp_path / "relay_hosts.db")
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: {VON, INNEN})
    monkeypatch.setattr(smtp_relay, "ist_relay_quelle", lambda ip: ip == IP)
    monkeypatch.setattr(smtp_relay, "_eigene_domaenen", lambda: {"firma.example"})
    anlage.update(SMTP_RELAY_ENABLED=True, REINJECT_MODE="smtp", MAILBOX_CONFIG={})
    relay_hosts.speichern(IP, extern=True)
    protokoll = []
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: protokoll.append(kw))

    def einliefern(an, tls, login=None):
        sitzung = SimpleNamespace(peer=(IP, 1), ssl=object() if tls else None, host_name="x", authenticated=bool(login),
                                  auth_data=login)
        u = _Umschlag(ROH)
        u.mail_from, u.rcpt_tos = VON, an
        return str(asyncio.run(handler.SignatureHandler().handle_DATA(None, sitzung, u)))
    einliefern.protokoll = protokoll
    return einliefern


def test_je_geraet_gezaehlt(relay):
    assert relay([INNEN], True).startswith("250")
    assert relay([INNEN, AUSSEN], False).startswith("250")
    relay_hosts.speichern(IP, extern=False)
    assert relay([AUSSEN], False).startswith("550")
    e = relay_stats.empfang(30)
    assert e["geraete"][IP] == {"tls": 1, "klartext": 1, "intern": 1, "extern": 1, "abgelehnt": 1} == e["gesamt"]
    assert [p["tls"] for p in relay.protokoll if p.get("relay_ip")] == [True, False, False]


def test_login_zaehlt_mit_ohne_die_summe_zu_verdoppeln(relay):
    relay_stats.merke(IP, VON, [AUSSEN], 10, identitaet="ERP", tls=True, extern=True)
    relay_stats.merke_abgelehnt(IP, "erp")
    e = relay_stats.empfang(30)
    assert e["logins"]["erp"] == {"tls": 1, "klartext": 0, "intern": 0, "extern": 1, "abgelehnt": 1} == e["gesamt"]


def test_unbekannte_postfachliste_wird_nicht_als_extern_gezaehlt(relay, monkeypatch):
    import exo_mailboxes
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: set())
    assert relay_stats.geht_nach_aussen([INNEN]) is None
    relay_stats.merke(IP, tls=False, extern=None)
    assert relay_stats.empfang(30)["gesamt"] == {"tls": 0, "klartext": 1, "intern": 0, "extern": 0, "abgelehnt": 0}


def test_fruehere_tage_gelten_als_nicht_erfasst(relay, monkeypatch):
    assert relay_stats.empfang(30)["erfasst_seit"] == ""
    relay_stats.merke(IP, VON, [INNEN], 10)                      # wie vor der Einführung: ohne Angabe
    assert relay_stats.empfang(30)["geraete"] == {} and relay_stats.statistik(30)["gesamt_anzahl"] == 1
    alt = datetime.now(timezone.utc) - timedelta(days=60)
    monkeypatch.setattr(relay_stats, "_jetzt", lambda: alt)
    relay_stats.merke(IP, tls=True, extern=False)
    monkeypatch.undo()


def test_zeitraum_und_aufraeumen(relay, monkeypatch):
    jetzt = datetime.now(timezone.utc)
    monkeypatch.setattr(relay_stats, "_jetzt", lambda: jetzt - timedelta(days=60))
    relay_stats.merke(IP, tls=True, extern=False)
    monkeypatch.setattr(relay_stats, "_jetzt", lambda: jetzt)
    assert relay_stats.empfang(30)["geraete"] == {} and relay_stats.empfang(90)["gesamt"]["tls"] == 1
    assert relay_stats.empfang(30)["erfasst_seit"] == (jetzt - timedelta(days=60)).strftime("%Y-%m-%d")
    relay_stats.aufraeumen(tage=30)
    assert relay_stats.empfang(360)["gesamt"]["tls"] == 0


def test_protokoll_bestand_bekommt_die_spalte(tmp_path, monkeypatch):
    import sqlite3
    p = tmp_path / "mail_audit.db"
    with sqlite3.connect(p) as c:
        c.execute("CREATE TABLE mail_log (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, sender TEXT, recipients TEXT, subject TEXT, "
                  "message_id TEXT, action TEXT, size_bytes INTEGER, processing_ms INTEGER, error TEXT, relay_ip TEXT, relay_id TEXT)")
        c.execute("INSERT INTO mail_log (ts, action, relay_ip) VALUES ('2026-01-01T00:00:00Z', 'signed', '10.99.0.7')")
    monkeypatch.setattr(mail_audit, "DB_PATH", p)
    mail_audit.init_db()
    for tls in (True, False, None):
        mail_audit.log_event(sender=VON, recipients=[INNEN], subject="", message_id="", action="signed", relay_ip=IP, tls=tls)
    assert sorted(str(z["tls"]) for z in mail_audit.query_events(nur_relay=True)) == ["0", "1", "None", "None"]
