"""Routen des Outlook-Add-ins.

AUFBAU EINES ROUTENMODULS
-------------------------
    router = APIRouter()          hier, NICHT `app`
    from webui.deps import …      nur das Fundament, nie `webui.app`
    app.py:  app.include_router(addin.router)

Die Routen sind ABSICHTLICH ohne Anmeldung: Signaturen sind nicht vertraulich,
und das Add-in ruft sie aus Outlook heraus auf. `/api/addin/*` prüft die
Sitzung dagegen sehr wohl — dort geht es um die Zuordnung zum Postfach.
"""
from __future__ import annotations

import asyncio
import json as _json_mod
import re as _re
import uuid as _uuid
from xml.sax.saxutils import escape as _xml_escape
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

import addin_umstieg
import config
import graph_client
import mail_processor
import mailbox_match
import settings_store
import sig_thread
import pkce as pkce_mod
import signature_engine
import sso as sso_mod

from webui.deps import (
    client_ip,
    templates, log, _gateway_name, _check_auth, _require_admin, _require_self,
    _get_session_role,
)
# Liegt in `hilfen.py`, weil weitere Routenmodule (Verfassen-Add-in,
# Anmeldung) die Adresse ebenfalls brauchen.
from webui.hilfen import _addin_base_url

router = APIRouter()


def _addin_postfach(request: Request, email: str, user: str) -> str:
    """Postfach, für das die Verfassen-Taskpane Signatur/Vorlagen abfragt.

    Die Taskpane meldet Postfach-Nutzer mit der Self-Service-Rolle an.
    `_check_auth` weist ROLE_SELF mit 403 ab und taugt hier deshalb nicht —
    es genügt jede gültige Sitzung; eine
    Self-Sitzung bekommt aber ausschliesslich das EIGENE Postfach, nie das
    eines anderen (sonst läse Nutzer A die Daten von Nutzer B).
    """
    email = (email or "").strip().lower()
    if _get_session_role(request) == sso_mod.ROLE_SELF and email and email != user:
        # Dasselbe Postfach unter anderer Adresse: Outlook nennt die Hauptadresse
        # (userProfile.emailAddress), die Anmeldung den UPN — weicht der ab
        # (etwa Anmeldung als Kurzform, Outlook mit Vor- und Nachname), scheitert
        # ein reiner Textvergleich mit 403. Maßgeblich ist
        # der Postfach-Eintrag (ExchangeGuid samt bekannter Adressen) — dieselbe
        # Zuordnung, mit der Verfassen-Ereignis und Versand das Postfach finden.
        if mailbox_match.selbes_postfach(settings_store.get("MAILBOX_CONFIG") or {}, email, user):
            return email
        # Im Protokoll, damit eine 403 im Aufgabenbereich ohne Rückfrage zu deuten ist.
        log.warning("Add-in: %s fragt die Signatur von %s ab — als Self-Sitzung nur das "
                    "eigene Postfach erlaubt (403)", user, email)
        raise HTTPException(403, "Nur das eigene Postfach.")
    return email


def _lokal_gesehen(email: str, art: str, client: str = "") -> None:
    """Hybrid-Nutzer: Abruf merken — der einzige Beleg, dass die Bereitstellung
    in Exchange lokal wirkt (addin_verteilung.lokal_gesehen; Get-App gibt es dort
    nicht). Für EXO-Postfächer nichts: Deren Fassung liest die Postfachprüfung.
    EINE Stelle für Knopf und Verfassen-Add-in."""
    import exo_mailboxes
    if not exo_mailboxes.ist_hybrid(email):
        return
    try:
        import addin_verteilung
        addin_verteilung.lokal_gesehen(email, art, client)
    except Exception as exc:                                 # noqa: BLE001 — nie die Signatur aufhalten
        log.warning("Add-in-Abruf von %s nicht gemerkt: %s", email, exc)


# Grenze von Office.Body.setSignatureAsync (MS Learn, Office.Body: „This string is
# limited to 30,000 characters“, sonst DataExceedsMaximumSize). Outlook Classic
# meldet stattdessen „Sys.ArgumentOutOfRangeException … Parameter name: data“ —
# beides sagt dem Anwender nicht, dass die Vorlage zu groß ist. Meist steckt
# ein eingebettetes Bild (data:-URL) darin.
OUTLOOK_SIGNATUR_MAX = 30_000


def signatur_laenge(html: str) -> int:
    """Länge, wie Office.js sie zählt (UTF-16-Einheiten, nicht Codepunkte)."""
    return len(html.encode("utf-16-le")) // 2


def signatur_zu_gross(html: str) -> int:
    """Länge der markierten Signatur, wenn sie über Outlooks Grenze liegt, sonst 0.
    EINE Quelle für Aufgabenbereich, Verfassen-Ereignis und Vorlagen-Editor."""
    n = signatur_laenge(html)
    return n if n > OUTLOOK_SIGNATUR_MAX else 0


def signatur_fuer_outlook(marked: str, inline: bool = True) -> tuple[str, list[dict], int]:
    """(HTML, Bilder, Zeichenzahl über der Grenze oder 0) — so, wie das
    Verfassen-Add-in die Signatur bekommt. Mit *inline* gehen eingebettete
    Bilder als Inline-Anhang (signatur_bilder.py, v1.12.136) und zählen nicht
    zur Grenze. EINE Quelle für Verfassen-Endpunkt und Vorlagen-Editor, damit
    der Editor nicht warnt, wo das Add-in einfügt."""
    bilder: list[dict] = []
    if inline and marked:
        import signatur_bilder
        marked, bilder = signatur_bilder.auslagern(marked)
    return marked, bilder, signatur_zu_gross(marked)


def mailbox_match_eintrag(email: str) -> dict:
    """Roher MAILBOX_CONFIG-Eintrag des Postfachs ({} = nicht betreut)."""
    import mailbox_match
    return mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, email) or {}


def _addin_cfg(email: str) -> dict:
    """Wirksame Add-in-Sicht eines Postfachs — EINE Quelle für beide Endpunkte.

    `template`        = Standard-Signatur wie im Betrieb (policies: Postfach-Wahl >
                        Gruppe > global; NICHT das rohe Feld, das ohne eigene Wahl fehlt).
    `addin_templates` = Freigabeliste, wirksam nach `policies.addin_auswahl`:
                        fest → Gruppen- bzw. Standardwert, sonst die Postfach-Wahl,
                        ohne Wahl der Standard (Vereinigung der Gruppen, sonst
                        die Standardrichtlinie). Seit v1.12.99 ohne `use_policy`.

    ⚠️ /api/addin/templates und /api/addin/signature müssen dieselbe Richtlinie
    anwenden — sonst wird eine angebotene Vorlage beim Abruf abgewiesen und
    fällt auf das rohe (oft leere) Feld zurück.
    """
    import mailbox_match
    import policies
    mb_all = settings_store.get("MAILBOX_CONFIG") or {}
    cfg = dict(mailbox_match.match_sender(mb_all, email) or {})
    cfg["addin_templates"] = policies.addin_auswahl(email, mb_all, cfg)
    cfg["template"] = policies.vorlage_fuer(email, "sig", mb_all, cfg)
    return cfg


def _addin_allowed_templates(email: str, mailbox_cfg: dict) -> list[str]:
    """Return sorted list of templates the user may access in the add-in.

    addin_templates == "*"  → all available templates
    addin_templates == []   → only the mailbox default template
    addin_templates == [..] → explicit list (intersected with existing templates)
    """
    all_tpls = signature_engine.list_templates()
    default = (mailbox_cfg.get("template") if isinstance(mailbox_cfg, dict) else None) or "default"
    setting = mailbox_cfg.get("addin_templates") if isinstance(mailbox_cfg, dict) else None
    if setting == "*":
        return all_tpls
    if isinstance(setting, list) and setting:
        # keep declared order, filter non-existing
        known = set(all_tpls)
        result = [t for t in setting if t in known]
        if default not in result:
            result = [default] + result
        return result
    # No setting → only the default template
    return [default] if default in all_tpls else ["default"]



# ── Outlook Add-in ──
# Seiten, Manifeste und Symbole sind ohne Anmeldung abrufbar: Outlook und das
# Admin Center laden sie, bevor eine Sitzung besteht; sie enthalten keine
# Postfachdaten. Signatur und Vorlagen (/api/addin/…) verlangen eine gültige
# Sitzung (_require_self), eine Self-Sitzung bekommt nur das eigene Postfach
# (_addin_postfach).

_NO_STORE = "no-store, no-cache, must-revalidate, max-age=0"

# Erste SourceLocation unter FormSettings im Knopf-Manifest. Das
# Exchange-Identitätstoken des Knopf-Add-ins trägt genau diese Adresse als
# `aud` (MS Learn, „Exchange identity token structure“) — auch wenn es aus dem
# Aufgabenbereich /self geholt wird. Geprüft in addin_verfassen.tab_sitzung.
KNOPF_FORM_PFAD = "/addin/compose"


@router.get(KNOPF_FORM_PFAD, response_class=HTMLResponse)
async def addin_compose(request: Request):
    # no-store: the taskpane is loaded in Outlook's WebView, which otherwise
    # caches it aggressively — an updated add-in never reaches the user until
    # they clear the Office web cache. Always serve fresh.
    # Stille Anmeldung (seit v1.12.97) wie im Aufgabenbereich /self: dieselben
    # Angaben aus derselben Quelle, derselbe Baustein, derselbe Tausch-Endpunkt.
    # Das Exchange-Identitätstoken trägt hier ohnehin KNOPF_FORM_PFAD als `aud`.
    import policies
    import sig_thread
    from webui.routen.addin_verfassen import naa_seitenangaben
    resp = templates.TemplateResponse(request=request, name="addin_compose.html",
                                      context={**naa_seitenangaben(),
                                               "gateway_signiert": policies.gateway_baut("sig"),
                                               "koepfe": {"zusatz": sig_thread.ZUSATZ_KOPF,
                                                          "hand": sig_thread.HAND_KOPF}})
    resp.headers["Cache-Control"] = _NO_STORE
    return resp


@router.get("/addin/auth-complete", response_class=HTMLResponse)
async def addin_auth_complete(request: Request):
    """Landing page for the add-in login dialog.

    The dialog runs the full OIDC flow; the callback set the session cookie on
    THIS (dialog) context. HttpOnly cookies aren't readable via JS but ARE sent
    to the server, so we read it here and hand the signed token back to the
    taskpane via Office's messageParent — the taskpane then sends it as the
    X-Addin-Session header (cookie sharing between dialog and taskpane is not
    guaranteed). If opened outside a dialog, messageParent throws → show a hint."""
    token = request.cookies.get(sso_mod.SESSION_COOKIE) or ""
    payload = _json_mod.dumps({"status": "ok" if token else "no_session", "token": token})
    html = (
        "<!DOCTYPE html><html lang=\"de\"><head><meta charset=\"UTF-8\">"
        "<title>Anmeldung…</title>"
        "<script src=\"/static/office_thema.js\"></script><script src=\"/static/addin_thema.js\"></script>"
        "<link rel=\"stylesheet\" href=\"/static/dark-mode.css\">"
        "<style>:root[data-theme=dark] body{background:#0f1117;color:#e2e8f0}</style>"
        "<script src=\"https://appsforoffice.microsoft.com/lib/1.1/hosted/office.js\"></script>"
        "</head><body style=\"font-family:'Segoe UI',Arial,sans-serif;padding:20px;color:#1e293b;font-size:13px\">"
        "<p id=\"msg\">Anmeldung abgeschlossen – Fenster schließt…</p>"
        "<script>"
        "Office.onReady(function(){"
        "  try { Office.context.ui.messageParent(JSON.stringify(" + payload + ")); }"
        "  catch(e){ document.getElementById('msg').textContent = "
        "    'Anmeldung abgeschlossen. Bitte dieses Fenster schließen und im Add-in „Erneut versuchen“ klicken.'; }"
        "});"
        "</script></body></html>"
    )
    # no-store: the page carries the session token — never cache it.
    return HTMLResponse(content=html, headers={"Cache-Control": _NO_STORE})


# ── Tab in der linken Leiste (Outlook, Teams, Microsoft-365-App) ──────────────
# Die Abwesenheit und der übrige Self-Service hängen nicht an einer geöffneten
# Mail. Ein Teams-App-Paket (Manifest ≥ 1.13) mit einem persönlichen Tab legt
# /self links unter „Apps" ab — in Outlook im Web, Outlook für Windows (klassisch
# und neu), Outlook für iOS/Android und Teams (Doku „Extend Personal Tab to
# Microsoft 365"). Bewusst ein EIGENES Paket neben dem Add-in: Ein vereinigtes
# Manifest liefe nicht in Outlook für Mac, und die bestehende Bereitstellung
# des Add-ins bliebe unberührt.
#
# TeamsJS vom Microsoft-CDN, mit Integritätsprüfung. Neue Fassung: Datei laden,
# `openssl dgst -sha384 -binary | openssl base64 -A`, beide Werte hier ersetzen.
TEAMSJS_URL = "https://res.cdn.office.net/teams-js/2.34.0/js/MicrosoftTeams.min.js"
TEAMSJS_SRI = "sha384-brW9AazbKR2dYw2DucGgWCCcmrm2oBFV4HQidyuyZRI/TnAkmOOnTARSTdps3Hwt"


@router.get("/addin/auth-complete-teams", response_class=HTMLResponse)
async def addin_auth_complete_teams(request: Request):
    """Gegenstück zu /addin/auth-complete für den Tab: Das Anmeldefenster öffnet
    TeamsJS (`authentication.authenticate`), zurück geht das Merkmal über
    `authentication.notifySuccess` statt Office' messageParent."""
    token = request.cookies.get(sso_mod.SESSION_COOKIE) or ""
    payload = _json_mod.dumps({"status": "ok" if token else "no_session", "token": token})
    html = (
        "<!DOCTYPE html><html lang=\"de\"><head><meta charset=\"UTF-8\">"
        "<title>Anmeldung…</title>"
        "<script src=\"/static/office_thema.js\"></script><script src=\"/static/addin_thema.js\"></script>"
        "<link rel=\"stylesheet\" href=\"/static/dark-mode.css\">"
        "<style>:root[data-theme=dark] body{background:#0f1117;color:#e2e8f0}</style>"
        f"<script src=\"{TEAMSJS_URL}\" integrity=\"{TEAMSJS_SRI}\" crossorigin=\"anonymous\"></script>"
        "</head><body style=\"font-family:'Segoe UI',Arial,sans-serif;padding:20px;color:#1e293b;font-size:13px\">"
        "<p id=\"msg\">Anmeldung abgeschlossen – Fenster schließt…</p>"
        "<script>"
        "microsoftTeams.app.initialize().then(function(){"
        "  microsoftTeams.authentication.notifySuccess(JSON.stringify(" + payload + "));"
        "}).catch(function(){ document.getElementById('msg').textContent = "
        "  'Anmeldung abgeschlossen. Bitte dieses Fenster schließen.'; });"
        "</script></body></html>"
    )
    return HTMLResponse(content=html, headers={"Cache-Control": _NO_STORE})


def rechtstext_url(schluessel: str, base: str, anker: str) -> str:
    """Eigene Seite des Betreibers, sonst die öffentliche Gateway-Seite.

    Nur https: Teams verlangt es, und ein „javascript:" o. Ä. aus der
    Einstellung darf nicht ins Paket gelangen.
    """
    eigen = str(settings_store.get(schluessel) or "").strip()
    if eigen.lower().startswith("https://") and len(eigen) > len("https://"):
        return eigen
    if eigen:
        log.warning("%s ist keine https-Adresse und wird ignoriert: %r", schluessel, eigen[:80])
    return f"{base}/self/rechtliches#{anker}"


def _teams_manifest(base: str) -> dict:
    """Teams-App-Manifest (Schema 1.17) mit einem persönlichen Tab auf /self.

    Texte aus _manifest_texte() — EINE Quelle für Add-in und Tab. Version wie
    beim Add-in: steigt nur bei inhaltlicher Änderung, aber dreistellig (das
    Teams-Schema erlaubt keine vierte Stelle).
    Datenschutz/Nutzungsbedingungen sind Pflichtfelder und erscheinen im Store
    bei jedem Nutzer. Die Startseite des Gateways liegt hinter der Anmeldung und
    wäre für Nutzer eine Sackgasse. Deshalb: die Seiten des
    Betreibers (SELF_DATENSCHUTZ_URL / SELF_NUTZUNGSBEDINGUNGEN_URL), sonst die
    öffentliche Seite /self/rechtliches.
    """
    hostname = base.split("://")[-1].split(":")[0]
    m, version = mit_fassung("_TEAMS_APP_STAND", lambda t: _teams_bauen(base, hostname, t),
                             abdruck=_befehlssymbole_abdruck,
                             stellen=3, ohne_abdruck_veraltet=True)
    m["version"] = version
    return m


def _teams_bauen(base: str, hostname: str, texte: dict) -> tuple[dict, str]:
    import html as _html
    t = {k: _html.unescape(v) for k, v in texte.items()}
    m = {
        "$schema": "https://developer.microsoft.com/json-schemas/teams/v1.17/MicrosoftTeams.schema.json",
        "manifestVersion": "1.17",
        "version": "__VERSION__",
        "id": str(_uuid.uuid5(_uuid.NAMESPACE_DNS, f"exo-signature-tab.{kennungs_host(hostname)}")),
        "developer": {"name": t["anbieter"][:32], "websiteUrl": base,
                      "privacyUrl": rechtstext_url("SELF_DATENSCHUTZ_URL", base, "datenschutz"),
                      "termsOfUseUrl": rechtstext_url("SELF_NUTZUNGSBEDINGUNGEN_URL", base, "nutzung")},
        "name": {"short": t["knopf"][:30], "full": f"{t['anzeige']} – {t['knopf']}"[:100]},
        "description": {"short": t["info_lesen"][:80],
                        "full": (f"{t['info_lesen']} — für das eigene Postfach, ohne eine Mail "
                                 f"öffnen zu müssen. Bereitgestellt von {t['anbieter']}.")[:4000]},
        "icons": {"color": "color.png", "outline": "outline.png"},
        "accentColor": "#0078D4",
        "staticTabs": [{
            "entityId": "selfservice",
            "name": t["knopf"][:128],
            "contentUrl": f"{base}/self?host=teams",
            "websiteUrl": f"{base}/self",
            "scopes": ["personal"],
        }],
        "validDomains": [hostname],
    }
    roh = _json_mod.dumps(m, ensure_ascii=False, sort_keys=True)
    return m, _ohne_adresse(roh, base, hostname, m["id"])


def teams_app_paket(base: str) -> tuple[bytes, dict]:
    """Das App-Paket (ZIP) und sein Manifest — EINE Quelle für den Download und
    für „Im Teams-Katalog aktualisieren“ (anmeldung.nachlauf), damit in den
    Katalog genau das geht, was der Download liefert."""
    m = _teams_manifest(base)
    return _paket(m, _manifest_texte()["symbol"]), m


def _notfall_teams_manifest(base: str) -> dict:
    """Teams-App „Notfall-Mail“ (Schema 1.17): ein persönlicher Reiter auf
    /notfall — die Alternative zur Edge-App (WebAppInstallForceList), eigene
    Kennung und eigenes Paket, unabhängig von der Self-Service-App.

    Ehrlich begrenzt: Sie braucht Teams und damit die Microsoft-Anmeldung.
    Bei einem breiten Ausfall von Microsoft 365/Entra startet sie nicht —
    die Edge-App hängt an nichts davon (Text auf der Notbetrieb-Seite).

    Fassung wie beim Self-Service-Paket: steigt nur bei inhaltlicher Änderung
    (_manifest_version, eigener Stand `_TEAMS_NOTFALL_STAND`)."""
    hostname = base.split("://")[-1].split(":")[0].split("/")[0]
    m, version = mit_fassung("_TEAMS_NOTFALL_STAND", lambda t: _notfall_bauen(base, hostname, t),
                             abdruck=_befehlssymbole_abdruck,
                             stellen=3, ohne_abdruck_veraltet=True)
    m["version"] = version
    return m


def _notfall_bauen(base: str, hostname: str, texte: dict) -> tuple[dict, str]:
    import html as _html
    anbieter = _html.unescape(texte["anbieter"])
    m = {
        "$schema": "https://developer.microsoft.com/json-schemas/teams/v1.17/MicrosoftTeams.schema.json",
        "manifestVersion": "1.17",
        "version": "__VERSION__",
        "id": notfall_teams_id(kennungs_host(hostname)),
        "developer": {"name": anbieter[:32], "websiteUrl": base,
                      "privacyUrl": rechtstext_url("SELF_DATENSCHUTZ_URL", base, "datenschutz"),
                      "termsOfUseUrl": rechtstext_url("SELF_NUTZUNGSBEDINGUNGEN_URL", base, "nutzung")},
        "name": {"short": "Notfall-Mail", "full": f"Notfall-Mail – {anbieter}"[:100]},
        "description": {"short": "Deine Post, wenn Exchange Online ausfällt",
                        "full": ("Fällt Exchange Online aus, liest und schreibst du hier weiter — mit "
                                 "deinem Windows-Kennwort und einem zweiten Faktor. Im Normalbetrieb "
                                 "richtest du hier deinen Notfall-Zugang ein. Bereitgestellt von "
                                 f"{anbieter}.")[:4000]},
        "icons": {"color": "color.png", "outline": "outline.png"},
        "accentColor": "#0F172A",
        "staticTabs": [{
            "entityId": "notfallmail",
            "name": "Notfall-Mail",
            "contentUrl": f"{base}/notfall?host=teams",
            "websiteUrl": f"{base}/notfall",
            "scopes": ["personal"],
        }],
        "validDomains": [hostname],
    }
    roh = _json_mod.dumps(m, ensure_ascii=False, sort_keys=True)
    return m, _ohne_adresse(roh, base, hostname, m["id"])


def notfall_teams_id(hostname: str) -> str:
    """Kennung der Teams-App „Notfall-Mail“ — aus dem Hostnamen, stabil über
    Neustarts, verschieden von der Self-Service-App."""
    return str(_uuid.uuid5(_uuid.NAMESPACE_DNS, f"exo-notfall-mail.{hostname}"))


def _paket(m: dict, symbol: str = "umschlag") -> bytes:
    import io, zipfile
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", _json_mod.dumps(m, ensure_ascii=False, indent=2))
        z.writestr("color.png", befehl_png(symbol, 192))
        z.writestr("outline.png", (BEFEHL_DIR / "abwesenheit-umriss-32.png").read_bytes()
                   if symbol == "abwesenheit" else _umriss_png(32))
    return puffer.getvalue()


def notfall_teams_paket(base: str) -> tuple[bytes, dict]:
    """Paket der Teams-App „Notfall-Mail“ — EINE Quelle für Download und Katalog."""
    m = _notfall_teams_manifest(base)
    return _paket(m), m


# Die Teams-Pakete, die „Im Teams-Katalog aktualisieren“ hochladen kann —
# anmeldung.nachlauf wählt per Schlüssel, damit es EINEN Ablauf gibt. Als
# lambda: spät gebunden, ein Test kann die Funktionen ersetzen.
TEAMS_PAKETE = {"signatur": lambda base: teams_app_paket(base),
                "notfall": lambda base: notfall_teams_paket(base)}


@router.get("/addin/teams-app.zip")
async def addin_teams_app(request: Request):
    """App-Paket für Integrierte Apps: manifest.json + color.png (192) + outline.png (32)."""
    from fastapi.responses import Response
    paket, m = teams_app_paket(_addin_base_url(request))
    return Response(content=paket, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="signatur-app-{m["version"]}.zip"',
                             "Cache-Control": _NO_STORE})


# Office begrenzt ShortStrings (Rubrik, Knopf, Titel) auf 125 Zeichen, LongStrings
# auf 250 — Annahme nach dem Manifest-Schema, nicht an Outlook gemessen. Im
# Menüband wird ohnehin früher abgeschnitten.
_KURZ, _LANG = 125, 250


def _textquelle() -> dict:
    """Was die sichtbaren Texte der Manifeste bestimmt — so, wie es JETZT
    eingestellt ist: Gateway-Name und ob die zentrale Abwesenheit an ist."""
    import abwesenheit
    return {"name": (_gateway_name() or "").strip() or "EXO Signature Gateway",
            "abwesenheit": bool(abwesenheit.funktion_aktiv())}


def _manifest_texte(quelle: dict | None = None, gen: int | None = None) -> dict[str, str]:
    """Alle sichtbaren Texte des Manifests — XML-maskiert, EINE Quelle.

    `quelle`: {"name", "abwesenheit", "gen"} — ohne Angabe der aktuelle Stand
    (_textquelle). Eine andere Quelle braucht nur mit_fassung, um den Grund
    einer neuen Fassung zu bestimmen.

    Generation 1: Rubrik und Knopf heißen „Signatur & Abwesenheit“, oder nur „Signatur“, solange „Zentrale
    Abwesenheiten verwalten“ aus ist; die Add-ins tragen den Gateway-Namen vor ihrem eigenen.
    Generation 2 (addin_umstieg): Jeder Name sagt, was der Nutzer damit tut; der Gateway-Name steht nur noch im
    Feld für den Anbieter. `gen` gibt die Generation vor, sonst gilt die aktuelle.

    ⚠️ Der Gateway-Name wird in <ProviderName> maskiert — ein Name mit „&" oder
    „<" machte das Manifest sonst ungültig.
    ⚠️ Die Texte werden beim ABRUF eingesetzt. Outlook kennt sie erst nach erneutem
    Verteilen des Manifests; ein späteres Umschalten benennt installierte Knöpfe
    nicht um.
    """
    q = quelle if isinstance(quelle, dict) else _textquelle()
    name = str(q.get("name") or "").strip() or "EXO Signature Gateway"
    abw = bool(q.get("abwesenheit"))
    g = gen or int(q.get("gen") or (1 if isinstance(quelle, dict) else addin_umstieg.MANIFEST_GENERATION))
    if g >= 2:
        knopf = "Meine Abwesenheit & Signatur" if abw else "Meine Signatur"
        info = "Eigene Abwesenheit eintragen und Signatur wählen" if abw else "Eigene Signatur wählen"
        return _maskiert({
            "gen": (str(g), _KURZ), "symbol": ("abwesenheit" if abw else "umschlag", _KURZ),
            "anbieter": (name, _KURZ), "anzeige": (name, _KURZ), "beschreibung": (info, _LANG),
            "rubrik": ("Abwesenheit & Signatur" if abw else "Signatur", _KURZ), "knopf": (knopf, _KURZ),
            "titel_verfassen": (knopf, _KURZ), "titel_lesen": (knopf, _KURZ),
            "info_verfassen": (info, _LANG), "info_lesen": (info, _LANG),
            "name_knopf": (knopf, _KURZ), "name_verfassen": ("Signatur einfügen", _KURZ),
            "info_name_verfassen": ("Fügt beim Schreiben die Standardsignatur ein, und falls sie nicht passt, kannst du eine andere wählen", _LANG),
            "verf_rubrik": ("E-Mail-Signatur", _KURZ), "verf_knopf": ("Signatur einfügen", _KURZ),
            "verf_info": ("Andere Signatur wählen oder erneut einfügen", _LANG),
            "name_senden": ("S/MIME-Optionen", _KURZ), "senden_rubrik": ("Verschlüsseln & Signieren", _KURZ),
            "info_senden": ("Mails verschlüsseln und signieren, mit Hinweisen zu Zertifikaten und Prüfung beim Senden",
                            _LANG),
        })
    knopf = "Signatur & Abwesenheit" if abw else "Signatur"
    roh = {
        "gen": ("1", _KURZ), "symbol": ("umschlag", _KURZ),
        "anbieter": (name, _KURZ),
        "anzeige": (name, _KURZ),
        "beschreibung": ("Gateway-Signatur einfügen" + (" und eigene Abwesenheit verwalten" if abw
                                                        else " und eigene Signatur wählen"), _LANG),
        "rubrik": (knopf, _KURZ),
        "knopf": (knopf, _KURZ),
        "titel_verfassen": (knopf, _KURZ),
        "titel_lesen": (knopf, _KURZ),
        "info_verfassen": ("Gateway-Signatur einfügen" + (", Abwesenheit und Signaturwahl verwalten"
                                                          if abw else " und Signaturwahl verwalten"), _LANG),
        "info_lesen": ("Eigene Abwesenheit und Signatur verwalten" if abw
                       else "Eigene Signatur verwalten", _LANG),
        # Namen der beiden Outlook-Add-ins — so stehen sie im Admin Center
        # (Integrierte Apps) und im Postfach-Status (addin_namen()).
        "name_knopf": (f"{name} – {knopf}", _KURZ),
        "name_verfassen": (f"{name} – Signatur automatisch einfügen", _KURZ),
        "info_name_verfassen": ("Fügt beim Verfassen einer neuen Mail die Gateway-Signatur ein.", _LANG),
        "name_senden": (f"{name} – S/MIME-Optionen", _KURZ), "senden_rubrik": ("S/MIME-Optionen", _KURZ),
        "info_senden": ("Verschlüsseln, Signieren und S/MIME-Optionen beim Verfassen, Hinweise zu Zertifikaten und "
                        "Prüfung beim Senden.", _LANG),
    }
    return _maskiert(roh)


def _maskiert(roh: dict[str, tuple[str, int]]) -> dict[str, str]:
    return {k: _xml_escape(v[:grenze], {'"': "&quot;"}) for k, (v, grenze) in roh.items()}


def _gateway_version_als_manifest() -> str:
    """Gateway-Version in Manifest-Schreibweise.

    Schema: bis zu vier Teile aus Ziffern — „dev" o.ä. fällt auf 1.0.0 zurück.
    Eine Beta (1.19.0-beta.3) zählt als 1.19.0; ändert sich das Manifest bis zur
    Stable erneut, steigt die letzte Stelle (_manifest_version).
    """
    v = _re.sub(r"-beta(\.\d+)?$", "", str(config.VERSION).strip())
    teile = v.split(".")
    if 1 <= len(teile) <= 4 and all(t.isdigit() and len(t) <= 5 for t in teile):
        return ".".join(str(int(t)) for t in teile)
    return "1.0.0"


def _versionstupel(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(t) for t in str(v).split("."))
    except ValueError:
        return (0,)


def _ohne_adresse(inhalt: str, base: str, hostname: str, app_id: str) -> str:
    """Inhalt für den Versions-Hash: Adresse und Kennung durch Platzhalter ersetzt.

    Ohne ADDIN_BASE_URL stammt die Adresse aus den Kopfzeilen der Anfrage — und
    beide Manifeste sind anonym abrufbar. Ginge sie in den Hash ein, zählte jeder
    Abruf mit fremdem X-Forwarded-Host die Version hoch und schriebe
    settings.json. Eine echte Adressänderung braucht den Hash nicht: Die
    Kennung hängt am Hostnamen, es entsteht ohnehin eine neue App.
    """
    return (inhalt.replace(base, "__BASIS__").replace(hostname, "__HOST__")
            .replace(app_id, "__ID__"))


def kennungs_host(hostname: str) -> str:
    """Hostname, aus dem die KENNUNGEN der Add-ins und Teams-Apps entstehen:
    die eingestellte Außenadresse (aussenadresse.konfiguriert), sonst der
    Host der Anfrage.

    Würde die Kennung aus dem Host der Anfrage gebildet, bekäme ein Abruf über
    eine andere Adresse (intern, localhost) eine andere Kennung — Microsoft
    lehnt das Hochladen dann mit „different product ID“ ab, und die
    Postfachprüfung (health_check._addin_id_aus_adresse) sucht ohnehin unter
    der Kennung der Außenadresse. Die ADRESSEN im Manifest bleiben die der
    Anfrage: Die Weboberfläche kann unter einem anderen Namen erreichbar sein
    als der eingestellte Host."""
    from urllib.parse import urlsplit
    import aussenadresse
    return urlsplit(aussenadresse.konfiguriert() or "").hostname or hostname


def knopf_addin_id(hostname: str) -> str:
    """Kennung des Add-ins mit Knopf — aus dem Hostnamen, damit sie über
    Neustarts gleich bleibt. Gegenstück: addin_verfassen.addin_id."""
    return str(_uuid.uuid5(_uuid.NAMESPACE_DNS, f"exo-signature-addin.{hostname}"))


def _manifest_version(inhalt: str, schluessel: str = "_ADDIN_MANIFEST_STAND",
                      stellen: int = 4, ohne_abdruck_veraltet: bool = False,
                      texte: dict | None = None, rechte: str | None = None,
                      grund: list[str] | None = None, abdruck=None) -> str:
    """Manifest-Version: steigt nur, wenn sich das Manifest INHALTLICH ändert.

    Ein über „Integrierte Apps" hochgeladenes Add-in übernimmt Änderungen am
    Manifest nicht von selbst: Der Admin muss es aktualisieren, und das setzt
    eine höhere Versionsnummer voraus. Mit einer festen Version käme ein neuer
    Knopf nie bei zentral bereitgestellten Add-ins an; mit der Gateway-Version
    sähe der Admin bei JEDEM Update ein Add-in-Update, das keines ist.

    Deshalb: `inhalt` ist das Manifest OHNE
    Versionsnummer. Bleibt sein Hash gleich, bleibt die gespeicherte Version.
    Ändert er sich (Knopf, Text, Einstellung wie ABWESENHEIT_AKTIV — Adresse und
    Kennung zählen nicht, siehe _ohne_adresse),
    gilt die aktuelle Gateway-Version — nie niedriger als die bisherige.

    Das Symbol zählt mit (`symbol`, siehe _symbol_abdruck): Es steht nicht im
    Manifest, sondern als Datei im Teams-Paket bzw. hinter einer gleichbleibenden
    Adresse. Ohne diesen Anteil bliebe die Version beim Symbolwechsel stehen, und
    ein erneut hochgeladenes Teams-Paket trüge dieselbe Nummer wie das alte.

    `ohne_abdruck_veraltet`: Was gilt für einen Stand, der vor dem Abdruck
    entstand? Teams-App: veraltet — ihr Name blieb beim Symbolwechsel (v1.9.180)
    gleich, ein solcher Stand trägt also das alte Symbol. Outlook-Add-ins: nicht —
    ihr Name änderte sich zugleich mit dem Symbol, jeder Stand ohne Abdruck mit
    passendem Hash ist also schon jünger als das Symbol. Sie übernehmen den
    Abdruck ohne neue Version (sonst müsste der Admin ein drittes Mal
    aktualisieren und erneut bis zu 72 h warten).

    `texte`/`rechte`/`grund` (seit v1.12.161, siehe mit_fassung) werden im
    Stand mitgeschrieben: die Texte, aus denen die Fassung entstand, der Inhalt von
    <Permissions> und WARUM die Fassung neu ist — die Aufgabe nennt beides.
    """
    import hashlib
    h = hashlib.sha256(inhalt.encode("utf-8")).hexdigest()
    symbol = (abdruck or _symbol_abdruck)()
    stand = settings_store.get(schluessel) or {}
    stand = stand if isinstance(stand, dict) else {}
    extra = {k: v for k, v in (("texte", texte), ("rechte", rechte)) if v is not None}
    if _fassung_bleibt(h, stand, symbol, ohne_abdruck_veraltet):
        nachtrag = {**({"symbol": symbol} if "symbol" not in stand else {}),
                    **{k: v for k, v in extra.items() if stand.get(k) != v}}
        if nachtrag:
            settings_store.force_update({schluessel: {**stand, **nachtrag}})
        return str(stand["version"])
    # Frühere Fassungen je Inhalt: Kehrt ein Inhalt zurück (Gateway umbenannt und zurück) und liegt seine Fassung noch im
    # Admin Center, gilt sie wieder. Eine neue Nummer verlangte ein Hochladen, das nichts Neues brächte.
    frueher = {k: v for k, v in (stand.get("frueher") or {}).items() if isinstance(v, dict)} \
        if isinstance(stand.get("frueher"), dict) else {}
    if stand.get("hash") and stand.get("version"):
        frueher.pop(_inhalt_kennung(stand.get("hash"), stand.get("symbol")), None)
        frueher[_inhalt_kennung(stand.get("hash"), stand.get("symbol"))] = {
            k: v for k, v in stand.items() if k != "frueher"}
        frueher = dict(list(frueher.items())[-_FRUEHER_HOECHSTENS:])
    wieder = frueher.get(_inhalt_kennung(h, symbol))
    if wieder and wieder.get("version") and _im_katalog(schluessel, str(wieder["version"])):
        frueher.pop(_inhalt_kennung(h, symbol))
        settings_store.force_update({schluessel: {**wieder, **extra, "frueher": frueher}})
        return str(wieder["version"])
    neu = ".".join(_gateway_version_als_manifest().split(".")[:stellen])
    alt = stand.get("version")
    if alt and _versionstupel(alt) >= _versionstupel(neu):
        # Gleiche Gateway-Version, aber anderer Inhalt (z. B. Einstellung
        # umgeschaltet): letzte erlaubte Stelle hochzählen. Beim Add-in die vierte
        # (1.9.146 → 1.9.146.1), damit keine künftige Gateway-Version vorweggenommen
        # wird. Das Teams-App-Manifest erlaubt nur drei Stellen — dort die dritte.
        teile = (list(_versionstupel(alt)) + [0, 0, 0, 0])[:stellen]
        teile[-1] += 1
        neu = ".".join(str(t) for t in teile)
    # `seit`: Tag der neuen Fassung — der Postfach-Status nennt ihn, damit der
    # Admin ihn mit „Last modified“ unter Integrierte Apps vergleichen kann
    # (eine Versionsnummer zeigt das Admin Center nicht).
    import datetime as _dt
    if grund is None:
        grund = _grund(stand, h, symbol, texte, rechte)
    eintrag = {"hash": h, "version": neu, "symbol": symbol,
               "seit": _dt.date.today().isoformat(), **extra, "grund": grund, "frueher": frueher}
    if rechte is not None:
        eintrag["rechte_neu"] = bool(stand.get("version")) and stand.get("rechte", rechte) != rechte
    settings_store.force_update({schluessel: eintrag})
    return neu


_FRUEHER_HOECHSTENS = 6


def _inhalt_kennung(h, symbol) -> str:
    return f"{h}|{symbol}"


def _im_katalog(schluessel: str, version: str) -> bool:
    """Liegt genau diese Fassung im Admin Center (zuletzt gelesener Katalogstand)? Nur für die Outlook-Add-ins."""
    import addin_verteilung
    art = next((a for a, k in _ZENTRAL_STAND.items() if k == schluessel), None)
    if not art:
        return False
    ist = str(addin_verteilung.katalog(art).get("version") or "")

    def ohne_nullen(v: str) -> tuple[int, ...]:
        t = list(_versionstupel(v))
        while t and t[-1] == 0:
            t.pop()
        return tuple(t)
    return bool(ist) and ohne_nullen(ist) == ohne_nullen(version)


def _fassung_bleibt(h: str, stand: dict, symbol: str, ohne_abdruck_veraltet: bool) -> bool:
    """Bleibt die gemerkte Fassung gültig? Gleicher Inhalt UND gleiches Symbol
    (ein Stand ohne Abdruck gilt bei Outlook-Add-ins als passend, siehe
    _manifest_version)."""
    if not (stand.get("hash") == h and stand.get("version")):
        return False
    if symbol is None:      # Symbole dieses Manifests zählen nicht zur Fassung
        return True
    return stand.get("symbol") == symbol or ("symbol" not in stand and not ohne_abdruck_veraltet)


def _grund(stand: dict, h: str, symbol: str, texte: dict | None, rechte: str | None,
           code_geaendert: bool | None = None) -> list[str]:
    """Warum eine Fassung neu ist — in Worten für die Aufgabe."""
    if not stand.get("version"):
        return ["erste Fassung"]
    g = []
    alt_t = stand.get("texte") if isinstance(stand.get("texte"), dict) else None
    if texte is not None and alt_t is not None:
        if alt_t.get("name") != texte.get("name"):
            g.append(f"Anzeigename geändert (bisher „{alt_t.get('name')}“, jetzt „{texte.get('name')}“)")
        if (alt_t.get("gen") or 1) != (texte.get("gen") or 1):
            g.append("neue Namen, Symbole und Aufteilung der Add-ins")
        if bool(alt_t.get("abwesenheit")) != bool(texte.get("abwesenheit")):
            g.append("Knopfbeschriftung (zentrale Abwesenheit "
                     + ("eingeschaltet)" if texte.get("abwesenheit") else "ausgeschaltet)"))
    if rechte is not None and stand.get("rechte") not in (None, rechte):
        g.append(f"Berechtigung geändert (bisher {stand.get('rechte')}, jetzt {rechte})")
    if symbol is not None and stand.get("symbol") not in (None, symbol):
        g.append("Symbol geändert")
    if code_geaendert or (code_geaendert is None and not g):
        g.append(f"Manifest mit Gateway v{config.VERSION} geändert")
    return g


def _rechte(xml: str) -> str | None:
    import re
    m = re.search(r"<Permissions>\s*([^<]*?)\s*</Permissions>", xml)
    return m.group(1) if m else None


def mit_fassung(schluessel: str, bauen, *, stellen: int = 4,
                ohne_abdruck_veraltet: bool = False, abdruck=None, gen: int | None = None):
    """Manifest bauen und seine Fassung bestimmen — samt GRUND, falls sie neu ist.

    `bauen(texte)` liefert (ergebnis, roh): `roh` ist der Inhalt ohne Adresse,
    Kennung und Versionsnummer (Grundlage des Hashes, siehe _ohne_adresse).

    Die Texte sind immer die aktuellen: Ein umbenanntes Gateway (etwa nach einer
    Umfirmierung) soll in den Knöpfen der Nutzer ankommen — das kostet eine neue
    Fassung und ein Aktualisieren im Admin Center. Im Stand mitgeschrieben werden
    die Texte, aus denen die Fassung entstand, damit eine neue Fassung ihren Grund
    nennen kann: Anzeigename, Knopfbeschriftung, Berechtigung, Symbol — und ob
    sich darüber hinaus der Code geändert hat (geprüft, indem das Manifest mit den
    ALTEN Texten gebaut und mit dem gemerkten Hash verglichen wird). So liest
    sich die Aufgabe nach einer Umbenennung nicht wie die Folge eines Updates.
    """
    import hashlib
    stand = settings_store.get(schluessel) or {}
    stand = stand if isinstance(stand, dict) else {}
    aktuell = _textquelle()
    gen = gen or addin_umstieg.MANIFEST_GENERATION
    if gen > 1:                       # fehlt die Angabe im gemerkten Stand, war es Generation 1
        aktuell["gen"] = gen
    ergebnis, roh = bauen(_manifest_texte(aktuell))
    rechte = _rechte(roh)
    h = hashlib.sha256(roh.encode("utf-8")).hexdigest()
    grund = None
    alt_t = stand.get("texte") if isinstance(stand.get("texte"), dict) else None
    symbol = (abdruck or _symbol_abdruck)()
    if stand.get("version") and not _fassung_bleibt(h, stand, symbol, ohne_abdruck_veraltet):
        code_geaendert = None
        if alt_t and alt_t != aktuell:
            _e, roh_alt = bauen(_manifest_texte(alt_t))
            code_geaendert = hashlib.sha256(roh_alt.encode("utf-8")).hexdigest() != stand.get("hash")
        grund = _grund(stand, h, symbol, aktuell, rechte, code_geaendert)
    version = _manifest_version(roh, schluessel, stellen, ohne_abdruck_veraltet,
                                texte=aktuell, rechte=rechte, grund=grund, abdruck=abdruck)
    return ergebnis, version


# Fassungs-Stände aller Manifeste.
MANIFEST_STAENDE = ("_ADDIN_MANIFEST_STAND", "_ADDIN_MANIFEST_LOKAL_STAND",
                    "_ADDIN_VERFASSEN_STAND", "_ADDIN_SENDEN_STAND", "_TEAMS_APP_STAND", "_TEAMS_NOTFALL_STAND")


def _manifest_hosts(v11: bool, symbol: str = "umschlag") -> str:
    """<Hosts> des Add-ins — einmal für VersionOverrides 1.0, einmal für 1.1.

    Nur 1.1 kennt `SupportsPinning` (Bereich bleibt beim Wechsel der Mail bzw.
    bei der nächsten neuen Mail offen) und `SupportsNoItemContext` (Lese-Knopf
    auch ohne ausgewählte Mail — laut Microsoft nur in Classic Outlook; in OWA
    und im neuen Outlook stehen Add-in-Knöpfe nicht im Menüband). Ältere
    Clients nehmen die 1.0-Fassung ohne beides.
    """
    pin = "\n                    <SupportsPinning>true</SupportsPinning>" if v11 else ""
    ohne_mail = ("\n                    <SupportsNoItemContext>true</SupportsNoItemContext>"
                 if v11 else "")
    return """    <Hosts>
      <Host xsi:type="MailHost">
        <DesktopFormFactor>
          <FunctionFile resid="functionFile"/>
          <ExtensionPoint xsi:type="MessageComposeCommandSurface">
            <OfficeTab id="TabDefault">
              <Group id="exo.sig.group">
                <Label resid="groupLabel"/>
                <Control xsi:type="Button" id="exo.sig.btn">
                  <Label resid="btnLabel"/>
                  <Supertip>
                    <Title resid="btnTitle"/>
                    <Description resid="btnDesc"/>
                  </Supertip>
                  <Icon>
{icons}
                  </Icon>
                  <Action xsi:type="ShowTaskpane">
                    <SourceLocation resid="taskpaneUrl"/>{pin}
                  </Action>
                </Control>
              </Group>
            </OfficeTab>
          </ExtensionPoint>
          <!-- Self-Service beim LESEN jeder Mail erreichbar (Taskpane /self).
               Gleiche Rubrik und gleicher Knopfname wie beim Verfassen: für den
               Nutzer EIN Werkzeug, das je nach Lage das Passende öffnet. -->
          <ExtensionPoint xsi:type="MessageReadCommandSurface">
            <OfficeTab id="TabDefault">
              <Group id="exo.self.group">
                <Label resid="groupLabel"/>
                <Control xsi:type="Button" id="exo.self.btn">
                  <Label resid="btnLabel"/>
                  <Supertip>
                    <Title resid="selfBtnTitle"/>
                    <Description resid="selfBtnDesc"/>
                  </Supertip>
                  <Icon>
{icons}
                  </Icon>
                  <Action xsi:type="ShowTaskpane">
                    <SourceLocation resid="selfUrl"/>{pin}{ohne_mail}
                  </Action>
                </Control>
              </Group>
            </OfficeTab>
          </ExtensionPoint>
        </DesktopFormFactor>
      </Host>
    </Hosts>
""".replace("{pin}", pin).replace("{ohne_mail}", ohne_mail).replace("{icons}", befehl_icon(symbol))


def manifest_abruf_loggen(request, welches: str) -> None:
    """Jeden Manifest-Abruf protokollieren: wer (IP, weitergereichte IP) mit
    welchem Programm. Damit lässt sich etwa „New-App -Url … couldn't be
    downloaded“ zuordnen — das Zugriffsprotokoll hat keine Zeiten und zeigt
    nicht, ob der Exchange-Server überhaupt ankam."""
    try:
        h = request.headers
        log.info("Add-in-Manifest %s abgerufen: von %s (weitergereicht %s), Programm %r",
                 welches, client_ip(request),
                 h.get("x-forwarded-for") or "-", (h.get("user-agent") or "-")[:120])
    except Exception:                                     # noqa: BLE001
        pass


def _zurueckgehalten():
    """Antwort, solange das neue Verfassen-Add-in noch nicht angekommen ist (addin_umstieg)."""
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse("Das Knopf-Add-in wird erst nach dem Verfassen-Add-in freigegeben. "
                             "Stand: Einrichtung, Abschnitt Outlook-Add-ins.", status_code=404,
                             headers={"Cache-Control": _NO_STORE})


@router.get("/addin/manifest.xml")
async def addin_manifest(request: Request):
    """Generate the Office Add-in manifest dynamically.

    Base URL priority: 1) ADDIN_BASE_URL setting  2) X-Forwarded-Host  3) request.url
    """
    from fastapi.responses import Response
    manifest_abruf_loggen(request, "Knopf")
    if addin_umstieg.gesperrt():
        return _zurueckgehalten()
    return Response(content=knopf_manifest_xml(_addin_base_url(request)),
                    media_type="application/xml")


def _knopf_v11(base: str, t: dict, hosts_v11: str) -> str:
    """Innere VersionOverridesV1_1 des Knopf-Manifests (nur Exchange Online)."""
    beim_schreiben = "/self" if int(t["gen"]) >= 2 else KNOPF_FORM_PFAD
    return f"""
    <!-- 1.1 (Mailbox 1.13): Anheften + Lese-Knopf ohne ausgewählte Mail.
         Clients darunter bleiben bei der 1.0-Fassung oben. -->
    <VersionOverrides
      xmlns="http://schemas.microsoft.com/office/mailappversionoverrides/1.1"
      xsi:type="VersionOverridesV1_1">

      <Requirements>
        <bt:Sets DefaultMinVersion="1.13">
          <bt:Set Name="Mailbox"/>
        </bt:Sets>
      </Requirements>

{hosts_v11}
    <Resources>
      <bt:Images>
{befehl_images(base, t['symbol'])}
      </bt:Images>
      <bt:Urls>
        <bt:Url id="functionFile" DefaultValue="{base}/addin/function"/>
        <bt:Url id="taskpaneUrl"  DefaultValue="{base}{beim_schreiben}"/>
        <bt:Url id="selfUrl"      DefaultValue="{base}/self"/>
      </bt:Urls>
      <bt:ShortStrings>
        <!-- Im Menuband steht der Gruppenname UNTEN, die Knopfbeschriftung
             direkt unter dem Symbol. Rubrik = Gateway-Name (der Urheber),
             Knopf = was er tut — an beiden Einstiegspunkten gleich. -->
        <bt:String id="groupLabel" DefaultValue="{t['rubrik']}"/>
        <bt:String id="btnLabel"   DefaultValue="{t['knopf']}"/>
        <bt:String id="btnTitle"   DefaultValue="{t['titel_verfassen']}"/>
        <bt:String id="selfBtnTitle"   DefaultValue="{t['titel_lesen']}"/>
      </bt:ShortStrings>
      <bt:LongStrings>
        <bt:String id="btnDesc" DefaultValue="{t['info_verfassen']}"/>
        <bt:String id="selfBtnDesc" DefaultValue="{t['info_lesen']}"/>
      </bt:LongStrings>
    </Resources>
    </VersionOverrides>
"""


KNOPF_LOKAL_PFAD = "/addin/lokal/manifest.xml"


@router.get(KNOPF_LOKAL_PFAD)
async def addin_manifest_lokal(request: Request):
    """Knopf-Manifest für Exchange lokal (New-App), siehe knopf_manifest_xml."""
    from fastapi.responses import Response
    manifest_abruf_loggen(request, "Knopf (Exchange lokal)")
    if addin_umstieg.gesperrt():
        return _zurueckgehalten()
    return Response(content=knopf_manifest_xml(_addin_base_url(request), lokal=True),
                    media_type="application/xml")


def knopf_manifest_xml(base: str, lokal: bool = False) -> str:
    """Manifest des Knopf-Add-ins. Setzt dabei die Fassung (_manifest_version)
    — auch ohne Abruf von außen, siehe manifest_staende_auffrischen().

    `lokal`: Fassung für Exchange lokal (2016/2019/SE) — OHNE die innere
    VersionOverridesV1_1 (Mailbox 1.13: Anheften, Lese-Knopf ohne Mail).
    Exchange lokal unterstützt die Mailbox-Sätze 1.1–1.5 (MS Learn, „Outlook
    JavaScript API requirement sets“, Tabelle „Exchange server support“) und
    lehnt das Manifest beim Einspielen ab, sobald irgendwo mehr verlangt wird —
    auch in einer VersionOverrides (Exchange SE 15.2.2562.17: „The
    API version (1.13) required by this app isn't supported by the Exchange
    Server version“). Dieselbe Kennung wie für Exchange Online (Begründung beim
    Abschnitt „Bereitstellung in Exchange lokal“). Eigene Fassung (`_ADDIN_MANIFEST_LOKAL_STAND`), sonst
    zählten abwechselnde Abrufe beider Fassungen die Version hoch."""
    hostname = base.split("://")[-1].split(":")[0]
    # Stable add-in ID derived from the hostname so it never changes across restarts.
    addin_id = knopf_addin_id(kennungs_host(hostname))
    schluessel = "_ADDIN_MANIFEST_LOKAL_STAND" if lokal else "_ADDIN_MANIFEST_STAND"
    xml, version = mit_fassung(schluessel, lambda t: _knopf_bauen(base, hostname, addin_id, lokal, t),
                               abdruck=_befehlssymbole_abdruck, gen=addin_umstieg.knopf_generation())
    return xml.replace("__VERSION__", version, 1)


def _knopf_bauen(base: str, hostname: str, addin_id: str, lokal: bool, t: dict) -> tuple[str, str]:
    symbol, g2 = t["symbol"], int(t["gen"]) >= 2
    hosts_v10, hosts_v11 = _manifest_hosts(False, symbol), _manifest_hosts(True, symbol)
    # Generation 2: Die Auswahl der Signatur für die offene Mail liegt im Verfassen-Add-in; dieser Knopf öffnet
    # beim Schreiben dieselbe Seite wie beim Lesen. Die Adresse unter FormSettings bleibt (Exchange bildet daraus
    # das `aud` des Identitätstokens).
    beim_schreiben = "/self" if g2 else KNOPF_FORM_PFAD
    v11 = "" if lokal else _knopf_v11(base, t, hosts_v11)
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<OfficeApp
  xmlns="http://schemas.microsoft.com/office/appforoffice/1.1"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xmlns:bt="http://schemas.microsoft.com/office/officeappbasictypes/1.0"
  xsi:type="MailApp">

  <Id>{addin_id}</Id>
  <Version>__VERSION__</Version>
  <ProviderName>{t['anbieter']}</ProviderName>
  <DefaultLocale>de-DE</DefaultLocale>
  <DisplayName DefaultValue="{t['name_knopf']}"/>
  <Description DefaultValue="{t['beschreibung']}"/>
  <IconUrl DefaultValue="{base}{SYMBOL_PFAD}/{symbol}/32.png"/>
  <HighResolutionIconUrl DefaultValue="{base}{SYMBOL_PFAD}/{symbol}/64.png"/>
  <SupportUrl DefaultValue="{base}"/>
  <AppDomains>
    <AppDomain>{hostname}</AppDomain>
  </AppDomains>
  <Hosts>
    <Host Name="Mailbox"/>
  </Hosts>
  <Requirements>
    <Sets>
      <Set Name="Mailbox" MinVersion="1.1"/>
    </Sets>
  </Requirements>
  <FormSettings>
    <Form xsi:type="ItemEdit">
      <DesktopSettings>
        <SourceLocation DefaultValue="{base}{KNOPF_FORM_PFAD}"/>
      </DesktopSettings>
    </Form>
  </FormSettings>
  <Permissions>ReadWriteItem</Permissions>
  <Rule xsi:type="RuleCollection" Mode="Or">
    <Rule xsi:type="ItemIs" ItemType="Message" FormType="Edit"/>
  </Rule>

  <VersionOverrides
    xmlns="http://schemas.microsoft.com/office/mailappversionoverrides"
    xmlns:bt="http://schemas.microsoft.com/office/officeappbasictypes/1.0"
    xsi:type="VersionOverridesV1_0">

    <Requirements>
      <bt:Sets DefaultMinVersion="1.3">
        <bt:Set Name="Mailbox"/>
      </bt:Sets>
    </Requirements>

{hosts_v10}
    <Resources>
      <bt:Images>
{befehl_images(base, t['symbol'])}
      </bt:Images>
      <bt:Urls>
        <bt:Url id="functionFile" DefaultValue="{base}/addin/function"/>
        <bt:Url id="taskpaneUrl"  DefaultValue="{base}{beim_schreiben}"/>
        <bt:Url id="selfUrl"      DefaultValue="{base}/self"/>
      </bt:Urls>
      <bt:ShortStrings>
        <!-- Im Menuband steht der Gruppenname UNTEN, die Knopfbeschriftung
             direkt unter dem Symbol. Rubrik = Gateway-Name (der Urheber),
             Knopf = was er tut — an beiden Einstiegspunkten gleich. -->
        <bt:String id="groupLabel" DefaultValue="{t['rubrik']}"/>
        <bt:String id="btnLabel"   DefaultValue="{t['knopf']}"/>
        <bt:String id="btnTitle"   DefaultValue="{t['titel_verfassen']}"/>
        <bt:String id="selfBtnTitle"   DefaultValue="{t['titel_lesen']}"/>
      </bt:ShortStrings>
      <bt:LongStrings>
        <bt:String id="btnDesc" DefaultValue="{t['info_verfassen']}"/>
        <bt:String id="selfBtnDesc" DefaultValue="{t['info_lesen']}"/>
      </bt:LongStrings>
    </Resources>
{v11}  </VersionOverrides>
</OfficeApp>"""
    return xml, _ohne_adresse(xml, base, hostname, addin_id)


# ── Bereitstellung in Exchange lokal (Hybrid-Nutzer, seit v1.12.69) ──────────
#
# Postfächer in der lokalen Exchange-Organisation erreicht „Integrierte Apps“
# nicht (MS Learn, „Requirements to use centralized deployment“: „Add-in
# deployment to an Exchange on-premises Mailbox“ unter „not supported“). Der
# Weg ist New-App in der Exchange-Verwaltungsshell (MS Learn, New-App: gilt für
# Exchange 2016/2019/SE). Parameter dort belegt: -OrganizationApp, -Url bzw.
# -FileData, -ProvidedTo Everyone, -DefaultStateForUser Enabled. Für -Url muss
# der Exchange-SERVER die Adresse erreichen, Umleitungen nimmt er nicht („URLs
# with redirections are not supported“). Hauptweg ist -FileData: Mit Exchange SE
# scheitert -Url mit „The app couldn't be downloaded.“, obwohl Invoke-WebRequest
# auf demselben Server die Adresse abruft: Der Exchange-Dienst scheitert vor
# dem Netz (eigener Dienstkontext/WinHTTP statt Sitzungs-Proxy).
# Manifeste: Verfassen-Add-in unverändert (verlangt höchstens Mailbox 1.5).
# Knopf-Add-in in eigener Fassung ohne Mailbox 1.13
# (knopf_manifest_xml(lokal=True), KNOPF_LOKAL_PFAD) — die Exchange-Online-
# Fassung lehnt Exchange lokal ab.
# Kennung: dieselbe wie in Exchange Online. Die lokale Organisation und
# „Integrierte Apps“ sind getrennte Kataloge; ein Postfach sieht nur den des
# Servers, auf dem es liegt. Wird ein Hybrid-Postfach nach Exchange Online
# verschoben, ist es für Outlook DASSELBE Add-in (Einstellungen am Postfach
# hängen an der Kennung), und die Postfachprüfung erkennt es an der einen
# Kennung. Eine zweite Kennung brächte nach dem Umzug nichts, nur ein
# verwaistes lokales Add-in mit anderer Identität.
# Eine neue Fassung: Remove-App -Identity <AppId> -OrganizationApp, dann New-App
# erneut — beides Parameter laut MS Learn; ein Aktualisieren an Ort und Stelle
# beschreibt Microsoft für New-App nicht.

LOKAL_DATEI = {"verfassen": "exo-signatur-verfassen.xml", "knopf": "exo-signatur-addin.xml"}


def lokal_bereitstellung(base: str) -> list[dict]:
    """Je Add-in die Befehle für die Exchange-Verwaltungsshell (lokal). EINE
    Quelle für Einrichtungsseite und Test. Werte nur als PowerShell-Literal."""
    import ps_text
    from webui.routen import addin_verfassen
    host = base.split("://")[-1].split(":")[0]
    namen = addin_namen()
    aus = []
    for art, url, kennung in (
            ("verfassen", base + "/addin/verfassen/manifest.xml", addin_verfassen.addin_id(kennungs_host(host))),
            ("knopf", base + KNOPF_LOKAL_PFAD, knopf_addin_id(kennungs_host(host)))):
        if art == "knopf" and addin_umstieg.gesperrt():
            continue
        pfad = "C:\\Temp\\" + LOKAL_DATEI[art]     # Beispielpfad, nach dem Herunterladen anpassen
        aus.append({
            "art": art, "name": namen[art], "url": url, "kennung": kennung,
            "datei": LOKAL_DATEI[art],
            "neu_url": (f"New-App -OrganizationApp -Url {ps_text.quoted(url)}"
                        " -ProvidedTo Everyone -DefaultStateForUser Enabled"),
            "neu_datei": ("New-App -OrganizationApp -FileData ([System.IO.File]::ReadAllBytes("
                          f"{ps_text.quoted(pfad)}))"
                          " -ProvidedTo Everyone -DefaultStateForUser Enabled"),
            "entfernen": f"Remove-App -Identity {ps_text.quoted(kennung)} -OrganizationApp -Confirm:$false",
        })
    return aus


ZENTRAL_DATEI = {"verfassen": "exo-signatur-verfassen.xml", "knopf": "exo-signatur-addin.xml",
                 "senden": "exo-signatur-senden.xml"}
_ZENTRAL_STAND = {"verfassen": "_ADDIN_VERFASSEN_STAND", "knopf": "_ADDIN_MANIFEST_STAND",
                  "senden": "_ADDIN_SENDEN_STAND"}


def zentral_bereitstellung(base: str) -> list[dict]:
    """Je Add-in der Befehl, der die Fassung in „Integrierte Apps“ (zentrale Bereitstellung) aktualisiert —
    zum Kopieren, am Administrationsrechner in Windows PowerShell. Das Gateway führt ihn nicht aus: Die Anmeldung
    des Moduls O365CentralizedAddInDeployment ist nur für ein Administratorkonto möglich.

    `Set-OrganizationAddIn` nimmt eine DATEI (`-ManifestPath`), keine Adresse; der Befehl lädt das Manifest deshalb
    zuerst herunter. `-ProductId` ist die Kennung aus dem Manifest. EINE Quelle für Einrichtungsseite und Test;
    Kennung und Adresse kommen aus denselben Funktionen wie bei den Manifesten und der Postfachprüfung.
    Werte nur als PowerShell-Literal (ps_text)."""
    import ps_text
    from webui.routen import addin_senden, addin_verfassen
    host = kennungs_host(base.split("://")[-1].split(":")[0])
    namen = addin_namen()
    aus = []
    for art, url, kennung in (
            ("verfassen", base + "/addin/verfassen/manifest.xml", addin_verfassen.addin_id(host)),
            ("knopf", base + "/addin/manifest.xml", knopf_addin_id(host)),
            ("senden", base + "/addin/senden/manifest.xml", addin_senden.addin_id(host))):
        if art == "knopf" and addin_umstieg.gesperrt():
            continue
        datei = ZENTRAL_DATEI[art]
        stand = settings_store.get(_ZENTRAL_STAND[art]) or {}
        aus.append({
            "art": art, "name": namen[art], "url": url, "kennung": kennung,
            "fassung": str(stand.get("version") or "") if isinstance(stand, dict) else "",
            "grund": "; ".join(g for g in (stand.get("grund") or []) if isinstance(g, str)) if isinstance(stand, dict) else "",
            "befehl": (f"Invoke-WebRequest {ps_text.quoted(url)} -OutFile \"$env:TEMP\\{datei}\"\n"
                       f"Set-OrganizationAddIn -ProductId {ps_text.quoted(kennung)} "
                       f"-ManifestPath \"$env:TEMP\\{datei}\""),
        })
    return aus


ZENTRAL_ANMELDUNG = ("Import-Module O365CentralizedAddInDeployment\n"
                     "Connect-OrganizationAddInService")


def manifest_staende_auffrischen() -> None:
    """Fassungen aller Manifeste neu bestimmen, ohne dass jemand sie abruft.

    Die Fassung entsteht beim Erzeugen des Manifests (_manifest_version) und
    wird gemerkt — nicht nur beim Abruf, denn ein per Adresse in „Integrierte
    Apps“ bereitgestelltes Add-in ruft Microsoft selten ab. Sonst bliebe nach
    einem Gateway-Update mit geändertem Manifest der gemerkte Stand alt, die
    Postfachprüfung vergliche alt mit alt und meldete „aktuell“, obwohl Outlook
    das Manifest ohne die neuen Ereignisse hat.

    Die Adresse ist für die Fassung ohne Belang (_ohne_adresse nimmt sie
    heraus); ohne eingestellte Außenadresse wird nichts aufgefrischt."""
    import aussenadresse
    base = (aussenadresse.konfiguriert() or "").rstrip("/")
    if not base:
        return
    from webui.routen import addin_verfassen
    knopf_manifest_xml(base)
    knopf_manifest_xml(base, lokal=True)
    addin_verfassen.verfassen_manifest_xml(base)
    from webui.routen import addin_senden
    addin_senden.senden_manifest_xml(base)


@router.get("/addin/icon/{size_str}")
async def addin_icon(size_str: str):
    """Symbol des Verfassen-Add-ins (und des Diagnose-Add-ins) als PNG: die kleinste vorhandene Größe ≥ der
    angefragten, Outlook skaliert herunter, nie hoch. Die Adresse bleibt, das Bild dahinter ist `verfassen`."""
    try:
        size = int(size_str.split(".")[0])
    except ValueError:
        size = 32
    from fastapi.responses import Response
    n = next((g for g in BEFEHL_PNG_GROESSEN if g >= size), BEFEHL_PNG_GROESSEN[-1])
    return Response(content=befehl_png("verfassen", n), media_type="image/png")


_SYMBOL_DIR = Path(__file__).resolve().parent.parent / "static" / "symbol"
SYMBOL_GROESSEN = (16, 32, 64, 80, 128, 192)

# Symbole der Knöpfe und Gruppen (static/symbole/<name>-<n>.png, gerendert von
# tools/symbole_rendern.py). Größen: 16, 20 und 32 verlangt Microsoft, die übrigen
# empfiehlt sie (MS Learn „Icons for Office Add-in commands“); Outlook wählt selbst.
# Jedes Symbol hat eine EIGENE Adresse: Ein späterer Tausch des Bildes braucht dann
# kein neues Manifest.
BEFEHL_DIR = Path(__file__).resolve().parent.parent / "static" / "symbole"
BEFEHL_NAMEN = ("sammel", "umschlag", "abwesenheit", "verfassen", "schloss", "siegel", "zahnrad", "info")
BEFEHL_GROESSEN = (16, 20, 24, 32, 40, 48, 64, 80, 96)
BEFEHL_PNG_GROESSEN = BEFEHL_GROESSEN + (192,)     # 192: Teams-App (color.png)
SYMBOL_PFAD = "/addin/symbol"


def befehl_png(name: str, n: int) -> bytes:
    if name not in BEFEHL_NAMEN or n not in BEFEHL_PNG_GROESSEN:
        raise KeyError((name, n))
    return (BEFEHL_DIR / f"{name}-{n}.png").read_bytes()


def befehl_images(base: str, name: str) -> str:
    """<bt:Image>-Zeilen für <Resources>: id `<name><Größe>`."""
    return "\n".join(f'          <bt:Image id="{name}{n}" DefaultValue="{base}{SYMBOL_PFAD}/{name}/{n}.png"/>'
                      for n in BEFEHL_GROESSEN)


def befehl_icon(name: str, einzug: str = "                    ") -> str:
    """<bt:Image>-Zeilen eines <Icon>: alle Größen des Symbols."""
    return "\n".join(f'{einzug}<bt:Image size="{n}" resid="{name}{n}"/>' for n in BEFEHL_GROESSEN)


# Bilder des Verfassen-Add-ins: eigene Bild-IDs (`verf16/32/80`) und eigene, versionierte Adressen. Microsoft Learn
# („Image element“): „To force the use of new icons on your end-user's computers, you must give the new icons
# different URLs from the old ones.“ Die älteren Adressen (/addin/icon/…) bleiben erreichbar, weil Manifeste im Feld
# sie nutzen. Die Antworten tragen KEIN Cache-Control (Learn: sonst ersetzt Office das Bild durch ein Standardbild).
BILD_PFAD = "/addin/bild/v2"


def verfassen_bild_url(base: str, n: int) -> str:
    return f"{base}{BILD_PFAD}/verfassen/{n}.png"


def verfassen_bilder(base: str) -> str:
    """<bt:Image>-Zeilen des Verfassen-Manifests: id `verf<Größe>`."""
    return "\n".join(f'          <bt:Image id="verf{n}" DefaultValue="{verfassen_bild_url(base, n)}"/>'
                      for n in (16, 32, 80))


@router.get(BILD_PFAD + "/verfassen/{datei}")
async def addin_bild_verfassen(datei: str):
    """Symbol des Verfassen-Add-ins unter der versionierten Adresse: kleinste Größe ≥ der angefragten."""
    from fastapi.responses import Response
    try:
        groesse = int(datei.removesuffix(".png"))
    except ValueError:
        from fastapi import HTTPException
        raise HTTPException(status_code=404)
    n = next((g for g in BEFEHL_PNG_GROESSEN if g >= groesse), BEFEHL_PNG_GROESSEN[-1])
    return Response(content=befehl_png("verfassen", n), media_type="image/png")


@router.get(SYMBOL_PFAD + "/{name}/{datei}")
async def addin_befehlssymbol(name: str, datei: str):
    """Symbol eines Knopfes oder einer Gruppe (`<Größe>.png`) — nur die bekannten."""
    from fastapi.responses import Response
    try:
        n = int(datei.removesuffix(".png"))
        return Response(content=befehl_png(name, n), media_type="image/png")
    except (ValueError, KeyError):
        from fastapi import HTTPException
        raise HTTPException(status_code=404)


def _befehlssymbole_abdruck() -> None:
    """Die Bilder von Knopf-Add-in, Senden-Add-in und Teams-App zählen NICHT zur Fassung.

    Sie stehen hinter gleichbleibenden Adressen (/addin/symbol/<name>/<n>.png); ein
    Bildtausch wirkt, sobald der Client sie neu holt, und braucht weder neues Manifest
    noch Zustimmung im Admin Center. `None` heißt für _fassung_bleibt/_grund: kein
    Symbolanteil. Das Verfassen-Add-in hat seinen eigenen Abdruck (_symbol_abdruck)."""
    return None


def _symbol_abdruck() -> str:
    """Prüfsumme aller Symbole, die Manifeste und Teams-Paket ausliefern.

    Die gerenderten Dateien, nicht favicon.svg: Neu gerendert ändert sich das
    Bild auch bei gleichem SVG (anderer Renderer). Geht in _manifest_version ein."""
    import hashlib
    h = hashlib.sha256()
    for n in SYMBOL_GROESSEN:
        h.update((_SYMBOL_DIR / f"{n}.png").read_bytes())
    h.update(_umriss_png(32))
    return h.hexdigest()


def _umriss_png(size: int) -> bytes:
    """Briefumschlag weiß auf TRANSPARENT (RGBA) — das verlangt das
    Teams-App-Manifest für das „outline"-Symbol (32×32, einfarbig). Das farbige
    Zeichen taugt dafür nicht."""
    import struct, zlib
    hinter = (0, 0, 0, 0)
    vorne = (255, 255, 255, 255)

    pixels = [[hinter] * size for _ in range(size)]

    def put(row: int, col: int) -> None:
        if 0 <= row < size and 0 <= col < size:
            pixels[row][col] = vorne

    def bline(r1: int, c1: int, r2: int, c2: int, w: int = 1) -> None:
        dr, dc = abs(r2 - r1), abs(c2 - c1)
        sr, sc = (1 if r1 < r2 else -1), (1 if c1 < c2 else -1)
        err = dr - dc
        while True:
            for tr in range(-(w // 2), w // 2 + 1):
                for tc in range(-(w // 2), w // 2 + 1):
                    put(r1 + tr, c1 + tc)
            if r1 == r2 and c1 == c2:
                break
            e2 = 2 * err
            if e2 > -dc:
                err -= dc; r1 += sr
            if e2 < dr:
                err += dr; c1 += sc

    s = size / 32.0
    w = max(2, round(2.5 * s))  # bold stroke so the shape reads at 16px

    # Kräftiger Umriss, damit der Umschlag auf 32 px lesbar bleibt.
    top, bot = round(9 * s), round(24 * s)
    left, right = round(5 * s), round(27 * s)
    midR, midC = round(17 * s), round(16 * s)
    bline(top, left,  top,  right, w)   # top edge
    bline(bot, left,  bot,  right, w)   # bottom edge
    bline(top, left,  bot,  left,  w)   # left edge
    bline(top, right, bot,  right, w)   # right edge
    bline(top, left,  midR, midC,  w)   # flap: left corner → centre
    bline(top, right, midR, midC,  w)   # flap: right corner → centre

    raw = b""
    for row in pixels:
        raw += b"\x00" + b"".join(bytes(px) for px in row)

    def _chunk(tag: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    farbtyp = 6                    # RGBA
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, farbtyp, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(raw))
        + _chunk(b"IEND", b"")
    )


@router.get("/addin/function", response_class=HTMLResponse)
async def addin_function(request: Request):
    """Minimal function-file page required by Office Add-in DesktopFormFactor."""
    html = (
        "<!DOCTYPE html><html><head>"
        '<meta charset="UTF-8">'
        '<script src="https://appsforoffice.microsoft.com/lib/1.1/hosted/office.js"></script>'
        "<script>Office.onReady(function(){});</script>"
        "</head><body></body></html>"
    )
    return HTMLResponse(content=html, headers={"Cache-Control": _NO_STORE})


@router.get("/api/addin/signature")
async def api_addin_signature(request: Request, email: str, template: str = "",
                              user: str = Depends(_require_self)):
    """Return the rendered (marked) signature HTML for the add-in taskpane."""
    email = _addin_postfach(request, email, user)
    if not email:
        return JSONResponse({"marked_html": "", "preview_html": ""})
    _lokal_gesehen(email, "knopf")
    import addin_laufzeit
    await asyncio.to_thread(addin_laufzeit.benutzt, email, "knopf")

    import mail_processor
    import policies
    mailbox_cfg = _addin_cfg(email)
    if policies.ohne_signatur(mailbox_match_eintrag(email)):
        # Nur S/MIME: auch der Knopf fügt nichts ein (policies.ohne_signatur).
        return JSONResponse({"marked_html": "", "preview_html": "", "ohne_signatur": True})
    default_template = mailbox_cfg["template"]

    # Use requested template only if it's in the user's allowed set
    allowed = _addin_allowed_templates(email, mailbox_cfg)
    req = (template or "").strip()
    template_name = req if (req and req in allowed) else default_template

    try:
        user_data = await graph_client.get_user(email)
    except Exception:
        user_data = graph_client.UserData(mail=email)

    sig_html, _sig_txt = signature_engine.render(user_data, template_name)
    if not sig_html:
        log.info("Add-in-Aufgabenbereich: Vorlage %r für %s ergibt keine Signatur",
                 template_name, email)
        return JSONResponse({"marked_html": "", "preview_html": ""})

    # Banner und Disclaimer nach denselben Regeln wie beim automatischen Einsetzen: Der Signaturbereich
    # wird im Ganzen ersetzt, ohne sie wären sie nach dem Einfügen weg.
    import addin_block
    import sig_thread
    from webui.routen import addin_verfassen as _av
    ident, _daten, zusatz = await _av.zusatz_zum_einfuegen(email, request)
    marked = markiert(sig_html) + addin_block.zusatz_html(zusatz)
    # Zu groß für setSignatureAsync: Die Taskpane fügt dann über den ganzen Text
    # ein (body.setAsync, Grenze 1.000.000) statt über den Signaturbereich.
    zu_gross = signatur_zu_gross(marked)
    if zu_gross:
        log.warning("Add-in-Aufgabenbereich: Signatur %r für %s hat %d Zeichen — Outlooks "
                    "Signaturbereich nimmt höchstens %d (eingebettetes Bild in der Vorlage?)",
                    template_name, email, zu_gross, OUTLOOK_SIGNATUR_MAX)
    else:
        log.info("Add-in-Aufgabenbereich: Signatur %r für %s geliefert (%d Zeichen)",
                 template_name, email, signatur_laenge(marked))
    return JSONResponse({"marked_html": marked,
                         "preview_html": sig_html + "".join(t["html"] for t in zusatz),
                         # Das Gateway setzt sie beim Senden selbst und lässt eine schon eingefügte stehen.
                         "von_selbst": bool(settings_store.get("BAUSTEIN_SIG_GATEWAY") and settings_store.get("SKIP_DUPLICATE_SIG")),
                         "vorlage_kennung": sig_thread.vorlage_kennung(template_name),
                         "kennzeichen": addin_block.kennzeichen(_av.postfach_schluessel(ident), marked, zusatz),
                         "zu_gross": zu_gross, "max": OUTLOOK_SIGNATUR_MAX})


def addin_namen() -> dict[str, str]:
    """{"verfassen", "knopf", "senden"} → Anzeigename des Add-ins, wie im Manifest (und
    damit im Admin Center). EINE Quelle für Manifeste und Postfach-Status."""
    import html as _html
    t = _manifest_texte()
    return {"verfassen": _html.unescape(t["name_verfassen"]),
            "knopf": _html.unescape(_manifest_texte(gen=addin_umstieg.knopf_generation())["name_knopf"]),
            # wie DisplayName im Manifest des Senden-Add-ins (addin_senden.senden_manifest_xml)
            "senden": _html.unescape(t["name_senden"])}


def markiert(sig_html: str) -> str:
    """Signatur mit den Markierungen, an denen das Gateway sie wiedererkennt.
    Seit v1.12.63 in mail_processor.markiert — dieselbe Quelle für
    Aufgabenbereich, Verfassen-Ereignis und die OWA-Signatur lokal."""
    return mail_processor.markiert(sig_html)


@router.get("/api/addin/templates")
async def api_addin_templates(request: Request, email: str,
                              user: str = Depends(_require_self)):
    """Return list of templates available for this user in the add-in."""
    email = _addin_postfach(request, email, user)
    import policies
    if policies.ohne_signatur(mailbox_match_eintrag(email)):
        return JSONResponse({"templates": [], "default": "", "ohne_signatur": True})
    mailbox_cfg = _addin_cfg(email)
    allowed = _addin_allowed_templates(email, mailbox_cfg)
    default_template = mailbox_cfg["template"]
    return JSONResponse({"templates": allowed, "default": default_template})


@router.get("/api/addin/update-redirect-uri")
async def addin_update_redirect_uri(request: Request, user: str = Depends(_require_admin)):
    """Start PKCE flow to add the external (no-port) redirect URI to the Bootstrap app in Entra.

    Uses the OLD registered URI (with port) as PKCE callback so the roundtrip completes
    when triggered from the internal URL (e.g. https://gateway.contoso.com:8080).
    The callback handler then registers the NEW no-port URI via patch_bootstrap_redirect_uri.
    Afterwards SSO via App Proxy (port 443) works without hitting :8080.
    """
    hostname = settings_store.get("PUBLIC_HOSTNAME") or ""
    port = config.WEBUI_PORT
    suffix = f":{port}" if port and port != 443 else ""
    old_uri = f"https://{hostname}{suffix}/auth/callback" if hostname else f"http://localhost:{port}/auth/callback"
    # Ist die Aussenadresse schon registriert, über sie zurückkehren: Derselbe
    # Weg ergänzt seit v1.9.173 auch NAA, und dafür ruft man ihn von außen auf
    # (die Anmeldeprüfung bietet ihn an), nicht über den internen Port.
    import aussenadresse
    extern = aussenadresse.konfiguriert()
    if extern and f"{extern}/auth/callback" in (settings_store.get("BOOTSTRAP_REDIRECT_URIS") or []):
        old_uri = f"{extern}/auth/callback"
    _state, auth_url = pkce_mod.create_session(old_uri, flow="patch_redirect_uri")
    return RedirectResponse(auth_url)


