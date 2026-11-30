#!/usr/bin/env python3
"""Welche bedingten Pflichtkarten braucht das nächste Stable-Release?

Anlass (30.11.2026): Eine Zeile in deploy/azure/cloud-init.yaml war seit
v1.12.155 ein YAML-Dict; jede neue Azure-VM blieb leer, zweieinhalb Wochen
lang. Die CI führte die Befehle nur als Bash aus und sah die Struktur nicht.
Seitdem gilt: Hat sich der Azure-Installationsweg seit dem letzten
Stable-Tag geändert, läuft vor dem Tag die Karte S5 „Azure-cloud-init real“
(docs/release-test.md). Ob das so ist, entscheidet dieses Skript, kein Mensch.

Aufruf:
    python3 tools/release_karten.py            # Pflichtkarten für HEAD
    python3 tools/release_karten.py --seit v1.14.0

Durchgesetzt von tests/test_release_karten.py: Steht in VERSION ein
Stable-Release (1.Y.0), muss die Tabelle „## Release 1.Y.0“ in
docs/release-test.md jede hier verlangte Karte mit „grün“ führen — sonst ist
die CI des Release-Commits rot, und getaggt wird nur auf grüner CI.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Was eine frische Azure-VM beim ersten Start ausführt: die cloud-init selbst
# (eingebettet in Vorlage und Marketplace-Paket), der Erzeuger der Vorlage, das
# PowerShell-Skript, und die Skripte, die die cloud-init im Repository aufruft.
AZURE_WEG = (
    "deploy/azure/",
    "tools/azure-vorlage.py",
    "azure-vm-setup.ps1",
    "stand-auschecken.sh",
    "install-update-watcher.sh",
)

KARTEN = {
    "S5": ("Azure-cloud-init real", AZURE_WEG),
}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True,
                          check=True).stdout


def letzter_stable_tag(vor: str | None = None) -> str | None:
    """Jüngstes Tag der Form v1.Y.0. Mit `vor`: das jüngste, das kleiner ist."""
    tags = [t for t in _git("tag", "-l", "v*").split() if re.fullmatch(r"v\d+\.\d+\.0", t)]
    tags.sort(key=lambda t: tuple(int(x) for x in t[1:].split(".")))
    if vor:
        grenze = tuple(int(x) for x in vor.lstrip("v").split("."))
        tags = [t for t in tags if tuple(int(x) for x in t[1:].split(".")) < grenze]
    return tags[-1] if tags else None


def geaenderte_dateien(seit: str, bis: str = "HEAD") -> list[str]:
    return [z for z in _git("diff", "--name-only", f"{seit}..{bis}").splitlines() if z]


def pflichtkarten(dateien: list[str]) -> dict[str, list[str]]:
    """Karte → auslösende Dateien."""
    aus = {}
    for karte, (_name, muster) in KARTEN.items():
        treffer = [d for d in dateien if any(d == m or (m.endswith("/") and d.startswith(m))
                                              for m in muster)]
        if treffer:
            aus[karte] = treffer
    return aus


def main(argv: list[str]) -> int:
    seit = argv[argv.index("--seit") + 1] if "--seit" in argv else letzter_stable_tag()
    if not seit:
        print("Kein Stable-Tag gefunden.")
        return 1
    karten = pflichtkarten(geaenderte_dateien(seit))
    if not karten:
        print(f"Seit {seit}: keine bedingte Pflichtkarte.")
        return 0
    for k, dateien in karten.items():
        print(f"Seit {seit}: Pflichtkarte {k} „{KARTEN[k][0]}“ — ausgelöst durch "
              + ", ".join(dateien))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
