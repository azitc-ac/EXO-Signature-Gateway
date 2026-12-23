"""Klartext im Statusfenster der Postfächer und der gemeinsame Satz der Ankündigung, ohne Browser."""
import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
VORLAGEN = WURZEL / "app/webui/templates"


def test_klartext_trifft_die_befunde_der_pruefung():
    """Ändert die Prüfung einen Kurzbefund, stünde sonst wieder das Fachkürzel im Fenster, ohne dass es auffällt."""
    quelle = (WURZEL / "app/health_check.py").read_text("utf-8")
    html = (VORLAGEN / "mailboxes.html").read_text("utf-8")
    tabelle = re.search(r"^var _BEFUND_KLARTEXT = \{(.*?)^\};", html, re.M | re.S).group(1)
    schluessel = re.findall(r"^  '([^']+)':", tabelle, re.M)
    assert len(schluessel) >= 8
    assert not [k for k in schluessel if f'"{k}"' not in quelle]


def test_jeder_anzeigezustand_hat_eine_farbe_hell_und_dunkel():
    html = (VORLAGEN / "mailboxes.html").read_text("utf-8")
    zustaende = re.findall(r"(\w+):", re.search(r"var _STATUS_TEXT = \{([^}]*)\}", html).group(1))
    for z in zustaende:
        regel = re.findall(r'(\[data-theme="dark"\] )?\.befund\[data-befund="' + z + r'"\]', html)
        assert "" in regel and any(regel), f"{z}: helle und dunkle Regel nötig"


def test_ankuendigung_kommt_ueberall_aus_einem_baustein():
    for seite, zahl in (("self.html", 1), ("abwesenheit.html", 2)):
        html = (VORLAGEN / seite).read_text("utf-8")
        assert html.count("{{ ankuendigung_satz(") == zahl, seite
        assert "Anzahl bzw. Tage" not in html and "Anzahl / Tage" not in html
