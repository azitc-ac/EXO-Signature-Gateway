"""Anwendungsrechte nur für gewählte Funktionen (Klicktest 03.12.2026, M13).

Im Modus „SMTP Port 25“ ohne zentrale Abwesenheit erteilte der Assistent
trotzdem MailboxSettings.ReadWrite, Calendars.Read und IMAP.AccessAsApp.
Jetzt hängen sie an der Funktion, die sie braucht; wird sie später
eingeschaltet, meldet die Rechteprüfung das fehlende Recht.
"""
import pytest

import settings_store
import setup_wizard

MBX, CAL, IMAP = "MailboxSettings.ReadWrite", "Calendars.Read", "IMAP.AccessAsApp"


def _benoetigt(monkeypatch, **w):
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: w.get(k, d))
    specs = setup_wizard._GRAPH_PERMISSION_SPECS + setup_wizard._EXO_PERMISSION_SPECS
    return {s["name"] for s in specs if setup_wizard.benoetigt(s)}


def test_smtp_ohne_funktionen_braucht_die_drei_nicht(monkeypatch):
    b = _benoetigt(monkeypatch, REINJECT_MODE="smtp")
    assert not ({MBX, CAL, IMAP} & b), b
    assert {"Mail.Send", "User.Read.All", "Exchange.ManageAsApp"} <= b


def test_abwesenheit_braucht_postfacheinstellungen_und_kalender(monkeypatch):
    b = _benoetigt(monkeypatch, REINJECT_MODE="smtp", ABWESENHEIT_AKTIV=True)
    assert {MBX, CAL} <= b and IMAP not in b


def test_kalender_aus_dann_kein_calendars_read(monkeypatch):
    b = _benoetigt(monkeypatch, REINJECT_MODE="smtp", ABWESENHEIT_AKTIV=True,
                   OOO_CALENDAR_READ=False)
    assert MBX in b and CAL not in b


def test_notbetrieb_braucht_kalender(monkeypatch):
    assert CAL in _benoetigt(monkeypatch, REINJECT_MODE="smtp", NOTBETRIEB_AKTIV=True)


@pytest.mark.parametrize("modus, imap", [("graph", False), ("graph_plus", True)])
def test_graph_modi_brauchen_postfacheinstellungen_fuer_die_abwesenheitsantwort(
        monkeypatch, modus, imap):
    b = _benoetigt(monkeypatch, REINJECT_MODE=modus)
    assert MBX in b and (IMAP in b) is imap


def test_antrag_folgt_dem_bedarf(monkeypatch):
    """requiredResourceAccess (Antrag) aus derselben Entscheidung."""
    _benoetigt(monkeypatch, REINJECT_MODE="smtp")
    ids = {r["id"] for r in setup_wizard._graph_permissions() + setup_wizard._exo_permissions()}
    spec = {s["name"]: s["id"] for s in setup_wizard._GRAPH_PERMISSION_SPECS
            + setup_wizard._EXO_PERMISSION_SPECS}
    assert not ({spec[MBX], spec[CAL], spec[IMAP]} & ids)
