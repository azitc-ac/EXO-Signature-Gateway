"""Grenze für übersprungene Tests — ein Skip ist in der CI ein Fehler.

Ein Test, der sich überspringt, sieht im Ergebnis aus wie ein bestandener: Der
Lauf ist grün. 15 Module hängen an `pytest.importorskip("starlette.testclient")`
— fehlte httpx in der Lock-Datei, verschwänden sie alle still, darunter die
Rechteprüfung (test_rollen.py). Ein Netz, das sich still abmeldet, hält nichts.

Mit `SKIP_GRENZE=1` (in der CI gesetzt) scheitert der Lauf an jedem Skip, der
nicht in ERLAUBT steht. Lokal bleibt ein Skip ein Skip: Dort fehlt mitunter
node, ein Relay-Klon oder ein Browser, und das soll niemanden am Testen hindern.

Eingebunden über tests/conftest.py (pluginmanager.register), damit es auch in
einem Unterprozess mit `-p skip_grenze` wirkt — so prüft es test_skip_grenze.py.
"""
from __future__ import annotations

import os
from pathlib import Path

# Datei → Grund. Gilt NICHT, wenn BROWSER_PFLICHT=1 (Browser-Job): dort darf
# kein Browser-Test fehlen.
ERLAUBT_OHNE_BROWSER = {
    "test_ui_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_mobil_alle_seiten.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_azure_dns_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_kaestchen_zeile.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_modus_addin_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_senden_optionen_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_addin_info_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_speicher_rundlauf_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_wache_label.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_reiterleiste_leer.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_auswahl_bedienbar.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_app_bereich_ui.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_addin_hochladen.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_umbau_editor_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_update_backup_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_rechnungen_ansehen.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_umbau_einricht_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_diagnose_seite.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_umbau_gliederung_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_umbau_mails_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_umbau_notfall_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_umbau_postf_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_umbau_signatur_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_addin_postfaecher.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_waechter_anzeige_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_ausscheiden_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_anzeige_nach_aktion_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_zertifikat_erscheint_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_umbau_smime_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_rueckmeldung_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_umbau_statistik_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_ui_a_fehler.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_ui_b_fehler.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_ui_c_fehler.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_ui_d_fehler.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_ui_e_fehler.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_ui_f_fehler_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_abweichend_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_ausnahmen_karte.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_werk_freigabe.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_bedienung_verwaltung.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_einrichtung_eingaben.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_endbenutzer_rueckmeldung.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_enter_kennwort.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_handy_mitarbeiterseiten.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_host_neustart.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_it_kontakt_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_mail_knopf.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_nach_update_oben.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_portal_handy.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_portal_link_browser.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_reiterleiste_oberkante.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
    "test_vorlage_fremd_und_ersatz.py": "Browser-Tests laufen im eigenen CI-Job mit BROWSER_PFLICHT=1",
}

_uebersprungen: list[tuple[str, str]] = []


# Datei → Grund. Der Vergleich mit der Gegenseite im Hub braucht deren Quellbaum (HUB_BAUM); in der CI fehlt er,
# in der Vorabprüfung (tools/vorab_pruefen.sh) läuft er. Nur Tests, die ausschließlich daran hängen.
ERLAUBT_OHNE_HUB = {
    "test_einrichtung_hub.py": "Vergleich der sieben Merkmale mit der Gegenseite im Hub (HUB_BAUM)",
}


def erlaubt() -> dict[str, str]:
    return {} if os.environ.get("BROWSER_PFLICHT") == "1" else {**ERLAUBT_OHNE_BROWSER, **ERLAUBT_OHNE_HUB}


def fremde(liste: list[tuple[str, str]], erlaubt_: dict[str, str]) -> list[tuple[str, str]]:
    return [(n, g) for n, g in liste if Path(n.split("::")[0]).name not in erlaubt_]


def _grund(report) -> str:
    lr = report.longrepr
    if isinstance(lr, tuple) and len(lr) == 3:
        return str(lr[2])
    return str(lr)[:200]


def pytest_collectreport(report):
    if report.skipped:
        _uebersprungen.append((report.nodeid, _grund(report)))


def pytest_runtest_logreport(report):
    # xfail zählt mit: auch ein erwarteter Fehlschlag prüft nichts.
    if report.skipped:
        _uebersprungen.append((report.nodeid, _grund(report)))


def pytest_sessionfinish(session, exitstatus):
    if os.environ.get("SKIP_GRENZE") != "1":
        return
    zu_viel = fremde(_uebersprungen, erlaubt())
    if not zu_viel:
        return
    zeilen = "\n".join(f"  {n}: {g}" for n, g in zu_viel)
    tr = session.config.pluginmanager.get_plugin("terminalreporter")
    text = ("SKIP_GRENZE: übersprungene Tests ausserhalb der begründeten Liste "
            f"(tests/skip_grenze.py):\n{zeilen}")
    if tr:
        tr.write_line("")
        tr.write_line(text, red=True, bold=True)
    else:
        print(text)
    session.exitstatus = 1
