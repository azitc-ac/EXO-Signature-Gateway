"""Gateway-Name geändert, die Objekte in Exchange heißen weiter wie früher.

Das Gateway sucht sie dann unter dem neuen Namen. Still wäre das doppelt gefährlich: Der Abgleich der Verteilerliste legte
eine neue an, die an keiner Regel hängt, und meldete Erfolg; die Prüfungen sagten „noch keine Regel angelegt“.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import abnahme
import aufgaben
import regel_auto_ausnahme as raa
import settings_store
import setup_wizard
import waechter_regel

SKRIPTE = Path(__file__).resolve().parent.parent / "app" / "scripts"
GUT = {"header": "Auto-Submitted", "words": ["auto"], "message_types": ["Calendaring"]}


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.update({"GATEWAY_NAME": "Neu", "PUBLIC_HOSTNAME": "sig.firma.example", "EXO_CONNECTOR_CREATED": True})

    def antwortet(d):
        aufrufe = []
        monkeypatch.setattr(waechter_regel, "ps_regelskript", lambda skript, regeln=None, extra=(): aufrufe.append(extra) or d)
        return aufrufe
    return antwortet


@pytest.mark.parametrize("andere, weg", [
    (["Route via Alt & Co (Signatur)"], "wieder „Alt & Co“ eintragen"), ("Route via Alt", "wieder „Alt“ eintragen"),
    (["Eigene Regel"], "den früheren Namen"), ([], "Connector neu einrichten")])
def test_aufgabe_nennt_den_frueheren_namen(store, andere, weg):
    aufrufe = store({"ok": True, "regeln": [{"name": "Route via Neu (Signatur)", "found": False}], "andere": andere})
    raa.nach_namensaenderung()
    assert aufrufe == [("-Hostname", "sig.firma.example")] and raa.laeuft() is False
    p = abnahme._gateway_name_passt()
    assert p["zustand"] == abnahme.OFFEN and weg in p["zu_tun"] and "Route via Neu (Signatur)" in p["befund"]
    a = next(x for x in aufgaben.AUFGABEN if x.kennung == "gateway-name")
    assert a.pruefung is abnahme._gateway_name_passt and a.dringend


def test_gefunden_nicht_lesbar_und_nicht_eingerichtet(store):
    assert abnahme._gateway_name_passt()["zustand"] == abnahme.UNBEKANNT
    store({"ok": True, "regeln": [{"name": "Route via Neu (Signatur)", "found": True, **GUT}]})
    raa.pruefen()
    assert abnahme._gateway_name_passt()["zustand"] == abnahme.OK
    store(None)
    raa.pruefen()
    assert abnahme._gateway_name_passt()["zustand"] == abnahme.OK, "ein Aussetzer ist kein Befund"
    settings_store.update({"GATEWAY_NAME": "Noch neuer"})
    assert abnahme._gateway_name_passt()["zustand"] == abnahme.UNBEKANNT, "der Befund gilt dem alten Namen"
    settings_store.update({"EXO_CONNECTOR_CREATED": False})
    assert abnahme._gateway_name_passt()["zustand"] == abnahme.ENTFAELLT


def test_andere_pruefungen_sagen_nicht_mehr_noch_keine_regel(store, monkeypatch):
    import regel_kennung
    store({"ok": True, "regeln": [], "andere": []})
    raa.pruefen()
    monkeypatch.setattr(regel_kennung, "pruefen", lambda: {"zustand": regel_kennung.KEINE, "regeln": [], "soll": "x"})
    for p in (abnahme._regel_auto_ausnahme(), abnahme._regel_kennung()):
        assert p["zustand"] == abnahme.UNBEKANNT and "Gateway-Namen" in p["befund"]


# ── Abgleich der Verteilerliste ──────────────────────────────────────────────

@pytest.mark.parametrize("eingerichtet", [True, False])
@pytest.mark.parametrize("weg", ["einzeln", "getrennt"])
def test_ohne_regel_kein_erfolg(store, monkeypatch, tmp_path, eingerichtet, weg):
    settings_store.update({"EXO_CONNECTOR_CREATED": eingerichtet})
    befehle = []
    monkeypatch.setattr(setup_wizard.Path, "exists", lambda self: True)
    monkeypatch.setattr(setup_wizard.subprocess, "run", lambda cmd, **kw: befehle.append(cmd) or subprocess.CompletedProcess(
        cmd, 1, "[DG-SETUP] Connecting", "Exception: REGEL-FEHLT"))
    r = (setup_wizard.run_mailbox_dg_update("app", "t", ["a@firma.example"]) if weg == "einzeln"
         else setup_wizard.run_rule_split_setup("app", "t", ["a@firma.example"], []))
    assert ("-RegelErwartet" in befehle[0]) is eingerichtet
    assert r["ok"] is False and "Route via Neu (Signatur)" in r["output"] and "DG-SETUP" not in r["output"]


# ── Die echten Skripte gegen ein nachgebautes Exchange ───────────────────────

EXO = r'''
$script:T = Get-Content -Raw $env:EXO | ConvertFrom-Json
$script:getan = @()
function Getan($x) { $x | Add-Content $env:EXO_LOG }
function Import-Module { }
function Connect-ExchangeOnline { [CmdletBinding()] param($AppId, $Certificate, $Organization, [switch]$ShowBanner, [switch]$ShowProgress) }
function Disconnect-ExchangeOnline { param([switch]$Confirm, $ErrorAction) }
function Get-TransportRule { [CmdletBinding()] param($Identity, $ResultSize) if ($script:T.kaputt) { Write-Error 'Zeitüberschreitung'; return }
  $script:T.regeln | Where-Object { -not $Identity -or $_.Name -eq $Identity } }
function Set-TransportRule { [CmdletBinding()] param($Identity, $Name, $FromMemberOf, $Comments) Getan "regel" }
function Enable-TransportRule { [CmdletBinding()] param($Identity, [switch]$Confirm) } ; function Disable-TransportRule { [CmdletBinding()] param($Identity, [switch]$Confirm) }
function Get-OutboundConnector { [CmdletBinding()] param($Identity) $script:T.wege | Where-Object { -not $Identity -or $_.Name -eq $Identity } }
function Get-DistributionGroup { [CmdletBinding()] param($Identity) $script:T.gruppen | Where-Object { $_.Name -eq $Identity } }
function New-DistributionGroup { [CmdletBinding()] param($Name, $Type, $MemberJoinRestriction, $MemberDepartRestriction) Getan "neue Gruppe $Name" }
function Set-DistributionGroup { [CmdletBinding()] param($Identity, $HiddenFromAddressListsEnabled) }
function Get-DistributionGroupMember { [CmdletBinding()] param($Identity, $ResultSize) }
function Add-DistributionGroupMember { [CmdletBinding()] param($Identity, $Member) }
function Update-DistributionGroupMember { [CmdletBinding()] param($Identity, $Members, [switch]$Confirm) }
function Start-Sleep { param($Seconds) }
'''
WEG = {"Name": "Alt - Outbound", "Identity": "Alt - Outbound", "Guid": "g-1", "SmartHosts": ["sig.firma.example"]}
ANDERER = {"Name": "Drucker", "Identity": "Drucker", "Guid": "g-2", "SmartHosts": ["mail.firma.example"]}


def _regel(name, weg="Alt - Outbound", scope="InOrganization"):
    return {"Name": name, "RouteMessageOutboundConnector": weg, "FromScope": scope}


@pytest.fixture
def lauf(tmp_path):
    if not shutil.which("pwsh"):
        pytest.skip("pwsh fehlt")

    def starten(name, stand, *args):
        for f in SKRIPTE.glob("*.ps1"):
            text = f.read_text("utf-8-sig")
            if f.name == name:
                text, n = re.subn(r"\$cert = \[System.*?(?:KeySet\)+|Exportable\)\n\))\n", "$cert = [pscustomobject]@{ HasPrivateKey = $true; Subject = 'x' }\n", text, flags=re.S)
                assert n == 1, name
                text = re.sub(r"^#Requires.*\n", "", text, flags=re.M)
                k = text.index("$ErrorActionPreference = 'Stop'")
                text = text[:k] + EXO + text[k:]
            (tmp_path / f.name).write_text(text, "utf-8")
        (tmp_path / "exo.json").write_text(json.dumps({"kaputt": False, "regeln": [], "wege": [WEG, ANDERER], "gruppen": [], **stand}), "utf-8")
        log = tmp_path / "log"
        log.write_text("")
        r = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(tmp_path / name), "-AppId", "a", "-Organization", "t",
                            "-CertPath", "x", *args], capture_output=True, text=True, timeout=60,
                           env={**os.environ, "EXO": str(tmp_path / "exo.json"), "EXO_LOG": str(log)})
        return r, log.read_text("utf-8")
    return starten


def _lesen(lauf, stand):
    r, _ = lauf("get_rule_auto_ausnahme.ps1", stand, "-RuleName", "Route via Neu (Signatur),Route via Neu", "-Hostname", "sig.firma.example")
    assert r.stdout.strip(), r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_skript_nennt_die_regel_unter_dem_alten_namen(lauf):
    d = _lesen(lauf, {"regeln": [_regel("Route via Alt (Signatur)"), _regel("Alt - SMIME Signed Inbound", scope="NotInOrganization"),
                                 _regel("Drucker", weg="Drucker"), _regel("Haftung", weg=None)]})
    assert d["ok"] and d["andere"] in (["Route via Alt (Signatur)"], "Route via Alt (Signatur)")


def test_skript_nennt_nichts_anderes_wenn_die_eigene_da_ist(lauf):
    d = _lesen(lauf, {"regeln": [_regel("Route via Neu (Signatur)"), _regel("Route via Alt (Signatur)")]})
    assert [r["found"] for r in d["regeln"]] == [True, False] and not d["andere"]


def test_skript_haelt_nicht_lesbar_nicht_fuer_nicht_da(lauf):
    assert _lesen(lauf, {"kaputt": True})["ok"] is False


@pytest.mark.parametrize("skript, args", [
    ("update_mailbox_dg.ps1", ["-RuleName", "Route via Neu (Signatur)", "-RuleNameOld", "Route via Neu", "-Members", "a@firma.example"]),
    ("setup_rule_split.ps1", ["-SigRuleName", "Route via Neu (Signatur)", "-SigRuleNameOld", "Route via Neu", "-SigMembers", "a@firma.example"])])
def test_abgleich_legt_ohne_regel_nichts_an(lauf, skript, args):
    r, getan = lauf(skript, {"regeln": [_regel("Route via Alt (Signatur)")], "wege": [{**WEG, "Name": "Neu - Outbound", "Identity": "Neu - Outbound"}]},
                    "-GatewayName", "Neu", "-RegelErwartet", *args)
    assert r.returncode != 0 and "REGEL-FEHLT" in r.stdout + r.stderr and getan == ""


def test_abgleich_laeuft_mit_regel_und_vor_der_einrichtung(lauf):
    args = ["-GatewayName", "Neu", "-RuleName", "Route via Neu (Signatur)", "-RuleNameOld", "Route via Neu", "-Members", "a@firma.example"]
    _r, getan = lauf("update_mailbox_dg.ps1", {"regeln": [_regel("Route via Neu")]}, "-RegelErwartet", *args)
    assert "neue Gruppe Neu - Enabled Mailboxes" in getan
    _r, getan = lauf("update_mailbox_dg.ps1", {}, *args)
    assert "neue Gruppe Neu - Enabled Mailboxes" in getan


@pytest.mark.parametrize("befund, name", [
    ({"zustand": raa.KEINE, "gesucht": "Route via Neu (Signatur)", "andere": ["Eigene", "Route via Alt & Co"]}, "Alt & Co"),
    ({"zustand": raa.OK, "gesucht": "Route via Neu (Signatur)"}, "Neu"),
    ({"zustand": raa.FEHLT, "gesucht": "Route via Neu"}, "Neu"),
    ({"zustand": raa.KEINE, "gesucht": "Route via Neu (Signatur)", "andere": []}, ""),
    ({"zustand": raa.UNBEKANNT, "gesucht": "Route via Neu (Signatur)"}, ""),
    ({"zustand": raa.OK, "gesucht": "Eigener Regelname"}, "")])
def test_name_in_exchange(store, befund, name):
    settings_store.force_update({raa.KEY: befund})
    assert raa.name_in_exchange() == name


@pytest.mark.parametrize("ergebnis, danach", [({"ok": True, "output": ""}, ""),
                                               ({"ok": False, "output": "REGEL-FEHLT Route via Alt"}, "REGEL-FEHLT Route via Alt")])
def test_namensspeichern_gleicht_die_verteilerliste_neu_ab(store, monkeypatch, ergebnis, danach):
    """Ein gescheiterter Abgleich unter dem Namen davor bleibt nicht stehen, bis jemand die Postfachliste speichert."""
    import time
    from starlette.testclient import TestClient
    from webui import app as wa
    settings_store.update({"CLIENT_ID": "app-1", "TENANT_DOMAIN": "firma.onmicrosoft.com"})
    settings_store.force_update({"DG_ABGLEICH_FEHLER": "REGEL-FEHLT Route via Neu"})
    settings_store.aendern("MAILBOX_CONFIG", lambda _: {"max@firma.at": {"primary": "max@firma.at", "sig": True}})
    monkeypatch.setattr(raa, "nach_namensaenderung", lambda: None)
    gerufen = []
    monkeypatch.setattr(setup_wizard, "run_mailbox_dg_update", lambda a, t, m: gerufen.append(m) or ergebnis)
    app_bereich = []
    monkeypatch.setattr(setup_wizard, "run_app_access_policy_sync", lambda a, t: app_bereich.append(t) or {"ok": True})
    settings_store.update({"APP_ACCESS_POLICY_ENABLED": True})
    wa.app.dependency_overrides[wa._require_admin] = lambda: "testadmin"
    try:
        with TestClient(wa.app) as c:
            assert c.post("/settings", json={"GATEWAY_NAME": "Alt"}).status_code == 200
            ende = time.monotonic() + 10
            while settings_store.get("DG_ABGLEICH_FEHLER") == "REGEL-FEHLT Route via Neu" and time.monotonic() < ende:
                time.sleep(0.05)
    finally:
        wa.app.dependency_overrides.clear()
    assert gerufen == [["max@firma.at"]]
    assert settings_store.get("DG_ABGLEICH_FEHLER") == danach
    assert app_bereich == [], "Umbenennen legt keine Gruppe und Richtlinie unter dem neuen Namen an"
