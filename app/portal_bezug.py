"""Erkennt die Rückantwort auf eine Portal-Antwort, damit sie nie ungeschützt hinausgeht.

Antwortet ein Empfänger im Portal, schickt das Gateway die Antwort an den Absender. Schreibt der zurück, etwa am Handy
ohne Add-in, gäbe es sonst kein Zeichen, dass die Unterhaltung geschützt ist. Deshalb trägt die Mail des Gateways eine
eigene Message-ID, die jedes Mailprogramm in `In-Reply-To` oder `References` zurückgibt:

    <pa-{Zufall}-{Siegel}@domäne>      Siegel = HMAC über Zufall und Adresse des Portal-Empfängers

Geschützt wird nur, was an genau diesen Empfänger geht. Eine Weiterleitung an jemand anderen passt nicht zum Siegel, eine
erfundene Kennung auch nicht. Den Betreff liest hier niemand.

Übernimmt Exchange die Message-ID beim Versand über Graph nicht, merkt sich das Gateway die tatsächliche, sobald es die
Mail im Postfach nachgelesen hat (`merken`).
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import secure_io

log = logging.getLogger(__name__)

_KENNUNG_RE = re.compile(r"<pa-([0-9a-f]{16})-([0-9a-f]{32})@[^<>\s]+>")
_MID_RE = re.compile(r"<[^<>\s]+>")
MERKEN_TAGE = 400
_sperre = threading.Lock()


def _datei() -> Path:
    return Path(config.DATA_DIR) / "portal_bezug.bin"


def _geheim() -> bytes:
    """32 Zufallsbytes, beim ersten Gebrauch angelegt. Im Backup enthalten, sonst gälten alte Kennungen danach nicht mehr."""
    with _sperre:
        p = _datei()
        if not p.exists():
            secure_io.write_secret_bytes(p, secrets.token_bytes(32))
        return p.read_bytes()


def _siegel(zufall: str, empfaenger: str) -> str:
    return hmac.new(_geheim(), f"{zufall}|{empfaenger.strip().lower()}".encode(), hashlib.sha256).hexdigest()[:32]


def kennung(empfaenger: str, domaene: str) -> str:
    """Message-ID für die Mail, die die Portal-Antwort von `empfaenger` überbringt."""
    zufall = secrets.token_hex(8)
    return f"<pa-{zufall}-{_siegel(zufall, empfaenger)}@{domaene}>"


def _abdruck(mid: str, empfaenger: str) -> str:
    return hashlib.sha256(f"{mid.strip()}|{empfaenger.strip().lower()}".encode()).hexdigest()


def _db():
    import portal_store
    portal_store._init()
    with portal_store._conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS portal_bezuege (abdruck TEXT PRIMARY KEY, seit TEXT NOT NULL)")
    return portal_store._conn()


def merken(mid: str, empfaenger: str) -> None:
    """Die Message-ID, unter der die Mail wirklich im Postfach liegt. Eigene Kennungen brauchen das nicht."""
    mid = (mid or "").strip()
    if not mid or _gilt(mid, empfaenger):
        return
    jetzt = datetime.now(timezone.utc)
    with _db() as c:
        c.execute("DELETE FROM portal_bezuege WHERE seit < ?", ((jetzt - timedelta(days=MERKEN_TAGE)).isoformat(),))
        c.execute("INSERT OR REPLACE INTO portal_bezuege (abdruck, seit) VALUES (?,?)", (_abdruck(mid, empfaenger), jetzt.isoformat()))
    log.info("Portal: Antwort liegt unter einer anderen Message-ID im Postfach, gemerkt")


def _gilt(mid: str, empfaenger: str) -> bool:
    m = _KENNUNG_RE.fullmatch(mid)
    return bool(m) and hmac.compare_digest(m.group(2), _siegel(m.group(1), empfaenger))


def _bezuege(msg) -> set[str]:
    return set(_MID_RE.findall(" ".join(str(msg.get(k) or "") for k in ("In-Reply-To", "References"))))


def sieht_so_aus(msg) -> bool:
    """Nennt die Mail eine Kennung dieser Bauart? Nur für den Fall, dass sich das Siegel gerade nicht prüfen lässt."""
    return any(_KENNUNG_RE.fullmatch(m) for m in _bezuege(msg))


def ist_rueckantwort(msg, empfaenger) -> bool:
    """Antwortet diese Mail auf eine Portal-Antwort, und geht sie an deren Verfasser?"""
    mids = _bezuege(msg)
    ziele = {a.strip().lower() for a in empfaenger if a and a.strip()}
    if not mids or not ziele:
        return False
    if any(_gilt(m, z) for m in mids if m.startswith("<pa-") for z in ziele):
        return True
    import portal_store
    if not portal_store._DB_PATH.exists():
        return False
    abdruecke = [_abdruck(m, z) for m in mids for z in ziele][:900]
    with _db() as c:
        return c.execute(f"SELECT 1 FROM portal_bezuege WHERE abdruck IN ({','.join('?' * len(abdruecke))}) LIMIT 1",
                         abdruecke).fetchone() is not None
