#!/usr/bin/env python3
"""Nach einer Textänderung in app/usermail.py: die abgelöste Vorgabe ablegen.

    .venv/bin/python tools/usermail_vorgabe_ablegen.py

Vergleicht die Vorgaben mit denen in HEAD. Jede geänderte kommt mit Ablösedatum nach app/usermail_fruehere.json, und
tests/daten/usermail_vorgaben.json bekommt den neuen Abdruck. Ohne diesen Schritt erkennt das Gateway eine unveränderte
alte Vorgabe auf einer Anlage nicht und lässt sie stehen (usermail.alte_vorgaben_entfernen); der Test
tests/test_usermail_vorgaben.py ist dann rot.
"""
import datetime
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
FRUEHERE = WURZEL / "app" / "usermail_fruehere.json"
STAND = WURZEL / "tests" / "daten" / "usermail_vorgaben.json"


def inhalt(modul, schluessel: str) -> dict:
    s = modul.standard_meta(schluessel)
    return {k: s[k] for k in ("betreff", "blocks", "global") if k in s}


def ablegen(alt, neu, fruehere: dict, stand: dict, fassung: str, heute: str) -> list[str]:
    """Ändert `fruehere` und `stand`; liefert die Schlüssel mit neuer Vorgabe."""
    geaendert = []
    for k in neu.VORLAGEN:
        abdruck = neu.vorgabe_abdruck(k)
        if k in alt.VORLAGEN and inhalt(alt, k) != inhalt(neu, k):
            fruehere.setdefault(k, []).append({"ab": "", "abgeloest_mit": fassung, "abgeloest_am": heute, **inhalt(alt, k)})
            geaendert.append(k)
        if (stand.get(k) or [""])[-1] != abdruck:
            stand.setdefault(k, []).append(abdruck)
    return geaendert


def main() -> int:
    sys.path.insert(0, str(WURZEL / "app"))
    import usermail
    with tempfile.TemporaryDirectory() as tmp:
        datei = Path(tmp) / "usermail_head.py"
        datei.write_bytes(subprocess.check_output(["git", "show", "HEAD:app/usermail.py"], cwd=WURZEL))
        spec = importlib.util.spec_from_file_location("usermail_head", datei)
        alt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(alt)
    fruehere = json.loads(FRUEHERE.read_text(encoding="utf-8"))
    stand = json.loads(STAND.read_text(encoding="utf-8")) if STAND.exists() else {}
    fassung = re.search(r"^## v(\S+)", (WURZEL / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
    geaendert = ablegen(alt, usermail, fruehere, stand, fassung, datetime.date.today().isoformat())
    FRUEHERE.write_text(json.dumps(fruehere, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    STAND.write_text(json.dumps(stand, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("Abgelegt: " + (", ".join(geaendert) or "nichts, keine Vorgabe geändert"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
