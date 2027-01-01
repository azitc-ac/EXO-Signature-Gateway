"""Gemeinsame Vorbereitung für die Testsuite.

Die Anwendung importiert ihre Module flach (`import config`, `import secure_io`),
weil sie im Container unter `/app` liegt. Damit die Tests dieselben Importe
benutzen können — und nicht eine Sonderform, die vom Produktivpfad abweicht —
wird `app/` hier auf den Suchpfad gelegt.

⚠️ DATA_DIR wird gesetzt, BEVOR irgendein Anwendungsmodul importiert wird.

Die Module lesen `config.DATA_DIR` beim Import und legen daraus ihre Pfade fest
(`settings_store.SETTINGS_FILE`, `smime_store.SMIME_DIR`, …). Wer die Variable
erst danach umbiegt, ändert nichts mehr — die Konstanten stehen bereits.

Müsste jeder Test sein Modul einzeln umbiegen, schriebe ein vergessenes Modul
während des Testlaufs in das ECHTE Datenverzeichnis — also dorthin, wo
CLIENT_SECRET und MAILBOX_CONFIG liegen. Ein Verzeichnis, das es im Testlauf gar nicht gibt, kann
niemand versehentlich treffen: Der Pfad zeigt auf ein Wegwerf-Verzeichnis, und
`/app/data` existiert auf dem Entwicklungsrechner ohnehin nicht.
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TEST_DATA = Path(tempfile.mkdtemp(prefix="exo-tests-data-"))
os.environ.setdefault("DATA_DIR", str(_TEST_DATA))

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
# Prüfwerkzeuge importieren Geschwister (hub_baum) aus ihrem Ordner — als Skript
# gestartet liegt der im Suchpfad, per spec_from_file_location geladen nicht. Ohne
# diese Zeile hinge ein Werkzeugtest davon ab, ob ein anderer Test tools/ schon
# ergänzt hat. Hinten angehängt: app/ geht bei gleichem Namen vor.
sys.path.append(str(APP.parent / "tools"))


sys.path.insert(0, str(Path(__file__).resolve().parent))
import netz_sperre  # noqa: E402

netz_sperre.NEBENABRUFE.add("exogateway.zarenko.net")      # gibt es eine neue Fassung? Zweite Quelle, wenn GitHub nicht antwortet (updater)
netz_sperre.einrichten()          # vor jedem Anwendungsmodul: wer sich socket-Funktionen beim Import merkt, bekommt die gesperrten


@pytest.fixture(autouse=True)
def _kein_netz(request, monkeypatch):
    """Rot, sobald ein Test nach außen will, auch wenn der Code den Fehler abfängt. Erste Fixture, also zuletzt geprüft."""
    netz_sperre.versuche.clear()
    netz_sperre.erlaubt = {h for m in request.node.iter_markers("netz_lesend") for h in m.args}
    monkeypatch.setattr("urllib.request.urlopen", netz_sperre.nebenabruf)
    yield
    netz_sperre.erlaubt = set()
    offen = list(dict.fromkeys(netz_sperre.versuche))
    netz_sperre.versuche.clear()
    assert not offen, "Der Test will ins Netz, die Gegenstelle gehört ersetzt: " + "; ".join(offen)


def test_datenverzeichnis() -> Path:
    """Das Wegwerf-Verzeichnis dieses Laufs — für Tests, die es brauchen."""
    return _TEST_DATA


@pytest.fixture
def data_dir(tmp_path):
    """Leeres Datenverzeichnis. NIEMALS gegen /app/data testen — ein
    versehentlicher Schreibvorgang würde dort CLIENT_SECRET und MAILBOX_CONFIG
    überschreiben.

    Nach dem Test werden die Rechte wieder gelockert: die Tests härten
    absichtlich auf 600/700, und pytest bekommt seinen temporären Baum danach
    nicht mehr weggeräumt (`PermissionError` beim `rm_rf`). Die Warnungen
    daraus würden in der CI echte Meldungen überdecken.
    """
    d = tmp_path / "data"
    d.mkdir()
    yield d
    for p in sorted(d.rglob("*"), reverse=True):
        try:
            p.chmod(0o700 if p.is_dir() else 0o600)
        except OSError:
            pass


@pytest.fixture(autouse=True)
def _protokollstufe_je_test():
    """Wer LOG_LEVEL über die Oberfläche speichert, stellt den Wurzel-Logger des ganzen Prozesses um
    (log_manager.stufe_anwenden): Nach „ERROR“ fehlten jedem späteren Test die Warnungen in `caplog`."""
    import logging
    wurzel = logging.getLogger()
    vorher = wurzel.level
    yield
    wurzel.setLevel(vorher)


@pytest.fixture(autouse=True)
def _ews_ausfallsperre_leeren():
    """Die Ausfallsperre der EWS-Anbindung (ews_onprem._ausfall) ist Prozesszustand.
    Ein Test, der eine gestörte Verbindung nachstellt, darf den nächsten nicht
    ohne Netzaufruf scheitern lassen. Nur leeren, wenn das Modul schon geladen ist."""
    m = sys.modules.get("ews_onprem")
    if m is not None and hasattr(m, "_ausfall"):
        for stand in m._ausfaelle.values():
            stand.clear()
    yield


@pytest.fixture(autouse=True)
def _ews_zuordnung_datenbank(tmp_path, monkeypatch):
    """Nachweise der Exchange-Organisationen (ews_organisation.py): je Test eine leere Datei, keine alte Pause."""
    import ews_organisation
    monkeypatch.setattr(ews_organisation, "_DB", tmp_path / "ews_zuordnung.db")
    ews_organisation._gescheitert.clear()
    yield


# Prozessweite ContextVars der Anwendung mit ihrer Vorgabe. Ein Test, der den echten Weg durchläuft
# (etwa `reinject.send`), setzt sie im Haupt-Kontext des Prozesses; `asyncio.run` kopiert diesen
# Kontext in den nächsten Test, der dann das Ergebnis des vorigen sieht — je nachdem, welche Tests
# derselbe Worker zuvor bekam. Jede ContextVar der Anwendung muss hier stehen
# (tests/test_contextvars_zuruecksetzen.py).
CONTEXTVAR_VORGABEN = {
    ("smime_spur", "_mail"): None,
    ("aenderungsprotokoll", "_jetzt"): None,
    ("zertifikat_herkunft", "_jetzt"): "",
    ("reinject", "_eingereiht"): None,
    ("ews_organisation", "_aktuell"): None,
    ("reinject", "_zuletzt"): False,
    ("reinject", "_zuletzt_abgewiesen"): None,
    ("bilanz", "_buch"): None,
    ("handler", "_relay_einlieferung"): None,
    ("handler", "_mail_in_arbeit"): None,
    ("bilanz", "_pause"): False,
    ("gesendete_kopie", "_lauf"): None,
    ("absender_echt", "von_aussen"): False,
    ("absender_echt", "aus_exchange"): False,
    ("absender_echt", "freigegeben"): False,
    ("smtp_senden", "_laufend"): None,
    ("reinject", "_umleitung"): None,
    ("abwesenheit", "_poll_client"): None,
    ("notbetrieb", "eingang_ordner"): "inbox",
    ("notbetrieb", "eingang_quelle"): "",
    ("notbetrieb", "webmail_bearbeiter"): "",
    ("ews_onprem", "_sperre_umgehen"): False,
    ("ews_onprem", "_zugang_probe"): None,
    ("policies", "ohne_addin"): False,
    ("probelauf", "_aktiv"): False,
    ("mail_trace", "_current"): "",
    ("mail_trace", "_lang"): "",
}


@pytest.fixture(autouse=True)
def _warteschlange_je_test(monkeypatch):
    """Jeder Test hat seine eigene Warteschlange zurückgehaltener Mails. DATA_DIR wird an die xdist-
    Arbeiter vererbt und ist damit für alle EIN Ordner: Mails eines Tests erschienen sonst in Seiten
    und Zählern parallel laufender Tests (Band „Mails brauchen deine Entscheidung“, Layout +152 px)."""
    import held_mails
    import config
    import shutil
    import uuid
    ordner = Path(config.DATA_DIR) / "held_mails_tests" / uuid.uuid4().hex
    ordner.mkdir(parents=True)
    monkeypatch.setattr(held_mails, "_HELD_DIR", ordner)
    monkeypatch.setattr(held_mails, "_voll_cache", None)
    yield
    shutil.rmtree(ordner, ignore_errors=True)


@pytest.fixture(autouse=True)
def _sammel_festhalten_je_test(monkeypatch, tmp_path):
    """Die Vormerkungen des Sammellaufs (`sammelbestellung._festhalten_offen` und die Anhängedatei) sind Prozess-
    bzw. Plattenzustand, und DATA_DIR ist für alle xdist-Arbeiter EIN Ordner: Vormerkungen eines Tests erschienen
    sonst beim Schreiben eines anderen Tests in dessen CA_USER_CONFIG. Jeder Test hat leere Vormerkungen und
    seine eigene Anhängedatei. Nur, wenn das Modul schon geladen ist."""
    m = sys.modules.get("sammelbestellung")
    if m is not None and hasattr(m, "_festhalten_offen"):
        monkeypatch.setattr(m, "_festhalten_journal", lambda: tmp_path / "sammel_festhalten.jsonl")
        m._festhalten_offen.clear()
    yield
    m = sys.modules.get("sammelbestellung")
    if m is not None and hasattr(m, "_festhalten_offen"):
        m._festhalten_offen.clear()


@pytest.fixture(autouse=True)
def _eingang_schutz_je_test(tmp_path_factory, monkeypatch):
    """Die Tabelle der zugestellten Einlieferungen (`eingang_schutz`) ist Prozesszustand und liegt auch auf der
    Platte (je Test eine eigene Datei: DATA_DIR ist für alle xdist-Arbeiter derselbe Ordner). Tests benutzen
    dieselben Message-IDs; ohne Leeren sähe der zweite Test seine Mail als Duplikat des ersten."""
    import eingang_schutz
    datei = tmp_path_factory.mktemp("eingang") / "eingang_schutz.json"   # nicht in tmp_path: andere Tests zählen dort Dateien
    monkeypatch.setattr(eingang_schutz, "_pfad", lambda: datei)
    m = sys.modules.get("eingang_schutz")
    if m is not None:
        m.zuruecksetzen_fuer_tests()
    yield
    m = sys.modules.get("eingang_schutz")
    if m is not None:
        m.zuruecksetzen_fuer_tests()


@pytest.fixture(autouse=True)
def _platzband_ruhig():
    """Das Band „Speicherplatz“ hängt an der Platte des Entwicklungsrechners; seine Tests setzen es selbst."""
    from webui import deps
    alt = deps.templates.env.globals.get("plattenplatz_gemeldet")
    deps.templates.env.globals["plattenplatz_gemeldet"] = lambda: None
    yield
    deps.templates.env.globals["plattenplatz_gemeldet"] = alt


@pytest.fixture(autouse=True)
def _bilanz_aus(monkeypatch):
    """Die Empfänger-Bilanz (bilanz.py) prüft am Ende von handle_DATA. Tests, die `reinject.send`
    nachbilden, trügen nie Ergebnisse ein und meldeten jede Mail als Lücke; sie prüfen etwas anderes.
    Die Bilanz prüfen `tests/test_bilanz_zweige.py` und `tests/test_enc_gemischte_empfaenger.py`
    (Fixture `bilanz_scharf`)."""
    import bilanz
    monkeypatch.setattr(bilanz, "PRUEFUNG", False)
    monkeypatch.setattr(bilanz, "STRENG", False)
    yield


@pytest.fixture(autouse=True)
def _contextvars_zuruecksetzen():
    """Jeder Test beginnt mit den Vorgaben aller ContextVars (nur für schon geladene Module)."""
    for (modul, name), vorgabe in CONTEXTVAR_VORGABEN.items():
        m = sys.modules.get(modul)
        if m is not None and hasattr(m, name):
            getattr(m, name).set(vorgabe)
    if "reinject" in sys.modules:
        sys.modules["reinject"]._belegt.clear()             # bestätigte Empfänger je Message-ID aus dem vorigen Test
    yield


@pytest.fixture(autouse=True)
def _mail_audit_merker():
    """`init_db()` gilt für die Datei, auf die DB_PATH in dem Moment zeigt. Viele Tests biegen DB_PATH um und
    bekommen ihn danach zurück, den Merker aber nicht: Der nächste Test hielte eine Datei ohne Tabellen für bereit."""
    import mail_audit
    vorher = mail_audit._initialised
    yield
    mail_audit._initialised = vorher


@pytest.fixture(autouse=True)
def _addin_laufzeit_datenbank(tmp_path, monkeypatch):
    """Die Messung des Add-in-Codes liegt in einer eigenen sqlite-Datei (addin_laufzeit.py).
    Jeder Test bekommt eine leere; sonst sähe er die Messungen des vorigen."""
    import addin_laufzeit
    monkeypatch.setattr(addin_laufzeit, "_DB", tmp_path / "addin_laufzeit.db")
    addin_laufzeit._zuruecksetzen()
    yield
    addin_laufzeit._zuruecksetzen()


@pytest.fixture(autouse=True)
def _smime_optionen_datenbank(tmp_path, monkeypatch):
    """Die persönlichen S/MIME-Optionen liegen in einer eigenen sqlite-Datei (smime_optionen.py)."""
    import smime_optionen
    monkeypatch.setattr(smime_optionen, "_DB", tmp_path / "smime_optionen.db")
    smime_optionen._zuruecksetzen()
    yield
    smime_optionen._zuruecksetzen()


@pytest.fixture(autouse=True)
def _addin_ereignisse_datenbank(tmp_path, monkeypatch):
    """Die Ereigniszähler des Senden-Add-ins liegen in einer eigenen sqlite-Datei (addin_ereignisse.py)."""
    import addin_ereignisse
    monkeypatch.setattr(addin_ereignisse, "_DB", tmp_path / "addin_ereignisse.db")
    addin_ereignisse._zuruecksetzen()
    yield
    addin_ereignisse._zuruecksetzen()


@pytest.fixture(autouse=True)
def _gesundheit_datenbank(tmp_path, monkeypatch):
    """Die Postfach-Gesundheit liegt in einer eigenen sqlite-Datei (gesundheit_store.py).
    Jeder Test bekommt eine leere; sonst sähe er die Einträge des vorigen — und schriebe in das
    echte data/-Verzeichnis."""
    import gesundheit_store
    monkeypatch.setattr(gesundheit_store, "_DB", tmp_path / "mailbox_health.db")
    gesundheit_store._zuruecksetzen()
    yield
    gesundheit_store._zuruecksetzen()


def mode_of(path: Path) -> str:
    """Rechte als dreistellige Oktalzeichenkette, z.B. '600'."""
    import stat
    return oct(stat.S_IMODE(path.stat().st_mode))[-3:]


def _meminfo_lesen() -> str:
    try:
        return Path("/proc/meminfo").read_text()
    except OSError:
        return ""                        # kein Linux: keine Sperre


def teil_auswaehlen(items: list, teil: str) -> tuple[list, list]:
    """„i/n“ (i ab 1): jeder n-te Test ab dem i-ten. Liefert (behalten, abgewählt).
    Die n Teile zusammen sind genau die Menge aller Tests — jeder in genau einem."""
    i, n = (int(x) for x in teil.split("/"))
    if not 1 <= i <= n:
        raise pytest.UsageError(f"--teil={teil}: erwartet i/n mit 1 <= i <= n")
    return ([t for k, t in enumerate(items) if k % n == i - 1],
            [t for k, t in enumerate(items) if k % n != i - 1])


def pytest_addoption(parser):
    parser.addoption("--teil", default="", metavar="I/N",
                     help="nur den I-ten von N gleich großen Teilen der gesammelten Tests laufen lassen "
                          "(CI: Browser-Tests auf mehrere Jobs verteilen)")


def pytest_collection_modifyitems(config, items):
    teil = config.getoption("--teil")
    if teil:
        behalten, abgewaehlt = teil_auswaehlen(items, teil)
        config.hook.pytest_deselected(items=abgewaehlt)
        items[:] = behalten


def pytest_configure(config):
    """Nicht starten, wenn der Rechner schon ausgelastet ist (tests/speicher_sperre.py).
    Dazu die Grenze für übersprungene Tests (tests/skip_grenze.py, wirkt mit SKIP_GRENZE=1)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import skip_grenze
    # config ist None, wenn test_speicher_sperre.py die Funktion direkt ruft.
    if config is not None and not config.pluginmanager.has_plugin("skip_grenze"):
        config.pluginmanager.register(skip_grenze, "skip_grenze")
    if os.environ.get("PYTEST_SPEICHER_EGAL") == "1":
        return
    import speicher_sperre
    grund = speicher_sperre.einwand(_meminfo_lesen())
    if grund:
        raise pytest.UsageError(grund)


@pytest.fixture(autouse=True)
def notbetrieb_schluessel_frei(monkeypatch):
    """Die Kopie des Ausfallschutzes ist verschlüsselt (notbetrieb_schluessel): Tests arbeiten mit einem
    Wegwerf-Datenschlüssel im Speicher. Wer das Sperren prüft, ruft `vergessen()` selbst.

    Der Wegwerf-Schlüssel gilt als eingerichtet (sonst wäre jeder Test im Zustand `ungesichert`: Schlüssel im
    Speicher, Schlüsseldatei fehlt), ohne die teure Passphrase-Ableitung je Test. Ruft ein Test `einrichten()`,
    übernimmt er den Wegwerf-Schlüssel als Datenschlüssel: Was der Test vorher angelegt hat, bleibt lesbar."""
    import os

    import notbetrieb_schluessel as nbs
    frei = os.urandom(32)
    nbs._dek = frei
    eingerichtet, einrichten = nbs.eingerichtet, nbs.einrichten
    wegwerf = {"dek": frei}            # nach einrichten() gilt der Schlüssel als echt: Datei fehlt → ungesichert
    monkeypatch.setattr(nbs, "eingerichtet", lambda: eingerichtet() or (wegwerf["dek"] is not None and nbs._dek is frei))
    umschlaege = nbs._umschlaege
    monkeypatch.setattr(nbs, "_umschlaege",
                        lambda: umschlaege() if eingerichtet() or wegwerf["dek"] is None else {"version": 1})

    def _einrichten(*a, **k):
        if not (wegwerf["dek"] is not None and nbs._dek is frei):
            return einrichten(*a, **k)
        # Übernehmen: Was mit dem Wegwerf-Schlüssel angelegt wurde, ist mit ihm lesbar und kein Rest, der zur
        # Seite muss (das gilt nur für Reste eines VERLORENEN Schlüssels).
        nbs._dek, wegwerf["dek"] = None, None
        monkeypatch.setattr(nbs, "_neuer_datenschluessel", lambda: frei)
        reste, nbs.verschluesselte_reste = nbs.verschluesselte_reste, lambda: False
        try:
            return einrichten(*a, **k)
        finally:
            nbs.verschluesselte_reste = reste
    monkeypatch.setattr(nbs, "einrichten", _einrichten)
    yield
    nbs._dek = None


def _testclient_wie_ein_browser():
    """Browser nennen ihre Herkunft; TestClient tut es nicht. Tests der Prüfung selbst: test_herkunftspruefung.py."""
    from fastapi.testclient import TestClient
    echt = TestClient.__init__

    def init(self, *a, **kw):
        echt(self, *a, **kw)
        self.headers.setdefault("origin", str(self.base_url).rstrip("/"))
    TestClient.__init__ = init


_testclient_wie_ein_browser()


@pytest.fixture(autouse=True)
def _vorlagen_der_render_attrappe():
    """Ersetzt ein Test `signature_engine.render`, erfindet er auch die Vorlagen: Ohne Dateien dazu gälte jeder Banner als
    gelöscht (`render_zusatz`). Mit dem echten `render` bleibt die Prüfung scharf (test_oberflaeche_korrekturen)."""
    import signature_engine
    echt_render, echt_da = signature_engine.render, signature_engine.vorlage_da
    signature_engine.vorlage_da = lambda name: signature_engine.render is not echt_render or echt_da(name)
    yield
    signature_engine.vorlage_da = echt_da


@pytest.fixture(autouse=True)
def _abteilungen_ohne_graph():
    """Die Postfachliste holt Abteilungen aus Entra (dynamische_gruppen.abteilungen). In Tests gilt ein leerer,
    frischer Stand, damit kein Abruf startet; Tests der Abteilung setzen ihn selbst."""
    import dynamische_gruppen
    alt = dict(dynamische_gruppen._abteilung)
    dynamische_gruppen._abteilung.update(karte={}, bis=float("inf"), task=None, vollstaendig=True)
    yield
    dynamische_gruppen._abteilung.clear()
    dynamische_gruppen._abteilung.update(alt)


@pytest.fixture(params=[1, 2], ids=["gen1", "gen2"])
def manifest_gen(request, monkeypatch):
    """Generation der Outlook-Manifeste (addin_umstieg). Ein Test mit dieser Fixture prüft beide: die ausgelieferte und die
    andere. So ist die neue Fassung vor dem Umlegen geprüft, und danach bleibt die alte es für Postfächer, die noch warten."""
    import addin_umstieg
    monkeypatch.setattr(addin_umstieg, "MANIFEST_GENERATION", request.param)
    return request.param


@pytest.fixture
def gateway_signiert(monkeypatch):
    """Anlage, in der das Gateway die Signatur anfügt (wie jede vor Schema 15). Ab Werk kommt sie allein vom Add-in; Tests des
    Mailwegs, die eine Signatur vom Gateway erwarten, sagen das mit dieser Fixture."""
    import settings_store
    monkeypatch.setitem(settings_store.DEFAULTS, "BAUSTEIN_SIG_GATEWAY", True)
    monkeypatch.setitem(settings_store._data, "BAUSTEIN_SIG_GATEWAY", True)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """In GitHub Actions ist pwsh installiert. Ein Test, der sich mangels pwsh überspringt, prüft dort sonst still
    nichts (auf Rechnern ohne pwsh ist der Skip richtig): in der CI ist das ein Fehler."""
    ausgang = yield
    bericht = ausgang.get_result()
    if bericht.skipped and os.environ.get("GITHUB_ACTIONS") == "true":
        grund = str(bericht.longrepr[-1] if isinstance(bericht.longrepr, tuple) else bericht.longrepr)
        if "pwsh" in grund.lower():
            bericht.outcome = "failed"
            bericht.longrepr = f"In der CI übersprungen, obwohl pwsh dort vorhanden sein muss: {grund}"
