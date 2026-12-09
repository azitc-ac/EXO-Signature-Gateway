"""Zeitstempel in der Oberfläche in Ortszeit, nicht als rohes UTC.

Die Form `ts.replace('T', ' ') + ' UTC'` (oder ganz ohne Zonenangabe) lässt
nachts das Datum wie gestern wirken. Einzige Wege: JS `ortszeit()`
(base.html, Zeitzone des Browsers), Jinja `|ortszeit` (Anzeige-Zeitzone
LOG_TIMEZONE). Die Regel prüft die Code-Form in allen Vorlagen.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
VORLAGEN = WURZEL / "app/webui/templates"
BASE = (VORLAGEN / "base.html").read_text(encoding="utf-8")

# Rohe Zeitstempel-Zerlegung: 'T' durch Leerzeichen ersetzen oder auf 16 Zeichen kürzen.
_ROH = re.compile(r"""replace\(\s*['"]T['"]\s*,\s*['"] ['"]\s*\)|\.slice\(0,\s*16\)|\[:16\]""")
# Bewusste Ausnahmen mit Grund.
AUSNAHMEN = {
    "base.html": "Kommentar an ortszeit() nennt die verbotene Form",
}


def _treffer(verzeichnis: Path) -> list[str]:
    funde = []
    for p in sorted(verzeichnis.glob("*.html")):
        if p.name in AUSNAHMEN:
            continue
        for nr, zeile in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if _ROH.search(zeile):
                funde.append(f"{p.name}:{nr}: {zeile.strip()[:90]}")
    return funde


def test_keine_rohen_zeitstempel_in_vorlagen():
    assert _treffer(VORLAGEN) == []


def test_gegenprobe_regel_findet_rohe_form(tmp_path):
    (tmp_path / "x.html").write_text("<script>a = ts.replace('T', ' ') + ' UTC';</script>\n"
                                     "{{ l.ts[:16] }}\n")
    assert len(_treffer(tmp_path)) == 2


def _funktion(name):
    i = BASE.index(f"function {name}(")
    j = BASE.index("{", i)
    tiefe = 0
    for k in range(j, len(BASE)):
        tiefe += {"{": 1, "}": -1}.get(BASE[k], 0)
        if tiefe == 0:
            return BASE[i:k + 1]
    raise AssertionError(name)


def _ortsformat():
    return "const ZEITZONE = 'Europe/Berlin';\n" + _funktion("ortsformat")


def _js(*args):
    js = _ortsformat() + "\n" + _funktion("ortszeit") + f"\nconsole.log(JSON.stringify(ortszeit(...{json.dumps(args)})));"
    umg = dict(os.environ, TZ="Europe/Berlin")
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True,
                                     check=True, env=umg).stdout)


@pytest.mark.parametrize("iso", ["2026-12-02T23:53:00Z", "2026-12-02T23:53:00+00:00",
                                 "2026-12-02T23:53:00", "2026-12-02T23:53:00.123456+00:00"])
def test_js_ortszeit_rechnet_utc_in_ortszeit(iso):
    assert _js(iso) == "03.12.2026, 00:53"          # Berlin: UTC+1 im Winter


def test_js_ortszeit_sommerzeit_und_sekunden():
    assert _js("2026-07-01T22:15:09Z", True) == "02.07.2026, 00:15:09"   # UTC+2


def test_js_ortszeit_leer_und_unlesbar():
    assert _js("") == "" and _js("kaputt") == "kaputt"


def test_jinja_filter_in_anzeige_zeitzone(monkeypatch):
    import settings_store
    from webui import deps
    monkeypatch.setattr(settings_store, "get", lambda k, *a: "Europe/Berlin" if k == "LOG_TIMEZONE" else None)
    assert deps.ortszeit_kurz("2026-12-02T23:53:00Z") == "03.12. 00:53"
    assert deps.ortszeit_kurz("2026-12-02T23:53:00") == "03.12. 00:53"     # ohne Zone = UTC
    assert deps.ortszeit_kurz("") == "" and deps.ortszeit_kurz("kaputt") == ""
    tpl = deps.templates.env.from_string("{{ ts|ortszeit }}")
    assert tpl.render(ts="2026-12-02T23:53:00Z") == "03.12. 00:53"
