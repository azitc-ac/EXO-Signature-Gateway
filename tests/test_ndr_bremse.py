"""Unzustellbarkeitsmeldungen je Absender sind begrenzt (Flut bei Schleife/Massenfehlern)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import pytest  # noqa: E402

import ndr_bremse  # noqa: E402


@pytest.fixture(autouse=True)
def _leer():
    ndr_bremse._zeiten.clear()
    yield
    ndr_bremse._zeiten.clear()


def test_grenze_je_absender_und_fenster():
    for i in range(ndr_bremse.LIMIT):
        assert ndr_bremse.erlaubt("A@Firma.example", jetzt=100.0 + i)
    assert not ndr_bremse.erlaubt("a@firma.example", jetzt=200.0), "Schreibweise darf nicht umgehen"
    assert ndr_bremse.erlaubt("b@firma.example", jetzt=200.0), "andere Absender bleiben unberührt"
    assert ndr_bremse.erlaubt("a@firma.example", jetzt=100.0 + ndr_bremse.FENSTER_S + 50), "Fenster läuft ab"


def test_speicher_ist_begrenzt(monkeypatch):
    monkeypatch.setattr(ndr_bremse, "MAX_ABSENDER", 10)
    for i in range(10):
        assert ndr_bremse.erlaubt(f"x{i}@firma.example", jetzt=1.0)
    assert not ndr_bremse.erlaubt("neu@firma.example", jetzt=2.0), "voll: keine Meldung statt unbegrenztem Wachstum"
    assert ndr_bremse.erlaubt("x1@firma.example", jetzt=2.0), "Bekannte werden weiter bedient"
    assert len(ndr_bremse._zeiten) <= 10
    assert ndr_bremse.erlaubt("neu@firma.example", jetzt=1.0 + ndr_bremse.FENSTER_S + 5), "abgelaufene räumen Platz"


def test_handler_sendet_ueber_der_grenze_keine_meldung_und_zaehlt(monkeypatch):
    import handler
    import stats
    gesendet = []
    monkeypatch.setattr(ndr_bremse, "LIMIT", 2)
    import intern
    monkeypatch.setattr(intern, "_postfaecher", lambda: {"max@firma.example"})
    monkeypatch.setattr(intern, "_domaenen", lambda: {"firma.example"})
    import reinject
    monkeypatch.setattr(reinject, "umgeleitet", lambda: True)
    monkeypatch.setattr(reinject, "send", lambda *a, **k: gesendet.append(a))
    vorher = stats.get().get("ndr_unterdrueckt", 0)
    for _ in range(5):
        handler._send_ndr("max@firma.example", ["x@extern.example"])
    assert len(gesendet) == 2, "genau LIMIT Meldungen, der Rest unterdrückt"
    assert stats.get().get("ndr_unterdrueckt", 0) - vorher == 3


def _ndr_fixture(monkeypatch, postfaecher, domaenen):
    import handler
    import intern
    import reinject
    gesendet = []
    monkeypatch.setattr(intern, "_postfaecher", lambda: set(postfaecher))
    monkeypatch.setattr(intern, "_domaenen", lambda: set(domaenen))
    monkeypatch.setattr(reinject, "umgeleitet", lambda: True)
    monkeypatch.setattr(reinject, "send", lambda *a, **k: gesendet.append(a))
    return handler, gesendet


def test_meldung_nur_an_absender_der_eigenen_domaenen(monkeypatch):
    import stats
    handler, gesendet = _ndr_fixture(monkeypatch, {"max@firma.example"}, {"firma.example"})
    vorher = stats.get().get("ndr_extern_unterdrueckt", 0)
    handler._send_ndr("max@firma.example", ["x@extern.example"])
    handler._send_ndr("kollegin@firma.example", ["x@extern.example"])
    handler._send_ndr("gefaelscht@fremd.example", ["x@extern.example"])
    assert [a[0] for a in gesendet] == ["max@firma.example", "kollegin@firma.example"]
    assert stats.get().get("ndr_extern_unterdrueckt", 0) - vorher == 1


def test_ohne_bekannte_domaenen_keine_meldung_an_unbekannte_absender(monkeypatch):
    """Vor der Ersteinrichtung (weder Postfächer noch Domänen bekannt) lässt sich „intern“ nicht belegen: keine
    Meldung an den Absender — er kann gefälscht sein (Rückstreuung)."""
    import stats
    handler, gesendet = _ndr_fixture(monkeypatch, set(), set())
    vorher = stats.get().get("ndr_extern_unterdrueckt", 0)
    handler._send_ndr("max@firma.example", ["x@extern.example"])
    assert gesendet == []
    assert stats.get().get("ndr_extern_unterdrueckt", 0) - vorher == 1


def test_ohne_bekannte_domaenen_bekommt_ein_konfiguriertes_postfach_die_meldung(monkeypatch):
    import settings_store
    handler, gesendet = _ndr_fixture(monkeypatch, set(), set())
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw:
                        {"g1": {"sig": True, "primary": "max@firma.example"}} if k == "MAILBOX_CONFIG"
                        else echt(k, *a, **kw))
    handler._send_ndr("max@firma.example", ["x@extern.example"])
    assert len(gesendet) == 1


def test_konfiguriertes_postfach_ohne_bekannte_domaene_gilt_als_eigen(monkeypatch):
    """Ein Postfach aus der Postfachliste ist nie „extern“ — auch wenn Domänen/Zwischenspeicher fehlen."""
    import settings_store
    handler, gesendet = _ndr_fixture(monkeypatch, set(), {"andere.example"})
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw:
                        {"g1": {"sig": True, "primary": "max@firma.example"}} if k == "MAILBOX_CONFIG"
                        else echt(k, *a, **kw))
    handler._send_ndr("max@firma.example", ["x@extern.example"])
    assert len(gesendet) == 1
