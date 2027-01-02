"""
Client for the EXO Signature Hub (the provider's service backend).

Registers this gateway with the hub, stores the issued API key, and routes
support/diagnostic bundles to the hub's upload endpoint.

Hub endpoints used:
  POST {base}/api/register          {email,name,want} → status pending
  GET  {base}/api/support/me        (X-API-Key)       → quota/enabled status
  POST {base}/api/support/upload    (X-API-Key, multipart file=…)
"""
import asyncio
import html
import http
import json
import logging
import re
import secrets

import httpx

import settings_store
import support_upload  # reuse build_bundle (bundle contents unchanged)

log = logging.getLogger(__name__)


_UNSICHER_GEMELDET: set[str] = set()


def legal_consent_beleg() -> dict:
    import legal_consent
    return legal_consent.avv_beleg() or {}


def _base() -> str:
    """Hub-Adresse — NUR https. Jeder Aufruf trägt den API-Schlüssel im Kopf,
    das Diagnosepaket enthält Protokolle; beides darf nicht im Klartext gehen
    (AVV Ziffer 6.1). Eine gespeicherte http-Adresse aus älteren Fassungen gilt
    als nicht eingerichtet, statt still unverschlüsselt zu senden."""
    url = (settings_store.get("HUB_BASE_URL") or "").strip().rstrip("/")
    if url and not url.lower().startswith("https://"):
        if url not in _UNSICHER_GEMELDET:
            _UNSICHER_GEMELDET.add(url)
            log.warning("Hub-Adresse %r ist nicht https — Hub-Verbindung ausgesetzt. "
                        "Einstellungen → Hub: Adresse mit https:// eintragen.", url)
        return ""
    return url


def _key() -> str:
    return (settings_store.get("HUB_API_KEY") or "").strip()


def _gateway_headers(key: str | None = None) -> dict:
    """Auth + identify this gateway to the hub (X-Gateway-*), so the hub can show
    which gateway(s) sit behind a customer. Multiple gateways per customer are OK."""
    gid = (settings_store.get("GATEWAY_ID") or "").strip()
    if not gid:
        import uuid
        gid = uuid.uuid4().hex
        settings_store.update({"GATEWAY_ID": gid})
    import socket
    host = (settings_store.get("PUBLIC_HOSTNAME") or "").strip() or socket.gethostname()
    ver = ""
    try:
        import config as _cfg
        ver = str(getattr(_cfg, "VERSION", "") or "")
    except Exception:
        ver = ""
    if not ver:
        try:
            from pathlib import Path
            ver = Path("/app/VERSION").read_text().strip()
        except Exception:
            ver = ""
    return {"X-API-Key": key or _key(), "X-Gateway-Id": gid,
            "X-Gateway-Host": host, "X-Gateway-Version": ver}


def is_configured() -> bool:
    return bool(_base())


def is_registered() -> bool:
    return bool(_base() and _key())


# ── Cert capability — SAME account/key as support (unified registration) ──────
# Cert is a paid capability on the one hub account; it reuses HUB_BASE_URL /
# HUB_API_KEY. Enabling + billing + terms are handled per-account at the hub.

def _cert_base() -> str:
    return _base()


def _cert_key() -> str:
    return _key()


def cert_is_configured() -> bool:
    return is_configured()


def cert_is_registered() -> bool:
    return is_registered()


async def register() -> dict:
    """Start the self-service connection: send a claim token so the gateway can
    later pull the issued API key (after the operator confirms via email).
    Consent receipts for hub_connect documents are bundled in the payload so the
    hub can persist them as the authoritative acceptance record."""
    import legal_consent
    base = _base()
    email = (settings_store.get("HUB_CUSTOMER_EMAIL") or "").strip().lower()
    name = (settings_store.get("HUB_CUSTOMER_NAME") or "").strip()
    company = (settings_store.get("HUB_CUSTOMER_COMPANY") or "").strip()
    if not base:
        return {"ok": False, "error": "Hub-Adresse (HUB_BASE_URL) nicht gesetzt."}
    if "@" not in email:
        return {"ok": False, "error": "Gültige Kunden-E-Mail erforderlich."}
    if not company:
        return {"ok": False, "error": "Firma / Rechtsform erforderlich."}
    claim = secrets.token_urlsafe(32)
    settings_store.update({"HUB_CLAIM_TOKEN": claim})
    receipts = legal_consent.get_consent_receipts_for_hub()
    for r in receipts:
        # Die Mandanten-Domain wird bewusst NICHT mitgesendet: Die Lizenz ist an
        # die Tenant-ID gebunden, nicht an die Domain (license.tenant_error()),
        # und der Zustimmungsbeleg ist ueber die Pruefsumme des Dokumententexts
        # eindeutig. Die Domain diente allein der lesbaren Anzeige — das ist
        # kein Erforderlichkeitsgrund (Art. 5 Abs. 1 lit. c DSGVO).
        r["gateway_version"] = _gateway_version()
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/register",
                             json={"email": email, "name": name, "company": company,
                                   "want": "support",
                                   "claim_token": claim, "consent_receipts": receipts})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if data.get("status") == "pending_confirmation" and _mail_gescheitert(data):
            settings_store.update({"HUB_CLAIM_TOKEN": ""})       # ohne Mail bestätigt niemand: nicht darauf warten
            return {"ok": False, "error": data.get("message") or _MAIL_GESCHEITERT}
        if r.status_code == 200 and data.get("ok"):
            return {"ok": True, "status": data.get("status"), "pruefcode": pruefcode(claim),
                    "email_sent": data.get("email_sent"), "message": data.get("message", "")}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


_MAIL_GESCHEITERT = "Die Bestätigungsmail ließ sich nicht verschicken. Prüfe die Adresse und versuche es erneut."


def _mail_gescheitert(data: dict) -> bool:
    """Der Hub hat den Vorgang angenommen, die Mail mit dem Link ging aber nicht hinaus. `None` = ältere Antwort ohne
    diese Angabe, das ist kein Fehlschlag."""
    return data.get("email_sent") is False


def pruefcode(claim_token: str) -> str:
    """Kurzer Code zum Vergleichen mit der Bestätigungsseite des Hubs: Er belegt, dass die Mail zu DIESER Anforderung
    gehört. Aus dem Abholmerkmal gerechnet, verrät es aber nicht."""
    import hashlib
    h = hashlib.sha256(f"anbindung:{claim_token}".encode()).hexdigest()[:8].upper()
    return f"{h[:4]}-{h[4:]}"


def _gateway_version() -> str:
    try:
        from pathlib import Path
        return Path("/app/VERSION").read_text().strip()
    except Exception:
        return ""


async def poll_claim() -> dict:
    """After the operator confirmed via email, pull the API key once and store it.
    Returns {ok, connected, status}."""
    base = _base()
    claim = (settings_store.get("HUB_CLAIM_TOKEN") or "").strip()
    if not base:
        return {"ok": False, "error": "Hub-Adresse (HUB_BASE_URL) nicht gesetzt."}
    if not claim:
        return {"ok": False, "error": "Kein Claim-Token — erst „Verbinden“ auslösen."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"{base}/api/register/claim", headers={"X-Claim-Token": claim})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok") and data.get("api_key"):
            settings_store.update({"HUB_API_KEY": data["api_key"], "HUB_CLAIM_TOKEN": ""})
            log.info("Hub API key received via claim-token relay — connected.")
            return {"ok": True, "connected": True}
        return {"ok": True, "connected": False, "status": data.get("status", "pending_confirmation")}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_request_invoice(billing: dict | None = None) -> dict:
    """Apply to switch from prepaid to invoice billing (admin approval required).
    billing: {billing_company, billing_address, billing_vat, billing_contact} —
    wird mit dem Antrag übermittelt und im Hub eingetragen."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/cert/request-invoice",
                             headers=_gateway_headers(), json=billing or {})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return data
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_submit_billing(company: str, address: str, vat: str, contact: str,
                              website: str = "") -> dict:
    """Submit/update this account's billing info (self-service)."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/cert/billing", headers=_gateway_headers(),
                             json={"billing_company": company, "billing_address": address,
                                   "billing_vat": vat, "billing_contact": contact,
                                   "billing_website": website})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return {"ok": True}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_domain_request(domain: str) -> dict:
    """Start DNS-TXT domain-control verification for a domain."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/cert/domain/request",
                             headers=_gateway_headers(), json={"domain": domain})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return data
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_domain_verify(domain: str) -> dict:
    """Trigger the DNS TXT check for a pending domain verification."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{base}/api/cert/domain/verify",
                             headers=_gateway_headers(), json={"domain": domain})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        return {"ok": r.status_code == 200 and bool(data.get("ok")),
                "message": data.get("message") or data.get("detail") or data.get("error", ""),
                "digicert": data.get("digicert")}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_opt_out() -> dict:
    """Ask the hub to disable the (paid) cert capability for this account."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/cert/opt-out", headers=_gateway_headers())
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        return {"ok": r.status_code == 200 and data.get("ok"),
                "cert_issuing_enabled": data.get("cert_issuing_enabled")}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def account_email_change(neue: str) -> dict:
    """Wechsel der Kontoadresse beim Hub anfordern.

    Ändert hier nichts: Der Hub schickt einen Bestätigungslink an die NEUE
    Adresse, und erst der Klick darin zieht das Konto um. Der API-Schlüssel
    bleibt dabei derselbe — an dieser Anbindung ist danach nichts zu tun.

    Warum die Bestätigung nicht hier abgekürzt wird: Der Schlüssel liegt in
    diesem Gateway. Genügte er, könnte jeder mit Zugang hierher das Konto samt
    Zahlungsmittel und Lizenzen auf eine fremde Adresse ziehen.
    """
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/account/email/change",
                             headers=_gateway_headers(), json={"email": neue})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if data.get("ziel") and _mail_gescheitert(data):
            return {"ok": False, "error": data.get("message") or _MAIL_GESCHEITERT}
        if r.status_code == 200 and data.get("ok"):
            return {"ok": True, "message": data.get("message", ""),
                    "ziel": data.get("ziel", ""), "email_sent": data.get("email_sent")}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def account_billing_email(neue: str) -> dict:
    """Abweichende Rechnungsadresse anfordern — oder mit "" wieder entfernen.

    Setzen braucht eine Bestaetigung im Zielpostfach (Rechnungen tragen
    Firmenanschrift, USt-IdNr. und Betraege); bis dahin gehen sie weiter an die
    Kontoadresse. Entfernen wirkt sofort, weil der Rueckfall die ohnehin schon
    bestaetigte Kontoadresse ist.
    """
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/account/billing-email",
                             headers=_gateway_headers(), json={"email": neue})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if data.get("ziel") and _mail_gescheitert(data):
            return {"ok": False, "error": data.get("message") or _MAIL_GESCHEITERT}
        if r.status_code == 200 and data.get("ok"):
            return {"ok": True, "message": data.get("message", ""),
                    "ziel": data.get("ziel", ""), "email_sent": data.get("email_sent")}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def account_email_change_cancel() -> dict:
    """Angeforderten Wechsel zurücknehmen."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/account/email/change/cancel",
                             headers=_gateway_headers())
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        return {"ok": r.status_code == 200 and bool(data.get("ok")),
                "abgebrochen": data.get("abgebrochen")}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def schliessen_vorschau() -> dict:
    """Was beim Schließen des Kontos beim Hub geschieht: Ende des Lizenz-Abos mit Erstattung. Ändert nichts.
    `{"ok": False}`, wenn der Hub es nicht sagt (nicht erreichbar oder ältere Fassung)."""
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"{_base()}/api/account/closing", headers=_gateway_headers())
        d = r.json() if r.status_code == 200 else {}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("Vorschau zum Schließen des Hub-Kontos nicht abrufbar: %s", exc)
        d = {}
    if not d.get("ok"):
        return {"ok": False, "error": "Der Hub nennt die Beträge gerade nicht."}
    return {k: d.get(k) for k in ("ok", "abrufbar", "abo")}


async def _konto_schliessen(base: str) -> dict:
    """Konto beim Hub schließen. Ein Fehler hält das Trennen auf: Ohne den Schlüssel ließe es sich von hier aus
    nicht mehr nachholen, und ein Abo liefe weiter."""
    try:
        # Der Hub beendet dabei das Abo und erstattet: mehrere Abfragen bei Stripe.
        async with httpx.AsyncClient(timeout=90) as c:
            r = await c.post(f"{base}/api/account/disconnect", headers=_gateway_headers())
        if r.status_code == 200 and (d := r.json()).get("ok"):
            return {"ok": True, "abo": d.get("abo")}
        log.warning("hub account-disconnect: HTTP %s", r.status_code)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("hub account-disconnect failed: %s", exc)
    return {"ok": False, "error": "Der Hub hat das Schließen nicht bestätigt. Dein Gateway bleibt verbunden, "
                                  "versuch es später noch einmal."}


async def disconnect(close_remote: bool = False) -> dict:
    """Remove the local hub binding AND tell the hub to deactivate THIS gateway
    (the customer account stays). Optionally also close the whole account."""
    base = _base()
    konto: dict = {}
    if base and _key():
        if close_remote:
            konto = await _konto_schliessen(base)      # schließt alle Gateways des Kontos mit
            if not konto["ok"]:
                return konto
        else:
            # Deactivate this gateway at the hub (best-effort; needs the key → do it first).
            try:
                async with httpx.AsyncClient(timeout=20) as c:
                    await c.post(f"{base}/api/gateway/deactivate", headers=_gateway_headers())
            except Exception as exc:
                log.warning("hub gateway-deactivate failed: %s", exc)
    settings_store.update({"HUB_API_KEY": "", "HUB_CLAIM_TOKEN": ""})
    log.info("Hub-Anbindung lokal entfernt (Gateway beim Hub deaktiviert).")
    return {"ok": True, **konto}


async def status() -> dict:
    """Query this gateway's account status/quota at the hub (needs API key)."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Hub-Adresse oder API-Key fehlt."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"{base}/api/support/me", headers=_gateway_headers())
        if r.status_code == 200:
            d = r.json()
            # Massgeblich ist die Adresse beim Hub, nicht die lokal gespeicherte:
            # nach einem Kontowechsel laeuft das Konto unter einer anderen, und
            # diese Seite zeigte sonst dauerhaft die alte an. Der API-Schluessel
            # bleibt beim Wechsel gleich, die Anbindung merkt sonst nichts davon.
            gemeldet = (d.get("email") or "").strip().lower()
            lokal = (settings_store.get("HUB_CUSTOMER_EMAIL") or "").strip().lower()
            if gemeldet and lokal and gemeldet != lokal:
                settings_store.update({"HUB_CUSTOMER_EMAIL": gemeldet})
                log.info("Kontoadresse lokal nachgezogen: %s -> %s", lokal, gemeldet)
            return {"ok": True, **d}
        if r.status_code in (401, 403):
            return {"ok": False, "error": _fehlertext(r, PAUSCHAL_KEIN_ZUGANG)}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def upload_bundle(runtime_log_lines: list[str], note: str = "") -> dict:
    """Build the diagnostic bundle and upload it to the hub."""
    base = _base()
    if not base:
        return {"ok": False, "error": "Hub-Adresse (HUB_BASE_URL) nicht gesetzt."}
    if not _key():
        return {"ok": False, "error": "Noch nicht registriert/freigegeben — kein API-Key."}
    try:
        zip_bytes, name = await asyncio.get_event_loop().run_in_executor(
            None, support_upload.build_bundle, runtime_log_lines
        )
    except Exception as exc:
        log.error("hub upload: bundle build failed: %s", exc)
        return {"ok": False, "error": f"Bundle-Erstellung fehlgeschlagen: {exc}"}

    size_kb = round(len(zip_bytes) / 1024, 1)
    try:
        async with httpx.AsyncClient(timeout=180) as c:
            r = await c.post(
                f"{base}/api/support/upload",
                headers=_gateway_headers(),
                files={"file": (name, zip_bytes, "application/zip")},
                # Beleg der AVV-Zustimmung — der Hub prüft ihn gegen seine
                # Kopie und legt ihn zum Kunden ab (Nachweis nach Art. 28 DSGVO).
                data={"note": note or "",
                      "avv_beleg": json.dumps(legal_consent_beleg(), ensure_ascii=False)},
            )
        if r.status_code == 200:
            d = r.json()
            log.info("Support bundle uploaded to hub: %s (%s KB)", d.get("stored_as", name), size_kb)
            return {"ok": True, "ticket_id": d.get("stored_as", name), "size_kb": size_kb,
                    "analysis": d.get("analysis", {})}
        if r.status_code == 413:
            return {"ok": False, "error": f"Vom Hub abgelehnt (Kontingent/Größe): {_fehlertext(r)}"}
        if r.status_code == 429:
            return {"ok": False, "error": "Höchstens 1 Upload pro Minute — kurz warten und erneut versuchen."}
        if r.status_code in (401, 403):
            return {"ok": False, "error": _fehlertext(r, PAUSCHAL_KEIN_ZUGANG)}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        log.error("hub upload error: %s", exc)
        return {"ok": False, "error": f"Netzwerkfehler: {exc}"}


async def cert_terms() -> dict:
    """Fetch the current terms text from the hub (public, no key needed) so the
    gateway can show it before the customer accepts."""
    base = _base()
    if not base:
        return {"ok": False, "error": "Hub-Adresse (HUB_BASE_URL) nicht gesetzt."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"{base}/api/cert/terms")
        if r.status_code == 200:
            return {"ok": True, **r.json()}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_accept_terms(version: str = "1") -> dict:
    """Accept the paid terms for the cert capability (uses the one account key)."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/cert/accept-terms",
                             headers=_gateway_headers(), json={"version": version})
        if r.status_code == 200:
            return {"ok": True, **r.json()}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_eligibility() -> dict:
    """Ask the hub whether this account may currently order certs (and why not)."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    import einrichtung_hub
    kopfzeilen, einrichtung = _gateway_headers(), einrichtung_hub.kopf()
    if einrichtung:
        kopfzeilen[einrichtung_hub.KOPF] = einrichtung       # nur mit Einwilligung; sonst fehlt die Kopfzeile ganz
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"{base}/api/cert/eligibility", headers=kopfzeilen)
        if r.status_code == 200:
            import zert_bedingungen
            daten = r.json()
            zert_bedingungen.merken(daten)
            einrichtung_hub.angenommen(einrichtung)
            return daten
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


class ZahlungGescheitert(RuntimeError):
    """Bestellung scheiterte an der Zahlung (Einzug abgelehnt oder kein Zahlungsmittel hinterlegt), mit Betrag.

    Eigene Klasse, weil der Weg vom Hub bis zur Oberfläche durch `initiate_renewal()` führt; ein bloßes
    `RuntimeError(text)` trüge den Betrag nur im Fließtext, und der ginge beim ersten Umformulieren verloren.
    """

    def __init__(self, text: str, betrag_cents: int = 0):
        super().__init__(text)
        self.betrag_cents = int(betrag_cents or 0)


# Gründe, aus denen der Hub eine Bestellung wegen der Zahlung ablehnt: „zahlung“ (Einzug abgelehnt),
# „zahlungsmittel“ (keins hinterlegt), „guthaben“ (ältere Hubs).
ZAHLUNGSGRUENDE = ("zahlung", "zahlungsmittel", "guthaben")
# Betrag über der Grenze für Kartenzahlungen: der Hub antwortet 409 und verweist auf Rechnung.
GRUND_GROSSAUFTRAG = "grossauftrag"


class GrossauftragAbgelehnt(RuntimeError):
    """Der Betrag liegt über der Grenze für Kartenzahlungen; der Betreiber des Hubs stellt
    eine Rechnung. Eigene Klasse, damit die Oberfläche den Text unverändert zeigt (kein
    „Fehlgeschlagen“-Vorspann) und nicht zum Prüfen der Karte auffordert."""

    def __init__(self, text: str, betrag_cents: int = 0, schwelle_cents: int = 0):
        super().__init__(text)
        self.betrag_cents = int(betrag_cents or 0)
        self.schwelle_cents = int(schwelle_cents or 0)


class ZustimmungFehlt(RuntimeError):
    """Am Hub gilt eine neue Fassung der Bedingungen, der noch nicht zugestimmt ist. Ein erwarteter Zustand mit eigenem Weg
    (`_ZUSTIMMUNG_WEGE` steht im Text), kein Fehler des Gateways."""


GRUND_ZUSTIMMUNG = "zustimmung"


def _antwort_text(text: str, grenze: int = 600) -> str:
    """Antwortkörper für eine Fehlermeldung. Eine HTML-Seite (Webserver oder Proxy vor dem Hub, etwa
    „403 Forbidden“) wird auf ihren sichtbaren Text gekürzt: ohne Tags, Kopfteil und Skripte, Leerraum
    zusammengezogen. Sonst füllten Doctype und Titel die ganze Länge, und der eigentliche Satz
    („You don't have permission …“) und die Server-Zeile fielen weg."""
    t = str(text or "")
    if re.search(r"<\s*(!doctype|html|body)\b", t[:300], re.I):
        t = re.sub(r"(?is)<(script|style|head)\b.*?</\1\s*>", " ", t)
        t = re.sub(r"(?s)<[^>]*>", " ", t)
        t = html.unescape(t)
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= grenze else t[:grenze].rstrip() + " …"


_STATUSWOERTER = {s.phrase.lower() for s in http.HTTPStatus}
PAUSCHAL_KEIN_ZUGANG = "Nicht freigegeben/ungültiger Key"

# Wo im Gateway eine fehlende oder veraltete Zustimmung nachgeholt wird — der Hub kennt den Weg nicht.
_ZUSTIMMUNG_WEGE = (
    (re.compile(r"[Bb]edingungen für den Zertifikatsbezug|Kostenpflichtige Nutzungsbedingungen"),
     "Einstellungen → S/MIME → Zertifikatsbezug → „Nutzungsbedingungen akzeptieren“"),
    (re.compile(r"^(Neue Fassung nicht bestätigt|Zustimmung fehlt) — "),
     "Einstellungen → Lizenz & Konto → Rechtliche Dokumente"),
)


def _fehlertext(r, pauschal: str = "") -> str:
    """Fehlermeldung zu einer Antwort des Hubs — die EINE Stelle für alle Aufrufe.

    Nennt der Hub einen Grund (`message`, `detail` oder `error` im JSON), gilt dieser. `pauschal` nur, wenn
    keiner da ist: Als „ungültiger Key“ gemeldet, schickt etwa eine veraltete Zustimmung den Betreiber zur
    Anbindung, an der nichts fehlt."""
    try:
        daten = r.json()
    except Exception:                                              # noqa: BLE001 — HTML vom Proxy, leerer Rumpf
        daten = None
    grund = ""
    for feld in ("message", "detail", "error"):
        wert = daten.get(feld) if isinstance(daten, dict) else None
        if isinstance(wert, list):                                 # Eingabeprüfung: [{"loc": …, "msg": …}]
            wert = "; ".join(str(x.get("msg")) for x in wert if isinstance(x, dict) and x.get("msg"))
        # Das nackte Statuswort („Forbidden“) eines Webservers ist kein Grund.
        if isinstance(wert, str) and wert.strip() and wert.strip().lower() not in _STATUSWOERTER:
            grund = _antwort_text(wert)
            break
    if grund:
        weg = next((w for muster, w in _ZUSTIMMUNG_WEGE if muster.search(grund)), "")
        return f"{grund} Weg: {weg}." if weg else grund
    if pauschal:
        return f"{pauschal} (HTTP {r.status_code})."
    return f"Hub HTTP {r.status_code}: {_antwort_text(r.text)}"


_GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def eigene_tenant_id() -> str:
    """Tenant-ID dieses Gateways (GUID, klein) oder "" — nur für Zertifikatsbestellungen."""
    import config
    t = (settings_store.get("TENANT_ID") or config.TENANT_ID or "").strip().lower()
    return t if _GUID.match(t) else ""


# Der Hub wartet selbst bis zu 60 s auf die Zertifizierungsstelle, dazu Einzug und Bestätigungsmail.
BESTELL_ZEITGRENZE_S = 180


async def cert_order(target_email: str, csr_pem: str, extra: dict | None = None,
                     provider: str = "sectigo",
                     ca_terms_accepted_at: str = "", sammel_id: str = "") -> dict:
    """Submit an S/MIME cert order via the ONE hub account (operator holds CA creds).
    ca_terms_accepted_at: ISO UTC timestamp when the customer accepted the CA's subscriber
    agreement (required by Hub when the provider has a terms_url)."""
    base = _base()
    if not base:
        return {"ok": False, "error": "Hub-Adresse (HUB_BASE_URL) nicht gesetzt."}
    if not _key():
        return {"ok": False, "error": "Nicht registriert/freigegeben — kein API-Key."}
    # Datenschutz: Die Tenant-ID verlässt das Gateway nur mit einer Zertifikatsbestellung.
    # Die Zertifizierungsstelle weist den Endkunden über sie aus (Pflichtfeld „customer“
    # der Partnerschnittstelle) — für diesen Zweck wird sie gebraucht, für keinen anderen
    # (kein Heartbeat, kein Update-Abruf, keine Statistik). Fehlt sie oder ist sie keine
    # GUID, bleibt das Feld weg; der Hub entscheidet dann nach seinen Lizenzen.
    extra = dict(extra or {})
    tenant = eigene_tenant_id()
    if tenant:
        extra["tenant_id"] = tenant
    body = {"provider": provider or "sectigo", "email": target_email, "csr": csr_pem, "extra": extra,
            "ca_terms_accepted_at": ca_terms_accepted_at}
    if sammel_id:
        # Sammellauf: der gemeinsame Einzug (cert_sammel_start) deckt diese Bestellung.
        body["sammel_id"] = sammel_id
    # Ziffer 13.4: bei ausstehender Zustimmung dürfen keine Zertifikate bestellt
    # werden. Der Hub hat die Dokumente nicht und kann die Aktualität eines
    # Belegs nur anhand der hier geltenden Fassungen beurteilen.
    await belege_nachreichen()
    try:
        import legal_consent
        body["doc_versions"] = legal_consent.current_versions()
    except Exception:                       # Dokumente fehlen → Hub prüft nur Existenz
        pass
    try:
        async with httpx.AsyncClient(timeout=BESTELL_ZEITGRENZE_S) as c:
            r = await c.post(f"{base}/api/cert/order",
                             headers=_gateway_headers(_cert_key()), json=body)
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            log.info("Cert order submitted to reseller hub for %s → %s", target_email, data.get("status"))
            return {"ok": True, "status": data.get("status"), "ref": data.get("ref"),
                    "order_id": data.get("order_id"),
                    "price_cents": data.get("price_cents"),
                    "message": data.get("message", ""), "cert_pem": data.get("cert_pem")}
        if r.status_code == 403 and data.get("grund") in ZAHLUNGSGRUENDE:
            # ⚠️ NICHT unter "ungültiger Key" mitverarbeiten: Der Hub schickt eine gescheiterte Zahlung als 403
            # mit strukturiertem Körper; die pauschale Meldung darunter schickte den Betreiber zur Anbindung.
            return {"ok": False, "grund": data.get("grund"),
                    "betrag_cents": int(data.get("fehlbetrag_cents") or 0),
                    "error": data.get("message") or "Die Zahlung ist nicht möglich."}
        if r.status_code == 409 and data.get("grund") == GRUND_GROSSAUFTRAG:
            return {"ok": False, "grund": GRUND_GROSSAUFTRAG,
                    "betrag_cents": int(data.get("betrag_cents") or 0),
                    "schwelle_cents": int(data.get("schwelle_cents") or 0),
                    "error": data.get("message") or "Der Betrag liegt über der Grenze für Kartenzahlungen."}
        if r.status_code in (401, 403):
            text = _fehlertext(r, PAUSCHAL_KEIN_ZUGANG)
            fehlt = any(muster.search(text) for muster, _weg in _ZUSTIMMUNG_WEGE)
            return {"ok": False, "error": text, **({"grund": GRUND_ZUSTIMMUNG} if fehlt else {})}
        fehler = _fehlertext(r)
        # Serverfehler (auch vom Proxy davor) oder „wird gerade bearbeitet“: Ob bestellt wurde, ist offen.
        return {"ok": False, "error": fehler,
                "unklar": r.status_code >= 500 or data.get("grund") == "laeuft"}
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        log.error("hub cert order error: %s", exc)          # nie beim Hub angekommen
        return {"ok": False, "error": f"Netzwerkfehler: {exc}"}
    except Exception as exc:
        log.error("hub cert order ohne Antwort: %s: %s", type(exc).__name__, exc)
        return {"ok": False, "unklar": True, "error": f"Keine Antwort vom Hub ({type(exc).__name__})"}


async def cert_order_zu_csr(csr_pem: str) -> dict:
    """Hat der Hub zu diesem CSR eine Bestellung? Rein lesend (Hub ab 0.24.228).

    {ok, gefunden, laeuft, order_id, price_cents} — {ok: False}, wenn der Hub es nicht sagen kann."""
    base = _base()
    if not (base and _cert_key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/cert/order/zu-csr", headers=_gateway_headers(_cert_key()),
                             json={"csr": csr_pem})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok") and "gefunden" in data:
            return data
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_sammel_start(provider: str, anzahl: int, schluessel: str = "") -> dict:
    """Sammellauf anmelden: der Hub zieht EINMAL den Betrag für `anzahl` Bestellungen ein
    (den Gesamtpreis). Rückgabe `{ok, sammel_id, eingezogen_cents, …}`;
    bei abgelehnter Zahlung `{ok: False, grund, error}`.
    `{ok: True, sammel_id: ""}`, wenn der Hub den Sammellauf nicht kennt (ältere Fassung):
    dann zahlt jede Bestellung einzeln wie bisher."""
    base = _base()
    if not base or not _key():
        return {"ok": False, "error": "Nicht registriert/freigegeben — kein API-Key."}
    # `schluessel` macht den Aufruf wiederholbar: ein zweiter Aufruf desselben Laufs (Wiederholung
    # nach Zeitüberschreitung) liefert denselben Lauf und zieht nicht ein zweites Mal ein.
    body = {"provider": provider, "anzahl": int(anzahl), "schluessel": schluessel}
    await belege_nachreichen()
    try:
        import legal_consent
        body["doc_versions"] = legal_consent.current_versions()
    except Exception:
        pass
    try:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(f"{base}/api/cert/sammel", headers=_gateway_headers(_cert_key()), json=body)
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return {"ok": True, "sammel_id": data.get("sammel_id") or "",
                    "eingezogen_cents": int(data.get("eingezogen_cents") or 0),
                    "gesamt_cents": int(data.get("gesamt_cents") or 0)}
        if r.status_code in (404, 405):
            return {"ok": True, "sammel_id": "", "eingezogen_cents": 0, "gesamt_cents": 0}
        if r.status_code == 409 and data.get("grund") == GRUND_GROSSAUFTRAG:
            return {"ok": False, "grund": GRUND_GROSSAUFTRAG,
                    "betrag_cents": int(data.get("betrag_cents") or 0),
                    "schwelle_cents": int(data.get("schwelle_cents") or 0),
                    "error": data.get("message") or "Der Betrag liegt über der Grenze für Kartenzahlungen."}
        if r.status_code == 403 and data.get("grund") in ZAHLUNGSGRUENDE:
            return {"ok": False, "grund": data.get("grund"),
                    "error": data.get("message") or "Die Zahlung ist nicht möglich."}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        log.error("hub cert sammel error: %s", exc)
        return {"ok": False, "error": f"Netzwerkfehler: {exc}"}


async def cert_sammel_beenden(sammel_id: str) -> dict:
    """Sammellauf abschließen: der nicht verbrauchte Teil des Einzugs geht ans Zahlungsmittel
    zurück. Wirft nie; Rückgabe `{ok, erstattet_cents}`."""
    base = _base()
    if not sammel_id or not base or not _key():
        return {"ok": False, "erstattet_cents": 0}
    try:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(f"{base}/api/cert/sammel/{sammel_id}/beenden",
                             headers=_gateway_headers(_cert_key()))
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        return {"ok": bool(r.status_code == 200 and data.get("ok")),
                "erstattet_cents": int(data.get("erstattet_cents") or 0)}
    except Exception as exc:
        log.error("hub cert sammel beenden error: %s", exc)
        return {"ok": False, "erstattet_cents": 0}


async def get_license() -> dict:
    """Für dieses Konto hinterlegte Fair-Use-Lizenz vom Hub abrufen."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"{base}/api/license", headers=_gateway_headers())
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            # DURCHREICHEN, nicht Feld für Feld abschreiben.
            #
            # Eine Aufzählung hier hiesse: Jedes neue Feld muss an vier Stellen
            # erinnert werden — Hub-Endpunkt, hier, Gateway-Endpunkt,
            # Oberfläche — und fehlt sonst still. Der Hub liefert bereits eine kuratierte
            # Sicht; sie zu wiederholen bringt nichts als Gelegenheit zum
            # Vergessen.
            return {**data, "ok": True}
        if r.status_code == 404:
            return {"ok": False, "error": "Für dieses Konto ist beim Hub keine Lizenz hinterlegt."}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def submit_consent_receipts() -> dict:
    """Aktuelle Zustimmungsbelege an den Hub nachreichen.

    Nötig nach einer erneuten Zustimmung: Bei der Registrierung gehen die
    Belege ohnehin mit; ohne Nachreichen wiese der Hub weiter die alte Fassung aus.
    Scheitert der Aufruf, bleibt die lokale Zustimmung trotzdem gültig; `belege_nachreichen` holt ihn nach.
    """
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    import legal_consent
    belege = legal_consent.get_consent_receipts_for_hub()
    if not belege:
        return {"ok": False, "error": "Keine vollständigen Belege vorhanden."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/consent-receipts", headers=_gateway_headers(),
                             json={"consent_receipts": belege})
        if r.status_code == 200:
            legal_consent.am_hub_merken(_belege_stand(belege))
            return {"ok": True, **r.json()}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


def _belege_stand(belege: list[dict]) -> str:
    """Kennzeichen für „diese Zustimmungen kennt dieser Hub für dieses Konto“. Eine neue Anbindung meldet erneut."""
    import hashlib
    import json
    return hashlib.sha256(json.dumps([_base(), _key(), belege], sort_keys=True).encode("utf-8")).hexdigest()


async def belege_nachreichen() -> None:
    """Hat der Hub die geltenden Zustimmungen noch nicht bestätigt, jetzt melden. War er beim Zustimmen nicht erreichbar, bliebe er
    sonst bei der alten Fassung und wiese Bestellungen ab, obwohl hier zugestimmt ist. Läuft im Takt und vor jedem Vorgang, der die
    Zustimmung braucht; ohne Ausstehendes kein Aufruf. Wirft nie."""
    try:
        import legal_consent
        if not is_registered():
            return
        belege = legal_consent.get_consent_receipts_for_hub()
        if not belege or legal_consent.am_hub() == _belege_stand(belege):
            return
        res = await submit_consent_receipts()
        if not res.get("ok"):
            log.warning("Zustimmung zu den Vertragsbedingungen noch nicht am Hub, neuer Versuch folgt: %s", res.get("error"))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("Zustimmung zu den Vertragsbedingungen nicht nachgereicht: %s", exc)


async def _license_json(pfad: str, nutzlast: dict) -> dict:
    """Gemeinsamer POST an /api/license/<pfad>. Reicht die Antwort durch."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    await belege_nachreichen()
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/license/{pfad}",
                             headers=_gateway_headers(), json=nutzlast)
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return {**data, "ok": True}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}






async def _license_action(aktion: str) -> dict:
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/license/{aktion}", headers=_gateway_headers())
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return {"ok": True, **data}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def purchase_license(tenant_id: str, mailboxes: int,
                           zahlungsweise: str = "") -> dict:
    """Fair-Use-Lizenz kaufen — Abrechnung über das Hub-Konto."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{base}/api/license/purchase", headers=_gateway_headers(),
                             json={"tenant_id": tenant_id,
                                   "mailboxes": int(mailboxes),
                                   **({"zahlungsweise": zahlungsweise} if zahlungsweise else {})})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return data
        return {"ok": False, "status_code": r.status_code,
                "missing_cents": data.get("missing_cents"),
                "price_cents": data.get("price_cents"),
                "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_get_catalog() -> dict:
    """Anbieter-Katalog des Hubs (Label, Beschreibung, Preis, Verfügbarkeit)."""
    base = _base()
    if not (base and _cert_key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"{base}/api/cert/providers",
                            headers=_gateway_headers(_cert_key()))
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return {"ok": True, "providers": data.get("providers") or [],
                    "currency": data.get("currency") or "EUR"}
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_get_order(order_id: str) -> dict:
    """Status einer Zertifikatsbestellung abfragen (issued → enthält cert_pem)."""
    base = _base()
    if not (base and _cert_key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"{base}/api/cert/order/{order_id}",
                            headers=_gateway_headers(_cert_key()))
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return data
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Verbindungsfehler: {exc}"}


async def cert_cancel_order(order_id: str) -> dict:
    """Offene Zertifikatsbestellung beim Hub stornieren (Hub ab 0.24.169).

    Rückgabe:
      {"ok": True, "erstattet_cents": n}                — storniert
      {"ok": False, "ende": True, "status": s}          — nicht (mehr) offen (409)
                                                          bzw. dem Hub unbekannt (404)
      {"ok": False, "nachholen": True, "error": text}   — Hub nicht erreichbar, Fehler
                                                          oder zu alt (Endpunkt fehlt)
    """
    base = _base()
    if not (base and _cert_key()):
        return {"ok": False, "nachholen": True, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{base}/api/cert/order/{order_id}/stornieren",
                             headers=_gateway_headers(_cert_key()))
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return {"ok": True, "erstattet_cents": int(data.get("erstattet_cents") or 0)}
        if r.status_code == 409:
            return {"ok": False, "ende": True, "status": data.get("status", "")}
        # 404 mit „Order nicht gefunden.“ = der Hub kennt sie nicht; ein 404/405
        # OHNE diese Meldung heisst: Endpunkt fehlt (Hub älter als 0.24.169).
        if r.status_code == 404 and "Order nicht gefunden" in str(data.get("detail", "")):
            return {"ok": False, "ende": True, "status": "unbekannt"}
        return {"ok": False, "nachholen": True,
                "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "nachholen": True, "error": f"Verbindungsfehler: {exc}"}


# ── Zahlungsmittel und Rechnungen ─────────────────────────────────────────────

async def _billing_auto(method: str, path: str, payload: dict | None = None) -> dict:
    """Gemeinsamer Aufruf für die Automatik-Endpunkte des Hub."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            if method == "GET":
                r = await c.get(f"{base}{path}", headers=_gateway_headers())
            else:
                r = await c.post(f"{base}{path}", headers=_gateway_headers(),
                                 json=payload or {})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return data
        return {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:
        return {"ok": False, "error": f"Netzwerkfehler: {exc}"}


async def billing_me() -> dict:
    """Abrechnungsart, letzte Buchungen und offene Rückzahlungen des Kontos.

    Bewusst getrennt von `cert_eligibility()`: Wer keine Zertifikate bezieht, soll sein Konto trotzdem sehen."""
    return await _billing_auto("GET", "/api/billing/me")


_BELEG = re.compile(r"[A-Za-z0-9_]{3,80}")


async def billing_invoices(seite: int = 1) -> dict:
    """Rechnungen und Gutschriften des Kontos, neueste zuerst, 25 je Seite. `unbekannt`: Der Hub führt noch keine Liste."""
    base = _base()
    if not (base and _key()):
        return {"ok": False, "error": "Nicht registriert (Anbindung fehlt)."}
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"{base}/api/billing/invoices", params={"seite": max(1, int(seite))}, headers=_gateway_headers())
        if r.status_code == 404:
            return {"ok": True, "unbekannt": True, "rechnungen": [], "gesamt": 0, "seite": 1, "seiten": 1}
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        return data if r.status_code == 200 and data.get("ok") else {"ok": False, "error": _fehlertext(r)}
    except Exception as exc:                                    # noqa: BLE001
        return {"ok": False, "error": f"Netzwerkfehler: {exc}"}


async def billing_invoice_zahlen(kennung: str) -> dict:
    """Adresse der Seite zum Bezahlen einer offenen Rechnung. Sie läuft ab, deshalb wird sie nie gespeichert."""
    if not _BELEG.fullmatch(kennung or ""):
        return {"ok": False, "error": "Diese Rechnung gibt es nicht."}
    d = await _billing_auto("GET", f"/api/billing/invoices/{kennung}/zahlen")
    if d.get("ok") and not str(d.get("url") or "").startswith("https://"):
        return {"ok": False, "error": "Der Hub nannte keine Seite zum Bezahlen."}
    return d


async def billing_invoice_pdf(kennung: str) -> tuple[bytes, str]:
    """(PDF, Meldung). Genau eins davon ist leer."""
    base = _base()
    if not (base and _key()):
        return b"", "Nicht registriert (Anbindung fehlt)."
    if not _BELEG.fullmatch(kennung or ""):
        return b"", "Diese Rechnung gibt es nicht."
    try:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.get(f"{base}/api/billing/invoices/{kennung}/pdf", headers=_gateway_headers())
        if r.status_code == 200 and r.content.startswith(b"%PDF-"):
            return r.content, ""
        return b"", _fehlertext(r) if r.status_code != 200 else "Die Antwort des Hubs ist kein PDF."
    except Exception as exc:                                    # noqa: BLE001
        return b"", f"Netzwerkfehler: {exc}"


async def billing_auto_status() -> dict:
    return await _billing_auto("GET", "/api/billing/auto")


async def billing_auto_setup(doc_versions: dict | None = None) -> dict:
    """Adresse der Seite, auf der die Karte hinterlegt wird. Abgebucht wird dabei nichts.

    `doc_versions` trägt die im Gateway GELTENDEN Fassungen zum Hub; er könnte sonst nicht erkennen, dass ein
    vorhandener Beleg eine überholte Fassung betrifft."""
    await belege_nachreichen()
    return await _billing_auto("POST", "/api/billing/auto/setup", {"doc_versions": doc_versions or {}})


async def billing_auto_disable() -> dict:
    return await _billing_auto("POST", "/api/billing/auto/disable")


async def billing_refund(bank_account: dict | None = None) -> dict:
    """Konto für Rückzahlungen nennen, die das Zahlungsmittel nicht mehr annimmt.

    Kein `doc_versions`: An sein eigenes Geld zu kommen hängt nicht an einer Zustimmung.
    `bank_account` ist {"iban", "holder"}; ohne Angabe antwortet der Hub mit 400."""
    return await _billing_auto("POST", "/api/billing/refund", {"bank_account": bank_account or {}})
