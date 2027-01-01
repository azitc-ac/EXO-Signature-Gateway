"""Rückbau: Exchange-Objekte dieses Gateways zeigen — und auf Wunsch entfernen.

Aufruf im Container (liest settings.json nur, schreibt nichts):

    docker exec exo-signature-gateway python3 /app/rueckbau.py            # Vorschau
    docker exec exo-signature-gateway python3 /app/rueckbau.py \
        --ausfuehren --bestaetigung "<Gateway-Name>"                       # entfernen
        [--auch-regel "<Regelname>"]     # aktive Regel unter anderem Namen, die hierher leitet, mitentfernen

Leitet eine aktive Regel unter anderem Namen zu diesem Gateway (etwa nach einer Umbenennung) oder ist der
Dienstprinzipal nicht lesbar, entfernt das Skript nichts (Rückgabe 3) und nennt den Grund.

Die Arbeit macht `scripts/rueckbau.ps1`: Namen exakt aus GATEWAY_NAME, Vermerk
„##Managed by <Name>…“, Anker über FromMemberOf bzw. die App-ID, feste
Reihenfolge (Regeln vor Gruppen). Bewusst ohne settings_store: ein Subprozess
darf ihn nicht initialisieren (settings_store.update() vor init() schriebe
die Vorgaben zurück).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import config
import ps_text

_SKRIPT = Path(__file__).resolve().parent / "scripts" / "rueckbau.ps1"
_EINSTELLUNGEN = Path(config.DATA_DIR) / "settings.json"
_ZERTIFIKAT = Path(config.DATA_DIR) / "auth.pfx"


def parameter(einstellungen: dict, postfaecher_datei: str) -> list[str]:
    """Die Skriptparameter aus den Einstellungen — dieselben Schlüssel, aus denen
    die Einrichtung die Namen bildet (GATEWAY_NAME, EXO_RULE_SIG, EXO_RULE_SMIME)."""
    def wert(k: str) -> str:
        v = einstellungen.get(k)
        return v.strip() if isinstance(v, str) else ""

    gw = wert("GATEWAY_NAME") or "EXO Signature Gateway"
    return ["-GatewayName", gw, "-AppId", wert("CLIENT_ID"),
            "-Organization", wert("TENANT_DOMAIN"),
            "-RuleSig", wert("EXO_RULE_SIG"), "-RuleSmime", wert("EXO_RULE_SMIME"),
            "-MailboxesFile", postfaecher_datei, "-CertPath", str(_ZERTIFIKAT),
            "-Hostname", wert("PUBLIC_HOSTNAME")]


def postfaecher(einstellungen: dict) -> list[str]:
    """Hauptadressen aller konfigurierten Postfächer (sortiert, ohne Doppelte)."""
    return sorted({(e.get("primary") or "").strip().lower()
                   for e in (einstellungen.get("MAILBOX_CONFIG") or {}).values()
                   if isinstance(e, dict) and (e.get("primary") or "").strip()})


def fehlt(einstellungen: dict, zertifikat: Path = _ZERTIFIKAT) -> list[str]:
    """Was für die Anmeldung an Exchange fehlt — ohne Anbindung gibt es nichts
    zu finden, und ein Anmeldeversuch endete nur in einer PowerShell-Fehlermeldung."""
    luecken = [k for k in ("CLIENT_ID", "TENANT_DOMAIN")
               if not (isinstance(einstellungen.get(k), str) and einstellungen[k].strip())]
    if not zertifikat.exists():
        luecken.append(str(zertifikat))
    return luecken


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ausfuehren", action="store_true", help="wirklich entfernen")
    ap.add_argument("--bestaetigung", default="", help="genau der Gateway-Name")
    ap.add_argument("--auch-regel", action="append", default=[], metavar="NAME",
                    help="aktive Regel unter anderem Namen, die zu diesem Gateway leitet, ausdrücklich mitentfernen")
    ap.add_argument("--einstellungen", default=str(_EINSTELLUNGEN))
    a = ap.parse_args(argv)
    einstellungen = json.loads(Path(a.einstellungen).read_text(encoding="utf-8"))
    luecken = fehlt(einstellungen)
    if luecken:
        print("Keine Exchange-Anbindung — es fehlt: " + ", ".join(luecken)
              + ". Ohne Anbindung kann die Vorschau in Exchange nicht nachsehen.")
        return 2
    # Postfachliste per Datei: ein Argument ist unter Linux auf 128 KiB begrenzt (ps_text.listendatei).
    with ps_text.listendatei(postfaecher(einstellungen)) as liste, \
            ps_text.listendatei([n.strip() for n in a.auch_regel if n.strip()]) as auch:
        befehl = ["pwsh", "-NoLogo", "-NonInteractive", "-File", str(_SKRIPT),
                  *parameter(einstellungen, liste), "-AuchRegelnFile", auch]
        if a.ausfuehren:
            befehl += ["-Ausfuehren", "-Bestaetigung", a.bestaetigung]
        return subprocess.run(befehl).returncode


if __name__ == "__main__":
    sys.exit(main())
