"""Unter welcher Adresse ist dieses Gateway von aussen erreichbar?

WOZU
----
Beantworten mehrere Stellen diese Frage unabhaengig, mit verschiedenen Quellen
und Rangfolgen, widersprechen sie sich: Ein Gateway mit PUBLIC_HOSTNAME, aber
ohne GATEWAY_EXTERNAL_URL und LE_DOMAIN, baute dann im Zeitplaner
`https://localhost:8080/smime/renew/<token>` — und genau diese Adresse ginge per
Mail an Postfachinhaber, die ihr Zertifikat erneuern sollen. Fuer den
Empfaenger ein toter Link, waehrend die Anmeldung denselben Rechner korrekt
fand.

DIE EINE RANGFOLGE
------------------
1. `ADDIN_BASE_URL`   — die vom Betreiber gesetzte kanonische Aussenadresse,
                        vollstaendig mit Schema und ohne Port. Hat ueberall
                        Vorrang, auch bei der Anmeldung.
2. `PUBLIC_HOSTNAME`  — der im Assistenten hinterlegte oeffentliche Name.
3. `LE_DOMAIN`        — die Domain des Zertifikats; wer eines ausstellen liess,
                        ist unter diesem Namen erreichbar.
4. `https://localhost:<Port>` — nur noch Notbehelf.

⚠️ Nie einen Port anhaengen: 8080 ist der Port INNERHALB des Containers,
aussen wird 443 ausgeliefert (docker-compose bildet 443 auf 8080 ab). Ein
`:8080` in einer Rueckadresse fuehrt bei der Anmeldung zu AADSTS50011. Wer
aussen einen abweichenden Port braucht, setzt ihn in `ADDIN_BASE_URL` mit.

`GATEWAY_EXTERNAL_URL` ist entfallen; ein vorhandener Wert wird beim Start nach
`ADDIN_BASE_URL` uebernommen, sofern die leer ist (siehe settings_store).
"""
from __future__ import annotations

import re
import socket
import threading

import settings_store


def _mit_schema(name: str) -> str:
    name = name.strip().rstrip("/")
    if name.startswith(("http://", "https://")):
        return name
    return f"https://{name}"


def konfiguriert() -> str | None:
    """Die Adresse, die der Betreiber ausdruecklich als Aussenadresse gesetzt hat.

    Nur `ADDIN_BASE_URL` und `PUBLIC_HOSTNAME` — beides Angaben, die genau diesen
    Zweck haben. `None`, wenn keine davon gesetzt ist.

    ⚠️ Fuer Rueckadressen der Anmeldung ist das die einzige zulaessige Quelle:
    Sie muss Zeichen fuer Zeichen mit dem uebereinstimmen, was in der
    Anwendungsregistrierung hinterlegt ist, sonst AADSTS50011. Ist nichts
    gesetzt, gehoert dort der oertliche Einrichtungsweg hin (HTTP auf
    localhost) — nicht etwa `LE_DOMAIN`, die niemand dort eingetragen hat.
    """
    for schluessel in ("ADDIN_BASE_URL", "PUBLIC_HOSTNAME"):
        wert = (settings_store.get(schluessel) or "").strip()
        if wert:
            return _mit_schema(wert)
    return None


def ehlo_hostname() -> str | None:
    """Reiner öffentlicher Hostname für den EHLO/HELO-Namen ausgehender
    SMTP-Verbindungen (Reinject-Smarthost und 587-Submission).

    Aus `PUBLIC_HOSTNAME` (Setup-Wizard „Öffentlicher Hostname"), auf den reinen
    Host reduziert (ohne Schema, Pfad, Port). `None`, wenn nicht gesetzt — dann
    nimmt smtplib seinen Default (im Container die interne Docker-IP, die im
    Empfänger-Trace als `[172.x.x.x]` auftaucht). Ein FQDN dort ist sauberer.
    """
    roh = (settings_store.get("PUBLIC_HOSTNAME") or "").strip()
    if not roh:
        return None
    roh = roh.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0].strip()
    return roh or None


_NAMENSTEIL = re.compile(r"(?!-)[a-z0-9-]{1,63}(?<!-)")


def hostname_lesen(text: str) -> str:
    """Eingetippter öffentlicher Hostname → reiner Name („https://sig.example.com/“ → „sig.example.com“, Umlaute als Punycode).
    ValueError mit Text für den Administrator, wenn daraus kein Name wird, für den es ein Zertifikat geben kann."""
    roh = (text or "").strip().lower().split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0].rstrip(".")
    try:
        name = roh.encode("idna").decode("ascii")
    except UnicodeError:
        name = ""
    teile = name.split(".")
    if len(teile) < 2 or len(name) > 253 or teile[-1].isdigit() or not all(_NAMENSTEIL.fullmatch(t) for t in teile):
        raise ValueError("Das ist kein vollständiger Hostname. Erwartet wird ein Name wie sig.example.com, "
                         "ohne Leerzeichen und keine IP-Adresse.")
    return name


# ── EHLO-Name ausgehender Verbindungen ───────────────────────────────────────
#
# smtplib fragt ohne `local_hostname` bei JEDER Verbindung socket.getfqdn() — auf
# Hosts mit langsamer Namensauflösung Sekunden bis über eine halbe Minute. Der Name
# wird deshalb höchstens einmal je Prozess bestimmt und gemerkt.
FALLBACK_ZEITGRENZE = 3.0
_fallback_name: str | None = None
_fallback_sperre = threading.Lock()


def _adressliteral() -> str:
    """„[ip]“ wie smtplib, wenn kein Name mit Punkt zu finden ist — ohne Namensauflösung
    des Rechners im Netz (gethostbyname des eigenen Namens kommt aus /etc/hosts)."""
    try:
        return "[%s]" % socket.gethostbyname(socket.gethostname())
    except OSError:
        return "[127.0.0.1]"


def _fallback_bestimmen() -> str:
    """getfqdn() EINMAL, in einem Faden mit Zeitgrenze; ohne Antwort in der Frist
    oder ohne Punkt im Ergebnis das Adressliteral. Der Faden darf weiterlaufen."""
    ergebnis: list[str] = []
    faden = threading.Thread(target=lambda: ergebnis.append(socket.getfqdn()),
                             name="ehlo-fqdn", daemon=True)
    faden.start()
    faden.join(FALLBACK_ZEITGRENZE)
    name = (ergebnis[0] if ergebnis else "").strip().lower()
    return name if "." in name else _adressliteral()


def ehlo_fallback() -> str:
    """Name ohne konfigurierten öffentlichen Hostnamen — einmal je Prozess bestimmt."""
    global _fallback_name
    if _fallback_name is None:
        with _fallback_sperre:
            if _fallback_name is None:
                _fallback_name = _fallback_bestimmen()
    return _fallback_name


def ehlo_name() -> str:
    """EHLO-/HELO-Name für ausgehende SMTP-Verbindungen: der öffentliche Hostname,
    sonst der einmal bestimmte Rückfall. Nie eine Auflösung je Verbindung — immer als
    `local_hostname=` übergeben, nie `None` (dann ruft smtplib getfqdn())."""
    return ehlo_hostname() or ehlo_fallback()


def vorwaermen() -> None:
    """Rückfall im Hintergrund bestimmen, damit die erste Verbindung nicht wartet."""
    if not ehlo_hostname():
        threading.Thread(target=ehlo_fallback, name="ehlo-vorwaermen", daemon=True).start()


def basis() -> str:
    """Aussenadresse fuer Verweise, die per Mail hinausgehen — immer eine Adresse.

    Wie `konfiguriert()`, zusaetzlich `LE_DOMAIN`: Wer ein Zertifikat auf eine
    Domain ausstellen liess, ist unter diesem Namen erreichbar. Fuer einen Link
    in einer Mail ist das ein brauchbarer Anhaltspunkt, fuer eine Rueckadresse
    der Anmeldung nicht.
    """
    gesetzt = konfiguriert()
    if gesetzt:
        return gesetzt

    domain = (settings_store.get("LE_DOMAIN") or "").strip()
    if domain:
        return _mit_schema(domain)

    import config
    return f"https://localhost:{config.WEBUI_PORT}"
