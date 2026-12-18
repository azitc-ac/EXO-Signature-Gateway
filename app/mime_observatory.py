"""Debug-Aufzeichnung: ganze Mails nach einem Filter im Arbeitsspeicher festhalten.

Ab Werk AUS. Ein Admin startet sie mit einem Filter und einer Dauer; sie endet von selbst. Aufgezeichnet wird
die Mail wie sie am Gateway ankam UND (sobald das Gateway sie zustellt) das Ergebnis nach dem Gateway
(signiert, verschlüsselt, mit Signatur) — beide Fassungen. Nur Arbeitsspeicher: nie auf der Platte, nie im
Backup, nie im Protokoll. Ein Neustart beendet die Aufzeichnung und leert den Puffer.

Grenzen (bewusst Konstanten): je Fassung höchstens MAX_JE_FASSUNG Byte (Rest abgeschnitten, als „gekürzt“
markiert), höchstens MAX_MAILS Einträge, höchstens MAX_SUMME Byte über alle Fassungen; ist eine Grenze
erreicht, wird der älteste Eintrag verdrängt.
"""
from __future__ import annotations

import email
import logging
import threading
import time

log = logging.getLogger(__name__)

MAX_MAILS = 20
MAX_JE_FASSUNG = 256 * 1024
MAX_SUMME = 4 * 1024 * 1024
STANDARD_MIN = 15
HOECHST_MIN = 240
KARENZ_S = 15 * 60            # nach Ende noch so lange ansehbar, dann wird der Puffer geleert

FILTER_FELDER = ("absender", "empfaenger", "betreff", "kopf_name", "kopf_wert", "weg")
_INHALT_FELDER = ("absender", "empfaenger", "betreff", "kopf_name")   # mindestens eines ist Pflicht

_lock = threading.RLock()
_captures: list[dict] = []          # neueste zuerst
_stand = {"bis": 0.0, "filter": {}, "gestartet": 0.0, "karenz_bis": 0.0, "gezaehlt": 0}


# ── Filter ────────────────────────────────────────────────────────────────────
def filter_pruefen(roh: dict | None) -> dict:
    """Filter bereinigen. ValueError, wenn keines der Pflichtfelder gesetzt ist („alles“ gibt es nicht)."""
    roh = roh or {}
    f = {k: str(roh.get(k) or "").strip() for k in FILTER_FELDER}
    f["weg"] = f["weg"].lower()
    if f["weg"] not in ("", "exchange", "relay"):
        raise ValueError("Weg: exchange, relay oder leer")
    if not any(f[k] for k in _INHALT_FELDER):
        raise ValueError("Mindestens Absender, Empfänger, Betreff oder Kopf angeben — alles aufzuzeichnen ist nicht möglich.")
    if f["kopf_wert"] and not f["kopf_name"]:
        raise ValueError("Kopfwert ohne Kopfname")
    return {k: v for k, v in f.items() if v}


def _adresse_passt(muster: str, adressen) -> bool:
    muster = muster.lower()
    for a in adressen:
        a = (a or "").strip().lower()
        if a == muster or (muster.startswith("*@") and a.endswith(muster[1:])):
            return True
    return False


def passt(filter_: dict, sender: str, recipients, subject: str, msg, weg: str) -> bool:
    """Alle gesetzten Felder müssen passen (UND)."""
    if filter_.get("absender") and not _adresse_passt(filter_["absender"], [sender]):
        return False
    if filter_.get("empfaenger") and not _adresse_passt(filter_["empfaenger"], list(recipients or [])):
        return False
    if filter_.get("betreff") and filter_["betreff"].lower() not in (subject or "").lower():
        return False
    if filter_.get("weg") and filter_["weg"] != weg:
        return False
    name = filter_.get("kopf_name")
    if name:
        werte = [str(w) for w in (msg.get_all(name) or [])]
        if not werte:
            return False
        if filter_.get("kopf_wert") and not any(filter_["kopf_wert"].lower() in w.lower() for w in werte):
            return False
    return True


# ── Zustand ───────────────────────────────────────────────────────────────────
def _pflegen(jetzt: float) -> None:
    """Ablauf: nach `bis` beginnt die Karenz, danach wird der Puffer geleert. Unter Sperre aufrufen."""
    if _stand["bis"] and jetzt >= _stand["bis"] and not _stand["karenz_bis"]:
        _stand["karenz_bis"] = _stand["bis"] + KARENZ_S
    if _stand["karenz_bis"] and jetzt >= _stand["karenz_bis"]:
        _captures.clear()
        _stand.update(bis=0.0, filter={}, gestartet=0.0, karenz_bis=0.0)


def aktiv(jetzt: float | None = None) -> bool:
    jetzt = time.time() if jetzt is None else jetzt
    with _lock:
        _pflegen(jetzt)
        return _stand["bis"] > jetzt


def starten(filter_: dict, minuten: int | None = None, jetzt: float | None = None) -> dict:
    jetzt = time.time() if jetzt is None else jetzt
    f = filter_pruefen(filter_)
    try:
        minuten = STANDARD_MIN if minuten is None else int(minuten)
    except (TypeError, ValueError):
        raise ValueError("Dauer in Minuten angeben")
    if not 1 <= minuten <= HOECHST_MIN:
        raise ValueError(f"Dauer: 1 bis {HOECHST_MIN} Minuten")
    with _lock:
        _captures.clear()
        _stand.update(bis=jetzt + minuten * 60, filter=f, gestartet=jetzt, karenz_bis=0.0, gezaehlt=0)
    log.info("Debug-Aufzeichnung gestartet: %d Min, Filter-Felder: %s", minuten, ", ".join(sorted(f)))
    return stand(jetzt)


def beenden(leeren: bool = False, jetzt: float | None = None) -> None:
    jetzt = time.time() if jetzt is None else jetzt
    with _lock:
        war = _stand["bis"] > jetzt
        _stand.update(bis=0.0, karenz_bis=jetzt + KARENZ_S)
        if leeren:
            _captures.clear()
            _stand.update(filter={}, gestartet=0.0, karenz_bis=0.0)
    if war or leeren:
        log.info("Debug-Aufzeichnung beendet (%d Mails%s)", _stand["gezaehlt"], ", Puffer geleert" if leeren else "")


def stand(jetzt: float | None = None) -> dict:
    jetzt = time.time() if jetzt is None else jetzt
    with _lock:
        _pflegen(jetzt)
        return {"aktiv": _stand["bis"] > jetzt, "bis": _stand["bis"], "filter": dict(_stand["filter"]),
                "anzahl": len(_captures), "gezaehlt": _stand["gezaehlt"],
                "karenz_bis": _stand["karenz_bis"],
                "grenzen": {"mails": MAX_MAILS, "je_fassung": MAX_JE_FASSUNG, "summe": MAX_SUMME,
                            "hoechst_min": HOECHST_MIN, "standard_min": STANDARD_MIN}}


# ── Erfassen ──────────────────────────────────────────────────────────────────
def _fassung(raw: bytes) -> dict:
    gekuerzt = len(raw) > MAX_JE_FASSUNG
    teil = raw[:MAX_JE_FASSUNG]
    return {"ts": time.time(), "raw": teil.decode("utf-8", errors="replace"), "gekuerzt": gekuerzt,
            "groesse": len(raw), "_bytes": len(teil)}


def _summe() -> int:
    return sum(c["eingang"]["_bytes"] + sum(e["_bytes"] for e in c["ergebnisse"]) for c in _captures)


def _kuerzen_auf_grenzen() -> None:
    """Älteste Einträge verdrängen; den neuesten nie (er ist der, den man gerade ansehen will)."""
    while len(_captures) > MAX_MAILS or (len(_captures) > 1 and _summe() > MAX_SUMME):
        _captures.pop()


def _message_id(raw: bytes) -> str:
    try:
        kopf = raw[:65536].split(b"\r\n\r\n", 1)[0].split(b"\n\n", 1)[0]
        return str(email.message_from_bytes(kopf).get("Message-ID") or "").strip()
    except Exception:
        return ""


def eingang(raw: bytes, label: str = "") -> None:
    """Die Mail wie sie ankam festhalten. Der Aufrufer hat Filter und Aktivität schon geprüft."""
    with _lock:
        _captures.insert(0, {"id": f"{time.time():.6f}", "ts": time.time(), "label": label, "mid": _message_id(raw),
                             "eingang": _fassung(raw), "ergebnisse": []})
        _stand["gezaehlt"] += 1
        _kuerzen_auf_grenzen()
    try:
        import stats
        stats.increment("aufzeichnung_mails")
    except Exception:       # noqa: BLE001 — Zählung darf die Aufzeichnung nie stören
        pass


def aufzeichnen(raw: bytes, sender: str, recipients, subject: str, msg, weg: str) -> bool:
    """Handler-Einstieg: festhalten, wenn die Aufzeichnung läuft UND der Filter passt. Ohne Aufzeichnung ist das
    ein einziger `aktiv()`-Aufruf — ein Betreff oder Kopf des Absenders löst allein nie etwas aus."""
    if not aktiv():
        return False
    with _lock:
        f = dict(_stand["filter"])
    if not f or not passt(f, sender, recipients, subject, msg, weg):
        return False
    eingang(raw, label=str(msg.get("X-ACME-Observatory") or "").strip())
    return True


def ergebnis(raw: bytes) -> bool:
    """Das, was das Gateway zustellt, dem Eintrag mit gleicher Message-ID anfügen (auch mehrere Zustellungen,
    etwa getrennte Forks). Ohne Aufzeichnung kostet das nur den `aktiv()`-Aufruf."""
    if not aktiv():
        return False
    mid = _message_id(raw)
    if not mid:
        return False
    with _lock:
        for c in _captures:
            if c["mid"] == mid and len(c["ergebnisse"]) < 4:
                c["ergebnisse"].append(_fassung(raw))
                _kuerzen_auf_grenzen()
                return True
    return False


def _ohne_intern(f: dict) -> dict:
    return {k: v for k, v in f.items() if not k.startswith("_")}


def get_captures() -> list[dict]:
    with _lock:
        _pflegen(time.time())
        return [{"id": c["id"], "ts": c["ts"], "label": c["label"], "raw": c["eingang"]["raw"],
                 "gekuerzt": c["eingang"]["gekuerzt"], "eingang": _ohne_intern(c["eingang"]),
                 "ergebnisse": [_ohne_intern(e) for e in c["ergebnisse"]]} for c in _captures]


def clear() -> None:
    with _lock:
        _captures.clear()
