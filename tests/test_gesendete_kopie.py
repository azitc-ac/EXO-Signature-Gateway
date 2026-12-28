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

pytestmark = pytest.mark.usefixtures("gateway_signiert")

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
    assert [([e[:2] for e in k], v) for k, v in aufgeraeumt] == [([(ABS, "<m1@x>")], ABS)]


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


# ── Digital signierte Mails: Outlooks Original bleibt und wird ergänzt ───────────────────────────────────────────────
_KL = "String 0x1a"          # so antwortet Graph, angefragt wird „String 0x001A“


def _el(kennung, sekunde, klasse="IPM.Note"):
    return {"id": kennung, "createdDateTime": f"2026-12-27T10:00:{sekunde:02d}Z",
            "singleValueExtendedProperties": [{"id": _KL, "value": klasse}]}


SIGN = "IPM.Note.SMIME.MultipartSigned"


def _aufraeumen(monkeypatch, elemente, **kw):
    from test_graph_plus_zustellweg import _client

    async def _tok():
        return "T"
    weg, gepatcht = [], []
    monkeypatch.setattr(graph_client, "_acquire_token_async", _tok)
    monkeypatch.setattr(graph_client.httpx, "AsyncClient", _client(elemente, weg, gepatcht))
    erg = asyncio.run(graph_client.cleanup_sent_items(ABS, "<m1@x>", "<p>[Sig]</p>", subject="B", **kw))
    return erg, weg, len(gepatcht)


@pytest.mark.parametrize("elemente, ergebnis, geloescht, ergaenzt", [
    ([_el("orig", 0), _el("kopie", 5, SIGN)], True, ["kopie"], 1),
    ([_el("kopie", 0, SIGN), _el("orig", 5)], True, ["kopie"], 1),            # das Alter entscheidet nicht
    ([_el("orig", 0), _el("k1", 3, SIGN), _el("k2", 5, SIGN)], True, ["k1", "k2"], 1),
    ([_el("orig", 0)], False, [], 1),                                         # Kopie kann noch kommen
    ([_el("kopie", 0, SIGN)], False, [], 0),                                  # nur die Kopie: nichts ändern
    ([_el("eigen", 0, SIGN), _el("kopie", 5, SIGN)], False, ["kopie"], 0),    # Absender signiert selbst
])
def test_signiert_bleibt_das_ergaenzte_original(monkeypatch, elemente, ergebnis, geloescht, ergaenzt):
    assert _aufraeumen(monkeypatch, elemente, original_ergaenzen=True) == (ergebnis, geloescht, ergaenzt)


def test_verschluesselt_erkennt_das_original_ebenso(monkeypatch):
    kopie = _el("kopie", 0, "IPM.Note.SMIME")
    assert _aufraeumen(monkeypatch, [kopie, _el("orig", 5)], replace_all=True) == (True, ["kopie"], 1)
    ohne_angabe = [{k: v for k, v in e.items() if not k.startswith("single")} for e in (_el("orig", 0), kopie | {"createdDateTime": "2026-12-27T10:00:05Z"})]
    assert _aufraeumen(monkeypatch, ohne_angabe, replace_all=True) == (True, ["kopie"], 1)


def _signierte(html="<p>Hallo</p>", bild="", betreff="=?utf-8?q?Angebot_f=C3=BCr_Sie?="):
    import email
    teil = (f'--R\r\nContent-Type: text/html; charset=utf-8\r\n\r\n{html}\r\n' + bild + "--R--\r\n")
    return email.message_from_string(
        f"From: {ABS}\r\nTo: {AN}\r\nSubject: {betreff}\r\nMessage-ID: <m9@x>\r\n"
        'Content-Type: multipart/signed; protocol="application/pkcs7-signature"; boundary="S"\r\n\r\n'
        f'--S\r\nContent-Type: multipart/related; boundary="R"\r\n\r\n{teil}'
        '--S\r\nContent-Type: application/pkcs7-signature; name="smime.p7s"\r\nContent-Transfer-Encoding: base64\r\n\r\nQUJD\r\n--S--\r\n')


def _bild(cid):
    return (f"--R\r\nContent-Type: image/png\r\nContent-ID: <{cid}>\r\nContent-Disposition: inline\r\n"
            "Content-Transfer-Encoding: base64\r\n\r\nQUJD\r\n")


def test_logo_des_gateways_kommt_in_den_text_bild_des_absenders_nicht():
    html = '<img src="cid:sig-img-1@exo-signature-gateway"><img src="cid:foto@01">'
    e = gesendete_kopie.ergaenzung(_signierte(html, _bild("sig-img-1@exo-signature-gateway") + _bild("foto@01")))
    assert 'src="data:image/png;base64,QUJD"' in e["html_body"] and 'src="cid:foto@01"' in e["html_body"]
    assert e["subject"] == "Angebot für Sie" and e["original_ergaenzen"] is True


def test_kennung_der_bilder_stammt_vom_einbetten():
    """Hinge `mit_logos` an einem anderen Namen als das Einbetten, fehlte das Logo still."""
    import mail_processor as mp
    _html, bilder = mp._extract_cid_images('<img src="data:image/png;base64,QUJD">')
    assert bilder and all(cid.endswith(mp.CID_GATEWAY) for cid, _t, _d in bilder)


@pytest.mark.parametrize("schalter", [True, False])
def test_wiederholung_einer_signierten_mail(monkeypatch, schalter):
    """Automatische Wiederholung und Durchreichen laufen über `aufraeumen`."""
    import arbeiter_pool
    import settings_store
    geplant = []
    monkeypatch.setattr(handler, "_cleanup_sent_item", lambda *a, **kw: geplant.append((a, kw)))
    monkeypatch.setattr(arbeiter_pool, "hintergrund", lambda c: None)
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: schalter if k == "SENT_ITEMS_UPDATE" else None)
    handler._processed_mids.clear()
    gesendete_kopie.aufraeumen([(ABS, "<m9@x>", _signierte())], ABS)
    (((_pf, _mid, rumpf), kw),) = geplant
    if schalter:
        assert "Hallo" in rumpf and kw["original_ergaenzen"] is True and not kw.get("nur_duplikate")
    else:
        assert rumpf == "" and kw == {"nur_duplikate": True, "behalten": "original"}


@pytest.mark.parametrize("ergaenzen", [True, False])
def test_markierung_wird_nur_der_kopie_genommen(monkeypatch, ergaenzen):
    genommen = []

    async def _cleanup(*a, **kw):
        assert bool(kw.get("original_ergaenzen")) is ergaenzen
        return True

    async def _nehmen(*a):
        genommen.append(a)
    monkeypatch.setattr(handler, "_AUFRAEUM_TAKT", (0,))
    monkeypatch.setattr(graph_client, "cleanup_sent_items", _cleanup)
    monkeypatch.setattr(handler, "_markierung_nehmen", _nehmen)
    asyncio.run(handler._cleanup_sent_item(ABS, "<m1@x>", "<p>x</p>", original_ergaenzen=ergaenzen))
    assert bool(genommen) is not ergaenzen


def test_der_handler_ergaenzt_signierte_mails(lauf, monkeypatch):
    """Vom Versand bis zur Planung: digital signiert → Original ergänzen, mit Logo im Text."""
    import smime_signer

    async def _sign(roh, _absender):
        return roh
    monkeypatch.setattr(smime_signer, "sign_async", _sign)
    lauf.werte["SENT_ITEMS_UPDATE"] = True
    (ohne,) = lauf(_mail())
    assert not ohne["original_ergaenzen"], "ohne S/MIME bleibt die Kopie des Gateways"
    lauf.werte["SMIME_SIGNING_ENABLED"] = True
    handler._processed_mids.clear()
    graph_reinject._sendmail_dedup.clear()
    (p,) = lauf(_mail())
    assert p["original_ergaenzen"] is True and p["replace_all"] is False and "[Sig]" in p["rumpf"]
