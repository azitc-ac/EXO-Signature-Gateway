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
    throw ("NAME-PASST-NICHT: Nichts angelegt. In Exchange gibt es schon Objekte dieses Gateways unter einem anderen " +
           "Namen (Connector: " + ($andere -join ', ') + "). Neue unter '$GatewayName' stünden daneben, die alten " +
           "griffen weiter. Trag unter Einstellungen → Gateway-Name wieder '" + $frueher[0] + "' ein, oder entferne " +
           "die alten Objekte zuerst mit dem Rückbau.")
}
