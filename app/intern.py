"""Ist eine Adresse intern? — EINE Definition für Versand und Add-in.

Intern ist eine Adresse, wenn sie
  1. einem Postfach dieses Tenants gehört (exo_mailboxes.known_addresses) oder
     einem Hybrid-Nutzer (Postfach in der lokalen Exchange-Organisation,
     exo_mailboxes.hybrid_addresses — gleiche Organisation, also intern), oder
  2. auf eine akzeptierte Domäne des Tenants endet (Authoritative oder
     InternalRelay — setup_wizard.list_accepted_domains, zwischengespeichert).

Zählte nur (1), gälten Kontakte, Verteiler und Gruppen ohne eigenes Postfach
unter der eigenen Domäne als extern; eine rein interne Mail an einen Verteiler
würde dadurch signiert wie eine Mail nach außen.

MEHRERE FIRMEN IN EINEM TENANT
Beide Punkte beantworten „gehört uns“. Das ist die Frage der Sicherheitsprüfungen (`ist_intern`: eigener Absender, Echtheit,
Meldungen). Wie eine Mail AUSSIEHT und ob ein Verschlüsselungswunsch gilt, entscheidet `alle_intern`. Dort kann eine Firma
Post an die anderen Firmen des Tenants als extern behandeln (ORGANISATION_ANDERE = "extern"). Maßgeblich ist die Firma des
ABSENDERS; sie ergibt sich aus den eingetragenen Mail-Domänen (`firma`). Nicht zugeordnete eigene Domänen bleiben intern.

Beide Quellen werden NIE live abgefragt (heißer SMTP-Pfad), nur der
vorhandene Zwischenspeicher gelesen. Ist beides leer, ist „intern“ unbekannt:
`alle_intern` liefert dann False — im Zweifel extern, damit eine interne
Signatur nie nach außen geht.
"""
from __future__ import annotations

import logging
import re

log = logging.getLogger(__name__)


def _domaenen() -> set[str]:
    try:
        import setup_wizard
        d = setup_wizard._domaenen_von_platte() or {}
        return {x.strip().lower() for x in d.get("domaenen") or [] if x}
    except Exception as exc:                                 # noqa: BLE001
        log.debug("Domänenliste nicht lesbar: %s", exc)
        return set()


def _postfaecher() -> set[str]:
    try:
        import exo_mailboxes
        return exo_mailboxes.known_addresses() | exo_mailboxes.hybrid_addresses()
    except Exception as exc:                                 # noqa: BLE001
        log.debug("Postfachliste nicht lesbar: %s", exc)
        return set()


def ist_intern(adresse: str, postfaecher: set[str] | None = None,
               domaenen: set[str] | None = None) -> bool:
    adr = (adresse or "").strip().lower()
    if "@" not in adr:
        return False
    postfaecher = _postfaecher() if postfaecher is None else postfaecher
    domaenen = _domaenen() if domaenen is None else domaenen
    return adr in postfaecher or adr.rsplit("@", 1)[1] in domaenen


def _domaenen_je_firma() -> dict[str, str]:
    """{Mail-Domäne: Organisation}; leer, solange es nur eine Organisation gibt."""
    import ews_organisation as eo
    if not eo.mehrere():
        return {}
    aus: dict[str, str] = {}
    doppelt = set()
    for org in eo.alle():
        for d in domaenen_liste(eo.wert("ORGANISATION_DOMAENEN", org)):
            if aus.setdefault(d, org) != org:
                doppelt.add(d)
    return {d: o for d, o in aus.items() if d not in doppelt}


def domaenen_liste(text) -> list[str]:
    return list(dict.fromkeys(d.strip().lower().lstrip("@").rstrip(".") for d in str(text or "").replace(";", ",").split(",") if d.strip()))


def domaenen_ohne_firma() -> list[str]:
    """Eigene Domänen des Tenants, die bei mehreren Firmen keiner zugeordnet sind. Sie gelten für alle als intern."""
    import ews_organisation as eo
    if not eo.mehrere():
        return []
    return sorted(d for d in _domaenen() - set(_domaenen_je_firma()) if not d.endswith(".onmicrosoft.com"))


def firmen_stand() -> tuple[str, str]:
    """(zustand, text) der Statuszeile „Mehrere Firmen“ — EINE Quelle für die Seite und das Nachführen nach dem Speichern."""
    ohne = domaenen_ohne_firma()
    if ohne:
        return "warnung", "Keiner Firma zugeordnet, gelten für alle als intern: " + ", ".join(ohne)
    return "ok", "Alle bekannten Domänen des Tenants sind einer Firma zugeordnet."


def firma_pruefen(clean: dict, org: str) -> str:
    """Fehlertext oder ""; normalisiert die Felder in `clean`."""
    import ews_organisation as eo
    if "ORGANISATION_ANDERE" in clean and clean["ORGANISATION_ANDERE"] not in ("intern", "extern"):
        return "Mails an die anderen Firmen gelten als „intern“ oder „extern“"
    if "ORGANISATION_DOMAENEN" not in clean:
        return ""
    liste = domaenen_liste(clean["ORGANISATION_DOMAENEN"])
    for d in liste:
        if not re.fullmatch(r"(?=.{4,253}$)(?:[a-z0-9äöüß](?:[a-z0-9äöüß-]{0,61}[a-z0-9äöüß])?\.)+[a-z0-9-]{2,63}", d):
            return f"„{d[:60]}“ ist keine Mail-Domäne. Trenne mehrere mit Komma"
        for o in eo.alle():
            if o != org and d in domaenen_liste(eo.wert("ORGANISATION_DOMAENEN", o)):
                return f"Die Domäne „{d}“ gehört schon zur Firma „{eo.name(o)}“"
    clean["ORGANISATION_DOMAENEN"] = ", ".join(liste)
    return ""


def firma(adresse: str, je: dict[str, str] | None = None) -> str | None:
    """Organisation der Mail-Domäne, None ohne Zuordnung."""
    je = _domaenen_je_firma() if je is None else je
    return je.get((adresse or "").strip().lower().rsplit("@", 1)[-1])


def _andere_firmen_extern(absender: str) -> tuple[str, dict[str, str]] | None:
    """(Firma des Absenders, Domänen je Firma), wenn sie Post an die anderen Firmen als extern behandelt."""
    je = _domaenen_je_firma()
    eigene = firma(absender, je) if je else None
    if eigene is None:
        return None
    import ews_organisation as eo
    return (eigene, je) if str(eo.wert("ORGANISATION_ANDERE", eigene) or "").strip().lower() == "extern" else None


def alle_intern(adressen, absender: str) -> bool:
    """True nur, wenn es mindestens eine Adresse gibt und JEDE aus Sicht von `absender` intern ist. Für Signatur, Banner,
    Disclaimer und Verschlüsselungswunsch, nicht für Sicherheitsprüfungen (siehe oben)."""
    liste = [a for a in (adressen or []) if (a or "").strip()]
    if not liste:
        return False
    postfaecher, domaenen = _postfaecher(), _domaenen()
    if not postfaecher and not domaenen:
        return False
    if not all(ist_intern(a, postfaecher, domaenen) for a in liste):
        return False
    trennung = _andere_firmen_extern(absender)
    return trennung is None or all(firma(a, trennung[1]) in (None, trennung[0]) for a in liste)
