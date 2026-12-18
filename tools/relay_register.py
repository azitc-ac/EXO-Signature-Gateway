#!/usr/bin/env python3
"""Register Gateway → EXO SMTP Relay: jede Datei mit Zustellbezug ist eingeordnet.

Die Spiegelung (`driftcheck.check_relay_mirrored`) vergleicht nur die Dateien,
die das Relay in MIRRORED führt. Ein NEUES Gateway-Modul sieht sie nicht — es
käme so nie im Relay an. Dieser Check verlangt deshalb, dass jede
Gateway-Datei mit SMTP-, Relay-, TLS- oder Zustellbezug im Relay eingeordnet ist:

    gespiegelt      steht in MIRRORED (Relay tools/driftcheck.py)
    portiert        eigene Relay-Fassung unter `ziel`, Änderungen von Hand nachziehen
    bewusst_nicht   gehört nicht ins Relay (mit Grund)
    offen           eingeordnet, Portierung steht aus (mit Grund und Frist
                    `bis` als ISO-Datum) — nach `bis` ist der Check rot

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
# Liegt es vor und steht hier noch False, ist das ein FEHLER. Mit True ist ein fehlendes Register
# ein Fehler: Löschen oder Umbenennen macht den Check nicht still.
RELAY_REGISTER_PFLICHT = True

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
# K5: Anmeldung an der Einlieferung — `auth_data` der SMTP-Sitzung (Attribut oder
# Zeichenkette für getattr) und alles mit SUBMISSION_ (Einstellung, Konstante,
# config-Attribut). Ein Modul, das nur darüber an die Zustellung angebunden ist,
# traf K1–K4 nicht (Sende-Identitäten).
K5_NAME = re.compile(r"^SUBMISSION_[A-Z0-9_]+$")
K5_AUTH = "auth_data"
K6_NAME = re.compile(r"^(smtp_|relay_)")
# K6: Import eines Gateway-Moduls der SMTP-Annahme/-Zustellung (`import smtp_relay`).
# Sende-Identitäten hängen so an der Zustellung, ohne selbst eine Transport-
# Bibliothek, eine Einstellung oder auth_data zu berühren.

MERKMALE = {
    "K1": "importiert " + ", ".join(sorted(K1_BIBLIOTHEKEN)),
    "K2": "Dateiname " + K2_NAME.pattern,
    "K3": "Einstellungsschlüssel " + K3_SCHLUESSEL.pattern,
    "K4": "Dienst in docker-compose.yml",
    "K5": "auth_data der SMTP-Sitzung oder SUBMISSION_*",
    "K6": "importiert ein Gateway-Modul " + K6_NAME.pattern,
}

# Portierte Dateien haben eine eigene Relay-Fassung. Dort genügt der Registereintrag
# nicht: Neue Funktionen — und neue Merkmale in bekannten — mit Relay-Bezug müssen
# im Stand stehen, nachdem im Relay entschieden wurde (nachgezogen oder nicht).
PORTIERT_STAND = Path("tools") / "relay_portiert_stand.json"
# Die Standdatei ist öffentlich und nennt die Merkmale beschreibend, nicht als Kürzel.
STAND_NAMEN = {"K1": "bibliothek", "K3": "einstellung", "K5": "anmeldung",
               "K6": "modulimport", "unlesbar": "unlesbar"}
STAND_KUERZEL = {v: k for k, v in STAND_NAMEN.items()}


def merkmale_der_datei(pfad: Path) -> list[str]:
    """Welche der Merkmale K1–K3, K5, K6 eine Python-Datei erfüllt."""
    try:
        baum = ast.parse(pfad.read_text(encoding="utf-8"), str(pfad))
    except (SyntaxError, UnicodeDecodeError):
        return ["unlesbar"]                 # lieber einordnen lassen als übersehen
    gefunden: set[str] = set()
    for n in ast.walk(baum):
        gefunden |= _knoten_merkmale(n)
    if K2_NAME.match(pfad.stem):
        gefunden.add("K2")
    return sorted(gefunden)


def _knoten_merkmale(n: ast.AST) -> set[str]:
    """Merkmale (K1, K3, K5, K6), die ein einzelner AST-Knoten erfüllt."""
    m: set[str] = set()
    if isinstance(n, ast.Import):
        if any(a.name.split(".")[0] in K1_BIBLIOTHEKEN for a in n.names):
            m.add("K1")
        if any(K6_NAME.match(a.name.split(".")[-1]) for a in n.names):
            m.add("K6")
    elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
        if n.module.split(".")[0] in K1_BIBLIOTHEKEN:
            m.add("K1")
        if K6_NAME.match(n.module.split(".")[-1]) or any(
                K6_NAME.match(a.name) for a in n.names):
            m.add("K6")
    elif isinstance(n, ast.Constant) and isinstance(n.value, str):
        if K3_SCHLUESSEL.match(n.value):
            m.add("K3")
        if n.value == K5_AUTH or K5_NAME.match(n.value):
            m.add("K5")
    elif isinstance(n, ast.Attribute):
        if n.attr == K5_AUTH or K5_NAME.match(n.attr):
            m.add("K5")
    elif isinstance(n, ast.Name) and K5_NAME.match(n.id):
        m.add("K5")
    return m


def funktionen_mit_bezug(pfad: Path) -> dict[str, list[str]]:
    """Qualifizierter Name → Merkmale (K1, K3, K5, K6) je Funktion/Methode einer Datei.
    `<modul>` ist der Code außerhalb von Funktionen. Verschachtelte Funktionen
    zählen für sich (`aussen.innen`), nicht für die äußere. Unlesbar → `<unlesbar>`."""
    try:
        baum = ast.parse(pfad.read_text(encoding="utf-8"), str(pfad))
    except (SyntaxError, UnicodeDecodeError):
        return {"<unlesbar>": ["unlesbar"]}
    out: dict[str, set[str]] = {}

    def besuche(knoten: ast.AST, name: str) -> None:
        for kind in ast.iter_child_nodes(knoten):
            if isinstance(kind, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Dekoratoren/Vorgabewerte gehören zur umgebenden Ebene
                for e in kind.decorator_list + kind.args.defaults + [
                        d for d in kind.args.kw_defaults if d is not None]:
                    for sub in ast.walk(e):
                        out.setdefault(name, set()).update(_knoten_merkmale(sub))
                besuche(kind, f"{'' if name == '<modul>' else name + '.'}{kind.name}")
            elif isinstance(kind, ast.ClassDef):
                for e in kind.decorator_list + kind.bases:
                    for sub in ast.walk(e):
                        out.setdefault(name, set()).update(_knoten_merkmale(sub))
                besuche(kind, f"{'' if name == '<modul>' else name + '.'}{kind.name}")
            else:
                out.setdefault(name, set()).update(_knoten_merkmale(kind))
                besuche(kind, name)

    besuche(baum, "<modul>")
    return {k: sorted(v) for k, v in out.items() if v}


def portiert_stand_lesen(gateway: Path) -> dict:
    datei = gateway / PORTIERT_STAND
    if not datei.is_file():
        return {}
    import json
    roh = json.loads(datei.read_text(encoding="utf-8"))
    return {pfad: {fn: [STAND_KUERZEL.get(m, m) for m in ms] for fn, ms in funktionen.items()}
            for pfad, funktionen in roh.items()}


def portiert_pruefen(rep, register: dict, gateway: Path) -> int:
    """Neue Funktionen mit Relay-Bezug (und neue Merkmale in bekannten) in
    portierten Dateien sind rot, bis sie im Stand stehen. Rückgabe: Anzahl Dateien."""
    try:
        stand = portiert_stand_lesen(gateway)
    except ValueError as exc:
        rep.fail(f"Relay-Register: {PORTIERT_STAND} nicht lesbar: {exc}")
        return 0
    n = 0
    for pfad, eintrag in register.items():
        if not (isinstance(eintrag, dict) and eintrag.get("status") == "portiert"):
            continue
        if pfad.startswith(COMPOSE_PRAEFIX) or not (gateway / pfad).is_file():
            continue
        n += 1
        bekannt = stand.get(pfad, {})
        for name, merkmale in funktionen_mit_bezug(gateway / pfad).items():
            alt = set(bekannt.get(name, []))
            neu = sorted(set(merkmale) - alt)
            if not neu:
                continue
            was = "neue Funktion" if name not in bekannt else "neues Merkmal"
            rep.fail(f"Relay-Register: {pfad} — {was} mit Relay-Bezug: {name} "
                     f"({', '.join(neu)}) — im Relay prüfen/nachziehen, dann in "
                     f"{PORTIERT_STAND.as_posix()} eintragen (--stand-schreiben)")
    return n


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

    for pfad, merkmale in bezug.items():
        if pfad not in register and pfad not in gespiegelt:
            rep.fail(f"Relay-Register: {pfad} nicht eingeordnet (Merkmal "
                     f"{', '.join(merkmale)}) — im Relay {REGISTER_DATEI} eintragen: "
                     f"portiert / bewusst_nicht / offen, oder in MIRRORED")
    portiert_pruefen(rep, register, gateway)
    rep.note(f"Relay-Register: {len(bezug)} Datei(en) mit Bezug; "
             f"{sum(1 for p in bezug if p in gespiegelt)} gespiegelt, "
             + ", ".join(f"{zaehler[s]} {s}" for s in STATUS))


def stand_schreiben(relay: Path, gateway: Path = GATEWAY) -> None:
    """Stand der portierten Dateien neu schreiben — erst NACH der Prüfung im Relay."""
    import json
    register = register_lesen(relay)
    stand = {}
    for pfad, e in sorted(register.items()):
        if isinstance(e, dict) and e.get("status") == "portiert" and (gateway / pfad).is_file():
            stand[pfad] = {fn: [STAND_NAMEN.get(m, m) for m in ms]
                           for fn, ms in funktionen_mit_bezug(gateway / pfad).items()}
    (gateway / PORTIERT_STAND).write_text(
        json.dumps(stand, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--stand-schreiben":
        stand_schreiben(Path(sys.argv[2]))
        raise SystemExit(0)
    for pfad, m in mit_bezug().items():
        print(f"{pfad:45} {','.join(m)}")
