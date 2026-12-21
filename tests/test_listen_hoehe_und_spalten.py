"""Zwei Darstellungsregeln der S/MIME-Seite für schmale Bildschirme.

1. Die Liste der Portal-Nachrichten hat eine Höchsthöhe mit Rollbalken. Ohne sie wächst die
   Karte mit jeder aufgelaufenen Nachricht ohne Ende.
2. Die E-Mail-Spalte der Empfänger-Zertifikate bricht nicht zeichenweise um: Die globale Regel
   `code { overflow-wrap: anywhere }` macht die Mindestbreite der Spalte sonst winzig, sobald
   die Aktionsspalte Platz braucht.
"""
import re
from pathlib import Path

SEITE = (Path(__file__).resolve().parent.parent / "app/webui/templates/smime.html").read_text(encoding="utf-8")


def test_portal_liste_hat_hoechsthoehe_und_rollbalken():
    m = re.search(r'<div id="portal-msg-wrap" style="([^"]*)"', SEITE)
    assert m, "Umschlag der Portal-Liste nicht gefunden"
    stil = m.group(1)
    assert re.search(r"max-height:\s*\d+px", stil), stil
    assert re.search(r"overflow:\s*auto", stil), stil


def test_empfaenger_zertifikat_email_bricht_nicht_zeichenweise_um():
    m = re.search(r'<td style="([^"]*)"><code style="([^"]*)">\{\{ c\.email \}\}</code></td>', SEITE)
    assert m, "E-Mail-Zelle der Empfänger-Zertifikate nicht gefunden"
    assert "white-space:nowrap" in m.group(1)
    assert "overflow-wrap:normal" in m.group(2)
