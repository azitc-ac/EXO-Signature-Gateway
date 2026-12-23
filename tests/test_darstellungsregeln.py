"""Kleine Darstellungsregeln: Abschlussseiten der Anmeldung folgen dem Dunkelmodus, `#enc` bricht nicht um,
Hinweise mit „Mehr dazu“-Link passen in die zwei Zeilen."""
import re
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app" / "webui"


@pytest.fixture
def client():
    from starlette.testclient import TestClient
    from webui import app as wa
    with TestClient(wa.app) as c:
        yield c


@pytest.mark.parametrize("pfad", ["/addin/auth-complete", "/addin/auth-complete-teams"])
def test_anmeldung_abgeschlossen_kennt_den_dunkelmodus(client, pfad):
    html = client.get(pfad).text
    assert "/static/addin_thema.js" in html and "/static/office_thema.js" in html
    assert re.search(r"data-theme=dark\] body\{background:#", html), "dunkler Grund fehlt"
    assert html.index("office_thema.js") < html.index("addin_thema.js"), "office_thema.js muss davor stehen"


def test_enc_trigger_bricht_nicht_um():
    t = (APP / "templates" / "settings_smime.html").read_text(encoding="utf-8")
    m = re.search(r"<code[^>]*>\{\{ s\.ENC_TRIGGER or '#enc' \}\}</code> an ausschließlich interne", t)
    assert m and "white-space:nowrap" in m.group(0)


def test_graph_eingang_hinweis_hat_keinen_abgeschnittenen_link():
    t = (APP / "templates" / "_mailfluss_zustellwege.html").read_text(encoding="utf-8")
    i = t.index("Grenzen des Graph-Wegs:")
    text = re.sub(r"<[^>]*>", "", t[i:t.index("</p>", i)])
    assert len(text.strip()) < 230, "so lang, dass die Zwei-Zeilen-Kürzung den Link abschneidet"
