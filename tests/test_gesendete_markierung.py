"""Erneut gesendete Mails laufen durchs Gateway, weil die Kopie in „Gesendete Elemente“ keine Markierung mehr trägt."""
import asyncio
import json
import re
import urllib.parse

import httpx
import pytest

import gesendete_markierung as gm
import graph_client
import handler
import loop_detector
import settings_store

PROP = gm._NS + "x-sig-applied"
MID = "<m1@firma.example>"


@pytest.fixture
def postfach(monkeypatch):
    """„Gesendete Elemente“ mit den Regeln von Graph: Die Markierung kommt nur mit $expand mit."""
    class P(dict):
        modus, fehler = "graph_plus", False

        def legen(self, i, angelegt, marke=None):
            self[i] = {"id": i, "createdDateTime": angelegt, "marke": marke}

    p = P()
    echt = httpx.AsyncClient

    def antwort(req):
        ziel = urllib.parse.unquote(str(req.url))
        if req.method == "GET":
            mit = "$expand=singleValueExtendedProperties" in ziel and "00020386" in ziel
            return httpx.Response(200, json={"value": [
                {"id": e["id"], "createdDateTime": e["createdDateTime"],
                 **({"singleValueExtendedProperties": [{"id": PROP, "value": e["marke"]}]} if mit and e["marke"] else {})}
                for e in p.values()]})
        i = req.url.path.rsplit("/", 1)[-1]
        if req.method == "DELETE":
            del p[i]
            return httpx.Response(204)
        rumpf = json.loads(req.content)
        if "singleValueExtendedProperties" in rumpf:
            if p.fehler:
                return httpx.Response(403, json={})
            p[i]["marke"] = rumpf["singleValueExtendedProperties"][0]["value"]
        return httpx.Response(200, json={})

    async def tok():
        return "T"

    async def schlafen(_s):
        return None
    monkeypatch.setattr(graph_client, "_acquire_token_async", tok)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **k: echt(transport=httpx.MockTransport(antwort)))
    monkeypatch.setattr(handler.asyncio, "sleep", schlafen)
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: p.modus)
    p.aufraeumen = lambda **k: asyncio.run(handler._cleanup_sent_item("a@firma.example", MID, "<p>x</p>", **k))
    return p


def test_kopie_verliert_die_markierung(postfach):
    postfach.legen("orig", "2026-12-24T10:00:00Z")
    postfach.legen("kopie", "2026-12-24T10:00:04Z", loop_detector.marker_wert())
    postfach.aufraeumen()
    assert list(postfach) == ["kopie"]
    marke = postfach["kopie"]["marke"]
    assert not re.search(loop_detector.marker_muster(), marke) and "1" not in marke, "alte Regeln prüfen unverankert auf 1"


def test_einzelne_kopie_ohne_original_wird_am_ende_entwertet(postfach):
    postfach.legen("kopie", "2026-12-24T10:00:04Z", loop_detector.marker_wert())
    postfach.aufraeumen()
    assert postfach["kopie"]["marke"] == gm.ENTWERTET


def test_bleibt_das_original_gibt_es_nichts_zu_entwerten(postfach):
    postfach.legen("orig", "2026-12-24T10:00:00Z")
    postfach.legen("kopie", "2026-12-24T10:00:04Z", loop_detector.marker_wert())
    postfach.aufraeumen(nur_duplikate=True, behalten="original")
    assert list(postfach) == ["orig"]


def test_scheitert_das_entwerten_steht_es_im_protokoll(postfach, caplog):
    postfach.fehler = True
    postfach.legen("orig", "2026-12-24T10:00:00Z")
    postfach.legen("kopie", "2026-12-24T10:00:04Z", loop_detector.marker_wert())
    postfach.aufraeumen()
    assert list(postfach) == ["kopie"] and "Markierung nicht entfernt" in caplog.text


def test_im_smtp_modus_kein_zusaetzlicher_aufruf(postfach, monkeypatch):
    postfach.modus = "smtp"
    monkeypatch.setattr(gm, "nachziehen", lambda *a: pytest.fail("im SMTP-Modus gibt es keine Kopie des Gateways"))
    postfach.legen("orig", "2026-12-24T10:00:00Z")
    postfach.aufraeumen()


def test_fremde_eigenschaften_und_werte_bleiben(postfach):
    fremd = {"id": "x", "createdDateTime": "2026-12-24T10:00:00Z", "singleValueExtendedProperties": [
        {"id": gm._NS + "x-anderes", "value": loop_detector.marker_wert()}, {"id": PROP, "value": "1-fremdertenant"}]}
    assert gm.zu_aendern(fremd) == []
