"""Bestellung über den Hub ohne Antwort: Schlüssel bleibt, keine zweite Bestellung, Stand wird geklärt.

Eine Bestellung kostet Geld und lässt sich nicht zurücknehmen. Läuft der Aufruf in die Zeitgrenze,
kann sie angenommen sein — dann gehört zu ihr genau EIN Schlüssel, und der liegt nur hier.
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

import hub_client
import hub_orders
from ca_backends import hub_provider

EMAIL = "max@firma.at"


def _schluesseldateien():
    return sorted(p for p in hub_orders._DIR.iterdir() if p.suffix == ".key")


@pytest.fixture
def welt(monkeypatch, tmp_path):
    w = {"antwort": {"ok": False, "unklar": True, "error": "Keine Antwort"}, "zu_csr": {"ok": False}, "bestellt": [],
         "platte_beim_absenden": None}
    monkeypatch.setattr(hub_orders, "_DIR", tmp_path / "hub_orders")
    monkeypatch.setattr(hub_client, "cert_is_registered", lambda: True)
    import einwilligung
    import notification
    monkeypatch.setattr(einwilligung, "verlangen", lambda e: None)
    monkeypatch.setattr(hub_provider, "zustimmung_gespeichert", lambda e, p: "")
    monkeypatch.setattr(hub_provider, "zustimmung_merken", lambda *a: None)
    monkeypatch.setattr(notification, "send_user_cert_verification_pending", lambda *a: True)

    async def cert_order(email, csr, extra, **kw):
        w["bestellt"].append(csr)
        w["platte_beim_absenden"] = [p.read_bytes() for p in _schluesseldateien()]
        if isinstance(w["antwort"], Exception):
            raise w["antwort"]
        return dict(w["antwort"])

    async def zu_csr(csr):
        assert csr == w["bestellt"][-1]
        return dict(w["zu_csr"])
    monkeypatch.setattr(hub_client, "cert_order", cert_order)
    monkeypatch.setattr(hub_client, "cert_order_zu_csr", zu_csr)
    return w


def _bestellen():
    b = hub_provider.HubProviderBackend({"id": "certum_2j", "label": "Certum", "available": True})
    return asyncio.run(b.initiate_renewal(EMAIL, {}))


def _offen():
    return hub_orders.list_pending()


def _altern(minuten):
    m = _offen()[0]
    hub_orders._meta_ergaenzen(m["order_id"],
                               created=(datetime.now(timezone.utc) - timedelta(minutes=minuten)).isoformat())


def _passt(csr, schluessel_pem):
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization as s

    def roh(k):
        return k.public_bytes(s.Encoding.DER, s.PublicFormat.SubjectPublicKeyInfo)
    return roh(x509.load_pem_x509_csr(csr.encode()).public_key()) == roh(
        s.load_pem_private_key(schluessel_pem, None).public_key())


def test_schluessel_liegt_vor_dem_absenden_auf_der_platte(welt):
    welt["antwort"] = {"ok": True, "order_id": "h1", "price_cents": 1990}
    _bestellen()
    assert len(welt["platte_beim_absenden"]) == 1 and _passt(welt["bestellt"][0], welt["platte_beim_absenden"][0])
    offen = _offen()
    assert [m["order_id"] for m in offen] == ["h1"] and offen[0]["price_cents"] == 1990
    assert hub_orders._load_key("h1") == welt["platte_beim_absenden"][0]
    assert [p.stem for p in _schluesseldateien()] == ["h1"]


@pytest.mark.parametrize("ausgang", [{"ok": False, "unklar": True, "error": "x"}, RuntimeError("abgerissen"), {"ok": True}])
def test_ohne_antwort_kein_fehlschlag_schluessel_da_kein_zweitkauf(welt, ausgang):
    welt["antwort"] = ausgang
    assert _bestellen() is True
    meta = _offen()[0]
    assert hub_orders.ist_vorab(meta) and meta["unklar"]
    schluessel = hub_orders._load_key(meta["order_id"])
    assert _passt(welt["bestellt"][0], schluessel)
    with pytest.raises(hub_orders.BestellungLaeuft):
        _bestellen()
    assert len(welt["bestellt"]) == 1
    # Der Hub hat sie doch: gleiche Bestellung, gleicher Schlüssel, Kennung des Hubs.
    welt["zu_csr"] = {"ok": True, "gefunden": True, "laeuft": False, "order_id": "h7", "price_cents": 5}
    assert asyncio.run(hub_orders._alle_vorab_klaeren()) == 0
    assert [m["order_id"] for m in _offen()] == ["h7"] and hub_orders._load_key("h7") == schluessel
    assert len(welt["bestellt"]) == 1


@pytest.mark.parametrize("auskunft", [{"ok": False}, {"ok": True, "gefunden": False, "laeuft": True}])
def test_ohne_auskunft_des_hubs_bleibt_alles_liegen(welt, auskunft):
    _bestellen()
    _altern(600)
    welt["zu_csr"] = auskunft
    asyncio.run(hub_orders._alle_vorab_klaeren())
    kennung = _offen()[0]["order_id"]
    r = asyncio.run(hub_orders.abbrechen(kennung, "admin"))
    assert not r["ok"] and hub_orders._load_key(kennung)


def test_nicht_angekommen_gibt_das_postfach_wieder_frei(welt):
    _bestellen()
    welt["zu_csr"] = {"ok": True, "gefunden": False, "laeuft": False}
    asyncio.run(hub_orders._alle_vorab_klaeren())
    assert _offen()                                              # zu früh: Der Hub kann ihn noch vor sich haben
    _altern(10)
    assert asyncio.run(hub_orders._alle_vorab_klaeren()) == 1
    assert _offen() == [] and "nichts bestellt" in hub_orders.letztes_ende(EMAIL)["text"]
    welt["antwort"] = {"ok": True, "order_id": "h2"}
    assert _bestellen() is True


def test_klare_absage_raeumt_den_schluessel_weg(welt):
    welt["antwort"] = {"ok": False, "error": "abgelehnt"}
    with pytest.raises(RuntimeError, match="abgelehnt"):
        _bestellen()
    assert _schluesseldateien() == [] and _offen() == []


@pytest.mark.parametrize("ausgang, unklar", [
    (httpx.ReadTimeout("t"), True), (httpx.RemoteProtocolError("weg"), True), (httpx.ConnectError("zu"), False),
    (httpx.Response(504, text="<html>Gateway Time-out</html>"), True),
    (httpx.Response(409, json={"ok": False, "grund": "laeuft", "message": "läuft"}), True),
    (httpx.Response(400, json={"ok": False, "message": "nein"}), False),
])
def test_welcher_ausgang_ist_offen(monkeypatch, ausgang, unklar):
    grenze = []

    class Client:
        def __init__(self, timeout=None, **kw):
            grenze.append(timeout)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, *a, **kw):
            if isinstance(ausgang, Exception):
                raise ausgang
            return ausgang
    monkeypatch.setattr(hub_client.httpx, "AsyncClient", Client)
    monkeypatch.setattr(hub_client, "_base", lambda: "https://hub.example")
    monkeypatch.setattr(hub_client, "_key", lambda: "k")
    monkeypatch.setattr(hub_client, "_gateway_headers", lambda *a: {})
    r = asyncio.run(hub_client.cert_order(EMAIL, "csr"))
    assert not r["ok"] and bool(r.get("unklar")) is unklar
    assert grenze == [hub_client.BESTELL_ZEITGRENZE_S] and grenze[0] > 60 + 30


def test_seite_zeigt_ausstehend_statt_fehlgeschlagen(welt):
    from webui.routen import smime
    _bestellen()
    d = json.loads(asyncio.run(smime.api_hub_order_status(EMAIL, user="admin")).body)
    assert d["aktiv"] and d["status"] == "geprueft"
