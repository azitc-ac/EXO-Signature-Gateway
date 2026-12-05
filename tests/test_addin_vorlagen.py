"""Add-in: Beide Endpunkte (/api/addin/templates und /api/addin/signature) teilen
EINE wirksame Sicht (_addin_cfg).

Läse /signature das rohe Postfach-Feld statt der wirksamen Sicht, böte das
Add-in Vorlagen an, die der Abruf dann abweist und auf das (oft leere) Feld
zurückfällt. Die Auswahl kommt aus policies.addin_auswahl (ohne `use_policy`).
"""
from __future__ import annotations

import settings_store
import signature_engine
from webui.routen import addin


def _store(monkeypatch, mb, tp, custom=None, groups=None, **schalter):
    data = {"MAILBOX_CONFIG": mb, "TEMPLATE_POLICIES": tp,
            "CUSTOM_POLICIES": custom or [], "INTERNAL_GROUPS": groups or {}, **schalter}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: data.get(k, d))
    monkeypatch.setattr(signature_engine, "list_templates", lambda: ["default", "Kurz", "Lang"])


def test_richtlinie_gibt_die_freigabeliste(monkeypatch):
    _store(monkeypatch, {"a@x.example": {}}, {"sig": "Kurz", "addin": "*"})
    cfg = addin._addin_cfg("a@x.example")
    assert addin._addin_allowed_templates("a@x.example", cfg) == ["default", "Kurz", "Lang"]
    assert cfg["template"] == "Kurz"


def test_standard_folgt_der_eigenen_wahl_und_der_gruppe(monkeypatch):
    custom = [{"condition_type": "group", "group_name": "G", "applies_to": "sig", "template": "Lang"}]
    _store(monkeypatch, {"a@x.example": {}}, {"sig": "Kurz"}, custom, {"G": ["a@x.example"]})
    assert addin._addin_cfg("a@x.example")["template"] == "Lang"
    # Die Gruppe schreibt fest (Vorgabe) — die eigene Wahl ruht ...
    _store(monkeypatch, {"a@x.example": {"template": "default"}}, {"sig": "Kurz"},
           custom, {"G": ["a@x.example"]})
    assert addin._addin_cfg("a@x.example")["template"] == "Lang"
    # ... und gilt, wenn Gruppen-Regeln nicht festschreiben.
    _store(monkeypatch, {"a@x.example": {"template": "default"}}, {"sig": "Kurz"},
           custom, {"G": ["a@x.example"]}, RICHTLINIE_GRUPPE_FEST=False)
    assert addin._addin_cfg("a@x.example")["template"] == "default"


def test_ausnahme_nutzt_die_eigene_liste(monkeypatch):
    _store(monkeypatch, {"a@x.example": {"addin_templates": ["Lang"]}},
           {"sig": "Kurz", "addin": "*"})
    cfg = addin._addin_cfg("a@x.example")
    assert addin._addin_allowed_templates("a@x.example", cfg) == ["Kurz", "Lang"]
