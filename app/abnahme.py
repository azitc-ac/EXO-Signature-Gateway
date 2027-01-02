"""Ist diese Installation betriebsbereit? — die Abnahme.

ZWECK
-----
Die Abnahme legt fest, WANN eine Installation fertig eingerichtet ist.

WAS DIESE PRÜFUNG ANDERS MACHT
------------------------------
Es gibt bereits zwei Sorten von Prüfungen, und beide beantworten die Frage
nicht:

  `setup_wizard.verify_*`   prüft EINZELSCHRITTE der Einrichtung — ist der
                            Connector da, sind die Regeln angelegt. Wer alle
                            Häkchen hat, weiss trotzdem nicht, ob Post
                            durchläuft.
  `health_check`            prüft JE POSTFACH — Zertifikat, Schlüssel,
                            Vorlage. Sagt nichts über die Anlage als Ganzes.

Hier steht die Anlage im Mittelpunkt, und zwar entlang der ZUSAGEN des
Produkts: erreichbar, anmeldbar, Post kommt an, Post wird bearbeitet, Post geht
zurück, Verwaltung wird benachrichtigt.

WORAUF SICH EIN ERGEBNIS STÜTZT
Jeder Punkt sagt, worauf er sich stützt, und nennt ausdrücklich, was er NICHT
abdeckt. Was nicht geprüft werden konnte, heißt `unbekannt`, nicht `ok`.

Was diese Prüfung grundsätzlich nicht kann: bestätigen, dass eine echte
Nachricht signiert beim Empfänger ankommt. Dafür braucht es einen Versand;
diese Prüfung schickt keine Testnachricht.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)

OK = "ok"
OFFEN = "offen"
UNBEKANNT = "unbekannt"          # nicht prüfbar — ausdrücklich kein „ok"
ENTFAELLT = "entfaellt"          # in dieser Betriebsart ohne Bedeutung


# `deckt_nicht` („Nicht geprüft: …“ in der Oberfläche) NUR, wenn im Einzelfall
# etwas nicht prüfbar war oder eine echte, benennbare Lücke bleibt — nie als
# Dauerfloskel („zeigt erst der Betrieb“) — sonst liest sich die Abnahme wie
# eine Mängelliste ohne Aussicht.
# tests/test_abnahme_ton.py.
from texte import zahl as _zahl, wort as _wort   # noqa: E402  (gemeinsam, siehe texte.py)


def _punkt(name: str, zustand: str, befund: str = "", zu_tun: str = "",
           deckt_nicht: str = "") -> dict:
    return {"name": name, "zustand": zustand, "befund": befund,
            "zu_tun": zu_tun, "deckt_nicht": deckt_nicht}


import secrets as _secrets
import fristen

# Einmal je Prozess erzeugtes Token. Wird über /health ausgeliefert; die
# Abnahme ruft den öffentlichen Namen auf und prüft, ob GENAU dieses Token
# zurückkommt — damit ist die Bindung „Name → diese Instanz" bewiesen, ohne die
# eigene öffentliche IP zu kennen (umgeht das IMDS-Loch bei Standard-SKU-IPs).
_ECHO_TOKEN = _secrets.token_hex(16)


def echo_token() -> str:
    return _ECHO_TOKEN


def _oeffentliche_ip() -> str | None:
    """Öffentliche IP dieses Gateways, best effort über Azure IMDS.

    ⚠️ Bei Standard-SKU-Public-IPs liefert IMDS dieses Feld leer — deshalb ist
    das nur der erste billige Versuch, nicht der Beweis."""
    import azure_imds
    return azure_imds.public_ip()


def _oeffentliche_ip_extern() -> str | None:
    """Öffentliche IP über einen externen Echo-Dienst — greift, wo IMDS leer
    bleibt (Standard-SKU). Kurzer Timeout, mehrere Dienste als Rückfall."""
    import urllib.request
    for url in ("https://api.ipify.org", "https://checkip.amazonaws.com",
                "https://ifconfig.me/ip"):
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:   # noqa: S310
                ip = resp.read().decode().strip()
            if ip and ("." in ip or ":" in ip):
                return ip
        except Exception:                                          # noqa: BLE001
            continue
    return None


def _self_fetch_bestaetigt(basis: str) -> bool:
    """Ruft den öffentlichen Namen auf und prüft das Echo-Token.

    Kehrt der eigene Token zurück, führt der Name nachweislich zu DIESER
    Instanz. Schlägt der Abruf fehl (Hairpin-NAT, Cert noch nicht gültig),
    heißt das NICHT „falsch" — dann greift der IP-Vergleich als Rückfall."""
    import json
    import urllib.error
    import urllib.request
    url = basis.rstrip("/") + "/health"
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:       # noqa: S310
            data = json.loads(resp.read().decode())
        return data.get("echo") == _ECHO_TOKEN
    except urllib.error.HTTPError as e:
        # /health antwortet 503, wenn der SMTP-Listener nicht bindet — das echo
        # steht auch dann im Rumpf. Für den Namensabgleich zählt nur das Token.
        try:
            return json.loads(e.read().decode()).get("echo") == _ECHO_TOKEN
        except Exception:                                          # noqa: BLE001
            return False
    except Exception:                                              # noqa: BLE001
        return False


def _dns_adressen(name: str) -> list[str]:
    """Alle IPs, auf die ein Name auflöst — leere Liste, wenn er nicht auflöst."""
    import socket
    try:
        infos = socket.getaddrinfo(name, None)
    except OSError:
        return []
    return sorted({i[4][0] for i in infos})


def _aussenadresse() -> dict:
    import aussenadresse
    from urllib.parse import urlparse
    basis = aussenadresse.konfiguriert()
    if not basis:
        return _punkt(
            "Von außen erreichbar", OFFEN,
            "Weder eine Außenadresse noch ein öffentlicher Name ist hinterlegt.",
            "Unter Einrichtung den öffentlichen Namen eintragen — sonst zeigen "
            "Anmelde-Rückadressen und Links in Mails ins Leere.")
    host = urlparse(basis).hostname or basis
    adressen = _dns_adressen(host)
    if not adressen:
        return _punkt(
            "Von außen erreichbar", OFFEN,
            f"{basis} — der Name löst nicht auf.",
            f"Einen DNS-Eintrag für {host} auf die öffentliche IP dieses "
            "Gateways setzen; sonst ist es von außen nicht erreichbar.")
    # Stärkster Beweis: über den öffentlichen Namen zurück zu dieser Instanz.
    if _self_fetch_bestaetigt(basis):
        return _punkt("Von außen erreichbar", OK,
                      f"{host}: über den öffentlichen Namen erreichbar und führt "
                      "nachweislich zu diesem Gateway")
    # Sonst: öffentliche IP ermitteln (IMDS, dann externer Echo) und vergleichen.
    eigene = _oeffentliche_ip() or _oeffentliche_ip_extern()
    if eigene and eigene in adressen:
        return _punkt("Von außen erreichbar", OK,
                      f"{host} → {eigene} (zeigt auf dieses Gateway)")
    if eigene:
        return _punkt(
            "Von außen erreichbar", OFFEN,
            f"{host} zeigt auf {', '.join(adressen)}, dieses Gateway hat aber "
            f"{eigene}.",
            "Den DNS-Eintrag auf die öffentliche IP dieses Gateways umstellen.")
    return _punkt(
        "Von außen erreichbar", OK, f"{host} → {', '.join(adressen)}",
        deckt_nicht="Ob diese Adresse zu genau diesem Gateway gehört, ließ sich "
                    "nicht bestätigen (Selbstabruf und öffentliche IP nicht "
                    "möglich).")


def _tls() -> dict:
    from pathlib import Path
    import config
    cert = Path(config.SMTP_TLS_CERT)
    if not cert.exists():
        return _punkt("TLS-Zertifikat", OFFEN, "Keine Zertifikatsdatei vorhanden.",
                      "Einrichtung → TLS-Zertifikat: ein Zertifikat über Let's Encrypt beziehen.")
    try:
        from cryptography import x509
        from datetime import datetime, timezone
        c = x509.load_pem_x509_certificate(cert.read_bytes())
        rest = (c.not_valid_after_utc - datetime.now(timezone.utc)).days
    except Exception as exc:
        return _punkt("TLS-Zertifikat", UNBEKANNT, f"nicht lesbar: {exc}"[:120],
                      "Datei prüfen — ein unlesbares Zertifikat bedeutet keine "
                      "gesicherte Verbindung.")
    # Dieselbe Schwelle wie die automatische Erneuerung: Ist sie erreicht und
    # das Zertifikat noch alt, hat die Erneuerung nicht gegriffen. Eine feste
    # Schwelle hier neben LE_RENEW_DAYS in der Übersicht ergäbe zwei Antworten
    # auf dieselbe Frage.
    import settings_store
    schwelle = fristen.tage("LE_RENEW_DAYS")
    if rest <= 0:
        return _punkt("TLS-Zertifikat", OFFEN, f"abgelaufen seit {-rest} Tagen — die "
                      "Zustellung ans Gateway kann scheitern (450 4.4.317), ausgehende "
                      "Post bleibt hängen.",
                      "Einrichtung → TLS-Zertifikat: sofort erneuern.")
    if rest <= schwelle:
        return _punkt("TLS-Zertifikat", OFFEN, f"läuft in {rest} Tagen ab — die "
                      "automatische Erneuerung hätte bis hierhin greifen müssen.",
                      "Einrichtung → TLS-Zertifikat: Erneuerung prüfen.")
    return _punkt("TLS-Zertifikat", OK, f"gültig, noch {rest} Tage")


# Warnschwelle für die Zertifikate des SMTP-Listeners (Tage). Fest, nicht LE_RENEW_DAYS: Ein separat
# hinterlegtes Zertifikat erneuert keine Automatik, und die Schwelle der Erneuerung beschreibt nur das
# gemeinsame.
LISTENER_ABLAUF_TAGE = 14


def _listener_zertifikate() -> dict:
    """Läuft das separate Zertifikat des SMTP-Listeners ab (oder ist es nicht lesbar)?
    Das gemeinsame Zertifikat deckt `_tls` samt Erneuerung ab — ein Befund, eine Aufgabe: Diese Prüfung meldet
    nur Kandidaten, die `_tls` nicht liest. Dieselbe Kandidatenliste wie der Listener (`smtp_cert.kandidaten`)."""
    from pathlib import Path
    from datetime import datetime, timezone
    import smtp_cert
    name = "Listener-Zertifikate"
    kandidaten = [k for k in smtp_cert.kandidaten() if k[0] == "separat"]
    if not kandidaten:
        return _punkt(name, OK, "Kein separates Zertifikat hinterlegt (das gemeinsame prüft „TLS-Zertifikat“).")
    from cryptography import x509
    probleme, ok = [], []
    for rolle, cert, _key in kandidaten:
        try:
            c = x509.load_pem_x509_certificate(Path(cert).read_bytes())
            rest = (c.not_valid_after_utc - datetime.now(timezone.utc)).days
        except Exception as exc:                                  # noqa: BLE001
            probleme.append(f"{rolle}: nicht lesbar ({exc})"[:120])
            continue
        if rest <= 0:
            probleme.append(f"{rolle}: abgelaufen seit {-rest} Tagen")
        elif rest <= LISTENER_ABLAUF_TAGE:
            probleme.append(f"{rolle}: läuft in {rest} Tagen ab")
        else:
            ok.append(f"{rolle}: noch {rest} Tage")
    if probleme:
        return _punkt(name, OFFEN, "; ".join(probleme + ok) + ".",
                      "Einstellungen → Mailfluss → „SMTP-Zertifikat (separat)“: neues Zertifikat hinterlegen "
                      "oder das separate entfernen (dann gilt das gemeinsame), danach neu starten.")
    return _punkt(name, OK, "; ".join(ok))


def _tls_neustart() -> dict:
    """Bedient der Dienst das Zertifikat, das auf der Platte liegt? Nach jeder
    Ausstellung wirkt das neue erst mit dem Neustart (tls_stand)."""
    import tls_stand
    name = "TLS-Zertifikat in Betrieb"
    st = tls_stand.stand()
    if not st["datei"]:
        return _punkt(name, ENTFAELLT, "Es ist noch kein lesbares Zertifikat hinterlegt.")
    if not st["neustart_noetig"]:
        return _punkt(name, OK, "Der Dienst bedient das abgelegte Zertifikat.")
    d = st["datei"] or {}
    bis = (d.get("not_after") or "")[:10]
    return _punkt(name, OFFEN,
                  "Ein neues Zertifikat (" + ", ".join(d.get("namen") or []) +
                  (f", gültig bis {bis}" if bis else "") + ") liegt bereit; "
                  "ausgeliefert wird bis zum Neustart das alte.",
                  "Einrichtung → TLS-Zertifikat: „Jetzt neu starten“.")


def _anmeldung() -> dict:
    import settings_store
    admins = settings_store.get("ADMIN_USERS") or []
    if admins:
        return _punkt("Anmeldung möglich", OK, f"{_zahl(len(admins), 'Entra-Konto', 'Entra-Konten')} zugelassen")
    return _punkt(
        "Anmeldung möglich", OFFEN, "Kein Entra-Konto zugelassen.",
        "Mindestens ein Konto eintragen. Der lokale Notfallzugang bleibt "
        "bestehen, ist aber kein Dauerzustand.")


def _exchange() -> dict:
    import graph_client
    # Frisch, nicht aus dem Cache — sonst fehlt eine eben erteilte Rolle bis zum
    # Ablauf des Tokens (berechtigungen.graph_rollen, gleicher Grund).
    token = graph_client.frisches_app_token()
    if not token:
        return _punkt("Exchange erreichbar", OFFEN, "Keine Graph-Zugangsdaten.",
                      "Einrichtung durchlaufen — ohne Graph kann das Gateway "
                      "weder lesen noch zustellen.")
    # Soll aus der EINEN Liste, aus der auch der Antrag entsteht
    # (berechtigungen.status ← setup_wizard._GRAPH/_EXO_PERMISSION_SPECS). Ein
    # fester Auszug hier könnte OK melden, obwohl etwa MailboxSettings.ReadWrite
    # (Abwesenheit) oder Calendars.Read fehlen.
    import berechtigungen
    liste = berechtigungen.status()
    unbekannt = sorted({b["api"] for b in liste if b["erteilt"] is None})
    if "Graph" in unbekannt:
        return _punkt("Exchange erreichbar", UNBEKANNT, "Zugangsdaten vorhanden",
                      "Die erteilten Berechtigungen ließen sich aus dem Token nicht lesen.")
    fehlt = sorted({b["name"] for b in liste if b["erteilt"] is False and b["benoetigt"]})
    exo_hinweis = ("Exchange-Rollen — kein Exchange-Token erhalten."
                   if "Exchange" in unbekannt else "")
    if fehlt:
        return _punkt(
            "Exchange erreichbar", OFFEN,
            f"Zugangsdaten vorhanden, aber Berechtigung fehlt: {', '.join(fehlt)}.",
            "Einrichtung → „Fehlende Berechtigungen erteilen“ (Admin-Anmeldung).")
    return _punkt(
        "Exchange erreichbar", OK,
        f"Zugangsdaten und alle {sum(1 for b in liste if b['benoetigt'])} benötigten "
        "Graph- und Exchange-Berechtigungen vorhanden",
        deckt_nicht=exo_hinweis)


def _postfaecher() -> dict:
    import settings_store
    cfg = settings_store.get("MAILBOX_CONFIG") or {}
    aktiv = [k for k, v in cfg.items() if v.get("sig") or v.get("smime")]
    if not aktiv:
        return _punkt(
            "Postfächer aktiviert", OFFEN, "Kein Postfach aktiviert.",
            "Ohne aktiviertes Postfach läuft ALLE Post unverändert durch — das "
            "Gateway tut dann nichts.")
    return _punkt("Postfächer aktiviert", OK, _zahl(len(aktiv), "Postfach", "Postfächer"))


def _rueckweg() -> dict:
    import settings_store
    modus = settings_store.reinject_mode()   # normalisiert die Altnamen imap/smtp587 → graph_plus
    if modus == "smtp":
        ziel = (settings_store.get("EXO_SMARTHOST") or "").strip()
        if not ziel:
            return _punkt("Post geht an Exchange zurück", OFFEN,
                          "Modus SMTP, aber kein Smarthost hinterlegt.",
                          "Einrichtung: Exchange-Connector anlegen.")
        return _punkt("Post geht an Exchange zurück", OK,
                      f"per SMTP-Smarthost ({ziel})")
    if modus == "graph_plus":
        # Graph++ = Graph als Hauptweg; IMAP nur für eingehende S/MIME-Post,
        # 587 nur für gemischte Empfänger.
        return _punkt(
            "Post geht an Exchange zurück", OK,
            "per Graph (sendMail); IMAP nur für eingehende S/MIME-Post, 587 nur für gemischte Empfänger")
    return _punkt("Post geht an Exchange zurück", OK, "per Graph (sendMail)")


def _vorlage_standard_doppelt() -> dict:
    """Heißt eine eigene Vorlage „Standard“? Seit v1.12.113 zeigt die Oberfläche
    die Standardvorlage (intern „default“) als „Standard“ — eine eigene Vorlage
    gleichen Namens stünde dann zweimal ununterscheidbar in jeder Auswahl. Neu
    anlegen lässt sich der Name nicht mehr (signature_engine.name_reserviert);
    diese Prüfung findet den Bestand. Nur lokal."""
    import os
    import config
    name = "Keine eigene Vorlage namens „Standard“"
    try:
        dateien = os.listdir(config.TEMPLATE_DIR)
    except OSError:
        return _punkt(name, ENTFAELLT, "Vorlagenverzeichnis nicht lesbar.")
    treffer = sorted(d[:-5] for d in dateien
                     if d.lower().endswith(".html") and d[:-5].lower() == "standard")
    if not treffer:
        return _punkt(name, OK, "Der Name „Standard“ gehört allein der Standardvorlage.")
    return _punkt(name, OFFEN,
                  f"Die eigene Vorlage „{treffer[0]}“ heißt so wie die Standardvorlage "
                  "und ist in den Auswahllisten nicht von ihr zu unterscheiden.",
                  "Signaturen → Vorlage öffnen → „Umbenennen“ (z. B. in „Standard-eigen“).")


def _nachrichten_vorgabe() -> dict:
    """Eigene Fassung einer Nachricht an Postfachinhaber oder externe Empfänger, deren mitgelieferter Text seither
    überarbeitet wurde? Eigene Texte ändert das Gateway nie selbst — nur der Betreiber weiß, ob sie noch stimmen."""
    import usermail
    name = "Eigene Nachrichtentexte passen zur mitgelieferten Fassung"
    offen = [usermail.VORLAGEN[k]["anzeige"] for k in usermail.VORLAGEN if usermail.vorgabe_neuer(k)]
    if not offen:
        return _punkt(name, OK, "Keine eigene Fassung ist älter als der mitgelieferte Text.")
    return _punkt(name, OFFEN,
                  "Mitgelieferter Text überarbeitet, deine eigene Fassung gilt weiter: " + "; ".join(offen) + ".",
                  "Signaturen → Nachricht mit dem Zusatz „mitgelieferter Text neu“ wählen → „Mitgelieferten Text laden“ und "
                  "speichern, oder „Eigene Fassung behalten“.")


def _portal_zustellung() -> dict:
    """Portal: Benachrichtigung aufgegeben, oder eine Antwort liegt nicht nachweislich im Postfach?"""
    import portal_zustellung
    name = "Nachrichten und Antworten des E-Mail-Portals sind zugestellt"
    offen = portal_zustellung.probleme()
    if not offen:
        return _punkt(name, OK, "Keine offene Zustellung.")
    antworten = sum(1 for a in offen if a["art"] == portal_zustellung.ANTWORT)
    rest = len(offen) - antworten
    teile = []
    if antworten:
        teile.append(f"{antworten} Antwort{'en' if antworten != 1 else ''} aus dem E-Mail-Portal "
                     f"{'liegen' if antworten != 1 else 'liegt'} nicht nachweislich im Postfach des Absenders")
    if rest:
        teile.append(f"{rest} Benachrichtigung{'en' if rest != 1 else ''} an Empfänger "
                     f"{'waren' if rest != 1 else 'war'} nicht zustellbar, der Absender ist informiert")
    return _punkt(name, OFFEN, "; ".join(teile) + ".", "S/MIME → Sicheres E-Mail-Portal: die Einträge ansehen.")


def _signaturvorlage() -> dict:
    """Gibt es überhaupt eine Signaturvorlage mit Inhalt?

    Ein *Signature* Gateway ohne Vorlage hängt eine LEERE Signatur an und meldet
    trotzdem „verarbeitet". Ohne diesen Punkt wäre „bereit" für das Kernfeature
    trügerisch."""
    import os
    import config
    import signature_engine
    vorhanden = []
    for name in signature_engine.list_templates("signatur"):
        html_datei, _ = signature_engine._resolve_template_names(name)
        pfad = os.path.join(config.TEMPLATE_DIR, html_datei)
        try:
            if os.path.getsize(pfad) > 0:
                vorhanden.append(name)
        except OSError:
            pass
    if not vorhanden:
        return _punkt(
            "Signaturvorlage vorhanden", OFFEN,
            "Keine Signaturvorlage mit Inhalt — jede Mail liefe mit LEERER "
            "Signatur durch.",
            "Unter „Signaturen“ eine Vorlage anlegen (der Baukasten bringt "
            "Beispiele mit).")
    return _punkt("Signaturvorlage vorhanden", OK,
                  f"{_zahl(len(vorhanden), 'Vorlage', 'Vorlagen')}: {', '.join(sorted(vorhanden))}"[:200])


def _anmeldenachweis() -> dict:
    """Meldet sich das Gateway mit dem Zertifikat an — und ist kein Client
    Secret mehr übrig? Ältere Installationen können aus erneuten Anmeldungen in
    „Entra App-Registrierung“ noch Secrets mit Laufzeit bis 2099 haben; die Prüfung meldet sie."""
    import graph_client
    import setup_wizard
    name = "Anmeldung der App per Zertifikat"
    if graph_client.zertifikat_nachweis() is None:
        return _punkt(name, OFFEN, "Kein lesbares Auth-Zertifikat (auth.pfx).",
                      "Einrichtung → Entra App-Registrierung → „Erneut anmelden“.")
    if setup_wizard.secret_vorhanden():
        return _punkt(name, OFFEN, "Es ist noch ein Client Secret hinterlegt.",
                      "Einrichtung → Entra App-Registrierung → „Erneut anmelden“. Danach "
                      "löscht das Gateway die Secrets, sobald Entra das Zertifikat "
                      "annimmt (einige Minuten). Steht CLIENT_SECRET in der .env, dort "
                      "entfernen.")
    return _punkt(name, OK, "Zertifikat, kein Secret in den Einstellungen")


def _smime_schluessel() -> dict:
    """Liegen S/MIME-Privatschlüssel im Klartext auf der Platte?

    Gemessen an den DATEIEN, nicht an der Einstellung: Ein gesetztes Passwort
    sagt nichts über Schlüssel, die vorher abgelegt wurden. Schlüssel in Azure
    Key Vault liegen gar nicht hier und zählen deshalb nicht."""
    import settings_store
    import smime_store
    name = "S/MIME-Schlüssel verschlüsselt abgelegt"
    roh = smime_store.unverschluesselte_schluessel()
    if not roh:
        return _punkt(name, OK, "Kein Privatschlüssel liegt im Klartext.")
    anzahl = f"{_zahl(len(roh), 'Schlüsseldatei liegt', 'Schlüsseldateien liegen')} im Klartext."
    weg = "Einstellungen → S/MIME → Schlüsselablage: "
    if settings_store.get("SMIME_KEY_ENCRYPT") is False:
        return _punkt(name, OFFEN, anzahl + " Die Verschlüsselung ist abgeschaltet.",
                      weg + "„Private Schlüssel verschlüsseln“ einschalten und ein Passwort setzen.")
    if smime_store.schluessel_passwort():
        return _punkt(name, OFFEN, anzahl + " Ein Passwort ist gesetzt.",
                      "Gateway neu starten — beim Start werden sie verschlüsselt.")
    return _punkt(
        name, OFFEN, anzahl + " Es ist kein Passwort gesetzt.",
        weg + "Passwort setzen; das Gateway verschlüsselt dann alle Schlüssel neu. "
        "Notiere es außerhalb des Gateways. Es schützt Schlüsseldateien, die "
        "einzeln abhandenkommen, nicht ein vollständiges Backup (das die "
        "Einstellungen mit enthält). Am stärksten schützt Azure Key Vault: "
        "Dort verlassen die Schlüssel den Tresor nicht.")


def _admin_passwort() -> dict:
    """Gilt für die Weboberfläche noch das Auslieferungs-Kennwort?"""
    from webui.hilfen import _password_change_required
    name = "Admin-Kennwort geändert"
    if not _password_change_required():
        return _punkt(name, OK, "Ein eigenes Kennwort ist gesetzt.")
    return _punkt(name, OFFEN,
                  "Für die Weboberfläche gilt noch das Auslieferungs-Kennwort.",
                  "Einrichtung → Adminzugang sichern: ein eigenes Kennwort setzen.")


def _update_dienst() -> dict:
    """Läuft der Update-Dienst des Hosts (exo-gateway-updater)? Ohne ihn wirkt
    „Jetzt aktualisieren“ unter Einstellungen → Betrieb nicht. Installationen nach dem
    Schnellstart der Docker-Anleitung vor v1.14.5 haben ihn nicht; nur die
    Azure-Vorlage richtete ihn ein.
    Lokal geprüft am Heartbeat, den der Dienst jede Minute in data/ schreibt."""
    import updater
    name = "Update-Dienst läuft"
    if updater.watcher_ok():
        if updater.dienst_veraltet():
            return _punkt(name, OFFEN,
                          "Auf dem Host läuft noch ein älterer Update-Dienst. " + updater.dienst_fehlt(),
                          "Auf dem Host im Installationsverzeichnis: "
                          "sudo bash install-update-watcher.sh")
        return _punkt(name, OK, "Der Update-Dienst des Hosts meldet sich regelmäßig.")
    return _punkt(name, OFFEN,
                  "Vom Update-Dienst des Hosts kam seit mehr als "
                  f"{updater.HEARTBEAT_MAX_AGE_S // 60} Minuten kein Lebenszeichen; "
                  "„Jetzt aktualisieren“ wirkt so nicht.",
                  "Auf dem Host im Installationsverzeichnis: "
                  "sudo bash install-update-watcher.sh",
                  deckt_nicht="ob der Dienst Updates fehlerfrei ausführt")


def _daten_getrennt() -> dict:
    """Liegen data/, certs/ und templates/ neben dem Programmordner statt darin (tools/daten_trennung.py, ab 1.20.0)?
    Dann tauscht ein Update oder „Zurück“ nur das Programm. Den Zustand schreibt der Update-Dienst des Hosts in
    data/.daten-trennung; aus dem Container lässt sich der Host-Pfad nicht sicher feststellen."""
    import json
    from pathlib import Path
    import config
    import updater
    name = "Daten getrennt vom Programm"
    try:
        stand = json.loads((Path(config.DATA_DIR) / ".daten-trennung").read_text(encoding="utf-8"))
        zustand, text = stand.get("zustand"), str(stand.get("text") or "")
    except (OSError, ValueError, AttributeError):
        zustand, text = None, ""
    if zustand == "getrennt":
        return _punkt(name, OK, text)
    if zustand == "start_gescheitert":
        return _punkt(name, OFFEN, text, "Sieh auf dem Host nach, warum das Gateway nicht startet, und starte danach den "
                                         "Update-Dienst neu: sudo systemctl restart exo-gateway-updater")
    if zustand == "blockiert":
        return _punkt(name, OFFEN, text + " Das Gateway läuft mit den Daten im Programmordner weiter.",
                      "Behebe den genannten Grund auf dem Host und starte danach den Update-Dienst neu: "
                      "sudo systemctl restart exo-gateway-updater")
    if not updater.watcher_ok() or updater.stufe() < 8:
        return _punkt(name, OFFEN, "Die Daten liegen noch im Programmordner. Das erledigt der Update-Dienst, sobald er "
                                   "in der aktuellen Fassung läuft.",
                      "Auf dem Host im Installationsverzeichnis: sudo bash install-update-watcher.sh")
    return _punkt(name, OFFEN, "Der Update-Dienst hat noch keinen Zustand gemeldet. " + text,
                  "Starte den Update-Dienst neu: sudo systemctl restart exo-gateway-updater")


def _tls_rueckweg() -> dict:
    """Kann der Rückweg das TLS-Zertifikat der Gegenstelle prüfen (v1.10.112)?

    Offen, solange ein Weiterleitungsziel die TLS-Einstellung nur aus der
    Migration hat (`tls_uebernommen`, ohne Prüfung) oder der Exchange-Smarthost
    als IP-Adresse eingetragen ist — dann scheitert die Hostnamenprüfung.
    """
    import config
    import domain_routing
    import settings_store
    import tls_ausgehend
    name = "TLS-Rückweg mit Zertifikatsprüfung"
    offen = []
    smarthost = config.EXO_SMARTHOST or settings_store.get("EXO_SMARTHOST") or ""
    if smarthost and tls_ausgehend.ist_ip(smarthost):
        offen.append(f"Der Exchange-Smarthost ist als IP-Adresse eingetragen ({smarthost}); "
                     "das Zertifikat lautet auf einen Namen, die Zustellung über SMTP scheitert")
    uebernommen = sorted(zid for zid, t in domain_routing.ziele().items()
                         if isinstance(t, dict) and t.get("tls_uebernommen"))
    if uebernommen:
        offen.append((_wort(len(uebernommen), "Weiterleitungsziel ", "Weiterleitungsziele "))
                     + ", ".join(uebernommen)
                     + _wort(len(uebernommen), " läuft", " laufen")
                     + " noch ohne Zertifikatsprüfung, wie vor dem Update")
    if not offen:
        return _punkt(name, OK, "Ausgehende TLS-Verbindungen prüfen das Zertifikat, "
                      "oder die Ausnahme ist bewusst gewählt.")
    return _punkt(name, OFFEN, "; ".join(offen) + ".",
                  "Einstellungen → Mailfluss → Zielserver: beim Ziel auf „Bearbeiten“ klicken, unter „Erweiterte Einstellungen“ "
                  "„Zertifikat prüfen“ einschalten (wenn der Host ein Name mit gültigem Zertifikat ist) und speichern. "
                  "Steht beim Smarthost zu Exchange Online eine IP-Adresse, durchlaufe in der Einrichtung den Schritt "
                  "„EXO Outbound Connector + Transport Rule“ noch einmal.")


def _smime_regeln_stand() -> dict:
    """Sind die S/MIME-Eingangsregeln nach dem aktuellen Soll geschrieben?

    Seit v1.12.34 nimmt „SMIME Signed Inbound“ Kalenderelemente aus
    (regel_soll.SMIME_KALENDER_AUSNAHME). Bestehende Regeln bekommen das nur,
    wenn die Einrichtung sie neu schreibt. Liest nur den gemerkten Stand
    (regel_soll.SMIME_REGELN_STAND), fragt Exchange nicht ab — den Live-Abgleich
    macht tools/tenant_soll_check.py mit demselben Soll."""
    import regel_soll
    import settings_store
    name = "S/MIME-Eingangsregeln aktuell"
    if not settings_store.get("SMIME_RULES_CREATED"):
        return _punkt(name, ENTFAELLT, "S/MIME-Eingangsregeln nicht eingerichtet.")
    stand = settings_store.get("_SMIME_REGELN_STAND") or 1
    if stand >= regel_soll.SMIME_REGELN_STAND:
        return _punkt(name, OK, "Regeln nach aktuellem Soll geschrieben.")
    return _punkt(name, OFFEN,
                  "Die Regel „SMIME Signed Inbound“ nimmt Kalenderelemente noch nicht aus: "
                  "signierte Einladungen externer Absender laufen übers Gateway.",
                  "Einrichtung → S/MIME – Inbound Transport-Regeln → "
                  "„Transport-Regeln neu erstellen“.")


def _direktversand_probe() -> dict:
    """Kommt Post über den Direktversand an (v1.12.31)? Nur lokal: liest den
    Stand der täglichen Probe, keine Netzabfrage. Dieselbe Bewertung wie
    Tagesbericht und Oberfläche (direktversand_probe.bewertung) — „eingerichtet“
    allein ist kein „ok“."""
    import direktversand
    import direktversand_probe
    name = "Tägliche Probe für „Selbst zustellen“"
    if not direktversand.aktiv():
        return _punkt(name, OK, "„Selbst zustellen“ ist aus, keine Probe nötig.")
    if not direktversand_probe.postfach():
        return _punkt(name, OFFEN,
                      "„Selbst zustellen“ ist an, aber kein Probe-Postfach eingetragen. "
                      "Ob Post über den eigenen Weg ankommt (und nicht im Junk-Ordner), prüft niemand.",
                      "Einstellungen → Mailfluss → Selbst zustellen: ein internes Postfach "
                      "als Probe-Postfach eintragen (z. B. ein geteiltes). Ist der Zugriff der "
                      "App per RBAC for Applications eingegrenzt, muss es im Bereich liegen.")
    ampel, text = direktversand_probe.bewertung()
    if ampel == "ok":
        return _punkt(name, OK, text)
    # „gesendet“/„noch keine Probe“ sind noch kein Nachweis — unbekannt, nicht ok.
    return _punkt(name, OFFEN if ampel == "fehler" or "Junk" in text else UNBEKANNT, text,
                  "Ergebnis der Probe unter Einstellungen → Mailfluss ansehen; "
                  "„Probe jetzt“ startet sie sofort.")


def _dmarc_berichte() -> dict:
    """Werden die DMARC-Sammelberichte gelesen, und gibt es Befunde? Nur lokal
    (Stand des letzten Abrufs), dieselbe Bewertung wie Tagesbericht und
    Oberfläche (dmarc_berichte.bewertung). Ohne eingetragenes Ziel: ok — die
    Auswertung ist freiwillig."""
    import dmarc_berichte
    name = "DMARC-Berichte"
    ampel, text = dmarc_berichte.bewertung()
    if ampel == "keine":
        return _punkt(name, OK, "Auswertung nicht eingerichtet (optional).")
    if ampel == "ok":
        return _punkt(name, OK, text)
    # Noch kein Abruf: unbekannt. Befunde oder ein gescheiterter Abruf: offen.
    stufe = UNBEKANNT if "noch kein Abruf" in text else OFFEN
    return _punkt(name, stufe, text,
                  "Protokolle → DMARC: Befunde und Abrufstand ansehen; „Jetzt abrufen“ "
                  "liest sofort. Bei einer Microsoft-365-Gruppe muss Group-Conversation.Read.All "
                  "erteilt sein — mit Postfach-Eingrenzung an der DMARC-Lese-App („Fehlende "
                  "Berechtigungen erteilen“ legt sie an).")


def _wartende_zertifikate() -> dict:
    """Warten eingesammelte Empfängerzertifikate auf eine Entscheidung?

    Solange eines wartet, wird an diesen Partner nicht verschlüsselt. Seit
    v1.10.110 landen dort auch Zertifikate aus dem Bestand, die der Nachlauf
    (`smime_harvest.bestand_nachpruefen`) beanstandet hat.
    """
    import cert_wartestand
    name = "Keine Empfängerzertifikate in Warteschlange"
    wartend = cert_wartestand.liste()
    if not wartend:
        return _punkt(name, OK, "Kein Zertifikat wartet auf eine Entscheidung.")
    return _punkt(name, OFFEN,
                  f"{_zahl(len(wartend), 'Empfängerzertifikat wartet', 'Empfängerzertifikate warten')} auf eine Entscheidung; "
                  "an diese Partner wird bis dahin nicht verschlüsselt.",
                  "S/MIME → „Zertifikate, die auf Freigabe warten“: je Zeile den Grund "
                  "prüfen, freigeben oder verwerfen.")


def _erneuerung_unentschieden() -> dict:
    """Gibt es Postfächer mit selbst bestellendem Bezugsweg, bei denen „Automatisch
    erneuern“ nie entschieden wurde (Schlüssel fehlt)? Vor v1.12.115 setzten
    Sammel- und Auto-Bestellung den Haken nicht — der tägliche Lauf erneuerte sie
    nie. Seither setzen sie ihn; den Bestand still umzustellen hieße,
    ungefragt (womöglich kostenpflichtige) Verlängerungen einzuschalten. Erledigt
    durch Speichern der Einstellung des Postfachs (an ODER aus). Nur lokal."""
    import ca_backends
    import settings_store
    name = "Automatische Erneuerung für alle bestellten Postfächer entschieden"
    offen = []
    for adresse, cfg in sorted((settings_store.get("CA_USER_CONFIG") or {}).items()):
        # Entschieden ist auch ein Altbestand mit „notify_user“: der Scheduler
        # leitet auto_renew daraus ab (scheduler._send_user_renewal_notification).
        if not isinstance(cfg, dict) or "auto_renew" in cfg or "notify_user" in cfg \
                or not cfg.get("backend"):
            continue
        try:
            if ca_backends.get_backend(cfg["backend"]).can_auto_renew():
                offen.append(adresse)
        except Exception:                                   # noqa: BLE001
            continue
    if not offen:
        return _punkt(name, OK, "Für jedes Postfach mit bestellendem Bezugsweg ist entschieden.")
    return _punkt(name, OFFEN,
                  f"{_zahl(len(offen), 'Postfach', 'Postfächer')} ohne Entscheidung — sie werden nicht "
                  f"automatisch erneuert: {', '.join(offen[:5])}" + (" …" if len(offen) > 5 else ""),
                  "S/MIME → beim Postfach „Automatisch erneuern“ setzen oder bewusst leer "
                  "lassen und speichern.")


def _postfach_abgleich() -> dict:
    """Ist der letzte Abgleich der Verteilerliste gescheitert? Dann gilt in Exchange noch der alte Stand. Nur lokal."""
    import settings_store
    name = "Aktivierte Postfächer sind an Exchange übertragen"
    fehler = settings_store.get("DG_ABGLEICH_FEHLER") or ""
    if not fehler:
        return _punkt(name, OK, "Der letzte Abgleich ist gelungen.")
    return _punkt(name, OFFEN, f"Der letzte Abgleich ist gescheitert, in Exchange gilt noch der alte Stand: {fehler}",
                  "Postfächer → Ursache beheben, dann auf der Seite noch einmal „Speichern“.")


def _nachfolger_da(c: dict, warn: int) -> bool:
    """Liegt beim selben Postfach ein Zertifikat, das länger gilt als die Warnfrist?"""
    import smime_store
    return any(not n.get("error") and not n.get("widerrufen") and not n.get("fremde_adresse") and n.get("days_left", 0) > warn
               for n in smime_store.list_user_certs(c.get("email", "")))


def _ablauf_ohne_erneuerung() -> dict:
    """Läuft ein eigenes Signaturzertifikat ab (Warnfrist CERT_WARN_DAYS), das niemand von selbst erneuert: Erneuerung
    abgewählt, ein Bezugsweg, der nicht selbst bestellt, oder von Hand hochgeladen? Ein gültiger Nachfolger erledigt es.
    Nach dem Ablauf geht die Post unsigniert (smime_signer.nur_abgelaufen). Ab 30 Tagen nach dem Ablauf nicht mehr
    gemeldet — dann ist das Weglassen offenkundig gewollt. Nur lokal."""
    import ausscheiden
    import ca_backends
    import settings_store
    import smime_store
    name = "Kein Zertifikat läuft ab, ohne dass es jemand erneuert"
    warn = fristen.tage("CERT_WARN_DAYS")
    cfg_alle = settings_store.get("CA_USER_CONFIG") or {}
    offen = []
    for c in ausscheiden.ohne_ausgeschiedene(smime_store.list_certs()):
        cfg = cfg_alle.get(c.get("email", "")) or {}
        tage = c.get("days_left", 999)
        if c.get("error") or not isinstance(cfg, dict) or not -30 <= tage <= warn:
            continue
        try:
            kann = bool(cfg.get("backend")) and ca_backends.get_backend(cfg["backend"]).can_auto_renew()
            von_selbst = kann and (cfg.get("auto_renew", cfg.get("notify_user")) is not False)
        except Exception:                                   # noqa: BLE001 — unbekannter Weg erneuert nicht
            von_selbst = False
        # Nie entschieden bei einem Weg, der selbst bestellt: meldet _erneuerung_unentschieden.
        if not von_selbst and not _nachfolger_da(c, warn):
            offen.append(f"{c['email']} ({'abgelaufen' if tage < 0 else _zahl(tage, 'Tag', 'Tage')})")
    if not offen:
        return _punkt(name, OK, "Jedes Zertifikat in der Warnfrist wird von selbst erneuert oder hat einen Nachfolger.")
    return _punkt(name, OFFEN,
                  f"{_zahl(len(offen), 'Zertifikat läuft', 'Zertifikate laufen')} ab und "
                  f"{_wort(len(offen), 'wird', 'werden')} nicht automatisch erneuert: "
                  + ", ".join(offen[:5]) + (" …" if len(offen) > 5 else "")
                  + ". Nach dem Ablauf gehen Mails dieser Postfächer unsigniert hinaus.",
                  "S/MIME → beim Postfach „Zertifikat bestellen“, ein neues importieren oder unter „…“ „Automatisch erneuern“ setzen. "
                  "Ist das Weglassen gewollt, erledigt sich der Punkt 30 Tage nach dem Ablauf.")


def _erneuerung_gescheitert() -> dict:
    """Steht ein Postfach mit aktiviertem S/MIME nach einer gescheiterten CASTLE-Ausstellung ohne
    gültiges Zertifikat da? CASTLE verlangt den Widerruf des alten VOR der neuen Bestellung.

    Zwei Merkmale, damit die Lage auch nach „Zurücksetzen“ sichtbar bleibt: der gescheiterte Vorgang und
    ein als „ersetzt“ widerrufenes Standard-Zertifikat ohne Nachfolger. Nur lokal."""
    import acme_state
    import mailbox_match
    import settings_store
    import smime_store
    name = "Kein Postfach nach gescheiterter Erneuerung ohne Zertifikat"
    fehler = acme_state.offene_fehler()
    faelle = dict(fehler)
    for c in smime_store.list_certs():
        email = c.get("email", "")
        vermerk = smime_store.widerruf(email, c.get("slot_id") or c.get("id") or "") if email else None
        if vermerk and vermerk.get("grund") == "ersetzt":
            faelle.setdefault(email, "altes Zertifikat widerrufen, kein neues ausgestellt")
    cfg = settings_store.get("MAILBOX_CONFIG") or {}
    offen = [(e, g) for e, g in sorted(faelle.items())
             if mailbox_match.match_sender(cfg, e).get("smime") and not acme_state.laeuft(e)
             and acme_state.ohne_zertifikat(e)]
    if not offen:
        return _punkt(name, OK, "Jedes Postfach mit gescheiterter Erneuerung hat noch ein gültiges Zertifikat.")
    return _punkt(name, OFFEN,
                  "; ".join(f"Postfach {e} ohne Zertifikat, Erneuerung gescheitert: {g[:160]}" for e, g in offen[:5])
                  + (f" … und {len(offen) - 5} weitere" if len(offen) > 5 else "")
                  + ". Mails dieser Postfächer gehen unsigniert hinaus.",
                  "S/MIME → beim Postfach „Zurücksetzen“, dann „Zertifikat bestellen“.")


def _ausnahmen_wirkungslos() -> dict:
    """Ausnahmen im Mailfluss (Empfängerdomäne, externe Empfänger) wirken nur mit dem Rückweg smtp (reinject._senden).
    Nach einem Wechsel der Betriebsart bleiben sie gespeichert, die Post geht aber still an Exchange Online."""
    import domain_routing
    import settings_store
    name = "Ausnahmen im Mailfluss wirken in der eingestellten Betriebsart"
    routen = settings_store.get("DOMAIN_ROUTES") or {}
    namen = sorted(d for d, ziel in routen.items() if ziel != domain_routing.EXO)
    if settings_store.get("EXTERN_ROUTE"):
        namen.append("externe Empfänger")
    if not namen or settings_store.reinject_mode() == "smtp":
        return _punkt(name, OK, "Keine gespeicherte Ausnahme ist ohne Wirkung.")
    return _punkt(name, OFFEN, f"Gespeichert, aber ohne Wirkung: {', '.join(namen[:5])}" + (" …" if len(namen) > 5 else "")
                  + ". Solche Ausnahmen gibt es nur in der Betriebsart „SMTP Port 25“, die Post geht jetzt an Exchange Online.",
                  "Einstellungen → Mailfluss → Ausnahmen: entfernen, oder in der Einrichtung zu „SMTP Port 25“ wechseln.")


def _castle_ohne_freigabe() -> dict:
    """Ist die Freigabe für CASTLE entfernt, CASTLE aber noch als Bezugsweg eingestellt? Bestellt wird trotzdem;
    die eigene Prüfung eingehender Signaturen erkennt solche Zertifikate aber nicht mehr an. Nur lokal."""
    import trust_store
    name = "Bezugsweg CASTLE passt zu den freigegebenen Ausstellern"
    if not trust_store.werk_entfernt():
        return _punkt(name, OK, "CASTLE ist als Aussteller freigegeben.")
    bezug = trust_store.castle_bezug()
    if not bezug["vorgabe"] and not bezug["postfaecher"]:
        return _punkt(name, OK, "Die Freigabe ist zurückgenommen, CASTLE ist nirgends als Bezugsweg eingestellt.")
    wo = (["als Vorgabe für neue Postfächer"] if bezug["vorgabe"] else []) \
        + ([f"bei {_zahl(bezug['postfaecher'], 'Postfach', 'Postfächern')}"] if bezug["postfaecher"] else [])
    return _punkt(name, OFFEN, f"Die Freigabe für CASTLE ist zurückgenommen, als Bezugsweg ist es aber noch eingestellt: {' und '.join(wo)}. "
                  "Zertifikate werden dort weiter bestellt. Mails von außen mit CASTLE-Signatur gelten als nicht bestätigt.",
                  "Einstellungen → S/MIME → „So kommen neue Postfächer zu ihrem Zertifikat“ umstellen und unter S/MIME je Postfach "
                  "einen anderen Bezugsweg wählen, oder CASTLE unter „Freigegebene Aussteller“ wieder freigeben.")


def _bestand_durchsicht() -> dict:
    """Liegen Empfängerzertifikate von vor v1.10.115 ohne bekannten Aussteller
    im Bestand? Sie konnten ungeprüft hineingekommen sein; die Nachprüfung
    (`smime_harvest.bestand_nachpruefen`) legt sie zur Durchsicht vor."""
    import smime_harvest
    name = "Empfängerzertifikate ohne bekannten Aussteller durchgesehen"
    offen = smime_harvest.durchsicht()
    if not offen:
        return _punkt(name, OK, "Kein Bestandszertifikat wartet auf Durchsicht.")
    return _punkt(name, OFFEN,
                  f"{_zahl(len(offen), 'Empfängerzertifikat', 'Empfängerzertifikate')} im Bestand {_wort(len(offen), 'führt', 'führen')} auf keinen bekannten "
                  "Aussteller und stammen aus der Zeit vor der Signaturprüfung; an diese "
                  "Partner wird weiterhin damit verschlüsselt.",
                  "S/MIME → „Zertifikate zur Durchsicht“: je Zeile behalten oder entfernen, "
                  "im Zweifel beim Partner nachfragen.")


# Ab so vielen geprüften Mails ohne einen Fall „ohne Kennung“ gilt die
# Beobachtung als ausreichend, um die strenge Prüfung zu empfehlen.
TENANT_BEOBACHTUNG_MIN = 200


def _tenant_herkunft() -> dict:
    """Weist das Gateway Post aus dem Exchange-Weg ohne Tenant-Kennung ab?

    Die Herkunftsprüfung (handler.py, Tenant-Gate) weist eine FREMDE Kennung
    ab, nimmt eine FEHLENDE aber an — eine Vorgabe, die Mailfluss vor Strenge
    stellt. Ob bei diesem Tenant Post ohne Kennung kommt, messen die Zähler
    (stats tenant_ohne_kopf, Bezugsgröße tenant_geprueft)."""
    import settings_store
    import stats
    name = "Herkunftsprüfung streng (Tenant-Kennung Pflicht)"
    if settings_store.get("RELAY_TENANT_CHECK") is False:
        return _punkt(name, OFFEN, "Die Herkunftsprüfung ist in der Konfigurationsdatei "
                      "abgeschaltet (RELAY_TENANT_CHECK).",
                      "Nur für ein bewusst mehrmandantiges Relay so lassen.")
    if settings_store.get("RELAY_TENANT_STRENG") is True:
        return _punkt(name, OK, "Post aus dem Exchange-Weg ohne Tenant-Kennung wird abgewiesen.")
    gesamt = stats.get()
    geprueft, ohne = gesamt.get("tenant_geprueft", 0), gesamt.get("tenant_ohne_kopf", 0)
    if ohne:
        return _punkt(name, OFFEN,
                      f"{ohne} von {geprueft + ohne} Mails aus dem Exchange-Weg kamen ohne "
                      "Tenant-Kennung und wurden angenommen.",
                      "Im Protokoll nach „keine CrossTenant-Id“ suchen und die Quelle klären; "
                      "erst danach unter Einstellungen → Mailfluss „Post ohne "
                      "Tenant-Kennung abweisen“ einschalten.")
    if geprueft < TENANT_BEOBACHTUNG_MIN:
        return _punkt(name, OK, f"Beobachtung läuft: {geprueft} Mails geprüft, keine ohne "
                      f"Kennung. Empfehlung folgt ab {TENANT_BEOBACHTUNG_MIN}.")
    return _punkt(name, OFFEN,
                  f"{geprueft} Mails geprüft, keine ohne Tenant-Kennung — die strenge "
                  "Prüfung kann eingeschaltet werden.",
                  "Einstellungen → Mailfluss → „Post ohne Tenant-Kennung abweisen“.")


def _exo_erkennung() -> dict:
    """Woran wird Exchange Online am Eingang erkannt, und wie oft am Zertifikat?
    (exo_erkennung.py). Die Zahl steht immer da — fällt der Anteil mit
    Zertifikat plötzlich, hat Microsoft das Zertifikat gewechselt.

    Grenze: In der Stufe „eins“ wird das Zertifikat nur angefordert, wo die
    Adresse nicht reicht — wie viele Verbindungen eines vorlegen WÜRDEN, zeigt
    die Zahl dort nicht. Bewusst kein fester deckt_nicht-Text (test_abnahme_ton)."""
    import exo_erkennung
    import stats
    name = "Exchange Online wird am Eingang erkannt"
    g = stats.get()
    ok, mit, nur = (g.get(k, 0) for k in ("exo_erkannt", "exo_per_zertifikat",
                                          "exo_nur_zertifikat"))
    stufe = {"eins": "Adresse oder Zertifikat", "beide": "Adresse und Zertifikat",
             "adresse": "nur Adresse"}[exo_erkennung.stufe()]
    ab = exo_erkennung.abweisungen_gemeldet()
    if ab:
        return _punkt(name, OFFEN,
                      f"{_zahl(ab['anzahl'], 'Mail', 'Mails')} aus dem eigenen Exchange Online in den "
                      f"letzten 24 Stunden abgewiesen, zuletzt von {ab['ip']} (Stufe: {stufe}).",
                      "Einstellungen → Mailfluss → Schutz am Eingang: Stufe „Adresse oder Zertifikat“ "
                      "wählen; läuft das Gateway hinter einer Firewall mit Source-NAT, dort "
                      "die Weiterleitung von Port 25 prüfen.")
    return _punkt(name, OK, f"Stufe: {stufe}. {ok} Exchange-Mails angenommen; davon {mit} mit "
                  f"geprüftem Zertifikat, {nur} über das Zertifikat, obwohl die Absenderadresse "
                  "nicht von Microsoft war (etwa hinter einer Firewall mit NAT).")


def _quell_ip_liste() -> dict:
    """Ist die Liste der Exchange-Adressbereiche geladen? Leer lässt die
    Quell-IP-Prüfung alles durch (fail-safe, smtp_acl.is_allowed)."""
    import settings_store
    import smtp_acl
    name = "Port 25 nimmt nur Exchange Online an"
    if settings_store.get("SMTP_SOURCE_ACL_ENABLED") is False:
        return _punkt(name, OFFEN, "Die Quell-IP-Allowlist ist ausgeschaltet; jede Adresse "
                      "darf an Port 25 einliefern.", "Einstellungen → Mailfluss → Schutz am Eingang: „Nur Exchange Online zulassen“ einschalten.")
    n = smtp_acl.range_count()
    if not n:
        return _punkt(name, OFFEN, "Keine Exchange-Adressbereiche geladen — bis dahin lässt "
                      "die Prüfung jede Quelle durch.",
                      "Einstellungen → Mailfluss → Schutz am Eingang → „Jetzt aktualisieren“; scheitert das, "
                      "den Abruf von endpoints.office.com prüfen.")
    # Alter mitprüfen: Der Abruf läuft alle 12 h. Scheitert er dauerhaft, darf
    # eine beliebig alte Liste nicht „OK“ sein — neue Microsoft-Bereiche
    # fehlen dann, und Exchange wird an Port 25 abgewiesen.
    import time
    stand = smtp_acl.stand_ts()
    if not stand:
        return _punkt(name, UNBEKANNT, f"{n} Exchange-Adressbereiche geladen, Abrufzeit unbekannt.",
                      "Einstellungen → Mailfluss → Schutz am Eingang → „Jetzt aktualisieren“.")
    tage = (time.time() - stand) / 86400
    datum = time.strftime("%d.%m.%Y %H:%M", time.localtime(stand))
    if tage > 3:
        return _punkt(name, OFFEN, f"{n} Exchange-Adressbereiche, zuletzt abgerufen am {datum} "
                      f"({int(tage)} Tage) — der Abruf alle 12 Stunden scheitert.",
                      "Einstellungen → Mailfluss → Schutz am Eingang → „Jetzt aktualisieren“; scheitert das, "
                      "den Abruf von endpoints.office.com prüfen.")
    return _punkt(name, OK, f"{n} Exchange-Adressbereiche geladen (Stand {datum}).")


def _csp_berichte() -> dict:
    """Würde die geplante CSP etwas brechen? Grundlage, um sie von
    „nur berichtend" auf „durchgesetzt" umzustellen (csp_berichte.py)."""
    import csp_berichte
    name = "Keine Verstöße gegen die geplante Content-Security-Policy"
    arten = csp_berichte.liste()
    if not arten:
        return _punkt(name, OK, "Seit v1.11.7 hat kein Browser einen Verstoß gemeldet.")
    beispiele = "; ".join(f"{e['direktive']} {e['quelle']} auf {e['seite']} ({e['anzahl']}×)"
                          for e in arten[:3])
    return _punkt(name, OFFEN,
                  f"{_zahl(len(arten), 'Art', 'Arten')} von Verstößen gemeldet, u. a. {beispiele}.",
                  "Nichts zu tun für den Betrieb — die Richtlinie ist nur berichtend. "
                  "Die Liste ist die Arbeitsgrundlage, bevor sie durchgesetzt wird.")


def _fair_use() -> dict:
    """Mehr Postfächer aktiviert, als Lizenz oder Freigrenze erlauben?"""
    import license as _lic
    name = "Postfächer innerhalb der Lizenz"
    st = _lic.fair_use_state()
    grenze = "das lizenzierte Limit" if st["licensed"] else "die Freigrenze"
    if not st["exceeded"]:
        return _punkt(name, OK, f"{st['count']} Postfächer aktiviert"
                      + (f", {grenze} liegt bei {st['limit']}." if st["limit"] else "."))
    return _punkt(name, OFFEN,
                  f"{st['count']} Postfächer sind für Signatur/S/MIME aktiviert — "
                  f"{grenze} ({st['limit']}) ist überschritten.",
                  "Lizenz unter Einstellungen → Lizenz & Konto beziehen "
                  "oder per Mail an support@zarenko.net.")


def _vertragsbedingungen() -> dict:
    """Ist einer geänderten Fassung der Vertragsbedingungen zuzustimmen?

    Nur Dokumenten, denen schon einmal zugestimmt wurde — durch die
    Erstzustimmung führen die Gates (Ziffer 13.3 der Nutzungsbedingungen)."""
    import legal_consent
    name = "Geänderten Vertragsbedingungen zustimmen"
    offen = legal_consent.offene_fassungen()
    if not offen:
        return _punkt(name, OK, "Allen geltenden Fassungen ist zugestimmt.")
    import zert_bedingungen
    betroffen = ", ".join(f"{d['label_de']} (Fassung {d['version']})" for d in offen)
    zert = any(d["doc_id"] == zert_bedingungen.DOC_ID for d in offen)
    folge = ("neue kostenpflichtige Vorgänge sind so lange nicht möglich"
             if len(offen) > zert else "über den Hub sind so lange keine neuen Zertifikate bestellbar")
    return _punkt(
        name, OFFEN,
        f"Betroffen: {betroffen}. Bis zur Zustimmung gilt die bisherige Fassung "
        f"fort; {folge}{', auch nicht zur automatischen Erneuerung' if zert else ''}. "
        "Der Mailfluss läuft unverändert weiter.",
        "Die geänderten Texte ansehen und zustimmen.")


def _neue_information() -> dict:
    """Informationsdokumente in neuer Fassung, die noch niemand angesehen hat (Preisliste, Datenschutzerklärung)."""
    import legal_consent
    name = "Neue Fassungen angesehen"
    neu = legal_consent.neue_informationen()
    if not neu:
        return _punkt(name, OK, "Die geltenden Fassungen sind bekannt.")
    liste = [f"{d['label_de']} Fassung {d['version']}" for d in neu]
    text = " und ".join([", ".join(liste[:-1]), liste[-1]] if len(liste) > 1 else liste)
    return _punkt(name, OFFEN, text + (" sind" if len(liste) > 1 else " ist") + " erschienen. Zustimmen musst du nicht.",
                  "Die neuen Fassungen ansehen." if len(liste) > 1 else "Die neue Fassung ansehen.")


def _benachrichtigung() -> dict:
    import settings_store
    if settings_store.get("NOTIFICATIONS_ENABLED") is False:
        return _punkt("Verwaltung wird benachrichtigt", ENTFAELLT,
                      "Benachrichtigungen sind abgeschaltet.")
    import notification
    empf = settings_store.get("NOTIFICATION_RECIPIENTS") or []
    absender = notification._get_sender() or ""        # auch „Automatisch (erster Empfänger)“
    if not empf or not absender:
        return _punkt(
            "Verwaltung wird benachrichtigt", OFFEN,
            "Absender oder Empfänger fehlt.",
            "Einstellungen → Benachrichtigungen: Absender und Empfänger eintragen, "
            "damit Warnungen wie ein ablaufendes Zertifikat nicht unbemerkt bleiben.")
    return _punkt("Verwaltung wird benachrichtigt", OK,
                  f"{len(empf)} Empfänger über {absender}")


def _automatische_sicherung() -> dict:
    """Läuft die eingeschaltete Sicherung? Ohne Einrichtung kein Punkt: Sie ist eine Wahl, keine Pflicht."""
    import gateway_sicherung
    name = "Automatische Sicherung"
    if not gateway_sicherung.eingerichtet() or not gateway_sicherung.stand()["ein"]:
        ziel = gateway_sicherung.vorher()
        if ziel:
            return _punkt(name, OFFEN, f"Vor der Rücksicherung war sie eingeschaltet (Ziel: {ziel}). Ihr Zugang "
                          "und ihr Kennwort stehen in keinem Backup, deshalb ist sie hier aus.",
                          "Einstellungen → Betrieb → Automatische Sicherung: neu einrichten, oder „Aus lassen“ wählen. "
                          "Die Sicherungen der alten Installation bleiben am Ziel liegen.")
        return _punkt(name, ENTFAELLT, "Nicht eingeschaltet.")
    text = gateway_sicherung.stoerung()
    if text:
        return _punkt(name, OFFEN, text, "Einstellungen → Betrieb → Automatische Sicherung ansehen.")
    return _punkt(name, OK, "Die letzte Sicherung liegt am Ziel und ist geprüft.")


def _verteilerliste_extern() -> dict:
    """Nimmt die Verteilerliste der Admins Mail von außen an? Ohne den Haken weist sie die Mails des Hubs ab. Wer ihn bewusst
    weglässt (gespeichert oder „So lassen“), wird nicht mehr gefragt."""
    import settings_store
    name = "Verteilerliste der Admins nimmt Mail von außen an"
    if settings_store.get("NOTIFICATIONS_ENABLED") is False or not settings_store.get("NOTIFICATION_DG_EMAIL"):
        return _punkt(name, ENTFAELLT, "Es gibt keine Verteilerliste für Benachrichtigungen.")
    if settings_store.get("NOTIFICATION_DG_ACCEPT_EXTERNAL") is True:
        return _punkt(name, OK, "Auch der Hub und andere Dienste erreichen sie.")
    if settings_store.get("NOTIFICATION_DG_EXTERN_ENTSCHIEDEN") is True:
        return _punkt(name, ENTFAELLT, "Bewusst nur für Mail aus dem Tenant.")
    return _punkt(name, OFFEN, "Die Liste nimmt nur Mail aus dem Tenant an. Mails des Lizenz-Hubs kommen dort nicht an.",
                  "Einstellungen → Benachrichtigungen → Erweiterte Einstellungen: Haken setzen und speichern, oder „So lassen“ wählen.")


def _naa() -> dict:
    """Bootstrap-App für NAA vorbereitet? Trägt das Verfassen-Add-in und die
    stille Anmeldung im Self-Service-Tab. Installationen vor v1.9.173 haben es
    nur, wenn es von Hand eingetragen wurde."""
    import settings_store
    name = "Add-in und Tab: Anmeldung ohne Fenster (NAA)"
    if not (settings_store.get("ADDIN_ENABLED") or settings_store.get("SELF_SERVICE_ENABLED")):
        return _punkt(name, ENTFAELLT, "Weder Add-in noch Self-Service eingeschaltet")
    client_id = (settings_store.get("BOOTSTRAP_CLIENT_ID") or "").strip()
    if not client_id:
        return _punkt(name, OFFEN, "Keine Bootstrap-Anwendung eingetragen.",
                      "Einrichtung → Schritt „Entra-Login“ durchlaufen.")
    import graph_client
    import httpx
    import setup_wizard
    token = graph_client._acquire_token()
    if not token:
        return _punkt(name, UNBEKANNT, "Keine Graph-Zugangsdaten.",
                      "Einrichtung durchlaufen.")
    r = httpx.get("https://graph.microsoft.com/v1.0/applications"
                  f"?$filter=appId eq '{client_id}'&$select=spa,api,identifierUris",
                  headers={"Authorization": f"Bearer {token}"}, timeout=10)
    r.raise_for_status()
    apps = r.json().get("value", [])
    if not apps:
        return _punkt(name, OFFEN, f"Zu {client_id} gibt es keine Registrierung.",
                      "Einrichtung → Schritt „Entra-Login“ erneut durchlaufen.")
    fehlt = setup_wizard.naa_luecken(apps[0], client_id)
    if fehlt:
        return _punkt(name, OFFEN, "Es fehlt: " + "; ".join(fehlt) + ".",
                      "Einstellungen → Einrichtung → „Anmeldung prüfen“ → „In Entra ergänzen“.")
    return _punkt(name, OK, "Bootstrap-App vollständig vorbereitet")


def _regel_empfaenger() -> dict:
    """Signatur-Regel ohne Empfängerbedingung? Installationen vor v1.8.64
    tragen noch SentToScope=NotInOrganization — interne Post erreicht das
    Gateway dann nie, gemischte Post nur zum Teil."""
    import regel_bedingung
    name = "Transportregel ohne Empfängerbedingung"
    p = regel_bedingung.pruefen()
    if p["zustand"] == regel_bedingung.UNBEKANNT:
        return _punkt(name, UNBEKANNT, f"Regel „{p['regel']}“ ließ sich nicht lesen.",
                      "Exchange-Zugang prüfen: in der Einrichtung beim Schritt „EXO Outbound Connector + Transport Rule“ auf ↻ klicken.")
    # Das Absender-Gate liest dieselbe Abfrage mit — unabhängig davon, ob ein
    # Bypass-Wächter eingerichtet ist.
    if p.get("gate_offen"):
        return _punkt(name, OFFEN,
                      f"Die Regel „{p['regel']}“ ist AKTIV, aber ohne Absender-Gate "
                      "(FromMemberOf leer): JEDER interne Absender läuft durchs Gateway.",
                      "Postfächer → Speichern setzt das Gate wieder auf die Verteilerliste.")
    if p["zustand"] == regel_bedingung.BEDINGUNG:
        return _punkt(name, OFFEN,
                      f"Die Regel trägt SentToScope={p['sent_to_scope']} — interne "
                      "Post erreicht das Gateway nicht, bei gemischten Empfängern "
                      "geht der interne Teil unsigniert vorbei.",
                      "Einstellungen → Signatur → Interne Mails → „Empfängerbedingung entfernen“.")
    return _punkt(name, OK, f"Regel „{p['regel']}“ ohne Empfängerbedingung")


def _gateway_name_passt() -> dict:
    """Findet das Gateway seine Signatur-Regel unter dem eingestellten Namen? Nach einer Namensänderung stehen die Objekte
    in Exchange noch unter dem alten, und jede Postfachänderung liefe ins Leere. Liest nur den gemerkten Befund
    (regel_auto_ausnahme); er entsteht beim Start jeder Fassung und nach dem Speichern des Namens."""
    import regel_auto_ausnahme as raa
    import settings_store
    import waechter_regel
    name = "Gateway-Name passt zu den Objekten in Exchange"
    if not settings_store.get("EXO_CONNECTOR_CREATED"):
        return _punkt(name, ENTFAELLT, "Exchange-Connector noch nicht eingerichtet.")
    g, soll = raa.gemerkt() or {}, waechter_regel.regelname()
    if g.get("gesucht", soll) != soll or g.get("zustand") in (None, raa.UNBEKANNT):
        return _punkt(name, UNBEKANNT, "Unter dem heutigen Namen noch nicht geprüft.",
                      "Einrichtung → EXO Outbound Connector + Transport Rule → „Regeln prüfen“.")
    if g["zustand"] != raa.KEINE:
        return _punkt(name, OK, f"Regel „{soll}“ gefunden.")
    andere = [str(a) for a in g.get("andere") or []]
    frueher = next((m.group(1) for a in andere if (m := raa.REGELNAME.match(a))), "")
    befund = (f"In Exchange gibt es keine Regel „{soll}“. "
              + (f"Zum Gateway leitet dort „{andere[0]}“. " if andere else "Es leitet dort auch keine andere Regel zum Gateway. ")
              + "Wer jetzt Postfächer aktiviert oder ausschaltet, ändert am Weg der Mails nichts.")
    if andere:
        return _punkt(name, OFFEN, befund, "Einstellungen → Gateway-Name: "
                      + (f"wieder „{frueher}“ eintragen." if frueher else "den früheren Namen wieder eintragen."))
    return _punkt(name, OFFEN, befund, "Hast du den Gateway-Namen geändert, trag unter Einstellungen → Gateway-Name den früheren "
                  "wieder ein. Sonst: Einrichtung → EXO Outbound Connector + Transport Rule → „Connector neu einrichten“.")


def _regel_kennung() -> dict:
    """Nehmen die Gateway-Regeln GENAU die eigene Markierung aus? Vor v1.10.44
    war sie überall `1` — Post eines anderen Gateways umging dadurch die
    eingehenden S/MIME-Regeln (kein Zertifikat übernommen, nichts entschlüsselt)."""
    import regel_kennung
    name = "Transportregeln mit eigener Loop-Kennung"
    p = regel_kennung.pruefen()
    if p["zustand"] == regel_kennung.UNBEKANNT:
        return _punkt(name, UNBEKANNT, "Die Regeln ließen sich nicht lesen.",
                      "Exchange-Zugang prüfen: in der Einrichtung beim Schritt „EXO Outbound Connector + Transport Rule“ auf ↻ klicken.")
    if p["zustand"] == regel_kennung.KEINE:
        import settings_store
        if settings_store.get("EXO_CONNECTOR_CREATED"):
            return _punkt(name, UNBEKANNT, "Unter dem heutigen Gateway-Namen ist keine Regel zu finden.",
                          "Zuerst den Punkt „Gateway-Name passt zu den Objekten in Exchange“ klären.")
        return _punkt(name, ENTFAELLT, "Noch keine Gateway-Regel angelegt.")
    falsch = [r["name"] for r in p["regeln"] if not r["ok"]]
    if falsch:
        return _punkt(name, OFFEN,
                      f"{_zahl(len(falsch), 'Regel nimmt', 'Regeln nehmen')} nicht genau die eigene Kennung "
                      f"{p['soll']} aus: {', '.join(falsch)}. Post anderer Gateways "
                      "umgeht dann die eingehenden S/MIME-Regeln.",
                      "Einstellungen → Signatur → Erweiterte Einstellungen → Technik und Fehlersuche → „Regeln prüfen“ → „Regeln angleichen“.")
    return _punkt(name, OK, f"{_zahl(len(p['regeln']), 'Regel', 'Regeln')} mit Kennung {p['soll']}")


def _regel_vorrang() -> dict:
    """Steht eine fremde aktive Regel mit „Weitere Regeln nicht verarbeiten“ vor einer Regel des Gateways? Liest nur den
    gemerkten Live-Befund (regel_vorrang.gemerkt). Ein Lesefehler ist „unbekannt“, nie „keine“."""
    import regel_vorrang as rv
    import settings_store
    name = "Keine fremde Stop-Regel vor den Gateway-Regeln"
    g = rv.gemerkt()
    if not settings_store.get("EXO_CONNECTOR_CREATED") and not (g and g.get("zustand") == rv.DAVOR):
        return _punkt(name, ENTFAELLT, "Exchange-Connector noch nicht eingerichtet.")
    if not g or g["zustand"] == rv.UNBEKANNT:
        return _punkt(name, UNBEKANNT, "Die Transportregeln ließen sich noch nicht lesen.",
                      "Exchange-Zugang prüfen: in der Einrichtung beim Schritt „EXO Outbound Connector + Transport Rule“ auf ↻ klicken.")
    if g["zustand"] == rv.KEINE:
        return _punkt(name, UNBEKANNT, "Unter dem heutigen Gateway-Namen ist keine Regel zu finden.",
                      "Zuerst den Punkt „Gateway-Name passt zu den Objekten in Exchange“ klären.")
    if g["zustand"] == rv.DAVOR:
        teile = [f"„{d['fremd']}“ (Rang {d['rang']}) vor {', '.join('„' + v + '“' for v in d['vor'])}" for d in g["davor"][:5]]
        return _punkt(name, OFFEN,
                      "Diese Regeln beenden die Regelverarbeitung, bevor die Regeln des Gateways an der Reihe sind: "
                      + "; ".join(teile) + ". Post, auf die sie zutreffen, erreicht das Gateway nicht: ausgehend ohne Signatur "
                      "und S/MIME, eingehend ohne Entschlüsseln.",
                      "Exchange Admin Center → Nachrichtenfluss → Regeln: die fremde Regel hinter die Gateway-Regeln schieben oder "
                      "bei ihr „Weitere Regeln nicht verarbeiten“ abwählen. Danach in der Einrichtung „Regeln prüfen“.")
    return _punkt(name, OK, f"Keine (geprüft {g.get('geprueft', '')}).")


def _regel_auto_ausnahme() -> dict:
    """Nehmen die Routing-Regeln Auto-Antworten aus? Sonst laufen die
    Abwesenheitsnotizen der Postfächer (MAIL FROM:<>) übers Gateway und
    scheitern auf dem Rückweg an externe Empfänger (5.7.64/4.4.4). Die
    Ausnahme kam mit v1.9.88 nur an neu angelegte Regeln.

    Liest nur den gemerkten Live-Befund (regel_auto_ausnahme.gemerkt) — lokal,
    damit er auch als Aufgabe taugt. Frisch wird er beim Start jeder neuen
    Fassung, nach der Connector-Einrichtung und nach „Ausnahme ergänzen“."""
    import regel_auto_ausnahme as raa
    import settings_store
    name = "Routing-Regeln nehmen Abwesenheitsnotizen und Kalender aus"
    g = raa.gemerkt()
    # Ein gemerkter Befund zählt auch, wenn der Merker der Einrichtung
    # zurückgesetzt wurde (Loop-Header geändert) — die Regeln gibt es weiter.
    if not settings_store.get("EXO_CONNECTOR_CREATED") and not g:
        return _punkt(name, ENTFAELLT, "Exchange-Connector noch nicht eingerichtet.")
    weg = "Einrichtung → EXO Outbound Connector + Transport Rule → „Ausnahme ergänzen“."
    if not g or g.get("zustand") == raa.UNBEKANNT:
        return _punkt(name, UNBEKANNT, "Die Regeln wurden noch nicht gelesen.",
                      "Einrichtung → EXO Outbound Connector + Transport Rule → „Regeln prüfen“.")
    if g["zustand"] == raa.KEINE:
        if settings_store.get("EXO_CONNECTOR_CREATED"):
            return _punkt(name, UNBEKANNT, "Unter dem heutigen Gateway-Namen ist keine Regel zu finden.",
                          "Zuerst den Punkt „Gateway-Name passt zu den Objekten in Exchange“ klären.")
        return _punkt(name, ENTFAELLT, "Keine Gateway-Routing-Regel gefunden.")
    if g["zustand"] == raa.FEHLT:
        return _punkt(name, OFFEN,
                      f"Ausnahme fehlt an: {', '.join(g.get('fehlt') or [])}. Ohne sie laufen "
                      "Abwesenheitsnotizen übers Gateway und erreichen externe Empfänger "
                      "nicht, und Besprechungsanfragen gehen den Umweg übers Gateway.", weg)
    return _punkt(name, OK, f"Ausnahme vorhanden (geprüft {g.get('geprueft', '')}).")


def _eingang_connector_altlast() -> dict:
    """Steht der Eingangs-Connector aus dem Modus SMTP noch da, obwohl ihn in den Graph-Modi niemand braucht?
    Liest nur den gemerkten Befund (eingang_connector.gemerkt)."""
    import eingang_connector as ec
    import settings_store
    name = "Eingangs-Connector aus dem Modus SMTP"
    if settings_store.reinject_mode() not in ec.GRAPH_MODI:
        return _punkt(name, ENTFAELLT, "In dieser Betriebsart gehört er dazu oder spielt keine Rolle.")
    g = ec.gemerkt()
    if not settings_store.get("EXO_CONNECTOR_CREATED") and not g:
        return _punkt(name, ENTFAELLT, "Exchange-Connector noch nicht eingerichtet.")
    if g.get("zustand") == ec.KEINER:
        return _punkt(name, OK, f"Kein Connector „{ec.name()}“ in Exchange.")
    if (weg := ec.gebraucht_von()):
        return _punkt(name, ENTFAELLT, f"Er wird noch gebraucht: {weg}.")
    ort = "Einrichtung → EXO Outbound Connector + Transport Rule → "
    if g.get("zustand") == ec.FREI:
        return _punkt(name, OFFEN,
                      f"„{ec.name()}“ wird in dieser Betriebsart nicht gebraucht, und in den letzten {ec.TAGE} Tagen kam "
                      "keine Post darüber. Wer an den Schlüssel deines TLS-Zertifikats kommt, könnte über ihn Mails "
                      "unter eurer Domäne einliefern.", ort + "„Connector entfernen“.")
    if g.get("zustand") == ec.BENUTZT:
        return _punkt(name, OFFEN,
                      f"„{ec.name()}“ wird in dieser Betriebsart nicht gebraucht, es kam aber noch Post darüber, zuletzt "
                      f"am {settings_store.ortsdatum(g.get('letzter'))}. War das vor dem Wechsel der Betriebsart, warte {ec.TAGE} Tage. "
                      "Kommt weiter welche, nutzt ihn noch ein anderes System.", ort + "„Connector prüfen“.")
    return _punkt(name, UNBEKANNT, g.get("grund") or "Der Connector wurde noch nicht geprüft.", ort + "„Connector prüfen“.")


def _eingang_connector_fehlt() -> dict:
    """Modus SMTP ohne Eingangs-Connector: Exchange nimmt die Post des Gateways nicht als interne an.
    Nur der gemerkte Befund, er entsteht beim Wechsel der Betriebsart."""
    import eingang_connector as ec
    import settings_store
    name = "Eingangs-Connector für den Modus SMTP"
    if settings_store.reinject_mode() != "smtp" or not settings_store.get("EXO_CONNECTOR_CREATED"):
        return _punkt(name, ENTFAELLT, "Nur im Modus SMTP nötig.")
    g = ec.gemerkt()
    if not g:
        return _punkt(name, OK, "Bei der Einrichtung angelegt.")
    zu_tun = "Einrichtung → EXO Outbound Connector + Transport Rule → „Connector neu einrichten“."
    if g.get("zustand") != ec.KEINER:
        if g.get("aus"):
            return _punkt(name, OFFEN, f"„{g.get('name')}“ ist in Exchange ausgeschaltet. Exchange erkennt das Gateway dann nicht.", zu_tun)
        if (falsch := ec.zertifikat_fehlt()):
            return _punkt(name, OFFEN, f"„{g.get('name')}“ erwartet ein Zertifikat für {falsch[0]}, das Gateway verwendet eines für "
                          f"{', '.join(falsch[1][:3])}. Exchange erkennt das Gateway dann nicht und kann seine Mails abweisen.", zu_tun)
        return _punkt(name, OK, f"„{g.get('name')}“ ist da" + (" und passt zum Zertifikat." if g.get("zertifikat") else "."))
    return _punkt(name, OFFEN,
                  f"In Exchange gibt es keinen Connector „{g.get('name')}“. Ohne ihn lehnt Exchange Post ab, die das "
                  "Gateway zurückgibt. Hast du den Gateway-Namen geändert, heißt er noch wie früher.",
                  "Einrichtung → EXO Outbound Connector + Transport Rule → „Connector neu einrichten“.")


def _implicit_anmeldung() -> dict:
    """Trägt die Bootstrap-App die Anmeldung per Microsoft-Knopf (Web-
    Rückadresse + ID-Token-Ausgabe)? Gebraucht von SSO, Add-in-Login und
    Self-Service. Soll aus setup_wizard.implicit_luecke."""
    import settings_store
    name = "Anmeldung per Microsoft-Knopf (Bootstrap-App)"
    if not (settings_store.get("ADMIN_USERS") or settings_store.get("ADDIN_ENABLED")
            or settings_store.get("SELF_SERVICE_ENABLED")):
        return _punkt(name, ENTFAELLT, "Weder Entra-Anmeldung, Add-in noch Self-Service eingerichtet")
    client_id = (settings_store.get("BOOTSTRAP_CLIENT_ID") or "").strip()
    if not client_id:
        return _punkt(name, OFFEN, "Keine Bootstrap-Anwendung eingetragen.",
                      "Einrichtung → Schritt „Entra-Login“ durchlaufen.")
    import graph_client
    import httpx
    import setup_wizard
    token = graph_client._acquire_token()
    if not token:
        return _punkt(name, UNBEKANNT, "Keine Graph-Zugangsdaten.", "Einrichtung durchlaufen.")
    r = httpx.get("https://graph.microsoft.com/v1.0/applications"
                  f"?$filter=appId eq '{client_id}'&$select=web",
                  headers={"Authorization": f"Bearer {token}"}, timeout=10)
    r.raise_for_status()
    apps = r.json().get("value", [])
    if not apps:
        return _punkt(name, OFFEN, f"Zu {client_id} gibt es keine Registrierung.",
                      "Einrichtung → Schritt „Entra-Login“ erneut durchlaufen.")
    fehlt = setup_wizard.implicit_luecke(apps[0])
    if fehlt:
        return _punkt(name, OFFEN, f"Es fehlt: {fehlt}. Die Anmeldung scheitert mit AADSTS700054.",
                      "Einstellungen → Einrichtung → „Anmeldung prüfen“ → „In Entra ergänzen“.")
    return _punkt(name, OK, "Web-Rückadresse und ID-Token-Ausgabe eingetragen")


def _addin_rollen() -> dict:
    """Dürfen normale Nutzer Add-ins benutzen? Fehlen die Benutzerrollen in der
    Standard-Rollenzuweisungsrichtlinie, laufen die Add-ins nur bei Admins —
    beim Einrichten fällt das nicht auf (leere Richtlinie im Tenant: das
    Verfassen-Add-in startet bei Nutzern nie)."""
    import addin_rollen
    import settings_store
    name = "Add-ins für alle Nutzer erlaubt (Benutzerrollen)"
    if not settings_store.get("ADDIN_ENABLED"):
        return _punkt(name, ENTFAELLT, "Add-in nicht eingeschaltet")
    p = addin_rollen.pruefen()
    if p["zustand"] == addin_rollen.UNBEKANNT:
        return _punkt(name, UNBEKANNT, "Rollenzuweisungsrichtlinie ließ sich nicht lesen.",
                      "Exchange-Zugang prüfen: in der Einrichtung beim Schritt „EXO Outbound Connector + Transport Rule“ auf ↻ klicken.")
    if p["zustand"] == addin_rollen.FEHLT:
        return _punkt(name, OFFEN,
                      f"In „{p['richtlinie']}“ fehlt: {', '.join(p['fehlt'])}. Die Add-ins "
                      "laufen dann nur bei Admins; Nutzer sehen „Der Zugriff auf Add-Ins "
                      "wurde von Ihrer Organisation eingeschränkt“.",
                      "Exchange Admin Center → Rollen → Benutzerrollen → "
                      f"„{p['richtlinie']}“ → Andere Rollen: die fehlenden anhaken.")
    return _punkt(name, OK, f"„{p['richtlinie']}“ enthält die Rollen für Add-ins",
                  deckt_nicht="Postfächer mit einer eigenen Rollenzuweisungsrichtlinie "
                              "prüft dieser Punkt nicht.")


def _addin_fassung_art(art: str, name: str) -> dict:
    """Muss der Betreiber das Add-in im Admin Center aktualisieren?

    Das entscheidet der Katalog „Integrierte Apps“ (addin_verteilung.katalog): Liegt dort die Soll-Fassung oder eine
    neuere, ist nichts hochzuladen. Welche Fassung ein Postfach hat, meldet Exchange für Add-ins aus diesem Katalog nie;
    ein Postfach ohne Meldung ist deshalb nie ein Mangel. Offen bleibt nur, wenn der Katalog das Add-in nicht allen
    zuweist. Nur ohne gelesenen Katalog zählt, was Postfächer melden.

    Bei Event-Add-ins verlangt JEDE Manifest-Änderung eine neue Bestätigung im
    Admin Center (MS Learn, „Deploy manifest updates“); danach verteilt
    Exchange Postfach für Postfach. Die Einordnung kommt aus
    `addin_verteilung.einordnen` — derselben wie in der Postfachprüfung:
    Ist die neue Fassung schon bei einem Postfach angekommen, ist das
    Aktualisieren erledigt, und solange die Verteilung läuft, gibt es keine
    Aufgabe (ein „Aktualisieren“ wäre dann ohne Gegenstand). Liest nur das Ergebnis der letzten Postfachprüfung
    (gesundheit_store), fragt nichts live ab; die 72-h-Frist wird hier gegen
    JETZT gerechnet, nicht gegen den Prüfzeitpunkt."""
    import addin_verteilung as av
    import health_check
    import settings_store
    soll = next((a["version"] for a in health_check._addin_soll() if a["art"] == art), "")
    if not soll:
        return _punkt(name, ENTFAELLT, "Add-in nicht eingerichtet.")
    import gesundheit_store
    gesundheit = gesundheit_store.alle()
    import mailbox_match
    import verarbeitung
    adr = mailbox_match.build_address_index(settings_store.get("MAILBOX_CONFIG") or {})
    lagen: dict[str, list[str]] = {}
    gemessen: list[str] = []
    for email, h in gesundheit.items():
        c = ((h or {}).get("checks") or {}).get("addin_" + art) or {} if isinstance(h, dict) else {}
        if c.get("soll") != soll:
            continue                       # nicht abgefragt, oder gegen eine ältere Soll-Fassung
        if c.get("lage") == av.GEMESSEN:
            gemessen.append(email)         # Get-App leer, Outlook hat den Code gemeldet: weder aktuell noch fehlend
            continue
        seit = verarbeitung._zeit((adr.get(email.lower()) or {}).get("aktiviert_seit"))
        ist = (c.get("ist") or "").strip()
        lage = av.einordnen(art, soll, ist, seit=seit)
        lagen.setdefault(av.NICHT_INSTALLIERT if lage == av.ZUWEISUNG and not ist else lage, []).append(email)
    kat = av.katalog(art)
    im_katalog = (kat.get("version") or "").strip()
    if im_katalog and av.ist_aktuell(im_katalog, soll):
        an = av.zuweisung_text(art)
        if an and an != "alle":
            return _punkt(name, OFFEN, f"Im Admin Center ist das Add-in nicht allen zugewiesen, sondern: {an}.",
                          "Admin Center → Einstellungen → Integrierte Apps → Add-in → Benutzer: an alle (Jeder) zuweisen.")
        da, alle = len(lagen.get(av.AKTUELL, [])) + len(gemessen), sum(len(v) for v in lagen.values()) + len(gemessen)
        return _punkt(name, OK, f"Im Admin Center liegt Fassung {im_katalog} ({'ein Postfach benutzt sie seit' if kat.get('belegt') else 'gelesen'} {_datum(kat.get('gelesen'))}). "
                                "Es ist nichts hochzuladen." + (f" In {da} von {alle} Postfächern hat sich das Add-in gemeldet; "
                                f"Exchange braucht bis zu {av.STUNDEN} Stunden." if alle else ""))
    # Ein Postfach mit der neuen Fassung ist jünger als der gelesene Katalog: Dann ist schon aktualisiert.
    if im_katalog and not lagen.get(av.AKTUELL):
        stand = _addin_stand(art)
        return {**_punkt(name, OFFEN,
                         f"{_fassung_text(soll, stand)} Im Admin Center steht Fassung {kat['version']} "
                         f"(gelesen {_datum(kat.get('gelesen'))}).",
                         av.aktualisieren_weg(art, bool(stand.get("rechte_neu")))
                         + (" Schon von Hand aktualisiert? Das Gateway darf den Katalog zurzeit nicht nachlesen und merkt es "
                            "erst, wenn ein Postfach die neue Fassung meldet. Schneller geht es in der Einrichtung: bei den "
                            "Add-ins „Hochladen“ klicken und anmelden."
                            if av.verweigert(av.fehler(art)) else "")),
                "anlass": _anlass(stand), "hochladen": art}
    gesamt = sum(len(v) for v in lagen.values())
    zusatz = (f" {_zahl(len(gemessen), 'Postfach', 'Postfächer')} laut Messung in Outlook mit dem Add-in "
              "(Exchange meldet keine Fassung).") if gemessen else ""
    if not gesamt and gemessen:
        return _punkt(name, OK, zusatz.strip())
    if not gesamt:
        return _punkt(name, UNBEKANNT, "Noch keine Postfachprüfung gegen die aktuelle Fassung.",
                      "Postfächer → Aktualisieren.")
    aktuell = len(lagen.get(av.AKTUELL, []))
    stand = _addin_stand(art)
    neu_text = _fassung_text(soll, stand)
    kat = av.katalog(art)
    kat_text = (f" Im Admin Center steht Fassung {kat['version'] or '–'} (gelesen "
                f"{_datum(kat.get('gelesen'))})." if kat else "")
    if lagen.get(av.ZUWEISUNG):
        z = sorted(lagen[av.ZUWEISUNG])
        return _punkt(name, OFFEN,
                      f"{_zahl(len(z), 'Postfach', 'Postfächer')} ohne neue Fassung, {av.STUNDEN} Stunden nachdem "
                      f"sie andere erreicht hat (z. B. {z[0]}).", av.ZUWEISUNG_WEG)
    if lagen.get(av.AKTUALISIEREN):
        alt = sorted(lagen[av.AKTUALISIEREN])
        return {**_punkt(name, OFFEN,
                         f"{neu_text}{kat_text} Noch in keinem Postfach; {len(alt)} mit älterer "
                         f"(z. B. {alt[0]}).",
                         av.aktualisieren_weg(art, bool(stand.get("rechte_neu")))),
                "anlass": _anlass(stand), "hochladen": art}
    if lagen.get(av.VERTEILUNG):
        erledigt = " Im Admin Center aktualisiert." if av.im_katalog_aktuell(art, soll) else ""
        return _punkt(name, OK,
                      f"{neu_text}{erledigt} Verteilung läuft: {aktuell} von {gesamt} Postfächern "
                      f"aktuell. Nichts zu tun; Exchange braucht bis zu {av.STUNDEN} Stunden.{zusatz}")
    if not aktuell and not gemessen:
        return _punkt(name, ENTFAELLT, f"Bei keinem der {gesamt} geprüften Postfächer installiert.")
    zeiten = sorted(str((((h or {}).get("checks") or {}).get("addin_" + art) or {}).get("checked_at") or "")
                    for h in gesundheit.values() if isinstance(h, dict))
    stand = f", geprüft {zeiten[-1]}" if zeiten and zeiten[-1] else ""
    return _punkt(name, OK, f"{aktuell} von {gesamt} Postfächern aktuell "
                            f"(Stand der letzten Postfachprüfung{stand}).{zusatz}")


_ADDIN_STAENDE = {"verfassen": "_ADDIN_VERFASSEN_STAND", "knopf": "_ADDIN_MANIFEST_STAND",
                  "senden": "_ADDIN_SENDEN_STAND"}


def _addin_stand(art: str) -> dict:
    import settings_store
    st = settings_store.get(_ADDIN_STAENDE.get(art, "")) or {}
    return st if isinstance(st, dict) else {}


def _datum(iso: str | None) -> str:
    """„2026-11-20…“ → „20.11.2026“ (leer bleibt leer)."""
    t = str(iso or "")[:10].split("-")
    return f"{t[2]}.{t[1]}.{t[0]}" if len(t) == 3 else ""


def _fassung_text(soll: str, stand: dict) -> str:
    """„Neue Fassung 1.12.121 vom 20.11.2026 — Grund: … .“ Der Grund kommt aus
    dem Fassungs-Stand (webui/routen/addin.mit_fassung, seit v1.12.161); ältere
    Stände haben keinen, dann nur Fassung und Datum. Ohne Grund liest sich die
    Aufgabe nach jedem Update wie eine Folge DIESES Updates, auch wenn etwa eine
    Umbenennung Tage zuvor die Fassung erzeugt hat."""
    vom = f" vom {_datum(stand.get('seit'))}" if stand.get("seit") else ""
    grund = "; ".join(g for g in (stand.get("grund") or []) if isinstance(g, str))
    return f"Neue Fassung {soll}{vom}" + (f" — Grund: {grund}." if grund else ".")


def _anlass(stand: dict) -> str:
    """Kurzer Anlass für die Marke unter der Aufgabe (statt „seit v…“)."""
    return f"neue Fassung vom {_datum(stand.get('seit'))}" if stand.get("seit") else ""


def _addin_fassung() -> dict:
    return _addin_fassung_art("verfassen", "Verfassen-Add-in aktuell")


def _addin_bereitgestellt() -> dict:
    """Ist das Verfassen-Add-in im Admin Center bereitgestellt? Aus dem gemerkten
    Katalogstand (addin_verteilung.bereitstellung) — keine Abfrage; „Stand prüfen“
    im Einrichtungsassistenten aktualisiert ihn.

    Zutreffend in der Betriebsart „Add-in“ (dort ist es der zentrale Schritt) und
    überall, wo das Add-in eingeschaltet ist. Ohne beides entfällt die Prüfung."""
    import addin_verteilung as av
    import settings_store
    name = "Verfassen-Add-in bereitgestellt"
    nur_addin = settings_store.addin_modus()
    an = bool(settings_store.get("ADDIN_ENABLED"))
    if not (nur_addin or an):
        return _punkt(name, ENTFAELLT, "Das Add-in ist nicht eingeschaltet.")
    weg = "Einrichtung → Outlook Add-in: dort hochladen."
    if not an:
        return _punkt(name, OFFEN, "In der Betriebsart Add-in ist das Add-in nicht eingeschaltet.",
                      "Einrichtung → Outlook Add-in: „Outlook-Add-ins bereitstellen“ einschalten.")
    soll = str((settings_store.get("_ADDIN_VERFASSEN_STAND") or {}).get("version") or "")
    stand = av.bereitstellung("verfassen", soll) if soll else {"zustand": av.BEREIT_UNBEKANNT, "seit": ""}
    z = stand["zustand"]
    if av.bereitstellung_erledigt(z):
        return _punkt(name, OK, av.bereitstellung_text(stand)[1])
    if z == av.BEREIT_HOCHLADEN:
        return {**_punkt(name, OFFEN, "Im Admin Center fehlt das Add-in oder es liegt eine alte Fassung.", weg), "hochladen": "verfassen"}
    # Katalog nie gelesen: In der Betriebsart Add-in ist das die offene Aufgabe, sonst nur unbekannt.
    if nur_addin:
        return _punkt(name, OFFEN, "Der Stand der Bereitstellung ist unbekannt.", weg)
    return _punkt(name, UNBEKANNT, "Der Stand der Bereitstellung ist noch nicht abgefragt.", weg)


def _addin_senden_bereitgestellt() -> dict:
    """Ist das Add-in „S/MIME-Optionen“ im Admin Center bereitgestellt? Gleiche Quelle
    wie `_addin_bereitgestellt` (gemerkter Katalogstand), nur zutreffend, solange die
    Prüfung beim Senden eingeschaltet ist: Ohne das Add-in läuft sie nirgends, und ein
    Betreiber ohne diese Prüfung hat nichts zu tun. Das Manifest ist fest — es gibt nie
    ein Aktualisieren, nur das erste Bereitstellen."""
    import addin_verteilung as av
    import settings_store
    name = "Senden-Add-in bereitgestellt"
    if settings_store.get("SENDEN_PRUEFUNG_AKTIV") is not True:
        return _punkt(name, ENTFAELLT, "Die Prüfung beim Senden ist nicht eingeschaltet.")
    import health_check
    soll = next((a["version"] for a in health_check._addin_soll() if a["art"] == "senden"), "")
    stand = av.bereitstellung("senden", soll) if soll else {"zustand": av.BEREIT_UNBEKANNT, "seit": ""}
    z = stand["zustand"]
    weg = "Einrichtung → S/MIME-Optionen: dort hochladen."
    if av.bereitstellung_erledigt(z):
        return _punkt(name, OK, av.bereitstellung_text(stand)[1])
    if z == av.BEREIT_HOCHLADEN:
        return {**_punkt(name, OFFEN, "Im Admin Center fehlt das Add-in „S/MIME-Optionen“; ohne es läuft die "
                                      "Prüfung beim Senden nicht.", weg), "hochladen": "senden"}
    return _punkt(name, UNBEKANNT, "Der Stand der Bereitstellung ist noch nicht abgefragt.", weg)


def _rechte_fehlen() -> dict:
    """Fehlt der Gateway-App ein Recht, das der heutige Modus braucht? Aus dem gemerkten Stand
    (berechtigungen.fehlende); live prüft „Exchange erreichbar“."""
    import berechtigungen
    name = "Anwendungsrechte für den eingestellten Modus"
    fehlt, geprueft = berechtigungen.fehlende()
    if not geprueft:
        return _punkt(name, UNBEKANNT, "Noch nicht geprüft.")
    if not fehlt:
        return _punkt(name, OK, f"Vollständig (geprüft {_datum(geprueft)}).")
    return _punkt(name, OFFEN,
                  "Es fehlt: " + "; ".join(f"{f['name']} ({f['zweck']})" for f in fehlt) + ". Bis dahin nimmt die "
                  "betroffene Post Ersatzwege oder bleibt liegen.",
                  "Einrichtung → „Fehlende Berechtigungen erteilen“ (Admin-Anmeldung).")


def _app_bereich() -> dict:
    """Zugriff der Gateway-App auf ihre Postfächer eingeschränkt? (app_bereich.bewerten, gemerkter Stand)"""
    import app_bereich
    zustand, befund, zu_tun = app_bereich.bewerten()
    return _punkt("Zugriff der App auf Postfächer eingeschränkt",
                  {"ok": OK, "offen": OFFEN, "unbekannt": UNBEKANNT, "aus": ENTFAELLT}[zustand], befund, zu_tun)


def _gruppen_bezuege() -> dict:
    """Nennt eine Regel oder Kampagne eine Gruppe, die es nicht gibt? Sie wirkt dann bei niemandem."""
    import gruppen
    name = "Regeln und Kampagnen mit vorhandener Gruppe"
    weg = gruppen.verwaiste_bezuege()
    if not weg:
        return _punkt(name, OK, "Jede Regel und Kampagne nennt eine vorhandene Gruppe.")
    return _punkt(name, OFFEN, "Die Gruppe gibt es nicht mehr, deshalb ohne Wirkung: " + "; ".join(weg[:5])
                  + (f" und {len(weg) - 5} weitere" if len(weg) > 5 else "") + ".",
                  "Unter Postfächer → Gruppen und Regeln bzw. Signaturen → Kampagnen die richtige Gruppe wählen oder den "
                  "Eintrag löschen.")


def _aenderungsprotokoll() -> dict:
    """Lassen sich Änderungen gerade festhalten? Sie gehen auch ohne Protokoll durch, dann fehlt der Nachweis."""
    import aenderungsprotokoll
    import settings_store
    name = "Änderungsprotokoll"
    l = aenderungsprotokoll.luecke()
    if not l["anzahl"]:
        return _punkt(name, OK, "Änderungen werden festgehalten.")
    return _punkt(name, OFFEN, f"{_zahl(l['anzahl'], 'Eintrag fehlt', 'Einträge fehlen')} seit {settings_store.ortszeit(l['seit'])}: Das Protokoll "
                  "ließ sich nicht schreiben. Die Änderungen selbst gelten.",
                  "Freien Speicherplatz prüfen und die Rechte des Ordners data. Der Grund steht im technischen Protokoll. "
                  "Danach läuft es von selbst weiter.")


def _absender_unbestaetigt() -> dict:
    """Wartet Post, die von außen mit einer eigenen Absenderadresse kam und durch die Echtheitsprüfung fiel?"""
    import absender_echt
    import held_mails
    name = "Absender nicht bestätigt"
    n = held_mails.count(absender_echt.GRUND)
    if not n:
        return _punkt(name, OK, "Keine Mail wartet.")
    return _punkt(name, OFFEN,
                  f"{_zahl(n, 'Mail wartet', 'Mails warten')}: von außen angenommen, mit einer eigenen Absenderadresse, "
                  "und durch die Echtheitsprüfung von Exchange gefallen.",
                  "Warteschlange ansehen: Kennst du den Absender, zustellen, sonst löschen. Sendet ein Dienst für eure "
                  "Domäne, richte SPF und DKIM für ihn ein.")


def _addin_umstieg() -> dict:
    """Kommt die Umstellung auf die neue Aufteilung der Add-ins voran (addin_umstieg)? Offen nur, wenn das neue
    Verfassen-Add-in im Admin Center steht, sich aber über die Frist hinaus kein Postfach damit meldet — sonst geht
    es von selbst weiter."""
    import addin_umstieg as um
    import addin_verteilung as av
    name = "Umstellung der Add-ins"
    st = um.lage()
    if st["zustand"] in (um.AUS, um.FREI):
        return _punkt(name, ENTFAELLT, "Keine Umstellung offen." if st["zustand"] == um.AUS else
                      f"Knopf-Add-in freigegeben: {st['grund']}.")
    if st["gemeldet"]:
        return _punkt(name, OK, f"{st['umgestellt']} von {st['aktiv']} aktiven Postfächern nutzen das neue "
                                f"Verfassen-Add-in. Das Knopf-Add-in folgt spätestens am {_datum(st['frist'])}.")
    if st["zustand"] == um.BEREIT:
        return _punkt(name, OK, "Zuerst das Verfassen-Add-in aktualisieren (eigene Aufgabe), das Knopf-Add-in folgt danach.")
    seit = av._zeit(av.katalog("verfassen").get("gesehen") or "")
    if seit and av._jetzt() - seit < um.FRIST:
        return _punkt(name, OK, "Das neue Verfassen-Add-in wird verteilt; das dauert bis zu 3 Tage.")
    return _punkt(name, OFFEN, "Das neue Verfassen-Add-in ist bei keinem Postfach angekommen.",
                  "Admin Center → Integrierte Apps: Ist das Verfassen-Add-in bereitgestellt und bestätigt?")


def _addin_knopf_fassung() -> dict:
    """Wie `_addin_fassung`, für das Knopf-Add-in („Signatur und Abwesenheit“).
    Ein veralteter Knopf zeigt sich sonst allein als Warnung in der
    Postfachprüfung."""
    return _addin_fassung_art("knopf", "Knopf-Add-in aktuell")


def _addin_senden_fassung() -> dict:
    """Wie `_addin_fassung`, für das Add-in „S/MIME-Optionen“: Seine Fassung steigt nur bei einer
    Manifest-Änderung (Stand `_ADDIN_SENDEN_STAND`, wie bei den anderen Add-ins)."""
    return _addin_fassung_art("senden", "S/MIME-Add-in aktuell")


def _ohne_hybrid(name: str) -> dict | None:
    """EWS wirkt nur für Hybrid-Nutzer. Ohne den Haken „Hybrid-Nutzer einbeziehen“
    blenden die Einstellungen den Reiter „Exchange lokal“ aus (seit v1.12.113) —
    eine offene EWS-Aufgabe führte dann auf eine unsichtbare Karte. Deshalb
    entfallen alle EWS-Prüfungen gemeinsam über diesen Helfer."""
    import exo_mailboxes
    if exo_mailboxes.hybrid_eingeschaltet():
        return None
    return _punkt(name, ENTFAELLT, "Hybrid-Nutzer nicht einbezogen (Einstellungen → Mailfluss).")


def hybrid_ohne_ews() -> list[str]:
    """Verarbeitete Hybrid-Postfächer (MAILBOX_CONFIG, Haken „Hybrid-Nutzer einbeziehen“
    an), solange die Verbindung zu Exchange lokal (EWS) nicht eingetragen ist."""
    import exo_mailboxes
    import ews_onprem
    import settings_store
    if not exo_mailboxes.hybrid_eingeschaltet() or ews_onprem.konfiguriert():
        return []
    mc = settings_store.get("MAILBOX_CONFIG") or {}
    return sorted(str(c.get("primary") or c.get("email") or g) for g, c in mc.items()
                  if isinstance(c, dict) and c.get("hybrid") and (c.get("sig") or c.get("smime")))


def _ews_anbindung() -> dict:
    """Hat jedes verarbeitete Hybrid-Postfach seine Verbindung zu Exchange lokal? Ohne sie
    fehlen Abwesenheit, Zertifikatsbezug, die Signatur in OWA (lokal) und die Regelprobe für
    diese Postfächer — ein unvollständiger Aufbau, keine Grenze des Add-ins."""
    name = "Verbindung zu Exchange lokal für Hybrid-Postfächer"
    if (entfaellt := _ohne_hybrid(name)) is not None:
        return entfaellt
    fehlt = hybrid_ohne_ews()
    if not fehlt:
        return _punkt(name, OK, "Keine Hybrid-Postfächer ohne die Verbindung zu Exchange lokal.")
    return _punkt(name, OFFEN,
                  f"{_zahl(len(fehlt), 'Hybrid-Postfach', 'Hybrid-Postfächer')} ohne Verbindung zu Exchange lokal "
                  f"(z. B. {', '.join(fehlt[:3])}): Abwesenheit, Zertifikatsbezug und die Signatur in OWA (lokal) "
                  "gehen dort nicht.",
                  "Einstellungen → Exchange lokal: EWS-Adresse, Dienstkonto und Kennwort eintragen und speichern.")


def _je_organisation(pruefung) -> dict:
    """Prüfung einer Exchange-Organisation für alle: Bei mehreren zählt der schlechteste Zustand, der Befund nennt die
    betroffenen beim Namen."""
    import ews_organisation
    ergebnisse = []
    for org in ews_organisation.alle():
        with ews_organisation.mit(org):
            ergebnisse.append((ews_organisation.name(org), pruefung()))
    if len(ergebnisse) == 1:
        return ergebnisse[0][1]
    zustand = next(z for z in (OFFEN, UNBEKANNT, OK, ENTFAELLT) if any(p["zustand"] == z for _, p in ergebnisse))
    treffer = [(n, p) for n, p in ergebnisse if p["zustand"] == zustand]
    return {**treffer[0][1], "befund": " ".join(f"{n}: {p['befund']}" for n, p in treffer)}


def _ews_zuordnung() -> dict:
    """Bei mehreren Exchange-Organisationen: Ist für jedes Hybrid-Postfach nachgewiesen, in welcher es liegt? Ohne
    Nachweis greift das Gateway nicht zu (ews_organisation). Nur der gespeicherte Stand."""
    import ews_organisation
    name = "Hybrid-Postfächer einer Exchange-Organisation zugeordnet"
    if (entfaellt := _ohne_hybrid(name)) is not None:
        return entfaellt
    if not ews_organisation.nachweis_noetig():
        return _punkt(name, ENTFAELLT, "Nur eine Exchange-Organisation.")
    u = ews_organisation.uebersicht()
    if not u["offen_zahl"]:
        return _punkt(name, OK, "Jedes Hybrid-Postfach ist zugeordnet.")
    b = u["offen"][0]
    if all(o["grund"] == "noch nicht geprüft" for o in u["offen"]):
        return _punkt(name, UNBEKANNT, f"{_zahl(u['offen_zahl'], 'Postfach', 'Postfächer')} noch nicht geprüft.",
                      "Einstellungen → Exchange lokal → „Neu zuordnen“.")
    return _punkt(name, OFFEN,
                  f"{_zahl(u['offen_zahl'], 'Hybrid-Postfach', 'Hybrid-Postfächer')} ohne Zuordnung. {b['adresse']}: {b['grund']}.",
                  "Einstellungen → Exchange lokal: Liste „Ohne Zuordnung“ ansehen, Ursache beheben, „Neu zuordnen“.")


def _ews_bereich() -> dict:
    """Verweigert Exchange lokal dem EWS-Dienstkonto Hybrid-Postfächer
    (ErrorImpersonateUserDenied/ErrorImpersonationDenied)?

    Das Gateway kann den Management Scope der lokalen Organisation nicht selbst
    erweitern — es spricht dort nur EWS mit dem Dienstkonto, keine
    Verwaltungsshell. Sammelt die Ablehnungen aus der Prüfung der einzelnen
    Postfächer. Liest nur den Gesundheitsbestand (`ews_code` aus
    health_check._check_ews_zugriff/_check_postfach_lesen), fragt nichts live ab."""
    import settings_store
    name = "EWS-Zugriff auf alle Hybrid-Postfächer"
    if (entfaellt := _ohne_hybrid(name)) is not None:
        return entfaellt
    import ews_organisation
    if not any(ews_organisation.wert("EWS_ONPREM_URL", o) for o in ews_organisation.alle()):
        return _punkt(name, ENTFAELLT, "Anbindung an Exchange lokal (EWS) nicht eingerichtet.")
    import gesundheit_store
    gesundheit = gesundheit_store.alle()
    abgelehnt: dict[str, str] = {}
    for email, h in gesundheit.items():
        checks = (h or {}).get("checks") or {} if isinstance(h, dict) else {}
        for c in (checks.get("abwesenheit"), checks.get("postfach_lesen")):
            if isinstance(c, dict) and c.get("ews_code"):
                abgelehnt[email] = c["ews_code"]
    if not abgelehnt:
        return _punkt(name, OK, "Keine Ablehnung durch Exchange lokal in der letzten Postfachprüfung.")
    namen = sorted(abgelehnt)
    if any(v == "ErrorImpersonationDenied" for v in abgelehnt.values()):
        weg = ("In der Exchange-Verwaltungsshell dem Dienstkonto die Rolle zuweisen: "
               "New-ManagementRoleAssignment -Role ApplicationImpersonation -User <Konto> "
               "-CustomRecipientWriteScope <Scope>. Danach Postfächer → Aktualisieren.")
    else:
        weg = ("Diese Postfächer liegen außerhalb des Management Scope des Dienstkontos. "
               "Einstellungen → Exchange lokal → Zugriffsbereich: Einrichtung über eine "
               "Gruppe — danach nimmt das Gateway neue Hybrid-Nutzer selbst auf. Oder in der "
               "Exchange-Verwaltungsshell den Scope erweitern (Get-ManagementScope zeigt den "
               "Filter). Danach Postfächer → Aktualisieren.")
    if len(namen) == 1:
        befund = f"Exchange lokal verweigert dem Dienstkonto das Postfach {namen[0]}."
        weg = weg.replace("Diese Postfächer liegen", "Dieses Postfach liegt", 1)
    else:
        befund = (f"Exchange lokal verweigert dem Dienstkonto {len(namen)} Postfächer "
                  f"(z. B. {', '.join(namen[:3])}).")
    return _punkt(name, OFFEN, befund, weg)


def _ews_gruppe() -> dict:
    return _je_organisation(_ews_gruppe_einer)


def _ews_gruppe_einer() -> dict:
    """Entsprechen die Mitglieder der Gruppe des EWS-Dienstkontos dem Soll
    (Hybrid-Nutzer mit Signatur oder S/MIME)? Seit v1.12.92. Nur lokal: letzte
    Messung (ews_bereich.abgleichen, stündlich im Scheduler) gegen das aktuelle
    Soll — so erscheint ein frisch aktivierter Hybrid-Nutzer sofort, auch mit
    ausgeschalteter automatischer Pflege."""
    import ews_bereich
    name = "Gruppe des EWS-Dienstkontos entspricht dem Soll"
    if (entfaellt := _ohne_hybrid(name)) is not None:
        return entfaellt
    a = ews_bereich.abweichung()
    gruppe = ews_bereich.gruppe_name()
    weg = ("Einstellungen → Exchange lokal → Zugriffsbereich → „Jetzt abgleichen“ "
           "(oder „Mitglieder automatisch pflegen“ einschalten).")
    if a["zustand"] == "entfaellt":
        return _punkt(name, ENTFAELLT, "Zugriffsbereich nicht über eine Gruppe eingerichtet.")
    if a["zustand"] == "unbekannt":
        return _punkt(name, UNBEKANNT, a.get("grund", "Noch nicht abgeglichen."), weg)
    if a["zustand"] == "ok":
        return _punkt(name, OK, f"Gruppe {gruppe} entspricht dem Soll.")
    teile = []
    if a["fehlen"]:
        teile.append(f"{len(a['fehlen'])} Hybrid-Postfächer fehlen (z. B. {', '.join(a['fehlen'][:3])})")
    if a["zuviel"]:
        teile.append(f"{len(a['zuviel'])} Mitglieder ohne Signatur/S/MIME (z. B. "
                     f"{', '.join(a['zuviel'][:3])})")
    if a["nicht_gefunden"]:
        teile.append(f"{len(a['nicht_gefunden'])} Adressen ohne Benutzerobjekt im AD "
                     f"(z. B. {', '.join(sorted(a['nicht_gefunden'])[:3])})")
    if a["fehler"]:
        teile.append(f"{len(a['fehler'])} Änderungen gescheitert ({a['fehler'][0].get('detail', '')[:80]})")
    return _punkt(name, OFFEN, f"Gruppe {gruppe}: " + "; ".join(teile) + ".", weg)


def _ews_kontowechsel() -> dict:
    return _je_organisation(_ews_kontowechsel_einer)


def _ews_kontowechsel_einer() -> dict:
    """Wartet ein neu angelegtes EWS-Dienstkonto auf die Exchange-Befehle und
    „Prüfen“ (ews_bereich.ausstehend)? Seit v1.12.96 wird es erst nach
    bestandener Prüfung wirksam — bis dahin ist der Wechsel offen. Nur lokal."""
    import ews_bereich
    name = "Kein Wechsel des EWS-Dienstkontos offen"
    if (entfaellt := _ohne_hybrid(name)) is not None:
        return entfaellt
    neu = ews_bereich.ausstehend()
    if not neu:
        return _punkt(name, ENTFAELLT if not ews_bereich.eingerichtet() else OK,
                      "Kein neues Dienstkonto ausstehend.")
    alt = ews_bereich.wirksames_konto() or "—"
    return _punkt(name, OFFEN,
                  f"Neues Dienstkonto {neu} wartet auf die Exchange-Befehle und „Prüfen“ — bis "
                  f"dahin arbeitet das Gateway mit {alt}.",
                  "Einstellungen → Exchange lokal → Zugriffsbereich: Scope und "
                  "Rollenzuweisung in der Exchange-Verwaltungsshell ausführen, danach „Prüfen“ — "
                  "oder „Ausstehendes Konto verwerfen“.")


def _dynamische_gruppen_stand() -> dict:
    """Ist der Entra-Schnappschuss der dynamischen Gruppen frisch (≤ 24 h)? Nur
    lokal: liest Datei und Stand, fragt Graph nicht. Ein alter Stand leert keine
    Gruppe — aber Mitglieder folgen dann nicht mehr den Attributen in Entra."""
    import dynamische_gruppen as dg
    name = "Entra-Schnappschuss der dynamischen Gruppen aktuell"
    if not dg.hat_dynamische():
        return _punkt(name, ENTFAELLT, "Keine dynamische Gruppe angelegt.")
    st = dg.status()
    weg = ("Postfächer → Interne Gruppen → Regel einer dynamischen Gruppe → „Entra neu einlesen“. "
           "Scheitert es, steht der Grund dort; nötig ist das Recht User.Read.All der App.")
    fehler = (st.get("letzter_fehler") or {}).get("text", "")
    alter = dg.alter_s()
    if alter is None:
        return _punkt(name, OFFEN, "Noch kein Entra-Schnappschuss eingelesen — Entra-Bedingungen "
                                   "gelten als leer." + (f" Letzter Versuch: {fehler}" if fehler else ""), weg)
    if alter > dg.ALTER_WARNUNG_S:
        return _punkt(name, OFFEN, f"Schnappschuss vom {st['stand']} ist älter als 24 Stunden — "
                                   "Mitglieder folgen Änderungen in Entra nicht mehr."
                      + (f" Letzter Versuch: {fehler}" if fehler else ""), weg)
    return _punkt(name, OK, f"Schnappschuss vom {st['stand']}: {st['zugeordnet']} Postfächer "
                            f"zugeordnet, {st['ohne_treffer']} ohne Entra-Eintrag.")


def _richtlinien_ruhend() -> dict:
    """Ruht noch eine Postfach-Wahl, die bis v1.12.98 galt? Die Umstellung auf
    zwei Ebenen (settings_store._migrate_v8_to_v9) hat sie in
    RICHTLINIE_RUHT_SEIT_UMSTELLUNG festgehalten: Seither schreibt die
    Gruppen-Regel fest. Offen, solange eine davon noch ruht — erledigt durch
    Verwerfen der Wahl, Anpassen der Regel oder Ausschalten des Schalters.
    Nur lokal."""
    import policies
    import settings_store
    name = "Keine ruhende Zuweisung aus der Umstellung"
    erfasst = settings_store.get("RICHTLINIE_RUHT_SEIT_UMSTELLUNG") or {}
    if not isinstance(erfasst, dict) or not erfasst:
        return _punkt(name, ENTFAELLT, "Die Umstellung hat keine wirksame Wahl gesperrt.")
    mc = settings_store.get("MAILBOX_CONFIG") or {}
    fest = policies.festgeschrieben_schluessel([k for k in erfasst if k in mc], mc)
    offen = []
    for key, f in fest.items():
        ruht = [s for s in policies.ruhende_wahl(mc[key], f) if s in (erfasst.get(key) or [])]
        if ruht:
            offen.append(f"{mc[key].get('primary') or key} ({', '.join(ruht)})")
    if not offen:
        return _punkt(name, OK, "Alle bei der Umstellung gesperrten Zuweisungen sind geklärt.")
    return _punkt(name, OFFEN,
                  f"{_zahl(len(offen), 'Postfach', 'Postfächer')}: Zuweisung am Postfach galt bis v1.12.98, ruht seither "
                  f"unter einer Gruppen-Regel — {', '.join(offen[:5])}"
                  + (" …" if len(offen) > 5 else ""),
                  "Postfächer → Filter „nur ruhende Zuweisungen“: die Postfächer ankreuzen, als Aktion "
                  "„Ruhende Zuweisungen verwerfen“ wählen und speichern, oder die Gruppen-Regel anpassen — oder "
                  "Einstellungen → Signatur → Erweitert: „Gruppen-Regeln "
                  "sperren die Zuweisung am Postfach“ ausschalten.")


def _waechter_code() -> dict:
    """Läuft auf jedem Azure-Wächter der Function-Code, den dieses Gateway
    mitbringt? Vor v1.11.64 wurde er nur beim Anlegen hochgeladen; ein Fix am
    Wächter erreichte bestehende Wächter dann nie. Liest nur das Register."""
    name = "Bypass-Wächter aktuell"
    try:
        import waechter_register
        import watchdog_deploy
        soll = watchdog_deploy.code_stand()
        azure = [w for w in waechter_register.liste() if w.get("kind") == "azure"]
    except Exception as exc:                                 # noqa: BLE001
        return _punkt(name, UNBEKANNT, f"Register nicht lesbar: {exc}")
    if not azure:
        return _punkt(name, ENTFAELLT, "Kein Azure-Wächter eingerichtet.")
    # Auch die Einstellungen, die aus der Konfiguration folgen (Regelname,
    # Health-Adresse) — ältere Wächter haben sie nur vom Anlegen. Ein Wächter ohne
    # gemerkten Stand gilt als veraltet: Was er hat, weiss niemand.
    einst = watchdog_deploy.einstellungen_stand()
    alt = [w.get("name") or w.get("id") for w in azure
           if (w.get("azure") or {}).get("code_stand") != soll
           or (w.get("azure") or {}).get("einstellungen_stand") != einst]
    if not alt:
        return _punkt(name, OK, f"{len(azure)} Azure-Wächter mit aktuellem Code und Einstellungen.")
    return _punkt(name, OFFEN, f"{len(alt)} Azure-Wächter mit älterem Code oder veralteten "
                               f"Einstellungen (Regelname, Health-Adresse; z. B. {alt[0]}).",
                  "Einstellungen → Betrieb → Bypass-Wächter → beim Wächter „Code aktualisieren“ "
                  "(braucht den Azure-Login wie beim Anlegen).")


def _key_vault_zugriff() -> dict:
    """Ist ein eingetragener Key Vault auch nutzbar? Eine halbe Einrichtung
    (Adresse gespeichert, Rolle der App fehlt) fällt sonst nirgends auf:
    Jeder Schlüssel bleibt lokal, die Postfach-Prüfung nennt das neutral
    „Lokaler Schlüssel — nicht in Key Vault“. Fragt selbst nicht beim Vault
    nach (läuft bei jedem Seitenaufbau), sondern liest den letzten Befund aus
    Signieren, Statusprüfung oder „Verbindung testen“ (keyvault._zugriff_merken)."""
    name = "Key Vault nutzbar"
    try:
        import keyvault
        import settings_store
        url = keyvault.vault_url().strip().rstrip("/") if keyvault.is_configured() else ""
    except Exception as exc:                                 # noqa: BLE001
        return _punkt(name, UNBEKANNT, f"Einstellung nicht lesbar: {exc}")
    if not url:
        return _punkt(name, ENTFAELLT, "Kein Key Vault eingetragen.")
    befund = settings_store.get("KV_ZUGRIFF") or {}
    if befund.get("url") != url:
        return _punkt(name, UNBEKANNT, "Noch nicht geprüft.",
                      "Einrichtung → Azure Key Vault → „Verbindung testen“.")
    if befund.get("zustand") == "verweigert":
        return _punkt(name, OFFEN,
                      "Key Vault eingetragen, aber die App darf ihn nicht lesen (403) — "
                      "S/MIME-Schlüssel bleiben lokal.",
                      "Einrichtung → Azure Key Vault → „Verbindung testen“, dann „Rolle "
                      "sicherstellen (Crypto Officer)“. Wird kein Vault gebraucht: Adresse "
                      "leeren und speichern.")
    return _punkt(name, OK, "Datenzugriff auf den Key Vault vorhanden.")


def _debug_aufzeichnung() -> dict:
    """Läuft eine Debug-Aufzeichnung (ganze Mails im Arbeitsspeicher)? Nur lokal; solange sie läuft, ist das offen —
    sie endet von selbst, kann aber sofort beendet werden."""
    name = "Debug-Aufzeichnung läuft"
    import mime_observatory
    st = mime_observatory.stand()
    if not st["aktiv"]:
        return _punkt(name, OK, "Es läuft keine Aufzeichnung.")
    import time as _t
    rest = max(1, int((st["bis"] - _t.time()) // 60) + 1)
    return _punkt(name, OFFEN,
                  f"Das Gateway zeichnet Mails nach einem Filter auf (noch etwa {rest} Min, bisher {st['gezaehlt']} Mails, "
                  "nur im Arbeitsspeicher).",
                  "Debug → Aufzeichnung: ansehen und beenden. Nach dem Ende ist sie noch 15 Min ansehbar, danach wird sie geleert.")


def _notbetrieb_passphrase() -> dict:
    """Notbetrieb: Ist die Kopie entsperrt, und weiß jemand die Passphrase? Nur lokal. Die Kopie entsperrt sich nach
    einem Neustart nicht von selbst; ohne bekannte Passphrase ist sie danach nicht mehr lesbar."""
    name = "Passphrase für die Kopie des EXO-Ausfallschutzes"
    import notbetrieb
    import notbetrieb_schluessel as nbs
    if not notbetrieb.funktion_aktiv():
        return _punkt(name, ENTFAELLT, "Der EXO-Ausfallschutz (Vorschau) ist aus.")
    z = nbs.zustand()
    if z in nbs.GEFAHR:
        return _punkt(name, ENTFAELLT, "Siehe „Kopie des EXO-Ausfallschutzes ist lesbar“.")
    if z == "nicht_eingerichtet":
        return _punkt(name, ENTFAELLT, "Verschlüsselung der Kopie noch nicht eingerichtet (siehe „EXO-Ausfallschutz ist bereit“).")
    if z == "gesperrt":
        return _punkt(name, OFFEN, "Die Kopie ist gesperrt: Der Abgleich ruht, und im Notfall wäre nichts lesbar.",
                      "EXO-Ausfallschutz → Verschlüsselung der Kopie → Passphrase eingeben.")
    if not nbs.passphrase_bestaetigt():
        return _punkt(name, OFFEN, "Die Passphrase der Kopie ist noch nicht bestätigt. Ohne sie ist die Kopie nach jedem "
                      "Neustart gesperrt und nicht mehr lesbar.",
                      "EXO-Ausfallschutz → Verschlüsselung der Kopie → Passphrase eingeben und „Passphrase bestätigen“; "
                      "ist sie nicht mehr auffindbar: „Neue Passphrase erzeugen“ und ablegen.")
    return _punkt(name, OK, "Die Kopie ist entsperrt, die Passphrase ist bestätigt.")


def _notbetrieb_kopie_lesbar() -> dict:
    """Passen Kopie, Schlüssel und Schlüsseldatei zusammen (notbetrieb_schluessel.GEFAHR)? Auch bei ausgeschalteter
    Funktion: Dann liegen Daten da, die verloren gehen oder zu keinem Schlüssel mehr passen. Nur lokal; die Probe der
    Datenbank läuft einmal je Prozess und Dateistand."""
    name = "Kopie des EXO-Ausfallschutzes ist lesbar"
    import notbetrieb_schluessel as nbs
    try:
        z = nbs.zustand()
    except Exception as exc:                 # noqa: BLE001 — belegt, voll, E/A: kein Befund über die Kopie
        return _punkt(name, UNBEKANNT, f"Nicht prüfbar: {str(exc)[:120]}", "Erneut versuchen; der Grund steht im Protokoll.")
    if z in nbs.GEFAHR:
        return _punkt(name, OFFEN, *nbs.GEFAHR[z])
    if z == "nicht_eingerichtet":
        return _punkt(name, ENTFAELLT, "Keine verschlüsselte Kopie.")
    return _punkt(name, OK, "Kopie, Schlüssel und Schlüsseldatei passen zusammen.")


def _notbetrieb_kopie_verschluesselt() -> dict:
    """Liegt die Notbetrieb-Kopie ausschließlich verschlüsselt auf der Platte? Nur lokal: liest die Zählung, die der
    Takt alle 15 Minuten ablegt (nbs.klartext_pruefen) — unabhängig davon, ob der Notbetrieb eingeschaltet ist, denn
    Dateien einer früheren Fassung bleiben sonst unbemerkt liegen."""
    name = "Kopie des EXO-Ausfallschutzes ist verschlüsselt"
    import time

    import notbetrieb_schluessel as nbs
    if not nbs.kopie_vorhanden():
        return _punkt(name, ENTFAELLT, "Keine Kopie auf dem Datenträger.")
    st = nbs.klartext_stand()
    if not st or time.time() - float(st.get("ts") or 0) > 2 * 86400:
        return _punkt(name, UNBEKANNT, "Noch nicht geprüft (der Takt zählt alle 15 Minuten).",
                      "Warte den nächsten Takt ab; bleibt es so, ist der Hintergrunddienst nicht aktiv.")
    n = int(st.get("anzahl") or 0)
    if n == 0:
        return _punkt(name, OK, "Alle Dateien der Kopie sind verschlüsselt.")
    z = nbs.zustand()
    tun = {"nicht_eingerichtet": "EXO-Ausfallschutz → Verschlüsselung der Kopie → „Einrichten“ verschlüsselt die vorhandene "
                                 "Kopie. Oder dort „Kopie verwerfen“ (sie baut sich aus Exchange neu auf).",
           "gesperrt": "EXO-Ausfallschutz → Verschlüsselung der Kopie → Passphrase eingeben; danach wird der Rest "
                       "verschlüsselt.",
           "entsperrt": "Der nächste Takt verschlüsselt den Rest. Bleibt es so, steht der Grund im Protokoll.",
           **{k: v[1] for k, v in nbs.GEFAHR.items()}}[z]
    return _punkt(name, OFFEN, f"Unverschlüsselte Dateien der Kopie (Mails und Datenbank) auf dem Datenträger: {n}.", tun)


def _notbetrieb_lokal() -> dict:
    """Notbetrieb eingeschaltet → ist er bereit? Für Abnahme UND Sammelpunkt
    (aufgaben) — daher OHNE Netzabfrage: die Erreichbarkeit des
    Domänencontrollers und den MX prüft „Jetzt prüfen“ auf der Seite
    Notbetrieb (notbetrieb_bereitschaft). Was nur das Netz klären kann
    (UNBEKANNT), bleibt hier außen vor."""
    name = "EXO-Ausfallschutz ist bereit"
    import notbetrieb
    if not notbetrieb.funktion_aktiv():
        return _punkt(name, ENTFAELLT, "Der EXO-Ausfallschutz (Vorschau) ist aus.")
    import notbetrieb_bereitschaft
    luecken = [q for q in notbetrieb_bereitschaft.pruefen(mit_netz=False)["punkte"] if q["zustand"] == OFFEN]
    if not luecken:
        return _punkt(name, OK, "Kopie, Rechte, Profile, Kontakte, Versand und Zertifikat bereit "
                      "(Domänencontroller und MX: EXO-Ausfallschutz → „Jetzt prüfen“).")
    return _punkt(name, OFFEN, "; ".join(f"{q['name']}: {q['befund']}" for q in luecken)[:300],
                  luecken[0].get("zu_tun") or "EXO-Ausfallschutz → Bereitschaft.")


def _teams_katalog_signatur() -> dict:
    """Self-Service-App im Teams-Katalog so aktuell wie das Paket? Nur der
    gemerkte Stand (teams_katalog.pruefung), kein Netz."""
    import teams_katalog
    return teams_katalog.pruefung("signatur")


def _teams_katalog_notfall() -> dict:
    """Wie _teams_katalog_signatur, für die Teams-App „Notfall-Mail“."""
    import teams_katalog
    return teams_katalog.pruefung("notfall")


def _tenant_ohne_kennung_anhaltend() -> dict:
    """Aufgabe zur Herkunftsprüfung: Post aus dem Exchange-Weg kommt auch an mehreren Tagen ohne Tenant-Kennung
    an, die strenge Prüfung ist aber aus. Ein einzelner Ausreißer meldet nichts; die Abnahme-Zeile
    `_tenant_herkunft` bleibt die vollständige Auskunft."""
    import settings_store
    import stats
    name = "Post ohne Tenant-Kennung hält an"
    if settings_store.get("RELAY_TENANT_CHECK") is False or settings_store.get("RELAY_TENANT_STRENG") is True:
        return _punkt(name, OK, "Die strenge Herkunftsprüfung ist eingeschaltet oder bewusst ausgeschaltet.")
    tage = stats.tage_mit("tenant_ohne_kopf", 3)
    if tage >= 2:
        return _punkt(name, OFFEN,
                      f"An {tage} der letzten 3 Tage kam Post aus dem Exchange-Weg ohne Tenant-Kennung und wurde "
                      "angenommen; die Herkunftsprüfung weist sie nicht ab.",
                      "Im Protokoll nach „keine CrossTenant-Id“ suchen und die Quelle klären; danach unter "
                      "Einstellungen → Mailfluss: „Post ohne Tenant-Kennung abweisen“ einschalten.")
    return _punkt(name, OK, "Keine anhaltende Post ohne Tenant-Kennung.")


def _graph_rueckfall() -> dict:
    """Hinweiszeile (kein Befund): Im Modus smtp geht die eigene Post über den Smarthost, Graph ist nur der Rückfall.
    Fehlt der Graph-Zugang, entfällt der Rückfall — ein gescheiterter SMTP-Versand landet dann in der Warteschlange."""
    import settings_store
    name = "Graph-Rückfall für eigene Post"
    if settings_store.reinject_mode() != "smtp":
        return _punkt(name, ENTFAELLT, "Nur im Modus SMTP: Dort ist Graph der Rückfall der eigenen Post.")
    try:
        import graph_client
        token = graph_client._acquire_token()
    except Exception as exc:                             # noqa: BLE001
        return _punkt(name, UNBEKANNT, f"Graph-Zugang nicht prüfbar ({type(exc).__name__}).")
    if token:
        return _punkt(name, OK, "Graph-Zugang vorhanden: Scheitert der SMTP-Versand der eigenen Post, greift Graph.")
    return _punkt(name, OK, "Hinweis: Graph-Rückfall nicht verfügbar (kein Graph-Zugang). Scheitert der SMTP-Versand "
                  "der eigenen Post, geht sie in die Warteschlange.")


QUELL_IP_ANLAUF_S = 900   # so lange nach dem Start ist eine noch leere Liste normal


def _quell_ip_liste_leer() -> dict:
    """Aufgabe zur Quell-IP-Prüfung: Die Liste der Exchange-Bereiche ist nach dem Anlauf leer (oder veraltet),
    sodass die Prüfung jede Quelle durchlässt. Eine bewusst abgeschaltete Prüfung ist hier kein Befund
    (die Abnahme-Zeile `_quell_ip_liste` zeigt sie weiter)."""
    import settings_store
    import smtp_acl
    import stats
    from datetime import datetime, timezone
    if settings_store.get("SMTP_SOURCE_ACL_ENABLED") is False:
        return _punkt("Quell-IP-Liste leer", OK, "Die Prüfung ist bewusst ausgeschaltet.")
    try:
        lauf = (datetime.now(timezone.utc) - datetime.fromisoformat(stats.get_session_start())).total_seconds()
    except Exception:                                    # noqa: BLE001
        lauf = QUELL_IP_ANLAUF_S + 1
    if not smtp_acl.range_count() and lauf < QUELL_IP_ANLAUF_S:
        return _punkt("Quell-IP-Liste leer", OK, "Das Gateway ist eben erst gestartet; die Liste wird geladen.")
    p = _quell_ip_liste()
    return p if p["zustand"] == OFFEN else _punkt("Quell-IP-Liste leer", OK, p.get("befund", ""))


PRUEFUNGEN = (_aussenadresse, _tls, _listener_zertifikate, _tls_neustart, _anmeldung, _naa, _exchange,
              _postfaecher, _signaturvorlage, _nachrichten_vorgabe, _neue_information, _portal_zustellung, _vorlage_standard_doppelt, _rueckweg, _regel_empfaenger, _regel_kennung,
              _regel_auto_ausnahme, _regel_vorrang, _gateway_name_passt, _eingang_connector_altlast, _eingang_connector_fehlt, _implicit_anmeldung,
              _rechte_fehlen, _app_bereich, _gruppen_bezuege, _aenderungsprotokoll, _absender_unbestaetigt, _addin_rollen, _addin_bereitgestellt, _addin_fassung, _addin_umstieg, _addin_knopf_fassung, _addin_senden_fassung, _addin_senden_bereitgestellt, _ews_anbindung, _ews_zuordnung, _ews_bereich, _ews_gruppe, _ews_kontowechsel, _dynamische_gruppen_stand, _richtlinien_ruhend, _waechter_code, _key_vault_zugriff, _benachrichtigung, _automatische_sicherung, _verteilerliste_extern, _anmeldenachweis,
              _smime_schluessel, _vertragsbedingungen, _erneuerung_unentschieden,
              _ablauf_ohne_erneuerung, _postfach_abgleich, _erneuerung_gescheitert,
              _admin_passwort, _update_dienst, _daten_getrennt, _fair_use, _wartende_zertifikate, _tls_rueckweg, _direktversand_probe, _dmarc_berichte,
              _smime_regeln_stand,
              _bestand_durchsicht, _castle_ohne_freigabe, _ausnahmen_wirkungslos, _tenant_herkunft, _quell_ip_liste, _exo_erkennung,
              _tenant_ohne_kennung_anhaltend, _quell_ip_liste_leer, _graph_rueckfall,
              _csp_berichte, _notbetrieb_lokal, _debug_aufzeichnung, _notbetrieb_passphrase, _notbetrieb_kopie_lesbar,
              _notbetrieb_kopie_verschluesselt, _teams_katalog_signatur, _teams_katalog_notfall)


# Modus „Add-in“ (REINJECT_MODE=addin): Nichts fließt durch das Gateway — es gibt
# keinen Rückweg, keine Transportregeln, kein S/MIME, keinen Port 25. Diese
# Prüfungen betreffen genau das und sind dort „nicht zutreffend“ (ENTFAELLT),
# statt Lücken zu melden, die es nicht gibt. Jede Prüfung in PRUEFUNGEN steht in
# GENAU einer der beiden Listen (tests/test_modus_addin.py) — eine neue Prüfung
# muss sich also entscheiden.
NUR_MIT_GATEWAY = {
    "_rueckweg": "Post geht an Exchange zurück",
    "_ausnahmen_wirkungslos": "Ausnahmen im Mailfluss",
    "_absender_unbestaetigt": "Post von außen mit eigener Absenderadresse",
    "_regel_empfaenger": "Signatur-Regel ohne Empfängerbedingung",
    "_regel_kennung": "Regel erkennt bearbeitete Post",
    "_regel_auto_ausnahme": "Regel lässt automatische Post aus",
    "_regel_vorrang": "Keine fremde Stop-Regel vor den Gateway-Regeln",
    "_gateway_name_passt": "Gateway-Name passt zu Exchange",
    "_eingang_connector_altlast": "Eingangs-Connector ohne Aufgabe",
    "_eingang_connector_fehlt": "Eingangs-Connector für SMTP",
    "_waechter_code": "Azure-Wächter: Programmstand",
    "_key_vault_zugriff": "Key Vault nutzbar",
    "_smime_schluessel": "S/MIME-Schlüssel auf der Platte",
    "_erneuerung_unentschieden": "S/MIME-Erneuerung offen",
    "_ablauf_ohne_erneuerung": "S/MIME-Zertifikat läuft ohne Erneuerung ab",
    "_postfach_abgleich": "Postfächer an Exchange übertragen",
    "_erneuerung_gescheitert": "Zertifikatserneuerung gescheitert, Postfach ohne Zertifikat",
    "_tls_rueckweg": "TLS-Prüfung des Rückwegs",
    "_listener_zertifikate": "Zertifikate des SMTP-Listeners",
    "_direktversand_probe": "Direktversand",
    "_dmarc_berichte": "DMARC-Berichte",
    "_smime_regeln_stand": "S/MIME-Regeln",
    "_quell_ip_liste": "Adressbereiche von Exchange",
    "_exo_erkennung": "Exchange-Erkennung am Eingang",
    "_tenant_herkunft": "Herkunft der Post aus dem Exchange-Weg",
    "_tenant_ohne_kennung_anhaltend": "Post ohne Tenant-Kennung hält an",
    "_quell_ip_liste_leer": "Liste der Exchange-Bereiche leer",
    "_graph_rueckfall": "Graph-Rückfall für eigene Post",
    "_notbetrieb_lokal": "Notbetrieb",
    "_debug_aufzeichnung": "Debug-Aufzeichnung läuft",
    "_notbetrieb_passphrase": "Passphrase der Notbetrieb-Kopie",
    "_notbetrieb_kopie_verschluesselt": "Notbetrieb-Kopie verschlüsselt",
    "_notbetrieb_kopie_lesbar": "Notbetrieb-Kopie lesbar",
    "_wartende_zertifikate": "Wartende Empfängerzertifikate",
    "_bestand_durchsicht": "Empfängerzertifikate ohne Aussteller",
    "_castle_ohne_freigabe": "Bezugsweg und Aussteller von Zertifikaten",
}


def _nur_notbetrieb() -> bool:
    import settings_store
    return settings_store.nur_notbetrieb()


def gilt_im_modus(pruefung) -> bool:
    """Trifft diese Prüfung im aktuellen Betriebsmodus zu?"""
    import verarbeitung
    return not (not verarbeitung.braucht_gateway() and pruefung.__name__ in NUR_MIT_GATEWAY)


def _ein_punkt(pruefung) -> dict:
    if not gilt_im_modus(pruefung):
        return _punkt(NUR_MIT_GATEWAY[pruefung.__name__], ENTFAELLT,
                      "Betriebsrolle „Nur EXO-Ausfallschutz“: Post läuft nicht durch das Gateway — nicht zutreffend."
                      if _nur_notbetrieb() else
                      "Modus Add-in: Post läuft nicht durch das Gateway — nicht zutreffend.")
    try:
        return pruefung()
    except Exception as exc:                          # noqa: BLE001
        log.warning("Abnahme: %s fehlgeschlagen: %s", pruefung.__name__, exc)
        return _punkt(
            pruefung.__name__.lstrip("_").replace("_", " ").capitalize(),
            UNBEKANNT, str(exc)[:150],
            "Die Prüfung selbst ist gescheitert — das ist kein Freibrief.")


def bericht() -> dict:
    """Alle Punkte prüfen. Ein Fehler in einem Punkt kippt nicht den Rest.

    Nebeneinander (höchstens 8 zugleich), Reihenfolge wie in PRUEFUNGEN: Zwei
    Punkte bauen je eine PowerShell-Sitzung zu Exchange auf (~15 s); nacheinander
    dauert die Abnahme auf schwacher Hardware rund 40 s."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="abnahme") as pool:
        punkte = list(pool.map(_ein_punkt, PRUEFUNGEN))

    offen = [p for p in punkte if p["zustand"] == OFFEN]
    unbekannt = [p for p in punkte if p["zustand"] == UNBEKANNT]
    return {
        "punkte": punkte,
        "offen": len(offen),
        "unbekannt": len(unbekannt),
        # `bereit` verlangt ausdrücklich AUCH null unbekannte Punkte: Eine
        # gescheiterte Prüfung zählt nicht als bestanden.
        "bereit": not offen and not unbekannt,
    }
