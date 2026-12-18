"""Private Mails (#privat) entfallen in einer späteren Fassung: Die Aufgabe und der Hinweis erscheinen NUR bei
bestehender Einrichtung; die Funktion bleibt bis dahin unverändert."""
from __future__ import annotations

import abnahme
import aufgaben
import policies
import settings_store


def _setzen(monkeypatch, **werte):
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte[k] if k in werte else echt(k, d))


def test_ohne_einrichtung_keine_aufgabe(monkeypatch):
    _setzen(monkeypatch, PRIVAT_SIG_AKTIV=False, PRIVAT_SIGNATUREN={})
    assert not policies.privat_altstand()
    assert abnahme._privat_entfaellt()["zustand"] == abnahme.ENTFAELLT


def test_altstand_schalter_oder_zuordnung_macht_die_aufgabe_offen(monkeypatch):
    for werte in ({"PRIVAT_SIG_AKTIV": True, "PRIVAT_SIGNATUREN": {"max@firma.example": "privat"}},
                  {"PRIVAT_SIG_AKTIV": True, "PRIVAT_SIGNATUREN": {}},
                  {"PRIVAT_SIG_AKTIV": False, "PRIVAT_SIGNATUREN": {"max@firma.example": "privat"}}):
        _setzen(monkeypatch, **werte)
        p = abnahme._privat_entfaellt()
        assert p["zustand"] == abnahme.OFFEN and abnahme.PRIVAT_ENTFAELLT_AB in p["befund"], werte
        assert "ausschalten" in p["zu_tun"]


def test_aufgabe_ist_eingetragen_und_nicht_dringend():
    a = next(x for x in aufgaben.AUFGABEN if x.kennung == "privat-entfaellt")
    assert a.pruefung == abnahme._privat_entfaellt and not a.dringend and a.seit


def test_funktion_bleibt_unveraendert(monkeypatch):
    """Stufe der Ankündigung: Die private Signatur wird weiter vergeben (kein stiller Funktionsverlust)."""
    _setzen(monkeypatch, PRIVAT_SIG_AKTIV=True, PRIVAT_SIGNATUREN={"max@firma.example": "privat"})
    assert policies.privat_vorlage("Max@Firma.example") == "privat"
    _setzen(monkeypatch, PRIVAT_SIG_AKTIV=False, PRIVAT_SIGNATUREN={"max@firma.example": "privat"})
    assert policies.privat_vorlage("max@firma.example") == ""

