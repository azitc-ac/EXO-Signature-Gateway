#!/usr/bin/env python3
"""Erzeugt die Sperrliste vertraulicher Begriffe für die CI — ohne Klartext.

WOFÜR
-----
Begriffe, die nicht im öffentlichen Repository stehen dürfen, prüft
tests/test_keine_kundendaten.py in der CI gegen diese Liste, zusätzlich zur
lokalen Prüfung beim Commit.

WARUM MIT SCHLÜSSEL
-------------------
Eine Liste einfacher SHA-256-Werte genügt nicht: Die Begriffe sind kurze
Namen, Domänen, IP-Adressen und ID-Anfänge. Wer einen
Verdacht hat („ist X Kunde?“), rechnet den Hash nach und hat die Bestätigung —
die Liste würde genau das veröffentlichen, was sie schützt. Deshalb ein
geschlüsselter Hash (BLAKE2b mit 32-Byte-Schlüssel, wirkt wie HMAC): Ohne den
Schlüssel lässt sich nichts nachrechnen. Der Schlüssel liegt lokal neben der
Liste und in der CI als Secret VERTRAULICH_SCHLUESSEL.
Dazu kommt eine zufällige Zahl an Füllwerten (FUELLER_MIN bis FUELLER_MAX),
damit die Länge der Liste nichts über die Zahl der Begriffe verrät. Die Liste
der geprüften Wortzahlen ist immer 1 bis MAX_WORTE, damit sie nichts über die
Länge der Begriffe verrät.

NORMALFORM
----------
Kleinbuchstaben, zerlegt in Wörter aus [0-9a-zäöüß]; ein Begriff ist die Folge
seiner Wörter, mit einem Leerzeichen verbunden. „Firma.at“ und „firma at“ sind
also gleich. Der Text im Repository wird genauso zerlegt und in Folgen gleicher
Wortzahl verglichen. Teilwörter („Firmengruppe“ enthält „Firma“) findet die CI
anders als der Hook NICHT — der Hook bleibt die erste Linie.

AUFRUF
------
    python3 tools/vertraulich_sperrliste.py            # Liste neu schreiben
    python3 tools/vertraulich_sperrliste.py --secret   # Schlüssel als CI-Secret setzen (gh)

Nach jedem neuen Begriff in vertraulich.txt: Liste neu schreiben und committen.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
LISTE = Path(os.environ.get("EXO_VERTRAULICH") or Path.home() / ".config/exo-gateway/vertraulich.txt")
SCHLUESSEL = LISTE.with_name("vertraulich.schluessel")
WOERTER = Path(os.environ.get("EXO_VERTRAULICH_WOERTER") or LISTE.with_name("vertraulich_woerter.txt"))
AUSGABE = WURZEL / "tests" / "vertraulich_sperrliste.json"
FUELLER_MIN, FUELLER_MAX = 24, 48           # zufällige Zahl an Füllwerten je Lauf
MAX_WORTE = 8                               # längster zulässiger Begriff (Wörter)

_WORT = re.compile(r"[0-9a-zäöüß]+")


def woerter(text: str) -> list[str]:
    return _WORT.findall(text.lower())


def schluessel_hex(text: str) -> bytes:
    k = bytes.fromhex(text.strip())
    if len(k) != 32:
        raise ValueError("Schlüssel muss 32 Byte (64 Hex-Zeichen) lang sein")
    return k


def kennung(schluessel: bytes, folge: str) -> str:
    return hashlib.blake2b(folge.encode(), key=schluessel, digest_size=16).hexdigest()


def begriffe(pfad: Path) -> list[str]:
    out = []
    for z in pfad.read_text(encoding="utf-8").splitlines():
        z = z.strip()
        if not z or z.startswith("#"):
            continue
        w = woerter(z)
        if w:
            out.append(" ".join(w))
    return out


def _schluessel_laden_oder_anlegen() -> bytes:
    if not SCHLUESSEL.exists():
        tmp = SCHLUESSEL.with_suffix(".tmp")
        tmp.write_text(secrets.token_hex(32) + "\n")
        tmp.chmod(0o600)
        tmp.replace(SCHLUESSEL)
        print(f"Neuer Schlüssel angelegt: {SCHLUESSEL} (600). In die CI: --secret")
    return schluessel_hex(SCHLUESSEL.read_text())


def schreiben() -> int:
    if not LISTE.is_file():
        print(f"Keine Liste: {LISTE}", file=sys.stderr)
        return 1
    k = _schluessel_laden_oder_anlegen()
    bs = begriffe(LISTE)
    # Die Datei mit den Begriffen, die der Hook nur als ganzes Wort prüft, gehört in dieselbe Liste: Die CI
    # vergleicht ohnehin ganze Wörter.
    if WOERTER.is_file():
        bs += begriffe(WOERTER)
    echte = {kennung(k, b) for b in bs}
    lang = [b for b in bs if len(b.split()) > MAX_WORTE]
    if lang:
        print(f"{len(lang)} Begriff(e) mit mehr als {MAX_WORTE} Wörtern — kürzen", file=sys.stderr)
        return 1
    anzahl = FUELLER_MIN + secrets.randbelow(FUELLER_MAX - FUELLER_MIN + 1)
    fueller = {secrets.token_hex(16) for _ in range(anzahl)}
    daten = {
        "verfahren": "blake2b-128 mit Schlüssel (CI-Secret VERTRAULICH_SCHLUESSEL), "
                     "erzeugt von tools/vertraulich_sperrliste.py",
        "wortzahlen": list(range(1, MAX_WORTE + 1)),
        "kennungen": sorted(echte | fueller),
    }
    tmp = AUSGABE.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, indent=1) + "\n", encoding="utf-8")
    tmp.replace(AUSGABE)
    print(f"Geschrieben: {AUSGABE.relative_to(WURZEL)} ({len(daten['kennungen'])} Kennungen)")
    return 0


def secret_setzen() -> int:
    k = _schluessel_laden_oder_anlegen()
    # Über stdin, damit der Schlüssel weder in der Prozessliste noch im Log steht.
    r = subprocess.run(["gh", "secret", "set", "VERTRAULICH_SCHLUESSEL"], input=k.hex(),
                       text=True, cwd=WURZEL)
    return r.returncode


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--secret", action="store_true", help="Schlüssel als CI-Secret setzen (gh)")
    a = ap.parse_args()
    sys.exit(secret_setzen() if a.secret else schreiben())
