"""Massenaktion auf Filtertreffer: Planer, Vorschau, Tippschutz, ein Durchgang.

Testdaten erfunden (firma.example).
"""
from __future__ import annotations

import asyncio

import pytest

import massenaktion
import policies as pol
import sammelbestellung
from webui.routen import mailboxes as mbroute


def _run(coro):
    return asyncio.run(coro)


def _z(i, **f):
    z = {"email": f"p{i:04d}@firma.example", "name": f"Person {i}", "type": "user", "sig": False,
         "smime": False, "verarbeiten": True, "bereit": True, "fest": {}, "template": None}
    z.update(f)
    return z


def test_smime_an_ueberspringt_nicht_bereite_und_ressourcen():
    zeilen = [_z(1), _z(2, bereit=False), _z(3, type="room"), _z(4, smime=True), _z(5, verarbeiten=False)]
    p = massenaktion.plane(zeilen, "smime_an")
    assert [r["email"] for r in p["zeilen"]] == ["p0001@firma.example"]
    assert p["zeilen"][0]["smime"] is True and p["zeilen"][0]["sig"] is False
    assert p["smime_neu"] == ["p0001@firma.example"]
    assert p["uebersprungen"] == {massenaktion.G_NICHT_BEREIT: 1, massenaktion.G_RESSOURCE: 1,
                                  massenaktion.G_SCHON: 1, massenaktion.G_NICHT_AKTIV: 1}


def test_verarb_aus_schickt_entfernen_und_an_nur_neue():
    p = massenaktion.plane([_z(1), _z(2, verarbeiten=False)], "verarb_aus")
    assert p["zeilen"] == [{"email": "p0001@firma.example", "entfernen": True}]
    p = massenaktion.plane([_z(1), _z(2, verarbeiten=False)], "verarb_an")
    assert p["zeilen"] == [{"email": "p0002@firma.example", "sig": False, "smime": False,
                            "verarbeiten": True}]


def test_vorlage_setzen_beachtet_feste_slots_und_gleichen_wert():
    zeilen = [_z(1), _z(2, fest={"sig": "Gruppe"}), _z(3, template="x"), _z(4, template="y")]
    p = massenaktion.plane(zeilen, "vorlage", "sig", "x")
    assert [r["email"] for r in p["zeilen"]] == ["p0001@firma.example", "p0004@firma.example"]
    assert all(r["template"] == "x" for r in p["zeilen"])
    assert p["uebersprungen"] == {massenaktion.G_FEST: 1, massenaktion.G_SCHON: 1}
    # „folgt dem Standard“ ist für eine Zeile ohne eigene Wahl schon erfüllt
    p = massenaktion.plane([_z(1), _z(3, template="x")], "vorlage", "sig", pol.STANDARD_WAHL)
    assert [r["email"] for r in p["zeilen"]] == ["p0003@firma.example"]


@pytest.mark.parametrize("spalte,wert", [("nix", "a"), ("sig", ""), ("sig", None)])
def test_vorlage_ungueltig(spalte, wert):
    with pytest.raises(ValueError):
        massenaktion.plane([_z(1)], "vorlage", spalte, wert)
    with pytest.raises(ValueError):
        massenaktion.plane([_z(1)], "loeschen")


def test_auf_standard_und_ruhend_verwerfen():
    z = _z(1, template="x", banner_template="b", fest={"disclaimer": "G"}, disclaimer_template="d")
    p = massenaktion.plane([z], "auf_standard")
    r = p["zeilen"][0]
    assert r["template"] == r["banner_template"] == pol.STANDARD_WAHL
    assert "disclaimer_template" not in r            # festgelegt bleibt unberührt
    p = massenaktion.plane([z], "ruhend_verwerfen")
    assert p["zeilen"][0]["ruhend_verwerfen"] == ["disclaimer_template"]
    assert massenaktion.plane([_z(2)], "ruhend_verwerfen")["uebersprungen"] == {massenaktion.G_NICHTS: 1}


# ── Endpunkt ──────────────────────────────────────────────────────────────────

@pytest.fixture
def endpunkt(monkeypatch):
    zeilen = [_z(i) for i in range(30)]
    gespeichert: list = []

    async def bauen(refresh=False):
        return {"mailboxes": zeilen}

    async def speichern(body):
        gespeichert.append(body)
        return {"ok": True, "saved": True}

    vorschauen: list = []

    async def vorschau(adressen):
        vorschauen.append(list(adressen))
        return {"aktiv": True, "bestellbar": len(adressen), "kosten_cents": 100 * len(adressen),
                "abrechnung": "guthaben", "startbereit": True, "hindernisse": []}

    monkeypatch.setattr(mbroute, "_zeilen_bauen", bauen)
    monkeypatch.setattr(mbroute, "_speichern", speichern)
    monkeypatch.setattr(sammelbestellung, "auto_enroll_vorschau", vorschau)
    return gespeichert, vorschauen


def test_vorschau_schreibt_nichts_und_nennt_zertifikate(endpunkt):
    gespeichert, _v = endpunkt
    r = _run(mbroute.api_massenaktion({"aktion": "smime_an", "vorschau": True,
                                       "filter": {"q": "p000"}}))
    assert r["treffer"] == 10 and r["aenderungen"] == 10
    assert r["zertifikate"]["bestellbar"] == 10 and r["tippschutz"] == 0
    assert gespeichert == []


def test_tippschutz_ab_zwanzig_verlangt_die_zahl(endpunkt):
    gespeichert, _v = endpunkt
    body = {"aktion": "smime_an", "filter": {}}
    r = _run(mbroute.api_massenaktion({**body, "vorschau": True}))
    assert r["tippschutz"] == 30
    for falsch in (None, 29, "30"):
        a = _run(mbroute.api_massenaktion({**body, "bestaetigung": falsch}))
        assert a.status_code == 409
    assert gespeichert == []
    ok = _run(mbroute.api_massenaktion({**body, "bestaetigung": 30}))
    assert ok["gespeichert"] is True


def test_ein_durchgang_ein_speicheraufruf(endpunkt):
    gespeichert, vorschauen = endpunkt
    r = _run(mbroute.api_massenaktion({"aktion": "sig_an", "filter": {}}))
    assert r["aenderungen"] == 30 and len(gespeichert) == 1
    assert gespeichert[0]["teil"] is True and len(gespeichert[0]["mailboxes"]) == 30
    assert vorschauen == []                        # Signatur allein löst keine Zertifikatsfrage aus


def test_unter_dem_tippschutz_ohne_bestaetigung(endpunkt):
    gespeichert, _v = endpunkt
    r = _run(mbroute.api_massenaktion({"aktion": "smime_an", "filter": {"q": "p000"}}))
    assert r["gespeichert"] is True and len(gespeichert) == 1


def test_unbekannte_aktion_400(endpunkt):
    r = _run(mbroute.api_massenaktion({"aktion": "x"}))
    assert r.status_code == 400


# ── Mengengerüst: Speichern vieler Zeilen ─────────────────────────────────────

from test_postfachliste_server import speicher, _bestand, _zeile  # noqa: E402,F401


def test_speichern_baut_den_bestandsindex_einmal(speicher, monkeypatch):
    """Ein Teilspeichern mit vielen Zeilen darf den Adressindex des Bestands nicht je Zeile neu bauen
    (n²: bei 5.000 Zeilen 13 s Stillstand der Event-Loop)."""
    import mailbox_match
    speicher["MAILBOX_CONFIG"] = _bestand(300)
    gebaut = []
    echt = mailbox_match.build_key_index

    def zaehlen(cfg):
        gebaut.append(len(cfg))
        return echt(cfg)
    monkeypatch.setattr(mailbox_match, "build_key_index", zaehlen)
    r = _run(mbroute.api_save_mailboxes({"mailboxes": [_zeile(i) for i in range(300)], "teil": True}))
    assert r["ok"] is True
    assert len(gebaut) <= 5, f"Index {len(gebaut)}× gebaut — je Zeile statt einmal"
