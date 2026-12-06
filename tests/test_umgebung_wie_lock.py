"""Die Tests laufen gegen genau die Paketfassungen, die ausgeliefert werden (app/requirements.lock).

Sonst prüft ein lokaler Lauf eine andere Bibliothek als die, die beim Betreiber läuft — etwa ein
anderes Verhalten von starlette beim Einhängen von Routern. In der CI wird aus der Lock-Datei
installiert, dort ist der Test trivial grün; aussagekräftig ist er in einer lokalen Umgebung.
Abgleichen:
    .venv/bin/pip install -r app/requirements.lock
"""
from __future__ import annotations

import os
import platform
import re
import sys
from importlib import metadata
from pathlib import Path

LOCK = Path(__file__).resolve().parent.parent / "app" / "requirements.lock"

# Name, optionale Extras ([crypto]), Fassung, optionale Plattformmarke.
_ZEILE = re.compile(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?==([^\s;\\=][^\s;\\]*)[ \t]*(?:;([^\n\\]*))?$")
# Unterstützt: genau ein Vergleich `name ==|!= "wert"`. Alles andere lässt den Test rot
# werden, statt still zu raten, ob das Paket hier gebraucht wird.
_MARKE = re.compile(r'^\s*(sys_platform|os_name|platform_system)\s*(==|!=)\s*"([^"]*)"\s*$')


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _umgebung() -> dict[str, str]:
    return {"sys_platform": sys.platform, "os_name": os.name, "platform_system": platform.system()}


def marke_greift(marke: str, umgebung: dict[str, str]) -> bool:
    if not marke.strip():
        return True
    m = _MARKE.match(marke)
    if not m:
        raise ValueError(f"Plattformmarke nicht unterstützt: {marke.strip()!r}")
    name, op, wert = m.groups()
    return (umgebung[name] == wert) == (op == "==")


def anforderungszeilen(text: str) -> list[str]:
    """Jede Zeile, die eine Anforderung beginnt: nicht eingerückt (Hash-Fortsetzung),
    kein Kommentar, keine Option (-r, --index-url), Fortsetzungs-Backslash entfernt."""
    return [z.rstrip().rstrip("\\").rstrip() for z in text.splitlines()
            if z.strip() and not z[0].isspace() and not z.startswith(("#", "-"))]


def gefordert(text: str) -> tuple[dict[str, tuple[str, str]], list[str]]:
    """→ (Name → (Fassung, Plattformmarke oder "")), nicht lesbare Zeilen)."""
    soll, ungelesen = {}, []
    for z in anforderungszeilen(text):
        m = _ZEILE.match(z)
        if not m:
            ungelesen.append(z)
            continue
        soll[_norm(m.group(1))] = (m.group(2), (m.group(3) or "").strip())
    return soll, ungelesen


def abweichungen(soll: dict[str, tuple[str, str]], umgebung: dict[str, str],
                 version=metadata.version) -> dict[str, str]:
    aus = {}
    for name, (fassung, marke) in soll.items():
        if not marke_greift(marke, umgebung):
            continue                        # hier nicht gebraucht
        try:
            ist = version(name)
        except metadata.PackageNotFoundError:
            aus[name] = f"fehlt (Lock {fassung})"
            continue
        if ist != fassung:
            aus[name] = f"{ist} statt {fassung}"
    return aus


def test_installierte_fassungen_wie_lock():
    soll, ungelesen = gefordert(LOCK.read_text(encoding="utf-8"))
    assert len(soll) >= 20, "Lock-Datei ohne Einträge? Muster prüfen"
    assert not ungelesen, f"Zeilen der Lock-Datei nicht gelesen — Muster erweitern: {ungelesen}"
    assert all(re.fullmatch(r"[0-9][0-9A-Za-z.+!-]*", v) for v, _ in soll.values()), \
        "Fassung mit Resten der Plattformmarke gelesen — Muster prüfen"
    aus = abweichungen(soll, _umgebung())
    assert not aus, "Umgebung weicht von der Lock-Datei ab (" + \
        ".venv/bin/pip install -r app/requirements.lock): " + str(aus)


def test_gegenprobe_lesen():
    soll, ungelesen = gefordert(
        '# Kommentar\n--index-url https://pypi.org/simple\n'
        'starlette==1.4.0 \\\n    --hash=sha256:ab\n'
        'PyJWT[crypto]==2.15.0\n'
        'colorama==0.4.6; sys_platform == "win32" \\\n'
        'neu == 1.0\nanders===2.0\nquelle @ https://example.com/q.whl\n')
    assert soll == {"starlette": ("1.4.0", ""), "pyjwt": ("2.15.0", ""),
                    "colorama": ("0.4.6", 'sys_platform == "win32"')}
    assert ungelesen == ["neu == 1.0", "anders===2.0", "quelle @ https://example.com/q.whl"]


def test_gegenprobe_fehlen_und_marken():
    soll = {"starlette": ("1.4.0", ""), "colorama": ("0.4.6", 'sys_platform == "win32"'),
            "uvicorn": ("0.40.0", "")}

    def version(name):
        if name in ("colorama", "uvicorn"):
            raise metadata.PackageNotFoundError(name)
        return "1.10.0"
    linux, windows = {"sys_platform": "linux"}, {"sys_platform": "win32"}
    assert abweichungen(soll, linux, version) == \
        {"starlette": "1.10.0 statt 1.4.0", "uvicorn": "fehlt (Lock 0.40.0)"}
    assert abweichungen(soll, windows, version)["colorama"] == "fehlt (Lock 0.4.6)"
    for unbekannt in ('python_version < "3.12"', 'sys_platform == "win32" and os_name == "nt"'):
        try:
            abweichungen({"x": ("1.0", unbekannt)}, linux, version)
        except ValueError:
            continue
        raise AssertionError(f"unbekannte Marke nicht abgelehnt: {unbekannt}")
