import asyncio
import datetime
import hashlib
import json
import logging
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass

import httpx
import msal

import config
import settings_store

log = logging.getLogger(__name__)

_SCOPES = ["https://graph.microsoft.com/.default"]
_BASE_SELECT_FIELDS = [
    "displayName", "givenName", "surname",
    "jobTitle", "department", "companyName",
    "mail", "userPrincipalName",
    "mobilePhone", "businessPhones", "faxNumber",
    "officeLocation", "streetAddress", "city", "state", "postalCode", "country",
    "businessHomePage",
    "onPremisesExtensionAttributes",
    "employeeId",
]

# Entra-Attribute die für Custom-Template-Vars wählbar sind (für das UI)
CUSTOM_VAR_ENTRA_FIELDS: list[dict] = [
    {"value": "displayName",         "label": "Anzeigename (displayName)"},
    {"value": "givenName",           "label": "Vorname (givenName)"},
    {"value": "surname",             "label": "Nachname (surname)"},
    {"value": "jobTitle",            "label": "Berufsbezeichnung (jobTitle)"},
    {"value": "department",          "label": "Abteilung (department)"},
    {"value": "companyName",         "label": "Unternehmen (companyName)"},
    {"value": "mail",                "label": "E-Mail (mail)"},
    {"value": "userPrincipalName",   "label": "UPN (userPrincipalName)"},
    {"value": "mobilePhone",         "label": "Mobiltelefon (mobilePhone)"},
    {"value": "businessPhones[0]",   "label": "Telefon geschäftlich (businessPhones[0])"},
    {"value": "faxNumber",           "label": "Fax (faxNumber)"},
    {"value": "officeLocation",      "label": "Bürostandort (officeLocation)"},
    {"value": "streetAddress",       "label": "Straße (streetAddress)"},
    {"value": "city",                "label": "Stadt (city)"},
    {"value": "state",               "label": "Bundesland/Kanton (state)"},
    {"value": "postalCode",          "label": "PLZ (postalCode)"},
    {"value": "country",             "label": "Land (country)"},
    {"value": "businessHomePage",    "label": "Webseite (businessHomePage)"},
    {"value": "employeeId",          "label": "Mitarbeiter-ID (employeeId)"},
    *[{"value": f"extensionAttribute{i}", "label": f"Erweiterungsattribut {i} (extensionAttribute{i})"} for i in range(1, 16)],
]

def _build_select_fields() -> str:
    """Build $select string, adding extra fields needed for custom template vars."""
    from settings_store import get as _sg
    extra = set()
    for field in [cv.get("entra_field", "") for cv in (_sg("CUSTOM_TEMPLATE_VARS") or [])]:
        if "[" in field:
            field = field.split("[")[0]
        if field.startswith("extensionAttribute"):
            extra.add("onPremisesExtensionAttributes")
        elif field and field not in _BASE_SELECT_FIELDS:
            extra.add(field)
    return ",".join(_BASE_SELECT_FIELDS + sorted(extra))

_SELECT_FIELDS = ",".join(_BASE_SELECT_FIELDS)

_pool_entries: list[dict] = []   # [{client_id, label, msal}]
_pool_lock = threading.Lock()
_pool_idx: int = 0
_pool_hash: str = ""
_throttled_until: dict[str, float] = {}   # client_id → monotonic timestamp
_last_used_client_id: str = ""            # für mark_throttled nach 429
_call_stats: dict[str, dict] = {}        # client_id → {date, hours[24], peak_hour, peak_count}

# Cache für das rohe Graph-Nutzerprofil (NUR die Graph-Felder). Der OOO-Poll ruft
# get_user je Postfach je Durchlauf (alle 10 min) — ungecacht wäre das je Postfach
# ein Graph-Call bei JEDEM Poll und skaliert nicht auf Tausende Postfächer. Das
# Profil (displayName/jobTitle/… aus Entra) ändert sich selten, darum TTL-Cache.
# ⚠️ NUR die Graph-Daten werden gecacht; die settings-abhängigen Teile (Overrides,
# Gruppen-/Custom-Variablen, Website) merkt get_user bei JEDEM Aufruf frisch —
# Admin-Änderungen greifen also sofort, nichts friert ein.
_USER_DATA_TTL = 3600.0                   # s — Profil ändert sich selten
_user_data_cache: dict[str, tuple[dict, float]] = {}   # email → (data, ablauf_monotonic)


def profile_vorbelegen(email: str, daten: dict) -> None:
    """Ein vorab (gebündelt) gelesenes Entra-Profil in den Zwischenspeicher von get_user legen. Die Laufzeit
    streut um ±20 %, damit die Profile nicht alle im selben Moment ablaufen und der Poll nach einer Stunde
    nicht für alle Postfächer zugleich neu liest."""
    import random
    ttl = _USER_DATA_TTL * (0.8 + 0.4 * random.random())
    _user_data_cache[(email or "").lower()] = (daten, time.monotonic() + ttl)


def profil_im_speicher(email: str) -> bool:
    treffer = _user_data_cache.get((email or "").lower())
    return bool(treffer and treffer[1] > time.monotonic())


def _jetzt_lokal() -> "datetime.datetime":
    """Jetzt in der Anzeige-Zeitzone (LOG_TIMEZONE). Der Container läuft in UTC;
    datetime.now() ohne Zone würde die Aufrufstunden in UTC zählen."""
    import settings_store
    return datetime.datetime.now(settings_store.anzeige_zone())


def _flush_to_db() -> None:
    """Schreibt akkumulierte Stundenzähler in die SQLite-DB. Läuft im Hintergrund-Thread."""
    try:
        import mail_audit as _ma
        with _pool_lock:
            records = [
                (cid, s["date"], h, cnt)
                for cid, s in _call_stats.items()
                for h, cnt in enumerate(s["hours"])
                if cnt > 0
            ]
        if records:
            _ma.flush_graph_calls(records)
    except Exception as exc:
        log.warning("graph_client: _flush_to_db failed: %s", exc)


def _restore_from_db(entries: list[dict]) -> None:
    """Stellt Tages-Statistik aus DB wieder her (nach Container-Neustart)."""
    try:
        import mail_audit as _ma
        today = _jetzt_lokal().date().isoformat()
        with _pool_lock:
            for e in entries:
                cid = e["client_id"]
                if cid in _call_stats:
                    continue  # bereits initialisiert
                hours = _ma.get_graph_calls_hours(cid, today)
                if any(h > 0 for h in hours):
                    peak_h = max(range(24), key=lambda i: hours[i])
                    _call_stats[cid] = {
                        "date": today,
                        "hours": hours,
                        "peak_hour": peak_h if hours[peak_h] > 0 else -1,
                        "peak_count": hours[peak_h],
                    }
    except Exception as exc:
        log.warning("graph_client: _restore_from_db failed: %s", exc)


def _start_flush_thread() -> None:
    def _loop():
        while True:
            time.sleep(60)
            _flush_to_db()
    t = threading.Thread(target=_loop, daemon=True, name="graph-stats-flush")
    t.start()


_start_flush_thread()


# ── Anmeldenachweis: Zertifikat, Secret nur noch als Rückfall ───────────────
# Seit v1.10.80 holt das Gateway App-Tokens mit dem Zertifikat aus auth.pfx —
# demselben, mit dem Exchange-PowerShell sich anmeldet und das an der Haupt-App
# ohnehin hinterlegt ist. Ein Client Secret ist damit überflüssig. Liegt noch
# eines vor und ist das Zertifikat an einer App (noch) nicht hinterlegt, springt
# es ein — sonst bräche ein Gateway nach dem Update.
AUTH_PFX = None   # Pfad; in Tests ersetzbar. None = DATA_DIR/auth.pfx


def _auth_pfx_pfad():
    from pathlib import Path
    return Path(AUTH_PFX) if AUTH_PFX else Path(config.DATA_DIR) / "auth.pfx"


def zertifikat_nachweis() -> dict | None:
    """MSAL-Nachweis aus auth.pfx: {"private_key", "thumbprint"} — oder None,
    wenn die Datei fehlt oder unlesbar ist."""
    try:
        daten = _auth_pfx_pfad().read_bytes()
    except OSError:
        return None
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.serialization import (
        Encoding, NoEncryption, PrivateFormat, pkcs12)
    for kennwort in (None, b""):          # openssl -passout pass: → leeres Kennwort
        try:
            schluessel, zert, _ = pkcs12.load_key_and_certificates(daten, kennwort)
            break
        except ValueError:
            continue
    else:
        log.warning("auth.pfx nicht lesbar — kein Zertifikats-Nachweis")
        return None
    return {
        "private_key": schluessel.private_bytes(
            Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode(),
        "thumbprint": zert.fingerprint(hashes.SHA1()).hex().upper(),
    }


def _pfx_stand() -> str:
    """Änderungsstand von auth.pfx — ein neues Zertifikat baut den Pool neu."""
    try:
        st = _auth_pfx_pfad().stat()
        return f"{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return ""


def _verteilungsfrist_laeuft() -> bool:
    """Wurde das Zertifikat gerade erst an einer App hinterlegt? Entra braucht
    einige Minuten, bis es Tokens dafür ausstellt (AADSTS700027 bzw. 7000215
    in dieser Zeit sind kein Fehler, sondern Verzug)."""
    seit = settings_store.get("AUTH_CERT_HINTERLEGT") or ""
    try:
        t0 = datetime.datetime.fromisoformat(seit.replace("Z", "+00:00"))
    except ValueError:
        return False
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    return (jetzt - t0).total_seconds() < 15 * 60


def token_holen(app, scopes: list[str]) -> dict:
    """`app.acquire_token_for_client(scopes)` mit EINER Wiederholung bei einem
    Verbindungsabbruch — der einzige Weg zu einem Anwendungstoken.

    MSAL spricht login.microsoftonline.com über eine requests-Sitzung mit
    Keep-Alive. Schließt die Gegenseite eine ruhende Verbindung, scheitert der
    nächste POST mit „Connection aborted / RemoteDisconnected“, und urllib3
    wiederholt POST nicht. Der zweite Versuch baut eine neue Verbindung auf.
    Andere Fehler (Zertifikat, Rechte) kommen als
    Ergebnis ohne access_token zurück und werden hier nicht wiederholt.
    `tests/test_token_holen.py` erzwingt, dass niemand MSAL daran vorbei ruft."""
    import requests
    try:
        return app.acquire_token_for_client(scopes=scopes)
    except requests.exceptions.ConnectionError as exc:
        log.warning("Token-Abruf: Verbindung abgebrochen (%s) — einmal wiederholt", exc)
        return app.acquire_token_for_client(scopes=scopes)


def _msal_app(cid: str, tenant: str, nachweis, cache=None):
    kw = {"token_cache": cache} if cache is not None else {}
    return msal.ConfidentialClientApplication(
        cid, authority=f"https://login.microsoftonline.com/{tenant}",
        client_credential=nachweis, **kw)


def _msal_von(entry: dict):
    """Die MSAL-Anmeldung eines Pool-Eintrags, beim ersten Token angelegt.

    ⚠️ MSAL fragt schon beim Anlegen im Netz nach der Anmeldeadresse. Deshalb nie im Aufbau des Pools und nie unter
    `_pool_lock`: Ist Microsoft nicht erreichbar, scheitert das erst nach vielen Sekunden, der Pool bliebe leer, und jede
    Abfrage finge von vorn an. `/health` liest den Pool in der Ereignisschleife der Oberfläche und hielt sie so ganz an."""
    if entry.get("msal") is None:
        app = _msal_app(entry["client_id"], entry["tenant"], entry["beleg"])
        with _pool_lock:
            if entry.get("msal") is None:              # ein anderer Thread kann schneller gewesen sein; EIN Token-Cache
                entry["msal"] = app
    return entry["msal"]


def _roher_pool() -> list[dict]:
    """APP_POOL oder, ohne Pool, die Haupt-App. Einträge {client_id, label,
    client_secret?} — das Secret fehlt bei allem, was seit v1.10.80 angelegt wurde."""
    raw_pool: list[dict] = settings_store.get("APP_POOL") or []
    if raw_pool:
        return raw_pool
    client = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    if not client:
        return []
    return [{"client_id": client, "label": "App 1",
             "client_secret": config.CLIENT_SECRET or settings_store.get("CLIENT_SECRET") or ""}]


def _rebuild_pool_if_needed() -> None:
    global _pool_entries, _pool_hash, _pool_idx
    tenant = config.TENANT_ID or settings_store.get("TENANT_ID") or ""
    raw_pool = _roher_pool()
    new_hash = hashlib.md5(            # Änderungserkennung, kein Schutzzweck
        f"{tenant}:{_pfx_stand()}:{json.dumps(raw_pool, sort_keys=True)}".encode(),
        usedforsecurity=False,
    ).hexdigest()
    if new_hash == _pool_hash:
        return
    zert = zertifikat_nachweis()
    new_entries: list[dict] = []
    for entry in raw_pool:
        cid  = entry.get("client_id", "")
        csec = entry.get("client_secret", "")
        if not (cid and tenant and (zert or csec)):
            continue
        new_entries.append({
            "client_id": cid,
            "label": entry.get("label", f"App {len(new_entries) + 1}"),
            "msal": None,                              # _msal_von
            "beleg": zert or csec,
            "nachweis": "zertifikat" if zert else "secret",
            "secret": csec,
            "tenant": tenant,
        })
    with _pool_lock:
        _pool_entries = new_entries
        _pool_hash = new_hash
        _pool_idx = 0
    log.info("Graph app pool rebuilt: %d app(s)", len(new_entries))
    _restore_from_db(new_entries)


def reset_msal_app() -> None:
    """Force pool rebuild on next call (after credentials change)."""
    global _pool_hash
    _pool_hash = ""


def _record_call(client_id: str) -> None:
    """Stündliche Aufrufstatistik — muss unter _pool_lock aufgerufen werden."""
    now_dt = _jetzt_lokal()
    date_str = now_dt.strftime("%Y-%m-%d")
    hour = now_dt.hour
    s = _call_stats.get(client_id)
    if s is None or s["date"] != date_str:
        s = {"date": date_str, "hours": [0] * 24, "peak_hour": -1, "peak_count": 0}
        _call_stats[client_id] = s
    s["hours"][hour] += 1
    if s["hours"][hour] > s["peak_count"]:
        s["peak_count"] = s["hours"][hour]
        s["peak_hour"] = hour


def mark_throttled(client_id: str, retry_after_s: int) -> None:
    """Markiert einen Pool-Eintrag als gedrosselt bis Retry-After abgelaufen ist."""
    with _pool_lock:
        _throttled_until[client_id] = time.monotonic() + retry_after_s
    log.warning("Graph pool: app '%s' throttled for %ds", client_id[:8], retry_after_s)


def get_pool_status() -> list[dict]:
    """Pool-Einträge ohne Secrets, inkl. Throttle-Status und Aufrufstatistik für Dashboard."""
    _rebuild_pool_if_needed()
    now = time.monotonic()
    _jetzt = _jetzt_lokal()
    now_hour = _jetzt.hour
    today = _jetzt.date().isoformat()
    with _pool_lock:
        result = []
        for e in _pool_entries:
            cid = e["client_id"]
            s = _call_stats.get(cid)
            if s is None or s["date"] != today:
                hours = [0] * 24
                peak_hour = -1
                peak_count = 0
            else:
                hours = list(s["hours"])
                peak_hour = s["peak_hour"]
                peak_count = s["peak_count"]
            result.append({
                "client_id": cid,
                "label": e["label"],
                "throttled": now < _throttled_until.get(cid, 0),
                "throttled_until_s": max(0.0, _throttled_until.get(cid, 0) - now),
                "calls_this_hour": hours[now_hour],
                "calls_today": sum(hours),
                "peak_hour": peak_hour,
                "peak_count": peak_count,
                "hours_today": hours,
            })
        return result


_token_versucht = False        # wurde in diesem Prozess schon ein Graph-Token angefordert?


def token_versucht() -> bool:
    """False, solange in diesem Prozess noch kein Graph-Aufruf ein Token verlangt hat (frisch gestartet,
    im Modus smtp ohne Graph-Verkehr). Dann sagt ein leerer Cache nichts über die Verfügbarkeit."""
    return _token_versucht


def _acquire_token() -> str | None:
    global _pool_idx, _token_versucht
    _token_versucht = True
    _rebuild_pool_if_needed()
    now = time.monotonic()
    with _pool_lock:
        entries = list(_pool_entries)
        if not entries:
            log.warning("Graph credentials not configured — skipping token acquisition")
            return None
        # Bevorzuge nicht-gedrosselte Einträge; Round-Robin innerhalb der freien Apps
        free = [e for e in entries if now >= _throttled_until.get(e["client_id"], 0)]
        if free:
            entry = free[_pool_idx % len(free)]
        else:
            # Alle gedrosselt — nimm den mit der kürzesten Restzeit
            entry = min(entries, key=lambda e: _throttled_until.get(e["client_id"], 0))
            log.warning("Graph pool: all %d app(s) throttled, using earliest ('%s')",
                        len(entries), entry["label"])
        _pool_idx += 1
        global _last_used_client_id
        _last_used_client_id = entry["client_id"]
        _record_call(entry["client_id"])
    # acquire_token_for_client sucht seit MSAL 1.23 selbst im Cache (cache_token).
    result = token_holen(_msal_von(entry), _SCOPES)
    if "access_token" not in result and _auf_secret_zurueckfallen(entry, result):
        result = token_holen(_msal_von(entry), _SCOPES)
    if "access_token" in result:
        log.debug("Graph token acquired from pool entry '%s'", entry["label"])
        _app_fehlt.discard(entry["client_id"])
        return result["access_token"]
    if _APP_FEHLT_CODE in ((result or {}).get("error_codes") or []):
        _app_fehlt.add(entry["client_id"])
    _token_fehler_melden(entry["label"], result)
    return None


# Entra: Anwendung im Verzeichnis nicht gefunden — die App-Registrierung (oder
# ihr Dienstprinzipal) wurde im Tenant gelöscht. Dann hilft kein Warten und
# kein neues Zertifikat, nur die Neuanlage über „Erneut anmelden“.
_APP_FEHLT_CODE = 700016
_app_fehlt: set[str] = set()


def app_fehlt() -> str:
    """Client-ID einer App, die Entra beim letzten Tokenversuch als „im Tenant
    nicht vorhanden“ (AADSTS700016) abgelehnt hat — "" sonst."""
    return next(iter(sorted(_app_fehlt)), "")


def token_wartegrund() -> str:
    """Bekannter Grund, warum gerade kein Graph-Token kommt — "" wenn keiner
    bekannt ist. Eine Quelle für die Prüfung in der Einrichtung und die
    Berechtigungstabelle."""
    fehlt = app_fehlt()
    if fehlt:
        return (f"Die App-Registrierung {fehlt} gibt es im Tenant nicht mehr. "
                "„Erneut anmelden“ unter Einrichtung → Entra App-Registrierung legt sie neu "
                "an; fehlt auch die Anmelde-App, unter Einrichtung → Entra-Login zuerst "
                "„Anmelde-App fehlt im Tenant“ öffnen.")
    if _verteilungsfrist_laeuft():
        return ("Entra verteilt das neue Zertifikat der App noch (bis etwa 15 Minuten "
                "nach dem Hinterlegen). Danach „Erneut prüfen“.")
    return ""


def ohne_token_grund() -> str:
    """Warum es kein Graph-Token gibt — in Worten, die den Ausweg nennen."""
    grund = token_wartegrund()
    if grund:
        return grund
    if not (settings_store.get("CLIENT_ID") or "").strip():
        return "Keine Graph-Zugangsdaten konfiguriert"
    return "Kein Graph-Token — Ursache im Protokoll (graph_client)"


# Zertifikat an der App nicht (oder noch nicht) hinterlegt bzw. falsch.
_NACHWEIS_FEHLER = (700027, 7000215, 700024, 7000222)


def _nachweis_abgelehnt(result: dict) -> bool:
    return any(c in _NACHWEIS_FEHLER for c in (result.get("error_codes") or []))


def _auf_secret_zurueckfallen(entry: dict, result: dict) -> bool:
    """Zertifikat abgelehnt, Secret vorhanden → Eintrag dauerhaft (bis zum
    nächsten Neuaufbau) auf das Secret umstellen. True, wenn umgestellt."""
    if entry.get("nachweis") != "zertifikat" or not entry.get("secret"):
        return False
    if not _nachweis_abgelehnt(result):
        return False
    if _verteilungsfrist_laeuft():
        log.info("Graph: Zertifikat für '%s' noch nicht verteilt — Secret überbrückt",
                 entry["label"])
    else:
        log.warning("Graph: Zertifikat an '%s' nicht hinterlegt — Secret genutzt. "
                    "Einrichtung → Entra App-Registrierung → Erneut anmelden hinterlegt es.",
                    entry["label"])
    app = _msal_app(entry["client_id"], entry["tenant"], entry["secret"])      # Netz, deshalb vor der Sperre
    with _pool_lock:
        entry.update(msal=app, nachweis="secret", beleg=entry["secret"])
    return True


def _token_fehler_melden(wer: str, result: dict | None) -> None:
    text = (result or {}).get("error_description") if isinstance(result, dict) else result
    if isinstance(result, dict) and _nachweis_abgelehnt(result) and _verteilungsfrist_laeuft():
        log.info("App-Token für '%s' noch nicht verfügbar — Entra verteilt den "
                 "Nachweis noch (bis ~15 min nach dem Hinterlegen): %s", wer, text)
        return
    log.error("Failed to acquire Graph token from '%s': %s", wer, text)


async def _acquire_token_async() -> str | None:
    """Non-blocking token acquisition for async callers.

    MSAL makes synchronous HTTP calls to Microsoft Identity which can block
    the asyncio event loop for 50–200ms (longer on token cache miss).
    Running in an executor keeps the loop free for ACME polling and other tasks.
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _acquire_token)


def cache_token(scopes: list[str] | None = None) -> str | None:
    """Gültiges Anwendungstoken aus dem Token-Cache des App-Pools — OHNE Netzaufruf.

    ⚠️ Nicht über `acquire_token_silent(…, account=None)`: Das ist in MSAL Python
    seit Langem ein bewusstes No-op („backward-compatible NO-OP to drop the
    account=None usage“, msal/application.py) und liefert IMMER None — `/health` → `graph_token`
    stünde dauerhaft auf false, und der Rollenabgleich in
    berechtigungen.graph_rollen() sähe nie ein Betriebstoken. Gelesen wird
    deshalb direkt im Cache der Pool-Einträge — derselbe Cache, den
    `acquire_token_for_client` (seit MSAL 1.23 mit Cache-Suche) füllt."""
    _rebuild_pool_if_needed()
    ziel = scopes or _SCOPES
    jetzt = time.time()
    with _pool_lock:
        eintraege = list(_pool_entries)
    for e in eintraege:
        if e.get("msal") is None:
            continue                                        # noch nie ein Token geholt
        try:
            cache = e["msal"].token_cache
            for at in cache.search(msal.TokenCache.CredentialType.ACCESS_TOKEN, target=ziel):
                if at.get("client_id") == e["client_id"] and int(at.get("expires_on") or 0) > jetzt + 30:
                    return at.get("secret")
        except Exception:                                   # noqa: BLE001
            continue
    return None


def cached_token_valid() -> bool:
    """True, wenn ein GÜLTIGES Graph-Token im Cache des App-Pools liegt — OHNE
    Netzaufruf (cache_token). Kann direkt nach dem Start (leerer Cache, noch kein
    Graph-Aufruf) False liefern — das Feld ist bewusst nur informativ und steuert
    den Bypass NICHT (siehe /health-Status: nur der SMTP-Listener zählt)."""
    try:
        return bool(cache_token())
    except Exception:                                       # noqa: BLE001
        return False


def app_token_ergebnis(scopes: list[str]) -> dict | None:
    """MSAL-Ergebnis für andere Ressourcen als Graph (Key Vault, ARM, Exchange
    für SMTP-XOAUTH2) — erster freier Pool-Eintrag, mit demselben Rückfall aufs
    Secret wie der Graph-Weg. None ohne Zugangsdaten."""
    _rebuild_pool_if_needed()
    now = time.monotonic()
    with _pool_lock:
        if not _pool_entries:
            return None
        free = [e for e in _pool_entries if now >= _throttled_until.get(e["client_id"], 0)]
        entry = free[0] if free else _pool_entries[0]
    # acquire_token_for_client sucht seit MSAL 1.23 selbst im Cache (cache_token).
    result = token_holen(_msal_von(entry), scopes)
    if "access_token" not in result and _auf_secret_zurueckfallen(entry, result):
        result = token_holen(_msal_von(entry), scopes)
    return result


def _get_effective_credentials() -> tuple[str, str, str]:
    """Return (tenant_id, client_id, client_secret) of the first pool entry."""
    _rebuild_pool_if_needed()
    tenant = config.TENANT_ID or settings_store.get("TENANT_ID") or ""
    raw_pool: list[dict] = settings_store.get("APP_POOL") or []
    with _pool_lock:
        if _pool_entries:
            cid = _pool_entries[0]["client_id"]
            secret = next(
                (e.get("client_secret", "") for e in raw_pool if e.get("client_id") == cid),
                config.CLIENT_SECRET or settings_store.get("CLIENT_SECRET") or "",
            )
            return tenant, cid, secret
    client_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    client_secret = config.CLIENT_SECRET or settings_store.get("CLIENT_SECRET") or ""
    return tenant, client_id, client_secret


def frisches_app_token(scope: str = _SCOPES[0]) -> str | None:
    """Anwendungstoken OHNE den gemeinsamen MSAL-Cache — für Prüfungen der Rollen.

    `acquire_token_for_client` liefert seit MSAL 1.23 aus dem Cache (bis zu ~90 min)
    und verweigert `force_refresh`. Eine Rolle, die nach dem Ausstellen erteilt
    wurde, stünde bis zum Ablauf nicht im Token: „Erneut prüfen" zeigte dann stets
    den alten Stand. Ein eigener, leerer Cache je Aufruf holt ein frisches Token.
    `None` ohne Zugangsdaten oder bei Fehler."""
    global _token_versucht
    _token_versucht = True
    tenant, cid, secret = _get_effective_credentials()
    zert = zertifikat_nachweis()
    if not (tenant and cid and (zert or secret)):
        return None
    result = None
    for nachweis in [n for n in (zert, secret) if n]:
        try:
            result = token_holen(_msal_app(cid, tenant, nachweis, msal.TokenCache()), [scope])
        except Exception as exc:                               # noqa: BLE001
            log.warning("Frisches App-Token (%s) fehlgeschlagen: %s", scope, exc)
            return None
        if isinstance(result, dict) and result.get("access_token"):
            return result["access_token"]
        if not (isinstance(result, dict) and _nachweis_abgelehnt(result)):
            break                       # anderer Fehler: das Secret hülfe auch nicht
    _token_fehler_melden(f"frisch {scope}", result)
    return None


@dataclass
class UserData:
    displayName: str = ""
    givenName: str = ""
    surname: str = ""
    jobTitle: str = ""
    department: str = ""
    companyName: str = ""
    mail: str = ""
    mobilePhone: str = ""
    phone: str = ""
    officeLocation: str = ""
    streetAddress: str = ""
    postalCode: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    website: str = ""
    bookingsUrl: str = ""
    custom: dict = None  # populated from CUSTOM_TEMPLATE_VARS
    # False: Graph kannte die Adresse nicht — alle Profilfelder sind leer,
    # nicht weil Entra sie leer hat. Für Prüfungen, nicht für Vorlagen.
    entra_gefunden: bool = True

    def __post_init__(self):
        if self.custom is None:
            self.custom = {}


def _adressen(liste) -> set[str]:
    return {((x.get("emailAddress") or {}).get("address") or "").lower()
            for x in (liste or [])} - {""}


def _beantwortete(nachrichten: list[dict], postfach: str, art: str, an: list[str],
                  cc: list[str] | None = None) -> dict | None:
    """Welche Nachricht der Konversation beantwortet bzw. weitergeleitet wird.

    Wo Outlook es dem Add-in nicht sagt (inReplyTo fehlt, etwa auf iOS), wird
    geschätzt: Für jede Nachricht — auch die eigenen — ergibt sich, wen Outlook
    bei „Antworten“ und „Allen antworten“ einträgt. Die jüngste, deren
    Ergebnis An (und, falls bekannt, Cc) des Entwurfs genau trifft, gewinnt.
    Antwort auf die eigene Mail: An = ihr An, Cc = ihr Cc; auf eine fremde:
    An = Absender (+ ihr An), Cc = ihr Cc — jeweils ohne einen selbst.
    Passt keine (Empfänger geändert), die jüngste des ersten Empfängers, dann
    die jüngste fremde, zuletzt die jüngste (sonst wird eine Antwort auf die
    eigene Mail an einen Empfänger als Antwort auf dessen ältere Mail
    geschätzt)."""
    selbst = postfach.lower()
    echt = [m for m in nachrichten if not m.get("isDraft") and m.get("internetMessageId")]
    echt.sort(key=lambda m: m.get("receivedDateTime") or "", reverse=True)

    def von(m):
        return (((m.get("from") or {}).get("emailAddress") or {}).get("address") or "").lower()

    an_menge = {x.lower() for x in (an or [])}
    cc_menge = None if cc is None else {x.lower() for x in cc}
    if art == "reply" and an_menge:
        for m in echt:
            zu, kopie = _adressen(m.get("toRecipients")), _adressen(m.get("ccRecipients"))
            if von(m) == selbst:
                moeglich = [(zu, kopie), (zu, set())]
            else:
                moeglich = [({von(m)}, set()), (({von(m)} | zu) - {selbst}, kopie - {selbst})]
            if any(a == an_menge and (cc_menge is None or k == cc_menge) for a, k in moeglich):
                return m
    fremd = [m for m in echt if von(m) != selbst]
    an = [x.lower() for x in (an or [])]
    if art == "reply" and an:
        for kandidat in ([an[0]], an):
            treffer = [m for m in fremd if von(m) in kandidat]
            if treffer:
                return treffer[0]
    return (fremd or echt or [None])[0]


async def antwort_bezug(postfach: str, konversation: str, art: str = "reply",
                        an: list[str] | None = None, cc: list[str] | None = None) -> dict | None:
    """Kette der beantworteten Mail — dieselben Angaben, die handler.py beim
    Versand aus der Antwort liest: `kennungen` (ihre Message-ID plus ihre
    References/In-Reply-To = die References der Antwort) und `marker` (eine
    Gateway-Signatur in ihrem Text = im Zitat der Antwort).

    ⚠️ Nicht die ganze Konversation: Sie enthält auch Zweige, die in der
    beantworteten Mail nicht vorkommen. Wer auf eine ältere Mail antwortet,
    bekäme sonst die Antwort-Signatur, obwohl die Empfänger die volle nie
    gesehen haben (etwa „Allen antworten“ auf eine Mail vor der eigenen
    signierten Antwort). `None` = nicht ermittelbar."""
    import httpx
    from urllib.parse import quote
    tok = await _acquire_token_async()
    if not tok or not konversation:
        return None
    filt = "conversationId eq '" + konversation.replace("'", "''") + "'"
    url = (f"https://graph.microsoft.com/v1.0/users/{quote(postfach)}/messages"
           f"?$filter={quote(filt)}&$top=50&$select={_BEZUG_FELDER}")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, headers={"Authorization": f"Bearer {tok}"})
    except Exception as exc:                                   # noqa: BLE001
        log.warning("antwort_bezug %s: %s", postfach, exc)
        return None
    if resp.status_code != 200:
        log.warning("antwort_bezug %s: Graph %s %s", postfach, resp.status_code, resp.text[:200])
        return None
    return _bezug_aus(_beantwortete(resp.json().get("value", []), postfach, art, an or [], cc))


_BEZUG_FELDER = ("internetMessageId,isDraft,from,toRecipients,ccRecipients,receivedDateTime,"
                 "internetMessageHeaders,body")


def _bezug_aus(m: dict | None) -> dict | None:
    """Kennungen, Text (HTML), Absender und Zeit einer Nachricht (siehe antwort_bezug).
    `kennungen[0]` ist die eigene Message-ID der Nachricht."""
    import email.message
    import sig_thread
    if not m:
        return None
    kopf = email.message.Message()
    for h in m.get("internetMessageHeaders") or []:
        if (h.get("name") or "").lower() in ("references", "in-reply-to"):
            kopf[h["name"]] = h.get("value") or ""
    return {"kennungen": [m["internetMessageId"]] + sig_thread.kennungen(kopf),
            "html": (m.get("body") or {}).get("content") or "",
            "von": (((m.get("from") or {}).get("emailAddress") or {}).get("address") or ""),
            "zeit": m.get("receivedDateTime") or ""}


async def bezug_per_kennung(postfach: str, message_id: str) -> dict | None:
    """Wie antwort_bezug, aber für die GENAU bekannte beantwortete Mail —
    `item.inReplyTo` (Office.js, Mailbox 1.14) nennt ihre Message-ID. Keine
    Schätzung. `None` = nicht im Postfach gefunden oder Graph-Fehler."""
    import httpx
    from urllib.parse import quote
    tok = await _acquire_token_async()
    if not tok or not message_id:
        return None
    filt = "internetMessageId eq '" + message_id.replace("'", "''") + "'"
    url = (f"https://graph.microsoft.com/v1.0/users/{quote(postfach)}/messages"
           f"?$filter={quote(filt)}&$top=5&$select={_BEZUG_FELDER}")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, headers={"Authorization": f"Bearer {tok}"})
    except Exception as exc:                                   # noqa: BLE001
        log.warning("bezug_per_kennung %s: %s", postfach, exc)
        return None
    if resp.status_code != 200:
        log.warning("bezug_per_kennung %s: Graph %s %s", postfach, resp.status_code, resp.text[:200])
        return None
    return bezug_aus_treffern(resp.json().get("value", []))


def bezug_aus_treffern(nachrichten: list[dict]) -> dict | None:
    """Treffer einer Suche nach der Message-ID (Graph-Form) → Kette wie
    `_bezug_aus`. EINE Auswertung für Graph und EWS (Hybrid-Nutzer,
    ews_onprem.bezug_per_kennung liefert dieselbe Form).
    Dieselbe Mail liegt ggf. mehrfach vor (Posteingang + Kopie) — gleiche Kette."""
    echt = [m for m in nachrichten or [] if not m.get("isDraft")]
    return _bezug_aus(echt[0] if echt else None)


def bezug_aus_betreff_treffern(nachrichten: list[dict], postfach: str, betreff: str, art: str,
                               an: list[str], cc: list[str] | None = None) -> dict | None:
    """Schätzung der beantworteten Mail aus Treffern einer Betreff-Suche (Graph-Form,
    EWS für Hybrid-Nutzer): nur Nachrichten mit gleichem Betreff-Kern, dann dieselbe
    Auswahl wie in der Konversation (`_beantwortete`). EWS liefert keine Empfänger
    der Treffer — die Auswahl stützt sich dann auf Absender und `an` des Entwurfs."""
    kern = betreff_kern(betreff)
    if not kern:
        return None
    gleich = [m for m in nachrichten or [] if betreff_kern(m.get("subject") or "") == kern]
    return _bezug_aus(_beantwortete(gleich, postfach, art, an, cc))


_UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


async def teams_katalog(externe_id: str) -> dict:
    """Veröffentlichte Fassung der Teams-App im Katalog des Tenants.

    `externe_id` ist die `id` aus manifest.json (addin._teams_manifest). Ergebnis
    {"zustand", "version"} mit zustand ∈ ok | nicht_gefunden | recht_fehlt |
    fehler. `recht_fehlt` (403) ist kein Fehler des Katalogs: Der Gateway-App
    fehlt AppCatalog.Read.All, und die Einrichtung bietet das Erteilen an.
    Nur eine UUID geht in den Filter."""
    import httpx
    from urllib.parse import quote
    if not _UUID_RE.fullmatch(externe_id or ""):
        return {"zustand": "fehler", "version": None}
    tok = await _acquire_token_async()
    if not tok:
        return {"zustand": "fehler", "version": None}
    filt = "externalId eq '" + externe_id + "'"
    url = (f"https://graph.microsoft.com/v1.0/appCatalogs/teamsApps"
           f"?$filter={quote(filt)}&$expand=appDefinitions")
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(url, headers={"Authorization": f"Bearer {tok}"})
    except Exception as exc:                                   # noqa: BLE001
        log.warning("teams_katalog: %s", exc)
        return {"zustand": "fehler", "version": None}
    if resp.status_code == 403:
        return {"zustand": "recht_fehlt", "version": None}
    if resp.status_code != 200:
        log.warning("teams_katalog: Graph %s %s", resp.status_code, resp.text[:200])
        return {"zustand": "fehler", "version": None}
    return _katalog_auswerten(resp.json().get("value", []))


def _versions_tupel(v) -> tuple[int, ...]:
    try:
        return tuple(int(t) for t in str(v).split("."))
    except ValueError:
        return (0,)


def _katalog_auswerten(apps: list) -> dict:
    """Höchste veröffentlichte Fassung samt Katalog-ID (`id` der teamsApp —
    die braucht „Update teamsApp“, NICHT die externalId aus dem Manifest).
    `eingereicht`: eine Fassung wartet auf Freigabe (publishingState submitted)."""
    veroeffentlicht = [(d.get("version"), a.get("id")) for a in apps
                       for d in a.get("appDefinitions") or []
                       if d.get("publishingState") == "published" and d.get("version")]
    eingereicht = [d.get("version") for a in apps for d in a.get("appDefinitions") or []
                   if d.get("publishingState") == "submitted" and d.get("version")]
    if not veroeffentlicht:
        return {"zustand": "nicht_gefunden", "version": None, "katalog_id": None,
                "eingereicht": max(eingereicht, key=_versions_tupel) if eingereicht else None}
    version, katalog_id = max(veroeffentlicht, key=lambda t: _versions_tupel(t[0]))
    return {"zustand": "ok", "version": version, "katalog_id": katalog_id,
            "eingereicht": max(eingereicht, key=_versions_tupel) if eingereicht else None}


def _paket_version(paket: bytes) -> str | None:
    """Fassung aus manifest.json im Teams-Paket (ZIP) — None, wenn nicht lesbar."""
    import io
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(paket)) as z:
            return str(json.loads(z.read("manifest.json")).get("version") or "") or None
    except Exception:                                          # noqa: BLE001
        return None


async def teams_katalog_aktualisieren(token: str, externe_id: str, paket: bytes) -> dict:
    """Neue Fassung der Teams-App in den Katalog des Tenants — mit dem
    DELEGIERTEN Token eines Admins (Graph „Update teamsApp“ kennt keine
    Anwendungsberechtigung; veröffentlichen erst mit AppCatalog.ReadWrite.All,
    siehe pkce.TEAMS_KATALOG_SCOPES, und nur Teams-Dienstadministratoren oder
    höher). Ohne `requiresReview` ist die Fassung dann sofort veröffentlicht.

    Danach wird die Fassung mit demselben Token NEU GELESEN: Erfolg ist, was im
    Katalog steht, nicht der Rückgabecode. Liefert {ok, msg, version}."""
    import httpx
    from urllib.parse import quote
    if not _UUID_RE.fullmatch(externe_id or ""):
        return {"ok": False, "msg": "Manifest ohne gültige ID.", "version": None}
    kopf = {"Authorization": f"Bearer {token}"}
    filt = "externalId eq '" + externe_id + "'"
    url = (f"https://graph.microsoft.com/v1.0/appCatalogs/teamsApps"
           f"?$filter={quote(filt)}&$expand=appDefinitions")

    async def _lesen(client) -> dict | None:
        r = await client.get(url, headers=kopf)
        if r.status_code != 200:
            log.warning("teams_katalog_aktualisieren: Lesen Graph %s %s", r.status_code, r.text[:200])
            return None
        apps = r.json().get("value", [])
        ergebnis = _katalog_auswerten(apps)
        if not ergebnis["katalog_id"]:
            # Mit dem delegierten Token kann eine App unsichtbar bleiben, die
            # der Anwendungs-Token unter derselben externalId findet. Das
            # Gelesene geht deshalb ins Protokoll: Es zeigt, was Graph dem
            # Konto liefert.
            log.warning("teams_katalog_aktualisieren: %s mit Anmeldung nicht gefunden — %d App(s), "
                        "Fassungen %s", externe_id, len(apps),
                        [(d.get("version"), d.get("publishingState")) for a in apps
                         for d in a.get("appDefinitions") or []])
        return ergebnis

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            vorher = await _lesen(client)
            if vorher is None:
                return {"ok": False, "version": None,
                        "msg": "Katalog nicht lesbar (siehe Protokoll). Es wurde nichts hochgeladen."}
            sichtbar = True
            if not vorher["katalog_id"]:
                # Mit der Anmeldung unsichtbar heisst nicht „nicht im Katalog“:
                # delegiert kann eine App fehlen, die der Anwendungs-Token findet
                # (organization), während eine andere App mit derselben Anmeldung
                # sichtbar ist, etwa wenn die App für das Konto gesperrt oder nur
                # bestimmten Nutzern zugewiesen ist. Dann die Katalog-ID über die
                # Gateway-App holen und mit
                # der Anmeldung hochladen; gelesen wird danach ebenfalls so.
                app_sicht = await teams_katalog(externe_id)
                if not app_sicht.get("katalog_id"):
                    return {"ok": False, "version": None,
                            "msg": "Die App ist noch nicht im Teams-Katalog. Das erste Hochladen geht nur "
                                   "über Integrierte Apps (Graph erlaubt dafür nur eine Einreichung zur Prüfung)."}
                log.info("teams_katalog_aktualisieren: %s nur für die Gateway-App sichtbar — lade an "
                         "Katalog-ID %s", externe_id, app_sicht["katalog_id"])
                vorher, sichtbar = app_sicht, False
            unsichtbar_hinweis = ("" if sichtbar else
                                  " Die App ist für dein Konto im Teams-Katalog nicht sichtbar — im Teams "
                                  "Admin Center prüfen, ob sie gesperrt oder nur bestimmten Nutzern "
                                  "zugewiesen ist.")
            resp = await client.post(
                f"https://graph.microsoft.com/v1.0/appCatalogs/teamsApps/{vorher['katalog_id']}/appDefinitions",
                headers={**kopf, "Content-Type": "application/zip"}, content=paket)
            if resp.status_code == 403:
                log.warning("teams_katalog_aktualisieren: 403 %s", resp.text[:300])
                # Zwei Ursachen, und Graph unterscheidet sie im Text nicht
                # verlässlich: fehlende Rolle des Kontos ODER fehlende
                # Berechtigung des Tokens (AppCatalog.Submit wird selbst
                # mit Global Admin abgelehnt). Deshalb beide nennen und die
                # Meldung von Graph mitgeben, statt eine zu raten.
                fehler = ""
                try:
                    fehler = (resp.json().get("error") or {}).get("message", "")
                except ValueError:
                    pass
                return {"ok": False, "version": vorher["version"],
                        "msg": "Microsoft hat abgelehnt (403"
                               + (f": „{fehler}“" if fehler else "") + "). Nötig sind eine aktive Rolle "
                               "Teams-Administrator oder höher (bei PIM vorher aktivieren) und die "
                               "Zustimmung zu „Read and write to all app catalogs“ bei der Anmeldung."
                               + unsichtbar_hinweis}
            if resp.status_code not in (200, 201, 204):
                log.warning("teams_katalog_aktualisieren: Graph %s %s", resp.status_code, resp.text[:300])
                fehler = ""
                try:
                    fehler = (resp.json().get("error") or {}).get("message", "")
                except ValueError:
                    pass
                # Erfolg ist, was im Katalog steht: Auch nach einem 400
                # („Value cannot be null. (Parameter 'entity')“) kann das Paket
                # hochgeladen sein; der nächste Versuch bekommt 409 „version exists“.
                # Deshalb nach jeder Ablehnung nachlesen.
                soll = _paket_version(paket)
                danach = await _lesen(client) if sichtbar else await teams_katalog(externe_id)
                if soll and danach and danach.get("version") and \
                        _versions_tupel(danach["version"]) >= _versions_tupel(soll):
                    log.info("teams_katalog_aktualisieren: Graph %s, aber Fassung %s steht im Katalog",
                             resp.status_code, danach["version"])
                    return {"ok": True, "msg": "", "version": danach["version"]}
                return {"ok": False, "version": vorher["version"],
                        "msg": f"Graph {resp.status_code}: {fehler or resp.text[:200]}" + unsichtbar_hinweis}
            nachher = await _lesen(client) if sichtbar else await teams_katalog(externe_id)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("teams_katalog_aktualisieren: %s", exc)
        return {"ok": False, "msg": str(exc), "version": None}
    if nachher is None:
        return {"ok": False, "version": None,
                "msg": "Hochgeladen, aber die Fassung ließ sich danach nicht lesen (siehe Protokoll)."}
    if nachher.get("eingereicht") and not (nachher["version"] and
            _versions_tupel(nachher["version"]) >= _versions_tupel(nachher["eingereicht"])):
        return {"ok": False, "version": nachher["version"],
                "msg": f"Fassung {nachher['eingereicht']} wurde nur zur Prüfung eingereicht, nicht "
                       "veröffentlicht. Freigeben im Teams Admin Center → Teams-Apps → Apps verwalten."}
    return {"ok": True, "msg": "", "version": nachher["version"]}


_BETREFF_PRAEFIX = re.compile(
    r"^\s*(?:(?:re|aw|wg|fw|fwd|antw|antwort|wtr|tr|sv|vs|rv|enc)\s*(?:\[\d+\])?\s*:\s*)+",
    re.IGNORECASE)


def betreff_kern(betreff: str) -> str:
    """Betreff ohne Antwort-/Weiterleitungs-Vorsätze (AW:, Re:, WG:, Fwd: …),
    Leerraum zusammengefasst, Gross/klein egal — zum Vergleich über Sprachen."""
    kern = _BETREFF_PRAEFIX.sub("", betreff or "")
    return " ".join(kern.split()).casefold()


# Nur schlichte Adressen gehen in einen Graph-Filter — kein Anführungszeichen,
# keine Klammer, nichts, was die OData-Abfrage verlassen könnte.
_FILTER_ADRESSE_RE = re.compile(r"[a-z0-9._%+-]{1,64}@[a-z0-9-]+(\.[a-z0-9-]+)+")


def _betreff_treffer(nachrichten: list, kern: str) -> list:
    return [m for m in nachrichten
            if not m.get("isDraft") and m.get("conversationId")
            and betreff_kern(m.get("subject") or "") == kern]


async def konversation_per_betreff(postfach: str, betreff: str,
                                   empfaenger: list[str] | None = None) -> str | None:
    """`conversationId` der jüngsten Mail im Postfach mit demselben Betreff-Kern.

    Rückfall für Outlook auf iOS: Im Antwortentwurf ist `item.conversationId`
    dort leer. Zwei Stufen:

    1. Die letzten 100 Nachrichten des Postfachs. Unter mehreren Treffern
       gewinnt eine Mail, deren Absender unter den Empfängern des Entwurfs
       steht (bei einer Antwort der ursprüngliche Absender), sonst die jüngste.
    2. Nur wenn Stufe 1 gar keinen Treffer hat: je Empfänger die letzten 50
       Mails VON dieser Adresse (Graph-Filter). Die 100 reichen in einem
       belebten Postfach nur wenige Tage zurück; eine etwas ältere
       beantwortete Mail liegt dann ausserhalb. Stufe 2 greift bewusst nicht, wenn Stufe 1 etwas
       fand — sonst gewönne bei einer Antwort auf die eigene, neue Mail eine
       alte gleichnamige Mail des Empfängers."""
    import httpx
    from urllib.parse import quote
    kern = betreff_kern(betreff)
    tok = await _acquire_token_async()
    if not tok or not kern:
        return None
    kopf = {"Authorization": f"Bearer {tok}"}
    basis = f"https://graph.microsoft.com/v1.0/users/{quote(postfach)}/messages"
    felder = "subject,conversationId,from,isDraft,receivedDateTime"

    async def holen(client, url: str) -> list:
        try:
            resp = await client.get(url, headers=kopf)
        except Exception as exc:                               # noqa: BLE001
            log.warning("konversation_per_betreff %s: %s", postfach, exc)
            return []
        if resp.status_code != 200:
            log.warning("konversation_per_betreff %s: Graph %s %s", postfach,
                        resp.status_code, resp.text[:200])
            return []
        return resp.json().get("value", [])

    an = [e.lower() for e in (empfaenger or [])]
    async with httpx.AsyncClient(timeout=10) as client:
        treffer = _betreff_treffer(await holen(
            client, f"{basis}?$top=100&$select={felder}&$orderby=receivedDateTime%20desc"), kern)
        if treffer:
            passend = [m for m in treffer
                       if (((m.get("from") or {}).get("emailAddress") or {}).get("address") or "").lower() in an]
            return (passend or treffer)[0]["conversationId"]
        # Stufe 2. Graph nimmt $orderby neben $filter nur, wenn das
        # Sortierfeld zuerst im Filter steht — daher die receivedDateTime-Klausel.
        adressen = [a for a in dict.fromkeys(an)
                    if a != postfach.lower() and _FILTER_ADRESSE_RE.fullmatch(a)][:5]
        listen = await asyncio.gather(*(holen(client, (
            f"{basis}?$top=50&$select={felder}&$orderby=receivedDateTime%20desc&$filter="
            + quote(f"receivedDateTime ge 1900-01-01T00:00:00Z and from/emailAddress/address eq '{a}'")))
            for a in adressen))
    treffer = sorted((m for liste in listen for m in _betreff_treffer(liste, kern)),
                     key=lambda m: m.get("receivedDateTime") or "", reverse=True)
    if treffer:
        log.info("konversation_per_betreff %s: nicht unter den letzten 100, über den Absender "
                 "gefunden (%s)", postfach, (treffer[0].get("receivedDateTime") or "")[:16])
        return treffer[0]["conversationId"]
    return None


async def update_sent_item(sender_email: str, message_id: str, html_body: str) -> bool | None:
    """Find a sent message by Message-ID and patch its HTML body."""
    token = await _acquire_token_async()
    if not token:
        return False

    mid = message_id.strip()
    if not mid.startswith("<"):
        mid = f"<{mid}>"
    search_filter = urllib.parse.quote("internetMessageId eq '" + mid.replace("'", "''") + "'")
    search_url = (
        f"https://graph.microsoft.com/v1.0/users/{sender_email}"
        f"/mailFolders/sentitems/messages?$filter={search_filter}&$select=id&$top=1"
    )
    auth = {"Authorization": f"Bearer {token}"}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(search_url, headers=auth)
            resp.raise_for_status()
            items = resp.json().get("value", [])

        if not items:
            return False

        msg_graph_id = items[0]["id"]
        patch_url = f"https://graph.microsoft.com/v1.0/users/{sender_email}/messages/{msg_graph_id}"

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.patch(
                patch_url,
                headers={**auth, "Content-Type": "application/json"},
                json={"body": {"contentType": "html", "content": html_body}},
            )
            if 400 <= resp.status_code < 500:
                log.warning(
                    "Sent item PATCH %d for %s (not retrying): %s",
                    resp.status_code, sender_email, resp.text[:300],
                )
                return None  # permanent client error — caller must not retry
            resp.raise_for_status()

        log.info("Sent item updated for %s (message-id %s)", sender_email, message_id)
        return True

    except Exception as exc:
        log.error("update_sent_item failed for %s: %s", sender_email, exc)
        return False


def mail_mit_kopf(postfach: str, kopf: str, wert: str, seit_iso: str) -> str | None:
    """Message-ID der Mail in `postfach`, die seit `seit_iso` ankam und `kopf: wert` trägt ("" = da, ohne Message-ID), sonst
    None. In jedem Ordner außer „Gesendete Elemente“, denn eine Posteingangsregel kann sie verschoben haben. Wirft bei
    nicht lesbarem Postfach."""
    from datetime import datetime, timedelta
    token = _acquire_token()
    if not token:
        raise RuntimeError("kein Graph-Token")
    ab = (datetime.fromisoformat(seit_iso) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    basis = f"https://graph.microsoft.com/v1.0/users/{urllib.parse.quote(postfach)}"
    auth = {"Authorization": f"Bearer {token}"}
    with httpx.Client(timeout=30) as client:
        r = client.get(f"{basis}/mailFolders/sentitems?$select=id", headers=auth)
        r.raise_for_status()
        gesendet = r.json().get("id")
        url = (f"{basis}/messages?$filter=receivedDateTime ge {ab}&$orderby=receivedDateTime"
               "&$select=id,parentFolderId,internetMessageId,internetMessageHeaders&$top=50")
        for _ in range(20):                          # höchstens 1.000 Mails: Die gesuchte liegt am Anfang
            r = client.get(url, headers=auth)
            r.raise_for_status()
            d = r.json()
            for m in d.get("value", []):
                if m.get("parentFolderId") != gesendet and any(
                        (h.get("name") or "").lower() == kopf.lower() and (h.get("value") or "").strip() == wert
                        for h in m.get("internetMessageHeaders") or []):
                    return str(m.get("internetMessageId") or "")
            url = d.get("@odata.nextLink")
            if not url:
                return None
    return None


# Nachrichtenklasse (PR_MESSAGE_CLASS): `IPM.Note.SMIME…` bei signierten und verschlüsselten Mails.
_KLASSE = "String 0x001A"
_MIT_KLASSE = "&$expand=singleValueExtendedProperties($filter=" + urllib.parse.quote(f"id eq '{_KLASSE}'") + ")"


def _eigenschaft_teile(kennung) -> tuple[str, int] | None:
    typ, _, nummer = str(kennung or "").strip().partition(" ")
    try:
        return typ.lower(), int(nummer, 16)
    except ValueError:                          # benannte Eigenschaft („String {GUID} Name …“) oder Unsinn
        return None


def eigenschaft(item: dict, kennung: str) -> str | None:
    """Wert einer nummerierten Exchange-Eigenschaft (`String 0x001A`) aus einer Graph-Antwort, None = nicht dabei.

    Graph antwortet nicht in der angefragten Schreibweise: Auf „String 0x001A“ kommt „String 0x1a“, auf
    „Integer 0x0E08“ kommt „Integer 0xe08“. Deshalb zählen Typ und Zahlenwert, nie der Text."""
    gesucht = _eigenschaft_teile(kennung)
    if gesucht is None:
        raise ValueError(f"keine nummerierte Eigenschaft: {kennung!r}")
    return next((str(e.get("value") or "") for e in item.get("singleValueExtendedProperties") or []
                 if _eigenschaft_teile(e.get("id")) == gesucht), None)


def _ist_smime(item: dict) -> bool:
    """Trägt dieses Element S/MIME? Ohne Angabe: nein."""
    return ".smime" in (eigenschaft(item, _KLASSE) or "").lower()


async def cleanup_sent_items(
    sender_email: str, message_id: str, html_body: str,
    subject: str = "", to_recipients: list[str] | None = None,
    replace_all: bool = False,
    nur_duplikate: bool = False,
    rumpf_art: str = "html", behalten: str = "kopie", original_ergaenzen: bool = False,
) -> bool | None:
    """Find all Sent Items with this Message-ID and clean up duplicates.

    rumpf_art: "html" oder "text" — Graph-`contentType` des Patches. Eine
    Nur-Text-Mail bleibt so Nur-Text (statt als <pre>-HTML überschrieben).

    Exchange creates a Sent Item when the user sends mail AND another when our
    gateway calls sendMail.

    Weder replace_all noch original_ergaenzen (Mail ohne S/MIME):
      - Multiple items: delete originals, keep sendMail copy (already readable).
      - Single item: patch body, return False — the sendMail copy may still
        show up (search lag); a later pass then deletes the original.

    replace_all=True (verschlüsselt):
      - Mehrere Elemente: Text und Betreff in Outlooks Original einsetzen, alle übrigen löschen. Neu angelegt wird
        nichts: Was über Graph in „Gesendete Elemente“ entsteht, bleibt ein Entwurf.
      - Ein Element: ergänzen und weiter warten (False).

    original_ergaenzen=True (digital signiert): wie replace_all, aber NUR ein Element ohne S/MIME gilt als Original
      (`_ist_smime`). Ist keines da, wird nichts ergänzt: Der Text einer signierten Kopie ist nicht zu ändern, ohne
      ihre Signatur zu brechen. Mehrere Elemente mit S/MIME und kein Original (der Absender hat selbst signiert):
      das älteste bleibt, unverändert.

    nur_duplikate=True (nichts patchen, nur eine Fassung übrig lassen, siehe gesendete_kopie):
      - Mehrere Elemente: behalten="original" löscht alle bis auf das älteste (Outlooks Original),
        behalten="kopie" alle bis auf das jüngste (die sendMail-Kopie).
      - Ein Element: NICHT patchen und NICHT fertig melden (False) — die
        sendMail-Kopie kann noch kommen. Kommt sie nie, bleibt das Original
        unangetastet stehen.

    Returns True on success, None on permanent 4xx, False on transient/not-found.
    """
    token = await _acquire_token_async()
    if not token:
        return False

    mid = message_id.strip()
    if not mid.startswith("<"):
        mid = f"<{mid}>"
    search_filter = urllib.parse.quote("internetMessageId eq '" + mid.replace("'", "''") + "'")
    search_url = (
        f"https://graph.microsoft.com/v1.0/users/{sender_email}"
        f"/mailFolders/sentitems/messages"
        f"?$filter={search_filter}&$select=id,createdDateTime&$top=10"
        + (_MIT_KLASSE if replace_all or original_ergaenzen else "")
    )
    auth = {"Authorization": f"Bearer {token}"}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(search_url, headers=auth)
            resp.raise_for_status()
            items = resp.json().get("value", [])

        if not items:
            return False

        # Sort oldest-first; createdDateTime is ISO 8601 so lexicographic order works
        items.sort(key=lambda x: x.get("createdDateTime", ""))

        # Patch helper — patches body (and optionally subject) of a Sent Item.
        # Returns True on success, None on permanent 4xx.
        async def _patch_item(item_id: str, patch_subject: str = "") -> bool | None:
            patch_data: dict = {"body": {"contentType": "text" if rumpf_art == "text" else "html",
                                         "content": html_body}}
            if patch_subject:
                patch_data["subject"] = patch_subject
            url = (
                f"https://graph.microsoft.com/v1.0/users/{sender_email}/messages/{item_id}"
            )
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.patch(
                    url,
                    headers={**auth, "Content-Type": "application/json"},
                    json=patch_data,
                )
            if 400 <= r.status_code < 500:
                log.warning(
                    "Sent item PATCH %d for %s (not retrying): %s",
                    r.status_code, sender_email, r.text[:300],
                )
                return None
            r.raise_for_status()
            return True

        async def _loeschen(weg: list[dict]) -> None:
            async with httpx.AsyncClient(timeout=30) as client:
                for item in weg:
                    d = await client.delete(
                        f"https://graph.microsoft.com/v1.0/users/{sender_email}/messages/{item['id']}", headers=auth)
                    if d.is_success or d.status_code == 404:
                        log.info("Deleted sendMail copy for %s (created %s)", sender_email, item.get("createdDateTime", "?"))
                    else:
                        log.warning("Failed to delete Sent Item for %s: HTTP %d %s", sender_email, d.status_code, d.text[:200])

        if original_ergaenzen:
            original = next((i for i in items if not _ist_smime(i)), None)
            if original is None:
                log.info("Gesendete Elemente %s: noch kein Original ohne digitale Signatur gefunden, nichts ergänzt (%s)",
                         sender_email, message_id)
                await _loeschen(items[1:])
                return False                    # die Suche sieht neue Elemente verzögert, das Original kann noch kommen
            if (r := await _patch_item(original["id"], patch_subject=subject)) is None:
                return None
            log.info("Sent item patched (original) for %s (message-id %s)", sender_email, message_id)
            kopien = [i for i in items if i is not original]
            await _loeschen(kopien)
            return bool(kopien)                 # sonst weiter auf die Kopie des Versands warten

        if len(items) == 1:
            if nur_duplikate:
                return False      # sendMail-Kopie noch nicht da — weiter warten
            if replace_all:
                # Encrypted: patch the single item immediately so it's readable,
                # then keep retrying — the sendMail copy (encrypted) will appear soon.
                r = await _patch_item(items[0]["id"], patch_subject=subject)
                if r is None:
                    return None
                log.debug(
                    "Sent item cleanup: patched 1 item for %s — retrying for sendMail copy",
                    sender_email,
                )
                return False  # caller retries to catch & delete the sendMail copy
            # Signed mail: patch the single item, then KEEP WAITING (False).
            # Ein Element heißt nicht „es kommt keins mehr“: Die $filter-Suche
            # sieht ein frisch angelegtes Element erst mit Verzögerung. Würde das
            # gepatcht und als fertig gemeldet, erschiene die Kopie danach
            # daneben (zwei Gesendete).
            # Weiter warten: erscheint die Kopie, löscht ein späterer Durchgang
            # das Original (Zweig unten); erscheint sie nie (SMTP-Weg), bleibt
            # das nachgebesserte Original — der Patch ist idempotent.
            # patch_subject MUSS mit: bei Betreff-Triggern (#nosig/#nodigsig/#enc)
            # hat der Handler den Betreff bereinigt und reicht ihn als `subject`
            # durch — ohne diesen Parameter behielte das Sent Item den Roh-Betreff
            # samt Schlüsselwörtern (der Verschlüsselungspfad gibt ihn ebenfalls mit).
            r = await _patch_item(items[0]["id"], patch_subject=subject)
            if r is None:
                return None
            log.info("Sent item patched for %s (message-id %s) — warte auf eine "
                     "mögliche zweite Kopie", sender_email, message_id)
            return False

        if replace_all:
            # Verschlüsselt, mehrere Elemente: Outlooks Original (kein Entwurf, der PATCH wirkt) lesbar machen, die
            # verschlüsselten Kopien löschen. Ist keines ohne S/MIME dabei, gilt wie bisher das älteste.
            original_item = next((i for i in items if not _ist_smime(i)), items[0])
            r = await _patch_item(original_item["id"], patch_subject=subject)
            if r is None:
                return None
            log.info(
                "Sent item patched (original) for %s (message-id %s)", sender_email, message_id
            )
            await _loeschen([i for i in items if i is not original_item])
            return True

        # Mehrere Elemente: eines bleibt, Vorgabe die sendMail-Kopie (signierte Fassung).
        original = nur_duplikate and behalten == "original"
        to_delete = items[1:] if original else items[:-1]
        async with httpx.AsyncClient(timeout=30) as client:
            for item in to_delete:
                del_url = (
                    f"https://graph.microsoft.com/v1.0/users/{sender_email}"
                    f"/messages/{item['id']}"
                )
                d = await client.delete(del_url, headers=auth)
                if d.is_success or d.status_code == 404:
                    log.info(
                        "Deleted %s for %s (created %s)",
                        "sendMail copy" if original else "original Sent Item", sender_email, item.get("createdDateTime", "?"),
                    )
                else:
                    log.warning(
                        "Failed to delete Sent Item for %s: HTTP %d %s",
                        sender_email, d.status_code, d.text[:200],
                    )
        log.info(
            "Sent items cleaned for %s: %d duplicate(s) removed", sender_email, len(to_delete)
        )
        return True

    except Exception as exc:
        log.error("cleanup_sent_items failed for %s: %s", sender_email, exc)
        return False


GRAPH = "https://graph.microsoft.com/v1.0"



def _resolve_entra_field(field: str, data: dict, ext: dict, phones: list) -> str:
    """Resolve a single Entra field name to its string value from the API response."""
    if field == "businessPhones[0]":
        return phones[0] if phones else ""
    if field.startswith("extensionAttribute"):
        return ext.get(field) or ""
    return str(data.get(field) or "")


async def _graph_user_per_adresse(client, headers: dict, email: str) -> dict | None:
    """Nutzer über `mail` oder eine Proxy-Adresse finden — der Weg, wenn der UPN
    nicht der Mailadresse entspricht. Genau EIN Treffer, sonst None."""
    adr = (email or "").strip().replace("'", "''")
    if not adr:
        return None
    filt = f"mail eq '{adr}' or proxyAddresses/any(p:p eq 'smtp:{adr}')"
    resp = await client.get(f"{GRAPH}/users", headers=headers, params={
        "$filter": filt, "$select": _build_select_fields()})
    if not resp.is_success:
        log.warning("Graph: Suche nach %s über Mail-/Proxy-Adresse: HTTP %d %s",
                    email, resp.status_code, resp.text[:200])
        return None
    treffer = resp.json().get("value") or []
    if len(treffer) != 1:
        log.warning("Graph: %d Nutzer mit Adresse %s", len(treffer), email)
        return None
    log.info("Graph: %s über Mail-/Proxy-Adresse gefunden (UPN %s)",
             email, treffer[0].get("userPrincipalName"))
    return treffer[0]


def _notbetrieb_profil(email: str) -> dict | None:
    """Graph nicht erreichbar: zuletzt gesichertes Profil aus der Notbetrieb-Kopie
    (notbetrieb.profile_sichern), sonst None. Nicht gecacht — Graph wird beim
    nächsten Mal wieder gefragt. Ein 404 fällt NICHT hierher: Wen Entra nicht
    kennt, den gibt es nicht."""
    try:
        import notbetrieb
        daten = notbetrieb.profil(email)
    except Exception as exc:                                        # noqa: BLE001
        log.debug("Notbetrieb-Profil nicht lesbar: %s", exc)
        return None
    if daten:
        log.warning("Graph nicht erreichbar — Profil %s aus der Notbetrieb-Kopie", email)
    return daten


async def _graph_user_data(email: str) -> dict | None:
    """Rohes Graph-Nutzerprofil — der EINZIGE Graph-Call in get_user —, prozessweit
    per TTL gecacht. None bei fehlendem Token / 404 / Fehler (NICHT gecacht, damit
    transiente Fehler erneut versucht werden)."""
    schluessel = (email or "").lower()
    now = time.monotonic()
    treffer = _user_data_cache.get(schluessel)
    if treffer and treffer[1] > now:
        return treffer[0]

    token = await _acquire_token_async()
    if not token:
        return _notbetrieb_profil(email)
    url = f"https://graph.microsoft.com/v1.0/users/{email}?$select={_build_select_fields()}"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 404:
                # `/users/{x}` nimmt nur Objekt-ID oder UPN an. Weicht der UPN
                # von der Mailadresse ab, kommt hier 404 — ohne Nachschlagen
                # entstünde die Signatur mit LEEREM Datensatz: kein Name, keine
                # Entra-Variablen. Deshalb über Mail- und Proxy-Adresse
                # nachschlagen.
                data = await _graph_user_per_adresse(client, headers, email)
                if data is None:
                    log.warning("Graph: user not found (weder UPN noch Mail-/Proxy-Adresse): %s", email)
                    return None
            else:
                resp.raise_for_status()
                data = resp.json()
    except Exception as exc:
        log.error("Graph API error for %s: %s", email, exc)
        return _notbetrieb_profil(email)
    _user_data_cache[schluessel] = (data, now + _USER_DATA_TTL)
    return data


async def get_user(email: str) -> UserData:
    data = await _graph_user_data(email)
    if data is None:
        return UserData(mail=email, entra_gefunden=False)

    ext = data.get("onPremisesExtensionAttributes") or {}
    phones = data.get("businessPhones") or []
    resolved_mail = data.get("mail") or email

    user_websites: dict = settings_store.get("USER_WEBSITES") or {}
    user_bookings: dict = settings_store.get("USER_BOOKINGS") or {}
    user_overrides: dict = (settings_store.get("USER_OVERRIDES") or {}).get(resolved_mail.lower(), {})

    custom_vars: list[dict] = settings_store.get("CUSTOM_TEMPLATE_VARS") or []
    custom: dict = {
        cv["name"]: _resolve_entra_field(cv["entra_field"], data, ext, phones)
        for cv in custom_vars
        if cv.get("name") and cv.get("entra_field")
    }
    # Gruppen-Ebene: Variablenwerte, die den Gruppen des Absenders zugewiesen sind
    # (z.B. Vertreter je Team). Rang: Entra-Feld (oben) < Gruppe < Postfach-Override
    # (die USER_OVERRIDES-Schleife unten schlägt beide). Für Variablen OHNE
    # Entra-Mapping (rein manuell, wie vertreter_*) ist die Gruppe die Quelle.
    try:
        import policies as _pol
        for _vn, _vv in _pol.group_vars_for(resolved_mail).items():
            custom[_vn] = _vv
    except Exception as _exc:                                       # noqa: BLE001
        log.debug("group vars resolution skipped: %s", _exc)

    ud = UserData(
        displayName=user_overrides.get("user.displayName") or data.get("displayName") or "",
        givenName=user_overrides.get("user.givenName") or data.get("givenName") or "",
        surname=user_overrides.get("user.surname") or data.get("surname") or "",
        jobTitle=user_overrides.get("user.jobTitle") or data.get("jobTitle") or "",
        department=user_overrides.get("user.department") or data.get("department") or "",
        companyName=user_overrides.get("user.companyName") or data.get("companyName") or "",
        mail=resolved_mail,
        mobilePhone=user_overrides.get("user.mobilePhone") or data.get("mobilePhone") or "",
        phone=user_overrides.get("user.phone") or (phones[0] if phones else ""),
        officeLocation=user_overrides.get("user.officeLocation") or data.get("officeLocation") or "",
        streetAddress=user_overrides.get("user.streetAddress") or data.get("streetAddress") or "",
        postalCode=user_overrides.get("user.postalCode") or data.get("postalCode") or "",
        city=user_overrides.get("user.city") or data.get("city") or "",
        state=user_overrides.get("user.state") or data.get("state") or "",
        country=user_overrides.get("user.country") or data.get("country") or "",
        website=user_overrides.get("user.website") or user_websites.get(resolved_mail.lower()) or settings_store.get("WEBSITE_URL") or "",
        bookingsUrl=user_overrides.get("user.bookingsUrl") or user_bookings.get(resolved_mail.lower()) or "",
        custom=custom,
    )
    for key, val in user_overrides.items():
        if key.startswith("custom.") and val:
            ud.custom[key[7:]] = val
    return ud
