"""Kopfzeilen, die eine S/MIME-Hülle (signiert oder verschlüsselt) von der
inneren Nachricht übernimmt — EINE Liste für alle Hüllen.

Was die äußere Hülle nicht trägt, kommt beim Empfänger nicht an: In den signierten bzw. verschlüsselten Inhalt
gehen nur die Kopfzeilen, die ihn beschreiben (`inhalt`).

Genutzt von smime_signer, cms_sign und handler._restore_envelope_headers (Hülle ANLEGEN). Der Gegenweg, das
Abnehmen bei eingehender Post, ist `abnehmen` — dort gilt alles, nicht nur diese Liste.
`Sender` gehört dazu: Bei „Senden im Auftrag von“ käme die signierte Mail sonst
ohne Sender-Kopf an — der Empfänger sähe nur das geteilte Postfach, nicht die
Person. Ebenso `Thread-Topic`/`Thread-Index`; Outlook ordnet Unterhaltungen
danach.
"""
from __future__ import annotations

import email.message

KOPFZEILEN = ("From", "Sender", "To", "Cc", "Subject", "Date", "Message-ID",
              "Reply-To", "In-Reply-To", "References", "Thread-Topic", "Thread-Index")


# Beschreiben den Inhalt; nur sie gehören in den signierten bzw. verschlüsselten Teil (RFC 8551 §3.1, RFC 2045).
INHALTSKOEPFE = ("content-type", "content-transfer-encoding", "content-disposition", "content-language", "content-description")


def inhalt(nachricht: bytes) -> bytes:
    """Die Nachricht so, wie sie in die S/MIME-Hülle gehört: Inhaltsköpfe und Rumpf, sonst nichts.

    Mit dem ganzen Kopfblock stünden dort auch die internen Köpfe von Exchange (Received, X-MS-Exchange-*, ARC, DKIM),
    lesbar für jeden Empfänger. Byte-genau, ohne die Nachricht neu aufzubauen: Eine Signatur des Clients weiter innen
    muss gültig bleiben."""
    for trenner, zeile in ((b"\r\n\r\n", b"\r\n"), (b"\n\n", b"\n")):
        kopf, gefunden, rumpf = nachricht.partition(trenner)
        if gefunden and (zeile == b"\n" or b"\n\n" not in kopf):
            break
    else:
        return nachricht                                    # kein Kopf erkennbar: unangetastet
    behalten, nimmt = [], False
    for z in kopf.split(zeile):
        if z[:1] not in (b" ", b"\t"):                      # sonst Fortsetzung der Zeile davor
            nimmt = z.split(b":", 1)[0].strip().lower().decode("ascii", "replace") in INHALTSKOEPFE
        if nimmt:
            behalten.append(z)
    if not any(z.lower().startswith(b"content-type") for z in behalten):
        behalten.insert(0, b"Content-Type: text/plain; charset=us-ascii")      # Vorgabe nach RFC 2045 §5.2
    return zeile.join(behalten) + trenner + rumpf


def uebernehmen(ziel: email.message.Message, quelle: email.message.Message) -> None:
    """Fehlende Hüllen-Kopfzeilen aus `quelle` in `ziel` setzen (vorhandene bleiben)."""
    for kopf in KOPFZEILEN:
        if not ziel.get(kopf) and quelle.get(kopf):
            ziel[kopf] = quelle[kopf]


# Beschreiben den Inhalt der Hülle und gelten ohne sie nicht mehr: Typ und Kodierung kommen vom ausgepackten
# Teil, DKIM- und ARC-Prüfsummen decken den alten Rumpf (das Ergebnis der Prüfung steht in Authentication-Results).
_NUR_HUELLE = ("mime-version", "dkim-signature", "domainkey-signature", "arc-seal", "arc-message-signature",
               "arc-authentication-results")


def _beschreibt_inhalt(name: str) -> bool:
    n = name.lower()
    return n.startswith("content-") or n in _NUR_HUELLE


def abnehmen(innen: email.message.Message, aussen: email.message.Message) -> None:
    """Kopfzeilen nach dem Abnehmen einer Hülle (eingehende Post): `innen` bekommt ALLE äußeren, in deren
    Reihenfolge. Von den eigenen bleibt Content-*, dazu aus KOPFZEILEN, was außen fehlt; sonst nichts — Köpfe wie
    Authentication-Results oder X-MS-Exchange-* vergibt Exchange, im signierten Inhalt sind sie nur behauptet.

    Alle: Sonst fehlen Zustellweg (Received), Prüfergebnis (Authentication-Results) und die Kennzeichen
    automatischer Post (Precedence, List-*, X-Auto-Response-Suppress) — darauf verlässt sich oof_ablage.
    Außen vor innen: Exchange hat den äußeren Absender geprüft, und gegen ihn prüft das Gateway das Zertifikat.
    Ein abweichender Absender im signierten Inhalt darf den Empfänger nicht erreichen."""
    # raw_items: unverändert übernehmen, auch gefaltete Zeilen und Rohbytes außerhalb von ASCII.
    vorne = [(n, w) for n, w in aussen.raw_items() if not _beschreibt_inhalt(n)]
    da = {n.lower() for n, _w in vorne}
    erlaubt = {k.lower() for k in KOPFZEILEN} - da
    hinten = [(n, w) for n, w in innen.raw_items() if n.lower().startswith("content-") or n.lower() in erlaubt]
    for name in set(innen.keys()):
        del innen[name]
    for n, w in vorne + [("MIME-Version", "1.0")] + hinten:
        innen[n] = w

