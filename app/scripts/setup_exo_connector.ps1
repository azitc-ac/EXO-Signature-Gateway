#Requires -Modules ExchangeOnlineManagement
<#
.SYNOPSIS
    Creates the EXO Outbound Connector, Inbound Connector and Transport Rule
    for the EXO Signature Gateway loop-back architecture.

.PARAMETER AppId
    Application (client) ID of the EXO Signature Gateway app registration.

.PARAMETER Organization
    Initial tenant domain, e.g. "contoso.onmicrosoft.com".

.PARAMETER CertPath
    Path to the PFX file (no password) containing the auth certificate and private key.

.PARAMETER SmtpProxyHostname
    Public hostname of the SMTP proxy (e.g. "mail.contoso.com").
#>

param(
    [Parameter(Mandatory)][string]$AppId,
    [Parameter(Mandatory)][string]$Organization,
    [Parameter(Mandatory)][string]$CertPath,
    [Parameter(Mandatory)][string]$SmtpProxyHostname,
    [string]$GatewayName = "EXO Signature Gateway",
    [string]$LoopHeader = "X-Sig-Applied",
    # Muster der Loop-Ausnahme: je Installation eigen (loop_detector.marker_muster).
    # Vorgabe "1" nur für Aufrufe ohne Parameter (alte Fassung).
    [string]$LoopPattern = "1",
    # Name der Signatur-Regel — kommt aus der EINEN Python-Quelle (waechter_regel.regelname()).
    # RuleNameOld = frueherer Name (waechter_regel.basis_regelname()) fuer die einmalige
    # In-place-Umbenennung. Leer = defensiver Rueckfall auf die abgeleitete Form.
    [string]$RuleName = "",
    [string]$RuleNameOld = "",
    [switch]$SkipInboundConnector
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Write-Step([string]$msg) { Write-Host "[EXO-SETUP] $msg" -ForegroundColor Cyan }
function Write-OK([string]$msg)   { Write-Host "[OK] $msg"         -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "[WARN] $msg"       -ForegroundColor Yellow }

$managedBy = "##Managed by $GatewayName, last update: $(Get-Date -Format 'yyyy-MM-dd HH:mm')##"

# ── Load certificate (PFX, no password) ──────────────────────────────────────
Write-Step "Loading certificate from $CertPath"

$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    $CertPath,
    [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet -bor
     [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::Exportable)
)

Write-OK "Certificate loaded: $($cert.Subject) (HasPrivateKey=$($cert.HasPrivateKey))"

if (-not $cert.HasPrivateKey) {
    throw "PFX does not contain a private key — re-run Step 3 (Azure login) to regenerate."
}

# ── Connect to Exchange Online ────────────────────────────────────────────────
Write-Step "Connecting to Exchange Online (app-only) org=$Organization"

Connect-ExchangeOnline `
    -AppId $AppId `
    -Certificate $cert `
    -Organization $Organization `
    -ShowBanner:$false `
    -ShowProgress:$false

Write-OK "Connected to Exchange Online"

# Eigene Objekte unter anderem Namen: dann nichts anlegen (andere_namen.ps1).
. (Join-Path $PSScriptRoot 'andere_namen.ps1')
Stopp-BeiAnderemNamen $GatewayName $SmtpProxyHostname

# ── Outbound Connector ────────────────────────────────────────────────────────
Write-Step "Checking Outbound Connector..."

$outName = "$GatewayName - Outbound"
$existing = Get-OutboundConnector -Identity $outName -ErrorAction SilentlyContinue

if ($existing) {
    Write-Warn "Outbound Connector '$outName' exists — updating SmartHosts"
    Set-OutboundConnector `
        -Identity $outName `
        -SmartHosts @($SmtpProxyHostname) `
        -TlsDomain $SmtpProxyHostname `
        -Enabled $true `
        -Comment $managedBy
    Write-OK "Outbound Connector updated"
} else {
    New-OutboundConnector `
        -Name $outName `
        -ConnectorType OnPremises `
        -IsTransportRuleScoped $true `
        -UseMxRecord $false `
        -SmartHosts @($SmtpProxyHostname) `
        -TlsSettings DomainValidation `
        -TlsDomain $SmtpProxyHostname `
        -Enabled $true `
        -Comment $managedBy | Out-Null
    Write-OK "Outbound Connector created → $SmtpProxyHostname"
}

# Retrieve the connector identity (GUID) to use in the Transport Rule.
# Using the GUID avoids propagation race conditions with name-based lookup.
$outConnector = $null
for ($i = 0; $i -lt 6; $i++) {
    $outConnector = Get-OutboundConnector -Identity $outName -ErrorAction SilentlyContinue
    if ($outConnector) { break }
    Write-Step "Waiting for connector to propagate… ($($i+1)/6)"
    Start-Sleep -Seconds 10
}
if (-not $outConnector) { throw "Outbound Connector '$outName' not found after waiting." }
$outConnectorId = $outConnector.Identity
Write-OK "Connector identity resolved: $outConnectorId"

# ── Inbound Connector (SMTP-Modus only) ───────────────────────────────────────
if ($SkipInboundConnector) {
    Write-Warn "Inbound Connector skipped (not needed for Graph/IMAP mode)"
} else {
    Write-Step "Checking Inbound Connector..."
    $inName = "$GatewayName - Inbound"
    $existingIn = Get-InboundConnector -Identity $inName -ErrorAction SilentlyContinue
    if ($existingIn) {
        Write-Warn "Inbound Connector '$inName' exists — updating TLS"
        Set-InboundConnector `
            -Identity $inName `
            -RequireTls $true `
            -TlsSenderCertificateName $SmtpProxyHostname `
            -Enabled $true `
            -Comment $managedBy
        Write-OK "Inbound Connector updated"
    } else {
        New-InboundConnector `
            -Name $inName `
            -ConnectorType OnPremises `
            -SenderDomains @("*") `
            -RequireTls $true `
            -TlsSenderCertificateName $SmtpProxyHostname `
            -Enabled $true `
            -Comment $managedBy | Out-Null
        Write-OK "Inbound Connector created ← $SmtpProxyHostname (TLS required)"
    }
}

# ── Distribution Group (Absender-Gate der Regel) ──────────────────────────────
# Die Regel wird von Anfang an auf die Verteilerliste der aktiven Postfächer
# gefiltert (FromMemberOf) — die Bedingung ist FESTER Regelbestandteil, nicht
# etwas, das ein späterer Schritt nachreicht. Die Liste wird hier (leer) angelegt;
# eine leere Liste matcht niemanden (ausfallsicher). Mitglieder + Aktivierung
# pflegt danach update_mailbox_dg.ps1 (gleiche DG, gleiche Parameter).
$dgName = "$GatewayName - Enabled Mailboxes"
if (-not (Get-DistributionGroup -Identity $dgName -ErrorAction SilentlyContinue)) {
    Write-Step "Creating Distribution Group '$dgName' (leer, Gate der Regel)..."
    New-DistributionGroup -Name $dgName -Type Distribution `
        -MemberJoinRestriction Closed -MemberDepartRestriction Closed | Out-Null
    Start-Sleep -Seconds 5
    Write-OK "Distribution Group created (leer)"
} else {
    Write-OK "Distribution Group exists: $dgName"
}
# Aus den Adresslisten ausblenden: reines Betriebs-Objekt (Gate der Transportregel),
# im Adressbuch irrelevant. Idempotent, auch fuer bestehende Gruppen bei Re-Runs.
Set-DistributionGroup -Identity $dgName -HiddenFromAddressListsEnabled $true -ErrorAction SilentlyContinue

# ── Transport Rule ────────────────────────────────────────────────────────────
Write-Step "Checking Transport Rule..."

# Regelname aus der EINEN Quelle (Parameter); defensiver Rueckfall auf die
# abgeleitete Form, falls der Aufrufer ihn (noch) nicht mitgibt.
$ruleName = if ($RuleName) { $RuleName } else { "Route via $GatewayName (Signatur)" }

# Migration: bestehende Installationen trugen den Signatur-Weg unter dem frueheren
# Namen ohne "(Signatur)". In-place umbenennen (Set-TransportRule -Name), damit
# Regel-ID/Prioritaet/Zustand erhalten bleiben — nichts wird geloescht/neu angelegt.
if ($RuleNameOld -and $RuleNameOld -ne $ruleName) {
    if (-not (Get-TransportRule -Identity $ruleName -ErrorAction SilentlyContinue)) {
        if (Get-TransportRule -Identity $RuleNameOld -ErrorAction SilentlyContinue) {
            Set-TransportRule -Identity $RuleNameOld -Name $ruleName | Out-Null
            Write-OK "Transport Rule umbenannt: '$RuleNameOld' -> '$ruleName'"
        }
    }
}

$existingRule = Get-TransportRule -Identity $ruleName -ErrorAction SilentlyContinue

# Absender-Gate: FromScope InOrganization PLUS FromMemberOf (die eben angelegte,
# zunächst leere DG). Die DL-Bedingung ist FESTER Regelbestandteil ab Anlage.
# KEINE empfängerbezogene Bedingung (SentToScope o.ä.): Exchange spaltet
# Mehr-Empfänger-Mails im Categorizer auf (Bifurkation); eine Empfänger-Bedingung
# ließe die interne Fork am Gateway vorbei.
if ($existingRule) {
    Write-Warn "Transport Rule '$ruleName' exists — updating gate + comment + Loop-Header + Calendaring-Ausnahme"
    # -FromMemberOf @($dgName) STELLT das Gate wieder her, falls es in der
    # Regel fehlt (z.B. nach einem `-FromMemberOf $null`). Ohne
    # Gate matcht die Regel jeden internen Absender → Mailausfall.
    # -SentToScope $null heilt eine alt-installierte Regel mit der verbotenen
    # Empfänger-Bedingung (idempotent, wenn sie bereits fehlt).
    # -ExceptIfHeaderContainsMessageHeader 'Auto-Submitted' + Wort 'auto' nimmt
    # Auto-Antworten (OOF/auto-generated, RFC 3834) von der Gateway-Route aus:
    # Exchange versendet sie NATIV. Ohne diese Ausnahme läuft die OOF eines
    # DL-Postfachs durchs Gateway, hat aber leeren Absender (MAIL FROM:<>) — der
    # Smarthost verweigert einem leeren Absender das Relay an externe Domains
    # (451 4.4.4), die Antwort landet still in der Warteschlange. OOF werden nie
    # signiert, verlieren durch die Umgehung also nichts. 'auto' matcht
    # auto-generated/auto-replied/auto-notified, lässt 'no' (normale Post) frei.
    Set-TransportRule -Identity $ruleName -Comments $managedBy `
        -FromMemberOf @($dgName) `
        -SentToScope $null `
        -ExceptIfHeaderMatchesMessageHeader $LoopHeader `
        -ExceptIfHeaderMatchesPatterns $LoopPattern `
        -ExceptIfMessageTypeMatches Calendaring `
        -ExceptIfHeaderContainsMessageHeader "Auto-Submitted" `
        -ExceptIfHeaderContainsWords "auto" | Out-Null
    Write-OK "Transport Rule gate=$dgName + Loop-Header ($LoopHeader) + Calendaring- & Auto-Antwort-Ausnahme aktualisiert"
} else {
    # Von Anfang an mit FromMemberOf-Gate (leere DG → matcht niemanden) UND
    # DEAKTIVIERT (doppelt ausfallsicher). update_mailbox_dg.ps1 pflegt Mitglieder
    # und aktiviert die Regel, sobald es aktive Postfächer gibt. Ein erneutes
    # Setup einer bereits AKTIVEN Regel lässt deren Zustand unberührt (der
    # Aktualisieren-Zweig fasst -Enabled nicht an).
    # Rang 0 mit Absicht: Exchange wertet Regeln nach Rang aus. Stünde eine Regel mit „Weitere Regeln nicht verarbeiten“
    # davor, ginge die Post, auf die sie zutrifft, ohne Signatur hinaus, bei S/MIME-Postfächern unverschlüsselt. Rückt später
    # eine solche Regel davor, meldet das die Prüfung regel_vorrang.py (docs/hintergruende.md, „Rang der Gateway-Regeln“).
    New-TransportRule `
        -Name $ruleName `
        -FromScope InOrganization `
        -FromMemberOf @($dgName) `
        -ExceptIfHeaderMatchesMessageHeader $LoopHeader `
        -ExceptIfHeaderMatchesPatterns $LoopPattern `
        -ExceptIfMessageTypeMatches Calendaring `
        -ExceptIfHeaderContainsMessageHeader "Auto-Submitted" `
        -ExceptIfHeaderContainsWords "auto" `
        -RouteMessageOutboundConnector $outConnectorId `
        -Priority 0 `
        -Comments $managedBy `
        -Enabled $false `
        -Mode Enforce | Out-Null
    Write-OK "Transport Rule created (Gate=$dgName, DEAKTIVIERT bis Postfächer eingerichtet; priority 0, Kalender-Einladungen + Auto-Antworten ausgenommen)"
}

# ── Done ──────────────────────────────────────────────────────────────────────
Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue

Write-OK "Setup complete."
Write-Host ""
Write-Host "Mail flow:"
if ($SkipInboundConnector) {
    # Graph/IMAP-Modus: Re-inject ohne Inbound-Connector/Smarthost ($inName ist hier nicht gesetzt)
    Write-Host "  EXO → [$outName] → Gateway"
    Write-Host "  Gateway → EXO (Graph API sendMail / IMAP APPEND, kein Port 25)"
} else {
    Write-Host "  EXO → [$outName] → $SmtpProxyHostname:25"
    Write-Host "  $SmtpProxyHostname:25 → EXO Smarthost → [$inName] → Delivery"
}
Write-Host ""
Write-Host "Loop prevention: header ${LoopHeader} matching $LoopPattern (set by the gateway before re-inject)"
Write-Host "Forwarding: FromScope=InOrganization ensures only internally-composed mails are routed"
