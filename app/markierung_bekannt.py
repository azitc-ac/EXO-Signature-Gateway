"""Exchange kennt eigene Kopfzeilen je Postfach — die Schleifenmarkierung muss dort einmal angelegt sein.

WAS SONST GESCHIEHT
-------------------
Eigene X-Köpfe speichert Exchange im Postfach als benannte Eigenschaft. Kommt eine Mail per Graph `sendMail` mit MIME und
kennt das Postfach den Namen noch nicht, fällt der Kopf beim Versand weg, ohne Fehler. Ohne `X-Sig-Applied` greift die
Transportregel noch einmal, die Mail kommt zum Gateway zurück und wartet dort (graph_reinject, „RÜCKLAUF“) — bei solchen
Postfächern jede. MIME legt den Namen nie an, auch nicht beim fünften Mal. Ein Entwurf mit `internetMessageHeaders`
legt ihn an, danach bleibt der Kopf auch bei MIME erhalten.

Deshalb vor der ersten Mail eines Postfachs: einen Entwurf mit dem Kopf anlegen und gleich endgültig löschen. Gemerkt je
Kopfname und Adresse. Kommt trotzdem eine Mail zurück, legt der Aufrufer ihn mit `neu=True` noch einmal an.
"""
from __future__ import annotations

import json
import logging
import threading
import urllib.parse
from pathlib import Path

import config
import loop_detector
import secure_io

log = logging.getLogger(__name__)

GRAPH = "https://graph.microsoft.com/v1.0"
_DATEI = Path(config.DATA_DIR) / "markierung_bekannt.json"
_sperre = threading.Lock()
_bekannt: dict[str, set[str]] | None = None
_gerade: dict[str, threading.Lock] = {}


def _laden() -> dict[str, set[str]]:
    global _bekannt
    if _bekannt is None:
        try:
            d = json.loads(_DATEI.read_text("utf-8"))
            _bekannt = {str(k): {str(a) for a in v} for k, v in d.items()}
        except FileNotFoundError:
            _bekannt = {}
        except Exception as exc:                                    # noqa: BLE001 — schlimmstenfalls noch einmal anlegen
            log.warning("Merkliste der Markierung nicht lesbar, sie wird neu aufgebaut: %s", exc)
            _bekannt = {}
    return _bekannt


def _merken(name: str, adresse: str) -> None:
    with _sperre:
        d = _laden()
        d.setdefault(name, set()).add(adresse)
        try:
            secure_io.write_secret_json(_DATEI, {k: sorted(v) for k, v in d.items()})
        except OSError as exc:
            log.warning("Merkliste der Markierung nicht gespeichert: %s", exc)


def sicherstellen(client, token: str, adresse: str, neu: bool = False) -> bool:
    """Den Namen der Markierung in diesem Postfach anlegen, falls noch nicht geschehen. True = bekannt oder angelegt.
    Wirft nie: Scheitert es, geht die Mail trotzdem hinaus, und kommt sie zurück, wartet sie wie bisher."""
    import intern
    adresse = (adresse or "").strip().lower()
    if not intern.ist_intern(adresse):
        return False                                # fremder Absender: sendMail als er geht ohnehin nicht
    name = loop_detector.header_name()
    schluessel = name.lower()
    with _sperre:
        if not neu and adresse in _laden().get(schluessel, ()):
            return True
        eigene = _gerade.setdefault(adresse, threading.Lock())
    with eigene:                                    # zwei Mails desselben Postfachs: die zweite wartet, statt zu früh zu senden
        with _sperre:
            if not neu and adresse in _laden().get(schluessel, ()):
                return True
        if not _anlegen(client, token, adresse, name):
            return False
    _merken(schluessel, adresse)
    return True


def _anlegen(client, token: str, adresse: str, name: str) -> bool:
    kopf = {"Authorization": f"Bearer {token}"}
    basis = f"{GRAPH}/users/{urllib.parse.quote(adresse)}/messages"
    try:
        # Nicht der echte Wert: Der Entwurf soll nirgends als bearbeitete Mail gelten.
        r = client.post(basis, json={"subject": "Vorbereitung für das E-Mail-Gateway",
                                     "internetMessageHeaders": [{"name": name, "value": "x"}]}, headers=kopf)
        if r.status_code != 201:
            log.warning("Markierung in %s nicht vorbereitet: HTTP %s %s", adresse, r.status_code, (r.text or "")[:200])
            return False
        kennung = urllib.parse.quote(str(r.json().get("id") or ""), safe="")
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Markierung in %s nicht vorbereitet: %s", adresse, exc)
        return False
    try:
        # Endgültig: Ein einfaches Löschen legte den Entwurf sichtbar in „Gelöschte Elemente“.
        w = client.post(f"{basis}/{kennung}/permanentDelete", headers=kopf)
        if not 200 <= w.status_code < 300:
            w = client.delete(f"{basis}/{kennung}", headers=kopf)
        if not 200 <= w.status_code < 300:
            log.warning("Entwurf der Vorbereitung in %s nicht gelöscht: HTTP %s", adresse, w.status_code)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Entwurf der Vorbereitung in %s nicht gelöscht: %s", adresse, exc)
    log.info("Markierung in %s vorbereitet: Exchange behält sie ab jetzt beim Versand", adresse)
    return True
