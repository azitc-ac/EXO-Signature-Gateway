"""Einwilligung: Darf das Gateway im Namen eines Postfachinhabers handeln?

Für den Bezug eines Zertifikats tut das Gateway zweierlei, das der
Postfachinhaber sonst selbst täte:

1. **lesen** — es liest die Mail der Zertifizierungsstelle in SEINEM Postfach
   (CASTLE: die Challenge; Hub-Anbieter: den Bestätigungslink);
2. **im Namen** — es antwortet bzw. bestätigt in seinem Namen gegenüber der
   Zertifizierungsstelle (CASTLE: Antwortmail ALS die Adresse; Hub: Klick auf
   den Bestätigungslink).

Beides braucht einen Rechtsgrund. Der Haken `auto_confirm` aus Fassungen bis
v1.10.34 nannte den Umfang nicht und galt nicht für alle Bezugswege; ein
gesetzter Haken gilt deshalb NICHT als Einwilligung.

Zwei Wege zur Einwilligung:

* **Administrator** — bewusst, mit genanntem Umfang (`von="admin:<kennung>"`),
  auch für Sammelläufe und die Automatik beim Aktivieren (`von="automatik"`).
* **Postfachinhaber** — per Mail: einmaliger Link → Bestätigungsseite mit zwei
  getrennten Zustimmungen und echtem Knopf (POST). Ein Mail-Scanner, der Links
  vorab öffnet, löst so nichts aus. Erst nach der Zustimmung wird bestellt —
  bei CASTLE kann nur das Gateway die Challenge beantworten (die Antwort hängt
  am ACME-Kontoschlüssel), ein Warten auf den Inhaber gibt es dort nicht.

Gespeichert in einer eigenen Datei (600), nicht in settings.json: Anfragen
entstehen auch im Hintergrund (Verlängerung), und settings_store darf nur der
Web-Prozess schreiben. Tokens liegen nur als SHA-256 darin.

Durchgesetzt wird an den Kernstellen (acme_state, hub_orders) über
`liegt_vor()` — nicht in der Oberfläche, sonst ginge ein zweiter Weg daran
vorbei.
"""
from __future__ import annotations

import hashlib
import json
import logging
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import secure_io

log = logging.getLogger(__name__)

# Wortlaut-Fassung. Steigt sie, gelten frühere Einwilligungen nicht mehr.
FASSUNG = 1
UMFANG = ("lesen", "im_namen")
ANFRAGE_GUELTIG_TAGE = 7

_lock = threading.Lock()


def _pfad() -> Path:
    return Path(config.DATA_DIR) / "einwilligungen.json"


def _laden() -> dict:
    try:
        d = json.loads(_pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d.setdefault("erteilt", {})
    d.setdefault("anfragen", {})
    return d


def _speichern(d: dict) -> None:
    secure_io.write_secret_json(_pfad(), d)


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _norm(email: str) -> str:
    return (email or "").strip().lower()


# ── Erteilte Einwilligungen ──────────────────────────────────────────────────

def liegt_vor(email: str) -> dict | None:
    """Die geltende Einwilligung (beide Teile, aktuelle Fassung) oder None."""
    e = _laden()["erteilt"].get(_norm(email))
    if not e or e.get("fassung") != FASSUNG or set(e.get("umfang") or []) != set(UMFANG):
        return None
    return e


def erteilen(email: str, von: str) -> dict:
    """Einwilligung festhalten. `von`: "nutzer", "admin:<kennung>" oder "automatik"."""
    eintrag = erteilen_viele([email], von)
    log.info("Einwilligung erteilt: %s (von %s, Fassung %s)", _norm(email), von, FASSUNG)
    return eintrag


def erteilen_viele(adressen, von: str) -> dict:
    """Einwilligung für viele Adressen in EINEM Schreibvorgang festhalten (Rückgabe: der Eintrag).

    Eine Schleife über `erteilen()` schriebe die ganze Datei je Adresse neu und baute je Adresse die
    Anfragenliste neu auf: O(N²) statt eines einzigen Schreibvorgangs."""
    eintrag = {"fassung": FASSUNG, "umfang": list(UMFANG),
               "am": _jetzt().isoformat(timespec="seconds"), "von": von}
    normiert = {_norm(a) for a in adressen}
    with _lock:
        d = _laden()
        for a in normiert:
            d["erteilt"][a] = dict(eintrag)
        # Offene Anfragen für diese Adressen sind damit erledigt.
        d["anfragen"] = {h: a for h, a in d["anfragen"].items() if a.get("email") not in normiert}
        _speichern(d)
    return eintrag


def widerrufen(email: str, von: str = "") -> bool:
    with _lock:
        d = _laden()
        weg = d["erteilt"].pop(_norm(email), None)
        if weg is not None:
            _speichern(d)
    if weg is not None:
        log.info("Einwilligung widerrufen: %s (%s)", _norm(email), von or "?")
    return weg is not None


def vergessen(email: str) -> None:
    """Das Postfach wird hier entfernt: Einwilligung und offene Anfrage löschen, ein verschickter Link gilt nicht mehr."""
    with _lock:
        d = _laden()
        d["erteilt"].pop(_norm(email), None)
        d["anfragen"] = {h: a for h, a in d["anfragen"].items() if a.get("email") != _norm(email)}
        _speichern(d)


# ── Anfragen an den Postfachinhaber ──────────────────────────────────────────

def offene_anfrage(email: str) -> dict | None:
    """Noch gültige Anfrage für diese Adresse (ohne Token) oder None."""
    jetzt = _jetzt().isoformat()
    for a in _laden()["anfragen"].values():
        if a.get("email") == _norm(email) and a.get("ablauf", "") > jetzt:
            return a
    return None


def anfrage_erstellen(email: str, anbieter: str, terms_at: str = "", von: str = "") -> str:
    """Neue Anfrage; liefert das Token für den Link. Eine ältere Anfrage für
    dieselbe Adresse verfällt (nur ein Link gilt)."""
    token = secrets.token_urlsafe(32)
    jetzt = _jetzt()
    with _lock:
        d = _laden()
        d["anfragen"] = {h: a for h, a in d["anfragen"].items()
                         if a.get("email") != _norm(email) and a.get("ablauf", "") > jetzt.isoformat()}
        d["anfragen"][_hash(token)] = {
            "email": _norm(email), "anbieter": anbieter, "terms_at": terms_at,
            "von": von, "erstellt": jetzt.isoformat(timespec="seconds"),
            "ablauf": (jetzt + timedelta(days=ANFRAGE_GUELTIG_TAGE)).isoformat(timespec="seconds"),
        }
        _speichern(d)
    return token


def anfrage_lesen(token: str) -> dict | None:
    """Die Anfrage zu einem Token, wenn sie gilt — ändert NICHTS (GET-sicher)."""
    if not token:
        return None
    a = _laden()["anfragen"].get(_hash(token))
    if not a or a.get("ablauf", "") <= _jetzt().isoformat():
        return None
    return a


def anfrage_beantworten(token: str, zustimmung: bool) -> dict | None:
    """Anfrage einlösen (einmalig). Liefert die Anfrage, oder None, wenn sie
    nicht (mehr) gilt. Bei Zustimmung wird die Einwilligung festgehalten."""
    with _lock:
        d = _laden()
        a = d["anfragen"].pop(_hash(token), None) if token else None
        if not a or a.get("ablauf", "") <= _jetzt().isoformat():
            if a is not None:
                _speichern(d)
            return None
        if zustimmung:
            d["erteilt"][a["email"]] = {"fassung": FASSUNG, "umfang": list(UMFANG),
                                        "am": _jetzt().isoformat(timespec="seconds"), "von": "nutzer"}
        _speichern(d)
    log.info("Einwilligungsanfrage für %s %s", a["email"],
             "angenommen" if zustimmung else "abgelehnt")
    return a


def zustand(email: str) -> dict:
    """Für die Oberfläche: erteilt (von, am) | angefragt (erstellt, ablauf) | fehlt."""
    e = liegt_vor(email)
    if e:
        return {"zustand": "erteilt", "von": e.get("von", ""), "am": e.get("am", "")}
    a = offene_anfrage(email)
    if a:
        return {"zustand": "angefragt", "erstellt": a.get("erstellt", ""), "ablauf": a.get("ablauf", "")}
    return {"zustand": "fehlt"}


def verlangen(email: str) -> None:
    """Sperre VOR jeder Bestellung, für alle Bezugswege (CASTLE und Hub).

    Überall gilt: erst die Zustimmung, dann die Bestellung — auch auf dem
    Hub-Weg, bei dem der Inhaber sonst den Link der Zertifizierungsstelle selbst
    klicken müsste. Wirft
    `acme_state.EinwilligungFehlt` — alle Aufrufer (Einzelbestellung,
    Sammellauf, Verlängerung) fangen sie und fragen den Inhaber an.

    Davor: Kann das Gateway das Postfach überhaupt lesen? Ein
    Hybrid-Nutzer ohne Anbindung an Exchange lokal hat kein Postfach, das
    Graph erreicht — die Bestellung entstünde (und kostete), die Mail der CA
    bliebe ungelesen. Dann `acme_state.EnrollmentNotAllowed` mit dem Grund
    (`ews_onprem.bezug_sperre`) — eine Einwilligung des Inhabers änderte daran
    nichts, deshalb NICHT EinwilligungFehlt.
    """
    import ews_onprem
    sperre = ews_onprem.bezug_sperre(email)
    if sperre:
        import acme_state
        raise acme_state.EnrollmentNotAllowed(sperre)
    if not liegt_vor(email):
        import acme_state
        raise acme_state.EinwilligungFehlt(
            f"Für {email} fehlt die Einwilligung, dass das Gateway das Postfach lesen "
            f"und in seinem Namen bei der Zertifizierungsstelle bestätigen darf.")


def anfrage_senden(email: str, anbieter: str, terms_at: str = "", von: str = "",
                   erneut: bool = False) -> bool:
    """Den Postfachinhaber per Mail um Zustimmung bitten.

    Läuft schon eine gültige Anfrage, wird ohne `erneut` keine zweite
    geschickt — Hintergrundwege (Verlängerung, Automatik) dürfen nicht bei
    jedem Durchlauf eine neue Mail auslösen.
    """
    if not erneut and offene_anfrage(email):
        return False
    import aussenadresse
    import ca_backends
    import notification
    token = anfrage_erstellen(email, anbieter, terms_at, von)
    link = f"{aussenadresse.basis()}/einwilligung/{token}"
    ok = notification.send_einwilligung_anfrage(email, link, ca_backends.get_backend(anbieter))
    log.info("Einwilligungsanfrage an %s %s (Bezugsweg %s, ausgelöst von %s)", email,
             "verschickt" if ok else "NICHT verschickt", anbieter or "–", von or "–")
    return ok
