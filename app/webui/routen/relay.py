"""Routen des SMTP-Relays — Geräteliste, Lernmodus, Abweisungen.

Aufbau wie die übrigen Routenmodule, Muster siehe `addin.py`.

⚠️ ALLES HIER HÄNGT AN `_require_admin`, und das ist keine Formalie: Wer hier
schreibt, entscheidet, welche Geräte Post ins Unternehmen einliefern dürfen.
Die Bearbeiter-Rolle darf ausdrücklich nur Signaturen und Vorlagen (siehe
`EDITOR_DARF` in `tests/test_wachen.py`) — ein Relay gehört nicht dazu.

⚠️ ZUR ARBEITSTEILUNG MIT `settings_store`
Der Lernmodus steht in den Einstellungen (`SMTP_RELAY_LERN_*`), die Geräte in
einer eigenen Datenbank (`relay_hosts`). Das ist Absicht: Die Geräteliste wächst
mit dem Betrieb, führt Zähler und gehört nicht in eine Datei, die bei jeder
Änderung vollständig neu geschrieben wird.
"""
from __future__ import annotations

import asyncio

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse

import aenderungsprotokoll
import aussenadresse
import coexistence
import config
import dkim_signatur
import direktversand
import domain_routing
import exo_mailusers
import relay_hosts
import settings_store
import smtp_relay

from webui.deps import templates, log, _gateway_name, _require_admin

router = APIRouter()


def _zustand() -> dict:
    """Was die Oberfläche über den Lernmodus wissen muss."""
    bis = smtp_relay.lernmodus_bis()
    return {
        "aktiv": bis is not None,
        "bis": bis.strftime("%Y-%m-%dT%H:%M:%SZ") if bis else "",
        "rest_sek": max(0, int((bis - datetime.now(timezone.utc)).total_seconds()))
                    if bis else 0,
        "bereiche": settings_store.get("SMTP_RELAY_LERN_NETZE") or [],
        "extern_vorgabe": bool(settings_store.get("SMTP_RELAY_EXTERN_VORGABE")),
        "max_minuten": smtp_relay.MAX_LERNDAUER_MIN,
        "standard_minuten": smtp_relay.STANDARD_LERNDAUER_MIN,
    }


@router.get("/relay", response_class=HTMLResponse)
async def relay_page(request: Request, user: str = Depends(_require_admin)):
    return templates.TemplateResponse(
        request=request, name="relay.html",
        context={"active": "relay", "gateway_name": _gateway_name(),
                 "s": settings_store.public_view(),
                 "aussenname": aussenadresse.ehlo_hostname() or "", "tls_da": Path(config.SMTP_TLS_CERT).exists(),
                 "fenster": list(relay_hosts.FENSTER)},
    )


@router.get("/api/relay/liste")
async def api_relay_liste(namen: int = 0, user: str = Depends(_require_admin)):
    """Geräte, Abweisungen und der Zustand des Lernmodus in einem Aufruf.

    `namen=1` löst vorher fehlende Rückwärtsauflösungen auf. Getrennt, weil das
    auf einen Namensdienst wartet — die Übersicht soll auch dann sofort
    erscheinen, wenn im Netz gerade kein DNS antwortet.
    """
    if namen:
        relay_hosts.namen_nachtragen()
    return JSONResponse({
        "ok": True,
        "geraete": relay_hosts.liste(),
        "abgewiesen": relay_hosts.abgewiesene(),
        "fenster": list(relay_hosts.FENSTER),
        "lernmodus": _zustand(),
        "relay_an": bool(settings_store.get("SMTP_RELAY_ENABLED")),
        "modus": (settings_store.get("REINJECT_MODE") or "smtp").strip(),
        "submission_an": bool(settings_store.get("SUBMISSION_ENABLED")),
        "identitaeten": _identitaeten_liste(),
        "ziele": domain_routing.oeffentliche_ziele(),
        "routen": domain_routing.routen(),
        "tenant_routen": domain_routing.tenant_routen(),
        "extern_route": domain_routing.extern_ziel(),
        "direkt": direktversand.einstellungen(),
        "direkt_status": await asyncio.to_thread(direktversand.status),
        "dkim": dkim_signatur.liste(),
        "per_recipient": settings_store.get("PER_RECIPIENT_ROUTING") is True,
        "mailuser": exo_mailusers.stand(),
        "coex": coexistence.ansicht(_gateway_name()),
        "coex_stats": _routing_statistik(),
    })


@router.post("/api/relay/mailuser-sync")
async def api_relay_mailuser_sync(user: str = Depends(_require_admin)):
    """Onprem-MailUser jetzt bei EXO abgleichen (Get-MailUser). Blockierend
    (~Sekunden) → in einen Thread ausgelagert. Ersetzt die maßgebliche Liste
    NUR bei Erfolg; sonst bleibt die bestehende unangetastet."""
    import asyncio
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = await asyncio.to_thread(exo_mailusers.refresh_and_store, now_iso)
    log.info("Onprem-MailUser-Abgleich durch %s: ok=%s count=%s",
             user, r.get("ok"), r.get("count"))
    return JSONResponse(r)


def _routing_statistik() -> dict:
    import relay_stats
    return relay_stats.routing_statistik(30)


@router.get("/api/relay/routing-ereignisse")
async def api_relay_routing_ereignisse(ziel: str = "", fehler: int = 0,
                                       user: str = Depends(_require_admin)):
    """Einzelvorgänge hinter den Zahlen „Mails“/„Fehler“ der Routing-Tabelle."""
    import relay_stats
    return JSONResponse({"ok": True, **relay_stats.routing_ereignisse(ziel, bool(fehler), 30)})


def _identitaeten_liste() -> list:
    import sende_identitaeten
    import relay_stats
    liste = sende_identitaeten.liste()
    # „Zuletzt aktiv" + Sendezähler (heute/30 Tage) aus den Identitäts-
    # Tagesaggregaten anreichern (Login = Schlüssel).
    aktiv = relay_stats.letzte_aktivitaet()
    zaehler = relay_stats.identitaet_zaehler(30)
    # Signatur je Identität: die Shared Mailbox der Identität wird wie
    # ein normales Postfach signiert — `signatur_aktiv` sagt, ob ihre Adresse in
    # MAILBOX_CONFIG mit `sig` steht. Konfiguriert wird das in „Postfächer".
    import mailbox_match
    cfg = settings_store.get("MAILBOX_CONFIG") or {}
    for i in liste:
        login = (i.get("login") or "").lower()
        i["zuletzt"] = aktiv.get(login, "")
        z = zaehler.get(login) or {}
        i["heute"] = z.get("heute", 0)
        i["dreissig"] = z.get("zeitraum", 0)
        adr = (i.get("adresse") or "").lower()
        i["signatur_aktiv"] = bool(adr and mailbox_match.match_sender(cfg, adr).get("sig"))
    return liste


@router.post("/api/relay/identitaet")
async def api_relay_identitaet(request: Request, user: str = Depends(_require_admin)):
    """Sende-Identität anlegen (ohne `id`) oder ändern (mit `id`).

    Beim Ändern bleibt ein leeres Passwortfeld ohne Wirkung — so lässt sich Name
    oder Absender ändern, ohne das Passwort neu zu setzen (Geheimnis-Regel: nie
    den Hash zurück in die Oberfläche geben, das Feld bleibt leer).
    """
    import sende_identitaeten
    daten = await request.json()
    id_ = (daten.get("id") or "").strip()
    vorher = {i["id"]: i for i in sende_identitaeten.liste()}
    try:
        if id_:
            ok = sende_identitaeten.aktualisieren(
                id_,
                name=daten.get("name"),
                absender=daten.get("absender"),
                aktiv=daten.get("aktiv"),
                passwort=(daten.get("passwort") or None),
                extern=daten.get("extern"),
                kontingent=daten.get("kontingent"),
                tls_erforderlich=daten.get("tls_erforderlich"),
            )
            if not ok:
                return JSONResponse({"ok": False, "error": "Identität nicht gefunden."},
                                    status_code=404)
            log.info("Sende-Identität %s durch %s geändert", id_, user)
            jetzt = {i["id"]: i for i in sende_identitaeten.liste()}
            aenderungsprotokoll.werte("SMTP-Relay", "Sende-Identität", {id_: vorher.get(id_)}, {id_: jetzt.get(id_)})
            if daten.get("passwort"):
                aenderungsprotokoll.merke("SMTP-Relay", "Kennwort der Sende-Identität", id_, alt="x", neu="y", geheim=True)
            return JSONResponse({"ok": True})
        domaene = (daten.get("domaene") or "").strip().lower().lstrip("@")
        rec = sende_identitaeten.anlegen(
            name=daten.get("name") or "",
            login=daten.get("login") or "",
            passwort=daten.get("passwort") or "",
            domaene=domaene,
            extern=bool(daten.get("extern")),
            tls_erforderlich=daten.get("tls_erforderlich", True) is not False,
        )
        log.info("Sende-Identität %s (%s) durch %s angelegt",
                 rec["id"], rec["login"], user)
        # Gewählte Domäne als Vorauswahl für die nächste Identität merken.
        if domaene:
            try:
                settings_store.update({"RELAY_IDENT_DEFAULT_DOMAIN": domaene})
            except Exception:               # noqa: BLE001 — Vorauswahl ist nicht kritisch
                pass
        # Shared Mailbox anlegen (verwaltetes-Identitäten-Modell): die abgeleitete
        # Adresse ist zugleich Absender-Pin und Antwort-Postfach. Idempotent; läuft
        # als EXO PowerShell (~30–60 s) in einem Thread, damit der Event-Loop frei
        # bleibt. Schlägt es fehl (z. B. fehlende Rechte), bleibt die Identität
        # bestehen — der Aufrufer sieht das Ergebnis und kann es erneut anstoßen.
        mailbox = None
        scope = None
        if rec.get("adresse"):
            import setup_wizard
            import asyncio
            import config
            mailbox = await asyncio.to_thread(
                setup_wizard.run_create_shared_mailbox,
                rec["login"], rec["name"], rec["adresse"])
            # Neue Shared Mailbox in den App-Sende-Umfang aufnehmen, damit Graph
            # „als" sie senden darf (ApplicationAccessPolicy — sonst RAOP-403).
            # No-op, solange APP_ACCESS_POLICY_ENABLED aus ist. ⚠️ Die EXO-Policy
            # propagiert wie der DG erst nach einigen Minuten — der erste Graph-Send
            # greift entsprechend verzögert.
            if mailbox and mailbox.get("ok"):
                # Postfach-Cache verwerfen, damit die neue Shared Mailbox unter
                # „Postfächer" ohne die 1h-Cache-Wartezeit erscheint (sobald EXO sie
                # propagiert hat).
                try:
                    import exo_mailboxes
                    exo_mailboxes.invalidate_cache()
                except Exception:               # noqa: BLE001
                    pass
                app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
                tenant = settings_store.get("TENANT_DOMAIN") or ""
                if app_id and tenant:
                    scope = await asyncio.to_thread(
                        setup_wizard.run_app_access_policy_sync, app_id, tenant)
        return JSONResponse({"ok": True, "identitaet": rec,
                             "mailbox": mailbox, "scope": scope})
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


@router.post("/api/relay/identitaet/loeschen")
async def api_relay_identitaet_loeschen(request: Request,
                                        user: str = Depends(_require_admin)):
    import sende_identitaeten
    daten = await request.json()
    id_ = (daten.get("id") or "").strip()
    weg = sende_identitaeten.entfernen(id_)
    if weg:
        log.info("Sende-Identität %s durch %s entfernt", id_, user)
    return JSONResponse({"ok": weg})


@router.post("/api/relay/ziel")
async def api_relay_ziel(request: Request, user: str = Depends(_require_admin)):
    """Weiterleitungsziel anlegen oder ändern.

    Ein leeres Passwortfeld lässt ein vorhandenes Passwort unverändert (wie bei
    den Sende-Identitäten): so lassen sich Host/Port/Login ändern, ohne das
    Passwort neu einzutippen. Der Klartext wird nie zurückgegeben.
    """
    daten = await request.json()
    try:
        domain_routing.setze_ziel(
            ziel_id=daten.get("id") or "",
            host=daten.get("host") or "",
            port=daten.get("port") or 25,
            starttls=bool(daten.get("starttls", True)),
            tls_pruefen=bool(daten.get("tls_pruefen", True)),
            user=daten.get("user") or "",
            passwort=(daten.get("passwort") or None),
        )
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    log.info("Routing-Ziel %s durch %s gespeichert",
             (daten.get("id") or "").strip().lower(), user)
    return JSONResponse({"ok": True})


@router.post("/api/relay/ziel/loeschen")
async def api_relay_ziel_loeschen(request: Request,
                                  user: str = Depends(_require_admin)):
    daten = await request.json()
    id_ = (daten.get("id") or "").strip().lower()
    weg = domain_routing.loesche_ziel(id_)
    if weg:
        log.info("Routing-Ziel %s durch %s entfernt (samt zugehöriger Routen)",
                 id_, user)
    return JSONResponse({"ok": weg})


@router.post("/api/relay/route")
async def api_relay_route(request: Request, user: str = Depends(_require_admin)):
    """Eine Empfängerdomäne einem Ziel zuordnen. Ziel leer entfernt die Route;
    'exo' schickt die Domäne ausdrücklich über Exchange Online."""
    daten = await request.json()
    try:
        domain_routing.setze_route(daten.get("domain") or "", daten.get("ziel") or "")
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    log.info("Domänen-Route %s→%s durch %s gesetzt",
             (daten.get("domain") or "").strip().lower(),
             (daten.get("ziel") or "—").strip().lower(), user)
    return JSONResponse({"ok": True})


@router.post("/api/relay/tenant-route")
async def api_relay_tenant_route(request: Request, user: str = Depends(_require_admin)):
    """Post eines fremden Tenants an ein Ziel weiterreichen. Ziel leer entfernt
    die Route (Post des Tenants wird wieder abgewiesen)."""
    daten = await request.json()
    try:
        domain_routing.setze_tenant_route(daten.get("tenant") or "", daten.get("ziel") or "")
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    log.info("Tenant-Route %s→%s durch %s gesetzt",
             (daten.get("tenant") or "").strip().lower(),
             (daten.get("ziel") or "—").strip().lower(), user)
    return JSONResponse({"ok": True})


@router.post("/api/relay/extern-route")
async def api_relay_extern_route(request: Request, user: str = Depends(_require_admin)):
    """Ziel für alle Empfänger außerhalb der Tenant-Domänen ("" = Exchange Online)."""
    daten = await request.json()
    try:
        domain_routing.setze_extern_route(daten.get("ziel") or "")
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    log.info("Route für externe Empfänger → %s durch %s gesetzt",
             (daten.get("ziel") or "exo").strip().lower(), user)
    return JSONResponse({"ok": True})


@router.post("/api/relay/coex")
async def api_relay_coex(request: Request, user: str = Depends(_require_admin)):
    """Parameter des on-prem-Koexistenz-Connectors speichern und das Auf-/Abbau-
    Skript zurückgeben. Das Gateway führt on-prem NICHTS aus — es erzeugt nur das
    Skript zum Kopieren (siehe coexistence.py)."""
    daten = await request.json()
    try:
        coex = coexistence.speichern(
            gateway_name=daten.get("gateway_name") or "",
            source_ip=daten.get("source_ip") or "",
            servers=daten.get("servers") or [],
        )
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    log.info("Koexistenz-Connector-Parameter durch %s gespeichert (Quell-IP %s)",
             user, coex.get("source_ip"))
    return JSONResponse({"ok": True, "coex": coex})


@router.get("/api/relay/domaenen")
async def api_relay_domaenen(refresh: bool = False,
                            user: str = Depends(_require_admin)):
    """Autoritative Tenant-Domänen für das Sende-Identitäten-Dropdown + Vorauswahl.

    Die Vorauswahl (`standard`) ist die zuletzt gewählte Domäne
    (`RELAY_IDENT_DEFAULT_DOMAIN`), sonst die erste autoritative Domäne, die NICHT
    `*.onmicrosoft.com` ist (die EXO-Default-Domäne ist unschön als Absender),
    sonst die erste überhaupt. Der EXO-Abruf ist langsam (~30–60 s) und gecacht;
    `?refresh=1` erzwingt einen frischen Abruf.
    """
    import setup_wizard
    import asyncio
    res = await asyncio.to_thread(setup_wizard.list_accepted_domains, bool(refresh))
    domaenen = res.get("domaenen", []) if res.get("ok") else []
    gewaehlt = (settings_store.get("RELAY_IDENT_DEFAULT_DOMAIN") or "").strip().lower()
    if gewaehlt in domaenen:
        standard = gewaehlt
    else:
        nicht_ms = [d for d in domaenen if not d.lower().endswith(".onmicrosoft.com")]
        standard = (nicht_ms or domaenen or [""])[0]
    return JSONResponse({"ok": res.get("ok", False), "domaenen": domaenen,
                         "standard": standard, "error": res.get("error", "")})


@router.get("/api/relay/stats")
async def api_relay_stats(tage: int = 30, user: str = Depends(_require_admin)):
    """Relay-Kennzahlen über einen Zeitraum (1/7/30/90/360 Tage): Kacheln und Ranglisten für die Übersicht
    (_relay_statistik.html), je Gerät und Login TLS/Klartext, intern/extern und abgelehnt für die Relay-Seite."""
    import relay_stats
    tage = tage if tage in (1, 7, 30, 90, 360) else 30
    empfang = relay_stats.empfang(tage)
    return JSONResponse({"ok": True, **relay_stats.statistik(tage), "kacheln": relay_stats.kacheln(tage, empfang),
                         "empfang": empfang,
                         "erfasst_hinweis": relay_stats.erfasst_hinweis(tage, empfang["erfasst_seit"])})


def _geraet_fuers_protokoll(ip: str) -> dict | None:
    """Was ein Mensch am Gerät einstellt, ohne Zähler und Zeitpunkte aus dem Mailfluss."""
    h = relay_hosts.host(ip)
    return {k: h.get(k) for k in ("dns", "kommentar", "ansprechpartner", "extern", "gesperrt", "gateway")} if h else None


@router.post("/api/relay/geraet")
async def api_relay_geraet(request: Request, user: str = Depends(_require_admin)):
    """Gerät anlegen oder ändern.

    Nur übergebene Felder werden geschrieben — wer den Kommentar ändert, darf
    dabei nicht die Sperre aufheben (siehe `relay_hosts.speichern`).
    """
    daten = await request.json()
    ip = (daten.get("ip") or "").strip()
    if not ip:
        return JSONResponse({"ok": False, "error": "Keine Adresse angegeben."},
                            status_code=400)
    import ipaddress
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return JSONResponse(
            {"ok": False, "error": f"{ip!r} ist keine gültige IP-Adresse."},
            status_code=400)

    if daten.get("neu") is True and relay_hosts.host(ip):
        return JSONResponse({"ok": False, "error": f"{ip} ist schon eingetragen. Ändere den Eintrag in der Liste."}, status_code=409)
    if daten.get("bestehend") is True and not relay_hosts.host(ip):
        return JSONResponse({"ok": False, "error": f"{ip} steht nicht mehr in der Liste. Lade die Seite neu."}, status_code=409)

    felder = {k: daten[k] for k in
              ("dns", "kommentar", "ansprechpartner", "extern", "gesperrt",
               "gateway")
              if k in daten}
    vorher = _geraet_fuers_protokoll(ip)
    relay_hosts.speichern(ip, **felder)
    aenderungsprotokoll.werte("SMTP-Relay", "Gerät", {ip: vorher}, {ip: _geraet_fuers_protokoll(ip)})
    # Ein übernommenes Gerät hat in der Abweisungsliste nichts mehr verloren.
    relay_hosts.vergiss_abweisung(ip)
    log.info("SMTP-Relay: Gerät %s durch %s gespeichert (%s)",
             ip, user, ", ".join(felder) or "nur angelegt")
    return JSONResponse({"ok": True, "geraet": relay_hosts.host(ip)})


@router.post("/api/relay/geraet/loeschen")
async def api_relay_geraet_loeschen(request: Request,
                                    user: str = Depends(_require_admin)):
    daten = await request.json()
    ip = (daten.get("ip") or "").strip()
    weg = relay_hosts.entfernen(ip)
    if weg:
        log.info("SMTP-Relay: Gerät %s durch %s entfernt", ip, user)
    return JSONResponse({"ok": weg})


def _bereich_fehler(text: str) -> str:
    """Warum dieser Lernbereich nicht geht, sonst "". Höchstens so groß wie /8: Darüber wäre es das halbe Internet."""
    import ipaddress
    try:
        if "-" in text:
            a, b = (ipaddress.ip_address(t.strip()) for t in text.split("-", 1))
            netze = list(ipaddress.summarize_address_range(a, b))
        else:
            netze = [ipaddress.ip_network(text, strict=False)]
    except (ValueError, TypeError):
        return f"„{text}“ ist weder ein Netz noch eine Spanne. Erwartet wird zum Beispiel 192.0.2.0/24 oder 198.51.100.10-198.51.100.20."
    if any(n.prefixlen < (8 if n.version == 4 else 32) for n in netze):
        return f"„{text}“ ist zu groß. Gib nur die Netze an, in denen deine Geräte stehen, höchstens so groß wie /8."
    return ""


@router.post("/api/relay/lernmodus")
async def api_relay_lernmodus(request: Request,
                              user: str = Depends(_require_admin)):
    """Lernmodus starten oder beenden.

    ⚠️ Die Höchstdauer wird hier UND in `smtp_relay.lernmodus_bis()` geprüft.
    Doppelt, weil beide Stellen verschiedene Wege absichern: hier gegen einen
    Aufruf an der Oberfläche vorbei, dort gegen einen Wert, der aus einer
    Sicherung oder von Hand in die Konfigurationsdatei gelangt.
    """
    daten = await request.json()

    if not daten.get("start"):
        settings_store.update({"SMTP_RELAY_LERN_BIS": ""})
        log.info("SMTP-Relay: Lernmodus durch %s beendet", user)
        return JSONResponse({"ok": True, "lernmodus": _zustand()})

    bereiche = [str(b).strip() for b in (daten.get("bereiche") or []) if str(b).strip()]
    if not bereiche:
        return JSONResponse(
            {"ok": False, "error": "Bereich erforderlich — bitte ein Netz "
                                   "oder eine Spanne angeben."},
            status_code=400)

    for b in bereiche:
        if fehler := _bereich_fehler(b):
            return JSONResponse({"ok": False, "error": fehler}, status_code=400)
    try:
        minuten = int(daten.get("minuten", smtp_relay.STANDARD_LERNDAUER_MIN))
    except (TypeError, ValueError):
        minuten = 0
    if not 1 <= minuten <= smtp_relay.MAX_LERNDAUER_MIN:
        return JSONResponse({"ok": False, "error": f"Minuten: eine Zahl von 1 bis {smtp_relay.MAX_LERNDAUER_MIN}."},
                            status_code=400)

    settings_store.update({
        "SMTP_RELAY_LERN_NETZE": bereiche,
        "SMTP_RELAY_EXTERN_VORGABE": bool(daten.get("extern_vorgabe")),
        "SMTP_RELAY_LERN_BIS": (datetime.now(timezone.utc)
                                + timedelta(minutes=minuten)).isoformat(),
    })
    # ⚠️ Die Rückmeldung kommt aus `_zustand()`, also aus derselben Quelle, die
    # auch der Mailpfad liest — nicht aus den soeben gesendeten Werten. Ein
    # Bereich, den das Gateway nicht versteht, würde sonst als angenommen
    # gemeldet und wirkte doch nicht.
    zustand = _zustand()
    verstanden = len(smtp_relay._lernbereiche())
    log.info("SMTP-Relay: Lernmodus durch %s gestartet, %d Minuten, "
             "%d von %d Bereichen verstanden",
             user, minuten, verstanden, len(bereiche))
    return JSONResponse({"ok": True, "lernmodus": zustand,
                         "verstanden": verstanden, "eingetragen": len(bereiche)})


@router.post("/api/relay/abweisungen/leeren")
async def api_relay_abweisungen_leeren(user: str = Depends(_require_admin)):
    n = relay_hosts.abweisungen_leeren()
    log.info("SMTP-Relay: %d Abweisungen durch %s geleert", n, user)
    return JSONResponse({"ok": True, "geloescht": n})
