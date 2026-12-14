"""Schutz vor doppelter Zustellung derselben eingelieferten Nachricht (gilt für jeden Zustellmodus).

Liefert Exchange dieselbe Nachricht mehrfach ein (Wiederholung nach Zeitablauf, mehrere Verbindungen zugleich),
darf sie nur einmal zugestellt werden — eine Wiedereinlieferung nach einem echten Fehlschlag dagegen muss
zugestellt werden. Deshalb in zwei Teilen:

  * Sperre je Schlüssel (Message-ID, Date, Empfängermenge), nur solange eine Übergabe LÄUFT. Eine zweite
    gleichzeitige Einlieferung wartet auf das Ergebnis der ersten.
  * Vorgemerkt wird NUR nach bestätigter, vollständiger Annahme. Danach gilt im Fenster (120 s): gleiche
    Kennung → DUPLIKAT (nicht erneut senden, dem Einlieferer 250 melden). Ist die erste gescheitert, ist nichts
    vorgemerkt und die wartende sendet selbst.

Trägt die zweite Einlieferung eine ANDERE Network-Message-Id als die vorgemerkte (beide vorhanden), lässt sich
nicht sagen, ob es eine Wiedereinlieferung oder der zurückgekommene eigene Versand ist: NEUE_KENNUNG. Sie wird
normal zugestellt (lieber ein mögliches Doppel als geparkte Post), gezählt und protokolliert. Echte Schleifen
fängt der Schleifenerkenner (X-Sig-Applied) ab, nicht diese Tabelle.
Ohne Message-ID gibt es keinen Schutz (im Zweifel zustellen).
"""
from __future__ import annotations

import contextlib
import email.header
import email.parser
import email.policy
import logging
import threading
import time

log = logging.getLogger("eingang_schutz")

FENSTER_S = 120
MAX_EINTRAEGE = 500
NEU, DUPLIKAT, NEUE_KENNUNG = "neu", "duplikat", "neue_kennung"
_NMID = "X-MS-Exchange-CrossTenant-Network-Message-Id"

_sperre = threading.Lock()
_vorgemerkt: dict[tuple, tuple] = {}            # Schlüssel → (Zeit, Network-Message-Id, Absender, Rohbytes)
_laeufe: dict[tuple, list] = {}                  # Schlüssel → [RLock, Zähler der Wartenden und Haltenden]


def _kennung(content_bytes: bytes, rcpt_tos: list[str]) -> tuple[tuple | None, str]:
    """(Schlüssel, Network-Message-Id). Schlüssel None, wenn keine Message-ID im Kopf steht."""
    try:
        kopf = email.parser.BytesHeaderParser(policy=email.policy.compat32).parsebytes(content_bytes[:65536])
        mid = (kopf.get("Message-ID") or "").strip()
        datum = " ".join((kopf.get("Date") or "").split())
        netz = (kopf.get(_NMID) or "").strip().lower()
    except Exception:                                              # noqa: BLE001
        return None, ""
    if not mid:
        return None, ""
    empf = frozenset((r or "").strip().lower() for r in rcpt_tos)
    return (mid, datum, empf), netz


class Uebergabe:
    def __init__(self, schluessel, netz: str, art: str, erster, mail_from: str, content_bytes: bytes):
        self.schluessel, self.netz, self.art, self.erster = schluessel, netz, art, erster
        self.mail_from, self.content_bytes = mail_from, content_bytes

    def gelungen(self) -> None:
        """Die Übergabe war vollständig angenommen: für Wiedereinlieferungen vormerken."""
        if self.schluessel is not None:
            _vormerken(self.schluessel, self.netz, self.mail_from, self.content_bytes)


def _vormerken(schluessel: tuple, netz: str, mail_from: str, content_bytes: bytes) -> None:
    with _sperre:
        _vorgemerkt[schluessel] = (time.monotonic(), netz, mail_from, content_bytes)
        if len(_vorgemerkt) > MAX_EINTRAEGE:
            for k in sorted(_vorgemerkt, key=lambda k: _vorgemerkt[k][0])[:len(_vorgemerkt) - MAX_EINTRAEGE]:
                del _vorgemerkt[k]


def _pruefen(schluessel: tuple, netz: str) -> tuple[str, None]:
    now = time.monotonic()
    with _sperre:
        for k in [k for k, v in _vorgemerkt.items() if now - v[0] > FENSTER_S]:
            del _vorgemerkt[k]
        vorher = _vorgemerkt.get(schluessel)
    if vorher is None:
        return NEU, None
    if vorher[1] and netz and vorher[1] != netz:
        return NEUE_KENNUNG, None
    return DUPLIKAT, None


@contextlib.contextmanager
def uebergabe(mail_from: str, rcpt_tos: list[str], content_bytes: bytes):
    """Einlieferung betreten: wartet, solange dieselbe Nachricht gerade zugestellt wird, und liefert dann die
    Entscheidung (`art`). Nach vollständiger Annahme `gelungen()` rufen."""
    schluessel, netz = _kennung(content_bytes, rcpt_tos)
    if schluessel is None:
        yield Uebergabe(None, "", NEU, None, mail_from, content_bytes)
        return
    with _sperre:
        eintrag = _laeufe.setdefault(schluessel, [threading.RLock(), 0])
        eintrag[1] += 1
    try:
        with eintrag[0]:
            art, erster = _pruefen(schluessel, netz)
            yield Uebergabe(schluessel, netz, art, erster, mail_from, content_bytes)
    finally:
        with _sperre:
            eintrag[1] -= 1
            if eintrag[1] == 0:
                _laeufe.pop(schluessel, None)


def message_id(u: Uebergabe) -> str:
    return u.schluessel[0] if u.schluessel else ""


def protokollieren(mail_from: str, rcpt_tos: list[str], content_bytes: bytes) -> None:
    """Eine unterdrückte Doppeleinlieferung im Mail-Protokoll festhalten (Aktion `duplikat_unterdrueckt`),
    damit sie neben dem Eintrag der ersten Einlieferung sichtbar ist. Stört die Zustellung nie."""
    try:
        import mail_audit
        kopf = email.parser.BytesHeaderParser(policy=email.policy.compat32).parsebytes(content_bytes[:65536])
        betreff = str(email.header.make_header(email.header.decode_header(kopf.get("Subject", "") or "")))
        mail_audit.log_event(
            sender=mail_from, recipients=list(rcpt_tos), subject=betreff,
            message_id=(kopf.get("Message-ID") or "").strip(), action="duplikat_unterdrueckt",
            size_bytes=len(content_bytes),
            error="dieselbe Nachricht wurde schon zugestellt; nicht erneut gesendet")
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Protokolleintrag für unterdrücktes Duplikat fehlgeschlagen: %s", exc)


def zuruecksetzen_fuer_tests() -> None:
    with _sperre:
        _vorgemerkt.clear()
        _laeufe.clear()
