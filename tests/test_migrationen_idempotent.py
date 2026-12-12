"""Migrationen dürfen mehrfach laufen: ein Altstand, der zweimal (Wiederherstellung, abgebrochener Start,
Rückspielen einer älteren Datei) durch die Kette geht, endet im selben Zustand wie nach einem Lauf."""
import copy
import json

import pytest

import settings_store


def _altstand() -> dict:
    """Ein Stand aus der Zeit vor dem Schema (Version 0), mit allem, was die Migrationen anfassen."""
    return {
        "GATEWAY_EXTERNAL_URL": "https://gw.firma.example/",
        "STRIP_CLIENT_SIGS": True,
        "TENANT_ID": "00000000-0000-0000-0000-000000000001",
        "OOO_ENABLED": True,
        "RELAY_TARGETS": {"z1": {"host": "mail.firma.example"}, "z2": {"host": "x.firma.example", "tls_pruefen": True}},
        "MAILBOX_CONFIG": {
            "a@firma.example": {"use_policy": False, "sig": True},
            "b@firma.example": {"use_policy": True, "template": "alt", "oof_template": "x"},
            "c@firma.example": {"sig": True},
        },
        "CUSTOM_POLICIES": [
            {"group_name": "Vertrieb", "applies_to": "signature", "template": "vertrieb"},
            {"group_name": "Vertrieb", "applies_to": "oof", "template": "abwesend"},
            {"group_name": "Leitung", "applies_to": "banner", "template": "banner1"},
        ],
        "INTERNAL_GROUPS": {"Vertrieb": ["a@firma.example"], "Leitung": ["b@firma.example"]},
    }


def test_kette_zweimal_ergibt_denselben_stand():
    erst, geaendert = settings_store._run_migrations(_altstand())
    assert geaendert and erst["_SCHEMA_VERSION"] == settings_store.SETTINGS_SCHEMA_VERSION
    zweit, nochmal = settings_store._run_migrations(copy.deepcopy(erst))
    assert nochmal is False
    assert json.dumps(zweit, sort_keys=True) == json.dumps(erst, sort_keys=True)


# v9 ist ausdrücklich NUR über die Versionsmarke schützbar: Ein Postfach ohne `use_policy` heißt NACH der
# Umstellung „folgt der Richtlinie“ (Wahl-Felder entfallen), VOR ihr „Vorgabe“ — dieselbe Eingabe, andere
# Bedeutung. Darum schützt hier allein `_SCHEMA_VERSION` (test_kette_zweimal…, test_init_mit_bereits…).
_NUR_UEBER_MARKE = {9}


@pytest.mark.parametrize("ziel,fn", [m for m in settings_store._MIGRATIONS if m[0] not in _NUR_UEBER_MARKE],
                         ids=[f"v{v}" for v, _ in settings_store._MIGRATIONS if v not in _NUR_UEBER_MARKE])
def test_jede_migration_ist_auf_ihrem_ergebnis_wirkungslos(ziel, fn):
    """Jede Stufe einzeln: auf ihr eigenes Ergebnis angewandt ändert sie nichts mehr — auch wenn die
    Versionsmarke beim Rückspielen verloren ginge."""
    data = _altstand()
    for v, f in settings_store._MIGRATIONS:
        if v >= ziel:
            break
        data = f(data)
    eins = fn(copy.deepcopy(data))
    zwei = fn(copy.deepcopy(eins))
    assert json.dumps(zwei, sort_keys=True) == json.dumps(eins, sort_keys=True), f"v{ziel} nicht idempotent"


def test_init_mit_bereits_migrierter_datei_schreibt_nichts_neu(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    (tmp_path / "settings.json").write_text(json.dumps(_altstand()))
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    nach_erstem = (tmp_path / "settings.json").read_text()
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    assert (tmp_path / "settings.json").read_text() == nach_erstem
