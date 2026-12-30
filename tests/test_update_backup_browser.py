"""„Jetzt aktualisieren“ mit Haken „Vorher ein Backup herunterladen“: Ohne gespeichertes Backup startet kein Update."""
import json

import pytest

from test_ui_browser import browser, server, seite  # noqa: F401

# Ersatz für den Speichern-Dialog: merkt sich, was geschrieben wurde. `wie` steuert Abbruch und Fehler.
DIALOG = """(wie) => {
  window._d = {name: '', bytes: 0, kopf: '', entfernt: false, abgebrochen: false, gerufen: 0};
  window.showSaveFilePicker = async (o) => {
    window._d.gerufen++; window._d.name = o.suggestedName; window._d.aktiv = navigator.userActivation.isActive;
    if (wie === 'abbruch') throw new DOMException('zu', 'AbortError');
    if (wie === 'verboten') throw new DOMException('nein', 'SecurityError');
    return {
      createWritable: async () => new WritableStream({
        write(teil) { if (wie === 'voll') throw new Error('Datenträger voll');
                      if (!window._d.bytes) window._d.kopf = String.fromCharCode(...teil.slice(0, 5)); window._d.bytes += teil.length; }}),
      getFile: async () => ({size: wie === 'kurz' ? window._d.bytes - 1 : window._d.bytes}),
      remove: async () => { window._d.entfernt = true; }};
  };
}"""


@pytest.fixture
def lage(seite):  # noqa: F811
    """Betriebsseite; Starts des Updates werden gezählt statt ausgeführt."""
    starts = []

    def oeffnen(wie=None):
        def vorher(pg):
            pg.route("**/api/system/update", lambda r: (starts.append(json.loads(r.request.post_data)),
                                                        r.fulfill(json={"ok": True}))[1])
        pg = seite("/settings/betrieb", breite=1280, vorher=vorher)
        pg.evaluate("document.getElementById('upd-btn').disabled = false; _watcherOk = true; _updStartPolling = () => {}")
        pg.evaluate(DIALOG, wie) if wie else pg.evaluate("delete window.showSaveFilePicker; window.showSaveFilePicker = undefined")
        return pg
    return oeffnen, starts


def _status(pg):
    return pg.inner_text("#upd-status")


def test_erst_speichern_dann_aktualisieren(lage):
    oeffnen, starts = lage
    pg = oeffnen("gut")
    pg.click("#upd-btn")
    pg.wait_for_function("document.getElementById('upd-status').textContent.includes('Update wird gestartet')")
    d = pg.evaluate("window._d")
    assert d["aktiv"] is True, "der Dialog muss direkt nach dem Klick kommen, sonst verweigert ihn der Browser"
    assert d["name"].startswith("exo-gateway-backup-") and d["name"].endswith(".zip")
    assert d["kopf"][:2] == "PK" and d["bytes"] > 200 and len(starts) == 1


@pytest.mark.parametrize("wie, grund, entfernt", [("abbruch", "abgebrochen", False), ("voll", "Datenträger voll", True),
                                                  ("kurz", "unvollständig", True)])
def test_ohne_gespeichertes_backup_kein_update(lage, wie, grund, entfernt):
    oeffnen, starts = lage
    pg = oeffnen(wie)
    pg.click("#upd-btn")
    pg.wait_for_function("document.getElementById('upd-status').textContent.includes('nicht gestartet')")
    assert grund in _status(pg) and starts == []
    assert pg.evaluate("window._d.entfernt") is entfernt, "eine halbe Datei sähe aus wie ein Backup"
    assert pg.is_enabled("#upd-btn") and pg.inner_text("#upd-btn").strip() == "Jetzt aktualisieren"


def test_scheitert_das_erstellen_startet_nichts(lage):
    oeffnen, starts = lage
    pg = oeffnen("gut")
    pg.route("**/api/backup/download*", lambda r: r.fulfill(status=507, json={"detail": "Zu wenig freier Platz"}))
    pg.click("#upd-btn")
    pg.wait_for_function("document.getElementById('upd-status').textContent.includes('nicht gestartet')")
    assert "Zu wenig freier Platz" in _status(pg) and starts == []


@pytest.mark.parametrize("wie", [None, "verboten"])
@pytest.mark.parametrize("antwort", [True, False])
def test_ohne_dialog_fragt_die_seite_nach(lage, wie, antwort):
    """Firefox und Safari melden nicht, ob die Datei ankam."""
    oeffnen, starts = lage
    pg = oeffnen(wie)
    pg.evaluate("a => { window._frage = ''; window.confirm = t => { window._frage = t; return a; }; }", antwort)
    with pg.expect_download() as dl:
        pg.click("#upd-btn")
    assert dl.value.suggested_filename.endswith(".zip")
    pg.wait_for_function("document.getElementById('upd-status').textContent.includes('gestartet')")
    assert "Download-Ordner" in pg.evaluate("window._frage")
    pg.wait_for_timeout(200)
    assert len(starts) == int(antwort)


def test_mit_passwort_verschluesselt_und_tippfehler_haelt_an(lage):
    oeffnen, starts = lage
    pg = oeffnen("gut")
    pg.click("#upd-backup-pw-schutz summary")
    pg.fill("#upd-backup-pw", "geheim-genug")
    pg.fill("#upd-backup-pw2", "geheim-genau")
    pg.click("#upd-btn")
    assert "nicht überein" in pg.inner_text("#upd-backup-pw-schutz") and pg.evaluate("window._d.gerufen") == 0 and starts == []
    pg.fill("#upd-backup-pw2", "geheim-genug")
    pg.click("#upd-btn")
    pg.wait_for_function("document.getElementById('upd-status').textContent.includes('Update wird gestartet')")
    d = pg.evaluate("window._d")
    assert d["name"].endswith(".gwbak") and d["kopf"] == "EXOGW" and len(starts) == 1


def test_haken_aus_startet_sofort_und_wird_gemerkt(lage, monkeypatch):
    import settings_store
    monkeypatch.setitem(settings_store._data, "UPDATE_BACKUP", True)
    oeffnen, starts = lage
    pg = oeffnen("gut")
    with pg.expect_response("**/settings"):
        pg.uncheck("#upd-backup")
    pg.wait_for_function("document.getElementById('upd-backup-pw-schutz').hidden")
    assert settings_store.get("UPDATE_BACKUP") is False
    pg.click("#upd-btn")
    pg.wait_for_function("document.getElementById('upd-status').textContent.includes('Update wird gestartet')")
    assert pg.evaluate("window._d.gerufen") == 0 and len(starts) == 1


def test_haken_ist_ab_werk_an():
    import settings_store
    assert settings_store.DEFAULTS["UPDATE_BACKUP"] is True


def test_backup_erstellen_hat_dasselbe_passwortfeld(lage):
    """Beide Karten stehen auf einer Seite und nutzen einen Baustein."""
    oeffnen, starts = lage
    pg = oeffnen("gut")
    form = "id => document.getElementById(id + '-schutz').outerHTML.replaceAll(id, 'X').replace(/data-enter=\"[^\"]*\"/g, '')"
    assert pg.evaluate(form, "upd-backup-pw") == pg.evaluate(form, "backup-passwort")
    assert not pg.is_visible("#backup-passwort")
    pg.click("#backup-passwort-schutz summary")
    pg.fill("#backup-passwort", "geheim-genug")
    pg.fill("#backup-passwort2", "geheim-genau")
    pg.click("#backup-passwort-schutz summary")                    # zugeklappt: Die Meldung muss trotzdem zu sehen sein
    pg.click("#backup-dl-btn")
    assert "nicht überein" in pg.inner_text("#backup-passwort-schutz") and pg.is_visible("#backup-passwort2")
    pg.fill("#backup-passwort2", "geheim-genug")
    with pg.expect_download() as dl:
        pg.click("#backup-dl-btn")
    assert dl.value.suggested_filename.endswith(".gwbak") and starts == []
