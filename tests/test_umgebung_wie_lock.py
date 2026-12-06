"""Die Tests laufen gegen genau die Paketfassungen, die ausgeliefert werden (app/requirements.lock).

Sonst prüft ein lokaler Lauf eine andere Bibliothek als die, die beim Betreiber läuft — etwa ein
anderes Verhalten von starlette beim Einhängen von Routern. In der CI wird aus der Lock-Datei
installiert, dort ist der Test trivial grün; aussagekräftig ist er in einer lokalen Umgebung.
Abgleichen:
    .venv/bin/pip install -r app/requirements.lock
"""
from __future__ import annotations

import re
from importlib import metadata
from pathlib import Path

LOCK = Path(__file__).resolve().parent.parent / "app" / "requirements.lock"

_ZEILE = re.compile(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?==([^\s;\\]+)[ \t]*(;[^\n\\]*)?", re.M)


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def gefordert(text: str) -> dict[str, tuple[str, bool]]:
    """Name → (Fassung, nur auf manchen Plattformen gebraucht)."""
    return {_norm(n): (v, bool(marke)) for n, v, marke in _ZEILE.findall(text)}


def abweichungen(soll: dict[str, tuple[str, bool]], version=metadata.version) -> dict[str, str]:
    aus = {}
    for name, (fassung, mit_marke) in soll.items():
        try:
            ist = version(name)
        except metadata.PackageNotFoundError:
            if not mit_marke:               # ohne Plattformmarke wird es überall gebraucht
                aus[name] = f"fehlt (Lock {fassung})"
            continue
        if ist != fassung:
            aus[name] = f"{ist} statt {fassung}"
    return aus


def test_installierte_fassungen_wie_lock():
    soll = gefordert(LOCK.read_text(encoding="utf-8"))
    assert len(soll) >= 20, "Lock-Datei ohne Einträge? Muster prüfen"
    assert all(re.fullmatch(r"[0-9][0-9A-Za-z.+!-]*", v) for v, _ in soll.values()), \
        "Fassung mit Resten der Plattformmarke gelesen — Muster prüfen"
    aus = abweichungen(soll)
    assert not aus, "Umgebung weicht von der Lock-Datei ab (" + \
        ".venv/bin/pip install -r app/requirements.lock): " + str(aus)


def test_gegenprobe():
    soll = gefordert('starlette==1.4.0\ncolorama==0.4.6; sys_platform == "win32"\n'
                     'uvicorn[standard]==0.40.0 \\\n    --hash=sha256:ab\n')
    assert soll == {"starlette": ("1.4.0", False), "colorama": ("0.4.6", True),
                    "uvicorn": ("0.40.0", False)}

    def version(name):
        if name in ("colorama", "uvicorn"):
            raise metadata.PackageNotFoundError(name)
        return "1.10.0"
    aus = abweichungen(soll, version)
    assert aus == {"starlette": "1.10.0 statt 1.4.0", "uvicorn": "fehlt (Lock 0.40.0)"}, aus
