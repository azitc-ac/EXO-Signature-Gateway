"""Das Verfassen-Add-in hat aufgegeben, bevor es das Gateway fragte.

Ein Add-in, das vor dem Abruf der Signatur stehen bleibt, hinterlässt am Server
nichts: Es kommt kein Abruf, also auch keine Zeile. Bei „Nur Add-in“ bekäme ein
Nutzer dann keine Signatur, und niemand merkt es. Deshalb meldet das Add-in
solche Abbrüche selbst (POST …/meldung, ohne Anmeldung, wenn es keine hat) —
dieses Modul führt Buch, die Einstellungsseite zeigt es.

Was zählt (`ARTEN`):

* `zeitgrenze`        — die Kette bis zur Antwort des Gateways kam in der
                        Zeitgrenze nicht an (z. B. hängt die stille Anmeldung)
* `ohne_api`          — dem Client fehlen die Schnittstellen zum Setzen einer
                        Signatur (ältere Clients, Handy vor der Freischaltung)
* `ohne_typ`          — der Client nennt die Art des Entwurfs nicht
* `fehler_vor_abruf`  — ein Fehler vor dem Abruf (Anmeldung, Empfänger lesen …)

Ein Eintrag je Postfach. Er verschwindet, sobald dasselbe Postfach das Gateway
wieder erfolgreich fragt (`erledigt`) oder nach `AUFBEWAHRUNG_TAGE`. So steht
auf der Seite nur, was JETZT nicht funktioniert.

Die Adresse stammt bei einer Meldung ohne Anmeldung vom Client und ist damit
nur eine Angabe. Sie zählt nur, wenn sie ein bekanntes Postfach des Tenants
ist (`exo_mailboxes.known_addresses`; solange der Bestand nicht geladen ist,
gilt jede wohlgeformte Adresse), und der Bestand ist begrenzt (`MAX_EINTRAEGE`),
damit niemand ihn mit erfundenen Adressen füllt.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import settings_store

KEY = "_ADDIN_ABBRUCH"
ARTEN = ("zeitgrenze", "ohne_api", "ohne_typ", "fehler_vor_abruf")
# Fehler (die Postfach-Nutzer sollen eine Signatur bekommen und bekommen sie nicht)
# gegen Eigenschaft des Clients (kann nichts setzen, kein Fehler des Gateways).
FEHLER = ("zeitgrenze", "fehler_vor_abruf")
ART_TEXT = {
    "zeitgrenze": "hing vor dem Abruf (Zeitgrenze)",
    "ohne_api": "Client ohne Schnittstellen zum Setzen",
    "ohne_typ": "Client nennt die Art des Entwurfs nicht",
    "fehler_vor_abruf": "Fehler vor dem Abruf",
}
AUFBEWAHRUNG_TAGE = 14
MAX_EINTRAEGE = 200


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _adresse(roh) -> str:
    a = str(roh or "").strip().lower()
    if len(a) > 254 or a.count("@") != 1 or not all(z.isprintable() and not z.isspace() for z in a):
        return ""
    name, _, domain = a.partition("@")
    return a if name and "." in domain else ""


def _bekannt(adresse: str) -> bool:
    import exo_mailboxes
    try:
        bestand = exo_mailboxes.known_addresses()
    except Exception:                                        # noqa: BLE001
        return True
    return (not bestand) or adresse in bestand


def _stand() -> dict:
    s = settings_store.get(KEY)
    return dict(s) if isinstance(s, dict) else {}


def _frisch(eintraege: dict, jetzt: datetime) -> dict:
    grenze = (jetzt - timedelta(days=AUFBEWAHRUNG_TAGE)).isoformat()
    return {a: e for a, e in eintraege.items()
            if isinstance(e, dict) and str(e.get("zuletzt", "")) >= grenze}


def merken(adresse, art: str, schritt: str = "", angemeldet: bool = False,
           jetzt: datetime | None = None, client: str = "") -> bool:
    """Abbruch eines Postfachs festhalten. `angemeldet`: die Adresse stammt aus
    einem geprüften Token. True = gemerkt."""
    a = _adresse(adresse)
    if not a or art not in ARTEN:
        return False
    if not angemeldet and not _bekannt(a):
        return False
    jetzt = jetzt or _jetzt()
    stand = _frisch(_stand(), jetzt)
    if a not in stand and len(stand) >= MAX_EINTRAEGE:
        return False
    alt = stand.get(a) or {}
    stand[a] = {"art": art, "schritt": "".join(z for z in str(schritt)[:60] if z.isprintable()),
                "zuletzt": jetzt.isoformat(), "anzahl": int(alt.get("anzahl") or 0) + 1,
                "geprueft": bool(angemeldet),
                "client": "".join(z for z in str(client)[:30] if z.isprintable())}
    settings_store.force_update({KEY: stand})
    return True


def erledigt(adresse) -> bool:
    """Das Postfach hat das Gateway erfolgreich gefragt: kein Abbruch mehr offen."""
    a = _adresse(adresse)
    stand = _stand()
    if not a or a not in stand:
        return False
    stand.pop(a)
    settings_store.force_update({KEY: stand})
    return True


def offener_fehler(adresse, jetzt: datetime | None = None) -> str:
    """Text des letzten Abbruchs dieses Postfachs, solange danach kein Abruf gelang; sonst leer."""
    a = _adresse(adresse)
    e = _stand().get(a) if a else None
    if not e or e.get("art") not in FEHLER or not _frisch({a: e}, jetzt or _jetzt()):
        return ""
    return ART_TEXT.get(e["art"], e["art"])


def uebersicht(jetzt: datetime | None = None) -> dict:
    """{postfaecher: N, eintraege: [...], hinweise: [...]}, neueste zuerst — nur Einträge
    innerhalb der Aufbewahrung. `eintraege` sind Fehler (FEHLER), `hinweise` die
    Eigenschaften alter Clients; `postfaecher` zählt nur die Fehler."""
    jetzt = jetzt or _jetzt()
    stand = _frisch(_stand(), jetzt)
    zeilen = [{"adresse": a, "art": e.get("art", ""), "text": ART_TEXT.get(e.get("art", ""), ""),
               "schritt": e.get("schritt", ""), "zuletzt": e.get("zuletzt", ""),
               "anzahl": int(e.get("anzahl") or 0), "client": e.get("client", "")}
              for a, e in stand.items()]
    zeilen.sort(key=lambda z: z["zuletzt"], reverse=True)
    fehler = [z for z in zeilen if z["art"] in FEHLER]
    hinweise = [z for z in zeilen if z["art"] not in FEHLER]
    return {"postfaecher": len(fehler), "eintraege": fehler[:20],
            "hinweise": hinweise[:20], "tage": AUFBEWAHRUNG_TAGE}
