"""Neue Fassung der Bedingungen für den Zertifikatsbezug: Der Betreiber erfährt es, bevor eine Bestellung scheitert.

Der Text liegt am Hub. Ohne Abfrage im Takt bemerkte das Gateway eine neue Fassung erst an der abgelehnten Bestellung,
auch die der automatischen Erneuerung.
"""
import asyncio
import json

import pytest

import abnahme
import aufgaben
import hub_client
import legal_consent
import scheduler
import zert_bedingungen as zb
from test_seiten import client  # noqa: F401

TEXT = "Nutzungsbedingungen\nStand: Version 3\n\n1. Kosten\nJe Bestellung.\n"


@pytest.fixture
def hub(monkeypatch, tmp_path):
    """Nachgebildeter Hub hinter dem echten hub_client: hält geltende und zugestimmte Fassung."""
    import config
    stand = {"aktuell": "3", "zugestimmt": "2", "text": TEXT, "erreichbar": True, "zugriffe": [], "annehmen": True}
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(legal_consent, "_DB_PATH", tmp_path / "consent.db")
    monkeypatch.setattr(hub_client, "_base", lambda: "https://hub.example")
    monkeypatch.setattr(hub_client, "_key", lambda: "K")
    monkeypatch.setattr(hub_client, "_gateway_headers", lambda key=None: {})

    class _R:
        def __init__(self, daten, code=200):
            self.daten, self.status_code, self.text = daten, code, json.dumps(daten)

        def json(self):
            return self.daten

    class _C:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            if not stand["erreichbar"]:
                raise OSError("kein Netz")
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, headers=None):
            stand["zugriffe"].append(url)
            if url.endswith("/terms"):
                return _R({"version": stand["aktuell"], "text": stand["text"]})
            return _R({"ok": True, "terms_accepted": stand["aktuell"] == stand["zugestimmt"],
                       "terms_accepted_version": stand["zugestimmt"], "terms_current_version": stand["aktuell"]})

        async def post(self, url, headers=None, json=None):
            stand["zugriffe"].append(url)
            if not stand["annehmen"]:
                return _R({"detail": "Konto gesperrt"}, 403)
            stand["zugestimmt"] = json["version"]
            return _R({"ok": True})

    monkeypatch.setattr(hub_client.httpx, "AsyncClient", _C)
    aufgaben.vergessen()
    yield stand
    aufgaben.vergessen()


def _takt():
    scheduler._zert_bedingungen()


def test_neue_fassung_wird_dringende_aufgabe(hub):
    assert zb.offen() is None, "vor der ersten Abfrage nichts behaupten"
    _takt()
    assert (zb.offen()["version"], zb.offen()["previous_version"]) == ("3", "2")
    p = abnahme._vertragsbedingungen()
    assert p["zustand"] == abnahme.OFFEN
    assert "Zertifikatsbezug (Fassung 3)" in p["befund"] and "nicht zur automatischen Erneuerung" in p["befund"]
    assert "über den Hub sind so lange keine neuen Zertifikate bestellbar" in p["befund"]
    (a,) = [a for a in aufgaben.AUFGABEN if a.kennung == "vertragsbedingungen"]
    assert a.dringend and a.pruefung is abnahme._vertragsbedingungen


def test_geltende_fassung_zugestimmt_nichts_offen(hub):
    hub["zugestimmt"] = "3"
    _takt()
    assert zb.offen() is None and abnahme._vertragsbedingungen()["zustand"] == abnahme.OK


def test_nie_zugestimmt_ist_sache_der_ersten_zustimmung(hub):
    hub["zugestimmt"] = ""
    _takt()
    assert zb.offen() is None


def test_hub_nicht_erreichbar_behaelt_den_stand(hub):
    _takt()
    hub["erreichbar"] = False
    _takt()
    assert zb.offen()["version"] == "3"


def test_ohne_anbindung_keine_aufgabe_und_kein_zugriff(hub, monkeypatch):
    _takt()
    hub["zugriffe"].clear()
    monkeypatch.setattr(hub_client, "_key", lambda: "")
    _takt()
    assert zb.offen() is None and hub["zugriffe"] == []


def test_seitenaufbau_fragt_den_hub_nicht(hub):
    _takt()
    hub["zugriffe"].clear()
    zb.offen(), abnahme._vertragsbedingungen()
    assert hub["zugriffe"] == []


def test_aelterer_hub_ohne_fassung_aendert_nichts(hub):
    _takt()
    zb.merken({"ok": True})
    assert zb.offen()["version"] == "3"


def test_zustimmen_ueber_den_dialog(client, hub):                                          # noqa: F811
    _takt()
    (p,) = client.get("/api/legal/pending").json()["pending"]
    d = client.get(f"/api/legal/doc/{p['doc_id']}").json()
    assert d["ok"] and d["klartext"] and d["text"] == TEXT and d["version"] == "3"
    r = client.post("/api/legal/consent", json={"document_id": p["doc_id"], "version": d["version"],
                                                "content_hash": d["content_hash"], "context": "reconsent"}).json()
    assert r["ok"] and hub["zugestimmt"] == "3"
    assert client.get("/api/legal/pending").json()["pending"] == []


@pytest.mark.parametrize("aendern", [{"aktuell": "4"}, {"text": TEXT + "Neu."}])
def test_nur_dem_gezeigten_text_zustimmen(client, hub, aendern):                            # noqa: F811
    d = client.get("/api/legal/doc/cert-terms").json()
    hub.update(aendern)
    r = client.post("/api/legal/consent", json={"document_id": "cert-terms", "version": d["version"],
                                                "content_hash": d["content_hash"]}).json()
    assert not r["ok"] and "neu laden" in r["error"] and hub["zugestimmt"] == "2"


def test_ablehnung_des_hubs_gilt_nicht_als_zustimmung(client, hub):                         # noqa: F811
    _takt()
    hub["annehmen"] = False
    d = client.get("/api/legal/doc/cert-terms").json()
    r = client.post("/api/legal/consent", json={"document_id": "cert-terms", "version": "3",
                                                "content_hash": d["content_hash"]}).json()
    assert not r["ok"] and "Konto gesperrt" in r["error"] and zb.offen()


def test_takt_steht_in_der_schleife():
    import inspect
    assert "_job('_zert_bedingungen', _zert_bedingungen)" in inspect.getsource(scheduler)
    assert scheduler._ZERT_BEDINGUNGEN_INTERVAL <= 86400


def test_beschaedigte_datei_haelt_die_abfrage_nicht_auf(hub):
    zb._pfad().write_text("{kaputt", encoding="utf-8")
    asyncio.run(zb.auffrischen())
    assert zb.offen()["version"] == "3"
