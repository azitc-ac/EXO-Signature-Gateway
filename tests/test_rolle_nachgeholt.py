"""Eine eben erteilte Rolle wirkt, sobald Entra sie in neue Tokens einträgt, nicht erst nach Ablauf des alten.

Entra braucht dafür einige Minuten. Holt der Betrieb in dieser Zeit ein Token, fehlt die Rolle darin, und MSAL behält es bis zu
90 Minuten. Der Nachbau hier hält sich an diesen Verzug.
"""
import base64
import imaplib
import json
import smtplib

import pytest

import berechtigungen
import exo_mailboxes
import graph_client
import smtp_submit


def _token(*rollen):
    return "k." + base64.urlsafe_b64encode(json.dumps({"roles": list(rollen)}).encode()).decode().rstrip("=") + ".s"


@pytest.fixture
def entra(monkeypatch):
    """`neu` ist, was Entra gerade ausstellt; `cache`, was der Betrieb benutzt."""
    stand = {"neu": _token("Exchange.ManageAsApp"), "cache": None, "frisch": 0, "uhr": 1000.0}

    def betrieb(_scopes=None):
        stand["cache"] = stand["cache"] or stand["neu"]
        return {"access_token": stand["cache"]}

    def frisch(_scope):
        stand["frisch"] += 1
        return stand["neu"]
    monkeypatch.setattr(graph_client, "app_token_ergebnis", betrieb)
    monkeypatch.setattr(graph_client, "cache_token", lambda _s=None: stand["cache"])
    monkeypatch.setattr(graph_client, "frisches_app_token", frisch)
    monkeypatch.setattr(graph_client, "reset_msal_app", lambda: stand.update(cache=None))
    monkeypatch.setattr(berechtigungen, "_zuletzt_nachgefragt", {})
    monkeypatch.setattr(berechtigungen.time, "monotonic", lambda: stand["uhr"])
    monkeypatch.setattr(smtp_submit.settings_store, "get", lambda k, d=None: d)
    return stand


@pytest.fixture
def port587(monkeypatch):
    """Exchange: nimmt nur ein Token an, das SMTP.SendAsApp trägt."""
    gesendet = []

    class Smtp:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def starttls(self, **k): pass

        def auth(self, _art, antwort, **k):
            if "SMTP.SendAsApp" not in (berechtigungen.token_rollen(antwort().split("Bearer ")[1].split("\x01")[0]) or set()):
                raise smtplib.SMTPAuthenticationError(535, b"5.7.3 Authentication unsuccessful")
    monkeypatch.setattr(smtp_submit.smtplib, "SMTP", Smtp)
    monkeypatch.setattr(smtp_submit.smtp_senden, "senden", lambda s, von, an, roh, **k: gesendet.append(an))
    return gesendet


def _senden():
    return smtp_submit.deliver_outbound_as_sender("a@firma.example", ["b@extern.example"], b"Subject: x\r\n\r\nx\r\n")


def test_rolle_wirkt_sobald_entra_sie_ausstellt(entra, port587):
    assert not _senden() and port587 == [], "Entra kennt die Rolle noch nicht"
    entra["neu"] = _token("Exchange.ManageAsApp", "SMTP.SendAsApp")
    entra["uhr"] += berechtigungen.NACHFRAGE_ABSTAND_S
    assert _senden(), "das Token ohne Rolle darf nicht bis zum Ablauf im Einsatz bleiben"
    assert port587 == [["b@extern.example"]], "genau einmal gesendet"
    frisch = entra["frisch"]
    assert _senden() and entra["frisch"] == frisch, "danach ohne weitere Nachfrage"


def test_fehlt_die_rolle_wird_hoechstens_einmal_je_minute_nachgefragt(entra, port587):
    for _ in range(20):
        assert not _senden()
    assert entra["frisch"] == 1


def test_ablehnung_trotz_rolle_wird_nicht_wiederholt(entra, monkeypatch, port587):
    """Dann liegt es an Exchange (Verteilung, Postfach), ein neues Token hilft nicht."""
    entra["cache"] = _token("SMTP.SendAsApp")
    versuche = []

    def nein(self, *a, **k):
        versuche.append(1)
        raise smtplib.SMTPAuthenticationError(535, b"5.7.3")
    monkeypatch.setattr(smtp_submit.smtplib.SMTP, "auth", nein)
    assert not _senden() and versuche == [1] and entra["frisch"] == 0


def test_imap_ablage_ebenso(entra, monkeypatch):
    abgelegt = []

    class Imap:
        def __init__(self, *a, **k): pass

        def authenticate(self, _art, antwort):
            if "IMAP.AccessAsApp" not in berechtigungen.token_rollen(antwort(b"").decode().split("Bearer ")[1].split("\x01")[0]):
                raise imaplib.IMAP4.error("AUTHENTICATE failed")

        def append(self, *a):
            abgelegt.append(a)
            return "OK", []

        def logout(self): pass
    monkeypatch.setattr(smtp_submit.imaplib, "IMAP4_SSL", Imap)
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: {"b@firma.example"})
    ablegen = lambda: smtp_submit.deliver_inbound_imap("b@firma.example", b"Subject: x\r\n\r\nx\r\n")   # noqa: E731
    assert not ablegen()
    entra["neu"] = _token("IMAP.AccessAsApp")
    entra["uhr"] += berechtigungen.NACHFRAGE_ABSTAND_S
    assert ablegen() and len(abgelegt) == 1
