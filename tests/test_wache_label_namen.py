"""Knöpfe, die eine ganze Karte mit mehreren Abschnitten speichern, tragen ihren Namen selbst.

Die Speicherleiste nennt den Abschnitt vor dem Knopf (`_wacheLabel`). Speichert ein Knopf mehrere Abschnitte einer
Karte, wäre die letzte Überschrift davor irreführend (etwa „Disclaimer“ für alle Bausteine); dann steht der Name
als `data-wache-label` am Knopf."""
from pathlib import Path

import pytest

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"

KNOEPFE = [
    ("settings.html", "notif-dg-btn", "Empfänger und Absender der Benachrichtigungen"),
    ("exchange_lokal.html", "ews-bereich-btn", "Zugriffsbereich"),
    ("settings_smime.html", "smime-signieren-btn", "Signieren &amp; Verschlüsseln"),
    ("settings_smime.html", "smime-portal-btn", "Sicheres E-Mail-Portal"),
    ("settings_smime.html", "key-pw-btn", "Schlüsselpasswort"),
    ("settings_signature.html", "bq-btn", "Quelle der Bausteine"),
]


@pytest.mark.parametrize("datei,knopf,name", KNOEPFE)
def test_knopf_traegt_seinen_namen(datei, knopf, name):
    text = (VORLAGEN / datei).read_text(encoding="utf-8")
    stellen = text.count(f'id="{knopf}"')
    assert stellen >= 1, f"{knopf} fehlt in {datei}"
    assert text.count(f'id="{knopf}" data-wache-label="{name}"') == stellen, \
        f"{knopf} in {datei}: data-wache-label=\"{name}\" fehlt"
