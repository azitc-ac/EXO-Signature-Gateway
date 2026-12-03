"""Jedes Eingabefeld ist über eine Beschriftung erreichbar (Klicktest 03.12.2026, M5/M24).

Felder ließen sich weder über ihre sichtbare Beschriftung ansprechen (Bildschirm-
leser, Klicktest-Werkzeuge) noch eindeutig zuordnen: Auf der Erststart-Seite
standen „Kennwort der Weboberfläche“ und „Hostname“ in drei Formularen, ohne
Verknüpfung. Zählung vorher: 83 von 420 Feldern in den Vorlagen.

Erlaubt: <label for="id">, ein umschließendes <label>, aria-label(ledby) oder
title. Das Relay prüft dasselbe (test_jedes_feld_hat_eine_beschriftung).
"""
import re
from html.parser import HTMLParser
from pathlib import Path

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
OHNE = {"hidden", "button", "submit", "reset", "image"}


class _Felder(HTMLParser):
    def __init__(self):
        super().__init__()
        self.felder, self.fors, self.ids, self._label = [], set(), [], 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.append(a["id"])
        if tag == "label":
            self._label += 1
            if a.get("for"):
                self.fors.add(a["for"])
        if tag in ("input", "select", "textarea") and (a.get("type") or "").lower() not in OHNE:
            benannt = bool(a.get("aria-label") or a.get("aria-labelledby") or a.get("title"))
            self.felder.append((a.get("id"), benannt or self._label > 0, self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag == "label":
            self._label = max(0, self._label - 1)


def _ohne_beschriftung(html: str) -> list[str]:
    p = _Felder()
    p.feed(html)
    return [f"{i}:{z}" for i, ok, z in p.felder if not ok and not (i and i in p.fors)]


def test_vorlagen():
    fehlend = {}
    for datei in sorted(VORLAGEN.glob("*.html")):
        text = re.sub(r"\{[%#].*?[%#]\}", "", datei.read_text(encoding="utf-8"), flags=re.S)
        text = re.sub(r"\{\{.*?\}\}", "X", text, flags=re.S)
        f = _ohne_beschriftung(text)
        if f:
            fehlend[datei.name] = f
    assert not fehlend, fehlend


def test_erststart_seite():
    import main
    seiten = [main._setup_page().decode("utf-8"),
              main._setup_page(dns01_block=main._dns01_record_block("_acme-challenge.x", "w")).decode("utf-8"),
              main._setup_page(dns01_block=main._dns01_pending_block()).decode("utf-8")]
    for html in seiten:
        assert not _ohne_beschriftung(html)
        p = _Felder()
        p.feed(html)
        doppelt = {i for i in p.ids if p.ids.count(i) > 1}
        assert not doppelt, doppelt                     # Verknüpfung eindeutig
