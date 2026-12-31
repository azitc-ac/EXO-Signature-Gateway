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
   Eine Microsoft-Adresse, die Entra genau EINEM AD-Konto zuordnet (`notbetrieb.ad_konto`), wird zur SID dieses
   Kontos: Der Bind geht dann mit der SID ([MS-ADTS] 5.1.1.1.1, Namensform 9 — passt sie auf mehr als ein Objekt,
   scheitert der Bind). So meldet sich auch an, wessen Adresse nicht die UPN im AD ist. Je Versuch gibt es genau
   EINEN Bind, nie einen zweiten mit dem eingegebenen Namen: Ein Tippfehler zählte sonst doppelt für die
   Kontosperre im AD.
2. Mit derselben Verbindung das eigene Konto lesen (mail, proxyAddresses,
   userPrincipalName) und daraus das Postfach bestimmen — über das
   Rechte-Abbild (`notbetrieb_rechte.konten`), das auch die UPN kennt.
   Es zählt nur das Konto, das sich WIRKLICH angemeldet hat: Der DC nennt es
   auf Nachfrage selbst (siehe `_angemeldet_als`). Der Name allein genügt nicht,
   denselben gibt es in einer anderen Domäne womöglich noch einmal.
3. `notbetrieb_rechte.zugriff()` liefert, was die Person sehen darf.

MEHRERE ORGANISATIONEN (`ews_organisation`)
-------------------------------------------
Zwei Firmen in einem Tenant haben je ein eigenes Active Directory. Welches zuständig ist, steht VOR dem Bind fest
(`_organisation`): bei einer Adresse aus dem AD-Konto, das Entra dazu nennt (`notbetrieb.ad_konto`), bei DOMÄNE\\name aus
den eingetragenen Domänennamen. Ist es nicht eindeutig, gibt es keinen Bind. Der Reihe nach alle Verzeichnisse zu
fragen gäbe Kennwörter der einen Firma an die andere und zählte dort Fehlversuche auf gleichnamige Konten.

Danach entscheidet die SID: Das angemeldete Konto muss das sein, das Entra zu diesem Postfach kennt. `mail` im AD zählt
nicht, sonst gäbe sich jemand mit Schreibrecht in Verzeichnis B ein Postfach der Firma A.

Das gilt auch mit nur EINER Organisation (`_kandidaten`): Kennt Entra die SID des angemeldeten Kontos, zählen allein die
Adressen, die Entra dazu nennt, auch bei DOMÄNE\\name und UPN. Bei einem Widerspruch kein Rückfall auf `mail` aus dem AD,
sonst bekäme jemand mit Schreibrecht im AD über dieses Feld ein fremdes Postfach. Wurde eine Adresse eingegeben, muss
die SID zu dem Konto passen, das Entra zu ihr kennt. Nur wenn Entra die SID nicht kennt (Kontenliste nie gelesen,
Konto nur im lokalen AD), zählen mail, proxyAddresses und UPN aus dem AD.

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
import re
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
            for feld in ("server", "basis", "ca", "domaenen")}


def eingerichtet(org: str | None = None) -> bool:
    """Für `org` bzw. die aktuelle Organisation; ohne beides: für irgendeine."""
    if org is None and ews_organisation.aktuelle() is None:
        return any(eingerichtet(o) for o in ews_organisation.alle())
    e = einstellungen(org)
    return bool(e["server"] and e["basis"])


# ── Welches Verzeichnis ist zuständig? ────────────────────────────────────────

FALSCH = "Name oder Kennwort falsch."
UNKLAR = ("Zu diesem Namen steht nicht fest, an welchem Verzeichnis du dich anmeldest. Nimm deine E-Mail-Adresse. "
          "Hilft das nicht, wende dich an die IT.")
NICHT_VORGESEHEN = "Für deine Firma ist die Anmeldung im Notfall nicht eingerichtet. Bitte wende dich an die IT."
NICHT_ABGEGLICHEN = "Dieses Konto gehört zu keinem Postfach in Microsoft 365. Bitte wende dich an die IT."


def domaenen_pruefen(neu: dict, org: str) -> str:
    """Fehlertext oder "" für zu speichernde Felder: Eine Domäne in zwei Organisationen ließe beide unbestimmt."""
    if not {"NOTBETRIEB_LDAP_BASIS", "NOTBETRIEB_LDAP_DOMAENEN"} & set(neu):
        return ""
    alt = einstellungen(org)
    basis, weitere = _domaenen_aus({"basis": str(neu.get("NOTBETRIEB_LDAP_BASIS", alt["basis"]) or ""),
                                    "domaenen": str(neu.get("NOTBETRIEB_LDAP_DOMAENEN", alt["domaenen"]) or "")})
    for d in sorted(weitere):
        if not re.fullmatch(r"[a-z0-9äöüß_](?:[a-z0-9äöüß_.-]{0,253}[a-z0-9äöüß_])?", d):
            return f"„{d[:60]}“ ist kein Domänenname. Trenne mehrere mit Komma"
    for o in ews_organisation.alle():
        if o == org:
            continue
        b, w = domaenen(o)
        doppelt = sorted((weitere | {basis}) & (w | {b}) - {""})
        if doppelt:
            return f"Die Domäne „{doppelt[0]}“ gehört schon zur Organisation „{ews_organisation.name(o)}“"
    return ""


def domaenen(org: str) -> tuple[str, set[str]]:
    """(Domäne der Basis-DN, eingetragene weitere Namen), alles klein."""
    return _domaenen_aus(einstellungen(org))


def _domaenen_aus(e: dict) -> tuple[str, set[str]]:
    basis = ".".join(t.split("=", 1)[1].strip() for t in e["basis"].split(",") if t.strip().lower().startswith("dc=")).lower()
    return basis, {d.strip().lower().rstrip(".") for d in e["domaenen"].replace(";", ",").split(",") if d.strip()}


def organisation_der_domaene(name: str) -> str | None:
    """Organisation mit dieser AD-Domäne (DNS- oder NetBIOS-Name); None, wenn keine oder mehrere sie führen. Eine
    untergeordnete Domäne gehört zur nächsthöheren eingetragenen."""
    n = (name or "").strip().lower().rstrip(".")
    laenge: dict[str, int] = {}
    for org in ews_organisation.alle():
        basis, weitere = domaenen(org)
        passt = [d for d in weitere | {basis} if d and (n == d or ("." in d and n.endswith("." + d)))]
        if n and passt:
            laenge[org] = max(map(len, passt))
    beste = [o for o, l in laenge.items() if l == max(laenge.values())]
    return beste[0] if len(beste) == 1 else None


def _organisation(benutzer: str) -> tuple[str, dict | None]:
    """(Organisation, AD-Konto laut Entra oder None). Wirft, BEVOR ein Kennwort das Gateway verlässt."""
    import notbetrieb
    if not ews_organisation.mehrere():
        return ews_organisation.ERSTE, None
    konto = None
    if "\\" in benutzer:
        org = organisation_der_domaene(benutzer.split("\\", 1)[0])
    else:
        konto = _ad_konto(benutzer)
        if konto is None:
            log.warning("Notbetrieb-Anmeldung: zu %s kennt Entra kein (eindeutiges) Konto im lokalen Active Directory",
                        benutzer)
            import notbetrieb_schluessel
            try:
                gelesen = notbetrieb.ad_abdeckung() is not None
            except notbetrieb_schluessel.Gesperrt:
                gelesen = False
            if not gelesen or "@" not in benutzer:
                raise NichtGeprueft(UNKLAR)        # Name ohne Domäne, Entra nie gelesen oder Kopie gesperrt
            # Unbekannt oder mehrdeutig: dieselbe Antwort wie ein falsches Kennwort, kein Bind.
            raise AnmeldeFehler(FALSCH)
        org = organisation_der_domaene(konto["domaene"])
    if org is None:
        log.warning("Notbetrieb-Anmeldung: %s gehört zu keiner eingetragenen Organisation%s", benutzer,
                    f" (Domäne {konto['domaene']})" if konto else "")
        raise NichtGeprueft(NICHT_VORGESEHEN if konto else UNKLAR)
    if not eingerichtet(org):
        log.warning("Notbetrieb-Anmeldung: %s gehört zu %s, dort ist kein Domänencontroller eingetragen", benutzer,
                    ews_organisation.name(org))
        raise NichtGeprueft(NICHT_VORGESEHEN)
    return org, konto


def _ad_konto(adresse: str) -> dict | None:
    """AD-Konto laut Entra zu einer Adresse; None, wenn unbekannt, mehrdeutig oder die Kopie nicht lesbar ist (dann
    bleibt es beim eingegebenen Namen)."""
    import notbetrieb
    import notbetrieb_schluessel
    try:
        k = notbetrieb.ad_konto(adresse)
    except notbetrieb_schluessel.Gesperrt:
        return None
    return k if k and k.get("sid") else None


def _ziel(benutzer: str) -> dict | None:
    """Konto, dessen SID der Bind nimmt, oder None (dann der eingegebene Name). Nur für Adressen; DOMÄNE\\name und
    Namen ohne @ bleiben, wie sie sind."""
    if "\\" in benutzer or "@" not in benutzer:
        return None
    return _ad_konto(benutzer)


def _drossel_konto(benutzer: str, ziel: dict | None) -> str:
    """Zähler je AD-Konto, damit Adresse, UPN und DOMÄNE\\name keine getrennten Zähler haben. Für DOMÄNE\\name gilt der
    Name, wenn Entra ihn genau einem Konto zuordnet; sonst bleibt nur der Zähler je eingegebenem Namen."""
    import notbetrieb
    import notbetrieb_schluessel
    if ziel is None and "\\" in benutzer:
        try:
            ziel = notbetrieb.ad_konto_nach_name(benutzer.split("\\", 1)[1])
        except notbetrieb_schluessel.Gesperrt:
            ziel = None
    return f"notbetrieb-konto:{ziel['sid'].lower()}" if ziel and ziel.get("sid") else ""


def _kandidaten(eintrag: dict, org: str, erwartet: dict | None) -> list[str]:
    """Adressen des Postfachs zum angemeldeten Konto, siehe MEHRERE ORGANISATIONEN."""
    import notbetrieb
    roh = eintrag.get("objectSid")
    sid = _sid_text((roh[0] if roh else "") if isinstance(roh, list) else roh)
    konto = notbetrieb.ad_konto_nach_sid(sid) if sid else None
    entra = [a for a in (konto["mail"], konto["upn"]) if a] if konto else []
    mehrere = ews_organisation.mehrere()
    if not mehrere and not konto:
        return _postfach_aus(eintrag)                  # Entra kennt die SID nicht (nie gelesen, nur lokales Konto)
    if not mehrere and not set(entra) & set(bisher := _postfach_aus(eintrag)):
        log.warning("Notbetrieb-Anmeldung: Das AD nennt für dieses Konto %s, es gilt Entra: %s", ", ".join(bisher[:2]) or "nichts",
                 ", ".join(entra))
    if (not konto or (mehrere and organisation_der_domaene(konto["domaene"]) != org)
            or (erwartet is not None and erwartet["sid"] != konto["sid"])):
        log.warning("Notbetrieb-Anmeldung: Das angemeldete Konto (%s) ist nicht das, das Entra zu diesem Namen kennt%s",
                    sid or "ohne SID", ews_organisation.zusatz(org))
        raise AnmeldeFehler(NICHT_ABGEGLICHEN)
    return entra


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


def erreichbar(org: str | None = None) -> tuple[bool, str]:
    """Bereitschaft: Ist der DC verschlüsselt erreichbar (TLS samt Zertifikat)?
    Ohne Anmeldung — die prüft „Anmeldung testen“ mit echtem Konto."""
    org = org or ews_organisation.aktuelle() or ews_organisation.ERSTE
    if not eingerichtet(org):
        return False, "Domänencontroller nicht eingetragen."
    from ldap3.core.exceptions import LDAPException
    try:
        conn = _verbinden(einstellungen(org))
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


def _ldap_pruefen(benutzer: str, passwort: str, e: dict, sid: str = "") -> dict:
    """Bind + eigenes Konto lesen. Gibt die Attribute zurück oder wirft. Mit `sid` bindet die SID statt des Namens
    (siehe ABLAUF), und gesucht wird nach ihr."""
    import ldap3
    from ldap3.core.exceptions import LDAPException
    from ldap3.utils.conv import escape_filter_chars

    anmeldename = sid.upper() if sid else benutzer
    try:
        conn = _verbinden(e, anmeldename, passwort)
    except LDAPException as exc:
        log.warning("Notbetrieb-Anmeldung: LDAP-Fehler: %s", type(exc).__name__)
        raise NichtGeprueft("Domänencontroller nicht erreichbar.") from None
    try:
        if not conn.bind():
            if (getattr(conn, "result", None) or {}).get("result") in _DC_GESTOERT:
                raise NichtGeprueft("Domänencontroller nicht erreichbar.")
            raise AnmeldeFehler(FALSCH)
        wer = _angemeldet_als(conn)
        mit_domaene = "\\" in benutzer
        if mit_domaene and not wer:
            raise AnmeldeFehler("Die Domäne lässt sich nicht prüfen. Melde dich mit deiner E-Mail-Adresse an.")
        if sid:
            filt = f"(objectSid={escape_filter_chars(sid.upper())})"
        elif mit_domaene:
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
    if not eingerichtet():
        return {"ok": False, "error": "Die Notbetrieb-Anmeldung ist nicht eingerichtet."}
    ziel = _ziel(benutzer)                # dasselbe Konto, das _organisation bei mehreren Firmen als `erwartet` nimmt
    # Je Name, je AD-Konto UND je Quelladresse: sonst probiert ein Angreifer ein Kennwort an vielen Namen durch, ohne je
    # einen einzelnen Zähler zu füllen — oder an Adresse und Windows-Namen desselben Kontos mit doppelt so vielen Versuchen.
    konto_schluessel = _drossel_konto(benutzer, ziel)
    drossel = [schluessel] + ([konto_schluessel] if konto_schluessel else []) + ([f"notbetrieb-ip:{quelle}"] if quelle else [])
    for s in drossel:
        if login_drossel.gesperrt(s):
            return {"ok": False, "error": "Zu viele Fehlversuche — bitte kurz warten.",
                    "warten_s": int(login_drossel.sperr_sekunden(s))}
    try:
        org, erwartet = _organisation(benutzer)
        konto = _ldap_pruefen(benutzer, passwort, einstellungen(org), sid=(ziel or {}).get("sid", ""))
        kandidaten = _kandidaten(konto, org, erwartet or ziel)
    except AnmeldeFehler as exc:
        if not isinstance(exc, NichtGeprueft):
            for s in drossel:
                login_drossel.fehlversuch(s)
            import aenderungsprotokoll
            aenderungsprotokoll.buendeln("Zugang", "Notfall-Anmeldung abgewiesen", quelle, benutzer)
        log.info("Notbetrieb-Anmeldung abgewiesen: %s (%s)", benutzer, exc)
        return {"ok": False, "error": str(exc)}
    for s in drossel[:-1] if quelle else drossel:
        login_drossel.erfolg(s)
    for kandidat in kandidaten:
        zugriff = notbetrieb_rechte.zugriff(kandidat)
        if zugriff:
            log.info("Notbetrieb-Anmeldung: %s → %s (%s Postfächer)", benutzer, zugriff[0]["postfach"],
                     len(zugriff))
            return {"ok": True, "benutzer": benutzer, "postfach": zugriff[0]["postfach"], "zugriff": zugriff}
    log.info("Notbetrieb-Anmeldung: %s angemeldet, aber kein Postfach in Exchange Online", benutzer)
    return {"ok": False, "angemeldet": True,
            "error": "Angemeldet — zu diesem Konto gibt es aber kein Postfach in Exchange Online "
                     "(liegt es noch im lokalen Exchange?)."}
