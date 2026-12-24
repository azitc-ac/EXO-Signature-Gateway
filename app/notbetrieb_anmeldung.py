"""Anmeldung im Notbetrieb gegen das lokale Active Directory (LDAP-Bind).

WOZU
----
Fällt Microsoft 365 aus, ist womöglich auch Entra weg — eine Anmeldung über
Entra-SSO trägt dann nicht. Wer das Gateway on-prem betreibt, hat in aller
Regel ein AD, aus dem Entra synchronisiert wird. Die Nutzer melden sich im
Notbetrieb deshalb mit ihrem gewohnten Kennwort an: Das Gateway prüft es per
LDAP-Bind direkt am Domänencontroller. Es braucht kein Dienstkonto und speichert
kein Kennwort.

ABLAUF
------
1. Bind mit dem eingegebenen Namen (UPN oder DOMÄNE\\name) und Kennwort —
   NUR verschlüsselt: `ldaps://` oder `ldap://` mit StartTLS vor dem Bind.
   Ein Kennwort im Klartext über das Netz gibt es nicht.
2. Mit derselben Verbindung das eigene Konto lesen (mail, proxyAddresses,
   userPrincipalName) und daraus das Postfach bestimmen — über das
   Rechte-Abbild (`notbetrieb_rechte.konten`), das auch die UPN kennt.
   Es zählt nur das Konto, das sich WIRKLICH angemeldet hat: Der DC nennt es
   auf Nachfrage selbst (siehe `_angemeldet_als`). Der Name allein genügt nicht,
   denselben gibt es in einer anderen Domäne womöglich noch einmal.
3. `notbetrieb_rechte.zugriff()` liefert, was die Person sehen darf.

⚠️ LEERES KENNWORT
------------------
AD beantwortet einen Simple-Bind mit Namen und LEEREM Kennwort als
„unauthenticated bind“ mit ERFOLG (RFC 4513 §5.1.2). Ohne eigene Prüfung wäre
jeder Name ohne Kennwort angemeldet. Deshalb wird ein leeres Kennwort vor jedem
Netzzugriff abgewiesen — und ldap3 zusätzlich angewiesen, so etwas nie zu
senden. Geprüft in tests/test_notbetrieb.py.
"""
from __future__ import annotations

import logging
import ssl
from urllib.parse import urlparse

import ews_organisation
import login_drossel

log = logging.getLogger(__name__)

MAX_LAENGE = 256
ZEITLIMIT_S = 8


class AnmeldeFehler(Exception):
    """Fehler mit einer Meldung, die der Nutzer sehen darf (keine Interna)."""


class NichtGeprueft(AnmeldeFehler):
    """Das Kennwort wurde gar nicht geprüft (DC aus, Verbindung, Einrichtung). Kein Fehlversuch: Sonst sperrte ein
    ausgefallener Domänencontroller genau die Nutzer aus, die im Notfall hineinmüssen."""


def einstellungen(org: str | None = None) -> dict:
    """Verzeichnis der Organisation `org`, sonst der aktuellen, sonst der ersten (ews_organisation.wert)."""
    return {feld: str(ews_organisation.wert(f"NOTBETRIEB_LDAP_{feld.upper()}", org) or "").strip()
            for feld in ("server", "basis", "ca")}


def eingerichtet() -> bool:
    e = einstellungen()
    return bool(e["server"] and e["basis"])


def _server_teile(url: str) -> tuple[str, int, bool]:
    """(host, port, ldaps). Nur ldaps:// oder ldap:// (dann StartTLS)."""
    u = urlparse(url if "://" in url else "ldaps://" + url)
    if u.scheme not in ("ldaps", "ldap") or not u.hostname:
        raise NichtGeprueft("LDAP-Server ungültig — erwartet ldaps://host oder ldap://host.")
    ldaps = u.scheme == "ldaps"
    return u.hostname, u.port or (636 if ldaps else 389), ldaps


def _pruefe_eingabe(benutzer: str, passwort: str) -> str:
    benutzer = (benutzer or "").strip()
    if not benutzer or not passwort:
        # Siehe Modul-Docstring: leeres Kennwort wäre ein „erfolgreicher“ Bind.
        raise AnmeldeFehler("Name und Kennwort angeben.")
    if len(benutzer) > MAX_LAENGE or len(passwort) > MAX_LAENGE:
        raise AnmeldeFehler("Eingabe zu lang.")
    if any(ord(ch) < 32 for ch in benutzer + passwort):
        raise AnmeldeFehler("Ungültige Zeichen.")
    return benutzer


def _postfach_aus(eintrag: dict) -> list[str]:
    """Kandidaten für das Postfach aus dem AD-Konto, in Rangfolge: mail,
    primäre und weitere SMTP-Adressen, UPN."""
    def werte(a):
        v = eintrag.get(a)
        return [str(x) for x in (v if isinstance(v, list) else [v]) if x]
    out: list[str] = []
    out += [m.lower() for m in werte("mail")]
    proxy = werte("proxyAddresses")
    out += [p[5:].lower() for p in proxy if p.startswith("SMTP:")]
    out += [p[5:].lower() for p in proxy if p.startswith("smtp:")]
    out += [u.lower() for u in werte("userPrincipalName")]
    return list(dict.fromkeys(a for a in out if "@" in a))


def _verbinden(e: dict, benutzer: str | None = None, passwort: str | None = None):
    """Verschlüsselte Verbindung zum DC, noch ohne Anmeldung — EIN Weg für die
    Anmeldung und die Bereitschaftsprüfung (`erreichbar`). Wirft AnmeldeFehler."""
    import ldap3
    host, port, ldaps = _server_teile(e["server"])
    tls = ldap3.Tls(validate=ssl.CERT_REQUIRED, version=ssl.PROTOCOL_TLS_CLIENT,
                    ca_certs_data=e["ca"] or None)
    server = ldap3.Server(host, port=port, use_ssl=ldaps, tls=tls, connect_timeout=ZEITLIMIT_S,
                          get_info=ldap3.NONE)
    conn = ldap3.Connection(server, user=benutzer, password=passwort,
                            authentication=ldap3.SIMPLE if benutzer else ldap3.ANONYMOUS,
                            receive_timeout=ZEITLIMIT_S, raise_exceptions=False, read_only=True,
                            auto_referrals=False,      # sonst ginge das Kennwort an den Server, den ein Verweis nennt
                            auto_bind=ldap3.AUTO_BIND_NONE)
    try:
        # ldap3 gibt bei open() NICHTS zurück (None) —
        # erreicht ist der DC, wenn die Verbindung danach offen ist.
        conn.open()
        if conn.closed:
            raise NichtGeprueft("Domänencontroller nicht erreichbar.")
        if not ldaps and not conn.start_tls():
            # Ohne Verschlüsselung geht kein Kennwort über die Leitung.
            raise NichtGeprueft("Verschlüsselte Verbindung zum Domänencontroller fehlgeschlagen.")
    except Exception:
        try:
            conn.unbind()
        except Exception:                                   # noqa: BLE001
            pass
        raise
    return conn


def erreichbar() -> tuple[bool, str]:
    """Bereitschaft: Ist der DC verschlüsselt erreichbar (TLS samt Zertifikat)?
    Ohne Anmeldung — die prüft „Anmeldung testen“ mit echtem Konto."""
    if not eingerichtet():
        return False, "Domänencontroller nicht eingetragen."
    from ldap3.core.exceptions import LDAPException
    try:
        conn = _verbinden(einstellungen())
    except AnmeldeFehler as exc:
        return False, str(exc)
    except LDAPException as exc:
        return False, f"Domänencontroller nicht erreichbar ({type(exc).__name__})."
    try:
        conn.unbind()
    except Exception:                                       # noqa: BLE001
        pass
    return True, "Domänencontroller verschlüsselt erreichbar."


# Antworten auf den Bind, die nichts über das Kennwort sagen (RFC 4511: busy, unavailable).
_DC_GESTOERT = (51, 52)
_VERWEIS = 10                 # LDAP „referral“: Die Suchbasis liegt nicht auf diesem Domänencontroller


def _sid_text(wert) -> str:
    """objectSid als Text; ohne Schema liefert ldap3 die Rohbytes."""
    if isinstance(wert, bytes):
        from ldap3.protocol.formatters.formatters import format_sid
        wert = format_sid(wert)
    return str(wert or "").lower()


def _angemeldet_als(conn) -> str:
    """Wen hat der DC angemeldet? `domäne\\name` oder die SID, klein; leer = unbekannt.

    „Who am I?“ (RFC 4532). AD antwortet mit `u:` und danach dem NetBIOS-Namen der Domäne samt sAMAccountName oder
    der SID ([MS-ADTS] 3.1.1.3.4.2.4) — in derselben Form, die `msDS-PrincipalName` am Konto trägt (3.1.1.4.5.27)."""
    from ldap3.core.exceptions import LDAPException
    try:
        wer = str(conn.extend.standard.who_am_i() or "")
    except LDAPException as exc:
        log.warning("Notbetrieb-Anmeldung: DC nennt das angemeldete Konto nicht: %s", type(exc).__name__)
        return ""
    return wer[2:].lower() if wer.lower().startswith("u:") else ""


def _ist_konto(attribute: dict, wer: str) -> bool:
    def werte(a):
        v = attribute.get(a)
        return v if isinstance(v, list) else [v]
    return any(str(n or "").lower() == wer for n in werte("msDS-PrincipalName")) \
        or any(_sid_text(s) == wer for s in werte("objectSid"))


def _ldap_pruefen(benutzer: str, passwort: str, e: dict) -> dict:
    """Bind + eigenes Konto lesen. Gibt die Attribute zurück oder wirft."""
    import ldap3
    from ldap3.core.exceptions import LDAPException
    from ldap3.utils.conv import escape_filter_chars

    try:
        conn = _verbinden(e, benutzer, passwort)
    except LDAPException as exc:
        log.warning("Notbetrieb-Anmeldung: LDAP-Fehler: %s", type(exc).__name__)
        raise NichtGeprueft("Domänencontroller nicht erreichbar.") from None
    try:
        if not conn.bind():
            if (getattr(conn, "result", None) or {}).get("result") in _DC_GESTOERT:
                raise NichtGeprueft("Domänencontroller nicht erreichbar.")
            raise AnmeldeFehler("Name oder Kennwort falsch.")
        wer = _angemeldet_als(conn)
        mit_domaene = "\\" in benutzer
        if mit_domaene and not wer:
            raise AnmeldeFehler("Die Domäne lässt sich nicht prüfen. Melde dich mit deiner E-Mail-Adresse an.")
        if mit_domaene:
            filt = f"(sAMAccountName={escape_filter_chars(benutzer.split(chr(92), 1)[1])})"
        else:
            filt = f"(userPrincipalName={escape_filter_chars(benutzer)})"
        conn.search(e["basis"], f"(&(objectClass=user){filt})",
                    attributes=["mail", "proxyAddresses", "userPrincipalName", "msDS-PrincipalName", "objectSid"],
                    size_limit=20)
        if (getattr(conn, "result", None) or {}).get("result") == _VERWEIS:
            log.warning("Notbetrieb-Anmeldung: Der Domänencontroller verweist für die Suchbasis %s auf einen anderen Server", e["basis"])
            raise NichtGeprueft("Die Anmeldung ist nicht richtig eingerichtet. Bitte wende dich an den Administrator.")
        treffer = [t.entry_attributes_as_dict for t in conn.entries]
        if wer:
            eigene = [t for t in treffer if _ist_konto(t, wer)]
            if not eigene and (treffer or mit_domaene):
                raise AnmeldeFehler("Dieses Konto gehört nicht zu der Domäne, die für den Notfall eingerichtet ist.")
            treffer = eigene
        if len(treffer) != 1:
            raise AnmeldeFehler("Konto im Verzeichnis nicht eindeutig gefunden.")
        return treffer[0]
    except LDAPException as exc:
        log.warning("Notbetrieb-Anmeldung: LDAP-Fehler: %s", type(exc).__name__)
        raise NichtGeprueft("Domänencontroller nicht erreichbar.") from None
    finally:
        try:
            conn.unbind()
        except Exception:                                   # noqa: BLE001
            pass


def anmelden(benutzer: str, passwort: str, quelle: str = "") -> dict:
    """{ok, benutzer, postfach, zugriff} oder {ok: False, error}. Kennwörter
    werden weder gespeichert noch protokolliert."""
    import notbetrieb_rechte
    try:
        benutzer = _pruefe_eingabe(benutzer, passwort)
    except AnmeldeFehler as exc:
        return {"ok": False, "error": str(exc)}
    schluessel = f"notbetrieb:{benutzer.lower()}"
    # Je Name UND je Quelladresse: sonst probiert ein Angreifer ein Kennwort an
    # vielen Namen durch, ohne je einen einzelnen Zähler zu füllen.
    drossel = [schluessel] + ([f"notbetrieb-ip:{quelle}"] if quelle else [])
    for s in drossel:
        if login_drossel.gesperrt(s):
            return {"ok": False, "error": "Zu viele Fehlversuche — bitte kurz warten.",
                    "warten_s": int(login_drossel.sperr_sekunden(s))}
    e = einstellungen()
    if not eingerichtet():
        return {"ok": False, "error": "Die Notbetrieb-Anmeldung ist nicht eingerichtet."}
    try:
        konto = _ldap_pruefen(benutzer, passwort, e)
    except AnmeldeFehler as exc:
        if not isinstance(exc, NichtGeprueft):
            for s in drossel:
                login_drossel.fehlversuch(s)
            import aenderungsprotokoll
            aenderungsprotokoll.buendeln("Zugang", "Notfall-Anmeldung abgewiesen", quelle, benutzer)
        log.info("Notbetrieb-Anmeldung abgewiesen: %s (%s)", benutzer, exc)
        return {"ok": False, "error": str(exc)}
    login_drossel.erfolg(schluessel)
    for kandidat in _postfach_aus(konto):
        zugriff = notbetrieb_rechte.zugriff(kandidat)
        if zugriff:
            log.info("Notbetrieb-Anmeldung: %s → %s (%s Postfächer)", benutzer, zugriff[0]["postfach"],
                     len(zugriff))
            return {"ok": True, "benutzer": benutzer, "postfach": zugriff[0]["postfach"], "zugriff": zugriff}
    log.info("Notbetrieb-Anmeldung: %s angemeldet, aber kein Postfach in Exchange Online", benutzer)
    return {"ok": False, "angemeldet": True,
            "error": "Angemeldet — zu diesem Konto gibt es aber kein Postfach in Exchange Online "
                     "(liegt es noch im lokalen Exchange?)."}
