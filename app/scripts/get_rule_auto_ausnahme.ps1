# get_rule_auto_ausnahme.ps1
# READ-ONLY: Ausnahmen der Gateway-Routing-Regeln lesen — Auto-Antworten
# (ExceptIfHeaderContainsMessageHeader + ExceptIfHeaderContainsWords) und
# Kalenderelemente (ExceptIfMessageTypeMatches).
# RuleName = kommagetrennte Liste (regel_auto_ausnahme.regelnamen()); fehlende
# Regeln werden mit found=$false gemeldet. Ausgabe: eine JSON-Zeile.
param(
    [string]$AppId,
    [string]$CertPath,
    [string]$Organization,
    [string]$RuleName,
    # Hostname des Gateways: Leitet eine Regel mit ANDEREM Namen über einen Connector dorthin, steht sie in `andere`.
    [string]$Hostname = ''
)

$ErrorActionPreference = 'Stop'

try {
    $cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
        $CertPath, [string]$null,
        [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet)
    Connect-ExchangeOnline -AppId $AppId -Certificate $cert -Organization $Organization `
        -ShowBanner:$false -ShowProgress:$false -ErrorAction Stop
} catch {
    Write-Output (@{ ok = $false; error = "connect: $($_.Exception.Message)" } | ConvertTo-Json -Compress)
    exit 0
}

try {
    # Ganze Liste statt -Identity mit unterdrücktem Fehler: „nicht da“ und „nicht lesbar“ sind zweierlei.
    $alle = @(Get-TransportRule -ResultSize Unlimited -ErrorAction Stop)
    $regeln = @()
    foreach ($name in ($RuleName -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
        $r = $alle | Where-Object { [string]$_.Name -eq $name } | Select-Object -First 1
        if (-not $r) { $regeln += @{ name = $name; found = $false }; continue }
        $regeln += @{ name = $name; found = $true
                      header = [string]$r.ExceptIfHeaderContainsMessageHeader
                      words = @($r.ExceptIfHeaderContainsWords | ForEach-Object { [string]$_ })
                      message_types = @($r.ExceptIfMessageTypeMatches | ForEach-Object { [string]$_ }) }
    }
    $andere = @()
    if ($Hostname -and -not @($regeln | Where-Object { $_.found }).Count) {
        $wege = @(Get-OutboundConnector -ErrorAction Stop | Where-Object { @($_.SmartHosts | ForEach-Object { [string]$_ }) -contains $Hostname } |
            ForEach-Object { [string]$_.Name; [string]$_.Identity; [string]$_.Guid })
        $andere = @($alle | Where-Object { $_.RouteMessageOutboundConnector -and $wege -contains [string]$_.RouteMessageOutboundConnector -and
                                           [string]$_.FromScope -eq 'InOrganization' } | ForEach-Object { [string]$_.Name })
    }
    Write-Output (@{ ok = $true; regeln = $regeln; andere = $andere } | ConvertTo-Json -Compress -Depth 4)
} catch {
    Write-Output (@{ ok = $false; error = "rule: $($_.Exception.Message)" } | ConvertTo-Json -Compress)
} finally {
    Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
}
