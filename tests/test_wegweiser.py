"""Wegweiser in der Oberfläche („Einstellungen → Betrieb → Wartungsmodus“) führen
dorthin, wo sie hinzeigen.

Reiter werden umbenannt und Abschnitte wandern; Texte, die auf sie zeigen, ändern
sich dabei nicht mit. Geprüft wird jeder Weg, der mit „Einstellungen“ oder einem Reiter
der Einstellungen beginnt:

* das Glied nach „Einstellungen“ ist ein Reiter — oder ein Abschnitt der Startseite
  „Allgemein“, die unter „Einstellungen“ ohne Reiterwahl erscheint;
* das Glied nach einem Reiter ist eine Überschrift auf dessen Seite (Abschnittstitel,
  h2–h4, summary, legend) oder der Schalter „Erweitert“, wo die Seite ihn hat.
"""
import html
import re
from pathlib import Path

import setup_schritte

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"

REITER = {}
for _m in re.finditer(r'href="(/[^"]*)"[^>]*>(.*?)</a>',
                      (VORLAGEN / "_nav_einstellungen.html").read_text("utf-8"), re.S):
    # Beschriftung bis zum ersten Tag — „DMARC <span>PREVIEW</span>“ heißt „DMARC“.
    REITER[" ".join(html.unescape(_m.group(2).split("<", 1)[0]).split())] = _m.group(1)

SEITE = {"/settings": "settings.html", "/settings/signature": "settings_signature.html",
         "/settings/smime": "settings_smime.html", "/settings/connect": "settings_connect.html",
         "/settings/routing": "settings_routing.html", "/settings/exchange-lokal": "exchange_lokal.html",
         "/settings/betrieb": "betrieb.html", "/setup": "setup.html"}

# Wege, die nicht in diese Oberfläche führen — mit Grund.
FREMD = {
    "Einstellungen → Integrierte Apps": "Microsoft 365 Admin Center, nicht das Gateway",
}

_PFEIL = r"\s*(?:→|&rarr;)\s*"
_ANFANG = r"(?:Einstellungen|Erweitert|Einrichtung|Betrieb|Mailfluss|Update & Backup)"
_WEG = re.compile(_ANFANG + r"(?:" + _PFEIL + r"[^→\n]{1,60}?)+"
                  r"(?=\s*(?:[.,;:)\"'`]|$|\n| \(| –| —| führt| ihn | eingerichtet| -->))")


def _text(s: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def _mit_teilen(vorlage: str) -> str:
    """Die Vorlage samt eingebundener Teilvorlagen — mehrere Karten stehen in eigenen Dateien."""
    t = (VORLAGEN / vorlage).read_text("utf-8")
    return t + "".join(_mit_teilen(n) for n in re.findall(r'include "(_(?:karte|betrieb|mailfluss)_\w+\.html)"', t))


def _ueberschriften(vorlage: str) -> list[str]:
    t = _mit_teilen(vorlage)
    fest = list(setup_schritte.TITEL.values()) if vorlage == "setup.html" else []   # Titel der Schritte: eine Quelle
    roh = re.findall(r'(?:class="step-title"[^>]*>|<h[234][^>]*>|<summary[^>]*>|<legend[^>]*>)'
                     r'(.*?)</(?:span|h[234]|summary|legend)>', t, re.S)
    out = [_text(re.sub(r"\{[{%#].*?[}%#]\}", "", x)) for x in roh]
    if "_erweitert_schalter.html" in t:
        out.append("Erweitert")
    return fest + [u for u in out if u]


def wege(text: str) -> list[str]:
    return [" → ".join(g.strip() for g in re.split(_PFEIL, m.group(0)))
            for m in _WEG.finditer(_text(text))]


def _passt(glied: str, ueberschriften: list[str], vorlage: str = "") -> bool:
    m = re.fullmatch(r"Schritt (\d+)", glied)           # „Schritt 4“: die Seite hat ihn
    if m and vorlage:
        return vorlage == "setup.html" and int(m.group(1)) in setup_schritte.nummern("smtp").values()
    return any(glied.startswith(u) or u.startswith(glied) or glied in u for u in ueberschriften)


def pruefe(weg: str) -> str | None:
    """→ Fehlermeldung oder None."""
    if any(weg.startswith(f) for f in FREMD):
        return None
    glieder = weg.split(" → ")
    if glieder[0] != "Einstellungen":
        glieder = ["Einstellungen"] + glieder
    if len(glieder) < 2:
        return None
    reiter = next((r for r in REITER if glieder[1].startswith(r)), None)
    if reiter is None:
        # „Erweitert“ ist nur der Schalter einer Seite, kein Reiter: Was dahinter kommt, fände niemand.
        if not (glieder[1] == "Erweitert" and len(glieder) > 2) and _passt(glieder[1], _ueberschriften("settings.html")):
            return None
        return f"„{glieder[1]}“ ist weder Reiter ({', '.join(REITER)}) noch Abschnitt unter Allgemein"
    seite = SEITE[REITER[reiter]]
    if len(glieder) > 2 and not _passt(glieder[2], _ueberschriften(seite), seite):
        return f"„{glieder[2]}“ ist keine Überschrift unter {reiter}"
    return None


def test_alle_reiter_erkannt():
    assert {"Allgemein", "Signatur", "S/MIME", "Mailfluss", "Exchange lokal",
            "Lizenz & Konto", "Betrieb", "Einrichtung"} <= set(REITER), REITER
    assert set(REITER.values()) <= set(SEITE), "neue Seite ohne Vorlage in SEITE"


def test_wegweiser_fuehren_zum_ziel():
    fehler = []
    for v in sorted(VORLAGEN.glob("*.html")):
        # Kommentarzeilen im Skript liest kein Betreiber; geprüft wird, was er sieht.
        quelle = re.sub(r"(?m)^[ \t]*//.*$", "", v.read_text("utf-8"))
        for weg in wege(quelle):
            grund = pruefe(weg)
            if grund:
                fehler.append(f"{v.name}: {weg} — {grund}")
    assert not fehler, "\n".join(fehler)


def test_gegenprobe():
    assert pruefe("Einstellungen → Erweitert → Gateway aktualisieren")
    assert pruefe("Einstellungen → Outlook Add-in")
    assert pruefe("Einstellungen → Betrieb → Gibt es nicht")
    assert pruefe("Einstellungen → Betrieb → Gateway aktualisieren") is None
    assert pruefe("Einstellungen → Mailfluss → Hosts-Einträge") is None
    assert pruefe("Einrichtung → Schritt 4") is None
    assert pruefe("Einrichtung → Schritt 99")
    assert pruefe("Einstellungen → Integrierte Apps") is None
    assert wege("unter <a>Einstellungen → Betrieb → Wartungsmodus</a>.") == \
        ["Einstellungen → Betrieb → Wartungsmodus"]
