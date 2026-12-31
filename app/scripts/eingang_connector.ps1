# eingang_connector.ps1
# Eingangs-Connector dieses Gateways lesen, samt der Frage, ob in den letzten Tagen Post darüber kam (-Aktion lesen,
# ändert nichts), oder ihn entfernen (-Aktion entfernen). RuleName = Name des Connectors (eingang_connector.name()).
# Ausgabe: eine JSON-Zeile.
#
# Get-MessageTraceV2 kennt keinen Filter nach Connector. Der Name steht nur in den Details des Empfangsereignisses
# („InboundConnectorData=Name=…“ im Feld Data). Deshalb erst nach der Ausgangsadresse des Gateways filtern, dann je
# Nachricht die Details lesen, höchstens -Hoechstens, die neuesten zuerst.
param(
    [string]$AppId,
    [string]$CertPath,
    [string]$Organization,
    [string]$RuleName,
    [string]$GatewayName,
    [ValidateSet('lesen', 'entfernen')][string]$Aktion = 'lesen',
    [string]$Ip = '',
    [int]$Tage = 7,
    [int]$Hoechstens = 30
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
    # Über die ganze Liste statt -Identity: So ist „nicht da“ von „Abfrage gescheitert“ zu unterscheiden.
    $c = @(Get-InboundConnector -ErrorAction Stop | Where-Object { [string]$_.Name -ceq $RuleName }) | Select-Object -First 1
    if (-not $c) { Write-Output (@{ ok = $true; found = $false } | ConvertTo-Json -Compress); return }
    $vermerk = ([string]$c.Comment).StartsWith("##Managed by $GatewayName, last update", [StringComparison]::Ordinal)

    if ($Aktion -eq 'entfernen') {
        if (-not $vermerk) { throw 'Der Connector trägt nicht den Vermerk dieses Gateways.' }
        Remove-InboundConnector -Identity $RuleName -Confirm:$false -ErrorAction Stop
        Write-Output (@{ ok = $true; found = $true; entfernt = $true } | ConvertTo-Json -Compress)
        return
    }

    $aus = @{ ok = $true; found = $true; vermerk = $vermerk; treffer = 0; letzter = ''; gelesen = 0; gesamt = 0; ohne_details = 0
        zertifikat = "$($c.TlsSenderCertificateName)"; aus = ($c.Enabled -eq $false) }
    if ($vermerk -and $Ip) {
        $bis = (Get-Date).ToUniversalTime()
        $mails = @(Get-MessageTraceV2 -StartDate $bis.AddDays(-$Tage) -EndDate $bis -FromIP $Ip -ResultSize 5000 -ErrorAction Stop |
            Group-Object { [string]$_.MessageTraceId } |
            ForEach-Object { $_.Group | Sort-Object Received -Descending | Select-Object -First 1 } |
            # Zuletzt sortieren: Group-Object gibt die Gruppen nicht in der Reihenfolge der Eingabe zurück.
            Sort-Object Received -Descending)
        $aus.gesamt = $mails.Count
        $gesucht = @("InboundConnectorData=Name=$RuleName", "InboundConnectorData=Name=$([System.Security.SecurityElement]::Escape($RuleName))")
        foreach ($m in @($mails | Select-Object -First $Hoechstens)) {
            $aus.gelesen++
            $details = @(Get-MessageTraceDetailV2 -MessageTraceId $m.MessageTraceId -RecipientAddress $m.RecipientAddress -ErrorAction Stop)
            if (-not $details.Count) { $aus.ohne_details++; continue }
            $data = ($details | ForEach-Object { [string]$_.Data }) -join "`n"
            if (@($gesucht | Where-Object { $data.IndexOf($_, [StringComparison]::OrdinalIgnoreCase) -ge 0 }).Count) {
                $aus.treffer++
                if (-not $aus.letzter) { $aus.letzter = ([datetime]$m.Received).ToString('yyyy-MM-ddTHH:mm:ssZ') }
            }
        }
    }
    Write-Output ($aus | ConvertTo-Json -Compress)
} catch {
    Write-Output (@{ ok = $false; error = "connector: $($_.Exception.Message)" } | ConvertTo-Json -Compress)
} finally {
    Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
}
