"""Das Protokoll bricht Zeilen standardmäßig nie um — auch nicht auf schmalen Bildschirmen. Lange
Zeilen rollen seitlich im Kasten. Umbrechen gibt es nur auf Wunsch: Knopf „Umbrechen“ im Protokoll,
die Wahl bleibt im Browser."""
import re
from pathlib import Path

WURZEL = Path(__file__).parent.parent
CSS = re.sub(r"/\*.*?\*/", "", (WURZEL / "app/webui/static/style.css").read_text(encoding="utf-8"), flags=re.S)
LOG = (WURZEL / "app/webui/templates/log.html").read_text(encoding="utf-8")


def _regeln():
    return [(m.group(1).strip(), m.group(2)) for m in re.finditer(r"([^{}]*\.log-pre[^{},]*)\{([^{}]*)\}", CSS)]


def test_umbruch_nur_auf_wunsch():
    regeln = _regeln()
    assert any(sel == ".log-pre" and "white-space: pre;" in r for sel, r in regeln), "Grundregel white-space: pre fehlt"
    for sel, rumpf in regeln:
        if re.search(r"white-space:\s*pre-wrap|overflow-wrap:\s*anywhere|word-break:\s*break", rumpf):
            assert sel == '.log-pre[data-umbruch="1"]', (sel, rumpf)    # nie ohne den Wunsch, nie per Media-Query
    assert "@media" not in CSS[CSS.index(".log-pre {"):CSS.index('.log-pre[data-umbruch="1"]')]


def test_knopf_hat_gegenstueck_und_vorgabe_ist_aus():
    assert 'id="btnUmbruch"' in LOG and "function toggleUmbruch()" in LOG
    assert "auswahlLesen('log_umbruch') === '1'" in LOG            # ohne gemerkte Wahl: aus
    assert "auswahlMerken('log_umbruch'" in LOG
