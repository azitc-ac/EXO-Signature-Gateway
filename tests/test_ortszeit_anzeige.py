"""Zeitpunkte, die ein Betreiber liest, stehen in der Anzeige-Zeitzone — nie roh in UTC."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import settings_store

APP = Path(__file__).resolve().parent.parent / "app"


def test_ortszeit_rechnet_in_die_anzeige_zone(monkeypatch):
    monkeypatch.setattr(settings_store, "anzeige_zone", lambda: __import__("zoneinfo").ZoneInfo("Europe/Berlin"))
    assert settings_store.ortszeit("2026-12-07T19:18:22Z") == "07.12.2026 20:18"
    assert settings_store.ortszeit("2026-07-01T23:30:00Z") == "02.07.2026 01:30"        # Tageswechsel + Sommerzeit
    assert settings_store.ortszeit(datetime.fromisoformat("2026-12-07T19:18:22+00:00"), sekunden=True) == "07.12.2026 20:18:22"
    assert settings_store.ortszeit("2026-12-07T19:18:22") == "07.12.2026 20:18"          # ohne Zone gilt UTC


def test_ortszeit_leer_und_unlesbar():
    assert settings_store.ortszeit("") == "" and settings_store.ortszeit(None) == ""
    assert settings_store.ortszeit("gestern") == ""


def test_kein_roher_utc_zeitstempel_in_texten_fuer_betreiber():
    """Muster: ISO-Text mit ersetztem „T“ oder ein angehängtes „UTC“ in einem Anzeigetext."""
    muster = re.compile(r"""replace\(['"]T['"], ['"] ['"]\)|['"]%d\.%m\.%Y %H:%M(:%S)? UTC['"]""")
    # ortszeit selbst; log_manager normiert nur die EINGABE eines Zeitfilters (keine Anzeige)
    ausnahmen = {"settings_store.py", "log_manager.py"}
    funde = []
    for datei in sorted(APP.rglob("*.py")):
        if datei.name in ausnahmen:
            continue
        for n, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if muster.search(zeile) and not zeile.lstrip().startswith("#"):
                funde.append(f"{datei.relative_to(APP)}:{n}: {zeile.strip()[:90]}")
    assert not funde, "Roher UTC-Zeitstempel für den Betreiber — settings_store.ortszeit() nutzen:\n  " + "\n  ".join(funde)


def test_kein_roher_utc_zeitstempel_in_vorlagen():
    """Gleiche Regel für Jinja-Vorlagen und Skripte: `[:16]|replace('T',' ')` oder ein
    angehängtes „UTC“ hinter einem Zeitpunkt. Stattdessen `{{ ts|ortszeit }}`."""
    # auch rohe ISO-Daten: `x[:10]` in Jinja, `.slice(0, 10)` / `.substring(0, 10)` in Skripten
    muster = re.compile(r"""replace\(['"]T['"],\s*['"] ['"]\)|\}\}\s*UTC\b|\[:10\]|\.(?:slice|substring|substr)\(\s*0\s*,\s*10\s*\)""")
    funde = []
    for datei in sorted((APP / "webui").rglob("*")):
        if datei.suffix not in {".html", ".js"}:
            continue
        for n, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if muster.search(zeile) and not zeile.lstrip().startswith("//"):
                funde.append(f"{datei.relative_to(APP)}:{n}: {zeile.strip()[:90]}")
    assert not funde, "Roher UTC-Zeitstempel in Vorlage — |ortszeit nutzen:\n  " + "\n  ".join(funde)


def test_bereitstellungssatz_nennt_ortszeit(monkeypatch):
    import addin_verteilung as av
    monkeypatch.setattr(settings_store, "anzeige_zone", lambda: __import__("zoneinfo").ZoneInfo("Europe/Berlin"))
    farbe, satz = av.bereitstellung_text({"zustand": av.BEREIT_VERTEILUNG, "seit": "2026-12-07T19:18:22Z"})
    assert "seit 07.12.2026 20:18" in satz and "UTC" not in satz


def test_ortsdatum_nur_datum_und_zeitpunkt(monkeypatch):
    monkeypatch.setattr(settings_store, "anzeige_zone", lambda: __import__("zoneinfo").ZoneInfo("Europe/Berlin"))
    assert settings_store.ortsdatum("2026-12-08") == "08.12.2026"                 # reines Datum bleibt
    assert settings_store.ortsdatum("2026-12-07T23:30:00Z") == "08.12.2026"       # Zeitpunkt zählt in der Anzeige-Zone
    assert settings_store.ortsdatum("") == "" and settings_store.ortsdatum("x") == ""


def test_fassung_seit_im_assistenten_ist_formatiert():
    q = (APP / "webui/templates/setup.html").read_text(encoding="utf-8")
    assert "seit {{ av.seit|ortsdatum }}" in q and "seit {{ addin_knopf.seit|ortsdatum }}" in q
    assert "seit {{ av.seit }}" not in q and "seit {{ teams_app.seit }}" not in q


def test_datum_in_skripten_kommt_aus_ortsdatum():
    """Das Gegenstück zum Filter |ortsdatum in base.html: reines Datum bleibt, Zeitpunkt wird deutsch."""
    import shutil
    import subprocess
    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    q = (APP / "webui/templates/base.html").read_text(encoding="utf-8")
    i = q.index("function ortsdatum(iso)")
    j = q.index("\n}\n", i) + 3
    k = q.index("function ortsformat(")
    js = ("const ZEITZONE = 'Europe/Berlin';\n" + q[k:q.index("\n      }\n", k) + 8] + "\n"
          + q[i:j] + "console.log(JSON.stringify([ortsdatum('2026-12-08'), ortsdatum(''), ortsdatum(null), ortsdatum('x'), ortsdatum('2026-12-08T12:00:00Z')]))")
    r = subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=20, check=True)
    import json
    assert json.loads(r.stdout) == ["08.12.2026", "", "", "", "08.12.2026"]


def test_keine_zeitangabe_in_der_browserzone():
    """toLocaleString/-DateString/-TimeString ohne timeZone zeigen die Zone des BROWSERS statt der
    eingestellten Anzeige-Zeitzone (Einstellungen → Betrieb). Stattdessen ortsformat()/ortszeit()/
    ortsdatum() aus base.html."""
    muster = re.compile(r"toLocale(?:Time|Date)?String\(")
    # Eigenständige Seiten ohne base.html (Empfänger-Portal, Notbetrieb-Webmail der Endnutzer) und
    # Zahlenformate (keine Zeitangaben); base.html definiert ortsformat selbst.
    ohne_base = {"portal.html", "notfall.html"}
    zahlen = ("maximumFractionDigits", "Number(", "Math.round(", "/ 1024 / 1024")
    funde = []
    for datei in sorted((APP / "webui").rglob("*")):
        if datei.suffix not in {".html", ".js"} or datei.name in ohne_base:
            continue
        zeilen = datei.read_text(encoding="utf-8").splitlines()
        for n, zeile in enumerate(zeilen, 1):
            if not muster.search(zeile) or zeile.lstrip().startswith(("//", "*")):
                continue
            kontext = " ".join(zeilen[max(0, n - 1):n + 3])
            if any(z in kontext for z in zahlen) or "timeZone" in kontext:
                continue
            if datei.name == "base.html" and "t.toLocale" in zeile and " o)" in zeile:
                continue                                                   # ortsformat selbst
            funde.append(f"{datei.relative_to(APP)}:{n}: {zeile.strip()[:90]}")
    assert not funde, "Zeitangabe in der Browserzone — ortsformat() nutzen:\n  " + "\n  ".join(funde)


def test_ortsformat_ist_definiert_und_zeitzone_kommt_aus_den_einstellungen():
    base = (APP / "webui/templates/base.html").read_text(encoding="utf-8")
    assert "const ZEITZONE = {{ zeitzone() | tojson }};" in base and "function ortsformat(" in base
    from webui import deps
    assert deps.templates.env.globals["zeitzone"]() == str(settings_store.anzeige_zone())


def _dkim_liste(monkeypatch, seit):
    import dkim_signatur as d
    monkeypatch.setattr(d, "_domaenen", lambda: {"example.com": "s1"})
    monkeypatch.setattr(d, "dns_eintrag", lambda dom: {"domain": dom, "selektor": "s1", "name": "n", "wert": "w"})
    monkeypatch.setattr(d, "wechsel_eintrag", lambda dom: {"selektor": "s2", "name": "n2", "wert": "w2"})
    monkeypatch.setattr(d, "_wechsel", lambda: {"example.com": {"seit": seit}})
    monkeypatch.setattr(d, "_alt", lambda: {})
    return d.liste()[0]["wechsel"]["seit"]


def test_dkim_seit_steht_in_der_anzeige_zeitzone(monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "_data", {**settings_store._data, "LOG_TIMEZONE": "Europe/Berlin"})
    assert _dkim_liste(monkeypatch, "2026-12-07T19:18:22+00:00") == "07.12.2026 20:18"
    monkeypatch.setattr(settings_store, "_data", {**settings_store._data, "LOG_TIMEZONE": "America/New_York"})
    assert _dkim_liste(monkeypatch, "2026-12-07T19:18:22+00:00") == "07.12.2026 14:18", "folgt der Einstellung"
    assert _dkim_liste(monkeypatch, "kein Zeitpunkt") == "", "unlesbar: leer, kein Absturz"


def test_dkim_zeit_hat_keinen_ausweichweg_auf_utc():
    """Es gibt EINE Funktion (settings_store.ortszeit) ohne Weiche: kein Import aus der Oberfläche,
    kein `except`, kein UTC-Text."""
    import ast
    quelle = (APP / "dkim_signatur.py").read_text(encoding="utf-8")
    baum = ast.parse(quelle)
    fn = next(n for n in ast.walk(baum) if isinstance(n, ast.FunctionDef) and n.name == "_anzeige_zeit")
    kurz = ast.get_source_segment(quelle, fn)
    assert "settings_store.ortszeit(" in kurz, kurz
    assert not [n for n in ast.walk(fn) if isinstance(n, (ast.Try, ast.Import, ast.ImportFrom))], \
        "keine Weiche: weder try/except noch ein Import in der Funktion"
    assert "UTC" not in kurz.split('"""')[2], "kein UTC-Rückfall im Code"
    assert "webui" not in quelle, "die Datei kennt die Oberfläche nicht"
