"""Jedes Cookie, das das Gateway setzt, trägt SameSite=Lax oder Strict.

Die Herkunftsprüfung der Weboberfläche (webui/app.py, Origin/Referer) lässt eine Anfrage ohne beide Köpfe durch; in diesem
Fall schützt allein SameSite am Sitzungs-Cookie vor einer fremden Seite. Ein Cookie ohne die Angabe (oder mit None)
höbe diesen Schutz still auf."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"


def _set_cookie_aufrufe():
    for pfad in APP.rglob("*.py"):
        for n in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "set_cookie":
                yield pfad.relative_to(APP).as_posix(), n


def test_alle_cookies_haben_samesite_lax_oder_strict():
    aufrufe = list(_set_cookie_aufrufe())
    assert len(aufrufe) >= 6, "die Suche findet die bekannten Stellen nicht mehr"
    schlecht = []
    for datei, n in aufrufe:
        werte = {k.arg: k.value for k in n.keywords}
        v = werte.get("samesite")
        if not (isinstance(v, ast.Constant) and str(v.value).lower() in ("lax", "strict")):
            schlecht.append(f"{datei}:{n.lineno}")
    assert not schlecht, f"set_cookie ohne SameSite=Lax/Strict: {schlecht}"
