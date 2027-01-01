"""Die Sammelprüfung (health_check._check_exo_batch_sync) darf ein gescheitertes Hinzufügen zur Verteilerliste
oder einen nicht lesbaren Dienstprinzipal nicht als Erfolg melden.

Das gerenderte PowerShell-Skript läuft hier wirklich, mit Attrappen statt Exchange-Cmdlets. Ein fehlendes Cmdlet
ist dabei echt fehlend: Die Meldung „… Add-DistributionGroupMember … is not recognized …“ enthält selbst das Wort
„Member“ und darf nicht als „ist schon Mitglied“ gelten."""
import asyncio
import json
import shutil
import subprocess
import types
from pathlib import Path

import pytest

import config
import health_check
import settings_store

MAIL = "bert@firma.example"

# Attrappen: Verbindung, Gruppe ohne Mitglieder, Add-ins nicht vorhanden. Was fehlt, fehlt wirklich.
VORSPANN = r"""
function Connect-ExchangeOnline { }
function Disconnect-ExchangeOnline { }
function Get-DistributionGroup { [pscustomobject]@{ Name = 'GW - Enabled Mailboxes' } }
function Get-DistributionGroupMember { @() }
function Get-App { throw [System.Management.Automation.ItemNotFoundException]::new("couldn't be found") }
"""
SCHON_MITGLIED = r"""
function Add-DistributionGroupMember { throw 'The recipient "bert@firma.example" is already a member of the group "GW - Enabled Mailboxes".' }
"""
ANDERER_FEHLER = r"""
function Add-DistributionGroupMember { throw 'Member Bert cannot be added: access denied' }
"""
SP_DA = r"""
function Get-ServicePrincipal { [pscustomobject]@{ AppId = 'c'; Identity = 'sp-1' } }
function Get-MailboxPermission { [pscustomobject]@{ AccessRights = 'FullAccess' } }
"""


def _lauf(monkeypatch, vorspann: str, modus: str = "smtp") -> dict:
    pwsh = shutil.which("pwsh")
    if not pwsh:
        pytest.skip("pwsh nicht installiert")
    echt = subprocess.run

    def run(cmd, **kw):
        skript = Path(cmd[-1]).read_text(encoding="utf-8")
        # Zertifikat laden entfällt: die Attrappe von Connect-ExchangeOnline braucht keins.
        anfang = skript.index("$cert = ")
        ende = skript.index("try {", anfang)
        skript = VORSPANN + vorspann + skript[:anfang] + skript[ende:]
        return echt([pwsh, "-NoProfile", "-NonInteractive", "-Command", skript],
                    capture_output=True, text=True, timeout=120)

    class _Ort:
        def exists(self):
            return True

        def __str__(self):
            return "/nirgends/zertifikat"

    monkeypatch.setattr(health_check.subprocess, "run", run)
    monkeypatch.setattr(health_check, "_AUTH_CERT_PATH", _Ort())
    w = {"CLIENT_ID": "c", "TENANT_DOMAIN": "t.example", "GATEWAY_NAME": "GW"}
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w[k] if k in w else alt(k, *a, **kw))
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: modus)
    monkeypatch.setattr(config, "CLIENT_ID", "c")
    import verarbeitung
    monkeypatch.setattr(verarbeitung, "braucht_gateway", lambda: True)
    monkeypatch.setattr(health_check, "_addin_soll", lambda: [])
    return health_check._check_exo_batch_sync([MAIL], ohne_app={MAIL})[MAIL]


def test_fehlendes_cmdlet_ist_kein_mitglied(monkeypatch):
    erg = _lauf(monkeypatch, "")           # Add-DistributionGroupMember gibt es nicht
    assert erg["dg_member"] is False, erg
    assert "Add-DistributionGroupMember" in (erg["dg_error"] or ""), erg


def test_anderer_fehler_ist_kein_mitglied(monkeypatch):
    erg = _lauf(monkeypatch, ANDERER_FEHLER)
    assert erg["dg_member"] is False and "access denied" in erg["dg_error"], erg


def test_schon_mitglied_zaehlt_als_mitglied(monkeypatch):
    erg = _lauf(monkeypatch, SCHON_MITGLIED)
    assert erg["dg_member"] is True and not erg["dg_error"], erg


def test_dienstprinzipal_nicht_lesbar_ist_fehler_in_graph_plus(monkeypatch):
    erg = _lauf(monkeypatch, SCHON_MITGLIED, modus="graph_plus")   # Get-ServicePrincipal fehlt
    assert erg["imap_perm"] is False, erg
    assert "Dienstprinzipal nicht lesbar" in (erg["imap_error"] or ""), erg


def test_dienstprinzipal_da_fullaccess_ok(monkeypatch):
    erg = _lauf(monkeypatch, SCHON_MITGLIED + SP_DA, modus="graph_plus")
    assert erg["imap_perm"] is True and not erg["imap_error"], erg


def test_grund_steht_im_pruefergebnis(monkeypatch):
    """Die Postfachprüfung zeigt den Grund und meldet insgesamt einen Fehler."""
    data = {"dg_member": False, "dg_fixed": False, "dg_error": "Add-DistributionGroupMember is not recognized",
            "imap_perm": False, "imap_fixed": False, "imap_error": "Dienstprinzipal nicht lesbar: x"}
    assert "Hinzufügen gescheitert: Add-DistributionGroupMember" in health_check._nicht_in_dg(MAIL, data)
    assert health_check._fullaccess_fehlt(MAIL, data) == "FullAccess fehlt: Dienstprinzipal nicht lesbar: x"
    checks = {"dg_member": health_check._make_result("error", health_check._nicht_in_dg(MAIL, data))}
    assert health_check._compute_overall(checks) == "error"
