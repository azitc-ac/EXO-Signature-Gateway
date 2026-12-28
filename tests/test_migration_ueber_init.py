"""Migrationen so, wie sie beim Start laufen: init() legt die Vorgaben unter die Datei und wandelt erst dann um.

Eine Migration, die „fehlt der neue Schlüssel?“ fragt (setdefault, `not in data`), tut dort nichts. Der alte Schlüssel wird
trotzdem gelöscht und der neue Stand gespeichert: Die Einstellung ist still verloren.
"""
import ast
import inspect
import json

import pytest

import settings_store


@pytest.fixture
def starten(tmp_path, monkeypatch):
    datei = tmp_path / "settings.json"
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", datei)
    monkeypatch.setattr(settings_store, "_data", {})

    def los(**inhalt):
        datei.write_text(json.dumps(inhalt))
        settings_store.init()
        gespeichert = json.loads(datei.read_text())
        settings_store.init()                                  # zweiter Start: bleibt es dabei?
        assert gespeichert["_SCHEMA_VERSION"] == settings_store.SETTINGS_SCHEMA_VERSION
        return settings_store.get
    return los


@pytest.mark.parametrize("alt, gateway, addin", [
    ({}, False, True),
    ({"INTERN_OHNE_ADDIN": True}, True, True),
    ({"INTERN_OHNE_ADDIN": False}, False, True),
    ({"SIGN_INTERNAL_ONLY_MAIL": True}, True, True),
    ({"SIGN_INTERNAL_ONLY_MAIL": True, "BAUSTEIN_SIG_GATEWAY": False}, False, True),
    ({"BAUSTEIN_SIG_ADDIN": False}, False, False)])
def test_interne_signatur_aus_schema_13(starten, alt, gateway, addin):
    get = starten(_SCHEMA_VERSION=13, **alt)
    assert (get("BAUSTEIN_INTERN_GATEWAY"), get("BAUSTEIN_INTERN_ADDIN")) == (gateway, addin)


def test_keine_migration_fragt_ob_ein_schluessel_mit_vorgabe_fehlt():
    funde = []
    for _ziel, fn in settings_store._MIGRATIONS:
        for n in ast.walk(ast.parse(inspect.getsource(fn))):
            schluessel = None
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "setdefault" \
                    and getattr(n.func.value, "id", "") == "data":
                schluessel = n.args[0]
            elif isinstance(n, ast.Compare) and isinstance(n.ops[0], (ast.In, ast.NotIn)) and getattr(n.comparators[0], "id", "") == "data":
                schluessel = n.left
            if schluessel is not None and getattr(schluessel, "value", None) in (*settings_store.DEFAULTS, None):
                funde.append((fn.__name__, ast.unparse(n)))
    assert not funde, f"wirkt beim Start nie, die Vorgabe liegt schon darunter: {funde}"
