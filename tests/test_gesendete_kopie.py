"""Gibt das Gateway eine Mail per Graph zurück, bleibt beim Absender genau EINE gesendete Mail.

Exchange legt beim MIME-Versand immer eine zweite Kopie an. Geprüft am echten Handler und am echten Graph-Versand
(nur die HTTP-Antwort ist nachgebildet), für jeden Weg: signiert, unverändert durchgereicht, freigegeben, wiederholt.
"""
import asyncio

import pytest

import exo_mailboxes
import gesendete_kopie
import graph_client
import graph_reinject
import handler
from test_zusatz_ohne_signatur import ABS, _mail, _Sitzung, _Umschlag, anlage  # noqa: F401

AN = "kunde@extern.example"


class _Antwort:
    text = ""

    def __init__(self, status):
        self.status_code = status

    @staticmethod
    def json():
        return {"error": {"code": "X"}}


@pytest.fixture
def lauf(anlage, monkeypatch):                                                      # noqa: F811
    """Rückweg = echter Graph-Versand. Liefert (senden, geplant, gesendet, werte)."""
    import reinject
    geplant, gesendet, status = [], [], [202]

    def _planen(postfach, mid, rumpf, **kw):
        geplant.append({"postfach": postfach, "mid": mid, "rumpf": rumpf, **kw})
        return asyncio.sleep(0)

    def _post(client, url, **kw):
        gesendet.append(kw)
        return _Antwort(status[0])

    weg = {"f": graph_reinject.send_via_graph_mime}
    monkeypatch.setattr(handler, "_cleanup_sent_item", _planen)
    monkeypatch.setattr(graph_reinject, "_post_with_429_retry", _post)
    monkeypatch.setattr(graph_reinject.graph_client, "_acquire_token", lambda: "T")
    monkeypatch.setattr(reinject, "send", lambda von, an, roh, *a, **kw: weg["f"](von, an, roh) and None)
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    handler._processed_mids.clear()
    graph_reinject._sendmail_dedup.clear()

    def _senden(roh):
        geplant.clear()
        asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(roh)))
        assert gesendet, "nichts gesendet"
        return list(geplant)
    _senden.weg, _senden.status, _senden.gesendet, _senden.werte = weg, status, gesendet, anlage
    return _senden


def test_signiert_schalter_aus_original_bleibt(lauf):
    (p,) = lauf(_mail())
    assert (p["postfach"], p["mid"]) == (ABS, "<m1@firma.example>")
    assert p["nur_duplikate"] is True and p["behalten"] == "original"


def test_signiert_schalter_an_nur_die_signierte_fassung(lauf):
    """Nur EINE Aufräumung: Zwei mit verschiedenem Ziel löschten zusammen beide Fassungen."""
    lauf.werte["SENT_ITEMS_UPDATE"] = True
    (p,) = lauf(_mail())
    assert "[Sig]" in p["rumpf"] and not p.get("nur_duplikate")


@pytest.mark.parametrize("schalter, bleibt", [(False, "original"), (True, "kopie")])
def test_unveraendert_durchgereicht(lauf, schalter, bleibt):
    lauf.werte.update(MAILBOX_CONFIG={}, SENT_ITEMS_UPDATE=schalter)
    (p,) = lauf(_mail())
    assert p["nur_duplikate"] is True and p["behalten"] == bleibt


def test_zweiter_teil_derselben_mail_plant_nicht_noch_einmal(lauf):
    assert len(lauf(_mail())) == 1
    graph_reinject._sendmail_dedup.clear()
    assert lauf(_mail()) == []


def test_ohne_zweite_kopie_wird_nichts_angefasst(lauf):
    lauf.status[0] = 500
    assert lauf(_mail()) == []


def test_hybrid_postfach_bleibt_unberuehrt(lauf, monkeypatch):
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: True)
    assert lauf(_mail()) == []


def test_json_versand_legt_beim_weiterreichen_keine_kopie_an(lauf):
    """Ihre Message-ID wäre neu, aufräumen ließe sie sich nicht. Meldungen des Gateways behalten ihre Kopie."""
    lauf.weg["f"] = graph_reinject.send_via_graph
    assert lauf(_mail()) == []
    assert lauf.gesendet[-1]["json"]["saveToSentItems"] is False
    graph_reinject._sendmail_dedup.clear()
    assert graph_reinject.send_via_graph(ABS, [AN], _mail())
    assert lauf.gesendet[-1]["json"]["saveToSentItems"] is True


def test_ausserhalb_eines_laufs_wird_nichts_vermerkt(lauf):
    assert not gesendete_kopie.aktiv() and graph_reinject.send_via_graph_mime(ABS, [AN], _mail())
    kopien = gesendete_kopie.senden(lambda: graph_reinject.send_via_graph_mime(ABS, ["b@extern.example"], _mail()))
    assert [k[:2] for k in kopien] == [(ABS, "<m1@firma.example>")] and not gesendete_kopie.aktiv()


def test_verschluesselte_mail_behaelt_immer_das_original(lauf, monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: k == "SENT_ITEMS_UPDATE")
    chiffre = (f"From: {ABS}\r\nTo: {AN}\r\nMessage-ID: <enc@firma.example>\r\n"
               'Content-Type: application/pkcs7-mime; smime-type=enveloped-data; name="smime.p7m"\r\n\r\nMIIB\r\n').encode()
    geplant = []
    monkeypatch.setattr(handler, "_cleanup_sent_item", lambda p, m, r, **kw: geplant.append(kw) or asyncio.sleep(0))

    async def _lauf():
        kopien = gesendete_kopie.senden(lambda: graph_reinject.send_via_graph_mime(ABS, [AN], chiffre))
        gesendete_kopie.aufraeumen(kopien, ABS)
    asyncio.run(_lauf())
    assert [g["behalten"] for g in geplant] == ["original"]


def test_automatische_wiederholung_raeumt_auf(monkeypatch):
    import held_mails
    import reinject
    import scheduler
    aufgeraeumt = []
    monkeypatch.setattr(held_mails, "due_for_retry", lambda: ["m1"])
    monkeypatch.setattr(held_mails, "get_raw", lambda i: (ABS, [AN], _mail()))
    monkeypatch.setattr(held_mails, "zustellung_protokollieren", lambda i: None)
    monkeypatch.setattr(held_mails, "delete", lambda i: True)
    monkeypatch.setattr(reinject, "send", lambda *a, **k: gesendete_kopie.vermerken(ABS, "<m1@x>", _nachricht()))
    monkeypatch.setattr(gesendete_kopie, "aufraeumen", lambda k, von: aufgeraeumt.append((k, von)))
    scheduler._retry_held_deliveries()
    assert aufgeraeumt == [([(ABS, "<m1@x>", False)], ABS)]


def _nachricht():
    import email
    return email.message_from_bytes(_mail())


def test_freigabe_raeumt_auch_mit_schalter_aus_auf(monkeypatch):
    from starlette.testclient import TestClient

    import held_mails
    import reinject
    import settings_store
    from webui import app as wa
    geplant = []
    monkeypatch.setattr(handler, "_cleanup_sent_item", lambda p, m, r, **kw: geplant.append((p, m, kw)) or asyncio.sleep(0))
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: None)
    monkeypatch.setattr(held_mails, "get_raw", lambda i: (ABS, [AN], _mail()))
    monkeypatch.setattr(held_mails, "delete", lambda i: True)
    monkeypatch.setattr(reinject, "send", lambda *a, **k: gesendete_kopie.vermerken(ABS, "<m1@x>", _nachricht()))
    handler._processed_mids.clear()
    wa.app.dependency_overrides[wa._require_admin] = lambda: "testadmin"
    try:
        with TestClient(wa.app) as c:
            assert c.post("/api/maintenance/mails/m1/release").status_code == 200
    finally:
        wa.app.dependency_overrides.clear()
    assert geplant == [(ABS, "<m1@x>", {"nur_duplikate": True, "behalten": "original"})]


@pytest.mark.parametrize("behalten, geloescht", [("original", ["kopie1", "kopie2"]), ("kopie", ["orig", "kopie1"])])
def test_genau_eine_fassung_bleibt(monkeypatch, behalten, geloescht):
    from test_graph_plus_zustellweg import _client

    async def _tok():
        return "T"
    weg, gepatcht = [], []
    monkeypatch.setattr(graph_client, "_acquire_token_async", _tok)
    monkeypatch.setattr(graph_client.httpx, "AsyncClient", _client([
        {"id": "kopie2", "createdDateTime": "2026-10-11T10:00:09Z"}, {"id": "orig", "createdDateTime": "2026-10-11T10:00:00Z"},
        {"id": "kopie1", "createdDateTime": "2026-10-11T10:00:05Z"}], weg, gepatcht))
    assert asyncio.run(graph_client.cleanup_sent_items(ABS, "<m1@x>", "", nur_duplikate=True, behalten=behalten)) is True
    assert weg == geloescht and gepatcht == []
