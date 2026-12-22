"""Fehlende Anwendungsrechte werden als Aufgabe gemeldet, Ersatzwege in Graph++ gezählt."""
import pytest

import abnahme
import berechtigungen
import settings_store
import setup_wizard

ALLE_GRAPH = {"User.Read.All", "Mail.ReadWrite", "Mail.Send", "MailboxSettings.ReadWrite"}


@pytest.fixture
def app(monkeypatch):
    werte = {"REINJECT_MODE": "smtp"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", werte.update)
    rollen = {"graph": set(ALLE_GRAPH), "exo": {"Exchange.ManageAsApp"}}
    monkeypatch.setattr(berechtigungen, "graph_rollen", lambda: rollen["graph"])
    monkeypatch.setattr(berechtigungen, "exo_rollen", lambda: rollen["exo"])
    return werte, rollen


def _fehlt():
    return [f["name"] for f in berechtigungen.fehlende()[0]]


def test_vor_der_ersten_pruefung_unbekannt_nie_gruen(app):
    assert abnahme._rechte_fehlen()["zustand"] == abnahme.UNBEKANNT


def test_moduswechsel_zeigt_die_luecke_ohne_neue_abfrage(app, monkeypatch):
    werte, _ = app
    berechtigungen.status()
    assert abnahme._rechte_fehlen()["zustand"] == abnahme.OK
    monkeypatch.setattr(berechtigungen, "exo_rollen", lambda: pytest.fail("fragt Microsoft beim Seitenaufbau"))
    werte["REINJECT_MODE"] = "graph_plus"
    p = abnahme._rechte_fehlen()
    assert p["zustand"] == abnahme.OFFEN and "IMAP.AccessAsApp" in p["befund"] and "SMTP.SendAsApp" in p["befund"]
    werte["REINJECT_MODE"] = "smtp"
    assert abnahme._rechte_fehlen()["zustand"] == abnahme.OK


def test_nach_dem_erteilen_verschwindet_die_aufgabe(app):
    werte, rollen = app
    werte["REINJECT_MODE"] = "graph_plus"
    berechtigungen.status()
    assert _fehlt() == ["IMAP.AccessAsApp", "SMTP.SendAsApp"]
    rollen["exo"] = {"Exchange.ManageAsApp", "IMAP.AccessAsApp", "SMTP.SendAsApp"}
    berechtigungen.status()
    assert _fehlt() == []


def test_ohne_token_bleibt_der_letzte_stand(app):
    werte, rollen = app
    werte["REINJECT_MODE"] = "graph_plus"
    berechtigungen.status()
    rollen["graph"] = rollen["exo"] = None
    berechtigungen.status()
    assert _fehlt() == ["IMAP.AccessAsApp", "SMTP.SendAsApp"]


def test_teilabfrage_merkt_nichts(app):
    werte, _ = app
    berechtigungen.status(["Mail.Send"])
    assert berechtigungen.STAND not in werte


def test_unveraenderter_stand_schreibt_hoechstens_einmal_am_tag(app, monkeypatch):
    berechtigungen.status()
    monkeypatch.setattr(settings_store, "force_update", lambda d: pytest.fail("schreibt ohne Änderung"))
    berechtigungen.status()


def test_zweite_anwendung_ersetzt_das_recht(app):
    werte, _ = app
    werte["REINJECT_MODE"] = "graph_plus"
    assert setup_wizard.sendas_noetig()
    werte["SMTP_SUBMIT_CLIENT_ID"] = "11111111-1111-1111-1111-111111111111"
    assert not setup_wizard.sendas_noetig()


# ── Ersatzwege ──

@pytest.fixture
def weg(app, monkeypatch):
    import exo_mailboxes
    import graph_reinject
    import reinject
    import smtp_submit
    import stats
    werte, _ = app
    werte["REINJECT_MODE"] = "graph_plus"
    zaehler, geht = {}, {"imap": True, "587": True}
    monkeypatch.setattr(stats, "increment", lambda k: zaehler.__setitem__(k, zaehler.get(k, 0) + 1))
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: {"a@firma.example", "b@firma.example"})
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda x: False)
    monkeypatch.setattr(smtp_submit, "deliver_inbound_imap", lambda *a: geht["imap"])
    monkeypatch.setattr(smtp_submit, "deliver_outbound_as_sender", lambda *a: geht["587"])
    for n in ("send_via_graph", "send_via_graph_mime"):
        monkeypatch.setattr(graph_reinject, n, lambda *a, **k: True)
    monkeypatch.setattr(reinject, "_handle_mixed_fork", lambda *a: True)
    nr = iter(range(99))

    def senden(von, an, kopf_an):
        reinject.send(von, [an], (f"From: {von}\r\nTo: {', '.join(kopf_an)}\r\nMessage-ID: <r{next(nr)}@{id(nr)}>\r\n"
                                  "Subject: x\r\nContent-Type: text/plain\r\n\r\nx\r\n").encode())
    return zaehler, geht, senden


def test_eingang_ueber_ersatzweg_wird_gezaehlt(weg):
    zaehler, geht, senden = weg
    senden("x@extern.example", "a@firma.example", ["a@firma.example"])
    assert zaehler.get("eingang_imap") == 1 and "eingang_ersatzweg" not in zaehler
    geht["imap"] = False
    senden("x@extern.example", "a@firma.example", ["a@firma.example"])
    assert zaehler["eingang_ersatzweg"] == 1


def test_gemischte_empfaenger_ueber_587_oder_ersatzweg(weg):
    zaehler, geht, senden = weg
    senden("a@firma.example", "b@firma.example", ["b@firma.example", "x@extern.example"])
    assert zaehler["gemischt_587"] == 1 and "gemischt_ersatzweg" not in zaehler
    geht["587"] = False
    senden("a@firma.example", "b@firma.example", ["b@firma.example", "x@extern.example"])
    assert zaehler["gemischt_ersatzweg"] == 1


def test_tagesbericht_nennt_die_zahlen_auch_bei_null(app):
    import inspect

    import notification
    werte, _ = app
    name = next(n for n, f in inspect.getmembers(notification, inspect.isfunction)
                if "Eingang über Ersatzweg" in inspect.getsource(f) and len(inspect.signature(f).parameters) == 1)
    zeilen = getattr(notification, name)
    werte["REINJECT_MODE"] = "graph_plus"
    text = zeilen(lambda k: {"eingang_imap": 7}.get(k, 0))
    assert "0 von 7" in text and "0 von 0" in text
    werte["REINJECT_MODE"] = "smtp"
    assert "Ersatzweg" not in zeilen(lambda k: 0)
