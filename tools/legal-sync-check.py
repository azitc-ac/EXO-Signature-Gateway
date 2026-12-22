#!/usr/bin/env python3
"""Stimmt der ausgelieferte Stand der Rechtstexte mit der maßgeblichen Quelle überein?

Quelle ist das Repository des Hubs (`legal/index.json` und die Texte daneben). Hier liegt eine Kopie als Rückfall für
Gateways ohne Anbindung; welche Datei zu welcher Fassung gehört, steht in `CURRENT_DOCUMENTS` (app/legal_consent.py).

    HUB_BAUM=<pfad> python3 tools/legal-sync-check.py          prüfen
    HUB_BAUM=<pfad> python3 tools/legal-sync-check.py --fix    Texte und Fassungen von dort übernehmen

Exit 0: gleich, oder kein HUB_BAUM gesetzt (dann mit Hinweis). Exit 1: Abweichung.
"""
import ast
import json
import re
import shutil
import sys
from pathlib import Path

import hub_baum

GATEWAY = Path(__file__).resolve().parent.parent
MODUL = GATEWAY / "app" / "legal_consent.py"


def registry() -> dict:
    """CURRENT_DOCUMENTS aus dem Quelltext lesen — ohne Import, der `config` und damit Umgebungsannahmen nachzöge."""
    for knoten in ast.parse(MODUL.read_text(encoding="utf-8")).body:
        ziele = getattr(knoten, "targets", []) or [getattr(knoten, "target", None)]
        if any(isinstance(z, ast.Name) and z.id == "CURRENT_DOCUMENTS" for z in ziele):
            return ast.literal_eval(knoten.value)
    raise SystemExit("!! CURRENT_DOCUMENTS in app/legal_consent.py nicht gefunden")


def abweichungen(docs: dict, gateway: Path, quelle: Path) -> list[tuple[str, str]]:
    """[(Kennung, Befund)] — leer, wenn der Rückfall der Quelle entspricht."""
    soll = json.loads((quelle / "legal" / "index.json").read_text(encoding="utf-8"))["documents"]
    aus = [(k, "gibt es in der Quelle nicht") for k in docs if k not in soll]
    aus += [(k, "fehlt im Gateway") for k in soll if k not in docs]
    for k in sorted(set(docs) & set(soll)):
        if docs[k]["version"] != soll[k]["version"]:
            aus.append((k, f"Fassung {docs[k]['version']}, in der Quelle {soll[k]['version']}"))
            continue
        hier, dort = gateway / "legal" / docs[k]["path_de"], quelle / "legal" / soll[k]["de"]["path"]
        if not hier.is_file() or hier.read_bytes() != dort.read_bytes():
            aus.append((k, f"Text weicht ab: {docs[k]['path_de']}"))
    return aus


def uebernehmen(docs: dict, gateway: Path, quelle: Path, modul: Path) -> list[str]:
    """Geänderte Texte kopieren, abgelöste entfernen, Fassung und Dateiname in CURRENT_DOCUMENTS nachziehen."""
    soll = json.loads((quelle / "legal" / "index.json").read_text(encoding="utf-8"))["documents"]
    quelltext, getan = modul.read_text(encoding="utf-8"), []
    for k, _ in abweichungen(docs, gateway, quelle):
        if k not in docs or k not in soll:
            continue                                      # neues oder entfallenes Dokument: braucht eine Entscheidung im Code
        alt, neu = docs[k], soll[k]
        if alt["path_de"] != neu["de"]["path"]:
            (gateway / "legal" / alt["path_de"]).unlink(missing_ok=True)
        shutil.copy2(quelle / "legal" / neu["de"]["path"], gateway / "legal" / neu["de"]["path"])
        block = re.search(rf'    "{re.escape(k)}": \{{.*?\n    \}},', quelltext, re.S).group(0)
        geaendert = block.replace(f'"version": "{alt["version"]}"', f'"version": "{neu["version"]}"').replace(
            f'"{alt["path_de"]}"', f'"{neu["de"]["path"]}"')
        quelltext = quelltext.replace(block, geaendert)
        getan.append(f"{k}: Fassung {neu['version']} übernommen")
    modul.write_text(quelltext, encoding="utf-8")
    return getan


def main(argv: list[str]) -> int:
    quelle = hub_baum.pfad()
    if not quelle:
        print(hub_baum.uebersprungen())
        return 0
    if "--fix" in argv:
        for zeile in uebernehmen(registry(), GATEWAY, quelle, MODUL):
            print("++", zeile)
    funde = abweichungen(registry(), GATEWAY, quelle)
    for k, befund in funde:
        print(f"!! {k}: {befund}")
    print(f"{len(registry())} Rechtstexte geprüft, {len(funde)} Abweichung(en).")
    return 1 if funde else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
