"""Nach einer Bestellung fasst der SERVER nach (hub_orders.nachfassen): Zustand abfragen, bestätigen, einspielen.

Bis v1.17.193 geschah das nur schnell, solange jemand die S/MIME-Seite offen hatte; ohne sie blieb der Lauf alle
15 Minuten. Die Zeit läuft hier von Hand: `lauf(bis)` ruft den Takt so auf, wie es der Faden täte.
"""
import asyncio
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import ca_mails
import hub_orders
import scheduler

APP = Path(__file__).resolve().parent.parent / "app"


@pytest.fixture
def welt(tmp_path, monkeypatch):
    import ca_bestaetigung
    import config
    import einwilligung
    import hub_client
    import settings_store
    monkeypatch.setattr(hub_orders, "_DIR", tmp_path / "hub")
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(hub_orders, "_nachfassen_stand", {})
    monkeypatch.setattr(ca_mails, "_DIR", tmp_path / "hub" / "ca_mails")
    monkeypatch.setattr(settings_store, "nur_notbetrieb", lambda: False)
    w = {"jetzt": 0.0, "abfragen": [], "bestaetigt": [], "eingespielt": [], "mail_ab": 40.0, "status": {}, "ca_ok": True,
         "zugleich": 0, "hoechstens": 0}

    async def _order(oid):
        w["zugleich"] += 1
        w["hoechstens"] = max(w["hoechstens"], w["zugleich"])
        await asyncio.sleep(0)
        w["zugleich"] -= 1
        w["abfragen"].append((w["jetzt"], oid))
        return {"ok": True, "status": w["status"].get(oid, "submitted"), "ref": "REF-" + oid}

    async def _link(email, ref, seit=""):
        return f"https://ca.example/{ref}" if w["jetzt"] >= w["mail_ab"] else ""

    async def _bestaetigen(link):
        w["bestaetigt"].append((w["jetzt"], link))
        await asyncio.sleep(w.get("dauer", 0))
        return w["ca_ok"], "HTTP 202" if w["ca_ok"] else "HTTP 500"

    async def _abholen(meta):
        if w["status"].get(meta["order_id"]) != "issued":
            return 0
        w["eingespielt"].append((w["jetzt"], meta["order_id"]))
        hub_orders._remove(meta["order_id"])
        return 1
    monkeypatch.setattr(hub_client, "cert_get_order", _order)
    monkeypatch.setattr(hub_orders, "bestaetigungslink", _link)
    monkeypatch.setattr(ca_bestaetigung, "bestaetigen", _bestaetigen)
    monkeypatch.setattr(hub_orders, "_abholen", _abholen)

    def bestellen(oid, email="", alter=timedelta(0), einwilligen=True):
        email = email or f"{oid}@x.example"
        hub_orders.save_pending(oid, email, "certum", b"key", zusatz={
            "created": (datetime.now(timezone.utc) - alter).isoformat()})
        if einwilligen:
            einwilligung.erteilen(email, "nutzer")
            d = einwilligung._laden()
            d["erteilt"][email]["am"] = (datetime.now(timezone.utc) - alter).isoformat()
            einwilligung._speichern(d)
    w["bestellen"] = bestellen

    def lauf(bis):
        while w["jetzt"] <= bis:
            asyncio.run(hub_orders.nachfassen(w["jetzt"]))
            w["jetzt"] += hub_orders.RUNDE_S
    w["lauf"] = lauf
    return w


def test_bestaetigt_ohne_offene_seite_kurz_nach_der_mail(welt):
    welt["bestellen"]("o1")
    welt["lauf"](300)
    ((wann, link),) = welt["bestaetigt"]
    assert 40 <= wann <= 75 and link.endswith("REF-o1")
    assert json.loads((hub_orders._DIR / "o1.json").read_text())["bestaetigt_am"]


def test_abstaende_wie_auf_der_seite(welt):
    """Gleich, dann nach 5, 10, 20, 30 Sekunden, danach jede Minute (auf die Runde von 2 s genau)."""
    welt["mail_ab"] = 10 ** 9
    welt["bestellen"]("o1")
    welt["lauf"](260)
    zeiten = [z for z, _ in welt["abfragen"]]
    abstaende = [b - a for a, b in zip(zeiten, zeiten[1:])]
    assert zeiten[0] == 0
    assert [a - a % 5 if a < 60 else 60 for a in abstaende] == [5, 10, 20, 30, 60, 60, 60][:len(abstaende)] and len(abstaende) >= 6


def test_ausgestelltes_wird_ohne_offene_seite_eingespielt(welt):
    welt["bestellen"]("o1")
    welt["lauf"](100)
    welt["status"]["o1"] = "issued"
    welt["lauf"](170)
    assert [o for _, o in welt["eingespielt"]] == ["o1"] and hub_orders.list_pending() == []


def test_nie_doppelt_bestaetigt_auch_wenn_beide_laeufe_zugleich_kommen(welt):
    welt.update(mail_ab=0, dauer=0.2)
    welt["bestellen"]("o1")
    faeden = [threading.Thread(target=lambda: asyncio.run(hub_orders.nachfassen(0.0))),
              threading.Thread(target=lambda: asyncio.run(hub_orders.bestaetigungen_nachholen()))]
    for f in faeden:
        f.start()
        time.sleep(0.05)
    for f in faeden:
        f.join()
    assert len(welt["bestaetigt"]) == 1
    welt["lauf"](200)
    assert len(welt["bestaetigt"]) == 1


def test_hundert_bestellungen_nacheinander_und_begrenzt(welt):
    welt["mail_ab"] = 10 ** 9
    for i in range(100):
        welt["bestellen"](f"o{i:03d}")
    welt["lauf"](60)
    assert len(welt["abfragen"]) <= 31 and welt["hoechstens"] == 1
    welt["lauf"](230)
    welt["bestellen"]("neu")
    welt["lauf"](236)
    assert "neu" in {o for _, o in welt["abfragen"]}, "eine neue Bestellung wartet nicht hinter schon abgefragten"
    welt["lauf"](470)
    je = {o: [z for z, p in welt["abfragen"] if p == o] for o in {o for _, o in welt["abfragen"]}}
    assert len(je) == 101 and min(map(len, je.values())) >= 2, "keine bleibt liegen"


def test_nach_einer_stunde_uebernimmt_der_langsame_lauf(welt):
    welt["bestellen"]("alt", alter=timedelta(minutes=61))
    welt["lauf"](120)
    assert welt["abfragen"] == [] and hub_orders._nachfassen_stand == {}
    assert asyncio.run(hub_orders.bestaetigungen_nachholen()) == 1


def test_spaete_einwilligung_beginnt_die_stunde_neu(welt):
    import einwilligung
    welt["mail_ab"] = 0
    welt["bestellen"]("o1", alter=timedelta(hours=5), einwilligen=False)
    welt["lauf"](20)
    assert welt["bestaetigt"] == []
    einwilligung.erteilen("o1@x.example", "nutzer")
    welt["lauf"](40)
    assert len(welt["bestaetigt"]) == 1


def test_abgelehnte_bestaetigung_wird_nicht_jede_minute_wiederholt(welt):
    welt.update(mail_ab=0, ca_ok=False)
    welt["bestellen"]("o1")
    welt["lauf"](600)
    assert len(welt["bestaetigt"]) == 1


def test_ein_fehler_haelt_die_uebrigen_nicht_auf(welt, monkeypatch):
    import hub_client
    echt = hub_client.cert_get_order

    async def _order(oid):
        if oid == "o1":
            raise RuntimeError("Hub weg")
        return await echt(oid)
    monkeypatch.setattr(hub_client, "cert_get_order", _order)
    welt["mail_ab"] = 0
    welt["bestellen"]("o1")
    welt["bestellen"]("o2")
    for _ in range(4):
        scheduler._job("_hub_nachfassen", lambda: asyncio.run(hub_orders.nachfassen(welt["jetzt"])))
        welt["jetzt"] += hub_orders.RUNDE_S
    scheduler._abgebrochen.pop("hub_nachfassen", None)
    assert [l for _, l in welt["bestaetigt"]] == ["https://ca.example/REF-o2"]


def test_die_mail_mit_dem_link_geht_gleich_nach_der_bestaetigung(welt, monkeypatch):
    gerufen = []

    async def _nachholen():
        gerufen.append(welt["jetzt"])
        return 0
    monkeypatch.setattr(ca_mails, "nachholen", _nachholen)
    welt["bestellen"]("o1")
    welt["lauf"](200)
    assert gerufen == [welt["bestaetigt"][0][0]]


def test_ca_mails_nie_zwei_durchgaenge_zugleich(welt, monkeypatch):
    laeuft = []

    async def _langsam():
        laeuft.append(1)
        await asyncio.sleep(0.2)
        return 1
    monkeypatch.setattr(ca_mails, "_nachholen", _langsam)
    ca_mails._DIR.mkdir(parents=True)
    f = threading.Thread(target=lambda: asyncio.run(ca_mails.nachholen()))
    f.start()
    time.sleep(0.05)
    assert asyncio.run(ca_mails.nachholen()) == 0
    f.join()
    assert laeuft == [1] and asyncio.run(ca_mails.nachholen()) == 1, "danach wieder frei"


def test_ohne_faellige_bestellung_entsteht_keine_ereignisschleife(welt, monkeypatch):
    """Der Faden sieht alle zwei Sekunden nach, auf jedem Gateway, auch ohne Zertifikate."""
    schleifen, echt = [], asyncio.run
    monkeypatch.setattr(scheduler.asyncio, "run", lambda c: (schleifen.append(1), echt(c))[1])
    monkeypatch.setattr(scheduler.time, "monotonic", lambda: welt["jetzt"])
    for _ in range(5):
        scheduler._hub_nachfassen()
    assert schleifen == []
    welt["bestellen"]("o1")
    scheduler._hub_nachfassen()                 # merkt sie vor
    welt["jetzt"] += hub_orders.ABSTAENDE_S[0]
    scheduler._hub_nachfassen()
    assert schleifen == [1] and len(welt["abfragen"]) == 1
    scheduler._hub_nachfassen()
    assert schleifen == [1], "bis zur nächsten Abfrage ist wieder Ruhe"


def test_der_faden_laeuft_ab_dem_start(monkeypatch):
    class Ende(BaseException):
        pass
    gerufen, ziele = [], []
    monkeypatch.setattr(scheduler, "_hub_nachfassen", lambda: gerufen.append(1))

    def schlaf(s):
        assert s == hub_orders.RUNDE_S
        raise Ende
    monkeypatch.setattr(scheduler.time, "sleep", schlaf)
    with pytest.raises(Ende):
        scheduler._nachfass_schleife()
    assert gerufen == [1]

    class Faden:
        def __init__(self, target, **k): ziele.append(target)
        def start(self): pass
    monkeypatch.setattr(scheduler.threading, "Thread", Faden)
    scheduler.start()
    assert scheduler._nachfass_schleife in ziele


def test_die_seite_zeigt_nur_an():
    """Bestätigt wird an EINER Stelle, auf dem Server."""
    quellen = {p: p.read_text(encoding="utf-8") for p in [*APP.rglob("*.html"), *APP.rglob("*.py"), *APP.rglob("*.js")]}
    assert not [p.name for p, t in quellen.items() if re.search(r"hub-order/.*bestaetigen", t)]
    rufer = {p.name for p, t in quellen.items() if re.search(r"ca_bestaetigung\.bestaetigen\(", t)}
    assert rufer == {"hub_orders.py"}
