"""Postfach oder Benachrichtigungsgruppe in Exchange umbenannt: Die Einstellungen ziehen nach, nichts wird doppelt angelegt."""
import json
import os
import shutil
import subprocess

import pytest

import adress_abgleich as aa
import settings_store
import setup_wizard

ALT, NEU = "gateway-notification@firma.example", "meldung@firma.example"


def _pf(guid, primary, *alias):
    return {"guid": guid, "primary": primary, "addresses": [primary, *alias], "type": "SharedMailbox"}


@pytest.fixture
def werte(monkeypatch):
    w = {"NOTIFICATION_MAILBOX": ALT, "NOTIFICATION_RECIPIENTS": ["Max@firma.example", "extern@kunde.example", ALT],
         "GATEWAY_NAME": "Muster Gateway", "TENANT_DOMAIN": "firma.example", "CLIENT_ID": "1"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: w.get(k, d))
    monkeypatch.setattr(settings_store, "update", w.update)
    monkeypatch.setattr(settings_store, "force_update", w.update)

    def aendern(k, fn, *a):
        neu = fn(w[k])
        geaendert, w[k] = neu != w[k], neu
        return geaendert
    monkeypatch.setattr(settings_store, "aendern", aendern)
    return w


MAX = _pf("g-max", "max@firma.example")


def test_umbenannt_mit_alter_adresse_als_zusatz(werte):
    assert aa.postfaecher_nachfuehren([MAX, _pf("g1", NEU, ALT)]) == ["NOTIFICATION_MAILBOX", "NOTIFICATION_RECIPIENTS"]
    assert werte["NOTIFICATION_MAILBOX"] == NEU
    assert werte["NOTIFICATION_RECIPIENTS"] == ["Max@firma.example", "extern@kunde.example", NEU]
    assert aa.postfaecher_nachfuehren([MAX, _pf("g1", NEU, ALT)]) == []


def test_umbenannt_ohne_alte_adresse_ueber_die_kennung(werte):
    aa.postfaecher_nachfuehren([MAX, _pf("g1", ALT)])
    assert werte["NOTIFICATION_MAILBOX"] == ALT
    aa.postfaecher_nachfuehren([MAX, _pf("g1", NEU), _pf("g2", ALT)])         # die alte Adresse hat jetzt ein anderes Postfach
    assert werte["NOTIFICATION_MAILBOX"] == NEU


def test_unvollstaendige_oder_leere_liste_aendert_und_vergisst_nichts(werte):
    aa.postfaecher_nachfuehren([MAX, _pf("g1", ALT)])
    vorher = json.dumps(werte, sort_keys=True)
    assert aa.postfaecher_nachfuehren([]) == [] and aa.postfaecher_nachfuehren([MAX]) == []
    assert json.dumps(werte, sort_keys=True) == vorher
    aa.postfaecher_nachfuehren([MAX, _pf("g1", NEU)])
    assert werte["NOTIFICATION_MAILBOX"] == NEU


def test_andere_wahl_des_admins_gilt_sofort(werte):
    aa.postfaecher_nachfuehren([MAX, _pf("g1", ALT)])
    werte["NOTIFICATION_MAILBOX"] = "max@firma.example"
    aa.postfaecher_nachfuehren([MAX, _pf("g1", ALT)])
    assert werte["NOTIFICATION_MAILBOX"] == "max@firma.example"


def test_gruppe_nachgefuehrt_und_bei_fehler_unveraendert(werte, monkeypatch):
    werte["NOTIFICATION_DG_EMAIL"] = "alt@firma.example"
    monkeypatch.setattr(setup_wizard, "run_notification_dg_lesen", lambda: {"ok": False, "output": "Zeitüberschreitung"})
    assert not aa.gruppe_nachfuehren() and werte["NOTIFICATION_DG_EMAIL"] == "alt@firma.example"
    monkeypatch.setattr(setup_wizard, "run_notification_dg_lesen", lambda: {"ok": True, "email": "Neu@firma.example", "guid": "G"})
    assert aa.gruppe_nachfuehren() and werte["NOTIFICATION_DG_EMAIL"] == "Neu@firma.example" and aa.kennungen()["gruppe"] == "g"
    assert not aa.gruppe_nachfuehren()


# ── Die echten Skripte gegen ein nachgebautes Exchange ──

EXO = r'''
$script:T = Get-Content -Raw $env:EXO | ConvertFrom-Json
function Sichern { $script:T | ConvertTo-Json -Depth 6 | Set-Content $env:EXO }
function Connect-ExchangeOnline { } ; function Disconnect-ExchangeOnline { param([switch]$Confirm, $ErrorAction) }
function Finde($liste, $k) { $liste | Where-Object { @($_.Guid, $_.Name, $_.Alias, $_.PrimarySmtpAddress) + @($_.zusatz) -contains $k } }
function Get-DistributionGroup { [CmdletBinding()] param($Identity) Finde $script:T.gruppen $Identity }
function New-DistributionGroup { [CmdletBinding()] param($Name, $Alias, $Type, $MemberJoinRestriction, $MemberDepartRestriction)
  $g = [pscustomobject]@{ Guid = "neu-$($script:T.gruppen.Count)"; Name = $Name; Alias = $Alias; PrimarySmtpAddress = "$Alias@firma.example"; zusatz = @() }
  $script:T.gruppen = @($script:T.gruppen) + $g; Sichern; $g }
function Set-DistributionGroup { [CmdletBinding()] param($Identity, $RequireSenderAuthenticationEnabled, $HiddenFromAddressListsEnabled) if (-not (Finde $script:T.gruppen $Identity)) { throw 'nicht gefunden' } }
function Get-DistributionGroupMember { [CmdletBinding()] param($Identity, $ResultSize) $script:T.mitglieder | ForEach-Object { [pscustomobject]@{ PrimarySmtpAddress = $_ } } }
function Get-EXORecipient { [CmdletBinding()] param($Identity, $Properties) $m = Finde $script:T.postfaecher $Identity
  [pscustomobject]@{ EmailAddresses = @("SMTP:$($m.PrimarySmtpAddress)") + @($m.zusatz | ForEach-Object { "smtp:$_" }) } }
function Add-DistributionGroupMember { [CmdletBinding()] param($Identity, $Member) $m = Finde $script:T.postfaecher $Member
  if (-not $m) { throw "couldn't be found" }; if ($script:T.mitglieder -contains $m.PrimarySmtpAddress) { throw 'already a member' }
  $script:T.mitglieder = @($script:T.mitglieder) + $m.PrimarySmtpAddress; Sichern }
function Remove-DistributionGroupMember { [CmdletBinding()] param($Identity, $Member, [switch]$Confirm) $script:T.mitglieder = @($script:T.mitglieder | Where-Object { $_ -ne $Member }); Sichern }
function Get-Mailbox { [CmdletBinding()] param($Identity) Finde $script:T.postfaecher $Identity }
function New-Mailbox { [CmdletBinding()] param([switch]$Shared, $Name, $DisplayName, $Alias)
  $m = [pscustomobject]@{ Guid = 'neues-postfach'; Name = $Name; Alias = $Alias; PrimarySmtpAddress = "$Alias@firma.example"; zusatz = @() }
  $script:T.postfaecher = @($script:T.postfaecher) + $m; Sichern; $m }
function Set-Mailbox { [CmdletBinding()] param($Identity, $HiddenFromAddressListsEnabled) }
'''


@pytest.fixture
def exchange(werte, monkeypatch, tmp_path):
    if not shutil.which("pwsh"):
        pytest.skip("pwsh fehlt")
    import re
    datei, zert = tmp_path / "exo.json", tmp_path / "zert"
    zert.write_text("x")
    monkeypatch.setattr(setup_wizard, "_AUTH_CERT_PATH", zert)
    monkeypatch.setattr(setup_wizard.config, "CLIENT_ID", "1")
    monkeypatch.setenv("EXO", str(datei))
    echt = subprocess.run

    def run(cmd, **kw):
        pfad = cmd[cmd.index("-File") + 1]
        text = open(pfad, encoding="utf-8-sig").read()
        text, n = re.subn(r"\$cert = \[System.*?KeySet\)\)\n", "$cert = $null\n", text, flags=re.S)
        assert n == 1
        kopf, _, rest = text.partition("\n") if text.startswith("param(") else ("", "", text)
        open(pfad, "w", encoding="utf-8-sig").write(kopf + "\n" + EXO + rest)
        return echt(cmd, **kw, env=dict(os.environ))
    monkeypatch.setattr(setup_wizard.subprocess, "run", run)

    def stand(**d):
        datei.write_text(json.dumps({"gruppen": [], "mitglieder": [], "postfaecher": [], **d}))
        return lambda: json.loads(datei.read_text())
    return stand


UMBENANNT = {"Guid": "g-77", "Name": "Meldungen276", "Alias": "Meldungen", "PrimarySmtpAddress": "meldungen@firma.example",
             "zusatz": ["mustergatewaynotifications@firma.example"]}
PF = {"Guid": "p-1", "Name": "x", "Alias": "meldung", "PrimarySmtpAddress": NEU, "zusatz": ["MusterGateway-Notification@firma.example", ALT]}


@pytest.mark.parametrize("gemerkt", [{"NOTIFICATION_DG_EMAIL": "MusterGatewayNotifications@firma.example"},
                                     {aa.KENNUNGEN: {"gruppe": "g-77"}, "NOTIFICATION_DG_EMAIL": "weg@firma.example"}])
def test_speichern_nach_umbenennung_legt_keine_zweite_gruppe_an(werte, exchange, gemerkt):
    werte.update(gemerkt)
    lesen = exchange(gruppen=[UMBENANNT], postfaecher=[PF], mitglieder=[NEU])
    for _ in range(2):
        r = setup_wizard.run_notification_dg_update([ALT], False)
        assert r["ok"] and r["email"] == "meldungen@firma.example" and r["fehler"] == 0, r
        d = lesen()
        assert len(d["gruppen"]) == 1 and d["mitglieder"] == [NEU], "Empfänger unter alter Adresse bleibt Mitglied"
    assert aa.kennungen()["gruppe"] == "g-77"
    assert setup_wizard.run_notification_dg_lesen()["email"] == "meldungen@firma.example"


def test_erste_anlage_der_gruppe(werte, exchange):
    lesen = exchange(postfaecher=[PF])
    r = setup_wizard.run_notification_dg_update([NEU, "gibtsnicht@firma.example"], False)
    assert r["ok"] and r["fehler"] == 1 and lesen()["mitglieder"] == [NEU] and lesen()["gruppen"][0]["Name"] == "Muster Gateway - Notification recipients"


def test_benachrichtigungspostfach_umbenannt_wird_wiedergefunden(werte, exchange):
    werte["NOTIFICATION_MAILBOX"] = "MusterGateway-Notification@firma.example"
    lesen = exchange(postfaecher=[PF])
    r = setup_wizard.run_create_notification_mailbox()
    assert r["ok"] and r["email"] == NEU and len(lesen()["postfaecher"]) == 1 and aa.kennungen()["eigenes_postfach"] == "p-1"


def test_bewusst_gewaehltes_anderes_postfach_ist_nicht_gemeint(werte, exchange):
    werte["NOTIFICATION_MAILBOX"] = "max@firma.example"
    lesen = exchange(postfaecher=[{**PF, "PrimarySmtpAddress": "max@firma.example", "zusatz": []}])
    r = setup_wizard.run_create_notification_mailbox()
    assert r["email"] == "MusterGateway-Notification@firma.example" and len(lesen()["postfaecher"]) == 2
