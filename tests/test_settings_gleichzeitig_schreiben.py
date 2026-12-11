"""settings.json wird von mehreren Schreibern gleichzeitig gesichert, ohne Ausnahme und ohne
halbe Datei: eindeutige Temp-Datei je Vorgang (nicht settings.tmp), Rechte 600, keine Reste.

`_lock` schützt nur innerhalb eines Prozesses. Web-Prozess, Hauptprozess und ein Aufruf per
`docker exec` (oder ein Prüflauf in Threads) schreiben dieselbe Datei; mit festem Namen fand der
zweite Schreiber die Temp-Datei nicht mehr, weil der erste sie gerade umbenannt hatte
(FileNotFoundError)."""
import json
import stat
import threading

import pytest


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", dict(settings_store.DEFAULTS))
    return settings_store, tmp_path


def _gleichzeitig(anzahl, ziel, runden=15):
    """Alle Threads starten gemeinsam; gesammelt werden die Ausnahmen."""
    start = threading.Barrier(anzahl)
    fehler = []

    def lauf():
        start.wait()
        for _ in range(runden):
            try:
                ziel()
            except BaseException as exc:                # noqa: BLE001
                fehler.append(repr(exc))
    threads = [threading.Thread(target=lauf) for _ in range(anzahl)]
    [t.start() for t in threads]
    [t.join(timeout=60) for t in threads]
    return fehler


def test_gleichzeitiges_speichern_ohne_sperre_wirft_nicht_und_laesst_eine_ganze_datei(ablage):
    """`_save` OHNE `_lock` aufgerufen: das ist die Lage mit mehreren Prozessen."""
    store, ordner = ablage
    fehler = _gleichzeitig(8, store._save)
    assert not fehler, fehler[:3]
    inhalt = json.loads((ordner / "settings.json").read_text(encoding="utf-8"))
    assert inhalt["LOG_RETENTION_DAYS"] == store.DEFAULTS["LOG_RETENTION_DAYS"]
    assert stat.S_IMODE((ordner / "settings.json").stat().st_mode) == 0o600
    assert not list(ordner.glob("*.tmp")), "Temp-Dateien bleiben nicht liegen"


def test_sicherungskopie_hat_rechte_600_und_die_datei_fehlt_nie(ablage):
    store, ordner = ablage
    store._save()
    store._save()
    assert stat.S_IMODE((ordner / "settings.bak").stat().st_mode) == 0o600
    fehlte = []
    stop = threading.Event()

    def leser():
        while not stop.is_set():
            if not (ordner / "settings.json").exists():
                fehlte.append(1)
    t = threading.Thread(target=leser)
    t.start()
    try:
        for _ in range(200):
            store._save()
    finally:
        stop.set()
        t.join()
    assert not fehlte, "settings.json darf beim Sichern keinen Augenblick fehlen"


def test_fehler_beim_schreiben_hinterlaesst_keine_temp_datei(ablage, monkeypatch):
    store, ordner = ablage
    monkeypatch.setattr(store.json, "dumps", lambda *a, **k: (_ for _ in ()).throw(ValueError("kaputt")))
    with pytest.raises(ValueError):
        store._save()
    assert not list(ordner.glob("*.tmp"))
    assert not (ordner / "settings.json").exists(), "keine halbe Datei"


def test_init_und_get_aus_vielen_threads(ablage):
    """Lesen aus mehreren Threads (Prüflauf): kein Fehler, alle sehen dieselben Werte."""
    store, ordner = ablage
    store._data.clear()
    store.SETTINGS_FILE.write_text(json.dumps({"LOG_RETENTION_DAYS": 11}), encoding="utf-8")
    werte = []
    fehler = _gleichzeitig(8, lambda: werte.append(store.get("LOG_RETENTION_DAYS")), runden=5)
    assert not fehler, fehler[:3]
    assert set(werte) == {11}
