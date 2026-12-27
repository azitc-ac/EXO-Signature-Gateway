"""Vorankündigung der automatischen S/MIME-Verlängerung — mit Link zum Abwählen.

ZWECK
-----
Seit v1.12.115 verlängert der tägliche Lauf auch über den Hub (kostenpflichtig)
und nach Sammelbestellungen. Eine Verlängerung ohne Vorwarnung wäre eine
Bestellung, von der niemand weiß. Deshalb wird VORLAUF Tage vor der Bestellung
angekündigt; bestellt wird CERT_ORDER_DAYS vor dem Ablauf (Vorgabe 14).
Dazwischen lässt sich die Verlängerung über einen Link abwählen.

Wird die Automatik erst danach eingeschaltet, entfällt die Ankündigung: Es
wird sofort bestellt (`scheduler.gleich_erneuern`), ohne Einwilligung sofort
gefragt. `schritt()` ist die EINE Regel für Tageslauf und Oberfläche.

Empfänger:
* Hat der Postfachinhaber eingewilligt, dass das Gateway für ihn bestellt
  (`einwilligung.liegt_vor`), geht die Ankündigung an die VERWALTUNG — sie ist
  dann die, die bestellt. Abschaltbar über NOTIFY_RENEWAL_NOTICE.
* Sonst an den POSTFACHINHABER. Braucht der Bezugsweg seine Zustimmung, IST die Ankündigung die Anfrage
  (`einwilligung.anfrage_senden`, Nutzer-Mail `einwilligung`): eine Mail, Zustimmen oder Ablehnen, gültig bis
  zum Bestelltag. Stimmt er zu, bestellt der Tageslauf am Bestelltag. Den Link zum Abwählen braucht es dort nicht.
  Braucht der Bezugsweg keine Zustimmung, geht sie nur an die Verwaltung: Der Inhaber hat dort nichts zu entscheiden.

⚠️ Der Aufruf des Links (GET) ändert nichts — Mail-Scanner öffnen Links vorab.
Abgewählt wird nur per POST. Der Link gilt bis zur Bestellung bzw. bis zum
Ablauf des Zertifikats; danach ist er wirkungslos.

Zustand im internen Schlüssel `_ERNEUERUNG_ANGEKUENDIGT`:
``{postfach: {"ablauf": "TT.MM.JJJJ", "am": "JJJJ-MM-TT", "an": "verwaltung|inhaber|niemand",
              "token": sha256, "bestellung_ab": "TT.MM.JJJJ", "bestellen_bei": Tage,
              "versuche": Zahl, "zuletzt": "JJJJ-MM-TT", "bestellt_am": "JJJJ-MM-TT"}}``
Ohne "token" gab es keine Ankündigung (spät eingeschaltet), nur Versuche.
"""
from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta

import fristen
import settings_store

log = logging.getLogger(__name__)

SCHLUESSEL = "_ERNEUERUNG_ANGEKUENDIGT"
VORLAUF = 14              # Tage zwischen Ankündigung und Bestellung
VERSUCHE_MAX = 10         # je Zertifikat; danach muss jemand nachsehen


def _norm(email: str) -> str:
    return (email or "").strip().lower()


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _alle() -> dict:
    return dict(settings_store.get(SCHLUESSEL) or {})


def _schreiben(alle: dict) -> None:
    settings_store.force_update({SCHLUESSEL: alle})


def eintrag(email: str, ablauf: str) -> dict | None:
    """Die Ankündigung für DIESES Zertifikat (Ablaufdatum), sonst None. Eine
    Ankündigung für ein früheres Zertifikat zählt nicht."""
    e = _alle().get(_norm(email))
    return e if e and e.get("ablauf") == ablauf else None


def _tage(cert: dict) -> int:
    # Widerrufen signiert nicht mehr: wie abgelaufen, eine Frist hätte keinen Sinn.
    return 0 if cert.get("widerrufen") else int(cert.get("days_left", 0))


def _eintrag_aus(alle: dict, email: str, cert: dict) -> dict:
    e = alle.get(_norm(email)) or {}
    return e if e.get("ablauf") == cert.get("expiry", "") else {}


def schritt(email: str, cert: dict, alle: dict | None = None) -> str:
    """Was heute ansteht: "warten", "ankuendigen" oder "bestellen".

    Nach einer Ankündigung gilt deren Datum, auch wenn die Einstellung sich
    seither geändert hat: Bis dahin hat der Leser Zeit zum Abwählen."""
    e, tage = _eintrag_aus(_alle() if alle is None else alle, email, cert), _tage(cert)
    x = fristen.tage("CERT_ORDER_DAYS")
    if tage > (int(e.get("bestellen_bei") or 0) if e.get("token") and not cert.get("widerrufen") else x):
        return "ankuendigen" if not e.get("token") and tage <= x + VORLAUF else "warten"
    return "bestellen"


def versuch_erlaubt(email: str, cert: dict) -> bool:
    """Darf heute (noch) bestellt werden? Nach einem Fehlschlag wöchentlich, in den
    letzten drei Tagen und nach einem Widerruf täglich, zusammen höchstens
    VERSUCHE_MAX. Steht in den Einstellungen, nicht im Speicher: Ein Neustart
    darf keinen zweiten Versuch am selben Tag auslösen."""
    e = _eintrag_aus(_alle(), email, cert)
    if not e.get("versuche"):
        return True
    try:
        her = (datetime.now() - datetime.strptime(e.get("zuletzt", ""), "%Y-%m-%d")).days
    except ValueError:
        her = 7
    return int(e["versuche"]) < VERSUCHE_MAX and her >= (1 if _tage(cert) <= 3 else 7)


def versuch_vermerken(email: str, cert: dict) -> dict | None:
    """Vor der Bestellung festhalten, damit auch ein abgestürzter Versuch zählt.
    Liefert den Eintrag davor, für `versuch_zuruecknehmen`."""
    alle = _alle()
    vorher = alle.get(_norm(email))
    e = dict(_eintrag_aus(alle, email, cert)) or {"ablauf": cert.get("expiry", "")}
    e.update(versuche=int(e.get("versuche") or 0) + 1, zuletzt=datetime.now().strftime("%Y-%m-%d"))
    alle[_norm(email)] = e
    _schreiben(alle)
    return vorher


def versuch_zuruecknehmen(email: str, vorher: dict | None) -> None:
    alle = _alle()
    alle.pop(_norm(email), None)
    if vorher is not None:
        alle[_norm(email)] = vorher
    _schreiben(alle)


def plan(email: str, cert: dict, alle: dict | None = None) -> dict:
    """Wann der tägliche Lauf ankündigt und wann er bestellt, für die Anzeige am
    Haken „Automatisch erneuern“. Gleiche Regel wie `schritt`;
    `tests/test_erneuerung_plan.py` vergleicht beide Tag für Tag.

    ``{"ankuendigung": Datum | "naechster_lauf" | "erfolgt" | "",
       "bestellung": Datum | "sofort", "bestellt": Datum | ""}``; "" = es wird
    ohne Ankündigung bestellt. `alle`: der ganze Bestand (`_alle`), einmal
    gelesen für Seiten mit vielen Postfächern."""
    alle = _alle() if alle is None else alle
    ablauf, tage, x = cert.get("expiry", ""), _tage(cert), fristen.tage("CERT_ORDER_DAYS")
    e = _eintrag_aus(alle, email, cert)
    bestellt = _datum(e.get("bestellt_am", ""))
    if e.get("token") and not cert.get("widerrufen"):
        return {"ankuendigung": "erfolgt", "bestellung": _bestellung_ab(ablauf, int(e.get("bestellen_bei") or 0)),
                "bestellt": bestellt}
    if tage <= x:
        return {"ankuendigung": "", "bestellung": "sofort", "bestellt": bestellt}
    return {"ankuendigung": "naechster_lauf" if tage <= x + VORLAUF else _bestellung_ab(ablauf, x + VORLAUF),
            "bestellung": _bestellung_ab(ablauf, x), "bestellt": bestellt}


def _datum(iso: str) -> str:
    return ".".join(reversed(iso.split("-"))) if iso else ""


def _bestellung_ab(ablauf: str, tage_vorher: int) -> str:
    try:
        return (datetime.strptime(ablauf, "%d.%m.%Y") - timedelta(days=tage_vorher)).strftime("%d.%m.%Y")
    except ValueError:
        return ""


def ankuendigen(email: str, cert_info: dict, anbieter: str, tage_vorher: int, frage_weg: str = "") -> str:
    """Ankündigung festhalten und verschicken. `tage_vorher`: bei welcher Schwelle
    bestellt wird. `frage_weg`: Bezugsweg, der die Zustimmung des Inhabers braucht
    ("" = keiner). Fehlt sie, ist die Ankündigung zugleich die Anfrage an ihn.
    Liefert, wer sie bekam: "verwaltung", "inhaber" oder "niemand" (abgeschaltet,
    keine Adresse, schon gefragt oder abgelehnt) — festgehalten wird sie in jedem
    Fall, damit die Bestellung bei der nächsten Schwelle folgt."""
    import aussenadresse
    import einwilligung
    import notification
    ablauf = cert_info.get("expiry", "")
    token = secrets.token_urlsafe(32)
    link = f"{aussenadresse.basis()}/erneuerung/abwahl/{token}"
    ab = _bestellung_ab(ablauf, tage_vorher)
    if einwilligung.liegt_vor(email) or not frage_weg:
        an = "verwaltung" if notification.send_renewal_notice_admin(email, ablauf, anbieter, ab, link) else "niemand"
    else:
        gefragt = einwilligung.anfrage_senden(email, frage_weg, "", von="verlaengerung", verlaengerung={
            "ablauf": ablauf, "ab": ab, "tage": _tage(cert_info) - int(tage_vorher)})
        an = "inhaber" if gefragt else "niemand"
    alle = _alle()
    alle[_norm(email)] = {"ablauf": ablauf, "am": datetime.now().strftime("%Y-%m-%d"),
                          "an": an, "token": _hash(token), "bestellung_ab": ab, "anbieter": anbieter,
                          "bestellen_bei": int(tage_vorher)}
    _schreiben(alle)
    log.info("Verlängerung für %s angekündigt (Ablauf %s, Bestellung ab %s, an %s)", email, ablauf, ab, an)
    return an


def bestellt(email: str) -> None:
    """Nach gestarteter Bestellung: als bestellt markieren (Link verfällt).
    Nicht löschen — sonst käme an der nächsten Schwelle eine zweite
    Ankündigung und eine zweite Bestellung, solange die erste noch nicht
    ausgestellt ist. Der Eintrag gilt nur für sein
    Ablaufdatum; mit dem neuen Zertifikat ist er von selbst bedeutungslos."""
    alle = _alle()
    e = alle.get(_norm(email))
    if e is not None and not e.get("bestellt_am"):
        e["bestellt_am"] = datetime.now().strftime("%Y-%m-%d")
        _schreiben(alle)


def erledigt(email: str) -> None:
    """Ankündigung entfernen (Abwahl ausgeführt)."""
    alle = _alle()
    if alle.pop(_norm(email), None) is not None:
        _schreiben(alle)


def aktueller_ablauf(email: str) -> str:
    import smime_store
    certs = smime_store.list_user_certs(email)
    std = next((c for c in certs if c.get("is_default")), certs[0] if certs else None)
    return (std or {}).get("expiry", "")


def _zum_token(token: str) -> tuple[str, dict] | None:
    """Ankündigung zu einem Link — nur solange er gilt: noch nicht bestellt und
    für das AKTUELLE Standard-Zertifikat. Wurde inzwischen (auch von Hand) ein
    neues eingespielt, schaltete ein später Klick sonst die Verlängerung des
    neuen ab."""
    if not token:
        return None
    h = _hash(token)
    for email, e in _alle().items():
        if e.get("token") == h:
            if e.get("bestellt_am") or e.get("ablauf") != aktueller_ablauf(email):
                return None
            return email, e
    return None


def abwahl_lesen(token: str) -> dict | None:
    """Die Ankündigung zu einem Link, solange er gilt — ändert NICHTS (GET-sicher)."""
    t = _zum_token(token)
    if not t:
        return None
    email, e = t
    return {**e, "email": email}


def abwahl_ausfuehren(token: str) -> dict | None:
    """„Automatisch erneuern“ für das Postfach abschalten. Einmalig: Danach
    verfällt der Link. None, wenn er nicht (mehr) gilt."""
    t = _zum_token(token)
    if not t:
        return None
    email, e = t

    def _abwaehlen(cfg):
        eintrag_cfg = dict(cfg.get(email) or {})
        eintrag_cfg["auto_renew"] = False
        cfg[email] = eintrag_cfg
    settings_store.aendern("CA_USER_CONFIG", _abwaehlen, nur_bei_aenderung=False)
    erledigt(email)
    log.info("Automatische Verlängerung für %s über den Link der Ankündigung abgewählt", email)
    return {**e, "email": email}
