"""Abrufe von Adressen, die jemand anderes bestimmt — der EINE Weg.

Zertifikate nennen Adressen ihrer Sperrliste und ihres Ausstellers. Das Gateway folgt ihnen nur ins öffentliche
Internet: http/https auf den Standard-Ports, keine internen, lokalen oder Metadaten-Adressen. Verbunden wird mit genau
der Adresse, die geprüft wurde, und jede Weiterleitung wird neu geprüft.

Feste oder vom Admin eingetragene Ziele (Graph, Hub, Key Vault, CA-Schnittstellen) gehören NICHT hierher.
"""
from __future__ import annotations

import ipaddress
import socket
import time

PORTS = {"http": 80, "https": 443}
WEITERLEITUNGEN = 5
ZERTIFIKAT_BYTES = 2 * 1024 * 1024          # Ausstellerzertifikat oder PKCS#7-Bündel
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
# Öffentlich nummeriert, aber nur aus dem eigenen Netz des Rechenzentrums erreichbar (Azure-Plattformdienste).
_PLATTFORM = {ipaddress.ip_address("168.63.129.16")}


class Gesperrt(ValueError):
    """Dieses Ziel ruft das Gateway nicht ab."""


class ZuGross(ValueError):
    """Antwort über der Größengrenze."""


class ZuLangsam(TimeoutError):
    """Gesamtdauer überschritten."""


def oeffentlich(ip: str) -> bool:
    """Ist die Adresse aus dem öffentlichen Internet? Eingebettete IPv4-Adressen zählen mit."""
    a = ipaddress.ip_address(ip.split("%", 1)[0])
    nat64 = a.version == 6 and a in _NAT64           # gilt als „reserviert“, zählt aber wie die IPv4 darin
    if a.version == 6:
        innen = [a.ipv4_mapped, a.sixtofour, *(a.teredo or ())]
        if nat64:
            innen.append(ipaddress.ip_address(int(a) & 0xFFFFFFFF))
        if any(i is not None and not oeffentlich(str(i)) for i in innen):
            return False
        if a.ipv4_mapped is not None or nat64:
            return True
    return a.is_global and not a.is_multicast and not a.is_reserved and a not in _PLATTFORM


def _aufloesen(host: str, port: int) -> list[str]:
    return list(dict.fromkeys(e[4][0] for e in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))


def _ziel(url):
    """(Host, geprüfte Adressen) — oder Gesperrt."""
    if url.scheme not in PORTS or not url.host:
        raise Gesperrt("nur http und https")
    if url.port not in (None, PORTS[url.scheme]):
        raise Gesperrt(f"Port {url.port}")
    if url.userinfo:
        raise Gesperrt("Anmeldedaten in der Adresse")
    host = url.raw_host.decode("ascii").strip("[]")
    adressen = _aufloesen(host, PORTS[url.scheme])
    # EINE interne Adresse genügt zur Ablehnung: Eine gemischte Antwort ist bei einem öffentlichen Dienst nicht vorgesehen.
    if not adressen or not all(oeffentlich(a) for a in adressen):
        raise Gesperrt(f"{host} liegt nicht im öffentlichen Internet")
    return host, adressen


def holen(url: str, *, hoechstens: int, zeitlimit: float = 5.0, gesamt: float = 15.0) -> bytes:
    """Inhalt von `url`. Wirft Gesperrt, ZuGross, ZuLangsam, OSError (Auflösung) oder httpx-Fehler."""
    import httpx
    ende = time.monotonic() + gesamt
    ziel = httpx.URL(url)
    # trust_env=False: Ein Proxy aus der Umgebung löste den Namen selbst auf und umginge die Prüfung.
    with httpx.Client(timeout=zeitlimit, follow_redirects=False, trust_env=False) as client:
        for _ in range(WEITERLEITUNGEN + 1):
            host, adressen = _ziel(ziel)
            for nr, ip in enumerate(adressen, 1):
                anfrage = client.build_request("GET", ziel.copy_with(host=ip), headers={"Host": ziel.netloc.decode("ascii")},
                                               extensions={"sni_hostname": host})
                try:
                    antwort = client.send(anfrage, stream=True)
                    break
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    if nr == len(adressen) or time.monotonic() > ende:
                        raise
            try:
                if antwort.is_redirect:
                    # Gegen die Adresse mit dem NAMEN auflösen, nicht gegen die mit der IP.
                    ziel = ziel.join(antwort.headers["location"])
                    continue
                antwort.raise_for_status()
                teile, menge = [], 0
                for stueck in antwort.iter_bytes():
                    menge += len(stueck)
                    if menge > hoechstens:
                        raise ZuGross(f"über {hoechstens} Bytes")
                    if time.monotonic() > ende:
                        raise ZuLangsam(f"länger als {gesamt:.0f} s ({menge / 1048576:.1f} MB bis dahin)")
                    teile.append(stueck)
                return b"".join(teile)
            finally:
                antwort.close()
    raise Gesperrt(f"mehr als {WEITERLEITUNGEN} Weiterleitungen")
