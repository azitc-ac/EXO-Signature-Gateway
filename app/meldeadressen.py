"""Namen und Adressen der beiden Exchange-Objekte für Mitteilungen des Gateways: Gruppe der Admins und Absenderpostfach.

Der Gateway-Name steht vorn, damit Mitarbeiter den Absender zuordnen können und ein Unternehmen seinen eigenen Namen verwendet.
Vorgeschlagen wird nur beim Anlegen; vorhandene Objekte behalten Namen und Adresse.
"""
from __future__ import annotations

import re
import unicodedata

GRUPPE, POSTFACH = "gruppe", "postfach"
_ZUSATZ = {GRUPPE: " - Admins", POSTFACH: " - Mitteilungen"}
_ADRESSE = {GRUPPE: "admin.exogw", POSTFACH: "noreply.exogw"}
_LOKAL = re.compile(r"[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*")
_DOMAENE = re.compile(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
NAME_HOECHSTENS = 256          # DisplayName; der Name des Objekts darf nur 64 Zeichen haben


def vorschlag(art: str, gateway_name: str) -> dict:
    return {"name": gateway_name + _ZUSATZ[art], "adresse": _ADRESSE[art]}


def pruefen(art: str, gateway_name: str, name: str, adresse: str) -> dict:
    """Eingaben prüfen: {name, alias, smtp, fehler}. Leere Felder bekommen den Vorschlag; `smtp` nur, wenn eine Domäne genannt ist."""
    v = vorschlag(art, gateway_name)
    name, adresse = " ".join(name.split()) or v["name"], adresse.strip() or v["adresse"]
    alias, at, domaene = adresse.partition("@")
    fehler = ""
    if len(name) > NAME_HOECHSTENS:
        fehler = f"Der Name ist zu lang: {len(name)} Zeichen, höchstens {NAME_HOECHSTENS}."
    elif not _LOKAL.fullmatch(alias) or len(alias) > 64 or (at and not _DOMAENE.fullmatch(domaene)):
        fehler = "Die Adresse ist ungültig. Beispiel: " + v["adresse"] + " oder " + v["adresse"] + "@example.com"
    return {"name": name, "alias": alias, "smtp": adresse if at else "", "fehler": fehler}


def objektname(anzeige: str) -> str:
    """Der Name des Objekts in Exchange: höchstens 64 Zeichen, bei Postfächern ohne Umlaute. Angezeigt wird der DisplayName."""
    ersatz = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss", "–": "-"}
    text = unicodedata.normalize("NFKD", "".join(ersatz.get(z, z) for z in anzeige)).encode("ascii", "ignore").decode()
    if len(text) > 64:                                  # die Unterscheidung steht hinten
        kopf, trenner, ende = text.rpartition(" - ")
        text = kopf[:64 - len(trenner + ende)].rstrip() + trenner + ende if trenner and len(trenner + ende) < 40 else text[:64]
    return text.strip()
