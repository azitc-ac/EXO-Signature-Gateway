#Requires -Modules ExchangeOnlineManagement
<#
.SYNOPSIS
    Least Privilege: beschränkt den Graph-/IMAP-Zugriff der App auf GENAU die
    Gateway-Postfächer — über BEIDE Modelle, die Exchange Online parallel fährt:
    die klassische ApplicationAccessPolicy (RestrictAccess) UND die neue
    RBAC-for-Applications-Zuweisung.

    Idempotent, bei jeder Postfach-Änderung aufrufbar:
      1. Security-Gruppe (mail-enabled) sicherstellen — ApplicationAccessPolicy
         verlangt eine Security-Gruppe, keine Distribution-Gruppe.
      2. Mitglieder auf die übergebene Liste synchronisieren — gemeinsamer
         Abgleich Sync-DgMitglieder (dg_mitglieder.ps1) mit
         `-UmgehtManagerPruefung` (= -BypassSecurityGroupManagerCheck, da die
         App-only-Identität nicht Gruppen-Manager ist). Nicht existierende
         Adressen werden übersprungen (Fehler je Mitglied, Lauf geht weiter).
      3. Policy anlegen (RestrictAccess), falls noch keine für die App existiert.
      4. RBAC for Applications: Management-Scope auf DIESELBE Gruppe + die Rollen
         Application Mail.Send/Mail.ReadWrite der App zuweisen. Postfächer mit
         Copilot/Defender ignorieren die klassische Policy und verlangen RBAC;
         ohne diese Zuweisung antwortet Graph mit "[RAOP] AppOnly AccessPolicy"
         (403) und der Reinject scheitert. Best-effort: fehlt RBAC im Tenant,
         bleibt die Policy aus Schritt 3 wirksam.

    ⚠️ ZWEI FALLEN:
      - NIE die Gruppe leeren, solange eine RestrictAccess-Policy greift: eine
        leere Scope-Gruppe = Deny-all = bricht ALLEN Graph-/IMAP-Zugriff. Ist die
        Ziel-Liste leer, bleiben die Mitglieder unangetastet (+ Warnung).
      - Policy NIE vor befüllter Gruppe anlegen (gleicher Grund).
#>
param(
    [Parameter(Mandatory)][string]$AppId,
    [Parameter(Mandatory)][string]$Organization,
    [Parameter(Mandatory)][string]$CertPath,
    [Parameter(Mandatory)][string]$GroupName,
    [string]$Members = "",
    [string]$MembersFile = "",      # Liste als Datei statt als Argument (Linux: 128 KiB je Argument)
    [string]$AppObjectId = "",      # Objekt-ID des Dienstprinzipals in Entra (nicht die der App-Registrierung)
    [switch]$Entfernen,             # Einschraenkung aufheben: nur Objekte mit der eigenen Gruppe als Scope
    [string]$PolicyDescription = "EXO Signature Gateway - Graph/IMAP nur auf Gateway-Postfaecher"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ($MembersFile) { $Members = (@(Get-Content -LiteralPath $MembersFile -Encoding UTF8) -join ',') }

. (Join-Path $PSScriptRoot 'dg_mitglieder.ps1')

function Write-Step([string]$m) { Write-Host "[AAP] $m"  -ForegroundColor Cyan }
function Write-OK([string]$m)   { Write-Host "[OK] $m"   -ForegroundColor Green }
function Write-Warn([string]$m) { Write-Host "[WARN] $m" -ForegroundColor Yellow }

$scopeName = "$GroupName - RBAC Scope"

# Gehoert die Policy zur eigenen Gruppe? Policies fuer dieselbe App mit anderem Scope hat jemand anderes angelegt.
function Test-EigenePolicy($p, $g) {
    if (-not $g) { return $false }
    $namen = @(foreach ($n in 'Name', 'DisplayName', 'PrimarySmtpAddress', 'Identity', 'DistinguishedName') {
        if ($g.PSObject.Properties[$n] -and "$($g.$n)") { "$($g.$n)" } })
    if ($namen -contains [string]$p.ScopeName) { return $true }
    # ScopeIdentityRaw nennt die SID der Gruppe (dahinter die Tenant-Kennung)
    $sid = if ($g.PSObject.Properties['Sid']) { "$($g.Sid)" } else { "" }
    $roh = if ($p.PSObject.Properties['ScopeIdentityRaw']) { "$($p.ScopeIdentityRaw)" } else { "" }
    return [bool]($sid -and ($roh -split ';')[0] -eq $sid)
}
function Get-AppPolicies { @(Get-ApplicationAccessPolicy -ErrorAction SilentlyContinue | Where-Object { [string]$_.AppId -eq $AppId }) }
function Get-AppRollen {
    $sp = Get-ServicePrincipal -ErrorAction SilentlyContinue | Where-Object { $_.AppId -eq $AppId } | Select-Object -First 1
    if (-not $sp) { return @() }
    @(Get-ManagementRoleAssignment -RoleAssignee $sp.ObjectId -ErrorAction SilentlyContinue |
        Where-Object { [string]$_.CustomResourceScope -eq $scopeName })
}
$script:rbacGrund = ""        # warum die Rollen nicht angelegt sind; steht in der Aufgabe
# Zustand im Tenant als eine Zeile; app_bereich.lesen wertet nur sie aus.
function Write-Stand {
    $g = Get-DistributionGroup -Identity $GroupName -ErrorAction SilentlyContinue
    $alle = @(Get-AppPolicies)
    $eigen = @($alle | Where-Object { Test-EigenePolicy $_ $g })
    $mitglieder = @(if ($g) { Get-DistributionGroupMember -Identity $GroupName -ResultSize Unlimited |
        ForEach-Object { "$($_.PrimarySmtpAddress)".ToLower() } | Where-Object { $_ } })
    $stand = [ordered]@{ policy = ($eigen.Count -gt 0); fremd = ($alle.Count - $eigen.Count)
                         rbac = @(Get-AppRollen | ForEach-Object { [string]$_.Role }); mitglieder = $mitglieder
                         rbac_grund = [string]$script:rbacGrund }
    Write-Output ("[STAND]" + (ConvertTo-Json -InputObject $stand -Compress))
}

# @() an der Zuweisung erzwingen (Ein-Element-Liste sonst Skalar → .Count wirft).
$desired = @(if ($Members) { $Members -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" } } else { @() })

$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    $CertPath, [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))
Connect-ExchangeOnline -AppId $AppId -Certificate $cert -Organization $Organization `
    -ShowBanner:$false -ShowProgress:$false | Out-Null

try {
    if ($Entfernen) {
        # Erst die Policy, dann die Rollen: Dazwischen bleibt der Zugriff bestehen. Die Gruppe bleibt fuer ein erneutes
        # Einschalten; ohne Policy hat sie keine Wirkung.
        $g = Get-DistributionGroup -Identity $GroupName -ErrorAction SilentlyContinue
        foreach ($p in @(Get-AppPolicies | Where-Object { Test-EigenePolicy $_ $g })) {
            Remove-ApplicationAccessPolicy -Identity $p.Identity -Confirm:$false
            Write-OK "ApplicationAccessPolicy entfernt"
        }
        foreach ($ra in @(Get-AppRollen)) {
            Remove-ManagementRoleAssignment -Identity $ra.Name -Confirm:$false
            Write-OK "RBAC-Zuweisung entfernt: $($ra.Role)"
        }
        if (Get-ManagementScope -Identity $scopeName -ErrorAction SilentlyContinue) {
            Remove-ManagementScope -Identity $scopeName -Confirm:$false
            Write-OK "RBAC Management-Scope entfernt"
        }
        Write-Stand
        return
    }

    # ── 1. Security-Gruppe sicherstellen ──────────────────────────────────────
    $grp = Get-DistributionGroup -Identity $GroupName -ErrorAction SilentlyContinue
    if (-not $grp) {
        Write-Step "Creating mail-enabled security group '$GroupName'..."
        New-DistributionGroup -Name $GroupName -Type Security `
            -MemberJoinRestriction Closed -MemberDepartRestriction Closed | Out-Null
        Start-Sleep -Seconds 6
        Write-OK "Security-Gruppe angelegt"
    }
    # Aus den Adresslisten ausblenden: reine App-Scope-Gruppe, im Adressbuch irrelevant.
    Set-DistributionGroup -Identity $GroupName -HiddenFromAddressListsEnabled $true -ErrorAction SilentlyContinue

    # ── 2. Mitglieder synchronisieren ─────────────────────────────────────────
    # Gemeinsamer Abgleich mit den Verteilerlisten (dg_mitglieder.ps1): ab vielen
    # Aenderungen EIN Update-DistributionGroupMember statt je Mitglied ein Aufruf
    # (hunderte Postfaecher liefen sonst in die Zeitgrenze). Das Cmdlet gilt laut
    # Microsoft auch fuer mail-enabled Security-Gruppen. Leere Ziel-Liste: der
    # Abgleich wird gar nicht gerufen — er wuerde einzeln leeren.
    if ($desired.Count -eq 0) {
        Write-Warn "Keine Ziel-Postfaecher — Mitglieder werden NICHT geleert (RestrictAccess wuerde sonst ALLES sperren)."
    } else {
        # Fehler je Mitglied (etwa eine nicht existierende Adresse) bleiben
        # Warnungen im Protokoll ([DG-SYNC]-Zeile), der Lauf geht weiter.
        $null = Sync-DgMitglieder -Identity $GroupName -Soll $desired -UmgehtManagerPruefung
    }

    # ── 3. Policy sicherstellen (nur bei befuellter Gruppe) ────────────────────
    $members_now = @(Get-DistributionGroupMember -Identity $GroupName -ResultSize Unlimited)
    $grp = Get-DistributionGroup -Identity $GroupName
    $pol = @(Get-AppPolicies | Where-Object { Test-EigenePolicy $_ $grp })
    if ($members_now.Count -eq 0) {
        Write-Warn "Gruppe ist leer — Policy wird NICHT angelegt (Deny-all vermeiden)."
    } elseif (-not $pol) {
        New-ApplicationAccessPolicy -AppId $AppId -PolicyScopeGroupId $GroupName `
            -AccessRight RestrictAccess -Description $PolicyDescription | Out-Null
        Write-OK "ApplicationAccessPolicy angelegt (RestrictAccess)"
    } else {
        Write-OK "Policy vorhanden; Mitglieder synchronisiert ($($members_now.Count))"
    }

    # ── 4. RBAC for Applications (Copilot-/Defender-Postfaecher verlangen es) ───
    # Fuer Premium-Postfaecher greift die klassische Policy aus Schritt 3 NICHT
    # mehr; Exchange verlangt dort eine RBAC-Rollenzuweisung. Analog gescoped auf
    # DIESELBE Gruppe (Least Privilege). Best-effort + idempotent — scheitert es,
    # bleibt die klassische Policy wirksam, das Speichern darf nicht kippen.
    if ($members_now.Count -eq 0) {
        Write-Warn "Gruppe leer — RBAC-Zuweisung wird NICHT angelegt."
    } else {
        try {
            $sp = Get-ServicePrincipal -ErrorAction SilentlyContinue | Where-Object { $_.AppId -eq $AppId } | Select-Object -First 1
            if (-not $sp -and $AppObjectId) {
                # Nur ein Verweis auf die App in Entra; Rechte gibt erst die Rollenzuweisung unten.
                $sp = New-ServicePrincipal -AppId $AppId -ObjectId $AppObjectId -DisplayName ($GroupName -replace ' - App Scope$', '')
                Write-OK "App in Exchange als Dienstprinzipal eingetragen"
            }
            if (-not $sp) {
                $script:rbacGrund = "Exchange kennt die App noch nicht als Dienstprinzipal"
                Write-Warn "Kein EXO-ServicePrincipal fuer $AppId — RBAC uebersprungen."
            } else {
                $grpDn = (Get-DistributionGroup -Identity $GroupName).DistinguishedName
                if (-not (Get-ManagementScope -Identity $scopeName -ErrorAction SilentlyContinue)) {
                    New-ManagementScope -Name $scopeName -RecipientRestrictionFilter "MemberOfGroup -eq '$($grpDn -replace "'", "''")'" | Out-Null
                    Write-OK "RBAC Management-Scope angelegt ($scopeName)"
                }
                foreach ($role in @("Application Mail.Send", "Application Mail.ReadWrite")) {
                    # Nur die Zuweisung mit UNSEREM Bereich zaehlt, wie in Get-AppRollen: Dieselbe Rolle mit einem anderen
                    # Bereich gibt die Postfaecher dieses Gateways nicht frei.
                    $have = Get-AppRollen | Where-Object { $_.Role -eq $role }
                    if ($have) { Write-OK "RBAC-Zuweisung vorhanden: $role"; continue }
                    New-ManagementRoleAssignment -App $sp.ObjectId -Role $role -CustomResourceScope $scopeName | Out-Null
                    Write-OK "RBAC-Zuweisung angelegt: $role"
                }
            }
        } catch {
            $script:rbacGrund = [string]$_.Exception.Message
            Write-Warn "RBAC-for-Apps uebersprungen: $($_.Exception.Message)"
        }
    }
    Write-Stand
} finally {
    Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue | Out-Null
}
