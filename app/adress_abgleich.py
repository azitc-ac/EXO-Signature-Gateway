"""Adressen in den Einstellungen nachführen, wenn jemand ein Postfach oder die Benachrichtigungsgruppe umbenennt.

Gemerkt wird zu jeder Adresse die feste Kennung aus Exchange (ExchangeGuid des Postfachs, Guid der Gruppe). Beim
regelmäßigen Abruf der Postfachliste und der Gruppe ersetzt das Gateway eine veraltete Adresse durch die heutige
Hauptadresse. Die Kennung geht vor: Bekommt die alte Adresse ein anderes Postfach, folgt die Einstellung trotzdem dem
Postfach, das gemeint war. Eine unbekannte Adresse (extern, Postfachliste unvollständig) bleibt unverändert.
"""
from __future__ import annotations

import logging

import settings_store

log = logging.getLogger("adress_abgleich")

KENNUNGEN = "_ADRESS_KENNUNGEN"        # {"postfaecher": {adresse: guid}, "gruppe": guid, "eigenes_postfach": guid}
EINZELN = ("NOTIFICATION_MAILBOX", "DIREKTVERSAND_PROBE_POSTFACH", "SMTP_SUBMIT_USER")
LISTEN = ("NOTIFICATION_RECIPIENTS",)


def kennungen() -> dict:
    d = settings_store.get(KENNUNGEN)
    return dict(d) if isinstance(d, dict) else {}


def _merken(**felder) -> None:
    alt = kennungen()
    neu = {**alt, **felder}
    if neu != alt:
        settings_store.force_update({KENNUNGEN: neu})


def merke_gruppe(guid: str) -> None:
    if guid:
        _merken(gruppe=guid.lower())


def merke_eigenes_postfach(guid: str) -> None:
    if guid:
        _merken(eigenes_postfach=guid.lower())


def postfaecher_nachfuehren(exo_liste: list[dict]) -> list[str]:
    """Einstellungen an die Postfachliste angleichen. Liefert die Schlüssel, die sich geändert haben."""
    nach_guid = {m["guid"]: m for m in exo_liste or [] if isinstance(m, dict) and m.get("guid") and m.get("primary")}
    if not nach_guid:
        return []                               # Exchange nicht erreichbar: nichts ändern, nichts vergessen
    nach_adresse = {a.lower(): m for m in nach_guid.values() for a in [*(m.get("addresses") or []), m["primary"]]}
    bekannt = kennungen().get("postfaecher") or {}
    gemerkt: dict[str, str] = {}

    def heute(adresse):
        a = str(adresse or "").strip().lower()
        m = nach_guid.get(bekannt.get(a, "")) or nach_adresse.get(a)
        if not m:
            if a in bekannt:
                gemerkt[a] = bekannt[a]         # Postfach fehlt in dieser Liste: Kennung behalten
            return adresse
        haupt = m["primary"].lower()
        gemerkt[haupt] = m["guid"]
        return adresse if a == haupt else haupt

    geaendert = []
    for schluessel in EINZELN:
        if settings_store.get(schluessel) and settings_store.aendern(schluessel, heute):
            geaendert.append(schluessel)
    for schluessel in LISTEN:
        if settings_store.get(schluessel) and settings_store.aendern(
                schluessel, lambda liste: list(dict.fromkeys(heute(a) for a in liste))):
            geaendert.append(schluessel)
    _merken(postfaecher=gemerkt)
    if geaendert:
        log.info("In Exchange umbenannt, Adresse nachgeführt: %s", ", ".join(geaendert))
    return geaendert


def gruppe_nachfuehren() -> bool:
    """Adresse der Benachrichtigungsgruppe aus Exchange lesen (blockierend). True, wenn sie sich geändert hat."""
    import setup_wizard
    if not (settings_store.get("NOTIFICATION_DG_EMAIL") or kennungen().get("gruppe")):
        return False
    r = setup_wizard.run_notification_dg_lesen()
    if not r.get("ok") or not r.get("email"):
        log.warning("Benachrichtigungsgruppe nicht gefunden oder nicht lesbar, Adresse bleibt: %s", str(r.get("output"))[-200:])
        return False
    merke_gruppe(r.get("guid", ""))
    if r["email"].lower() == str(settings_store.get("NOTIFICATION_DG_EMAIL") or "").lower():
        return False
    settings_store.update({"NOTIFICATION_DG_EMAIL": r["email"]})
    log.info("Benachrichtigungsgruppe in Exchange umbenannt, Adresse nachgeführt")
    return True
