"""Umstieg der Add-ins: Das neue Knopf-Manifest gibt es erst, wenn das Verfassen-Add-in angekommen ist."""
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import pytest

import addin_laufzeit as al
import addin_umstieg as um
import addin_verteilung as verteilung
import settings_store
from webui.routen import addin as ad
from webui.routen import addin_senden, addin_verfassen as av

BASE = "https://gw.firma.at"
T0 = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
A, B = "a@firma.at", "b@firma.at"


@pytest.fixture
def anlage(monkeypatch):
    """Generation 2 ist umgelegt; der Betreiber hat im Admin Center noch die alte Fassung."""
    werte = {"GATEWAY_NAME": "EXO Signature Gateway", "MAILBOX_CONFIG": {A: {"sig": True}, B: {"sig": True}},
             "ADDIN_ENABLED": True, "_ADDIN_VERFASSEN_STAND": {"version": "1.19.0"},
             "_ADDIN_KATALOG": {"verfassen": {"version": "1.17.18", "gesehen": "2026-01-01T00:00:00Z"}}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", werte.update)
    monkeypatch.setattr(um, "MANIFEST_GENERATION", 2)
    monkeypatch.setattr(al, "_jetzt", lambda: T0)
    return werte


def _katalog_neu(werte):
    werte["_ADDIN_KATALOG"] = {"verfassen": {"version": "1.19.0", "gesehen": verteilung._iso(T0)}}


def _melden(pf, gen, wann=T0, client="PC"):
    assert al.gesehen(pf, client, "1.19.0", wann, gen=str(gen))


def test_ausgeschaltet_bleibt_alles_beim_alten(anlage, monkeypatch):
    monkeypatch.setattr(um, "MANIFEST_GENERATION", 1)
    _melden(A, 1)
    assert um.lage()["zustand"] == um.AUS and not um.gesperrt() and um.knopf_generation() == 1


def test_ablauf_bis_alle_umgestellt_sind(anlage):
    _melden(A, 1), _melden(B, 1)
    assert um.lage(T0)["zustand"] == um.BEREIT and um.gesperrt() and um.knopf_generation() == 1
    _katalog_neu(anlage)
    st = um.lage(T0)
    assert st["zustand"] == um.WARTET and st["gemeldet"] == 0 and st["frist"] == ""
    _melden(A, 2, T0 + timedelta(hours=5))
    st = um.lage(T0 + timedelta(hours=6))
    assert (st["zustand"], st["umgestellt"], st["aktiv"]) == (um.WARTET, 1, 2)
    assert [o["adresse"] for o in st["ohne"]] == [B]
    assert st["frist"] == (T0 + timedelta(hours=72)).isoformat()
    _melden(B, 2, T0 + timedelta(hours=7))
    assert um.lage(T0 + timedelta(hours=8))["zustand"] == um.FREI and um.knopf_generation() == 2


def test_liste_nennt_adressen_statt_schluessel(anlage):
    anlage["MAILBOX_CONFIG"] = {"11111111-2222-3333-4444-555555555555": {"primary": A, "known_addresses": [A], "sig": True}}
    _melden(A, 1)
    assert [o["adresse"] for o in um.lage(T0)["ohne"]] == [A]


def test_frist_endet_72_stunden_nach_dem_hochladen(anlage):
    _melden(A, 1), _melden(B, 1)
    _katalog_neu(anlage)                                          # hochgeladen um T0
    _melden(A, 2, T0 + timedelta(hours=30))                       # die spätere erste Meldung verlängert nichts
    ende = T0 + timedelta(hours=72)
    assert um.lage(ende - timedelta(seconds=1))["zustand"] == um.WARTET
    assert um.lage(ende - timedelta(seconds=1))["frist"] == ende.isoformat()
    assert um.lage(ende)["zustand"] == um.FREI


def test_frist_ab_der_ersten_meldung_wenn_das_hochladen_unbekannt_ist(anlage):
    """Von Hand hochgeladen, Exchange verweigert das Nachlesen: Im gemerkten Katalog steht noch die alte Fassung."""
    _melden(A, 1), _melden(B, 1)
    _melden(A, 2, T0 + timedelta(hours=30))
    _melden(A, 2, T0 + timedelta(hours=60))                       # spätere Meldung verschiebt die Frist nicht
    ende = T0 + timedelta(hours=102)
    assert um.lage(ende - timedelta(seconds=1))["zustand"] == um.WARTET
    assert um.lage(ende)["zustand"] == um.FREI


def test_ohne_eine_einzige_meldung_bleibt_es_zurueckgehalten(anlage):
    _melden(A, 1, T0 + timedelta(hours=100))
    _katalog_neu(anlage)
    assert um.lage(T0 + timedelta(hours=100))["zustand"] == um.WARTET


def test_einmal_frei_bleibt_frei(anlage):
    _melden(A, 2)
    assert um.lage(T0)["zustand"] == um.FREI
    _melden(B, 1, T0 + timedelta(days=1))                         # kommt aus dem Urlaub mit altem Manifest zurück
    assert um.lage(T0 + timedelta(days=1))["zustand"] == um.FREI


def test_neue_installation_wartet_nicht_und_legt_sich_nicht_fest(anlage):
    anlage["_ADDIN_KATALOG"] = {}
    assert um.lage(T0)["zustand"] == um.FREI
    _melden(A, 1)
    assert um.lage(T0)["zustand"] == um.BEREIT


def test_freigabe_von_hand_nur_ohne_meldung(anlage):
    _melden(A, 1)
    assert um.freigeben("chefin@firma.at")[0]
    st = um.lage(T0)
    assert st["zustand"] == um.FREI and st["wer"] == "chefin@firma.at"


def test_freigabe_von_hand_abgelehnt_sobald_die_umstellung_laeuft(anlage):
    _melden(A, 1), _melden(B, 2)
    assert not um.freigeben("chefin@firma.at")[0] and um.gesperrt()


def _client():
    from fastapi.testclient import TestClient

    from webui import app as wa, deps
    wa.app.dependency_overrides[deps._require_admin] = lambda: "chefin@firma.at"
    return TestClient(wa.app, base_url=BASE), wa.app


def test_manifest_wird_zurueckgehalten_und_danach_neu_ausgeliefert(anlage):
    _melden(A, 1)
    c, app = _client()
    try:
        for pfad in ("/addin/manifest.xml", ad.KNOPF_LOKAL_PFAD):
            r = c.get(pfad)
            assert r.status_code == 404 and "erst nach dem Verfassen-Add-in" in r.text
        assert "/g2/" in c.get("/addin/verfassen/manifest.xml").text              # Schritt 1 geht immer
        assert [a["art"] for a in ad.zentral_bereitstellung(BASE)] == ["verfassen", "senden"]
        assert ad.addin_namen()["knopf"].startswith("EXO Signature Gateway – ")      # so heißt es dort noch
        r = c.post("/api/setup/addin/knopf-freigeben")
        assert r.status_code == 200, r.text
        assert anlage["GATEWAY_AUDIT_LOG"][-1]["action"] == "addin_knopf_freigegeben"
        assert "chefin@firma.at" in anlage["GATEWAY_AUDIT_LOG"][-1]["detail"]
        assert c.get("/addin/manifest.xml").status_code == 200
        assert c.post("/api/setup/addin/knopf-freigeben").status_code == 409
    finally:
        app.dependency_overrides.clear()


# ── Inhalt der neuen Manifeste ──

@pytest.fixture(params=[True, False], ids=["mit Abwesenheit", "ohne Abwesenheit"])
def abwesenheit_an(request, anlage, monkeypatch):
    import abwesenheit
    monkeypatch.setattr(abwesenheit, "funktion_aktiv", lambda: request.param)
    return request.param


def _werte(xml: str) -> dict:
    ET.fromstring(xml)
    s = dict(re.findall(r'<bt:String id="([^"]+)"\s+DefaultValue="([^"]*)"', xml))
    return {k: v.replace("&amp;", "&") for k, v in
            {**s, "name": re.search(r'<DisplayName DefaultValue="([^"]*)"', xml).group(1),
             "beschreibung": re.search(r'<Description DefaultValue="([^"]*)"', xml).group(1),
             "anbieter": re.search(r"<ProviderName>([^<]*)", xml).group(1)}.items()}


def test_knopf_addin(abwesenheit_an):
    anlage_frei = ad.knopf_manifest_xml(BASE), ad.knopf_manifest_xml(BASE, lokal=True)
    name = "Meine Abwesenheit & Signatur" if abwesenheit_an else "Meine Signatur"
    info = "Eigene Abwesenheit eintragen und Signatur wählen" if abwesenheit_an else "Eigene Signatur wählen"
    symbol = "abwesenheit" if abwesenheit_an else "umschlag"
    # Der Katalog kennt noch die alte Fassung: Als Soll gilt bis zur Freigabe das heutige Manifest.
    assert "Meine" not in anlage_frei[0]
    assert um.freigeben("x")[0]
    for xml in (ad.knopf_manifest_xml(BASE), ad.knopf_manifest_xml(BASE, lokal=True)):
        w = _werte(xml)
        assert (w["name"], w["btnLabel"], w["btnTitle"], w["selfBtnTitle"]) == (name,) * 4
        assert (w["beschreibung"], w["btnDesc"], w["selfBtnDesc"]) == (info,) * 3
        assert w["groupLabel"] == ("Abwesenheit & Signatur" if abwesenheit_an else "Signatur")
        assert w["anbieter"] == "EXO Signature Gateway"
        assert set(re.findall(r'id="taskpaneUrl"\s+DefaultValue="([^"]+)"', xml)) == {BASE + "/self"}
        assert f'<SourceLocation DefaultValue="{BASE}{ad.KNOPF_FORM_PFAD}"/>' in xml       # aud bleibt
        assert f"/addin/symbol/{symbol}/32.png" in xml and set(re.findall(r"/addin/symbol/(\w+)/", xml)) == {symbol}


def test_verfassen_und_smime_addin(abwesenheit_an):
    w = _werte(av.verfassen_manifest_xml(BASE))
    assert (w["name"], w["verfKnopf"], w["verfRubrik"]) == ("Signatur einfügen", "Signatur einfügen", "E-Mail-Signatur")
    assert w["beschreibung"] == "Fügt beim Schreiben die Standardsignatur ein, und falls sie nicht passt, kannst du eine andere wählen"
    assert w["verfInfo"] == "Andere Signatur wählen oder erneut einfügen"
    w = _werte(addin_senden.senden_manifest_xml(BASE))
    assert (w["name"], w["gruppeLabel"]) == ("S/MIME-Optionen", "Verschlüsseln & Signieren")
    assert w["beschreibung"] == "Mails verschlüsseln und signieren, mit Hinweisen zu Zertifikaten und Prüfung beim Senden"
    assert "S/MIME-Optionen (Test)" in addin_senden.senden_testkopie_xml(BASE)


def test_teams_app(abwesenheit_an):
    import io
    import zipfile
    paket, m = ad.teams_app_paket(BASE)
    name = "Meine Abwesenheit & Signatur" if abwesenheit_an else "Meine Signatur"
    assert m["name"]["short"] == m["staticTabs"][0]["name"] == name and len(name) <= 30
    z = zipfile.ZipFile(io.BytesIO(paket))
    symbol = "abwesenheit" if abwesenheit_an else "umschlag"
    assert z.read("color.png") == ad.befehl_png(symbol, 192)
    umriss = z.read("outline.png")
    assert (umriss == (ad.BEFEHL_DIR / "abwesenheit-umriss-32.png").read_bytes()) == abwesenheit_an
    # Die Notfall-App behält ihr Zeichen.
    n = zipfile.ZipFile(io.BytesIO(ad.notfall_teams_paket(BASE)[0]))
    assert n.read("color.png") == ad.befehl_png("umschlag", 192)


def test_umriss_ist_weiss_auf_transparent():
    """Das verlangt das Schema der Teams-App für outline.png."""
    from test_favicon import _png_pixel
    b, h, bpp, zeilen = _png_pixel((ad.BEFEHL_DIR / "abwesenheit-umriss-32.png").read_bytes())
    assert (b, h, bpp) == (32, 32, 4)
    px = [z[i:i + 4] for z in zeilen for i in range(0, len(z), 4)]
    # Genau zwei Werte: Zwischentöne an den Kanten sind weder reines Weiß noch ganz durchsichtig.
    assert {tuple(p) for p in px} == {(0, 0, 0, 0), (255, 255, 255, 255)}
    assert 0.1 < sum(p[3] > 0 for p in px) / 1024 < 0.6


def test_neue_fassung_nennt_ihren_grund(anlage):
    anlage["_ADDIN_SENDEN_STAND"] = {"hash": "alt", "version": "1.15.147", "texte": {"name": "EXO Signature Gateway",
                                                                                  "abwesenheit": False}}
    addin_senden.senden_manifest_xml(BASE)
    assert "neue Namen, Symbole und Aufteilung der Add-ins" in anlage["_ADDIN_SENDEN_STAND"]["grund"]


def test_aufgabenbereich_nimmt_token_beider_addins(anlage, monkeypatch):
    assert av._aud_aufgabenbereich() == (ad.KNOPF_FORM_PFAD, av.LAUFZEIT_HTML)
    monkeypatch.setattr(um, "MANIFEST_GENERATION", 1)
    assert av._aud_aufgabenbereich() == (ad.KNOPF_FORM_PFAD,)


def test_abnahme_meldet_nur_wenn_nichts_ankommt(anlage, monkeypatch):
    import abnahme
    _melden(A, 1)
    assert abnahme._addin_umstieg()["zustand"] == abnahme.OK                      # Schritt 1 hat seine eigene Aufgabe
    _katalog_neu(anlage)
    monkeypatch.setattr(verteilung, "_jetzt", lambda: T0 + timedelta(hours=71))
    assert abnahme._addin_umstieg()["zustand"] == abnahme.OK
    monkeypatch.setattr(verteilung, "_jetzt", lambda: T0 + timedelta(hours=72))
    assert abnahme._addin_umstieg()["zustand"] == abnahme.OFFEN
    _melden(B, 2)
    p = abnahme._addin_umstieg()
    assert p["zustand"] == abnahme.OK and "1 von 2" in p["befund"]


@pytest.fixture
def aufgabenliste(anlage, monkeypatch):
    """Offene Aufgaben zu Add-ins und Teams-App, wie der Kunde sie sieht. Exchange verweigert das Nachlesen des Katalogs."""
    import aufgaben
    import gesundheit_store
    import health_check
    import teams_katalog
    alt = {"version": "1.17.18", "gesehen": "2026-01-01T00:00:00Z"}
    anlage.update({"_ADDIN_MANIFEST_STAND": {"version": "1.17.18"}, "_ADDIN_SENDEN_STAND": {"version": "1.19.0"}, "TEAMS_APP_AKTIV": True,
                   "_TEAMS_APP_STAND": {"version": "1.19.0"}, "ZENTRALE_ABWESENHEITEN": True,
                   "_ADDIN_KATALOG": {"verfassen": dict(alt), "senden": dict(alt), "knopf": dict(alt)},
                   teams_katalog.MERK: {"signatur": {"zustand": "ok", "version": "1.17.18"}}})
    monkeypatch.setattr(aufgaben, "_eingerichtet", lambda: True)
    monkeypatch.setattr(aufgaben, "AUFGABEN", tuple(a for a in aufgaben.AUFGABEN if a.kennung.startswith(("addin-", "teams-katalog-signatur"))
                                                    and a.kennung != "addin-umstieg"))
    monkeypatch.setattr(aufgaben, "_update_aufgabe", lambda: None)
    monkeypatch.setattr(gesundheit_store, "alle", lambda: {})
    monkeypatch.setattr(health_check, "_addin_soll", lambda: [
        {"art": "verfassen", "version": "1.19.0"}, {"art": "senden", "version": "1.19.0"},
        {"art": "knopf", "version": "1.19.0" if um.knopf_generation() == 2 else "1.17.18"}])
    for art in ("verfassen", "senden", "knopf"):
        verteilung.katalog_gescheitert(art, "403 Forbidden")

    def lesen():
        aufgaben.vergessen()
        return aufgaben.offene()
    yield lesen
    aufgaben.vergessen()


def _hochgeladen(*arten, wann=T0):
    for art in arten:
        verteilung.katalog_gelesen(art, "1.19.0", wann)


def test_weg_des_kunden_immer_nur_ein_schritt(anlage, aufgabenliste):
    """Update → hochladen → Teams-App → zweites Add-in: In jedem Schritt steht genau eine Aufgabe da."""
    _melden(A, 1), _melden(B, 1)
    (a,) = aufgabenliste()
    assert a["titel"] == "Neue Outlook-Add-ins hochladen" and a["banner"] and a["link"] == "/setup#addin-hochladen"
    assert "„Signatur einfügen“ und „S/MIME-Optionen“" in a["befund"] and "folgt danach" in a["befund"]
    assert "Admin Center →" not in a["befund"] + a["zu_tun"], "der Weg von Hand gehört in die Einrichtung"
    _hochgeladen("verfassen", "senden")
    (a,) = aufgabenliste()
    assert a["kennung"] == "teams-katalog-signatur"
    from teams_katalog import MERK
    anlage[MERK] = {"signatur": {"zustand": "ok", "version": "1.19.0"}}
    assert aufgabenliste() == []
    _melden(A, 2, T0 + timedelta(hours=1)), _melden(B, 2, T0 + timedelta(hours=2))
    (a,) = aufgabenliste()
    assert a["titel"] == "Neues Outlook-Add-in hochladen" and a["banner"] and "folgt" not in a["befund"]
    assert "„Meine Abwesenheit & Signatur“" in a["befund"] or "„Meine Signatur“" in a["befund"]
    _hochgeladen("knopf")
    assert aufgabenliste() == []


def test_von_hand_hochgeladen_endet_der_hinweis_mit_dem_ersten_postfach(anlage, aufgabenliste):
    _melden(A, 1), _melden(B, 1), _hochgeladen("senden")
    assert [a["kennung"] for a in aufgabenliste()] == ["addins-hochladen"]
    _melden(A, 2, T0 + timedelta(hours=1))
    assert "addins-hochladen" not in [a["kennung"] for a in aufgabenliste()], "der Hinweis zum Hochladen blieb stehen"


def test_spaetere_neue_fassung_meldet_sich_wieder(anlage, aufgabenliste, monkeypatch):
    import health_check
    _melden(A, 2), _melden(B, 2), _hochgeladen("senden", "knopf")
    assert "addins-hochladen" not in [a["kennung"] for a in aufgabenliste()]
    monkeypatch.setattr(health_check, "_addin_soll", lambda: [{"art": "verfassen", "version": "1.20.0"}])
    assert "addins-hochladen" in [a["kennung"] for a in aufgabenliste()]


def test_nicht_allen_zugewiesen_bleibt_eine_eigene_aufgabe(anlage, aufgabenliste):
    _melden(A, 1), _hochgeladen("verfassen", "senden")
    verteilung.katalog_gelesen("senden", "1.19.0", T0, zuweisung={"an": "SpecificUsers", "benutzer": 2})
    assert "addin-senden-fassung" in [a["kennung"] for a in aufgabenliste()]
    anlage["_ADDIN_KATALOG"]["verfassen"]["version"] = "1.17.18"
    assert [a["kennung"] for a in aufgabenliste()] == ["addins-hochladen", "addin-senden-fassung"]


def test_bekanntes_hochladen_bleibt_der_beginn(anlage):
    _katalog_neu(anlage)
    _melden(A, 2, T0 + timedelta(hours=30))
    assert verteilung.katalog("verfassen")["gesehen"] == verteilung._iso(T0)


def test_verteilt_zaehlt_nur_die_neue_fassung(anlage, monkeypatch):
    """Das alte Add-in arbeitet nach dem Hochladen weiter; seine Benutzung ist kein Zeichen der neuen Fassung."""
    import gesundheit_store
    gesund = {}
    monkeypatch.setattr(gesundheit_store, "alle", lambda: gesund)
    verteilung.katalog_gelesen("verfassen", "1.19.0", T0), verteilung.katalog_gelesen("senden", "1.19.0", T0)
    addins = [{"art": "verfassen", "name": "V", "fassung": "1.19.0"}, {"art": "senden", "name": "S", "fassung": "1.19.0"}]

    def zahl():
        return [z["verteilt"] for z in verteilung.uebersicht(addins, T0 + timedelta(hours=9))["zeilen"]]
    _melden(A, 1, T0 + timedelta(hours=1))
    assert zahl() == [0, 0]
    _melden(A, 2, T0 + timedelta(hours=2))
    assert zahl() == [1, 0]
    al.benutzt(A, "senden", T0 + timedelta(hours=3)), al.benutzt(B, "senden", T0 + timedelta(hours=3))
    assert zahl() == [1, 2], "ohne Angabe von Exchange gilt die Benutzung"
    gesund.update({A: {"checks": {"addin_senden": {"ist": "1.17.14"}}}, B: {"checks": {"addin_senden": {"ist": "1.19.0"}}}})
    assert zahl() == [1, 1], "Exchange meldet für A noch die alte Fassung"


@pytest.mark.parametrize("fassung, satz", [("1.19.0", "Du musst nichts tun"), ("1.17.18", "„Hochladen“ liest den Stand")])
def test_verweigerte_abfrage_nennt_nur_einen_vorhandenen_knopf(anlage, fassung, satz):
    verteilung.katalog_gelesen("verfassen", fassung, T0)
    verteilung.katalog_gescheitert("verfassen", "403 Forbidden")
    assert satz in verteilung.uebersicht([{"art": "verfassen", "name": "V", "fassung": "1.19.0"}], T0)["sperre"]
