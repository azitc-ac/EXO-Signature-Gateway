"""Rückbau-Skript: Namen aus derselben Bildung wie die Einrichtung, feste
Reihenfolge (Regeln vor Gruppen), Vorschau ohne Änderung, kein Wildcard-Treffer."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import regel_kennung
import regel_split
import settings_store
import waechter_regel

import rueckbau

SKRIPT = (Path(__file__).resolve().parents[1] / "app" / "scripts" / "rueckbau.ps1").read_text(encoding="utf-8")
GW = "GW Test Gate9"


def _ps(vorlage: str) -> str:
    return vorlage.replace("$gw", GW).replace("$grpScope", f"{GW} - App Scope")


@pytest.fixture
def einstellungen(monkeypatch):
    werte = {"GATEWAY_NAME": GW, "EXO_RULE_SIG": "", "EXO_RULE_SMIME": ""}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    return werte


def test_regelnamen_gleich_wie_einrichtung(einstellungen):
    erwartet = set(regel_kennung.regelnamen())
    assert waechter_regel.regelname() in erwartet and len(erwartet) == 5
    vorlagen = {_ps(v) for v in re.findall(r'"((?:Route via |\$gw - SMIME )[^"]*)"', SKRIPT)}
    assert erwartet <= vorlagen, erwartet - vorlagen


def test_gruppen_und_connectoren_gleich_wie_einrichtung(einstellungen):
    for name in (regel_split.signatur_dg_name(), regel_split.smime_dg_name(),
                 f"{GW} - App Scope", f"{GW} - App Scope - RBAC Scope",
                 f"{GW} - Outbound", f"{GW} - Inbound"):
        assert name in {_ps(v) for v in re.findall(r'"(\$(?:gw|grpScope)[^"]*)"', SKRIPT)}, name
    # Dieselben Bildungen in der Einrichtung (keine eigene Erfindung im Skript)
    quelle = (Path(__file__).resolve().parents[1] / "app" / "setup_wizard.py").read_text(encoding="utf-8")
    import app_bereich
    assert app_bereich.gruppe() == f"{GW} - App Scope"
    assert '"-GroupName", app_bereich.gruppe()' in quelle
    assert 'f"{gateway_name} - Outbound"' in quelle
    assert '"$GroupName - RBAC Scope"' in (Path(__file__).resolve().parents[1] / "app" / "scripts"
                                         / "setup_app_access_policy.ps1").read_text(encoding="utf-8")


def test_vermerk_wie_in_den_einrichtungsskripten():
    ordner = Path(__file__).resolve().parents[1] / "app" / "scripts"
    for datei in ("setup_exo_connector.ps1", "update_mailbox_dg.ps1", "setup_smime_rules.ps1"):
        assert '"##Managed by $GatewayName, last update:' in (ordner / datei).read_text(encoding="utf-8")
    assert '"##Managed by $GatewayName (Split), last update:' in (ordner / "setup_rule_split.ps1").read_text(encoding="utf-8")
    assert '"##Managed by $gw, last update"' in SKRIPT
    assert '"##Managed by $gw (Split), last update"' in SKRIPT


def test_kein_wildcard_auf_namen():
    code = "\n".join(z for z in SKRIPT.splitlines() if not z.lstrip().startswith("#"))
    for verboten in ("-like", "-match", "-notlike", "*"):
        assert verboten not in code, verboten


def test_vorschau_endet_vor_dem_ersten_entfernen():
    code = SKRIPT
    stopp = code.index("if (-not $Ausfuehren)")
    assert stopp < code.index("Remove-"), "Vorschau muss vor jedem Remove- enden"
    assert "$Bestaetigung -cne $gw" in code


def test_reihenfolge_regeln_vor_gruppen():
    schritte = re.findall(r"^\s*Schritt '([^']+)'", SKRIPT, re.M)
    pos = {s: i for i, s in enumerate(schritte)}
    for spaeter in ("Verteilerliste", "Sicherheitsgruppe"):
        assert pos["Transportregel"] < pos[spaeter]
        assert pos["OutboundConnector"] < pos[spaeter]
    assert pos["ApplicationAccessPolicy"] < pos["Sicherheitsgruppe"]
    assert pos["ManagementScope"] < pos["Sicherheitsgruppe"]
    assert pos["ServicePrincipal (EXO)"] == len(schritte) - 1


def test_gemeinsame_remote_domain_wird_nie_entfernt():
    zeile = next(z for z in SKRIPT.splitlines() if "Fund 'RemoteDomain'" in z)
    assert zeile.rstrip().endswith("$false")
    assert "Remove-RemoteDomain" not in SKRIPT


def test_parameter_aus_einstellungen():
    einst = {"GATEWAY_NAME": " GW A ", "CLIENT_ID": "id", "TENANT_DOMAIN": "t.onmicrosoft.com",
             "MAILBOX_CONFIG": {"g1": {"primary": "B@x.example"}, "g2": {"primary": "a@x.example"}, "g3": {}}}
    p = rueckbau.parameter(einst, "/tmp/liste.txt")
    assert p[p.index("-GatewayName") + 1] == "GW A"
    assert p[p.index("-MailboxesFile") + 1] == "/tmp/liste.txt"
    assert "-Mailboxes" not in p                      # die Liste geht nie als Argument
    assert rueckbau.postfaecher(einst) == ["a@x.example", "b@x.example"]
    assert rueckbau.parameter({}, "")[1] == "EXO Signature Gateway"


def test_ohne_anbindung_kein_anmeldeversuch(tmp_path, capsys):
    zert = tmp_path / "auth.pfx"
    assert rueckbau.fehlt({"CLIENT_ID": "", "TENANT_DOMAIN": "t"}, zert) == ["CLIENT_ID", str(zert)]
    zert.write_bytes(b"x")
    assert rueckbau.fehlt({"CLIENT_ID": "id", "TENANT_DOMAIN": "t"}, zert) == []
    datei = tmp_path / "settings.json"
    datei.write_text("{}", encoding="utf-8")
    assert rueckbau.main(["--einstellungen", str(datei)]) == 2
    assert "Keine Exchange-Anbindung" in capsys.readouterr().out
