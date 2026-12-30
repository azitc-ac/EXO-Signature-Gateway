"""Rechtstexte: Es gilt die Fassung des Hubs, ohne Update und ohne dass ein Gateway je ohne Text dasteht.

Die Zustimmung hängt an der Prüfsumme des Textes. Zeigte das Gateway einen Text und prüfte gegen die Fassung eines
anderen, stimmte der Betreiber etwas zu, das er nicht gelesen hat, oder die Zahlwege blieben ohne Grund gesperrt.
"""
import asyncio
import hashlib
import json

import pytest

import aufgaben
import hub_client
import legal_consent
import rechtstexte
from test_seiten import client  # noqa: F401

ALT, NEU = "# Bedingungen\n\nFassung eins.\n", "# Bedingungen\n\nFassung zwei.\n"


def _summe(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


@pytest.fixture
def anlage(tmp_path, monkeypatch):
    import config
    import httpx
    legal = tmp_path / "legal" / "de"
    legal.mkdir(parents=True)
    (legal / "b-v1.0.md").write_text(ALT, encoding="utf-8")
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(legal_consent, "_LEGAL_DIR", tmp_path / "legal")
    monkeypatch.setattr(legal_consent, "_DB_PATH", tmp_path / "consent.db")
    monkeypatch.setattr(legal_consent, "CURRENT_DOCUMENTS",
                        {"hub-terms": {"version": "1.0", "label_de": "Bedingungen", "path_de": "de/b-v1.0.md"}})
    monkeypatch.setattr(legal_consent, "CONTEXT_DOCUMENTS", {"billing_charge": ["hub-terms"]})
    monkeypatch.setattr(hub_client, "_base", lambda: "https://hub.example")
    monkeypatch.setattr(hub_client, "_key", lambda: "K")
    hub = {"version": "1.0", "text": ALT, "sha": None, "status": 200, "zugriffe": []}

    class _R:
        def __init__(self, daten):
            self.daten, self.status_code = daten, hub["status"]

        def json(self):
            return self.daten

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

    class _C:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, headers=None):
            hub["zugriffe"].append(url)
            assert not headers, "die Abfrage trägt keine Kundendaten"
            fassung = {"version": hub["version"], "sha256": hub["sha"] or _summe(hub["text"])}
            return _R({**fassung, "text": hub["text"]} if url.endswith("/hub-terms") else {"documents": {"hub-terms": fassung}})
    monkeypatch.setattr(httpx, "AsyncClient", _C)
    aufgaben.vergessen()
    yield hub
    aufgaben.vergessen()


def _takt():
    return asyncio.run(rechtstexte.auffrischen())


def _gilt():
    return legal_consent.fassung("hub-terms"), legal_consent.get_document_text("hub-terms")


def _zustimmen():
    legal_consent.record_consent("hub-terms", legal_consent.fassung("hub-terms"),
                                 legal_consent.compute_document_hash("hub-terms"))


def test_neue_fassung_gilt_ohne_update_und_sperrt_bis_zur_zustimmung(anlage):
    _zustimmen()
    assert _takt() == [] and legal_consent.context_consented("billing_charge")
    anlage.update(version="2.0", text=NEU)
    assert _takt() == ["hub-terms"] and _gilt() == ("2.0", NEU)
    assert not legal_consent.context_consented("billing_charge")
    (offen,) = legal_consent.offene_fassungen()
    assert (offen["version"], offen["previous_version"], offen["content_hash"]) == ("2.0", "1.0", _summe(NEU))
    assert legal_consent.current_versions() == {"hub-terms": "2.0"}
    _zustimmen()
    assert legal_consent.context_consented("billing_charge") and legal_consent.offene_fassungen() == []


def test_unveraenderter_text_wird_nicht_geholt(anlage):
    _takt()
    assert anlage["zugriffe"] == ["https://hub.example/api/legal"]


@pytest.mark.parametrize("stoerung", [{"sha": "0" * 64}, {"version": "../2"}, {"version": ""}, {"text": ""}])
def test_unpassende_antwort_wird_nicht_uebernommen(anlage, stoerung):
    anlage.update({"version": "2.0", "text": NEU, **stoerung})
    if stoerung == {"text": ""}:
        anlage["sha"] = _summe(NEU)
    assert _takt() == [] and _gilt() == ("1.0", ALT)


def test_aelterer_hub_und_ausfall_lassen_den_stand(anlage):
    anlage.update(version="2.0", text=NEU)
    _takt()
    anlage["status"] = 404
    assert _takt() == []
    anlage["status"] = 503
    with pytest.raises(RuntimeError):
        _takt()
    assert _gilt() == ("2.0", NEU)


def test_ohne_anbindung_keine_abfrage(anlage, monkeypatch):
    monkeypatch.setattr(hub_client, "_key", lambda: "")
    assert _takt() == [] and anlage["zugriffe"] == [] and _gilt() == ("1.0", ALT)


def test_neuerer_ausgelieferter_stand_gewinnt(anlage, monkeypatch):
    """Update eines Gateways, das länger nicht nachfragen konnte."""
    anlage.update(version="2.0", text=NEU)
    _takt()
    monkeypatch.setitem(legal_consent.CURRENT_DOCUMENTS["hub-terms"], "version", "10.0")
    assert legal_consent.fassung("hub-terms") == "10.0" and legal_consent.get_document_text("hub-terms") == ALT


@pytest.mark.parametrize("inhalt", ["{kaputt", "[]", json.dumps({"hub-terms": {"version": "2.0", "sha256": _summe(NEU), "text": NEU + "x"}})])
def test_beschaedigter_merker_faellt_auf_den_ausgelieferten_stand_zurueck(anlage, inhalt):
    rechtstexte._pfad().write_text(inhalt, encoding="utf-8")
    assert _gilt() == ("1.0", ALT)


def test_anzeige_und_zustimmung_ueber_die_oberflaeche(client, anlage):                     # noqa: F811
    d = client.get("/api/legal/doc/hub-terms").json()
    anlage.update(version="2.0", text=NEU)
    _takt()
    nutzlast = {"document_id": "hub-terms", "version": d["version"], "content_hash": d["content_hash"]}
    r = client.post("/api/legal/consent", json=nutzlast)
    assert r.status_code == 409 and "Fassung 2.0" in r.json()["detail"], "der gezeigte Text gilt nicht mehr"
    d = client.get("/api/legal/doc/hub-terms").json()
    assert (d["version"], d["text"]) == ("2.0", NEU)
    assert client.post("/api/legal/consent", json={**nutzlast, "version": d["version"], "content_hash": d["content_hash"]}).json()["ok"]


def test_die_geltende_fassung_wird_nirgends_am_hub_vorbei_gelesen():
    """`CURRENT_DOCUMENTS[…]["version"]` ist der ausgelieferte Stand, nicht der geltende."""
    import re
    from pathlib import Path
    app = Path(legal_consent.__file__).parent
    funde = [f"{p.relative_to(app)}: {z.strip()}" for p in app.rglob("*.py") for z in p.read_text(encoding="utf-8").splitlines()
             if re.search(r"""(doc|d|CURRENT_DOCUMENTS\[[^]]+\])\[["']version["']\]""", z) and "legal" in p.read_text(encoding="utf-8")]
    erlaubt = {"legal_consent.py": 2}
    je = {}
    for f in funde:
        if f.split(":")[0] in ("legal_consent.py", "webui/app.py"):
            je[f.split(":")[0]] = je.get(f.split(":")[0], 0) + 1
    assert je == erlaubt, funde


@pytest.fixture
def belege(anlage, monkeypatch):
    """Angebundenes Gateway, dessen Hub Zustimmungen annimmt oder gerade nicht erreichbar ist."""
    import httpx
    monkeypatch.setattr(legal_consent, "CONTEXT_DOCUMENTS", {"hub_connect": ["hub-terms"]})
    hub = {"da": True, "status": 200, "bekam": []}

    class _C(httpx.AsyncClient):
        async def post(self, url, headers=None, json=None):
            if not hub["da"]:
                raise OSError("keine Verbindung")
            if url.endswith("/api/consent-receipts") and hub["status"] == 200:
                hub["bekam"].append([b["doc_version"] for b in json["consent_receipts"]])

            class R:
                status_code, headers, text = hub["status"], {"content-type": "application/json"}, "{}"

                @staticmethod
                def json():
                    return {"ok": True}
            return R()
    monkeypatch.setattr(httpx, "AsyncClient", _C)
    return hub


def _angebunden_zustimmen():
    assert legal_consent.record_consent("hub-terms", "1.0", _summe(ALT), "hub_connect", accepted_by="max")


def test_zustimmung_wird_nachgereicht_bis_der_hub_sie_hat(belege):
    _melden = lambda: asyncio.run(hub_client.belege_nachreichen())                          # noqa: E731
    _melden()
    assert belege["bekam"] == [], "ohne Zustimmung gibt es nichts zu melden"
    _angebunden_zustimmen()
    belege["da"] = False
    _melden()
    belege.update(da=True, status=500)
    _melden()
    assert belege["bekam"] == [] and legal_consent.am_hub() == ""
    belege["status"] = 200
    _melden()
    _melden()
    assert belege["bekam"] == [["1.0"]], "einmal, danach Ruhe"


def test_neue_anbindung_meldet_erneut(belege, monkeypatch):
    _angebunden_zustimmen()
    asyncio.run(hub_client.belege_nachreichen())
    monkeypatch.setattr(hub_client, "_key", lambda: "ANDERER")
    asyncio.run(hub_client.belege_nachreichen())
    assert len(belege["bekam"]) == 2


@pytest.mark.parametrize("vorgang", [
    lambda: hub_client.cert_order("a@firma.at", "CSR"), lambda: hub_client.cert_sammel_start("p", 2),
    lambda: hub_client.billing_auto_setup({}), lambda: hub_client._license_json("kaufen", {})])
def test_vor_jedem_vorgang_mit_zustimmung_wird_nachgereicht(belege, vorgang):
    _angebunden_zustimmen()
    asyncio.run(vorgang())
    assert belege["bekam"] == [["1.0"]]


def test_bestehende_datenbank_bekommt_die_neue_tabelle(anlage):
    import sqlite3
    c = sqlite3.connect(legal_consent._DB_PATH)
    c.execute("CREATE TABLE consents (id INTEGER PRIMARY KEY, document_id TEXT, version TEXT, content_hash TEXT, context TEXT, accepted_at TEXT, accepted_by TEXT)")
    c.execute("PRAGMA user_version = 1")
    c.commit()
    c.close()
    assert legal_consent.am_hub() == ""
    legal_consent.am_hub_merken("x")
    legal_consent.am_hub_merken("y")
    assert legal_consent.am_hub() == "y"
