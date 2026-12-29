"""Mehrwächter-Endpunkte: Rückbau (azure/cron) + cron-Bundle + ARM-Delete.

- cron entfernen: aus dem Register nehmen, Entfern-Befehle zurückgeben.
- azure entfernen: braucht Azure-Zugriff; löscht die angelegten Ressourcen.
- cron/generate: registriert einen Wächter + liefert eine vorbefüllte watchdog.env.
- delete_resources: RG-Löschen nur bei selbst angelegter RG, sonst Einzelressourcen.
"""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

pytest.importorskip("starlette.testclient", reason="httpx wird für TestClient benötigt")

import watchdog_deploy as wd


@pytest.fixture
def anlage(monkeypatch, tmp_path):
    from starlette.testclient import TestClient
    from webui import app as wa
    from webui import deps
    from webui.routen import waechter
    import waechter_register
    import settings_store

    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: {"TENANT_DOMAIN": "t.onmicrosoft.com",
                                             "ADDIN_BASE_URL": "https://sig.example"}.get(k, ""))
    monkeypatch.setattr(waechter_register, "PFAD", tmp_path / "watchdog_watchers.json")
    wa.app.dependency_overrides[deps._require_admin] = lambda: "tester"
    try:
        with TestClient(wa.app) as c:
            yield c, waechter, waechter_register
    finally:
        wa.app.dependency_overrides.clear()


# ── Rückbau ────────────────────────────────────────────────────────────────

def test_remove_unbekannt_404(anlage):
    c, _w, _reg = anlage
    r = c.post("/api/watchdog/remove", json={"id": "gibtsnicht"})
    assert r.status_code == 404


def test_remove_cron_gibt_befehle(anlage):
    c, _w, reg = anlage
    reg.registrieren(id="wd_c", name="cron1", kind="cron", token_hash="h")
    r = c.post("/api/watchdog/remove", json={"id": "wd_c"})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] and d["kind"] == "cron" and "systemctl" in d["befehle"]
    assert reg.holen("wd_c") is None                 # aus dem Register genommen


def test_remove_azure_ohne_zugriff_400_behaelt_eintrag(anlage, monkeypatch):
    c, waechter, reg = anlage
    monkeypatch.setattr(waechter, "keyvault_arm_ok", lambda upn: False)
    reg.registrieren(id="wd_az", name="az1", kind="azure", token_hash="h",
                     azure={"subscription": "s", "resource_group": "rg", "app_name": "app"})
    r = c.post("/api/watchdog/remove", json={"id": "wd_az"})
    assert r.status_code == 400 and "Azure-Zugriff" in r.json()["detail"]
    assert reg.holen("wd_az") is not None            # NICHT entfernt, Ressourcen stehen noch


def test_remove_azure_loescht_und_entfernt(anlage, monkeypatch):
    c, waechter, reg = anlage
    monkeypatch.setattr(waechter, "keyvault_arm_ok", lambda upn: True)
    monkeypatch.setattr(waechter, "_get_session_user", lambda req: "admin@t.example")
    import keyvault
    monkeypatch.setattr(keyvault, "get_user_arm_token", lambda upn: "tok")
    gesehen = {}

    async def _fake_delete(sub, rg, app, storage, plan, created_rg, token):
        gesehen.update(sub=sub, rg=rg, app=app, created_rg=created_rg)
        return True, "ok"
    monkeypatch.setattr(wd, "delete_resources", _fake_delete)
    reg.registrieren(id="wd_az", name="az1", kind="azure", token_hash="h",
                     azure={"subscription": "s1", "resource_group": "rg1", "app_name": "app1",
                            "storage": "st1", "plan": "pl1", "created_rg": True})
    r = c.post("/api/watchdog/remove", json={"id": "wd_az"})
    assert r.status_code == 200 and r.json()["ok"]
    assert gesehen["sub"] == "s1" and gesehen["created_rg"] is True
    assert reg.holen("wd_az") is None


def test_remove_azure_ohne_metadaten_nur_register(anlage, monkeypatch):
    """Migrierter Legacy-Azure-Wächter ohne Rückbau-Daten: nur aus dem Register."""
    c, waechter, reg = anlage
    monkeypatch.setattr(waechter, "keyvault_arm_ok", lambda upn: True)
    reg.registrieren(id="wd_legacy", name="alt", kind="azure", token_hash="h")  # azure={} leer
    r = c.post("/api/watchdog/remove", json={"id": "wd_legacy"})
    assert r.status_code == 200 and r.json().get("nur_register") is True
    assert reg.holen("wd_legacy") is None


# ── cron-Generator ───────────────────────────────────────────────────────────

def test_cron_generate_registriert_und_liefert_env(anlage):
    c, _w, reg = anlage
    r = c.post("/api/watchdog/cron/generate", json={"name": "host2"})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] and d["id"].startswith("wd_") and d["token"]
    assert "WATCHDOG_TOKEN=" + d["token"] in d["env"]
    assert "WATCHDOG_ID=" + d["id"] in d["env"]
    assert "EXO_ORGANIZATION=t.onmicrosoft.com" in d["env"]
    e = reg.holen(d["id"])
    assert e and e["kind"] == "cron" and e["name"] == "host2"


# ── delete_resources (ARM) ───────────────────────────────────────────────────

class _Resp:
    def __init__(self, status, payload=None, text=""):
        self.status_code = status
        self._payload = payload or {}
        self.text = text

    def json(self):
        return self._payload


class Azure:
    """Nachgebautes Azure: was vorhanden ist, was Löschen antwortet, was danach wirklich weg ist."""

    def __init__(self, monkeypatch, *vorhanden):
        self.da, self.calls, self.antworten, self.bleibt, self.zustand, self.pausen = set(vorhanden), [], {}, set(), "", []
        monkeypatch.setattr(wd, "_arm", self.arm)

        async def pause(s):
            self.pausen.append(s)
        monkeypatch.setattr(asyncio, "sleep", pause)

    async def arm(self, method, url, token, body=None, timeout=60):
        name = url.split("?")[0].rsplit("/", 1)[1]
        self.calls.append((method, url))
        if method == "delete":
            wartend = self.antworten.get(name)
            if wartend:
                return wartend.pop(0)
            if name not in self.bleibt:
                self.da.discard(name)
            return _Resp(202)
        return _Resp(200, {"properties": {"provisioningState": self.zustand}}) if name in self.da else _Resp(404)

    def geloescht(self):
        return [u for m, u in self.calls if m == "delete"]


def _loeschen(created_rg=False, **k):
    a = {"app": "app", "storage": "st", "plan": "pl", **k}
    return asyncio.run(wd.delete_resources("s", "rg", a["app"], a["storage"], a["plan"], created_rg, "tok"))


def test_delete_resources_created_rg_loescht_nur_rg(monkeypatch):
    az = Azure(monkeypatch, "rg")
    assert _loeschen(True) == (True, "ok")
    assert len(az.geloescht()) == 1 and "resourceGroups/rg?" in az.geloescht()[0]


def test_delete_resources_bestehende_rg_einzeln_in_reihenfolge(monkeypatch):
    az = Azure(monkeypatch, "app", "pl", "st")
    assert _loeschen() == (True, "ok")
    urls = az.geloescht()
    assert len(urls) == 3
    assert "sites/app" in urls[0] and "serverfarms/pl" in urls[1] and "storageAccounts/st" in urls[2]
    # die RG selbst wird NIE angefasst, wenn sie nicht selbst angelegt wurde
    assert not any(u.split("?")[0].endswith("resourceGroups/rg") for u in urls)


def test_gemeldeter_erfolg_genuegt_nicht(monkeypatch):
    """Azure nimmt das Löschen an, das Speicherkonto steht danach noch da."""
    az = Azure(monkeypatch, "app", "pl", "st")
    az.bleibt = {"st"}
    ok, msg = _loeschen()
    assert not ok and "Speicherkonto st (noch vorhanden)" in msg and "Function" not in msg


def test_gruppe_im_loeschen_gilt_als_erledigt(monkeypatch):
    az = Azure(monkeypatch, "rg")
    az.bleibt, az.zustand = {"rg"}, "Deleting"
    assert _loeschen(True) == (True, "ok")


def test_zu_viele_anfragen_wird_abgewartet(monkeypatch):
    az = Azure(monkeypatch, "app", "pl", "st")
    eins = _Resp(429)
    eins.headers = {"Retry-After": "17"}
    az.antworten = {"app": [eins, _Resp(429)]}
    assert _loeschen() == (True, "ok") and az.pausen == [17, wd._WARTEN_429[1]]
    az = Azure(monkeypatch, "app", "pl", "st")
    az.antworten = {"app": [_Resp(429)] * 9}
    ok, msg = _loeschen()
    assert not ok and "Function app (HTTP 429" in msg and "sites/app" in az.geloescht()[3] and "serverfarms" in az.geloescht()[4]


def test_ohne_namen_wird_nichts_geraten(monkeypatch):
    az = Azure(monkeypatch, "app", "pl")
    ok, msg = _loeschen(storage="")
    assert ok and "Speicherkonto" in msg and not any("storageAccounts" in u for _, u in az.calls)


@pytest.fixture
def azure_waechter(anlage, monkeypatch):
    import keyvault
    c, waechter, reg = anlage
    monkeypatch.setattr(waechter, "keyvault_arm_ok", lambda upn: True)
    monkeypatch.setattr(waechter, "_get_session_user", lambda req: "admin@t.example")
    monkeypatch.setattr(keyvault, "get_user_arm_token", lambda upn: "tok")
    reg.registrieren(id="wd_az", name="az1", kind="azure", token_hash="h",
                     azure={"subscription": "s1", "resource_group": "rg1", "app_name": "app1", "storage": "st1", "plan": "pl1"})
    return c, waechter, reg


@pytest.mark.parametrize("absturz", [False, True])
def test_mit_resten_bleibt_der_waechter_und_nennt_sie(azure_waechter, monkeypatch, absturz):
    c, waechter, reg = azure_waechter
    lage = {"erg": (False, "Speicherkonto st1 (noch vorhanden)")}

    async def loeschen(*a):
        if absturz and not lage["erg"][0]:
            raise OSError("Netz")
        return lage["erg"]
    monkeypatch.setattr(wd, "delete_resources", loeschen)
    r = c.post("/api/watchdog/remove", json={"id": "wd_az"})
    text = "Azure nicht erreicht (OSError)" if absturz else "Speicherkonto st1 (noch vorhanden)"
    assert r.status_code == 502 and text in r.json()["detail"] and text in reg.holen("wd_az")["azure"]["rest"]
    lage["erg"] = (True, "ok")
    assert c.post("/api/watchdog/remove", json={"id": "wd_az"}).json()["ok"] and reg.holen("wd_az") is None


def test_nur_ein_durchgang_zur_zeit(azure_waechter, monkeypatch):
    c, waechter, reg = azure_waechter
    innen = []

    async def loeschen(*a):
        innen.append(set(waechter._rueckbau_laeuft))
        return True, "ok"
    monkeypatch.setattr(wd, "delete_resources", loeschen)
    waechter._rueckbau_laeuft.add("wd_az")
    try:
        r = c.post("/api/watchdog/remove", json={"id": "wd_az"})
    finally:
        waechter._rueckbau_laeuft.discard("wd_az")
    assert r.status_code == 409 and innen == [] and reg.holen("wd_az")
    assert c.post("/api/watchdog/remove", json={"id": "wd_az"}).json()["ok"] and innen == [{"wd_az"}] and not waechter._rueckbau_laeuft
