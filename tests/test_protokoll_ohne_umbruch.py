"""Das Protokoll bricht Zeilen nie um — auch nicht auf schmalen Bildschirmen. Lange Zeilen
rollen seitlich im Kasten; Umbrüche machen das Protokoll unübersichtlich."""
import re
from pathlib import Path

CSS = (Path(__file__).parent.parent / "app/webui/static/style.css").read_text(encoding="utf-8")


def _regeln():
    return [(m.group(1).strip(), m.group(2)) for m in re.finditer(r"([^{}]*\.log-pre[^{},]*)\{([^{}]*)\}", CSS)]


def test_log_pre_bricht_nirgends_um():
    regeln = _regeln()
    assert any("white-space: pre;" in r for _, r in regeln), "Grundregel white-space: pre fehlt"
    for sel, rumpf in regeln:
        assert not re.search(r"white-space:\s*pre-wrap|overflow-wrap:\s*anywhere|word-break:\s*break", rumpf), (sel, rumpf)
