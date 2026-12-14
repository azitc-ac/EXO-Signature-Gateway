"""Weboberfläche: HTTPS und HTTP am SELBEN Port — HTTP bekommt eine Weiterleitung.

Mit `ssl_certfile` verhandelt asyncio TLS, bevor die Anwendung ein Byte sieht.
Ein Aufruf per http:// an diesem Port (etwa ein Lesezeichen aus der Zeit vor dem
Zertifikat) endete dann in einer leeren Antwort (ERR_EMPTY_RESPONSE, curl
exit 52) und sähe aus wie ein ausgefallener Dienst.

Deshalb nimmt `_Weiche` die Verbindung an, sieht sich das erste Byte an, ohne es
zu verbrauchen (MSG_PEEK), und entscheidet:

* 0x16 (TLS-Handshake) → `loop.start_tls` auf derselben Verbindung, danach die
  echte uvicorn-Protokollinstanz. uvicorn erkennt https an der `sslcontext`-
  Angabe des Transports (`uvicorn.protocols.utils.is_ssl`), Absender-IP und
  alles Weitere bleiben wie bisher.
* alles andere → eine HTTP-Anfrage: 301 auf https:// mit demselben Host:Port
  und Pfad, dann schließen.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import socket
import ssl

log = logging.getLogger(__name__)

_TLS_HANDSHAKE = 0x16
_WARTEN_S = 30                 # Verbindung ohne ein einziges Byte: schließen
_KOPF_MAX = 16384
_HOST_MUSTER = re.compile(r"^[A-Za-z0-9.\-]+(:\d{1,5})?$|^\[[0-9A-Fa-f:.]+\](:\d{1,5})?$")


def weiterleitung(anfrage: bytes, ersatz_host: str) -> bytes:
    """301-Antwort für eine Klartext-Anfrage: https://<Host><Pfad>.

    Host aus dem Host-Kopf (er trägt den Port, unter dem der Browser das
    Gateway erreicht — hinter einer Portumleitung nicht der Containerport),
    sonst `ersatz_host`. Ein Host, der nicht wie ein Hostname aussieht, wird
    nicht in die Location übernommen.
    """
    zeilen = anfrage.split(b"\r\n")
    teile = zeilen[0].split(b" ") if zeilen else []
    pfad = teile[1].decode("latin-1") if len(teile) >= 2 else "/"
    if not pfad.startswith("/") or pfad.startswith("//"):
        pfad = "/"
    host = ""
    for z in zeilen[1:]:
        if z.lower().startswith(b"host:"):
            host = z[5:].strip().decode("latin-1")
            break
    if not _HOST_MUSTER.match(host):
        host = ersatz_host
    ziel = f"https://{host}{pfad}"
    text = f"Diese Seite ist nur per HTTPS erreichbar: {ziel}\n"
    return (f"HTTP/1.1 301 Moved Permanently\r\nLocation: {ziel}\r\n"
            f"Content-Type: text/plain; charset=utf-8\r\n"
            f"Content-Length: {len(text.encode())}\r\nConnection: close\r\n\r\n{text}").encode()


class _Weiche(asyncio.Protocol):
    """Steht als `http`-Protokollklasse in der uvicorn-Konfiguration."""

    tls_kontext: ssl.SSLContext | None = None     # je Server gesetzt (Unterklasse)
    echte_klasse: type | None = None

    def __init__(self, config, server_state, app_state, _loop=None):
        self._args = dict(config=config, server_state=server_state,
                          app_state=app_state, _loop=_loop)
        self._loop = _loop or asyncio.get_event_loop()
        self._transport = None
        self._spaeher = None
        self._puffer = b""
        self._klartext = False
        self._frist = None
        self._proxy_erwartet = False      # Verbindung von einem vertrauten Proxy: PROXY-Vorspann möglich
        self._adresse = None              # Ursprungsadresse aus dem Vorspann

    # ── Annahme: erstes Byte ansehen, ohne es zu lesen ───────────────────────
    def connection_made(self, transport):
        self._transport = transport
        transport.pause_reading()
        sock = transport.get_extra_info("socket")
        if sock is None:
            transport.close()
            return
        # Eigene Kennung (dup) für den Lese-Wächter: auf der Kennung des
        # Transports verweigert asyncio einen zweiten Wächter.
        self._spaeher = socket.socket(fileno=os.dup(sock.fileno()))
        try:
            import web_proxys
            peer = transport.get_extra_info("peername")
            self._proxy_erwartet = bool(peer) and web_proxys.ist_proxy(peer[0])
        except Exception:                                   # noqa: BLE001
            self._proxy_erwartet = False
        self._spaeher.setblocking(False)
        self._loop.add_reader(self._spaeher.fileno(), self._lesbar)
        self._frist = self._loop.call_later(_WARTEN_S, self._aufgeben)

    def _aufgeben(self):
        self._spaeher_weg()
        if self._transport is not None and not self._transport.is_closing():
            self._transport.close()

    def _spaeher_weg(self):
        if self._spaeher is not None:
            self._loop.remove_reader(self._spaeher.fileno())
            self._spaeher.close()
            self._spaeher = None
        if self._frist is not None:
            self._frist.cancel()
            self._frist = None

    def _lesbar(self):
        if self._spaeher is None:
            return
        try:
            erstes = self._spaeher.recv(1, socket.MSG_PEEK)
        except (BlockingIOError, InterruptedError):
            return                                       # Wächter bleibt
        except OSError:
            erstes = b""
        if erstes and self._proxy_erwartet and not self._proxy_vorspann():
            return
        self._spaeher_weg()
        if not erstes:                                   # Gegenseite hat geschlossen
            self._transport.close()
            return
        if erstes[0] == _TLS_HANDSHAKE and self.tls_kontext is not None:
            self._loop.create_task(self._tls())
        else:
            self._klartext = True
            self._transport.resume_reading()

    def _proxy_vorspann(self) -> bool:
        """Vertrauter Proxy: einen PROXY-Vorspann (v1/v2) vor dem ersten Byte der Sitzung lesen und verbrauchen.
        True = weiter wie gewohnt (kein Vorspann oder verbraucht), False = noch nicht vollständig, oder die Verbindung
        wurde geschlossen. Die Zeitgrenze `_WARTEN_S` gilt weiter: ein halber Vorspann hält die Verbindung nicht ewig."""
        import web_proxys
        try:
            daten = self._spaeher.recv(4200, socket.MSG_PEEK)
            zustand, laenge, adresse = web_proxys.proxy_kopf(daten)
        except (BlockingIOError, InterruptedError):
            return False
        except (OSError, ValueError) as exc:
            log.warning("Web-UI: ungültiger PROXY-Vorspann von %s (%s) — Verbindung geschlossen",
                        (self._transport.get_extra_info("peername") or ("?",))[0], exc)
            self._spaeher_weg()
            self._transport.close()
            return False
        if zustand == "kein":
            return True
        if zustand == "mehr":
            # Daten liegen schon im Puffer: der Lese-Wächter würde sofort wieder auslösen — kurz aussetzen.
            self._loop.remove_reader(self._spaeher.fileno())
            self._loop.call_later(0.05, self._wieder_lauschen)
            return False
        self._spaeher.recv(laenge)                           # Vorspann verbrauchen, die Sitzung beginnt dahinter
        self._adresse = adresse
        self._proxy_erwartet = False
        log.debug("Web-UI: PROXY-Vorspann von %s: Ursprung %s", self._transport.get_extra_info("peername"), adresse)
        return False                                         # nächstes Lesesignal prüft das erste echte Byte

    def _wieder_lauschen(self):
        if self._spaeher is not None:
            self._loop.add_reader(self._spaeher.fileno(), self._lesbar)

    # ── TLS: Verbindung aufwerten, dann uvicorn übergeben ────────────────────
    async def _tls(self):
        # Zwischen Handshake und Rückkehr von start_tls können schon Daten
        # ankommen (TLS 1.3: die Anfrage folgt direkt dem Finished). Gingen sie
        # an die echte Instanz, bevor deren connection_made lief, fehlten ihr
        # Transport und Absender (gemessen: scope["client"] None, Abbruch).
        # Deshalb erst ein Puffer, nach der Übergabe nachreichen.
        puffer = _Puffer()
        try:
            neu = await self._loop.start_tls(self._transport, puffer, self.tls_kontext,
                                             server_side=True)
        except (ssl.SSLError, ConnectionError, OSError) as exc:
            log.debug("Web-UI: TLS-Aufbau abgebrochen (%s)", type(exc).__name__)
            if not self._transport.is_closing():
                self._transport.close()
            return
        if neu is None:
            return
        echt = self.echte_klasse(**self._args)
        neu.set_protocol(echt)
        echt.connection_made(_MitAdresse(neu, self._adresse) if self._adresse else neu)
        puffer.uebergeben(echt)

    # ── Klartext: Anfragekopf sammeln, umleiten ──────────────────────────────
    def data_received(self, data):
        if not self._klartext:
            return
        self._puffer += data
        if b"\r\n\r\n" in self._puffer or len(self._puffer) > _KOPF_MAX:
            ort = self._transport.get_extra_info("sockname") or ("localhost", 0)
            self._transport.write(weiterleitung(self._puffer, f"{ort[0]}:{ort[1]}"))
            self._transport.close()

    def connection_lost(self, exc):
        self._spaeher_weg()


class _MitAdresse:
    """Reicht alles an den echten Transport durch, nennt aber die Ursprungsadresse aus dem PROXY-Vorspann als Gegenstelle
    (uvicorn liest sie für `scope["client"]` über Socket bzw. `peername`)."""

    def __init__(self, transport, adresse: tuple[str, int]):
        self._t = transport
        self._adresse = adresse

    def get_extra_info(self, name, default=None):
        if name == "socket":
            return None                      # sonst läse uvicorn die Adresse des Proxys vom Socket
        if name == "peername":
            return self._adresse
        return self._t.get_extra_info(name, default)

    def __getattr__(self, name):
        return getattr(self._t, name)


class _Puffer(asyncio.Protocol):
    """Hält Daten und Ende fest, bis die echte Protokollinstanz übernimmt."""

    def __init__(self):
        self._daten: list[bytes] = []
        self._ende = False
        self._verloren: tuple | None = None
        self._ziel = None

    def data_received(self, data):
        if self._ziel is not None:
            self._ziel.data_received(data)
        else:
            self._daten.append(data)

    def eof_received(self):
        if self._ziel is not None:
            return self._ziel.eof_received()
        self._ende = True
        return None

    def connection_lost(self, exc):
        if self._ziel is not None:
            self._ziel.connection_lost(exc)
        else:
            self._verloren = (exc,)

    def uebergeben(self, ziel):
        self._ziel = ziel
        for d in self._daten:
            ziel.data_received(d)
        self._daten.clear()
        if self._ende:
            ziel.eof_received()
        if self._verloren is not None:
            ziel.connection_lost(self._verloren[0])


def weiche_fuer(tls_kontext: ssl.SSLContext, echte_klasse: type) -> type:
    """Protokollklasse für `uvicorn.Config(http=…)` mit festem TLS-Kontext."""
    return type("Weiche", (_Weiche,), {"tls_kontext": tls_kontext,
                                       "echte_klasse": echte_klasse})


def konfiguration(app, host: str, port: int, certfile: str, keyfile: str, **kw):
    """uvicorn-Konfiguration: TLS über die Weiche statt über `ssl_certfile`."""
    import uvicorn
    from uvicorn.config import HTTP_PROTOCOLS
    from uvicorn.importer import import_from_string
    # Wie uvicorns create_ssl_context mit dessen Vorgaben: Server-Kontext,
    # kein Client-Zertifikat verlangt (Vorgabe von PROTOCOL_TLS_SERVER).
    kontext = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    kontext.load_cert_chain(certfile, keyfile)
    echte = import_from_string(HTTP_PROTOCOLS["auto"])
    return uvicorn.Config(app, host=host, port=port,
                          http=weiche_fuer(kontext, echte), **kw)
