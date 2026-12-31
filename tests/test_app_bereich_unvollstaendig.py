"""Zugriffsbeschränkung der App: Lässt sich ein Teil der Postfachliste nicht ermitteln (Notbetrieb, Sende-Identitäten),
wird in Exchange NICHTS geändert. Eine verkürzte Liste nähme Postfächer aus der Gruppe, und Exchange sperrte den Zugriff
darauf. Der Grund steht in Karte, Abnahme und Aufgabe; der erste vollständige Lauf gleicht wieder ab."""
from __future__ import annotations

import pytest

import abnahme
import app_bereich as ab
import settings_store
import setup_wizard

A, B, N, S = "a@firma.example", "b@firma.example", "notfall@firma.example", "info@firma.example"


@pytest.fixture
def welt(monkeypatch):
    w = {"werte": {"APP_ACCESS_POLICY_ENABLED": True, "NOTBETRIEB_AKTIV": True,
                   "MAILBOX_CONFIG": {A: {"email": A, "verarbeiten": True}, B: {"email": B, "verarbeiten": True}}},
         "nb": [("k", N)], "si": [{"adresse": S}], "laeufe": []}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: w["werte"].get(k, d))
    monkeypatch.setattr(settings_store, "update", w["werte"].update)
    monkeypatch.setattr(settings_store, "force_update", w["werte"].update)
    import exo_mailboxes
    import notbetrieb
    import sende_identitaeten
    monkeypatch.setattr(exo_mailboxes, "hauptadresse", lambda a: a)

    def nb():
        if isinstance(w["nb"], Exception):
            raise w["nb"]
        return w["nb"]

    def si():
        if isinstance(w["si"], Exception):
            raise w["si"]
        return w["si"]
    monkeypatch.setattr(notbetrieb, "_postfaecher", nb)
    monkeypatch.setattr(sende_identitaeten, "liste", si)

    def lauf(app_id, tenant, members, entfernen=False):
        w["laeufe"].append((list(members), entfernen))
        ab.merken(True, "[STAND]" + __import__("json").dumps(
            {"policy": not entfernen, "rbac": list(ab.ROLLEN), "mitglieder": list(members)}), members)
        return {"ok": True, "output": ""}
    monkeypatch.setattr(setup_wizard, "_app_bereich_lauf", lauf)
    return w


def test_vollstaendig_enthaelt_alle_teile(welt):
    soll = setup_wizard._app_scope_adressen()
    assert {A, B, N, S} <= set(soll)


@pytest.mark.parametrize("teil, wort", [("nb", "Ausfallschutzes"), ("si", "Sende-Identitäten")], ids=["nb", "si"])
def test_teilfehler_aendert_nichts_und_nennt_den_grund(welt, teil, wort):
    setup_wizard.run_app_access_policy_sync("app", "firma.example")      # erster, vollständiger Lauf
    assert welt["laeufe"][-1][0] == sorted({A, B, N, S})
    vorher = list(ab.stand()["mitglieder"])
    welt[teil] = RuntimeError("Kopie gesperrt")
    # Schon vor dem nächsten Lauf (Stand noch „ok“) nennt die Karte den Grund, statt „eingeschränkt“ zu melden.
    zustand, befund, _ = ab.bewerten()
    assert zustand == "offen" and wort in befund
    r = setup_wizard.run_app_access_policy_sync("app", "firma.example")
    assert not r["ok"] and wort in r["output"]
    assert len(welt["laeufe"]) == 1                                         # kein Skriptlauf: Exchange unverändert
    assert ab.stand()["mitglieder"] == vorher
    zustand, befund, _ = ab.bewerten()
    assert zustand == "offen" and wort in befund
    p = abnahme._app_bereich()
    assert p["zustand"] == abnahme.OFFEN and wort in p["befund"]
    assert ab.fehlend() == []                                               # kein Fehlalarm aus der verkürzten Liste
    assert ab.karte()["anzahl"] == 4
    assert ab.faellig(jetzt=ab.stand()["zeit"] + ab.WIEDERHOLEN_S + 1)
    # Einschalten mit unvollständiger Liste: verweigert, Schalter bleibt, wie er war.
    welt["werte"]["APP_ACCESS_POLICY_ENABLED"] = False
    r = ab.schalten(True)
    assert not r["ok"] and wort in r["text"] and welt["werte"]["APP_ACCESS_POLICY_ENABLED"] is False
    # Der erste gute Lauf gleicht wieder vollständig ab.
    welt["werte"]["APP_ACCESS_POLICY_ENABLED"] = True
    welt[teil] = [("k", N)] if teil == "nb" else [{"adresse": S}]
    assert setup_wizard.run_app_access_policy_sync("app", "firma.example")["ok"]
    assert welt["laeufe"][-1][0] == sorted({A, B, N, S}) and ab.bewerten()[0] == "ok"


def test_aufheben_geht_auch_mit_unvollstaendiger_liste(welt):
    welt["nb"] = RuntimeError("Kopie gesperrt")
    welt["werte"]["CLIENT_ID"], welt["werte"]["TENANT_DOMAIN"] = "app", "firma.example"
    r = setup_wizard.run_app_access_policy_entfernen()
    assert r["ok"] and welt["laeufe"][-1][1] is True

