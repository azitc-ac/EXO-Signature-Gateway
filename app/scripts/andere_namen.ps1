# Eigene Objekte dieses Gateways unter einem ANDEREN Namen (etwa nach einer Umbenennung des Gateways): Outbound-
# Connectoren mit dem eigenen Hostnamen als Ziel und dem Vermerk „##Managed by …“, deren Name nicht zum eingestellten
# Gateway-Namen passt. Solange es sie gibt, legen Einrichtung und Regelabgleich nichts unter dem neuen Namen an: Es
# entstünden zweite Connectoren und Regeln neben den alten, die weiter greifen (geteilt von setup_exo_connector,
# setup_smime_rules, setup_rule_split; geprüft in tests/test_andere_namen.py).

function Eigene-UnterAnderemNamen([string]$GatewayName, [string]$Hostname) {
    $h = ([string]$Hostname).Trim()
    if (-not $h) { return @() }
    $soll = "$GatewayName - Outbound"
    return @(Get-OutboundConnector -ErrorAction Stop | Where-Object {
            [string]$_.Name -ne $soll -and
            (@($_.SmartHosts | ForEach-Object { ([string]$_).Trim() }) -contains $h) -and
            ([string]$_.Comment).StartsWith('##Managed by ', [StringComparison]::Ordinal) } |
        ForEach-Object { [string]$_.Name })
}

function Stopp-BeiAnderemNamen([string]$GatewayName, [string]$Hostname) {
    $andere = @(Eigene-UnterAnderemNamen $GatewayName $Hostname)
    if ($andere.Count -eq 0) { return }
    $frueher = @($andere | ForEach-Object { $_ -replace ' - Outbound$', '' })
    $h = ([string]$Hostname).Trim()
    $eigener = @(Get-OutboundConnector -ErrorAction Stop | Where-Object {
            [string]$_.Name -eq "$GatewayName - Outbound" -and (@($_.SmartHosts | ForEach-Object { ([string]$_).Trim() }) -contains $h) })
    if ($eigener.Count -eq 0) {
        # Nur der Satz unter dem früheren Namen: Der richtige Weg ist, den Namen zurückzustellen.
        throw ("NAME-PASST-NICHT: Nichts angelegt. Die Objekte dieses Gateways stehen in Exchange unter dem Namen '" +
               $frueher[0] + "' (Connector: " + ($andere -join ', ') + "). Neue unter '$GatewayName' stünden daneben, die " +
               "alten griffen weiter. Trag unter Einstellungen → Gateway-Name wieder '" + $frueher[0] + "' ein.")
    }
    # Beide Sätze da: Der unter dem anderen Namen muss von Hand weg, in der Reihenfolge Regeln vor Connectoren.
    $connIds = @($andere) + @(Get-OutboundConnector -ErrorAction Stop | Where-Object { $andere -contains [string]$_.Name } |
        ForEach-Object { [string]$_.Identity })
    $regeln = @(Get-TransportRule -ResultSize Unlimited -ErrorAction Stop | Where-Object {
            $connIds -contains [string]$_.RouteMessageOutboundConnector } |
        ForEach-Object { "'" + $_.Name + "' (" + $(if ([string]$_.State -eq 'Enabled') { 'aktiv' } else { 'deaktiviert' }) + ")" })
    throw ("NAME-PASST-NICHT: Nichts angelegt. In Exchange stehen die Objekte dieses Gateways doppelt, unter '$GatewayName' " +
           "und unter '" + ($frueher -join "', '") + "'. Entferne die unter dem anderen Namen im Exchange Admin Center in " +
           "dieser Reihenfolge: zuerst die Transportregeln " + $(if ($regeln.Count) { $regeln -join ', ' } else { '(keine gefunden)' }) +
           ", danach die Connectoren '" + ($andere -join "', '") + "'. Vorher muss der Satz unter '$GatewayName' " +
           "vollständig und aktiv sein (Connector, aktive Transportregel, gefüllte Verteilerliste), sonst geht Post am " +
           "Gateway vorbei.")
}
