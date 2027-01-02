# get_rule_vorrang.ps1
# READ-ONLY: alle Transportregeln mit Rang, Zustand, Modus und StopRuleProcessing, für regel_vorrang.py.
# RuleName wird nicht gebraucht (gemeinsamer Aufruf über waechter_regel.ps_regelskript). Ausgabe: eine JSON-Zeile.
param(
    [string]$AppId,
    [string]$CertPath,
    [string]$Organization,
    [string]$RuleName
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
    # Ganze Liste mit -ErrorAction Stop: Ein Lesefehler ist kein „keine Regel“.
    $regeln = @(Get-TransportRule -ResultSize Unlimited -ErrorAction Stop | ForEach-Object {
        @{ name = [string]$_.Name; prioritaet = [int]$_.Priority; state = [string]$_.State; mode = [string]$_.Mode
           stop = [bool]$_.StopRuleProcessing } })
    Write-Output (@{ ok = $true; regeln = $regeln } | ConvertTo-Json -Compress -Depth 4)
} catch {
    Write-Output (@{ ok = $false; error = "rule: $($_.Exception.Message)" } | ConvertTo-Json -Compress)
} finally {
    Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
}
