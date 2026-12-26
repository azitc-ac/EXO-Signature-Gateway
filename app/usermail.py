"""Nachrichten an Postfachinhaber — anpassbar über denselben Baukasten.

WARUM ES DIESE DATEI GIBT
-------------------------
Einige Nachrichten gehen nicht an die Verwaltung, sondern an Menschen, die mit
dem Gateway nichts zu tun haben: an den Postfachinhaber (Zertifikat angekündigt
und fertig, Lesebestätigung des Portals) und an EXTERNE Empfänger (Hinweis auf
eine verschlüsselte Nachricht, Zugangscode). Fest im Quelltext wären sie
deutsch und unveränderlich — in einem Produkt, das fremde Unternehmen
betreiben, deren Belegschaft und deren Geschäftspartner sie lesen.

Faustregel, welche Nachricht hierher gehört: Wer sie liest, kennt das Gateway
nicht. Meldungen an die Verwaltung (Tagesbericht, Ablaufwarnungen, Anmeldungen)
bleiben fest — sie richten sich an den, der das Produkt bedient.

Sie sind deshalb Vorlagen wie jede andere: dieselben Dateien, derselbe Editor,
dieselben Bausteine. Nur ein Feld unterscheidet sie, `kind: "usermail"`.

⚠️ WARUM DAS TYPFELD UND NICHT BLOSS EIN NAME
---------------------------------------------
Vorlagen liegen alle in einem Verzeichnis, und die Zuweisungslisten der
Postfächer lesen dieses Verzeichnis. Ohne Unterscheidung liesse sich eine
Nachricht an die Belegschaft einem Postfach als **Signatur** zuweisen — und
umgekehrt eine Signatur als Nachricht verschicken. Beides wäre ein Klick.
`kind` trennt das an der Wurzel, statt sich auf Namenskonventionen zu verlassen.

⚠️ WARUM DIE VORGABE MITGELIEFERT WIRD
--------------------------------------
Eine leere Vorgabe genügt nicht. Diese Nachrichten tragen
drei Aussagen, wegen derer es sie überhaupt gibt: **„Diese Mail ist echt"**,
**„Du gibst kein Passwort ein"**, **„Du installierst nichts"**. Genau sie
unterscheiden die Ankündigung von der Phishing-Mail, für die die CA-Bestätigung
sonst gehalten wird — geschulte Empfänger klicken sonst zu Recht nicht.

Deshalb: Wer nichts ändert, hat den geprüften Text. Wer ändert, sieht die Sätze
vor sich und entscheidet bewusst. Und wer sich verrannt hat, holt die Vorgabe
über „Mitgelieferten Text laden“ zurück. Verboten wird nichts — es ist die
Belegschaft des Betreibers, nicht unsere.
"""
from __future__ import annotations

import copy
import hashlib
import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

import config
import settings_store

log = logging.getLogger("usermail")

# Präfix der Dateinamen. Reine Konvention für die Anzeige — massgeblich für die
# Unterscheidung ist `kind` in der Meta, nicht der Name.
PRAEFIX = "usermail_"

KIND = "usermail"


def _abs(text: str, **felder) -> dict:
    """Ein Absatz als **Freitext**-Baustein (`text`), nicht als HTML-Baustein.

    ⚠️ Der Unterschied ist der, den ein Betreiber sieht: `freetext` heisst im
    Editor „HTML-Code" und zeigt rohes Markup — wer den Text anpassen will,
    müsste dort `<strong>` schreiben. Der Baustein `text` heisst „Freitext",
    maskiert die Eingabe und kennt eine schlanke Auszeichnung: `**fett**`,
    `*kursiv*`, `[Text](Ziel)`. Das ist für eine Nachricht, die jemand
    umformulieren soll, das richtige Werkzeug — auch wenn der Parser für
    rohe Absätze `freetext` benutzt.
    """
    return {"type": "text", "text": text, **felder}


# Die mitgelieferten Fassungen. Bausteine, keine HTML-Brocken: Sie erscheinen im
# Editor als einzeln verschiebbare Absätze, so wie jede andere Vorlage auch.
#
# Platzhalter sind bewusst wenige und benannt wie das, wofür sie stehen. Jede
# Vorlage nennt ihre in `platzhalter` (Name → Erklärung für den Editor) und
# bringt in `beispiel` Werte für die Vorschau mit.
#
# `gruppe` ordnet die Auswahl im Editor: "intern" geht an jemanden aus dem
# eigenen Haus, "extern" an einen Geschäftspartner — ein Unterschied, den man
# beim Umformulieren kennen muss (Du/Sie, Firmenjargon, Sprache).
#
# `ueberschrift`: True setzt den Betreff als Überschrift über den Text (so die
# Zertifikatsnachrichten seit v1.7.194). Bei den Portal-Nachrichten steht die
# Überschrift als eigener Baustein IM Text, weil der Betreff dort den Betreff
# der Originalnachricht trägt und als Überschrift unlesbar lang würde.
_CERT_PLATZHALTER = {
    "empfaenger": "die Adresse, um die es geht",
    "ca": "Name der Zertifizierungsstelle",
}
_CERT_BEISPIEL = {"empfaenger": "vorname.nachname@example.org",
                  "ca": "Muster-Zertifikate"}

# In jeder Mail zum Zertifikat: „Signatur“ heißt für die meisten der Text unter der Mail.
_WAS_ES_IST = ('Mit dem Signaturzertifikat werden deine Mails digital signiert. Daran erkennen Empfänger, dass die Mail '
               'wirklich von dir ist. Mit der Signatur unter deinen Mails hat das nichts zu tun.')

VORLAGEN: dict[str, dict] = {
    "cert_pending": {
        "anzeige": "Zertifikat: Bestätigung angekündigt",
        "gruppe": "intern",
        "ueberschrift": True,
        "platzhalter": _CERT_PLATZHALTER,
        "beispiel": _CERT_BEISPIEL,
        "zweck": ("Geht an den Postfachinhaber, BEVOR die Zertifizierungsstelle "
                  "ihre Bestätigungsmail schickt — sonst trifft ihn eine "
                  "unerwartete, meist englische Mail mit Bestätigungslink. "
                  "Bestätigt wird mit seiner Zustimmung vom Gateway; bestellt "
                  "wird seit v1.10.40 nur noch mit Zustimmung."),
        "betreff": "Deine Mails werden künftig digital signiert",
        "farbe": "#1e40af",
        "bloecke": [
            _abs('Für **{{ empfaenger }}** wird ein Signaturzertifikat ausgestellt. ' + _WAS_ES_IST),
            _abs('Gleich bekommst du dazu eine Mail von **{{ ca }}**, oft auf Englisch. **Die Mail von {{ ca }} ist echt.** '
                 'Du musst darin **nichts anklicken**, das erledigt dein Firmenserver für dich.'),
            _abs('Du gibst **kein Passwort** ein und **installierst nichts**.'),
            _abs('Kommt dir diese Mail komisch vor? Dann klick nichts an und frag kurz deine IT.',
                 color="#4b5563", size="11pt"),
        ],
    },
    "cert_ready": {
        "anzeige": "Zertifikat: fertig eingerichtet",
        "gruppe": "intern",
        "ueberschrift": True,
        "platzhalter": _CERT_PLATZHALTER,
        "beispiel": _CERT_BEISPIEL,
        # ⚠️ Der zweite Absatz ist der Grund für diese Nachricht, nicht bloss
        # eine Höflichkeit: Die Ausstellungsmail der Zertifizierungsstelle lädt
        # zum INSTALLIEREN ein. Hier hält der Server den privaten Schlüssel; wer
        # dem Link folgt, landet in einer Sackgasse und ruft beim Support an.
        "zweck": ("Geht an den Postfachinhaber, wenn das Zertifikat einsatzbereit "
                  "ist. Sagt ihm, dass er nichts tun muss — und dass er die "
                  "Installationsaufforderung der Zertifizierungsstelle ignorieren "
                  "kann."),
        "betreff": "✓ Deine Mails sind jetzt digital signiert",
        "farbe": "#16a34a",
        "bloecke": [
            _abs('Das Signaturzertifikat für **{{ empfaenger }}** ist da. ' + _WAS_ES_IST),
            _abs('**Du musst nichts tun.** Fordert dich eine Mail von {{ ca }} auf, etwas zu installieren, '
                 'kannst du das ignorieren. Das Signieren erledigt dein Firmenserver.'),
        ],
    },
    "cert_mails_ersetzt": {
        "anzeige": "Zertifikat: Mails der Zertifizierungsstelle ersetzt",
        "gruppe": "intern",
        "ueberschrift": True,
        "platzhalter": _CERT_PLATZHALTER,
        "beispiel": _CERT_BEISPIEL,
        "zweck": ("Geht an den Postfachinhaber, nachdem das Gateway die Adresse bei der "
                  "Zertifizierungsstelle bestätigt hat. Ersetzt deren Mails im Posteingang; "
                  "die Originale hängen als .eml an und liegen in „Gelöschte Elemente“."),
        "betreff": "✓ Deine Adresse ist bestätigt",
        "farbe": "#16a34a",
        "bloecke": [
            _abs('**{{ ca }}** hat bestätigt, dass **{{ empfaenger }}** deine Adresse ist. Diese Bestätigung hat dein '
                 'Firmenserver für dich erledigt. **Du musst nichts tun.**'),
            _abs('Die Mails von {{ ca }} brauchst du nicht mehr. Dein Firmenserver hat sie in „Gelöschte Elemente“ gelegt, sie hängen hier an, '
                 'falls du sie lesen möchtest.'),
        ],
    },
    "cert_renewal": {
        "anzeige": "Zertifikat: Erneuerung fällig",
        "gruppe": "intern",
        "ueberschrift": False,
        # ⚠️ Die Anleitung ist kein Platzhalter, sondern wird angefügt
        # (notification.send_renewal_notification_to_user): Sie hängt an der
        # Zertifizierungsstelle des Postfachs, und beim manuellen Bezug trägt
        # sie den Upload-Link. Gelöscht hiesse: keine Erneuerung, still.
        "zweck": ("Geht an den Postfachinhaber, wenn sein Zertifikat bald abläuft "
                  "oder abgelaufen ist. Die Anleitung der Zertifizierungsstelle "
                  "wird unter diesem Text angefügt."),
        "platzhalter": {
            "empfaenger": "Adresse des Postfachs",
            "tage": "verbleibende Tage bis zum Ablauf",
            "ablauf": "Ablaufdatum des Zertifikats",
            "abgelaufen": "wahr, wenn das Zertifikat bereits abgelaufen ist",
            "dringend": "wahr ab 7 Tagen vor dem Ablauf (und danach)",
        },
        "beispiel": {"empfaenger": "vorname.nachname@example.org", "tage": 14,
                     "ablauf": "22.10.2026", "abgelaufen": False, "dringend": False},
        "betreff": ("⚠ Dein Signaturzertifikat {% if abgelaufen %}ist abgelaufen{% else %}"
                    "läuft in {{ tage }} Tagen ab{% endif %}"),
        "farbe": "#e67e22",
        # Rot ab 7 Tagen vor dem Ablauf, sonst orange. Die
        # Bedingung steht im Text, weil eine Bausteinfarbe fest ist.
        # ⚠️ `dringend` statt `tage <= 7`: Der Freitext wird vor dem Rendern
        # maskiert, aus `<=` würde `&lt;=` und die Bedingung bräche.
        "bloecke": [
            _abs('{% if dringend %}{farbe=#e74c3c}⚠ Dein Signaturzertifikat '
                 '{% if abgelaufen %}ist abgelaufen'
                 '{% else %}läuft in {{ tage }} Tagen ab{% endif %}{/farbe}'
                 '{% else %}⚠ Dein Signaturzertifikat läuft in {{ tage }} Tagen ab'
                 '{% endif %}', bold=True, size="15pt", color="#e67e22"),
            {"type": "spacer", "height": 10},
            _abs('Das Signaturzertifikat für **{{ empfaenger }}** {% if abgelaufen %}ist seit dem **{{ ablauf }}** '
                 'abgelaufen. Deine Mails kommen weiter an, werden aber nicht mehr digital signiert.'
                 '{% else %}gilt noch bis zum **{{ ablauf }}**. Danach kommen deine Mails weiter an, werden aber nicht '
                 'mehr digital signiert.{% endif %}'),
            _abs(_WAS_ES_IST),
            {"type": "spacer", "height": 8},
            _abs('Das ist zu tun:', bold=True, size="13pt", color="#1e293b"),
        ],
    },
    "erneuerung_vorankuendigung": {
        "anzeige": "Zertifikat: Verlängerung angekündigt",
        "gruppe": "intern",
        "ueberschrift": True,
        # ⚠️ Der Knopf zum Abwählen ist kein Platzhalter, sondern wird angefügt
        # (notification.send_renewal_notice_user) — gelöscht hiesse: Abwählen
        # unmöglich, still.
        "zweck": ("Geht an den Postfachinhaber, bevor das Gateway sein Zertifikat "
                  "automatisch verlängert (nur wenn er nicht eingewilligt hat, dass "
                  "für ihn bestellt wird — sonst erhält die Verwaltung die "
                  "Ankündigung). Der Knopf zum Abschalten wird unter dem Text angefügt."),
        "platzhalter": {**_CERT_PLATZHALTER,
                        "ablauf": "Ablaufdatum des jetzigen Zertifikats",
                        "ab": "Datum, ab dem das neue bestellt wird",
                        "zustimmung": "wahr, wenn der Postfachinhaber vor der Bestellung noch zustimmen muss"},
        "beispiel": {**_CERT_BEISPIEL, "ablauf": "22.12.2026", "ab": "08.12.2026", "zustimmung": True},
        "betreff": "Dein Signaturzertifikat wird verlängert",
        "farbe": "#1e40af",
        "bloecke": [
            _abs('Das Signaturzertifikat für **{{ empfaenger }}** gilt noch bis zum **{{ ablauf }}**. '
                 '{% if ab %}Ab dem **{{ ab }}** wird es{% else %}Es wird{% endif %} automatisch verlängert'
                 '{% if ca %}, von **{{ ca }}**{% endif %}. '
                 '{% if zustimmung %}Vorher wirst du in einer eigenen Mail um Zustimmung gebeten. Ohne Zustimmung wird nicht '
                 'verlängert.{% else %}**Du musst nichts tun.**{% endif %}'),
            _abs('Möchtest du das nicht, schalte die Verlängerung mit dem Knopf unten ab. Deine Mails kommen dann '
                 'weiter an, werden aber nicht mehr digital signiert.'),
            _abs(_WAS_ES_IST),
            _abs('Kommt dir diese Mail komisch vor? Dann klick nichts an und frag kurz deine IT.',
                 color="#4b5563", size="11pt"),
        ],
    },
    "einwilligung": {
        "anzeige": "Zertifikat: Zustimmung erbeten",
        "gruppe": "intern",
        "ueberschrift": True,
        # ⚠️ Der Knopf mit dem Link ist kein Platzhalter, sondern wird angefügt
        # (notification.send_einwilligung_anfrage) — gelöscht hiesse: keine
        # Zustimmung möglich, still.
        "zweck": ("Geht an den Postfachinhaber, wenn für sein Zertifikat seine "
                  "Zustimmung fehlt: dass das Gateway sein Postfach lesen und in "
                  "seinem Namen bei der Zertifizierungsstelle bestätigen darf. "
                  "Der Knopf zur Bestätigungsseite wird unter dem Text angefügt."),
        "platzhalter": {**_CERT_PLATZHALTER,
                        "pruefung": "wie die Zertifizierungsstelle das Postfach prüft und was der Mailserver dafür tut",
                        "test": "wahr, wenn der Bezugsweg nur Testzertifikate liefert"},
        "beispiel": {**_CERT_BEISPIEL, "test": False,
                     "pruefung": "Vorher schickt die Zertifizierungsstelle eine Mail an dein Postfach und prüft damit, ob es dir "
                                 "gehört. Mit deiner Zustimmung liest der Mailserver deiner Firma diese Mail und öffnet in "
                                 "deinem Namen den Bestätigungslink darin."},
        "betreff": "Zustimmung erforderlich: Signaturzertifikat für {{ empfaenger }}",
        "farbe": "#1e40af",
        "bloecke": [
            _abs('Dein Postfach **{{ empfaenger }}** soll ein Signaturzertifikat bekommen. '
                 'Damit werden deine Mails digital signiert, und Empfänger können den Absender prüfen. '
                 'Mit der Signatur unter deinen Mails hat das nichts zu tun.'
                 '{% if test %} **Es ist ein Testzertifikat, Empfänger erkennen es nicht an.**{% endif %}'),
            _abs('Ausgestellt wird es von **{{ ca }}**. {{ pruefung }}'),
            _abs('Auf der folgenden Seite kannst du zustimmen oder ablehnen. Lehnst du ab, wird kein neues Zertifikat '
                 'beantragt. Deine Mails kommen in jedem Fall weiter an. Der Link gilt 7 Tage.'),
            _abs('Bei Fragen oder Zweifeln an der Echtheit dieser Mail wende dich bitte an deine IT.',
                 color="#4b5563", size="11pt"),
        ],
    },
    "portal_notification": {
        "anzeige": "Portal: verschlüsselte Nachricht bereit",
        "gruppe": "extern",
        "ueberschrift": False,
        # ⚠️ Diese Nachricht geht an einen GESCHÄFTSPARTNER, der weder das
        # Gateway noch das Portal kennt — und sie fordert zum Klick auf einen
        # Link auf. Zwei Sätze tragen sie: wer schreibt (der Absender steht im
        # Text, und die Mail kommt aus dessen eigenem Postfach), und dass die
        # Entschlüsselung im Browser geschieht. Wer umformuliert, sollte beides
        # behalten.
        "zweck": ("Geht an einen EXTERNEN Empfänger ohne Zertifikat, wenn eine "
                  "verschlüsselte Nachricht für ihn im Portal liegt. Versand aus "
                  "dem Postfach des Absenders."),
        "platzhalter": {
            "absender": "Name und Adresse des Absenders",
            "absender_name": "nur der Name des Absenders (sonst seine Adresse)",
            "betreff": "Betreff der Nachricht; steht ungeschützt in dieser Mail, wenn du ihn einsetzt",
            "link": "Adresse der Nachricht im Portal — gehört in den Knopf",
            "tage": "wie viele Tage der Link gültig ist",
            "zugangscode": "wahr, wenn beim Öffnen ein Zugangscode verlangt wird",
        },
        "beispiel": {
            "absender": "Erika Mustermann <erika.mustermann@example.org>",
            "absender_name": "Erika Mustermann",
            "betreff": "Vertragsentwurf",
            "link": "https://portal.example.org/portal/m/beispiel",
            "tage": 30,
            "zugangscode": True,
        },
        # ⚠️ Der Wortlaut entscheidet NICHT über eine Junk-Einstufung: Bei
        # einem Absender-Tenant mit geringer Reputation landet auch eine
        # gewöhnliche OWA-Mail ohne Link im Junk (SCL 5), eine neutral
        # formulierte Benachrichtigung ebenso. Eine Umformulierung hilft dort nicht.
        "betreff": "Geschützte Nachricht von {{ absender_name }}",
        "farbe": "#2563eb",
        # Weiss, weil der einzige Link der Knopf auf blauem Grund ist.
        "global": {"link_color": "#ffffff"},
        "bloecke": [
            _abs('🔒 {{ absender_name }} hat Ihnen eine geschützte Nachricht geschickt', bold=True, size="15pt",
                 color="#2563eb"),
            {"type": "spacer", "height": 10},
            _abs('Absender: **{{ absender }}**'),
            _abs('Die Nachricht ist vertraulich. Deshalb steht sie nicht in dieser Mail, Sie lesen sie auf einer '
                 'geschützten Seite.'),
            {"type": "spacer", "height": 14},
            {"type": "box", "filled": True, "fill_color": "#2563eb",
             "border_width": 0, "radius": 6, "padding": 2, "padding_x": 4,
             "children": [
                 # Der Abstand gehört zum Link: Sonst reagiert am Handy nur die Schrift, nicht der ganze Knopf.
                 _abs('[🔒 Nachricht öffnen]({{ link }})', bold=True, size="13pt", link_padding="14px 26px"),
             ]},
            {"type": "spacer", "height": 14},
            _abs('{% if zugangscode %}Auf der Seite fordern Sie einen Code an, er kommt an diese E-Mail-Adresse. Sie '
                 'brauchen kein Passwort und müssen nichts installieren.{% else %}Bewahren Sie den Link vertraulich auf: Wer ihn '
                 'hat, kann die Nachricht lesen.{% endif %} Der Link gilt {{ tage }} Tage.\n'
                 'Sind Sie unsicher, ob die Mail echt ist? Rufen Sie {{ absender_name }} an, unter einer Nummer, die Sie '
                 'schon kennen.'),
        ],
    },
    "portal_otp": {
        "anzeige": "Portal: Zugangscode",
        "gruppe": "extern",
        "ueberschrift": False,
        "zweck": ("Geht an den externen Empfänger, wenn er eine Portal-Nachricht "
                  "öffnet und der Zugangscode eingeschaltet ist."),
        "platzhalter": {
            "absender": "Name des Absenders der Nachricht",
            "code": "der Zugangscode — muss im Text stehen",
            "minuten": "Gültigkeit des Codes in Minuten",
        },
        "beispiel": {"absender": "Erika Mustermann", "code": "482913", "minuten": 15},
        "betreff": "Ihr Zugangscode für die geschützte Nachricht",
        "farbe": "#2563eb",
        "bloecke": [
            _abs('🔑 Ihr Zugangscode', bold=True, size="15pt", color="#2563eb"),
            {"type": "spacer", "height": 10},
            _abs('Ihr Zugangscode für die geschützte Nachricht von '
                 '**{{ absender }}**:'),
            {"type": "spacer", "height": 12},
            {"type": "box", "filled": True, "fill_color": "#f1f5f9",
             "border_width": 0, "radius": 8, "padding": 14, "padding_x": 28,
             "children": [
                 _abs('{{ code }}', bold=True, size="24pt", color="#1e293b",
                      align="center"),
             ]},
            {"type": "spacer", "height": 12},
            _abs('Gehen Sie zurück zu der Seite, auf der Sie den Code angefordert haben, und geben Sie ihn dort ein. Er ist '
                 '{{ minuten }} Minuten gültig. Haben Sie mehrere Codes bekommen, gilt nur der neueste.'),
            _abs('**Geben Sie den Code niemandem weiter, auch nicht am Telefon.** Niemand von uns fragt danach. Haben Sie ihn nicht '
                 'angefordert, können Sie diese E-Mail ignorieren, die Nachricht bleibt geschützt.'),
        ],
    },
    "portal_read_receipt": {
        "anzeige": "Portal: Lesebestätigung",
        "gruppe": "intern",
        "ueberschrift": False,
        "zweck": ("Geht an den Absender einer Portal-Nachricht, sobald der "
                  "Empfänger sie zum ersten Mal geöffnet hat."),
        "platzhalter": {
            "empfaenger": "Adresse des Empfängers, der gelesen hat",
            "betreff": "Betreff der Nachricht",
            "gelesen_am": "Zeitpunkt des ersten Öffnens",
        },
        "beispiel": {"empfaenger": "max.mustermann@partner.example",
                     "betreff": "Vertragsentwurf",
                     "gelesen_am": "08.10.2026 14:32 Uhr"},
        "betreff": "✓ Gelesen: {{ betreff }}",
        "farbe": "#16a34a",
        # Grüne Überschrift und grüner Zeitpunkt.
        "bloecke": [
            _abs('✓ Deine geschützte Nachricht wurde gelesen', bold=True, size="15pt",
                 color="#16a34a"),
            {"type": "spacer", "height": 10},
            _abs('Empfänger: **{{ empfaenger }}**\n'
                 'Betreff: **{{ betreff }}**\n'
                 'Zum ersten Mal geöffnet: {farbe=#16a34a}**{{ gelesen_am }}**{/farbe}'),
        ],
    },
    "portal_ablauf": {
        "anzeige": "Portal: nicht abgerufen, läuft ab",
        "gruppe": "intern",
        "ueberschrift": False,
        "zweck": ("Geht an den Absender einer Portal-Nachricht, wenn der Empfänger sie kurz vor Ablauf "
                  "noch nicht geöffnet hat."),
        "platzhalter": {
            "empfaenger": "Adresse des Empfängers, der noch nicht gelesen hat",
            "betreff": "Betreff der Nachricht",
            "ablauf": "Zeitpunkt, zu dem die Nachricht gelöscht wird",
        },
        "beispiel": {"empfaenger": "max.mustermann@partner.example",
                     "betreff": "Vertragsentwurf",
                     "ablauf": "08.10.2026 14:32 Uhr"},
        "betreff": "Noch nicht gelesen, läuft bald ab: {{ betreff }}",
        "farbe": "#b45309",
        "bloecke": [
            _abs('Deine geschützte Nachricht ist noch nicht gelesen', bold=True, size="15pt", color="#b45309"),
            {"type": "spacer", "height": 10},
            _abs('**{{ empfaenger }}** hat sie noch nicht geöffnet. Sie wird am {farbe=#b45309}**{{ ablauf }}**{/farbe} '
                 'gelöscht.'),
            _abs('Betreff: **{{ betreff }}**'),
            {"type": "spacer", "height": 8},
            _abs('Frag kurz nach, ob die Mail mit dem Link angekommen ist (auch im Spam-Ordner), oder schick die '
                 'Nachricht noch einmal.'),
        ],
    },
    "portal_reply": {
        "anzeige": "Portal: Antwort des Empfängers",
        "gruppe": "intern",
        "ueberschrift": False,
        # ⚠️ Der Antworttext ist KEIN Platzhalter, sondern wird unter der
        # Vorlage angefügt (notification.send_portal_reply). Er ist der Grund
        # für diese Mail — ein Platzhalter, den man beim Umformulieren löscht,
        # hiesse: Die Antwort des Geschäftspartners kommt nie an, und niemand
        # merkt es. Ebenso hängt der Code das [verschlüsselt]-Tag an den
        # Betreff, nicht die Vorlage: Er ist die Anzeige, an der das Add-in bei der Antwort
        # „Verschlüsseln“ vorschaltet (das Gateway selbst verschlüsselt nur bei #enc, Knopf oder Regel).
        "zweck": ("Geht an den Absender einer Portal-Nachricht, wenn der Empfänger "
                  "im Portal antwortet. Der Antworttext wird unter diesem Text "
                  "angefügt, das Verschlüsselungs-Kennwort vor den Betreff."),
        "platzhalter": {
            "von": "Name des Antwortenden (sonst seine Adresse)",
            "adresse": "Adresse des Antwortenden",
            "betreff": "Betreff der ursprünglichen Nachricht",
            "anhaenge": "Namen der Anhänge, leer wenn keine",
        },
        "beispiel": {"von": "Max Mustermann", "adresse": "max.mustermann@partner.example",
                     "betreff": "Vertragsentwurf", "anhaenge": "angebot.pdf"},
        "betreff": "Antwort von {{ von }}: {{ betreff }}",
        "farbe": "#2563eb",
        "bloecke": [
            _abs('↩ {{ von }} hat geantwortet', bold=True, size="15pt", color="#2563eb"),
            {"type": "spacer", "height": 10},
            _abs('Das ist die Antwort auf deine geschützte Nachricht. Als Absender stehst du selbst da, weil dein Firmenserver '
                 'sie dir ins Postfach legt.'),
            {"type": "spacer", "height": 8},
            _abs('Von: **{{ von }}**\n'
                 'E-Mail: **{{ adresse }}**\n'
                 'Betreff: **{{ betreff }}**'
                 '{% if anhaenge %}\nAnhänge: **📎 {{ anhaenge }}**{% endif %}'),
        ],
    },
}


_text_env_cache = None


def _text_env():
    """Sandbox OHNE Maskierung — für den Betreff, der reiner Text ist.

    Die Sandbox bleibt: Auch der Betreff stammt aus der Oberfläche und darf
    Jinja enthalten. Nur die HTML-Maskierung entfällt, weil in einer
    Betreffzeile `&amp;` als `&amp;` erschiene.
    """
    global _text_env_cache
    if _text_env_cache is None:
        from jinja2.sandbox import SandboxedEnvironment
        _text_env_cache = SandboxedEnvironment(autoescape=False)
    return _text_env_cache


def dateiname(schluessel: str) -> str:
    """Vorlagenname (ohne Endung) zu einem Schlüssel."""
    return f"{PRAEFIX}{schluessel}"


def standard_meta(schluessel: str) -> dict:
    """Die mitgelieferte Fassung als Baukasten-Meta.

    Dieselbe Datenstruktur, die der Editor speichert — deshalb lässt sie sich dort
    laden, ansehen, bearbeiten und speichern wie jede andere.
    """
    v = VORLAGEN[schluessel]
    return {
        "version": 1,
        "kind": KIND,
        "usermail_key": schluessel,
        "betreff": v["betreff"],
        "blocks": copy.deepcopy(v["bloecke"]),
        **({"global": dict(v["global"])} if v.get("global") else {}),
    }


def ist_bekannt(schluessel: str) -> bool:
    return schluessel in VORLAGEN


def _gespeicherte_meta(schluessel: str) -> dict | None:
    p = Path(config.TEMPLATE_DIR) / f"{dateiname(schluessel)}.meta.json"
    if not p.is_file():
        return None
    try:
        meta = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        log.warning("Nutzer-Mail-Vorlage %s nicht lesbar (%s) — Vorgabe wird benutzt",
                    p.name, exc)
        return None
    return meta if isinstance(meta, dict) and meta.get("blocks") else None


def meta(schluessel: str) -> dict:
    """Die geltende Fassung: gespeicherte Vorlage, sonst die Vorgabe."""
    return _gespeicherte_meta(schluessel) or standard_meta(schluessel)


def ist_standard(schluessel: str) -> bool:
    """Entspricht die gespeicherte Fassung noch der mitgelieferten? Sonst zeigt die Oberfläche „angepasst“."""
    gespeichert = _gespeicherte_meta(schluessel)
    return gespeichert is None or (gleicht_vorgabe(schluessel, gespeichert) and not text_eigen(schluessel))


def text_eigen(schluessel: str) -> bool:
    """Gibt es zu dieser Nachricht eine selbst angepasste reine Textfassung (.txt)?"""
    import signature_engine
    return _gespeicherte_meta(schluessel) is not None and signature_engine.textfassung_eigen(dateiname(schluessel))


# ── Vorgabe und eigene Fassung ───────────────────────────────────────────────
#
# Eine Datei im Vorlagenverzeichnis hat immer Vorrang vor der mitgelieferten Fassung. Gleicht sie dieser nur, friert
# sie den Text ein: Eine spätere, berichtigte Vorgabe käme nie an. Deshalb gibt es Dateien nur für wirklich eigene
# Texte. Wer den mitgelieferten Text speichert, lässt keine zurück, und beim Start weichen Dateien,
# die einer früheren Vorgabe gleichen. Eine eigene Fassung fasst nichts davon an.

_FRUEHERE_DATEI = Path(__file__).resolve().parent / "usermail_fruehere.json"
_ENDUNGEN = (".meta.json", ".html", ".txt")


def fruehere_vorgaben(schluessel: str) -> list[dict]:
    """Abgelöste Vorgaben: {ab, abgeloest_mit, abgeloest_am, betreff, blocks}. Wer eine Vorgabe ändert, legt die alte
    hier ab (tools/usermail_vorgabe_ablegen.py; erzwungen von tests/test_usermail_vorgaben.py)."""
    return json.loads(_FRUEHERE_DATEI.read_text(encoding="utf-8")).get(schluessel, [])


def _wirkung(meta: dict) -> tuple[str, str]:
    """Was beim Empfänger ankommt. Der Editor ergänzt beim Speichern Felder mit ihren Vorgabewerten — verglichen wird
    deshalb das Ergebnis, nicht die Bausteinliste."""
    import template_builder
    return (meta.get("betreff") or "").strip(), template_builder.render_html(meta)


def gleicht_vorgabe(schluessel: str, meta: dict) -> bool:
    return _wirkung(meta) == _wirkung(standard_meta(schluessel))


def vorgabe_abdruck(schluessel: str) -> str:
    """Kennung der heutigen Vorgabe — steht in jeder eigenen Fassung (`vorgabe`), siehe vorgabe_neuer."""
    s = standard_meta(schluessel)
    return hashlib.sha256(json.dumps([s["betreff"], s["blocks"], s.get("global")], ensure_ascii=False,
                                     sort_keys=True).encode()).hexdigest()[:12]


def vorgabe_neuer(schluessel: str) -> bool:
    """Eigene Fassung, und die Vorgabe hat sich seit deren letztem Speichern geändert? Fassungen ohne `vorgabe`
    (vor v1.17.64 gespeichert) werden am Dateidatum gemessen."""
    m = _gespeicherte_meta(schluessel)
    if m is None or gleicht_vorgabe(schluessel, m):
        return False
    if m.get("vorgabe"):
        return m["vorgabe"] != vorgabe_abdruck(schluessel)
    fruehere = fruehere_vorgaben(schluessel)
    if not fruehere:
        return False
    stand = (Path(config.TEMPLATE_DIR) / f"{dateiname(schluessel)}.meta.json").stat().st_mtime
    return datetime.fromtimestamp(stand, timezone.utc).date().isoformat() < max(f["abgeloest_am"] for f in fruehere)


def datei_entfernen(schluessel: str) -> Path | None:
    """Die Dateien einer Nachricht in den Sicherungsordner verschieben — danach gilt die Vorgabe. None: keine da."""
    verz = Path(config.TEMPLATE_DIR)
    da = [p for e in _ENDUNGEN if (p := verz / f"{dateiname(schluessel)}{e}").exists()]
    if not da:
        return None
    ziel = (Path(config.DATA_DIR) / "vorlagen-alt"
            / f"{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')}-{schluessel}")
    ziel.mkdir(parents=True)
    for p in da:
        shutil.copy2(p, ziel / p.name)
    for p in da:                                    # erst löschen, wenn ALLES gesichert ist
        p.unlink()
    import signature_engine
    signature_engine._reload_env()
    return ziel


def alte_vorgaben_entfernen() -> list[str]:
    """Beim Start: Dateien, die einer mitgelieferten Fassung gleichen — einer früheren oder der heutigen —, in den
    Sicherungsordner verschieben. Eine eigene Fassung, auch eine nur im Text (.txt) angepasste, bleibt unberührt."""
    import signature_engine
    weg = []
    for k in VORLAGEN:
        try:
            m = _gespeicherte_meta(k)
            if m is None or signature_engine.textfassung_eigen(dateiname(k)):
                continue
            vorgaben = [standard_meta(k), *fruehere_vorgaben(k)]
            if _wirkung(m) not in [_wirkung(v) for v in vorgaben]:
                continue
            ziel = datei_entfernen(k)
        except Exception as exc:                                        # noqa: BLE001 — der Start hängt nicht daran
            log.error("Nutzer-Mail %s: alte Vorgabe nicht entfernt: %s", k, exc)
            continue
        log.info("Nutzer-Mail „%s“: Die gespeicherte Fassung war eine unveränderte Vorgabe. Es gilt die mitgelieferte; "
                 "Sicherung in %s", VORLAGEN[k]["anzeige"], ziel)
        weg.append(k)
    return weg


def beispielwerte(schluessel: str) -> dict:
    """Werte für die Vorschau im Editor — je Vorlage mitgeliefert."""
    return dict(VORLAGEN.get(schluessel, {}).get("beispiel") or {})


def erlaubte_platzhalter(schluessel: str) -> list[str]:
    """Namen, die beim Versand dieser Nachricht einen Wert haben."""
    return [*VORLAGEN[schluessel]["platzhalter"], "gateway_name"]


def entwurf_fehler(schluessel: str, m: dict) -> str | None:
    """Warum sich diese Fassung nicht verschicken ließe — oder None.

    `rendern` nimmt bei einem Fehler den mitgelieferten Text, damit die Nachricht trotzdem ankommt. Der Verfasser
    erfährt davon nichts; deshalb wird vor dem Speichern geprüft. Unbekannte Namen zählen auch dann als Fehler, wenn
    Jinja sie still leer einsetzt: Im Text fehlte dann ein Wort.
    """
    import jinja2.meta
    import jinja2.nodes
    import signature_engine
    import template_builder
    erlaubt = erlaubte_platzhalter(schluessel)
    unbekannt: list[str] = []
    try:
        env = signature_engine._get_env()
        for quelle in (_betreff_quelle(schluessel, m), template_builder.render_html(m)):
            baum = env.parse(quelle)
            fremd = jinja2.meta.find_undeclared_variables(baum) - set(erlaubt) - set(env.globals)
            pfade = [f"{n.node.name}.{n.attr}" for n in baum.find_all(jinja2.nodes.Getattr)
                     if isinstance(n.node, jinja2.nodes.Name) and n.node.name in fremd]
            unbekannt += pfade + sorted(f for f in fremd if not any(p.startswith(f + ".") for p in pfade))
        if unbekannt:
            return (f"Unbekannter Platzhalter: {', '.join(dict.fromkeys(unbekannt))}. "
                    f"In dieser Nachricht gibt es: {', '.join(erlaubt)}.")
        _einsetzen(schluessel, m, _alle_werte(**beispielwerte(schluessel)))
    except Exception as exc:                                            # noqa: BLE001 — jeder Fehler heißt „geht nicht“
        return f"Der Text lässt sich nicht erzeugen: {exc}."
    return None


def _betreff_quelle(schluessel: str, m: dict) -> str:
    return str(m.get("betreff") or "").strip() or VORLAGEN[schluessel]["betreff"]


def _alle_werte(empfaenger: str = "", ca: str = "", **werte) -> dict:
    return {**werte, "empfaenger": empfaenger, "ca": ca or "unserer Zertifizierungsstelle",
            "gateway_name": settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"}


def _einsetzen(schluessel: str, m: dict, werte: dict) -> tuple[str, str]:
    """(Betreff, HTML) der Fassung `m` — ein Fehler in der Vorlage kommt als Ausnahme."""
    import signature_engine
    import template_builder
    # ⚠️ Zwei Umgebungen, und der Unterschied ist keine Kosmetik:
    #
    # Der HTML-Rumpf wird MIT Maskierung gerendert — ein Anbietername aus dem
    # Hub-Katalog ist Fremdtext und darf keine Auszeichnung einschleusen. Die
    # Vorlage selbst bleibt dabei unangetastet, autoescape wirkt nur auf die
    # eingesetzten Werte.
    #
    # Der Betreff wird OHNE Maskierung gerendert, denn er ist reiner Text.
    # Sonst stünde bei einer Zertifizierungsstelle mit „&" im Namen
    # „D&amp;B Trust" in der Betreffzeile.
    #
    # ⚠️ Nicht zusätzlich beim Aufrufer maskieren: `select_autoescape` maskiert
    # auch bei `from_string` (`default_for_string=True`), und doppelt ergibt
    # `&amp;lt;` — sichtbarer Unsinn statt Schutz.
    if VORLAGEN[schluessel]["gruppe"] == "intern":
        # Luft zwischen den Absätzen, auch bei eigenen Fassungen: Am Handy steht der Text sonst als ein Block da.
        m = {**m, "global": {"absatz_abstand": 12, **(m.get("global") or {})}}
    html = signature_engine._get_env().from_string(template_builder.render_html(m)).render(**werte)
    return _text_env().from_string(_betreff_quelle(schluessel, m)).render(**werte), html


def rendern_entwurf(schluessel: str, m: dict, **werte) -> tuple[str, str]:
    """Wie `rendern`, für eine noch nicht gespeicherte Fassung und ohne Rückfall auf die Vorgabe."""
    return _einsetzen(schluessel, m, _alle_werte(**werte))


def rendern(schluessel: str, empfaenger: str = "", ca: str = "",
            **werte) -> tuple[str, str] | None:
    """`(Betreff, HTML-Rumpf)` der Nachricht — oder None bei unbekanntem Schlüssel.

    `empfaenger` und `ca` sind die Platzhalter der Zertifikatsnachrichten und
    bleiben aus Rücksicht auf deren Aufrufer positionell; alle übrigen kommen
    als Schlüsselwörter (`absender=…`, `link=…`).

    ⚠️ Der Text läuft durch dieselbe **Sandbox**, die auch Signaturvorlagen
    rendert. Er stammt aus der Oberfläche und darf Jinja enthalten; ohne Sandbox
    genügte ein Ausdruck, um an Python-Interna und damit an die Zugangsdaten des
    Containers zu kommen. Siehe `signature_engine._get_env()`.
    """
    if not ist_bekannt(schluessel):
        log.error("Unbekannte Nutzer-Mail %r", schluessel)
        return None

    alle = _alle_werte(empfaenger=empfaenger, ca=ca, **werte)
    try:
        return _einsetzen(schluessel, meta(schluessel), alle)
    except Exception as exc:
        # Eine kaputte Betreiber-Vorlage darf die Nachricht nicht verhindern —
        # sie ist Teil eines Ablaufs, an dessen Ende ein Zertifikat steht.
        log.error("Nutzer-Mail %s ließ sich nicht rendern (%s) — Vorgabe wird benutzt",
                  schluessel, exc)
        return _einsetzen(schluessel, standard_meta(schluessel), alle)
