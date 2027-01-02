"""Routen der Hub-Anbindung — Konto, Zertifikatsbezug und Zahlwege.

Aufbau wie die übrigen Routenmodule, Muster siehe `addin.py`.

ZUM PFADFILTER
--------------
Aufgenommen ist alles unter `/api/hub/…` — 26 Adressen. Der Filter ist bewusst
die ADRESSE, nicht die Frage „wer redet mit dem Hub?". Nach `hub_client` greifen
naemlich auch der Lizenzbezug (`/api/license/fetch-hub`), die Zustimmung
(`/api/legal/consent`), der Katalog (`/api/cert/catalog`) und der Support-Upload
— das sind eigene Themen, die den Hub nur als Weg benutzen. Zoege man sie mit,
waere dies kein Modul der Hub-Anbindung mehr, sondern eine Sammelstelle.

⚠️ GELDBEWEGENDE ADRESSEN
-------------------------
`_ZAHLWEG_KONTEXT` und `_zahlweg_gate()` liegen hier, weil ausschliesslich diese
Adressen sie brauchen. Wer einen Zahlweg ergaenzt, traegt ihn in die Zuordnung
ein — auch mit `None` fuer „bewusst frei". Ein unbekannter Schluessel ist ein
Programmierfehler und wird als 500 gemeldet, nicht als stille Freigabe.

`tests/test_legal_consent.py` prueft diese Zuordnung am QUELLTEXT: dass sie
vollstaendig ist, keine toten Eintraege hat, und dass die drei geldbewegenden
Adressen ihr Gate und `doc_versions=_doc_versions()` wirklich aufrufen. Die
Pruefung liest ueber `tests/hilfen.webui_quelltext()` die gesamte Oberflaeche
und kennt beide Dekorator-Formen — die in `app.py` und die im Routenmodul.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response

import settings_store

from webui.deps import log, _require_admin

router = APIRouter()

# ── Zahlungsmittel und Rechnungen ─────────────────────────────────────────────
# Das Zahlungsmittel liegt ausschliesslich bei Stripe bzw. dem Hub — das
# Gateway sieht weder Kartendaten noch einen Stripe-Schluessel, es reicht die
# Anfragen nur durch.


# Zuordnung Zahlweg → geforderter Zustimmungskontext. Eine Menge geldbewegender
# Endpunkte laedt dazu ein, bei einem davon die Wache zu vergessen; die Zuordnung
# zwingt fuer JEDEN zu einer Entscheidung — auch zu "bewusst frei" (None).
#
# `auto_disable` ist frei: Wer sein Zahlungsmittel entfernen will, darf daran nicht
# durch eine ausstehende Zustimmung gehindert werden. `refund` ebenso: An sein
# eigenes Geld zu kommen darf nicht davon abhaengen, dass man geaenderten
# Bedingungen zustimmt — sonst waere die Zustimmung erzwungen und damit keine.
_ZAHLWEG_KONTEXT = {
    "auto_setup":   "billing_charge",
    "auto_disable": None,
    "auto_status":  None,
    "billing_me":   None,
    "invoices":     None,                # eigene Rechnungen ansehen und bezahlen: nie an eine Zustimmung gebunden
    "refund":       None,
}


def _zahlweg_gate(zahlweg: str) -> None:
    """Zustimmung fuer einen geldbewegenden Weg pruefen. Wirft HTTPException.

    Unbekannter Schluessel ist ein Programmierfehler und keine stille Freigabe:
    wer einen Zahlweg ergaenzt, ohne ihn einzutragen, bekommt sofort einen
    Fehler statt eines offenen Endpunkts.
    """
    if zahlweg not in _ZAHLWEG_KONTEXT:
        raise HTTPException(500, f"Zahlweg '{zahlweg}' ist nicht zugeordnet.")
    kontext = _ZAHLWEG_KONTEXT[zahlweg]
    if not kontext:
        return
    import legal_consent
    if not legal_consent.context_consented(kontext):
        raise HTTPException(403, "Den aktuellen Fassungen der Rechtsdokumente wurde "
                                 "noch nicht zugestimmt. Sie stehen im Abschnitt "
                                 "'Rechtliche Dokumente' auf dieser Seite.")


def _doc_versions() -> dict:
    """Geltende Fassungen fuer den zweiten Riegel im Hub."""
    import legal_consent
    return legal_consent.current_versions()


# ── Provider Hub (EXO Signature Hub) client ────────────────────────────────────────


@router.get("/api/hub/config")
async def api_hub_config_get(user: str = Depends(_require_admin)):
    import hub_client
    marke = (settings_store.get("HUB_CLAIM_TOKEN") or "").strip()
    wartet = bool(marke and not (settings_store.get("HUB_API_KEY") or "").strip())
    return JSONResponse({
        "ok": True,
        "base_url": settings_store.get("HUB_BASE_URL") or "",
        "email": settings_store.get("HUB_CUSTOMER_EMAIL") or "",
        "name": settings_store.get("HUB_CUSTOMER_NAME") or "",
        "company": settings_store.get("HUB_CUSTOMER_COMPANY") or "",
        "registered": hub_client.is_registered(),
        "claim_pending": wartet,
        # Auch nach dem Neuladen der Seite: Ohne den Code lässt sich die Verbindung nicht bestätigen.
        "pruefcode": hub_client.pruefcode(marke) if wartet else "",
        "gateway_id": settings_store.get("GATEWAY_ID") or "",
    })


@router.get("/api/hub/einrichtung")
async def api_hub_einrichtung_get(user: str = Depends(_require_admin)):
    """Schalter „Einrichtungsdaten zum Hub übermitteln“ und die sieben Angaben, so wie sie gesendet würden."""
    import einrichtung_hub
    return JSONResponse({"ok": True, **einrichtung_hub.lage()})


@router.post("/api/hub/einrichtung")
async def api_hub_einrichtung_set(request: Request, user: str = Depends(_require_admin)):
    """Ein- oder ausschalten. Aus: gleich „zurückgezogen“ an den Hub, der löscht sofort (einrichtung_hub.py)."""
    import einrichtung_hub
    import hub_client
    data = await request.json()
    if not isinstance(data.get("an"), bool):
        return JSONResponse({"ok": False, "error": "an fehlt"}, status_code=400)
    einrichtung_hub.schalten(data["an"], user)
    if hub_client.is_registered():
        await hub_client.cert_eligibility()          # sendet an: die Angaben, aus: „zurückgezogen“
    lage = einrichtung_hub.lage()
    return JSONResponse({"ok": True, **lage})


@router.post("/api/hub/config")
async def api_hub_config_set(request: Request, user: str = Depends(_require_admin)):
    data = await request.json()
    updates = {
        "HUB_BASE_URL": (data.get("base_url") or "").strip().rstrip("/"),
        "HUB_CUSTOMER_EMAIL": (data.get("email") or "").strip().lower(),
        "HUB_CUSTOMER_NAME": (data.get("name") or "").strip(),
        "HUB_CUSTOMER_COMPANY": (data.get("company") or "").strip(),
    }
    # Nur https: API-Schlüssel und Diagnosepakete gehen über diese Adresse (hub_client._base).
    if updates["HUB_BASE_URL"] and not updates["HUB_BASE_URL"].lower().startswith("https://"):
        return JSONResponse({"ok": False, "error": "Hub-Adresse muss mit https:// beginnen."}, status_code=400)
    settings_store.update(updates)
    return JSONResponse({"ok": True})


@router.post("/api/hub/register")
async def api_hub_register(user: str = Depends(_require_admin)):
    import hub_client
    import legal_consent
    if not legal_consent.context_consented("hub_connect"):
        raise HTTPException(403, "Nutzungsbedingungen und Lizenzbedingungen müssen zuerst akzeptiert werden.")
    return JSONResponse(await hub_client.register())


@router.post("/api/hub/claim")
async def api_hub_claim(user: str = Depends(_require_admin)):
    """Poll the hub for the issued API key after email confirmation (self-service)."""
    import hub_client
    return JSONResponse(await hub_client.poll_claim())


@router.post("/api/hub/cert/request-invoice")
async def api_hub_cert_request_invoice(request: Request, user: str = Depends(_require_admin)):
    import hub_client
    import legal_consent
    if not legal_consent.context_consented("invoice_request"):
        raise HTTPException(403, "Zahlungsbedingungen (Rechnungskauf) müssen zuerst akzeptiert werden.")
    try:
        data = await request.json()
    except Exception:
        data = {}
    billing = {k: (data.get(k) or "").strip() for k in
               ("billing_company", "billing_address", "billing_vat",
                "billing_contact", "billing_website")}
    if not billing["billing_company"] or not billing["billing_address"] or not billing["billing_contact"]:
        raise HTTPException(400, "Firma, Rechnungsadresse und Ansprechpartner sind erforderlich.")
    return JSONResponse(await hub_client.cert_request_invoice(billing))


@router.post("/api/hub/cert/billing")
async def api_hub_cert_billing(request: Request, user: str = Depends(_require_admin)):
    import hub_client
    data = await request.json()
    return JSONResponse(await hub_client.cert_submit_billing(
        (data.get("billing_company") or "").strip(), (data.get("billing_address") or "").strip(),
        (data.get("billing_vat") or "").strip(), (data.get("billing_contact") or "").strip(),
        (data.get("billing_website") or "").strip()))


@router.post("/api/hub/cert/domain/request")
async def api_hub_cert_domain_request(request: Request, user: str = Depends(_require_admin)):
    import hub_client
    data = await request.json()
    return JSONResponse(await hub_client.cert_domain_request((data.get("domain") or "").strip()))


@router.post("/api/hub/cert/domain/verify")
async def api_hub_cert_domain_verify(request: Request, user: str = Depends(_require_admin)):
    import hub_client
    data = await request.json()
    return JSONResponse(await hub_client.cert_domain_verify((data.get("domain") or "").strip()))


@router.post("/api/hub/cert/opt-out")
async def api_hub_cert_opt_out(user: str = Depends(_require_admin)):
    import hub_client
    return JSONResponse(await hub_client.cert_opt_out())


@router.post("/api/hub/account/email")
async def api_hub_account_email(request: Request, user: str = Depends(_require_admin)):
    """Wechsel der Kontoadresse beim Hub anfordern (Bestätigung per Mail)."""
    import hub_client
    data = await request.json()
    neue = (data.get("email") or "").strip()
    if "@" not in neue:
        raise HTTPException(400, "Gültige E-Mail-Adresse erforderlich.")
    res = await hub_client.account_email_change(neue)
    # Die lokal hinterlegte Adresse wird BEWUSST noch nicht nachgezogen: der
    # Wechsel steht erst nach der Bestätigung im Zielpostfach. Sonst zeigte
    # diese Seite eine Adresse an, unter der das Konto gar nicht läuft.
    return JSONResponse(res, status_code=200 if res.get("ok") else 400)


@router.post("/api/hub/account/billing-email")
async def api_hub_account_billing_email(request: Request, user: str = Depends(_require_admin)):
    """Abweichende Rechnungsadresse anfordern; leerer Wert entfernt sie."""
    import hub_client
    data = await request.json()
    neue = (data.get("email") or "").strip()
    if neue and "@" not in neue:
        raise HTTPException(400, "Gültige E-Mail-Adresse erforderlich.")
    res = await hub_client.account_billing_email(neue)
    return JSONResponse(res, status_code=200 if res.get("ok") else 400)


@router.post("/api/hub/account/email/cancel")
async def api_hub_account_email_cancel(user: str = Depends(_require_admin)):
    import hub_client
    return JSONResponse(await hub_client.account_email_change_cancel())


@router.get("/api/hub/schliessen-vorschau")
async def api_hub_schliessen_vorschau(user: str = Depends(_require_admin)):
    import hub_client
    return JSONResponse(await hub_client.schliessen_vorschau())


@router.post("/api/hub/disconnect")
async def api_hub_disconnect(request: Request, user: str = Depends(_require_admin)):
    import hub_client
    ctype = request.headers.get("content-type", "")
    data = await request.json() if ctype.startswith("application/json") else {}
    return JSONResponse(await hub_client.disconnect(close_remote=bool(data.get("close_remote"))))


@router.post("/api/hub/api-key")
async def api_hub_set_key(request: Request, user: str = Depends(_require_admin)):
    """Store the API key the operator issued after approving this gateway."""
    data = await request.json()
    key = (data.get("api_key") or "").strip()
    # Ein von Hand eingetragener Schlüssel gilt: ein noch offener Claim darf ihn nicht später überschreiben.
    settings_store.update({"HUB_API_KEY": key, "HUB_CLAIM_TOKEN": ""})
    log.info("Hub API key %s by %s", "cleared" if not key else "set", user)
    return JSONResponse({"ok": True})


@router.get("/api/hub/status")
async def api_hub_status(user: str = Depends(_require_admin)):
    import hub_client
    return JSONResponse(await hub_client.status())


# ── Provider Hub — CERT capability (same account/key as the support anbindung) ─
# Accepting the paid terms IS the request (no separate "beantragen" step) — the
# hub auto-enables the capability once terms are accepted.


@router.get("/api/hub/cert/terms")
async def api_hub_cert_terms(user: str = Depends(_require_admin)):
    import hub_client
    return JSONResponse(await hub_client.cert_terms())


@router.post("/api/hub/cert/accept-terms")
async def api_hub_cert_accept_terms(request: Request, user: str = Depends(_require_admin)):
    import hub_client
    data = await request.json()
    return JSONResponse(await hub_client.cert_accept_terms(version=str(data.get("version") or "1")))


@router.get("/api/hub/cert/eligibility")
async def api_hub_cert_eligibility(user: str = Depends(_require_admin)):
    import hub_client
    return JSONResponse(await hub_client.cert_eligibility())


@router.get("/api/hub/billing/auto")
async def api_hub_billing_auto(user: str = Depends(_require_admin)):
    import hub_client
    _zahlweg_gate("auto_status")
    return JSONResponse(await hub_client.billing_auto_status())


@router.post("/api/hub/billing/auto/setup")
async def api_hub_billing_auto_setup(user: str = Depends(_require_admin)):
    """Seite zum Hinterlegen der Karte. Abgebucht wird dabei nichts."""
    import hub_client
    _zahlweg_gate("auto_setup")
    return JSONResponse(await hub_client.billing_auto_setup(doc_versions=_doc_versions()))


@router.post("/api/hub/billing/refund")
async def api_hub_billing_refund(request: Request, user: str = Depends(_require_admin)):
    """Konto fuer eine Rueckzahlung nennen, die das Zahlungsmittel nicht mehr annimmt.

    Die Bankverbindung wird nur durchgereicht, nicht gespeichert: Sie gehoert zu
    genau dieser Ueberweisung und liegt beim Hub an der offenen Buchung.
    """
    import hub_client
    _zahlweg_gate("refund")
    try:
        data = await request.json()
    except Exception:
        data = {}
    return JSONResponse(await hub_client.billing_refund(data.get("bank_account")))


@router.post("/api/hub/billing/auto/disable")
async def api_hub_billing_auto_disable(user: str = Depends(_require_admin)):
    import hub_client
    _zahlweg_gate("auto_disable")
    return JSONResponse(await hub_client.billing_auto_disable())


@router.get("/api/hub/billing/me")
async def api_hub_billing_me(user: str = Depends(_require_admin)):
    """Abrechnungsart, letzte Buchungen, offene Rueckzahlungen. Eigener Weg neben
    `cert/eligibility`: Wer keine Zertifikate bezieht, soll sein Konto trotzdem sehen."""
    import hub_client
    _zahlweg_gate("billing_me")
    return JSONResponse(await hub_client.billing_me())


@router.get("/api/hub/billing/invoices")
async def api_hub_billing_invoices(seite: int = 1, user: str = Depends(_require_admin)):
    import hub_client
    _zahlweg_gate("invoices")
    return JSONResponse(await hub_client.billing_invoices(seite))


@router.get("/api/hub/billing/invoices/{kennung}/zahlen")
async def api_hub_billing_invoice_zahlen(kennung: str, user: str = Depends(_require_admin)):
    import hub_client
    _zahlweg_gate("invoices")
    return JSONResponse(await hub_client.billing_invoice_zahlen(kennung))


@router.get("/api/hub/billing/invoices/{kennung}/pdf")
async def api_hub_billing_invoice_pdf(kennung: str, nummer: str = "", user: str = Depends(_require_admin)):
    """Das PDF einer eigenen Rechnung. Wem sie gehört, prüft der Hub am Schlüssel dieses Gateways."""
    import re
    import hub_client
    _zahlweg_gate("invoices")
    daten, meldung = await hub_client.billing_invoice_pdf(kennung)
    if not daten:
        raise HTTPException(502, meldung)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", nummer)[:80].lstrip(".") or "Rechnung"
    return Response(daten, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{name}.pdf"', "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
