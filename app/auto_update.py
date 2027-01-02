"""Automatisch aktualisieren im Nachtfenster: erst das Gateway, danach die Pakete des Betriebssystems.

Ab Werk aus. Die Automatik schreibt dieselben Aufträge wie die Knöpfe unter *Betrieb → Updates* (updater.request_update,
os_update.anfordern), es gibt keinen zweiten Weg. Vor jedem Update des Gateways sichert der Update-Dienst die Daten
(tools/vor_update_sicherung.py) und nimmt eine Fassung zurück, die nicht gesund startet.

Ablauf je Nacht, ein Schritt nach dem anderen:
  1. Gateway: nach einer neueren Fassung im eingestellten Kanal sehen; gibt es eine, das Update auslösen.
  2. Betriebssystem: erst, wenn das Gateway-Update gelang oder keines nötig war, das Gateway gesund läuft, und nur, wenn
     Pakete anstehen. Scheitert Schritt 1, entfällt Schritt 2 in dieser Nacht.
Ein Schritt beginnt nur, wenn bis zum Ende des Fensters noch genug Zeit ist. Wer gerade läuft, läuft zu Ende, auch über
das Fenster hinaus. Danach eine Mail an die Benachrichtigungsadresse, wenn etwas geschah oder scheiterte.

Der Zustand steht in settings_store unter `_AUTO_UPDATE`: Das Gateway-Update startet den Container neu.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import config
import settings_store

log = logging.getLogger(__name__)

KEY = "_AUTO_UPDATE"
VON = "Automatik"
GATEWAY_MIN = 30          # so viel Fenster muss noch übrig sein, damit ein Gateway-Update beginnt
OS_MIN = 45               # ebenso für die Pakete des Betriebssystems


def _zone() -> ZoneInfo:
    try:
        return ZoneInfo(settings_store.get("LOG_TIMEZONE") or "UTC")
    except Exception:                                               # noqa: BLE001
        return ZoneInfo("UTC")


def fenster(jetzt: datetime | None = None) -> tuple[str, int] | None:
    """(Kennung der Nacht, verbleibende Minuten), wenn jetzt im Fenster; sonst None. Die Kennung ist das Datum des
    Fensterbeginns: Ein Fenster über Mitternacht ist eine Nacht."""
    jetzt = jetzt or datetime.now(_zone())
    try:
        h, m = (int(x) for x in str(settings_store.get("AUTO_UPDATE_BEGINN") or "03:00").split(":"))
        dauer = max(60, min(int(settings_store.get("AUTO_UPDATE_DAUER_MIN") or 180), 720))
    except (TypeError, ValueError):
        return None
    for tage in (0, 1):
        beginn = (jetzt - timedelta(days=tage)).replace(hour=h, minute=m, second=0, microsecond=0)
        ende = beginn + timedelta(minutes=dauer)
        if beginn <= jetzt < ende:
            return beginn.date().isoformat(), int((ende - jetzt).total_seconds() // 60)
    return None


def ein() -> tuple[bool, bool]:
    return settings_store.get("AUTO_UPDATE_GATEWAY") is True, settings_store.get("AUTO_UPDATE_OS") is True


def gemerkt() -> dict:
    d = settings_store.get(KEY)
    return dict(d) if isinstance(d, dict) else {}


def _merken(d: dict) -> None:
    settings_store.update({KEY: d})


def _os_steht_an() -> bool:
    import os_inventar
    from pathlib import Path
    inv = os_inventar.inventar_lesen(Path(config.DATA_DIR)) or {}
    apt = inv.get("apt") if isinstance(inv.get("apt"), dict) else {}
    return bool(os_inventar.pakete_veraltet(str(apt.get("simulation") or "")))


def _mail(d: dict) -> None:
    try:
        import notification
        notification.send_auto_update(d)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Automatisches Update: Mail nicht gesendet: %s", exc)


def _abschliessen(d: dict) -> None:
    d["schritt"] = "fertig"
    _merken(d)
    if d.get("gateway") or d.get("os"):
        log.info("Automatisches Update der Nacht %s: Gateway %s, Betriebssystem %s", d.get("nacht"),
                 d.get("gateway") or "-", d.get("os") or "-")
        _mail(d)


def takt(jetzt: datetime | None = None) -> None:
    """Einmal in der Minute aus dem Scheduler."""
    import os_update
    import updater
    gw, os_ = ein()
    d = gemerkt()

    # Laufende Schritte zu Ende führen, auch nach dem Fenster und wenn die Automatik inzwischen aus ist.
    if d.get("schritt") == "gateway":
        s = updater.get_status()
        if s.get("state") == "running" or updater.TRIGGER.exists():
            return
        if s.get("state") == "success":
            d.update(gateway="eingespielt", gateway_fassung=config.VERSION, schritt="os_offen")
        else:
            d.update(gateway="gescheitert", gateway_text=str(s.get("log") or "")[:300].split("\n")[0])
            _abschliessen(d)
            return
        _merken(d)
    if d.get("schritt") == "os":
        s = os_update.stand()
        if s["state"] == "laeuft" or s["auftrag_liegt"]:
            return
        d.update(os="eingespielt" if s["state"] == "fertig" else "gescheitert", os_text=s["text"],
                 os_pakete=len(s["eingespielt"]), neustart_noetig=s["neustart_noetig"])
        _abschliessen(d)
        return

    if not (gw or os_):
        return
    f = fenster(jetzt)
    if not f:
        return
    nacht, rest = f
    if d.get("nacht") != nacht:
        d = {"nacht": nacht, "schritt": "start"}
    if d.get("schritt") == "start":
        d["schritt"] = "os_offen"
        if gw and rest >= GATEWAY_MIN:
            import update_stand
            kanal = update_stand._kanal()
            update_stand.merken(updater.check_update(kanal, config.VERSION))
            if ziel := update_stand.verfuegbar():
                erg = updater.request_update(VON, config.VERSION, channel=kanal)
                if erg.get("ok"):
                    d.update(schritt="gateway", gateway_ziel=ziel)
                    _merken(d)
                    log.info("Automatisches Update: Gateway %s → %s angestoßen", config.VERSION, ziel)
                    return
                d.update(gateway="gescheitert", gateway_text=str(erg.get("error") or "")[:300])
                _abschliessen(d)
                return
        _merken(d)
    if d.get("schritt") == "os_offen":
        if os_ and rest >= OS_MIN and updater.watcher_ok() and _os_steht_an():
            erg = os_update.anfordern(VON)
            if erg.get("ok"):
                d["schritt"] = "os"
                _merken(d)
                log.info("Automatisches Update: Pakete des Betriebssystems angestoßen")
                return
            d.update(os="nicht begonnen", os_text=str(erg.get("error") or "")[:300])
        _abschliessen(d)


def lage() -> dict:
    """Für die Karte: Einstellung und letzte Nacht."""
    gw, os_ = ein()
    return {"gateway": gw, "os": os_, "beginn": settings_store.get("AUTO_UPDATE_BEGINN") or "03:00",
            "dauer_min": settings_store.get("AUTO_UPDATE_DAUER_MIN") or 180, "letzte": gemerkt()}
