import base64
import email
import email.encoders
import email.message
import email.mime.multipart
import email.mime.text
import email.mime.base
import html as _html_lib
import logging
import re
from copy import deepcopy

import loop_detector
import settings_store

log = logging.getLogger(__name__)

_PRESERVE_HEADERS = {
    "from", "to", "cc", "bcc", "subject", "message-id",
    "date", "reply-to", "in-reply-to", "references",
}


def _copy_msg_headers(src: email.message.Message,
                      dst: email.mime.multipart.MIMEMultipart) -> None:
    for key, val in src.items():
        if key.lower() in _PRESERVE_HEADERS:
            dst[key] = val


def _expand_tnef(msg: email.message.Message) -> email.message.Message:
    """
    Strip application/ms-tnef (winmail.dat) and replace it with proper MIME parts.

    Exchange Online wraps Outlook RTF messages in TNEF. The TNEF blob may carry
    an HTML body (MAPI_BODY_HTML) or only compressed RTF (MAPI_RTF_COMPRESSED).
    We try to use the HTML if it really is HTML; otherwise we fall back to the
    plain-text part already present in the outer MIME envelope.
    """
    if msg.get_content_maintype() != "multipart":
        return msg

    parts = msg.get_payload()
    if not isinstance(parts, list):
        return msg

    tnef_parts = [p for p in parts if p.get_content_type() == "application/ms-tnef"]
    if not tnef_parts:
        return msg

    try:
        from tnefparse import TNEF  # type: ignore[import]
    except ImportError:
        log.warning("tnefparse not installed — cannot decode winmail.dat, forwarding as-is")
        return msg

    try:
        t = TNEF(tnef_parts[0].get_payload(decode=True))
    except Exception as exc:
        log.warning("TNEF parse error: %s — forwarding as-is", exc)
        return msg

    plain_parts = [p for p in parts if p.get_content_type() == "text/plain"]
    # Exclude text/html: the outer MIME may carry a garbled/compressed HTML copy;
    # we always replace it with either the TNEF htmlbody or a plain-text rebuild.
    other_parts = [p for p in parts
                   if p.get_content_type() not in ("text/plain", "text/html", "application/ms-tnef")]

    # Anhänge aus der TNEF-Hülle. Eingebettete Bilder (im HTML per cid:
    # referenziert, etwa das Logo einer vom Add-in eingefügten Signatur) MÜSSEN
    # ihre Content-ID behalten und als Teil von multipart/related inline
    # bleiben. Als application/octet-stream-Anhang ohne Content-ID erschiene
    # das Bild als loser Anhang über der Mail, an seiner Stelle stünde „Das verknüpfte Bild kann nicht angezeigt werden“.
    inline_parts: list = []
    for att in t.attachments or []:
        data = getattr(att, "data", None)
        if not data:
            continue
        cid = _tnef_attr(att, 0x3712)                     # PR_ATTACH_CONTENT_ID
        mime = (_tnef_attr(att, 0x370E) or "").strip().lower()   # PR_ATTACH_MIME_TAG
        name = _tnef_attr(att, 0x3707) or getattr(att, "name", None) or "attachment"
        haupt, _, unter = mime.partition("/")
        if not (haupt and unter):
            import mimetypes
            haupt, _, unter = (mimetypes.guess_type(name)[0] or "application/octet-stream").partition("/")
        att_part = email.mime.base.MIMEBase(haupt, unter)
        att_part.set_payload(data)
        email.encoders.encode_base64(att_part)
        if cid:
            att_part.add_header("Content-ID", f"<{cid.strip('<>')}>")
            att_part.add_header("Content-Disposition", "inline", filename=name)
            inline_parts.append(att_part)
        else:
            att_part.add_header("Content-Disposition", "attachment", filename=name)
            other_parts.append(att_part)

    # Try to get a real HTML body from TNEF
    html_str: str | None = None
    html_raw = t.htmlbody
    if html_raw is not None:
        candidate: str = html_raw if isinstance(html_raw, str) else html_raw.decode("utf-8", errors="replace")
        # Validate: real HTML starts with '<' after optional whitespace/BOM
        if candidate.lstrip("﻿ \r\n\t").startswith("<"):
            html_str = candidate
        else:
            log.warning("TNEF htmlbody is not HTML (first bytes: %r) — ignoring", candidate[:40])

    if html_str is None:
        # No usable HTML: build a minimal HTML wrapper around the plain-text body
        if not plain_parts:
            log.warning("TNEF stripped but no plain-text part found — forwarding as-is")
            return msg
        plain_part = plain_parts[0]
        raw = plain_part.get_payload(decode=True)
        plain_text: str = (raw if isinstance(raw, str)
                           else (raw.decode(plain_part.get_content_charset() or "utf-8",
                                            errors="replace") if raw else ""))
        html_str = f"<html><body><pre>{_escape_html(plain_text)}</pre></body></html>"
        log.info("TNEF stripped, rebuilt HTML from plain-text body (%d chars)", len(plain_text))
    else:
        log.info("Decoded TNEF winmail.dat → HTML body (%d chars)", len(html_str))

    html_part = email.mime.text.MIMEText(html_str, "html", "utf-8")

    # Aufbau wie bei Outlook ohne TNEF:
    #   mixed( related( alternative(text, html), Bilder… ), Anhänge… )
    # Stufen ohne Inhalt entfallen.
    koerper: email.message.Message = email.mime.multipart.MIMEMultipart("alternative")
    for p in plain_parts:
        koerper.attach(p)
    koerper.attach(html_part)
    if inline_parts:
        rel = email.mime.multipart.MIMEMultipart("related")
        rel.attach(koerper)
        for p in inline_parts:
            rel.attach(p)
        koerper = rel
    if other_parts:
        new_msg: email.message.Message = email.mime.multipart.MIMEMultipart("mixed")
        new_msg.attach(koerper)
        for p in other_parts:
            new_msg.attach(p)
    else:
        new_msg = koerper
    _copy_msg_headers(msg, new_msg)  # type: ignore[arg-type]
    if inline_parts:
        log.info("TNEF: %d eingebettete(s) Bild(er) mit Content-ID übernommen", len(inline_parts))

    return new_msg


def _tnef_attr(att, prop: int) -> str:
    """MAPI-Eigenschaft eines TNEF-Anhangs als Text ('' wenn nicht vorhanden).
    tnefparse liefert Zeichenketten je nach Typ als str oder bytes, mit
    abschließendem NUL."""
    for a in getattr(att, "mapi_attrs", None) or []:
        if getattr(a, "name", None) == prop:
            try:
                wert = a.data
            except Exception:                                # noqa: BLE001
                return ""
            if isinstance(wert, list):
                wert = wert[0] if wert else ""
            if isinstance(wert, bytes):
                wert = wert.decode("utf-8", errors="replace")
            return str(wert or "").strip("\x00").strip()
    return ""


def _has_own_sig_in_compose_area(msg: email.message.Message) -> bool:
    """Return True if our gateway signature is already present in the COMPOSE area
    (before the first quote block) — e.g. inserted by the add-in. Detects all
    markers the add-in/gateway use: comment, class="exo-gateway-sig", and the
    exo-sig-s sentinel incl. the x_ prefix Exchange adds."""
    html = extract_html(msg)
    if not html:
        return False
    first_quote = _find_first_quote_wrapper_pos(html)
    area = html if first_quote is None else html[:first_quote]
    return hat_kennung(area)


def addin_bloecke_anzahl(msg: email.message.Message) -> int:
    """Wie viele Add-in-Signaturblöcke (Div mit der Kennung `exo-sig-s`, mit oder
    ohne x_-Präfix) stehen im Verfassenbereich? Mehr als einer heisst: Der Client
    hat beim Signaturwechsel einen alten Block nicht ersetzt (Outlook im Web nach
    teilweisem Löschen der Signatur), die Mail trägt zwei Signaturen."""
    html = extract_html(msg)
    if not html:
        return 0
    first_quote = _find_first_quote_wrapper_pos(html)
    bereich = html if first_quote is None else html[:first_quote]
    return len(_ADDIN_DIV_RE.findall(bereich))


def doppelte_addin_bloecke_melden(msg: email.message.Message, sender: str) -> int:
    """Protokolliert eine Zeile, wenn im Verfassenbereich mehr als ein Add-in-Block
    steht (siehe `addin_bloecke_anzahl`). Das Gateway ändert den Entwurf nicht — die
    Zeile macht sichtbar, dass ein Client den alten Block nicht entfernt hat."""
    n = addin_bloecke_anzahl(msg)
    if n > 1:
        log.warning("SIGNATUR doppelt im Entwurf von %s: %d Add-in-Blöcke (exo-sig-s) "
                    "— der Client hat den alten Block nicht entfernt", sender, n)
    return n


_ADDIN_DIV_RE = re.compile(r"""<div\b[^>]*\bid\s*=\s*["']?(?:x_)?exo-sig-s(?![\w-])["']?[^>]*>""",
                           re.IGNORECASE)


def _div_spanne(html: str, m: re.Match) -> tuple[int, int] | None:
    """(Anfang, Ende) des Divs, dessen öffnendes Tag `m` ist, samt verschachtelter
    Divs — None bei kaputtem HTML: lieber nichts anfassen."""
    lower = html.lower()
    pos, tiefe = m.end(), 1
    while tiefe:
        auf, zu = lower.find("<div", pos), lower.find("</div>", pos)
        if zu == -1:
            return None
        if auf != -1 and auf < zu:
            tiefe, pos = tiefe + 1, auf + 4
        else:
            tiefe, pos = tiefe - 1, zu + 6
    return m.start(), pos


def _addin_block_spanne(html: str) -> tuple[int, int] | None:
    """(Anfang, Ende) der Signatur des Add-ins (markiert(): Kommentar-Marker um
    `<div id="exo-sig-s">…</div>`) im Verfassenbereich — `None` = keine.
    Klassisches Outlook verwirft die Kommentare beim Verfassen, das Div mit
    seiner id überlebt — deshalb zuerst die Marker, sonst das Div samt
    verschachtelter Divs."""
    first_quote = _find_first_quote_wrapper_pos(html)
    bereich = html if first_quote is None else html[:first_quote]
    start = bereich.find(_SIG_MARKER_START)
    if start != -1:
        ende = html.find(_SIG_MARKER_END, start)
        if ende != -1 and (first_quote is None or ende < first_quote):
            return start, ende + len(_SIG_MARKER_END)
    m = _ADDIN_DIV_RE.search(bereich)
    if not m:
        return None
    return _div_spanne(html, m)


def _fremde_zeilen(block_html: str, vorlage_html: str) -> str:
    """Zeilen in der Signatur, die nicht aus ihrer Vorlage stammen — jemand hat sie hineingeschrieben.
    Als schlichte Absätze ("" = keine). Verglichen werden nur Buchstaben und Ziffern gegen den ganzen Text
    der Vorlage: Clients brechen anders um und ziehen Zellen zusammen. Steht die Vorlage nicht zur Hälfte darin
    (etwa inzwischen geändert), ist eigener Text nicht zu unterscheiden: dann "". Eine Zeile, die etwas aus der Vorlage
    enthält („Durchwahl 123, ab Mai 456“), entfällt ganz: Sie trüge deren Angaben sonst nach außen."""
    import html as _html

    def nur_zeichen(t: str) -> str:
        return "".join(z for z in t if z.isalnum()).casefold()
    if anteil_enthalten(block_html, vorlage_html) < 0.5:
        return ""
    bekannt = nur_zeichen(_klartext(vorlage_html))
    vorlage_zeilen = [nur_zeichen(z) for z in text_zeilen(vorlage_html)]
    worte = {nur_zeichen(w) for w in _klartext(vorlage_html).split()} - {""}

    def eigen(zeile: str) -> bool:
        z = nur_zeichen(zeile)
        eigene_worte = [w for w in (nur_zeichen(w) for w in zeile.split()) if w]
        return (bool(z) and z not in bekannt and not any(v and v in z for v in vorlage_zeilen)
                and sum(w in worte for w in eigene_worte) * 2 < len(eigene_worte))
    zeilen = sichtbare_zeilen(block_html)
    return "".join(f"<p>{_html.escape(z)}</p>" for z in zeilen if eigen(z))


def _addin_block_entfernen(html: str, vorlage_html: str = "") -> str | None:
    """Die Signatur des Add-ins aus dem Verfassenbereich entfernen (`None` =
    keine gefunden) — Spanne aus `_addin_block_spanne`. Mit `vorlage_html` bleibt
    stehen, was jemand in die Signatur geschrieben hat (`_fremde_zeilen`)."""
    spanne = _addin_block_spanne(html)
    if spanne is None:
        return None
    rest = _fremde_zeilen(html[spanne[0]:spanne[1]], vorlage_html) if vorlage_html else ""
    if rest:
        log.info("SIGNATUR: eigener Text in der ersetzten Signatur bleibt in der Mail")
    return html[:spanne[0]] + rest + html[spanne[1]:]


def addin_signatur_html(msg: email.message.Message) -> str:
    """HTML der vom Add-in gesetzten Signatur im Verfassenbereich ("" = keine)."""
    html = extract_html(msg)
    spanne = _addin_block_spanne(html) if html else None
    return html[spanne[0]:spanne[1]] if spanne else ""


_ZUSATZ_DIV_RE = re.compile(
    r"""<div\b[^>]*\bid\s*=\s*["']?(?:x_)?exo-zusatz-s(?![\w-])["']?[^>]*>""", re.IGNORECASE)


def _zusatz_spanne(html: str) -> tuple[int, int] | None:
    """Wie `_addin_block_spanne`, für den Zusatz (Banner/Disclaimer) des Add-ins."""
    first_quote = _find_first_quote_wrapper_pos(html)
    bereich = html if first_quote is None else html[:first_quote]
    start = bereich.find(_ZUSATZ_MARKER_START)
    if start != -1:
        ende = html.find(_ZUSATZ_MARKER_END, start)
        if ende != -1 and (first_quote is None or ende < first_quote):
            return start, ende + len(_ZUSATZ_MARKER_END)
    m = _ZUSATZ_DIV_RE.search(bereich)
    if not m:
        return None
    return _div_spanne(html, m)


def zusatz_teil_spanne(html: str, slot: str) -> tuple[int, int] | None:
    """Spanne von Banner oder Disclaimer des Add-ins (`exo-zusatz-<slot>`) im Verfassenbereich."""
    grenze = _find_first_quote_wrapper_pos(html)
    m = re.search(r"""<div\b[^>]*\bid\s*=\s*["']?(?:x_)?exo-zusatz-""" + re.escape(slot)
                  + r"""(?![\w-])["']?[^>]*>""", html if grenze is None else html[:grenze], re.IGNORECASE)
    return _div_spanne(html, m) if m else None


def steht_im_entwurf(html: str, teil_html: str) -> bool:
    """Steht der Text von `teil_html` (≥ 80 % der Zeilen) im Verfassenbereich?"""
    grenze = _find_first_quote_wrapper_pos(html)
    return _anteil_vorhanden(teil_html, html if grenze is None else html[:grenze])


def _anteil_vorhanden(teil_html: str, in_html: str) -> bool:
    """Stehen mindestens 80 % der sichtbaren Textzeilen von `teil_html` in `in_html`?"""
    gesucht = set(text_zeilen(teil_html))
    return bool(gesucht) and len(gesucht & set(text_zeilen(in_html))) / len(gesucht) >= 0.8


def zusatz_im_entwurf(msg: email.message.Message, teile: list[dict],
                      geloescht_lassen: frozenset | set = frozenset(),
                      geloescht: list | None = None) -> dict[str, str]:
    """Welche der Zusätze `teile` (signature_engine.zusatz_teile) das Add-in schon
    in den Verfassenbereich gesetzt hat — {Slot: Weg}. Drei Wege, jeder allein
    genügt, weil keiner überall greift:

    * "kopf":    Kopf `X-Exo-Sig-Zusatz` (nicht auf Outlook mobil),
    * "marker":  Markierung/Div des Zusatzes im Verfassenbereich (Classic
                 verwirft Kommentare, das Div mit id bleibt) und der Text des
                 Teils steht darin — oder der Teil hat keinen Text (nur Bild)
                 und der markierte Block enthält ein Bild,
    * "text":    die Textzeilen des Teils (≥ 80 %) stehen im Verfassenbereich,
                 auch ohne jede Markierung. Ein Teil ganz ohne Text (nur Bild)
                 ist so nicht zu erkennen.

    Der Kopf allein sagt nur, dass das Add-in den Zusatz gesetzt HAT. Steht im
    Verfassenbereich danach weder Markierung noch Text, hat ihn jemand gelöscht:
    er gilt dann als nicht im Entwurf (das Gateway fügt ihn wieder an) — außer
    der Slot steht in `geloescht_lassen`. Ein Teil ohne Text lässt sich nicht
    am Inhalt prüfen; dort bleibt der Kopf maßgeblich. Gelöschte Slots landen
    in `geloescht` (für die Protokollzeile), auch die, die gelöscht bleiben.
    """
    import addin_block
    import sig_thread
    kopf = sig_thread.addin_zusatz(msg)
    html = extract_html(msg) or ""
    first_quote = _find_first_quote_wrapper_pos(html) if html else None
    bereich = html if first_quote is None else html[:first_quote]
    spanne = _zusatz_spanne(html) if html else None
    block = html[spanne[0]:spanne[1]] if spanne else ""
    gefunden: dict[str, str] = {}
    if not html:
        # Nur-Text-Mail: Der Zusatz steht als Text da oder gar nicht.
        for t in teile:
            if _klartext_zeilen(t.get("txt") or "") and text_block_im_entwurf(msg, [t["txt"]]):
                gefunden[t["slot"]] = "text"
            elif t["slot"] in kopf:
                if geloescht is not None:
                    geloescht.append(t["slot"])
                if t["slot"] in geloescht_lassen:
                    gefunden[t["slot"]] = "kopf"
        return gefunden
    for t in teile:
        if t["slot"] in kopf:
            ohne_text = not text_zeilen(t["html"])
            vorhanden = (ohne_text or (block and _anteil_vorhanden(t["html"], block))
                         or _anteil_vorhanden(t["html"], bereich)
                         or addin_block.enthaelt(bereich, addin_block.gesetzter_teil(msg, t["slot"])[1]))
            if not vorhanden and geloescht is not None:
                geloescht.append(t["slot"])
            if vorhanden or t["slot"] in geloescht_lassen:
                gefunden[t["slot"]] = "kopf"
        elif block and (_anteil_vorhanden(t["html"], block)
                        or (not text_zeilen(t["html"]) and "<img" in block.lower())):
            gefunden[t["slot"]] = "marker"
        elif _anteil_vorhanden(t["html"], bereich):
            gefunden[t["slot"]] = "text"
    return gefunden


def anteil_enthalten(block_html: str, vorlage_html: str, ohne_html: str = "") -> float:
    """Anteil der Textzeilen von `vorlage_html` (ohne die, die auch `ohne_html` hat), deren Buchstaben und Ziffern im
    Block stehen. Anders als beim Vergleich ganzer Zeilen zählt auch eine, die jemand verlängert hat."""
    def nur_zeichen(t: str) -> str:
        return "".join(z for z in t if z.isalnum()).casefold()
    gesucht = [z for z in map(nur_zeichen, set(text_zeilen(vorlage_html)) - set(text_zeilen(ohne_html))) if z]
    block = nur_zeichen(_klartext(block_html))
    return sum(z in block for z in gesucht) / len(gesucht) if gesucht else 0.0


def _html_teile(msg: email.message.Message):
    """(Teil, HTML, Zeichensatz) der HTML-Teile, die kein Anhang sind."""
    for teil in msg.walk():
        if teil.get_content_type() == "text/html" and not teil.is_multipart() and not ist_anhang(teil):
            roh = teil.get_payload(decode=True)
            if roh is not None:
                zs = teil.get_content_charset() or "utf-8"
                yield teil, roh.decode(zs, errors="replace"), zs


def interne_signatur_entfernen(msg: email.message.Message, vorlage_html: str, andere_html: str = "",
                               externe_behalten: bool = False) -> bool:
    """Die interne Signatur aus einer Mail nach außen nehmen: jeden Block im HTML (ein Client kann einen alten stehen
    lassen) und aus dem Textteil. Den gibt es nur als Abbild des HTML, deshalb entsteht er neu daraus. False = es steht
    noch eine Signatur da; dann darf die Mail nicht hinaus.

    Nach einem Empfängerwechsel kann die Signatur für externe Empfänger (`andere_html`) schon daneben stehen. Sie wird mit
    IHRER Vorlage verglichen und mitgenommen, sonst blieben ihre Zeilen als vermeintlich eigener Text stehen. Mit
    `externe_behalten` (das Gateway setzt keine eigene) bleibt sie, wo sie ist."""
    import secrets
    import interne_erkennung
    from signature_engine import html_zu_text
    platz, behalten = f"gwbleibt{secrets.token_hex(12)}", ""
    for _ in range(10):
        block = addin_signatur_html(msg)
        extern = bool(block and andere_html and ist_vorlage(block, andere_html, vorlage_html))
        if extern and externe_behalten and not behalten:
            for teil, html, zs in _html_teile(msg):
                if block in html:
                    behalten = block
                    _set_part_payload(teil, html.replace(block, f"<div>{platz}</div>", 1), zs)
                    break
            continue
        # Danach kann noch eine ohne Kennung dastehen (interne_erkennung): auch sie nehmen.
        if ((addin_signatur_entfernen(msg, andere_html if extern else vorlage_html) or not addin_signatur_html(msg))
                and not interne_erkennung.kennzeichnen(msg, vorlage_html, andere_html)):
            break
    if _has_own_sig_in_compose_area(msg):
        return False
    if behalten:
        for teil, html, zs in _html_teile(msg):
            if platz in html:
                _set_part_payload(teil, html.replace(f"<div>{platz}</div>", behalten, 1), zs)
    text = html_zu_text(extract_html(msg) or "")
    for teil in msg.walk():
        if teil.get_content_type() == "text/plain" and not teil.is_multipart() and not ist_anhang(teil):
            _set_part_payload(teil, text, "utf-8")
            teil.set_param("charset", "utf-8")
    return True


def ist_vorlage(block_html: str, gesucht_html: str, andere_html: str) -> bool:
    """Stammt die Add-in-Signatur `block_html` aus der Vorlage `gesucht_html`
    und nicht aus `andere_html`? Verglichen werden die sichtbaren Textzeilen
    (die Markierungen überstehen nicht jeden Client, der Text schon). Gilt,
    wenn mindestens 80 % der Zeilen der gesuchten Vorlage darin stehen UND der
    Anteil höher ist als bei der anderen — sonst nicht (im Zweifel nein)."""
    gesucht, andere = set(text_zeilen(gesucht_html)), set(text_zeilen(andere_html))
    block = set(text_zeilen(block_html))
    if not gesucht or not block:
        return False
    anteil = len(block & gesucht) / len(gesucht)
    anteil_andere = (len(block & andere) / len(andere)) if andere else 0.0
    return anteil >= 0.8 and anteil > anteil_andere


def eingebettete_bilder(msg: email.message.Message) -> list[tuple[str, str, bytes, str]]:
    """(Content-ID, Typ, Daten, Dateiname) jedes eingebetteten Bildes — Bildteile
    mit Content-ID, die nicht ausdrücklich „attachment“ sind."""
    teile = []
    for teil in msg.walk():
        cid = (teil.get("Content-ID") or "").strip().strip("<>").strip()
        if (not cid or teil.get_content_maintype() != "image"
                or "attachment" in (teil.get("Content-Disposition") or "").lower()):
            continue
        try:
            daten = teil.get_payload(decode=True)
        except Exception:                                   # noqa: BLE001
            daten = None
        if daten:
            teile.append((cid, teil.get_content_type(), daten, teil.get_filename() or cid))
    return teile


def cid_als_data(html: str, bilder) -> tuple[str, set[str]]:
    """„cid:…“-Verweise durch data:-URIs ersetzen — für jede Anzeige im Browser
    (Nachrichtenportal, Vorschau der Warteschlange), der cid: nicht kennt.
    Gibt das HTML und die Content-IDs zurück, die tatsächlich ersetzt wurden;
    die übrigen Bilder sind keine Einbettung, sondern Anhang."""
    import base64
    benutzt: set[str] = set()
    for cid, typ, daten, _name in bilder:
        # Grenze nach der ID: cid:logo@1 darf cid:logo@10 nicht treffen.
        muster = re.compile(r"cid:" + re.escape(cid) + r"(?=[\"'\s)>])", re.IGNORECASE)
        neu = muster.sub(f"data:{typ};base64,{base64.b64encode(daten).decode()}", html)
        if neu != html:
            html = neu
            benutzt.add(cid)
    return html, benutzt


def traegt_vorlage(block_html: str, vorlage_html: str, neutral_html: str) -> bool:
    """Trägt die Add-in-Signatur `block_html` die Vorlage `vorlage_html` für
    DIESES Postfach? `neutral_html` ist dieselbe Vorlage ohne die Daten des
    Postfachinhabers ({{ user.* }} leer, {{ bearbeiter.* }} unverändert); was
    nur dort fehlt (Name, Funktion, Telefon des Postfachs), unterscheidet die
    Postfächer. Davon müssen 80 % im Block stehen. Gemeinsame Zeilen wie Firma
    und Anschrift zählen nicht — sonst ginge die Signatur einer Person als die
    des geteilten Postfachs durch. Zeilen der schreibenden Person zählen
    ebenfalls nicht: Bei „Senden als“ kennt das Gateway sie nicht, das Add-in
    schon. Ohne unterscheidende Zeilen gilt die 80-%-Regel für die ganze
    Vorlage."""
    gesucht = set(text_zeilen(vorlage_html))
    block = set(text_zeilen(block_html))
    if not gesucht or not block:
        return False
    eigen = (gesucht - set(text_zeilen(neutral_html))) or gesucht
    return len(block & eigen) / len(eigen) >= 0.8


def addin_signatur_entfernen(msg: email.message.Message, vorlage_html: str = "") -> bool:
    """Signatur des Verfassen-Add-ins aus allen HTML-Teilen entfernen, damit
    das Gateway seine eigene Entscheidung einsetzen kann
    (ANTWORT_LETZTES_WORT=gateway). True = entfernt und keine mehr übrig.
    `vorlage_html`: die Signatur, wie das Add-in sie gesetzt hat; Text darüber hinaus bleibt.

    Der Textteil bleibt unberührt: Wie Outlook die Signatur dort abbildet, ist
    nicht festgelegt, und Raten wäre schlimmer als eine doppelte Zeile, die
    nur ein reiner Textleser sieht."""
    entfernt = False
    for teil in msg.walk():
        if teil.get_content_type() != "text/html" or teil.is_multipart():
            continue
        zeichensatz = teil.get_content_charset() or "utf-8"
        roh = teil.get_payload(decode=True)
        if roh is None:
            continue
        html = roh.decode(zeichensatz, errors="replace")
        neu = _addin_block_entfernen(html, vorlage_html)
        if neu is not None:
            _set_part_payload(teil, neu, zeichensatz)
            entfernt = True
    if entfernt:
        # Bilder der entfernten Signatur hängen seit v1.12.136 als Inline-Anhang
        # (gwsig-…) an — ohne Verweis erschienen sie beim Empfänger als lose Anhänge.
        import signatur_bilder
        signatur_bilder.verwaiste_entfernen(msg)
    return entfernt and not _has_own_sig_in_compose_area(msg)


def _has_sig_in_thread(msg: email.message.Message, sig_html: str = "",
                       nur_entwurf: bool = False) -> bool:
    """Steht die Signatur, die gerade eingefügt werden soll, schon in der Mail?

    Im Verfassenbereich zählt jede Gateway-Kennung (dort steht nur, was der
    Absender selbst eingefügt hat, etwa per Add-in). Im ZITAT nur ein
    markierter Block, der zu *sig_html* gehört (`_gehoert_dem_absender`).

    ⚠️ Jede Kennung irgendwo in der Mail genügt NICHT: Die Signatur eines
    Kollegen oder eines anderen Gateways im Zitat liesse die eigene ganz
    wegfallen — die Kennung ist für alle Absender dieselbe.

    *nur_entwurf*: Der Handler hat die Kette schon mit Absenderbindung geprüft
    (`kette_grund`) und will die volle Signatur; dann zählt nur der
    Verfassenbereich."""
    html = extract_html(msg)
    if not html:
        return False
    qpos = _find_first_quote_wrapper_pos(html)
    if hat_kennung(html if qpos is None else html[:qpos]):
        log.info("_has_sig_in_thread: Gateway-Kennung im Verfassenbereich — keine zweite Signatur")
        return True
    if nur_entwurf or qpos is None:
        return False
    if marker_im_zitat(html[qpos:], [text_zeilen(sig_html)]):
        log.info("_has_sig_in_thread: dieselbe Signatur steht markiert im Zitat — keine zweite")
        return True
    return False


def _strip_to_lines(h: str) -> str:
    """HTML → text, keeping block/line breaks so quoted header lines stay separate."""
    h = re.sub(r'(?is)<(style|script).*?</\1>', ' ', h)
    h = re.sub(r'(?i)<br\s*/?>', '\n', h)
    h = re.sub(r'(?i)</(p|div|tr|li|table)>', '\n', h)
    h = re.sub(r'<[^>]+>', '', h)
    import html as _H
    return _H.unescape(h)


def kette_grund(msg: email.message.Message, sender_addrs=(), zeilenlisten=(),
                merkmale=()) -> str:
    """Woran im ZITAT dieser Mail eine Signatur des Absenders zu lesen ist:
    "kennung" (markierter Block, der ihm gehört), "text" (Zeilen seiner
    Signatur) oder "" (nicht zu lesen → volle Signatur). Siehe
    `signatur_grund`.

    Nur das Zitat, nie die ganze Mail: Im Verfassenbereich steht womöglich die
    Client-Signatur des Absenders, und ein Textabgleich dort schlüge bei jeder
    Antwort an. Ohne erkanntes Zitat → "" (volle Signatur).

    Eine „Von:"-Zeile mit der Absenderadresse zählt bewusst nicht: Microsoft
    Bookings verschickt Benachrichtigungen VON der Adresse des Postfachs, ohne
    dass dessen Signatur darin stünde.
    """
    html = extract_html(msg) or ""
    if not html:
        return ""
    qpos = _find_first_quote_wrapper_pos(html)
    if qpos is None:
        return ""  # no quoted thread → sender's first contribution
    return signatur_grund(html[qpos:], zeilenlisten, list(merkmale) + list(sender_addrs or ()))


def sender_already_in_thread(msg: email.message.Message, sender_addrs=(),
                             zeilenlisten=(), merkmale=()) -> bool:
    """True, wenn im Zitat schon eine Signatur des Absenders steht — dann
    bekommt die Antwort die Antwort-Signatur statt des vollen Blocks."""
    return bool(kette_grund(msg, sender_addrs, zeilenlisten, merkmale))


_ZEILENENDE_RE = re.compile(r"<\s*(?:br|/p|/div|/tr|/td|/th|/li|/h[1-6])\b[^>]*>", re.I)
_TAG_RE = re.compile(r"<[^>]*>")
_LEERRAUM_RE = re.compile(r"\s+")
# Kürzere Zeilen („Mobil", „Gruss") kommen in fremdem Text zu leicht vor.
_ZEILE_MIN = 8


def _klartext(html_text: str) -> str:
    import html as _html
    return _LEERRAUM_RE.sub(" ", _html.unescape(_TAG_RE.sub(" ", html_text))).strip()


def sichtbare_zeilen(html_text: str) -> list[str]:
    """Der Text je sichtbarer Zeile. Ein Umbruch im QUELLTEXT ist nur Leerraum: Outlook bricht lange Absätze um, und ohne
    diese Regel zerfiele ein Satz in Stücke, die zu keiner Zeile einer Vorlage passen."""
    return [_klartext(z) for z in _ZEILENENDE_RE.sub("\n", _LEERRAUM_RE.sub(" ", html_text or "")).split("\n")]


def text_zeilen(sig_html: str) -> list[str]:
    """Sichtbare Textzeilen einer gerenderten Signatur, Leerraum vereinheitlicht
    — die Merkmale, an denen `signatur_zu_lesen` sie in einem Zitat erkennt."""
    return list(dict.fromkeys(z for z in sichtbare_zeilen(sig_html) if len(z) >= _ZEILE_MIN))


def _zeilen_treffer(text: str, zeilenlisten) -> bool:
    """Mindestens die Hälfte (mindestens zwei) der Zeilen EINER Signatur stehen
    in *text* (Klartext)."""
    listen = [z for z in zeilenlisten if len(z) >= 2]
    return any(sum(z in text for z in zeilen) >= max(2, (len(zeilen) + 1) // 2)
               for zeilen in listen)


def signatur_grund(region_html: str, zeilenlisten=(), merkmale=()) -> str:
    """Ist in *region_html* eine Signatur des Absenders zu lesen — und woran?

    EINE Prüfung für den Versand (Zitat der Antwort) und das Verfassen-Add-in
    (Text der beantworteten Mail). Zwei Merkmale:

    * "kennung": ein von diesem Gateway markierter Block, der dem ABSENDER
      gehört (`marker_im_zitat`). Die Kennung übersteht das Zitieren durch
      fremde Programme in der Regel nicht
      — und sie ist für jeden Absender dieselbe.
    * "text": der TEXT der Signatur — mindestens die Hälfte ihrer Zeilen,
      mindestens zwei, je Vorlage aus *zeilenlisten* (volle und
      Antwort-Signatur, siehe `signature_engine.erkennungs_zeilen`). Eine
      echte Antwort enthält fast alle Zeilen, eine Mail, die nur auf die
      signierte Mail verweist, ohne sie zu zitieren, keine.

    *merkmale*: Name und Adressen des Absenders
    (`signature_engine.erkennungs_merkmale`), für die Zuordnung eines
    markierten Blocks.

    Ein Verweis in References/In-Reply-To allein genügt NICHT: Er sagt, dass
    eine signierte Mail vorausging, nicht, dass die Signatur hier steht."""
    if marker_im_zitat(region_html, zeilenlisten, merkmale):
        return "kennung"
    if _zeilen_treffer(_klartext(region_html), zeilenlisten):
        return "text"
    return ""


def signatur_zu_lesen(region_html: str, zeilenlisten=(), merkmale=()) -> bool:
    return bool(signatur_grund(region_html, zeilenlisten, merkmale))


def _kennung_bloecke(region: str) -> list[str]:
    """Die von Gateway oder Add-in markierten Blöcke in *region*: vom
    Kommentar-Marker bis `exo-sig-end`, bzw. das Element mit id/Klasse samt
    verschachtelter Elemente gleichen Namens. Ohne Ende: bis zum Schluss."""
    bloecke = []
    lower = region.lower()
    for m in _KENNUNG_RE.finditer(region):
        if m.group(0).startswith("<!--"):
            ende = region.find(_SIG_MARKER_END, m.end())
            bloecke.append(region[m.end():ende if ende != -1 else len(region)])
            continue
        anfang = region.rfind("<", 0, m.start())
        tm = re.match(r"<\s*([a-z0-9]+)", lower[anfang:]) if anfang != -1 else None
        if not tm:
            continue
        name = tm.group(1)
        pos = lower.find(">", m.end())
        if pos == -1:
            continue
        pos, tiefe = pos + 1, 1
        auf_re = re.compile(r"<" + name + r"\b")
        while tiefe:
            zu = lower.find("</" + name, pos)
            auf = auf_re.search(lower, pos)
            if zu == -1:
                pos = len(region)
                break
            if auf and auf.start() < zu:
                tiefe, pos = tiefe + 1, auf.end()
            else:
                tiefe, pos = tiefe - 1, zu + len(name) + 2
        bloecke.append(region[anfang:pos])
    return bloecke


def _gehoert_dem_absender(block: str, zeilenlisten=(), merkmale=()) -> bool:
    """Gehört der markierte *block* dem Absender?

    Name und Adresse sind das Persönliche einer Signatur — Firma, Anschrift
    und Zentrale teilen Kollegen. Trägt die eigene Signatur Name oder Adresse
    (steht in *zeilenlisten*), muss der Block sie tragen. Sonst (Vorlage ohne
    beides, etwa ein Team-Postfach) zählt der Textabgleich wie beim Zitat.
    Ein geteiltes Postfach ist dabei EIN Absender: geprüft wird gegen das
    Postfach, nicht gegen die Person, die gerade schreibt."""
    text = _klartext(block)
    klein = text.lower()
    persoenlich = {m.strip().lower() for m in merkmale if m and len(m.strip()) >= 4}
    sig_text = " ".join(" ".join(z) for z in zeilenlisten).lower()
    traegt = [p for p in persoenlich if p in sig_text]
    if traegt:
        return any(p in klein for p in traegt)
    if any(len(z) >= 2 for z in zeilenlisten):
        return _zeilen_treffer(text, zeilenlisten)
    return bool(persoenlich) and any(p in klein for p in persoenlich)


def marker_im_zitat(region: str, zeilenlisten=(), merkmale=()) -> bool:
    """Steht in *region* ein von diesem Gateway markierter Block, der dem
    Absender gehört? Jede Kennung genügt nicht — sonst zählte die eines
    Kollegen oder eines anderen Gateways ebenso, und wer zum ersten Mal
    antwortete, bekäme die Antwort-Signatur."""
    return any(_gehoert_dem_absender(b, zeilenlisten, merkmale) for b in _kennung_bloecke(region))


def inject(
    msg: email.message.Message,
    sig_html: str,
    sig_txt: str,
    use_cid_images: bool = True,
    force: bool = False,
    zusatz: bool = False,
    kette_geprueft: bool = False,
) -> email.message.Message:
    """Signatur (oder mit `zusatz=True` nur Banner/Disclaimer) einfügen.

    `zusatz=True`: Es steht KEINE Gateway-Signatur an — sie ist schon da (Add-in),
    per #nosig abbestellt oder in einer Kette entfallen. Dann wird nichts
    entfernt (weder eigene noch Client-Signaturen), keine Doppel-Prüfung
    übersprungen, und der Block trägt eigene Marker (siehe _ZUSATZ_MARKER_START).

    `kette_geprueft=True`: Der Aufrufer hat schon mit Absenderbindung geprüft,
    ob die Signatur im Zitat steht (handler: `kette_grund`) — dann verhindert
    `SKIP_SIG_IN_THREAD` nur noch eine zweite im Verfassenbereich.
    """
    if zusatz:
        force = True
    # If a gateway signature exists anywhere in the thread (compose area or quoted
    # content from previous mails), don't inject another one — prevents stacking
    # in ping-pong threads. The existing SKIP_DUPLICATE_SIG setting additionally
    # checks only the compose area for stricter control when explicitly enabled.
    if not force and settings_store.get("SKIP_SIG_IN_THREAD") is not False \
            and _has_sig_in_thread(msg, sig_html, nur_entwurf=kette_geprueft):
        log.info("inject: SKIP_SIG_IN_THREAD — gateway sig already in thread, skipping injection")
        loop_detector.mark_as_signed(msg)
        return msg
    if not force and settings_store.get("SKIP_DUPLICATE_SIG") and _has_own_sig_in_compose_area(msg):
        log.info("Gateway signature already present in compose area — skipping injection (SKIP_DUPLICATE_SIG)")
        loop_detector.mark_as_signed(msg)
        return msg

    msg = _expand_tnef(msg)

    # For encrypted mails, keep data: URIs embedded in the HTML — openssl smime
    # -encrypt only includes the first MIME part inside the CMS envelope, so
    # CID-referenced image parts would be stripped and arrive as broken placeholders.
    # With data: URIs the HTML is self-contained and survives encryption intact.
    if use_cid_images:
        sig_html_cid, cid_images = _extract_cid_images(sig_html)
    else:
        sig_html_cid, cid_images = sig_html, []

    content_type = msg.get_content_type()

    if msg.get_content_maintype() == "multipart":
        _inject_into_multipart(msg, sig_html_cid, sig_txt, zusatz=zusatz)
        if cid_images:
            _attach_cid_images_to_msg(msg, cid_images)
    elif content_type == "text/html":
        src_charset = msg.get_content_charset() or "utf-8"
        payload = msg.get_payload(decode=True).decode(src_charset, errors="replace")
        if not zusatz:
            payload = _strip_client_sig_divs(payload, sig_html_cid)
            payload = _ohne_schon_vorhandene(payload, sig_html_cid)
        payload = _fix_lexware_format(payload, lexware=ist_lexware(msg))
        msg.set_param("charset", "utf-8")
        _neu = _append_html_sig(payload, sig_html_cid, zusatz)
        _waechter_nach_einfuegen(msg, payload, _neu, sig_html_cid, zusatz)
        _set_part_payload(msg, _neu, "utf-8")
        if cid_images:
            # Wrap single-part HTML message in multipart/related so images can attach
            new_msg = email.mime.multipart.MIMEMultipart("related")
            new_msg.set_param("type", "text/html")
            _copy_msg_headers(msg, new_msg)
            for key in _PRESERVE_HEADERS:
                while key in msg:
                    del msg[key]
            new_msg.attach(msg)
            for cid, mime_type, data in cid_images:
                new_msg.attach(_make_image_part(cid, mime_type, data))
            loop_detector.mark_as_signed(new_msg)
            return new_msg
    elif content_type == "text/plain":
        src_charset = msg.get_content_charset() or "utf-8"
        payload = msg.get_payload(decode=True).decode(src_charset, errors="replace")
        new_payload = _insert_txt_sig(payload, sig_txt) if sig_txt else payload
        was = "Banner/Disclaimer" if zusatz else "Signatur"
        if sig_txt:
            log.info("Nur-Text: %s eingefügt (%d Zeichen)", was, len(sig_txt))
        else:
            log.warning("Nur-Text: %s ohne Textfassung — nichts eingefügt", was)
        msg.set_param("charset", "utf-8")
        _set_part_payload(msg, new_payload, "utf-8")
    else:
        log.warning("Unhandled content type %s, forwarding as-is", content_type)

    loop_detector.mark_as_signed(msg)
    return msg


def _set_part_payload(part: email.message.Message, text: str, charset: str = "utf-8") -> None:
    # set_payload(str, charset) has a bug in Python's email library: when the
    # Charset object equals its own output charset string, body_encode() is
    # skipped and the raw string is stored while the CTE header still says
    # "base64". Decoding that later produces binary garbage.  Work around it by
    # setting raw bytes and letting encode_base64() do the encoding.
    while "Content-Transfer-Encoding" in part:
        del part["Content-Transfer-Encoding"]
    part.set_payload(text.encode(charset))
    email.encoders.encode_base64(part)


CID_GATEWAY = "@exo-signature-gateway"         # Content-IDs der Bilder, die das Gateway einbettet

_DATA_URI_RE = re.compile(
    r'src="data:(image/[^;"\s]+);base64,([A-Za-z0-9+/=\s]+)"',
    re.IGNORECASE,
)


def _extract_cid_images(
    html: str,
) -> tuple[str, list[tuple[str, str, bytes]]]:
    """Replace data: URI img sources with cid: refs. Returns (modified_html, [(cid, mime_type, bytes)])."""
    images: list[tuple[str, str, bytes]] = []
    counter = 0

    def _replacer(m: re.Match) -> str:
        nonlocal counter
        mime_type = m.group(1).lower()
        b64 = re.sub(r"\s", "", m.group(2))
        try:
            data = base64.b64decode(b64)
        except Exception:
            return m.group(0)
        counter += 1
        cid = f"sig-img-{counter}{CID_GATEWAY}"
        images.append((cid, mime_type, data))
        return f'src="cid:{cid}"'

    return _DATA_URI_RE.sub(_replacer, html), images


def _make_image_part(cid: str, mime_type: str, data: bytes) -> email.mime.base.MIMEBase:
    maintype, subtype = (mime_type.split("/", 1) + ["octet-stream"])[:2]
    part = email.mime.base.MIMEBase(maintype, subtype)
    part.set_payload(data)
    email.encoders.encode_base64(part)
    part.add_header("Content-ID", f"<{cid}>")
    part.add_header("Content-Disposition", "inline")
    return part


def ist_anhang(teil: email.message.Message) -> bool:
    """Ist der Teil ein Anhang (Disposition „attachment“ oder mit Dateiname) und nicht der Nachrichtentext?

    ⚠️ Nicht `get_param("attachment", header="content-disposition")`: Für „attachment“ liefert das den
    leeren String — und `not ''` ist wahr. Der alte Ausschluss griff nie, eine Textdatei als Anhang
    bekam die Signatur in den Inhalt geschrieben."""
    return teil.get_content_disposition() == "attachment" or bool(teil.get_filename())


def _find_html_part_with_parent(
    node: email.message.Message,
    parent: email.message.Message | None,
) -> tuple[email.message.Message | None, email.message.Message | None]:
    if (
        node.get_content_type() == "text/html"
        and not ist_anhang(node)
    ):
        return node, parent
    if node.get_content_maintype() == "multipart":
        for child in node.get_payload():  # type: ignore[union-attr]
            result, par = _find_html_part_with_parent(child, node)
            if result is not None:
                return result, par
    return None, None


def _attach_cid_images_to_msg(
    msg: email.message.Message,
    cid_images: list[tuple[str, str, bytes]],
) -> None:
    """Wrap the HTML body part in multipart/related and attach inline image parts."""
    html_part, parent = _find_html_part_with_parent(msg, None)
    if html_part is None or parent is None:
        log.warning("CID images: no HTML part with parent found — images not attached")
        return

    related = email.mime.multipart.MIMEMultipart("related")
    related.set_param("type", "text/html")
    related.attach(html_part)
    for cid, mime_type, data in cid_images:
        related.attach(_make_image_part(cid, mime_type, data))

    parent_payload: list = parent.get_payload()  # type: ignore[assignment]
    idx = parent_payload.index(html_part)
    parent_payload[idx] = related


def _inject_into_multipart(msg: email.message.Message, sig_html: str, sig_txt: str,
                           zusatz: bool = False) -> None:
    html_part = None
    txt_part = None

    for part in msg.walk():
        ct = part.get_content_type()
        if html_part is None and ct == "text/html" and not ist_anhang(part):
            html_part = part
        elif txt_part is None and ct == "text/plain" and not ist_anhang(part):
            txt_part = part

    log.info("_inject_into_multipart: html_part=%s txt_part=%s", html_part is not None, txt_part is not None)
    if html_part is not None and sig_html:
        src_charset = html_part.get_content_charset() or "utf-8"
        payload = html_part.get_payload(decode=True).decode(src_charset, errors="replace")
        if not zusatz:
            payload = _strip_client_sig_divs(payload, sig_html)
            ohne = _ohne_schon_vorhandene(payload, sig_html)
            if ohne != payload and txt_part is not None:
                from signature_engine import html_zu_text           # der Textteil ist das Abbild des HTML
                _set_part_payload(txt_part, html_zu_text(ohne), "utf-8")
                txt_part.set_param("charset", "utf-8")
            payload = ohne
        payload = _fix_lexware_format(payload, lexware=ist_lexware(msg))
        html_part.set_param("charset", "utf-8")
        _neu = _append_html_sig(payload, sig_html, zusatz)
        _waechter_nach_einfuegen(msg, payload, _neu, sig_html, zusatz)
        _set_part_payload(html_part, _neu, "utf-8")

    if txt_part is not None and sig_txt:
        src_charset = txt_part.get_content_charset() or "utf-8"
        payload = txt_part.get_payload(decode=True).decode(src_charset, errors="replace")
        txt_part.set_param("charset", "utf-8")
        _set_part_payload(txt_part, _insert_txt_sig(payload, sig_txt), "utf-8")


_CLIENT_SIG_DIV_IDS = [
    "ms-outlook-mobile-signature",
    "ms-outlook-mobile-body-separator-line",
]

# Words that appear in virtually every German/English email signature and therefore
# carry no discriminating power when comparing against the sender's template.
_SIG_FP_STOP = frozenset({
    "mailto", "http", "https",
    "regards", "with", "kind", "best", "sincerely",
    "mit", "freundlichen", "vielen", "lieben", "grüßen", "gruessen",
    "von", "und", "der", "die", "das",
})
_MIN_FP_MATCH_RATIO = 0.50   # ≥50 % of template tokens must appear in candidate
_MIN_FP_MATCH_COUNT = 2      # and at least 2 tokens in absolute terms


def _html_to_text(markup: str) -> str:
    """Strip HTML tags and unescape entities, return lowercased plain text."""
    text = re.sub(r'<[^>]+>', ' ', markup)
    text = _html_lib.unescape(text)
    return re.sub(r'\s+', ' ', text).strip().lower()


def _sig_fingerprint(sig_html: str) -> frozenset[str]:
    """Distil a set of distinctive tokens from the rendered signature HTML."""
    tokens = re.findall(r'[a-zA-Z0-9äöüÄÖÜß@.\-+]{4,}', _html_to_text(sig_html))
    return frozenset(t for t in tokens if t not in _SIG_FP_STOP)


def _matches_sig_fp(candidate_html: str, fp: frozenset[str]) -> bool:
    """Return True if *candidate_html* looks like the sender's signature template.

    If the fingerprint is too small to be reliable (< _MIN_FP_MATCH_COUNT tokens)
    we fall back to trusting the structural heuristic unconditionally.
    """
    if len(fp) < _MIN_FP_MATCH_COUNT:
        return True
    threshold = float(settings_store.get("SIG_STRIP_MIN_MATCH_PCT") or 50) / 100.0
    cand = set(re.findall(r'[a-zA-Z0-9äöüÄÖÜß@.\-+]{4,}', _html_to_text(candidate_html)))
    matches = fp & cand
    ratio = len(matches) / len(fp)
    log.info(
        "_strip_sig fp: %d/%d template tokens found in candidate (%.0f%% vs threshold %.0f%%) — %s",
        len(matches), len(fp), ratio * 100, threshold * 100,
        "STRIP" if ratio >= threshold else "KEEP (no match)",
    )
    return ratio >= threshold and len(matches) >= _MIN_FP_MATCH_COUNT


_LEXWARE_MARKER_RE = re.compile(r'id=["\']?templateBody["\']?', re.IGNORECASE)
# align="center" an JEDEM Element, nicht nur an <div>.
#
# Neuere Lexware-Vorlagen zentrieren ueber `<table align="center">` und
# verwenden weder <div align=center> noch <center> noch text-align. Eine
# Erkennung nur fuer <div> liesse solche Rechnungen zentriert.
#
# Die Ersetzung ist auf den Lexware-Block beschraenkt (Marker id="templateBody"
# wird vorher geprueft), trifft also keine fremden Layouttabellen.
#
# Der Wert ist auf `center` festgenagelt und der Ausdruck endet am Attribut:
# Er ersetzt NUR das Wort, nie einen Bereich. Das ist hier ausdruecklich
# wichtig — ein offener Ausdruck koennte ueber das Attributende hinaus
# greifen und Mailinhalt verschlucken.
_ALIGN_CENTER_RE = re.compile(
    r'(<(?:div|table|td|tr|p|th|tbody)\b[^>]*\balign\s*=\s*)(["\']?)center\2',
    re.IGNORECASE)
_CENTER_TAG_RE = re.compile(r'</?center\b[^>]*>', re.IGNORECASE)
# Alles, was den Text noch zentriert darstellen wuerde — fuer die Kontrolle
# NACH der Korrektur. Bewusst breiter als die Korrektur selbst: Was hier
# anschlaegt, ist ein Hinweis auf eine unbekannte Vorlagenfassung.
_RESTZENTRIERUNG_RE = re.compile(
    r'<\w+\b[^>]*\balign\s*=\s*["\']?center|<center\b|text-align\s*:\s*center',
    re.IGNORECASE)
# Zeilenhoehe, die nach der Korrektur noch ueber der Grenze liegt — dieselbe
# Absicht wie bei der Restzentrierung: eine neue Vorlagenfassung soll auffallen.
_RESTZEILENHOEHE_RE = re.compile(r"line-height\s*:\s*(1[4-9]\d|[2-9]\d\d)\s*%", re.IGNORECASE)
_LEXWARE_TD_OPEN_RE = re.compile(r'<td\b[^>]*\bid=["\']?templatebody["\']?[^>]*>', re.IGNORECASE)
# Wertezeichen bewusst ohne " < > — sonst läuft das Match bei leerem/abgeschnittenem
# Wert über das Attribut-Ende hinaus bis zum nächsten ';' (z.B. dem einer HTML-Entity
# wie &uuml; im Nachrichtentext) und verschluckt Mail-Inhalt.
_FONT_FAMILY_RE = re.compile(r'(font-family|mso-fareast-font-family|mso-bidi-font-family)\s*:\s*[^;<>"]+;', re.IGNORECASE)
_EMPTY_FONT_FAMILY_RE = re.compile(r'(?<![\w-])font-family\s*:\s*(?=[;"\'>])', re.IGNORECASE)
_FONT_SIZE_RE = re.compile(r'font-size\s*:\s*[0-9.]+(?:pt|px|em|rem)', re.IGNORECASE)
_EMPTY_P_BEFORE_CENTER_DIV_RE = re.compile(
    r'<p\b[^>]*>(?:\s|&nbsp;|<o:p>|</o:p>)*</p>\s*'
    r'(?=(?:<(?:div|table)\b[^>]*\balign\s*=\s*["\']?center|<center\b))',
    re.IGNORECASE | re.DOTALL,
)


def _fix_lexware_empty_p(html: str) -> str:
    """
    Lexware fügt einen leeren Absatz (nur &nbsp;) zwischen dem Metadaten-Block
    (Von:/Gesendet:/An:/Betreff:/Anlagen:/Signiert von:) und dem eigentlichen
    zentrierten Inhaltsblock ein — erzeugt eine sichtbare Leerzeile direkt über
    dem Anschreiben. Entfernt genau diesen leeren Absatz, sofern er unmittelbar
    vor dem zentrierten Lexware-Block steht. Läuft vor _fix_lexware_centering,
    solange der Block noch align=center ist (Erkennungsmerkmal).
    """
    if not _LEXWARE_MARKER_RE.search(html):
        return html
    fixed = _EMPTY_P_BEFORE_CENTER_DIV_RE.sub('', html)
    if fixed != html:
        log.info("_fix_lexware_empty_p: leerer Absatz vor Lexware-Inhaltsblock entfernt")
    return fixed


def _fix_lexware_centering(html: str) -> str:
    """
    Lexware zentriert den Nachrichtentext je nach Vorlagenalter unterschiedlich:
    ueber `<div align=center>`, ueber `<center>…</center>` oder — neuere
    Vorlagen — ueber `<table align="center">`. Erkennungsmerkmal ist in allen
    Faellen der Marker id="templateBody".

    Dreht jedes `align="center"` auf `left` und ersetzt `<center>`-Tags durch
    `<div>`, damit die Mail linksbuendig erscheint statt als schmale zentrierte
    Spalte.
    """
    if not _LEXWARE_MARKER_RE.search(html):
        return html

    def _to_left(m: re.Match) -> str:
        prefix, quote = m.group(1), m.group(2)
        return f"{prefix}{quote}left{quote}"

    fixed = _ALIGN_CENTER_RE.sub(_to_left, html)
    if fixed != html:
        log.info("_fix_lexware_centering: align=center auf left umgestellt")

    def _center_to_div(m: re.Match) -> str:
        return '</div>' if m.group(0).startswith('</') else '<div>'

    fixed2 = _CENTER_TAG_RE.sub(_center_to_div, fixed)
    if fixed2 != fixed:
        log.info("_fix_lexware_centering: <center>-Tags auf <div> umgestellt")

    # Nachrechnen: ist ueberhaupt noch etwas zentriert?
    #
    # Verlegt Lexware die Zentrierung (etwa von <div align=center> auf
    # <table align="center">), laeuft die Korrektur wirkungslos mit — die
    # Funktion laeuft ja, sie findet nur nichts mehr.
    #
    # Diese Meldung macht den naechsten Vorlagenwechsel sichtbar, statt ihn
    # still zu verschlucken. Sie aendert nichts, sie sagt nur Bescheid.
    if _RESTZENTRIERUNG_RE.search(fixed2):
        # Mitzaehlen, nicht nur protokollieren: Ueber die Zaehlung erscheint
        # der Fall im Tagesbericht.
        try:
            import stats
            stats.increment("lexware_unbekannt")
        except Exception:
            pass
        log.warning(
            "_fix_lexware_centering: nach der Korrektur ist noch Zentrierung "
            "im Lexware-Block — vermutlich eine neue Vorlagenfassung. "
            "Erste Fundstelle: %s",
            (_RESTZENTRIERUNG_RE.search(fixed2).group(0) or "")[:80])

    return fixed2


def _fix_lexware_font(html: str) -> str:
    """
    Normalisiert Schriftart/-größe im Lexware-Nachrichtentext (Zelle mit
    id="templateBody") auf Calibri 11pt. Behandelt zwei Fälle:
    1. Explizite font-family-Werte (z.B. Helvetica, Merriweather Sans) → Calibri
    2. Leere font-family-Deklaration (font-family: ohne Wert) → Calibri + 11pt
    Außerdem wird font-size in pt, px, em oder rem auf 11pt normalisiert.
    """
    lower = html.lower()
    m = _LEXWARE_TD_OPEN_RE.search(lower)
    if not m:
        return html
    tag_end = m.end()
    pos = tag_end
    depth = 1
    while pos < len(html) and depth > 0:
        next_open = lower.find('<td', pos)
        next_close = lower.find('</td>', pos)
        if next_close == -1:
            return html  # malformed — leave untouched
        if next_open != -1 and next_open < next_close:
            depth += 1
            pos = next_open + 3
        else:
            depth -= 1
            pos = next_close + 5
    end = pos
    region = html[tag_end:end]

    def _fam_repl(mm: re.Match) -> str:
        prop = mm.group(1)
        if prop.lower() == "font-family":
            return 'font-family:Calibri,sans-serif;'
        return f'{prop}:Calibri;'

    # Leere font-family: (kein Wert) ZUERST behandeln — Calibri + 11pt setzen,
    # damit der Wert-Regex danach nicht mehr auf den Leer-Fall treffen kann
    new_region = _EMPTY_FONT_FAMILY_RE.sub('font-family:Calibri,sans-serif; font-size:11.0pt; ', region)
    new_region = _FONT_FAMILY_RE.sub(_fam_repl, new_region)
    new_region = _FONT_SIZE_RE.sub('font-size:11.0pt', new_region)
    if new_region == region:
        return html
    log.info("_fix_lexware_font: Schrift im Lexware-Nachrichtentext auf Calibri 11pt normalisiert")
    return html[:tag_end] + new_region + html[end:]


_PADDING_RE = re.compile(r'(padding\s*:\s*)([^;\'"]+?)(;|(?=[\'"]))', re.IGNORECASE)


def _zero_horizontal_padding(value: str) -> str:
    """Zero the left/right components of a CSS padding shorthand, keep top/bottom."""
    parts = value.split()
    if len(parts) == 1:
        v = parts[0]
        return f"{v} 0 {v} 0"
    if len(parts) == 2:
        vert, _horiz = parts
        return f"{vert} 0 {vert} 0"
    if len(parts) == 3:
        top, _horiz, bottom = parts
        return f"{top} 0 {bottom} 0"
    if len(parts) == 4:
        top, _right, bottom, _left = parts
        return f"{top} 0 {bottom} 0"
    return value  # unexpected shorthand — leave untouched


def _fix_lexware_padding(html: str) -> str:
    """
    Lexware setzt auf mehreren verschachtelten Zellen horizontales Padding
    (z.B. padding:0cm 13.5pt 6.75pt 13.5pt) — das erzeugt einen sichtbaren
    Einzug, selbst nachdem die umgebenden <div align=center>-Blöcke schon
    auf left umgestellt sind. Nullt links/rechts, behält oben/unten für
    den vertikalen Abstand zwischen Absätzen.
    """
    if not _LEXWARE_MARKER_RE.search(html):
        return html

    def _repl(m: re.Match) -> str:
        prefix, value, terminator = m.group(1), m.group(2), m.group(3)
        new_val = _zero_horizontal_padding(value.strip())
        return f"{prefix}{new_val}{terminator}"

    fixed = _PADDING_RE.sub(_repl, html)
    if fixed != html:
        log.info("_fix_lexware_padding: horizontales Padding in Lexware-Struktur auf 0 gesetzt")
    return fixed


_EMPTY_TR_BEFORE_TEMPLATEBODY_RE = re.compile(
    r'<tr\b[^>]*>\s*<td\b[^>]*>\s*</td>\s*</tr>\s*'
    r'(?=<tr\b[^>]*>\s*<td\b[^>]*\bid=["\']?templatebody["\']?)',
    re.IGNORECASE | re.DOTALL,
)


def _fix_lexware_empty_row(html: str) -> str:
    """
    Lexware fügt vor dem eigentlichen Nachrichtentext (id="templateBody") oft
    eine komplett leere Tabellenzeile ein (<tr><td></td></tr> ohne Inhalt) —
    die erzeugt eine überflüssige Leerzeile direkt über dem Anschreiben.
    Entfernt genau diese leere Zeile, sofern sie unmittelbar vor templateBody steht.
    """
    if not _LEXWARE_MARKER_RE.search(html):
        return html
    fixed = _EMPTY_TR_BEFORE_TEMPLATEBODY_RE.sub('', html)
    if fixed != html:
        log.info("_fix_lexware_empty_row: leere Zeile vor Lexware-Nachrichtentext entfernt")
    return fixed


def _fix_lexware_top_gap(html: str) -> str:
    """
    Die erste verschachtelte Zelle direkt innerhalb von templateBody trägt bei
    Lexware oft noch reines padding-top (z.B. 6.75pt) — erzeugt einen kleinen
    Rest-Abstand direkt über dem Anschreiben, auch nach den anderen Korrekturen.
    Nullt nur den ersten (top-)Wert im padding-Shorthand der ERSTEN Zelle
    innerhalb von templateBody, lässt alle anderen Zellen unangetastet.
    """
    if not _LEXWARE_MARKER_RE.search(html):
        return html
    m = _LEXWARE_TD_OPEN_RE.search(html)
    if not m:
        return html
    tag_end = m.end()
    td_m = re.search(r'<td\b[^>]*style\s*=\s*[\'"][^\'"]*[\'"][^>]*>', html[tag_end:], re.IGNORECASE)
    if not td_m:
        return html
    abs_start = tag_end + td_m.start()
    abs_end = tag_end + td_m.end()
    segment = html[abs_start:abs_end]
    new_segment = re.sub(
        r'(padding\s*:\s*)([0-9.]+(?:pt|cm|px|em))(\s)',
        lambda mm: f"{mm.group(1)}0{mm.group(3)}",
        segment,
        count=1,
        flags=re.IGNORECASE,
    )
    if new_segment == segment:
        return html
    log.info("_fix_lexware_top_gap: padding-top der ersten templateBody-Zelle auf 0 gesetzt")
    return html[:abs_start] + new_segment + html[abs_end:]


# Zeilenhoehen ueber diesem Wert werden gesenkt. 150 % ist der Vorgabewert der
# Newsletter-Vorlage, die Lexware fuer Belege verwendet (erkennbar an den
# `mcn…`-Klassen — Mailchimps Namensschema). Fuer einen Rundbrief ist das
# richtig, fuer eine Rechnung zu luftig: zusammen mit den Doppelumbruechen
# zwischen den Absaetzen ergibt es drei volle Zeilenhoehen Abstand.
_ZEILENHOEHE_GRENZE = 140
_ZEILENHOEHE_ZIEL = 130
_LINE_HEIGHT_PROZENT_RE = re.compile(r"(line-height\s*:\s*)(\d+)(\s*%)", re.IGNORECASE)


def _fix_lexware_zeilenhoehe(html: str) -> str:
    """Zu grosse Zeilenhoehen im Lexware-Block auf ein Briefmass bringen.

    Nur Prozentwerte und nur solche oberhalb der Grenze: Absolute Angaben
    (`line-height:12px`) gehoeren zu Trennlinien und Abstandszellen, dort waere
    eine Aenderung ein Layoutfehler. Werte unterhalb der Grenze sind bereits
    briefartig und bleiben unangetastet.

    Der Ausdruck ersetzt ausschliesslich die Zahl zwischen `line-height:` und
    `%` — er kann keinen Inhalt verschlucken. Ein offener Ausdruck koennte
    ueber das Attributende hinaus bis zum Semikolon einer HTML-Entity im
    Fliesstext laufen.
    """
    if not _LEXWARE_MARKER_RE.search(html):
        return html

    geaendert = 0

    def _senken(m: re.Match) -> str:
        nonlocal geaendert
        wert = int(m.group(2))
        if wert < _ZEILENHOEHE_GRENZE:
            return m.group(0)
        geaendert += 1
        return f"{m.group(1)}{_ZEILENHOEHE_ZIEL}{m.group(3)}"

    neu = _LINE_HEIGHT_PROZENT_RE.sub(_senken, html)
    if geaendert:
        log.info("_fix_lexware_zeilenhoehe: %d Zeilenhoehe(n) auf %d%% gesenkt",
                 geaendert, _ZEILENHOEHE_ZIEL)
    # Dieselbe Kontrolle wie bei der Ausrichtung: Bleibt etwas ueber der Grenze,
    # hat die Vorlage eine Form, die dieser Ausdruck nicht kennt.
    if _RESTZEILENHOEHE_RE.search(neu):
        try:
            import stats
            stats.increment("lexware_unbekannt")
        except Exception:
            pass
        log.warning("_fix_lexware_zeilenhoehe: noch eine Zeilenhoehe ueber %d%% "
                    "im Lexware-Block — vermutlich eine neue Vorlagenfassung: %s",
                    _ZEILENHOEHE_GRENZE,
                    (_RESTZEILENHOEHE_RE.search(neu).group(0) or "")[:60])
    return neu


# ── Neue Lexware-Vorlage (E-Mail-Baukasten, seit November 2026) ─────────────
# Gerüst: body > div.es-wrapper-color[#F6F6F6] (+ VML-Hintergrund für Outlook)
# > table.es-wrapper 100% > … > table 600px weiß (align=center, bgcolor) > … >
# td (Text). Zielbild: Box weg — kein Rahmen, kein
# Hintergrund, keine Zentrierung, Schrift wie die übrigen Korrekturen; die
# Signatur sitzt nach dem letzten Text (_inhalts_container).
_LEXWARE_BAUKASTEN_RE = re.compile(r'class=["\'][^"\']*\bes-wrapper(?:-color)?\b', re.IGNORECASE)
_VML_HINTERGRUND_RE = re.compile(
    r'<!--\[if[^\]]*\]>\s*<v:background\b.*?</v:background>\s*<!\[endif\]-->', re.S | re.I)
_HINTERGRUND_ATTR_RE = re.compile(
    r'\s(?:bgcolor|background)\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s>]+)', re.I)
_HINTERGRUND_STIL_RE = re.compile(r'(?<![\w-])background(?:-color|-image)?\s*:[^;"\']*;?', re.I)
_BK_ALIGN_CENTER_RE = re.compile(r'(\balign\s*=\s*["\']?)center', re.I)
_TEXT_BK_ALIGN_CENTER_RE = re.compile(r'(text-align\s*:\s*)center', re.I)
_ZEILENHOEHE_PX_RE = re.compile(r'line-height\s*:\s*\d+(?:\.\d+)?px', re.I)
_MSO_EXAKT_RE = re.compile(r'mso-line-height-rule\s*:\s*exactly\s*;?', re.I)
_RESTHINTERGRUND_RE = re.compile(
    r'\sbgcolor\s*=|(?<![\w-])background(?:-color)?\s*:\s*(?!transparent|none|inherit)[^;"\']+|<v:background\b',
    re.I)


def _fix_lexware_baukasten(html: str) -> str:
    """Neue Lexware-Vorlage linksbündig als Geschäftsbrief: Rahmen, Hintergrund
    und Zentrierung weg, Schrift Calibri 11pt. Nur im <body>; der Kopf (CSS für
    Dunkelmodus und schmale Bildschirme) bleibt. Bleibt danach Zentrierung oder
    Hintergrund übrig, ist es eine weitere Vorlagenfassung → lexware_unbekannt."""
    m_body = re.search(r"<body\b[^>]*>", html, re.I)
    if not m_body or not _LEXWARE_BAUKASTEN_RE.search(html, m_body.end()):
        return html
    ende = html.lower().rfind("</body>")
    ende = ende if ende > m_body.end() else len(html)
    # Das <body>-Tag selbst gehört dazu (Schrift, Hintergrund im style).
    kopf, body, rest = html[:m_body.start()], html[m_body.start():ende], html[ende:]
    vorher = body
    body = _VML_HINTERGRUND_RE.sub("", body)
    body = _HINTERGRUND_ATTR_RE.sub("", body)
    body = _HINTERGRUND_STIL_RE.sub("", body)
    body = _BK_ALIGN_CENTER_RE.sub(r"\1left", body)
    body = _TEXT_BK_ALIGN_CENTER_RE.sub(r"\1left", body)
    body = _EMPTY_FONT_FAMILY_RE.sub("font-family:Calibri,sans-serif; font-size:11.0pt; ", body)
    body = _FONT_FAMILY_RE.sub(lambda mm: ("font-family:Calibri,sans-serif;"
                                           if mm.group(1).lower() == "font-family"
                                           else f"{mm.group(1)}:Calibri;"), body)
    body = _FONT_SIZE_RE.sub("font-size:11.0pt", body)
    body = _ZEILENHOEHE_PX_RE.sub("line-height:normal", body)
    body = _MSO_EXAKT_RE.sub("", body)
    if body != vorher:
        log.info("_fix_lexware_baukasten: Rahmen, Hintergrund und Zentrierung der "
                 "Lexware-Vorlage entfernt, Schrift auf Calibri 11pt")
    rest_fund = _RESTZENTRIERUNG_RE.search(body) or _RESTHINTERGRUND_RE.search(body)
    if rest_fund:
        try:
            import stats
            stats.increment("lexware_unbekannt")
        except Exception:                                          # noqa: BLE001
            pass
        log.warning("_fix_lexware_baukasten: nach der Korrektur ist noch Zentrierung "
                    "oder Hintergrund übrig — vermutlich eine neue Vorlagenfassung: %s",
                    rest_fund.group(0)[:80])
    return kopf + body + rest


def ist_lexware(msg: email.message.Message | None) -> bool:
    """Kommt die Mail aus Lexware Office? Erkannt am Kopf `X-Mailer: lxo` der
    GESAMTEN Mail — unabhängig vom Aufbau des HTML.

    Der Marker `id="templateBody"` der älteren Vorlage reicht nicht: Die
    neuere Vorlage (E-Mail-Baukasten, `es-wrapper`) hat ihn nicht. Hinge der
    Wächter `lexware_unbekannt` am selben Merkmal wie die Korrekturen, schwiege
    er genau dann, wenn sie ausfallen."""
    if msg is None:
        return False
    werte = msg.get_all("X-Mailer") or []
    return any(str(w).strip().lower().split()[:1] == ["lxo"] for w in werte if str(w).strip())


def _fix_lexware_format(html: str, lexware: bool = False) -> str:
    """Alle Lexware-Formatkorrekturen anwenden, falls aktiviert.

    Ausrichtung, Schrift, Zeilenhoehe, Padding, Leerzeilen — die Belege kommen
    aus einer Newsletter-Vorlage, deren Gestaltung fuer einen Geschaeftsbrief
    nicht passt und die sich in Lexware nicht aendern laesst.

    `lexware=True` (Aufrufer hat `ist_lexware(msg)` geprüft): Fehlt der Marker
    der bekannten Vorlage, ist das eine NEUE Vorlage — gezählt als
    `lexware_unbekannt` (Tagesbericht, Übersicht) und gewarnt. Jeder erkannte
    Beleg zählt als `lexware_belege` (Bezugsgröße).
    """
    if not settings_store.get("LEXWARE_FIX_FORMAT"):
        return html
    if lexware:
        try:
            import stats
            stats.increment("lexware_belege")
        except Exception:                                          # noqa: BLE001
            pass
        if not (_LEXWARE_MARKER_RE.search(html) or _LEXWARE_BAUKASTEN_RE.search(html)):
            try:
                import stats
                stats.increment("lexware_unbekannt")
            except Exception:                                          # noqa: BLE001
                pass
            log.warning("Lexware-Beleg (X-Mailer lxo) mit unbekannter Vorlage — "
                        "weder templateBody noch es-wrapper, die Lexware-Korrekturen "
                        "greifen nicht. Vermutlich eine neue Vorlagenfassung.")
    # Defensive: falls doch schon eine Gateway-Signatur im Text steckt (z.B. bei
    # SKIP_SIG_IN_THREAD=False), lieber nichts anfassen statt versehentlich in
    # bereits zitierten/quotierten Inhalt einzugreifen.
    if _SIG_MARKER_START in html:
        return html
    if lexware and not _LEXWARE_MARKER_RE.search(html):
        # Neue Vorlage nur bei als Lexware ERKANNTEN Belegen anfassen: die
        # Klasse es-wrapper verwenden auch andere Newsletter-Werkzeuge.
        html = _fix_lexware_baukasten(html)
    html = _fix_lexware_empty_p(html)
    html = _fix_lexware_centering(html)
    html = _fix_lexware_font(html)
    html = _fix_lexware_zeilenhoehe(html)
    html = _fix_lexware_padding(html)
    html = _fix_lexware_top_gap(html)
    html = _fix_lexware_empty_row(html)
    return html


def _strip_client_sig_divs(html: str, sig_html: str = "") -> str:
    """Signaturen entfernen, damit keine zwei untereinander stehen.

    Drei Aufgaben, und sie sind NICHT gleich riskant:

    1. Outlook **Mobile** — an bekannten Div-IDs, eindeutig. Schalter
       `STRIP_CLIENT_SIGS_MOBILE` (Vorgabe an — sicher).
    2. Eine **früher vom Gateway selbst** gesetzte Signatur — an unseren eigenen
       Markern, exakt.
    3. Outlook **Desktop** — Heuristik „der letzte namenlose Block ist wohl die
       Signatur". Die kann danebengreifen, deshalb Schalter
       `STRIP_CLIENT_SIGS_DESKTOP` (Vorgabe aus — „experimentell").

    ⚠️ Schritt 2 hängt bewusst an KEINEM der beiden Schalter. Er beschriftet das Entfernen
    fremder, geratener Signaturen — die eigene erkennen wir dagegen an einem
    Merkmal, das wir selbst gesetzt haben; dabei ist nichts zu raten und nichts
    falsch zuzuschneiden. Läge die Prüfung ganz oben, schaltete sie Schritt 2
    stillschweigend mit ab, obwohl die Beschriftung nur von Client-Signaturen
    spricht.

    Folgenlos wäre das, weil `inject()` vorher `SKIP_SIG_IN_THREAD` prüft und
    eine Nachricht mit vorhandenem Gateway-Merkmal gar nicht erst verarbeitet.
    Wer aber beides abschaltet, bekäme zwei Gateway-Signaturen — Riegel davor
    weg, Aufräumen dahinter weg.
    """
    mobile_an = settings_store.get("STRIP_CLIENT_SIGS_MOBILE") is not False
    desktop_an = settings_store.get("STRIP_CLIENT_SIGS_DESKTOP") is True
    lower = html.lower()
    # Outlook Mobile: divs with known IDs
    if mobile_an:
        for div_id in _CLIENT_SIG_DIV_IDS:
            pattern = re.compile(
                r'<div\b[^>]*\bid=["\']' + re.escape(div_id) + r'["\'][^>]*>',
                re.IGNORECASE,
            )
            m = pattern.search(lower)
            if not m:
                continue
            idx = m.start()
            tag_end = m.end()
            pos = tag_end
            depth = 1
            while pos < len(html) and depth > 0:
                next_open = lower.find('<div', pos)
                next_close = lower.find('</div>', pos)
                if next_close == -1:
                    break
                if next_open != -1 and next_open < next_close:
                    depth += 1
                    pos = next_open + 4
                else:
                    depth -= 1
                    pos = next_close + 6
            html = html[:idx] + html[pos:]
            lower = html.lower()

    # Prefer deterministic removal of our own previously-injected signature.
    # Only act if the marker appears BEFORE any quote-wrapper div (i.e. it is in
    # the compose area, not buried inside quoted thread history).
    marker_pos = html.find(_SIG_MARKER_START)
    if marker_pos != -1:
        first_quote = _find_first_quote_wrapper_pos(html)
        if first_quote is None or marker_pos < first_quote:
            end_pos = html.find(_SIG_MARKER_END, marker_pos)
            if end_pos != -1:
                end_pos += len(_SIG_MARKER_END)
                log.info(
                    "_strip_sig: marker-delimited gateway sig at pos %d..%d — removing deterministically",
                    marker_pos, end_pos,
                )
                return html[:marker_pos] + html[end_pos:]
            log.warning(
                "_strip_sig: start marker at %d without end marker — falling back to heuristic",
                marker_pos,
            )
    else:
        # Fallback: div sentinels survive Outlook editing even when comments are stripped.
        _m_s = _KENNUNG_ID_RE.search(html)
        attr_pos = _m_s.start() if _m_s else -1
        if attr_pos != -1:
            div_start = html.rfind('<', 0, attr_pos)
            first_quote = _find_first_quote_wrapper_pos(html)
            if first_quote is None or div_start < first_quote:
                e_attr = html.find(_SIG_DIV_ATTR_E, div_start)
                if e_attr != -1:
                    e_tag_end = html.find('>', e_attr)
                    if e_tag_end != -1:
                        e_close = html.find('</div>', e_tag_end)
                        if e_close != -1:
                            end_pos = e_close + len('</div>')
                            log.info(
                                "_strip_sig: div-sentinel gateway sig at pos %d..%d — removing",
                                div_start, end_pos,
                            )
                            return html[:div_start] + html[end_pos:]

    # Ab hier nur noch die ratende Desktop-Heuristik (3) — sie hängt am eigenen
    # Schalter STRIP_CLIENT_SIGS_DESKTOP. Schritt 2 oben ist bereits gelaufen.
    if not desktop_an:
        return html

    # Outlook desktop (Word editor): signature is the last top-level <div> inside
    # <div class="WordSection1"> that is NOT a known quote/forward wrapper.
    # Pass the sender's signature fingerprint so only divs that actually resemble
    # the expected signature are removed (guards against stripping user content).
    fp = _sig_fingerprint(sig_html) if sig_html else frozenset()
    html = _strip_wordsection_sig(html, fp)
    return html


# Top-level div IDs inside WordSection1 that are quote/forward wrappers,
# NOT the Outlook client signature.  Skip them so the actual trailing sig div
# is found and removed, and the quote block survives for _append_html_sig.
_QUOTE_WRAPPER_IDS = {"divrplyfwdmsg", "divtagdefaultwrapper", "divfwdmsg"}

# Marker comments injected around our signature so future gateway passes can
# locate and remove it deterministically instead of relying on heuristics.
_SIG_MARKER_START = "<!-- exo-sig-start -->"
_SIG_MARKER_END   = "<!-- exo-sig-end -->"
# Div ID sentinels used by the Outlook Add-in. Outlook's Word editor strips HTML
# comments during body editing, so the add-in also wraps in real elements whose
# id attributes survive editing. The gateway also checks these as fallback.
_SIG_DIV_ATTR_S = 'id="exo-sig-s"'
_SIG_DIV_ATTR_E = 'id="exo-sig-e"'
# Class sentinel added by the gateway to its injected sig wrapper div.
# Class attributes survive iOS Mail quoting (unlike HTML comments and custom IDs)
# and allow _has_sig_in_thread to detect a previous gateway sig even after iOS Mail
# has stripped the <!-- exo-sig-start --> comment.
_SIG_CLASS = "exo-gateway-sig"

# EINE Erkennung der Gateway-/Add-in-Kennzeichen, für jede Schreibweise —
# nicht nur feste Zeichenketten (`id="…"`, `id='…'`, `id="x_…"`), sondern auch
# die Form OHNE Anführungszeichen. So schreibt sie das klassische Outlook, wenn
# es eine Mail intern als TNEF (winmail.dat) verschickt: `<div id=exo-sig-s>`.
# Bliebe sie unerkannt, hängte das Gateway eine zweite Signatur an.
_KENNUNG_ID_RE = re.compile(r"""\bid\s*=\s*["']?(?:x_)?exo-sig-s(?![\w-])""", re.IGNORECASE)
_KENNUNG_RE = re.compile(
    r"""<!--\s*exo-sig-start\s*-->"""
    + r"""|\bid\s*=\s*["']?(?:x_)?exo-sig-s(?![\w-])"""
    + r"""|\bclass\s*=\s*(?:"[^"]*|'[^']*|)(?<![\w-])exo-gateway-sig(?![\w-])""",
    re.IGNORECASE)


def markiert(sig_html: str) -> str:
    """Signatur mit den Markierungen, an denen das Gateway sie wiedererkennt —
    EINE Quelle für Aufgabenbereich, Verfassen-Ereignis (webui/routen/addin)
    und die OWA-Signatur lokal (owa_signatur). Was so eingefügt wurde, erkennt
    `hat_kennung` im Verfassenbereich, und das Gateway setzt keine zweite.

    Outlook Classic compose getAsync strips: HTML comments, custom class attrs,
    <a name> anchors. id attrs on block elements survive in compose mode (only
    x_-prefixed in read/quote mode). Template has no inner divs → _matchCloseDiv
    is reliable. Comment/class markers kept as OWA fallback.
    """
    return (
        _SIG_MARKER_START
        + f'<div id="exo-sig-s" class="{_SIG_CLASS}">'
        + sig_html
        + "</div>"
        + _SIG_MARKER_END
    )


def zusatz_markiert(zusatz_html: str) -> str:
    """Banner/Disclaimer des Verfassen-Add-ins mit EIGENEN Markierungen (nicht
    denen der Signatur: sonst hielte das Gateway die Mail für signiert). Das
    Div mit id überlebt Outlook Classic wie `exo-sig-s`; Kommentar und Klasse
    sind der Rückhalt für OWA — dieselben wie beim Zusatz des Gateways."""
    return (_ZUSATZ_MARKER_START
            + f'<div id="exo-zusatz-s" class="{_ZUSATZ_CLASS}">'
            + zusatz_html
            + "</div>"
            + _ZUSATZ_MARKER_END)


def hat_kennung(text: str) -> bool:
    """Steht im Text ein Kennzeichen dieses Gateways (Kommentar-Marker, id des
    Add-in-Divs mit oder ohne x_-Präfix, Klasse) — in jeder Schreibweise?"""
    return bool(text) and _KENNUNG_RE.search(text) is not None

# Banner/Disclaimer OHNE Gateway-Signatur (Add-in-Signatur schon da, #nosig,
# Antwort in einer Kette). Bewusst EIGENE Kennung: Mit den Signatur-Markern
# hielte die nächste Antwort die Mail für signiert (Antwort-Signatur statt
# vollem Block), und `_strip_client_sig_divs` entfernte den Block beim
# nächsten Durchlauf als „alte Gateway-Signatur".
_ZUSATZ_MARKER_START = "<!-- exo-zusatz-start -->"
_ZUSATZ_MARKER_END = "<!-- exo-zusatz-end -->"
_ZUSATZ_CLASS = "exo-gateway-zusatz"

# Trennlinie zwischen Signatur und zitiertem Text.
#
# Form bewusst von Outlook für iOS/OWA übernommen — die setzen exakt dieses
# Element. Damit sieht die selbst gesetzte Linie genauso aus wie die, die andere
# Clients mitbringen, statt als zweite Gestaltung daneben zu stehen. Outlooks
# `tabindex="-1"` bleibt weg: Es steuert die Sprungreihenfolge im Editorfenster
# und hat in einer versendeten Nachricht keine Bedeutung.
_SIG_TRENNER = '<hr style="display:inline-block; width:98%">'

# Leerabsatz zwischen eingefügtem Block und Outlook-Desktop-Trenner.
#
# Outlook Classic (Word-Engine) zeichnet den `border-top` des Trenner-Divs NICHT,
# wenn unmittelbar davor eine Tabelle endet — und Signatur wie Banner enden mit
# einer. Im Browser ist der Strich da, in Outlook Classic fehlt er (dieselbe
# Mail ohne Absatz ohne Strich, mit Absatz mit Strich). Outlook selbst setzt an dieser Stelle immer
# einen leeren Absatz; genau den stellt das Gateway wieder her.
_DESKTOP_ABSTAND = '<p class="MsoNormal">&nbsp;</p>'


# OWA-Hülle `divtagdefaultwrapper`: Klassisches OWA (Exchange 2016/2019/SE
# lokal, früher auch Exchange Online) umschliesst damit den GANZEN eigenen Text
# einer Mail — samt der Signatur, die OWA einfügt. Aufbau (Exchange SE, neue
# Mail aus OWA): `<body><div id="divtagdefaultwrapper" …><p>Text</p>
# <div id="Signature"><!-- exo-sig-start -->…</div></div></body>`. Zitatgrenze
# ist sie nur, wenn sie zu einer ZITIERTEN Mail gehört, also hinter eigenem
# Text steht. Gälte jede als Grenze, wäre bei einer neuen Mail aus OWA lokal
# der ganze Rumpf „Zitat“, die von OWA eingefügte Signatur gälte als „Kennung
# im Zitat“ (Antwort-Signatur statt Überspringen), und das Gateway setzte
# seine Signatur samt Trennlinie ÜBER den Text.
# Das Verfassen-Add-in (addin_compose.html, _QUOTE_RES) lässt sie aus
# demselben Grund ganz weg.
_OWA_HUELLE_RE = re.compile(r'<div\b[^>]*\bid=["\'](?:x_)?divtagdefaultwrapper["\']', re.IGNORECASE)
_RUMPF_RE = re.compile(r"<body\b[^>]*>", re.IGNORECASE)
_UNSICHTBAR_RE = re.compile(r"(?is)<!--.*?-->|<(style|script|head|title)\b.*?</\1\s*>")


def _oeffnet_rumpf(html: str, pos: int) -> bool:
    """Steht vor *pos* im Rumpf nichts Sichtbares (kein Text, kein Bild)?"""
    b = _RUMPF_RE.search(html, 0, pos)
    vorher = _UNSICHTBAR_RE.sub("", html[b.end() if b else 0:pos])
    if re.search(r"<img\b", vorher, re.IGNORECASE):
        return False
    return not _klartext(vorher).replace("\xa0", "").strip()


def _owa_huelle_als_zitat(html: str) -> int | None:
    """Position der ersten OWA-Hülle, die ein Zitat einleitet — die Hülle um
    den eigenen Text (am Anfang des Rumpfs) zählt nicht. EINE Quelle für
    `_find_first_quote_wrapper_pos` und `_append_html_sig`."""
    for m in _OWA_HUELLE_RE.finditer(html):
        if not _oeffnet_rumpf(html, m.start()):
            return m.start()
    return None


def _find_first_quote_wrapper_pos(html: str) -> int | None:
    """Return the start position of the first quote-wrapper div in *html*, or None."""
    best: int | None = _owa_huelle_als_zitat(html)
    for wrap_id in _QUOTE_WRAPPER_IDS - {"divtagdefaultwrapper"}:
        pattern = re.compile(
            r'<div\b[^>]*\bid=["\'](?:x_)?' + re.escape(wrap_id) + r'["\']', re.IGNORECASE
        )
        m = pattern.search(html)
        if m:
            best = m.start() if best is None else min(best, m.start())
    # Outlook Desktop reply separator — same lookahead pattern as _append_html_sig
    m = re.search(
        r'<div\b[^>]*style=["\']'
        r'(?=[^"\']*\bborder\s*:\s*none\b)'
        r'(?=[^"\']*\bborder-top\s*:\s*solid\s+#[0-9a-fA-F]{3,6}\s+1[.\d]*pt\b)',
        html, re.IGNORECASE)
    if m:
        best = m.start() if best is None else min(best, m.start())
    return best


_TRENNER_STIL = re.compile(
    r'style=["\']'
    r'(?=[^"\']*\bborder\s*:\s*none\b)'
    r'(?=[^"\']*\bborder-top\s*:\s*solid\s+#[0-9a-fA-F]{3,6}\s+1[.\d]*pt\b)',
    re.IGNORECASE)


def _zitatblock_erkannt(html: str, pos: int) -> str | None:
    """Begründung, wenn das Div an *pos* ein Zitatblock oder Antworttrenner ist.

    Geprüft wird das Tag SELBST **und sein erstes Kind-Div**. Letzteres ist der
    Punkt: Outlook liefert den Trenner regelmässig eingepackt —

        <div><div style="border:none; border-top:solid #E1E1E1 1.0pt; …">

    — und das äussere Div ist dabei attributlos. Wer nur das äussere Tag ansieht,
    hält den ganzen Block für einen Signaturkandidaten. Da `_strip_wordsection_sig()`
    den LETZTEN unbenannten Block entfernt, verschwindet dann der zitierte Text
    des Gegenübers mit.

    ⚠️ Der Fingerprint-Abgleich rettet das NICHT verlässlich. Er prüft, ob ≥50 %
    der Signatur-Merkmale im Kandidaten vorkommen — nicht, ob der Kandidat
    überwiegend Signatur IST. Ein zitierter Block, in dem die eigene Signatur
    steht (Antwort auf die eigene Mail, also der Normalfall in einer Kette),
    erfüllt das mühelos. Bei Nachrichten mit `WordSection1` wählt die
    Struktur-Erkennung dann oft den falschen Block; der Fingerprint fängt nur
    einen Teil davon ab, im Rest würden zitierte Zeilen mit gelöscht.

    Eine Ebene genügt: Vor dem Trenner öffnet in solchen Nachrichten entweder
    kein Div oder genau eines; tiefere Verschachtelung ist nicht üblich.
    """
    for _ebene in (0, 1):
        ende = html.find(">", pos)
        if ende == -1:
            return None
        tag = html[pos:ende + 1]
        id_m = re.search(r'\bid=["\']([^"\']*)["\']', tag, re.IGNORECASE)
        if id_m:
            # `x_`-Präfix: das setzt Exchange beim Zitieren vor fremde IDs.
            div_id = id_m.group(1).lower()
            if div_id.removeprefix("x_") in _QUOTE_WRAPPER_IDS:
                return f"quote/forward div id={div_id!r}"
        if _TRENNER_STIL.search(tag):
            return "Outlook Desktop separator div"
        # Nächste Ebene nur, wenn unmittelbar ein Kind-Div folgt (nur Leerraum
        # dazwischen). Steht dort Text, ist es kein blosser Umschlag.
        kind = re.match(r'\s*<div\b', html[ende + 1:], re.IGNORECASE)
        if not kind:
            return None
        pos = ende + 1 + kind.start()
    return None


def _strip_wordsection_sig(html: str, sig_fingerprint: frozenset[str] = frozenset()) -> str:
    """Strip Outlook desktop signature from inside <div class="WordSection1">.

    Outlook always appends the signature as the LAST top-level <div> inside
    WordSection1.  Earlier unnamed divs may contain user content (e.g. text
    after a --- horizontal rule).  We therefore scan ALL top-level divs and
    remember the last unnamed one as the signature candidate.

    If *sig_fingerprint* is provided the candidate is only removed when its
    content matches ≥_MIN_FP_MATCH_RATIO of the template tokens — preventing
    accidental removal of user content that happens to sit in an unnamed div.
    """
    lower = html.lower()
    m = re.search(r'<div\b[^>]*\bclass=["\'][^"\']*wordsection1[^"\']*["\'][^>]*>',
                  lower)
    if not m:
        log.info("_strip_wordsection_sig: WordSection1 not found in %d-char HTML", len(html))
        return html

    inner_start = m.end()
    depth = 0
    pos = inner_start

    # Track the last unnamed (non-quote-wrapper) top-level div as the sig candidate.
    # Variables hold the open-tag position and close position of that candidate.
    cand_open: int | None = None       # position of the <div ...> opening tag
    cand_close: int | None = None      # position just past the matching </div>
    current_top_open: int | None = None  # open pos of the top-level div currently being scanned

    while pos < len(html):
        next_open = lower.find('<div', pos)
        next_close = lower.find('</div>', pos)
        if next_close == -1:
            break
        if next_open != -1 and next_open < next_close:
            if depth == 0:
                grund = _zitatblock_erkannt(html, next_open)
                if grund:
                    log.info("_strip_wordsection_sig: skipping %s at pos %d",
                             grund, next_open)
                    current_top_open = None  # not a sig candidate
                else:
                    current_top_open = next_open  # potential sig candidate
            depth += 1
            pos = next_open + 4
        else:
            if depth == 0:
                break  # closing tag of WordSection1 itself
            depth -= 1
            if depth == 0:
                # Just closed a top-level div
                if current_top_open is not None:
                    # This unnamed top-level div is now the most recent candidate
                    cand_open = current_top_open
                    cand_close = next_close + 6
                current_top_open = None
            pos = next_close + 6

    if cand_open is None:
        log.info("_strip_wordsection_sig: no sig candidate found in %d-char HTML", len(html))
        return html

    log.info(
        "_strip_wordsection_sig: sig candidate (last unnamed top-level div) at pos %d (WordSection1 end=%d)",
        cand_open, m.end(),
    )

    # Fingerprint guard: only remove the candidate if its content actually
    # resembles the sender's signature template.  Without a fingerprint (first
    # gateway pass with no sig_html supplied) we trust the structural heuristic.
    if sig_fingerprint and not _matches_sig_fp(html[cand_open:cand_close], sig_fingerprint):
        log.info(
            "_strip_wordsection_sig: candidate at %d does not match sig template — keeping (user content?)",
            cand_open,
        )
        return html

    # Also remove the immediately preceding empty MsoNormal paragraph
    sig_start = cand_open
    before = html[:sig_start]
    empty_p = re.search(
        r'<p\b[^>]*class=["\'][^"\']*MsoNormal[^"\']*["\'][^>]*>'
        r'\s*(?:<[^>]+>)*\s*(?:&nbsp;| )\s*(?:</[^>]+>\s*)*</p>\s*$',
        before, re.IGNORECASE)
    if empty_p:
        sig_start = empty_p.start()

    log.info(
        "_strip_wordsection_sig: removing %d chars (pos %d..%d)",
        cand_close - sig_start, sig_start, cand_close,
    )
    return html[:sig_start] + html[cand_close:]


def _insert_txt_sig(body: str, sig_txt: str) -> str:
    """Insert sig_txt before the quoted reply block in a plain-text body.

    Detects common attribution/quote patterns from iOS Mail, GMX, Outlook,
    and Thunderbird and places the signature before the first such line.
    Falls back to appending at the end when no quote is found.
    """
    lines = body.splitlines(keepends=True)

    _ATTRIBUTION_PREFIXES = (
        "> ",
        ">",
        "Am ",
        "On ",
        "Von: ",
        "From: ",
        "-----Original",
        "________________________________",
        "---",
    )

    insert_at = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if any(stripped.startswith(p) for p in _ATTRIBUTION_PREFIXES):
            # Walk back over blank lines so the sig is not separated from the body
            start = i
            while start > 0 and lines[start - 1].strip() == "":
                start -= 1
            insert_at = start
            break

    if insert_at is None:
        return body.rstrip("\n") + "\n\n" + sig_txt

    before = "".join(lines[:insert_at]).rstrip("\n")
    after = "".join(lines[insert_at:])
    return before + "\n\n" + sig_txt + "\n\n" + after


def _trennstelle(html: str, idx: int) -> tuple[int, str, str]:
    """Wo die Signatur hinkommt und ob sie eine eigene Trennlinie braucht.

    Liefert `(Einfügeposition, Trenner-HTML, Begründung)`.

    Hintergrund: Die Einfügestelle
    „direkt vor dem Zitat" ist richtig — aber ob dabei eine sichtbare Trennung
    zum zitierten Text entsteht, hängt davon ab, WIE der Client seinen Strich
    setzt:

    * **Outlook Desktop** hängt ihn als `border-top` an das Zitat-Div SELBST.
      Wer davor einfügt, schiebt den Strich mit nach unten — er trennt weiterhin
      Signatur und Zitat. Keine eigene Linie, aber ein Leerabsatz davor: Direkt
      nach einer Tabelle zeichnet Outlook Classic den Strich nicht.
    * **Outlook für iOS / OWA** setzen ein eigenständiges `<hr>` DAVOR. Wer vor
      dem Zitat einfügt, landet dahinter: Der Strich trennt dann den eigenen
      Text von der Signatur, und zwischen Signatur und Zitat klafft nichts.
      Deshalb hier vor den vorhandenen Strich einfügen — das braucht kein neues
      Element und kann keine zwei Linien erzeugen.
    * **Apple Mail, Gmail, Thunderbird** setzen gar keinen Strich
      (`<blockquote type="cite">`, `gmail_quote`, `moz-cite-prefix`). Nur hier
      wird selbst einer eingefügt.

    ⚠️ Die Unterscheidung ist NICHT „mobil gegen Desktop", sondern: gehört der
    Strich zum Zitatelement oder ist er ein eigenes Element davor. Genau daran
    scheitert die Annahme „mobile Clients setzen keine Linie" — Outlook für
    iOS setzt eine, sie würde nur überschrieben.
    """
    # a) Eigenständiger Strich unmittelbar davor → davor einfügen.
    #    Dazwischen dürfen nur Leerraum, <br> und leere Divs stehen (Outlook für
    #    iOS legt ein leeres `ms-outlook-mobile-signature`-Div an, wenn im Client
    #    keine Signatur gesetzt ist).
    vorher = re.search(
        r'<hr\b[^>]*>(?:\s|<br\s*/?>|<div\b[^>]*>\s*</div>)*$',
        html[:idx], re.IGNORECASE)
    if vorher:
        return vorher.start(), "", "vor vorhandenem <hr> des Clients"

    # b) Strich am Zitatelement selbst (Outlook Desktop) → keine eigene Linie,
    #    aber ein Leerabsatz davor — sonst zeichnet Outlook Classic den Strich
    #    nicht (siehe `_DESKTOP_ABSTAND`).
    tag_ende = html.find(">", idx)
    tag = html[idx:tag_ende + 1] if tag_ende != -1 else html[idx:idx + 400]
    if re.search(r'border-top\s*:\s*solid', tag, re.IGNORECASE):
        return idx, _DESKTOP_ABSTAND, "Zitatelement traegt den Strich selbst (Leerabsatz davor)"

    # b2) Der Strich steht INNEN, gleich zu Beginn des Zitatblocks (Outlook für
    #     iOS mit `mail-editor-reference-message-container`: der Container öffnet,
    #     darin steht sofort der <hr>). Von aussen ist er dann nicht zu sehen —
    #     dazwischen liegen nur Öffnungs-Tags, noch kein Inhalt.
    if re.match(r'(?:\s|<div\b[^>]*>)*<hr\b', html[idx:], re.IGNORECASE):
        return idx, "", "Strich steht am Anfang des Zitatblocks"

    # c) Kein Strich vorhanden → eigenen setzen.
    return idx, _SIG_TRENNER, "eigene Trennlinie eingefuegt"


# ── Innerster Inhalts-Container (Werkzeug-Mails mit Layout-Box) ──────────────
# Rechnungs-/Newsletter-Werkzeuge (etwa Lexware Office,
# Vorlage aus einem E-Mail-Baukasten) legen den Text in eine zentrierte Box
# fester Breite mit eigenem Hintergrund, umgeben von einem farbigen Rahmen:
#   body > div[Hintergrund] > table 100% > … > table 600px weiß > … > td (Text)
# Vor </body> eingefügt, stand die Signatur unter dem Rahmen — ausserhalb der
# Box, mit anderem Rand. Allgemeine Regel statt Sonderfall: Von <body> aus
# durch die Kette EINZELNER Hüllen absteigen (keine Geschwister, kein eigener
# Text) bis zum Element, in dem der Inhalt beginnt; enthält diese Kette eine
# Layout-Box (Tabelle, Breite, Hintergrund), kommt die Signatur ans Ende des
# innersten Containers. Ohne Layout-Box bleibt es bei „vor </body>“.
_INHALT_VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input",
                          "link", "meta", "param", "source", "track", "wbr"})
_INHALT_CONTAINER = frozenset({"div", "td", "th", "center", "section", "article", "main",
                               "body"})
_INHALT_HUELLE = _INHALT_CONTAINER | {"table", "tbody", "thead", "tr"}
_INHALT_TOKEN_RE = re.compile(
    r"<!--.*?-->|<!\[.*?\]>|<(style|script)\b[^>]*>.*?</\1\s*>"
    r"|<(/?)([a-zA-Z][\w:.-]*)((?:\"[^\"]*\"|'[^']*'|[^'\">])*)>",
    re.S)
_INHALT_BOX_RE = re.compile(
    r"\b(?:width|bgcolor|background)\s*=|style\s*=\s*[\"'][^\"']*"
    r"\b(?:width|max-width|background(?:-color)?)\s*:", re.I)


def _inhalts_container(html: str) -> tuple[int, str] | None:
    """(Einfügeposition, Tag) am Ende des innersten Inhalts-Containers, oder
    None, wenn der Inhalt in keiner Layout-Box steckt bzw. das Gerüst nicht
    sauber verschachtelt ist (dann gilt weiter „vor </body>“)."""
    m_body = re.search(r"<body\b[^>]*>", html, re.I)
    if not m_body:
        return None
    wurzel = {"tag": "body", "attr": "", "kinder": [], "text": False,
              "ende": None, "eltern": None}
    knoten = wurzel
    pos = m_body.end()
    for m in _INHALT_TOKEN_RE.finditer(html, pos):
        if html[pos:m.start()].replace("&nbsp;", "").strip():
            knoten["text"] = True
        pos = m.end()
        if m.group(3) is None:                     # Kommentar, bedingter Block, style/script
            continue
        zu, tag, attr = m.group(2), m.group(3).lower(), m.group(4) or ""
        if ":" in tag or tag in _INHALT_VOID:      # VML/Office-Namensräume, leere Tags
            if tag in _INHALT_VOID and tag != "br":
                knoten["text"] = True              # Bild/Linie ist sichtbarer Inhalt
            continue
        if not zu:
            if attr.rstrip().endswith("/"):
                continue
            neu = {"tag": tag, "attr": attr, "kinder": [], "text": False,
                   "ende": None, "eltern": knoten}
            knoten["kinder"].append(neu)
            knoten = neu
            continue
        if tag == "body":
            if knoten is not wurzel:
                return None                        # nicht sauber geschlossen
            wurzel["ende"] = m.start()
            break
        if knoten["tag"] != tag:
            return None                            # Verschachtelung unklar → nicht raten
        knoten["ende"] = m.start()
        knoten = knoten["eltern"]
    if wurzel["ende"] is None:
        return None

    kette = [wurzel]
    k = wurzel
    while not k["text"] and len(k["kinder"]) == 1 and k["kinder"][0]["tag"] in _INHALT_HUELLE:
        k = k["kinder"][0]
        kette.append(k)
    if not any(n["tag"] == "table" or _INHALT_BOX_RE.search(n["attr"]) for n in kette[1:]):
        return None
    for n in reversed(kette):
        if n["tag"] in _INHALT_CONTAINER and n is not wurzel and n["ende"] is not None:
            return n["ende"], n["tag"]
    return None


# Zitat-/Weiterleitungsgrenzen der bekannten Mail-Programme (siehe _zitatgrenze).
_QUOTE_PATTERNS = [
    (re.compile(r'<div\b[^>]*\bid=["\']divrplyfwdmsg["\']', re.IGNORECASE),
     "OWA reply separator"),
    (re.compile(r'<div\b[^>]*\bid=["\']x_divrplyfwdmsg["\']', re.IGNORECASE),
     "OWA reply separator (Exchange x_ prefix)"),
    (re.compile(r'<div\b[^>]*\bid=["\']divfwdmsg["\']', re.IGNORECASE),
     "OWA forward message"),
    # Outlook für iOS/Android klammert Strich UND Zitat in einen Container:
    #   <div id="mail-editor-reference-message-container"><hr …><div id="divRplyFwdMsg">
    # Vor dem Container einzufügen hält die Signatur ausserhalb des zitierten
    # Blocks und lässt den Strich dort, wo er hingehört. Ohne diesen Eintrag
    # gewänne `divRplyFwdMsg` — mitten im Container, hinter dem Strich.
    # ⚠️ Nicht jede Fassung der App setzt den Container (manche Antworten
    # tragen nur den blossen <hr>) — deshalb fängt `_trennstelle()`
    # den Fall zusätzlich ab.
    (re.compile(r'<div\b[^>]*\bid=["\'](?:x_)?mail-editor-reference-message-container["\']',
                re.IGNORECASE),
     "Outlook mobile reference container"),
    # Outlook Desktop reply separator:
    #   <div style="border:none;border-top:solid #E1E1E1 1.0pt;padding:3.0pt 0cm 0cm 0cm">
    # Properties can appear in any order in the style attribute — use lookaheads.
    # We require border:none AND a solid 1pt border-top to avoid matching generic
    # decorative dividers (which typically use pixel widths or omit border:none).
    # The padding:3pt check is intentionally omitted to handle property-order variations
    # across Outlook versions; border:none + 1pt solid top is distinctive enough.
    (re.compile(
        r'<div\b[^>]*style=["\']'
        r'(?=[^"\']*\bborder\s*:\s*none\b)'
        r'(?=[^"\']*\bborder-top\s*:\s*solid\s+#[0-9a-fA-F]{3,6}\s+1[.\d]*pt\b)',
        re.IGNORECASE),
     "Outlook Desktop reply separator (border:none + 1pt solid top)"),
    (re.compile(r'<div\b[^>]*\bclass=["\'][^"\']*gmail_quote[^"\']*["\']', re.IGNORECASE),
     "Gmail quote"),
    (re.compile(r'<div\b[^>]*\bclass=["\'][^"\']*yahoo_quoted[^"\']*["\']', re.IGNORECASE),
     "Yahoo quote"),
    # Thunderbird cite prefix (<div class="moz-cite-prefix">Gesendet von ...</div>)
    (re.compile(r'<div\b[^>]*\bclass=["\'][^"\']*moz-cite-prefix[^"\']*["\']', re.IGNORECASE),
     "Thunderbird cite prefix"),
    (re.compile(r'<blockquote\b', re.IGNORECASE),
     "blockquote (Apple Mail/Thunderbird/GMX)"),
]

def _zitatgrenze(html: str) -> tuple[int, str] | None:
    """(Position, Art) der äußersten Zitat-/Weiterleitungsgrenze, oder None.

    EINE Erkennung für das Einfügen (`_append_html_sig`) und den Wächter
    `antwort_ohne_zitatgrenze` (`_waechter_nach_einfuegen`). Die FRÜHESTE
    Fundstelle über alle Muster gewinnt — sonst siegte ein inneres,
    verschachteltes Trennzeichen (Weiterleitung in einer Antwort) über die
    echte äußere Grenze. OWA-Hülle: nur hinter eigenem Text eine Grenze
    (_owa_huelle_als_zitat)."""
    best_idx: int | None = _owa_huelle_als_zitat(html)
    best_label: str = "OWA forward wrapper" if best_idx is not None else ""
    for pattern, label in _QUOTE_PATTERNS:
        m = pattern.search(html)
        if m and (best_idx is None or m.start() < best_idx):
            best_idx = m.start()
            best_label = label
    return (best_idx, best_label) if best_idx is not None else None


def _waechter_nach_einfuegen(msg: email.message.Message | None, vorher: str, nachher: str,
                             sig_html: str, zusatz: bool) -> None:
    """Zähler, die einen still wirkungslosen Erkennungsschritt sichtbar machen —
    ohne das Ergebnis zu ändern. Ein Vorlagenwechsel beim Absenderprogramm
    kann die Korrekturen still ausfallen lassen; diese Gefahr besteht überall, wo das Gateway ein fremdes Programm an einem Merkmal
    erkennt.

    * `antwort_ohne_zitatgrenze` von `antwort_einfuegungen`: Antwort/Weiterleitung
      (In-Reply-To oder References), aber keine bekannte Zitatgrenze gefunden —
      die Signatur rutscht dann ans Ende, unter das Zitat. Steigt der Anteil,
      hat vermutlich ein Mail-Programm sein Zitat-Merkmal geändert (deckt die
      OWA-Hülle mit ab: auch sie geht über _zitatgrenze).
    * `doppelsignatur_verdacht` von `sig_eingefuegt`: Vor der eingefügten
      Gateway-Signatur steht im Verfassenbereich schon ein Text, der ihr nach
      dem Fingerabdruck gleicht (Signatur des Mail-Programms nicht entfernt).
      Bewusst UNABHÄNGIG von den Merkmalen der Mail-Programme — ein Wächter an
      denselben Merkmalen wäre beim nächsten Wechsel ebenso blind.
      Nicht dasselbe wie `stapel_verhindert` (Signatur im ZITAT) oder
      `geteilt_korrigiert`/`addin_korrigiert` (Add-in-Signatur ersetzt) — dort
      wird gehandelt, hier nur gezählt, und nur bei voller Gateway-Signatur."""
    try:
        import stats
    except Exception:                                              # noqa: BLE001
        return
    antwort = msg is not None and bool(msg.get("In-Reply-To") or msg.get("References"))
    if antwort:
        stats.increment("antwort_einfuegungen")
        if _zitatgrenze(vorher) is None:
            stats.increment("antwort_ohne_zitatgrenze")
            log.warning("Antwort ohne erkannte Zitatgrenze — Signatur ans Ende gesetzt. "
                        "Hat ein Mail-Programm sein Zitat-Merkmal geändert?")
    if zusatz or not sig_html:
        return
    stats.increment("sig_eingefuegt")
    pos = nachher.find(_SIG_MARKER_START)
    m_body = re.search(r"<body\b[^>]*>", nachher[:pos] if pos != -1 else "", re.I)
    if pos == -1:
        return
    verfassen = nachher[m_body.end() if m_body else 0:pos]
    fp = _sig_fingerprint(sig_html)
    if len(fp) < _MIN_FP_MATCH_COUNT:
        return
    treffer = fp & set(re.findall(r'[a-zA-Z0-9äöüÄÖÜß@.\-+]{4,}', _html_to_text(verfassen)))
    if len(treffer) >= _MIN_FP_MATCH_COUNT and len(treffer) / len(fp) >= _MIN_FP_MATCH_RATIO:
        stats.increment("doppelsignatur_verdacht")
        log.warning("Doppelsignatur-Verdacht: %d/%d Merkmale der Signatur stehen schon "
                    "im Verfassenbereich vor der eingefügten", len(treffer), len(fp))


def _ohne_schon_vorhandene(html: str, sig_html: str) -> str:
    """Steht genau die Signatur, die gleich eingefügt wird, schon ohne Kennung im Verfassenbereich (Outlook verwirft sie beim
    Empfängerwechsel und bei „Erneut senden“)? Dann herausnehmen, sonst stünde sie zweimal da. Eigener Text dazwischen bleibt."""
    import interne_erkennung
    try:
        spanne = interne_erkennung.spanne(html, sig_html)
    except Exception as exc:                                        # noqa: BLE001 — lieber doppelt als keine Mail
        log.warning("Suche nach einer schon vorhandenen Signatur gescheitert: %s", exc)
        return html
    if not spanne:
        return html
    import stats
    stats.increment("sig_ohne_kennung_ersetzt")
    log.info("Signatur stand schon ohne Kennung im Entwurf — ersetzt statt ein zweites Mal angefügt")
    return html[:spanne[0]] + _fremde_zeilen(html[spanne[0]:spanne[1]], sig_html) + html[spanne[1]:]


def _append_html_sig(html: str, sig_html: str, zusatz: bool = False) -> str:
    log.info("_append_html_sig: called, html_len=%d zusatz=%s", len(html), zusatz)
    lower = html.lower()

    # Insert before quoted content so signature sits between new text and quote.
    # IMPORTANT: we take the EARLIEST match across ALL patterns, not just the
    # first pattern that happens to match somewhere.  Without this, an inner
    # forward separator buried deep in a thread (e.g. an older forward quoted inside
    # an Outlook-Desktop reply) would be picked over the true outer reply boundary.
    # Erkennung: _zitatgrenze() mit _QUOTE_PATTERNS (Modulebene).
    def _mit_markern(trenner: str = "") -> str:
        """Signatur samt Markern — der Trenner steht INNERHALB.

        Das ist kein Schönheitsfehler, sondern Bedingung: `_strip_client_sig_divs()`
        entfernt bei einem weiteren Durchlauf alles zwischen den Markern. Läge die
        Linie ausserhalb, bliebe sie stehen und bei jedem Durchlauf käme eine
        weitere dazu.
        """
        if zusatz:
            return (_ZUSATZ_MARKER_START + f'<div class="{_ZUSATZ_CLASS}">' + sig_html
                    + "</div>" + trenner + _ZUSATZ_MARKER_END)
        return (
            _SIG_MARKER_START
            + f'<div class="{_SIG_CLASS}">'
            + sig_html
            + "</div>"
            + trenner
            + _SIG_MARKER_END
        )

    grenze = _zitatgrenze(html)
    if grenze is not None:
        best_idx, best_label = grenze
        if best_idx > 8000:
            log.warning(
                "Signature insertion point is far into the document (pos %d) — "
                "matched '%s'; possible wrong separator in nested thread",
                best_idx, best_label,
            )
        else:
            log.info("Signature inserted before %s at pos %d", best_label, best_idx)
        einfuege, trenner, warum = _trennstelle(html, best_idx)
        log.info("Trennung zum Zitat: %s (Position %d)", warum, einfuege)
        return html[:einfuege] + _mit_markern(trenner) + html[einfuege:]

    # No quote block found — fall back to inserting before </body>
    # Kein Zitat = nichts, wovon zu trennen wäre; hier NIE eine Linie setzen.
    # Ausnahme: Steckt der ganze Inhalt in einer Layout-Box (Werkzeug-Mails
    # mit fester Breite/Hintergrund), gehört die Signatur IN deren innersten
    # Inhalts-Container — siehe _inhalts_container().
    innen = _inhalts_container(html)
    if innen is not None:
        pos, tag = innen
        log.info("No quote block found — signature inserted at end of innermost "
                 "content container <%s> (pos %d, layout box)", tag, pos)
        return html[:pos] + _mit_markern() + html[pos:]
    idx = lower.rfind("</body>")
    if idx != -1:
        log.info("No quote block found — signature inserted before </body> (new email or unrecognised format)")
        return html[:idx] + _mit_markern() + html[idx:]
    log.info("No </body> found — signature appended at end")
    return html + _mit_markern()


def extract_html(msg: email.message.Message) -> str | None:
    """Return the HTML body of a message, or None if not present."""
    if msg.get_content_type() == "text/html":
        return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", errors="replace")
    for part in msg.walk():
        if part.get_content_type() == "text/html" and not ist_anhang(part):
            return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
    return None


def _klartext_zeilen(text: str) -> list[str]:
    """Zeilen eines Nur-Text-Rumpfs, Leerraum vereinheitlicht, nur die prüfbaren."""
    zeilen = (_LEERRAUM_RE.sub(" ", z).strip() for z in (text or "").splitlines())
    return list(dict.fromkeys(z for z in zeilen if len(z) >= _ZEILE_MIN))


_TEXT_ZITAT_RE = re.compile(r"^(>|-{3,}\s*(Original|Ursprüngliche|Weitergeleitete)|(Von|From):)", re.MULTILINE)


def text_block_im_entwurf(msg: email.message.Message, texte: list[str]) -> bool:
    """Steht der Text-Block einer der Vorlagen `texte` im Nur-Text-Entwurf (vor dem
    Zitat)? Dieselbe Schwelle wie bei der Textprobe der Zusätze: mindestens 80 %
    der Zeilen einer Vorlage. Hat keine Vorlage prüfbare Zeilen (alle zu kurz),
    gibt es nichts zu prüfen — dann gilt der Kopf des Add-ins."""
    listen = [z for z in (_klartext_zeilen(t) for t in texte if t) if z]
    if not listen:
        return True
    roh = extract_text(msg) or ""
    zitat = _TEXT_ZITAT_RE.search(roh)
    im_text = set(_klartext_zeilen(roh[:zitat.start()] if zitat else roh))
    return any(len(set(z) & im_text) / len(z) >= 0.8 for z in listen)


def extract_text(msg: email.message.Message) -> str | None:
    """Text/plain-Rumpf (kein Anhang), oder None. Gegenstück zu extract_html."""
    for part in msg.walk():
        if part.get_content_type() == "text/plain" and not ist_anhang(part):
            return part.get_payload(decode=True).decode(
                part.get_content_charset() or "utf-8", errors="replace")
    return None


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
    )
