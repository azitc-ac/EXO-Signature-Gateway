"""Anmeldung, Sitzungen und Zugangsberechtigte.

Der Weg hinein: Anmeldung über den Microsoft-Dienst, lokales Kennwort als
Notzugang, Abmeldung — und die Verwaltung derer, die überhaupt hereindürfen.

⚠️ Was hier steht, entscheidet über den Zugang zum ganzen Gateway. Zwei
Adressen sind bewusst ohne Wache erreichbar, weil vor der Anmeldung noch keine
Sitzung besteht (`/auth/local`, `/auth/callback`); `tests/test_wachen.py`
führt sie namentlich, damit das eine Entscheidung bleibt und keine Lücke wird.

"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import (HTMLResponse, JSONResponse, PlainTextResponse,
                               RedirectResponse, StreamingResponse)

import asyncio
import html as _html
import json as _json
import re
import urllib.parse

import aenderungsprotokoll
import config
import graph_client
import pkce as pkce_mod
import settings_store
import sso as sso_mod

from webui.deps import (
    angemeldet_protokollieren,
    client_ip,
    templates, log, _gateway_name, _check_auth, _require_admin,
    _get_session_user, _get_session_role, self_service_rolle,
    LOKALER_ADMIN,
    admin_anmeldung,
)
from webui.hilfen import _build_redirect_uri

router = APIRouter()


def _cookie_secure(request: Request | None = None) -> bool:
    """`Secure`-Flag nur setzen, wenn die Anmeldung über TLS läuft.

    TLS liegt vor, wenn das Gateway selbst TLS ausliefert (lokales Zertifikat), die Anfrage laut Server als
    https ankam (hinter einem Proxy gilt `X-Forwarded-Proto` nur von dessen vertrauter Adresse — die Auswertung
    übernimmt der Webserver, nicht dieser Code) oder der Betreiber das Gateway als „hinter einem TLS-Proxy“
    ausgewiesen hat (`WEBUI_HINTER_TLS_PROXY`).

    Vor dem Zertifikat bedient das Gateway die Weboberfläche über HTTP (main.py
    schaltet TLS erst mit vorhandenem Cert). Ein `Secure`-Cookie würde dann über
    die öffentliche http-Adresse NICHT gespeichert — die Anmeldung „gelingt",
    haftet aber nicht, und man kommt nicht in die Einrichtung. Sobald TLS steht,
    wird das Flag gesetzt und der Schutz greift wie zuvor."""
    from pathlib import Path
    if Path(config.SMTP_TLS_CERT).exists() or settings_store.get("WEBUI_HINTER_TLS_PROXY") is True:
        return True
    return request is not None and request.url.scheme == "https"


def _sso_external_host() -> str:
    """Return the hostname the SSO redirect_uri is registered for, or ''."""
    external = (settings_store.get("ADDIN_BASE_URL") or "").rstrip("/")
    if external:
        return urllib.parse.urlparse(external).hostname or ""
    hostname = settings_store.get("PUBLIC_HOSTNAME") or ""
    return hostname.split(":")[0]

def _sso_host_matches(request: Request) -> bool:
    """True if the browser's Host header matches the configured SSO hostname.

    When False, the SSO button would redirect the user to a different host
    (the Azure VM) after login — so we hide it and surface local login instead.
    Returns True when no external hostname is configured (no mismatch possible).
    """
    ext = _sso_external_host()
    if not ext:
        return True
    req_host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").lower()
    req_host = req_host.split(":")[0]
    return req_host == ext.lower()

def _setup_redirect_uri() -> str:
    """Redirect URI for the popup setup-login.

    Uses the public HTTPS callback — which lands back on this gateway, so the popup
    can self-close (postMessage + window.close) — but only once that HTTPS redirect is
    actually registered on the Bootstrap app (recorded in BOOTSTRAP_REDIRECT_URIS after
    the first login / by patch_bootstrap_redirect_uri). Otherwise falls back to the
    localhost callback (copy-paste flow), which works on the very first login before the
    HTTPS redirect has been added — avoids AADSTS50011 on a fresh Bootstrap app.
    """
    https_uri = _build_redirect_uri(sso=True)
    if https_uri.startswith("https://"):
        registered = settings_store.get("BOOTSTRAP_REDIRECT_URIS") or []
        if https_uri in registered:
            return https_uri
    return _build_redirect_uri()

def _endet_lokal(redirect_uri: str) -> bool:
    """Kehrt die Anmeldung auf localhost zurück? Dann scheitert die Verbindung im
    Browser, und die Adresse muss aus der Adresszeile eingefügt werden."""
    return redirect_uri.startswith("http://localhost")


def einrichtung_fehlertext(fehler: str) -> str:
    """Fehler beim Hinterlegen des Zertifikats, mit dem Weg für den Nutzer."""
    if "Authorization_RequestDenied" in fehler or "→ 403" in fehler:
        return ("Das angemeldete Konto darf die App-Registrierung nicht ändern "
                "(Entra: Insufficient privileges). Das Zertifikat wurde nicht "
                "hinterlegt; das Gateway meldet sich weiter mit dem Client Secret an. "
                "Melde dich mit einem Konto an, das die Rolle Globaler Administrator "
                "hat (bei PIM die Rolle vorher aktivieren), und wiederhole "
                "„Erneut anmelden“.")
    return f"Das Zertifikat konnte nicht hinterlegt werden: {fehler[:300]}"


def _popup_seite(ok: bool, ueberschrift: str, text: str, nachricht: dict,
                 schliessen_ms: int = 1200, breite: int = 420) -> str:
    """Abschlussfenster eines Anmelde-Popups: zeigt das Ergebnis, meldet es dem
    öffnenden Fenster und schließt sich bei Erfolg.

    EIN Baustein für alle Abläufe. Der Fehlertext (oft eine Graph-Antwort) darf
    nicht roh ins HTML, und die Nachricht nicht per `repr` entstehen — das ist
    ein Python-, kein JavaScript-Literal."""
    # Jedes „<“ als \u003c: kein Fehlertext kann den Skriptblock beenden.
    nachricht_js = _json.dumps(nachricht).replace("<", "\\u003c")
    farbe = "#16a34a" if ok else "#dc2626"
    schliessen = f"setTimeout(function(){{window.close();}},{schliessen_ms});" if ok else ""
    return f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><title>{_html.escape(ueberschrift)}</title></head>
<body style="font-family:sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;background:#f8fafc">
<div style="text-align:center;padding:40px;max-width:{breite}px">
  <div style="font-size:52px;margin-bottom:16px">{"✓" if ok else "✗"}</div>
  <h2 style="color:{farbe};margin:0 0 10px">{_html.escape(ueberschrift)}</h2>
  <p style="color:#64748b;margin:0">{_html.escape(text)}</p>
</div>
<script>
  try {{ window.opener && window.opener.postMessage({nachricht_js}, window.opener.location.origin); }} catch(e) {{}}
  {schliessen}
</script>
</body></html>"""


def _setup_callback_page(ok: bool, msg: str = "") -> str:
    """Self-closing page for the popup setup-login (HTTPS-redirect variant).
    Signals the opener (wizard tab) to reload, then closes the popup."""
    if ok:
        return _popup_seite(True, "Entra-Login abgeschlossen",
                            "App-Registrierung eingerichtet. Dieses Fenster schließt sich…",
                            {"type": "setup-auth-done"})
    return _popup_seite(False, "Setup fehlgeschlagen", msg or "Unbekannter Fehler",
                        {"type": "setup-auth-fail", "msg": msg})


def _arm_callback_page(ok: bool, msg: str = "") -> str:
    if ok:
        return _popup_seite(True, "Azure-Verbindung hergestellt", "Dieses Fenster schließt sich…",
                            {"type": "arm-auth-done"})
    return _popup_seite(False, "Verbindung fehlgeschlagen", msg or "Unbekannter Fehler",
                        {"type": "arm-auth-fail", "msg": msg})


def _watchdog_callback_page(ok: bool, msg: str = "", app_id: str = "") -> str:
    if ok:
        return _popup_seite(True, "Berechtigungen erteilt",
                            "App-Rolle + Global Reader gesetzt. Dieses Fenster schließt sich…",
                            {"type": "watchdog-grants-done", "app_id": app_id},
                            schliessen_ms=1500, breite=460)
    return _popup_seite(False, "Erteilung fehlgeschlagen", msg or "Unbekannter Fehler",
                        {"type": "watchdog-grants-fail", "msg": msg}, breite=460)


def _fehler_page(flow: str, msg: str) -> str:
    """Gescheiterte Anmeldung im Fenster des Ablaufs zeigen und dem öffnenden Fenster melden. Nie eine ganze Seite der
    Verwaltung: Der Rücksprung kommt ohne Anmeldung am Gateway an."""
    return {"arm": _arm_callback_page, "berechtigungen": _berechtigungen_callback_page, "watchdog_grants": _watchdog_callback_page,
            "teams_katalog": _teams_katalog_callback_page}.get(flow, _setup_callback_page)(ok=False, msg=msg)


def _abbruch_text(fehler: str, beschreibung: str) -> str:
    if fehler in ("access_denied", "consent_required") or "AADSTS65004" in beschreibung:
        return ("Die Anmeldung oder Zustimmung bei Microsoft wurde abgelehnt oder abgebrochen. Es wurde nichts geändert. "
                "Schließe dieses Fenster und starte den Vorgang erneut.")
    return f"Microsoft meldet: {fehler}: {beschreibung[:300]}"


@router.get("/auth/start")
async def auth_start(request: Request, _: str = Depends(_require_admin)):
    """Return Azure AD auth URL as JSON (for fetch callers in the setup wizard).

    ⚠️ Nur für Gateway-Admins (seit v1.10.84). Die URL zu erzeugen ist nicht
    harmlos, nur weil das Microsoft-Token die Rechte trägt: Das Token trägt
    nur die Rechte in ENTRA — der Rücksprung führt danach
    `run_post_auth_setup` aus, und das schreibt im GATEWAY: Tenant, App und
    das angemeldete Konto als Admin in ADMIN_USERS. Ohne Wache hätte jedes
    Konto, das sich bei Microsoft anmelden kann, diesen Ablauf starten können.
    """
    # ?localhost=1 erzwingt den Localhost/Copy-Paste-Redirect (Notausgang, falls die
    # HTTPS-Redirect-URI an der Bootstrap-App doch nicht registriert ist → AADSTS50011).
    force_localhost = request.query_params.get("localhost") in ("1", "true")
    redirect_uri = _build_redirect_uri() if force_localhost else _setup_redirect_uri()
    _state, auth_url = pkce_mod.create_session(redirect_uri, flow="setup")
    return JSONResponse({"auth_url": auth_url})

@router.get("/auth/start-redirect")
async def auth_start_redirect(request: Request, _: str = Depends(_require_admin)):
    """Redirect browser directly to Azure AD for PKCE login (setup wizard)."""
    redirect_uri = _build_redirect_uri()
    _state, auth_url = pkce_mod.create_session(redirect_uri, flow="setup")
    return RedirectResponse(auth_url)

@router.get("/api/watchdog/start-grants")
async def watchdog_start_grants(mi_object_id: str = "", watcher_id: str = "",
                                _: str = Depends(_require_admin)):
    """Startet einen delegierten Azure-Login (Popup), um der Wächter-Managed-Identity
    die zwei Graph-Zuweisungen zu erteilen (App-Rolle Exchange.ManageAsApp + Entra
    „Global Reader") — mit dem Admin-Token, wie die App-Registrierung im Assistenten.
    KEIN neues stehendes Recht fürs Gateway. Liefert die Azure-Login-URL (Popup).

    Mit `watcher_id` kommt die Objekt-ID aus dem Register (keine freien Felder);
    `mi_object_id` bleibt für den manuellen/cron-Weg."""
    wid = (watcher_id or "").strip()
    oid = (mi_object_id or "").strip()
    if wid:
        import waechter_register
        e = waechter_register.holen(wid)
        oid = ((e or {}).get("azure") or {}).get("principal_id", "") if e else ""
        if not oid:
            return JSONResponse({"ok": False, "detail": "Wächter unbekannt oder ohne Objekt-ID."},
                                status_code=400)
    if len(oid) != 36 or not all(c in "0123456789abcdefABCDEF-" for c in oid):
        return JSONResponse({"ok": False, "detail": "Ungültige MI-Objekt-ID (GUID erwartet)."},
                            status_code=400)
    redirect_uri = _setup_redirect_uri()
    _state, auth_url = pkce_mod.create_session(redirect_uri, flow="watchdog_grants",
                                               extra={"mi_object_id": oid, "watcher_id": wid})
    return JSONResponse({"auth_url": auth_url, "einfuegen": _endet_lokal(redirect_uri)})

@router.get("/api/setup/berechtigungen")
async def setup_berechtigungen_status(nur: str = "", _: str = Depends(_require_admin)):
    """Soll gegen Ist der Anwendungsberechtigungen (aus dem echten App-Token).
    `nur` = kommagetrennte Rollennamen, um auf einen Funktionsbereich zu beschränken."""
    import asyncio
    import berechtigungen
    namen = [n.strip() for n in nur.split(",") if n.strip()] or None
    liste = await asyncio.to_thread(berechtigungen.status, namen)
    import graph_client
    grund = graph_client.token_wartegrund()
    return JSONResponse({"ok": True, "berechtigungen": liste, "grund": grund})


@router.get("/api/setup/berechtigungen/erteilen")
async def setup_berechtigungen_erteilen(_: str = Depends(_require_admin)):
    """Startet die Admin-Anmeldung (Popup), um fehlende Anwendungsberechtigungen der
    bestehenden Gateway-App zu erteilen — NUR Rollen, kein neues Secret/Zertifikat
    (setup_wizard.berechtigungen_nachziehen). Liefert die Login-URL."""
    redirect_uri = _setup_redirect_uri()
    _state, auth_url = pkce_mod.create_session(redirect_uri, flow="berechtigungen",
                                               scopes=pkce_mod.BERECHTIGUNGEN_SCOPES)
    return JSONResponse({"auth_url": auth_url, "einfuegen": _endet_lokal(redirect_uri)})


def _sitzung_abgelaufen_page() -> str:
    """Rückkehr von Microsoft, aber die PKCE-Sitzung ist weg (abgelaufen oder
    Neustart). Welcher Ablauf es war, ist damit unbekannt. Im POPUP (Berechtigungen,
    Einrichtung, Azure, Wächter) meldet die Seite das dem öffnenden Fenster und
    bleibt stehen, statt auf der Gateway-Anmeldung zu landen, nach der nichts
    geschähe. Ohne öffnendes Fenster (SSO als ganze Seite): zur Anmeldung."""
    minuten = pkce_mod._SESSION_TTL // 60
    return f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Anmeldung abgelaufen</title></head>
<body style="font-family:sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;background:#f8fafc">
<div style="text-align:center;padding:40px;max-width:460px">
  <div style="font-size:52px;margin-bottom:16px">✗</div>
  <h2 style="color:#dc2626;margin:0 0 10px">Anmeldung abgelaufen</h2>
  <p style="color:#64748b;margin:0">Zwischen Start und Rückkehr lagen mehr als {minuten}
  Minuten, oder das Gateway wurde neu gestartet. Es wurde nichts geändert.
  Schließe dieses Fenster und starte den Vorgang erneut.</p>
</div>
<script>
  if (window.opener) {{
    try {{ window.opener.postMessage({{"type": "anmeldung-abgelaufen"}}, window.opener.location.origin); }} catch(e) {{}}
  }} else {{
    location.replace('/auth/login?error=session_expired');
  }}
</script>
</body></html>"""


def _berechtigungen_callback_page(ok: bool, msg: str = "") -> str:
    """Popup-Abschluss: meldet dem öffnenden Fenster das Ergebnis und schliesst sich."""
    text = ("Neue Rollen stehen im nächsten Token — die Anzeige aktualisiert sich. "
            "Entra braucht dafür mitunter einige Minuten.") if ok else (msg or "Unbekannter Fehler")
    return _popup_seite(ok, "Berechtigungen erteilt" if ok else "Erteilung fehlgeschlagen", text,
                        {"type": "berechtigungen-done" if ok else "berechtigungen-fail", "msg": msg},
                        schliessen_ms=2500, breite=460)


def _teams_katalog_callback_page(ok: bool, msg: str = "", version: str | None = None) -> str:
    """Popup-Abschluss „Im Teams-Katalog aktualisieren“."""
    text = (f"Im Katalog steht jetzt Fassung {version}. Outlook und Teams zeigen sie nach "
            "einiger Zeit; der Store in Outlook folgt mit bis zu einer Stunde Verzögerung.") if ok \
        else (msg or "Unbekannter Fehler")
    return _popup_seite(ok, "Teams-Katalog aktualisiert" if ok else "Aktualisieren fehlgeschlagen", text,
                        {"type": "teams-katalog-done" if ok else "teams-katalog-fail",
                         "msg": msg, "version": version or ""},
                        schliessen_ms=4000, breite=460)


@router.get("/api/setup/teams-katalog/aktualisieren")
async def setup_teams_katalog_aktualisieren(request: Request, app: str = "signatur",
                                            _: str = Depends(_require_admin)):
    """Startet die Admin-Anmeldung (Popup) mit AppCatalog.ReadWrite.All; nach der
    Rückkehr lädt nachlauf() das App-Paket als neue Fassung in den Teams-Katalog.
    `app`: welches Paket (addin.TEAMS_PAKETE) — Self-Service oder Notfall-Mail.
    Liefert die Login-URL."""
    from webui.hilfen import _addin_base_url
    from webui.routen.addin import TEAMS_PAKETE
    if app not in TEAMS_PAKETE:
        raise HTTPException(400, "Unbekannte App.")
    if app == "notfall":
        # Dieselbe Adresse wie Edge-Richtlinie und Download (Notbetrieb-Seite).
        import aussenadresse
        base = aussenadresse.basis()
    else:
        base = _addin_base_url(request)
    redirect_uri = _setup_redirect_uri()
    _state, auth_url = pkce_mod.create_session(
        redirect_uri, flow="teams_katalog", scopes=pkce_mod.TEAMS_KATALOG_SCOPES,
        extra={"base": base, "app": app})
    return JSONResponse({"auth_url": auth_url, "einfuegen": _endet_lokal(redirect_uri)})


# Abläufe, deren Ergebnis eine Wirkung im Tenant ist (nicht eine Sitzung im
# Browser) — nur sie lassen sich auch über das Einfügen der Adresse abschließen.
NACHLAUF_ABLAEUFE = ("setup", "berechtigungen", "watchdog_grants", "patch_redirect_uri",
                     "teams_katalog")


async def nachlauf(flow: str, session_obj: dict, access_token: str) -> dict:
    """Wirkung einer abgeschlossenen Admin-Anmeldung, je Ablauf.

    EIN Ort für beide Rückwege: den Rücksprung `/auth/callback` (Popup kehrt
    über die HTTPS-Adresse zurück) und das Einfügen der Adresse
    (`/api/setup/auth-paste`, wenn die Anmeldung auf localhost endet, weil die
    HTTPS-Rücksprungadresse an der Bootstrap-App fehlt). Kennte das Einfügen
    nur die Ersteinrichtung, löste ein eingefügter Code aus „Fehlende
    Berechtigungen erteilen“ `run_post_auth_setup` aus.

    Liefert {ok, msg, app_id}; wirft bei unbekanntem Ablauf ValueError.
    """
    import setup_wizard
    if flow == "berechtigungen":
        # Rollen (kein Secret/Zert). Dazu die Soll-Einträge der Bootstrap-App
        # (Rücksprungadresse, Implicit, NAA) — nur ergänzend, mit demselben Token
        # (Application.ReadWrite.All). Ohne die Rücksprungadresse endet JEDE
        # Admin-Anmeldung auf localhost; so heilt sich das beim ersten Erteilen.
        res = await setup_wizard.berechtigungen_nachziehen(access_token)
        await setup_wizard.patch_bootstrap_redirect_uri(
            access_token, settings_store.get("PUBLIC_HOSTNAME") or "")
        return {"ok": res["ok"], "msg": "; ".join(res["fehler"]), "app_id": ""}
    if flow == "watchdog_grants":
        # Der Wächter-MI die zwei Graph-Zuweisungen erteilen (App-Rolle + Global Reader).
        extra = session_obj.get("extra") or {}
        res = await setup_wizard.grant_watchdog_graph_roles(access_token, extra.get("mi_object_id", ""))
        ok = bool(res.get("app_role") and res.get("global_reader"))
        msg = "" if ok else ("; ".join(res.get("fehler", [])) or "Teilweise fehlgeschlagen")
        app_id = res.get("app_id", "")
        # AppId fest am Wächter hinterlegen (statt nur ins UI-Feld) — dann
        # braucht die Rollenzuweisung keine freien Felder mehr.
        if extra.get("watcher_id") and app_id:
            import waechter_register
            waechter_register.merke_azure(extra["watcher_id"], app_id=app_id)
        return {"ok": ok, "msg": msg, "app_id": app_id}
    if flow == "teams_katalog":
        # Paket aus derselben Quelle wie der Download, mit der Adresse, die die
        # Seite beim Klick hatte (der Rückweg kennt keine Anfrage mehr).
        from webui.routen.addin import TEAMS_PAKETE
        extra = session_obj.get("extra") or {}
        paket, m = TEAMS_PAKETE[extra.get("app") or "signatur"](extra.get("base", ""))
        res = await graph_client.teams_katalog_aktualisieren(access_token, m["id"], paket)
        if res["ok"]:
            import teams_katalog
            log.info("Teams-Katalog aktualisiert: Fassung %s", res["version"])
            teams_katalog.merken(extra.get("app") or "signatur", {"zustand": "ok", "version": res["version"]})
        return {"ok": res["ok"], "msg": res["msg"], "app_id": "", "version": res["version"]}
    if flow == "patch_redirect_uri":
        await setup_wizard.patch_bootstrap_redirect_uri(
            access_token, settings_store.get("PUBLIC_HOSTNAME") or "")
        return {"ok": True, "msg": "", "app_id": ""}
    if flow == "setup":
        result = await setup_wizard.run_post_auth_setup(access_token)
        log.info("Post-auth setup complete: %s", result)
        # Ohne hinterlegtes Zertifikat ist die Anmeldung wirkungslos — das
        # Fenster darf dann nicht „abgeschlossen“ melden.
        if result.get("konto_fehler") == "kein_globaler_admin":
            return {"ok": False, "app_id": "", "msg": (
                "Das angemeldete Konto hat keine aktive Rolle Globaler Administrator. "
                "Es wurde nichts geändert. Melde dich mit einem Administratorkonto an "
                "(bei PIM die Rolle vorher aktivieren) und wiederhole „Erneut anmelden“.")}
        fehler = result.get("auth_cert_error", "")
        if fehler:
            return {"ok": False, "msg": einrichtung_fehlertext(fehler), "app_id": ""}
        return {"ok": True, "msg": "", "app_id": ""}
    raise ValueError(f"Unbekannter Anmeldeablauf {flow!r}")


@router.get("/auth/callback", response_class=HTMLResponse)
async def auth_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    error_description: str = "",
):
    """Azure AD redirects here with the authorization code — handles both setup and SSO flows."""
    if error:
        session_obj = pkce_mod.pop_session(state) if state else None
        if not session_obj:
            return HTMLResponse(_sitzung_abgelaufen_page())
        flow = session_obj.get("flow", "setup")
        if flow == "sso":
            return RedirectResponse(f"/auth/login?error={urllib.parse.quote(error)}", status_code=302)
        log.warning("Anmeldung bei Microsoft abgebrochen (%s): %s: %s", flow, error, error_description[:200])
        return HTMLResponse(_fehler_page(flow, _abbruch_text(error, error_description)))

    session_obj = pkce_mod.pop_session(state)
    if not session_obj:
        return HTMLResponse(_sitzung_abgelaufen_page())

    flow = session_obj.get("flow", "setup")

    try:
        from sso import SSO_SCOPES
        if flow == "sso":
            use_scopes = SSO_SCOPES
        elif flow == "arm":
            use_scopes = pkce_mod.ARM_SCOPES
        else:
            use_scopes = session_obj.get("scopes")      # None → BOOTSTRAP_SCOPES
        token_resp = await pkce_mod.exchange_code(
            code, session_obj["verifier"], session_obj["redirect_uri"], scopes=use_scopes
        )
    except pkce_mod.InteractionRequired as ir:
        # Conditional Access verlangt einen interaktiven Step-up (z. B. MFA). Der kam
        # im Back-Channel-Token-Tausch, wo kein Dialog möglich ist → Autorisierung
        # EINMAL neu starten, diesmal mit dem Claims-Challenge, damit Entra den
        # MFA-Dialog zeigt. Schleifenschutz: nur, wenn nicht schon ein Retry war.
        already = bool(session_obj.get("extra", {}).get("claims_retry"))
        if flow == "sso" and not already:
            # Erzwungene FRISCHE Anmeldung (prompt=login), damit Entra die CA-
            # Bedingung — und damit MFA — am interaktiven Sign-in auswertet und den
            # Dialog zeigt (der Back-Channel-Token-Tausch kann das nicht). Claims
            # mitgeben, falls Entra einen mitgeschickt hat (oft nicht).
            _state, auth_url = pkce_mod.create_session(
                session_obj["redirect_uri"], scopes=use_scopes, flow="sso",
                next_url=session_obj.get("next_url", "/"),
                extra={"claims_retry": True}, claims=(ir.claims or None),
                prompt="login",
            )
            log.info("SSO: Conditional-Access-Step-up (MFA) erkannt → erneute "
                     "Autorisierung (prompt=login%s)",
                     ", claims" if ir.claims else "")
            return RedirectResponse(auth_url, status_code=302)
        # Bereits ein Retry ODER kein SSO-Flow → als Fehler zeigen (kein Endlos-Loop).
        log.error("PKCE token exchange failed (interaction required, kein weiterer "
                  "Versuch): %s", ir)
        if flow == "sso":
            return RedirectResponse(f"/auth/login?error={urllib.parse.quote(str(ir))}", status_code=302)
        return HTMLResponse(_fehler_page(flow, str(ir)))
    except Exception as exc:
        log.error("PKCE token exchange failed: %s", exc)
        if flow == "sso":
            return RedirectResponse(f"/auth/login?error={urllib.parse.quote(str(exc))}", status_code=302)
        return HTMLResponse(_fehler_page(flow, str(exc)))

    if flow == "sso":
        # SSO login: check UPN against configured users; also try OID for robustness
        upn = sso_mod.get_upn_from_token_response(token_resp)
        if not upn:
            return RedirectResponse("/auth/login?error=no_upn", status_code=302)
        # Extract OID from id_token for OID-based lookup
        id_token_claims = sso_mod.decode_id_token(token_resp.get("id_token", ""))
        oid = (id_token_claims.get("oid") or id_token_claims.get("sub") or "").strip()
        # Try OID first, then fall back to UPN
        role = (sso_mod.get_role_by_oid(oid) if oid else None) or sso_mod.get_role(upn)
        if not role:
            role = self_service_rolle(upn)   # kein Admin/Editor, aber ggf. Self-Service
        if not role and (hilfe := _nur_hilfe(request, session_obj)):
            return hilfe
        if not role:
            log.warning("SSO login denied for UPN: %s (oid: %s)", upn, oid or "n/a")
            aenderungsprotokoll.buendeln("Zugang", "Anmeldung abgewiesen: Konto hat keine Rolle", client_ip(request, ""), upn)
            return RedirectResponse(
                f"/auth/login?error=not_admin&upn={urllib.parse.quote(upn)}", status_code=302
            )
        # Auto-patch: Eintrag über die stabile oid finden und den UPN nachziehen,
        # falls das Konto umbenannt wurde; sonst eine fehlende oid an einem
        # UPN-Treffer nachtragen. So bleibt die Anzeige nach einer Umbenennung aktuell.
        if oid:
            def _abgleichen(users):
                for entry in users:
                    if (entry.get("id") or "").lower() == oid.lower():
                        if entry["upn"] != upn.lower():
                            entry["upn"] = upn.lower()      # UPN nach Umbenennung nachziehen
                            return True
                        return False
                for entry in users:                         # kein oid-Treffer → oid nachtragen
                    if entry["upn"] == upn.lower() and not entry.get("id"):
                        entry["id"] = oid
                        return True
                return False
            if sso_mod.aendern(lambda u: u if _abgleichen(u) else None):
                log.info("Auto-patched ADMIN_USERS entry for %s (oid %s)", upn, oid)
        log.info("SSO login successful: %s (role: %s, oid: %s)", upn, role, oid or "n/a")
        cookie_val = sso_mod.create_session_cookie(upn, local=False, role=role)
        angemeldet_protokollieren(upn, role, "mit Microsoft")
        next_url = _sicheres_ziel(session_obj.get("next_url")
                                  or request.query_params.get("next", "/"))
        response = RedirectResponse(next_url, status_code=302)
        response.set_cookie(
            sso_mod.SESSION_COOKIE, cookie_val,
            max_age=sso_mod.SESSION_TTL, httponly=True, samesite="lax", secure=_cookie_secure(request),
        )
        return response

    elif flow == "arm":
        # ARM delegated token: store it and close the popup
        import keyvault
        arm_token = token_resp.get("access_token", "")
        expires_in = int(token_resp.get("expires_in", 3600))
        upn = _get_session_user(request) or ""
        if arm_token and upn:
            keyvault.store_user_arm_token(upn, arm_token, expires_in)
            log.info("ARM delegated token stored via callback for %s (expires_in=%s)", upn, expires_in)
            return HTMLResponse(_arm_callback_page(ok=True))
        # exchange_code liefert immer ein Token oder wirft: Hier fehlt nur die Anmeldung am Gateway.
        return HTMLResponse(_arm_callback_page(ok=False, msg=(
            f"Du bist in diesem Browser unter {request.url.hostname} nicht am Gateway angemeldet. Öffne das Gateway unter dieser "
            "Adresse, melde dich an und starte die Azure-Anmeldung dort erneut.")))

    # Alle übrigen Abläufe: Wirkung über nachlauf() — derselbe Weg wie beim
    # Einfügen der Adresse. Bisheriges Verhalten je Ablauf bleibt: Ohne Angabe
    # gilt „setup“.
    access_token = token_resp.get("access_token", "")
    try:
        res = await nachlauf(flow, session_obj, access_token)
    except Exception as exc:                                   # noqa: BLE001
        log.error("Anmeldeablauf %s fehlgeschlagen: %s", flow, exc)
        res = {"ok": False, "msg": str(exc), "app_id": ""}
    log.info("Anmeldeablauf %s abgeschlossen: ok=%s %s", flow, res["ok"], res["msg"])
    if flow == "patch_redirect_uri":
        # Triggered from Settings → Add-in → "Redirect URI aktualisieren"
        return RedirectResponse("/setup?addin_uri_patched=1#step-addin", status_code=303)
    if flow == "berechtigungen":
        return HTMLResponse(_berechtigungen_callback_page(res["ok"], res["msg"]))
    if flow == "watchdog_grants":
        return HTMLResponse(_watchdog_callback_page(res["ok"], res["msg"], res["app_id"]))
    if flow == "teams_katalog":
        return HTMLResponse(_teams_katalog_callback_page(res["ok"], res["msg"], res.get("version")))
    return HTMLResponse(_setup_callback_page(ok=res["ok"], msg=res["msg"]))

@router.post("/auth/id-callback")
async def auth_callback_implicit(request: Request):
    """Front-Channel-Rückkehr des SSO-Implicit-Flows (response_mode=form_post):
    Entra POSTet das id_token hierher. Es wird VOLLSTÄNDIG verifiziert (Signatur,
    Audience, Tenant, Ablauf, nonce), dann Rolle prüfen und Sitzung setzen.

    Body ist application/x-www-form-urlencoded — direkt geparst, damit keine
    multipart-Abhängigkeit nötig ist.
    """
    raw = await request.body()
    form = urllib.parse.parse_qs(raw.decode("utf-8", "replace"))
    id_token = (form.get("id_token", [""])[0]).strip()
    state = (form.get("state", [""])[0]).strip()
    error = (form.get("error", [""])[0]).strip()
    error_description = (form.get("error_description", [""])[0]).strip()

    session_obj = pkce_mod.pop_session(state) if state else None
    if error:
        msg = f"{error}: {error_description}" if error_description else error
        return RedirectResponse(f"/auth/login?error={urllib.parse.quote(msg)}", status_code=302)
    if not session_obj:
        return RedirectResponse("/auth/login?error=session_expired", status_code=302)

    claims = sso_mod.verify_id_token(id_token, session_obj.get("nonce", ""))
    if not claims:
        return RedirectResponse("/auth/login?error=token_ungueltig", status_code=302)

    upn = (claims.get("preferred_username") or claims.get("upn")
           or claims.get("email") or "").strip()
    oid = (claims.get("oid") or claims.get("sub") or "").strip()
    # Notbetrieb: Anmeldung nur als Nachweis fürs Einrichten des zweiten
    # Faktors — kurze, eigene Bescheinigung (nur /notfall) statt einer Sitzung
    # des Gateways. So braucht es weder eine Rolle noch Self-Service.
    if _sicheres_ziel(session_obj.get("next_url", "/")).startswith("/notfall/einrichten"):
        from webui.routen import notfall as _notfall
        return _notfall.einrichten_bescheinigen(upn)
    role = (sso_mod.get_role_by_oid(oid) if oid else None) or sso_mod.get_role(upn)
    if not role:
        role = self_service_rolle(upn)   # kein Admin/Editor, aber ggf. Self-Service
    if not role and (hilfe := _nur_hilfe(request, session_obj)):
        return hilfe
    if not role:
        log.warning("SSO login denied (id_token) for UPN: %s (oid: %s)", upn, oid or "n/a")
        aenderungsprotokoll.buendeln("Zugang", "Anmeldung abgewiesen: Konto hat keine Rolle", client_ip(request, ""), upn)
        return RedirectResponse(
            f"/auth/login?error=not_admin&upn={urllib.parse.quote(upn)}", status_code=302)

    # UPN aus der stabilen oid nachziehen (identisch zum Code-Flow).
    if oid:
        def _abgleichen(users):
            for entry in users:
                if (entry.get("id") or "").lower() == oid.lower():
                    if entry["upn"] != upn.lower():
                        entry["upn"] = upn.lower()
                        return True
                    return False
            for entry in users:
                if entry["upn"] == upn.lower() and not entry.get("id"):
                    entry["id"] = oid
                    return True
            return False
        sso_mod.aendern(lambda u: u if _abgleichen(u) else None)

    log.info("SSO login successful (id_token): %s (role: %s, oid: %s)", upn, role, oid or "n/a")
    cookie_val = sso_mod.create_session_cookie(upn, local=False, role=role)
    angemeldet_protokollieren(upn, role, "mit Microsoft")
    next_url = _sicheres_ziel(session_obj.get("next_url", "/"))
    response = RedirectResponse(next_url, status_code=302)
    response.set_cookie(
        sso_mod.SESSION_COOKIE, cookie_val,
        max_age=sso_mod.SESSION_TTL, httponly=True, samesite="lax", secure=_cookie_secure(request),
    )
    return response


def _nur_hilfe(request: Request, session_obj: dict):
    """Angemeldet, aber ohne Rolle: Wollte die Person nur zur Hilfe (/self/hilfe), kommt sie dorthin, sonst None."""
    from webui.routen import selfservice
    return selfservice.hilfe_bescheinigen(_sicheres_ziel(session_obj.get("next_url", "/")), _cookie_secure(request))


_ZIEL_RE = re.compile(r"^/(?![/\\])[^\s\\\x00-\x1f\x7f]*$")


def _sicheres_ziel(ziel) -> str:
    """Wohin nach der Anmeldung weitergeleitet werden darf: nur ein Pfad auf
    DIESEM Server, sonst "/".

    `next` kommt aus der Adresszeile und ist damit frei wählbar. Ohne Prüfung
    führt ein präparierter Anmeldelink nach dem Login woandershin — auf eine
    fremde Seite (`//fremd.example`, `/\\fremd.example`: Browser lesen beides
    als Host) oder, wo das Ziel im Browser per `location.href` gesetzt wird, in
    ein `javascript:`-Ziel mit der frischen Sitzung.

    EINE Prüfung für alle Wege: Anmeldeseite, Start des Microsoft-Logins, die
    URL für `fetch`-Aufrufer und beide Rückrufe.
    """
    if not isinstance(ziel, str) or not _ZIEL_RE.match(ziel):
        return "/"
    return ziel


@router.get("/auth/login", response_class=HTMLResponse)
async def auth_login(request: Request, error: str = "", next: str = "/"):
    """Login page — shown to unauthenticated users."""
    ext_host = _sso_external_host()
    return templates.TemplateResponse(
        request=request, name="login.html",
        context={
            "error": error,
            "next": _sicheres_ziel(next),
            "upn": request.query_params.get("upn", ""),
            "hinweis": request.query_params.get("hinweis", ""),
            "sso_configured": sso_mod.sso_configured(),
            "sso_available": bool((settings_store.get("BOOTSTRAP_CLIENT_ID") or "").strip()),
            "sso_host_matches": _sso_host_matches(request),
            "sso_external_host": ext_host,
            "gateway_name": _gateway_name(),
            "anmeldeseite": True,          # base.html: ohne Menü, Zustand und Konto
        },
    )

@router.get("/auth/login/microsoft")
async def auth_login_microsoft(request: Request, next: str = "/", login_hint: str = ""):
    """Start SSO über den Implicit-id_token-Flow (kein Graph-Token → MFA-Step-up
    erscheint am interaktiven Sign-in; siehe pkce.create_implicit_session).

    EIGENER Redirect-Pfad `/auth/id-callback` (Web-Plattform, ID-Token-Erteilung) —
    getrennt vom Code-Flow-Callback `/auth/callback` (publicClient), damit sich beide
    nicht in die Quere kommen.

    `login_hint`: vorgeschlagenes Konto — aus dem Teams-Reiter das Teams-Konto,
    damit im Standardbrowser nicht ein anderes angemeldetes Konto greift.
    Nur eine Adresse geht weiter (pkce.login_hint_gueltig)."""
    redirect_uri = _build_redirect_uri(sso=True, path="/auth/id-callback")
    _state, auth_url = pkce_mod.create_implicit_session(redirect_uri,
                                                        next_url=_sicheres_ziel(next),
                                                        login_hint=login_hint[:254])
    return RedirectResponse(auth_url)

@router.get("/api/auth/sso-url")
async def api_sso_url(request: Request, next: str = "/"):
    """Microsoft-SSO-Auth-URL als JSON (für fetch-Aufrufer). Implicit-id_token-Flow.

    `next` reicht das Ziel der Anmeldeseite durch. Fehlte es, landete jeder
    Microsoft-Login auf "/" — auch der aus dem Add-in, der /self öffnen soll."""
    redirect_uri = _build_redirect_uri(sso=True, path="/auth/id-callback")
    _state, auth_url = pkce_mod.create_implicit_session(redirect_uri,
                                                        next_url=_sicheres_ziel(next))
    return JSONResponse({"auth_url": auth_url})

@router.post("/auth/local")
async def auth_local(request: Request):
    """Local admin login — creates session cookie."""
    ip = client_ip(request, "unbekannt")
    data = await request.json()
    password_in = (data.get("password") or "")
    # Brute-Force-Bremse und Vergleich: admin_anmeldung (deps.py), dieselbe
    # Prüfung wie HTTP-Basic und die Einrichtungsseite auf Port 80.
    ok, warte = admin_anmeldung(password_in, ip, "Formular-Login")
    if warte > 0:
        raise HTTPException(429, "Zu viele Fehlversuche — bitte kurz warten.",
                            headers={"Retry-After": str(int(warte) + 1)})
    if ok:
        cookie_val = sso_mod.create_session_cookie(LOKALER_ADMIN, local=True)
        angemeldet_protokollieren(LOKALER_ADMIN, sso_mod.ROLE_ADMIN, "mit dem lokalen Kennwort")
        resp = JSONResponse({"ok": True})
        resp.set_cookie(
            sso_mod.SESSION_COOKIE, cookie_val,
            max_age=sso_mod.SESSION_TTL, httponly=True, samesite="lax", secure=_cookie_secure(request),
        )
        log.info("Local admin login")
        # Send notification about local admin login (fire-and-forget)
        import notification as _notif
        ua = request.headers.get("user-agent", "unbekannt")
        asyncio.get_event_loop().run_in_executor(None, _notif.send_local_admin_login, ip, ua)
        return resp
    raise HTTPException(401, "Kennwort falsch")

def _sitzung_beenden(request: Request) -> dict | None:
    """Beendet die mitgeschickten Sitzungen. Liefert, wem sie gehörten, oder None, wenn keine gültig war."""
    import sitzung_ende
    wem = None
    for merkmal in (request.cookies.get(sso_mod.SESSION_COOKIE), request.headers.get("X-Addin-Session")):
        if merkmal and (p := sso_mod.verify_session_cookie(merkmal)):   # nur echte, sonst füllte jeder Aufruf die Liste
            sitzung_ende.beenden(merkmal, sso_mod.SESSION_TTL)
            wem = wem or p
    return wem


async def _abmelden(request: Request) -> None:
    """Sitzung beenden und, wenn es eine gab, „Abgemeldet“ mit Konto ins Änderungsprotokoll. Ein Weg für POST (Outlook,
    Teams, Seite) und den Link im Menü (GET); ohne Sitzung entsteht keine Zeile."""
    if wem := _sitzung_beenden(request):
        aenderungsprotokoll.wer(str(wem.get("u") or ""), str(wem.get("r") or ""))
        await asyncio.to_thread(aenderungsprotokoll.merke, "Zugang", "Abgemeldet")


@router.post("/auth/logout")
async def auth_logout(request: Request):
    """Sitzung beenden: Keks und, aus Outlook oder Teams, das mitgeschickte Merkmal."""
    await _abmelden(request)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(sso_mod.SESSION_COOKIE)
    return resp

@router.get("/auth/logout")
async def auth_logout_get(request: Request, hinweis: str = ""):
    """Clear session cookie and redirect to login. `hinweis` (nur bekannte
    Kennungen, siehe login.html) erscheint dort als Meldung — etwa nach dem
    Kennwortwechsel, damit die Abmeldung nicht kommentarlos geschieht."""
    await _abmelden(request)
    ziel = "/auth/login?hinweis=" + ("kennwort" if hinweis == "kennwort" else "abgemeldet")
    resp = RedirectResponse(ziel, status_code=302)
    resp.delete_cookie(sso_mod.SESSION_COOKIE)
    return resp

@router.get("/api/whoami")
async def api_whoami(request: Request):
    """Returns current user info. Returns nulls when unauthenticated — no Basic-Auth challenge."""
    user = _get_session_user(request)
    if not user:
        return JSONResponse({"upn": None, "role": None})
    return JSONResponse({"upn": user.lower(), "role": _get_session_role(request)})

@router.get("/api/admin-users")
async def api_get_admin_users(_=Depends(_require_admin)):
    # Gespeicherte UPNs aus der stabilen oid auffrischen (überlebt Umbenennungen),
    # damit die Liste den STETS AKTUELLEN UPN zeigt. Best-effort und in einem Thread,
    # weil resolve_oid_to_upn synchron Graph ruft — ein Graph-Hänger darf die Liste
    # nicht blockieren.
    import asyncio
    try:
        users = await asyncio.to_thread(sso_mod.refresh_stored_upns)
    except Exception:                                         # noqa: BLE001
        users = sso_mod.normalize_users()
    return JSONResponse({"users": users})

@router.post("/api/admin-users")
async def api_add_admin_user(request: Request, user: str = Depends(_require_admin)):
    data = await request.json()
    upn  = (data.get("upn")  or "").strip().lower()
    role = (data.get("role") or sso_mod.ROLE_ADMIN)
    if not upn or "@" not in upn:
        raise HTTPException(400, "Ungültige UPN")
    if role not in sso_mod.VALID_ROLES:
        raise HTTPException(400, "Ungültige Rolle")
    if any(e["upn"] == upn for e in sso_mod.normalize_users()):
        raise HTTPException(409, f"{upn} ist bereits konfiguriert")
    # Resolve Entra Object ID for robust identity tracking
    oid = await asyncio.get_event_loop().run_in_executor(None, sso_mod.resolve_upn_to_oid, upn)
    new_entry: dict = {"upn": upn, "role": role}
    if oid:
        new_entry["id"] = oid
    else:
        log.warning("Could not resolve OID for %s — saving without id", upn)

    def _anhaengen(users):
        if any(e["upn"] == upn for e in users):          # inzwischen von anderer Stelle angelegt
            raise HTTPException(409, f"{upn} ist bereits konfiguriert")
        users.append(new_entry)
    sso_mod.aendern(_anhaengen)
    users = sso_mod.normalize_users()
    log.info("User added: %s (role: %s, oid: %s) by %s", upn, role, oid or "n/a", user)
    return JSONResponse({"ok": True, "users": users})

@router.patch("/api/admin-users/{upn}")
async def api_update_admin_user(upn: str, request: Request, user: str = Depends(_require_admin)):
    data = await request.json()
    upn  = urllib.parse.unquote(upn).strip().lower()
    role = (data.get("role") or "")
    if role not in sso_mod.VALID_ROLES:
        raise HTTPException(400, "Ungültige Rolle")
    if upn == user.strip().lower():
        raise HTTPException(400, "Eigene Rolle kann nicht geändert werden")
    def _rolle(users):
        for entry in users:
            if entry["upn"] == upn:
                entry["role"] = role
                return
        raise HTTPException(404, "Benutzer nicht gefunden")
    sso_mod.aendern(_rolle)
    log.info("Role of %s changed to %s by %s", upn, role, user)
    return JSONResponse({"ok": True, "users": sso_mod.normalize_users()})

@router.delete("/api/admin-users/{upn}")
async def api_remove_admin_user(upn: str, request: Request, user: str = Depends(_require_admin)):
    upn = urllib.parse.unquote(upn).strip().lower()
    if upn == user.strip().lower():
        raise HTTPException(400, "Eigenes Konto kann nicht entfernt werden")
    def _entfernen(users):
        rest = [e for e in users if e["upn"] != upn]
        if not any(e["role"] == sso_mod.ROLE_ADMIN for e in rest):
            raise HTTPException(400, "Mindestens ein Admin muss verbleiben")
        return rest
    sso_mod.aendern(_entfernen)
    log.info("User removed: %s by %s", upn, user)
    return JSONResponse({"ok": True, "users": sso_mod.normalize_users()})

@router.put("/api/admin-users")
async def api_replace_admin_users(request: Request, actor: str = Depends(_require_admin)):
    """Replace the entire admin users list (used by the settings page save button)."""
    data = await request.json()
    users = data.get("users", [])
    if not isinstance(users, list):
        raise HTTPException(400, "Ungültiges Format")
    for entry in users:
        if not entry.get("upn") or "@" not in entry["upn"]:
            raise HTTPException(400, f"Ungültige UPN: {entry.get('upn')}")
        if entry.get("role") not in sso_mod.VALID_ROLES:
            raise HTTPException(400, f"Ungültige Rolle: {entry.get('role')}")
    if not any(e.get("role") == sso_mod.ROLE_ADMIN for e in users):
        raise HTTPException(400, "Mindestens ein Admin muss vorhanden sein")
    # Resolve OIDs for entries that don't have one yet
    for entry in users:
        if not entry.get("id"):
            oid = await asyncio.get_event_loop().run_in_executor(
                None, sso_mod.resolve_upn_to_oid, entry["upn"]
            )
            if oid:
                entry["id"] = oid
    settings_store.aendern("ADMIN_USERS", lambda _alt: users, nur_bei_aenderung=False)   # bewusst: ganze Liste ersetzen
    log.info("Admin users saved by %s: %s", actor, [u["upn"] for u in users])
    return JSONResponse({"ok": True, "users": users})

@router.get("/api/entra/users")
async def api_entra_users_search(q: str = "", _=Depends(_require_admin)):
    """Search Entra tenant users via Graph API for the admin user combobox."""
    token = await graph_client._acquire_token_async()
    if not token:
        raise HTTPException(503, "Graph-Zugangsdaten nicht konfiguriert")
    headers = {"Authorization": f"Bearer {token}"}
    params: dict = {"$select": "id,userPrincipalName,displayName", "$top": "25"}
    if q:
        # $search supports UPN + displayName without needing $filter on displayName
        # Requires ConsistencyLevel: eventual
        q_esc = q.replace('"', '\\"')
        params["$search"] = f'"userPrincipalName:{q_esc}" OR "displayName:{q_esc}"'
        params["$count"] = "true"
        headers["ConsistencyLevel"] = "eventual"
    else:
        params["$orderby"] = "userPrincipalName"
    try:
        async with __import__("httpx").AsyncClient(timeout=10) as client:
            resp = await client.get(
                "https://graph.microsoft.com/v1.0/users",
                headers=headers,
                params=params,
            )
        resp.raise_for_status()
        users = resp.json().get("value", [])
        return JSONResponse({
            "users": [
                {"id": u["id"], "upn": u["userPrincipalName"], "name": u.get("displayName", "")}
                for u in users
            ]
        })
    except Exception as exc:
        raise HTTPException(500, str(exc))
