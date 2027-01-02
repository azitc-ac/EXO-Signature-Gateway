"""Build and send HTML notification/report emails via Graph API sendMail."""
import re
import fristen
import texte
import logging
from datetime import datetime, timezone

import httpx

import graph_client  # _acquire_token() is synchronous
import loop_detector
import portal_bezug
import settings_store

log = logging.getLogger(__name__)

GRAPH = "https://graph.microsoft.com/v1.0"


def _get_notify_to() -> str | None:
    """
    Return the effective notification recipient address, or None if notifications are disabled.

    Priority:
    1. NOTIFICATIONS_ENABLED must be True (None counts as True for backwards compat).
    2. NOTIFICATION_RECIPIENTS list → use NOTIFICATION_DG_EMAIL if set, else first recipient.
    3. Legacy fallback: NOTIFICATION_MAILBOX.
    """
    enabled = settings_store.get("NOTIFICATIONS_ENABLED")
    if enabled is False:
        return None
    recipients = settings_store.get("NOTIFICATION_RECIPIENTS") or []
    if recipients:
        dg = settings_store.get("NOTIFICATION_DG_EMAIL") or ""
        return dg if dg else recipients[0]
    # Legacy fallback
    legacy = settings_store.get("NOTIFICATION_MAILBOX") or ""
    return legacy or None


def versand_moeglich() -> bool:
    """Empfänger und Absender vorhanden? „Automatisch“ als Absender zählt (`_get_sender`)."""
    return bool(_get_notify_to() and _get_sender())


def _should_notify(key: str) -> bool:
    """Return True if notifications are globally enabled AND the specific key is not False."""
    enabled = settings_store.get("NOTIFICATIONS_ENABLED")
    if enabled is False:
        return False
    val = settings_store.get(key)
    return val is not False  # None and True both mean "send"


def _get_sender() -> str | None:
    """
    Return the sender mailbox for Graph sendMail (must be a licensed user mailbox).

    Priority:
    1. NOTIFICATION_MAILBOX  — explicit sender setting
    2. SMTP_SUBMIT_USER      — fallback sender for SMTP AUTH, reused here
    3. First entry in NOTIFICATION_RECIPIENTS (only if it looks like a user, not a DG)
    """
    mb = (settings_store.get("NOTIFICATION_MAILBOX") or "").strip()
    if mb:
        return mb
    su = (settings_store.get("SMTP_SUBMIT_USER") or "").strip()
    if su:
        return su
    recipients = settings_store.get("NOTIFICATION_RECIPIENTS") or []
    dg = (settings_store.get("NOTIFICATION_DG_EMAIL") or "").strip()
    for r in recipients:
        if r and r != dg:
            return r
    return None


def _extern_umgeleitet(to: str) -> bool:
    """Führt die Routing-Einstellung diesen Empfänger an Exchange vorbei
    (Direktversand oder ein eigenes Ziel)?

    Dann darf auch die Post des Gateways selbst nicht über Graph gehen: Graph
    gibt sie in den Exchange-Transport, die Markierung lässt sie an der
    Transportregel und damit am Gateway vorbei, und Exchange stellt sie über
    Microsofts eigenen Ausgang zu — genau den Weg, den der Betreiber mit der
    Route umgangen hat (etwa 550 5.7.708, Absender-IP gesperrt).
    Routing wirkt nur im smtp-Modus (reinject.send), deshalb hier dieselbe
    Bedingung."""
    try:
        if settings_store.reinject_mode() != "smtp":
            return False
        import domain_routing
        return domain_routing.EXO not in domain_routing.gruppiere([to])
    except Exception as exc:                             # noqa: BLE001
        log.warning("notification: Routing für %s nicht bestimmbar (%s) — Graph", to, exc)
        return False


def _absender_kopf(sender: str, name: str = ""):
    """From-Wert mit Anzeigenamen. Über Graph sendMail setzt Exchange den Namen
    des Postfachs selbst; auf dem MIME-Weg muss er in den Kopf. Vorrang hat der
    vom Aufrufer genannte Name (Portal: Name des ursprünglichen Absenders), sonst
    der Name aus dem Postfachabgleich; ohne beide bleibt es die nackte Adresse."""
    from email.headerregistry import Address
    anzeige = (name or "").strip()
    if not anzeige:
        try:
            import exo_mailboxes
            anzeige = exo_mailboxes.anzeigename(sender)
        except Exception as exc:                         # noqa: BLE001
            log.debug("notification: Anzeigename für %s nicht bestimmbar: %s", sender, exc)
    if not anzeige or anzeige.lower() == sender.lower():
        return sender
    try:
        return Address(display_name=anzeige, addr_spec=sender)
    except Exception:                                    # noqa: BLE001
        return sender


def _mime_bauen(to: str, subject: str, html: str, reply_to: str, sender: str,
                attachments: list[dict] | None, sender_name: str = "", koepfe: dict | None = None) -> bytes:
    import base64
    import email.utils
    from email.message import EmailMessage
    import mime_policy
    m = EmailMessage(policy=mime_policy.SMTP_REINJECT)
    m["From"] = _absender_kopf(sender, sender_name)
    m["To"] = to
    m["Subject"] = subject
    m["Date"] = email.utils.formatdate(usegmt=True)
    m["Message-ID"] = (koepfe or {}).get("Message-ID") or email.utils.make_msgid(domain=sender.rsplit("@", 1)[-1])
    if reply_to:
        m["Reply-To"] = reply_to
    m[loop_detector.header_name()] = loop_detector.marker_wert()
    for name, wert in (koepfe or {}).items():
        if name != "Message-ID":
            m[name] = wert
    # Textfassung + HTML als multipart/alternative, wie jedes Mailprogramm es
    # schickt. Reines HTML ohne Textteil ist ein verbreitetes Spam-Merkmal.
    import signature_engine
    m.set_content(signature_engine.html_zu_text(html).strip() + "\n", charset="utf-8")
    m.add_alternative(html, subtype="html", charset="utf-8")
    for a in attachments or []:
        haupt, _, unter = (a.get("type") or "application/octet-stream").partition("/")
        if a.get("cid"):
            m.get_body(("html",)).add_related(base64.b64decode(a["data"]), maintype=haupt, subtype=unter, cid=f"<{a['cid']}>",
                                              filename=a["name"], disposition="inline")
            continue
        m.add_attachment(base64.b64decode(a["data"]), maintype=haupt,
                         subtype=unter or "octet-stream", filename=a["name"])
    return m.as_bytes()


def _umschlag(to: str) -> list[str]:
    """Wohin eine Benachrichtigung auf dem SMTP-Weg wirklich geht: an die Mitglieder statt an die eigene Gruppe.

    Die Gruppe nimmt ab Werk nur interne Absender an. Was über den Smarthost kommt, zählt für sie nicht dazu: Exchange nimmt die
    Mail an und verwirft sie danach mit `550 5.7.133 SenderNotAuthenticatedForGroup`, hier sieht das wie ein Erfolg aus. In der
    Mail steht weiter die Gruppe als Empfänger."""
    gruppe = (settings_store.get("NOTIFICATION_DG_EMAIL") or "").strip().lower()
    if gruppe and to.strip().lower() == gruppe and settings_store.get("NOTIFICATION_DG_ACCEPT_EXTERNAL") is not True:
        return [a.strip() for a in settings_store.get("NOTIFICATION_RECIPIENTS") or [] if "@" in str(a)] or [to]
    return [to]


def _zustellweg_versuch(to: str, subject: str, html: str, reply_to: str, sender: str,
                        attachments: list[dict] | None, ohne_warteschlange: bool,
                        sender_name: str = "", koepfe: dict | None = None) -> str | None:
    """Gateway-eigene Post über den Zustellweg des Gateways: als MIME über
    reinject.send — derselbe Weg wie jede andere ausgehende Post (Direktversand
    signiert DKIM). Liefert None bei Erfolg, sonst den Fehlertext. Mit
    `ohne_warteschlange` meldet ein Zustellfehler sich hier, statt die Mail
    einzureihen — damit der Aufrufer einen anderen Weg versuchen kann."""
    try:
        import reinject
        import bilanz
        with bilanz.ausserhalb():                # Gateway-eigene Post, nicht die bearbeitete Mail
            reinject.send(sender, _umschlag(to), _mime_bauen(to, subject, html, reply_to, sender, attachments,
                                      sender_name, koepfe),
                          queue_on_failure=not ohne_warteschlange)
        log.info("Notification über den Zustellweg übergeben from=%s to=%s: %s", sender, to, subject)
        return None
    except Exception as exc:                             # noqa: BLE001
        log.error("notification: Versand über den Zustellweg an %s fehlgeschlagen: %s", to, exc)
        return f"{type(exc).__name__}: {exc}"


WARTET = "Warteschlange"                 # Weg in `pfad`: eingereiht, noch nicht zugestellt


def _ueber_route_senden(to: str, subject: str, html: str, reply_to: str, sender: str,
                        attachments: list[dict] | None, sender_name: str = "", koepfe: dict | None = None) -> bool:
    """Wie `_zustellweg_versuch`, Fehlschläge übernimmt die Warteschlange."""
    return _zustellweg_versuch(to, subject, html, reply_to, sender, attachments, False,
                               sender_name, koepfe) is None


def _absender_hybrid(sender: str) -> bool:
    """Ist der Absender ein Hybrid-Nutzer (Postfach in der lokalen Organisation)?

    Portal-Mails (Benachrichtigung, Zugangscode, Lesebestätigung, Antwort) gehen
    ALS der ursprüngliche Absender. Seit v1.12.62 kann das ein Hybrid-Nutzer
    sein (S/MIME mit #enc ohne Empfängerzertifikat → Portal). Graph sendMail
    ALS ein Postfach, das es in EXO nicht gibt, scheitert (ErrorInvalidUser) —
    dann derselbe MIME-Weg wie beim Routing über reinject.send, das für
    Hybrid-Absender den Smarthost nimmt. EXO-Postfächer: unverändert Graph."""
    if not sender:
        return False
    try:
        import exo_mailboxes
        return exo_mailboxes.ist_hybrid(sender)
    except Exception as exc:                             # noqa: BLE001
        log.warning("notification: Hybrid-Prüfung für %s nicht möglich (%s) — Graph", sender, exc)
        return False


def _graph_send(to: str, subject: str, html: str, reply_to: str = "",
                sender: str = "", attachments: list[dict] | None = None,
                sender_name: str = "", koepfe: dict | None = None, weg: list | None = None) -> bool:
    """Versenden (`_versenden`) und danach genau EINE Zeile im Mail-Protokoll (eigene_post), mit dem Endergebnis.

    Die Message-ID wird vorab vergeben und geht in jede MIME-Fassung; Graph sendMail mit JSON bekommt wie bisher nur
    eine Kennung, die der Aufrufer selbst vorgibt (ob Graph eine vorgegebene übernimmt, ist nicht belegt)."""
    import email.utils
    import eigene_post
    absender = sender or _get_sender() or to
    mid = (koepfe or {}).get("Message-ID") or email.utils.make_msgid(domain=absender.rsplit("@", 1)[-1])
    pfad: list[str] = []
    ok = False
    try:
        ok = _versenden(to, subject, html, reply_to, sender, attachments, sender_name, koepfe, weg, mid, pfad)
        return ok
    finally:
        ueber_graph = bool(pfad) and pfad[-1] == "Graph"
        eigene_post.protokollieren(absender, [to], subject, (koepfe or {}).get("Message-ID", "") if ueber_graph else mid, ok,
                                   weg=pfad[-1] if pfad else "", fehler="" if ok else "kein Zustellweg nahm sie an",
                                   wartet=bool(pfad) and pfad[-1] == WARTET)


def _versenden(to: str, subject: str, html: str, reply_to: str, sender: str, attachments: list[dict] | None,
               sender_name: str, koepfe: dict | None, weg: list | None, mid: str, pfad: list) -> bool:
    """
    Send a notification email via Graph API sendMail — im SMTP-Modus (REINJECT_MODE=smtp)
    stattdessen über den Zustellweg des Gateways (reinject.send), Graph nur als Rückfall.

    Sender = explicit `sender` param, else NOTIFICATION_MAILBOX (or
    SMTP_SUBMIT_USER as fallback) — always a licensed user mailbox.
    Recipient can be any address including DGs/M365 groups.
    attachments: [{"name", "type", "data"}] mit data = base64 (Graph-Limit:
    ~4 MB Gesamt-Request — Aufrufer muss die Größe begrenzen).
    koepfe: eigene X-Kopfzeilen. weg: Liste, in die der Zustellweg eingetragen wird, „smtp“ (Zielserver hat mit 250
    übernommen) oder „graph“ (nur angenommen). Mit ihr landet nichts in der Warteschlange: Der Aufrufer wiederholt selbst.
    """
    sender = sender or _get_sender() or to
    attachments = [*(attachments or []), *_logo_anhang(html)] or None
    mime_koepfe = {**(koepfe or {}), "Message-ID": mid}

    def route(ok: bool) -> bool:
        if ok:
            pfad.append("SMTP")
        return ok

    def warteschlange(ok: bool) -> bool:
        # reinject.send kehrt auch normal zurück, wenn es die Mail in die Warteschlange gelegt hat: dann ist sie
        # nicht gesendet, sondern wartet (held_mails protokolliert die spätere Zustellung als verzoegert_zugestellt).
        import reinject
        if ok and reinject.zuletzt_eingereiht():
            pfad.append(WARTET)
            return ok
        return route(ok)

    def graph() -> bool:
        ok = _per_graph(to, subject, html, reply_to, sender, attachments, koepfe)
        if ok:
            pfad.append("Graph")
        return ok
    if weg is not None:
        if (_extern_umgeleitet(to) or _absender_hybrid(sender) or settings_store.reinject_mode() == "smtp"):
            fehler = _zustellweg_versuch(to, subject, html, reply_to, sender, attachments, True, sender_name, mime_koepfe)
            if fehler is None:
                weg.append("smtp")
            return route(fehler is None)
        weg.append("graph")
        return graph()
    if _extern_umgeleitet(to) or _absender_hybrid(sender):
        return warteschlange(_ueber_route_senden(to, subject, html, reply_to, sender, attachments, sender_name, mime_koepfe))
    if settings_store.reinject_mode() == "smtp":
        # Im SMTP-Modus geht auch die eigene Post des Gateways über den SMTP-Weg (Mail.Send wird dafür
        # nicht gebraucht). Graph ist nur der Rückfall, wenn dieser Weg scheitert — und nur, wenn der
        # Zustellstatus nicht unklar ist (sonst käme die Mail womöglich doppelt an).
        fehler = _zustellweg_versuch(to, subject, html, reply_to, sender, attachments, True,
                                     sender_name, mime_koepfe)
        if fehler is None:
            return route(True)
        if "unklar" in fehler or not graph_client._acquire_token():
            # Kein zweiter Weg: über den Zustellweg mit Warteschlange (Wiederholung durch die Freigabe).
            return warteschlange(_ueber_route_senden(to, subject, html, reply_to, sender, attachments,
                                                     sender_name, mime_koepfe))
        log.warning("notification: SMTP-Weg an %s gescheitert (%s) — Rückfall Graph: %s", to, fehler[:160], subject)
    return graph()


def _per_graph(to: str, subject: str, html: str, reply_to: str, sender: str, attachments: list[dict] | None,
               koepfe: dict | None) -> bool:
    token = graph_client._acquire_token()
    if not token:
        log.warning("notification: no Graph token — skipping")
        return False

    payload = {
        "message": {
            "subject": subject,
            "body": {"contentType": "HTML", "content": html},
            "toRecipients": [{"emailAddress": {"address": to}}],
            # Gateway-Markierung wie auf jedem anderen Rückweg in den Transport.
            # Der Absender kann ein aktiviertes Postfach sein (Portal-Mails gehen
            # vom ursprünglichen Absender aus); ohne Markierung führt ihn die
            # FromMemberOf-Regel erneut über das Gateway. Graph verwirft
            # Auto-Submitted, X-Kopfzeilen kommen durch.
            "internetMessageHeaders": [{"name": loop_detector.header_name(),
                                        "value": loop_detector.marker_wert()}]
                                      + [{"name": n, "value": w} for n, w in (koepfe or {}).items() if n != "Message-ID"],
        },
        "saveToSentItems": False,
    }
    if (koepfe or {}).get("Message-ID"):
        payload["message"]["internetMessageId"] = koepfe["Message-ID"]
    if reply_to:
        payload["message"]["replyTo"] = [{"emailAddress": {"address": reply_to}}]
    if attachments:
        payload["message"]["attachments"] = [
            {"@odata.type": "#microsoft.graph.fileAttachment",
             "name": a["name"],
             "contentType": a.get("type") or "application/octet-stream",
             "contentBytes": a["data"],
             **({"isInline": True, "contentId": a["cid"]} if a.get("cid") else {})}
            for a in attachments
        ]
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    url = f"{GRAPH}/users/{sender}/sendMail"
    try:
        with httpx.Client(timeout=30) as client:
            resp = client.post(url, json=payload, headers=headers)
            if resp.status_code == 400 and payload["message"].pop("internetMessageId", None):
                # Zustellung geht vor: ohne eigene Message-ID senden, die tatsächliche liest portal_zustellung nach.
                log.warning("notification: Graph nimmt die eigene Message-ID nicht an, sende ohne sie: %s", resp.text[:200])
                resp = client.post(url, json=payload, headers=headers)
        if resp.status_code == 202:
            log.info("Notification sent from=%s to=%s: %s", sender, to, subject)
            return True
        log.error("notification sendMail failed: HTTP %s — %s", resp.status_code, resp.text[:300])
        return False
    except Exception as exc:
        log.error("notification: sendMail error for %s: %s", to, exc)
        return False


def _esc(wert) -> str:
    """HTML maskieren. Einmal hier statt lokaler Importe in jeder Funktion —
    Namen und Adressen aus fremden Quellen landen sonst roh in der Nachricht."""
    import html as _h
    return _h.escape("" if wert is None else str(wert))


def _row(label: str, value, color: str = "") -> str:
    """Eine Zeile Beschriftung │ Wert. Maskiert BEIDES.

    ⚠️ Roh hinein gehen sonst u.a. Fehlertexte fremder Systeme, das Subject
    eines Zertifikats, der Anbietername aus dem Hub-Katalog und die
    Browserkennung einer Anmeldung. Die Maskierung sitzt deshalb hier — ein Aufrufer, der sie vergisst, kann nichts mehr anrichten.
    Aufrufer übergeben ROHEN Text; selbst maskieren ergäbe `&amp;lt;`.
    """
    style = f' style="color:{color};font-weight:700"' if color else ' style="font-weight:700"'
    return (f'<tr><td style="padding:5px 16px 5px 0;color:#777;white-space:nowrap">{_esc(label)}</td>'
            f'<td{style}>{_esc(value)}</td></tr>')


def _zellen_schrift(html: str) -> str:
    """Jeder Tabellenzelle ihre Schrift geben: Das klassische Outlook übernimmt sie in Tabellen nicht vom Text darum herum
    und nimmt sonst Times New Roman."""
    def zelle(m):
        stil = re.search(r'\sstyle="([^"]*)"', m[2])
        if stil and "font-family" in stil[1]:
            return m[0]
        rest = m[2].replace(stil[0], "", 1) if stil else m[2]
        return f'<{m[1]}{rest} style="font-family:Arial,sans-serif{";" + stil[1] if stil else ""}">'
    return re.sub(r'<(td|th)\b((?:[^>"]|"[^"]*")*)>', zelle, html)


def _html_wrap(title: str, color: str, body: str, footer: str | None = None) -> str:
    gw_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    kopf = ""
    if footer is None:                       # Mail an die Administration; an Mitarbeiter und Externe geht immer eine eigene Fußzeile
        import aussenadresse
        adresse = (aussenadresse.konfiguriert() or "").split("://", 1)[-1]
        footer = (f"Automatisch gesendet von {_esc(gw_name)}{', ' + _esc(adresse) if adresse else ''}.<br>"
                  "Welche Meldungen kommen, stellst du unter Einstellungen → Allgemein → Benachrichtigungen ein.")
        kopf = _admin_kopf()
    return _zellen_schrift(f"""<html><body style="font-family:Arial,sans-serif;color:#333;max-width:620px;margin:0 auto">
{kopf}
{f'<h2 style="color:{color};margin-bottom:4px">{title}</h2>' if title else ''}
{body}
<hr style="border:none;border-top:1px solid #eee;margin:28px 0 12px">
<p style="color:#4b5563;font-size:14px;line-height:1.5">{footer}</p>
</body></html>""")


LOGO_CID = "firmenlogo"


def _admin_kopf() -> str:
    """Logo und Firmenname über den Mails an die Administration (MAIL_LOGO_ADMIN), aus den Angaben beim E-Mail-Portal.

    Das Logo steckt in der Mail (`_logo_anhang`): Von einer Adresse nachgeladene Bilder zeigt Outlook oft erst nach einem
    Klick. Es weist die Mail nicht aus, kopieren kann es jeder; deshalb nennt eine Mail mit Knopf auch den Weg ohne ihn."""
    import portal_store
    if settings_store.get("MAIL_LOGO_ADMIN") is False:
        return ""
    name = (settings_store.get("PORTAL_BRAND_NAME") or "").strip()
    logo = portal_store.has_logo()
    if not (name or logo):
        return ""
    # Als Tabelle: Nebeneinander und auf einer Höhe bleibt beides nur so auch im klassischen Outlook.
    zellen = f'<td style="padding:0 12px 0 0">{portal_store.logo_img("cid:" + LOGO_CID, _esc(name or "Logo"), 220, 48)}</td>' if logo else ""
    if name:
        zellen += f'<td style="font-size:15px;font-weight:700;color:#1e293b">{_esc(name)}</td>'
    return ('<div style="padding:0 0 14px;border-bottom:1px solid #e5e7eb;margin-bottom:18px"><table role="presentation" '
            f'cellpadding="0" cellspacing="0" border="0"><tr>{zellen}</tr></table></div>')


def _logo_anhang(html: str) -> list[dict]:
    """Das Logo als eingebettetes Bild, wenn der Text darauf verweist."""
    if f"cid:{LOGO_CID}" not in html:
        return []
    import base64

    import portal_store
    logo = portal_store.get_logo()
    if not logo:
        return []
    daten, art = logo
    return [{"name": "logo." + art.rpartition("/")[2], "type": art, "data": base64.b64encode(daten).decode(), "cid": LOGO_CID}]


def _portal_footer() -> str:
    """Footer für Mails an externe Portal-Empfänger. Eigene Fußzeile: Die für Mitarbeiter (mitarbeiter.fusszeile) nennt die
    Durchwahl der IT und duzt."""
    name = (settings_store.get("PORTAL_BRAND_NAME") or "").strip()
    return f"Sicher zugestellt für {name}" if name else "Sichere Zustellung"


def _ketten_text(antworten: int, verhindert: int) -> str:
    """„127, davon 18 Signatur-Stapel verhindert" — beide Zahlen in einer Zeile.

    Die zweite allein ist nicht zu deuten: Eine Null kann „hat nicht gegriffen"
    heissen oder „es gab nichts zu greifen". Erst zusammen ergeben sie eine
    Aussage, die ein Betreiber ohne Kenntnis der Innereien beurteilen kann.

    Benannt nach der WIRKUNG, nicht nach dem Befund: „erkannt" sagt nichts
    darueber, ob daraufhin auch etwas unterblieben ist.
    """
    if not antworten:
        return "0"
    return f"{antworten}, davon {verhindert} Signatur-Stapel verhindert"


def _bilanz_text(geprueft: int, luecke: int, doppelt: int) -> str:
    """„von 412 Mails: 0 ohne Ergebnis, 0 doppelt" — mit Bezugsgröße, sonst ist die Null nicht zu deuten."""
    return f"von {geprueft} Mails: {luecke} ohne Ergebnis, {doppelt} doppelt"


def _ketten_farbe(antworten: int, verhindert: int) -> str:
    """Orange, sobald viele Antworten laufen und KEINE einzige erkannt wurde.

    Die Schwelle ist bewusst grob: Bei wenigen Antworten am Tag ist eine Null
    voellig normal, bei zwanzig nicht mehr. Sie soll den Blick lenken, keine
    Diagnose stellen.
    """
    return "#e67e22" if antworten >= 20 and verhindert == 0 else ""


def _rueckweg_zeilen(dval, st: dict) -> list[str]:
    """Dauerbetrieb: Was lokal entsteht, geht laufend nach Exchange. Die Zeile
    steht IMMER, solange gesendet werden darf — ein stehender Rückweg fiele
    sonst erst im Ernstfall auf (dann liegt Post nur in der Kopie). Rot bei
    Stau (älter als zwei Abgleichtakte) oder Fehlern."""
    import notbetrieb
    import notbetrieb_aenderungen
    import settings_store
    dauer = notbetrieb.lesen_alle() and settings_store.get("NOTBETRIEB_SENDEN_ALLE") is True
    aend = notbetrieb_aenderungen.offen()
    stau = 0 if st.get("ausgerufen") else int(st.get("lokal_stau", 0) or 0)
    fehler = dval("dauer_zurueck_fehler") + dval("dauer_schreib_fehler")
    if not (dauer or stau or aend["offen"] or fehler or dval("dauer_gesendet")):
        return []
    text = (f"{dval('dauer_gesendet')} über Exchange gesendet, {dval('dauer_zurueckgespielt')} Kopien "
            f"zurückgespielt, {dval('dauer_geschrieben')} Änderungen geschrieben "
            f"({dval('dauer_verworfen')} verworfen, weil Exchange jünger war); wartend: {stau} Mails "
            f"länger als {notbetrieb.STAU_MIN} min, {aend['offen']} Änderungen"
            + (f" ({aend['mit_fehler']} mit Fehler)" if aend["mit_fehler"] else "")
            + (f"; {fehler} Fehler" if fehler else ""))
    return [_row("Rückweg nach Exchange", text, "#e74c3c" if (stau or fehler or aend["mit_fehler"]) else "")]


def _notbetrieb_zeilen(dval) -> list[str]:
    """Notbetrieb im Tagesbericht. Die Kopie-Zeile steht IMMER, solange der
    Notbetrieb an ist: Bleibt der Abgleich stehen, ist die Kopie im Ernstfall
    veraltet — ein stilles Versagen, das sonst niemand bemerkt."""
    try:
        import notbetrieb
        if not notbetrieb.funktion_aktiv() and not notbetrieb.sichtbar():
            return []
        st = notbetrieb.status()
    except Exception as exc:                                        # noqa: BLE001
        return [_row("EXO-Ausfallschutz", f"Stand nicht lesbar: {exc}", "#e74c3c")]
    zeilen = []
    if st.get("ausgerufen"):
        zeilen.append(_row("Notfall ausgerufen", "ja — Post geht in die Kopie", "#e74c3c"))
    letzter = (st.get("letzter_lauf") or {})
    alter_h = None
    try:
        alter_h = (datetime.now(timezone.utc)
                   - datetime.fromisoformat(str(letzter.get("ts")).replace("Z", "+00:00"))).total_seconds() / 3600
    except (TypeError, ValueError):
        pass
    fehler = int(letzter.get("fehler", 0) or 0) + int(letzter.get("postfaecher_fehler", 0) or 0)
    if alter_h is None:
        text, farbe = f"{st.get('mails', 0)} Mails, noch kein Abgleich", "#e67e22"
    else:
        text = (f"{st.get('mails', 0)} Mails aus {st.get('postfaecher_im_schatten', 0)} Postfächern, "
                f"Abgleich vor {alter_h:.1f} h" + (f", {fehler} Fehler" if fehler else ""))
        farbe = "#e67e22" if (alter_h > 1 or fehler or letzter.get("kein_token")) else ""
    zeilen.append(_row("Kopie für den Notfall", text, farbe))
    if st.get("ausgerufen") and st.get("lokal_offen"):
        zeilen.append(_row("Im Notbetrieb angenommen, nicht zurückgespielt", st["lokal_offen"], "#e74c3c"))
    zeilen.extend(_rueckweg_zeilen(dval, st))
    angenommen = dval("notfall_angenommen")
    abgewiesen = dval("notfall_unbekannt") + dval("notfall_unecht") + dval("notfall_gedrosselt")
    if st.get("ausgerufen") or angenommen or abgewiesen or dval("notfall_greylist"):
        zeilen.append(_row("Notfall-Eingang von außen",
                           f"{angenommen} angenommen ({dval('notfall_junk')} in Junk-E-Mail), "
                           f"{dval('notfall_unbekannt')} an unbekannte Empfänger, "
                           f"{dval('notfall_unecht')} gefälscht, {dval('notfall_gedrosselt')} gedrosselt, "
                           f"{dval('notfall_greylist')} aufgeschoben"))
    return zeilen


# Farben der Ampel im Tagesbericht (Mail, kein Dunkelmodus) — wie die übrigen Zeilen.
_PROBE_FARBE = {"fehler": "#e74c3c", "warnung": "#e67e22", "keine": "#888", "ok": ""}


def _direktversand_probe_row() -> str:
    """Zeile „Direktversand-Probe“ — IMMER, sobald der Direktversand an ist.

    Hier ist die fehlende Meldung die Meldung: Ohne Probe-Postfach oder ohne bestandene Probe weiss niemand, ob Post
    über den eigenen Weg ankommt. Die Bewertung kommt aus derselben Funktion
    wie Oberfläche und Aufgabe (direktversand_probe.bewertung)."""
    import direktversand
    if not direktversand.aktiv():
        return ""
    import direktversand_probe
    ampel, text = direktversand_probe.bewertung()
    zeilen = _row("Direktversand-Probe", text, _PROBE_FARBE.get(ampel, "#e74c3c"))
    # Externe Probe-Empfänger nur, wenn welche eingetragen sind (Empfehlung,
    # keine Pflicht) — je Adresse eine Zeile, eigene Ampel.
    for e in direktversand_probe.extern_bewertung():
        zeilen += _row(f"Direktversand-Probe → {e['adresse']}", e["text"],
                       _PROBE_FARBE.get(e["ampel"], "#888"))
    return zeilen


def _sicherung_row() -> str:
    """Automatische Sicherung, nur wenn sie eingerichtet ist. Eine ausgebliebene fällt sonst erst auf, wenn man sie braucht."""
    import gateway_sicherung
    try:
        if not gateway_sicherung.eingerichtet() or not (s := gateway_sicherung.stand())["ein"]:
            return ""
        letzte = _ortszeit_text(s["letzte"].get("zeit")).removeprefix("seit ")
        text = f"{letzte}, geprüft, {s['letzte'].get('anzahl', 0)} am Ziel" if letzte else "noch keine"
        stoerung = gateway_sicherung.stoerung()
        return _row("Letzte Sicherung", text + (f". {stoerung}" if stoerung else ""), "#e74c3c" if stoerung else "")
    except Exception as exc:                                    # noqa: BLE001
        return _row("Letzte Sicherung", f"Stand nicht lesbar: {exc}", "#e74c3c")


def _dmarc_row() -> str:
    """Zeile „DMARC-Berichte“ — IMMER, sobald ein Ziel eingetragen ist, mit
    Bezugsgröße (Zahl der Berichte). „0 Befunde“ ohne Berichte hiesse sonst
    „alles gut“, obwohl nichts angekommen ist. Bewertung aus derselben Funktion
    wie Oberfläche und Abnahme (dmarc_berichte.bewertung)."""
    import dmarc_berichte
    ampel, text = dmarc_berichte.bewertung()
    if ampel == "keine":
        return ""
    return _row("DMARC-Berichte", text, _PROBE_FARBE.get(ampel, "#e74c3c"))


def send_dmarc_befunde(neue: list[dict]) -> bool:
    """An die Verwaltung: neue DMARC-Befunde der Stufen hoch/mittel.

    Je Befund nur EINMAL (dmarc_berichte merkt die Kennung). Abschaltbar über
    `NOTIFY_DMARC`; der Tagesbericht zeigt die Zahl unabhängig davon."""
    to = _get_notify_to()
    if not to or not neue or not _should_notify("NOTIFY_DMARC"):
        return False
    hoch = sum(b["stufe"] == "hoch" for b in neue)
    zeilen = "".join(
        f'<li style="margin-bottom:10px"><strong>{_esc(b["stufe"])}:</strong> {_esc(b["text"])}'
        f'<br><span style="color:#6b7280">{_esc(b["empfehlung"])}</span></li>'
        for b in neue[:30])
    rest = f"<p>… und {len(neue) - 30} weitere.</p>" if len(neue) > 30 else ""
    body = (f"<p>Die Auswertung der DMARC-Sammelberichte hat {len(neue)} neue "
            f"{texte.wort(len(neue), 'Befund', 'Befunde')} ergeben:</p><ul>{zeilen}</ul>{rest}"
            f"<p>Alle Quellen und Befunde: <em>Protokolle → DMARC</em>.</p>")
    return _graph_send(to, f"DMARC: {len(neue)} neue Befunde" + (f" ({hoch} hoch)" if hoch else ""),
                       _html_wrap("Neue DMARC-Befunde", "#c2410c" if hoch else "#b45309", body))


def send_auto_update(d: dict) -> bool:
    """An die Verwaltung: Ergebnis einer Nacht mit automatischem Update (auto_update.py). Abschaltbar über
    `NOTIFY_AUTO_UPDATE`."""
    to = _get_notify_to()
    if not to or not _should_notify("NOTIFY_AUTO_UPDATE"):
        return False
    gescheitert = "gescheitert" in (d.get("gateway"), d.get("os"))
    zeilen = []
    if d.get("gateway") == "eingespielt":
        zeilen.append(_row("Gateway", f"auf v{d.get('gateway_fassung') or d.get('gateway_ziel') or '?'} aktualisiert", "#15803d"))
    elif d.get("gateway"):
        zeilen.append(_row("Gateway", f"{d['gateway']}: {d.get('gateway_text') or ''}", "#dc2626"))
    if d.get("os") == "eingespielt":
        zeilen.append(_row("Betriebssystem", f"{d.get('os_pakete') or 0} Pakete eingespielt", "#15803d"))
    elif d.get("os"):
        zeilen.append(_row("Betriebssystem", f"{d['os']}: {d.get('os_text') or ''}", "#dc2626" if d["os"] == "gescheitert" else ""))
    if d.get("neustart_noetig"):
        zeilen.append(_row("Neustart", "Der Host verlangt einen Neustart. Starte ihn unter Betrieb → Updates neu.", "#b45309"))
    body = (f'<table style="border-collapse:collapse">{"".join(zeilen)}</table>'
            "<p>Einzelheiten und Protokoll: <em>Einstellungen → Betrieb → Updates</em>.</p>")
    return _graph_send(to, "Automatisches Update: " + ("gescheitert" if gescheitert else "erledigt"),
                       _html_wrap("Automatisches Update", "#dc2626" if gescheitert else "#15803d", body))


def _eingang_rows(dval) -> str:
    """Zeilen zur Ablage externer Post (Graph++) und zu nicht bestätigten Signaturen.

    „Eingang abgelegt (Graph / IMAP)" steht IMMER, wenn Graph++ den Graph-Weg
    nutzt — auch mit 0: Der Weg ist neu, und „0 / 12" heisst, dass er nicht
    trägt und alles auf IMAP zurückfällt. Die
    Signatur-Zeile nur bei Vorkommen — ein Warnzähler, dessen 0 nichts sagt."""
    zeilen = ""
    if (settings_store.reinject_mode() == "graph_plus"
            and settings_store.graph_plus_eingang() == "graph"):
        g, i = dval("eingang_graph"), dval("eingang_imap")
        zeilen += _row("Eingang abgelegt (Graph / IMAP)", f"{g} / {i}",
                       "#e67e22" if i and not g else "")
    if settings_store.reinject_mode() == "graph_plus":
        # Immer zeigen, auch bei 0: Greift ein Ersatzweg, kommt die Post an, aber mit Einbußen (Kopfzeilen,
        # Empfängerliste). Ohne diese Zeile fiele das niemandem auf.
        e, g587 = dval("eingang_ersatzweg"), dval("gemischt_587")
        abgelegt, m = dval("eingang_graph") + dval("eingang_imap"), dval("gemischt_ersatzweg")
        zeilen += _row("Eingang über Ersatzweg zugestellt", f"{e} von {abgelegt + e}", "#e67e22" if e else "")
        zeilen += _row("Gemischte Empfänger oder Blindkopie nicht über Port 587", f"{m} von {g587 + m}", "#e67e22" if m else "")
    if settings_store.reinject_mode() == "smtp" and settings_store.get("GRUPPEN_VIA_GRAPH") is not False:
        g, s = dval("gruppe_graph"), dval("gruppe_smarthost")
        zeilen += _row("Post an nur-interne Gruppen über Graph", f"{g} von {g + s}", "#e67e22" if s else "")
    if dval("smime_unbestaetigt"):
        zeilen += _row("Signatur nicht bestätigt (entfernt, Warnvermerk)",
                       dval("smime_unbestaetigt"), "#e67e22")
    return zeilen


_MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
           "September", "Oktober", "November", "Dezember")


def _ortszeit_text(iso: str | None) -> str:
    """ISO (UTC) → „20.11.2026 08:00“ in der Anzeige-Zeitzone; "" ohne Wert."""
    if not iso:
        return ""
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return "seit " + t.astimezone(settings_store.anzeige_zone()).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return ""


def send_daily_report(daily: dict, total: dict) -> bool:
    to = _get_notify_to()
    if not to:
        return False

    import socket
    import smime_store
    import stats as _stats_mod
    import config
    from pathlib import Path

    # Ortszeit wie die Übersicht (stats.heute) — Monat und Datum der Überschrift.
    now = datetime.now(settings_store.anzeige_zone())
    date_str = now.strftime("%d.%m.%Y %H:%M")
    monthly = _stats_mod.get_period(now.year, now.month)

    # Abgewiesene/gedrosselte Anmeldungen (Web-UI, 587) und Quell-IP-Ablehnungen
    # (Port 25) seit dem letzten Bericht — dieselbe „seit-letztem-Bericht"-Herkunft
    # wie die übrigen Tageswerte (verbraucht den eigenen Snapshot, daher genau
    # einmal je Bericht). Sichtbarkeit gegen stille Angriffe.
    import anmelde_ereignisse as _ae
    _abgewiesen = _ae.seit_letztem_bericht()

    # ── Heute ──
    def dval(key):
        return daily.get(key, 0)

    def mval(key):
        return monthly.get(key, 0)

    rows_today = "".join([
        _row("Mails verarbeitet",      dval("processed")),
        _row("S/MIME signiert",        dval("smime_signed")),
        _row("S/MIME verschlüsselt",   dval("smime_encrypted")),
        _row("S/MIME entschlüsselt",   dval("smime_decrypted")),
        _row("S/MIME signiert empfangen", dval("smime_signiert_empfangen")),
        _row("Zertifikate gesammelt",dval("certs_harvested")),
        _row("Graph API Aufrufe",      dval("graph_api_calls")),
        _row("Key Vault Signaturen",   dval("kv_sign_calls")),
        # Getrennt von den Signaturen: die halbstündliche Schlüssel-Prüfung des
        # Gesundheits-Checks. In „Key Vault Signaturen" mitgezählt, ließe sie den
        # Bericht nach Signier-Verkehr aussehen, den es nicht gab.
        _row("Schlüssel-Prüfungen (Key Vault)", dval("kv_key_pruefung"), "#888"),
        _row("Fallbacks",  dval("fallback"), "#e67e22" if dval("fallback") else ""),
        _row("Fehler",     dval("errors"),   "#e74c3c" if dval("errors")   else ""),
        # Nur zeigen, wenn es etwas zu zeigen gibt — eine Dauerzeile mit 0
        # wuerde ueberlesen, und genau darauf kommt es hier an.
        (_row(f"Lexware-Belege mit unbekanntem Aufbau (von {dval('lexware_belege')})",
              dval("lexware_unbekannt"), "#e67e22")
         if dval("lexware_unbekannt") else ""),
        (_row(f"Antworten ohne erkannte Zitatgrenze (von {dval('antwort_einfuegungen')})",
              dval("antwort_ohne_zitatgrenze"), "#e67e22")
         if dval("antwort_ohne_zitatgrenze") else ""),
        (_row(f"Verdacht auf Doppelsignatur (von {dval('sig_eingefuegt')})",
              dval("doppelsignatur_verdacht"), "#e67e22")
         if dval("doppelsignatur_verdacht") else ""),
        (_row("Zertifikate abgelehnt (ungültig)", dval("cert_ungueltig"), "#e67e22")
         if dval("cert_ungueltig") else ""),
        (_row("Zertifikate abgelehnt (widerrufen)", dval("cert_widerrufen"), "#e74c3c")
         if dval("cert_widerrufen") else ""),
        # Eine Stoerung, kein Zertifikatsmangel. Steht das dauerhaft hier, ist es
        # meist die eigene Firewall — und der Versand laeuft still ueber das
        # Portal statt verschluesselt.
        (_row("Sperrliste nicht erreichbar", dval("cert_crl_unerreichbar"), "#e67e22")
         if dval("cert_crl_unerreichbar") else ""),
        # Fuer diese Empfaenger greift die Widerrufspruefung gar nicht — ihre
        # Zertifikate nennen keine Sperrlisten-Adresse.
        (_row("Zertifikate ohne Sperrlisten-Adresse", dval("cert_ohne_crl"), "#888")
         if dval("cert_ohne_crl") else ""),
        # Wartet etwas, verhindert eine ausstehende Entscheidung die
        # Verschluesselung — kein Zertifikatsmangel, sondern eine Aufgabe.
        (_row("Zertifikate warten auf Freigabe", dval("cert_wartet"), "#b45309")
         if dval("cert_wartet") else ""),
        # Abwesenheitsantworten des Gateways für abgelegte Post — nur wenn es
        # welche gab; ohne Abwesenheit ist die Null der Normalfall.
        (_row("Abwesenheitsantworten (Gateway)", dval("oof_ablage_antwort"))
         if dval("oof_ablage_antwort") else ""),
        _eingang_rows(dval),
        # ⚠️ Hier gilt das UMGEKEHRTE: Diese Zeile erscheint IMMER, auch mit 0.
        # Bei der Ketten-Erkennung ist die Null die Meldung — sie bedeutet,
        # dass Signaturen womoeglich doppelt hinausgehen — ohne Dauerzeile
        # bliebe ein Ausfall der Erkennung unbemerkt.
        _row("Antworten in Ketten", _ketten_text(dval("antworten"),
                                                  dval("stapel_verhindert")),
             _ketten_farbe(dval("antworten"), dval("stapel_verhindert"))),
        # Empfängerbilanz: IMMER, auch mit 0 — die Null ist die Meldung („geprüft, nichts verloren"),
        # und sie braucht ihre Bezugsgröße.
        _row("Empfänger-Bilanz", _bilanz_text(dval("bilanz_geprueft"), dval("bilanz_luecke"),
                                               dval("bilanz_doppelt")),
             "#e74c3c" if (dval("bilanz_luecke") or dval("bilanz_doppelt")) else ""),
        (_row("Zurückgehalten: Zustellstatus unklar", str(dval("zustellstatus_unklar")), "#e74c3c")
         if dval("zustellstatus_unklar") else ""),
        (_row("Zurückgehalten: Schleife vermutet", str(dval("schleife_vermutet")), "#e74c3c")
         if dval("schleife_vermutet") else ""),
        (_row("Warteschlange über der Warnschwelle", str(dval("held_ueber_schwelle")), "#e74c3c")
         if dval("held_ueber_schwelle") else ""),
        (_row("Warteschlange VOLL — Mails nicht zurückgehalten", str(dval("held_voll")), "#e74c3c")
         if dval("held_voll") else ""),
        (_row("Doppelt eingelieferte Nachrichten nicht erneut zugestellt", str(dval("duplikat_unterdrueckt")), "#888")
         if dval("duplikat_unterdrueckt") else ""),
        (_row("Wiedereinlieferung mit neuer Kennung zugestellt", str(dval("wiedereinlieferung_neue_kennung")), "#888")
         if dval("wiedereinlieferung_neue_kennung") else ""),
        (_row("Nach Neustart erneut eingeliefert, Ausgang unklar — zugestellt, Doppel möglich",
              str(dval("wiedereinlieferung_ausgang_unklar")), "#e74c3c")
         if dval("wiedereinlieferung_ausgang_unklar") else ""),
        (_row("Listener ausgelastet — Einlieferungen vorübergehend abgelehnt (451)", str(dval("arbeiter_voll")), "#e74c3c")
         if dval("arbeiter_voll") else ""),
        (_row("Meldungen an externe Absender unterdrückt (Rückstreuung)", str(dval("ndr_extern_unterdrueckt")), "#888")
         if dval("ndr_extern_unterdrueckt") else ""),
        (_row("Meldungen an Absender unterdrückt (Flut)", str(dval("ndr_unterdrueckt")), "#e74c3c")
         if dval("ndr_unterdrueckt") else ""),
        # Herkunftsprüfung: nur bei Post ohne Tenant-Kennung, dann MIT
        # Bezugsgröße — „3 von 400" ist zu deuten, „3" allein nicht.
        # Eigene Exchange-Post abgewiesen (exo_erkennung): nur bei Vorkommen —
        # ein Fehlerzähler, dessen 0 keine Aussage braucht; das Band trägt den Alarm.
        (_row("Eigene Exchange-Post abgewiesen", str(dval("exo_eigene_abgewiesen")), "#e74c3c")
         if dval("exo_eigene_abgewiesen") else ""),
        (_row("Verschlüsselung fehlgeschlagen (nicht versandt)",
              str(dval("smime_encrypt_fehler")), "#e74c3c")
         if dval("smime_encrypt_fehler") else ""),
        (_row("Nicht zugestellt: interne Signatur ließ sich nicht entfernen", str(dval("intern_nicht_entfernbar")), "#e74c3c")
         if dval("intern_nicht_entfernbar") else ""),
        (_row("Entschlüsselung fehlgeschlagen (verschlüsselt zugestellt)",
              str(dval("smime_decrypt_fehler")), "#e74c3c")
         if dval("smime_decrypt_fehler") else ""),
        (_row("Tenant-Weiterleitung fehlgeschlagen", str(dval("tenant_fehler")), "#e74c3c")
         if dval("tenant_fehler") else ""),
        (_row("Ohne Empfängerzertifikat abgewiesen", str(dval("ohne_zertifikat")), "#e67e22")
         if dval("ohne_zertifikat") else ""),
        # Signaturzertifikat abgelaufen → unsigniert versandt (seit v1.12.145).
        (_row("Unsigniert versandt (Zertifikat abgelaufen/widerrufen)",
              str(dval("smime_unsigniert_abgelaufen")), "#e74c3c")
         if dval("smime_unsigniert_abgelaufen") else ""),
        # Muss in stats.KEYS stehen, sonst wird der Zähler verworfen.
        (_row("Zustellfehler, in die Warteschlange gelegt", str(dval("delivery_queued")), "#e67e22")
         if dval("delivery_queued") else ""),
        (_row("Graph-Rücklauf, in die Warteschlange gelegt", str(dval("graph_ruecklauf")), "#e67e22")
         if dval("graph_ruecklauf") else ""),
        (_row("Graph-Rücklauf, danach zugestellt", str(dval("graph_ruecklauf_geheilt")))
         if dval("graph_ruecklauf_geheilt") else ""),
        # Immer zeigen, auch bei 0: Die Null ist die Aussage.
        _row("Eigene Absenderadresse von außen",
             f"{dval('absender_eigen_extern')} von {dval('exo_erkannt')}, davon {dval('absender_unbestaetigt')} angehalten",
             *(("#e67e22",) if dval("absender_unbestaetigt") else ())),
        (_row("#enc an rein interne Empfänger normal zugestellt", str(dval("enc_intern_normal")))
         if dval("enc_intern_normal") else ""),
        (_row("Durchgereicht wegen #nogw", str(dval("nogw_durchgereicht")))
         if dval("nogw_durchgereicht") else ""),
        (_row("Debug-Aufzeichnung: aufgezeichnete Mails", str(dval("aufzeichnung_mails")))
         if dval("aufzeichnung_mails") else ""),
        (_row("Ohne Tenant-Kennung angenommen",
              f"{dval('tenant_ohne_kopf')} von "
              f"{dval('tenant_geprueft') + dval('tenant_ohne_kopf')}", "#e67e22")
         if dval("tenant_ohne_kopf") else ""),
        *[_row(text, dval(k), "#e67e22") if dval(k) else ""
          for k, text in (("smtp_grenze_verbindung", "Verbindungen über der Obergrenze abgelehnt"),
                          ("smtp_grenze_empfaenger", "Empfänger über der Obergrenze zurückgestellt"))],
        # Angriffs-Indikator: nur zeigen, wenn es etwas gab. Eine Dauerzeile mit
        # 0 würde überlesen — hier zählt gerade der Ausschlag.
        *[(_row(_ae.LABELS.get(q, q), _abgewiesen[q], "#e67e22")
           if _abgewiesen.get(q) else "") for q in _ae.QUELLEN],
        *_notbetrieb_zeilen(dval),
    ])

    # ── Diesen Monat ──
    month_label = f"{_MONATE[now.month - 1]} {now.year}"   # %B wäre ohne deutsche Locale englisch
    rows_month = "".join([
        _row("Mails verarbeitet",      mval("processed")),
        _row("S/MIME signiert",        mval("smime_signed")),
        _row("S/MIME verschlüsselt",   mval("smime_encrypted")),
        _row("S/MIME entschlüsselt",   mval("smime_decrypted")),
        _row("S/MIME signiert empfangen", mval("smime_signiert_empfangen")),
        _row("Zertifikate gesammelt",mval("certs_harvested")),
        _row("Fallbacks",  mval("fallback"), "#e67e22" if mval("fallback") else ""),
        _row("Fehler",     mval("errors"),   "#e74c3c" if mval("errors")   else ""),
        _row("Antworten in Ketten", _ketten_text(mval("antworten"),
                                                  mval("stapel_verhindert")),
             _ketten_farbe(mval("antworten"), mval("stapel_verhindert"))),
    ])

    # ── Gateway-Info ──
    hostname = settings_store.get("PUBLIC_HOSTNAME") or ""
    ip_str = ""
    if hostname:
        try:
            ip_str = socket.gethostbyname(hostname)
        except Exception:
            pass
    container_host = socket.gethostname()
    uptime_str = ""
    try:
        started = _stats_mod.get_session_start()
        if started:
            delta = now - datetime.fromisoformat(started)
            h, rem = divmod(int(delta.total_seconds()), 3600)
            m = rem // 60
            uptime_str = f"{h}h {m}m"
    except Exception:
        pass

    # Zentrale Abwesenheitsnotiz: laufende Zahl MIT Bezugsgröße. Erscheint immer,
    # wenn die Funktion an ist — die Null („0 von N aktiv") ist hier die Meldung.
    # Fehlender Consent (kein_zugriff) ist ein STILLER Ausfall (die Notiz würde
    # nicht normalisiert, ohne dass es auffällt) → rot.
    ooo_row = ""
    import abwesenheit as _abw
    if _abw.zentral_aktiv():
        _ol = settings_store.get("_OOO_LAST") or {}
        _n = _ol.get("gesamt", 0)
        _aktiv = _ol.get("gesetzt", 0) + _ol.get("unveraendert", 0)
        _kz = _ol.get("kein_zugriff", 0)
        _txt = f"{_aktiv} von {_n} Postfächern mit zentralem Text"
        _col = ""
        _ue = _ol.get("uebersprungen", 0)
        if _ue:
            _txt += f" · {_abw.ausfall_text(_ol.get('uebersprungen_code'))}, {_ue} übersprungen"
            _col = "#e67e22"
        if _kz:
            # Ursache je Postfach aus dem Graph-Fehlertext (abwesenheit.zugriff_stand):
            # Zugriffsrichtlinie der App (nach Freigabe bis 2 h normal) oder fehlende Zustimmung.
            _zs = _abw.zugriff_stand()
            _r = sum(e["grund"] == _abw.RICHTLINIE for e in _zs)
            _z = sum(e["grund"] == _abw.ZUSTIMMUNG for e in _zs)
            _teile = ([f"{_r} durch die Zugriffsrichtlinie der App"] if _r else []) + \
                     ([f"{_z} ohne Berechtigung MailboxSettings.ReadWrite"] if _z else [])
            _txt += f" · kein Zugriff auf {_kz}" + (f" ({', '.join(_teile)})" if _teile else "")
            _col = "#e74c3c"
        ooo_row = _row("Zentrale Abwesenheit", _txt, _col)

    gw_rows = "".join([
        _row("Version",           config.VERSION),
        _row("Hostname",          hostname or container_host),
        *([ _row("IP-Adresse", ip_str) ] if ip_str else []),
        *([ _row("Container-Uptime", uptime_str) ] if uptime_str else []),
        ooo_row,
        _direktversand_probe_row(),
        _dmarc_row(),
        _sicherung_row(),
    ])

    # ── TLS cert ──
    tls_block = ""
    try:
        from cryptography import x509
        cert_p = Path(config.SMTP_TLS_CERT)
        if cert_p.exists():
            cert = x509.load_pem_x509_certificate(cert_p.read_bytes())
            from smime_store import _get_expiry
            expiry = _get_expiry(cert)
            days = (expiry - now).days
            color = "#e74c3c" if days < 7 else "#e67e22" if days < 30 else "#27ae60"
            tls_block = (f'<h3 style="margin-top:20px">TLS-Zertifikat</h3>'
                         f'<table><tr><td style="padding:5px 16px 5px 0;color:#777">Let\'s Encrypt</td>'
                         f'<td style="color:{color};font-weight:700">{days} Tage '
                         f'(bis {expiry.strftime("%d.%m.%Y")})</td></tr></table>')
    except Exception:
        pass

    # ── Expiring S/MIME certs ──
    # Nur EIGENE Signatur-Zertifikate — nicht die der Kommunikationspartner
    # (list_recipient_certs). Ein Partner-Zertifikat ist für den Betreiber nicht
    # handhabbar und erneuert sich beim nächsten signierten Eingang von selbst;
    # unter einem roten „⚠ Ablaufende Zertifikate" wirkt es unnötig dringlich.
    # (Gleiche Begründung wie im Admin-Alarm, scheduler._check_smime_lifecycle.)
    warn_days = fristen.tage("CERT_WARN_DAYS")
    import ausscheiden
    warn_certs = [c for c in ausscheiden.ohne_ausgeschiedene(smime_store.list_certs())
                  if not c.get("error") and c.get("days_left", 999) <= warn_days]
    warn_block = ""
    if warn_certs:
        warn_rows = ""
        for c in warn_certs:
            color = "#e74c3c" if c.get("expired") else "#e67e22"
            label = "ABGELAUFEN" if c.get("expired") else f'{c["days_left"]} Tage'
            warn_rows += _row(c["email"], f'{label} (bis {c["expiry"]})', color)
        warn_block = f'<h3 style="color:#e74c3c;margin-top:20px">⚠ Ablaufende Zertifikate</h3><table>{warn_rows}</table>'

    # ── Unzustellbare Mails in der Warteschlange (Fallnetz) ──
    # Nach Verarbeitung/Entschlüsselung endgültig unzustellbare Post landet in der
    # Warteschlange statt verloren zu gehen. Damit dieses Fallnetz nicht still
    # anwächst, gehört die Zahl in den Tagesbericht.
    import held_mails as _held
    _df = _held.count("delivery_failed")
    queue_block = ""
    if _df:
        queue_block = (
            f'<h3 style="color:#e74c3c;margin-top:20px">⚠ Unzustellbare Mails in der '
            f'Warteschlange: {_df}</h3>'
            f'<p style="margin:4px 0">Nach Verarbeitung/Entschlüsselung nicht zustellbar. '
            f'Sie werden automatisch erneut zugestellt (Kadenz wie Exchange: minütlich, '
            f'dann alle 5, dann alle 15 Minuten, Aufgabe nach 2 Tagen). Bleibt es dauerhaft, '
            f'die Zustellwege prüfen — einsehen und sofort zustellen in der Oberfläche.</p>'
        )
    # Rücklauf (graph_reinject._ruecklauf_parken): eigener Graph-Versand kam ohne
    # Markierung zurück. Hier sichtbar, damit er nicht still untergeht.
    _rl = _held.count("ruecklauf")
    if _rl:
        queue_block += (
            f'<h3 style="color:#e74c3c;margin-top:20px">⚠ Rücklauf, nicht zugestellt: {_rl}</h3>'
            f'<p style="margin:4px 0">Diese Mails kamen nach dem Versand per Graph ohne '
            f'Gateway-Markierung zurück und warten in der Warteschlange. Das Gateway hat es schon '
            f'einmal erneut versucht. Stelle sie dort von Hand zu.</p>'
        )

    _seit = _ortszeit_text(daily.get("_seit"))
    body = (
        f'<h3 style="margin-top:4px">Seit dem letzten Bericht'
        f'{(" (" + _seit + ")") if _seit else ""} – bis {date_str}</h3>'
        f'<table>{rows_today}</table>'
        f'<h3 style="margin-top:20px">Statistiken {month_label}</h3>'
        f'<table>{rows_month}</table>'
        f'<h3 style="margin-top:20px">Gateway</h3>'
        f'<table>{gw_rows}</table>'
        f'{tls_block}{warn_block}{queue_block}'
    )
    html = _html_wrap(f"EXO Gateway – Tagesbericht {date_str}", "#2c3e50", body)

    return _graph_send(to, f"EXO Gateway Tagesbericht – {date_str}", html)


def send_startup_notification(version: str) -> bool:
    if not _should_notify("NOTIFY_STARTUP"):
        return False
    to = _get_notify_to()
    if not to:
        return False
    now = datetime.now(settings_store.anzeige_zone()).strftime("%d.%m.%Y %H:%M")
    body = (f'<table>'
            f'{_row("Zeitpunkt", now)}'
            f'{_row("Version", version)}'
            f'</table>')
    gw_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    html = _html_wrap(f"✓ {gw_name} gestartet", "#27ae60", body)
    return _graph_send(to, f"EXO Gateway gestartet – {now}", html)


def send_cert_expiry_alert(cert_info: dict) -> bool:
    if not _should_notify("NOTIFY_SMIME_EXPIRY"):
        return False
    to = _get_notify_to()
    if not to:
        return False
    days = cert_info.get("days_left", 0)
    expiry = cert_info.get("expiry", "?")
    addr = cert_info.get("email", "?")
    expired = cert_info.get("expired", False)
    color = "#e74c3c" if expired else "#e67e22"
    status = "ABGELAUFEN" if expired else f"läuft in {texte.zahl(days, 'Tag', 'Tagen')} ab"
    body = (f'<table>'
            f'{_row("Zertifikat", addr)}'
            f'{_row("Ablaufdatum", expiry)}'
            f'{_row("Status", status, color)}'
            f'</table>')
    if expired:
        # Seit v1.12.145 signiert das Gateway nicht mehr mit abgelaufenen
        # Zertifikaten (smime_signer.nur_abgelaufen) — das muss hier stehen.
        body += (f'<p><strong>Ausgehende Mails von {_esc(addr)} gehen unsigniert hinaus</strong>, '
                 'bis ein gültiges Zertifikat hinterlegt ist. Diese Erinnerung kommt einmal '
                 'pro Woche.</p>')
    html = _html_wrap(f"⚠ S/MIME Zertifikat {status}", color, body)
    subj = f"⚠ S/MIME Zertifikat {'abgelaufen' if expired else 'läuft ab'} – {addr}"
    return _graph_send(to, subj, html)


def _groesse(mb: float) -> str:
    return f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb:.0f} MB"


def _platz_hebel_html(posten: list | None) -> str:
    """Was belegt den Platz, und wo schafft man welchen? (plattenplatz.HEBEL, gemessen je Verzeichnis)"""
    import plattenplatz
    zeilen = ""
    for p in posten or []:
        zeilen += (f'<li><strong>{_esc(p["name"])}</strong> — {_groesse(p["mb"])}'
                   + (f'<br><span style="color:#64748b">{_esc(p["hebel"])}</span>' if p["hebel"] else "")
                   + "</li>")
    belegt = (f'<p style="margin-top:14px"><strong>Das belegt den Platz</strong> (letzte Messung):</p>'
              f'<ul style="margin:4px 0 0 18px">{zeilen}</ul>') if zeilen else ""
    return (belegt + '<p style="margin-top:14px"><strong>Was du tun kannst</strong></p>'
            '<ul style="margin:4px 0 0 18px"><li>Aufbewahrung senken — die Regler stehen oben bei den '
            'Posten.</li>'
            f'<li>{_esc(plattenplatz.HEBEL_PLATTE)}</li></ul>')


def _prognose_zeile(pr: dict | None) -> str:
    if not pr:
        return ""
    reicht = "reicht noch etwa %.0f Tage" % pr["tage"]
    zuwachs = "%s je Tag (Mittel der letzten Tage)" % _groesse(pr["zuwachs_mb_tag"])
    return _row("Prognose", reicht, "#dc2626") + _row("Zuwachs", zuwachs)


def send_addins_hochladen(arten: list[str], erinnerung: bool) -> bool:
    """Ein Outlook-Add-in ist hochzuladen (addin_hinweis.py)."""
    to = _get_notify_to()
    if not to or not _should_notify("NOTIFY_ADDINS"):
        return False
    import addin_umstieg
    import aufgaben
    import aussenadresse
    namen = _esc(aufgaben.addin_namen(arten))
    mehrere = len(arten) > 1
    titel = ("Neue Outlook-Add-ins zum Hochladen bereit" if mehrere else "Neues Outlook-Add-in zum Hochladen bereit")
    if erinnerung:
        titel = "Erinnerung: " + titel
    erster = (f"Seit einer Woche {'warten' if mehrere else 'wartet'} <strong>{namen}</strong> auf das Hochladen." if erinnerung else
              f"{_esc(aufgaben.addin_namen(['verfassen']))} ist verteilt. Jetzt ist <strong>{namen}</strong> an der Reihe."
              if arten == ["knopf"] and addin_umstieg.eben_freigegeben() else f"Im Microsoft 365 Admin Center fehlt die aktuelle Fassung von <strong>{namen}</strong>.")
    basis = aussenadresse.konfiguriert()
    body = (f"<p>{erster}</p><p>Das Hochladen dauert etwa eine Minute. Du meldest dich dabei einmal als globaler Administrator an. "
            "Bis dahin arbeiten die bisherigen Add-ins weiter.</p>"
            + (_knopf(f"{basis}/setup#addin-hochladen", "Zum Hochladen") if basis else "")
            + '<p style="font-size:13.5px;color:#4b5563">Du kommst auch ohne diesen Link hin: Öffne dein Gateway wie gewohnt, '
              "dort steht oben ein Banner.</p>")
    return _graph_send(to, titel, _html_wrap(titel, "#1e40af", body))


def send_plattenplatz_prognose(m: dict, pr: dict, posten: list | None = None) -> bool:
    """Der Platz reicht beim Zuwachs der letzten Tage in weniger als plattenplatz.PROGNOSE_WARN_TAGE Tagen —
    auch wenn die Belegung noch unter der Warnschwelle liegt. Höchstens einmal pro Tag."""
    if settings_store.get("NOTIFICATIONS_ENABLED") is False:
        return False
    to = _get_notify_to()
    if not to:
        return False
    import plattenplatz
    belegt = "%.1f %%" % m["pct"]
    body = (f'<table>{_prognose_zeile(pr)}'
            f'{_row("Belegt", belegt)}'
            f'{_row("Frei", _groesse(m["free_mb"]))}'
            f'{_row("Gesamt", _groesse(m["total_mb"]))}</table>'
            f'<p>Die Prognose rechnet den Zuwachs der letzten Tage fort. Gewarnt wird bei weniger als '
            f'{plattenplatz.PROGNOSE_WARN_TAGE} Tagen, damit Zeit bleibt, die Platte zu vergrößern. '
            'Diese Erinnerung kommt höchstens einmal am Tag.</p>' + _platz_hebel_html(posten))
    html = _html_wrap("⚠ Speicherplatz reicht nur noch wenige Tage", "#dc2626", body)
    return _graph_send(to, f"⚠ Speicherplatz reicht noch etwa {pr['tage']:.0f} Tage", html)


def send_plattenplatz_prognose_entwarnung(m: dict, pr: dict | None) -> bool:
    if settings_store.get("NOTIFICATIONS_ENABLED") is False:
        return False
    to = _get_notify_to()
    if not to:
        return False
    text = ("reicht noch etwa %.0f Tage" % pr["tage"]) if pr else "Der Verbrauch wächst nicht mehr"
    zeile = _row("Prognose", text, "#15803d")
    body = f'<table>{zeile}{_row("Frei", _groesse(m["free_mb"]))}</table>'
    html = _html_wrap("✓ Speicherplatz reicht wieder länger", "#15803d", body)
    return _graph_send(to, "✓ Entwarnung: Speicherplatz reicht wieder länger", html)


def send_plattenplatz_warnung(m: dict, pr: dict | None = None, posten: list | None = None) -> bool:
    """Datenvolumen ≥ plattenplatz.KRIT_PCT belegt (höchstens einmal pro Tag,
    plattenplatz.pruefen). Folgt dem Hauptschalter der Benachrichtigungen;
    eigener Schalter bewusst nicht — ein volles Volumen hält den Mailfluss an."""
    if settings_store.get("NOTIFICATIONS_ENABLED") is False:
        return False
    to = _get_notify_to()
    if not to:
        return False
    import plattenplatz
    belegt = f"{m['pct']:.1f} %"
    body = (f'<table>'
            f'{_row("Belegt", belegt, "#dc2626")}'
            f'{_row("Frei", _groesse(m["free_mb"]))}'
            f'{_row("Gesamt", _groesse(m["total_mb"]))}'
            f'{_row("Verzeichnis", m["pfad"])}'
            f'{_prognose_zeile(pr)}'
            f'</table>'
            f'<p>Ab {plattenplatz.KRIT_PCT} % wird gewarnt. Läuft das Volumen voll, können '
            'Warteschlange, Mail-Protokoll und Notbetrieb-Kopie nicht mehr schreiben. '
            'Bitte Platz schaffen oder das Volumen vergrößern. Diese Erinnerung kommt '
            f'höchstens einmal am Tag; unter {plattenplatz.ENTWARNUNG_PCT} % folgt eine Entwarnung.</p>'
            + _platz_hebel_html(posten))
    html = _html_wrap("⚠ Datenvolumen fast voll", "#dc2626", body)
    return _graph_send(to, f"⚠ Datenvolumen zu {m['pct']:.0f} % belegt", html)


def send_plattenplatz_entwarnung(m: dict) -> bool:
    if settings_store.get("NOTIFICATIONS_ENABLED") is False:
        return False
    to = _get_notify_to()
    if not to:
        return False
    belegt = f"{m['pct']:.1f} %"
    body = (f'<table>'
            f'{_row("Belegt", belegt, "#15803d")}'
            f'{_row("Frei", _groesse(m["free_mb"]))}'
            f'</table>')
    html = _html_wrap("✓ Datenvolumen wieder im grünen Bereich", "#15803d", body)
    return _graph_send(to, f"✓ Entwarnung: Datenvolumen zu {m['pct']:.0f} % belegt", html)


def send_le_renewed(domain: str, new_expiry: str) -> bool:
    if not _should_notify("NOTIFY_LE_EVENTS"):
        return False
    to = _get_notify_to()
    if not to:
        return False
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    import aussenadresse
    base = (aussenadresse.basis() or "").rstrip("/")
    # ⚠️ Deep-Link NUR zur NAVIGATION (Sprung zum Neustart-Knopf), NICHT zum
    # direkten Auslösen: Ein GET-Link, der eine Aktion triggert, würde von
    # Mail-Safe-Links vorab „detoniert" → ungewollter Neustart. Der Nutzer klickt
    # den Knopf im Erweitert-Bereich bewusst selbst.
    knopf = _knopf(f"{base}/settings/betrieb#neustart", "Zum Neustart-Bereich →") if base else ""
    body = (f'<table>'
            f'{_row("Domain", domain)}'
            f'{_row("Neues Ablaufdatum", new_expiry)}'
            f'{_row("Erneuert am", now)}'
            f'</table>'
            f'<p style="color:#e67e22;margin-top:16px">⚠ Container-Neustart empfohlen, damit das neue Zertifikat aktiv wird.</p>'
            f'{knopf}')
    html = _html_wrap("✓ Let's Encrypt Zertifikat erneuert", "#27ae60", body)
    return _graph_send(to, f"Let's Encrypt erneuert – {domain}", html)


# Was zu tun ist, hängt an der HERKUNFT des Zertifikats. Ein importiertes oder
# das separate SMTP-Zertifikat kann das Gateway gar nicht erneuern — der Alarm
# darf dort nicht „Let's Encrypt erneuern“ empfehlen.
ZU_TUN_LETS_ENCRYPT = ("Unter Einstellungen → Einrichtung → TLS-Zertifikat über Let's Encrypt "
                       "erneuern und danach neu starten.")
ZU_TUN_IMPORTIERT = ("Das Zertifikat ist importiert; das Gateway erneuert es nicht selbst. "
                     "Unter Einstellungen → Einrichtung → TLS-Zertifikat ein neues als PFX "
                     "importieren und danach neu starten.")
ZU_TUN_SMTP_SEPARAT = ("Das ist das separate SMTP-Zertifikat; das Gateway erneuert es nicht "
                       "selbst. Neues Zertifikat beantragen und unter Einstellungen → Mailfluss "
                       "→ SMTP-Zertifikat (separat) als PFX hochladen, danach neu starten. Läuft "
                       "es ab, scheitert die TLS-Prüfung der Connectoren, die diesen Namen erwarten.")


def send_le_expiry_alert(domain: str, days_left: int, expiry_str: str, *, zu_tun: str) -> bool:
    if not _should_notify("NOTIFY_LE_EVENTS"):
        return False
    to = _get_notify_to()
    if not to:
        return False
    log.warning("notification: Ablauf-Alarm TLS-Zertifikat %s (noch %d Tage, bis %s) an %s",
                domain, days_left, expiry_str, to)
    body = (f'<table>'
            f'{_row("Domain", domain)}'
            f'{_row("Ablaufdatum", expiry_str)}'
            f'{_row("Verbleibend", f"{days_left} Tage", "#e74c3c")}'
            f'</table>'
            f'<p style="margin-top:16px">{_esc(zu_tun)}</p>')
    html = _html_wrap("⚠ TLS-Zertifikat läuft bald ab", "#e74c3c", body)
    return _graph_send(to, f"⚠ TLS-Zertifikat läuft ab – {domain}", html)


# ── S/MIME Lifecycle: user renewal notifications ──────────────────────────────

def send_renewal_notification_to_user(
    user_email: str,
    cert_info: dict,
    upload_url: str,
    backend_name: str = "assisted_manual",
    user_config: dict | None = None,
) -> bool:
    """Send renewal instructions directly to the affected user's mailbox.

    Folgt NOTIFY_USER_CERT wie alle Mails an Postfachinhaber (Schalter „keine
    Mails an Postfachinhaber“)."""
    if not _should_notify("NOTIFY_USER_CERT"):
        return False
    from ca_backends import get_backend
    backend = get_backend(backend_name)
    days = cert_info.get("days_left", 0)
    expiry = cert_info.get("expiry", "?")

    instructions_html = backend.get_instructions_html(
        user_email, days, expiry, upload_url, user_config or {}
    )

    # Die Anleitung ist fertiges HTML der CA-Anbindung und wird angefügt, nicht
    # als Platzhalter eingesetzt — beim manuellen Bezug trägt sie den
    # Upload-Link, und ein Platzhalter liesse sich aus der Vorlage löschen.
    # Muss der Inhaber selbst etwas tun, steht zuerst, wie er die Mail prüft, ohne ihr zu folgen.
    pruefen = ""
    if not backend.can_auto_renew():
        import mitarbeiter
        wo = mitarbeiter.seite_wo()
        pruefen = "<p>Unsicher, ob diese Mail echt ist? " + (_esc(
            f"Öffne {wo.replace(' unter', '').replace('auf der Seite', 'im Browser')}, dann „Hilfe“. Unter „Signaturzertifikat "
            "selbst erneuern“ steht dieselbe Anleitung. Die Adresse der Zertifizierungsstelle bestätigt dir deine IT.")
            if wo else "Ruf deine IT an, bevor du etwas anklickst.") + "</p>"
    gerendert = _vorlage_rendern(
        "cert_renewal", kopf=pruefen, nachsatz=instructions_html, empfaenger=user_email,
        tage=days, ablauf=expiry, abgelaufen=days < 0,
        dringend=days <= 7)
    if gerendert is None:
        return False
    subject, html = gerendert
    return _graph_send(user_email, subject, html)


def _zertifikat_da(user_email: str, info: dict) -> tuple[str, str, str]:
    """(Titel, Satz, Zeilen) der Erfolgsmeldung, für jeden Weg gleich. `info` kommt aus smime_store.store_*."""
    import zertifikat_herkunft
    herkunft = info.get("herkunft") or ""
    titel = ("S/MIME-Zertifikat erneuert" if herkunft == zertifikat_herkunft.AUTOMATISCH else "Neues S/MIME-Zertifikat")
    return (titel, f'<p>Das S/MIME-Signaturzertifikat für <strong>{_esc(user_email)}</strong> {zertifikat_herkunft.mail_satz(herkunft)}</p>',
            f'{_row("Postfach", user_email)}{_row("Aussteller", info.get("issuer") or "–")}'
            f'{_row("Gültig bis", info.get("expiry") or "–", "#27ae60")}')


def send_cert_renewal_success(user_email: str, cert_info: dict) -> bool:
    """An die Verwaltung: Ein Zertifikat ist da (CASTLE oder über den Link hochgeladen)."""
    if not _should_notify("NOTIFY_CERT_RENEWAL"):
        return False
    to = _get_notify_to()
    if not to:
        return False
    titel, satz, zeilen = _zertifikat_da(user_email, cert_info)
    return _graph_send(to, f"✓ {titel} – {user_email}", _html_wrap(f"✓ {titel}", "#27ae60", f"{satz}<table>{zeilen}</table>"))


def send_cert_renewal_failure(user_email: str, error: str) -> bool:
    """An die Verwaltung: Der Inhaber konnte sein Zertifikat nicht über den Link hochladen."""
    if not _should_notify("NOTIFY_CERT_RENEWAL"):
        return False
    to = _get_notify_to()
    if not to:
        return False
    body = (
        f'<p>Der Inhaber von <strong>{_esc(user_email)}</strong> wollte sein S/MIME-Zertifikat über den Link hochladen. '
        f'Das hat nicht geklappt.</p>'
        f'<table>{_row("Grund", error, "#e74c3c")}</table>'
        f'<p style="margin-top:12px">Nächster Schritt: Hilf dem Inhaber weiter oder lade die Datei selbst unter S/MIME beim '
        f'Postfach hoch.</p>'
    )
    titel = "S/MIME-Zertifikat nicht hochgeladen"
    return _graph_send(to, f"✗ {titel} – {user_email}", _html_wrap(f"✗ {titel}", "#e74c3c", body))


def send_erneuerung_gescheitert(user_email: str, grund: str, ohne_zertifikat: bool) -> bool:
    """Administration: Eine Zertifikatsausstellung über CASTLE ist endgültig gescheitert."""
    if not _should_notify("NOTIFY_CERT_RENEWAL"):
        return False
    to = _get_notify_to()
    if not to:
        return False
    folge = ("Das Postfach hat jetzt <strong>kein gültiges Zertifikat</strong>: Seine Mails gehen unsigniert hinaus, "
             "bis ein neues ausgestellt ist." if ohne_zertifikat else
             "Das Postfach signiert weiter mit seinem bisherigen Zertifikat.")
    body = (
        f'<p>Die Ausstellung eines S/MIME-Zertifikats für <strong>{_esc(user_email)}</strong> über CASTLE '
        f'ist gescheitert.</p><p>{folge}</p>'
        f'<table>{_row("Grund", grund, "#e74c3c")}</table>'
        f'<p style="margin-top:12px">Nächster Schritt: unter S/MIME beim Postfach auf „Zurücksetzen“ und danach auf '
        f'„Zertifikat bestellen“ klicken.</p>'
    )
    titel = "Postfach ohne Zertifikat, Erneuerung gescheitert" if ohne_zertifikat else "Zertifikatsausstellung gescheitert"
    return _graph_send(to, f"✗ {titel} – {user_email}", _html_wrap(f"✗ {titel}", "#e74c3c", body))


def _portal_brand_header() -> str:
    """Corporate-Branding-Kopf (Logo + Firmenname) für Mails an Portal-Empfänger.
    Leerer String, wenn nichts konfiguriert ist."""
    import html as _h
    import portal_store
    name = (settings_store.get("PORTAL_BRAND_NAME") or "").strip()
    logo = portal_store.has_logo()
    if not (name or logo):
        return ""
    parts = []
    if logo:
        alt = _h.escape(name) if name else "Logo"
        parts.append(
            portal_store.logo_img(f"{portal_store.base_url()}/portal/logo", alt, 240, 52))
    if name:
        parts.append(
            f'<div style="font-size:13px;color:#6b7280;margin-top:6px;'
            f'letter-spacing:.02em">{_h.escape(name)}</div>')
    return ('<div style="text-align:center;padding:4px 0 14px;'
            'border-bottom:1px solid #eee;margin-bottom:18px">'
            + "".join(parts) + '</div>')


def send_license_expiry_warning(st: dict, days_left: int) -> bool:
    """Admin-Erinnerung: Fair-Use-Lizenz läuft ab (oder ist abgelaufen)."""
    to = _get_notify_to()
    if not to:
        return False
    lic = f'{st.get("customer", "")} (ID {st.get("lic_id", "?")})'
    mb = st.get("mailboxes") or 0
    mb_str = f"{mb} Postfächer" if mb else "unbegrenzte Postfächer"
    if days_left < 0:
        title, color = "✗ Lizenz abgelaufen", "#e74c3c"
        lead = (f'<p>Die Fair-Use-Lizenz ist am <strong>{st.get("expires", "?")}</strong> '
                f'abgelaufen — der Fair-Use-Hinweis erscheint wieder, sobald mehr als '
                f'100 Postfächer aktiviert sind.</p>')
        subject = "✗ Fair-Use-Lizenz abgelaufen"
    else:
        title, color = "⏰ Lizenz läuft bald ab", "#d97706"
        tage = texte.zahl(days_left, "Tag", "Tagen")
        lead = (f'<p>Die Fair-Use-Lizenz läuft in <strong>{tage}</strong> ab '
                f'(am {st.get("expires", "?")}).</p>')
        subject = f"⏰ Fair-Use-Lizenz läuft in {tage} ab"
    body = (
        lead
        + f'<table>{_row("Lizenz", lic)}{_row("Umfang", mb_str)}'
        + f'{_row("Gültig bis", st.get("expires", "?"), color)}</table>'
        + '<p style="margin-top:12px">Verlängerung über die Hub-Anbindung '
          '(Einstellungen → Lizenz & Konto) oder per Mail an '
          'support@zarenko.net.</p>'
    )
    return _graph_send(to, subject, _html_wrap(title, color, body))


def _sende_nutzer_mail(schluessel: str, user_email: str, ca_label: str, anhaenge: list[dict] | None = None, **werte) -> bool:
    """Eine der anpassbaren Nachrichten an den Postfachinhaber verschicken.

    Text und Betreff kommen aus `usermail` — entweder aus der vom Betreiber
    bearbeiteten Vorlage oder aus der mitgelieferten Fassung. Hier bleibt nur,
    was für alle gilt: die Abschaltbarkeit (`NOTIFY_USER_CERT`), der Rahmen und
    der Versand.

    ⚠️ Adresse und Anbietername werden hier NICHT maskiert — das erledigt die
    Vorlagenumgebung beim Einsetzen (`autoescape` greift auch bei
    `from_string`). Beides zu tun ergäbe `&amp;lt;script&amp;gt;` in der
    Nachricht: sichtbarer Unsinn statt Schutz (`test_ca_name_wird_maskiert`).
    """
    if not _should_notify("NOTIFY_USER_CERT"):
        return False
    gerendert = _vorlage_rendern(schluessel, empfaenger=user_email, ca=ca_label or "", **werte)
    if gerendert is None:
        return False
    betreff, html = gerendert
    return bool(_graph_send(user_email, betreff, html, **({"attachments": anhaenge} if anhaenge else {})))


def _vorlage_rendern(schluessel: str, kopf: str = "", footer: str | None = None,
                     nachsatz: str = "", **werte) -> tuple[str, str] | None:
    """`(Betreff, fertiges HTML)` einer anpassbaren Gateway-Nachricht.

    EIN Weg für alle Nachrichten aus `usermail`: Text und Betreff aus der
    Vorlage, Rahmen (Überschrift, Kopf, Fusszeile) von hier. `kopf` ist das
    Firmen-Branding der Portal-Nachrichten, `nachsatz` fertiges HTML unter dem
    Text, das die Vorlage nicht entfernen darf (der Antworttext des Portals).
    """
    import usermail
    ergebnis = usermail.rendern(schluessel, **werte)
    if ergebnis is None:
        return None
    betreff, rumpf = ergebnis
    v = usermail.VORLAGEN[schluessel]
    titel = betreff if v.get("ueberschrift", True) else ""
    if footer is None:                  # an Mitarbeiter
        import mitarbeiter
        # portal_reply beantworten Mitarbeiter nach außen: Zitiert stünde der Kontakt beim Externen.
        footer = _esc(mitarbeiter.fusszeile(mit_kontakt=schluessel != "portal_reply"))
        # Angefügtes in der Schriftgröße der Vorlage (template_builder: 11pt), sonst springt sie mitten in der Mail.
        kopf, nachsatz = (f'<div style="font-size:11pt;line-height:1.4">{t}</div>' if t else "" for t in (kopf, nachsatz))
    return betreff, _html_wrap(titel, v.get("farbe", "#1e40af"),
                               kopf + rumpf + nachsatz, footer=footer)


def _knopf(link: str, text: str) -> str:
    """Der EINE Knopf in Mails des Gateways (tests/test_mail_knopf.py): ganze Fläche antippbar, bricht am Handy als
    Block um. Die Tabellenzelle trägt die Farbe, weil das klassische Outlook den Innenabstand eines Links nicht kennt."""
    import html as _html
    return ('<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:18px 0"><tr>'
            '<td bgcolor="#0078d4" style="background:#0078d4;border-radius:8px;mso-padding-alt:14px 24px">'
            '<a href="' + _html.escape(link, quote=True) + '" style="display:inline-block;box-sizing:border-box;'
            'max-width:100%;padding:14px 24px;font-size:17px;line-height:1.3;color:#ffffff;font-weight:600;'
            'text-decoration:none">' + _html.escape(text) + '</a></td></tr></table>')


def _link_knopf(link: str, text: str) -> str:
    """Knopf mit Link unter einer Nachricht, dazu der Link als Text (manche
    Mailprogramme zeigen Knöpfe nicht). Fertiges HTML für `nachsatz` — kein
    Platzhalter, damit er sich aus einer angepassten Vorlage nicht löschen lässt."""
    import html as _html
    ziel = _html.escape(link, quote=True)
    return (_knopf(link, text) +
            '<p style="color:#4b5563;font-size:14px;line-height:1.5">'
            f'Geht der Knopf nicht? Kopiere diese Adresse in deinen Browser: <a href="{ziel}" style="word-break:break-all;overflow-wrap:anywhere">{ziel}</a></p>')


def send_renewal_notice_admin(email: str, ablauf: str, anbieter: str, ab: str, link: str) -> bool:
    """An die VERWALTUNG: Die automatische Verlängerung steht bevor (der Inhaber
    hat eingewilligt, oder der Bezugsweg braucht seine Zustimmung nicht). Abschaltbar über
    NOTIFY_RENEWAL_NOTICE. erneuerung_vorankuendigung.py."""
    if not _should_notify("NOTIFY_RENEWAL_NOTICE"):
        return False
    to = _get_notify_to()
    if not to:
        log.info("Ankündigung der Verlängerung für %s: keine Adresse der Verwaltung hinterlegt", email)
        return False
    body = (f'<table>'
            f'{_row("Postfach", email)}'
            f'{_row("Zertifikat läuft ab", ablauf)}'
            f'{_row("Verlängerung bei", anbieter)}'
            f'{_row("Bestellung ab", ab or "nächster Lauf")}'
            f'</table>'
            '<p>Das Gateway bestellt das neue Zertifikat automatisch. Ist das nicht '
            'gewünscht, schalte die automatische Verlängerung für dieses Postfach ab:</p>'
            + _link_knopf(link, "Automatische Verlängerung abschalten"))
    html = _html_wrap("S/MIME-Zertifikat wird bald automatisch verlängert", "#1e40af", body)
    return _graph_send(to, f"Ankündigung: S/MIME-Verlängerung für {email} ab {ab or 'demnächst'}", html)


def send_einwilligung_abgelehnt(email: str, anbieter: str, art: str = "abgelehnt") -> bool:
    """An die VERWALTUNG: Der Postfachinhaber hat die Zustimmung abgelehnt (`art`: oder widerrufen). Sie kommt einmal, denn danach fragt das
    Gateway für dieses Zertifikat nicht mehr von selbst. Folgt NOTIFY_RENEWAL_NOTICE wie die Ankündigung."""
    if not _should_notify("NOTIFY_RENEWAL_NOTICE"):
        return False
    to = _get_notify_to()
    if not to:
        log.info("Ablehnung der Zustimmung durch %s: keine Adresse der Verwaltung hinterlegt", email)
        return False
    import erneuerung_vorankuendigung
    ablauf = erneuerung_vorankuendigung.aktueller_ablauf(email)
    body = (f'<table>'
            f'{_row("Postfach", email)}'
            f'{_row("Zertifizierungsstelle", anbieter or "–")}'
            f'{_row("Zertifikat läuft ab", ablauf or "noch keines vorhanden")}'
            f'</table>'
            '<p>Der Postfachinhaber hat die Zustimmung zum Signaturzertifikat ' + art + '. Von selbst wird kein Zertifikat mehr bestellt'
            + (', und nach dem Ablauf werden die Mails des Postfachs nicht mehr digital signiert' if ablauf else '') +
            '. Das Gateway fragt für dieses Zertifikat nicht noch einmal von selbst.</p>'
            '<p>Neu fragen kannst du auf der S/MIME-Seite beim Postfach unter „Einwilligung“.</p>')
    html = _html_wrap(f"Zustimmung zum Signaturzertifikat {art}", "#b45309", body)
    return _graph_send(to, f"S/MIME: {email} hat die Zustimmung {art}", html)


def send_einwilligung_anfrage(user_email: str, link: str, backend, gueltig_bis: str = "", ablauf: str = "",
                              ab: str = "") -> bool:
    """An den POSTFACHINHABER: Zustimmung erbeten, dass das Gateway sein
    Postfach lesen und in seinem Namen bei der CA bestätigen darf.

    Mit `ablauf`/`ab` kündigt sie zugleich die Verlängerung an.

    Bewusst NICHT abschaltbar über NOTIFY_USER_CERT: Ohne diese Mail gibt es
    für ein Postfach ohne Admin-Einwilligung keinen Weg zum Zertifikat — sie ist
    Teil des Bestellablaufs, keine Benachrichtigung.
    """
    from urllib.parse import urlsplit
    from ca_backends.base import pruefung_text
    # Angefügt, kein Platzhalter: Wohin der Link führt und wie lange er gilt, darf aus keiner Fassung fehlen.
    knopf = (_knopf(link, "Ansehen und entscheiden") + f'<p>Der Link führt zu {_esc(urlsplit(link).hostname or "")}'
             + (f" und gilt bis zum {_esc(gueltig_bis)}" if gueltig_bis else "") + ".</p>")
    p = pruefung_text(backend)
    gerendert = _vorlage_rendern("einwilligung", nachsatz=knopf, empfaenger=user_email, ca=backend.get_ca_name(),
                                 pruefung=p["pruefung"], test=p["test"], gueltig_bis=gueltig_bis, ablauf=ablauf, ab=ab)
    if gerendert is None:
        return False
    betreff, html = gerendert
    return _graph_send(user_email, betreff, html)


def send_user_cert_verification_pending(user_email: str, ca_label: str, abschlussmail: bool = False) -> bool:
    """An den POSTFACHINHABER: gleich kommt eine Bestätigungsmail der CA.

    Ohne diesen Vorlauf trifft beim Mitarbeiter eine unerwartete, meist
    englische Mail einer ihm unbekannten Zertifizierungsstelle ein, die zum
    Klick auf einen Link binnen 24 Stunden auffordert — Merkmal für Merkmal
    das Muster einer Phishing-Mail. Wer geschult ist, klickt genau deshalb
    nicht. Die CA-Mail warnt sogar ausdrücklich, nicht zu bestätigen, wenn man
    nichts bestellt hat; bestellt hat aber der Arbeitgeber.

    Diese Mail kommt aus der eigenen Domäne und ordnet den Vorgang ein.
    """
    return _sende_nutzer_mail("cert_pending", user_email, ca_label, abschlussmail=abschlussmail)


def send_user_cert_ready(user_email: str, ca_label: str, originale: list[dict] | None = None) -> bool:
    """An den POSTFACHINHABER: fertig — und die Installationsaufforderung der
    CA ist für dieses Setup gegenstandslos.

    Die Ausstellungsmail der Zertifizierungsstelle lädt zum Installieren ein.
    Hier hält der Server den privaten Schlüssel; wer dem Link folgt, landet in
    einer Sackgasse und ruft anschließend beim Support an.
    `originale`: deren Mails als .eml-Anhang, wenn das Gateway sie ersetzt (ca_mails).
    True nur, wenn der Versand angenommen wurde.
    """
    return _sende_nutzer_mail("cert_ready", user_email, ca_label, anhaenge=originale, originale=bool(originale),
                             mehrere=len(originale or []) > 1)


def mails_an_inhaber() -> bool:
    """Gehen Mails an Postfachinhaber hinaus? Sonst fasst `ca_mails` ihren Posteingang nicht an."""
    return _should_notify("NOTIFY_USER_CERT")


def send_hub_cert_issued(email: str, provider: str, cert_info: dict | None = None) -> bool:
    """An die Verwaltung: Ein über den Hub oder direkt bestelltes Zertifikat ist da."""
    to = _get_notify_to()
    if not to:
        return False
    titel, satz, zeilen = _zertifikat_da(email, cert_info or {})
    return _graph_send(to, f"✓ {titel} – {email}",
                       _html_wrap(f"✓ {titel}", "#27ae60", f'{satz}<table>{zeilen}{_row("Anbieter", provider)}</table>'))


def send_hub_cert_rejected(email: str, provider: str, note: str = "") -> bool:
    """Admin-Warnung: Hub-Zertifikatsbestellung abgelehnt."""
    to = _get_notify_to()
    if not to:
        return False
    body = (
        f'<p>Eine Hub-Zertifikatsbestellung wurde abgelehnt.</p>'
        f'<table>{_row("Postfach", email)}{_row("Anbieter", provider)}'
        f'{_row("Grund", note or "—", "#e74c3c")}</table>'
        f'<p style="margin-top:12px">Ein eingezogener Betrag geht auf dasselbe '
        f'Zahlungsmittel zurück. Bitte ggf. manuell erneuern oder Anbieter wechseln.</p>'
    )
    html = _html_wrap("✗ S/MIME-Zertifikatsbestellung abgelehnt", "#e74c3c", body)
    return _graph_send(to, f"✗ Zertifikatsbestellung für {email} abgelehnt", html)


def send_portal_notification(
    sender_email: str,
    sender_name: str,
    recipient_email: str,
    subject: str,
    portal_url: str,
    retention_days: int,
) -> bool:
    """Notify recipient that a secure message is available in the portal.

    Gesendet DIREKT vom Postfach des ursprünglichen Absenders (Mail.Send gilt
    app-weit) — der Empfänger erkennt so den Absender, und der Versand hängt
    nicht von einem konfigurierten NOTIFICATION_MAILBOX ab.
    """
    from urllib.parse import urlsplit
    absender = f"{sender_name} <{sender_email}>" if sender_name else sender_email
    # Werte roh übergeben — die Vorlagenumgebung maskiert beim Einsetzen.
    gerendert = _vorlage_rendern(
        "portal_notification", kopf=_portal_brand_header(), footer=_portal_footer(),
        absender=absender, absender_name=sender_name or sender_email,
        betreff=subject, link=portal_url, tage=retention_days, host=urlsplit(portal_url).hostname or "",
        zugangscode=settings_store.get("SECURE_PORTAL_OTP") is not False)
    if gerendert is None:
        return False
    betreff, html = gerendert
    return _graph_send(recipient_email, betreff, html, sender=sender_email,
                       sender_name=sender_name)


def send_portal_otp(msg: dict, code: str) -> bool:
    """Zugangscode für eine Portal-Nachricht an den Empfänger senden."""
    recipient_email = msg["recipient_email"]
    sender_email    = msg["sender_email"]
    sender_name     = msg.get("sender_name") or sender_email
    import portal_store
    gerendert = _vorlage_rendern(
        "portal_otp", kopf=_portal_brand_header(), footer=_portal_footer(),
        absender=sender_name, code=code, minuten=portal_store.OTP_VALIDITY_MIN)
    if gerendert is None:
        return False
    betreff, html = gerendert
    return _graph_send(recipient_email, betreff, html, sender=sender_email,
                       sender_name=msg.get("sender_name") or "")


def send_portal_read_receipt(msg: dict) -> bool:
    """Notify original sender that their portal message was read."""
    sender_email    = msg["sender_email"]
    recipient_email = msg["recipient_email"]
    subject         = msg["subject"]
    read_at         = msg.get("read_at", "")
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        dt = datetime.fromisoformat(read_at)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(ZoneInfo("Europe/Berlin"))
        read_str = dt.strftime("%d.%m.%Y %H:%M Uhr")
    except Exception:
        read_str = read_at or "gerade eben"
    gerendert = _vorlage_rendern("portal_read_receipt", empfaenger=recipient_email,
                                 betreff=subject, gelesen_am=read_str)
    if gerendert is None:
        return False
    betreff, html = gerendert
    # Vom eigenen Postfach an sich selbst — unabhängig vom NOTIFICATION_MAILBOX
    return _graph_send(sender_email, betreff, html, sender=sender_email)


def send_portal_ablauf(msg: dict) -> bool:
    """Absender warnen: Die Nachricht wurde nicht abgerufen und läuft bald ab."""
    bis = settings_store.ortszeit(datetime.fromisoformat(msg["expires_at"]))
    gerendert = _vorlage_rendern("portal_ablauf", empfaenger=msg["recipient_email"], betreff=msg["subject"], ablauf=bis)
    if gerendert is None:
        return False
    betreff, html = gerendert
    return _graph_send(msg["sender_email"], betreff, html, sender=msg["sender_email"])


def send_portal_reply(msg: dict, reply_text: str, reply_name: str = "",
                      attachments: list[dict] | None = None, kennung: str = "", weg: list | None = None) -> bool:
    """Forward a portal reply (optional mit Anhängen) to the original sender. `kennung` steht in einem eigenen Kopf,
    damit sich die Mail im Postfach nachlesen lässt; `weg` siehe _graph_send."""
    sender_email    = msg["sender_email"]
    recipient_email = msg["recipient_email"]
    subject         = msg["subject"]
    # Name, Text und Anhangnamen kommen vom anonymen Portal-Nutzer. Name und
    # Anhänge gehen als Platzhalter in die Vorlage (dort maskiert die Sandbox),
    # der Text als fertiges HTML darunter — deshalb hier selbst maskiert.
    #
    # ⚠️ Der Antworttext ist bewusst kein Platzhalter: Löschte ihn jemand beim
    # Umformulieren aus der Vorlage, käme die Antwort still nie an.
    attribution = reply_name or recipient_email
    nachsatz = (
        '<hr style="border:none;border-top:1px solid #eee;margin:16px 0">'
        '<div style="background:#f8fafc;border-left:4px solid #2563eb;'
        'padding:12px 16px;border-radius:4px">'
        f'{_esc(reply_text).replace(chr(10), "<br>")}'
        '</div>'
        # Kein Teil der Vorlage: Der Satz sagt, wie sich das Gateway verhält (portal_bezug).
        '<p style="margin-top:14px;font-size:14px;color:#374151">„Antworten“ geht an '
        f'{_esc(attribution)} und wird verschlüsselt, eine Weiterleitung nicht. Der Betreff wird nie verschlüsselt.</p>'
    )
    gerendert = _vorlage_rendern(
        "portal_reply", nachsatz=nachsatz, von=attribution, adresse=recipient_email,
        betreff=subject,
        anhaenge=", ".join(a["name"] for a in attachments or []))
    if gerendert is None:
        return False
    subject_line, html = gerendert
    # [verschlüsselt]-Tag voranstellen: Er löst im Gateway nichts aus, er ist die Anzeige, an der das
    # Add-in „S/MIME-Optionen“ bei einer Antwort „Verschlüsseln“ vorschaltet. Geschützt ist die Rückantwort
    # auch ohne Add-in: Das Gateway erkennt sie an der Message-ID dieser Mail (portal_bezug).
    if settings_store.get("SMIME_TAG_ENCRYPTED_ENABLED") is not False:
        _tag = settings_store.get("SMIME_TAG_ENCRYPTED") or "verschlüsselt"
        subject_line = f"[{_tag}] {subject_line}"
    return _graph_send(
        sender_email,
        subject_line,
        html,
        reply_to=recipient_email,
        sender=sender_email,
        attachments=attachments,
        koepfe={**({"X-Portal-Antwort": kennung} if kennung else {}),
                "Message-ID": portal_bezug.kennung(recipient_email, sender_email.rsplit("@", 1)[-1])},
        weg=weg,
    )


def send_local_admin_login(ip: str, user_agent: str) -> bool:
    """Notify about local admin login (emergency use indicator)."""
    if not _should_notify("NOTIFY_LOCAL_ADMIN_LOGIN"):
        return False
    to = _get_notify_to()
    if not to:
        return False
    now = settings_store.ortszeit(datetime.now(timezone.utc), sekunden=True)
    body = (
        f'<p>Es wurde eine Anmeldung mit dem lokalen Admin-Konto am EXO Signature Gateway erkannt.</p>'
        f'<table>'
        f'{_row("IP-Adresse", ip)}'
        f'{_row("Browser/Client", user_agent)}'
        f'{_row("Zeitpunkt", now)}'
        f'</table>'
        f'<p style="margin-top:16px;color:#e67e22">Der lokale Admin-Zugang ist nur für Notfälle vorgesehen. '
        f'Wenn diese Anmeldung nicht von Ihnen durchgeführt wurde, prüfen Sie sofort die Zugangsdaten.</p>'
    )
    html = _html_wrap("⚠ Lokale Admin-Anmeldung erkannt", "#e67e22", body)
    return _graph_send(to, f"⚠ Lokale Admin-Anmeldung: EXO Signature Gateway ({ip})", html)


def send_cert_waiting(adresse: str, aussteller: str, grund: str) -> bool:
    """An die Verwaltung: Ein Zertifikat wartet auf eine Freigabe.

    Nur beim ERSTEN Auftreten eines Zertifikats — ein Partner, der täglich
    schreibt, löst sonst täglich eine Mail aus. Abschaltbar über
    `NOTIFY_CERT_WAITING`; der Tagesbericht zeigt es unabhängig davon.

    ⚠️ Diese Nachricht ist keine Warnung vor einem Angriff. Der häufige Fall ist
    ein Partner mit einer firmeneigenen Zertifizierungsstelle — und ohne
    Entscheidung geht an ihn weiterhin über das Portal statt verschlüsselt.
    """
    to = _get_notify_to()
    if not to or not _should_notify("NOTIFY_CERT_WAITING"):
        return False
    body = (
        f'<p>Für <strong>{_esc(adresse)}</strong> ist ein S/MIME-Zertifikat '
        f'eingegangen, dessen Aussteller nicht als vertrauenswürdig bekannt ist.</p>'
        f'<p><strong>Aussteller:</strong> {_esc(aussteller)}<br>'
        f'<strong>Befund:</strong> {_esc(grund)}</p>'
        f'<p>Bis zu einer Entscheidung wird das Zertifikat <strong>nicht</strong> zum '
        f'Verschlüsseln benutzt — Nachrichten an diese Adresse gehen über das '
        f'E-Mail-Portal hinaus, so als läge kein Zertifikat vor.</p>'
        f'<p>Freigeben oder verwerfen lässt sich das unter '
        f'<em>S/MIME → Zertifikate, die auf Freigabe warten</em>.</p>'
        f'<p style="color:#6b7280;font-size:13px">Der häufigste Grund ist eine '
        f'firmeneigene Zertifizierungsstelle beim Partner — kein Anlass zur Sorge, '
        f'aber eine Entscheidung.</p>'
    )
    return _graph_send(to, f"S/MIME-Zertifikat wartet auf Freigabe: {adresse}",
                       _html_wrap("Zertifikat wartet auf Freigabe", "#b45309", body))
