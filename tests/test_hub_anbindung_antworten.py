"""Anbindung an den Hub: Was der Hub antwortet, steht verständlich auf der Seite. Eine Mail, die nicht hinausging,
ist kein Erfolg, und „gesperrt“ ist kein abgelaufener Link."""
import asyncio

import httpx
import pytest

import hub_client
import settings_store

GESCHEITERT = "Die Bestätigungsmail an neu@example.com ließ sich nicht verschicken."


@pytest.fixture
def hub(monkeypatch):
    """Echter Client, nur der Transport ist nachgestellt."""
    werte = {"HUB_BASE_URL": "https://hub.example", "HUB_API_KEY": "k", "HUB_CUSTOMER_EMAIL": "admin@example.com",
             "HUB_CUSTOMER_COMPANY": "Muster GmbH", "HUB_CLAIM_TOKEN": ""}
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))
    monkeypatch.setattr(settings_store, "update", werte.update)
    werte["_antwort"] = {}
    echt = httpx.AsyncClient
    monkeypatch.setattr(hub_client.httpx, "AsyncClient", lambda **kw: echt(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=werte["_antwort"]))))
    return werte


@pytest.mark.parametrize("ruf", ["account_email_change", "account_billing_email"])
def test_gescheiterte_mail_beim_adresswechsel_ist_ein_fehler(hub, ruf):
    ziel = {"ok": True, "ziel": "neu@example.com"}
    def rufen(**mehr):
        hub["_antwort"] = {**ziel, **mehr}
        return asyncio.run(getattr(hub_client, ruf)("neu@example.com"))
    r = rufen(email_sent=False, message=GESCHEITERT)
    assert r == {"ok": False, "error": GESCHEITERT}
    assert rufen(email_sent=True)["ok"] and rufen()["ok"]                    # ohne Angabe: ältere Antwort


def test_gescheiterte_mail_beim_verbinden_wartet_nicht_auf_die_bestaetigung(hub):
    hub["_antwort"] = {"ok": True, "status": "pending_confirmation", "email_sent": False, "message": GESCHEITERT}
    assert asyncio.run(hub_client.register()) == {"ok": False, "error": GESCHEITERT} and hub["HUB_CLAIM_TOKEN"] == ""
    hub["_antwort"]["email_sent"] = True
    r = asyncio.run(hub_client.register())
    assert r["ok"] and r["pruefcode"] and hub["HUB_CLAIM_TOKEN"]


def test_freigabe_von_hand_ohne_mail_bleibt_ein_erfolg(hub):
    hub["_antwort"] = {"ok": True, "status": "pending", "email_sent": False, "message": "Wartet auf Freigabe."}
    assert asyncio.run(hub_client.register())["ok"]
