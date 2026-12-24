"""Jede Route hat eine Anmeldeprüfung — oder steht hier mit Begründung.

WOFÜR
-----
`app.py` wird in Routenmodule aufgeteilt. Beim Verschieben eines Endpunkts
kann seine Wache (`Depends(_check_auth)` / `Depends(_require_admin)`)
verlorengehen: eine Zeile im Funktionskopf, die man beim Umsortieren übersieht.
Die Route funktioniert danach weiterhin — sie ist nur für jeden offen.

Ein Beispiel für die Tragweite: `/api/backup/download` gibt den **gesamten
Datenbestand** heraus — Einstellungen mit dem Anmeldegeheimnis, private
Schlüssel, Postfachkonfiguration. Ohne diesen Test fiele das Entfernen seiner
Wache keinem anderen Test auf.

`tests/test_seiten.py` prüft zwar auf Anmeldung, aber nur an zwei Stichproben
(`/settings`, `/api/mailboxes`). Eine Stichprobe erwischt genau die Route
nicht, die man gerade angefasst hat.

WIE GEPRÜFT WIRD
----------------
Nicht über HTTP-Aufrufe, sondern über FastAPIs Abhängigkeitsbaum
(`route.dependant`). Das ist genauer: Ein Aufruf ohne Anmeldung kann auch aus
anderen Gründen 401 liefern, und eine Route mit kaputter Wache könnte zufällig
403 werfen. Hier wird direkt gefragt: *hängt an dieser Route eine der beiden
Wachen?*

WENN DIESER TEST FEHLSCHLÄGT
----------------------------
Entweder fehlt eine Wache — dann ist es ein Fehler, und zwar ein
sicherheitsrelevanter. Oder die Route ist absichtlich offen — dann gehört sie
unten eingetragen, MIT Begründung. Nie kommentarlos ergänzen: Der Wert dieser
Liste liegt darin, dass jeder Eintrag einmal durch die Hand gegangen ist.
"""
from __future__ import annotations

import pytest


# Absichtlich ohne `Depends`-Wache. Der Schlüssel ist der Routenpfad, der Wert
# die Begründung — sie steht hier, damit sie beim nächsten Umbau mitgelesen wird.
ERLAUBT_OHNE_ANMELDUNG: dict[str, str] = {
    # ── Die Anmeldung selbst. Eine Wache davor wäre ein Zirkelschluss.
    "/auth/login":            "Anmeldeformular",
    "/auth/local":            "Anmeldung mit örtlichem Kennwort",
    "/auth/logout":           "Abmelden",
    "/auth/callback":         "Rückweg vom Anmeldedienst",
    "/auth/id-callback":      "Rückweg des Implicit-id_token-Logins (Nutzer noch nicht angemeldet; das Token wird IM Handler signaturgeprüft)",
    "/auth/login/microsoft":  "Beginn der Entra-Anmeldung",
    "/api/auth/sso-url":      "Adresse für den Anmeldedialog des Add-ins",

    # ── Prüft die Anmeldung SELBST im Rumpf, nicht per Depends.
    "/log/stream":  "eigene Token-Prüfung (_check_log_token) — 401 bei ungültigem Token",
    "/setup":       "prüft Sitzung/Basic im Rumpf; leitet Nichtangemeldete zur Anmeldung",
    "/api/watchdog/heartbeat": "eigene Token-Prüfung (X-Watchdog-Token) — 401 bei falschem Token",
    "/api/whoami":  "gibt für Nichtangemeldete ausdrücklich Nullwerte zurück, kein Geheimnis",
    "/favicon.ico": "Symbol der Seite; Browser fragen es vor jeder Anmeldung an",
    "/self/hilfe": "Infoseite für Mitarbeiter, ohne Daten; wer eine Mail nicht einordnen kann, soll sich nicht anmelden müssen",
    "/self/rechtliches": "Datenschutz/Nutzung der Self-Service-App; der Store verlinkt sie vor dem Hinzufügen",

    # ── Nachrichtenportal: richtet sich an externe Empfänger OHNE Konto.
    #    Der Zugang hängt am Merkmal in der Adresse und an der Einmalkennzahl.
    "/portal/{token}":              "Portalseite, Zugang über das Merkmal in der Adresse",
    "/portal/logo":                 "Branding-Logo, öffentlich (auch aus Mails referenziert)",
    "/api/portal/message/{token}":  "Nachricht abrufen, Zugang über Merkmal + Einmalkennzahl",
    "/api/portal/otp/{token}":      "Einmalkennzahl anfordern",
    "/api/portal/verify/{token}":   "Einmalkennzahl prüfen",
    "/api/portal/reply/{token}":    "Antwort des externen Empfängers",
    "/api/portal/read/{token}":     "Lesebestätigung",

    # ── S/MIME-Selbstbedienung: der Postfachinhaber hat kein Verwaltungskonto.
    "/smime/renew/{token}":      "Selbstbedienungsseite, Zugang über Einmalmerkmal",
    "/api/smime/renew/{token}":  "Hochladen des Zertifikats, Zugang über Einmalmerkmal",
    # ── Einwilligung des Postfachinhabers (einwilligung.py): Link aus seiner
    #    Mail, Zugang über einmaliges Merkmal (nur als Hash gespeichert). GET
    #    zeigt nur an, zugestimmt wird per POST.
    "/einwilligung/{token}":     "Zustimmung des Postfachinhabers, Zugang über Einmalmerkmal",
    "/erneuerung/abwahl/{token}": "Automatische Verlängerung abwählen, Zugang über Merkmal aus der Ankündigung",

    # ── Outlook-Add-in: wird aus Outlook heraus geladen, Signaturen sind nicht
    #    vertraulich. Die Zuordnung zum Postfach unter /api/addin/* prüft sehr wohl.
    "/addin/manifest.xml":    "Manifest, muss für Outlook anonym erreichbar sein",
    "/addin/lokal/manifest.xml":  "Manifest für Exchange lokal; New-App -Url lädt es ohne Anmeldung",
    "/addin/compose":         "Aufgabenleiste, meldet sich selbst über den Dialog an",
    "/addin/function":        "Funktionsdatei des Add-ins",
    "/addin/auth-complete":   "Abschlussseite des Anmeldedialogs",
    "/addin/auth-complete-teams": "Abschlussseite des Anmeldefensters im Tab (TeamsJS)",
    "/addin/teams-app.zip":   "App-Paket für Integrierte Apps; enthält wie manifest.xml nichts Geheimes",
    "/addin/icon/{size_str}": "Symbol des Add-ins",
    "/addin/bild/v2/verfassen/{datei}": "Symbol des Verfassen-Add-ins unter der versionierten Adresse; öffentlich wie die übrigen Symbole, keine Geheimnisse",
    "/addin/symbol/{name}/{datei}": "Symbol eines Knopfes oder einer Gruppe des Add-ins; öffentlich wie die übrigen Symbole, enthält keine Geheimnisse",
    # Verfassen-Add-in (Start-Ereignis): Manifest, Laufzeit und Freigabeliste
    # lädt Outlook anonym. Der Signatur-Endpunkt prüft statt einer Sitzung ein
    # Bearer-Token (sso.verify_access_token) — die Adresse kommt aus dem Token.
    "/addin/verfassen/manifest.xml":  "Manifest des Verfassen-Add-ins",
    "/addin/verfassen/laufzeit.html": "Ereignis-Laufzeit (OWA/neues Outlook)",
    "/addin/verfassen/laufzeit.js":   "Ereignis-Skript mit MSAL, enthält keine Geheimnisse",
    "/addin/verfassen/g2/laufzeit.html": "wie /addin/verfassen/laufzeit.html, für Manifest-Generation 2",
    "/addin/verfassen/g2/laufzeit.js":   "wie /addin/verfassen/laufzeit.js, für Manifest-Generation 2",
    "/.well-known/microsoft-officeaddins-allowed.json": "Freigabeliste für SSO in Classic Outlook",
    "/api/addin/verfassen/signatur":  "Prüft ein Entra-Zugriffstoken statt einer Sitzung",
    "/api/addin/senden/laufzeit":     "Prüft ein Entra-Zugriffstoken statt einer Sitzung",
    "/api/addin/senden/optionen":     "Prüft ein Entra-Zugriffstoken bzw. die Exchange-Identität; die Adresse stammt aus der Anmeldung, nie aus einem Parameter",
    "/api/addin/info":                "Prüft Entra-Zugriffstoken, Exchange-Identität oder Sitzung wie /api/addin/senden/optionen; die Adresse stammt aus der Anmeldung, nie aus einem Parameter",
    "/api/addin/verfassen/zertifikate": "Prüft ein Entra-Zugriffstoken statt einer Sitzung; nur Zustände, 20 Adressen je Aufruf, 60 je Minute",
    "/addin/senden/manifest.xml":        "Add-in-Manifest „Senden & S/MIME“, öffentlich wie die anderen Manifeste; enthält keine Geheimnisse",
    "/addin/senden-test/manifest.xml":   "Testkopie des Manifests „Senden & S/MIME“ (nur Kennung und Name anders), öffentlich wie dieses; enthält keine Geheimnisse",
    "/addin/senden/laufzeit.html":       "Laufzeitseite des Add-ins „Senden & S/MIME“; enthält keine Geheimnisse",
    "/addin/senden/laufzeit.js":         "Laufzeit-Skript des Add-ins „Senden & S/MIME“; enthält keine Geheimnisse",
    "/addin/senden/optionen":            "Platzhalterseite des Aufgabenbereichs „S/MIME-Optionen“; enthält keine Geheimnisse",
    "/api/addin/senden/einstellung":     "liefert nur den Schalter SENDEN_PRUEFUNG_AKTIV (Wahrheitswert) an den Handler beim Senden; muss anonym und in unter 3 s antworten",
    "/addin/probe-senden/manifest.xml":  "Diagnose-Add-in, nur mit Umgebungsvariable (sonst 404); enthält keine Geheimnisse",
    "/addin/probe-senden/laufzeit.html": "Diagnose-Add-in, nur mit Umgebungsvariable (sonst 404)",
    "/addin/probe-senden/laufzeit.js":   "Diagnose-Add-in, nur mit Umgebungsvariable (sonst 404); enthält keine Geheimnisse",
    "/api/addin/probe-senden/ergebnis":  "Diagnose-Add-in meldet Client und Ergebnis ins Protokoll; nur mit Umgebungsvariable, gekürzt, 60 je Stunde",
    "/api/addin/meldung":             "Fehlerbericht aus Outlook ins Protokoll — auch ohne Anmeldung (gescheiterter Token-Abruf ist selbst eine Ursache); gekürzt, begrenzt je Absender und Stunde",
    "/api/addin/senden/zaehler":     "Ereigniszähler des Senden-Add-ins aus Outlook — auch ohne Anmeldung (Handler ohne Dialog); nur Zähler je Ereignis und Client, bekannte Namen, Obergrenze je Minute für das ganze Gateway",
    "/addin/tab/sitzung":             "Ist die stille Anmeldung von Tab und Aufgabenbereich: prüft ein Entra-Zugriffstoken (NAA) "
                                        "oder ein Exchange-Identitätstoken (nur Hybrid-Nutzer), vergibt nur ROLE_SELF",
    # Self-Service-SEITE: öffentliches HTML wie /addin/compose — die Navigation
    # kann keinen Auth-Header mitgeben, die Identität klärt das JS über die
    # /api/self/*-Endpunkte (die hängen an _require_self).
    "/self":                  "Self-Service-Seite, meldet sich über die API an",

    # ── Notbetrieb-Webmail (webui/routen/notfall.py): Mitarbeiter haben im
    #    Störfall keine Gateway-Sitzung. Die Seite ist nur die Hülle; alle
    #    Daten hängen an notfall._benutzer (eigene Wache, siehe _wachen()).
    "/notfall":          "Hülle des Notbetrieb-Webmails, meldet sich über /notfall/anmelden an",
    "/notfall/anmelden": "LDAP-Anmeldung am lokalen AD, gedrosselt je Name und Quelle",
    "/notfall/abmelden": "löscht nur das eigene Sitzungs-Cookie",
    "/notfall/anmelden/faktor": "zweiter Anmeldeschritt: signierter Vorgang (5 min) aus geprüftem Kennwort, "
                                "Code gedrosselt und hart gesperrt (notbetrieb_faktor)",
    "/notfall/einrichten": "Hülle der Einrichtungsseite; Daten hängen an notfall._entra_postfach",
    "/notfall/app.webmanifest": "Manifest der Homescreen-App: Name, Symbole, Startadresse — keine Daten",
    "/notfall/anmelden/passkey/optionen": "zweiter Anmeldeschritt mit Passkey: signierter Vorgang (5 min) aus "
                                          "geprüftem Kennwort, Herausforderung gilt einmal",
    "/notfall/anmelden/passkey": "zweiter Anmeldeschritt mit Passkey: signierter Vorgang, Signatur geprüft, "
                                 "gedrosselt und hart gesperrt (notbetrieb_faktor)",

    # ── Betrieb
    "/health": "Gesundheitsprüfung für Container und Überwachung",
    "/api/csp-bericht": "CSP-Verstoßberichte senden Browser ohne Sitzung; nur Zähler, "
                        "begrenzt in csp_berichte.merken()",
}


def _wachen():
    # _require_self ist eine vollwertige Wache (verlangt eine gültige Sitzung,
    # scopt auf das eigene Postfach) — nur eben keine Admin-Wache. Routen, die
    # ausschliesslich daran hängen, sind also NICHT ungeschützt.
    # notfall._benutzer: Sitzung des Notbetrieb-Webmails (signiertes Cookie aus
    # der LDAP-Anmeldung); Rechte je Postfach prüft die Route zusätzlich.
    from webui.deps import _check_auth, _require_admin, _require_self
    # notfall._entra_postfach: Bescheinigung einer frischen, vollständig
    # geprüften Entra-Anmeldung (15 min, nur /notfall) — fürs Einrichten.
    from webui.routen.notfall import _benutzer, _entra_postfach
    return {_check_auth, _require_admin, _require_self, _benutzer, _entra_postfach}


def _hat_wache(dependant, wachen, tiefe: int = 0) -> bool:
    """Hängt an dieser Route eine der Wachen — auch mittelbar?

    `_require_admin` hängt seinerseits an `_check_auth`; ausserdem können
    Abhängigkeiten verschachtelt sein. Die Tiefenbegrenzung schützt vor einem
    Zyklus, den FastAPI zwar nicht bauen sollte, der hier aber sonst zu einer
    Endlosschleife im Testlauf würde.
    """
    if tiefe > 8:
        return False
    if getattr(dependant, "call", None) in wachen:
        return True
    return any(_hat_wache(u, wachen, tiefe + 1)
               for u in getattr(dependant, "dependencies", []))


def _alle_routen():
    """Routen der Anwendung UND der eingebundenen Module.

    Dieselbe Notwendigkeit wie in `test_routes.py`: Ab FastAPI 0.139 kopiert
    `include_router()` die Routen nicht mehr nach `app.routes`. Ohne den Umweg
    über `ROUTENMODULE` prüfte diese Datei genau die ausgelagerten Routen NICHT
    — also die, bei denen der Fehler entsteht.
    """
    from webui.app import app, ROUTENMODULE
    routen = list(app.routes)
    bekannt = {(getattr(r, "path", None),
                tuple(sorted(getattr(r, "methods", None) or [])))
               for r in routen}
    for modul in ROUTENMODULE:
        for r in modul.router.routes:
            schluessel = (getattr(r, "path", None),
                          tuple(sorted(getattr(r, "methods", None) or [])))
            if schluessel not in bekannt:
                routen.append(r)
                bekannt.add(schluessel)
    return [r for r in routen
            if getattr(r, "path", None) and getattr(r, "dependant", None)]


def test_es_werden_ueberhaupt_routen_geprueft():
    """Ohne diese Prüfung wäre der Test grün, sobald die Aufzählung leerläuft."""
    assert len(_alle_routen()) > 150, "Routenaufzählung liefert zu wenig — stimmt sie noch?"


def test_jede_route_hat_eine_wache_oder_eine_begruendung():
    wachen = _wachen()
    offen = sorted({r.path for r in _alle_routen()
                    if not _hat_wache(r.dependant, wachen)})
    unerlaubt = [p for p in offen if p not in ERLAUBT_OHNE_ANMELDUNG]
    assert not unerlaubt, (
        "Diese Routen haben KEINE Anmeldeprüfung und stehen nicht in der "
        "Ausnahmeliste:\n  " + "\n  ".join(unerlaubt)
        + "\n\nEntweder fehlt `Depends(_check_auth)` bzw. `Depends(_require_admin)` "
          "— beim Verschieben leicht passiert —, oder die Route ist absichtlich "
          "offen. Dann in ERLAUBT_OHNE_ANMELDUNG eintragen, MIT Begründung.")


def test_ausnahmeliste_enthaelt_nichts_verwaistes():
    """Gegenrichtung: eine Ausnahme für eine Route, die es nicht mehr gibt oder
    die inzwischen eine Wache hat, ist Altlast.

    Ohne diese Prüfung wüchse die Liste nur noch — und mit ihr die Zahl der
    Pfade, für die der Test schweigt.
    """
    wachen = _wachen()
    offen = {r.path for r in _alle_routen()
             if not _hat_wache(r.dependant, wachen)}
    verwaist = sorted(p for p in ERLAUBT_OHNE_ANMELDUNG if p not in offen)
    assert not verwaist, (
        "Diese Einträge in ERLAUBT_OHNE_ANMELDUNG sind überflüssig — die Route "
        "gibt es nicht mehr oder sie hat inzwischen eine Wache:\n  "
        + "\n  ".join(verwaist) + "\n\nBitte austragen.")


# Was die Rolle `editor` (in der Oberfläche: „Signatur-Editor") darf.
# Alles andere verlangt die Verwaltungsrolle.
#
# ⚠️ Festgelegt: Signaturen lesen und schreiben, Vorlagen erstellen und
# bearbeiten — sonst nichts. Ausdrücklich NICHT dazu gehören:
#
#   /api/mailboxes                  Betriebssicht auf alle Postfächer (S/MIME-
#                                   Zustand, Zustellzustand, Buchungsdaten).
#                                   Ersetzt durch /api/mailboxes/namen.
#   /api/settings/template-policies welche Vorlage für welches Postfach gilt —
#                                   das ist Zuweisung, nicht Vorlagenbau
#   /api/test-mail                  verschickt echte Mail mit frei wählbarem
#                                   Absender; für den Editor genügt die Vorschau
#   /api/smime/sammel/lauf          Zertifikatsbestellung, nicht Signaturen
#   /api/smime/sammel/postfaecher   dito
#   /api/smime/hub-order/{email}    dito
#
# Die Frage ist nicht, ob etwas harmlos ist („reine Anzeige"), sondern ob es
# zur Rolle gehört.
#
# Abgeleitet aus der erklärten Absicht — Vorlagen und Inhalte pflegen — und
# abgeglichen mit den Endpunkten, die `template_editor.html` und `preview.html`
# tatsächlich aufrufen. Wer hier etwas einträgt, gibt einem Editor Zugriff;
# das ist der Grund, warum die Liste vollständig aufgezählt ist statt über ein
# Präfix zu raten.
EDITOR_DARF: dict[str, str] = {
    "/template":                        "Editor-Seite (ansehen und speichern)",
    "/preview":                         "Vorschauseite",
    "/richtlinienergebnis":             "Richtlinienergebnis je Postfach (nur ansehen)",
    "/api/richtlinienergebnis":         ("Daten dafür — dieselbe Auskunft, die bis v1.12.109 "
                                         "die Editor-Vorschau gab"),
    "/api/templates":                   "Liste der Vorlagen",
    "/api/templates/{name}":            "Vorlage löschen",
    "/api/templates/{name}/meta":       "Baukasten-Daten lesen und speichern",
    "/api/templates/{name}/kind":       "Art einer Vorlage setzen (wie beim Baukasten-Speichern)",
    "/api/templates/{name}/parse":      "Quelltext in Bausteine zerlegen",
    "/api/templates/textfassung":       "automatische Textfassung im Editor anzeigen",
    "/api/templates/{name}/create":     "Vorlage anlegen",
    "/api/templates/{name}/duplicate":  "Vorlage kopieren",
    "/api/templates/{name}/rename":     "Vorlage umbenennen",
    "/api/templates/{name}/verwendung": "wo die Vorlage benutzt wird, vor dem Löschen (Anzahl der Postfächer, keine Adressen)",
    "/api/templates/import/pruefen":    "Vorlagenpaket prüfen (schreibt nichts)",
    "/api/templates/import":            ("Vorlagen importieren — wer Vorlagen anlegen und "
                                         "überschreiben darf, darf sie auch aus einem Paket übernehmen"),
    "/api/templates/export":            "Vorlagen als ZIP herunterladen",
    "/api/usermails":                   "Liste der Nachrichten an Postfachinhaber",
    "/api/usermails/{schluessel}/standard": ("mitgelieferte Fassung wiederherstellen — "
                                             "wer den Text ändern darf, muss ihn auch "
                                             "zurückholen können"),
    "/api/preview-data":                "Daten für die Vorschau",
    "/api/mailboxes/namen":             ("NUR Adresse und Name — Auswahlfeld der "
                                         "Vorschau. Bewusst nicht /api/mailboxes: "
                                         "das liefert die Betriebssicht"),
    "/":                                "Startseite — leitet Editoren selbst auf /template um",
}


# Was die Rolle `kampagnen` (Kampagnen-Manager) an EIGENEN Routen darf. Alles
# Weitere verlangt die Verwaltung. Ein Signatur-Editor darf hiervon NICHTS —
# `_require_kampagnen` lässt nur admin/kampagnen durch. Vollständig aufgezählt,
# wie EDITOR_DARF; wer hier einträgt, gibt einem Kampagnen-Manager Zugriff.
#
# (Ein Kampagnen-Manager erreicht zusätzlich die EDITOR_DARF-Routen — Vorlagen
# und Vorschau —, weil die nur `_check_auth` verlangen; er baut damit seine
# Banner. Das ist gewollt und steht dort, nicht hier.)
KAMPAGNEN_DARF: dict[str, str] = {
    "/kampagnen":            "Kampagnen-Seite",
    "/api/campaigns":        "Kampagnen lesen und speichern",
    "/api/campaigns/delete": "Kampagne entfernen",
    "/api/campaigns/move":   "Rangfolge der Kampagnen",
    "/api/campaigns/end":    "Laufende Kampagne beenden",
}


def test_nur_die_kampagnen_liste_traegt_die_kampagnen_wache():
    """Genau die Kampagnen-Routen hängen an `_require_kampagnen` (und NICHT an
    `_require_admin`). Eine andere Route mit dieser Wache wäre ein Versehen —
    dann käme ein Kampagnen-Manager irgendwo hin, wo er nicht hingehört."""
    from webui.deps import _require_admin, _require_kampagnen
    kampagnen = sorted({r.path for r in _alle_routen()
                        if _hat_wache(r.dependant, {_require_kampagnen})
                        and not _hat_wache(r.dependant, {_require_admin})})
    unerwartet = [p for p in kampagnen if p not in KAMPAGNEN_DARF]
    assert not unerwartet, (
        "Diese Routen tragen die Kampagnen-Wache, stehen aber nicht in "
        "KAMPAGNEN_DARF:\n  " + "\n  ".join(unerwartet))
    verwaist = [p for p in KAMPAGNEN_DARF if p not in kampagnen]
    assert not verwaist, (
        "Diese Einträge in KAMPAGNEN_DARF sind überflüssig — die Route gibt es "
        "nicht mehr oder sie trägt die Wache nicht:\n  " + "\n  ".join(verwaist))


def test_nur_die_editor_liste_kommt_ohne_verwaltungsrolle_aus():
    """Alles ausserhalb von EDITOR_DARF verlangt `_require_admin`.

    Die Rolle `editor` ist für die Pflege von Vorlagen und Inhalten gedacht.
    `Depends(_check_auth)` ist beim Schreiben eines Endpunkts der kürzere und
    naheliegendere Weg; ohne Prüfung fiele niemandem auf, dass damit diese
    Rolle mitgemeint ist — etwa für `POST /api/restart`, `/api/config/import`,
    `/api/setup/change-password`, `/api/smime/key-password` oder eine
    kostenpflichtige Zertifikatsbestellung.
    """
    from webui.deps import _check_auth, _require_admin, _require_kampagnen
    # Ein Editor erreicht NUR Routen mit reiner `_check_auth`-Wache — nicht die
    # der Verwaltung (`_require_admin`) UND nicht die der Kampagnen-Rolle
    # (`_require_kampagnen` lässt nur admin/kampagnen). Letztere stehen in
    # KAMPAGNEN_DARF und werden hier ausgenommen.
    nur_auth = sorted({r.path for r in _alle_routen()
                       if _hat_wache(r.dependant, {_check_auth})
                       and not _hat_wache(r.dependant, {_require_admin})
                       and not _hat_wache(r.dependant, {_require_kampagnen})})
    unerwartet = [p for p in nur_auth if p not in EDITOR_DARF]
    assert not unerwartet, (
        "Diese Routen kommen ohne Verwaltungsrolle aus, stehen aber nicht in "
        "EDITOR_DARF:\n  " + "\n  ".join(unerwartet)
        + "\n\nEntweder `Depends(_check_auth)` durch `Depends(_require_admin)` "
          "ersetzen, oder — falls ein Signatur-Editor das können SOLL — oben "
          "eintragen. Eintragen heisst: Editoren dürfen das danach.")


def test_editor_liste_enthaelt_nichts_verwaistes():
    """Gegenrichtung — sonst verrottet die Liste wie jede Ausnahmeliste."""
    from webui.deps import _check_auth, _require_admin
    nur_auth = {r.path for r in _alle_routen()
                if _hat_wache(r.dependant, {_check_auth})
                and not _hat_wache(r.dependant, {_require_admin})}
    # Ohne Wache = steht in ERLAUBT_OHNE_ANMELDUNG, gehört nicht hierher.
    ohne = {r.path for r in _alle_routen() if not _hat_wache(r.dependant, _wachen())}
    verwaist = sorted(p for p in EDITOR_DARF if p not in nur_auth and p not in ohne)
    assert not verwaist, (
        "Diese Einträge in EDITOR_DARF sind überflüssig — die Route gibt es "
        "nicht mehr oder sie verlangt inzwischen die Verwaltungsrolle:\n  "
        + "\n  ".join(verwaist))


@pytest.mark.parametrize("pfad", [
    "/api/restart",
    "/api/config/import",
    "/api/config/export",
    "/api/setup/change-password",
    "/api/smime/key-password",
    "/api/smime/renewal/initiate/{email}",
    "/api/mailboxes/save",
    "/api/admin-users",
    "/api/audit/events",
    "/api/audit/suche",
    "/mails",
    "/api/system/log-tail",
    "/settings",
])
def test_besonders_folgenreiche_routen_sind_der_verwaltung_vorbehalten(pfad):
    """Namentlich festgehalten, was ein Signatur-Editor keinesfalls können darf.

    Die Liste oben prüft das bereits der Struktur nach. Diese Fälle stehen
    zusätzlich mit Namen da, weil sie die teuersten sind: Dienst neu starten,
    Konfiguration einspielen oder ausleiten, Kennwörter ändern, eine
    kostenpflichtige Bestellung auslösen, die Verteilerliste umschreiben,
    Postverkehr einsehen. Wer eine davon lockert, soll das an einem Test
    scheitern sehen, der ihren Namen trägt — nicht an einer Sammelprüfung.
    """
    from webui.deps import _require_admin
    treffer = [r for r in _alle_routen() if r.path == pfad]
    assert treffer, f"{pfad} gibt es nicht (mehr) — Test anpassen"
    for r in treffer:
        assert _hat_wache(r.dependant, {_require_admin}), (
            f"{pfad} verlangt NICHT die Verwaltungsrolle")


@pytest.mark.parametrize("pfad", [
    "/api/backup/download",
    "/api/backup/restore",
    "/api/backup/inspect",
    "/backup",
])
def test_sicherungsrouten_verlangen_die_verwaltungsrolle(pfad):
    """Für die Sicherung genügt `_check_auth` NICHT.

    `/api/backup/download` gibt den gesamten Datenbestand heraus, `/restore`
    schreibt ihn zurück. Beides darf die Bearbeiter-Rolle nicht können — und
    der Unterschied zwischen den beiden Wachen ist im Funktionskopf eine
    einzige Vokabel, beim Verschieben also leicht zu verwechseln.
    """
    from webui.deps import _require_admin
    treffer = [r for r in _alle_routen() if r.path == pfad]
    assert treffer, f"{pfad} gibt es nicht (mehr)"
    for r in treffer:
        assert _hat_wache(r.dependant, {_require_admin}), (
            f"{pfad} hängt nicht an _require_admin — "
            f"Bearbeiter könnten den Datenbestand lesen oder überschreiben")
