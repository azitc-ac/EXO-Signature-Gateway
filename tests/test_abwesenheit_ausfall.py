"""Lokale Exchange (EWS) nicht erreichbar: EIN Zustand „übersprungen“, nicht N Postfach-Fehler.

Die Ausfallsperre von ews_onprem meldet, dass die ANBINDUNG nicht erreichbar ist. Im Abwesenheits-Abgleich zählte jedes
betroffene Postfach als Fehler; der Betreiber sah „N Fehler“ statt der einen Ursache. Jetzt zählt der Lauf sie als
„übersprungen“, das Protokoll nennt die Ursache einmal, Dashboard und Tagesbericht zeigen sie mit der Zahl."""
from __future__ import annotations

import asyncio
import logging

import abwesenheit
import graph_client
import settings_store
import signature_engine
from graph_client import UserData


def _lauf(c):
    return asyncio.run(c)


def test_ausfall_der_anbindung_ist_status_ausfall(monkeypatch):
    import ews_onprem

    def kaputt(upn):
        raise ews_onprem.EwsFehler("verbindung", "Exchange nicht erreichbar")
    monkeypatch.setattr(ews_onprem, "oof_lesen", kaputt)
    assert _lauf(abwesenheit._ews_get("a@firma.example")) == ("ausfall", None)


def test_fehler_eines_postfachs_bleibt_fehler(monkeypatch):
    import ews_onprem

    def kaputt(upn):
        raise ews_onprem.EwsFehler("ErrorItemNotFound", "nur dieses Postfach")
    monkeypatch.setattr(ews_onprem, "oof_lesen", kaputt)
    assert _lauf(abwesenheit._ews_get("a@firma.example")) == ("fehler", None)


def _poll(monkeypatch, status):
    async def fake_get(upn, token):
        return status(upn), {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}

    async def fake_patch(upn, token, setting, html, **kw):
        return {"internalReplyMessage": html, "externalReplyMessage": html}

    async def fake_user(upn):
        return UserData(displayName="E", custom={})

    async def fake_token():
        return "TOK"
    letzte = {}
    monkeypatch.setattr(abwesenheit, "_aktive_postfaecher",
                        lambda cfg: [(f"{n}@firma.example", {}) for n in "abcd"])
    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "_patch_setting", fake_patch)
    monkeypatch.setattr(graph_client, "get_user", fake_user)
    monkeypatch.setattr(graph_client, "_acquire_token_async", fake_token)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, extra=None: ("<p>OOF</p>", "OOF"))
    monkeypatch.setattr(abwesenheit, "_state_speichern", lambda st: None)
    monkeypatch.setattr(abwesenheit, "_persist_last", lambda s, *a: letzte.update(s))
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda u: False)
    async def ohne_buendel(*_a, **_k):
        return {}                                        # nichts vorab gelesen, wie bei einem gescheiterten Bündel
    monkeypatch.setattr(abwesenheit, "_batch_lesen", ohne_buendel)
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {
        "OOO_ENABLED": True, "ABWESENHEIT_AKTIV": True, "MAILBOX_CONFIG": {"x": 1}, "OOO_CALENDAR_AUTO": False}.get(k, d))
    return letzte


def test_lauf_zaehlt_uebersprungen_statt_fehler_und_meldet_einmal(monkeypatch, caplog):
    letzte = _poll(monkeypatch, lambda u: "ausfall" if u[0] in "bc" else "ok")
    with caplog.at_level(logging.INFO):
        r = _lauf(abwesenheit.poll_alle())
    assert r["uebersprungen"] == 2 and r["fehler"] == 0 and letzte["uebersprungen"] == 2
    meldungen = [m for m in caplog.messages if "On-Prem-Exchange nicht erreichbar" in m]
    assert meldungen == ["OOO: On-Prem-Exchange nicht erreichbar (Verbindung/TLS/ausgelastet), "
                         "2 von 4 Postfächern übersprungen"]


def test_echter_fehler_bleibt_fehler(monkeypatch):
    _poll(monkeypatch, lambda u: "fehler" if u[0] == "a" else "ok")
    r = _lauf(abwesenheit.poll_alle())
    assert r["fehler"] == 1 and r["uebersprungen"] == 0


def test_dauer_in_der_abschlusszeile_hat_eine_nachkommastelle(monkeypatch, caplog):
    _poll(monkeypatch, lambda u: "ok")
    with caplog.at_level(logging.INFO):
        _lauf(abwesenheit.poll_alle())
    zeile = [m for m in caplog.messages if m.startswith("OOO-Poll: von")][0]
    import re
    assert re.search(r"\(\d+\.\d s, \d+× gedrosselt\)", zeile), zeile
    assert "0 übersprungen" in zeile


def test_dashboard_und_tagesbericht_zeigen_uebersprungene():
    """Die Zahl erreicht beide Anzeigen: Übersicht (Route liefert den Schlüssel, Vorlage zeigt ihn) und Tagesbericht."""
    from pathlib import Path

    from hilfen import webui_quelltext
    w = Path(__file__).resolve().parent.parent / "app"
    assert '"uebersprungen": _ol.get("uebersprungen", 0)' in webui_quelltext()
    assert "ooo_status.uebersprungen" in (w / "webui" / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert '_ol.get("uebersprungen", 0)' in (w / "notification.py").read_text(encoding="utf-8")


def test_ursache_anmeldung_nennt_die_handlung(monkeypatch, caplog):
    """Falsche Zugangsdaten sind etwas anderes als ein Netzausfall: die Meldung sagt, was der Admin tun muss."""
    import ews_onprem

    def abgelehnt(upn):
        raise ews_onprem.EwsFehler("anmeldung", "401")
    monkeypatch.setattr(ews_onprem, "oof_lesen", abgelehnt)
    letzte = _poll(monkeypatch, lambda u: "ok")

    async def ews_status(upn, token):
        st, _ = await abwesenheit._ews_get(upn)
        return st, {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}
    monkeypatch.setattr(abwesenheit, "_get_setting", ews_status)
    with caplog.at_level(logging.INFO):
        r = _lauf(abwesenheit.poll_alle())
    assert r["uebersprungen"] == 4 and letzte["uebersprungen_code"] == "anmeldung"
    assert any("Anmeldung abgelehnt (Zugangsdaten prüfen), 4 von 4 Postfächern übersprungen" in m
               for m in caplog.messages)


def test_ausfall_text_je_ursache():
    assert "Zugangsdaten prüfen" in abwesenheit.ausfall_text("anmeldung")
    for code in ("verbindung", "tls", "ErrorServerBusy", None):
        assert "nicht erreichbar" in abwesenheit.ausfall_text(code)
