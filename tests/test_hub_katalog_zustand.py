"""Ein leerer Anbieterkatalog sagt, ob er leer IST oder nur nicht geladen wurde.

Dass ein fehlgeschlagener Katalogabruf (Zertifikatsfehler,
Zeitüberschreitung) den letzten bekannten Stand stehen lässt, ist richtig —
nach einem Neustart gibt es diesen Stand aber nicht. Zeigte die Anbindungsseite
ihre Anbieterbox dann gar nicht erst an, sähe der Betreiber keine Störung,
sondern eine Welt ohne Zertifizierungsstellen. Wo die Null die Meldung ist,
muss die Zeile erscheinen.
"""
import asyncio
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

import hub_catalog  # noqa: E402


@pytest.fixture(autouse=True)
def frischer_katalog(monkeypatch):
    """Jeder Test beginnt mit unbeschriebenem Zwischenspeicher."""
    monkeypatch.setattr(hub_catalog, "_cache",
                        {"ts": 0.0, "providers": [], "currency": "EUR", "vat_percent": 19})
    monkeypatch.setattr(hub_catalog, "_stand",
                        {"letzter_erfolg": 0.0, "fehler": "", "fehler_zeit": 0.0})


def _hub(monkeypatch, *, registriert=True, antwort=None, wirft=None):
    class _Client:
        @staticmethod
        def cert_is_registered():
            return registriert

        @staticmethod
        async def cert_get_catalog():
            if wirft:
                raise wirft
            return antwort

    monkeypatch.setitem(sys.modules, "hub_client", _Client)


def test_nie_geladen_wird_als_solches_gemeldet(monkeypatch):
    _hub(monkeypatch, wirft=RuntimeError("[SSL: CERTIFICATE_VERIFY_FAILED]"))
    asyncio.run(hub_catalog.refresh(force=True))

    z = hub_catalog.zustand()
    assert z["nie_geladen"] is True, (
        "Keine Anbieter und kein früherer Erfolg — das muss als Störung "
        "erkennbar sein, nicht als leeres Angebot.")
    assert "CERTIFICATE_VERIFY_FAILED" in z["fehler"]
    assert z["fehler_zeit"] and z["letzter_erfolg"] is None


def test_nach_erfolg_ist_nie_geladen_falsch(monkeypatch):
    _hub(monkeypatch, antwort={"ok": True, "providers": [{"id": "certum"}]})
    asyncio.run(hub_catalog.refresh(force=True))

    z = hub_catalog.zustand()
    assert z["nie_geladen"] is False
    assert z["anbieter"] == 1
    assert z["fehler"] is None and z["letzter_erfolg"]


def test_stoerung_nach_erfolg_behaelt_den_alten_stand(monkeypatch):
    """Der wichtigere Fall: Es gab Anbieter, der Abruf scheitert — dann ist die
    Liste NICHT leer, und `nie_geladen` wäre eine Falschmeldung."""
    _hub(monkeypatch, antwort={"ok": True, "providers": [{"id": "certum"}]})
    asyncio.run(hub_catalog.refresh(force=True))
    _hub(monkeypatch, wirft=RuntimeError("HTTP 504"))
    asyncio.run(hub_catalog.refresh(force=True))

    z = hub_catalog.zustand()
    assert z["anbieter"] == 1, "der letzte bekannte Stand muss stehen bleiben"
    assert z["nie_geladen"] is False
    assert "504" in z["fehler"], "die Störung wird trotzdem vermerkt"
    assert z["letzter_erfolg"], "und der frühere Erfolg bleibt bekannt"


def test_fachlicher_fehlschlag_zaehlt_wie_ein_ausfall(monkeypatch):
    """`{"ok": False}` ist kein Ausnahmefall im Code, aber einer für den Betrieb.

    Ohne diesen Zweig bliebe `fehler` leer, und die Anzeige meldete eine
    Störung ohne Grund — schlimmer als keine Meldung, weil sie nach einem
    Anzeigefehler aussieht.
    """
    _hub(monkeypatch, antwort={"ok": False, "error": "Gateway nicht freigeschaltet"})
    asyncio.run(hub_catalog.refresh(force=True))

    z = hub_catalog.zustand()
    assert z["fehler"] == "Gateway nicht freigeschaltet"
    assert z["nie_geladen"] is True


def test_erfolg_loescht_die_alte_stoerung(monkeypatch):
    """Sonst bliebe eine behobene Störung für immer angezeigt."""
    _hub(monkeypatch, wirft=RuntimeError("HTTP 504"))
    asyncio.run(hub_catalog.refresh(force=True))
    _hub(monkeypatch, antwort={"ok": True, "providers": [{"id": "certum"}]})
    asyncio.run(hub_catalog.refresh(force=True))

    assert hub_catalog.zustand()["fehler"] is None


# ── Im Leerlauf selten, vor einer Bestellung frisch ──────────────────────────

def _abrufe(monkeypatch, antwort):
    _hub(monkeypatch, antwort=antwort)
    n = []
    echt = hub_catalog.refresh

    async def zaehlen(force=False):
        n.append(1)
        return await echt(force)
    monkeypatch.setattr(hub_catalog, "refresh", zaehlen)
    return n


GUT = {"ok": True, "providers": [{"id": "x"}]}


def test_im_leerlauf_fragt_der_takt_alle_sechs_stunden(monkeypatch):
    import hub_orders
    import scheduler
    monkeypatch.setattr(hub_orders, "stornos_offen", lambda: [])
    monkeypatch.setattr(hub_orders, "list_pending", lambda: [])
    n, uhr = _abrufe(monkeypatch, GUT), [1_000_000.0]
    monkeypatch.setattr(hub_catalog.time, "monotonic", lambda: uhr[0])
    for _ in range(24 * 4):                                                 # ein Tag im Takt von 15 Minuten
        scheduler._poll_hub_orders()
        uhr[0] += 900
    assert len(n) == 4


def test_nach_einem_fehlschlag_versucht_es_der_naechste_takt(monkeypatch):
    _hub(monkeypatch, antwort=GUT)
    assert hub_catalog.im_hintergrund_faellig(), "nach dem Start ist nichts geladen"
    asyncio.run(hub_catalog.refresh())
    assert not hub_catalog.im_hintergrund_faellig()
    _hub(monkeypatch, antwort={"ok": False, "error": "weg"})
    asyncio.run(hub_catalog.refresh(force=True))
    assert hub_catalog.im_hintergrund_faellig()


def test_der_tageslauf_holt_den_katalog_vor_der_erneuerung():
    import inspect

    import scheduler
    quelle = inspect.getsource(scheduler._run_daily)
    assert 0 < quelle.index("_katalog_vor_der_erneuerung()") < quelle.index("_check_smime_lifecycle()")
