"""Was die Skripte auf dem Host aus tools/ aufrufen, ist ausgeliefert: Es läuft beim Betreiber, also braucht jede
Änderung daran eine Fassung und einen Changelog-Eintrag (tools/nicht_ausgeliefert.txt)."""
import importlib.util
import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("auslieferung", WURZEL / "tools" / "auslieferung.py")
auslieferung = importlib.util.module_from_spec(spec)
spec.loader.exec_module(auslieferung)

HOST = ("update-watcher.sh", "stand-auschecken.sh", "install-update-watcher.sh", "offline-einspielen.sh")


def test_vom_host_genutzte_werkzeuge_sind_ausgeliefert():
    genutzt = set()
    for name in HOST:
        genutzt |= set(re.findall(r"tools/[\w.-]+\.(?:sh|py|pem)", (WURZEL / name).read_text(encoding="utf-8")))
    assert "tools/daten_trennung.py" in genutzt and "tools/abbild_holen.sh" in genutzt
    fehlt = sorted(genutzt - set(auslieferung.ausgeliefert(sorted(genutzt))))
    assert fehlt == [], f"Vom Host genutzt, aber als nicht ausgeliefert eingeordnet: {fehlt}"
