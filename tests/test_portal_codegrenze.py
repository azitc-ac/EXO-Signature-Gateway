"""Portal: Mit immer neuen Zugangscodes lässt sich nicht beliebig weiterraten."""
from datetime import datetime, timedelta, timezone

import pytest

import portal_store


@pytest.fixture
def portal(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    import notification
    from webui.app import app
    monkeypatch.setattr(portal_store, "_DB_PATH", tmp_path / "p.db")
    monkeypatch.setattr(portal_store, "_BLOB_DIR", tmp_path / "p")
    monkeypatch.setattr(portal_store, "OTP_SEND_COOLDOWN", 0)
    codes = []
    monkeypatch.setattr(notification, "send_portal_otp", lambda m, code: codes.append(code) or True)
    with TestClient(app, base_url="https://gw.firma.example") as c:
        yield c, codes


def _neu():
    return portal_store.create_message("max@firma.example", "Max", "kunde@extern.example", "B", {})[0]


def test_hoechstens_zehn_codes_am_tag_je_nachricht(portal):
    c, codes = portal
    a, b = _neu(), _neu()
    status = [c.post(f"/api/portal/otp/{a}").status_code for _ in range(portal_store.OTP_MAX_JE_TAG + 2)]
    assert status == [200] * portal_store.OTP_MAX_JE_TAG + [429, 429] and len(codes) == portal_store.OTP_MAX_JE_TAG
    assert c.post(f"/api/portal/otp/{b}").status_code == 200            # andere Nachrichten bleiben erreichbar
    # Der letzte Code gilt weiter: Die Grenze sperrt nicht den, der ihn hat.
    assert c.post(f"/api/portal/verify/{a}", json={"code": codes[portal_store.OTP_MAX_JE_TAG - 1]}).status_code == 200


def test_am_naechsten_tag_geht_es_weiter(portal):
    c, _ = portal
    a = _neu()
    for _ in range(portal_store.OTP_MAX_JE_TAG):
        c.post(f"/api/portal/otp/{a}")
    gestern = (datetime.now(timezone.utc) - timedelta(hours=24, seconds=5)).isoformat()
    with portal_store._conn() as con:
        con.execute("UPDATE portal_ereignisse SET zeit=? WHERE token=?", (gestern, a))
    assert c.post(f"/api/portal/otp/{a}").status_code == 200


def test_pruefcode_verraet_das_merkmal_nicht_und_ist_fest():
    import hub_client
    m = "m" * 43
    assert hub_client.pruefcode(m) == hub_client.pruefcode(m) != hub_client.pruefcode(m + "x")
    # Fester Wert: Der Hub rechnet gleich; ändert sich eine Seite, stimmen die Codes nicht mehr überein.
    assert hub_client.pruefcode("beispiel") == "5392-8AE6"


@pytest.mark.parametrize("marke, schluessel, wartet", [("m" * 43, "", True), ("", "", False), ("m" * 43, "k", False)])
def test_pruefcode_steht_auch_nach_dem_neuladen_da(monkeypatch, marke, schluessel, wartet):
    import asyncio
    import json

    import hub_client
    import settings_store
    from webui.routen import hub
    werte = {"HUB_CLAIM_TOKEN": marke, "HUB_API_KEY": schluessel}
    monkeypatch.setattr(settings_store, "get", lambda k, *a: werte.get(k, ""))
    roh = asyncio.run(hub.api_hub_config_get(user="admin")).body.decode()
    d = json.loads(roh)
    assert d["claim_pending"] is wartet and d["pruefcode"] == (hub_client.pruefcode(marke) if wartet else "")
    assert not marke or marke not in roh, "das Abholmerkmal selbst verlässt das Gateway nicht"
