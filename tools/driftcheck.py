#!/usr/bin/env python3
"""driftcheck — findet auseinanderlaufende Umsetzungen derselben Sache.

Geprüft werden: handgeschriebene HTML-Escaper statt esc(), atomares Schreiben
ohne Rechte auf der Temp-Datei, Geheimnisse ohne secure_io, in Vorlagen
gerenderte Geheimnisse, nicht exakt gepinnte Abhängigkeiten und die mit dem
EXO SMTP Relay gespiegelten Dateien.

AUFRUF
------
    python3 tools/driftcheck.py
    python3 tools/driftcheck.py --relay PFAD    # Relay-Baum an anderem Ort

Rückgabe 1, wenn eine echte Lücke gefunden wurde. Bewusst akzeptierte Fälle
stehen in ACCEPTED — mit Begründung, nicht nur mit Namen.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

GATEWAY = Path(__file__).resolve().parent.parent
# Das EXO SMTP Relay — die Auskopplung des Relays als eigener Dienst. Welche
# Dateien gespiegelt sind, weiss das Relay selbst (tools/driftcheck.py dort);
# die Liste wird von dort geladen, damit es nur EINE Quelle gibt.
# In der CI liegt der Klon nicht neben dem Gateway (actions/checkout schreibt
# nur in den Arbeitsbereich) — dort zeigt EXO_RELAY_PFAD auf ihn.
RELAY = Path(os.environ.get("EXO_RELAY_PFAD") or GATEWAY.parent / "exo-smtp-relay")

# Bewusst akzeptierte Ausnahmen: Datei → Grund. Wer hier etwas einträgt, muss
# den Grund hinschreiben; "später" ist kein Grund.
ACCEPTED: dict[str, str] = {
    "portal.html": "eigenständiges Empfänger-Portal, lädt bewusst kein Gateway-JS "
                   "(fremde Browser, minimale Angriffsfläche)",
    "smime_selfservice.html": "eigenständige Seite ohne gemeinsames JS",
}

# Dateinamen, die ein Geheimnis enthalten. Wer eine davon schreibt, muss
# secure_io benutzen — sonst entstehen sie mit umask-Rechten (meist 644),
# und ein Privatschlüssel wäre für jeden lesbar.
SECRET_FILE_HINTS = ("key.pem", "auth.pfx", ".p12", ".pfx",
                     "account_key", "private_key",
                     "settings.json")


class Report:
    def __init__(self) -> None:
        self.problems: list[str] = []
        self.notes: list[str] = []

    def fail(self, msg: str) -> None:
        self.problems.append(msg)

    def note(self, msg: str) -> None:
        self.notes.append(msg)


# ── 1. Handgeschriebene HTML-Escaper ─────────────────────────────────────────
# Jeder davon ist eine Gelegenheit, den Namen falsch zu schreiben (ein
# Tippfehler im Namen wird zur Laufzeit ein ReferenceError).
#
# ⚠️ Erkennung am RUMPF, nicht am Namen. Ein Ausdruck, der einen Namen verlangt,
# der mit „esc" BEGINNT, übersieht etwa `_licEsc` — und gerade ein solcher
# Nachbau maskiert womöglich keine einfachen Anführungszeichen und steht in
# einem Inline-Handler.
#
# Was `&` durch `&amp;` und `<` durch `&lt;` ersetzt, ist ein HTML-Escaper —
# gleich, ob er escC, _licEsc, htmlSafe oder clean heisst. Der Name lässt sich
# beliebig wählen, die Aufgabe nicht.
FUNKTIONSKOPF = re.compile(
    r"(?:function\s+([A-Za-z_$][\w$]*)\s*\(|"
    r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:function\s*\(|\([^)]*\)\s*=>|[\w$]+\s*=>))")
# Beide Ersetzungen müssen vorkommen: `&amp;` allein steht auch in Fliesstext.
ESCAPER_RUMPF = ("&amp;", "&lt;")
RUMPF_FENSTER = 400          # Zeichen nach dem Funktionskopf


def check_escapers(rep: Report, roots: list[tuple[str, Path]]) -> None:
    found: list[tuple[str, str, str]] = []
    for app, root in roots:
        tpl = root / "app/webui/templates"
        if not tpl.is_dir():
            continue
        for f in sorted(tpl.glob("*.html")):
            text = f.read_text(encoding="utf-8", errors="replace")
            treffer = list(FUNKTIONSKOPF.finditer(text))
            for i, m in enumerate(treffer):
                name = m.group(1) or m.group(2)
                # Fenster ZUSÄTZLICH am nächsten Funktionskopf abschneiden.
                # Ohne das greift es in die folgende Funktion hinein: `_catMsg`
                # würde gemeldet, wenn kurz darauf `_catEsc` steht — ein
                # Fehlalarm, und Fehlalarme sind der sichere Weg, ein Prüfskript
                # abzuschalten.
                grenze = m.end() + RUMPF_FENSTER
                if i + 1 < len(treffer):
                    grenze = min(grenze, treffer[i + 1].start())
                rumpf = text[m.end():grenze]
                if all(z in rumpf for z in ESCAPER_RUMPF):
                    found.append((app, f.name, name))
    if not found:
        rep.note("Keine handgeschriebenen Escaper — alle nutzen common.js")
        return
    remaining = [(a, f, n) for a, f, n in found if f not in ACCEPTED]
    accepted = [(a, f, n) for a, f, n in found if f in ACCEPTED]
    for a, f, n in accepted:
        rep.note(f"ok {a}/{f}: {n}()  ({ACCEPTED[f]})")
    if remaining:
        rep.fail(f"{len(remaining)} handgeschriebene(r) HTML-Escaper — "
                 f"stattdessen esc() aus common.js verwenden:")
        for a, f, n in remaining:
            rep.problems.append(f"     {a}/{f}: function {n}()")


# ── 2. Atomares Schreiben ohne Rechte auf der Temp-Datei ─────────────────────
# rename() übernimmt die Rechte der QUELLdatei; die entsteht mit umask-Default
# (meist 644). Ein chmod auf dem Ziel wird beim nächsten Speichern still
# zurückgesetzt.
def _chmod_vor(scope: ast.AST, var: str, zeile: int) -> bool:
    """Steht im Bereich VOR `zeile` ein chmod auf `var` (`var.chmod(...)` oder `os.chmod(var, ...)`)?"""
    for n in ast.walk(scope):
        if not isinstance(n, ast.Call) or getattr(n, "lineno", 10**9) >= zeile:
            continue
        f = n.func
        if isinstance(f, ast.Attribute) and f.attr == "chmod":
            if isinstance(f.value, ast.Name) and f.value.id == var:
                return True
            if n.args and isinstance(n.args[0], ast.Name) and n.args[0].id == var:
                return True
    return False


def _umschliessend(baum: ast.AST, ziel: ast.AST):
    """Innerste Funktion, die `ziel` enthält (sonst None)."""
    beste = None
    for n in ast.walk(baum):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(c is ziel for c in ast.walk(n)):
            if beste is None or n.lineno >= beste.lineno:
                beste = n
    return beste


def _atomar_luecke(baum: ast.AST, aufruf: ast.Call, var: str) -> str:
    """"" wenn das Umbenennen von `var` ein chmod davor hat — in derselben Funktion in Quelltextreihenfolge,
    oder (ist `var` ein Parameter) bei JEDEM Aufruf der Funktion im selben Modul in der aufrufenden Funktion
    vor dem Aufruf. Sonst eine Beschreibung der Lücke. Kein Zeichenabstand: die Reihenfolge entscheidet."""
    fn = _umschliessend(baum, aufruf)
    bereich = fn if fn is not None else baum
    if _chmod_vor(bereich, var, aufruf.lineno):
        return ""
    if fn is None:
        return "kein chmod davor"
    params = [x.arg for x in fn.args.args + fn.args.kwonlyargs]
    if var not in params:
        return "kein chmod davor"
    pos = params.index(var) if var in [x.arg for x in fn.args.args] else None
    aufrufer = 0
    for n in ast.walk(baum):
        if not isinstance(n, ast.Call):
            continue
        name = n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", None)
        if name != fn.name or n is aufruf:
            continue
        aufrufer += 1
        arg = None
        if pos is not None and pos < len(n.args):
            arg = n.args[pos]
        else:
            arg = next((k.value for k in n.keywords if k.arg == var), None)
        if not isinstance(arg, ast.Name):
            return f"Aufruf von {fn.name}() in Zeile {n.lineno} übergibt keine benannte Temp-Datei"
        if not _chmod_vor(_umschliessend(baum, n) or baum, arg.id, n.lineno):
            return f"Aufruf von {fn.name}() in Zeile {n.lineno}: kein chmod auf {arg.id} davor"
    return "" if aufrufer else f"{fn.name}() hat Parameter {var}, aber keinen Aufrufer im Modul"


def check_atomic_writes(rep: Report, roots: list[tuple[str, Path]]) -> None:
    hits = 0
    for app, root in roots:
        for f in sorted((root / "app").rglob("*.py")):
            src = f.read_text(encoding="utf-8", errors="replace")
            if ".replace(" not in src:
                continue
            try:
                baum = ast.parse(src)
            except SyntaxError:
                continue
            for n in ast.walk(baum):
                if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "replace"
                        and len(n.args) == 1 and not n.keywords
                        and isinstance(n.func.value, ast.Name) and isinstance(n.args[0], (ast.Name, ast.Attribute))):
                    continue
                var = n.func.value.id
                if "tmp" not in var.lower() and "temp" not in var.lower():
                    continue
                hits += 1
                luecke = _atomar_luecke(baum, n, var)
                if luecke:
                    rep.fail(f"{app}/{f.relative_to(root)}:{n.lineno}: atomares Schreiben "
                             f"({var}.replace(...)) ohne {var}.chmod(0o600) davor ({luecke}) — "
                             f"die Zieldatei erbt umask-Rechte (meist 644)")
    if hits and not rep.problems:
        rep.note(f"{hits} atomare Schreibvorgänge, alle mit chmod auf der Temp-Datei davor")


@contextlib.contextmanager
def relay_stand(relay: Path | None):
    """Der Relay-Baum, gegen den verglichen wird: der Stand von `origin/main`, nicht der Arbeitsbaum.

    Ein Arbeitsbaum kann auf einem beliebigen Branch stehen (lokaler Zweig mit nicht gepushter Arbeit,
    uncommittete Änderungen); verglichen wird, was das Relay veröffentlicht hat. Ist `relay` ein Git-Klon
    mit `origin/main`, wird dieser Stand per `git archive` in ein Temp-Verzeichnis entpackt (nur lesend,
    der Arbeitsbaum bleibt unberührt) und dessen Pfad geliefert. Ohne Git oder ohne `origin/main`
    (Verzeichnis ohne Klon) gilt der Baum, wie er ist. Liefert `(Pfad, Herkunft)`."""
    if relay is None or not relay.is_dir():
        yield relay, ""
        return
    try:
        sha = subprocess.run(["git", "-C", str(relay), "rev-parse", "--verify", "-q", "origin/main^{commit}"],
                             capture_output=True, text=True, timeout=30)
        if sha.returncode != 0 or not sha.stdout.strip():
            yield relay, "Arbeitsbaum (kein origin/main)"
            return
        archiv = subprocess.run(["git", "-C", str(relay), "archive", "--format=tar", "origin/main"],
                                capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        yield relay, "Arbeitsbaum (git nicht verfügbar)"
        return
    if archiv.returncode != 0:
        yield relay, "Arbeitsbaum (git archive gescheitert)"
        return
    with tempfile.TemporaryDirectory(prefix="relay-main-") as tmp:
        import io
        with tarfile.open(fileobj=io.BytesIO(archiv.stdout)) as t:
            for m in t.getmembers():                 # nur Dateien/Ordner, keine Pfade nach außen
                if not (m.isfile() or m.isdir()) or m.name.startswith("/") or ".." in Path(m.name).parts:
                    raise ValueError(f"unzulässiger Eintrag im Relay-Archiv: {m.name}")
            t.extractall(tmp)
        yield Path(tmp), f"origin/main {sha.stdout.strip()[:8]}"


def _relay_mirrored(relay: Path) -> list[tuple[str, str]]:
    """Die Spiegelliste des Relays aus dessen driftcheck.py — ohne es auszuführen."""
    import importlib.util
    quelle = relay / "tools" / "driftcheck.py"
    spec = importlib.util.spec_from_file_location("relay_driftcheck", quelle)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return list(modul.MIRRORED)


def check_relay_register(rep: Report, relay: Path | None) -> None:
    """Jede Gateway-Datei mit Zustellbezug ist im Relay eingeordnet
    (tools/relay_register.py)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import relay_register
    mirrored = None
    if relay is not None and (relay / "tools" / "driftcheck.py").is_file():
        try:
            mirrored = [rel for rel, _ in _relay_mirrored(relay)]
        except Exception:                                      # noqa: BLE001
            mirrored = None          # meldet check_relay_mirrored bereits
    relay_register.pruefen(rep, relay if relay is not None and relay.is_dir() else None,
                           mirrored)


def check_relay_mirrored(rep: Report, relay: Path | None) -> None:
    """Gespiegelte Dateien Gateway ↔ EXO SMTP Relay.

    Die Gegenrichtung zum naechtlichen Abgleich im Relay-Repo: Dort faellt auf,
    wenn das GATEWAY eine Regel aendert; hier faellt auf, wenn das RELAY eine
    aendert — und zwar beim naechsten Gateway-Lauf, nicht erst, wenn jemand die
    beiden Klone nebeneinanderlegt. Das Relay-Repo ist oeffentlich, die CI
    checkt es ohne Token aus.
    """
    if relay is None or not (relay / "tools" / "driftcheck.py").is_file():
        rep.note("Relay-Spiegelung uebersprungen — Relay-Baum nicht vorhanden "
                 f"({RELAY} oder --relay PFAD)")
        return
    try:
        liste = _relay_mirrored(relay)
    except Exception as exc:                                   # noqa: BLE001
        rep.fail(f"Relay-Spiegelliste nicht lesbar ({relay / 'tools/driftcheck.py'}): {exc}")
        return
    for rel, why in liste:
        a, b = GATEWAY / rel, relay / rel
        if not a.is_file() or not b.is_file():
            missing = "Gateway" if not a.is_file() else "Relay"
            rep.fail(f"{rel} fehlt in {missing} — muss in Gateway und Relay gleich sein ({why})")
            continue
        ha = hashlib.sha256(a.read_bytes()).hexdigest()
        hb = hashlib.sha256(b.read_bytes()).hexdigest()
        if ha != hb:
            rep.fail(f"{rel} weicht vom Relay ab (Gateway {ha[:8]} / Relay {hb[:8]}) — "
                     f"im Relay `tools/spiegel_holen.py --uebernehmen`, oder die "
                     f"Relay-Fassung hierher kopieren ({why})")
        else:
            rep.note(f"{rel}: identisch mit dem Relay ({ha[:8]})")


# ── 5. Geheimnisse ohne secure_io schreiben ──────────────────────────────────
def check_secret_writes(rep: Report, roots: list[tuple[str, Path]]) -> None:
    ok = 0
    for app, root in roots:
        for f in sorted((root / "app").rglob("*.py")):
            if f.name == "secure_io.py":
                continue
            for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
                if ".write_bytes(" not in line and ".write_text(" not in line:
                    continue
                low = line.lower()
                if not any(h in low for h in SECRET_FILE_HINTS):
                    continue
                if "secure_io" in line:
                    ok += 1
                    continue
                rep.fail(f"{app}/{f.relative_to(root)}:{i}: schreibt ein Geheimnis "
                         f"ohne secure_io → entsteht mit umask-Rechten (meist 644)"
                         f"\n       {line.strip()[:96]}")
    if ok:
        rep.note(f"{ok} Geheimnis-Schreibvorgänge, alle über secure_io")


def webui_quellen() -> list[Path]:
    """Alle Quelldateien der Gateway-Oberfläche — `app.py` UND die Routenmodule.

    ⚠️ JEDE textbasierte Prüfung der Oberfläche muss hierüber laufen, niemals
    über einen fest verdrahteten Pfad auf `app/webui/app.py`.

    Grund: Die Routen sind auf `app.py` und Routenmodule verteilt. Jede
    Gruppe, die herauswandert, entzieht sich einer Prüfung, die nur die eine
    Datei ansieht — und zwar lautlos: Die Prüfung bleibt grün, sie sieht nur
    nichts mehr. Die Geheimnis-Prüfung unten etwa muss `routen/settings.py`
    mit erfassen.

    Tests haben dieses Problem nicht, solange sie `webui.app` IMPORTIEREN — die
    App-Instanz kennt die eingebundenen Router. Es trifft nur die Prüfungen,
    die Quelltext lesen.
    """
    basis = GATEWAY / "app/webui"
    dateien = [basis / "app.py", basis / "deps.py", basis / "hilfen.py"]
    dateien += sorted((basis / "routen").glob("*.py"))
    return [f for f in dateien if f.is_file()]


# ── 6. Gateway: Geheimnisse in Vorlagen ──────────────────────────────────────
# Der Gateway reicht settings_store.get_all() UNMASKIERT an die Vorlagen. Heute
# rendert keine ein Geheimnis (geprüft), aber ein einziges {{ s.CLIENT_SECRET }}
# würde es in den HTML-Quelltext schreiben.
def check_gateway_template_secrets(rep: Report) -> None:
    ss = GATEWAY / "app/settings_store.py"
    if not ss.is_file():
        return
    src = ss.read_text()
    # Aus der Deklaration lesen, nicht nach Namen raten: Am Namen allein ist ein
    # Geheimnis nicht zu erkennen (KV_KEY_MODE ist keins, HUB_CLAIM_TOKEN schon).
    m = re.search(r"SECRET_KEYS\s*=\s*frozenset\(\{(.*?)\}\)", src, re.S)
    if not m:
        rep.fail("Gateway: settings_store.SECRET_KEYS fehlt — die Geheimnis-"
                 "Klassifizierung ist die Grundlage von public_view() und "
                 "_EXPORT_EXCLUDE")
        return
    secretish = re.findall(r'"([A-Z0-9_]+)"', m.group(1))
    leaks = 0
    for f in sorted((GATEWAY / "app/webui/templates").glob("*.html")):
        t = f.read_text(errors="replace")
        for k in secretish:
            # Ausgabe als Wert ist der Fehler; {% if s.X %} als Bedingung ist ok.
            if re.search(r"\{\{\s*s\." + k + r"\b", t):
                rep.fail(f"Gateway/{f.name}: gibt Geheimnis s.{k} im HTML aus")
                leaks += 1
    # Zusatzprüfung: reichen die Vorlagen-Kontexte den Klartext durch?
    #
    # ⚠️ ÜBER ALLE Oberflächen-Quellen, nicht nur app.py. Die Vorlagen-Kontexte
    # liegen auch in `webui/routen/*.py`. Sähe die Prüfung nur `app.py` an,
    # liesse sich in `routen/settings.py` `public_view()` durch `get_all()`
    # ersetzen, ohne dass sie etwas meldet.
    #
    # Deshalb ein Glob statt eines festen Pfads: Jede künftige Gruppe, die aus
    # app.py herauswandert, ist damit automatisch erfasst.
    for f in webui_quellen():
        for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
            if "settings_store.get_all()" in line and '"s"' in line:
                rel = f.relative_to(GATEWAY)
                rep.fail(f"Gateway/{rel}:{i}: reicht Klartext-Einstellungen "
                         f"an eine Vorlage → settings_store.public_view() verwenden")
                leaks += 1
    if not leaks:
        rep.note(f"Gateway-Vorlagen: keines der {len(secretish)} deklarierten "
                 f"Geheimnisse wird ausgegeben, Kontexte sind maskiert")


# ── 7. Abhängigkeiten müssen exakt gepinnt sein ──────────────────────────────
# Offene Angaben (>=, ~=, ohne Fassung) machen Builds unreproduzierbar: was ein
# Kunde bekommt, hängt vom Tag des Builds ab. Aus `fastapi>=0.104.0` kann so
# beim Build eine weit neuere Fassung werden.
REQUIREMENTS = [("Gateway", "app/requirements.txt")]


def check_pinned_requirements(rep: Report, roots: list[tuple[str, Path]]) -> None:
    bekannt = {app for app, _ in roots}
    gesamt = 0
    for app, root in roots:
        for anwendung, rel in REQUIREMENTS:
            if anwendung != app:
                continue
            f = root / rel
            if not f.is_file():
                continue
            for nr, zeile in enumerate(f.read_text().splitlines(), 1):
                z = zeile.split("#")[0].strip()
                if not z or z.startswith("-"):
                    continue
                gesamt += 1
                if "==" in z:
                    continue
                rep.fail(f"{app}/{rel}:{nr}: nicht exakt gepinnt → \"{z}\" — "
                         f"ein Build von morgen zieht möglicherweise etwas anderes")
    if gesamt and not any("gepinnt" in p for p in rep.problems):
        rep.note(f"{gesamt} Abhängigkeiten, alle exakt gepinnt")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway-only", action="store_true",
                    help="ohne Wirkung, für ältere Aufrufe")
    ap.add_argument("--relay", help="Pfad zum EXO-SMTP-Relay-Baum (Vorgabe: ../exo-smtp-relay)")
    args = ap.parse_args()
    relay_arbeitsbaum = Path(args.relay) if args.relay else (RELAY if RELAY.is_dir() else None)

    roots = [("Gateway", GATEWAY)]
    rep = Report()
    check_escapers(rep, roots)
    check_atomic_writes(rep, roots)
    with relay_stand(relay_arbeitsbaum) as (relay, herkunft):
        if herkunft:
            rep.note(f"Relay-Stand: {herkunft}")
        check_relay_mirrored(rep, relay)
        check_relay_register(rep, relay)
    check_secret_writes(rep, roots)
    check_gateway_template_secrets(rep)
    check_pinned_requirements(rep, roots)

    for n in rep.notes:
        print(f"  {n}")
    if rep.problems:
        print()
        for p in rep.problems:
            print(f"  {p}")
        print(f"\n{len([p for p in rep.problems if not p.startswith('    ')])} Lücke(n) gefunden.")
        return 1
    print("\nKeine Drift gefunden.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
