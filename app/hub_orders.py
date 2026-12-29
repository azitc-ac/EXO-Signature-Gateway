"""Ausstehende Hub-Zertifikatsbestellungen — Schlüssel-Persistenz + Polling.

Beim CSR-Verfahren entsteht der private Schlüssel LOKAL im Gateway und
verlässt es nie. Zwischen Bestellung und Ausstellung (Hub-Erfüllung kann
manuell erfolgen → Stunden/Tage) muss der Schlüssel überleben — auch über
Container-Restarts. Pro Order:

  data/hub_orders/{order_id}.json   Metadaten (email, provider, created, …)
  data/hub_orders/{order_id}.key    privater Schlüssel (PEM, 0600)

poll_all() fragt den Hub je offener Order ab und importiert bei "issued"
Zertifikat+Schlüssel in den smime_store-Slot.
"""
import asyncio
import json
import logging
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re

import config
import secure_io

log = logging.getLogger(__name__)

_DIR = Path(config.DATA_DIR) / "hub_orders"

# Was gerade je Bestellung läuft: Bestätigen und Abholen, je für sich. Seite
# und Hintergrundlauf lösen beides aus, und zwar aus VERSCHIEDENEN
# Ereignisschleifen: der Hintergrundlauf aus dem Scheduler-Thread
# (`asyncio.run`), die Seite aus der des Webservers. Deshalb `threading.Lock`
# und kein `asyncio.Lock` — Letzteres gälte nur in einer davon.
#
# Zwei Mengen, nicht eine: Holte der Hintergrundlauf gerade ab, wiese eine
# gemeinsame Sperre die Bestätigung der Seite ab, und die Bestellung wartete
# bis zum nächsten Durchgang.
_laeuft: dict[str, set[str]] = {"bestaetigen": set(), "abholen": set(), "abbrechen": set()}
_laeuft_lock = threading.Lock()


def _beanspruchen(art: str, order_id: str) -> bool:
    """Diese Bestellung für `art` übernehmen — False, wenn das schon jemand tut."""
    with _laeuft_lock:
        if order_id in _laeuft[art]:
            return False
        _laeuft[art].add(order_id)
        return True


def _freigeben(art: str, order_id: str) -> None:
    with _laeuft_lock:
        _laeuft[art].discard(order_id)

# Zeitlimit: Meldet die Zertifizierungsstelle so lange keinen Fortschritt,
# gilt die Bestellung als hängend — Anzeige „hängt bei der Stelle, abbrechen
# und neu bestellen“ und eine Warnung im Protokoll. Bewusst KEIN automatischer
# Storno: Nach der Annahme durch die Stelle erstattet der Hub nicht mehr, das
# entscheidet ein Mensch.
HAENGT_TAGE = 14
STALE_DAYS = HAENGT_TAGE  # alter Name (Log-Warnung)

# Certum meldet „Order-Status: ACCEPTED“, sobald der Inhaber bestätigt hat;
# ENROLLED = ausgestellt. Der Hub liefert ab 0.24.169 zusätzlich `ca_angenommen`.
_CA_ANGENOMMEN = re.compile(r"Order-Status:\s*(ACCEPTED|ENROLLED)\b", re.I)


def ca_hat_angenommen(hub_antwort: dict) -> bool:
    """Hat die Zertifizierungsstelle die Bestätigung schon (E-Mail geklickt)?
    Dann wartet die Bestellung NICHT mehr auf den Postfachinhaber — ein
    weiterer Klick endet bei Certum mit „The order is being processed“."""
    if hub_antwort.get("ca_angenommen") is True:
        return True
    return bool(_CA_ANGENOMMEN.search(hub_antwort.get("ca_zustand") or ""))


def alter_tage(meta: dict) -> int | None:
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(meta["created"])).days
    except (KeyError, ValueError, TypeError):
        return None


# ── Ende einer Bestellung merken (für die Anzeige „abgelehnt/storniert …“) ───
# Nach dem Aufräumen ist die Metadatei weg; ohne diesen Vermerk zeigte die
# Seite nichts mehr an, und es bliebe offen, warum kein Zertifikat kommt.
_ENDE_TAGE = 14


def _ende_pfad(email: str) -> Path:
    return _DIR / "beendet" / (re.sub(r"[^a-z0-9@._-]", "_", (email or "").lower()) + ".json")


def _ende_merken(email: str, art: str, text: str) -> None:
    try:
        pfad = _ende_pfad(email)
        pfad.parent.mkdir(parents=True, exist_ok=True)
        secure_io.write_secret_json(pfad, {"art": art, "text": text,
                                           "am": datetime.now(timezone.utc).isoformat()})
    except OSError as exc:
        log.warning("hub_orders: Ende für %s nicht gemerkt: %s", email, exc)


def letztes_ende(email: str) -> dict | None:
    """{art: abgelehnt|storniert, text, am} der letzten beendeten Bestellung,
    höchstens _ENDE_TAGE alt — sonst None."""
    try:
        d = json.loads(_ende_pfad(email).read_text())
        if (datetime.now(timezone.utc) - datetime.fromisoformat(d["am"])).days > _ENDE_TAGE:
            return None
        return d
    except (OSError, ValueError, KeyError):
        return None


def _ende_vergessen(email: str) -> None:
    _ende_pfad(email).unlink(missing_ok=True)


def _init() -> None:
    _DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(_DIR, 0o700)
    except OSError:
        pass


def save_pending(order_id: str, email: str, provider: str,
                 key_pem: bytes, price_cents: int = 0,
                 source: str = "hub", zusatz: dict | None = None) -> None:
    """source: "hub" (Order beim Betreiber-Hub) oder "digicert_direct"
    (Order im EIGENEN CertCentral-Konto des Kunden — poll_all fragt dann
    DigiCert direkt statt den Hub)."""
    _init()
    key_path = _DIR / f"{order_id}.key"
    # 600 schon beim Entstehen (secure_io): write_bytes + chmod danach ließe den
    # Schlüssel kurz mit den Rechten der umask liegen.
    secure_io.write_secret_bytes(key_path, key_pem)
    # Neue Bestellung: ein gemerktes Ende („abgelehnt …“) ist überholt.
    _ende_vergessen(email)
    secure_io.write_secret_json(_DIR / f"{order_id}.json", {
        "order_id": order_id,
        "email": email,
        "provider": provider,
        "price_cents": price_cents,
        "source": source,
        "created": datetime.now(timezone.utc).isoformat(),
        "herkunft": __import__("zertifikat_herkunft").aktuell(),
        **(zusatz or {}),
    })
    log.info("hub_orders: pending order %s gespeichert (%s via %s, source=%s)",
             order_id, email, provider, source)


# ── Vor dem Absenden gesichert ───────────────────────────────────────────────
# Der Schlüssel entsteht hier und liegt auf der Platte, BEVOR die Bestellung hinausgeht. Bleibt die
# Antwort aus, kann die Bestellung trotzdem angenommen sein; ohne Schlüssel wäre das bezahlte
# Zertifikat unbrauchbar. Bis der Hub zum CSR Auskunft gibt, steht der Vorgang als offene Bestellung
# da (Kennung „vorab-…“) und sperrt eine zweite.
_VORAB_FRISCH_MIN = 5       # so lange kann der Aufruf selbst noch laufen


class BestellungLaeuft(RuntimeError):
    """Für dieses Postfach gibt es schon eine offene Bestellung."""


def ist_vorab(meta: dict) -> bool:
    return bool(meta.get("vorab"))


def vorab_sichern(email: str, provider: str, key_pem: bytes, csr_pem: str) -> str:
    """Schlüssel und CSR vor dem Absenden ablegen. Rückgabe: vorläufige Kennung."""
    adresse = (email or "").strip().lower()
    if any((m.get("email") or "").strip().lower() == adresse for m in list_pending()):
        raise BestellungLaeuft(f"Für {email} läuft schon eine Bestellung — es wurde nichts bestellt. "
                               "Der Stand steht unter S/MIME am Postfach.")
    kennung = f"vorab-{uuid.uuid4().hex[:12]}"
    save_pending(kennung, email, provider, key_pem, zusatz={"vorab": True, "csr": csr_pem})
    return kennung


def vorab_verwerfen(kennung: str) -> None:
    """Der Hub hat die Bestellung sicher nicht angenommen."""
    _remove(kennung)


def vorab_unklar(kennung: str, grund: str) -> None:
    _meta_ergaenzen(kennung, unklar=grund or "keine Antwort")
    log.warning("hub_orders: %s ohne Antwort (%s) — Schlüssel gesichert, der Hub wird gefragt", kennung, grund)


def vorab_uebernehmen(kennung: str, order_id: str, price_cents: int = 0) -> None:
    """Kennung des Hubs ist da: aus dem vorläufigen Vorgang wird die offene Bestellung."""
    meta = json.loads((_DIR / f"{kennung}.json").read_text())
    key_pem = _load_key(kennung)
    if not key_pem:
        raise RuntimeError(f"Schlüssel zu {kennung} fehlt.")
    save_pending(order_id, meta["email"], meta.get("provider", ""), key_pem, price_cents,
                 zusatz={"created": meta["created"], "herkunft": meta.get("herkunft", "")})
    _remove(kennung)                      # erst, wenn der neue Datensatz samt Schlüssel liegt


async def vorab_klaeren(meta: dict) -> str:
    """Den Hub fragen, ob er die Bestellung hat. Bestellt nie.
    Rückgabe: "uebernommen", "nicht_angekommen" oder "offen"."""
    import hub_client
    kennung = meta["order_id"]
    alter = datetime.now(timezone.utc) - datetime.fromisoformat(meta["created"])
    if not meta.get("unklar") and alter < timedelta(minutes=_VORAB_FRISCH_MIN):
        return "offen"                    # der Aufruf läuft gerade
    if not _beanspruchen("abholen", kennung):
        return "offen"
    try:
        if not (_DIR / f"{kennung}.json").exists():
            return "offen"
        res = await hub_client.cert_order_zu_csr(meta.get("csr") or "")
        if not res.get("ok") or res.get("laeuft"):
            return "offen"
        if res.get("gefunden") and res.get("order_id"):
            vorab_uebernehmen(kennung, str(res["order_id"]), int(res.get("price_cents") or 0))
            log.info("hub_orders: %s liegt beim Hub als %s vor — übernommen", kennung, res["order_id"])
            return "uebernommen"
        if alter < timedelta(minutes=_VORAB_FRISCH_MIN):
            return "offen"                # der Hub kann den Aufruf noch vor sich haben
        _remove(kennung)
        _ende_merken(meta["email"], "abgelehnt", "Die Bestellung ist beim Hub nicht zustande gekommen; "
                                                 "es wurde nichts bestellt")
        log.warning("hub_orders: %s für %s ist beim Hub nicht bekannt — nichts bestellt", kennung, meta["email"])
        return "nicht_angekommen"
    finally:
        _freigeben("abholen", kennung)


async def _alle_vorab_klaeren() -> int:
    beendet = 0
    for meta in list_pending():
        if not ist_vorab(meta):
            continue
        try:
            beendet += await vorab_klaeren(meta) == "nicht_angekommen"
        except Exception as exc:                                   # noqa: BLE001
            log.warning("hub_orders: %s nicht geklärt: %s", meta.get("order_id"), exc)
    return beendet


def _meta_ergaenzen(order_id: str, **felder) -> None:
    pfad = _DIR / f"{order_id}.json"
    secure_io.write_secret_json(pfad, {**json.loads(pfad.read_text()), **felder})


def list_pending() -> list[dict]:
    _init()
    out = []
    for meta_file in sorted(_DIR.glob("*.json")):
        try:
            out.append(json.loads(meta_file.read_text()))
        except Exception as exc:
            log.warning("hub_orders: defekte Metadatei %s: %s", meta_file.name, exc)
    return out


def _load_key(order_id: str) -> bytes | None:
    p = _DIR / f"{order_id}.key"
    return p.read_bytes() if p.exists() else None


def _remove(order_id: str) -> None:
    (_DIR / f"{order_id}.json").unlink(missing_ok=True)
    (_DIR / f"{order_id}.key").unlink(missing_ok=True)


async def poll_all(email: str = "") -> int:
    """Alle offenen Orders abfragen (Hub bzw. DigiCert-Direkt je nach source), mit
    `email` nur die dieses Postfachs. Rückgabe: Anzahl abgeschlossener.

    ⚠️ Je Bestellung höchstens ein Abholen zugleich. Seite (`/abholen`) und
    Hintergrundlauf können dieselbe ausgestellte Bestellung gleichzeitig
    sehen; ohne Sperre würde sie zweimal eingespielt und der Inhaber bekäme
    zweimal die Mail „ausgestellt“.
    Wer zu spät kommt, überspringt; wer danach kommt, findet die Metadatei
    nicht mehr (`_remove`).
    """
    done = await _alle_vorab_klaeren()
    for meta in list_pending():
        if ist_vorab(meta) or (email and (meta.get("email") or "").strip().lower() != email):
            continue
        done += await _abholen_gesperrt(meta)
    return done


async def _abholen_gesperrt(meta: dict) -> int:
    order_id = meta["order_id"]
    if not _beanspruchen("abholen", order_id):
        return 0
    try:
        return await _abholen(meta) if (_DIR / f"{order_id}.json").exists() else 0
    finally:
        _freigeben("abholen", order_id)


async def _abholen(meta: dict) -> int:
    """Eine Bestellung abfragen und ggf. einspielen. 1 = abgeschlossen."""
    import hub_client
    order_id = meta["order_id"]
    email = meta["email"]
    try:
        if meta.get("source") == "digicert_direct":
            import digicert_client
            res = await digicert_client.collect(order_id)
        else:
            res = await hub_client.cert_get_order(order_id)
    except Exception as exc:
        log.warning("hub_orders: poll %s fehlgeschlagen: %s", order_id, exc)
        return 0
    if not res.get("ok"):
        log.warning("hub_orders: poll %s: %s", order_id, res.get("error"))
        return 0
    status = res.get("status") or ""
    if status == "issued" and res.get("cert_pem"):
        key_pem = _load_key(order_id)
        if not key_pem:
            log.error("hub_orders: Zertifikat für %s ausgestellt, aber lokaler "
                      "Schlüssel fehlt (Order %s) — manueller Eingriff nötig!",
                      email, order_id)
            return 0
        try:
            import smime_store
            import zertifikat_herkunft
            with zertifikat_herkunft.als(meta.get("herkunft") or zertifikat_herkunft.UNBEKANNT):
                info = smime_store.store_pem_slot(
                    email, res["cert_pem"].encode(), key_pem)
            log.info("hub_orders: Zertifikat für %s importiert (Order %s, Slot %s)",
                     email, order_id, info.get("slot_id"))
            _remove(order_id)
            await asyncio.to_thread(_notify_issued, email, meta.get("provider", ""), info, order_id)
            return 1
        except Exception as exc:
            log.error("hub_orders: Import für %s fehlgeschlagen: %s", email, exc)
    elif status == "rejected":
        log.warning("hub_orders: Order %s für %s abgelehnt: %s",
                    order_id, email, res.get("note", ""))
        _remove(order_id)
        _ende_merken(email, "abgelehnt", res.get("note", "") or "von der Zertifizierungsstelle abgelehnt")
        await asyncio.to_thread(_notify_rejected, email, meta.get("provider", ""), res.get("note", ""))
        return 1
    elif status == "storniert":
        # Am Hub storniert (anderes Gateway derselben Anbindung, Betreiber):
        # lokal nachziehen, sonst bliebe die Bestellung hier ewig offen.
        log.info("hub_orders: Order %s für %s ist am Hub storniert — lokal aufgeräumt",
                 order_id, email)
        _remove(order_id)
        _ende_merken(email, "storniert", "am Hub storniert")
        return 1
    else:
        # pending/processing — liegen lassen; bei alten Orders warnen
        try:
            created = datetime.fromisoformat(meta["created"])
            age_days = (datetime.now(timezone.utc) - created).days
            if age_days >= HAENGT_TAGE:
                log.warning("hub_orders: Order %s für %s ist seit %d Tagen offen "
                            "(Stelle meldet: %s) — abbrechen und neu bestellen?",
                            order_id, email, age_days, res.get("ca_zustand") or status or "?")
        except (KeyError, ValueError):
            pass
    return 0


# ── Nachfassen gleich nach der Bestellung ────────────────────────────────────
# Zustand abfragen, bestätigen, einspielen — für jede offene Bestellung, ob eine Seite offen ist oder nicht
# (Sammellauf, automatische Bestellung, Verlängerung). Eigener Faden (scheduler._nachfass_schleife): Die Schleife des
# Zeitplaners dreht sich nur einmal je Minute und wartet auf ihre übrigen Läufe.
ABSTAENDE_S = (0, 5, 10, 20, 30, 60)     # vor der 1., 2., … Abfrage; danach bleibt es beim letzten
# Certum schickt die Mail nach Sekunden bis zwei Minuten und stellt rund sechs Minuten nach der Bestätigung aus. Was
# nach einer Stunde noch offen ist, wartet auf einen Menschen oder hängt: Dafür genügt der Lauf alle 15 Minuten.
NACHFASSEN_BIS = timedelta(hours=1)
# Nacheinander, höchstens eine Bestellung je RUNDE_S: Jede Abfrage kostet Aufrufe beim Hub, bei der Stelle dahinter und
# im Postfach. 100 Bestellungen eines Sammellaufs ergeben so höchstens 30 Abfragen in der Minute statt 100
# gleichzeitiger; jede ist alle drei bis vier Minuten dran, und eine neue kommt vor
# denen, die schon abgefragt wurden.
RUNDE_S = 2
_nachfassen_stand: dict[str, tuple[int, float]] = {}      # Kennung → (Zahl der Abfragen, nächste fällig: monotonic)


def _nachfassen_faellig(jetzt: float) -> dict | None:
    """Die nächste Bestellung, die dran ist: die mit den wenigsten Abfragen, darunter die am längsten fällige."""
    import einwilligung
    faellig, gesehen = [], set()
    for meta in list_pending():
        oid = meta["order_id"]
        beginn = [meta.get("created") or ""]
        if e := einwilligung.liegt_vor(meta.get("email") or ""):
            beginn.append(e.get("am") or "")       # kam die Einwilligung später, beginnt die Stunde dort
        try:
            alter = datetime.now(timezone.utc) - max(datetime.fromisoformat(b) for b in beginn if b)
        except (ValueError, TypeError):
            continue
        if alter > NACHFASSEN_BIS:
            continue
        gesehen.add(oid)
        n, wann = _nachfassen_stand.setdefault(oid, (0, jetzt + ABSTAENDE_S[0]))
        if wann <= jetzt:
            faellig.append((n, wann, oid, meta))
    for oid in set(_nachfassen_stand) - gesehen:
        del _nachfassen_stand[oid]
    return min(faellig, key=lambda f: f[:3])[3] if faellig else None


def nachfassen_dran(jetzt: float) -> bool:
    """Ist gerade eine Bestellung dran? Ohne Ereignisschleife: Gefragt wird alle RUNDE_S Sekunden, meist umsonst."""
    return _nachfassen_faellig(jetzt) is not None


async def nachfassen(jetzt: float) -> bool:
    """EINE fällige Bestellung weiterbringen. False, wenn keine dran war."""
    meta = _nachfassen_faellig(jetzt)
    if not meta:
        return False
    oid = meta["order_id"]
    n = _nachfassen_stand[oid][0] + 1
    # Vor der Abfrage weiterstellen: Auch eine gescheiterte rückt nach hinten.
    _nachfassen_stand[oid] = (n, jetzt + ABSTAENDE_S[min(n, len(ABSTAENDE_S) - 1)])
    if ist_vorab(meta):
        await vorab_klaeren(meta)
        return True
    if _selbst_bestaetigen(meta) and not meta.get("bestaetigung_fehler_am"):
        # Nach einem Fehlschlag nicht jede Minute wieder bei der Stelle anklopfen, das macht der 15-Minuten-Lauf.
        ok, meldung = await bestaetigen(meta)
        if ok:
            await _ca_mails_gleich()
        if ok or meldung == KEINE_MAIL:
            return True
    await _abholen_gesperrt(meta)
    return True


def _selbst_bestaetigen(meta: dict) -> bool:
    import einwilligung
    return (meta.get("source") != "digicert_direct" and not ist_vorab(meta) and not meta.get("bestaetigt_am")
            and bool(einwilligung.liegt_vor(meta.get("email") or "")))


async def _ca_mails_gleich() -> None:
    """Gerade bestätigt: Die Mail mit dem Link gleich verschieben statt beim nächsten Takt."""
    import ca_mails
    import settings_store
    if not settings_store.nur_notbetrieb():
        await ca_mails.nachholen()


def poll_all_sync() -> int:
    """Für den Scheduler-Thread (eigene Event-Loop)."""
    return asyncio.run(poll_all())


def _notify_issued(email: str, provider: str, info: dict, order_id: str = "") -> None:
    try:
        import ca_mails
        import notification
        notification.send_hub_cert_issued(email, _anbieter_label(provider) or provider, info)          # an die Administration
        if not ca_mails.eingerichtet(order_id):         # sonst sagt es die Abschlussmail, mit den Originalen im Anhang
            notification.send_user_cert_ready(email, _ca_name(provider))
    except Exception as exc:
        log.warning("hub_orders: Benachrichtigung (issued) fehlgeschlagen: %s", exc)


def _anbieter_label(provider_id: str) -> str:
    """Name des Produkts für Mails an die Verwaltung. Steht der Anbieter nicht im Katalog: ""."""
    import ca_backends
    return ca_backends.get_backend(f"hub:{provider_id}").get_kurzname()


def _ca_name(provider_id: str) -> str:
    """Name der Zertifizierungsstelle für Mails an den Postfachinhaber. Unbekannt: "", die Mail nennt sie dann allgemein."""
    import ca_backends
    return ca_backends.get_backend(f"hub:{provider_id}").get_ca_name()


def _notify_rejected(email: str, provider: str, note: str) -> None:
    try:
        import notification
        notification.send_hub_cert_rejected(email, _anbieter_label(provider) or provider, note)
    except Exception as exc:
        log.warning("hub_orders: Benachrichtigung (rejected) fehlgeschlagen: %s", exc)


# ── Bestätigungslink aus dem Postfach ────────────────────────────────────────

_CA_ABSENDER = ("certum.pl", "certum.eu", "swisssign", "sectigo", "digicert")


# Wie weit VOR dem gespeicherten Bestellzeitpunkt noch gesucht wird.
#
# ⚠️ Ohne diesen Vorlauf findet die Suche nichts. Die Zertifizierungsstelle
# verschickt die Bestätigungsmail, sobald sie die Bestellung annimmt — der
# lokale Zeitstempel entsteht aber erst danach: nach Antwort, Weiterreichen und
# Speichern. Die Mail ist also regelmässig ein paar Sekunden ÄLTER als der
# Vorgang, zu dem sie gehört; ohne Vorlauf kommt die Suche leer zurück.
#
# Grosszügig bemessen, weil der Filter ohnehin nur die Datenmenge begrenzt:
# Gefunden wird über die Referenz der Zertifizierungsstelle, und die ist
# eindeutig.
_MAIL_VORLAUF_MIN = 15


def _ab(seit: str) -> datetime | None:
    """Frühester Empfangszeitpunkt (mit Vorlauf) — None ohne/mit unlesbarem `seit`."""
    if not seit:
        return None
    try:
        return datetime.fromisoformat(seit) - timedelta(minutes=_MAIL_VORLAUF_MIN)
    except Exception:
        return None


def _zeitfilter(seit: str) -> str:
    """Graph-Filter auf den Empfangszeitpunkt — mit Vorlauf, oder leer."""
    ab = _ab(seit)
    if ab is None:
        return ""
    return "&$filter=receivedDateTime ge " + ab.strftime("%Y-%m-%dT%H:%M:%SZ")


async def bestaetigungslink(email: str, ref: str, seit: str = "") -> str:
    """Adresse aus der Bestätigungsmail der Zertifizierungsstelle — oder "".

    Warum überhaupt: Nach einer Bestellung schickt die CA eine Mail an das
    Postfach; erst der Klick darin löst die Ausstellung aus. Wer die Anlage
    betreut, sitzt aber nicht zwangsläufig an diesem Postfach — ohne den Link
    sähe er nur, dass nichts passiert.

    Die Mail wird über die **Referenz der Zertifizierungsstelle** gefunden, die
    im Betreff steht. „Die neueste Mail der CA" zu nehmen wäre bei zwei
    Bestellungen kurz hintereinander die falsche.

    Rein lesend. Der Klick bleibt beim Menschen; diese Funktion sucht nur die
    Adresse heraus.

    ⚠️ Lesen im Postfach eines anderen braucht dessen Einwilligung (oder die
    bewusste des Administrators) — `einwilligung.liegt_vor`. Hier geprüft, an
    der EINEN Stelle, die liest: Statusabfrage, Bestätigen-Knopf und
    `bestaetigungen_nachholen` laufen alle hierüber. Ohne Einwilligung "" —
    dann klickt der Postfachinhaber den Link der CA selbst. Seit v1.10.40
    entsteht eine Hub-Bestellung nur noch MIT Einwilligung
    (`einwilligung.verlangen`); dieser Fall bleibt für ältere Bestellungen und
    für eine nach der Bestellung widerrufene Einwilligung.
    """
    import einwilligung
    if not einwilligung.liegt_vor(email):
        return ""

    ref = (ref or "").strip()
    if not ref:
        return ""
    # Hybrid-Nutzer (Postfach in der lokalen Organisation): über EWS, mit
    # Anbindung — sonst gar nicht (Graph erreicht das Postfach nicht). EINE
    # Weiche für alle Postfach-Lesezugriffe: ews_onprem.postfach_weg.
    import ews_onprem
    weg = ews_onprem.postfach_weg(email)
    if weg == ews_onprem.WEG_GESPERRT:
        log.info("hub_orders: Postfach %s liegt in der lokalen Organisation, Anbindung an "
                 "Exchange lokal fehlt — Bestätigungsmail nicht lesbar", email)
        return ""
    if weg == ews_onprem.WEG_EWS:
        nachrichten = await _posteingang_ews(email, ref, seit)
    else:
        nachrichten = await _posteingang_graph(email, seit)
    if nachrichten is None:
        return ""

    import html as _html
    import re as _re
    for m in nachrichten:
        if ref not in (m.get("subject") or ""):
            continue
        absender = ((m.get("from") or {}).get("emailAddress") or {}).get("address", "").lower()
        if not any(a in absender for a in _CA_ABSENDER):
            continue
        koerper = _html.unescape((m.get("body") or {}).get("content", ""))
        # Nur Adressen mit Kennung: Bilder und Fusszeilen der Mail führen
        # ebenfalls auf die CA-Domäne, taugen aber nicht zur Bestätigung.
        treffer = [l for l in _re.findall(r'https://[^"\'<>\s]+', koerper)
                   if "erification" in l and len(l) > 60]
        if treffer:
            return treffer[0]
    return ""


async def _posteingang_graph(email: str, seit: str) -> list | None:
    """Jüngste 25 Mails per Graph (Betreff, Absender, Text) — None bei Fehler."""
    import httpx as _httpx
    import graph_client
    token = await graph_client._acquire_token_async()
    if not token:
        return None

    zeitfilter = _zeitfilter(seit)
    url = (f"https://graph.microsoft.com/v1.0/users/{email}"
           f"/mailFolders/inbox/messages"
           f"?$select=subject,from,body&$top=25"
           f"&$orderby=receivedDateTime desc{zeitfilter}")
    try:
        async with _httpx.AsyncClient(timeout=20) as c:
            r = await c.get(url, headers={"Authorization": f"Bearer {token}"})
        if r.status_code != 200:
            log.warning("hub_orders: Postfach %s nicht lesbar (HTTP %s)", email, r.status_code)
            return None
        return r.json().get("value", [])
    except Exception as exc:
        log.warning("hub_orders: Postfach %s nicht lesbar: %s", email, exc)
        return None


async def _posteingang_ews(email: str, ref: str, seit: str) -> list | None:
    """Dieselben Mails per EWS (Hybrid-Nutzer), in der Form des Graph-Abrufs.
    Der Server filtert zusätzlich auf die Referenz im Betreff — geprüft wird
    sie danach wie beim Graph-Weg. None bei Fehler (ews_onprem protokolliert
    den Ausgang)."""
    import ews_onprem
    try:
        return await asyncio.to_thread(ews_onprem.posteingang_als_graph, email,
                                       _ab(seit), ref, 25)
    except ews_onprem.EwsFehler as exc:
        log.warning("hub_orders: Postfach %s (Exchange lokal) nicht lesbar: %s", email, exc.detail)
        return None
    except Exception as exc:                                       # noqa: BLE001
        log.warning("hub_orders: Postfach %s (Exchange lokal) nicht lesbar: %s", email, exc)
        return None


async def bestaetigungen_nachholen() -> int:
    """Offene Bestellungen bestätigen, sofern die Automatik dafür aktiviert ist.
    In der ersten Stunde macht das schon `nachfassen`; hier kommt der Rest dran.

    ⚠️ WARUM SERVERSEITIG. Liefe die automatische Bestätigung nur aus einer
    geöffneten Browser-Seite heraus (der Fortschritts-Abruf der S/MIME-Seite
    sieht, dass eine Bestellung auf den Nutzer wartet, und stösst sie an),
    genügte das für eine einzelne Bestellung, bei der jemand zusieht. Für alles
    andere nicht:

      * Ein Sammellauf über hundert Postfächer wird nicht hundertfach angezeigt.
      * Beim automatischen Bestellen (Postfach wird eingeschaltet) hat niemand
        eine Seite offen — die Bestätigung unterbliebe dort IMMER.

    Die Zusage „läuft ohne Zutun" wäre damit an eine Bedingung geknüpft, die
    nirgends steht: dass der Betreiber den Browser offen lässt.

    Der Merkposten `bestaetigt_am` steht in der Metadatei der Bestellung. Ohne
    ihn liefe bei jedem Durchgang ein weiterer Aufruf zur Zertifizierungsstelle
    — alle paar Minuten, für jede offene Bestellung.

    Gibt die Anzahl der ausgelösten Bestätigungen zurück.
    """
    n = 0
    await _alle_vorab_klaeren()      # eine eben gefundene Bestellung gleich mit bestätigen
    for meta in list_pending():
        adresse = (meta.get("email") or "").lower()
        if not _selbst_bestaetigen(meta):
            continue
        try:
            ok, _ = await bestaetigen(meta)
            n += ok
        except Exception as exc:
            # Ein Postfach darf die übrigen nicht mitnehmen.
            log.warning("hub_orders: Bestätigung für %s fehlgeschlagen: %s", adresse, exc)
    return n


async def bestaetigen(meta: dict) -> tuple[bool, str]:
    """Eine offene Bestellung bei der Zertifizierungsstelle bestätigen und das
    Ergebnis in der Metadatei festhalten.

    ⚠️ EIN Weg für das Nachfassen und den 15-Minuten-Lauf; die S/MIME-Seite
    zeigt nur an. Eine eigene Kopie, die `bestaetigt_am` nicht setzt, ließe die
    Anzeige eine längst bestätigte Bestellung weiter für „wartet auf den
    Postfachinhaber“ halten und den Link anbieten — ein zweiter Klick endet bei
    Certum mit „The order is being processed“.

    ⚠️ HÖCHSTENS EIN AUFRUF JE BESTELLUNG ZUGLEICH. Lesen beide Läufe `bestaetigt_am` als leer und schicken je einen POST,
    bekommt der zweite von Certum HTTP 400 („being processed“), und wer ihn
    ausgelöst hat, sieht „abgelehnt“ — obwohl der erste mit 202 bestätigt
    hat. Wer zu spät kommt, ruft nicht mehr nach aussen, und
    der Merker wird frisch von der Platte gelesen, nicht aus dem `meta`, das
    der Aufrufer vor Sekunden geladen hat.

    Die Einwilligung prüft der Aufrufer (unterschiedliche Rückmeldung).
    """
    oid = meta["order_id"]
    if not _beanspruchen("bestaetigen", oid):
        return True, "Bestätigung läuft bereits."
    try:
        if _bestaetigt_am(oid):
            return True, "Bereits bestätigt."
        return await _bestaetigen(meta)
    finally:
        _freigeben("bestaetigen", oid)


def _bestaetigt_am(order_id: str) -> str:
    """`bestaetigt_am` aus der Metadatei auf der Platte — "" wenn nicht gesetzt."""
    try:
        return json.loads((_DIR / f"{order_id}.json").read_text()).get("bestaetigt_am") or ""
    except Exception:
        return ""


KEINE_MAIL = "Keine Bestätigungsmail gefunden."


async def _bestaetigen(meta: dict) -> tuple[bool, str]:
    import ca_bestaetigung
    import hub_client

    adresse = (meta.get("email") or "").lower()
    res = await hub_client.cert_get_order(meta["order_id"])
    # Nur wenn die Zertifizierungsstelle tatsächlich wartet. Ein Aufruf
    # „auf Verdacht" wäre ein Zugriff auf ein fremdes System ohne Anlass.
    if (res.get("status") or "") not in ("submitted", "pending", "waiting"):
        return False, "Die Bestellung wartet nicht auf eine Bestätigung."
    if ca_hat_angenommen(res):
        # Die Stelle hat die Bestätigung schon (z. B. Klick direkt in der Mail
        # oder vor v1.10.96 ohne Merker). Ein weiterer Aufruf endet mit HTTP 400
        # „being processed“ — stattdessen den Merker nachtragen.
        _merken_bestaetigt(meta["order_id"])
        return True, "Bereits bestätigt (Zertifizierungsstelle hat angenommen)."
    link = await bestaetigungslink(adresse, res.get("ref", ""), meta.get("created", ""))
    if not link:
        return False, KEINE_MAIL
    ok, meldung = await ca_bestaetigung.bestaetigen(link)
    log.info("hub_orders: Bestätigung für %s (%s): %s", adresse, meta["order_id"], meldung)
    if ok:
        _merken_bestaetigt(meta["order_id"])
        import ca_mails
        ca_mails.vormerken(meta["order_id"], adresse, res.get("ref", ""),
                         _ca_name(meta.get("provider", "")), bestellt_am=meta.get("created", ""))
    else:
        # Für die Anzeige, nicht nur im Protokoll.
        _merken(meta["order_id"], bestaetigung_fehler=meldung,
                bestaetigung_fehler_am=datetime.now(timezone.utc).isoformat())
    return ok, meldung


def _merken(order_id: str, **felder) -> None:
    pfad = _DIR / f"{order_id}.json"
    try:
        daten = json.loads(pfad.read_text())
        daten.update(felder)
        secure_io.write_secret_json(pfad, daten)
    except Exception as exc:
        log.warning("hub_orders: Merkposten für %s nicht geschrieben: %s", order_id, exc)


def _merken_bestaetigt(order_id: str) -> None:
    """Zeitpunkt der Bestätigung in der Metadatei festhalten."""
    pfad = _DIR / f"{order_id}.json"
    try:
        daten = json.loads(pfad.read_text())
        daten["bestaetigt_am"] = datetime.now(timezone.utc).isoformat()
        secure_io.write_secret_json(pfad, daten)
    except Exception as exc:
        log.warning("hub_orders: Merkposten für %s nicht geschrieben: %s", order_id, exc)


# ── Abbrechen (Storno) ────────────────────────────────────────────────────────
# EIN Weg für den Knopf „Bestellung abbrechen“ und den Nachhol-Lauf. Reihenfolge:
# erst beim Hub stornieren, dann lokal aufräumen. Ein Hub-Fehler verhindert das
# lokale Aufräumen NICHT — der Storno wird dann vorgemerkt und im
# Hintergrundlauf nachgeholt (`stornos_nachholen`). Einzige Ausnahme: Der Hub
# meldet die Bestellung als AUSGESTELLT — dann wird abgeholt statt verworfen
# (der Schlüssel liegt nur hier).

def _nachhol_pfad(order_id: str) -> Path:
    return _DIR / "storno_nachholen" / f"{order_id}.json"


async def abbrechen(order_id: str, actor: str = "") -> dict:
    """Bestellung abbrechen. Rückgabe {ok, meldung, erstattet_cents?, nachholen?}."""
    import hub_client
    meta_pfad = _DIR / f"{order_id}.json"
    if not meta_pfad.exists():
        return {"ok": False, "meldung": "Keine offene Bestellung."}
    vorab = json.loads(meta_pfad.read_text())
    if ist_vorab(vorab):
        # Ohne Auskunft des Hubs nie verwerfen: Der Schlüssel gehört vielleicht zu einem bezahlten Zertifikat.
        stand = await vorab_klaeren(vorab)
        if stand == "nicht_angekommen":
            return {"ok": True, "meldung": "Die Bestellung ist nicht zustande gekommen — es gibt nichts zu stornieren."}
        return {"ok": False, "meldung": "Die Bestellung liegt beim Hub inzwischen vor — zum Stornieren noch einmal abbrechen."
                if stand == "uebernommen" else "Der Hub hat noch nicht geantwortet, ob die Bestellung angekommen ist — "
                                               "abbrechen geht erst danach."}
    if not _beanspruchen("abbrechen", order_id):
        return {"ok": False, "meldung": "Abbruch läuft bereits."}
    # Nicht gleichzeitig mit einem Abholen: das könnte gerade einspielen.
    if not _beanspruchen("abholen", order_id):
        _freigeben("abbrechen", order_id)
        return {"ok": False, "meldung": "Die Bestellung wird gerade abgefragt — bitte gleich noch einmal."}
    try:
        meta = json.loads(meta_pfad.read_text())
        email = meta.get("email", "")
        if meta.get("source") == "digicert_direct":
            res = {"ok": False, "ende": True, "status": "unbekannt"}
            hinweis = " Die Bestellung im eigenen DigiCert-Konto bitte dort stornieren."
        else:
            res = await hub_client.cert_cancel_order(order_id)
            hinweis = ""
        if res.get("ende") and res.get("status") == "issued":
            # Inzwischen ausgestellt: abholen statt verwerfen.
            fertig = await _abholen(meta)
            return {"ok": False, "meldung": "Die Bestellung ist bereits ausgestellt"
                    + (" und wurde eingespielt." if fertig else " — Einspielen folgt.")}
        _remove(order_id)
        if res.get("ok"):
            betrag = int(res.get("erstattet_cents") or 0)
            meldung = "Bestellung storniert." + (f" Erstattet: {betrag / 100:.2f} €." if betrag else "")
        elif res.get("nachholen"):
            _nachhol_pfad(order_id).parent.mkdir(parents=True, exist_ok=True)
            secure_io.write_secret_json(
                _nachhol_pfad(order_id),
                {"order_id": order_id, "email": email, "am": datetime.now(timezone.utc).isoformat()})
            meldung = ("Bestellung hier abgebrochen. Der Betreiber-Hub war nicht erreichbar ("
                       + str(res.get("error", ""))[:120] + "); der Storno dort wird nachgeholt.")
        else:
            meldung = "Bestellung abgebrochen (beim Hub nicht mehr offen)." + hinweis
        _ende_merken(email, "storniert", "abgebrochen" + (f" von {actor}" if actor else ""))
        log.info("hub_orders: Order %s für %s abgebrochen von %s: %s", order_id, email,
                 actor or "?", meldung)
        return {"ok": True, "meldung": meldung, "erstattet_cents": int(res.get("erstattet_cents") or 0),
                "nachholen": bool(res.get("nachholen"))}
    finally:
        _freigeben("abholen", order_id)
        _freigeben("abbrechen", order_id)


async def stornos_nachholen() -> int:
    """Vorgemerkte Stornos beim Hub nachholen (Hintergrundlauf). Rückgabe: erledigt."""
    import hub_client
    erledigt = 0
    for pfad in sorted((_DIR / "storno_nachholen").glob("*.json")):
        try:
            oid = json.loads(pfad.read_text())["order_id"]
        except (OSError, ValueError, KeyError):
            pfad.unlink(missing_ok=True)
            continue
        res = await hub_client.cert_cancel_order(oid)
        if res.get("ok") or res.get("ende"):
            pfad.unlink(missing_ok=True)
            erledigt += 1
            log.info("hub_orders: Storno von %s beim Hub nachgeholt (%s)", oid,
                     "storniert" if res.get("ok") else f"nicht mehr offen: {res.get('status')}")
        else:
            log.warning("hub_orders: Storno von %s beim Hub weiter offen: %s", oid, res.get("error"))
    return erledigt


def stornos_offen() -> int:
    return len(list((_DIR / "storno_nachholen").glob("*.json")))
