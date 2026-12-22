"""Mitgliederabgleich mit einem Alias in der Soll-Liste: Das Postfach bleibt Mitglied, auch bei wiederholten Läufen.

Läuft gegen ein nachgebautes Exchange: Mitglieder heißen dort immer nach der Hauptadresse, `Add` löst Aliase auf und
meldet „already a member“."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parent.parent / "app" / "scripts" / "dg_mitglieder.ps1"
ATTRAPPEN = r'''
$script:T = Get-Content -Raw $env:EXO | ConvertFrom-Json
$script:Rufe = @()
function Haupt($a) { foreach ($m in $script:T.postfaecher) { if ($m.alle -contains "$a".ToLower()) { return $m.alle[0] } } throw "The operation couldn't be performed because object '$a' couldn't be found" }
function Get-DistributionGroupMember { [CmdletBinding()] param($Identity, $ResultSize) $script:T.mitglieder | ForEach-Object { [pscustomobject]@{ PrimarySmtpAddress = $_ } } }
function Get-EXORecipient { [CmdletBinding()] param($Identity, $Properties) $script:Rufe += "sieht nach $Identity"
  if ($script:T.gestoert) { throw 'Rate limit' }
  $h = Haupt $Identity; $m = $script:T.postfaecher | Where-Object { $_.alle[0] -eq $h }
  [pscustomobject]@{ EmailAddresses = @('SIP:x@y') + @("SMTP:$($m.alle[0])") + @($m.alle | Select-Object -Skip 1 | ForEach-Object { "smtp:$_" }) } }
function Add-DistributionGroupMember { [CmdletBinding()] param($Identity, $Member) $h = Haupt $Member
  if ($script:T.mitglieder -contains $h) { throw "The recipient '$Member' is already a member of the group" }
  $script:T.mitglieder = @($script:T.mitglieder) + $h }
function Remove-DistributionGroupMember { [CmdletBinding()] param($Identity, $Member, [switch]$Confirm) $script:T.mitglieder = @($script:T.mitglieder | Where-Object { $_ -ne (Haupt $Member) }) }
function Update-DistributionGroupMember { [CmdletBinding()] param($Identity, $Members, [switch]$Confirm) $script:Rufe += 'sammel'; $script:T.mitglieder = @($Members | ForEach-Object { Haupt $_ } | Select-Object -Unique) }
'''
POSTFAECHER = [["a@firma.example"], ["b@firma.example", "b.alt@firma.example"], ["meldung@firma.example", "gateway@firma.example"],
               ["weg@firma.example"]]


@pytest.fixture
def abgleich(tmp_path):
    if not shutil.which("pwsh"):
        pytest.skip("pwsh fehlt")

    def lauf(soll, mitglieder, laeufe=1, gestoert=False, postfaecher=POSTFAECHER):
        datei = tmp_path / "exo.json"
        datei.write_text(json.dumps({"postfaecher": [{"alle": p} for p in postfaecher], "mitglieder": mitglieder, "gestoert": gestoert}))
        skript = tmp_path / "lauf.ps1"
        liste = ",".join(f"'{s}'" for s in soll)
        skript.write_text(ATTRAPPEN + f"\n. '{SKRIPT}'\n$nach = @()\n"
                          + f"1..{laeufe} | ForEach-Object {{ $r = Sync-DgMitglieder -Identity 'G' -Soll @({liste}); $nach += ,@($script:T.mitglieder) }}\n"
                          + "'ERG' + (ConvertTo-Json -Compress -Depth 5 @{ nach = $nach; fehler = $r.Fehler; rufe = $script:Rufe })\n",
                          encoding="utf-8-sig")
        r = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(skript)], capture_output=True, text=True,
                           timeout=60, env={**os.environ, "EXO": str(datei)})
        assert "ERG{" in r.stdout, r.stdout + r.stderr
        d = json.loads(r.stdout.split("ERG", 1)[1].splitlines()[0])
        d["nach"] = [sorted(n) for n in d["nach"]]
        return d
    return lauf


def test_alias_in_der_liste_wirft_das_postfach_nie_hinaus(abgleich):
    d = abgleich(["a@firma.example", "gateway@firma.example"], ["a@firma.example", "meldung@firma.example"], laeufe=4)
    assert d["nach"] == [["a@firma.example", "meldung@firma.example"]] * 4 and d["fehler"] == 0


def test_neu_ueber_alias_aufgenommen_und_nicht_gewuenschtes_entfernt(abgleich):
    d = abgleich(["a@firma.example", "GATEWAY@firma.example"], ["a@firma.example", "weg@firma.example"], laeufe=3)
    assert d["nach"] == [["a@firma.example", "meldung@firma.example"]] * 3


def test_haupt_und_alias_zugleich_in_der_liste(abgleich):
    d = abgleich(["b@firma.example", "b.alt@firma.example"], ["b@firma.example", "weg@firma.example"], laeufe=2)
    assert d["nach"] == [["b@firma.example"]] * 2


def test_nicht_nachsehbar_bleibt_mitglied_und_zaehlt_als_fehler(abgleich):
    d = abgleich(["a@firma.example", "gateway@firma.example"], ["a@firma.example", "meldung@firma.example"], gestoert=True)
    assert "meldung@firma.example" in d["nach"][0] and d["fehler"] == 1


def test_ohne_neue_adresse_wird_nicht_nachgesehen(abgleich):
    """Hunderte Postfächer auf einmal abgeschaltet: kein Aufruf je Mitglied."""
    d = abgleich(["a@firma.example"], ["a@firma.example", "weg@firma.example"])
    assert d["nach"] == [["a@firma.example"]] and not d["rufe"]


def test_sammelaufruf_mit_alias(abgleich):
    viele = [[f"n{i}@firma.example"] for i in range(25)]
    d = abgleich([p[0] for p in viele] + ["gateway@firma.example"], ["meldung@firma.example", "weg@firma.example"], laeufe=2,
                 postfaecher=POSTFAECHER + viele)
    soll = sorted([p[0] for p in viele] + ["meldung@firma.example"])
    assert d["nach"] == [soll, soll] and "sammel" in d["rufe"]


def test_app_scope_fuehrt_hauptadressen(monkeypatch):
    import app_bereich
    import exo_mailboxes
    import sende_identitaeten
    import settings_store
    import setup_wizard
    werte = {"NOTIFICATION_MAILBOX": "Gateway@firma.example", app_bereich.SCHALTER: True,
             "MAILBOX_CONFIG": {"g": {"sig": True, "primary": "a@firma.example"}}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", werte.update)
    monkeypatch.setattr(sende_identitaeten, "liste", lambda: [])
    monkeypatch.setattr(exo_mailboxes, "_cache", [{"primary": p[0], "addresses": p, "type": "SharedMailbox"} for p in POSTFAECHER])
    assert setup_wizard._app_scope_adressen() == ["a@firma.example", "meldung@firma.example"]
    app_bereich.merken(True, '[STAND]{"policy":true,"fremd":0,"rbac":["Application Mail.Send","Application Mail.ReadWrite"],'
                             '"mitglieder":["a@firma.example","meldung@firma.example"]}', [])
    assert app_bereich.bewerten()[0] == "ok"
    monkeypatch.setattr(exo_mailboxes, "_cache", [])            # nach einem Neustart noch leer
    assert setup_wizard._app_scope_adressen() == ["a@firma.example", "gateway@firma.example"]
