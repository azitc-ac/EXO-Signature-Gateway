"""Maintenance-mode mail queue.

When MAINTENANCE_MODE is enabled, outbound mails are held here instead of
being delivered.  Each held mail is persisted to disk so it survives a
container restart.
"""
import texte
import base64
import email as _email_mod
import email.header
import json
import logging
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import mail_processor
import config
import secure_io
import probelauf

log = logging.getLogger(__name__)

_HELD_DIR = Path(config.DATA_DIR) / "held_mails"
# Die Warteschlange ist bei Wartungsmodus, Zustellfehler und Verdacht die EINZIGE Kopie der Mail:
# Sie verwirft nie die älteste. Über der Warnschwelle meldet sie (ERROR, Zähler im Tagesbericht);
# an der harten Grenze (Platten-Schutz) lehnt sie das Zurückhalten ab — der Aufrufer fängt das ab,
# statt dass still eine ältere Mail verschwindet.
_WARNSCHWELLE = 100
_HARTE_GRENZE = 2000
_MIN_FREI_BYTES = 1024 ** 3        # unter 1 GiB freiem Platz nimmt das Gateway nichts mehr an


class WarteschlangeVoll(RuntimeError):
    """Die Warteschlange hat die harte Grenze erreicht; die Mail wurde NICHT zurückgehalten."""

# ── Auto-Retry-Kadenz für „delivery_failed"-Mails ─────────────────────────────
# An Exchanges Queue-Retry angelehnt (Transport service auf Mailbox-Servern,
# Standardwerte, learn.microsoft.com „Message retry, resubmit, and expiration
# intervals"):
#   Glitch:    4 Versuche im Abstand von  1 min  (QueueGlitchRetryCount/-Interval)
#   Transient: 6 Versuche im Abstand von  5 min  (TransientFailureRetryCount/-Interval)
#   danach:    alle 15 min                        (MessageRetryInterval)
#   Aufgabe:   nach 2 Tagen                       (MessageExpirationTimeout)
# Unterschied zu Exchange: bei „Aufgabe" wird NICHT zugestellt und NICHT gelöscht
# (das ist der Sinn des Fallnetzes) — es werden nur die automatischen Versuche
# eingestellt und die Mail bleibt zur manuellen Zustellung sichtbar liegen.
_GLITCH_ANZAHL = 4
_GLITCH_ABSTAND_S = 60
_TRANSIENT_ANZAHL = 6
_TRANSIENT_ABSTAND_S = 5 * 60
_STEADY_ABSTAND_S = 15 * 60
_AUFGABE_NACH_S = 2 * 24 * 60 * 60


def _abstand_fuer(versuche: int) -> int:
    """Sekunden bis zum nächsten Versuch nach `versuche` bereits erfolgten Retries."""
    if versuche < _GLITCH_ANZAHL:
        return _GLITCH_ABSTAND_S
    if versuche < _GLITCH_ANZAHL + _TRANSIENT_ANZAHL:
        return _TRANSIENT_ABSTAND_S
    return _STEADY_ABSTAND_S


# ── Entdoppelung ──────────────────────────────────────────────────────────────
# Gibt die einliefernde Stelle (Exchange, ein vorgelagertes Gateway) auf, bevor
# das Gateway geantwortet hat, liefert sie dieselbe Nachricht erneut ein. Lag die
# erste Fassung da schon hier, entstand je Versuch eine Kopie, und jede wurde
# später nachgestellt (etwa mehrere Kopien nach einer Exchange-Störung).
# Schlüssel je Empfänger: Message-ID + Date + Empfänger. Date gehört dazu, weil
# manche Geräte jede Nachricht mit derselben Message-ID schreiben — eine erneute
# Einlieferung trägt dagegen denselben Date-Kopf. Ohne Message-ID oder Date keine
# Entdoppelung (im Zweifel zustellen, nie verwerfen).
# Nur im Speicher: Ein Neustart vergisst das Fenster, dann gilt das Verhalten von
# vorher (Kopie wird nachgestellt), es geht nichts verloren.
_ZUGESTELLT_FENSTER_S = _AUFGABE_NACH_S
_ZUGESTELLT_MAX = 20000
_zugestellt: dict[tuple[str, str, str], float] = {}
_zugestellt_lock = threading.Lock()


def _kennung(raw_bytes: bytes) -> tuple[str, str] | None:
    """(Message-ID, Date) aus dem Kopf, oder None, wenn eines fehlt."""
    try:
        kopf = raw_bytes.split(b"\r\n\r\n", 1)[0].split(b"\n\n", 1)[0]
        m = _email_mod.message_from_bytes(kopf + b"\r\n\r\n")
        mid = (m.get("Message-ID") or "").strip()
        datum = " ".join((m.get("Date") or "").split())
    except Exception:
        return None
    return (mid, datum) if mid and datum else None


def _bereits_zugestellt(kennung: tuple[str, str], empfaenger: str, jetzt: float) -> bool:
    t = _zugestellt.get((*kennung, empfaenger.strip().lower()))
    return t is not None and jetzt - t < _ZUGESTELLT_FENSTER_S


def merke_zugestellt(raw_bytes: bytes, empfaenger: list[str]) -> int:
    """Nach einer erfolgreichen Zustellung: merken und gleiche Kopien, die noch
    wegen eines Zustellfehlers warten, für diese Empfänger austragen.
    Gibt die Zahl der ausgetragenen Empfänger zurück."""
    kennung = _kennung(raw_bytes)
    if not kennung or not empfaenger:
        return 0
    jetzt = time.monotonic()
    klein = {e.strip().lower() for e in empfaenger}
    with _zugestellt_lock:
        for e in klein:
            _zugestellt[(*kennung, e)] = jetzt
        if len(_zugestellt) > _ZUGESTELLT_MAX:
            for k in sorted(_zugestellt, key=_zugestellt.get)[:len(_zugestellt) - _ZUGESTELLT_MAX]:
                del _zugestellt[k]
    _ensure_dir()
    ausgetragen = 0
    for p in _HELD_DIR.glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("reason") != "delivery_failed":
                continue
            if _kennung(base64.b64decode(d["raw_mime_b64"])) != kennung:
                continue
        except Exception:
            continue
        rest = [a for a in d["to_addrs"] if a.strip().lower() not in klein]
        weg = len(d["to_addrs"]) - len(rest)
        if not weg:
            continue
        ausgetragen += weg
        if rest:
            d["to_addrs"] = rest
            secure_io.write_secret_json(p, d)
        else:
            zustellung_protokollieren(d["id"])       # danach ist die Kopie weg, und niemand kann es nachtragen
            p.unlink(missing_ok=True)
        log.info("held_mails: %s — %d Empfänger inzwischen zugestellt, Kopie %s "
                 "(Message-ID %s)", d["id"], weg,
                 "gekürzt" if rest else "entfernt", kennung[0])
    return ausgetragen


def _schon_erfasst(raw_bytes: bytes, recipients: list[str]) -> tuple[list[str], str]:
    """Empfänger, die noch eingereiht werden müssen, und die Kennung einer schon
    wartenden Kopie (für die Rückgabe, wenn keiner übrig bleibt)."""
    kennung = _kennung(raw_bytes)
    if not kennung:
        return list(recipients), ""
    jetzt = time.monotonic()
    with _zugestellt_lock:
        offen = [r for r in recipients if not _bereits_zugestellt(kennung, r, jetzt)]
    vorhanden = ""
    _ensure_dir()
    for p in _HELD_DIR.glob("*.json"):
        if not offen:
            break
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if (d.get("reason") != "delivery_failed"
                    or _kennung(base64.b64decode(d["raw_mime_b64"])) != kennung):
                continue
        except Exception:
            continue
        wartend = {a.strip().lower() for a in d["to_addrs"]}
        if any(r.strip().lower() in wartend for r in offen):
            vorhanden = d["id"]
            offen = [r for r in offen if r.strip().lower() not in wartend]
    return offen, vorhanden


def _ensure_dir() -> None:
    _HELD_DIR.mkdir(parents=True, exist_ok=True)


@probelauf.ohne_wirkung("")
def hold(sender: str, recipients: list[str], raw_bytes: bytes,
         processed_msg: "_email_mod.message.Message | None" = None,
         reason: str = "maintenance", verschluesselung_verlangt: bool = False) -> str:
    """Mail in die Warteschlange legen (Einzelheiten: `_hold`) und für die
    Empfänger-Bilanz (`bilanz.py`) als „zurückgehalten“ mit Grund eintragen."""
    mail_id = _hold(sender, recipients, raw_bytes, processed_msg, reason, verschluesselung_verlangt)
    import bilanz
    bilanz.eintragen(recipients, bilanz.ZURUECKGEHALTEN, reason)
    return mail_id


_VOLL_CACHE_S = 5.0


def _uhr() -> float:
    return time.monotonic()


_voll_cache: tuple[float, str | None] | None = None


def voll_grund_gemerkt() -> str | None:
    """`voll_grund()` für den heißen Pfad (jede angenommene Mail): höchstens alle 5 s neu gemessen.
    Gemessen: 3,3 ms je Aufruf bei 2000 Dateien (Verzeichnisdurchlauf), über der Grenze von 1 ms."""
    global _voll_cache
    jetzt = _uhr()
    if _voll_cache is not None and jetzt - _voll_cache[0] < _VOLL_CACHE_S:
        return _voll_cache[1]
    grund = voll_grund()
    _voll_cache = (jetzt, grund)
    return grund


def voll_grund() -> str | None:
    """Warum die Warteschlange nichts mehr aufnimmt (Anzahl an der harten Grenze, Platz knapp) — sonst
    None. Das Gateway antwortet dann im SMTP-Dialog mit 451, BEVOR es die Mail annimmt: Exchange bzw.
    der Absender stellt sie später erneut zu, nichts geht verloren und nichts unbearbeitet hinaus."""
    import shutil
    _ensure_dir()
    anzahl = sum(1 for _ in _HELD_DIR.glob("*.json"))
    if anzahl >= _HARTE_GRENZE:
        return f"{anzahl} Mails in der Warteschlange (Grenze {_HARTE_GRENZE})"
    try:
        frei = shutil.disk_usage(_HELD_DIR).free
    except OSError:
        return None
    if frei < _MIN_FREI_BYTES:
        return f"nur noch {frei // (1024 * 1024)} MB Speicherplatz frei"
    return None


def _hold(sender: str, recipients: list[str], raw_bytes: bytes,
          processed_msg: "_email_mod.message.Message | None" = None,
          reason: str = "maintenance", verschluesselung_verlangt: bool = False) -> str:
    """Store a mail in the held queue. Returns the new mail ID.

    reason: "maintenance" (Wartungsmodus) oder "delivery_failed" (Zustellung nach
    Verarbeitung/Entschlüsselung endgültig gescheitert — Fallnetz gegen Verlust).
    """
    _ensure_dir()

    if reason == "delivery_failed":
        offen, vorhanden = _schon_erfasst(raw_bytes, list(recipients))
        if len(offen) < len(recipients):
            log.info("held_mails: erneute Einlieferung (Message-ID %s) — %d von %s "
                     "bereits zugestellt oder schon in der Warteschlange%s",
                     (_kennung(raw_bytes) or ("?",))[0], len(recipients) - len(offen),
                     texte.zahl(len(recipients), "Empfänger", "Empfängern"),
                     f" ({vorhanden})" if vorhanden else "")
        if not offen:
            return vorhanden or "bereits-zugestellt"
        recipients = offen

    # Nie die älteste verwerfen (sie kann die einzige Kopie sein): melden, an der harten Grenze ablehnen.
    anzahl = sum(1 for _ in _HELD_DIR.glob("*.json"))
    voll = voll_grund()
    if voll:
        import stats
        stats.increment("held_voll")
        global _voll_cache
        _voll_cache = None
        log.error("held_mails: Warteschlange voll (%s) — Mail von %s NICHT zurückgehalten", voll, sender)
        raise WarteschlangeVoll(voll)
    if anzahl >= _WARNSCHWELLE:
        import stats
        stats.increment("held_ueber_schwelle")
        log.error("held_mails: %d Mails in der Warteschlange (Warnschwelle %d) — bitte prüfen und "
                  "freigeben oder löschen", anzahl + 1, _WARNSCHWELLE)

    mail_id = uuid.uuid4().hex

    # Extract HTML preview from the pre-S/MIME processed message.
    html_preview: str = ""
    src = processed_msg or _email_mod.message_from_bytes(raw_bytes)
    try:
        html_preview = mail_processor.extract_html(src) or ""
        # Die Vorschau zeigt der Browser — cid: kennt er nicht (Logo der Signatur).
        html_preview, _ = mail_processor.cid_als_data(
            html_preview, mail_processor.eingebettete_bilder(src))
    except Exception as exc:
        log.debug("held_mails: html extract failed: %s", exc)

    subject = (src.get("Subject") or "").strip()
    try:
        from email.header import decode_header as _dh
        parts = _dh(subject)
        subject = "".join(
            (b.decode(enc or "utf-8") if isinstance(b, bytes) else b)
            for b, enc in parts
        )
    except Exception:
        pass

    now = datetime.now(timezone.utc)
    entry = {
        "id": mail_id,
        "timestamp": now.isoformat(),
        "reason": reason,
        "from_addr": sender,
        "to_addrs": list(recipients),
        "subject": subject,
        "html_preview": html_preview,
        "raw_mime_b64": base64.b64encode(raw_bytes).decode(),
    }
    if verschluesselung_verlangt:
        entry["verschluesselung_verlangt"] = True
    # Interne Kennung der Mail: Die spätere Zustellung trägt sich unter derselben in den Zustellnachweis ein.
    import mail_trace
    if mail_trace.lang():
        entry["kennung"] = mail_trace.lang()
    # Eigene Absenderadresse von außen: gilt auch bei der späteren Zustellung (reinject legt ab, statt zu senden).
    import absender_echt
    if absender_echt.von_aussen.get():
        entry["von_aussen"] = True
    if absender_echt.aus_exchange.get():
        entry["aus_exchange"] = True
    # Nur der Zustellfehler-Grund bekommt einen Auto-Retry-Zeitplan; Wartungsmodus-
    # Mails werden bewusst manuell freigegeben.
    if reason == "delivery_failed":
        entry["attempts"] = 0
        entry["first_failed"] = now.isoformat()
        entry["next_retry"] = (now + timedelta(seconds=_abstand_fuer(0))).isoformat()
        entry["retry_exhausted"] = False
    # Mailinhalt: 600 und Ordner 700 (secure_io), nicht die Rechte der umask
    # (sonst 644 in einem Ordner mit 755, nur durch data/ (700) geschützt).
    secure_io.write_secret_json(_HELD_DIR / f"{mail_id}.json", entry)
    log.info("held_mails: stored %s (from=%s, to=%s, subject=%r)",
             mail_id, sender, recipients, subject)
    import zustellnachweis
    zustellnachweis.eintragen(list(recipients), "warteschlange", "aufgeschoben",
                              antwort=_NACHWEIS_GRUND.get(reason, reason))
    return mail_id


# Wortlaut im Zustellnachweis je Grund des Zurückhaltens.
_NACHWEIS_GRUND = {
    "delivery_failed": "Zustellung gescheitert, das Gateway versucht es selbst erneut",
    "zustellstatus_unklar": "Zustellstatus unklar, wartet auf Freigabe",
    "maintenance": "Wartungsmodus, wartet auf Freigabe",
    "ruecklauf": "Rücklauf erkannt, wartet auf Freigabe",
    "schleife_vermutet": "Schleife vermutet, wartet auf Freigabe",
    "bilanz_luecke": "Empfänger ohne Ergebnis, wartet auf Freigabe",
    "absender_unbestaetigt": "Absender nicht bestätigt, wartet auf Freigabe",
}


def fuers_protokoll(mail_id: str) -> str:
    """„von → an“ einer wartenden Mail für das Änderungsprotokoll, sonst die Kennung."""
    try:
        d = json.loads((_HELD_DIR / f"{mail_id}.json").read_text(encoding="utf-8"))
        return f"{d.get('from_addr') or '?'} → {', '.join((d.get('to_addrs') or [])[:5])}"
    except Exception:                                       # noqa: BLE001
        return mail_id


def list_all() -> list[dict]:
    """Return metadata for all held mails, newest first."""
    _ensure_dir()
    result = []
    for p in sorted(_HELD_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            result.append({
                "id":         d["id"],
                "timestamp":  d["timestamp"],
                "reason":     d.get("reason", "maintenance"),
                "from_addr":  d["from_addr"],
                "to_addrs":   d["to_addrs"],
                "subject":    d["subject"],
                "has_preview": bool(d.get("html_preview")),
                "aufgegeben": bool(d.get("retry_exhausted")),
                "gesperrt":   bool(d.get("verschluesselung_verlangt")),
                "neu_verarbeiten": bool(d.get("verschluesselung_verlangt"))
                                   and d.get("reason") != "schleife_vermutet",
                "versuche":   int(d.get("attempts") or 0),
            })
        except Exception as exc:
            log.warning("held_mails: could not read %s: %s", p.name, exc)
    return result


def get_preview_html(mail_id: str) -> str | None:
    """Return the HTML preview for a held mail, or None if not found."""
    p = _HELD_DIR / f"{mail_id}.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("html_preview"):
            return d["html_preview"]
        import html
        text = mail_processor.extract_text(_email_mod.message_from_bytes(base64.b64decode(d.get("raw_mime_b64") or ""))) or ""
        return f'<pre style="white-space:pre-wrap;font-family:inherit">{html.escape(text)}</pre>' if text.strip() else ""
    except Exception:
        return None


def freigabe_sperre(mail_id: str) -> str | None:
    """Grund, warum die Freigabe gesperrt ist — sonst None. Eine Mail, die unverarbeitet zurückgehalten
    wurde und Verschlüsselung verlangte, ginge bei der Freigabe im Klartext hinaus (die Freigabe schickt
    den gespeicherten Inhalt unverändert): nie. Löschen oder vom Absender neu senden lassen."""
    p = _HELD_DIR / f"{mail_id}.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if d.get("verschluesselung_verlangt"):
        if d.get("reason") == "schleife_vermutet":
            return ("Die Mail verlangte Verschlüsselung und wurde wegen vermuteter Schleife zurückgehalten. "
                    "Eine Freigabe würde sie im Klartext senden, eine erneute Verarbeitung die Schleife "
                    "wieder anlaufen lassen — beides tut das Gateway nicht. Nur Löschen ist möglich; der "
                    "Absender sendet neu.")
        return ("Die Mail verlangte Verschlüsselung und liegt unverarbeitet hier. Eine Freigabe würde sie "
                "im Klartext senden — das tut das Gateway nie. Wähle „Neu verarbeiten“ (Verschlüsselung, "
                "E-Mail-Portal und Meldung wie beim ersten Mal) oder lösche sie.")
    return None


def _eintrag(mail_id: str) -> dict:
    try:
        return json.loads((_HELD_DIR / f"{mail_id}.json").read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        return {}


def grund(mail_id: str) -> str:
    return str(_eintrag(mail_id).get("reason") or "")


def zustellen(mail_id: str) -> object:
    """Den gespeicherten Inhalt zustellen, mit der Einstufung, die beim Zurückhalten galt. EIN Weg für die Freigabe
    von Hand und die Wiederholung im Takt. Wirft wie reinject.send, wenn es nicht gelingt."""
    import absender_echt
    import gesendete_kopie
    import graph_reinject
    import reinject
    von, an, roh = get_raw(mail_id) or ("", [], b"")
    graph_reinject.versand_vergessen(roh, an)
    eintrag = _eintrag(mail_id)
    import zustellnachweis
    with absender_echt.gilt(absender_echt.von_aussen, bool(eintrag.get("von_aussen"))), \
            absender_echt.gilt(absender_echt.aus_exchange, bool(eintrag.get("aus_exchange"))), \
            zustellnachweis.fuer_mail(str(eintrag.get("kennung") or "")):
        return gesendete_kopie.senden(lambda: reinject.send(von, an, roh, queue_on_failure=False))


async def unbestaetigte_freigeben(mail_id: str) -> str:
    """Freigabe einer Mail mit nicht bestätigtem Absender: Sie läuft den Weg eingehender Post (S/MIME prüfen und
    abnehmen, ablegen) — ohne erneut angehalten zu werden. Gibt die SMTP-Antwort des Handlers zurück."""
    import absender_echt
    with absender_echt.gilt(absender_echt.freigegeben, True):
        return await neu_verarbeiten(mail_id)


def neu_verarbeiten_erlaubt(mail_id: str) -> bool:
    """„Neu verarbeiten“ gibt es für unverarbeitet zurückgehaltene Mails mit verlangter Verschlüsselung —
    nicht bei vermuteter Schleife (sie liefe wieder an)."""
    try:
        d = json.loads((_HELD_DIR / f"{mail_id}.json").read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(d.get("verschluesselung_verlangt")) and d.get("reason") != "schleife_vermutet"


class _NeuSitzung:
    """Sitzung ohne Verbindung für die erneute Verarbeitung im Prozess (wie das Notbetrieb-Webmail):
    kein peer, nicht angemeldet; `notbetrieb_intern` lässt den Handler sie ohne Quell-IP zu."""
    notbetrieb_intern = True
    peer = None
    ssl = None
    authenticated = False
    auth_data = None


class _NeuUmschlag:
    def __init__(self, von: str, an: list, inhalt: bytes):
        self.mail_from, self.rcpt_tos, self.content = von, list(an), inhalt


async def neu_verarbeiten(mail_id: str) -> str:
    """Die gespeicherte Originalmail läuft noch einmal durch den normalen Handler — mit Verschlüsselung,
    Portal und Meldung wie beim ersten Mal, samt Empfänger-Bilanz. Gibt die SMTP-Antwort des Handlers
    zurück; bei „2…“ ist die Mail erledigt und wird aus der Warteschlange genommen."""
    roh = get_raw(mail_id)
    if roh is None:
        raise KeyError(mail_id)
    von, an, inhalt = roh
    import handler
    antwort = await handler.SignatureHandler().handle_DATA(None, _NeuSitzung(), _NeuUmschlag(von, an, inhalt))
    if str(antwort).startswith("2"):
        delete(mail_id)
    return str(antwort)


def get_raw(mail_id: str) -> tuple[str, list[str], bytes] | None:
    """Return (from_addr, to_addrs, raw_bytes) for release, or None."""
    p = _HELD_DIR / f"{mail_id}.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d["from_addr"], d["to_addrs"], base64.b64decode(d["raw_mime_b64"])
    except Exception:
        return None


def delete(mail_id: str) -> bool:
    """Delete a held mail. Returns True if it existed."""
    p = _HELD_DIR / f"{mail_id}.json"
    if p.exists():
        p.unlink(missing_ok=True)
        log.info("held_mails: deleted %s", mail_id)
        return True
    return False


def zustellung_protokollieren(mail_id: str) -> None:
    """Eine Mail aus dem Fallnetz (Zustellfehler) ist jetzt zugestellt: im Mail-Protokoll die Zeile
    `verzoegert_zugestellt` nachtragen, damit der frühere „Zustellfehler“ derselben Mail nicht als offen stehen
    bleibt. Vor dem Löschen aufrufen; ist die Kopie schon ausgetragen, steht die Zeile bereits da. Andere Gründe (Wartung, Schleife …) sind keine Zustellfehler: nichts."""
    p = _HELD_DIR / f"{mail_id}.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("reason") not in ("delivery_failed", "zustellstatus_unklar"):
            return
        import mail_audit
        msg = _email_mod.message_from_bytes(base64.b64decode(d["raw_mime_b64"]))
        betreff = str(_email_mod.header.make_header(_email_mod.header.decode_header(msg.get("Subject", "") or "")))
        versuche = int(d.get("attempts") or 0)
        mail_audit.log_event(
            sender=d.get("from_addr", ""), recipients=list(d.get("to_addrs") or []), subject=betreff,
            message_id=(msg.get("Message-ID") or "").strip(), action="verzoegert_zugestellt",
            error=f"nach Zustellfehler zugestellt (Versuche bis dahin: {versuche})",
            kennung=d.get("kennung") or None)
    except FileNotFoundError:
        return
    except Exception as exc:                                    # noqa: BLE001
        log.warning("held_mails: Protokollzeile zur nachgestellten Mail %s fehlgeschlagen: %s", mail_id, exc)


def due_for_retry(now: "datetime | None" = None) -> list[str]:
    """IDs der „delivery_failed"-Mails, die für einen erneuten Zustellversuch fällig
    sind: nicht aufgegeben und deren geplanter Zeitpunkt erreicht ist."""
    _ensure_dir()
    now = now or datetime.now(timezone.utc)
    faellig: list[str] = []
    for p in _HELD_DIR.glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if d.get("reason") != "delivery_failed" or d.get("retry_exhausted"):
            continue
        nr = d.get("next_retry")
        if not nr:
            faellig.append(d["id"])
            continue
        try:
            if datetime.fromisoformat(nr) <= now:
                faellig.append(d["id"])
        except Exception:
            faellig.append(d["id"])
    return faellig


def nach_teilzustellung_kuerzen(mail_id: str, fehler: Exception) -> bool:
    """Nach einem Versuch, der nur für einen Teil der Empfänger scheiterte (Teilablehnung): die Mail
    behält nur die offenen Empfänger. Sonst belieferte der nächste Versuch (Wiederholung oder Freigabe)
    die schon zugestellten ein zweites Mal. True, wenn gekürzt wurde."""
    offen = getattr(fehler, "offen", None)
    p = _HELD_DIR / f"{mail_id}.json"
    if not offen or not p.exists():
        return False
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        bisher = list(d.get("to_addrs") or [])
        rest = [r for r in bisher if r.strip().lower() in {o.strip().lower() for o in offen}]
        if not rest or len(rest) >= len(bisher):
            return False
        d["to_addrs"] = rest
        secure_io.write_secret_json(p, d)
        log.info("held_mails: %s nach Teilzustellung auf %d von %d Empfängern gekürzt", mail_id,
                 len(rest), len(bisher))
        return True
    except Exception as exc:                                    # noqa: BLE001
        log.error("held_mails: Kürzen nach Teilzustellung (%s) fehlgeschlagen: %s", mail_id, exc)
        return False


def mark_retry_failed(mail_id: str, now: "datetime | None" = None) -> dict:
    """Nach einem gescheiterten Auto-Versuch: Zähler hoch, nächsten Versuch planen.
    Nach Ablauf der Frist (2 Tage) wird aufgegeben — NICHT gelöscht, die Mail bleibt
    zur manuellen Zustellung liegen. Gibt {attempts, retry_exhausted} zurück."""
    p = _HELD_DIR / f"{mail_id}.json"
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    now = now or datetime.now(timezone.utc)
    versuche = int(d.get("attempts", 0)) + 1
    d["attempts"] = versuche
    first = d.get("first_failed") or d.get("timestamp")
    try:
        verstrichen = (now - datetime.fromisoformat(first)).total_seconds()
    except Exception:
        verstrichen = 0.0
    if verstrichen >= _AUFGABE_NACH_S:
        d["retry_exhausted"] = True
        d.pop("next_retry", None)
    else:
        d["next_retry"] = (now + timedelta(seconds=_abstand_fuer(versuche))).isoformat()
    secure_io.write_secret_json(p, d)
    return {"attempts": versuche, "retry_exhausted": bool(d.get("retry_exhausted"))}


def zustellfehler_stand() -> dict:
    """Zustellfehler getrennt nach „wird noch automatisch wiederholt“ und
    „nach 2 Tagen aufgegeben, wartet auf Entscheidung“. Als eine Zahl gezählt,
    verspräche das Banner für alle eine automatische Zustellung — auch für
    Mails, die seit Wochen aufgegeben liegen."""
    _ensure_dir()
    stand = {"wiederholt": 0, "aufgegeben": 0}
    for p in _HELD_DIR.glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if d.get("reason") == "delivery_failed":
            stand["aufgegeben" if d.get("retry_exhausted") else "wiederholt"] += 1
    return stand


def gruende_zaehlen() -> dict:
    """Anzahl je Grund in EINEM Durchlauf des Warteschlangenordners (für Bänder auf jeder Seite)."""
    _ensure_dir()
    zaehler: dict = {}
    for p in _HELD_DIR.glob("*.json"):
        try:
            grund = json.loads(p.read_text(encoding="utf-8")).get("reason", "maintenance")
        except Exception:
            continue
        zaehler[grund] = zaehler.get(grund, 0) + 1
    return zaehler


def count(reason: str | None = None) -> int:
    """Anzahl in der Warteschlange. Ohne reason: alle; mit reason: nur dieser Grund."""
    _ensure_dir()
    if reason is None:
        return len(list(_HELD_DIR.glob("*.json")))
    n = 0
    for p in _HELD_DIR.glob("*.json"):
        try:
            if json.loads(p.read_text(encoding="utf-8")).get("reason", "maintenance") == reason:
                n += 1
        except Exception:
            pass
    return n
