"""Add-ins hochladen: Der Zugang des Administrators wird nie gespeichert oder protokolliert, jeder Lauf verlangt eine neue
Anmeldung, und ein Fehler bei einem Add-in hält die übrigen nicht auf."""
import asyncio
import base64
import json
import logging

import httpx
import pytest

import addin_hochladen as ah
import arbeiter_pool
import settings_store

TENANT = "11111111-2222-3333-4444-555555555555"
AUSWAHL = [{"art": a, "name": a.title(), "kennung": f"{i}" * 8 + "-0000-4000-8000-000000000000", "fassung": "1.17.5", "xml": f"<OfficeApp>{a}</OfficeApp>"}
           for i, a in enumerate(("verfassen", "knopf", "senden"), 1)]


def _zugang(tid=TENANT):
    teil = base64.urlsafe_b64encode(json.dumps({"tid": tid, "upn": "admin@firma.at"}).encode()).rstrip(b"=").decode()
    return f"eyJkopf.{teil}.GEHEIMESIGNATUR"


class Microsoft:
    """Anmeldung und Katalog. `katalog`: vorhandene Add-ins {Kennung: Fassung}; `antwort`: Ergebniswort je Kennung."""
    def __init__(self):
        self.rufe, self.katalog, self.antwort, self.zugang = [], {}, {}, _zugang()
        self.anmeldung = [{"error": "authorization_pending"}, None]

    def __call__(self, anfrage: httpx.Request) -> httpx.Response:
        pfad = anfrage.url.path
        if pfad.endswith("/devicecode"):
            self.rufe.append("devicecode")
            self.felder = dict(httpx.QueryParams(anfrage.content.decode()))
            return httpx.Response(200, json={"device_code": "GERAETECODE", "user_code": "ABCD1234", "interval": 0, "expires_in": 60,
                                             "verification_uri": "https://microsoft.com/devicelogin"})
        if pfad.endswith("/token"):
            a = self.anmeldung.pop(0) if self.anmeldung else {"error": "authorization_pending"}
            return httpx.Response(400, json=a) if a else httpx.Response(200, json={"access_token": self.zugang})
        assert anfrage.headers["Authorization"] == "Bearer " + self.zugang and anfrage.url.host == "portal.office.com"
        was, d = pfad.rsplit("/", 1)[1], json.loads(anfrage.content)
        self.rufe.append((anfrage.method, was, d))
        if was == "GetAddInDetails":
            return httpx.Response(200, json={"ResponseResult": "Success", "AddInDetails": [
                {"ProductId": k.upper(), "Version": v} for k, v in self.katalog.items()]})
        inhalt = base64.b64decode(d["AddInContents"]).decode()
        a = next(x for x in AUSWAHL if x["xml"] == inhalt)
        wort = self.antwort.get(a["art"], "Success")
        if isinstance(wort, int):
            return httpx.Response(wort, text="<html>")
        if isinstance(wort, Exception):
            raise wort
        return httpx.Response(200, json={"ResponseResult": wort, "ErrorMessages": None})


@pytest.fixture
def ms(monkeypatch, tmp_path):
    m = Microsoft()
    echt = httpx.AsyncClient
    monkeypatch.setattr(ah.httpx, "AsyncClient", lambda **k: echt(transport=httpx.MockTransport(m), **k))
    monkeypatch.setattr(ah, "_tenant", lambda: TENANT)
    monkeypatch.setattr(arbeiter_pool, "_hauptschleife", None)      # kann aus einem anderen Test stehen geblieben sein
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    ah._lauf.clear()
    ah._aufgabe = None
    yield m
    ah._lauf.clear()
    ah._aufgabe = None


def _lauf(auswahl=AUSWAHL):
    async def los():
        erster = dict(await ah.starten(auswahl))
        await asyncio.wait_for(asyncio.wrap_future(ah._aufgabe) if not asyncio.isfuture(ah._aufgabe) else ah._aufgabe, 10)
        return erster, ah.stand()
    return asyncio.run(los())


def _zustand(stand):
    return {a["art"]: a["zustand"] for a in stand["addins"]}


def test_neue_werden_an_alle_verteilt_und_vorhandene_aktualisiert(ms):
    ms.katalog = {AUSWAHL[1]["kennung"]: "1.17.4", AUSWAHL[2]["kennung"]: "1.17.5.0"}
    erster, stand = _lauf()
    assert erster["zustand"] == ah.WARTET and erster["code"] == "ABCD1234"
    assert stand["zustand"] == ah.FERTIG and stand["konto"] == "admin@firma.at" and stand["code"] == ""
    schreibend = [(m, w, d) for m, w, d in ms.rufe[1:] if w != "GetAddInDetails"]
    assert [(m, w) for m, w, _ in schreibend] == [("POST", "UploadAddIn"), ("PUT", "UpdateAddIn")], "aktuelle bleiben unberührt"
    assert schreibend[0][2]["LimitedAvailability"] is False and schreibend[1][2]["ProductId"] == AUSWAHL[1]["kennung"]
    assert "Members" not in schreibend[1][2] and "LimitedAvailability" not in schreibend[1][2], "die Zuweisung bleibt"
    assert "schon aktuell" in stand["addins"][2]["text"]


def test_neuere_fassung_im_admin_center_gilt_als_aktuell_und_wird_gemerkt(ms):
    import addin_verteilung as av
    ms.katalog = {AUSWAHL[0]["kennung"]: "9.0.0.1", AUSWAHL[1]["kennung"]: "1.0.0"}
    _, stand = _lauf()
    assert stand["zustand"] == ah.FERTIG and stand["addins"][0]["text"] == "ist schon aktuell"
    assert [r[1] for r in ms.rufe if r != "devicecode" and r[1] != "GetAddInDetails"] == ["UpdateAddIn", "UploadAddIn"]
    assert av.katalog(AUSWAHL[0]["art"])["version"] == "9.0.0.1"
    for a in AUSWAHL[1:]:
        assert av.im_katalog_aktuell(a["art"], a["fassung"]) is True
    assert av.zuweisung_text(AUSWAHL[2]["art"]) == "alle"


def test_gescheitertes_hochladen_merkt_nichts(ms):
    import addin_verteilung as av
    ms.antwort = {"knopf": "FailedManifestValidation"}
    _lauf()
    assert av.katalog("knopf") == {} and av.katalog("verfassen")["version"]


@pytest.mark.parametrize("stoerung", ["FailedManifestValidation", 500, httpx.ConnectError("weg")])
def test_fehler_bei_einem_haelt_die_anderen_nicht_auf(ms, stoerung):
    ms.antwort = {"knopf": stoerung}
    _, stand = _lauf()
    assert _zustand(stand) == {"verfassen": ah.FERTIG, "knopf": ah.FEHLER, "senden": ah.FERTIG}
    assert stand["zustand"] == ah.FEHLER and stand["addins"][1]["text"] and "von Hand" in stand["text"]


def test_zugang_steht_nirgends(ms, caplog, tmp_path):
    """Weder im Stand für die Oberfläche noch im Modul, Protokoll oder in einer Datei — auch nicht nach einem Fehler."""
    ms.antwort = {"knopf": 500, "senden": httpx.ReadError("Bearer " + ms.zugang)}
    with caplog.at_level(logging.DEBUG):
        _, stand = _lauf()
    geheim = (ms.zugang, "GEHEIMESIGNATUR", "GERAETECODE")
    dateien = "".join(p.read_text(encoding="utf-8", errors="replace") for p in tmp_path.rglob("*") if p.is_file())
    module = repr({k: v for k, v in vars(ah).items() if not k.startswith("__")})
    for ort, text in (("Stand", json.dumps(stand)), ("Protokoll", caplog.text), ("Dateien", dateien), ("Modul", module)):
        assert not [g for g in geheim if g in text], ort
    assert "offline_access" not in ms.felder["scope"], "ohne Recht, die Anmeldung zu erneuern"


def test_jeder_lauf_verlangt_eine_neue_anmeldung(ms):
    _lauf()
    ms.anmeldung = [None]
    _lauf()
    assert ms.rufe.count("devicecode") == 2
    ms.anmeldung = [{"error": "authorization_declined"}]
    vorher = len([r for r in ms.rufe if r != "devicecode"])
    _, stand = _lauf()
    assert stand["zustand"] == ah.FEHLER and "abgelehnt" in stand["text"]
    assert len([r for r in ms.rufe if r != "devicecode"]) == vorher, "ohne Anmeldung kein Aufruf"


def test_konto_eines_anderen_tenants_wird_abgelehnt(ms):
    ms.zugang = _zugang("99999999-2222-3333-4444-555555555555")
    _, stand = _lauf()
    assert stand["zustand"] == ah.FEHLER and "anderen Tenant" in stand["text"]
    assert ms.rufe == ["devicecode"]


def test_bedingter_zugriff_nennt_den_handweg(ms):
    ms.anmeldung = [{"error": "access_denied", "error_codes": [53003]}]
    _, stand = _lauf()
    assert "bedingten Zugriff" in stand["text"] and "von Hand" in stand["text"]


def test_nur_ein_lauf_zur_zeit_und_abbrechen_beim_warten(ms):
    ms.anmeldung = []

    async def los():
        await ah.starten(AUSWAHL)
        with pytest.raises(ah.Abbruch):
            await ah.starten(AUSWAHL)
        assert ah.abbrechen() == {"zustand": ""}
        await asyncio.sleep(0.05)
        assert ah._aufgabe.done()
        ms.anmeldung = [None]
        await ah.starten(AUSWAHL)
        await ah._aufgabe
        return ah.stand()
    assert asyncio.run(los())["zustand"] == ah.FERTIG


# ── Route und Oberfläche ─────────────────────────────────────────────────────

def test_routen_nur_fuer_die_verwaltung():
    from webui.deps import _require_admin
    from webui.routen import addin_hochladen as r
    assert len(r.router.routes) == 3
    for weg in r.router.routes:
        assert _require_admin in [d.call for d in weg.dependant.dependencies], weg.path


def test_auswahl_nimmt_kennung_und_fassung_aus_dem_manifest(ms, monkeypatch):
    import addin_umstieg
    from webui.routen import addin_hochladen as r
    alle = r.auswahl("https://gateway.firma.at", ["verfassen", "knopf", "senden", "teams"])
    assert [a["art"] for a in alle] == ["verfassen", "knopf", "senden"]
    for a in alle:
        assert f"<Id>{a['kennung']}</Id>" in a["xml"] and a["fassung"] and f"<Version>{a['fassung']}" in a["xml"]
    monkeypatch.setattr(addin_umstieg, "gesperrt", lambda: True)
    assert [a["art"] for a in r.auswahl("https://gateway.firma.at", ["verfassen", "knopf"])] == ["verfassen"]


def test_hochgeladen_wird_mit_der_eingestellten_adresse(ms, monkeypatch):
    """Wer das Gateway intern öffnet, darf kein Manifest mit dem internen Namen an alle verteilen."""
    from fastapi.testclient import TestClient
    from webui.app import app
    from webui.deps import _require_admin
    monkeypatch.setitem(settings_store._data, "PUBLIC_HOSTNAME", "gateway.firma.at")
    gesehen = []

    async def starten(auswahl):
        gesehen.extend(auswahl)
        return {"zustand": "wartet", "addins": []}
    monkeypatch.setattr(ah, "starten", starten)
    app.dependency_overrides[_require_admin] = lambda: "admin"
    try:
        r = TestClient(app, base_url="http://10.99.0.5").post("/api/setup/addin/hochladen", json={"arten": ["verfassen", "senden"]})
    finally:
        app.dependency_overrides.pop(_require_admin, None)
    assert r.status_code == 200, r.text
    assert len(gesehen) == 2 and all("https://gateway.firma.at/" in a["xml"] and "10.99.0.5" not in a["xml"] for a in gesehen)


pytest.importorskip("playwright")
pytest.importorskip("uvicorn")
from test_ui_browser import browser, seite, server  # noqa: E402,F401


@pytest.mark.parametrize("breite", [1280, 393])
def test_ablauf_in_der_einrichtung(seite, monkeypatch, tmp_path, breite):  # noqa: F811
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")   # parallele Läufe teilen sich die Datei
    for k, v in {"CLIENT_ID": "x", "TENANT_ID": TENANT, "TENANT_DOMAIN": "firma.example", "ADDIN_ENABLED": True,
                 "ADDIN_BASE_URL": "https://gateway.firma.at"}.items():
        monkeypatch.setitem(settings_store._data, k, v)
    folge = [{"zustand": ""}]
    gesendet = []

    def stand(zustand, *addins, **k):
        return {"zustand": zustand, "code": "", "adresse": "https://microsoft.com/devicelogin", "konto": "", "text": "",
                "addins": [{"art": a, "name": a, "fassung": "1", "zustand": z, "text": t} for a, z, t in addins], **k}

    def antwort(r):
        if r.request.method == "POST":
            gesendet.append(r.request.post_data_json)
            folge[0] = stand("wartet", code="ABCD1234")
        r.fulfill(json={"ok": True, "lauf": folge[0]})

    def vorher(pg):
        pg.route("**/api/setup/addin/hochladen", antwort)
        pg.route("**/api/setup/addin/stand", lambda r: r.fulfill(json={"ok": True, "farbe": "aus", "text": "–"}))
    pg = seite("/setup#addin-hochladen", breite=breite, vorher=vorher)
    pg.locator(".addin-hoch-art[value=knopf]").uncheck()
    pg.locator("#addin-hoch-btn").click()
    pg.locator("#addin-hoch-code").wait_for(state="visible")
    assert gesendet == [{"arten": ["verfassen", "senden"]}] and pg.inner_text("#addin-hoch-wert") == "ABCD1234"
    assert pg.is_disabled("#addin-hoch-btn")
    folge[0] = stand("fehler", ("verfassen", "fertig", "aktualisiert"), ("senden", "fehler", "Microsoft lehnt das Manifest ab."), text="Nicht alles hat geklappt.")
    pg.locator("#addin-hoch-stand", has_text="Nicht alles").wait_for(timeout=8000)
    assert pg.locator("#addin-hoch-code").is_hidden() and pg.is_enabled("#addin-hoch-btn")
    assert "✓ aktualisiert" in pg.inner_text(".addin-hoch-zeile[data-art=verfassen]")
    assert "✗ Microsoft lehnt" in pg.inner_text(".addin-hoch-zeile[data-art=senden]")
    assert pg.evaluate("document.documentElement.scrollWidth") <= breite
    pg.context.close()
