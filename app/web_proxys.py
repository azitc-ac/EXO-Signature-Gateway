"""Vertrauenswürdige Proxys vor der Weboberfläche: woher die echte Client-Adresse kommt.

Hinter einem Reverse-Proxy, einer SNI-Weiche oder einem Lastverteiler sieht das Gateway als Absender jeder Anfrage die
Adresse des Proxys. Alles, was an der Absenderadresse hängt (Begrenzung von Anmeldeversuchen und Meldungen,
Sperren, Protokollzeilen), träfe dann alle Nutzer gemeinsam. Die Adresse des Anrufers steht im Kopf `X-Forwarded-For` —
den aber jeder Client selbst setzen kann. Deshalb gilt er NUR, wenn die Verbindung von einem eingetragenen Proxy kommt
(Einstellung `WEBUI_VERTRAUTE_PROXYS`, leer = aus; die eigene Maschine, 127.0.0.1, gilt immer). uvicorn übernimmt die
Auswertung (von rechts her die erste Adresse, die nicht zu einem vertrauten Proxy gehört); `request.client` ist danach die
echte Adresse. Die Einstellung wird beim Start gelesen: Änderungen wirken nach einem Neustart.

Die Adresse einer Anfrage liest man nur über `webui.deps.client_ip(request)`, nie über `request.client.host`.
"""
from __future__ import annotations

SCHLUESSEL = "WEBUI_VERTRAUTE_PROXYS"
IMMER = ("127.0.0.1", "::1")


def normalisieren(werte) -> list[str]:
    """Eingabe (Liste oder Text mit Komma/Leerzeichen) → geprüfte Adressen/Netze; ValueError bei einem ungültigen Eintrag.
    Dieselbe Prüfung wie bei den PROXY-Quellen für Port 25."""
    import smtp_proxy
    return smtp_proxy.normalisieren(werte)


def forwarded_allow_ips() -> str:
    """Wert für uvicorns `forwarded_allow_ips`: die eigene Maschine plus die eingetragenen Proxys. Ein Eintrag, der nicht
    wie eine Adresse oder ein Netz aussieht, wird übergangen — nie zu „alle“ erweitert."""
    import settings_store
    try:
        eingetragen = normalisieren(settings_store.get(SCHLUESSEL) or [])
    except ValueError:
        eingetragen = []
    return ",".join(list(IMMER) + eingetragen)


# ── PROXY-Protokoll (v1 und v2) vor TLS ──────────────────────────────────────
# Eine Weiche, die die Verbindung auf TCP-Ebene durchreicht (nginx stream, HAProxy im TCP-Modus), kann keinen
# X-Forwarded-For-Kopf setzen; sie stellt der Verbindung stattdessen einen PROXY-Vorspann voran. Ausgewertet wird er
# NUR für Verbindungen von eingetragenen Proxys (dieselbe Liste wie oben) — von jeder anderen Quelle wäre er eine
# frei erfundene Absenderangabe. Ein eingetragener Proxy, der keinen vorangestellt (die Verbindung beginnt direkt mit
# dem TLS-Handshake oder einer HTTP-Anfrage), wird wie jede andere Verbindung behandelt.
import ipaddress  # noqa: E402

_V2_KENNUNG = b"\r\n\r\n\x00\r\nQUIT\n"
_V1_MAX = 107
_V2_MAX_NUTZLAST = 4000
_netze_stand: tuple = ((), [])


def _netze() -> list:
    global _netze_stand
    import settings_store
    roh = tuple(settings_store.get(SCHLUESSEL) or [])
    if roh != _netze_stand[0]:
        netze = []
        for t in roh:
            try:
                netze.append(ipaddress.ip_network(t, strict=False))
            except ValueError:
                continue
        _netze_stand = (roh, netze)
    return _netze_stand[1]


def ist_proxy(ip: str) -> bool:
    """Steht `ip` in der Liste der vertrauten Proxys? (Die eigene Maschine zählt hier NICHT automatisch.)"""
    try:
        adr = ipaddress.ip_address(ip or "")
    except ValueError:
        return False
    if getattr(adr, "ipv4_mapped", None):
        adr = adr.ipv4_mapped
    return any(adr in n for n in _netze())


def _adresse(ip: str, port: str) -> tuple[str, int]:
    p = int(port)
    if not 0 <= p <= 65535:
        raise ValueError("Port außerhalb des Bereichs")
    return str(ipaddress.ip_address(ip)), p


def proxy_kopf(daten: bytes) -> tuple[str, int, tuple[str, int] | None]:
    """Den Anfang einer Verbindung auf einen PROXY-Vorspann prüfen.

    Liefert (Zustand, Länge, Adresse): `kein` (beginnt anders, nichts zu lesen), `mehr` (könnte einer werden, es fehlen
    Bytes) oder `ok` (Länge des Vorspanns, Ursprungsadresse oder None für UNKNOWN/LOCAL). ValueError bei einem
    Vorspann, der begonnen hat und fehlerhaft ist — die Verbindung ist dann zu schließen."""
    if daten.startswith(b"PROXY "):
        ende = daten.find(b"\r\n", 0, _V1_MAX)
        if ende < 0:
            if len(daten) >= _V1_MAX:
                raise ValueError("PROXY v1: Zeile zu lang")
            return "mehr", 0, None
        teile = daten[:ende].decode("ascii", "replace").split(" ")
        if len(teile) >= 2 and teile[1] == "UNKNOWN":
            return "ok", ende + 2, None
        if len(teile) != 6 or teile[1] not in ("TCP4", "TCP6"):
            raise ValueError("PROXY v1: unbekannte Form")
        try:
            quelle = _adresse(teile[2], teile[4])
            ipaddress.ip_address(teile[3])
            int(teile[5])
        except ValueError as exc:
            raise ValueError(f"PROXY v1: ungültig ({exc})") from None
        if (":" in teile[2]) != (teile[1] == "TCP6"):
            raise ValueError("PROXY v1: Familie passt nicht zur Adresse")
        return "ok", ende + 2, quelle
    if daten[:12] == _V2_KENNUNG or (len(daten) < 12 and _V2_KENNUNG.startswith(daten)):
        if len(daten) < 16:
            return "mehr", 0, None
        if daten[12] >> 4 != 2:
            raise ValueError("PROXY v2: unbekannte Version")
        nutzlast = int.from_bytes(daten[14:16], "big")
        if nutzlast > _V2_MAX_NUTZLAST:
            raise ValueError("PROXY v2: Vorspann zu lang")
        gesamt = 16 + nutzlast
        if len(daten) < gesamt:
            return "mehr", 0, None
        befehl, familie = daten[12] & 0x0F, daten[13]
        if befehl == 0:                                   # LOCAL: Zustandsprüfung des Proxys
            return "ok", gesamt, None
        if befehl != 1:
            raise ValueError("PROXY v2: unbekannter Befehl")
        if familie == 0x11 and nutzlast >= 12:
            return "ok", gesamt, (str(ipaddress.IPv4Address(daten[16:20])), int.from_bytes(daten[24:26], "big"))
        if familie == 0x21 and nutzlast >= 36:
            return "ok", gesamt, (str(ipaddress.IPv6Address(daten[16:32])), int.from_bytes(daten[48:50], "big"))
        return "ok", gesamt, None                         # UNSPEC, UNIX, UDP: keine nutzbare TCP-Adresse
    if b"PROXY ".startswith(daten) and daten:
        return "mehr", 0, None
    return "kein", 0, None
