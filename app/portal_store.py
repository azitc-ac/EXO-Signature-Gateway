"""Secure Message Portal — encrypted message storage."""
import base64
import hashlib
import json
import logging
import os
import secrets
import sqlite3
import fristen
import secure_io
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import settings_store
import config

log = logging.getLogger(__name__)

_DB_PATH  = Path(config.DATA_DIR) / "portal.db"
_BLOB_DIR = Path(config.DATA_DIR) / "portal"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS portal_messages (
    token           TEXT PRIMARY KEY,
    sender_email    TEXT NOT NULL,
    sender_name     TEXT NOT NULL,
    recipient_email TEXT NOT NULL,
    subject         TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    expires_at      TEXT NOT NULL,
    read_at         TEXT,
    replied_at      TEXT,
    deleted         INTEGER DEFAULT 0
)
"""


_REPLIES_SCHEMA = """
CREATE TABLE IF NOT EXISTS portal_replies (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    token      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    cipher     TEXT NOT NULL
)
"""


# Was mit einer Nachricht geschah, je Ereignis eine Zeile. Ohne IP-Adresse und ohne Inhalt.
_EREIGNIS_SCHEMA = """
CREATE TABLE IF NOT EXISTS portal_ereignisse (
    id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT NOT NULL, zeit TEXT NOT NULL,
    art TEXT NOT NULL, detail TEXT NOT NULL DEFAULT ''
)
"""


@contextmanager
def _conn():
    con = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
    # SQLite legt die Datei mit der umask des Prozesses an (im Container 644).
    # `harden_tree()` beim Start räumt das auf — eine zur Laufzeit ENTSTEHENDE
    # Datenbank bliebe bis zum nächsten Neustart mitlesbar.
    secure_io.harden_file(_DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _init():
    _BLOB_DIR.mkdir(parents=True, exist_ok=True)
    with _conn() as con:
        con.execute(_SCHEMA)
        con.execute(_REPLIES_SCHEMA)
        con.execute(_EREIGNIS_SCHEMA)
        con.execute("CREATE INDEX IF NOT EXISTS portal_ereignisse_token ON portal_ereignisse (token)")
        # OTP-Spalten (v1.5.113) — ADD COLUMN ist idempotent via Exception
        for col, decl in (("otp_hash", "TEXT"), ("otp_expires", "TEXT"),
                          ("otp_attempts", "INTEGER DEFAULT 0"), ("otp_sent_at", "TEXT"),
                          ("access_token", "TEXT"), ("access_expires", "TEXT"),
                          ("gewarnt_am", "TEXT"), ("geloescht_am", "TEXT")):
            try:
                con.execute(f"ALTER TABLE portal_messages ADD COLUMN {col} {decl}")
            except sqlite3.OperationalError:
                pass  # Spalte existiert schon
    # DB enthält Metadaten (Adressen, Betreffs) — restriktive Rechte erzwingen
    try:
        os.chmod(_BLOB_DIR, 0o700)
        os.chmod(_DB_PATH, 0o600)
    except OSError:
        pass



def aufbewahrung_tage() -> int:
    """Aufbewahrung im Portal in Tagen — EINE Quelle für Ablage, Mail und Anzeige.
    Das Portal ist kein Archiv: Die gesendete Mail liegt in den Gesendeten
    Elementen, Antworten kommen per Mail ins Postfach."""
    return fristen.tage("SECURE_PORTAL_RETENTION_DAYS")



def base_url() -> str:
    """Öffentliche Basis-URL des Gateways für Portal-Links und Logo-Referenzen.
    Extern lauscht 443 (docker-compose mappt 443→8080) — daher ohne Port."""
    url = (settings_store.get("SECURE_PORTAL_BASE_URL") or "").rstrip("/")
    if url:
        return url
    url = (settings_store.get("ADDIN_BASE_URL") or "").rstrip("/")
    if url:
        return url
    hostname = (settings_store.get("PUBLIC_HOSTNAME") or "").strip().split(":")[0]
    if hostname:
        return f"https://{hostname}"
    return "https://localhost"


# ── Branding (Logo für Portal-Seite + Benachrichtigungsmails) ────────────────

_LOGO_PATH = Path(config.DATA_DIR) / "portal_logo.img"
_LOGO_TYPE_PATH = Path(config.DATA_DIR) / "portal_logo.type"

def firmenname() -> str:
    """Firmenname auf den Seiten ohne Anmeldung (Portal, Einwilligung, Hochladen); "" = nicht eingetragen."""
    return (settings_store.get("PORTAL_BRAND_NAME") or "").strip()


LOGO_ALLOWED_TYPES = {"image/png", "image/jpeg", "image/gif"}
LOGO_MAX_BYTES = 512 * 1024


def save_logo(data: bytes, content_type: str) -> None:
    _LOGO_PATH.write_bytes(data)
    _LOGO_TYPE_PATH.write_text(content_type)
    os.chmod(_LOGO_PATH, 0o644)


def get_logo() -> tuple[bytes, str] | None:
    """(bytes, content_type) oder None, wenn kein Logo hochgeladen."""
    if not _LOGO_PATH.exists():
        return None
    ctype = "image/png"
    if _LOGO_TYPE_PATH.exists():
        ctype = _LOGO_TYPE_PATH.read_text().strip() or ctype
    return _LOGO_PATH.read_bytes(), ctype


def _bildmasse(d: bytes) -> tuple[int, int] | None:
    """(Breite, Höhe) aus dem Dateikopf von PNG, GIF oder JPEG; None, wenn unlesbar."""
    if d[:8] == b"\x89PNG\r\n\x1a\n" and len(d) >= 24:
        b, h = int.from_bytes(d[16:20], "big"), int.from_bytes(d[20:24], "big")
    elif d[:6] in (b"GIF87a", b"GIF89a") and len(d) >= 10:
        b, h = int.from_bytes(d[6:8], "little"), int.from_bytes(d[8:10], "little")
    elif d[:2] == b"\xff\xd8":
        i, b, h = 2, 0, 0
        while i + 9 <= len(d) and d[i] == 0xFF:
            if d[i + 1] == 0xFF:                       # Füllbyte
                i += 1
            elif 0xC0 <= d[i + 1] <= 0xCF and d[i + 1] not in (0xC4, 0xC8, 0xCC):      # Bildrahmen (SOF)
                h, b = int.from_bytes(d[i + 5:i + 7], "big"), int.from_bytes(d[i + 7:i + 9], "big")
                break
            else:
                i += 2 + int.from_bytes(d[i + 2:i + 4], "big")
    else:
        return None
    return (b, h) if b and h else None


def logo_img(src: str, alt: str, hoechst_b: int, hoechst_h: int) -> str:
    """Das Logo als <img> für Mails, eingepasst und nie vergrößert; `alt` schon maskiert. Breite und Höhe als ATTRIBUTE:
    Das klassische Outlook kennt max-width und max-height nicht und zeigte das Bild sonst in voller Pixelgröße."""
    logo = get_logo()
    masse = _bildmasse(logo[0]) if logo else None
    if masse:
        f = min(1.0, hoechst_b / masse[0], hoechst_h / masse[1])
        groesse = f'width="{max(1, round(masse[0] * f))}" height="{max(1, round(masse[1] * f))}"'
    else:
        groesse = f'height="{hoechst_h}"'
    return (f'<img src="{src}" alt="{alt}" {groesse} border="0" '
            f'style="max-width:{hoechst_b}px;max-height:{hoechst_h}px;vertical-align:middle">')


def has_logo() -> bool:
    return _LOGO_PATH.exists()


def delete_logo() -> None:
    _LOGO_PATH.unlink(missing_ok=True)
    _LOGO_TYPE_PATH.unlink(missing_ok=True)


def encrypt_payload(payload: dict) -> tuple[bytes, bytes]:
    """AES-256-GCM encrypt. Returns (nonce+ciphertext, raw_key_bytes)."""
    key   = os.urandom(32)
    nonce = os.urandom(12)
    ct    = AESGCM(key).encrypt(nonce, json.dumps(payload).encode(), None)
    return nonce + ct, key


def create_message(
    sender_email: str,
    sender_name: str,
    recipient_email: str,
    subject: str,
    payload: dict,
) -> tuple[str, str]:
    """Store portal message. Returns (token, key_b64url)."""
    _init()
    token   = uuid.uuid4().hex
    now     = datetime.now(timezone.utc)
    expires = now + timedelta(days=aufbewahrung_tage())
    blob, key_bytes = encrypt_payload(payload)
    (_BLOB_DIR / f"{token}.enc").write_bytes(blob)
    with _conn() as con:
        con.execute(
            "INSERT INTO portal_messages "
            "(token, sender_email, sender_name, recipient_email, subject, "
            " created_at, expires_at, read_at, replied_at, deleted) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (token, sender_email, sender_name, recipient_email, subject,
             now.isoformat(), expires.isoformat(), None, None, 0),
        )
    key_b64url = base64.urlsafe_b64encode(key_bytes).rstrip(b"=").decode()
    ereignis(token, "bereitgestellt")
    log.info("Portal message created: token=%s recipient=%s expires=%s",
             token, recipient_email, expires.date())
    return token, key_b64url


EREIGNISSE = {
    "bereitgestellt": "Zum Lesen bereitgelegt",
    "benachrichtigt": "Empfänger benachrichtigt",
    "benachrichtigung_fehler": "Benachrichtigung gescheitert",
    "code_angefordert": "Zugangscode angefordert",
    "code_richtig": "Zugangscode eingegeben",
    "code_falsch": "Code falsch eingegeben",
    "abgerufen": "Seite mit der Nachricht geöffnet",
    "gelesen": "Zum ersten Mal gelesen",
    "beantwortet": "Beantwortet",
    "antwort_fehler": "Versand der Antwort gescheitert",
    "antwort_im_postfach": "Antwort im Postfach des Absenders",
    "antwort_unbelegt": "Antwort im Postfach nicht gefunden",
    "ablauf_warnung": "Absender vor dem Ablauf gewarnt",
    "geloescht": "Gelöscht",
}


def ereignis(token: str, art: str, detail: str = "") -> None:
    """Ereignis festhalten. Wirft nie: Das Protokoll darf weder Zustellung noch Abruf aufhalten."""
    try:
        _init()
        with _conn() as con:
            con.execute("INSERT INTO portal_ereignisse (token, zeit, art, detail) VALUES (?,?,?,?)",
                        (token, datetime.now(timezone.utc).isoformat(), art, (detail or "")[:300]))
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Portal: Ereignis %s nicht festgehalten: %s", art, exc)


def verlauf(token: str) -> list[dict]:
    _init()
    with _conn() as con:
        return [{**dict(z), "text": EREIGNISSE.get(z["art"], z["art"])} for z in con.execute(
            "SELECT zeit, art, detail FROM portal_ereignisse WHERE token=? ORDER BY id", (token,))]


WARNUNG_TAGE = 3


def laeuft_ungelesen_ab() -> list[dict]:
    """Nicht abgerufene Nachrichten, die bald ablaufen und deren Absender noch nicht gewarnt ist. Bei kurzer
    Aufbewahrung erst in der zweiten Hälfte, sonst käme die Warnung mit der Nachricht."""
    jetzt, aus = datetime.now(timezone.utc), []
    for m in list_messages():
        if m["read_at"] or m.get("gewarnt_am"):
            continue
        ende, beginn = datetime.fromisoformat(m["expires_at"]), datetime.fromisoformat(m["created_at"])
        if ende - jetzt <= min(timedelta(days=WARNUNG_TAGE), (ende - beginn) / 2):
            aus.append(m)
    return aus


def gewarnt(token: str) -> None:
    with _conn() as con:
        con.execute("UPDATE portal_messages SET gewarnt_am=? WHERE token=?", (datetime.now(timezone.utc).isoformat(), token))
    ereignis(token, "ablauf_warnung")


def get_message(token: str) -> dict | None:
    _init()
    with _conn() as con:
        row = con.execute(
            "SELECT * FROM portal_messages WHERE token=? AND deleted=0", (token,)
        ).fetchone()
    return dict(row) if row else None


def get_blob(token: str) -> bytes | None:
    p = _BLOB_DIR / f"{token}.enc"
    return p.read_bytes() if p.exists() else None


def mark_read(token: str) -> bool:
    """Mark as read. Returns True only on FIRST read."""
    _init()
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        cur = con.execute(
            "UPDATE portal_messages SET read_at=? WHERE token=? AND read_at IS NULL AND deleted=0",
            (now, token),
        )
        first = cur.rowcount > 0
    return first


def add_reply(token: str, cipher: str) -> None:
    """Antwort-Historie speichern. cipher = base64(nonce+ct), clientseitig mit
    dem URL-Fragment-Schlüssel verschlüsselt — der Server kann sie nicht lesen."""
    _init()
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        con.execute(
            "INSERT INTO portal_replies (token, created_at, cipher) VALUES (?,?,?)",
            (token, now, cipher),
        )


def get_replies(token: str) -> list[dict]:
    _init()
    with _conn() as con:
        rows = con.execute(
            "SELECT created_at, cipher FROM portal_replies WHERE token=? ORDER BY id",
            (token,),
        ).fetchall()
    return [dict(r) for r in rows]


def mark_replied(token: str) -> None:
    _init()
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        con.execute(
            "UPDATE portal_messages SET replied_at=? WHERE token=? AND deleted=0",
            (now, token),
        )


# ── OTP (Zugangscode) ────────────────────────────────────────────────────────
# Bindet das Lesen an AKTUELLEN Postfachzugriff des Empfängers statt an
# einmaligen Link-Besitz (weitergeleitete Links / Browser-Historie nutzlos).
# Gleiches Modell wie Microsoft Purview OME.

OTP_VALIDITY_MIN   = 15    # Code-Gültigkeit
OTP_MAX_ATTEMPTS   = 5     # Fehlversuche pro Code
OTP_SEND_COOLDOWN  = 60    # Sekunden zwischen zwei Code-Anforderungen
OTP_MAX_JE_TAG     = 10    # Codes je Nachricht in 24 Stunden: Mit neuen Codes ließe sich sonst beliebig weiterraten
ACCESS_VALIDITY_H  = 24    # Gültigkeit der Freischaltung nach erfolgreichem OTP


def otp_grenze_erreicht(token: str) -> bool:
    """Wurden für diese Nachricht in den letzten 24 Stunden schon OTP_MAX_JE_TAG Codes angefordert?"""
    _init()
    seit = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    with _conn() as con:
        n = con.execute("SELECT COUNT(*) FROM portal_ereignisse WHERE token=? AND art='code_angefordert' AND zeit>=?",
                        (token, seit)).fetchone()[0]
    return n >= OTP_MAX_JE_TAG


def generate_otp(token: str) -> str | None:
    """Neuen 6-stelligen Code erzeugen. None = Cooldown aktiv."""
    _init()
    msg = get_message(token)
    if not msg:
        return None
    now = datetime.now(timezone.utc)
    sent_at = msg.get("otp_sent_at")
    if sent_at:
        try:
            prev = datetime.fromisoformat(sent_at)
            if prev.tzinfo is None:
                prev = prev.replace(tzinfo=timezone.utc)
            if (now - prev).total_seconds() < OTP_SEND_COOLDOWN:
                return None
        except ValueError:
            pass
    code = f"{secrets.randbelow(1000000):06d}"
    expires = now + timedelta(minutes=OTP_VALIDITY_MIN)
    with _conn() as con:
        con.execute(
            "UPDATE portal_messages SET otp_hash=?, otp_expires=?, otp_attempts=0, "
            "otp_sent_at=? WHERE token=? AND deleted=0",
            (hashlib.sha256(code.encode()).hexdigest(), expires.isoformat(),
             now.isoformat(), token),
        )
    return code


def otp_warten(token: str) -> int:
    """Sekunden, bis wieder ein Code angefordert werden kann (0 = sofort)."""
    _init()
    try:
        prev = datetime.fromisoformat((get_message(token) or {}).get("otp_sent_at") or "")
    except ValueError:
        return 0
    prev = prev if prev.tzinfo else prev.replace(tzinfo=timezone.utc)
    return max(0, min(OTP_SEND_COOLDOWN, int(OTP_SEND_COOLDOWN - (datetime.now(timezone.utc) - prev).total_seconds() + 0.999)))


def otp_stand(token: str) -> str:
    """„gueltig“ (ein gesendeter Code wartet auf Eingabe), „verbraucht“ (zu viele falsche Eingaben) oder „keiner“."""
    _init()
    msg = get_message(token) or {}
    try:
        ablauf = datetime.fromisoformat(msg.get("otp_expires") or "")
    except ValueError:
        return "keiner"
    ablauf = ablauf if ablauf.tzinfo else ablauf.replace(tzinfo=timezone.utc)
    if not msg.get("otp_hash") or datetime.now(timezone.utc) > ablauf:
        return "keiner"
    return "verbraucht" if int(msg.get("otp_attempts") or 0) >= OTP_MAX_ATTEMPTS else "gueltig"


def verify_otp(token: str, code: str) -> str | None:
    """Code prüfen. Bei Erfolg: Access-Token (24h gültig), sonst None.
    Der Code ist single-use — nach Erfolg wird otp_hash gelöscht."""
    _init()
    msg = get_message(token)
    if not msg or not msg.get("otp_hash"):
        return None
    now = datetime.now(timezone.utc)
    try:
        exp = datetime.fromisoformat(msg["otp_expires"])
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None
    if now > exp or int(msg.get("otp_attempts") or 0) >= OTP_MAX_ATTEMPTS:
        return None
    given = hashlib.sha256((code or "").strip().encode()).hexdigest()
    if not secrets.compare_digest(given, msg["otp_hash"]):
        with _conn() as con:
            con.execute(
                "UPDATE portal_messages SET otp_attempts=otp_attempts+1 "
                "WHERE token=? AND deleted=0", (token,),
            )
        return None
    access = secrets.token_hex(16)
    access_exp = now + timedelta(hours=ACCESS_VALIDITY_H)
    with _conn() as con:
        con.execute(
            "UPDATE portal_messages SET access_token=?, access_expires=?, otp_hash=NULL "
            "WHERE token=? AND deleted=0",
            (access, access_exp.isoformat(), token),
        )
    return access


def check_access(token: str, access: str) -> bool:
    """True, wenn das Access-Token gültig und nicht abgelaufen ist."""
    _init()
    msg = get_message(token)
    if not msg or not msg.get("access_token") or not access:
        return False
    if not secrets.compare_digest(access, msg["access_token"]):
        return False
    try:
        exp = datetime.fromisoformat(msg["access_expires"])
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return False
    return datetime.now(timezone.utc) <= exp


def list_messages(include_expired: bool = False, beendete: bool = False) -> list[dict]:
    """Alle nicht gelöschten Portal-Nachrichten, neueste zuerst. `beendete`: auch abgelaufene und widerrufene."""
    _init()
    with _conn() as con:
        rows = con.execute("SELECT * FROM portal_messages " + ("" if beendete else "WHERE deleted=0 ")
                           + "ORDER BY created_at DESC").fetchall()
    msgs = [dict(r) for r in rows]
    if not include_expired and not beendete:
        msgs = [m for m in msgs if not is_expired(m)]
    return msgs


def delete_message(token: str, grund: str = "widerrufen") -> bool:
    """Nachricht widerrufen: Blob löschen, Eintrag als gelöscht markieren. Eine Antwort, deren Ablage im Postfach
    noch nicht belegt ist, bleibt davon unberührt (portal_zustellung)."""
    _init()
    with _conn() as con:
        cur = con.execute(
            "UPDATE portal_messages SET deleted=1, geloescht_am=? WHERE token=? AND deleted=0",
            (datetime.now(timezone.utc).isoformat(), token)
        )
        found = cur.rowcount > 0
        con.execute("DELETE FROM portal_replies WHERE token=?", (token,))
    (_BLOB_DIR / f"{token}.enc").unlink(missing_ok=True)
    if found:
        ereignis(token, "geloescht", grund)
        log.info("Portal message revoked: token=%s", token)
    return found


def cleanup_expired() -> int:
    _init()
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        tokens = [r[0] for r in con.execute(
            "SELECT token FROM portal_messages WHERE expires_at < ? AND deleted=0", (now,)
        ).fetchall()]
        for t in tokens:
            (_BLOB_DIR / f"{t}.enc").unlink(missing_ok=True)
        if tokens:
            ph = ",".join("?" * len(tokens))
            con.execute(f"UPDATE portal_messages SET deleted=1, geloescht_am=? WHERE token IN ({ph})", (now, *tokens))
            con.execute(f"DELETE FROM portal_replies WHERE token IN ({ph})", tokens)
    for t in tokens:
        ereignis(t, "geloescht", "Frist abgelaufen")
    _kopfdaten_loeschen()
    if tokens:
        log.info("Portal cleanup: %d expired messages removed", len(tokens))
    return len(tokens)


def _kopfdaten_loeschen() -> None:
    """Adressen, Betreff und Verlauf beendeter Nachrichten nach der Frist des Mailprotokolls löschen (NACHWEIS_RETENTION_DAYS).
    Ist eine Antwort noch nicht belegt zugestellt, bleiben sie."""
    tage = fristen.tage("NACHWEIS_RETENTION_DAYS")
    grenze = (datetime.now(timezone.utc) - timedelta(days=tage)).isoformat()
    with _conn() as con:
        offen = "1=0"
        if con.execute("SELECT 1 FROM sqlite_master WHERE name='portal_auftraege'").fetchone():
            offen = "token IN (SELECT token FROM portal_auftraege)"
        weg = [r[0] for r in con.execute(
            f"SELECT token FROM portal_messages WHERE deleted=1 AND COALESCE(geloescht_am, expires_at) < ? AND NOT ({offen})",
            (grenze,))]
        for t in weg:
            con.execute("DELETE FROM portal_messages WHERE token=?", (t,))
            con.execute("DELETE FROM portal_ereignisse WHERE token=?", (t,))
    if weg:
        log.info("Portal: Kopfdaten von %d beendeten Nachricht(en) gelöscht (älter als %d Tage)", len(weg), tage)


def is_expired(msg: dict) -> bool:
    exp = datetime.fromisoformat(msg["expires_at"])
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) > exp
