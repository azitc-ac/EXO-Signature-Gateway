"""Belegung des Datenvolumens — EINE Quelle für die Kachel der Übersicht und
die Warnmail an die Verwaltung.

Färbte nur die Kachel die Zahl, bemerkte, wer die Übersicht nicht öffnet, ein
volles Volumen erst, wenn Warteschlange, Protokoll oder Notbetrieb-Kopie nicht
mehr schreiben können.

Schwellen bewusst als feste Konstanten, nicht als Einstellung: Eine Einstellung
bräuchte UI-Punkt, Register und Prüfung — für eine Sicherheitsgrenze,
die niemand verstellen muss, wäre das ein Knopf mehr, der falsch stehen kann.

Gemessen wird `DATA_DIR`. Dort liegen auch die Notbetrieb-Kopie
(data/notbetrieb) und die MTA-Daten (data/mta). Die Postfix-Warteschlange liegt
in einem eigenen Docker-Volume (mta-spool) unter /var/lib/docker, das im
Gateway-Container nicht eingehängt ist; auf der Standardinstallation ist das
dasselbe Dateisystem (auf einer Azure-Installation geprüft) — ANNAHME für
andere Installationen.

Mail: höchstens einmal pro Tag (Ortszeit), solange die Belegung ≥ KRIT_PCT ist;
Entwarnung einmal, wenn sie unter ENTWARNUNG_PCT fällt (Hysterese — zwischen 85
und 90 % kein Hin und Her). Zustand in data/plattenplatz_warnung.json.
"""
from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime
from pathlib import Path

import config
import secure_io

log = logging.getLogger(__name__)

WARN_PCT = 75          # Kachel orange
KRIT_PCT = 90          # Kachel rot + Warnmail
ENTWARNUNG_PCT = 85    # Entwarnung erst darunter


def _pfad() -> Path:
    return Path(config.DATA_DIR)


def messen(pfad: Path | None = None) -> dict | None:
    """{total_mb, used_mb, free_mb, pct, pfad} oder None, wenn nicht messbar."""
    pfad = pfad or _pfad()
    try:
        du = shutil.disk_usage(str(pfad))
    except OSError as exc:
        log.warning("plattenplatz: %s nicht messbar: %s", pfad, exc)
        return None
    mb = 1024 * 1024
    return {"total_mb": round(du.total / mb, 1), "used_mb": round(du.used / mb, 1),
            "free_mb": round(du.free / mb, 1),
            "pct": round(du.used / du.total * 100, 1) if du.total else 0.0, "pfad": str(pfad)}


def _zustand_pfad() -> Path:
    return _pfad() / "plattenplatz_warnung.json"


def _zustand() -> dict:
    try:
        return json.loads(_zustand_pfad().read_text())
    except (OSError, ValueError):
        return {}


def _zustand_schreiben(daten: dict) -> None:
    try:
        secure_io.write_secret_text(_zustand_pfad(), json.dumps(daten))
    except OSError as exc:
        log.warning("plattenplatz: Zustand nicht gespeichert: %s", exc)


def _heute() -> str:
    import settings_store
    return datetime.now(settings_store.anzeige_zone()).strftime("%Y-%m-%d")


# ── Prognose: „reicht noch etwa N Tage“ ─────────────────────────────────────
# Eine Schwelle allein warnt erst bei 90 %, wenn für eine Plattenvergrößerung schon wenig Zeit bleibt.
# Darum wird der Zuwachs der letzten Tage fortgeschrieben.
PROGNOSE_WARN_TAGE = 14        # darunter: Band + Mail, auch bei geringer Belegung
PROGNOSE_ENTWARNUNG_TAGE = 21  # Entwarnung erst darüber (Hysterese)
VERLAUF_TAGE = 7               # Fenster der Zuwachsrechnung
VERLAUF_BEHALTEN_TAGE = 14
MIN_PUNKTE = 4                 # weniger Messpunkte: keine Aussage
MIN_SPANNE_H = 48              # kürzere Spanne: keine Aussage
MESSABSTAND_S = 6 * 3600       # Messpunkte höchstens alle 6 Stunden
MIN_ZUWACHS_MB_TAG = 1.0       # darunter gilt der Verlauf als „wächst nicht“
ORDNER_ZEITGRENZE_S = 90       # Verzeichnisse messen: höchstens so lange


def _verlauf_pfad() -> Path:
    return _pfad() / "plattenplatz_verlauf.json"


def verlauf_lesen() -> dict:
    try:
        d = json.loads(_verlauf_pfad().read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def verlauf_aufnehmen(m: dict, jetzt: float | None = None) -> bool:
    """Messpunkt (Zeit, belegte MB) merken — höchstens alle MESSABSTAND_S, 14 Tage lang.
    True, wenn ein Punkt dazukam."""
    import time as _t
    jetzt = _t.time() if jetzt is None else jetzt
    d = verlauf_lesen()
    punkte = [p for p in d.get("punkte", []) if isinstance(p, list) and len(p) == 2
              and jetzt - p[0] < VERLAUF_BEHALTEN_TAGE * 86400]
    if punkte and jetzt - punkte[-1][0] < MESSABSTAND_S:
        return False
    punkte.append([round(jetzt), m["used_mb"]])
    d["punkte"] = punkte
    try:
        secure_io.write_secret_text(_verlauf_pfad(), json.dumps(d))
    except OSError as exc:
        log.warning("plattenplatz: Verlauf nicht gespeichert: %s", exc)
        return False
    return True


def prognose(m: dict | None, punkte: list | None = None, jetzt: float | None = None) -> dict | None:
    """{tage, zuwachs_mb_tag, punkte, spanne_h} — wie viele Tage der freie Platz beim Zuwachs der letzten
    VERLAUF_TAGE Tage noch reicht (Ausgleichsgerade über alle Messpunkte, nicht nur Anfang und Ende: ein
    einzelner Ausreißer wie ein Backup verschiebt sie kaum). None, wenn zu wenig Daten vorliegen oder der
    Verlauf nicht wächst."""
    import time as _t
    if not m:
        return None
    jetzt = _t.time() if jetzt is None else jetzt
    if punkte is None:
        punkte = verlauf_lesen().get("punkte", [])
    fenster = [(float(t), float(u)) for t, u in punkte if jetzt - t <= VERLAUF_TAGE * 86400]
    if len(fenster) < MIN_PUNKTE:
        return None
    spanne_h = (fenster[-1][0] - fenster[0][0]) / 3600
    if spanne_h < MIN_SPANNE_H:
        return None
    n = len(fenster)
    mx = sum(t for t, _ in fenster) / n
    my = sum(u for _, u in fenster) / n
    sxx = sum((t - mx) ** 2 for t, _ in fenster)
    if sxx <= 0:
        return None
    steigung = sum((t - mx) * (u - my) for t, u in fenster) / sxx          # MB je Sekunde
    je_tag = steigung * 86400
    if je_tag < MIN_ZUWACHS_MB_TAG:
        return None
    return {"tage": round(m["free_mb"] / je_tag, 1), "zuwachs_mb_tag": round(je_tag, 1),
            "punkte": n, "spanne_h": round(spanne_h)}


# Wo der Betreiber Platz schafft: Verzeichnis unter DATA_DIR → Regler und Ort in der Oberfläche.
HEBEL = {
    "notbetrieb": "Notbetrieb → Fenster „Mail (Tage zurück)“ verkleinern oder Postfächer aus dem Schatten nehmen",
    "mta": "Einstellungen → Betrieb → Protokollierung → „Log-Aufbewahrung (Tage)“ senken",
    "logs": "Einstellungen → Betrieb → Protokollierung → „Log-Aufbewahrung (Tage)“ senken",
    "mail_audit.db": "Einstellungen → Betrieb → Protokollierung → „Mailprotokoll aufbewahren (Tage)“ und „Krypto/Fehler-Aufbewahrung (Tage)“ senken",
    "portal": "Einstellungen → S/MIME → Sicheres E-Mail-Portal → „Aufbewahrung (Tage)“ senken",
    "portal.db": "Einstellungen → S/MIME → Sicheres E-Mail-Portal → „Aufbewahrung (Tage)“ senken",
    "held_mails": "Zurückgehaltene Post abarbeiten (zustellen oder löschen)",
    "backup-tmp": "Liegengebliebene Sicherungsdateien werden nach einer Stunde automatisch gelöscht",
}
HEBEL_PLATTE = ("Platte vergrößern (Azure: Datenträger erweitern, dann Dateisystem erweitern — "
                "Schritte in der Betreiber-Dokumentation, Abschnitt „Speicherplatz“)")


def ordner_messen(pfad: Path | None = None, zeitgrenze_s: float = ORDNER_ZEITGRENZE_S) -> dict:
    """Belegung je Eintrag unter DATA_DIR in MB: {"eintraege": {name: mb}, "vollstaendig": bool}. Dateien
    folgen keinen Verknüpfungen; nach der Zeitgrenze wird abgebrochen und „unvollständig“ gemeldet."""
    import os
    import time as _t
    pfad = pfad or _pfad()
    ende = _t.monotonic() + zeitgrenze_s
    aus: dict[str, float] = {}
    vollstaendig = True
    try:
        eintraege = list(os.scandir(pfad))
    except OSError:
        return {"eintraege": {}, "vollstaendig": False}
    for e in eintraege:
        groesse = 0
        try:
            if e.is_symlink():
                continue
            if e.is_file(follow_symlinks=False):
                groesse = e.stat(follow_symlinks=False).st_size
            elif e.is_dir(follow_symlinks=False):
                stapel = [e.path]
                while stapel:
                    if _t.monotonic() > ende:
                        vollstaendig = False
                        break
                    with os.scandir(stapel.pop()) as it:
                        for x in it:
                            if x.is_symlink():
                                continue
                            if x.is_dir(follow_symlinks=False):
                                stapel.append(x.path)
                            elif x.is_file(follow_symlinks=False):
                                groesse += x.stat(follow_symlinks=False).st_size
        except OSError:
            continue
        aus[e.name] = round(groesse / (1024 * 1024), 1)
        if not vollstaendig:
            break
    return {"eintraege": aus, "vollstaendig": vollstaendig}


def ordner_merken(jetzt: float | None = None) -> dict:
    """Aufschlüsselung messen und im Verlauf ablegen (einmal je Tag genügt)."""
    import time as _t
    jetzt = _t.time() if jetzt is None else jetzt
    erg = ordner_messen()
    d = verlauf_lesen()
    d["ordner"] = {**erg, "stand": round(jetzt)}
    try:
        secure_io.write_secret_text(_verlauf_pfad(), json.dumps(d))
    except OSError as exc:
        log.warning("plattenplatz: Aufschlüsselung nicht gespeichert: %s", exc)
    return d["ordner"]


def ordner_taeglich(jetzt: float | None = None) -> bool:
    """Aufschlüsselung höchstens alle 24 Stunden neu messen (Verzeichnisdurchlauf, bei vielen Dateien
    spürbar). True, wenn gemessen wurde."""
    import time as _t
    jetzt = _t.time() if jetzt is None else jetzt
    stand_ = verlauf_lesen().get("ordner", {}).get("stand", 0)
    if jetzt - stand_ < 24 * 3600:
        return False
    ordner_merken(jetzt)
    return True


def groesste_posten(anzahl: int = 4) -> list[dict]:
    """[{name, mb, hebel}] — die größten Einträge unter DATA_DIR aus der letzten Messung."""
    o = verlauf_lesen().get("ordner", {}).get("eintraege", {})
    return [{"name": n, "mb": mb, "hebel": HEBEL.get(n, "")}
            for n, mb in sorted(o.items(), key=lambda kv: -kv[1])[:anzahl] if mb >= 1]


def stand(messung: dict | None = None, jetzt: float | None = None) -> dict | None:
    """Für Band und Mail: {"grund": "belegung"|"prognose", ...} oder None, wenn alles in Ordnung ist."""
    m = messung if messung is not None else messen()
    if not m:
        return None
    pr = prognose(m, jetzt=jetzt)
    if m["pct"] >= KRIT_PCT:
        return {"grund": "belegung", "pct": m["pct"], "free_mb": m["free_mb"], "prognose": pr,
                "posten": groesste_posten()}
    if pr and pr["tage"] < PROGNOSE_WARN_TAGE:
        return {"grund": "prognose", "pct": m["pct"], "free_mb": m["free_mb"], "prognose": pr,
                "posten": groesste_posten()}
    return None


def pruefen(messung: dict | None = None, heute: str | None = None, punkte: list | None = None,
            jetzt: float | None = None) -> str:
    """Messen und ggf. warnen/entwarnen. Rückgabe: "warnung", "entwarnung", "prognose-warnung",
    "prognose-entwarnung" oder "" (nichts gesendet). Zwei unabhängige Meldungen: die Belegung (≥ KRIT_PCT)
    und die Prognose („reicht noch weniger als PROGNOSE_WARN_TAGE Tage“). Gemerkt wird nur, was tatsächlich
    verschickt wurde — eine gescheiterte Mail wird beim nächsten Lauf erneut versucht."""
    m = messung if messung is not None else messen()
    if not m:
        return ""
    heute = heute or _heute()
    return (_pruefen_belegung(m, heute, punkte, jetzt)
            or _pruefen_prognose(m, heute, punkte, jetzt))


def _pruefen_belegung(m: dict, heute: str, punkte, jetzt) -> str:
    import notification
    z = _zustand()
    if m["pct"] >= KRIT_PCT:
        if z.get("gemeldet_am") == heute:
            return ""
        if notification.send_plattenplatz_warnung(m, prognose(m, punkte, jetzt), groesste_posten()):
            _zustand_schreiben({**z, "aktiv": True, "gemeldet_am": heute, "pct": m["pct"]})
            log.warning("plattenplatz: %s zu %.1f %% belegt — Verwaltung benachrichtigt", m["pfad"], m["pct"])
            return "warnung"
        return ""
    if z.get("aktiv") and m["pct"] < ENTWARNUNG_PCT:
        if notification.send_plattenplatz_entwarnung(m):
            _zustand_schreiben({**z, "aktiv": False, "entwarnt_am": heute, "pct": m["pct"]})
            log.info("plattenplatz: %s wieder bei %.1f %% — Entwarnung verschickt", m["pfad"], m["pct"])
            return "entwarnung"
    return ""


def _pruefen_prognose(m: dict, heute: str, punkte, jetzt) -> str:
    """Warnt, wenn der Platz beim Zuwachs der letzten Tage in weniger als PROGNOSE_WARN_TAGE Tagen reicht —
    auch bei geringer Belegung. Ab KRIT_PCT übernimmt die Belegungsmeldung (sie nennt die Prognose mit)."""
    import notification
    if m["pct"] >= KRIT_PCT:
        return ""
    z = _zustand()
    pr = prognose(m, punkte, jetzt)
    if pr and pr["tage"] < PROGNOSE_WARN_TAGE:
        if z.get("prog_gemeldet_am") == heute:
            return ""
        if notification.send_plattenplatz_prognose(m, pr, groesste_posten()):
            _zustand_schreiben({**z, "prog_aktiv": True, "prog_gemeldet_am": heute, "prog_tage": pr["tage"]})
            log.warning("plattenplatz: Platz reicht bei %.0f MB Zuwachs je Tag noch etwa %.0f Tage — "
                        "Verwaltung benachrichtigt", pr["zuwachs_mb_tag"], pr["tage"])
            return "prognose-warnung"
        return ""
    if z.get("prog_aktiv") and (pr is None or pr["tage"] >= PROGNOSE_ENTWARNUNG_TAGE):
        if notification.send_plattenplatz_prognose_entwarnung(m, pr):
            _zustand_schreiben({**z, "prog_aktiv": False, "prog_entwarnt_am": heute})
            log.info("plattenplatz: Prognose wieder unkritisch — Entwarnung verschickt")
            return "prognose-entwarnung"
    return ""
