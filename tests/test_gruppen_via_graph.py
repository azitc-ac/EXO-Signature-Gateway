"""Modus smtp: Post an Gruppen, die nur interne Absender annehmen, geht per Graph zurück, alles andere wie bisher."""
import subprocess

import pytest

import absender_echt
import exo_gruppen
import exo_mailboxes
import graph_reinject
import reinject
import settings_store
import stats

A, TEAM, GRUPPE, B = "a@firma.example", "team@firma.example", "projekt@firma.example", "b@firma.example"


@pytest.fixture
def welt(monkeypatch):
    werte = {"REINJECT_MODE": "smtp", "IDENT_DELIVER_VIA_GRAPH": False}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: werte["REINJECT_MODE"])
    monkeypatch.setattr(exo_mailboxes, "_cache", [{"primary": A, "addresses": [A], "type": "UserMailbox"},
                                                  {"primary": B, "addresses": [B], "type": "UserMailbox"},
                                                  {"primary": TEAM, "addresses": [TEAM], "type": "SharedMailbox"}])
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    monkeypatch.setattr(exo_gruppen, "_adressen", frozenset({GRUPPE}))
    w = {"graph": [], "smtp": [], "zahl": [], "geht": True, "werte": werte}
    monkeypatch.setattr(stats, "increment", lambda k, *a: w["zahl"].append(k))
    monkeypatch.setattr(graph_reinject, "send_via_graph_mime",
                        lambda von, an, roh: w["graph"].append(list(an)) or w["geht"])
    monkeypatch.setattr(reinject, "_send_smtp", lambda von, an, roh: w["smtp"].append(list(an)))
    absender_echt.aus_exchange.set(True)
    return w


_nr = iter(range(999))


def _senden(von=A, an=(GRUPPE,), kopf_von=None):
    return reinject.send(von, list(an), (f"From: {kopf_von or von}\r\nTo: {', '.join(an)}\r\nMessage-ID: <g{next(_nr)}@x>\r\n"
                                         "Subject: x\r\n\r\nx\r\n").encode())


def test_der_ganze_teil_geht_ueber_graph(welt):
    assert _senden(an=(GRUPPE.upper(), B)) == reinject.WEG_GRAPH_MIT_KOPIE
    assert welt["graph"] == [[GRUPPE.upper(), B]] and welt["smtp"] == [] and "gruppe_graph" in welt["zahl"]


def test_ohne_gruppe_bleibt_der_smarthost(welt):
    _senden(an=(B,))
    assert welt["graph"] == [] and welt["smtp"] == [[B]] and "gruppe_smarthost" not in welt["zahl"]


def test_graph_scheitert_dann_smarthost(welt):
    welt["geht"] = False
    _senden(an=(GRUPPE, B))
    assert welt["smtp"] == [[GRUPPE, B]] and "gruppe_smarthost" in welt["zahl"] and "gruppe_graph" not in welt["zahl"]


@pytest.mark.parametrize("von, kopf", [(TEAM, None), (A, TEAM), (TEAM, A), (A, "unbekannt@firma.example")])
def test_geteiltes_postfach_bleibt_beim_smarthost(welt, von, kopf):
    _senden(von=von, kopf_von=kopf)
    assert welt["graph"] == [] and welt["smtp"] == [[GRUPPE]]


def test_nicht_aus_exchange_wird_nie_als_das_postfach_versandt(welt):
    """Gerät oder angemeldete Einlieferung mit eigener Absenderadresse: Graph gäbe ihr interne Echtheit."""
    absender_echt.aus_exchange.set(False)
    _senden()
    assert welt["graph"] == [] and welt["smtp"] == [[GRUPPE]]


def test_fremder_absender_und_abschalter(welt):
    _senden(von="x@extern.example")
    welt["werte"]["GRUPPEN_VIA_GRAPH"] = False
    _senden()
    assert welt["graph"] == [] and len(welt["smtp"]) == 2


# ── Abruf ──

@pytest.mark.parametrize("text, soll", [
    ('WARNUNG {x}\n{"gruppen":["Projekt@Firma.example","alt@firma.example"]}\n', {GRUPPE, "alt@firma.example"}),
    ('{"gruppen":[]}', set()), ('{"gruppen":"Projekt@firma.example"}', {GRUPPE}), ('{"gruppen":null}', set()),
    ("", None), ('{"gruppen":[', None)])
def test_ausgabe_lesen(text, soll):
    assert exo_gruppen._parse(text) == soll


@pytest.mark.parametrize("rc, out, bleibt", [(1, '{"gruppen":[]}', True), (0, "kaputt", True), (0, '{"gruppen":[]}', False)])
def test_gescheiterter_abruf_behaelt_den_stand(welt, monkeypatch, tmp_path, rc, out, bleibt):
    welt["werte"].update(CLIENT_ID="1", TENANT_DOMAIN="firma.example")
    datei = tmp_path / "zert"
    datei.write_text("x")
    monkeypatch.setattr(exo_mailboxes, "_AUTH_CERT_PATH", datei)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, rc, out, ""))
    assert exo_gruppen.auffrischen() is not bleibt
    assert bool(exo_gruppen.nur_intern([GRUPPE])) is bleibt


def test_takt_fragt_nur_im_modus_smtp(welt, monkeypatch):
    import scheduler
    rufe = []
    monkeypatch.setattr(exo_gruppen, "auffrischen", lambda: rufe.append(1))
    monkeypatch.setattr(scheduler, "_last_gruppen_run", scheduler._NIE)
    welt["werte"]["REINJECT_MODE"] = "graph_plus"
    scheduler._gruppen()
    assert rufe == [] and scheduler._last_gruppen_run == scheduler._NIE
    welt["werte"]["REINJECT_MODE"] = "smtp"
    scheduler._gruppen()
    assert rufe == [1] and scheduler._last_gruppen_run != scheduler._NIE


def test_tagesbericht_nennt_die_zahl_auch_bei_null(welt):
    import notification
    assert "0 von 0" in notification._eingang_rows(lambda k: 0)
    assert "2 von 3" in notification._eingang_rows(lambda k: {"gruppe_graph": 2, "gruppe_smarthost": 1}.get(k, 0))
