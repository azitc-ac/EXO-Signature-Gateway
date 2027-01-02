"""Routen der Einstellungen — Seiten und Speichern.

Aufbau wie die übrigen Routen-Module (Muster `addin.py`).

⚠️ ZUM PFADFILTER: `/settings/smime` gehört HIERHER, nicht ins S/MIME-Modul.
Der Filter dort greift auf `/smime`, `/smime/…` und `/api/smime…` — die
Einstellungsseite für S/MIME faellt also korrekt heraus und liegt bei den
uebrigen Einstellungsseiten, wo sie hingehoert. Ein schlichtes `"smime" in
pfad` wuerde sie auseinanderreissen.

⚠️ `settings_store.public_view()`, NIEMALS `get_all()`
------------------------------------------------------
Die Seiten geben den Einstellungsstand an eine Vorlage. `public_view()`
maskiert dabei die als geheim deklarierten Schluessel (`SECRET_KEYS`);
`get_all()` gaebe sie im Klartext ins HTML. Geheimnisfelder bekommen im
Formular ausserdem `placeholder` statt `value` — kaeme die Maskierung
zurueck, wuerde sie das echte Kennwort ueberschreiben.

ZUM SPEICHERN
-------------
`POST /settings` (`settings_save`) ist der EINE allgemeine Schreibweg — für
das Formular wie für einzelne Felder (`savePartial()` in common.js). Er
verlangt die Verwaltungsrolle; `tests/test_wachen.py` führt ihn namentlich
unter den besonders folgenreichen Adressen. Einen zweiten Schreibweg gibt es
nicht.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

import exo_mailboxes
import graph_client
import gruppen
import settings_store
import signature_engine

from webui.deps import (
    templates, log, _gateway_name, _check_auth, _require_admin,
)

router = APIRouter()
GRUPPENNAME_MAX = 80


def _loop_header_konsequenzen(clean: dict) -> None:
    """Ändert sich `LOOP_HEADER`, läuft die EXO-Transportregel hinterher.

    Die Regeln prüfen den Header-Namen, den der letzte Setup-Lauf geschrieben
    hat; ändert man das Setting, setzt das Gateway auf dem Graph-/SMTP-Weg zwar
    den neuen Namen, die Regeln nehmen aber weiter den alten aus — Loop-Ausnahme
    greift nicht mehr. Wir markieren die betroffenen Setup-Schritte deshalb als
    offen (Connector UND S/MIME-Regeln, beide prüfen den Header), damit Wizard
    und Abnahme zum Neu-Ausführen auffordern, statt Gateway und Regeln still
    auseinanderlaufen zu lassen."""
    if "LOOP_HEADER" not in clean:
        return
    neu = (clean.get("LOOP_HEADER") or "").strip() or "X-Sig-Applied"
    alt = (settings_store.get("LOOP_HEADER") or "").strip() or "X-Sig-Applied"
    if neu == alt:
        return
    offen = {}
    if settings_store.get("EXO_CONNECTOR_CREATED"):
        offen["EXO_CONNECTOR_CREATED"] = False
    if settings_store.get("SMIME_RULES_CREATED"):
        offen["SMIME_RULES_CREATED"] = False
    if offen:
        settings_store.update(offen)
        log.warning(
            "LOOP_HEADER %r→%r: %s auf offen gesetzt — die betroffenen "
            "Transportregeln müssen neu geschrieben werden.",
            alt, neu, ", ".join(sorted(offen)))


@router.get("/api/settings/template-policies")
async def api_get_template_policies(_=Depends(_require_admin)):
    return JSONResponse(settings_store.get("TEMPLATE_POLICIES") or {"sig": "default"})


@router.get("/api/settings/internal-groups")
async def api_get_internal_groups(_=Depends(_require_admin)):
    # Inklusive der berechneten Gruppe „Alle Postfächer" (gruppen.py) — die
    # Oberfläche zeigt sie schreibgeschützt.
    return JSONResponse(gruppen.interne_gruppen())


@router.post("/api/settings/internal-groups/save")
async def api_save_internal_groups(request: Request, user=Depends(_require_admin)):
    import dynamische_gruppen as _dg
    data = await request.json()
    groups = data.get("groups")
    if not isinstance(groups, dict):
        raise HTTPException(400, "groups must be a dict")
    # Berechnete Gruppen („Alle Postfächer") nie persistieren — ihre Mitglieder
    # entstehen bei jedem Zugriff neu. Ihre Variablen dürfen aber gespeichert werden.
    alle_namen = set(groups) | {gruppen.ALLE}
    groups = gruppen.nur_gespeicherte(groups)
    zu_lang = next((n for n in groups if len(n) > GRUPPENNAME_MAX), None)
    if zu_lang:
        raise HTTPException(400, f"Der Gruppenname „{zu_lang[:40]}…“ ist zu lang (höchstens {GRUPPENNAME_MAX} Zeichen).")
    # Dynamische Gruppen: Definition je Name prüfen (400 bei unbekanntem Feld/
    # Vergleich, Tiefe > 2 …). Fehlt „dynamic“ ganz, bleiben die bisherigen
    # Definitionen der weiter bestehenden Gruppen — ein älterer Aufrufer löscht
    # so keine Regel.
    dyn_roh = data.get("dynamic")
    if dyn_roh is None:
        dyn_roh = {n: d for n, d in (settings_store.get("DYNAMIC_GROUPS") or {}).items()
                   if n in groups}
    if not isinstance(dyn_roh, dict):
        raise HTTPException(400, "dynamic must be a dict")
    dyn: dict = {}
    for name, definition in dyn_roh.items():
        if name not in groups:
            continue                     # verwaist oder „Alle Postfächer“ — nicht dynamisch
        try:
            dyn[name] = _dg.definition_pruefen(definition)
        except _dg.RegelFehler as exc:
            raise HTTPException(400, f"Gruppe „{name}“: {exc}")
    for name in dyn:
        groups[name] = []                # Mitglieder werden berechnet; Eintrag hält die Reihenfolge
    vorher = settings_store.get("DYNAMIC_GROUPS") or {}
    aenderung: dict = {"INTERNAL_GROUPS": groups, "DYNAMIC_GROUPS": dyn}
    # Gruppen-Variablen (optional) im selben Speichervorgang: {Gruppe: {var: wert}}.
    # Nur Gruppen behalten, die es auch gibt — sonst bleiben Werte verwaister
    # Gruppen ewig liegen.
    group_vars = data.get("group_vars")
    if isinstance(group_vars, dict):
        aenderung["GROUP_VARS"] = {g: v for g, v in group_vars.items()
                                   if g in alle_namen and isinstance(v, dict) and v}
    if dyn != vorher:
        wer = user if isinstance(user, str) else "Verwaltung"
        _dg.grund_vormerken(f"Regel gespeichert von {wer}")
    # Umbenannte Gruppen: Regeln, Kampagnen, Fenster des Ausfallschutzes und Freigaben nennen sie beim Namen.
    # In EINEM Speichervorgang, sonst gälte dazwischen die Vorgabe für alle.
    karte = {a: n for a, n in (data.get("umbenannt") or {}).items() if isinstance(n, str) and n in groups and a != n} \
        if isinstance(data.get("umbenannt"), dict) else {}
    if karte:
        aenderung.update(gruppen.umbenannt_nachziehen(karte))
        log.info("Gruppen umbenannt: %s", ", ".join(f"{a} → {n}" for a, n in karte.items()))
    vorlagenwahl = gruppen.freigabe_bereinigt(groups, karte)
    if vorlagenwahl != (settings_store.get("SELF_TEMPLATE_GROUPS") or []):
        aenderung["SELF_TEMPLATE_GROUPS"] = vorlagenwahl
        log.info("Self-Service: Freigabe der Vorlagenwahl gilt jetzt für: %s", ", ".join(vorlagenwahl) or "keine Gruppe")
    settings_store.update(aenderung)
    # Gleich neu rechnen: Änderungen der Mitglieder stehen sofort im Audit, mit
    # dem Grund von oben — nicht erst bei der nächsten Mail.
    gruppen.interne_gruppen()
    return JSONResponse({"ok": True, "regeln_geaendert": "CUSTOM_POLICIES" in aenderung, "vorlagenwahl": vorlagenwahl})


@router.get("/api/gruppen/dynamisch")
async def api_dynamische_gruppen(_=Depends(_require_admin)):
    """Definitionen der dynamischen Gruppen und Stand des Entra-Schnappschusses."""
    import dynamische_gruppen as _dg
    namen = gruppen.dynamische_namen()
    dyn = settings_store.get("DYNAMIC_GROUPS") or {}
    # Mitglieder, deren Postfach nicht mehr aktiviert ist: Adresse aus der Exchange-Liste ("" = dort auch nicht mehr).
    mc = settings_store.get("MAILBOX_CONFIG") or {}
    weg = {k for m in gruppen.interne_gruppen().values() for k in m if k not in mc}
    return JSONResponse({"ok": True, "definitionen": {n: dyn[n] for n in namen}, "status": _dg.status(),
                         "nicht_aktiviert": {k: k if "@" in k else (exo_mailboxes.eintrag_per_guid(k) or {}).get("primary", "") for k in weg}})


@router.post("/api/gruppen/dynamisch/vorschau")
async def api_dynamische_vorschau(request: Request, _=Depends(_require_admin)):
    """Noch nicht gespeicherte Regel gegen den Schnappschuss auswerten — ändert nichts."""
    import dynamische_gruppen as _dg
    data = await request.json()
    if not isinstance(data, dict):
        raise HTTPException(400, "Objekt erwartet")
    try:
        return JSONResponse(_dg.vorschau(str(data.get("name") or ""), data.get("definition"),
                                         str(data.get("filter") or "")))
    except _dg.RegelFehler as exc:
        raise HTTPException(400, str(exc))


@router.post("/api/gruppen/dynamisch/einlesen")
async def api_dynamische_einlesen(user=Depends(_require_admin)):
    """Knopf „Entra neu einlesen“. Scheitert der Abruf, bleibt der alte Stand."""
    import dynamische_gruppen as _dg
    return JSONResponse(await _dg.einlesen(user if isinstance(user, str) else "Verwaltung"))


@router.get("/api/settings/custom-policies")
async def api_get_custom_policies(_=Depends(_require_admin)):
    # Immer im aktuellen Format — auch wenn eine zurückgespielte Sicherung
    # noch das Altformat trägt (policies.regeln).
    import policies as _pol
    return JSONResponse(_pol.regeln(settings_store.get("CUSTOM_POLICIES") or []))


@router.post("/api/settings/custom-policies/save")
async def api_save_custom_policies(request: Request, _=Depends(_require_admin)):
    """Gruppen-Regeln speichern — normalisiert über `policies.regeln`: nur
    bekannte Slots, Werte als Zeichenkette (`addin` Liste oder "*"), `fest` nur
    für Wahl-Slots, die die Regel auch festlegt. Unbrauchbare Regeln entfallen.
    Die Reihenfolge bleibt (first-match je Slot) — hier wird nichts
    zusammengefasst."""
    import policies as _pol
    data = await request.json()
    roh = data.get("policies") if isinstance(data, dict) else None
    if not isinstance(roh, list):
        raise HTTPException(400, "policies must be a list")
    rg = _pol.regeln(roh)
    if len(rg) != len(roh):
        log.warning("Gruppen-Regeln: %d von %d unbrauchbar, verworfen",
                    len(roh) - len(rg), len(roh))
    settings_store.update({"CUSTOM_POLICIES": rg})
    return JSONResponse({"ok": True, "regeln": rg})


@router.post("/api/settings/sender-mailboxes/refresh")
async def api_refresh_sender_mailboxes(user: str = Depends(_require_admin)):
    import asyncio
    import exo_mailboxes
    try:
        await asyncio.to_thread(exo_mailboxes.list_mailboxes, True)  # force refresh
    except Exception as exc:
        raise HTTPException(500, str(exc))
    return JSONResponse({"ok": True, "mailboxes": await asyncio.to_thread(exo_mailboxes.as_sender_list)})


@router.post("/api/settings/notification-mailbox/create-shared")
async def api_create_notification_shared_mailbox(request: Request, user: str = Depends(_require_admin)):
    import asyncio
    import setup_wizard
    import exo_mailboxes
    try:
        data = await request.json()
    except ValueError:
        data = {}
    result = await asyncio.to_thread(setup_wizard.run_create_notification_mailbox,
                                     str(data.get("name") or ""), str(data.get("adresse") or ""))
    if not result.get("ok"):
        raise HTTPException(500, result.get("output") or "Anlage fehlgeschlagen")
    try:
        await asyncio.to_thread(exo_mailboxes.list_mailboxes, True)
    except Exception:
        pass
    return JSONResponse({"ok": True, "email": result.get("email", ""), "mailboxes": await asyncio.to_thread(exo_mailboxes.as_sender_list)})


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, user: str = Depends(_require_admin)):
    import asyncio
    import meldeadressen
    import exo_mailboxes
    try:
        await asyncio.to_thread(exo_mailboxes.list_mailboxes)
        sender_mailboxes = await asyncio.to_thread(exo_mailboxes.as_sender_list)
    except Exception:
        sender_mailboxes = []
    s = settings_store.public_view()
    import regel_auto_ausnahme
    return templates.TemplateResponse(
        request=request, name="settings.html",
        context={
            "s": s,
            # Der Warndialog beim Umbenennen vergleicht mit dem Namen in Exchange, nicht mit dem gespeicherten.
            "gateway_name_exchange": regel_auto_ausnahme.name_in_exchange()
                                     or s.get("GATEWAY_NAME") or "EXO Signature Gateway",
            "active": "settings",
            "saved": request.query_params.get("saved"),
            "gateway_name": _gateway_name(),
            "melde": {art: meldeadressen.vorschlag(art, _gateway_name()) for art in ("gruppe", "postfach")},
            "sender_mailboxes": sender_mailboxes,
        },
    )


@router.get("/settings/exchange-lokal", response_class=HTMLResponse)
async def exchange_lokal_page(request: Request, user: str = Depends(_require_admin)):
    """Alles für einen Exchange vor Ort. `org` wählt eine weitere Exchange-Organisation."""
    import asyncio
    import ews_bereich
    import ews_organisation
    import owa_signatur
    org = str(request.query_params.get("org") or ews_organisation.ERSTE)
    if org not in ews_organisation.alle():
        org = ews_organisation.ERSTE            # veraltetes Lesezeichen
    with ews_organisation.mit(org):
        bereich = await asyncio.to_thread(ews_bereich.uebersicht)
    s = _einstellungen_der(org)
    return templates.TemplateResponse(
        request=request, name="exchange_lokal.html",
        context={
            "s": s,
            "ews_org": org, "ews_orgs": await asyncio.to_thread(ews_organisation.uebersicht),
            "active": "settings",
            "gateway_name": _gateway_name(),
            "owa_sig": owa_signatur.uebersicht(),
            "ews_bereich": bereich,
            "ews_bereich_befehl": ews_bereich.BESTAND_BEFEHL,
        },
    )


# Deutsche Bezeichnung je Feld aus template_builder.USER_FELDER, wie im Editor (FELD_TEXT in template_editor.html).
VARIABLEN_NAME = {
    "displayName": "Anzeigename", "givenName": "Vorname", "surname": "Nachname", "jobTitle": "Position",
    "department": "Abteilung", "companyName": "Firma", "mail": "E-Mail-Adresse", "phone": "Telefon",
    "mobilePhone": "Mobil", "officeLocation": "Standort", "streetAddress": "Straße",
    "postalCode": "PLZ", "city": "Ort", "state": "Bundesland", "country": "Land",
    "website": "Webseite", "bookingsUrl": "Buchungslink",
}


@router.get("/api/firmen/stand")
async def api_firmen_stand(_=Depends(_require_admin)):
    """Statuszeile „Mehrere Firmen“ nach dem Speichern, ohne die Seite neu zu laden."""
    import intern
    zustand, text = intern.firmen_stand()
    return {"ok": True, "zustand": zustand, "text": text}


@router.get("/settings/signature", response_class=HTMLResponse)
async def settings_signature_page(request: Request, user: str = Depends(_require_admin)):
    import asyncio
    import exo_mailboxes
    try:
        await asyncio.to_thread(exo_mailboxes.list_mailboxes)
        sender_mailboxes = await asyncio.to_thread(exo_mailboxes.as_sender_list)
    except Exception:
        sender_mailboxes = []
    import ews_organisation
    import intern
    org = str(request.query_params.get("org") or ews_organisation.ERSTE)
    if org not in ews_organisation.alle():
        org = ews_organisation.ERSTE            # veraltetes Lesezeichen
    return templates.TemplateResponse(
        request=request, name="settings_signature.html",
        context={
            "ews_org": org,
            "ews_orgs": {"mehrere": ews_organisation.mehrere(), "stand": intern.firmen_stand(),
                         "liste": [{"id": o, "name": ews_organisation.name(o)} for o in ews_organisation.alle()]},
            "firma": {"domaenen": str(ews_organisation.wert("ORGANISATION_DOMAENEN", org) or ""),
                      "andere": str(ews_organisation.wert("ORGANISATION_ANDERE", org) or "")},
            # Diese Angabe gilt je Exchange-Organisation; die Marke „weicht vom Standard ab“ richtet sich nach der gewählten.
            "s": {**settings_store.public_view(), "ORGANISATION_ANDERE": ews_organisation.wert("ORGANISATION_ANDERE", org) or "intern"},
            "active": "settings-signature",
            "saved": request.query_params.get("saved"),
            "gateway_name": _gateway_name(),
            "sender_mailboxes": sender_mailboxes,
            "custom_var_entra_fields": graph_client.CUSTOM_VAR_ENTRA_FIELDS,
            # Tabelle „Variablen für Vorlagen“ — dieselbe Feldliste, die der Baukasten prüft.
            "variablen": [(f, VARIABLEN_NAME.get(f, f)) for f in __import__("template_builder").USER_FELDER],
            "regel_stand": _regel_stand(),
            "loop_marker": __import__("loop_detector").marker_wert(),
            "loop_header": __import__("loop_detector").header_name(),
            "loop_header_standard": settings_store.DEFAULTS["LOOP_HEADER"],
            "bausteine": __import__("bausteinquelle"),
            "addin_abbruch": __import__("addin_abbruch").uebersicht(),
            "addin_laufzeit": __import__("addin_laufzeit").uebersicht(),
            "gateway_signiert": __import__("policies").gateway_baut("sig"),
            "addin_modus": settings_store.addin_modus(),
        },
    )


def _regel_stand() -> dict:
    """Zuletzt gelesene Empfängerbedingung der Signatur-Regel (regel_bedingung.py)
    — ohne Exchange-Anmeldung beim Seitenaufruf; frisch prüft der Knopf."""
    import waechter_state
    st = waechter_state.lesen()
    if not st.get("rule_checked") or "rule_sent_to_scope" not in st:
        return {}
    return {"sent_to_scope": st.get("rule_sent_to_scope") or "", "am": st["rule_checked"]}


@router.get("/settings/smime", response_class=HTMLResponse)
async def settings_smime_page(request: Request, user: str = Depends(_require_admin)):
    # Für die automatische Bestellung: nur Bezugswege, die ohne Zutun des
    # Postfachinhabers bestellen können — dieselbe Bedingung wie beim
    # Sammelvorgang, damit die Auswahl nicht auseinanderläuft.
    import ca_backends
    import hub_client
    wege = [b for b in await ca_backends.list_backends_aktuell()
            if b.get("ready") and b.get("auto")]
    return templates.TemplateResponse(
        request=request, name="settings_smime.html",
        context={
            "enroll_wege": wege,
            "weg_gruppen": ca_backends.weg_gruppen(wege),
            "s": settings_store.public_view(),
            "hub_registered": hub_client.is_registered(),
            "hub_cert_registered": hub_client.cert_is_registered(),
            "active": "settings-smime",
            "saved": request.query_params.get("saved"),
            "gateway_name": _gateway_name(),
        },
    )


@router.get("/settings/connect", response_class=HTMLResponse)
async def settings_connect_page(request: Request, user: str = Depends(_require_admin)):
    import hub_client
    s = settings_store.public_view()
    return templates.TemplateResponse(
        request=request, name="settings_connect.html",
        context={
            "s": s,
            "active": "settings-connect",
            "gateway_name": _gateway_name(),
            "einrichtung_text": __import__("einrichtung_hub").TEXT,
            "hub_registered": hub_client.is_registered(),
            "hub_cert_registered": hub_client.cert_is_registered(),
        },
    )


@router.get("/settings/update")
async def settings_update_redirect(user: str = Depends(_require_admin)):
    return RedirectResponse("/settings/betrieb", status_code=308)


@router.post("/settings")
async def settings_save(request: Request, user: str = Depends(_require_admin)):
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(400, "Ungültige JSON-Daten")
    import ews_organisation
    org = str(data.pop("EWS_ORGANISATION", "") or ews_organisation.ERSTE) if isinstance(data, dict) else ""
    clean, unbekannt = settings_store.nur_bekannte(data)
    # Bestand und Kennwörter weiterer Organisationen ändern nur deren eigene Felder und Knöpfe.
    for k in (ews_organisation.KEY_WEITERE, ews_organisation.KEY_GEHEIM, ews_organisation.KEY_NACHWEIS,
              "EWS_ORGANISATION_ZAEHLER"):
        if clean.pop(k, None) is not None:
            unbekannt.append(k)
    if unbekannt:
        log.warning("/settings: unbekannte Schlüssel verworfen: %s", unbekannt)
    if org != ews_organisation.ERSTE:
        return _organisation_speichern(org, clean, user)
    _loop_header_konsequenzen(clean)
    sperre = _addin_modus_sperre(clean)
    if sperre:
        return JSONResponse({"ok": False, "error": sperre}, status_code=409)
    modus_vorher = settings_store.addin_modus()
    weg_vorher = settings_store.reinject_mode()
    if "SMTP_PROXY_QUELLEN" in clean:
        import smtp_proxy
        try:
            clean["SMTP_PROXY_QUELLEN"] = smtp_proxy.normalisieren(clean["SMTP_PROXY_QUELLEN"])
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    if "WEBUI_VERTRAUTE_PROXYS" in clean:
        import web_proxys
        try:
            clean["WEBUI_VERTRAUTE_PROXYS"] = web_proxys.normalisieren(clean["WEBUI_VERTRAUTE_PROXYS"])
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    if "HOSTS_EINTRAEGE" in clean:
        import namensaufloesung
        try:
            clean["HOSTS_EINTRAEGE"] = namensaufloesung.normalisieren(str(clean["HOSTS_EINTRAEGE"] or ""))
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    import smtp_grenzen
    try:
        smtp_grenzen.pruefen(clean)
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    import aussenadresse
    import fristen
    try:
        fristen.pruefen(clean)
        if clean.get("PUBLIC_HOSTNAME"):
            clean["PUBLIC_HOSTNAME"] = aussenadresse.hostname_lesen(str(clean["PUBLIC_HOSTNAME"]))
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    fehler = _ews_onprem_pruefen(clean) or _dns01_pruefen(clean)
    if fehler:
        return JSONResponse({"ok": False, "error": fehler}, status_code=400)
    if any(k in clean for k in ews_organisation.FELDER):
        ews_organisation.erneut_versuchen()
    import health_check
    ews_neu = health_check.ews_geaendert(clean, settings_store.get)
    settings_store.update(clean)
    if ews_neu:
        # Status der Hybrid-Nutzer (Abwesenheit, Postfach lesen) hängt an der
        # Anbindung — neu prüfen statt „entfällt“ von vorher stehen zu lassen.
        health_check.nach_ews_aenderung()
    if "HYBRID_POSTFAECHER" in clean or "REINJECT_MODE" in clean:
        # Das PowerShell-Skript der Postfachliste hängt an beiden (Get-MailUser
        # nur bei wirksamer Hybrid-Option) — der nächste Abruf fragt EXO frisch.
        import exo_mailboxes
        exo_mailboxes.invalidate_cache()
    if "LOG_LEVEL" in clean:
        import log_manager
        import log_stufe
        log_manager.stufe_anwenden()    # wirkt sofort, nicht erst nach dem Neustart
        log_stufe.takt()                # DEBUG gilt nur vorübergehend, ab jetzt läuft die Frist
    if "LOG_RETENTION_DAYS" in clean:
        import postfix_protokoll
        postfix_protokoll.tage_schreiben()      # derselbe Wert gilt für das Postfix-Protokoll
    import aufgaben
    aufgaben.vergessen()        # der Sammelpunkt soll die Änderung gleich zeigen
    log.info("Settings updated by %s: %s", user, list(clean.keys()))
    if "GATEWAY_NAME" in clean and settings_store.get("EXO_CONNECTOR_CREATED") and not settings_store.nur_notbetrieb():
        # Findet das Gateway seine Regel unter dem neuen Namen noch? Der Befund speist die Aufgabe „gateway-name“.
        import threading
        import regel_auto_ausnahme
        threading.Thread(target=regel_auto_ausnahme.nach_namensaenderung, daemon=True).start()
        # Ein gemerkter gescheiterter Abgleich der Verteilerliste gilt dem Namen davor: unter dem neuen gleich neu
        # abgleichen, statt bis zum nächsten Speichern der Postfachliste den alten Befund zu zeigen.
        _verteilerliste_abgleichen(mit_app_bereich=False)
    if settings_store.reinject_mode() != weg_vorher and not settings_store.nur_notbetrieb():
        # Zurück zu SMTP braucht den Eingangs-Connector, in den Graph-Modi ist er eine Altlast.
        import threading
        import eingang_connector
        threading.Thread(target=eingang_connector.nach_moduswechsel, args=(weg_vorher,), daemon=True).start()
    hinweis = ""
    if modus_vorher and not settings_store.addin_modus():
        hinweis = await _gruppe_nach_addin_modus()
    # Der SMTP-Listener (Port 25/587) wird beim Start gebunden oder nicht gebunden:
    # ein Wechsel in oder aus der Betriebsart „Add-in“ wirkt erst nach einem Neustart.
    return JSONResponse({"ok": True, "neustart_noetig": settings_store.addin_modus() != modus_vorher,
                         "hinweis": hinweis})


async def _gruppe_nach_addin_modus() -> str:
    """Aus der Betriebsart „Nur Add-in“ zurück in den Gateway-Betrieb: Dort wurde die
    Verteilerliste nie gefüllt (verarbeitung.braucht_gateway). Sie wird jetzt für alle
    verarbeiteten Postfächer gefüllt — derselbe Hintergrundlauf wie beim Speichern der
    Postfachliste. Connector und Regeln richtet der Assistent ein (Schritt Connector).
    Liefert den Hinweistext für die Oberfläche."""
    text = ("Connector und Transportregeln richtest du im Schritt „Connector“ ein; "
            "neue Mitglieder erfasst die Regel erst nach bis zu etwa drei Stunden.")
    if zahl := _verteilerliste_abgleichen():
        return "Die Verteilerliste wird für " + str(zahl) + " Postfach/Postfächer gefüllt. " + text
    return text


def _verteilerliste_abgleichen(mit_app_bereich: bool = True) -> int:
    """Die Verteilerliste mit den verarbeiteten Postfächern abgleichen, derselbe Hintergrundlauf wie beim Speichern der
    Postfachliste (er merkt auch DG_ABGLEICH_FEHLER). Zahl der Mitglieder, 0 = nicht angestoßen (nichts zu tun, keine
    Anbindung, oder ein Lauf ist schon unterwegs). `mit_app_bereich=False` nach einer Namensänderung: Der App-Scope-Lauf
    legte sonst Gruppe und Richtlinie unter dem neuen Namen an."""
    import asyncio
    import config
    import verarbeitung
    from webui.routen import mailboxes
    mitglieder = sorted({(e.get("primary") or "").strip().lower()
                         for e in (settings_store.get("MAILBOX_CONFIG") or {}).values()
                         if isinstance(e, dict) and verarbeitung.verarbeitet(e) and (e.get("primary") or "").strip()})
    app_id = settings_store.get("CLIENT_ID") or config.CLIENT_ID
    tenant = settings_store.get("TENANT_DOMAIN") or ""
    if not (mitglieder and app_id and tenant) or mailboxes._dg_status.get("state") == "running":
        return 0
    asyncio.create_task(mailboxes._run_dg_update_bg(app_id, tenant, mitglieder, mit_app_bereich=mit_app_bereich))
    return len(mitglieder)


REGEL_MESSUNG_MAX = timedelta(hours=48)


def _regel_in_exchange_gelesen() -> bool:
    """Hat der Scheduler die Signatur-Regel kürzlich in Exchange gelesen (Enabled/Disabled)?"""
    import waechter_state
    st = waechter_state.lesen()
    if st.get("rule_state") not in ("Enabled", "Disabled"):
        return False
    try:
        t = datetime.strptime(str(st.get("rule_checked") or ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return datetime.now(timezone.utc) - t < REGEL_MESSUNG_MAX


def _addin_modus_sperre(clean: dict) -> str:
    """Wechsel auf „Nur Add-in“ ist gesperrt, solange Connector oder Transportregeln
    des Gateways in Exchange stehen: Sie leiten die Post weiter ans Gateway, das nach
    dem Neustart weder Port 25 noch 587 bindet — sie bliebe hängen oder käme als
    Unzustellbarkeitsbericht zurück. Fehlertext oder "" (nichts im Weg).
    Erkennung aus zwei Quellen, ohne neue Abfrage von Exchange:
      1. die Einrichtungsmarken (EXO_CONNECTOR_CREATED, SMIME_RULES_CREATED) — ⚠️ sie bilden
         Exchange nicht verlässlich ab: Eine Änderung der Loop-Kennung setzt sie zurück
         (_loop_header_konsequenzen), damit der Assistent das Neuschreiben anbietet, obwohl
         Connector und Regeln in Exchange stehen bleiben;
      2. der zuletzt aus Exchange gelesene Zustand der Signatur-Regel (waechter_state.rule_state,
         vom Scheduler abgelegt) — nur, solange die Messung nicht älter als REGEL_MESSUNG_MAX ist:
         Ein Lesefehler (etwa nach dem Rückbau) überschreibt den alten Wert nicht.
    ⚠️ Beides sind Anzeichen, keine Abfrage; der Abbau selbst ist Sache des Rückbaus (rueckbau.py)."""
    if clean.get("REINJECT_MODE") != settings_store.MODUS_ADDIN or settings_store.addin_modus():
        return ""
    if not (settings_store.get("EXO_CONNECTOR_CREATED") or settings_store.get("SMIME_RULES_CREATED")
            or _regel_in_exchange_gelesen()):
        return ""
    return ("Connector und Transportregeln des Gateways stehen noch in Exchange. Sie leiten Post an das Gateway, "
            "das in der Betriebsart „Nur Add-in“ keinen SMTP-Port bindet — die Post bliebe hängen. "
            "Entferne sie zuerst (Rückbau: docker exec exo-signature-gateway python3 /app/rueckbau.py), "
            "dann kannst du die Betriebsart wechseln.")


def _dns01_pruefen(clean: dict) -> str:
    """DNS-01 (TLS-Zertifikat): Methode und Provider prüfen, Werte trimmen.
    Ein leeres oder maskiertes Geheimnis heißt „unverändert“ — es wird nicht
    geschrieben (die Seite zeigt Geheimnisse nie, nur einen Platzhalter).
    Fehlertext oder ""."""
    import dns_provider
    import tls_acme_dns
    # Felder, die nur „Azure DNS einrichten“ schreibt (Schlüssel und Zertifikat der DNS-App):
    # über diesen Weg nie, auch nicht leer — sonst ersetzte ein Formularwert den Schlüssel.
    for k in tls_acme_dns.von_der_einrichtung() & set(clean):
        del clean[k]
    for k in [k for k in clean if k.startswith("DNS01_") or k == "LE_METHODE"]:
        v = clean[k]
        if k == "DNS01_WARTEN_S":
            continue
        v = v if isinstance(v, str) else ""
        if any(c in v for c in "\r\n"):
            return "Kein Zeilenumbruch in den Feldern von DNS-01"
        if k in settings_store.DNS01_GEHEIM:
            if v == "" or v == settings_store.MASK:
                del clean[k]
            continue
        clean[k] = v.strip()
    if "LE_METHODE" in clean and clean["LE_METHODE"] not in ("http01", "dns01"):
        return "Methode muss http01 oder dns01 sein."
    if "DNS01_PROVIDER" in clean:
        clean["DNS01_PROVIDER"] = clean["DNS01_PROVIDER"].lower()
        if clean["DNS01_PROVIDER"] not in ("", *dns_provider.PROVIDER):
            return "Unbekannter DNS-Provider."
    if "DNS01_WARTEN_S" in clean:
        try:
            w = int(clean["DNS01_WARTEN_S"])
        except (TypeError, ValueError):
            return "Wartezeit auf DNS in Sekunden angeben."
        if not 30 <= w <= 3600:
            return "Wartezeit auf DNS: 30 bis 3600 Sekunden."
        clean["DNS01_WARTEN_S"] = w
    return ""


def _organisation_speichern(org: str, clean: dict, user: str):
    """`POST /settings` für eine weitere Exchange-Organisation: nur deren Felder, dieselben Prüfungen."""
    import aufgaben
    import ews_organisation
    import health_check
    if org not in ews_organisation.alle():
        return JSONResponse({"ok": False, "error": "Diese Organisation gibt es nicht (mehr). Lade die Seite neu."}, status_code=404)
    fremd = sorted(set(clean) - set(ews_organisation.FELDER) - set(ews_organisation.GEHEIM))
    if fremd or not clean:
        return JSONResponse({"ok": False, "error": "Diese Einstellungen gelten nicht je Organisation"}, status_code=400)
    fehler = _ews_onprem_pruefen(clean, org)
    if fehler:
        return JSONResponse({"ok": False, "error": fehler}, status_code=400)
    ews_neu = health_check.ews_geaendert(clean, lambda k: ews_organisation.wert(k, org))
    ews_organisation.schreiben(clean, org)
    ews_organisation.erneut_versuchen()
    if ews_neu:
        health_check.nach_ews_aenderung()
    aufgaben.vergessen()
    log.info("Settings updated by %s für Exchange-Organisation %s: %s", user, org, list(clean))
    return JSONResponse({"ok": True, "neustart_noetig": False, "hinweis": ""})


def _ews_org(request: Request) -> str:
    """Organisation aus `?org=` — ohne Angabe die erste. 404, wenn es sie nicht gibt."""
    import ews_organisation
    org = str(request.query_params.get("org") or ews_organisation.ERSTE)
    if org not in ews_organisation.alle():
        raise HTTPException(404, "Diese Exchange-Organisation gibt es nicht (mehr). Lade die Seite neu.")
    return org


def _einstellungen_der(org: str) -> dict:
    """`public_view` mit den Feldern der gezeigten Organisation; Kennwörter bleiben maskiert."""
    import ews_organisation
    s = settings_store.public_view()
    if org != ews_organisation.ERSTE:
        s.update({k: ews_organisation.wert(k, org) for k in ews_organisation.FELDER if not k.startswith("_")})
        s.update({k: settings_store.MASK if ews_organisation.wert(k, org) else "" for k in ews_organisation.GEHEIM})
    return s


# ── Weitere Exchange-Organisationen (ews_organisation) ──────────────────────

@router.post("/api/ews-organisation")
async def api_ews_organisation_neu(request: Request, user: str = Depends(_require_admin)):
    import ews_organisation
    try:
        org = ews_organisation.hinzufuegen((await _json(request)).get("name"))
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    log.info("Exchange-Organisation %s angelegt durch %s", org, user)
    return JSONResponse({"ok": True, "id": org})


@router.post("/api/ews-organisation/entfernen")
async def api_ews_organisation_entfernen(request: Request, user: str = Depends(_require_admin)):
    import asyncio
    import aufgaben
    import ews_organisation
    if not request.query_params.get("org"):            # beim Löschen nie stillschweigend die erste meinen
        raise HTTPException(400, "Die Organisation fehlt: Sie gehört als ?org=<Kennung> in die Adresse.")
    try:
        await asyncio.to_thread(ews_organisation.entfernen, _ews_org(request))
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    log.info("Exchange-Organisation entfernt durch %s", user)
    aufgaben.vergessen()
    return JSONResponse({"ok": True})


@router.post("/api/ews-organisation/zuordnen")
async def api_ews_organisation_zuordnen(user: str = Depends(_require_admin)):
    """„Neu zuordnen“: offene Postfächer sofort prüfen. Bestehende Nachweise bleiben."""
    import asyncio
    import aufgaben
    import ews_organisation
    ews_organisation.erneut_versuchen()
    erg = await asyncio.to_thread(ews_organisation.alle_zuordnen)
    aufgaben.vergessen()
    return JSONResponse({"ok": True, **erg})


def _ews_onprem_pruefen(clean: dict, org: str = "1") -> str:
    """Anbindung an Exchange lokal: Adresse/IP prüfen, Werte trimmen. Fehlertext oder ""."""
    import ews_onprem
    import ews_organisation
    if "EWS_ONPREM_NAME" in clean:
        try:
            clean["EWS_ONPREM_NAME"] = ews_organisation.name_pruefen(clean["EWS_ONPREM_NAME"], org)
        except ValueError as exc:
            return str(exc)
    for k in ("EWS_ONPREM_URL", "EWS_ONPREM_KONTO", "EWS_ONPREM_VERBINDEN", "EWS_ONPREM_KENNWORT"):
        if k not in clean:
            continue
        v = clean[k] if isinstance(clean[k], str) else ""
        if any(c in v for c in "\r\n"):
            return "Kein Zeilenumbruch in den Feldern der Anbindung an Exchange lokal"
        clean[k] = v if k == "EWS_ONPREM_KENNWORT" else v.strip()
    if clean.get("EWS_ONPREM_URL"):
        f = ews_onprem.url_pruefen(clean["EWS_ONPREM_URL"])
        if f:
            return f
        doppelt = ews_organisation.host_doppelt(clean["EWS_ONPREM_URL"], org)
        if doppelt:
            return f"Diesen Exchange-Server nutzt schon die Organisation „{doppelt}“"
    if clean.get("EWS_ONPREM_VERBINDEN"):
        f = ews_onprem.verbinden_pruefen(clean["EWS_ONPREM_VERBINDEN"])
        if f:
            return f
    import intern
    import notbetrieb_anmeldung
    f = intern.firma_pruefen(clean, org) or notbetrieb_anmeldung.domaenen_pruefen(clean, org)
    if f:
        return f
    import ews_bereich
    for k in ("EWS_LDAP_SERVER", "EWS_LDAP_BASIS", "EWS_BEREICH_OU", "EWS_BEREICH_GRUPPE"):
        if k not in clean:
            continue
        v = clean[k].strip() if isinstance(clean[k], str) else ""
        clean[k] = v
        if not v:
            continue
        if k == "EWS_LDAP_SERVER":
            try:
                ews_bereich.ldap_server_pruefen(v)
            except ews_bereich.BereichFehler as exc:
                return exc.detail
        elif k == "EWS_BEREICH_GRUPPE":
            f = ews_bereich.name_pruefen(v, "Gruppenname")
            if f:
                return f
        else:
            f = ews_bereich.dn_pruefen(v, "Basis-DN" if k == "EWS_LDAP_BASIS" else "Ablage (OU)")
            if f:
                return f
    if "EWS_ONPREM_CA" in clean:
        # Mehrzeilig (PEM) — darum nicht in der Zeilenumbruch-Prüfung oben.
        # Gespeichert wird die geprüfte, neu kodierte Fassung.
        roh = clean["EWS_ONPREM_CA"] if isinstance(clean["EWS_ONPREM_CA"], str) else ""
        pem, f = ews_onprem.ca_pruefen(roh)
        if f:
            return f
        clean["EWS_ONPREM_CA"] = pem
    return ""


@router.post("/api/ews-onprem/test")
async def api_ews_onprem_test(request: Request, user: str = Depends(_require_admin)):
    """„Verbindung testen“: GetUserOofSettings auf eine Adresse — mit der
    GESPEICHERTEN Anbindung. Liest nur, ändert nichts."""
    import asyncio
    import ews_onprem
    try:
        body = await request.json()
    except Exception:
        body = {}
    adresse = (body.get("adresse") or "").strip() if isinstance(body, dict) else ""
    import ews_organisation
    with ews_organisation.mit(_ews_org(request)):
        if not ews_onprem.konfiguriert():
            return JSONResponse({"ok": False, "code": "konfiguration",
                                 "error": "Erst EWS-Adresse, Dienstkonto und Kennwort speichern."})
        # Der Knopf geht immer hinaus, auch während der Ausfallsperre (ews_onprem).
        ews_organisation.erneut_versuchen()
        erg = await asyncio.to_thread(ews_onprem.verbindung_testen, adresse, True)
    log.info("EWS-Verbindungstest durch %s für %s: %s", user, adresse,
             "ok" if erg["ok"] else erg["code"])
    if not erg["ok"]:
        erg["error"] = erg["detail"]
    return JSONResponse(erg)


@router.post("/api/ews-onprem/owa-signatur")
async def api_ews_onprem_owa_signatur(request: Request, user: str = Depends(_require_admin)):
    """„Jetzt übertragen“: Signatur der Hybrid-Nutzer in OWA (lokal) schreiben —
    auch bei unveränderter Prüfsumme. Mit `adresse` nur dieses Postfach (Ergebnis
    am Knopf), ohne alle im Hintergrund (Ergebnis im Protokoll und in der Karte)."""
    import owa_signatur
    try:
        body = await request.json()
    except Exception:
        body = {}
    adresse = (body.get("adresse") or "").strip() if isinstance(body, dict) else ""
    if not owa_signatur.aktiv():
        return JSONResponse({"ok": False, "error": "Erst die Anbindung einrichten und "
                                                   "„Signatur in OWA übertragen“ einschalten."})
    if adresse:
        erg = await owa_signatur.abgleich(erzwingen=True, nur=adresse)
        log.info("OWA-Signatur durch %s für %s: %s", user, adresse,
                 "übertragen" if erg.get(owa_signatur.GESETZT) else (erg.get("error") or "Fehler"))
        if erg.get("ok") and not erg.get(owa_signatur.GESETZT):
            f = (erg.get("fehler_liste") or [{}])[0]
            erg = {**erg, "ok": False,
                   "error": f.get("detail") or "Die Vorlage ergibt für dieses Postfach keine Signatur"}
        return JSONResponse(erg)
    gesamt = len(owa_signatur.ziele(settings_store.get("MAILBOX_CONFIG") or {}))
    owa_signatur.im_hintergrund()
    log.info("OWA-Signatur: Abgleich aller %d Hybrid-Nutzer durch %s gestartet", gesamt, user)
    return JSONResponse({"ok": True, "gestartet": True, "gesamt": gesamt})


# ── Zugriffsbereich des EWS-Dienstkontos (ews_bereich) ──────────────────────
# Admin-Anmeldedaten kommen NUR bei /einrichten herein, gehen nur an
# ews_bereich.einrichten und werden weder protokolliert noch gespeichert.

async def _json(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        body = {}
    return body if isinstance(body, dict) else {}


def _bereich_daten(body: dict) -> dict:
    """Formularwerte für den Plan; der erkannte Bestand kommt aus dem Stand,
    nicht aus der Anfrage."""
    import ews_bereich
    return {"konto_anlegen": bool(body.get("konto_anlegen")),
            "konto": str(body.get("konto") or "").strip(),
            "alt": ews_bereich.stand().get("bestand") or {},
            "alt_entfernen": bool(body.get("alt_entfernen"))}


@router.get("/api/ews-bereich/stand")
async def api_ews_bereich_stand(request: Request, _=Depends(_require_admin)):
    import asyncio
    import ews_bereich
    import ews_organisation
    with ews_organisation.mit(_ews_org(request)):
        return JSONResponse({"ok": True, **await asyncio.to_thread(ews_bereich.uebersicht)})


@router.post("/api/ews-bereich/befehle")
async def api_ews_bereich_befehle(request: Request, _=Depends(_require_admin)):
    """Vorschau: dieselbe Schrittliste, die „Einrichten“ ausführt (ews_bereich.plan)."""
    import ews_bereich
    import asyncio
    import ews_organisation
    with ews_organisation.mit(_ews_org(request)):
        daten = _bereich_daten(await _json(request))
        try:
            basis = ""
            if not (daten.get("basis") or ews_bereich._wert(ews_bereich.KEY_BASIS)):
                # Feld optional („leer = aus dem Verzeichnis“) — auch die Vorschau
                # muss es dann aus dem Verzeichnis holen, nicht „fehlt“ melden.
                basis = await asyncio.to_thread(ews_bereich.basis_aus_verzeichnis)
            p = ews_bereich.parameter(daten, basis=basis)
        except ews_bereich.BereichFehler as exc:
            return JSONResponse({"ok": False, "error": exc.detail})
        schritte = ews_bereich.plan(p)
        return JSONResponse({"ok": True, "text": ews_bereich.befehle_text(schritte),
                             "schritte": [{"kennung": s.kennung, "art": s.art, "titel": s.titel}
                                          for s in schritte]})


@router.post("/api/ews-bereich/bestand")
async def api_ews_bereich_bestand(request: Request, user: str = Depends(_require_admin)):
    """Ausgabe des Bestandsbefehls auswerten und merken. Ändert nichts."""
    import ews_bereich
    import ews_onprem
    body = await _json(request)
    import ews_organisation
    with ews_organisation.mit(_ews_org(request)):
        konto = str(body.get("konto") or "").strip() or ews_onprem._wert(ews_onprem.KEY_KONTO)
        try:
            b = ews_bereich.bestand_erkennen(str(body.get("ausgabe") or ""), konto,
                                             ews_bereich.stand().get("gruppe_dn", ""))
        except ews_bereich.BereichFehler as exc:
            return JSONResponse({"ok": False, "error": exc.detail})
        ews_bereich._stand_setzen(bestand=b)
    log.info("EWS-Bereich: Bestand ausgewertet durch %s — %d Zuweisungen für %s",
             user, len(b["zuweisungen"]), konto)
    return JSONResponse({"ok": True, **b})


@router.post("/api/ews-bereich/einrichten")
async def api_ews_bereich_einrichten(request: Request, user: str = Depends(_require_admin)):
    import asyncio
    import ews_bereich
    body = await _json(request)
    admin_konto = str(body.pop("admin_konto", "") or "").strip()
    admin_kennwort = str(body.pop("admin_kennwort", "") or "")
    import ews_organisation
    with ews_organisation.mit(_ews_org(request)):
        erg = await asyncio.to_thread(ews_bereich.einrichten, _bereich_daten(body),
                                      admin_konto, admin_kennwort, user)
    admin_kennwort = ""                                   # nicht länger als nötig
    log.info("EWS-Bereich: Einrichtung durch %s — %s", user,
             "AD-Teil erledigt" if erg.get("ok") else erg.get("code"))
    _nach_kontowechsel(erg)
    import aufgaben
    aufgaben.vergessen()
    return JSONResponse(erg)


def _nach_kontowechsel(erg: dict) -> None:
    """Wurde das Dienstkonto wirksam (Ersteinrichtung oder bestandene Prüfung),
    gilt dasselbe wie beim Speichern der Anbindung über POST /settings: Hybrid-
    Nutzer neu prüfen, statt ein „OK“ des alten Kontos stehen zu lassen. Hier,
    im Event-Loop — ews_bereich läuft in einem Thread ohne Loop."""
    if erg.get("zugang_gewechselt"):
        import health_check
        health_check.nach_ews_aenderung()


@router.post("/api/ews-bereich/abgleichen")
async def api_ews_bereich_abgleichen(request: Request, user: str = Depends(_require_admin)):
    """„Jetzt abgleichen“ — ändert die Mitglieder, auch mit ausgeschalteter Pflege."""
    import asyncio
    import ews_bereich
    import ews_organisation
    with ews_organisation.mit(_ews_org(request)):
        erg = await asyncio.to_thread(ews_bereich.abgleichen, f"Knopf durch {user}", True)
    return JSONResponse(erg)


@router.post("/api/ews-bereich/pruefen")
async def api_ews_bereich_pruefen(request: Request, user: str = Depends(_require_admin)):
    import asyncio
    import ews_bereich
    import ews_organisation
    with ews_organisation.mit(_ews_org(request)):
        erg = await asyncio.to_thread(ews_bereich.pruefen, user)
    _nach_kontowechsel(erg)
    import aufgaben
    aufgaben.vergessen()
    return JSONResponse(erg)


@router.post("/api/ews-bereich/verwerfen")
async def api_ews_bereich_verwerfen(request: Request, user: str = Depends(_require_admin)):
    """„Ausstehendes Konto verwerfen“ — das bisherige Dienstkonto bleibt wirksam."""
    import ews_bereich
    import ews_organisation
    with ews_organisation.mit(_ews_org(request)):
        erg = ews_bereich.verwerfen(user)
    import aufgaben
    aufgaben.vergessen()
    return JSONResponse(erg)


# ── Separates SMTP-Listener-Zertifikat (Erweitert) ───────────────────────────
@router.get("/api/smtp-cert")
async def api_smtp_cert_info(_=Depends(_require_admin)):
    import smtp_cert
    return JSONResponse(smtp_cert.info())


@router.post("/api/smtp-cert")
async def api_smtp_cert_save(pfx: UploadFile = File(...), password: str = Form(""),
                            user: str = Depends(_require_admin)):
    """Separates SMTP-Listener-Zert aus einer hochgeladenen PFX/PKCS#12-Datei
    (Zert + Schlüssel, optional Kette). Passwort optional."""
    import smtp_cert
    data = await pfx.read()
    if not data:
        return JSONResponse({"ok": False, "error": "Keine PFX-Datei empfangen."},
                            status_code=400)
    import asyncio
    try:
        # speichern_pfx vervollständigt die Kette per AIA (Netz-I/O) → Thread,
        # damit der Event-Loop nicht blockiert.
        await asyncio.to_thread(smtp_cert.speichern_pfx, data, password)
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    log.info("Separates SMTP-Listener-Zert (PFX) gesetzt durch %s", user)
    return JSONResponse({"ok": True, "info": smtp_cert.info(), "restart_needed": True})


@router.post("/api/smtp-cert/remove")
async def api_smtp_cert_remove(user: str = Depends(_require_admin)):
    import smtp_cert
    weg = smtp_cert.entfernen()
    if weg:
        log.info("Separates SMTP-Listener-Zert entfernt durch %s", user)
    return JSONResponse({"ok": True, "entfernt": weg, "restart_needed": weg})
