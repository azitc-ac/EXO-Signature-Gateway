"""Der Block, den die Outlook-Add-ins in den Entwurf setzen (Signatur, Banner, Disclaimer).

Drei Stellen müssen ihn später wiedererkennen: das Verfassen-Add-in beim Wechsel von
Empfänger oder Absender, die Schlussprüfung beim Senden und das Gateway beim Versand.
Dafür trägt der Entwurf im Kopf `X-Exo-Sig-Zusatz` ein Kennzeichen:

    banner,disclaimer; stand=…; block=…; banner=<Vorlage>:<Abdruck>; disclaimer=…

* `stand`   ändert sich, wenn für Postfach und Empfänger andere Zusätze gelten.
* `block`   Abdruck des ganzen Blocks, `banner`/`disclaimer` je Teil. Nur wo der Abdruck
            noch passt, hat niemand hineingeschrieben — nur dann wird ersetzt.

Der Abdruck zählt Buchstaben und Ziffern des sichtbaren Textes. Tags, Leerraum und
Sonderzeichen schreibt jeder Client um, sie zählen nicht. `ExoAnmeldung.block` in
static/addin_anmeldung.js rechnet dasselbe (tests/test_umbau_bausteine.py vergleicht).

Outlook auf dem Handy setzt keine Kopfzeilen: Dort bleiben die Kennungen im HTML und der
Vergleich mit den bekannten Vorlagen.
"""
from __future__ import annotations

import email.message
import hashlib
import logging
import re

import mail_processor
import settings_store
import sig_thread
import signatur_bilder
import signature_engine

log = logging.getLogger(__name__)

_KOMMENTAR = re.compile(r"<!--.*?-->", re.S)
_STIL = re.compile(r"<(style|script)\b.*?</\1>", re.S | re.I)
_TAG = re.compile(r"<[^>]*>")
_ENTITAET = re.compile(r"&#?[A-Za-z0-9_]+;")
_REST = re.compile(r"[^A-Za-z0-9]+")
_MODUL = 2147483647
NACHGETRAGEN = "nachgetragen"       # nur intern: Kennung ergänzt, der Abgleich beginnt von vorn


def kern(html: str) -> str:
    """Buchstaben und Ziffern des sichtbaren Textes."""
    t = html or ""
    for muster in (_KOMMENTAR, _STIL, _TAG, _ENTITAET, _REST):
        t = muster.sub("", t)
    return t


def abdruck(html: str) -> str:
    """`Länge-Prüfwert` des Kerns. Ein Block ohne Text (nur Bild) hat `0-0`."""
    k, h = kern(html), 0
    for z in k:
        h = (h * 257 + ord(z)) % _MODUL
    return f"{len(k)}-{h:x}"


def enthaelt(html: str, ab: str) -> bool:
    """Steht irgendwo in `html` ein Textstück mit diesem Abdruck? Gleitendes Fenster wie `enthaelt` im Add-in.
    Ein Abdruck ohne Text (`0-0`) ist so nicht zu finden: False."""
    try:
        n, ziel = int(ab.partition("-")[0]), int(ab.partition("-")[2], 16)
    except ValueError:
        return False
    k = kern(html)
    if n <= 0 or len(k) < n:
        return False
    h, hoch = 0, pow(257, n - 1, _MODUL)
    for z in k[:n]:
        h = (h * 257 + ord(z)) % _MODUL
    for i in range(n, len(k)):
        if h == ziel:
            return True
        h = ((h - ord(k[i - n]) * hoch) * 257 + ord(k[i])) % _MODUL
    return h == ziel


def teil_markiert(slot: str, html: str) -> str:
    """Banner und Disclaimer einzeln kennzeichnen, damit einer ohne den anderen zu ersetzen ist."""
    return f'<div id="exo-zusatz-{slot}">{html}</div>' if html else ""


def zusatz_html(teile: list[dict]) -> str:
    """Banner und Disclaimer als ein markierter Block (leer ohne sichtbaren Teil)."""
    innen = "".join(teil_markiert(t["slot"], t["html"]) for t in teile)
    return mail_processor.zusatz_markiert(innen) if innen else ""


def stand(postfach: str, teile: list[dict]) -> str:
    """Kennung für „diese Zusätze an diesem Postfach“."""
    roh = "\0".join([postfach.lower()] + [f"{t['slot']}={t['vorlage']}" for t in teile])
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()[:10]


def kennzeichen(postfach: str, block_html: str, teile: list[dict]) -> str:
    """Wert des Kopfes X-Exo-Sig-Zusatz zu einem gesetzten Block."""
    felder = [",".join(t["slot"] for t in teile) or "keine",
              f"stand={stand(postfach, teile)}", f"block={abdruck(block_html)}"]
    felder += [f"{t['slot']}={sig_thread.vorlage_kennung(t['vorlage'])}:{abdruck(t['html'])}" for t in teile]
    return "; ".join(felder)


def gesetzter_teil(msg: email.message.Message, slot: str) -> tuple[str, str]:
    """(Vorlagenkennung, Abdruck) des Teils laut Kopf, ("", "") ohne Angabe."""
    for feld in (msg.get(sig_thread.ZUSATZ_KOPF) or "").split(";")[1:]:
        name, _, wert = feld.strip().partition("=")
        if name == slot and ":" in wert:
            kennung, _, ab = wert.partition(":")
            return kennung.strip(), ab.strip()
    return "", ""


def _nur_die_teile(msg: email.message.Message, block_html: str) -> set[str]:
    """Slots aus dem Kopf, wenn `block_html` genau ihren Text enthält, in dieser Reihenfolge und sonst nichts."""
    slots = [t.strip() for t in (msg.get(sig_thread.ZUSATZ_KOPF) or "").split(";", 1)[0].split(",") if t.strip()]
    k, pos = kern(block_html), 0
    for slot in slots:
        ab = gesetzter_teil(msg, slot)[1]
        n = ab.partition("-")[0]
        if not n.isdigit() or abdruck(k[pos:pos + int(n)]) != ab:
            return set()
        if not int(n) and "<img" not in block_html.lower():
            return set()                                      # Teil nur aus Bild, und kein Bild mehr da
        pos += int(n)
    return set(slots) if slots and pos == len(k) else set()


def _element_mit(html: str, ab: str, bilder: set[str]) -> tuple[int, int] | None:
    """Äußerstes Element (Tabelle, Bereich, Absatz), dessen Text genau diesen Abdruck hat; bei einem Banner ohne Text
    das äußerste, das nur seine Bilder enthält. Ein Element hat sichere Grenzen, ein Textstück nicht."""
    for m in re.finditer(r"<(table|div|p)\b[^>]*>", html, re.I):
        tiefe, ende = 0, -1
        for t in re.finditer(rf"<(/?){m[1]}\b[^>]*>", html[m.start():], re.I):
            tiefe += -1 if t[1] else 1
            if tiefe == 0:
                ende = m.start() + t.end()
                break
        if ende < 0:
            continue
        teil = html[m.start():ende]
        if ab and not ab.startswith("0-"):
            passt = abdruck(teil) == ab
        else:
            passt = not kern(teil) and bool(_bildnamen(teil)) and _bildnamen(teil) <= bilder
        if passt:
            return m.start(), ende
    return None


def als_bild(html: str, vorlage_html: str) -> tuple[int, int] | None:
    """Das Bild, in das Outlook classic einen Banner mit Text beim Senden verwandelt hat: Der Text der Vorlage steht dann im
    alt-Text. Der darf gekürzt sein, aber nicht beliebig kurz, sonst träfe er auch ein Logo."""
    soll = kern(vorlage_html)
    if not soll:
        return None
    for m in re.finditer(r"""<img\b[^>]*?\balt\s*=\s*(?:"([^"]*)"|'([^']*)')[^>]*>""", html, re.I):
        k = kern(m[1] if m[1] is not None else m[2])
        if k == soll or (len(k) >= 20 and soll.startswith(k)):
            return m.start(), m.end()
    return None


def _bild_entfernen(msg: email.message.Message, spanne: tuple[int, int]) -> None:
    """Dieses Bild aus dem HTML-Teil nehmen, samt seinem Inline-Anhang, wenn ihn sonst nichts mehr zeigt."""
    for teil in msg.walk():
        if teil.get_content_type() != "text/html" or teil.is_multipart():
            continue
        zeichensatz = teil.get_content_charset() or "utf-8"
        html = (teil.get_payload(decode=True) or b"").decode(zeichensatz, errors="replace")
        quelle = re.search(r"""\bsrc\s*=\s*["']?cid:([^"'>\s]+)""", html[spanne[0]:spanne[1]], re.I)
        neu = html[:spanne[0]] + html[spanne[1]:]
        mail_processor._set_part_payload(teil, neu, zeichensatz)
        if quelle and f"cid:{quelle[1].lower()}" not in neu.lower():
            for eltern in [t for t in msg.walk() if t.is_multipart()]:
                eltern.set_payload([k for k in eltern.get_payload() if
                                    (k.get("Content-ID") or "").strip().strip("<>").lower() != quelle[1].lower()])
        return


def _kennung_nachtragen(msg: email.message.Message, spanne: tuple[int, int]) -> None:
    """Den Banner im HTML-Teil wieder in seinen Bereich setzen, als hätte der Client ihn nie entfernt."""
    for teil in msg.walk():
        if teil.get_content_type() == "text/html" and not teil.is_multipart():
            zeichensatz = teil.get_content_charset() or "utf-8"
            html = (teil.get_payload(decode=True) or b"").decode(zeichensatz, errors="replace")
            mail_processor._set_part_payload(teil, html[:spanne[0]] + teil_markiert("banner", html[spanne[0]:spanne[1]])
                                             + html[spanne[1]:], zeichensatz)
            return


def _ohne_kennung(msg: email.message.Message, html: str, ab: str, namen: set[str], user, disclaimer: bool) -> str:
    """`banner_abgleichen` für einen Banner, dessen eigene Kennung (`exo-zusatz-banner`) der Client entfernt hat.
    Outlook classic tut das beim Senden mit einem Banner aus einer Tabelle; Signatur und Disclaimer behalten ihre
    (tests/daten/outlook_classic_kampagnenbanner.html)."""
    huelle = mail_processor._zusatz_spanne(html)
    if huelle:
        slots = _nur_die_teile(msg, html[huelle[0]:huelle[1]])
        # Der Disclaimer kommt mit heraus, also muss das Gateway ihn wieder anhängen.
        if "banner" in slots and (disclaimer or "disclaimer" not in slots):
            _entfernen(msg, slots, ganze_huelle=True)
            return "entfernt"
    grenze = mail_processor._find_first_quote_wrapper_pos(html)
    bereich = html if grenze is None else html[:grenze]
    vorlagen = [signature_engine.render_zusatz(user, n)[0] for n in sorted(namen - {""})]
    spanne = _element_mit(bereich, ab, set().union(*(_bildnamen(v) for v in vorlagen), set()))
    if spanne:
        _kennung_nachtragen(msg, spanne)
        return NACHGETRAGEN
    for v in vorlagen:
        bild = als_bild(bereich, v)
        if bild:
            _bild_entfernen(msg, bild)
            _aus_kopf(msg, {"banner"})
            return "entfernt"
    da = enthaelt(bereich, ab)
    da = da or any(mail_processor.steht_im_entwurf(html, v) for v in vorlagen)
    if not da and (not ab or ab.startswith("0-")):            # nur Bild
        da = bool(_bildnamen(bereich) & set().union(*(_bildnamen(v) for v in vorlagen), set()))
    if da:
        log.warning("BANNER: Ein früherer Banner steht ohne Kennung im Entwurf — er bleibt, kein zweiter kommt dazu")
        return "belassen"
    return ""


def _bildnamen(html: str) -> set[str]:
    """Woran ein Bild wiederzuerkennen ist: Adresse oder Name des Inline-Anhangs."""
    html, _ = signatur_bilder.auslagern(html)
    namen = re.findall(r"""<img\b[^>]*\bsrc\s*=\s*["']?([^"'>\s]+)""", html, re.I)
    return {n.split("@", 1)[0].lower() if n.lower().startswith("cid:") else n for n in namen}


def _nur_aus(teil: str, vorlage_html: str) -> bool:
    """Steht in `teil` nichts, was nicht aus `vorlage_html` stammt?"""
    k = kern(teil)
    if k:
        return k == kern(vorlage_html)
    bilder = _bildnamen(teil)
    return bool(bilder) and bilder <= _bildnamen(vorlage_html)


def _aus_kopf(msg: email.message.Message, slots: set[str]) -> None:
    """Slots aus dem Kopf nehmen: Sie stehen nicht mehr im Entwurf, und das ist kein Löschen durch den Nutzer."""
    rest = sig_thread.addin_zusatz(msg) - slots
    if sig_thread.ZUSATZ_KOPF in msg:
        alt = msg[sig_thread.ZUSATZ_KOPF]
        del msg[sig_thread.ZUSATZ_KOPF]
        if rest:
            msg[sig_thread.ZUSATZ_KOPF] = ";".join([",".join(sorted(rest))] + alt.split(";")[1:])


def _entfernen(msg: email.message.Message, slots: set[str], ganze_huelle: bool = False) -> None:
    for teil in msg.walk():
        if teil.get_content_type() != "text/html" or teil.is_multipart():
            continue
        roh = teil.get_payload(decode=True)
        if roh is None:
            continue
        zeichensatz = teil.get_content_charset() or "utf-8"
        html = roh.decode(zeichensatz, errors="replace")
        neu = html
        for slot in slots:
            s = mail_processor.zusatz_teil_spanne(neu, slot)
            if s:
                neu = neu[:s[0]] + neu[s[1]:]
        huelle = mail_processor._zusatz_spanne(neu)
        if huelle and (ganze_huelle or not kern(neu[huelle[0]:huelle[1]])
                       and "<img" not in neu[huelle[0]:huelle[1]].lower()):
            neu = neu[:huelle[0]] + neu[huelle[1]:]
        if neu != html:
            mail_processor._set_part_payload(teil, neu, zeichensatz)
    signatur_bilder.verwaiste_entfernen(msg)
    _aus_kopf(msg, slots)


def _name_zur_kennung(kennung: str) -> str:
    """Name des Banners zu seiner Kennung. Banner stehen unter ihrer eigenen Art; von Hand abgelegte Dateien ohne Angabe
    gelten als Signatur, deshalb danach auch dort."""
    if not kennung:
        return ""
    return next((n for art in ("banner", "signatur") for n in signature_engine.list_templates(art)
                 if sig_thread.vorlage_kennung(n) == kennung), "")


def banner_abgleichen(msg: email.message.Message, gueltig: dict | None, regulaer: str, user,
                      disclaimer: dict | None = None) -> str:
    """Trägt der Entwurf einen anderen Banner des Add-ins als den jetzt gültigen, etwa weil eine
    Kampagne zwischen Schreiben und Senden begann oder endete? Nur rufen, wenn das Gateway Banner baut.

    `gueltig`/`disclaimer`: die Teile, die das Gateway anhängen will (signature_engine.zusatz_teile),
    `regulaer`: der Banner ohne Kampagne. Ergebnis:

    * ""          nichts zu tun (der gültige steht da, keiner steht da, oder er wurde gelöscht)
    * "entfernt"  der alte ist heraus, das Gateway hängt den gültigen an
    * "belassen"  ein alter steht da, ist aber nicht zweifelsfrei unverändert — er bleibt, und das
                  Gateway hängt keinen zweiten an
    """
    kennung, ab = gesetzter_teil(msg, "banner")
    if gueltig and kennung and kennung == sig_thread.vorlage_kennung(gueltig["vorlage"]):
        return ""
    html = mail_processor.extract_html(msg) or ""
    if not html:
        alt = _name_zur_kennung(kennung)
        txt = signature_engine.render_zusatz(user, alt)[1] if alt else ""
        if not mail_processor._klartext_zeilen(txt) or not mail_processor.text_block_im_entwurf(msg, [txt]):
            return ""
        log.warning("BANNER: Nur-Text-Mail trägt noch den Banner %r — er bleibt, kein zweiter kommt dazu", alt)
        return "belassen"
    spanne = mail_processor.zusatz_teil_spanne(html, "banner")
    if not spanne:
        erg = _ohne_kennung(msg, html, ab, {_name_zur_kennung(kennung)}, user, bool(disclaimer)) if kennung else ""
        return banner_abgleichen(msg, gueltig, regulaer, user, disclaimer) if erg == NACHGETRAGEN else erg
    teil = html[spanne[0]:spanne[1]]
    if not kern(teil) and "<img" not in teil.lower():
        return ""                                             # leer: gelöscht
    if gueltig and _nur_aus(teil, gueltig["html"]):
        return ""
    eigen = bool(ab) and ab == abdruck(teil)
    if not eigen:
        namen = {regulaer, _name_zur_kennung(kennung)} | {
            (k.get("banner") or "").strip() for k in (settings_store.get("BANNER_CAMPAIGNS") or [])
            if isinstance(k, dict)}
        eigen = any(_nur_aus(teil, signature_engine.render_zusatz(user, n)[0]) for n in sorted(namen - {""}))
    if not eigen:
        log.warning("BANNER: Der Banner im Entwurf ist nicht der gültige, sein Text ist aber verändert oder "
                    "unbekannt — er bleibt, kein zweiter kommt dazu")
        return "belassen"
    slots = {"banner"}
    # Steht der Disclaimer unverändert daneben und hängt ihn das Gateway ohnehin an, kommt er mit heraus:
    # So bleibt die Reihenfolge Banner vor Disclaimer.
    if disclaimer:
        s = mail_processor.zusatz_teil_spanne(html, "disclaimer")
        if s and _nur_aus(html[s[0]:s[1]], disclaimer["html"]):
            slots.add("disclaimer")
    _entfernen(msg, slots)
    return "entfernt"
