"""Rechnungen des Kontos im Gateway: Liste, PDF und Bezahlen. Wem ein Beleg gehört, entscheidet der Hub."""
import asyncio
import re

import httpx
import pytest

import hub_client
from test_seiten import client  # noqa: F401
from test_ui_browser import browser, seite, server  # noqa: F401

PDF = b"%PDF-1.4 Probe"


@pytest.fixture
def hub(monkeypatch):
    """Hub als Attrappe: `antwort` je Pfad, `rufe` hält Adressen und Köpfe fest."""
    stand = {"antwort": {}, "rufe": []}
    echt = httpx.AsyncClient

    def handler(req):
        stand["rufe"].append((req.url.path, dict(req.url.params), req.headers.get("authorization") or req.headers.get("x-api-key") or ""))
        a = stand["antwort"].get(req.url.path)
        if isinstance(a, Exception):
            raise a
        return a or httpx.Response(404, json={"detail": "Not Found"})
    monkeypatch.setattr(httpx, "AsyncClient", lambda **k: echt(transport=httpx.MockTransport(handler), **k))
    monkeypatch.setattr(hub_client, "_base", lambda: "https://hub.example")
    monkeypatch.setattr(hub_client, "_key", lambda: "K")
    return stand


def _lauf(x):
    return asyncio.run(x)


def test_liste_wird_durchgereicht_und_ein_aelterer_hub_ist_kein_fehler(hub):
    assert _lauf(hub_client.billing_invoices(1))["unbekannt"] is True
    hub["antwort"]["/api/billing/invoices"] = httpx.Response(200, json={"ok": True, "gesamt": 1, "seite": 2, "seiten": 2, "rechnungen": [{"id": "in_1"}]})
    d = _lauf(hub_client.billing_invoices(2))
    assert d["gesamt"] == 1 and hub["rufe"][-1][1] == {"seite": "2"} and hub["rufe"][-1][2]
    hub["antwort"]["/api/billing/invoices"] = httpx.Response(503, json={"detail": "Wartung"})
    assert _lauf(hub_client.billing_invoices(1)) == {"ok": False, "error": "Wartung"}


@pytest.mark.parametrize("kennung", ["", "../../admin", "in_1/../x", "in 1", "a" * 81, "in_1?x=1"])
def test_unsinnige_kennung_geht_nie_hinaus(hub, kennung):
    assert _lauf(hub_client.billing_invoice_pdf(kennung))[0] == b"" and not _lauf(hub_client.billing_invoice_zahlen(kennung))["ok"]
    assert hub["rufe"] == []


def test_pdf_nur_wenn_es_eins_ist(hub):
    weg = "/api/billing/invoices/in_1/pdf"
    hub["antwort"][weg] = httpx.Response(200, content=PDF)
    assert _lauf(hub_client.billing_invoice_pdf("in_1")) == (PDF, "")
    for antwort in (httpx.Response(200, text="<html>Anmeldung</html>"), httpx.Response(404, json={"detail": "Diese Rechnung gibt es nicht."}),
                    httpx.ConnectError("weg")):
        hub["antwort"][weg] = antwort
        daten, meldung = _lauf(hub_client.billing_invoice_pdf("in_1"))
        assert daten == b"" and meldung


def test_bezahlseite_nur_https(hub):
    weg = "/api/billing/invoices/in_1/zahlen"
    hub["antwort"][weg] = httpx.Response(200, json={"ok": True, "url": "https://pay.example/x"})
    assert _lauf(hub_client.billing_invoice_zahlen("in_1"))["url"] == "https://pay.example/x"
    hub["antwort"][weg] = httpx.Response(200, json={"ok": True, "url": "javascript:alert(1)"})
    assert not _lauf(hub_client.billing_invoice_zahlen("in_1"))["ok"]


def test_route_liefert_datei_mit_sauberem_namen(client, monkeypatch):  # noqa: F811
    async def pdf(k):
        return (PDF, "") if k == "in_1" else (b"", "Diese Rechnung gibt es nicht.")
    monkeypatch.setattr(hub_client, "billing_invoice_pdf", pdf)
    r = client.get("/api/hub/billing/invoices/in_1/pdf", params={"nummer": 'RG-1"\r\nX: 1/../a'})
    assert r.status_code == 200 and r.content == PDF and "no-store" in r.headers["cache-control"] and "x" not in {k for k in r.headers if k == "x"}
    assert re.fullmatch(r'attachment; filename="[A-Za-z0-9._-]+\.pdf"', r.headers["content-disposition"])
    assert client.get("/api/hub/billing/invoices/in_2/pdf").status_code == 502


ZEILEN = [
    {"id": "in_3", "nummer": "RG-0003", "typ": "rechnung", "datum": "2026-12-30", "betrag_cents": 7959, "art_text": "Monatsrechnung", "zustand": "offen",
     "faellig": "2027-01-13", "offen_cents": 7959, "zu_nummer": ""},
    {"id": "cn_1", "nummer": "GS-0001", "typ": "gutschrift", "datum": "2026-12-29", "betrag_cents": -500, "art_text": "Zertifikate", "zustand": "bezahlt",
     "faellig": "", "offen_cents": 0, "zu_nummer": "RG-0001"},
    {"id": "in_1", "nummer": "RG-<b>1", "typ": "rechnung", "datum": "2026-12-28", "betrag_cents": 1190, "art_text": "Zertifikate", "zustand": "bezahlt",
     "faellig": "", "offen_cents": 0, "zu_nummer": ""}]


def _oeffnen(seite, liste, breite=1280, pdf=None):  # noqa: F811
    def vorher(pg):
        pg.route("**/api/hub/billing/me", lambda r: r.fulfill(json={"ok": True, "billing_mode": "prepaid", "ledger": [], "rueckzahlungen": []}))
        pg.route("**/api/hub/billing/auto", lambda r: r.fulfill(json={"ok": True, "enabled": True, "last4": "4242", "stripe_enabled": True}))
        pg.route("**/api/hub/billing/invoices?*", lambda r: r.fulfill(**(liste if "status" in liste else {"json": liste})))
        pg.route("**/api/hub/billing/invoices/*/pdf*", lambda r: r.fulfill(**(pdf or {"status": 200, "body": PDF, "content_type": "application/pdf"})))
    pg = seite("/settings/connect", breite=breite, vorher=vorher)
    pg.evaluate("document.getElementById('zahlungsmittel').hidden = false; window._fertig = acctLoad()")
    pg.evaluate("window._fertig")
    return pg


@pytest.mark.parametrize("breite", [1280, 393])
def test_liste_in_der_oberflaeche(seite, breite):  # noqa: F811
    pg = _oeffnen(seite, {"ok": True, "gesamt": 30, "seite": 1, "seiten": 2, "rechnungen": ZEILEN}, breite)
    box = pg.locator("#acct-rechnungen")
    text = box.inner_text()
    assert "Rechnung RG-0003" in text and "offen" in text and "fällig am" in text and "79,59" in text
    assert "Gutschrift GS-0001" in text and "zu Rechnung RG-0001" in text and "−5,00" in text and "RG-<b>1" in text, "Fremdes bleibt Text"
    assert box.locator("button", has_text="Bezahlen").count() == 1 and box.locator("button", has_text="PDF").count() == 3
    assert box.locator("button", has_text="Ältere").count() == 1 and box.locator("button", has_text="Neuere").count() == 0
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    with pg.expect_download() as dl:
        box.locator("button", has_text="PDF").first.click()
    assert dl.value.suggested_filename == "RG-0003.pdf"


def test_keine_rechnung_steht_da_und_fehler_mit_grund(seite):  # noqa: F811
    pg = _oeffnen(seite, {"ok": True, "gesamt": 0, "seite": 1, "seiten": 1, "rechnungen": []})
    assert pg.inner_text("#acct-rechnungen").strip() == "Noch keine Rechnungen." and pg.is_hidden("#acct-rechnungen-msg")
    pg = _oeffnen(seite, {"ok": True, "unbekannt": True, "gesamt": 0, "seite": 1, "seiten": 1, "rechnungen": []})
    assert pg.is_hidden("#acct-rechnungen"), "der Hub kennt die Liste noch nicht: nichts behaupten"
    pg = _oeffnen(seite, {"ok": False, "error": "Wartung"})
    assert "Wartung" in pg.inner_text("#acct-rechnungen-msg")
    pg = _oeffnen(seite, {"ok": True, "gesamt": 3, "seite": 1, "seiten": 1, "rechnungen": ZEILEN}, pdf={"status": 502, "json": {"detail": "x"}})
    pg.locator("#acct-rechnungen button", has_text="PDF").first.click()
    pg.locator("#acct-rechnungen-msg", has_text="gerade nicht abrufbar").wait_for()


def test_blaettern_und_bezahlen(seite):  # noqa: F811
    pg = _oeffnen(seite, {"ok": True, "gesamt": 30, "seite": 1, "seiten": 2, "rechnungen": ZEILEN})
    pg.context.route("https://pay.example/**", lambda r: r.fulfill(status=200, body="Bezahlen", content_type="text/html"))
    pg.route("**/api/hub/billing/invoices/in_3/zahlen", lambda r: r.fulfill(json={"ok": True, "url": "https://pay.example/x"}))
    with pg.expect_popup() as neu:
        pg.locator("#acct-rechnungen button", has_text="Bezahlen").click()
    neu.value.wait_for_url("https://pay.example/x")
    pg.locator("#acct-rechnungen-msg", has_text="im neuen Tab offen").wait_for()
    with pg.expect_request("**/api/hub/billing/invoices?seite=2"):
        pg.locator("#acct-rechnungen button", has_text="Ältere").click()
