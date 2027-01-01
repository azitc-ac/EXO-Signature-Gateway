"""Gibt es in Exchange schon Objekte dieses Gateways unter einem anderen Namen (Gateway umbenannt), legen
„Connector neu einrichten“ und die S/MIME-Regeln nichts unter dem neuen Namen an. Sonst entstünden zweite Connectoren
und aktive Regeln neben den alten, die weiter greifen. Läuft in echtem pwsh, die Exchange-Cmdlets sind Attrappen."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ORDNER = Path(__file__).resolve().parents[1] / "app" / "scripts"
HOST = "gw.firma.example"

ATTRAPPEN = r'''
$lage = Get-Content -Raw -LiteralPath $env:ANDERE_LAGE | ConvertFrom-Json
function Import-Module { }
function Connect-ExchangeOnline { }
function Disconnect-ExchangeOnline { [CmdletBinding()] param($Confirm) }
function Get-OutboundConnector { [CmdletBinding()] param($Identity)
    $alle = @($lage.connectoren)
    if ($Identity) { return ($alle | Where-Object { $_.Name -eq $Identity }) }
    return $alle }
function Get-TransportRule { [CmdletBinding()] param($Identity, $ResultSize)
    if ($Identity) { return }
    return @($lage.regeln) }
function Get-InboundConnector { [CmdletBinding()] param($Identity) }
function Get-DistributionGroup { [CmdletBinding()] param($Identity) }
function Get-DistributionGroupMember { [CmdletBinding()] param($Identity, $ResultSize) }
'''


def _pwsh():
    if not shutil.which("pwsh"):
        pytest.skip("pwsh nicht installiert")


def _connector(name, host=HOST, vermerk=True):
    return {"Name": name, "Identity": name, "SmartHosts": [host], "Comment": "##Managed by X, last update: 2027-01-01##" if vermerk else ""}


def _lage(tmp_path, connectoren, regeln=()):
    (tmp_path / "lage.json").write_text(json.dumps({"connectoren": connectoren, "regeln": list(regeln)}), encoding="utf-8")
    (tmp_path / "geschrieben.log").write_text("", encoding="utf-8")
    return {**os.environ, "ANDERE_LAGE": str(tmp_path / "lage.json"), "ANDERE_LOG": str(tmp_path / "geschrieben.log")}


@pytest.mark.parametrize("connectoren, erwartet", [
    ([_connector("GW Neu - Outbound"), _connector("GW Alt - Outbound")], ["GW Alt - Outbound"]),
    ([_connector("GW Neu - Outbound")], []),
    ([_connector("Fremd - Outbound", host="mx.partner.example")], []),          # anderes Ziel
    ([_connector("Von Hand", vermerk=False)], []),                               # ohne Vermerk nicht unseres
    ([_connector("GW Alt - Outbound", host=" gw.firma.example ")], ["GW Alt - Outbound"]),
])
def test_erkennung(tmp_path, connectoren, erwartet):
    _pwsh()
    skript = tmp_path / "t.ps1"
    skript.write_text(ATTRAPPEN + f". '{ORDNER / 'andere_namen.ps1'}'\n"
                      f"ConvertTo-Json -Compress -InputObject @(Eigene-UnterAnderemNamen 'GW Neu' '{HOST}')\n",
                      encoding="utf-8")
    p = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(skript)], capture_output=True, text=True,
                       timeout=60, env=_lage(tmp_path, connectoren))
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout.strip() or "[]") == erwartet


def _vorbereitet(tmp_path, datei: str) -> Path:
    """Das echte Skript ohne Zertifikat, mit Attrappen; jedes New-/Set-/Enable-Cmdlet meldet sich."""
    text = (ORDNER / datei).read_text(encoding="utf-8").replace("#Requires -Modules ExchangeOnlineManagement", "")
    anfang = text.index("$cert = ")
    ende = text.index("Connect-ExchangeOnline", anfang)
    # Zertifikat nur als Attrappe: Die Skripte lesen danach Subject und HasPrivateKey.
    text = text[:anfang] + "$cert = [pscustomobject]@{ Subject = 'CN=Test'; HasPrivateKey = $true }\n" + text[ende:]
    anker = "$ErrorActionPreference = 'Stop'\n"
    assert text.count(anker) == 1
    schreibend = sorted(set(re.findall(r"\b((?:New|Set|Enable|Disable|Remove|Add)-[A-Z][A-Za-z]+)", text)) - {"Set-StrictMode"})
    text = text.replace(anker, anker + ATTRAPPEN + "".join(
        f"function {c} {{ [IO.File]::AppendAllText($env:ANDERE_LOG, \"GESCHRIEBEN {c}`n\") }}\n" for c in schreibend), 1)
    text = text.replace("(Join-Path $PSScriptRoot 'andere_namen.ps1')", f"'{ORDNER / 'andere_namen.ps1'}'")
    ziel = tmp_path / datei
    ziel.write_text(text, encoding="utf-8")
    return ziel


@pytest.mark.parametrize("datei, argumente", [
    ("setup_exo_connector.ps1", ["-SmtpProxyHostname", HOST]),
    ("setup_smime_rules.ps1", ["-Hostname", HOST, "-ConnectorName", "GW Neu - Outbound"]),
])
def test_einrichtung_legt_unter_neuem_namen_nichts_an(tmp_path, datei, argumente):
    _pwsh()
    skript = _vorbereitet(tmp_path, datei)
    p = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(skript), "-AppId", "a",
                        "-Organization", "firma.onmicrosoft.com", "-CertPath", "/x", "-GatewayName", "GW Neu", *argumente],
                       capture_output=True, text=True, timeout=120,
                       env=_lage(tmp_path, [_connector("GW Alt - Outbound")]))
    aus = p.stdout + p.stderr
    assert p.returncode != 0 and "NAME-PASST-NICHT" in aus and "wieder 'GW Alt' ein" in aus, aus
    assert "Rückbau" not in aus, "unter dem neuen Namen hilft der Rückbau nicht"
    assert (tmp_path / "geschrieben.log").read_text(encoding="utf-8") == "", aus


def test_pruefung_steht_vor_dem_ersten_schreibenden_aufruf():
    for datei in ("setup_exo_connector.ps1", "setup_smime_rules.ps1"):
        code = "\n".join(z for z in (ORDNER / datei).read_text(encoding="utf-8").splitlines()
                         if not z.lstrip().startswith("#"))
        stopp = code.index("Stopp-BeiAnderemNamen")
        erster = min(m.start() for m in re.finditer(r"\b(?:New|Set|Enable|Remove|Add)-[A-Z][A-Za-z]+", code)
                     if m.group(0) != "Set-StrictMode")
        assert stopp < erster, datei


def test_setup_wizard_gibt_den_hostnamen_mit():
    quelle = (ORDNER.parent / "setup_wizard.py").read_text(encoding="utf-8")
    block = quelle[quelle.index('script = Path("/app/scripts/setup_smime_rules.ps1")'):]
    block = block[:block.index("subprocess.run(")]
    assert '"-Hostname", (settings_store.get("PUBLIC_HOSTNAME") or "").strip()' in block


@pytest.mark.parametrize("datei, argumente", [
    ("setup_exo_connector.ps1", ["-SmtpProxyHostname", HOST]),
    ("setup_smime_rules.ps1", ["-Hostname", HOST, "-ConnectorName", "GW Neu - Outbound"]),
])
def test_ohne_andere_namen_geht_es_weiter(tmp_path, datei, argumente):
    _pwsh()
    skript = _vorbereitet(tmp_path, datei)
    p = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(skript), "-AppId", "a",
                        "-Organization", "firma.onmicrosoft.com", "-CertPath", "/x", "-GatewayName", "GW Neu", *argumente],
                       capture_output=True, text=True, timeout=120,
                       env=_lage(tmp_path, [_connector("GW Neu - Outbound")]))
    aus = p.stdout + p.stderr
    assert "NAME-PASST-NICHT" not in aus and "GESCHRIEBEN" in (tmp_path / "geschrieben.log").read_text(encoding="utf-8"), aus


@pytest.mark.parametrize("datei, argumente", [
    ("setup_exo_connector.ps1", ["-SmtpProxyHostname", HOST]),
    ("setup_smime_rules.ps1", ["-Hostname", HOST, "-ConnectorName", "GW Neu - Outbound"]),
])
def test_beide_saetze_nennt_die_alten_objekte_in_reihenfolge(tmp_path, datei, argumente):
    """Umbenannt UND mit einer früheren Fassung neu eingerichtet: Zurückstellen sperrte dann den neuen Satz. Die Meldung
    nennt, was unter dem anderen Namen von Hand weg muss, Regeln vor Connectoren, und die Voraussetzung davor."""
    _pwsh()
    skript = _vorbereitet(tmp_path, datei)
    regeln = [{"Name": "Route via GW Alt (Signatur)", "State": "Enabled", "RouteMessageOutboundConnector": "GW Alt - Outbound"},
              {"Name": "GW Alt - SMIME Signed Inbound", "State": "Disabled", "RouteMessageOutboundConnector": "GW Alt - Outbound"},
              {"Name": "Route via GW Neu (Signatur)", "State": "Enabled", "RouteMessageOutboundConnector": "GW Neu - Outbound"},
              {"Name": "Kundenregel", "State": "Enabled", "RouteMessageOutboundConnector": ""}]
    p = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(skript), "-AppId", "a",
                        "-Organization", "firma.onmicrosoft.com", "-CertPath", "/x", "-GatewayName", "GW Neu", *argumente],
                       capture_output=True, text=True, timeout=120,
                       env=_lage(tmp_path, [_connector("GW Neu - Outbound"), _connector("GW Alt - Outbound")], regeln))
    import ps_text
    # So, wie die Einrichtung es anzeigt; pwsh bricht lange Fehlertexte mit „ | “ am Zeilenanfang um.
    aus = " ".join(re.sub(r"\n\s*\|", " ", ps_text.ausgabe(p)).split())
    assert p.returncode != 0 and "NAME-PASST-NICHT" in aus, aus
    assert "'Route via GW Alt (Signatur)' (aktiv)" in aus and "'GW Alt - SMIME Signed Inbound' (deaktiviert)" in aus
    assert aus.index("Route via GW Alt (Signatur)") < aus.index("Connectoren 'GW Alt - Outbound'"), "Regeln vor Connectoren"
    assert "Route via GW Neu" not in aus and "Kundenregel" not in aus
    assert "Exchange Admin Center" in aus and "vollständig und aktiv" in aus and "wieder 'GW Alt' ein" not in aus
    assert (tmp_path / "geschrieben.log").read_text(encoding="utf-8") == ""
