"""Zurück auf die vorige Fassung tauscht nur das Programm, die Daten bleiben. Dann muss die alte Fassung die Daten der neuen
öffnen, schreiben und ändern können, und die neue danach alles wiederfinden: 1 → 2 → zurück 1 → ändern → 2.

Fassung 1 ist das jüngste Stabil-Release (dorthin führt „Zurück“ von einer Beta), Fassung 2 dieser Stand. Beide laufen als
eigene Prozesse gegen denselben Datenordner: Einstellungen, Änderungsprotokoll und Mailprotokoll samt neuer Spalten.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tarfile
import io
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent

SCHRITT = r'''
import json, sys
import settings_store, mail_audit
n, aendern = sys.argv[1], json.loads(sys.argv[2])
settings_store.init()
settings_store.purge_obsolete()                        # wie beim Start (main.py)
if aendern:
    settings_store.update(aendern)
mail_audit.init_db()
mail_audit.log_event(sender="max@firma.at", recipients=["erika@firma.at"], subject="Schritt " + n, message_id="<" + n + "@firma.at>",
                     action="signed", size_bytes=100, processing_ms=5)
zeilen = mail_audit.query_events(limit=50)
roh = json.loads((settings_store.SETTINGS_FILE).read_text())
with mail_audit._conn() as c:
    spalten = [r["name"] for r in c.execute("PRAGMA table_info(mail_log)")]
print(json.dumps({"betreffe": sorted(z["subject"] for z in zeilen), "name": settings_store.get("GATEWAY_NAME"), "spalten": spalten,
                  "roh": {k: roh.get(k) for k in ("GATEWAY_NAME", "NACHWEIS_RETENTION_DAYS", "LOG_LEVEL")}}))
'''


def _stabil() -> str:
    tags = subprocess.run(["git", "tag", "-l", "v*"], cwd=WURZEL, capture_output=True, text=True, check=True).stdout.split()
    def zahl(t):
        return tuple(int(x) for x in re.findall(r"\d+", t)[:3])
    stabil = sorted((t for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)), key=zahl)
    assert stabil, "kein Stabil-Release als Tag: Das Repository muss mit Tags geholt sein (fetch-depth 0)"
    return stabil[-1]


@pytest.fixture(scope="module")
def fassung1(tmp_path_factory):
    ziel = tmp_path_factory.mktemp("fassung1")
    archiv = subprocess.run(["git", "archive", _stabil(), "app"], cwd=WURZEL, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archiv)) as tf:
        tf.extractall(ziel, filter="data")
    return ziel / "app"


def _lauf(app: Path, daten: Path, n: str, aendern: dict | None = None) -> dict:
    umgebung = {**os.environ, "DATA_DIR": str(daten), "PYTHONPATH": str(app), "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, "-c", SCHRITT, n, json.dumps(aendern or {})], cwd=app, env=umgebung,
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, f"Schritt {n} in {app.parent.name}: {p.stderr[-3000:]}"
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_eins_zwei_zurueck_aendern_zwei(fassung1, tmp_path):
    zwei = WURZEL / "app"
    daten = tmp_path / "data"
    daten.mkdir()
    a = _lauf(fassung1, daten, "1", {"GATEWAY_NAME": "Eins"})
    assert a["betreffe"] == ["Schritt 1"] and a["name"] == "Eins"
    assert "kennung" not in a["spalten"], "Fassung 1 muss wirklich die alte sein (ohne die Spalte der neueren)"
    b = _lauf(zwei, daten, "2", {"NACHWEIS_RETENTION_DAYS": 45})
    assert "kennung" in b["spalten"]
    assert b["betreffe"] == ["Schritt 1", "Schritt 2"] and b["name"] == "Eins" and b["roh"]["NACHWEIS_RETENTION_DAYS"] == 45
    c = _lauf(fassung1, daten, "3", {"GATEWAY_NAME": "Drei"})           # zurück auf 1 und dort ändern
    assert c["betreffe"] == ["Schritt 1", "Schritt 2", "Schritt 3"] and c["name"] == "Drei"
    assert c["roh"]["NACHWEIS_RETENTION_DAYS"] == 45, "Fassung 1 lässt den Schlüssel der neueren liegen, auch beim Speichern"
    d = _lauf(zwei, daten, "4")
    assert d["betreffe"] == ["Schritt 1", "Schritt 2", "Schritt 3", "Schritt 4"], d
    assert d["name"] == "Drei", "die Änderung unter Fassung 1 gilt in Fassung 2 weiter"
    assert d["roh"]["NACHWEIS_RETENTION_DAYS"] == 45


def _schluessel(app: Path, daten: Path) -> dict:
    code = ("import json, settings_store as s; print(json.dumps({'gelesen': sorted(set(s.DEFAULTS) | set(s.INTERNAL_KEYS)), "
            "'veraltet': sorted(s.OBSOLETE_KEYS)}))")
    p = subprocess.run([sys.executable, "-c", code], cwd=app, capture_output=True, text=True, timeout=120,
                       env={**os.environ, "DATA_DIR": str(daten), "PYTHONPATH": str(app), "PYTHONDONTWRITEBYTECODE": "1"})
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_geloescht_wird_nur_was_fassung_1_nicht_mehr_liest(fassung1, tmp_path):
    """Der Start räumt OBSOLETE_KEYS aus settings.json. Steht dort ein Schlüssel, den Fassung 1 noch liest, fehlt er ihr nach
    dem Zurück: Sie liefe mit der Vorgabe statt mit der Wahl des Admins, bei Zugangsdaten ohne sie."""
    alt, neu = _schluessel(fassung1, tmp_path), _schluessel(WURZEL / "app", tmp_path)
    assert not set(neu["veraltet"]) & set(alt["gelesen"]), sorted(set(neu["veraltet"]) & set(alt["gelesen"]))
    assert not set(alt["veraltet"]) & set(neu["gelesen"]), (
        "Fassung 1 löschte beim Zurück, was diese Fassung liest: " + ", ".join(sorted(set(alt["veraltet"]) & set(neu["gelesen"]))))


# Tabellen werden nur ergänzt. Verworfen werden darf nur, was ohnehin aus der Aufbewahrung fällt, mit Grund.
VERWERFEN_ERLAUBT = {"sig_thread.py": "Monatstabellen jenseits der Aufbewahrung, die keine Fassung mehr liest"}


def test_datenbanken_nur_ergaenzen():
    """Umbenannte oder gelöschte Spalten und Tabellen fände die vorige Fassung nach dem Zurück nicht mehr."""
    verstoss = []
    for datei in sorted((WURZEL / "app").rglob("*.py")):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            code = zeile.split("#")[0]
            if not re.search(r"""["'f].*\b(RENAME\s+COLUMN|DROP\s+COLUMN|RENAME\s+TO|DROP\s+TABLE)\b""", code, re.I):
                continue
            if re.search(r"DROP\s+TABLE", code, re.I) and datei.name in VERWERFEN_ERLAUBT:
                continue
            verstoss.append(f"{datei.relative_to(WURZEL)}:{nr}: {zeile.strip()}")
    assert not verstoss, "\n".join(verstoss)
