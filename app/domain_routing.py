"""Domänenbasiertes Next-Hop-Routing für den SMTP-Rückweg.

Standardziel ist immer EXO (`EXO_SMARTHOST`). Über `DOMAIN_ROUTES` lässt sich je
Empfängerdomäne ein abweichendes Ziel aus `RELAY_TARGETS` wählen. `reinject.send()`
spaltet Empfänger mit eigenem Ziel vorab ab und relayt sie UNVERÄNDERT dorthin
(kein DKIM-Strip — der ist nur für den EXO-Rückweg richtig, weil Exchange dort neu
signiert; siehe `reinject._relay_to_target`).

Das Modul ist reine, testbare Logik ohne Netz- oder Dateizugriff: es liest nur die
Einstellungen und rechnet. Der eigentliche SMTP-Hop liegt in `reinject`.

⚠️ Kein offenes Relay: Routing ändert nur den Next-Hop für Post, die die
Einlieferungs-Gates (`smtp_relay`/`relay_hosts`, Transportregel) ohnehin schon
passiert hat. `DOMAIN_ROUTES` ist eine explizite Betreiber-Whitelist.
"""

import logging
import re

import routing_kern
import settings_store

log = logging.getLogger(__name__)

# Die Entscheidung je Empfänger steht im gespiegelten `routing_kern`; hier
# bleiben Ziele, Tenant-Routen, Auflösung und die Nähte des Gateways.
EXO = routing_kern.EXO        # reservierte Ziel-ID für Exchange Online
DIREKT = routing_kern.DIREKT  # eingebauter Postfix; gültig nur bei Direktversand an

# Ziel-IDs sind kurze technische Kürzel (kein Anzeigename): eindeutig, URL-fest,
# als Dict-Schlüssel und in Logzeilen unauffällig.
_ID_MUSTER = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


_domain = routing_kern.domain


def ziele() -> dict:
    """Die konfigurierten abweichenden Ziele (ohne EXO)."""
    z = settings_store.get("RELAY_TARGETS")
    return z if isinstance(z, dict) else {}


_routen = routing_kern.routen


def ist_eigenes_ziel(ziel_id: str) -> bool:
    """True für ein konfiguriertes Nicht-EXO-Ziel."""
    return ziel_id != EXO and ziel_id in ziele()


def ziel_gueltig(ziel_id: str) -> bool:
    """Kann Post jetzt an dieses Ziel gehen? Konfigurierte Ziele immer, das
    eingebaute `direkt` nur bei eingeschaltetem Direktversand."""
    if ziel_id == DIREKT:
        import direktversand
        return direktversand.aktiv()
    return ziel_id in ziele()


def _waehlbar(ziel_id: str) -> bool:
    """Darf eine Route auf dieses Ziel gesetzt werden? `direkt` auch im
    ausgeschalteten Zustand — die Route ist dann vorbereitet, greift aber erst
    mit dem Einschalten (bis dahin gilt der Rückfall der jeweiligen Route)."""
    return ziel_id == DIREKT or ziel_id in ziele()


def route_fuer(domain: str) -> str:
    """Ziel-ID für eine Empfängerdomäne — `EXO`, wenn keine gültige Route greift
    (eine Route auf ein unbekanntes oder ausgeschaltetes Ziel fällt auf EXO)."""
    return routing_kern.route_fuer(domain, ziel_gueltig)


# Tenant-IDs sind GUIDs; kleingeschrieben verglichen (EXO schreibt sie klein,
# die Oberfläche nimmt sie, wie sie im Entra-Portal stehen).
_GUID_MUSTER = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _tenant_routen() -> dict:
    r = settings_store.get("TENANT_ROUTES")
    return r if isinstance(r, dict) else {}


def route_fuer_tenant(tenant_id: str) -> str:
    """Ziel-ID für Post eines FREMDEN Tenants — leer, wenn keine gültige Route greift.

    Anders als bei Empfängerdomänen gibt es hier keinen Rückfall auf EXO: Post
    eines fremden Tenants über den eigenen Smarthost zuzustellen, ist genau der
    Missbrauch, den das Tenant-Gate in `handler.py` verhindert. Ohne Route bleibt
    es bei dessen Abweisung.

    Schlüssel ist die Kennung aus `X-MS-Exchange-CrossTenant-Id`, die Exchange
    Online selbst stempelt — anders als die Absenderdomäne kann ein Absender sie
    nicht frei wählen.
    """
    t = (tenant_id or "").strip().lower()
    if not t:
        return ""
    ziel_id = (_tenant_routen().get(t) or "").strip()
    if not ziel_id:
        return ""
    if not ziel_gueltig(ziel_id):
        log.warning("Tenant-Route %s → %r zeigt auf ein unbekanntes oder "
                    "ausgeschaltetes Ziel — Post dieses Tenants wird abgewiesen",
                    t, ziel_id)
        return ""
    return ziel_id


# ── Schleifenbremse für die Tenant-Weiterleitung ─────────────────────────────
# Das Gateway reicht fremde Post unverändert weiter und setzt dabei bewusst
# keinen eigenen Kopf. Schickt die Gegenseite sie wieder auf den Connector
# zurück (fehlende Regel-Ausnahme drüben), entstünde ein Kreis, den nur der
# Hop-Zähler von Exchange Online beendet. Deshalb geht dieselbe Nachricht —
# gleiche Message-ID, gleiche Empfänger — innerhalb des Fensters höchstens
# SCHLEIFE_MAX-mal weiter. Empfänger gehören zum Schlüssel, weil Exchange eine
# Nachricht bei der Bifurkation mit DERSELBEN Message-ID in mehrere
# Transaktionen mit verschiedenen Empfängern teilt; das ist keine Schleife.
# Nur im Speicher: Nach einem Neustart beginnt die Zählung neu, was eine
# laufende Schleife um höchstens SCHLEIFE_MAX Runden verlängert.
SCHLEIFE_FENSTER_S = 1800
SCHLEIFE_MAX = 2
_weitergeleitet: dict[tuple, list[float]] = {}


def _schleifen_schluessel(tenant_id: str, message_id: str, empfaenger) -> tuple | None:
    mid = (message_id or "").strip().lower()
    if not mid:
        return None
    return ((tenant_id or "").strip().lower(), mid,
            tuple(sorted((r or "").strip().lower() for r in empfaenger)))


def _frische(schluessel: tuple, jetzt: float) -> list[float]:
    grenze = jetzt - SCHLEIFE_FENSTER_S
    zeiten = [t for t in _weitergeleitet.get(schluessel, []) if t > grenze]
    if zeiten:
        _weitergeleitet[schluessel] = zeiten
    else:
        _weitergeleitet.pop(schluessel, None)
    return zeiten


def ist_schleife(tenant_id: str, message_id: str, empfaenger, jetzt: float | None = None) -> bool:
    """True, wenn diese Nachricht im Fenster schon SCHLEIFE_MAX-mal weiterging.
    Ohne Message-ID ist keine Zuordnung möglich → False."""
    import time
    schluessel = _schleifen_schluessel(tenant_id, message_id, empfaenger)
    if schluessel is None:
        return False
    return len(_frische(schluessel, time.time() if jetzt is None else jetzt)) >= SCHLEIFE_MAX


def merke_weiterleitung(tenant_id: str, message_id: str, empfaenger,
                        jetzt: float | None = None) -> None:
    """Eine erfolgreiche Weiterleitung für die Schleifenbremse verbuchen."""
    import time
    jetzt = time.time() if jetzt is None else jetzt
    schluessel = _schleifen_schluessel(tenant_id, message_id, empfaenger)
    if schluessel is None:
        return
    # Abgelaufene Einträge anderer Nachrichten mit aufräumen, damit der
    # Speicher bei Dauerbetrieb nicht wächst.
    if len(_weitergeleitet) > 1000:
        for k in list(_weitergeleitet):
            _frische(k, jetzt)
    _weitergeleitet.setdefault(schluessel, []).append(jetzt)
    _frische(schluessel, jetzt)


def _per_empfaenger_aktiv() -> bool:
    """Per-Empfänger-Routing eingeschaltet? (Bool kommt aus JSON als echtes
    True/False; nur explizites True zählt.)"""
    return settings_store.get("PER_RECIPIENT_ROUTING") is True


def _intern(adresse: str) -> bool | None:
    """Liegt der Empfänger im eigenen Tenant? None, solange die Postfachliste
    unbekannt ist — der Kern behandelt ihn dann als intern.

    Maßgeblich ist die Adressliste, nicht nur `_eigene_domaenen()`: Die Menge ist
    nie leer, sobald TENANT_DOMAIN gesetzt ist, enthält ohne Postfachliste aber
    keine Aliasdomänen (dieselbe Falle wie in `smtp_relay.pruefe`)."""
    import exo_mailboxes
    import smtp_relay
    if not exo_mailboxes.known_addresses():
        return None
    return _domain(adresse) in smtp_relay._eigene_domaenen()


def _vor_ort():
    """Per-Empfänger-Entscheidung: nur wer in der Onprem-MailUser-Liste steht,
    geht an das Ziel seiner Domäne (`exo_mailusers`); None = Option aus."""
    if not _per_empfaenger_aktiv():
        return None
    import exo_mailusers
    vorhanden = exo_mailusers.adressen_gespeichert()
    return lambda adresse: (adresse or "").strip().lower() in vorhanden


def route_fuer_empfaenger(adresse: str) -> str:
    """Ziel-ID für einen konkreten EMPFÄNGER (Rangfolge: routing_kern).

    Zeigt die Domäne auf ein Ziel mit Postfächern (onprem) und ist das
    Per-Empfänger-Routing an, geht dorthin nur, wer wirklich dort liegt; alle
    übrigen Empfänger derselben Domäne gehen an EXO (im Hybrid stellt EXO ein
    onprem-Postfach selbst zu)."""
    return routing_kern.route_fuer_empfaenger(adresse, ziel_gueltig, _intern, _vor_ort())


extern_ziel = routing_kern.extern_ziel


def route_fuer_extern(adresse: str) -> str:
    """Ziel für einen Empfänger OHNE eigene Domänen-Route: die Externroute,
    wenn er sicher außerhalb des Tenants liegt; sonst EXO."""
    return routing_kern.route_fuer_extern(adresse, ziel_gueltig, _intern)


def setze_extern_route(ziel_id: str) -> None:
    """Ziel für externe Empfänger setzen; leer oder 'exo' = wieder an EXO."""
    routing_kern.setze_extern_route(ziel_id, _waehlbar)


def gruppiere(rcpt_tos: list[str]) -> dict[str, list[str]]:
    """Empfänger nach aufgelöstem Ziel gruppieren (Reihenfolge bleibt erhalten).
    Schlüssel sind `EXO` oder eine gültige Ziel-ID. Über route_fuer_empfaenger,
    damit jeder Empfänger im Gateway denselben Weg nimmt."""
    gruppen: dict[str, list[str]] = {}
    for r in rcpt_tos:
        gruppen.setdefault(route_fuer_empfaenger(r), []).append(r)
    return gruppen


def aufloesen(ziel_id: str) -> dict:
    """Verbindungsdaten eines Ziels — für EXO aus den Standard-Keys.

    Rückgabe: {host, port, starttls, user, pass}. Für EXO trägt das die heutigen
    Smarthost-Werte; für ein eigenes Ziel dessen Konfiguration plus das separat
    gespeicherte Klartext-Passwort (nötig für SMTP AUTH).
    """
    if ziel_id == EXO:
        import config
        port = settings_store.get("EXO_PORT") or config._ENV_SEEDS.get("EXO_PORT") or 25
        host = config.EXO_SMARTHOST or settings_store.get("EXO_SMARTHOST") or ""
        return {"host": host, "port": int(port), "starttls": True, "tls_pruefen": True,
                "user": settings_store.get("RELAY_USER") or "",
                "pass": settings_store.get("RELAY_PASSWORD") or ""}
    if ziel_id == DIREKT:
        import direktversand
        # Internes Docker-Netz, ohne TLS: Der Hop verlässt den Rechner nicht.
        return {"host": direktversand.MTA_HOST, "port": direktversand.MTA_PORT,
                "starttls": False, "tls_pruefen": False, "user": "", "pass": ""}
    t = ziele().get(ziel_id) or {}
    pw = settings_store.get("RELAY_TARGET_PW")
    pw = pw.get(ziel_id, "") if isinstance(pw, dict) else ""
    return {"host": (t.get("host") or "").strip(),
            "port": int(t.get("port") or 25),
            "starttls": bool(t.get("starttls", True)),
            "tls_pruefen": bool(t.get("tls_pruefen", True)),
            "user": t.get("user") or "",
            "pass": pw or ""}


# ── Verwaltung (für die Oberfläche) ──────────────────────────────────────────
# Schreibt über settings_store.update() — NUR aus dem Web-Prozess aufrufen, nie
# aus einem Subprozess (dort ist _data nicht initialisiert, und _save()
# überschriebe die Datei mit Vorgaben).

def oeffentliche_ziele() -> list[dict]:
    """Ziele für die Oberfläche — OHNE Klartext-Passwort, nur mit dem Merkmal,
    ob eines gesetzt ist. Sortiert nach Ziel-ID (stabile Anzeige)."""
    pw = settings_store.get("RELAY_TARGET_PW")
    pw = pw if isinstance(pw, dict) else {}
    out = []
    for zid, t in sorted(ziele().items()):
        out.append({"id": zid, "host": t.get("host", ""),
                    "port": int(t.get("port") or 25),
                    "starttls": bool(t.get("starttls", True)),
                    "tls_pruefen": bool(t.get("tls_pruefen", True)),
                    "tls_uebernommen": bool(t.get("tls_uebernommen")),
                    "user": t.get("user", ""),
                    "hat_passwort": bool(pw.get(zid))})
    return out


def routen() -> dict:
    """Domäne→Ziel-Zuordnung für die Oberfläche (Kopie)."""
    return dict(_routen())


def setze_ziel(ziel_id: str, host: str, port: int, starttls: bool,
               user: str = "", passwort: str | None = None,
               tls_pruefen: bool = True) -> None:
    """Ein Ziel anlegen oder ändern.

    `passwort=None` lässt ein vorhandenes Passwort unverändert (leeres Feld in
    der Oberfläche = „nicht anfassen"); ein leerer String löscht es. Der
    Klartext bleibt getrennt in RELAY_TARGET_PW (Geheimnis, maskiert).
    """
    ziel_id = (ziel_id or "").strip().lower()
    if not _ID_MUSTER.match(ziel_id):
        raise ValueError("Ziel-Kürzel: a–z, 0–9, _ und -, mit Buchstabe/Ziffer beginnend")
    if ziel_id in (EXO, DIREKT):
        raise ValueError(f"{ziel_id!r} ist ein eingebautes Ziel und kann nicht angelegt werden")
    host = (host or "").strip()
    if not host:
        raise ValueError("Host darf nicht leer sein")
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise ValueError("Port muss eine Zahl sein")
    if not (1 <= port <= 65535):
        raise ValueError("Port muss zwischen 1 und 65535 liegen")

    z = dict(ziele())
    # Gespeichert = bewusst gewählt: `tls_uebernommen` (aus der Migration auf
    # Schema 7) entfällt damit.
    z[ziel_id] = {"host": host, "port": port, "starttls": bool(starttls),
                  "tls_pruefen": bool(tls_pruefen), "user": (user or "").strip()}
    aktualisierung: dict = {"RELAY_TARGETS": z}
    if passwort is not None:
        pw = settings_store.get("RELAY_TARGET_PW")
        pw = dict(pw) if isinstance(pw, dict) else {}
        if passwort:
            pw[ziel_id] = passwort
        else:
            pw.pop(ziel_id, None)
        aktualisierung["RELAY_TARGET_PW"] = pw
    settings_store.update(aktualisierung)


def loesche_ziel(ziel_id: str) -> bool:
    """Ein Ziel entfernen — samt Passwort UND aller Domänen- und Tenant-Routen, die darauf zeigten
    (sonst zeigten sie ins Leere und fielen still auf EXO zurück)."""
    ziel_id = (ziel_id or "").strip().lower()
    z = dict(ziele())
    if ziel_id not in z:
        return False
    del z[ziel_id]
    pw = settings_store.get("RELAY_TARGET_PW")
    pw = dict(pw) if isinstance(pw, dict) else {}
    pw.pop(ziel_id, None)
    tr = {t: zid for t, zid in _tenant_routen().items() if zid != ziel_id}
    aenderung = {"RELAY_TARGETS": z, "RELAY_TARGET_PW": pw, "TENANT_ROUTES": tr,
                 **routing_kern.ohne_ziel(ziel_id)}
    settings_store.update(aenderung)
    return True


def setze_route(domain: str, ziel_id: str) -> None:
    """Eine Domäne einem Ziel zuordnen. `ziel_id` leer entfernt die Route;
    'exo' schickt die Domäne ausdrücklich über Exchange Online (Vorrang vor der
    Route für externe Empfänger)."""
    routing_kern.setze_route(domain, ziel_id, _waehlbar)


def tenant_routen() -> dict:
    """Tenant→Ziel-Zuordnung für die Oberfläche (Kopie)."""
    return dict(_tenant_routen())


def setze_tenant_route(tenant_id: str, ziel_id: str) -> None:
    """Post eines fremden Tenants an ein Ziel weiterreichen. `ziel_id` leer
    entfernt die Route (Post des Tenants wird dann wieder abgewiesen).

    Der eigene Tenant ist ausgeschlossen: seine Post wird hier verarbeitet, eine
    Route darauf leitete den gesamten eigenen Mailfluss am Gateway vorbei.
    """
    tenant_id = (tenant_id or "").strip().lower()
    if not _GUID_MUSTER.match(tenant_id):
        raise ValueError("Bitte die Tenant-ID als GUID angeben "
                         "(xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx)")
    import config
    eigen = (config.TENANT_ID or settings_store.get("TENANT_ID") or "").strip().lower()
    ziel_id = (ziel_id or "").strip().lower()
    if ziel_id and tenant_id == eigen:
        raise ValueError("Das ist der eigene Tenant — dessen Post verarbeitet "
                         "dieses Gateway selbst")
    r = dict(_tenant_routen())
    if not ziel_id or ziel_id == EXO:
        r.pop(tenant_id, None)
    else:
        if not _waehlbar(ziel_id):
            raise ValueError(f"Ziel {ziel_id!r} gibt es nicht")
        r[tenant_id] = ziel_id
    settings_store.update({"TENANT_ROUTES": r})
