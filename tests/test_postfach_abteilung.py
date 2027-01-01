"""Abteilung und Filter danach in der Postfachliste.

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
        return {"mailboxes": [dict(z, sig=False) for z in ZEILEN], "abteilungen_bekannt": True}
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
    dg._abteilung.update(karte={}, bis=0.0, task=None, vollstaendig=False)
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
    dg._abteilung.update(karte={"a@firma.example": "Technik"}, bis=0.0, task=None, vollstaendig=True)

    async def kaputt(felder=None):
        raise RuntimeError("HTTP 403")
    monkeypatch.setattr(dg, "_alle_nutzer", kaputt)

    async def ablauf():
        karte = await dg.abteilungen()
        await asyncio.sleep(0.05)                   # Abruf im Hintergrund scheitert
        return karte
    assert _run(ablauf()) == {"a@firma.example": "Technik"}
    assert dg.abteilungen_bekannt()             # ein alter, vollständiger Stand gilt weiter
    rest = dg._abteilung["bis"] - time.monotonic()
    assert 0 < rest <= dg._ABTEILUNG_FEHLER_TTL_S


def test_langsamer_erster_abruf_haelt_die_liste_nicht_auf(monkeypatch):
    """Erster Abruf dauert länger als die Wartezeit: Die Liste kommt ohne Abteilungen (unbekannt),
    der Abruf läuft fertig, und die nächste Anfrage hat das Ergebnis."""
    dg._abteilung.update(karte={}, bis=0.0, task=None, vollstaendig=False)

    async def langsam(felder=None):
        await asyncio.sleep(0.3)
        return NUTZER
    monkeypatch.setattr(dg, "_alle_nutzer", langsam)

    async def ablauf():
        sofort = await dg.abteilungen(warten_s=0.05)
        await asyncio.sleep(0.5)
        return sofort, await dg.abteilungen(warten_s=0.05)
    sofort, spaeter = _run(ablauf())
    assert sofort == {}
    assert spaeter.get("p000@firma.example") == "Vertrieb" and dg.abteilungen_bekannt()


def test_abgelaufener_stand_kommt_sofort_und_wird_im_hintergrund_neu_gelesen(monkeypatch):
    """Mit einem vollständigen Stand wartet die Liste nach Ablauf der Stunde nicht auf Entra."""
    dg._abteilung.update(karte={"alt@firma.example": "Alt"}, bis=0.0, task=None, vollstaendig=True)

    async def langsam(felder=None):
        await asyncio.sleep(0.4)
        return NUTZER
    monkeypatch.setattr(dg, "_alle_nutzer", langsam)

    async def ablauf():
        t0 = time.monotonic()
        sofort = await dg.abteilungen()             # Vorgabe: bis zu 8 s warten — darf hier nicht greifen
        dauer = time.monotonic() - t0
        await asyncio.sleep(0.6)
        return sofort, dauer, await dg.abteilungen()
    sofort, dauer, spaeter = _run(ablauf())
    assert sofort == {"alt@firma.example": "Alt"} and dauer < 0.2, dauer
    assert spaeter.get("p000@firma.example") == "Vertrieb"


def test_aktualisieren_wartet_auch_mit_vollstaendigem_stand(monkeypatch):
    dg._abteilung.update(karte={"alt@firma.example": "Alt"}, bis=float("inf"), task=None, vollstaendig=True)

    async def langsam(felder=None):
        await asyncio.sleep(0.2)
        return NUTZER
    monkeypatch.setattr(dg, "_alle_nutzer", langsam)
    assert _run(dg.abteilungen(neu=True)).get("p000@firma.example") == "Vertrieb"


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
                                "p002@firma.example": "Technik"}, bis=float("inf"), task=None, vollstaendig=True)
    mbroute._zeilen_cache.update(revision=None, bis=0.0, daten=None)
    r = _run(mbroute.api_get_mailboxes(seite=1, abteilung="Vertrieb", _=None))
    assert sorted(z["email"] for z in r["mailboxes"]) == ["p000@firma.example", "p001@firma.example"]
    assert r["gesamt"] == 4 and r["treffer"] == 2
    # Auswahl: je Schreibweise einmal, über ALLE Postfächer, nicht nur die Treffer
    assert [a.casefold() for a in r["abteilungen"]] == ["technik", "vertrieb"]
    ohne = _run(mbroute.api_get_mailboxes(seite=1, abteilung=mbroute.OHNE_ABTEILUNG, _=None))
    assert [z["email"] for z in ohne["mailboxes"]] == ["p003@firma.example"]
    assert ohne["mailboxes"][0]["abteilung"] == ""


# ── Abteilungen unbekannt (Entra nicht lesbar, noch nie gelesen) ───────────────────────────

def _echte_zeilen(monkeypatch, n=5):
    import settings_store
    roh = [{"guid": f"0000000{i}-0000-4000-8000-00000000000{i}", "primary": f"p{i:03d}@firma.example",
            "addresses": [f"p{i:03d}@firma.example"], "display_name": f"Person {i:03d}",
            "type": "UserMailbox"} for i in range(n)]
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda _a: roh)
    monkeypatch.setattr(mbroute.settings_store, "get", lambda k, d=None: {})
    monkeypatch.setattr(settings_store, "get_all", lambda: {})
    mbroute._zeilen_cache.update(revision=None, bis=0.0, daten=None)


def _schreiben_mitschreiben(monkeypatch):
    geschrieben: list = []

    async def speichern(body):
        geschrieben.append(body)
        return {"ok": True}
    monkeypatch.setattr(mbroute, "_speichern", speichern)
    return geschrieben


def test_entra_fehler_nach_neustart_ohne_abteilung_sammelaktion_schreibt_nichts(monkeypatch):
    """Nach einem Neustart ist die Karte leer; scheitert der Abruf, hat jede Zeile abteilung="".
    „Abteilung: keine“ träfe dann alle — Vorschau und Ausführung lehnen ab, nichts wird geschrieben."""
    _echte_zeilen(monkeypatch)
    geschrieben = _schreiben_mitschreiben(monkeypatch)
    dg._abteilung.update(karte={}, bis=0.0, task=None, vollstaendig=False)

    async def kaputt(felder=None):
        raise RuntimeError("HTTP 403 Authorization_RequestDenied")
    monkeypatch.setattr(dg, "_alle_nutzer", kaputt)
    for vorschau in (True, False):
        for abt in (mbroute.OHNE_ABTEILUNG, "Vertrieb"):
            r = _run(mbroute.api_massenaktion({"aktion": "sig_an", "vorschau": vorschau, "filter": {"abteilung": abt}}))
            assert getattr(r, "status_code", 200) == 409, (vorschau, abt, r)
            assert b"nicht lesbar" in r.body
    assert geschrieben == []
    # Die Liste zeigt den Grund statt falscher Treffer …
    liste = _run(mbroute.api_get_mailboxes(seite=1, abteilung=mbroute.OHNE_ABTEILUNG, _=None))
    assert liste["treffer"] == 0 and liste["mailboxes"] == [] and liste["abteilung_unbekannt"] == mbroute.ABTEILUNG_UNBEKANNT
    # … ohne Abteilungsfilter bleibt alles wie gehabt.
    alle = _run(mbroute.api_get_mailboxes(seite=1, _=None))
    assert alle["treffer"] == 5 and "abteilung_unbekannt" not in alle
    r = _run(mbroute.api_massenaktion({"aktion": "sig_an", "vorschau": True, "filter": {}}))
    assert r["treffer"] == 5


def test_nach_einem_gelungenen_abruf_gilt_ohne_abteilung_trotz_fehler(monkeypatch):
    """Einmal vollständig gelesen, danach Fehler: Der alte Stand gilt weiter, „keine“ heißt wirklich keine."""
    _echte_zeilen(monkeypatch)
    dg._abteilung.update(karte={}, bis=0.0, task=None, vollstaendig=False)
    antworten = [[{"mail": f"p{i:03d}@firma.example", "department": "Vertrieb"} for i in range(3)]]

    async def einmal(felder=None):
        if antworten:
            return antworten.pop()
        raise RuntimeError("HTTP 503")
    monkeypatch.setattr(dg, "_alle_nutzer", einmal)
    _run(dg.abteilungen())
    _run(dg.abteilungen(neu=True))             # scheitert
    assert dg.abteilungen_bekannt() and len(dg._abteilung["karte"]) == 3
    r = _run(mbroute.api_massenaktion({"aktion": "sig_an", "vorschau": True,
                                       "filter": {"abteilung": mbroute.OHNE_ABTEILUNG}}))
    assert r["treffer"] == 2, r
