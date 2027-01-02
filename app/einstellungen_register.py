"""Was jede Einstellung ist — und wo man sie bedient.

ZWECK
-----
Funktionalität, Bedienoberfläche, Erklärtexte und Kommentare können
auseinanderlaufen, ohne dass ein Funktionstest es bemerkt: Er prüft, ob der
Code tut, was er soll, nicht ob Beschriftung und Erklärung dasselbe meinen.
Das Register hält deshalb je Einstellung fest, was sie ist und wo man sie
bedient, sodass jedem Stück Code ein Merkmal entspricht, das man bedienen
und nachlesen kann.

Grundsatz: Jedes Stück Code hat seine Existenzberechtigung durch ein Merkmal,
das in der Oberfläche repräsentiert ist. Nichts schlummert unter der
Oberfläche.

WAS HIER STEHT
--------------
Für jede Einstellung aus `settings_store.DEFAULTS` genau eine Zeile: was sie
ist und wo man sie bedient. Daraus wird prüfbar (tests/test_einstellungen_register.py):

  * Jede Einstellung ist eingeordnet — neue fallen sofort auf.
  * Jede `OPTION` hat einen Ort, den es tatsächlich gibt.
  * Jeder `NOTNAGEL` hat eine Begründung.
  * Kein Eintrag beschreibt eine Einstellung, die es nicht mehr gibt.

DIE ARTEN
---------
`OPTION`     Ändert Verhalten, das ein Betreiber wählen können muss.
             Braucht einen Ort — eine Vorlage oder einen Endpunkt, den eine
             Vorlage ruft.

`STRUKTUR`   Sammlung, die über eine eigene Verwaltung gepflegt wird
             (Postfächer, Regeln, Vorlagenzuordnung). Ort wie bei OPTION.

`GEHEIMNIS`  Wird über einen eigenen, abgesicherten Weg gesetzt und nie
             angezeigt (siehe `settings_store.SECRET_KEYS`).

`ZUSTAND`    Merkt sich, was geschehen ist („Assistent durchlaufen",
             „Connector angelegt"). Niemand stellt das ein; es entsteht.

`NOTNAGEL`   Absichtlich nur in der Konfigurationsdatei erreichbar — für
             Fälle, die kein Betreiber im Alltag braucht. ⚠️ Braucht eine
             Begründung. Ohne sie ist es kein Notnagel, sondern ein
             Versehen, das niemand mehr einordnen kann.

`OFFEN`      Noch nicht entschieden. Diese Art ist ein Arbeitsvorrat, kein
             Dauerzustand: Der Test deckelt ihre Anzahl, sie darf nur
             sinken. Jeder Eintrag hier ist eine Einstellung, die heute
             wirkt, ohne dass jemand sie sehen oder ändern kann.
"""
from __future__ import annotations

OPTION = "option"
STRUKTUR = "struktur"
GEHEIMNIS = "geheimnis"
ZUSTAND = "zustand"
NOTNAGEL = "notnagel"
OFFEN = "offen"


class E:
    """Ein Registereintrag.

    `ort`   Vorlage (z.B. "settings_smime.html") ODER Endpunkt, den eine
            Vorlage aufruft (z.B. "/api/digicert/config").
    `grund` Pflicht bei NOTNAGEL und OFFEN.
    """

    __slots__ = ("art", "ort", "grund")

    def __init__(self, art: str, ort: str = "", grund: str = ""):
        self.art = art
        self.ort = ort
        self.grund = grund


REGISTER: dict[str, E] = {
    "ACME_HTTP_PROXY": E(art=OPTION, ort="/api/acme/http-proxy"),
    "ACME_REPLY_METHOD": E(art=OPTION, ort="/api/acme/reply-method"),
    "ADDIN_BASE_URL": E(art=OPTION, ort="setup.html"),
    "ADDIN_ENABLED": E(art=OPTION, ort="setup.html"),
    "VERFASSEN_HINWEIS_PC": E(art=OPTION, ort="setup.html"),
    "TEAMS_APP_AKTIV": E(art=OPTION, ort="setup.html"),   # Teams-App bereitgestellt → Katalog prüfen
    "ADMIN_PASSWORD_HASH": E(art=GEHEIMNIS, ort="/api/setup/change-password"),
    "AUSGESCHIEDEN": E(art=ZUSTAND),
    "ADMIN_USERS": E(art=STRUKTUR, ort="/api/admin-users"),
    "APP_POOL": E(art=GEHEIMNIS, ort="/api/setup/app-pool/add"),
    "AZURE_APP_CREATED": E(art=ZUSTAND),
    "AUTH_CERT_HINTERLEGT": E(art=ZUSTAND),
    "DG_ABGLEICH_FEHLER": E(art=ZUSTAND),
    "BOOTSTRAP_CLIENT_ID": E(art=OPTION, ort="/api/setup/bootstrap-client"),
    "BOOTSTRAP_REDIRECT_URIS": E(art=STRUKTUR, ort="/api/setup/bootstrap-client"),
    "CATALOG_PROVIDERS_DISABLED": E(art=STRUKTUR, ort="/api/cert/catalog"),
    "CA_USER_CONFIG": E(art=STRUKTUR, ort="/api/acme/account-reset"),
    "CERT_ORDER_DAYS": E(art=OPTION, ort="settings_smime.html"),
    "CERT_WARN_DAYS": E(art=OPTION, ort="settings.html"),
    "CLIENT_ID": E(art=OPTION, ort="/api/setup/bootstrap-client"),
    "CLIENT_SECRET": E(art=GEHEIMNIS, ort="/setup"),
    "CA_MAILS_ERSETZEN": E(art=OPTION, ort="settings_smime.html"),
    "CRL_CHECK": E(art=OPTION, ort="settings_smime.html"),
    "CUSTOM_POLICIES": E(art=STRUKTUR, ort="/api/settings/custom-policies"),
    "BANNER_CAMPAIGNS": E(art=STRUKTUR, ort="/api/campaigns"),
    "CUSTOM_TEMPLATE_VARS": E(art=STRUKTUR, ort="settings_signature.html"),
    "DAILY_REPORT_ENABLED": E(art=OPTION, ort="settings.html"),
    "DAILY_REPORT_TIME": E(art=OPTION, ort="settings.html"),
    "DIGICERT_API_BASE": E(art=OPTION, ort="/api/digicert/config"),
    "DIGICERT_API_KEY": E(art=GEHEIMNIS, ort="/api/digicert/config"),
    "DIGICERT_ORG_ID": E(art=OPTION, ort="/api/digicert/config"),
    "DIGICERT_PAYMENT_METHOD": E(art=OPTION, ort="/api/digicert/config"),
    "DIGICERT_VALIDITY_DAYS": E(art=OPTION, ort="/api/digicert/config"),
    "ENC_TRIGGER": E(art=OPTION, ort="settings_smime.html"),
    "EXO_CONNECTOR_CREATED": E(art=ZUSTAND),
    "EXO_PORT": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    "EXO_SMARTHOST": E(art=OPTION, ort="/api/setup/exo-connector"),
    "FALLBACK_ON_ERROR": E(art=OPTION, ort="settings_signature.html"),
    "GATEWAY_ID": E(art=ZUSTAND),
    "GATEWAY_NAME": E(art=OPTION, ort="settings.html"),
    "GRAPH_MIXED_FORK_MODE": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    "GRAPH_SMTP_FALLBACK": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    "GRAPH_PLUS_EINGANG": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    "HUB_API_KEY": E(art=GEHEIMNIS, ort="/api/hub/api-key"),
    "HUB_BASE_URL": E(art=OPTION, ort="/api/hub/config"),
    "HUB_CLAIM_TOKEN": E(art=GEHEIMNIS),
    "HUB_CUSTOMER_EMAIL": E(art=OPTION, ort="/api/hub/config"),
    "HUB_CUSTOMER_NAME": E(art=OPTION, ort="/api/hub/config"),
    "HUB_CUSTOMER_COMPANY": E(art=OPTION, ort="/api/hub/config"),
    "IMAP_ACCESS_CONFIGURED": E(art=ZUSTAND),
    "INTERNAL_GROUPS": E(art=STRUKTUR, ort="/api/settings/internal-groups"),
    "DYNAMIC_GROUPS": E(art=STRUKTUR, ort="/api/settings/internal-groups"),
    "KEYVAULT_RESOURCE_ID": E(art=OPTION, ort="/api/setup/keyvault/assign-role"),
    "KEYVAULT_URL": E(art=OPTION, ort="/api/setup/keyvault/save"),
    "KV_KEY_MODE": E(art=OPTION, ort="settings_smime.html"),
    "KV_KEY_STATUS": E(art=ZUSTAND),
    "KV_ZUGRIFF": E(art=ZUSTAND),
    "LEXWARE_FIX_FORMAT": E(art=OPTION, ort="_karte_lexware.html"),
    "LE_DOMAIN": E(art=OPTION, ort="setup.html"),
    "LE_EMAIL": E(art=OPTION, ort="setup.html"),
    "LE_AUTO_RENEW": E(art=OPTION, ort="setup.html"),
    "LE_RENEW_DAYS": E(art=OPTION, ort="setup.html"),
    # Gesetzt vom Weg, über den zuletzt ausgestellt wurde (HTTP-01 → http01,
    # DNS-01 → dns01) — die Wahl IST der Ausstell-Knopf; der Zeitplaner folgt ihr.
    "LE_METHODE": E(art=ZUSTAND),
    "DNS01_PROVIDER": E(art=OPTION, ort="setup.html"),
    "DNS01_WARTEN_S": E(art=OPTION, ort="setup.html"),
    # Entstehen bei „Azure DNS einrichten“ und der Erneuerung im Tageslauf (azure_dns_app.py).
    "AZURE_DNS_APP_OBJEKT_ID": E(art=ZUSTAND),
    "AZURE_DNS_APP_KEY_ID": E(art=ZUSTAND),
    "AZURE_DNS_APP_KEY_ALT": E(art=ZUSTAND),
    "AZURE_DNS_APP_LAUF": E(art=ZUSTAND),
    "LICENSE_KEY": E(art=GEHEIMNIS),
    "LOG_LEVEL": E(art=OPTION, ort="betrieb.html"),
    "LOG_DEBUG_BIS": E(art=ZUSTAND),
    "LOG_RETENTION_DAYS": E(art=OPTION, ort="betrieb.html"),
    "NACHWEIS_RETENTION_DAYS": E(art=OPTION, ort="betrieb.html"),
    "KRYPTO_LOG_RETENTION_DAYS": E(art=OPTION, ort="betrieb.html"),
    "AENDERUNGEN_RETENTION_DAYS": E(art=OPTION, ort="betrieb.html"),
    "LOG_TIMEZONE": E(art=OPTION, ort="betrieb.html"),
    "LOOP_HEADER": E(art=NOTNAGEL, grund="Name der Kopfzeile gegen Mailschleifen. Einstellungen → Signatur zeigt ihn nur an: "
                                         "Ein anderer Name wirkt erst, wenn alle Transportregeln angeglichen sind."),
    "MAILBOX_CONFIG": E(art=STRUKTUR, ort="/api/addin/signature"),
    "MAINTENANCE_MODE": E(art=OPTION, ort="/api/maintenance/mode"),
    "NODIGSIG_TRIGGER": E(art=OPTION, ort="settings_smime.html"),
    "NOSIG_TRIGGER": E(art=OPTION, ort="settings_signature.html"),
    "NOSIG_BEHAELT": E(art=OPTION, ort="settings_signature.html"),
    "KETTE_BEHAELT": E(art=OPTION, ort="settings_signature.html"),
    "INTERN_BEHAELT": E(art=OPTION, ort="settings_signature.html"),
    "NOGW_ERLAUBT": E(
        art=NOTNAGEL,
        grund="Admin-Schalter für das Betreff-Kürzel #nogw (Mail geht unberührt durch). Ab Werk an; "
              "ausschalten betrifft nur Betreiber, die das Kürzel nicht dulden wollen. Bewusst nicht "
              "in der Oberfläche, damit das Kürzel Nutzern nicht beworben wird; beschrieben in "
              "docs/betrieb.md (Abschnitt „Mail unberührt durchreichen“)."),
    "ANTWORT_LETZTES_WORT": E(art=OPTION, ort="settings_signature.html"),
    "NOTIFICATIONS_ENABLED": E(art=OPTION, ort="settings.html"),
    "NOTIFICATION_DG_ACCEPT_EXTERNAL": E(art=OPTION, ort="/api/setup/notification-dg"),
    "NOTIFICATION_DG_EMAIL": E(art=ZUSTAND),
    "NOTIFICATION_DG_EXTERN_ENTSCHIEDEN": E(art=ZUSTAND),
    "NOTIFICATION_MAILBOX": E(art=OPTION, ort="settings.html"),
    "IT_KONTAKT": E(art=OPTION, ort="settings.html"),
    "NOTIFICATION_RECIPIENTS": E(art=STRUKTUR, ort="/api/setup/notification-dg"),
    "NOTIFY_CERT_RENEWAL": E(art=OPTION, ort="settings.html"),
    "NOTIFY_RENEWAL_NOTICE": E(art=OPTION, ort="settings.html"),
    "NOTIFY_CERT_WAITING": E(art=OPTION, ort="settings.html"),
    "NOTIFY_LE_EVENTS": E(art=OPTION, ort="settings.html"),
    "NOTIFY_ADDINS": E(art=OPTION, ort="settings.html"),
    "MAIL_LOGO_ADMIN": E(art=OPTION, ort="settings.html"),
    "NOTIFY_LOCAL_ADMIN_LOGIN": E(art=OPTION, ort="settings.html"),
    "NOTIFY_SMIME_EXPIRY": E(art=OPTION, ort="settings.html"),
    "NOTIFY_STARTUP": E(art=OPTION, ort="settings.html"),
    "NOTIFY_USER_CERT": E(art=OPTION, ort="settings.html"),
    "PORTAL_BRAND_NAME": E(art=OPTION, ort="settings_smime.html"),
    "PUBLIC_HOSTNAME": E(art=OPTION, ort="/api/setup/exo-connector"),
    "RELAY_PASSWORD": E(art=GEHEIMNIS),
    "RELAY_TARGETS": E(art=STRUKTUR, ort="/api/relay/ziel"),
    "RELAY_TARGET_PW": E(art=GEHEIMNIS),
    "DOMAIN_ROUTES": E(art=STRUKTUR, ort="/api/relay/route"),
    "TENANT_ROUTES": E(art=STRUKTUR, ort="/api/relay/tenant-route"),
    "COEX_CONFIG": E(art=STRUKTUR, ort="/api/relay/coex"),
    "PER_RECIPIENT_ROUTING": E(art=OPTION, ort="exchange_lokal.html"),
    "EXTERN_ROUTE": E(art=STRUKTUR, ort="/api/relay/extern-route"),
    "DIREKT_ENABLED": E(art=OPTION, ort="/api/direkt/einstellungen"),
    "DIREKT_MODUS": E(art=OPTION, ort="/api/direkt/einstellungen"),
    "DIREKT_HELO": E(art=OPTION, ort="/api/direkt/einstellungen"),
    "DIREKT_SMARTHOST": E(art=OPTION, ort="/api/direkt/einstellungen"),
    "DIREKT_SMARTHOST_PORT": E(art=OPTION, ort="/api/direkt/einstellungen"),
    "DIREKT_SMARTHOST_USER": E(art=OPTION, ort="/api/direkt/einstellungen"),
    "DIREKT_SMARTHOST_PW": E(art=GEHEIMNIS),
    "DIREKT_AUSSEN_IP": E(art=OPTION, ort="/api/direkt/einstellungen"),
    "DIREKTVERSAND_PROBE_POSTFACH": E(art=OPTION, ort="settings_routing.html"),
    "DIREKTVERSAND_PROBE_EXTERN": E(art=OPTION, ort="settings_routing.html"),
    "DMARC_POSTFACH": E(art=OPTION, ort="dmarc.html"),
    "NOTIFY_DMARC": E(art=OPTION, ort="settings.html"),
    "NOTIFY_AUTO_UPDATE": E(art=OPTION, ort="settings.html"),
    "EINRICHTUNG_TEILEN": E(art=OPTION, ort="/api/hub/einrichtung"),   # Einrichtungsdaten zum Hub, nur mit Einwilligung
    "DKIM_DOMAINS": E(art=STRUKTUR, ort="/api/direkt/dkim"),
    "DKIM_WECHSEL": E(art=ZUSTAND),
    "DKIM_ALT": E(art=ZUSTAND),
    "OOO_ENABLED": E(art=OPTION, ort="abwesenheit.html"),  # zentrale Abwesenheitsnotiz
    "UPDATE_BACKUP": E(art=OPTION, ort="_betrieb_aktualisierung.html"),
    "UPDATE_PRUEFUNG": E(art=OPTION, ort="_betrieb_aktualisierung.html"),  # täglich nach neuer Fassung sehen
    "AUTO_UPDATE_GATEWAY": E(art=OPTION, ort="_betrieb_aktualisierung.html"),  # automatisch aktualisieren: Gateway
    "AUTO_UPDATE_OS": E(art=OPTION, ort="_betrieb_aktualisierung.html"),       # automatisch aktualisieren: Betriebssystem
    "AUTO_UPDATE_BEGINN": E(art=OPTION, ort="_betrieb_aktualisierung.html"),
    "AUTO_UPDATE_DAUER_MIN": E(art=OPTION, ort="_betrieb_aktualisierung.html"),
    "UPDATE_SELBST_BAUEN": E(art=OPTION, ort="_betrieb_aktualisierung.html"),
    "UPDATE_QUELLE": E(art=OPTION, ort="_betrieb_aktualisierung.html"),
    "UPDATE_CHANNEL": E(art=OPTION, ort="_betrieb_aktualisierung.html"),  # Update-Kanal release (Stabil) | main (Beta)
    "ABWESENHEIT_AKTIV": E(art=OPTION, ort="setup.html"),  # Funktion Abwesenheiten (Menü/Spalte/Abgleich)
    "NOTBETRIEB_AKTIV": E(art=OPTION, ort="setup.html"),   # Notbetrieb: Schatten-Abgleich
    "NOTBETRIEB_NUR": E(art=OPTION, ort="setup.html"),     # Betriebsrolle „Nur Notbetrieb“ (kein Tenant-Zugriff außer Abgleich)
    "NOTBETRIEB_AUSGERUFEN": E(art=OPTION, ort="notbetrieb.html"),  # Notfall ausgerufen
    "NOTBETRIEB_PROBEGRUPPE": E(art=STRUKTUR, ort="notbetrieb.html"),  # Inhalte vor dem Notfall
    "NOTBETRIEB_LESEN_ALLE": E(art=OPTION, ort="notbetrieb.html"),  # Kopie im Normalbetrieb für alle lesbar
    "NOTBETRIEB_SENDEN_ALLE": E(art=OPTION, ort="notbetrieb.html"),  # … und senden über Exchange
    "NOTBETRIEB_ZWEITFAKTOR": E(art=OPTION, ort="notbetrieb.html"),  # zweiter Faktor Pflicht
    "NOTBETRIEB_ZWEITFAKTOR_NOTFALL_OHNE": E(art=OPTION, ort="notbetrieb.html"),
    "NOTBETRIEB_EINGANG_GREYLIST": E(art=OPTION, ort="notbetrieb.html"),   # Notfall-Eingang
    "NOTBETRIEB_EINGANG_MAX_EMPF": E(art=OPTION, ort="notbetrieb.html"),
    "NOTBETRIEB_EINGANG_MAX_MB": E(art=OPTION, ort="notbetrieb.html"),
    "NOTBETRIEB_EINGANG_JE_STUNDE": E(art=OPTION, ort="notbetrieb.html"),
    "NOTBETRIEB_ONPREM_ZIEL": E(art=OPTION, ort="notbetrieb.html"),   # Ziel für On-Prem-Postfächer
    "NOTBETRIEB_FENSTER": E(art=OPTION, ort="notbetrieb.html"),   # Vorgabe-Fenster
    "NOTBETRIEB_REGELN": E(art=STRUKTUR, ort="notbetrieb.html"),  # Fenster je Gruppe/Postfach
    "NOTBETRIEB_UMFANG": E(art=OPTION, ort="notbetrieb.html"),       # alle | aktivierte Postfächer
    "NOTBETRIEB_LDAP_SERVER": E(art=OPTION, ort="notbetrieb.html"),  # Anmeldung: Domänencontroller
    "NOTBETRIEB_LDAP_BASIS": E(art=OPTION, ort="notbetrieb.html"),   # Anmeldung: Basis-DN
    "NOTBETRIEB_LDAP_CA": E(art=OPTION, ort="notbetrieb.html"),      # Anmeldung: CA des DC (PEM)
    "NOTBETRIEB_LDAP_DOMAENEN": E(art=OPTION, ort="notbetrieb.html"),  # Anmeldung: weitere Domänennamen
    "OOO_CALENDAR_READ": E(art=OPTION, ort="abwesenheit.html"),   # Hauptschalter Kalender lesen
    "OOO_CALENDAR_AUTO": E(art=OPTION, ort="abwesenheit.html"),   # OOO aus Kalender
    "OOO_CALENDAR_MIN_HOURS": E(art=OPTION, ort="abwesenheit.html"),
    "OOO_CALENDAR_REFRESH_HOURS": E(art=OPTION, ort="abwesenheit.html"),  # Kalender-Cache-Refresh
    "OOO_APPEND_SIGNATURE": E(art=OPTION, ort="abwesenheit.html"),  # Signatur unter OOF
    "OOO_APPEND_BANNER": E(art=OPTION, ort="abwesenheit.html"),     # Banner unter OOF
    "OOO_APPEND_DISCLAIMER": E(art=OPTION, ort="abwesenheit.html"), # Disclaimer unter OOF
    "OOO_ANNOUNCE_MODE": E(art=OPTION, ort="abwesenheit.html"),   # Ankündigung: Umfang-Modus
    "OOO_ANNOUNCE_X": E(art=OPTION, ort="abwesenheit.html"),      # Ankündigung: Zahl
    "OOO_ANNOUNCE_PRIVAT": E(art=OPTION, ort="abwesenheit.html"), # Ankündigung: privat mitzählen
    "OOO_ANNOUNCE_EXTERN": E(art=OPTION, ort="abwesenheit.html"), # Ankündigung: auch extern
    "SELF_SERVICE_ENABLED": E(art=OPTION, ort="mailboxes.html"),  # Nutzer-Self-Service (/self)
    "SELF_DATENSCHUTZ_URL": E(art=OPTION, ort="_app_paket_links.html"),  # Teams-Paket: privacyUrl
    "SELF_NUTZUNGSBEDINGUNGEN_URL": E(art=OPTION, ort="_app_paket_links.html"),  # Teams-Paket: termsOfUseUrl
    "SELF_TEMPLATE_GROUPS": E(art=STRUKTUR, ort="mailboxes.html"),  # Gruppen mit Vorlagenwahl im Self-Service
    "SELF_TEMPLATE_KATEGORIEN": E(art=OPTION, ort="mailboxes.html"),  # wählbare Kategorien (sig/min/oof)
    "GROUP_VARS": E(art=STRUKTUR, ort="/api/settings/internal-groups/save"),  # Custom-Vars je Gruppe
    "ONPREM_MAILUSERS": E(art=ZUSTAND),      # via Get-MailUser abgeglichen, nicht von Hand
    "ONPREM_MAILUSERS_TS": E(art=ZUSTAND),   # Zeitpunkt des letzten Abgleichs
    "HYBRID_POSTFAECHER": E(art=OPTION, ort="settings_routing.html"),  # Hybrid-Nutzer in die Postfachliste
    "EWS_ORGANISATIONEN": E(art=STRUKTUR, ort="/api/ews-organisation"),       # weitere Exchange-Organisationen
    "EWS_ORGANISATION_GEHEIMNISSE": E(art=GEHEIMNIS, ort="/api/ews-organisation"),
    "EWS_ORGANISATION_NACHWEIS": E(art=ZUSTAND),
    "EWS_ORGANISATION_ZAEHLER": E(art=ZUSTAND),
    "EWS_ONPREM_NAME": E(art=OPTION, ort="exchange_lokal.html"),       # Name der Organisation
    "ORGANISATION_DOMAENEN": E(art=OPTION, ort="_karte_firmen.html"),  # Mail-Domänen der Firma
    "ORGANISATION_ANDERE": E(art=OPTION, ort="_karte_firmen.html"),    # Post an die anderen Firmen: intern | extern
    "EWS_ONPREM_URL": E(art=OPTION, ort="exchange_lokal.html"),        # EWS der lokalen Exchange
    "EWS_ONPREM_KONTO": E(art=OPTION, ort="exchange_lokal.html"),      # Dienstkonto (NTLM)
    "EWS_ONPREM_KENNWORT": E(art=GEHEIMNIS, ort="exchange_lokal.html"),  # Kennwort des Dienstkontos
    "EWS_ONPREM_VERBINDEN": E(art=OPTION, ort="exchange_lokal.html"),  # IP für Split-DNS
    "EWS_ONPREM_CA": E(art=OPTION, ort="exchange_lokal.html"),         # eigene CA (PEM) für TLS
    "EWS_LDAP_SERVER": E(art=OPTION, ort="exchange_lokal.html"),       # DC für LDAPS (ews_bereich)
    "EWS_LDAP_BASIS": E(art=OPTION, ort="exchange_lokal.html"),        # Basis-DN der Suche
    "EWS_BEREICH_OU": E(art=OPTION, ort="exchange_lokal.html"),        # Ablage für Konto und Gruppe
    "EWS_BEREICH_GRUPPE": E(art=OPTION, ort="exchange_lokal.html"),    # Name der Gruppe
    "EWS_BEREICH_AUTO": E(art=OPTION, ort="exchange_lokal.html"),      # Mitglieder automatisch pflegen
    # Ausstehendes Dienstkonto: entsteht bei „AD-Teil einrichten“, wird bei
    # „Prüfen“ übernommen oder per „Ausstehendes Konto verwerfen“ gelöscht.
    "EWS_BEREICH_NEU_KONTO": E(art=ZUSTAND),
    "EWS_BEREICH_NEU_KENNWORT": E(art=GEHEIMNIS, ort="/api/ews-bereich/einrichten"),
    "BAUSTEIN_SIG_ADDIN": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_SIG_GATEWAY": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_INTERN_ADDIN": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_INTERN_GATEWAY": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_BANNER_ADDIN": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_BANNER_GATEWAY": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_SIG_WIEDER_EINFUEGEN": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_BANNER_WIEDER_EINFUEGEN": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_DISCLAIMER_WIEDER_EINFUEGEN": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_DISCLAIMER_ADDIN": E(art=OPTION, ort="settings_signature.html"),
    "BAUSTEIN_DISCLAIMER_GATEWAY": E(art=OPTION, ort="settings_signature.html"),
    "SMIME_OPT_AKTIV": E(art=OPTION, ort="settings_smime.html"),         # S/MIME-Optionen für Nutzer (smime_optionen.py)
    "SMIME_OPT_SIGNIEREN": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_OPT_SIGNIEREN_AENDERN": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_OPT_HINWEIS": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_OPT_HINWEIS_AENDERN": E(art=OPTION, ort="settings_smime.html"),
    "SENDEN_PRUEFUNG_AKTIV": E(art=OPTION, ort="settings_signature.html"),   # Add-in Senden: Signatur-Schlussprüfung
    "OWA_SIGNATUR_LOKAL": E(art=OPTION, ort="exchange_lokal.html"),    # Signatur in OWA lokal (Hybrid)
    "RELAY_USER": E(
        art=NOTNAGEL,
        grund="Benutzername für einen vorgeschalteten Relay, der eine Anmeldung "
              "verlangt. Der Regelfall braucht das nicht — Exchange erkennt das "
              "Gateway am TLS-Zertifikat des Connectors. Bewusst nicht in der "
              "Oberfläche: ein weiteres Kennwortfeld schafft für diesen seltenen "
              "Fall mehr Angriffsfläche als Nutzen. Der Abschnitt SMTP-Smarthost "
              "unter Mailfluss nennt den Weg, damit er nicht unbemerkt bleibt."),
    "REINJECT_MODE": E(art=OPTION, ort="setup.html"),
    "RELAY_TENANT_STRENG": E(art=OPTION, ort="_mailfluss_eingang.html"),
    "WEBUI_HINTER_TLS_PROXY": E(art=OPTION, ort="betrieb.html"),
    "SMTP_PROXY_QUELLEN": E(art=OPTION, ort="_mailfluss_eingang.html"),
    "WEBUI_VERTRAUTE_PROXYS": E(art=OPTION, ort="betrieb.html"),
    "SMTP_ARBEITER": E(art=OPTION, ort="_mailfluss_eingang.html"),
    "SMTP_MAX_EMPFAENGER": E(art=OPTION, ort="_mailfluss_eingang.html"),
    "SMTP_MAX_VERBINDUNGEN": E(art=OPTION, ort="_mailfluss_eingang.html"),
    "SMTP_MAX_JE_ADRESSE": E(art=OPTION, ort="_mailfluss_eingang.html"),
    "HOSTS_EINTRAEGE": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    "EXO_ERKENNUNG": E(art=OPTION, ort="_mailfluss_eingang.html"),
    "RELAY_TENANT_CHECK": E(
        art=NOTNAGEL,
        grund="Sicherheits-Gate: Post aus dem EXO-IP-Raum (den sich alle "
              "M365-Tenants teilen) muss aus dem eigenen Tenant stammen "
              "(X-MS-Exchange-CrossTenant-Id == TENANT_ID). Vorgabe an; nur in "
              "der Konfigurationsdatei abschaltbar, etwa für ein bewusst "
              "mehrmandantiges Relay."),
    "SECURE_PORTAL_BASE_URL": E(art=OPTION, ort="settings_smime.html"),
    "SECURE_PORTAL_ENABLED": E(art=OPTION, ort="settings_smime.html"),
    "SECURE_PORTAL_OTP": E(art=OPTION, ort="settings_smime.html"),
    "ENC_INTERN_NORMAL": E(art=OPTION, ort="settings_smime.html"),
    "SECURE_PORTAL_RETENTION_DAYS": E(art=OPTION, ort="settings_smime.html"),
    "SENT_ITEMS_UPDATE": E(art=OPTION, ort="settings_signature.html"),
    "SETUP_COMPLETE": E(art=ZUSTAND),
    "SIGN_INTERNAL_ONLY_MAIL": E(art=OPTION, ort="settings_signature.html"),
    "INTERN_VOR_ANTWORT": E(art=OPTION, ort="settings_signature.html"),
    # Festschreiben je Ebene (policies.py) — Signatur → Erweitert.
    "RICHTLINIE_STANDARD_FEST": E(art=OPTION, ort="settings_signature.html"),
    "RICHTLINIE_GRUPPE_FEST": E(art=OPTION, ort="settings_signature.html"),
    # Ruhende Postfach-Wahlen nach der Richtlinien-Umstellung (v1.12.99); Aufgabe „richtlinien-ruhend“.
    "RICHTLINIE_RUHT_SEIT_UMSTELLUNG": E(art=ZUSTAND),
    "SIG_IMAGE_MODE": E(art=OPTION, ort="settings_signature.html"),
    # Bypass-Wächter: vom Wizard/Heartbeat gesetzt, kein direktes Bedienfeld.
    "WATCHDOG_ENABLED": E(art=ZUSTAND),
    "WATCHDOG_KIND": E(art=OPTION, ort="/api/watchdog/config"),
    "WATCHDOG_TOKEN_HASH": E(art=GEHEIMNIS),
    "WATCHDOG_SP_OBJECT_ID": E(art=ZUSTAND),
    "WATCHDOG_RULE_SPLIT": E(art=ZUSTAND),
    "APP_ACCESS_POLICY_ENABLED": E(art=OPTION, ort="/api/setup/app-bereich"),
    "EXO_RULE_SIG": E(art=ZUSTAND),
    "EXO_RULE_SMIME": E(art=ZUSTAND),
    "SKIP_DUPLICATE_SIG": E(art=OPTION, ort="settings_signature.html"),
    "SKIP_SIG_IN_THREAD": E(art=OPTION, ort="settings_signature.html"),
    "STRIP_SUBJECT_TAGS": E(art=OPTION, ort="settings_smime.html"),
    "WELCOME_DISMISSED": E(art=ZUSTAND),
    "SMIME_AUTO_ENROLL": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_AUTO_ENROLL_CA": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_SCHLUESSELTYP": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_AUTO_ENROLL_TERMS_AT": E(art=ZUSTAND),
    "SMIME_AUTO_ENROLL_EINWILLIGUNG_AT": E(art=ZUSTAND),
    "SMIME_AUTO_RULES": E(art=STRUKTUR, ort="settings_smime.html"),
    "SMIME_ENABLED": E(art=OPTION, ort="setup.html"),
    "SMIME_HARVEST_RCPT": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_KEY_ENCRYPT": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_KEY_PASSWORD": E(art=GEHEIMNIS, ort="/api/smime/key-password"),
    "SMIME_RULES_CREATED": E(art=ZUSTAND),
    "SMIME_SIGNING_ENABLED": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_STRIP_INBOUND": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_TAG_ENCRYPTED": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_TAG_ENCRYPTED_ENABLED": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_TAG_POSITION": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_TAG_SIGNED": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_TAG_SIGNED_ENABLED": E(art=OPTION, ort="settings_smime.html"),
    "SMIME_TAG_UNBESTAETIGT": E(art=OPTION, ort="settings_smime.html"),
    "SMTP_RELAY_ENABLED": E(art=OPTION, ort="setup.html"),
    "SUBMISSION_ENABLED": E(art=OPTION, ort="relay.html"),
    "IDENT_DELIVER_VIA_GRAPH": E(art=OPTION, ort="_karte_sende_identitaeten.html"),
    "GRUPPEN_VIA_GRAPH": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    # Wird nicht über ein Formular gespeichert, sondern serverseitig beim Anlegen
    # einer Sende-Identität als Vorauswahl gemerkt — deshalb der Endpunkt als Ort.
    "RELAY_IDENT_DEFAULT_DOMAIN": E(art=OPTION, ort="/api/relay/identitaet"),
    # Beide werden nicht einzeln gespeichert, sondern gemeinsam beim Starten
    # des Lernmodus — deshalb der Endpunkt als Ort, nicht die Vorlage.
    "SMTP_RELAY_EXTERN_VORGABE": E(art=OPTION, ort="/api/relay/lernmodus"),
    "SMTP_RELAY_LERN_BIS": E(art=ZUSTAND),
    "SMTP_RELAY_LERN_NETZE": E(art=STRUKTUR, ort="/api/relay/lernmodus"),
    "SMTP_SOURCE_ACL_ENABLED": E(art=OPTION, ort="_mailfluss_eingang.html"),
    "SMTP_SUBMIT_CLIENT_ID": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    "SMTP_SUBMIT_CLIENT_SECRET": E(art=GEHEIMNIS),
    "SMTP_SUBMIT_HOST": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    "SMTP_SUBMIT_PASSWORD": E(art=GEHEIMNIS),
    "SMTP_SUBMIT_PORT": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    "SMTP_SUBMIT_USER": E(art=OPTION, ort="_mailfluss_zustellwege.html"),
    "SSO_SESSION_SECRET": E(art=GEHEIMNIS),
    "STRIP_CLIENT_SIGS_MOBILE": E(art=OPTION, ort="settings_signature.html"),
    "TEMPLATE_POLICIES": E(art=STRUKTUR, ort="mailboxes.html"),
    "TENANT_DOMAIN": E(art=OPTION, ort="/api/setup/exo-connector"),
    "TENANT_ID": E(art=OPTION, ort="/api/license/hub/{aktion}"),
    "TRUST_WERK_ENTFERNT": E(art=STRUKTUR, ort="/api/smime/aussteller"),
    "TRUSTED_ISSUERS": E(art=STRUKTUR, ort="/api/smime/wartend/{fingerabdruck}/freigeben"),
    "TRUST_AUTO_KNOWN": E(art=OPTION, ort="settings_smime.html"),
    "TRUST_MS_ROOTS": E(art=OPTION, ort="settings_smime.html"),
    "TRUST_UNKNOWN_MODE": E(art=OPTION, ort="settings_smime.html"),
    "USER_BOOKINGS": E(art=ZUSTAND),
    "USER_OVERRIDES": E(art=STRUKTUR, ort="settings_signature.html"),
    "USER_WEBSITES": E(art=STRUKTUR, ort="settings_signature.html"),
    "WEBSITE_URL": E(art=OPTION, ort="settings_signature.html"),
}


def _dns01_katalog_felder() -> dict[str, E]:
    """Zugangsdaten der DNS-Provider (DNS-01): die Felder kommen aus dem Katalog
    `dns_provider`, die Einrichtung rendert sie aus derselben Liste und speichert
    sie über POST /settings. Als Ort steht deshalb der Schreibweg; dass jedes
    Katalogfeld in setup.html erscheint und gespeichert wird, prüft
    tests/test_dns01_gateway.py (das Muster `SCHLÜSSEL:` gibt es hier nicht)."""
    import settings_store
    return {k: E(art=GEHEIMNIS) if k in settings_store.DNS01_GEHEIM else E(art=OPTION, ort="/settings")
            for k in settings_store.DEFAULTS
            if k.startswith("DNS01_") and k not in ("DNS01_PROVIDER", "DNS01_WARTEN_S")}


REGISTER.update(_dns01_katalog_felder())


# Je OPTION die id ihres Felds: Weicht sie vom Standard ab, markiert der gemeinsame Schalter (_erweitert_schalter.html) das
# Feld und nennt den Standard. Jede OPTION steht hier oder in OHNE_STANDARD (tests/test_einstellungen_register.py).
# Statt einer id: "name=…" für eine Gruppe von Auswahlknöpfen; ein dict {Teil: id}, wenn der Wert mehrere Felder hat
# (bei einem dict-Wert der Schlüssel, bei einer Liste das Element, dessen Kästchen es ist).
FELD: dict[str, str | dict[str, str]] = {
    # Allgemein
    "NOTIFICATIONS_ENABLED": "notif-enabled", "DAILY_REPORT_ENABLED": "daily-report-enabled", "DAILY_REPORT_TIME": "daily-report-time",
    "NOTIFICATION_DG_ACCEPT_EXTERNAL": "notif-dg-external", "NOTIFY_STARTUP": "notify-startup", "NOTIFY_SMIME_EXPIRY": "notify-smime",
    "NOTIFY_CERT_RENEWAL": "notify-smime", "NOTIFY_RENEWAL_NOTICE": "notify-smime", "NOTIFY_LE_EVENTS": "notify-le-events", "NOTIFY_ADDINS": "notify-addins", "MAIL_LOGO_ADMIN": "mail-logo-admin",
    "NOTIFY_CERT_WAITING": "notify-cert-waiting", "NOTIFY_DMARC": "notify-dmarc", "NOTIFY_AUTO_UPDATE": "notify-auto-update", "EINRICHTUNG_TEILEN": "einrichtung-teilen", "NOTIFY_LOCAL_ADMIN_LOGIN": "notify-local-admin-login",
    "NOTIFY_USER_CERT": "notify-user-cert", "CERT_WARN_DAYS": "cert-warn-days",
    # Mailfluss (Zustellwege stehen nur im jeweiligen Rückweg auf der Seite, _mailfluss_zustellwege.html)
    "SMTP_SOURCE_ACL_ENABLED": "acl-enabled", "RELAY_TENANT_STRENG": "tenant-streng", "EXO_ERKENNUNG": "exo-erkennung",
    "SMTP_PROXY_QUELLEN": "proxy-quellen", "SMTP_ARBEITER": "smtp-arbeiter", "SMTP_MAX_EMPFAENGER": "grenze-empfaenger",
    "SMTP_MAX_VERBINDUNGEN": "grenze-verbindungen", "SMTP_MAX_JE_ADRESSE": "grenze-adresse", "HOSTS_EINTRAEGE": "hosts-text",
    "EXO_PORT": "exo-port", "GRUPPEN_VIA_GRAPH": "gruppen-graph", "GRAPH_MIXED_FORK_MODE": "mixed-fork-select",
    "GRAPH_SMTP_FALLBACK": "graph-smtp-fallback", "GRAPH_PLUS_EINGANG": "graph-plus-eingang-select",
    "SMTP_SUBMIT_HOST": "smtp-submit-host", "SMTP_SUBMIT_PORT": "smtp-submit-port", "SMTP_SUBMIT_CLIENT_ID": "smtp-submit-clientid",
    "SMTP_SUBMIT_USER": "smtp-submit-user", "HYBRID_POSTFAECHER": "hybrid-postfaecher", "IDENT_DELIVER_VIA_GRAPH": "ident-graph",
    "DIREKT_ENABLED": "direkt-aktiv", "DIREKT_MODUS": "direkt-modus", "DIREKT_SMARTHOST_PORT": "direkt-sh-port", "DIREKT_HELO": "direkt-helo",
    "DIREKT_AUSSEN_IP": "direkt-ip", "DIREKTVERSAND_PROBE_POSTFACH": "probe-postfach", "DIREKTVERSAND_PROBE_EXTERN": "probe-extern",
    # Exchange vor Ort
    "EWS_ONPREM_VERBINDEN": "ews-verbinden", "EWS_ONPREM_CA": "ews-ca", "EWS_LDAP_BASIS": "ews-ldap-basis", "EWS_BEREICH_OU": "ews-bereich-ou",
    "EWS_BEREICH_AUTO": "ews-bereich-auto", "OWA_SIGNATUR_LOKAL": "owa-signatur-lokal", "PER_RECIPIENT_ROUTING": "per-recipient",
    # Betrieb und Verbindung
    "HUB_BASE_URL": "hub-base-select", "UPDATE_CHANNEL": "upd-channel", "UPDATE_PRUEFUNG": "upd-pruefung", "AUTO_UPDATE_GATEWAY": "auto-upd-gateway", "AUTO_UPDATE_OS": "auto-upd-os",
    "AUTO_UPDATE_BEGINN": "auto-upd-beginn", "AUTO_UPDATE_DAUER_MIN": "auto-upd-dauer", "UPDATE_BACKUP": "upd-backup", "UPDATE_SELBST_BAUEN": "upd-selbst", "UPDATE_QUELLE": "upd-quelle", "LOG_LEVEL": "log-level",
    "LOG_TIMEZONE": "log-timezone", "LOG_RETENTION_DAYS": "log-retention", "NACHWEIS_RETENTION_DAYS": "nachweis-retention", "KRYPTO_LOG_RETENTION_DAYS": "krypto-retention",
    "AENDERUNGEN_RETENTION_DAYS": "aenderungen-retention", "WEBUI_HINTER_TLS_PROXY": "hinter-tls-proxy",
    "WEBUI_VERTRAUTE_PROXYS": "vertraute-proxys-feld", "LE_AUTO_RENEW": "le-auto-renew", "LE_RENEW_DAYS": "le-renew-days",
    "DNS01_WARTEN_S": "DNS01_WARTEN_S", "VERFASSEN_HINWEIS_PC": "verfassen-hinweis-pc",
    # Signatur
    "ANTWORT_LETZTES_WORT": "antwort-letztes-wort", "FALLBACK_ON_ERROR": "fallback", "INTERN_BEHAELT": "intern-behaelt",
    "INTERN_VOR_ANTWORT": "intern-vor-antwort", "KETTE_BEHAELT": "kette-behaelt",
    "NOSIG_BEHAELT": "nosig-behaelt", "NOSIG_TRIGGER": "nosig-trigger", "RICHTLINIE_GRUPPE_FEST": "richtlinie-gruppe-fest",
    "RICHTLINIE_STANDARD_FEST": "richtlinie-standard-fest", "SENDEN_PRUEFUNG_AKTIV": "senden-pruefung", "SENT_ITEMS_UPDATE": "sent-items",
    "SIGN_INTERNAL_ONLY_MAIL": "sign-internal-only", "SIG_IMAGE_MODE": "sig-image-mode", "SKIP_DUPLICATE_SIG": "skip-duplicate-sig",
    "SKIP_SIG_IN_THREAD": "skip-sig-in-thread", "STRIP_CLIENT_SIGS_MOBILE": "strip-client-sigs-mobile",
    "LEXWARE_FIX_FORMAT": "lexware-fix-toggle", "ORGANISATION_ANDERE": "firma-andere",
    "BAUSTEIN_SIG_ADDIN": "bq-sig-addin", "BAUSTEIN_SIG_GATEWAY": "bq-sig-gateway", "BAUSTEIN_SIG_WIEDER_EINFUEGEN": "bq-sig-wieder",
    "BAUSTEIN_INTERN_ADDIN": "bq-intern-addin", "BAUSTEIN_INTERN_GATEWAY": "bq-intern-gateway",
    "BAUSTEIN_BANNER_ADDIN": "bq-banner-addin", "BAUSTEIN_BANNER_GATEWAY": "bq-banner-gateway",
    "BAUSTEIN_BANNER_WIEDER_EINFUEGEN": "bq-banner-wieder", "BAUSTEIN_DISCLAIMER_ADDIN": "bq-disclaimer-addin",
    "BAUSTEIN_DISCLAIMER_GATEWAY": "bq-disclaimer-gateway", "BAUSTEIN_DISCLAIMER_WIEDER_EINFUEGEN": "bq-disclaimer-wieder",
    # Postfächer und Relay
    "SELF_SERVICE_ENABLED": "self-service",
    "SELF_TEMPLATE_KATEGORIEN": {k: f"self-tpl-kat-{k}" for k in ("sig", "min", "oof")},
    "SUBMISSION_ENABLED": "submission-an", "SMTP_RELAY_EXTERN_VORGABE": "lern-extern",
    # S/MIME
    "ACME_HTTP_PROXY": "acme-proxy-input", "ACME_REPLY_METHOD": "acme-method-select",
    "DIGICERT_PAYMENT_METHOD": "dc-payment", "DIGICERT_VALIDITY_DAYS": "dc-validity",
    "CA_MAILS_ERSETZEN": "ca-mails-ersetzen", "CERT_ORDER_DAYS": "cert-order-days", "CRL_CHECK": "crl-check",
    "ENC_INTERN_NORMAL": "enc-intern-normal", "ENC_TRIGGER": "enc-trigger", "KV_KEY_MODE": "name=kv-key-mode",
    "NODIGSIG_TRIGGER": "nodigsig-trigger", "SECURE_PORTAL_ENABLED": "portal-enabled", "SECURE_PORTAL_OTP": "portal-otp",
    "SECURE_PORTAL_RETENTION_DAYS": "portal-retention", "SMIME_AUTO_ENROLL": "auto-enroll", "SMIME_KEY_ENCRYPT": "smime-key-encrypt",
    "SMIME_OPT_AKTIV": "smime-opt-aktiv", "SMIME_OPT_HINWEIS": "smime-opt-hinweis", "SMIME_OPT_HINWEIS_AENDERN": "smime-opt-hinweis-aendern",
    "SMIME_OPT_SIGNIEREN": "smime-opt-signieren", "SMIME_OPT_SIGNIEREN_AENDERN": "smime-opt-signieren-aendern",
    "SMIME_SCHLUESSELTYP": "smime-schluesseltyp", "SMIME_SIGNING_ENABLED": "smime-signing-enabled", "SMIME_STRIP_INBOUND": "smime-strip-inbound",
    "SMIME_TAG_ENCRYPTED": "smime-tag-encrypted", "SMIME_TAG_ENCRYPTED_ENABLED": "smime-tag-enc-enabled",
    "SMIME_TAG_POSITION": "smime-tag-position", "SMIME_TAG_SIGNED": "smime-tag-signed", "SMIME_TAG_SIGNED_ENABLED": "smime-tag-sig-enabled",
    "SMIME_TAG_UNBESTAETIGT": "smime-tag-unbestaetigt", "STRIP_SUBJECT_TAGS": "strip-subject-tags", "TRUST_AUTO_KNOWN": "trust-auto-known",
    "TRUST_MS_ROOTS": "trust-ms-roots", "TRUST_UNKNOWN_MODE": "name=trust-unknown",
    # Abwesenheit
    "OOO_ANNOUNCE_EXTERN": "ann-extern", "OOO_ANNOUNCE_MODE": "ann-mode", "OOO_ANNOUNCE_PRIVAT": "ann-privat", "OOO_ANNOUNCE_X": "ann-x",
    "OOO_APPEND_BANNER": "ooo-append-banner", "OOO_APPEND_DISCLAIMER": "ooo-append-disclaimer", "OOO_APPEND_SIGNATURE": "ooo-append-sig",
    "OOO_CALENDAR_AUTO": "ooo-cal-auto", "OOO_CALENDAR_MIN_HOURS": "ooo-cal-hours", "OOO_CALENDAR_READ": "ooo-cal-read",
    "OOO_CALENDAR_REFRESH_HOURS": "ooo-cal-refresh", "OOO_ENABLED": "ooo-enabled",
    # Notfall-Postfach
    "NOTBETRIEB_EINGANG_GREYLIST": "nb-eingang-grey", "NOTBETRIEB_EINGANG_JE_STUNDE": "nb-eingang-stunde",
    "NOTBETRIEB_EINGANG_MAX_EMPF": "nb-eingang-empf", "NOTBETRIEB_EINGANG_MAX_MB": "nb-eingang-mb",
    "NOTBETRIEB_FENSTER": {k: f"nb-std-{k}" for k in ("mail", "kal_zurueck", "kal_vor")},
    "NOTBETRIEB_LESEN_ALLE": "nb-lesen-alle", "NOTBETRIEB_SENDEN_ALLE": "nb-senden-alle", "NOTBETRIEB_UMFANG": "name=nb-umfang",
    "NOTBETRIEB_ZWEITFAKTOR": "nb-zweitfaktor", "NOTBETRIEB_ZWEITFAKTOR_NOTFALL_OHNE": "nb-zf-notfall",
}

_ANGABE = "eigene Angabe der Installation, einen Standard gibt es dafür nicht"
_UMFANG = "wählt den Umfang des Gateways, keine der Möglichkeiten ist die normale"
_BETRIEBSLAGE = "vorübergehende Betriebslage mit eigenem Band oben auf jeder Seite"
OHNE_STANDARD: dict[str, str] = {
    **dict.fromkeys((
        "GATEWAY_NAME", "IT_KONTAKT", "NOTIFICATION_MAILBOX", "WEBSITE_URL", "ORGANISATION_DOMAENEN", "SELF_DATENSCHUTZ_URL",
        "SELF_NUTZUNGSBEDINGUNGEN_URL", "TENANT_ID", "TENANT_DOMAIN", "CLIENT_ID", "BOOTSTRAP_CLIENT_ID", "EXO_SMARTHOST", "PUBLIC_HOSTNAME",
        "ADDIN_BASE_URL", "KEYVAULT_URL", "KEYVAULT_RESOURCE_ID", "HUB_CUSTOMER_COMPANY", "HUB_CUSTOMER_EMAIL", "HUB_CUSTOMER_NAME",
        "RELAY_IDENT_DEFAULT_DOMAIN", "DMARC_POSTFACH", "DIREKT_SMARTHOST", "DIREKT_SMARTHOST_USER", "DIGICERT_ORG_ID", "SMIME_HARVEST_RCPT",
        "PORTAL_BRAND_NAME", "SECURE_PORTAL_BASE_URL", "LE_DOMAIN", "LE_EMAIL", "DNS01_PROVIDER", "EWS_BEREICH_GRUPPE", "EWS_LDAP_SERVER",
        "EWS_ONPREM_KONTO", "EWS_ONPREM_NAME", "EWS_ONPREM_URL", "NOTBETRIEB_LDAP_BASIS", "NOTBETRIEB_LDAP_CA", "NOTBETRIEB_LDAP_DOMAENEN",
        "NOTBETRIEB_LDAP_SERVER", "NOTBETRIEB_ONPREM_ZIEL"), _ANGABE),
    **{k: _ANGABE for k, e in _dns01_katalog_felder().items() if e.art == OPTION},
    **dict.fromkeys(("REINJECT_MODE", "SMIME_ENABLED", "SMTP_RELAY_ENABLED", "ABWESENHEIT_AKTIV", "NOTBETRIEB_AKTIV", "NOTBETRIEB_NUR",
                     "ADDIN_ENABLED", "TEAMS_APP_AKTIV"), _UMFANG),
    "MAINTENANCE_MODE": _BETRIEBSLAGE,
    "NOTBETRIEB_AUSGERUFEN": _BETRIEBSLAGE,
    "SMIME_AUTO_ENROLL_CA": "hängt davon ab, welche Zertifizierungsstellen eingerichtet sind",
    "DIGICERT_API_BASE": "folgt dem Zugang bei DigiCert und steht auf keiner Seite",
    "WATCHDOG_KIND": "ohne Wächter leer; welcher passt, hängt vom Standort ab",
    "APP_ACCESS_POLICY_ENABLED": "Ergebnis eines Einrichtungsschritts mit eigener Anzeige",
}


# Beim Verbinden mit dem Hub trägt die Seite dessen übliche Adresse ein; leer heißt nur „noch nicht verbunden“.
HUB_STANDARD = "https://sighub.zarenko.net"


def _je_feld(schluessel: str, wert) -> dict:
    """{id des Felds: Wert} — ein Wert mit mehreren Feldern aufgeteilt."""
    feld = FELD[schluessel]
    if isinstance(feld, str):
        return {feld: ", ".join(wert) if isinstance(wert, list) else wert}
    return {i: (wert or {}).get(k) if isinstance(wert, dict) else k in (wert or []) for k, i in feld.items()}


def standards(werte=None) -> dict:
    """{id des Felds: {"standard": …, "weicht": bool}} für alle Einstellungen mit Standard. Welche davon auf der Seite
    stehen, sieht erst der Browser. `werte` (das `s` der Seite) geht vor den gespeicherten: Bei einer weiteren
    Exchange-Organisation gelten deren Angaben. Hängen mehrere Einstellungen an einem Kästchen, zählt es einmal."""
    import settings_store
    stand = {**settings_store.get_all(), **(werte if isinstance(werte, dict) else {})}
    aus: dict = {}
    for k in FELD:
        vorgabe = settings_store.DEFAULTS[k]
        vorgabe = True if vorgabe is None else vorgabe      # NOTIFY_*: ohne Eintrag an
        wert = vorgabe if stand.get(k) is None else stand[k]
        if k == "HUB_BASE_URL":
            vorgabe, wert = HUB_STANDARD, wert or HUB_STANDARD
        soll, ist = _je_feld(k, vorgabe), _je_feld(k, wert)
        for feld, v in soll.items():
            weicht = (ist[feld] or None) != (v or None)     # leer, 0 und aus sind gleichwertig
            aus[feld] = {"standard": v, "weicht": weicht or aus.get(feld, {}).get("weicht", False)}
    return aus


def nach_art(art: str) -> list[str]:
    return sorted(s for s, e in REGISTER.items() if e.art == art)
