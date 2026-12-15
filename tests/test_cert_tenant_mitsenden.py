"""Jede Zertifikatsbestellung an den Hub trägt die Tenant-ID des Gateways (extra.tenant_id).

Die Zertifizierungsstelle weist den Endkunden über sie aus. Sie geht nur mit der
Bestellung hinaus; fehlt sie oder ist sie keine GUID, bleibt das Feld weg und der
Hub entscheidet nach seinen Lizenzen.
"""
import asyncio, pathlib, sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))
import hub_client
import settings_store

GUID = "3f2504e0-4f89-11d3-9a0c-0305e82c3301"


class _Antwort:
    status_code = 200
    headers = {"content-type": "application/json"}
    text = "{}"
    def json(self):
        return {"ok": True, "status": "submitted", "order_id": "o1"}


@pytest.fixture
def gesendet(monkeypatch):
    erfasst = {}

    class _Client:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, **kw):
            erfasst["url"], erfasst["json"] = url, kw.get("json")
            return _Antwort()
    monkeypatch.setattr(hub_client.httpx, "AsyncClient", lambda **kw: _Client())
    monkeypatch.setattr(hub_client, "_base", lambda: "https://hub.example")
    monkeypatch.setattr(hub_client, "_key", lambda: "k")
    monkeypatch.setattr(hub_client, "_cert_key", lambda: "k")
    monkeypatch.setattr(hub_client, "_gateway_headers", lambda *a, **kw: {})
    return erfasst


def _tenant(monkeypatch, wert):
    import config
    monkeypatch.setattr(config, "TENANT_ID", "", raising=False)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a: wert if k == "TENANT_ID" else None)


def test_bestellung_traegt_tenant_klein(monkeypatch, gesendet):
    _tenant(monkeypatch, GUID.upper())
    r = asyncio.run(hub_client.cert_order("a@firma.example", "csr"))
    assert r["ok"]
    assert gesendet["url"].endswith("/api/cert/order")
    assert gesendet["json"]["extra"]["tenant_id"] == GUID


def test_vorhandenes_extra_bleibt_und_wird_nicht_veraendert(monkeypatch, gesendet):
    _tenant(monkeypatch, GUID)
    eingabe = {"x": 1}
    asyncio.run(hub_client.cert_order("a@firma.example", "csr", eingabe))
    assert gesendet["json"]["extra"] == {"x": 1, "tenant_id": GUID}
    assert eingabe == {"x": 1}


@pytest.mark.parametrize("wert", ["", None, "kein-guid", GUID + "x"])
def test_ohne_gueltige_tenant_id_bleibt_das_feld_weg(monkeypatch, gesendet, wert):
    _tenant(monkeypatch, wert)
    asyncio.run(hub_client.cert_order("a@firma.example", "csr"))
    assert "tenant_id" not in gesendet["json"]["extra"]


def test_tenant_id_nur_in_der_bestellung():
    """Andere Hub-Aufrufe schicken `tenant_id` nicht aus eigenem Antrieb: nur
    cert_order ruft eigene_tenant_id()."""
    quelle = pathlib.Path(hub_client.__file__).read_text(encoding="utf-8")
    assert quelle.count("= eigene_tenant_id()") == 1
