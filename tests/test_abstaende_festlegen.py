"""Add-in-Signatur: Text in Zellen bekommt einen eigenen Absatz ohne Abstände,
damit Outlook beim Antworten die Abstände der Ursprungsmail nicht überträgt."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import signature_engine as se  # noqa: E402

KEIN_ABSTAND = 'margin:0;padding:0;line-height:normal'


def test_text_in_zelle_wird_absatz_ohne_abstand():
    out = se.abstaende_festlegen('<table><tr><td style="x"><a href="t">Tel</a> 1</td></tr></table>')
    assert f'<td style="x"><p style="{KEIN_ABSTAND}"><a href="t">Tel</a> 1</p></td>' in out


def test_innere_zelle_verschachtelt_aeussere_bleibt():
    out = se.abstaende_festlegen('<table><tr><td><table><tr><td>in</td></tr></table></td></tr></table>')
    assert out.count("<p ") == 1 and "<td><table>" in out


def test_platzhalter_und_vorhandene_bloecke_bleiben():
    h = ('<table><tr><td style="line-height:8px">&nbsp;</td><td></td>'
         '<td><p>x</p></td><td><div>y</div></td></tr></table>')
    assert se.abstaende_festlegen(h) == h


def test_zeilenhoehe_der_zelle_geht_auf_den_absatz_ueber():
    out = se.abstaende_festlegen('<td style="font-size:9px;line-height:12px">Text</td>')
    assert 'line-height:12px">Text</p>' in out


def test_idempotent_und_leer():
    h = '<table><tr><td>a</td></tr></table>'
    einmal = se.abstaende_festlegen(h)
    assert se.abstaende_festlegen(einmal) == einmal
    assert se.abstaende_festlegen("") == ""


def test_alle_mitgelieferten_vorlagen_ohne_text_direkt_in_zelle():
    """Nach dem Härten steht in keiner Zelle der Standardvorlagen mehr Text ohne Absatz."""
    import re
    for pfad in (Path(__file__).resolve().parent.parent / "app" / "templates").glob("*.html"):
        out = se.abstaende_festlegen(pfad.read_text(encoding="utf-8"))
        for m in re.finditer(r"<td\b[^>]*>((?:(?!<td\b|</td>).)*)</td>", out, re.S):
            inhalt = m.group(1)
            if re.search(r"<(?:p|div|table|ul|ol|li|h[1-6])\b", inhalt):
                continue
            # Jinja-Anweisungen zählen nicht als Text
            text = re.sub(r"\{%.*?%\}|&nbsp;|\s", "", inhalt, flags=re.S)
            assert not text, f"{pfad.name}: Text ohne Absatz: {inhalt[:60]!r}"


def test_route_haertet_die_lieferung():
    src = (Path(__file__).resolve().parent.parent / "app/webui/routen/addin_verfassen.py").read_text(encoding="utf-8")
    assert src.index("signature_engine.abstaende_festlegen(marked)") < src.index("signatur_fuer_outlook(marked, inline)")


def test_render_liefert_gehaertetes_html_fuer_alle_wege(monkeypatch):
    """Gateway-Versand, Vorschau und Add-in nutzen render() — das HTML ist überall gleich gehärtet."""
    import config
    from graph_client import UserData
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(Path(__file__).resolve().parent.parent / "app" / "templates"))
    html, _ = se.render(UserData(displayName="Max Mustermann", mail="max@firma.at",
                                 jobTitle="Leitung", phone="+43 1 234"), "Kompakt")
    assert f'<p style="{KEIN_ABSTAND}">Max Mustermann</p>' in html
    assert se.abstaende_festlegen(html) == html
