"""In-memory stats with full persistence across container restarts.

stats.json layout:
  snapshot        — totals at last daily report (used to compute daily delta)
  total           — running totals at last save (restored into _stats on startup)
  snapshot_at / total_saved_at — ISO timestamps for debugging

stats_daily.json layout:
  {"YYYY-MM-DD": {"processed": N, "smime_signed": N, ...}, ...}
  Accumulated by increment_daily(); used for monthly/yearly aggregation.
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
import config
import probelauf

log = logging.getLogger(__name__)
_STATS_FILE = Path(config.DATA_DIR) / "stats.json"
_DAILY_FILE = Path(config.DATA_DIR) / "stats_daily.json"
_lock = RLock()
_daily_lock = RLock()

KEYS = (
    "processed", "fallback", "errors", "held",
    "smime_signed", "smime_encrypted", "smime_decrypted", "certs_harvested",
    # Eingehend signierte Post (von aussen).
    "smime_signiert_empfangen",
    "graph_api_calls", "kv_sign_calls",
    # Schlüssel-Prüfung des Gesundheits-Checks (halbstündliche Test-Signatur im
    # Key Vault) — GETRENNT von kv_sign_calls, sonst zählt die Probe als
    # Signatur-Aktivität und der Bericht liest sich nach Verkehr, den es nicht gab.
    "kv_key_pruefung",
    # Belege eines Fremdsystems, deren Aufbau die Korrektur nicht mehr trifft.
    # Zaehlt, damit es im Tagesbericht auffaellt statt nur im Protokoll zu
    # stehen: Ein unbemerkter Vorlagenwechsel liesse die Korrektur sonst
    # wirkungslos mitlaufen.
    "lexware_unbekannt",
    # Bezugsgröße dazu: alle als Lexware erkannten Belege (X-Mailer lxo).
    "lexware_belege",
    # Wächter für Erkennung an Merkmalen fremder Mail-Programme,
    # je mit Bezugsgröße — mail_processor._waechter_nach_einfuegen:
    "antwort_einfuegungen", "antwort_ohne_zitatgrenze",
    "sig_eingefuegt", "doppelsignatur_verdacht", "sig_ohne_kennung_ersetzt",
    # "antworten"         — ausgehende Mails, die in einer Kette stehen
    #                       (References/In-Reply-To vorhanden)
    # "stapel_verhindert" — davon jene, bei denen der volle Signaturblock ein
    #                       zweites Mal AUSGEBLIEBEN ist, weil in dieser Kette
    #                       schon signiert war. Beide Ausgaenge zaehlen:
    #                       Minimalsignatur oder gar keine.
    #
    # ⚠️ Gezaehlt wird die WIRKUNG, nicht der Befund — und zwar an der Stelle,
    # an der gehandelt wird. Stuende der Zaehler bei der Erkennung, wuerde er
    # auch Faelle mitnehmen, in denen vorher schon ein anderer Grund griff
    # (#nosig, Add-in-Signatur im Verfassenbereich); den verhinderten Stapel
    # duerfte er sich dann nicht zuschreiben.
    #
    # ⚠️ ZWEI Zaehler, nicht einer. Hier ist die NULL die Meldung — und eine
    # einzelne Null waere nicht zu deuten: Sie kann "hat nicht gegriffen"
    # heissen (Fehler) oder "es gab nichts zu greifen" (normal). Erst das
    # Verhaeltnis trennt beides.
    #
    # Eine wirkungslose Erkennung bleibt sonst unbemerkt: Tests gegen
    # selbstgebautes MIME schlagen nicht an, und ins Protokoll sieht im
    # Normalbetrieb niemand.
    "antworten",
    "stapel_verhindert",
    # Antworten, bei denen das Gateway die Signatur des Verfassen-Add-ins
    # ersetzt hat, weil dessen geschätzte Wahl (voll/Antwort-Signatur) nicht zur
    # beantworteten Mail passte (ANTWORT_LETZTES_WORT=gateway). Steigt die Zahl,
    # schätzt das Add-in schlecht — sonst fiele es nur im Protokoll auf.
    "addin_korrigiert",
    # Interne Signatur des Verfassen-Add-ins, die das Gateway ersetzt hat, weil
    # doch ein externer Empfänger dabei war. Jede Zählung ist eine verhinderte
    # Weitergabe einer internen Signatur nach außen.
    "intern_korrigiert",
    "portal_rueckantwort_geschuetzt",
    # Post aus einem geteilten Postfach („im Auftrag von“ oder „Senden als“)
    # mit einer Add-in-Signatur im Entwurf — Bezugsgröße für die nächste Zahl.
    "geteilt_entwurf",
    # Davon: Die Add-in-Signatur gehörte nicht zum geteilten Postfach (meist die
    # der schreibenden Person, weil das Add-in den Absenderwechsel nicht
    # mitbekam) und wurde ersetzt.
    "geteilt_korrigiert",
    # Abwesenheitsantworten, die das Gateway selbst geschickt hat, weil die Mail
    # per Ablage (IMAP APPEND / Graph-Inject) statt per Zustellung ins Postfach
    # kam — dort schickt Exchange keine (oof_ablage.py).
    "oof_ablage_antwort",
    # Graph++: Post externer Absender, je nach GRAPH_PLUS_EINGANG per Graph-Anlage
    # oder IMAP APPEND abgelegt — gezählt NACH erfolgreicher Ablage. Zeigt, welcher
    # Weg wirklich trägt (der Graph-Weg ist neu und in Erprobung).
    "eingang_graph",
    "eingang_imap",
    # Eingehende Signatur nicht bestätigt: Hülle trotzdem entfernt, Betreff mit
    # Warnvermerk (SMIME_TAG_UNBESTAETIGT).
    "smime_unbestaetigt",
    # Empfaengerzertifikate, die beim Verschluesseln abgelehnt wurden (abgelaufen,
    # noch nicht gueltig oder unlesbar). Die Nachricht geht dann ueber das Portal
    # bzw. per Unzustellbarkeitsmeldung hinaus — sie faellt also nicht aus, aber
    # der Betreiber muss es merken: Ein abgelaufenes Partnerzertifikat gehoert
    # erneuert, sonst laeuft dauerhaft der Ersatzweg.
    "cert_ungueltig",
    # Stufe 2 (Widerruf). Getrennt gezaehlt, weil die drei Faelle verschiedene
    # Handlungen verlangen: ein widerrufenes Zertifikat gehoert aus dem Bestand,
    # eine unerreichbare Sperrliste ist eine Stoerung (moeglicherweise die eigene
    # Firewall), und ein Zertifikat ohne Sperrlisten-Adresse zeigt, fuer welchen
    # Teil des Bestands die Pruefung gar nicht greift.
    "cert_widerrufen",
    "cert_crl_unerreichbar",
    "cert_ohne_crl",
    # Eingesammelte Zertifikate, die auf eine Freigabe warten, weil ihr
    # Aussteller nicht auf eine bekannte Wurzel zurueckzufuehren ist. Sie sind
    # NICHT im Bestand — an diese Empfaenger geht die Nachricht deshalb ueber
    # das Portal, so als laege gar kein Zertifikat vor.
    "cert_wartet",
    # Herkunftsprüfung am Eingang (Tenant-Gate, handler.py): Post aus dem
    # Exchange-Weg MIT passender Tenant-Kennung bzw. OHNE Kennung angenommen.
    # Die erste ist die Bezugsgröße der zweiten — „3 ohne Kennung" sagt allein
    # nichts, „3 von 1200" schon. Steht die zweite über eine Beobachtungszeit
    # auf 0, lässt sich RELAY_TENANT_STRENG gefahrlos einschalten.
    "tenant_geprueft",
    "tenant_ohne_kopf",
    # Erkennung von Exchange Online am Eingang (exo_erkennung.py): zugelassene
    # Exchange-Verbindungen (Bezugsgröße), davon mit geprüftem Client-Zertifikat,
    # davon NUR am Zertifikat erkannt (Adresse allein hätte abgewiesen — der Fall
    # einer Firewall mit Source-NAT).
    "exo_erkannt",
    "exo_per_zertifikat",
    "exo_nur_zertifikat",
    # Abgewiesene Post mit der Kennung des EIGENEN Tenants — eigene Exchange-Post,
    # die verloren ging (exo_erkennung.merke_abweisung). Tagesbericht + Band.
    "exo_eigene_abgewiesen",
    # #enc verlangt, Verschlüsselung gescheitert (handler) — die Mail ging ins
    # Portal oder als Unzustellbarkeit zurück, nie im Klartext. Tagesbericht.
    "smime_encrypt_fehler",
    "intern_nicht_entfernbar",
    # Empfänger-Bilanz (bilanz.py): bilanz_luecke/bilanz_doppelt müssen immer 0 bleiben —
    # die Null ist die Meldung. rcpt_*: Teilablehnung beim Einliefern (smtp_senden.py).
    "bilanz_luecke", "bilanz_doppelt", "rcpt_abgelehnt", "rcpt_abgewiesen", "bilanz_geprueft",
    # Zurückgehalten statt verloren: Verdacht auf eine Mailschleife; Abbruch nach dem Senden des Inhalts.
    "schleife_vermutet", "zustellstatus_unklar",
    # Unzustellbarkeitsmeldungen über der Grenze je Absender (ndr_bremse.py) — nicht gesendet.
    "ndr_unterdrueckt", "ndr_extern_unterdrueckt",
    # Warteschlange zurückgehaltener Mails (held_mails): über der Warnschwelle / an der harten Grenze.
    "held_ueber_schwelle", "held_voll",
    # Listener ausgelastet (arbeiter_pool): Einlieferung vorübergehend abgelehnt (451); die Null ist die Meldung.
    "arbeiter_voll",
    # Dieselbe Nachricht erneut eingeliefert, schon zugestellt: nicht erneut gesendet (eingang_schutz,
    # graph_reinject). Neue Kennung: dieselbe Nachricht mit anderer Exchange-Kennung, trotzdem zugestellt.
    "duplikat_unterdrueckt", "wiedereinlieferung_neue_kennung",
    # Nach einem Neustart erneut eingeliefert, Ausgang der ersten Zustellung unbekannt: zugestellt, Doppel möglich.
    "wiedereinlieferung_ausgang_unklar",
    # Notbetrieb, Post von außen im ausgerufenen Notfall (notbetrieb_eingang):
    # angenommen ist die Bezugsgröße der übrigen.
    "notfall_angenommen", "notfall_unbekannt", "notfall_greylist", "notfall_gedrosselt",
    "notfall_unecht", "notfall_junk",
    # Notbetrieb im Dauerbetrieb: über Exchange gesendet (Bezugsgröße), Kopien
    # zurückgespielt, Änderungen zurückgeschrieben bzw. verworfen (Exchange
    # jünger oder weg), Fehler je Weg. Tagesbericht „Rückweg nach Exchange“.
    "dauer_gesendet", "dauer_zurueckgespielt", "dauer_zurueck_fehler",
    "dauer_geschrieben", "dauer_verworfen", "dauer_schreib_fehler",
    # Ausgehend UNSIGNIERT, weil das Signaturzertifikat abgelaufen/noch nicht
    # gültig ist (smime_signer.nur_abgelaufen, seit v1.12.145). Tagesbericht + Übersicht.
    "smime_unsigniert_abgelaufen",
    # Zustellfehler in die Warteschlange (reinject._fail_delivery),
    # Graph-Rücklauf (graph_reinject), intern verschlüsselt normal zugestellt
    # (handler). Was nicht in KEYS steht, verwirft _load beim Neustart;
    # test_stats_keys verlangt, dass jeder increment()-Schlüssel hier steht.
    "delivery_queued", "graph_ruecklauf", "graph_ruecklauf_geheilt", "enc_intern_normal",
    # Graph++: Eingang nicht abgelegt, sondern über einen Ersatzweg zugestellt; gemischte Empfänger über Port 587
    # bzw. über Graph, weil 587 nicht ging (reinject).
    "eingang_ersatzweg", "gemischt_587", "gemischt_ersatzweg",
    # Modus smtp: Post an Gruppen, die nur interne Absender annehmen — per Graph bzw. doch über den Smarthost
    "gruppe_graph", "gruppe_smarthost",
    # Obergrenzen am Listener erreicht (smtp_grenzen)
    "smtp_grenze_verbindung", "smtp_grenze_empfaenger",
    # Eigene Absenderadresse, aber von außen angenommen (absender_echt); davon angehalten.
    "absender_eigen_extern", "absender_unbestaetigt",
    # #nogw im Betreff: unberührt durchgereicht (handler, Tagesbericht).
    "nogw_durchgereicht",
    # Debug-Aufzeichnung: aufgezeichnete Mails (nur an Tagen, an denen sie lief).
    "aufzeichnung_mails",
    # Seit v1.12.148 getrennt gezählt (Übersicht „Fehler (Gateway)“ bzw. „ohne
    # Zertifikat abgewiesen“): Entschlüsselung gescheitert, Tenant-Weiterleitung
    # gescheitert, #enc ohne Empfängerzertifikat abgewiesen (zählte vorher in errors).
    "smime_decrypt_fehler", "tenant_fehler", "ohne_zertifikat",
)
_stats: dict = {k: 0 for k in KEYS}
_snapshot: dict = {k: 0 for k in KEYS}
_session_start: str = datetime.now(timezone.utc).isoformat()


def _load() -> None:
    global _snapshot, _stats
    try:
        if _STATS_FILE.exists():
            data = json.loads(_STATS_FILE.read_text())
            _snapshot = {k: int(data.get("snapshot", {}).get(k, 0)) for k in KEYS}
            raw_total = data.get("total") or data.get("snapshot") or {}
            _stats = {k: int(raw_total.get(k, 0)) for k in KEYS}
    except Exception as exc:
        log.warning("stats: could not load: %s", exc)


def _persist_total() -> None:
    """Write current running total to disk (called after every increment)."""
    try:
        _STATS_FILE.parent.mkdir(parents=True, exist_ok=True)
        data: dict = {}
        if _STATS_FILE.exists():
            try:
                data = json.loads(_STATS_FILE.read_text())
            except Exception:
                pass
        data["total"] = dict(_stats)
        data["total_saved_at"] = datetime.now(timezone.utc).isoformat()
        _STATS_FILE.write_text(json.dumps(data, indent=2))
    except Exception as exc:
        log.warning("stats: could not persist total: %s", exc)


def heute():
    """Heutiges Datum in der ANZEIGE-Zeitzone (LOG_TIMEZONE).

    Nicht `datetime.now()` ohne Zone — der Container läuft in UTC, also
    zählte „Heute“ bis 01:00/02:00 Uhr Ortszeit noch den Vortag, während Peak,
    Stundenansicht und App-Pool lokal rechnen. Ältere Tage (vor v1.12.149)
    bleiben, wie sie gezählt wurden (UTC-Tage); der Unterschied betrifft je
    Tag nur die Stunden um Mitternacht."""
    import settings_store
    return datetime.now(settings_store.anzeige_zone()).date()


def _increment_daily(key: str) -> None:
    """Add 1 to today's entry in stats_daily.json."""
    try:
        today = heute().strftime("%Y-%m-%d")
        with _daily_lock:
            _DAILY_FILE.parent.mkdir(parents=True, exist_ok=True)
            data: dict = {}
            if _DAILY_FILE.exists():
                try:
                    data = json.loads(_DAILY_FILE.read_text())
                except Exception:
                    pass
            day = data.setdefault(today, {k: 0 for k in KEYS})
            day[key] = day.get(key, 0) + 1
            _DAILY_FILE.write_text(json.dumps(data, indent=2))
    except Exception as exc:
        log.warning("stats: could not update daily file: %s", exc)


def get() -> dict:
    with _lock:
        d = dict(_stats)
    d["session_start"] = _session_start
    return d


def get_today() -> dict:
    """Die Zahlen des heutigen Kalendertages.

    ⚠️ NICHT `_stats - _snapshot` rechnen. Das ist etwas anderes, als der
    Name auf der Übersicht verspricht: Der
    Schnappschuss wird ausschliesslich von `take_daily_snapshot()` gesetzt, und
    das ruft nur der Tagesbericht — `scheduler.py` fuehrt ihn hinter
    `DAILY_REPORT_ENABLED and NOTIFICATION_MAILBOX`.

    Wer den Tagesbericht also nicht eingeschaltet oder keine Empfaengeradresse
    hinterlegt hat, bekaeme unter „Heute" ALLES SEIT DER INSTALLATION.

    Die Tagesdatei ist die verlaessliche Quelle: `increment()` schreibt sie bei
    JEDEM Ereignis mit, unabhaengig von Berichten und Einstellungen.
    """
    return get_last_n_days(1)


def get_last_n_days(n: int) -> dict:
    """Sum stats for the last n calendar days including today."""
    from datetime import date, timedelta
    result = {k: 0 for k in KEYS}
    try:
        if not _DAILY_FILE.exists():
            return result
        data = json.loads(_DAILY_FILE.read_text())
        today = heute()
        for i in range(n):
            counts = data.get((today - timedelta(days=i)).strftime("%Y-%m-%d"), {})
            for k in KEYS:
                result[k] += int(counts.get(k, 0))
    except Exception as exc:
        log.warning("stats: get_last_n_days error: %s", exc)
    return result


def tage_mit(key: str, n: int) -> int:
    """An wie vielen der letzten n Kalendertage (heute eingeschlossen) ist der Zähler `key` größer als 0?"""
    from datetime import timedelta
    try:
        if not _DAILY_FILE.exists():
            return 0
        data = json.loads(_DAILY_FILE.read_text())
        heute_ = heute()
        return sum(1 for i in range(n)
                   if int(data.get((heute_ - timedelta(days=i)).strftime("%Y-%m-%d"), {}).get(key, 0)) > 0)
    except Exception as exc:
        log.warning("stats: tage_mit error: %s", exc)
        return 0


def get_period(year: int, month: int | None = None) -> dict:
    """Aggregate stats_daily.json for a given year (and optionally month).

    Returns a dict with the same KEYS, summed over all matching days.
    """
    result = {k: 0 for k in KEYS}
    try:
        if not _DAILY_FILE.exists():
            return result
        data = json.loads(_DAILY_FILE.read_text())
        prefix = f"{year:04d}-{month:02d}" if month else f"{year:04d}"
        for day_str, counts in data.items():
            if day_str.startswith(prefix):
                for k in KEYS:
                    result[k] += int(counts.get(k, 0))
    except Exception as exc:
        log.warning("stats: get_period error: %s", exc)
    return result


def increment_um(key: str, n: int) -> None:
    """Mehrfach zählen (Läufe, die mehrere Ereignisse auf einmal melden)."""
    for _ in range(max(0, int(n or 0))):
        increment(key)


@probelauf.ohne_wirkung()
def increment(key: str) -> None:
    with _lock:
        _stats[key] = _stats.get(key, 0) + 1
        _persist_total()
    _increment_daily(key)


def take_daily_snapshot() -> dict:
    """Snapshot current totals (for daily report). Returns daily delta.

    Ganz unter der Sperre: Sonst kann zwischen Schnappschuss und Schreiben
    increment() laufen; `_save_snapshot` schriebe dann `total = snapshot` und
    verlöre diese Zählungen in stats.json — der nächste Bericht rechnete gegen
    einen zu niedrigen Stand."""
    with _lock:
        daily = {k: max(0, _stats[k] - _snapshot.get(k, 0)) for k in KEYS}
        new_snap = dict(_stats)
        try:
            seit = json.loads(_STATS_FILE.read_text()).get("snapshot_at", "")
        except Exception:
            seit = ""
        _save_snapshot(new_snap)
    # Ab wann diese Zahlen gelten — der Bericht beschriftet sie damit
    # („seit dem letzten Bericht“), nicht als Kalendertag.
    daily["_seit"] = seit
    return daily


def _save_snapshot(snapshot: dict) -> None:
    """Nur unter `_lock` aufrufen (take_daily_snapshot). `total` ist der
    aktuelle Stand, nicht der Schnappschuss."""
    global _snapshot
    _snapshot = snapshot
    try:
        _STATS_FILE.parent.mkdir(parents=True, exist_ok=True)
        data: dict = {}
        if _STATS_FILE.exists():
            try:
                data = json.loads(_STATS_FILE.read_text())
            except Exception:
                pass
        data["snapshot"] = snapshot
        data["snapshot_at"] = datetime.now(timezone.utc).isoformat()
        data["total"] = dict(_stats)
        data["total_saved_at"] = datetime.now(timezone.utc).isoformat()
        _STATS_FILE.write_text(json.dumps(data, indent=2))
    except Exception as exc:
        log.warning("stats: could not persist snapshot: %s", exc)



def get_session_start() -> str:
    """ISO timestamp of when this container process started."""
    return _session_start


_load()
