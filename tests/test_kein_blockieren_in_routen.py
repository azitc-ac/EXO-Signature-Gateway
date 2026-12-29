"""Kein blockierender Aufruf in einem async-Handler der Oberfläche.

Die Oberfläche läuft in EINER Event-Loop (eigener Thread, main._run_webui).
Ein `subprocess.run`, `smtplib.SMTP`, synchrones `httpx`/`requests` oder
`time.sleep` direkt in einem `async def` hält diese Loop an — für die Dauer
des Aufrufs antwortet die GESAMTE Oberfläche nicht, auch kein Abfragetakt einer
anderen Seite (bei PowerShell-Aufrufen bis zu 180 s).

Richtig: `await asyncio.to_thread(f, …)` — dort ist `f` ein Argument, kein
Aufruf, und fällt hier nicht auf.

Geprüft wird transitiv: Auch eine synchrone Hilfsfunktion aus `app/`, die
(über beliebig viele Stufen) einen verbotenen Aufruf enthält, darf im Handler
nicht direkt gerufen werden. Die Auflösung ist bewusst einfach (Modulname +
Funktionsname, Importe im Modul und im Handler); was sie nicht auflösen kann,
meldet sie nicht — der Test ist ein Netz, kein Beweis.
"""
from __future__ import annotations

import ast
from pathlib import Path

APP = Path(__file__).parent.parent / "app"
ROUTEN = sorted((APP / "webui/routen").glob("*.py")) + [APP / "webui/app.py"]
# Ein `await` auf eine async-Funktion aus app/ läuft in derselben Loop weiter: Netzaufrufe sind deshalb in allen Modulen
# verboten. Nicht der SMTP-Listener: Seine Arbeiter haben eigene Loops und nehmen je Verbindung eine Mail an.
OHNE_NETZPRUEFUNG = {"handler.py"}

VERBOTEN = {
    "subprocess": {"run", "check_output", "check_call", "call", "Popen"},
    "time": {"sleep"},
    "smtplib": {"SMTP", "SMTP_SSL"},
    "httpx": {"Client", "get", "post", "put", "delete", "patch", "request", "stream"},
    "requests": {"get", "post", "put", "delete", "patch", "request", "Session"},
    "urllib.request": {"urlopen"},
    # Fragt schon beim Anlegen im Netz nach der Anmeldeadresse; ohne Microsoft dauert das viele Sekunden.
    "msal": {"ConfidentialClientApplication", "PublicClientApplication"},
    "socket": {"create_connection", "getaddrinfo", "gethostbyname"},
    "dns.resolver": {"resolve"},
    # Methoden, unter einem Modulnamen weitergereicht: Die Auflösung sieht nicht hinein, sie fragen GitHub.
    "updater": {"check_update", "list_release_tags", "ziele", "request_update"},
}

# Begründete Ausnahmen, genau je Funktion (nie je Modul, nie pauschal). Eine Ausnahme gilt nur,
# solange test_ausnahmen_sind_begruendet_und_begrenzt ihre Grenzen bestätigt.
AUSNAHMEN = {
    "secure_io._ersetzen": "wartet nur unter Windows und nur nach PermissionError (Virenscanner/"
                           "Suchindex hält die Zieldatei), höchstens sum(ERSETZEN_PAUSEN_S) ≈ 1,5 s; "
                           "unter Linux und im Normalfall gibt es keinen Aufruf von time.sleep",
}


def _modulname(pfad: Path) -> str:
    rel = pfad.relative_to(APP).with_suffix("")
    return ".".join(rel.parts)


def _aufrufe(knoten):
    """Aufrufe im Rumpf, ohne verschachtelte Funktionen/Lambdas."""
    stapel = list(ast.iter_child_nodes(knoten))
    while stapel:
        n = stapel.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(n, ast.Call):
            yield n
        stapel.extend(ast.iter_child_nodes(n))


def _importe(knoten) -> dict[str, str]:
    """Lokaler Name → voller Name („modul“ oder „modul.funktion“)."""
    namen: dict[str, str] = {}
    for n in ast.walk(knoten):
        if isinstance(n, ast.Import):
            for a in n.names:
                namen[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            for a in n.names:
                namen[a.asname or a.name] = f"{n.module}.{a.name}"
    return namen


def _ziel(call: ast.Call, importe: dict[str, str], modul: str) -> str | None:
    f = call.func
    if isinstance(f, ast.Name):
        return importe.get(f.id, f"{modul}.{f.id}")
    if isinstance(f, ast.Attribute):
        teile = []
        while isinstance(f, ast.Attribute):
            teile.append(f.attr)
            f = f.value
        if isinstance(f, ast.Name):
            basis = importe.get(f.id)
            if basis:
                return ".".join([basis] + list(reversed(teile)))
    return None


def _verboten(ziel: str) -> bool:
    modul, _, name = ziel.rpartition(".")
    return name in VERBOTEN.get(modul, ())


def _blockierende_funktionen(ausnahmen: dict | None = None) -> set[str]:
    """Synchrone Funktionen in app/, die (transitiv) blockieren."""
    ausnahmen = AUSNAHMEN if ausnahmen is None else ausnahmen
    rumpf: dict[str, list[str]] = {}
    for pfad in APP.rglob("*.py"):
        try:
            baum = ast.parse(pfad.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        modul = _modulname(pfad)
        mod_importe = _importe(baum)
        for n in baum.body:
            if isinstance(n, ast.FunctionDef):
                imp = {**mod_importe, **_importe(n)}
                rumpf[f"{modul}.{n.name}"] = [z for c in _aufrufe(n)
                                             if (z := _ziel(c, imp, modul))]
    for name in ausnahmen:
        rumpf.pop(name, None)
    blockiert = {name for name, ziele in rumpf.items() if any(_verboten(z) for z in ziele)}
    while True:
        neu = {name for name, ziele in rumpf.items()
               if name not in blockiert and any(z in blockiert for z in ziele)}
        if not neu:
            return blockiert
        blockiert |= neu


def treffer(dateien=None) -> list[str]:
    blockiert = _blockierende_funktionen()
    aus = []
    for pfad in dateien or ROUTEN:
        baum = ast.parse(pfad.read_text(encoding="utf-8"))
        modul = _modulname(pfad)
        mod_importe = _importe(baum)
        for fn in ast.walk(baum):
            if not isinstance(fn, ast.AsyncFunctionDef):
                continue
            imp = {**mod_importe, **_importe(fn)}
            for c in _aufrufe(fn):
                z = _ziel(c, imp, modul)
                if z and (_verboten(z) or z in blockiert):
                    aus.append(f"{pfad.relative_to(APP)}:{c.lineno} {fn.name} → {z}")
    return sorted(aus)


def test_kein_blockierender_aufruf_in_async_handlern():
    gefunden = treffer()
    assert not gefunden, ("Blockiert die Event-Loop der Oberfläche — über "
                          "asyncio.to_thread aufrufen:\n  " + "\n  ".join(gefunden))


def test_kein_netzaufruf_in_async_funktionen_aller_module(monkeypatch):
    """Etwa das Token für Key Vault: async-Funktion, darin ein synchroner Abruf. Ohne Microsoft stand die Oberfläche."""
    import sys
    monkeypatch.setattr(sys.modules[__name__], "VERBOTEN", {k: v for k, v in VERBOTEN.items() if k not in ("time", "subprocess")})
    gefunden = treffer([p for p in sorted(APP.rglob("*.py")) if p.relative_to(APP).as_posix() not in OHNE_NETZPRUEFUNG])
    assert not gefunden, "Netzaufruf in der Loop — über asyncio.to_thread aufrufen:\n  " + "\n  ".join(gefunden)


def test_netz_faengt_direkt_und_ueber_hilfsfunktion(tmp_path, monkeypatch):
    """Gegenprobe: Das Netz erkennt beide Formen (sonst prüft es nichts)."""
    (tmp_path / "webui/routen").mkdir(parents=True)
    (tmp_path / "helfer.py").write_text(
        "import smtplib\n"
        "def senden():\n    smtplib.SMTP('x')\n"
        "def weiter():\n    senden()\n", encoding="utf-8")
    (tmp_path / "webui/app.py").write_text("", encoding="utf-8")
    (tmp_path / "webui/routen/r.py").write_text(
        "import asyncio, subprocess\nimport helfer\n"
        "async def direkt():\n    subprocess.run(['x'])\n"
        "async def indirekt():\n    helfer.weiter()\n"
        "async def richtig():\n    await asyncio.to_thread(helfer.weiter)\n", encoding="utf-8")
    import sys
    modul = sys.modules[__name__]
    monkeypatch.setattr(modul, "APP", tmp_path)
    monkeypatch.setattr(modul, "ROUTEN", [tmp_path / "webui/routen/r.py"])
    gefunden = treffer()
    assert any("direkt → subprocess.run" in t for t in gefunden), gefunden
    assert any("indirekt → helfer.weiter" in t for t in gefunden), gefunden
    assert not any(" richtig " in t for t in gefunden), gefunden


def test_ausnahmen_sind_begruendet_und_begrenzt():
    """Die Ausnahme gilt nur für das, was sie begründet: Der Schlaf steht ausschließlich in der
    Wiederholung nach PermissionError unter Windows, und die Summe der Pausen bleibt klein."""
    import secure_io
    assert set(AUSNAHMEN) == {"secure_io._ersetzen"}, "jede weitere Ausnahme braucht eigene Prüfung"
    assert sum(secure_io.ERSETZEN_PAUSEN_S) <= 2.0
    baum = ast.parse((APP / "secure_io.py").read_text(encoding="utf-8"))
    fn = next(n for n in baum.body if isinstance(n, ast.FunctionDef) and n.name == "_ersetzen")
    schlaefe = [c for c in ast.walk(fn) if isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "sleep"]
    assert len(schlaefe) == 1
    # Der Schlaf steht in der Schleife vor dem Versuch und läuft nur bei einer Pause > 0, die es nur
    # nach einem gescheiterten Versuch gibt; beim Fehler außerhalb von Windows wird sofort geworfen.
    quelle = ast.unparse(fn)
    assert "not _WINDOWS" in quelle and "raise" in quelle


def test_die_ausnahme_wirkt_und_ohne_sie_waeren_die_routen_rot():
    """Gegenprobe: Ohne Ausnahme zählt _ersetzen (und damit jeder Schreiber) als blockierend."""
    mit = _blockierende_funktionen()
    ohne = _blockierende_funktionen(ausnahmen={})
    assert "secure_io._ersetzen" in ohne and "secure_io._ersetzen" not in mit
    assert "secure_io.write_secret_bytes" in ohne and "secure_io.write_secret_bytes" not in mit


def _token_direkt(quelle: str) -> list[str]:
    """`_acquire_token()` fragt über MSAL synchron bei Microsoft an. Der Aufruf steckt in einer Bibliothek, die
    Prüfung oben sieht ihn nicht. In async-Funktionen gilt `await _acquire_token_async()`."""
    return [f"{f.name}:{n.lineno}" for f in ast.walk(ast.parse(quelle)) if isinstance(f, ast.AsyncFunctionDef)
            for n in _aufrufe(f) if isinstance(n.func, ast.Attribute) and n.func.attr == "_acquire_token"]


def test_kein_synchroner_tokenabruf_in_async_funktionen():
    funde = {str(p.relative_to(APP)): t for p in sorted(APP.rglob("*.py")) if (t := _token_direkt(p.read_text("utf-8")))}
    assert funde == {}
    assert _token_direkt("async def f():\n    t = graph_client._acquire_token()\n") == ["f:2"]
    assert _token_direkt("async def f():\n    t = await asyncio.to_thread(lambda: g._acquire_token())\n") == []
