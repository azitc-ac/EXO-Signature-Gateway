"""Persistent log management: rotating file handler, cleanup, and search."""
import logging
import logging.handlers
import os
import re
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
import zoneinfo
import config

LOG_DIR = Path(config.DATA_DIR) / "logs"
_LOG_FILENAME = "app.log"
_ROTATED_RE = re.compile(r"app\.log\.(\d{4}-\d{2}-\d{2})(?:\.(\d+))?$")
# Je Tag eine Datei. Wird sie zu groß, folgen am selben Tag „.2“, „.3“ …; alle zusammen bleiben unter GESAMT_BYTES, die ältesten gehen
# zuerst. Sonst füllt eine Fehlerschleife die Platte, bevor die Frist in Tagen greift.
TEIL_BYTES = 100 * 1024 * 1024
GESAMT_BYTES = 1024 * 1024 * 1024

_LOG_FMT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
_DATE_FMT = "%Y-%m-%d %H:%M:%S"


class _TZFormatter(logging.Formatter):
    """Formatter that renders %(asctime)s in a configurable IANA timezone."""

    def __init__(self, tz_name: str = "UTC", *args, **kwargs):
        super().__init__(*args, **kwargs)
        try:
            self._tz = zoneinfo.ZoneInfo(tz_name)
        except Exception:
            self._tz = timezone.utc

    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, tz=self._tz)
        return dt.strftime(datefmt or _DATE_FMT)


def rotierte_dateien() -> list[Path]:
    """Abgeschlossene Protokolldateien, die neueste zuerst."""
    if not LOG_DIR.exists():
        return []
    paare = [(m, f) for f in LOG_DIR.iterdir() if (m := _ROTATED_RE.match(f.name))]
    return [f for m, f in sorted(paare, key=lambda p: (p[0][1], int(p[0][2] or 1)), reverse=True)]


class _Protokolldatei(logging.handlers.TimedRotatingFileHandler):
    def shouldRollover(self, record):
        if super().shouldRollover(record):
            return True
        try:
            return self.stream is not None and os.fstat(self.stream.fileno()).st_size >= TEIL_BYTES
        except (OSError, ValueError):
            return False

    def rotation_filename(self, default_name):
        # Ohne eigenen Namen ersetzte der zweite Wechsel eines Tages die Datei des ersten.
        name, n = default_name, 1
        while os.path.exists(name):
            n += 1
            name = f"{default_name}.{n}"
        return name

    def getFilesToDelete(self):
        return [str(f) for f in _zu_loeschen(self.backupCount)]


def _zu_loeschen(tage: int) -> list[Path]:
    """Zu alt oder über der Gesamtgröße. Die laufende Datei zählt mit und bleibt immer."""
    grenze = datetime.now(timezone.utc).timestamp() - tage * 86400
    summe, weg = 0, []
    try:
        summe = (LOG_DIR / _LOG_FILENAME).stat().st_size
    except OSError:
        pass
    for f in rotierte_dateien():
        try:
            stand = f.stat()
        except OSError:
            continue
        summe += stand.st_size
        if stand.st_mtime < grenze or summe > GESAMT_BYTES:
            weg.append(f)
    return weg


def abstuerze_festhalten() -> None:
    """Abbrüche ins Protokoll, die sonst nur auf stderr stehen: im Hauptprogramm, auch schon beim Start, und in Hintergrundfäden.

    So früh wie möglich aufrufen. Ist die Protokolldatei noch nicht offen, öffnet der Abbruch sie."""
    vorher, vorher_faden = sys.excepthook, threading.excepthook

    def _schreiben(text: str, art, wert, spur) -> None:
        root = logging.getLogger()
        if not any(isinstance(h, _Protokolldatei) for h in root.handlers):
            setup()
        logging.getLogger("absturz").critical(text, exc_info=(art, wert, spur))

    def haupt(art, wert, spur):
        try:
            if not issubclass(art, KeyboardInterrupt):
                _schreiben("Das Gateway ist abgebrochen", art, wert, spur)
                return
        except Exception:                                       # noqa: BLE001
            pass
        vorher(art, wert, spur)

    def faden(a):
        try:
            if a.exc_type is not SystemExit:
                _schreiben(f"Hintergrundaufgabe {a.thread.name if a.thread else '?'} abgebrochen", a.exc_type, a.exc_value, a.exc_traceback)
            return
        except Exception:                                       # noqa: BLE001
            pass
        vorher_faden(a)

    sys.excepthook, threading.excepthook = haupt, faden


def setup(retention_days: int = 30, tz_name: str = "UTC") -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    formatter = _TZFormatter(tz_name, _LOG_FMT, datefmt=_DATE_FMT)

    # Apply timezone formatter to all existing root handlers (e.g. StreamHandler
    # added by logging.basicConfig before this function runs).
    root = logging.getLogger()
    for h in root.handlers:
        h.setFormatter(formatter)

    handler = _Protokolldatei(
        filename=str(LOG_DIR / _LOG_FILENAME),
        when="midnight",
        backupCount=max(1, retention_days),
        encoding="utf-8",
        utc=False,
    )
    handler.setFormatter(formatter)
    root.addHandler(handler)
    _cleanup(retention_days)


def stufe_anwenden(wert: str | None = None) -> str:
    """Protokollstufe aus den Einstellungen auf den Wurzel-Logger anwenden —
    beim Start und sofort beim Speichern.

    basicConfig setzt die Stufe nur aus der Umgebungsvariable; ohne diesen
    Schritt erreichte die Einstellung in der Oberfläche nur uvicorn, und wer
    dort DEBUG wählte, bekam für den Mail-Handler weiterhin nur INFO."""
    import settings_store
    name = str(wert or settings_store.get("LOG_LEVEL") or "INFO").upper()
    stufe = getattr(logging, name, None)
    if not isinstance(stufe, int):
        name, stufe = "INFO", logging.INFO
    logging.getLogger().setLevel(stufe)
    # Diese Bibliotheken schreiben bei DEBUG je Verbindung Dutzende Zeilen ohne Nutzen für die Fehlersuche; Warnungen bleiben.
    for name_fremd in ("asyncio", "httpcore", "msal", "urllib3"):
        logging.getLogger(name_fremd).setLevel(max(stufe, logging.WARNING))
    # uvicorn liest die Stufe nur beim Start.
    for uv in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(uv).setLevel(stufe)
    return name


def _cleanup(retention_days: int) -> None:
    for f in _zu_loeschen(retention_days):
        try:
            f.unlink()
            logging.getLogger(__name__).info("Alte Protokolldatei gelöscht: %s", f.name)
        except OSError:
            pass


_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}")


def _norm_ts(v: str) -> str:
    """'2026-07-11T14:30' (datetime-local) → '2026-07-11 14:30' — lexikalisch
    vergleichbar mit dem Zeilen-Prefix des Log-Formats (%Y-%m-%d %H:%M:%S)."""
    return (v or "").strip().replace("T", " ")[:16]


def search(query: str, max_lines: int = 500,
           time_from: str = "", time_to: str = "") -> list[str]:
    """Log-Zeilen suchen (case-insensitive), optional auf einen Zeitraum
    eingegrenzt. Bei gesetztem Zeitraum darf query leer sein (alles im
    Zeitfenster). Zeilen ohne Zeitstempel (z.B. Traceback-Folgezeilen)
    passieren den Zeitfilter."""
    time_from, time_to = _norm_ts(time_from), _norm_ts(time_to)
    if not query and not (time_from or time_to):
        return []
    if not LOG_DIR.exists():
        return []
    pattern = re.compile(re.escape(query), re.IGNORECASE) if query else None

    _has_time_filter = bool(time_from or time_to)

    def _ts_in_range(ts: str) -> bool:
        if time_from and ts < time_from:
            return False
        if time_to and ts > time_to:
            return False
        return True

    results: list[str] = []

    # Collect all matching files: rotated (newest first) + current
    files = rotierte_dateien()
    current = LOG_DIR / _LOG_FILENAME
    if current.exists():
        files.insert(0, current)

    for f in files:
        try:
            matches: list[str] = []
            with f.open(encoding="utf-8", errors="replace") as fh:
                # Zeilen ohne Zeitstempel (Tracebacks, Uvicorn-Banner) erben
                # die Zeitraum-Entscheidung der letzten gestempelten Zeile
                in_range = not _has_time_filter
                for ln in fh:
                    if _has_time_filter and _TS_RE.match(ln):
                        in_range = _ts_in_range(ln[:16])
                    if in_range and (pattern is None or pattern.search(ln)):
                        matches.append(ln.rstrip("\n"))
            # From each file, take matches in reverse (newest lines first)
            results.extend(reversed(matches))
            if len(results) >= max_lines:
                break
        except Exception:
            pass

    return results[:max_lines]


def list_files() -> list[dict]:
    if not LOG_DIR.exists():
        return []
    result = []
    laufend = LOG_DIR / _LOG_FILENAME
    for f in rotierte_dateien() + ([laufend] if laufend.exists() else []):
        stat = f.stat()
        result.append({
            "name": f.name,
            "size_kb": round(stat.st_size / 1024, 1),
            "date": datetime.fromtimestamp(stat.st_mtime).strftime("%d.%m.%Y"),
        })
    return result
