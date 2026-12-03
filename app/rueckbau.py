"""Rückbau: Exchange-Objekte dieses Gateways zeigen — und auf Wunsch entfernen.

Aufruf im Container (liest settings.json nur, schreibt nichts):

    docker exec exo-signature-gateway python3 /app/rueckbau.py            # Vorschau
    docker exec exo-signature-gateway python3 /app/rueckbau.py \
        --ausfuehren --bestaetigung "<Gateway-Name>"                       # entfernen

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

_SKRIPT = Path(__file__).resolve().parent / "scripts" / "rueckbau.ps1"
_EINSTELLUNGEN = Path(config.DATA_DIR) / "settings.json"
_ZERTIFIKAT = Path(config.DATA_DIR) / "auth.pfx"


def parameter(einstellungen: dict) -> list[str]:
    """Die Skriptparameter aus den Einstellungen — dieselben Schlüssel, aus denen
    die Einrichtung die Namen bildet (GATEWAY_NAME, EXO_RULE_SIG, EXO_RULE_SMIME)."""
    def wert(k: str) -> str:
        v = einstellungen.get(k)
        return v.strip() if isinstance(v, str) else ""

    gw = wert("GATEWAY_NAME") or "EXO Signature Gateway"
    postfaecher = sorted({(e.get("primary") or "").strip().lower()
                          for e in (einstellungen.get("MAILBOX_CONFIG") or {}).values()
                          if isinstance(e, dict) and (e.get("primary") or "").strip()})
    return ["-GatewayName", gw, "-AppId", wert("CLIENT_ID"),
            "-Organization", wert("TENANT_DOMAIN"),
            "-RuleSig", wert("EXO_RULE_SIG"), "-RuleSmime", wert("EXO_RULE_SMIME"),
            "-Mailboxes", ",".join(postfaecher), "-CertPath", str(_ZERTIFIKAT)]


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
    ap.add_argument("--einstellungen", default=str(_EINSTELLUNGEN))
    a = ap.parse_args(argv)
    einstellungen = json.loads(Path(a.einstellungen).read_text(encoding="utf-8"))
    luecken = fehlt(einstellungen)
    if luecken:
        print("Keine Exchange-Anbindung — es fehlt: " + ", ".join(luecken)
              + ". Ohne Anbindung kann die Vorschau in Exchange nicht nachsehen.")
        return 2
    befehl = ["pwsh", "-NoLogo", "-NonInteractive", "-File", str(_SKRIPT),
              *parameter(einstellungen)]
    if a.ausfuehren:
        befehl += ["-Ausfuehren", "-Bestaetigung", a.bestaetigung]
    return subprocess.run(befehl).returncode


if __name__ == "__main__":
    sys.exit(main())
