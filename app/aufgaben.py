"""Offene Aufgaben des Betreibers — der Sammelpunkt oben rechts.

ZWECK
-----
Was nach einem Update zu tun ist, steht im Changelog („**Zu tun:**“). Wer ihn
nicht liest, erführe es sonst nie — etwa, dass nach v1.10.80 eine erneute
Anmeldung das Client Secret ablöst, oder dass die S/MIME-Privatschlüssel ohne
Passwort im Klartext liegen.

WIE ES GEBAUT IST
-----------------
Jede Aufgabe ist eine Prüfung aus `abnahme.py` — dieselbe Soll-Funktion, nicht
ein zweiter Nachbau. Damit verschwindet eine Aufgabe von selbst, sobald sie
erledigt ist, und es gibt keinen „Erledigt“-Knopf, der eine Lücke grün meldet.
Dazu kommt hier nur, was die Oberfläche braucht: wohin der Link führt, ob die
Aufgabe zusätzlich als Banner erscheint (`dringend`) und seit welcher Fassung
sie besteht (`seit`).

⚠️ Nur LOKALE Prüfungen gehören hierher — sie laufen bei jedem Seitenaufbau.
Prüfungen mit Netzabfrage (Exchange, Graph, die eigene Außenadresse) bleiben in
der Abnahme.

⚠️ Ein Changelog-Eintrag mit „Zu tun“ jenseits von „nichts“ braucht ab v1.10.80
eine Aufgabe mit passendem `seit` — oder eine begründete Ausnahme in
`tests/test_aufgaben.py`. Sonst stünde die Aufgabe wieder nur im Changelog.
"""
from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from typing import Callable

import abnahme

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Aufgabe:
    kennung: str
    # Was zu TUN ist — nicht der Name der Prüfung. Der beschreibt den
    # Sollzustand („Bypass-Wächter aktuell“) und stünde über einer offenen
    # Aufgabe wie eine Erfolgsmeldung.
    titel: str
    pruefung: Callable[[], dict]
    link: str
    dringend: bool = False
    seit: str = ""          # Fassung, deren Changelog-„Zu tun“ sie trägt
    # Wird die Aufgabe gerade im Hintergrund erledigt? Dann zeigt der
    # Sammelpunkt einen Fortschritt statt „offen“, und das Banner entfällt.
    laeuft: Callable[[], bool] | None = None
    link_text: str = "Zum Ziel"
    # Banner auch ohne Dringlichkeit: eine Information, blau statt gelb.
    banner: bool = False


def _zertifikat_abbau_laeuft() -> bool:
    import setup_wizard
    return setup_wizard.abbau_laeuft()


def _auto_ausnahme_laeuft() -> bool:
    import regel_auto_ausnahme
    return regel_auto_ausnahme.laeuft()


def _eingang_connector_laeuft() -> bool:
    import eingang_connector
    return eingang_connector.laeuft()


AUFGABEN: tuple[Aufgabe, ...] = (
    Aufgabe("zertifikat-anmeldung", "App-Anmeldung auf Zertifikat umstellen",
            abnahme._anmeldenachweis,
            "/setup#step-4", dringend=True, seit="1.10.80",
            laeuft=_zertifikat_abbau_laeuft),
    Aufgabe("smime-schluessel", "S/MIME-Schlüssel verschlüsselt ablegen",
            abnahme._smime_schluessel,
            "/settings/smime#schluesselablage", dringend=True, seit="1.10.82"),
    # Öffnet den Zustimmungsdialog aus base.html — auf jeder Seite.
    Aufgabe("addin-bereitstellen", "Add-in „Signatur einfügen“ im Admin Center bereitstellen",
            abnahme._addin_bereitgestellt, "/setup#step-addin", seit="1.15.57"),
    Aufgabe("gruppen-bezuege", "Regel oder Kampagne einer vorhandenen Gruppe zuordnen",
            abnahme._gruppen_bezuege, "/mailboxes#gruppen-karte", seit="1.17.163"),
    Aufgabe("vertragsbedingungen", "Geänderten Vertragsbedingungen zustimmen",
            abnahme._vertragsbedingungen,
            "#vertragsbedingungen", dringend=True, link_text="Lesen und zustimmen"),
    Aufgabe("preisliste-neu", "Neue Fassung ansehen (Preisliste oder Datenschutzerklärung)",
            abnahme._neue_information, "#neue-information", link_text="Ansehen", banner=True),
    Aufgabe("admin-passwort", "Admin-Kennwort ändern",
            abnahme._admin_passwort, "/setup#step-1", dringend=True),
    Aufgabe("update-dienst", "Update-Dienst auf dem Host einrichten",
            abnahme._update_dienst, "/settings/betrieb#update", seit="1.14.5"),
    Aufgabe("daten-getrennt", "Programm und Daten auf dem Host trennen",
            abnahme._daten_getrennt, "/settings/betrieb#update", seit="1.20.0-beta.31"),
    Aufgabe("tls-zertifikat", "TLS-Zertifikat beziehen oder erneuern",
            abnahme._tls, "/setup#step-le", dringend=True),
    Aufgabe("listener-zertifikate", "Ablaufendes Zertifikat des SMTP-Listeners erneuern",
            abnahme._listener_zertifikate, "/settings/routing#smtp-cert", dringend=True),
    Aufgabe("tls-neustart", "Neu starten, damit das neue TLS-Zertifikat wirkt",
            abnahme._tls_neustart, "/setup#step-le", dringend=True),
    Aufgabe("lizenz", "Lizenz an die Zahl der Postfächer anpassen",
            abnahme._fair_use, "/settings/connect#lizenz", dringend=True),
    # Dauerzustände wie „postfaecher“: kein Nachholschritt nach einem Update → ohne `seit`.
    Aufgabe("tenant-ohne-kennung", "Post ohne Tenant-Kennung klären, dann die strenge Herkunftsprüfung einschalten",
            abnahme._tenant_ohne_kennung_anhaltend, "/settings/routing#tenant-streng", dringend=True),
    Aufgabe("quell-ip-liste", "Exchange-Adressbereiche für die Quell-IP-Prüfung laden",
            abnahme._quell_ip_liste_leer, "/settings/routing#quell-ip", dringend=True),
    Aufgabe("benachrichtigung", "Benachrichtigung der Verwaltung einrichten",
            abnahme._benachrichtigung,
            "/settings#benachrichtigungen"),
    Aufgabe("signaturvorlage", "Signaturvorlage anlegen",
            abnahme._signaturvorlage, "/template"),
    # Dauerzustand, kein Nachholschritt nach einem Update → ohne `seit`.
    Aufgabe("nachrichten-vorgabe", "Eigene Nachrichtentexte prüfen",
            abnahme._nachrichten_vorgabe, "/template"),
    # Dauerzustand, kein Nachholschritt nach einem Update → ohne `seit`.
    Aufgabe("portal-zustellung", "Zustellungen des E-Mail-Portals prüfen",
            abnahme._portal_zustellung, "/smime#portal-verwaltung", dringend=True, link_text="Ansehen"),
    # Seit v1.12.113 heißt die Standardvorlage in der Oberfläche „Standard“.
    Aufgabe("vorlage-standard-doppelt", "Eigene Vorlage „Standard“ umbenennen",
            abnahme._vorlage_standard_doppelt, "/template?name=Standard", seit="1.12.113"),
    Aufgabe("postfaecher", "Postfächer aktivieren",
            abnahme._postfaecher, "/mailboxes"),
    Aufgabe("wartende-zertifikate", "Wartende Empfängerzertifikate entscheiden",
            abnahme._wartende_zertifikate, "/smime#wartend",
            seit="1.10.110"),
    # Sammel-/Auto-Bestellung setzten „Automatisch erneuern“ bis v1.12.114 nicht;
    # diese Aufgabe holt die Entscheidung für solche Postfächer nach.
    Aufgabe("erneuerung-entscheiden", "Automatische Erneuerung bestellter Postfächer entscheiden",
            abnahme._erneuerung_unentschieden, "/smime", seit="1.12.115"),
    # Bewusst abgewählte Erneuerung, Zertifikat in der Warnfrist (v1.12.145).
    # Dauerzustand wie „postfaecher“, kein Nachholschritt nach einem Update → ohne `seit`.
    Aufgabe("ablauf-ohne-erneuerung", "Ablaufende Zertifikate erneuern oder bewusst auslaufen lassen",
            abnahme._ablauf_ohne_erneuerung, "/smime"),
    Aufgabe("postfaecher-abgleich", "Postfächer noch einmal an Exchange übertragen",
            abnahme._postfach_abgleich, "/mailboxes", dringend=True),
    # Dauerzustand, kein Nachholschritt nach einem Update → ohne `seit`.
    Aufgabe("erneuerung-gescheitert", "Gescheiterte Zertifikatserneuerung nachholen",
            abnahme._erneuerung_gescheitert, "/smime", dringend=True),
    Aufgabe("tls-rueckweg", "Zertifikatsprüfung am TLS-Rückweg einschalten",
            abnahme._tls_rueckweg, "/settings/routing#weiterleitungsziele",
            seit="1.10.112"),
    Aufgabe("bestand-durchsicht", "Empfängerzertifikate ohne bekannten Aussteller durchsehen",
            abnahme._bestand_durchsicht, "/smime#durchsicht",
            seit="1.10.115"),
    # Beide: Zustand aus zwei Einstellungen, kein Nachholschritt nach einem Update → ohne `seit`.
    Aufgabe("ausnahmen-wirkungslos", "Ausnahmen im Mailfluss sind ohne Wirkung",
            abnahme._ausnahmen_wirkungslos, "/settings/routing#ausnahmen"),
    Aufgabe("castle-freigabe", "CASTLE ist Bezugsweg, aber nicht mehr freigegeben",
            abnahme._castle_ohne_freigabe, "/settings/smime#aussteller-freigaben"),
    # Manifest des Verfassen-Add-ins geändert (interne Signatur, geteilte
    # Postfächer) — jede Installation muss es im Admin Center neu bestätigen.
    Aufgabe("addin-fassung", "Add-in „Signatur einfügen“ prüfen",
            abnahme._addin_fassung, "/setup#addin-hochladen", seit="1.11.56"),
    # Der Modus braucht ein Recht, das der App fehlt (etwa nach dem Wechsel auf Graph++).
    Aufgabe("rechte-fehlen", "Fehlende Berechtigungen der Gateway-App erteilen",
            abnahme._rechte_fehlen, "/setup#step-4", seit="1.17.82"),
    # Zugriffsbeschränkung an, aber im Tenant unvollständig: Fehlende Postfächer sperrt Exchange.
    Aufgabe("app-bereich", "Zugriffsbeschränkung der Gateway-App abgleichen",
            abnahme._app_bereich, "/setup#app-bereich", seit="1.17.88"),
    Aufgabe("aenderungsprotokoll", "Änderungsprotokoll wieder beschreibbar machen",
            abnahme._aenderungsprotokoll, "/log", dringend=True, link_text="Zum technischen Protokoll"),
    # Post von außen mit eigener Absenderadresse, durch die Echtheitsprüfung gefallen: wartet auf eine Entscheidung.
    Aufgabe("absender-unbestaetigt", "Mails mit nicht bestätigtem Absender prüfen",
            abnahme._absender_unbestaetigt, "/log/warteschlange", seit="1.17.77", link_text="Zur Warteschlange"),
    Aufgabe("sicherung", "Automatische Sicherung prüfen", abnahme._automatische_sicherung, "/settings/betrieb#sicherung", dringend=True,
            link_text="Zur Sicherung"),
    Aufgabe("verteilerliste-hub", "Verteilerliste der Admins für Mail von außen öffnen",
            abnahme._verteilerliste_extern, "/settings#notif-dg-external", seit="1.20.0-beta.4", link_text="Zur Einstellung"),
    # Das neue Verfassen-Add-in kommt nirgends an: Solange bleibt das neue Knopf-Add-in zurückgehalten.
    Aufgabe("addin-umstieg", "Umstellung der Add-ins prüfen",
            abnahme._addin_umstieg, "/setup#addin-knopf", seit="1.19.0-beta.2"),
    # Gleiches für das Knopf-Add-in — bis v1.12.85 nur als Warnung je Postfach.
    Aufgabe("addin-knopf-fassung", "Add-in „Meine Abwesenheit & Signatur“ prüfen",
            abnahme._addin_knopf_fassung, "/setup#addin-hochladen", seit="1.12.85"),
    # Add-in „S/MIME-Optionen“: neue Fassung (Fassung 1.1.0.0: Ereignisse, Symbole, Name) — wie die anderen
    # Event-Add-ins bis zur Zustimmung im Admin Center gesperrt.
    Aufgabe("addin-senden-fassung", "Add-in „S/MIME-Optionen“ prüfen",
            abnahme._addin_senden_fassung, "/setup#addin-hochladen", seit="1.15.147"),
    # Prüfung beim Senden eingeschaltet, aber das Add-in fehlt im Admin Center.
    Aufgabe("addin-senden-bereitstellen", "Add-in „S/MIME-Optionen“ im Admin Center bereitstellen",
            abnahme._addin_senden_bereitgestellt, "/setup#addin-senden", seit="1.15.105"),
    # Hybrid-Postfächer ohne Verbindung zu Exchange lokal: unvollständiger Aufbau.
    Aufgabe("ews-anbindung", "Verbindung zu Exchange lokal für Hybrid-Postfächer eintragen",
            abnahme._ews_anbindung, "/settings/exchange-lokal#exchange-lokal-ews", dringend=True, seit="1.15.77"),
    # Mehrere Exchange-Organisationen: Postfach ohne Nachweis, in welcher es liegt — kein Zugriff bis dahin.
    Aufgabe("ews-zuordnung", "Hybrid-Postfächer einer Exchange-Organisation zuordnen",
            abnahme._ews_zuordnung, "/settings/exchange-lokal#exchange-lokal-ews"),
    # Management Scope des EWS-Dienstkontos (Exchange lokal) — das Gateway kann
    # ihn nicht selbst erweitern; bis v1.12.85 nur als Fehler je Postfach.
    Aufgabe("ews-bereich", "EWS-Zugriff auf Hybrid-Postfächer erweitern",
            abnahme._ews_bereich, "/settings/exchange-lokal#ews-bereich", seit="1.12.85"),
    # Gruppe des EWS-Dienstkontos (seit v1.12.92): Soll ↔ Ist der Mitglieder —
    # mit ausgeschalteter automatischer Pflege die einzige Meldung.
    Aufgabe("ews-gruppe", "Gruppe des EWS-Dienstkontos abgleichen",
            abnahme._ews_gruppe, "/settings/exchange-lokal#ews-bereich"),
    # Neues Dienstkonto aus der Einrichtung: erst nach bestandener Prüfung wirksam
    # (seit v1.12.96) — bis dahin ein offener Wechsel.
    Aufgabe("ews-kontowechsel", "Neues EWS-Dienstkonto prüfen oder verwerfen",
            abnahme._ews_kontowechsel, "/settings/exchange-lokal#ews-bereich"),
    # Dynamische Gruppen (seit v1.12.98): Schnappschuss älter als 24 h oder nie
    # eingelesen — Mitglieder folgen Entra dann nicht mehr (Gruppen bleiben bestehen).
    Aufgabe("dynamische-gruppen", "Entra für dynamische Gruppen neu einlesen",
            abnahme._dynamische_gruppen_stand, "/mailboxes#interne-gruppen"),
    # Zwei Ebenen mit Festschreiben (v1.12.99): Wo eine Postfach-Wahl bis dahin
    # galt und nun unter einer Gruppen-Regel ruht, entscheidet der Betreiber.
    Aufgabe("richtlinien-ruhend", "Ruhende Zuweisungen nach der Richtlinien-Umstellung prüfen",
            abnahme._richtlinien_ruhend, "/mailboxes#ruhend", seit="1.12.99"),
    # Function-Code der Azure-Wächter kam bis v1.11.63 nur beim Anlegen hinauf.
    Aufgabe("waechter-code", "Bypass-Wächter aktualisieren",
            abnahme._waechter_code, "/settings/betrieb#watchdog", seit="1.11.64"),
    # Eingetragener Key Vault ohne Datenrechte der App: Schlüssel blieben still lokal.
    Aufgabe("key-vault-zugriff", "Key-Vault-Zugriff der App einrichten",
            abnahme._key_vault_zugriff, "/setup#step-keyvault", seit="1.12.4"),
    # Notbetrieb: eine stehengebliebene Kopie oder ein fehlendes Recht fiele
    # sonst erst im Ernstfall auf. Kein `seit` — die Aufgabe entsteht aus dem
    # Zustand, nicht aus einem Update.
    Aufgabe("notbetrieb-bereit", "EXO-Ausfallschutz bereit machen", abnahme._notbetrieb_lokal, "/notbetrieb", seit="1.17.10"),
    # Dateien der Kopie ohne Verschlüsselung (Altbestand vor v1.17.9, nie eingerichtet): Vertraulichkeit, daher dringend.
    # Gesperrt (nach jedem Neustart) oder Passphrase nie bestätigt: im Ernstfall wäre die Kopie nicht lesbar.
    # Läuft eine Debug-Aufzeichnung, sieht der Admin es überall (Banner); sie endet von selbst.
    Aufgabe("debug-aufzeichnung", "Debug-Aufzeichnung beenden: Sie hält Mails im Arbeitsspeicher fest",
            abnahme._debug_aufzeichnung, "/debug#obs-aufzeichnung", dringend=True),
    Aufgabe("notbetrieb-passphrase", "Passphrase für die Kopie des EXO-Ausfallschutzes eingeben und bestätigen",
            abnahme._notbetrieb_passphrase, "/notbetrieb#nb-verschl-karte", dringend=True, seit="1.17.21"),
    # Schlüsseldatei fehlt bei entsperrter Kopie (nach dem nächsten Neustart verloren), verschlüsselte Reste ohne
    # Schlüssel, oder Kopie passt nicht zum Schlüssel: dringend, sonst geht im Notfall Post verloren.
    # Titel ohne Weg: Der richtige Schritt hängt am Zustand und steht im Text der Prüfung (GEFAHR).
    Aufgabe("notbetrieb-kopie-lesbar", "Kopie des EXO-Ausfallschutzes wieder sichern",
            abnahme._notbetrieb_kopie_lesbar, "/notbetrieb#nb-verschl-karte", dringend=True, seit="1.20.0-beta.15"),
    Aufgabe("notbetrieb-kopie-verschluesselt", "Kopie des EXO-Ausfallschutzes verschlüsseln",
            abnahme._notbetrieb_kopie_verschluesselt, "/notbetrieb#nb-verschl-karte", dringend=True, seit="1.17.20"),
    # Teams-Apps: neue Paketfassung, im Katalog noch die alte. Aus dem
    # Zustand, ohne `seit`.
    Aufgabe("teams-katalog-signatur", "Teams-App „Meine Abwesenheit & Signatur“ im Katalog aktualisieren",
            abnahme._teams_katalog_signatur, "/setup#teams-app-schalter"),
    Aufgabe("teams-katalog-notfall", "Teams-App „Notfall-Mail“ im Katalog aktualisieren",
            abnahme._teams_katalog_notfall, "/notbetrieb#nb-teams-app"),
    # Direktversand an, aber keine (bestandene) tägliche Probe: ob Post ankommt, weiss niemand.
    Aufgabe("direktversand-probe", "Tägliche Probe für „Selbst zustellen“ einrichten",
            abnahme._direktversand_probe,
            "/settings/routing#direktversand-probe", seit="1.12.31"),
    # Kalender-Ausnahme an „SMIME Signed Inbound“: bestehende Regeln neu schreiben.
    Aufgabe("smime-regeln", "S/MIME-Eingangsregeln aktualisieren",
            abnahme._smime_regeln_stand, "/setup#step-smime", seit="1.12.34"),
    # Auto-Antwort-Ausnahme kam mit v1.9.88 nur an neue Routing-Regeln:
    # Abwesenheitsnotizen älterer Installationen scheitern am Gateway-Rückweg.
    Aufgabe("regel-auto-ausnahme", "Auto-Antwort-Ausnahme an den Routing-Regeln ergänzen",
            abnahme._regel_auto_ausnahme, "/setup#exo-auto-ausnahme",
            seit="1.12.39", laeuft=_auto_ausnahme_laeuft),
    # Eine fremde Regel mit StopRuleProcessing vor den Gateway-Regeln hält Post vom Gateway fern (regel_vorrang.py).
    Aufgabe("regel-vorrang", "Fremde Transportregel steht vor den Gateway-Regeln",
            abnahme._regel_vorrang, "/setup#exo-auto-ausnahme", dringend=True, seit="1.20.0-beta.63"),
    # Name geändert, Exchange nicht: Das Gateway findet seine Regel nicht mehr.
    Aufgabe("gateway-name", "Gateway-Name passt nicht zu den Objekten in Exchange",
            abnahme._gateway_name_passt, "/settings#gateway-name-karte", dringend=True,
            seit="1.17.201", laeuft=_auto_ausnahme_laeuft),
    # Von SMTP auf einen Graph-Modus umgestellt: Der Eingangs-Connector steht noch in Exchange.
    Aufgabe("eingang-connector-altlast", "Nicht mehr gebrauchten Eingangs-Connector entfernen",
            abnahme._eingang_connector_altlast, "/setup#exo-eingang-connector",
            seit="1.17.198", laeuft=_eingang_connector_laeuft),
    # Zurück auf SMTP, und der Connector fehlt: Die Post käme nicht mehr zu Exchange zurück.
    Aufgabe("eingang-connector-fehlt", "Eingangs-Connector in Exchange in Ordnung bringen",
            abnahme._eingang_connector_fehlt, "/setup#step-7", dringend=True, laeuft=_eingang_connector_laeuft),
)



def _update_aufgabe() -> dict | None:
    """„Update auf v… verfügbar“ aus der letzten Update-Prüfung. Bewusst keine Prüfung der Abnahme: Eine ältere
    Fassung ist kein Mangel der Einrichtung."""
    import config
    import update_stand
    neu = update_stand.verfuegbar()
    if not neu:
        return None
    p = {"befund": f"Du hast v{config.VERSION}. Was sich ändert, steht dort unter „Was ist neu?“."}
    return {"kennung": "update", "titel": f"Update auf v{neu} verfügbar", "laeuft": False,
            "befund": p["befund"], "zu_tun": "", "link": "/settings/betrieb#update", "link_text": "Zum Update",
            "banner": False, "dringend": False, "seit": "", "anlass": "", "stempel": _stempel(p)}


_TTL_S = 10
_zwischen: tuple[float, list[dict]] | None = None


def _eingerichtet() -> bool:
    """Vor der Einrichtung ist der Assistent die Aufgabenliste — sonst stünde
    auf jeder Seite „kein Zertifikat“, bevor es eins geben kann."""
    import config
    import settings_store
    return bool((config.TENANT_ID or settings_store.get("TENANT_ID"))
                and (config.CLIENT_ID or settings_store.get("CLIENT_ID")))


def _stempel(punkt: dict) -> str:
    """Kurzer Fingerabdruck des Befunds. Ein ausgeblendetes Banner kommt
    wieder, sobald sich der Befund ändert (etwa: mehr Schlüssel im Klartext)."""
    return hashlib.sha256(punkt.get("befund", "").encode()).hexdigest()[:10]


# Aufgaben je Outlook-Add-in, in der Reihenfolge des Hochladens
_JE_ADDIN = {"verfassen": ("addin-fassung", "addin-bereitstellen"), "senden": ("addin-senden-fassung", "addin-senden-bereitstellen"),
             "knopf": ("addin-knopf-fassung",)}


def addins_offen() -> dict[str, str]:
    """{Art: Fassung im Gateway} der Add-ins, die hochzuladen sind; dieselben Prüfungen wie die Aufgabe."""
    if not _eingerichtet():
        return {}
    arten = {p.get("hochladen") for a in AUFGABEN if a.kennung in {k for v in _JE_ADDIN.values() for k in v}
             and (p := a.pruefung())["zustand"] == abnahme.OFFEN}
    return {art: str(abnahme._addin_stand(art).get("version") or "") for art in _JE_ADDIN if art in arten}


def addin_namen(arten: list[str]) -> str:
    """„Signatur einfügen“ und „S/MIME-Optionen“, wie sie nach dem Hochladen heißen."""
    import html

    import addin_umstieg
    from webui.routen.addin import _manifest_texte
    t = _manifest_texte(gen=addin_umstieg.MANIFEST_GENERATION)
    namen = [f"„{html.unescape(t['name_' + art])}“" for art in arten]
    return " und ".join(filter(None, [", ".join(namen[:-1]), namen[-1]]))


def _addins_buendeln(liste: list[dict]) -> list[dict]:
    """Outlook-Add-ins hochzuladen ist EIN Vorgang mit einer Anmeldung, also eine Aufgabe, samt Banner. Was sich nicht durch
    Hochladen löst (etwa: nicht allen zugewiesen), bleibt eine eigene Aufgabe. Die Teams-App hat eine eigene Anmeldung und
    kommt danach an die Reihe, sonst stünden zwei Apps mit demselben Namen nebeneinander."""
    arten = [art for art in _JE_ADDIN if any(x.get("hochladen") == art for x in liste)]
    if not arten:
        return liste
    import addin_hinweis
    import addin_umstieg
    import addin_verteilung
    mehrere = len(arten) > 1
    spaet = addin_hinweis.ueberfaellig()
    befund = (f"Im Admin Center fehlt die aktuelle Fassung von {addin_namen(arten)}. Nach dem Hochladen übernimmt Outlook sie innerhalb von "
              f"bis zu {addin_verteilung.STUNDEN} Stunden; bis dahin arbeiten die bisherigen weiter.")
    if addin_umstieg.gesperrt():
        befund += f" {addin_namen(['knopf'])} folgt danach, das Gateway meldet sich."
    weg = {k for art in arten for k in _JE_ADDIN[art]} | {"teams-katalog-signatur"}
    return [{"kennung": "addins-hochladen", "titel": "Neue Outlook-Add-ins hochladen" if mehrere else "Neues Outlook-Add-in hochladen",
             "laeuft": False, "befund": befund, "zu_tun": "Du meldest dich dabei einmal als globaler Administrator an.",
             "link": "/setup#addin-hochladen", "link_text": "Hochladen", "banner": True, "dringend": spaet, "seit": "", "anlass": "",
             "stempel": _stempel({"befund": befund + ("!" if spaet else "")}), "hochladen": ""}] + [x for x in liste if x["kennung"] not in weg]


def offene() -> list[dict]:
    """Alle offenen Aufgaben, dringende zuerst. Eine gescheiterte Prüfung
    erscheint als offene Aufgabe — still verschwinden darf sie nicht."""
    global _zwischen
    jetzt = time.monotonic()
    if _zwischen and jetzt - _zwischen[0] < _TTL_S:
        return _zwischen[1]
    liste: list[dict] = []
    if _eingerichtet():
        for a in AUFGABEN:
            try:
                p = a.pruefung()
            except Exception as exc:                  # noqa: BLE001
                log.warning("Aufgabe %s: Prüfung gescheitert: %s", a.kennung, exc)
                p = {"name": a.kennung, "zustand": abnahme.UNBEKANNT,
                     "befund": f"Prüfung gescheitert: {str(exc)[:120]}", "zu_tun": ""}
            if p["zustand"] not in (abnahme.OFFEN, abnahme.UNBEKANNT):
                continue
            try:
                laeuft = bool(a.laeuft and a.laeuft())
            except Exception:                         # noqa: BLE001 — dann eben „offen“
                laeuft = False
            liste.append({"kennung": a.kennung, "titel": a.titel, "laeuft": laeuft,
                          "befund": p.get("befund", ""), "zu_tun": p.get("zu_tun", ""),
                          "link": a.link, "link_text": a.link_text, 
                          # „Unbekannt“ (noch nicht geprüft) ist kein Anlass für ein Banner ohne Dringlichkeit.
                          "banner": a.banner and p["zustand"] == abnahme.OFFEN, "dringend": a.dringend, "seit": a.seit,
                          # Wiederkehrende Aufgaben (neue Add-in-Fassung) nennen ihren
                          # tatsächlichen Anlass statt „seit v…“, das wie die Ursache wirkt.
                          "anlass": p.get("anlass", ""),
                          "stempel": _stempel(p), "hochladen": p.get("hochladen", "")})
        update = _update_aufgabe()
        if update:
            liste.append(update)
    liste = _addins_buendeln(liste)
    liste.sort(key=lambda x: not x["dringend"])
    _zwischen = (jetzt, liste)
    return liste


def vergessen() -> None:
    """Zwischenspeicher leeren — nach einer Änderung, die eine Aufgabe erledigt."""
    global _zwischen
    _zwischen = None
