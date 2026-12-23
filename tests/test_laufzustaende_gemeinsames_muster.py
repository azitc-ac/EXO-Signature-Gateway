"""Texte, die einen LAUFENDEN Vorgang melden („wird geprüft“, „Verbinde…“, „läuft …“),
erscheinen nur in Funktionen, die das gemeinsame Lademuster nutzen (`knopfAktion` oder
`laeuftZeigen` aus common.js): Der Knopf ist gesperrt, und der Pfeil dreht. Ein
Text allein, ohne Pfeil und Sperre, sieht aus wie ein hängender Vorgang oder wird
übersehen.

Prüfung nach der CODE-FORM: jedes Zeichenketten-Literal mit Laufzustand in Vorlagen und
Skripten, Zuordnung zur umgebenden Funktion (nächster Funktionskopf davor). Ohne
Muster in dieser Funktion → Eintrag in AUSNAHMEN (Grund) oder OHNE_PFEIL (Text ohne
drehenden Pfeil, Grund je Eintrag).
"""
from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "app" / "webui"

LAUF = re.compile(
    r"""(['"`])(?P<t>[^'"`\n]*?(?:läuft\s*(?:\.\.\.|…|\()|\bwird (?:geprüft|eingespielt|gesucht|geladen|gestartet|getestet|gelesen|abgerufen|aktualisiert|erstellt|gefragt|übermittelt)\b|\b(?:Verbinde|Prüfe|Teste|Lade|Suche|Sende|Setze zurück)\b[^'"`\n]{0,25}?(?:…|\.\.\.)|startet neu|lade neu)[^'"`\n]*?)\1""")
FUNKTION = re.compile(r"(?:async\s+)?function\s+(\w+)\s*\(|\b(\w+)\s*=\s*(?:async\s*)?(?:function\s*)?\([^)]*\)\s*(?:=>)?\s*\{")
MUSTER = re.compile(r"\bknopfAktion\(|\blaeuftZeigen\(")

# Kein Vorgang mit Knopf, der drehen könnte (Grund je Eintrag).
AUSNAHMEN = {
    ("addin_info.js", "laden"): "Zustand im Kopf des Bereichs „Info“ der Aufgabenbereiche (eigenständige Seiten ohne common.js), kein Knopf",
    ("senden_optionen.js", "start"): "Statuszeile des Aufgabenbereichs in Outlook (eigenständige Seite ohne common.js), kein Knopf",
    ("senden_optionen.js", "anmelden"): "Statuszeile des Aufgabenbereichs in Outlook (eigenständige Seite ohne common.js); der Knopf ist währenddessen ausgeblendet",
    ("log.html", "connect"): "Zustand der Live-Verbindung (Punkt neben dem Titel), kein Knopf",
    ("log.html", "onerror"): "Zustand der Live-Verbindung (Punkt neben dem Titel), kein Knopf",
    ("log.html", "wiederverbinden"): "Zustand der Live-Verbindung nach Neustart, kein Knopf",
    ("smime.html", "_hubOrderText"): "reiner Textbaustein; den Pfeil setzt _renderHubOrder (siehe test_bestellanzeige_dreht)",
}
# Der Text erscheint ohne drehenden Pfeil. Soll leer bleiben: jeder Eintrag hier ist ein Befund.
OHNE_PFEIL: dict[tuple[str, str], str] = {}


def _dateien():
    yield from sorted((WEB / "templates").glob("*.html"))
    yield from sorted((WEB / "static").glob("*.js"))


def _treffer(text: str, name: str):
    """(Datei, Funktion, Zeile, Text, hat_muster) je Laufzustand-Literal."""
    zeilen = text.splitlines()
    funktionen = [(m.start(), m.group(1) or m.group(2)) for m in FUNKTION.finditer(text)]
    for m in LAUF.finditer(text):
        z = text.count("\n", 0, m.start()) + 1
        if zeilen[z - 1].lstrip().startswith(("//", "*", "/*", "<!--", "{#")):
            continue
        davor = [(s, n) for s, n in funktionen if s < m.start()]
        if not davor:
            continue                                   # kein Skript-Kontext (Fließtext der Vorlage)
        start, fn = davor[-1]
        nach = [s for s, _ in funktionen if s > m.start()]
        rumpf = text[start:(nach[0] if nach else len(text))]
        yield name, fn, z, m.group("t").strip()[:60], bool(MUSTER.search(rumpf))


def _alle():
    for p in _dateien():
        yield from _treffer(p.read_text(encoding="utf-8"), p.name)


def _ohne_muster():
    return {(d, f): (z, t) for d, f, z, t, ok in _alle() if not ok}


def test_laufzustand_nur_ueber_das_lademuster():
    neu = {k: v for k, v in _ohne_muster().items() if k not in AUSNAHMEN and k not in OHNE_PFEIL}
    assert not neu, ("Laufzustand-Text ohne knopfAktion()/laeuftZeigen() in der Funktion — "
                     "Knopf sperren und Pfeil drehen lassen (common.js), oder mit Grund eintragen:\n"
                     + "\n".join(f"  {d}:{z} {f}(): „{t}“" for (d, f), (z, t) in sorted(neu.items())))


def test_eintraege_sind_nicht_veraltet():
    gefunden = _ohne_muster()
    veraltet = [k for k in list(AUSNAHMEN) + list(OHNE_PFEIL) if k not in gefunden]
    assert not veraltet, f"Eintrag ohne Fundstelle (behoben? streichen): {veraltet}"


def test_pruefer_trennt_muster_von_handtext():
    mit = "async function a(){ await knopfAktion(b, 'Prüfe…', () => 1); }"
    ohne = "async function a(){ el.textContent = 'Verbinde…'; }"
    assert [t[4] for t in _treffer(mit, "x")] == [True]
    assert [t[4] for t in _treffer(ohne, "x")] == [False]
    assert not list(_treffer("function a(){ x = 'läuft · gesund'; }", "x"))      # Zustand, kein Vorgang
    assert not list(_treffer("function a(){ x = 'Abrechnung läuft über den Vertrag'; }", "x"))


def test_gegenprobe_ohne_muster_wird_rot(monkeypatch):
    """Nimmt man einer echten Funktion das Muster, fällt sie auf."""
    quelle = (WEB / "templates" / "setup.html").read_text(encoding="utf-8")
    assert "return knopfAktion(klickKnopf(), '', async () => {\n    const url = feldWert('kv-arm-paste-url');" in quelle
    mutiert = quelle.replace("return knopfAktion(klickKnopf(), '', async () => {\n    const url = feldWert('kv-arm-paste-url');",
                             "return (async () => {\n    const url = feldWert('kv-arm-paste-url');")
    assert mutiert != quelle
    gefunden = {(f) for d, f, z, t, ok in _treffer(mutiert, "setup.html") if not ok}
    assert "submitArmPaste" in gefunden
    assert "submitArmPaste" not in {f for d, f, z, t, ok in _treffer(quelle, "setup.html") if not ok}


def test_bestellanzeige_dreht():
    """Gegenstück zur Ausnahme _hubOrderText: _renderHubOrder setzt den Pfeil für laufende Bestellungen."""
    q = (WEB / "templates" / "smime.html").read_text(encoding="utf-8")
    kopf = q.index("function _renderHubOrder")
    rumpf = q[kopf:q.index("\n}\n", kopf)]
    assert "laeuftZeigen(" in rumpf and "zustand === 'laeuft'" in rumpf


def test_ohne_pfeil_bleibt_leer():
    assert not OHNE_PFEIL, "Text ohne drehenden Pfeil lässt sich nicht dulden — Muster nutzen: " + str(list(OHNE_PFEIL))


def test_meldungen_heben_das_ausblenden_der_ladeanzeige_auf():
    """Die Ladeanzeige blendet ihr Element mit [hidden] aus (laeuftZeigen(el, null)); eine Meldung,
    die danach im selben Element erscheint, muss es wieder einblenden — [hidden] schlägt style.display."""
    base = (WEB / "templates" / "base.html").read_text(encoding="utf-8")
    alert = base[base.index("function showAlert"):base.index("function hideAlert")]
    assert "el.hidden=false" in alert
    verbinden = (WEB / "templates" / "settings_connect.html").read_text(encoding="utf-8")
    msg = verbinden[verbinden.index("function _hubMsg"):verbinden.index("const HUB_DEFAULT_BASE")]
    assert "el.hidden=false" in msg


def test_hubanbindung_sperrt_den_knopf_auch_nach_der_zustimmung():
    """zustimmungDann ruft den Rückruf erst nach dem Dialog; der Aufruf von knopfAktion außen ist dann
    längst beendet, die Registrierung braucht ihre eigene Sperre samt Pfeil am Knopf."""
    t = (WEB / "templates" / "settings_connect.html").read_text(encoding="utf-8")
    k = t[t.index("async function hubConnect"):t.index("async function _doHubConnect")]
    assert "knopfAktion(knopf, '', _doHubConnect)" in k


def test_ausgestelltes_zertifikat_zeigt_waehrend_des_einspielens_nur_den_pfeil():
    t = (WEB / "templates" / "smime.html").read_text(encoding="utf-8")
    assert "['Zertifikat ausgestellt — wird eingespielt.', 'ok']" in t
    assert "✓ Zertifikat ausgestellt — wird eingespielt" not in t
