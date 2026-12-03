"""Kopfzeilen, die eine S/MIME-Hülle (signiert oder verschlüsselt) von der
inneren Nachricht übernimmt — EINE Liste für alle Hüllen.

openssl/CMS legen die Kopfzeilen nur in den signierten bzw. verschlüsselten
Inhalt. Was die äußere Hülle nicht trägt, sieht weder Exchange noch der
Empfänger vor dem Entschlüsseln.

Genutzt von smime_signer, cms_sign und handler._restore_envelope_headers.
`Sender` gehört dazu: Bei „Senden im Auftrag von“ käme die signierte Mail sonst
ohne Sender-Kopf an — der Empfänger sähe nur das geteilte Postfach, nicht die
Person. Ebenso `Thread-Topic`/`Thread-Index`; Outlook ordnet Unterhaltungen
danach.
"""
from __future__ import annotations

import email.message

KOPFZEILEN = ("From", "Sender", "To", "Cc", "Subject", "Date", "Message-ID",
              "Reply-To", "In-Reply-To", "References", "Thread-Topic", "Thread-Index")


def uebernehmen(ziel: email.message.Message, quelle: email.message.Message) -> None:
    """Fehlende Hüllen-Kopfzeilen aus `quelle` in `ziel` setzen (vorhandene bleiben)."""
    for kopf in KOPFZEILEN:
        if not ziel.get(kopf) and quelle.get(kopf):
            ziel[kopf] = quelle[kopf]
