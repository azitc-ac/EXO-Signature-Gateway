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
    # Nachlesen aus Exchange: `zugewiesen` = ProvidedTo je Art; fehlt die Art, nennt Exchange das Add-in noch nicht.
    import health_check
    m.zugewiesen, m.gelesen = {a["art"]: "Everyone" for a in AUSWAHL}, 0

    def lesen():
        import addin_verteilung as av
        m.gelesen += 1
        if isinstance(m.zugewiesen, Exception):
            raise m.zugewiesen
        if isinstance(m.zugewiesen, str):
            return {"ok": False, "fehler": m.zugewiesen}
        for a in AUSWAHL:
            if not (av.katalog(a["art"]).get("zuweisung") or {}).get("gesendet"):
                continue
            an = m.zugewiesen.get(a["art"])
            av.katalog_gelesen(a["art"], a["fassung"] if an is not None else "", zuweisung=None if an is None else {"an": an})
        return {"ok": True, "fehler": ""}
    monkeypatch.setattr(health_check, "katalog_lesen_sync", lesen)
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


def test_allen_zugewiesen_steht_erst_da_wenn_exchange_es_bestaetigt(ms):
    import addin_verteilung as av
    _, stand = _lauf()
    assert ms.gelesen == 1 and stand["zustand"] == ah.FERTIG
    assert {a["text"] for a in stand["addins"]} == {"hochgeladen und allen Benutzern zugewiesen"}
    assert "bestätigt" not in stand["text"] and av.zuweisung_text("knopf") == "alle"


@pytest.mark.parametrize("antwort", ["Exchange nicht erreichbar", RuntimeError("weg"), {}, {a["art"]: "" for a in AUSWAHL}])
def test_unbestaetigte_zuweisung_wird_so_genannt(ms, antwort):
    """Abfrage scheitert, Exchange nennt das Add-in noch nicht oder nennt keine Zuweisung."""
    import addin_verteilung as av
    ms.zugewiesen = antwort
    _, stand = _lauf()
    assert stand["zustand"] == ah.FERTIG and "noch nicht bestätigt" in stand["text"]
    for a in stand["addins"]:
        assert "noch nicht bestätigt" in a["text"] and "allen Benutzern zugewiesen" not in a["text"]
        assert av.zuweisung_text(a["art"]) == "" and av.katalog(a["art"])["version"] == "1.17.5", "hochgeladen ist es"


def test_falsche_zuweisung_ist_ein_fehler_mit_naechstem_schritt(ms):
    ms.zugewiesen["knopf"] = "SpecificUsers"
    _, stand = _lauf()
    assert _zustand(stand) == {"verfassen": ah.FERTIG, "knopf": ah.FEHLER, "senden": ah.FERTIG}
    assert "bestimmte Benutzer (0)" in stand["addins"][1]["text"] and stand["zustand"] == ah.FEHLER
    assert "Integrierte Apps" in stand["text"] and ah.HANDWEG not in stand["text"], "noch einmal hochladen hülfe nicht"


def test_neue_fassung_liest_keine_zuweisung_nach(ms):
    ms.katalog = {a["kennung"]: "1.17.4" for a in AUSWAHL}
    _, stand = _lauf()
    assert ms.gelesen == 0 and {a["text"] for a in stand["addins"]} == {"aktualisiert, die Zuweisung bleibt"}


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
    assert len(r.router.routes) == 6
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


def _zeile(art, status, admin="1.17.0", **k):
    return {"art": art, "name": art.title(), "gateway": "1.17.5", "admin": admin, "status": status, "hinweis": "",
            "verteilt": 3, "gesamt": 30, **k}


@pytest.fixture
def einrichtung(seite, monkeypatch, tmp_path):  # noqa: F811
    """Öffnet die Einrichtung mit nachgestellten Antworten. `lage`: {"stand": Übersicht, "lauf": Lauf}, änderbar."""
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")   # parallele Läufe teilen sich die Datei
    for k, v in {"CLIENT_ID": "x", "TENANT_ID": TENANT, "TENANT_DOMAIN": "firma.example", "ADDIN_ENABLED": True,
                 "ADDIN_BASE_URL": "https://gateway.firma.at"}.items():
        monkeypatch.setitem(settings_store._data, k, v)
    lage = {"lauf": {"zustand": ""}, "gesendet": []}

    def antwort(r):
        if r.request.method == "POST":
            lage["gesendet"].append(r.request.post_data_json["arten"])
            lage["lauf"] = _laufstand("wartet", code="ABCD1234")
        r.fulfill(json={"ok": True, "lauf": lage["lauf"]})

    def oeffnen(*zeilen, breite=1280):
        lage["stand"] = _stand(*zeilen)

        def vorher(pg):
            pg.route("**/api/setup/addin/hochladen", antwort)
            pg.route("**/api/setup/addin/stand", lambda r: r.fulfill(json={"ok": True, "farbe": "aus", "text": "–"}))
            pg.route("**/api/setup/addin/uebersicht", lambda r: r.fulfill(json={"ok": True, **lage["stand"]}))
        pg = seite("/setup#addin-hochladen", breite=breite, vorher=vorher)
        pg.evaluate("_addinStandHolen()")
        pg.locator("#addin-zeilen tr").nth(len(zeilen) - 1).wait_for()
        return pg, lage
    return oeffnen


def _stand(*zeilen):
    return {"zeilen": list(zeilen), "noetig": sum(z["status"] == "noetig" for z in zeilen),
            "unbekannt": sum(z["status"] == "unbekannt" for z in zeilen), "gelesen": "24.12.2026 00:41"}


def _laufstand(zustand, *addins, **k):
    return {"zustand": zustand, "code": "", "adresse": "about:blank#anmeldung", "konto": "", "text": "",
            "addins": [{"art": a, "name": a, "fassung": "1", "zustand": z, "text": t} for a, z, t in addins], **k}


@pytest.mark.parametrize("breite", [1280, 393])
def test_alle_mit_einer_anmeldung(einrichtung, breite):
    pg, lage = einrichtung(_zeile("verfassen", "noetig"), _zeile("knopf", "aktuell", "1.17.5"), _zeile("senden", "noetig"), breite=breite)
    assert "Ja, bei 2 von 3 Add-ins" in pg.inner_text("#addin-noetig")
    assert pg.inner_text("#addin-hoch-alle") == "Alle hochladen (2)"
    assert pg.locator("#addin-zeilen button").count() == 2, "je veraltetem Add-in bleibt der eigene Knopf"
    assert pg.evaluate("document.documentElement.scrollWidth") <= breite
    pg.click("#addin-hoch-alle")
    pg.locator("#addin-hoch-code").wait_for(state="visible")
    assert lage["gesendet"] == [["verfassen", "senden"]] and pg.inner_text("#addin-hoch-wert") == "ABCD1234"
    assert pg.is_disabled("#addin-hoch-alle") and pg.is_disabled("tr[data-art=verfassen] button")
    vorher = pg.url
    with pg.context.expect_page() as fenster:
        pg.click("#addin-hoch-link")
    assert fenster.value.url.endswith("#anmeldung") and pg.url == vorher, "die Anmeldung öffnet ein eigenes Fenster"
    lage["stand"] = _stand(_zeile("verfassen", "aktuell", "1.17.5"), _zeile("knopf", "aktuell", "1.17.5"), _zeile("senden", "noetig"))
    lage["lauf"] = _laufstand("fehler", ("verfassen", "fertig", "aktualisiert"), ("senden", "fehler", "Microsoft lehnt das Manifest ab."),
                              text="Nicht alles hat geklappt.")
    pg.locator("#addin-noetig", has_text="Ja, bei 1 von 3").wait_for(timeout=8000)
    assert "Nicht alles" in pg.inner_text("#addin-hoch-stand") and pg.locator("#addin-hoch-code").is_hidden()
    assert "✗ Microsoft lehnt" in pg.inner_text("tr[data-art=senden]") and "aktuell" in pg.inner_text("tr[data-art=verfassen]")
    assert pg.locator("#addin-hoch-alle").is_hidden() and pg.is_enabled("tr[data-art=senden] button")
    pg.context.close()


def test_ein_knopf_je_zeile_laedt_nur_dieses(einrichtung):
    pg, lage = einrichtung(_zeile("verfassen", "noetig", ""), _zeile("senden", "aktuell", "1.17.5"))
    assert pg.locator("#addin-hoch-alle").is_hidden() and pg.inner_text("#addin-zeilen button") == "Hochladen"
    pg.click("#addin-zeilen button")
    pg.locator("#addin-hoch-code").wait_for(state="visible")
    assert lage["gesendet"] == [["verfassen"]]
    pg.context.close()


def test_nichts_zu_tun_und_erklaerung_zu_verteilt(einrichtung):
    hinweis = "Im Admin Center liegt eine neuere Fassung (1.18.0)."
    pg, _ = einrichtung(_zeile("verfassen", "aktuell", "1.18.0", hinweis=hinweis), _zeile("senden", "aktuell", "1.17.5"))
    assert "Nein. Alle Add-ins" in pg.inner_text("#addin-noetig") and pg.locator("#addin-zeilen button").count() == 0
    assert hinweis in pg.inner_text("tr[data-art=verfassen]") and "3 / 30" in pg.inner_text("tr[data-art=senden]")
    assert pg.locator("#addin-verteilt-info").is_hidden()
    pg.click(".addin-info")
    assert "100 % sind selten" in pg.inner_text("#addin-verteilt-info")
    pg.context.close()


# ── Übersicht je Add-in ──────────────────────────────────────────────────────

@pytest.fixture
def messung(ms, monkeypatch, tmp_path):
    import addin_laufzeit as al
    monkeypatch.setattr(al, "_DB", tmp_path / "laufzeit.db")
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG", {
        "a@firma.at": {"sig": True}, "b@firma.at": {"sig": True}, "nur-durch@firma.at": {"verarbeiten": True}})
    return al


def _katalog(**k):
    from datetime import datetime, timezone
    jetzt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    settings_store._data["_ADDIN_KATALOG"] = {art: {"version": v, "gesehen": jetzt, "gelesen": jetzt, "zuweisung": {"an": z}}
                                              for art, (v, z) in k.items()}


def test_uebersicht_je_lage(messung):
    import addin_verteilung as av
    _katalog(verfassen=("1.17.5.0", "Everyone"), knopf=("1.18.0", "Everyone"), senden=("1.17.4", "Everyone"))
    addins = [{"art": a, "name": a, "fassung": "1.17.5", "grund": "neues Symbol"} for a in ("verfassen", "knopf", "senden")]
    u = av.uebersicht(addins)
    z = {x["art"]: x for x in u["zeilen"]}
    assert [z[a]["status"] for a in ("verfassen", "knopf", "senden")] == ["aktuell", "aktuell", "noetig"] and u["noetig"] == 1
    assert "neuere Fassung (1.18.0)" in z["knopf"]["hinweis"] and z["verfassen"]["hinweis"].startswith("wird verteilt seit")
    assert z["senden"]["hinweis"] == "neues Symbol" and z["senden"]["gesamt"] == 2, "nur Postfächer mit Signatur oder S/MIME"
    settings_store._data["_ADDIN_KATALOG"] = {}
    assert av.uebersicht(addins)["unbekannt"] == 3


def test_verteilt_zaehlt_benutzung_seit_dem_hochladen(messung):
    """Wer das Add-in am selben Tag schon VOR dem Hochladen benutzt hat, zählt beim nächsten Öffnen danach."""
    from datetime import datetime, timedelta, timezone

    import addin_verteilung as av
    jetzt = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    addins = [{"art": "knopf", "name": "k", "fassung": "1.17.5", "grund": ""}]
    messung.benutzt("a@firma.at", "knopf", jetzt - timedelta(hours=2))
    messung.benutzt("nur-durch@firma.at", "knopf", jetzt + timedelta(hours=1))
    _katalog(knopf=("1.17.5", "Everyone"))
    settings_store._data["_ADDIN_KATALOG"]["knopf"]["gesehen"] = jetzt.strftime("%Y-%m-%dT%H:%M:%SZ")
    assert av.uebersicht(addins)["zeilen"][0]["verteilt"] == 0
    messung.benutzt("a@firma.at", "knopf", jetzt + timedelta(hours=1))
    assert av.uebersicht(addins)["zeilen"][0]["verteilt"] == 1
    messung.gesehen("b@firma.at", "PC", "1.17.5", jetzt + timedelta(hours=1), gateway="1.17.5")
    assert messung.benutzt_seit("verfassen", jetzt.isoformat()) == {"b@firma.at"}


def test_gescheiterte_abfrage_zeigt_nicht_den_alten_stand(messung, monkeypatch):
    """Ein Add-in ist im Admin Center gelöscht, die Abfrage scheitert: „aktuell“ wäre falsch, und die Uhrzeit der anderen täuscht."""
    import addin_verteilung as av
    import health_check
    _katalog(verfassen=("1.17.56.1", "Everyone"), senden=("1.17.5", "Everyone"))
    settings_store._data["_ADDIN_KATALOG"]["verfassen"]["gelesen"] = "2026-12-01T10:00:00Z"
    monkeypatch.setattr(health_check, "_addin_soll", lambda: [{"id": "v", "art": "verfassen"}, {"id": "s", "art": "senden"}])
    addins = [{"art": a, "name": a, "fassung": "1.17.5", "grund": ""} for a in ("verfassen", "senden")]
    health_check._katalog_merken({"v": "!Zugriff verweigert", "s": "1.17.5"})
    u = av.uebersicht(addins)
    assert u["zeilen"][0]["status"] == "unbekannt" and "Zugriff verweigert" in u["zeilen"][0]["hinweis"] and u["unbekannt"] == 1
    assert u["gelesen"].startswith("01.12.2026") and av.katalog("verfassen")["version"] == "1.17.56.1", "Prüfungen behalten den Stand"
    health_check._katalog_merken({"v": "", "s": "1.17.5"})
    z = av.uebersicht(addins)["zeilen"][0]
    assert z["status"] == "noetig" and z["hinweis"] == "noch nicht hochgeladen"


def test_verweigerte_abfrage_zeigt_den_letzten_stand_und_den_weg(messung, monkeypatch, caplog):
    """Exchange antwortet Apps auf Get-App mit 403. Der Stand bleibt dann, bis ein Administrator ihn liest."""
    import logging

    import addin_verteilung as av
    import health_check
    monkeypatch.setattr(health_check, "_addin_soll", lambda: [{"id": i, "art": a} for i, a in (("v", "verfassen"), ("s", "senden"), ("k", "knopf"))])
    addins = [{"art": a, "name": a, "fassung": "1.17.5", "grund": "neues Symbol"} for a in ("verfassen", "senden", "knopf")]
    _katalog(verfassen=("1.17.5", "Everyone"), senden=("1.17.4", "Everyone"))
    f = "!RestClient.PostAsync: Unretryable exception. Response StatusCode: 403, ReasonPhrase: 'Forbidden', Version: 1.1"
    with caplog.at_level(logging.WARNING):
        for _ in range(3):
            health_check._katalog_merken({"v": f, "s": f, "k": f})
    assert len([r for r in caplog.records if "nicht lesbar" in r.getMessage()]) == 3, "je Add-in einmal, nicht bei jedem Lauf"
    u = av.uebersicht(addins)
    assert [z["status"] for z in u["zeilen"]] == ["aktuell", "noetig", "unbekannt"]
    assert "RestClient" not in str(u) and "403" not in str(u) and "Anmeldung" in u["zeilen"][2]["hinweis"]
    av.katalog_gelesen("senden", "1.17.5")                       # „ist schon aktuell“ nach der Anmeldung
    health_check._katalog_merken({"s": f})
    assert av.uebersicht(addins)["zeilen"][1]["status"] == "aktuell"
    health_check._katalog_merken({"v": "1.17.5", "s": "1.17.5", "k": "1.17.5"})
    assert [z["status"] for z in av.uebersicht(addins)["zeilen"]] == ["aktuell"] * 3


def test_fehlende_angabe_zur_zuweisung_ist_nicht_alle(messung):
    """Nach dem Hochladen steht dort unsere Annahme „alle“. Liest Exchange später nichts dazu, darf sie nicht als gelesen gelten."""
    import addin_verteilung as av
    addins = [{"art": "knopf", "name": "k", "fassung": "1.17.5", "grund": ""}]
    av.katalog_gelesen("knopf", "1.17.5", zuweisung={"an": "Everyone", "standard": "AlwaysEnabled"})
    assert av.zuweisung_text("knopf") == "alle"
    av.katalog_gelesen("knopf", "1.17.5")
    assert av.zuweisung_text("knopf") == "alle", "nicht gefragt: Der letzte Wert bleibt"
    av.katalog_gelesen("knopf", "1.17.5", zuweisung={"an": "", "standard": "", "benutzer": 0})
    z = av.uebersicht(addins)["zeilen"][0]
    assert av.zuweisung_text("knopf") == "" and "gibt Exchange nicht an" in z["hinweis"]
    av.katalog_gelesen("knopf", "1.17.5", zuweisung={"an": "SpecificUsers", "benutzer": 0})
    z = av.uebersicht(addins)["zeilen"][0]
    assert z["status"] == "zuweisung" and "bestimmte Benutzer (0)" in z["hinweis"]


def test_gerade_hochgeladenes_gilt_nicht_als_fehlend(messung):
    from datetime import datetime, timedelta, timezone

    import addin_verteilung as av
    addins = [{"art": "knopf", "name": "k", "fassung": "1.17.5", "grund": ""}]
    t = datetime.now(timezone.utc)
    av.katalog_gelesen("knopf", "1.17.5", jetzt=t, zuweisung={"gesendet": True})
    av.katalog_gelesen("knopf", "", jetzt=t + timedelta(minutes=5))
    z = av.uebersicht(addins)["zeilen"][0]
    assert z["status"] == "aktuell" and "gesendet, noch nicht bestätigt" in z["hinweis"]
    av.katalog_gelesen("knopf", "", jetzt=t + timedelta(hours=2))
    assert av.uebersicht(addins)["zeilen"][0]["status"] == "noetig", "nach einer Stunde gilt, was Exchange sagt"
    av.katalog_gelesen("knopf", "1.17.5", jetzt=t, zuweisung={"an": "Everyone"})
    av.katalog_gelesen("knopf", "", jetzt=t + timedelta(minutes=5))
    assert av.uebersicht(addins)["zeilen"][0]["status"] == "noetig", "einmal gelesen und dann weg heißt entfernt"
