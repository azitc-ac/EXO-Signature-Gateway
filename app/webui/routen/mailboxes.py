"""Routen der Postfachverwaltung.

Aufbau wie in `addin.py`.

⚠️ ZUM PFADFILTER: `/api/health/mailboxes` gehört NICHT hierher, sondern zur
Gesundheitsprüfung. Der Filter greift auf `/mailboxes`, `/mailboxes/…` und
`/api/mailboxes…` — deshalb fällt die Health-Route korrekt heraus. Ein
schlichtes `"mailbox" in pfad` nähme sie mit.

ZU `api_save_mailboxes`
-----------------------
Der mit Abstand grösste Endpunkt hier, und der einzige mit Aussenwirkung: Er
schreibt `MAILBOX_CONFIG` UND aktualisiert auf Wunsch die Exchange-
Verteilerliste. Beides gehört zusammen — steht ein Postfach in der
Konfiguration, aber nicht in der Verteilerliste, erreicht seine Post das
Gateway nie; umgekehrt läuft sie durch, ohne verarbeitet zu werden.

Die Mitgliedsliste der Verteilerliste ist nach wenigen Minuten aktuell, die
Transportregel (`FromMemberOf`) erfasst ein neues Mitglied aber erst nach bis
zu **~3 Stunden**, oft schneller (Exchange hält die Gruppen-Expansion
zwischengespeichert). Wer direkt danach
prüft und nichts sieht, hat nicht zwangsläufig einen Fehler gefunden. Darum
merkt sich das Speichern den Zeitpunkt der Aktivierung (`aktiviert_seit`), und
die Postfachliste zeigt in dieser Zeit eine Marke (`regel_wartet`).
"""
from __future__ import annotations

import asyncio
import weakref
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse

import config
import gruppen
import policies as _pol
import gesundheit_store
import settings_store
import verarbeitung

from webui.deps import (
    templates, log, _gateway_name, _check_auth, _require_admin,
)

router = APIRouter()


# ── Verzögerung der Transportregel nach der Aktivierung ──────────────────────
# Ein neues Mitglied der Verteilerliste
# steht nach Minuten in der Liste, die FromMemberOf-Regel greift aber erst nach
# bis zu ~3 Stunden. In diesem Fenster ist „kommt nicht am Gateway an" kein
# Fehler. Bestandseinträge ohne `aktiviert_seit` gelten als lange aktiv.
# `aktiviert_seit` = Beginn der VERARBEITUNG (Eintritt in die Verteilerliste),
# seit v1.12.188 nicht mehr das Einschalten von Signatur/S/MIME (verarbeitung.py).
REGEL_VERZOEGERUNG = verarbeitung.REGEL_VERZOEGERUNG


RESSOURCEN_TYPEN = ("RoomMailbox", "EquipmentMailbox")


def _ist_aktiv(eintrag) -> bool:
    """In der Verteilerliste = verarbeitet (verarbeitung.verarbeitet)."""
    return verarbeitung.verarbeitet(eintrag)


def ausfallschutz_wartet(eintrag, jetzt: datetime | None = None) -> bool:
    """S/MIME frisch eingeschaltet: Die Warte-Regel (S/MIME-Verteilerliste)
    erfasst das Postfach erst verzögert. Bis dahin ginge seine Post bei einem
    Gateway-Ausfall am Gateway vorbei (regel_split.partitioniere)."""
    if not (isinstance(eintrag, dict) and eintrag.get("smime")):
        return False
    seit = eintrag.get("smime_seit")
    if not isinstance(seit, str) or not seit:
        return False
    try:
        t = datetime.fromisoformat(seit.replace("Z", "+00:00"))
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    jetzt = jetzt or datetime.now(timezone.utc)
    return timedelta(0) <= jetzt - t < REGEL_VERZOEGERUNG


def regel_wartet(eintrag, jetzt: datetime | None = None) -> bool:
    """True, solange ein verarbeitetes Postfach jünger als REGEL_VERZOEGERUNG ist."""
    if not _ist_aktiv(eintrag):
        return False
    seit = eintrag.get("aktiviert_seit")
    if not isinstance(seit, str) or not seit:
        return False
    try:
        t = datetime.fromisoformat(seit.replace("Z", "+00:00"))
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    jetzt = jetzt or datetime.now(timezone.utc)
    return timedelta(0) <= jetzt - t < REGEL_VERZOEGERUNG


# ── Verteilerlisten-Aktualisierung: Hintergrundlauf ──────────────────────────
# Das DG-Update ruft EXO PowerShell und dauert bis zu zwei Minuten. Synchron im
# Request würde es den ganzen Event-Loop blockieren (alle anderen Anfragen
# stünden zwei Minuten). Deshalb läuft es in einem Hintergrund-Task;
# die Oberfläche pollt `_dg_status` über
# `/api/mailboxes/dg-status`. Der lokale `MAILBOX_CONFIG`-Teil des Speicherns
# ist davon unberührt und weiterhin sofort fertig.
#
# Ein Lauf pro Prozess genügt: Der Speichern-Knopf ist während des Laufs
# gesperrt, ein zweites paralleles Update kann es also nicht geben.
_dg_status: dict = {"state": "idle", "ok": None, "output": ""}


def _dg_merken(fehler: str) -> None:
    """Übersteht das Neuladen und den Neustart: Sonst verspräche die Liste weiter „wirkt in bis zu 3 h“ (Aufgabe
    „postfaecher-abgleich“). Der nächste gelungene Lauf nimmt es weg."""
    import aenderungsprotokoll
    settings_store.update({"DG_ABGLEICH_FEHLER": " ".join(fehler.split())[:300]})
    if fehler:
        aenderungsprotokoll.merke("Postfächer", "Abgleich der Verteilerliste mit Exchange gescheitert")


async def _run_dg_update_bg(app_id: str, tenant_domain: str,
                            enabled_members: list[str], mit_app_bereich: bool = True) -> None:
    """`mit_app_bereich=False`: nur die Verteilerliste. Nach einer Namensänderung legte der App-Scope-Lauf sonst Gruppe
    und Richtlinie unter dem neuen Namen an."""
    import setup_wizard
    _dg_status.update({"state": "running", "ok": None, "output": ""})
    loop = asyncio.get_event_loop()
    import verarbeitung
    try:
        # Modus „Add-in“: keine Verteilerliste, keine Regel — nichts läuft durchs Gateway.
        result = ({"ok": True, "output": "Keine Verteilerliste nötig (Modus Add-in oder Rolle „Nur Ausfallschutz“)."}
                  if not verarbeitung.braucht_gateway() else
                  await loop.run_in_executor(
                      None, lambda: setup_wizard.run_mailbox_dg_update(
                          app_id, tenant_domain, enabled_members)))
        # Least Privilege: App-Scope-Gruppe mitpflegen (No-op, solange nicht
        # aktiviert). Best-effort — darf den Lauf nicht scheitern lassen.
        if mit_app_bereich:
            try:
                await loop.run_in_executor(
                    None, lambda: setup_wizard.run_app_access_policy_sync(
                        app_id, tenant_domain))
            except Exception:                                      # noqa: BLE001
                pass
        _dg_status.update({"state": "done", "ok": bool(result.get("ok")),
                           "output": result.get("output", "")})
        _dg_merken("" if result.get("ok") else str(result.get("output") or "ohne Angabe"))
    except Exception as e:                                     # noqa: BLE001
        log.error("DG-Hintergrundlauf gescheitert: %s", e)
        _dg_status.update({"state": "done", "ok": False,
                           "output": f"Fehler: {e}"})
        _dg_merken(str(e) or type(e).__name__)


async def _app_scope_bg(app_id: str, tenant_domain: str) -> None:
    """Nur die App-Scope-Gruppe (No-op, solange die Einschränkung aus ist); best-effort wie im DG-Lauf."""
    import setup_wizard
    try:
        await asyncio.get_event_loop().run_in_executor(
            None, lambda: setup_wizard.run_app_access_policy_sync(app_id, tenant_domain))
    except Exception as e:                                     # noqa: BLE001
        log.warning("App-Scope-Abgleich nach dem Speichern gescheitert: %s", e)


@router.get("/api/mailboxes/dg-status")
async def api_dg_status(_=Depends(_require_admin)):
    return dict(_dg_status)



def _verarbeitung_felder(cfg: dict, gesundheit: dict | None) -> dict:
    """Stufe „Verarbeitung“ je Zeile (verarbeitung.py): Die Liste gibt Signatur
    und S/MIME erst frei, wenn `bereit`."""
    return {"verarbeiten": verarbeitung.verarbeitet(cfg),
            "bereit": verarbeitung.bereit(cfg, gesundheit),
            "ausfallschutz_wartet": ausfallschutz_wartet(cfg)}


# Zwischenspeicher der abgeleiteten Zeilen für die seitenweise Liste: Jede Anfrage baute sonst alle
# Zeilen neu (Indizes über alle Postfächer, Richtlinien, Gesundheit). Gültig, solange sich weder die
# Einstellungen (settings_store._revision), der Prüfstand (gesundheit_store.revision) noch die Zeit (TTL) geändert haben; `refresh=1` umgeht ihn.
_ZEILEN_TTL_S = 30.0
_zeilen_cache: dict = {"revision": None, "bis": 0.0, "daten": None}

# Eine Seite höchstens so groß — die Obergrenze schützt den Browser vor „je_seite=100000“.
MAX_JE_SEITE = 500
STANDARD_JE_SEITE = 100


def _eigene_wahl(z: dict) -> bool:
    """Mindestens ein nicht festgelegter Slot trägt eine eigene Wahl (Filter „Ausnahmen“)."""
    fest = z.get("fest") or {}
    for slot in _pol.ALLE_SLOTS:
        if slot in fest:
            continue
        wert = z.get(_pol.SLOT_FELD[slot])
        if wert is None or (slot == "sig" and wert == ""):
            continue
        return True
    return False


def _ruhende_wahl(z: dict) -> bool:
    """Mindestens ein festgelegter Slot trägt noch eine eigene (ruhende) Wahl (Filter „ruhend“)."""
    fest = z.get("fest") or {}
    return any(z.get(_pol.SLOT_FELD[slot]) is not None for slot in _pol.ALLE_SLOTS if slot in fest)


# Felder der schlanken Liste (Personenauswahlen): genug für Anzeige und Schlüssel, ohne die Zeilenlast.
SCHLANKE_FELDER = ("email", "name", "config_key", "sig", "smime")


# Filterwert „Abteilung“ für Postfächer ohne Abteilung in Entra.
OHNE_ABTEILUNG = "(ohne)"
# Ohne einen gelungenen Abruf aus Entra hat jede Zeile abteilung="" — „ohne Abteilung“ träfe alle Postfächer.
ABTEILUNG_UNBEKANNT = "Die Abteilungen aus Entra sind gerade nicht lesbar. Bitte später erneut versuchen."


def _abteilung_unbekannt(daten: dict, abteilung) -> bool:
    """Ein Abteilungsfilter ist gesetzt, die Abteilungen sind aber unbekannt (noch kein gelungener Abruf)."""
    return bool(str(abteilung or "").strip()) and daten.get("abteilungen_bekannt") is not True


def filter_zeilen(zeilen: list[dict], q: str = "", typ: str = "", sig: str = "", smime: str = "",
                  ausnahme: bool = False, ruhend: bool = False, aktiv: bool = False,
                  abteilung: str = "") -> list[dict]:
    """Dieselben Kriterien wie `filterMailboxes()` in mailboxes.html, aber am Server.
    q: Teilstring in „Adresse Name“ (ohne Beachtung der Schreibweise); typ: Postfachtyp, Raum und Gerät
    zusammen als „resource“; sig/smime: „an“ oder „aus“ (gespeicherter Stand); abteilung: genau diese
    Abteilung (Schreibweise egal) oder OHNE_ABTEILUNG."""
    q = (q or "").strip().lower()
    abteilung = (abteilung or "").strip().casefold()
    aus = []
    for z in zeilen:
        t = z.get("type") or "shared"
        if q and q not in ((z.get("email") or "") + " " + (z.get("name") or "")).lower():
            continue
        if abteilung:
            ist = (z.get("abteilung") or "").strip().casefold()
            if ist != ("" if abteilung == OHNE_ABTEILUNG else abteilung):
                continue
        if typ and (("resource" if t in ("room", "equipment") else t) != typ):
            continue
        if aktiv and not (z.get("verarbeiten") or z.get("sig") or z.get("smime")):
            continue
        if sig in ("an", "aus") and bool(z.get("sig")) != (sig == "an"):
            continue
        if smime in ("an", "aus") and bool(z.get("smime")) != (smime == "an"):
            continue
        if ausnahme and not _eigene_wahl(z):
            continue
        if ruhend and not _ruhende_wahl(z):
            continue
        aus.append(z)
    return aus


@router.get("/api/mailboxes")
async def api_get_mailboxes(refresh: bool = False, seite: int | None = None,
                            je_seite: int = STANDARD_JE_SEITE, q: str = "", typ: str = "",
                            sig: str = "", smime: str = "", ausnahme: bool = False,
                            ruhend: bool = False, aktiv: bool = False, schlank: bool = False,
                            abteilung: str = "", _=Depends(_require_admin)):
    """Postfächer — ohne `seite` die ganze Liste (wie bisher), mit `seite` (ab 1) eine Seite von
    `je_seite` Zeilen (höchstens MAX_JE_SEITE) nach Suche/Filtern.

    `aktiv`: nur Postfächer mit Signatur oder S/MIME; `schlank`: nur die Felder aus SCHLANKE_FELDER
    (für Personenauswahlen, die alle aktiven Postfächer brauchen, aber keine Zeilenlast).
    Antwort der Seite: {mailboxes, gesamt (alle), treffer (nach Filter), seite, seiten, je_seite, …}.
    Eine Seite hinter der letzten ist leer, `treffer` bleibt richtig."""
    import time
    if seite is None:
        return await _zeilen_bauen(refresh)
    import gesundheit_store
    rev = (getattr(settings_store, "_revision", None), gesundheit_store.revision())   # der Prüfstand liegt nicht in den Einstellungen
    jetzt = time.monotonic()
    c = _zeilen_cache
    if refresh or c["daten"] is None or c["revision"] != rev or jetzt >= c["bis"]:
        daten = await _zeilen_bauen(refresh)
        if daten.get("ok", True):
            c.update(revision=rev, bis=jetzt + _ZEILEN_TTL_S, daten=daten)
    else:
        daten = c["daten"]
    # Unbekannte Abteilungen: keine falschen Treffer zeigen, sondern den Grund.
    unbekannt = _abteilung_unbekannt(daten, abteilung)
    treffer = [] if unbekannt else filter_zeilen(daten["mailboxes"], q, typ, sig, smime, ausnahme, ruhend, aktiv,
                                                 abteilung)
    je = max(1, min(int(je_seite), MAX_JE_SEITE))
    nr = max(1, int(seite))
    zeilen = treffer[(nr - 1) * je: nr * je]
    if schlank:
        zeilen = [{k: z.get(k) for k in SCHLANKE_FELDER} for z in zeilen]
    return {**{k: v for k, v in daten.items() if k != "mailboxes"},
            "mailboxes": zeilen,
            "gesamt": len(daten["mailboxes"]), "treffer": len(treffer),
            **({"abteilung_unbekannt": ABTEILUNG_UNBEKANNT} if unbekannt else {}),
            "seite": nr, "je_seite": je, "seiten": max(1, -(-len(treffer) // je))}


async def _zeilen_bauen(refresh: bool = False) -> dict:
    """List all EXO mailboxes + their current MAILBOX_CONFIG + cached health status.

    `refresh=1` umgeht den 1-Stunden-Cache und fragt EXO frisch ab — für den
    expliziten Knopf „Aktualisieren“, damit eine gerade angelegte Shared Mailbox
    ohne Cache-Wartezeit erscheint (EXO-Propagation kann trotzdem einige Minuten
    dauern)."""
    import asyncio
    import dynamische_gruppen
    import exo_mailboxes
    import mailbox_match
    import regel_probe
    # Hybrid-Nutzer (Postfach in der lokalen Organisation) nur, solange die
    # Option wirkt — exo_mailboxes.mit_hybrid; list_mailboxes allein kennt sie nicht.
    raw = await asyncio.to_thread(exo_mailboxes.mit_hybrid, bool(refresh))
    # „Aktualisieren“ (frisch aus Exchange) führt die Adressen der Einträge
    # nach — derselbe Weg wie der Abgleich alle 45 Minuten im Scheduler.
    if refresh and await asyncio.to_thread(mailbox_match.adressen_nachfuehren_speichern, raw):
        log.info("Postfächer aktualisieren: Adressen der Postfach-Einträge aus Exchange nachgeführt")
    _type_map = {"UserMailbox": "user", "SharedMailbox": "shared",
                 "RoomMailbox": "room", "EquipmentMailbox": "equipment",
                 exo_mailboxes.HYBRID_TYP: "hybrid"}
    users = [{"email": m["primary"], "name": m.get("display_name") or m["primary"],
             "type": _type_map.get(m.get("type", ""), "shared")}
            for m in raw if m.get("primary")]
    config_map: dict = settings_store.get("MAILBOX_CONFIG") or {}
    health_map: dict = await asyncio.to_thread(gesundheit_store.alle)
    abt: dict = await dynamische_gruppen.abteilungen(bool(refresh))
    bookings_map: dict = settings_store.get("USER_BOOKINGS") or {}
    # Indizes EINMAL bauen: match_sender/match_sender_key/standards je Zeile
    # bauten sie sonst jedes Mal neu — n² (bei Hunderten Postfächern Sekunden
    # im Event-Loop).
    adr_idx = mailbox_match.build_address_index(config_map)
    key_idx = mailbox_match.build_key_index(config_map)
    nachtrag = [(key, cfg, key.lower() if "@" in key else (cfg.get("primary") or "").lower())
                for key, cfg in config_map.items() if isinstance(cfg, dict)]
    std_alle, fest_alle = _pol.standards_und_fest_alle(
        [u["email"] for u in users] + [c for _k, _c, c in nachtrag], config_map)
    result = []
    for u in users:
        email = u["email"]
        cfg = adr_idx.get(email.lower(), {})
        h = health_map.get(email, {})
        result.append({
            "email": email,
            "config_key": key_idx.get(email.lower()) or email,
            "name": u["name"],
            "abteilung": abt.get(email.lower(), ""),
            "type": u.get("type", "user"),
            "sig": cfg.get("sig", False),
            "smime": cfg.get("smime", False),
            # Wahl-Slots roh: None = keine eigene Wahl (folgt dem Standard),
            # "" = ausdrücklich keine. Der Standard steht in "standard".
            "template": cfg.get("template"),
            "min_template": cfg.get("min_template"),
            "banner_template": cfg.get("banner_template"),
            "disclaimer_template": cfg.get("disclaimer_template"),
            "oof_template": cfg.get("oof_template"),
            "intern_template": cfg.get("intern_template"),
            "addin_templates": cfg.get("addin_templates"),
            "standard": std_alle[email],
            # Feste Slots {slot: quelle} — Gruppenname oder "" (Standardrichtlinie):
            # Auswahl gesperrt, eine eigene Wahl ruht (policies.festgeschrieben).
            "fest": fest_alle[email],
            "health_overall": h.get("overall"),
            "health_checked": h.get("last_checked"),
            "health_checks": h.get("checks", {}),
            "bookings_url": bookings_map.get(email, ""),
            "aktiviert_seit": cfg.get("aktiviert_seit"),
            # Eine Probe hat schon belegt, dass die Regel greift → nichts mehr zu warten.
            "regel_wartet": regel_wartet(cfg) and not regel_probe.greift(h, cfg),
            **_verarbeitung_felder(cfg, h),
        })
    # Also include configured mailboxes Graph didn't return (removed users / guid-keyed).
    gezeigt = {r["email"] for r in result}
    for key, cfg, cemail in nachtrag:
        if cemail and cemail not in gezeigt:
            gezeigt.add(cemail)
            h = health_map.get(cemail, {})
            result.append({
                "email": cemail,
                "config_key": key,
                "name": cfg.get("display_name") or cemail,
                "abteilung": abt.get(cemail, ""),
                # Hybrid-Eintrag bei ausgeschalteter Option: weiter als Hybrid
                # kenntlich (Abwesenheit ohne EWS bleibt gesperrt).
                "type": "hybrid" if cfg.get("hybrid") else "user",
                "sig": cfg.get("sig", False),
                "smime": cfg.get("smime", False),
                # Wahl-Slots roh: None = keine eigene Wahl (folgt dem Standard),
                # "" = ausdrücklich keine. Der Standard steht in "standard".
                "template": cfg.get("template"),
                "min_template": cfg.get("min_template"),
                "banner_template": cfg.get("banner_template"),
                "disclaimer_template": cfg.get("disclaimer_template"),
                "oof_template": cfg.get("oof_template"),
                "intern_template": cfg.get("intern_template"),
                "addin_templates": cfg.get("addin_templates"),
                "standard": std_alle[cemail],
                "fest": fest_alle[cemail],
                "health_overall": h.get("overall"),
                "health_checked": h.get("last_checked"),
                "health_checks": h.get("checks", {}),
                "bookings_url": bookings_map.get(cemail, ""),
                "aktiviert_seit": cfg.get("aktiviert_seit"),
                # Hybrid-Eintrag hier = Option aus = nicht in der Verteilerliste:
                # Es gibt nichts, worauf zu warten wäre.
                "regel_wartet": (regel_wartet(cfg) and not cfg.get("hybrid")
                                 and not regel_probe.greift(h, cfg)),
                **_verarbeitung_felder(cfg, h),
            })
    result.sort(key=lambda r: _namens_schluessel(r.get("name") or r["email"]))
    import abwesenheit
    return {"mailboxes": result,
            "abteilungen_bekannt": dynamische_gruppen.abteilungen_bekannt(),
            # Je Schreibweise einmal (der Filter vergleicht ohne Gross-/Kleinschreibung).
            "abteilungen": sorted({r["abteilung"].casefold(): r["abteilung"]
                                   for r in reversed(result) if r["abteilung"]}.values(), key=str.casefold),
            "hybrid_eingeschaltet": exo_mailboxes.hybrid_eingeschaltet(),
            "hybrid_aktiv": exo_mailboxes.hybrid_aktiv(),
            # Abwesenheit für Hybrid-Nutzer nur mit Anbindung an Exchange lokal (EWS).
            "hybrid_abwesenheit": abwesenheit.ews_verfuegbar()}


@router.get("/api/mailboxes/namen")
async def api_mailbox_namen(_=Depends(_check_auth)):
    """Nur Adresse und Anzeigename — für das Postfach-Auswahlfeld im Signatur-Editor.

    Bewusst getrennt von `/api/mailboxes`: Jenes liefert die vollständige
    Konfiguration samt S/MIME-Zustand, Zustellzustand und Buchungsdaten und ist
    deshalb der Verwaltung vorbehalten. Der Signatur-Editor braucht davon nichts
    ausser einer Liste von Namen, um eine Vorschau zu zeigen — ihm dafür die
    ganze Betriebssicht zu geben, wäre eine Rechteausweitung aus Bequemlichkeit.
    """
    import asyncio
    import exo_mailboxes
    # Mit Hybrid-Nutzern: Auch sie bekommen eine Signatur, die Vorschau gehört dazu.
    raw = await asyncio.to_thread(exo_mailboxes.mit_hybrid)
    liste = [{"email": m["primary"], "name": m.get("display_name") or m["primary"]}
             for m in raw if m.get("primary")]
    # Alphabetisch nach Anzeigename: EXO liefert in keiner verlässlichen
    # Reihenfolge, und beide Auswahllisten (Editor, Vorschau) zeigen den Namen vorn.
    liste.sort(key=lambda m: _namens_schluessel(m["name"]))
    return JSONResponse({"mailboxes": liste})


def _namens_schluessel(name: str) -> str:
    """Sortierschlüssel für Namen: ohne Groß-/Kleinschreibung und Akzente.

    Mit bloßem `.lower()` landete „Öl" hinter „Zebra" — `ö` liegt im
    Zeichensatz nach `z`. Zerlegt (NFKD) und ohne Kombinationszeichen sortiert
    es als „Ol", wie im Telefonbuch.
    """
    import unicodedata
    zerlegt = unicodedata.normalize("NFKD", name or "")
    return "".join(z for z in zerlegt if not unicodedata.combining(z)).casefold()


@router.get("/api/mailboxes/migrate/preview")
async def api_mailbox_migrate_preview(user: str = Depends(_require_admin)):
    """Dry-run: show how MAILBOX_CONFIG would migrate to ExchangeGuid anchors.
    Reads live EXO mailboxes; writes NOTHING."""
    import asyncio
    import exo_mailboxes
    import mailbox_migrate
    mailboxes = await asyncio.to_thread(exo_mailboxes.mit_hybrid, True)
    if not mailboxes:
        return JSONResponse({"ok": False, "error": "EXO-Postfachliste leer/nicht verfügbar."},
                            status_code=503)
    current: dict = settings_store.get("MAILBOX_CONFIG") or {}
    plan = mailbox_migrate.plan_migration(current, mailboxes)
    return JSONResponse({
        "ok": True,
        "exo_mailbox_count": len(mailboxes),
        "current_keys": list(current.keys()),
        "migrated": plan["migrated"],
        "merges": plan["merges"],
        "orphans": plan["orphans"],
        "kept": plan["kept"],
        "new_config": plan["new_config"],
    })


@router.post("/api/mailboxes/migrate/apply")
async def api_mailbox_migrate_apply(user: str = Depends(_require_admin)):
    """Apply the guid migration: rewrite MAILBOX_CONFIG to ExchangeGuid anchors.
    Safe because handler/guard/health/UI all resolve via the address reverse-index."""
    import asyncio
    import exo_mailboxes
    import mailbox_migrate
    mailboxes = await asyncio.to_thread(exo_mailboxes.mit_hybrid, True)
    if not mailboxes:
        return JSONResponse({"ok": False, "error": "EXO-Postfachliste leer/nicht verfügbar."},
                            status_code=503)
    current: dict = settings_store.get("MAILBOX_CONFIG") or {}
    plan = mailbox_migrate.plan_migration(current, mailboxes)
    settings_store.aendern("MAILBOX_CONFIG", lambda _alt: plan["new_config"], nur_bei_aenderung=False)
    log.info("MAILBOX_CONFIG migrated to guid anchors by %s: %d entries, %d orphans",
             user, len(plan["new_config"]), len(plan["orphans"]))
    return JSONResponse({"ok": True, "entries": len(plan["new_config"]),
                         "migrated": plan["migrated"], "merges": plan["merges"],
                         "orphans": plan["orphans"]})


def _adressen_mit_smime(config_map: dict) -> set[str]:
    """Alle Adressen, für die S/MIME aktiviert ist.

    Über die Adressen und nicht über die Schlüssel: Die Konfiguration ist an der
    ExchangeGuid verankert, und dieselbe Guid kann nach einer Umbenennung eine
    andere Adresse tragen. Verglichen wird, was ein Zertifikat bekäme.
    """
    aus = set()
    for _key, v in (config_map or {}).items():
        if isinstance(v, dict) and v.get("smime"):
            adresse = (v.get("primary") or "").strip().lower()
            if adresse:
                aus.add(adresse)
    return aus


async def _auto_enrollment_anstossen(adressen: list[str]) -> dict:
    """Für frisch aktivierte Postfächer ein Zertifikat bestellen.

    Bewusst über `sammelbestellung`: Dort hängen Deckungsprüfung, Kontingent,
    Zustand je Postfach und das Anhalten bei gescheiterter Zahlung bereits zusammen.
    Ein zweiter, eigener Bestellweg hätte dieselben Fragen erneut beantworten
    müssen — und wäre beim nächsten Umbau ausgeschert.

    Ein Fehlschlag darf das Speichern NICHT kippen: Die Postfächer sind
    eingerichtet, das ist der eigentliche Vorgang. Die Bestellung ist die
    Zugabe, und ihr Ergebnis geht als Auskunft zurück an die Oberfläche.

    ⚠️ NUR dieser Weg löst aus. MAILBOX_CONFIG wird an zwei weiteren Stellen
    geschrieben, und beide dürfen ausdrücklich NICHTS bestellen:

      /api/mailboxes/migrate/apply   schlüsselt die Einträge auf ExchangeGuid
                                     um — dieselben Postfächer, andere Schlüssel
      /api/config/import             spielt eine Sicherung zurück

    Besonders der Import: Dort ist S/MIME für alle bereits eingerichteten
    Postfächer „neu an", weil vorher nichts dastand. Löste er aus, bestellte
    eine Wiederherstellung für den gesamten Bestand erneut — bei einem
    kostenpflichtigen Bezugsweg wäre das ein teurer Klick. Wer hier etwas
    ergänzt, prüfe zuerst, ob er ein Einschalten vor sich hat oder nur ein
    Umschreiben.
    """
    if not adressen:
        return {"ausgeloest": False, "grund": "keine neu eingeschalteten Postfächer"}
    if not settings_store.get("SMIME_AUTO_ENROLL"):
        return {"ausgeloest": False, "grund": "automatische Bestellung ist ausgeschaltet"}
    weg = (settings_store.get("SMIME_AUTO_ENROLL_CA") or "").strip()
    if not weg:
        return {"ausgeloest": False, "grund": "kein Bezugsweg gewählt"}
    try:
        import sammelbestellung
        # Der Zustimmungsbeleg stammt vom Einschalten der Automatik — dort wird
        # die Zertifizierungsstelle gewählt, dort gehört die Zustimmung hin.
        # Ihn hier zu erzeugen hiesse, sie sich selbst auszustellen.
        beleg = (settings_store.get("SMIME_AUTO_ENROLL_TERMS_AT") or "").strip()
        # Einwilligung (Postfach lesen + im Namen bestätigen) nur, wenn sie beim
        # Einschalten der Automatik BEWUSST erteilt wurde — mit genanntem Umfang
        # (SMIME_AUTO_ENROLL_EINWILLIGUNG_AT, seit v1.10.35). Fehlt sie, fragt
        # der Lauf jeden Postfachinhaber per Mail.
        einwilligung_at = (settings_store.get("SMIME_AUTO_ENROLL_EINWILLIGUNG_AT") or "").strip()
        ergebnis = await sammelbestellung.lauf_starten(
            weg, adressen, actor="auto-enrollment", ca_terms_accepted_at=beleg,
            auto_confirm=bool(einwilligung_at))
        if not ergebnis.get("ok"):
            log.warning("Automatische Bestellung für %s nicht gestartet: %s",
                        ", ".join(adressen), ergebnis.get("error"))
            return {"ausgeloest": False, "grund": ergebnis.get("error", ""),
                    "adressen": adressen}
        log.info("Automatische Bestellung gestartet: %s über %s", ", ".join(adressen), weg)
        return {"ausgeloest": True, "anzahl": len(adressen), "bezugsweg": weg,
                "adressen": adressen}
    except Exception as exc:
        log.error("Automatische Bestellung fehlgeschlagen: %s", exc)
        return {"ausgeloest": False, "grund": str(exc)[:200], "adressen": adressen}


# Ein Speichern liest MAILBOX_CONFIG, wartet auf Exchange und schreibt dann — zwei gleichzeitige
# Speichervorgänge sähen sonst beide den alten Stand, und der zweite überschriebe die Zeilen des ersten
# (Lesen-Ändern-Schreiben über Wartepunkte). Die Sperre macht daraus eine Reihenfolge.
# Eine asyncio.Lock bindet sich an die Ereignisschleife, in der sie zuerst warten muss — je Schleife eine.
_speicher_sperren: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def _speicher_sperre() -> asyncio.Lock:
    return _speicher_sperren.setdefault(asyncio.get_running_loop(), asyncio.Lock())


@router.post("/api/mailboxes/save")
async def api_save_mailboxes(body: dict, _=Depends(_require_admin)):
    """Postfächer speichern. Ohne `teil` ersetzt die gesendete Liste MAILBOX_CONFIG ganz (nicht
    gesendete Postfächer entfallen). Mit `"teil": true` gilt nur für die gesendeten Zeilen: sie werden
    gesetzt oder — bei `"entfernen": true` bzw. ohne Verarbeitung — entfernt; alle übrigen Einträge
    bleiben unverändert, die Verteilerliste folgt dem Endstand."""
    async with _speicher_sperre():
        return await _speichern(body)


async def _massen_zertifikat(treffer: list[dict], aktion: str, vorschau: bool) -> dict:
    """„Automatisch erneuern“ und „Inhaber benachrichtigen“ für viele Postfächer. Bestellt wird dabei nichts; die Vorschau
    nennt je Bezugsweg, was eine Erneuerung später kostet."""
    import ca_backends
    import massenaktion

    def weg_von(eintrag):
        name = ca_backends.bezugsweg(eintrag)
        return name, ca_backends.get_backend(name).can_auto_renew()

    plan = massenaktion.plane_zertifikat(treffer, aktion, settings_store.get("CA_USER_CONFIG") or {}, weg_von)
    antwort = {"ok": True, "treffer": len(treffer), "aenderungen": len(plan["eintraege"]),
               "uebersprungen": plan["uebersprungen"], "zertifikate": None, "tippschutz": 0}
    if plan["wege"]:
        namen = {b["name"]: b for b in await ca_backends.list_backends_aktuell()}
        antwort["erneuerung"] = [{"anzahl": n, "label": namen.get(w, {}).get("label") or w,
                                  "satz": ca_backends.weg_satz(namen.get(w) or {"name": w})} for w, n in plan["wege"].items()]
    if vorschau or not plan["eintraege"]:
        return {**antwort, "gespeichert": False}

    def setzen(cfg):
        # Neu geplant auf dem Stand unter der Sperre: Was inzwischen jemand anders gespeichert hat, bleibt.
        cfg.update(massenaktion.plane_zertifikat(treffer, aktion, cfg, weg_von)["eintraege"])
    await asyncio.to_thread(settings_store.aendern, "CA_USER_CONFIG", setzen)
    return {**antwort, "gespeichert": True}


@router.post("/api/mailboxes/massen")
async def api_massenaktion(body: dict, _=Depends(_require_admin)):
    """Massenaktion auf ALLE Treffer eines Filters oder, mit `adressen`, auf genau diese Postfächer (die gezeigte Seite).

    Der Server wählt die Treffer selbst (`filter_zeilen`) und rechnet die Änderung (`massenaktion.plane`);
    der Browser schickt nur Filter bzw. Adressen und die Aktion. Mit `vorschau: true` wird nichts geschrieben, die Antwort
    nennt Zahlen, übersprungene Zeilen mit Grund und — bei S/MIME — die neu zu bestellenden Zertifikate
    samt Kosten. Ausgeführt wird in EINEM Durchgang über `_speichern` (`teil`): Das ergibt genau einen
    Sammellauf und eine Abbuchung, statt je Block eine. Ab `TIPPSCHUTZ_AB` neu zu bestellenden Zertifikaten
    muss `bestaetigung` die Zahl nennen."""
    import massenaktion
    import sammelbestellung
    f = body.get("filter") if isinstance(body.get("filter"), dict) else {}
    aktion = str(body.get("aktion") or "")
    try:
        nur = body.get("adressen")
        if nur is not None and (not isinstance(nur, list) or len(nur) > MAX_JE_SEITE):
            raise ValueError(f"höchstens {MAX_JE_SEITE} Adressen")
        daten = await _zeilen_bauen(False)
        if nur is None and _abteilung_unbekannt(daten, f.get("abteilung")):
            # Vor jedem Schreiben und auch für die Vorschau: „ohne Abteilung“ träfe sonst alle Postfächer.
            return JSONResponse({"ok": False, "error": ABTEILUNG_UNBEKANNT}, status_code=409)
        gewaehlt = {str(a).lower() for a in nur or []}
        treffer = [z for z in daten["mailboxes"] if z["email"].lower() in gewaehlt] if nur is not None else filter_zeilen(daten["mailboxes"], str(f.get("q") or ""), str(f.get("typ") or ""),
                                str(f.get("sig") or ""), str(f.get("smime") or ""),
                                bool(f.get("ausnahme")), bool(f.get("ruhend")), bool(f.get("aktiv")),
                                str(f.get("abteilung") or ""))
        if aktion.rsplit("_", 1)[0] in massenaktion.ZERT_FELD and aktion in massenaktion.AKTIONEN:
            return await _massen_zertifikat(treffer, aktion, body.get("vorschau") is True)
        plan = massenaktion.plane(treffer, aktion, str(body.get("spalte") or ""), body.get("wert"))
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    zert = None
    if plan["smime_neu"]:
        zert = await sammelbestellung.auto_enroll_vorschau(plan["smime_neu"])
    neu_bestellt = int((zert or {}).get("bestellbar") or 0) if (zert or {}).get("aktiv") else 0
    tippschutz = neu_bestellt if neu_bestellt >= massenaktion.TIPPSCHUTZ_AB else 0
    antwort = {"ok": True, "treffer": len(treffer), "aenderungen": len(plan["zeilen"]),
               "uebersprungen": plan["uebersprungen"], "zertifikate": zert,
               "tippschutz": tippschutz}
    if body.get("vorschau") is True:
        return antwort
    if tippschutz and body.get("bestaetigung") != tippschutz:
        return JSONResponse({**antwort, "ok": False,
                             "error": f"Zur Bestätigung die Zahl {tippschutz} eintippen."}, status_code=409)
    if not plan["zeilen"]:
        return {**antwort, "gespeichert": False}
    async with _speicher_sperre():
        ergebnis = await _speichern({"mailboxes": plan["zeilen"], "teil": True, "update_dg": True})
    return {**antwort, **ergebnis, "gespeichert": True}


def _eine_adresse(body: dict) -> str:
    email = str(body.get("email") or "").strip().lower()
    return email if "@" in email else ""


@router.post("/api/mailboxes/ausscheiden/vorschau")
async def api_ausscheiden_vorschau(body: dict, _=Depends(_require_admin)):
    """Was beim Ausscheiden dieses Postfachs geschähe. Ändert nichts."""
    import ausscheiden
    if not (email := _eine_adresse(body)):
        return JSONResponse({"ok": False, "error": "Kein Postfach angegeben."}, status_code=400)
    return {"ok": True, **await asyncio.to_thread(ausscheiden.vorschau, email)}


@router.post("/api/mailboxes/ausscheiden")
async def api_ausscheiden(body: dict, user: str = Depends(_require_admin)):
    """Ein Postfach ausscheiden (ausscheiden.py). `ok` heißt: Der Vorgang lief; ob etwas offen blieb, sagt `vollstaendig`."""
    import ausscheiden
    if not (email := _eine_adresse(body)):
        return JSONResponse({"ok": False, "error": "Kein Postfach angegeben."}, status_code=400)
    async with _speicher_sperre():
        r = await ausscheiden.ausfuehren(email, user, _speichern, widerrufen=body.get("widerrufen") is True)
    return {**r, "ok": True, "vollstaendig": r["ok"]}


# Felder, die andere Stellen als die Postfachliste in einen Eintrag schreiben.
_UEBERNAHME_FELDER = ("ooo_calendar", "oof_announce", "oof_announce_mode", "oof_announce_x",
                      "oof_announce_privat", "oof_announce_extern", "self_templates")


def _mitglieder_aus_config(config_map: dict, hybrid_wirkt: bool) -> list[str]:
    """Verteilerliste aus einer fertigen MAILBOX_CONFIG: die Hauptadresse je Eintrag (sonst der
    E-Mail-Schlüssel); Hybrid-Nutzer nur, solange die Option wirkt."""
    mitglieder: list[str] = []
    for key, cfg in config_map.items():
        if not isinstance(cfg, dict):
            continue
        if cfg.get("hybrid") and not hybrid_wirkt:
            continue
        m = cfg.get("primary") or (key if "@" in key else "")
        if m and m not in mitglieder:
            mitglieder.append(m)
    return mitglieder


async def _speichern(body: dict) -> dict:
    """Save MAILBOX_CONFIG (ExchangeGuid-anchored) and update the EXO Distribution
    Group membership. (The transport rule 'Route via EXO Signature Gateway' is NOT
    touched — it targets the DG via FromMemberOf; only DG members change here.)

    Each mailbox is keyed by its ExchangeGuid + an address cache so the config
    survives rename/address changes; falls back to the e-mail key if EXO can't
    resolve it (nothing lost)."""
    import asyncio
    import exo_mailboxes
    import mailbox_match
    mailboxes = body.get("mailboxes", [])
    teil = body.get("teil") is True
    gesendet_keys: set[str] = set()      # Einträge, die diese Anfrage ersetzt oder entfernt (nur `teil`)
    # Felder je Eintrag, die NICHT aus dieser Anfrage stammen, sondern aus dem Bestand übernommen werden
    # (Abwesenheits-/Self-Service-Felder, nicht gesendete Slots, ruhende Wahl). Beim Teilspeichern werden
    # sie zum SCHREIBZEITPUNKT neu aus dem Bestand gelesen, nicht aus dem Stand vom Anfang der Anfrage:
    # dazwischen liegt das Warten auf Exchange, und andere Stellen schreiben dieselben Einträge.
    uebernahme: dict[str, set] = {}

    # ⚠️ Den Zustand VORHER festhalten. Für das automatische Bestellen zählt der
    # ÜBERGANG „war aus → ist an", nicht „ist an": Sonst löste jedes Speichern
    # der Postfachseite eine neue Bestellung für alle aus.
    vorher = settings_store.get("MAILBOX_CONFIG") or {}
    # Adresse → Schlüssel des Bestands, EINMAL gebaut: `match_sender_key(vorher, …)` je Zeile baute ihn jedes
    # Mal neu (n²; 5.000 Zeilen = 13 s Stillstand der Event-Loop). `vorher` ändert sich in der Schleife nicht.
    vorher_schluessel = mailbox_match.build_key_index(vorher)
    smime_vorher = {a for a in _adressen_mit_smime(vorher)}
    jetzt_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # address → EXO record (cached; empty on EXO failure → graceful e-mail-key fallback)
    # Mit Hybrid-Nutzern (nur solange die Option wirkt): auch sie werden an ihrer
    # ExchangeGuid verankert — sie überlebt eine spätere Migration nach EXO.
    def _adressindex(liste: list[dict]) -> dict:
        idx: dict = {}
        for mb in liste:
            for a in mb.get("addresses", []):
                idx[str(a).lower()] = mb
            p = (mb.get("primary") or "").lower()
            if p:
                idx[p] = mb
        return idx

    exo_list = await asyncio.to_thread(exo_mailboxes.mit_hybrid, False)
    hybrid_wirkt = exo_mailboxes.hybrid_aktiv()
    addr_to_mb: dict = _adressindex(exo_list)
    # Eine Adresse, die der Zwischenspeicher (1 h) noch nicht kennt — typisch ein
    # eben angelegtes Postfach —, löst einen frischen Abruf aus (höchstens alle
    # 10 min, exo_mailboxes.frisch_abrufen). Sonst landete der Eintrag unter
    # der E-Mail statt der ExchangeGuid, und die Gesundheitsprüfung meldete das
    # Postfach als „nicht in EXO“.
    _neu = [e for e in ((m.get("email") or "").lower().strip() for m in mailboxes if isinstance(m, dict))
            if e and e not in addr_to_mb]
    if _neu and await asyncio.to_thread(exo_mailboxes.frisch_abrufen):
        exo_list = await asyncio.to_thread(exo_mailboxes.mit_hybrid, False)
        addr_to_mb = _adressindex(exo_list)
    config_map: dict = {}
    enabled_members: list[str] = []
    hybrid_mitglieder: set[str] = set()
    # Signatur/S/MIME verlangt, Postfach aber noch nicht bereit (verarbeitung.py):
    # Die Verarbeitung wird gespeichert, die Haken nicht — Liste in der Antwort.
    zurueckgestellt: list[str] = []
    gesundheit_alle: dict = await asyncio.to_thread(gesundheit_store.alle)
    # Feste Slots (policies.festgeschrieben), gemessen am Stand VOR dem
    # Speichern — derselbe, den die Liste angezeigt hat. Für sie zählt der
    # geschickte Wert nicht: Die ruhende eigene Wahl bleibt, wie sie war — außer
    # die Liste schickt sie ausdrücklich in `ruhend_verwerfen`.
    fest_alle = _pol.festgeschrieben_alle(
        [(m.get("email") or "").lower().strip() for m in mailboxes if isinstance(m, dict)],
        vorher)
    for m in mailboxes:
        email = (m.get("email") or "").lower().strip()
        if not email:
            continue
        if teil:
            _alt_eintrag = vorher_schluessel.get(email, "")
            if _alt_eintrag:
                gesendet_keys.add(_alt_eintrag)
        mb = addr_to_mb.get(email)
        # Hybrid-Nutzer: aus der EXO-Liste (Typ MailUser) oder — bei
        # ausgeschalteter Option nicht in der Liste — aus dem bisherigen Eintrag.
        _alt_key = "" if mb else vorher_schluessel.get(email, "")
        _alt_hybrid = bool(_alt_key and (vorher.get(_alt_key) or {}).get("hybrid"))
        ist_hybrid = (bool(mb) and mb.get("type") == exo_mailboxes.HYBRID_TYP) or _alt_hybrid
        sig = bool(m.get("sig", False))
        # S/MIME auch für Hybrid-Nutzer (seit v1.12.62): Signieren, Verschlüsseln
        # und Entschlüsseln laufen am Gateway, der Rückweg ist der Smarthost wie
        # für jede ihrer Mails. Nur der Zertifikatsbezug liest ihr Postfach —
        # das sperrt einwilligung.verlangen ohne Anbindung an Exchange lokal.
        smime = bool(m.get("smime", False))
        # Haken „Aktiviert“ (verarbeitung.py). Eine Seite von vor v1.12.188
        # schickt das Feld nicht — dort zählt Signatur/S/MIME als Verarbeitung.
        verarbeiten = (bool(m.get("verarbeiten", False)) or sig or smime) and not (teil and m.get("entfernen") is True)
        if not verarbeiten:
            continue    # nicht verarbeitet → passthrough by default, not stored
        # Raum- und Gerätepostfächer senden keine Post; die Liste sperrt ihre
        # Haken. Der Speicherweg lehnt sie ebenfalls ab (Sammelaktion aus einer
        # alten Seite, direkter Aufruf) — sonst kämen sie in Verteilerliste und
        # Zugriffsfreigabe und zählten zur Lizenz.
        if mb and mb.get("type") in RESSOURCEN_TYPEN:
            log.info("Postfach speichern: %s ist ein Raum-/Gerätepostfach — nicht aktiviert", email)
            continue
        entry: dict = {"sig": sig, "smime": smime, "verarbeiten": True}
        # Jeder Slot ist Postfach-Wahl (policies.py): STANDARD_WAHL → kein Feld
        # (folgt Gruppe/Standardrichtlinie), "" → ausdrücklich keine (Add-in:
        # Liste oder "*"), sonst die Vorlage. Fehlt der Schlüssel in der Anfrage
        # ganz, bleibt die bisherige Wahl (Übernahme unten). Feste Slots nehmen
        # nichts an.
        # ⚠️ Eine Seite von vor v1.12.99 (noch im Browser) schickt `use_policy`
        # und für Banner/Disclaimer/Add-in den Richtlinienwert bzw. "" — das
        # wäre jetzt eine Wahl. Von ihr gelten diese drei als nicht geschickt.
        _alte_seite = "use_policy" in m
        _ohne_angabe: list[str] = []
        _gesperrt = fest_alle.get(email) or {}
        _verwerfen = m.get("ruhend_verwerfen")
        _verwerfen = {f for f in _verwerfen if isinstance(f, str)} if isinstance(_verwerfen, list) else set()
        _ruhend: list[str] = []
        for _slot in _pol.ALLE_SLOTS:
            _feld = _pol.SLOT_FELD[_slot]
            if _slot in _gesperrt:
                if _feld not in _verwerfen:
                    _ruhend.append(_feld)    # Übernahme aus dem bisherigen Eintrag
                continue
            if _feld not in m or (_alte_seite and _slot in ("banner", "disclaimer", "addin")):
                _ohne_angabe.append(_feld)
                continue
            _wert = m.get(_feld)
            if _slot == "addin":
                if _wert == _pol.STANDARD_WAHL or not (_wert == "*" or isinstance(_wert, list)):
                    continue
                entry[_feld] = _pol._regel_wert("addin", _wert)
                continue
            _wert = _wert.strip() if isinstance(_wert, str) else _pol.STANDARD_WAHL
            if _wert == _pol.STANDARD_WAHL or (_slot == "sig" and not _wert):
                continue
            entry[_feld] = _wert
        if mb:
            key = mb["guid"]
            entry["known_addresses"] = list(mb.get("addresses", []))
            entry["primary"] = mb.get("primary", email)
            entry["display_name"] = mb.get("display_name", "")
            member = mb.get("primary", email)
        elif _alt_hybrid:
            # Hybrid-Eintrag, Option gerade aus: Anker und Adressen behalten,
            # statt auf einen E-Mail-Schlüssel zurückzufallen.
            key = _alt_key
            _a = vorher.get(_alt_key) or {}
            for _f in ("known_addresses", "primary", "display_name"):
                if _f in _a:
                    entry[_f] = _a[_f]
            member = (_a.get("primary") or email)
        else:
            key = email          # EXO couldn't resolve → keep e-mail-keyed
            member = email
        if ist_hybrid:
            # Kennzeichen für den heißen Pfad (reinject: nur Smarthost), auch
            # nach einem Neustart mit leerem Zwischenspeicher — exo_mailboxes.ist_hybrid.
            entry["hybrid"] = True
            # Add-in-Auswahl bleibt (seit v1.12.69): Das Add-in läuft auch für
            # Hybrid-Nutzer, bereitgestellt in Exchange lokal (Einrichtung →
            # Outlook-Add-in → Exchange lokal).
        # ⚠️ Carryover: Dieser Speichervorgang baut `entry` KOMPLETT NEU und ersetzt
        # danach MAILBOX_CONFIG ganz. Felder, die NICHT aus dieser Tabelle stammen,
        # sondern anderswo gesetzt werden (Abwesenheits-Dashboard, Self-Service),
        # gingen sonst bei jedem Postfach-Speichern verloren. Darum aus dem vorigen
        # Eintrag übernehmen: Kalender-Automatik, Ankündigungs-Einstellungen und die
        # Self-Service-Vorlagenfreigabe.
        _alt = vorher.get(key, {})
        # Aktivierungszeitpunkt: neu beim ÜBERGANG „nicht aktiv → aktiv", sonst
        # übernommen. Den vorigen Eintrag auch über die Adresse suchen — beim
        # Umschlüsseln (E-Mail → ExchangeGuid) fände `vorher.get(key)` ihn nicht,
        # und das Postfach erschiene fälschlich als frisch aktiviert.
        _vor = _alt if isinstance(_alt, dict) and _alt else (
            vorher.get(vorher_schluessel.get(email, "")) or {})
        if not _ist_aktiv(_vor):
            entry["aktiviert_seit"] = jetzt_iso
        elif _vor.get("aktiviert_seit"):
            entry["aktiviert_seit"] = _vor["aktiviert_seit"]
        # ⚠️ Sperre: Signatur/S/MIME erst, wenn die Exchange-Seite belegt ist
        # (verarbeitung.bereit) — gemessen am Stand VOR dem Speichern. Schon
        # aktive Postfächer sind bereit; ihre Haken bleiben frei.
        _h = gesundheit_alle.get((entry.get("primary") or email).lower()) or gesundheit_alle.get(email)
        _vor_bereit = verarbeitung.bereit(_vor, _h)
        if (sig or smime) and not _vor_bereit:
            sig = smime = False
            entry["sig"] = entry["smime"] = False
            zurueckgestellt.append(email)
        elif _vor_bereit:
            entry["bereit"] = True      # bleibt, solange die Verarbeitung bleibt
        # Ausfallschutz (S/MIME-Verteilerliste) wirkt verzögert — ab wann?
        if smime:
            if not (isinstance(_vor, dict) and _vor.get("smime")):
                entry["smime_seit"] = jetzt_iso
            elif _vor.get("smime_seit"):
                entry["smime_seit"] = _vor["smime_seit"]
        for _f in ("ooo_calendar", "oof_announce", "oof_announce_mode",
                   "oof_announce_x", "oof_announce_privat", "oof_announce_extern",
                   "self_templates", *_ohne_angabe):
            if _f in _alt:
                entry[_f] = _alt[_f]
        # Ruhende Wahl gesperrter Slots — über `_vor`, das den Eintrag auch beim
        # Umschlüsseln (E-Mail → ExchangeGuid) findet: Sie darf nicht verloren gehen.
        for _f in _ruhend:
            if isinstance(_vor, dict) and _f in _vor:
                entry[_f] = _vor[_f]
        if teil:
            uebernahme.setdefault(key, set()).update(_UEBERNAHME_FELDER, _ohne_angabe, _ruhend)
        if key in config_map:    # two addresses of the same mailbox → OR the flags
            config_map[key]["sig"] = config_map[key].get("sig") or sig
            config_map[key]["smime"] = config_map[key].get("smime") or smime
            for _f in ("bereit", "smime_seit"):
                if _f in entry and _f not in config_map[key]:
                    config_map[key][_f] = entry[_f]
        else:
            config_map[key] = entry
        # In die Verteilerliste nur, solange die Option wirkt (Rückweg smtp) —
        # sonst käme ihre Post ans Gateway, das sie nicht zurückgeben kann.
        if ist_hybrid:
            hybrid_mitglieder.add(member)
            if not hybrid_wirkt:
                continue
        if member not in enabled_members:
            enabled_members.append(member)
    endstand: dict = {}

    def _schreiben(aktuell):
        if not teil:
            endstand.update(config_map)            # Vollspeichern: die gesendete Liste ersetzt alles
            return config_map
        # Nur die gesendeten Zeilen ändern sich; jeder andere Eintrag bleibt, wie er ist — gemessen am
        # Bestand zum Schreibzeitpunkt, nicht am Stand vom Beginn der Anfrage.
        gesamt = {k: v for k, v in aktuell.items() if k not in gesendet_keys}
        for k, eintrag in config_map.items():
            heute = aktuell.get(k) if isinstance(aktuell.get(k), dict) else {}
            for f in uebernahme.get(k, ()):
                if f in heute:
                    eintrag[f] = heute[f]
                else:
                    eintrag.pop(f, None)
            gesamt[k] = eintrag
        endstand.update(gesamt)
        return gesamt
    settings_store.aendern("MAILBOX_CONFIG", _schreiben, nur_bei_aenderung=False)
    import ausscheiden
    ausscheiden.zurueck(settings_store.get("MAILBOX_CONFIG") or {})
    if teil:
        config_map = endstand
        enabled_members = _mitglieder_aus_config(config_map, hybrid_wirkt)
    # Gruppe des EWS-Dienstkontos (Hybrid-Nutzer, ews_bereich): mit Schalter an
    # gleich im Hintergrund abgleichen, sonst zeigt die Aufgabe die Abweichung.
    import ews_bereich
    ews_bereich.nach_postfach_aenderung()
    # Dynamische Gruppen: neuen Postfächern fehlen Entra-Daten → im Hintergrund nachlesen.
    import dynamische_gruppen
    dynamische_gruppen.nach_postfach_aenderung()

    neu_aktiviert = sorted(_adressen_mit_smime(config_map) - smime_vorher)
    auto = await _auto_enrollment_anstossen(neu_aktiviert)

    s = settings_store.get_all()
    app_id = s.get("CLIENT_ID") or config.CLIENT_ID
    tenant_domain = s.get("TENANT_DOMAIN") or ""

    # Bookings-URLs für neu hinzugekommene Postfächer im Hintergrund ermitteln
    existing_bookings: dict = settings_store.get("USER_BOOKINGS") or {}
    # Ohne Hybrid-Nutzer: Bookings hängt an einem EXO-Postfach.
    new_emails = [e for e in enabled_members
                  if e not in existing_bookings and e not in hybrid_mitglieder]
    if new_emails and app_id and tenant_domain:
        import setup_wizard as _sw
        async def _fetch_new():
            result = await asyncio.get_event_loop().run_in_executor(
                None, lambda: _sw.run_fetch_bookings_urls(app_id, tenant_domain, new_emails)
            )
            if result.get("ok") and result.get("urls"):
                current: dict = settings_store.get("USER_BOOKINGS") or {}
                current.update(result["urls"])
                settings_store.update({"USER_BOOKINGS": current})
        asyncio.create_task(_fetch_new())

    # Update EXO Distribution Group if wizard is complete.
    # ⚠️ Der lokale Teil (MAILBOX_CONFIG oben) ist damit BEREITS gespeichert.
    # Das DG-Update läuft im Hintergrund (bis zu zwei Minuten EXO PowerShell) —
    # der Request kehrt sofort zurück, die Oberfläche pollt `/api/mailboxes/
    # dg-status`. So hängt weder die Seite noch der Event-Loop.
    if body.get("update_dg") and app_id and tenant_domain and not verarbeitung.braucht_gateway():
        # Ohne Verteilerliste (Modus Add-in, Rolle „Nur Ausfallschutz“) nur die App-Scope-Gruppe nachführen und kein
        # „dg_running“ melden: Die Seite schriebe sonst „Verteilerliste aktualisiert“, obwohl keine angefasst wurde.
        asyncio.create_task(_app_scope_bg(app_id, tenant_domain))
    elif body.get("update_dg") and app_id and tenant_domain:
        asyncio.create_task(
            _run_dg_update_bg(app_id, tenant_domain, enabled_members))
        return {"ok": True, "saved": True, "dg_running": True,
                "auto_enrollment": auto, "zurueckgestellt": zurueckgestellt}
    return {"ok": True, "saved": True, "auto_enrollment": auto,
            "zurueckgestellt": zurueckgestellt}


@router.post("/api/mailboxes/fetch-bookings-urls")
async def api_fetch_bookings_urls(_=Depends(_require_admin)):
    """Fetch ExchangeGuid for all configured mailboxes via PS and compute Bookings URLs."""
    import setup_wizard as _sw
    app_id = settings_store.get("CLIENT_ID") or config.CLIENT_ID or ""
    tenant = settings_store.get("TENANT_DOMAIN") or ""
    import mailbox_match
    mailbox_cfg: dict = settings_store.get("MAILBOX_CONFIG") or {}
    emails = mailbox_match.configured_addresses(mailbox_cfg)
    if not emails:
        return JSONResponse({"ok": False, "error": "Keine Postfächer in MAILBOX_CONFIG konfiguriert."})
    result = await asyncio.get_event_loop().run_in_executor(
        None, lambda: _sw.run_fetch_bookings_urls(app_id, tenant, emails)
    )
    if result["ok"] and result["urls"]:
        existing: dict = settings_store.get("USER_BOOKINGS") or {}
        existing.update(result["urls"])
        settings_store.update({"USER_BOOKINGS": existing})
    return JSONResponse(result)


@router.post("/api/mailboxes/regel-probe")
async def api_regel_probe(body: dict, _=Depends(_require_admin)):
    """Regelprobe starten (regel_probe.py) — für ein Postfach (Knopf im
    Gesundheitsstatus) oder mehrere (Schnellaktion der Liste). Antwortet sofort;
    die Proben laufen im Hintergrund, Fortschritt über `…/regel-probe/status`.

    Nicht aktive Postfächer werden hier schon aussortiert (Grund je Adresse),
    Hybrid-Nutzer nicht: Sie gehen über Exchange lokal (regel_probe._plan),
    und wo das nicht geht, hält die Probe fest, warum (`entfaellt`)."""
    import regel_probe
    roh = body.get("emails")
    if not isinstance(roh, list) or not roh:
        return JSONResponse({"ok": False, "error": "Keine Postfächer angegeben."}, status_code=400)
    adressen: list[str] = []
    for a in roh:
        a = str(a or "").strip().lower()
        if "@" in a and a not in adressen:
            adressen.append(a)
    if not adressen or len(adressen) > regel_probe.SAMMEL_MAX:
        return JSONResponse({"ok": False, "error": f"1 bis {regel_probe.SAMMEL_MAX} Postfächer."},
                            status_code=400)
    abgelehnt: dict[str, str] = {}
    zulassen: list[str] = []
    for a in adressen:
        grund = await asyncio.to_thread(regel_probe.nicht_moeglich, a)
        if grund and not regel_probe.entfaellt(grund):
            abgelehnt[a] = grund
        else:
            zulassen.append(a)
    erg = regel_probe.starten(zulassen) if zulassen else {"gestartet": [], "laufen_schon": []}
    log.info("Regelprobe angefordert: %d gestartet, %d laufen schon, %d abgelehnt",
             len(erg["gestartet"]), len(erg["laufen_schon"]), len(abgelehnt))
    return {"ok": True, **erg, "abgelehnt": abgelehnt}


@router.get("/api/mailboxes/regel-probe/status")
async def api_regel_probe_status(_=Depends(_require_admin)):
    import regel_probe
    return regel_probe.stand()


def _dyn_felder() -> list[dict]:
    import dynamische_gruppen
    return dynamische_gruppen.felder()


def _dyn_vergleiche() -> list[dict]:
    import dynamische_gruppen
    return [{"value": k, "label": v, "ohne_wert": k in dynamische_gruppen.OHNE_WERT}
            for k, v in dynamische_gruppen.VERGLEICHE.items()]


@router.get("/mailboxes", response_class=HTMLResponse)
async def mailboxes_page(request: Request, user: str = Depends(_require_admin)):
    import signature_engine as _sig_engine
    import mailbox_migrate
    # Vorlagen nach Art für die typgefilterten Zuweisungs-Dropdowns
    # (Signatur/Banner/Disclaimer). Die Signaturliste steckt darin als
    # templates_by_kind["signatur"] — daraus speist sich sig/min/addin im Frontend.
    templates_by_kind = _sig_engine.templates_nach_art()
    # Billige Prüfung, ob die Umstellung auf dauerhafte Anker noch aussteht:
    # nur die vorhandenen Schlüssel ansehen, KEIN EXO-Abruf. Der teure Teil
    # (Live-Abgleich) passiert erst, wenn jemand die Vorschau anfordert.
    #
    # `mailbox_migrate` braucht eine Bedienung in der Oberfläche — ohne sie
    # wäre die Umstellung für jeden unerreichbar, der sie braucht.
    altbestand = sum(1 for k in (settings_store.get("MAILBOX_CONFIG") or {})
                     if mailbox_migrate._is_email_key(k))
    return templates.TemplateResponse(
        request=request, name="mailboxes.html",
        context={"active": "mailboxes",
                 "templates_by_kind": templates_by_kind,
                 "gateway_name": _gateway_name(),
                 "migration_offen": altbestand,
                 # Postfächer über der Obergrenze der Add-in-Messung — nie still (addin_laufzeit).
                 "laufzeit_nicht_gemessen": __import__("addin_laufzeit").nicht_gemessen(),
                 "addin_enabled": bool(settings_store.get("ADDIN_ENABLED")),
                 # Festschreiben je Ebene (policies._schalter) — für die Hinweistexte.
                 "richtlinie_standard_fest": _pol._schalter()[1],
                 "richtlinie_gruppe_fest": _pol._schalter()[0],
                 # Die OOF-/Kalender-Betreiberschalter sind auf /abwesenheit umgezogen.
                 "self_service_enabled": settings_store.get("SELF_SERVICE_ENABLED") is True,
                 "self_template_groups": settings_store.get("SELF_TEMPLATE_GROUPS") or [],
                 "zeitfenster_gruppen": [str(r["ziel"])[7:] for r in settings_store.get("NOTBETRIEB_REGELN") or []
                                         if isinstance(r, dict) and str(r.get("ziel") or "").startswith("gruppe:")],
                 "self_template_kategorien": settings_store.get("SELF_TEMPLATE_KATEGORIEN") or [],
                 # Postfächer mit `self_templates: true` (selfservice._darf_vorlagen_waehlen)
                 # — die Zustandszeile darf sonst „niemand“ melden, obwohl jemand darf.
                 "self_template_einzeln": sum(
                     1 for e in (settings_store.get("MAILBOX_CONFIG") or {}).values()
                     if isinstance(e, dict) and e.get("self_templates") is True),
                 "internal_group_names": sorted(gruppen.interne_gruppen().keys()),
                 "gruppe_alle": gruppen.ALLE,
                 # Regel-Editor der dynamischen Gruppen: Felder aus der EINEN
                 # Liste (graph_client.CUSTOM_VAR_ENTRA_FIELDS) + Gateway-Felder.
                 "dyn_felder": _dyn_felder(),
                 "dyn_vergleiche": _dyn_vergleiche(),
                 "group_vars": settings_store.get("GROUP_VARS") or {},
                 # Namen der definierten eigenen Variablen — im Gruppen-Dialog nur
                 # noch auswählbar (keine frei getippten Namen → keine Kollisionen).
                 "custom_var_names": [cv["name"] for cv in
                                      (settings_store.get("CUSTOM_TEMPLATE_VARS") or [])
                                      if isinstance(cv, dict) and cv.get("name")]},
    )
