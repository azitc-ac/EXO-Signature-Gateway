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


# ── Import eines Exports: derselbe Weg wie beim Start ────────────────────────

@pytest.fixture
def einspielen(tmp_path, monkeypatch):
    from starlette.testclient import TestClient
    from xml.sax.saxutils import quoteattr

    import config
    from webui import deps
    from webui.app import app
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path / "templates"))
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    monkeypatch.setitem(app.dependency_overrides, deps._require_admin, lambda: "a")
    c = TestClient(app)

    def los(kopf: str, **werte):
        """Schreibt die Datei wie der Export und spielt sie ein; Rückgabe: Warnung."""
        zeilen = "".join(f"<setting key={quoteattr(k)} value={quoteattr(json.dumps(v) if not isinstance(v, str) else v)}"
                         + (' type="bool"' if isinstance(v, bool) else ' type="json"' if isinstance(v, (dict, list)) else "") + "/>"
                         for k, v in werte.items())
        r = c.post("/api/config/import", files={"xml_file": ("k.xml", f"<exo-signature-config {kopf}>{zeilen}</exo-signature-config>")})
        assert r.status_code == 200, r.text
        return r.json()["warnung"]
    los.client = c
    return los


def test_alter_export_wird_wie_beim_start_umgestellt(einspielen):
    get = settings_store.get
    assert einspielen('version="1.16.0"', TENANT_ID="t", INTERN_OHNE_ADDIN=True, SMIME_TAG_UNBESTAETIGT="Signatur nicht bestätigt",
                      CERT_RENEWAL_THRESHOLDS=[30, 21, 7]) == ""
    assert get("BAUSTEIN_SIG_GATEWAY") is True, "Vorgabe der alten Fassung"
    assert get("BAUSTEIN_INTERN_GATEWAY") is True, "v13→v14"
    assert get("SMIME_TAG_UNBESTAETIGT") == settings_store.DEFAULTS["SMIME_TAG_UNBESTAETIGT"], "v11→v12"
    assert get("CERT_ORDER_DAYS") == 21, "v12→v13"
    assert "INTERN_OHNE_ADDIN" not in settings_store._data and "CERT_RENEWAL_THRESHOLDS" not in settings_store._data
    assert settings_store._data["_SCHEMA_VERSION"] == settings_store.SETTINGS_SCHEMA_VERSION


def test_import_gleich_dem_start_mit_derselben_datei(einspielen, tmp_path, monkeypatch):
    """Beide Wege, dieselben Werte: Was sich unterscheidet, hätte einer der beiden verloren."""
    werte = {"TENANT_ID": "t", "SETUP_COMPLETE": True, "INTERN_OHNE_ADDIN": False, "SIGN_INTERNAL_ONLY_MAIL": True, "UPDATE_CHANNEL": "nightly",
             "MAILBOX_CONFIG": {"a@firma.at": {"sig": True, "use_policy": False, "banner_template": "B"}},
             "CUSTOM_POLICIES": [{"group_name": "V", "applies_to": "sig", "template": "X"}], "INTERNAL_GROUPS": {"V": ["a@firma.at"]}}
    einspielen('version="1.12.80"', **werte)                                          # Schema 7
    ueber_import = {k: settings_store.get(k) for k in settings_store.DEFAULTS}
    datei = tmp_path / "start.json"
    datei.write_text(json.dumps({**werte, "_SCHEMA_VERSION": 7}))
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", datei)
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    assert {k: (v, settings_store.get(k)) for k, v in ueber_import.items() if v != settings_store.get(k)} == {}


def test_eigene_wahl_und_nicht_genannte_werte_bleiben(einspielen):
    settings_store.update({"LOG_LEVEL": "DEBUG"})
    assert einspielen('version="1.17.200"', TENANT_ID="t", BAUSTEIN_SIG_GATEWAY=False) == ""
    assert settings_store.get("BAUSTEIN_SIG_GATEWAY") is False and settings_store.get("LOG_LEVEL") == "DEBUG"


@pytest.mark.parametrize("kopf, teil", [("", "nennt nicht"), ('version="abc"', "nennt nicht"), ('version="1.17.0" schema="x"', "nennt nicht"),
                                        ('version="2.0.0" schema="999"', "neueren Fassung")])
def test_unbekannter_oder_neuerer_stand_warnt_und_stellt_nichts_um(einspielen, kopf, teil):
    assert teil in einspielen(kopf, TENANT_ID="t", INTERN_OHNE_ADDIN=True, BAUSTEIN_SIG_GATEWAY=True, GIBT_ES_NICHT="x")
    assert settings_store.get("BAUSTEIN_SIG_GATEWAY") is True and settings_store.get("BAUSTEIN_INTERN_GATEWAY") is False
    assert "GIBT_ES_NICHT" not in settings_store._data and "INTERN_OHNE_ADDIN" not in settings_store._data


def test_ohne_stand_gilt_fuer_fehlendes_die_fruehere_vorgabe(einspielen):
    einspielen("", TENANT_ID="t")
    assert settings_store.get("BAUSTEIN_SIG_GATEWAY") is True


def test_geheimnisse_kommen_auch_ueber_migrationen_nicht_herein(einspielen):
    einspielen('version="1.16.0"', TENANT_ID="t", CLIENT_SECRET="untergeschoben")
    assert settings_store.get("CLIENT_SECRET") != "untergeschoben"


def test_export_nennt_seinen_stand_und_kommt_unveraendert_zurueck(einspielen):
    import xml.etree.ElementTree as ET
    settings_store.update({"TENANT_ID": "t", "SETUP_COMPLETE": True, "BAUSTEIN_SIG_GATEWAY": False, "CERT_ORDER_DAYS": 20})
    vorher = {k: settings_store.get(k) for k in settings_store.DEFAULTS}
    xml = einspielen.client.get("/api/config/export").text
    assert ET.fromstring(xml).get("schema") == str(settings_store.SETTINGS_SCHEMA_VERSION)
    r = einspielen.client.post("/api/config/import", files={"xml_file": ("k.xml", xml)})
    assert r.json()["warnung"] == ""
    assert {k: (v, settings_store.get(k)) for k, v in vorher.items() if (v or "") != (settings_store.get(k) or "")} == {}


@pytest.mark.parametrize("fassung, stand", [("1.4.354", 0), ("1.4.355", 1), ("1.12.98", 8), ("1.12.99", 9), ("1.16.0", 9), ("1.17.182", 13),
                                            ("1.17.225", 13), ("1.17", None), ("", None), ("v1.17.0", None)])
def test_stand_aus_der_programmfassung(fassung, stand):
    assert settings_store.schema_eines_exports("", fassung) == stand
