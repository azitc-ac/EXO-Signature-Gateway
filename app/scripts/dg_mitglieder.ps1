# Mitgliederpflege der Verteilerlisten des Gateways — EINE Fassung fuer
# update_mailbox_dg.ps1 und setup_rule_split.ps1 (per Dot-Sourcing).
#
# WARUM EIN SAMMELAUFRUF
# Ein eigenes Add-/Remove-DistributionGroupMember je Mitglied waere bei hunderten
# gleichzeitig aktivierten Postfaechern (etwa alle Hybrid-Nutzer) eine Folge von
# hunderten Aufrufen — bei rund einer Sekunde je Aufruf laenger als die
# Zeitgrenze des Laufs. Ab SammelAb Aenderungen setzt deshalb EIN
# Update-DistributionGroupMember die ganze Soll-Liste. Laut Microsoft ersetzt
# das Cmdlet alle Mitglieder, hat eine eingebaute Rueckfrage (-Confirm:$false
# noetig) und nimmt hoechstens 10000 Eintraege (learn.microsoft.com,
# Update-DistributionGroupMember). Das Ergebnis ist dasselbe wie beim
# Einzelweg, der ebenfalls auf die Soll-Liste abgleicht.
#
# Scheitert der Sammelaufruf (ob er dann teilweise wirkte, dokumentiert
# Microsoft nicht), liest die Funktion die Liste neu und gleicht einzeln ab,
# wie zuvor — mit Fehlermeldung je Mitglied. Kleine Aenderungen (der Alltag:
# ein, zwei Postfaecher) gehen wie bisher einzeln.
#
# Nie mit leerer Soll-Liste sammeln: "alle ersetzen durch nichts" waere eine
# Leerung, und die bleibt dem Einzelweg vorbehalten (dort sichtbar je Mitglied).
# Das Gate der Transportregel beruehrt diese Funktion nicht.
#
# -UmgehtManagerPruefung (seit v1.12.71, fuer setup_app_access_policy.ps1):
# reicht -BypassSecurityGroupManagerCheck an Update-/Add-/Remove- weiter. Die
# App-Scope-Gruppe ist eine mail-enabled Security-Gruppe, deren ManagedBy die
# App-only-Identitaet nicht enthaelt; laut Microsoft braucht, wer nicht in
# ManagedBy steht, diesen Schalter (alle drei Cmdlets kennen ihn,
# learn.microsoft.com). Ohne den Schalter bleibt alles wie bisher.

function Get-DgIst([string]$Identity) {
    $ist = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($o in @(Get-DistributionGroupMember -Identity $Identity -ResultSize Unlimited -ErrorAction Stop)) {
        $a = [string]$o.PrimarySmtpAddress
        if ($a) { [void]$ist.Add($a.ToLower()) }
    }
    return ,$ist
}

# Vor jedem Anlegen aufrufen: Die Einrichtung ist fertig, also muss es die Signatur-Regel geben. Fehlt sie (Gateway-Name
# geändert, Regel gelöscht), wirkte die Verteilerliste auf nichts.
function Assert-Signaturregel([string[]]$Namen) {
    $da = @(Get-TransportRule -ResultSize Unlimited -ErrorAction Stop | ForEach-Object { [string]$_.Name })
    if (-not @($Namen | Where-Object { $_ -and $da -contains $_ }).Count) { throw "REGEL-FEHLT" }
}

function Sync-DgMitglieder {
    param(
        [Parameter(Mandatory)][string]$Identity,
        [string[]]$Soll = @(),
        [int]$SammelAb = 20,
        [switch]$UmgehtManagerPruefung
    )
    # ⚠️ Eigener Name: PowerShell unterscheidet bei Variablen nicht nach Gross/Klein —
    # `$soll` WAERE der Parameter `$Soll` und ueberschriebe ihn vor der Schleife.
    $sollMenge = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($m in $Soll) {
        if ($m -and $m.Trim()) { [void]$sollMenge.Add($m.Trim().ToLower()) }
    }
    $ist = Get-DgIst $Identity
    $hinzu = @($sollMenge | Where-Object { -not $ist.Contains($_) })
    $weg   = @($ist  | Where-Object { -not $sollMenge.Contains($_) })
    # Ein gewuenschtes Postfach kann unter einem Alias in der Liste stehen, Exchange nennt nur die Hauptadresse. Ohne
    # diesen Abgleich fuegte der Lauf den Alias hinzu ("already a member") und entfernte danach die Hauptadresse: Das
    # Postfach floege bei jedem zweiten Lauf hinaus. Nachsehen nur, wenn es beides gibt; laesst sich ein Mitglied nicht
    # nachsehen, bleibt es (lieber eines zu viel als eines ausgesperrt).
    $unklar = 0
    if ($hinzu.Count -gt 0 -and $weg.Count -gt 0) {
        $bleibtWeg = @()
        foreach ($w in $weg) {
            try {
                $alias = @((Get-EXORecipient -Identity $w -Properties EmailAddresses -ErrorAction Stop).EmailAddresses |
                    ForEach-Object { "$_" } | Where-Object { $_ -match '^smtp:' } | ForEach-Object { $_.Substring(5).ToLower() })
            } catch {
                Write-Host "[ERROR] $w nicht nachgesehen, bleibt Mitglied: $($_.Exception.Message)" -ForegroundColor Red
                $unklar++
                continue
            }
            $gewuenscht = @($alias | Where-Object { $sollMenge.Contains($_) })
            if ($gewuenscht.Count -gt 0) {
                foreach ($g in $gewuenscht) { [void]$sollMenge.Remove($g) }
                [void]$sollMenge.Add($w)
                Write-Host "[OK] $w bleibt Mitglied (in der Liste unter einem Alias)" -ForegroundColor Green
            } else { $bleibtWeg += $w }
        }
        $weg = $bleibtWeg
        $hinzu = @($sollMenge | Where-Object { -not $ist.Contains($_) })
    }
    $sammel = 'nein'
    $umgehen = @{}
    if ($UmgehtManagerPruefung) { $umgehen['BypassSecurityGroupManagerCheck'] = $true }

    if ($unklar -eq 0 -and ($hinzu.Count + $weg.Count) -ge $SammelAb -and $sollMenge.Count -gt 0 -and $sollMenge.Count -le 10000) {
        try {
            Update-DistributionGroupMember -Identity $Identity -Members @($sollMenge) @umgehen -Confirm:$false -ErrorAction Stop
            $sammel = 'ja'
            Write-Host "[OK] Sammelaufruf: $($sollMenge.Count) Mitglieder gesetzt (+$($hinzu.Count) / -$($weg.Count))" -ForegroundColor Green
            # Je Adresse wie im Einzelweg, damit der Aufrufer jede Aenderung nennen kann
            foreach ($m in $hinzu) { Write-Host "[OK] Added: $m" -ForegroundColor Green }
            foreach ($m in $weg) { Write-Host "[OK] Removed: $m" -ForegroundColor Green }
            $hinzu = @(); $weg = @()
        } catch {
            $sammel = 'gescheitert'
            Write-Host "[WARN] Sammelaufruf gescheitert, einzeln weiter: $($_.Exception.Message)" -ForegroundColor Yellow
            $ist = Get-DgIst $Identity
            $hinzu = @($sollMenge | Where-Object { -not $ist.Contains($_) })
            $weg   = @($ist  | Where-Object { -not $sollMenge.Contains($_) })
        }
    }

    $neu = 0; $raus = 0; $fehler = $unklar
    foreach ($m in $hinzu) {
        try {
            Add-DistributionGroupMember -Identity $Identity -Member $m @umgehen -ErrorAction Stop
            Write-Host "[OK] Added: $m" -ForegroundColor Green
            $neu++
        } catch {
            if ($_.Exception.Message -like '*already a member*') {
                Write-Host "[OK] Bereits Mitglied: $m" -ForegroundColor Green
            } else {
                Write-Host "[ERROR] Failed to add $m : $_" -ForegroundColor Red
                $fehler++
            }
        }
    }
    foreach ($m in $weg) {
        try {
            Remove-DistributionGroupMember -Identity $Identity -Member $m @umgehen -Confirm:$false -ErrorAction Stop
            Write-Host "[OK] Removed: $m" -ForegroundColor Green
            $raus++
        } catch {
            Write-Host "[ERROR] Failed to remove $m : $_" -ForegroundColor Red
            $fehler++
        }
    }
    # Zusammenfassung mit Bezugsgroesse — eine Zeile, auch wenn nichts zu tun war.
    Write-Host "[DG-SYNC] '$Identity': Soll $($sollMenge.Count), einzeln hinzugefuegt $neu, einzeln entfernt $raus, Fehler $fehler, Sammelaufruf $sammel"
    return [pscustomobject]@{ Soll = $sollMenge.Count; Hinzu = $neu; Weg = $raus; Fehler = $fehler; Sammel = $sammel }
}
