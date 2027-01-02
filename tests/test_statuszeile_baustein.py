"""Jede Statusanzeige läuft über den Baustein `statusZeigen()` / `statuszeile()`.

Eine Statusanzeige ist ein Element, dessen id auf `-stand` oder `-status` endet: Sie
zeigt einen Zustand, der sich durch eine Aktion ändert. Sie wird

  * serverseitig über das Makro `statuszeile('id', zustand)` aus `_statuszeile.html`
    gerendert (nie als Hinweis-Text mit eigener Farbe), und
  * im Browser nur über `statusZeigen(el, zustand, text)` fortgeschrieben — nie per
    `textContent`/`innerHTML`, denn das ließe Farbe, Symbol und Aufleuchten stehen.

Regel: Der Zustand steht in der Karte, in der man ihn schaltet; Folgekarten
verweisen nur auf die Quelle. Eine Zeile mit `quelle` braucht deshalb einen Verweis
(`href`), sonst ist sie ein zweiter, unverbundener Zustand.

Was keine Statusanzeige im Sinn des Bausteins ist, steht mit Grund in `AUSNAHMEN`.
"""
import re
from pathlib import Path

WEBUI = Path(__file__).resolve().parent.parent / "app" / "webui"
VORLAGEN = sorted((WEBUI / "templates").glob("*.html"))

ID_MUSTER = re.compile(r'\bid="([A-Za-z0-9_-]*-(?:stand|status))"')

AUSNAHMEN = {
    "abw-stand": "Mitarbeiterseite ohne Baustein-Skript: ein Satz, was in Exchange gerade gilt",
    "ein-stand": "Anmeldeseite des Notfall-Zugangs: eigenständige Seite ohne Baustein-Skript",
    "ab-stand": "Zeitstempel hinter der Überschrift, kein Zustand einer Funktion",
    "regel-stand": "Zeitstempel des Entra-Abzugs in der Regelvorschau",
    "kv-stand": "Zeitstempel der letzten Tresor-Prüfung; Ergebnis meldet kv-status-result",
    "bereit-stand": "Zeitstempel der Notfall-Kopie, Anmeldeseite ohne Baustein-Skript",
    "self-tpl-stand": "Erklärsatz aus den Kästchen (Test-Gerüst stützt nur textContent)",
    "loop-kennung-stand": "Erklärtext mit Kennung neben zwei Knöpfen",
    "regel-bedingung-stand": "Erklärtext mit <code>-Markup neben Knöpfen",
    "nb-stand": "Kennzahlenliste (dl), keine einzelne Zustandszeile",
    "nb-eingang-stand": "Kennzahlenliste (dl)",
    "nb-messen-stand": "Fortschritt (.fortschritt) neben dem Knopf",
    "addin-hoch-stand": "Fortschritt und Ergebnis neben dem Knopf (laeuftZeigen/showMsg)",
    "nb-rechte-stand": "Hinweis neben dem Knopf der Berechtigungsprüfung",
    "probe-extern-stand": "Container: jede Adresse wird einzeln per statusZeigen() gezeichnet",
    "import-stand": "Ergebnis einer Aktion (field-msg), nicht Zustand",
    "export-stand": "Ergebnis einer Aktion (field-msg), nicht Zustand",
    "widerruf-stand": "Ergebnis einer Aktion (field-msg), nicht Zustand",
    "notif-create-shared-status": "Fortschritt einer Aktion (knopfAktion anzeige)",
    "acme-reset-status": "Fortschritt einer Aktion",
    "restart-service-status": "Fortschritt einer Aktion",
    "restart-container-status": "Fortschritt einer Aktion",
    "host-neustart-status": "Fortschritt einer Aktion",
    "os-upd-status": "Fortschritt einer Aktion (Auftrag an den Update-Dienst, wie host-neustart-status)",
    "upd-komp-status": "Fortschritt einer Aktion (knopfAktion anzeige)",
    "upd-komp-stand": "Zeitstempel der letzten Soll-Abfrage, kein Zustand einer Funktion",
    "mb-load-status": "Fortschritt einer Aktion (knopfAktion anzeige)",
    "mb-massen-status": "Fortschritt einer Aktion",
    "regel-probe-alle-status": "Fortschritt einer Aktion",
    "th-status": "Fortschritt einer Aktion",
    "upd-status": "Fortschritt des Updates (eigener Ablauf)",
    "abm-status": "Kennzahlen-Zeile",
    "watchdog-status": "Zeile aus dem Wächter-Skript; Zustand steht am Schalter",
    "otp-status": "Portal: eigenständige Seite ohne gemeinsames JS",
    "reply-status": "Portal: eigenständige Seite ohne gemeinsames JS",
    "smime-key-pw-status": "Zeile mit Knöpfen (Schlüsselpasswort)",
    "dyn-status": "Kennzahlenblock der dynamischen Gruppen",
    "step-app-pool-status": "Plakette (.step-status) im Schrittkopf",
}


def _ids():
    for f in VORLAGEN:
        text = f.read_text(encoding="utf-8")
        # id="…" im Rohtext UND die über das Makro gerenderten ids — sonst wäre eine
        # umgestellte Zeile für die Prüfung unsichtbar (Gegenprobe: roh beschreiben → rot).
        gefunden = set(ID_MUSTER.findall(text)) | set(re.findall(r"statuszeile\(\s*'([^']+)'", text))
        for i in sorted(gefunden):
            yield f, text, i


def test_jede_statusanzeige_ist_baustein_oder_begruendete_ausnahme():
    lose = []
    for f, text, i in _ids():
        if i in AUSNAHMEN:
            continue
        if re.search(r"statuszeile\(\s*'" + re.escape(i) + "'", text):
            continue
        lose.append(f"{f.name}: {i}")
    assert not lose, (
        "Statusanzeige ohne Baustein — serverseitig {% call statuszeile('id', zustand) %}, "
        "im Browser statusZeigen(); oder mit Grund in AUSNAHMEN: " + ", ".join(lose))


def test_baustein_zeilen_werden_nie_roh_beschrieben():
    roh = []
    for f, text, i in _ids():
        if i in AUSNAHMEN:
            continue
        if re.search(r"getElementById\('" + re.escape(i) + r"'\)\s*\.(?:textContent|innerHTML|style)", text):
            roh.append(f"{f.name}: {i}")
        # Variable aus getElementById('i'), danach .textContent/.innerHTML auf ihr
        for m in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=\s*document\.getElementById\('" + re.escape(i) + r"'\)", text):
            rest = text[m.end():]
            ende = re.search(r"\n\s*(?:async\s+)?function\b", rest)   # nur im selben Funktionsrumpf
            rumpf = rest[:ende.start()] if ende else rest
            if re.search(r"\b" + m.group(1) + r"\.(?:textContent|innerHTML)\s*=", rumpf):
                roh.append(f"{f.name}: {i} (über {m.group(1)})")
    assert not roh, "Statuszeile roh beschrieben statt über statusZeigen(): " + ", ".join(roh)


def test_ausnahmen_sind_keine_leichen():
    """Eine Ausnahme ohne Element lässt die Liste verwildern."""
    vorhanden = {i for _, _, i in _ids()}
    alt = sorted(set(AUSNAHMEN) - vorhanden)
    assert not alt, f"AUSNAHMEN nennt Elemente, die es nicht gibt: {alt}"


def test_quelle_braucht_verweis():
    """`quelle` ohne href ist ein zweiter, unverbundener Zustand (Regel: Folgekarten verweisen)."""
    ohne = []
    for f in VORLAGEN:
        text = f.read_text(encoding="utf-8")
        for m in re.finditer(r"statuszeile\('([^']+)',\s*'[^']+',\s*'([^']*)'(?:,\s*'([^']*)')?\)", text):
            if m.group(2) and not m.group(3):
                ohne.append(f"{f.name}: {m.group(1)}")
        for m in re.finditer(r"quelle:\s*\{([^}]*)\}", text):
            if "href" not in m.group(1):
                ohne.append(f"{f.name}: quelle {{{m.group(1)[:40]}}}")
    assert not ohne, "Statuszeile mit Quelle ohne Verweis: " + ", ".join(ohne)


def test_statuszeile_farben_nur_ueber_zustand():
    """Der Baustein setzt data-zustand — Farben stehen in style.css UND dark-mode.css."""
    css = (WEBUI / "static" / "style.css").read_text(encoding="utf-8")
    dunkel = (WEBUI / "static" / "dark-mode.css").read_text(encoding="utf-8")
    for z in ("ok", "warnung", "fehler", "aus", "laedt"):
        assert f'.statuszeile[data-zustand="{z}"]' in css, z
        assert f'[data-theme="dark"] .statuszeile[data-zustand="{z}"]' in dunkel, z
