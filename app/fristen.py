"""Einstellungen in Tagen: EINE Stelle für Vorgabe, Grenzen, Prüfen und Lesen.

An diesen Zahlen hängen das Löschen von Protokollen und Portal-Nachrichten, die Erneuerung und die Warnungen. Eine negative
Frist legt die Grenze in die Zukunft, dann ist alles „zu alt“. Eine übergroße sprengt den Kalender (OverflowError), schon
beim Start. Deshalb wird beim Speichern abgewiesen UND beim Lesen begrenzt: Der Wert kann auch aus einem Backup oder einer
älteren Fassung stammen.
"""
from __future__ import annotations

import settings_store

# Schlüssel → (Vorgabe, größter Wert in der Oberfläche, Bezeichnung); der kleinste ist immer 1.
WERTE = {
    "LOG_RETENTION_DAYS": (30, 3650, "Log-Aufbewahrung"),
    "NACHWEIS_RETENTION_DAYS": (90, 3650, "Mailprotokoll"),
    "KRYPTO_LOG_RETENTION_DAYS": (730, 3650, "Krypto/Fehler-Aufbewahrung"),
    "AENDERUNGEN_RETENTION_DAYS": (365, 3650, "Aufbewahrung des Änderungsprotokolls"),
    "SECURE_PORTAL_RETENTION_DAYS": (30, 365, "Aufbewahrung im E-Mail-Portal"),
    "LE_RENEW_DAYS": (14, 30, "Tage vor Ablauf erneuern"),
    "CERT_WARN_DAYS": (14, 90, "Warnung vor dem Ablauf"),
    "CERT_ORDER_DAYS": (14, 60, "Bestellen vor dem Ablauf"),
}
# Beim Lesen gilt nur diese Obergrenze: Einen früher gespeicherten größeren Wert zu kürzen, löschte Einträge.
LESEN_BIS = 36500


def _zahl(wert) -> int | None:
    if isinstance(wert, bool):
        return None
    try:
        return int(str(wert).strip())
    except ValueError:
        return None


def tage(schluessel: str) -> int:
    """Die geltende Frist, immer zwischen 1 und LESEN_BIS; Unbrauchbares gilt als nicht gesetzt."""
    zahl = _zahl(settings_store.get(schluessel))
    if zahl is None or zahl < 1:
        return WERTE[schluessel][0]
    return min(zahl, LESEN_BIS)


def pruefen(clean: dict) -> None:
    """Eingaben aus der Oberfläche prüfen und als Zahl ablegen; ValueError mit Text für den Administrator."""
    for k, (_vorgabe, bis, name) in WERTE.items():
        if k not in clean:
            continue
        zahl = _zahl(clean[k])
        if zahl is None or not 1 <= zahl <= bis:
            raise ValueError(f"{name}: eine ganze Zahl von 1 bis {bis}")
        clean[k] = zahl
