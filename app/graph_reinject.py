"""
Graph API re-injection: alternative to SMTP re-inject for Azure deployments
where outbound port 25 is blocked.

Flow:
  Our proxy (Azure) → POST /users/{sender}/sendMail → EXO sends with DKIM

Advantages over SMTP:
  - No port 25 outbound needed (HTTPS only)
  - Sent Items automatically contains the signed version
  - EXO handles DKIM re-signing and delivery

Loop prevention:
  The gateway sets X-Sig-Applied (loop_detector) so that the transport
  rule skips mail it has already processed.
"""

import base64
import email as email_mod
import email.header
import email.parser
import email.policy
import email.utils
import logging
import contextlib
import re
import threading
import time

import httpx

import graph_client
import loop_detector
import settings_store
import eingang_schutz
import stats

log = logging.getLogger(__name__)

GRAPH = "https://graph.microsoft.com/v1.0"
_MAX_RETRY_AFTER_S = 30  # cap for Retry-After header on 429 responses

# Letzter Fehlschlag von Graph sendMail je Absender, in Worten — für Warteschlange
# und Freigabe (reinject._fail_delivery), damit dort der Grund steht — etwa,
# dass Exchange der App den Zugriff verweigert (403, Postfach nicht in der
# Zugriffsfreigabe) — und nicht nur ein allgemeiner Fehlschlag.
_letzter_fehler: dict[str, str] = {}


def zugriff_verweigert_text(adresse: str) -> str:
    """EIN Wortlaut für „Graph 403, Zugriffsfreigabe“ — Warteschlange, Freigabe
    und Postfachprüfung (health_check._check_graph_postfach). Häufigste Ursache
    zuerst: frisch aktiviertes Postfach, die Freigabe wirkt verzögert (bei neuen
    geteilten Postfächern 1½ h bis über 3½ h). Danach die
    seltenere: Premium-Lizenz verlangt RBAC for Applications."""
    return (f"Exchange verweigert der Gateway-App den Zugriff auf {adresse} (HTTP 403). "
            "Ist das Postfach unter Postfächer → Aktiviert eingeschaltet, wirkt die "
            "Freigabe nach dem Einschalten verzögert (Microsoft nennt keine Dauer, gemessen "
            "1½ bis über 3½ Stunden; die Postfachliste zeigt so lange „Wartet“). Hält es "
            "länger an: Postfächer mit Premium-Lizenz (z. B. Copilot) verlangen RBAC for "
            "Applications — Postfächer → Speichern legt die Zuweisung an.")


def ist_zugriff_verweigert(status: int, text: str) -> bool:
    return status == 403 and any(k in (text or "") for k in ("RAOP", "AccessPolicy", "ErrorAccessDenied"))


def _fehler_merken(absender: str, status: int, text: str) -> None:
    a = (absender or "").strip().lower()
    if ist_zugriff_verweigert(status, text):
        _letzter_fehler[a] = zugriff_verweigert_text(a)
    else:
        _letzter_fehler[a] = f"Graph sendMail für {a}: HTTP {status} {text[:160]}".strip()


def fehlergrund(absender: str) -> str:
    """Letzter gemerkter Graph-Fehler für diesen Absender, sonst ''."""
    return _letzter_fehler.get((absender or "").strip().lower(), "")


def _post_with_429_retry(client: httpx.Client, url: str, **kwargs) -> httpx.Response:
    """POST with one automatic retry on HTTP 429 (Graph API throttling)."""
    resp = client.post(url, **kwargs)
    if resp.status_code == 429:
        retry_after = min(int(resp.headers.get("Retry-After", 10)), _MAX_RETRY_AFTER_S)
        log.warning("Graph API throttled (429) — retrying in %ds (url=%s)", retry_after, url)
        graph_client.mark_throttled(graph_client._last_used_client_id, retry_after)
        time.sleep(retry_after)
        resp = client.post(url, **kwargs)
    return resp

# Exchange splits (bifurcates) outbound mail into separate transactions that
# all share the same Message-ID.  We dedup on (Message-ID + RECIPIENT SET) —
# NOT Message-ID alone.
#
# Why the recipient set matters: bifurcated forks of a mixed internal/external
# send have the SAME Message-ID but DISJOINT envelopes (e.g. one fork to the
# internal recipient, another to the external one), and we now deliver each
# fork scoped to its own recipients. Deduping on Message-ID alone would let the
# first fork register the MID and then SILENTLY DROP every other fork —
# losing delivery to the recipients only that fork covered (e.g. the internal
# fork is sent first, the external fork is then skipped as a "duplicate" and
# never delivered). Keying on (MID, recipients)
# still blocks a genuine duplicate (same MID AND same recipients, e.g. Exchange
# handing us the identical fork twice) while letting disjoint forks through.
#
# ⚠️ RÜCKLAUF: Graph sendMail mit MIME verwirft eigene X-Köpfe, die das Postfach
# noch nicht kennt, auch X-Sig-Applied (markierung_bekannt.py beugt vor). Die Transportregel schickt
# die Mail dann ein zweites Mal ans Gateway — gleiche Message-ID, gleiche
# Empfänger. Hielte die Sperre das für ein Duplikat, meldete sie „OK“ und die
# Mail wäre verloren. Unterscheidungsmerkmal: Der Rücklauf ist eine NEUE Einlieferung
# bei Exchange und trägt eine andere Network-Message-Id als die erste. Ein
# Rücklauf wird deshalb nicht verworfen, sondern mit der Fassung des ERSTEN
# Durchlaufs geparkt (der zweite ist doppelt bearbeitet).
_sendmail_dedup: dict[tuple, tuple] = {}
# Mehrere Arbeiter-Fäden: die Tabelle und die Sperren je Schlüssel nur unter dieser Sperre ändern.
_dedup_sperre = threading.Lock()
_versand_sperren: dict[tuple, list] = {}        # Schlüssel → [RLock, Zähler der Wartenden und Haltenden]
_SENDMAIL_DEDUP_SECS = 120
# Schon einmal nach einem Rücklauf erneut gesendet ({Schlüssel: Zeit}): Beim zweiten Rücklauf wird geparkt, sonst kreiste sie.
_nachgesendet: dict[tuple, float] = {}
_NMID = "X-MS-Exchange-CrossTenant-Network-Message-Id"

NEU, DUPLIKAT, RUECKLAUF = "neu", "duplikat", "ruecklauf"


def _netz_kennung(msg) -> str:
    return (msg.get(_NMID) or "").strip().lower()


def _sendmail_pruefen(message_id: str, recipients: list[str] | None,
                      msg, mail_from: str, content_bytes: bytes) -> tuple[str, tuple | None]:
    """NEU, DUPLIKAT (gleiche Einlieferung erneut) oder RUECKLAUF (eigener
    Versand kam zurück). Bei RUECKLAUF zusätzlich der vorgemerkte erste
    Durchlauf (absender, bytes). Ohne Message-ID immer NEU.

    Vorgemerkt wird erst nach ANGENOMMENEM Versand (`_sendmail_vormerken`).
    Geschähe das schon vor dem Aufruf und scheiterte er, hielte die Sperre den
    Wiederholungsversuch aus der Warteschlange (erster nach 1 min, Fenster
    120 s) für ein Duplikat und meldete ihn als zugestellt."""
    if not message_id:
        return NEU, None
    now = time.monotonic()
    with _dedup_sperre:
        for k in [k for k, v in _sendmail_dedup.items() if now - v[0] > _SENDMAIL_DEDUP_SECS]:
            del _sendmail_dedup[k]
        vorher = _sendmail_dedup.get(_dedup_schluessel(message_id, recipients))
    if vorher is None:
        return NEU, None
    if vorher[1] == _netz_kennung(msg):
        return DUPLIKAT, None
    return RUECKLAUF, (vorher[2], vorher[3])


def _dedup_schluessel(message_id: str, recipients: list[str] | None) -> tuple:
    return (message_id, frozenset((r or "").strip().lower() for r in (recipients or [])))


def _sendmail_vormerken(message_id: str, recipients: list[str] | None,
                        msg, mail_from: str, content_bytes: bytes) -> None:
    if message_id:
        with _dedup_sperre:
            _sendmail_dedup[_dedup_schluessel(message_id, recipients)] = (
                time.monotonic(), _netz_kennung(msg), mail_from, content_bytes)


def versand_vergessen(content_bytes: bytes, rcpt_tos: list[str]) -> None:
    """Vor der Zustellung aus der Warteschlange: Was dort liegt, gilt als nicht zugestellt. Ohne das hielte die Sperre die
    Freigabe kurz nach dem Versand für ein Duplikat und meldete sie als zugestellt, die Mail wäre weg."""
    schluessel = _dedup_schluessel(_message_id_aus(content_bytes), rcpt_tos)
    with _dedup_sperre:
        _sendmail_dedup.pop(schluessel, None)
        _nachgesendet.pop(schluessel, None)


@contextlib.contextmanager
def _versand_sperre(message_id: str, recipients: list[str] | None):
    """Zwei Fäden mit derselben Message-ID UND denselben Empfängern dürfen nicht gleichzeitig senden: Prüfen
    (`_sendmail_pruefen`) und Vormerken (`_sendmail_vormerken`) liegen vor und nach dem Versand, die Tabelle
    allein schützt also nicht. Der zweite Faden wartet, bis der erste fertig ist, und sieht dann DUPLIKAT
    (erster hat gesendet) oder NEU (erster ist gescheitert). Andere Schlüssel laufen unabhängig.
    Wiedereintritt im selben Faden ist erlaubt (RLock)."""
    if not message_id:
        yield
        return
    schluessel = _dedup_schluessel(message_id, recipients)
    with _dedup_sperre:
        eintrag = _versand_sperren.setdefault(schluessel, [threading.RLock(), 0])
        eintrag[1] += 1
    try:
        with eintrag[0]:
            yield
    finally:
        with _dedup_sperre:
            eintrag[1] -= 1
            if eintrag[1] == 0:
                _versand_sperren.pop(schluessel, None)


def _message_id_aus(content_bytes: bytes) -> str:
    kopf = email.parser.BytesHeaderParser(policy=email_mod.policy.compat32).parsebytes(content_bytes[:65536])
    return (kopf.get("Message-ID") or "").strip()


def _ruecklauf_parken(erster: tuple, rcpt_tos: list[str], mid: str) -> None:
    """Rücklauf nicht verwerfen: erste Fassung in die Warteschlange. Grund
    „ruecklauf“ — ohne automatische Wiederholung, sie nähme denselben Weg."""
    import held_mails
    absender, roh = erster
    log.warning("RÜCKLAUF: eigener Graph-Versand kam ohne Gateway-Markierung zurück "
                "(MID %.40s, from=%s, to=%s) — Exchange hat X-Sig-Applied verworfen "
                "(MID schon einmal erneut gesendet oder Postfach nicht vorbereitet). Mail geparkt, NICHT zugestellt.",
                mid, absender, rcpt_tos)
    stats.increment("graph_ruecklauf")
    held_mails.hold(absender, list(rcpt_tos), roh, reason="ruecklauf")


def _nach_ruecklauf(erster: tuple, rcpt_tos: list[str], mid: str) -> bool:
    """Die Markierung ging verloren: im Postfach neu anlegen und die Fassung des ersten Durchlaufs EINMAL erneut senden.
    Gelingt das nicht oder kommt sie wieder zurück, wartet sie in der Warteschlange. Immer True: versorgt ist sie."""
    absender, roh = erster
    schluessel, jetzt = _dedup_schluessel(mid, rcpt_tos), time.monotonic()
    with _dedup_sperre:
        for k in [k for k, t in _nachgesendet.items() if jetzt - t > _SENDMAIL_DEDUP_SECS]:
            del _nachgesendet[k]
        schon = schluessel in _nachgesendet
    if not schon:
        import markierung_bekannt
        von = email.utils.parseaddr(email_mod.message_from_bytes(
            roh, policy=email_mod.policy.compat32).get("From") or "")[1] or absender
        token = graph_client._acquire_token()
        with httpx.Client(timeout=30) as client:
            bereit = bool(token) and markierung_bekannt.sicherstellen(client, token, von, neu=True)
        if bereit:
            with _dedup_sperre:
                _nachgesendet[schluessel] = jetzt
                _sendmail_dedup.pop(schluessel, None)
            log.warning("RÜCKLAUF: Exchange hat die Markierung in %s verworfen — sie ist jetzt angelegt, die Mail geht "
                        "noch einmal hinaus (MID %.40s)", von, mid)
            if _send_via_graph_mime_unter_sperre(absender, rcpt_tos, roh):
                stats.increment("graph_ruecklauf_geheilt")
                return True
    _ruecklauf_parken(erster, rcpt_tos, mid)
    return True


def _addr_list(header_val: str) -> list[dict]:
    """Parse an RFC 5322 address header into Graph API emailAddress list."""
    result = []
    for name, addr in email.utils.getaddresses([header_val or ""]):
        if addr:
            result.append({
                "emailAddress": {"name": name or addr, "address": addr}
            })
    return result


def _split_recipients_to_envelope(to_header: str, cc_header: str,
                                   rcpt_tos: list[str]) -> tuple[list[str], list[str], list[str]]:
    """
    Restrict a message's To/Cc recipients to THIS transaction's actual SMTP
    envelope (rcpt_tos).

    Why: EXO can bifurcate one logical multi-recipient message into several
    separate SMTP transactions to this gateway — same Message-ID, but each
    transaction's envelope covers only a subset of the original recipients
    (e.g. a transport rule condition like SentToScope=NotInOrganization only
    matches some of them; the rest are delivered directly, bypassing the
    gateway). Every such transaction's MIME headers still carry the FULL
    original To/Cc list, even though its envelope covers only a subset.
    Sending to whatever's in the headers would re-deliver to a recipient
    already handled by a *different* bifurcated transaction — the recipient
    would receive the mail twice (once signed via the gateway, once unsigned
    via direct internal routing).

    rcpt_tos is always the authoritative source of truth for who this
    specific transaction must deliver to, regardless of what the headers say.

    Dritter Wert: Empfänger, die nur im Umschlag stehen (Blindkopie, aufgelöste Verteiler). Sie gehören ins
    Bcc-Feld, nie in An oder Cc: Dort sähe sie jeder andere Empfänger.
    """
    to_addrs = [addr for _, addr in email.utils.getaddresses([to_header or ""]) if addr]
    cc_addrs = [addr for _, addr in email.utils.getaddresses([cc_header or ""]) if addr]
    rcpt_set = {r.strip().lower() for r in rcpt_tos}

    to_scoped = [a for a in to_addrs if a.strip().lower() in rcpt_set]
    cc_scoped = [a for a in cc_addrs if a.strip().lower() in rcpt_set]

    covered = {a.strip().lower() for a in to_scoped} | {a.strip().lower() for a in cc_scoped}
    leftover = [r for r in rcpt_tos if r.strip().lower() not in covered]
    return to_scoped, cc_scoped, leftover


def _to_graph_addrs(addrs: list[str]) -> list[dict]:
    return [{"emailAddress": {"name": a, "address": a}} for a in addrs]


def _fold_header_line(hdr_name: str, addrs: list[str], eol: bytes, max_line: int = 200) -> bytes:
    """
    Build a header line for a list of bare <addr> tokens, folding at
    RFC 5322 continuation boundaries (CRLF + single leading space) once
    max_line is exceeded — needed for distribution lists with many
    recipients, where a single unfolded line could exceed the 998-octet
    SMTP line limit.
    """
    lines = []
    current = f"{hdr_name}: "
    for addr in addrs:
        token = addr if current.endswith(": ") else ", " + addr
        if current != f"{hdr_name}: " and len(current) + len(token) > max_line:
            lines.append(current)
            current = " " + addr
        else:
            current += token
    lines.append(current)
    return eol.join(l.encode() for l in lines)


def _strip_display_names(content_bytes: bytes, rcpt_tos: list[str] | None = None) -> bytes:
    """
    Return a copy of the MIME message with display names removed from
    To/Cc/Bcc address headers, leaving only bare <email@domain> addresses.
    Exchange cannot always resolve unrecognised display names (GAL lookup),
    which causes sendMail to return 400 ErrorInvalidRecipients.

    If rcpt_tos is given, ALSO restricts To/Cc/Bcc to addresses actually in
    rcpt_tos (this transaction's SMTP envelope) — see
    _split_recipients_to_envelope() for the full rationale: EXO can
    bifurcate one logical message into several SMTP transactions with the
    same Message-ID but disjoint envelope recipients, while each
    transaction's MIME headers still list the FULL original recipients.
    This function is the only place raw-MIME Graph sendMail (which reads
    recipients purely from these headers, with no separate envelope field)
    can be scoped — leaving rcpt_tos unset preserves the old
    display-name-only behaviour.

    IMPORTANT: rewrites only the affected header lines via raw byte
    manipulation — does NOT reparse/reserialize the full message through
    email.generator (msg.as_bytes()). Re-serialising rewrites line endings
    to bare LF under compat32 policy, which Exchange rejects (550 5.6.11
    SMTPSEND.BareLinefeedsAreIllegal), and can reformat/invalidate an
    S/MIME signature that covers the original byte-exact MIME body.
    """
    for sep in (b"\r\n\r\n", b"\n\n"):
        idx = content_bytes.find(sep)
        if idx != -1:
            header_block = content_bytes[:idx]
            body = content_bytes[idx + len(sep):]
            eol = b"\r\n" if sep == b"\r\n\r\n" else b"\n"
            break
    else:
        return content_bytes  # no header/body boundary found — leave untouched

    msg = email_mod.message_from_bytes(content_bytes, policy=email_mod.policy.compat32)

    header_addrs: dict[str, list[str]] = {}
    had_header: dict[str, bool] = {}
    for hdr in ("To", "Cc", "Bcc"):
        val = msg.get(hdr)
        had_header[hdr] = bool(val)
        header_addrs[hdr] = [addr for _, addr in email.utils.getaddresses([val or ""]) if addr]

    if rcpt_tos is not None:
        rcpt_set = {r.strip().lower() for r in rcpt_tos}
        covered: set[str] = set()
        for hdr in ("To", "Cc", "Bcc"):
            scoped = [a for a in header_addrs[hdr] if a.strip().lower() in rcpt_set]
            covered.update(a.strip().lower() for a in scoped)
            header_addrs[hdr] = scoped
        leftover = [r for r in rcpt_tos if r.strip().lower() not in covered]
        header_addrs["Bcc"] = header_addrs["Bcc"] + leftover   # nie in An/Cc: sonst für alle sichtbar

    replacements: dict[str, bytes | None] = {}
    for hdr in ("To", "Cc", "Bcc"):
        addrs = header_addrs[hdr]
        if addrs:
            replacements[hdr.lower()] = _fold_header_line(hdr, [f"<{a}>" for a in addrs], eol)
        elif had_header[hdr]:
            # Header existed originally but every address was scoped out of
            # this transaction's envelope — drop the line, don't leave it
            # empty or stale.
            replacements[hdr.lower()] = None
    if not replacements:
        return content_bytes

    lines = header_block.split(eol)
    out_lines = []
    skipping = False
    for line in lines:
        if skipping:
            if line[:1] in (b" ", b"\t"):
                continue  # folded continuation of a header we're replacing
            skipping = False
        m = re.match(rb"^([A-Za-z-]+):", line)
        if m and m.group(1).decode().lower() in replacements:
            skipping = True
            continue
        out_lines.append(line)
    for hdr_lower, new_line in replacements.items():
        if new_line is not None:
            out_lines.append(new_line)

    new_header_block = eol.join(out_lines)
    return new_header_block + eol + eol + body


def _extract_parts(msg) -> tuple[str, str, list[dict]]:
    """
    Recursively walk a MIME message.
    Returns (html_body, text_body, attachments).
    attachments are Graph API fileAttachment dicts.
    """
    html_body = ""
    text_body = ""
    attachments: list[dict] = []

    def _walk(part):
        nonlocal html_body, text_body

        if part.is_multipart():
            for sub in part.get_payload():
                _walk(sub)
            return

        ct = part.get_content_type()
        cd = part.get("Content-Disposition", "")
        cid = part.get("Content-ID", "")

        payload = part.get_payload(decode=True)
        if not payload:
            return

        is_attachment = "attachment" in cd.lower()

        if ct == "text/html" and not html_body and not is_attachment:
            charset = part.get_content_charset() or "utf-8"
            html_body = payload.decode(charset, errors="replace")
            return

        if ct == "text/plain" and not text_body and not is_attachment:
            charset = part.get_content_charset() or "utf-8"
            text_body = payload.decode(charset, errors="replace")
            return

        # Drop S/MIME protocol-overhead parts that are invisible in normal clients
        # but appear as confusing attachments (smime.p7b, smime.p7s) in JSON messages.
        # Only filter detached signatures and certificate bundles — NOT signed-data
        # (which may be the only payload if one-step signing wasn't stripped upstream).
        smime_type_param = (part.get_param("smime-type") or "").lower()
        if ct in ("application/pkcs7-signature", "application/x-pkcs7-signature"):
            return
        if smime_type_param == "certs-only":
            return

        # Treat everything else as an attachment (including inline images)
        filename = part.get_filename() or f"file.{part.get_content_subtype()}"
        is_inline = "inline" in cd.lower() or (bool(cid) and not is_attachment)

        att: dict = {
            "@odata.type": "#microsoft.graph.fileAttachment",
            "name": filename,
            "contentType": ct,
            "contentBytes": base64.b64encode(payload).decode(),
            "isInline": is_inline,
        }
        if cid:
            att["contentId"] = cid.strip("<>")
        attachments.append(att)

    _walk(msg)
    return html_body, text_body, attachments


def _deliver_via_recipient_sendmail(
    mail_from: str, rcpt_tos: list[str], content_bytes: bytes, from_addr: str
) -> bool:
    """
    Deliver inbound external mail by calling sendMail via the first internal recipient's
    EXO mailbox.  Messages routed through EXO's delivery pipeline arrive as normal
    received mail — unlike /mailFolders/inbox/messages, which creates drafts
    (MSGFLAG_UNSENT) unless PR_MESSAGE_FLAGS goes with the create (JSON only;
    a later PATCH has no effect, MIME always ends up as a draft).
    saveToSentItems=False avoids a confusing copy in the recipient's Sent Items.
    """
    if not rcpt_tos:
        return False

    token = graph_client._acquire_token()
    if not token:
        return False

    msg = email_mod.message_from_bytes(content_bytes, policy=email_mod.policy.compat32)

    def _dh(v: str) -> str:
        return str(email.header.make_header(email.header.decode_header(v or "")))

    subject = _dh(msg.get("Subject", "(no subject)"))
    from_header = _dh(msg.get("From", from_addr))
    from_name, fa = email.utils.parseaddr(from_header)
    fa = fa or from_addr

    html_body, text_body, attachments = _extract_parts(msg)
    body_content = html_body or text_body or ""
    body_type = "html" if html_body else "text"
    _an, _cc, _bcc = _split_recipients_to_envelope(_dh(msg.get("To", "")), _dh(msg.get("Cc", "")), rcpt_tos)

    message: dict = {
        "subject": subject,
        "from": {"emailAddress": {"name": from_name or fa, "address": fa}},
        "body": {"contentType": body_type, "content": body_content},
        "toRecipients": _to_graph_addrs(_an),
    }
    if _cc:
        message["ccRecipients"] = _to_graph_addrs(_cc)
    if _bcc:
        message["bccRecipients"] = _to_graph_addrs(_bcc)
    if attachments:
        message["attachments"] = attachments

    auth_hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {"message": message, "saveToSentItems": False}

    try:
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                f"{GRAPH}/users/{rcpt_tos[0]}/sendMail",
                json=payload,
                headers=auth_hdr,
            )
        import zustellnachweis
        zustellnachweis.graph(resp, rcpt_tos, "graph_empfaenger")
        if resp.status_code == 202:
            log.info("Recipient sendMail OK: from=%s to=%s", fa, rcpt_tos)
            # Umschlag-Absender ist hier der EMPFÄNGER selbst — Exchanges
            # Abwesenheitsantwort erreicht den echten Absender nicht.
            import oof_ablage
            for r in rcpt_tos:
                oof_ablage.nach_ablage(mail_from, r, content_bytes)
            return True
        log.warning(
            "Recipient sendMail failed: HTTP %s — %s",
            resp.status_code, resp.text[:300],
        )
    except Exception as exc:
        log.warning("Recipient sendMail error: %s", exc)
    return False


def deliver_to_mailbox_mime(mail_from: str, rcpt_tos: list[str], content_bytes: bytes) -> bool:
    """
    Write a MIME message into each recipient's inbox via Graph API.
    Unlike deliver_to_mailbox (JSON), this preserves the full MIME structure.

    ⚠️ Das Ergebnis ist IMMER ein Entwurf (MSGFLAG_UNSENT, Senden-Knopf in
    Outlook). Ein nachträglicher PATCH {"isDraft": false, 0x0E07} liefert 200
    und ändert nichts (Graph v1.0 »Update message«: isDraft nicht änderbar,
    die Flags nur, solange die Nachricht ein Entwurf ist). Beim MIME-Anlegen
    lassen sich keine Extended Properties mitgeben — anders als bei JSON, siehe
    deliver_to_mailbox.

    ⚠️ Content-Type text/plain UND base64 — beides zusammen.

    Rohe, nicht kodierte MIME-Bytes beantwortet Exchange mit HTTP 400
    ErrorMimeContentInvalidBase64String. Die Nachricht fiele dann auf
    deliver_to_mailbox() zurück — den JSON-Nachbau, der in Outlook Classic
    weiss dargestellt wird und den dieser Weg gerade vermeiden soll.

    Die Primärquelle ist eindeutig (Graph v1.0, »Create message«): "provide the
    MIME content with the applicable Internet message headers … all encoded in
    base64 format in the request body" — und sie nennt genau diesen Fehlertext
    als Folge eines nicht base64-kodierten Rumpfs.

    Eine Asymmetrie zu sendMail gibt es nicht: Der schickt ebenfalls
    Content-Type text/plain und ebenfalls base64 (siehe send_via_graph_mime).
    Der einzige Unterschied besteht zwischen MIME und JSON, nicht zwischen den
    beiden Endpunkten.

    Requires Mail.ReadWrite.All.
    """
    token = graph_client._acquire_token()
    if not token:
        return False

    msg = email_mod.message_from_bytes(content_bytes, policy=email_mod.policy.compat32)
    from_header = msg.get("From", mail_from)
    _, from_addr = email.utils.parseaddr(from_header)
    from_addr = from_addr or mail_from

    # Graph MIME inject requires CRLF line endings — normalize bare LF
    content_bytes = content_bytes.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    # …und danach base64, siehe Docstring. Reihenfolge zählt: Die Zeilenenden
    # müssen VOR dem Kodieren stimmen, sonst steckt das bare LF im Rumpf.
    rumpf = base64.b64encode(content_bytes)

    auth_hdr = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "text/plain",
    }
    ok = True
    with httpx.Client(timeout=30) as client:
        for recipient in rcpt_tos:
            resp = client.post(
                f"{GRAPH}/users/{recipient}/mailFolders/inbox/messages",
                content=rumpf,
                headers=auth_hdr,
            )
            import zustellnachweis
            zustellnachweis.graph(resp, [recipient], "ablage_graph")
            if resp.status_code in (200, 201):
                # Eine per MIME angelegte Nachricht ist IMMER ein Entwurf
                # (MSGFLAG_UNSENT). Nachträglich lässt sich das nicht ändern —
                # siehe Docstring; deshalb steht es im Protokoll.
                log.info("Graph MIME mailbox inject OK (als Entwurf): from=%s to=%s",
                         from_addr, recipient)
                import oof_ablage
                oof_ablage.nach_ablage(mail_from, recipient, content_bytes)
            else:
                log.warning(
                    "Graph MIME mailbox inject failed for %s: HTTP %s — %s",
                    recipient, resp.status_code, resp.text[:300],
                )
                ok = False
    return ok


_MID_FORM = re.compile(r"^<[^<>\s@]+@[^<>\s]+>$")


def _graph_zeit(dt) -> str:
    """ISO 8601 in UTC mit Z — Format für SystemTime-Properties."""
    from datetime import timezone
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _herkunft_felder(msg) -> tuple[str | None, list[dict]]:
    """Message-ID, Zeiten und Thread-Bezug der Originalmail für die JSON-Anlage.

    Ohne sie vergibt Exchange eine neue Message-ID, das Datum wird die
    Einlieferzeit, und eine Antwort landet in einer eigenen Unterhaltung
    Mit internetMessageId und 0x0E06/0x0039/0x1042/0x1039 BEIM ANLEGEN bleiben
    MID, Datum und Unterhaltung erhalten. Leere Werte gehen nicht mit.
    """
    from datetime import datetime, timezone
    jetzt = datetime.now(timezone.utc)
    mid = " ".join((msg.get("Message-ID") or "").split())
    mid = mid if _MID_FORM.match(mid) else None
    try:
        gesendet = email.utils.parsedate_to_datetime(msg.get("Date") or "")
    except (TypeError, ValueError, IndexError):
        gesendet = None
    props = [
        {"id": "SystemTime 0x0E06", "value": _graph_zeit(jetzt)},
        {"id": "SystemTime 0x0039", "value": _graph_zeit(gesendet or jetzt)},
    ]
    for pid, kopf in (("String 0x1042", "In-Reply-To"), ("String 0x1039", "References")):
        wert = " ".join((msg.get(kopf) or "").split())
        if wert:
            props.append({"id": pid, "value": wert})
    return mid, props


def deliver_to_mailbox(mail_from: str, rcpt_tos: list[str], content_bytes: bytes) -> bool:
    """
    Write a message into each recipient's inbox via Graph API (JSON fallback).
    Used when the MIME path fails.  Reconstructs body+attachments from MIME.

    Kein Entwurf nur, weil PR_MESSAGE_FLAGS (0x0E07) BEIM ANLEGEN mitgeht:
    ohne → Entwurf (Flags 1033), mit "0" → empfangen, ungelesen (1024), mit
    "1" → empfangen, gelesen (1025). Ein nachträglicher PATCH wirkt nicht.
    Geprüft von tests/test_graph_inbox_entwurf.py.
    Requires Mail.ReadWrite.All.
    """
    token = graph_client._acquire_token()
    if not token:
        return False

    msg = email_mod.message_from_bytes(content_bytes, policy=email_mod.policy.compat32)

    def _dh(val: str) -> str:
        return str(email.header.make_header(email.header.decode_header(val or "")))

    subject = _dh(msg.get("Subject", "(no subject)"))
    from_header = _dh(msg.get("From", mail_from))
    from_name, from_addr = email.utils.parseaddr(from_header)
    html_body, text_body, attachments = _extract_parts(msg)
    body_content = html_body or text_body or ""
    body_type = "html" if html_body else "text"
    log.info("Graph JSON mailbox inject: html=%d chars text=%d chars attachments=%d",
             len(html_body), len(text_body), len(attachments))

    message: dict = {
        "subject": subject,
        "from": {"emailAddress": {"name": from_name or from_addr,
                                   "address": from_addr or mail_from}},
        "body": {"contentType": body_type, "content": body_content},
        # Nur Anzeige, zugestellt wird je Postfach: die Empfänger aus dem Kopf. Wer nur im Umschlag steht
        # (Blindkopie), bleibt für die anderen unsichtbar.
        "toRecipients": _addr_list(_dh(msg.get("To", ""))),
        "ccRecipients": _addr_list(_dh(msg.get("Cc", ""))),
        "isRead": False,
        # PR_MESSAGE_FLAGS BEIM ANLEGEN, sonst wird es ein Entwurf (MSGFLAG_UNSENT,
        # Senden-Knopf in Outlook). 0 = empfangen + ungelesen; 1 hiesse gelesen.
        # Ein PATCH danach wirkt NICHT — siehe Docstring.
        "singleValueExtendedProperties": [{"id": "Integer 0x0E07", "value": "0"}],
    }
    # Herkunft der Originalmail ebenfalls BEIM ANLEGEN — ein PATCH danach
    # wirkt auf eine empfangene Nachricht nicht (siehe oben).
    _mid, _props = _herkunft_felder(msg)
    if _mid:
        message["internetMessageId"] = _mid
    message["singleValueExtendedProperties"].extend(_props)
    if attachments:
        message["attachments"] = attachments

    auth_hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    ok = True
    with httpx.Client(timeout=30) as client:
        for recipient in rcpt_tos:
            resp = client.post(
                f"{GRAPH}/users/{recipient}/mailFolders/inbox/messages",
                json=message,
                headers=auth_hdr,
            )
            import zustellnachweis
            zustellnachweis.graph(resp, [recipient], "ablage_graph")
            if resp.status_code in (200, 201):
                log.info("Graph JSON mailbox inject OK: from=%s to=%s", from_addr, recipient)
                import oof_ablage
                oof_ablage.nach_ablage(mail_from, recipient, content_bytes)
            else:
                log.error("Graph JSON mailbox inject failed for %s: HTTP %s — %s",
                          recipient, resp.status_code, resp.text[:300])
                ok = False
    return ok


def send_via_graph(mail_from: str, rcpt_tos: list[str], content_bytes: bytes) -> bool:
    """Re-inject a signed mail via Graph API sendMail (je Message-ID und Empfängerliste nur ein Faden zugleich)."""
    with _versand_sperre(_message_id_aus(content_bytes), rcpt_tos):
        return _send_via_graph_unter_sperre(mail_from, rcpt_tos, content_bytes)


def _send_via_graph_unter_sperre(mail_from: str, rcpt_tos: list[str], content_bytes: bytes) -> bool:
    """
    Re-inject a signed mail via Graph API sendMail.
    Synchronous (uses httpx.Client) to match reinject.send() interface.
    Returns True on success, False on failure.
    """
    token = graph_client._acquire_token()
    if not token:
        log.error("No Graph token available — cannot use Graph re-inject")
        return False

    msg = email_mod.message_from_bytes(content_bytes, policy=email_mod.policy.compat32)

    # Dedup: skip only if this exact (Message-ID, recipient-set) was already
    # sent — disjoint bifurcated forks must NOT dedup each other (see helper).
    mid = (msg.get("Message-ID") or "").strip()
    _art, _erster = _sendmail_pruefen(mid, rcpt_tos, msg, mail_from, content_bytes)
    if _art == DUPLIKAT:
        log.info("Skipping duplicate sendMail (MID %.60s, same recipients already sent)", mid)
        stats.increment("duplikat_unterdrueckt")
        eingang_schutz.protokollieren(mail_from, rcpt_tos, content_bytes)
        return True
    if _art == RUECKLAUF:
        return _nach_ruecklauf(_erster, rcpt_tos, mid)

    # ── Extract headers ───────────────────────────────────────────────────────
    def _decode_header(value: str) -> str:
        return str(email.header.make_header(email.header.decode_header(value)))

    subject = _decode_header(msg.get("Subject", "(no subject)"))
    from_header = _decode_header(msg.get("From", mail_from))
    to_header = _decode_header(msg.get("To", ""))
    cc_header = _decode_header(msg.get("Cc", ""))
    reply_to_header = _decode_header(msg.get("Reply-To", ""))
    importance = msg.get("Importance", "")

    from_name, from_addr = email.utils.parseaddr(from_header)
    from_addr = from_addr or mail_from

    # ── Extract body + attachments ────────────────────────────────────────────
    html_body, text_body, attachments = _extract_parts(msg)
    body_content = html_body or (text_body or "")
    body_type = "html" if html_body else "text"

    # ── Build internet message headers ────────────────────────────────────────
    # Graph API only accepts headers starting with "x-" or "X-" in this list.
    # Standard headers like In-Reply-To / References are not supported here
    # and cause HTTP 400 InvalidInternetMessageHeader — simply omit them.
    #
    # Der Name kommt aus LOOP_HEADER (nicht hartkodiert): Graph ist im
    # Graph++/Azure-Modus der HAUPT-Rückweg, und ein fester Name hier ließe
    # ihn gegenüber der EXO-Regel und dem SMTP-Weg auseinanderlaufen.
    internet_headers = [{"name": loop_detector.header_name(), "value": loop_detector.marker_wert()}]

    # Scope recipients to this transaction's actual SMTP envelope — see
    # _split_recipients_to_envelope() docstring for why this matters.
    to_scoped, cc_scoped, bcc_scoped = _split_recipients_to_envelope(to_header, cc_header, rcpt_tos)

    # ── Build Graph API message payload ───────────────────────────────────────
    message: dict = {
        "subject": subject,
        "from": {
            "emailAddress": {"name": from_name or from_addr, "address": from_addr}
        },
        "body": {"contentType": body_type, "content": body_content},
        "toRecipients": _to_graph_addrs(to_scoped),
        "internetMessageHeaders": internet_headers,
    }

    if cc_scoped:
        message["ccRecipients"] = _to_graph_addrs(cc_scoped)
    if bcc_scoped:
        message["bccRecipients"] = _to_graph_addrs(bcc_scoped)
    if reply_to_header:
        message["replyTo"] = _addr_list(reply_to_header)
    if attachments:
        message["attachments"] = attachments
    if importance.lower() in ("high", "low"):
        message["importance"] = importance.lower()

    # Weitergereichte Post: Das Original liegt schon in „Gesendete Elemente“, eine Kopie wäre die zweite.
    # Sie ließe sich hinterher nicht finden, der JSON-Versand vergibt eine neue Message-ID.
    import gesendete_kopie
    save_to_sent = not (gesendete_kopie.aktiv() or settings_store.get("SENT_ITEMS_UPDATE"))
    payload = {"message": message, "saveToSentItems": save_to_sent}
    url = f"{GRAPH}/users/{from_addr}/sendMail"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    try:
        with httpx.Client(timeout=30) as client:
            resp = _post_with_429_retry(client, url, json=payload, headers=headers)

        import zustellnachweis
        zustellnachweis.graph(resp, rcpt_tos, "graph")
        if resp.status_code == 202:
            _sendmail_vormerken(mid, rcpt_tos, msg, mail_from, content_bytes)
            log.info("Graph re-inject OK: from=%s to=%s", from_addr, rcpt_tos)
            return True

        # External sender: sendMail as them fails — write directly to inbox.
        error_code = ""
        try:
            error_code = resp.json().get("error", {}).get("code", "")
        except Exception:
            pass
        if error_code == "ErrorInvalidUser":
            # Nicht „SMTP submit" versprechen: Das ist nur der ERSTE von vier
            # Wegen, und er entfaellt ohne Relaispostfach. Das Protokoll soll
            # nicht so aussehen, als sei ueber 587 zugestellt worden.
            log.info("Sender %s is external — Zustellwege der Reihe nach: "
                     "587, sendMail des Empfaengers, MIME-Inject, JSON-Inject",
                     from_addr)
            import smtp_submit
            if smtp_submit.deliver_inbound(mail_from, rcpt_tos, content_bytes):
                return True
            if _deliver_via_recipient_sendmail(mail_from, rcpt_tos, content_bytes, from_addr):
                return True
            log.warning("All non-draft paths failed — MIME inbox inject fallback (may show as draft)")
            if deliver_to_mailbox_mime(mail_from, rcpt_tos, content_bytes):
                return True
            log.warning("MIME inject failed — JSON inbox inject fallback")
            return deliver_to_mailbox(mail_from, rcpt_tos, content_bytes)

        log.error(
            "Graph sendMail failed: HTTP %s — %s",
            resp.status_code,
            resp.text[:400],
        )
        return False

    except Exception as exc:
        log.error("Graph re-inject error: %s", exc)
        return False


def send_via_graph_mime(mail_from: str, rcpt_tos: list[str], content_bytes: bytes) -> bool:
    """Re-inject via Graph API als MIME (je Message-ID und Empfängerliste nur ein Faden zugleich)."""
    with _versand_sperre(_message_id_aus(content_bytes), rcpt_tos):
        return _send_via_graph_mime_unter_sperre(mail_from, rcpt_tos, content_bytes)


def _send_via_graph_mime_unter_sperre(mail_from: str, rcpt_tos: list[str], content_bytes: bytes) -> bool:
    """
    Send a raw MIME message via Graph API sendMail.
    Unlike send_via_graph(), EXO passes the message through unchanged,
    preserving S/MIME signatures and full MIME fidelity.
    Falls back to deliver_to_mailbox_mime() when the sender is external, and
    erst danach auf deliver_to_mailbox() (JSON).

    ⚠️ /mailFolders/inbox/messages nimmt MIME an, nur base64-kodiert (siehe
    deliver_to_mailbox_mime).
    """
    token = graph_client._acquire_token()
    if not token:
        log.error("No Graph token available — cannot use Graph MIME re-inject")
        return False

    msg = email_mod.message_from_bytes(content_bytes, policy=email_mod.policy.compat32)
    from_header = msg.get("From", mail_from)
    _, from_addr = email.utils.parseaddr(from_header)
    from_addr = from_addr or mail_from

    # Dedup on (Message-ID, recipient-set): only a genuine duplicate (same MID
    # AND same recipients) is skipped. Disjoint bifurcated forks share the MID
    # but not the recipients, so they must each go through (see helper).
    mid = (msg.get("Message-ID") or "").strip()
    _art, _erster = _sendmail_pruefen(mid, rcpt_tos, msg, mail_from, content_bytes)
    if _art == DUPLIKAT:
        log.info(
            "Skipping duplicate sendMail (MID %.60s, same recipients already sent)",
            mid,
        )
        stats.increment("duplikat_unterdrueckt")
        eingang_schutz.protokollieren(mail_from, rcpt_tos, content_bytes)
        return True
    if _art == RUECKLAUF:
        return _nach_ruecklauf(_erster, rcpt_tos, mid)

    url = f"{GRAPH}/users/{from_addr}/sendMail"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "text/plain",
    }

    try:
        import base64
        # Strip display names from To/Cc/Bcc before sending — Exchange validates
        # display names against the GAL and rejects external contacts with
        # unrecognised names (ErrorInvalidRecipients).  Bare addresses always work.
        # Also scope recipients to rcpt_tos (this transaction's SMTP envelope) —
        # see _split_recipients_to_envelope() docstring for why this matters.
        payload_bytes = _strip_display_names(content_bytes, rcpt_tos=rcpt_tos)
        # DKIM/ARC von VOR dem Gateway entfernen, wie auf den anderen Wegen zurück durch Exchange: Exchange signiert am
        # Ausgang neu, behält die mitgegebenen Köpfe aber bei einem Teil der Mails. Nur hier, nicht in `content_bytes`:
        # Die Ablage im Posteingang (unten) soll die Köpfe eines fremden Absenders behalten.
        import reinject
        payload_bytes = reinject._strip_stale_signatures(payload_bytes)
        encoded = base64.b64encode(payload_bytes)
        import markierung_bekannt
        with httpx.Client(timeout=30) as client:
            markierung_bekannt.sicherstellen(client, token, from_addr)
            resp = _post_with_429_retry(client, url, content=encoded, headers=headers)

        import zustellnachweis
        zustellnachweis.graph(resp, rcpt_tos, "graph")
        if resp.status_code == 202:
            _sendmail_vormerken(mid, rcpt_tos, msg, mail_from, content_bytes)
            import gesendete_kopie
            gesendete_kopie.vermerken(from_addr, mid, msg)
            _letzter_fehler.pop((from_addr or "").strip().lower(), None)
            log.info("Graph MIME re-inject OK: from=%s to=%s", from_addr, rcpt_tos)
            return True

        # External sender: sendMail as them fails — inject directly into inbox.
        # Prefer MIME format (raw bytes, NOT base64 — unlike sendMail) so that
        # Outlook Classic renders the message as a real email.  Fall back to
        # JSON reconstruction if the MIME path fails.
        error_code = ""
        try:
            error_code = resp.json().get("error", {}).get("code", "")
        except Exception:
            pass
        if error_code == "ErrorInvalidUser" or resp.status_code == 404:
            # Nicht „SMTP submit" versprechen: Das ist nur der ERSTE von vier
            # Wegen, und er entfaellt ohne Relaispostfach. Das Protokoll soll
            # nicht so aussehen, als sei ueber 587 zugestellt worden.
            log.info("Sender %s is external — Zustellwege der Reihe nach: "
                     "587, sendMail des Empfaengers, MIME-Inject, JSON-Inject",
                     from_addr)
            import smtp_submit
            if smtp_submit.deliver_inbound(mail_from, rcpt_tos, content_bytes):
                return True
            if _deliver_via_recipient_sendmail(mail_from, rcpt_tos, content_bytes, from_addr):
                return True
            log.warning("All non-draft paths failed — MIME inbox inject fallback (may show as draft)")
            if deliver_to_mailbox_mime(mail_from, rcpt_tos, content_bytes):
                return True
            log.warning("MIME inject failed — JSON inbox inject fallback")
            return deliver_to_mailbox(mail_from, rcpt_tos, content_bytes)

        log.error("Graph sendMail (MIME) failed: HTTP %s — %s",
                  resp.status_code, resp.text[:400])
        _fehler_merken(from_addr, resp.status_code, resp.text or "")
        if (from_addr or "").strip().lower() != (mail_from or "").strip().lower():
            _fehler_merken(mail_from, resp.status_code, resp.text or "")
        return False

    except Exception as exc:
        log.error("Graph MIME re-inject error: %s", exc)
        return False
