"""TLS-Ausstellung als Hintergrundauftrag — die Antwort hängt nicht am Browser.

Let's Encrypt braucht je nach Weg 15 s bis mehrere Minuten (DNS-Verbreitung,
„processing“ bei der CA). Bis v1.13.17 hielt der POST die Verbindung so lange
offen. Mobile Browser schließen eine solche Anfrage nach rund 16 s; der Server
stellte trotzdem aus, die Antwort ging ins Leere, und die Seite zeigte einen
Fehler — bei der Staging-Probe sogar „kein neues Zertifikat, bitte erneut
versuchen“, obwohl die Probe bestanden war.

Jetzt startet der POST nur den Auftrag und antwortet sofort mit dessen Kennung.
Das Ergebnis (auch das einer Probe) liegt am Server in `DATA_DIR/tls_auftrag.json`
und ist über `GET /api/setup/tls/auftrag` abrufbar — von der Seite im Takt, nach
einem Abriss und beim Neuladen. Gilt für alle Ausstellwege der Oberfläche:
DNS-01 über die API, DNS-01 von Hand (Schritt 2) und HTTP-01 (certbot).

Es läuft höchstens EIN Auftrag zugleich (alle schreiben dieselbe Zertifikatsdatei).
Ein Auftrag, den ein Neustart unterbrochen hat, steht danach als Fehler da —
nicht ewig als „läuft“.
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import logging
import uuid
from pathlib import Path
from typing import Awaitable, Callable

import config

log = logging.getLogger(__name__)

LAEUFT, FERTIG, FEHLER = "laeuft", "fertig", "fehler"

# Kennung des Auftrags, der in DIESEM Prozess läuft, und seine Task (Referenz
# halten — sonst darf der Garbage Collector die Task einsammeln).
_aktiv: dict[str, asyncio.Task] = {}


def _datei() -> Path:
    return Path(config.DATA_DIR) / "tls_auftrag.json"


def _jetzt() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _schreiben(st: dict) -> None:
    import secure_io
    secure_io.write_secret_json(_datei(), st)


def _lesen() -> dict | None:
    import json
    try:
        return json.loads(_datei().read_text(encoding="utf-8"))
    except Exception:                                        # noqa: BLE001
        return None


class LaeuftSchon(Exception):
    def __init__(self, st: dict):
        super().__init__("Es läuft bereits eine Ausstellung.")
        self.stand = st


def starten(art: str, arbeit: Callable[[], Awaitable[dict]], *, von: str = "",
            staging: bool = False, erfolg_log: Callable[[dict], None] | None = None) -> dict:
    """Auftrag anlegen und im Hintergrund ausführen; liefert sofort den Stand.

    `arbeit()` liefert das Ergebnis-Wörterbuch der Ausstellung (hostnames,
    not_after, staging …) oder wirft. Eine `ValueError` gilt als fachlicher
    Fehler, alles andere als Fehler der CA bzw. des Providers — beide landen
    als Text im Stand."""
    laufend = stand()
    if laufend and laufend.get("zustand") == LAEUFT:
        raise LaeuftSchon(laufend)
    st = {"id": uuid.uuid4().hex[:12], "art": art, "staging": bool(staging),
          "zustand": LAEUFT, "gestartet": _jetzt(), "von": von}
    _schreiben(st)

    async def _lauf():
        try:
            ergebnis = await arbeit()
            if erfolg_log:
                erfolg_log(ergebnis)
            st.update(zustand=FERTIG, ergebnis=ergebnis)
        except asyncio.CancelledError:
            st.update(zustand=FEHLER, fehler="Abgebrochen (Dienst beendet).")
            raise
        except Exception as exc:                             # noqa: BLE001
            log.error("TLS-Auftrag %s (%s) fehlgeschlagen: %s", st["id"], art, exc)
            st.update(zustand=FEHLER, fehler=str(exc)[:2000])
        finally:
            st["beendet"] = _jetzt()
            try:
                _schreiben(st)
            finally:
                _aktiv.pop(st["id"], None)

    _aktiv[st["id"]] = asyncio.get_running_loop().create_task(_lauf())
    log.info("TLS-Auftrag %s gestartet (%s%s) von %s", st["id"], art,
             ", Testumgebung" if staging else "", von or "-")
    return dict(st)


def stand() -> dict | None:
    """Letzter Auftrag (oder None). Steht er auf „läuft“, ohne dass dieser
    Prozess ihn ausführt, hat ihn ein Neustart unterbrochen."""
    st = _lesen()
    if st and st.get("zustand") == LAEUFT and st.get("id") not in _aktiv:
        st.update(zustand=FEHLER, beendet=st.get("beendet") or _jetzt(),
                  fehler="Durch einen Neustart des Dienstes unterbrochen — bitte erneut starten.")
        try:
            _schreiben(st)
        except Exception:                                    # noqa: BLE001
            pass
    return st


def starten_antwort(art: str, arbeit: Callable[[], Awaitable[dict]], user: str, staging: bool,
                    erfolg_log: Callable[[dict], None] | None):
    """EIN Weg für alle Ausstellungen der Oberfläche: Auftrag starten, sofort
    antworten (202). Läuft schon einer, 409 mit dessen Stand (die Seite folgt ihm)."""
    from fastapi.responses import JSONResponse
    try:
        st = starten(art, arbeit, von=user, staging=staging, erfolg_log=erfolg_log)
    except LaeuftSchon as exc:
        return JSONResponse({"ok": False, "error": str(exc), "auftrag": exc.stand},
                            status_code=409)
    return JSONResponse({"ok": True, "auftrag": st}, status_code=202)
