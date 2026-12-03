"""S/MIME-Schlüssel erzeugen — die EINE Stelle für Typ und Größe.

Bis 03.12.2026 stand der Schlüsseltyp an zwei Stellen fest: RSA-2048 in
`ca_backends/csr.py` (Hub-Anbieter, DigiCert direkt) und EC P-256 in
`acme_state.generate_cert_key_and_csr` (CASTLE). Jetzt entscheidet
`SMIME_SCHLUESSELTYP`; Vorgabe RSA-3072 (stärkerer Schlüssel als 2048).

`TYPEN` ist zugleich die Liste für die Oberfläche. EC-Typen sind dort erst
wählbar, wenn je Zertifizierungsstelle belegt ist, dass sie EC annimmt UND die
Verschlüsselung (ECDH, KeyAgreeRecipientInfo) ein- und ausgehend trägt —
`FREIGEGEBEN` hält das fest. Ein nicht freigegebener Wert in den Einstellungen
fällt auf die Vorgabe zurück, statt still einen ungeprüften Typ zu erzeugen.
"""
from __future__ import annotations

import logging

import settings_store

log = logging.getLogger(__name__)

VORGABE = "rsa3072"

# Schlüssel → (Anzeigename, Erzeuger-Parameter)
TYPEN: dict[str, dict] = {
    "rsa3072": {"titel": "RSA 3072 Bit (Vorgabe)", "art": "rsa", "bits": 3072},
    "rsa2048": {"titel": "RSA 2048 Bit", "art": "rsa", "bits": 2048},
    "ec_p256": {"titel": "EC P-256", "art": "ec", "kurve": "secp256r1"},
    "ec_p384": {"titel": "EC P-384", "art": "ec", "kurve": "secp384r1"},
}

# Was die Oberfläche anbietet und `typ()` akzeptiert. EC fehlt bewusst, bis die
# Quellenprüfung je CA und der Rundlauf Signieren/Verschlüsseln grün sind
# (Auftrag 03.12.2026). Grund für die Anzeige: SPERRGRUND.
FREIGEGEBEN = ("rsa3072", "rsa2048")
# Stand 03.12.2026: Microsoft Root Program Requirements (GitHub, §3.1.20; früher
# learn.microsoft.com §3.B) erlaubt ECC P-256/384/521 laut Tabelle für alle
# Zwecke außer Code Signing, rät im Hinweis darunter aber allgemein davon ab
# („recommends that ECC/ECDSA certificates shouldn't be issued to subscribers“).
# S/MIME nennt die Stelle nicht; wie Outlook EC-S/MIME behandelt, ist UNBELEGT
# (Live-Test offen). Dazu Certum: EC nur zum Signieren; SwissSign: nur RSA.
# Alle angebundenen CAs (Certum, SwissSign, Sectigo, DigiCert, SSL.com) nennen
# RSA 3072 als zulässig; CASTLE belegt nur RSA 2048 und (im Betrieb) EC P-256.
_EC_GRUND = ("nicht freigegeben — Verhalten von Outlook mit EC noch nicht geprüft, "
             "einige Zertifizierungsstellen geben EC nur zum Signieren aus")
SPERRGRUND = {"ec_p256": _EC_GRUND, "ec_p384": _EC_GRUND}


def typ() -> str:
    """Der eingestellte Typ — nur freigegebene, sonst die Vorgabe."""
    wert = (settings_store.get("SMIME_SCHLUESSELTYP") or VORGABE).strip().lower()
    if wert not in FREIGEGEBEN:
        if wert != VORGABE:
            log.warning("SMIME_SCHLUESSELTYP=%r ist nicht freigegeben — erzeuge %s", wert, VORGABE)
        return VORGABE
    return wert


def erzeugen(schluesseltyp: str | None = None):
    """Privaten Schlüssel nach `schluesseltyp` (sonst Einstellung) erzeugen."""
    from cryptography.hazmat.primitives.asymmetric import ec, rsa
    t = TYPEN[schluesseltyp or typ()]
    if t["art"] == "rsa":
        return rsa.generate_private_key(public_exponent=65537, key_size=t["bits"])
    kurve = {"secp256r1": ec.SECP256R1, "secp384r1": ec.SECP384R1}[t["kurve"]]
    return ec.generate_private_key(kurve())


def beschreibung(public_key) -> str:
    """„RSA 3072 Bit“ / „EC P-256“ — für Anzeigen."""
    from cryptography.hazmat.primitives.asymmetric import ec, rsa
    if isinstance(public_key, rsa.RSAPublicKey):
        return f"RSA {public_key.key_size} Bit"
    if isinstance(public_key, ec.EllipticCurvePublicKey):
        return {"secp256r1": "EC P-256", "secp384r1": "EC P-384",
                "secp521r1": "EC P-521"}.get(public_key.curve.name, f"EC {public_key.curve.name}")
    return type(public_key).__name__
