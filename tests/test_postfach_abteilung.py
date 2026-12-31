"""Spalte und Filter „Abteilung“ der Postfachliste.

Die Abteilung kommt aus Entra (`department`) über einen eigenen Sammelabruf
(`dynamische_gruppen.abteilungen`), gilt eine Stunde und wird am Server gefiltert —
derselbe `filter_zeilen` für Seiten, Suche und Sammelaktionen. Testdaten erfunden.
"""
from __future__ import annotations

import asyncio
import time

import pytest

import dynamische_gruppen as dg
import exo_mailboxes
from webui.routen import mailboxes as mbroute


def _run(coro):
    return asyncio.run(coro)


def _z(i, abt="", **f):
    z = {"email": f"p{i:03d}@firma.example", "name": f"Person {i:03d}", "type": "user", "abteilung": abt,
         "sig": i % 2 == 0, "smime": False, "verarbeiten": True, "bereit": True, "fest": {}, "template": None}
    z.update(f)
    return z


ZEILEN = [_z(0, "Vertrieb"), _z(1, "vertrieb"), _z(2, "Technik"), _z(3, ""), _z(4, " Vertrieb "),
          _z(5, "Vertrieb Innendienst")]


# ── Filter am Server ───────────────────────────────────────────────────────────────────────

def _mails(zeilen):
    return [z["email"][:4] for z in zeilen]


def test_filter_nach_abteilung_ohne_schreibweise_und_genau():
    assert _mails(mbroute.filter_zeilen(ZEILEN, abteilung="Vertrieb")) == ["p000", "p001", "p004"]
    assert _mails(mbroute.filter_zeilen(ZEILEN, abteilung="VERTRIEB ")) == ["p000", "p001", "p004"]
    # Genau, kein Teilstring: „Vertrieb Innendienst“ gehört nicht zu „Vertrieb“
    assert "p005" not in _mails(mbroute.filter_zeilen(ZEILEN, abteilung="Vertrieb"))


def test_filter_ohne_abteilung():
    assert _mails(mbroute.filter_zeilen(ZEILEN, abteilung=mbroute.OHNE_ABTEILUNG)) == ["p003"]


def test_filter_abteilung_mit_suche_und_signatur_zusammen():
    assert _mails(mbroute.filter_zeilen(ZEILEN, q="person 00", abteilung="vertrieb", sig="an")) == ["p000", "p004"]
    assert len(mbroute.filter_zeilen(ZEILEN, abteilung="")) == len(ZEILEN)


def test_sammelaktion_nimmt_nur_die_abteilung(monkeypatch):
    """Sammelaktion „für alle Postfächer“ mit gesetztem Filter: nur die Abteilung, nicht alle."""
    async def bauen(refresh=False):
        return {"mailboxes": [dict(z, sig=False) for z in ZEILEN]}
    monkeypatch.setattr(mbroute, "_zeilen_bauen", bauen)
    r = _run(mbroute.api_massenaktion({"aktion": "sig_an", "vorschau": True,
                                       "filter": {"abteilung": "Vertrieb"}}))
    assert r["treffer"] == 3, r


# ── Abruf aus Entra ────────────────────────────────────────────────────────────────────────

NUTZER = [
    {"mail": "p000@firma.example", "userPrincipalName": "p000@firma.onmicrosoft.com",
     "proxyAddresses": ["SMTP:p000@firma.example", "smtp:alt@firma.example"], "department": "Vertrieb"},
    {"mail": "p001@firma.example", "department": "  "},
    {"mail": "p002@firma.example", "department": None},
]


@pytest.fixture
def entra(monkeypatch):
    abrufe: list = []

    async def alle(felder=None):
        abrufe.append(felder)
        return NUTZER
    monkeypatch.setattr(dg, "_alle_nutzer", alle)
    dg._abteilung.update(karte={}, bis=0.0, task=None)
    return abrufe


def test_karte_je_adresse_und_nur_mit_abteilung(entra):
    karte = _run(dg.abteilungen())
    assert karte == {"p000@firma.example": "Vertrieb", "p000@firma.onmicrosoft.com": "Vertrieb",
                     "alt@firma.example": "Vertrieb"}
    assert entra == [dg._ABTEILUNG_FELDER] and "department" in entra[0]


def test_eine_stunde_kein_neuer_abruf_ausser_aktualisieren(entra):
    _run(dg.abteilungen()); _run(dg.abteilungen())
    assert len(entra) == 1
    _run(dg.abteilungen(neu=True))
    assert len(entra) == 2


def test_fehler_behaelt_den_alten_stand_und_wartet_fuenf_minuten(monkeypatch):
    dg._abteilung.update(karte={"a@firma.example": "Technik"}, bis=0.0, task=None)

    async def kaputt(felder=None):
        raise RuntimeError("HTTP 403")
    monkeypatch.setattr(dg, "_alle_nutzer", kaputt)
    assert _run(dg.abteilungen()) == {"a@firma.example": "Technik"}
    rest = dg._abteilung["bis"] - time.monotonic()
    assert 0 < rest <= dg._ABTEILUNG_FEHLER_TTL_S


def test_langsamer_abruf_haelt_die_liste_nicht_auf(monkeypatch):
    """Dauert der Abruf länger als die Wartezeit, kommt der alte Stand sofort; der Abruf läuft fertig."""
    dg._abteilung.update(karte={"alt@firma.example": "Alt"}, bis=0.0, task=None)

    async def langsam(felder=None):
        await asyncio.sleep(0.3)
        return NUTZER
    monkeypatch.setattr(dg, "_alle_nutzer", langsam)

    async def ablauf():
        sofort = await dg.abteilungen(warten_s=0.05)
        await asyncio.sleep(0.5)
        return sofort, await dg.abteilungen(warten_s=0.05)
    sofort, spaeter = _run(ablauf())
    assert sofort == {"alt@firma.example": "Alt"}
    assert spaeter.get("p000@firma.example") == "Vertrieb"


def test_aufgabe_einer_alten_schleife_blockiert_nicht(entra):
    """Hängt noch eine Aufgabe einer beendeten Ereignisschleife, wird neu abgerufen statt gewartet."""
    alt = asyncio.new_event_loop()
    try:
        dg._abteilung.update(task=alt.create_future(), bis=0.0)
        assert _run(dg.abteilungen()).get("p000@firma.example") == "Vertrieb"
    finally:
        alt.close()


# ── Zeilen und Antwort ─────────────────────────────────────────────────────────────────────

def test_zeilen_tragen_die_abteilung_und_die_auswahl(monkeypatch):
    import settings_store
    roh = [{"guid": f"0000000{i}-0000-4000-8000-00000000000{i}", "primary": f"p{i:03d}@firma.example",
            "addresses": [f"p{i:03d}@firma.example"], "display_name": f"Person {i:03d}",
            "type": "UserMailbox"} for i in range(4)]
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda _a: roh)
    monkeypatch.setattr(mbroute.settings_store, "get", lambda k, d=None: {} if k != "MAILBOX_CONFIG" else {})
    monkeypatch.setattr(settings_store, "get_all", lambda: {})
    dg._abteilung.update(karte={"p000@firma.example": "Vertrieb", "p001@firma.example": "vertrieb",
                                "p002@firma.example": "Technik"}, bis=float("inf"), task=None)
    mbroute._zeilen_cache.update(revision=None, bis=0.0, daten=None)
    r = _run(mbroute.api_get_mailboxes(seite=1, abteilung="Vertrieb", _=None))
    assert sorted(z["email"] for z in r["mailboxes"]) == ["p000@firma.example", "p001@firma.example"]
    assert r["gesamt"] == 4 and r["treffer"] == 2
    # Auswahl: je Schreibweise einmal, über ALLE Postfächer, nicht nur die Treffer
    assert [a.casefold() for a in r["abteilungen"]] == ["technik", "vertrieb"]
    ohne = _run(mbroute.api_get_mailboxes(seite=1, abteilung=mbroute.OHNE_ABTEILUNG, _=None))
    assert [z["email"] for z in ohne["mailboxes"]] == ["p003@firma.example"]
    assert ohne["mailboxes"][0]["abteilung"] == ""
