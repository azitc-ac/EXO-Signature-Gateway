"""Azure DNS selbst einrichten — Anmeldung, Einrichtung im Hintergrund, Routen, Oberfläche und
Erneuerung (app/azure_dns_app.py, app/webui/routen/azure_dns.py, setup.html Weg 3).

Ersetzt sind nur die Fremdsysteme (Token-Endpunkt, ARM, Resource Graph, Microsoft Graph) per
httpx.MockTransport. Schlüssel, Zertifikate und Besitznachweise laufen echt und werden mit dem
öffentlichen Schlüssel nachgeprüft.
"""
import base64
import datetime as dt
import json
import logging
import time
import urllib.parse

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

TID = "00000000-0000-0000-0000-00000000aaaa"
APP_ID = "11111111-1111-1111-1111-111111111111"
OBJ_ID = "22222222-2222-2222-2222-222222222222"
SP_ID = "33333333-3333-3333-3333-333333333333"
SUB = "44444444-4444-4444-4444-444444444444"
ALT_KEY_ID = "55555555-5555-5555-5555-555555555555"
NEU_KEY_ID = "66666666-6666-6666-6666-666666666666"
ZONE_ID = f"/subscriptions/{SUB}/resourceGroups/rg-dns/providers/Microsoft.Network/dnszones/firma.at"
ANDERE_ID = f"/subscriptions/{SUB}/resourceGroups/rg-dns/providers/Microsoft.Network/dnszones/beispiel.at"
GRAPH_TOKEN = "GRAPH-TOKEN-geheim"
REFRESH = "REFRESH-TOKEN-geheim"


def _b64(d: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()


ARM_TOKEN = f"{_b64({'alg': 'none'})}.{_b64({'tid': TID, 'aud': 'https://management.azure.com'})}.sig"


def _b64d(teil: str) -> bytes:
    return base64.urlsafe_b64decode(teil + "=" * (-len(teil) % 4))


def _jwt_pruefen(token: str, cert_der: bytes) -> dict:
    k, i, s = token.split(".")
    pub = x509.load_der_x509_certificate(cert_der).public_key()
    pub.verify(_b64d(s), f"{k}.{i}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return json.loads(_b64d(i))


class Microsoft:
    """Nachgebaute Antworten von Entra, ARM und Graph; merkt sich jede Anfrage."""

    def __init__(self):
        self.anfragen: list[httpx.Request] = []
        self.rolle_status = 201
        self.remove_status = 204
        # Apps in Entra: Objekt-ID → {appId, displayName, keyCredentials}
        self.apps: dict[str, dict] = {}
        # So viele Namenssuchen sieht eine umbenannte App noch NICHT (Graph zieht nach).
        self.suche_verzoegert = 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.anfragen.append(req)
        pfad, host = req.url.path, req.url.host
        if host == "login.microsoftonline.com":
            form = dict(httpx.QueryParams(req.content.decode()))
            if form["grant_type"] == "authorization_code":
                return httpx.Response(200, json={"access_token": ARM_TOKEN, "refresh_token": REFRESH,
                                                 "scope": form["scope"]})
            if form["grant_type"] == "refresh_token":
                return httpx.Response(200, json={"access_token": GRAPH_TOKEN})
            return httpx.Response(200, json={"access_token": "APP-TOKEN"})    # client_credentials
        if host == "management.azure.com" and pfad.endswith("/Microsoft.ResourceGraph/resources"):
            return httpx.Response(200, json={"data": [
                {"id": ANDERE_ID, "name": "beispiel.at", "resourceGroup": "rg-dns", "subscriptionId": SUB},
                {"id": ZONE_ID, "name": "firma.at", "resourceGroup": "rg-dns", "subscriptionId": SUB}]})
        if host == "management.azure.com" and "/roleAssignments/" in pfad:
            if self.rolle_status == 403:
                return httpx.Response(403, json={"error": {"code": "AuthorizationFailed", "message":
                                                           "The client does not have authorization to perform "
                                                           "action Microsoft.Authorization/roleAssignments/write"}})
            return httpx.Response(201, json={"id": pfad})
        if host == "graph.microsoft.com":
            if pfad == "/v1.0/applications" and req.method == "GET":
                gesucht = req.url.params.get("$filter", "").split("eq '", 1)[-1][:-1].replace("''", "'")
                if self.suche_verzoegert > 0:
                    self.suche_verzoegert -= 1
                    treffer = [o for o, a in self.apps.items()
                               if a.get("alter_name", a["displayName"]) == gesucht]
                else:
                    treffer = [o for o, a in self.apps.items() if a["displayName"] == gesucht]
                return httpx.Response(200, json={"value": [{"id": o, "appId": self.apps[o]["appId"]}
                                                           for o in treffer]})
            if pfad == "/v1.0/applications" and req.method == "POST":
                body = json.loads(req.content)
                oid, aid = (OBJ_ID, APP_ID) if OBJ_ID not in self.apps else \
                    (f"neu-{len(self.apps)}-obj", f"neu-{len(self.apps)}-app")
                self.apps[oid] = {"appId": aid, "displayName": body["displayName"],
                                  "keyCredentials": [{"keyId": ALT_KEY_ID}]}
                return httpx.Response(201, json={"id": oid, "appId": aid,
                                                 "keyCredentials": [{"keyId": ALT_KEY_ID}]})
            if pfad.startswith("/v1.0/applications/") and pfad.count("/") == 3:
                oid = pfad.rsplit("/", 1)[1]
                app = self.apps.get(oid)
                if app is None:
                    return httpx.Response(404, json={"error": {"code": "Request_ResourceNotFound",
                                                               "message": "not found"}})
                if req.method == "PATCH":
                    body = json.loads(req.content)
                    if "displayName" in body:
                        app["alter_name"] = app["displayName"]
                        app["displayName"] = body["displayName"]
                    if "keyCredentials" in body:
                        app["keyCredentials"] = [{"keyId": ALT_KEY_ID}]
                    return httpx.Response(204)
                return httpx.Response(200, json={"id": oid, **{k: v for k, v in app.items()
                                                               if k != "alter_name"}})
            if pfad == "/v1.0/servicePrincipals" and req.method == "GET":
                return httpx.Response(200, json={"value": []})
            if pfad == "/v1.0/servicePrincipals":
                return httpx.Response(201, json={"id": SP_ID})
            if pfad.endswith("/addKey"):
                return httpx.Response(200, json={"keyId": NEU_KEY_ID, "type": "AsymmetricX509Cert"})
            if pfad.endswith("/removeKey"):
                if self.remove_status == 401:
                    return httpx.Response(401, json={"error": {"code": "InvalidAuthenticationToken",
                                                               "message": "Access Token missing or malformed."}})
                return httpx.Response(self.remove_status)
        return httpx.Response(404, json={"error": {"code": "NichtNachgebaut", "message": str(req.url)}})

    def token_formulare(self) -> list[tuple[str, dict]]:
        return [(r.url.path, dict(httpx.QueryParams(r.content.decode())))
                for r in self.anfragen if r.url.host == "login.microsoftonline.com"]


@pytest.fixture
def einst(tmp_path, monkeypatch):
    """Echter settings_store auf einer Wegwerf-Datei."""
    import config
    import settings_store
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    settings_store.init()
    return settings_store


@pytest.fixture
def ms(einst, monkeypatch):
    """Microsoft-Attrappe hinter jedem httpx-Client des Moduls; Test der DNS-Verbindung gelingt."""
    import azure_dns_app
    m = Microsoft()
    monkeypatch.setattr(azure_dns_app, "_verbindung",
                        lambda c=None: c or httpx.Client(transport=httpx.MockTransport(m)))
    monkeypatch.setattr(azure_dns_app, "_dns_test", lambda zone: (True, f"Verbunden — 1 Zone(n): {zone}"))
    monkeypatch.setattr(azure_dns_app, "_sitzungen", {})
    monkeypatch.setattr(azure_dns_app, "_vorgaenge", {})
    monkeypatch.setattr(azure_dns_app, "_laeufe", {})
    einst.update({"PUBLIC_HOSTNAME": "gw.firma.at", "LE_DOMAIN": ""})
    return m


def _state(auth_url: str) -> str:
    return urllib.parse.parse_qs(urllib.parse.urlparse(auth_url).query)["state"][0]


def _angemeldet(ms) -> str:
    import azure_dns_app
    url = azure_dns_app.anmeldung_starten()
    return azure_dns_app.anmeldung_einloesen("CODE-1", _state(url))["vorgang"]


def _warten_bis_fertig(vorgang: str, frist: float = 20.0) -> dict:
    import azure_dns_app
    ende = time.monotonic() + frist
    while time.monotonic() < ende:
        st = azure_dns_app.einrichten_stand(vorgang)
        if st and st["zustand"] != azure_dns_app.LAEUFT:
            return st
        time.sleep(0.05)
    raise AssertionError("Einrichtungslauf nicht fertig geworden")


# ── Anmeldung ────────────────────────────────────────────────────────────────

def test_authorize_fragt_beide_ressourcen_an_rueckadresse_ohne_pfad(ms):
    import azure_dns_app
    url = azure_dns_app.anmeldung_starten()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert url.startswith("https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize?")
    assert q["client_id"] == ["14d82eec-204b-4c2f-b7e8-296a70dab67e"]
    # Nur http://localhost ohne Pfad kennt die Registrierung der Graph-CLI-App (sonst AADSTS50011).
    assert q["redirect_uri"] == ["http://localhost"] and q["code_challenge_method"] == ["S256"]
    assert q["scope"][0].split() == ["https://management.azure.com/user_impersonation",
                                     "https://graph.microsoft.com/Application.ReadWrite.All",
                                     "offline_access", "openid", "profile"]


def test_code_einloesen_nur_mit_arm_scope_graph_per_refresh_im_tenant_aus_tid(ms):
    import azure_dns_app
    vorgang = _angemeldet(ms)
    (pfad1, f1), (pfad2, f2) = ms.token_formulare()
    assert pfad1 == "/organizations/oauth2/v2.0/token"
    assert f1["grant_type"] == "authorization_code" and f1["code"] == "CODE-1" and f1["code_verifier"]
    assert f1["redirect_uri"] == "http://localhost"
    assert f1["scope"].split() == ["https://management.azure.com/user_impersonation", "offline_access"]
    assert pfad2 == f"/{TID}/oauth2/v2.0/token"
    assert f2["grant_type"] == "refresh_token" and f2["refresh_token"] == REFRESH
    assert f2["scope"].split() == ["https://graph.microsoft.com/Application.ReadWrite.All", "offline_access"]
    v = azure_dns_app._vorgaenge[vorgang]
    assert v["arm"] == ARM_TOKEN and v["graph"] == GRAPH_TOKEN and v["tenant"] == TID
    assert "refresh" not in json.dumps(v).lower(), "Refresh-Token wird nach dem einen Abruf verworfen"


def test_einloesen_ohne_sitzung_meldet_abgelaufen(ms):
    import azure_dns_app
    with pytest.raises(azure_dns_app.AnmeldungAbgelaufen):
        azure_dns_app.anmeldung_einloesen("CODE", "gibt-es-nicht")
    assert not ms.anfragen


# ── Name der App ─────────────────────────────────────────────────────────────

def test_appname_wie_die_uebrigen_apps(einst, monkeypatch):
    """„<Name der Anwendung> - AzureDNS“ — Name aus GATEWAY_NAME oder der Naht der Anwendung."""
    import azure_dns_app
    import config
    monkeypatch.delattr(config, "DNS_APP_BASISNAME", raising=False)
    einst.update({"GATEWAY_NAME": "EXO Signature Gateway RASPI", "PUBLIC_HOSTNAME": "gw.firma.at"})
    assert azure_dns_app.anzeigename() == "EXO Signature Gateway RASPI - AzureDNS"
    einst.update({"GATEWAY_NAME": ""})
    assert azure_dns_app.anzeigename() == "EXO Signature Gateway - AzureDNS"
    monkeypatch.setattr(config, "DNS_APP_BASISNAME", "EXO SMTP Relay (relay.firma.at)", raising=False)
    assert azure_dns_app.anzeigename() == "EXO SMTP Relay (relay.firma.at) - AzureDNS"
    monkeypatch.setattr(config, "DNS_APP_BASISNAME", lambda: "Relay Max", raising=False)
    assert azure_dns_app.anzeigename() == "Relay Max - AzureDNS"


@pytest.mark.parametrize("le,oeffentlich,erwartet", [
    ("", "gw.firma.at", "gw.firma.at"),
    ("kein name!", "gw.firma.at", "gw.firma.at"),          # ungültig → nächste Quelle
    ("", "localhost:8080 <x>", ""),                        # nichts Gültiges → leer, kein Müll im App-Namen
])
def test_hostname_nur_gueltige_namen(einst, le, oeffentlich, erwartet):
    import azure_dns_app
    einst.update({"LE_DOMAIN": le, "PUBLIC_HOSTNAME": oeffentlich})
    assert azure_dns_app.hostname() == erwartet


# ── Einrichten ───────────────────────────────────────────────────────────────

ERWARTET = {"LE_METHODE", "DNS01_PROVIDER", "DNS01_AZURE_SUBSCRIPTION", "DNS01_AZURE_RESOURCE_GROUP",
            "DNS01_AZURE_ZONE", "DNS01_AZURE_TENANT", "DNS01_AZURE_CLIENT_ID", "DNS01_AZURE_AUTH",
            "DNS01_AZURE_ZERTIFIKAT", "DNS01_AZURE_CLIENT_SECRET",
            "AZURE_DNS_APP_OBJEKT_ID", "AZURE_DNS_APP_KEY_ID", "AZURE_DNS_APP_KEY_ALT", "AZURE_DNS_APP_LAUF"}


def test_einrichten_speichert_genau_die_erwarteten_felder(ms, einst, monkeypatch):
    import azure_dns_app
    from dns_provider.azure import pem_laden
    einst.update({"DNS01_AZURE_CLIENT_SECRET": "altes-geheimnis", "DNS01_AZURE_AUTH": "app",
                  "LE_METHODE": "http01"})
    vorgang = _angemeldet(ms)
    z = azure_dns_app.zonen(vorgang)
    assert z["vorschlag"] == ZONE_ID, "Vorschlag = die Zone, in der gw.firma.at liegt"
    geschrieben = set()
    echt = einst.update
    monkeypatch.setattr(einst, "update", lambda patch: (geschrieben.update(patch), echt(patch))[1])
    erg = azure_dns_app.einrichten(vorgang, ZONE_ID, warten=lambda s: None)
    nachher = einst.get_all()
    assert geschrieben == ERWARTET, (geschrieben - ERWARTET, ERWARTET - geschrieben)
    assert erg["ok"] and erg["app_id"] == APP_ID and erg["anzeigename"] == "EXO Signature Gateway - AzureDNS"
    assert (nachher["DNS01_AZURE_SUBSCRIPTION"], nachher["DNS01_AZURE_RESOURCE_GROUP"], nachher["DNS01_AZURE_ZONE"],
            nachher["DNS01_AZURE_TENANT"], nachher["DNS01_AZURE_CLIENT_ID"], nachher["DNS01_AZURE_AUTH"]) == \
        (SUB, "rg-dns", "firma.at", TID, APP_ID, "zertifikat")
    assert nachher["DNS01_AZURE_CLIENT_SECRET"] == ""
    key, der = pem_laden(nachher["DNS01_AZURE_ZERTIFIKAT"])
    assert "DNS01_AZURE_ZERTIFIKAT" in einst.SECRET_KEYS
    post = next(r for r in ms.anfragen if r.method == "POST" and r.url.path == "/v1.0/applications")
    kc = json.loads(post.content)["keyCredentials"][0]
    assert base64.b64decode(kc["key"]) == der and "passwordCredentials" not in json.loads(post.content)
    put = next(r for r in ms.anfragen if r.method == "PUT")
    assert put.url.path.startswith(ZONE_ID + "/providers/Microsoft.Authorization/roleAssignments/")
    assert json.loads(put.content)["properties"]["principalId"] == SP_ID
    assert vorgang not in azure_dns_app._vorgaenge, "nach Erfolg sind die Tokens weg"


def test_einrichten_nur_mit_zone_aus_der_liste(ms):
    import azure_dns_app
    from dns_provider.azure_einrichtung import EinrichtungFehler
    vorgang = _angemeldet(ms)
    azure_dns_app.zonen(vorgang)
    fremd = f"/subscriptions/{SUB}/resourceGroups/rg-dns/providers/Microsoft.Network/dnszones/fremd.at"
    with pytest.raises(EinrichtungFehler, match="nicht in der Liste"):
        azure_dns_app.einrichten(vorgang, fremd, warten=lambda s: None)
    assert not any(r.url.host == "graph.microsoft.com" for r in ms.anfragen)


def test_test_wird_bis_zur_frist_wiederholt(ms, monkeypatch):
    import azure_dns_app
    antworten = iter([(False, "Anmeldung abgelehnt (HTTP 401)"), (False, "noch nicht"), (True, "Verbunden")])
    monkeypatch.setattr(azure_dns_app, "_dns_test", lambda zone: next(antworten))
    gewartet = []
    ok, text, versuche = azure_dns_app.testen_mit_wiederholung("firma.at", frist=120, warten=gewartet.append)
    assert (ok, text, versuche) == (True, "Verbunden", 3) and gewartet == [10, 10]


# ── Einrichten im Hintergrund ────────────────────────────────────────────────

def test_einrichten_starten_antwortet_sofort_ergebnis_ueber_stand(ms, monkeypatch):
    """Die Anfrage darf nicht bis zum Ende des Tests (bis zu drei Minuten) offen bleiben."""
    import threading
    import azure_dns_app
    vorgang = _angemeldet(ms)
    azure_dns_app.zonen(vorgang)
    frei = threading.Event()
    echt = azure_dns_app.testen_mit_wiederholung

    def langsam(zone, **kw):
        assert frei.wait(10), "Test gibt den Lauf nicht frei"
        return echt(zone, **kw)
    monkeypatch.setattr(azure_dns_app, "testen_mit_wiederholung", langsam)
    st = azure_dns_app.einrichten_starten(vorgang, ZONE_ID)
    assert st == {"zustand": "laeuft"}
    assert azure_dns_app.einrichten_stand(vorgang)["zustand"] == "laeuft"
    assert azure_dns_app.einrichten_starten(vorgang, ZONE_ID) == {"zustand": "laeuft"}, "kein zweiter Lauf"
    frei.set()
    st = _warten_bis_fertig(vorgang)
    assert st["zustand"] == "fertig" and st["ergebnis"]["ok"] and st["ergebnis"]["zone"] == "firma.at"
    assert sum(1 for r in ms.anfragen if r.method == "POST" and r.url.path == "/v1.0/applications") == 1


def test_einrichten_starten_fehler_landet_im_stand(ms):
    import azure_dns_app
    import settings_store
    ms.rolle_status = 403
    vorgang = _angemeldet(ms)
    azure_dns_app.zonen(vorgang)
    azure_dns_app.einrichten_starten(vorgang, ZONE_ID)
    st = _warten_bis_fertig(vorgang)
    assert st["zustand"] == "fehler" and st["rechte"] is True
    assert "Besitzer" in st["meldung"] and "AuthorizationFailed" not in st["meldung"]
    assert "AuthorizationFailed" in st["output"]
    assert settings_store.get("DNS01_AZURE_CLIENT_ID") == "", "vor dem Speichern abgebrochen"


def test_einrichten_starten_mit_abgelaufener_anmeldung_sofort(ms):
    import azure_dns_app
    with pytest.raises(azure_dns_app.AnmeldungAbgelaufen):
        azure_dns_app.einrichten_starten("weg", ZONE_ID)
    assert azure_dns_app.einrichten_stand("weg") is None


# ── Routen ───────────────────────────────────────────────────────────────────

@pytest.fixture
def client(ms):
    from fastapi.testclient import TestClient
    from webui.app import app
    from webui.deps import _check_auth, _require_admin
    app.dependency_overrides[_check_auth] = lambda: "testadmin"
    app.dependency_overrides[_require_admin] = lambda: "testadmin"
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.pop(_check_auth, None)
    app.dependency_overrides.pop(_require_admin, None)


def _routen_bis_zonen(client):
    d = client.get("/api/setup/tls/azure/anmelden").json()
    assert d["ok"] and d["paste"] and d["redirect_uri"] == "http://localhost"
    r = client.post("/api/setup/tls/azure/einloesen",
                    json={"url": f"http://localhost/?code=CODE-1&state={_state(d['auth_url'])}"})
    assert r.status_code == 200, r.text
    z = r.json()
    assert z["vorschlag"] == ZONE_ID and [x["name"] for x in z["zonen"]] == ["beispiel.at", "firma.at"]
    return z


def test_routen_ablauf_ohne_pem_und_tokens_in_antworten_und_protokoll(client, ms, caplog, monkeypatch):
    import azure_dns_app
    import settings_store
    monkeypatch.setattr(azure_dns_app, "TEST_ABSTAND_S", 0)
    caplog.set_level(logging.DEBUG)
    z = _routen_bis_zonen(client)
    r = client.post("/api/setup/tls/azure/einrichten", json={"vorgang": z["vorgang"], "zone_id": ZONE_ID})
    assert r.status_code == 200 and r.json() == {"ok": True, "zustand": "laeuft"}, r.text
    _warten_bis_fertig(z["vorgang"])
    s = client.get("/api/setup/tls/azure/einrichten/stand", params={"vorgang": z["vorgang"]})
    d = s.json()
    assert s.status_code == 200 and d["ok"] and d["zustand"] == "fertig", s.text
    assert d["werte"]["DNS01_AZURE_AUTH"] == "zertifikat" and "DNS01_AZURE_ZERTIFIKAT" not in d["werte"]
    assert d["status"]["eingerichtet"] and d["status"]["art"] == "success"
    pem = settings_store.get("DNS01_AZURE_ZERTIFIKAT")
    kern = [x for x in pem.splitlines() if x and not x.startswith("-----")]
    assert len(kern) > 20
    for wo, text in {"einloesen": json.dumps(z), "stand": s.text, "Protokoll": caplog.text}.items():
        assert "PRIVATE KEY" not in text and "BEGIN CERTIFICATE" not in text, wo
        assert not any(x in text for x in kern), f"{wo}: Teil des PEM"
        for geheim in (ARM_TOKEN, GRAPH_TOKEN, REFRESH, "CODE-1"):
            assert geheim not in text, f"{wo}: {geheim}"


def test_route_stand_fehler_und_unbekannt(client, ms):
    ms.rolle_status = 403
    z = _routen_bis_zonen(client)
    client.post("/api/setup/tls/azure/einrichten", json={"vorgang": z["vorgang"], "zone_id": ZONE_ID})
    _warten_bis_fertig(z["vorgang"])
    d = client.get("/api/setup/tls/azure/einrichten/stand", params={"vorgang": z["vorgang"]}).json()
    assert d["ok"] is False and d["rechte"] is True and "Besitzer" in d["meldung"]
    r = client.get("/api/setup/tls/azure/einrichten/stand", params={"vorgang": "gibt-es-nicht"})
    assert r.status_code == 404 and r.json()["abgelaufen"]


def test_route_einrichten_mit_abgelaufener_anmeldung(client, ms):
    r = client.post("/api/setup/tls/azure/einrichten", json={"vorgang": "weg", "zone_id": ZONE_ID})
    assert r.status_code == 400 and r.json()["abgelaufen"] and "erneut" in r.json()["meldung"]


def test_route_einloesen_ohne_code(client, ms):
    r = client.post("/api/setup/tls/azure/einloesen", json={"url": "http://localhost/?foo=1"})
    assert r.status_code == 400 and "keinen Code" in r.json()["meldung"]
    assert not ms.anfragen


# ── Speichern fasst das PEM nie an ──────────────────────────────────────────

@pytest.mark.parametrize("wert", ["neuer-wert", "", "••••••••"])
def test_speichern_verwirft_das_pem_feld(einst, wert):
    from webui.routen import settings as routen
    einst.update({"DNS01_AZURE_ZERTIFIKAT": "VORHER"})
    clean = {"DNS01_AZURE_ZERTIFIKAT": wert, "DNS01_AZURE_ZONE": " firma.at "}
    assert routen._dns01_pruefen(clean) == ""
    assert clean == {"DNS01_AZURE_ZONE": "firma.at"}


def test_katalog_pem_nur_als_zustand_geheimnis_nur_bei_app():
    import tls_acme_dns
    felder = {f["id"]: f for f in next(p for p in tls_acme_dns.katalog() if p["name"] == "azure")["felder"]}
    assert felder["DNS01_AZURE_ZERTIFIKAT"]["von_einrichtung"] is True
    assert felder["DNS01_AZURE_ZERTIFIKAT"]["nur_bei_anmeldung"] == "zertifikat"
    assert felder["DNS01_AZURE_CLIENT_SECRET"]["nur_bei_anmeldung"] == "app"
    assert "zertifikat" in felder["DNS01_AZURE_AUTH"]["auswahl"]
    assert not any(f["von_einrichtung"] for k, f in felder.items() if k != "DNS01_AZURE_ZERTIFIKAT")
    assert tls_acme_dns.von_der_einrichtung() == {"DNS01_AZURE_ZERTIFIKAT"}


# ── Oberfläche ───────────────────────────────────────────────────────────────

def _setup_seite(client, einst):
    import config
    einst.update({"ADMIN_PASSWORD_HASH": ""})
    r = client.get("/setup", auth=("admin", config.WEBUI_PASSWORD or "admin"), follow_redirects=False)
    assert r.status_code == 200, r.status_code
    return r.text


def _eingerichtet(einst, tage=365):
    from dns_provider import azure_einrichtung as ae
    key, cert, der = (_abgelaufen() if tage < 0 else ae.zertifikat_erzeugen("EXO Signature Gateway - AzureDNS", tage))
    einst.update({"LE_METHODE": "dns01", "DNS01_PROVIDER": "azure", "DNS01_AZURE_AUTH": "zertifikat",
                  "DNS01_AZURE_TENANT": TID, "DNS01_AZURE_CLIENT_ID": APP_ID, "DNS01_AZURE_SUBSCRIPTION": SUB,
                  "DNS01_AZURE_ZERTIFIKAT": key + cert, "AZURE_DNS_APP_OBJEKT_ID": OBJ_ID,
                  "AZURE_DNS_APP_KEY_ID": ALT_KEY_ID})
    return key, cert, der


def _zeile_vor(html: str, anker: str) -> str:
    """Das öffnende Tag der Zeile (settings-row oder Statuszeile), die vor `anker` beginnt."""
    vorher = html.split(anker, 1)[0]
    start = max(vorher.rfind('<div class="settings-row"'), vorher.rfind('<p class="hint" id="azure-app-zeile"'))
    return vorher[start:].split(">", 1)[0]


def test_setup_zeigt_statuszeile_statt_pem_feld(client, einst):
    _, _, der = _eingerichtet(einst)
    html = _setup_seite(client, einst)
    block = html.split('id="dns01-felder-azure"', 1)[1].split('id="dns01-warten-zeile"', 1)[0]
    assert 'id="DNS01_AZURE_ZERTIFIKAT"' not in html, "nie als Eingabefeld"
    bis = x509.load_der_x509_certificate(der).not_valid_after_utc.strftime("%d.%m.%Y")
    assert f"Zertifikat der DNS-App gültig bis {bis}, wird automatisch erneuert" in block
    status = block.split('id="azure-app-status"', 1)[1].split(">", 1)[0]
    assert 'data-zustand="ok"' in status
    assert "PRIVATE KEY" not in html and "BEGIN CERTIFICATE" not in html
    assert "hidden" not in _zeile_vor(block, "<strong>Schlüssel und Zertifikat")
    assert "hidden" in _zeile_vor(block, 'id="DNS01_AZURE_CLIENT_SECRET"'), "Geheimnis nur bei Anmeldung app"
    knopf = html.split('id="azure-einrichten-btn"', 1)[1].split("</button>", 1)[0]
    assert "Azure DNS erneut einrichten" in knopf
    # Einfügefeld und Zonenwahl stehen außerhalb des überwachten Speicherbereichs.
    bereich = html.split('id="dns01-api-felder"', 1)[1].split('id="azure-einrichten"', 1)[0]
    assert 'id="azure-paste-url"' not in bereich and 'id="azure-zone"' not in bereich


def test_setup_bei_anmeldung_app_geheimnis_sichtbar_status_nicht(client, einst):
    einst.update({"DNS01_PROVIDER": "azure", "DNS01_AZURE_AUTH": "app"})
    html = _setup_seite(client, einst)
    block = html.split('id="dns01-felder-azure"', 1)[1].split('id="dns01-warten-zeile"', 1)[0]
    assert "hidden" not in _zeile_vor(block, 'id="DNS01_AZURE_CLIENT_SECRET"')
    assert "hidden" in _zeile_vor(block, "<strong>Schlüssel und Zertifikat")
    knopf = html.split('id="azure-einrichten-btn"', 1)[0].rsplit("<button", 1)[1]
    assert "primary" in knopf, "ohne Einrichtung ist sie der empfohlene Weg"
    assert 'id="azure-einrichten" hidden' not in html


def test_setup_azure_block_nur_bei_provider_azure(client, einst):
    einst.update({"DNS01_PROVIDER": "ionos"})
    assert 'id="azure-einrichten" hidden' in _setup_seite(client, einst)


# ── Erneuerung im Tageslauf ──────────────────────────────────────────────────

def _abgelaufen():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "EXO Signature Gateway - AzureDNS")])
    jetzt = dt.datetime.now(dt.timezone.utc)
    z = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(jetzt - dt.timedelta(days=10))
         .not_valid_after(jetzt - dt.timedelta(days=1)).sign(k, hashes.SHA256()))
    return (k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode(),
            z.public_bytes(serialization.Encoding.PEM).decode(), z.public_bytes(serialization.Encoding.DER))


def test_erneuerung_nicht_faellig_ohne_anfrage(ms, einst):
    import azure_dns_app
    _eingerichtet(einst, tage=60)
    assert azure_dns_app.erneuern(dt.date.today())["aktion"] == "nicht-faellig"
    assert not ms.anfragen


def test_erneuerung_ab_30_tagen_addkey_und_entfernen_erst_im_naechsten_lauf(ms, einst):
    import azure_dns_app
    from dns_provider.azure import pem_laden
    _, _, alt_der = _eingerichtet(einst, tage=30)
    heute = dt.date.today()
    erg = azure_dns_app.erneuern(heute)
    assert erg["aktion"] == "erneuert" and erg["ok"]
    add = [r for r in ms.anfragen if r.url.path.endswith("/addKey")]
    assert len(add) == 1 and add[0].url.path == f"/v1.0/applications/{OBJ_ID}/addKey"
    rumpf = json.loads(add[0].content)
    _jwt_pruefen(rumpf["proof"], alt_der)                    # Nachweis mit dem ALTEN Schlüssel
    _, neu_der = pem_laden(einst.get("DNS01_AZURE_ZERTIFIKAT"))
    assert neu_der != alt_der and base64.b64decode(rumpf["keyCredential"]["key"]) == neu_der
    assert einst.get("AZURE_DNS_APP_KEY_ALT")["key_id"] == ALT_KEY_ID
    ms.anfragen.clear()
    assert azure_dns_app.erneuern(heute)["aktion"] == "entfernen-morgen" and not ms.anfragen
    assert azure_dns_app.erneuern(heute + dt.timedelta(days=1))["aktion"] == "entfernt"
    rem = [r for r in ms.anfragen if r.url.path.endswith("/removeKey")]
    assert len(rem) == 1 and json.loads(rem[0].content)["keyId"] == ALT_KEY_ID
    _jwt_pruefen(json.loads(rem[0].content)["proof"], neu_der)
    assert einst.get("AZURE_DNS_APP_KEY_ALT") == {}


def test_entfernen_mit_401_wird_am_naechsten_tag_wiederholt_und_ist_sichtbar(ms, einst):
    import azure_dns_app
    _eingerichtet(einst, tage=10)
    heute = dt.date.today()
    azure_dns_app.erneuern(heute)
    ms.remove_status = 401
    erg = azure_dns_app.erneuern(heute + dt.timedelta(days=1))
    assert erg["aktion"] == "entfernen-fehler" and "HTTP 401" in erg["text"]
    assert azure_dns_app.zustand()["art"] == "warn"
    ms.remove_status = 204
    assert azure_dns_app.erneuern(heute + dt.timedelta(days=2))["aktion"] == "entfernt"
    assert azure_dns_app.zustand()["art"] == "success"


def test_tageslauf_ruft_die_erneuerung_vor_der_tls_pruefung_hoechstens_einmal(monkeypatch):
    import azure_dns_app
    import scheduler
    reihenfolge = []

    class Halt(Exception):
        """Bricht den Tageslauf nach der TLS-Prüfung ab — der Rest gehört nicht hierher."""

    def tls_pruefung():
        reihenfolge.append("tls")
        raise Halt
    monkeypatch.setattr(azure_dns_app, "erneuern", lambda *a, **k: reihenfolge.append("app") or {})
    monkeypatch.setattr(azure_dns_app, "_versuch_tag", "")
    monkeypatch.setattr(scheduler, "_check_tls_cert", tls_pruefung)
    for _ in range(2):
        with pytest.raises(Halt):
            scheduler._run_daily()
    assert reihenfolge == ["app", "tls", "tls"], "App vor TLS, und höchstens einmal je Tag"


# ── TLS-Anzeige ──────────────────────────────────────────────────────────────

def _le_zertifikat(namen):
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    k = ec.generate_private_key(ec.SECP256R1())
    jetzt = dt.datetime.now(dt.timezone.utc)
    return (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, namen[0])]))
            .issuer_name(x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Let's Encrypt"),
                                    x509.NameAttribute(NameOID.COMMON_NAME, "R11")]))
            .public_key(k.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(jetzt - dt.timedelta(days=1)).not_valid_after(jetzt + dt.timedelta(days=60))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in namen]), critical=False)
            .sign(k, hashes.SHA256()))


def test_fehlgeschlagene_app_erneuerung_macht_die_tls_anzeige_gelb(ms, einst, monkeypatch):
    import azure_dns_app
    import tls_erneuerung
    monkeypatch.setattr(tls_erneuerung, "letzter_lauf", lambda: {})
    _eingerichtet(einst, tage=5)
    einst.update({"LE_DOMAIN": "gw.firma.at", "LE_AUTO_RENEW": True})
    cert = _le_zertifikat(["gw.firma.at"])
    st = tls_erneuerung.stand(cert)
    assert st["automatisch"] and not st["fehler"]

    def kaputt(req):
        return httpx.Response(500, json={"error": {"code": "ServiceUnavailable", "message": "x"}})
    monkeypatch.setattr(azure_dns_app, "_verbindung",
                        lambda c=None: httpx.Client(transport=httpx.MockTransport(kaputt)))
    assert azure_dns_app.erneuern(dt.date.today())["aktion"] == "fehler"
    st = tls_erneuerung.stand(cert)
    assert st["automatisch"] and "Azure-DNS-App" in st["fehler"] and "fehlgeschlagen" in st["fehler"]


def test_abgelaufenes_app_zertifikat_heisst_nicht_automatisch(ms, einst, monkeypatch):
    import azure_dns_app
    import tls_erneuerung
    monkeypatch.setattr(tls_erneuerung, "letzter_lauf", lambda: {})
    _eingerichtet(einst, tage=-1)
    einst.update({"LE_DOMAIN": "gw.firma.at", "LE_AUTO_RENEW": True})
    st = tls_erneuerung.stand(_le_zertifikat(["gw.firma.at"]))
    assert st["automatisch"] is False and "Azure-DNS-App" in st["grund"]
    assert azure_dns_app.erneuern(dt.date.today())["aktion"] == "abgelaufen" and not ms.anfragen


def test_ohne_eingerichtete_app_bleibt_die_tls_anzeige_wie_bisher(einst, monkeypatch):
    import tls_erneuerung
    monkeypatch.setattr(tls_erneuerung, "letzter_lauf", lambda: {})
    einst.update({"LE_METHODE": "dns01", "DNS01_PROVIDER": "azure", "DNS01_AZURE_AUTH": "app",
                  "LE_DOMAIN": "gw.firma.at", "LE_AUTO_RENEW": True})
    st = tls_erneuerung.stand(_le_zertifikat(["gw.firma.at"]))
    assert st["automatisch"] and not st["fehler"]


# ── Im Browser ───────────────────────────────────────────────────────────────

def test_browser_einrichten_vom_knopf_bis_zur_statuszeile(ms, einst, monkeypatch):
    """Knopf → Anmeldefenster → Adresse einfügen (geht von selbst weiter) → Zone vorgewählt →
    einrichten (im Hintergrund, Stand per Abfrage) → Felder gesetzt, PEM-Feld nirgends,
    Geheimnis-Zeile weg, Statuszeile grün; danach Speichern ohne Fehler."""
    sync_api = pytest.importorskip("playwright.sync_api")
    from fastapi.testclient import TestClient
    import azure_dns_app
    import config
    from webui.app import app
    from webui.deps import _check_auth, _require_admin
    monkeypatch.setattr(azure_dns_app, "TEST_ABSTAND_S", 0)
    einst.update({"LE_METHODE": "dns01", "DNS01_PROVIDER": "azure", "DNS01_AZURE_AUTH": "app",
                  "DNS01_AZURE_CLIENT_SECRET": "altes-geheimnis", "ADMIN_PASSWORD_HASH": ""})
    app.dependency_overrides[_check_auth] = lambda: "testadmin"
    app.dependency_overrides[_require_admin] = lambda: "testadmin"
    c = TestClient(app, base_url="http://testserver")
    anmeldung = ("admin", config.WEBUI_PASSWORD or "admin")

    def weiter(route):
        anfrage = route.request
        url = anfrage.url.replace("http://testserver", "")
        r = (c.post(url, content=anfrage.post_data_buffer, headers={"content-type": "application/json"})
             if anfrage.method == "POST" else c.get(url, auth=anmeldung, follow_redirects=False))
        route.fulfill(status=r.status_code, body=r.content,
                      headers={"content-type": r.headers.get("content-type", "text/html")})
    try:
        with sync_api.sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception as exc:                          # noqa: BLE001
                pytest.skip(f"Chromium fehlt: {exc}")
            ctx = b.new_context()
            ctx.route("https://login.microsoftonline.com/**",
                      lambda route: route.fulfill(status=200, body="<p>Anmeldung</p>", content_type="text/html"))
            ctx.route("http://testserver/**", weiter)
            seite = ctx.new_page()
            konsole = []
            seite.on("pageerror", lambda e: konsole.append(f"Fehler: {e}"))
            seite.goto("http://testserver/setup")
            seite.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
            assert seite.locator("#DNS01_AZURE_CLIENT_SECRET").is_visible()
            assert not seite.locator("#azure-app-zeile").is_visible(), "Statuszeile nur bei zertifikat"
            with ctx.expect_page() as fenster:
                seite.click("#azure-einrichten-btn")
            assert "login.microsoftonline.com" in fenster.value.url or fenster.value.url == "about:blank"
            seite.wait_for_selector("#azure-paste-url", state="visible")
            state = next(iter(azure_dns_app._sitzungen))
            seite.fill("#azure-paste-url", f"http://localhost/?code=CODE-1&state={state}")
            seite.wait_for_selector("#azure-zonen", state="visible", timeout=10000)
            assert seite.eval_on_selector("#azure-zone", "e => e.value") == ZONE_ID
            assert not seite.locator("#dns01-save-btn").is_enabled(), "Einfügen/Zone ändern keine Einstellung"
            # Telefonbreite: der Block mit Knöpfen, Einfügefeld und Zonenwahl ragt nicht über den Rand.
            seite.set_viewport_size({"width": 393, "height": 850})
            ueber = seite.evaluate("""() => [...document.querySelectorAll('#azure-einrichten *')]
                .filter(e => e.offsetParent && e.getBoundingClientRect().right > window.innerWidth + 1)
                .map(e => e.id || e.tagName)""")
            assert not ueber, f"ragt bei 393 px über den Rand: {ueber}"
            seite.set_viewport_size({"width": 1280, "height": 900})
            seite.click("#azure-einrichten-los")
            seite.wait_for_function("document.getElementById('azure-meldung').textContent.includes('Eingerichtet')",
                                    timeout=20000)
            assert seite.eval_on_selector("#DNS01_AZURE_AUTH", "e => e.value") == "zertifikat"
            assert seite.eval_on_selector("#DNS01_AZURE_CLIENT_ID", "e => e.value") == APP_ID
            assert seite.eval_on_selector("#DNS01_AZURE_ZONE", "e => e.value") == "firma.at"
            assert not seite.locator("#DNS01_AZURE_CLIENT_SECRET").is_visible(), "nur bei Anmeldung app"
            status = seite.locator("#azure-app-status")
            assert status.is_visible() and "gültig bis" in status.inner_text()
            assert status.get_attribute("data-zustand") == "ok"
            assert seite.locator("#DNS01_AZURE_ZERTIFIKAT").count() == 0
            assert not seite.locator("#dns01-save-btn").is_enabled(), "Stand ist gespeichert"
            html = seite.content()
            assert "PRIVATE KEY" not in html and "BEGIN CERTIFICATE" not in html
            # Speichern danach: kein Zugriff auf das fehlende PEM-Feld, PEM bleibt unberührt.
            pem = einst.get("DNS01_AZURE_ZERTIFIKAT")
            seite.fill("#DNS01_AZURE_RESOURCE_GROUP", "rg-dns-2")
            seite.click("#dns01-save-btn")
            seite.wait_for_function("document.getElementById('dns01-save-btn').disabled", timeout=10000)
            assert einst.get("DNS01_AZURE_RESOURCE_GROUP") == "rg-dns-2"
            assert einst.get("DNS01_AZURE_ZERTIFIKAT") == pem
            assert not konsole, konsole
            b.close()
    finally:
        app.dependency_overrides.pop(_check_auth, None)
        app.dependency_overrides.pop(_require_admin, None)


# ── Name ändert sich: dieselbe App, nie eine verwaiste, nie eine fremde ──────

def _eingerichtet_als(ms, einst, name: str):
    """Zustand nach einem früheren Einrichten: App in Entra und ihre IDs gespeichert."""
    ms.apps[OBJ_ID] = {"appId": APP_ID, "displayName": name, "keyCredentials": [{"keyId": ALT_KEY_ID}]}
    einst.update({"AZURE_DNS_APP_OBJEKT_ID": OBJ_ID, "DNS01_AZURE_CLIENT_ID": APP_ID,
                  "DNS01_AZURE_TENANT": TID})


def _einrichten(ms):
    import azure_dns_app
    vorgang = _angemeldet(ms)
    azure_dns_app.zonen(vorgang)
    return azure_dns_app.einrichten(vorgang, ZONE_ID, warten=lambda s: None)


def test_umbenannt_wird_dieselbe_app_wiederverwendet(ms, einst):
    _eingerichtet_als(ms, einst, "Altes Gateway - AzureDNS")
    einst.update({"GATEWAY_NAME": "EXO Signature Gateway RASPI"})
    erg = _einrichten(ms)
    assert erg["ok"] and erg["app_id"] == APP_ID
    assert list(ms.apps) == [OBJ_ID], "keine zweite App angelegt"
    assert ms.apps[OBJ_ID]["displayName"] == "EXO Signature Gateway RASPI - AzureDNS"
    assert not any(r.method == "POST" and r.url.path == "/v1.0/applications" for r in ms.anfragen)
    assert einst.get("AZURE_DNS_APP_OBJEKT_ID") == OBJ_ID


def test_umbenennung_wartet_bis_die_namenssuche_sie_findet(ms, einst):
    _eingerichtet_als(ms, einst, "Altes Gateway - AzureDNS")
    ms.suche_verzoegert = 2
    erg = _einrichten(ms)
    assert erg["ok"] and list(ms.apps) == [OBJ_ID]


def test_umbenennung_nie_sichtbar_bricht_ab_statt_zweite_app(ms, einst):
    import azure_dns_app
    from dns_provider.azure_einrichtung import EinrichtungFehler
    _eingerichtet_als(ms, einst, "Altes Gateway - AzureDNS")
    ms.suche_verzoegert = 99
    vorgang = _angemeldet(ms)
    azure_dns_app.zonen(vorgang)
    with pytest.raises(EinrichtungFehler, match="noch nicht"):
        azure_dns_app.einrichten(vorgang, ZONE_ID, warten=lambda s: None)
    assert list(ms.apps) == [OBJ_ID]


def test_fremde_gleichnamige_app_wird_nicht_uebernommen(ms, einst):
    """Zweites Gateway mit demselben Namen im Tenant: dessen App behält ihr Zertifikat."""
    import azure_dns_app
    from dns_provider.azure_einrichtung import EinrichtungFehler
    ms.apps["fremd-obj"] = {"appId": "fremd-app", "displayName": "EXO Signature Gateway - AzureDNS",
                            "keyCredentials": [{"keyId": "fremder-schluessel"}]}
    vorgang = _angemeldet(ms)
    azure_dns_app.zonen(vorgang)
    with pytest.raises(EinrichtungFehler, match="nicht zu dieser Installation"):
        azure_dns_app.einrichten(vorgang, ZONE_ID, warten=lambda s: None)
    assert ms.apps["fremd-obj"]["keyCredentials"] == [{"keyId": "fremder-schluessel"}]
    assert not any(r.method in ("PATCH", "POST") and "/applications" in r.url.path for r in ms.anfragen)
    assert not einst.get("DNS01_AZURE_ZERTIFIKAT")


def test_gespeicherte_app_aus_anderem_tenant_gilt_nicht_als_eigene(ms, einst):
    _eingerichtet_als(ms, einst, "EXO Signature Gateway - AzureDNS")
    einst.update({"DNS01_AZURE_TENANT": "anderer-tenant"})
    from dns_provider.azure_einrichtung import EinrichtungFehler
    with pytest.raises(EinrichtungFehler, match="nicht zu dieser Installation"):
        _einrichten(ms)


def test_geloeschte_gespeicherte_app_neu_anlegen(ms, einst):
    einst.update({"AZURE_DNS_APP_OBJEKT_ID": "weg-obj", "DNS01_AZURE_CLIENT_ID": "weg-app",
                  "DNS01_AZURE_TENANT": TID})
    erg = _einrichten(ms)
    assert erg["ok"] and list(ms.apps) == [OBJ_ID]
    assert einst.get("AZURE_DNS_APP_OBJEKT_ID") == OBJ_ID
