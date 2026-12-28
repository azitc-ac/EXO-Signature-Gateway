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
    get = starten(_SCHEMA_VERSION=13, TENANT_ID="t", **alt)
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


BESTAND = {"TENANT_ID": "t", "SETUP_COMPLETE": True}


@pytest.mark.parametrize("inhalt, gateway", [
    ({**BESTAND, "_SCHEMA_VERSION": 13}, True),                                      # Datei aus der Zeit vor dem Schalter
    ({**BESTAND}, True),
    ({"CLIENT_ID": "c", "_SCHEMA_VERSION": 14}, True),
    ({**BESTAND, "_SCHEMA_VERSION": 14, "BAUSTEIN_SIG_GATEWAY": True}, True),
    ({**BESTAND, "_SCHEMA_VERSION": 14, "BAUSTEIN_SIG_GATEWAY": False}, False),      # eigene Wahl
    ({"_SCHEMA_VERSION": 14, "BAUSTEIN_SIG_GATEWAY": True}, False),                  # gestartet, aber nie eingerichtet
    ({**BESTAND, "_SCHEMA_VERSION": 15}, False)])                                    # nach der neuen Vorgabe eingerichtet
def test_signatur_vom_gateway_bleibt_bei_bestandsanlagen(starten, inhalt, gateway):
    get = starten(**inhalt)
    assert get("BAUSTEIN_SIG_GATEWAY") is gateway
    assert get("BAUSTEIN_BANNER_GATEWAY") is True and get("BAUSTEIN_SIG_ADDIN") is True


def test_interne_signatur_aus_alter_datei_ohne_schalter(starten):
    """v13→v14 fragt die normale Signatur; ohne die alte Vorgabe ginge die interne verloren."""
    get = starten(**BESTAND, _SCHEMA_VERSION=13, SIGN_INTERNAL_ONLY_MAIL=True)
    assert get("BAUSTEIN_INTERN_GATEWAY") is True


def test_neue_installation_ohne_datei(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    import policies
    assert {b: policies.baustein_quelle(b) for b in policies.BAUSTEINE} == {
        "sig": (True, False), "intern": (True, False), "banner": (False, True), "disclaimer": (False, True)}


def test_bestandsanlage_nur_aus_der_umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init({"TENANT_ID": "t", "CLIENT_ID": "c"})
    assert settings_store.get("BAUSTEIN_SIG_GATEWAY") is True


def test_import_eines_exports_ohne_den_schalter(tmp_path, monkeypatch):
    from starlette.testclient import TestClient
    from webui import deps
    from webui.app import app
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    monkeypatch.setitem(app.dependency_overrides, deps._require_admin, lambda: "a")
    import config
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path / "templates"))

    def einspielen(*zeilen):
        x = "<exo-signature-config>" + "".join(f'<setting key="{k}" value="{v}"{t}/>' for k, v, t in zeilen) + "</exo-signature-config>"
        r = TestClient(app).post("/api/config/import", files={"xml_file": ("k.xml", x)})
        assert r.status_code == 200, r.text
        return settings_store.get("BAUSTEIN_SIG_GATEWAY")
    assert einspielen(("LOG_LEVEL", "INFO", "")) is False                         # keine Anlage, nur einzelne Werte
    assert einspielen(("TENANT_ID", "t", "")) is True
    assert einspielen(("TENANT_ID", "t", ""), ("BAUSTEIN_SIG_GATEWAY", "false", ' type="bool"')) is False
