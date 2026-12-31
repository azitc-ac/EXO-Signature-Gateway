"""
Zustellwege über SMTP AUTH (Port 587) und IMAP APPEND.

⚠️ DER MODULNAME TÄUSCHT: Hier liegen DREI verschiedene Wege, und der
meistbenutzte ist nicht der, den der Name nahelegt.

  deliver_outbound_as_sender()  Port 587, authentifiziert ALS DER ABSENDER.
      Der praktisch relevante Weg. Für ausgehende Post, die Exchange in
      Teilnachrichten aufgeteilt hat (siehe reinject.send). Schreibt NICHTS
      um — Envelope-From und Kopf-From sind der echte Absender, SPF/DKIM
      sehen eine gewöhnliche Übermittlung. Braucht SMTP.SendAsApp.

  deliver_inbound()             Port 587 über ein RELAISPOSTFACH.
      ⚠️ Schreibt den Absender UM (_rewrite_from): Kopf-From wird das
      Relaispostfach, der echte Absender überlebt nur in Reply-To. EXO
      verlangt bei SMTP AUTH einen Kopf, der zum angemeldeten Konto passt.
      Erreichbar NUR über den Graph-Pfad, wenn Graph mit ErrorInvalidUser
      ablehnt — im Modus `imap` stellt IMAP APPEND zu, im Modus `smtp` der
      Smarthost. Deckt damit eine Kombination ab, die die Oberfläche gar
      nicht anbietet (Graph-Modus MIT S/MIME).

  deliver_inbound_imap()        IMAP APPEND, kein SMTP.
      Der Weg für eingehende Post im Modus `imap`. Legt die Nachricht
      unverändert ins Zielpostfach — echter Absender, unversehrte Signatur.
      Funktioniert nur für Postfächer im eigenen Tenant.

Warum 587 überhaupt: Graph sendMail verlangt Send-As-Rechte für die
Absenderadresse. Für externe Absender (hotmail o.ä.) sind die nie zu
erteilen. Und /mailFolders/inbox/messages erzeugt einen Entwurf
(MSGFLAG_UNSENT; ein PATCH danach wirkt nicht) — Outlook zeigt dann einen
Senden-Knopf in einer empfangenen Mail. Vermeidbar nur beim JSON-Anlegen mit
PR_MESSAGE_FLAGS, siehe graph_reinject.deliver_to_mailbox.

Auth: OAuth2 XOAUTH2 using the existing app credentials
  (scope: https://outlook.office365.com/.default).
  Requires SMTP.SendAsApp application permission granted in Entra ID.
  This is a one-time admin consent in the Azure portal — no per-user flow.

Required settings:
  SMTP_SUBMIT_USER    EXO mailbox for SMTP AUTH envelope sender
                      (e.g. relay@firma.example or any licensed EXO mailbox)
  SMTP_SUBMIT_HOST    Default: smtp.office365.com
  SMTP_SUBMIT_PORT    Default: 587

Optional fallback (if OAuth token unavailable):
  SMTP_SUBMIT_PASSWORD  Basic auth password for SMTP_SUBMIT_USER
"""

import email as email_mod
import email.header
import email.policy
import email.utils
import imaplib
import logging
import smtplib
import ssl

import msal

import graph_client
import settings_store
import smtp_senden

log = logging.getLogger(__name__)

_SMTP_SCOPE = ["https://outlook.office365.com/.default"]


def _acquire_smtp_token() -> str | None:
    """Wie `_smtp_token_roh`, wirft aber nie: Eine Ausnahme beim Token-Abruf
    hieße sonst „Verarbeitung gescheitert“, und der Rückfall des Handlers
    schickte das UNBEARBEITETE Original. None führt
    dagegen in den geordneten Rückfall des Aufrufers (Graph, mit der
    bearbeiteten Mail)."""
    try:
        return _smtp_token_roh()
    except Exception as exc:                                  # noqa: BLE001
        log.warning("SMTP submit: Token-Abruf fehlgeschlagen: %s", exc)
        return None


def _smtp_token_roh() -> str | None:
    """
    Get OAuth2 token for SMTP XOAUTH2.  If SMTP_SUBMIT_CLIENT_ID /
    SMTP_SUBMIT_CLIENT_SECRET are set, use a dedicated app registration
    (useful when the main Graph app's SMTP.SendAsApp grant hasn't propagated
    to EXO's internal policy store yet).  Falls back to the main app.
    """
    client_id = settings_store.get("SMTP_SUBMIT_CLIENT_ID") or ""
    client_secret = settings_store.get("SMTP_SUBMIT_CLIENT_SECRET") or ""
    tenant = (settings_store.get("TENANT_ID")
              or graph_client._get_effective_credentials()[0] or "")

    if client_id and client_secret and tenant:
        authority = f"https://login.microsoftonline.com/{tenant}"
        app = msal.ConfidentialClientApplication(
            client_id, authority=authority, client_credential=client_secret)
        result = graph_client.token_holen(app, _SMTP_SCOPE)
    else:
        result = graph_client.app_token_ergebnis(_SMTP_SCOPE)
        if not result:
            return None

    if result and "access_token" in result:
        return result["access_token"]
    log.warning("SMTP submit: OAuth token acquisition failed: %s",
                result.get("error_description") if result else "no result")
    return None


def _rewrite_from(content_bytes: bytes, relay_user: str) -> bytes:
    """
    EXO SMTP AUTH requires the MIME From: to match the authenticated user.
    Rewrite From: to relay_user, preserve the original sender's display name
    and address in Reply-To so replies still reach the right person.
    """
    msg = email_mod.message_from_bytes(content_bytes, policy=email.policy.compat32)

    def _dh(v: str) -> str:
        return str(email.header.make_header(email.header.decode_header(v or "")))

    orig_from = _dh(msg.get("From", ""))
    orig_name, orig_addr = email.utils.parseaddr(orig_from)

    # Replace From with relay account, keeping original display name
    display = orig_name or orig_addr
    new_from = email.utils.formataddr((display, relay_user))
    if "From" in msg:
        del msg["From"]
    msg["From"] = new_from

    # Preserve original sender in Reply-To (if not already set)
    if orig_addr and "Reply-To" not in msg:
        msg["Reply-To"] = email.utils.formataddr((orig_name or orig_addr, orig_addr))

    # policy=SMTP: CRLF erzwingen. compat32-Reserialisierung erzeugte sonst
    # bare LF, das der 587-Egress (deliver_inbound → smtp.sendmail) roh
    # weiterreicht → Exchange zerlegt Multipart-Boundaries nicht (leerer Body).
    # mime_policy: dieselbe Policy wie handler._smtp_bytes (998 statt 78
    # Zeichen), damit lange fremde Kopfzeilen nicht RFC-2047-kodiert werden.
    import mime_policy
    return msg.as_bytes(policy=mime_policy.SMTP_REINJECT)


def _acquire_imap_tokens() -> list[str]:
    """Wie `_imap_tokens_roh`, wirft aber nie (Grund: `_acquire_smtp_token`).
    Leer führt in den Graph-Rückfall des Aufrufers."""
    try:
        return _imap_tokens_roh()
    except Exception as exc:                                  # noqa: BLE001
        log.warning("IMAP inject: Token-Abruf fehlgeschlagen: %s", exc)
        return []


def _imap_tokens_roh() -> list[str]:
    """
    Return candidate OAuth tokens for IMAP XOAUTH2, main app first.

    Main app (CLIENT_ID) is preferred: once its IMAP.AccessAsApp grant
    propagates across all EXO mailbox databases it covers every mailbox.
    Alternate app (SMTP_SUBMIT_CLIENT_ID) is tried as fallback — its grant
    may already have propagated to databases the main app's has not reached.
    """
    tokens: list[str] = []
    tenant = (settings_store.get("TENANT_ID")
              or graph_client._get_effective_credentials()[0] or "")

    # 1. Main app
    r = graph_client.app_token_ergebnis(_SMTP_SCOPE)
    if r and "access_token" in r:
        tokens.append(r["access_token"])

    # 2. Alternate app (SMTP_SUBMIT_CLIENT_ID), if configured and different
    alt_id = settings_store.get("SMTP_SUBMIT_CLIENT_ID") or ""
    alt_secret = settings_store.get("SMTP_SUBMIT_CLIENT_SECRET") or ""
    main_id = graph_client._get_effective_credentials()[1] if tenant else ""
    if alt_id and alt_secret and tenant and alt_id != main_id:
        authority = f"https://login.microsoftonline.com/{tenant}"
        alt_app = msal.ConfidentialClientApplication(
            alt_id, authority=authority, client_credential=alt_secret)
        r = graph_client.token_holen(alt_app, _SMTP_SCOPE)
        if r and "access_token" in r:
            tokens.append(r["access_token"])

    return tokens


def deliver_inbound_imap(rcpt_to: str, content_bytes: bytes, mail_from: str = "", zweiter_versuch: bool = False) -> bool:
    """
    Inject inbound message directly into recipient's INBOX via IMAP APPEND.

    - From header preserved as-is (no EXO SendAs validation on IMAP)
    - No MSGFLAG_UNSENT: APPEND to INBOX without \\Draft → no Send button
    - Works from Azure (port 993, not blocked unlike port 25)
    - Tries main app first, falls back to alternate app (SMTP_SUBMIT_CLIENT_ID)

    Requires IMAP.AccessAsApp application permission on at least one app.
    """
    # Skip the attempt entirely for recipients we already know aren't in this
    # tenant — IMAP APPEND only ever works for same-tenant mailboxes (see
    # reinject.py), so trying it for a known-external address just wastes a
    # token acquisition + IMAP round trip and logs a warning for something
    # that's expected behaviour, not a problem. Only applies once the mailbox
    # cache is actually populated — an empty cache means "unknown", so fall
    # back to the old try-it-anyway behaviour rather than risk a false skip.
    import exo_mailboxes
    known = exo_mailboxes.known_addresses()
    if known and rcpt_to.strip().lower() not in known:
        log.info("IMAP inject: skipped for %s — not a known mailbox in this tenant, "
                  "using Graph directly", rcpt_to)
        return False

    # IMAP-Endpunkt von Exchange Online, NICHT der SMTP-Übermittlungsserver.
    # Fest eingetragen, nicht aus SMTP_SUBMIT_HOST abgeleitet: Dessen Vorgabe
    # lautet `smtp.office365.com`, ein Ersatzwert griffe also nie. Microsoft legt
    # beide Namen auf dieselben Frontends (`smtp.office365.com:993` antwortet als
    # IMAP) — zeigte SMTP_SUBMIT_HOST aber auf einen eigenen
    # Übermittlungsserver, verbände der IMAP-Weg dorthin. Der Weg gilt ohnehin
    # nur für Exchange Online.
    host = "outlook.office365.com"
    tokens = _acquire_imap_tokens()
    if not tokens:
        log.error("IMAP inject: no OAuth tokens available")
        return False

    for token in tokens:
        auth_str = f"user={rcpt_to}\x01auth=Bearer {token}\x01\x01"
        try:
            # ssl_context ist Pflicht: Die Vorgabe von imaplib prüft weder
            # Zertifikat noch Namen, und hierüber geht ein Bearer-Token.
            import tls_ausgehend
            imap = imaplib.IMAP4_SSL(host, 993, timeout=30,
                                     ssl_context=tls_ausgehend.kontext(pruefen=True))
            imap.authenticate("XOAUTH2", lambda challenge: auth_str.encode("ascii"))
            # No flags → no \Draft → MSGFLAG_UNSENT not set → no Send button
            typ, data = imap.append("INBOX", None, None, content_bytes)
            imap.logout()
            import zustellnachweis
            _antwort = " ".join(d.decode("utf-8", "replace") if isinstance(d, bytes) else str(d) for d in (data or []))
            zustellnachweis.eintragen([rcpt_to], "ablage_imap", "uebergeben" if typ == "OK" else "abgewiesen",
                                      ziel=f"{host}:993", antwort=f"{typ} {_antwort}")
            if typ == "OK":
                log.info("IMAP inject OK: to=%s via %s:993", rcpt_to, host)
                # Ablage, keine Zustellung: Exchange schickt keine Abwesenheits-
                # antwort. mail_from = Umschlag-Absender; leer → keine Antwort.
                import oof_ablage
                oof_ablage.nach_ablage(mail_from, rcpt_to, content_bytes)
                return True
            log.error("IMAP inject: APPEND returned %s %s for %s", typ, data, rcpt_to)
            return False
        except imaplib.IMAP4.error as exc:
            log.warning("IMAP inject: token failed for %s: %s — trying next", rcpt_to, exc)
        except Exception as exc:
            log.error("IMAP inject unexpected error for %s: %s", rcpt_to, exc)
            return False

    import berechtigungen
    if not zweiter_versuch and berechtigungen.rolle_nachgeholt("IMAP.AccessAsApp"):
        log.info("IMAP inject: IMAP.AccessAsApp ist inzwischen erteilt, zweiter Versuch mit neuem Token")
        return deliver_inbound_imap(rcpt_to, content_bytes, mail_from, zweiter_versuch=True)
    log.warning("IMAP inject: all tokens exhausted for %s — "
                "external recipient or IMAP.AccessAsApp not yet propagated; "
                "Graph fallback will handle delivery", rcpt_to)
    return False


def deliver_inbound(mail_from: str, rcpt_tos: list[str], content_bytes: bytes) -> bool:
    """
    Eingehende Nachricht über SMTP AUTH (XOAUTH2, Port 587) erneut zustellen.

    ⚠️ SCHREIBT DEN ABSENDER UM. `_rewrite_from()` ersetzt den Kopf-From durch
    das Relaispostfach (Anzeigename bleibt, echte Adresse wandert nach
    Reply-To), weil EXO bei SMTP AUTH einen Kopf verlangt, der zum angemeldeten
    Konto passt. Wer den unveränderten Absender braucht — etwa bei einer
    S/MIME-Signatur, die zur Adresse passen muss —, nimmt
    `deliver_inbound_imap()`.

    ⚠️ Kaum je erreichbar: Aufgerufen nur aus `graph_reinject`, wenn Graph mit
    ErrorInvalidUser ablehnt. Im Modus `imap` stellt IMAP APPEND zu, im Modus
    `smtp` der Smarthost.

    mail_from    : ursprüngliche Absenderadresse (nur fürs Protokoll)
    rcpt_tos     : interne Empfänger
    content_bytes: vollständige MIME-Nachricht; ihr From-Kopf trägt noch den
                   echten Absender und wird beim Senden ersetzt
    """
    user = settings_store.get("SMTP_SUBMIT_USER") or ""
    if not user:
        # INFO, nicht DEBUG: Der Aufrufer hat eine Zeile weiter oben bereits
        # „is external — SMTP submit" ins Protokoll geschrieben. Bliebe das
        # Ueberspringen unsichtbar (Betrieb laeuft auf INFO), saehe es aus, als
        # sei dieser Weg gegangen worden.
        log.info("SMTP submit: kein Relaispostfach hinterlegt "
                 "(Einstellungen → Mailfluss → SMTP-Übermittlung) — Weg entfällt")
        return False

    host = settings_store.get("SMTP_SUBMIT_HOST") or "smtp.office365.com"
    port = int(settings_store.get("SMTP_SUBMIT_PORT") or 587)
    tls_ctx = ssl.create_default_context()

    token = _acquire_smtp_token()

    try:
        import aussenadresse
        with smtplib.SMTP(host, port, timeout=30,
                          local_hostname=aussenadresse.ehlo_name()) as smtp:
            smtp.ehlo()
            smtp.starttls(context=tls_ctx)
            smtp.ehlo()

            if token:
                # smtplib.auth() base64-encodes whatever the authobject returns —
                # so return the raw string, NOT a pre-encoded value.
                auth_str = f"user={user}\x01auth=Bearer {token}\x01\x01"
                smtp.auth("XOAUTH2", lambda challenge=None: auth_str, initial_response_ok=True)
                log.debug("SMTP submit: using XOAUTH2 for %s", user)
            else:
                password = settings_store.get("SMTP_SUBMIT_PASSWORD") or ""
                if not password:
                    log.error("SMTP submit: no OAuth token and no password — cannot authenticate")
                    return False
                smtp.login(user, password)
                log.debug("SMTP submit: using basic auth for %s", user)

            smtp_senden.senden(smtp, user, rcpt_tos, _rewrite_from(content_bytes, user), weg="submit_587")

        log.info(
            "SMTP submit OK: from=%s envelope_from=%s to=%s via %s:%s",
            mail_from, user, rcpt_tos, host, port,
        )
        return True

    except smtp_senden.ZustellstatusUnklar:
        raise                   # nie auf einen anderen Weg ausweichen: die Mail kann schon angenommen sein
    except smtplib.SMTPAuthenticationError as exc:
        log.error(
            "SMTP submit auth failed (%s:%s user=%s): %s — "
            "ensure SMTP.SendAsApp is granted in Entra ID",
            host, port, user, exc,
        )
    except smtplib.SMTPException as exc:
        log.error("SMTP submit error (%s:%s): %s", host, port, exc)
    except Exception as exc:
        log.error("SMTP submit unexpected error: %s", exc)
    return False


def deliver_outbound_as_sender(sender: str, rcpt_tos: list[str],
                                content_bytes: bytes, zweiter_versuch: bool = False) -> bool:
    """
    Submit an OUTBOUND message via SMTP AUTH (XOAUTH2, port 587),
    authenticated AS THE SENDER themselves (requires the SMTP.SendAsApp
    application permission — the app token authorises acting as any mailbox).

    Why this exists: this is the ONLY reinject path that decouples the SMTP
    envelope (RCPT TO = rcpt_tos, who actually receives this transaction)
    from the displayed To:/Cc: headers in content_bytes (which may list MORE
    recipients — e.g. an internal colleague whose copy Exchange already
    delivered directly via a bifurcated transaction). Graph sendMail cannot
    do this: its toRecipients/ccRecipients are simultaneously the delivery
    AND display list, with no envelope override (the Graph v1.0 message
    resource schema has no envelope-only field). Standard SMTP
    has always separated the two (same mechanism Bcc relies on) — see RFC 5321
    §3.3, where RCPT TO and the message header fields are independent. Any
    signature/relay product facing this constraint necessarily uses SMTP for
    the same reason.

    Unlike deliver_inbound(), no From-rewrite happens here — envelope MAIL
    FROM and header From: are both the real sender, so SPF/DKIM/DMARC see a
    perfectly ordinary submission.
    """
    host = settings_store.get("SMTP_SUBMIT_HOST") or "smtp.office365.com"
    port = int(settings_store.get("SMTP_SUBMIT_PORT") or 587)
    tls_ctx = ssl.create_default_context()

    token = _acquire_smtp_token()
    if not token:
        log.warning("SMTP outbound-as-sender: no OAuth token — cannot attempt")
        return False

    # Die DKIM-Signatur, die Exchange VOR dem Gateway gesetzt hat, passt nach dem
    # Body-Umbau nicht mehr. Exchange signiert diese Einlieferung am Ausgang neu;
    # bliebe die alte stehen, sähe der Empfänger „dkim=pass; fail“ und eine
    # gebrochene ARC-Kette. Derselbe Schritt wie beim smtp-Reinject.
    import reinject
    content_bytes = reinject._strip_stale_signatures(content_bytes)

    try:
        import aussenadresse
        with smtplib.SMTP(host, port, timeout=30,
                          local_hostname=aussenadresse.ehlo_name()) as smtp:
            smtp.ehlo()
            smtp.starttls(context=tls_ctx)
            smtp.ehlo()
            auth_str = f"user={sender}\x01auth=Bearer {token}\x01\x01"
            smtp.auth("XOAUTH2", lambda challenge=None: auth_str, initial_response_ok=True)
            smtp_senden.senden(smtp, sender, rcpt_tos, content_bytes, weg="submit_587")
        log.info("SMTP outbound-as-sender OK: from=%s to=%s via %s:%s",
                 sender, rcpt_tos, host, port)
        return True
    except smtp_senden.ZustellstatusUnklar:
        raise                   # nie auf Graph ausweichen: die Mail kann schon angenommen sein
    except smtplib.SMTPAuthenticationError as exc:
        import berechtigungen
        if not zweiter_versuch and berechtigungen.rolle_nachgeholt("SMTP.SendAsApp"):
            log.info("SMTP outbound-as-sender: SMTP.SendAsApp ist inzwischen erteilt, zweiter Versuch mit neuem Token")
            return deliver_outbound_as_sender(sender, rcpt_tos, content_bytes, zweiter_versuch=True)
        log.warning(
            "SMTP outbound-as-sender auth failed for %s: %s — "
            "SMTP.SendAsApp granted & propagated? Falling back to Graph.",
            sender, exc,
        )
    except smtplib.SMTPException as exc:
        log.warning("SMTP outbound-as-sender error (%s:%s): %s — falling back to Graph",
                    host, port, exc)
    except Exception as exc:
        log.error("SMTP outbound-as-sender unexpected error: %s", exc)
    return False
