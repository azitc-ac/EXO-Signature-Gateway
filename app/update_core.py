"""Selbst-Update über Trigger-Dateien — Container-Seite.

WAS ES KANN
-----------
  * Die Fernversion wird vorrangig aus `data/.remote-version` gelesen, einer
    Datei, die das Watcher-Skript per `git fetch` befüllt. Das funktioniert
    auch für ein privates Repository, für das die GitHub-API 404 liefert.
  * Ein `HTTPError 404` wird abgefangen und erklärt, statt als rohes
    „Not Found“ zu erscheinen.

ABGRENZUNG
----------
Die HOST-Seite (`update-watcher.sh`, systemd-Unit) bleibt bewusst je Anwendung
getrennt: verschiedene Dienstnamen, Pfade und Compose-Projekte. Hier steckt nur
die Container-Seite.
"""
from __future__ import annotations

import json
import logging
import re
import urllib.error
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import config

log = logging.getLogger(__name__)

# Wie lange die Oberfläche pollt, bevor sie den Watcher für abwesend erklärt
WATCHER_TIMEOUT_S = 60
# Heartbeat älter als das → Watcher gilt als tot.
# 300 s deckt einen vollständigen `docker compose build`-Zyklus ab.
HEARTBEAT_MAX_AGE_S = 300

# Obergrenze für angezeigte Changelog-Einträge
MAX_CHANGELOG_ENTRIES = 25

# Update-Kanäle. In der Oberfläche heißen sie „Stabil“ und „Beta“; die Werte bleiben release und main, denn ein
# älterer Update-Dienst auf dem Host und eine zurückgeholte ältere Fassung kennen nur diese.
#   release → jüngstes Release-Tag (von Hand freigegeben)
#   main    → jeder Stand auf main
KANAELE = ("release", "main")


def kanal(wert: str) -> str:
    """Eingestellter Kanal → gültiger Kanal. `nightly` gibt es nicht mehr, sein Nachfolger ist Beta (main)."""
    return "main" if wert == "nightly" else wert if wert in KANAELE else "release"


def _version_tuple(v: str) -> tuple:
    """Sortierschlüssel: 1.18.7 < 1.19.0-beta.1 < 1.19.0-beta.2 < 1.19.0. Unlesbares sortiert ganz unten."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)(?:-beta(?:\.(\d+))?)?", str(v).strip())
    if not m:
        return (0,)
    teile = [int(x) for x in m.group(1).split(".")]
    teile += [0] * (3 - len(teile))
    return (*teile, 0, int(m.group(2) or 0)) if "-beta" in str(v) else (*teile, 1)


def _kopf_version(kopf: str) -> tuple | None:
    """Version aus einer Changelog-Überschrift „## v1.2.3 — …“; None ohne Nummer.

    Sammelköpfe wie „## v1.7.212–213“ zählen mit ihrer ersten Nummer.
    """
    m = re.match(r"## v(\d+\.\d+\.\d+(?:-beta(?:\.\d+)?)?)", kopf)
    return _version_tuple(m.group(1)) if m else None


class Updater:
    """Container-Seite des Selbst-Updates für eine Anwendung.

    Alles Anwendungsspezifische steckt in den Konstruktor-Argumenten; jede
    Anwendung hat ihre eigene Instanz.
    """

    def __init__(self, repo: str, user_agent: str, data_dir: str = ""):
        self.repo = repo
        self.user_agent = user_agent
        # Leer = Vorgabe aus der Konfiguration. NICHT `config.DATA_DIR` direkt
        # als Vorgabewert: der wuerde beim Import der Klasse eingefroren, und
        # eine spätere Änderung von `config.DATA_DIR` wirkte nicht.
        self.data = Path(data_dir or config.DATA_DIR)
        self.trigger = self.data / ".update-trigger"
        self.status_file = self.data / ".update-status"
        self.heartbeat = self.data / ".update-heartbeat"
        self.restart_trigger = self.data / ".restart-trigger"
        # Vom Watcher per `git fetch` befüllt. Primärquelle, weil sie auch für
        # private Repositorys funktioniert (GitHub-API liefert dort 404).
        self.remote_version_file = self.data / ".remote-version"

    # ── HTTP ────────────────────────────────────────────────────────────────
    def _get(self, url: str, timeout: int = 10, accept: str | None = None) -> str:
        kopf = {"User-Agent": self.user_agent}
        if accept:
            kopf["Accept"] = accept
        req = urllib.request.Request(url, headers=kopf)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode()

    def _repo_datei(self, pfad: str, ref: str = "main") -> str:
        """Inhalt einer Datei des Zweigs `ref` — über die API, NICHT über raw.

        `raw.githubusercontent.com` liefert über ein Auslieferungsnetz mit
        `max-age=300` aus. Direkt nach einer Veröffentlichung meldet die
        Prüfung dort bis zu fünf Minuten lang die VORIGE Fassung; "Bereits
        aktuell" ist dann schlicht falsch.

        Gegen raw wirken diese Mittel nicht; nur die API liefert den Stand
        des Repositorys:

            wechselnder Abfrageparameter  -> vorige Fassung (nicht im Schlüssel)
            Cache-Control: no-cache       -> vorige Fassung (ignoriert)
            Pragma: no-cache              -> vorige Fassung (ignoriert)
            API /contents                 -> aktueller Stand

        Die API hält nur 60s vor, wird für den Release-Kanal ohnehin benutzt,
        und ihr Kontingent (60/Stunde ohne Anmeldung) reicht für eine von Hand
        ausgelöste Prüfung. Grenze des Endpunkts sind 1 MB je Datei — der
        Changelog liegt bei rund 0,4 MB.
        """
        return self._get(
            f"https://api.github.com/repos/{self.repo}/contents/{pfad}?ref={ref}",
            accept="application/vnd.github.raw")

    # ── Versionsermittlung ──────────────────────────────────────────────────
    def read_remote_version(self) -> str | None:
        """Fernversion aus der Watcher-Datei. None, wenn nicht vorhanden/leer."""
        try:
            v = self.remote_version_file.read_text().strip()
            return v or None
        except OSError:
            return None

    def fetch_changelog_entries(self, from_version: str, to_version: str, ref: str = "main") -> list | None:
        """Changelog-Einträge mit from_version < Version ≤ to_version; None, wenn der Text nicht abrufbar ist.

        Abgleich über die Nummer in der Überschrift, nicht über die Anzahl:
        Nicht jede Version hat einen Eintrag (Änderungen an Doku, Tests oder
        Werkzeugen bekommen keinen). `ref` ist der Stand, der installiert wird:
        Eine Patch-Stable (1.18.1) entsteht auf dem Stable-Zweig, ihr Eintrag
        steht nicht im Changelog von `main`.
        """
        try:
            text = self._repo_datei("CHANGELOG.md", ref=ref)
        except Exception as exc:                                # noqa: BLE001
            logging.getLogger(__name__).info("Neuerungen nicht abrufbar: %s", exc)
            return None
        return self.changelog_eintraege(text, from_version, to_version)

    @staticmethod
    def changelog_eintraege(text: str, from_version: str, to_version: str) -> list:
        """Einträge mit from_version < Version ≤ to_version aus dem Text eines Changelogs."""
        entries: list[dict] = []
        header, body = "", []
        for line in text.splitlines():
            if line.startswith("## v"):
                if header:
                    entries.append({"header": header, "body": "\n".join(body).strip()})
                header, body = line, []
            elif header:
                body.append(line)
        if header:
            entries.append({"header": header, "body": "\n".join(body).strip()})
        von, bis = _version_tuple(from_version), _version_tuple(to_version)
        treffer = [e for e in entries
                   if (v := _kopf_version(e["header"])) is not None and von < v <= bis]
        return treffer[:MAX_CHANGELOG_ENTRIES]

    def _result(self, channel: str, current: str, latest: str | None,
                url: str = "", note: str = "", ref: str = "main",
                available: bool | None = ...) -> dict:      # type: ignore[assignment]
        """Ergebnis für die Oberfläche.

        ⚠️ `available` unterscheidet DREI Zustände, und die Oberfläche wertet
        alle drei aus (`_betrieb_aktualisierung.html`: `=== true` / `=== null` / sonst):
          True  → Update anbieten
          None  → Version NICHT ERMITTELBAR: Hinweis zeigen und die
                  Installations-Schaltfläche TROTZDEM sichtbar lassen
          False → aktuell bzw. nichts zu installieren → Schaltfläche verbergen

        None und False sind deshalb NICHT austauschbar. Würde man den Fall
        „privates Repository, Watcher hat noch keine Fernversion geschrieben" auf
        False abbilden, verschwände die Schaltfläche — der Betreiber könnte auf
        genau der Maschine kein Update mehr starten. Wer hier etwas ändert,
        prüfe zuerst die drei Zweige in `_betrieb_aktualisierung.html`.
        """
        if available is ...:
            available = (_version_tuple(latest) > _version_tuple(current)) if latest else None
        neues = self.fetch_changelog_entries(current, latest, ref=ref) if available is True and latest else []
        out = {
            "ok": True, "channel": channel, "current": current,
            "latest": latest, "available": available, "url": url,
            "changelog_entries": neues or [],
            "changelog_fehlt": neues is None,       # nicht abrufbar; eine leere Liste allein hieße „nichts Neues“
        }
        if note:
            out["note"] = note
        return out

    def check_update(self, channel: str, current_version: str) -> dict:
        """Neuere Version verfügbar?

        channel "main"    → VERSION-Datei des main-Branch
        channel "release" → jüngstes GitHub-Release (Tag)

        Rangfolge im main-Kanal: erst die lokale `.remote-version` (funktioniert
        auch für private Repos, kein API-Aufruf), dann die GitHub-API.
        """
        if channel not in KANAELE:
            return self._result(channel, current_version, None,
                                note=f"Unbekannter Kanal {channel!r}", available=False)
        if channel == "main":
            local = self.read_remote_version()
            if local:
                return self._result(channel, current_version, local)

        try:
            if channel == "release":
                data = json.loads(self._get(
                    f"https://api.github.com/repos/{self.repo}/releases/latest"))
                if "tag_name" not in data:
                    # available=False (nicht None): es GIBT nichts zu
                    # installieren, also soll die Schaltfläche verborgen bleiben.
                    return self._result(channel, current_version, None,
                                        note="Noch kein Release veröffentlicht",
                                        available=False)
                return self._result(channel, current_version,
                                    data["tag_name"].lstrip("v"),
                                    url=data.get("html_url", ""), ref=data["tag_name"])
            latest = self._repo_datei("VERSION", ref=channel).strip()
            return self._result(channel, current_version, latest, ref=channel)

        except urllib.error.HTTPError as e:
            if e.code == 404:
                # Privates Repo und der Watcher hat noch keine .remote-version
                # geschrieben. KEIN Fehler: das Update lässt sich trotzdem
                # anstoßen, nur die Vorabanzeige der Zielversion fehlt.
                return self._result(
                    channel, current_version, None,
                    note="Versionsprüfung nicht verfügbar (privates Repository, "
                         "Watcher hat noch keine Fernversion geschrieben). Das "
                         "Update kann trotzdem gestartet werden.")
            return {"ok": False, "error": f"GitHub: HTTP {e.code} {e.reason}",
                    "channel": channel}
        except urllib.error.URLError as e:
            return {"ok": False, "error": f"GitHub nicht erreichbar: {e.reason}",
                    "channel": channel}
        except Exception as e:
            return {"ok": False, "error": str(e), "channel": channel}

    def list_release_tags(self, limit: int = 30) -> list:
        """Veröffentlichte GitHub-Releases (Tag, Datum, URL), neueste zuerst.
        Für die Auswahl einer Zielversion (vor oder zurück) in der Oberfläche.

        Nur Stabil-Releases: kein Entwurf, kein Vorab-Release, Tag „v“ +
        Versionsnummer. Das Nightly-Archiv hängt an einem Vorab-Release
        (`nightly-archiv`), das sonst oben in der Liste stünde; gewählt,
        fände `stand-auschecken.sh` kein Tag `vnightly-archiv`."""
        try:
            data = json.loads(self._get(
                f"https://api.github.com/repos/{self.repo}/releases?per_page={limit}"))
        except Exception:
            return []
        return [
            {"version": rel["tag_name"].lstrip("v"),
             "published_at": rel.get("published_at", ""),
             "url": rel.get("html_url", ""),
             "name": rel.get("name") or rel["tag_name"]}
            for rel in data
            if not rel.get("draft") and not rel.get("prerelease")
            and re.fullmatch(r"v\d+(\.\d+)+", rel.get("tag_name") or "")
        ]

    def ziele(self, laufend: str) -> list:
        """Wohin sich im Kanal Stabil gezielt wechseln lässt: jede neuere stabile Fassung, und von einer Beta zurück auf
        die jüngste stabile. Von einer stabilen Fassung geht es nicht zurück: Einstellungen einer neueren Fassung kennt
        die ältere nicht."""
        alle = sorted(self.list_release_tags(), key=lambda r: _version_tuple(r["version"]), reverse=True)
        jetzt = _version_tuple(laufend)
        neuer = [{**r, "zurueck": False} for r in alle if _version_tuple(r["version"]) > jetzt]
        if neuer or not alle or _version_tuple(alle[0]["version"]) == jetzt:
            return neuer
        return [{**alle[0], "zurueck": True}]

    # ── Zustand und Auslöser ────────────────────────────────────────────────
    def get_status(self) -> dict:
        try:
            return json.loads(self.status_file.read_text())
        except Exception:
            return {"state": "idle"}

    def clear_status(self) -> None:
        try:
            self.status_file.unlink(missing_ok=True)
        except Exception:
            pass

    def _write_trigger(self, path: Path, payload: dict) -> dict:
        # 644 ist hier gewollt: die Datei wird vom
        # HOST-Watcher gelesen, der als anderer Benutzer läuft. Sie enthält
        # keine Geheimnisse (Auslöser, Zeitstempel, Zielversion) und geht
        # deshalb absichtlich NICHT über secure_io.
        try:
            # In einem Schritt: Der Wächter sieht alle paar Sekunden nach und läse sonst eine angefangene Datei.
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(payload))
            tmp.chmod(0o644)
            tmp.replace(path)
        except OSError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True}

    def request_update(self, requested_by: str, current_version: str,
                       channel: str = "main",
                       target_version: str | None = None, zusatz: dict | None = None) -> dict:
        """Trigger-Datei schreiben, damit der Host-Watcher das Update ausführt.

        target_version: im Kanal Stabil ein Release-Tag aus `ziele`; im Kanal Beta prüft die Anwendung das Ziel selbst
        (updater.py). None = jüngste. zusatz: weitere Felder des Auftrags.
        """
        if channel not in KANAELE:
            return {"ok": False, "error": f"Unbekannter Kanal {channel!r}"}
        if target_version and channel == "release" and target_version not in {z["version"] for z in self.ziele(current_version)}:
            return {"ok": False, "error": f"Ein Wechsel auf v{target_version} ist nicht möglich. Zurück geht es nur von einer "
                                          "Beta auf die letzte stabile Version. Ist die Liste leer, prüfe die Verbindung zu GitHub."}
        if self.get_status().get("state") == "running":
            return {"ok": False, "error": "Update läuft bereits"}
        payload = {
            "requested_by": requested_by,
            "requested_at": datetime.now(timezone.utc).isoformat(),
            "current_version": current_version,
            "channel": channel,
        }
        if target_version:
            payload["target_version"] = target_version
        payload.update(zusatz or {})
        return self._write_trigger(self.trigger, payload)

    def request_container_restart(self, requested_by: str) -> dict:
        """Neustart-Auslöser → Watcher führt `docker compose restart` aus."""
        if self.get_status().get("state") == "running":
            return {"ok": False, "error": "Update läuft bereits — bitte warten"}
        return self._write_trigger(self.restart_trigger, {
            "requested_by": requested_by,
            "requested_at": datetime.now(timezone.utc).isoformat(),
        })

    def watcher_ok(self) -> bool:
        """True, wenn der Host-Watcher kürzlich einen Heartbeat geschrieben hat."""
        try:
            age = datetime.now(timezone.utc).timestamp() - self.heartbeat.stat().st_mtime
            return age < HEARTBEAT_MAX_AGE_S
        except Exception:
            return False
