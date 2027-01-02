import asyncio
import logging
import os
import signal
import socket
import ssl
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import uvicorn
from aiosmtpd.controller import Controller
from aiosmtpd.smtp import SMTP as _BaseSMTP, syntax, MISSING

import fristen
import config


def datenordner_pruefen(ordner: str = config.DATA_DIR) -> str:
    """Satz für das Containerprotokoll, wenn der Datenordner nicht beschreibbar ist; leer, wenn er es ist.

    Fehlt auf dem Host der Verweis data im Programmordner (Daten getrennt vom Programm), legt Docker beim Start einen
    leeren Ordner an, der root gehört. Das Gateway (appuser) brach dann mit einem PermissionError tief im Start ab. So
    steht im Protokoll, wo zu suchen ist, und es beginnt nicht mit leeren Daten von vorn."""
    if os.access(ordner, os.W_OK | os.X_OK):
        return ""
    try:
        st = os.stat(ordner)
        wem = f" (gehört UID {st.st_uid}, das Gateway läuft als UID {os.getuid()})"
    except OSError:
        wem = " (fehlt)"
    return (f"Datenordner {ordner} nicht beschreibbar{wem}. Fehlt auf dem Host im Programmordner der Verweis data auf den "
            "Datenordner daneben (<Programmordner>-daten/data)? Dann legt Docker einen leeren Ordner an. Das Gateway startet "
            "nicht, damit es nicht mit leeren Daten von vorn beginnt.")


if __name__ == "__main__" and (_satz := datenordner_pruefen()):
    print(_satz, flush=True)
    raise SystemExit(1)

import settings_store  # noqa: E402
import stats  # noqa: E402

# Must run before webui import: webui adds a MemoryLogHandler to the root logger,
# and logging.basicConfig() is a no-op once any handler exists on root.
logging.basicConfig(
    level=getattr(logging, config._ENV_SEEDS.get("LOG_LEVEL", "INFO"), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

import log_manager
log_manager.abstuerze_festhalten()      # vor den übrigen Importen: Auch ein Abbruch beim Start steht dann im Protokoll
import scheduler  # noqa: E402
import smtp_rauschen
from smtp_grenzen import SmtpGrenzen  # noqa: E402
from handler import SignatureHandler
from webui.app import app as fastapi_app
log = logging.getLogger(__name__)


_ASCII_ERSATZ = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue",
                               "ß": "ss", "—": "-", "–": "-", "„": '"', "“": '"', "”": '"', "…": "..."})


def smtp_ascii(text: str) -> str:
    """SMTP-Antworttext als ASCII: Umlaute umschreiben, Rest durch „?“."""
    return text.translate(_ASCII_ERSATZ).encode("ascii", "replace").decode("ascii")


def smtp_servername() -> str | None:
    """Name in Begrüßung und EHLO-Antwort der Listener 25/587: der öffentliche
    Hostname, sonst die Zertifikatsdomain. None → aiosmtpd-Vorgabe."""
    import aussenadresse
    name = aussenadresse.ehlo_hostname()
    if name:
        return name
    roh = (settings_store.get("LE_DOMAIN") or "").strip()
    return roh.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0].strip() or None


class _LenientSMTP(SmtpGrenzen, _BaseSMTP):
    """Like aiosmtpd.SMTP but silently discards unrecognized MAIL FROM
    parameters instead of returning 555.  EXO may send AUTH=, REQUIRETLS
    etc. when forwarding messages; we don't need them but must not reject."""

    def __init__(self, handler, *args, **kwargs):
        # Begrüßung „220 <Name> ESMTP“: aiosmtpd nennt sonst Software und
        # Version („Python SMTP 1.4.6“) und als Namen socket.getfqdn() — im
        # Container dessen ID. Der Name wird je Verbindung ermittelt (die
        # Fabrik baut für jede Verbindung eine Instanz), eine Änderung des
        # öffentlichen Namens wirkt also ohne Neustart.
        kwargs.setdefault("ident", "ESMTP")
        # Der Name geht in den Konstruktor: Ohne `hostname` fragt aiosmtpd
        # socket.getfqdn() — eine Namensauflösung je Verbindung, auf Hosts mit
        # langsamem DNS Sekunden bis Dutzende Sekunden vor der Begrüßung. Fehlt
        # jeder konfigurierte Name, gilt der Rechnername ohne Auflösung.
        if not kwargs.get("hostname"):
            kwargs["hostname"] = smtp_servername() or socket.gethostname()
        super().__init__(handler, *args, **kwargs)

    def grenze_erreicht(self, art):
        if art == "verbindung":
            stats.increment("smtp_grenze_verbindung")
        else:
            stats.increment("smtp_grenze_empfaenger")

    async def push(self, status):
        """Antwortzeilen nur in ASCII (RFC 5321 §4.2) — Texte im Code dürfen
        Umlaute tragen. aiosmtpd schickt sonst UTF-8 (oder wirft bei
        abgeschaltetem SMTPUTF8), und Outlook zeigt verstümmelte Umlaute
        („Kein Senderecht fÃ¼r …“)."""
        if isinstance(status, str):
            status = smtp_ascii(status)
            if status.startswith("530 ") and "STARTTLS" in status:
                self._geraet_ohne_tls_merken()
        await super().push(status)

    def _geraet_ohne_tls_merken(self) -> None:
        """Ein nicht eingetragenes Gerät ohne STARTTLS scheitert schon vor DATA und fehlte sonst unter „Abgewiesen“ —
        ausgerechnet ältere Drucker und Scanner. Einmal je Verbindung, nur Adressen aus privaten Netzen: Port 25 kann
        aus dem Internet erreichbar sein, und Scanner sollen die Liste nicht füllen. Abgewiesen wird wie bisher."""
        try:
            import ipaddress
            ip = (self.session.peer or ("",))[0]
            adresse = ipaddress.ip_address(ip)
            if (getattr(self, "_ohne_tls_gemerkt", False) or not adresse.is_private or adresse.is_loopback
                    or not settings_store.get("SMTP_RELAY_ENABLED")):
                return
            self._ohne_tls_gemerkt = True
            import relay_hosts
            relay_hosts.merke_abweisung(ip, "", [], "nicht in der Geräteliste (Einlieferung ohne TLS)")
        except Exception as exc:         # noqa: BLE001
            log.warning("SMTP: Abweisung ohne TLS nicht vermerkt: %s", exc)

    # AUTH LOGIN: die üblichen Rückfragen (base64 „Username:“/„Password:“).
    # aiosmtpd fragt sonst „User Name\0“/„Password\0“ — Outlook Classic
    # antwortet darauf nicht und läuft nach 60 s in eine Zeitüberschreitung
    # (Mitschnitt: letzte Serverantwort genau 22 Byte = 334 VXNlciBOYW1lAA==).
    AuthLoginUsernameChallenge = "Username:"
    AuthLoginPasswordChallenge = "Password:"

    def connection_made(self, transport) -> None:
        """STARTTLS bleibt Pflicht — ausser fuer ein freigegebenes Relay-Geraet.

        Ein aelterer Etikettendrucker kann oft kein STARTTLS, ein Scanner nur
        TLS 1.0. Genau diese Geraete sind der Grund fuer das
        Relay — bestuende die Pflicht, liefe das Feature fuer seinen
        Hauptanwendungsfall nicht.

        ⚠️ Die Lockerung gilt NUR fuer Adressen, die `ist_relay_quelle()`
        bejaht: eingetragene Geraete und, waehrend eines Lernlaufs, Adressen im
        Lernbereich. Fuer Exchange bleibt STARTTLS Pflicht, und das ist keine
        Formsache — ueber diesen Weg laeuft die gesamte Unternehmenspost.

        ⚠️ STARTTLS wird weiterhin ANGEBOTEN. Wegfallen soll die Pflicht, nicht
        die Moeglichkeit: Ein Geraet, das es kann, soll es auch nutzen. Ob es
        das tut, wird je Geraet festgehalten und in der Uebersicht angezeigt —
        sonst waere nach der Lockerung nicht mehr erkennbar, wer im Klartext
        liefert.

        Die Entscheidung faellt bei JEDER Verbindung neu. Wird ein Geraet
        gesperrt oder aus der Liste genommen, gilt fuer die naechste Verbindung
        wieder die Pflicht — ohne Neustart.

        PROXY-Protokoll (smtp_proxy.py): Kommt die Verbindung von einer
        eingetragenen Firewall/einem Proxy, verlangt aiosmtpd vor dem Gruss den
        Vorspann mit der Ursprungsadresse (`_proxy_timeout` wird je Verbindung
        gesetzt, nicht fuer den ganzen Listener — sonst scheiterte jedes Geraet,
        das direkt einliefert). `handle_PROXY` im Handler setzt `session.peer`
        auf die Ursprungsadresse.

        ⚠️ Nach STARTTLS ruft aiosmtpd diese Methode ERNEUT auf und legt eine
        NEUE Sitzung an — mit der Adresse des Proxys. Exchange liefert immer
        mit STARTTLS; ohne das Zurücksetzen unten sähe der Handler wieder nur
        die Firewall. Die Ursprungsadresse haengt deshalb an der Verbindung
        (`_echte_quelle`), nicht an der Sitzung.

        Die STARTTLS-Lockerung fuer Relay-Geraete (unten) entscheidet vor dem
        Vorspann, also nach der Adresse des Proxys: Ein Geraet HINTER dem Proxy
        muss STARTTLS koennen. Der Regelfall dahinter ist Exchange Online.
        """
        starttls_wechsel = getattr(self, "_original_transport", None) is not None
        if not starttls_wechsel and self.verbindung_abgelehnt(transport):
            return
        if not starttls_wechsel:
            self._echte_quelle = None
            try:
                ip_roh = (transport.get_extra_info("peername") or ("",))[0]
                import smtp_proxy
                self._proxy_timeout = (smtp_proxy.WARTEZEIT_S
                                       if smtp_proxy.ist_proxy(ip_roh) else None)
            except Exception as exc:     # noqa: BLE001
                log.warning("SMTP: PROXY-Pruefung fehlgeschlagen: %s", exc)
                self._proxy_timeout = None
        super().connection_made(transport)
        if starttls_wechsel and getattr(self, "_echte_quelle", None):
            self.session.peer = self._echte_quelle
        if starttls_wechsel and getattr(self, "_zert_angefordert", False):
            self._clientzert_protokollieren()
        if not self.require_starttls:
            return                       # ohne Zertifikat gibt es keine Pflicht
        try:
            ip = (self.session.peer or ("",))[0]
        except Exception:                # noqa: BLE001
            return                       # im Zweifel bei der Pflicht bleiben
        try:
            import smtp_relay
            if smtp_relay.ist_relay_quelle(ip):
                self.require_starttls = False
                log.info("SMTP: %s ist ein freigegebenes Relay-Geraet — "
                         "STARTTLS wird angeboten, aber nicht verlangt", ip)
        except Exception as exc:         # noqa: BLE001
            log.warning("SMTP: Relay-Pruefung fuer %s fehlgeschlagen: %s", ip, exc)

    def connection_lost(self, error):
        """Endet eine Verbindung einer eingetragenen Firewall, ohne dass ein
        gültiger PROXY-Vorspann kam, steht das mit Abhilfe im Protokoll.

        Ist eine Firewall ohne PROXY-Protokoll eingetragen, wartet aiosmtpd auf
        den Vorspann, Exchange auf den Gruß; nach der Wartezeit schließt das
        Gateway. Exchange meldet nur „451 4.4.0 Socket error: Connection closed
        by remote host“, und ohne diese Zeile zeigte das Gateway-Protokoll nichts
        Verwertbares (mail.log läuft auf WARNING, die Zeitüberschreitung auf
        INFO). STARTTLS gibt es erst nach angenommenem Vorspann — vorher
        ist `_original_transport` leer."""
        if self.verbindung_beendet():
            return
        try:
            if (getattr(self, "_proxy_timeout", None) is not None
                    and getattr(self, "_original_transport", None) is None
                    and not getattr(self, "_echte_quelle", None)):
                import smtp_proxy
                ip = ((self.session.peer if self.session else None) or ("?",))[0]
                log.warning("SMTP: Verbindung von %s ohne gültigen PROXY-Vorspann beendet — die "
                            "Adresse ist als vorgeschaltete Firewall eingetragen (%s), sendet aber "
                            "kein PROXY-Protokoll. Exchange sieht „Connection closed by remote "
                            "host“ und stellt nicht zu. Abhilfe: Einstellungen → Mailfluss → Schutz am Eingang → "
                            "„Vorgeschaltete Firewall (PROXY-Protokoll)“ leeren oder PROXY an der Firewall "
                            "einschalten.", ip, smtp_proxy.SCHLUESSEL)
        except Exception as exc:         # noqa: BLE001
            log.warning("SMTP: PROXY-Auswertung beim Verbindungsende fehlgeschlagen: %s", exc)
        super().connection_lost(error)

    @syntax('STARTTLS', when='tls_context')
    async def smtp_STARTTLS(self, arg):
        """TLS-Kontext je Verbindung wählen: mit Anforderung eines
        Client-Zertifikats nur, wo exo_erkennung es braucht — die Anforderung
        bricht bei unprüfbaren Zertifikaten ab, sie darf keine Verbindung
        treffen, die ohne sie durchginge. Hier statt in connection_made, weil
        erst jetzt die endgültige Absenderadresse feststeht (PROXY-Vorspann)."""
        if not hasattr(self, "_tls_kontext_normal"):
            self._tls_kontext_normal = self.tls_context
        self._zert_angefordert = False
        try:
            import exo_erkennung
            import runtime_state
            anfordern = getattr(runtime_state, "tls_kontext_anfordern", None)
            ip = (self.session.peer or ("",))[0]
            # Submission (587, Anmeldung Pflicht): dort spricht nie Exchange,
            # sondern ein Programm oder Gerät — keine Anforderung. Outlook
            # Classic hängt nach einer CertificateRequest still.
            if (anfordern is not None and not self._auth_required
                    and exo_erkennung.zertifikat_anfordern(ip)):
                self.tls_context = anfordern
                self._zert_angefordert = True
            else:
                self.tls_context = self._tls_kontext_normal
        except Exception as exc:         # noqa: BLE001
            log.warning("SMTP: Auswahl des TLS-Kontexts fehlgeschlagen: %s", exc)
            self.tls_context = self._tls_kontext_normal
        return await super().smtp_STARTTLS(arg)

    def _clientzert_protokollieren(self) -> None:
        """Nach STARTTLS mit angefordertem Client-Zertifikat festhalten, ob und
        welches vorlag (Seriennummer und SHA-1 für einen eindeutigen Vergleich)."""
        try:
            import smtp_cert
            extra = getattr(self.session, "ssl", None) or {}
            ip = (self.session.peer or ("?",))[0]
            sslobj = extra.get("ssl_object")
            der = sslobj.getpeercert(binary_form=True) if sslobj else None
            log.info("SMTP-TLS von %s: %s", ip,
                     smtp_cert.clientzert_beschreibung(extra.get("peercert"), der))
        except Exception as exc:         # noqa: BLE001
            log.warning("SMTP: Client-Zertifikat nicht lesbar: %s", exc)

    @syntax('MAIL FROM: <address>', extended=' [SP <mail-parameters>]')
    async def smtp_MAIL(self, arg):
        if await self.steuerzeichen_abgewiesen(arg):
            return
        if await self.check_helo_needed():
            return
        if await self.check_auth_needed("MAIL"):
            return
        syntaxerr = '501 Syntax: MAIL FROM: <address>'
        if self.session.extended_smtp:
            syntaxerr += ' [SP <mail-parameters>]'
        if arg is None:
            await self.push(syntaxerr)
            return
        arg = self._strip_command_keyword('FROM:', arg)
        if arg is None:
            await self.push(syntaxerr)
            return
        address, addrparams = self._getaddr(arg)
        if address is None:
            await self.push("553 5.1.3 Error: malformed address")
            return
        if not address:
            await self.push(syntaxerr)
            return
        if not self.session.extended_smtp and addrparams:
            await self.push(syntaxerr)
            return
        if self.envelope.mail_from:
            await self.push('503 Error: nested MAIL command')
            return
        mail_options = addrparams.upper().split()
        params = self._getparams(mail_options)
        if params is None:
            await self.push(syntaxerr)
            return
        if not self._decode_data:
            body = params.pop('BODY', '7BIT')
            if body not in ['7BIT', '8BITMIME']:
                await self.push('501 Error: BODY can only be one of 7BIT, 8BITMIME')
                return
        smtputf8 = params.pop('SMTPUTF8', False)
        if not isinstance(smtputf8, bool):
            await self.push('501 Error: SMTPUTF8 takes no arguments')
            return
        if smtputf8 and not self.enable_SMTPUTF8:
            await self.push('501 Error: SMTPUTF8 disabled')
            return
        self.envelope.smtp_utf8 = smtputf8
        size = params.pop('SIZE', None)
        if size:
            if isinstance(size, bool) or not size.isdigit():
                await self.push(syntaxerr)
                return
            elif self.data_size_limit and int(size) > self.data_size_limit:
                await self.push('552 Error: message size exceeds fixed maximum message size')
                return
        if params:
            log.debug("Ignoring unrecognized MAIL FROM params from %s: %s",
                      self.session.peer, list(params.keys()))
        status = await self._call_handler_hook('MAIL', address, mail_options)
        if status is MISSING:
            self.envelope.mail_from = address
            self.envelope.mail_options.extend(mail_options)
            status = '250 OK'
        log.info('%r sender: %s', self.session.peer, address)
        await self.push(status)


class _LenientController(Controller):
    def factory(self):
        return _LenientSMTP(self.handler, **self.SMTP_kwargs)


def _submission_authenticator(server, session, envelope, mechanism, auth_data):
    """Prüft die Anmeldung am Submission-Listener (587) gegen die
    Sende-Identitäten. Bei Erfolg wird die Identität als `auth_data` an die
    Sitzung gehängt — der Handler liest sie später aus `session.auth_data`.

    Solange `SUBMISSION_ENABLED` aus ist, wird jede Anmeldung abgewiesen; der
    Port ist dann zwar offen, nimmt aber niemanden an (live umschaltbar, ohne
    Neustart).
    """
    from aiosmtpd.smtp import AuthResult, LoginPassword
    if not settings_store.get("SUBMISSION_ENABLED"):
        return AuthResult(success=False, handled=False)
    if not isinstance(auth_data, LoginPassword):
        return AuthResult(success=False, handled=False)
    # Quell-IP der Anmeldung für die Anmelde-Bremse (Brute-Force-Schutz je IP).
    quelle = ""
    try:
        peer = getattr(session, "peer", None)
        if peer:
            quelle = peer[0]
    except Exception:                                         # noqa: BLE001
        pass
    try:
        import sende_identitaeten
        ident = sende_identitaeten.pruefe_login(
            auth_data.login, auth_data.password, quelle)
    except Exception as exc:                                  # noqa: BLE001
        log.warning("Submission-Auth: Prüfung fehlgeschlagen: %s", exc)
        return AuthResult(success=False, handled=False)
    if ident:
        # TLS-Pflicht je Identität (Bestand ohne Feld = erforderlich). Sie wird hier geprüft, nicht im
        # Listener: Der Listener lässt auch Verbindungen ohne TLS bis zur Anmeldung, damit eine
        # Identität mit abgewähltem Haken (Gerät ohne STARTTLS) sich anmelden kann. Das Kennwort liegt
        # dann schon im Klartext auf der Leitung, bevor abgewiesen wird.
        mit_tls = bool(getattr(session, "ssl", None))
        if not mit_tls and sende_identitaeten.tls_erforderlich(ident):
            log.warning("Submission-Auth: %s ohne TLS abgewiesen (Identität %s verlangt TLS)",
                        quelle, ident.get("login"))
            try:
                import anmelde_ereignisse
                anmelde_ereignisse.merke("587", quelle, "Anmeldung ohne TLS abgewiesen (TLS erforderlich)")
            except Exception:                                 # noqa: BLE001
                pass
            return AuthResult(success=False, handled=False)
        return AuthResult(success=True, auth_data={**ident, "tls": mit_tls})
    # Fehlgeschlagene Anmeldung sichtbar machen (Angriffs-Indikator).
    try:
        import anmelde_ereignisse
        anmelde_ereignisse.merke("587", quelle, "Login/Passwort abgewiesen")
    except Exception:                                         # noqa: BLE001
        pass
    return AuthResult(success=False, handled=False)


def _build_tls_context() -> ssl.SSLContext | None:
    # Der SMTP-Listener kann MEHRERE Namen bedienen und wählt per SNI das
    # passende Zert: z.B. gateway.example.com für den Signatur-Connector UND
    # mail.contoso.com (Wildcard) für den Hybrid-Koexistenz-Inbound. Beide
    # Connectoren validieren per DomainValidation ihren eigenen TlsDomain —
    # mit nur EINEM Zert scheitert zwangsläufig einer.
    #
    # Rein additiv: Das Default-Zert bleibt das bisherige (separates Listener-
    # Zert, falls hinterlegt, sonst das gemeinsame config.SMTP_TLS_CERT). Ohne
    # SNI oder ohne passenden Namen bleibt es beim Default. NEU ist nur: passt
    # der angefragte Name zu einem ANDEREN vorliegenden Zert, wird dieses
    # präsentiert. Reihenfolge = Vorrang des Default-Zerts.
    import smtp_cert
    kandidaten: list[tuple[str, str]] = [(c, k) for _rolle, c, k in smtp_cert.kandidaten()]
    # Zweite Fassung, die ein Client-Zertifikat anfordert (exo_erkennung):
    # gewählt je Verbindung in _LenientSMTP.smtp_STARTTLS.
    import runtime_state
    runtime_state.tls_kontext_anfordern = smtp_cert.baue_listener_kontext(
        kandidaten, client_zert=True)
    return smtp_cert.baue_listener_kontext(kandidaten)


_SETUP_PAGE_TEMPLATE = """\
<!DOCTYPE html>
<html lang="de">
<head><meta charset="utf-8"><title>EXO Gateway Setup</title>
<link rel="icon" href="{favicon}">
<style>
  body{{font-family:system-ui,sans-serif;max-width:520px;margin:60px auto;padding:0 20px;color:#1c1917}}
  h1{{font-size:22px;margin-bottom:4px}}
  .sub{{color:#78716c;margin-bottom:28px;font-size:14px}}
  label{{display:block;font-size:13px;font-weight:600;margin-bottom:4px;margin-top:14px}}
  input[type=text],input[type=email],input[type=password]{{width:100%;box-sizing:border-box;padding:8px 10px;border:1px solid #d4d0cc;border-radius:5px;font-size:14px}}
  input[type=file]{{margin-top:4px;font-size:13px}}
  button{{margin-top:18px;width:100%;padding:10px;background:#0f172a;color:#fff;border:none;border-radius:5px;font-size:15px;cursor:pointer}}
  .note{{margin-top:16px;font-size:12px;color:#78716c;line-height:1.5}}
  .ok{{background:#f0fdf4;border:1px solid #86efac;border-radius:6px;padding:16px;margin-top:20px}}
  .err{{background:#fef2f2;border:1px solid #fca5a5;border-radius:6px;padding:16px;margin-top:20px}}
  .warn{{background:#fffbeb;border:1px solid #fde68a;border-radius:6px;padding:10px 12px;margin-top:12px;font-size:12px;color:#92400e;line-height:1.5}}
  pre{{font-size:11px;white-space:pre-wrap;word-break:break-all;margin:6px 0 0;background:#f5f5f4;border:1px solid #e7e5e4;border-radius:5px;padding:8px}}
  details{{margin-top:14px;border:1px solid #e7e5e4;border-radius:6px;padding:0 14px 4px}}
  summary{{cursor:pointer;font-weight:600;font-size:13px;padding:12px 0}}
  .cb{{display:flex;align-items:center;gap:8px;font-weight:400;margin-top:14px}}
  .cb input{{width:auto}}
  .ask{{font-weight:600;font-size:15px;margin:20px 0 8px}}
</style></head>
<body>
<h1>EXO Signature Gateway</h1>
<p class="sub">Erstkonfiguration — TLS-Zertifikat · Version {version}</p>
<p class="note">Jeder Schritt verlangt das Kennwort der Weboberfläche: <code>admin</code>,
auf einer VM aus der Azure-Vorlage das Anfangskennwort aus dem Portal. Die Seite läuft noch ohne TLS; das Kennwort geht hier unverschlüsselt über
das Netz. Ändere es im ersten Schritt des Einrichtungsassistenten.</p>
{message}
<p class="ask">Wo soll das TLS-Zertifikat herkommen?</p>

<details{le_open}>
  <summary>1 · Let's Encrypt über HTTP</summary>
  <p class="note">Braucht Port 80 <strong>öffentlich erreichbar</strong>; DNS muss vorher
  auf diese IP zeigen. Nach Erfolg startet der Dienst automatisch neu und leitet auf
  <strong>https://{hostname_hint}</strong> weiter.</p>
  <form method="POST" action="/">
    <input type="hidden" name="action" value="letsencrypt">
{anmeldung_le}    <label for="le-hostname">Hostname (öffentlich erreichbar)</label>
    <input id="le-hostname" name="hostname" type="text" placeholder="sig.example.com" value="{hostname}" required>
    <label for="le-email">E-Mail für Let's Encrypt</label>
    <input id="le-email" name="email" type="email" placeholder="admin@example.com" value="{email}">
    <button type="submit">Zertifikat beantragen</button>
  </form>
</details>

<details{pfx_open}>
  <summary>2 · Vorhandenes Zertifikat importieren (PFX/PKCS#12)</summary>
  <p class="note">Für Betreiber ohne offenen Port 80, die bereits ein Zertifikat haben
  (auch Wildcard oder interne CA). Es sollte zum Hostnamen passen.</p>
  <form method="POST" action="/" enctype="multipart/form-data">
    <input type="hidden" name="action" value="pfx">
{anmeldung_pfx}    <label for="pfx-hostname">Hostname (muss zum Zertifikat passen)</label>
    <input id="pfx-hostname" name="hostname" type="text" placeholder="sig.example.com" value="{hostname}" required>
    <label for="pfx-datei">PFX-Datei</label>
    <input id="pfx-datei" name="pfx_file" type="file" accept=".pfx,.p12" required>
    <label for="pfx-pass">Passwort (falls gesetzt)</label>
    <input id="pfx-pass" name="pfx_pass" type="password" autocomplete="new-password">
    <label class="cb"><input type="checkbox" name="pfx_force" value="1"> Prüfung übergehen (Zertifikat trotzdem verwenden)</label>
    <button type="submit">Zertifikat importieren</button>
  </form>
</details>

<details{dns01_open}>
  <summary>3 · Let's Encrypt über DNS-01 (ohne Port 80)</summary>
  <p class="note">Ohne offenen Port 80 und ohne vorhandenes Zertifikat: Du setzt einen
  TXT-Record im DNS, danach stellt Let's Encrypt aus.</p>
  <div class="warn">⚠️ <strong>Erst von Hand:</strong> Den ersten TXT-Record setzt du selbst.
  Liegt deine Domain bei einem unterstützten DNS-Provider ({provider_namen}), stellst du
  nach dem Start unter <em>Einrichtung → TLS-Zertifikat → Let's Encrypt über DNS-01</em> auf den Provider um;
  dann erneuert das Gateway selbst. Sonst musst du die Erneuerung (~alle 90 Tage) jedes Mal
  von Hand wiederholen.</div>
  {dns01_block}
  <form method="POST" action="/">
    <input type="hidden" name="action" value="dns01-start">
{anmeldung_dns}    <label for="dns-hostname">Hostname</label>
    <input id="dns-hostname" name="hostname" type="text" placeholder="sig.example.com" value="{hostname}" required>
    <label for="dns-email">E-Mail für Let's Encrypt</label>
    <input id="dns-email" name="email" type="email" placeholder="admin@example.com" value="{email}">
    <label class="cb"><input type="checkbox" name="staging" value="1"> Nur testen (Let's-Encrypt-Staging, kein gültiges Zertifikat)</label>
    <button type="submit">TXT-Record anfordern</button>
  </form>
</details>
</body></html>
"""

_RESTART_DELAY = 2.0      # Sekunden bis Self-Exit (Response zuerst ausliefern)
_REDIRECT_COUNTDOWN = 12  # Sekunden bis Browser-Redirect auf HTTPS


def _setup_ok_message(hostname: str, wort: str = "Zertifikat ausgestellt",
                      ca_hinweis: str = "") -> str:
    """Erfolgsseite: Dienst startet automatisch neu, Browser leitet auf HTTPS um.

    Mit `ca_hinweis` (interne CA) keine automatische Weiterleitung: Der Browser
    zeigte sonst ohne Vorwarnung eine Zertifikatswarnung — der Hinweis bleibt
    stehen, der Wechsel geht über den Link."""
    target = f"https://{hostname}/" if hostname else "/"
    if ca_hinweis:
        return f"""\
<div class="ok"><strong>{_html_escape(wort)}.</strong><br>
Der Dienst startet automatisch neu — danach läuft die Web-UI über HTTPS.</div>
<div class="warn">⚠️ {_html_escape(ca_hinweis)}<br>
<a href="{_html_escape(target)}">Weiter zu {_html_escape(target)}</a></div>
"""
    return f"""\
<div class="ok"><strong>{_html_escape(wort)}.</strong><br>
Der Dienst startet automatisch neu — danach läuft die Web-UI über HTTPS.<br>
<span id="cd">Weiterleitung in {_REDIRECT_COUNTDOWN} Sekunden…</span></div>
<script>
(function(){{
  var n={_REDIRECT_COUNTDOWN}, el=document.getElementById('cd');
  var t=setInterval(function(){{
    n--;
    if(el){{el.textContent='Weiterleitung in '+n+' Sekunde'+(n===1?'':'n')+'…';}}
    if(n<=0){{clearInterval(t); location.href={target!r};}}
  }},1000);
}})();
</script>
"""


def _schedule_self_restart() -> None:
    """Prozess nach kurzer Verzögerung beenden, damit Dockers restart-Policy
    (restart: unless-stopped) den Container neu startet. Beim Neustart existiert
    das Zertifikat → tls_active=True → Web-UI lauscht auf HTTPS. Die kurze
    Verzögerung stellt sicher, dass die HTTP-Antwort vorher beim Browser ankommt."""
    def _exit() -> None:
        time.sleep(_RESTART_DELAY)
        log.info("Neustart nach Zertifikatsausstellung (Self-Exit → Docker restart policy)")
        os._exit(0)
    threading.Thread(target=_exit, daemon=True).start()


def _favicon_data_uri() -> str:
    """Das Favicon als data:-URI — der Einrichtungsserver liefert kein /static aus."""
    import base64
    svg = (Path(__file__).parent / "webui" / "static" / "favicon.svg").read_bytes()
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode()


# Anmeldefelder für JEDES Formular der Einrichtungsseite. Ohne sie könnte
# jeder, der die IP einer frischen Installation findet, Hostnamen und
# TLS-Zertifikat setzen (Let's Encrypt, PFX, DNS-01) — vor dem Betreiber.
# Geprüft wird über webui.deps.admin_anmeldung, dieselbe Stelle wie die
# Anmeldung der Oberfläche (Drossel, Protokoll).
def _anmelde_felder(weg: str) -> str:
    """Je Formular eigene id: Die Seite trägt mehrere Formulare mit demselben
    Feld, und eine Beschriftung ohne Verknüpfung ist nicht ansprechbar."""
    return (f'    <label for="admin-pass-{weg}">Kennwort der Weboberfläche</label>\n'
            f'    <input id="admin-pass-{weg}" name="admin_pass" type="password" '
            f'autocomplete="current-password" required>\n')


def _setup_page(hostname: str = "", email: str = "", message: str = "",
                dns01_block: str = "", dns01_open: bool = False,
                pfx_open: bool = False) -> bytes:
    # Genau ein Weg ist aufgeklappt: der zuletzt benutzte, sonst Weg 1.
    dns01_aktiv = bool(dns01_open or dns01_block)
    le_open = not (pfx_open or dns01_aktiv)
    return _SETUP_PAGE_TEMPLATE.format(
        favicon=_favicon_data_uri(),
        hostname=_html_escape(hostname),
        email=_html_escape(email),
        message=message,
        hostname_hint=_html_escape(hostname or "sig.example.com"),
        dns01_block=dns01_block,
        le_open=" open" if le_open else "",
        dns01_open=" open" if dns01_aktiv else "",
        pfx_open=" open" if pfx_open else "",
        anmeldung_le=_anmelde_felder("le"),
        anmeldung_pfx=_anmelde_felder("pfx"),
        anmeldung_dns=_anmelde_felder("dns"),
        version=_html_escape(config.VERSION),
        provider_namen=_html_escape(_dns_provider_namen()),
    ).encode("utf-8")


def _dns_provider_namen() -> str:
    """„IONOS, Azure DNS“ — aus dem Provider-Verzeichnis, nicht abgeschrieben.
    Die Provider-Daten selbst werden NICHT auf dieser Seite abgefragt: Sie läuft
    über unverschlüsseltes HTTP, und ein DNS-API-Schlüssel darf die Zone ändern."""
    try:
        import dns_provider
        return ", ".join(sorted(c.TITEL for c in dns_provider.PROVIDER.values()))
    except Exception:                                         # noqa: BLE001
        return "z. B. IONOS"


def _html_escape(s: str) -> str:
    import html
    return html.escape(str(s), quote=True)


def _bootstrap_post(ctype: str, raw: bytes, ip: str, webroot) -> bytes:
    """POST der Einrichtungsseite (Port 80, vor TLS) → Antwortseite.

    Zuerst die Anmeldung (webui.deps.admin_anmeldung); ohne sie ändert
    nichts eine Einstellung und nichts stößt eine Bestellung an.
    """
    if ctype.startswith("multipart/form-data"):
        felder, dateien = _parse_multipart(ctype, raw)
    else:
        felder = {k: (v[0] if v else "") for k, v in
                  urllib.parse.parse_qs(raw.decode("utf-8", errors="replace")).items()}
        dateien = {}
    pfx_weg = ctype.startswith("multipart/form-data")
    hostname = felder.get("hostname", "").strip()
    email = felder.get("email", "").strip()

    from webui.deps import admin_anmeldung
    ok, warte = admin_anmeldung(felder.get("admin_pass", ""), ip, "Einrichtungsseite")
    if not ok:
        text = (f"Zu viele Fehlversuche — bitte {int(warte) + 1} Sekunden warten."
                if warte > 0 else "Kennwort der Weboberfläche falsch. Nichts geändert.")
        return _setup_page(hostname=hostname, email=email, pfx_open=pfx_weg,
                           message=f'<div class="err">{_html_escape(text)}</div>')

    # Port 80 läuft außerhalb der Weboberfläche: Vorgang und Zeile entstehen hier statt in der Middleware.
    import aenderungsprotokoll
    from webui.deps import LOKALER_ADMIN
    aenderungsprotokoll.vorgang(LOKALER_ADMIN, "admin", ip)
    aenderungsprotokoll.merke("Betrieb", "Einrichtungsseite (Port 80) abgeschickt", hostname)
    message = ""
    dns01_block = ""
    if hostname:
        import aussenadresse
        try:
            hostname = aussenadresse.hostname_lesen(hostname)
        except ValueError as exc:
            return _setup_page(hostname=hostname, email=email, pfx_open=pfx_weg,
                               message=f'<div class="err">{_html_escape(str(exc))}</div>')
    if pfx_weg:
        # Weg 2: PFX-Upload
        if hostname:
            settings_store.update({"PUBLIC_HOSTNAME": hostname})
        allow = felder.get("pfx_force", "") in ("1", "on", "true")
        message = _bootstrap_import_pfx(
            hostname, dateien.get("pfx_file", b""), felder.get("pfx_pass", ""), allow)
    else:
        action = felder.get("action", "").strip() or "letsencrypt"
        if hostname:
            settings_store.update({"PUBLIC_HOSTNAME": hostname})
        if email:
            settings_store.update({"LE_EMAIL": email})
        if action == "dns01-start":
            staging = felder.get("staging", "") in ("1", "on", "true")
            message, dns01_block = _bootstrap_dns01_start(hostname, email, staging)
        elif action == "dns01-finish":
            message = _bootstrap_dns01_finish()
        else:  # letsencrypt (Weg 1)
            message = _bootstrap_letsencrypt(webroot, hostname, email)
    return _setup_page(hostname=hostname, email=email, message=message,
                       dns01_block=dns01_block, pfx_open=pfx_weg)


def _dns01_record_block(record_name: str, record_value: str) -> str:
    """Nach dns01-start: den zu setzenden TXT-Record und den Ausstell-Knopf."""
    return f"""\
<div class="ok"><strong>TXT-Record setzen (Typ TXT):</strong>
<label>Name</label><pre>{_html_escape(record_name)}</pre>
<label>Wert</label><pre>{_html_escape(record_value)}</pre>
<p class="note">Nach dem Setzen kurz auf die DNS-Verbreitung warten, dann ausstellen.</p>
<form method="POST" action="/">
  <input type="hidden" name="action" value="dns01-finish">
""" + _anmelde_felder("dns-fertig") + """\
  <button type="submit">Record gesetzt — jetzt ausstellen</button>
</form></div>"""


def _dns01_pending_block() -> str:
    """Auf GET, falls eine DNS-01-Bestellung offen ist: nur der Ausstell-Knopf
    (der TXT-Wert wurde beim Start angezeigt und wird nicht erneut berechnet)."""
    return """\
<div class="ok"><strong>Es liegt eine offene DNS-01-Bestellung vor.</strong>
<p class="note">Wenn der TXT-Record gesetzt und verbreitet ist, jetzt ausstellen.</p>
<form method="POST" action="/">
  <input type="hidden" name="action" value="dns01-finish">
""" + _anmelde_felder("dns-offen") + """\
  <button type="submit">Record gesetzt — jetzt ausstellen</button>
</form></div>"""


def _parse_multipart(content_type: str, body: bytes):
    """multipart/form-data → (felder: dict[str,str], dateien: dict[str,bytes])."""
    import email as _emaillib
    msg = _emaillib.message_from_bytes(
        b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body)
    felder: dict[str, str] = {}
    dateien: dict[str, bytes] = {}
    if not msg.is_multipart():
        return felder, dateien
    for part in msg.get_payload():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        if part.get_param("filename", header="content-disposition"):
            dateien[name] = payload
        else:
            felder[name] = payload.decode("utf-8", "replace").strip()
    return felder, dateien


def _err(msg: str) -> str:
    return f'<div class="err">{msg}</div>'


def _bootstrap_letsencrypt(webroot: Path, hostname: str, email: str) -> str:
    """Weg 1: HTTP-01 über certbot --webroot (braucht Port 80 öffentlich).

    Ausstellung UND Erneuerung teilen sich `le_certbot` (eine Quelle, damit die
    Verzeichnisse und die Übernahme ans Listener-Zertifikat nicht auseinander-
    driften — siehe Modul-Docstring). `webroot` bleibt im Kopf aus Kompatibilität;
    das Verzeichnis bestimmt `le_certbot` selbst (identisch: DATA_DIR/acme-webroot)."""
    import le_certbot
    ok, info = le_certbot.ausstellen(hostname, email)
    if ok:
        _schedule_self_restart()
        return _setup_ok_message(hostname)
    return (f'<div class="err"><strong>certbot Fehler:</strong><br>'
            f"<pre>{_html_escape(info)}</pre></div>")


def _bootstrap_import_pfx(hostname: str, pfx_bytes: bytes, password: str,
                          allow_mismatch: bool = False) -> str:
    """Weg 2: vorhandenes PFX/PKCS#12 importieren, gegen den Hostnamen geprüft."""
    import tls_cert
    if not hostname:
        return _err("Bitte einen Hostnamen angeben, gegen den das Zertifikat geprüft wird.")
    if not pfx_bytes:
        return _err("Keine PFX-Datei empfangen.")
    try:
        info = tls_cert.install_pfx(pfx_bytes, password, hostname, allow_mismatch)
    except ValueError as exc:
        return _err(_html_escape(str(exc)))
    except Exception as exc:                                 # noqa: BLE001
        return _err("PFX konnte nicht gelesen werden: " + _html_escape(str(exc)))
    if info.get("warnung"):
        log.warning("PFX importiert trotz Nichtübereinstimmung: %s", info["warnung"])
    _schedule_self_restart()
    return _setup_ok_message(hostname, "Zertifikat importiert", info.get("ca_hinweis", ""))


def _bootstrap_dns01_start(hostname: str, email: str, staging: bool):
    """Weg 3, Schritt 1: Order anlegen, TXT-Record zurückgeben. → (message, block)."""
    import tls_acme_dns
    if not hostname:
        return _err("Bitte einen Hostnamen angeben."), ""
    try:
        rec = asyncio.run(tls_acme_dns.start(hostname, email, staging))
    except Exception as exc:                                 # noqa: BLE001
        return _err("DNS-01 konnte nicht gestartet werden: " + _html_escape(str(exc))), ""
    return "", _dns01_record_block(rec["record_name"], rec["record_value"])


def _bootstrap_dns01_finish() -> str:
    """Weg 3, Schritt 2: Challenge validieren, Zertifikat holen, installieren."""
    import tls_acme_dns
    try:
        info = asyncio.run(tls_acme_dns.finish())
    except ValueError as exc:
        return _err(_html_escape(str(exc)))
    except Exception as exc:                                 # noqa: BLE001
        return _err("Ausstellung fehlgeschlagen: " + _html_escape(str(exc)))
    _schedule_self_restart()
    namen = info.get("hostnames") or [""]
    return _setup_ok_message(namen[0])


def _acme_challenge_datei(webroot: Path, urlpfad: str) -> Path | None:
    """Sichere Auflösung einer `/.well-known/acme-challenge/`-Anfrage.

    `BaseHTTPRequestHandler` normalisiert `..` NICHT. Ohne Containment-Prüfung
    liesse `/.well-known/acme-challenge/../../../settings.json` das Auslesen von
    Geheimnissen über Port 80 zu (settings.json enthält CLIENT_SECRET u.a.).
    Gibt nur eine Datei INNERHALB von webroot zurück, sonst None.
    """
    try:
        pfad = urlpfad.split("?", 1)[0]                       # Query abschneiden
        ziel = (webroot / pfad.lstrip("/")).resolve()
        if ziel.is_relative_to(webroot.resolve()) and ziel.is_file():
            return ziel
    except (OSError, ValueError):
        pass
    return None


def _run_acme_http() -> None:
    webroot = Path(config.DATA_DIR) / "acme-webroot"
    webroot.mkdir(parents=True, exist_ok=True)
    tls_active = Path(config.SMTP_TLS_CERT).exists() and Path(config.SMTP_TLS_KEY).exists()

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            # Serve ACME challenges directly
            if self.path.startswith("/.well-known/acme-challenge/"):
                datei = _acme_challenge_datei(webroot, self.path)
                if datei is not None:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(datei.read_bytes())
                    return
                self.send_response(404)
                self.end_headers()
                return
            if tls_active:
                host = (self.headers.get("Host") or "").split(":")[0]
                dest = f"https://{host}{self.path}"
                self.send_response(301)
                self.send_header("Location", dest)
                self.end_headers()
            else:
                try:
                    import tls_acme_dns
                    offen = bool(tls_acme_dns.pending())
                except Exception:                           # noqa: BLE001
                    offen = False
                # Ohne Vorbelegung aus den Einstellungen: Die Seite ist ohne
                # Anmeldung erreichbar, und die E-Mail für Let's Encrypt ist
                # eine Personenangabe.
                body = _setup_page(dns01_block=_dns01_pending_block() if offen else "")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        def do_POST(self):
            if tls_active:
                self.send_response(301)
                host = (self.headers.get("Host") or "").split(":")[0]
                self.send_header("Location", f"https://{host}/")
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            ctype = self.headers.get("Content-Type", "")
            body = _bootstrap_post(ctype, raw, self.client_address[0], webroot)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    try:
        # ThreadingHTTPServer (nicht HTTPServer): do_POST blockiert während des
        # synchronen certbot-Laufs bis zu 120 s. Single-threaded würde dabei den
        # GET auf /.well-known/acme-challenge/ blockieren, den Let's Encrypt zur
        # Validierung braucht → Selbst-Deadlock, HTTP-01 läuft in Timeout.
        _Port80Server(("0.0.0.0", 80), _Handler).serve_forever()
    except OSError as exc:
        log.warning("ACME HTTP server could not bind on port 80: %s", exc)


class _Port80Server(ThreadingHTTPServer):
    """Port 80 ist aus dem Internet erreichbar (HTTP-01). Scanner brechen
    Verbindungen ab oder lassen sie auslaufen; socketserver schrieb dafür je
    einen vollständigen Traceback auf stderr. Abgebrochene
    Verbindungen sind eine Zeile auf debug, alles andere bleibt ein Fehler mit
    Traceback — aber im Protokoll, nicht auf stderr."""

    def handle_error(self, request, client_address):
        import sys
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, TimeoutError)):
            log.debug("Port 80: Verbindung von %s abgebrochen (%s)", client_address[0], type(exc).__name__)
            return
        log.error("Port 80: Fehler bei Anfrage von %s", client_address[0], exc_info=True)


def _run_webui() -> None:
    cert = Path(config.SMTP_TLS_CERT)
    key = Path(config.SMTP_TLS_KEY)
    ssl_kwargs: dict = {}
    if cert.exists() and key.exists():
        ssl_kwargs = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}
        log.info("Web UI TLS enabled (https://0.0.0.0:%d)", config.WEBUI_PORT)
    # Welches Zertifikat diese Laufzeit bedient — Grundlage für „Neustart nötig“
    # nach jeder Ausstellung (tls_stand, Aufgabe tls-neustart).
    import tls_stand
    tls_stand.merken_beim_start(bool(ssl_kwargs))
    # Fehler und Zugriffe ins Protokoll. Ohne Zugriffszeilen ließe sich bei „Netzwerkfehler: Load failed“ nicht einmal feststellen,
    # OB die Anfrage das Gateway erreicht hat.
    import web_protokoll
    web_protokoll.anschliessen()

    import web_proxys
    # Echte Client-Adresse hinter vertrauten Proxys (web_proxys.py): uvicorn wertet X-Forwarded-For nur von diesen aus.
    allgemein = dict(log_level=settings_store.get("LOG_LEVEL").lower(), **web_protokoll.UVICORN,
                     forwarded_allow_ips=web_proxys.forwarded_allow_ips())
    if ssl_kwargs:
        # TLS über die Weiche: http:// am selben Port bekommt eine Weiterleitung
        # statt einer leeren Antwort (web_listener.py).
        import web_listener
        uvicorn.Server(web_listener.konfiguration(
            fastapi_app, "0.0.0.0", config.WEBUI_PORT,
            ssl_kwargs["ssl_certfile"], ssl_kwargs["ssl_keyfile"], **allgemein)).run()
    else:
        uvicorn.run(fastapi_app, host="0.0.0.0", port=config.WEBUI_PORT, **allgemein)


_BEENDEN_WARTEN_S = 25


async def _beenden_abwarten(ende: asyncio.Event) -> None:
    """Läuft, bis SIGTERM/SIGINT kam (eigene Funktion, damit Tests den Lauf beenden können)."""
    await ende.wait()


async def _run_smtp() -> None:
    import verarbeitung
    if not verarbeitung.braucht_gateway():
        # Betriebsart „Add-in“: keine Post läuft durchs Gateway — weder Port 25
        # noch 587 werden gebunden. Der Prozess bleibt für die Weboberfläche und
        # die Add-in-Wege am Leben; ein Wechsel der Betriebsart wirkt nach Neustart.
        log.info("Betriebsart Add-in: SMTP-Listener (25/587) wird nicht gestartet")
        while True:
            await asyncio.sleep(3600)
    tls_ctx = _build_tls_context()
    handler = SignatureHandler()

    controller = _LenientController(
        handler,
        hostname="0.0.0.0",
        port=config.SMTP_PORT,
        tls_context=tls_ctx,
        require_starttls=tls_ctx is not None,
    )
    controller.start()
    # Für die /health-Liveness (Bypass-Wächter): den Controller prozessweit
    # sichtbar machen — health_check liest daran non-blocking ab, ob der Listener
    # bedient, statt eine Verbindung auf :25 aufzubauen.
    import runtime_state
    runtime_state.smtp_controller = controller
    log.info(
        "SMTP listener started on port %d (TLS: %s)",
        config.SMTP_PORT,
        "yes" if tls_ctx else "no",
    )

    # Submission-Listener (587): authentifizierte Einlieferung durch
    # Sende-Identitäten. Braucht ein TLS-Zertifikat (ohne wird er gar nicht erst gebunden);
    # ob eine Identität sich ohne TLS anmelden darf, steht je Identität (Haken „TLS erforderlich“,
    # ab Werk an). Die
    # tatsächliche Freischaltung steuert `SUBMISSION_ENABLED` (im Authenticator
    # geprüft, live umschaltbar).
    sub_controller = None
    if tls_ctx is not None:
        sub_controller = _LenientController(
            handler,
            hostname="0.0.0.0",
            port=config.SUBMISSION_PORT,
            tls_context=tls_ctx,
            # Die TLS-Pflicht prüft der Authenticator je Identität (`tls_erforderlich`), nicht der Listener:
            # sonst käme eine Identität mit abgewähltem Haken nie bis zur Anmeldung. Ohne Anmeldung
            # nimmt der Listener nichts an (`auth_required`).
            require_starttls=False,
            auth_required=True,
            auth_require_tls=False,
            authenticator=_submission_authenticator,
        )
        sub_controller.start()
        log.info("Submission listener started on port %d (AUTH, TLS je Identität)",
                 config.SUBMISSION_PORT)
    else:
        log.info("Submission listener NOT started — kein TLS-Zertifikat "
                 "(Port %d bleibt zu)", config.SUBMISSION_PORT)
    # SIGTERM (docker stop, Neustart, Update): Als Prozess 1 reagiert Python ohne eigenen Handler nicht darauf,
    # und Docker beendet den Container nach der Frist hart — mitten in einer Zustellung. Darum: laufende
    # Zustellungen abwarten (höchstens _BEENDEN_WARTEN_S), dann beenden.
    ende = asyncio.Event()
    schleife = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            schleife.add_signal_handler(sig, ende.set)
        except (NotImplementedError, RuntimeError):
            pass
    try:
        await _beenden_abwarten(ende)
        log.info("Beenden angefordert — warte auf laufende Zustellungen (höchstens %d s)", _BEENDEN_WARTEN_S)
        import eingang_schutz
        offen = await asyncio.to_thread(eingang_schutz.warten_auf_laufende, _BEENDEN_WARTEN_S)
        if offen:
            log.warning("Beenden: %d Zustellung(en) noch nicht fertig — Wiedereinlieferung möglich", offen)
    finally:
        controller.stop()
        if sub_controller is not None:
            sub_controller.stop()


def main() -> None:
    settings_store.init(config._ENV_SEEDS)
    log_manager.setup(
        retention_days=fristen.tage("LOG_RETENTION_DAYS"),
        tz_name=settings_store.get("LOG_TIMEZONE") or "UTC",
    )
    log_manager.stufe_anwenden()
    # Eigene Hosts-Einträge vor dem DNS — vor der ersten Verbindung des Prozesses.
    import namensaufloesung
    namensaufloesung.einschalten()
    import aussenadresse
    aussenadresse.vorwaermen()      # EHLO-Name ausgehender Verbindungen, einmal je Prozess
    import mail_trace
    mail_trace.install()
    # aiosmtpd loggt jede Verbindung mehrzeilig auf INFO — Internet-Scanner
    # (AUTH-Brute-Force auf :25) fluten damit das Log. Die relevanten Ereignisse
    # loggt unsere Pipeline selbst; Verbindungs-Low-Level nur noch ab WARNING.
    logging.getLogger("mail.log").setLevel(logging.WARNING)
    logging.getLogger("mail.log").addFilter(smtp_rauschen.AbbruchLeiser())

    import aenderungsprotokoll
    aenderungsprotokoll.einrichten(Path(config.DATA_DIR) / "aenderungen.db")
    aenderungsprotokoll.aufraeumen(fristen.tage("AENDERUNGEN_RETENTION_DAYS"))
    import mail_audit
    mail_audit.init_db()
    import exo_mailboxes
    exo_mailboxes.stand_laden()      # vor dem SMTP-Listener: eigene Adressen auch ohne Microsoft kennen
    import eingang_schutz
    eingang_schutz.nachtragen()      # Zustellungen vor dem Neustart ohne Protokolleintrag
    mail_audit.prune_old_events(
        retention_days=fristen.tage("NACHWEIS_RETENTION_DAYS"),
        langzeit_days=fristen.tage("KRYPTO_LOG_RETENTION_DAYS"),
    )

    # Bypass-Wächter: bestehenden Einzel-Wächter einmalig ins Mehrwächter-Register
    # übernehmen (stört ihn nicht — sein Token bleibt gültig).
    try:
        import waechter_register
        if waechter_register.migrieren_falls_noetig():
            log.info("Watchdog: bestehender Wächter ins Register übernommen")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("Watchdog-Register-Migration übersprungen: %s", exc)

    # Monatstabellen jenseits des Aufbewahrungsfensters verwerfen. Beim Start
    # statt nächtlich: Es fällt höchstens eine Tabelle im Monat an, und die
    # aktuelle wird bei jedem Schreibzugriff ohnehin selbst angelegt.
    import sig_thread
    sig_thread.aufraeumen()

    log.info("Starting EXO Signature Gateway v%s", config.VERSION)

    # Dateirechte unter data/ härten (600/700). Ohne diesen Lauf bliebe jede
    # BEREITS ausgelieferte Installation auf den alten Rechten stehen: neue
    # Schreibvorgänge gehen über secure_io, die vorhandenen S/MIME-Privatschlüssel
    # und ACME-Account-Keys konnten aber mit 644 im Datenvolume liegen.
    # Härtet nur, lockert nie — certbots 400er-Dateien bleiben unberührt.
    # Idempotent und still, wenn nichts zu tun ist.
    try:
        import secure_io
        secure_io.harden_tree(config.DATA_DIR, secure_io.SECRET_GLOBS + config.GEHEIME_DATEIEN)
    except Exception as exc:
        log.error("Dateirechte-Härtung fehlgeschlagen: %s", exc)

    # Namen (nie Werte) der Geheimnisse für die Sicherung vor dem Update: Beim Rückspielen kommen diese Einstellungen vom
    # heutigen Stand (tools/vor_update_sicherung.py). Die Menge entsteht erst zur Laufzeit (DNS-01-Felder).
    try:
        import secure_io  # noqa: PLC0415 — nur hier gebraucht; settings_store NICHT lokal importieren (wäre in main() lokal)
        secure_io.write_secret_json(Path(config.DATA_DIR) / settings_store.GEHEIMNIS_NAMEN, sorted(settings_store.SECRET_KEYS))
    except Exception as exc:
        log.error("Namen der Geheimnisse nicht abgelegt: %s", exc)

    # Konfiguration des Postfix-Containers (Direktversand) aus den Einstellungen
    # ablegen — auch ausgeschaltet, dann steht dort „nichts hinauslassen“. Nur
    # Dateien, kein settings_store.update().
    try:
        import direktversand
        direktversand.schreiben()
    except Exception as exc:
        log.error("Konfiguration des Direktversands nicht geschrieben: %s", exc)

    # Verwaiste Einstellungen aus entfernten Funktionen löschen. Betrifft vor
    # allem die CA-Zugangsdaten der ausgebauten Direktanbindung (v1.5.125): sie
    # blieben in settings.json stehen, weil _save() unbekannte Schlüssel
    # mitschreibt, und es gab keine Oberfläche, um sie zu entfernen. Nur die
    # ausdrücklich in OBSOLETE_KEYS gelistete Menge, nie pauschal alles
    # Unbekannte — Letzteres könnte Laufzeitzustand sein.
    try:
        removed = settings_store.purge_obsolete()
        if removed:
            log.info("Verwaiste Einstellungen entfernt: %s", ", ".join(removed))
        rest = settings_store.unknown_keys()
        if rest:
            log.warning("Nicht deklarierte Einstellungen in settings.json: %s "
                        "— entweder in DEFAULTS/INTERNAL_KEYS aufnehmen oder in "
                        "OBSOLETE_KEYS eintragen", ", ".join(rest))
    except Exception as exc:
        log.error("Bereinigung der Einstellungen fehlgeschlagen: %s", exc)

    # Vorlagen-Arten des Bestands einmalig setzen: Vorlagen, die eindeutig nur
    # als Banner/Disclaimer zugewiesen sind, bekommen ihr `kind`. Vor der
    # Einführung der Arten galt jede Vorlage als Signatur; ohne diesen Lauf
    # fielen die zugewiesenen Banner/Disclaimer aus ihren typgefilterten
    # Dropdowns. Konservativ und idempotent (siehe vorlagen_typ.py).
    try:
        import vorlagen_typ
        umtypisiert = vorlagen_typ.migriere_bestand()
        if umtypisiert:
            log.info("Vorlagen-Arten gesetzt: %s",
                     ", ".join(f"{n}→{a}" for n, a in umtypisiert))
        # Einträge mit `use_policy` (zurückgespielter Altstand) ins Modell ohne
        # use_policy bringen — idempotent, siehe vorlagen_typ.use_policy_nachziehen.
        umgestellt = vorlagen_typ.use_policy_nachziehen()
        if umgestellt:
            log.info("use_policy aus %d Postfach-Eintrag/Einträgen abgelöst", umgestellt)
    except Exception as exc:
        log.warning("Auto-Typisierung der Vorlagen übersprungen: %s", exc)

    # Migrate S/MIME keys to encrypted storage if SMIME_KEY_PASSWORD is configured
    try:
        import smime_store
        n = smime_store.migrate_keys_encryption()
        if n:
            log.info("Migrated %d S/MIME private key(s) to encrypted storage", n)
    except Exception as exc:
        log.warning("S/MIME key migration check failed: %s", exc)

    threading.Thread(target=_run_acme_http, daemon=True).start()

    threading.Thread(target=_run_webui, daemon=True).start()
    log.info("Web UI started on port %d", config.WEBUI_PORT)

    scheduler.start()
    threading.Thread(
        target=scheduler.send_startup_notification,
        args=(config.VERSION,),
        daemon=True,
    ).start()

    # Domänenliste der Sende-Identitäten im Hintergrund vorwärmen: der EXO-Abruf
    # dauert ~30–60 s und landet im Platten-Cache, sodass das Domänen-Dropdown
    # später sofort erscheint. Best-effort; fragt EXO nicht, wenn der Cache steht.
    def _warm_domaenen() -> None:
        try:
            import setup_wizard
            setup_wizard.list_accepted_domains()
        except Exception as exc:                        # noqa: BLE001
            log.debug("Domänen-Vorwärmung übersprungen: %s", exc)
    if not settings_store.nur_notbetrieb():            # Nur Notbetrieb: keine Abfrage von Tenant-Objekten
        threading.Thread(target=_warm_domaenen, daemon=True).start()

    # Einmal je Fassung: Fehlt den Routing-Regeln die Auto-Antwort-Ausnahme?
    # Der Befund speist die Aufgabe oben rechts (regel_auto_ausnahme.py).
    def _auto_ausnahme_pruefen() -> None:
        import regel_auto_ausnahme
        regel_auto_ausnahme.nach_update()
        import eingang_connector
        eingang_connector.nachsehen()
        import regel_vorrang
        regel_vorrang.nach_update()
    if not settings_store.nur_notbetrieb():
        threading.Thread(target=_auto_ausnahme_pruefen, daemon=True).start()

    asyncio.run(_run_smtp())
    # Regulär beendet (SIGTERM): laufende Zustellungen sind durch; übrige Hilfsthreads dürfen das Ende nicht aufhalten.
    logging.shutdown()
    os._exit(0)


if __name__ == "__main__":
    main()
