"""Postfachliste am Server: Seiten, Filter, Zwischenspeicher und Teilspeichern.

Die Liste lieferte immer alle Postfächer, und das Speichern ersetzte MAILBOX_CONFIG ganz aus der
gesendeten Liste. Eine Oberfläche, die nur eine Seite hält, braucht beides am Server:
Seiten/Filter beim Lesen und `"teil": true` beim Speichern (nur die gesendeten Zeilen ändern sich).
Testdaten erfunden (firma.example).
"""
from __future__ import annotations

import asyncio
import json
import time

import pytest

import exo_mailboxes
import settings_store
from webui.routen import mailboxes as mbroute


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def speicher(monkeypatch):
    """Einstellungen im Wörterbuch; `update` ersetzt den Schlüssel wie der echte Speicher."""
    store: dict = {"MAILBOX_CONFIG": {}, "USER_BOOKINGS": {}, "MAILBOX_HEALTH": {}}
    monkeypatch.setattr(mbroute.settings_store, "get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(mbroute.settings_store, "get_all", lambda: {})
    monkeypatch.setattr(mbroute.settings_store, "update", lambda patch: store.update(patch))

    async def fake_auto(neu):
        return {}
    monkeypatch.setattr(mbroute, "_auto_enrollment_anstossen", fake_auto)
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda _a: [])
    return store


def _eintrag(i: int) -> dict:
    return {"sig": True, "smime": i % 2 == 0, "verarbeiten": True, "template": "default",
            "primary": f"p{i:05d}@firma.example", "known_addresses": [f"p{i:05d}@firma.example"],
            "ooo_calendar": i % 3 == 0, "aktiviert_seit": "2026-12-01T08:00:00+00:00", "bereit": True}


def _bestand(n: int) -> dict:
    return {f"p{i:05d}@firma.example": _eintrag(i) for i in range(n)}


def _zeile(i: int, **felder) -> dict:
    return {"email": f"p{i:05d}@firma.example", "sig": True, "smime": i % 2 == 0, "verarbeiten": True, **felder}


def _speichern(body: dict) -> dict:
    r = _run(mbroute.api_save_mailboxes(body))
    assert r["ok"] is True
    return r


# ── (a) Teilspeichern: eine Zeile, alle anderen bleiben byte-gleich ─────────────────────────

def test_teilspeichern_einer_zeile_laesst_4999_andere_byte_gleich(speicher):
    speicher["MAILBOX_CONFIG"] = _bestand(5000)
    vorher = {k: json.dumps(v, sort_keys=True) for k, v in speicher["MAILBOX_CONFIG"].items()}
    _speichern({"mailboxes": [_zeile(7, sig=False, smime=False, verarbeiten=True)], "teil": True})
    nachher = speicher["MAILBOX_CONFIG"]
    assert len(nachher) == 5000
    geaendert = [k for k, v in nachher.items() if json.dumps(v, sort_keys=True) != vorher.get(k)]
    assert geaendert == ["p00007@firma.example"], geaendert[:5]
    assert nachher["p00007@firma.example"]["sig"] is False
    # Felder, die nicht aus der Tabelle stammen, überleben auch hier (Übernahme aus dem Eintrag)
    assert nachher["p00007@firma.example"]["aktiviert_seit"] == "2026-12-01T08:00:00+00:00"


def test_verteilerliste_kommt_aus_dem_endstand(speicher, monkeypatch):
    speicher["MAILBOX_CONFIG"] = _bestand(50)
    erfasst: list = []

    async def fake_dg(app_id, tenant, mitglieder):
        erfasst.append(list(mitglieder))
    monkeypatch.setattr(mbroute, "_run_dg_update_bg", fake_dg)
    monkeypatch.setattr(mbroute.settings_store, "get_all", lambda: {"CLIENT_ID": "x", "TENANT_DOMAIN": "t"})

    async def lauf():
        r = await mbroute.api_save_mailboxes({"mailboxes": [_zeile(3)], "teil": True, "update_dg": True})
        await asyncio.sleep(0.05)
        return r
    _run(lauf())
    assert len(erfasst) == 1
    assert set(erfasst[0]) == {f"p{i:05d}@firma.example" for i in range(50)}, \
        "die Verteilerliste muss ALLE Postfächer des Endstands enthalten, nicht nur die gesendete Zeile"


def test_vollspeichern_und_teilspeichern_liefern_dieselben_mitglieder(speicher, monkeypatch):
    speicher["MAILBOX_CONFIG"] = _bestand(20)
    mitglieder = {}

    async def fake_dg(app_id, tenant, liste):
        mitglieder["liste"] = list(liste)
    monkeypatch.setattr(mbroute, "_run_dg_update_bg", fake_dg)
    monkeypatch.setattr(mbroute.settings_store, "get_all", lambda: {"CLIENT_ID": "x", "TENANT_DOMAIN": "t"})

    async def lauf(body):
        await mbroute.api_save_mailboxes(body)
        await asyncio.sleep(0.05)
        return set(mitglieder["liste"])
    voll = _run(lauf({"mailboxes": [_zeile(i) for i in range(20)], "update_dg": True}))
    teil = _run(lauf({"mailboxes": [_zeile(1)], "teil": True, "update_dg": True}))
    assert voll == teil == {f"p{i:05d}@firma.example" for i in range(20)}


# ── (b) ohne „teil“ verhält sich das Speichern wie bisher ───────────────────────────────────

@pytest.mark.parametrize("teil", [None, False, "true", 1, "ja"])
def test_ohne_teil_ersetzt_die_gesendete_liste_den_bestand(speicher, teil):
    speicher["MAILBOX_CONFIG"] = _bestand(5)
    body = {"mailboxes": [_zeile(2)]}
    if teil is not None:
        body["teil"] = teil
    _speichern(body)
    assert list(speicher["MAILBOX_CONFIG"]) == ["p00002@firma.example"], \
        "nur ein ausdrückliches true schaltet das Teilspeichern ein"


def test_entfernen_ohne_teil_wirkt_nicht(speicher):
    speicher["MAILBOX_CONFIG"] = _bestand(3)
    _speichern({"mailboxes": [_zeile(0), _zeile(1, entfernen=True)]})
    assert set(speicher["MAILBOX_CONFIG"]) == {"p00000@firma.example", "p00001@firma.example"}


# ── (c) Entfernen: genau diese Zeile ────────────────────────────────────────────────────────

def test_teilspeichern_mit_entfernen_nimmt_nur_diese_zeile_heraus(speicher):
    speicher["MAILBOX_CONFIG"] = _bestand(100)
    vorher = {k: json.dumps(v, sort_keys=True) for k, v in speicher["MAILBOX_CONFIG"].items()}
    _speichern({"mailboxes": [_zeile(42, entfernen=True)], "teil": True})
    nachher = speicher["MAILBOX_CONFIG"]
    assert "p00042@firma.example" not in nachher and len(nachher) == 99
    assert all(json.dumps(v, sort_keys=True) == vorher[k] for k, v in nachher.items())


def test_teilspeichern_ohne_verarbeitung_entfernt_wie_beim_vollspeichern(speicher):
    speicher["MAILBOX_CONFIG"] = _bestand(10)
    _speichern({"mailboxes": [{"email": "p00004@firma.example", "sig": False, "smime": False,
                               "verarbeiten": False}], "teil": True})
    assert "p00004@firma.example" not in speicher["MAILBOX_CONFIG"] and len(speicher["MAILBOX_CONFIG"]) == 9


def test_teilspeichern_einer_unbekannten_zeile_zum_entfernen_aendert_nichts(speicher):
    speicher["MAILBOX_CONFIG"] = _bestand(4)
    vorher = json.dumps(speicher["MAILBOX_CONFIG"], sort_keys=True)
    _speichern({"mailboxes": [{"email": "gibtesnicht@firma.example", "entfernen": True}], "teil": True})
    assert json.dumps(speicher["MAILBOX_CONFIG"], sort_keys=True) == vorher


def test_teilspeichern_ersetzt_den_alten_schluessel_statt_ihn_zu_verdoppeln(speicher, monkeypatch):
    """Das Postfach lag unter seiner Adresse und bekommt jetzt seinen Anker (ExchangeGuid):
    der alte Eintrag darf nicht zusätzlich bleiben."""
    speicher["MAILBOX_CONFIG"] = _bestand(3)
    guid = "11111111-0000-4000-8000-000000000001"
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda _a: [
        {"guid": guid, "primary": "p00001@firma.example", "addresses": ["p00001@firma.example"],
         "display_name": "Person Eins", "type": "UserMailbox"}])
    _speichern({"mailboxes": [_zeile(1)], "teil": True})
    schluessel = set(speicher["MAILBOX_CONFIG"])
    assert schluessel == {"p00000@firma.example", guid, "p00002@firma.example"}


# ── (d) gleichzeitige Teilspeicherungen verlieren nichts ────────────────────────────────────

def _langsame_liste(monkeypatch):
    """Exchange antwortet langsam: zwischen Lesen und Schreiben liegt ein Wartepunkt, in dem der
    andere Speichervorgang loslaufen kann."""
    def langsam(_a):
        time.sleep(0.15)
        return []
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", langsam)


def test_zwei_gleichzeitige_teilspeicherungen_verlieren_nichts(speicher, monkeypatch):
    speicher["MAILBOX_CONFIG"] = _bestand(10)
    _langsame_liste(monkeypatch)

    async def beide():
        return await asyncio.gather(
            mbroute.api_save_mailboxes({"mailboxes": [_zeile(1, sig=False, smime=False)], "teil": True}),
            mbroute.api_save_mailboxes({"mailboxes": [_zeile(2, sig=False, smime=False)], "teil": True}))
    _run(beide())
    c = speicher["MAILBOX_CONFIG"]
    assert len(c) == 10
    assert c["p00001@firma.example"]["sig"] is False and c["p00002@firma.example"]["sig"] is False, \
        "beide Änderungen müssen im Endstand stehen"


def test_gleichzeitig_teilspeichern_und_entfernen_auf_verschiedenen_postfaechern(speicher, monkeypatch):
    speicher["MAILBOX_CONFIG"] = _bestand(10)
    _langsame_liste(monkeypatch)

    async def beide():
        return await asyncio.gather(
            mbroute.api_save_mailboxes({"mailboxes": [_zeile(3, entfernen=True)], "teil": True}),
            mbroute.api_save_mailboxes({"mailboxes": [_zeile(4, sig=False, smime=False)], "teil": True}),
            mbroute.api_save_mailboxes({"mailboxes": [_zeile(5, sig=False, smime=False)], "teil": True}))
    _run(beide())
    c = speicher["MAILBOX_CONFIG"]
    assert "p00003@firma.example" not in c and len(c) == 9
    assert c["p00004@firma.example"]["sig"] is False and c["p00005@firma.example"]["sig"] is False


def test_die_sperre_umschliesst_den_ganzen_speichervorgang():
    import inspect
    q = inspect.getsource(mbroute.api_save_mailboxes)
    assert "async with _speicher_sperre():" in q and "await _speichern(body)" in q


# ── Lesen: Filter, Seiten, Zwischenspeicher ─────────────────────────────────────────────────

def _liste(n: int = 250) -> list[dict]:
    typen = ["user"] * 6 + ["shared", "room", "equipment", "hybrid"]
    return [{"email": f"p{i:05d}@firma.example", "name": f"Person {i:05d}", "type": typen[i % 10],
             "sig": i % 2 == 0, "smime": i % 4 == 0, "fest": {}, "template": None, "oof_template": None}
            for i in range(n)]


def test_filter_wie_in_der_oberflaeche():
    z = _liste(40)
    f = mbroute.filter_zeilen
    assert [r["email"] for r in f(z, q="PERSON 00007")] == ["p00007@firma.example"]
    assert len(f(z, q="firma.example")) == 40 and f(z, q="gibtesnicht") == []
    assert {r["type"] for r in f(z, typ="resource")} == {"room", "equipment"}
    assert {r["type"] for r in f(z, typ="shared")} == {"shared"}
    assert all(r["sig"] for r in f(z, sig="an")) and not any(r["sig"] for r in f(z, sig="aus"))
    assert len(f(z, sig="an")) + len(f(z, sig="aus")) == 40
    assert all(r["smime"] for r in f(z, smime="an"))
    assert len(f(z, sig="an", smime="an", typ="user")) > 0
    assert len(f(z, sig="egal")) == 40, "unbekannter Wert filtert nicht"


def test_filter_ausnahmen_und_ruhende_wahl():
    z = [{"email": "a@firma.example", "type": "user", "fest": {}, "template": "kurz"},          # eigene Wahl
         {"email": "b@firma.example", "type": "user", "fest": {}, "template": None},            # Standard
         {"email": "c@firma.example", "type": "user", "fest": {"sig": "Vertrieb"}, "template": "kurz"},   # ruht
         {"email": "d@firma.example", "type": "user", "fest": {"sig": "Vertrieb"}, "template": None},     # fest ohne Wahl
         {"email": "e@firma.example", "type": "user", "fest": {}, "template": "", "oof_template": ""}]    # „keine“ bei Abwesenheit
    f = mbroute.filter_zeilen
    assert [r["email"] for r in f(z, ausnahme=True)] == ["a@firma.example", "e@firma.example"]
    assert [r["email"] for r in f(z, ruhend=True)] == ["c@firma.example"]


def _seitenroute(monkeypatch, n=250):
    daten = {"mailboxes": _liste(n), "hybrid_eingeschaltet": False, "hybrid_aktiv": False,
             "hybrid_abwesenheit": False}
    aufrufe = []

    async def bauen(refresh=False):
        aufrufe.append(refresh)
        return dict(daten)
    monkeypatch.setattr(mbroute, "_zeilen_bauen", bauen)
    mbroute._zeilen_cache.update(revision=None, bis=0.0, daten=None)
    return aufrufe


def _get(**kw):
    kw.setdefault("_", None)
    return _run(mbroute.api_get_mailboxes(**kw))


def test_ohne_seite_kommt_die_ganze_liste_wie_bisher(monkeypatch):
    _seitenroute(monkeypatch, 250)
    r = _get()
    assert len(r["mailboxes"]) == 250 and "gesamt" not in r and "seite" not in r


def test_seiten_zaehler_und_grenzen(monkeypatch):
    _seitenroute(monkeypatch, 250)
    r = _get(seite=1, je_seite=100)
    assert (len(r["mailboxes"]), r["gesamt"], r["treffer"], r["seite"], r["seiten"], r["je_seite"]) \
        == (100, 250, 250, 1, 3, 100)
    assert len(_get(seite=3, je_seite=100)["mailboxes"]) == 50
    leer = _get(seite=9, je_seite=100)
    assert leer["mailboxes"] == [] and leer["treffer"] == 250
    assert _get(seite=0, je_seite=10)["seite"] == 1, "Seite unter 1 gilt als 1"
    assert _get(seite=1, je_seite=100000)["je_seite"] == mbroute.MAX_JE_SEITE
    assert _get(seite=1, je_seite=0)["je_seite"] == 1
    alle = []
    for nr in (1, 2, 3):
        alle += [z["email"] for z in _get(seite=nr, je_seite=100)["mailboxes"]]
    assert alle == [z["email"] for z in _liste(250)], "Seiten schließen lückenlos aneinander, ohne Wiederholung"


def test_seite_nach_filter_zaehlt_treffer_und_gesamt_getrennt(monkeypatch):
    _seitenroute(monkeypatch, 250)
    r = _get(seite=1, je_seite=100, typ="shared")
    assert r["gesamt"] == 250 and r["treffer"] == 25 and len(r["mailboxes"]) == 25 and r["seiten"] == 1


def test_zwischenspeicher_baut_nicht_jede_seite_neu(monkeypatch):
    aufrufe = _seitenroute(monkeypatch)
    _get(seite=1); _get(seite=2); _get(seite=1, q="person 0001")
    assert len(aufrufe) == 1


def test_zwischenspeicher_endet_bei_aenderung_der_einstellungen_zeit_und_refresh(monkeypatch):
    aufrufe = _seitenroute(monkeypatch)
    monkeypatch.setattr(settings_store, "_revision", 1000, raising=False)
    _get(seite=1)
    monkeypatch.setattr(settings_store, "_revision", 1001, raising=False)
    _get(seite=1)
    assert len(aufrufe) == 2, "geänderte Einstellungen"
    mbroute._zeilen_cache["bis"] = 0.0
    _get(seite=1)
    assert len(aufrufe) == 3, "Zeit abgelaufen"
    _get(seite=1, refresh=True)
    assert aufrufe[-1] is True and len(aufrufe) == 4, "refresh umgeht den Zwischenspeicher"


def test_ohne_seite_nutzt_den_zwischenspeicher_nicht(monkeypatch):
    aufrufe = _seitenroute(monkeypatch)
    _get(); _get()
    assert len(aufrufe) == 2


def test_echte_zeilen_mit_seiten(speicher, monkeypatch):
    """Ohne Austausch von _zeilen_bauen: die abgeleiteten Zeilen aus Exchange-Liste, Konfiguration,
    Gesundheit; Seiten und Filter laufen darüber."""
    roh = [{"guid": f"{i:08x}-0000-4000-8000-{i:012x}", "primary": f"p{i:05d}@firma.example",
            "addresses": [f"p{i:05d}@firma.example"], "display_name": f"Person {i:05d}",
            "type": "UserMailbox" if i % 5 else "SharedMailbox"} for i in range(30)]
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda _a: roh)
    speicher["MAILBOX_CONFIG"] = {roh[i]["guid"]: {**_eintrag(i), "primary": roh[i]["primary"]} for i in range(0, 30, 3)}
    mbroute._zeilen_cache.update(revision=None, bis=0.0, daten=None)
    voll = _get()
    r = _get(seite=2, je_seite=10)
    assert r["gesamt"] == len(voll["mailboxes"]) == 30 and len(r["mailboxes"]) == 10
    assert [z["email"] for z in r["mailboxes"]] == [z["email"] for z in voll["mailboxes"][10:20]]
    mit_sig = _get(seite=1, je_seite=100, sig="an")
    assert mit_sig["treffer"] == 10 and all(z["sig"] for z in mit_sig["mailboxes"])
