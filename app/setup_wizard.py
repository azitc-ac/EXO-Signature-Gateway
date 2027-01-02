"""
Setup wizard logic — Graph API calls executed after PKCE bootstrap auth.

All functions accept an access_token obtained via the PKCE flow with the
Microsoft Graph CLI App.  The token has delegated permissions that allow
creating app registrations and granting admin consent.
"""

import texte
import asyncio
import base64
import logging
import re
import subprocess
import tempfile
from pathlib import Path

import httpx

import config
import settings_store
import meldeadressen
import ps_text
import verarbeitung
import graph_client as _gc


def tenant_schreiben(fn):
    """Kennzeichnet eine Funktion, die im Tenant (Exchange, Entra) anlegt oder ändert. In der Betriebsrolle
    „Nur Notbetrieb“ tut sie nichts und meldet das — auch wenn eine Seite oder ein Aufruf sie trotzdem erreicht.
    tests/test_nur_notbetrieb.py verlangt die Kennzeichnung für jede Funktion hier, die PowerShell startet."""
    import functools

    @functools.wraps(fn)
    def huelle(*args, **kwargs):
        if settings_store.nur_notbetrieb():
            text = "Betriebsrolle „Nur Notbetrieb“: Dieses Gateway ändert nichts im Tenant."
            return {"ok": False, "output": text, "message": text, "error": text}
        return fn(*args, **kwargs)
    huelle.tenant_schreiben = True
    return huelle

log = logging.getLogger(__name__)

GRAPH = "https://graph.microsoft.com/v1.0"

# ── Well-known resource app IDs ───────────────────────────────────────────────
_GRAPH_APP_ID = "00000003-0000-0000-c000-000000000000"  # Microsoft Graph
_EXO_APP_ID = "00000002-0000-0ff1-ce00-000000000000"    # Exchange Online

# ── Permission IDs ────────────────────────────────────────────────────────────
# EINE Quelle: Name + ID je App-Rolle. Daraus werden abgeleitet (a) der
# resourceAccess-Rumpf für Graph ({id, type}) und (b) der Soll-Stand, gegen den
# berechtigungen.status() das echte App-Token prüft (Anzeige im Assistenten). Wer eine
# Rolle ergänzt, trägt sie HIER ein — API-Antrag und Anzeige bleiben dann
# zwangsläufig deckungsgleich (eine getrennt gepflegte Anzeigeliste würde von den
# tatsächlich beantragten Rollen abdriften).
_GRAPH_PERMISSION_SPECS = [
    {"name": "User.Read.All",            "id": "df021288-bdef-4463-88db-98f22de89214",
     "zweck": "Benutzerdaten für die Signatur"},
    {"name": "Mail.ReadWrite",           "id": "e2a3a72e-5f79-4c64-b1b1-878b674786c9",
     "zweck": "Gesendete Kopie nachbessern, Postfach-Zustellung"},
    {"name": "Mail.Send",                "id": "b633e1c5-b582-4048-a93e-9f11b44c7e96",
     "zweck": "Zustellung über Graph"},
    {"name": "MailboxSettings.ReadWrite","id": "6931bccd-447a-43d1-b442-00a195474933",
     "zweck": "Zentrale Abwesenheitsnotiz, Abwesenheitsantwort bei Ablage im Posteingang",
     "nur_wenn_fn": "setup_wizard.postfacheinstellungen_noetig"},
    {"name": "Calendars.Read",           "id": "798ee544-9d2d-430c-a058-570e29e34338",
     "zweck": "Abwesenheit aus dem Kalender, Kalender im Notbetrieb",
     "nur_wenn_fn": "setup_wizard.kalender_noetig"},
    {"name": "Contacts.Read",            "id": "089fe4d0-434a-44c5-8827-41ba8a0b17f5",
     "zweck": "Persönliche Kontakte im Notbetrieb", "nur_wenn": "NOTBETRIEB_AKTIV",
     "vorgabe": False},
    {"name": "AppCatalog.Read.All",      "id": "e12dae10-5a57-4817-b79d-dfbec5348930",
     "zweck": "Fassung der Teams-App im Katalog", "nur_wenn": "TEAMS_APP_AKTIV",
     "vorgabe": False},
    {"name": "Group-Conversation.Read.All", "id": "4f0a8235-6f6f-4ec7-9500-34b452a4a0c3",
     "zweck": "DMARC-Berichte aus einer Microsoft-365-Gruppe lesen",
     "nur_wenn_fn": "dmarc_berichte.gruppen_rolle_noetig"},
]
_EXO_PERMISSION_SPECS = [
    {"name": "Exchange.ManageAsApp",     "id": "dc50a0fb-09a3-484d-be87-e023b12c6440",
     "zweck": "Connector, Verteilerliste, Transportregeln"},
    {"name": "IMAP.AccessAsApp",         "id": "5e5addcd-3e8d-4e90-baf5-964efab2b20a",
     "zweck": "IMAP-Zustellung (Graph++)", "nur_wenn_fn": "setup_wizard.imap_noetig"},
    {"name": "SMTP.SendAsApp",           "id": "7146a1f0-8703-45b3-9eae-527a64c00995",
     "zweck": "Gemischte Empfänger über Port 587 (Graph++)", "nur_wenn_fn": "setup_wizard.sendas_noetig"},
]


def benoetigt(spec: dict) -> bool:
    """Wird diese Rolle gebraucht? `nur_wenn` nennt den Schalter, ohne den sie
    entfällt (Calendars.Read ↔ OOO_CALENDAR_READ). Eine nicht benötigte Rolle wird
    weder beantragt noch erteilt, und die Prüfung meldet ihr Fehlen nicht. Eine
    schon erteilte entzieht das Gateway NICHT selbst (nur ergänzen, nie
    entziehen) — die Prüfung weist auf sie hin. `vorgabe`: was gilt, wenn der
    Schalter keinen Wert hat (Calendars.Read: an, AppCatalog.Read.All: aus)."""
    fn = spec.get("nur_wenn_fn")             # „modul.funktion“ — aus dem Zustand abgeleitet
    if fn:
        import importlib
        modul, name = fn.rsplit(".", 1)
        return bool(getattr(importlib.import_module(modul), name)())
    schalter = spec.get("nur_wenn")
    if not schalter:
        return True
    wert = settings_store.get(schalter)
    return spec.get("vorgabe", True) if wert is None else wert is not False


def _graph_permissions() -> list[dict]:
    """resourceAccess für Graph — zur Laufzeit, weil `benoetigt` vom Schalter abhängt."""
    return [{"id": s["id"], "type": "Role"} for s in _GRAPH_PERMISSION_SPECS if benoetigt(s)]


def _exo_permissions() -> list[dict]:
    """resourceAccess für Exchange — zur Laufzeit wie `_graph_permissions`."""
    return [{"id": s["id"], "type": "Role"} for s in _EXO_PERMISSION_SPECS if benoetigt(s)]


# ── Wann eine Rolle gebraucht wird (nur_wenn_fn) ─────────────────────────────
# Nur anfordern, was die eingestellten Funktionen brauchen: Im Modus „SMTP
# Port 25“ ohne Abwesenheiten sind MailboxSettings.ReadWrite, Calendars.Read und
# IMAP.AccessAsApp überflüssig. Wird eine Funktion später eingeschaltet, meldet die
# Rechteprüfung das fehlende Recht, und „Fehlende Berechtigungen erteilen“
# ergänzt es (derselbe Weg wie bei Contacts.Read/AppCatalog.Read.All).

def postfacheinstellungen_noetig() -> bool:
    """MailboxSettings: zentrale Abwesenheit (abwesenheit.py) oder die
    Abwesenheitsantwort bei Ablage im Posteingang (oof_ablage.py, nur in den
    Graph-Modi — im Modus smtp stellt Exchange selbst zu)."""
    return (settings_store.get("ABWESENHEIT_AKTIV") is True
            or settings_store.reinject_mode() in ("graph", "graph_plus"))


def kalender_noetig() -> bool:
    """Calendars.Read: Abwesenheit aus dem Kalender oder Kalender im Notbetrieb,
    und nur, solange „Kalender der Postfächer lesen“ (OOO_CALENDAR_READ) an ist."""
    if settings_store.get("OOO_CALENDAR_READ") is False:
        return False
    return (settings_store.get("ABWESENHEIT_AKTIV") is True
            or settings_store.get("NOTBETRIEB_AKTIV") is True)


def imap_noetig() -> bool:
    """IMAP.AccessAsApp: nur Graph++ legt per IMAP APPEND ab."""
    return settings_store.reinject_mode() == "graph_plus"


def sendas_noetig() -> bool:
    """SMTP.SendAsApp: Nur Graph++ stellt Mails an interne UND externe Empfänger über Port 587 zu
    (smtp_submit.deliver_outbound_as_sender). Führt eine zweite Anwendung den Weg, braucht die Hauptanwendung die
    Rolle nicht."""
    return (settings_store.reinject_mode() == "graph_plus"
            and not str(settings_store.get("SMTP_SUBMIT_CLIENT_ID") or "").strip())


# Exchange Administrator built-in role ID (constant across all tenants)
_EXCHANGE_ADMIN_ROLE_ID = "29232cdf-9323-42fd-ade2-1d097af3e4de"

# Path where the auth certificate PFX (with private key) is stored
_AUTH_CERT_PATH = Path(config.DATA_DIR) / "auth.pfx"


async def _gh(method: str, url: str, token: str, **kwargs) -> dict:
    """Helper: perform a Graph API call, raise on HTTP error, return JSON."""
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
               **(kwargs.pop("headers", None) or {})}
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await getattr(client, method)(url, headers=headers, **kwargs)
    if not resp.is_success:
        raise RuntimeError(
            f"Graph {method.upper()} {url} → {resp.status_code}: {resp.text[:400]}"
        )
    if resp.content:
        return resp.json()
    return {}


# ── Step: discover tenant info ────────────────────────────────────────────────

async def discover_tenant(token: str) -> dict:
    """
    Fetch tenant ID and initial domain from /organization.
    Returns {"tenant_id": ..., "tenant_domain": ..., "smarthost": ...}
    """
    data = await _gh("get", f"{GRAPH}/organization?$select=id,verifiedDomains", token)
    orgs = data.get("value", [])
    if not orgs:
        raise RuntimeError("No organization found in token")
    org = orgs[0]
    tenant_id = org["id"]
    domains = org.get("verifiedDomains", [])
    initial = next((d["name"] for d in domains if d.get("isInitial")), None)
    if not initial:
        raise RuntimeError("Could not determine initial domain (.onmicrosoft.com)")
    smarthost = initial.replace(".onmicrosoft.com", ".mail.protection.outlook.com")
    log.info("Tenant: id=%s domain=%s smarthost=%s", tenant_id, initial, smarthost)
    return {"tenant_id": tenant_id, "tenant_domain": initial, "smarthost": smarthost}


# ── Step: generate auth certificate ──────────────────────────────────────────

def _generate_auth_cert() -> tuple[bytes, bytes]:
    """
    Generate a self-signed RSA-2048 certificate for Exchange Online app auth.
    Returns (cert_der_bytes, pfx_bytes).
    """
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        key_f = d / "auth.key"
        crt_f = d / "auth.crt"
        pfx_f = d / "auth.pfx"

        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048",
             "-keyout", str(key_f), "-out", str(crt_f),
             "-days", "3650", "-nodes",
             "-subj", "/CN=EXO-Signature-Service"],
            check=True, capture_output=True,
        )
        subprocess.run(
            ["openssl", "pkcs12", "-export",
             "-out", str(pfx_f),
             "-inkey", str(key_f), "-in", str(crt_f),
             "-passout", "pass:"],
            check=True, capture_output=True,
        )
        der = subprocess.run(
            ["openssl", "x509", "-in", str(crt_f), "-outform", "DER"],
            check=True, capture_output=True,
        ).stdout
        return der, pfx_f.read_bytes()


def _write_auth_pfx(pfx_bytes: bytes) -> None:
    """auth.pfx sicher ablegen — 600, Ordner 700, atomar. EINE Stelle für BEIDE
    Schreibwege (Setup-Flow + Rotier-Endpunkt), damit die Rechte nicht
    auseinanderlaufen. Die PFX ist passwortlos (privater EXO-Auth-Schlüssel im
    Klartext); `write_bytes` ergäbe umask-Rechte (644)."""
    import secure_io
    secure_io.write_secret_bytes(_AUTH_CERT_PATH, pfx_bytes)


def _zert_zeitraum(cert_der: bytes) -> tuple[str, str]:
    """(Beginn, Ende) der Gültigkeit aus dem Zertifikat selbst, ISO in UTC.

    Entra weist ein endDateTime hinter dem Ablauf des Zertifikats ab
    („KeyCredentialsInvalidEndDate“). Ein „jetzt + 3650 Tage“, gerechnet NACH
    dem Erzeugen, liegt schon Sekunden später hinter dem notAfter, und beim
    Wiederverwenden einer älteren auth.pfx (Pool-Apps) um Wochen."""
    from cryptography import x509
    zert = x509.load_der_x509_certificate(cert_der)
    try:
        beginn, ende = zert.not_valid_before_utc, zert.not_valid_after_utc
    except AttributeError:                    # cryptography < 42
        beginn, ende = zert.not_valid_before, zert.not_valid_after
    form = "%Y-%m-%dT%H:%M:%SZ"
    return beginn.strftime(form), ende.strftime(form)


async def _upload_key_credential(token: str, app_object_id: str, cert_der: bytes) -> None:
    """Upload a certificate public key to an Azure AD app registration."""
    cert_b64 = base64.b64encode(cert_der).decode()
    beginn, ende = _zert_zeitraum(cert_der)
    await _gh("patch", f"{GRAPH}/applications/{app_object_id}", token, json={
        "keyCredentials": [{
            "type": "AsymmetricX509Cert",
            "usage": "Verify",
            "key": cert_b64,
            "startDateTime": beginn,
            "endDateTime": ende,
        }]
    })
    log.info("Auth certificate uploaded to app %s", app_object_id)


# ── Step: create app registration (idempotent) ────────────────────────────────

async def create_app_registration(token: str, public_hostname: str) -> dict:
    """
    Create (or reuse) the '{GATEWAY_NAME}' app registration.
    Returns {"app_id": ..., "app_object_id": ..., "sp_id": ...}

    Seit v1.10.80 ohne Client Secret: Das Gateway meldet sich mit dem
    Zertifikat aus auth.pfx an (graph_client.zertifikat_nachweis), das
    run_post_auth_setup an der App hinterlegt.
    """
    gateway_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    gateway_name_odata = gateway_name.replace("'", "''")  # OData string literal escaping
    # Check if app already exists
    existing = await _gh(
        "get",
        f"{GRAPH}/applications?$filter=displayName eq '{gateway_name_odata}'&$select=id,appId",
        token,
    )
    existing_apps = existing.get("value", [])

    if existing_apps:
        app_object_id = existing_apps[0]["id"]
        app_id = existing_apps[0]["appId"]
        log.info("Reusing existing app: appId=%s objectId=%s", app_id, app_object_id)
        # Angeforderte Berechtigungen auf den Soll-Stand bringen. Ohne diesen PATCH
        # fehlt eine später hinzugekommene Rolle (z.B. MailboxSettings.ReadWrite
        # für die zentrale Abwesenheitsnotiz) in der Portal-Liste bestehender
        # Installationen —
        # der eigentliche Grant folgt unten idempotent über appRoleAssignments,
        # aber die „API-Berechtigungen" sollen den tatsächlichen Stand zeigen.
        # Best-effort: schlägt der PATCH fehl, trägt der Grant die Funktion trotzdem.
        try:
            await _gh("patch", f"{GRAPH}/applications/{app_object_id}", token, json={
                "requiredResourceAccess": [
                    {"resourceAppId": _GRAPH_APP_ID, "resourceAccess": _graph_permissions()},
                    {"resourceAppId": _EXO_APP_ID, "resourceAccess": _exo_permissions()},
                ],
            })
            log.info("Updated requiredResourceAccess on existing app to desired set")
        except Exception as exc:                                    # noqa: BLE001
            log.warning("Could not update requiredResourceAccess on reuse: %s", exc)
    else:
        app_body = {
            "displayName": gateway_name,
            "signInAudience": "AzureADMyOrg",
            "requiredResourceAccess": [
                {
                    "resourceAppId": _GRAPH_APP_ID,
                    "resourceAccess": _graph_permissions(),
                },
                {
                    "resourceAppId": _EXO_APP_ID,
                    "resourceAccess": _exo_permissions(),
                },
            ],
        }
        app = await _gh("post", f"{GRAPH}/applications", token, json=app_body)
        app_object_id = app["id"]
        app_id = app["appId"]
        log.info("App registration created: appId=%s objectId=%s", app_id, app_object_id)

    # Find or create service principal
    sp_resp = await _gh(
        "get",
        f"{GRAPH}/servicePrincipals?$filter=appId eq '{_ps_lit(app_id)}'&$select=id",
        token,
    )
    sp_items = sp_resp.get("value", [])
    if sp_items:
        sp_id = sp_items[0]["id"]
        log.info("Reusing existing service principal: id=%s", sp_id)
    else:
        sp = await _gh("post", f"{GRAPH}/servicePrincipals", token, json={"appId": app_id})
        sp_id = sp["id"]
        log.info("Service principal created: id=%s", sp_id)

    # Grant admin consent and role (idempotent — errors are warnings)
    await _grant_admin_consent(token, sp_id)
    await _assign_exchange_admin_role(token, sp_id)

    return {
        "app_id": app_id,
        "app_object_id": app_object_id,
        "sp_id": sp_id,
    }


async def create_pool_app(token: str, index: int) -> dict:
    """
    Create/reuse '{GATEWAY_NAME} (Pool N)' with runtime-only permissions.
    No Exchange.ManageAsApp — pool apps are for mail processing only.
    Returns {"client_id": ..., "label": ...} — ohne Secret; die App bekommt
    das Zertifikat aus auth.pfx hinterlegt (wie die Haupt-App).
    """
    cert_der = _auth_zert_der()
    if cert_der is None:
        raise RuntimeError("Kein Auth-Zertifikat (auth.pfx) — erst die Haupt-App einrichten.")
    gateway_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    display_name = f"{gateway_name} (Pool {index})"
    display_name_odata = display_name.replace("'", "''")
    existing = await _gh(
        "get",
        f"{GRAPH}/applications?$filter=displayName eq '{display_name_odata}'&$select=id,appId",
        token,
    )
    existing_apps = existing.get("value", [])
    if existing_apps:
        app_object_id = existing_apps[0]["id"]
        app_id        = existing_apps[0]["appId"]
        log.info("Reusing existing pool app %d: appId=%s", index, app_id)
    else:
        app_body = {
            "displayName": display_name,
            "signInAudience": "AzureADMyOrg",
            "requiredResourceAccess": [
                {
                    "resourceAppId": _GRAPH_APP_ID,
                    "resourceAccess": _graph_permissions(),   # same Graph scopes, no EXO
                },
            ],
        }
        app = await _gh("post", f"{GRAPH}/applications", token, json=app_body)
        app_object_id = app["id"]
        app_id        = app["appId"]
        log.info("Pool app %d created: appId=%s", index, app_id)

    # Service principal
    sp_resp = await _gh(
        "get",
        f"{GRAPH}/servicePrincipals?$filter=appId eq '{_ps_lit(app_id)}'&$select=id",
        token,
    )
    sp_items = sp_resp.get("value", [])
    if sp_items:
        sp_id = sp_items[0]["id"]
    else:
        sp = await _gh("post", f"{GRAPH}/servicePrincipals", token, json={"appId": app_id})
        sp_id = sp["id"]

    await _grant_admin_consent(token, sp_id)
    await _upload_key_credential(token, app_object_id, cert_der)
    _zert_hinterlegt_merken()
    return {
        "client_id":     app_id,
        "label":         display_name,
    }


async def _get_sp_id_for_resource(token: str, resource_app_id: str) -> str:
    """Look up the service principal object ID for a well-known app."""
    data = await _gh(
        "get",
        f"{GRAPH}/servicePrincipals?$filter=appId eq '{resource_app_id}'&$select=id",
        token,
    )
    items = data.get("value", [])
    if not items:
        raise RuntimeError(f"Service principal not found for appId {resource_app_id}")
    return items[0]["id"]


async def _get_app_roles(token: str, sp_id: str) -> dict:
    """Return {roleId: roleId} mapping for a service principal's appRoles."""
    data = await _gh("get", f"{GRAPH}/servicePrincipals/{sp_id}?$select=appRoles", token)
    return {r["id"]: r["id"] for r in data.get("appRoles", [])}


def _schon_erteilt(exc: Exception) -> bool:
    """Graph meldet eine bereits bestehende Zuweisung als Fehler — das ist Erfolg."""
    m = str(exc).lower()
    return any(w in m for w in ("already", "exists", "conflict"))


async def _grant_admin_consent(token: str, our_sp_id: str) -> list[str]:
    """Grant admin consent for all required app roles. Idempotent.

    Gibt die ECHTEN Fehlschläge zurück (bereits erteilte Rollen zählen nicht) —
    der Setup-Lauf ignoriert sie wie bisher, `berechtigungen_nachziehen` meldet sie."""
    fehler: list[str] = []
    graph_sp_id = await _get_sp_id_for_resource(token, _GRAPH_APP_ID)
    for perm in _graph_permissions():
        try:
            await _gh(
                "post",
                f"{GRAPH}/servicePrincipals/{our_sp_id}/appRoleAssignments",
                token,
                json={
                    "principalId": our_sp_id,
                    "resourceId": graph_sp_id,
                    "appRoleId": perm["id"],
                },
            )
            log.info("Granted Graph role %s", perm["id"])
        except Exception as exc:
            # Schon erteilt ist kein Fehlschlag (idempotent) — als WARNING sähe es
            # im Protokoll wie einer aus, bei jedem Erteilen für jede Rolle.
            if _schon_erteilt(exc):
                log.info("Graph role %s bereits erteilt", perm["id"])
            else:
                log.warning("Could not grant Graph role %s: %s", perm["id"], exc)
                fehler.append(f"Graph {perm['id']}: {exc}")

    try:
        exo_sp_id = await _get_sp_id_for_resource(token, _EXO_APP_ID)
        for perm in _exo_permissions():
            try:
                await _gh(
                    "post",
                    f"{GRAPH}/servicePrincipals/{our_sp_id}/appRoleAssignments",
                    token,
                    json={
                        "principalId": our_sp_id,
                        "resourceId": exo_sp_id,
                        "appRoleId": perm["id"],
                    },
                )
                log.info("Granted EXO role %s", perm["id"])
            except Exception as exc:
                if _schon_erteilt(exc):
                    log.info("EXO role %s bereits erteilt", perm["id"])
                else:
                    log.warning("Could not grant EXO role %s: %s", perm["id"], exc)
                    fehler.append(f"Exchange {perm['id']}: {exc}")
    except Exception as exc:
        log.warning("Could not find EXO service principal: %s", exc)
        fehler.append(f"Exchange-Dienstprinzipal nicht gefunden: {exc}")
    return fehler


async def berechtigungen_nachziehen(token: str) -> dict:
    """Fehlende Anwendungsberechtigungen der BESTEHENDEN Gateway-App erteilen.

    Mit dem delegierten Admin-Token (Admin-Anmeldung im Popup). Tut NUR das:
    angeforderte Berechtigungen (`requiredResourceAccess`) auf den Soll-Stand
    bringen und die App-Rollen zuweisen. Kein neues Client-Secret, kein neues
    Zertifikat — anders als der volle Setup-Lauf (create_app_registration), der
    beides jedes Mal erneuert.
    """
    client_id = (settings_store.get("CLIENT_ID") or "").strip()
    if not client_id:
        raise RuntimeError("Keine Gateway-App eingerichtet (CLIENT_ID fehlt).")
    apps = await _gh("get", f"{GRAPH}/applications?$filter=appId eq '{client_id}'&$select=id", token)
    items = apps.get("value", [])
    if not items:
        raise RuntimeError(f"App {client_id} im Tenant nicht gefunden.")
    try:
        await _gh("patch", f"{GRAPH}/applications/{items[0]['id']}", token, json={
            "requiredResourceAccess": [
                {"resourceAppId": _GRAPH_APP_ID, "resourceAccess": _graph_permissions()},
                {"resourceAppId": _EXO_APP_ID, "resourceAccess": _exo_permissions()},
            ],
        })
    except Exception as exc:                                    # noqa: BLE001
        log.warning("requiredResourceAccess nicht aktualisiert: %s", exc)
    sps = await _gh("get", f"{GRAPH}/servicePrincipals?$filter=appId eq '{client_id}'&$select=id", token)
    sp_items = sps.get("value", [])
    if not sp_items:
        raise RuntimeError(f"Dienstprinzipal zu {client_id} nicht gefunden.")
    fehler = await _grant_admin_consent(token, sp_items[0]["id"])
    import dmarc_lese_app
    fehler += await dmarc_lese_app.abgleichen(token)
    # Neue Rollen stehen erst in einem NEUEN Token — den Cache verwerfen.
    _gc.reset_msal_app()
    return {"ok": not fehler, "fehler": fehler}


_GLOBAL_READER_ROLE_ID = "f2ef992c-3afb-46b9-b7cf-a126ee74c451"
_EXO_MANAGE_AS_APP_ROLE_ID = "dc50a0fb-09a3-484d-be87-e023b12c6440"


async def grant_watchdog_graph_roles(token: str, mi_object_id: str) -> dict:
    """Erteilt der Bypass-Wächter-Identität (Managed Identity) die zwei GRAPH-
    Zuweisungen, die sie zum Anmelden an EXO braucht — mit dem delegierten
    Admin-Token (derselbe Weg wie die App-Registrierung im Assistenten, KEIN neues
    stehendes Recht fürs Gateway):
      1. App-Rolle Exchange.ManageAsApp (Ressource = Office 365 Exchange Online),
      2. Entra-Directory-Rolle „Global Reader" (nur-lesen, kleinste Anmelde-Rolle).
    Die EXO-RBAC-Schreibrolle „Transport Rules" kommt separat (grant_watchdog_role.ps1).
    Idempotent: bereits vorhandene Zuweisungen gelten als Erfolg (_schon_erteilt)."""
    ergebnis = {"app_role": False, "global_reader": False, "fehler": []}
    try:
        exo_sp_id = await _get_sp_id_for_resource(token, _EXO_APP_ID)
        await _gh("post", f"{GRAPH}/servicePrincipals/{mi_object_id}/appRoleAssignments", token,
                  json={"principalId": mi_object_id, "resourceId": exo_sp_id,
                        "appRoleId": _EXO_MANAGE_AS_APP_ROLE_ID})
        ergebnis["app_role"] = True
    except Exception as exc:                                    # noqa: BLE001
        if _schon_erteilt(exc):
            ergebnis["app_role"] = True
        else:
            ergebnis["fehler"].append(f"App-Rolle Exchange.ManageAsApp: {exc}")
    try:
        await _gh("post", f"{GRAPH}/roleManagement/directory/roleAssignments", token,
                  json={"principalId": mi_object_id, "roleDefinitionId": _GLOBAL_READER_ROLE_ID,
                        "directoryScopeId": "/"})
        ergebnis["global_reader"] = True
    except Exception as exc:                                    # noqa: BLE001
        if _schon_erteilt(exc):
            ergebnis["global_reader"] = True
        else:
            ergebnis["fehler"].append(f"Global Reader: {exc}")
    # AppId der MI auflösen (der Graph-Token kann das) — die UI füllt damit das
    # AppId-Feld für den EXO-Schritt „Transport Rules" automatisch.
    ergebnis["app_id"] = ""
    try:
        sp = await _gh("get", f"{GRAPH}/servicePrincipals/{mi_object_id}?$select=appId", token)
        ergebnis["app_id"] = sp.get("appId", "")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("Watchdog: AppId der MI nicht auflösbar: %s", exc)
    log.info("Watchdog-Graph-Rollen: app_role=%s global_reader=%s fehler=%s",
             ergebnis["app_role"], ergebnis["global_reader"], ergebnis["fehler"])
    return ergebnis


async def _assign_exchange_admin_role(token: str, sp_id: str) -> None:
    """Assign the Exchange Administrator directory role to the service principal."""
    try:
        await _gh(
            "post",
            f"{GRAPH}/roleManagement/directory/roleAssignments",
            token,
            json={
                "principalId": sp_id,
                "roleDefinitionId": _EXCHANGE_ADMIN_ROLE_ID,
                "directoryScopeId": "/",
            },
        )
        log.info("Exchange Administrator role assigned to sp=%s", sp_id)
    except Exception as exc:
        # Bei jeder erneuten Anmeldung besteht die Zuweisung schon; Entra meldet
        # das als 400 „A conflicting object …“ — kein Grund für ein WARNING.
        if _schon_erteilt(exc):
            log.info("Exchange Administrator role bereits zugewiesen (sp=%s)", sp_id)
        else:
            log.warning("Could not assign Exchange Administrator role: %s", exc)


# ── Step: get current user UPN and patch Bootstrap app redirect URI ───────────

async def get_current_user_upn(token: str) -> str:
    """Get the UPN of the currently authenticated user via Graph /me."""
    try:
        me = await _gh("get", f"{GRAPH}/me?$select=userPrincipalName,mail", token)
        return me.get("userPrincipalName") or me.get("mail") or ""
    except Exception as exc:
        log.warning("Could not get current user UPN: %s", exc)
        return ""


_BOOTSTRAP_TARGET_NAME = "EXO Signature Gateway Login"
_BOOTSTRAP_OLD_NAMES = {"EXO Signature Gateway Setup", "EXO Signature Service Setup"}


def rueckadressen(app_obj: dict) -> list[str]:
    """Alle Rückadressen einer App-Registrierung: `publicClient` UND `web`.

    EINE Definition für den gemerkten Stand (BOOTSTRAP_REDIRECT_URIS) und die
    Prüfung „Anmeldung prüfen“. Merkte sich die Einrichtung nur `publicClient`,
    während die Prüfung beide vergleicht, „wichen die Rückadressen ab“ (die
    id-callback-Adresse steht unter `web`), ohne dass in Azure etwas falsch ist."""
    return (list((app_obj.get("publicClient") or {}).get("redirectUris") or [])
            + list((app_obj.get("web") or {}).get("redirectUris") or []))


def _implicit_web_patch(web: dict | None, id_callback: str) -> dict | None:
    """Gewünschtes `web`-Objekt für den Implicit-id_token-Flow, oder None, wenn
    schon korrekt.

    Der Microsoft-SSO-Knopf, der Add-in-Login UND der Self-Service nutzen den
    Implicit-id_token-Flow (`/auth/login/microsoft` → `/auth/id-callback`). Der
    braucht an der Bootstrap-App eine **Web**-Plattform mit der id-callback-URI
    UND `implicitGrantSettings.enableIdTokenIssuance=true`. Fehlt das, antwortet
    Entra mit AADSTS700054 („response_type 'id_token' is not enabled").

    Der Helfer wird beim Setup-Login (Entra-Login) angewandt und zieht jede
    Installation nach, auch ältere, bei denen das von Hand fehlen kann.

    Das volle (aus Graph gelesene) `web` wird zurückgegeben, nur um die beiden
    Felder ergänzt — so bleiben andere web-Unterfelder (homePageUrl, logoutUrl,
    redirectUriSettings) beim PATCH erhalten (ein partielles `web` würde den
    Komplextyp ersetzen und sie verlieren).
    """
    web = dict(web or {})
    uris = list(web.get("redirectUris") or [])
    implicit = dict(web.get("implicitGrantSettings") or {})
    dirty = False
    if id_callback not in uris:
        uris.append(id_callback)
        web["redirectUris"] = uris
        dirty = True
    if not implicit.get("enableIdTokenIssuance"):
        implicit["enableIdTokenIssuance"] = True
        implicit.setdefault("enableAccessTokenIssuance", False)  # nur Identität, kein Access-Token
        web["implicitGrantSettings"] = implicit
        dirty = True
    return web if dirty else None


def id_callback_adresse(hostname: str = "") -> str:
    """Rückadresse des Implicit-id_token-Flows — EINE Formel für Setzer
    (patch_bootstrap_redirect_uri) und Prüfung (implicit_luecke)."""
    import aussenadresse
    extern = aussenadresse.konfiguriert()
    if extern:
        return f"{extern}/auth/id-callback"
    return f"https://{hostname}/auth/id-callback" if hostname else ""


def implicit_luecke(app_obj: dict) -> str:
    """Was für die Anmeldung per Microsoft-Knopf (Implicit-id_token) an der
    Bootstrap-App fehlt, in Worten — leer heisst vollständig. Aus DERSELBEN
    Soll-Funktion wie der Setzer (`_implicit_web_patch`). Fehlt es, kommt
    AADSTS700054 bei Anmeldung und Self-Service — Abnahme und „Anmeldung
    prüfen“ dürfen dann nicht grün sein."""
    id_callback = id_callback_adresse()
    if not id_callback:
        return ""
    web = app_obj.get("web") or {}
    if _implicit_web_patch(web, id_callback) is None:
        return ""
    teile = []
    if id_callback not in (web.get("redirectUris") or []):
        teile.append(f"Web-Rückadresse {id_callback}")
    if not (web.get("implicitGrantSettings") or {}).get("enableIdTokenIssuance"):
        teile.append("ID-Token-Ausgabe (Implicit)")
    return " und ".join(teile)


NAA_SCOPE = "access_as_user"


def _naa_patches(app_obj: dict, client_id: str, ursprung: str) -> list[dict]:
    """PATCH-Körper (0–2), die die Bootstrap-App für NAA vorbereiten.

    NAA (Nested App Authentication) tragen das Verfassen-Add-in (Signatur beim
    Schreiben) und die stille Anmeldung im Teams-/Outlook-Tab. Nötig sind:

      * SPA-Umleitung `brk-multihub://<Ursprung>` (Host samt Port, wie im Browser),
      * API-Adresse `api://<client-id>` mit dem Bereich `access_as_user`,
      * die App selbst als vorab berechtigter Client — sonst fragte Entra
        jeden Nutzer nach einer Zustimmung, die im Ereignis niemand geben kann,
      * Zugriffstoken Version 2 (sso.verify_access_token prüft genau diese).

    Installationen vor v1.9.173 haben das nur, wenn es von Hand eingetragen
    wurde; dieser Setzer zieht sie nach.

    Nur ERGÄNZEN, nie ersetzen: vorhandene Umleitungen, Adressen und Bereiche
    bleiben. `api` ist ein Komplextyp — ein PATCH ersetzt ihn ganz, deshalb
    geht immer das vollständige Objekt hinaus. Zwei Schritte, wenn der Bereich
    neu ist: Entra nimmt eine Vorabberechtigung erst an, wenn der Bereich, auf
    den sie zeigt, schon gespeichert ist.
    """
    import uuid
    erster: dict = {}
    spa = list((app_obj.get("spa") or {}).get("redirectUris") or [])
    umleitung = f"brk-multihub://{ursprung}"
    if ursprung and umleitung not in spa:
        erster["spa"] = {"redirectUris": spa + [umleitung]}
    uris = list(app_obj.get("identifierUris") or [])
    if f"api://{client_id}" not in uris:
        erster["identifierUris"] = uris + [f"api://{client_id}"]
    api = dict(app_obj.get("api") or {})
    bereiche = [dict(b) for b in (api.get("oauth2PermissionScopes") or [])]
    bereich = next((b for b in bereiche if b.get("value") == NAA_SCOPE), None)
    api_neu = False
    if bereich is None:
        bereich = {"id": str(uuid.uuid4()), "value": NAA_SCOPE, "type": "User", "isEnabled": True,
                   "adminConsentDisplayName": "Gateway-Signatur als Benutzer abrufen",
                   "adminConsentDescription": "Erlaubt dem Verfassen-Add-in und dem Self-Service-Tab, "
                                              "im Namen des angemeldeten Benutzers auf das Gateway "
                                              "zuzugreifen."}
        bereiche.append(bereich)
        api["oauth2PermissionScopes"] = bereiche
        api_neu = True
    elif not bereich.get("isEnabled"):
        bereich["isEnabled"] = True
        api["oauth2PermissionScopes"] = bereiche
        api_neu = True
    if api.get("requestedAccessTokenVersion") != 2:
        api["requestedAccessTokenVersion"] = 2
        api_neu = True
    vorab = [dict(v) for v in (api.get("preAuthorizedApplications") or [])]
    eigen = next((v for v in vorab if (v.get("appId") or "").lower() == client_id.lower()), None)
    vorab_fehlt = eigen is None or bereich["id"] not in (eigen.get("delegatedPermissionIds") or [])
    if vorab_fehlt:
        if eigen is None:
            vorab.append({"appId": client_id, "delegatedPermissionIds": [bereich["id"]]})
        else:
            eigen["delegatedPermissionIds"] = list(eigen.get("delegatedPermissionIds") or []) + [bereich["id"]]
    if api_neu:
        # Bereich neu: erst ohne die neue Vorabberechtigung speichern.
        bisher = (app_obj.get("api") or {}).get("preAuthorizedApplications") or []
        erster["api"] = {**api, "preAuthorizedApplications": list(bisher)}
    patches = [erster] if erster else []
    if vorab_fehlt:
        patches.append({"api": {**api, "preAuthorizedApplications": vorab}})
    return patches


def naa_ursprung(hostname: str = "") -> str:
    """Host[:Port] der Aussenadresse — daraus wird brk-multihub://… gebildet."""
    import aussenadresse
    from urllib.parse import urlparse
    extern = aussenadresse.konfiguriert()
    return (urlparse(extern).netloc if extern else hostname or "").lower()


def naa_luecken(app_obj: dict, client_id: str) -> list[str]:
    """Was für NAA an der Bootstrap-App fehlt, in Worten — leer heisst vollständig.

    Aus DERSELBEN Soll-Funktion wie der Setzer (`_naa_patches`): Prüfung
    (Anmeldeprüfung, Abnahme) und Einrichtung können so nicht auseinanderlaufen.
    """
    ursprung = naa_ursprung()
    teile = {"spa": f"SPA-Umleitung brk-multihub://{ursprung}",
             "identifierUris": f"API-Adresse api://{client_id}",
             "api": f"Bereich {NAA_SCOPE} mit Tokenversion 2 und Vorabberechtigung"}
    fehlt = sorted({k for p in _naa_patches(app_obj, client_id, ursprung) for k in p})
    return [teile[k] for k in fehlt]


async def patch_bootstrap_redirect_uri(token: str, hostname: str) -> None:
    """Add the public SSO redirect URI to the Bootstrap app and normalise its displayName."""
    if not hostname:
        return
    bootstrap_id = settings_store.get("BOOTSTRAP_CLIENT_ID") or ""
    if not bootstrap_id:
        return
    # Dieselbe Quelle wie die Anmeldung (`_build_redirect_uri(sso=True)` →
    # aussenadresse.konfiguriert()): Die eingetragene Adresse muss ZEICHENGLEICH
    # sein, sonst nimmt `_setup_redirect_uri()` sie nie und jede Admin-Anmeldung
    # endet auf localhost. Nicht `https://{hostname}:{WEBUI_PORT}` bilden —
    # WEBUI_PORT ist der INTERNE Port (8080), öffentlich wird auf 443
    # ausgeliefert; die Adresse passte so nicht.
    import aussenadresse
    extern = aussenadresse.konfiguriert()
    if not extern:
        return
    public_uri = f"{extern}/auth/callback"
    try:
        resp = await _gh(
            "get",
            f"{GRAPH}/applications?$filter=appId eq '{bootstrap_id}'"
            "&$select=id,displayName,publicClient,web,spa,api,identifierUris",
            token,
        )
        apps = resp.get("value", [])
        if not apps:
            log.warning("Bootstrap app %s not found in directory", bootstrap_id)
            return
        obj_id = apps[0]["id"]
        current_name = apps[0].get("displayName", "")
        existing_uris = apps[0].get("publicClient", {}).get("redirectUris", [])

        patch: dict = {}
        if public_uri not in existing_uris:
            existing_uris.append(public_uri)
            patch["publicClient"] = {"redirectUris": existing_uris}
            log.info("Added SSO redirect URI %s to Bootstrap app", public_uri)
        else:
            log.info("SSO redirect URI already present on Bootstrap app")

        # Implicit-id_token-Flow (SSO-Knopf, Add-in-Login, Self-Service) absichern —
        # die id-callback-URI muss ZEICHENGLEICH zur Anmelde-Rückadresse sein
        # (aussenadresse.konfiguriert(), dieselbe Quelle wie _build_redirect_uri).
        id_callback = id_callback_adresse(hostname)
        web_neu = _implicit_web_patch(apps[0].get("web"), id_callback)
        if web_neu is not None:
            patch["web"] = web_neu
            log.info("Bootstrap app: Implicit-id_token-Flow sichergestellt (%s)", id_callback)

        if current_name in _BOOTSTRAP_OLD_NAMES:
            patch["displayName"] = _BOOTSTRAP_TARGET_NAME
            log.info("Renamed Bootstrap app from '%s' to '%s'", current_name, _BOOTSTRAP_TARGET_NAME)

        if patch:
            await _gh("patch", f"{GRAPH}/applications/{obj_id}", token, json=patch)
        settings_store.update({"BOOTSTRAP_REDIRECT_URIS": rueckadressen(
            {**apps[0], **{k: v for k, v in patch.items() if k in ("publicClient", "web")}})})
    except Exception as exc:
        log.warning("Could not patch Bootstrap app: %s", exc)
        return

    # NAA (Verfassen-Add-in, stille Tab-Anmeldung) — eigener Block, damit ein
    # Fehler hier die Anmelde-Rückadressen oben nicht mitnimmt.
    try:
        for koerper in _naa_patches(apps[0], bootstrap_id, naa_ursprung(hostname)):
            await _gh("patch", f"{GRAPH}/applications/{obj_id}", token, json=koerper)
            log.info("Bootstrap app: NAA ergänzt (%s)", ", ".join(sorted(koerper)))
    except Exception as exc:
        log.warning("Bootstrap app: NAA-Vorbereitung fehlgeschlagen: %s", exc)


# ── Vorab: darf das angemeldete Konto einrichten? ─────────────────────────────

# Rollenvorlage „Globaler Administrator“ (Microsoft Learn, Entra built-in roles).
GLOBALER_ADMIN = "62e90394-69f5-4237-9190-012177145e10"


async def konto_rollen(token: str) -> list[dict] | None:
    """Aktive Verzeichnisrollen des angemeldeten Kontos — auch über Gruppen
    (transitiveMemberOf). None, wenn die Abfrage scheitert: Dann entscheidet
    nicht diese Vorprüfung, sondern Entra beim ersten Schreiben.

    Nicht das Token-Merkmal `wids`: Ob es erscheint, legt die Ziel-App fest
    (hier Microsoft Graph), laut Microsoft soll man sich darauf nicht verlassen."""
    try:
        data = await _gh(
            "get", f"{GRAPH}/me/transitiveMemberOf/microsoft.graph.directoryRole"
                   "?$count=true&$select=displayName,roleTemplateId",
            token, headers={"ConsistencyLevel": "eventual"})
    except Exception as exc:                                  # noqa: BLE001
        log.warning("Einrichtung: Rollen des angemeldeten Kontos nicht lesbar: %s", exc)
        return None
    return data.get("value", [])


# ── Step: run full setup after PKCE callback ──────────────────────────────────

async def run_post_auth_setup(token: str) -> dict:
    """
    Called after successful PKCE login.  Runs tenant discovery, app creation,
    auth cert generation/upload, and stores results in settings_store.
    Returns a status dict with results.
    """
    result: dict = {}

    # 0. Vorprüfung, BEVOR irgendetwas geschrieben wird. Ein Konto ohne aktive
    # Rolle „Globaler Administrator“ (häufig: das Alltagskonto gewählt, oder die
    # PIM-Rolle nicht aktiviert) scheitert sonst erst an Entra — nachdem der
    # Tenant schon gespeichert ist und jeder Schreibversuch einzeln 403 meldet.
    rollen = await konto_rollen(token)
    if rollen is not None:
        log.info("Einrichtung: angemeldetes Konto hat %d aktive Verzeichnisrolle(n): %s",
                 len(rollen), ", ".join(r.get("displayName", "?") for r in rollen) or "keine")
        if GLOBALER_ADMIN not in {r.get("roleTemplateId") for r in rollen}:
            result["konto_fehler"] = "kein_globaler_admin"
            return result

    # 1. Discover tenant
    tenant_info = await discover_tenant(token)
    settings_store.update({
        "TENANT_ID": tenant_info["tenant_id"],
        "TENANT_DOMAIN": tenant_info["tenant_domain"],
        "EXO_SMARTHOST": tenant_info["smarthost"],
    })
    result["tenant"] = tenant_info
    log.info("Tenant discovery complete")

    # 2. Create (or reuse) app registration
    app_info = await create_app_registration(token, settings_store.get("PUBLIC_HOSTNAME") or "")
    settings_store.update({
        "CLIENT_ID": app_info["app_id"],
        "AZURE_APP_CREATED": True,
    })
    _gc.reset_msal_app()
    result["app"] = {
        "app_id": app_info["app_id"],
        "sp_id": app_info["sp_id"],
    }
    log.info("App registration complete")

    # 2b. Capture setup admin UPN and patch Bootstrap app redirect URI
    try:
        import sso as sso_mod
        upn = await get_current_user_upn(token)
        if upn:
            def _einsetzen(users):
                if not any(e["upn"] == upn.strip().lower() for e in users):
                    users.append({"upn": upn.strip().lower(), "role": sso_mod.ROLE_ADMIN})
                    log.info("Added setup admin to ADMIN_USERS: %s", upn)
            sso_mod.aendern(_einsetzen)
        hostname = settings_store.get("PUBLIC_HOSTNAME") or ""
        await patch_bootstrap_redirect_uri(token, hostname)
    except Exception as exc:
        log.warning("Admin UPN / redirect URI setup failed: %s", exc)

    # 3. Generate auth certificate and upload to Azure — an die Haupt-App UND an
    # jede Pool-App: Seit v1.10.80 ist es der einzige Anmeldenachweis.
    try:
        cert_der, pfx_bytes = _generate_auth_cert()
        await _zert_an_alle_apps(token, app_info["app_object_id"], cert_der)
        _write_auth_pfx(pfx_bytes)
        _zert_hinterlegt_merken()
        _gc.reset_msal_app()
        result["auth_cert"] = str(_AUTH_CERT_PATH)
        log.info("Auth certificate generated and uploaded")
    except Exception as exc:
        log.error("Auth certificate setup failed: %s", exc)
        result["auth_cert_error"] = str(exc)
        return result

    # 4. Secrets abbauen — erst wenn Entra das Zertifikat annimmt. Läuft im
    # Hintergrund, weil die Verteilung Minuten dauern kann; das Admin-Token
    # dieser Anmeldung reicht dafür (gültig ~60 min).
    global _abbau
    _abbau = asyncio.create_task(secrets_abbauen(token))
    import aufgaben
    aufgaben.vergessen()            # „läuft“ sofort im Sammelpunkt, nicht nach 10 s
    return result


async def _zert_an_alle_apps(token: str, haupt_obj: str, cert_der: bytes) -> None:
    """Neues Auth-Zertifikat an JEDE App, die sich damit anmeldet: Haupt-App,
    Pool-Apps, DMARC-Lese-App. Fehlt eine, scheitert sie nach dem Tausch still
    (AADSTS700027) — daher EINE Liste."""
    await _upload_key_credential(token, haupt_obj, cert_der)
    for eintrag in settings_store.get("APP_POOL") or []:
        obj = await _app_objekt_id(token, eintrag.get("client_id", ""))
        if obj:
            await _upload_key_credential(token, obj, cert_der)
    import dmarc_lese_app
    lese = dmarc_lese_app.gespeichert().get("objekt_id")
    if lese:
        try:
            await _upload_key_credential(token, lese, cert_der)
        except Exception as exc:                                # noqa: BLE001
            log.warning("DMARC-Lese-App: neues Zertifikat nicht hinterlegt: %s", exc)


# ── Client Secrets abbauen (seit v1.10.80) ────────────────────────────────────

def _auth_zert_der() -> bytes | None:
    """Öffentliches Zertifikat aus auth.pfx (DER) — None ohne Datei."""
    try:
        daten = _AUTH_CERT_PATH.read_bytes()
    except OSError:
        return None
    from cryptography.hazmat.primitives.serialization import Encoding, pkcs12
    for kennwort in (None, b""):
        try:
            return pkcs12.load_key_and_certificates(daten, kennwort)[1].public_bytes(Encoding.DER)
        except ValueError:
            continue
    return None


def _zert_hinterlegt_merken() -> None:
    """Zeitpunkt des Hinterlegens: In den Minuten danach sind abgelehnte
    Zertifikats-Tokens Verteilungsverzug, kein Fehler (graph_client)."""
    from datetime import datetime, timezone
    settings_store.update({"AUTH_CERT_HINTERLEGT":
                           datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})


async def _app_objekt_id(token: str, app_id: str) -> str:
    if not app_id:
        return ""
    d = await _gh("get", f"{GRAPH}/applications?$filter=appId eq '{_ps_lit(app_id)}'&$select=id", token)
    werte = d.get("value") or []
    return werte[0]["id"] if werte else ""


def _zert_token_klappt(client_id: str) -> bool:
    """Stellt Entra für diese App ein Token gegen das Zertifikat aus — ohne
    Secret, ohne gemeinsamen Cache?"""
    import msal
    zert = _gc.zertifikat_nachweis()
    tenant = config.TENANT_ID or settings_store.get("TENANT_ID") or ""
    if not (zert and tenant and client_id):
        return False
    try:
        r = _gc.token_holen(msal.ConfidentialClientApplication(
            client_id, authority=f"https://login.microsoftonline.com/{tenant}",
            client_credential=zert, token_cache=msal.TokenCache(),
        ), _gc._SCOPES)
    except Exception:                                           # noqa: BLE001
        return False
    return bool(isinstance(r, dict) and r.get("access_token"))


def secret_vorhanden() -> bool:
    """Liegt noch ein Client Secret in den Einstellungen (Haupt- oder Pool-App)?"""
    if config.CLIENT_SECRET or settings_store.get("CLIENT_SECRET"):
        return True
    return any(e.get("client_secret") for e in settings_store.get("APP_POOL") or [])


_abbau: "asyncio.Task | None" = None


def abbau_laeuft() -> bool:
    """Wartet das Gateway gerade darauf, dass Entra das neue Zertifikat annimmt?
    Die Einrichtungsseite lädt erst danach neu — sonst zeigte sie das alte
    Secret noch als offene Aufgabe an, obwohl es Sekunden später gelöscht ist."""
    return _abbau is not None and not _abbau.done()


async def secrets_abbauen(token: str, warten_s: int = 900, takt_s: int = 30) -> dict:
    """Je App: warten, bis ein Zertifikats-Token klappt, dann ALLE Client
    Secrets in Entra löschen und aus den Einstellungen nehmen.

    Reihenfolge ist die Schutzfunktion: Ein Secret wird erst gelöscht, wenn
    das Zertifikat nachweislich trägt — sonst stünde das Gateway ohne Graph da.
    Klappt das Zertifikat in der Frist nicht, bleibt alles, wie es ist (die
    Abnahme meldet das Secret weiter). Rückgabe {client_id: ergebnis}."""
    apps = [config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""] + \
           [e.get("client_id", "") for e in settings_store.get("APP_POOL") or []]
    ergebnis: dict = {}
    for cid in [a for a in apps if a]:
        frist = warten_s
        while not await asyncio.to_thread(_zert_token_klappt, cid):
            if frist <= 0:
                break
            await asyncio.sleep(takt_s)
            frist -= takt_s
        else:
            try:
                obj = await _app_objekt_id(token, cid)
                d = await _gh("get", f"{GRAPH}/applications/{obj}?$select=passwordCredentials", token)
                for pw in d.get("passwordCredentials") or []:
                    await _gh("post", f"{GRAPH}/applications/{obj}/removePassword", token,
                              json={"keyId": pw["keyId"]})
                n = len(d.get('passwordCredentials') or [])
                ergebnis[cid] = f"{texte.zahl(n, 'Secret', 'Secrets')} gelöscht"
                _secret_aus_einstellungen(cid)
                log.info("App %s: Zertifikat trägt, %s", cid[:8], ergebnis[cid])
            except Exception as exc:                            # noqa: BLE001
                ergebnis[cid] = f"Löschen fehlgeschlagen: {exc}"
                log.warning("App %s: Secrets nicht gelöscht: %s", cid[:8], exc)
            continue
        ergebnis[cid] = "Zertifikat in der Frist nicht angenommen — Secret bleibt"
        log.warning("App %s: Zertifikat nach %d s nicht angenommen — Secrets bleiben",
                    cid[:8], warten_s)
    import aufgaben
    aufgaben.vergessen()            # sonst zeigt der Sammelpunkt bis zu 10 s das Alte
    return ergebnis


def _secret_aus_einstellungen(client_id: str) -> None:
    if client_id == (config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""):
        settings_store.update({"CLIENT_SECRET": ""})
    settings_store.aendern("APP_POOL", lambda pool: [
        {k: v for k, v in e.items() if not (k == "client_secret" and e.get("client_id") == client_id)}
        for e in (pool or [])])
    _gc.reset_msal_app()


# ── Step: run PowerShell S/MIME transport rules setup ────────────────────────

def _loop_muster() -> str:
    """Muster der Loop-Ausnahme für alle Gateway-Regeln — je Installation eigen
    (loop_detector.marker_muster; vor v1.10.44 überall `1`)."""
    import loop_detector
    return loop_detector.marker_muster()


@tenant_schreiben
def run_smime_rules_setup(
    app_id: str,
    tenant_domain: str,
    connector_name: str | None = None,
) -> dict:
    """
    Run the PowerShell script to create the two S/MIME inbound transport rules.
    Returns {"ok": bool, "output": str}.
    """
    script = Path("/app/scripts/setup_smime_rules.ps1")
    if not script.exists():
        return {"ok": False, "output": "Das Einrichtungsskript fehlt in dieser Installation. An Exchange wurde nichts geändert. Aktualisiere das Gateway oder starte den Container neu aus dem fertigen Abbild."}

    if not _AUTH_CERT_PATH.exists():
        return {
            "ok": False,
            "output": (
                "Auth-Zertifikat nicht gefunden (/app/data/auth.pfx). "
                "Bitte Einrichtung → Entra App-Registrierung → „Erneut anmelden“ ausführen."
            ),
        }

    gateway_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    if connector_name is None:
        connector_name = f"{gateway_name} - Outbound"
    loop_header = (settings_store.get("LOOP_HEADER") or "X-Sig-Applied").strip() or "X-Sig-Applied"

    cmd = [
        "pwsh", "-NoProfile", "-NonInteractive", "-File", str(script),
        "-AppId", app_id,
        "-Organization", tenant_domain,
        "-CertPath", str(_AUTH_CERT_PATH),
        "-GatewayName", gateway_name,
        "-ConnectorName", connector_name,
        "-LoopHeader", loop_header,
        "-LoopPattern", _loop_muster(),
        "-Hostname", (settings_store.get("PUBLIC_HOSTNAME") or "").strip(),
    ]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        output = ps_text.ausgabe(proc)
        if proc.returncode == 0:
            import regel_soll
            # Angewendeter Stand des Regel-Solls: Ändert sich das Soll (z. B. die
            # Kalender-Ausnahme, v1.12.34), meldet die Abnahme ältere Stände als offen.
            settings_store.update({"SMIME_RULES_CREATED": True})
            # Interner Laufzeitschlüssel → force_update. update() nimmt nur
            # DEFAULTS-Schlüssel an und verwürfe ihn still — die Aufgabe
            # „S/MIME-Eingangsregeln“ bliebe nach dem Knopf offen.
            settings_store.force_update({"_SMIME_REGELN_STAND": regel_soll.SMIME_REGELN_STAND})
            log.info("S/MIME transport rules setup succeeded")
            return {"ok": True, "output": output}
        else:
            log.error("S/MIME rules setup failed rc=%d: %s", proc.returncode, output)
            return {"ok": False, "output": output}
    except Exception as exc:
        log.error("S/MIME rules setup error: %s", exc)
        return {"ok": False, "output": str(exc)}


# ── Step: run PowerShell EXO connector setup ──────────────────────────────────

@tenant_schreiben
def run_exo_connector_setup(
    app_id: str,
    tenant_domain: str,
    smtp_proxy_hostname: str,
    skip_inbound_connector: bool = False,
) -> dict:
    """
    Run the PowerShell script to create the EXO Outbound Connector and
    Transport Rule.  Returns {"ok": bool, "output": str}.
    """
    script = Path("/app/scripts/setup_exo_connector.ps1")
    if not script.exists():
        return {"ok": False, "output": "Das Einrichtungsskript fehlt in dieser Installation. An Exchange wurde nichts geändert. Aktualisiere das Gateway oder starte den Container neu aus dem fertigen Abbild."}

    if not _AUTH_CERT_PATH.exists():
        return {
            "ok": False,
            "output": (
                "Auth-Zertifikat nicht gefunden (/app/data/auth.pfx). "
                "Bitte Einrichtung → Entra App-Registrierung → „Erneut anmelden“ ausführen."
            ),
        }

    gateway_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    loop_header = (settings_store.get("LOOP_HEADER") or "X-Sig-Applied").strip() or "X-Sig-Applied"
    import waechter_regel
    cmd = [
        "pwsh", "-NoProfile", "-NonInteractive", "-File", str(script),
        "-AppId", app_id,
        "-Organization", tenant_domain,
        "-CertPath", str(_AUTH_CERT_PATH),
        "-SmtpProxyHostname", smtp_proxy_hostname,
        "-GatewayName", gateway_name,
        "-LoopHeader", loop_header,
        "-LoopPattern", _loop_muster(),
        # Regelname aus der EINEN Quelle; Altname fuer die einmalige Migration.
        "-RuleName", waechter_regel.regelname(),
        "-RuleNameOld", waechter_regel.basis_regelname(),
    ]
    if skip_inbound_connector:
        cmd.append("-SkipInboundConnector")

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        output = ps_text.ausgabe(proc)
        if proc.returncode == 0:
            settings_store.update({"EXO_CONNECTOR_CREATED": True})
            log.info("EXO connector setup succeeded")
            import waechter_regel
            waechter_regel.regel_umgeschaltet()
            # Die Einrichtung setzt die Auto-Antwort-Ausnahme — Befund nachlesen,
            # sonst stünde die Aufgabe bis zum nächsten Start weiter da.
            import regel_auto_ausnahme
            regel_auto_ausnahme.pruefen()
            import regel_vorrang
            regel_vorrang.pruefen()
            return {"ok": True, "output": output}
        else:
            log.error("EXO connector setup failed rc=%d: %s", proc.returncode, output)
            return {"ok": False, "output": output}
    except Exception as exc:
        log.error("EXO connector setup error: %s", exc)
        return {"ok": False, "output": str(exc)}


# ── Schritt: IMAP-Zugriff einrichten (Modus `imap`, Azure ohne Port 25) ───────

@tenant_schreiben
def run_imap_access_setup(app_id: str, tenant_domain: str) -> dict:
    """
    Register the app as EXO Service Principal and grant IMAP FullAccess to the
    ACTIVE mailboxes (Least Privilege — nicht tenantweit allen). Erforderlich für
    REINJECT_MODE=graph_plus („Graph++", Azure ohne Port 25). Die Altnamen
    `imap`/`smtp587` bezeichnen denselben Modus.

    Two things happen:
      1. New-ServicePrincipal — registers the app in EXO so IMAP XOAUTH2 works
      2. Add-MailboxPermission (FullAccess) — grants IMAP access to the active
         mailboxes only (nicht mehr `Get-Mailbox … -ResultSize Unlimited`)
    """
    if not _AUTH_CERT_PATH.exists():
        return {
            "ok": False,
            "output": (
                "Auth-Zertifikat nicht gefunden (/app/data/auth.pfx). "
                "Bitte Einrichtung → Entra App-Registrierung → „Erneut anmelden“ ausführen."
            ),
        }

    try:
        sp_object_id = _dienstprinzipal_id(app_id)
        log.info("Entra SP ObjectId for app %s: %s", app_id, sp_object_id)
    except Exception as exc:
        return {"ok": False, "output": f"Die App ließ sich in Entra nicht nachschlagen: {exc}"}

    # Least Privilege: FullAccess NUR auf die aktiven Postfächer, nicht tenantweit
    # auf alle. Als PS-Array-Literal (Adressen einfach-gequotet).
    import regel_split
    _aktiv = regel_split.aktive_adressen(settings_store.get("MAILBOX_CONFIG"))
    import ps_text

    ps_lines = [
        "$ErrorActionPreference = 'Stop'",
        "",
        "# Zertifikat laden (PFX ohne Passwort)",
        "$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(",
        f"    '{_ps_lit(_AUTH_CERT_PATH)}', [string]$null,",
        "    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet -bor",
        "     [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::Exportable))",
        "",
        f"Connect-ExchangeOnline -AppId '{_ps_lit(app_id)}' -Certificate $cert"
        f" -Organization '{_ps_lit(tenant_domain)}' -ShowBanner:$false -ShowProgress:$false",
        "",
        "# 1. Service Principal in EXO registrieren",
        f"$sp = Get-ServicePrincipal | Where-Object {{ $_.AppId -eq '{_ps_lit(app_id)}' }}",
        "if (-not $sp) {",
        f"    $sp = New-ServicePrincipal -AppId '{_ps_lit(app_id)}'"
        f" -ObjectId '{_ps_lit(sp_object_id)}' -DisplayName 'EXO Signature Gateway'",
        "    Write-Host \"Service Principal registriert: $($sp.ObjectId)\"",
        "} else {",
        "    Write-Host \"Service Principal bereits vorhanden: $($sp.ObjectId)\"",
        "}",
        "",
        "# 2. FullAccess NUR auf die aktiven Postfächer (Least Privilege)",
        f"$mailboxes = {ps_text.array(_aktiv)}",
        "$count = 0",
        "$failed = 0",
        "foreach ($m in $mailboxes) {",
        "    try {",
        "        Add-MailboxPermission -Identity $m"
        " -User $sp.ObjectId -AccessRights FullAccess"
        " -AutoMapping $false -ErrorAction Stop | Out-Null",
        "        Write-Host \"+ $m\"",
        "        $count++",
        "    } catch {",
        "        if ($_.Exception.Message -like '*already present*') {",
        "            Write-Host \"= $m (bereits vorhanden)\"",
        "            $count++",
        "        } else {",
        "            Write-Host \"FEHLER $m : $($_.Exception.Message)\"",
        "            $failed++",
        "        }",
        "    }",
        "}",
        "Write-Host \"Fertig: $count aktive Postfächer konfiguriert, $failed Fehler.\"",
        "if ($failed -gt 0) { exit 1 }",
        "Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue",
    ]

    with tempfile.NamedTemporaryFile(suffix=".ps1", mode="w", delete=False) as f:
        f.write("\n".join(ps_lines))
        ps_path = f.name

    try:
        proc = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-File", ps_path],
            capture_output=True, text=True, timeout=180,
        )
        output = ps_text.ausgabe(proc)
        ok = proc.returncode == 0
        if ok:
            settings_store.update({"IMAP_ACCESS_CONFIGURED": True})
            log.info("IMAP access setup succeeded")
        else:
            log.error("IMAP access setup failed rc=%d: %s", proc.returncode, output)
        return {"ok": ok, "output": output}
    except Exception as exc:
        log.error("IMAP access setup error: %s", exc)
        return {"ok": False, "output": str(exc)}
    finally:
        Path(ps_path).unlink(missing_ok=True)


def dg_zeitlimit(basis: int, mitglieder: int) -> int:
    """Zeitgrenze eines Verteilerlisten-Laufs: mindestens `basis`, dazu 2 s je
    Mitglied. Ab vielen Änderungen setzt dg_mitglieder.ps1 die Liste in EINEM
    Aufruf; scheitert der, gleicht es einzeln ab — rund ein Aufruf je Mitglied
    (etwa 1 s), im Modus Graph++ zusätzlich je Mitglied der FullAccess-Grant.
    Eine feste Grenze bräche bei hunderten Postfächern mitten im Abgleich ab."""
    return max(basis, 120 + 2 * mitglieder)


def _regel_erwartet() -> list[str]:
    """Nach der Einrichtung muss es die Signatur-Regel geben. Ohne sie wirkte die Verteilerliste auf nichts, und der
    Abgleich meldete trotzdem Erfolg."""
    return ["-RegelErwartet"] if settings_store.get("EXO_CONNECTOR_CREATED") else []


def _dg_fehlertext(output: str) -> str:
    """Fehlt die Regel, ein Satz für den Betreiber statt der PowerShell-Ausgabe."""
    if "REGEL-FEHLT" not in output:
        return output
    import waechter_regel
    return (f"In Exchange gibt es keine Regel „{waechter_regel.regelname()}“. An Exchange wurde nichts geändert. Hast du den "
            "Gateway-Namen geändert? Dann trag unter Einstellungen → Gateway-Name den früheren wieder ein und speichere hier noch einmal.")


@tenant_schreiben
def run_mailbox_dg_update(app_id: str, tenant_domain: str, members: list[str]) -> dict:
    """
    Create/update 'EXO Signature Gateway - Enabled Mailboxes' DG and
    update the transport rule to route only DG members.
    Returns {"ok": bool, "output": str}.
    """
    # Bypass-Wächter Phase 1: Bei aktivem Regel-Split zwei Wege pflegen (Signatur
    # bypass-fähig, S/MIME wartend). Der Nicht-Split-Pfad darunter bleibt unberührt.
    import regel_split
    if regel_split.split_aktiv():
        cfg = settings_store.get("MAILBOX_CONFIG") or {}
        part = regel_split.partitioniere(cfg)
        return run_rule_split_setup(app_id, tenant_domain, part["signatur"], part["smime"])

    script = Path("/app/scripts/update_mailbox_dg.ps1")
    if not script.exists():
        return {"ok": False, "output": "Das Einrichtungsskript fehlt in dieser Installation. An Exchange wurde nichts geändert. Aktualisiere das Gateway oder starte den Container neu aus dem fertigen Abbild."}
    if not _AUTH_CERT_PATH.exists():
        return {"ok": False, "output": "Auth-Zertifikat nicht gefunden — bitte Einrichtung → Entra App-Registrierung → „Erneut anmelden“ ausführen."}

    gateway_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    import waechter_regel
    cmd = [
        "pwsh", "-NoProfile", "-NonInteractive", "-File", str(script),
        "-AppId", app_id,
        "-Organization", tenant_domain,
        "-CertPath", str(_AUTH_CERT_PATH),
        "-GatewayName", gateway_name,
        "-RuleName", waechter_regel.regelname(),
        "-RuleNameOld", waechter_regel.basis_regelname(),
        *_regel_erwartet(),
    ]
    # Im imap-Modus den IMAP-FullAccess gleich mit aktivieren, damit neu
    # aktivierte Postfächer nicht ohne IMAP-Zugriff bleiben (still durchfallen).
    mode = settings_store.reinject_mode()
    if mode == "graph_plus" and settings_store.get("IMAP_ACCESS_CONFIGURED"):
        cmd.append("-GrantImapFullAccess")

    try:
        # Mitglieder per Datei: ein Argument ist unter Linux auf 128 KiB begrenzt (ps_text.listendatei).
        with ps_text.listendatei(members) as liste:
            if members:
                cmd += ["-MembersFile", liste]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=dg_zeitlimit(180, len(members)))
        output = ps_text.ausgabe(proc)
        if proc.returncode == 0:
            log.info("Mailbox DG update succeeded (%d members)", len(members))
            import waechter_regel
            waechter_regel.regel_umgeschaltet()
            return {"ok": True, "output": output}
        log.error("Mailbox DG update failed rc=%d: %s", proc.returncode, output)
        return {"ok": False, "output": _dg_fehlertext(output)}
    except Exception as exc:
        log.error("Mailbox DG update error: %s", exc)
        return {"ok": False, "output": str(exc)}


@tenant_schreiben
def run_rule_split_setup(app_id: str, tenant_domain: str,
                         sig_members: list[str], smime_members: list[str]) -> dict:
    """Bypass-Wächter Phase 1: pflegt BEIDE Wege via setup_rule_split.ps1
    (Signatur-Weg bypass-fähig, S/MIME-Weg wartend). Erwartet die bereits
    partitionierten Adresslisten (siehe regel_split.partitioniere)."""
    script = Path("/app/scripts/setup_rule_split.ps1")
    if not script.exists():
        return {"ok": False, "output": "setup_rule_split.ps1 nicht gefunden"}
    if not _AUTH_CERT_PATH.exists():
        return {"ok": False, "output": "Auth-Zertifikat nicht gefunden — bitte Einrichtung → Entra App-Registrierung → „Erneut anmelden“ ausführen."}
    gateway_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    loop = settings_store.get("LOOP_HEADER") or "X-Sig-Applied"
    import regel_split
    import waechter_regel
    cmd = [
        "pwsh", "-NoProfile", "-NonInteractive", "-File", str(script),
        "-AppId", app_id, "-Organization", tenant_domain,
        "-CertPath", str(_AUTH_CERT_PATH), "-GatewayName", gateway_name,
        "-LoopHeader", loop,
        "-LoopPattern", _loop_muster(),
        # Regelnamen aus der EINEN Quelle; SigRuleNameOld fuer die Migration.
        "-SigRuleName", regel_split.signatur_regelname(),
        "-SigRuleNameOld", waechter_regel.basis_regelname(),
        "-SmimeRuleName", regel_split.smime_regelname(),
        *_regel_erwartet(),
    ]
    try:
        # Listen per Datei: ein Argument ist unter Linux auf 128 KiB begrenzt (ps_text.listendatei).
        with ps_text.listendatei(sig_members) as sig_datei, ps_text.listendatei(smime_members) as smime_datei:
            if sig_members:
                cmd += ["-SigMembersFile", sig_datei]
            if smime_members:
                cmd += ["-SmimeMembersFile", smime_datei]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=dg_zeitlimit(
                300, len(sig_members) + len(smime_members)))
        output = ps_text.ausgabe(proc)
        if proc.returncode == 0:
            log.info("Rule split ok (sig=%d, smime=%d)", len(sig_members), len(smime_members))
            import waechter_regel
            waechter_regel.regel_umgeschaltet()
            return {"ok": True, "output": output}
        log.error("Rule split failed rc=%d: %s", proc.returncode, output)
        return {"ok": False, "output": _dg_fehlertext(output)}
    except Exception as exc:
        log.error("Rule split error: %s", exc)
        return {"ok": False, "output": str(exc)}


class UmfangUnvollstaendig(RuntimeError):
    """Ein Teil der Postfachliste für die Zugriffsbeschränkung ließ sich nicht ermitteln. Dann wird in Exchange NICHTS
    geändert: Eine verkürzte Liste nähme Postfächer aus der Gruppe, und Exchange sperrte den Zugriff darauf (403)."""


def _app_scope_adressen(streng: bool = True) -> list[str]:
    """Postfächer, auf die das Gateway per Graph/IMAP zugreift — Grundlage der
    ApplicationAccessPolicy-Scope-Gruppe (Least Privilege): **verarbeitete**
    Postfächer (verarbeitung.verarbeitet — schon ab dem Haken „Aktiviert“, damit
    die verzögert wirkende Freigabe beim Einschalten von Signatur/S/MIME steht)
    plus das Notification-Postfach.

    ACME-Poll-Postfächer sind bewusst NICHT gesondert enthalten: ACME-Enrollment
    läuft auf bereits S/MIME-aktiven Postfächern, die damit schon in der aktiven
    Menge sind. (Wer ausnahmsweise vor dem Aktivieren enrollt, muss das Postfach
    zuerst aktiv schalten.)
    """
    adr: set[str] = set()
    for v in (settings_store.get("MAILBOX_CONFIG") or {}).values():
        if verarbeitung.verarbeitet(v):
            a = (v.get("primary") or v.get("email") or "").strip().lower()
            if a:
                adr.add(a)
    notif = (settings_store.get("NOTIFICATION_MAILBOX") or "").strip().lower()
    if notif and "@" in notif:
        adr.add(notif)
    # Probe des Direktversands: Zustellung im internen Postfach nachsehen (direktversand_probe).
    probe = (settings_store.get("DIREKTVERSAND_PROBE_POSTFACH") or "").strip().lower()
    if "@" in probe:
        adr.add(probe)
    # Notbetrieb: Er spiegelt je nach Umfang alle Postfächer, nicht nur die verarbeiteten.
    if settings_store.get("NOTBETRIEB_AKTIV"):
        try:
            import notbetrieb
            adr.update(a.strip().lower() for _k, a in notbetrieb._postfaecher() if "@" in a)
        except Exception as exc:            # noqa: BLE001 — jeder Fehler: Liste wäre zu kurz
            log.warning("App-Scope: Postfächer des Notbetriebs nicht ermittelt: %s", exc)
            if streng:
                raise UmfangUnvollstaendig("Die Postfächer des EXO-Ausfallschutzes ließen sich nicht ermitteln "
                                           f"({str(exc)[:160]}). Die Liste in Exchange bleibt unverändert.") from exc
    # DMARC-Berichte werden aus diesem Postfach gelesen. Nur bei erkanntem
    # POSTFACH — eine Microsoft-365-Gruppe nimmt die Policy nicht an.
    dz = settings_store.get("_DMARC_ZIEL") or {}
    da = (dz.get("adresse") or "").strip().lower() if isinstance(dz, dict) else ""
    if dz.get("art") == "postfach" and da and da == (settings_store.get("DMARC_POSTFACH") or "").strip().lower():
        adr.add(da)
    # Sende-Identitäten: ihre Shared-Mailbox-Adressen brauchen ebenfalls
    # App-Zugriff — Graph `sendMail` „als" die Shared Mailbox scheitert sonst an
    # der ApplicationAccessPolicy (RAOP-403). Lazy importiert (kein Ringschluss).
    try:
        import sende_identitaeten
        for i in sende_identitaeten.liste():
            a = (i.get("adresse") or "").strip().lower()
            if a and "@" in a:
                adr.add(a)
    except Exception as exc:                # noqa: BLE001 — jeder Fehler: Liste wäre zu kurz
        log.warning("App-Scope: Sende-Identitäten nicht ermittelt: %s", exc)
        if streng:
            raise UmfangUnvollstaendig("Die Sende-Identitäten ließen sich nicht ermitteln "
                                       f"({str(exc)[:160]}). Die Liste in Exchange bleibt unverändert.") from exc
    # Exchange führt Gruppenmitglieder unter der Hauptadresse; eingetragen sein kann überall auch ein Alias.
    import exo_mailboxes
    return sorted({exo_mailboxes.hauptadresse(a) for a in adr})


@tenant_schreiben
def run_app_access_policy_sync(app_id: str, tenant_domain: str) -> dict:
    """Pflegt die ApplicationAccessPolicy-Scope-Gruppe anhand der aktuell per
    Graph/IMAP genutzten Postfächer (Least Privilege). Idempotent; No-op, solange
    APP_ACCESS_POLICY_ENABLED nicht gesetzt ist. Best-effort — ein Fehler hier
    darf das Speichern der Postfächer nicht scheitern lassen."""
    if settings_store.get("APP_ACCESS_POLICY_ENABLED") is not True:
        return {"ok": True, "output": "nicht aktiviert — übersprungen"}
    import app_bereich
    try:
        members = _app_scope_adressen()
    except UmfangUnvollstaendig as exc:
        # Kein Skriptlauf: Die Mitglieder in Exchange bleiben, wie sie sind. Der Grund steht im Stand (Karte, Abnahme,
        # Aufgabe); der Takt versucht es nach einer Stunde erneut, und der erste vollständige Lauf gleicht ab.
        log.warning("App-Access-Policy-Sync ausgesetzt: %s", exc)
        app_bereich.merken(False, str(exc), app_bereich.stand().get("soll") or [])
        return {"ok": False, "output": str(exc)}
    return _app_bereich_lauf(app_id, tenant_domain, members)


@tenant_schreiben
def run_app_access_policy_entfernen() -> dict:
    """Die Einschränkung im Tenant aufheben (nur die eigenen Objekte)."""
    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    tenant = settings_store.get("TENANT_DOMAIN") or ""
    if not (app_id and tenant):
        return {"ok": False, "output": "App-ID oder Tenant fehlt"}
    # Beim Aufheben trägt die Liste nichts (das Skript entfernt Regel und Rollen; die Gruppe bleibt für ein erneutes
    # Einschalten stehen und wirkt ohne Regel nicht), sie darf daher unvollständig sein.
    return _app_bereich_lauf(app_id, tenant, _app_scope_adressen(streng=False), entfernen=True)


def _dienstprinzipal_id(app_id: str) -> str:
    """Objekt-ID des Dienstprinzipals der App in Entra. Wirft mit einem Text für den Administrator."""
    import requests
    token = _gc._acquire_token()
    if not token:
        raise RuntimeError("Graph-Token nicht verfügbar. Einrichtung → Entra App-Registrierung prüfen (Auth-Zertifikat).")
    r = requests.get("https://graph.microsoft.com/v1.0/servicePrincipals"
                     f"?$filter=appId eq '{_ps_lit(app_id)}'&$select=id",
                     headers={"Authorization": f"Bearer {token}"}, timeout=15)
    r.raise_for_status()
    treffer = r.json().get("value", [])
    if not treffer:
        raise RuntimeError(f"Kein Entra-Service-Principal für App-ID {app_id} gefunden. App-Registrierung in Azure prüfen.")
    return treffer[0]["id"]


def gruppen_aenderungen(ausgabe: str) -> list[tuple[str, str]]:
    """[(hinzu|weg, Adresse)] aus der Ausgabe von Sync-DgMitglieder (dg_mitglieder.ps1): „[OK] Added: …“ und
    „[OK] Removed: …“, im Einzelweg wie im Sammelaufruf."""
    aus = []
    for zeile in (ausgabe or "").splitlines():
        m = re.search(r"\[OK\] (Added|Removed): (\S+)", zeile)
        if m:
            aus.append(("hinzu" if m.group(1) == "Added" else "weg", m.group(2)))
    return aus


@tenant_schreiben
def _app_bereich_lauf(app_id: str, tenant_domain: str, members: list[str], entfernen: bool = False) -> dict:
    """Skript ausführen und den gemeldeten Zustand merken (app_bereich.merken)."""
    import app_bereich
    script = Path("/app/scripts/setup_app_access_policy.ps1")
    if not script.exists() or not _AUTH_CERT_PATH.exists():
        text = "Skript oder Auth-Zertifikat fehlt"
        app_bereich.merken(False, text, members)
        return {"ok": False, "output": text}
    cmd = [
        "pwsh", "-NoProfile", "-NonInteractive", "-File", str(script),
        "-AppId", app_id, "-Organization", tenant_domain,
        "-CertPath", str(_AUTH_CERT_PATH),
        "-GroupName", app_bereich.gruppe(),
    ] + (["-Entfernen"] if entfernen else [])
    if not entfernen:
        try:
            cmd += ["-AppObjectId", _dienstprinzipal_id(app_id)]
        except Exception as exc:                # noqa: BLE001 — nötig nur, wenn Exchange die App noch nicht kennt
            log.warning("App-Access-Policy: Objekt-ID der App nicht lesbar: %s", exc)
    try:
        # Die Scope-Gruppe wächst mit den aktiven Postfächern — dieselbe Bemessung
        # wie die Verteilerliste (gleicher Abgleich dg_mitglieder.ps1). Liste per Datei.
        with ps_text.listendatei(members) as liste:
            if members and not entfernen:
                cmd += ["-MembersFile", liste]
            proc = subprocess.run(cmd, capture_output=True, text=True,
                                  timeout=dg_zeitlimit(180, len(members)))
        output = ps_text.ausgabe(proc)
        ok = proc.returncode == 0
        app_bereich.merken(ok, output, members)
        (log.info if ok else log.error)(
            "App-Access-Policy-Sync rc=%d (%d Postfächer im Scope)", proc.returncode, len(members))
        for art, adresse in gruppen_aenderungen(output):
            log.info("Zugriffsbeschränkung der App: %s %s Gruppe %s", adresse,
                     "aufgenommen in" if art == "hinzu" else "entfernt aus", app_bereich.gruppe())
        return {"ok": ok, "output": output}
    except Exception as exc:
        log.error("App-Access-Policy-Sync Fehler: %s", exc)
        app_bereich.merken(False, str(exc), members)
        return {"ok": False, "output": str(exc)}


def app_scope_nachziehen() -> dict:
    """run_app_access_policy_sync mit der eigenen App und dem eigenen Tenant —
    für Stellen, die nur „Scope könnte sich geändert haben“ wissen."""
    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    tenant = settings_store.get("TENANT_DOMAIN") or ""
    if not (app_id and tenant):
        return {"ok": False, "output": "App-ID oder Tenant fehlt"}
    return run_app_access_policy_sync(app_id, tenant)


@tenant_schreiben
def run_fetch_bookings_urls(app_id: str, tenant_domain: str, emails: list[str]) -> dict:
    """
    Fetch ExchangeGuid for each mailbox via PS and compute Bookings URLs.
    Returns {"ok": bool, "urls": {email: url}, "output": str}.
    """
    if not _AUTH_CERT_PATH.exists():
        return {"ok": False, "urls": {}, "output": "Auth-Zertifikat nicht gefunden."}
    if not emails:
        return {"ok": False, "urls": {}, "output": "Keine Postfächer konfiguriert."}

    import ps_text
    ps_cmd = f"""
Import-Module ExchangeOnlineManagement
$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    '{_ps_lit(_AUTH_CERT_PATH)}', [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))
Connect-ExchangeOnline -AppId '{_ps_lit(app_id)}' -Certificate $cert -Organization '{_ps_lit(tenant_domain)}' -ShowBanner:$false
$emails = {ps_text.array(emails)}
$results = $emails | ForEach-Object {{
    try {{
        $m = Get-Mailbox -Identity $_ -ErrorAction Stop
        [PSCustomObject]@{{
            email = $m.PrimarySmtpAddress.ToString().ToLower()
            guid  = $m.ExchangeGuid.ToString("N")
        }}
    }} catch {{ $null }}
}} | Where-Object {{ $_ -ne $null }}
$results | ConvertTo-Json -Compress
Disconnect-ExchangeOnline -Confirm:$false
"""
    try:
        # Das Skript enthält alle Adressen: als Datei, nicht als -Command-Argument (Linux: 128 KiB je Argument).
        with ps_text.skriptdatei(ps_cmd) as skript:
            proc = subprocess.run(
                ["pwsh", "-NoProfile", "-NonInteractive", "-File", skript],
                capture_output=True, text=True, timeout=120,
            )
        output = ps_text.ausgabe(proc)
        if proc.returncode != 0:
            return {"ok": False, "urls": {}, "output": output}

        import json as _json, re as _re
        json_match = _re.search(r'(\[.*\]|\{.*\})', proc.stdout, _re.DOTALL)
        if not json_match:
            return {"ok": False, "urls": {}, "output": f"Keine JSON-Ausgabe.\n{output}"}
        raw = _json.loads(json_match.group(1))
        if isinstance(raw, dict):
            raw = [raw]
        urls = {}
        for item in raw:
            email = item.get("email", "")
            guid = item.get("guid", "")
            if email and guid:
                domain = email.split("@", 1)[1] if "@" in email else tenant_domain
                urls[email] = f"https://outlook.office.com/bookwithme/user/{guid}@{domain}?anonymous&ep=signature"
        return {"ok": True, "urls": urls, "output": output}
    except Exception as exc:
        return {"ok": False, "urls": {}, "output": str(exc)}


def _dg_suche(gateway_name: str) -> list[str]:
    """Womit die Benachrichtigungsgruppe gesucht wird: gemerkte Kennung, dann die gemerkte Adresse, zuletzt der Name.
    Nach einer Umbenennung in Exchange träfe der Name nicht mehr, und der Aufrufer legte eine zweite Gruppe an."""
    import adress_abgleich
    suche = [adress_abgleich.kennungen().get("gruppe") or "", settings_store.get("NOTIFICATION_DG_EMAIL") or "",
             meldeadressen.objektname(meldeadressen.vorschlag("gruppe", gateway_name)["name"]), f"{gateway_name} - Notification recipients"]
    return [x for x in suche if x]


@tenant_schreiben
def run_notification_dg_lesen() -> dict:
    """Heutige Adresse und Kennung der Benachrichtigungsgruppe, nur lesend: {ok, email, guid, output}."""
    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    org = settings_store.get("TENANT_DOMAIN") or ""
    if not (_AUTH_CERT_PATH.exists() and app_id and org):
        return {"ok": False, "output": "Exchange-Zugang nicht eingerichtet"}
    suche = _dg_suche(settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway")
    ps_script = f"""
$ErrorActionPreference = 'Stop'
$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    '{_ps_lit(_AUTH_CERT_PATH)}', [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))
Connect-ExchangeOnline -AppId '{_ps_lit(app_id)}' -Certificate $cert -Organization '{_ps_lit(org)}' -ShowBanner:$false -ShowProgress:$false
$dg = $null
foreach ($k in {ps_text.array(suche)}) {{
    $dg = Get-DistributionGroup -Identity $k -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($dg) {{ break }}
}}
Write-Output (@{{ok=[bool]$dg; email=$(if ($dg) {{ "$($dg.PrimarySmtpAddress)" }} else {{ '' }}); guid=$(if ($dg) {{ "$($dg.Guid)" }} else {{ '' }})}} | ConvertTo-Json -Compress)
Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
"""
    try:
        with ps_text.skriptdatei(ps_script) as skript:
            proc = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", skript],
                                  capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "output": str(exc)}
    import json as _json
    for zeile in (proc.stdout or "").splitlines():
        if zeile.strip().startswith("{"):
            try:
                return {**_json.loads(zeile), "output": ps_text.ausgabe(proc)}
            except ValueError:
                break
    return {"ok": False, "output": ps_text.ausgabe(proc)}


@tenant_schreiben
def run_notification_dg_update(members: list[str], accept_external: bool = False,
                               name: str = "", adresse: str = "") -> dict:
    """
    Create/update the DG for the gateway's admins and synchronise the given member list. `name` and `adresse` only
    count when the group does not exist yet (meldeadressen); an existing group keeps both.

    accept_external controls RequireSenderAuthenticationEnabled. Exchange
    defaults it to $true, which silently rejects mail from outside the tenant
    with 550 5.7.133 SenderNotAuthenticatedForGroup — the sender sees no error,
    the group simply never receives anything. Any DG used as a target for an
    external service (licence hub, ACS, monitoring) needs this off.

    The value is written on every run, not only at creation, so unticking the
    box restores the restriction.
    Returns {"ok": bool, "email": str, "output": str}.
    """
    if not _AUTH_CERT_PATH.exists():
        return {"ok": False, "email": "", "output": "Auth-Zertifikat nicht gefunden"}
    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    org = settings_store.get("TENANT_DOMAIN") or ""
    if not app_id or not org:
        return {"ok": False, "email": "", "output": "CLIENT_ID oder TENANT_DOMAIN nicht konfiguriert"}

    cert = str(_AUTH_CERT_PATH)
    # Mitglieder per Datei (ps_text.listendatei), nie im Skripttext: Skript und Argument sind unter Linux
    # auf 128 KiB je Argument begrenzt.
    gateway_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    neu = meldeadressen.pruefen("gruppe", gateway_name, name, adresse)
    if neu["fehler"]:
        return {"ok": False, "email": "", "output": neu["fehler"]}
    # Literal, kein Wert aus dem Formular — nichts Einschleusbares im Skript
    require_auth = "$false" if accept_external else "$true"
    suche = _dg_suche(gateway_name)

    ps_script = f"""param([string]$membersFile = '')
$ErrorActionPreference = 'Stop'
$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    '{_ps_lit(cert)}', [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))
Connect-ExchangeOnline -AppId '{_ps_lit(app_id)}' -Certificate $cert -Organization '{_ps_lit(org)}' -ShowBanner:$false -ShowProgress:$false
$dgName = '{_ps_lit(meldeadressen.objektname(neu["name"]))}'
$dgAlias = '{_ps_lit(neu["alias"])}'
$dg = $null
foreach ($k in {ps_text.array(suche)}) {{
    $dg = Get-DistributionGroup -Identity $k -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($dg) {{ break }}
}}
if (-not $dg) {{
    $belegt = Get-Recipient -Identity '{_ps_lit(neu["smtp"] or neu["alias"])}' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($belegt) {{
        # Steht schon jemand anderem zu, etwa einem zweiten Gateway im selben Tenant: nichts anlegen.
        Write-Output (@{{ok=$false; belegt="$($belegt.DisplayName) "}} | ConvertTo-Json -Compress)
        Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
        exit 0
    }}
    $adresse = @{{}}
    if ('{_ps_lit(neu["smtp"])}') {{ $adresse.PrimarySmtpAddress = '{_ps_lit(neu["smtp"])}' }}
    $dg = New-DistributionGroup -Name $dgName -DisplayName '{_ps_lit(neu["name"])}' -Alias $dgAlias @adresse -Type Distribution -MemberJoinRestriction Closed -MemberDepartRestriction Closed -ErrorAction Stop
}}
$dgId = "$($dg.Guid)"
Set-DistributionGroup -Identity $dgId -RequireSenderAuthenticationEnabled {require_auth} -HiddenFromAddressListsEnabled $true -ErrorAction Stop
$desired = @()
if ($membersFile) {{
    $desired = @(Get-Content -LiteralPath $membersFile -Encoding UTF8 | ForEach-Object {{ $_.Trim() }} | Where-Object {{ $_ -ne '' }})
}}
. '{_ps_lit(Path(__file__).parent / "scripts" / "dg_mitglieder.ps1")}'
$sync = Sync-DgMitglieder -Identity $dgId -Soll $desired
$email = if ($dg.PrimarySmtpAddress) {{ "$($dg.PrimarySmtpAddress)" }} else {{ '' }}
Write-Output (@{{ok=$true; email=$email; guid=$dgId; fehler=$sync.Fehler}} | ConvertTo-Json -Compress)
Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
"""
    try:
        with ps_text.listendatei(members) as liste, ps_text.skriptdatei(ps_script) as skript:
            cmd = ["pwsh", "-NoProfile", "-NonInteractive", "-File", skript]
            if members:
                cmd += ["-membersFile", liste]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=dg_zeitlimit(180, len(members)))
        output = ps_text.ausgabe(proc)
        import json as _json
        for line in proc.stdout.strip().splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    result = _json.loads(line)
                    if result.get("ok"):
                        log.info("Notification DG updated with %d members, email=%s", len(members), result.get("email"))
                        import adress_abgleich
                        adress_abgleich.merke_gruppe(str(result.get("guid") or ""))
                        return {"ok": True, "email": result.get("email", ""), "output": output,
                                "fehler": int(result.get("fehler") or 0)}
                    if result.get("belegt"):
                        return {"ok": False, "email": "", "output": _belegt_text(neu, result["belegt"])}
                except Exception:
                    pass
        log.error("Notification DG update failed rc=%d: %s", proc.returncode, output)
        return {"ok": False, "email": "", "output": output}
    except Exception as exc:
        log.error("Notification DG update error: %s", exc)
        return {"ok": False, "email": "", "output": str(exc)}


def _belegt_text(neu: dict, wer: str) -> str:
    return (f"Die Adresse „{neu['smtp'] or neu['alias']}“ gibt es in Exchange schon" + (f" („{wer.strip()}“)" if wer.strip() else "")
            + ". Es wurde nichts angelegt. Trag eine andere Adresse ein.")


@tenant_schreiben
def run_benachrichtigung_anzeigenamen(alt: str) -> dict:
    """Nach einer Änderung des Gateway-Namens den Anzeigenamen von Gruppe und Absenderpostfach nachziehen: {ok, geaendert, output}.
    Nur, wer noch den Vorschlag zum alten Namen trägt; ein selbst gewählter Name bleibt. Adressen ändern sich nie."""
    import adress_abgleich
    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    org = settings_store.get("TENANT_DOMAIN") or ""
    if not (_AUTH_CERT_PATH.exists() and app_id and org):
        return {"ok": True, "geaendert": 0, "output": ""}
    neu = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    kennung = adress_abgleich.kennungen()
    gruppe, postfach = kennung.get("gruppe") or "", kennung.get("eigenes_postfach") or ""
    if alt == neu or not (gruppe or postfach):
        return {"ok": True, "geaendert": 0, "output": ""}
    namen = {(art, g): meldeadressen.vorschlag(art, g)["name"] for art in ("gruppe", "postfach") for g in (alt, neu)}
    ps_script = f"""
$ErrorActionPreference = 'Stop'
$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    '{_ps_lit(_AUTH_CERT_PATH)}', [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))
Connect-ExchangeOnline -AppId '{_ps_lit(app_id)}' -Certificate $cert -Organization '{_ps_lit(org)}' -ShowBanner:$false -ShowProgress:$false
$n = 0
$gruppe = '{_ps_lit(gruppe)}'; $postfach = '{_ps_lit(postfach)}'
if ($gruppe) {{
    $o = Get-DistributionGroup -Identity $gruppe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($o -and $o.DisplayName -eq '{_ps_lit(namen["gruppe", alt])}') {{
        Set-DistributionGroup -Identity $gruppe -DisplayName '{_ps_lit(namen["gruppe", neu])}' -ErrorAction Stop; $n++
    }}
}}
if ($postfach) {{
    $o = Get-Mailbox -Identity $postfach -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($o -and $o.DisplayName -eq '{_ps_lit(namen["postfach", alt])}') {{
        Set-Mailbox -Identity $postfach -DisplayName '{_ps_lit(namen["postfach", neu])}' -ErrorAction Stop; $n++
    }}
}}
Write-Output (@{{ok=$true; geaendert=$n}} | ConvertTo-Json -Compress)
Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
"""
    try:
        with ps_text.skriptdatei(ps_script) as skript:
            proc = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", skript],
                                  capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "geaendert": 0, "output": str(exc)}
    import json as _json
    for zeile in (proc.stdout or "").splitlines():
        if zeile.strip().startswith("{"):
            try:
                return {**_json.loads(zeile), "output": ps_text.ausgabe(proc)}
            except ValueError:
                break
    log.error("Anzeigenamen nicht geändert rc=%d: %s", proc.returncode, ps_text.ausgabe(proc))
    return {"ok": False, "geaendert": 0, "output": ps_text.ausgabe(proc)}


@tenant_schreiben
def run_create_notification_mailbox(name: str = "", adresse: str = "") -> dict:
    """
    Create the shared mailbox the gateway sends its messages from, if it does not exist yet (idempotent). Name and
    address: meldeadressen; both only count when the mailbox is created.
    """
    if not _AUTH_CERT_PATH.exists():
        return {"ok": False, "email": "", "output": "Auth-Zertifikat nicht gefunden"}
    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    org = settings_store.get("TENANT_DOMAIN") or ""
    if not app_id or not org:
        return {"ok": False, "email": "", "output": "CLIENT_ID oder TENANT_DOMAIN nicht konfiguriert"}

    cert = str(_AUTH_CERT_PATH)
    gateway_name = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    neu = meldeadressen.pruefen("postfach", gateway_name, name, adresse)
    if neu["fehler"]:
        return {"ok": False, "email": "", "output": neu["fehler"]}
    alias = "".join(ch for ch in gateway_name if ch.isalnum()) + "-Notification"        # so hieß es bis 1.20.0-beta.3
    # Schon angelegt, in Exchange inzwischen umbenannt? Dann dieses Postfach, kein zweites. Die eingetragene Adresse
    # zählt nur, wenn sie zu diesem Postfach gehört, sonst wäre ein bewusst gewähltes anderes gemeint.
    import adress_abgleich
    eingetragen = (settings_store.get("NOTIFICATION_MAILBOX") or "").strip()
    suche = [k for k in (adress_abgleich.kennungen().get("eigenes_postfach") or "", alias,
                         eingetragen if eingetragen.lower().startswith(alias.lower() + "@") else "") if k]

    ps_script = f"""
$ErrorActionPreference = 'Stop'
$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    '{_ps_lit(cert)}', [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))
Connect-ExchangeOnline -AppId '{_ps_lit(app_id)}' -Certificate $cert -Organization '{_ps_lit(org)}' -ShowBanner:$false -ShowProgress:$false
$mbx = $null
foreach ($k in {ps_text.array(suche)}) {{
    $mbx = Get-Mailbox -Identity $k -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($mbx) {{ break }}
}}
if (-not $mbx) {{
    $belegt = Get-Recipient -Identity '{_ps_lit(neu["smtp"] or neu["alias"])}' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($belegt) {{
        # Steht schon jemand anderem zu, etwa einem zweiten Gateway im selben Tenant: nichts anlegen.
        Write-Output (@{{ok=$false; belegt="$($belegt.DisplayName) "}} | ConvertTo-Json -Compress)
        Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
        exit 0
    }}
    $adresse = @{{}}
    if ('{_ps_lit(neu["smtp"])}') {{ $adresse.PrimarySmtpAddress = '{_ps_lit(neu["smtp"])}' }}
    $mbx = New-Mailbox -Shared -Name '{_ps_lit(meldeadressen.objektname(neu["name"]))}' -DisplayName '{_ps_lit(neu["name"])}' -Alias '{_ps_lit(neu["alias"])}' @adresse -ErrorAction Stop
}}
# Aus den Adresslisten ausblenden: ein reines Betriebs-Postfach, im Adressbuch irrelevant.
Set-Mailbox -Identity "$($mbx.Guid)" -HiddenFromAddressListsEnabled $true -ErrorAction SilentlyContinue
$email = if ($mbx.PrimarySmtpAddress) {{ "$($mbx.PrimarySmtpAddress)" }} else {{ '' }}
Write-Output (@{{ok=$true; email=$email; guid="$($mbx.Guid)"}} | ConvertTo-Json -Compress)
Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
"""
    try:
        with ps_text.skriptdatei(ps_script) as skript:
            proc = subprocess.run(
                ["pwsh", "-NoProfile", "-NonInteractive", "-File", skript],
                capture_output=True, text=True, timeout=120,
            )
        output = ps_text.ausgabe(proc)
        import json as _json
        for line in proc.stdout.strip().splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    result = _json.loads(line)
                    if result.get("ok"):
                        log.info("Notification-Shared-Mailbox angelegt/vorhanden: %s", result.get("email"))
                        adress_abgleich.merke_eigenes_postfach(str(result.get("guid") or ""))
                        return {"ok": True, "email": result.get("email", ""), "output": output}
                    if result.get("belegt"):
                        return {"ok": False, "email": "", "output": _belegt_text(neu, result["belegt"])}
                except Exception:
                    pass
        log.error("Notification-Shared-Mailbox-Anlage fehlgeschlagen rc=%d: %s", proc.returncode, output)
        return {"ok": False, "email": "", "output": output}
    except Exception as exc:
        log.error("Notification-Shared-Mailbox-Anlage Fehler: %s", exc)
        return {"ok": False, "email": "", "output": str(exc)}


def _ps_lit(wert: str) -> str:
    """Einen Wert für ein PowerShell-Single-Quote-Literal absichern — siehe
    `ps_text.lit`, der einzige Weg (`tests/test_ps_text.py`)."""
    import ps_text
    return ps_text.lit(wert)


@tenant_schreiben
def run_create_shared_mailbox(alias: str, display_name: str,
                              primary_smtp: str) -> dict:
    """Legt (idempotent) eine unlizenzierte Shared Mailbox für eine Sende-Identität an.

    Verallgemeinerung von `run_create_notification_mailbox`: hier wird die
    Primäradresse EXPLIZIT gesetzt (`-PrimarySmtpAddress`), weil die Default-Domäne
    eines Tenants i.d.R. `*.onmicrosoft.com` ist und `login@domäne` aus einer
    autoritativen Domäne kommen soll — sich EXO die Adresse also nicht selbst
    ausdenken darf.

    Idempotent über `Get-Mailbox` auf die Primäradresse: existiert das Postfach
    schon (auch als reguläres Postfach der Adresse), wird nichts angelegt und
    `created=False` gemeldet. Gibt `{ok, email, created, output}` zurück.
    """
    if not _AUTH_CERT_PATH.exists():
        return {"ok": False, "email": "", "created": False,
                "output": "Auth-Zertifikat nicht gefunden"}
    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    org = settings_store.get("TENANT_DOMAIN") or ""
    if not app_id or not org:
        return {"ok": False, "email": "", "created": False,
                "output": "CLIENT_ID oder TENANT_DOMAIN nicht konfiguriert"}
    if not primary_smtp or "@" not in primary_smtp:
        return {"ok": False, "email": "", "created": False,
                "output": "Keine gültige Primäradresse übergeben"}

    cert = str(_AUTH_CERT_PATH)
    alias_l = alias
    display_l = display_name or alias
    primary_l = primary_smtp

    ps_script = f"""
$ErrorActionPreference = 'Stop'
$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    '{_ps_lit(cert)}', [string]$null,
    ([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet))
Connect-ExchangeOnline -AppId '{_ps_lit(app_id)}' -Certificate $cert -Organization '{_ps_lit(org)}' -ShowBanner:$false -ShowProgress:$false
$mbx = Get-Mailbox -Identity '{_ps_lit(primary_l)}' -ErrorAction SilentlyContinue
$created = $false
if (-not $mbx) {{
    $mbx = New-Mailbox -Shared -Name '{_ps_lit(alias_l)}' -DisplayName '{_ps_lit(display_l)}' -Alias '{_ps_lit(alias_l)}' -PrimarySmtpAddress '{_ps_lit(primary_l)}' -ErrorAction Stop
    $created = $true
}}
# Aus den Adresslisten ausblenden: eine Sende-Identität ist ein Betriebs-Postfach,
# im Adressbuch irrelevant (Antworten laufen über die From-Adresse, nicht die GAL).
Set-Mailbox -Identity '{_ps_lit(primary_l)}' -HiddenFromAddressListsEnabled $true -ErrorAction SilentlyContinue
$email = if ($mbx.PrimarySmtpAddress) {{ $mbx.PrimarySmtpAddress }} else {{ '' }}
Write-Output (@{{ok=$true; email="$email"; created=$created}} | ConvertTo-Json -Compress)
Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue
"""
    try:
        with ps_text.skriptdatei(ps_script) as skript:
            proc = subprocess.run(
                ["pwsh", "-NoProfile", "-NonInteractive", "-File", skript],
                capture_output=True, text=True, timeout=120,
            )
        output = ps_text.ausgabe(proc)
        import json as _json
        for line in proc.stdout.strip().splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    result = _json.loads(line)
                    if result.get("ok"):
                        log.info("Shared Mailbox %s: %s (created=%s)",
                                 primary_smtp, result.get("email"), result.get("created"))
                        return {"ok": True, "email": result.get("email", ""),
                                "created": bool(result.get("created")), "output": output}
                except Exception:
                    pass
        log.error("Shared-Mailbox-Anlage %s fehlgeschlagen rc=%d: %s",
                  primary_smtp, proc.returncode, output)
        return {"ok": False, "email": "", "created": False, "output": output}
    except Exception as exc:
        log.error("Shared-Mailbox-Anlage %s Fehler: %s", primary_smtp, exc)
        return {"ok": False, "email": "", "created": False, "output": str(exc)}


# ── EXO state verification ────────────────────────────────────────────────────

def _run_verify_ps(body: str) -> dict:
    """Connect to EXO, run a short PS body that emits one JSON line, return it."""
    import json as _json
    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    org = settings_store.get("TENANT_DOMAIN") or ""
    if not app_id or not org:
        return {"ok": False, "error": "CLIENT_ID oder TENANT_DOMAIN nicht konfiguriert"}
    if not _AUTH_CERT_PATH.exists():
        return {"ok": False, "error": "Auth-Zertifikat nicht gefunden"}
    cert = str(_AUTH_CERT_PATH)
    connect = (
        "$ErrorActionPreference = 'SilentlyContinue'\n"
        "$cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new("
        f"'{_ps_lit(cert)}', [string]$null, "
        "([System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet -bor "
        "[System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::Exportable))\n"
        f"Connect-ExchangeOnline -AppId '{_ps_lit(app_id)}' -Certificate $cert -Organization '{_ps_lit(org)}'"
        " -ShowBanner:$false -ShowProgress:$false\n"
    )
    full = connect + body + "\nDisconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue"
    try:
        with ps_text.skriptdatei(full) as skript:
            proc = subprocess.run(
                ["pwsh", "-NoProfile", "-NonInteractive", "-File", skript],
                capture_output=True, text=True, timeout=60,
            )
        for line in proc.stdout.strip().splitlines():
            line = line.strip()
            if line.startswith("{"):
                return _json.loads(line)
        return {"ok": False, "error": (proc.stderr or proc.stdout)[:300]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


_domaenen_cache: dict | None = None
_DOMAENEN_DATEI = Path(config.DATA_DIR) / "accepted_domains.json"


def _domaenen_von_platte() -> dict | None:
    """Zuletzt erfolgreich abgerufene Domänenliste von der Platte (oder None)."""
    try:
        if _DOMAENEN_DATEI.exists():
            import json as _json
            d = _json.loads(_DOMAENEN_DATEI.read_text("utf-8"))
            if d.get("domaenen"):
                return {"ok": True, "domaenen": [str(x) for x in d["domaenen"]],
                        "default_exo": d.get("default_exo", "")}
    except Exception:                       # noqa: BLE001
        pass
    return None


def list_accepted_domains(refresh: bool = False) -> dict:
    """Akzeptierte Domänen des Tenants, die ein Postfach tragen können.

    `Authoritative` UND `InternalRelay`: In einem geteilten Namensraum ist EXO bei
    InternalRelay nur EINER der Zustellwege (unbekannte Empfänger werden relayed),
    ein normales EXO-Postfach mit Primäradresse dort ist aber völlig gängig — nur
    `Authoritative` wäre zu eng. `ExternalRelay` (EXO trägt
    dort gar kein Postfach) bleibt aussen vor. Zusätzlich die EXO-Default-Domäne
    (i.d.R. `*.onmicrosoft.com`) als Information; die Vorauswahl im UI ist NICHT
    diese, sondern eine bewusst gewählte (Route/Einstellung).

    ⚠️ Der EXO-Abruf dauert ~30–60 s. Deshalb ZWEI Cache-Ebenen: prozessweit im
    Speicher UND auf der Platte (`accepted_domains.json`) — letztere überlebt
    Neustarts/Rebuilds, sodass nur der allererste Abruf je Installation langsam ist.
    Ohne `refresh` wird gar nicht erst EXO gefragt, solange ein Cache existiert.
    `refresh=True` erzwingt einen frischen Abruf und schreibt beide Ebenen fort;
    schlägt der frische Abruf fehl, bleibt der letzte gute Stand erhalten.
    Rückgabe: `{ok, domaenen: [..], default_exo: str}`.
    """
    global _domaenen_cache
    if not refresh:
        if _domaenen_cache is not None:
            return _domaenen_cache
        platte = _domaenen_von_platte()
        if platte is not None:
            _domaenen_cache = platte
            return platte
    body = (
        "$doms = Get-AcceptedDomain | Where-Object { $_.DomainType -eq 'Authoritative' "
        "-or $_.DomainType -eq 'InternalRelay' } | Select-Object -ExpandProperty DomainName\n"
        "$def  = Get-AcceptedDomain | Where-Object { $_.Default -eq $true } "
        "| Select-Object -ExpandProperty DomainName -First 1\n"
        "Write-Output (@{ok=$true; domaenen=@($doms); default_exo=\"$def\"} | ConvertTo-Json -Compress)\n"
    )
    res = _run_verify_ps(body)
    doms = res.get("domaenen") or []
    if isinstance(doms, str):            # ConvertTo-Json kann ein Ein-Element-Array skalar liefern
        doms = [doms]
    # Leer = der Abruf scheiterte in Exchange (jeder Tenant hat mindestens eine Domäne): nie über den guten Stand.
    if res.get("ok") and doms:
        ergebnis = {"ok": True, "domaenen": [str(d) for d in doms],
                    "default_exo": res.get("default_exo", "")}
        _domaenen_cache = ergebnis
        try:
            import json as _json
            _DOMAENEN_DATEI.write_text(_json.dumps(ergebnis), "utf-8")
        except Exception:                   # noqa: BLE001 — Cache ist best-effort
            pass
        return ergebnis
    # Frischer Abruf gescheitert → letzter guter Stand (Speicher, dann Platte).
    if _domaenen_cache is not None:
        return _domaenen_cache
    platte = _domaenen_von_platte()
    if platte is not None:
        _domaenen_cache = platte
        return platte
    return {"ok": False, "domaenen": [], "default_exo": "",
            "error": res.get("error", "Domänen nicht abrufbar")}


def verify_connector(smtp_mode: bool = False) -> dict:
    """Check EXO connectors and transport rule. Inbound Connector only required in SMTP mode."""
    import waechter_regel
    gw = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    # Regelname aus der EINEN Quelle; auch der frühere Name gilt (vor der Migration),
    # damit die Prüfung während der Umstellung nicht fälschlich fehlschlägt.
    rule_ident = waechter_regel.regelname()
    rule_old = waechter_regel.basis_regelname()
    if smtp_mode:
        ps = (
            f"$out  = $null -ne (Get-OutboundConnector -Identity '{_ps_lit(gw)} - Outbound' -ErrorAction SilentlyContinue)\n"
            f"$in   = $null -ne (Get-InboundConnector  -Identity '{_ps_lit(gw)} - Inbound'  -ErrorAction SilentlyContinue)\n"
            f"$rule = ($null -ne (Get-TransportRule -Identity '{_ps_lit(rule_ident)}' -ErrorAction SilentlyContinue)) -or ($null -ne (Get-TransportRule -Identity '{_ps_lit(rule_old)}' -ErrorAction SilentlyContinue))\n"
            'Write-Output (@{ok=$out -and $in -and $rule; outbound=$out; inbound=$in; rule=$rule} | ConvertTo-Json -Compress)\n'
        )
    else:
        ps = (
            f"$out  = $null -ne (Get-OutboundConnector -Identity '{_ps_lit(gw)} - Outbound' -ErrorAction SilentlyContinue)\n"
            f"$in   = $null -ne (Get-InboundConnector  -Identity '{_ps_lit(gw)} - Inbound'  -ErrorAction SilentlyContinue)\n"
            f"$rule = ($null -ne (Get-TransportRule -Identity '{_ps_lit(rule_ident)}' -ErrorAction SilentlyContinue)) -or ($null -ne (Get-TransportRule -Identity '{_ps_lit(rule_old)}' -ErrorAction SilentlyContinue))\n"
            'Write-Output (@{ok=$out -and $rule; outbound=$out; inbound=$in; rule=$rule} | ConvertTo-Json -Compress)\n'
        )
    return _run_verify_ps(ps)


def verify_imap() -> dict:
    """Check that the Gateway app is registered as an EXO ServicePrincipal."""
    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    body = (
        f"$sp   = Get-ServicePrincipal -AppId '{_ps_lit(app_id)}' -ErrorAction SilentlyContinue\n"
        '$ok   = $null -ne $sp\n'
        '$name = if ($sp) { $sp.DisplayName } else { "" }\n'
        'Write-Output (@{ok=$ok; displayName=$name} | ConvertTo-Json -Compress)\n'
    )
    return _run_verify_ps(body)


def verify_smime_rules() -> dict:
    """Check that both S/MIME inbound transport rules exist."""
    gw = settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"
    return _run_verify_ps(
        f"$signed = $null -ne (Get-TransportRule -Identity '{_ps_lit(gw)} - SMIME Signed Inbound'    -ErrorAction SilentlyContinue)\n"
        f"$enc    = $null -ne (Get-TransportRule -Identity '{_ps_lit(gw)} - SMIME Encrypted Inbound' -ErrorAction SilentlyContinue)\n"
        'Write-Output (@{ok=$signed -and $enc; signed=$signed; encrypted=$enc} | ConvertTo-Json -Compress)\n'
    )


# ── Remote Domain: castle.cloud ───────────────────────────────────────────────

@tenant_schreiben
def configure_remote_domain_castle() -> dict:
    """Create (if missing) and configure the Remote Domain for castle.cloud.

    Sets ByteEncoderTypeFor7BitCharsets=Use7Bit to prevent Exchange from
    changing Content-Transfer-Encoding 7bit → quoted-printable for ACME mails.
    """
    body = (
        'if (-not (Get-RemoteDomain -Identity "Castle ACME" -ErrorAction SilentlyContinue)) {\n'
        '    New-RemoteDomain -Name "Castle ACME" -DomainName "castle.cloud" | Out-Null\n'
        '    Write-Host "Created"\n'
        '} else { Write-Host "Exists" }\n'
        'Set-RemoteDomain -Identity "Castle ACME" '
        '-ContentType MimeText '
        '-CharacterSet us-ascii '
        '-NonMimeCharacterSet us-ascii '
        '-TNEFEnabled $false '
        '-LineWrapSize Unlimited '
        '-ByteEncoderTypeFor7BitCharsets Use7Bit\n'
        '$d = Get-RemoteDomain -Identity "Castle ACME"\n'
        'Write-Output (@{'
        'ok=$true; '
        'ContentType=[string]$d.ContentType; '
        'CharacterSet=$d.CharacterSet; '
        'TNEFEnabled=[bool]$d.TNEFEnabled; '
        'LineWrapSize=[string]$d.LineWrapSize; '
        'ByteEncoderTypeFor7BitCharsets=[string]$d.ByteEncoderTypeFor7BitCharsets'
        '} | ConvertTo-Json -Compress)\n'
    )
    return _run_verify_ps(body)


def get_remote_domain_castle() -> dict:
    """Read current Remote Domain settings for castle.cloud."""
    body = (
        '$d = Get-RemoteDomain -Identity "Castle ACME" -ErrorAction SilentlyContinue\n'
        'if ($null -eq $d) { Write-Output \'{"ok":false,"error":"not_found"}\'; exit }\n'
        'Write-Output (@{'
        'ok=$true; '
        'ContentType=[string]$d.ContentType; '
        'CharacterSet=$d.CharacterSet; '
        'TNEFEnabled=[bool]$d.TNEFEnabled; '
        'LineWrapSize=[string]$d.LineWrapSize; '
        'ByteEncoderTypeFor7BitCharsets=[string]$d.ByteEncoderTypeFor7BitCharsets'
        '} | ConvertTo-Json -Compress)\n'
    )
    return _run_verify_ps(body)


@tenant_schreiben
def remove_remote_domain_castle() -> dict:
    """Delete the castle.cloud Remote Domain entry."""
    body = (
        'if (Get-RemoteDomain -Identity "Castle ACME" -ErrorAction SilentlyContinue) {\n'
        '    Remove-RemoteDomain -Identity "Castle ACME" -Confirm:$false\n'
        '    Write-Output \'{"ok":true,"removed":true}\'\n'
        '} else { Write-Output \'{"ok":true,"removed":false}\' }\n'
    )
    return _run_verify_ps(body)
