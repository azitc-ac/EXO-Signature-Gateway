"""Gliederung der Einstellungen: Reiter, Weiterleitungen, Zahl hinter dem Schalter."""
import re
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
VORLAGEN = WURZEL / "app" / "webui" / "templates"
sys.path.insert(0, str(WURZEL / "app"))

import einstellungen_register as reg  # noqa: E402
import settings_store  # noqa: E402
from fastapi import Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

LEISTE = (VORLAGEN / "_nav_einstellungen.html").read_text("utf-8")


@pytest.fixture()
def client(monkeypatch):
    from webui import app as webapp
    from webui.deps import _check_auth, _require_admin

    def angemeldet(request: Request) -> str:
        request.state.angemeldet = True
        return "admin"
    webapp.app.dependency_overrides[_require_admin] = angemeldet
    webapp.app.dependency_overrides[_check_auth] = angemeldet
    monkeypatch.setitem(settings_store._data, "SETUP_COMPLETE", True)
    yield TestClient(webapp.app, follow_redirects=False)
    webapp.app.dependency_overrides.pop(_require_admin, None)
    webapp.app.dependency_overrides.pop(_check_auth, None)


def _teile(vorlage):
    t = (VORLAGEN / vorlage).read_text("utf-8")
    return t + "".join(_teile(n) for n in re.findall(r'include "(_[\w]+\.html)"(?! ignore)', t) 
                       if not n.startswith("_nav") and n != vorlage)


def test_sieben_reiter_und_exchange_lokal_nur_mit_hybrid(client, monkeypatch):
    monkeypatch.setitem(settings_store._data, "HYBRID_POSTFAECHER", False)
    html = client.get("/settings/betrieb").text
    namen = re.findall(r'<li( [^>]*)?><a href="[^"]*" class="nav-sub-tab[^"]*">([^<]*)</a>', html)
    assert [n for a, n in namen if "hidden" not in a] == [
        "Allgemein", "Signatur", "S/MIME", "Mailfluss", "Lizenz &amp; Konto", "Betrieb", "Einrichtung"]
    monkeypatch.setitem(settings_store._data, "HYBRID_POSTFAECHER", True)
    html = client.get("/settings/betrieb").text
    assert re.search(r'<li id="reiter-exchange-lokal"><a href="/settings/exchange-lokal"', html)


@pytest.mark.parametrize("alt,neu", [("/advanced", "/settings/betrieb"), ("/backup", "/settings/betrieb"),
                                     ("/settings/update", "/settings/betrieb"), ("/settings/dmarc", "/log/dmarc")])
def test_fruehere_adressen_leiten_weiter(client, alt, neu):
    r = client.get(alt)
    # Ohne `#` im Ziel hängt der Browser den Anker der alten Adresse an.
    assert r.status_code in (307, 308) and r.headers["location"] == neu
    assert client.get(neu).status_code == 200


def _ziele():
    block = LEISTE[LEISTE.index("const ZIELE = {"):LEISTE.index("function ziel()")]
    return {seite: re.findall(r"'([^']+)'", ids) for seite, ids in re.findall(r"'(/[^']*)': \[(.*?)\]", block, re.S)}


SEITE = {"/settings": "settings.html", "/settings/signature": "settings_signature.html", "/settings/smime": "settings_smime.html",
         "/settings/routing": "settings_routing.html", "/settings/exchange-lokal": "exchange_lokal.html", "/setup": "setup.html",
         "/relay": "relay.html", "/log/warteschlange": "warteschlange.html", "/log/dmarc": "dmarc.html"}


def test_jeder_weitergeleitete_anker_hat_ein_ziel():
    ziele = _ziele()
    assert set(ziele) == set(SEITE)
    fehlt = []
    for seite, ids in ziele.items():
        text = _teile(SEITE[seite])
        fehlt += [f"{seite}#{i}" for i in ids if f'id="{i}"' not in text and i not in ("domain-routing", "maintenance-queue")]
    assert not fehlt, fehlt


def test_verborgenes_abweichendes_wird_gezaehlt(monkeypatch):
    grund = dict(settings_store.DEFAULTS)
    for seite in reg.ERWEITERT:
        assert reg.abweichend(seite, grund) == {}, seite
    assert reg.abweichend("allgemein", {**grund, "NOTIFY_STARTUP": True}) == {}          # ab Werk an
    assert reg.abweichend("allgemein", {**grund, "NOTIFY_STARTUP": False}) == {"notify-startup": True}
    # Drei Einstellungen, ein Kästchen: zählt einmal.
    assert reg.abweichend("allgemein", {**grund, "NOTIFY_SMIME_EXPIRY": False, "NOTIFY_CERT_RENEWAL": False}) == {"notify-smime": True}
    assert reg.abweichend("allgemein", {**grund, "NOTIFICATION_MAILBOX": "gateway@firma.at"}) == {}, "notwendige Angabe, kein Standard"
    assert reg.abweichend("lizenz", {**grund, "HUB_BASE_URL": reg.HUB_STANDARD}) == {}, "verbunden ist keine Abweichung"
    verbinden = (Path(__file__).resolve().parent.parent / "app/webui/templates/settings_connect.html").read_text(encoding="utf-8")
    assert f"const HUB_DEFAULT_BASE='{reg.HUB_STANDARD}'" in verbinden
    werte = {**grund, "SMTP_ARBEITER": 64, "GRAPH_SMTP_FALLBACK": True}
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "smtp")
    assert reg.abweichend("mailfluss", werte) == {"smtp-arbeiter": 32}       # der Graph-Haken ist in diesem Rückweg nicht zu sehen
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "graph")
    assert len(reg.abweichend("mailfluss", werte)) == 2


@pytest.mark.parametrize("weg,da,fehlt", [
    ("smtp", ["exo-port", "gruppen-graph", "weitere-wege"], ["mixed-fork-select", "graph-plus-eingang", "smtp-submit-host"]),
    ("graph", ["mixed-fork-select", "graph-smtp-fallback"], ["exo-port", "gruppen-graph", "graph-plus-eingang", "smtp-submit-host"]),
    ("graph_plus", ["mixed-fork-select", "graph-plus-eingang", "smtp-submit-host"], ["exo-port", "gruppen-graph"]),
])
def test_zustellwege_zeigen_nur_was_wirkt(client, monkeypatch, weg, da, fehlt):
    monkeypatch.setitem(settings_store._data, "REINJECT_MODE", weg)
    html = client.get("/settings/routing").text
    assert [i for i in da if f'id="{i}"' not in html] == []
    assert [i for i in fehlt if f'id="{i}"' in html] == []


def test_digicert_nur_mit_schluessel_oder_erweitert(client, monkeypatch):
    kopf = lambda: re.search(r'<div class="settings-card" id="digicert"[^>]*>', client.get("/settings/smime").text).group(0)
    monkeypatch.setitem(settings_store._data, "DIGICERT_API_KEY", "")
    assert "data-adv=" in kopf()
    monkeypatch.setitem(settings_store._data, "DIGICERT_API_KEY", "test")
    assert "data-adv=" not in kopf() and "display:none" not in kopf()


def test_guthaben_ohne_anbindung_verborgen(client, monkeypatch):
    import hub_client
    monkeypatch.setattr(hub_client, "is_registered", lambda: False)
    assert re.search(r'id="guthaben"[^>]* hidden>', client.get("/settings/connect").text)
    monkeypatch.setattr(hub_client, "is_registered", lambda: True)
    assert not re.search(r'id="guthaben"[^>]* hidden>', client.get("/settings/connect").text)


def test_dmarc_ohne_postfach_nur_die_erste_karte(client, monkeypatch):
    monkeypatch.setitem(settings_store._data, "DMARC_POSTFACH", "")
    html = client.get("/log/dmarc").text
    assert '<div id="dmarc-auswertung" hidden>' in html and re.search(r'id="dmarc-abruf-btn"[^>]* disabled>', html)
    monkeypatch.setitem(settings_store._data, "DMARC_POSTFACH", "dmarc@firma.at")
    html = client.get("/log/dmarc").text
    assert '<div id="dmarc-auswertung">' in html and not re.search(r'id="dmarc-abruf-btn"[^>]* disabled>', html)


@pytest.mark.parametrize("pfad,reiter", [("/mails", "Mails"), ("/log/warteschlange", "Warteschlange"),
                                         ("/log", "Technisches Protokoll"), ("/log/dmarc", "DMARC")])
def test_protokollseiten_markieren_menue_und_reiter(client, pfad, reiter):
    html = client.get(pfad).text
    assert re.search(r'<a href="/mails" class="active">Protokolle</a>', html)
    assert re.findall(r'class="nav-sub-tab active">([^<]+?) ?<', html) == [reiter]


def test_karten_stehen_auf_genau_einer_seite(client, monkeypatch):
    monkeypatch.setitem(settings_store._data, "REINJECT_MODE", "smtp")
    seiten = {p: client.get(p).text for p in ("/settings", "/settings/signature", "/settings/smime", "/settings/routing",
                                              "/settings/connect", "/settings/betrieb", "/relay")}
    for id_, seite in (("lexware-fix", "/settings/signature"), ("zertifikatskatalog", "/settings/smime"), ("digicert", "/settings/smime"),
                       ("acme-versand", "/settings/smime"), ("sende-identitaeten-graph", "/relay"), ("gateway-name-karte", "/settings")):
        assert [p for p, t in seiten.items() if f'id="{id_}"' in t] == [seite], id_
    assert '{% if e.auth_cert_exists %}{% include "_karte_zertifikat_export.html" %}' in (VORLAGEN / "setup.html").read_text("utf-8")


# ── Tägliche Update-Prüfung ──────────────────────────────────────────────────

@pytest.mark.parametrize("an", [True, False])
def test_update_pruefung_im_scheduler_folgt_dem_schalter(monkeypatch, tmp_path, an):
    """Aus heißt: keine Verbindung nach außen — gemessen an der untersten Stelle, dem Aufbau der Verbindung."""
    import socket
    import threading

    import config
    import scheduler
    verbindungen = []

    def verbinden(*a, **k):
        verbindungen.append(a)
        raise OSError("kein Netz")                    # ein Fehlschlag stört den Lauf nicht
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(socket, "getaddrinfo", verbinden)
    monkeypatch.setitem(settings_store._data, "UPDATE_PRUEFUNG", an)
    scheduler._job("_update_pruefung", scheduler._update_pruefung)
    for t in threading.enumerate():
        if t.name == "update-pruefung":
            t.join(20)
    assert bool(verbindungen) is an
    assert "update_pruefung" not in scheduler._abgebrochen


def test_update_pruefung_ist_ab_werk_an_und_bedienbar(client, monkeypatch):
    assert settings_store.DEFAULTS["UPDATE_PRUEFUNG"] is True
    for wert in (True, False):
        monkeypatch.setitem(settings_store._data, "UPDATE_PRUEFUNG", wert)
        haken = re.search(r'<input type="checkbox" id="upd-pruefung"[^>]*>', client.get("/settings/betrieb").text).group(0)
        assert ("checked" in haken.split("onchange")[0]) is wert
