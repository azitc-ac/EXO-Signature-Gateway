"""Microsoft-365-Gruppen, die nur interne Absender annehmen (RequireSenderAuthenticationEnabled, Microsofts Vorgabe).

Im Modus `smtp` nimmt Exchange die zurückgegebene Post als extern an, und eine solche Gruppe weist sie mit
`550 5.7.193` ab. `reinject` gibt sie deshalb per Graph zurück und braucht dafür diese Liste. Verteiler gehören nicht
dazu: Exchange löst sie auf, bevor die Post das Gateway erreicht.

Der Mailfluss liest nur den Zwischenspeicher (`nur_intern`), abgefragt wird im Takt (scheduler._gruppen). Eine leere
Liste heißt: Post an Gruppen geht wie bisher über den Smarthost.
"""
from __future__ import annotations

import json
import logging
import subprocess
import threading

import exo_mailboxes
import ps_text
import settings_store

log = logging.getLogger("exo_gruppen")

ZEITLIMIT_S = 300
KEY = "GRUPPEN_VIA_GRAPH"

_lock = threading.Lock()
_adressen: frozenset[str] = frozenset()


def noetig() -> bool:
    return settings_store.reinject_mode() == "smtp" and settings_store.get(KEY) is not False


def nur_intern(empfaenger: list[str]) -> list[str]:
    """Die Empfänger, die so eine Gruppe sind. Nie ein Abruf."""
    with _lock:
        bekannt = _adressen
    return [r for r in empfaenger if (r or "").strip().lower() in bekannt]


def _ps_script(app_id: str, org: str) -> str:
    return "\n".join([
        "$ErrorActionPreference = 'Stop'",
        "Import-Module ExchangeOnlineManagement",
        "$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(",
        f"    '{ps_text.lit(exo_mailboxes._AUTH_CERT_PATH)}', [string]$null,",
        "    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))",
        f"Connect-ExchangeOnline -AppId '{ps_text.lit(app_id)}' -Certificate $cert -Organization '{ps_text.lit(org)}'"
        " -ShowBanner:$false | Out-Null",
        "$g = @(Get-UnifiedGroup -ResultSize Unlimited | Where-Object { $_.RequireSenderAuthenticationEnabled } |",
        "  ForEach-Object { @($_.EmailAddresses) + @(\"smtp:$($_.PrimarySmtpAddress)\") } |",
        "  ForEach-Object { \"$_\" } | Where-Object { $_ -match '^smtp:' } | ForEach-Object { $_.Substring(5).ToLower() })",
        "ConvertTo-Json -InputObject @{ gruppen = @($g | Select-Object -Unique) } -Compress",
        "Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue | Out-Null",
    ])


def _parse(ausgabe: str) -> frozenset[str] | None:
    """None = nicht lesbar. Eine leere Menge ist ein gültiges Ergebnis (keine solche Gruppe)."""
    start = ausgabe.find('{"gruppen"')
    if start < 0:
        return None
    try:
        liste = json.JSONDecoder().raw_decode(ausgabe[start:])[0]["gruppen"]
    except (ValueError, KeyError):
        return None
    if isinstance(liste, str):
        liste = [liste]
    return frozenset(str(a).strip().lower() for a in liste or [] if "@" in str(a))


def auffrischen() -> bool:
    """Exchange JETZT fragen (blockierend). Scheitert das, bleibt der alte Stand."""
    global _adressen
    app_id, org = settings_store.get("CLIENT_ID") or "", settings_store.get("TENANT_DOMAIN") or ""
    if not (app_id and org and exo_mailboxes._AUTH_CERT_PATH.exists()):
        return False
    try:
        with ps_text.skriptdatei(_ps_script(app_id, org)) as pfad:
            proc = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", pfad],
                                  capture_output=True, text=True, timeout=ZEITLIMIT_S)
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("Gruppen nicht abgefragt, der bisherige Stand bleibt: %s", exc)
        return False
    neu = _parse(proc.stdout or "") if proc.returncode == 0 else None
    if neu is None:
        log.warning("Gruppen nicht abgefragt (rc=%s), der bisherige Stand bleibt: %s", proc.returncode,
                    ps_text.ausgabe(proc)[:300])
        return False
    with _lock:
        _adressen = neu
    log.info("Microsoft-365-Gruppen, die nur interne Absender annehmen: %d Adressen", len(neu))
    return True
