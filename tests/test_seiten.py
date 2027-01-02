"""Aufruf-Tests der Weboberfläche — zweites Netz bei Umbauten der Routenmodule.

WOFÜR
-----
`tests/test_routes.py` beweist, dass die Routen*tabelle* nach einem Umbau
dieselbe ist. Das genügt nicht: wird beim Verschieben eine Abhängigkeit falsch
importiert, bleibt die Route bestehen und scheitert erst beim Aufruf. Diese
Datei ruft die Seiten deshalb tatsächlich auf.

Zwei Ebenen:
  1. Benannte Seiten mit einem Inhaltsmerkmal — nicht nur „antwortet", sondern
     „liefert die richtige Seite".
  2. Ein Rundumlauf über ALLE parameterlosen GET-Routen: keine darf mit einem
     Serverfehler antworten. Das fängt genau den Fall „Import nach dem
     Verschieben kaputt".

Die Anmeldung wird über `app.dependency_overrides` umgangen — der übliche Weg
bei FastAPI. Die Prüfung, DASS Anmeldung nötig ist, steht unten separat und
läuft ohne diese Umgehung.
"""
import json
from beispieldaten import setze  # noqa: E402
import sys
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("starlette.testclient", reason="httpx wird für TestClient benötigt")
from starlette.testclient import TestClient   # noqa: E402


# Module mit fest verdrahteten /app-Pfaden. Ohne Umbiegen scheitern die
# betroffenen Endpunkte ausserhalb des Containers mit PermissionError auf '/app'
# — das waere ein Umgebungsproblem, kein Fehler der Anwendung.
_PFADE = [
    ("hub_orders", "_DIR", "hub_orders"),
    ("legal_consent", "_DB_PATH", "legal_consent.db"),
    ("mail_audit", "DB_PATH", "mail_audit.db"),
    ("portal_store", "_DB_PATH", "portal.db"),
    ("portal_store", "_BLOB_DIR", "portal"),
    ("smime_store", "SMIME_DIR", "smime"),
    ("smime_store", "RECIPIENT_DIR", "smime/recipients"),
    ("held_mails", "_HELD_DIR", "held_mails"),
]


@pytest.fixture(scope="module")
def client():
    """TestClient mit umgangener Anmeldung und temporären Datenpfaden."""
    tmp = Path(tempfile.mkdtemp(prefix="webui-tests-"))

    import settings_store
    # Alles, was die Fixture umbiegt, wird danach zurückgestellt: Eine Testdatei,
    # die sie vor test_datenverzeichnis nutzt, ließ sonst die Pfade im
    # Temp-Ordner stehen (test_datenverzeichnis schlug dann in der Reihenfolge an).
    _alt = [(settings_store, "SETTINGS_FILE", settings_store.SETTINGS_FILE),
            (settings_store, "_data", settings_store._data)]
    settings_store.SETTINGS_FILE = tmp / "settings.json"
    settings_store._data = {}
    settings_store.init()
    # Ohne abgeschlossenes Setup liefert "/" die Einrichtungsseite — der Test
    # prüfte dann unbemerkt die falsche Seite.
    #
    # BEWUSST NUR dieses eine Feld: setzt man zusätzlich TENANT_ID/CLIENT_ID,
    # halten vier Endpunkte die erfundenen Werte für echt und versuchen
    # Azure-Aufrufe — die dann mit 500 scheitern. Die Testvorbereitung
    # darf keinen Netzwerkverkehr auslösen.
    settings_store.update({"SETUP_COMPLETE": True})

    for modul, attribut, unterpfad in _PFADE:
        m = __import__(modul)
        _alt.append((m, attribut, getattr(m, attribut)))
        ziel = tmp / unterpfad
        # Verzeichnisse ANLEGEN, nicht nur ihren Elternteil: ein Endpunkt, der
        # `iterdir()` aufruft, scheitert sonst mit FileNotFoundError und sieht
        # aus wie ein Codefehler.
        if ziel.suffix:
            ziel.parent.mkdir(parents=True, exist_ok=True)
        else:
            ziel.mkdir(parents=True, exist_ok=True)
        setattr(m, attribut, ziel)

    from fastapi import Request
    from webui.app import app, _check_auth, _require_admin

    def _angemeldet(request: Request) -> str:
        # Wie das echte _check_auth: base.html zeigt Admin-Teile nur damit.
        request.state.angemeldet = True
        return "testadmin"
    app.dependency_overrides[_check_auth] = _angemeldet
    app.dependency_overrides[_require_admin] = _angemeldet
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            yield c
    finally:
        app.dependency_overrides.clear()
        for m, attribut, wert in reversed(_alt):
            setattr(m, attribut, wert)


# ── Ebene 1: die wichtigen Seiten liefern die richtige Seite ─────────────────

# Merkmal je Seite: eine Element-ID, die NUR in dieser Vorlage vorkommt.
#
# Sprechende Wörter ("S/MIME", "Backup") wären zu schwach: liesse man
# `/settings/smime` versehentlich `betrieb.html` rendern, bestünde der Test
# weiterhin — das Wort "S/MIME" steht auch dort. Eine
# eindeutige ID beantwortet dagegen wirklich die Frage "ist es DIESE Seite".
SEITEN = [
    ("/",                    "kz-selbst"),
    ("/mails",               "mail-zeitraum"),
    ("/mailboxes",           "bk-fetch-btn-modal"),
    ("/settings",            "account-pw-mismatch"),
    ("/settings/smime",      "adv-cb-einstellungen"),
    ("/settings/signature",  "adv-cb-einstellungen"),
    ("/settings/connect",    "lic-offline-box"),
    ("/settings/routing",    "direkt-aktiv"),
    ("/settings/routing",    "acl-count"),
    ("/settings/exchange-lokal", "ews-bereich-ou"),
    ("/settings/betrieb",    "logging-btn"),
    ("/log/warteschlange",   "held-mails-table"),
    ("/log/dmarc",           "dmarc-befunde-body"),
    ("/debug",               "aufz-start-btn"),
    ("/settings/betrieb",    "backup-dl-btn"),
    ("/auth/login",          "Anmeld"),
]


@pytest.mark.parametrize("pfad,merkmal", SEITEN)
def test_seite_rendert(client, pfad, merkmal):
    r = client.get(pfad)
    assert r.status_code == 200, f"{pfad} antwortet {r.status_code}"
    assert r.headers["content-type"].startswith("text/html"), f"{pfad} liefert kein HTML"
    assert merkmal.lower() in r.text.lower(), (
        f"{pfad} rendert, aber ohne das seiteneigene Merkmal {merkmal!r} — "
        f"vermutlich die falsche Vorlage")


@pytest.mark.parametrize("pfad,merkmal", SEITEN)
def test_seite_laedt_die_gemeinsamen_helfer(client, pfad, merkmal):
    """common.js muss über base.html auf jeder Seite hängen — sonst sind esc()
    und Geschwister zur Laufzeit undefiniert."""
    if pfad == "/auth/login":
        return                                   # eigenständige Anmeldeseite
    assert "/static/common.js" in client.get(pfad).text, \
        f"{pfad} lädt common.js nicht"


def test_keine_seite_gibt_ein_geheimnis_aus(client):
    """Gesamtschutz auf Seitenebene: alle deklarierten Geheimnisse setzen und
    prüfen, dass keiner der Werte im ausgelieferten HTML auftaucht."""
    import settings_store as ss
    werte = {k: f"GEHEIMNIS-{k}" for k in ss.SECRET_KEYS
             if isinstance(ss.DEFAULTS.get(k), str)}
    ss.update(werte)
    for pfad, _ in SEITEN:
        html = client.get(pfad).text
        for k, v in werte.items():
            assert v not in html, f"{pfad} gibt {k} im Klartext aus"


def test_setup_zeigt_angeforderte_berechtigungen(client):
    """Schritt 5 zeigt den Stand der App-Rollen (Baustein _berechtigungen.html),
    und die Status-API liefert sie aus DERSELBEN Quelle wie der Graph-Antrag
    (setup_wizard._*_PERMISSION_SPECS) — die Anzeige kann nicht abdriften.

    Anmeldung per Basic-Auth: /setup umgeht die override-Dependencies und prüft
    die Session/Basic selbst; admin/admin greift auf dem frischen Test-Gateway.
    """
    import settings_store as ss
    import config as _cfg
    # Unabhängig von der Testreihenfolge: ohne Hash prüft _check_password gegen
    # config.WEBUI_PASSWORD (ein vorheriger Test setzt ADMIN_PASSWORD_HASH auf einen
    # Platzhalter). AZURE_APP_CREATED, damit der Schritt-5-Block überhaupt rendert.
    ss.update({"AZURE_APP_CREATED": True, "ADMIN_PASSWORD_HASH": ""})
    r = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin"),
                   follow_redirects=False)
    assert r.status_code == 200, f"{r.status_code} (Auth/Redirect?)"
    assert 'id="ber-app"' in r.text, "Berechtigungs-Status fehlt in Schritt 5"
    assert "Admin-Consent: erteilt" not in r.text, "fester Text statt echtem Stand"
    namen = [b["name"] for b in client.get("/api/setup/berechtigungen").json()["berechtigungen"]]
    for name in ("MailboxSettings.ReadWrite", "Mail.Send", "IMAP.AccessAsApp"):
        assert name in namen, f"Berechtigung {name} fehlt im Status"


def test_setup_nach_einrichtung_laesst_anmelde_app_ersetzen(client):
    """Nach der Einrichtung muss sich die Anmelde-App (Bootstrap) noch ersetzen
    lassen: Ist sie im Tenant gelöscht, scheitert „Erneut anmelden“ an
    AADSTS700016, und ohne Feld für eine neue Client-ID gäbe es keinen Weg zurück."""
    import settings_store as ss
    import config as _cfg
    for bootstrap in ("abcdef01-0000-4000-8000-000000000001", ""):
        ss.update({"AZURE_APP_CREATED": True, "ADMIN_PASSWORD_HASH": "",
                   "BOOTSTRAP_CLIENT_ID": bootstrap})
        r = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin"),
                       follow_redirects=False)
        assert r.status_code == 200
        assert 'id="bootstrap-wechsel-details"' in r.text, f"Ausweg fehlt (Bootstrap {bootstrap!r})"
        assert r.text.count('id="bootstrap-client-id"') == 1
        assert "AADSTS700016" in r.text
    ss.update({"BOOTSTRAP_CLIENT_ID": ""})


def test_setup_schritt5_zeigt_geloeschte_app_statt_erfolg(client, monkeypatch):
    """Hat Entra die App des Gateways als gelöscht abgelehnt (AADSTS700016),
    darf Schritt 5 nicht grün „wurde erstellt“ zeigen, sondern muss den Weg
    nennen; die Berechtigungstabelle liefert denselben Grund."""
    import settings_store as ss
    import config as _cfg
    import graph_client
    ss.update({"AZURE_APP_CREATED": True, "ADMIN_PASSWORD_HASH": ""})
    monkeypatch.setattr(graph_client, "_app_fehlt", {"abcdef01-0000-4000-8000-000000000002"})
    r = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin"), follow_redirects=False)
    assert r.status_code == 200
    assert 'id="app-fehlt-hinweis"' in r.text
    assert "App fehlt im Tenant" in r.text and "Automatisch erstellt" not in r.text
    monkeypatch.setattr("berechtigungen.status", lambda namen=None: [])
    d = client.get("/api/setup/berechtigungen").json()
    assert "abcdef01-0000-4000-8000-000000000002" in d["grund"]

    monkeypatch.setattr(graph_client, "_app_fehlt", set())
    r = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin"), follow_redirects=False)
    assert 'id="app-fehlt-hinweis"' not in r.text and "Automatisch erstellt" in r.text


def test_setup_nennt_die_fassung_des_teams_pakets(client):
    """Neben dem Download steht die Fassung, die das Paket gerade trägt — das
    Admin Center zeigt keine Versionsnummer, nur „Last modified“."""
    import settings_store as ss
    import config as _cfg
    ss.update({"ADMIN_PASSWORD_HASH": ""})
    r = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin"), follow_redirects=False)
    assert r.status_code == 200
    stand = ss.get("_TEAMS_APP_STAND")
    assert stand and stand.get("version"), "Seite hat den Stand nicht ermittelt"
    assert f"Fassung {stand['version']} · seit {ss.ortsdatum(stand['seit'])}" in r.text


# ── Ebene 2: Rundumlauf über alle parameterlosen GET-Routen ─────────────────

# Endpunkte, die fest auf das Datenverzeichnis des Containers zugreifen
# (`shutil.disk_usage("/app/data")`) und sich nicht durch Umbiegen einer
# Modulkonstanten lösen lassen. Sie sind damit ausserhalb des Containers nicht
# aufrufbar — eine Grenze dieses Netzes, kein Freibrief.
#
# Ein zentraler Datenpfad statt verstreuter "/app/data…"-Literale machte diese
# Liste überflüssig; eine nur halb eingeführte Konstante hülfe nicht.
UMGEBUNGSGEBUNDEN = {
    "/api/system/info",
    "/api/support/download",
}


# Server-Sent Events: Die Antwort endet nie. Der Rundumlauf holt vorher /log und trägt danach dessen Keks; Ablehnung ohne
# Keks: test_herkunftspruefung.py.
ENDLOS = {"/log/stream"}


def _parameterlose_get_routen() -> list[str]:
    schnappschuss = Path(__file__).parent / "routes_snapshot.json"
    return [r["pfad"] for r in json.loads(schnappschuss.read_text())
            if "GET" in r["methoden"]
            and "{" not in r["pfad"]
            and r["pfad"] not in ENDLOS
            and not r["pfad"].startswith("/static")]


def test_keine_route_antwortet_mit_serverfehler(client, monkeypatch):
    """500 heisst: der Code ist beim Aufruf gescheitert.

    Andere Statuscodes sind hier ausdrücklich in Ordnung — 422 (Pflichtparameter
    fehlt), 503 (Dienst nicht konfiguriert), 404 (Objekt gibt es nicht) sind
    legitime Antworten und hängen von der Testumgebung ab. Nur der Serverfehler
    ist immer ein Fehler.
    """
    import dns.resolver

    def ohne_dns(*_a, **_k):
        raise dns.resolver.NoNameservers()
    monkeypatch.setattr(dns.resolver, "resolve", ohne_dns)          # manche Seite schlägt beim Aufruf im DNS nach
    import updater                                                  # die Update-Prüfung fragt GitHub (im Kanal Beta das Abbild)
    monkeypatch.setattr(updater, "check_update", lambda kanal, fassung: {"ok": False, "error": "Netz im Test gesperrt"})
    fehler = []
    for pfad in _parameterlose_get_routen():
        if pfad in UMGEBUNGSGEBUNDEN:
            continue
        r = client.get(pfad, follow_redirects=False)
        # 503 ist KEIN Serverfehler, sondern "Dienst nicht konfiguriert" — in
        # der Testumgebung der Normalfall.
        if r.status_code >= 500 and r.status_code != 503:
            fehler.append(f"{pfad} → {r.status_code}")
    assert not fehler, ("Routen mit Serverfehler:\n  " + "\n  ".join(fehler)
                        + "\n\nNach einem Umbau meist ein falscher oder fehlender Import.")


def test_alle_html_seiten_erben_von_base(client):
    """Eine Seite, die base.html nicht erweitert, verliert Navigation, Dark Mode
    und common.js — beim Verschieben von Endpunkten leicht übersehen."""
    ohne = []
    for pfad, _ in SEITEN:
        if pfad == "/auth/login":
            continue
        html = client.get(pfad).text
        if 'data-theme' not in html and 'exo-theme' not in html:
            ohne.append(pfad)
    assert not ohne, f"Seiten ohne base.html-Gerüst: {ohne}"


# ── Anmeldung ist tatsächlich nötig ─────────────────────────────────────────

def test_geschuetzte_seite_ohne_anmeldung_nicht_erreichbar():
    """Ohne dependency_overrides: die Oberfläche darf nicht offen sein.
    Eigener TestClient, damit die Umgehung aus der Fixture nicht greift."""
    from webui.app import app
    gesichert = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/settings", follow_redirects=False)
            assert r.status_code in (302, 303, 307, 401), \
                f"/settings ist ohne Anmeldung mit {r.status_code} erreichbar"
            r = c.get("/api/mailboxes", follow_redirects=False)
            assert r.status_code == 401, \
                f"/api/mailboxes antwortet ohne Anmeldung mit {r.status_code}"
    finally:
        app.dependency_overrides.update(gesichert)


# ── Funktionsschalter „Zentrale Abwesenheiten": Menüpunkt und Seite ──────────────────────────────────────────────

def test_menue_und_seite_folgen_dem_schalter(client):
    import settings_store
    settings_store.update({"ABWESENHEIT_AKTIV": False})
    r = client.get("/mailboxes")
    assert 'href="/abwesenheit"' not in r.text
    r = client.get("/abwesenheit", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/setup")

    settings_store.update({"ABWESENHEIT_AKTIV": True})
    r = client.get("/mailboxes")
    assert 'href="/abwesenheit"' in r.text
    assert client.get("/abwesenheit", follow_redirects=False).status_code == 200
    settings_store.update({"ABWESENHEIT_AKTIV": False})


def test_verfassen_leiste_fuehrt_zum_self_service_und_zurueck(client):
    """Der Add-in-Knopf heisst beim Verfassen wie beim Lesen — die Verfassen-Leiste
    muss also zur Selbstverwaltung führen, und /self wieder zurück."""
    import settings_store
    settings_store.update({"ABWESENHEIT_AKTIV": True})
    r = client.get("/addin/compose")
    assert 'href="/self?von=verfassen"' in r.text and "Meine Abwesenheit &amp; Signatur" in r.text
    r = client.get("/self?von=verfassen")
    assert 'href="/addin/compose"' in r.text
    assert 'href="/addin/compose"' not in client.get("/self").text

    settings_store.update({"ABWESENHEIT_AKTIV": False})
    assert "Meine Signatur verwalten" in client.get("/addin/compose").text
    assert "<h1>Meine Signatur</h1>" in client.get("/self").text


def test_abwesenheit_aus_hinweis_zeigt_auf_den_schalter_dieser_seite(client):
    """Der Schalter steht auf dieser Seite, nicht unter „Postfächer“ — der
    Hinweis darf nicht auf /mailboxes verweisen, wo es ihn nicht gibt."""
    import re
    import settings_store
    settings_store.update({"ABWESENHEIT_AKTIV": True})
    html = client.get("/abwesenheit").text
    hinweis = re.search(r'<div id="ooo-aus-hinweis".*?</div>', html, re.S).group(0)
    ziel = re.search(r'href="#([^"]+)"', hinweis).group(1)
    assert 'id="ooo-enabled"' in html[html.index('id="' + ziel + '"'):], "Anker führt nicht zum Schalter"
    assert "/mailboxes" not in hinweis
    settings_store.update({"ABWESENHEIT_AKTIV": False})


def test_kalender_hauptschalter_sperrt_die_abhaengigen_felder(client):
    """Aus: Automatik, Termindauer und Neulesen gesperrt, Widerrufs-Hinweis sichtbar.
    An: alles bedienbar, Hinweis verborgen."""
    import re
    import settings_store
    settings_store.update({"ABWESENHEIT_AKTIV": True, "OOO_CALENDAR_READ": False})
    html = client.get("/abwesenheit").text
    bloecke = re.findall(r'<fieldset class="ooo-kal-block"[^>]*>.*?</fieldset>', html, re.S)
    assert bloecke and all("disabled" in b.split(">")[0] for b in bloecke)
    for feld in ("ooo-cal-auto", "ooo-cal-hours", "ooo-cal-refresh"):
        assert any(f'id="{feld}"' in b for b in bloecke), f"{feld} liegt nicht in einem gesperrten Block"
    assert re.search(r'id="ooo-cal-read"[^>]*>', html).group(0).find("checked") < 0
    for hinweis in ("ooo-kal-aus-hinweis", "ooo-kal-entziehen"):
        assert "hidden" not in re.search(rf'<p[^>]*id="{hinweis}"[^>]*>', html).group(0)
    assert "var KALENDER_LESEN = false;" in html

    settings_store.update({"OOO_CALENDAR_READ": True})
    html = client.get("/abwesenheit").text
    assert "disabled" not in "".join(re.findall(r'<fieldset class="ooo-kal-block"[^>]*>', html))
    for hinweis in ("ooo-kal-aus-hinweis", "ooo-kal-entziehen"):
        assert "hidden" in re.search(rf'<p[^>]*id="{hinweis}"[^>]*>', html).group(0)
    settings_store.update({"ABWESENHEIT_AKTIV": False})


@pytest.mark.parametrize("katalog,erwartet", [
    ({"zustand": "ok", "version": "1.9.156"}, "Im Teams-Katalog: Fassung 1.9.156, das Paket hat"),
    ({"zustand": "recht_fehlt", "version": None}, "<code>AppCatalog.Read.All</code> fehlt"),
    ({"zustand": "nicht_gefunden", "version": None}, "Nicht im Teams-Katalog"),
])
def test_setup_vergleicht_teams_katalog_mit_dem_paket(client, monkeypatch, katalog, erwartet):
    import settings_store as ss
    import config as _cfg
    import graph_client
    aufrufe = []

    async def fake(eid):
        aufrufe.append(eid)
        return dict(katalog)
    monkeypatch.setattr(graph_client, "teams_katalog", fake)
    ss.update({"ADMIN_PASSWORD_HASH": "", "ADDIN_ENABLED": True, "TEAMS_APP_AKTIV": True})
    # Die Seite zeigt den GEMERKTEN Stand (teams_katalog.FRISCH_S) — hier
    # soll sie den gefälschten Katalog lesen, also nichts gemerkt.
    ss.force_update({"_TEAMS_KATALOG": {}})
    html = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin")).text
    assert erwartet in html and 'id="ber-teams"' in html
    # Der Knopf nur bei veralteter Fassung: neu einstellen kann Graph nur Vorhandenes.
    assert ('id="teams-katalog-btn"' in html) is (katalog["zustand"] == "ok")

    paket = ss.get("_TEAMS_APP_STAND")["version"]                    # Paket = Katalog → aktuell
    monkeypatch.setattr(graph_client, "teams_katalog",
                        lambda eid: _gleich(paket))
    ss.force_update({"_TEAMS_KATALOG": {}})
    html = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin")).text
    assert f"Im Teams-Katalog: Fassung {paket}, aktuell" in html and 'data-zustand="ok"' in html
    assert 'id="teams-katalog-btn"' not in html

    ss.update({"TEAMS_APP_AKTIV": False})                            # aus → keine Abfrage
    n = len(aufrufe)
    html = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin")).text
    assert len(aufrufe) == n and 'id="teams-katalog-stand"' not in html and 'id="ber-teams"' not in html
    ss.update({"ADDIN_ENABLED": False})


def test_setup_bietet_das_verfassen_addin_an(client):
    """Die Einrichtung bietet neben dem Knopf auch das Add-in an, das beim
    Verfassen selbst einfügt — gemountet allein genügt nicht, es muss verlinkt
    sein, und der Hinweis am Knopf darf sich nicht wie das automatische
    Einfügen lesen."""
    import re
    import settings_store as ss
    import config as _cfg
    ss.update({"ADMIN_PASSWORD_HASH": "", "ADDIN_ENABLED": True})
    try:
        html = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin")).text
        assert 'id="addin-verfassen"' in html
        assert "Zeigt die Gateway-Signatur beim Verfassen direkt" not in html
        urls = set(re.findall(r'<code[^>]*>(https?://[^<]*/addin/verfassen/manifest\.xml)</code>', html))
        assert len(urls) == 1, urls
        # Die angebotene Adresse liefert wirklich das Add-in mit Start-Ereignis
        pfad = urls.pop().split("://", 1)[1].split("/", 1)[1]
        xml = client.get("/" + pfad).text
        assert 'LaunchEvent Type="OnNewMessageCompose"' in xml
        # … und deren Fassung steht danach neben der Adresse
        version = ss.get("_ADDIN_VERFASSEN_STAND")["version"]
        html = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin")).text
        assert f"Fassung {version}" in html.split('id="addin-verfassen-fassung"', 1)[1][:200]
    finally:
        ss.update({"ADDIN_ENABLED": False})


async def _gleich(version):
    return {"zustand": "ok", "version": version}


def test_berechtigungen_erteilen_verlangt_nur_zwei_scopes(client, monkeypatch):
    """Nachtragen einer App-Rolle braucht nicht die Schreibrechte des vollen
    Einrichtungslaufs (Directory.ReadWrite.All, RoleManagement.ReadWrite.Directory).
    Weder das Zustimmungsfenster noch der Code-Tausch im Callback darf sie
    verlangen."""
    import urllib.parse
    import pkce
    import setup_wizard
    url = client.get("/api/setup/berechtigungen/erteilen").json()["auth_url"]
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert q["scope"][0].split() == pkce.BERECHTIGUNGEN_SCOPES
    for zuviel in ("Directory.ReadWrite.All", "RoleManagement.ReadWrite.Directory", "offline_access"):
        assert zuviel not in q["scope"][0]

    getauscht = {}

    async def tausch(code, verifier, redirect_uri, scopes=None):
        getauscht["scopes"] = scopes
        return {"access_token": "tok"}

    async def nachziehen(tok):
        return {"ok": True, "fehler": []}
    monkeypatch.setattr(pkce, "exchange_code", tausch)
    monkeypatch.setattr(setup_wizard, "berechtigungen_nachziehen", nachziehen)
    r = client.get(f"/auth/callback?code=c&state={q['state'][0]}")
    assert r.status_code == 200 and "berechtigungen-done" in r.text
    assert getauscht["scopes"] == pkce.BERECHTIGUNGEN_SCOPES


ABLAEUFE = {"arm": "arm-auth-fail", "berechtigungen": "berechtigungen-fail", "watchdog_grants": "watchdog-grants-fail",
            "teams_katalog": "teams-katalog-fail", "setup": "setup-auth-fail", "patch_redirect_uri": "setup-auth-fail"}


@pytest.mark.parametrize("wie", ["abgelehnt", "tausch", "mfa"])
@pytest.mark.parametrize("flow", ABLAEUFE)
def test_gescheiterte_anmeldung_erscheint_im_fenster(client, monkeypatch, flow, wie):
    """„Cancel“ bei Microsoft endete in „Internal Server Error“: Die Einrichtungsseite wurde ohne ihre Angaben gezeichnet."""
    import pkce
    state, _ = pkce.create_session("https://sig.firma.at/auth/callback", flow=flow)

    async def tausch(*a, **k):
        raise pkce.InteractionRequired("MFA </script>") if wie == "mfa" else RuntimeError("kaputt </script>")
    monkeypatch.setattr(pkce, "exchange_code", tausch)
    url = (f"/auth/callback?error=consent_required&error_description=AADSTS65004+declined&state={state}" if wie == "abgelehnt"
           else f"/auth/callback?code=c&state={state}")
    r = client.get(url)
    assert r.status_code == 200 and f'"type": "{ABLAEUFE[flow]}"' in r.text
    assert ("Es wurde nichts geändert" in r.text) is (wie == "abgelehnt")
    assert r.text.count("</script>") == 1


def test_abbruch_ohne_sitzung_zeigt_keine_verwaltungsseite(client):
    r = client.get("/auth/callback?error=access_denied&error_description=%3Cb%3Ex&state=unbekannt")
    assert r.status_code == 200 and "Anmeldung abgelaufen" in r.text and "<b>x" not in r.text


def test_azure_anmeldung_ohne_gateway_anmeldung_nennt_den_grund(client, monkeypatch):
    import keyvault
    import pkce
    from webui.routen import anmeldung
    state, _ = pkce.create_session("https://sig.firma.at/auth/callback", flow="arm")

    async def tausch(*a, **k):
        return {"access_token": "geheimwert"}
    monkeypatch.setattr(pkce, "exchange_code", tausch)
    monkeypatch.setattr(anmeldung, "_get_session_user", lambda request: None)
    monkeypatch.setattr(keyvault, "store_user_arm_token", lambda *a: pytest.fail("ohne Benutzer nichts speichern"))
    r = client.get(f"/auth/callback?code=c&state={state}")
    assert '"arm-auth-fail"' in r.text and "nicht am Gateway angemeldet" in r.text and "geheimwert" not in r.text


def test_jeder_anmeldeablauf_ist_bedacht():
    import re as _re
    from pathlib import Path
    app = Path(__file__).resolve().parents[1] / "app"
    alle = {m for f in app.rglob("*.py") for m in _re.findall(r'create_session\([^)]*?flow="([a-z_]+)"', f.read_text(encoding="utf-8"), _re.S)}
    assert alle - {"sso"} <= set(ABLAEUFE) and len(alle) >= 5, alle


def _eingefuegt(client, monkeypatch, start_url, gerufen):
    """Anmeldung starten und die localhost-Adresse über /api/setup/auth-paste
    zurückgeben — wie der Betreiber, wenn die HTTPS-Rücksprungadresse fehlt."""
    import urllib.parse
    import pkce
    import setup_wizard
    d = client.get(start_url).json()
    state = urllib.parse.parse_qs(urllib.parse.urlsplit(d["auth_url"]).query)["state"][0]

    async def tausch(code, verifier, redirect_uri, scopes=None):
        gerufen["scopes"] = scopes
        return {"access_token": "tok"}

    async def nachziehen(tok):
        gerufen["nachziehen"] = tok
        return {"ok": True, "fehler": []}

    async def einrichtung(tok):
        gerufen["einrichtung"] = tok
        return {}

    async def rueckadresse(tok, host):
        gerufen["rueckadresse"] = tok

    async def grants(tok, oid):
        gerufen["grants"] = oid
        return {"app_role": True, "global_reader": True, "app_id": "APP"}
    monkeypatch.setattr(pkce, "exchange_code", tausch)
    monkeypatch.setattr(setup_wizard, "berechtigungen_nachziehen", nachziehen)
    monkeypatch.setattr(setup_wizard, "run_post_auth_setup", einrichtung)
    monkeypatch.setattr(setup_wizard, "patch_bootstrap_redirect_uri", rueckadresse)
    monkeypatch.setattr(setup_wizard, "grant_watchdog_graph_roles", grants)
    return d, client.post("/api/setup/auth-paste",
                          json={"url": f"http://localhost:8080/auth/callback?code=c&state={state}"})


def test_eingefuegte_berechtigungs_anmeldung_ist_keine_einrichtung(client, monkeypatch):
    """Endet „Fehlende Berechtigungen erteilen“ auf localhost, fügt der Betreiber
    die Adresse ein. Das darf nicht die komplette Ersteinrichtung
    (run_post_auth_setup) auslösen — mit Token-Tausch über die Bootstrap-Vorgabe."""
    import pkce
    gerufen = {}
    d, r = _eingefuegt(client, monkeypatch, "/api/setup/berechtigungen/erteilen", gerufen)
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["flow"] == "berechtigungen"
    assert "einrichtung" not in gerufen, "Ersteinrichtung für einen Berechtigungs-Code"
    assert gerufen["nachziehen"] == "tok"
    assert gerufen["scopes"] == pkce.BERECHTIGUNGEN_SCOPES
    # heilt die Ursache gleich mit: Rücksprungadresse an der Bootstrap-App ergänzen
    assert gerufen["rueckadresse"] == "tok"


def test_eingefuegte_waechter_anmeldung_erteilt_zuweisungen(client, monkeypatch):
    gerufen = {}
    oid = "11111111-2222-3333-4444-555555555555"
    d, r = _eingefuegt(client, monkeypatch, f"/api/watchdog/start-grants?mi_object_id={oid}", gerufen)
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["app_id"] == "APP"
    assert gerufen["grants"] == oid and "einrichtung" not in gerufen


def test_eingefuegte_einrichtung_bleibt_einrichtung(client, monkeypatch):
    gerufen = {}
    d, r = _eingefuegt(client, monkeypatch, "/auth/start?localhost=1", gerufen)
    assert r.status_code == 200 and r.json()["ok"] is True
    assert gerufen["einrichtung"] == "tok" and "nachziehen" not in gerufen


def test_sso_anmeldung_laesst_sich_nicht_einfuegen(client, monkeypatch):
    import pkce
    _state, url = pkce.create_session("http://localhost:8080/auth/callback", flow="sso")
    gerufen = {}

    async def tausch(*a, **kw):
        gerufen["tausch"] = True
        return {"access_token": "tok"}
    monkeypatch.setattr(pkce, "exchange_code", tausch)
    r = client.post("/api/setup/auth-paste",
                    json={"url": f"http://localhost:8080/auth/callback?code=c&state={_state}"})
    assert r.status_code == 400 and "tausch" not in gerufen


def test_erteilen_meldet_localhost_rueckkehr(client, monkeypatch):
    """Die Box zeigt das Einfügefeld nur, wenn die Anmeldung auf localhost endet."""
    from webui.routen import anmeldung
    monkeypatch.setattr(anmeldung, "_setup_redirect_uri", lambda: "http://localhost:8080/auth/callback")
    assert client.get("/api/setup/berechtigungen/erteilen").json()["einfuegen"] is True
    monkeypatch.setattr(anmeldung, "_setup_redirect_uri", lambda: "https://sig.example/auth/callback")
    assert client.get("/api/setup/berechtigungen/erteilen").json()["einfuegen"] is False


def test_abgelaufene_anmeldung_meldet_sich_im_popup(client, monkeypatch):
    """Kehrt das Zustimmungs-Popup nach Ablauf der PKCE-Sitzung zurück, darf es
    nicht still auf der Gateway-Anmeldung landen, ohne dass das Hauptfenster es
    erfährt. Die Seite meldet „anmeldung-abgelaufen" ans öffnende Fenster; ohne
    öffnendes Fenster (SSO als ganze Seite) weiter zur Anmeldung."""
    import time
    import urllib.parse
    import pkce
    url = client.get("/api/setup/berechtigungen/erteilen").json()["auth_url"]
    state = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["state"][0]
    # 20 Minuten Bedenkzeit (MFA, Rechte prüfen) — muss noch reichen
    pkce._sessions[state]["created_at"] = time.monotonic() - 20 * 60

    async def tausch(code, verifier, redirect_uri, scopes=None):
        return {"access_token": "tok"}

    async def nachziehen(tok):
        return {"ok": True, "fehler": []}
    import setup_wizard
    monkeypatch.setattr(pkce, "exchange_code", tausch)
    monkeypatch.setattr(setup_wizard, "berechtigungen_nachziehen", nachziehen)
    r = client.get(f"/auth/callback?code=c&state={state}", follow_redirects=False)
    assert r.status_code == 200 and "berechtigungen-done" in r.text

    r = client.get("/auth/callback?code=c&state=unbekannt", follow_redirects=False)
    assert r.status_code == 200
    assert '"type": "anmeldung-abgelaufen"' in r.text
    assert "location.replace('/auth/login?error=session_expired')" in r.text



# ── S/MIME: Zertifikat bestellen mit Standardbezugsweg ──────────────────────

import re  # noqa: E402
import subprocess  # noqa: E402
import shutil  # noqa: E402

_WEGE = [{"name": "castle_acme", "label": "CASTLE", "auto": True, "ready": True},
         {"name": "assisted_manual", "label": "Assistiert manuell", "auto": False, "ready": True}]


def _smime_neu(client, monkeypatch, vorgabe, mit_zertifikat=False):
    import ca_backends
    import settings_store
    import smime_store
    if mit_zertifikat:
        zert = {"email": "neu@x.example", "slot_id": "s1", "is_default": True, "subject": "CN=neu", "issuer": "CN=CA",
                "days_left": 100, "not_after": "2027-04-01", "expiry": "2027-04-01", "has_local_key": True}
        monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [zert] if e == "neu@x.example" else [])
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG",
                        {"g1": {"primary": "neu@x.example", "smime": True}})
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {})
    monkeypatch.setitem(settings_store._data, "SMIME_AUTO_ENROLL_CA", vorgabe)

    async def wege():
        return _WEGE
    monkeypatch.setattr(ca_backends, "list_backends_aktuell", wege)
    r = client.get("/smime")
    assert r.status_code == 200
    zeile = r.text[r.text.index("<strong style=\"font-size:14px\">neu@x.example</strong>"):]
    zeile = zeile[:zeile.index("lifecycle-section")]
    knopf = re.search(r'<button id="ae-btn-neu_x_example"[^>]*>', zeile, re.S).group(0)
    return r.text, zeile, knopf


def test_postfach_ohne_zertifikat_hat_knopf_zertifikat_bestellen(client, monkeypatch):
    html, zeile, knopf = _smime_neu(client, monkeypatch, "castle_acme")
    assert "Zertifikat bestellen" in zeile
    assert 'startAutoEnroll(&#34;neu@x.example&#34;' in knopf and "disabled" not in knopf
    # Lifecycle-Auswahl zeigt den Weg aus der Vorgabe
    auswahl = html[html.index('class="lc-backend" aria-label="Bezugsweg für neu@x.example"'):]
    auswahl = auswahl[:auswahl.index("</select>")]
    assert re.search(r'value="castle_acme"\s+selected', auswahl), auswahl


def test_ohne_vorgabe_oeffnet_der_knopf_die_einstellungen(client, monkeypatch):
    html, zeile, knopf = _smime_neu(client, monkeypatch, "")
    assert "_zeileMehr(event, this)" in knopf and "startAutoEnroll" not in knopf
    assert "disabled" not in knopf, "ausgegraut war die Sackgasse"


@pytest.mark.parametrize("mit_zertifikat", [False, True])
@pytest.mark.parametrize("vorgabe, aufruf", [("castle_acme", "startAutoEnroll("), ("", "_zeileMehr(event, this)")])
def test_bestellknopf_heisst_mit_und_ohne_zertifikat_gleich(client, monkeypatch, mit_zertifikat, vorgabe, aufruf):
    _html, zeile, knopf = _smime_neu(client, monkeypatch, vorgabe, mit_zertifikat)
    assert ("kein Zertifikat</span>" in zeile) is not mit_zertifikat, "Testlage stimmt nicht"
    beschriftung = zeile[zeile.index(knopf) + len(knopf):].split("</button>")[0].strip()
    assert beschriftung == "Zertifikat bestellen"
    assert aufruf in knopf and "disabled" not in knopf and "not-allowed" not in knopf


def test_auto_enroll_ist_keine_knopfbeschriftung():
    """Geschwister: Kein Knopf und kein Hinweis verweist auf Beschriftungen, die es nicht gibt."""
    wurzel = Path(__file__).resolve().parent.parent
    for p in sorted((wurzel / "app" / "webui" / "templates").glob("*.html")):
        for m in re.finditer(r"<button\b[^>]*>(.*?)</button>", p.read_text(encoding="utf-8"), re.S):
            assert "auto-enroll" not in m.group(1).lower(), f"{p.name}: {m.group(1).strip()[:60]}"
    texte = (wurzel / "app" / "abnahme.py").read_text(encoding="utf-8")
    assert "„Jetzt erneuern“" not in texte and "„Zertifikat bestellen“" in texte


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
@pytest.mark.parametrize("weg, erwartet", [("castle_acme", "bestellen"), ("assisted_manual", "aufklappen"),
                                           ("hub", "aufklappen")])
def test_umstellen_des_bezugswegs_graut_den_knopf_nie_aus(weg, erwartet):
    quelle = (Path(__file__).resolve().parent.parent / "app/webui/templates/smime.html").read_text(encoding="utf-8")
    funktion = quelle[quelle.index("function _onBackendChange("):quelle.index("async function saveCaConfig(")]
    js = f"""var ruf = '', alert = () => {{}}, knopf = {{ style: {{}}, title: '', attr: {{}}, setAttribute(k) {{ this.attr[k] = 1; }}, removeAttribute() {{}} }};
    var _BACKEND_CAPS = [{{name: 'castle_acme', label: 'CASTLE', auto: true, ready: true}}, {{name: 'assisted_manual', label: 'Manuell'}},
                         {{name: 'hub', label: 'Hub', auto: true, ready: false, not_ready_reason: 'Hub nicht verbunden'}}];
    var CSS = {{ escape: x => x }}, document = {{ querySelector: () => null, getElementById: () => knopf }};
    function startAutoEnroll() {{ ruf = 'bestellen'; }} function _zeileMehr() {{ ruf = 'aufklappen'; }}
    {funktion}
    _onBackendChange('a@x.example', '{weg}'); knopf.onclick({{}});
    console.log(JSON.stringify([ruf, Object.keys(knopf.attr), knopf.style, knopf.title]));"""
    aus = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True, timeout=20)
    ruf, attr, stil, titel = json.loads(aus.stdout)
    assert ruf == erwartet and attr == [] and stil == {}
    assert titel == {"castle_acme": "", "hub": "Hub nicht verbunden",
                     "assisted_manual": "Erst einen Bezugsweg wählen — „Manuell“ bestellt nicht selbst"}[weg]


def test_selektoren_ohne_typografische_anfuehrungszeichen():
    """[data-x=”…”] ist gültiges CSS, trifft aber nie — der Fehler bleibt stumm."""
    ordner = Path(__file__).resolve().parent.parent / "app" / "webui"
    for p in [*ordner.glob("templates/*.html"), *ordner.glob("static/*.js"), *ordner.glob("static/*.css")]:
        assert not re.search(r"\[[\w-]+[~^$*|]?=[”“„‚‘’]", p.read_text(encoding="utf-8")), p.name


def test_abschnitt_heisst_bezug_und_erneuerung(client, monkeypatch):
    html, zeile, _knopf = _smime_neu(client, monkeypatch, "castle_acme")
    assert 'title="Bezug und Erneuerung"' in zeile and "</span> Bezug und Erneuerung" in html
    sichtbar = re.sub(r"<script\b.*?</script>|<!--.*?-->|<[^>]+>", " ", html, flags=re.S)
    assert "Lifecycle" not in sichtbar and "Auto-Enroll" not in sichtbar


def test_bestellung_ueber_vorgabe_haelt_den_weg_am_postfach_fest(client, monkeypatch):
    import ca_backends
    import settings_store
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG",
                        {"g1": {"primary": "neu@x.example", "smime": True}})
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {})
    monkeypatch.setitem(settings_store._data, "SMIME_AUTO_ENROLL_CA", "castle_acme")
    gerufen = {}

    class _Weg:
        def get_name(self): return "castle_acme"
        def can_auto_renew(self): return True
        async def initiate_renewal(self, email, cfg, extra=None):
            gerufen["email"] = email

    monkeypatch.setattr(ca_backends, "get_backend", lambda name: _Weg())
    r = client.post("/api/smime/renewal/initiate/neu@x.example", json={})
    assert r.status_code == 200, r.text
    assert gerufen["email"] == "neu@x.example"
    assert settings_store.get("CA_USER_CONFIG")["neu@x.example"]["backend"] == "castle_acme"


# ── Einwilligung: Bestätigungsseite des Postfachinhabers ────────────────────

@pytest.fixture
def ew_ablage(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    return tmp_path


def test_einwilligung_get_aendert_nichts(client, ew_ablage):
    """Mail-Scanner öffnen Links vorab — der Aufruf allein darf nicht zustimmen."""
    import einwilligung
    token = einwilligung.anfrage_erstellen("inhaber@x.example", "castle_acme")
    r = client.get(f"/einwilligung/{token}")
    assert r.status_code == 200 and 'value="ja"' in r.text and "checkbox" not in r.text
    assert einwilligung.liegt_vor("inhaber@x.example") is None
    assert einwilligung.anfrage_lesen(token), "Link durch blosses Öffnen verbraucht"


@pytest.mark.parametrize("daten", [{}, {"antwort": ""}, {"antwort": "vielleicht"}])
def test_nur_der_knopf_zustimmen_stimmt_zu(client, ew_ablage, daten):
    import einwilligung
    token = einwilligung.anfrage_erstellen("inhaber@x.example", "castle_acme")
    client.post(f"/einwilligung/{token}", data=daten)
    assert einwilligung.liegt_vor("inhaber@x.example") is None


def test_zustimmung_gilt_fuer_beide_genannten_punkte(client, ew_ablage):
    import einwilligung
    token = einwilligung.anfrage_erstellen("inhaber@x.example", "castle_acme")
    text = client.get(f"/einwilligung/{token}").text
    assert "zu suchen und zu lesen" in text and "in meinem Namen zu bestätigen" in text
    client.post(f"/einwilligung/{token}", data={"antwort": "ja"})
    assert einwilligung.liegt_vor("inhaber@x.example")["umfang"] == ["lesen", "im_namen"]


def test_einwilligung_zustimmung_startet_bestellung(client, ew_ablage, monkeypatch):
    import ca_backends
    import einwilligung
    import settings_store
    gestartet = {}

    class _Weg:
        def get_kurzname(self): return "CASTLE"
        def get_ca_name(self): return "CASTLE"
        def pruefweg(self): return "antwort"
        def ist_test(self): return False
        def ca_mails_bekannt(self): return True
        async def initiate_renewal(self, email, cfg, extra=None):
            gestartet.update(email=email, extra=extra, backend=cfg.get("backend"))
    monkeypatch.setattr(ca_backends, "get_backend", lambda name: _Weg())
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG", {"g1": {"primary": "inhaber@x.example", "smime": True}})
    token = einwilligung.anfrage_erstellen("inhaber@x.example", "castle_acme", "2026-10-22T10:00:00Z")
    r = client.post(f"/einwilligung/{token}", data={"antwort": "ja", "lesen": "1", "im_namen": "1"})
    assert r.status_code == 200 and "Zustimmung gespeichert" in r.text
    assert einwilligung.liegt_vor("inhaber@x.example")["von"] == "nutzer"
    assert gestartet == {"email": "inhaber@x.example", "backend": "castle_acme",
                         "extra": {"ca_terms_accepted_at": "2026-10-22T10:00:00Z"}}
    assert "nicht mehr gültig" in client.get(f"/einwilligung/{token}").text, "einmalig"


def test_einwilligung_ablehnen(client, ew_ablage):
    import einwilligung
    token = einwilligung.anfrage_erstellen("inhaber@x.example", "castle_acme")
    r = client.post(f"/einwilligung/{token}", data={"antwort": "nein"})
    assert "Abgelehnt" in r.text and einwilligung.liegt_vor("inhaber@x.example") is None


def test_unbekannter_link(client, ew_ablage):
    assert "nicht mehr gültig" in client.get("/einwilligung/gibtsnicht").text
    assert "nicht mehr gültig" in client.post("/einwilligung/gibtsnicht",
                                              data={"antwort": "ja", "lesen": "1", "im_namen": "1"}).text


def test_bestellen_ohne_einwilligung_meldet_409(client, ew_ablage, monkeypatch):
    import acme_state
    import ca_backends
    import settings_store
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG",
                        {"g1": {"primary": "neu@x.example", "smime": True}})
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {"neu@x.example": {"backend": "castle_acme"}})

    class _Weg:
        def get_name(self): return "castle_acme"
        def can_auto_renew(self): return True
        async def initiate_renewal(self, email, cfg, extra=None):
            raise acme_state.EinwilligungFehlt("fehlt")
    monkeypatch.setattr(ca_backends, "get_backend", lambda name: _Weg())
    r = client.post("/api/smime/renewal/initiate/neu@x.example", json={})
    assert r.status_code == 409 and r.json()["einwilligung_fehlt"] is True


def test_admin_einwilligung_haelt_den_namen_fest(client, ew_ablage):
    import einwilligung
    r = client.post("/api/smime/einwilligung/neu@x.example", json={"aktion": "admin"})
    assert r.status_code == 200 and r.json()["zustand"] == "erteilt"
    assert einwilligung.liegt_vor("neu@x.example")["von"] == "admin:testadmin"
    r = client.post("/api/smime/einwilligung/neu@x.example", json={"aktion": "widerrufen"})
    assert r.json()["zustand"] == "fehlt"


@pytest.mark.parametrize("smime, weg, status", [(True, "castle_acme", 200), (False, "castle_acme", 409),
                                                 (True, "hub:gibt_es_nicht", 409), (True, "assisted_manual", 409)])
def test_angefragt_wird_nur_was_danach_auch_bestellt_werden_kann(client, ew_ablage, monkeypatch, smime, weg, status):
    """Ein altes Zertifikat hält ein Postfach auf der S/MIME-Seite, auch wenn es hier nicht mehr eingerichtet ist."""
    import notification
    import settings_store
    gesendet = []
    monkeypatch.setattr(notification, "send_einwilligung_anfrage", lambda *a, **k: gesendet.append(a[0]) or True)
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG", {"g1": {"primary": "neu@x.example", "smime": smime}})
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {"neu@x.example": {"backend": weg}})
    r = client.post("/api/smime/einwilligung/neu@x.example", json={"aktion": "anfragen"})
    assert r.status_code == status and gesendet == (["neu@x.example"] if status == 200 else [])
    if status != 200:
        assert "Nicht angefragt" in r.json()["error"]


@pytest.mark.parametrize("smime", [True, False])
def test_zustimmung_bestellt_nur_bei_aktiviertem_smime(client, ew_ablage, monkeypatch, smime):
    import einwilligung
    import settings_store
    from ca_backends.castle_acme import CastleAcmeBackend
    bestellt = []

    async def bestellen(self, email, cfg, extra=None):
        bestellt.append(email)
        return True
    monkeypatch.setattr(CastleAcmeBackend, "initiate_renewal", bestellen)
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG", {"g1": {"primary": "neu@x.example", "smime": smime}})
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {})
    link = "/einwilligung/" + einwilligung.anfrage_erstellen("neu@x.example", "castle_acme")
    with client:
        client.post(link, data={"antwort": "ja", "lesen": "1", "im_namen": "1"})
        client.get("/einwilligung/x")
    assert bestellt == (["neu@x.example"] if smime else [])


def test_jede_seite_zeigt_admins_die_admin_sicht(client, monkeypatch):
    """Jede HTML-Seite zeigt einer ECHTEN Admin-Sitzung die Admin-Sicht
    (Sammelpunkt). Ohne dependency_overrides — gerade die Anmeldeprüfung ist
    gemeint: base.html zeigt sie nur mit `request.state.angemeldet`, den
    `_check_auth` setzt. Prüft eine Seite wie `/setup` selbst, zeigt sie
    sonst das Menü eines Nicht-Admins."""
    import aufgaben
    import sso
    from fastapi.routing import APIRoute
    from webui.app import app
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-seiten")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    monkeypatch.setattr(aufgaben, "offene", lambda: [])
    gesichert = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    geprueft, ohne = [], []
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            c.cookies.set(sso.SESSION_COOKIE,
                          sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN))
            # Derselbe Aufzähler wie die Routen-Momentaufnahme: `app.routes`
            # allein sieht die eingebundenen Router nicht (FastAPI ≥ 0.139).
            from test_routes import _alle_route_objekte
            for r in _alle_route_objekte():
                if (not isinstance(r, APIRoute) or "GET" not in r.methods or "{" in r.path
                        or r.path.startswith(("/api/", "/auth/", "/log/"))):
                    continue
                antwort = c.get(r.path, follow_redirects=False)
                if antwort.status_code != 200 or 'id="main-nav"' not in antwort.text:
                    continue
                geprueft.append(r.path)
                if 'id="aufgaben-btn"' not in antwort.text:
                    ohne.append(r.path)
    finally:
        app.dependency_overrides.update(gesichert)
    assert {"/setup", "/settings", "/mailboxes", "/template"} <= set(geprueft), geprueft
    assert not ohne, f"Admin sieht hier die Nicht-Admin-Sicht: {ohne}"


# ── Self-Service-Zustandszeile: Gruppen als Kästchen, einzeln Freigeschaltete ──

def test_self_service_gruppen_und_einzelfreigaben(client):
    """Die Zustandszeile (mailboxes.html, selfTplStandZeigen) bekommt die Zahl der
    Postfächer mit `self_templates: true` vom Server — sonst meldete sie „niemand“,
    obwohl selfservice._darf_vorlagen_waehlen diese Postfächer zulässt."""
    import settings_store
    alt = {k: settings_store.get(k) for k in ("INTERNAL_GROUPS", "MAILBOX_CONFIG", "SELF_TEMPLATE_GROUPS")}
    setze(settings_store, {
        "INTERNAL_GROUPS": {"Vertrieb": [], "Technik": []},
        "MAILBOX_CONFIG": {"g1": {"sig": True, "self_templates": True},
                           "g2": {"sig": True, "self_templates": "ja"},   # nur echtes True zählt
                           "g3": {"sig": True}},
        "SELF_TEMPLATE_GROUPS": ["Technik"]})
    try:
        html = client.get("/mailboxes").text
        assert 'data-einzeln="1"' in html
        assert re.search(r'class="self-tpl-gruppe" value="Technik" onchange="saveSelfTplGroups\(\)"\s*checked', html)
        assert re.search(r'class="self-tpl-gruppe" value="Vertrieb" onchange="saveSelfTplGroups\(\)"\s*>', html)
    finally:
        setze(settings_store, alt)


def test_setup_zeigt_die_befehle_zum_einspielen_der_add_in_fassungen(client):
    import settings_store as ss
    import config as _cfg
    ss.update({"ADMIN_PASSWORD_HASH": "", "ADDIN_ENABLED": True, "ADDIN_BASE_URL": "https://sig.example"})
    html = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin")).text
    assert 'id="addin-powershell"' in html and "Connect-OrganizationAddInService" in html
    for art in ("verfassen", "knopf", "senden"):
        assert f'id="addin-ps-{art}"' in html
    assert html.count("Set-OrganizationAddIn -ProductId") == 3


def test_schalter_einrichtungsdaten_nur_mit_anmeldung_am_hub(client, monkeypatch):
    """Der Schalter steht nur, wenn das Gateway am Hub angemeldet ist; ohne Anmeldung die Wahl des Hubs."""
    import hub_client
    assert 'id="einrichtung-teilen"' not in client.get("/settings/connect").text
    monkeypatch.setattr(hub_client, "is_registered", lambda: True)
    html = client.get("/settings/connect").text
    assert 'id="einrichtung-teilen"' in html and "Was genau gesendet würde" in html
