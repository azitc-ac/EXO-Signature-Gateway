#!/usr/bin/env python3
"""Register Gateway → EXO SMTP Relay: jede Datei mit Zustellbezug ist eingeordnet.

Die Spiegelung (`driftcheck.check_relay_mirrored`) vergleicht nur die Dateien,
die das Relay in MIRRORED führt. Ein NEUES Gateway-Modul sah dabei niemand — so
kam der Direktversand nie im Relay an. Dieser Check verlangt deshalb, dass jede
Gateway-Datei mit SMTP-, Relay-, TLS- oder Zustellbezug im Relay eingeordnet ist:

    gespiegelt      steht in MIRRORED (Relay tools/driftcheck.py)
    portiert        eigene Relay-Fassung unter `ziel`, Änderungen von Hand nachziehen
    bewusst_nicht   gehört nicht ins Relay (mit Grund)
    offen           eingeordnet, Port/Entscheidung steht aus (mit Grund, `bis`
                    als ISO-Datum und `wer`) — nach `bis` ist der Check rot,
                    damit „offen“ kein Dauerzustand wird

Das Register liegt im Relay (`tools/gateway_register.py`, reine Daten) und wird
mit `ast.literal_eval` gelesen, nie ausgeführt. Was „Bezug“ hat, bestimmt das
Gateway (MERKMALE unten), weil es die Seite ist, die neue Module schreibt.

Scharf erst, wenn das Register existiert — siehe RELAY_REGISTER_PFLICHT.
"""
from __future__ import annotations

import ast
import datetime as _dt
import re
from pathlib import Path

GATEWAY = Path(__file__).resolve().parent.parent

# ── Scharfschaltung ──────────────────────────────────────────────────────────
# False, solange das Register im Relay noch nicht existiert: dann nur Hinweis.
# Liegt es vor und steht hier noch False, ist das ein FEHLER — so wird das
# Umschalten erzwungen statt verabredet. Mit True ist ein fehlendes Register
# ein Fehler: Löschen oder Umbenennen macht den Check nicht still.
RELAY_REGISTER_PFLICHT = False

REGISTER_DATEI = Path("tools") / "gateway_register.py"
STATUS = ("portiert", "bewusst_nicht", "offen")
GRUND_MIN = 10

# ── Merkmal „Bezug“ (prüfbar, nicht nach Gefühl) ─────────────────────────────
# K1: Import einer Transport-Bibliothek (auch innerhalb von Funktionen).
K1_BIBLIOTHEKEN = frozenset({"smtplib", "aiosmtpd", "ssl", "dkim", "dns", "spf"})
# K2: Dateiname.
K2_NAME = re.compile(r"^(smtp_|relay_|tls_|direktversand|dkim|domain_routing|loop_|mta)")
# K3: Einstellungsschlüssel als String-Konstante.
K3_SCHLUESSEL = re.compile(
    r"^(SMTP|RELAY|TLS|DIREKT|DKIM|MX|MTA)_[A-Z0-9_]+$|^[A-Z0-9_]+_ROUTES$"
    r"|^EXO_SMARTHOST$|^REINJECT_MODE$")
# K4: jeder Dienst in docker-compose.yml → Schlüssel "compose:<dienst>".
COMPOSE_PRAEFIX = "compose:"

MERKMALE = {
    "K1": "importiert " + ", ".join(sorted(K1_BIBLIOTHEKEN)),
    "K2": "Dateiname " + K2_NAME.pattern,
    "K3": "Einstellungsschlüssel " + K3_SCHLUESSEL.pattern,
    "K4": "Dienst in docker-compose.yml",
}


def merkmale_der_datei(pfad: Path) -> list[str]:
    """Welche der Merkmale K1–K3 eine Python-Datei erfüllt."""
    try:
        baum = ast.parse(pfad.read_text(encoding="utf-8"), str(pfad))
    except (SyntaxError, UnicodeDecodeError):
        return ["unlesbar"]                 # lieber einordnen lassen als übersehen
    k1 = k3 = False
    for n in ast.walk(baum):
        if isinstance(n, ast.Import):
            k1 |= any(a.name.split(".")[0] in K1_BIBLIOTHEKEN for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            k1 |= n.module.split(".")[0] in K1_BIBLIOTHEKEN
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            k3 |= bool(K3_SCHLUESSEL.match(n.value))
    treffer = []
    if k1:
        treffer.append("K1")
    if K2_NAME.match(pfad.stem):
        treffer.append("K2")
    if k3:
        treffer.append("K3")
    return treffer


def compose_dienste(compose: Path) -> list[str]:
    """Dienstnamen aus docker-compose.yml, ohne YAML-Bibliothek: Schlüssel mit
    zwei Leerzeichen Einzug unter `services:`."""
    if not compose.is_file():
        return []
    dienste, drin = [], False
    for zeile in compose.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\S", zeile):
            drin = zeile.rstrip() == "services:"
            continue
        m = re.match(r"^  ([A-Za-z0-9][\w.-]*):\s*(#.*)?$", zeile)
        if drin and m:
            dienste.append(m.group(1))
    return dienste


def mit_bezug(gateway: Path = GATEWAY) -> dict[str, list[str]]:
    """Alle Gateway-Pfade mit Bezug → erfüllte Merkmale."""
    out: dict[str, list[str]] = {}
    for p in sorted((gateway / "app").rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        m = merkmale_der_datei(p)
        if m:
            out[p.relative_to(gateway).as_posix()] = m
    for d in compose_dienste(gateway / "docker-compose.yml"):
        out[COMPOSE_PRAEFIX + d] = ["K4"]
    return out


def register_lesen(relay: Path) -> dict:
    """REGISTER aus dem Relay als reine Daten. Wirft ValueError, wenn die Datei
    etwas anderes als ein Literal zuweist (sie wird nie ausgeführt)."""
    quelle = (relay / REGISTER_DATEI).read_text(encoding="utf-8")
    for knoten in ast.parse(quelle).body:
        ziele = []
        if isinstance(knoten, ast.Assign):
            ziele, wert = knoten.targets, knoten.value
        elif isinstance(knoten, ast.AnnAssign) and knoten.value is not None:
            ziele, wert = [knoten.target], knoten.value
        if any(isinstance(z, ast.Name) and z.id == "REGISTER" for z in ziele):
            daten = ast.literal_eval(wert)
            if not isinstance(daten, dict):
                raise ValueError("REGISTER ist kein dict")
            return daten
    raise ValueError("keine Zuweisung REGISTER = {...}")


def pruefen(rep, relay: Path | None, mirrored: list[str] | None,
            gateway: Path = GATEWAY, pflicht: bool | None = None,
            heute: _dt.date | None = None) -> None:
    """Register-Check. `rep` hat fail()/note() (driftcheck.Report).
    `mirrored`: Pfade aus der Relay-MIRRORED-Liste (None = nicht lesbar)."""
    pflicht = RELAY_REGISTER_PFLICHT if pflicht is None else pflicht
    heute = heute or _dt.date.today()
    bezug = mit_bezug(gateway)
    if relay is None or not relay.is_dir():
        if pflicht:
            rep.fail("Relay-Register: Relay-Baum fehlt — der Check ist scharf "
                     "(RELAY_REGISTER_PFLICHT) und kann nicht prüfen")
        else:
            rep.note("Relay-Register uebersprungen — Relay-Baum nicht vorhanden")
        return
    gespiegelt = set(mirrored or [])
    if not (relay / REGISTER_DATEI).is_file():
        ohne = [p for p in bezug if p not in gespiegelt]
        if pflicht:
            rep.fail(f"Relay-Register fehlt ({REGISTER_DATEI}) — der Check ist scharf; "
                     f"{len(ohne)} Datei(en) mit Bezug ohne Einordnung")
        else:
            rep.note(f"Relay-Register fehlt im Relay ({REGISTER_DATEI}) — Check NOCH NICHT "
                     f"scharf; {len(bezug)} Datei(en) mit Bezug, davon {len(ohne)} "
                     f"nicht in MIRRORED; 0 offen (kein Register)")
        return
    if not pflicht:
        rep.fail(f"Relay-Register liegt vor ({REGISTER_DATEI}) — in tools/relay_register.py "
                 f"RELAY_REGISTER_PFLICHT = True setzen")
    try:
        register = register_lesen(relay)
    except (SyntaxError, ValueError) as exc:
        rep.fail(f"Relay-Register nicht als reine Daten lesbar: {exc}")
        return

    zaehler = {s: 0 for s in STATUS}
    for pfad, eintrag in register.items():
        if pfad in gespiegelt:
            rep.fail(f"Relay-Register: {pfad} steht auch in MIRRORED — eine Quelle je Tatsache")
            continue
        if pfad.startswith(COMPOSE_PRAEFIX):
            vorhanden = pfad in bezug
        else:
            vorhanden = (gateway / pfad).is_file()
        if not vorhanden:
            rep.fail(f"Relay-Register: veralteter Eintrag {pfad} — im Gateway nicht vorhanden "
                     f"(umbenannt/entfernt?)")
        if not isinstance(eintrag, dict):
            rep.fail(f"Relay-Register: {pfad} — Eintrag ist kein dict")
            continue
        status = eintrag.get("status")
        if status not in STATUS:
            rep.fail(f"Relay-Register: {pfad} — Status {status!r} unbekannt "
                     f"(erlaubt: {', '.join(STATUS)}; gespiegelt gehört in MIRRORED)")
            continue
        zaehler[status] += 1
        if len(str(eintrag.get("grund") or "").strip()) < GRUND_MIN:
            rep.fail(f"Relay-Register: {pfad} — Grund fehlt oder ist kürzer als {GRUND_MIN} Zeichen")
        if status == "portiert":
            ziel = str(eintrag.get("ziel") or "").strip()
            if not ziel:
                rep.fail(f"Relay-Register: {pfad} — portiert ohne ziel")
            elif not (relay / ziel).is_file():
                rep.fail(f"Relay-Register: {pfad} — Ziel {ziel} fehlt im Relay")
        elif status == "offen":
            if not str(eintrag.get("wer") or "").strip():
                rep.fail(f"Relay-Register: {pfad} — offen ohne wer")
            try:
                bis = _dt.date.fromisoformat(str(eintrag.get("bis") or ""))
            except ValueError:
                rep.fail(f"Relay-Register: {pfad} — offen ohne gültiges bis (JJJJ-MM-TT)")
            else:
                if bis < heute:
                    rep.fail(f"Relay-Register: {pfad} — offen seit {bis.isoformat()} "
                             f"überfällig ({eintrag.get('wer')}): portieren, "
                             f"bewusst_nicht mit Grund, oder bis begründet verlängern")

    for pfad, merkmale in bezug.items():
        if pfad not in register and pfad not in gespiegelt:
            rep.fail(f"Relay-Register: {pfad} nicht eingeordnet (Merkmal "
                     f"{', '.join(merkmale)}) — im Relay {REGISTER_DATEI} eintragen: "
                     f"portiert / bewusst_nicht / offen, oder in MIRRORED")
    rep.note(f"Relay-Register: {len(bezug)} Datei(en) mit Bezug; "
             f"{sum(1 for p in bezug if p in gespiegelt)} gespiegelt, "
             + ", ".join(f"{zaehler[s]} {s}" for s in STATUS))


if __name__ == "__main__":
    for pfad, m in mit_bezug().items():
        print(f"{pfad:45} {','.join(m)}")
