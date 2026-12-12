"""Jeder Konfigurationsschlüssel, den ein Handler über EXO_<NAME>.<schluessel> liest, steht im
ausgelieferten Skript. Fehlt er, bleibt die Funktion dahinter still, ohne dass ein Test mit eigener
Konfiguration es bemerkt."""
import json
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).parents[1] / "app" / "webui" / "static"
BASE = "https://sig.firma.example"
# Schlüssel, die nur unter einer Bedingung gesetzt werden und im Handler abgesichert gelesen werden.
OPTIONAL = {"EXO_SENDEN": {"test"}, "EXO_VERFASSEN": {"grenze_ms"}, "EXO_PROBE": set()}


def _geliefert(skript: str, name: str) -> dict:
    i = skript.index(f"var {name} = ") + len(f"var {name} = ")
    return json.JSONDecoder().raw_decode(skript[i:])[0]


def _senden():
    from webui.routen import addin_senden as s
    return "EXO_SENDEN", s.laufzeit_quelltext(BASE), "senden_ereignis.js"


def _verfassen():
    from webui.routen import addin_verfassen as v
    return "EXO_VERFASSEN", v._json.dumps(v._konfiguration(BASE)), "verfassen_ereignis.js"


def _probe():
    from webui.routen import addin_probe as p
    return "EXO_PROBE", p.laufzeit_quelltext(BASE), "probe_senden.js"


@pytest.mark.parametrize("quelle", [_senden, _verfassen, _probe])
def test_gelesene_schluessel_stehen_in_der_ausgelieferten_konfiguration(quelle):
    name, geliefert, datei = quelle()
    konf = json.loads(geliefert) if name == "EXO_VERFASSEN" else _geliefert(geliefert, name)
    gelesen = set(re.findall(rf"{name}\.([A-Za-z_]+)", (STATIC / datei).read_text("utf-8")))
    assert gelesen, f"{datei} liest keine Schlüssel — Muster veraltet?"
    fehlen = gelesen - set(konf) - OPTIONAL[name]
    assert not fehlen, f"{datei} liest {sorted(fehlen)}, die ausgelieferte Konfiguration setzt sie nicht"


def test_senden_konfiguration_enthaelt_die_zertifikatsadresse():
    from webui.routen import addin_senden as s
    assert _geliefert(s.laufzeit_quelltext(BASE), "EXO_SENDEN")["zertifikate"] == BASE + "/api/addin/verfassen/zertifikate"
