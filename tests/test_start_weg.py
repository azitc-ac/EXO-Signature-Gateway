"""Der Startweg main() läuft einmal ganz durch, bis zum Start der Dienste. Die Dienste selbst (SMTP, Web, ACME, Hilfsfäden)
sind ersetzt; geprüft wird, was davor geschieht: Einrichtung, Migrationen, abgelegte Dateien. Ein Fehler, der nur beim
Start auftritt (etwa ein lokaler Import, der einen Modulnamen in main() verdeckt), wird hier rot."""
import threading

import pytest

import config


def test_main_laeuft_bis_zum_start_der_dienste(tmp_path, monkeypatch):
    import main
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    gestartet = []

    class Faden:
        def __init__(self, *a, target=None, name=None, **k):
            self.name = name or getattr(target, "__name__", "?")

        def start(self):
            gestartet.append(self.name)
    monkeypatch.setattr(threading, "Thread", Faden)
    monkeypatch.setattr(main.threading, "Thread", Faden)

    async def kein_smtp():
        gestartet.append("smtp")
    monkeypatch.setattr(main, "_run_smtp", kein_smtp)

    class Ende(Exception):
        pass

    def ende(code):
        raise Ende(code)
    monkeypatch.setattr(main.os, "_exit", ende)
    monkeypatch.setattr(main.logging, "shutdown", lambda: None)
    with pytest.raises(Ende):
        main.main()
    assert "smtp" in gestartet and "_run_webui" in gestartet, gestartet
    assert (tmp_path / "geheimnis_namen.json").exists()
