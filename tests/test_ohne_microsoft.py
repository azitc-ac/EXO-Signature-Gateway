"""Microsoft nicht erreichbar: Die Oberfläche antwortet weiter. MSAL fragt schon beim Anlegen einer Anmeldung im Netz nach; geschah das
beim Aufbau des Pools, hielt jede Abfrage von /health die Ereignisschleife an, bis alle Versuche abgelaufen waren."""
import threading
import time

import pytest

import graph_client as gc


@pytest.fixture
def pool(monkeypatch):
    werte = {"TENANT_ID": "t", "CLIENT_ID": "c1", "CLIENT_SECRET": "x"}
    monkeypatch.setattr(gc.settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    for k in ("TENANT_ID", "CLIENT_ID", "CLIENT_SECRET"):
        monkeypatch.setattr(gc.config, k, "", raising=False)
    monkeypatch.setattr(gc, "zertifikat_nachweis", lambda: None)
    monkeypatch.setattr(gc, "_restore_from_db", lambda e: None)
    monkeypatch.setattr(gc, "_pool_entries", [])
    monkeypatch.setattr(gc, "_pool_hash", "")
    angelegt = []

    class App:
        def __init__(self, *a, **k):
            assert not gc._pool_lock.locked(), "Netz unter der Sperre hielte jeden Leser des Pools auf"
            angelegt.append(threading.current_thread().name)
            time.sleep(pool_dauer["s"])
            self.token_cache = gc.msal.TokenCache()

        def acquire_token_for_client(self, scopes):
            return {"access_token": "tok"} if pool_dauer["ok"] else {"error": "x", "error_codes": [700027]}
    pool_dauer = {"s": 0.0, "ok": True}
    monkeypatch.setattr(gc.msal, "ConfidentialClientApplication", App)
    return angelegt, pool_dauer, werte


def test_zustand_lesen_legt_keine_anmeldung_an(pool):
    angelegt, _d, _w = pool
    assert gc.cached_token_valid() is False and gc.cache_token() is None
    assert [e["client_id"] for e in gc.get_pool_status()] == ["c1"] and gc._get_effective_credentials()[1] == "c1"
    assert angelegt == [], "nur wer ein Token braucht, geht ins Netz"


def test_erstes_token_legt_sie_einmal_an(pool):
    angelegt, dauer, _w = pool
    dauer["s"] = 0.2
    ts = [threading.Thread(target=gc._acquire_token) for _ in range(3)]
    [t.start() for t in ts], [t.join(5) for t in ts]
    erste = gc._pool_entries[0]["msal"]
    assert gc._acquire_token() == "tok" and gc._pool_entries[0]["msal"] is erste, "alle teilen sich einen Token-Cache"
    assert gc.app_token_ergebnis(["s"])["access_token"] == "tok" and len(angelegt) <= 3


def test_zustand_antwortet_waehrend_die_anmeldung_haengt(pool):
    angelegt, dauer, _w = pool
    dauer["s"] = 2.0
    t = threading.Thread(target=gc._acquire_token)
    t.start()
    while not angelegt:
        time.sleep(0.01)
    t0 = time.monotonic()
    gc.cached_token_valid(), gc.get_pool_status(), gc.mark_throttled("c1", 1)
    assert time.monotonic() - t0 < 1
    t.join(5)


def test_wechsel_auf_das_secret_geht_nicht_unter_der_sperre_ins_netz(pool, monkeypatch):
    angelegt, dauer, werte = pool
    monkeypatch.setattr(gc, "zertifikat_nachweis", lambda: {"private_key": "p", "thumbprint": "t"})
    monkeypatch.setattr(gc, "_verteilungsfrist_laeuft", lambda: False)
    dauer["ok"] = False
    assert gc._acquire_token() is None
    assert len(angelegt) == 2 and gc._pool_entries[0]["nachweis"] == "secret"      # Zertifikat, dann Secret; je eine Anmeldung


def test_msal_nur_an_den_bekannten_stellen():
    import re
    from pathlib import Path
    app = Path(gc.__file__).parent
    fund = sorted(p.relative_to(app).as_posix() for p in app.rglob("*.py") if re.search(r"ConfidentialClientApplication\(", p.read_text(encoding="utf-8")))
    assert fund == ["graph_client.py", "setup_wizard.py", "smtp_submit.py"], "MSAL fragt beim Anlegen im Netz: nie in der Ereignisschleife"
