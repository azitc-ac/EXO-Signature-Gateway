"""Selbst-Update des Gateways — Adapter auf den gemeinsamen Kern.

Die Logik steckt in `update_core.py`, dem gemeinsamen Kern für Gateway und Hub.
Hier stehen nur die
anwendungsspezifischen Werte und die bisherige Modul-API, damit die
Aufrufstellen unverändert bleiben.

Host-Seite: `exo-gateway-updater.service` liest `data/.update-trigger`, führt
`git pull` (bzw. `git checkout <tag>` im Release-Kanal) plus
`docker compose up -d --build` aus und schreibt `data/.update-status`.
"""

import base64
import hashlib
import json
import logging
import re
import time
from pathlib import Path

import config
import secure_io
from update_core import (              # noqa: F401  (Teil der Modul-API)
    HEARTBEAT_MAX_AGE_S,
    WATCHER_TIMEOUT_S,
    Updater,
    _version_tuple,
)

GITHUB_REPO = "azitc-ac/EXO-Signature-Gateway"


def selbst_bauen() -> bool:
    """„Immer auf diesem Rechner bauen“: Der Update-Dienst lädt nie ein fertiges Abbild, im Kanal Beta gilt der neueste Stand."""
    import settings_store
    return settings_store.get("UPDATE_SELBST_BAUEN") is True


# Woher Updates kommen. Dieselben Werte prüft update-watcher.sh; die Adresse steht dort fest (tools/spiegel_holen.sh).
QUELLEN = ("auto", "github", "spiegel")
DOWNLOAD_SEITE = "https://exogateway.zarenko.net/download"
# Derselbe Schlüssel wie in tools/ (dort liest ihn der Update-Dienst auf dem Host).
SCHLUESSEL = Path(__file__).with_name("release-schluessel.pem")
AENDERUNGEN_HOECHSTENS = 5_000_000


def _signatur_pruefen(text: str, signatur: str) -> None:
    from cryptography.hazmat.primitives.serialization import load_pem_public_key
    load_pem_public_key(SCHLUESSEL.read_bytes()).verify(base64.b64decode(signatur), text.encode())


def quelle() -> str:
    """„auto“: GitHub, und die Webseite nur, wenn GitHub nicht antwortet."""
    import settings_store
    wert = settings_store.get("UPDATE_QUELLE")
    return wert if wert in QUELLEN else "auto"


class _GatewayUpdater(Updater):
    """Kanal Beta: Neu ist erst, was die Prüfungen bestanden hat. Das steht in der Liste am Vorab-Release `beta-abbild`;
    dieselbe nimmt der Update-Dienst (stand-auschecken.sh). Hier dient sie nur der Anzeige, geprüft wird sie dort."""

    def _write_trigger(self, path, payload: dict) -> dict:
        if path == self.trigger:
            payload = {**payload, "quelle": quelle(), **({"selbst_bauen": True} if selbst_bauen() else {})}
            clear_status()                  # ein Ergebnis von vorher gilt nach einem neuen Auftrag nicht mehr
        return super()._write_trigger(path, payload)

    def _beta_liste(self, version: str) -> str:
        """Commit der Beta `version` aus ihrer signierten Liste (IMAGE-DIGESTS-<version>, sonst IMAGE-DIGESTS mit
        derselben Fassung), wie tools/abbild_holen.sh; "" wenn es keine gültige gibt. Der Update-Dienst prüft selbst noch
        einmal, das hier ist die Rückmeldung am Knopf."""
        basis = f"https://github.com/{self.repo}/releases/download/beta-abbild/"
        for name in (f"IMAGE-DIGESTS-{version}", "IMAGE-DIGESTS"):
            try:
                liste, sig = self._get(basis + name), self._get(basis + name + ".sig")
                liste, sig = (x.decode("utf-8", "replace") if isinstance(x, bytes) else x for x in (liste, sig))
                _signatur_pruefen(liste, sig.strip())
                werte = dict(z.split(" ", 1) for z in liste.splitlines() if " " in z)
                if werte.get("version") == version and werte.get("kanal") == "beta" \
                        and re.fullmatch(r"[0-9a-f]{40}", werte.get("commit", "")):
                    return werte["commit"]
            except Exception as exc:                            # noqa: BLE001 — dann die nächste Liste
                logging.getLogger(__name__).info("Liste %s nicht verwendbar: %r", name, exc)
        return ""

    def request_update(self, requested_by: str, current_version: str, channel: str = "main",
                       target_version: str | None = None, zurueck: bool = False) -> dict:
        """Kanal Beta mit Ziel: genau diese Beta (stand-auschecken.sh). Zurück auf eine ältere nur mit `zurueck`, das die
        Oberfläche erst setzt, wenn der Hinweis zum Zurück stand und der Knopf „Zurück auf …“ gedrückt wurde."""
        if channel != "main" or not target_version:
            return super().request_update(requested_by, current_version, channel=channel, target_version=target_version)
        ziel = target_version.strip().removeprefix("v")
        if not re.fullmatch(r"\d+(\.\d+)+-beta\.\d+", ziel):
            return {"ok": False, "error": "Eine bestimmte Beta heißt etwa 1.20.0-beta.52."}
        if stufe() < 9:
            return {"ok": False, "error": "Der Update-Dienst auf dem Host ist älter. " + dienst_fehlt()
                    + " Aktualisiere zuerst auf die jüngste Beta."}
        if quelle() == "spiegel":
            return {"ok": False, "error": "Eine bestimmte Beta gibt es nur bei GitHub. Die Webseite bietet die jüngste an."}
        if ziel == current_version:
            return {"ok": False, "error": f"v{ziel} läuft bereits."}
        aelter = _version_tuple(ziel) < _version_tuple(current_version)
        if aelter and not zurueck:
            return {"ok": False, "error": f"v{ziel} ist älter als v{current_version}. Zurück geht es nur über den Knopf "
                                          f"„Zurück auf v{ziel}“."}
        if not self._beta_liste(ziel):
            return {"ok": False, "error": f"Beta v{ziel} ist für diese Fassung nicht verfügbar: Es gibt keine geprüfte Liste mit "
                                          "gültiger Signatur dazu. Einzeln wählbar sind Betas ab 1.20.0-beta.52."}
        return super().request_update(requested_by, current_version, channel=channel, target_version=ziel,
                                      zusatz={"zurueck": True} if aelter else None)

    def list_release_tags(self, limit: int = 30) -> list:
        """Eine bestimmte Version gibt es nur bei GitHub; die Webseite bietet je Kanal die neueste."""
        return [] if quelle() == "spiegel" else super().list_release_tags(limit)

    def _aenderungen_der_seite(self, werte: dict, von: str, bis: str) -> list | None:
        """Neuerungen zu dem, was die Webseite anbietet; None, wenn sie fehlen. Adresse und Prüfsumme stehen in der signierten
        Liste, sonst könnte jemand über die Webseite fremden Text in dieses Fenster bringen."""
        try:
            adresse, summe, groesse = werte["aenderungen"].split(" ")
            if not re.fullmatch(r"https://[A-Za-z0-9./_-]+", adresse) or not 0 < int(groesse) <= AENDERUNGEN_HOECHSTENS:
                raise ValueError("Angabe unbrauchbar")
            text = self._get(adresse)
            if hashlib.sha256(text.encode()).hexdigest() != summe:
                raise ValueError("Prüfsumme stimmt nicht")
            return self.changelog_eintraege(text, von, bis)
        except Exception as exc:                            # noqa: BLE001 — das Update geht auch ohne
            logging.getLogger(__name__).info("Neuerungen von der Webseite nicht abrufbar: %r", exc)
            return None

    def _download_seite(self, channel: str, current_version: str) -> dict:
        """Was die Webseite anbietet. Vor dem Einspielen prüft der Update-Dienst die Signatur noch einmal selbst."""
        ordner, kanal = ("stabil", "stable") if channel == "release" else ("beta", "beta")
        try:
            liste = self._get(f"{DOWNLOAD_SEITE}/{ordner}/SPIEGEL")
            _signatur_pruefen(liste, self._get(f"{DOWNLOAD_SEITE}/{ordner}/SPIEGEL.sig"))
            werte = dict(z.split(" ", 1) for z in liste.splitlines() if " " in z)
            version = werte.get("version", "")
            if werte.get("kanal") != kanal or not re.fullmatch(r"\d+(\.\d+)+(-beta\.\d+)?", version):
                raise ValueError("Liste unvollständig")
        except Exception as exc:                            # noqa: BLE001
            logging.getLogger(__name__).info("Webseite nicht lesbar: %r", exc)
            return {"ok": False, "error": "Die Webseite ist nicht erreichbar oder bietet in diesem Kanal nichts an.", "channel": channel}
        neuer = _version_tuple(version) > _version_tuple(current_version)
        neues = self._aenderungen_der_seite(werte, current_version, version) if neuer else []
        # `available` erst danach, sonst fragte _result bei GitHub nach den Neuerungen.
        return {**self._result(channel, current_version, version, available=False), "available": neuer, "herkunft": "spiegel",
                "changelog_entries": neues or [], "changelog_fehlt": neues is None}

    def check_update(self, channel: str, current_version: str) -> dict:
        """Kanal Beta bietet das Neuere von Beta und Stabil an: 1.20.0 folgt auf 1.20.0-beta.x, und eine Beta-Installation
        soll die fertige Fassung bekommen, ohne den Kanal zu wechseln. Der Kanal bleibt dabei „main“; `stabil` sagt, dass
        der Update-Dienst das Stabil-Tag nimmt (stand-auschecken.sh, tools/spiegel_holen.sh entscheiden dasselbe selbst).
        Fällt eine der beiden Abfragen aus, gilt die andere."""
        if channel != "main" or stufe() < 7:              # ein älterer Update-Dienst nähme im Kanal Beta nie das Stabil-Tag
            return self._einzeln(channel, current_version)
        beta, stabil = self._einzeln("main", current_version), self._einzeln("release", current_version)
        if not stabil.get("ok") or not stabil.get("latest"):
            return beta
        if beta.get("ok") and beta.get("latest") and _version_tuple(beta["latest"]) >= _version_tuple(stabil["latest"]):
            return beta
        return {**stabil, "channel": "main", "stabil": True}

    def _einzeln(self, channel: str, current_version: str) -> dict:
        if quelle() == "spiegel":
            return self._download_seite(channel, current_version)
        ergebnis = self._github(channel, current_version)
        if not ergebnis.get("ok") and quelle() == "auto":
            ersatz = self._download_seite(channel, current_version)
            if ersatz.get("ok"):
                return ersatz
        return _verstaendlich(ergebnis)

    def _repo_datei(self, pfad: str, ref: str = "main") -> str:
        """Der Kanal Beta heißt intern „main“, seine Stände liegen auf dem Zweig beta (siehe stand-auschecken.sh)."""
        return super()._repo_datei(pfad, ref="beta" if ref == "main" else ref)

    def _github(self, channel: str, current_version: str) -> dict:
        if channel == "main" and not selbst_bauen():
            try:
                liste = self._get(f"https://github.com/{self.repo}/releases/download/beta-abbild/IMAGE-DIGESTS")
                if isinstance(liste, bytes):
                    liste = liste.decode("utf-8", "replace")
                werte = dict(z.split(" ", 1) for z in liste.splitlines() if " " in z)
                if re.fullmatch(r"\d+(\.\d+)+(-beta\.\d+)?", werte.get("version", "")) and re.fullmatch(r"[0-9a-f]{40}", werte.get("commit", "")):
                    return self._result(channel, current_version, werte["version"], ref=werte["commit"])
            except Exception as exc:                            # noqa: BLE001 — dann die Spitze des Zweigs
                logging.getLogger(__name__).info("Geprüfter Beta-Stand nicht lesbar: %s", exc)
        ergebnis = super().check_update(channel, current_version)
        if "rate limit" in str(ergebnis.get("error", "")).lower():
            ergebnis["error"] = ("GitHub beantwortet von deiner Internet-Adresse aus gerade keine weiteren Abfragen. "
                                 "Versuch es in einer Stunde noch einmal.")
        return ergebnis


_updater = _GatewayUpdater(repo=GITHUB_REPO, user_agent="EXO-Gateway/1")

# Pfade — nur zur Diagnose von außen; die Schreibvorgänge laufen über die
# Methoden unten.
TRIGGER = _updater.trigger
STATUS = _updater.status_file
HEARTBEAT = _updater.heartbeat
# Wie in update-watcher.sh: ab 3 prüft der Dienst den Start und nimmt sonst zurück, ab 4 startet er den Host neu,
# ab 5 baut er auf Wunsch immer selbst, ab 6 holt er Updates auch von der Webseite, ab 7 nimmt er im Kanal Beta eine neuere
# Stabil-Fassung, ab 8 trennt er Programm und Daten (tools/daten_trennung.py), ab 9 spielt er eine benannte Beta ein,
# ab 10 sichert er vor jedem Update, ab 11 spielt er Pakete des Betriebssystems ein (os_update.py).
HELFER_STUFE = 11


def stufe() -> int:
    """Stufe des Update-Dienstes auf dem Host, 0 = unbekannt oder älter als die Angabe. Er liest sein Skript nur beim
    Start; nach einem Wechsel des Stands von Hand arbeitet der alte weiter. Der heutige schreibt mit jedem Lebenszeichen
    auch seine Stufe. Ein älterer lässt eine vorhandene Datei liegen, sie wird dann älter als das Lebenszeichen."""
    leben = _updater.heartbeat
    marke = leben.with_name(".update-helfer")
    try:
        if leben.stat().st_mtime - marke.stat().st_mtime > HEARTBEAT_MAX_AGE_S:
            return 0
        return int(marke.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


def dienst_veraltet() -> bool:
    """Läuft auf dem Host noch ein älterer Update-Dienst?"""
    return stufe() < HELFER_STUFE


def dienst_fehlt() -> str:
    """Was der ältere Update-Dienst nicht kann, in einem Satz; leer, wenn er aktuell ist."""
    if not dienst_veraltet():
        return ""
    return ("Startet eine neue Fassung nicht, nimmt er sie nicht zurück." if stufe() < 3
            else "Er kann den Host noch nicht neu starten." if stufe() < 4
            else "Er holt Updates nur von GitHub, nicht von der Webseite." if stufe() < 6
            else "Im Kanal Beta nimmt er keine neuere Stabil-Fassung." if stufe() < 7
            else "Er trennt Programm und Daten noch nicht." if stufe() < 8
            else "Er spielt noch keine bestimmte Beta ein, nur die jüngste." if stufe() < 9
            else "Er sichert die Daten vor einem Update noch nicht." if stufe() < 10
            else "Er spielt noch keine Pakete des Betriebssystems ein.")


def _verstaendlich(ergebnis: dict) -> dict:
    """Statt „[Errno 111] Connection refused“ sagen, was zu tun ist. Der genaue Grund steht im Protokoll."""
    fehler = str(ergebnis.get("error") or "")
    if ergebnis.get("ok") or not fehler:
        return ergebnis
    logging.getLogger(__name__).warning("Suche nach Updates gescheitert: %s", fehler)
    if fehler.startswith("GitHub nicht erreichbar"):
        if quelle() == "auto":
            text = ("Weder GitHub noch die Webseite exogateway.zarenko.net ist erreichbar. Prüfe, ob der Server ins Internet kommt "
                    "und die Firewall beide auf Port 443 zulässt. Dein Gateway läuft unverändert weiter.")
        else:
            text = ("GitHub ist nicht erreichbar. Prüfe die Firewall (github.com und api.github.com, Port 443) oder stell die Quelle "
                    "in den erweiterten Einstellungen auf „Automatisch“, dann hilft die Webseite aus. Dein Gateway läuft unverändert weiter.")
    elif re.match(r"GitHub: HTTP (403|429)\b", fehler):
        text = "GitHub nimmt von dieser Adresse gerade keine Anfragen mehr an. Versuch es in einer Stunde noch einmal."
    else:
        return ergebnis
    return {**ergebnis, "error": text}


RESTART_TRIGGER = _updater.restart_trigger

# Bisherige Funktionsnamen unverändert weiterreichen.
check_update = _updater.check_update
list_release_tags = _updater.list_release_tags
ziele = _updater.ziele
get_status = _updater.get_status
request_update = _updater.request_update


AUFTRAG_FRIST_S = 120      # so lange darf ein Auftrag liegen, bis der Update-Dienst ihn abholt (er sieht alle 5 s nach)


def _liegender_auftrag(d: dict) -> dict | None:
    """Liegt der Auftrag noch, läuft das Update aus Sicht der Seite schon. Holt der Dienst ihn nicht ab, wird er nach
    der Frist zurückgezogen, mit einem Satz statt eines ewigen „läuft“."""
    if d.get("state") == "running":
        return None
    try:
        alter = time.time() - _updater.trigger.stat().st_mtime
    except OSError:
        return None
    if alter < AUFTRAG_FRIST_S:
        return {"state": "running", "log": "Der Auftrag liegt beim Update-Dienst, er holt ihn in wenigen Sekunden ab."}
    try:
        _updater.trigger.unlink()
    except OSError:
        pass
    logging.getLogger(__name__).warning("Update-Auftrag nach %d s nicht abgeholt, zurückgezogen", int(alter))
    return {"state": "error", "log": f"Der Update-Dienst hat den Auftrag nach {AUFTRAG_FRIST_S // 60} Minuten nicht "
            "abgeholt. Das Update wurde nicht begonnen, es wurde nichts geändert. Läuft der Dienst auf dem Host? "
            "Sieh nach mit: systemctl status exo-gateway-updater"}


def status_fuer(laufend: str) -> dict:
    """Status des Update-Dienstes für die Seite. Ein liegender Auftrag zählt als laufend. Ein Erfolg, dessen neue Fassung nicht die ist, die gerade läuft (etwa nach
    einem Wechsel des Stands von Hand), ist ein alter: Er wird still als gelesen abgelegt statt als „Update erfolgreich“
    gezeigt. Verglichen wird mit der Fassung dieses Prozesses, nicht mit der einer offenen Seite, die direkt nach dem
    Update noch die alte trägt."""
    d = get_status()
    liegt = _liegender_auftrag(d)
    if liegt:
        return liegt
    nachher = str(d.get("version_after") or "").strip().removeprefix("v")
    if d.get("state") == "success" and nachher and nachher != str(laufend).strip().removeprefix("v"):
        logging.getLogger(__name__).info("Alter Update-Erfolg auf v%s abgelegt, es läuft v%s", nachher, laufend)
        clear_status()                                  # derselbe Weg wie „gelesen“ im Dialog, bleibt als „Letztes Update“
        return {"state": "idle"}
    return d
request_container_restart = _updater.request_container_restart
auftrag_schreiben = _updater._write_trigger      # weitere Aufträge an den Update-Dienst (host_neustart)
watcher_ok = _updater.watcher_ok

LETZTES = Path(config.DATA_DIR) / "update_letztes.json"
SICHERUNG_STAND = Path(config.DATA_DIR) / ".vor-update-sicherung"   # schreibt update-watcher.sh (Stufe 10)


def sicherung_vor_update() -> str:
    """Die Sicherungen des Update-Dienstes vor jedem Update, in einem Satz; "" ohne Angabe (älterer Dienst)."""
    try:
        d = json.loads(SICHERUNG_STAND.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(d, dict) or not d.get("ok") or not isinstance(d.get("liste"), list):
        return ""
    satz = (f"Vor jedem Update sichert der Update-Dienst Einstellungen und Daten auf dem Host, in {d.get('ordner', '?')}"
            f" (höchstens {d.get('halten', '?')}, je höchstens {d.get('frist_tage', '?')} Tage alt).")
    if not d["liste"]:
        return satz + " Noch keine Sicherung."
    neu = d["liste"][0] if isinstance(d["liste"][0], dict) else {}
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})\d{2}", str(neu.get("zeit", "")))
    wann = f"{m[3]}.{m[2]}.{m[1]} {m[4]}:{m[5]}" if m else "?"
    return satz + f" Zuletzt am {wann} vor dem Update von v{neu.get('von', '?')}, {len(d['liste'])} vorhanden."


def weg(log: str) -> str:
    """Wie die neue Fassung auf den Host kam, in einem Satz; "" bei einem Protokoll ohne Angabe (älterer Update-Dienst)."""
    if re.search(r"^Fertiges Abbild v\S+ von \S+ verwendet", log or "", re.M):
        return "Fertiges Abbild geladen."
    if re.search(r"^Fertiges Abbild v\S+ aus dem Offline-Paket verwendet", log or "", re.M):
        return "Aus dem Offline-Paket eingespielt."
    if re.search(r"^Fertiges Abbild v\S+ von der Webseite verwendet", log or "", re.M):
        return "Von der Webseite geladen."
    if m := re.search(r"^Fertiges Abbild nicht verwendet: (.*?) — Selbstbau$", log or "", re.M | re.S):
        if m.group(1) == "so eingestellt":
            return "Auf dem Host selbst gebaut, wie eingestellt."
        # „nicht abrufbar“ allein kann auch am Netz oder am Host liegen: Nur ein 404 heißt, dass es das Abbild nicht gab.
        if re.search(r"gehört zu Fassung|\berror: 404\b|HTTP Error 404", m.group(1)):
            return "Auf dem Host selbst gebaut: Das fertige Abbild dieser Version gab es noch nicht."
        return "Auf dem Host selbst gebaut, weil kein fertiges Abbild zu holen war: " + " ".join(m.group(1).split())[-200:]
    return ""


_ERGEBNIS_FELDER = ("state", "finished", "version_before", "version_after", "channel")


def _ergebnis(d: dict) -> dict:
    """Was von einem abgeschlossenen Update bleibt, gleich ob ungelesen in der Statusdatei oder abgelegt."""
    return {**{k: d.get(k) for k in _ERGEBNIS_FELDER}, "log": str(d.get("log") or "")[-20000:]}


def clear_status() -> None:
    """Der Dialog ist gelesen. Das Ergebnis bleibt als „Letztes Update“ stehen, die Statusdatei räumt den Platz fürs nächste."""
    d = get_status()
    if d.get("state") in ("success", "error"):
        secure_io.write_secret_json(LETZTES, _ergebnis(d))
    _updater.clear_status()


def letztes() -> dict | None:
    """Das zuletzt abgeschlossene Update für die Anzeige, None ohne Aufzeichnung. Liegt ein Ergebnis noch ungelesen in
    der Statusdatei, ist es das letzte: abgelegt wird es erst, wenn der Dialog geschlossen oder ein neuer Auftrag
    erteilt wird."""
    import settings_store
    offen = get_status()
    if offen.get("state") in ("success", "error"):
        d = _ergebnis(offen)
    else:
        try:
            d = json.loads(LETZTES.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    if not isinstance(d, dict):
        return None
    return {**d, "zeit": settings_store.ortszeit(d.get("finished")), "weg": weg(d.get("log") or "")}
