"""Postfach ausscheiden: Eine Person verlässt die Firma, alles in EINEM Vorgang.

Das Postfach kommt aus Verarbeitung, Gruppen und Erneuerung heraus. Zertifikate und private Schlüssel BLEIBEN: Ohne sie ließe
sich alte verschlüsselte Post nie wieder öffnen. Gelöscht werden sie nur ausdrücklich, auf der S/MIME-Seite.

`vorschau()` nennt nur, was für dieses Postfach zutrifft, und ändert nichts. `ausfuehren()` geht dieselben Schritte durch; scheitert
einer (Hub oder Exchange nicht erreichbar), laufen die übrigen weiter. Ein zweiter Aufruf holt nach, was offen blieb: Jeder Schritt
prüft selbst, ob noch etwas zu tun ist.

Vermerk: AUSGESCHIEDEN[adresse] = {"am", "von", "schluessel", "adressen"}. `schluessel` ist der Eintrag in MAILBOX_CONFIG, unter dem
Gruppen das Postfach führen; nach dem ersten Schritt gibt es ihn dort nicht mehr. Der Vermerk hält Ablaufmeldungen zurück und fällt
weg, sobald das Postfach wieder aktiviert wird (`zurueck`) oder seine Schlüssel gelöscht sind (`vergessen`).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

import aenderungsprotokoll
import settings_store
from gruppen import austragen, eingetragen_in

log = logging.getLogger(__name__)

KEY = "AUSGESCHIEDEN"
_ANGABEN = {"USER_OVERRIDES": "abweichende Variablen", "USER_WEBSITES": "eigene Webseite", "USER_BOOKINGS": "Buchungslink"}


def alle() -> dict:
    return settings_store.get(KEY) or {}


def adressen() -> dict[str, dict]:
    """Jede Adresse eines ausgeschiedenen Postfachs → Vermerk. Zertifikate können auf eine Nebenadresse lauten."""
    return {a: v for haupt, v in alle().items() for a in {haupt, *(v.get("adressen") or [])}}


def seit() -> dict[str, str]:
    """Adresse → Tag des Ausscheidens (Ortszeit), für die Anzeige."""
    return {a: datetime.fromisoformat(v["am"]).astimezone().strftime("%d.%m.%Y") for a, v in adressen().items()}


def vermerk(email: str) -> dict | None:
    return adressen().get((email or "").strip().lower())


def ohne_ausgeschiedene(zertifikate: list[dict]) -> list[dict]:
    """Für alles, was an den Ablauf erinnert: Ein aufbewahrtes Zertifikat braucht keinen Nachfolger."""
    weg = adressen()
    return [c for c in zertifikate if (c.get("email") or "").lower() not in weg] if weg else zertifikate


def _lage(email: str) -> dict:
    """Adresse, Eintrag und Schlüssel des Postfachs; nach dem Ausscheiden aus dem Vermerk."""
    import mailbox_match
    email = (email or "").strip().lower()
    cfg = settings_store.get("MAILBOX_CONFIG") or {}
    schluessel = mailbox_match.match_sender_key(cfg, email)
    eintrag = cfg.get(schluessel) or {}
    v = vermerk(email) or {}
    haupt = (eintrag.get("primary") or email).lower()
    alle_adressen = {email, haupt, *(str(a).lower() for a in eintrag.get("known_addresses") or []), *(v.get("adressen") or [])}
    return {"email": haupt, "eintrag": eintrag, "schluessel": schluessel or v.get("schluessel") or email, "adressen": alle_adressen,
            "vermerk": v}


def _bestellungen(lage: dict) -> tuple[list[dict], dict | None]:
    import acme_state
    import hub_orders
    offen = [o for o in hub_orders.list_pending() if (o.get("email") or "").strip().lower() in lage["adressen"]]
    return offen, next((o for a in sorted(lage["adressen"]) if acme_state.laeuft(a) and (o := acme_state.get_order(a))), None)


def _links(lage: dict) -> list[str]:
    import einwilligung
    import erneuerung_vorankuendigung
    import selfservice
    aus = []
    for a in sorted(lage["adressen"]):
        if selfservice.get_token_info(a):
            aus.append("Link zum Hochladen")
        if einwilligung.offene_anfrage(a):
            aus.append("Anfrage um Zustimmung")
        if einwilligung.liegt_vor(a):
            aus.append("erteilte Einwilligung")
        if a in erneuerung_vorankuendigung._alle():
            aus.append("Ankündigung der Verlängerung")
    return sorted(set(aus))


def _zertifikate(lage: dict) -> dict:
    """{'anzahl', 'widerrufbar': [(adresse, slot)], 'andere': [Aussteller]}: gültige Zertifikate, die sich hier widerrufen lassen."""
    import acme_state
    import smime_store
    anzahl, castle, andere = 0, [], []
    for a in sorted(lage["adressen"]):
        anzahl += len([c for c in smime_store.list_user_certs(a) if not c.get("error")])
        gueltig = {c.get("slot_id") or c.get("id"): c for c in smime_store.list_user_certs(a)}
        for cert, _schluessel in smime_store.gueltige_paare(a):
            if acme_state.ist_castle_zertifikat(cert):
                castle.append((a, cert.parent.name))
            else:
                andere.append((gueltig.get(cert.parent.name) or {}).get("issuer") or "unbekannter Aussteller")
    return {"anzahl": anzahl, "widerrufbar": castle, "andere": sorted(set(andere))}


def rechte(lage: dict) -> list[dict]:
    """Was die Person im Gateway noch darf. Wird gezeigt, nie entzogen: Sonst sperrte sich jemand aus Versehen aus."""
    import sso
    aus = []
    if rolle := next((r for a in sorted(lage["adressen"]) if (r := sso.get_role(a))), None):
        aus.append({"text": "Darf sich an der Verwaltung anmelden" + (" (Administrator)" if rolle == sso.ROLE_ADMIN else ""),
                    "link": "/settings#admin-users"})
    if any(str(m).lower() in lage["adressen"] for m in settings_store.get("NOTIFICATION_RECIPIENTS") or []):
        aus.append({"text": "Bekommt die Benachrichtigungen des Gateways", "link": "/settings"})
    regeln = [r for r in settings_store.get("SMIME_AUTO_RULES") or [] if isinstance(r, dict)
              and {str(r.get("sender") or "").lower(), str(r.get("recipient") or "").lower()} & lage["adressen"]]
    if regeln:
        aus.append({"text": "Steht in einer automatischen S/MIME-Regel", "link": "/settings/smime"})
    if any(lage["schluessel"] == str(m) or str(m).lower() in lage["adressen"] for m in settings_store.get("NOTBETRIEB_PROBEGRUPPE") or []):
        aus.append({"text": "Gehört zur Probegruppe des Notbetriebs", "link": "/notbetrieb"})
    return aus


def vorschau(email: str) -> dict:
    lage = _lage(email)
    e, ca = lage["eintrag"], (settings_store.get("CA_USER_CONFIG") or {})
    schritte = []

    def dazu(kennung: str, text: str) -> None:
        schritte.append({"id": kennung, "text": text})
    if e:
        an = [n for k, n in (("sig", "Signatur"), ("smime", "S/MIME")) if e.get(k)]
        dazu("verarbeitung", "Das Gateway bearbeitet die Mails nicht mehr" + (f" ({' und '.join(an)} aus)" if an else "")
             + ". Exchange übernimmt das mit Verzögerung.")
    hub, castle = _bestellungen(lage)
    if hub or castle:
        dazu("bestellung", "Die laufende Zertifikatsbestellung wird abgebrochen. Ist sie schon ausgestellt, kommt das Zertifikat nur "
             "noch in die Ablage.")
    if any((ca.get(a) or {}).get(f) for a in lage["adressen"] for f in ("auto_renew", "notify_user")):
        dazu("erneuerung", "Automatische Erneuerung und Erinnerungen gehen aus.")
    if links := _links(lage):
        dazu("links", "Ungültig werden: " + ", ".join(links) + ".")
    fest, immer = eingetragen_in(lage["schluessel"])
    if fest or immer:
        dazu("gruppen", "Raus aus: " + ", ".join(fest + [f"{n} (dort „immer dabei“)" for n in immer]) + ". Kampagnen richten sich danach.")
    if angaben := [name for k, name in _ANGABEN.items() if any(a in lage["adressen"] for a in map(str.lower, settings_store.get(k) or {}))]:
        dazu("angaben", "Gelöscht werden: " + ", ".join(angaben) + ".")
    z = _zertifikate(lage)
    return {"email": lage["email"], "name": e.get("display_name") or "", "schritte": schritte, "zertifikate": z["anzahl"],
            "widerrufbar": len(z["widerrufbar"]), "andere_aussteller": z["andere"], "rechte": rechte(lage),
            "ausgeschieden": lage["vermerk"].get("am", "")}


async def ausfuehren(email: str, von: str, speichern, widerrufen: bool = False) -> dict:
    """`speichern(body)`: der Speicherweg der Postfachliste (webui.routen.mailboxes), er nimmt das Postfach auch aus der Verteilerliste.

    Rückgabe {'ok', 'schritte': [{'id', 'text', 'ok'}], 'zertifikate', 'dg_running'}; ok = nichts blieb offen."""
    lage = _lage(email)
    plan = {s["id"] for s in vorschau(email)["schritte"]}
    ergebnis: list[dict] = []
    abgleich = {}

    async def schritt(kennung: str, tun) -> None:
        try:
            text, ok = await tun()
        except Exception as exc:                                    # noqa: BLE001 — ein Fehler hält die übrigen Schritte nicht auf
            log.error("Ausscheiden von %s: Schritt %s gescheitert: %s", lage["email"], kennung, exc)
            text, ok = f"Nicht gelungen: {exc}", False
        ergebnis.append({"id": kennung, "text": text, "ok": ok})

    # Zuerst der Vermerk: Bricht der Vorgang ab, sind die Gruppen trotzdem noch zuzuordnen.
    neu = not lage["vermerk"]
    if neu:
        settings_store.aendern(KEY, lambda d: {**d, lage["email"]: {
            "am": datetime.now(timezone.utc).isoformat(timespec="seconds"), "von": von, "schluessel": lage["schluessel"],
            "adressen": sorted(lage["adressen"])}})

    async def verarbeitung():
        r = await speichern({"mailboxes": [{"email": lage["email"], "entfernen": True}], "teil": True, "update_dg": True})
        abgleich["dg_running"] = bool(r.get("dg_running"))
        if not r.get("ok") or _lage(lage["email"])["eintrag"]:
            return "Nicht gelungen: " + (r.get("error") or "Das Postfach ist weiter aktiviert."), False
        return "Das Gateway bearbeitet die Mails nicht mehr.", True

    async def bestellung():
        import acme_state
        import hub_orders
        hub, castle = _bestellungen(lage)
        texte, ok = [], True
        for o in hub:
            r = await hub_orders.abbrechen(o["order_id"], von)
            texte.append(r["meldung"])
            ok = ok and (r["ok"] or not any(x["order_id"] == o["order_id"] for x in hub_orders.list_pending()))
        if castle:
            for a in lage["adressen"]:
                acme_state.clear_order(a)
            texte.append("Die Bestellung bei CASTLE ist beendet.")
        alt = [f"{o.get('provider') or 'Hub'} {o['order_id']}" for o in hub] + (["CASTLE"] if castle else [])
        await asyncio.to_thread(aenderungsprotokoll.merke, "Zertifikate", "Bestellung beim Ausscheiden abgebrochen" + ("" if ok else " – nicht gelungen"),
                                lage["email"], alt="läuft: " + ", ".join(alt), neu=" ".join(texte))
        return " ".join(texte), ok

    async def erneuerung():
        def aus(d):
            for a in lage["adressen"] & d.keys():
                d[a] = {**(d[a] or {}), "auto_renew": False, "notify_user": False}
        settings_store.aendern("CA_USER_CONFIG", aus)
        return "Automatische Erneuerung und Erinnerungen sind aus.", True

    async def links():
        import einwilligung
        import erneuerung_vorankuendigung
        import selfservice
        namen = _links(lage)
        for a in lage["adressen"]:
            selfservice.revoke_token(a)
            einwilligung.vergessen(a)
            erneuerung_vorankuendigung.erledigt(a)
        await asyncio.to_thread(aenderungsprotokoll.merke, "Zertifikate", "Links und Einwilligung beim Ausscheiden ungültig gemacht",
                                lage["email"], alt=", ".join(namen), neu="keine")
        return "Ungültig: " + ", ".join(namen) + ".", True

    async def gruppen():
        fest, immer = eingetragen_in(lage["schluessel"])
        austragen(lage["schluessel"])
        return "Entfernt aus: " + ", ".join(fest + immer) + ".", True

    async def angaben():
        for k in _ANGABEN:
            settings_store.aendern(k, lambda d: {a: w for a, w in d.items() if a.lower() not in lage["adressen"]})
        return "Persönliche Angaben sind gelöscht.", True

    for kennung, tun in (("verarbeitung", verarbeitung), ("bestellung", bestellung), ("erneuerung", erneuerung), ("links", links),
                         ("gruppen", gruppen), ("angaben", angaben)):
        if kennung in plan:
            await schritt(kennung, tun)

    async def widerruf():
        import acme_state
        texte, ok = [], True
        for a, slot in z["widerrufbar"]:
            r = await acme_state.zertifikat_widerrufen(a, slot, "nicht_mehr_benoetigt", von)
            ok = ok and bool(r.get("ok"))
            texte.append("Zertifikat bei CASTLE widerrufen." if r.get("ok") else f"Widerruf nicht gelungen: {r.get('error')}")
            await asyncio.to_thread(aenderungsprotokoll.merke, "Zertifikate", "Zertifikat beim Ausscheiden widerrufen"
                                    + ("" if r.get("ok") else " – nicht gelungen"), f"{a} · {slot}", alt="gültig",
                                    neu="widerrufen" if r.get("ok") else "gültig")
        return " ".join(texte), ok
    try:
        z = _zertifikate(lage)
    except Exception as exc:                                        # noqa: BLE001 — die Abschlusszeile im Protokoll kommt trotzdem
        log.error("Ausscheiden von %s: Zertifikate nicht lesbar: %s", lage["email"], exc)
        z = {"anzahl": 0, "widerrufbar": []}
        ergebnis.append({"id": "zertifikate", "text": f"Zertifikate nicht lesbar: {exc}", "ok": False})
    if widerrufen and z["widerrufbar"]:
        await schritt("widerruf", widerruf)

    ok = all(s["ok"] for s in ergebnis)
    z = z["anzahl"]
    if ok and not z:
        vergessen(lage["email"])        # nichts aufzubewahren, also auch kein Vermerk
    await asyncio.to_thread(aenderungsprotokoll.merke, "Postfächer", "Postfach ausgeschieden" if neu else "Ausscheiden nachgeholt", lage["email"],
                            alt="aktiviert" if lage["eintrag"] else "nicht aktiviert",
                            neu=("ausgeschieden" + (", Schlüssel aufbewahrt" if z else "")) if ok else "unvollständig ausgeschieden")
    log.info("Postfach %s ausgeschieden von %s: %s", lage["email"], von, ", ".join(f"{s['id']}={'ok' if s['ok'] else 'offen'}" for s in ergebnis))
    return {"ok": ok, "schritte": ergebnis, "zertifikate": z, **abgleich}


def zurueck(mailbox_config: dict) -> None:
    """Nach dem Speichern der Postfachliste: Ein wieder aktiviertes Postfach ist nicht mehr ausgeschieden."""
    if not alle():
        return
    import mailbox_match
    idx = mailbox_match.build_key_index(mailbox_config)
    settings_store.aendern(KEY, lambda d: {a: v for a, v in d.items() if not idx.keys() & {a, *(v.get("adressen") or [])}})


def vergessen(email: str) -> None:
    """Zertifikate und Schlüssel sind gelöscht, es gibt nichts mehr aufzubewahren."""
    email = email.strip().lower()
    settings_store.aendern(KEY, lambda d: {a: v for a, v in d.items() if email not in {a, *(v.get("adressen") or [])}})
