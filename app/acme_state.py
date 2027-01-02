"""
ACME state management: account key, account URL, and per-user orders.

Persistent storage (per user):
  /app/data/acme/account_key_{tag}.pem         — EC P-256 account key (PEM, unencrypted)
  /app/data/acme/account_url_{tag}.txt         — registered account URL (production)
  /app/data/acme/account_url_staging_{tag}.txt — registered account URL (staging)
  /app/data/acme/orders.json                   — active order state per user email

  {tag} = email with '@' replaced by '_' (e.g. erika.mustermann_firma.example)

Legacy global files (account_key.pem etc.) are migrated on first access per user.
"""
import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from cryptography.x509.oid import NameOID

import settings_store
import acme_antwort
from acme_client import AcmeClient, AcmeFehler, b64url, compute_key_authorization, voruebergehend
import secure_io
import config

log = logging.getLogger(__name__)

ACME_DIR = Path(config.DATA_DIR) / "acme"
_ORDERS_FILE = ACME_DIR / "orders.json"

# Legacy global files — kept for one-time migration only
_LEGACY_KEY_FILE     = ACME_DIR / "account_key.pem"
_LEGACY_URL_FILE     = ACME_DIR / "account_url.txt"
_LEGACY_URL_STAGING  = ACME_DIR / "account_url_staging.txt"

CASTLE_DIRECTORY = "https://acme.castle.cloud/acme/directory"
CASTLE_STAGING    = "https://acme-staging.castle.cloud/acme/directory"

_lock = RLock()
_orders: dict[str, dict] = {}   # {email: order_state}
_orders_loaded = False
_running_tasks: dict[str, "asyncio.Task"] = {}   # {email: running background task}


# ── Per-user file paths ───────────────────────────────────────────────────────

def _email_tag(email: str) -> str:
    """Convert email to a safe filename component: replace '@' with '_'."""
    import pfade
    return pfade.einzelname(email.replace("@", "_"))


def _account_key_file(email: str) -> Path:
    return ACME_DIR / f"account_key_{_email_tag(email)}.pem"


def _account_url_file(email: str, staging: bool = False) -> Path:
    prefix = "account_url_staging" if staging else "account_url"
    return ACME_DIR / f"{prefix}_{_email_tag(email)}.txt"


# ── Account key ───────────────────────────────────────────────────────────────

def get_or_create_account_key(email: str) -> ec.EllipticCurvePrivateKey:
    """Load or generate the per-user ACME account EC P-256 key."""
    ACME_DIR.mkdir(parents=True, exist_ok=True)
    key_file = _account_key_file(email)
    if not key_file.exists():
        _migrate_legacy_key(email)
    if key_file.exists():
        return serialization.load_pem_private_key(key_file.read_bytes(), password=None)
    key = ec.generate_private_key(ec.SECP256R1())
    secure_io.write_secret_bytes(key_file, key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    log.info("ACME: generated new account key → %s", key_file.name)
    return key


def get_account_url(email: str, staging: bool = False) -> str:
    f = _account_url_file(email, staging)
    if not f.exists():
        _migrate_legacy_key(email)
    return f.read_text().strip() if f.exists() else ""


def save_account_url(url: str, email: str, staging: bool = False) -> None:
    ACME_DIR.mkdir(parents=True, exist_ok=True)
    _account_url_file(email, staging).write_text(url)


def reset_account(email: str) -> list[str]:
    """Delete per-user account key and URL files (+ legacy global files).

    Returns list of deleted filenames. After this call a fresh key and account
    registration will be created on the next order attempt.
    """
    deleted = []
    targets = [
        _account_key_file(email),
        _account_url_file(email, staging=False),
        _account_url_file(email, staging=True),
        # Also remove legacy global files so they don't get re-migrated
        _LEGACY_KEY_FILE,
        _LEGACY_URL_FILE,
        _LEGACY_URL_STAGING,
    ]
    for f in targets:
        if f.exists():
            f.unlink()
            deleted.append(f.name)
    log.info("ACME: account reset for %s — deleted: %s", email, deleted or "nothing")
    return deleted


def account_key_exists(email: str) -> bool:
    return _account_key_file(email).exists()


def _migrate_legacy_key(email: str) -> None:
    """Copy legacy global account key + URLs to per-user files (once, if they exist)."""
    import shutil
    ACME_DIR.mkdir(parents=True, exist_ok=True)
    pairs = [
        (_LEGACY_KEY_FILE,    _account_key_file(email)),
        (_LEGACY_URL_FILE,    _account_url_file(email, staging=False)),
        (_LEGACY_URL_STAGING, _account_url_file(email, staging=True)),
    ]
    for src, dst in pairs:
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
            log.info("ACME: migrated %s → %s", src.name, dst.name)


# ── Order state persistence ───────────────────────────────────────────────────

def _load_orders() -> None:
    global _orders, _orders_loaded
    if _orders_loaded:
        return
    _orders_loaded = True
    if not _ORDERS_FILE.exists():
        return
    try:
        _orders = json.loads(_ORDERS_FILE.read_text())
    except Exception as exc:
        log.warning("acme_state: could not load orders: %s", exc)


def _save_orders() -> None:
    ACME_DIR.mkdir(parents=True, exist_ok=True)
    secure_io.write_secret_json(_ORDERS_FILE, _orders)


def save_order(email: str, state: dict) -> None:
    with _lock:
        _load_orders()
        _orders[email] = state
        _save_orders()


def get_order(email: str) -> dict | None:
    with _lock:
        _load_orders()
        return _orders.get(email)


def clear_order(email: str) -> None:
    task = _running_tasks.pop(email, None)
    if task and not task.done():
        task.cancel()
        log.info("ACME: cancelled running task for %s", email)
    with _lock:
        _load_orders()
        _orders.pop(email, None)
        _save_orders()


def _register_task(email: str, task: "asyncio.Task") -> None:
    """Register a background task for *email*; cancel any previous one."""
    old = _running_tasks.pop(email, None)
    if old and not old.done():
        old.cancel()
        log.info("ACME: cancelled previous task for %s (replaced)", email)
    _running_tasks[email] = task
    task.add_done_callback(lambda _t: _running_tasks.pop(email, None))


def _http_status(exc: Exception) -> int:
    """HTTP-Status hinter einem Fehler des ACME-Clients, 0 ohne Antwort."""
    status = int(getattr(exc, "status", 0) or getattr(getattr(exc, "response", None), "status_code", 0) or 0)
    if status:
        return status
    # acme_client (gemeinsam mit dem Relay) nennt den HTTP-Status nur bei der Bestellung als Feld, sonst im Text.
    m = re.match(r"ACME [\w-]+(?: \w+)* failed: (\d{3})\b", str(exc))
    return int(m.group(1)) if m else 0


def _lohnt_neuen_versuch(exc: Exception) -> bool:
    """Wie `voruebergehend`, auch für Fehler, die den Status nur im Text nennen."""
    status = _http_status(exc)
    return status >= 500 if status else voruebergehend(exc)


def fehlergrund(exc: Exception) -> str:
    """Der Grund für Oberfläche und Mail an die Administration: ein deutscher Satz ohne Rohtext. Die Antwort der
    Zertifizierungsstelle steht daneben im Vorgang (`error_detail`) und im Protokoll."""
    status = _http_status(exc)
    if status >= 500:
        return f"CASTLE meldet einen Serverfehler (HTTP {status})."
    if status:
        return f"CASTLE hat die Bestellung abgelehnt (HTTP {status})."
    if isinstance(exc, TimeoutError):
        return "CASTLE hat die Bestellung nicht rechtzeitig abgeschlossen."
    if isinstance(exc, httpx.TransportError):
        return "CASTLE war nicht erreichbar."
    return "Die Bestellung brach mit einem unerwarteten Fehler ab. Einzelheiten stehen im Protokoll."


async def _gescheitert(email: str, order: dict, grund: str, detail: str = "") -> None:
    """Endgültiges Ende eines Ablaufs: Zustand festhalten und die Administration informieren.

    EIN Weg für jeden Ausgang: Bei einer Erneuerung ist das alte Zertifikat schon widerrufen, das
    Postfach signiert ab dann nicht mehr. Dieselbe Lage meldet die Aufgabe „Gescheiterte
    Zertifikatserneuerung nachholen“ (abnahme._erneuerung_gescheitert).

    `grund` steht in der Mail und der Oberfläche: ein deutscher Satz. Rohtext (Antwort der
    Zertifizierungsstelle oder eines Mailservers) gehört in `detail`, die Oberfläche klappt ihn auf Wunsch auf."""
    save_order(email, {**order, "status": "error", "error": grund, "error_detail": detail[:2000]})
    if settings_store.get("NOTIFY_CERT_RENEWAL") is False:
        return
    try:
        import notification
        await asyncio.to_thread(notification.send_erneuerung_gescheitert, email, grund, ohne_zertifikat(email))
    except Exception as exc:                                       # noqa: BLE001
        log.error("[acme:%s] Meldung über die gescheiterte Ausstellung für %s nicht versendet: %s",
                  order.get("flow_id", "?"), email, exc)


def ohne_zertifikat(email: str) -> bool:
    """Hat das Postfach gerade KEIN Zertifikat, mit dem es signieren kann?"""
    import smime_store
    return not (smime_store.get_signing_cert_path(email, nur_unwiderrufen=True, nur_gueltig=True)
                or smime_store.get_signing_paths(email, allow_backup=True, nur_unwiderrufen=True, nur_gueltig=True))


def offene_fehler() -> dict[str, str]:
    """Postfächer, deren letzter Ablauf gescheitert ist → Grund. Nur lokal."""
    with _lock:
        _load_orders()
        return {e: str(o.get("error") or "") for e, o in _orders.items() if o.get("status") == "error"}


def laeuft(email: str) -> bool:
    """Ist für das Postfach ein Ablauf unterwegs (auch: neuer Versuch der Bestellung)?"""
    order = get_order(email)
    return bool(order) and order.get("status") not in ("error", None)


def get_pending_order_for_challenge(email: str) -> dict | None:
    """Return the active order for *email* if it's waiting for a challenge, else None."""
    with _lock:
        _load_orders()
        order = _orders.get(email)
        if not order:
            return None
        # processing_challenge means another path already claimed it — don't hand it out again
        if order.get("status") not in ("waiting_challenge",):
            return None
        return order


# ── CSR generation ────────────────────────────────────────────────────────────

def generate_cert_key_and_csr(email: str) -> tuple[str, bytes]:
    """Generate an EC P-256 key pair + CSR for the email address.
    Returns (key_pem_str, csr_der_bytes).

    Über smime_schluessel (EINE Erzeugerstelle), aber fest P-256: Welche Typen
    CASTLE annimmt, ist noch nicht belegt;
    bis dahin bleibt der bisherige, im Betrieb erprobte Typ.
    """
    import smime_schluessel
    key = smime_schluessel.erzeugen("ec_p256")
    key_pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode()
    csr = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, email),
        ]))
        .add_extension(
            x509.SubjectAlternativeName([x509.RFC822Name(email)]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    return key_pem, csr.public_bytes(Encoding.DER)


# ── Challenge reply MIME builder ──────────────────────────────────────────────

def _build_challenge_reply_mime(
    from_email: str,
    to_email: str,
    re_subject: str,
    digest: str,
    internet_message_id: str = "",
) -> bytes:
    """Return a CRLF-clean MIME bytes for the ACME email-reply-00 response."""
    import email.message

    body_text = (
        "-----BEGIN ACME RESPONSE-----\r\n"
        f"{digest}\r\n"
        "-----END ACME RESPONSE-----\r\n"
    )
    mime = email.message.EmailMessage()
    mime["From"] = from_email
    mime["To"] = to_email
    mime["Subject"] = re_subject
    # Date/Message-ID selbst setzen: Über Exchange ergänzte Exchange sie, im
    # Direktversand (EXTERN_ROUTE=direkt) ging die Antwort sonst ohne beide hinaus.
    import email.utils as _eu
    mime["Date"] = _eu.formatdate(usegmt=True)
    mime["Message-ID"] = _eu.make_msgid(domain=from_email.rsplit("@", 1)[-1])
    mime["Auto-Submitted"] = "auto-generated"
    if internet_message_id:
        mime["In-Reply-To"] = internet_message_id
        mime["References"] = internet_message_id
    mime.set_content(body_text, subtype="plain", charset="us-ascii")
    # SMTP-Policy → CRLF line endings; bare LF causes Exchange to reject
    # with 550 5.6.11 SMTPSEND.BareLinefeedsAreIllegal (no BDAT fallback).
    # 998 statt 78: Die Exchange-Message-ID in In-Reply-To/References würde
    # sonst als RFC-2047-Wort kodiert (mime_policy).
    import mime_policy
    return mime.as_bytes(policy=mime_policy.SMTP_REINJECT)


# ── Direct SMTP to CA MX ──────────────────────────────────────────────────────

def _resolve_mx(domain: str) -> str:
    """Resolve the primary MX hostname for *domain* via DNS-over-HTTPS."""
    import urllib.request
    import json
    url = f"https://cloudflare-dns.com/dns-query?name={domain}&type=MX"
    req = urllib.request.Request(url, headers={"Accept": "application/dns-json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read())
    answers = data.get("Answer") or []
    if not answers:
        raise RuntimeError(f"No MX record found for {domain}")
    # Each answer data looks like "10 route2.mx.cloudflare.net."
    records = []
    for a in answers:
        parts = a["data"].split()
        prio, host = int(parts[0]), parts[1].rstrip(".")
        records.append((prio, host))
    records.sort()
    return records[0][1]


def _send_reply_direct_smtp(from_email: str, to_email: str, raw_mime: bytes) -> bool:
    """Send *raw_mime* directly to the MX of *to_email*'s domain via port 25."""
    import smtplib
    import ssl
    domain = to_email.split("@")[1]
    mx_host = _resolve_mx(domain)
    log.info("ACME direct SMTP: resolved MX for %s → %s", domain, mx_host)
    ctx = ssl.create_default_context()
    try:
        import aussenadresse
        with smtplib.SMTP(mx_host, 25, timeout=30,
                          local_hostname=aussenadresse.ehlo_name()) as smtp:
            smtp.ehlo()
            if smtp.has_extn("STARTTLS"):
                smtp.starttls(context=ctx)
                smtp.ehlo()
            import smtp_senden
            smtp_senden.senden(smtp, from_email, [to_email], raw_mime, weg="direkt_mx")
        log.info("ACME direct SMTP: sent to %s via %s:25", to_email, mx_host)
        return True
    except Exception as exc:
        log.error("ACME direct SMTP failed: %s", exc)
        return False


# ── Challenge reply dispatcher ────────────────────────────────────────────────

async def _send_challenge_reply(
    from_email: str,
    to_email: str,
    re_subject: str,
    digest: str,
    internet_message_id: str = "",
) -> bool:
    """Send the ACME email-reply-00 response using the configured method.

    Method is controlled by settings ACME_REPLY_METHOD:
      "auto"        — relay through Exchange via the normal reinject path (reinject.py),
                      i.e. the SAME authenticated outbound route any other outbound mail
                      takes, following REINJECT_MODE (smtp/graph/graph_plus). Default.
      "graph"       — force Graph API sendMail via Exchange, regardless of REINJECT_MODE
      "direct_smtp" — direct SMTP straight to the CA domain's MX, bypassing Exchange
                      entirely. UNRELIABLE for any domain with real SPF/DKIM — the
                      receiving MTA will typically reject it as unauthenticated
                      (e.g. Cloudflare Email Routing answers 550 5.7.26
                      "Cannot forward emails that are not authenticated").
                      Kept only as an explicit manual override — "auto" never selects it.

    "auto" must never resolve to "direct_smtp": direct-to-MX bypasses Exchange's own
    SPF/DKIM-aligned outbound path, so any CA that checks sender authentication
    rejects it. Routing through the normal reinject path keeps the mail inside
    Exchange's authenticated path just like Graph does, regardless of which
    REINJECT_MODE is configured.
    """
    import eigene_post
    raw_mime = _build_challenge_reply_mime(
        from_email, to_email, re_subject, digest, internet_message_id
    )
    weg: list[str] = []
    ok = False
    try:
        ok = await _antwort_zustellen(from_email, to_email, re_subject, raw_mime, weg)
        return ok
    finally:
        # Genau eine Zeile, mit dem Endergebnis. Der Betreff trägt das Challenge-Token: ins Protokoll ein fester Text.
        eigene_post.protokollieren(from_email, [to_email], BETREFF_PROTOKOLL, eigene_post.aus_mime(raw_mime)[1], ok,
                                   weg=weg[-1] if weg else "", wartet=bool(weg) and weg[-1] == "Warteschlange",
                                   fehler="kein Zustellweg nahm sie an", groesse=len(raw_mime))


BETREFF_PROTOKOLL = "Antwort an die Zertifizierungsstelle (ACME)"


async def _antwort_zustellen(from_email: str, to_email: str, re_subject: str, raw_mime: bytes, weg: list) -> bool:
    """Die Antwort auf dem eingestellten Weg (ACME_REPLY_METHOD) zustellen; `weg` bekommt den genommenen Weg."""
    import asyncio

    method = (settings_store.get("ACME_REPLY_METHOD") or "auto").strip().lower()
    if method == "graph":
        # Hybrid-Nutzer haben kein EXO-Postfach — Graph sendMail ALS sie scheitert
        # (ErrorInvalidUser). Ihr einziger Rückweg ist der Smarthost, und genau den
        # nimmt reinject.send für sie (Hybrid-Weiche dort). Nur für sie umgelenkt.
        import exo_mailboxes
        if exo_mailboxes.ist_hybrid(from_email):
            log.info("ACME: %s ist Hybrid-Nutzer — Antwort über den Rückweg (Smarthost) "
                     "statt Graph sendMail", from_email)
            method = "auto"
    log.info("ACME: sending challenge reply via %s from %s → %s", method, from_email, to_email)

    if method == "direct_smtp":
        ok = await asyncio.get_event_loop().run_in_executor(
            None, _send_reply_direct_smtp, from_email, to_email, raw_mime
        )
        if ok:                                   # 250 vom Mailserver der Zertifizierungsstelle selbst
            weg.append("direkt an den Mailserver")
            acme_antwort.eintragen(acme_antwort.kennung(re_subject), acme_antwort.ZUGESTELLT)
        return ok

    if method == "auto":
        try:
            import reinject
            import functools
            def senden() -> bool:
                # Im selben Faden wie reinject.send: zuletzt_eingereiht ist eine Kontextvariable.
                reinject.send(from_email, [to_email], raw_mime, force_mime=True)
                return reinject.zuletzt_eingereiht()
            eingereiht = await asyncio.get_event_loop().run_in_executor(None, senden)
            weg.append("Warteschlange" if eingereiht else "SMTP" if settings_store.reinject_mode() == "smtp" else "Graph")
            # Zugestellt oder in der Warteschlange: das hält reinject in acme_antwort fest.
            log.info("ACME challenge reply handed over (reinject/%s) from %s to %s",
                      settings_store.reinject_mode(), from_email, to_email)
            return True
        except Exception as exc:
            log.error("ACME challenge reply reinject error: %s", exc)
            return False

    # "graph": force Graph API sendMail → Exchange → CA domain
    try:
        import graph_reinject
        ok = await asyncio.get_event_loop().run_in_executor(
            None, graph_reinject.send_via_graph_mime, from_email, [to_email], raw_mime
        )
        if ok:
            weg.append("Graph")
            acme_antwort.eintragen(acme_antwort.kennung(re_subject), acme_antwort.UNTERWEGS)
            log.info("ACME challenge reply sent (Graph API) from %s to %s", from_email, to_email)
        else:
            log.error("ACME challenge reply Graph API send failed for %s", to_email)
        return ok
    except Exception as exc:
        log.error("ACME challenge reply Graph API error: %s", exc)
        return False


# ── Post-challenge background flow ────────────────────────────────────────────

ANTWORT_WARTET = "antwort_wartet"                # Antwort liegt in einer Warteschlange, die Challenge ist nicht ausgelöst
_ANTWORT_TAKT_S = 15
_ZWEITER_DURCHLAUF_S = 180                       # so lange auf den zweiten Durchlauf durchs Gateway warten


async def _antwort_abwarten(order: dict) -> tuple[str, str]:
    """Erst zurückkehren, wenn die Challenge ausgelöst werden darf: ("", "") — oder (Grund, Einzelheit), wenn die
    Antwort CASTLE nicht mehr erreichen wird.

    CASTLE prüft beim Auslösen, ob die Antwort da ist. Zu früh ausgelöst scheitert die Bestellung, und bei einer
    Erneuerung ist das alte Zertifikat dann schon widerrufen. Liegt die Antwort in der Warteschlange, wird deshalb
    gewartet, solange die Bestellung gilt; die Warteschlange wiederholt von selbst."""
    email, fid = order["email"], order.get("flow_id", "?")
    kennung = order.get("token_part1", "")
    try:
        ende = datetime.fromisoformat(order["expires"])
    except (KeyError, TypeError, ValueError):
        ende = datetime.now(timezone.utc) + timedelta(hours=24)
    unterwegs, gemeldet = 0, False
    while True:
        stand, detail = await asyncio.to_thread(acme_antwort.stand, kennung)
        if stand == acme_antwort.ABGELEHNT:
            return "Der Mailserver hat die Antwort an CASTLE abgelehnt.", detail
        if stand == acme_antwort.GELOESCHT:
            return "Die Antwort an CASTLE wurde aus der Warteschlange gelöscht, bevor sie zugestellt war.", ""
        if stand == acme_antwort.WARTET:
            unterwegs = 0
            if not gemeldet:
                gemeldet = True
                log.warning("[acme:%s] Antwort an CASTLE für %s liegt in der Warteschlange — Challenge wird erst nach "
                            "der Zustellung ausgelöst (%s)", fid, email, detail or "Wiederholung läuft")
                save_order(email, {**order, "status": ANTWORT_WARTET})
        elif stand == acme_antwort.UNTERWEGS and unterwegs < _ZWEITER_DURCHLAUF_S:
            unterwegs += _ANTWORT_TAKT_S
        else:
            if stand == acme_antwort.UNTERWEGS:
                log.info("[acme:%s] kein Zustellnachweis für die Antwort an CASTLE (%s) nach %d s — Challenge wird "
                         "trotzdem ausgelöst", fid, email, unterwegs)
            else:
                log.info("[acme:%s] Antwort an CASTLE für %s: %s", fid, email, stand)
            return "", ""
        if datetime.now(timezone.utc) >= ende:
            return "Die Antwort an CASTLE ließ sich nicht zustellen, solange die Bestellung gültig war.", detail
        await asyncio.sleep(_ANTWORT_TAKT_S)


async def complete_order_after_challenge(order: dict) -> None:
    """Hintergrundaufgabe nach der Antwort: Zustellung abwarten, Challenge auslösen, auf „ready“ warten, CSR einreichen,
    Zertifikat abholen und ablegen.

    Das alte Zertifikat ist hier schon widerrufen. Ein Server- oder Netzfehler beendet den Ablauf deshalb nicht: Er setzt
    mit Abstand am gespeicherten Zustand wieder auf, je Schritt mit eigener Zählung, auch nach einem Neustart
    (resume_pending_polls). Eine Ablehnung (4xx) und eine abgelaufene Frist fallen beim nächsten Mal genauso aus."""
    email = order["email"]
    fid = order.get("flow_id", "?")
    while True:
        try:
            cert_pem = await _bis_zum_zertifikat(order, email, fid)
            break
        except Exception as exc:                                   # noqa: BLE001
            aktuell = get_order(email)
            if not aktuell or aktuell.get("flow_id") != order.get("flow_id"):
                return                                             # inzwischen zurückgesetzt
            schritt = aktuell.get("status")
            n = int(aktuell.get("versuche") or 0) if aktuell.get("schritt") == schritt else 0
            if not _lohnt_neuen_versuch(exc) or n >= len(WIEDERHOLUNG_ABSTAND_S):
                log.error("[acme:%s] order completion failed for %s: %s", fid, email, exc)
                grund = fehlergrund(exc)
                await _gescheitert(email, aktuell, f"Nach {n + 1} Versuchen aufgegeben: {grund}" if n else grund,
                                   str(exc) or type(exc).__name__)
                return
            log.warning("[acme:%s] Schritt „%s“ für %s gescheitert (%s) — neuer Versuch in %d s",
                        fid, schritt, email, exc or type(exc).__name__, WIEDERHOLUNG_ABSTAND_S[n])
            save_order(email, {**aktuell, "schritt": schritt, "versuche": n + 1})
            await asyncio.sleep(WIEDERHOLUNG_ABSTAND_S[n])
            weiter = get_order(email)
            if not weiter or weiter.get("flow_id") != order.get("flow_id"):
                return
            order = weiter
    if cert_pem is None:
        return                                                     # gescheitert und schon gemeldet
    try:
        await _zertifikat_uebernehmen(order, cert_pem, email, fid)
    except Exception as exc:                                       # noqa: BLE001
        log.error("[acme:%s] order completion failed for %s: %s", fid, email, exc)
        await _gescheitert(email, order, fehlergrund(exc), str(exc) or type(exc).__name__)


async def _bis_zum_zertifikat(order: dict, email: str, fid: str) -> bytes | None:
    """Ein Durchgang ab dem gespeicherten Zustand. None: endgültig gescheitert, schon gemeldet."""
    log.info("[acme:%s] polling order for %s after challenge reply", fid, email)
    # Je Durchgang ein neuer Client: Nach einem abgebrochenen Aufruf wäre dessen Nonce womöglich schon verbraucht.
    client = AcmeClient(
        order.get("directory_url", CASTLE_DIRECTORY),
        get_or_create_account_key(email),
        account_url=get_account_url(email, staging=order.get("directory_url", "") == CASTLE_STAGING),
    )
    # validating/finalizing (nach Neustart wieder aufgenommen): Die Challenge
    # ist schon ausgelöst — nicht erneut warten und auslösen.
    if order.get("status") not in ("validating", "finalizing"):
        grund, detail = await _antwort_abwarten(order)
        if grund:
            log.error("[acme:%s] Antwort an CASTLE für %s nicht zugestellt: %s %s", fid, email, grund, detail)
            await _gescheitert(email, order, grund, detail)
            return None
        erneut = bool(order.get("versuche")) and order.get("schritt") == "challenge_replied"
        save_order(email, {**order, "status": "challenge_replied"})
        # Der Mailserver von CASTLE (Cloudflare Email Routing) leitet noch weiter; zu früh
        # ausgelöst gilt die Challenge als „invalid“. 30 s Puffer.
        await asyncio.sleep(30)
        # Trigger challenge validation on ACME server side
        try:
            await client.trigger_challenge(order["challenge_url"])
        except Exception as exc:                                   # noqa: BLE001
            # Kam schon der vorige Aufruf an und ging nur die Antwort verloren, lehnt der Server den zweiten womöglich
            # ab. Der Zustand der Bestellung sagt, was gilt.
            if not (erneut and 400 <= _http_status(exc) < 500):
                raise
            log.info("[acme:%s] erneutes Auslösen für %s abgelehnt (%s) — Zustand der Bestellung entscheidet", fid, email, exc)
        save_order(email, {**order, "status": "validating"})
        log.info("[acme:%s] challenge triggered for %s, order now validating", fid, email)

    # Poll until "ready" (CASTLE staging can take >10 min — use 30 min window)
    log.info("[acme:%s] polling order status for %s (timeout 1800s)", fid, email)
    order_data = await client.poll_order_status(order["order_url"], timeout_sec=1800)
    status = order_data.get("status")
    if status not in ("ready", "valid"):
        log.error("[acme:%s] order for %s ended with status=%s", fid, email, status)
        await _gescheitert(email, order, "CASTLE hat die Bestellung für ungültig erklärt." if status == "invalid"
                           else f"Die Bestellung endete bei CASTLE im Zustand „{status}“.")
        return None
    if status == "valid":
        # Finalize lief schon durch (Neustart oder neuer Versuch): nicht noch
        # einmal einreichen, nur das Zertifikat abholen.
        cert_url = order_data.get("certificate")
        log.info("[acme:%s] order for %s already valid — downloading certificate", fid, email)
    else:
        cert_url = await _finalisieren(client, order, order_data, email, fid)

    log.info("[acme:%s] order valid for %s — downloading certificate", fid, email)
    return await client.download_certificate(cert_url)


async def _finalisieren(client, order: dict, order_data: dict, email: str, fid: str) -> str:
    """CSR einreichen und auf „valid“ warten. Liefert die Zertifikats-URL."""
    log.info("[acme:%s] order ready for %s — submitting CSR", fid, email)
    # (Revoking an existing certificate for a re-issuance happens at order
    # creation time in initiate_acme_order — it must precede new-order, not
    # finalize.) Small grace period before finalize (eventual-consistency).
    await asyncio.sleep(5)
    # Finalize: submit CSR
    save_order(email, {**order, "status": "finalizing"})
    csr_der = b64url_decode_csr(order["csr_der_b64"])
    await client.finalize(order_data["finalize"], csr_der)

    # Poll until "valid"
    for _ in range(60):
        await asyncio.sleep(10)
        r = await client._post(order["order_url"], None)
        r.raise_for_status()
        od = r.json()
        if od.get("status") == "valid":
            return od.get("certificate")
    raise TimeoutError("Order did not reach 'valid' after finalize")


async def _zertifikat_uebernehmen(order: dict, cert_pem, email: str, fid: str) -> None:
    """Zertifikat ablegen, Erfolg melden, Bestellung abschließen."""
    # Import into smime_store
    import smime_store
    key_pem = order["cert_key_pem"].encode()
    import zertifikat_herkunft
    with zertifikat_herkunft.als(order.get("herkunft") or zertifikat_herkunft.UNBEKANNT):
        info = smime_store.store_pem_slot(email, cert_pem, key_pem)
    log.info("[acme:%s] cert imported for %s: expiry=%s slot=%s", fid, email, info.get("expiry"), info.get("slot_id"))

    # Success notification to admin
    if settings_store.get("NOTIFY_CERT_RENEWAL") is not False:
        import notification
        await asyncio.to_thread(notification.send_cert_renewal_success, email, info)

    if order.get("token_part1"):
        import ca_mails
        ca_mails.vormerken(f"acme-{fid}", email, order["token_part1"], "CASTLE",
                           art="castle_acme_challenge", bestellt_am=order.get("created", ""))
    clear_order(email)
    log.info("[acme:%s] ENROLLMENT COMPLETE for %s", fid, email)


def b64url_decode_csr(s: str) -> bytes:
    from acme_client import b64url_decode
    return b64url_decode(s)


async def _revoke_existing_cert_before_reissue(email: str, client: "AcmeClient", fid: str) -> None:
    """Revoke every valid CASTLE cert of the identity before placing a new order.

    For an email identity that already holds a *valid* certificate, CASTLE
    (acme.castle.cloud) answers finalize() with HTTP 500 (FileNotFoundError);
    first issuance is not affected, and neither client IP nor ACME account
    matter. It does not matter to CASTLE whether that certificate
    is our default one, so all slots are covered; the re-issuance then succeeds.

    We can revoke using the OLD certificate's own private key (JWK-signed), so this
    works even if the issuing ACME account was reset/lost (the stuck-identity
    case, e.g. after a Debug "reset account"). Revocation does NOT touch our
    locally stored private key, so decryption of previously-encrypted mail keeps
    working. Failure here is logged but non-fatal — we still attempt finalize.
    """
    import smime_store
    for cert_path, key_path in smime_store.gueltige_paare(email):
        if not ist_castle_zertifikat(cert_path):
            continue
        try:
            if await _widerruf_ausfuehren(email, client, fid, cert_path, key_path, reason=4,
                                          grund="ersetzt", wer="Neuausstellung"):
                smime_store.widerruf_protokollieren(email, cert_path.parent.name)
        except Exception as exc:                                # noqa: BLE001
            smime_store.widerruf_protokollieren(email, cert_path.parent.name, vermerkt=False)
            # Widerrufen, aber nicht vermerkt: Die Neuausstellung macht gleich ein
            # neues Zertifikat zum Standard — die Bestellung deshalb nicht abbrechen.
            log.error("[acme:%s] Widerruf für %s nicht vermerkt: %s", fid, email, exc)


# RFC 5280 CRLReason, wie sie der Knopf „Widerrufen“ anbietet. 4 (superseded)
# nutzt die Neuausstellung; von CASTLE angenommen.
WIDERRUF_GRUENDE: dict[str, tuple[int, str]] = {
    "nicht_mehr_benoetigt": (5, "nicht mehr benötigt (Postfach stillgelegt o. ä.)"),
    "ersetzt": (4, "durch ein neues Zertifikat ersetzt"),
    "schluessel_kompromittiert": (1, "privater Schlüssel kompromittiert"),
}


async def _widerruf_ausfuehren(email: str, client: "AcmeClient", fid: str, cert_path, key_path,
                               reason: int, grund: str, wer: str) -> bool:
    """DER Widerrufsweg — für die Neuausstellung und für den Knopf „Widerrufen“.

    Primär mit dem ACCOUNT-Schlüssel (von CASTLE akzeptiert, belegt), sonst mit
    dem Schlüsselpaar des Zertifikats (Konto zurückgesetzt/verloren; nur EC).
    Gelingt er, wird der Slot als widerrufen vermerkt: Signiert wird damit nicht
    mehr, der Schlüssel bleibt zum Entschlüsseln. Liefert True bei Erfolg."""
    import smime_store
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.hazmat.primitives.asymmetric import ec as _ec

    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        cert_der = cert.public_bytes(Encoding.DER)
    except Exception as exc:
        log.warning("[acme:%s] could not load existing cert for %s (%s) — skipping revoke", fid, email, exc)
        return False

    def _vermerken() -> None:
        # Scheitert der Vermerk, signiert das Gateway weiter mit einem bei CASTLE
        # widerrufenen Zertifikat — das darf nicht als Erfolg durchgehen.
        # Der Fehler geht an den Aufrufer.
        if cert_path.parent.parent.name == "certs":           # Slot-Layout
            smime_store.widerruf_vermerken(email, cert_path.parent.name, grund, wer)

    # Primary: revoke signed with the ACCOUNT key. This is the path CASTLE accepts
    # (verified) and covers the normal renewal case where the account is reused.
    try:
        await client.revoke_certificate(cert_der, reason=reason)
        log.info("[acme:%s] revoked existing cert for %s (account-key, reason %s)", fid, email, reason)
    except Exception as exc_acct:
        widerrufen = False
        log.warning("[acme:%s] account-key revoke for %s failed (%s) — trying cert keypair", fid, email, exc_acct)
    else:
        widerrufen = True
    if widerrufen:
        _vermerken()                                            # wirft bei Fehler
        return True

    # Fallback: revoke signed with the cert's own keypair — works even if the
    # issuing account was reset/lost (stuck-identity recovery). Requires an EC key.
    try:
        cert_key = smime_store.schluessel_laden(key_path.read_bytes())
        if isinstance(cert_key, _ec.EllipticCurvePrivateKey):
            await client.revoke_with_cert_key(cert_der, cert_key, reason=reason)
            log.info("[acme:%s] revoked existing cert for %s (cert keypair, reason %s)", fid, email, reason)
            widerrufen = True
        else:
            log.warning("[acme:%s] existing cert for %s is non-EC — cannot keypair-revoke", fid, email)
    except Exception as exc_key:
        log.warning("[acme:%s] cert-keypair revoke for %s failed (%s)", fid, email, exc_key)
    if widerrufen:
        _vermerken()                                            # wirft bei Fehler
        return True
    return False


def ist_castle_zertifikat(cert_path) -> bool:
    """Von CASTLE ausgestellt? (Aussteller „… CASTLE Platform …“). Nur solche
    lassen sich über ACME widerrufen."""
    from cryptography import x509
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    except Exception:
        return False
    return "CASTLE" in cert.issuer.rfc4514_string().upper()


async def zertifikat_widerrufen(email: str, slot_id: str, grund: str, wer: str) -> dict:
    """Knopf „Widerrufen“ (S/MIME-Seite): ein CASTLE-Zertifikat dieses Postfachs
    bei CASTLE widerrufen. Liefert {ok, error?}."""
    import smime_store
    if grund not in WIDERRUF_GRUENDE:
        return {"ok": False, "error": "Unbekannter Grund"}
    slot = smime_store.slot_ordner(email, slot_id)
    cert_path, key_path = slot / "cert.pem", slot / "key.pem"
    if not cert_path.exists():
        return {"ok": False, "error": "Zertifikat nicht gefunden"}
    if smime_store.widerruf(email, slot_id):
        return {"ok": False, "error": "Zertifikat ist bereits widerrufen"}
    if not ist_castle_zertifikat(cert_path):
        return {"ok": False, "error": "Nur Zertifikate von CASTLE lassen sich hier widerrufen — "
                                      "andere beim Aussteller widerrufen"}
    staging = bool((settings_store.get("CA_USER_CONFIG") or {}).get(email, {}).get("staging"))
    if staging:
        return {"ok": False, "error": "Testumgebung (Staging): dort wird nicht widerrufen"}
    import uuid
    fid = uuid.uuid4().hex[:8]
    key = get_or_create_account_key(email)
    client = AcmeClient(CASTLE_DIRECTORY, key, account_url=get_account_url(email, staging=False))
    code, _text = WIDERRUF_GRUENDE[grund]
    log.info("[acme:%s] Widerruf angefordert für %s, Slot %s (%s) von %s", fid, email, slot_id, grund, wer)
    try:
        erfolg = await _widerruf_ausfuehren(email, client, fid, cert_path, key_path,
                                            reason=code, grund=grund, wer=wer)
    except Exception as exc:                                    # noqa: BLE001
        log.error("[acme:%s] Widerruf für %s bei CASTLE erfolgt, Vermerk fehlgeschlagen: %s",
                  fid, email, exc)
        return {"ok": False, "error": "Bei CASTLE widerrufen, aber der Vermerk ließ sich nicht "
                                      f"speichern ({exc}) — das Gateway signiert sonst weiter damit. "
                                      "Bitte Zugriffsrechte auf data/smime prüfen und erneut widerrufen."}
    if erfolg:
        return {"ok": True, "erneuerung_aus": _erneuerung_nach_widerruf(email, slot_id, grund, fid)}
    return {"ok": False, "error": f"CASTLE hat den Widerruf abgelehnt — Protokoll [acme:{fid}]"}


# Gründe, bei denen nach dem Widerruf weiter (sofort) neu bestellt werden soll.
WIDERRUF_MIT_NEUBESTELLUNG = ("ersetzt", "schluessel_kompromittiert")


def _erneuerung_nach_widerruf(email: str, slot_id: str, grund: str, fid: str) -> bool:
    """Nach dem Widerruf des STANDARD-Zertifikats „Automatisch erneuern“
    abschalten — außer bei „ersetzt“/„kompromittiert“.

    Warum: Der Scheduler behandelt ein widerrufenes Standardzertifikat wie
    abgelaufen (days=0) und bestellte am Folgetag ohne Ankündigung neu — auch
    beim Grund „nicht mehr benötigt“, beim Hub-Bezug womöglich kostenpflichtig.
    Ein älterer, nicht mehr benutzter Slot lässt die Einstellung unberührt.
    Liefert True, wenn abgeschaltet wurde."""
    import smime_store
    if grund in WIDERRUF_MIT_NEUBESTELLUNG:
        return False
    standard = smime_store.eigener_ordner(email) / "default"
    if not (standard.exists() and standard.read_text().strip() == slot_id):
        return False
    def _abschalten(alle):
        cfg = dict(alle.get(email) or {})
        if cfg.get("auto_renew") is False:
            return
        cfg["auto_renew"] = False
        alle[email] = cfg
    if not settings_store.aendern("CA_USER_CONFIG", _abschalten):
        return False
    log.info("[acme:%s] Widerruf (%s) für %s: automatische Erneuerung abgeschaltet", fid, grund, email)
    return True


# ── Entry point: handle intercepted challenge email ───────────────────────────

async def handle_challenge_email(order: dict, token_part1: str) -> None:
    """Called from handler.py when an ACME challenge email is intercepted."""
    email = order["email"]
    fid = order.get("flow_id", "?")

    # Atomically claim this challenge: transition waiting_challenge →
    # processing_challenge under the lock.  Both the SMTP intercept path and
    # the Graph API poll path can call this function; the first caller wins and
    # the second sees a non-waiting status and exits immediately.
    with _lock:
        _load_orders()
        current = _orders.get(email)
        if not current or current.get("status") != "waiting_challenge":
            log.info(
                "[acme:%s] challenge for %s already claimed (status=%s) — skipping duplicate",
                fid, email, (current or {}).get("status"),
            )
            return
        _orders[email] = {**current, "status": "processing_challenge"}
        _save_orders()

    log.info("[acme:%s] processing challenge email for %s (token_part1=%.8s…)", fid, email, token_part1)

    key = get_or_create_account_key(email)
    token_part2 = order["token_part2"]
    digest = compute_key_authorization(token_part1, token_part2, key)
    log.info("[acme:%s] computed key authorization digest for %s", fid, email)

    # Send the reply
    re_subject = f"Re: ACME: {token_part1}"
    ca_email = order.get("from_address", "")
    internet_message_id = order.get("challenge_internet_msg_id", "")
    # Scheitert die Übergabe selbst (kein Weg nahm die Antwort an, auch keine Warteschlange): mit Abstand
    # wiederholen. Ein Neustart dazwischen setzt bei der Postfachabfrage wieder auf (resume_pending_polls).
    import einwilligung
    for abstand in (0, *WIEDERHOLUNG_ABSTAND_S):
        if abstand:
            log.warning("[acme:%s] Antwort an CASTLE für %s nicht übergeben — neuer Versuch in %d s", fid, email, abstand)
            await asyncio.sleep(abstand)
        # Vor JEDER Antwort IM NAMEN des Postfachinhabers. Auch der SMTP-Abfangweg
        # (handler.py) kommt hier vorbei.
        if not einwilligung.liegt_vor(email):
            log.warning("[acme:%s] challenge reply for %s NOT sent — keine Einwilligung", fid, email)
            await _gescheitert(email, order, "Einwilligung fehlt oder wurde widerrufen — nicht geantwortet.")
            return
        log.info("[acme:%s] sending challenge reply from %s to %s", fid, email, ca_email)
        if await _send_challenge_reply(email, ca_email, re_subject, digest, internet_message_id):
            break
    else:
        log.error("[acme:%s] challenge reply failed for %s", fid, email)
        await _gescheitert(email, order, "Die Antwort an CASTLE ließ sich nicht senden.")
        return

    log.info("[acme:%s] challenge reply handed over for %s — waiting for delivery", fid, email)
    # token_part1 bleibt am Vorgang: Nach der Ausstellung erkennt ca_mails daran die Challenge-Mail.
    order = {**order, "token_part1": token_part1}
    save_order(email, {**order, "status": "challenge_replied"})

    # Run the rest of the flow as a background task
    _register_task(email, asyncio.create_task(complete_order_after_challenge({**order, "status": "challenge_replied"})))


def _extract_body_token(body_text: str) -> str:
    """Extract token_part2 from the CASTLE ACME challenge email body."""
    import re
    m = re.search(
        r"-----BEGIN ACME CHALLENGE-----\r?\n([A-Za-z0-9_\-]+)\r?\n-----END ACME CHALLENGE-----",
        body_text,
    )
    return m.group(1).strip() if m else ""


# ── Graph API mailbox polling for challenge email ─────────────────────────────

async def _poll_mailbox_for_challenge(email: str) -> None:
    """
    Poll the user's Exchange inbox via Graph API until the ACME challenge email
    arrives (subject: 'ACME: <token_part1>').  The MX for the domain points to
    Exchange Online, not to this gateway, so SMTP interception is not viable.
    Polls every 30 s for up to 20 min, then marks the order as timed out.
    """
    import graph_client
    import httpx as _httpx

    order0 = get_order(email)
    if not order0:
        log.warning("[acme:?] poll started but order already cleared for %s — stopping", email)
        return
    fid = order0.get("flow_id", "?")
    log.info("[acme:%s] mailbox poll started for %s", fid, email)

    # Determine a cut-off time: only consider emails received after the order
    # was created.  Prevents old challenge emails from previous failed orders
    # from being mistakenly reused — critical after container restarts.
    created_ab = None
    try:
        created_dt = datetime.fromisoformat(order0["created"])
        cutoff = created_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        time_filter = f"&$filter=receivedDateTime gt {cutoff}"
        created_ab = created_dt
    except Exception:
        log.warning("[acme:%s] could not parse order created timestamp — polling without time filter", fid)
        time_filter = ""

    url = (
        f"https://graph.microsoft.com/v1.0/users/{email}"
        f"/mailFolders/inbox/messages"
        f"?$select=subject,from,receivedDateTime,internetMessageId,body&$top=50"
        f"&$orderby=receivedDateTime desc{time_filter}"
    )

    for attempt in range(41):
        wait = 15 if attempt == 0 else 30
        await asyncio.sleep(wait)

        order = get_order(email)
        if not order or order.get("status") != "waiting_challenge":
            log.info("[acme:%s] poll for %s stopping (status=%s)", fid, email,
                     order.get("status") if order else "cleared")
            return

        # Vor JEDEM Lesen: Die Einwilligung kann inzwischen widerrufen sein,
        # und ein wieder aufgenommener Poll (Neustart) hat sie nie geprüft.
        import einwilligung
        if not einwilligung.liegt_vor(email):
            log.warning("[acme:%s] poll for %s stopped — keine Einwilligung zum Lesen", fid, email)
            await _gescheitert(email, order, "Einwilligung fehlt oder wurde widerrufen — Postfach nicht gelesen.")
            return

        # Hybrid-Nutzer: Postfach in der lokalen Organisation → EWS (mit
        # Anbindung), sonst nicht lesbar. EINE Weiche: ews_onprem.postfach_weg.
        # EXO-Postfächer gehen unverändert den Graph-Weg unten.
        import ews_onprem
        weg = ews_onprem.postfach_weg(email)
        if weg != ews_onprem.WEG_GRAPH:
            nachrichten, grund = await _challenge_ueber_ews(email, fid, created_ab, weg)
            if grund:
                await _gescheitert(email, order, grund)
                return
            if nachrichten is None:
                continue
        else:
            token = await graph_client._acquire_token_async()
            if not token:
                log.warning("[acme:%s] poll for %s — no Graph token, retrying", fid, email)
                continue
            nachrichten = None

        try:
            if nachrichten is None:
                async with _httpx.AsyncClient(timeout=20) as c:
                    r = await c.get(url, headers={"Authorization": f"Bearer {token}"})
                if r.status_code != 200:
                    log.warning("[acme:%s] Graph poll HTTP %d for %s", fid, r.status_code, email)
                    continue
                nachrichten = r.json().get("value", [])

            for msg in nachrichten:
                subj = msg.get("subject", "")
                if not subj.startswith("ACME: "):
                    continue
                token_part1 = subj[6:].strip()
                # Re-fetch order under lock to get current state
                pending = get_pending_order_for_challenge(email)
                if not pending:
                    return
                ca_from = (
                    msg.get("from", {})
                       .get("emailAddress", {})
                       .get("address", "")
                    or pending.get("from_address", "")
                )
                internet_msg_id = msg.get("internetMessageId", "")
                # Extract token_part2 from email body to verify it matches the API value.
                # RFC 8823 §3.1: the CA includes token_part2 inside
                # "-----BEGIN ACME CHALLENGE-----" / "-----END ACME CHALLENGE-----".
                body_content = (msg.get("body") or {}).get("content", "")
                body_token_part2 = _extract_body_token(body_content)
                api_token_part2 = pending.get("token_part2", "")
                if body_token_part2:
                    if body_token_part2 != api_token_part2:
                        log.warning(
                            "[acme:%s] token_part2 mismatch for %s — API=%s body=%s; using body value",
                            fid, email, api_token_part2[:12], body_token_part2[:12],
                        )
                        pending = {**pending, "token_part2": body_token_part2}
                    else:
                        log.debug("[acme:%s] token_part2 matches (API == body) for %s", fid, email)
                else:
                    log.debug("[acme:%s] no token_part2 block in email body for %s (using API value)", fid, email)
                pending = {**pending, "from_address": ca_from, "challenge_internet_msg_id": internet_msg_id}
                log.info("[acme:%s] challenge email found for %s (token_part1=%.8s…)", fid, email, token_part1)
                await handle_challenge_email(pending, token_part1)
                return

            log.debug("[acme:%s] poll attempt %d/%d for %s — no challenge email yet", fid, attempt + 1, 41, email)

        except Exception as exc:
            log.warning("[acme:%s] poll error for %s: %s", fid, email, exc)

    # Timed out
    log.error("[acme:%s] challenge email not received within 20 min for %s", fid, email)
    order = get_order(email)
    if order and order.get("status") == "waiting_challenge":
        await _gescheitert(email, order, "Die Prüfmail von CASTLE kam nicht innerhalb von 20 Minuten im Postfach an.")


async def _challenge_ueber_ews(email: str, fid: str, ab, weg: str) -> tuple[list | None, str]:
    """Challenge-Mail eines Hybrid-Nutzers per EWS suchen.

    (nachrichten in Graph-Form | None = diesmal nicht lesbar, später erneut;
    Abbruchgrund oder ""). Der Server filtert auf „ACME: “ im Betreff und den
    Zeitpunkt der Bestellung; die Auswertung bleibt die des Graph-Wegs.
    Abgebrochen wird, wenn Warten nichts ändert: Anbindung fehlt (`gesperrt`)
    oder die lokale Exchange verweigert das Postfach (Management Scope)."""
    import ews_onprem
    if weg == ews_onprem.WEG_GESPERRT:
        log.error("[acme:%s] poll for %s stopped — Postfach in der lokalen Organisation, "
                  "Anbindung an Exchange lokal fehlt", fid, email)
        return None, ews_onprem.BEZUG_GESPERRT
    try:
        nachrichten = await asyncio.to_thread(ews_onprem.posteingang_als_graph, email, ab,
                                              "ACME: ", 50)
    except ews_onprem.EwsFehler as exc:
        if exc.kein_zugriff:
            log.error("[acme:%s] poll for %s stopped — Exchange lokal: %s", fid, email, exc.detail)
            return None, f"Exchange lokal verweigert das Postfach: {exc.detail}"
        log.warning("[acme:%s] EWS poll for %s failed: %s — retrying", fid, email, exc.detail)
        return None, ""
    except Exception as exc:                                       # noqa: BLE001
        log.warning("[acme:%s] EWS poll for %s failed: %s — retrying", fid, email, exc)
        return None, ""
    return nachrichten, ""


# ── Full initiation flow (called from castle_acme.py) ────────────────────────

class EnrollmentNotAllowed(Exception):
    """Raised when a mailbox may not obtain a certificate — e.g. it is not
    activated for S/MIME. S/MIME activation is a prerequisite for enrollment."""


class EinwilligungFehlt(EnrollmentNotAllowed):
    """Ohne Einwilligung keine Bestellung, bei keinem Bezugsweg: Das Gateway müsste
    das Postfach lesen und in seinem Namen antworten bzw. bestätigen (siehe
    `einwilligung.verlangen`). Eigene Klasse, damit
    Aufrufer statt eines Fehlers eine Anfrage an den Postfachinhaber auslösen."""


async def initiate_acme_order(
    email: str,
    user_config: dict,
    staging: bool = False,
) -> None:
    """
    Full ACME order initiation:
    1. Ensure account exists
    2. Place order
    3. Get authorization + challenge (email-reply-00)
    4. Save state (token-part2, order URL, etc.)
    5. Return — Graph API mailbox poll picks up the CA challenge email
    """
    import uuid
    flow_id = uuid.uuid4().hex[:8]

    # ── Guard: S/MIME activation is a prerequisite for enrollment ──────────────
    # A certificate is only useful if the mailbox actually S/MIME-signs; enrolling
    # (and, via the hub, paying) for a mailbox that isn't activated is waste/abuse.
    # Enforced HERE in the core so no caller/path can bypass it. Checked before any
    # account key or CASTLE order is created, so a blocked attempt has no side effects.
    import mailbox_match
    _mb = mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, email)
    if not _mb.get("smime"):
        log.warning("[acme:%s] enrollment blocked for %s — mailbox not S/MIME-activated", flow_id, email)
        raise EnrollmentNotAllowed(
            f"Postfach {email} ist nicht für S/MIME aktiviert (MAILBOX_CONFIG.smime) — Enrollment abgelehnt.")

    # ── Guard: Einwilligung — VOR jeder Bestellung ─────────────────────────────
    # Der CASTLE-Weg liest das Postfach (Challenge) und antwortet ALS die Adresse.
    # Ohne Einwilligung keine Order:
    # Nur das Gateway kann die Challenge beantworten (ACME-Kontoschlüssel), ein
    # Warten auf den Postfachinhaber gibt es nicht — und eine angelegte Order
    # liefe sonst ins Leere. Aufrufer fangen EinwilligungFehlt und fragen an.
    import einwilligung
    if not einwilligung.liegt_vor(email):
        log.warning("[acme:%s] enrollment blocked for %s — keine Einwilligung", flow_id, email)
    einwilligung.verlangen(email)

    import zertifikat_herkunft
    zertifikat_herkunft.bestellung_gestartet(email, "CASTLE (Test)" if staging else "CASTLE")
    directory_url = CASTLE_STAGING if staging else CASTLE_DIRECTORY
    log.info("[acme:%s] ENROLLMENT START — %s via %s", flow_id, email, directory_url)

    client = AcmeClient(directory_url, get_or_create_account_key(email), account_url=get_account_url(email, staging=staging))
    vorgang = {"email": email, "flow_id": flow_id, "staging": staging, "versuche": 0,
               "widerrufen": False,
               "herkunft": zertifikat_herkunft.aktuell(),
               "status": BESTELLUNG_WIEDERHOLEN, "created": datetime.now(timezone.utc).isoformat()}
    try:
        await _bestellung_aufgeben(email, client, vorgang)
    except Exception as exc:
        if not voruebergehend(exc):
            # Abgelehnt: kein neuer Versuch. Das alte Zertifikat ist womöglich schon widerrufen,
            # deshalb auch dann melden, wenn niemand vor der Seite sitzt.
            log.error("[acme:%s] Bestellung für %s abgelehnt: %s", flow_id, email, exc)
            await _gescheitert(email, vorgang, fehlergrund(exc), str(exc))
            raise AcmeFehler(fehlergrund(exc), getattr(exc, "status", 0)) from exc
        log.warning("[acme:%s] Bestellung für %s vorübergehend gescheitert (%s) — neuer Versuch in %d s",
                    flow_id, email, exc, WIEDERHOLUNG_ABSTAND_S[0])
        save_order(email, {**vorgang, "versuche": 1, "error": fehlergrund(exc),
                           "error_detail": str(exc) or type(exc).__name__})
        _register_task(email, asyncio.create_task(_bestellung_wiederholen(email)))


# Neue Versuche nach einem Server- oder Netzfehler: Abstände in Sekunden, zusammen gut 15 Minuten.
BESTELLUNG_WIEDERHOLEN = "bestellung_wiederholen"
WIEDERHOLUNG_ABSTAND_S = (30, 60, 120, 240, 480)


async def _bestellung_wiederholen(email: str) -> None:
    """Die Bestellung erneut aufgeben, bis sie gelingt, abgelehnt wird oder die Versuche verbraucht sind.

    Der Stand liegt im Vorgang auf der Platte: Ein Neustart setzt an derselben Stelle fort
    (resume_pending_polls), statt das Postfach ohne Zertifikat liegen zu lassen."""
    while True:
        vorgang = get_order(email)
        if not vorgang or vorgang.get("status") != BESTELLUNG_WIEDERHOLEN:
            return
        fid, n = vorgang.get("flow_id", "?"), int(vorgang.get("versuche") or 1)
        if n > len(WIEDERHOLUNG_ABSTAND_S):
            log.error("[acme:%s] Bestellung für %s nach %d Versuchen gescheitert", fid, email, n)
            await _gescheitert(email, vorgang, f"Nach {n} Versuchen aufgegeben: {vorgang.get('error', '')}",
                               vorgang.get("error_detail", ""))
            return
        await asyncio.sleep(WIEDERHOLUNG_ABSTAND_S[n - 1])
        vorgang = get_order(email)                                 # inzwischen zurückgesetzt?
        if not vorgang or vorgang.get("status") != BESTELLUNG_WIEDERHOLEN:
            return
        staging = bool(vorgang.get("staging"))
        try:
            client = AcmeClient(CASTLE_STAGING if staging else CASTLE_DIRECTORY, get_or_create_account_key(email),
                                account_url=get_account_url(email, staging=staging))
            await _bestellung_aufgeben(email, client, vorgang)
            log.info("[acme:%s] Bestellung für %s im %d. Versuch angenommen", fid, email, n + 1)
            return
        except Exception as exc:                                   # noqa: BLE001
            if not voruebergehend(exc):
                log.error("[acme:%s] Bestellung für %s abgelehnt: %s", fid, email, exc)
                await _gescheitert(email, vorgang, fehlergrund(exc), str(exc))
                return
            log.warning("[acme:%s] Versuch %d für %s gescheitert: %s", fid, n + 1, email, exc)
            save_order(email, {**vorgang, "versuche": n + 1, "error": fehlergrund(exc),
                               "error_detail": str(exc) or type(exc).__name__})


async def _konto_und_widerruf(email: str, client: "AcmeClient", vorgang: dict) -> None:
    """Was vor der Bestellung fertig sein muss. Gelungenes wiederholt sich beim nächsten Versuch nicht.

    Re-issuance with CASTLE: revoke any existing cert for this identity BEFORE
    placing the new order. CASTLE links the identity's existing valid cert at
    ORDER-CREATION time; if a valid cert exists when new-order runs, the order is
    born into a state whose finalize() later dies with 500 FileNotFoundError.
    Revoking after order creation does NOT help (verified) — it must precede
    new-order. No-op on first issuance. See helper docstring for full diagnosis."""
    staging = bool(vorgang.get("staging"))
    if not client.account_url:
        url = await client.ensure_account(contact_email=settings_store.get("NOTIFICATION_MAILBOX") or email)
        client.account_url = url
        save_account_url(url, email, staging=staging)
        log.info("[acme:%s] account registered: %s", vorgang["flow_id"], url)
    # Vorgänge aus einer älteren Fassung tragen das Merkmal nicht: Dort war der Widerruf vor dem ersten Versuch erledigt.
    if not vorgang.get("widerrufen", True):
        if not staging:
            await _revoke_existing_cert_before_reissue(email, client, vorgang["flow_id"])
        vorgang["widerrufen"] = True


async def _bestellung_aufgeben(email: str, client: "AcmeClient", vorgang: dict) -> None:
    """Bestellung anlegen, Challenge holen, Zustand speichern und die Postfachabfrage starten."""
    flow_id = vorgang["flow_id"]
    await _konto_und_widerruf(email, client, vorgang)
    order_data = await client.new_order(email)
    order_url = order_data["order_url"]

    # Get authorization + find email-reply-00 challenge
    authz_urls = order_data.get("authorizations", [])
    if not authz_urls:
        raise RuntimeError("ACME new-order returned no authorization URLs")

    authz = await client.get_authorization(authz_urls[0])
    challenge = next(
        (c for c in authz.get("challenges", []) if c.get("type") == "email-reply-00"),
        None,
    )
    if not challenge:
        types = [c.get("type") for c in authz.get("challenges", [])]
        raise RuntimeError(f"No email-reply-00 challenge found (available: {types})")

    token_part2 = challenge.get("token", "")
    challenge_url = challenge.get("url", "")

    from_address = challenge.get("from", "") or authz.get("email", "") or "acme@castle.cloud"

    cert_key_pem, csr_der = generate_cert_key_and_csr(email)

    state = {
        "email": email,
        "flow_id": flow_id,
        "herkunft": vorgang.get("herkunft", ""),
        "directory_url": client.directory_url,
        "order_url": order_url,
        "authz_url": authz_urls[0],
        "challenge_url": challenge_url,
        "challenge_type": "email-reply-00",
        "token_part2": token_part2,
        "from_address": from_address,
        "finalize_url": order_data.get("finalize", ""),
        "cert_key_pem": cert_key_pem,
        "csr_der_b64": b64url(csr_der),
        "status": "waiting_challenge",
        "created": datetime.now(timezone.utc).isoformat(),
        "expires": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
    }
    save_order(email, state)
    log.info("[acme:%s] order placed: %s — polling inbox for challenge email", flow_id, order_url)
    _register_task(email, asyncio.create_task(_poll_mailbox_for_challenge(email)))


def resume_pending_polls() -> None:
    """
    On startup: restart any in-flight ACME tasks that were killed by a container restart.
    - waiting_challenge → restart mailbox poller
    - processing_challenge → back to waiting_challenge: ob die Antwort hinausging, ist offen; eine zweite schadet nicht
    - challenge_replied, antwort_wartet → restart completion (wait for delivery + trigger challenge)
    - validating        → restart post-challenge completion (skip sleep+trigger)
    - finalizing        → poll; already „valid“ → only download (no second finalize)
    """
    with _lock:
        _load_orders()
        orders = list(_orders.values())
    for order in orders:
        email = order["email"]
        fid = order.get("flow_id", "?")
        status = order.get("status")
        if status == BESTELLUNG_WIEDERHOLEN:
            log.info("[acme:%s] neue Versuche der Bestellung für %s nach Neustart", fid, email)
            _register_task(email, asyncio.create_task(_bestellung_wiederholen(email)))
        elif status in ("waiting_challenge", "processing_challenge"):
            if status == "processing_challenge":
                save_order(email, {**order, "status": "waiting_challenge"})
            log.info("[acme:%s] resuming mailbox poll for %s after restart", fid, email)
            _register_task(email, asyncio.create_task(_poll_mailbox_for_challenge(email)))
        elif status in ("validating", "challenge_replied", ANTWORT_WARTET, "finalizing"):
            # Auch challenge_replied/finalizing wieder aufnehmen: Bleiben sie nach
            # einem Neustart liegen, gibt es keine Aufgabe, keine Fehlermail, eine
            # Neubestellung ist einen Tag gesperrt — und das alte Zertifikat ist
            # vor der Bestellung schon widerrufen. complete_order_after_challenge
            # kennt alle drei Einstiege (auslösen / nur warten / nur abholen).
            log.info("[acme:%s] resuming %s order for %s after restart", fid, status, email)
            _register_task(email, asyncio.create_task(complete_order_after_challenge(order)))
