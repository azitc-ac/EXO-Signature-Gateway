"""Welchen Add-in-Code führt Outlook TATSÄCHLICH aus? — gemessen, nicht angenommen.

Die Postfachprüfung kennt die Fassung des MANIFESTS, die Exchange einem Postfach
ausgeliefert hat (Get-App). Der Code, den Outlook ausführt, ist etwas anderes:
Das klassische Outlook legt die Laufzeit (bundle.js) im Wef-Ordner ab und
erneuert sie nur beim Start von Outlook (MS Learn, „Troubleshoot event-based
add-ins“). Ein aktuelles Manifest sagt daher nicht, dass auch der Code aktuell ist.

Der Beleg liegt im Abruf selbst: Die Laufzeit schickt mit jedem Abruf ihre
eigene Fassung (`js`, aus `EXO_VERFASSEN.fassung`) und die Plattform (`client`).
Das Gateway kennt zugleich seine eigene Fassung. Dieses Modul hält je Postfach
und Client fest, was zuletzt gesehen wurde:

* `js`       — Fassung des Codes im Client
* `gateway`  — Fassung des Gateways ZUM ZEITPUNKT des Abrufs
* `zuletzt`  — Zeitpunkt des Abrufs

Die Gegenüberstellung `js` gegen `gateway` (nicht gegen die heutige Fassung) ist
der Beleg: Ein Client, der beim Abruf eine ältere Fassung als das Gateway lief,
hat sie damals wirklich ausgeführt. Trug er genau die Fassung des Gateways, das
Gateway wurde seither aber aktualisiert, ist der Stand NICHT MEHR GEMESSEN
(`SEIT_UPDATE`) — weder „aktuell“ noch „veraltet“.

Gemerkt wird nur für Postfächer, die das Gateway betreut (sonst ließe sich der
Bestand mit erfundenen Adressen füllen), und höchstens einmal je Tag, solange sich
Stand und Client nicht ändern.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import settings_store

KEY = "_ADDIN_LAUFZEIT"

AKTUELL = "aktuell"            # js == Gateway beim Abruf, und das Gateway ist seither unverändert
VERALTET = "veraltet"          # js < Gateway beim Abruf: Outlook führte alten Code aus
SEIT_UPDATE = "seit_update"    # js == Gateway beim Abruf, Gateway seither aktualisiert: nicht neu gemessen
NEUER = "neuer"                # js > Gateway beim Abruf (Rückbau des Gateways) — kein Befund

AUFBEWAHRUNG_TAGE = 14
MAX_POSTFAECHER = 1000
MAX_CLIENTS = 8

# Das Senden-Add-in meldet sich unter „<Client>-senden“ im selben Speicher; die Anzeige trennt beide.
SENDEN = "-senden"

NEUSTART = "Outlook ganz beenden und neu starten; der Stand ändert sich beim nächsten Abruf."


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _gateway() -> str:
    import config
    return str(config.VERSION)


def _tupel(v) -> tuple[int, ...] | None:
    try:
        return tuple(int(t) for t in str(v).strip().split("."))
    except ValueError:
        return None


def _bereinigt(js) -> str:
    """Nur Ziffern und Punkte, wie `_herkunft` — der Wert kommt vom Client."""
    return "".join(z for z in str(js or "") if z.isascii() and (z.isdigit() or z == "."))[:20]


def _schluessel(adresse: str) -> str:
    """Postfach-Eintrag der Konfiguration (Haupt- oder Nebenadresse); leer, wenn das
    Gateway das Postfach nicht betreut."""
    import mailbox_match
    a = (adresse or "").strip().lower()
    if not a or "@" not in a or len(a) > 254:
        return ""
    return mailbox_match.match_sender_key(settings_store.get("MAILBOX_CONFIG") or {}, a) or ""


def _stand() -> dict:
    s = settings_store.get(KEY)
    return dict(s) if isinstance(s, dict) else {}


def _frisch(stand: dict, jetzt: datetime) -> dict:
    grenze = (jetzt - timedelta(days=AUFBEWAHRUNG_TAGE)).isoformat()
    aus = {}
    for pf, clients in stand.items():
        if not isinstance(clients, dict):
            continue
        rest = {c: e for c, e in clients.items()
                if isinstance(e, dict) and str(e.get("zuletzt", "")) >= grenze}
        if rest:
            aus[pf] = rest
    return aus


def gesehen(adresse: str, client: str, js, jetzt: datetime | None = None,
            gateway: str | None = None) -> bool:
    """Ein Abruf des Verfassen-Add-ins: `js` ist die Fassung der Laufzeit im Client.
    True = gespeichert. Ohne `js` (Laufzeit vor v1.15.x) wird nichts festgehalten —
    „unbekannt“ ist ehrlicher als ein erfundener Wert."""
    js = _bereinigt(js)
    if not js or _tupel(js) is None:
        return False
    pf = _schluessel(adresse)
    if not pf:
        return False
    client = "".join(z for z in str(client or "unbekannt") if z.isascii() and (z.isalnum() or z in "._-"))[:20] \
        or "unbekannt"
    jetzt = jetzt or _jetzt()
    gw = gateway or _gateway()
    stand = _frisch(_stand(), jetzt)
    clients = dict(stand.get(pf) or {})
    alt = clients.get(client) or {}
    if (alt.get("js") == js and alt.get("gateway") == gw
            and str(alt.get("zuletzt", ""))[:10] == jetzt.date().isoformat()):
        return False                        # höchstens ein Schreibvorgang je Tag und unverändertem Stand
    if pf not in stand and len(stand) >= MAX_POSTFAECHER:
        return False
    if client not in clients and len(clients) >= MAX_CLIENTS:
        return False
    clients[client] = {"js": js, "gateway": gw, "zuletzt": jetzt.isoformat()}
    stand[pf] = clients
    settings_store.force_update({KEY: stand})
    return True


def lage(js: str, gateway_damals: str, gateway_jetzt: str) -> str:
    """Einordnung EINES gemessenen Stands. Zahlen werden als Tupel verglichen
    (1.15.9 < 1.15.10), nie als Text."""
    j, g, h = _tupel(js), _tupel(gateway_damals), _tupel(gateway_jetzt)
    if j is None or g is None or h is None:
        return SEIT_UPDATE
    if j < g:
        return VERALTET
    if j > g:
        return NEUER
    return AKTUELL if g == h else SEIT_UPDATE


def stand_je_client(adresse: str, jetzt: datetime | None = None, art: str = "verfassen") -> list[dict]:
    """Gemessener Stand je Client des Postfachs, neueste zuerst. Leer = nie gemessen.
    `art`: "verfassen" (Standard) oder "senden" — jedes Add-in führt eigenen Code aus."""
    jetzt = jetzt or _jetzt()
    pf = _schluessel(adresse)
    if not pf:
        return []
    heute = _gateway()
    zeilen = []
    for client, e in (_frisch(_stand(), jetzt).get(pf) or {}).items():
        if client.endswith(SENDEN) != (art == "senden"):
            continue
        if art == "senden":
            client = client[:-len(SENDEN)]
        zeilen.append({"client": client, "js": e.get("js", ""), "gateway": e.get("gateway", ""),
                       "zuletzt": e.get("zuletzt", ""),
                       "lage": lage(e.get("js", ""), e.get("gateway", ""), heute)})
    zeilen.sort(key=lambda z: z["zuletzt"], reverse=True)
    return zeilen


def veraltet(adresse: str, jetzt: datetime | None = None) -> list[dict]:
    return [z for z in stand_je_client(adresse, jetzt) if z["lage"] == VERALTET]


def kurz(zeilen: list[dict]) -> str:
    """„PC 1.15.67, Web 1.15.87“ — für die Statuszeile."""
    return ", ".join(f"{z['client']} {z['js']}" for z in zeilen)


def uebersicht(jetzt: datetime | None = None) -> dict:
    """{postfaecher: N, eintraege: [...], gateway, tage} — Postfächer, bei denen mindestens ein
    Client beim letzten Abruf veralteten Code ausführte, neueste zuerst."""
    jetzt = jetzt or _jetzt()
    heute = _gateway()
    zeilen = []
    for pf, clients in _frisch(_stand(), jetzt).items():
        alt = [{"client": c, "js": e.get("js", ""), "gateway": e.get("gateway", ""),
                "zuletzt": e.get("zuletzt", "")}
               for c, e in clients.items()
               if lage(e.get("js", ""), e.get("gateway", ""), heute) == VERALTET]
        if alt:
            alt.sort(key=lambda z: z["zuletzt"], reverse=True)
            zeilen.append({"adresse": pf, "clients": alt, "zuletzt": alt[0]["zuletzt"]})
    zeilen.sort(key=lambda z: z["zuletzt"], reverse=True)
    return {"postfaecher": len(zeilen), "eintraege": zeilen[:20], "gateway": heute,
            "tage": AUFBEWAHRUNG_TAGE}
