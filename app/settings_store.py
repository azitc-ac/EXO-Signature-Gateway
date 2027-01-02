import json
import logging
import os
import re
import shutil
import tempfile
from pathlib import Path
import threading
from threading import RLock
from typing import Callable
import aenderungsprotokoll
import config

log = logging.getLogger(__name__)

SETTINGS_FILE = Path(config.DATA_DIR) / "settings.json"

DEFAULTS: dict = {
    # ── Operational ──────────────────────────────────────────────────────────
    "EXO_PORT": 25,
    "FALLBACK_ON_ERROR": True,
    "LOG_LEVEL": "INFO",
    "LOG_DEBUG_BIS": "",               # log_stufe.py: bis wann DEBUG gilt
    "LOOP_HEADER": "X-Sig-Applied",
    "SENT_ITEMS_UPDATE": False,
    "USER_WEBSITES": {},
    "USER_BOOKINGS": {},
    "USER_OVERRIDES": {},  # {email: {"user.jobTitle": "...", "custom.var": "..."}} — per-user overrides
    "WEBSITE_URL": "",  # Globale Website-URL für alle Nutzer (user.website)
    "CUSTOM_TEMPLATE_VARS": [],   # [{"name": "mobile", "entra_field": "mobilePhone"}, ...]
    # {key: {"sig": true, "smime": true, "template": …, "addin_templates": …}} — empty = NOTHING processed
    # (handler.py pass-through). Vorlagenfelder = Postfach-Wahl (policies.SLOT_FELD); `use_policy`
    # gibt es seit v1.12.99 nicht mehr (policies.use_policy_abloesen, _migrate_v8_to_v9).
    "DG_ABGLEICH_FEHLER": "",   # Grund des letzten gescheiterten Abgleichs der Verteilerliste, leer = gelungen
    "MAILBOX_CONFIG": {},
    "AUSGESCHIEDEN": {},        # {adresse: {"am", "von", "schluessel", "adressen"}} — ausgeschiedene Postfächer (ausscheiden.py)
    "TEMPLATE_POLICIES": {"sig": "default", "min": "Minimal", "addin": "*"},  # Standardrichtlinie je Slot (unterste Ebene) — policies.py
    "INTERNAL_GROUPS": {},      # {"Vertrieb": ["<guid>", ...], ...} — interne Postfach-Gruppen
    "DYNAMIC_GROUPS": {},       # {"Vertrieb": {"regel": {...}, "immer": [...], "nie": [...]}} — dynamische interne Gruppen (dynamische_gruppen.py); Name steht zusätzlich in INTERNAL_GROUPS (Reihenfolge)
    "CUSTOM_POLICIES": [],      # [{"condition_type": "group", "group_name": "...", "vorlagen": {slot: wert}}] — Benutzerdefinierte Richtlinien, first-match je Slot; Lesen NUR über policies.regeln (Altformat applies_to/template wird mitgelesen)
    # Festschreiben je Ebene (policies.py, Einstellungen → Signatur → Erweitert):
    # greift für einen Slot eine Gruppen-Regel, entscheidet RICHTLINIE_GRUPPE_FEST,
    # sonst RICHTLINIE_STANDARD_FEST, ob die Postfach-Wahl zählt.
    "RICHTLINIE_STANDARD_FEST": False,
    "RICHTLINIE_GRUPPE_FEST": True,
    # Mit der Umstellung v1.12.99 (Schema v9) wirksame Sperren: {config_key: [slot]}
    # — Postfach-Wahlen, die seitdem unter einer Gruppen-Regel ruhen; angezeigt
    # als offene Aufgabe „richtlinien-ruhend“.
    "RICHTLINIE_RUHT_SEIT_UMSTELLUNG": {},
    "GROUP_VARS": {},           # {"Vertrieb": {"vertreter_name": "...", ...}} — Custom-Var-Werte je Gruppe (first-match); Rang: Entra < Gruppe < Postfach-Override
    # Banner-Kampagnen: ein Banner zeitfenster-/gruppengesteuert (banner_campaigns.py).
    # [{"id","name","banner","start","end","group","enabled"}] — aktive Kampagne
    # zieht das Banner der Richtlinie/des Postfachs vor. start/end UTC-ISO, leer=offen.
    "BANNER_CAMPAIGNS": [],
    # Zentrale Abwesenheitsnotiz (Out-of-Office): Master-Schalter. Der eigentliche
    # Text kommt aus einer Vorlage der Art `oof`, zugewiesen über TEMPLATE_POLICIES
    # ["oof"] bzw. Gruppen (CUSTOM_POLICIES vorlagen.oof). Siehe abwesenheit.py.
    "OOO_ENABLED": False,
    # Funktion „Zentrale Abwesenheiten verwalten" (Assistent → Modus & Funktionen).
    # Blendet Menüpunkt „Abwesenheit", die Abwesenheits-Spalte der Postfächer und
    # die Abwesenheit im Self-Service ein. Aus → auch kein Hintergrund-Abgleich
    # (abwesenheit.zentral_aktiv), damit nichts unsichtbar weiterläuft.
    "ABWESENHEIT_AKTIV": False,
    # Notbetrieb „Exchange-Schatten" (notbetrieb.py): hält Posteingang und
    # Gesendete der letzten Tage als Kopie für einen Exchange-Ausfall. Aus →
    # kein Abgleich; ein vorhandener Schatten wird in der Oberfläche zum
    # Löschen angeboten.
    "NOTBETRIEB_AKTIV": False,
    # Betriebsrolle „Nur Notbetrieb“ (nur_notbetrieb()): dieses Gateway ist ausschließlich der Ausfallschutz.
    # Kein Connector, keine Transportregeln, keine Verteilerliste, keine Signatur, kein S/MIME, keine
    # Abwesenheit — und kein Hintergrundlauf, der den Tenant anfasst, außer dem Abgleich des Notbetriebs.
    "NOTBETRIEB_NUR": False,
    "NOTBETRIEB_AUSGERUFEN": False,   # Notfall: Übergabe an Exchange geht in die Kopie
    "NOTBETRIEB_PROBEGRUPPE": [],     # sieht im Webmail schon vor dem Notfall Inhalte (Probealarm)
    "NOTBETRIEB_LESEN_ALLE": False,   # Webmail/IMAP: alle lesen die Kopie schon im Normalbetrieb
    "NOTBETRIEB_SENDEN_ALLE": False,  # … und senden im Normalbetrieb über Exchange (braucht LESEN_ALLE)
    "NOTBETRIEB_ZWEITFAKTOR": True,   # Webmail: AD-Kennwort + zweiter Faktor (TOTP) Pflicht
    "NOTBETRIEB_ZWEITFAKTOR_NOTFALL_OHNE": False,  # im ausgerufenen Notfall auch ohne Faktor
    "NOTBETRIEB_EINGANG_GREYLIST": True,   # Notfall-Eingang von außen: Greylisting
    "NOTBETRIEB_EINGANG_MAX_EMPF": 50,     # … höchstens Empfänger je Mail
    "NOTBETRIEB_EINGANG_MAX_MB": 25,       # … höchstens MB je Mail
    "NOTBETRIEB_EINGANG_JE_STUNDE": 30,    # … höchstens Mails je Absendernetz und Stunde
    # On-Prem-Postfächer (gemeinsamer Namensraum): Routing-Ziel (RELAY_TARGETS)
    # für den Notfall; eine Domänen-Route auf ein eigenes Ziel hat Vorrang.
    # Leer = solche Post bleibt im Notfall in der Warteschlange.
    "NOTBETRIEB_ONPREM_ZIEL": "",
    # Wie weit der Schatten reicht (Tage): Mail zurück, Kalender zurück/voraus.
    # Auflösung in notbetrieb.fenster_fuer(): erste passende Regel aus
    # NOTBETRIEB_REGELN ({ziel: "gruppe:<Name>"|"postfach:<Schlüssel>", mail,
    # kal_zurueck, kal_vor}), sonst NOTBETRIEB_FENSTER.
    "NOTBETRIEB_FENSTER": {"mail": 3, "kal_zurueck": 3, "kal_vor": 3},
    "NOTBETRIEB_REGELN": [],
    # Anmeldung im Notbetrieb per LDAP-Bind am lokalen AD (notbetrieb_anmeldung):
    # ldaps://host[:port] oder ldap://host (dann StartTLS), Basis-DN für die
    # Kontosuche, optional die CA des DC-Zertifikats als PEM (kein Geheimnis).
    # Welche Postfächer der Schatten führt: "alle" (jedes Benutzer- und
    # geteilte Postfach aus dem Rechte-Abbild) oder "aktivierte" (im Gateway
    # aktivierte samt geteilter mit Vollzugriff). notbetrieb.umfang().
    "NOTBETRIEB_UMFANG": "alle",
    "NOTBETRIEB_LDAP_SERVER": "",
    "NOTBETRIEB_LDAP_BASIS": "",
    "NOTBETRIEB_LDAP_CA": "",
    "NOTBETRIEB_LDAP_DOMAENEN": "",  # weitere Domänennamen dieses Verzeichnisses (NetBIOS, andere Bäume), mit Komma
    # Abwesenheit automatisch aus dem Kalender aktivieren (opt-in): Termine mit
    # Status „Abwesend" (showAs=oof) ab OOO_CALENDAR_MIN_HOURS Dauer schalten die
    # native Abwesenheit für ihr Zeitfenster ein. Braucht Calendars.Read (Consent).
    "OOO_CALENDAR_AUTO": False,
    # Hauptschalter: Darf das Gateway Kalender überhaupt lesen? Aus → kein
    # calendarView-Aufruf an keiner Stelle (Automatik, Ankündigung, Self-Service),
    # auch nicht für Postfächer mit eigenem „Kalender: an“, und Calendars.Read wird
    # nicht mehr beantragt. Für Tenants, die keinen Lesezugriff auf alle Kalender
    # erteilen wollen. Vorgabe an: bisheriges Verhalten.
    "OOO_CALENDAR_READ": True,
    "OOO_CALENDAR_MIN_HOURS": 8,
    # Wie oft der Kalender je Postfach WIRKLICH bei Graph gelesen wird. Der
    # OOO-Poll läuft alle 10 Minuten; der Kalender ändert sich selten. Ohne Cache
    # liefe calendarView je Postfach bei JEDEM Poll — bei tausenden Postfächern
    # untragbar. Das gelesene Fenster wird deshalb in _OOO_STATE gecacht und erst
    # nach dieser Stundenzahl neu gelesen (Self-Service erzwingt sofort ein
    # Auffrischen). Gilt für Kalender-Automatik UND Ankündigungs-Variable.
    "OOO_CALENDAR_REFRESH_HOURS": 6,
    # Unter den Abwesenheitstext optional die zugewiesene Signatur / das Banner
    # anhängen (statischer Schnappschuss; Bilder als data:-URI — Gmail blendet sie aus).
    "OOO_APPEND_SIGNATURE": False,
    "OOO_APPEND_BANNER": False,
    "OOO_APPEND_DISCLAIMER": False,
    # Betreiberweite Vorgabe für die Ankündigungs-Variable ({{ oof.ankuendigung }}):
    # Umfang (mode "anzahl"=die nächsten X Abwesenheiten / "tage"=X Tage Vorausschau),
    # ob private Termine mitzählen, ob die Zeile auch externen Absendern gezeigt wird.
    # Je Postfach über den Self-Service übersteuerbar (oof_announce_* in MAILBOX_CONFIG).
    "OOO_ANNOUNCE_MODE": "anzahl",
    "OOO_ANNOUNCE_X": 3,
    "OOO_ANNOUNCE_PRIVAT": True,
    "OOO_ANNOUNCE_EXTERN": False,
    # Self-Service (opt-in): erlaubt Postfach-Nutzern, ihre Abwesenheit und ihre
    # eigene Standard-Signaturvorlage selbst zu verwalten (Seite /self, auch als
    # Outlook-Add-in-Taskpane). Aus → nur Anzeige/Vorschau. Die eigene Wahl gilt
    # nur für Signatur/Antwort-Signatur/Abwesenheit; Banner und Disclaimer bleiben
    # Sache der Richtlinie (policies.py, seit v1.9.113).
    "SELF_SERVICE_ENABLED": False,
    # Rechtstexte der Self-Service-App (Teams-Paket: privacyUrl/termsOfUseUrl).
    # Leer = öffentliche Gateway-Seite /self/rechtliches. Verantwortlich ist der
    # Betreiber des Gateways, nicht der Hersteller — daher seine eigenen Seiten.
    "SELF_DATENSCHUTZ_URL": "",
    "SELF_NUTZUNGSBEDINGUNGEN_URL": "",
    # Vorlagenwahl im Self-Service ist standardmäßig AUS. Freischaltbar pro Postfach
    # (MAILBOX_CONFIG[...]["self_templates"]) oder pro interner Gruppe (hier gelistet).
    "SELF_TEMPLATE_GROUPS": [],
    # Welche Kategorien freigeschaltete Nutzer wählen dürfen: "sig" (Signatur),
    # "min" (Antwort-Signatur), "oof" (Abwesenheit). Betreiberweit, z.B. für
    # Kunden mit festem Markenauftritt nur "oof".
    "SELF_TEMPLATE_KATEGORIEN": ["sig", "oof"],
    "LE_DOMAIN": "",
    "LE_EMAIL": "",
    "LOG_RETENTION_DAYS": 30,
    "NACHWEIS_RETENTION_DAYS": 90,       # Mailprotokoll: einzelne Mails (mail_audit.py), Kopfdaten im Portal
    "KRYPTO_LOG_RETENTION_DAYS": 730,
    "AENDERUNGEN_RETENTION_DAYS": 365,   # Änderungsprotokoll (aenderungsprotokoll.py)
    "LOG_TIMEZONE": "Europe/Berlin",
    "SMIME_HARVEST_RCPT": "",
    "SMIME_TAG_ENCRYPTED": "verschlüsselt",
    "SMIME_TAG_ENCRYPTED_ENABLED": True,
    "SMIME_TAG_SIGNED": "signiert von {signer}",
    "SMIME_TAG_SIGNED_ENABLED": True,
    # Vermerk, wenn die Signatur einer eingehenden Mail nicht bestätigt werden
    # konnte (Inhalt verändert, Zertifikat unbekannt oder passt nicht zum From).
    # Die Hülle wird dann trotzdem entfernt — der Vermerk übernimmt die Warnung.
    "SMIME_TAG_UNBESTAETIGT": "Absender nicht bestätigt",
    "SMIME_TAG_POSITION": "append",   # "append" (hinter dem Betreff) oder "prepend" (davor)
    "SMIME_STRIP_INBOUND": True,      # Strip S/MIME signature wrapper from inbound signed mails
    "SMIME_KEY_ENCRYPT": True,        # Encrypt stored private keys with SMIME_KEY_PASSWORD
    "SMIME_KEY_PASSWORD": "",         # AES-256 password for private key encryption (empty = no encryption)
    "ADMIN_USERS": [],               # List of UPN strings allowed to log in via Entra SSO
    "SSO_SESSION_SECRET": "",        # Auto-generated on first use; signs session cookies
    "ENC_TRIGGER": "#enc",            # Keyword in subject to request encryption
    # ── Secure Message Portal ────────────────────────────────────────────────
    "SECURE_PORTAL_ENABLED": False,       # Portal statt NDR für Empfänger ohne S/MIME-Cert
    "SECURE_PORTAL_BASE_URL": "",         # Öffentliche Basis-URL für Portal-Links (leer = aus Hostname)
    "SECURE_PORTAL_RETENTION_DAYS": 30,   # Aufbewahrung in Tagen, danach täglicher Cleanup
    "SECURE_PORTAL_OTP": True,            # Zugangscode per Mail beim Öffnen (wie Microsoft OME)
    # #enc an AUSSCHLIESSLICH interne Empfänger (Umschlag und An/Cc): normal
    # zustellen (signiert, nicht verschlüsselt) statt Portal/Unzustellbarkeit.
    # Vorgabe AN seit v1.12.153 (vorher aus): Ohne den
    # Schalter verschlüsselte das Gateway an ein internes Postfach, dessen
    # Schlüssel es selbst hält — der Empfänger konnte die Mail nirgends öffnen.
    # Ein gespeichertes „aus“ bleibt. Gemischte Mails bleiben unverändert — eine
    # Teilzustellung erreichte im Graph-Modus (send_to_all) alle Kopf-Empfänger.
    "ENC_INTERN_NORMAL": True,
    "PORTAL_BRAND_NAME": "",              # Firmenname in Portal-Mails/-Seite (Vertrauen beim Empfänger)
    "SMIME_AUTO_RULES": [],               # [{action: encrypt|sign|nosign, sender, recipient, mode: and|or}]
    "LICENSE_KEY": "",                    # Fair-Use-Lizenz (EXOSIG1.…, Ed25519-signiert, Tenant-gebunden)
    "CATALOG_PROVIDERS_DISABLED": [],     # Hub-Anbieter-IDs, die der GW-Betreiber lokal ausblendet
    # Opt-in-Entscheidung des Assistenten, S/MIME einzurichten (Modus-Schritt).
    # Steuert die Sichtbarkeit des S/MIME-Schritts und muss persistieren, sonst
    # geht die Wahl beim Neuladen verloren und S/MIME lässt sich nicht aktivieren.
    "SMIME_ENABLED": False,
    "SMIME_SIGNING_ENABLED": True,    # Automatically sign outbound mails when a cert exists
    # Zertifikat bestellen, sobald ein Postfach für S/MIME aktiviert wird.
    # ⚠️ Kann Geld kosten: Der Bezugsweg entscheidet. Die Postfachseite fragt
    # deshalb vor dem Speichern nach, wenn dadurch eine Abbuchung entstünde.
    "SMIME_AUTO_ENROLL": False,
    "SMIME_AUTO_ENROLL_CA": "",       # Bezugsweg, z.B. "castle_acme" oder "hub:certum"
    # Zeitpunkt der Zustimmung zu den Bedingungen der gewählten
    # Zertifizierungsstelle. ⚠️ Ohne diesen Beleg lehnt die Betreiber-Gegenstelle
    # jede Bestellung ab, wenn der Anbieter Bedingungen führt — und zwar erst im
    # Lauf, nicht beim Einschalten.
    "SMIME_AUTO_ENROLL_TERMS_AT": "",
    # Zeitpunkt der bewussten Admin-Einwilligung beim Einschalten der Automatik:
    # Postfächer lesen und im Namen der Inhaber bestätigen (einwilligung.py).
    # Leer = keine; dann wird jeder Inhaber per Mail gefragt.
    "SMIME_AUTO_ENROLL_EINWILLIGUNG_AT": "",
    "NOSIG_TRIGGER": "#nosig",        # Keyword in subject → suppress HTML auto-signature for this mail
    "NOSIG_BEHAELT": "",              # was bei #nosig bleibt: "" | banner | disclaimer | beide
    "KETTE_BEHAELT": "",              # dasselbe für Antworten in einer schon signierten Kette
    "INTERN_BEHAELT": "",             # dasselbe für rein interne Post, die das Gateway signiert
    # #nogw im Betreff: die Mail geht unberührt durch (keine Signatur, kein Banner, kein
    # Disclaimer, keine S/MIME-Signierung durch das Gateway; eine Verschlüsselungsregel gilt weiter).
    # Aus = das Kürzel wird nicht erkannt und bleibt im Betreff stehen.
    "NOGW_ERLAUBT": True,
    # S/MIME-Optionen für Nutzer (smime_optionen.py): Hauptschalter ab Werk aus
    "SMIME_OPT_AKTIV": False,
    "SMIME_OPT_SIGNIEREN": True,
    "SMIME_OPT_SIGNIEREN_AENDERN": True,
    "SMIME_OPT_HINWEIS": True,
    "SMIME_OPT_HINWEIS_AENDERN": True,
    # Antworten: Weicht die Wahl des Verfassen-Add-ins (geschätzt, Outlook nennt
    # dem Add-in die beantwortete Mail nicht immer) von der Entscheidung des
    # Gateways an der echten Mail ab — wer gilt? "gateway" ersetzt die Signatur
    # des Add-ins, "addin" lässt stehen, was im Entwurf stand.
    "ANTWORT_LETZTES_WORT": "gateway",
    # Woher kommt ein Baustein? Je Baustein zwei Schalter: baut ihn das Add-in
    # (im Verfassen-Fenster) und/oder das Gateway (beim Versand). Ab Werk setzt
    # die Signatur allein das Add-in: Jeder sieht sie vor dem Senden. Die Einrichtung
    # fragt danach (Schritt „step-bausteine“). Bestandsanlagen behalten ihren Stand,
    # siehe ALTE_VORGABEN. Nur policies.baustein_quelle() liest sie.
    "BAUSTEIN_SIG_ADDIN": True,
    "BAUSTEIN_SIG_GATEWAY": False,
    # Interne Signatur (Vorlagen-Slot „intern“): nur wenn alle Empfänger intern sind. Ab Werk setzt sie allein das Add-in.
    # GATEWAY an: Das Gateway hängt sie auch an rein interne Mails, die ohne Add-in geschrieben wurden.
    "BAUSTEIN_INTERN_ADDIN": True,
    "BAUSTEIN_INTERN_GATEWAY": False,
    "SENDEN_PRUEFUNG_AKTIV": False,    # Add-in „Senden & S/MIME“: Prüfung beim Senden (erster Wurf: ohne Wirkung)
    "BAUSTEIN_BANNER_ADDIN": False,
    "BAUSTEIN_BANNER_GATEWAY": True,
    "BAUSTEIN_DISCLAIMER_ADDIN": False,
    "BAUSTEIN_DISCLAIMER_GATEWAY": True,
    # Hat jemand einen vom Add-in gesetzten Baustein im Entwurf gelöscht: fügt ihn das
    # Gateway beim Versand wieder an (True) oder bleibt er weg (False)? Gilt nur, wo das
    # Gateway den Baustein baut (BAUSTEIN_*_GATEWAY). Nur policies.wieder_einfuegen() liest sie.
    "BAUSTEIN_SIG_WIEDER_EINFUEGEN": True,
    "BAUSTEIN_BANNER_WIEDER_EINFUEGEN": True,
    "BAUSTEIN_DISCLAIMER_WIEDER_EINFUEGEN": True,
    "NODIGSIG_TRIGGER": "#nodigsig",  # Keyword in subject → suppress S/MIME (digital) signature for this mail
    "SIGN_INTERNAL_ONLY_MAIL": False,  # False (default) = skip signing when EVERY recipient is a known
                                        # tenant mailbox (no external recipient at all). Needed since the
                                        # transport rule routes all sender-DG mail through the gateway
                                        # unconditionally (recipient conditions on the rule bifurcate).
    # Interne Signatur (Vorlagen-Slot „intern“, seit v1.11.56):
    # INTERN_VOR_ANTWORT — sind alle Empfänger intern, gilt die interne Vorlage
    #   auch in einer Antwortkette (sonst hat die Antwort-Signatur Vorrang).
    #   Wer sie setzt, steht in BAUSTEIN_INTERN_ADDIN/_GATEWAY (oben).
    "INTERN_VOR_ANTWORT": False,
    # ── Re-injection ─────────────────────────────────────────────────────────
    # Rückweg an Exchange. Kanonische Werte:
    #   `smtp`       — Port 25 (klassisch, Smarthost)
    #   `graph`      — „Graph-only": nur Signaturen, kein S/MIME
    #   `graph_plus` — „Graph++": Graph als Hauptweg PLUS zwei Lückenfüller —
    #                  IMAP APPEND für eingehend verschlüsselte Mail und Port 587
    #                  für gemischte (intern+extern) Empfänger.
    # ⚠️ `imap` und `smtp587` sind ALTNAMEN für `graph_plus` und werden von
    # reinject_mode() dorthin normalisiert (Bestandsanlagen tragen sie in ihrer
    # settings.json). Nie direkt gegen "imap"/"smtp587" vergleichen — immer
    # reinject_mode() nutzen.
    "REINJECT_MODE": "smtp",       # kanonisch: "smtp" | "graph" | "graph_plus" | "addin"
    "GRAPH_SMTP_FALLBACK": False,  # Allow SMTP fallback when Graph re-inject fails
    # Graph-Modus, Behandlung gemischter intern/extern-Mails (bifurkierte Forks)
    # ohne SMTP.SendAsApp. Werte:
    #   "send_to_all" — Default. Erste eintreffende Fork wird signiert und an ALLE
    #                   Header-Empfänger zugestellt (Send-to-all, liefert direkt
    #                   über die X-Sig-Applied-Ausnahme, verifiziert genau 1 Kopie
    #                   pro internem Empfänger). Geschwister-Forks werden verworfen,
    #                   sobald der Send-to-all bestätigt ist — sonst zugestellt
    #                   (fail-safe, nie Verlust). Volle Reply-All. Leichte
    #                   Verzögerung möglich, wenn Forks nacheinander eintreffen.
    #   "scoped"      — Jede Fork wird auf ihre Envelope-Empfänger beschnitten
    #                   zugestellt. Kein Duplikat, keine Verzögerung, aber Externe
    #                   sehen den internen Mitempfänger NICHT (Reply-All unvollständig).
    "GRAPH_MIXED_FORK_MODE": "send_to_all",
    # Graph++: Wie Post externer Absender (vor allem entschlüsselte S/MIME-Post)
    # in den Posteingang kommt. "imap" = IMAP APPEND (bisher, Vorgabe),
    # "graph" = Graph-Anlage mit PR_MESSAGE_FLAGS beim Anlegen
    # (graph_reinject.deliver_to_mailbox). Gelesen nur über graph_plus_eingang().
    "GRAPH_PLUS_EINGANG": "imap",
    # ── SMTP-Listener Quell-IP-Härtung ───────────────────────────────────────
    # Nur Exchange Online (Outbound-Connector) darf legitim auf :25 zugreifen.
    # Ohne diese Prüfung könnte ein Angreifer mit Netzwerkzugang das Gateway zum
    # Einliefern gefälschter Mail über den vertrauten Inbound-Connector nutzen.
    # Ranges kommen aus Microsofts offiziellem Endpunkt-Service (smtp_acl.py),
    # werden gecacht + periodisch aktualisiert. FAIL-SAFE: leere Liste = alles
    # erlaubt (kein Blockieren), Loopback + Extra-CIDRs immer erlaubt.
    "SMTP_SOURCE_ACL_ENABLED": True,   # False = Prüfung aus (nur Netzwerk-Firewall)
    # Firewalls/Proxys, die vor die SMTP-Sitzung den PROXY-Vorspann mit der
    # Ursprungsadresse setzen (smtp_proxy.py). Leer = aus. Nur diese Adressen
    # dürfen den Absender angeben — und müssen es dann auch.
    "SMTP_PROXY_QUELLEN": [],
    # Proxys/Lastverteiler vor der Weboberfläche, deren X-Forwarded-For gilt (web_proxys.py). Leer = aus (nur die
    # eigene Maschine). Wirkt nach einem Neustart.
    "WEBUI_VERTRAUTE_PROXYS": [],
    # Wie viele eingelieferte Mails gleichzeitig bearbeitet werden (arbeiter_pool.py); 1–256.
    # Ist die Zahl erreicht, lehnt der Listener vorübergehend mit 451 ab. Wirkt nach einem Neustart.
    "SMTP_ARBEITER": 32,
    # Obergrenzen am Listener (smtp_grenzen), 0 = keine; Überschreitung wird vorläufig abgelehnt
    "SMTP_MAX_EMPFAENGER": 1000,
    "SMTP_MAX_VERBINDUNGEN": 500,
    "SMTP_MAX_JE_ADRESSE": 100,
    "HOSTS_EINTRAEGE": "",                 # eigene Hosts-Einträge (namensaufloesung), Format wie /etc/hosts
    # Woran Exchange Online an Port 25 erkannt wird (exo_erkennung.py):
    # "eins" = Adresse ODER Client-Zertifikat, "beide" = beides, "adresse" = nur Adresse.
    "EXO_ERKENNUNG": "eins",
    # ── SMTP-Relay für Geräte im eigenen Netz ────────────────────────────────
    # Drucker und Anwendungen liefern anonym ein, das Gateway reicht an Exchange
    # weiter — Ersatz für einen Exchange vor Ort. Siehe smtp_relay.py.
    #
    # ⚠️ Die FREIGABE steht in der Geräteliste (`relay_hosts`), nicht hier.
    # Eine zweite Liste erlaubter Quellnetze ohne Absender- und Zielprüfung
    # (`SMTP_ACL_EXTRA_CIDRS`) gibt es nicht mehr.
    "WEBUI_HINTER_TLS_PROXY": False,   # Weboberfläche liegt hinter einem TLS-Proxy → Sitzungs-Cookie immer „Secure“
    "RELAY_TENANT_STRENG": False,      # Post aus dem EXO-Weg OHNE CrossTenant-Id abweisen (554)
    "RELAY_TENANT_CHECK": True,        # Post aus EXO-IP-Raum muss aus eigenem Tenant sein (CrossTenant-Id)
    "SMTP_RELAY_ENABLED": False,       # bewusste Freischaltung, Vorgabe aus
    # Authentifizierte Einlieferung (Submission 587) durch Sende-Identitäten mit
    # eigenem Login — Fundament der verwalteten Sende-Identitäten. Vorgabe aus;
    # der 587-Listener weist jede Anmeldung ab, solange dies aus ist.
    "SUBMISSION_ENABLED": False,
    # Post einer Sende-Identität bevorzugt über Graph zustellen (unabhängig vom
    # REINJECT_MODE) — Exchange sendet dann aus dem eigenen Haus, SPF/DKIM/DMARC
    # greifen ohne DNS-Eintrag fürs Gateway. Vorgabe an; Abschalter in „Erweitert".
    "IDENT_DELIVER_VIA_GRAPH": True,
    # Modus smtp: Post an Microsoft-365-Gruppen, die nur interne Absender annehmen, per Graph zurückgeben
    # (exo_gruppen). Über den Smarthost gilt sie als extern, die Gruppe weist sie mit 550 5.7.193 ab.
    "GRUPPEN_VIA_GRAPH": True,
    # Zuletzt für eine Sende-Identität gewählte Domäne — Vorauswahl im
    # Domänen-Dropdown der nächsten Identität (die Shared-Mailbox-Adresse ist
    # `login@domäne`). Keine Freischaltung, nur ein Komfortwert.
    "RELAY_IDENT_DEFAULT_DOMAIN": "",
    # ⚠️ Die FREIGABE steht nicht hier, sondern in der Geräteliste
    # (`relay_hosts.py`, eigene Datenbank). Diese Netze sagen nur, WORAUS der
    # Lernmodus lernen darf — ausserhalb seines Zeitfensters lassen sie nichts
    # durch. Ein Netz als Dauerfreigabe würde die Freigabe je Gerät
    # aushebeln.
    "SMTP_RELAY_LERN_NETZE": [],       # z.B. ["192.0.2.0/24"]
    "SMTP_RELAY_LERN_BIS": "",         # ISO-Zeitpunkt; leer/vergangen = aus
    "SMTP_RELAY_EXTERN_VORGABE": False,  # Rechte, die ein gelerntes Gerät bekommt
    "RELAY_USER": "",              # Optional SMTP AUTH user (e.g. SES "apikey")
    "RELAY_PASSWORD": "",          # Optional SMTP AUTH password
    # ── Domänen-Routing: Next-Hop je Empfängerdomäne ─────────────────────────
    # Standardziel ist IMMER EXO (EXO_SMARTHOST/EXO_PORT/RELAY_USER/-PASSWORD);
    # hier stehen nur ABWEICHENDE Ziele. Bearbeitete Post, deren Empfängerdomäne
    # ein eigenes Ziel trifft, wird UNVERÄNDERT dorthin relayt (kein DKIM-Strip,
    # der nur für den EXO-Rückweg richtig ist — siehe reinject._relay_to_target).
    # Das Passwort steht separat in RELAY_TARGET_PW, weil es als Geheimnis
    # maskiert werden muss, host/port/user aber sichtbar bleiben sollen.
    "RELAY_TARGETS": {},      # {"onprem": {"host","port","starttls","user"}}
    "RELAY_TARGET_PW": {},    # {ziel_id: klartext} — Geheimnis; Klartext nötig für SMTP AUTH
    "DOMAIN_ROUTES": {},      # {"contoso.de": "onprem"} — ohne Treffer → EXO
    "TENANT_ROUTES": {},      # {"<tenant-guid>": "ziel"} — Post fremder Tenants weiterreichen; ohne Treffer → abgewiesen
    # Per-Empfänger-Routing: greift eine Domänen-Route auf ein Nicht-EXO-Ziel,
    # geht dorthin nur, wer WIRKLICH dort liegt — die onprem-Postfächer, die in
    # EXO als MailUser erscheinen (ONPREM_MAILUSERS). Der Rest der Domäne → EXO.
    # Aus = klassische Domänen-weite Route. ONPREM_MAILUSERS ist eine
    # persistierte, maßgebliche Liste, ersetzt nur durch einen erfolgreichen
    # Abgleich (exo_mailusers.refresh_and_store).
    "PER_RECIPIENT_ROUTING": False,
    "EXTERN_ROUTE": "",       # Ziel für alle Empfänger AUSSERHALB der Tenant-Domänen ("" = EXO, "direkt" = Postfix)
    # Direktversand über den eigenen Postfix (direktversand.py, Container `mta`)
    "DIREKT_ENABLED": False,
    "DIREKT_MODUS": "mx",     # "mx" = selbst per MX zustellen · "smarthost" = über DIREKT_SMARTHOST
    "DIREKT_HELO": "",        # leer = PUBLIC_HOSTNAME; sollte zum PTR der Ausgangsadresse passen
    "DIREKT_SMARTHOST": "",
    "DIREKT_SMARTHOST_PORT": 587,
    "DIREKT_SMARTHOST_USER": "",
    "DIREKT_SMARTHOST_PW": "",
    "DIREKT_AUSSEN_IP": "",   # öffentliche Ausgangsadresse — nur für die DNS-Prüfung (SPF/PTR)
    "DIREKTVERSAND_PROBE_POSTFACH": "",  # internes Postfach für die tägliche Probe (direktversand_probe.py)
    "DIREKTVERSAND_PROBE_EXTERN": "",    # optionale externe Probe-Empfänger (Komma), z. B. Gmail/Outlook.com
    "DMARC_POSTFACH": "",               # Postfach oder M365-Gruppe mit den DMARC-Sammelberichten (dmarc_berichte.py)
    "NOTIFY_DMARC": None,               # None/True = neue DMARC-Befunde (hoch/mittel) per Mail melden
    "DKIM_DOMAINS": {},       # {"example.com": "gw202610"} — Schlüssel in data/dkim/<domain>.<selektor>.pem
    "DKIM_WECHSEL": {},       # dkim_signatur: bereitliegender Schlüssel je Domäne {"selektor", "seit"} — signiert erst nach DNS-Fund
    "DKIM_ALT": {},           # dkim_signatur: bisheriger Selektor nach dem Umstellen {"selektor", "umgestellt"}
    "ONPREM_MAILUSERS": [],   # ["max.mustermann@firma.example", …] — via EXO Get-MailUser
    "ONPREM_MAILUSERS_TS": "", # ISO8601 des letzten erfolgreichen Abgleichs
    # Hybrid-Nutzer (Postfach in der lokalen Exchange-Organisation, in EXO als
    # dir-synchronisierter MailUser) in die Postfachliste aufnehmen — Signatur,
    # Banner, Disclaimer. Wirkt nur im Rückweg `smtp` (exo_mailboxes.hybrid_aktiv).
    "HYBRID_POSTFAECHER": False,
    # Anbindung an die lokale Exchange-Organisation per EWS (ews_onprem.py) —
    # optional. Leer = aus; dann bleibt die Abwesenheit für Hybrid-Nutzer gesperrt.
    # Weitere Organisationen (ews_organisation.py): {id: {Schlüssel wie hier: Wert}}, Kennwörter getrennt. Die erste
    # sind die folgenden Schlüssel selbst.
    "EWS_ORGANISATIONEN": {},
    "EWS_ORGANISATION_GEHEIMNISSE": {},      # Geheimnis (SECRET_KEYS)
    "EWS_ORGANISATION_NACHWEIS": False,      # je eine zweite mit EWS-Adresse: Zuordnung bleibt nachweispflichtig
    "EWS_ORGANISATION_ZAEHLER": 1,           # höchste vergebene Kennung, nie wiederverwendet
    "ORGANISATION_DOMAENEN": "",     # Mail-Domänen dieser Firma, mit Komma; nur bei mehreren Organisationen von Bedeutung
    "ORGANISATION_ANDERE": "intern",  # Post an die anderen Firmen des Tenants: intern | extern
    "EWS_ONPREM_NAME": "",       # Anzeigename der ersten Organisation, nur bei mehreren sichtbar
    "EWS_ONPREM_URL": "",        # https://exchange.firma.example/EWS/Exchange.asmx
    "EWS_ONPREM_KONTO": "",      # DOMÄNE\\konto oder UPN des Dienstkontos (NTLM)
    "EWS_ONPREM_KENNWORT": "",   # Geheimnis (SECRET_KEYS)
    "EWS_ONPREM_VERBINDEN": "",  # optional IP für Split-DNS; TLS prüft weiter den Hostnamen
    "EWS_ONPREM_CA": "",         # optional eigene CA (PEM) ZUSÄTZLICH zu certifi — kein Geheimnis
    # Zugriffsbereich des EWS-Dienstkontos als AD-Gruppe (ews_bereich.py, seit v1.12.92).
    "EWS_LDAP_SERVER": "",       # Domänencontroller für LDAPS, host[:port] (Vorgabe 636)
    "EWS_LDAP_BASIS": "",        # Basis-DN; leer = defaultNamingContext aus dem RootDSE
    "EWS_BEREICH_OU": "",        # Ablage für Dienstkonto und Gruppe; leer = CN=Users,<Basis>
    "EWS_BEREICH_GRUPPE": "",    # Name der Gruppe; leer = ews_bereich.GRUPPE_VORGABE
    "EWS_BEREICH_AUTO": False,   # Mitglieder automatisch pflegen (sonst nur messen)
    # Neu angelegtes Dienstkonto, das erst nach bestandener Prüfung EWS_ONPREM_KONTO/
    # _KENNWORT ersetzt (ews_bereich._zugang_schreiben). Leer = kein Wechsel offen.
    "EWS_BEREICH_NEU_KONTO": "",
    "EWS_BEREICH_NEU_KENNWORT": "",  # Geheimnis (SECRET_KEYS)
    "OWA_SIGNATUR_LOKAL": False,  # Signatur der Hybrid-Nutzer in OWA lokal schreiben (owa_signatur.py)
    # Parameter des on-prem-Koexistenz-Connectors (Hybrid). NUR zum erneuten
    # Erzeugen des Auf-/Abbau-Skripts (coexistence.py) — das Gateway führt on-prem
    # nichts aus. {"gateway_name","source_ip","servers":[...]}
    "COEX_CONFIG": {},
    # ── SMTP-Übermittlung (Port 587) ─────────────────────────────────────────
    # ⚠️ Diese Werte tragen ZWEI verschiedene Wege (siehe smtp_submit.py):
    #   1. ausgehende Post, die Exchange in Teilnachrichten aufgeteilt hat —
    #      authentifiziert als der Absender selbst, braucht KEIN Relaispostfach,
    #      nur SMTP.SendAsApp. Das ist der praktisch benutzte Weg.
    #   2. eingehende Post über ein Relaispostfach (SMTP_SUBMIT_USER) —
    #      schreibt den Absender um und ist kaum je erreichbar.
    "SMTP_SUBMIT_HOST": "smtp.office365.com",
    "SMTP_SUBMIT_PORT": 587,
    "SMTP_SUBMIT_USER": "",          # EXO mailbox for SMTP AUTH envelope sender
    "SMTP_SUBMIT_PASSWORD": "",      # Basic auth fallback (if no OAuth)
    "SMTP_SUBMIT_CLIENT_ID": "",     # Optional: separate app reg with SMTP.SendAsApp
    "SMTP_SUBMIT_CLIENT_SECRET": "", # Secret for SMTP_SUBMIT_CLIENT_ID
    "IMAP_ACCESS_CONFIGURED": False, # True after New-ServicePrincipal + Add-MailboxPermission ran
    # ── Update ───────────────────────────────────────────────────────────────
    # Kanal des Selbst-Updates: release = Stabil, main = Beta (update_core.KANAELE). Neue Installationen: release.
    "UPDATE_CHANNEL": "release",
    "UPDATE_QUELLE": "auto",            # auto: GitHub, sonst die Webseite | github | spiegel (updater.QUELLEN)
    "UPDATE_SELBST_BAUEN": False,       # True: nie ein fertiges Abbild laden, der Host baut; Beta = neuester Stand von main
    # Täglich bei GitHub nach der neuesten Fassung sehen (update_stand.taeglich_pruefen); aus = keine Verbindung.
    "UPDATE_PRUEFUNG": True,
    "UPDATE_BACKUP": True,              # vor dem Update ein Backup herunterladen (Haken neben „Jetzt aktualisieren“)
    # Automatisch aktualisieren im Nachtfenster (auto_update.py): erst Gateway, dann Betriebssystem; ab Werk aus.
    "AUTO_UPDATE_GATEWAY": False,
    "AUTO_UPDATE_OS": False,
    "AUTO_UPDATE_BEGINN": "03:00",      # HH:MM in LOG_TIMEZONE
    "AUTO_UPDATE_DAUER_MIN": 180,       # Länge des Fensters, 60 bis 720 Minuten
    # Einrichtungsdaten zum Hub übermitteln (einrichtung_hub.py): sieben Merkmale, nur mit Einwilligung; ab Werk aus.
    "EINRICHTUNG_TEILEN": False,
    "NOTIFY_AUTO_UPDATE": None,         # None/True = Mail nach einer Nacht, in der etwas eingespielt wurde oder scheiterte
    # ── Setup wizard ─────────────────────────────────────────────────────────
    "SETUP_COMPLETE": False,
    "ADMIN_PASSWORD_HASH": "",   # pbkdf2:sha256:<salt>:<hash> — empty = use WEBUI_PASSWORD env
    "PUBLIC_HOSTNAME": "",
    "TENANT_ID": "",             # Can be set via env var (takes precedence) or wizard
    "CLIENT_ID": "",             # Can be set via env var (takes precedence) or wizard
    "CLIENT_SECRET": "",         # Can be set via env var (takes precedence) or wizard
    "EXO_SMARTHOST": "",         # Can be set via env var (takes precedence) or wizard
    "TENANT_DOMAIN": "",         # Auto-discovered (e.g. "contoso.onmicrosoft.com")
    "AZURE_APP_CREATED": False,
    "AUTH_CERT_HINTERLEGT": "",  # Zeitpunkt (UTC), zu dem auth.pfx an den Apps hinterlegt wurde
    "EXO_CONNECTOR_CREATED": False,
    "SMIME_RULES_CREATED": False,
    "BOOTSTRAP_CLIENT_ID": "",   # Client-ID der eigenen Bootstrap-App-Registrierung für den Setup-Login
    "BOOTSTRAP_REDIRECT_URIS": [],  # Tatsächlich in Azure registrierte Redirect-URIs (wird nach jedem Patch aktualisiert)
    # ── Notifications & scheduler ─────────────────────────────────────────────
    "NOTIFICATION_MAILBOX": "",      # Mailbox receiving alerts + reports (also used as FROM)
    "IT_KONTAKT": "",                # So erreichen Mitarbeiter ihre IT; Fußzeile der Mails an sie (notification)
    "DAILY_REPORT_ENABLED": False,   # Send daily stats email
    "DAILY_REPORT_TIME": "08:00",    # HH:MM in LOG_TIMEZONE
    "CERT_WARN_DAYS": 14,            # Warn this many days before S/MIME cert expiry
    "SMIME_SCHLUESSELTYP": "rsa3072",  # smime_schluessel.TYPEN; nur FREIGEGEBEN wirkt
    "LE_AUTO_RENEW": True,           # Zeitplaner erneuert (HTTP-01 über certbot, DNS-01 über die DNS-API)
    # Methodenschalter (seit v1.12.172): http01 = certbot/Port 80, dns01 = TXT-Record
    # über DNS01_PROVIDER. Gilt für die automatische Erneuerung (scheduler._try_le_renewal);
    # gesetzt beim Ausstellen über den jeweiligen Weg der Einrichtung.
    "LE_METHODE": "http01",
    # DNS-01 über eine DNS-API (Katalog app/dns_provider). "" = von Hand.
    # Die Felder je Provider (DNS01_<PROVIDER>_<FELD>) kommen unten aus dem Katalog.
    "DNS01_PROVIDER": "",
    "DNS01_WARTEN_S": 300,           # so lange auf den TXT-Record bei allen autoritativen NS warten
    # Azure DNS selbst eingerichtet (azure_dns_app.py): nur die Einrichtung und die Erneuerung im
    # Tageslauf schreiben sie; angezeigt als Statuszeile an Stelle des PEM-Feldes.
    "AZURE_DNS_APP_OBJEKT_ID": "",   # Objekt-ID der App (für addKey/removeKey)
    "AZURE_DNS_APP_KEY_ID": "",      # keyId des aktuellen Zertifikats in Entra
    "AZURE_DNS_APP_KEY_ALT": {},     # noch zu entfernendes altes Zertifikat {key_id, seit, bis}
    "AZURE_DNS_APP_LAUF": {},        # letzter Vorgang {zeit, ok, text}
    "LE_RENEW_DAYS": 14,            # Attempt LE renewal this many days before expiry
    "NOTIFY_STARTUP": None,          # None/True = send; False = suppress startup notification
    "NOTIFY_SMIME_EXPIRY": None,     # None/True = send; False = suppress S/MIME expiry admin alert
    "NOTIFY_CERT_RENEWAL": None,     # None/True = send; False = suppress renewal success/failure
    "NOTIFY_RENEWAL_NOTICE": None,   # None/True = send; False = keine Ankündigung der automatischen Verlängerung an die Verwaltung
    "NOTIFY_ADDINS": None,           # None/True = Mail, wenn ein Outlook-Add-in hochzuladen ist (addin_hinweis.py)
    "MAIL_LOGO_ADMIN": True,         # Logo und Firmenname in den Mails an die Administration (notification._admin_kopf)
    "NOTIFY_LE_EVENTS": None,        # None/True = send; False = suppress LE cert events
    # ── Azure Key Vault (S/MIME private key storage) ──────────────────────────
    "KEYVAULT_URL": "",                 # e.g. https://myvault.vault.azure.net — empty = local key files
    "KEYVAULT_RESOURCE_ID": "",         # ARM resource ID of the vault — cached so the wizard doesn't
                                         # need a Resource Graph lookup on every role-assignment retry
    "KV_KEY_MODE": "fallback",          # "fallback" = exportable + local backup; "strict" = no export, no backup
    "KV_ZUGRIFF": {},                   # {"zustand": "nutzbar"|"verweigert", "url", "seit"} — letzter Befund über die Datenrechte am Vault (keyvault._zugriff_merken)
    "KV_KEY_STATUS": {},                # {email: {"exists", "zustand", "checked", "slots": {slot: KEY_*}}} — letzte Prüfung je Zertifikat
    # ── ACME ─────────────────────────────────────────────────────────────────
    "ACME_REPLY_METHOD": "auto",         # "auto" (follow REINJECT_MODE), "graph", or "direct_smtp"
    "ACME_HTTP_PROXY": "",               # e.g. http://user:pass@proxy.example.com:8080 — routes ONLY
                                         # the ACME/CASTLE HTTP calls (new-order/finalize/etc.) through
                                         # a proxy; empty = direct connection. Some CAs reject
                                         # finalize() from datacenter IPs.
    # ── Provider Hub (EXO Signature Hub) — ONE account (support + cert) ────────
    "HUB_BASE_URL": "",              # e.g. https://hub.example.com — the provider hub
    "HUB_CUSTOMER_EMAIL": "",        # this gateway's registered email (username at the hub)
    "HUB_CUSTOMER_NAME": "",         # Ansprechpartner (optional), sent on registration
    "HUB_CUSTOMER_COMPANY": "",      # Firma / Rechtsform — Pflicht bei der Registrierung
    "HUB_API_KEY": "",               # issued by the hub after approval (secret) — used for support AND cert
    "HUB_CLAIM_TOKEN": "",           # single-use token to pull the issued API key (self-service registration)
    "GATEWAY_ID": "",                # stable per-install id sent to the hub (X-Gateway-Id, gateway tracking)
    # ── Managed certificate acquisition (via provider hub) ────────────────────
    # CA-Anbieter kommen dynamisch aus dem Hub-Katalog (hub_catalog); seit
    # v1.5.125 gibt es keine Direktanbindung (SECTIGO_*/SWISSSIGN_*,
    # CERT_PROVIDER) mehr: kein CA-Zugang je Gateway, der Bezug läuft über den Hub.
    # ── DigiCert CertCentral Direktanbindung (eigenes Kundenkonto) ────────────
    # Bewusste Ausnahme zur Hub-only-Regel: Kunden,
    # die sich selbst kümmern wollen, nutzen ihr EIGENES CertCentral-Konto —
    # transparent neben dem Hub-Angebot. Zugangsdaten bleiben im Gateway.
    "DIGICERT_API_BASE": "https://www.digicert.com/services/v2",
    "DIGICERT_API_KEY": "",             # X-DC-DEVKEY aus CertCentral (secret)
    "DIGICERT_ORG_ID": "",              # numerische Organisations-ID (für Domains Pflicht)
    "DIGICERT_VALIDITY_DAYS": 365,      # Zertifikatslaufzeit in Tagen (max. 825)
    "DIGICERT_PAYMENT_METHOD": "profile",  # profile = hinterlegte Kreditkarte | balance
    # ── Sectigo Certificate Manager (S/MIME REST API backend) ─────────────────
    # ── S/MIME lifecycle management ───────────────────────────────────────────
    "CERT_ORDER_DAYS": 14,           # „Automatisch erneuern“ bestellt so viele Tage vor dem Ablauf (erneuerung_vorankuendigung.py)
    "CA_USER_CONFIG": {},            # {email: {backend, portal_url, notify_user}}
    # ── Notifications (extended) ──────────────────────────────────────────────
    "NOTIFICATIONS_ENABLED": True,           # Global on/off switch for all notifications
    "NOTIFICATION_RECIPIENTS": [],           # List of mailbox emails for notifications
    "NOTIFICATION_DG_EMAIL": "",             # PrimarySmtpAddress of notification DG (auto-set)
    "NOTIFICATION_DG_ACCEPT_EXTERNAL": True,   # DG accepts mail from outside the tenant
                                             # (RequireSenderAuthenticationEnabled = $false).
                                             # Exchange rejects external senders by default with
                                             # 550 5.7.133 and no visible error on the sending side.
    "NOTIFICATION_DG_EXTERN_ENTSCHIEDEN": False,  # Haken bewusst gewählt: keine Empfehlung mehr
    "NOTIFY_LOCAL_ADMIN_LOGIN": None,        # None/True = send; False = suppress local admin login notification
    "CA_MAILS_ERSETZEN": True,               # True = Mails der Zertifizierungsstelle durch EINE Erfolgsmail ersetzen (neue Installation: an; Bestand: aus, s. _migrate_v9_to_v10)
                                             # (Originale als Anhang, danach aus dem Posteingang entfernt)
    "NOTIFY_USER_CERT": None,                # None/True = send; False = keine Mails an Postfachinhaber
                                             # (Vorab-Hinweis zur CA-Bestaetigung + Fertigmeldung)
    # ── Outlook Add-in ───────────────────────────────────────────────────────
    "ADDIN_ENABLED": False,             # Show add-in setup section and serve manifest
    # Die Teams-App (App-Paket, Tab in der linken Leiste) ist im Tenant bereitgestellt.
    # An → AppCatalog.Read.All wird beantragt, und die Einrichtung vergleicht die
    # Fassung im Teams-Katalog mit dem ausgelieferten Paket.
    "TEAMS_APP_AKTIV": False,
    "VERFASSEN_HINWEIS_PC": False,     # Verfassen-Add-in: Hinweiszeile „Signatur … eingefügt“ auch am PC (mobil immer)
    "ADDIN_BASE_URL": "",               # External public URL override (e.g. https://gateway.contoso.com)
    "STRIP_CLIENT_SIGS_MOBILE": True,   # Outlook-Mobile-Signatur entfernen — sicher (bekannte Div-IDs)
    # ── Bypass-Wächter (Transportregel-Failover) ──────────────────────────────
    "WATCHDOG_ENABLED": False,          # Wizard-Schritt abgeschlossen
    "WATCHDOG_KIND": "",                # Legacy-Anzeige der Art; je Wächter im Register (data/watchdog_watchers.json)
    "WATCHDOG_TOKEN_HASH": "",          # Legacy-Einzel-Token (vor dem Mehrwächter-Register); neue Wächter haben eigene Tokens
    "WATCHDOG_SP_OBJECT_ID": "",        # Azure: Object-ID der Managed Identity
    "WATCHDOG_RULE_SPLIT": False,       # Phase 1: Route-Regel in Signatur-/S-MIME-Weg getrennt (opt-in)
    "APP_ACCESS_POLICY_ENABLED": False, # Least Privilege: ApplicationAccessPolicy-Scope-Gruppe automatisch pflegen
    # Wächter-Register (Heartbeats/Zustand je Wächter) liegt in
    # data/watchdog_watchers.json, der globale Regelzustand in
    # data/watchdog_state.json — NICHT hier: der Heartbeat (1/min) würde sonst
    # settings.json samt Geheimnissen minütlich neu schreiben.
    "EXO_RULE_SIG": "",                 # Name der Signatur-Transportregel (leer = "Route via <Name> (Signatur)")
    "EXO_RULE_SMIME": "",               # Name der S/MIME-Transportregel (erst nach Regeltrennung)
    # Widerrufspruefung (CRL) fuer Empfaengerzertifikate. Vorgabe AN: Die Zusage
    # "Zertifikate werden gegen Sperrlisten geprueft" gilt sonst nicht. Ist eine
    # Sperrliste nicht erreichbar, geht die Nachricht ueber das Portal statt
    # verschluesselt — sie faellt nicht aus. Wer ausgehendes HTTP zum Trustcenter
    # nicht zulassen kann, schaltet die Pruefung ab und weiss dann, dass der
    # Widerruf nicht geprueft wird.
    "CRL_CHECK": True,
    # Oertlich freigegebene Aussteller fuer Empfaengerzertifikate:
    # {SHA-256-Fingerabdruck: Bezeichnung}. Ergaenzt Microsofts Wurzelspeicher
    # um alles, was dort fehlt — etwa eine firmeneigene CA. Siehe trust_store.
    "TRUSTED_ISSUERS": {},
    # Ab Werk freigegebene Aussteller (trust_store.AB_WERK), die der Betreiber entfernt hat: Fingerabdrücke.
    "TRUST_WERK_ENTFERNT": [],
    # Woher kommt die Liste vertrauenswuerdiger Aussteller, und was passiert mit
    # dem, was nicht darin steht? Vorgaben so gesetzt, dass der Normalfall ohne
    # Zutun laeuft: bekannte Trustcenter werden angenommen, alles andere wartet.
    "TRUST_MS_ROOTS": True,          # Microsofts Wurzelprogramm beziehen
    "TRUST_AUTO_KNOWN": True,        # von bekannten Wurzeln ausgestellte automatisch annehmen
    "TRUST_UNKNOWN_MODE": "manuell", # "manuell" = warten auf Freigabe | "auto" = annehmen
    # Mail an die Verwaltung, sobald ein Zertifikat erstmals auf Freigabe wartet.
    # None/True = senden. Der Tagesbericht zeigt es unabhaengig davon.
    "NOTIFY_CERT_WAITING": True,
    "SKIP_DUPLICATE_SIG": True,         # Skip re-injection if gateway signature already in compose area
    # Die folgenden vier bietet die Oberflaeche an und der Code liest sie.
    # update() verwirft alles, was DEFAULTS nicht kennt — ohne Eintrag hier
    # liessen sich die Schalter bedienen, aber nicht speichern. Die Vorgabe ist
    # der Wert, den die Lesestelle als Ersatz einsetzt.
    "SIG_IMAGE_MODE": "auto",           # "auto" | "cid" | "inline" — handler.py
    "SKIP_SIG_IN_THREAD": True,         # keine zweite Gateway-Signatur im Thread
    "STRIP_SUBJECT_TAGS": True,         # [Signiert]-Marken aus dem Betreff nehmen
    "WELCOME_DISMISSED": False,         # Erstinstallations-Hinweis weggeklickt
    # Antwort-Signatur: ab der 2. eigenen Mail im Thread wird statt des vollen Blocks die
    # zugewiesene Antwort-Signatur genutzt (pro Postfach 'min_template' bzw. Richtlinie
    # TEMPLATE_POLICIES['min']); keine zugewiesen = keine Signatur. Immer aktiv, allein
    # über die Zuweisung gesteuert (kein globaler Schalter).
    "GATEWAY_NAME": "EXO Signature Gateway",  # Prefix for EXO connectors, rules, distribution groups
    "APP_POOL": [],   # [{client_id, client_secret, label}] — leer = primäre CLIENT_ID/SECRET nutzen
    "MAINTENANCE_MODE": False,  # Wenn True: Mails werden verarbeitet aber nicht zugestellt (Test-Modus)
    "LEXWARE_FIX_FORMAT": False,  # Zentrierte Lexware-Nachrichten (id="templateBody") auf linksbündig umstellen
}

# ── Klassifizierung der Schlüssel ─────────────────────────────────────────────
# EINE Deklaration, aus der abgeleitet wird: Maskierung für Vorlagen
# (public_view), Ausschluss beim Konfigurations-Export, und die Erkennung
# verwaister Schlüssel.
#
# Vorlagen bekommen `public_view()`, nie `get_all()`: Ein einziges
# `{{ s.CLIENT_SECRET }}` würde sonst ein Geheimnis ausgeben (`driftcheck.py`
# prüft das).

def _dns01_felder() -> tuple[dict, set]:
    """Einstellungen je Provider-Feld aus dem DNS-Katalog — EINE Quelle für
    Vorgaben, Geheimnisliste und Oberfläche (setup.html rendert dieselbe Liste
    über tls_acme_dns.katalog()). Namensbildung wie tls_acme_dns.feld_schluessel
    (hier nachgebildet, weil tls_acme_dns settings_store importiert;
    tests/test_dns01_gateway.py prüft beide gegeneinander)."""
    import dns_provider
    vorgaben, geheim = {}, set()
    for name, cls in dns_provider.PROVIDER.items():
        for f in cls.FELDER:
            k = f"DNS01_{name.upper()}_{f.schluessel.upper()}"
            vorgaben[k] = f.auswahl[0] if f.auswahl else ""
            if f.geheim:
                geheim.add(k)
    return vorgaben, geheim


_DNS01_VORGABEN, DNS01_GEHEIM = _dns01_felder()
DEFAULTS.update(_DNS01_VORGABEN)

# Datei unter data/ mit den NAMEN der Geheimnisse (main.py beim Start), für tools/vor_update_sicherung.py.
GEHEIMNIS_NAMEN = "geheimnis_namen.json"

SECRET_KEYS = frozenset({
    "ADMIN_PASSWORD_HASH",        # pbkdf2-Hash des Web-UI-Passworts
    "APP_POOL",                   # Liste von {client_id, client_secret, label}
    "CLIENT_SECRET",
    "DIGICERT_API_KEY",
    "HUB_API_KEY",
    "HUB_CLAIM_TOKEN",            # einmaliger Anbindungs-Token zum Hub
    "LICENSE_KEY",                # signierter Lizenzschlüssel
    "RELAY_PASSWORD",
    "RELAY_TARGET_PW",            # {ziel_id: klartext} — SMTP-AUTH-Passwörter der Routing-Ziele
    "DIREKT_SMARTHOST_PW",        # SMTP-AUTH am Smarthost des Direktversands
    "EWS_ONPREM_KENNWORT",        # Dienstkonto der lokalen Exchange (EWS, NTLM)
    "EWS_ORGANISATION_GEHEIMNISSE",  # dieselben Kennwörter der weiteren Organisationen, {id: {…}}
    "EWS_BEREICH_NEU_KENNWORT",   # ausstehendes Dienstkonto (ews_bereich), bis zur Prüfung
    "SMIME_KEY_PASSWORD",         # entschlüsselt die S/MIME-Privatschlüssel
    "SMTP_SUBMIT_CLIENT_SECRET",
    "SMTP_SUBMIT_PASSWORD",
    "SSO_SESSION_SECRET",         # signiert die Sitzungs-Cookies
    "WATCHDOG_TOKEN_HASH",        # PBKDF2-Hash des Wächter-Heartbeat-Tokens
} | DNS01_GEHEIM)                 # Zugangsdaten der DNS-Provider (DNS-01)

# Laufzeitzustand, den der Dienst selbst über force_update() schreibt. Nicht in
# DEFAULTS, aber legitim — hier deklariert, damit er nicht als verwaist gilt.
INTERNAL_KEYS = frozenset({
    "MAILBOX_HEALTH",             # gesundheit_store.py — nur noch Quelle der einmaligen Übernahme in mailbox_health.db
    "GATEWAY_AUDIT_LOG",          # health_check.py
    "_DAILY_LAST_RUN",            # scheduler.py
    "_BAUSTEINE_GEWAEHLT",        # webui/routen/setup.py — „Add-in oder Gateway“ in der Einrichtung entschieden
    "_MODUS_GEWAEHLT",            # webui/routen/setup.py — Betriebsart bewusst gespeichert (Schritt 3 abgehakt)
    "_OOO_STATE",                 # abwesenheit.py — zuletzt gesetzter OOF-Text je Postfach
    "_OOO_LAST",                  # abwesenheit.py — Zählung des letzten Poll-Laufs
    "_NOTBETRIEB_LAST",           # notbetrieb.py — Zählung des letzten Schatten-Abgleichs
    "_NOTBETRIEB_MESSUNG",        # notbetrieb.py — Platzmessung aus Exchange (Was-wäre-wenn)
    "_OOO_UEBERSICHT",            # abwesenheit.py — gecachter Status-Scan (Admin-Dashboard)
    "_ADDIN_MANIFEST_STAND",      # webui/routen/addin.py — {hash, version} des zuletzt
                                  # ausgelieferten Manifests; Version steigt nur bei Änderung
    "_TEAMS_APP_STAND",           # webui/routen/addin.py — dasselbe für das Teams-App-Paket (Tab)
    "_TEAMS_NOTFALL_STAND",       # webui/routen/addin.py — dasselbe für die Teams-App „Notfall-Mail“
    "_ADDIN_VERFASSEN_STAND",     # webui/routen/addin_verfassen.py — dasselbe für das Verfassen-Add-in
    "_ADDIN_SENDEN_STAND",        # webui/routen/addin_senden.py — dasselbe für das S/MIME-Add-in
    "_ADDIN_MANIFEST_LOKAL_STAND",  # webui/routen/addin.py — dasselbe für das Manifest
                                  # „Bereitstellung in Exchange lokal“
    "_ADRESS_KENNUNGEN",          # adress_abgleich.py — feste Kennungen zu Adressen in den Einstellungen
    "_APP_BEREICH_STAND",         # app_bereich.py — Zustand der Zugriffsbeschränkung im Tenant beim letzten Lauf
    "_RECHTE_STAND",              # berechtigungen.py — zuletzt im Token gesehene Anwendungsberechtigungen
    "_ADDIN_HINWEIS",             # addin_hinweis.py — was per Mail gemeldet ist und seit wann es wartet
    "_ADDIN_KATALOG",             # addin_verteilung.py — Fassung der Add-ins im Admin-Katalog
    "_TEAMS_KATALOG",             # teams_katalog.py — Fassung der Teams-Apps im Katalog
    "_SCHEMA_VERSION",            # Migrationsstand, s.u.
    "_UPDATE_KANAL_VORHER",       # _migrate_v10_to_v11 — Kanal vor dem Wegfall von Nightly
    "_DIREKTVERSAND_PROBE",       # direktversand_probe.py — Stand der letzten Probe
    "_DMARC_ZIEL",                # dmarc_berichte.py — aufgelöstes Ziel {adresse, art, id}
    "_ZERT_ABGELAUFEN_GEMELDET",  # scheduler._check_cert_expiry — {email: Tag der letzten Ablaufmail}
    "_DMARC_LESE_APP",            # dmarc_lese_app.py — {client_id, objekt_id} der eigenen Lese-App
    "_SMIME_REGELN_STAND",        # setup_wizard.py — angewendeter Stand des S/MIME-Regel-Solls
    "_ADDIN_VERTEILUNG",          # addin_verteilung.py — je Add-in: Soll-Fassung + erstes Sichten
    "_ADDIN_LOKAL",               # addin_verteilung.py — Hybrid-Nutzer: Tag des letzten Add-in-Abrufs
    "_ADDIN_ABBRUCH",             # addin_abbruch.py — Postfächer, bei denen das Verfassen-Add-in vor dem Abruf aufgab
    "_ADDIN_LAUFZEIT",            # addin_laufzeit.py — je Postfach und Client: Fassung des Add-in-Codes beim letzten Abruf
    "_REGEL_AUTO_AUSNAHME",       # regel_auto_ausnahme.py — letzter Live-Befund der Auto-Antwort-Ausnahme
    "_AUTO_UPDATE",               # auto_update.py — Schritt und Ergebnis der letzten Nacht
    "_EINRICHTUNG_EINWILLIGUNG",  # einrichtung_hub.py — Einwilligung: an/aus, Zeitpunkt, angemeldete Person
    "_EINRICHTUNG_ZURUECK_OFFEN", # einrichtung_hub.py — „zurückgezogen“ hat der Hub noch nicht angenommen
    "_REGEL_VORRANG",             # regel_vorrang.py — fremde Stop-Regeln vor den Regeln des Gateways, letzter Live-Befund
    "_EINGANG_CONNECTOR",         # eingang_connector.py — letzter Live-Befund, Zeitpunkt des Entfernens
    "_OWA_SIGNATUR_STAND",        # owa_signatur.py — je Hybrid-Nutzer Prüfsumme der übertragenen Signatur
    "_OWA_SIGNATUR_LAST",         # owa_signatur.py — Zählung des letzten Abgleichs
    "_EWS_BEREICH_STAND",         # ews_bereich.py — Gruppe, letzte Messung, wartende Mitglieder
    "_ERNEUERUNG_ANGEKUENDIGT",   # erneuerung_vorankuendigung.py — Ankündigung je Postfach samt Abwahl-Link (Hash)
    "_CA_ZUSTIMMUNG",             # ca_backends/hub_provider.py — {postfach: {anbieter: Zeitpunkt}}:
                                  # Zustimmung zu den CA-Bedingungen bei der letzten Bestellung,
                                  # wiederverwendet für die automatische Verlängerung
})

# Schlüssel aus entfernten Funktionen. Sie blieben in settings.json stehen, weil
# _save() unbekannte Schlüssel mitschreibt — auf jedem ausgelieferten Gateway.
# Die CA-Zugangsdaten sind dabei das Problem: nach dem Ausbau der
# Direktanbindung (v1.5.125) las sie kein Code mehr, und es gab keine
# Oberfläche, um sie zu löschen. Zugangsdaten einer früher konfigurierten
# Sectigo- oder SwissSign-Anbindung blieben sonst in der Datei.
OBSOLETE_KEYS = {
    "INTERN_OHNE_ADDIN":           "jetzt BAUSTEIN_INTERN_GATEWAY (Quelle der Bausteine) — Migration v13→v14",
    "PRIVAT_SIG_AKTIV":            "Private Mails (#privat) entfernt — die Werte werden vor dem Löschen gesichert (OBSOLETE_SICHERN)",
    "PRIVAT_TRIGGER":              "Private Mails (#privat) entfernt — die Werte werden vor dem Löschen gesichert (OBSOLETE_SICHERN)",
    "PRIVAT_SIGNATUREN":           "Private Mails (#privat) entfernt — die Werte werden vor dem Löschen gesichert (OBSOLETE_SICHERN)",
    "NOTBETRIEB_IMAP":             "IMAP-Zugang des Ausfallschutzes — entfernt",
    "NOTBETRIEB_SMTP":             "Senden aus Mailprogrammen (587) des Ausfallschutzes — entfernt",
    "NOTBETRIEB_PROBE_POSTFACH":   "Probe-Postfach des Direktversands — jetzt DIREKTVERSAND_PROBE_POSTFACH (Einstellungen → Mailfluss)",
    "_NOTBETRIEB_PROBE":           "Stand der Direktversand-Probe — jetzt _DIREKTVERSAND_PROBE",
    "_DMARC_GRUPPE":               "Rollen-Soll für Group-Conversation.Read.All wird seit v1.12.146 beim Lesen abgeleitet (dmarc_berichte.gruppen_rolle_noetig) — der gespeicherte Wert folgte dem Umschalten der Eingrenzung nicht",
    "SMTP_CLIENTZERT_BEOBACHTEN":  "Messschalter — durch EXO_ERKENNUNG ersetzt (v1.11.24), das das Client-Zertifikat nur anfordert, wo die Adresse nicht reicht",
    "WEBUI_USERNAME":              "lokale Anmeldung nur mit Kennwort (v1.10.77) — es gibt genau ein lokales Konto",
    "STRIP_CLIENT_SIGS":           "jetzt STRIP_CLIENT_SIGS_MOBILE — Migration v2→v3",
    "STRIP_CLIENT_SIGS_DESKTOP":   "Entfernen selbst erstellter Desktop-Signaturen (experimentell) — entfernt",
    "SIG_STRIP_MIN_MATCH_PCT":     "Schwellenwert dazu — entfernt",
    "DOMAIN_ROUTING_ENABLED":      "blendete nur die Routing-Karten auf der Relay-Seite ein — seit v1.12.18 eigener Reiter Einstellungen → Mail-Routing, immer sichtbar",
    "COEX_ENABLED":                "blendete nur die Karte Hybrid-Koexistenz ein — seit v1.12.18 immer sichtbar unter Einstellungen → Mail-Routing",
    "SMTP_ACL_EXTRA_CIDRS":        "Zusatzliste erlaubter Quellnetze — durch das SMTP-Relay ersetzt (v1.8.15), das Absender und Ziel mitprüft",
    "SMTP_RELAY_NETWORKS":         "Netz ist keine Freigabe mehr — die Geräteliste ist es (v1.8.4); Lernbereich: SMTP_RELAY_LERN_NETZE",
    "SMTP_RELAY_EXTERNAL":         "je Gerät statt global (v1.8.4); Vorgabe für neue Geräte: SMTP_RELAY_EXTERN_VORGABE",
    "SECTIGO_API_BASE":            "CA-Direktanbindung entfernt (v1.5.125)",
    "SECTIGO_CERT_TYPE":           "CA-Direktanbindung entfernt (v1.5.125)",
    "SECTIGO_CUSTOMER_URI":        "CA-Direktanbindung entfernt (v1.5.125)",
    "SECTIGO_LOGIN":               "CA-Direktanbindung entfernt (v1.5.125)",
    "SECTIGO_MODE":                "CA-Direktanbindung entfernt (v1.5.125)",
    "SECTIGO_ORG_ID":              "CA-Direktanbindung entfernt (v1.5.125)",
    "SECTIGO_PASSWORD":            "CA-Direktanbindung entfernt (v1.5.125) — ZUGANGSDATUM",
    "SECTIGO_TERM":                "CA-Direktanbindung entfernt (v1.5.125)",
    "SWISSSIGN_API_BASE":          "CA-Direktanbindung entfernt (v1.5.125)",
    "SWISSSIGN_API_KEY":           "CA-Direktanbindung entfernt (v1.5.125) — ZUGANGSDATUM",
    "SWISSSIGN_CLIENT_REFERENCE":  "CA-Direktanbindung entfernt (v1.5.125)",
    "SWISSSIGN_MODE":              "CA-Direktanbindung entfernt (v1.5.125)",
    "SWISSSIGN_PRODUCT_REFERENCE": "CA-Direktanbindung entfernt (v1.5.125)",
    "SWISSSIGN_USERNAME":          "CA-Direktanbindung entfernt (v1.5.125)",
    "CERT_PROVIDER":               "Anbieterwahl liegt jetzt beim Hub-Katalog",
    "HUB_CERT_API_KEY":            "ersetzt durch HUB_API_KEY",
    "HUB_CERT_BASE_URL":           "ersetzt durch HUB_BASE_URL",
    "HUB_CERT_EMAIL":              "ersetzt durch HUB_EMAIL",
    "HUB_CERT_NAME":               "ersetzt durch HUB_NAME",
    "GRAPH_SEND_TO_ALL_FALLBACK":  "send_to_all ist seit v1.5.68 Standard",
    "GATEWAY_EXTERNAL_URL":        "aufgegangen in ADDIN_BASE_URL (v1.7.237) — "
                                   "ein vorhandener Wert wird beim Start übernommen",
    # Mit v1.4.91 ausgebaut (Port 443 statt 8080). Ohne Eintrag hier meldet
    # `unknown_keys()` den Schlüssel bei JEDEM Start; die Warnung allein
    # räumt nichts auf.
    "SMTP_HOSTNAME":               "SMTP-Hostname-Sektion entfernt (v1.4.91)",
    "SMTP_TLS_CERT_SMTP":          "SMTP-Hostname-Sektion entfernt (v1.4.91)",
}

MASK = "••••••••"


def public_view() -> dict:
    """Alle Einstellungen mit maskierten Geheimnissen — für Vorlagen-Kontexte.

    Die Maske erhält die Wahrheitswert-Semantik: ein gesetztes Geheimnis bleibt
    truthy, ein leeres bleibt leer. Vorlagen, die nur `{% if s.X %}` prüfen
    (der einzige heutige Gebrauch), verhalten sich damit unverändert.
    """
    d = get_all()
    for k in SECRET_KEYS:
        if k not in d:
            continue
        v = d[k]
        if isinstance(v, list):
            d[k] = [MASK] * len(v)        # APP_POOL: Länge bleibt aussagekräftig
        elif isinstance(v, dict):
            d[k] = {kk: MASK for kk in v}  # RELAY_TARGET_PW: Ziel-IDs bleiben, Werte maskiert
        elif v:
            d[k] = MASK
    return d


def unknown_keys() -> list:
    """Gespeicherte Schlüssel ohne Deklaration — Kandidaten für OBSOLETE_KEYS.

    Wird beim Start protokolliert, damit künftige Verwaisungen auffallen,
    statt sich still anzusammeln.
    """
    with _lock:
        if not _data:
            init()
        return sorted(set(_data) - set(DEFAULTS) - INTERNAL_KEYS - set(OBSOLETE_KEYS))


# Entfernte Schlüssel, deren Werte vor dem Löschen einmalig neben settings.json gesichert werden
# (Nutzerinhalt, nicht nur Zustand): settings.obsolete-<Name>.json, Rechte 600, bleibt liegen.
OBSOLETE_SICHERN = frozenset({"PRIVAT_SIG_AKTIV", "PRIVAT_TRIGGER", "PRIVAT_SIGNATUREN"})


def _obsolete_sichern(werte: dict) -> None:
    """Werte aus OBSOLETE_SICHERN in eine eigene Datei schreiben, ohne eine vorhandene zu überschreiben."""
    if not werte:
        return
    import secure_io
    ziel = SETTINGS_FILE.with_name("settings.obsolete-privat.json")
    if ziel.exists():
        return
    secure_io.write_secret_json(ziel, werte)
    log.info("Entfernte Einstellungen gesichert in %s: %s", ziel.name, ", ".join(sorted(werte)))


def purge_obsolete() -> list:
    """Schlüssel aus entfernten Funktionen löschen. Gibt die entfernten zurück.

    Bewusst NUR die ausdrücklich gelistete Menge — niemals pauschal alles
    Unbekannte. Ein unbekannter Schlüssel kann Laufzeitzustand aus einem
    Codepfad sein, den man gerade nicht im Blick hat; ihn zu löschen wäre
    schlimmer als ihn stehen zu lassen.
    """
    with _lock:
        if not _data:
            init()
        removed = [k for k in OBSOLETE_KEYS if k in _data]
        if not removed:
            return []
        _obsolete_sichern({k: _data[k] for k in removed if k in OBSOLETE_SICHERN})
        for k in removed:
            _data.pop(k, None)
        _save()
    return removed


# ── Schema versioning / migrations ────────────────────────────────────────────
# Bump SETTINGS_SCHEMA_VERSION and append a migration function whenever a
# setting's SHAPE changes (renamed key, changed type, restructured nesting) in
# a way that requires transforming already-persisted values. Simply adding a
# new DEFAULTS key does NOT need a migration — that's handled automatically by
# the dict-merge in init(). Migrations run once, in order, and are recorded via
# the internal "_SCHEMA_VERSION" key so they never re-run on an already-migrated file.
SETTINGS_SCHEMA_VERSION = 17

# Geänderte Vorgaben: {Schema, mit dem die neue gilt: {Schlüssel: Vorgabe davor}}. Steht ein Schlüssel nicht in der Datei einer
# Bestandsanlage, bekäme sie beim Start sonst still die NEUE Vorgabe, und _save() schriebe sie fest. In einer Migration ließe sich
# das nicht mehr erkennen: Dort sind die Vorgaben schon untergelegt.
ALTE_VORGABEN: dict[int, dict] = {15: {"BAUSTEIN_SIG_GATEWAY": True}, 17: {"NOTIFICATION_DG_ACCEPT_EXTERNAL": False}}


def _bestandsanlage(daten: dict) -> bool:
    """Einrichtung begonnen."""
    return bool(daten.get("SETUP_COMPLETE") or daten.get("TENANT_ID") or daten.get("CLIENT_ID"))


def alte_vorgaben(gespeichert: dict) -> dict:
    """Was einer Bestandsanlage mit diesem Inhalt an früheren Vorgaben fehlt; leer bei neuen Installationen."""
    if not _bestandsanlage(gespeichert):
        return {}
    stand = gespeichert.get("_SCHEMA_VERSION") or 0
    return {k: v for ziel, alt in ALTE_VORGABEN.items() if stand < ziel for k, v in alt.items() if k not in gespeichert}


def _migrate_v0_to_v1(data: dict) -> dict:
    """
    Baseline migration for settings.json files that predate schema versioning.
    No structural changes — just establishes the version marker so future
    migrations have a known starting point to diff against.
    """
    return data


def _migrate_v1_to_v2(data: dict) -> dict:
    """GATEWAY_EXTERNAL_URL geht in ADDIN_BASE_URL auf.

    Beide beantworteten dieselbe Frage — unter welcher Adresse ist das Gateway
    von aussen erreichbar — mit getrennten Rangfolgen, sodass ein Gateway die
    eine korrekt und die andere falsch beantworten konnte (siehe `aussenadresse`).

    Uebernommen wird nur, wenn ADDIN_BASE_URL leer ist: Wer beide gesetzt hatte,
    hat sich fuer die kanonische entschieden, und die gewinnt.
    """
    alt = (data.get("GATEWAY_EXTERNAL_URL") or "").strip()
    if alt and not (data.get("ADDIN_BASE_URL") or "").strip():
        data["ADDIN_BASE_URL"] = alt.rstrip("/")
        log.info("settings_store: GATEWAY_EXTERNAL_URL → ADDIN_BASE_URL übernommen (%s)", alt)
    data.pop("GATEWAY_EXTERNAL_URL", None)
    return data


def _migrate_v2_to_v3(data: dict) -> dict:
    """STRIP_CLIENT_SIGS → STRIP_CLIENT_SIGS_MOBILE: Entfernt wird nur noch die Signatur der Outlook-App, an ihren
    bekannten Kennungen. Das ist sicher und deshalb an, unabhängig vom alten Wert. Wer nie speicherte, hat den Schlüssel
    nicht in der Datei; für den gilt die Vorgabe."""
    if "STRIP_CLIENT_SIGS" in data:
        data["STRIP_CLIENT_SIGS_MOBILE"] = True
        data.pop("STRIP_CLIENT_SIGS", None)
        log.info("settings_store: STRIP_CLIENT_SIGS → STRIP_CLIENT_SIGS_MOBILE=True")
    return data


def _migrate_v3_to_v4(data: dict) -> dict:
    """Vorlagenwahl von `use_policy` entkoppelt (v1.9.113, siehe policies.py).

    Signatur, Antwort-Signatur und Abwesenheit sind seither Nutzerwahl:
    Postfach-Feld > Gruppen-Default > globaler Default, unabhängig von
    `use_policy`; das gilt nur noch für Banner und Disclaimer. Ziel dieser
    Migration: Die EFFEKTIVE Vorlage jedes Postfachs bleibt unverändert.

    * `use_policy` falsch: Ein FEHLENDES Feld hiess bisher „default" (Signatur)
      bzw. „keine" (Antwort-Signatur, Abwesenheit). Künftig hiesse es „folgt dem
      Default" — darum wird der bisherige Wert ausdrücklich festgeschrieben.
    * `use_policy` wahr oder fehlend: Hier galten diese Felder NICHT (die
      Richtlinie entschied). Künftig wären sie eine Wahl — darum werden solche
      eingefrorenen Kopien entfernt.

    ⚠️ Nur als Migration, nicht bei jedem Start: Danach ist ein fehlendes Feld
    bei use_policy=false eine gewollte „folgt dem Default"-Wahl.
    """
    cfg = data.get("MAILBOX_CONFIG")
    if not isinstance(cfg, dict):
        return data
    neu: dict = {}
    geaendert = 0
    for key, eintrag in cfg.items():
        if not isinstance(eintrag, dict):
            neu[key] = eintrag
            continue
        e = dict(eintrag)
        if not bool(e.get("use_policy", True)):
            e.setdefault("template", "default")
            e.setdefault("min_template", "")
            e.setdefault("oof_template", "")
        else:
            for feld in ("template", "min_template", "oof_template"):
                e.pop(feld, None)
        if e != eintrag:
            geaendert += 1
        neu[key] = e
    data["MAILBOX_CONFIG"] = neu
    if geaendert:
        log.info("settings_store: Vorlagenwahl entkoppelt — %d Postfach-Eintrag/Einträge "
                 "auf ausdrückliche Wahl umgestellt", geaendert)
    return data


def _migrate_v4_to_v5(data: dict) -> dict:
    """Schalter ABWESENHEIT_AKTIV eingeführt (Vorgabe aus).

    Ohne diese Migration verschwänden auf Bestandsanlagen, die Abwesenheiten schon
    nutzen, beim Update Menüpunkt und Spalte — und der Abgleich stünde still. Darum
    an, sobald irgendein Merkmal der Nutzung vorliegt: zentrale Notiz an,
    Kalender-Automatik an, eine Abwesenheitsvorlage als Standard, in einer
    Gruppen-Regel oder an einem Postfach.
    """
    tp = data.get("TEMPLATE_POLICIES") or {}
    cp = data.get("CUSTOM_POLICIES") or []
    mc = data.get("MAILBOX_CONFIG") or {}
    genutzt = bool(
        data.get("OOO_ENABLED") or data.get("OOO_CALENDAR_AUTO")
        or (isinstance(tp, dict) and (tp.get("oof") or "").strip())
        or any(isinstance(p, dict) and p.get("applies_to") == "oof" for p in cp)
        or any(isinstance(e, dict) and ((e.get("oof_template") or "").strip()
                                        or e.get("ooo_calendar"))
               for e in (mc.values() if isinstance(mc, dict) else []))
    )
    data["ABWESENHEIT_AKTIV"] = genutzt
    log.info("settings_store: ABWESENHEIT_AKTIV=%s (Bestand %s)", genutzt,
             "nutzt Abwesenheiten" if genutzt else "ohne Abwesenheiten")
    return data


def _migrate_v5_to_v6(data: dict) -> dict:
    """Update-Kanal wird eine Einstellung des Gateways (v1.10.107).

    Bis dahin merkte sich nur der BROWSER den Kanal (localStorage), mit der
    Vorgabe „main“. Bestehende Installationen kommen auf „nightly“ (heute Beta),
    neue auf den Kanal ihrer Fassung (Beta → „main“, sonst „release“). Bestand =
    Einrichtung begonnen: SETUP_COMPLETE, TENANT_ID oder CLIENT_ID gesetzt.
    Vor Schema v6 gab es den Schlüssel nicht; was hier ankommt, ist die Vorgabe
    aus DEFAULTS, keine Wahl des Betreibers.
    """
    bestand = _bestandsanlage(data)
    # Neue Installation: Kanal der Fassung, mit der sie aufgesetzt wurde. Aus einer Beta (stand-auschecken.sh main) bliebe sie
    # sonst auf „release“, und das nächste Update holte das Stabil-Release statt der nächsten Beta.
    neu = "main" if "-beta." in str(config.VERSION) else "release"
    data["UPDATE_CHANNEL"] = "nightly" if bestand else neu
    log.info("settings_store: UPDATE_CHANNEL=%s (%s)", data["UPDATE_CHANNEL"],
             "Bestandsanlage" if bestand else "neue Installation")
    return data



def _migrate_v6_to_v7(data: dict) -> dict:
    """Weiterleitungsziele bekommen den Schalter `tls_pruefen` (v1.10.112).

    Bis dahin prüfte das Gateway das TLS-Zertifikat eines Ziels nie. Neue Ziele
    prüfen ab Werk; bestehende behalten das bisherige Verhalten, damit ein Ziel
    mit IP-Adresse oder eigenem Zertifikat nach dem Update nicht still
    scheitert. `tls_uebernommen` hält fest, dass das keine Wahl des Betreibers
    war — `abnahme._tls_rueckweg` meldet es, bis das Ziel gespeichert wird.
    """
    ziele = data.get("RELAY_TARGETS")
    if isinstance(ziele, dict):
        for zid, t in ziele.items():
            if isinstance(t, dict) and "tls_pruefen" not in t:
                t["tls_pruefen"] = False
                t["tls_uebernommen"] = True
                log.info("settings_store: Routing-Ziel %s ohne TLS-Prüfung übernommen", zid)
    return data


def _migrate_v7_to_v8(data: dict) -> dict:
    """Gruppen-Regeln tragen alle Slots in EINER Regel (v1.12.90).

    Altformat: eine Regel je Slot (`applies_to` + `template`). Neu:
    `{"vorlagen": {slot: wert}, "fest": [...]}` — Umwandlung über
    `policies.regeln`, danach `policies.zusammenfassen`: benachbarte Regeln
    derselben Gruppe werden eine; ein Slot, den die frühere schon trug, war
    nie wirksam und entfällt (protokolliert). Wirkungsgleich, geprüft von
    tests/test_gruppenregeln_fest.py. Damals begann `fest` je Regel leer;
    seit v9 (`_migrate_v8_to_v9`) entfällt es — `regeln()` liefert es nicht mehr.
    """
    cp = data.get("CUSTOM_POLICIES")
    if not isinstance(cp, list) or not cp:
        return data
    import policies
    rg = policies.regeln(cp)
    neu, tot = policies.zusammenfassen(rg)
    if len(rg) != len(cp):
        log.info("settings_store: %d unbrauchbare Gruppen-Regel(n) verworfen (nie ausgewertet)",
                 len(cp) - len(rg))
    for t in tot:
        log.info("settings_store: Gruppen-Regel %s war nie wirksam (frühere Regel derselben "
                 "Gruppe legt den Slot fest) — entfällt", t)
    log.info("settings_store: Gruppen-Regeln umgestellt — %d Regel(n) → %d", len(cp), len(neu))
    data["CUSTOM_POLICIES"] = neu
    return data


def _migrate_v8_to_v9(data: dict) -> dict:
    """Zwei Ebenen mit Festschreiben statt `use_policy` und `fest` je Regel (v1.12.99).

    Bis v1.12.98 entschied `use_policy` am Postfach, ob Banner, Disclaimer und
    Add-in-Auswahl aus der Richtlinie kamen; Signatur, Antwort-, interne
    Signatur und Abwesenheit waren Postfach-Wahl, festschreibbar nur über
    `fest` je Gruppen-Regel. Seither gilt für JEDEN Slot dieselbe Regel
    (policies.py): Greift eine Gruppen-Regel, schreibt sie fest
    (RICHTLINIE_GRUPPE_FEST, Vorgabe an), sonst der Standard nur mit
    RICHTLINIE_STANDARD_FEST (Vorgabe aus).

    * `use_policy` entfällt — `policies.use_policy_abloesen` (wirkungsgleich:
      wirkungslose Felder weg, „keine“ ausdrücklich gesetzt).
    * `fest` je Regel entfällt (protokolliert, welche Regeln es trugen).
    * Wo eine Postfach-Wahl bisher galt und jetzt unter einer Gruppen-Regel
      ruht, steht das Postfach mit den Slots in RICHTLINIE_RUHT_SEIT_UMSTELLUNG
      (Aufgabe „richtlinien-ruhend“) und im Protokoll. Das ist eine gewollte
      Verhaltensänderung.
    """
    import gruppen
    import policies
    cp = data.get("CUSTOM_POLICIES")
    cp = cp if isinstance(cp, list) else []
    mc = data.get("MAILBOX_CONFIG")
    mc = mc if isinstance(mc, dict) else {}

    # Regeln einzeln normalisieren, damit das alte `fest` je Regel zugeordnet bleibt.
    rg: list[dict] = []
    alt_fest: list[set] = []
    for pol in cp:
        r = policies.regeln([pol])
        if not r:
            continue
        rg.append(r[0])
        roh = pol.get("fest") if "vorlagen" in pol else None
        alt_fest.append({x for x in roh if isinstance(x, str)} if isinstance(roh, list) else set())
        if alt_fest[-1]:
            log.info("settings_store: Gruppen-Regel „%s“ trug fest=%s — ersetzt durch den "
                     "Schalter RICHTLINIE_GRUPPE_FEST", r[0]["group_name"], sorted(alt_fest[-1]))

    neu_mc, meldungen = policies.use_policy_abloesen(mc, nur_mit_schluessel=False)
    for m in meldungen:
        log.info("settings_store: use_policy abgelöst — %s", m)

    gruppe_fest = data.get(policies.SCHALTER_GRUPPE, True) is not False
    ruht: dict[str, list[str]] = {}
    if rg and gruppe_fest:
        groups = gruppen.interne_gruppen_aus(data)    # Schlüssel von MAILBOX_CONFIG bleiben gleich
        for key, alt in mc.items():
            if not isinstance(alt, dict):
                continue
            neu = neu_mc[key]
            over, quelle = policies._auswerten(rg, groups, key)
            eigen_galt_richtlinie = not bool(alt.get("use_policy", True))
            for slot in policies.ALLE_SLOTS:
                if slot not in quelle or not policies.hat_eigene_wahl(neu, slot):
                    continue
                if slot in ("banner", "disclaimer", "addin"):
                    galt = eigen_galt_richtlinie
                else:
                    # Greifende Regel = erste passende, die den Slot trägt.
                    i = next(i for i, r in enumerate(rg)
                             if key in (groups.get(r["group_name"]) or ()) and slot in r["vorlagen"])
                    galt = slot not in alt_fest[i]
                eigen = policies._norm(slot, neu.get(policies.SLOT_FELD[slot]))
                if galt and eigen != policies._norm(slot, over[slot]):
                    ruht.setdefault(key, []).append(slot)
        for key, slots in ruht.items():
            log.warning("settings_store: Postfach %s — eigene Wahl für %s ruht ab jetzt "
                        "(Gruppen-Regel schreibt fest)", key, ", ".join(slots))

    if isinstance(data.get("MAILBOX_CONFIG"), dict):
        data["MAILBOX_CONFIG"] = neu_mc
    if isinstance(data.get("CUSTOM_POLICIES"), list):
        data["CUSTOM_POLICIES"] = rg
    if ruht:
        data["RICHTLINIE_RUHT_SEIT_UMSTELLUNG"] = ruht
    return data


def _migrate_v9_to_v10(data: dict) -> dict:
    """Mails der Zertifizierungsstelle ersetzen: neue Installationen starten mit
    „an“ (Vorgabe in DEFAULTS), bestehende behalten „aus“.

    Die Funktion löscht Mails in Postfächern und braucht `Mail.ReadWrite`; ein
    Bestand soll sie erst nach eigener Entscheidung bekommen. Bestand =
    Einrichtung begonnen (wie `_migrate_v5_to_v6`). Dies ist die EINZIGE Stelle,
    an der Neuinstallation und Bestand sich unterscheiden."""
    bestand = _bestandsanlage(data)
    if bestand:
        data["CA_MAILS_ERSETZEN"] = False
    log.info("settings_store: CA_MAILS_ERSETZEN=%s (%s)", data.get("CA_MAILS_ERSETZEN", DEFAULTS["CA_MAILS_ERSETZEN"]),
             "Bestandsanlage" if bestand else "neue Installation")
    return data


def _migrate_v10_to_v11(data: dict) -> dict:
    """Es gibt nur noch die Kanäle Stabil und Beta (v1.17.136): `nightly` wird `main` (Beta).

    `main` und nicht ein neuer Name: Eine ältere Fassung, auf die jemand zurückgeht, kennt ihn. Der alte Wert bleibt
    unter `_UPDATE_KANAL_VORHER` stehen."""
    if data.get("UPDATE_CHANNEL") == "nightly":
        data["_UPDATE_KANAL_VORHER"] = "nightly"
        data["UPDATE_CHANNEL"] = "main"
        log.info("settings_store: Update-Kanal Nightly entfällt, jetzt Beta")
    return data


# Vorgabe des Betreff-Vermerks bis v1.17.175. Mails mit ihm liegen weiter in Postfächern, deshalb entfernt
# smime_kopf.vermerk_praefixe ihn auch künftig aus Antworten.
VERMERK_UNBESTAETIGT_FRUEHER = "Signatur nicht bestätigt"


def _migrate_v11_to_v12(data: dict) -> dict:
    """Der Vermerk für eine unbestätigte Signatur nennt die Folge für den Leser: „Absender nicht bestätigt“.

    Die S/MIME-Seite speichert die Vorgabe mit, deshalb steht sie in vielen settings.json. Nur dieser Wert wird
    umgestellt, ein eigener Text bleibt."""
    if data.get("SMIME_TAG_UNBESTAETIGT") == VERMERK_UNBESTAETIGT_FRUEHER:
        data["SMIME_TAG_UNBESTAETIGT"] = DEFAULTS["SMIME_TAG_UNBESTAETIGT"]
        log.info("settings_store: Betreff-Vermerk für unbestätigte Signaturen heißt jetzt „%s“", DEFAULTS["SMIME_TAG_UNBESTAETIGT"])
    return data


def _migrate_v12_to_v13(data: dict) -> dict:
    """CERT_RENEWAL_THRESHOLDS (Liste, nur in der Datei änderbar) wird zu CERT_ORDER_DAYS (eine Zahl, mit Feld).

    Bestellt wurde an der zweitgrößten Stufe, bei nur einer an dieser. Die Vorgabe 30, 14, 7, 1 ergibt wieder 14."""
    stufen = sorted({int(t) for t in data.pop("CERT_RENEWAL_THRESHOLDS", None) or []
                     if str(t).strip().isdigit() and int(t) > 0})
    if stufen:
        data["CERT_ORDER_DAYS"] = min(stufen[-2] if len(stufen) > 1 else stufen[0], 60)
        log.info("settings_store: Zertifikate werden %s Tage vor dem Ablauf bestellt (bisher Stufen %s)",
                 data["CERT_ORDER_DAYS"], stufen)
    return data


def _migrate_v13_to_v14(data: dict) -> dict:
    """INTERN_OHNE_ADDIN wird zum Haken „Gateway“ der internen Signatur (BAUSTEIN_INTERN_GATEWAY).

    Bisher hing das Gateway die interne Signatur auch an, wenn es wegen SIGN_INTERNAL_ONLY_MAIL jede interne Mail
    bearbeitet, und das Add-in folgte dem Haken der normalen Signatur. Beides wird übernommen, damit sich keine Mail ändert.

    ⚠️ Zuweisen, nie `setdefault`: init() legt vor den Migrationen die Vorgaben unter die Datei, der Schlüssel ist also immer da."""
    alt = data.pop("INTERN_OHNE_ADDIN", None)
    gateway = alt is True or (data.get("SIGN_INTERNAL_ONLY_MAIL") is True and data.get("BAUSTEIN_SIG_GATEWAY") is not False)
    if gateway:
        data["BAUSTEIN_INTERN_GATEWAY"] = True
        log.info("settings_store: Interne Signatur kommt weiter auch vom Gateway (Quelle der Bausteine)")
    if data.get("BAUSTEIN_SIG_ADDIN") is False:
        data["BAUSTEIN_INTERN_ADDIN"] = False
    return data


def _migrate_v14_to_v15(data: dict) -> dict:
    """Neue Vorgabe „Signatur nur vom Add-in“ (BAUSTEIN_SIG_GATEWAY aus). Bestandsanlagen behalten ihren Stand (alte_vorgaben);
    wer noch nicht eingerichtet hat, bekommt die neue Vorgabe, auch wenn die Datei schon die alte enthält."""
    if not _bestandsanlage(data):
        data["BAUSTEIN_SIG_GATEWAY"] = DEFAULTS["BAUSTEIN_SIG_GATEWAY"]
    return data


def _migrate_v15_to_v16(data: dict) -> dict:
    """Das Mailprotokoll hat eine eigene Frist (NACHWEIS_RETENTION_DAYS), bisher galt die der Protokolldateien für beide.

    Ein selbst gewählter Wert gilt für beide weiter: Kürzer wäre verlorener Nachweis, länger gegen den Willen des Administrators.
    Stand dort die alte Vorgabe 30, gilt die neue."""
    alt = data.get("LOG_RETENTION_DAYS", 30)
    if str(alt).strip() not in ("30", ""):
        data["NACHWEIS_RETENTION_DAYS"] = alt
    return data


def _migrate_v16_to_v17(data: dict) -> dict:
    """Die Verteilerliste nimmt ab jetzt von Anfang an Mail von außen an. Gibt es noch keine, gilt die neue Vorgabe; eine
    vorhandene bleibt, wie sie in Exchange ist, und die Aufgabe `verteilerliste-hub` empfiehlt die Änderung."""
    if not data.get("NOTIFICATION_DG_EMAIL"):
        data["NOTIFICATION_DG_ACCEPT_EXTERNAL"] = True
    return data


# Ordered list of (target_version, migration_fn). Each fn receives the full
# settings dict and returns the migrated dict. Append new entries as the
# schema evolves — never remove, reorder, or renumber existing ones, since a
# settings.json on an old version must be able to replay the full chain.
_MIGRATIONS: list[tuple[int, Callable[[dict], dict]]] = [
    (1, _migrate_v0_to_v1),
    (2, _migrate_v1_to_v2),
    (3, _migrate_v2_to_v3),
    (4, _migrate_v3_to_v4),
    (5, _migrate_v4_to_v5),
    (6, _migrate_v5_to_v6),
    (7, _migrate_v6_to_v7),
    (8, _migrate_v7_to_v8),
    (9, _migrate_v8_to_v9),
    (10, _migrate_v9_to_v10),
    (11, _migrate_v10_to_v11),
    (12, _migrate_v11_to_v12),
    (13, _migrate_v12_to_v13),
    (14, _migrate_v13_to_v14),
    (15, _migrate_v14_to_v15),
    (16, _migrate_v15_to_v16),
    (17, _migrate_v16_to_v17),
]


def _run_migrations(data: dict) -> tuple[dict, bool]:
    """Apply any pending migrations in order. Returns (data, changed)."""
    current = data.get("_SCHEMA_VERSION", 0)
    changed = False
    for target_version, fn in _MIGRATIONS:
        if current < target_version:
            log.info("settings_store: migrating settings.json v%d → v%d", current, target_version)
            data = fn(data)
            current = target_version
            changed = True
    if changed:
        data["_SCHEMA_VERSION"] = current
    return data, changed


# Exporte ohne eigenen Schema-Stand (bis 1.18.17) nennen nur die Programmfassung: erste Fassung je Stand. Abgeschlossen, neuere
# Exporte bringen ihren Stand mit.
_FASSUNG_JE_SCHEMA = (((1, 4, 355), 1), ((1, 7, 237), 2), ((1, 8, 56), 3), ((1, 9, 113), 4), ((1, 9, 114), 5), ((1, 10, 108), 6),
                      ((1, 10, 112), 7), ((1, 12, 90), 8), ((1, 12, 99), 9), ((1, 17, 41), 10), ((1, 17, 136), 11),
                      ((1, 17, 176), 12), ((1, 17, 182), 13))


def schema_eines_exports(schema: str, fassung: str) -> int | None:
    """Schema-Stand einer exportierten Konfiguration; None, wenn er sich nicht feststellen lässt."""
    if schema:
        return int(schema) if schema.isascii() and schema.isdigit() else None
    teile = fassung.split(".")
    if len(teile) != 3 or not all(t.isascii() and t.isdigit() for t in teile):
        return None
    v = tuple(int(t) for t in teile)
    return max((stand for ab, stand in _FASSUNG_JE_SCHEMA if v >= ab), default=0)


def aus_export(datei: dict, stand: int | None) -> dict:
    """Einstellungen eines Exports auf den eigenen Stand bringen: dieselben Vorgaben und Migrationen wie beim Start.

    `datei` sind ALLE Einträge des Exports, auch Schlüssel, die es nicht mehr gibt: Die Migrationen brauchen sie. Zurück kommt,
    was in der Datei stand oder daraus entstanden ist. Unbekannter oder neuerer Stand: unverändert, nur ohne fremde Schlüssel."""
    import copy
    if stand is None or stand > SETTINGS_SCHEMA_VERSION:
        # Ohne Stand gilt für Fehlendes die frühere Vorgabe: Ein Export mit der neuen brächte seinen Stand mit.
        return {k: v for k, v in {**(alte_vorgaben(datei) if stand is None else {}), **datei}.items() if k in DEFAULTS}
    datei = {**copy.deepcopy(datei), "_SCHEMA_VERSION": stand}
    dazu = alte_vorgaben(datei)
    vorher = {**DEFAULTS, **dazu, **datei}
    nachher, _ = _run_migrations(copy.deepcopy(vorher))
    return {k: nachher[k] for k in DEFAULTS if k in nachher and (k in datei or k in dazu or nachher[k] != vorher[k])}


_lock = RLock()
_data: dict = {}
# Zählt jede Änderung (init/update/force_update). Für Leser im heißen Pfad, die
# ein abgeleitetes Ergebnis merken (dynamische_gruppen.mitglieder): Steht der
# Zähler, hat sich nichts geändert — ohne die Werte selbst zu vergleichen.
_revision = 0


def revision() -> int:
    return _revision


def init(env_seed: dict | None = None) -> None:
    global _data
    with _lock:
        merged = {k: v for k, v in (env_seed or {}).items() if k in DEFAULTS}
        if SETTINGS_FILE.exists():
            try:
                merged.update(json.loads(SETTINGS_FILE.read_text()))
            except Exception as exc:
                log.error("Failed to load %s: %s — trying backup", SETTINGS_FILE, exc)
                bak = SETTINGS_FILE.with_suffix(".bak")
                if bak.exists():
                    try:
                        merged.update(json.loads(bak.read_text()))
                        log.warning("Loaded settings from backup %s", bak)
                    except Exception as bak_exc:
                        log.error("Backup also unreadable: %s — using defaults", bak_exc)
        merged, migrated = _run_migrations({**DEFAULTS, **alte_vorgaben(merged), **merged})
        _data = merged
        _protokoll_stand.merken(merged)
        _hochzaehlen()
        log.info("Settings loaded (persisted file: %s, schema v%d)",
                  SETTINGS_FILE.exists(), merged.get("_SCHEMA_VERSION", 0))
        if migrated:
            _save()


def anzeige_zone():
    """Zeitzone für Stunden- und Tagesangaben in der Oberfläche (`LOG_TIMEZONE`).
    Ungültiger oder leerer Wert → UTC, nie eine Ausnahme."""
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(get("LOG_TIMEZONE") or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def ortszeit(wert, sekunden: bool = False) -> str:
    """Zeitpunkt (ISO-Text oder datetime; ohne Zonenangabe gilt UTC) → „08.12.2026 01:18“
    in der Anzeige-Zeitzone (LOG_TIMEZONE). Leer oder unlesbar → "".
    Die EINE Stelle für Zeitpunkte, die ein Betreiber liest — nie `ts.replace('T',' ')`
    mit angehängtem „UTC“ (tests/test_ortszeit_anzeige.py)."""
    from datetime import datetime as _dt, timezone as _tz
    if not wert:
        return ""
    if isinstance(wert, _dt):
        t = wert
    else:
        try:
            t = _dt.fromisoformat(str(wert).replace("Z", "+00:00"))
        except ValueError:
            return ""
    if t.tzinfo is None:
        t = t.replace(tzinfo=_tz.utc)
    return t.astimezone(anzeige_zone()).strftime("%d.%m.%Y %H:%M:%S" if sekunden else "%d.%m.%Y %H:%M")


def ortsdatum(wert) -> str:
    """„2026-12-08“ oder ISO-Zeitpunkt → „08.12.2026“; ein reines Datum bleibt das Datum
    (keine Zonenumrechnung), ein Zeitpunkt zählt in der Anzeige-Zeitzone. Unlesbar → ""."""
    t = str(wert or "")
    if len(t) == 10 and t[4] == "-" and t[7] == "-":
        return f"{t[8:10]}.{t[5:7]}.{t[0:4]}"
    return ortszeit(wert)[:10]


def get(key: str):
    # Selbst initialisierend: ohne vorheriges init() lieferten Lesezugriffe
    # STILL die Vorgabewerte statt der gespeicherten. Die Anwendung ruft init()
    # beim Start (main.py), ein Subprozess aber nicht — etwa
    # `docker exec … python3 -c "settings_store.get(…)"`.
    # `_lock` ist ein RLock, der Aufruf von init() darin also unbedenklich;
    # update() nutzt dasselbe Muster.
    with _lock:
        if not _data:
            init()
        return _data.get(key, DEFAULTS.get(key))


def get_all() -> dict:
    # Jeder deklarierte Schlüssel ist da: `get()` fällt bei einem fehlenden Schlüssel auf DEFAULTS
    # zurück, und Vorlagen (`{{ s.X | tojson }}`) brauchen dasselbe — ein fehlender Schlüssel ergibt dort
    # Undefined und einen 500 („not JSON serializable“), je nach Zustand des Speichers mal ja, mal nein.
    with _lock:
        if not _data:
            init()
        return {**DEFAULTS, **_data}


# ── Rückweg-Modus: Altnamen normalisieren ────────────────────────────────────
# Ein Ding, ein Wert. `imap` und `smtp587` sind ALTNAMEN für `graph_plus`
# ("Graph++") — Bestandsanlagen tragen sie in ihrer settings.json. Jeder
# Modus-Vergleich im Code läuft über diese eine Funktion, nie direkt gegen
# "imap"/"smtp587" (Ausnahme: rein abwärtskompatible Vergleiche, siehe
# begriffecheck).
_REINJECT_ALIASES = {"imap": "graph_plus", "smtp587": "graph_plus"}
_reinject_alias_gewarnt: set[str] = set()


def antwort_letztes_wort() -> str:
    """Wer bei Antworten gilt, wenn Verfassen-Add-in und Gateway verschieden
    entscheiden: ``"gateway"`` (Vorgabe, auch bei leerem/unbekanntem Wert) oder
    ``"addin"``. Im Zweifel das Gateway — es kennt die beantwortete Mail genau."""
    return "addin" if (get("ANTWORT_LETZTES_WORT") or "").strip() == "addin" else "gateway"


MODUS_ADDIN = "addin"


def addin_modus() -> bool:
    """Läuft das Gateway nur als Quelle für das Verfassen-Add-in?"""
    return reinject_mode() == MODUS_ADDIN


def nur_notbetrieb() -> bool:
    """Ist dieses Gateway NUR der Ausfallschutz (Betriebsrolle „Nur Notbetrieb“)?

    Ein kombinierbarer Baustein, keine eigene Betriebsart: Er gilt neben dem Rückweg-Modus und setzt den
    eingeschalteten Notbetrieb voraus (ohne ihn gäbe es nichts zu tun). Mit dem Add-in-Modus geht er nicht
    zusammen — der Notbetrieb braucht den SMTP-Listener. EINE Stelle für jede Frage „fasst dieses Gateway
    den Tenant an / verarbeitet es Post“; siehe verarbeitung.braucht_gateway und scheduler.NUR_NOTBETRIEB."""
    return bool(get("NOTBETRIEB_NUR")) and bool(get("NOTBETRIEB_AKTIV")) and not addin_modus()


def reinject_mode() -> str:
    """Kanonischer Rückweg-Modus: ``"smtp"`` | ``"graph"`` | ``"graph_plus"`` | ``"addin"``.

    ``addin``: nur Signaturen aus dem Verfassen-Add-in, kein S/MIME — es gibt
    keinen Rückweg, keinen Connector, keine Transportregeln, keinen Port 25.
    Nichts fließt durch das Gateway (``verarbeitung.braucht_gateway()``).

    Die Altnamen ``imap`` und ``smtp587`` werden auf ``graph_plus`` abgebildet
    (einmalige Warnung je Altname und Prozess). Ein leerer Wert wird zu ``smtp``
    (die Vorgabe); ein unbekannter Wert bleibt unverändert — der Dispatch in
    ``reinject.send()`` behandelt alles ausser ``graph``/``graph_plus`` als smtp.
    """
    roh = (get("REINJECT_MODE") or "smtp").strip()
    if roh in _REINJECT_ALIASES:
        if roh not in _reinject_alias_gewarnt:
            _reinject_alias_gewarnt.add(roh)
            log.warning("REINJECT_MODE=%r ist ein Altname für 'graph_plus' — "
                        "bitte in den Einstellungen auf 'graph_plus' umstellen", roh)
        return _REINJECT_ALIASES[roh]
    return roh


def graph_plus_eingang() -> str:
    """Ablageweg für Post externer Absender in Graph++: ``"imap"`` | ``"graph"``.

    Jeder andere Wert gilt als ``"imap"`` — die bisherige Zustellung bleibt der
    sichere Normalfall, ein Tippfehler schaltet nichts um."""
    return "graph" if (get("GRAPH_PLUS_EINGANG") or "").strip().lower() == "graph" else "imap"


_TRUTHY = ("1", "true", "yes", "on")


def _coerce(key: str, value):
    """Wert auf den Typ der Vorgabe bringen — nur dort, wo es gefährlich ist.

    Hintergrund: `str(False)` ist `"False"` und damit **truthy**. Käme eine
    Boolean-Einstellung je als Zeichenkette herein (Formular, API-Aufruf von
    Hand, Konfigurationsimport), wäre sie dauerhaft eingeschaltet — und zwar
    still.

    Vorbeugung, keine Fehlerbehebung — deshalb bewusst schmal gehalten:
      * bool: Zeichenketten und Zahlen werden umgesetzt
      * int:  ziffernartige Zeichenketten werden umgesetzt
      * str/list/dict/None: unverändert. Eine Zeichenkette dort zu erzwingen
        würde mehr verändern als absichern, und ein Typfehler fällt dort
        lautstark auf statt still zu wirken.
    """
    default = DEFAULTS.get(key)
    if isinstance(default, bool) and not isinstance(value, bool):
        if isinstance(value, str):
            return value.strip().lower() in _TRUTHY
        if isinstance(value, (int, float)):
            return bool(value)
        return value
    if isinstance(default, int) and not isinstance(default, bool) \
            and isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return value


# Schlüssel, die mehrere Stellen ändern: Geschrieben wird NUR über `aendern()` (lesen, ändern, schreiben
# als ein Schritt). `update()`/`force_update()` lehnen sie zur Laufzeit ab, `nur_bekannte()` (der Weg von
# `POST /settings`) nimmt sie heraus — sonst überschreibt ein ganzer, veralteter Wert (etwa aus einem
# lange offenen Browser-Tab) jede Änderung, die inzwischen anderswo geschah.
NUR_AENDERN = frozenset({"MAILBOX_CONFIG", "CA_USER_CONFIG", "ADMIN_USERS"})
_aendern_aktiv = threading.local()


# Gesperrte Schreibversuche je Aufrufer: (Zeit, Schlüssel, Faden). Läufe fangen Ausnahmen oft selbst ab
# (nur eine Warnzeile) — das Band der Oberfläche liest deshalb auch diese Liste (scheduler.abgebrochen).
_verstoesse: dict[str, tuple[float, str, str]] = {}


def verstoesse(faden: str | None = None) -> list[tuple[str, float, str]]:
    """[(Aufrufer, Zeit, Schlüssel)] — optional nur die eines Fadens."""
    return [(a, t, k) for a, (t, k, f) in sorted(_verstoesse.items()) if faden is None or f == faden]


class NurAendernFehler(ValueError):
    """Ein Schlüssel mit mehreren Schreibern wurde an `aendern()` vorbei geschrieben."""


def _nur_aendern_pruefen(patch: dict) -> None:
    if getattr(_aendern_aktiv, "ja", False):
        return
    verboten = sorted(NUR_AENDERN & set(patch))
    if verboten:
        import sys
        aufrufer = "?"
        f = sys._getframe(2)
        while f is not None and f.f_code.co_filename.endswith("settings_store.py"):
            f = f.f_back
        if f is not None:
            aufrufer = f"{Path(f.f_code.co_filename).name}:{f.f_lineno} {f.f_code.co_name}"
        log.error("settings_store: Schreibversuch an aendern() vorbei: %s (Aufrufer %s) — nichts geschrieben",
                  ", ".join(verboten), aufrufer)
        import threading as _t
        import time as _time
        _verstoesse[aufrufer] = (_time.time(), ", ".join(verboten), _t.current_thread().name)
        raise NurAendernFehler(
            f"{', '.join(verboten)}: nur über settings_store.aendern() schreibbar "
            "(mehrere Schreiber — ein ganzer Wert überschriebe fremde Änderungen)")


def uebernehmen(patch: dict) -> None:
    """Benannter Ausnahmeweg für Vorgänge, die bewusst GANZE Werte setzen (Einstellungs-Import): Schlüssel
    aus `NUR_AENDERN` gehen über `aendern()` (ersetzen unter der Sperre), alles andere über `update()`."""
    nur = {k: v for k, v in patch.items() if k in NUR_AENDERN}
    rest = {k: v for k, v in patch.items() if k not in NUR_AENDERN}
    for k, v in nur.items():
        aendern(k, lambda _alt, v=v: v, nur_bei_aenderung=False)
    if rest:
        update(rest)


def nur_bekannte(daten: dict) -> tuple[dict, list[str]]:
    """Aus einer Eingabe alles herausnehmen, was keine Einstellung ist.

    Gibt (übernommen, verworfen) zurück. ⚠️ Der Schreibweg der Oberfläche
    (`POST /settings`) benutzt DIESE Funktion, und es gibt keinen zweiten.
    Ein zweiter Weg zur selben Datei mit geringerer Strenge würde diese
    Prüfung aushebeln.

    Verworfene Schlüssel werden zurückgegeben statt still geschluckt: Ein
    Tippfehler oder eine verpasste Umbenennung sieht sonst aus wie „gespeichert,
    wirkt aber nicht".
    """
    if not isinstance(daten, dict):
        return {}, []
    uebernommen = {k: v for k, v in daten.items() if k in DEFAULTS and k not in NUR_AENDERN}
    verworfen = sorted(set(daten) - set(uebernommen))
    return uebernommen, verworfen


def update(patch: dict) -> None:
    """Update and persist settings. Only keys present in DEFAULTS are accepted."""
    _nur_aendern_pruefen(patch)
    with _lock:
        if not _data:
            init()
        _data.update({k: _coerce(k, v) for k, v in patch.items() if k in DEFAULTS})
        _hochzaehlen()
        _save()


def force_update(patch: dict) -> None:
    """Update and persist settings without DEFAULTS key guard (internal use)."""
    _nur_aendern_pruefen(patch)
    with _lock:
        _data.update(patch)
        _hochzaehlen()
        _save()


def aendern(schluessel: str, fn: Callable, nur_bei_aenderung: bool = True) -> bool:
    """Einen Wert lesen, ändern und schreiben — als EIN Schritt unter dem Sperrobjekt dieses Moduls.

    `fn` bekommt eine KOPIE des Werts und ändert sie an Ort und Stelle (Rückgabe None) oder liefert
    den neuen Wert. Ausnahme in `fn`: nichts wird geschrieben. Wer einen Wert aus `get()` liest und
    mit `update()` zurückschreibt, überschreibt jede Änderung, die ein anderer Faden dazwischen
    gemacht hat — `get()` gibt zudem die lebende Referenz zurück, der Bestand ändert sich dann schon
    vor dem Schreiben. Für Werte, die mehrere Stellen ändern (MAILBOX_CONFIG: Postfachliste,
    Abwesenheit, Self-Service, Abgleich der Adressen), ist dies der EINE Weg.

    `fn` läuft unter der Sperre: kurz halten, kein Netzaufruf, kein Warten. True, wenn geschrieben
    wurde; mit `nur_bei_aenderung` (Vorgabe) bleibt ein unveränderter Wert ungeschrieben."""
    import copy
    with _lock:
        alt = get(schluessel)
        arbeit = copy.deepcopy(alt)
        ergebnis = fn(arbeit)
        neu = arbeit if ergebnis is None else ergebnis
        if nur_bei_aenderung and neu == alt:
            return False
        _aendern_aktiv.ja = True
        try:
            update({schluessel: neu})
        finally:
            _aendern_aktiv.ja = False
        return True


def sammelschreiben(zusammenfuehren: dict[str, dict] | None = None, ersetzen: dict | None = None,
                    fluechtig: dict | None = None) -> bool:
    """Mehrere Werte in EINEM Vorgang schreiben — und nur, wenn sich etwas ändert.

    zusammenfuehren: {Schlüssel: {Eintrag: Wert}} — setzt nur die genannten Einträge in das gespeicherte Wörterbuch;
        Einträge, die ein anderer Faden inzwischen geändert hat und die hier nicht vorkommen, bleiben erhalten (kein
        „Lesen, ändern, ALLES zurückschreiben“ über eine ältere Fassung). Ist der übergebene Wert dasselbe Objekt wie
        der gespeicherte (in-place geändert), gilt er als geändert.
    ersetzen: {Schlüssel: Wert} — ersetzt den Wert, wenn er sich unterscheidet.
    fluechtig: {Schlüssel: Wert} — nur im Speicher aktualisiert (Lesestand für Oberfläche und Berichte), ohne zu
        schreiben; auf die Platte kommt er beim nächsten echten Schreibvorgang. Für Laufzeitmarken, die sich bei jedem
        Lauf ändern, ohne dass sich fachlich etwas ändert.
    Rückgabe: True, wenn geschrieben wurde."""
    _nur_aendern_pruefen({**(zusammenfuehren or {}), **(ersetzen or {}), **(fluechtig or {})})
    with _lock:
        if not _data:
            init()
        geaendert = False
        for schluessel, eintraege in (zusammenfuehren or {}).items():
            bestand = _data.get(schluessel)
            if not isinstance(bestand, dict):
                bestand, geaendert = {}, True
            for k, v in eintraege.items():
                if bestand.get(k) is v or bestand.get(k) != v:
                    bestand[k] = v
                    geaendert = True
            _data[schluessel] = bestand
        for schluessel, wert in (ersetzen or {}).items():
            if _data.get(schluessel) != wert:
                _data[schluessel] = wert
                geaendert = True
        for schluessel, wert in (fluechtig or {}).items():
            _data[schluessel] = wert
        if geaendert:
            _hochzaehlen()
            _save()
        return geaendert


def entfernen(schluessel: str) -> bool:
    """Einen gespeicherten Schlüssel samt Wert löschen (z. B. nach der Übernahme in eine eigene
    Datenbank). True, wenn er da war."""
    with _lock:
        if not _data:
            init()
        if schluessel not in _data:
            return False
        _data.pop(schluessel, None)
        _hochzaehlen()
        _save()
    return True


def _nicht_im_protokoll(schluessel: str) -> bool:
    """Laufzeitzustand gehört nicht ins Änderungsprotokoll: Niemand hat ihn eingestellt (einstellungen_register)."""
    import einstellungen_register as reg
    e = reg.REGISTER.get(schluessel)
    return schluessel.startswith("_") or schluessel in INTERNAL_KEYS or (e is not None and e.art == reg.ZUSTAND)


_KENNUNG_RE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)


def _wege_benannt(alt, neu) -> tuple:
    """CA_USER_CONFIG fürs Protokoll: der Bezugsweg mit seinem Namen statt der Kennung. Nur geänderte Einträge."""
    import ca_backends
    if not isinstance(alt, dict) or not isinstance(neu, dict):
        return alt, neu

    def benannt(e):
        return {**e, "backend": ca_backends.weg_name(e["backend"])} if isinstance(e, dict) and e.get("backend") else e
    anders = {k for k in {*alt, *neu} if alt.get(k) != neu.get(k)}
    return tuple({k: benannt(e) for k, e in d.items() if k in anders} for d in (alt, neu))


class _Protokollstand(aenderungsprotokoll.Speicherstand):
    """Nennt Postfächer mit ihrer Adresse (gespeichert sind sie unter der Kennung aus Entra, und nach der sucht niemand) und den
    Bezugsweg für Zertifikate mit seinem Namen."""

    def gespeichert(self, daten: dict) -> None:
        neu, alt = self._abbild(daten), self._stand
        self._stand = neu
        geaendert = [k for k in sorted(set(alt or {}) | set(neu)) if (alt or {}).get(k) != neu.get(k)]
        if alt is None or not geaendert:
            return
        namen: dict[str, str] = {}
        for stand in (alt, neu):
            for k, e in (json.loads(stand.get("MAILBOX_CONFIG") or "null") or {}).items():
                if "@" not in k and isinstance(e, dict) and e.get("primary"):
                    namen[k] = str(e["primary"])

        def name(kennung: str) -> str:
            # Nicht mehr aktiviert: Die Adresse kennt noch die Postfachliste aus Exchange (nur der Zwischenspeicher).
            if kennung not in namen:
                try:
                    import exo_mailboxes
                    namen[kennung] = (exo_mailboxes.eintrag_per_guid(kennung) or {}).get("primary") or kennung
                except Exception:                       # noqa: BLE001 — ein Name weniger, nie ein gescheitertes Speichern
                    namen[kennung] = kennung
            return namen[kennung]

        def lesbar(text: str | None):
            return json.loads(_KENNUNG_RE.sub(lambda m: json.dumps(name(m.group()), ensure_ascii=False)[1:-1], text or "null"))
        for k in geaendert:
            a, n = lesbar(alt.get(k)), lesbar(neu.get(k))
            if k == "CA_USER_CONFIG":
                try:
                    a, n = _wege_benannt(a, n)
                except Exception:                       # noqa: BLE001 — dann steht die Kennung da, gespeichert wird trotzdem
                    log.debug("Bezugsweg ohne Namen im Änderungsprotokoll", exc_info=True)
            aenderungsprotokoll.werte("Einstellungen", k, a, n, geheim=self._geheim(k))


_protokoll_stand = _Protokollstand(_nicht_im_protokoll, lambda k: k in SECRET_KEYS)


def _hochzaehlen() -> None:
    global _revision
    _revision += 1


# Dauer und Größe des letzten Schreibvorgangs DIESES Prozesses (für die Kachel „Einstellungsdatei“).
letzter_schreibvorgang: dict = {}


def _save() -> None:
    import time as _zeit
    _t0 = _zeit.monotonic()
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    # Write all known DEFAULTS keys; unknown keys in _data are also persisted
    to_write = {k: _data.get(k, DEFAULTS[k]) for k in DEFAULTS}
    # Also persist any extra keys that ended up in _data (forward compat)
    for k, v in _data.items():
        if k not in to_write:
            to_write[k] = v
    # Atomic write: temp → rename so a crash mid-write never corrupts settings.
    # Keep a .bak of the last known-good state for recovery.
    # EINDEUTIGE Temp-Datei je Schreibvorgang: Mehrere Prozesse (Web, Hauptprozess, ein Aufruf per
    # `docker exec`) sowie Prüfläufe in Threads schreiben dieselbe settings.json, und `_lock` gilt nur
    # innerhalb EINES Prozesses. Mit einem festen Namen (settings.tmp) benannte der erste Schreiber die
    # Datei um, während der zweite sie noch öffnen, setzen oder umbenennen wollte
    # (FileNotFoundError im Prüflauf). Jeder Schreiber hat jetzt seine eigene Datei; zuletzt
    # umbenennen gewinnt, und jede Fassung ist vollständig.
    fd, tmp_name = tempfile.mkstemp(dir=SETTINGS_FILE.parent, prefix=SETTINGS_FILE.name + ".", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            # settings.json enthält CLIENT_SECRET → 600. ZWINGEND VOR dem replace():
            # rename() übernimmt die Rechte der QUELLDATEI. mkstemp legt mit 600 an; das chmod
            # steht trotzdem hier, damit die Zusage nicht an einer Bibliotheksvorgabe hängt — und
            # auf dem offenen Deskriptor, nicht auf dem Namen (die Datei kann nicht dazwischen verschwinden).
            os.fchmod(f.fileno(), 0o600)
            f.write(json.dumps(to_write, indent=2, ensure_ascii=False))
        tmp.chmod(0o600)                  # ZWINGEND vor replace() (driftcheck prüft genau diese Form)
        if SETTINGS_FILE.exists():
            bak = SETTINGS_FILE.with_suffix(".bak")
            try:
                # KOPIE statt Umbenennen: settings.json fehlt keinen Augenblick, ein gleichzeitiger
                # Leser (init() in einem anderen Prozess) fände sonst keine Datei und fiele auf die Vorgaben.
                shutil.copyfile(SETTINGS_FILE, bak)
                bak.chmod(0o600)          # .bak enthält dieselben Secrets
            except FileNotFoundError:
                pass                      # ein anderer Schreiber war schneller; die neue Fassung kommt gleich
        tmp.replace(SETTINGS_FILE)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    letzter_schreibvorgang.update({"dauer_s": round(_zeit.monotonic() - _t0, 3), "ts": _zeit.time()})
    log.info("Settings saved to %s", SETTINGS_FILE)
    _protokoll_stand.gespeichert(to_write)
