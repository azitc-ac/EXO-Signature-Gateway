"""Post von außen mit eigener Absenderadresse: als Post von außen behandeln, nie als das Postfach neu versenden.

Kopfsätze wie am Eingang des Gateways gemessen (Werte ersetzt): von außen, von außen mit gefälschten Kopfzeilen,
echte interne Post über zwei Rückwege.
"""
import asyncio
import email
import itertools

import pytest

import absender_echt as ae
import handler
import held_mails
import reinject
import stats
from test_intern_und_auftrag import EXTERN, INTERN, MAX, _Sitzung, _Umschlag, anlage  # noqa: F401

pytestmark = pytest.mark.usefixtures("gateway_signiert")

AUSSEN = ("X-MS-Exchange-CrossTenant-FromEntityHeader: Internet\r\nX-MS-Exchange-CrossTenant-AuthAs: Anonymous\r\n"
          "Authentication-Results: spf=fail (sender IP is 192.0.2.9) smtp.mailfrom=firma.example; dkim=none (message not\r\n"
          " signed) header.d=none;dmarc=fail action=none\r\n header.from=firma.example;compauth=fail reason=601\r\n")
GEFAELSCHT = ("Authentication-Results-Original: spf=pass; dkim=pass; dmarc=pass; compauth=pass reason=100\r\n"
              "X-MS-Exchange-Transport-CrossTenantHeadersStripped: AM0EUR02.example\r\n" + AUSSEN)
AUSSEN_ECHT = AUSSEN.replace("fail", "pass").replace("reason=601", "reason=100")
HOSTED = ("X-MS-Exchange-CrossTenant-FromEntityHeader: Hosted\r\nX-MS-Exchange-CrossTenant-AuthAs: Internal\r\n"
          "Authentication-Results: dkim=none (message not signed) header.d=none;dmarc=none action=none header.from=firma.example;\r\n")
HYBRID = "X-MS-Exchange-CrossTenant-FromEntityHeader: HybridOnPrem\r\nX-MS-Exchange-CrossTenant-AuthAs: Anonymous\r\n"

INHALT = "Content-Type: text/html; charset=utf-8\r\n\r\n<p>Hallo</p>\r\n"
HUELLE = ('Content-Type: application/pkcs7-mime; smime-type=signed-data; name="smime.p7m"\r\n'
          "Content-Transfer-Encoding: base64\r\n\r\nMIIB\r\n")


_nr = itertools.count()


def _text(roh: bytes) -> str:
    return "".join(t.get_payload(decode=True).decode() for t in email.message_from_bytes(roh).walk()
                   if t.get_content_type() == "text/html")


def _roh(kopf, inhalt=INHALT, von=MAX):
    return (f"{kopf}From: {von}\r\nTo: {INTERN}\r\nSubject: Rechnung\r\nMessage-ID: <x{next(_nr)}@firma.example>\r\n"
            f"MIME-Version: 1.0\r\n{inhalt}").encode()


def _lauf(roh, umschlag=MAX, an=(INTERN,)):
    return asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(umschlag, list(an), roh)))


@pytest.fixture
def lage(anlage, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(held_mails, "_HELD_DIR", tmp_path / "held")
    zaehler = {}
    monkeypatch.setattr(stats, "increment", lambda k, n=1: zaehler.__setitem__(k, zaehler.get(k, 0) + n))
    wege = []
    monkeypatch.setattr(reinject, "send", lambda *a, **kw: wege.append((a, ae.von_aussen.get())) or None)
    anlage.update(zaehler=zaehler, wege=wege)
    return anlage


@pytest.mark.parametrize("kopf, soll", [
    (AUSSEN, ae.UNBESTAETIGT), (GEFAELSCHT, ae.UNBESTAETIGT), (AUSSEN_ECHT, ae.AUSSEN), (HOSTED, ae.INTERN),
    (HYBRID, ae.INTERN), ("", ae.INTERN),
    (AUSSEN.replace("compauth=fail reason=601", "compauth=none reason=0"), ae.AUSSEN),
    (AUSSEN.replace(";compauth=fail reason=601", ""), ae.UNBESTAETIGT),            # ohne compauth entscheidet dmarc
    (HOSTED + "X-MS-Exchange-CrossTenant-FromEntityHeader: Internet\r\n", ae.AUSSEN)])
def test_einstufung(lage, kopf, soll):
    assert ae.einstufen(MAX, email.message_from_bytes(_roh(kopf))) == soll


def test_fremde_absender_sind_nicht_gemeint_eigene_im_kopf_schon(lage):
    assert ae.einstufen(EXTERN, email.message_from_bytes(_roh(AUSSEN, von=EXTERN))) == ae.INTERN
    assert ae.einstufen(EXTERN, email.message_from_bytes(_roh(AUSSEN, von=f'"Chefin" <{MAX}>'))) == ae.UNBESTAETIGT
    assert ae.einstufen("", email.message_from_bytes(_roh(AUSSEN, von=MAX.upper()))) == ae.UNBESTAETIGT


@pytest.mark.parametrize("inhalt", [INHALT, HUELLE], ids=["ohne S/MIME", "S/MIME"])
@pytest.mark.parametrize("kopf", [AUSSEN, GEFAELSCHT])
def test_durchgefallen_wartet(lage, kopf, inhalt):
    assert _lauf(_roh(kopf, inhalt)) == "250 OK"
    assert lage["wege"] == [] and held_mails.gruende_zaehlen() == {ae.GRUND: 1}
    assert lage["ereignisse"] == ["absender_unbestaetigt"]
    assert (lage["zaehler"]["absender_eigen_extern"], lage["zaehler"]["absender_unbestaetigt"]) == (1, 1)


def test_bestaetigt_von_aussen_ohne_signatur_und_als_aussen_zugestellt(lage):
    _lauf(_roh(AUSSEN_ECHT), an=(EXTERN,))
    ((weg, aussen),) = lage["wege"]
    assert aussen and _text(weg[2]).strip() == "<p>Hallo</p>"
    assert held_mails.count() == 0


@pytest.mark.parametrize("kopf", [HOSTED, HYBRID, ""])
def test_echte_interne_post_bleibt_wie_sie_war(lage, kopf):
    _lauf(_roh(kopf), an=(EXTERN,))
    ((weg, aussen),) = lage["wege"]
    assert not aussen and "Signatur Sig" in _text(weg[2])
    lage["wege"].clear()
    _lauf(_roh(kopf, HUELLE))                                   # S/MIME des eigenen Absenders: unverändert weiter
    assert len(lage["wege"]) == 1 and not lage["wege"][0][1] and lage["ereignisse"][-1] == "durchgereicht"


def test_einstufung_gilt_nur_fuer_diese_mail(lage):
    async def nacheinander():                                   # eine Verbindung, mehrere Mails, derselbe Kontext
        for kopf in (AUSSEN_ECHT, HOSTED):
            await handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(MAX, [INTERN], _roh(kopf)))
    asyncio.run(nacheinander())
    assert [a for _w, a in lage["wege"]] == [True, False]


def test_smime_von_aussen_gilt_nicht_als_eigene_post(lage, caplog):
    with caplog.at_level("INFO", logger="handler"):
        _lauf(_roh(AUSSEN_ECHT, HUELLE))
    assert "S/MIME des Absenders" not in caplog.text and [a for _w, a in lage["wege"]] == [True]


def test_freigabe_haelt_nicht_erneut_an_und_legt_ab(lage):
    _lauf(_roh(AUSSEN))
    (eintrag,) = held_mails.list_all()
    assert asyncio.run(held_mails.unbestaetigte_freigeben(eintrag["id"])).startswith("2")
    assert [a for _w, a in lage["wege"]] == [True] and held_mails.count() == 0


# ── Rückweg ──

@pytest.fixture
def rueckweg(monkeypatch, tmp_path):
    import exo_mailboxes
    import graph_reinject
    import smtp_submit
    werte = {"REINJECT_MODE": "graph_plus", "MAILBOX_CONFIG": {MAX: {"sig": True}}}
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    monkeypatch.setattr(held_mails, "_HELD_DIR", tmp_path / "held")
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: {MAX, INTERN})
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    tat, geht = [], {"ablage": True}
    monkeypatch.setattr(smtp_submit, "deliver_inbound_imap", lambda r, *a: tat.append("ablage") or geht["ablage"])
    monkeypatch.setattr(graph_reinject, "deliver_to_mailbox", lambda *a: tat.append("ablage") or geht["ablage"])
    for name in ("send_via_graph", "send_via_graph_mime"):
        monkeypatch.setattr(graph_reinject, name, lambda *a, **k: tat.append("als Postfach") or True)
    monkeypatch.setattr(smtp_submit, "deliver_outbound_as_sender", lambda *a: tat.append("als Postfach") or True)
    monkeypatch.setattr(reinject, "_send_smtp", lambda *a: tat.append("smarthost"))
    return werte, tat, geht


@pytest.mark.parametrize("modus, aussen, soll", [
    ("graph_plus", True, "ablage"), ("graph", True, "ablage"), ("smtp", True, "smarthost"),
    ("graph_plus", False, "als Postfach"), ("graph", False, "als Postfach")])
def test_nie_als_das_postfach_senden(rueckweg, modus, aussen, soll):
    werte, tat, _ = rueckweg
    werte["REINJECT_MODE"] = modus
    with ae.gilt(ae.von_aussen, aussen):
        reinject.send(MAX, [INTERN], _roh(AUSSEN_ECHT))
    assert tat == [soll]


@pytest.mark.parametrize("modus", ["graph_plus", "graph"])
def test_gescheiterte_ablage_wartet_und_die_wiederholung_sendet_nicht(rueckweg, modus):
    werte, tat, geht = rueckweg
    werte["REINJECT_MODE"], geht["ablage"] = modus, False
    with ae.gilt(ae.von_aussen, True):
        reinject.send(MAX, [INTERN], _roh(AUSSEN_ECHT))
    (eintrag,) = held_mails.list_all()
    assert eintrag["reason"] == "delivery_failed" and set(tat) == {"ablage"}
    tat.clear()
    geht["ablage"] = True
    held_mails.zustellen(eintrag["id"])                          # Takt oder Freigabe, ohne laufende Verarbeitung
    assert tat == ["ablage"]


def test_aufgabe_nennt_wartende(tmp_path, monkeypatch):
    import abnahme
    monkeypatch.setattr(held_mails, "_HELD_DIR", tmp_path / "held")
    assert abnahme._absender_unbestaetigt()["zustand"] == abnahme.OK
    held_mails.hold(MAX, [INTERN], _roh(AUSSEN), reason=ae.GRUND)
    p = abnahme._absender_unbestaetigt()
    assert p["zustand"] == abnahme.OFFEN and "1 Mail wartet" in p["befund"]


@pytest.mark.parametrize("kopf, vom_geraet, soll", [(HOSTED, False, True), (HYBRID, False, True),
                                                    (AUSSEN_ECHT, False, False), (HOSTED, True, False)])
def test_nur_post_vom_connector_gilt_als_aus_exchange(lage, monkeypatch, kopf, vom_geraet, soll):
    """Ein Gerät kann sich Exchange-Kopfzeilen selbst schreiben; für den Graph-Weg an Gruppen zählt das nicht."""
    import smtp_acl
    import smtp_relay
    gemerkt = []
    monkeypatch.setattr(reinject, "send", lambda *a, **kw: gemerkt.append(ae.aus_exchange.get()))
    monkeypatch.setattr(smtp_acl, "is_allowed", lambda ip: True)
    monkeypatch.setattr(smtp_relay, "ist_vorgelagertes_gateway", lambda ip: False)
    monkeypatch.setattr(smtp_relay, "ist_relay_quelle", lambda ip: vom_geraet)
    monkeypatch.setattr(smtp_relay, "pruefe", lambda *a: (True, "", ""))
    sitzung = _Sitzung()
    sitzung.peer = ("192.0.2.7", 25)
    asyncio.run(handler.SignatureHandler().handle_DATA(None, sitzung, _Umschlag(MAX, [EXTERN], _roh(kopf))))
    assert gemerkt == [soll]
