"""Ändert das Gateway von selbst etwas in Exchange, steht es als INFO mit Postfach und Änderung im Protokoll."""
import logging

import health_check
import setup_wizard


def test_pruefung_schreibt_info_zeile(monkeypatch, caplog):
    monkeypatch.setattr(health_check.settings_store, "get", lambda k, d=None: [])
    monkeypatch.setattr(health_check.settings_store, "force_update", lambda d: None)
    with caplog.at_level(logging.INFO, logger=health_check.log.name):
        health_check._append_audit("dg_member_added", "max@firma.at", "Automatisch zur DG hinzugefügt")
    zeilen = [r for r in caplog.records if r.levelno == logging.INFO and "max@firma.at" in r.getMessage()]
    assert zeilen and "zur DG hinzugefügt" in zeilen[0].getMessage()


def test_gruppenaenderungen_aus_einzel_und_sammelweg():
    ausgabe = "\n".join([
        "[AAP] Mitglieder", "[OK] Sammelaufruf: 3 Mitglieder gesetzt (+1 / -1)", "[OK] Added: neu@firma.at",
        "[OK] Removed: alt@firma.at", "[OK] Bereits Mitglied: da@firma.at", "[ERROR] Failed to add x@firma.at : nein",
        "[DG-SYNC] 'G': Soll 3, einzeln hinzugefuegt 0, einzeln entfernt 0, Fehler 0, Sammelaufruf ja"])
    assert setup_wizard.gruppen_aenderungen(ausgabe) == [("hinzu", "neu@firma.at"), ("weg", "alt@firma.at")]
    assert setup_wizard.gruppen_aenderungen("") == []


def test_sammelaufruf_nennt_jede_adresse():
    from pathlib import Path
    ps = (Path(__file__).resolve().parent.parent / "app" / "scripts" / "dg_mitglieder.ps1").read_text(encoding="utf-8")
    sammel = ps[ps.index("$sammel = 'ja'"):ps.index("} catch {", ps.index("$sammel = 'ja'"))]
    assert 'foreach ($m in $hinzu) { Write-Host "[OK] Added: $m"' in sammel
    assert 'foreach ($m in $weg) { Write-Host "[OK] Removed: $m"' in sammel
    assert sammel.index("Added: $m") < sammel.index("$hinzu = @()"), "vor dem Leeren der Listen ausgeben"
