"""Verweigert Exchange lokal dem EWS-Dienstkonto Postfächer, entsteht eine Aufgabe.

ErrorImpersonateUserDenied gehört nicht nur in die Prüfung des einzelnen
Postfachs, sondern in eine Aufgabe. Das Gateway kann den Management Scope nicht selbst erweitern; die
Aufgabe nennt den Weg und die betroffenen Postfächer.
"""
import asyncio

import pytest

import abnahme
import aufgaben
import ews_onprem
import health_check
import settings_store
import gesundheit_store


@pytest.fixture
def werte(monkeypatch):
    w = {"EWS_ONPREM_URL": "https://exchange.firma.at/EWS/Exchange.asmx",
         "ABWESENHEIT_AKTIV": True, 
         "HYBRID_POSTFAECHER": True}   # ohne Haken entfallen alle EWS-Aufgaben (abnahme._ohne_hybrid)
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w[k] if k in w else alt(k, *a, **kw))
    monkeypatch.setattr(aufgaben, "_eingerichtet", lambda: True)
    monkeypatch.setattr(health_check, "_alt_check", lambda e, n: None)
    aufgaben.vergessen()
    return w


def _pruefe(monkeypatch, code):
    monkeypatch.setattr(ews_onprem, "verbindung_testen",
                        lambda e: {"ok": code is None, "code": code or "", "detail": "x"})
    return asyncio.run(health_check._check_ews_zugriff("max@firma.at"))


def _offen():
    aufgaben.vergessen()
    return any(a["kennung"] == "ews-bereich" for a in aufgaben.offene())


def test_ablehnung_wird_aufgabe(werte, monkeypatch):
    r = _pruefe(monkeypatch, "ErrorImpersonateUserDenied")
    assert r["ews_code"] == "ErrorImpersonateUserDenied"
    gesundheit_store.ersetzen({"max@firma.at": {"checks": {"abwesenheit": r}}})
    p = abnahme._ews_bereich()
    assert p["zustand"] == abnahme.OFFEN and "max@firma.at" in p["befund"]
    assert "Scope" in p["zu_tun"]
    assert _offen()


def test_andere_fehler_keine_aufgabe(werte, monkeypatch):
    r = _pruefe(monkeypatch, "ErrorMailboxMoveInProgress")
    assert "ews_code" not in r
    gesundheit_store.ersetzen({"max@firma.at": {"checks": {"abwesenheit": r}}})
    assert abnahme._ews_bereich()["zustand"] == abnahme.OK
    assert not _offen()


def test_ohne_ews_entfaellt(werte):
    werte["EWS_ONPREM_URL"] = ""
    assert abnahme._ews_bereich()["zustand"] == abnahme.ENTFAELLT


def test_fehlende_rolle_nennt_rolle(werte, monkeypatch):
    r = _pruefe(monkeypatch, "ErrorImpersonationDenied")
    gesundheit_store.ersetzen({"max@firma.at": {"checks": {"abwesenheit": r}}})
    assert "ApplicationImpersonation" in abnahme._ews_bereich()["zu_tun"]


def test_einzahl_und_mehrzahl(werte, monkeypatch):
    r = _pruefe(monkeypatch, "ErrorImpersonateUserDenied")
    gesundheit_store.ersetzen({"max@firma.at": {"checks": {"abwesenheit": r}}})
    p = abnahme._ews_bereich()
    assert "das Postfach max@firma.at" in p["befund"] and "Postfach/" not in p["befund"]
    assert p["zu_tun"].startswith("Dieses Postfach liegt")
    gesundheit_store.schreiben({"erika@firma.at": {"checks": {"postfach_lesen": dict(r)}}})
    p = abnahme._ews_bereich()
    assert "2 Postfächer" in p["befund"] and p["zu_tun"].startswith("Diese Postfächer liegen")
