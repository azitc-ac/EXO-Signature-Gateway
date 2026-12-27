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


# ── Start-Migrationen außerhalb der Schema-Kette ─────────────────────────────

def _waechter_alt(monkeypatch, tmp_path):
    import waechter_register as reg
    import waechter_state
    monkeypatch.setattr(waechter_state, "PFAD", tmp_path / "watchdog_state.json")
    monkeypatch.setattr(reg, "PFAD", tmp_path / "watchdog_watchers.json")
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.update({"WATCHDOG_TOKEN_HASH": "abc123", "WATCHDOG_KIND": "azure"})
    return reg


def test_waechter_uebernahme_zweimal_ergibt_einen_eintrag(monkeypatch, tmp_path):
    reg = _waechter_alt(monkeypatch, tmp_path)
    assert reg.migrieren_falls_noetig() is True
    erst = reg._laden()
    assert list(erst) == ["wd_legacy"] and erst["wd_legacy"]["token_hash"] == "abc123"
    assert reg.migrieren_falls_noetig() is False
    assert reg._laden() == erst


def test_waechter_uebernahme_nach_abbruch_zwischen_speichern_und_aufraeumen(monkeypatch, tmp_path):
    """Stirbt der Start nach dem Schreiben des Registers, aber vor dem Entfernen der Altfelder, führt der
    nächste Start nicht zu einem zweiten Eintrag."""
    reg = _waechter_alt(monkeypatch, tmp_path)
    aufrufe = []
    echt = reg._altfelder_entfernen

    def stirbt_einmal():
        aufrufe.append(1)
        if len(aufrufe) == 1:
            raise KeyboardInterrupt
        echt()
    monkeypatch.setattr(reg, "_altfelder_entfernen", stirbt_einmal)
    with pytest.raises(KeyboardInterrupt):
        reg.migrieren_falls_noetig()
    nach_abbruch = reg._laden()
    assert reg.migrieren_falls_noetig() is False
    assert reg._laden() == nach_abbruch and len(nach_abbruch) == 1
    assert len(aufrufe) == 2


def test_schluesselverschluesselung_zweimal_aendert_die_dateien_nicht_mehr(tmp_path, monkeypatch):
    import smime_store
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    slot = tmp_path / "smime" / "a@firma.example" / "certs" / "s1"
    slot.mkdir(parents=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    (slot / "key.pem").write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path / "smime")
    monkeypatch.setattr(smime_store, "schluessel_passwort", lambda: "pw-fuer-den-test")
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    assert smime_store.migrate_keys_encryption() == 1
    nach_erstem = (slot / "key.pem").read_bytes()
    assert b"ENCRYPTED" in nach_erstem
    assert smime_store.migrate_keys_encryption() == 0
    assert (slot / "key.pem").read_bytes() == nach_erstem


# ── Atomar: Migrationsergebnis und neue Version landen im selben Schreibvorgang ──

def _referenz() -> str:
    erg, _ = settings_store._run_migrations(_altstand())
    return json.dumps({k: v for k, v in erg.items()}, sort_keys=True)


def test_abbruch_zwischen_migration_und_speichern_laesst_die_datei_unberuehrt_und_v9_laeuft_einmal(
        tmp_path, monkeypatch):
    datei = tmp_path / "settings.json"
    datei.write_text(json.dumps(_altstand()))
    original = datei.read_text()
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", datei)
    monkeypatch.setattr(settings_store, "_data", {})
    echt = settings_store._save

    def bricht_ab():
        raise OSError("Platte voll")
    monkeypatch.setattr(settings_store, "_save", bricht_ab)
    with pytest.raises(OSError):
        settings_store.init()
    assert datei.read_text() == original                          # weder halbe Migration noch neue Version
    assert json.loads(original).get("_SCHEMA_VERSION") is None

    monkeypatch.setattr(settings_store, "_save", echt)            # nächster Start
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    gespeichert = json.loads(datei.read_text())
    assert gespeichert["_SCHEMA_VERSION"] == settings_store.SETTINGS_SCHEMA_VERSION
    # Ergebnis == EINE Migrationsfolge auf dem Altstand (nicht zweimal v9)
    erwartet = json.loads(_referenz())
    for k in ("MAILBOX_CONFIG", "CUSTOM_POLICIES", "UPDATE_CHANNEL", "ADDIN_BASE_URL", "RELAY_TARGETS"):
        assert gespeichert[k] == erwartet[k], k


def test_version_und_ergebnis_stehen_in_derselben_datei_nie_getrennt(tmp_path, monkeypatch):
    """Struktur: init() setzt die Versionsmarke in `_run_migrations` im selben Dict, das danach EINMAL
    atomar (tmp → replace) geschrieben wird — kein zweiter Schreibvorgang für die Marke."""
    import inspect
    quelle = inspect.getsource(settings_store._run_migrations)
    assert '_SCHEMA_VERSION"] = current' in quelle and "_save" not in quelle
    save = inspect.getsource(settings_store._save)
    assert ".replace(" in save and "chmod(0o600)" in save


def test_wiederherstellung_eines_backups_mit_aelterer_schemaversion_migriert(tmp_path, monkeypatch):
    import backup_manager as bm
    daten = tmp_path / "data"
    daten.mkdir()
    vorlagen = tmp_path / "templates"
    vorlagen.mkdir()
    monkeypatch.setattr(bm, "DATA_DIR", daten)
    monkeypatch.setattr(bm, "TEMPLATE_DIR", vorlagen)
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", daten / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    alt = _altstand()
                                                                  # Backup ohne Versionsmarke = Stand vor dem Schema
    (daten / "settings.json").write_text(json.dumps(alt))
    pfad, _name = bm.create_backup_datei("")
    inhalt = pfad.read_bytes()
    bm.backup_aufraeumen(pfad)
    # laufender Stand ist neuer und anders
    settings_store.init()
    settings_store.update({"HUB_CUSTOMER_NAME": "laufend"})
    import io
    hochgeladen = bm.upload_uebernehmen(io.BytesIO(inhalt), "")
    bm.restore_backup(hochgeladen)
    bm.backup_aufraeumen(hochgeladen)
    assert settings_store.get("_SCHEMA_VERSION") == settings_store.SETTINGS_SCHEMA_VERSION
    assert settings_store.get("HUB_CUSTOMER_NAME") != "laufend"   # wirklich der Backup-Stand
    datei = json.loads((daten / "settings.json").read_text())
    assert datei["_SCHEMA_VERSION"] == settings_store.SETTINGS_SCHEMA_VERSION
    assert "GATEWAY_EXTERNAL_URL" not in datei and datei["ADDIN_BASE_URL"] == "https://gw.firma.example"
    assert "STRIP_CLIENT_SIGS" not in datei and "STRIP_CLIENT_SIGS_DESKTOP" not in datei and datei["STRIP_CLIENT_SIGS_MOBILE"] is True
