"""Der Schalter „Erweiterte Einstellungen" — eine Fassung, ein Ort.

`_initAdv` und `_toggleAdv` stehen nur in common.js. Wortgleiche Kopien in
mehreren Vorlagen sind ebenso viele Stellen, an denen eine Änderung vergessen
werden kann.
"""
import re
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
VORLAGEN = WURZEL / "app" / "webui" / "templates"
COMMON = WURZEL / "app" / "webui" / "static" / "common.js"


def _vorlagen():
    return sorted(VORLAGEN.glob("*.html"))


def test_die_funktionen_stehen_nur_in_common_js():
    """⚠️ Die Prüfung, die den Rückfall verhindert.

    Eine Kopie in einer Vorlage überschreibt stillschweigend die gemeinsame
    Fassung — die Seite verhält sich dann anders als alle übrigen, ohne dass
    irgendwo ein Fehler erscheint.
    """
    js = COMMON.read_text("utf-8")
    for fn in ("_initAdv", "_toggleAdv"):
        assert f"function {fn}(" in js, (
            f"{fn} fehlt in common.js — dann greift jede Vorlage wieder zur "
            f"eigenen Kopie.")
    kopien = []
    for p in _vorlagen():
        q = p.read_text("utf-8")
        for fn in ("_initAdv", "_toggleAdv"):
            if re.search(r"function\s+" + fn + r"\s*\(", q):
                kopien.append(f"{p.name}: {fn}")
    assert not kopien, ("Eigene Fassung statt der aus common.js: "
                        + ", ".join(kopien))


def test_der_schalter_steht_ueber_der_karte_die_er_steuert():
    """Die Begruendung ist wichtiger als die Regel.

    Im Kopf der Karte: fuer den Betrachter unbrauchbar — derselbe Schalter
    mal oben, mal mitten drin.

    Immer ueber der ERSTEN Karte: auf `settings.html` falsch, dort steuert er
    die ZWEITE Karte (`#benachrichtigungen`), und ein Schalter ueber einer
    Karte, mit der er nichts zu tun hat, ist eine falsche Faehrte.

    Deshalb: ueber der Karte, die er steuert. Auf Signatur und S/MIME ist das
    die erste, auf Zugangsdaten die zweite.
    """
    # ⚠️ Der Anker ist das VOLLSTAENDIGE Karten-Tag, nicht nur die id.
    # Ein Anker auf `id="benachrichtigungen"` liegt INNERHALB des Tags, also
    # stuende `<div class="settings-card"` zwangslaeufig davor und die
    # Pruefung wuerde einen Fehler melden, den es nicht gibt.
    FAELLE = [
        ("settings.html", "benachrichtigungen",
         '<div class="settings-card" id="benachrichtigungen">'),
        ("settings_signature.html", "sig", '<div class="settings-card">'),
        ("settings_smime.html", "smime", '<div class="settings-card" id="auto-enroll-card">'),
    ]
    for name, kennung, karten_anker in FAELLE:
        q = (VORLAGEN / name).read_text("utf-8")
        einbindung = q.find("_erweitert_schalter.html")
        assert einbindung > 0, f"{name}: kein Schalter ueber den Baustein"
        assert f'adv_id = "{kennung}"' in q, f"{name}: falscher Bereichsname"
        karte = q.find(karten_anker)
        assert karte > 0, f"{name}: gesteuerte Karte nicht gefunden"
        assert einbindung < karte, (
            f"{name}: Der Schalter steht nicht ueber der Karte, die er steuert.")
        # ... und nicht IN ihr: zwischen Schalter und Kartenanfang darf kein
        # oeffnendes Karten-Tag liegen, sonst sitzt er wieder drin.
        assert '<div class="settings-card"' not in q[einbindung:karte], (
            f"{name}: Zwischen Schalter und gesteuerter Karte beginnt eine "
            f"andere Karte — er wirkt dann wie deren Einstellung.")
        assert 'id="adv-cb-' not in q, (
            f"{name}: eigenes Schalter-Markup neben dem Baustein — dann steht "
            f"die Beschriftung zweimal da und nur eine wirkt.")


@pytest.mark.parametrize("kennung", ["sig", "smime"])
def test_bereiche_haengen_am_schalter(kennung):
    """Ein Schalter ohne zugehörige Bereiche schaltet nichts.

    Gemessen im Browser: 5 Bereiche auf der Signatur-Seite, 8 auf der
    S/MIME-Seite erscheinen nach dem Klick.
    """
    name = {"sig": "settings_signature.html", "smime": "settings_smime.html"}[kennung]
    q = (VORLAGEN / name).read_text("utf-8")
    treffer = len(re.findall(r'data-adv="' + kennung + r'"', q))
    assert treffer >= 3, (
        f"{name}: nur {treffer} Bereiche mit data-adv=\"{kennung}\" — "
        f"der Schalter hätte kaum eine Wirkung.")
