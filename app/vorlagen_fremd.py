"""Was in einer Vorlage steht, das Gateway aber nicht ersetzt: Platzhalter anderer Produkte, unbekannte Variablen,
tote Bilder. Es stünde so in der Mail an Kunden. Nur erkennen und nennen, nie umschreiben."""
from __future__ import annotations

import html as _html
import re
from dataclasses import fields

import jinja2
from jinja2 import nodes

# Jinja, <style>, <script> und Kommentare vorher entfernen: Dort sind geschweifte Klammern normal.
_WEG = re.compile(r"\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}|<style\b.*?</style>|<script\b.*?</script>|<!--.*?-->", re.S | re.I)
# CodeTwo und Exclaimer: {First name}, {rt}…{/rt}. Ohne „:“ und „;“, damit eine CSS-Regel nicht zählt.
_GESCHWEIFT = re.compile(r"(?<![\w{$])\{(/?[A-Za-zÄÖÜäöü][\wÄÖÜäöüß /.\-]{0,48})\}(?!\})")
# Transportregel in Exchange Online: %%DisplayName%%
_PROZENT = re.compile(r"%%[A-Za-z][\w]{1,40}%%")
_CID = re.compile(r"""src\s*=\s*["']?cid:([^"'\s>]+)""", re.I)
HOECHSTENS = 12


def _bekannte() -> tuple[set[str], set[str]]:
    """(Namen auf oberster Ebene, Felder von user/bearbeiter)."""
    import graph_client
    import signature_engine
    oben = set(signature_engine._kontext(graph_client.UserData(), None)) | {"oof"}
    return oben, {f.name for f in fields(graph_client.UserData)}


def _variablen(quelle: str) -> list[str]:
    import signature_engine
    try:
        baum = signature_engine._get_env().parse(quelle)
    except jinja2.TemplateSyntaxError:
        return []                                   # meldet schon das Speichern
    oben, felder = _bekannte()
    selbst = {n.name for n in baum.find_all(nodes.Name) if n.ctx in ("store", "param")}
    aus = [n.name for n in baum.find_all(nodes.Name)
           if n.ctx == "load" and n.name not in oben | selbst | set(signature_engine._get_env().globals)]
    aus += [f"{n.node.name}.{n.attr}" for n in baum.find_all(nodes.Getattr)
            if isinstance(n.node, nodes.Name) and n.node.name in ("user", "bearbeiter") and n.attr not in felder]
    return ["{{ " + n + " }}" for n in aus]


def finden(html: str, txt: str = "") -> dict:
    """{"platzhalter": [...], "bilder": [...]}, je ohne Doppelte und in der Reihenfolge des Auftretens."""
    platz: list[str] = []
    for quelle in (html or "", txt or ""):
        platz += _variablen(quelle)
        # Word und Outlook schreiben geschützte Leerzeichen und brechen im Quelltext um.
        rest = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", "", _WEG.sub(" ", quelle))))
        platz += ["{" + m + "}" for m in _GESCHWEIFT.findall(rest)] + _PROZENT.findall(rest)
    return {"platzhalter": list(dict.fromkeys(platz)), "bilder": list(dict.fromkeys(_CID.findall(html or "")))}


def meldung(html: str, txt: str = "") -> str:
    """Ein Satz für die Oberfläche, "" = nichts gefunden."""
    f = finden(html, txt)
    teile = []
    if f["platzhalter"]:
        p = f["platzhalter"]
        teile.append("Diese Platzhalter kennt das Gateway nicht, sie stehen so oder leer in der Mail: "
                     + ", ".join(p[:HOECHSTENS]) + (f" und {len(p) - HOECHSTENS} weitere" if len(p) > HOECHSTENS else "")
                     + ". Ersetze sie im Quelltext durch die Variablen des Gateways, etwa {{ user.givenName }}, "
                       "oder im Baukasten durch passende Bausteine.")
    if f["bilder"]:
        n = len(f["bilder"])
        teile.append(("Ein Bild fehlt" if n == 1 else f"{n} Bilder fehlen")
                     + ": Der Verweis (cid:) stammt aus einer anderen Mail. Füge das Bild im Baukasten neu ein.")
    return " ".join(teile)
