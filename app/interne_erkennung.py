"""Die interne Signatur am Text erkennen, wenn die Kennung des Add-ins fehlt.

Outlook verwirft die Kennung bei „Erneut senden“, manchmal kommt die Mail dabei nur als Text an (winmail.dat). Der Text
der Signatur bleibt. Hier wird er gesucht und mit der Kennung umschlossen; Austausch, eigener Text und Prüfung laufen
danach wie bei jeder Signatur des Add-ins.

Damit gewöhnlicher Text nicht getroffen wird: mindestens 80 % der Zeilen der Vorlage, dicht beieinander, vor dem Zitat,
und mehr davon als von der Signatur für externe Empfänger.
"""
from __future__ import annotations

import email.message
import html as _html
import re

import mail_processor as mp

MIN_ANTEIL = 0.8
MAX_FREMDE = 3          # so viele andere Zeilen dürfen zwischen denen der Signatur stehen

_TOKEN_RE = re.compile(r"<!--.*?-->|<(style|script|title|head)\b.*?</\1\s*>|<[^<>]*>", re.S | re.I)
_TAG_RE = re.compile(r"<\s*(/?)\s*([a-z][\w:]*)", re.I)
_LEER = {"br", "img", "hr", "meta", "link", "input", "col", "area", "base", "wbr"}
_ZEILE = {"p", "div", "br", "table", "tbody", "thead", "tr", "td", "th", "li", "ul", "ol", "pre", "hr", "body",
          "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"}
_TABELLE = {"table", "tbody", "tr", "td"}


def _zeichen(t: str) -> str:
    return "".join(z for z in t if z.isalnum()).casefold()


class _Knoten:
    __slots__ = ("tag", "start", "ende", "eltern", "pre")

    def __init__(self, tag, start, eltern):
        self.tag, self.start, self.ende, self.eltern = tag, start, None, eltern
        self.pre = tag == "pre" or bool(eltern and eltern.pre)

    def pfad(self) -> list:
        k, p = self, []
        while k:
            p.append(k)
            k = k.eltern
        return p[::-1]


class _Zeile:
    __slots__ = ("stuecke", "text")

    def __init__(self):
        self.stuecke, self.text = [], ""            # (Anfang, Ende, Knoten)


def _zeilen(html: str) -> tuple[list[_Zeile], list[_Knoten]]:
    """Sichtbare Textzeilen mit ihrer Stelle im HTML, dazu alle Elemente."""
    wurzel = _Knoten("", 0, None)
    wurzel.ende = len(html)
    alle, jetzt, zeilen, z = [wurzel], wurzel, [], _Zeile()

    def neu():
        nonlocal z
        if z.text.strip():
            zeilen.append(z)
        z = _Zeile()

    def text(von: int, bis: int):
        im_pre = jetzt.pre
        for m in re.finditer(r"[^\n]*\n?" if im_pre else r".+", html[von:bis], 0 if im_pre else re.S):
            roh = m.group()
            if roh.strip():
                z.stuecke.append((von + m.start(), von + m.start() + len(roh.rstrip("\r\n")), jetzt))
                z.text += _html.unescape(roh)
            if im_pre and roh.endswith("\n"):
                neu()
    pos = 0
    for m in _TOKEN_RE.finditer(html):
        text(pos, m.start())
        pos = m.end()
        t = None if m.group().startswith("<!--") or m.group(1) else _TAG_RE.match(m.group())
        if not t:
            continue
        zu, tag = bool(t.group(1)), t.group(2).lower()
        if tag in _ZEILE:
            neu()
        if zu:
            k = jetzt
            while k.eltern and k.tag != tag:
                k = k.eltern
            if k.eltern:                            # sonst ein schließendes Tag ohne öffnendes
                while jetzt is not k:
                    jetzt.ende, jetzt = m.start(), jetzt.eltern
                k.ende, jetzt = m.end(), k.eltern
        elif tag not in _LEER and not m.group().endswith("/>"):
            jetzt = _Knoten(tag, m.start(), jetzt)
            alle.append(jetzt)
    text(pos, len(html))
    neu()
    for k in alle:
        k.ende = len(html) if k.ende is None else k.ende
    return zeilen, alle


def _fenster(texte: list[str], vorlage: str, andere: str) -> tuple[int, int] | None:
    """(erste, letzte) Zeile der Signatur in `texte`, sonst None."""
    gesucht = {_zeichen(z) for z in mp.text_zeilen(vorlage)} - {""}
    if len(gesucht) < 2:
        return None                                 # eine einzelne Zeile beweist nichts
    extern = {_zeichen(z) for z in mp.text_zeilen(andere)} - {""}
    norm = [_zeichen(t) for t in texte]
    treffer = [{g for g in gesucht if g in n} for n in norm]
    # Länger kann die Signatur nicht sein. Ohne Grenze liefe die Suche von jeder passenden Zeile bis zum Ende: Bei einer
    # Liste mit dem Firmennamen in 10.000 Zeilen dauert das Sekunden.
    laenge = 2 * len(gesucht) + MAX_FREMDE
    beste, bestes = None, (0, 0)
    for i, t in enumerate(treffer):
        if not t:
            continue
        da, fremd, zeilen = set(), 0, 0
        for j in range(i, len(norm)):
            zeilen += bool(norm[j])
            if zeilen > laenge:
                break
            if treffer[j]:
                if treffer[j] - da:
                    da |= treffer[j]
                    if (len(da), i - j) > bestes:
                        beste, bestes = (i, j, da), (len(da), i - j)
            elif norm[j]:
                fremd += 1
                if fremd > MAX_FREMDE:
                    break
    if not beste:
        return None
    i, j, da = beste
    anteil = len(da) / len(gesucht)
    # Steht keine nur interne Zeile da, zählt die Umgebung mit: Die interne Signatur kann der Anfang der externen sein.
    rand = 0 if da - extern else len(extern)
    block = "".join(norm[max(0, i - rand):j + 1 + rand])
    anteil_extern = sum(e in block for e in extern) / len(extern) if extern else 0.0
    if anteil < MIN_ANTEIL or anteil <= anteil_extern or (len(da) < 3 and not da - extern):
        return None
    return i, j


def _vor_dem_zitat(texte: list[str]) -> int:
    """Wie viele Zeilen vor einem im Text erkennbaren Zitat stehen."""
    zitat = mp._TEXT_ZITAT_RE.search("\n".join(texte))
    return "\n".join(texte)[:zitat.start()].count("\n") if zitat else len(texte)


def spanne(html: str, vorlage: str, andere: str = "") -> tuple[int, int] | None:
    """(Anfang, Ende) der Signatur aus `vorlage` im Verfassenbereich: ein in sich geschlossenes Stück HTML."""
    grenzen = [g for g in (mp._find_first_quote_wrapper_pos(html), (mp._zitatgrenze(html) or (None,))[0]) if g is not None]
    zeilen, alle = _zeilen(html)
    if grenzen:
        zeilen = [z for z in zeilen if z.stuecke[-1][1] <= min(grenzen)]
    texte = [" ".join(z.text.split()) for z in zeilen]
    n = _vor_dem_zitat(texte)
    f = _fenster(texte[:n], vorlage, andere)
    if not f:
        return None
    erstes, letztes = zeilen[f[0]].stuecke[0], zeilen[f[1]].stuecke[-1]
    a, b = erstes[2].pfad(), letztes[2].pfad()
    gemeinsam = 0
    while gemeinsam < min(len(a), len(b)) and a[gemeinsam] is b[gemeinsam]:
        gemeinsam += 1
    von = a[gemeinsam].start if gemeinsam < len(a) else erstes[0]
    bis = b[gemeinsam].ende if gemeinsam < len(b) else letztes[1]
    # Steht in einer Tabelle nichts als die Signatur, gehört sie ganz dazu: Das Logo hat dort eine eigene Zelle.
    grenze = zeilen[f[0] - 1].stuecke[-1][1] if f[0] else 0
    danach = zeilen[f[1] + 1].stuecke[0][0] if f[1] + 1 < len(zeilen) else (min(grenzen) if grenzen else len(html))
    for k in a[:gemeinsam]:
        if k.tag in _TABELLE and k.start >= grenze and k.ende <= danach:
            von, bis = k.start, k.ende
            break
    if any(von < k.start < bis < k.ende or k.start < von < k.ende < bis for k in alle):
        return None                                 # kein geschlossenes Stück: lieber nichts anfassen
    return von, bis


def kennzeichnen(msg: email.message.Message, vorlage: str, andere: str = "") -> bool:
    """Die Signatur aus `vorlage` in jedem HTML-Teil mit der Kennung des Add-ins umschließen."""
    getan = False
    for teil in msg.walk():
        if teil.get_content_type() != "text/html" or teil.is_multipart() or mp.ist_anhang(teil):
            continue
        roh = teil.get_payload(decode=True)
        if roh is None:
            continue
        zeichensatz = teil.get_content_charset() or "utf-8"
        html = roh.decode(zeichensatz, errors="replace")
        s = spanne(html, vorlage, andere)
        if s:
            mp._set_part_payload(teil, html[:s[0]] + f"<div {mp._SIG_DIV_ATTR_S}>" + html[s[0]:s[1]] + "</div>" + html[s[1]:],
                                 zeichensatz)
            getan = True
    return getan


def aus_text_entfernen(msg: email.message.Message, vorlage: str, andere: str = "") -> bool:
    """Dasselbe für eine Mail ganz ohne HTML: die Zeilen der Signatur herausnehmen, eigene dazwischen bleiben."""
    if mp.extract_html(msg):
        return False
    for teil in msg.walk():
        if teil.get_content_type() != "text/plain" or teil.is_multipart() or mp.ist_anhang(teil):
            continue
        roh = teil.get_payload(decode=True) or b""
        zeichensatz = teil.get_content_charset() or "utf-8"
        zeilen = roh.decode(zeichensatz, errors="replace").splitlines()
        f = _fenster(zeilen[:_vor_dem_zitat(zeilen)], vorlage, andere)
        if not f:
            return False
        eigene = _html.unescape(re.sub(r"</p>", "\n", mp._fremde_zeilen(
            "<br>".join(map(_html.escape, zeilen[f[0]:f[1] + 1])), vorlage))).replace("<p>", "").splitlines()
        mp._set_part_payload(teil, "\r\n".join(zeilen[:f[0]] + eigene + zeilen[f[1] + 1:]) + "\r\n", zeichensatz)
        return True
    return False
