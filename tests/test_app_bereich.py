"""Zugriff der Gateway-App einschränken: an, aus, nachziehen. Maßgeblich ist der Zustand im Tenant, nicht der Lauf."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import abnahme
import app_bereich as ab
import settings_store
import setup_wizard

SKRIPT = Path(__file__).resolve().parent.parent / "app" / "scripts" / "setup_app_access_policy.ps1"
A, B = "a@firma.example", "b@firma.example"
ROLLEN = list(ab.ROLLEN)


def _zeile(policy=True, mitglieder=(A, B), rbac=ROLLEN, fremd=0):
    return "[OK] x\n[STAND]" + json.dumps({"policy": policy, "fremd": fremd, "rbac": list(rbac), "mitglieder": list(mitglieder)})


@pytest.fixture
def welt(monkeypatch):
    w = {"werte": {}, "soll": [A, B], "antwort": (True, _zeile()), "laeufe": []}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: w["werte"].get(k, d))
    monkeypatch.setattr(settings_store, "update", w["werte"].update)
    monkeypatch.setattr(settings_store, "force_update", w["werte"].update)
    monkeypatch.setattr(setup_wizard, "_app_scope_adressen", lambda: list(w["soll"]))

    def lauf(art):
        ok, aus = w["antwort"]
        w["laeufe"].append(art)
        ab.merken(ok, aus, w["soll"])
        return {"ok": ok, "output": aus}
    monkeypatch.setattr(setup_wizard, "app_scope_nachziehen", lambda: lauf("an"))
    monkeypatch.setattr(setup_wizard, "run_app_access_policy_entfernen", lambda: lauf("aus"))
    return w


def test_einschalten_und_aufheben(welt):
    r = ab.schalten(True)
    assert r["ok"] and "2 Postfächer" in r["text"] and ab.an() and abnahme._app_bereich()["zustand"] == abnahme.OK
    welt["soll"] = [A]
    ab.merken(True, _zeile(mitglieder=[A]), [A])
    assert ab.bewerten()[1] == "Eingeschränkt auf 1 Postfach."
    welt["antwort"] = (True, _zeile(policy=False, rbac=[]))
    assert ab.schalten(False)["ok"] and not ab.an()
    assert abnahme._app_bereich()["zustand"] == abnahme.ENTFAELLT and "jedes Postfach" in abnahme._app_bereich()["befund"]


def test_nach_dem_aufheben_sagt_die_karte_dass_die_gruppe_bleibt(welt):
    """Das Skript lässt die Gruppe stehen (setup_app_access_policy.ps1, -Entfernen). Ohne den Satz wundert sich ein
    Admin über eine Gruppe mit vielen Mitgliedern, die scheinbar zu nichts gehört."""
    welt["werte"]["GATEWAY_NAME"] = "Max Gateway"
    assert ab.karte()["gruppe_bleibt"] == "", "nie eingeschaltet: Es gibt keine Gruppe"
    ab.schalten(True)
    assert ab.karte()["gruppe_bleibt"] == "", "eingeschaltet: Die Gruppe wirkt"
    welt["antwort"] = (True, _zeile(policy=False, rbac=[]))
    r = ab.schalten(False)
    satz = "Die Gruppe „Max Gateway - App Scope“ bleibt in Exchange bestehen und hat ohne die Regel keine Wirkung."
    assert r["ok"] and satz in r["text"]
    assert ab.karte()["gruppe_bleibt"] == satz


def test_gruppenname_kommt_aus_einer_stelle(monkeypatch):
    """Skript, Karte und Abwesenheitshinweis nennen dieselbe Gruppe."""
    quelle = (Path(__file__).resolve().parent.parent / "app").glob("*.py")
    stellen = [p.name for p in quelle if "- App Scope\"" in p.read_text(encoding="utf-8")]
    assert stellen == ["app_bereich.py"], stellen


@pytest.mark.parametrize("antwort", [(False, "Connect: AADSTS700016"), (True, "lief durch, aber ohne Stand"),
                                     (True, _zeile(policy=False))])
def test_misslungenes_einschalten_laesst_den_schalter_aus(welt, antwort):
    welt["antwort"] = antwort
    r = ab.schalten(True)
    assert not r["ok"] and r["text"].startswith("Nicht eingeschränkt") and not ab.an()


@pytest.mark.parametrize("antwort", [(False, "Zeitüberschreitung"), (True, _zeile(policy=True))])
def test_misslungenes_aufheben_laesst_den_schalter_an(welt, antwort):
    """Sonst pflegte niemand mehr die Liste, und jedes neue Postfach bliebe gesperrt."""
    ab.schalten(True)
    welt["antwort"] = antwort
    assert not ab.schalten(False)["ok"] and ab.an()


def test_ohne_postfach_nie_einschalten(welt):
    welt["soll"] = []
    assert not ab.schalten(True)["ok"] and welt["laeufe"] == []


@pytest.mark.parametrize("antwort, wort", [((False, "Rate limit"), "gescheitert"), ((True, _zeile(policy=False)), "fehlt im Tenant"),
                                           ((True, _zeile(mitglieder=[A])), B), ((True, _zeile(rbac=ROLLEN[:1])), ROLLEN[1])])
def test_abweichung_wird_zur_aufgabe(welt, antwort, wort):
    ab.schalten(True)
    ab.merken(*antwort, welt["soll"])
    p = abnahme._app_bereich()
    assert p["zustand"] == abnahme.OFFEN and wort in p["befund"] and p["zu_tun"]


def test_lauf_ohne_lesbaren_stand_ist_kein_erfolg(welt):
    ab.schalten(True)
    ab.merken(True, "lief durch, Stand fehlt", welt["soll"])
    assert abnahme._app_bereich()["zustand"] == abnahme.OFFEN and ab.stand()["mitglieder"] == [A, B]


def test_eingeschaltet_ohne_stand_ist_unbekannt_nie_gruen(welt):
    welt["werte"][ab.SCHALTER] = True
    assert abnahme._app_bereich()["zustand"] == abnahme.UNBEKANNT


def test_faellig_bei_neuem_postfach_nach_takt_und_nach_fehler(welt):
    assert not ab.faellig()                                    # aus
    ab.schalten(True)
    t = ab.stand()["zeit"]
    assert not ab.faellig(t + 60) and ab.faellig(t + ab.TAKT_S + 1)
    welt["soll"] = [A, B, "neu@firma.example"]
    assert ab.faellig(t + 60)
    ab.merken(False, "Fehler", welt["soll"])
    assert not ab.faellig(t + 60) and ab.faellig(t + ab.WIEDERHOLEN_S + 5)      # nicht alle zehn Minuten


def test_liste_nimmt_notbetrieb_und_probe_auf(monkeypatch):
    import notbetrieb
    import sende_identitaeten
    werte = {"DIREKTVERSAND_PROBE_POSTFACH": "Probe@firma.example"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a: werte.get(k, d))
    monkeypatch.setattr(sende_identitaeten, "liste", lambda: [])
    monkeypatch.setattr(notbetrieb, "_postfaecher", lambda: [("k", A), ("k", B)])
    assert setup_wizard._app_scope_adressen() == ["probe@firma.example"]
    werte["NOTBETRIEB_AKTIV"] = True
    assert setup_wizard._app_scope_adressen() == [A, B, "probe@firma.example"]


# ── Das Skript gegen einen nachgebauten Tenant ──

ATTRAPPEN = r'''
$script:T = Get-Content -Raw $env:TENANT | ConvertFrom-Json
function Sichern { $script:T | ConvertTo-Json -Depth 6 | Set-Content $env:TENANT }
function Connect-ExchangeOnline { } ; function Disconnect-ExchangeOnline { param([switch]$Confirm, $ErrorAction) }
function Get-DistributionGroup { [CmdletBinding()] param($Identity)
  if ($script:T.gruppe) { [pscustomobject]@{ Name = $Identity; PrimarySmtpAddress = 'scope@firma.example'; Identity = $Identity; DistinguishedName = 'CN=x'; Sid = 'S-1-5-21-7' } } }
function New-DistributionGroup { param($Name, $Type, $MemberJoinRestriction, $MemberDepartRestriction) $script:T.gruppe = $true; Sichern }
function Set-DistributionGroup { [CmdletBinding()] param($Identity, $HiddenFromAddressListsEnabled) }
function Start-Sleep { param($Seconds) }
function Sync-DgMitglieder { param($Identity, $Soll, [switch]$UmgehtManagerPruefung) $script:T.mitglieder = @($Soll); Sichern }
function Get-DistributionGroupMember { param($Identity, $ResultSize) $script:T.mitglieder | ForEach-Object { [pscustomobject]@{ PrimarySmtpAddress = $_ } } }
function Get-ApplicationAccessPolicy { [CmdletBinding()] param() $script:T.policies }
function New-ApplicationAccessPolicy { param($AppId, $PolicyScopeGroupId, $AccessRight, $Description)
  $script:T.policies = @($script:T.policies) + [pscustomobject]@{ Identity = "p$(Get-Random)"; AppId = $AppId; ScopeName = $PolicyScopeGroupId }; Sichern }
function Remove-ApplicationAccessPolicy { param($Identity, [switch]$Confirm) $script:T.policies = @($script:T.policies | Where-Object { $_.Identity -ne $Identity }); Sichern }
function Get-ServicePrincipal { [CmdletBinding()] param() [pscustomobject]@{ AppId = 'app-1'; ObjectId = 'o1' } }
function Get-ManagementScope { [CmdletBinding()] param($Identity) if ($script:T.scope) { [pscustomobject]@{ Name = $Identity } } }
function New-ManagementScope { param($Name, $RecipientRestrictionFilter) $script:T.scope = $true; Sichern }
function Remove-ManagementScope { param($Identity, [switch]$Confirm) $script:T.scope = $false; Sichern }
function Get-ManagementRoleAssignment { [CmdletBinding()] param($RoleAssignee) $script:T.rollen }
function New-ManagementRoleAssignment { param($App, $Role, $CustomResourceScope)
  $script:T.rollen = @($script:T.rollen) + [pscustomobject]@{ Name = "r-$Role"; Role = $Role; CustomResourceScope = $CustomResourceScope }; Sichern }
function Remove-ManagementRoleAssignment { param($Identity, [switch]$Confirm) $script:T.rollen = @($script:T.rollen | Where-Object { $_.Name -ne $Identity }); Sichern }
'''


@pytest.fixture
def tenant(tmp_path):
    if not shutil.which("pwsh"):
        pytest.skip("pwsh fehlt")
    text = SKRIPT.read_text(encoding="utf-8-sig").replace("#Requires -Modules ExchangeOnlineManagement", "")
    text, n = re.subn(r"\$cert = \[System.*?KeySet\)\)\n", "$cert = $null\n", text, flags=re.S)
    text = text.replace(". (Join-Path $PSScriptRoot 'dg_mitglieder.ps1')", ". (Join-Path $PSScriptRoot 'attrappen.ps1')")
    assert n == 1 and "attrappen.ps1" in text
    (tmp_path / "lauf.ps1").write_text(text, encoding="utf-8-sig")
    (tmp_path / "attrappen.ps1").write_text(ATTRAPPEN, encoding="utf-8-sig")
    datei = tmp_path / "tenant.json"
    datei.write_text(json.dumps({"gruppe": False, "mitglieder": [], "policies": [], "scope": False, "rollen": []}))

    def lauf(*args, **aendern):
        if aendern:
            datei.write_text(json.dumps({**json.loads(datei.read_text()), **aendern}))
        import os
        r = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(tmp_path / "lauf.ps1"), "-AppId", "app-1",
                            "-Organization", "x", "-CertPath", "x", "-GroupName", "GW - App Scope", *args],
                           capture_output=True, text=True, timeout=60, env={**os.environ, "TENANT": str(datei)})
        assert r.returncode == 0, r.stdout + r.stderr
        return ab.lesen(r.stdout), json.loads(datei.read_text())
    return lauf


def test_skript_an_erneut_aus(tenant):
    stand, _ = tenant("-Members", f"{A},{B.upper()}")
    assert stand == {"policy": True, "fremd": 0, "rbac": sorted(ROLLEN), "rbac_grund": "", "mitglieder": [A, B]}
    stand, t = tenant("-Members", A)                            # erneut: nichts doppelt, Liste nachgezogen
    assert stand["mitglieder"] == [A] and len(t["policies"]) == 1 and len(t["rollen"]) == 2
    stand, t = tenant("-Entfernen")
    assert stand["policy"] is False and stand["rbac"] == [] and not t["scope"] and t["policies"] == []


def test_skript_ruehrt_fremde_regeln_nicht_an(tenant):
    fremd = {"Identity": "f", "AppId": "app-1", "ScopeName": "Vertrieb"}
    andere = {"Identity": "z", "AppId": "app-2", "ScopeName": "GW - App Scope"}
    rolle = {"Name": "fremde", "Role": "Application Mail.Read", "CustomResourceScope": "anderer Bereich"}
    stand, t = tenant("-Members", A, policies=[fremd, andere], rollen=[rolle])
    assert stand["policy"] and stand["fremd"] == 1 and stand["rbac"] == sorted(ROLLEN)
    stand, t = tenant("-Entfernen")
    assert [p["Identity"] for p in t["policies"]] == ["f", "z"] and [r["Name"] for r in t["rollen"]] == ["fremde"]


def test_skript_erkennt_die_eigene_regel_an_der_kennung_der_gruppe(tenant):
    alt = {"Identity": "alt", "AppId": "app-1", "ScopeName": "früherer Name", "ScopeIdentityRaw": "S-1-5-21-7;tenant"}
    stand, t = tenant("-Members", A, gruppe=True, policies=[alt])
    assert stand["policy"] and stand["fremd"] == 0 and len(t["policies"]) == 1


def test_skript_leere_liste_legt_keine_regel_an(tenant):
    stand, t = tenant()
    assert stand["policy"] is False and t["policies"] == []


def test_dieselbe_rolle_mit_anderem_bereich_haelt_die_eigene_nicht_auf(tenant):
    """Sonst bliebe die Aufgabe für immer offen: Angelegt wird nichts, gezählt wird nur der eigene Bereich."""
    alt = [{"Name": f"alt-{r}", "Role": r, "CustomResourceScope": "Früheres Gateway - App Scope"} for r in ROLLEN]
    stand, t = tenant("-Members", A, rollen=alt)
    assert stand["rbac"] == sorted(ROLLEN) and len(t["rollen"]) == 4
    stand, t = tenant("-Entfernen")
    assert sorted(r["Name"] for r in t["rollen"]) == sorted(r["Name"] for r in alt), "fremde bleiben"


@pytest.mark.parametrize("attrappe, grund", [
    ("function Get-ServicePrincipal { [CmdletBinding()] param() }", "Dienstprinzipal"),
    ("function New-ManagementRoleAssignment { param($App, $Role, $CustomResourceScope) throw 'Access denied for role' }", "Access denied for role")])
def test_grund_der_fehlenden_freigabe_steht_in_der_aufgabe(tenant, tmp_path, welt, attrappe, grund):
    datei = tmp_path / "attrappen.ps1"
    datei.write_text(datei.read_text(encoding="utf-8-sig") + attrappe + "\n", encoding="utf-8-sig")
    stand, _ = tenant("-Members", f"{A},{B}")
    assert stand["policy"] and stand["rbac"] == [] and grund in stand["rbac_grund"]
    ab.schalten(True)
    ab.merken(True, "[STAND]" + json.dumps(stand), welt["soll"])
    befund = abnahme._app_bereich()["befund"]
    assert grund in befund and "Copilot" in befund


def test_skript_traegt_die_app_in_exchange_ein(tenant, tmp_path):
    """Ohne den Eintrag scheitern die Rollen; bei Port 25 und Graph ohne IMAP legte ihn sonst niemand an."""
    datei = tmp_path / "attrappen.ps1"
    datei.write_text(datei.read_text(encoding="utf-8-sig") + """
function Get-ServicePrincipal { [CmdletBinding()] param() if ($script:T.PSObject.Properties['sp']) { $script:T.sp } }
function New-ServicePrincipal { param($AppId, $ObjectId, $DisplayName)
  $n = [pscustomobject]@{ AppId = $AppId; ObjectId = $ObjectId; DisplayName = $DisplayName }
  $script:T | Add-Member sp $n -Force; Sichern; $n }
""", encoding="utf-8-sig")
    stand, t = tenant("-Members", A, "-AppObjectId", "o-7")
    assert stand["rbac"] == sorted(ROLLEN) and stand["rbac_grund"] == ""
    assert t["sp"] == {"AppId": "app-1", "ObjectId": "o-7", "DisplayName": "GW"}


@pytest.mark.parametrize("entfernen", [False, True])
def test_aufruf_uebergibt_die_objekt_id(monkeypatch, tmp_path, entfernen):
    rufe = []
    monkeypatch.setattr(setup_wizard.Path, "exists", lambda self: True)
    monkeypatch.setattr(setup_wizard, "_dienstprinzipal_id", lambda a: "o-7")
    monkeypatch.setattr(ab, "merken", lambda *a: None)
    monkeypatch.setattr(setup_wizard.subprocess, "run", lambda cmd, **k: rufe.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", ""))
    setup_wizard._app_bereich_lauf("app-1", "firma.example", [A], entfernen)
    assert ("-AppObjectId" in rufe[0]) is not entfernen and (entfernen or rufe[0][rufe[0].index("-AppObjectId") + 1] == "o-7")

