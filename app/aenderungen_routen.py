"""Welcher schreibende Endpunkt wie im Änderungsprotokoll steht.

Jede Route, die nicht nur liest, steht hier genau einmal (tests/test_aenderungsprotokoll.py verlangt es):

* `R(Bereich, Satz, Felder)` — nach Erfolg schreibt die Middleware eine Zeile. `Felder` nennt, woraus das Ziel
  kommt: Teile der Adresse oder des JSON-Rumpfs. Nie ein Feld, das ein Geheimnis oder einen Link-Schlüssel trägt.
* `EINSTELLUNGEN` — die Route schreibt über `settings_store`; der meldet jeden geänderten Wert mit alt und neu.
  Eine eigene Zeile wäre doppelt und stünde auch da, wenn sich nichts geändert hat.
* `OHNE` — ändert nichts Dauerhaftes oder gehört nicht hierher, mit Grund.
"""
from __future__ import annotations

import re
from typing import NamedTuple


class R(NamedTuple):
    bereich: str
    satz: str
    felder: tuple[str, ...] = ()


EINSTELLUNGEN = "Einstellungen"
_VORSCHAU = "Vorschau oder Prüfung, ändert nichts"
_MESSUNG = "Zähler oder Meldung eines Programms, keine Änderung durch einen Menschen"
_POST = "persönliche Post im Notfall-Postfach, keine Verwaltung"
_FREMD = "Empfänger im Nachrichtenportal; der Verlauf steht an der Nachricht"
_ANMELDUNG = "Anmeldung: eigener Eintrag an der Anmeldestelle"

BETRIEB, ZERT, POSTF, VORL, GERAET, NOTF, PORTAL, HUB, ROUTING, EXO, ZUGANG, ADDIN, WACHT = (
    "Betrieb", "Zertifikate", "Postfächer", "Signaturen", "SMTP-Relay", "Notbetrieb", "Portal", "Hub", "Mail-Routing",
    "Microsoft 365", "Zugang", "Add-ins", "Wächter")

ROUTEN: dict[str, R | str] = {
    # ── Betrieb ──
    "POST /settings": EINSTELLUNGEN,
    "POST /api/config/import": R(BETRIEB, "Einstellungen importiert"),
    "POST /api/backup/erstellen": R(BETRIEB, "Backup erstellt"),
    "POST /api/backup/restore": R(BETRIEB, "Backup eingespielt"),
    "POST /api/system/update": R(BETRIEB, "Update gestartet", ("channel", "target_version")),
    "POST /api/system/update/clear": R(BETRIEB, "Meldung zum letzten Update entfernt"),
    "POST /api/system/restart-container": R(BETRIEB, "Neustart des Containers angestoßen"),
    "POST /api/restart": R(BETRIEB, "Neustart angestoßen"),
    "POST /api/maintenance/mode": EINSTELLUNGEN,
    "DELETE /api/maintenance/mails/{mail_id}": R(BETRIEB, "Mail aus der Warteschlange gelöscht", ("mail_id",)),
    "POST /api/maintenance/mails/{mail_id}/release": R(BETRIEB, "Mail aus der Warteschlange freigegeben", ("mail_id",)),
    "POST /api/maintenance/mails/{mail_id}/reprocess": R(BETRIEB, "Mail aus der Warteschlange neu verarbeitet", ("mail_id",)),
    "POST /api/debug/aufzeichnung": R(BETRIEB, "Debug-Aufzeichnung gestartet", ("filter", "minuten")),
    "DELETE /api/debug/aufzeichnung": R(BETRIEB, "Debug-Aufzeichnung beendet"),
    "POST /api/support/upload": R(BETRIEB, "Diagnosepaket an den Hub gesendet"),
    "POST /api/legal/consent": R(BETRIEB, "Bedingungen zugestimmt", ("document_id", "version")),
    "POST /api/license": R(BETRIEB, "Lizenz eingespielt", ("customer", "lic_id")),
    "DELETE /api/license": R(BETRIEB, "Lizenz entfernt"),
    "POST /api/license/fetch-hub": R(BETRIEB, "Lizenz vom Hub geholt", ("lic_id",)),
    "POST /api/license/hub/{aktion}": R(BETRIEB, "Lizenz-Abo geändert", ("aktion",)),
    "POST /api/smtp-acl/refresh": R(BETRIEB, "Adressbereiche von Exchange Online neu geholt"),
    "POST /api/test-mail": R(BETRIEB, "Testmail gesendet", ("from_email", "to_email")),
    "POST /api/notification/test": R(BETRIEB, "Test-Benachrichtigung gesendet"),
    "POST /api/dmarc/abruf": R(BETRIEB, "DMARC-Berichte abgerufen"),
    "POST /api/csp-bericht": _MESSUNG,
    "POST /api/welcome/dismiss": "blendet nur den Willkommenshinweis aus",
    "POST /api/health/mailboxes": _VORSCHAU,
    "POST /api/backup/inspect": _VORSCHAU,
    # ── Zugang ──
    "POST /auth/local": _ANMELDUNG,
    "POST /auth/id-callback": _ANMELDUNG,
    "POST /auth/logout": R(ZUGANG, "Abgemeldet"),
    "POST /addin/tab/sitzung": "stille Anmeldung des Add-ins bei jedem Öffnen, keine Verwaltung",
    "POST /api/admin-users": EINSTELLUNGEN,
    "PUT /api/admin-users": EINSTELLUNGEN,
    "PATCH /api/admin-users/{upn}": EINSTELLUNGEN,
    "DELETE /api/admin-users/{upn}": EINSTELLUNGEN,
    "POST /api/setup/change-password": R(ZUGANG, "Kennwort der örtlichen Verwaltung geändert"),
    # ── Postfächer ──
    "POST /api/mailboxes/save": EINSTELLUNGEN,
    "POST /api/mailboxes/massen": EINSTELLUNGEN,
    "POST /api/mailboxes/migrate/apply": EINSTELLUNGEN,
    "POST /api/mailboxes/fetch-bookings-urls": R(POSTF, "Buchungsadressen aus Exchange geholt"),
    "POST /api/mailboxes/regel-probe": R(POSTF, "Regelprobe gestartet", ("emails",)),
    "POST /api/abwesenheit/postfach": R(POSTF, "Abwesenheit gesetzt", ("email", "oof_status")),
    "POST /api/abwesenheit/jetzt-lesen": R(POSTF, "Abwesenheiten neu eingelesen"),
    "POST /api/self/save": R(POSTF, "Eigene Abwesenheit oder Signatur gesetzt", ("bereich", "oof_status")),
    "POST /api/settings/internal-groups/save": EINSTELLUNGEN,
    "POST /api/settings/custom-policies/save": EINSTELLUNGEN,
    "POST /api/gruppen/dynamisch/einlesen": R(POSTF, "Dynamische Gruppen neu eingelesen"),
    "POST /api/gruppen/dynamisch/vorschau": _VORSCHAU,
    "POST /api/settings/sender-mailboxes/refresh": R(POSTF, "Postfachliste aus Exchange neu geholt"),
    # ── Signaturen ──
    "POST /template": R(VORL, "Vorlage gespeichert"),
    "POST /api/templates/{name}/meta": R(VORL, "Vorlage gespeichert", ("name",)),
    "POST /api/templates/{name}/create": R(VORL, "Vorlage angelegt", ("name",)),
    "POST /api/templates/{name}/duplicate": R(VORL, "Vorlage kopiert", ("name",)),
    "POST /api/templates/{name}/kind": R(VORL, "Art der Vorlage geändert", ("name", "kind")),
    "POST /api/templates/{name}/rename": R(VORL, "Vorlage umbenannt", ("name", "ziel")),
    "DELETE /api/templates/{name}": R(VORL, "Vorlage gelöscht", ("name",)),
    "POST /api/templates/import": R(VORL, "Vorlagen importiert"),
    "POST /api/usermails/{schluessel}/standard": R(VORL, "Nachrichtentext auf die Vorgabe zurückgesetzt", ("schluessel",)),
    "POST /api/campaigns": EINSTELLUNGEN,
    "POST /api/campaigns/delete": EINSTELLUNGEN,
    "POST /api/templates/import/pruefen": _VORSCHAU,
    "POST /api/templates/textfassung": _VORSCHAU,
    "POST /api/templates/{name}/parse": _VORSCHAU,
    "POST /api/preview-data": _VORSCHAU,
    # ── Zertifikate ──
    "POST /api/acme/account-reset": R(ZERT, "CASTLE-Konto zurückgesetzt", ("email",)),
    "POST /api/acme/http-proxy": EINSTELLUNGEN,
    "POST /api/acme/http-proxy/test": _VORSCHAU,
    "POST /api/acme/reply-method": EINSTELLUNGEN,
    "POST /api/cert/catalog/toggle": EINSTELLUNGEN,
    "POST /api/digicert/config": EINSTELLUNGEN,
    "POST /api/digicert/domain/setup": R(ZERT, "Domäne bei DigiCert angelegt", ("domain",)),
    "POST /api/digicert/domain/check": R(ZERT, "Domänenprüfung bei DigiCert angestoßen", ("domain_id",)),
    "POST /api/digicert/test": _VORSCHAU,
    "POST /api/letsencrypt": R(ZERT, "TLS-Zertifikat beantragt", ("domain",)),
    "POST /api/setup/tls/azure/einrichten": R(ZERT, "Azure DNS für das TLS-Zertifikat eingerichtet"),
    "POST /api/setup/tls/azure/einloesen": R(ZERT, "Anmeldung für Azure DNS eingelöst"),
    "POST /api/setup/tls/dns01/auto": R(ZERT, "TLS-Zertifikat über DNS ausgestellt", ("domain",)),
    "POST /api/setup/tls/dns01/start": R(ZERT, "TLS-Zertifikat über DNS begonnen", ("domain",)),
    "POST /api/setup/tls/dns01/finish": R(ZERT, "TLS-Zertifikat über DNS ausgestellt"),
    "POST /api/setup/tls/dns01/test": _VORSCHAU,
    "POST /api/setup/tls/import-pfx": R(ZERT, "TLS-Zertifikat importiert"),
    "POST /api/smtp-cert": R(ZERT, "Zertifikat für den SMTP-Eingang importiert"),
    "POST /api/smtp-cert/remove": R(ZERT, "Zertifikat für den SMTP-Eingang entfernt"),
    "POST /api/smime/upload": R(ZERT, "S/MIME-Zertifikat hochgeladen"),
    "POST /api/smime/delete/{cert_email}": R(ZERT, "S/MIME-Zertifikate eines Postfachs gelöscht", ("cert_email",)),
    "POST /api/smime/delete-slot/{cert_email}/{slot_id}": R(ZERT, "S/MIME-Zertifikat gelöscht", ("cert_email", "slot_id")),
    "POST /api/smime/set-default/{cert_email}/{slot_id}": R(ZERT, "Standard-Zertifikat gewählt", ("cert_email", "slot_id")),
    "POST /api/smime/widerrufen/{cert_email}/{slot_id}": R(ZERT, "S/MIME-Zertifikat widerrufen", ("cert_email", "slot_id")),
    "POST /api/smime/recipient/upload": R(ZERT, "Empfänger-Zertifikat hochgeladen"),
    "POST /api/smime/recipient/delete/{cert_email}": R(ZERT, "Empfänger-Zertifikat gelöscht", ("cert_email",)),
    "DELETE /api/smime/aussteller/{fingerabdruck}": R(ZERT, "Vertrauter Aussteller entfernt", ("fingerabdruck",)),
    "DELETE /api/smime/wartend/{fingerabdruck}": R(ZERT, "Wartendes Zertifikat verworfen", ("fingerabdruck",)),
    "POST /api/smime/wartend/{fingerabdruck}/freigeben": R(ZERT, "Wartendes Zertifikat übernommen", ("fingerabdruck",)),
    "POST /api/smime/durchsicht": R(ZERT, "Zertifikate ohne bekannten Aussteller durchgesehen"),
    "POST /api/smime/ca-config/{email}": R(ZERT, "Bezugsweg geändert", ("email",)),
    "POST /api/smime/einwilligung/{email}": R(ZERT, "Einwilligung bearbeitet", ("email", "aktion")),
    "POST /api/smime/hub-order/{email}/abbrechen": R(ZERT, "Bestellung abgebrochen", ("email",)),
    "POST /api/smime/hub-order/{email}/abholen": R(ZERT, "Bestelltes Zertifikat abgeholt", ("email",)),
    "POST /api/smime/hub-order/{email}/bestaetigen": R(ZERT, "Bestellung bei der Zertifizierungsstelle bestätigt", ("email",)),
    "POST /api/smime/renewal/initiate/{email}": R(ZERT, "Zertifikat bestellt", ("email",)),
    "POST /api/smime/renewal/clear/{email}": R(ZERT, "Laufende Bestellung verworfen", ("email",)),
    "POST /api/smime/renewal/notify/{email}": R(ZERT, "Hinweis zur Erneuerung verschickt", ("email",)),
    "POST /api/smime/renewal/token/{email}": R(ZERT, "Link zur Erneuerung erzeugt", ("email",)),
    "POST /api/smime/renew/{token}": R(ZERT, "Zertifikat über den Link hochgeladen"),
    "POST /api/smime/key-password": R(ZERT, "Kennwort der S/MIME-Schlüssel geändert"),
    "POST /api/smime/keyvault/migrate/{email}": R(ZERT, "Schlüssel in den Key Vault verschoben", ("email",)),
    "POST /api/smime/keyvault/migrate/{email}/{slot_id}": R(ZERT, "Schlüssel in den Key Vault verschoben", ("email", "slot_id")),
    "POST /api/smime/migrate-all-to-keyvault": R(ZERT, "Alle Schlüssel in den Key Vault verschoben"),
    "POST /api/smime/sammel/start": R(ZERT, "Sammelbestellung gestartet", ("anbieter",)),
    "POST /api/smime/sammel/fortsetzen": R(ZERT, "Sammelbestellung fortgesetzt"),
    "POST /api/smime/sammel/abbrechen": R(ZERT, "Sammelbestellung angehalten"),
    "POST /einwilligung/{token}": R(ZERT, "Einwilligung über den Link beantwortet", ("antwort",)),
    "POST /erneuerung/abwahl/{token}": R(ZERT, "Automatische Verlängerung über den Link abgewählt"),
    "POST /api/smime/auto-enroll/vorschau": _VORSCHAU,
    "POST /api/smime/kv-status/refresh": _VORSCHAU,
    "POST /api/smime/sammel/vorschau": _VORSCHAU,
    # ── Microsoft 365 und Einrichtung ──
    "POST /api/setup/exo-connector": R(EXO, "Connector und Regeln in Exchange eingerichtet"),
    "POST /api/setup/smime-rules": R(EXO, "S/MIME-Regeln in Exchange eingerichtet"),
    "POST /api/setup/regel/auto-ausnahme-ergaenzen": R(EXO, "Regel: Ausnahme für automatische Post ergänzt"),
    "POST /api/setup/regel/empfaengerbedingung-entfernen": R(EXO, "Regel: Empfängerbedingung entfernt"),
    "POST /api/setup/regel/schleifenkennung-angleichen": R(EXO, "Regel: Schleifenkennung angeglichen"),
    "POST /api/setup/remote-domain-castle": R(EXO, "Remotedomäne für CASTLE angelegt"),
    "DELETE /api/setup/remote-domain-castle": R(EXO, "Remotedomäne für CASTLE entfernt"),
    "POST /api/setup/notification-dg": R(EXO, "Verteiler für Benachrichtigungen angelegt oder geändert"),
    "POST /api/settings/notification-mailbox/create-shared": R(EXO, "Postfach für Benachrichtigungen angelegt"),
    "POST /api/setup/imap-access": R(EXO, "IMAP-Zugriff auf Postfächer erteilt"),
    "POST /api/setup/app-bereich": R(EXO, "Zugriff der Gateway-App auf Postfächer geändert", ("an",)),
    "POST /api/setup/app-pool/add": R(EXO, "Weitere App angelegt"),
    "POST /api/setup/app-pool/add-from-url": R(EXO, "Weitere App angelegt"),
    "POST /api/setup/auth-paste": R(EXO, "Anmeldung der Einrichtung eingelöst"),
    "POST /api/setup/bootstrap-client": EINSTELLUNGEN,
    "POST /api/setup/gen-auth-cert": R(EXO, "Anmeldezertifikat der App erzeugt"),
    "POST /api/setup/hostname": EINSTELLUNGEN,
    "POST /api/setup/keyvault/save": EINSTELLUNGEN,
    "POST /api/setup/keyvault/create": R(EXO, "Key Vault angelegt", ("vault_name",)),
    "POST /api/setup/keyvault/assign-role": R(EXO, "Rolle am Key Vault zugewiesen", ("vault_url",)),
    "POST /api/setup/keyvault/arm-paste": R(EXO, "Anmeldung für Azure eingelöst"),
    "POST /api/setup/mark-complete": R(EXO, "Einrichtung abgeschlossen"),
    "POST /api/setup/modus-gewaehlt": "merkt nur, dass Schritt 3 besucht wurde; die Betriebsart selbst steht unter Einstellungen",
    "POST /api/setup/test-graph": _VORSCHAU,
    # ── Add-ins ──
    "POST /api/setup/addin/hochladen": R(ADDIN, "Add-ins in Microsoft 365 hochgeladen"),
    "POST /api/setup/addin/hochladen/abbrechen": R(ADDIN, "Hochladen der Add-ins abgebrochen"),
    "POST /api/setup/addin/knopf-freigeben": R(ADDIN, "Zurückgehaltenes Add-in freigegeben"),
    "POST /api/setup/addin/stand": _VORSCHAU,
    "POST /api/addin/senden/optionen": R(ADDIN, "Persönliche S/MIME-Optionen geändert"),
    "POST /api/addin/probe-senden/ergebnis": _MESSUNG,
    "POST /api/addin/senden/zaehler": _MESSUNG,
    "POST /api/addin/meldung": _MESSUNG,
    # ── Exchange lokal ──
    "POST /api/ews-organisation": R(EXO, "Lokale Exchange-Organisation gespeichert", ("name",)),
    "POST /api/ews-organisation/entfernen": R(EXO, "Lokale Exchange-Organisation entfernt", ("org",)),
    "POST /api/ews-organisation/zuordnen": R(EXO, "Postfächer den lokalen Organisationen neu zugeordnet"),
    "POST /api/ews-onprem/owa-signatur": R(EXO, "Signaturen nach Outlook im Web (lokal) übertragen", ("adresse",)),
    "POST /api/ews-onprem/test": _VORSCHAU,
    "POST /api/ews-bereich/einrichten": R(EXO, "Zugriff des Dienstkontos eingeschränkt"),
    "POST /api/ews-bereich/abgleichen": R(EXO, "Mitglieder der Zugriffsgruppe abgeglichen"),
    "POST /api/ews-bereich/verwerfen": R(EXO, "Ausstehendes Dienstkonto verworfen"),
    "POST /api/ews-bereich/befehle": _VORSCHAU,
    "POST /api/ews-bereich/bestand": _VORSCHAU,
    "POST /api/ews-bereich/pruefen": _VORSCHAU,
    # ── Mail-Routing ──
    "POST /api/direkt/einstellungen": EINSTELLUNGEN,
    "POST /api/direkt/dkim": R(ROUTING, "DKIM-Schlüssel erzeugt", ("domain",)),
    "POST /api/direkt/dkim/loeschen": R(ROUTING, "DKIM-Schlüssel gelöscht", ("domain",)),
    "POST /api/direkt/dkim/umstellen": R(ROUTING, "Auf den neuen DKIM-Schlüssel umgestellt", ("domain",)),
    "POST /api/direkt/dkim/verwerfen": R(ROUTING, "Bereitliegenden DKIM-Schlüssel verworfen", ("domain",)),
    "POST /api/direkt/dkim/wechseln": R(ROUTING, "Neuer DKIM-Schlüssel bereitgelegt", ("domain",)),
    "POST /api/direkt/port25-test": _VORSCHAU,
    "POST /api/direkt/probe": R(ROUTING, "Probe des Direktversands gesendet"),
    "POST /api/relay/ziel": EINSTELLUNGEN,
    "POST /api/relay/ziel/loeschen": EINSTELLUNGEN,
    "POST /api/relay/route": EINSTELLUNGEN,
    "POST /api/relay/tenant-route": EINSTELLUNGEN,
    "POST /api/relay/extern-route": EINSTELLUNGEN,
    "POST /api/relay/coex": R(ROUTING, "Koexistenz mit Exchange lokal gespeichert"),
    "POST /api/relay/mailuser-sync": R(ROUTING, "Lokale Postfächer aus Exchange neu geholt"),
    # ── SMTP-Relay ──
    "POST /api/relay/geraet": R(GERAET, "Gerät gespeichert", ("ip",)),
    "POST /api/relay/geraet/loeschen": R(GERAET, "Gerät gelöscht", ("ip",)),
    "POST /api/relay/identitaet": R(GERAET, "Sende-Identität gespeichert", ("name",)),
    "POST /api/relay/identitaet/loeschen": R(GERAET, "Sende-Identität gelöscht", ("id",)),
    "POST /api/relay/lernmodus": R(GERAET, "Lernmodus umgeschaltet", ("start", "minuten")),
    "POST /api/relay/abweisungen/leeren": R(GERAET, "Liste der Abweisungen geleert"),
    # ── Portal ──
    "DELETE /api/portal/admin/{token}": R(PORTAL, "Portal-Nachricht widerrufen"),
    "DELETE /api/portal/admin/auftrag/{kennung}": R(PORTAL, "Gescheiterte Benachrichtigung zur Kenntnis genommen"),
    "POST /api/portal/admin/auftrag/{kennung}/erneut": R(PORTAL, "Antwort erneut zugestellt"),
    "POST /api/portal/branding/logo": R(PORTAL, "Logo hochgeladen"),
    "DELETE /api/portal/branding/logo": R(PORTAL, "Logo entfernt"),
    "POST /api/portal/otp/{token}": _FREMD,
    "POST /api/portal/read/{token}": _FREMD,
    "POST /api/portal/reply/{token}": _FREMD,
    "POST /api/portal/verify/{token}": _FREMD,
    # ── Hub ──
    "POST /api/hub/config": EINSTELLUNGEN,
    "POST /api/hub/api-key": R(HUB, "Zugang zum Hub hinterlegt"),
    "POST /api/hub/register": R(HUB, "Verbindung mit dem Hub angefordert"),
    "POST /api/hub/claim": "fragt im Takt nach dem Zugang; ein erhaltener Schlüssel steht unter Einstellungen",
    "POST /api/hub/disconnect": R(HUB, "Verbindung mit dem Hub getrennt", ("close_remote",)),
    "POST /api/hub/account/email": R(HUB, "Wechsel der Kontoadresse angefordert", ("email",)),
    "POST /api/hub/account/email/cancel": R(HUB, "Wechsel der Kontoadresse abgebrochen"),
    "POST /api/hub/account/billing-email": R(HUB, "Rechnungsadresse geändert", ("email",)),
    "POST /api/hub/billing/topup": R(HUB, "Guthaben aufladen begonnen", ("amount_eur",)),
    "POST /api/hub/billing/refund": R(HUB, "Guthaben zurückgefordert"),
    "POST /api/hub/billing/auto/setup": R(HUB, "Automatische Aufladung eingerichtet", ("amount_cents",)),
    "POST /api/hub/billing/auto/amount": R(HUB, "Betrag der automatischen Aufladung geändert", ("amount_cents",)),
    "POST /api/hub/billing/auto/disable": R(HUB, "Automatische Aufladung beendet"),
    "POST /api/hub/cert/accept-terms": R(HUB, "Bedingungen für Zertifikate angenommen", ("version",)),
    "POST /api/hub/cert/billing": R(HUB, "Rechnungsdaten beim Hub geändert", ("billing_company",)),
    "POST /api/hub/cert/domain/request": R(HUB, "Domänenprüfung beim Hub angefordert", ("domain",)),
    "POST /api/hub/cert/domain/verify": R(HUB, "Domäne beim Hub geprüft", ("domain",)),
    "POST /api/hub/cert/opt-out": R(HUB, "Zertifikatsbezug beim Hub abgeschaltet"),
    "POST /api/hub/cert/request-invoice": R(HUB, "Zahlung auf Rechnung beantragt"),
    # ── Notbetrieb ──
    "POST /api/notbetrieb/abgleich": R(NOTF, "Abgleich der Kopie angestoßen"),
    "POST /api/notbetrieb/loeschen": R(NOTF, "Kopie gelöscht"),
    "POST /api/notbetrieb/kopie/verwerfen": R(NOTF, "Ganze Kopie verworfen"),
    "POST /api/notbetrieb/rechte": R(NOTF, "Rechte aus Exchange neu gelesen"),
    "POST /api/notbetrieb/faktoren/zuruecksetzen": R(NOTF, "Zweiter Faktor zurückgesetzt", ("postfach",)),
    "POST /api/notbetrieb/zurueckspielen": R(NOTF, "Änderungen nach Exchange zurückgespielt"),
    "POST /api/notbetrieb/direktversand/einrichten": R(NOTF, "Direktversand eingerichtet", ("domain", "helo")),
    "POST /api/notbetrieb/verschluesselung/einrichten": R(NOTF, "Verschlüsselung der Kopie eingerichtet"),
    "POST /api/notbetrieb/verschluesselung/entsperren": R(NOTF, "Kopie entsperrt"),
    "POST /api/notbetrieb/verschluesselung/neue-passphrase": R(NOTF, "Neue Passphrase erzeugt"),
    "POST /api/notbetrieb/verschluesselung/pruefen": _VORSCHAU,
    "POST /api/notbetrieb/anmeldung-test": _VORSCHAU,
    "POST /api/notbetrieb/direktversand/pruefen": _VORSCHAU,
    "POST /api/notbetrieb/onprem-probe": R(NOTF, "Weg zum lokalen Exchange geprüft"),
    "POST /api/notbetrieb/platz-messen": _VORSCHAU,
    "POST /api/notbetrieb/platz-rechnen": _VORSCHAU,
    "POST /notfall/anmelden": _ANMELDUNG,
    "POST /notfall/anmelden/faktor": _ANMELDUNG,
    "POST /notfall/anmelden/passkey": _ANMELDUNG,
    "POST /notfall/anmelden/passkey/optionen": "erster Teil der Anmeldung mit Passkey, ändert nichts",
    "POST /notfall/abmelden": R(ZUGANG, "Vom Notfall-Postfach abgemeldet"),
    "POST /notfall/api/faktor/beginnen": "erster Teil der Einrichtung, wirkt erst mit der Bestätigung",
    "POST /notfall/api/faktor/bestaetigen": R(ZUGANG, "Zweiter Faktor eingerichtet"),
    "POST /notfall/api/faktor/codes": R(ZUGANG, "Neue Wiederherstellungscodes erzeugt"),
    "POST /notfall/api/faktor/passkey/beginnen": "erster Teil der Einrichtung, wirkt erst mit der Bestätigung",
    "POST /notfall/api/faktor/passkey/bestaetigen": R(ZUGANG, "Passkey eingerichtet", ("name",)),
    "POST /notfall/api/faktor/passkey/entfernen": R(ZUGANG, "Passkey entfernt"),
    "POST /notfall/api/entwurf": _POST,
    "POST /notfall/api/entwurf/loeschen": _POST,
    "POST /notfall/api/gelesen": _POST,
    "POST /notfall/api/senden": _POST,
    "POST /notfall/api/verschieben": _POST,
    "POST /notfall/api/vorschau": _POST,
    # ── Wächter ──
    "POST /api/watchdog/config": R(WACHT, "Wächter gespeichert", ("kind", "enabled")),
    "POST /api/watchdog/cron/generate": R(WACHT, "Wächter angelegt", ("name",)),
    "POST /api/watchdog/deploy/start": R(WACHT, "Wächter in Azure angelegt", ("app_name",)),
    "POST /api/watchdog/code-aktualisieren": R(WACHT, "Code des Wächters aktualisiert", ("id",)),
    "POST /api/watchdog/grant-role": R(WACHT, "Rolle des Wächters zugewiesen", ("watcher_id",)),
    "POST /api/watchdog/remove": R(WACHT, "Wächter entfernt", ("id",)),
    "POST /api/watchdog/rename": R(WACHT, "Wächter umbenannt", ("id", "name")),
    "POST /api/watchdog/regel-pruefen": _VORSCHAU,
    "POST /api/watchdog/heartbeat": _MESSUNG,
}

# GET-Routen, die trotzdem etwas ändern — dieselbe Pflicht, siehe Test.
SCHREIBENDE_GET: dict[str, R | str] = {
    "GET /auth/callback": _ANMELDUNG,
}


def _muster(pfad: str) -> re.Pattern:
    return re.compile("^" + re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/]+)", re.escape(pfad)) + "$")


# Feste Adressen vor solchen mit Platzhaltern: „/admin/auftrag/{k}“ ist nicht „/admin/{token}“.
_NACH_METHODE: dict[str, list[tuple[re.Pattern, R | str]]] = {}
for _k, _e in sorted(ROUTEN.items(), key=lambda t: t[0].count("{")):
    _m, _p = _k.split(" ", 1)
    _NACH_METHODE.setdefault(_m, []).append((_muster(_p), _e))


def eintrag(methode: str, pfad: str) -> tuple[R | str | None, dict[str, str]]:
    """(Eintrag, Teile der Adresse) zu einer Anfrage; (None, {}) ohne Eintrag."""
    for muster, e in _NACH_METHODE.get(methode, ()):
        if m := muster.match(pfad):
            return e, m.groupdict()
    return None, {}


def ziel(e: R, teile: dict, rumpf: dict) -> str:
    """Worauf sich der Vorgang bezieht, aus Adresse und Rumpf."""
    aus = []
    for f in e.felder:
        wert = teile.get(f, rumpf.get(f))
        if isinstance(wert, list):
            wert = ", ".join(str(w) for w in wert[:5]) + (f" und {len(wert) - 5} weitere" if len(wert) > 5 else "")
        if isinstance(wert, bool):
            wert = "an" if wert else "aus"
        if isinstance(wert, (str, int, float)) and str(wert).strip():
            aus.append(str(wert).strip()[:200])
    return " · ".join(aus)


# Lesbare Namen für Einstellungen, die oft geändert werden. Ohne Eintrag zeigt die Seite den Schlüssel.
NAMEN = {
    "MAILBOX_CONFIG": "Postfach", "TEMPLATE_POLICIES": "Standardrichtlinie", "CUSTOM_POLICIES": "Gruppen-Regeln",
    "INTERNAL_GROUPS": "Interne Gruppe", "DYNAMIC_GROUPS": "Dynamische Gruppe", "GROUP_VARS": "Variablen einer Gruppe",
    "USER_OVERRIDES": "Eigene Angaben eines Postfachs", "USER_WEBSITES": "Webseite eines Postfachs",
    "USER_BOOKINGS": "Buchungsadresse eines Postfachs", "CUSTOM_TEMPLATE_VARS": "Eigene Variablen",
    "BANNER_CAMPAIGNS": "Banner-Kampagne", "ADMIN_USERS": "Verwaltungsbenutzer", "ADMIN_PASSWORD_HASH": "Kennwort der Verwaltung",
    "CA_USER_CONFIG": "Bezugsweg für Zertifikate", "RELAY_TARGETS": "Routing-Ziel", "RELAY_TARGET_PW": "Kennwort eines Routing-Ziels",
    "DOMAIN_ROUTES": "Route einer Domäne", "TENANT_ROUTES": "Route eines Tenants", "DKIM_DOMAINS": "DKIM-Domäne",
    "NOTIFICATION_RECIPIENTS": "Empfänger der Benachrichtigungen", "TRUSTED_ISSUERS": "Vertraute Aussteller",
    "CATALOG_PROVIDERS_DISABLED": "Abgewählte Zertifikatsanbieter", "SMIME_AUTO_RULES": "Regeln für S/MIME",
    "SELF_SERVICE_ENABLED": "Self-Service", "SELF_TEMPLATE_GROUPS": "Self-Service: Gruppen", "SMIME_ENABLED": "S/MIME",
    "REINJECT_MODE": "Betriebsart", "SIGN_INTERNAL_ONLY_MAIL": "Rein interne Mails signieren", "SENT_ITEMS_UPDATE": "Gesendete Elemente",
    "INTERN_BEHAELT": "Banner und Disclaimer in internen Mails", "ANTWORT_LETZTES_WORT": "Antworten: letztes Wort",
    "PUBLIC_HOSTNAME": "Außenadresse", "CLIENT_ID": "App-ID", "CLIENT_SECRET": "App-Geheimnis", "SSO_SESSION_SECRET": "Schlüssel der Sitzungen", "TENANT_ID": "Tenant-ID",
    "KEYVAULT_URL": "Key Vault", "LOG_LEVEL": "Log-Stufe", "LOG_RETENTION_DAYS": "Log-Aufbewahrung",
    "KRYPTO_LOG_RETENTION_DAYS": "Krypto/Fehler-Aufbewahrung", "AENDERUNGEN_RETENTION_DAYS": "Aufbewahrung des Änderungsprotokolls",
    "LOG_TIMEZONE": "Log-Zeitzone", "HUB_API_KEY": "Zugang zum Hub", "HUB_BASE_URL": "Adresse des Hubs",
    "HUB_CUSTOMER_EMAIL": "Konto beim Hub", "LICENSE_KEY": "Lizenzschlüssel", "EWS_ORGANISATIONEN": "Lokale Exchange-Organisation",
    "SENDEN_PRUEFUNG_AKTIV": "Prüfung beim Senden", "ACME_HTTP_PROXY": "Proxy für CASTLE", "MAINTENANCE_MODE": "Wartungsmodus",
}
FELDER = {
    "addin": "Auswahl im Add-in", "sig": "Signatur", "smime": "S/MIME", "template": "Vorlage", "min_template": "Antwort-Signatur", "intern": "Interne Signatur",
    "min": "Antwort-Signatur", "banner": "Banner", "disclaimer": "Disclaimer", "oof": "Abwesenheit", "role": "Rolle",
    "addin_templates": "Vorlagen im Add-in", "announce": "Ankündigung", "dns": "Name", "kommentar": "Kommentar",
    "ansprechpartner": "Ansprechpartner", "extern": "Nach extern", "gesperrt": "Gesperrt", "kontingent": "Kontingent",
    "aktiv": "Aktiv", "enabled": "Aktiv", "start": "Beginn", "end": "Ende", "name": "Name", "group": "Gruppe",
}
