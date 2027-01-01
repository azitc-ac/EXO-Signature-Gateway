"""Rückbau: Leitet eine aktive Regel unter anderem Namen zu diesem Gateway (etwa nach einer Umbenennung), wird nichts
entfernt — sie leitete danach an ein Gateway, das es nicht mehr gibt. Dasselbe, wenn der Dienstprinzipal nicht lesbar
ist. Das Skript läuft in echtem pwsh, die Exchange-Cmdlets sind Attrappen."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parents[1] / "app" / "scripts" / "rueckbau.ps1"
GW, HOST = "GW Neu", "gw.firma.example"
VERMERK = f"##Managed by {GW}, last update: 2027-01-01"

ATTRAPPEN = r'''
$lage = Get-Content -Raw -LiteralPath $env:RUECKBAU_LAGE | ConvertFrom-Json
# Fehlerformen wie Exchange Online: „nicht gefunden“ ist eine System.Exception mit
# Kategorie NotSpecified; erkennbar nur am Typ der Ausnahme auf dem Server in Data['RemoteException'].
function ExoFehler([string]$typ, [string]$text) {
    $e = [System.Exception]::new("||" + $text)
    $e.Data['RemoteException'] = [pscustomobject]@{ TypeName = $typ }
    throw $e
}
function NichtDa($id) {
    ExoFehler 'Microsoft.Exchange.Configuration.Tasks.ManagementObjectNotFoundException' ("The operation couldn't be performed because object '" + $id + "' couldn't be found on 'srv'.")
}
function Pruef-Lesefehler($id) {
    if (@($lage.lesefehler) -contains $id) { throw ("Drosselung beim Lesen von " + $id) }           # ohne RemoteException
    if (@($lage.serverfehler) -contains $id) {
        ExoFehler 'Microsoft.Exchange.Data.Storage.ConnectionFailedTransientException' ("Server nicht erreichbar: " + $id) }
}
function Import-Module { }
function Connect-ExchangeOnline { }
function Disconnect-ExchangeOnline { [CmdletBinding()] param($Confirm) }
function Get-TransportRule { [CmdletBinding()] param($Identity, $ResultSize)
    $alle = @($lage.regeln)
    if ($Identity) { Pruef-Lesefehler $Identity; $t = @($alle | Where-Object { $_.Name -eq $Identity }); if ($t) { return $t[0] }; NichtDa $Identity; return }
    if ($lage.regeln_fehler) { throw $lage.regeln_fehler }
    return $alle }
function Get-OutboundConnector { [CmdletBinding()] param($Identity)
    $alle = @($lage.connectoren)
    if ($Identity) { Pruef-Lesefehler $Identity; $t = @($alle | Where-Object { $_.Name -eq $Identity }); if ($t) { return $t[0] }; NichtDa $Identity; return }
    return $alle }
function Get-InboundConnector { [CmdletBinding()] param($Identity) Pruef-Lesefehler $Identity; NichtDa $Identity }
function Get-DistributionGroup { [CmdletBinding()] param($Identity) Pruef-Lesefehler $Identity; NichtDa $Identity }
# Ohne vorhandene Richtlinie meldet Exchange „nicht gefunden“ statt einer leeren Liste.
function Get-ApplicationAccessPolicy { [CmdletBinding()] param() Pruef-Lesefehler 'AAP'; NichtDa 'OU=firma' }
function Get-ServicePrincipal { [CmdletBinding()] param()
    if ($lage.sp_fehler) { throw $lage.sp_fehler }
    @() }
function Get-ManagementScope { [CmdletBinding()] param($Identity) Pruef-Lesefehler $Identity; NichtDa $Identity }
function Get-ManagementRoleAssignment { [CmdletBinding()] param($RoleAssignee) @() }
function Get-MailboxPermission { [CmdletBinding()] param($Identity) }
function Get-RemoteDomain { [CmdletBinding()] param($Identity) Pruef-Lesefehler $Identity; NichtDa $Identity }
function Remove-TransportRule { [CmdletBinding()] param($Identity, $Confirm) "ENTFERNT Transportregel $Identity" }
function Remove-OutboundConnector { [CmdletBinding()] param($Identity, $Confirm) "ENTFERNT Connector $Identity" }
'''


def _skript(tmp_path: Path, ohne: tuple = ()) -> Path:
    text = SKRIPT.read_text(encoding="utf-8")
    anfang = text.index("$cert = ")
    ende = text.index("try {", anfang)
    anker = "$ErrorActionPreference = 'Stop'\n"
    assert text.count(anker) == 1 and text.index(anker) < anfang
    text = text[:anfang] + text[ende:]
    attrappen = ATTRAPPEN
    for cmdlet in ohne:                  # Cmdlet fehlt in der Sitzung (der App fehlt die Rolle)
        zeile = next(z for z in attrappen.splitlines() if z.startswith(f"function {cmdlet} "))
        attrappen = attrappen.replace(zeile + "\n", "")
    text = text.replace(anker, anker + attrappen, 1)
    datei = tmp_path / "rueckbau_test.ps1"
    datei.write_text(text, encoding="utf-8")
    return datei


def _regel(name, conn, aktiv=True, vermerk=""):
    return {"Name": name, "State": "Enabled" if aktiv else "Disabled", "RouteMessageOutboundConnector": conn,
            "Comments": vermerk, "FromMemberOf": []}


def _lauf(tmp_path, *, alt_aktiv=True, auch="", sp_fehler="", regeln_fehler="", ausfuehren=True, hostname=HOST,
          lesefehler=(), serverfehler=(), ohne=()):
    if not shutil.which("pwsh"):
        pytest.skip("pwsh nicht installiert")
    lage = {"regeln": [_regel(f"Route via {GW} (Signatur)", f"{GW} - Outbound", vermerk=VERMERK),
                       _regel("Route via GW Alt (Signatur)", "GW Alt - Outbound", aktiv=alt_aktiv),
                       _regel("Fremde Regel", "Anderer Connector")],
            "connectoren": [{"Name": f"{GW} - Outbound", "SmartHosts": [HOST], "Comment": VERMERK},
                            {"Name": "GW Alt - Outbound", "SmartHosts": [HOST.upper()], "Comment": ""},
                            {"Name": "Anderer Connector", "SmartHosts": ["mx.partner.example"], "Comment": ""}],
            "sp_fehler": sp_fehler, "regeln_fehler": regeln_fehler, "lesefehler": list(lesefehler),
            "serverfehler": list(serverfehler)}
    (tmp_path / "lage.json").write_text(json.dumps(lage), encoding="utf-8")
    befehl = ["pwsh", "-NoLogo", "-NonInteractive", "-NoProfile", "-File", str(_skript(tmp_path, ohne)),
              "-GatewayName", GW, "-AppId", "app-1", "-Organization", "firma.onmicrosoft.com", "-Hostname", hostname]
    if auch:                                     # wie rueckbau.py: als Datei, eine Zeile je Name
        (tmp_path / "auch.txt").write_text(auch + "\n", encoding="utf-8")
        befehl += ["-AuchRegelnFile", str(tmp_path / "auch.txt")]
    if ausfuehren:
        befehl += ["-Ausfuehren", "-Bestaetigung", GW]
    p = subprocess.run(befehl, capture_output=True, text=True, timeout=120,
                       env={**__import__("os").environ, "RUECKBAU_LAGE": str(tmp_path / "lage.json")})
    return p.returncode, p.stdout + p.stderr


def test_aktive_regel_unter_altem_namen_verhindert_jedes_entfernen(tmp_path):
    rc, aus = _lauf(tmp_path)
    assert rc == 3, aus
    assert "ENTFERNT" not in aus
    assert "Aktive Regel 'Route via GW Alt (Signatur)'" in aus and "--auch-regel" in aus
    assert "Fremde Regel" not in aus, "Regeln zu anderen Zielen gehen den Rückbau nichts an"


def test_ausdruecklich_gewaehlt_wird_mitentfernt(tmp_path):
    rc, aus = _lauf(tmp_path, auch="Route via GW Alt (Signatur)")
    assert rc == 0, aus
    assert f"ENTFERNT Transportregel Route via {GW} (Signatur)" in aus
    assert "ENTFERNT Transportregel Route via GW Alt (Signatur)" in aus
    assert "ENTFERNT Connector GW Alt - Outbound" not in aus, "fremd benannter Connector bleibt"


def test_deaktivierte_regel_haelt_nicht_auf_und_bleibt(tmp_path):
    rc, aus = _lauf(tmp_path, alt_aktiv=False)
    assert rc == 0, aus
    assert f"ENTFERNT Transportregel Route via {GW} (Signatur)" in aus
    assert "ENTFERNT Transportregel Route via GW Alt" not in aus


@pytest.mark.parametrize("lage, grund", [({"sp_fehler": "Zugriff verweigert"}, "Dienstprinzipal nicht lesbar"),
                                         ({"regeln_fehler": "Drosselung"}, "Regeln und Connectoren nicht lesbar"),
                                         ({"hostname": ""}, "Hostname des Gateways fehlt")])
def test_lesefehler_bricht_vor_dem_ersten_entfernen_ab(tmp_path, lage, grund):
    rc, aus = _lauf(tmp_path, auch="Route via GW Alt (Signatur)", **lage)
    assert rc == 3 and grund in aus and "ENTFERNT" not in aus, aus


def test_vorschau_nennt_das_hindernis(tmp_path):
    rc, aus = _lauf(tmp_path, ausfuehren=False)
    assert rc == 0 and "NICHT ENTFERNBAR" in aus and "Vorschau — nichts geändert." in aus and "ENTFERNT" not in aus


def test_python_reicht_hostname_und_auswahl_durch():
    import rueckbau
    p = rueckbau.parameter({"PUBLIC_HOSTNAME": " gw.firma.example "}, "/tmp/l.txt")
    assert p[p.index("-Hostname") + 1] == "gw.firma.example"
    quelle = Path(rueckbau.__file__).read_text(encoding="utf-8")
    assert '"-AuchRegelnFile", auch]' in quelle and "ps_text.listendatei([n.strip() for n in a.auch_regel" in quelle


def test_nicht_gefunden_ist_kein_hindernis(tmp_path):
    """Die meisten gesuchten Objekte gibt es nicht (Inbound-Connector, Gruppen, Scope, Richtlinien): das hält nicht auf."""
    rc, aus = _lauf(tmp_path, auch="Route via GW Alt (Signatur)")
    assert rc == 0 and "nicht lesbar" not in aus, aus
    assert f"ENTFERNT Transportregel Route via {GW} (Signatur)" in aus


@pytest.mark.parametrize("objekt", [f"Route via {GW} (Signatur)", f"{GW} - Outbound", f"{GW} - Enabled Mailboxes",
                                    "Castle ACME", "AAP"])
def test_anderer_serverfehler_verhindert_jedes_entfernen(tmp_path, objekt):
    """Ein Fehler vom Server mit anderem Typ als „nicht gefunden“ ist „nicht lesbar“."""
    rc, aus = _lauf(tmp_path, auch="Route via GW Alt (Signatur)", serverfehler=[objekt])
    assert rc == 3 and "nicht lesbar" in aus and "ENTFERNT" not in aus, aus


@pytest.mark.parametrize("objekt", [f"Route via {GW} (Signatur)", f"{GW} - Outbound", f"{GW} - Enabled Mailboxes",
                                    "Castle ACME"])
def test_lesefehler_bei_einem_objekt_verhindert_jedes_entfernen(tmp_path, objekt):
    """Besonders die eigene Regel: Fehlte sie wegen eines Lesefehlers in der Liste, entfernte der Rückbau den Connector,
    auf den sie weiter zeigt."""
    rc, aus = _lauf(tmp_path, auch="Route via GW Alt (Signatur)", lesefehler=[objekt])
    assert rc == 3 and "nicht lesbar" in aus and objekt in aus, aus
    assert "ENTFERNT" not in aus, aus


@pytest.mark.parametrize("cmdlet", ["Get-InboundConnector", "Get-DistributionGroup", "Get-ManagementScope",
                                    "Get-RemoteDomain", "Get-ApplicationAccessPolicy"])
def test_fehlendes_cmdlet_ist_nicht_lesbar(tmp_path, cmdlet):
    """Ein fehlendes Cmdlet hat in PowerShell die Kategorie ObjectNotFound. Es heißt aber „nicht lesbar“, nicht „nicht da“."""
    rc, aus = _lauf(tmp_path, auch="Route via GW Alt (Signatur)", ohne=(cmdlet,))
    assert rc == 3 and "nicht lesbar" in aus and "ENTFERNT" not in aus, aus
