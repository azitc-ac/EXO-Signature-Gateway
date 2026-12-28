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

Lehnt der Inhaber ab oder widerruft er auf seiner Seite, fragt das Gateway von selbst nicht noch einmal, solange dasselbe Zertifikat gilt
(`abgelehnt`). Mit einem neuen Zertifikat oder auf Wunsch der Verwaltung („Erneut anfragen“) wird wieder gefragt.
Automatik und Sammelbestellung willigen nach seinem Nein (`nein_vom_inhaber`) nicht für ihn ein. Der Administrator
kann es beim einzelnen Postfach, nach einer Rückfrage: Verhindert werden soll das Versehen, nicht die Entscheidung.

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
ANFRAGE_GUELTIG_TAGE = 14        # mindestens; mit der Ankündigung einer Verlängerung bis zum Bestelltag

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
    d.setdefault("nein", {})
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


def _nein(art: str, zertifikat: str) -> dict:
    """Vermerk für jedes Nein des Inhabers. `art` ist zugleich das Wort dafür in den Texten: abgelehnt | widerrufen."""
    return {"art": art, "am": _jetzt().isoformat(timespec="seconds"), "zertifikat": zertifikat}


def nein_vom_inhaber(email: str) -> dict | None:
    """Der Inhaber hat abgelehnt oder widerrufen und seither nicht zugestimmt. Gilt auch über ein neues Zertifikat hinaus."""
    return _laden()["nein"].get(_norm(email))


def erteilen(email: str, von: str) -> dict:
    """Einwilligung festhalten. `von`: "nutzer", "admin:<kennung>" oder "automatik".
    Gilt auch gegen ein Nein des Inhabers — die Rückfrage dazu stellt die Oberfläche."""
    nein = nein_vom_inhaber(email) if von != "nutzer" else None
    eintrag = erteilen_viele([email], von, trotz_nein=True)
    if nein:
        log.warning("Einwilligung für %s von %s erteilt, obwohl der Postfachinhaber am %s %s hat",
                    _norm(email), von, nein.get("am", "?"), nein.get("art", "abgelehnt"))
    log.info("Einwilligung erteilt: %s (von %s, Fassung %s)", _norm(email), von, FASSUNG)
    return eintrag


def erteilen_viele(adressen, von: str, trotz_nein: bool = False) -> dict:
    """Einwilligung für viele Adressen in EINEM Schreibvorgang festhalten (Rückgabe: der Eintrag).

    Eine Schleife über `erteilen()` schriebe die ganze Datei je Adresse neu und baute je Adresse die
    Anfragenliste neu auf: O(N²) statt eines einzigen Schreibvorgangs. Wer selbst abgelehnt hat, wird
    übergangen (`trotz_nein`: nicht)."""
    eintrag = {"fassung": FASSUNG, "umfang": list(UMFANG),
               "am": _jetzt().isoformat(timespec="seconds"), "von": von}
    normiert = {_norm(a) for a in adressen}
    with _lock:
        d = _laden()
        nein = d.setdefault("nein", {})
        if trotz_nein or von == "nutzer":
            for a in normiert:
                nein.pop(a, None)
        elif uebergangen := normiert & nein.keys():
            normiert -= uebergangen
            log.info("Einwilligung nicht erteilt (von %s): %d Postfachinhaber haben abgelehnt", von, len(uebergangen))
        for a in normiert:
            d["erteilt"][a] = dict(eintrag)
        # Offene Anfragen für diese Adressen sind damit erledigt.
        d["anfragen"] = {h: a for h, a in d["anfragen"].items() if a.get("email") not in normiert}
        _speichern(d)
    return eintrag


def widerrufen(email: str, von: str = "", durch_inhaber: bool = False) -> bool:
    """Einwilligung zurücknehmen. `durch_inhaber`: Er selbst widerruft (eigene Seite), das gilt wie eine Ablehnung."""
    zertifikat = _zertifikat(email) if durch_inhaber else ""
    with _lock:
        d = _laden()
        weg = d["erteilt"].pop(_norm(email), None)
        if weg is not None:
            if durch_inhaber:
                d["nein"][_norm(email)] = _nein("widerrufen", zertifikat)
            _speichern(d)
    if weg is not None:
        log.info("Einwilligung widerrufen: %s (%s)", _norm(email), von or "?")
    return weg is not None


def vergessen(email: str) -> None:
    """Das Postfach wird hier entfernt: Einwilligung und offene Anfrage löschen, ein verschickter Link gilt nicht mehr.
    Auch ein Nein des Inhabers geht mit."""
    with _lock:
        d = _laden()
        d["erteilt"].pop(_norm(email), None)
        d["nein"].pop(_norm(email), None)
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


def _zertifikat(email: str) -> str:
    """Ablaufdatum des Standard-Zertifikats, "" ohne Zertifikat. Daran hängt eine Ablehnung."""
    import erneuerung_vorankuendigung
    return erneuerung_vorankuendigung.aktueller_ablauf(email)


def abgelehnt(email: str) -> dict | None:
    """Die Ablehnung oder der Widerruf, solange das Gateway deshalb nicht von selbst fragt: für das Zertifikat, um dessen Verlängerung
    es ging, und nur, wenn nicht gerade eine neue Anfrage läuft."""
    e = nein_vom_inhaber(email)
    if not e or offene_anfrage(email):
        return None
    return e if e.get("zertifikat", "") == _zertifikat(email) else None


def anfrage_erstellen(email: str, anbieter: str, terms_at: str = "", von: str = "", verlaengerung: dict | None = None) -> str:
    """Neue Anfrage; liefert das Token für den Link. Eine ältere Anfrage für
    dieselbe Adresse verfällt (nur ein Link gilt). Eine frühere Ablehnung bleibt
    vermerkt, bis der Inhaber zustimmt. `verlaengerung` siehe `anfrage_senden`."""
    token = secrets.token_urlsafe(32)
    jetzt = _jetzt()
    v = verlaengerung or {}
    # Der Bestelltag gehört noch dazu: Der Tageslauf dieses Tages soll die offene Anfrage sehen, nicht eine
    # neue verschicken, weil sie Minuten vorher abgelaufen ist.
    tage = max(ANFRAGE_GUELTIG_TAGE, int(v.get("tage") or 0)) + (1 if v else 0)
    with _lock:
        d = _laden()
        d["anfragen"] = {h: a for h, a in d["anfragen"].items()
                         if a.get("email") != _norm(email) and a.get("ablauf", "") > jetzt.isoformat()}
        d["anfragen"][_hash(token)] = {
            "email": _norm(email), "anbieter": anbieter, "terms_at": terms_at,
            "von": von, "erstellt": jetzt.isoformat(timespec="seconds"),
            "ablauf": (jetzt + timedelta(days=tage)).isoformat(timespec="seconds"),
            "bestellung_ab": v.get("ab", ""),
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
    nicht (mehr) gilt. Zustimmung und Ablehnung werden festgehalten."""
    zertifikat = _zertifikat((anfrage_lesen(token) or {}).get("email", "")) if not zustimmung else ""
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
            d["nein"].pop(a["email"], None)
        else:
            d["nein"][a["email"]] = _nein("abgelehnt", zertifikat)
        _speichern(d)
    log.info("Einwilligungsanfrage für %s %s", a["email"],
             "angenommen" if zustimmung else "abgelehnt")
    return a


def zustand(email: str) -> dict:
    """Für die Oberfläche: erteilt (von, am) | angefragt (erstellt, ablauf) | abgelehnt (am) | fehlt.
    `nein_am` und `nein_art` (abgelehnt | widerrufen) stehen dabei, wenn der Inhaber das getan und seither niemand
    eingewilligt hat."""
    e = liegt_vor(email)
    if e:
        return {"zustand": "erteilt", "von": e.get("von", ""), "am": e.get("am", "")}
    n = nein_vom_inhaber(email)
    nein = {"nein_am": n.get("am", ""), "nein_art": n.get("art", "abgelehnt")} if n else {}
    a = offene_anfrage(email)
    if a:
        return {"zustand": "angefragt", "erstellt": a.get("erstellt", ""), "ablauf": a.get("ablauf", ""), **nein}
    if abgelehnt(email):
        return {"zustand": "abgelehnt", "am": n.get("am", ""), **nein}
    return {"zustand": "fehlt", **nein}


def zustand_text(email: str) -> str:
    """Derselbe Stand in Worten, fürs Änderungsprotokoll („erteilt vom Inhaber am 26.12.2026“)."""
    import settings_store
    z = zustand(email)
    if z["zustand"] == "erteilt":
        von = z["von"]
        wer = "vom Inhaber" if von == "nutzer" else "automatisch" if von == "automatik" else f"durch {von.removeprefix('admin:')}"
        return f"erteilt {wer} am {settings_store.ortsdatum(z['am'])}"
    if z["zustand"] == "angefragt":
        return f"beim Inhaber angefragt am {settings_store.ortsdatum(z['erstellt'])}"
    if z.get("nein_am"):
        return f"vom Inhaber {z['nein_art']} am {settings_store.ortsdatum(z['nein_am'])}"
    return "keine"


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


def bestellung_erst_ab(anfrage: dict) -> str:
    """Datum, ab dem nach der Zustimmung bestellt wird, "" = sofort. Wer mit der Ankündigung gefragt wurde, stimmt
    Wochen vor dem Bestelltag zu; bestellt der Tageslauf dann, verfällt keine Restlaufzeit."""
    ab = anfrage.get("bestellung_ab") or ""
    try:
        return ab if datetime.strptime(ab, "%d.%m.%Y").date() > _jetzt().astimezone().date() else ""
    except ValueError:
        return ""


def anfrage_senden(email: str, anbieter: str, terms_at: str = "", von: str = "",
                   erneut: bool = False, verlaengerung: dict | None = None) -> bool:
    """Den Postfachinhaber per Mail um Zustimmung bitten.

    Läuft schon eine gültige Anfrage, wird ohne `erneut` keine zweite
    geschickt — Hintergrundwege (Verlängerung, Automatik) dürfen nicht bei
    jedem Durchlauf eine neue Mail auslösen. Dasselbe gilt nach einer Ablehnung.

    `verlaengerung` ({"ablauf", "ab": TT.MM.JJJJ, "tage": bis zur Bestellung}): Die Anfrage ist zugleich die
    Ankündigung der Verlängerung.
    """
    if not erneut and (offene_anfrage(email) or abgelehnt(email)):
        return False
    import aussenadresse
    import ca_backends
    import notification
    import settings_store
    token = anfrage_erstellen(email, anbieter, terms_at, von, verlaengerung)
    link = f"{aussenadresse.basis()}/einwilligung/{token}"
    ok = notification.send_einwilligung_anfrage(email, link, ca_backends.get_backend(anbieter),
                                                gueltig_bis=settings_store.ortsdatum((anfrage_lesen(token) or {}).get("ablauf", "")),
                                                ablauf=(verlaengerung or {}).get("ablauf", ""),
                                                ab=(verlaengerung or {}).get("ab", ""))
    if not ok:
        # Sonst gälte sie wochenlang als „läuft bereits“, und niemand hätte den Link.
        with _lock:
            d = _laden()
            d["anfragen"].pop(_hash(token), None)
            _speichern(d)
    log.info("Einwilligungsanfrage an %s %s (Bezugsweg %s, ausgelöst von %s)", email,
             "verschickt" if ok else "NICHT verschickt", anbieter or "–", von or "–")
    return ok
