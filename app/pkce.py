"""
PKCE (Proof Key for Code Exchange) helpers for the Azure AD OAuth2 flow.

We use Microsoft Graph CLI App (14d82eec-204b-4c2f-b7e8-296a70dab67e) as the
bootstrap identity.  It is a Microsoft-owned public client that supports PKCE
without a client secret and is broadly allowed in tenant Conditional Access
policies.
"""

import base64
import hashlib
import logging
import re
import secrets
import time
import urllib.parse

log = logging.getLogger(__name__)

# Fallback bootstrap client (Microsoft Graph CLI App) — may have redirect URI restrictions in some tenants.
# Prefer using a custom app registration via settings_store BOOTSTRAP_CLIENT_ID.
_FALLBACK_CLIENT_ID = "14d82eec-204b-4c2f-b7e8-296a70dab67e"


def _get_client_id() -> str:
    import settings_store
    custom = (settings_store.get("BOOTSTRAP_CLIENT_ID") or "").strip()
    return custom if custom else _FALLBACK_CLIENT_ID

# Delegated scopes needed to create app registrations & grant admin consent
BOOTSTRAP_SCOPES = [
    "https://graph.microsoft.com/Application.ReadWrite.All",
    "https://graph.microsoft.com/AppRoleAssignment.ReadWrite.All",
    "https://graph.microsoft.com/Directory.ReadWrite.All",
    "https://graph.microsoft.com/RoleManagement.ReadWrite.Directory",
    "offline_access",
]

# Was die Anmeldung im Assistenten anfragt, im Klartext — angezeigt VOR dem
# Klick (setup.html, _bootstrap_rechte.html) und in docs/installation.md.
# Microsofts Zustimmungsseite listet dieselben Rechte; wer sie vorher nicht
# kennt, bricht dort ab (Klicktest Relay 03.12.2026). Jeder Eintrag in
# BOOTSTRAP_SCOPES braucht hier eine Zeile (tests/test_bootstrap_rechte.py).
BOOTSTRAP_ZWECK = {
    "https://graph.microsoft.com/Application.ReadWrite.All":
        "die App-Registrierung des Gateways anlegen und pflegen (Rechte, Zertifikat, Rückadressen)",
    "https://graph.microsoft.com/AppRoleAssignment.ReadWrite.All":
        "der Gateway-App ihre Anwendungsrechte erteilen (Administratorzustimmung)",
    "https://graph.microsoft.com/Directory.ReadWrite.All":
        "Verzeichnis lesen und schreiben (Organisation, Dienstprinzipale)",
    "https://graph.microsoft.com/RoleManagement.ReadWrite.Directory":
        "der Gateway-App Verzeichnisrollen zuweisen (Exchange-Administrator für die "
        "Exchange-Verwaltung, auf Azure Globaler Leser für die verwaltete Identität)",
    "offline_access":
        "die Anmeldung während der Einrichtung aufrechterhalten",
}


def bootstrap_rechte() -> list[tuple[str, str]]:
    """[(Kurzname, Zweck)] in der Reihenfolge der Anfrage."""
    return [(s.rsplit("/", 1)[-1], BOOTSTRAP_ZWECK[s]) for s in BOOTSTRAP_SCOPES]


# Nur Anwendungsberechtigungen der BESTEHENDEN Gateway-App nachtragen
# (setup_wizard.berechtigungen_nachziehen): requiredResourceAccess patchen
# (Application.ReadWrite.All) und App-Rollen zuweisen (AppRoleAssignment.ReadWrite.All).
# Bis v1.10.3 lief das mit BOOTSTRAP_SCOPES — das Zustimmungsfenster verlangte dann
# auch Directory.ReadWrite.All und RoleManagement.ReadWrite.Directory, die nur der
# volle Einrichtungslauf braucht (Exchange-Rolle, App anlegen). Kein offline_access:
# der Token wird einmal benutzt und nicht gespeichert.
BERECHTIGUNGEN_SCOPES = [
    "https://graph.microsoft.com/Application.ReadWrite.All",
    "https://graph.microsoft.com/AppRoleAssignment.ReadWrite.All",
]

# „Im Teams-Katalog aktualisieren“: Graph „Update teamsApp“ ist nur delegiert
# möglich. Die Doku nennt AppCatalog.Submit als kleinste Berechtigung — die
# erlaubt aber nur EINREICHEN (Permissions reference: „submit application
# packages … and cancel pending submissions“). Veröffentlichen verlangt
# AppCatalog.ReadWrite.All; gemessen 16.11.2026 (DEV-Tenant, Global Admin):
# mit Submit 403 „Caller doesn't have permissions to publish to the Teams App
# catalog“. ReadWrite.All braucht Admin-Zustimmung — der Dialog bietet sie dem
# Admin bei der Anmeldung an; an der Registrierung ist nichts nachzutragen.
# Delegiert, also nie mehr als das angemeldete Konto selbst darf.
TEAMS_KATALOG_SCOPES = ["https://graph.microsoft.com/AppCatalog.ReadWrite.All"]

# Minimal scopes for SSO login (identity only) — KEIN Graph-Resource-Scope
# (User.Read/offline_access): der Login nutzt das Access-Token nicht, und ein
# Resource-Scope verschiebt einen MFA-Step-up in den Back-Channel, wo kein Dialog
# erscheinen kann. So wird MFA am interaktiven Sign-in ausgewertet. Siehe sso.py.
SSO_SCOPES = ["openid", "profile", "email"]

# Delegated ARM scope — lets the logged-in user access their Azure subscriptions
ARM_SCOPES = ["https://management.azure.com/user_impersonation", "offline_access"]

# In-memory session store: state → {verifier, created_at, redirect_uri, flow}
_sessions: dict[str, dict] = {}
# 30 Minuten: Eine Admin-Zustimmung mit Prüfen der Rechte und MFA dauert mitunter
# länger als die früheren 10 — die Rückkehr fand dann keine Sitzung mehr.
_SESSION_TTL = 1800


# ── PKCE helpers ──────────────────────────────────────────────────────────────

def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def generate_pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge)."""
    verifier = _b64url(secrets.token_bytes(48))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge


def _claims_mit_cp1(challenge: str | None) -> str:
    """Baut den `claims`-Parameter: deklariert IMMER die Client-Capability `cp1`
    (nur dann schickt Entra überhaupt einen Claims-Challenge, statt bei einem
    Conditional-Access-Step-up wortlos zu scheitern), und webt einen vorhandenen
    Step-up-Challenge mit ein.

    `challenge` kann rohes JSON ODER base64-kodiert sein (Entra liefert beide
    Formen). Nicht parsebar → unverändert weiterreichen (cp1 ist dann bereits am
    Token-Request deklariert).
    """
    import json
    import base64
    cp1 = {"values": ["cp1"]}
    if not challenge:
        return json.dumps({"access_token": {"xms_cc": cp1}}, separators=(",", ":"))
    obj = None
    try:
        obj = json.loads(challenge)
    except Exception:                                        # noqa: BLE001
        try:
            obj = json.loads(base64.b64decode(challenge + "===").decode("utf-8"))
        except Exception:                                    # noqa: BLE001
            return challenge
    at = obj.setdefault("access_token", {})
    at.setdefault("xms_cc", cp1)
    return json.dumps(obj, separators=(",", ":"))


class InteractionRequired(RuntimeError):
    """Der Token-Endpunkt verlangt einen interaktiven Schritt — ein Conditional-
    Access-Step-up (typisch MFA, AADSTS50076). Der Fehler kommt im Back-Channel-
    Token-Tausch, wo kein Dialog möglich ist; er trägt den **Claims-Challenge**,
    mit dem die Autorisierung NEU gestartet werden muss, damit Entra den Dialog
    zeigt. Getrennt von RuntimeError, damit der Callback ihn gezielt behandelt."""

    def __init__(self, message: str, claims: str):
        super().__init__(message)
        self.claims = claims


def create_session(redirect_uri: str, scopes: list | None = None, flow: str = "setup",
                   next_url: str = "/", extra: dict | None = None,
                   claims: str | None = None, prompt: str = "select_account") -> tuple[str, str]:
    """
    Create a new PKCE session.
    Returns (state, authorization_url).
    flow: "setup" for wizard, "sso" for login
    extra: flow-spezifische Zusatzdaten (z.B. {"mi_object_id": …}), im Callback lesbar.
    """
    _prune_sessions()
    state = secrets.token_urlsafe(24)
    verifier, challenge = generate_pkce_pair()
    _sessions[state] = {
        "verifier": verifier,
        "redirect_uri": redirect_uri,
        "created_at": time.monotonic(),
        "flow": flow,
        # Dieselben Scopes beim Code-Tausch wie beim /authorize — sonst verlangte der
        # Tausch die Vorgabe (BOOTSTRAP_SCOPES) und damit mehr, als zugestimmt wurde.
        "scopes": scopes,
        "next_url": next_url if next_url.startswith("/") else "/",
        "extra": extra or {},
    }

    use_scopes = scopes if scopes is not None else BOOTSTRAP_SCOPES
    params = {
        "client_id": _get_client_id(),
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": " ".join(use_scopes),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": prompt,
        # cp1 IMMER deklarieren (+ Step-up-Challenge, falls vorhanden). Ohne cp1
        # schickt Entra bei einem CA-Step-up keinen Challenge, sondern scheitert
        # wortlos — genau der beobachtete Fall (hat_claims=False).
        "claims": _claims_mit_cp1(claims),
    }
    auth_url = "https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize?" + urllib.parse.urlencode(params)
    log.debug("PKCE session created state=%s flow=%s", state, flow)
    return state, auth_url


def login_hint_gueltig(wert: str) -> bool:
    """Ein Anmeldehinweis ist eine Adresse — nichts anderes geht an Entra."""
    w = (wert or "").strip()
    return 3 <= len(w) <= 254 and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", w) is not None


def create_implicit_session(redirect_uri: str, next_url: str = "/", login_hint: str = "") -> tuple[str, str]:
    """SSO-Login über den Implicit-`id_token`-Flow.

    Holt die Identität DIREKT vom `/authorize` (front-channel, `response_mode=
    form_post`) — **ohne Graph-Token**. Dadurch wird eine Conditional-Access-
    Bedingung am **interaktiven** Sign-in ausgewertet (MFA-Dialog bei nicht
    verwalteten Geräten, verwaltete Geräte erfüllen sie ohne Interaktion), statt
    im Back-Channel-Token-Tausch für Graph mit AADSTS50076 zu scheitern.

    KEIN PKCE-`code_challenge` (das gehört zum Code-Flow) und KEIN Ressourcen-Scope
    (nur `openid profile email`). Der `nonce` wird in der Sitzung hinterlegt und im
    Callback gegen das id_token geprüft (Replay-/Injektionsschutz). Gibt
    (state, authorization_url) zurück.

    ⚠️ Setzt in der App-Registrierung die implizite Erteilung von **ID-Token**
    voraus; ist sie aus, lehnt Entra mit `unsupported_response_type` ab.
    """
    _prune_sessions()
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    _sessions[state] = {
        "redirect_uri": redirect_uri,
        "created_at": time.monotonic(),
        "flow": "sso_implicit",
        "nonce": nonce,
        "next_url": next_url if next_url.startswith("/") else "/",
        "extra": {},
    }
    params = {
        "client_id": _get_client_id(),
        "response_type": "id_token",
        "response_mode": "form_post",
        "redirect_uri": redirect_uri,
        "scope": "openid profile email",
        "state": state,
        "nonce": nonce,
        "prompt": "select_account",
    }
    # Konto vorschlagen (aus dem Teams-Reiter: das Teams-Konto) — sonst nimmt
    # der Browser womöglich ein anderes angemeldetes Konto. Nur eine Adresse.
    if login_hint_gueltig(login_hint):
        params["login_hint"] = login_hint.strip()
        # Mit select_account zeigt Microsoft trotz Hinweis nur die Kontoliste,
        # ohne Vorauswahl (Klicktest Teams Desktop, 17.11.2026). Ohne prompt
        # nimmt es das genannte Konto — andere Konten bleiben über „Anderes
        # Konto“ erreichbar.
        params.pop("prompt", None)
    auth_url = ("https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize?"
                + urllib.parse.urlencode(params))
    log.debug("PKCE implicit session created state=%s", state)
    return state, auth_url


def pop_session(state: str) -> dict | None:
    """
    Retrieve and remove a session by state.
    Returns None if state is unknown or expired.
    """
    _prune_sessions()
    session = _sessions.pop(state, None)
    if session is None:
        log.warning("PKCE session not found for state=%s", state)
        return None
    return session


def _prune_sessions() -> None:
    now = time.monotonic()
    expired = [s for s, v in _sessions.items() if now - v["created_at"] > _SESSION_TTL]
    for s in expired:
        del _sessions[s]
        log.debug("PKCE session expired state=%s", s)


async def exchange_code(code: str, verifier: str, redirect_uri: str, scopes: list | None = None) -> dict:
    """
    Exchange an authorization code for tokens using PKCE.
    Returns the full token response dict.
    Raises RuntimeError on failure.
    """
    import httpx

    token_url = "https://login.microsoftonline.com/organizations/oauth2/v2.0/token"
    data = {
        "client_id": _get_client_id(),
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": verifier,
        "scope": " ".join(scopes if scopes is not None else BOOTSTRAP_SCOPES),
        # Client-Capability cp1: nur so liefert Entra bei einem Conditional-Access-
        # Step-up (MFA) einen Claims-Challenge zurück, den der Callback interaktiv
        # nachziehen kann — statt wortlos mit AADSTS50076 zu scheitern.
        "claims": _claims_mit_cp1(None),
    }

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(token_url, data=data)

    body = resp.json()
    if "access_token" not in body:
        err = body.get("error_description") or body.get("error") or str(body)
        error = body.get("error", "")
        codes = body.get("error_codes") or []
        claims = body.get("claims") or ""
        # Struktur des Token-Fehlers sichtbar machen (ein Fehlerkörper enthält KEINE
        # Tokens) — so ist am Protokoll ablesbar, ob Entra einen Claims-Challenge
        # mitschickt oder nicht.
        log.warning("PKCE token error: error=%s codes=%s suberror=%s claims=%s",
                    error, codes, body.get("suberror"),
                    (claims[:120] + "…") if len(claims) > 120 else (claims or "-"))
        # Conditional-Access-Step-up (typisch MFA, AADSTS50076) ist interaktiv
        # nachziehbar. Erkennung NICHT nur am `claims`-Feld (das fehlt bei der
        # Auth-Code-Einlösung oft), sondern auch am Fehlercode 50076 /
        # error=interaction_required.
        if (error == "interaction_required" or claims or 50076 in codes
                or "AADSTS50076" in err):
            raise InteractionRequired(f"Token exchange failed: {err}", claims=claims)
        raise RuntimeError(f"Token exchange failed: {err}")

    log.info("PKCE token exchange succeeded")
    return body
