# Rückbau: Objekte DIESES Gateways in Exchange Online finden — und nur auf
# ausdrücklichen Wunsch entfernen.
#
# Ohne -Ausfuehren ändert das Skript NICHTS (reine Vorschau). Mit -Ausfuehren
# muss -Bestaetigung genau den Gateway-Namen enthalten (Tippschutz).
#
# Erkennung, nie per Wildcard oder Präfix (im selben Tenant stehen oft Objekte
# anderer Gateways mit ähnlichen Namen):
#   * Namen exakt aus dem Gateway-Namen gebildet, wie die Einrichtung sie anlegt
#     (Gleichlauf mit den Python-Quellen: tests/test_rueckbau.py).
#   * „Vermerk“: Comments/Comment beginnt mit „##Managed by <Name>, last update“
#     bzw. „##Managed by <Name> (Split), last update“.
#   * „Anker“: ein Objekt ohne Vermerk verweist eindeutig auf etwas Eigenes —
#     die Verteilerliste steht im FromMemberOf einer Regel mit Vermerk; Policy,
#     Scope und Rollenzuweisungen gehören zur App-ID dieses Gateways.
#   * „Name passt, kein Vermerk“ und „unklar“ werden angezeigt, nie entfernt.
#
# Reihenfolge beim Entfernen (die Regel braucht immer ihr FromMemberOf-Gate):
# erst die Regeln, dann die Connectoren, dann Zugriffsrechte, zuletzt Gruppen.
# Eine Gruppe vor ihrer Regel zu löschen, ließe eine Regel ohne Gate zurück.
param(
    [Parameter(Mandatory = $true)][string]$GatewayName,
    [Parameter(Mandatory = $true)][string]$AppId,
    [Parameter(Mandatory = $true)][string]$Organization,
    [string]$CertPath = "/app/data/auth.pfx",
    [string]$RuleSig = "",
    [string]$RuleSmime = "",
    [string]$Mailboxes = "",
    [string]$MailboxesFile = "",     # Liste als Datei statt als Argument (Linux: 128 KiB je Argument)
    # Nur zum Gegenprüfen: mit der Anmeldung eines ANDEREN Gateways im selben
    # Tenant nachsehen (lesend). Leer = mit -AppId anmelden.
    [string]$AnmeldeAppId = "",
    # Öffentlicher Hostname des Gateways: Ziel seiner Outbound-Connectoren. Damit werden Regeln unter einem anderen
    # Namen gefunden, die noch zu diesem Gateway leiten (etwa nach einer Umbenennung).
    [string]$Hostname = "",
    # Solche Regeln mitentfernen, nur ausdrücklich: Namen komma-getrennt, genau wie in der Vorschau.
    [string]$AuchRegeln = "",
    [string]$AuchRegelnFile = "",    # dasselbe als Datei, eine Zeile je Name (so ruft rueckbau.py auf)
    [switch]$Ausfuehren,
    [string]$Bestaetigung = ""
)

$ErrorActionPreference = 'Stop'
if ($MailboxesFile) { $Mailboxes = (@(Get-Content -LiteralPath $MailboxesFile -Encoding UTF8) -join ',') }
$gw = $GatewayName.Trim()
if (-not $gw) { throw "Gateway-Name fehlt." }
if ($Ausfuehren -and $Bestaetigung -cne $gw) {
    throw "Zum Entfernen muss -Bestaetigung genau den Gateway-Namen enthalten."
}

$funde = New-Object System.Collections.Generic.List[object]
$hindernisse = New-Object System.Collections.Generic.List[string]   # solange eines besteht, wird nichts entfernt
$auch = @($AuchRegeln -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if ($AuchRegelnFile) { $auch += @(Get-Content -LiteralPath $AuchRegelnFile -Encoding UTF8 | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
function Fund($typ, $name, $klasse, $grund, $entfernen, $id = $null) {
    $funde.Add([pscustomobject]@{ typ = $typ; name = $name; klasse = $klasse; grund = $grund; entfernen = $entfernen; id = $(if ($id) { [string]$id } else { [string]$name }) })
}
# Lesen mit Unterscheidung: Existiert das Objekt nicht, ist das ein Befund (nichts zu entfernen). Jeder andere Fehler
# (Drosselung, fehlendes Recht, fehlendes Cmdlet, Verbindung) ist ein Hindernis: Sonst fehlte etwa die eigene Regel in
# der Liste, und der Rückbau entfernte den Connector, auf den sie weiter zeigt. „Nicht gefunden“ erkennt nur der Typ
# der Ausnahme auf dem Server (Exception.Data['RemoteException'].TypeName). Kategorie, FullyQualifiedErrorId, Typ und
# Text sind bei Exchange Online allgemein, und ein fehlendes Cmdlet trägt die Kategorie ObjectNotFound.
# Auch Get-ApplicationAccessPolicy ohne vorhandene Richtlinie meldet so „nicht gefunden“ statt einer leeren Liste.
$NICHT_GEFUNDEN = 'Microsoft.Exchange.Configuration.Tasks.ManagementObjectNotFoundException'
function Ist-NichtGefunden($fehler) {
    $ex = $fehler.Exception
    if ($null -eq $ex -or $null -eq $ex.Data -or -not $ex.Data.Contains('RemoteException')) { return $false }
    $entfernt = $ex.Data['RemoteException']
    if ($null -eq $entfernt -or -not $entfernt.PSObject.Properties['TypeName']) { return $false }
    return [string]$entfernt.TypeName -eq $NICHT_GEFUNDEN
}
function Lies([string]$was, [scriptblock]$lesen) {
    try { return (& $lesen) }
    catch {
        if (Ist-NichtGefunden $_) { return $null }
        $hindernisse.Add($was + " nicht lesbar: " + $_.Exception.Message)
        return $null
    }
}
function Hat-Vermerk([string]$text) {
    if (-not $text) { return $false }
    $a = "##Managed by $gw, last update"
    $b = "##Managed by $gw (Split), last update"
    return ($text.StartsWith($a, [StringComparison]::Ordinal) -or $text.StartsWith($b, [StringComparison]::Ordinal))
}

# ── Namen (exakt; Gleichlauf mit waechter_regel, regel_split, regel_kennung,
#    setup_wizard — geprüft in tests/test_rueckbau.py) ─────────────────────────
$regelnamen = @(
    $(if ($RuleSig) { $RuleSig } else { "Route via $gw (Signatur)" }),
    $(if ($RuleSig) { $RuleSig } else { "Route via $gw" }),
    $(if ($RuleSmime) { $RuleSmime } else { "Route via $gw (S/MIME)" }),
    "$gw - SMIME Signed Inbound",
    "$gw - SMIME Encrypted Inbound"
) | Select-Object -Unique
$outName   = "$gw - Outbound"
$inName    = "$gw - Inbound"
$dgSig     = "$gw - Enabled Mailboxes"
$dgSmime   = "$gw - SMIME Mailboxes"
$grpScope  = "$gw - App Scope"
$rbacScope = "$grpScope - RBAC Scope"

$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    $CertPath, [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))
Import-Module ExchangeOnlineManagement
Connect-ExchangeOnline -AppId $(if ($AnmeldeAppId) { $AnmeldeAppId } else { $AppId }) -Certificate $cert -Organization $Organization -ShowBanner:$false 3>$null | Out-Null

try {
    # ── 1. Transportregeln ────────────────────────────────────────────────
    $regelnMitVermerk = @()
    foreach ($n in $regelnamen) {
        $r = Lies ("Transportregel '" + $n + "'") { Get-TransportRule -Identity $n -ErrorAction Stop }
        if (-not $r) { continue }
        if (Hat-Vermerk $r.Comments) {
            $regelnMitVermerk += $r
            Fund 'Transportregel' $n 'Vermerk' 'Comments' $true
        } else {
            Fund 'Transportregel' $n 'Name passt, kein Vermerk' ("Comments: " + [string]$r.Comments) $false
        }
    }
    $gateDGs = @($regelnMitVermerk | ForEach-Object { @($_.FromMemberOf) } | ForEach-Object { [string]$_ })

    # ── 1b. Regeln unter anderem Namen, die zu diesem Gateway leiten ──────
    # Nach dem Entfernen leiteten sie an ein Gateway, das es nicht mehr gibt: Post bliebe in der Warteschlange von
    # Exchange und käme als unzustellbar zurück. Deshalb wird dann nichts entfernt, außer sie sind ausdrücklich gewählt.
    if (-not $Hostname.Trim()) {
        $hindernisse.Add("Hostname des Gateways fehlt: Regeln unter anderem Namen, die zu ihm leiten, sind nicht prüfbar.")
    } else {
        try {
            $zumGateway = @(Get-OutboundConnector -ErrorAction Stop | Where-Object {
                @($_.SmartHosts | ForEach-Object { ([string]$_).Trim().ToLowerInvariant() }) -contains $Hostname.Trim().ToLowerInvariant() })
            foreach ($c in $zumGateway) {
                if ([string]$c.Name -ne $outName -and [string]$c.Name -ne $inName) {
                    Fund 'OutboundConnector' ([string]$c.Name) 'anderer Name' ("Ziel " + $Hostname + ", bleibt stehen") $false
                }
            }
            $connNamen = @($zumGateway | ForEach-Object { [string]$_.Name })
            foreach ($r in @(Get-TransportRule -ResultSize Unlimited -ErrorAction Stop)) {
                if ($regelnamen -contains [string]$r.Name) { continue }
                if ($connNamen -notcontains [string]$r.RouteMessageOutboundConnector) { continue }
                $wohin = "leitet über '" + $r.RouteMessageOutboundConnector + "' zu diesem Gateway"
                if ([string]$r.State -ne 'Enabled') {
                    Fund 'Transportregel' ([string]$r.Name) 'anderer Name, deaktiviert' $wohin ($auch -contains [string]$r.Name)
                } elseif ($auch -contains [string]$r.Name) {
                    Fund 'Transportregel' ([string]$r.Name) 'anderer Name, ausdrücklich gewählt' $wohin $true
                } else {
                    Fund 'Transportregel' ([string]$r.Name) 'anderer Name, AKTIV' $wohin $false
                    $hindernisse.Add("Aktive Regel '" + $r.Name + "' " + $wohin + ".")
                }
            }
        } catch {
            $hindernisse.Add("Regeln und Connectoren nicht lesbar: " + $_.Exception.Message)
        }
    }

    # ── 2. Connectoren ────────────────────────────────────────────────────
    foreach ($c in @(@{ t = 'OutboundConnector'; n = $outName; o = (Lies ("Connector '" + $outName + "'") { Get-OutboundConnector -Identity $outName -ErrorAction Stop }) },
                     @{ t = 'InboundConnector';  n = $inName;  o = (Lies ("Connector '" + $inName + "'") { Get-InboundConnector -Identity $inName -ErrorAction Stop }) })) {
        if (-not $c.o) { continue }
        if (Hat-Vermerk $c.o.Comment) { Fund $c.t $c.n 'Vermerk' 'Comment' $true }
        else { Fund $c.t $c.n 'Name passt, kein Vermerk' ("Comment: " + [string]$c.o.Comment) $false }
    }

    # ── 3. Verteilerlisten der Regeln ─────────────────────────────────────
    foreach ($n in @($dgSig, $dgSmime)) {
        $g = Lies ("Verteilerliste '" + $n + "'") { Get-DistributionGroup -Identity $n -ErrorAction Stop }
        if (-not $g) { continue }
        $ids = @([string]$g.Name, [string]$g.DisplayName, [string]$g.Alias, [string]$g.PrimarySmtpAddress, [string]$g.Identity)
        $verankert = @($gateDGs | Where-Object { $ids -contains $_ }).Count -gt 0
        if ($verankert) { Fund 'Verteilerliste' $n 'Anker' 'FromMemberOf einer Regel mit Vermerk' $true }
        else { Fund 'Verteilerliste' $n 'Name passt, kein Vermerk' 'keine Regel mit Vermerk verweist darauf' $false }
    }

    # ── 4. App-Zugriff: Policy, Gruppe, RBAC-Scope, Rollen, Dienstprinzipal ─
    $aap = @(Lies 'Zugriffsrichtlinien der Apps' { Get-ApplicationAccessPolicy -ErrorAction Stop } | Where-Object { $_ -and [string]$_.AppId -eq $AppId })
    $scopeGrp = Lies ("Gruppe '" + $grpScope + "'") { Get-DistributionGroup -Identity $grpScope -ErrorAction Stop }
    foreach ($p in $aap) {
        $passt = $scopeGrp -and (@([string]$scopeGrp.Name, [string]$scopeGrp.PrimarySmtpAddress, [string]$scopeGrp.Identity, [string]$scopeGrp.DistinguishedName) -contains [string]$p.ScopeName)
        if ($passt) { Fund 'ApplicationAccessPolicy' ("$AppId → " + $p.ScopeName) 'Anker' 'App-ID dieses Gateways, Scope = eigene Gruppe' $true $p.Identity }
        else { Fund 'ApplicationAccessPolicy' ("$AppId → " + $p.ScopeName) 'unklar' 'App-ID dieses Gateways, Scope ist nicht die eigene Gruppe' $false $p.Identity }
    }
    # Ein Lesefehler ist nicht „kein Dienstprinzipal“: FullAccess und Rollen fehlten sonst still in der Liste.
    $sp = $null
    try { $sp = Get-ServicePrincipal -ErrorAction Stop | Where-Object { [string]$_.AppId -eq $AppId } | Select-Object -First 1 }
    catch { $hindernisse.Add("Dienstprinzipal nicht lesbar, FullAccess und Rollen wären nicht erfasst: " + $_.Exception.Message) }
    $scope = Lies ("Verwaltungsbereich '" + $rbacScope + "'") { Get-ManagementScope -Identity $rbacScope -ErrorAction Stop }
    $scopeVerankert = $false
    if ($scope) {
        $scopeVerankert = $scopeGrp -and ([string]$scope.RecipientFilter -eq ("MemberOfGroup -eq '" + ($scopeGrp.DistinguishedName -replace "'", "''") + "'"))
        if ($scopeVerankert) { Fund 'ManagementScope' $rbacScope 'Anker' 'Filter = eigene App-Scope-Gruppe' $true }
        else { Fund 'ManagementScope' $rbacScope 'Name passt, kein Vermerk' ("Filter: " + [string]$scope.RecipientFilter) $false }
    }
    if ($sp) {
        foreach ($ra in @(Lies 'Rollenzuweisungen der App' { Get-ManagementRoleAssignment -RoleAssignee $sp.ObjectId -ErrorAction Stop } | Where-Object { $_ })) {
            if ($scope -and [string]$ra.CustomResourceScope -eq $rbacScope) {
                Fund 'RoleAssignment' $ra.Name 'Anker' ("Rolle " + $ra.Role + " am eigenen Scope") $true
            } else {
                Fund 'RoleAssignment' $ra.Name 'unklar' ("Rolle " + $ra.Role + ", Scope '" + $ra.CustomResourceScope + "'") $false
            }
        }
        # FullAccess des Dienstprinzipals (Graph++ / IMAP) auf den Gateway-Postfächern
        $mbx = @($Mailboxes -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        foreach ($m in $mbx) {
            $perm = Lies ("Postfachrechte '" + $m + "'") { Get-MailboxPermission -Identity $m -ErrorAction Stop } |
                Where-Object { [string]$_.User -eq [string]$sp.ObjectId -or [string]$_.User -eq [string]$sp.Identity -or [string]$_.User -eq [string]$sp.DisplayName }
            if ($perm) { Fund 'FullAccess' $m 'Anker' 'Dienstprinzipal der App dieses Gateways' $true }
        }
        Fund 'ServicePrincipal (EXO)' ("$AppId (" + $sp.DisplayName + ")") 'Anker' 'App-ID dieses Gateways' $true $sp.Identity
    }
    if ($scopeGrp) {
        $verankert = @($aap | Where-Object { @([string]$scopeGrp.Name, [string]$scopeGrp.PrimarySmtpAddress, [string]$scopeGrp.Identity, [string]$scopeGrp.DistinguishedName) -contains [string]$_.ScopeName }).Count -gt 0
        if ($verankert -or $scopeVerankert) { Fund 'Sicherheitsgruppe' $grpScope 'Anker' 'Scope der Policy/des RBAC-Scopes dieser App' $true }
        else { Fund 'Sicherheitsgruppe' $grpScope 'Name passt, kein Vermerk' 'keine Policy dieser App verweist darauf' $false }
    }

    # ── 5. Gemeinsam genutzt: nie entfernen ──────────────────────────────
    if (Lies "Remotedomäne 'Castle ACME'" { Get-RemoteDomain -Identity 'Castle ACME' -ErrorAction Stop }) {
        Fund 'RemoteDomain' 'Castle ACME' 'unklar' 'kann von mehreren Gateways im Tenant genutzt werden' $false
    }

    # ── Ausgabe ──────────────────────────────────────────────────────────
    ""
    "Rückbau-Vorschau für '$gw' (App $AppId, $Organization)"
    $funde | Sort-Object typ, name | Format-Table typ, name, klasse, entfernen, grund -AutoSize -Wrap | Out-String -Width 220
    $funde | Group-Object klasse | ForEach-Object { "{0}: {1}" -f $_.Name, $_.Count }
    ""
    "Handarbeit (nicht Teil des Skripts):"
    "  - Entra: Haupt-App und Bootstrap-App samt Zertifikaten, Geheimnissen und Zustimmungen"
    "  - Integrierte Apps (Add-ins) und Teams-App im Katalog"
    "  - OWA-Signaturen und Abwesenheitstexte in den Postfächern"
    "  - Geteilte Postfächer des Gateways (Benachrichtigung, Absender-Identitäten) — Inhalt prüfen"
    "  - Wächter: Azure-Ressourcen und dessen Dienstprinzipal/Rolle in Exchange"
    "  - DNS-Einträge, TLS-Zertifikat, S/MIME-Zertifikate (Widerruf nie automatisch), Hub-Abo"
    "  - On-Prem (Hybrid): EWS-Gruppe, Scope und Zuweisung im lokalen Exchange"
    "  - RemoteDomain 'Castle ACME', falls kein anderes Gateway sie nutzt"
    if ($hindernisse.Count) {
        ""
        "NICHT ENTFERNBAR, solange das gilt:"
        $hindernisse | ForEach-Object { "  - " + $_ }
        "  Eine aktive Regel unter anderem Namen entfernst du mit, indem du ihren Namen ausdrücklich angibst"
        "  (--auch-regel ""<Name>""), oder du schaltest sie vorher in Exchange ab."
    }
    "RUECKBAU-JSON: " + (ConvertTo-Json -InputObject $funde.ToArray() -Depth 3 -Compress)

    if (-not $Ausfuehren) { "Vorschau — nichts geändert."; return }
    if ($hindernisse.Count) { "Abgebrochen vor dem ersten Entfernen — nichts geändert."; exit 3 }   # finally meldet trotzdem ab

    # ── Entfernen in fester Reihenfolge ──────────────────────────────────
    $weg = @($funde | Where-Object { $_.entfernen })
    function Schritt($typ, [scriptblock]$tun) {
        foreach ($f in @($weg | Where-Object { $_.typ -eq $typ })) {
            try { & $tun $f; "[OK] entfernt: $typ $($f.name)" }
            catch { "[FEHLER] $typ $($f.name): $($_.Exception.Message)" }
        }
    }
    Schritt 'Transportregel'          { param($f) Remove-TransportRule -Identity $f.name -Confirm:$false }
    Schritt 'OutboundConnector'       { param($f) Remove-OutboundConnector -Identity $f.name -Confirm:$false }
    Schritt 'InboundConnector'        { param($f) Remove-InboundConnector -Identity $f.name -Confirm:$false }
    Schritt 'RoleAssignment'          { param($f) Remove-ManagementRoleAssignment -Identity $f.name -Confirm:$false }
    Schritt 'ManagementScope'         { param($f) Remove-ManagementScope -Identity $f.name -Confirm:$false }
    Schritt 'ApplicationAccessPolicy' { param($f) Remove-ApplicationAccessPolicy -Identity $f.id -Confirm:$false }
    Schritt 'FullAccess'              { param($f) Remove-MailboxPermission -Identity $f.name -User $sp.ObjectId -AccessRights FullAccess -Confirm:$false }
    Schritt 'Verteilerliste'          { param($f) Remove-DistributionGroup -Identity $f.name -BypassSecurityGroupManagerCheck -Confirm:$false }
    Schritt 'Sicherheitsgruppe'       { param($f) Remove-DistributionGroup -Identity $f.name -BypassSecurityGroupManagerCheck -Confirm:$false }
    Schritt 'ServicePrincipal (EXO)'  { param($f) Remove-ServicePrincipal -Identity $f.id -Confirm:$false }
} finally {
    Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue | Out-Null
}
