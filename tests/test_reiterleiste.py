"""Die Reiterleiste rollt — und man sieht es.

Die Leiste braucht mit acht Reitern rund 1095px, sichtbar sind auf üblichen
Bildschirmen (Windows/Edge) etwa 912px — der letzte Reiter wäre rechts
abgeschnitten. Deshalb ist die Relay-Seite so breit wie ihre Geschwister (kein
`weit`), und die Leiste zeigt mit einem Verlauf an, dass es seitlich
weitergeht (`data-rollen`, gesetzt in common.js, gezeichnet in style.css).

WAS DIESER TEST PRÜFT — und was nicht
--------------------------------------
Er prüft die Klasse Fehler, die ohne Browser sichtbar ist: dass JavaScript und
CSS über dieselben Zustände reden. Setzt das Skript einen vierten Wert, den
keine Regel kennt, bleibt der Verlauf einfach aus — kein Fehler, keine Meldung,
nur eine Leiste, die wieder wie abgeschnitten aussieht.

Er prüft NICHT, ob der Verlauf gut aussieht. Das lässt sich nur im Browser
beurteilen, nicht hier.
"""
import re
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
VORLAGEN = WURZEL / "app" / "webui" / "templates"
STATIK = WURZEL / "app" / "webui" / "static"

BASE = (VORLAGEN / "base.html").read_text("utf-8")
COMMON = (STATIK / "common.js").read_text("utf-8")
STYLE = (STATIK / "style.css").read_text("utf-8")


def _zustaende_aus_js() -> set[str]:
    """Die Werte, die `_leistenRollhinweis()` in `data-rollen` schreiben kann."""
    block = COMMON[COMMON.index("function _leistenRollhinweis"):]
    block = block[:block.index("}")]
    return set(re.findall(r"'([a-zäöü]+)'", block))


def test_js_und_css_kennen_dieselben_zustaende():
    js = _zustaende_aus_js()
    css = set(re.findall(r'\.nav-sub-tabs\[data-rollen="([a-zäöü]+)"\]', STYLE))

    assert js, "Kein Zustand im Skript gefunden — der Test greift ins Leere."
    # 'nein' ist der Ruhezustand und braucht bewusst keine Regel: keine Maske.
    ohne_regel = js - css - {"nein"}
    assert not ohne_regel, (
        f"Das Skript setzt data-rollen={ohne_regel}, aber style.css kennt nur "
        f"{sorted(css)}. Der Verlauf bliebe aus — ohne Fehlermeldung, die Leiste "
        "sähe wieder abgeschnitten aus.")

    verwaist = css - js
    assert not verwaist, (
        f"style.css zeichnet einen Verlauf für {verwaist}, aber das Skript setzt "
        "diesen Wert nie. Tote Regel oder umbenannter Zustand.")


def test_ruhezustand_bekommt_keine_maske():
    """Ohne Überstand kein Verlauf — sonst sähe eine passende Leiste beschnitten aus."""
    assert '[data-rollen="nein"]' not in STYLE
    assert "'nein'" in COMMON, "Der Ruhezustand muss gesetzt werden, nicht weggelassen"


def test_maske_statt_farbkasten():
    """⚠️ Der Verlauf darf keine Hintergrundfarbe brauchen.

    Ein überlagerter Kasten mit `background: #f4f6f9` wäre eine zweite Stelle,
    die bei jeder Themenänderung mitzupflegen ist — und im Dunkelmodus als
    heller Streifen stehen bliebe. `mask-image` blendet aus, statt zu übermalen,
    und ist damit von selbst richtig.
    """
    for zustand in ("rechts", "links", "beides"):
        regel = re.search(rf'\.nav-sub-tabs\[data-rollen="{zustand}"\]\s*\{{(.*?)\}}',
                          STYLE, re.S)
        assert regel, f"keine Regel für {zustand}"
        inhalt = regel.group(1)
        assert "mask-image" in inhalt, f"{zustand}: kein mask-image"
        assert "background" not in inhalt, (
            f"{zustand} übermalt mit einer Hintergrundfarbe statt auszublenden — "
            "im Dunkelmodus bliebe ein heller Streifen stehen.")


def test_webkit_praefix_ist_dabei():
    """Ohne Präfix zeigt Safari (und älteres Edge) keinen Verlauf."""
    for zustand in ("rechts", "links", "beides"):
        regel = re.search(rf'\.nav-sub-tabs\[data-rollen="{zustand}"\]\s*\{{(.*?)\}}',
                          STYLE, re.S).group(1)
        assert "-webkit-mask-image" in regel, zustand


# relay.html nicht: Die Seite steht als eigener Punkt in der Navigation, nicht in der Reiterleiste, und ihre
# Gerätetabelle braucht wie das Dashboard des EXO SMTP Relay die volle Breite.
@pytest.mark.parametrize("vorlage", ["settings_routing.html"])
def test_einstellungsseiten_sind_gleich_breit(vorlage):
    """⚠️ Alle Einstellungsseiten sind gleich breit.

    Eine Seite mit `weit` (1600px statt 960px) fiele aus der Reihe — auffällig
    beim Reiterwechsel, und sie verdeckte, dass die Leiste zu breit ist.

    Die Tabellen darin rollen in ihrem eigenen Bereich; sie brauchen die
    Sonderbreite nicht.
    """
    text = (VORLAGEN / vorlage).read_text("utf-8")
    assert "main_klasse" not in text, (
        f"{vorlage} setzt eine eigene Hauptbreite und fällt damit aus der Reihe "
        "der Einstellungsseiten.")


def test_relay_tabellen_nutzen_den_gemeinsamen_rollbereich():
    """Nicht neu implementieren, was es gibt — `.tabellen-rollbereich` ist da."""
    # Die vier Ranglisten stehen in der Teilvorlage für die Übersicht, der Rest auf der Relay-Seite.
    text = "".join((VORLAGEN / n).read_text("utf-8") for n in ("relay.html", "_relay_statistik.html"))
    # Elf Tabellen: Sende-Identitäten (v1.9), Geräte, Abgewiesen, Top-Geräte
    # (v1.9.19), Top-Identitäten (v1.9.5), Top-Absender, Top-Empfänger (v1.8.113),
    # das Relay-Protokoll (v1.8.114), die zwei Routing-Tabellen (v1.9.42:
    # Weiterleitungsziele + Domäne→Ziel) und die Koexistenz-Fluss-Tabelle
    # (v1.9.51: durch das Gateway geroutete Hybrid-Post), dazu deren
    # Einzelvorgänge hinter den anklickbaren Zahlen (v1.9.152), Tenant→Ziel
    # (v1.10.18), DKIM-Schlüssel (v1.10.20).
    # Seit v1.12.18 stehen die sechs Routing-Tabellen (Weiterleitungsziele,
    # Domäne→Ziel, Tenant→Ziel, DKIM, Koexistenz-Fluss + Einzelvorgänge) unter
    # Einstellungen → Mail-Routing (Test darunter).
    assert text.count('class="tabellen-rollbereich"') == 8
    assert "overflow-x:auto" not in text, (
        "Der Rollbereich ist mit Inline-CSS nachgebaut statt die vorhandene "
        "Klasse zu nutzen.")
    # Vier Tabellen tragen zusätzlich den Kompakt-Modifier `stats-eng`
    # (Statistik-Top-Listen, v1.9.22) — die gemeinsame Basisklasse bleibt.
    plain = text.count('class="config-table"')
    eng = text.count('class="config-table stats-eng"')
    assert plain + eng == 8, (
        "Die Tabellen brauchen die gemeinsame Tabellenklasse — sonst fehlen "
        "Rahmen, Zeilentrenner und die Dark-Mode-Abdeckung.")
    assert eng == 4, "Die vier Statistik-Top-Listen tragen den stats-eng-Modifier."


def test_routing_tabellen_nutzen_den_gemeinsamen_rollbereich():
    text = (VORLAGEN / "settings_routing.html").read_text("utf-8")
    assert text.count('class="tabellen-rollbereich"') == 6
    assert text.count('class="config-table"') == 6
    assert "overflow-x:auto" not in text


def test_die_seitenvorlage_hat_keine_kopie_der_funktion_mehr():
    """Pfeile und Rollhinweis stehen EINMAL in common.js; base.html ruft sie nur auf."""
    assert "reiterleistenEinrichten" in BASE and "_leistenPfeile" not in BASE, \
        "die Funktion steht nur in common.js"
    assert "function reiterleistenEinrichten()" in COMMON and "_leistenPfeile" in COMMON
