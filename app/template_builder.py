"""
template_builder.py — converts a block-list JSON to a Jinja2 HTML/TXT signature.

Meta JSON schema:
  {
    "version": 1,
    "global": {
      "font_family": "Calibri, Arial, sans-serif",
      "font_size": "11pt",
      "base_color": "#1f2937",
      "muted_color": "#6b7280",
      "link_color": "#1e40af"
    },
    "blocks": [ <block>, ... ]
  }

Block types (top-level and nested inside two_col left/right lists):
  greeting     — static closing salutation or intro text
  spacer       — vertical gap (height px)
  name_field   — user.displayName (short for field+displayName+bold)
  field        — any user.* field with optional prefix, color, bold, italic
  divider      — horizontal rule
  phone        — phone link (conditional), configurable label + field
  email_link   — mailto link on user.mail
  web_link     — website link (conditional)
  logo         — img by URL
  booking_link — user.bookingsUrl link (conditional)
  social       — social platform link (static URL)
  freetext     — raw HTML passthrough (for banners / disclaimers / custom)
  address      — postal address from Entra fields, one or two lines
  two_col      — two-column table; left/right each a list of non-nested blocks
  box          — framed container; `children` is a list of blocks (also two_col).
                 Rounded corners additionally via VML for Outlook (needs `width`).
"""
from __future__ import annotations

import re
import uuid
import html as _htmllib
from typing import Any

_ALWAYS_PRESENT = {"user.displayName", "user.mail"}
# Reihenfolge = Anzeige (Variablenliste unter Einstellungen → Signaturen).
USER_FELDER = (
    "displayName", "givenName", "surname", "jobTitle", "department", "companyName",
    "mail", "phone", "mobilePhone", "officeLocation",
    "streetAddress", "postalCode", "city", "state", "country",
    "website", "bookingsUrl",
)
_USER_FIELDS = set(USER_FELDER)

# Bestandteile des Anschrift-Bausteins, in der Reihenfolge der Darstellung.
_ANSCHRIFT_ZEILEN = [
    ["user.streetAddress"],                     # Straße und Hausnummer
    ["user.postalCode", "user.city"],           # "12345 Musterstadt"
]

# Eigene Variablen kommen als "custom.NAME" — dieselbe Schreibweise wie in
# USER_OVERRIDES (siehe graph_client._build_user_data). Der Name wird hier
# erneut geprüft, obwohl die Oberfläche das bereits tut: der Wert landet
# unverändert in einer Jinja2-Vorlage, und Vorlagen-Metadaten darf auch die
# Editor-Rolle speichern. Diese Zeichenklasse ist die einzige Schranke gegen
# eingeschleuste Vorlagen-Ausdrücke.
#
# `custom_u.NAME` (Inhaber) und `custom_b.NAME` (schreibende Person) sind die
# heutigen Namen; `custom.NAME` ist der alte für `custom_u` und bleibt gültig —
# bestehende Bausteine tragen ihn (signature_engine._kontext setzt alle drei).
_CUSTOM_PREFIXE = ("custom_u.", "custom_b.", "custom.")
# Wer die Mail schreibt — bei „im Auftrag von“ eines geteilten Postfachs die
# Person (handler._bearbeiter), sonst der Inhaber. Dieselben Felder wie user.
_BEARBEITER_PREFIX = "bearbeiter."
_CUSTOM_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


def _resolve_var(fname: str) -> str | None:
    """Feldname eines Blocks → geprüfter Jinja2-Pfad, oder None.

    None bedeutet: nicht darstellbar, der Block entfällt. JEDE Stelle, die
    einen Feldnamen in eine Vorlage schreibt, muss hier durch — sonst
    entsteht eine Einsetzung ohne Prüfung.
    """
    if not fname:
        return None
    for praefix in _CUSTOM_PREFIXE:
        if fname.startswith(praefix):
            name = fname[len(praefix):]
            return f"{praefix}{name}" if _CUSTOM_NAME_RE.match(name) else None
    if fname.startswith(_BEARBEITER_PREFIX):
        name = fname[len(_BEARBEITER_PREFIX):]
        return f"bearbeiter.{name}" if name in _USER_FIELDS else None
    return f"user.{fname}" if fname in _USER_FIELDS else None

DEFAULT_GLOBAL: dict[str, Any] = {
    "font_family": "Calibri, Arial, sans-serif",
    "font_size": "11pt",
    "base_color": "#1f2937",
    "muted_color": "#6b7280",
    "link_color": "#1e40af",
}


# ── Public API ─────────────────────────────────────────────────────────────────

def render_html(meta: dict) -> str:
    """Render meta JSON → Jinja2 HTML template string."""
    g = {**DEFAULT_GLOBAL, **(meta.get("global") or {})}
    blocks = meta.get("blocks") or []
    inner = _render_blocks(blocks, g, indent=2)
    return (
        f'<table cellpadding="0" cellspacing="0" border="0" '
        f'style="font-family:{_schriftart(g)};font-size:{_laenge(g["font_size"]) or "11pt"};'
        f'color:{g["base_color"]};border-collapse:collapse">\n'
        + inner
        + "\n</table>\n"
    )


def render_txt(meta: dict) -> str:
    """Render meta JSON → Jinja2 plain-text template string."""
    g = {**DEFAULT_GLOBAL, **(meta.get("global") or {})}
    blocks = meta.get("blocks") or []
    lines: list[str] = []
    _render_blocks_txt(blocks, g, lines)
    return "\n".join(lines) + "\n"


def new_id() -> str:
    return uuid.uuid4().hex[:8]


# ── Helpers ────────────────────────────────────────────────────────────────────

_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _farbe(wert, vorgabe: str, g: dict) -> str:
    """Geprüfter Farbwert — alles andere fällt auf die Vorgabe zurück.

    Farbangaben landen unverändert im erzeugten Vorlagen-Quelltext und werden
    dort ausgewertet (siehe Sandbox in signature_engine). Die Sandbox fängt
    den gefährlichen Teil ab; hier wird zusätzlich sichergestellt, dass
    überhaupt nur eine Farbe herauskommt.
    """
    v = _color_val(wert if wert not in (None, "") else vorgabe, g)
    return v if isinstance(v, str) and _HEX_RE.match(v) else vorgabe


def _schriftart(g: dict) -> str:
    """Schriftfamilie für das style-Attribut.

    Ein Anführungszeichen würde das Attribut vorzeitig beenden, ein Semikolon
    weitere CSS-Eigenschaften anhängen. Beides entfällt; bleibt nichts übrig,
    gilt die Vorgabe.
    """
    wert = str(g.get("font_family") or "").replace('"', "").replace(";", "").strip()
    return wert or DEFAULT_GLOBAL["font_family"]


def _color_val(c: str, g: dict) -> str:
    """Resolve named color aliases or return literal hex."""
    if c == "muted":
        return g["muted_color"]
    if c == "link":
        return g["link_color"]
    if c in ("base", "", None):
        return g["base_color"]
    return c


def _praefix_anzeige(b, vorgabe_praefix: str = "") -> tuple[str, str]:
    """(Präfix, Anzeigetext) eines Bausteins.

    Zwei verschiedene Dinge:
      * **Präfix** steht VOR dem Wert, der Wert bleibt sichtbar ("Tel: +49 …").
      * **Anzeigetext** ERSETZT den Wert ("Schreib mir" statt der Adresse).

    Beim Telefon trug `label` bis v1.7.115 den Präfix, bei allen anderen den
    Anzeigetext. Fehlt `prefix` vollständig, wird `label` deshalb dort weiter
    als Präfix gelesen — sonst würde eine bestehende Vorlage beim nächsten
    Rendern still ihre Beschriftung verlieren. Der Editor schreibt beim Laden
    auf die neue Form um.
    """
    if b.get("type") in ("phone", "mobile") and "prefix" not in b:
        roh = b.get("label")
        return (vorgabe_praefix if roh is None else roh), ""
    praefix = b.get("prefix")
    return ((vorgabe_praefix if praefix is None else praefix) or ""), (b.get("label") or "")


def _zell_stil(b, g, extra: list[str] | None = None) -> str:
    """Schriftschnitt einer Textzelle — gemeinsam für Feld- und Link-Blöcke.

    Die Farbe steckt bewusst NICHT hier: bei einem Link gehört sie an das
    <a>-Element, sonst gewinnt dessen eigene Farbe und die Einstellung bliebe
    wirkungslos.
    """
    parts = ["padding:0", *(extra or [])]
    if b.get("bold"):
        parts.append("font-weight:bold")
    if b.get("italic"):
        parts.append("font-style:italic")
    groesse = _laenge(b.get("size"))
    if groesse:
        parts.append(f"font-size:{groesse}")
    return ";".join(parts)


def _link_farbe(b, g) -> str:
    """Farbe eines Links — eigene Angabe schlägt die globale Link-Farbe."""
    return _farbe(b.get("color"), g["link_color"], g)


def _link_stil(b, g) -> str:
    """Stil des <a>-Elements eines Link-Bausteins: Farbe und Unterstreichung.

    Die Unterstreichung gehört an den Link, nicht an die Zelle — an der Zelle
    unterstriche sie auch den Präfix („Tel:"), und ein `text-decoration:none`
    am Link höbe sie dort nicht auf.
    """
    deko = "underline" if b.get("underline") else "none"
    return f"color:{_link_farbe(b, g)};text-decoration:{deko}"


_LAENGE_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(px|pt|em|rem|%)?\s*$", re.I)


def _ganzzahl(wert, vorgabe: int) -> int:
    """Zahl aus einer Eingabe lesen — auch wenn eine Einheit mitgetippt wurde.

    Die Felder heissen „(px)", und wer aus dem Schriftgroessenfeld das
    Mitschreiben der Einheit gewohnt ist, tippt auch hier „12px" oder „12pt".
    `int()` wirft darauf einen Fehler, der Endpunkt liefert einen Serverfehler,
    und im Editor stuende nur „Speichern fehlgeschlagen: … is not valid JSON" —
    eine Meldung, aus der niemand auf ein Eingabefeld schliessen kann.

    Genommen wird die fuehrende Zahl; steht keine da, gilt die Vorgabe. Eine
    Eingabe zu verwerfen ist hier besser als das Speichern zu verweigern: Der
    Nutzer sieht das Ergebnis sofort in der Vorschau und kann nachbessern.
    """
    if isinstance(wert, bool):
        return vorgabe
    if isinstance(wert, (int, float)):
        return int(wert)
    m = re.match(r"\s*(-?\d+)", str(wert or ""))
    return int(m.group(1)) if m else vorgabe


def _laenge(wert, vorgabe_einheit: str = "pt") -> str | None:
    """Geprüfte CSS-Längenangabe, oder None.

    Eine nackte Zahl ist als CSS-Länge UNGÜLTIG: `font-size:20` wird vom
    Browser stillschweigend verworfen, der Text bleibt bei der Grundgröße.
    Im Baukasten entstünde so der Eindruck, die Größe sei wirkungslos —
    das Eingabefeld nimmt "20" an, die Vorschau bliebe unverändert.

    Eine nackte Zahl bekommt deshalb die Vorgabe-Einheit. Was gar keine Länge
    ist, entfällt ganz, statt als unwirksames CSS stehenzubleiben.
    """
    if wert in (None, ""):
        return None
    m = _LAENGE_RE.match(str(wert))
    if not m:
        return None
    zahl, einheit = m.group(1).replace(",", "."), m.group(2)
    if "." in zahl:
        zahl = zahl.rstrip("0").rstrip(".")
    return f"{zahl}{(einheit or vorgabe_einheit).lower()}"


def _wrap_cond(path: str, inner: str) -> str:
    """Wrap Jinja2 block in {% if PATH %} unless the value is always present.

    `path` ist ein von _resolve_var() geprüfter Pfad ("user.jobTitle",
    "custom.abteilung") — nie ein ungeprüfter Feldname.
    """
    if path in _ALWAYS_PRESENT:
        return inner
    return f"{{% if {path} %}}{inner}{{% endif %}}"


def _render_blocks(blocks: list[dict], g: dict, indent: int = 2) -> str:
    parts = [_render_block(b, g, indent) for b in blocks]
    return "\n".join(p for p in parts if p)


def _render_block(b: dict, g: dict, indent: int) -> str:
    pad = " " * indent
    t = b.get("type", "")
    fn = _HTML_RENDERERS.get(t)
    if fn is None:
        return ""
    return _bedingt(b, fn(b, g, pad, indent))


# Wann ein Baustein erscheint (`bedingung`). `fuer_postfach` setzt
# signature_engine._kontext: Jemand schreibt für ein geteiltes Postfach, und
# das Gateway oder das Add-in kennt die Person. Der Jinja-Ausdruck kommt
# AUSSCHLIESSLICH aus dieser Tabelle — ein unbekannter Wert im Meta heisst
# „immer“ und wird nie in die Vorlage geschrieben.
BEDINGUNGEN = {
    "fuer_postfach": "fuer_postfach",
    "selbst": "not fuer_postfach",
}


def _bedingt(b: dict, inhalt: str) -> str:
    ausdruck = BEDINGUNGEN.get(b.get("bedingung") or "")
    if not ausdruck or not inhalt:
        return inhalt
    return f"{{% if {ausdruck} %}}{inhalt}{{% endif %}}"


# ── HTML block renderers ───────────────────────────────────────────────────────

def _greeting(b, g, pad, _ind):
    text = _htmllib.escape(b.get("text") or "Freundliche Grüße")
    parts = ["padding:0"]
    color = _farbe(b.get("color") or "base", g["base_color"], g)
    if color != g["base_color"]:
        parts.append(f"color:{color}")
    groesse = _laenge(b.get("size"))
    if groesse:
        parts.append(f"font-size:{groesse}")
    if b.get("italic"):
        parts.append("font-style:italic")
    if b.get("underline"):
        parts.append("text-decoration:underline")
    return f'{pad}<tr><td style="{";".join(parts)}">{text}</td></tr>'


def _spacer(b, _g, pad, _ind):
    h = max(1, _ganzzahl(b.get("height"), 8))
    return (
        f'{pad}<tr><td style="padding:0;height:{h}px;'
        f'font-size:{h}px;line-height:{h}px">&nbsp;</td></tr>'
    )


def _field(b, g, pad, _ind):
    fname = b.get("field") or ("displayName" if b.get("type") == "name_field" else "")
    path = _resolve_var(fname)
    if not path:
        return ""
    prefix = _htmllib.escape(b.get("prefix") or "")
    parts = ["padding:0"]
    bold = b.get("bold", b.get("type") == "name_field")
    if bold:
        parts.append("font-weight:bold")
    if b.get("italic"):
        parts.append("font-style:italic")
    if b.get("underline"):
        parts.append("text-decoration:underline")
    color = _farbe(b.get("color") or "base", g["base_color"], g)
    if color != g["base_color"]:
        parts.append(f"color:{color}")
    groesse = _laenge(b.get("size"))
    if groesse:
        parts.append(f"font-size:{groesse}")
    td = f'<td style="{";".join(parts)}">'
    if prefix:
        td += f"{prefix} "
    td += "{{ " + path + " }}</td>"
    return pad + _wrap_cond(path, f"<tr>{td}</tr>")


def _divider(b, g, pad, _ind):
    color = _farbe(b.get("color"), "#e2e8f0", g)
    m = max(2, _ganzzahl(b.get("margin"), 8))
    return (
        f'{pad}<tr><td style="padding:{m}px 0">'
        f'<table cellpadding="0" cellspacing="0" border="0" width="100%">'
        f'<tr><td style="border-top:1px solid {color};height:0;font-size:0"></td></tr>'
        f'</table></td></tr>'
    )


def _phone(b, g, pad, _ind):
    fname = b.get("field") or ("mobilePhone" if b.get("type") == "mobile" else "phone")
    path = _resolve_var(fname)
    if not path:
        return ""
    praefix, anzeige = _praefix_anzeige(
        b, "Mobil:" if b.get("type") == "mobile" else "Tel:")
    var = "{{ " + path + " }}"
    text = _htmllib.escape(anzeige) if anzeige else var
    inner = (
        f'<tr><td style="{_zell_stil(b, g)}">'
        + (f"{_htmllib.escape(praefix)} " if praefix else "")
        + f'<a href="tel:{var}" style="{_link_stil(b, g)}">{text}</a>'
        f'</td></tr>'
    )
    return pad + _wrap_cond(path, inner)


def _email_link(b, g, pad, _ind):
    path = _resolve_var(b.get("field") or "mail")
    if not path:
        return ""
    praefix, anzeige = _praefix_anzeige(b)
    var = "{{ " + path + " }}"
    text = _htmllib.escape(anzeige) if anzeige else var
    inner = (
        f'<tr><td style="{_zell_stil(b, g)}">'
        + (f"{_htmllib.escape(praefix)} " if praefix else "")
        + f'<a href="mailto:{var}" style="{_link_stil(b, g)}">{text}</a>'
        f'</td></tr>'
    )
    return pad + _wrap_cond(path, inner)


def _web_link(b, g, pad, _ind):
    path = _resolve_var(b.get("field") or "website")
    if not path:
        return ""
    praefix, anzeige = _praefix_anzeige(b)
    var = "{{ " + path + " }}"
    text = _htmllib.escape(anzeige) if anzeige else var
    inner = (
        f'<tr><td style="{_zell_stil(b, g)}">'
        + (f"{_htmllib.escape(praefix)} " if praefix else "")
        + f'<a href="{var}" style="{_link_stil(b, g)}">{text}</a>'
        f'</td></tr>'
    )
    return pad + _wrap_cond(path, inner)


def _logo(b, _g, pad, _ind):
    url = _htmllib.escape(b.get("url") or "")
    width = max(20, _ganzzahl(b.get("width"), 100))
    if not url:
        return ""
    # Alternativtext: eigener Wert, sonst der Firmenname des Postfachs.
    #
    # Stünde dort IMMER `{{ user.companyName }}`, würde beim Übernehmen einer
    # fremden Signatur deren Alternativtext durch den Firmennamen des
    # jeweiligen Postfachinhabers ersetzt — eine stille Änderung am Inhalt.
    alt = b.get("alt")
    alt_html = (_htmllib.escape(alt) if alt is not None
                else "{{ user.companyName }}")
    bild = (f'<img src="{url}" width="{width}" alt="{alt_html}"'
            f' style="display:block;max-width:{width}px;border:0">')
    # Optionaler Link: Ein Klick aufs Logo führt zum Ziel. Dieselbe
    # Erlaubnisliste wie im Textbaustein (`_ERLAUBTE_ZIELE`), dazu EIN
    # Platzhalter wie `{{ user.website }}`. Ein unbrauchbares Ziel lässt nur
    # den Link fallen, nicht das Bild. `border:0`: ältere Outlook-Fassungen
    # rahmen verlinkte Bilder sonst blau. Der Import (`template_parser._als_logo`)
    # liefert `link`; hier wird er beim Rendern übernommen.
    ziel = (b.get("link") or "").strip()
    if ziel and (ziel.lower().startswith(_ERLAUBTE_ZIELE) or _AUS_PLATZHALTER.match(ziel)):
        bild = (f'<a href="{_htmllib.escape(ziel, quote=True)}"'
                f' style="text-decoration:none">{bild}</a>')
    return f'{pad}<tr><td style="padding:0">{bild}</td></tr>'


def _booking_link(b, g, pad, _ind):
    praefix, anzeige = _praefix_anzeige(b)
    var = "{{ user.bookingsUrl }}"
    text = _htmllib.escape(anzeige or "Termin buchen")
    inner = (
        f'<tr><td style="{_zell_stil(b, g)}">'
        + (f"{_htmllib.escape(praefix)} " if praefix else "")
        + f'<a href="{var}" style="{_link_stil(b, g)}">{text}</a>'
        f'</td></tr>'
    )
    return pad + _wrap_cond("user.bookingsUrl", inner)


def _social(b, g, pad, _ind):
    url = _htmllib.escape(b.get("url") or "")
    if not url:
        return ""
    platform = (b.get("platform") or "").strip()
    praefix, anzeige = _praefix_anzeige(b)
    text = _htmllib.escape(anzeige or platform or "Link")
    return (
        f'{pad}<tr><td style="{_zell_stil(b, g)}">'
        + (f"{_htmllib.escape(praefix)} " if praefix else "")
        + f'<a href="{url}" style="{_link_stil(b, g)}">{text}</a>'
        f'</td></tr>'
    )


def _freetext(b, _g, pad, _ind):
    content = (b.get("html") or "").strip()
    if not content:
        return ""
    return f'{pad}<tr><td style="padding:0">{content}</td></tr>'


# Schlanke Auszeichnung im Textbaustein.
#
# Bewusst KEIN Editor mit Formatierungsleiste: Ein `contenteditable` erzeugt
# browserabhaengiges HTML — Chrome `<b>`, Firefox `<span style="font-weight:700">`
# — und damit waere nicht mehr bestimmbar, was beim Empfaenger ankommt. Genau
# diese Bestimmbarkeit ist bei Outlook das ganze Spiel.
#
# Hier entsteht das HTML aus einer festen Uebersetzung: dieselbe Eingabe ergibt
# in jedem Browser dasselbe Ergebnis, und was nicht in der Syntax steht,
# entsteht auch nicht. Ein Sanitizing-Schritt entfaellt deshalb.
# Ziel ist entweder eine Adresse ohne Leerzeichen oder EIN Platzhalter
# `{{ name }}` — der enthält Leerzeichen und fiele sonst durch. Gebraucht von den
# Gateway-Nachrichten (`usermail`), deren Link erst beim Versand feststeht.
_AUS_LINK = re.compile(r"\[([^\]\n]+)\]\((\{\{\s*[A-Za-z_][\w.]*\s*\}\}|[^)\s]+)\)")
_AUS_PLATZHALTER = re.compile(r"^\{\{\s*[A-Za-z_][\w.]*\s*\}\}$")
_AUS_FETT = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", re.DOTALL)
_AUS_KURSIV = re.compile(r"(?<![\*\w])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\*\w])")
# Farbe für einzelne Wörter: `{farbe=#16a34a}Text{/farbe}`. Nicht `{#…}` — damit
# beginnt in Jinja ein Kommentar, und der Text verschwände. Nur Hex-Werte; was
# nicht passt, bleibt als Zeichen stehen.
_AUS_FARBE = re.compile(r"\{farbe=(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})\}(.+?)\{/farbe\}")
# Nur Ziele, die in einer Signatur etwas zu suchen haben. `javascript:` und
# `data:` bleiben damit aussen vor — ohne dass eine Sperrliste gepflegt werden
# muss, die zwangslaeufig unvollstaendig waere.
_ERLAUBTE_ZIELE = ("http://", "https://", "mailto:", "tel:", "/")


def _auszeichnen(zeile_maskiert: str, g: dict, link_abstand: str = "") -> str:
    """Auszeichnung in HTML uebersetzen — auf BEREITS MASKIERTEM Text.

    Die Reihenfolge ist wesentlich: Erst maskieren, dann auszeichnen. Umgekehrt
    koennte eine Eingabe eigene Tags einschmuggeln, denn die Ersetzung fuegt
    ja Tags ein. Auf maskiertem Text sind `<` und `>` bereits `&lt;`/`&gt;`
    und koennen kein Element mehr oeffnen.
    """
    # Knopf: Der Abstand („oben/unten links/rechts“ in px) gehört dann zum Link, die ganze Fläche reagiert.
    flaeche = f"display:inline-block;padding:{link_abstand};" if re.fullmatch(r"\d{1,2}px \d{1,2}px", link_abstand) else ""

    def _link(m: re.Match) -> str:
        text, ziel = m.group(1), _htmllib.unescape(m.group(2))
        # Ein Platzhalter wird erst beim Rendern zur Adresse. Er steht damit auf
        # einer Stufe mit `web_link`, das `{{ user.website }}` genauso einsetzt.
        if not (ziel.lower().startswith(_ERLAUBTE_ZIELE) or _AUS_PLATZHALTER.match(ziel)):
            return text          # unbrauchbares Ziel: Text behalten, Link fallen lassen
        lc = _farbe(g.get("link_color"), "#1e40af", g)
        return (f'<a href="{_htmllib.escape(ziel, quote=True)}"'
                f' style="{flaeche}color:{lc};text-decoration:none">{text}</a>')

    zeile = _AUS_LINK.sub(_link, zeile_maskiert)
    zeile = _AUS_FETT.sub(lambda m: f"<strong>{m.group(1)}</strong>", zeile)
    zeile = _AUS_KURSIV.sub(lambda m: f"<em>{m.group(1)}</em>", zeile)
    zeile = _AUS_FARBE.sub(lambda m: f'<span style="color:{m.group(1)}">{m.group(2)}</span>', zeile)
    return zeile


def _text(b, g, pad, _ind):
    """Freier Text MIT Auszeichnung — die Geschwisterform zu `freetext`.

    Unterschied zu `freetext`: Der Inhalt wird MASKIERT. Wer hier `<b>` tippt,
    bekommt sichtbar `<b>` und keinen Fettdruck — Auszeichnung wählt man über
    die Felder daneben. Das ist der Sinn der Aufteilung: `freetext` ist der
    Weg für fertiges HTML, dieser hier der für Text, den man tippt.

    Zeilenumbrüche werden zu `<br>`. Eine Eingabe über mehrere Zeilen ergibt
    sonst eine einzige lange Zeile, was niemand erwartet, der in ein
    mehrzeiliges Feld schreibt.
    """
    roh = b.get("text") or ""
    if not roh.strip():
        return ""
    # Leere Zeilen am ANFANG und am ENDE sind Tippreste, kein Layout.
    #
    # Im Eingabefeld ist eine leere erste Zeile praktisch unsichtbar — im
    # Ergebnis stuende dafuer ein <br> vor der ersten Textzeile, und der Kasten
    # klaffte oben auf. Die Textfassung desselben Bausteins verwirft leere
    # Zeilen ohnehin (`if klar.strip()` in _render_block_txt); beide Ausgaben
    # desselben Bausteins bleiben so einig.
    #
    # Zeilen INNERHALB bleiben erhalten: dort ist die Leerzeile gewollt. Wer
    # Abstand VOR dem Text will, nimmt den Baustein „Abstand".
    zeilen = roh.splitlines()
    while zeilen and not zeilen[0].strip():
        zeilen.pop(0)
    while zeilen and not zeilen[-1].strip():
        zeilen.pop()
    text = "<br>".join(_auszeichnen(_htmllib.escape(z), g, str(b.get("link_padding") or "")) for z in zeilen)

    # `absatz_abstand` setzt nur usermail (Mails an Mitarbeiter); Signaturen bleiben, wie sie sind.
    abstand = int(g.get("absatz_abstand") or 0)
    parts = [f"padding:0 0 {abstand}px" if abstand else "padding:0"]
    color = _farbe(b.get("color") or "base", g["base_color"], g)
    if color != g["base_color"]:
        parts.append(f"color:{color}")
    groesse = _laenge(b.get("size"))
    if groesse:
        parts.append(f"font-size:{groesse}")
    if b.get("bold"):
        parts.append("font-weight:bold")
    if b.get("italic"):
        parts.append("font-style:italic")
    if b.get("underline"):
        parts.append("text-decoration:underline")
    schrift = (b.get("font") or "").strip()
    if schrift:
        parts.append(f"font-family:{_schriftart({'font_family': schrift})}")
    aus = (b.get("align") or "").lower()
    if aus in ("center", "right"):
        parts.append(f"text-align:{aus}")
    return f'{pad}<tr><td style="{";".join(parts)}">{text}</td></tr>'


def _anschrift_zeilen(b) -> list[tuple[str, str]]:
    """(Bedingung, Ausdruck) je Anschriftzeile — EINE Quelle für HTML und Text.

    Läge das in beiden Rendern getrennt, könnte eine Änderung an der
    Zusammensetzung nur in einem davon ankommen.
    """
    plz_ort = "(user.postalCode ~ ' ' ~ user.city)|trim"
    mit_land = bool(b.get("show_country"))
    if b.get("one_line"):
        teile = ["user.streetAddress", plz_ort] + (["user.country"] if mit_land else [])
        return [(" or ".join(teile),
                 "[" + ", ".join(teile) + "] | select | join(', ')")]
    zeilen = [("user.streetAddress", "user.streetAddress"),
              ("user.postalCode or user.city", plz_ort)]
    if mit_land:
        zeilen.append(("user.country", "user.country"))
    return zeilen


def _anschrift(b, g, pad, _ind):
    """Anschrift aus den Entra-Feldern — ohne lose Trennzeichen.

    Welche Bestandteile gefüllt sind, steht erst beim Rendern fest. Würde man
    hier fest "{{ plz }} {{ ort }}" aneinanderhängen, bliebe bei fehlender PLZ
    ein führendes Leerzeichen und bei fehlendem Ort ein Komma im Nichts
    stehen. Deshalb setzt Jinja zusammen: `select` wirft die leeren Teile
    heraus, `join` setzt das Trennzeichen nur DAZWISCHEN.
    """
    farbe = _farbe(b.get("color") or "base", g["base_color"], g)
    extra = [f"color:{farbe}"] if farbe != g["base_color"] else []
    if b.get("underline"):
        extra.append("text-decoration:underline")
    stil = _zell_stil(b, g, extra)

    return "\n".join(
        f"{pad}{{% if {bed} %}}<tr><td style=\"{stil}\">{{{{ {ausdruck} }}}}</td></tr>{{% endif %}}"
        for bed, ausdruck in _anschrift_zeilen(b)
    )


def _erbstil(g: dict) -> str:
    """Schrifteigenschaften für eine VERSCHACHTELTE Tabelle.

    Verschachtelte Tabellen erben die Schriftgröße nicht, wenn das Dokument im
    Quirks-Modus dargestellt wird — und genau so rendern Mailprogramme HTML.
    Ohne diese Angabe fällt der Inhalt einer Spalte oder eines Kastens auf die
    Vorgabegröße des Programms zurück (meist 16px), während der Text daneben
    die eingestellte Größe behält.

    Beispiel Zweispalter: Die Kontaktzeilen rechts stehen 19px hoch, die
    Anschrift daneben 17px — bei angeblich derselben Schrift (16px gegen
    14,67px). Das wirkt wie zu grosser Zeilenabstand; tatsächlich ist die
    Schrift grösser.
    """
    return (f'font-family:{_schriftart(g)};'
            f'font-size:{_laenge(g["font_size"]) or "11pt"};'
            f'color:{g["base_color"]}')


_SENKRECHT = ("top", "middle", "bottom")


def _two_col(b, g, pad, indent):
    left_blocks = b.get("left") or []
    right_blocks = b.get("right") or []
    divider = b.get("divider", False)
    left_w = b.get("left_width") or "auto"
    gap = max(4, _ganzzahl(b.get("gap"), 12))
    # Nur die drei Werte, die der Editor anbietet — der Wert landet roh im
    # style-Attribut, und der Parser übernimmt ihn aus importiertem HTML.
    left_valign = b.get("left_valign") if b.get("left_valign") in _SENKRECHT else "top"
    right_valign = b.get("right_valign") if b.get("right_valign") in _SENKRECHT else "middle"

    ni = indent + 4
    left_inner = _render_blocks(left_blocks, g, ni + 2)
    right_inner = _render_blocks(right_blocks, g, ni + 2)

    ls = f"vertical-align:{left_valign};padding-right:{gap}px"
    rs = f"vertical-align:{right_valign};padding-left:{gap}px"
    if divider:
        div_color = _farbe(b.get("divider_color"), "#e2e8f0", g)
        rs += f";border-left:1px solid {div_color}"
    # "auto" ist gueltig, eine nackte Zahl nicht — dieselbe Falle wie bei der
    # Schriftgroesse, nur hier in px statt pt.
    if left_w != "auto":
        lw = _laenge(left_w, "px")
        if lw:
            ls += f";width:{lw}"

    p2 = " " * ni
    p3 = " " * (ni + 2)
    # EIGENE Tabelle in EINER Zelle — nicht zwei Zellen in der Haupttabelle.
    #
    # In HTML teilen sich alle Zeilen einer Tabelle die Spaltenbreiten. Standen
    # die beiden Spalten direkt in der Haupttabelle, wirkte sich das auf ALLES
    # aus, was darüber und darunter steht:
    #   * Einspaltige Zeilen (Grußformel, Name) belegen nur die ERSTE Spalte und
    #     wurden auf deren Breite gequetscht — bei einem 116px breiten Logo
    #     brach „Freundliche Grüße / Kind regards" mitten im Satz um.
    #   * Ein zweiter Zweispalter erbte die Spaltenbreiten des ersten. Ein
    #     kleines Kalendersymbol mit Text daneben bekam so den Einzug des
    #     grossen Firmenlogos.
    # Als eigene Tabelle in einer Zelle ist der Zweispalter ein Zeilenblock wie
    # jeder andere, und seine Breiten gelten nur für ihn.
    return (
        f'{pad}<tr>\n'
        f'{pad}  <td style="padding:0">\n'
        f'{p2}<table cellpadding="0" cellspacing="0" border="0" style="{_erbstil(g)}">\n'
        f'{p2}  <tr>\n'
        f'{p2}    <td style="{ls}">\n'
        f'{p3}<table cellpadding="0" cellspacing="0" border="0" style="{_erbstil(g)}">\n'
        f'{left_inner}\n'
        f'{p3}</table>\n'
        f'{p2}    </td>\n'
        f'{p2}    <td style="{rs}">\n'
        f'{p3}<table cellpadding="0" cellspacing="0" border="0" style="{_erbstil(g)}">\n'
        f'{right_inner}\n'
        f'{p3}</table>\n'
        f'{p2}    </td>\n'
        f'{p2}  </tr>\n'
        f'{p2}</table>\n'
        f'{pad}  </td>\n'
        f'{pad}</tr>'
    )


def _box(b, g, pad, indent):
    """Umrahmter Kasten mit beliebigen Blöcken darin.

    Runde Ecken über `border-radius` beherrscht Outlook Desktop nicht — es
    rendert mit der Word-Maschine. Deshalb zusätzlich ein VML-`roundrect`,
    das dort dieselbe Form zeichnet.

    Der Inhalt steht dabei nur EINMAL im Quelltext: die bedingten Kommentare
    umschließen ausschließlich die Hüll-Tags. Beide Varianten vollständig
    auszugeben wäre der verbreitete Weg, würde aber eingebettete Logos
    (Base64) verdoppeln.

    VML kann nicht mitwachsen — `roundrect` braucht eine feste Breite. Ohne
    Breitenangabe entfällt der VML-Teil, und Outlook zeigt den Kasten eckig;
    das ist der ehrlichere Ausgang gegenüber einer geratenen Breite.
    """
    kinder = b.get("children") or []
    ni = indent + 4
    inner = _render_blocks(kinder, g, ni + 2)
    if not inner.strip():
        return ""

    bw = max(0, min(12, _ganzzahl(b.get("border_width"), 1)))
    bc = _farbe(b.get("border_color"), "#e2e8f0", g)
    radius = max(0, min(40, _ganzzahl(b.get("radius"), 0)))
    innen = max(0, min(60, _ganzzahl(b.get("padding"), 12)))
    # Waagerechter Innenabstand getrennt einstellbar. Hinweisbänder brauchen
    # ihn breiter als hoch (6px/14px) — mit einem einzigen Wert wird das Band
    # entweder zu hoch oder der Text klebt am Rand.
    innen_x = b.get("padding_x")
    innen_x = innen if innen_x in (None, "") else max(0, min(60, _ganzzahl(innen_x, innen)))
    gefuellt = bool(b.get("filled"))
    fill = _farbe(b.get("fill_color"), "#ffffff", g) if gefuellt else ""
    breite = max(0, _ganzzahl(b.get("width"), 0))          # 0 = automatisch
    # Auf welchen Seiten der Rahmen sitzt. "all" ist der Vorgabefall; ein
    # einzelner farbiger Balken links ist die uebliche Form fuer Hinweisbaender
    # und laesst sich mit einem umlaufenden Rahmen nicht nachbilden.
    seite = str(b.get("border_side") or "all").lower()
    if seite not in ("all", "left", "right", "top", "bottom"):
        seite = "all"

    td_style = [f"padding:{innen}px {innen_x}px" if innen_x != innen
                else f"padding:{innen}px"]
    if bw:
        kante = {"all": "border", "left": "border-left", "right": "border-right",
                 "top": "border-top", "bottom": "border-bottom"}[seite]
        td_style.append(f"{kante}:{bw}px solid {bc}")
    if radius:
        td_style.append(f"border-radius:{radius}px")
    if gefuellt:
        td_style.append(f"background-color:{fill}")
    tab_style = f"width:{breite}px" if breite else ""

    p2 = " " * ni
    # VML braucht eine feste Breite UND zeichnet immer umlaufend: ein
    # einseitiger Balken wuerde in Outlook zum Rahmen ringsum, also das
    # Gegenteil der Absicht. Dann lieber ohne VML (Outlook zeigt eckig).
    mso = radius and breite and seite == "all"
    teile = [f"{pad}<tr>", f"{pad}  <td style=\"padding:0\">"]

    if mso:
        # arcsize ist ein Anteil der HALBEN kürzeren Seite — bei einem
        # Signaturkasten also der Höhe, nicht der Breite. Die Höhe entsteht
        # erst beim Rendern und ist hier nicht bekannt; über die Breite
        # gerechnet käme bei 8px Radius auf 520px Breite ~3% heraus, was in
        # Outlook praktisch eckig aussieht — also das Gegenteil der Absicht.
        #
        # Daher eine benannte Schätzung: Innenabstand oben und unten plus rund
        # 80px Inhalt (Name, Funktion, Kontaktzeile — der übliche Fall). Der
        # Radius in Outlook ist damit angenähert, nicht exakt; die Alternative
        # wäre, die Höhe im Editor abzufragen, was für den Gewinn zu viel
        # verlangt wäre.
        hoehe_geschaetzt = 2 * innen + 80
        kurze_seite = min(breite, hoehe_geschaetzt)
        arc = max(1, min(50, round(radius / kurze_seite * 200)))
        teile += [
            f"{p2}<!--[if mso]>",
            f'{p2}<v:roundrect xmlns:v="urn:schemas-microsoft-com:vml"'
            f' xmlns:w="urn:schemas-microsoft-com:office:word" arcsize="{arc}%"'
            f' style="width:{breite}px" strokeweight="{bw}px" strokecolor="{bc}"'
            f' stroked="{"t" if bw else "f"}" fillcolor="{fill or "#ffffff"}"'
            f' filled="{"t" if gefuellt else "f"}">',
            f'{p2}<v:textbox inset="{innen_x}px,{innen}px,{innen_x}px,{innen}px"'
            f' style="mso-fit-shape-to-text:true">',
            f"{p2}<![endif]-->",
            f"{p2}<!--[if !mso]><!-->",
        ]
    # Rahmen-Tabelle nur für die übrigen Programme: in Outlook zeichnet das
    # roundrect den Rahmen, eine zweite Tabelle mit `border` ergäbe dort einen
    # eckigen Rahmen INNERHALB des runden.
    teile += [
        f'{p2}<table cellpadding="0" cellspacing="0" border="0"'
        # Schrift IMMER mitgeben (verschachtelte Tabelle, siehe _erbstil),
        # Breite nur wenn gesetzt.
        + f' style="{_erbstil(g)}' + (f';{tab_style}' if tab_style else "") + '">',
        f'{p2}  <tr><td style="{";".join(td_style)}">',
    ]
    if mso:
        teile.append(f"{p2}<!--<![endif]-->")
    # Diese Tabelle sehen BEIDE — sie trägt die Zeilen der Kinder. Läge sie im
    # !mso-Zweig, stünden die <tr> in Outlook ohne Tabelle in der v:textbox.
    teile += [
        f'{p2}  <table cellpadding="0" cellspacing="0" border="0" style="{_erbstil(g)}">',
        inner,
        f"{p2}  </table>",
    ]
    if mso:
        teile.append(f"{p2}<!--[if !mso]><!-->")
    teile += [
        f"{p2}  </td></tr>",
        f"{p2}</table>",
    ]
    if mso:
        teile += [
            f"{p2}<!--<![endif]-->",
            f"{p2}<!--[if mso]>",
            f"{p2}</v:textbox></v:roundrect>",
            f"{p2}<![endif]-->",
        ]
    teile += [f"{pad}  </td>", f"{pad}</tr>"]
    return "\n".join(teile)


def _badge(b, g, pad, _ind):
    """Farbiges Etikett mit anschliessendem Text — die Form „RSS  Neue Beiträge …".

    Warum ein eigener Baustein und nicht Freitext: Das Etikett besteht aus sechs
    zusammengehoerigen Angaben (Hintergrund, Schriftfarbe, Groesse, Innenabstand,
    Eckenrundung, Laufweite), die nur in dieser Kombination wie ein Etikett
    aussehen. Als Freitext muesste sie jedes Mal von Hand getroffen werden, und
    eine spaetere Farbaenderung waere in jeder Vorlage einzeln nachzuziehen.

    `display:inline-block` haelt Outlook nicht durch; `vertical-align:middle`
    sorgt dafuer, dass das Etikett auch dort auf der Textlinie sitzt statt
    darunter zu haengen.
    """
    text = _htmllib.escape(b.get("label") or "NEU")
    dahinter = (b.get("html") or "").strip()
    hg = _farbe(b.get("badge_color"), "#2563eb", g)
    vg = _farbe(b.get("label_color"), "#ffffff", g)
    groesse = _laenge(b.get("size")) or "8pt"
    radius = max(0, min(20, _ganzzahl(b.get("radius"), 2)))
    etikett = (
        f'<span style="display:inline-block;background:{hg};color:{vg};'
        f'font-size:{groesse};font-weight:700;padding:1px 5px;'
        f'border-radius:{radius}px;letter-spacing:.04em;'
        f'vertical-align:middle;margin-right:6px">{text}</span>'
    )
    return f'{pad}<tr><td style="padding:0">{etikett}{dahinter}</td></tr>'


_HTML_RENDERERS = {
    "greeting": _greeting,
    "spacer": _spacer,
    "name_field": _field,
    "field": _field,
    "divider": _divider,
    "phone": _phone,
    "mobile": _phone,
    "email_link": _email_link,
    "web_link": _web_link,
    "logo": _logo,
    "booking_link": _booking_link,
    "social": _social,
    "freetext": _freetext,
    "text": _text,
    "two_col": _two_col,
    "box": _box,
    "badge": _badge,
    "address": _anschrift,
}


# ── Plaintext renderers ────────────────────────────────────────────────────────

def _link_zeile_txt(b, path: str, praefix_vorgabe: str = "",
                    anzeige_vorgabe: str = "") -> str:
    """Eine Link-Zeile im Textteil.

    Der Anzeigetext ERSETZT den Wert nur im HTML — dort steckt die Adresse im
    Verweis. Im Text gibt es keinen Verweis: würde er ersetzt, bliebe von
    "Schreib mir" keine Adresse übrig. Deshalb steht hier beides, der
    Anzeigetext übernimmt die Rolle des Vorsatzes, wenn kein Präfix gesetzt
    ist ("Termin buchen: https://…").
    """
    praefix, anzeige = _praefix_anzeige(b, praefix_vorgabe)
    anzeige = anzeige or anzeige_vorgabe
    vorsatz = praefix or (f"{anzeige}:" if anzeige else "")
    kopf = f"{vorsatz} " if vorsatz else ""
    return f"{{% if {path} %}}{kopf}{{{{ {path} }}}}{{% endif %}}"


def _nur_text(roh: str) -> str:
    """HTML zu Klartext: Tags entfernen UND Entities aufloesen.

    Ohne das Aufloesen stuende eine Entity — `&nbsp;` fuer einen festen
    Abstand, `&amp;` in „Tipps & Tools" — woertlich in der
    Nur-Text-Signatur: „Tipps &amp; Tools". Beim Empfaenger sieht das nach
    kaputter Software aus.

    Reihenfolge: erst Tags weg, dann Entities. Umgekehrt wuerde aus einem
    `&lt;b&gt;` im Text ein `<b>`, das die naechste Regel als Tag entfernt —
    aus einer harmlosen Zeichenfolge verschwaende so Inhalt.

    Derselbe Umwandler wie für handgeschriebene Vorlagen
    (`signature_engine.html_zu_text`): Ein eigener ließe Zeilenumbrüche,
    Einrückung des Quelltexts und geschützte Leerzeichen stehen — „mehr —
    \\n      blog.firma.example“ mitten im Satz. Der Parser löst Entities als
    TEXT auf, ein `&lt;b&gt;` bleibt also „<b>“ und verschwindet nicht.
    """
    import signature_engine
    return signature_engine.html_zu_text(roh or "").strip()


def _render_blocks_txt(blocks: list[dict], g: dict, lines: list[str]) -> None:
    for b in blocks:
        _render_block_txt(b, g, lines)


def _render_block_txt(b: dict, g: dict, lines: list[str]) -> None:
    beginn = len(lines)
    _render_block_txt_roh(b, g, lines)
    neu = lines[beginn:]
    if neu:
        lines[beginn:] = [_bedingt(b, "\n".join(neu))]


def _render_block_txt_roh(b: dict, g: dict, lines: list[str]) -> None:
    t = b.get("type", "")
    if t == "greeting":
        lines.append(b.get("text") or "Freundliche Grüße")
    elif t == "spacer":
        lines.append("")
    elif t in ("name_field", "field"):
        fname = b.get("field") or ("displayName" if t == "name_field" else "")
        path = _resolve_var(fname)
        if not path:
            return
        prefix = ((b.get("prefix") or "") + " ") if b.get("prefix") else ""
        val = "{{ " + path + " }}"
        if path in _ALWAYS_PRESENT:
            lines.append(f"{prefix}{val}")
        else:
            lines.append(f"{{% if {path} %}}{prefix}{val}{{% endif %}}")
    elif t == "address":
        for bed, ausdruck in _anschrift_zeilen(b):
            lines.append(f"{{% if {bed} %}}{{{{ {ausdruck} }}}}{{% endif %}}")
    elif t == "box":
        # Im Textteil gibt es keinen Rahmen — die Kinder erscheinen schlicht
        # untereinander. Eine Nachbildung aus +---+ bricht bei Proportional-
        # schrift und variablen Feldlängen ohnehin auseinander.
        _render_blocks_txt(b.get("children") or [], g, lines)
    elif t == "divider":
        lines.append("--")
    elif t in ("phone", "mobile"):
        fname = b.get("field") or ("mobilePhone" if t == "mobile" else "phone")
        path = _resolve_var(fname)
        if not path:
            return
        lines.append(_link_zeile_txt(b, path, "Mobil:" if t == "mobile" else "Tel:"))
    elif t == "email_link":
        path = _resolve_var(b.get("field") or "mail")
        if path:
            lines.append(_link_zeile_txt(b, path))
    elif t == "web_link":
        path = _resolve_var(b.get("field") or "website")
        if path:
            lines.append(_link_zeile_txt(b, path))
    elif t == "booking_link":
        lines.append(_link_zeile_txt(b, "user.bookingsUrl", anzeige_vorgabe="Termin buchen"))
    elif t == "social":
        url = b.get("url") or ""
        if url:
            praefix, anzeige = _praefix_anzeige(b)
            anzeige = anzeige or (b.get("platform") or "").capitalize() or "Link"
            vorsatz = praefix or f"{anzeige}:"
            lines.append(f"{vorsatz} {url}")
    elif t == "text":
        # Auszeichnung faellt weg. Ein Link wird „Text (Adresse)“, ausser die
        # Adresse steht schon im Text — dieselbe Regel wie
        # signature_engine.html_zu_text. Sonst fiele die Adresse weg, und „jetzt
        # lesen“ stuende im Nur-Text-Teil ohne Ziel.
        import signature_engine
        for zeile in (b.get("text") or "").splitlines() or [""]:
            klar = _AUS_LINK.sub(
                lambda m: m.group(1) + (f" ({m.group(2)})" if signature_engine
                                        ._ziel_fehlt_im_text(m.group(2), m.group(1)) else ""),
                zeile)
            klar = _AUS_FETT.sub(lambda m: m.group(1), klar)
            klar = _AUS_KURSIV.sub(lambda m: m.group(1), klar)
            klar = _AUS_FARBE.sub(lambda m: m.group(2), klar)
            # Leerraum wie im HTML zusammenfassen: Dort verschluckt der
            # Browser Einrückung und Mehrfach-Leerzeichen, und &nbsp; ist im
            # Nur-Text-Teil ohne Sinn. Der Zeilenwechsel bleibt (<br>).
            klar = " ".join(klar.split())
            if klar:
                lines.append(klar)
    elif t == "freetext":
        txt = _nur_text(b.get("html"))
        if txt:
            lines.append(txt)
    elif t == "badge":
        # Im Textteil bleibt vom Etikett nur sein Wort. In eckigen Klammern,
        # damit erkennbar bleibt, dass es eine Auszeichnung war und nicht der
        # Anfang des Satzes: "[RSS] Regelmäßig neue Beiträge …"
        wort = (b.get("label") or "").strip()
        rest = _nur_text(b.get("html"))
        zeile = " ".join(x for x in (f"[{wort}]" if wort else "", rest) if x)
        if zeile:
            lines.append(zeile)
    elif t == "two_col":
        _render_blocks_txt(b.get("left") or [], g, lines)
        _render_blocks_txt(b.get("right") or [], g, lines)
