"""Werte, die mehrere Stellen ändern, werden nur über `settings_store.aendern()` geschrieben.

`get()` + `update()` überschreibt, was ein anderer Faden dazwischen geschrieben hat (Lost Update).
Gleichzeitige Schreiber dürfen sich nie gegenseitig löschen; und kein Code darf diese Schlüssel
auf dem alten Weg schreiben (Strukturtest: ein neuer Schreibweg fällt sofort auf).
"""
import ast
import threading
import time
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"
from settings_store import NUR_AENDERN   # Schlüssel mit mehreren Schreibern: Schreiben NUR über aendern()


@pytest.fixture
def speicher(tmp_path, monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    # Verzögerung zwischen „lesen“ und „schreiben“ — vergrößert das Zeitfenster eines Lost Update
    echt = settings_store.update

    def langsam(patch):
        time.sleep(0.0005)
        echt(patch)
    monkeypatch.setattr(settings_store, "update", langsam)
    # Vormerkungen des Sammellaufs gehören dem Test allein: Modulzustand leeren, eigene Anhängedatei.
    import sammelbestellung
    monkeypatch.setattr(sammelbestellung, "_festhalten_journal", lambda: tmp_path / "sammel_festhalten.jsonl")
    sammelbestellung._festhalten_offen.clear()
    return settings_store


def _parallel(aufgaben):
    faeden = [threading.Thread(target=a) for a in aufgaben]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()


def test_gleichzeitige_schreiber_auf_ca_config_verlieren_nichts(speicher):
    import erneuerung_vorankuendigung  # noqa: F401  (Schreiber 3 wird über sein Token geprüft)
    import sammelbestellung
    adressen = [f"p{i:05d}@firma.example" for i in range(24)]

    def festhalten(a):
        def _f():
            sammelbestellung._automatisch_erneuern(a, "anbieter_a")
            sammelbestellung._festhalten_schreiben()       # gepuffert: hier sofort, wie am Ende eines Laufs
        return _f

    def abwaehlen(a):
        def _f():
            def _fn(cfg):
                e = dict(cfg.get(a) or {})
                e["auto_renew"] = False
                cfg[a] = e
            speicher.aendern("CA_USER_CONFIG", _fn, nur_bei_aenderung=False)
        return _f
    _parallel([festhalten(a) for a in adressen[:12]] + [abwaehlen(a) for a in adressen[12:]])
    cfg = speicher.get("CA_USER_CONFIG")
    assert set(cfg) == set(adressen), f"{len(adressen) - len(cfg)} Einträge verloren gegangen"
    assert all(cfg[a]["backend"] == "anbieter_a" for a in adressen[:12])
    assert all(cfg[a]["auto_renew"] is False for a in adressen[12:])


def _schreiber_dieses_schluessels():
    """(Datei, Zeile, Methode) aller `settings_store.<update|force_update>(…)` mit einem der Schlüssel."""
    treffer = []
    for f in sorted(APP.rglob("*.py")):
        if f.name == "settings_store.py":
            continue
        baum = ast.parse(f.read_text(encoding="utf-8"))
        for n in ast.walk(baum):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and n.func.attr in ("update", "force_update")
                    and isinstance(n.func.value, ast.Name) and n.func.value.id == "settings_store"
                    and n.args and isinstance(n.args[0], ast.Dict)):
                for k in n.args[0].keys:
                    if isinstance(k, ast.Constant) and k.value in NUR_AENDERN:
                        treffer.append((f.relative_to(APP).as_posix(), n.lineno, k.value))
    return treffer


def test_kein_schreiber_umgeht_aendern():
    assert _schreiber_dieses_schluessels() == [], (
        "Diese Schlüssel haben mehrere Schreiber und werden nur über settings_store.aendern() geschrieben: "
        f"{_schreiber_dieses_schluessels()}")


def test_gleichzeitige_aenderungen_der_admin_liste_verlieren_nichts(speicher):
    """Hinzufügen, Rolle ändern, Anmelde-Abgleich und Entfernen laufen gleichzeitig: Ein Entzug wird nicht
    von einem Abgleich wieder eingesetzt, ein Hinzufügen nicht von einem anderen überschrieben."""
    import sso
    speicher.aendern("ADMIN_USERS", lambda _a: [{"upn": "chef@firma.example", "role": "admin"},
                                                {"upn": "weg@firma.example", "role": "editor"},
                                                {"upn": "abgleich@firma.example", "role": "editor"}],
                     nur_bei_aenderung=False)
    neue = [f"p{i:05d}@firma.example" for i in range(20)]

    def hinzu(upn):
        return lambda: sso.aendern(lambda users: users.append({"upn": upn, "role": "editor"}))

    def entfernen():
        sso.aendern(lambda users: [e for e in users if e["upn"] != "weg@firma.example"])

    def abgleich():
        for _ in range(20):
            def _fn(users):
                for e in users:
                    if e["upn"] == "abgleich@firma.example":
                        e["id"] = "OID-1"
            sso.aendern(_fn)
    _parallel([hinzu(u) for u in neue] + [entfernen, abgleich])
    upns = {e["upn"] for e in sso.normalize_users()}
    assert set(neue) <= upns, f"{len(set(neue) - upns)} Hinzufügungen verloren"
    assert "weg@firma.example" not in upns, "Entzug wurde von einem anderen Schreiber rückgängig gemacht"
    assert any(e.get("id") == "OID-1" for e in sso.normalize_users())


def test_gleichzeitig_angelegte_pool_apps_gehen_nicht_verloren(speicher):
    """Zwei Administratoren legen gleichzeitig je eine Zusatz-App an: beide Einträge stehen danach im Pool."""
    import threading
    import settings_store
    start = threading.Barrier(8)

    def anlegen(i):
        start.wait()
        settings_store.aendern("APP_POOL", lambda pool: [*(pool or []), {"client_id": f"app-{i}"}])
    faeden = [threading.Thread(target=anlegen, args=(i,)) for i in range(8)]
    [f.start() for f in faeden]
    [f.join() for f in faeden]
    assert sorted(e["client_id"] for e in settings_store.get("APP_POOL")) == sorted(f"app-{i}" for i in range(8))


def test_pool_und_rueckadressen_schreiben_nur_ueber_aendern():
    """Struktur: kein update({"APP_POOL": …}) / update({"BOOTSTRAP_REDIRECT_URIS": …}) mit Lesen davor in den
    Anlege-/Entfernen-Wegen (Setup-Routen, Assistent)."""
    from pathlib import Path
    wurzel = Path(__file__).resolve().parent.parent / "app"
    treffer = []
    for datei in ("webui/routen/setup.py", "setup_wizard.py"):
        for n, zeile in enumerate((wurzel / datei).read_text("utf-8").splitlines(), 1):
            if 'update({"APP_POOL"' in zeile or 'update({"BOOTSTRAP_REDIRECT_URIS": uris' in zeile:
                treffer.append(f"{datei}:{n}")
    assert treffer == [], treffer
