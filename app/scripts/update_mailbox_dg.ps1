#Requires -Modules ExchangeOnlineManagement
<#
.SYNOPSIS
    Creates/updates "EXO Signature Gateway - Enabled Mailboxes" Distribution Group
    and updates the transport rule to use DG membership as condition.
#>
param(
    [Parameter(Mandatory)][string]$AppId,
    [Parameter(Mandatory)][string]$Organization,
    [Parameter(Mandatory)][string]$CertPath,
    [string]$GatewayName = "EXO Signature Gateway",
    [string]$Members = "",
    # Liste als Datei (eine Adresse je Zeile) statt als Argument: ein Argument ist unter Linux auf 128 KiB begrenzt.
    [string]$MembersFile = "",
    # Signatur-Regelname aus der EINEN Python-Quelle; RuleNameOld = frueherer Name
    # fuer die einmalige In-place-Umbenennung. Leer = defensiver Rueckfall.
    [string]$RuleName = "",
    [string]$RuleNameOld = "",
    # Modus `imap`: App-only-IMAP (XOAUTH2) verlangt FullAccess PRO Postfach —
    # einen tenant-weiten IMAP-Grant gibt es nicht. Beim Aktivieren wird der
    # Grant deshalb gleich mitgesetzt, sonst fiele ein neues Postfach beim
    # IMAP-APPEND-Reinject still durch.
    [switch]$GrantImapFullAccess,
    # Die Einrichtung ist abgeschlossen: Fehlt die Signatur-Regel, ist das ein Fehler (dg_mitglieder.ps1).
    [switch]$RegelErwartet
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ($MembersFile) { $Members = (@(Get-Content -LiteralPath $MembersFile -Encoding UTF8) -join ',') }

# Python passes members as a single comma-separated string — split into array.
# NOTE: the outer @() must wrap the whole if/else, not just the branches — otherwise
# an empty result collapses to $null on assignment (PowerShell pipeline-flattening),
# and .Count throws under Set-StrictMode.
$MemberList = @(if ($Members) {
    $Members -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" }
} else { @() })

# Gemeinsame Mitgliederpflege (Sammelaufruf ab vielen Aenderungen) — eine Fassung.
. (Join-Path $PSScriptRoot 'dg_mitglieder.ps1')

function Write-Step([string]$msg) { Write-Host "[DG-SETUP] $msg" -ForegroundColor Cyan }
function Write-OK([string]$msg)   { Write-Host "[OK] $msg"       -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "[WARN] $msg"     -ForegroundColor Yellow }

$managedBy = "##Managed by $GatewayName, last update: $(Get-Date -Format 'yyyy-MM-dd HH:mm')##"

$dgName   = "$GatewayName - Enabled Mailboxes"
$ruleName = if ($RuleName) { $RuleName } else { "Route via $GatewayName (Signatur)" }

# ── Load certificate ──────────────────────────────────────────────────────────
Write-Step "Loading certificate from $CertPath"
$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    $CertPath, [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet -bor
     [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::Exportable)
)
if (-not $cert.HasPrivateKey) { throw "PFX missing private key" }
Write-OK "Certificate loaded: $($cert.Subject)"

# ── Connect ───────────────────────────────────────────────────────────────────
Write-Step "Connecting to Exchange Online: org=$Organization"
Connect-ExchangeOnline -AppId $AppId -Certificate $cert -Organization $Organization `
    -ShowBanner:$false -ShowProgress:$false
Write-OK "Connected"

try {
    if ($RegelErwartet) { Assert-Signaturregel @($ruleName, $RuleNameOld) }

    # ── Distribution Group ────────────────────────────────────────────────────
    Write-Step "Checking Distribution Group '$dgName'..."
    $dg = Get-DistributionGroup -Identity $dgName -ErrorAction SilentlyContinue
    if (-not $dg) {
        Write-Step "Creating '$dgName'..."
        New-DistributionGroup -Name $dgName -Type Distribution `
            -MemberJoinRestriction Closed -MemberDepartRestriction Closed | Out-Null
        Start-Sleep -Seconds 5
        $dg = Get-DistributionGroup -Identity $dgName
        Write-OK "Distribution Group created"
    } else {
        Write-OK "Distribution Group exists"
    }
    # Aus den Adresslisten ausblenden: Gate der Transportregel, im Adressbuch irrelevant.
    Set-DistributionGroup -Identity $dgName -HiddenFromAddressListsEnabled $true -ErrorAction SilentlyContinue

    # ── Sync members ──────────────────────────────────────────────────────────
    # Mitglieder koennen auch Hybrid-Nutzer sein (MailUser, Postfach in der lokalen
    # Organisation; Option HYBRID_POSTFAECHER). Add-/Remove-/Update-DistributionGroupMember
    # nehmen jeden mail-aktivierten Empfaenger per SMTP-Adresse — kein Postfach-Cmdlet.
    # Der IMAP-Grant unten bekommt sie nie: er laeuft nur im Rueckweg graph_plus,
    # und dort nimmt das Gateway keine Hybrid-Nutzer in die Liste auf.
    # Abgleich (einzeln oder als Sammelaufruf ab vielen Aenderungen): dg_mitglieder.ps1.
    Write-Step "Syncing members ($($MemberList.Count) configured)..."
    $sync = Sync-DgMitglieder -Identity $dgName -Soll $MemberList
    if ($sync.Hinzu -eq 0 -and $sync.Weg -eq 0 -and $sync.Sammel -eq 'nein') { Write-OK "Members already in sync" }

    # ── Update transport rule ─────────────────────────────────────────────────
    # Migration: bestehende Installation ggf. vom frueheren Namen (ohne "(Signatur)")
    # in-place umbenennen, bevor wir die Regel anfassen.
    if ($RuleNameOld -and $RuleNameOld -ne $ruleName) {
        if (-not (Get-TransportRule -Identity $ruleName -ErrorAction SilentlyContinue)) {
            if (Get-TransportRule -Identity $RuleNameOld -ErrorAction SilentlyContinue) {
                Set-TransportRule -Identity $RuleNameOld -Name $ruleName | Out-Null
                Write-OK "Transport rule umbenannt: '$RuleNameOld' -> '$ruleName'"
            }
        }
    }
    Write-Step "Updating transport rule '$ruleName'..."
    $rule = Get-TransportRule -Identity $ruleName -ErrorAction SilentlyContinue
    if ($rule) {
        # Das Gate ist IMMER die DG — NIE leeren. Eine Regel ohne FromMemberOf
        # (nur FromScope InOrganization) matcht JEDEN internen Absender und
        # leitet den gesamten internen Mailverkehr durchs Gateway; kann es nicht
        # zustellen (z.B. noch nicht fertig konfiguriert), staut/verwirft
        # Exchange die Post. `-FromMemberOf $null` hätte genau diese Wirkung.
        #
        # Bei null aktiven Postfächern zeigt das Gate deshalb auf eine LEERE DG
        # (matcht niemanden) UND die Regel wird deaktiviert — doppelt
        # ausfallsicher. Aktiviert wird sie erst, wenn es aktive Postfächer gibt.
        Set-TransportRule -Identity $ruleName -FromMemberOf @($dgName) -Comments $managedBy | Out-Null
        if ($MemberList.Count -gt 0) {
            Enable-TransportRule -Identity $ruleName -Confirm:$false | Out-Null
            Write-OK "Transport rule updated: FromMemberOf=$dgName, aktiviert"
        } else {
            Disable-TransportRule -Identity $ruleName -Confirm:$false | Out-Null
            Write-OK "Transport rule updated: keine aktiven Postfaecher -> Gate auf leere DG, Regel DEAKTIVIERT"
        }
    } else {
        Write-Warn "Transport rule '$ruleName' not found — skipping rule update"
    }

    # ── IMAP FullAccess (nur Modus imap) ──────────────────────────────────────
    if ($GrantImapFullAccess -and $MemberList.Count -gt 0) {
        Write-Step "Granting IMAP FullAccess to service principal for active mailboxes..."
        $sp = Get-ServicePrincipal | Where-Object { $_.AppId -eq $AppId }
        if (-not $sp) {
            Write-Warn "Kein EXO Service Principal fuer AppId $AppId — IMAP-Zugriff erst einrichten (Schritt IMAP)."
        } else {
            foreach ($m in $MemberList) {
                try {
                    Add-MailboxPermission -Identity $m -User $sp.ObjectId `
                        -AccessRights FullAccess -AutoMapping $false -ErrorAction Stop | Out-Null
                    Write-OK "IMAP FullAccess: $m"
                } catch {
                    if ($_.Exception.Message -like '*already present*') {
                        Write-OK "IMAP FullAccess: $m (bereits vorhanden)"
                    } else {
                        Write-Host "[ERROR] IMAP FullAccess $m : $_" -ForegroundColor Red
                    }
                }
            }
        }
    }

    Write-OK "Done. Active mailboxes: $($MemberList -join ', ')"

} finally {
    Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
}
