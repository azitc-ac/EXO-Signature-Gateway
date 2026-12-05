"""Add-in-Auswahl je Gruppe.

Mehrere Firmen mit eigenem Markenauftritt in einem Tenant: Je Gruppe sollen im
Knopf-Add-in nur die passenden Vorlagen wählbar sein — nicht nur je Postfach
oder global.

Regeln: Gruppen-Regel `applies_to: "addin"` mit Namensliste oder "*". Mehrere
passende Gruppen → Vereinigung. Keine passende → globale Freigabe. Die
Standardvorlage des Postfachs bleibt immer wählbar.
"""
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

import policies  # noqa: E402

VORLAGEN = ["default", "FirmaA", "FirmaA-kurz", "FirmaB", "FirmaC"]


@pytest.fixture
def stand(monkeypatch):
    werte = {
        "MAILBOX_CONFIG": {"anna@a.example": {"sig": True}, "bert@b.example": {"sig": True},
                           "chris@x.example": {"sig": True}, "dora@x.example": {"sig": True}},
        "TEMPLATE_POLICIES": {"sig": "default", "addin": "*"},
        "CUSTOM_POLICIES": [
            {"condition_type": "group", "group_name": "Firma A", "applies_to": "addin",
             "template": ["FirmaA", "FirmaA-kurz"]},
            {"condition_type": "group", "group_name": "Firma B", "applies_to": "addin",
             "template": ["FirmaB"]},
            {"condition_type": "group", "group_name": "Firma B", "applies_to": "sig",
             "template": "FirmaB"},
            {"condition_type": "group", "group_name": "Admins", "applies_to": "addin",
             "template": "*"},
        ],
    }
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    import gruppen
    monkeypatch.setattr(gruppen, "interne_gruppen", lambda: {
        "Firma A": ["anna@a.example", "chris@x.example"], "Firma B": ["bert@b.example", "chris@x.example"],
        "Admins": ["dora@x.example"]})
    import mailbox_match
    monkeypatch.setattr(mailbox_match, "match_sender_key", lambda cfg, s: s if s in cfg else None)
    monkeypatch.setattr(mailbox_match, "match_sender",
                        lambda cfg, s: cfg.get(s) or {})
    import signature_engine
    monkeypatch.setattr(signature_engine, "list_templates", lambda: list(VORLAGEN))
    return werte


def test_eine_gruppe(stand):
    assert policies.addin_freigabe("anna@a.example") == ["FirmaA", "FirmaA-kurz"]


def test_mehrere_gruppen_ergeben_die_vereinigung(stand):
    assert policies.addin_freigabe("chris@x.example") == ["FirmaA", "FirmaA-kurz", "FirmaB"]


def test_alle(stand):
    assert policies.addin_freigabe("dora@x.example") == "*"


def test_ohne_gruppenregel_keine_aussage(stand):
    stand["MAILBOX_CONFIG"]["erik@x.example"] = {"sig": True}
    assert policies.addin_freigabe("erik@x.example") is None
    stand["CUSTOM_POLICIES"] = []
    assert policies.addin_freigabe("anna@a.example") is None


def test_einzelwert_regeln_unberuehrt(stand):
    """Die Add-in-Regel darf die Standardsignatur je Gruppe nicht verdrängen."""
    assert policies.standards("bert@b.example")["sig"] == "FirmaB"
    assert policies.standards("anna@a.example")["sig"] == "default"


def _im_addin(email):
    from webui.routen import addin
    cfg = addin._addin_cfg(email)
    return addin._addin_allowed_templates(email, cfg)


def test_addin_zeigt_die_gruppenauswahl_und_den_standard(stand):
    assert _im_addin("anna@a.example") == ["default", "FirmaA", "FirmaA-kurz"]
    assert _im_addin("bert@b.example") == ["FirmaB"], "Standard der Gruppe ist schon dabei"
    # chris ist auch in „Firma B“ → Standardsignatur FirmaB, steht schon in der Liste
    assert _im_addin("chris@x.example") == ["FirmaA", "FirmaA-kurz", "FirmaB"]


def test_ohne_gruppe_gilt_die_globale_freigabe(stand):
    stand["MAILBOX_CONFIG"]["erik@x.example"] = {"sig": True}
    assert _im_addin("erik@x.example") == VORLAGEN


def test_eigene_liste_ruht_unter_der_gruppe_und_gilt_ohne_festschreiben(stand):
    """Die Gruppen-Regel schreibt die Add-in-Auswahl fest (wie jede
    Vorlage); die eigene Liste gilt nur, wenn Gruppen-Regeln nicht festschreiben."""
    stand["MAILBOX_CONFIG"]["anna@a.example"] = {"sig": True, "addin_templates": ["FirmaC"]}
    assert _im_addin("anna@a.example") == ["default", "FirmaA", "FirmaA-kurz"]
    stand["RICHTLINIE_GRUPPE_FEST"] = False
    assert _im_addin("anna@a.example") == ["default", "FirmaC"]


def test_typerkennung_mit_liste_und_alle(stand):
    import vorlagen_typ
    arten = vorlagen_typ.zuweisungen_nach_art()
    assert "*" not in arten, "„Alle“ ist kein Vorlagenname"
    assert arten.get("FirmaA-kurz") == {"signatur"}


def test_umbenennen_erreicht_die_liste(stand, monkeypatch):
    from webui.routen import vorlagen
    gespeichert = {}
    import settings_store
    monkeypatch.setattr(settings_store, "update", lambda d: gespeichert.update(d))
    vorlagen._vorlagenverweise_umbenennen("FirmaA", "FirmaA-neu")
    # Gespeichert wird das Regelformat {vorlagen: {slot: wert}}.
    assert gespeichert["CUSTOM_POLICIES"][0]["vorlagen"]["addin"] == ["FirmaA-neu", "FirmaA-kurz"]
