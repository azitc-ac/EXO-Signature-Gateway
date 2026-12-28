"""Routen rund um S/MIME — Zertifikate, Erneuerung, Key Vault.

Aufbau wie in `addin.py`.

ZUM PFADFILTER
--------------
Der Filter ist bewusst eng gefasst:

    p == "/smime" or p.startswith("/smime/") or p.startswith("/api/smime")

Ein schlichtes `"/smime" in p` nähme `/api/setup/smime-rules`,
`/api/setup/verify/smime` und `/settings/smime` mit. Die gehören zum
Einrichtungsassistenten und zu den Einstellungen, nicht hierher.

ZU DEN HILFSFUNKTIONEN
----------------------
Geteilte Helfer für Key Vault, Zertifikatsprüfung und Erneuerung gibt es
nicht: Diese Endpunkte holen sich `keyvault`, `acme_state`,
`ca_backends` und `hub_catalog` durchweg als lokalen Import in der Funktion.
Geteilt wird allein `_cert_expiry` — und das betrifft das TLS-Zertifikat des
SMTP-Lauschers, nicht S/MIME; es liegt deshalb in `hilfen.py`.

`smime_store` kommt dagegen als Modulimport (`_smime_store`): Der Pfad zum
Zertifikatsverzeichnis hat damit eine Quelle statt je Endpunkt eine eigene.
"""
from __future__ import annotations

import asyncio
import subprocess
import urllib.parse
from datetime import datetime, timezone

from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, Request, UploadFile,
)
from fastapi.responses import HTMLResponse, JSONResponse

import aenderungsprotokoll
import fristen
import portal_store
import settings_store
import smime_store as _smime_store
import texte
import zertifikat_herkunft
from ca_backends.base import pruefung_text

from webui.deps import self_service_rolle
from webui.deps import templates, log, _gateway_name, _check_auth, _require_admin
from webui.hilfen import _cert_expiry

router = APIRouter()


@router.post("/api/smime/key-password")
async def api_smime_key_password(request: Request, user: str = Depends(_require_admin)):
    import smime_store as _smime
    data = await request.json()
    old_pw = data.get("old_password") or ""
    new_pw = data.get("new_password") or ""
    stored = settings_store.get("SMIME_KEY_PASSWORD") or ""
    if stored and old_pw != stored:
        raise HTTPException(400, "Aktuelles Passwort falsch")
    settings_store.update({"SMIME_KEY_PASSWORD": new_pw})
    failed = _smime.reencrypt_all_keys(old_password=stored)
    import aufgaben
    aufgaben.vergessen()
    log.info("SMIME key password changed by %s; re-encrypted keys, failed: %s", user, failed)
    if failed:
        return JSONResponse({"ok": True, "warnings": failed})
    return JSONResponse({"ok": True})


@router.post("/api/smime/upload")
async def api_smime_upload(
    request: Request,
    user: str = Depends(_require_admin),
    email: str = Form(...),
    p12_file: UploadFile = File(...),
    password: str = Form(""),
    trotzdem: str = Form(""),
):
    import smime_store
    p12_bytes = await p12_file.read()
    try:
        with zertifikat_herkunft.als(zertifikat_herkunft.HOCHGELADEN):
            info = smime_store.store_p12_slot(email.lower().strip(), p12_bytes, password, andere_adresse=trotzdem == "1")
        log.info("S/MIME cert uploaded for %s by %s (slot %s)", email, user, info.get("slot_id"))
        return JSONResponse({"ok": True, "info": info})
    except (smime_store.AndereAdresse, smime_store.Abgelaufen) as exc:
        return JSONResponse({"ok": False, "andere_adresse": exc.adressen, "error": str(exc)}, status_code=409)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        log.error("S/MIME upload error: %s", exc)
        raise HTTPException(500, str(exc))


@router.post("/api/smime/delete/{cert_email}")
async def api_smime_delete(cert_email: str, user: str = Depends(_require_admin)):
    import smime_store
    smime_store.delete_cert(cert_email)
    log.info("S/MIME certs deleted for %s by %s", cert_email, user)
    return JSONResponse({"ok": True})


@router.post("/api/smime/entfernen/{email}")
async def api_smime_entfernen(email: str, user: str = Depends(_require_admin)):
    """Alles löschen, was hier von einem Postfach übrig ist, das nicht (mehr) für S/MIME aktiviert ist: Zertifikate samt
    Schlüsseln, Bezugsweg, Einwilligung, Vorgang bei CASTLE. Danach steht es nicht mehr auf der Seite."""
    import acme_state
    import einwilligung
    import erneuerung_vorankuendigung
    import hub_orders
    import mailbox_match
    import smime_store
    email = email.lower().strip()
    if mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, email).get("smime"):
        raise HTTPException(409, "Das Postfach ist für S/MIME aktiviert. Schalte S/MIME erst unter „Postfächer“ aus.")
    if any((o.get("email") or "").lower().strip() == email for o in hub_orders.list_pending()):
        raise HTTPException(409, "Für das Postfach läuft noch eine Bestellung. Warte, bis sie abgeschlossen ist.")
    acme_state.clear_order(email)
    smime_store.delete_cert(email)
    einwilligung.vergessen(email)
    erneuerung_vorankuendigung.erledigt(email)
    import ausscheiden
    ausscheiden.vergessen(email)

    def _austragen(alle):
        alle.pop(email, None)        # ohne Rückgabe: aendern() nähme sie als neuen Wert
    settings_store.aendern("CA_USER_CONFIG", _austragen)
    log.info("S/MIME: %s entfernt (Zertifikate, Bezugsweg, Einwilligung) von %s", email, user)
    return JSONResponse({"ok": True})


@router.post("/api/smime/widerrufen/{cert_email}/{slot_id}")
async def api_smime_widerrufen(cert_email: str, slot_id: str, request: Request,
                               user: str = Depends(_require_admin)):
    """Knopf „Widerrufen“: CASTLE-Zertifikat bei CASTLE widerrufen (v1.12.124).
    Danach signiert das Gateway damit nicht mehr; der Schlüssel bleibt zum
    Entschlüsseln. Nur Admins — ein Widerruf lässt sich nicht zurücknehmen."""
    import re
    import acme_state
    if not re.fullmatch(r"[0-9a-f]{16}", slot_id) or "/" in cert_email or "@" not in cert_email:
        raise HTTPException(400, "Ungültige Angabe")
    try:
        daten = await request.json()
    except Exception:
        daten = {}
    grund = (daten or {}).get("grund", "") if isinstance(daten, dict) else ""
    ergebnis = await acme_state.zertifikat_widerrufen(cert_email.lower().strip(), slot_id, grund, user)
    log.info("S/MIME-Widerruf %s/%s (%s) von %s: %s", cert_email, slot_id, grund, user,
             "ok" if ergebnis.get("ok") else ergebnis.get("error"))
    return JSONResponse(ergebnis)


@router.post("/api/smime/delete-slot/{cert_email}/{slot_id}")
async def api_smime_delete_slot(cert_email: str, slot_id: str, user: str = Depends(_require_admin)):
    import smime_store
    try:
        smime_store.delete_cert_slot(cert_email, slot_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    log.info("S/MIME cert slot %s deleted for %s by %s", slot_id, cert_email, user)
    return JSONResponse({"ok": True})


@router.post("/api/smime/set-default/{cert_email}/{slot_id}")
async def api_smime_set_default(cert_email: str, slot_id: str, user: str = Depends(_require_admin)):
    import smime_store
    try:
        smime_store.set_default_slot(cert_email, slot_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    log.info("S/MIME default cert set to slot %s for %s by %s", slot_id, cert_email, user)
    return JSONResponse({"ok": True})


def _zertifikat_stand(email: str, certs: list[dict]) -> dict:
    """Zustand des Postfachs in einem Satz für die zugeklappte Zeile: {art, text, rang}. Kleiner Rang = dringender.

    Maßgeblich ist das Zertifikat, mit dem signiert wird: der Standard, oder wenn er ausfällt das, worauf
    das Signieren ausweicht (`get_signing_paths` mit denselben Bedingungen)."""
    import smime_store
    if not certs:
        return {"art": "kein", "text": "kein Zertifikat", "rang": 2}
    c = next((x for x in certs if x.get("is_default")), certs[0])
    if len(certs) > 1 and (c.get("error") or c.get("widerrufen") or c.get("expired") or c.get("gilt_ab")):
        pfade = smime_store.get_signing_paths(email, allow_backup=True, nur_unwiderrufen=True, nur_gueltig=True)
        c = next((x for x in certs if pfade and x.get("slot_id") == pfade[0].parent.name), c)
    if c.get("error"):
        return {"art": "fehler", "text": "nicht lesbar", "rang": 0}
    if c.get("widerrufen"):
        return {"art": "fehler", "text": "widerrufen", "rang": 0}
    if c.get("expired"):
        return {"art": "fehler", "text": "abgelaufen", "rang": 0}
    if c.get("fremde_adresse"):
        return {"art": "fehler", "text": "lautet auf eine andere Adresse", "rang": 0}
    if c.get("gilt_ab"):
        return {"art": "fehler", "text": f"gilt erst ab {c['gilt_ab']}, bis dahin wird nicht signiert", "rang": 0}
    if c.get("warning"):
        tage = c.get("days_left") or 0
        wann = f"in {texte.zahl(tage, 'Tag', 'Tagen')}" if tage else "in weniger als einem Tag"
        return {"art": "warnung", "text": f"läuft {wann} ab", "rang": 1}
    return {"art": "ok", "text": f"gültig bis {c.get('expiry', '–')}", "rang": 3}


@router.get("/smime", response_class=HTMLResponse)
async def smime_page_v2(request: Request, user: str = Depends(_require_admin)):
    import smime_store
    import ca_backends as _ca
    import acme_state as _acme_state
    import keyvault as _kv
    import hub_catalog as _hub_cat
    try:
        # Anbieter/Preise kommen dynamisch vom Hub — vor dem Rendern auffrischen
        await _hub_cat.refresh()
    except Exception:
        pass
    config_map: dict = settings_store.get("MAILBOX_CONFIG") or {}
    smime_from_config = {
        (key.lower() if "@" in key else (cfg.get("primary") or "").lower())
        for key, cfg in config_map.items() if cfg.get("smime")
    } - {""}
    smime_from_certs = {c["email"] for c in smime_store.list_certs()}
    all_emails = sorted(smime_from_config | smime_from_certs)
    smime_users = [{"email": email, "certs": smime_store.list_user_certs(email)} for email in all_emails]
    import ausscheiden
    ausgeschieden = ausscheiden.seit()
    for u in smime_users:
        u["stand"] = _zertifikat_stand(u["email"], u["certs"])
        u["altlast"] = u["email"] not in smime_from_config      # nur wegen eines vorhandenen Zertifikats hier
        u["ausgeschieden"] = ausgeschieden.get(u["email"], "") if u["altlast"] else ""
    smime_users.sort(key=lambda u: (bool(u["ausgeschieden"]), u["altlast"], u["stand"]["rang"], u["email"]))      # Handlungsbedarf zuerst
    acme_orders = {em: _acme_state.get_order(em) for em in all_emails if _acme_state.get_order(em)}
    # Zeile unter „Automatisch erneuern“: für das Standard-Zertifikat, dieselbe Regel wie im Tageslauf.
    import erneuerung_vorankuendigung as _ev
    _angekuendigt = _ev._alle()
    for u in smime_users:
        c = next((x for x in u["certs"] if x.get("is_default")), u["certs"][0] if u["certs"] else None)
        u["erneuerung"] = (_ev.plan(u["email"], c, _angekuendigt) | {"ablauf": c["expiry"]}
                           if c and c.get("expiry") and not c.get("error") else None)
    _bestelltage = fristen.tage("CERT_ORDER_DAYS")
    # Key Vault status per email (only if configured) — use cached status, not live queries
    kv_configured = _kv.is_configured()
    kv_status: dict = settings_store.get("KV_KEY_STATUS") or {}
    kv_keys: dict[str, bool | None] = {
        em: kv_status.get(em, {}).get("exists", None) for em in all_emails
    }
    # ⚠️ Wann wurde zuletzt geprüft? `KV_KEY_STATUS` wird ausschliesslich auf
    # Knopfdruck geschrieben — ohne diese Angabe ist der Spalte „im Tresor"
    # nicht anzusehen, ob sie von heute oder von vor drei Wochen stammt.
    _geprueft = sorted((e.get("checked") or "") for e in kv_status.values())
    kv_zuletzt_geprueft = ""
    if _geprueft and _geprueft[-1]:
        try:
            from datetime import datetime, timezone
            wann = datetime.fromisoformat(_geprueft[-1].replace("Z", "+00:00"))
            tage = (datetime.now(timezone.utc) - wann).days
            kv_zuletzt_geprueft = ("heute" if tage == 0 else
                                   "gestern" if tage == 1 else
                                   f"vor {tage} Tagen")
        except ValueError:
            kv_zuletzt_geprueft = ""

    kv_mode = settings_store.get("KV_KEY_MODE") or "fallback"
    has_any_local_key = any(
        c.get("has_local_key") or c.get("has_kv_backup")
        for u in smime_users for c in u["certs"]
    )
    has_any_unmigrated_key = any(
        c.get("has_local_key")
        for u in smime_users for c in u["certs"]
    )
    backends = [{**b, "satz": _ca.weg_satz(b)} for b in await _ca.list_backends_aktuell()]
    return templates.TemplateResponse(
        request=request, name="smime.html",
        context={
            "smime_users": smime_users,
            "weg_gruppen": _ca.weg_gruppen(backends),
            "widerruf_gruende": {k: v[1] for k, v in __import__("acme_state").WIDERRUF_GRUENDE.items()},
            "ca_user_config": settings_store.get("CA_USER_CONFIG") or {},
            "bestelltage": _bestelltage, "bestelltage_text": texte.zahl(_bestelltage, "Tag", "Tage"), "vorlauf": _ev.VORLAUF,
            "einwilligungen": {em: __import__("einwilligung").zustand(em) for em in all_emails},
            # Hybrid-Nutzer ohne Anbindung an Exchange lokal: Bezugswege, die das
            # Postfach lesen (CASTLE, Hub), sind gesperrt — mit Grund am Knopf.
            # Dieselbe Prüfung sperrt die Bestellung im Kern (einwilligung.verlangen).
            "bezug_gesperrt": {em: g for em in all_emails
                               if (g := __import__("ews_onprem").bezug_sperre(em))},
            # Bezugsweg je Postfach — EINE Quelle (ca_backends.bezugsweg), statt
            # im Template `ca_cfg.get('backend','assisted_manual')` zu wiederholen.
            "wege": {em: _ca.bezugsweg((settings_store.get("CA_USER_CONFIG") or {}).get(em))
                     for em in all_emails},
            "backends": backends,
            "recipient_certs": smime_store.list_recipient_certs(),
            # Zertifikate, deren Aussteller nicht auf eine bekannte Wurzel
            # zurueckzufuehren ist. Sie sind NICHT im Bestand — an diese
            # Empfaenger geht die Nachricht ueber das Portal, so als laege gar
            # kein Zertifikat vor.
            "wartende_certs": __import__("cert_wartestand").liste(),
            "portal_an": bool(settings_store.get("SECURE_PORTAL_ENABLED")),
            # Altbestand ohne bekannten Aussteller (Nachprüfung v1.10.115) —
            # noch im Bestand, wird benutzt, bis der Administrator entscheidet.
            "durchsicht_certs": __import__("smime_harvest").durchsicht(),
            "active": "smime",
            "cert_expiry": _cert_expiry(),
            "acme_orders": acme_orders,
            "kv_configured": kv_configured,
            "kv_keys": kv_keys,
            "kv_url": _kv.vault_url(),
            "kv_mode": kv_mode,
            "kv_zuletzt_geprueft": kv_zuletzt_geprueft,
            "has_any_local_key": has_any_local_key,
            "has_any_unmigrated_key": has_any_unmigrated_key,
            "gateway_name": _gateway_name(),
        },
    )


@router.post("/api/smime/kv-status/refresh")
async def api_smime_kv_status_refresh(_=Depends(_require_admin)):
    """Refresh Azure Key Vault key-existence status for all S/MIME users (parallel queries)."""
    import smime_store
    import keyvault as _kv
    if not _kv.is_configured():
        return JSONResponse({"ok": False, "detail": "Key Vault nicht konfiguriert"}, status_code=400)
    config_map: dict = settings_store.get("MAILBOX_CONFIG") or {}
    smime_from_config = {
        (key.lower() if "@" in key else (cfg.get("primary") or "").lower())
        for key, cfg in config_map.items() if cfg.get("smime")
    } - {""}
    smime_from_certs = {c["email"] for c in smime_store.list_certs()}
    all_emails = sorted(smime_from_config | smime_from_certs)
    if not all_emails:
        return JSONResponse({"ok": True, "results": {}})
    results_list = await asyncio.gather(*[_kv.key_zustand(em) for em in all_emails])
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # 403/Störung heißt „nicht feststellbar“, nicht „nicht im Tresor“ — None
    # zeigt die Übersicht als unbekannt.
    new_status = {em: {"exists": (True if z == _kv.KEY_VORHANDEN else
                                  False if z == _kv.KEY_FEHLT else None),
                       "zustand": z, "checked": now_iso}
                  for em, z in zip(all_emails, results_list)}
    settings_store.update({"KV_KEY_STATUS": new_status})
    log.info("KV key status refreshed for %d emails", len(all_emails))
    return JSONResponse({"ok": True, "results": new_status})


@router.get("/api/smime/cert/download/{email}/{slot_id}")
async def api_smime_cert_download(email: str, slot_id: str, _=Depends(_require_admin)):
    """Download a signing certificate as DER-encoded .cer file."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    from fastapi.responses import Response as _Response
    import smime_store
    email = urllib.parse.unquote(email).lower().strip()
    cert_path = smime_store.slot_ordner(email, slot_id) / "cert.pem"
    if not cert_path.exists():
        raise HTTPException(404, "Zertifikat nicht gefunden")
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        der_bytes = cert.public_bytes(serialization.Encoding.DER)
        safe_email = email.replace("@", "_").replace(".", "_")
        filename = f"{safe_email}_{slot_id}.cer"
        return _Response(
            content=der_bytes,
            media_type="application/pkix-cert",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception as exc:
        log.error("Cert download error for %s/%s: %s", email, slot_id, exc)
        raise HTTPException(500, str(exc))


@router.post("/api/smime/recipient/upload")
async def api_smime_recipient_upload(
    request: Request,
    user: str = Depends(_require_admin),
    email: str = Form(...),
    cert_file: UploadFile = File(...),
    trotzdem: str = Form(""),
):
    import smime_store
    cert_bytes = await cert_file.read()
    # Accept PEM directly; also try DER → PEM conversion via openssl
    if not cert_bytes.strip().startswith(b"-----"):
        result = await asyncio.to_thread(lambda: subprocess.run(
            ["openssl", "x509", "-inform", "DER", "-outform", "PEM"],
            input=cert_bytes, capture_output=True, timeout=10,
        ))
        if result.returncode != 0:
            raise HTTPException(400, "Ungültige Zertifikatsdatei (weder PEM noch DER)")
        cert_bytes = result.stdout
    try:
        from cryptography import x509
        import trust_store
        lautet = trust_store.zertifikat_adressen(x509.load_pem_x509_certificate(cert_bytes))
        if email.lower().strip() not in lautet and trotzdem != "1":
            return JSONResponse({"ok": False, "andere_adresse": lautet,
                                 "error": str(smime_store.AndereAdresse(email.strip(), lautet))}, status_code=409)
        info = smime_store.store_recipient_cert(email.lower().strip(), cert_bytes,
                                                 herkunft="hochgeladen")
        log.info("Recipient S/MIME cert uploaded for %s by %s", email, user)
        aenderungsprotokoll.merke("Zertifikate", "Empfänger-Zertifikat hochgeladen", email.lower().strip())
        return JSONResponse({"ok": True, "info": info})
    except Exception as exc:
        log.error("Recipient cert upload error: %s", exc)
        raise HTTPException(400, str(exc))


@router.post("/api/smime/recipient/delete/{cert_email}")
async def api_smime_recipient_delete(cert_email: str, user: str = Depends(_require_admin)):
    import smime_store
    smime_store.delete_recipient_cert(cert_email)
    log.info("Recipient S/MIME cert deleted for %s by %s", cert_email, user)
    return JSONResponse({"ok": True})


@router.get("/api/smime/cert/details")
async def api_smime_cert_details(
    email: str, kind: str = "recipient", slot: str = "",
    user: str = Depends(_require_admin),
):
    """Return human-readable cert details for the detail modal (no download)."""
    import smime_store
    from cryptography import x509 as _x509
    from cryptography.x509.oid import NameOID, ExtensionOID
    import hashlib

    if kind == "signing":
        if slot:
            cert_path = smime_store.get_signing_cert_path_for_slot(email, slot)
        else:
            cert_path = smime_store.get_signing_cert_path(email)
    else:
        cert_path = smime_store.get_recipient_cert_path(email) or (smime_store.RECIPIENT_DIR / "nope")

    if not cert_path or not cert_path.exists():
        raise HTTPException(404, "Zertifikat nicht gefunden")

    cert = _x509.load_pem_x509_certificate(cert_path.read_bytes())

    def _dn(name) -> str:
        parts = []
        for oid in (NameOID.COMMON_NAME, NameOID.EMAIL_ADDRESS,
                    NameOID.ORGANIZATION_NAME, NameOID.COUNTRY_NAME):
            attrs = name.get_attributes_for_oid(oid)
            if attrs:
                parts.append(attrs[0].value)
        return ", ".join(parts) if parts else name.rfc4514_string()

    import smime_schluessel
    key_info = smime_schluessel.beschreibung(cert.public_key())   # „RSA 3072 Bit“ / „EC P-256“

    der = cert.public_bytes(__import__("cryptography").hazmat.primitives.serialization.Encoding.DER)
    # Fingerabdruck zur Anzeige (wie Windows ihn nennt), kein Schutzzweck.
    sha1 = ":".join(f"{b:02X}" for b in hashlib.sha1(der, usedforsecurity=False).digest())

    san_emails: list[str] = []
    try:
        san = cert.extensions.get_extension_for_oid(ExtensionOID.SUBJECT_ALTERNATIVE_NAME)
        san_emails = san.value.get_values_for_type(_x509.RFC822Name)
    except Exception:
        pass

    from datetime import timezone
    try:
        not_after = cert.not_valid_after_utc
        not_before = cert.not_valid_before_utc
    except AttributeError:
        not_after = cert.not_valid_after.replace(tzinfo=timezone.utc)
        not_before = cert.not_valid_before.replace(tzinfo=timezone.utc)

    return JSONResponse({
        "subject":  _dn(cert.subject),
        "issuer":   smime_store._friendly_issuer(cert, full=True),
        "san":      san_emails,
        "serial":   format(cert.serial_number, "X"),
        "not_before": not_before.strftime("%d.%m.%Y"),
        "not_after":  not_after.strftime("%d.%m.%Y"),
        "key":      key_info,
        "sha1":     sha1,
    })


@router.get("/api/smime/ca-config")
async def api_ca_config_get(user: str = Depends(_require_admin)):
    import ca_backends as _ca
    return JSONResponse({
        "config": settings_store.get("CA_USER_CONFIG") or {},
        "backends": await _ca.list_backends_aktuell(),
    })


@router.post("/api/smime/ca-config/{email}")
async def api_ca_config_save(email: str, request: Request, user: str = Depends(_require_admin)):
    data = await request.json()
    schluessel = email.lower().strip()
    war_an, vorher = False, ""

    def _setzen(cfg):
        nonlocal war_an, vorher
        import ca_backends as _ca
        bisher = cfg.get(schluessel) or {}
        war_an = bisher.get("auto_renew") is True
        vorher = _ca.bezugsweg(bisher)
        cfg[schluessel] = _neuer_eintrag(data, bisher)
    settings_store.aendern("CA_USER_CONFIG", _setzen, nur_bei_aenderung=False)
    # Alles andere aus diesem Aufruf (Automatisch erneuern …) meldet der Einstellungsspeicher je Feld.
    if vorher != (neu := data.get("backend", "assisted_manual")):
        await asyncio.to_thread(aenderungsprotokoll.merke, "Zertifikate", "Bezugsweg geändert", schluessel,
                                alt=_weg_name(vorher), neu=_weg_name(neu))
    folge = await _gleich_erneuern(schluessel) if data.get("auto_renew") and not war_an else ""
    return JSONResponse({"ok": True, "folge": folge})


def _weg_name(weg: str) -> str:
    """Bezugsweg fürs Änderungsprotokoll: Name ohne Preis, dazu „über den Hub“, wenn derselbe Anbieter auch direkt ginge."""
    import ca_backends as _ca
    if not weg:
        return "keiner"
    b = _ca.get_backend(weg)
    name = b.get_kurzname() if b.get_name() == weg else ""          # unbekannter Weg fiele still auf „selbst besorgen“
    return (name or weg) + (" über den Hub" if name and weg.startswith("hub:") else "")


async def _gleich_erneuern(email: str) -> str:
    """Kurz vor dem Ablauf eingeschaltet oder eingewilligt: nicht auf den Tageslauf warten. Gespeichert ist da schon;
    scheitert der Anstoß, versucht es der Tageslauf."""
    import scheduler
    try:
        return await asyncio.to_thread(scheduler.gleich_erneuern, email)
    except Exception as exc:                              # noqa: BLE001
        log.error("Erneuerung für %s nicht gleich angestoßen: %s", email, exc)
        return ""


def _neuer_eintrag(data: dict, bisher: dict) -> dict:
    return {
        "backend": data.get("backend", "assisted_manual"),
        "portal_url": (data.get("portal_url") or "").strip(),
        "notify_user": bool(data.get("notify_user", False)),
        "auto_renew": bool(data.get("auto_renew", False)),
        # ⚠️ Nur überschreiben, wenn das Feld auch geschickt wurde. Dieser Aufbau
        # erzeugt den Eintrag NEU; ein pauschales `data.get("staging", False)`
        # setzte das Flag bei jedem Speichern auf falsch, denn die Oberfläche
        # sendet es nicht (die Testumgebung ist ein eigener Bezugsweg). Ein
        # Altbestand stellte damit still auf echte Zertifikate um, bevor
        # `migriere_staging_flag()` ihn überführen kann.
        "staging": (bool(data["staging"]) if "staging" in data
                    else bool(bisher.get("staging", False))),
        # `auto_confirm` entfällt (seit v1.10.35): Ob das Gateway im Namen des
        # Inhabers lesen und bestätigen darf, hält `einwilligung` fest — mit
        # Umfang, Zeitpunkt und wer eingewilligt hat. Ein Haken hier wäre ein
        # zweiter Ort für dieselbe Frage.
    }


@router.post("/api/smime/renewal/token/{email}")
async def api_renewal_token_generate(email: str, user: str = Depends(_require_admin)):
    import selfservice, scheduler
    token = selfservice.generate_token(email)
    gw_url = scheduler._get_gateway_url()
    return JSONResponse({
        "ok": True,
        "token": token,
        "url": f"{gw_url}/smime/renew/{token}",
        "expires_days": selfservice.TOKEN_TTL_DAYS,
    })




@router.post("/api/smime/renewal/notify/{email}")
async def api_renewal_notify(email: str, user: str = Depends(_require_admin)):
    import smime_store, selfservice, notification, scheduler
    certs = smime_store.list_user_certs(email)
    if not certs:
        raise HTTPException(400, "Kein Zertifikat für diesen Benutzer vorhanden")
    c = next((x for x in certs if x.get("is_default")), certs[0])
    ca_cfg: dict = (settings_store.get("CA_USER_CONFIG") or {}).get(email, {})
    token = selfservice.generate_token(email)
    gw_url = scheduler._get_gateway_url()
    upload_url = f"{gw_url}/smime/renew/{token}"
    ok = await asyncio.to_thread(lambda: notification.send_renewal_notification_to_user(
        user_email=email,
        cert_info=c,
        upload_url=upload_url,
        backend_name=ca_cfg.get("backend", "assisted_manual"),
        user_config=ca_cfg,
    ))
    if not ok:
        raise HTTPException(500, "Benachrichtigung konnte nicht gesendet werden")
    return JSONResponse({"ok": True, "upload_url": upload_url})


@router.get("/smime/renew/{token}", response_class=HTMLResponse)
async def smime_selfservice_page(token: str, request: Request):
    import selfservice, smime_store
    email = selfservice.validate_token(token)
    if not email:
        return templates.TemplateResponse(request=request, name="smime_link_abgelaufen.html", status_code=403, context={})
    certs = smime_store.list_user_certs(email)
    current_cert = next((c for c in certs if c.get("is_default")), certs[0] if certs else None)
    return templates.TemplateResponse(
        request=request, name="smime_selfservice.html",
        context={"email": email, "token": token, "current_cert": current_cert, "firma": portal_store.firmenname(),
                 "bis": settings_store.ortsdatum((selfservice.get_token_info(email) or {}).get("expires", ""))},
    )


@router.post("/api/smime/renew/{token}")
async def api_smime_selfservice_upload(
    token: str,
    request: Request,
    p12_file: UploadFile = File(...),
    password: str = Form(""),
):
    import selfservice, smime_store, notification
    email = selfservice.validate_token(token)
    if not email:
        raise HTTPException(403, "Link abgelaufen oder ungültig")
    _ueber_link(email, "Link zum Hochladen")
    try:
        p12_bytes = await p12_file.read()
        with zertifikat_herkunft.als(zertifikat_herkunft.UEBER_LINK):
            info = smime_store.store_p12_slot(email, p12_bytes, password)
        log.info("Self-service cert upload for %s (slot %s)", email, info.get("slot_id"))
        if settings_store.get("NOTIFY_CERT_RENEWAL") is not False:
            await asyncio.to_thread(notification.send_cert_renewal_success, email, info)
        return JSONResponse({"ok": True, "info": info})
    except ValueError as exc:
        if settings_store.get("NOTIFY_CERT_RENEWAL") is not False:
            await asyncio.to_thread(notification.send_cert_renewal_failure, email, str(exc))
        raise HTTPException(400, str(exc))
    except Exception as exc:
        log.error("Self-service upload error for %s: %s", email, exc)
        if settings_store.get("NOTIFY_CERT_RENEWAL") is not False:
            await asyncio.to_thread(notification.send_cert_renewal_failure, email, str(exc))
        raise HTTPException(500, str(exc))


@router.get("/api/smime/renewal/status/{email}")
async def api_acme_status(email: str, user: str = Depends(_require_admin)):
    import acme_state
    order = acme_state.get_order(email.lower().strip())
    if not order:
        return JSONResponse({"active": False})
    return JSONResponse({
        "active": True,
        "status": order.get("status"),
        "error": order.get("error"),
        "detail": order.get("error_detail"),
        "created": order.get("created"),
    })


@router.post("/api/smime/renewal/clear/{email}")
async def api_acme_clear_order(email: str, user: str = Depends(_require_admin)):
    import acme_state
    acme_state.clear_order(email)
    log.info("ACME order cleared for %s by %s", email, user)
    return JSONResponse({"ok": True})


@router.post("/api/smime/renewal/initiate/{email}")
async def api_acme_initiate(request: Request, email: str, user: str = Depends(_require_admin)):
    import ca_backends as _ca
    import acme_state as _acme_state
    import hub_client
    email = email.lower().strip()
    try:
        body = await request.json()
    except Exception:
        body = {}
    ca_cfg: dict = (settings_store.get("CA_USER_CONFIG") or {}).get(email, {})
    backend_name = _ca.bezugsweg(ca_cfg)
    gezeigt = str((body if isinstance(body, dict) else {}).get("bezugsweg") or "")
    if gezeigt and gezeigt != backend_name:
        raise HTTPException(409, "Der gewählte Bezugsweg ist noch nicht gespeichert. Speichere ihn und bestelle dann erneut.")
    backend = _ca.get_backend(backend_name)
    if not backend.can_auto_renew():
        raise HTTPException(400, f"Der Bezugsweg „{backend_name}“ bestellt nicht selbst — unter „…“ einen anderen wählen")

    # Guard: a mailbox must be activated for S/MIME before it may obtain a cert
    # (clean 400 here; also enforced in initiate_acme_order so nothing bypasses it).
    import mailbox_match
    if not mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, email).get("smime"):
        raise HTTPException(400, f"Postfach {email} ist nicht für S/MIME aktiviert — "
                                 f"erst das Postfach für S/MIME aktivieren, dann Zertifikat beziehen.")

    # If there's already a waiting_challenge order, restart the mailbox poller
    # instead of creating a redundant CASTLE order.
    existing = _acme_state.get_order(email)
    if existing and existing.get("status") == "waiting_challenge":
        import asyncio
        asyncio.create_task(_acme_state._poll_mailbox_for_challenge(email))
        log.info("ACME mailbox poll restarted for %s by %s (order already placed)", email, user)
        return JSONResponse({"ok": True, "resumed": True})

    try:
        with zertifikat_herkunft.als(zertifikat_herkunft.VON_HAND):
            await backend.initiate_renewal(email, ca_cfg, extra=body)
        log.info("ACME renewal initiated for %s by %s (%s)", email, user, backend_name)
        # Kam der Weg aus der Vorgabe, am Postfach festhalten: Verlängerung und
        # Anzeige sollen später denselben Weg sehen, auch wenn die Vorgabe wechselt.
        if not ca_cfg.get("backend"):
            def _weg_festhalten(alle):
                alle[email] = {**(alle.get(email) or {}), "backend": backend_name}
            settings_store.aendern("CA_USER_CONFIG", _weg_festhalten, nur_bei_aenderung=False)
        return JSONResponse({"ok": True})
    except _acme_state.EinwilligungFehlt as exc:
        # Kein Fehler, sondern eine Entscheidung: Die Oberfläche bietet an,
        # bewusst als Administrator einzuwilligen oder den Inhaber zu fragen.
        return JSONResponse({"ok": False, "einwilligung_fehlt": True, "error": str(exc)},
                            status_code=409)
    except _acme_state.EnrollmentNotAllowed as exc:
        raise HTTPException(400, str(exc))
    except __import__("hub_orders").BestellungLaeuft as exc:
        raise HTTPException(409, str(exc))
    except hub_client.ZahlungGescheitert as exc:
        # Kein Serverfehler: Der Text nennt, was am Zahlungsmittel zu tun ist.
        raise HTTPException(402, str(exc))
    except hub_client.GrossauftragAbgelehnt as exc:
        # Kein Serverfehler und kein Fall für die Karte: Der Hub-Betreiber stellt eine Rechnung.
        raise HTTPException(409, str(exc))
    except hub_client.ZustimmungFehlt as exc:
        # Kein Serverfehler: Der Text nennt, welche Bedingungen gelten und wo man zustimmt.
        log.info("Bestellung für %s wartet auf eine Zustimmung: %s", email, exc)
        raise HTTPException(409, str(exc))
    except Exception as exc:
        log.error("ACME initiate failed for %s: %s", email, exc)
        raise HTTPException(500, str(exc))


def _anfrage_hindernis(email: str, weg: str) -> str:
    """Warum die Zustimmung des Inhabers gerade zu nichts führte, sonst "". Eine Mail bekäme er trotzdem: Die Seite
    zeigt auch Postfächer, die nur noch ein altes Zertifikat haben."""
    import ca_backends as _ca
    import mailbox_match
    if not mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, email).get("smime"):
        return "Nicht angefragt: Das Postfach ist nicht für S/MIME aktiviert. Schalte es erst unter „Postfächer“ ein."
    b = _ca.get_backend(weg)
    if not b.can_auto_renew() or not b.is_ready():
        return "Nicht angefragt: Der Bezugsweg kann gerade nicht bestellen. Wähle oben einen anderen."
    return ""


@router.post("/api/smime/einwilligung/{email}")
async def api_einwilligung(request: Request, email: str, user: str = Depends(_require_admin)):
    """Einwilligung für ein Postfach: als Administrator erteilen, beim
    Postfachinhaber per Mail anfragen, oder widerrufen.

    `admin` ist eine bewusste Erklärung des Administrators (die Oberfläche
    nennt den Umfang im Dialog); festgehalten wird, wer und wann.
    """
    import ca_backends as _ca
    import einwilligung
    email = email.lower().strip()
    data = await request.json()
    aktion = (data.get("aktion") or "").strip()
    vorher = einwilligung.zustand_text(email)

    async def _festhalten(was: str = "Einwilligung bearbeitet") -> None:
        await asyncio.to_thread(aenderungsprotokoll.merke, "Zertifikate", was, email, alt=vorher, neu=einwilligung.zustand_text(email))
    if aktion == "admin":
        einwilligung.erteilen(email, f"admin:{user}")
        await _festhalten()
        return JSONResponse({"ok": True, "folge": await _gleich_erneuern(email), **einwilligung.zustand(email)})
    if aktion == "widerrufen":
        einwilligung.widerrufen(email, von=user)
        await _festhalten()
        return JSONResponse({"ok": True, **einwilligung.zustand(email)})
    if aktion == "anfragen":
        weg = _ca.bezugsweg((settings_store.get("CA_USER_CONFIG") or {}).get(email))
        grund = _anfrage_hindernis(email, weg)
        if grund:
            return JSONResponse({"ok": False, "error": grund}, status_code=409)
        ok = await asyncio.to_thread(lambda: einwilligung.anfrage_senden(
            email, weg, (data.get("ca_terms_accepted_at") or "").strip(),
            von=f"admin:{user}", erneut=True))
        await _festhalten("Einwilligung bearbeitet" if ok else "Einwilligung angefragt – Mail nicht versendet")
        if not ok:
            return JSONResponse({"ok": False, "error": "Die Mail an den Postfachinhaber ging nicht hinaus — "
                                                       "siehe Protokoll (Absender für Benachrichtigungen?)."})
        return JSONResponse({"ok": True, **einwilligung.zustand(email)})
    raise HTTPException(400, "aktion: admin, anfragen oder widerrufen")


def _ueber_link(email: str, link: str) -> None:
    """Handelnder im Änderungsprotokoll, wenn niemand angemeldet ist: das Postfach, an das der Link ging. Erst rufen, wenn der Link
    gilt, und vor der Änderung, damit auch die Zeilen des Einstellungsspeichers den Namen tragen."""
    aenderungsprotokoll.wer(f"{email} (über den {link})", "link")


def _einwilligung_seite(request: Request, zustand: str, **werte) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="einwilligung.html",
                                      context={"zustand": zustand, "firma": portal_store.firmenname(), **werte})


def _einwilligung_werte(a: dict) -> dict:
    """Was Seite und Antwort vom Bezugsweg der Anfrage wissen müssen."""
    import ca_backends as _ca
    import ca_mails
    import einwilligung
    import erneuerung_vorankuendigung
    import mitarbeiter
    weg = _ca.get_backend(a.get("anbieter", ""))
    # `bestellung_ab` steht nur in Anfragen, die zugleich eine Verlängerung ankündigen.
    ablauf = erneuerung_vorankuendigung.aktueller_ablauf(a["email"]) if a.get("bestellung_ab") else ""
    return {"email": a["email"], "ca": weg.get_kurzname() or "der Zertifizierungsstelle", "pruefweg": weg.pruefweg(),
            "abschlussmail": ca_mails.fasst_zusammen(weg), "ablauf": ablauf, "ab": einwilligung.bestellung_erst_ab(a),
            "widerruf_wo": mitarbeiter.seite() if self_service_rolle(a["email"]) else "", **pruefung_text(weg)}


@router.get("/einwilligung/{token}", response_class=HTMLResponse)
async def einwilligung_seite(request: Request, token: str):
    """Bestätigungsseite für den Postfachinhaber. ⚠️ GET ändert nichts — Mail-
    Scanner öffnen Links vorab; zugestimmt wird nur per POST."""
    import einwilligung
    a = einwilligung.anfrage_lesen(token)
    if not a:
        return _einwilligung_seite(request, "ungueltig")
    return _einwilligung_seite(request, "frage", token=token, **_einwilligung_werte(a))


@router.post("/einwilligung/{token}", response_class=HTMLResponse)
async def einwilligung_antwort(request: Request, token: str):
    """Antwort des Postfachinhabers. Der Knopf „Zustimmen“ gilt für beide Punkte, die über ihm stehen: Einzeln
    nützte keiner etwas. Danach startet die Bestellung von selbst (sie war nur an der Einwilligung gescheitert)."""
    import asyncio
    import urllib.parse as _up
    import ca_backends as _ca
    import einwilligung
    form = _up.parse_qs((await request.body()).decode("utf-8", "replace"))
    antwort = (form.get("antwort", [""])[0]).strip()
    vorab = einwilligung.anfrage_lesen(token)
    if not vorab:
        return _einwilligung_seite(request, "ungueltig")
    werte = _einwilligung_werte(vorab)
    a = einwilligung.anfrage_beantworten(token, zustimmung=(antwort == "ja"))
    if not a:
        return _einwilligung_seite(request, "ungueltig")
    # Kein angemeldetes Konto, aber der Link ging nur an dieses Postfach. Gilt auch für die Bestellung, die daraus folgt.
    _ueber_link(a["email"], "Einwilligungslink")
    await asyncio.to_thread(aenderungsprotokoll.merke, "Zertifikate", "Einwilligung über den Link: "
                            + ("zugestimmt" if antwort == "ja" else "abgelehnt"), a["email"])
    if antwort != "ja":
        import notification
        asyncio.create_task(asyncio.to_thread(notification.send_einwilligung_abgelehnt, a["email"],
                                              _ca.get_backend(a.get("anbieter", "")).get_kurzname()))
        return _einwilligung_seite(request, "abgelehnt", email=a["email"])

    if werte["ab"]:                        # mit der Ankündigung gefragt: Am Bestelltag bestellt der Tageslauf
        return _einwilligung_seite(request, "zugestimmt", **werte)

    async def _bestellen():
        email, weg = a["email"], a.get("anbieter", "")
        try:
            import mailbox_match
            if not mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, email).get("smime"):
                log.warning("Nach Zustimmung nicht bestellt: %s ist nicht für S/MIME aktiviert", email)
                return
            cfg = dict((settings_store.get("CA_USER_CONFIG") or {}).get(email) or {})
            if not cfg.get("backend") and weg:
                cfg["backend"] = weg

                def _weg_ergaenzen(alle):
                    eintrag = dict(alle.get(email) or {})
                    if not eintrag.get("backend"):
                        eintrag["backend"] = weg
                        alle[email] = eintrag
                settings_store.aendern("CA_USER_CONFIG", _weg_ergaenzen)
            # Hat die Verlängerung gefragt, ist es weiter eine automatische Erneuerung, nur einen Tag später.
            with zertifikat_herkunft.als(zertifikat_herkunft.AUTOMATISCH if a.get("von") == "verlaengerung"
                                         else zertifikat_herkunft.NACH_ZUSTIMMUNG):
                await _ca.get_backend(cfg.get("backend") or weg).initiate_renewal(
                    email, cfg, extra={"ca_terms_accepted_at": a.get("terms_at", "")})
            log.info("Bestellung nach Zustimmung des Inhabers gestartet: %s (%s)", email, weg)
        except Exception as exc:                          # noqa: BLE001
            log.error("Bestellung nach Zustimmung für %s gescheitert: %s", email, exc)
    asyncio.create_task(_bestellen())
    return _einwilligung_seite(request, "zugestimmt", **werte)


@router.get("/erneuerung/abwahl/{token}", response_class=HTMLResponse)
async def erneuerung_abwahl_seite(request: Request, token: str):
    """Link aus der Ankündigung der automatischen Verlängerung
    (erneuerung_vorankuendigung.py). ⚠️ GET ändert nichts — Mail-Scanner öffnen
    Links vorab; abgeschaltet wird nur per POST."""
    import erneuerung_vorankuendigung as ev
    import ca_backends as _ca
    e = ev.abwahl_lesen(token)
    # Kurzer Name des Wegs, der bestellt; die Ankündigung trägt die lange Beschriftung mit Preis und Umgebung.
    anbieter = (_ca.get_backend(_ca.bezugsweg((settings_store.get("CA_USER_CONFIG") or {}).get(e["email"]))).get_kurzname()
                if e and e.get("anbieter") else "")
    if not e:
        return templates.TemplateResponse(request=request, name="erneuerung_abwahl.html",
                                          context={"zustand": "ungueltig", "firma": portal_store.firmenname()})
    return templates.TemplateResponse(request=request, name="erneuerung_abwahl.html", context={
        "zustand": "frage", "token": token, "email": e["email"], "ablauf": e.get("ablauf", ""),
        "ab": e.get("bestellung_ab", ""), "anbieter": anbieter, "firma": portal_store.firmenname()})


@router.post("/erneuerung/abwahl/{token}", response_class=HTMLResponse)
async def erneuerung_abwahl(request: Request, token: str):
    """Automatische Verlängerung für das Postfach abschalten (einmalig)."""
    import erneuerung_vorankuendigung as ev
    if vorab := ev.abwahl_lesen(token):
        _ueber_link(vorab["email"], "Abwahl-Link")
    e = ev.abwahl_ausfuehren(token)
    if e:
        aenderungsprotokoll.merke("Zertifikate", "Automatische Verlängerung über den Link abgewählt", e["email"])
    return templates.TemplateResponse(request=request, name="erneuerung_abwahl.html", context={
        "zustand": "abgeschaltet" if e else "ungueltig", "email": (e or {}).get("email", ""), "firma": portal_store.firmenname()})


@router.post("/api/smime/keyvault/migrate/{email}")
async def api_keyvault_migrate(email: str, _: str = Depends(_require_admin)):
    """Migrate active S/MIME private key slot to Azure Key Vault."""
    import smime_store
    email = email.lower().strip()
    result = await smime_store.migrate_key_to_keyvault(email)
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    log.info("S/MIME key migrated to Key Vault for %s slot %s (key_id=%s)", email, result.get("slot_id"), result.get("key_id"))
    return JSONResponse(result)


@router.post("/api/smime/keyvault/migrate/{email}/{slot_id}")
async def api_keyvault_migrate_slot(email: str, slot_id: str, _: str = Depends(_require_admin)):
    """Migrate a specific S/MIME cert slot's private key to Azure Key Vault."""
    import smime_store
    email = email.lower().strip()
    result = await smime_store.migrate_key_to_keyvault(email, slot_id=slot_id)
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    log.info("S/MIME key migrated to Key Vault for %s slot %s (key_id=%s)", email, slot_id, result.get("key_id"))
    return JSONResponse(result)


@router.get("/api/smime/backup-key/{email}/{slot_id}")
async def api_smime_backup_key_download(
    email: str, slot_id: str, _: str = Depends(_require_admin)
):
    """Download the local backup key (key.pem.bak or key.pem) for a cert slot.
    If the key is unencrypted and SMIME_KEY_PASSWORD is set, encrypt on the fly before download."""
    from fastapi.responses import Response as _Resp

    if settings_store.get("KV_KEY_MODE") == "strict":
        raise HTTPException(403, "Backup-Download im Strict-Modus deaktiviert")

    email = email.lower().strip()
    slot_dir = _smime_store.slot_ordner(email, slot_id)

    bak = slot_dir / "key.pem.bak"
    key = slot_dir / "key.pem"
    if bak.exists():
        key_bytes = bak.read_bytes()
    elif key.exists():
        key_bytes = key.read_bytes()
    else:
        raise HTTPException(404, "Kein lokaler Schlüssel für diesen Slot vorhanden")

    # Encrypt on-the-fly if the file is plaintext PEM and a password is configured
    pw = _smime_store.schluessel_passwort()
    if pw and b"ENCRYPTED" not in key_bytes:
        try:
            from cryptography.hazmat.primitives.serialization import (
                load_pem_private_key, Encoding, PrivateFormat, BestAvailableEncryption
            )
            loaded = load_pem_private_key(key_bytes, password=None)
            key_bytes = loaded.private_bytes(
                Encoding.PEM, PrivateFormat.TraditionalOpenSSL,
                BestAvailableEncryption(pw.encode())
            )
        except Exception as exc:
            log.warning("Could not encrypt backup key for %s/%s on download: %s", email, slot_id, exc)

    safe_email = email.replace("@", "_at_").replace(".", "_")
    filename = f"smime-backup-{safe_email}-{slot_id[:8]}.pem"
    log.info("Backup key downloaded for %s slot %s by admin", email, slot_id)
    return _Resp(
        content=key_bytes,
        media_type="application/x-pem-file",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/smime/backup-all-keys")
async def api_smime_backup_all_keys(_: str = Depends(_require_admin)):
    """Download a ZIP of all local key files (key.pem + key.pem.bak), encrypted where needed."""
    import io
    import zipfile
    from fastapi.responses import Response as _Resp

    if settings_store.get("KV_KEY_MODE") == "strict":
        raise HTTPException(403, "Backup-Download im Strict-Modus deaktiviert")

    # Pfad aus dem Modul, nicht erneut verdrahtet: smime_store.SMIME_DIR ist
    # die eine Quelle.
    smime_dir = _smime_store.SMIME_DIR
    pw = _smime_store.schluessel_passwort()

    buf = io.BytesIO()
    count = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for user_dir in sorted(smime_dir.iterdir()):
            if not user_dir.is_dir() or user_dir.name == "recipients":
                continue
            certs_dir = user_dir / "certs"
            if not certs_dir.exists():
                continue
            for slot_dir in sorted(certs_dir.iterdir()):
                if not slot_dir.is_dir():
                    continue
                for fname in ("key.pem", "key.pem.bak"):
                    key_path = slot_dir / fname
                    if not key_path.exists():
                        continue
                    key_bytes = key_path.read_bytes()
                    if pw and b"ENCRYPTED" not in key_bytes:
                        try:
                            from cryptography.hazmat.primitives.serialization import (
                                load_pem_private_key, Encoding, PrivateFormat, BestAvailableEncryption,
                            )
                            loaded = load_pem_private_key(key_bytes, password=None)
                            key_bytes = loaded.private_bytes(
                                Encoding.PEM, PrivateFormat.TraditionalOpenSSL,
                                BestAvailableEncryption(pw.encode()),
                            )
                        except Exception as exc:
                            log.warning("backup-all: could not encrypt %s: %s", key_path, exc)
                    safe_email = user_dir.name.replace("@", "_at_")
                    zf.writestr(f"{safe_email}/{slot_dir.name}/{fname}", key_bytes)
                    count += 1

    if count == 0:
        raise HTTPException(404, "Keine lokalen Schlüsseldateien vorhanden")

    buf.seek(0)
    log.info("Bulk key backup downloaded by admin (%d files)", count)
    return _Resp(
        content=buf.read(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="smime-key-backup.zip"'},
    )


@router.post("/api/smime/migrate-all-to-keyvault")
async def api_smime_migrate_all(request: Request, _: str = Depends(_require_admin)):
    """Migrate all local key.pem files to Azure Key Vault (creates key.pem.bak in fallback mode)."""
    import smime_store
    import keyvault as _kv

    if not _kv.is_configured():
        raise HTTPException(400, "Azure Key Vault ist nicht konfiguriert")

    # Pfad aus dem Modul, nicht erneut verdrahtet: smime_store.SMIME_DIR ist
    # die eine Quelle.
    smime_dir = _smime_store.SMIME_DIR
    results = []
    for user_dir in sorted(smime_dir.iterdir()):
        if not user_dir.is_dir() or user_dir.name == "recipients":
            continue
        certs_dir = user_dir / "certs"
        if not certs_dir.exists():
            continue
        email = user_dir.name
        for slot_dir in sorted(certs_dir.iterdir()):
            if not slot_dir.is_dir():
                continue
            if not (slot_dir / "key.pem").exists():
                continue
            slot_id = slot_dir.name
            result = await smime_store.migrate_key_to_keyvault(email, slot_id=slot_id)
            results.append({"email": email, "slot_id": slot_id, **result})
            log.info("bulk migrate: %s/%s → %s", email, slot_id, "ok" if result["ok"] else result.get("error"))

    ok_count = sum(1 for r in results if r["ok"])
    return JSONResponse({"ok": True, "migrated": ok_count, "total": len(results), "results": results})




@router.get("/api/smime/recipient/download/{cert_email}")
async def api_smime_recipient_download(cert_email: str, user: str = Depends(_require_admin)):
    import smime_store
    from fastapi.responses import Response
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    p = smime_store.get_recipient_cert_path(cert_email)
    if not p or not p.exists():
        raise HTTPException(404, "Zertifikat nicht gefunden")
    cert = x509.load_pem_x509_certificate(p.read_bytes())
    der_bytes = cert.public_bytes(Encoding.DER)
    safe_name = cert_email.replace("/", "_").replace("..", "_")
    return Response(
        content=der_bytes,
        media_type="application/pkix-cert",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.cer"'},
    )


@router.get("/api/smime/wartend")
async def api_smime_wartend(_=Depends(_require_admin)):
    import cert_wartestand
    return JSONResponse({"wartend": cert_wartestand.liste()})


@router.post("/api/smime/wartend/{fingerabdruck}/freigeben")
async def api_smime_wartend_freigeben(fingerabdruck: str, request: Request,
                                      _=Depends(_require_admin)):
    """Ein wartendes Zertifikat uebernehmen.

    `auch_aussteller` merkt sich zusaetzlich dessen Zertifizierungsstelle — dann
    warten kuenftige Zertifikate derselben Stelle nicht mehr. Das ist der
    uebliche Fall; die Einzelfreigabe bleibt fuer Stellen, deren Zertifikat sich
    gar nicht ermitteln laesst.
    """
    import cert_wartestand
    try:
        daten = await request.json()
    except Exception:
        daten = {}
    ergebnis = await asyncio.to_thread(cert_wartestand.freigeben, fingerabdruck,
                                       bool(daten.get("auch_aussteller")))
    if not ergebnis.get("ok"):
        fehler = ergebnis.get("fehler") or "nicht gefunden"
        raise HTTPException(409 if fehler.startswith("nicht freigebbar") else 404, fehler)
    return JSONResponse(ergebnis)


@router.delete("/api/smime/wartend/{fingerabdruck}")
async def api_smime_wartend_verwerfen(fingerabdruck: str, _=Depends(_require_admin)):
    import cert_wartestand
    if not cert_wartestand.verwerfen(fingerabdruck):
        raise HTTPException(404, "nicht gefunden")
    return JSONResponse({"ok": True})


@router.get("/api/smime/aussteller")
async def api_smime_aussteller(_=Depends(_require_admin)):
    """Freigegebene Aussteller: eigene und ab Werk gesetzte, auch entfernte."""
    import trust_store
    return JSONResponse({"aussteller": trust_store.freigaben_liste()})


@router.get("/api/smime/aussteller/{fingerabdruck}/folgen")
async def api_smime_aussteller_folgen(fingerabdruck: str, _=Depends(_require_admin)):
    """Was am Entfernen hängt, für die Rückfrage: Bezugsweg und Zertifikate der Postfächer."""
    import trust_store
    return JSONResponse({"folgen": await asyncio.to_thread(trust_store.folgen, fingerabdruck)})


@router.post("/api/smime/aussteller/{fingerabdruck}/freigeben")
async def api_smime_aussteller_wieder_freigeben(fingerabdruck: str, _=Depends(_require_admin)):
    """Einen entfernten Aussteller ab Werk wieder freigeben. Andere kommen nur über ein wartendes Zertifikat hinein."""
    import trust_store
    fp = fingerabdruck.upper()
    if fp not in trust_store.AB_WERK:
        raise HTTPException(404, "nicht gefunden")
    trust_store.freigeben(fp, trust_store.AB_WERK[fp])
    return JSONResponse({"ok": True})


@router.delete("/api/smime/aussteller/{fingerabdruck}")
async def api_smime_aussteller_zuruecknehmen(fingerabdruck: str, _=Depends(_require_admin)):
    import trust_store
    if not trust_store.freigabe_zuruecknehmen(fingerabdruck):
        raise HTTPException(404, "nicht gefunden")
    return JSONResponse({"ok": True})


@router.post("/api/smime/durchsicht")
async def api_smime_durchsicht(request: Request, _=Depends(_require_admin)):
    """Altbestand ohne bekannten Aussteller: behalten oder entfernen."""
    import smime_harvest
    try:
        daten = await request.json()
    except Exception:
        daten = {}
    if not smime_harvest.durchsicht_entscheiden(str(daten.get("adresse") or ""),
                                                 bool(daten.get("behalten"))):
        raise HTTPException(404, "nicht in der Durchsicht")
    return JSONResponse({"ok": True})


# ── Offene Bestellung bei einer Zertifizierungsstelle ────────────────────────
# ⚠️ Eine laufende Bestellung muss in der Oberfläche sichtbar sein. Wer bestellt
# hat, sieht noch kein Zertifikat — und muss unterscheiden können zwischen
# „wartet auf meine Bestätigung", „wartet auf die Zertifizierungsstelle" und
# „fehlgeschlagen" (etwa: Bestellung liegt bei der Zertifizierungsstelle, die
# Bestätigungsmail im Postfach).

_WARTET_AUF_BESTAETIGUNG = {"submitted", "pending", "waiting"}


@router.post("/api/smime/hub-order/{email}/abholen")
async def api_hub_order_abholen(email: str, user: str = Depends(_require_admin)):
    """Ein bereitliegendes Zertifikat sofort einspielen.

    Sonst spielt es erst der nächste Takt des Servers ein (hub_orders.nachfassen,
    nach einer Stunde alle 15 Minuten).

    `poll_all()` ist idempotent — es holt genau die Vorgänge, die offen sind, und
    entfernt sie danach. Ein zusätzlicher Aufruf schadet deshalb nicht.
    """
    import hub_orders
    fertig = await hub_orders.poll_all(email.strip().lower())
    return JSONResponse({"ok": True, "eingespielt": fertig})


@router.get("/api/smime/hub-order/{email}")
async def api_hub_order_status(email: str, user: str = Depends(_require_admin)):
    """Zustand der offenen Bestellung eines Postfachs — frisch beim Hub geholt.

    Bewusst live abgefragt statt aus dem lokalen Datensatz beantwortet: Der
    lokale Datensatz kennt nur, was beim letzten Abholen bekannt war, und der
    läuft alle 15 Minuten. Wer gerade auf „Bestätigen" geklickt hat, will die
    Wirkung nicht eine Viertelstunde später sehen.
    """
    import hub_orders, hub_client

    adresse = (email or "").strip().lower()
    offen = [m for m in hub_orders.list_pending()
             if (m.get("email") or "").lower() == adresse]
    if not offen:
        # Zuletzt beendet (abgelehnt/storniert)? Dann das sagen, statt die
        # Anzeige kommentarlos verschwinden zu lassen.
        return JSONResponse({"ok": True, "aktiv": False, "beendet": hub_orders.letztes_ende(adresse)})

    meta = sorted(offen, key=lambda m: m.get("created") or "")[-1]
    if hub_orders.ist_vorab(meta):
        # Noch keine Kennung vom Hub: nachfragen (bestellt nie) und den neuen Stand zeigen.
        if await hub_orders.vorab_klaeren(meta) != "offen":
            return await api_hub_order_status(email, user)
        return JSONResponse({"ok": True, "aktiv": True, "status": "geprueft", "anbieter": meta.get("provider", ""),
                             "seit": meta.get("created", ""), "alter_tage": hub_orders.alter_tage(meta)})
    order_id = meta["order_id"]
    alter = hub_orders.alter_tage(meta)
    try:
        res = await hub_client.cert_get_order(order_id)
    except Exception as exc:
        log.warning("Hub-Bestellung %s nicht abfragbar: %s", order_id, exc)
        return JSONResponse({"ok": True, "aktiv": True, "status": "unbekannt",
                             "seit": meta.get("created", ""), "alter_tage": alter,
                             "haengt": alter is not None and alter >= hub_orders.HAENGT_TAGE,
                             "hinweis": "Der Betreiber-Hub ist gerade nicht erreichbar."})

    status = (res.get("status") or "unbekannt") if res.get("ok") else "unbekannt"
    # Schon bestätigt: Die Stelle hat den Klick, sie prüft bzw. stellt aus.
    # Der Hub kennt nur „submitted“ für beides — die Unterscheidung steht in
    # der Metadatei (hub_orders.bestaetigen).
    bestaetigt = meta.get("bestaetigt_am", "")
    if not bestaetigt and res.get("ok") and hub_orders.ca_hat_angenommen(res):
        # Die Stelle hat die Bestätigung längst (ACCEPTED), nur der Merker fehlt
        # (Klick direkt in der Mail; vor v1.10.96 bestätigt). Ohne dies zeigte
        # die Seite „wartet auf den Postfachinhaber“ und böte den Link an, und
        # die Automatik schickte bei jedem Seitenaufruf einen Bestätigungs-POST
        # an die Stelle, den diese mit HTTP 400 ablehnt.
        bestaetigt = res.get("ca_zustand_seit") or meta.get("created", "")
    wartet = status in _WARTET_AUF_BESTAETIGUNG and not bestaetigt

    # Nur im Wartefall im Postfach nachsehen: Ein Abruf je Nachfassen wäre
    # sonst reine Last, und in allen anderen Zuständen gibt es keine Mail, auf
    # die es sich zu klicken lohnte.
    link = ""
    if wartet:
        try:
            link = await hub_orders.bestaetigungslink(
                adresse, res.get("ref", ""), meta.get("created", ""))
        except Exception as exc:
            log.warning("Bestätigungslink für %s nicht ermittelbar: %s", adresse, exc)

    return JSONResponse({
        "ok": True, "aktiv": True, "status": status,
        "anbieter": meta.get("provider", ""),
        "seit": meta.get("created", ""),
        "wartet_auf_nutzer": wartet,
        "bestaetigt_am": bestaetigt if status in _WARTET_AUF_BESTAETIGUNG else "",
        # Letzte Rückmeldung der Zertifizierungsstelle (Hub ab 0.24.152).
        "ca_zustand": res.get("ca_zustand", "") if status in _WARTET_AUF_BESTAETIGUNG else "",
        "bestaetigungslink": link,
        "einwilligung": bool(__import__("einwilligung").liegt_vor(adresse)),
        "hinweis": res.get("note", "") if status == "rejected" else "",
        "alter_tage": alter,
        # Zeitlimit: so lange ohne Ausstellung gilt sie als hängend; Abbrechen anbieten.
        "haengt": alter is not None and alter >= hub_orders.HAENGT_TAGE and status not in ("issued", "rejected"),
        # Letzter gescheiterter Bestätigungsversuch (nicht nur im Protokoll).
        "bestaetigung_fehler": meta.get("bestaetigung_fehler", "") if wartet else "",
        # Für die Rückfrage am Knopf „Bestellung abbrechen“ (Hub ab 0.24.169;
        # None = älterer Hub, Betrag unbekannt).
        "storno_erstattung_cents": res.get("storno_erstattung_cents"),
        "preis_cents": int(meta.get("price_cents") or res.get("price_cents") or 0),
    })


@router.post("/api/smime/hub-order/{email}/abbrechen")
async def api_hub_order_abbrechen(email: str, user: str = Depends(_require_admin)):
    """Offene Bestellung abbrechen (Knopf mit Rückfrage). EIN Weg:
    hub_orders.abbrechen — Storno beim Hub, lokal aufräumen, bei Hub-Fehler
    nachholen. Danach ist „Zertifikat bestellen“ sofort wieder möglich."""
    import hub_orders
    adresse = (email or "").strip().lower()
    offen = [m for m in hub_orders.list_pending() if (m.get("email") or "").lower() == adresse]
    if not offen:
        return JSONResponse({"ok": False, "error": "Keine offene Bestellung."}, status_code=404)
    ergebnisse = [await hub_orders.abbrechen(m["order_id"], actor=user) for m in offen]
    ok = all(e.get("ok") for e in ergebnisse)
    meldung = " ".join(e.get("meldung", "") for e in ergebnisse)
    log.info("Bestellung(en) für %s abgebrochen durch %s: %s", adresse, user, meldung)
    return JSONResponse({"ok": ok, "message": meldung, **({} if ok else {"error": meldung})})


# ── Sammelbestellung: Vorschau ───────────────────────────────────────────────

@router.get("/api/smime/sammel/postfaecher")
async def api_sammel_postfaecher(user: str = Depends(_require_admin)):
    """Alle Postfächer mit ihrem Zustand — Grundlage für die Auswahl."""
    import sammelbestellung
    return JSONResponse({"ok": True, "postfaecher": sammelbestellung.postfaecher()})


@router.post("/api/smime/sammel/vorschau")
async def api_sammel_vorschau(request: Request, user: str = Depends(_require_admin)):
    """Was ein Sammellauf kosten und bewirken würde — ohne etwas zu bestellen.

    Lesend, aber bewusst POST: Die Auswahl kann hundert Adressen umfassen, und
    die gehören in den Rumpf, nicht in die Adresszeile.
    """
    import sammelbestellung
    data = await request.json()
    anbieter = (data.get("anbieter") or "").strip()
    if not anbieter:
        raise HTTPException(400, "Anbieter erforderlich.")
    return JSONResponse(await sammelbestellung.vorschau(anbieter, data.get("postfaecher") or []))


@router.post("/api/smime/auto-enroll/vorschau")
async def api_auto_enroll_vorschau(request: Request, user: str = Depends(_require_admin)):
    """Was löst das Einschalten von S/MIME für diese Postfächer aus?

    Die Postfachseite fragt das VOR dem Speichern. ⚠️ Ohne diese Auskunft wäre
    das automatische Bestellen genau die stille Abbuchung, die der
    Sammelvorgang mit einer Rückfrage verhindert: Wer S/MIME für fünfzig
    Postfächer einschaltet, löst sonst unangekündigt eine Bestellung über
    fünfzig Zertifikate aus.

    Die Entscheidung liegt bewusst hier und nicht im Browser — dort ist weder
    der eingestellte Bezugsweg bekannt noch der Preis, und beides nachzubilden
    hiesse, es doppelt zu pflegen.
    """
    import sammelbestellung
    data = await request.json()
    return JSONResponse(await sammelbestellung.auto_enroll_vorschau(data.get("adressen") or []))


@router.post("/api/smime/sammel/start")
async def api_sammel_start(request: Request, user: str = Depends(_require_admin)):
    """Sammellauf starten. Läuft im Hintergrund weiter, auch wenn die Seite zugeht."""
    import sammelbestellung
    data = await request.json()
    anbieter = (data.get("anbieter") or "").strip()
    if not anbieter:
        raise HTTPException(400, "Anbieter erforderlich.")
    ergebnis = await sammelbestellung.lauf_starten(
        anbieter, data.get("postfaecher") or [], actor=user,
        ca_terms_accepted_at=(data.get("ca_terms_accepted_at") or "").strip(),
        auto_confirm=bool(data.get("auto_confirm")))
    # ⚠️ Nur bei Erfolg als Start protokollieren. lauf_starten() kann wegen der
    # Deckungsprüfung ablehnen; eine unbedingte Zeile wiese im Protokoll
    # Sammelläufe aus, die nie stattgefunden haben —
    # ausgerechnet dort, wo man später nachsieht, wer was bestellt hat.
    if ergebnis.get("ok"):
        log.info("Sammellauf gestartet von %s: %s Postfächer über %s",
                 user, len(data.get("postfaecher") or []), anbieter)
    else:
        log.info("Sammellauf von %s abgelehnt (%s): %s",
                 user, anbieter, ergebnis.get("error"))
    return JSONResponse(ergebnis, status_code=200 if ergebnis.get("ok") else 409)


@router.get("/api/smime/sammel/lauf")
async def api_sammel_lauf(user: str = Depends(_require_admin)):
    """Zustand des laufenden oder zuletzt beendeten Sammelvorgangs."""
    import sammelbestellung
    zustand = sammelbestellung.lauf_zustand()
    return JSONResponse({"ok": True, "lauf": zustand})


@router.post("/api/smime/sammel/fortsetzen")
async def api_sammel_fortsetzen(user: str = Depends(_require_admin)):
    """Nach geklärter Zahlung weitermachen — ohne Erledigtes zu wiederholen."""
    import sammelbestellung
    ergebnis = await sammelbestellung.lauf_fortsetzen()
    return JSONResponse(ergebnis, status_code=200 if ergebnis.get("ok") else 409)


@router.post("/api/smime/sammel/abbrechen")
async def api_sammel_abbrechen(user: str = Depends(_require_admin)):
    """Nach der laufenden Bestellung aufhören.

    Kein hartes Abbrechen: Was bei der Zertifizierungsstelle liegt, muss zu Ende
    geführt und verbucht werden — sonst entsteht ein unbezahlter Vorgang.
    """
    import sammelbestellung
    return JSONResponse({"ok": sammelbestellung.lauf_abbrechen()})
