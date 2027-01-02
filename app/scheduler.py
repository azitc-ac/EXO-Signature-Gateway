"""Background daemon: daily reports, cert expiry checks, LE auto-renewal,
S/MIME lifecycle management (user renewal notifications)."""
import asyncio
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import ausscheiden
import fristen
import gesundheit_store
import settings_store
import config

log = logging.getLogger(__name__)

# „Nie gelaufen“: NICHT 0.0 — time.monotonic() zählt ab Systemstart. Mit 0 lief
# der erste Takt nach einem Neustart des Hosts erst, wenn die Laufzeit des
# Systems das Intervall überschritt (Abgleich der MailUser erst nach 24 h).
_NIE = float("-inf")

_cert_alerts_sent: set[str] = set()   # admin alert dedup
ABGELAUFEN_TAKT = 7                     # Tage zwischen zwei Mails über ein ABGELAUFENES Zertifikat
_user_notif_sent: set[str] = set()    # user renewal notification dedup
_le_renewed_date: str = ""
_last_mailbox_refresh: float = _NIE     # monotonic; _NIE = nie gelaufen (triggers warm-up on first tick)
_MAILBOX_REFRESH_INTERVAL = 45 * 60    # refresh before exo_mailboxes' own 1h cache TTL expires
_last_acl_refresh: float = _NIE         # monotonic; _NIE = nie gelaufen (triggers fetch on first tick)
_ACL_REFRESH_INTERVAL = 12 * 60 * 60   # Exchange IP ranges change rarely — twice a day is plenty
_last_hub_orders_poll: float = _NIE     # monotonic; _NIE = nie gelaufen (triggers poll on first tick)
_HUB_ORDERS_INTERVAL = 15 * 60         # offene Hub-Zertifikatsbestellungen + Katalog-Refresh
_last_ca_mails_run: float = _NIE        # monotonic; _NIE = nie gelaufen (läuft beim ersten Takt)
_CA_MAILS_INTERVAL = 2 * 60            # Mails der Zertifizierungsstelle ersetzen; ohne Vormerkung kein Abruf
_last_health_run: float = _NIE          # monotonic; _NIE = nie gelaufen (triggers run on first tick)
_HEALTH_INTERVAL = 30 * 60             # Postfach-Gesundheit periodisch, damit die Übersicht
                                       # auch ohne Knopfdruck einen aktuellen Stand zeigt
_last_retry_run: float = _NIE           # monotonic; _NIE = nie gelaufen (triggers run on first tick)
_last_vorbereitung_run: float = _NIE
_VORBEREITUNG_INTERVAL = 20 * 60       # Regelprobe für vorbereitete, noch nicht belegte Postfächer
_last_regelzustand_run: float = _NIE
_REGELZUSTAND_INTERVAL = 60 * 60       # Signatur-Regelzustand (Bypass ohne Wächter erkennen): stündlich
_REGELZUSTAND_NACH_RESET = 10 * 60     # nach einem Zurücksetzen frühestens so bald erneut
_RETRY_INTERVAL = 60                   # jede Minute — feinste Exchange-Retry-Stufe ist 1 min
                                       # (Glitch); die eigentliche Kadenz steckt pro Mail in
                                       # held_mails.next_retry
_last_domaenen_run: float = _NIE
_last_mailuser_run: float = _NIE        # monotonic; _NIE = nie gelaufen (triggers run on first tick)
_DOMAENEN_INTERVAL = 24 * 60 * 60      # akzeptierte Domänen täglich auffrischen
_MAILUSER_INTERVAL = 24 * 60 * 60      # onprem-MailUser-Liste täglich abgleichen (Per-Empfänger-Routing)
_last_teams_katalog_run: float = _NIE   # monotonic; _NIE = nie gelaufen (läuft beim ersten Takt)
_TEAMS_KATALOG_INTERVAL = 24 * 60 * 60  # Fassung der Teams-Apps im Katalog (Aufgabe „veraltet“)
_last_zert_bedingungen_run: float = _NIE   # läuft beim ersten Takt nach dem Start
_last_rechte_run: float = _NIE
_last_gruppen_run: float = _NIE
_last_app_bereich_run: float = _NIE
_last_benachr_gruppe_run: float = _NIE
_ZERT_BEDINGUNGEN_INTERVAL = 6 * 60 * 60
_RECHTE_INTERVAL = 6 * 60 * 60
_GRUPPEN_INTERVAL = 45 * 60
_APP_BEREICH_INTERVAL = 10 * 60      # nachsehen; ein Lauf nur, wenn app_bereich.faellig
_last_addin_katalog_run: float = _NIE   # monotonic; _NIE = nie gelaufen (läuft beim ersten Takt)
_last_addin_hinweis_run: float = _NIE
_ADDIN_HINWEIS_INTERVAL = 60 * 60       # ist ein Outlook-Add-in hochzuladen? (addin_hinweis.py)
_ADDIN_KATALOG_INTERVAL = 24 * 60 * 60  # Fassung der Outlook-Add-ins im Katalog (Aufgabe „veraltet“), auch ohne Postfachlauf
_last_probe_run: float = _NIE           # monotonic; _NIE = nie gelaufen (triggers run on first tick)
_last_dkim_run: float = _NIE           # monotonic; DKIM-Wechsel abschließen, sobald im DNS
_DKIM_INTERVAL = 60 * 60
_PROBE_INTERVAL = 15 * 60              # Direktversand-Probe: Ankunft prüfen (jeder Takt), Senden täglich
_last_owa_run: float = _NIE             # monotonic; _NIE = nie gelaufen
_OWA_INTERVAL = 60 * 60                # OWA-Signatur lokal (owa_signatur.py): stündlich, geschrieben wird nur bei Änderung
_last_ews_bereich_run: float = _NIE     # monotonic; _NIE = nie gelaufen
_EWS_BEREICH_INTERVAL = 60 * 60        # Gruppe des EWS-Dienstkontos (ews_bereich.py): stündlich
                                       # abgleichen — mit Schalter aus nur messen (Aufgabe)
_last_dyn_gruppen_run: float = _NIE     # monotonic; _NIE = nie gelaufen (triggers run on first tick)
_DYN_GRUPPEN_INTERVAL = 60 * 60        # Entra-Schnappschuss der dynamischen Gruppen
                                       # (dynamische_gruppen.py): stündlich, nur wenn es welche gibt
_last_dmarc_run: float = _NIE           # monotonic; _NIE = nie gelaufen
_last_plattenplatz_run: float = _NIE
_PLATTENPLATZ_INTERVAL = 60 * 60        # Datenvolumen prüfen (plattenplatz.py): stündlich
_last_update_run: float = _NIE
_last_komponenten_run: float = _NIE
_KOMPONENTEN_INTERVAL = 60 * 60         # Soll-Stand der Komponenten (komponenten.py): stündlich nachsehen, abgefragt höchstens einmal in 24 h
_UPDATE_INTERVAL = 60 * 60              # neue Fassung (update_stand.py): stündlich nachsehen, gefragt wird höchstens einmal in 24 h
_last_ketten_run: float = _NIE
_KETTEN_INTERVAL = 6 * 60 * 60          # fehlende S/MIME-Ketten nachladen: beim Start, dann alle 6 h
_DMARC_INTERVAL = 15 * 60              # DMARC-Berichte (dmarc_berichte.py): alle 15 min nachsehen,
                                       # ob ein Abruf fällig ist (TAKT_H) — abgerufen wird seltener
_last_ooo_run: float = _NIE             # monotonic; _NIE = nie gelaufen (triggers run on first tick)
_OOO_INTERVAL = 10 * 60                # zentrale Abwesenheitsnotiz normalisieren; dank
                                       # Idempotenz (nur PATCH bei echter Abweichung) ist
                                       # häufiges Pollen unschädlich für Exchanges Dedup
_last_notbetrieb_run: float = _NIE      # monotonic; _NIE = nie gelaufen (triggers run on first tick)
_NOTBETRIEB_INTERVAL = 15 * 60         # Schatten nachführen (Graph-Delta, nur Änderungen)


def notbetrieb_bald() -> None:
    """Nach Einrichten oder Entsperren der Kopie: Abgleich im nächsten Takt statt nach bis zu 15 Minuten. Er liest beim
    ersten Mal auch die Kontenliste aus Entra, ohne die eine abweichende Microsoft-Adresse nicht anmelden kann."""
    global _last_notbetrieb_run
    _last_notbetrieb_run = _NIE
_NOTBETRIEB_RECHTE_INTERVAL = 24 * 60 * 60  # Postfachrechte (EXO-PowerShell) täglich


# ── TLS / Let's Encrypt ───────────────────────────────────────────────────────

def _tls_days_left() -> tuple[int, str, str] | None:
    """Return (days_left, expiry_str, domain) for TLS cert, or None."""
    import config
    domain = settings_store.get("LE_DOMAIN") or ""
    cert_path = Path(config.SMTP_TLS_CERT)
    if not cert_path.exists():
        return None
    try:
        from cryptography import x509
        from smime_store import _get_expiry
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        now = datetime.now(timezone.utc)
        expiry = _get_expiry(cert)
        days = (expiry - now).days
        if not domain:
            # ⚠️ Ohne diese Ableitung schaltet eine leere LE_DOMAIN in
            # _check_tls_cert („or not domain") die Auto-Erneuerung UND den
            # Ablauf-Alarm still ab — ein certbot-verwaltetes Zertifikat mit
            # leerer LE_DOMAIN liefe unbemerkt ab. Die Domain aus dem
            # Zertifikat (CN) ableiten, damit beides greift.
            try:
                from cryptography.x509.oid import NameOID
                domain = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
            except Exception:                                     # noqa: BLE001
                domain = ""
        return days, expiry.strftime("%d.%m.%Y"), domain
    except Exception as exc:
        log.warning("scheduler: TLS cert read failed: %s", exc)
        return None


def _try_le_renewal(domain: str, days_left: int, expiry_str: str) -> None:
    """Erneuerung über die gemeinsame Quelle `le_certbot` (dieselben Verzeichnisse
    und dieselbe Übernahme wie die Ausstellung — siehe le_certbot-Docstring).

    Höchstens ein Versuch je Tag. Bei tatsächlicher Erneuerung wird das Zertifikat
    schon von `le_certbot` an den Listener-Pfad übernommen; hier folgt der Neustart,
    denn der Listener liest das Zertifikat beim Start. Greift die Erneuerung nicht
    (kein certbot-verwaltetes Zert, unverändert, Fehler), wird der nahende Ablauf
    gemeldet, damit nichts still ausläuft."""
    global _le_renewed_date
    today = datetime.now().strftime("%Y-%m-%d")
    if _le_renewed_date == today:
        return
    _le_renewed_date = today

    if (settings_store.get("LE_METHODE") or "http01") == "dns01":
        status, info = _dns01_erneuern(days_left)
    else:
        import le_certbot
        log.info("scheduler: TLS cert expires in %d days, running certbot renew…", days_left)
        status, info = le_certbot.erneuern()
    import tls_erneuerung
    tls_erneuerung.lauf_merken(status, info)

    if status == "renewed":
        log.info("scheduler: TLS cert renewed – new expiry %s. Restarting to load it.", info)
        if settings_store.get("NOTIFY_LE_EVENTS") is not False:
            import notification
            notification.send_le_renewed(domain, info)
        import main
        main._schedule_self_restart()
        return

    log.warning("scheduler: TLS renew ineffektiv (status=%s, %s) – sende Ablauf-Alarm",
                status, info)
    if settings_store.get("NOTIFY_LE_EVENTS") is not False:
        import notification
        notification.send_le_expiry_alert(domain, days_left, expiry_str,
                                          zu_tun=_zu_tun_gemeinsam())


def _dns01_erneuern(days_left: int) -> tuple[str, str]:
    """DNS-01 über die DNS-API erneuern — DIESELBE Funktion wie die Ausstellung
    (`tls_acme_dns.automatisch`); certbot wird bei `LE_METHODE = dns01` gar nicht
    gefragt. Nur, wenn das ausgelieferte Zertifikat von Let's Encrypt ist und
    alle Namen aus LE_DOMAIN trägt — ein bewusst importiertes Zertifikat wird
    nicht überschrieben. Rückgabe wie `le_certbot.erneuern`: (status, info)."""
    import asyncio
    import config
    import tls_acme_dns
    from cryptography import x509
    provider = (settings_store.get("DNS01_PROVIDER") or "").strip()
    try:
        namen = tls_acme_dns.namen_aus(settings_store.get("LE_DOMAIN")
                                       or settings_store.get("PUBLIC_HOSTNAME") or "")
    except ValueError as exc:
        return "error", str(exc)
    try:
        cert = x509.load_pem_x509_certificate(Path(config.SMTP_TLS_CERT).read_bytes())
    except Exception as exc:                                  # noqa: BLE001
        return "error", f"Zertifikat nicht lesbar: {exc}"
    # Dieselbe Bedingung, nach der die TLS-Karte „automatisch“ anzeigt.
    import tls_erneuerung
    if tls_erneuerung.dns01_hindernis(cert):
        log.warning("scheduler: TLS-Zertifikat läuft in %d Tagen ab und wird nicht automatisch "
                    "erneuert (DNS-01 ohne DNS-Provider bzw. kein passendes Let's-Encrypt-"
                    "Zertifikat) — bitte selbst erneuern", days_left)
        return "not_managed", "DNS-01 ohne DNS-Provider"
    log.info("scheduler: TLS-Zertifikat läuft in %d Tagen ab — Erneuerung über DNS-01 (%s)",
             days_left, provider)
    try:
        info = asyncio.run(tls_acme_dns.automatisch(
            # Immer Produktion: Staging ist seit v1.13.17 nur eine Probe und wird nie
            # installiert. Ein Staging-Zertifikat am Listener (aus älteren Fassungen)
            # bliebe sonst bei jeder Erneuerung liegen, bis es abläuft.
            namen, (settings_store.get("LE_EMAIL") or "").strip(), staging=False))
    except Exception as exc:                                  # noqa: BLE001
        log.error("scheduler: Erneuerung des TLS-Zertifikats über DNS-01 (%s) fehlgeschlagen: %s",
                  provider, exc)
        return "error", str(exc)
    bis = info.get("not_after") or ""
    try:
        bis = datetime.fromisoformat(bis).strftime("%d.%m.%Y")
    except ValueError:
        bis = bis[:10] or "?"
    return "renewed", bis


def _zu_tun_gemeinsam() -> str:
    """Alarmtext für das gemeinsame Zertifikat nach seiner Herkunft: von Let's
    Encrypt (auch Staging) lässt es sich in der Oberfläche erneuern, alles andere
    wurde importiert und braucht einen neuen Import."""
    import notification
    try:
        from cryptography import x509
        cert = x509.load_pem_x509_certificate(Path(config.SMTP_TLS_CERT).read_bytes())
        if "Let's Encrypt" in cert.issuer.rfc4514_string():
            return notification.ZU_TUN_LETS_ENCRYPT
    except Exception:                                         # noqa: BLE001
        pass
    return notification.ZU_TUN_IMPORTIERT


def _check_tls_cert() -> None:
    result = _tls_days_left()
    if result is None:
        return
    days, expiry_str, domain = result
    renew_days = fristen.tage("LE_RENEW_DAYS")
    if days > renew_days or not domain:
        return
    # Auto-Renew abgeschaltet → nicht selbst erneuern, aber den nahenden Ablauf
    # melden, damit ein Zertifikat nicht still ausläuft (dieser Lauf ist täglich).
    if settings_store.get("LE_AUTO_RENEW") is False:
        if settings_store.get("NOTIFY_LE_EVENTS") is not False:
            import notification
            notification.send_le_expiry_alert(domain, days, expiry_str,
                                              zu_tun=_zu_tun_gemeinsam())
        return
    _try_le_renewal(domain, days, expiry_str)


def _check_smtp_cert() -> None:
    """Separates SMTP-Listener-Zert (smtp_cert): der Listener serviert es bevorzugt,
    es wird aber nur per Upload gesetzt und hat KEINEN Auto-Renew. Prüften
    Scheduler und Health nur das gemeinsame Zert, liefe ein separates STILL ab.
    Hier daher
    NUR Ablauf-Alarm, kein certbot (das separate Zert verwaltet certbot nicht)."""
    import smtp_cert
    if not smtp_cert.aktiv():
        return
    try:
        from cryptography import x509
        from smime_store import _get_expiry
        cert = x509.load_pem_x509_certificate(smtp_cert.CERT.read_bytes())
        expiry = _get_expiry(cert)
        days = (expiry - datetime.now(timezone.utc)).days
    except Exception as exc:                          # noqa: BLE001
        log.warning("scheduler: separates SMTP-Zert nicht lesbar: %s", exc)
        return
    renew_days = fristen.tage("LE_RENEW_DAYS")
    if days > renew_days:
        return
    if settings_store.get("NOTIFY_LE_EVENTS") is not False:
        import notification
        info = smtp_cert.info()
        san = info.get("san") or []
        label = san[0] if san else (info.get("subject") or "SMTP-Listener-Zert")
        notification.send_le_expiry_alert(label, days, expiry.strftime("%d.%m.%Y"),
                                          zu_tun=notification.ZU_TUN_SMTP_SEPARAT)


# ── S/MIME cert alerts + lifecycle ───────────────────────────────────────────

def _get_gateway_url() -> str:
    """Aussenadresse für die Selbstbedienungs-Links in Erinnerungsmails.

    Keine eigene Rangfolge: Eine, die PUBLIC_HOSTNAME nicht kennt, schickte
    auf einem Gateway, das nur diesen gesetzt hat, Links als
    `https://localhost:8080` an die Postfachinhaber. Siehe `aussenadresse` für
    die eine Rangfolge.
    """
    import aussenadresse
    return aussenadresse.basis()


# Die Ereignisschleife der Weboberfläche (uvicorn, eigener Thread). Gesetzt
# beim Start in webui.app._lifespan. Der Scheduler läuft in einem Thread OHNE
# Schleife; was dort Folgeaufgaben anlegt, muss in DIESER Schleife laufen.
_web_schleife: "asyncio.AbstractEventLoop | None" = None


def web_schleife_setzen(schleife: "asyncio.AbstractEventLoop") -> None:
    global _web_schleife
    _web_schleife = schleife


async def _samt_folgeaufgaben(coro):
    """`coro` ausführen und danach warten, bis alle Aufgaben fertig sind, die sie
    in dieser Schleife angelegt hat (ACME: Postfachabfrage → Abschluss)."""
    ergebnis = await coro
    while True:
        rest = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
        if not rest:
            return ergebnis
        await asyncio.gather(*rest, return_exceptions=True)


def _erneuerung_starten(coro, timeout: float = 180):
    """Eine Zertifikatsbestellung aus dem Scheduler-Thread anstoßen.

    ⚠️ Nicht `asyncio.run(coro)`: `initiate_acme_order` legt die Postfachabfrage
    per `create_task` an und kehrt zurück — `asyncio.run` bricht beim Beenden alle
    offenen Aufgaben ab — die Abfrage liefe NIE: Bei CASTLE ist das alte
    Zertifikat zu diesem Zeitpunkt schon widerrufen, ein neues käme nicht, und
    keine Meldung (die 20-Minuten-Frist liefe in der abgebrochenen Aufgabe). Deshalb in der Schleife der Weboberfläche — derselbe Ort wie
    „Jetzt erneuern“ in der Oberfläche. Ausnahmen (EinwilligungFehlt …) kommen
    hier an. Ohne laufende Weboberfläche (Tests, Werkzeuge): eigene Schleife,
    die bis zum Ende der Folgeaufgaben wartet."""
    schleife = _web_schleife
    if schleife is not None and schleife.is_running():
        return asyncio.run_coroutine_threadsafe(coro, schleife).result(timeout)
    log.warning("scheduler: Weboberfläche läuft nicht — Erneuerung im Scheduler-Thread, "
                "wartet bis zum Abschluss")
    return asyncio.run(_samt_folgeaufgaben(coro))


_ACME_LAEUFT = ("bestellung_wiederholen", "waiting_challenge", "processing_challenge", "challenge_replied", "antwort_wartet", "validating",
                "finalizing")


def _bestellung_offen(email: str) -> str:
    """Läuft für dieses Postfach schon eine Bestellung? Grund als Text, sonst "".

    Ohne diese Prüfung bestellte der tägliche Lauf an JEDER Schwelle neu, solange
    das alte Zertifikat Standard ist — bei Hub-Anbietern mit Bestätigungsmail
    (kostenpflichtig) und bei einer laufenden CASTLE-Challenge entstünde so eine
    zweite Bestellung. Eine CASTLE-Challenge gilt höchstens einen Tag als
    laufend (Zeitgrenze 30 min); eine Hub-Bestellung, bis der Hub sie erfüllt
    oder ablehnt — sie steht sichtbar unter S/MIME."""
    adresse = (email or "").strip().lower()
    try:
        import hub_orders
        for o in hub_orders.list_pending():
            if (o.get("email") or "").strip().lower() == adresse:
                return f"offene Bestellung {o.get('order_id')} bei {o.get('provider')}"
    except Exception as exc:                                   # noqa: BLE001
        log.warning("scheduler: offene Hub-Bestellungen nicht lesbar: %s", exc)
    try:
        import acme_state
        o = acme_state.get_order(adresse) or acme_state.get_order(email) or {}
        if o.get("status") in _ACME_LAEUFT:
            erstellt = datetime.fromisoformat(o.get("created") or "1970-01-01T00:00:00+00:00")
            if erstellt.tzinfo is None:
                erstellt = erstellt.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - erstellt < timedelta(days=1):
                return f"CASTLE-Bestellung läuft ({o.get('status')})"
    except Exception as exc:                                   # noqa: BLE001
        log.warning("scheduler: ACME-Auftrag für %s nicht lesbar: %s", email, exc)
    return ""


# Tage vor dem Ablauf, an denen „Postfachinhaber benachrichtigen“ erinnert.
ERINNERUNG_TAGE = (1, 7, 14, 30)
_erneuerung_sperre = threading.Lock()


def _erneuern(user_cfg: dict) -> bool:
    """Gilt „Automatisch erneuern“? Fehlt der Eintrag, zählt `notify_user` (Altbestand)."""
    return bool(user_cfg.get("auto_renew", user_cfg.get("notify_user", False)))


def _bezugsweg_name(user_cfg: dict) -> str:
    if user_cfg.get("backend"):
        return user_cfg["backend"]
    # Ohne eigenen Bezugsweg: die Vorgabe (registry.bezugsweg) NUR bei
    # ausdrücklich gesetztem „Automatisch erneuern“. Ein Altbestand mit
    # nur „benachrichtigen“ gilt ebenfalls als auto_renew — der soll
    # nicht plötzlich (womöglich kostenpflichtig) bestellen (registry.py).
    from ca_backends.registry import bezugsweg
    return bezugsweg(user_cfg) if user_cfg.get("auto_renew") is True else "assisted_manual"


def _automatisch_erneuern(email: str, cert_info: dict, user_cfg: dict) -> str:
    """Der eine Weg der automatischen Verlängerung, für Tageslauf und Oberfläche.

    "" = hier nicht zuständig (Automatik aus, Weg bestellt nicht, S/MIME aus,
    Bestellung gescheitert), sonst was geschah: "wartet", "laeuft",
    "angekuendigt", "bestellt", "angefragt" (Einwilligung fehlt), "abgelehnt" (vom
    Postfachinhaber, für dieses Zertifikat)."""
    import erneuerung_vorankuendigung as ev
    import mailbox_match
    from ca_backends import get_backend
    backend_name = _bezugsweg_name(user_cfg)
    backend = get_backend(backend_name)
    if not _erneuern(user_cfg) or not backend.can_auto_renew():
        return ""
    if not mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, email).get("smime"):
        log.warning("scheduler: skipping auto-renewal for %s — S/MIME deactivated", email)
        return ""
    with _erneuerung_sperre:
        was = ev.schritt(email, cert_info)
        if was == "warten":
            return "wartet"
        offen = _bestellung_offen(email)
        if offen:
            log.info("scheduler: keine neue Bestellung für %s — %s", email, offen)
            return "laeuft"
        if was == "ankuendigen":
            ev.ankuendigen(email, cert_info, backend.get_ca_name(), fristen.tage("CERT_ORDER_DAYS"),
                           frage_weg=backend_name if backend.liest_postfach() else "")
            return "angekuendigt"
        if not ev.versuch_erlaubt(email, cert_info):
            return "wartet"
        vorher = ev.versuch_vermerken(email, cert_info)
        try:
            import zertifikat_herkunft
            with zertifikat_herkunft.als(zertifikat_herkunft.AUTOMATISCH):
                _erneuerung_starten(backend.initiate_renewal(email, user_cfg))
            log.info("scheduler: auto-renewal initiated for %s via %s", email, backend_name)
            ev.bestellt(email)
            return "bestellt"
        except NotImplementedError:
            log.info("scheduler: %s auto-renewal not implemented", backend_name)
        except Exception as exc:                             # noqa: BLE001
            import acme_state
            if isinstance(exc, acme_state.EinwilligungFehlt):
                # Ohne Einwilligung keine Verlängerung im Namen des Inhabers —
                # stattdessen ihn fragen (höchstens eine offene Anfrage,
                # sonst käme bei jedem Lauf eine neue Mail). Als Versuch zählt
                # das nicht: Sobald sie da ist, wird bestellt.
                import einwilligung
                ev.versuch_zuruecknehmen(email, vorher)
                gesendet = einwilligung.anfrage_senden(email, backend_name, "", von="verlaengerung")
                if not gesendet and einwilligung.abgelehnt(email):
                    # Kein Rückfall auf die Erinnerung an den Inhaber: Er hat entschieden, die Verwaltung weiß es.
                    log.info("scheduler: keine Verlängerung für %s — der Postfachinhaber hat abgelehnt oder widerrufen", email)
                    return "abgelehnt"
                log.warning("scheduler: Verlängerung für %s wartet auf Einwilligung (%s)",
                            email, "Anfrage verschickt" if gesendet else "Anfrage läuft bereits")
                return "angefragt" if einwilligung.offene_anfrage(email) else ""
            log.error("scheduler: auto-renewal failed for %s (%s): %s", email, backend_name, exc)
    return ""


def gleich_erneuern(email: str) -> str:
    """Nach dem Einschalten der Automatik oder der Einwilligung: Ist die Frist zum
    Bestellen schon da, nicht bis zum Tageslauf warten. Angekündigt wird hier
    nicht, das bleibt dem Tageslauf. Rückgabe wie `_automatisch_erneuern`.
    Nicht aus der Schleife der Weboberfläche rufen, sondern per to_thread."""
    import erneuerung_vorankuendigung as ev
    import smime_store
    certs = smime_store.list_user_certs(email)
    c = next((x for x in certs if x.get("is_default")), certs[0] if certs else None)
    if not c or c.get("error") or ev.schritt(email, c) != "bestellen":
        return ""
    return _automatisch_erneuern(email, c, (settings_store.get("CA_USER_CONFIG") or {}).get(email) or {})


def _send_user_renewal_notification(
    email: str,
    cert_info: dict,
    user_cfg: dict,
    threshold: int,
) -> None:
    """Den Postfachinhaber an den Ablauf erinnern, wenn das Gateway nicht selbst erneuert."""
    import selfservice
    import notification
    backend_name = _bezugsweg_name(user_cfg)
    notify_user = user_cfg.get("notify_user", False)

    if notify_user:
        token = selfservice.generate_token(email)
        upload_url = f"{_get_gateway_url()}/smime/renew/{token}"
        try:
            ok = notification.send_renewal_notification_to_user(
                user_email=email,
                cert_info=cert_info,
                upload_url=upload_url,
                backend_name=backend_name,
                user_config=user_cfg,
            )
            if ok:
                log.info("scheduler: renewal notification sent to %s (≤%d days)", email, threshold)
            else:
                log.warning("scheduler: renewal notification delivery failed for %s", email)
        except Exception as exc:
            log.error("scheduler: renewal notification error for %s: %s", email, exc)


def _check_smime_lifecycle() -> None:
    """
    1. Send admin alert for expiring SIGNING certs (own mailboxes).
    2. For S/MIME-enabled users with notify_user=True: send per-threshold
       renewal notifications to the user themselves.

    ⚠️ Empfänger-Zertifikate (Kommunikationspartner) lösen BEWUSST keinen
    Admin-Alarm aus. Sie sind für den Betreiber nicht handhabbar — es ist das
    Zertifikat eines Fremden, das sich beim nächsten signierten Eingang von
    selbst erneuert (store_recipient_cert). Eine tägliche, dringlich wirkende
    Mail über den Ablauf eines Partner-Zertifikats, mit dem evtl. nie
    verschlüsselt wurde, ist reines Rauschen. Nur eigene Signatur-Zertifikate
    kann und muss der Betreiber erneuern — nur die werden gemeldet.
    """
    import smime_store
    import notification

    warn_days = fristen.tage("CERT_WARN_DAYS")
    ca_user_config: dict = settings_store.get("CA_USER_CONFIG") or {}
    today = datetime.now().strftime("%Y-%m-%d")

    # ── Admin alerts (eigene Signatur-Zertifikate) ─────────────────────────
    # Vor dem Ablauf täglich. NACH dem Ablauf nur noch alle ABGELAUFEN_TAKT
    # Tage, nicht jeden Tag ohne Ende. Gemerkt in den Einstellungen, nicht im
    # Speicher: Ein täglich neu startendes Gateway mahnte sonst täglich weiter.
    gemeldet_alt = settings_store.get("_ZERT_ABGELAUFEN_GEMELDET") or {}
    gemeldet = {}
    for c in ausscheiden.ohne_ausgeschiedene(smime_store.list_certs()):
        if c.get("error"):
            continue
        email = c.get("email", "")
        days = c.get("days_left", 999)
        if days < 0:
            letzt = gemeldet_alt.get(email, "")
            gemeldet[email] = letzt
            try:
                frisch = bool(letzt) and (datetime.strptime(today, "%Y-%m-%d")
                                          - datetime.strptime(letzt, "%Y-%m-%d")).days < ABGELAUFEN_TAKT
            except ValueError:
                frisch = False
            if frisch:
                continue
            if settings_store.get("NOTIFY_SMIME_EXPIRY") is not False:
                if notification.send_cert_expiry_alert(c):
                    gemeldet[email] = today
            continue
        admin_key = f"admin:{email}:{today}"
        if days <= warn_days and admin_key not in _cert_alerts_sent:
            _cert_alerts_sent.add(admin_key)
            if settings_store.get("NOTIFY_SMIME_EXPIRY") is not False:
                notification.send_cert_expiry_alert(c)
    if gemeldet != gemeldet_alt:
        settings_store.force_update({"_ZERT_ABGELAUFEN_GEMELDET": gemeldet})

    # ── User renewal notifications (signing certs only) ────────────────────
    for c in ausscheiden.ohne_ausgeschiedene(smime_store.list_certs()):
        if c.get("error"):
            continue
        email = c.get("email", "")
        days = c.get("days_left", 999)
        if c.get("widerrufen"):
            # Widerrufenes Standard-Zertifikat: signiert nicht mehr → wie
            # abgelaufen behandeln, nicht erst kurz vor seinem alten Ablauf.
            days = 0
        user_cfg = ca_user_config.get(email, {})
        if _automatisch_erneuern(email, c, user_cfg) or not user_cfg.get("notify_user", False):
            continue
        expiry = c.get("expiry", "")
        for threshold in ERINNERUNG_TAGE:
            if days > threshold:
                continue
            user_key = f"user:{email}:{expiry}:{threshold}"
            if user_key in _user_notif_sent:
                continue
            _send_user_renewal_notification(email, c, user_cfg, threshold)
            _user_notif_sent.add(user_key)
            # Only notify for the most urgent applicable threshold today
            break


# ── Daily runner ──────────────────────────────────────────────────────────────

def _ortszeit_jetzt() -> datetime:
    """Uhr des Tageslaufs: die Zeitzone, die neben „Berichtszeitpunkt“ steht, nicht die des Containers (meist UTC)."""
    return datetime.now(settings_store.anzeige_zone())


def _should_run_daily(last_run_date: str) -> bool:
    now = _ortszeit_jetzt()
    today = now.strftime("%Y-%m-%d")
    if last_run_date == today:
        return False
    report_time = (settings_store.get("DAILY_REPORT_TIME") or "08:00").strip()
    try:
        hour, minute = map(int, report_time.split(":"))
    except ValueError:
        hour, minute = 8, 0
    return now.hour > hour or (now.hour == hour and now.minute >= minute)


def _check_license_expiry() -> None:
    """Erinnerung, dass eine Fair-Use-Lizenz demnächst abläuft (30/14/7/1 Tage) —
    damit rechtzeitig verlängert/neu gekauft werden kann.

    ⚠️ Ist die Lizenz bereits ABGELAUFEN, wird NICHT (mehr) benachrichtigt. Das ist
    ein Dauerzustand; die Vorab-Warnungen haben rechtzeitig erinnert. Ein
    Fair-Use-Produkt mahnt den Betreiber danach nicht täglich per Mail — unabhängig
    davon, ob die Freigrenze überschritten wird. (Der In-Memory-Dedup wird bei
    jedem Container-Neustart geleert; ein täglich neu startendes Gateway mahnte
    sonst täglich erneut die längst abgelaufene Lizenz an.)
    status() liefert für eine abgelaufene Lizenz kein `expires` → der frühe
    Ausstieg unten greift von selbst.

    Dedup der Vorab-Warnungen in-memory pro Schwelle — nach Container-Restart
    maximal eine Wiederholung, gleiche Semantik wie die Zertifikats-Warnungen."""
    try:
        import license as _lic
        import notification
        st = _lic.status()
        expires = st.get("expires") or ""
        if not expires:
            return  # keine (gültige, befristete) Lizenz → nichts zu erinnern
        from datetime import date
        days_left = (date.fromisoformat(expires) - date.today()).days
        # Aufsteigend: die KLEINSTE passende Schwelle zählt (10 Tage Rest → 14),
        # sonst würde immer 30 matchen und die Eskalationen 14/7/1 nie feuern
        for t in (1, 7, 14, 30):
            if days_left <= t:
                dedup = f"license:{st.get('lic_id')}:{t}"
                if dedup not in _cert_alerts_sent:
                    notification.send_license_expiry_warning(st, days_left)
                    _cert_alerts_sent.add(dedup)
                break
    except Exception as exc:
        log.warning("scheduler: license expiry check failed: %s", exc)


def _aufraeumen_taeglich() -> None:
    """Aufräumen ohne den Tenant anzufassen (auch in der Rolle „Nur Notbetrieb“)."""
    # Mailprotokoll: Ohne täglichen Takt hinge die Frist davon ab, wie oft der Container neu startet.
    try:
        import fristen
        import mail_audit
        mail_audit.prune_old_events(retention_days=fristen.tage("NACHWEIS_RETENTION_DAYS"),
                                    langzeit_days=fristen.tage("KRYPTO_LOG_RETENTION_DAYS"))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Mailprotokoll nicht aufgeräumt: %s", exc)
    # Portal: Absender warnen, deren Nachricht niemand abgerufen hat, danach Abgelaufenes löschen
    try:
        import notification
        import portal_store
        for m in portal_store.laeuft_ungelesen_ab() if portal_store._DB_PATH.exists() else []:
            if notification.send_portal_ablauf(m):
                portal_store.gewarnt(m["token"])
    except Exception as exc:
        log.warning("scheduler: Portal-Ablaufwarnung fehlgeschlagen: %s", exc)
    try:
        import portal_store
        n = portal_store.cleanup_expired()
        if n:
            log.info("scheduler: portal cleanup: %d expired messages removed", n)
    except Exception as exc:
        log.warning("scheduler: portal cleanup failed: %s", exc)

    # Relay-Zähler/-Aggregate jenseits der Aufbewahrung verwerfen (Funktion aus
    # relay_hosts, der Takt kommt von hier).
    try:
        import relay_hosts
        import relay_stats
        relay_hosts.aufraeumen()
        relay_stats.aufraeumen()
    except Exception as exc:
        log.warning("scheduler: relay cleanup failed: %s", exc)
    try:
        import aenderungsprotokoll
        aenderungsprotokoll.aufraeumen(fristen.tage("AENDERUNGEN_RETENTION_DAYS"))
    except Exception as exc:                                  # noqa: BLE001
        log.warning("scheduler: Änderungsprotokoll nicht aufgeräumt: %s", exc)


def _katalog_vor_der_erneuerung() -> None:
    """Der Tageslauf bestellt von selbst: Ob ein Anbieter gerade bereit ist, soll er nicht aus einem Stunden alten Katalog wissen."""
    try:
        import asyncio
        import hub_catalog
        import hub_client
        if hub_client.cert_is_registered():
            asyncio.run(hub_catalog.refresh())
    except Exception as exc:                                  # noqa: BLE001
        log.warning("Anbieterkatalog vor der Erneuerung nicht auffrischbar: %s", exc)


def _run_daily() -> None:
    # Vor dem TLS-Zertifikat: Dessen Erneuerung über Azure DNS braucht die DNS-App mit
    # gültigem Zertifikat (azure_dns_app.taeglich arbeitet höchstens einmal je Tag).
    try:
        import azure_dns_app
        azure_dns_app.taeglich()
    except Exception as exc:                                  # noqa: BLE001
        log.error("Erneuerung des Zertifikats der Azure-DNS-App: %s", exc)
    # Cert checks always run (independent of report settings)
    _check_tls_cert()
    _check_smtp_cert()
    if settings_store.nur_notbetrieb():
        # Nur Notbetrieb: kein S/MIME, keine Berichte im Tenant — Zertifikatspflege und Aufräumen genügen.
        _aufraeumen_taeglich()
        _wurzelspeicher_auffrischen()
        _crl_vorwaermen()
        return
    _katalog_vor_der_erneuerung()
    _check_smime_lifecycle()
    _check_license_expiry()
    import eingang_connector
    eingang_connector.nachsehen(taeglich=True)
    import regel_vorrang
    regel_vorrang.taeglich()

    # Die Prüfung des Signatur-Regelzustands hat einen eigenen Takt
    # (_regelzustand_pruefen), nicht den Tageslauf.

    _aufraeumen_taeglich()
    _wurzelspeicher_auffrischen()
    _crl_vorwaermen()

    # Daily stats report (if configured)
    import notification
    if settings_store.get("DAILY_REPORT_ENABLED") and notification.versand_moeglich():
        import stats
        daily = stats.take_daily_snapshot()
        total = stats.get()
        notification.send_daily_report(daily, total)


def _wurzelspeicher_auffrischen() -> None:
    """Microsofts Wurzelliste im Voraus holen.

    ⚠️ Ohne diesen Lauf wird sie erst geholt, wenn sie GEBRAUCHT wird — also
    während eine eingehende Nachricht darauf wartet, dass über ihr Zertifikat
    entschieden wird. Die Sperrlisten werden ebenso im Voraus geholt.

    Fehlschläge sind folgenlos: Die gespeicherte Fassung gilt weiter, und im
    Bedarfsfall wird selbst geholt.
    """
    if settings_store.get("TRUST_MS_ROOTS") is False:
        return
    try:
        import trust_store
        ergebnis = trust_store.aktualisieren()
        if not ergebnis["ok"]:
            log.warning("scheduler: Wurzelspeicher nicht aufgefrischt — alte Fassung gilt weiter")
    except Exception as exc:
        log.warning("scheduler: Wurzelspeicher-Auffrischung fehlgeschlagen: %s", exc)


def _crl_vorwaermen() -> None:
    """Sperrlisten der bekannten Empfängerzertifikate im Voraus holen.

    Ohne diesen Lauf zahlt die ERSTE Nachricht an eine bislang unbekannte CA den
    Abruf — und läuft sie in die Zeitüberschreitung, geht sie über das Portal,
    obwohl mit dem Zertifikat alles in Ordnung ist. Der Vorlauf verlegt das
    Warten in die Nacht.

    Fehlschläge sind hier folgenlos: Sie führen nur dazu, dass die Prüfung im
    Versandweg selbst abruft.
    """
    if settings_store.get("CRL_CHECK") is False:
        return
    try:
        import crl_check
        import smime_store
        pfade = smime_store.alle_empfaenger_cert_pfade()
        if not pfade:
            return
        ergebnis = crl_check.vorwaermen(pfade)
        if ergebnis["fehlgeschlagen"]:
            log.warning("scheduler: CRL-Vorlauf — %d von %d Sperrlisten nicht erreichbar",
                        ergebnis["fehlgeschlagen"], ergebnis["adressen"])
    except Exception as exc:
        log.warning("scheduler: CRL-Vorlauf fehlgeschlagen: %s", exc)


def _refresh_mailbox_cache() -> None:
    """Proactively re-warm exo_mailboxes' cache in the background so an admin
    clicking "Aktualisieren" almost never hits a cold EXO PowerShell session
    (which dominates load time — ~30s for session setup, largely independent
    of mailbox count — vs. ~30ms once cached)."""
    global _last_mailbox_refresh
    try:
        import exo_mailboxes
        liste = exo_mailboxes.list_mailboxes(force=True)
        log.info("scheduler: mailbox cache pre-warmed (%d mailboxes)", len(liste))
        # Adress-Zwischenspeicher der Einträge nachführen (mailbox_match.adressen_nachfuehren).
        import mailbox_match
        if mailbox_match.adressen_nachfuehren_speichern(liste):
            log.info("scheduler: Adressen der Postfach-Einträge aus Exchange nachgeführt")
        import adress_abgleich
        adress_abgleich.postfaecher_nachfuehren(liste)
    except Exception as exc:
        log.warning("scheduler: mailbox cache pre-warm failed: %s", exc)
    finally:
        _last_mailbox_refresh = time.monotonic()


def _refresh_smtp_acl() -> None:
    """Keep the SMTP source-IP allowlist (Exchange Online ranges) current."""
    global _last_acl_refresh
    try:
        import smtp_acl
        n = smtp_acl.refresh()
        log.info("scheduler: SMTP ACL refreshed (%d Exchange ranges)", n)
    except Exception as exc:
        log.warning("scheduler: SMTP ACL refresh failed: %s", exc)
    finally:
        _last_acl_refresh = time.monotonic()


def _poll_hub_orders() -> None:
    """Offene Hub-Zertifikatsbestellungen abfragen + Anbieter-Katalog auffrischen."""
    global _last_hub_orders_poll
    try:
        import asyncio
        import hub_catalog
        import hub_client
        import hub_orders
        if hub_client.cert_is_registered():
            if hub_catalog.im_hintergrund_faellig():
                asyncio.run(hub_catalog.refresh())
            # Stornos, die beim Abbrechen den Hub nicht erreichten (hub_orders.abbrechen)
            if hub_orders.stornos_offen():
                s = asyncio.run(hub_orders.stornos_nachholen())
                if s:
                    log.info("scheduler: %d Storno(s) beim Hub nachgeholt", s)
            if hub_orders.list_pending():
                # ⚠️ ERST bestätigen, DANN abfragen. Ohne Bestätigung bleibt eine
                # Bestellung liegen, und das Abfragen fände nichts Neues. Nicht
                # nur aus einer geöffneten Browser-Seite heraus — auch bei einem
                # Sammellauf und beim automatischen Bestellen.
                m = asyncio.run(hub_orders.bestaetigungen_nachholen())
                if m:
                    log.info("scheduler: %d Zertifikatsbestellung(en) bestätigt", m)
                n = hub_orders.poll_all_sync()
                if n:
                    log.info("scheduler: %d Hub-Zertifikatsbestellung(en) abgeschlossen", n)
    except Exception as exc:
        log.warning("scheduler: hub orders poll failed: %s", exc)
    finally:
        _last_hub_orders_poll = time.monotonic()


def _ca_mails_nachholen() -> None:
    """Mails der Zertifizierungsstelle durch die Erfolgsmail ersetzen (ca_mails.py).

    Eigener Lauf, NICHT an die Hub-Registrierung gebunden: Vorgemerkt wird auch bei der
    Ausstellung über ACME, die ohne Hub auskommt."""
    global _last_ca_mails_run
    try:
        import asyncio
        import ca_mails
        asyncio.run(ca_mails.nachholen())
    finally:
        _last_ca_mails_run = time.monotonic()


def _refresh_mailbox_health() -> None:
    """Postfach-Gesundheit periodisch prüfen und in gesundheit_store schreiben.

    Ohne diesen Job lief der Check nur auf Knopfdruck — die Status-Spalte war
    nach dem Setup leer, bis jemand „Aktualisieren" drückte. Jetzt zeigt
    die Übersicht auch beim ersten Blick einen (aktuellen) Stand."""
    global _last_health_run
    try:
        import asyncio
        import health_check
        cfg = settings_store.get("MAILBOX_CONFIG") or {}
        if cfg:                                   # nur wenn es Postfächer gibt
            res = asyncio.run(health_check.run_all_checks())
            log.info("scheduler: Postfach-Gesundheit geprüft (%d Postfach/Postfächer)",
                     len(res) if isinstance(res, dict) else 0)
    except Exception as exc:
        log.warning("scheduler: Postfach-Gesundheitsprüfung fehlgeschlagen: %s", exc)
    finally:
        _last_health_run = time.monotonic()


def _regelzustand_faellig(seit_letztem_lauf: float) -> bool:
    """Stündlich — und früher, wenn ein Einrichtungsweg den gemerkten Zustand
    verworfen hat (waechter_regel.regel_umgeschaltet, etwa bei jedem Speichern
    der Postfachliste): Dann ist die Prüfung blind, bis sie wieder läuft."""
    if seit_letztem_lauf > _REGELZUSTAND_INTERVAL:
        return True
    import waechter_state
    leer = not (waechter_state.lesen().get("rule_checked") or "")
    return leer and seit_letztem_lauf > _REGELZUSTAND_NACH_RESET


def _regelzustand_pruefen() -> None:
    """Unabhängige, NUR LESENDE Prüfung des Signatur-Regelzustands — nur mit
    eingerichtetem Bypass-Wächter (sonst gibt es keinen Bypass zu erkennen, und
    andere Gateways sparen sich den EXO-Login). Fängt einen hängenden Bypass
    auch dann, wenn der Wächter selbst tot ist. Eigener Takt statt Tageslauf:
    Jedes Speichern der Postfachliste löscht ihr Ergebnis — sonst bis zu 24 h
    ohne diese Absicherung."""
    global _last_regelzustand_run
    try:
        if settings_store.get("WATCHDOG_ENABLED") is True:
            import waechter_regel
            waechter_regel.pruefe_und_merke()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Regelzustand-Prüfung fehlgeschlagen: %s", exc)
    finally:
        _last_regelzustand_run = time.monotonic()


def _vorbereitung_pruefen() -> None:
    """Regelprobe für Postfächer mit Haken „Aktiviert“, deren Exchange-Seite
    noch nicht belegt ist (verarbeitung.offen). Erst eine angekommene Probe gibt
    Signatur und S/MIME frei — ohne diesen Takt müsste jemand bis zu ~3 h lang
    immer wieder „Regel prüfen“ drücken.

    Die Proben laufen in einem eigenen Faden: Eine dauert bis zu
    regel_probe.GESAMT_FRIST_S, und dieser Takt darf den Zustell-Retry
    (jede Minute) nicht aufhalten. Bereits laufende Adressen überspringt
    regel_probe.anmelden."""
    global _last_vorbereitung_run
    try:
        import regel_probe
        import verarbeitung
        offen = verarbeitung.offen(settings_store.get("MAILBOX_CONFIG") or {},
                                   gesundheit_store.alle())
        offen = offen[:regel_probe.SAMMEL_MAX]
        if offen:
            neu, _schon = regel_probe.anmelden(offen)
            if neu:
                import asyncio
                log.info("scheduler: Regelprobe für %d vorbereitete(s) Postfach/Postfächer: %s",
                         len(neu), ", ".join(neu))
                threading.Thread(target=lambda: asyncio.run(regel_probe.sammeln(neu)),
                                 daemon=True, name="vorbereitung-probe").start()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Regelprobe der Vorbereitung fehlgeschlagen: %s", exc)
    finally:
        _last_vorbereitung_run = time.monotonic()


def _retry_held_deliveries() -> None:
    """Auto-Retry für Post, die nach Verarbeitung/Entschlüsselung nicht zustellbar
    war und im Fallnetz liegt (Grund „delivery_failed"). Die Kadenz ist an Exchanges
    Queue-Retry angelehnt und steckt pro Mail in `next_retry` (held_mails); dieser
    Job stellt nur die fälligen zu.

    Erfolg → aus der Warteschlange entfernt. Fehlschlag → nächster Versuch geplant;
    nach 2 Tagen (Exchange-Ablauffrist) wird aufgegeben, die Mail aber NICHT gelöscht,
    sondern bleibt zur manuellen Zustellung sichtbar liegen."""
    global _last_retry_run
    try:
        import gesendete_kopie
        import held_mails
        for mail_id in held_mails.due_for_retry():
            roh = held_mails.get_raw(mail_id)
            if roh is None:
                continue
            from_addr = roh[0]
            try:
                kopien = held_mails.zustellen(mail_id)
                held_mails.zustellung_protokollieren(mail_id)
                held_mails.delete(mail_id)
                gesendete_kopie.aufraeumen(kopien, from_addr)
                log.info("scheduler: Zustellfehler-Mail %s erfolgreich nachgestellt", mail_id)
            except Exception as exc:                            # noqa: BLE001
                held_mails.nach_teilzustellung_kuerzen(mail_id, exc)
                zustand = held_mails.mark_retry_failed(mail_id)
                if zustand.get("retry_exhausted"):
                    log.warning("scheduler: Zustellfehler-Mail %s nach 2 Tagen aufgegeben — "
                                "bleibt zur manuellen Zustellung in der Warteschlange: %s",
                                mail_id, exc)
                else:
                    log.info("scheduler: Nachstellen von %s fehlgeschlagen (Versuch %d), "
                             "erneuter Versuch geplant: %s",
                             mail_id, zustand.get("attempts", 0), exc)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Zustell-Retry fehlgeschlagen: %s", exc)
    finally:
        _last_retry_run = time.monotonic()


def _portal_zustellung() -> None:
    """Portal: nicht zugestellte Benachrichtigungen und Antworten wiederholen, Ablage der Antworten nachlesen."""
    try:
        import portal_store
        import portal_zustellung
        if portal_store._DB_PATH.exists():
            portal_zustellung.lauf()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Portal-Zustellung fehlgeschlagen: %s", exc)


def _teams_katalog() -> None:
    """Fassung der Teams-Apps im Katalog lesen und merken — die Aufgabe im
    Sammelpunkt liest nur das Gemerkte (teams_katalog.pruefung)."""
    global _last_teams_katalog_run
    try:
        import asyncio
        import teams_katalog
        asyncio.run(teams_katalog.auffrischen())
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Teams-Katalog nicht gelesen: %s", exc)
    finally:
        _last_teams_katalog_run = time.monotonic()


def _zert_bedingungen() -> None:
    """Gilt am Hub eine neue Fassung der Bedingungen für den Zertifikatsbezug oder der übrigen Rechtstexte? Aufgaben und
    Banner lesen nur das Gemerkte (zert_bedingungen.offen, rechtstexte.vom_hub)."""
    global _last_zert_bedingungen_run
    try:
        import asyncio
        import zert_bedingungen
        asyncio.run(zert_bedingungen.auffrischen())
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Zertifikatsbedingungen nicht abgefragt: %s", exc)
    try:
        import asyncio
        import rechtstexte
        asyncio.run(rechtstexte.auffrischen())
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Rechtstexte nicht abgefragt: %s", exc)
    try:
        import asyncio
        import hub_client
        asyncio.run(hub_client.belege_nachreichen())
    finally:
        _last_zert_bedingungen_run = time.monotonic()


def _gruppen() -> None:
    """Gruppen, die nur interne Absender annehmen (exo_gruppen). Nur im Modus smtp; nach dem Umstellen auf smtp
    beim nächsten Takt."""
    global _last_gruppen_run
    import exo_gruppen
    if not exo_gruppen.noetig():
        return
    try:
        exo_gruppen.auffrischen()
    finally:
        _last_gruppen_run = time.monotonic()


def _app_bereich() -> None:
    """Zugriffsbeschränkung der App nachziehen, wenn sich die Postfächer geändert haben (app_bereich)."""
    global _last_app_bereich_run
    import app_bereich
    try:
        if app_bereich.faellig():
            import setup_wizard
            setup_wizard.app_scope_nachziehen()
    finally:
        _last_app_bereich_run = time.monotonic()


def _benachrichtigungsgruppe() -> None:
    """Heutige Adresse der Benachrichtigungsgruppe lesen (adress_abgleich): Sie kann in Exchange umbenannt werden."""
    global _last_benachr_gruppe_run
    import adress_abgleich
    try:
        adress_abgleich.gruppe_nachfuehren()
    finally:
        _last_benachr_gruppe_run = time.monotonic()


def _rechte() -> None:
    """Welche Anwendungsrechte hat die Gateway-App? Liest nur das eigene Token; die Aufgabe `rechte-fehlen` liest das
    Gemerkte (berechtigungen.fehlende)."""
    global _last_rechte_run
    try:
        import berechtigungen
        berechtigungen.status()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Anwendungsrechte nicht geprüft: %s", exc)
    finally:
        _last_rechte_run = time.monotonic()


def _addin_katalog() -> None:
    """Fassung der Outlook-Add-ins im Katalog („Integrierte Apps“) lesen und merken — die Aufgaben
    `addin-fassung`, `addin-knopf-fassung` und `addin-senden-fassung` lesen nur das Gemerkte. Der
    Postfachlauf liest den Katalog ebenfalls; dieser Takt gilt für Installationen ohne Postfächer."""
    global _last_addin_katalog_run
    try:
        import health_check
        if health_check._addin_soll():
            erg = health_check.katalog_lesen_sync()
            if not erg["ok"]:
                log.warning("scheduler: Add-in-Katalog nicht gelesen: %s", str(erg["fehler"])[:200])
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Add-in-Katalog nicht gelesen: %s", exc)
    finally:
        _last_addin_katalog_run = time.monotonic()


def _addin_hinweis() -> None:
    """Hochzuladende Outlook-Add-ins einmal per Mail melden, nach sieben Tagen erinnern (addin_hinweis.py)."""
    global _last_addin_hinweis_run
    try:
        import addin_hinweis
        addin_hinweis.pruefen()
    finally:
        _last_addin_hinweis_run = time.monotonic()


def _refresh_onprem_mailusers() -> None:
    """Onprem-MailUser-Liste periodisch abgleichen — NUR bei aktivem
    Per-Empfänger-Routing. Läuft im Hauptprozess (settings_store.update ok).
    Scheitert der Abruf, bleibt die bestehende maßgebliche Liste unangetastet."""
    global _last_mailuser_run
    try:
        if settings_store.get("PER_RECIPIENT_ROUTING") is True:
            import exo_mailusers
            r = exo_mailusers.refresh_and_store(
                datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            if r.get("ok"):
                log.info("scheduler: Onprem-MailUser abgeglichen (%s Adressen)", r.get("count"))
            else:
                log.warning("scheduler: Onprem-MailUser-Abgleich fehlgeschlagen — "
                            "bestehende Liste bleibt maßgeblich")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: Onprem-MailUser-Abgleich fehlgeschlagen: %s", exc)
    finally:
        _last_mailuser_run = time.monotonic()


def _refresh_domaenen() -> None:
    """Akzeptierte Domänen täglich auffrischen. Geräteprüfung, Routing und „intern“ lesen nur den Zwischenspeicher;
    ohne Auffrischung bliebe eine neue Domäne fremd. Scheitert der Abruf, gilt der letzte gute Stand."""
    global _last_domaenen_run
    try:
        import setup_wizard
        r = setup_wizard.list_accepted_domains(refresh=True)
        if not r.get("ok"):
            log.info("scheduler: akzeptierte Domänen nicht abrufbar: %s", r.get("error"))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("scheduler: akzeptierte Domänen nicht abrufbar: %s", exc)
    finally:
        _last_domaenen_run = time.monotonic()


def _notfall_ausgerufen() -> bool:
    import notbetrieb
    return notbetrieb.ausgerufen()


def _dkim_wechsel() -> None:
    """Bereitliegende DKIM-Schlüssel umstellen, sobald ihr Eintrag im DNS steht
    (dkim_signatur.wechsel_takt) — der Betreiber muss nicht wiederkommen."""
    global _last_dkim_run
    try:
        import dkim_signatur
        for domain in dkim_signatur.wechsel_takt():
            log.info("scheduler: DKIM für %s auf den neuen Schlüssel umgestellt", domain)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: DKIM-Wechsel fehlgeschlagen: %s", exc)
    finally:
        _last_dkim_run = time.monotonic()


def _direktversand_probe() -> None:
    """Tägliche Probe des Direktversands (direktversand_probe.py).

    ⚠️ `pruefen()` läuft in JEDEM Takt, nicht nur einmal am Tag: Sonst würde die
    Ankunft einer Probe erst am nächsten Tag erkannt, und der Stand hinge fast
    24 Stunden auf „gesendet“. Gesendet wird höchstens einmal je TAKT_H."""
    global _last_probe_run
    try:
        import direktversand
        import direktversand_probe
        if direktversand.aktiv() and direktversand_probe.postfach():
            direktversand_probe.pruefen()
            # Im ausgerufenen Notfall nicht: Exchange ist dann weg, die Probe
            # käme nicht an und meldete einen Fehler, den es nicht gibt.
            if direktversand_probe.faellig() and not _notfall_ausgerufen():
                direktversand_probe.senden()
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: Direktversand-Probe fehlgeschlagen: %s", exc)
    finally:
        _last_probe_run = time.monotonic()


def _sync_ooo() -> None:
    """Zentrale Abwesenheitsnotiz normalisieren (nur wenn eingeschaltet).

    Best-effort und idempotent: abwesenheit.poll_alle() PATCHt ein Postfach nur,
    wenn dessen aktueller OOF-Text vom zuletzt gesetzten abweicht — so wird
    Exchanges „einmal je Absender"-Dedup nicht bei jedem Lauf zurückgesetzt.
    """
    global _last_ooo_run
    try:
        import abwesenheit
        if abwesenheit.zentral_aktiv():
            asyncio.run(abwesenheit.poll_alle())
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: OOO-Normalisierung fehlgeschlagen: %s", exc)
    finally:
        _last_ooo_run = time.monotonic()


def _sync_notbetrieb() -> None:
    """Notbetrieb-Schatten nachführen (nur wenn eingeschaltet)."""
    global _last_notbetrieb_run
    try:
        # Unabhängig vom Schalter: Dateien einer früheren Fassung oder eines ausgeschalteten Notbetriebs bleiben
        # sonst unbemerkt im Klartext liegen. Entsperrt: Reste verschlüsseln; immer: zählen (Abnahme, Aufgabe).
        import notbetrieb_schluessel as _nbs
        _nbs.klartext_takt()
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: Klartext-Prüfung der Notbetrieb-Kopie fehlgeschlagen: %s", exc)
    try:
        import notbetrieb
        if notbetrieb.funktion_aktiv():
            import notbetrieb_schluessel
            z = notbetrieb_schluessel.zustand()
            if z not in ("entsperrt", "ungesichert"):
                # Fail-closed: ohne Datenschlüssel wird nichts geschrieben, auch nicht im Klartext; eine unlesbare
                # Kopie wird nicht angefasst. Die Aufgaben nennen Grund und Ausweg (notbetrieb_schluessel.GEFAHR).
                (log.warning if z in notbetrieb_schluessel.GEFAHR else log.info)(
                    "scheduler: Notbetrieb-Abgleich ruht — Kopie %s", z.replace("_", " "))
                return
            # Rechte zuerst: Sie bestimmen, welche geteilten Postfächer mit in
            # den Schatten kommen. Täglich reicht — im Störfall gilt ohnehin der
            # zuletzt gesehene Stand.
            import notbetrieb_rechte
            ts = notbetrieb_rechte.stand().get("ts") or ""
            alt = (datetime.now(timezone.utc) - datetime.fromisoformat(ts)).total_seconds() if ts else None
            if alt is None or alt > _NOTBETRIEB_RECHTE_INTERVAL:
                notbetrieb_rechte.abgleichen()
            # Im selben Takt: Profile für die Signatur (falls Graph ausfällt).
            ps = notbetrieb.status().get("profile_stand") or ""
            alt = (datetime.now(timezone.utc) - datetime.fromisoformat(ps.replace("Z", "+00:00"))
                   ).total_seconds() if ps else None
            if alt is None or alt > _NOTBETRIEB_RECHTE_INTERVAL or notbetrieb.ad_abdeckung() is None:
                notbetrieb.profile_sichern()
            notbetrieb.abgleich_alle()
            # Altbestand ohne Kopfdaten im Hintergrund nachtragen, nicht beim
            # ersten Abruf im Webmail (kalt um ein Vielfaches teurer).
            import notbetrieb_lesen
            notbetrieb_lesen.kopf_auffuellen_offen()
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: Notbetrieb-Abgleich fehlgeschlagen: %s", exc)
    finally:
        _last_notbetrieb_run = time.monotonic()


def _owa_signatur() -> None:
    """OWA-Signatur der Hybrid-Nutzer abgleichen (owa_signatur.py). Ohne
    Anbindung oder bei ausgeschaltetem Schalter ohne gepflegte Postfächer kehrt
    der Abgleich sofort zurück — kein Aufruf an die lokale Exchange."""
    global _last_owa_run
    try:
        import owa_signatur
        asyncio.run(owa_signatur.abgleich())
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: OWA-Signatur-Abgleich fehlgeschlagen: %s", exc)
    finally:
        _last_owa_run = time.monotonic()


def _ews_bereich() -> None:
    """Gruppe des EWS-Dienstkontos (ews_bereich.planmaessig): mit Schalter an
    abgleichen, sonst nur messen. Ohne Einrichtung kein Aufruf ans AD."""
    global _last_ews_bereich_run
    try:
        import ews_bereich
        ews_bereich.planmaessig()
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: Abgleich der EWS-Gruppe fehlgeschlagen: %s", exc)
    finally:
        _last_ews_bereich_run = time.monotonic()


def _dynamische_gruppen() -> None:
    """Entra-Schnappschuss für dynamische Gruppen neu einlesen — nur, wenn es
    welche gibt (sonst kein Graph-Aufruf). Scheitert der Abruf, bleibt der alte
    Stand; die Aufgabe meldet sich nach 24 h (abnahme._dynamische_gruppen_stand)."""
    global _last_dyn_gruppen_run
    try:
        import dynamische_gruppen
        if dynamische_gruppen.hat_dynamische():
            r = dynamische_gruppen.einlesen_sync("Zeitplan")
            if not r.get("ok"):
                log.warning("scheduler: dynamische Gruppen — %s", r.get("error"))
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: Einlesen für dynamische Gruppen fehlgeschlagen: %s", exc)
    finally:
        _last_dyn_gruppen_run = time.monotonic()


def _dmarc_berichte() -> None:
    """DMARC-Sammelberichte abrufen, wenn ein Ziel eingetragen und der Takt
    (dmarc_berichte.TAKT_H) um ist. Nur lesend, nicht im Mailpfad."""
    global _last_dmarc_run
    try:
        import dmarc_berichte
        if dmarc_berichte.faellig():
            dmarc_berichte.abrufen()
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: DMARC-Berichte fehlgeschlagen: %s", exc)
    finally:
        _last_dmarc_run = time.monotonic()


def _ketten_nachtragen() -> None:
    """Bestand: fehlende Zwischenzertifikate über AIA nachladen (smime_store,
    Abschnitt Kette). Läuft beim Start und danach alle _KETTEN_INTERVAL, damit
    ein Zertifikat ohne Kette nicht bis zum nächsten Tageslauf ohne sie
    signiert. Slots mit Kette überspringt ketten_nachtragen(), einen
    gescheiterten Versuch wiederholt es höchstens alle 7 Tage."""
    global _last_ketten_run
    try:
        import smime_store
        n = smime_store.ketten_nachtragen()
        if n:
            log.info("scheduler: Kette für %d S/MIME-Zertifikat(e) nachgeladen", n)
    except Exception as exc:                                  # noqa: BLE001
        log.warning("scheduler: Ketten nicht nachgetragen: %s", exc)
    finally:
        _last_ketten_run = time.monotonic()


def _plattenplatz() -> None:
    """Belegung des Datenvolumens prüfen; ≥ KRIT_PCT → Mail (höchstens einmal
    pro Tag), unter ENTWARNUNG_PCT → Entwarnung."""
    global _last_plattenplatz_run
    try:
        import plattenplatz
        m = plattenplatz.messen()
        if m:
            plattenplatz.verlauf_aufnehmen(m)
            plattenplatz.ordner_taeglich()
        plattenplatz.pruefen(m)
        import einstellungsgroesse
        einstellungsgroesse.pruefen()
    except Exception as exc:                                        # noqa: BLE001
        log.warning("scheduler: Plattenplatz-Prüfung fehlgeschlagen: %s", exc)
    finally:
        _last_plattenplatz_run = time.monotonic()


def _log_stufe() -> None:
    """DEBUG nach 24 Stunden zurück auf INFO. Jede Minute, ohne Netz: Der Rücksprung soll zur angezeigten Zeit kommen."""
    import log_stufe
    log_stufe.takt()


def _update_pruefung() -> None:
    """Einmal täglich nach einer neuen Fassung sehen, wenn UPDATE_PRUEFUNG an ist. Eigener Takt statt Tageslauf:
    update_stand fragt frühestens nach 24 Stunden wieder, ein Lauf zur festen Uhrzeit käme knapp davor und fiele
    jeden zweiten Tag aus. Im eigenen Faden, damit eine hängende Verbindung keinen anderen Lauf aufhält."""
    global _last_update_run
    _last_update_run = time.monotonic()

    def lauf() -> None:
        try:
            import update_stand
            update_stand.taeglich_pruefen()
        except Exception as exc:                                    # noqa: BLE001
            log.warning("scheduler: Update-Prüfung fehlgeschlagen: %s", exc)
    threading.Thread(target=lauf, daemon=True, name="update-pruefung").start()


def _komponenten() -> None:
    """Soll-Stand der Komponenten (neueste Fassung derselben Linie) höchstens einmal am Tag abfragen. Eigener Faden:
    gut 50 Abrufe bei fremden Diensten, eine hängende Verbindung hält keinen anderen Lauf auf."""
    global _last_komponenten_run
    _last_komponenten_run = time.monotonic()

    def lauf() -> None:
        try:
            import komponenten
            komponenten.takt()
        except Exception as exc:                                    # noqa: BLE001
            log.warning("scheduler: Soll-Stand der Komponenten nicht abgefragt: %s", exc)
    threading.Thread(target=lauf, daemon=True, name="komponenten").start()


# Herzschlag des Scheduler-Fadens. ALLE Hintergrundaufgaben laufen in diesem
# EINEN Faden — Nachstellen zurückgehaltener Post, Statusprüfung, Regelprüfung,
# Zertifikatsprüfungen. Hängt er (etwa an einem PowerShell-Aufruf ohne
# Zeitgrenze), fallen alle zugleich aus — der Herzschlag macht das sichtbar.
# Gesetzt zu Beginn jedes Durchlaufs; deps._scheduler_steht macht daraus das Band.
_takt_zuletzt: float | None = None
STILLSTAND_MIN = 60     # ein Durchlauf mit Statusprüfung vieler Postfächer dauert Minuten


def stillstand_min(jetzt: float | None = None) -> int | None:
    """Minuten seit dem letzten Durchlauf, wenn das länger als STILLSTAND_MIN
    her ist — sonst None (auch, wenn der Scheduler nie gestartet wurde)."""
    if _takt_zuletzt is None:
        return None
    alter = ((jetzt if jetzt is not None else time.monotonic()) - _takt_zuletzt) / 60
    return int(alter) if alter > STILLSTAND_MIN else None


# Abgebrochene Hintergrundläufe: Ein Lauf, der mit einer Ausnahme endet (auch der Schutz gegen
# Schreibwege an `settings_store.aendern()` vorbei), bleibt sonst eine Zeile im Protokoll.
# `_job` ist die EINE Stelle, an der jeder Lauf des Fadens aufgerufen wird: Ausnahme → ERROR-Zeile,
# Eintrag hier, Band in der Oberfläche; der nächste erfolgreiche Lauf desselben Namens löscht ihn.
# Die übrigen Läufe des Durchgangs werden dadurch nicht mehr übersprungen.
ABGEBROCHEN_ANZEIGE_H = 24
# Anzeigenamen der Läufe (Band): ein Lauf ohne Eintrag erscheint unter seinem Namen — der Test
# `test_jeder_lauf_hat_einen_anzeigenamen` verlangt für jeden Lauf der Schleife einen Eintrag.
LAUF_NAMEN = {
    "addin_hinweis": "Outlook-Add-ins zum Hochladen melden",
    "run_daily": "Tagesbericht und Tagesprüfungen",
    "update_pruefung": "nach Updates sehen",
    "komponenten": "Soll-Stand der Komponenten abfragen",
    "sicherung": "Automatische Sicherung",
    "log_stufe": "Log-Stufe DEBUG nach 24 Stunden beenden",
    "auto_update": "automatisch aktualisieren",
    "refresh_mailbox_cache": "Postfachliste aktualisieren",
    "refresh_smtp_acl": "Zugriffsliste der Microsoft-Adressen",
    "poll_hub_orders": "Bestellungen beim Hub abfragen",
    "hub_nachfassen": "Frische Zertifikatsbestellungen weiterbringen",
    "ca_mails_nachholen": "Mails der Zertifizierungsstelle ersetzen",
    "refresh_mailbox_health": "Statusprüfung der Postfächer",
    "retry_held_deliveries": "Zurückgehaltene Post nachstellen",
    "vorbereitung_pruefen": "Vorbereitung neuer Postfächer",
    "regelzustand_pruefen": "Prüfung der Transportregel",
    "refresh_onprem_mailusers": "Lokale Postfächer abgleichen",
    "refresh_domaenen": "Domänen des Tenants auffrischen",
    "portal_zustellung": "E-Mail-Portal: Benachrichtigungen und Antworten",
    "teams_katalog": "Teams-Katalog",
    "zert_bedingungen": "Fassungen der Vertragstexte",
    "rechte": "Prüfung der Anwendungsrechte",
    "benachrichtigungsgruppe": "Adresse der Benachrichtigungsgruppe",
    "app_bereich": "Abgleich der Zugriffsbeschränkung",
    "gruppen": "Abruf der nur-internen Gruppen",
    "addin_katalog": "Add-in-Katalog",
    "sync_ooo": "Abwesenheitsabgleich",
    "sync_notbetrieb": "Notbetrieb abgleichen",
    "direktversand_probe": "Probe des Direktversands",
    "dkim_wechsel": "DKIM-Schlüsselwechsel",
    "owa_signatur": "Signatur für Outlook im Web",
    "ews_bereich": "Zugriff auf lokale Exchange-Postfächer",
    "dynamische_gruppen": "Dynamische Gruppen",
    "dmarc_berichte": "DMARC-Berichte",
    "plattenplatz": "Prüfung des freien Speicherplatzes",
    "ketten_nachtragen": "Signaturketten nachtragen",
}
_abgebrochen: dict[str, tuple[float, str]] = {}


# Betriebsrolle „Nur Notbetrieb“ (settings_store.nur_notbetrieb): Welche Takte laufen, welche ruhen.
# JEDER Takt der Schleife steht in genau einer der beiden Mengen (tests/test_nur_notbetrieb.py liest die Namen aus
# dem Quelltext): Wer einen Takt ergänzt, muss entscheiden, ob er den Tenant anfasst.
# Erlaubt: der Abgleich des Ausfallschutzes selbst, Zertifikatspflege (TLS des Gateways, Hub-Bestellungen,
# Quell-IP-Liste), Zustellung an die Kopie, Direktversand samt Probe, Plattenplatz. Alles andere liest oder
# schreibt Objekte im Tenant (Postfächer, Gruppen, Regeln, Katalog, Abwesenheit, Berichte) und ruht.
NUR_NOTBETRIEB_ERLAUBT = frozenset({
    "_run_daily", "_refresh_smtp_acl", "_poll_hub_orders", "_hub_nachfassen", "_retry_held_deliveries", "_sync_notbetrieb",
    "_direktversand_probe", "_dkim_wechsel", "_plattenplatz", "_zert_bedingungen",
    "_portal_zustellung", "_update_pruefung", "_log_stufe", "_sicherung", "_komponenten",
    "_auto_update",
})
NUR_NOTBETRIEB_RUHT = frozenset({
    "_refresh_mailbox_cache", "_refresh_mailbox_health", "_vorbereitung_pruefen", "_regelzustand_pruefen",
    "_refresh_onprem_mailusers", "_refresh_domaenen", "_teams_katalog", "_addin_katalog", "_addin_hinweis", "_app_bereich", "_benachrichtigungsgruppe", "_rechte", "_gruppen", "_sync_ooo", "_owa_signatur", "_ews_bereich",
    "_dynamische_gruppen", "_dmarc_berichte", "_ketten_nachtragen", "_ca_mails_nachholen",
})


_auto_update_faden: threading.Thread | None = None


def _auto_update() -> None:
    """Automatisch aktualisieren im Nachtfenster (auto_update.py). Im eigenen Faden: Die Suche nach einer neuen Fassung
    geht nach außen. Nie zwei Läufe zugleich."""
    global _auto_update_faden
    if _auto_update_faden and _auto_update_faden.is_alive():
        return

    def lauf() -> None:
        try:
            import auto_update
            auto_update.takt()
        except Exception as exc:                                    # noqa: BLE001
            log.warning("scheduler: automatisches Update: %s", exc)
    _auto_update_faden = threading.Thread(target=lauf, daemon=True, name="auto-update")
    _auto_update_faden.start()


def _sicherung() -> None:
    import gateway_sicherung
    gateway_sicherung.takt()


def _job(name: str, fn) -> None:
    if name not in NUR_NOTBETRIEB_ERLAUBT and settings_store.nur_notbetrieb():
        return                          # Betriebsrolle „Nur Notbetrieb“: dieser Takt fasst den Tenant an
    try:
        fn()
    except Exception as exc:                                    # noqa: BLE001
        text = f"{type(exc).__name__}: {exc}"[:300]
        log.error("scheduler: Hintergrundlauf %s abgebrochen — %s", name.lstrip("_"), text, exc_info=True)
        _abgebrochen[name.lstrip("_")] = (time.time(), text)
    else:
        _abgebrochen.pop(name.lstrip("_"), None)


def abgebrochen(jetzt: float | None = None) -> list[dict]:
    """Läufe, die zuletzt mit einer Ausnahme endeten (jüngste Meldung höchstens ABGEBROCHEN_ANZEIGE_H Stunden
    alt, danach ohne neuen Erfolg nicht mehr angezeigt) — fürs Band: `[{name, seit, grund}]`."""
    jetzt = jetzt if jetzt is not None else time.time()
    aus = [{"name": LAUF_NAMEN.get(n, n), "seit": t, "grund": g} for n, (t, g) in sorted(_abgebrochen.items())
           if jetzt - t < ABGEBROCHEN_ANZEIGE_H * 3600]
    # Läufe, die die Ausnahme selbst abfangen, melden den gesperrten Schreibversuch trotzdem
    vorhanden = {a["name"] for a in aus}
    for aufrufer, t, schluessel in settings_store.verstoesse("scheduler"):
        name = LAUF_NAMEN.get(aufrufer.split(" ")[-1].lstrip("_"), aufrufer.split(" ")[-1])
        if name not in vorhanden and jetzt - t < ABGEBROCHEN_ANZEIGE_H * 3600:
            aus.append({"name": name, "seit": t, "grund": f"Schreibversuch an {schluessel} an aendern() vorbei"})
    return aus


def _loop() -> None:
    global _takt_zuletzt
    while True:
        _takt_zuletzt = time.monotonic()
        try:
            # Einmaliger Nachlauf über den Empfängerbestand nach einer
            # Regelverschärfung (smime_harvest.NACHLAUF_KENNUNG).
            try:
                import smime_harvest
                smime_harvest.bestand_nachpruefen_einmal()
            except Exception as exc:
                log.warning("scheduler: Nachprüfung des Empfängerbestands fehlgeschlagen: %s", exc)
            last_daily = settings_store.get("_DAILY_LAST_RUN") or ""
            if _should_run_daily(last_daily):
                # Persist BEFORE running so a mid-report container restart
                # doesn't re-trigger the report on the next start.
                settings_store.force_update({"_DAILY_LAST_RUN": _ortszeit_jetzt().strftime("%Y-%m-%d")})
                _job('_run_daily', _run_daily)
            if time.monotonic() - _last_mailbox_refresh > _MAILBOX_REFRESH_INTERVAL:
                _job('_refresh_mailbox_cache', _refresh_mailbox_cache)
            if time.monotonic() - _last_acl_refresh > _ACL_REFRESH_INTERVAL:
                _job('_refresh_smtp_acl', _refresh_smtp_acl)
            if time.monotonic() - _last_hub_orders_poll > _HUB_ORDERS_INTERVAL:
                _job('_poll_hub_orders', _poll_hub_orders)
            if time.monotonic() - _last_ca_mails_run > _CA_MAILS_INTERVAL:
                _job('_ca_mails_nachholen', _ca_mails_nachholen)
            if time.monotonic() - _last_health_run > _HEALTH_INTERVAL:
                _job('_refresh_mailbox_health', _refresh_mailbox_health)
            if time.monotonic() - _last_retry_run > _RETRY_INTERVAL:
                _job('_portal_zustellung', _portal_zustellung)
                _job('_retry_held_deliveries', _retry_held_deliveries)
            if time.monotonic() - _last_vorbereitung_run > _VORBEREITUNG_INTERVAL:
                _job('_vorbereitung_pruefen', _vorbereitung_pruefen)
            if _regelzustand_faellig(time.monotonic() - _last_regelzustand_run):
                _job('_regelzustand_pruefen', _regelzustand_pruefen)
            if time.monotonic() - _last_mailuser_run > _MAILUSER_INTERVAL:
                _job('_refresh_onprem_mailusers', _refresh_onprem_mailusers)
            if time.monotonic() - _last_domaenen_run > _DOMAENEN_INTERVAL:
                _job('_refresh_domaenen', _refresh_domaenen)
            if time.monotonic() - _last_teams_katalog_run > _TEAMS_KATALOG_INTERVAL:
                _job('_teams_katalog', _teams_katalog)
            if time.monotonic() - _last_zert_bedingungen_run > _ZERT_BEDINGUNGEN_INTERVAL:
                _job('_zert_bedingungen', _zert_bedingungen)
            if time.monotonic() - _last_gruppen_run > _GRUPPEN_INTERVAL:
                _job('_gruppen', _gruppen)
            if time.monotonic() - _last_app_bereich_run > _APP_BEREICH_INTERVAL:
                _job('_app_bereich', _app_bereich)
            if time.monotonic() - _last_benachr_gruppe_run > _RECHTE_INTERVAL:
                _job('_benachrichtigungsgruppe', _benachrichtigungsgruppe)
            if time.monotonic() - _last_rechte_run > _RECHTE_INTERVAL:
                _job('_rechte', _rechte)
            if time.monotonic() - _last_addin_hinweis_run > _ADDIN_HINWEIS_INTERVAL:
                _job('_addin_hinweis', _addin_hinweis)
            if time.monotonic() - _last_addin_katalog_run > _ADDIN_KATALOG_INTERVAL:
                _job('_addin_katalog', _addin_katalog)
            if time.monotonic() - _last_ooo_run > _OOO_INTERVAL:
                _job('_sync_ooo', _sync_ooo)
            if time.monotonic() - _last_notbetrieb_run > _NOTBETRIEB_INTERVAL:
                _job('_sync_notbetrieb', _sync_notbetrieb)
            if time.monotonic() - _last_probe_run > _PROBE_INTERVAL:
                _job('_direktversand_probe', _direktversand_probe)
            if time.monotonic() - _last_dkim_run > _DKIM_INTERVAL:
                _job('_dkim_wechsel', _dkim_wechsel)
            if time.monotonic() - _last_owa_run > _OWA_INTERVAL:
                _job('_owa_signatur', _owa_signatur)
            if time.monotonic() - _last_ews_bereich_run > _EWS_BEREICH_INTERVAL:
                _job('_ews_bereich', _ews_bereich)
            if time.monotonic() - _last_dyn_gruppen_run > _DYN_GRUPPEN_INTERVAL:
                _job('_dynamische_gruppen', _dynamische_gruppen)
            if time.monotonic() - _last_dmarc_run > _DMARC_INTERVAL:
                _job('_dmarc_berichte', _dmarc_berichte)
            if time.monotonic() - _last_plattenplatz_run > _PLATTENPLATZ_INTERVAL:
                _job('_plattenplatz', _plattenplatz)
            if time.monotonic() - _last_update_run > _UPDATE_INTERVAL:
                _job('_update_pruefung', _update_pruefung)
            if time.monotonic() - _last_komponenten_run > _KOMPONENTEN_INTERVAL:
                _job('_komponenten', _komponenten)
            _job('_log_stufe', _log_stufe)
            _job('_sicherung', _sicherung)
            _job('_auto_update', _auto_update)
            if time.monotonic() - _last_ketten_run > _KETTEN_INTERVAL:
                _job('_ketten_nachtragen', _ketten_nachtragen)
        except Exception as exc:
            log.error("scheduler loop error: %s", exc)
        time.sleep(60)


def _hub_nachfassen() -> None:
    import hub_orders
    jetzt = time.monotonic()
    if hub_orders.nachfassen_dran(jetzt):       # sonst entstünde alle zwei Sekunden eine Ereignisschleife für nichts
        asyncio.run(hub_orders.nachfassen(jetzt))


def _nachfass_schleife() -> None:
    """Eigener Faden, weil `_loop` nur einmal je Minute dreht und auf ihre übrigen Läufe wartet."""
    import hub_orders
    while True:
        _job('_hub_nachfassen', _hub_nachfassen)
        time.sleep(hub_orders.RUNDE_S)


def start() -> None:
    t = threading.Thread(target=_loop, daemon=True, name="scheduler")
    t.start()
    threading.Thread(target=_nachfass_schleife, daemon=True, name="scheduler-nachfassen").start()
    log.info("Scheduler started")


def send_startup_notification(version: str) -> None:
    if settings_store.get("NOTIFY_STARTUP") is False:
        return
    try:
        import notification
        if not notification.versand_moeglich():
            return
        notification.send_startup_notification(version)
    except Exception as exc:
        log.warning("startup notification failed: %s", exc)
