"""Alle Seiten der Add-ins verwenden dasselbe Blau für den Hauptknopf: das des Gateways (#0078d4, Hover #106ebe)."""
import pathlib, re

APP = pathlib.Path(__file__).resolve().parent.parent / "app/webui"
BLAU, HOVER = "#0078d4", "#106ebe"


def _text(rel):
    return (APP / rel).read_text(encoding="utf-8")


def test_gateway_blau_in_der_verwaltung():
    assert re.search(r"\.btn\.primary\s*\{\s*background:\s*" + BLAU, _text("static/style.css"))
    assert re.search(r"\.btn\.primary:hover\s*\{\s*background:\s*" + HOVER, _text("static/style.css"))


def test_aktionsseite_nutzt_dasselbe_blau():
    t = _text("templates/addin_compose.html")
    assert re.search(r"\.btn-primary\s*\{\s*background:\s*" + BLAU, t)
    assert re.search(r"\.btn-primary:hover[^{]*\{\s*background:\s*" + HOVER, t)


def test_meine_signatur_nutzt_dasselbe_blau_hell_und_dunkel():
    t = _text("templates/self.html")
    assert t.count("--knopf: " + BLAU + ";") == 2, "hell UND dunkel"
    assert "#2563eb" not in t
    assert re.search(r"\.btn:hover:not\(:disabled\)\s*\{\s*background:\s*" + HOVER, t)
