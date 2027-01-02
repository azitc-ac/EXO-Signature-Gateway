#Requires -Modules ExchangeOnlineManagement
<#
.SYNOPSIS
    Bypass-Wächter: pflegt ZWEI Routing-Wege statt einem.

    - Signatur-Weg (bypass-fähig): Regel "Route via <GatewayName> (Signatur)" + DG
      "<GatewayName> - Enabled Mailboxes" — nur reine Signatur-Postfächer.
    - S/MIME-Weg (Warte-Regel): Regel "Route via <GatewayName> (S/MIME)" + DG
      "<GatewayName> - SMIME Mailboxes" — verschlüsselungsfähige Postfächer.

    Der externe Wächter darf im Ausfall NUR den Signatur-Weg abschalten; der
    S/MIME-Weg bleibt an, damit verschlüsselungsfähige Post in der Queue wartet
    (statt unverschlüsselt hinauszugehen).

    Invarianten (wie setup_exo_connector/update_mailbox_dg): das FromMemberOf-Gate
    ist IMMER gesetzt (nie geleert); eine Regel ist genau dann aktiv, wenn ihre DG
    Mitglieder hat; keine empfängerbezogene Bedingung (Bifurkation).

    Idempotent, mehrfach ausführbar. Erzeugt fehlende DGs/Regeln, synchronisiert
    Mitglieder, setzt Gate + Aktivierung. Verändert NICHT den Nicht-Split-Pfad.
#>
param(
    [Parameter(Mandatory)][string]$AppId,
    [Parameter(Mandatory)][string]$Organization,
    [Parameter(Mandatory)][string]$CertPath,
    [string]$GatewayName = "EXO Signature Gateway",
    [string]$SigMembers = "",
    [string]$SmimeMembers = "",
    # Listen als Dateien statt als Argument (Linux: 128 KiB je Argument)
    [string]$SigMembersFile = "",
    [string]$SmimeMembersFile = "",
    # Regelnamen aus der EINEN Python-Quelle (regel_split/waechter_regel).
    # SigRuleNameOld = frueherer Signatur-Name fuer die einmalige In-place-Umbenennung.
    # Leer = defensiver Rueckfall auf die abgeleitete Form.
    [string]$SigRuleName = "",
    [string]$SigRuleNameOld = "",
    [string]$SmimeRuleName = "",
    [string]$LoopHeader = "X-Sig-Applied",
    # Muster der Loop-Ausnahme: je Installation eigen (loop_detector.marker_muster).
    # Vorgabe "1" nur für Aufrufe ohne Parameter (alte Fassung).
    [string]$LoopPattern = "1",
    # Die Einrichtung ist abgeschlossen: Fehlt die Signatur-Regel, ist das ein Fehler (dg_mitglieder.ps1).
    [switch]$RegelErwartet
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ($SigMembersFile) { $SigMembers = (@(Get-Content -LiteralPath $SigMembersFile -Encoding UTF8) -join ',') }
if ($SmimeMembersFile) { $SmimeMembers = (@(Get-Content -LiteralPath $SmimeMembersFile -Encoding UTF8) -join ',') }

# Gemeinsame Mitgliederpflege (Sammelaufruf ab vielen Aenderungen) — eine Fassung.
. (Join-Path $PSScriptRoot 'dg_mitglieder.ps1')
function Write-Step([string]$m) { Write-Host "[SPLIT] $m" -ForegroundColor Cyan }
function Write-OK([string]$m)   { Write-Host "[OK] $m"     -ForegroundColor Green }
function Write-Warn([string]$m) { Write-Host "[WARN] $m"   -ForegroundColor Yellow }

function Split-List([string]$csv) {
    return @(if ($csv) { $csv -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" } } else { @() })
}

$managedBy   = "##Managed by $GatewayName (Split), last update: $(Get-Date -Format 'yyyy-MM-dd HH:mm')##"
$sigDg       = "$GatewayName - Enabled Mailboxes"
$smimeDg     = "$GatewayName - SMIME Mailboxes"
$sigRule     = if ($SigRuleName)   { $SigRuleName }   else { "Route via $GatewayName (Signatur)" }
$smimeRule   = if ($SmimeRuleName) { $SmimeRuleName } else { "Route via $GatewayName (S/MIME)" }
$connector   = "$GatewayName - Outbound"

# ⚠️ @() ZWINGEND an der Zuweisung: eine Funktion, die @(...) liefert, wird beim
# Zuweisen zu einem Skalar entpackt (Ein-Element-Fall) → .Count fehlt unter
# Set-StrictMode. Gleiche Falle wie in update_mailbox_dg.ps1.
$sigList   = @(Split-List $SigMembers)
$smimeList = @(Split-List $SmimeMembers)

# ── DG anlegen + Mitglieder synchronisieren ──────────────────────────────────
function Sync-Dg([string]$dgName, [string[]]$desired) {
    $dg = Get-DistributionGroup -Identity $dgName -ErrorAction SilentlyContinue
    if (-not $dg) {
        Write-Step "Creating DG '$dgName'..."
        New-DistributionGroup -Name $dgName -Type Distribution `
            -MemberJoinRestriction Closed -MemberDepartRestriction Closed | Out-Null
        Start-Sleep -Seconds 5
        $dg = Get-DistributionGroup -Identity $dgName
    }
    # Aus den Adresslisten ausblenden: Betriebs-DG, im Adressbuch irrelevant.
    Set-DistributionGroup -Identity $dgName -HiddenFromAddressListsEnabled $true -ErrorAction SilentlyContinue
    # Abgleich (einzeln oder als Sammelaufruf ab vielen Aenderungen): dg_mitglieder.ps1.
    $null = Sync-DgMitglieder -Identity $dgName -Soll $desired
}

# ── Regel: Gate IMMER auf die DG, Aktivierung nach Mitgliederzahl ─────────────
function Set-RuleGate([string]$ruleName, [string]$dgName, [int]$count) {
    Set-TransportRule -Identity $ruleName -FromMemberOf @($dgName) -Comments $managedBy | Out-Null
    if ($count -gt 0) {
        Enable-TransportRule -Identity $ruleName -Confirm:$false | Out-Null
        Write-OK "Rule '$ruleName': gate=$dgName, aktiviert ($count)"
    } else {
        Disable-TransportRule -Identity $ruleName -Confirm:$false | Out-Null
        Write-OK "Rule '$ruleName': gate=$dgName (leer), DEAKTIVIERT"
    }
}

# ── Connect ──────────────────────────────────────────────────────────────────
$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    $CertPath, [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))
Connect-ExchangeOnline -AppId $AppId -Certificate $cert -Organization $Organization `
    -ShowBanner:$false -ShowProgress:$false | Out-Null

try {
    if ($RegelErwartet) { Assert-Signaturregel @($sigRule, $SigRuleNameOld) }
    $outConn = Get-OutboundConnector -Identity $connector -ErrorAction SilentlyContinue
    if (-not $outConn) { throw "Outbound Connector '$connector' not found — run connector setup first." }

    # ── Signatur-Weg ─────────────────────────────────────────────────────────
    # Migration: bestehenden Weg ggf. vom frueheren Namen (ohne "(Signatur)") auf
    # den aktuellen umbenennen — in-place, damit Regel-ID/Prioritaet/Zustand bleiben.
    if ($SigRuleNameOld -and $SigRuleNameOld -ne $sigRule) {
        if (-not (Get-TransportRule -Identity $sigRule -ErrorAction SilentlyContinue)) {
            if (Get-TransportRule -Identity $SigRuleNameOld -ErrorAction SilentlyContinue) {
                Set-TransportRule -Identity $SigRuleNameOld -Name $sigRule | Out-Null
                Write-OK "Signatur-Regel umbenannt: '$SigRuleNameOld' -> '$sigRule'"
            }
        }
    }
    Sync-Dg $sigDg $sigList
    if (-not (Get-TransportRule -Identity $sigRule -ErrorAction SilentlyContinue)) {
        throw "Signatur-Regel '$sigRule' fehlt ('$SigRuleNameOld' auch nicht) — Connector-Setup zuerst ausfuehren."
    }
    Set-RuleGate $sigRule $sigDg $sigList.Count

    # ── S/MIME-Weg ───────────────────────────────────────────────────────────
    Sync-Dg $smimeDg $smimeList
    if (-not (Get-TransportRule -Identity $smimeRule -ErrorAction SilentlyContinue)) {
        Write-Step "Creating S/MIME rule '$smimeRule' (DEAKTIVIERT, gegated)..."
        # Auto-Antwort-Ausnahme wie bei der Signatur-Regel (siehe
        # setup_exo_connector.ps1): OOF/auto-generated umgehen das Gateway und
        # werden nativ versendet — sonst scheitert ihr leerer Absender (MAIL
        # FROM:<>) am Smarthost-Relay an externe Domains (451 4.4.4).
        # Rang 0 mit Absicht: Exchange wertet Regeln nach Rang aus. Stünde eine Regel mit „Weitere Regeln nicht verarbeiten“
        # davor, ginge die Post, auf die sie zutrifft, ohne Signatur hinaus, bei S/MIME-Postfächern unverschlüsselt. Rückt später
        # eine solche Regel davor, meldet das die Prüfung regel_vorrang.py (docs/hintergruende.md, „Rang der Gateway-Regeln“).
        New-TransportRule `
            -Name $smimeRule `
            -FromScope InOrganization `
            -FromMemberOf @($smimeDg) `
            -ExceptIfHeaderMatchesMessageHeader $LoopHeader `
            -ExceptIfHeaderMatchesPatterns $LoopPattern `
            -ExceptIfMessageTypeMatches Calendaring `
            -ExceptIfHeaderContainsMessageHeader "Auto-Submitted" `
            -ExceptIfHeaderContainsWords "auto" `
            -RouteMessageOutboundConnector $outConn.Identity `
            -Priority 0 `
            -Comments $managedBy `
            -Enabled $false `
            -Mode Enforce | Out-Null
        Write-OK "S/MIME-Regel angelegt"
    } else {
        # Bestehende Regel: Auto-Antwort-Ausnahme ergänzen (Regeln, die vor
        # v1.9.88 angelegt wurden, haben sie nicht). Nur diese Ausnahme, Gate und
        # Rest unberührt.
        Set-TransportRule -Identity $smimeRule `
            -ExceptIfHeaderContainsMessageHeader "Auto-Submitted" `
            -ExceptIfHeaderContainsWords "auto" | Out-Null
    }
    Set-RuleGate $smimeRule $smimeDg $smimeList.Count

    Write-OK "Split fertig. Signatur: $($sigList.Count) | S/MIME: $($smimeList.Count)"
} finally {
    Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue | Out-Null
}
