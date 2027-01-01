"""Was nach einer Aktion auf der Seite steht, im Browser.

* „Neue Passphrase erzeugen“: Die Zustandszeile sagt danach „noch nicht bestätigt“ (der Server setzt die Bestätigung
  zurück), nicht weiter „Passphrase bestätigt“.
* Assistent, Ausfallschutz: „Nur EXO-Ausfallschutz“ und „EXO-Ausfallschutz vorbereiten“ bleiben stimmig, und
  gespeichert wird, was angehakt zu sehen ist — nie still ein abgewählter Haken.
* Mehrere Firmen: Nach dem Speichern steht „✓ gespeichert“ am Knopf, und die Statuszeile zeigt den neuen Stand
  ohne Neuladen. Der Knopf steht danach ohne Drehsymbol da und geht mit der nächsten Änderung wieder auf.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import notbetrieb_schluessel
from test_notbetrieb_webmail import schatten  # noqa: F401  (Fixture)
from test_ui_browser import browser, seite, server  # noqa: F401  (Fixtures)


def _bild(pg, name, sel):
    ziel = os.environ.get("ANSICHT_ZIEL")
    if ziel:
        pg.locator(sel).screenshot(path=str(Path(ziel) / f"{name}.png"))


def test_neue_passphrase_setzt_die_bestaetigung_sichtbar_zurueck(seite, schatten, monkeypatch):  # noqa: F811
    monkeypatch.setattr(notbetrieb_schluessel, "passphrase_bestaetigt", lambda: True)
    assert notbetrieb_schluessel.zustand() == "entsperrt"

    def vorher(pg):
        pg.route("**/api/notbetrieb/verschluesselung/neue-passphrase",
                 lambda r: r.fulfill(status=200, content_type="application/json",
                                     body=json.dumps({"ok": True, "passphrase": "eins-zwei-drei-vier"})))
    pg = seite("/notbetrieb#nb-verschl-karte", breite=1280, hoehe=1000, vorher=vorher)
    zeile = pg.locator("#nb-verschl-zustand")
    assert "Passphrase bestätigt" in zeile.inner_text()
    pg.locator("#nb-verschl-neu").first.click()
    pg.wait_for_function("document.getElementById('nb-verschl-passphrase').textContent === 'eins-zwei-drei-vier'")
    assert "noch nicht bestätigt" in zeile.inner_text(), zeile.inner_text()
    assert "Passphrase bestätigt" not in zeile.inner_text().replace("noch nicht bestätigt", "")
    _bild(pg, "anzeige_neue_passphrase", "#nb-verschl-karte")


def _modus_speichern_mitschreiben(pg, gesendet):
    def antwort(route):
        if route.request.method == "POST":
            gesendet.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))
    pg.route("**/settings", antwort)
    pg.route("**/api/setup/modus-gewaehlt",
             lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": False})))


def test_nur_ausfallschutz_und_vorbereiten_bleiben_stimmig(seite):  # noqa: F811
    gesendet: list = []
    pg = seite("/setup#step-mode", breite=1280, hoehe=1000, vorher=lambda p: _modus_speichern_mitschreiben(p, gesendet))
    pg.evaluate("document.getElementById('step-mode-inhalt').hidden = false")
    pg.evaluate("document.querySelectorAll('#step-mode-inhalt [style*=\"display:none\"]').forEach(e => e.style.display = '')")
    nb, nur = pg.locator("#notbetrieb-wizard"), pg.locator("#notbetrieb-nur-wizard")
    if nb.is_checked():
        nb.click()
    if nur.is_checked():
        nur.click()
    nur.click()
    assert nur.is_checked() and nb.is_checked(), "die Rolle setzt den Ausfallschutz voraus und schaltet ihn mit ein"
    nb.click()
    assert not nb.is_checked() and not nur.is_checked(), "wer den Ausfallschutz abwählt, wählt die Rolle mit ab"
    # Auch wenn die Kopplung umgangen wird: gespeichert wird nie ein Haken, den man abgewählt sieht.
    pg.evaluate("document.getElementById('notbetrieb-nur-wizard').checked = true")
    pg.locator("button", has_text="Modus speichern").click()
    pg.wait_for_function("document.getElementById('mode-result').textContent.length > 0")
    assert gesendet and gesendet[-1]["NOTBETRIEB_AKTIV"] is False and gesendet[-1]["NOTBETRIEB_NUR"] is False, gesendet


def test_mehrere_firmen_speichern_meldet_am_knopf_und_fuehrt_die_statuszeile_nach(seite, monkeypatch):  # noqa: F811
    import ews_organisation
    import intern
    monkeypatch.setattr(ews_organisation, "mehrere", lambda: True)
    monkeypatch.setattr(intern, "firmen_stand",
                        lambda: ("warnung", "Keiner Firma zugeordnet, gelten für alle als intern: sued.example"))

    def vorher(pg):
        pg.route("**/settings", lambda r: r.fulfill(status=200, content_type="application/json",
                                                    body=json.dumps({"ok": True})) if r.request.method == "POST"
                 else r.continue_())
        pg.route("**/api/firmen/stand", lambda r: r.fulfill(
            status=200, content_type="application/json",
            body=json.dumps({"ok": True, "zustand": "ok", "text": "Alle bekannten Domänen des Tenants sind einer Firma zugeordnet."})))
    pg = seite("/settings/signature#firmen", breite=1280, hoehe=1000, vorher=vorher)
    stand = pg.locator("#firmen-stand")
    assert "sued.example" in stand.inner_text() and stand.get_attribute("data-zustand") == "warnung"
    pg.locator("#firma-domaenen").fill("nord.example, sued.example")
    pg.locator("#firma-btn").click()
    pg.wait_for_function("document.getElementById('firmen-stand').dataset.zustand === 'ok'")
    assert "Alle bekannten Domänen" in stand.inner_text()
    assert "gespeichert" in pg.locator("#firma-result").inner_text(), repr(pg.locator("#firma-result").inner_text())
    # Der Knopf steht danach wieder normal da: kein Drehsymbol, Text „Speichern“, gesperrt, weil nichts offen ist …
    knopf = pg.locator("#firma-btn")
    assert knopf.get_attribute("data-laeuft") is None, "Drehsymbol dreht nach dem Speichern weiter"
    assert knopf.inner_text().strip() == "Speichern" and knopf.is_disabled()
    _bild(pg, "anzeige_firmen", "#firmen")
    # … und geht mit der nächsten Änderung wieder auf.
    pg.locator("#firma-domaenen").fill("nord.example")
    pg.wait_for_function("!document.getElementById('firma-btn').disabled")
    assert "noch nicht gespeichert" in pg.locator("#firma-result").inner_text()
