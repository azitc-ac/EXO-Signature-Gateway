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

Die Tabelle liegt AUCH auf der Platte (`eingang_schutz.json`, atomar, nur Hashwerte — keine Adressen, keine
Inhalte), sonst schützt sie nicht über einen Neustart: Startet das Gateway mitten in einer Zustellung neu,
wiederholt Exchange die Einlieferung ~60 s später, und eine Tabelle im Speicher kennt die erste nicht mehr.
Zwei Marken je Einlieferung:
  * „begonnen“ — vor dem Weiterreichen. Eine solche Marke aus einem früheren Prozess sagt nur, dass der
    Ausgang UNBEKANNT ist (vor oder nach dem Senden gestorben). Unterdrücken würde Post verlieren; deshalb
    wird zugestellt, aber gezählt und protokolliert (`wiedereinlieferung_ausgang_unklar`).
  * „gesendet“ — sofort nach dem Weiterreichen, noch vor Protokoll und Bilanz. Gilt im Fenster auch nach
    einem Neustart als DUPLIKAT.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import email.header
import email.parser
import email.policy
import logging
import threading
import time
import uuid
from pathlib import Path

log = logging.getLogger("eingang_schutz")

FENSTER_S = 120
MAX_EINTRAEGE = 500
NEU, DUPLIKAT, NEUE_KENNUNG = "neu", "duplikat", "neue_kennung"
_NMID = "X-MS-Exchange-CrossTenant-Network-Message-Id"

_sperre = threading.Lock()
_tabelle: dict[str, dict] = {}                  # Hash des Schlüssels → {t, n, z ("b"egonnen | "g"esendet), boot}
_geladen = False
_BOOT = uuid.uuid4().hex                         # Kennung DIESES Prozesses: trennt „läuft“ von „lief vor dem Neustart“
_laeufe: dict[tuple, list] = {}                  # Schlüssel → [RLock, Zähler der Wartenden und Haltenden]


def _pfad() -> Path:
    import config
    return Path(config.DATA_DIR) / "eingang_schutz.json"


def _hash(schluessel: tuple) -> str:
    mid, datum, empf = schluessel
    return hashlib.sha256(repr((mid, datum, sorted(empf))).encode("utf-8", "replace")).hexdigest()[:32]


def _laden() -> None:
    """Einmal je Prozess die Tabelle von der Platte holen (unter `_sperre`)."""
    global _geladen
    if _geladen:
        return
    _geladen = True
    try:
        roh = json.loads(_pfad().read_text(encoding="utf-8"))
        jetzt = time.time()
        for k, v in (roh.get("eintraege") or {}).items():
            if isinstance(v, dict) and jetzt - float(v.get("t") or 0) <= FENSTER_S and v.get("z") in ("b", "g"):
                _tabelle[k] = v
    except (OSError, ValueError, TypeError, AttributeError):
        pass                                                      # nichts oder unlesbar: leer anfangen


def _speichern() -> None:
    """Tabelle atomar sichern (unter `_sperre`). Ein Fehler hier darf die Zustellung nie aufhalten."""
    try:
        import secure_io
        jetzt = time.time()
        for k in [k for k, v in _tabelle.items() if jetzt - v["t"] > FENSTER_S]:
            del _tabelle[k]
        if len(_tabelle) > MAX_EINTRAEGE:
            for k in sorted(_tabelle, key=lambda k: _tabelle[k]["t"])[:len(_tabelle) - MAX_EINTRAEGE]:
                del _tabelle[k]
        p = _pfad()
        secure_io.ensure_dir(p.parent)
        secure_io.write_secret_json(p, {"eintraege": _tabelle}, indent=None)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Eingangsschutz nicht auf die Platte gesichert (gilt nur bis zum Neustart): %s", exc)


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
    def __init__(self, schluessel, netz: str, art: str, unklar: bool, mail_from: str, content_bytes: bytes):
        self.schluessel, self.netz, self.art, self.unklar = schluessel, netz, art, unklar
        self.mail_from, self.content_bytes = mail_from, content_bytes

    def _marke(self, zustand: str) -> None:
        if self.schluessel is not None:
            with _sperre:
                _laden()
                k = _hash(self.schluessel)
                eintrag = {"t": time.time(), "n": self.netz, "z": zustand, "boot": _BOOT}
                if zustand == "g":
                    # Angaben für den Protokolleintrag, falls das Gateway vor dem eigenen Eintrag endet
                    # (siehe nachtragen); gelten höchstens FENSTER_S.
                    eintrag["d"] = (_tabelle.get(k) or {}).get("d") or {**_audit_felder(self.mail_from, self.content_bytes),
                                                                     "an": sorted(self.schluessel[2])}
                _tabelle[k] = eintrag
                _speichern()

    def gesendet(self) -> None:
        """Das Weiterreichen ist durch (noch vor Protokoll und Bilanz): ab jetzt gilt eine Wiedereinlieferung —
        auch nach einem Neustart — als Duplikat."""
        self._marke("g")

    def gelungen(self) -> None:
        """Die Übergabe war vollständig angenommen: für Wiedereinlieferungen vormerken."""
        self._marke("g")


def _pruefen(schluessel: tuple, netz: str) -> tuple[str, bool]:
    """(Entscheidung, Ausgang einer früheren Zustellung unbekannt?)"""
    jetzt = time.time()
    with _sperre:
        _laden()
        for k in [k for k, v in _tabelle.items() if jetzt - v["t"] > FENSTER_S]:
            del _tabelle[k]
        vorher = _tabelle.get(_hash(schluessel))
    if vorher is None:
        return NEU, False
    if vorher["z"] == "b":
        # Läuft sie in diesem Prozess noch, hält der Aufrufer die Sperre dieses Schlüssels und sieht hier nichts;
        # eine Marke eines früheren Prozesses heißt: gestorben vor oder nach dem Senden.
        return NEU, vorher.get("boot") != _BOOT
    if vorher["n"] and netz and vorher["n"] != netz:
        return NEUE_KENNUNG, False
    return DUPLIKAT, False


@contextlib.contextmanager
def uebergabe(mail_from: str, rcpt_tos: list[str], content_bytes: bytes):
    """Einlieferung betreten: wartet, solange dieselbe Nachricht gerade zugestellt wird, und liefert dann die
    Entscheidung (`art`). Nach vollständiger Annahme `gelungen()` rufen."""
    schluessel, netz = _kennung(content_bytes, rcpt_tos)
    if schluessel is None:
        yield Uebergabe(None, "", NEU, False, mail_from, content_bytes)
        return
    with _sperre:
        eintrag = _laeufe.setdefault(schluessel, [threading.RLock(), 0])
        eintrag[1] += 1
    try:
        with eintrag[0]:
            art, unklar = _pruefen(schluessel, netz)
            u = Uebergabe(schluessel, netz, art, unklar, mail_from, content_bytes)
            if art != DUPLIKAT:
                u._marke("b")                       # VOR dem Weiterreichen: übersteht einen Neustart
            yield u
    finally:
        with _sperre:
            eintrag[1] -= 1
            if eintrag[1] == 0:
                _laeufe.pop(schluessel, None)


def message_id(u: Uebergabe) -> str:
    return u.schluessel[0] if u.schluessel else ""


def _audit_felder(mail_from: str, content_bytes: bytes) -> dict:
    """Absender, Betreff, Message-ID und Größe einer Einlieferung für das Mail-Protokoll."""
    try:
        kopf = email.parser.BytesHeaderParser(policy=email.policy.compat32).parsebytes(content_bytes[:65536])
        betreff = str(email.header.make_header(email.header.decode_header(kopf.get("Subject", "") or "")))
        mid = (kopf.get("Message-ID") or "").strip()
    except Exception:                                              # noqa: BLE001
        betreff, mid = "", ""
    return {"von": mail_from, "betreff": betreff[:200], "mid": mid, "gr": len(content_bytes)}


def nachtragen() -> int:
    """Beim Start: Zustellungen, die vor dem Neustart hinausgingen (Marke „gesendet“ eines früheren Prozesses),
    deren Protokolleintrag aber fehlt, im Mail-Protokoll nachtragen (Aktion `zugestellt_vor_neustart`).
    Ohne das fehlte die erste Verarbeitung in der Bilanz, sobald die Wiedereinlieferung als Duplikat endet.
    Liefert die Zahl der Nachträge."""
    import mail_audit
    import sqlite3
    n = 0
    with _sperre:
        _laden()
        offen = [(k, v) for k, v in _tabelle.items()
                 if v.get("z") == "g" and v.get("boot") != _BOOT and v.get("d") and not v.get("a")]
    for k, v in offen:
        d = v["d"]
        try:
            ab = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(v["t"]) - 600))
            with mail_audit._lock, mail_audit._conn() as conn:
                da = conn.execute("SELECT 1 FROM mail_log WHERE message_id = ? AND ts >= ? AND action != "
                                  "'duplikat_unterdrueckt' LIMIT 1", (d.get("mid", ""), ab)).fetchone()
            if da is None:
                mail_audit.log_event(
                    sender=d.get("von", ""), recipients=list(d.get("an") or []), subject=d.get("betreff", ""),
                    message_id=d.get("mid", ""), action="zugestellt_vor_neustart", size_bytes=int(d.get("gr") or 0),
                    error="Zugestellt; das Gateway wurde vor dem Protokolleintrag beendet, hier nachgetragen")
                n += 1
        except (sqlite3.Error, OSError, ValueError) as exc:
            log.warning("Nachtrag ins Mail-Protokoll fehlgeschlagen: %s", exc)
            continue
        with _sperre:
            if k in _tabelle:
                _tabelle[k]["a"] = True
                _tabelle[k].pop("d", None)             # Angaben nicht länger auf der Platte als nötig
    with _sperre:
        _speichern()                                   # räumt auch Abgelaufenes samt Angaben von der Platte
    if n:
        log.warning("%d Zustellung(en) vor dem Neustart ohne Protokolleintrag: nachgetragen", n)
    return n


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


def laufende() -> int:
    """Anzahl der Einlieferungen, die gerade zugestellt werden oder darauf warten."""
    with _sperre:
        return sum(e[1] for e in _laeufe.values())


def warten_auf_laufende(sekunden: float) -> int:
    """Beim Beenden: laufende Zustellungen zu Ende kommen lassen. Liefert, wie viele noch offen sind."""
    ende = time.monotonic() + sekunden
    while laufende() and time.monotonic() < ende:
        time.sleep(0.2)
    return laufende()


def zuruecksetzen_fuer_tests() -> None:
    global _geladen
    with _sperre:
        _tabelle.clear()
        _laeufe.clear()
        _geladen = False


def neu_starten_fuer_tests() -> None:
    """Neustart des Prozesses nachstellen: Speicher weg, neue Prozesskennung, Platte bleibt."""
    global _geladen, _BOOT
    with _sperre:
        _tabelle.clear()
        _laeufe.clear()
        _geladen = False
        _BOOT = uuid.uuid4().hex
