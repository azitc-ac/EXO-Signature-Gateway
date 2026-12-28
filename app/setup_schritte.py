"""Schritte des Einrichtungsassistenten: Reihenfolge, Titel, Nummern und Sichtbarkeit.

EINE Quelle. Die Vorlage holt Nummer und Titel jeder Karte und jeden Verweis
(„Schritt N (Titel)“) von hier; feste Nummern stehen nirgends. Außerhalb
des Assistenten nennen Texte den TITEL, nicht die Nummer: Die Nummer hängt davon
ab, welche Schritte in der gewählten Betriebsart zutreffen.
tests/test_setup_schritte.py prüft Reihenfolge, Sichtbarkeit und Nummern gegen
die gerenderte Seite.

Die Betriebsart steht vor dem Zertifikat: Sie entscheidet, wofür es gebraucht wird.

Der Add-in-Schritt steht in ALLEN Betriebsarten direkt hinter der
App-Registrierung: Microsoft verteilt ein Add-in bis zu 72 Stunden lang, und
diese Zeit soll parallel zur übrigen Einrichtung laufen. Seine Voraussetzungen
(öffentlicher Name, Zertifikat, App mit NAA-Einträgen) sind in jeder Betriebsart
dieselben und entstehen davor.
"""
from __future__ import annotations

from typing import Iterable

MODI = ("smtp", "graph", "graph_plus", "addin")
ALLE = MODI
OHNE_ADDIN_MODUS = ("smtp", "graph", "graph_plus")     # Mailfluss durchs Gateway
MIT_SMIME = ("smtp", "graph_plus")                     # Betriebsarten, die S/MIME können

# (Schritt, Betriebsarten, in denen er zutrifft, Titel) — in der Reihenfolge der Seite.
SCHRITTE: list[tuple[str, tuple[str, ...], str]] = [
    ("step-1", ALLE, "Adminzugang sichern"),
    ("step-2", ALLE, "Öffentlicher Hostname"),
    ("step-mode", ALLE, "Modus & Funktionen"),
    ("step-bausteine", OHNE_ADDIN_MODUS, "Signatur und Banner: Add-in oder Gateway"),
    ("step-le", ALLE, "TLS-Zertifikat"),         # HTTPS; bei smtp auch für den Listener
    ("step-gateway-name", ALLE, "Gateway-Name"),
    ("step-3", ALLE, "Entra-Login"),
    ("step-4", ALLE, "Entra App-Registrierung"),  # Zertifikat, ManageAsApp, Rolle, NAA
    ("step-addin", ALLE, "Outlook Add-in"),       # die 72-Stunden-Uhr läuft ab hier
    ("step-7", OHNE_ADDIN_MODUS, "EXO Outbound Connector + Transport Rule"),
    ("step-smime", MIT_SMIME, "S/MIME – Inbound Transport-Regeln"),
    ("step-imap", ("graph_plus",), "IMAP-Zugriff einrichten"),
    ("step-10", ALLE, "Verbindungstest & Abnahme"),
    ("step-entra-users", ALLE, "Entra-Konten für SSO-Login"),
    ("step-watcher", ALLE, "Update-Dienst"),
    # Ab hier „Optional, später“: ohne Nummer, nie der nächste Schritt.
    ("step-app-pool", ALLE, "App-Pool"),
    ("step-keyvault", MIT_SMIME, "Azure Key Vault"),       # Schlüssel für S/MIME
]
SICHTBAR = {s: modi for s, modi, _ in SCHRITTE}
TITEL = {s: titel for s, _, titel in SCHRITTE}
REIHENFOLGE = [s for s, _, _ in SCHRITTE]
OPTIONAL = frozenset({"step-app-pool", "step-keyvault"})

# Nur zu sehen, wenn S/MIME gewählt ist.
NUR_SMIME = frozenset({"step-smime", "step-keyvault"})

# Wer diese Schritte auslässt, kann trotzdem weitermachen: Der Name hat eine
# brauchbare Vorgabe, das Add-in ist je nach Betriebsart freiwillig. Sind sie
# offen, wird deshalb der nächste Schritt gleich mit aufgeklappt.
HAELT_NICHT_AUF = frozenset({"step-gateway-name", "step-addin"})


def sichtbar(schritt: str, modus: str, smime: bool = True) -> bool:
    """Trifft der Schritt zu? Unbekannte Schritte: ja."""
    if schritt in NUR_SMIME and not smime:
        return False
    return modus in SICHTBAR.get(schritt, ALLE)


def nummern(modus: str, smime: bool = True) -> dict[str, int]:
    """Fortlaufende Nummer je sichtbarem Schritt; optionale tragen keine."""
    zaehlt = [s for s in REIHENFOLGE if s not in OPTIONAL and sichtbar(s, modus, smime)]
    return {s: i for i, s in enumerate(zaehlt, 1)}


def verweis(schritt: str, modus: str, smime: bool = True) -> str:
    """„Schritt N (Titel)“; ohne Nummer (optional, nicht zutreffend) nur der Titel."""
    nr = nummern(modus, smime).get(schritt)
    return f"Schritt {nr} ({TITEL[schritt]})" if nr else f"„{TITEL[schritt]}“"


def aufgeklappt(modus: str, smime: bool, erledigt: Iterable[str], abgeschlossen: bool = False) -> set[str]:
    """Welche Schritte offen stehen: der erste noch nicht erledigte. Hält der nicht auf, während der
    Einrichtung auch der nächste — sonst stünde man vor einem Schritt, den man gar nicht machen will."""
    fertig, offen = set(erledigt), set()
    for s in nummern(modus, smime):
        if s in fertig:
            continue
        offen.add(s)
        if abgeschlossen or s not in HAELT_NICHT_AUF:
            break
    return offen
