"""Phase-1-Partitionierung: verschlüsselungsfähige Postfächer NIE in den Bypass.

Kern der Vorgabe: was verschlüsselt gehören könnte (S/MIME-Postfach), landet auf
der Warte-Regel, nie auf der bypass-fähigen Signatur-Regel. Reine
Signatur-Postfächer (kein `smime`) können laut handler.py nie verschlüsseln und
dürfen daher bypassen.
"""
import importlib

import pytest


@pytest.fixture
def rs(monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a: {"GATEWAY_NAME": "EXO Signature Gateway"}.get(k, ""))
    import regel_split
    importlib.reload(regel_split)
    return regel_split


def test_smime_postfach_kommt_in_die_warte_liste(rs):
    cfg = {
        "g1": {"sig": True, "smime": True, "primary": "enc@firma.example"},
        "g2": {"sig": True, "smime": False, "primary": "sig@firma.example"},
    }
    p = rs.partitioniere(cfg)
    assert p["smime"] == ["enc@firma.example"]
    # Obermenge seit v1.12.188: Die Signatur-Liste bringt JEDE Post zum Gateway
    # (tests/test_verarbeitung.py); die S/MIME-Liste nur den Ausfallschutz.
    assert p["signatur"] == ["enc@firma.example", "sig@firma.example"]


def test_smime_only_ohne_sig_ist_trotzdem_warte(rs):
    """smime=True, sig=False → kann verschlüsseln → Warte-Liste (und Signatur-Liste)."""
    p = rs.partitioniere({"g": {"sig": False, "smime": True, "primary": "a@x.example"}})
    assert p["smime"] == ["a@x.example"]
    assert p["signatur"] == ["a@x.example"]


def test_inaktive_postfaecher_in_keiner_liste(rs):
    p = rs.partitioniere({"g": {"sig": False, "smime": False, "primary": "x@x.example"}})
    assert p == {"signatur": [], "smime": []}


def test_dedupe_und_sortierung(rs):
    cfg = {
        "g1": {"sig": True, "smime": False, "primary": "B@x.example"},
        "g2": {"sig": True, "smime": False, "primary": "a@x.example"},
        "g3": {"sig": True, "smime": False, "primary": "b@x.example"},  # dup (case)
    }
    assert rs.partitioniere(cfg)["signatur"] == ["a@x.example", "b@x.example"]


def test_leere_config(rs):
    assert rs.partitioniere(None) == {"signatur": [], "smime": []}
    assert rs.partitioniere({}) == {"signatur": [], "smime": []}


def test_aktive_adressen_union(rs):
    cfg = {
        "g1": {"sig": True, "smime": True, "primary": "enc@x.example"},
        "g2": {"sig": True, "smime": False, "primary": "sig@x.example"},
        "g3": {"sig": False, "smime": False, "primary": "off@x.example"},  # inaktiv
    }
    assert rs.aktive_adressen(cfg) == ["enc@x.example", "sig@x.example"]


def test_imap_grant_nur_aktive_postfaecher():
    """Least Privilege: IMAP-FullAccess enumeriert nicht mehr tenantweit alle."""
    import inspect
    import setup_wizard
    src = inspect.getsource(setup_wizard.run_imap_access_setup)
    assert "Get-Mailbox -RecipientTypeDetails UserMailbox -ResultSize Unlimited" not in src
    assert "regel_split.aktive_adressen" in src


def test_split_aktiv_liest_setting(monkeypatch):
    import settings_store, regel_split
    monkeypatch.setattr(settings_store, "get", lambda k, *a: True if k == "WATCHDOG_RULE_SPLIT" else "")
    assert regel_split.split_aktiv() is True
    monkeypatch.setattr(settings_store, "get", lambda k, *a: False if k == "WATCHDOG_RULE_SPLIT" else "")
    assert regel_split.split_aktiv() is False


def test_dg_update_delegiert_an_split_wenn_aktiv(monkeypatch):
    """Bei aktivem Split partitioniert run_mailbox_dg_update und ruft den Split-Weg."""
    import settings_store, regel_split, setup_wizard
    cfg = {"g1": {"sig": True, "smime": True, "primary": "enc@x.example"},
           "g2": {"sig": True, "smime": False, "primary": "sig@x.example"}}
    monkeypatch.setattr(regel_split, "split_aktiv", lambda: True)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a: cfg if k == "MAILBOX_CONFIG" else "")
    captured = {}
    monkeypatch.setattr(setup_wizard, "run_rule_split_setup",
                        lambda app, tenant, sig, smime: captured.update(sig=sig, smime=smime) or {"ok": True, "output": ""})
    r = setup_wizard.run_mailbox_dg_update("app", "t.onmicrosoft.com", ["enc@x.example", "sig@x.example"])
    assert r["ok"]
    assert captured["sig"] == ["enc@x.example", "sig@x.example"]   # alle verarbeiteten → Weg zum Gateway
    assert captured["smime"] == ["enc@x.example"]    # verschlüsselungsfähig → zusätzlich Warte-Weg


def test_split_wrapper_uebergibt_regelnamen_als_parameter(monkeypatch):
    """Die Namen kommen aus der EINEN Quelle und werden dem PS-Skript als Parameter
    übergeben — das Skript rät keinen Namen. Guard gegen Rückfall auf Hardcode."""
    from pathlib import Path as _P
    import subprocess as sp
    import setup_wizard, settings_store
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a: {"GATEWAY_NAME": "EXO Signature Gateway",
                                       "LOOP_HEADER": "X-Sig-Applied"}.get(k, ""))
    monkeypatch.setattr(_P, "exists", lambda self: True)
    cap = {}

    class _Proc:
        returncode = 0
        stdout = ""
        stderr = ""
    monkeypatch.setattr(sp, "run", lambda cmd, **k: cap.update(cmd=cmd) or _Proc())

    setup_wizard.run_rule_split_setup("app", "t.onmicrosoft.com", ["sig@x.example"], ["enc@x.example"])
    cmd = cap["cmd"]
    assert "-SigRuleName" in cmd and "Route via EXO Signature Gateway (Signatur)" in cmd
    assert "-SmimeRuleName" in cmd and "Route via EXO Signature Gateway (S/MIME)" in cmd
    # Migrationsquelle (früherer Name, ohne Zusatz) wird mitgegeben:
    assert "-SigRuleNameOld" in cmd and "Route via EXO Signature Gateway" in cmd


def test_dg_update_wrapper_uebergibt_regelnamen(monkeypatch):
    """Auch der Nicht-Split-Pfad (update_mailbox_dg.ps1) bekommt Namen + Altnamen."""
    from pathlib import Path as _P
    import subprocess as sp
    import setup_wizard, settings_store, regel_split
    monkeypatch.setattr(regel_split, "split_aktiv", lambda: False)   # Nicht-Split-Pfad
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a: {"GATEWAY_NAME": "EXO Signature Gateway"}.get(k, ""))
    monkeypatch.setattr(_P, "exists", lambda self: True)
    cap = {}

    class _Proc:
        returncode = 0
        stdout = ""
        stderr = ""
    monkeypatch.setattr(sp, "run", lambda cmd, **k: cap.update(cmd=cmd) or _Proc())

    setup_wizard.run_mailbox_dg_update("app", "t.onmicrosoft.com", ["sig@x.example"])
    cmd = cap["cmd"]
    assert "-RuleName" in cmd and "Route via EXO Signature Gateway (Signatur)" in cmd
    assert "-RuleNameOld" in cmd and "Route via EXO Signature Gateway" in cmd


def test_namen_symmetrisch(rs):
    # Signatur- und S/MIME-Weg tragen symmetrische Zusätze; abgeleitet aus GATEWAY_NAME.
    assert rs.signatur_regelname() == "Route via EXO Signature Gateway (Signatur)"
    assert rs.smime_regelname() == "Route via EXO Signature Gateway (S/MIME)"
    assert rs.signatur_dg_name() == "EXO Signature Gateway - Enabled Mailboxes"
    assert rs.smime_dg_name() == "EXO Signature Gateway - SMIME Mailboxes"
