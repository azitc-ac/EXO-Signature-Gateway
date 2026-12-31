"""Änderungsprotokoll: Jeder schreibende Endpunkt steht darin oder nennt einen Grund, Geheimes nie, und ein Fehler
des Protokolls hält keine Änderung auf."""
import asyncio
import inspect
import json
import re
import sqlite3
import threading
from pathlib import Path

import pytest

import aenderungen_routen as ar
import aenderungsprotokoll as ap
import settings_store

ADMIN = "max@example.com"
PROBE = "GeheimesProbewort4711"


@pytest.fixture
def protokoll(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "_datei", None)
    monkeypatch.setattr(ap, "_offen_fuer", "")
    monkeypatch.setattr(ap, "_luecke", {"anzahl": 0, "seit": ""})
    monkeypatch.setattr(ap, "_buendel", {})
    ap._jetzt.set(None)
    ap.einrichten(tmp_path / "aenderungen.db")
    yield lambda **k: ap.lesen(**k)["zeilen"]
    ap._jetzt.set(None)


@pytest.fixture
def speicher(protokoll, tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    monkeypatch.setattr(settings_store._protokoll_stand, "_stand", None)
    settings_store.init()
    return protokoll


# ── Vollständigkeit ──────────────────────────────────────────────────────────

def _schreibende_routen() -> dict[str, object]:
    import importlib
    import pkgutil

    import webui.routen
    from webui.app import app
    aus = {}

    def geh(routen):
        for r in routen:
            if getattr(r, "methods", None):
                for m in r.methods - {"GET", "HEAD", "OPTIONS"}:
                    aus[f"{m} {r.path}"] = r
            elif hasattr(r, "routes"):
                geh(r.routes)
    geh(app.routes)
    for m in pkgutil.iter_modules(webui.routen.__path__):
        router = getattr(importlib.import_module(f"webui.routen.{m.name}"), "router", None)
        geh(router.routes if router else [])
    return aus


def _schreibende() -> dict[str, object]:
    return {k: r.endpoint for k, r in _schreibende_routen().items()}


def test_jeder_schreibende_endpunkt_steht_im_protokoll_oder_nennt_einen_grund():
    routen = _schreibende()
    assert len(routen) > 240, "Suche findet die Routen nicht mehr"
    assert sorted(set(routen) - set(ar.ROUTEN)) == [], "neue Route: in aenderungen_routen.ROUTEN eintragen"
    assert sorted(set(ar.ROUTEN) - set(routen)) == [], "Eintrag ohne Route"
    for k, e in ar.ROUTEN.items():
        assert isinstance(e, ar.R) and e.satz or isinstance(e, str) and len(e) > 10, k


def test_felder_fuer_das_ziel_gibt_es_und_keines_traegt_ein_geheimnis():
    routen = _schreibende()
    for k, e in ar.ROUTEN.items():
        if not isinstance(e, ar.R):
            continue
        teile, quelle = set(re.findall(r"{(\w+)}", k)), inspect.getsource(routen[k])
        for f in e.felder:
            assert f in teile or re.search(rf"[\"']{f}[\"']", quelle), f"{k}: Feld {f} kommt in der Route nicht vor"
            # `schluessel` ist hier der Name eines Nachrichtentexts.
            assert not ap._GEHEIM.search(f), f"{k}: {f}"


def test_einstellungsrouten_erreichen_den_speicher():
    """„Einstellungen“ heißt: Der Speicher meldet jeden Wert. Dann muss die Route ihn auch benutzen."""
    ueber = {"sso_mod.aendern", "banner_campaigns.", "domain_routing.", "massenaktion.", "_mailboxes_save",
             "settings_store.", "_ss.", "direktversand.", "to_thread(", "ausscheiden."}
    routen = _schreibende()
    for k, e in ar.ROUTEN.items():
        if e == ar.EINSTELLUNGEN:
            q = inspect.getsource(routen[k])
            assert any(u in q for u in ueber) or "mailboxes/save" in k, k


@pytest.mark.parametrize("methode, pfad, satz", [
    ("DELETE", "/api/portal/admin/auftrag/abc", "Gescheiterte Benachrichtigung zur Kenntnis genommen"),
    ("DELETE", "/api/portal/admin/abc", "Portal-Nachricht widerrufen"),
    ("POST", "/api/smime/sammel/start", "Sammelbestellung gestartet"),
])
def test_feste_adressen_gehen_vor_platzhaltern(methode, pfad, satz):
    assert ar.TABELLE.eintrag(methode, pfad)[0].satz == satz


# ── Einstellungen: alt und neu ───────────────────────────────────────────────

def test_einstellung_steht_mit_altem_und_neuem_wert(speicher):
    settings_store.update({"LOG_LEVEL": "DEBUG", "SENT_ITEMS_UPDATE": True})
    settings_store.update({"LOG_LEVEL": "DEBUG"})                       # unverändert: keine Zeile
    z = {e["was"]: e for e in speicher()}
    assert set(z) == {"LOG_LEVEL", "SENT_ITEMS_UPDATE"}
    assert (z["LOG_LEVEL"]["alt"], z["LOG_LEVEL"]["neu"], z["LOG_LEVEL"]["wer"]) == ("INFO", "DEBUG", "System")
    assert (z["SENT_ITEMS_UPDATE"]["alt"], z["SENT_ITEMS_UPDATE"]["neu"]) == ("aus", "an")


def test_an_ort_und_stelle_geaenderter_wert_faellt_auf(speicher):
    """`get()` gibt den lebenden Wert heraus. Verglichen wird deshalb mit der Kopie des letzten Stands."""
    settings_store.update({"USER_WEBSITES": {"a@example.com": "https://eins.example"}})
    w = settings_store.get("USER_WEBSITES")
    w["a@example.com"] = "https://zwei.example"
    settings_store.update({"USER_WEBSITES": w})
    e = speicher()[0]
    assert (e["ziel"], e["alt"], e["neu"]) == ("a@example.com", "https://eins.example", "https://zwei.example")


def test_ein_postfach_ist_eine_zeile_nicht_die_ganze_liste(speicher):
    alle = {f"p{i}@example.com": {"sig": True, "smime": False} for i in range(1000)}
    settings_store.aendern("MAILBOX_CONFIG", lambda _: alle)
    vorher = len(ap.lesen(anzahl=5000)["zeilen"])
    assert vorher == 1000
    settings_store.aendern("MAILBOX_CONFIG", lambda c: c["p7@example.com"].update(smime=True))
    e, = ap.lesen(anzahl=5000)["zeilen"][:len(ap.lesen(anzahl=5000)["zeilen"]) - vorher]
    assert (e["ziel"], e["feld"], e["alt"], e["neu"]) == ("p7@example.com", "smime", "aus", "an")


def test_laufzeitzustand_steht_nicht_drin(speicher):
    settings_store.force_update({"_DAILY_LAST_RUN": "2026-12-23", "GATEWAY_AUDIT_LOG": [{"ts": "x"}]})
    assert speicher() == []


# ── Geheimes ─────────────────────────────────────────────────────────────────

def _alles(tmp_path) -> str:
    con = sqlite3.connect(tmp_path / "aenderungen.db")
    try:
        return "\n".join(str(r) for r in con.execute("SELECT * FROM aenderung"))
    finally:
        con.close()


def test_kein_geheimnis_im_protokoll(speicher, tmp_path):
    """Jede als geheim geführte Einstellung bekommt einen Probewert, in der Form ihrer Vorgabe."""
    for runde in ("A", "B"):
        werte = {}
        for k in settings_store.SECRET_KEYS & set(settings_store.DEFAULTS):
            v = settings_store.DEFAULTS[k]
            werte[k] = ([{"client_id": "x", "secret": PROBE + runde}] if isinstance(v, list)
                        else {"ziel": PROBE + runde} if isinstance(v, dict) else PROBE + runde)
        settings_store.uebernehmen(werte)
    z = ap.lesen(anzahl=5000)["zeilen"]
    assert len({e["was"] for e in z}) > 20 and all(e["geheim"] for e in z)
    assert {e["art"] for e in z} == {"gesetzt", "geändert"}
    assert PROBE not in _alles(tmp_path)


@pytest.mark.parametrize("alt, neu", [
    ({}, {"a": {"name": "x", "passwort": PROBE}}),
    ({"a": {"tief": {"tiefer": {"noch": {"api_key": "1"}}}}}, {"a": {"tief": {"tiefer": {"noch": {"api_key": PROBE}}}}}),
    ([{"id": "1", "login_pw": "alt"}], [{"id": "1", "login_pw": PROBE}]),
    ([1, {"token": "x"}], [1, {"token": PROBE}]),
    ("http://proxy.example", f"http://nutzer:{PROBE}@proxy.example:3128"),
    ({"a": {"password_hash": PROBE}}, {}),
])
def test_geheimes_in_verschachtelten_werten(protokoll, tmp_path, alt, neu):
    ap.werte("Test", "X", alt, neu)
    assert protokoll() and PROBE not in _alles(tmp_path)


# ── Anfragen: wer, was, Ergebnis ─────────────────────────────────────────────

@pytest.fixture
def web(speicher, monkeypatch):
    from starlette.testclient import TestClient

    import sso
    from webui.app import app
    c = TestClient(app, raise_server_exceptions=False, headers={"origin": "http://testserver"})
    settings_store.aendern("ADMIN_USERS", lambda _: [{"upn": ADMIN, "role": sso.ROLE_ADMIN}])
    c.cookies.set(sso.SESSION_COOKIE, sso.create_session_cookie(ADMIN, role=sso.ROLE_ADMIN))
    con = ap._verbinden()
    with con:
        con.execute("DELETE FROM aenderung")                  # Vorbereitung zählt nicht
    con.close()
    return c, speicher


def test_gespeicherte_einstellung_nennt_konto_und_adresse(web):
    c, zeilen = web
    assert c.post("/settings", json={"LOG_LEVEL": "WARNING"}).status_code == 200
    e, = [z for z in zeilen() if z["was"] == "LOG_LEVEL"]
    assert (e["wer"], e["rolle"], e["ip"], e["neu"]) == (ADMIN, "admin", "testclient", "WARNING")


@pytest.mark.parametrize("weg", ["kopf", "basic"])
def test_konto_auch_ohne_keks(web, monkeypatch, weg):
    """Add-in (Kopf) und Notzugang (HTTP-Basic) kennt nur die Anmeldeprüfung der Route."""
    import sso
    from webui import deps
    c, zeilen = web
    keks = c.cookies.get(sso.SESSION_COOKIE)
    c.cookies.clear()
    monkeypatch.setattr(deps, "_check_password", lambda p: p == "richtig")
    monkeypatch.setattr(deps, "_vorgabe_kennwort_sperre", lambda r, u: None)
    extra = {"headers": {"X-Addin-Session": keks}} if weg == "kopf" else {"auth": ("egal", "richtig")}
    assert c.post("/settings", json={"LOG_LEVEL": "ERROR"}, **extra).status_code == 200
    e, = [z for z in zeilen() if z["was"] == "LOG_LEVEL"]
    assert e["wer"] == (ADMIN if weg == "kopf" else deps.LOKALER_ADMIN)


def test_aktion_mit_ergebnis_ziel_und_unveraenderter_antwort(web, monkeypatch):
    import relay_hosts
    c, zeilen = web
    monkeypatch.setattr(relay_hosts, "entfernen", lambda ip: ip == "10.99.0.7")
    assert c.post("/api/relay/geraet/loeschen", json={"ip": "10.99.0.7"}).json() == {"ok": True}
    assert c.post("/api/relay/geraet/loeschen", json={"ip": "10.99.0.8"}).json() == {"ok": False}
    neu, alt = zeilen()[:2]
    assert (alt["was"], alt["ziel"], alt["wer"]) == ("Gerät gelöscht", "10.99.0.7", ADMIN)
    assert neu["was"] == "Gerät gelöscht – nicht gelungen"


def test_abgewiesenes_steht_nicht_als_aenderung_da(web):
    c, zeilen = web
    assert c.post("/api/relay/geraet", json={}).status_code == 400
    c.cookies.clear()
    assert c.post("/api/relay/geraet/loeschen", json={"ip": "10.99.0.7"}).status_code == 401
    assert zeilen() == []


def test_abgewiesene_anmeldungen_zaehlen_in_einer_zeile(web, monkeypatch):
    from webui import deps
    c, zeilen = web
    c.cookies.clear()
    monkeypatch.setattr(deps, "_check_password", lambda p: False)
    for _ in range(3):
        c.post("/auth/local", json={"password": PROBE})
    e, = zeilen()
    assert "abgewiesen" in e["was"] and e["anzahl"] >= 1 and e["ip"] and PROBE not in str(e)


# ── Ohne Anmeldung erreichbar ────────────────────────────────────────────────

_WACHEN = {"_check_auth", "_require_self", "_entra_postfach"}
# Ohne zentrale Wache, aber mit eigener Prüfung, die abweist (4xx): test_ohne_konto_entsteht_keine_zeile
_EIGENE_PRUEFUNG = {"POST /api/smime/renew/{token}", "POST /api/addin/senden/optionen"}


def test_zeile_aus_der_middleware_nur_hinter_einer_anmeldung():
    """Die Middleware sieht nur den Statuscode. Eine Route, die Fremden mit 200 antwortet (ungültiger Link, Abmelden
    ohne Sitzung), ließe jeden Zeilen ins Protokoll schreiben."""
    def wachen(d):
        for u in d.dependencies:
            yield getattr(u.call, "__name__", "")
            yield from wachen(u)
    routen = _schreibende_routen()
    ohne = {k for k, e in ar.ROUTEN.items()
            if (isinstance(e, ar.R) or e == ar.EINSTELLUNGEN) and not _WACHEN & set(wachen(routen[k].dependant))}
    assert ohne == _EIGENE_PRUEFUNG


@pytest.mark.parametrize("pfad", ["/einwilligung/x", "/erneuerung/abwahl/x", "/auth/logout", "/notfall/abmelden",
                                  "/api/smime/renew/x", "/api/addin/senden/optionen"])
def test_ohne_konto_entsteht_keine_zeile(web, monkeypatch, pfad):
    import notbetrieb
    import sso
    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    c, zeilen = web
    c.cookies.clear()
    datei = {"p12_file": ("a.p12", b"x")}
    for keks in ("", "erfunden.und.falsch"):
        kopf = {"X-Addin-Session": keks, "cookie": f"{sso.SESSION_COOKIE}={keks}; nb_sitzung={keks}"} if keks else {}
        assert c.post(pfad, json={"antwort": PROBE}, headers=kopf).status_code < 500
        assert c.post(pfad, data={"antwort": PROBE}, files=datei, headers=kopf).status_code < 500
        if pfad == "/auth/logout":
            assert c.get(pfad, headers=kopf, follow_redirects=False).status_code == 302
    assert zeilen() == []


@pytest.mark.parametrize("antwort, erwartet", [("ja", "zugestimmt"), ("nein", "abgelehnt"), (PROBE, "abgelehnt")])
def test_antwort_ueber_den_link_nennt_postfach_und_ausgang(web, monkeypatch, tmp_path, antwort, erwartet):
    import einwilligung
    import notification
    monkeypatch.setattr(einwilligung, "_pfad", lambda: tmp_path / "einwilligung.json")
    monkeypatch.setattr(notification, "send_einwilligung_abgelehnt", lambda *a: True)
    c, zeilen = web
    c.cookies.clear()
    link = "/einwilligung/" + einwilligung.anfrage_erstellen("eva@firma.at", "castle_acme")
    for _ in range(2):                                        # der Link gilt einmal
        assert c.post(link, data={"antwort": antwort}).status_code == 200
    (e,) = zeilen()
    assert (e["was"], e["ziel"]) == (f"Einwilligung über den Link: {erwartet}", "eva@firma.at")
    assert e["wer"] == "eva@firma.at (über den Einwilligungslink)"
    assert e["ip"] and PROBE not in str(e)


def test_folgen_der_zustimmung_tragen_denselben_namen(web, monkeypatch, tmp_path):
    """Die Bestellung startet in einer eigenen Aufgabe und ergänzt den Bezugsweg: auch das hat der Inhaber ausgelöst."""
    import time

    import acme_state
    import einwilligung
    import mailbox_match
    monkeypatch.setattr(einwilligung, "_pfad", lambda: tmp_path / "einwilligung.json")
    monkeypatch.setattr(mailbox_match, "match_sender", lambda *a: {"smime": True})

    async def keine_bestellung(*_a, **_k):
        return None
    monkeypatch.setattr(acme_state, "initiate_acme_order", keine_bestellung)       # der echte Weg fragt bei CASTLE an
    c, zeilen = web
    c.cookies.clear()
    c.post("/einwilligung/" + einwilligung.anfrage_erstellen("eva@firma.at", "castle_acme"), data={"antwort": "ja"})
    for _ in range(50):
        if any(z["was"] == "CA_USER_CONFIG" for z in zeilen()):
            break
        time.sleep(0.05)
    (e,) = [z for z in zeilen() if z["was"] == "CA_USER_CONFIG"]
    assert (e["wer"], e["ziel"]) == ("eva@firma.at (über den Einwilligungslink)", "eva@firma.at")
    assert {z["wer"] for z in zeilen()} == {"eva@firma.at (über den Einwilligungslink)"}


def test_jedes_feld_des_bezugswegs_hat_einen_namen():
    from webui.routen import smime
    felder = set(smime._neuer_eintrag({}, {}))
    assert {"auto_renew", "notify_user", "staging"} <= felder
    ohne = {f for f in felder if not ar.FELDER.get(f) or ar.FELDER[f] == f}
    assert not ohne, f"in aenderungen_routen.FELDER benennen: {ohne}"
    # Wer an anderer Stelle ein Feld in den Eintrag schreibt, braucht es auch dort.
    quellen = "".join((p.read_text(encoding="utf-8") for p in (Path(smime.__file__).parents[2]).rglob("*.py")))
    geschrieben = set(re.findall(r'eintrag(?:_cfg)?(?:\[|\.setdefault\()"(\w+)"', quellen)) & {"backend", "auto_renew", "notify_user", "staging", "portal_url"}
    assert geschrieben <= set(ar.FELDER)


@pytest.fixture
def bezugswege(web, monkeypatch, tmp_path):
    import einwilligung
    from webui.routen import smime
    monkeypatch.setattr(einwilligung, "_pfad", lambda: tmp_path / "einwilligung.json")

    async def nichts(email):
        return ""
    monkeypatch.setattr(smime, "_gleich_erneuern", nichts)
    settings_store.aendern("CA_USER_CONFIG", lambda _: {"eva@firma.at": {"backend": "castle_acme_staging", "auto_renew": False}})
    c, zeilen = web
    vorher = len(zeilen())
    return c, lambda: zeilen()[:len(zeilen()) - vorher]


def test_bezugsweg_mit_altem_und_neuem_namen(bezugswege):
    c, zeilen = bezugswege
    assert c.post("/api/smime/ca-config/eva@firma.at", json={"backend": "castle_acme", "auto_renew": False}).status_code == 200
    (e,) = [z for z in zeilen() if z["feld"] == "backend" or "Bezugsweg" in z["was"]]       # genau eine, nicht dazu die mit der Kennung
    assert (e["was"], e["ziel"], e["feld"], e["alt"], e["neu"], e["wer"]) == ("CA_USER_CONFIG", "eva@firma.at", "backend", "CASTLE (Test)", "CASTLE", ADMIN)
    # Nur der Haken geändert: Das ist kein neuer Bezugsweg, der Einstellungsspeicher meldet das Feld.
    n = len(zeilen())
    c.post("/api/smime/ca-config/eva@firma.at", json={"backend": "castle_acme", "auto_renew": True})
    (e,) = zeilen()[:len(zeilen()) - n]
    assert (e["was"], e["feld"], e["alt"], e["neu"]) == ("CA_USER_CONFIG", "auto_renew", "aus", "an")


def test_name_eines_bezugswegs(monkeypatch):
    import ca_backends

    class Hub:
        def get_name(self): return "hub:certum_test"
        def get_kurzname(self): return "Certum Test"
    monkeypatch.setattr(ca_backends.registry, "get_backend", lambda n, _echt=ca_backends.get_backend: Hub() if n == "hub:certum_test" else _echt(n))
    assert ca_backends.weg_name("hub:certum_test") == "Certum Test über den Hub"
    assert ca_backends.weg_name("gibt_es_nicht") == "gibt_es_nicht", "nie einen anderen Weg nennen"
    assert ca_backends.weg_name("assisted_manual") == "Anderweitig besorgen und hier hochladen" and ca_backends.weg_name("") == "keiner"


def test_einwilligung_mit_stand_vorher_und_nachher(bezugswege, monkeypatch):
    import einwilligung
    from webui.routen import smime
    heute = settings_store.ortsdatum(einwilligung._jetzt().isoformat())
    monkeypatch.setattr(smime, "_anfrage_hindernis", lambda *a: "")
    c, zeilen = bezugswege

    def anfragen(email, *a, **k):
        einwilligung.anfrage_erstellen(email, "castle_acme")
        return anfragen.ok
    monkeypatch.setattr(einwilligung, "anfrage_senden", anfragen)
    durch, gefragt = f"erteilt durch {ADMIN} am {heute}", f"beim Inhaber angefragt am {heute}"
    for aktion, ok, was, alt, neu in (("admin", True, "bearbeitet", "keine", durch), ("widerrufen", True, "bearbeitet", durch, "keine"),
                                      ("anfragen", True, "bearbeitet", "keine", gefragt),
                                      ("anfragen", False, "angefragt – Mail nicht versendet", gefragt, gefragt)):
        anfragen.ok = ok
        c.post("/api/smime/einwilligung/eva@firma.at", json={"aktion": aktion})
        e = zeilen()[0]
        assert (e["was"], e["ziel"], e["alt"], e["neu"], e["wer"]) == (f"Einwilligung {was}", "eva@firma.at", alt, neu, ADMIN), aktion
    n = len(zeilen())
    assert c.post("/api/smime/einwilligung/eva@firma.at", json={"aktion": "quatsch"}).status_code == 400 and len(zeilen()) == n


def test_abwahl_ueber_den_link_nennt_das_postfach(web, monkeypatch, tmp_path):
    import erneuerung_vorankuendigung as ev
    settings_store.aendern("CA_USER_CONFIG", lambda _: {"eva@firma.at": {"backend": "castle_acme", "auto_renew": True}})
    stand = {"echt": ("eva@firma.at", {"ablauf": "01.02.2027"})}
    monkeypatch.setattr(ev, "_zum_token", stand.get)
    monkeypatch.setattr(ev, "erledigt", lambda e: stand.clear())
    c, zeilen = web
    n = len(zeilen())
    c.cookies.clear()
    c.post("/erneuerung/abwahl/falsch")
    assert len(zeilen()) == n
    for _ in range(2):                                        # der Link gilt einmal
        c.post("/erneuerung/abwahl/echt")
    neu = zeilen()[:len(zeilen()) - n]
    assert [(e["was"], e["ziel"], e["feld"], e["alt"], e["neu"]) for e in neu] == [
        ("Automatische Verlängerung über den Link abgewählt", "eva@firma.at", "", None, None),
        ("CA_USER_CONFIG", "eva@firma.at", "auto_renew", "an", "aus")]
    assert {e["wer"] for e in neu} == {"eva@firma.at (über den Abwahl-Link)"}


def test_hochladen_ueber_den_link_nennt_das_postfach(web, monkeypatch):
    import selfservice

    import smime_store
    from test_zertifikat_herkunft import _zert
    monkeypatch.setattr(selfservice, "validate_token", lambda t: "eva@firma.at" if t == "echt" else None)

    def ablegen(email, p12, kennwort):
        c, _k = _zert(90)
        smime_store._protokoll("Zertifikat gespeichert", email, "a" * 16, smime_store._cert_info(c, email))
        return {}
    monkeypatch.setattr(smime_store, "store_p12_slot", ablegen)
    monkeypatch.setattr("notification.send_cert_renewal_success", lambda *a: True)
    c, zeilen = web
    c.cookies.clear()
    datei = {"p12_file": ("a.p12", b"x")}
    assert c.post("/api/smime/renew/falsch", files=datei).status_code == 403 and zeilen() == []
    assert c.post("/api/smime/renew/echt", files=datei).status_code == 200
    assert "Vom Inhaber über den Link hochgeladen: Zertifikat gespeichert" in {e["was"] for e in zeilen()}
    assert {e["wer"] for e in zeilen()} == {"eva@firma.at (über den Link zum Hochladen)"}


@pytest.mark.parametrize("weg", ["keks", "outlook", "link"])
def test_abmelden_steht_einmal_mit_konto_da(web, weg):
    import sso
    c, zeilen = web
    merkmal = c.cookies.get(sso.SESSION_COOKIE)
    c.cookies.clear()
    kopf = {"X-Addin-Session": merkmal} if weg == "outlook" else {"cookie": f"{sso.SESSION_COOKIE}={merkmal}"}
    for _ in range(3):                                        # danach ist die Sitzung beendet
        if weg == "link":                                     # Menüeintrag „Abmelden“ in base.html: GET
            r = c.get("/auth/logout", headers=kopf, follow_redirects=False)
            assert r.status_code == 302 and r.headers["location"].startswith("/auth/login")
        else:
            assert c.post("/auth/logout", headers=kopf).json() == {"ok": True}
    (e,) = zeilen()
    assert (e["was"], e["wer"]) == ("Abgemeldet", ADMIN)


def test_notfall_abmelden_nennt_das_postfach(web, monkeypatch):
    import notbetrieb
    from webui.routen import notfall
    monkeypatch.setattr(notbetrieb, "funktion_aktiv", lambda: True)
    c, zeilen = web
    c.cookies.clear()
    keks = notfall._signierer().dumps({"b": "eva@firma.at"})
    r = c.post("/notfall/abmelden", headers={"cookie": f"{notfall.COOKIE}={keks}"})
    assert r.json() == {"ok": True} and notfall.COOKIE in r.headers["set-cookie"]
    (e,) = zeilen()
    assert (e["was"], e["wer"]) == ("Vom Notfall-Postfach abgemeldet", "eva@firma.at")


def test_konto_ist_auch_im_eigenen_faden_bekannt(protokoll):
    """Synchrone Anmeldeprüfungen laufen in einem Faden mit kopiertem Kontext."""
    async def lauf():
        ap.vorgang(ip="10.99.0.1")
        await asyncio.to_thread(ap.wer, ADMIN, "admin")
        await asyncio.to_thread(ap.merke, "Test", "etwas")
    asyncio.run(lauf())
    assert (protokoll()[0]["wer"], protokoll()[0]["ip"]) == (ADMIN, "10.99.0.1")


# ── Seite ────────────────────────────────────────────────────────────────────

def test_seite_filter_und_csv(web):
    c, _ = web
    ap.vorgang("erika@example.com", "admin", "10.99.0.2")
    ap.merke("Betrieb", "Backup erstellt")
    ap.merke("Signaturen", "Vorlage gelöscht", "=cmd|x")
    ap._jetzt.set(None)
    ap.merke("Betrieb", "100%_ist kein Platzhalter")
    assert "Änderungen" in c.get("/log/aenderungen").text
    wer = lambda **q: [z["was"] for z in c.get("/api/aenderungen", params=q).json()["zeilen"]]  # noqa: E731
    assert wer(bereich="Betrieb") == ["100%_ist kein Platzhalter", "Backup erstellt"]
    assert wer(wer="erika@example.com", q="backup") == ["Backup erstellt"] and wer(wer="System") == ["100%_ist kein Platzhalter"]
    assert wer(q="%_") == ["100%_ist kein Platzhalter"]
    assert wer(bis="2020-01-01") == [] and c.get("/api/aenderungen", params={"von": "quatsch"}).status_code == 400
    csv = c.get("/api/aenderungen.csv").text
    assert csv.startswith("﻿Zeitpunkt;Wer") and "'=cmd|x" in csv
    c.cookies.clear()
    assert c.get("/api/aenderungen").status_code == 401 and c.get("/api/aenderungen.csv").status_code == 401


def test_vor_der_ersten_aenderung(web, tmp_path, monkeypatch):
    """Die Datei entsteht mit dem ersten Eintrag. Bis dahin ist alles leer, nichts ein Fehler."""
    c, _ = web
    ap.einrichten(tmp_path / "gibt_es_noch_nicht.db")
    assert "Änderungen" in c.get("/log/aenderungen").text
    assert c.get("/api/aenderungen").json() == {"ok": True, "zeilen": [], "vor": 0}
    assert c.get("/api/aenderungen.csv").text.strip().endswith("Anzahl")
    assert ap.aufraeumen(365) == 0 and ap.luecke()["anzahl"] == 0 and not (tmp_path / "gibt_es_noch_nicht.db").exists()


def test_backup_ohne_protokoll_und_zurueck_auf_ein_leeres_system(protokoll, tmp_path, monkeypatch):
    import backup_manager
    daten = tmp_path / "data"
    daten.mkdir()
    (tmp_path / "templates").mkdir()
    monkeypatch.setattr(backup_manager, "DATA_DIR", daten)
    monkeypatch.setattr(backup_manager, "TEMPLATE_DIR", tmp_path / "templates")
    monkeypatch.setattr(settings_store, "init", lambda *a, **k: None)
    (daten / "settings.json").write_text("{}")
    ap.einrichten(daten / "aenderungen.db")

    def sichern():
        z = backup_manager.create_backup()
        return z[0] if isinstance(z, tuple) else z
    ohne = sichern()
    ap.merke("Test", "erste Änderung")
    mit = sichern()
    r = backup_manager.restore_backup(ohne)
    assert r["ok"] and r["warnings"] == [] and [z["was"] for z in protokoll()] == ["erste Änderung"]
    (daten / "aenderungen.db").unlink()                       # neues System, noch ohne Eintrag
    monkeypatch.setattr(ap, "_offen_fuer", "")
    r = backup_manager.restore_backup(mit)
    assert r["ok"] and r["warnings"] == [] and [z["was"] for z in protokoll()] == ["erste Änderung"]
    # Die Oberfläche nennt vorher die gewählten und danach die eingespielten Dateien: dieselbe Zahl.
    gewaehlt = [d for g in backup_manager.inspect_backup(mit)["gruppen"] for e in g["eintraege"] for d in e["dateien"]]
    assert "data/aenderungen.db" in gewaehlt and r["restored_files"] == len(gewaehlt)


def test_blaettern_ohne_luecke(protokoll):
    for i in range(25):
        ap.merke("Test", f"n{i}")
    erste = ap.lesen(anzahl=10)
    zweite = ap.lesen(anzahl=10, vor=erste["vor"])
    dritte = ap.lesen(anzahl=10, vor=zweite["vor"])
    assert [z["was"] for d in (erste, zweite, dritte) for z in d["zeilen"]] == [f"n{i}" for i in range(24, -1, -1)]
    assert dritte["vor"] == 0


# ── Störungen, Aufbewahrung, Backup ──────────────────────────────────────────

def test_nicht_schreibbar_haelt_die_aenderung_nicht_auf_und_meldet_die_luecke(speicher, tmp_path, monkeypatch):
    import abnahme
    echt = ap._verbinden

    def voll():
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(ap, "_verbinden", voll)
    settings_store.update({"LOG_LEVEL": "DEBUG"})
    assert settings_store.get("LOG_LEVEL") == "DEBUG" and json.loads(settings_store.SETTINGS_FILE.read_text())["LOG_LEVEL"] == "DEBUG"
    assert ap.luecke()["anzahl"] == 1 and abnahme._aenderungsprotokoll()["zustand"] == abnahme.OFFEN
    monkeypatch.setattr(ap, "_verbinden", echt)
    ap.merke("Test", "wieder da")
    assert [z["was"] for z in speicher()][0] == "wieder da" and "Einträge fehlen: 1" in speicher()[1]["was"]
    assert ap.luecke()["anzahl"] == 0 and abnahme._aenderungsprotokoll()["zustand"] == abnahme.OK


def test_aufbewahrung(protokoll, tmp_path):
    ap.merke("Test", "alt")
    ap.merke("Test", "neu")
    con = sqlite3.connect(tmp_path / "aenderungen.db")
    with con:
        con.execute("UPDATE aenderung SET ts='2020-01-01T00:00:00.000+00:00' WHERE was='alt'")
    con.close()
    assert ap.aufraeumen(0) == 0 and ap.aufraeumen(365) == 1 and [z["was"] for z in protokoll()] == ["neu"]


def test_rechte_der_datei(protokoll, tmp_path):
    ap.merke("Test", "x")
    assert (tmp_path / "aenderungen.db").stat().st_mode & 0o077 == 0


def test_eingespieltes_backup_dreht_das_protokoll_nicht_zurueck(protokoll, tmp_path, monkeypatch):
    import backup_manager
    daten = tmp_path / "data"
    daten.mkdir()
    (tmp_path / "templates").mkdir()
    monkeypatch.setattr(backup_manager, "DATA_DIR", daten)
    monkeypatch.setattr(backup_manager, "TEMPLATE_DIR", tmp_path / "templates")
    monkeypatch.setattr(settings_store, "init", lambda *a, **k: None)
    (daten / "settings.json").write_text("{}")
    ap.einrichten(daten / "aenderungen.db")
    ap.merke("Test", "vor dem Backup")
    sicherung = backup_manager.create_backup()
    sicherung = sicherung[0] if isinstance(sicherung, tuple) else sicherung
    ap.merke("Test", "nach dem Backup")
    assert backup_manager.restore_backup(sicherung)["ok"]
    assert [z["was"] for z in protokoll()] == ["nach dem Backup", "vor dem Backup"]
    # Neues System: Einträge des alten kommen dazu und stehen nach Zeit geordnet.
    ap.einrichten(daten / "neu.db")
    ap.merke("Test", "hier")
    assert ap.einspielen(daten / "aenderungen.db") == 2 and [z["was"] for z in protokoll()][0] == "hier"
    assert ap.einspielen(daten / "aenderungen.db") == 0


def test_gleichzeitige_schreiber_verlieren_nichts(protokoll):
    faeden = [threading.Thread(target=lambda n=n: [ap.merke("Test", f"{n}-{i}") for i in range(20)]) for n in range(8)]
    [f.start() for f in faeden]
    [f.join(30) for f in faeden]
    assert len({z["was"] for z in ap.lesen(anzahl=500)["zeilen"]}) == 160
