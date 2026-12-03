"""Verweise „Schritt N (Titel)“ im Einrichtungsassistenten passen zur Nummer auf
der Karte.

Anlass (Klicktest 03.12.2026): Karte 6 sagte „Erst Schritt 3 (Entra-Login)
abschließen“ — Entra-Login ist Schritt 4, seit „Modus & Funktionen“ als
Schritt 3 dazukam. Fünf solche Verweise waren veraltet, einer nannte
„Schritt 2.1“, den es nicht gibt. Feste Nummern im Fließtext driften bei jeder
neuen Karte; dieser Test bindet jede Nummer an den Kartentitel.
"""
import re
from pathlib import Path

SETUP = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates" / "setup.html"


def _karten(text: str) -> dict[str, str]:
    """Nummer → Titel der nummerierten Karten (Abzeichen mit Ziffer)."""
    return dict(re.findall(
        r'<span class="step-badge">(\d+)</span>\s*<span class="step-title">([^<]+)</span>', text))


def _sichtbar(text: str) -> str:
    text = re.sub(r"\{#.*?#\}", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return "\n".join(z for z in text.splitlines() if not z.strip().startswith("//"))


def test_karten_gefunden():
    karten = _karten(SETUP.read_text(encoding="utf-8"))
    assert len(karten) >= 7 and karten["4"] == "Entra-Login", karten


def test_jeder_schrittverweis_nennt_den_passenden_titel():
    text = SETUP.read_text(encoding="utf-8")
    karten = {n: t.replace("&amp;", "&") for n, t in _karten(text).items()}
    fehler = []
    for m in re.finditer(r"Schritt\s+(\d+(?:\.\d+)?)(\s*\(([^)]*)\))?", _sichtbar(text)):
        nr, titel = m.group(1), (m.group(3) or "").replace("&amp;", "&")
        if nr not in karten:
            fehler.append(f"{m.group(0)!r}: keine Karte {nr}")
        elif titel != karten[nr]:
            fehler.append(f"{m.group(0)!r}: Karte {nr} heißt „{karten[nr]}“")
    assert not fehler, "\n".join(fehler)


def test_verweise_anderer_seiten_auf_den_assistenten():
    """Andere Seiten verweisen als „Einrichtung → Schritt N (Titel)“ — auch hier
    muss die Nummer zur Karte passen (Erweitert nannte „Schritt 3“ für die App-ID)."""
    karten = {n: t.replace("&amp;", "&") for n, t in _karten(SETUP.read_text(encoding="utf-8")).items()}
    fehler = []
    for datei in SETUP.parent.glob("*.html"):
        text = _sichtbar(datei.read_text(encoding="utf-8"))
        for m in re.finditer(r"(?:Einrichtung|Einrichtungs-?[Aa]ssistent\w*)[^.<]{0,20}?Schritt\s+(\d+)"
                             r"(\s*\(([^)]*)\))?", text):
            if karten.get(m.group(1)) != (m.group(3) or "").replace("&amp;", "&"):
                fehler.append(f"{datei.name}: {m.group(0)!r}")
        for m in re.finditer(r"Schritt\s+(\d+)[^.<]{0,5}im Einrichtungs", text):
            fehler.append(f"{datei.name}: {m.group(0)!r} (Titel fehlt)")
    assert not fehler, "\n".join(fehler)
