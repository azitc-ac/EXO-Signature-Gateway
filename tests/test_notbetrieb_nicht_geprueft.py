"""Notbetrieb-Anmeldung: Was scheitert, bevor das Kennwort geprüft wurde (NichtGeprueft), zählt nicht als Fehlversuch.

Sonst sperrte ein nicht erreichbarer oder falsch eingerichteter Domänencontroller die Nutzer nach ein paar Versuchen aus, obwohl
ihr Kennwort nie geprüft wurde. Ein abgewiesenes Kennwort (AnmeldeFehler) zählt dagegen, je Name und je Quelladresse.
"""
import pytest

import notbetrieb_anmeldung as nba


@pytest.fixture
def gezaehlt(monkeypatch):
    zaehler = []
    monkeypatch.setattr(nba.login_drossel, "gesperrt", lambda s: False)
    monkeypatch.setattr(nba.login_drossel, "fehlversuch", zaehler.append)
    monkeypatch.setattr(nba, "eingerichtet", lambda: True)
    monkeypatch.setattr(nba, "_organisation", lambda b: ("1", None))
    monkeypatch.setattr(nba, "einstellungen", lambda org: {})
    import aenderungsprotokoll
    monkeypatch.setattr(aenderungsprotokoll, "buendeln", lambda *a, **k: None)
    return zaehler


@pytest.mark.parametrize("text", ["Domänencontroller nicht erreichbar.",
                                  "Die Anmeldung ist nicht richtig eingerichtet. Bitte wende dich an den Administrator."])
def test_nicht_geprueft_zaehlt_nicht(gezaehlt, monkeypatch, text):
    def scheitert(*a, **k):
        raise nba.NichtGeprueft(text)
    monkeypatch.setattr(nba, "_ldap_pruefen", scheitert)
    erg = nba.anmelden("max.mustermann@firma.example", "irgendein Kennwort", "10.99.0.7")
    assert erg == {"ok": False, "error": text}
    assert gezaehlt == []


def test_abgewiesenes_kennwort_zaehlt_je_name_und_quelle(gezaehlt, monkeypatch):
    def falsch(*a, **k):
        raise nba.AnmeldeFehler("Name oder Kennwort falsch.")
    monkeypatch.setattr(nba, "_ldap_pruefen", falsch)
    erg = nba.anmelden("max.mustermann@firma.example", "irgendein Kennwort", "10.99.0.7")
    assert not erg["ok"]
    assert gezaehlt == ["notbetrieb:max.mustermann@firma.example", "notbetrieb-ip:10.99.0.7"]
