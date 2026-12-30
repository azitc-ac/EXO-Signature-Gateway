"""Self-Service: Postfach-Nutzer verwalten ihre EIGENE Abwesenheit und ihre
eigene Standard-Signaturvorlage — ohne Admin-Zugang.

Hintergrund: Der native Outlook-OOF-Dialog rendert die Vorschau kaputt (WordMail-
Spaltenkollaps), obwohl das Ergebnis gut ist — irreführend. Diese Seite zeigt
die KORREKTE Vorschau (dieselbe Pipeline wie /preview) und erlaubt An/Aus,
Zeitraum und Vorlagenwahl.

⚠️ SICHERHEIT: Jede Aktion bezieht sich ausschliesslich auf die Adresse aus der
Sitzung (`_require_self` → Token-Identität). Ein `email`-Parameter wird NIE
akzeptiert — sonst könnte Nutzer A das Postfach von Nutzer B verändern.

⚠️ FREIGABE: Schreibende Aktionen nur, wenn der Betreiber `SELF_SERVICE_ENABLED`
gesetzt hat. Ist es aus, ist die Seite reine Anzeige/Vorschau.
"""
from __future__ import annotations

from urllib.parse import quote, urlsplit

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

import settings_store
import signature_engine
import mailbox_match
import graph_client
import abwesenheit
import aussenadresse
import gruppen
import policies as _policies
from webui.deps import templates, log, _gateway_name, _get_session_user, _require_self

router = APIRouter()

_NO_STORE = "no-store, no-cache, must-revalidate, max-age=0"


def _freigeschaltet() -> bool:
    return settings_store.get("SELF_SERVICE_ENABLED") is True


STANDARD = _policies.STANDARD_WAHL   # „folgt dem Standard" — EINE Quelle in policies.py

# Wahl-Slot → Vorlagen-Art (Antwort-Signatur wählt aus den Signaturen).
_SLOT_ART = {"sig": "signatur", "min": "signatur", "oof": "oof"}


def _darf_vorlagen_waehlen(email: str) -> bool:
    """Darf dieser Nutzer überhaupt Vorlagen selbst WÄHLEN? Standard: NEIN.

    Freischaltbar pro Postfach (`MAILBOX_CONFIG[...]["self_templates"]=true`) ODER
    pro interner Gruppe (`SELF_TEMPLATE_GROUPS`). WELCHE Kategorien dann wählbar
    sind, regelt `_waehlbar()`. An/Aus der Abwesenheit und der Zeitraum sind davon
    unabhängig. Server-seitig durchgesetzt, nie dem Client geglaubt."""
    mb_all = settings_store.get("MAILBOX_CONFIG") or {}
    sender_cfg = mailbox_match.match_sender(mb_all, email)
    if sender_cfg.get("self_templates") is True:
        return True
    freigabe_gruppen = settings_store.get("SELF_TEMPLATE_GROUPS") or []
    if freigabe_gruppen:
        key = mailbox_match.match_sender_key(mb_all, email)
        intern = gruppen.interne_gruppen()
        for g in freigabe_gruppen:
            if key and key in (intern.get(g) or []):
                return True
    return False


def _freigegeben(email: str) -> dict[str, bool]:
    """{slot: freigegeben} für sig/min/oof — Postfach/Gruppe freigeschaltet UND die
    Kategorie betreiberweit in `SELF_TEMPLATE_KATEGORIEN` (z.B. Signatur frei,
    Abwesenheit fest). Ohne Festschreibung — die zieht `_waehlbar` ab."""
    darf = _darf_vorlagen_waehlen(email)
    kat = list(settings_store.get("SELF_TEMPLATE_KATEGORIEN") or [])
    if not abwesenheit.fuer_postfach(email):
        kat = [k for k in kat if k != "oof"]   # Abwesenheit ausgeblendet → nicht wählbar
    return {slot: bool(darf and slot in kat) for slot in _SLOT_ART}


def _waehlbar(email: str) -> dict[str, bool]:
    """{slot: darf wählen} — freigegeben (`_freigegeben`) UND nicht fest
    (`policies.festgeschrieben`: Gruppen-Regel oder Standardrichtlinie, je
    nach Schalter). Ein gesperrter
    Slot ist damit für Anzeige UND Speichern nicht wählbar; geschickte Werte
    verwirft `_wahl_ins_eintrag`, die ruhende Wahl im Eintrag bleibt."""
    frei = _freigegeben(email)
    fest = _policies.festgeschrieben(email) if any(frei.values()) else {}
    return {slot: frei[slot] and slot not in fest for slot in frei}


def _wahl_ins_eintrag(eintrag: dict, wahl, waehlbar: dict, by_kind: dict) -> None:
    """Schreibt die Vorlagenwahl des Nutzers in seinen Postfach-Eintrag (in place).

    Nur freigegebene Kategorien (`waehlbar`); nicht geschickte bleiben unverändert.
    STANDARD → Feld entfernen (folgt Gruppe/global), "" → ausdrücklich keine
    (nicht bei der Signatur), sonst eine Vorlage der PASSENDEN Art — sonst 400:
    ein Nutzer könnte per Hand z.B. einen Disclaimer oder eine Nutzer-Mail als
    Signatur eintragen.

    Banner, Disclaimer und Add-in-Auswahl sind hier nicht wählbar (nur in der
    Postfachliste). Eine Signaturwahl lässt Banner und Disclaimer der
    Richtlinie unberührt.
    """
    if not isinstance(wahl, dict):
        raise HTTPException(400, "Ungültige Vorlagenwahl")
    for slot, art in _SLOT_ART.items():
        if not waehlbar.get(slot) or slot not in wahl:
            continue
        wert = wahl.get(slot)
        wert = wert.strip() if isinstance(wert, str) else STANDARD
        feld = _policies.SLOT_FELD[slot]
        if wert == STANDARD or (slot == "sig" and not wert):
            eintrag.pop(feld, None)
        elif wert == "" or wert in by_kind.get(art, []):
            eintrag[feld] = wert
        else:
            raise HTTPException(400, f"Unbekannte Vorlage: {wert}")


def _effektive_vorlagen(email: str) -> tuple[str, str]:
    """(oof_template, sig_template), die dem Postfach aktuell ZUGEWIESEN sind — für
    Vorbelegung und Vorschau, wenn der Nutzer nicht selbst wählen darf."""
    v = _policies.aufloesen(email)
    return v["oof"], v["sig"]


# Ankündigungs-Einstellungen schreiben: EINE Quelle in abwesenheit.py (Self + Admin).
_ankuendigung_ins_eintrag = abwesenheit.ankuendigung_ins_eintrag


def _postfach(email: str) -> tuple[str, dict]:
    """(config_key, sender_cfg) für die EIGENE Adresse. 403, wenn das Postfach im
    Gateway nicht verwaltet wird (Self-Service gilt nur für aktivierte Postfächer)."""
    cfg = settings_store.get("MAILBOX_CONFIG") or {}
    key = mailbox_match.match_sender_key(cfg, email)
    if not key or key not in cfg:
        raise HTTPException(403, "Für dieses Postfach ist kein Self-Service verfügbar.")
    return key, dict(cfg[key])


# Zeitraum-Eingabe ↔ Graph-Setting: EINE Quelle in abwesenheit.py, von Self-Service
# UND Admin-Dashboard genutzt (sonst driften zwei Zeitzonen-Umrechnungen).
_als_utc = abwesenheit.als_utc
_synth_setting = abwesenheit.synth_setting


async def _render_oof_fuer(email: str, oof_tpl: str, status: str, start: str, ende: str,
                           start_zeit: str = "", ende_zeit: str = "",
                           token: str | None = None,
                           announce: dict | None = None,
                           mit_anhang: bool = True) -> tuple[str, str, str]:
    """(html_intern, html_extern, txt) der Abwesenheit für die eigene Adresse — wie
    im Betrieb (inkl. Ankündigung künftiger Abwesenheiten, falls die Vorlage sie
    nutzt; die Ankündigung steht ggf. nur im internen Text). Ohne `token` wird keine
    Ankündigung gelesen (reine Vorschau ohne Kalenderzugriff). `announce`
    überschreibt die gespeicherten Ankündigungs-Felder für die Live-Vorschau."""
    if not oof_tpl:
        return "", "", ""
    user_data = await graph_client.get_user(email)
    synth = _synth_setting(status or "scheduled", start, ende, start_zeit, ende_zeit)
    z = abwesenheit.zeitraum(synth)
    _key, cfg = _postfach(email)
    if announce is not None:
        cfg = dict(cfg)
        _ankuendigung_ins_eintrag(cfg, announce)
    html, html_extern = await abwesenheit.render_intern_extern(
        user_data, email, token, oof_tpl, cfg, abwesenheit._state(), z.de, z.ab, z.bis,
        mit_anhang=mit_anhang, period=z.en)
    _h, txt = abwesenheit.render_oof(user_data, oof_tpl, z.de, z.ab, z.bis, period=z.en)
    return html, html_extern, txt


# ── Seite ──────────────────────────────────────────────────────────────────────

@router.get("/self", response_class=HTMLResponse)
async def self_page(request: Request):
    # Die SEITE ist öffentlich (wie das Add-in-Compose): WebView-/Browser-Navigation
    # kann keinen Auth-Header mitgeben. Die Identität klärt das JS über die
    # API-Endpunkte (Cookie im Browser bzw. X-Addin-Session im Add-in); ohne
    # gültige Sitzung liefern die APIs 401 und die Seite leitet zur Anmeldung.
    # ?host=teams: als Tab in der linken Leiste (Teams-App-Paket, contentUrl).
    # Dann lädt die Seite TeamsJS und meldet sich darüber an.
    # Tab UND Aufgabenbereich des Knopf-Add-ins (dieselbe Adresse /self, ohne
    # Kennzeichen — das Manifest bleibt unverändert): MSAL + NAA-Angaben für die
    # stille Anmeldung über das Konto des Hosts (auf dem Handy der
    # Authenticator); im Aufgabenbereich für Konten auf Exchange lokal zusätzlich
    # das Exchange-Identitätstoken (identkopf). Ablauf: static/addin_anmeldung.js.
    # Das Fenster bleibt der Rückfall. Im eigenen Browserfenster bleibt alles
    # ungenutzt (kein Office-Host, kein Tab).
    from webui.routen.addin import TEAMSJS_SRI, TEAMSJS_URL
    from webui.routen.addin_verfassen import naa_seitenangaben
    resp = templates.TemplateResponse(
        request=request, name="self.html",
        context={"gateway_name": _gateway_name(),
                 "im_teams": request.query_params.get("host") == "teams",
                 "enc": settings_store.get("ENC_TRIGGER") or "#enc",
                 "teamsjs_url": TEAMSJS_URL, "teamsjs_sri": TEAMSJS_SRI,
                 **naa_seitenangaben()},
    )
    resp.headers["Cache-Control"] = _NO_STORE   # in Outlook-WebView nie cachen
    return resp


@router.get("/self/rechtliches", response_class=HTMLResponse)
async def self_rechtliches(request: Request):
    """Datenschutz und Nutzung der Self-Service-App — öffentlich.

    Ziel der Pflichtlinks im Teams-Paket, solange der Betreiber keine eigenen
    Seiten einträgt. Muss ohne Anmeldung lesbar sein: Der Store zeigt die Links
    vor dem Hinzufügen.
    """
    return templates.TemplateResponse(
        request=request, name="self_rechtliches.html",
        context={"gateway_name": _gateway_name()})


# Nur für die Hilfe: Wer sich mit einem Konto des eigenen Tenants anmeldet, aber keine Rolle hat (Selbstbedienung aus oder
# Postfach nicht aktiviert), bekommt keine Sitzung des Gateways. Die Hilfe darf er trotzdem lesen.
HILFE_PFAD = "/self/hilfe"
HILFE_COOKIE = "gw_hilfe"
HILFE_ABSCHNITTE = frozenset({"signatur", "abwesenheit", "vertraulich", "unterschrift", "echt", "erneuern"})


def _hilfe_signierer():
    from itsdangerous import URLSafeTimedSerializer
    import sso
    return URLSafeTimedSerializer(sso._get_secret(), salt="self-hilfe")


def hilfe_bescheinigen(ziel: str, sicher: bool) -> RedirectResponse | None:
    """Nach geprüfter Anmeldung ohne Rolle: zurück zur Hilfe mit einem Keks, der nur dort gilt. None = anderes Ziel."""
    import sso
    if urlsplit(ziel).path != HILFE_PFAD:
        return None
    antwort = RedirectResponse(ziel, status_code=302)
    antwort.set_cookie(HILFE_COOKIE, _hilfe_signierer().dumps("hilfe"), max_age=sso.SESSION_TTL, path=HILFE_PFAD,
                       httponly=True, secure=sicher, samesite="lax")
    return antwort


def _darf_hilfe_lesen(request: Request) -> bool:
    import sso
    from itsdangerous import BadSignature
    if _get_session_user(request):
        return True
    try:
        return _hilfe_signierer().loads(request.cookies.get(HILFE_COOKIE) or "", max_age=sso.SESSION_TTL) == "hilfe"
    except BadSignature:                     # auch abgelaufen
        return False


@router.get("/self/hilfe", response_class=HTMLResponse)
async def self_hilfe(request: Request, zu: str = ""):
    """Infoseite für Mitarbeiter: was ein Signaturzertifikat ist, wie man vertraulich sendet, was die Mails bedeuten.
    Nur mit Microsoft-Anmeldung wie /self, meist ohne Eingabe; gelesen werden darf sie mit jedem Konto des Tenants.

    `zu` nennt den Abschnitt. Ein Anker (#…) erreicht den Server nicht und ginge bei der Anmeldung verloren."""
    zu = zu if zu in HILFE_ABSCHNITTE else ""
    if not _darf_hilfe_lesen(request):
        ziel = quote(HILFE_PFAD + (f"?zu={zu}" if zu else ""), safe="")
        # Ohne eingerichtete Microsoft-Anmeldung bleibt die Anmeldeseite, sie nennt den Grund.
        weg = "/auth/login/microsoft" if (settings_store.get("BOOTSTRAP_CLIENT_ID") or "").strip() else "/auth/login"
        return RedirectResponse(f"{weg}?next={ziel}", status_code=302, headers={"Cache-Control": _NO_STORE})
    if zu:
        return RedirectResponse(f"{HILFE_PFAD}#{zu}", status_code=302, headers={"Cache-Control": _NO_STORE})
    return templates.TemplateResponse(
        headers={"Cache-Control": _NO_STORE},
        request=request, name="self_hilfe.html",
        context={"gateway_name": _gateway_name(), "portal": bool(settings_store.get("SECURE_PORTAL_ENABLED")),
                 "enc": settings_store.get("ENC_TRIGGER") or "#enc",
                 "verschluesselt": settings_store.get("SMIME_TAG_ENCRYPTED") or "verschlüsselt",
                 "host": urlsplit(aussenadresse.basis()).hostname or request.url.hostname or "",
                 "unbestaetigt": settings_store.get("SMIME_TAG_UNBESTAETIGT") or settings_store.DEFAULTS["SMIME_TAG_UNBESTAETIGT"]})


# ── Daten ──────────────────────────────────────────────────────────────────────

@router.get("/api/self/context")
async def self_context(email: str = Depends(_require_self)):
    """Aktueller Stand + Auswahlmöglichkeiten für das EIGENE Postfach."""
    key, cfg = _postfach(email)
    by_kind = signature_engine.templates_nach_art()
    waehlbar = _waehlbar(email)
    ohne_sperre = _freigegeben(email)
    oof_eff, sig_eff = _effektive_vorlagen(email)
    # Festgeschriebene Slots, die der Nutzer sonst wählen dürfte: Die Seite zeigt
    # dort statt der Auswahl „von deiner Organisation festgelegt: X“.
    aufgeloest = _policies.aufloesen(email)
    fest = {s: aufgeloest[s] for s in _SLOT_ART if ohne_sperre[s] and not waehlbar[s]}
    ank = abwesenheit._ankuendigung_einstellungen(cfg)
    std = _policies.standards(email)
    # Je Postfach: Hybrid-Nutzer ohne Anbindung an Exchange lokal haben keine
    # erreichbare Abwesenheit (abwesenheit.fuer_postfach).
    abw = abwesenheit.fuer_postfach(email)
    daten = {
        "email": email,
        "freigeschaltet": _freigeschaltet(),
        "abwesenheit_aktiv": abw,
        # Hängt das Gateway die Signatur unter die Abwesenheitsnotiz? Dann gilt
        # die Signaturwahl auch dort — die Seite sagt es dazu.
        "oof_mit_signatur": bool(abw
                                 and settings_store.get("OOO_APPEND_SIGNATURE")),
        # Ebenso Banner und Disclaimer (OOO_APPEND_BANNER/_DISCLAIMER,
        # abwesenheit._oof_anhang).
        "oof_mit_banner": bool(abw
                               and settings_store.get("OOO_APPEND_BANNER")),
        "oof_mit_disclaimer": bool(abw
                                   and settings_store.get("OOO_APPEND_DISCLAIMER")),
        "darf_vorlagen": any(waehlbar.values()),
        "waehlbar": waehlbar,            # {sig, min, oof: bool}
        "fest": fest,                    # {slot: vorlage} — von einer Gruppe festgeschrieben
        "oof_template": oof_eff,         # wirksam (für Vorschau/Anzeige)
        "sig_template": sig_eff,
        # Wirksame Antwort-Signatur (policies.aufloesen) — für den Reiter als
        # reine Ansicht, wenn sie weder wählbar noch festgeschrieben ist
        # "" = keine, dann entfällt der Reiter.
        "min_template": aufgeloest.get("min", ""),
        # Je Wahl-Slot: der Standard, den das Postfach ohne eigene Wahl bekäme, und
        # die eigene Wahl (STANDARD = keine eigene Wahl, "" = ausdrücklich keine).
        "standard": {s: std[s] for s in _SLOT_ART},
        "wahl": {s: (cfg.get(_policies.SLOT_FELD[s]) if _policies.hat_eigene_wahl(cfg, s) else STANDARD)
                 for s in _SLOT_ART},
        # Auswahllisten nur für freigegebene Kategorien.
        "listen": {s: (by_kind.get(art, []) if waehlbar[s] else [])
                   for s, art in _SLOT_ART.items()},
        "ooo": {"status": "disabled", "start": "", "ende": "",
                "start_zeit": "09:00", "ende_zeit": "17:00", "ganztaegig": True},
        # Ankündigung künftiger Abwesenheiten: nur relevant, wenn die zugewiesene
        # oof-Vorlage die Variable nutzt (sonst wirkt die Einstellung nicht).
        "announce_supported": abwesenheit.ankuendigung_moeglich(oof_eff),
        "announce": {"an": ank["an"], "mode": ank["mode"], "x": ank["x"],
                     "privat": ank["privat"], "extern": ank["extern"]},
        "zugriff": True,
        "geplant": cfg.get("abw_geplant") or None,       # verdrängter Zeitraum, siehe _geplant_merken
        "zustimmung": _zustimmung(cfg, email),
    }
    # Notfall-Zugang (Notbetrieb): eingerichtet? Die Karte führt zur Einrichtung
    # im Browser. Faktor-Datei mit Sperre → im Thread.
    # Die Karte ist ein Hinweis: Ist die Kopie gesperrt (nach jedem Neustart, bis die Passphrase eingegeben ist) oder
    # nicht lesbar, fehlt nur sie. Einrichten ginge dann ohnehin nicht.
    import notbetrieb_faktor
    import notbetrieb_schluessel
    try:
        daten["notfall"] = await asyncio.to_thread(notbetrieb_faktor.zugang, email)
    except notbetrieb_schluessel.Gesperrt:
        daten["notfall"] = None
    except Exception as exc:                                       # noqa: BLE001
        daten["notfall"] = None
        log.warning("self_context: Notfall-Zugang für %s nicht lesbar: %s", email, exc)
    # Aktuellen OOF-Status aus Exchange lesen (nur Anzeige — kein Schreibzugriff).
    try:
        if not abw:
            return JSONResponse(daten)
        token = await graph_client._acquire_token_async()
        if token:
            status_lese, setting = await abwesenheit._get_setting(email, token)
            if status_lese == "ok" and setting:
                daten["ooo"].update(_ooo_stand(setting))
                # Ohne zugewiesene Vorlage gilt der Text aus Outlook: zeigen, was andere wirklich bekommen.
                _intern, _extern = abwesenheit.bestehende_texte(setting)
                daten["ooo"]["text"] = "" if abwesenheit.text_fehlt("alwaysEnabled", _extern) else _extern
            elif status_lese == "kein_zugriff":
                daten["zugriff"] = False
    except Exception as exc:                                       # noqa: BLE001
        log.warning("self_context: OOF-Status lesen fehlgeschlagen für %s: %s", email, exc)
    return JSONResponse(daten)


def _zustimmung(cfg: dict, email: str) -> dict | None:
    """Zustimmung zum Signaturzertifikat für die eigene Seite, None = nichts zu zeigen."""
    import ca_backends
    import ca_mails
    import einwilligung
    import erneuerung_vorankuendigung
    adresse = _zustimmung_adresse(cfg, email)
    e, n = einwilligung.liegt_vor(adresse), einwilligung.nein_vom_inhaber(adresse)
    if not e:
        return ({"widerrufen_am": settings_store.ortsdatum(n.get("am", ""))}
                if n and n.get("art") == "widerrufen" else None)
    weg = ca_backends.get_backend(ca_backends.bezugsweg((settings_store.get("CA_USER_CONFIG") or {}).get(adresse)))
    return {"am": settings_store.ortsdatum(e.get("am", "")), "selbst": e.get("von") == "nutzer",
            "abschlussmail": ca_mails.fasst_zusammen(weg), "ablauf": erneuerung_vorankuendigung.aktueller_ablauf(adresse)}


def _zustimmung_adresse(cfg: dict, email: str) -> str:
    # Gespeichert wird unter der Hauptadresse des Postfachs, angemeldet ist der Nutzer mit seinem UPN.
    return (cfg.get("primary") or email).strip().lower()


@router.post("/api/self/zustimmung/widerrufen")
async def self_zustimmung_widerrufen(email: str = Depends(_require_self)):
    """Der Postfachinhaber nimmt seine Zustimmung zurück, auch eine, die die Verwaltung für ihn erteilt hat."""
    import ca_backends
    import einwilligung
    import notification
    if not _freigeschaltet():
        raise HTTPException(403, "Self-Service ist nicht freigeschaltet.")
    _key, cfg = _postfach(email)
    adresse = _zustimmung_adresse(cfg, email)
    if einwilligung.widerrufen(adresse, von="Postfachinhaber", durch_inhaber=True):
        weg = ca_backends.get_backend(ca_backends.bezugsweg((settings_store.get("CA_USER_CONFIG") or {}).get(adresse)))
        await asyncio.to_thread(notification.send_einwilligung_abgelehnt, adresse, weg.get_kurzname(), "widerrufen")
    return JSONResponse({"ok": True, "zustimmung": _zustimmung(cfg, email)})


_datum_zeit = abwesenheit.datum_zeit   # EINE Quelle in abwesenheit.py


def _ooo_stand(setting: dict) -> dict:
    """Status und Zeitraum aus den Postfacheinstellungen, so wie die Seite sie zeigt."""
    sd, sz = _datum_zeit(setting.get("scheduledStartDateTime"))
    ed, ez = _datum_zeit(setting.get("scheduledEndDateTime"))
    # Ganztägig, wenn lokal 00:00 bis 23:59 — sonst die echten Uhrzeiten.
    ganz = sz in ("", "00:00") and ez in ("", "23:59")
    return {"status": setting.get("status", "disabled"), "start": sd, "ende": ed, "ganztaegig": ganz,
            "start_zeit": "09:00" if ganz else sz or "09:00", "ende_zeit": "17:00" if ganz else ez or "17:00"}


def _geplant_merken(eintrag: dict, bisher: dict, status: str) -> dict | None:
    """Exchange kennt nur eine Abwesenheit: „ab sofort“ und „aus“ verdrängen einen geplanten Zeitraum. Er bleibt am
    Postfach gemerkt, damit die Seite ihn auf jedem Gerät wieder anbietet, bis ein neuer gespeichert wird oder er vorbei ist."""
    from datetime import datetime
    heute = datetime.now(settings_store.anzeige_zone()).strftime("%Y-%m-%d")
    if status == "scheduled":
        eintrag.pop("abw_geplant", None)
    elif bisher["status"] == "scheduled" and bisher["ende"] >= heute:
        eintrag["abw_geplant"] = {k: v for k, v in bisher.items() if k != "status"}
    if (eintrag.get("abw_geplant") or {}).get("ende", "") < heute:
        eintrag.pop("abw_geplant", None)
    return eintrag.get("abw_geplant")


def _ooo_veraltet(gesehen, jetzt: dict) -> bool:
    """Hat jemand die Abwesenheit geändert, seit die Seite sie geladen hat? Der Zeitraum zählt nur, wenn er gilt."""
    if not isinstance(gesehen, dict) or "status" not in gesehen:
        return False                                    # ältere Seite im Cache
    if gesehen["status"] != jetzt["status"]:
        return True
    felder = ["start", "ende", "ganztaegig"] + ([] if jetzt["ganztaegig"] else ["start_zeit", "ende_zeit"])
    return jetzt["status"] == "scheduled" and any(gesehen.get(f) != jetzt[f] for f in felder)


@router.get("/api/self/portal")
async def self_portal(email: str = Depends(_require_self)):
    """Eigene Portal-Nachrichten samt Verlauf. Nur, was das EIGENE Postfach gesendet hat; der Zugangsteil des Links
    (Token) geht nicht hinaus, die Seite braucht ihn nicht."""
    import portal_store
    # Index einmal, nicht je Nachricht (mailbox_match.build_key_index). Unbekannt ist nicht dasselbe wie gleich.
    index = mailbox_match.build_key_index(settings_store.get("MAILBOX_CONFIG") or {})
    meins = index.get(email)

    def _lesen() -> tuple[list[dict], int]:
        if not portal_store._DB_PATH.exists():
            return [], 0
        eigene = [m for m in portal_store.list_messages(beendete=True)
                  if (von := (m["sender_email"] or "").strip().lower()) == email or (meins and index.get(von) == meins)]
        return [{"empfaenger": m["recipient_email"], "betreff": m["subject"], "erstellt": settings_store.ortszeit(m["created_at"]),
                 "ablauf": settings_store.ortszeit(m["expires_at"]), "beendet": bool(m["deleted"]) or portal_store.is_expired(m),
                 "gelesen": bool(m["read_at"]), "beantwortet": bool(m["replied_at"]),
                 "gelesen_am": settings_store.ortszeit(m["read_at"]) if m["read_at"] else "",
                 "beantwortet_am": settings_store.ortszeit(m["replied_at"]) if m["replied_at"] else "",
                 "verlauf": [{"zeit": settings_store.ortszeit(e["zeit"]), "text": e["text"], "detail": e["detail"] if e["art"] == "geloescht" else "",
                              "falsch": e["art"] == "code_falsch"}
                             for e in portal_store.verlauf(m["token"])]}
                for m in eigene[:50]], len(eigene)
    nachrichten, gesamt = await asyncio.to_thread(_lesen)
    return JSONResponse({"ok": True, "nachrichten": nachrichten, "gesamt": gesamt},
                        headers={"Cache-Control": _NO_STORE})


@router.get("/api/self/preview")
async def self_preview(oof: str | None = None, sig: str | None = None, min: str | None = None,
                       status: str = "scheduled",
                       start: str = "", ende: str = "",
                       start_zeit: str = "", ende_zeit: str = "",
                       ank_an: str = "1", ank_mode: str = "anzahl", ank_x: str = "3",
                       ank_privat: str = "1", ank_extern: str = "0",
                       email: str = Depends(_require_self)):
    """Korrekte, VOLLSTÄNDIGE Vorschau fürs eigene Postfach — mit den noch
    ungespeicherten Auswahlen.

    `sig`/`min`/`oof` sind die Werte der Auswahllisten (STANDARD = Standard,
    "" = keine), so wie sie gespeichert würden; sie zählen nur für Slots, die
    der Nutzer wählen darf (`_waehlbar`). Was daraus wird, entscheidet der
    Server mit DERSELBEN Funktion wie der Mailweg (vorschau.zusammenstellen →
    policies.entscheiden): `neu` (neue Mail) und `antwort` (Antwort in einer
    Kette, in der das Postfach schon signiert hat) sind fertige Ergebnisse,
    Banner und Disclaimer schon dort angehängt, wo der Mailweg sie anhängt.

    Die Seite rechnet die wirksame Vorlage NICHT selbst nach: Ein eigener
    Nachbau ergäbe für einen Slot, den der Nutzer weder wählen darf noch
    festgeschrieben bekommt, "" — „Keine Antwort-Signatur“, obwohl die
    Richtlinie eine liefert —, und Banner und Disclaimer stünden bei Antworten
    immer bzw. nie darunter, statt nach KETTE_BEHAELT.

    `sig_html`/`banner_html`/`disclaimer_html` sind die Teile unter der
    Abwesenheitsnotiz (abwesenheit.oof_anhang_teile — ohne Kampagne, die Notiz
    ist ein Schnappschuss); welche davon erscheinen, sagen OOO_APPEND_*
    (ctx.oof_mit_*). Die ank_*-Parameter spiegeln die noch ungespeicherten
    Ankündigungs-Einstellungen in die Vorschau."""
    import vorschau
    _key, cfg = _postfach(email)
    wahl = {slot: wert for slot, wert in (("sig", sig), ("min", min), ("oof", oof))
            if wert is not None}
    _wahl_ins_eintrag(cfg, wahl, _waehlbar(email), signature_engine.templates_nach_art())
    mailbox_cfg = settings_store.get("MAILBOX_CONFIG") or {}
    oof_tpl = _policies.aufloesen(email, mailbox_cfg, cfg)["oof"]
    # Token (best effort), damit die Vorschau die Ankündigung mitzeigt, falls die
    # Vorlage sie nutzt. Ohne Token zeigt die Vorschau den Text ohne Ankündigung.
    token = await graph_client._acquire_token_async()
    announce = {"an": ank_an != "0", "mode": ank_mode, "x": ank_x,
                "privat": ank_privat != "0", "extern": ank_extern == "1"}
    # mit_anhang=False: Die Seite setzt die Teile unter der Notiz selbst darunter
    # (self.html, nach ctx.oof_mit_*) — mit Anhang stünden sie doppelt.
    oof_html, _oof_extern, oof_txt = await _render_oof_fuer(
        email, oof_tpl, status, start, ende, start_zeit, ende_zeit, token, announce,
        mit_anhang=False)
    user_data = await graph_client.get_user(email)
    oof_teile = abwesenheit.oof_anhang_teile(user_data, email, mailbox_cfg, cfg)
    faelle = {}
    for fall in ("neu", "antwort"):
        erg = await vorschau.zusammenstellen(email, fall, sender_cfg=cfg)
        faelle[fall] = {"html": erg["html"], "txt": erg["txt"],
                        "signatur_unterdrueckt": erg["signatur_unterdrueckt"],
                        "grund": erg["grund"], "grund_text": erg["grund_text"],
                        "teile": [{k: t[k] for k in ("slot", "name", "vorlage", "quelle", "fest")}
                                  for t in erg["teile"]]}
    return JSONResponse({"oof_html": oof_html, "oof_txt": oof_txt,
                         "sig_html": oof_teile.get("sig", ("", ""))[0],
                         "sig_txt": oof_teile.get("sig", ("", ""))[1],
                         "banner_html": oof_teile.get("banner", ("", ""))[0],
                         "disclaimer_html": oof_teile.get("disclaimer", ("", ""))[0],
                         **faelle})


# ── Speichern ──────────────────────────────────────────────────────────────────

# Bereich (Reiter) → Wahl-Slot, den sein Knopf speichert. None = alles (Altform).
_BEREICHE = {None: None, "abwesenheit": "oof", "signatur": "sig", "antwort": "min"}


async def _wahl_speichern(email: str, wahl, bereich: str) -> JSONResponse:
    """Nur die Vorlagenwahl EINES Reiters (Signatur bzw. Antwort-Signatur) —
    Abwesenheit und Ankündigung bleiben unberührt.

    Ändert sich die Signatur und hängt das Gateway sie unter die
    Abwesenheitsnotiz, wird deren Text in Exchange sofort neu gesetzt (Status
    und Zeitraum unverändert) — sonst stünde dort bis zum nächsten Abgleich die
    alte Signatur, und ohne zentralen Abgleich bis zum nächsten Speichern der
    Abwesenheit."""
    slot = _BEREICHE[bereich]
    if not isinstance(wahl, dict) or slot not in wahl:
        raise HTTPException(400, "Keine Auswahl übermittelt")
    if not _waehlbar(email).get(slot):
        if slot in _policies.festgeschrieben(email):
            raise HTTPException(403, "Diese Vorlage legt deine Organisation fest.")
        raise HTTPException(403, "Diese Auswahl ist für dein Postfach nicht freigegeben.")
    key, _cfg = _postfach(email)

    def _setzen(voll):
        eintrag = dict(voll.get(key, {}))
        _wahl_ins_eintrag(eintrag, {slot: wahl[slot]}, _waehlbar(email),
                          signature_engine.templates_nach_art())
        voll[key] = eintrag
    settings_store.aendern("MAILBOX_CONFIG", _setzen, nur_bei_aenderung=False)
    log.info("Self-Service: %s hat die Vorlagenwahl %s gesetzt", email, slot)
    oof_neu = None
    if slot == "sig" and abwesenheit.fuer_postfach(email) and settings_store.get("OOO_APPEND_SIGNATURE"):
        oof_neu = await _oof_text_auffrischen(email)
    return JSONResponse({"ok": True, "oof_aufgefrischt": oof_neu})


async def _oof_text_auffrischen(email: str) -> bool:
    """Text der Abwesenheitsnotiz in Exchange neu rendern und setzen — Status
    und Zeitraum aus Exchange übernehmen, nicht anfassen. Best effort: Ein
    Fehler hier macht die gespeicherte Signaturwahl nicht ungültig."""
    try:
        oof_tpl, _sig = _effektive_vorlagen(email)
        if not oof_tpl:
            return False
        token = await graph_client._acquire_token_async()
        if not token:
            return False
        status_lese, setting = await abwesenheit._get_setting(email, token)
        if status_lese != "ok" or setting is None:
            return False
        z = abwesenheit.zeitraum(setting)
        _k, cfg = _postfach(email)
        user_data = await graph_client.get_user(email)
        html, html_extern = await abwesenheit.render_intern_extern(
            user_data, email, token, oof_tpl, cfg, abwesenheit._state(), z.de, z.ab, z.bis,
            period=z.en)
        await abwesenheit._patch_setting(email, token, setting, html, html_extern=html_extern)
        return True
    except Exception as exc:                                       # noqa: BLE001
        log.warning("Self-Service: Abwesenheitstext nach Signaturwechsel nicht gesetzt (%s): %s",
                    email, exc)
        return False


@router.post("/api/self/save")
async def self_save(request: Request, email: str = Depends(_require_self)):
    """Eigene Abwesenheit + Signaturvorlage setzen. Nur bei Freigabe."""
    if not _freigeschaltet():
        raise HTTPException(403, "Self-Service ist derzeit nicht freigeschaltet.")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Ungültige Anfrage")
    # Je Reiter ein Speichern-Knopf: Er sichert NUR seinen Bereich. Ohne
    # `bereich` (ältere Seite im Cache) gilt wie bisher alles auf einmal.
    bereich = body.get("bereich")
    if not (bereich is None or isinstance(bereich, str)) or bereich not in _BEREICHE:
        raise HTTPException(400, "Unbekannter Bereich")
    if bereich in ("signatur", "antwort"):
        return await _wahl_speichern(email, body.get("wahl") or {}, bereich)
    status = (body.get("oof_status") or "disabled").strip()
    start = (body.get("oof_start") or "").strip()
    ende = (body.get("oof_ende") or "").strip()
    # Uhrzeiten nur, wenn NICHT ganztägig (Checkbox) — sonst leer → ganzer Tag.
    ganztaegig = body.get("ganztaegig", True) is not False
    start_zeit = "" if ganztaegig else (body.get("start_zeit") or "").strip()
    ende_zeit = "" if ganztaegig else (body.get("ende_zeit") or "").strip()
    if status not in ("disabled", "alwaysEnabled", "scheduled"):
        raise HTTPException(400, "Ungültiger Status")
    # Vor JEDEM Schreiben prüfen — sonst stünde die Vorlagenwahl schon in der
    # Konfiguration, während die Abwesenheit abgelehnt wird.
    _fehler = abwesenheit.zeitraum_fehler(_synth_setting(status, start, ende, start_zeit, ende_zeit))
    if _fehler:
        raise HTTPException(400, _fehler)

    # Den Stand in Exchange zuerst lesen: Scheitert das oder hat ein anderes Fenster ihn geändert, wird nichts geschrieben.
    mit_exchange = abwesenheit.fuer_postfach(email)
    if mit_exchange:
        token = await graph_client._acquire_token_async()
        if not token:
            raise HTTPException(503, "Kein Graph-Zugriff möglich.")
        status_lese, setting = await abwesenheit._get_setting(email, token)
        if status_lese == "kein_zugriff":
            raise HTTPException(403, abwesenheit.zugriff_meldung(email))
        if status_lese != "ok" or setting is None:
            raise HTTPException(502, "Postfacheinstellungen nicht lesbar.")
        if _ooo_veraltet(body.get("stand"), jetzt := _ooo_stand(setting)):
            return JSONResponse({"ok": False, "ooo": jetzt, "detail":
                                 "Deine Abwesenheit wurde inzwischen an anderer Stelle geändert, oben steht der neue Stand. "
                                 "Es wurde nichts gespeichert. Soll deine Auswahl gelten, klick noch einmal auf „Speichern“."}, 409)

    # 1) Postfach-eigene Einstellungen schreiben — in EINEM Schreibvorgang:
    #    (a) Vorlagenwahl NUR, wenn für dieses Postfach freigeschaltet (Standard:
    #        nein; server-seitig durchgesetzt, egal was der Client schickt), und
    #    (b) die Ankündigungs-Einstellungen (an/aus, Umfang, privat, extern) — die
    #        sind unabhängig von der Vorlagenwahl, denn die Abwesenheit selbst darf
    #        der Nutzer ohnehin steuern.
    #    Feste Slots nimmt _wahl_ins_eintrag nicht an (_waehlbar).
    key, _cfg = _postfach(email)
    wahl = body.get("wahl") or {}
    if bereich == "abwesenheit" and isinstance(wahl, dict):
        wahl = {k: v for k, v in wahl.items() if k == "oof"}

    def _setzen(voll):
        eintrag = dict(voll.get(key, {}))
        _wahl_ins_eintrag(eintrag, wahl, _waehlbar(email),
                          signature_engine.templates_nach_art())
        _ankuendigung_ins_eintrag(eintrag, body.get("announce") or {})
        voll[key] = eintrag
    settings_store.aendern("MAILBOX_CONFIG", _setzen, nur_bei_aenderung=False)
    oof_tpl, _sig = _effektive_vorlagen(email)

    # Funktion „Zentrale Abwesenheiten" aus → Exchange nicht anfassen (die
    # Abwesenheit ist dann weder sichtbar noch Sache des Gateways).
    if not mit_exchange:
        log.info("Self-Service: %s hat Vorlagen gesetzt (Abwesenheit ausgeschaltet oder "
                 "Hybrid-Nutzer ohne Anbindung an Exchange lokal)", email)
        return JSONResponse({"ok": True})

    # 2) Abwesenheit bei Exchange setzen (Status + Zeitraum + korrekt gerenderter
    #    Text), damit es sofort wirkt — nicht erst beim nächsten Poll.
    # On-demand: Kalender-Cache ZUERST auffrischen (nur wenn das Postfach überhaupt
    # Kalenderdaten braucht — Vorlagen-Nutzungs-Gate), damit die gleich gerenderte
    # Ankündigung schon die aktuellen Termine zeigt und der nächste Poll nichts
    # Veraltetes findet.
    try:
        _k, _cfg = _postfach(email)
        if abwesenheit._braucht_kalender(_cfg, oof_tpl):
            st = abwesenheit._state()
            await abwesenheit.kalender_fenster(email, token, st, force=True)
            abwesenheit._state_speichern(st)
    except Exception as exc:                                       # noqa: BLE001
        log.warning("self_save: Kalender-Cache-Refresh fehlgeschlagen für %s: %s", email, exc)

    synth = _synth_setting(status, start, ende, start_zeit, ende_zeit)
    if oof_tpl:
        html, html_extern, _txt = await _render_oof_fuer(
            email, oof_tpl, status, start, ende, start_zeit, ende_zeit, token)
    else:
        html, html_extern = abwesenheit.bestehende_texte(setting)
    if fehlt := abwesenheit.text_fehlt(status, html, html_extern):
        raise HTTPException(400, fehlt)
    try:
        await abwesenheit._patch_setting(
            email, token, setting, html, html_extern=html_extern,
            status=status,
            start=synth.get("scheduledStartDateTime"),
            ende=synth.get("scheduledEndDateTime"),
        )
    except Exception as exc:                                       # noqa: BLE001
        log.warning("self_save: OOF-PATCH fehlgeschlagen für %s: %s", email, exc)
        raise HTTPException(502, "Abwesenheit konnte bei Exchange nicht gesetzt werden.")
    log.info("Self-Service: %s hat Abwesenheit (status=%s) + Vorlagen gesetzt", email, status)
    gemerkt: list = []

    def _plan(voll):                                     # erst nach dem Setzen in Exchange, sonst böte die Seite Geltendes an
        eintrag = dict(voll.get(key, {}))
        gemerkt.append(_geplant_merken(eintrag, jetzt, status))
        if eintrag != voll.get(key, {}):
            voll[key] = eintrag
    settings_store.aendern("MAILBOX_CONFIG", _plan)
    return JSONResponse({"ok": True, "geplant": gemerkt[-1] if gemerkt else None})
