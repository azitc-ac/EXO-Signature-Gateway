"""
S/MIME digital signing via openssl smime subprocess (local) or Azure Key Vault.

Local path: calls `openssl smime -sign` subprocess with local key file.
Key Vault path: calls Azure Key Vault Sign API via cms_sign.sign_smime_keyvault().

openssl is available in the container image (installed with certbot dependencies).
"""

import email as _email_mod
import logging
import subprocess
import tempfile
from pathlib import Path

import loop_detector
import smime_store

log = logging.getLogger(__name__)


def nur_abgelaufen(sender: str) -> bool:
    """Hat *sender* ein Signaturzertifikat, aber keines, das zeitlich gültig UND
    unwiderrufen ist? Dann geht die Mail unsigniert (Entscheidung 21.11.2026) — und das
    wird hier sichtbar gemacht: Kennzahl `smime_unsigniert_abgelaufen` (Übersicht,
    Tagesbericht) und Protokoll. Die Verwaltung erfährt es zusätzlich aus der
    Ablaufmail (notification.send_cert_expiry_alert), die das so benennt.

    Vorher signierte das Gateway stillschweigend mit dem abgelaufenen Zertifikat
    weiter; jeder Empfänger sah eine ungültige Signatur."""
    gueltig = (smime_store.get_signing_paths(sender, allow_backup=True, nur_unwiderrufen=True,
                                             nur_gueltig=True)
               or smime_store.get_signing_cert_path(sender, nur_unwiderrufen=True, nur_gueltig=True))
    if gueltig:
        return False
    # „Vorhanden“ OHNE Widerrufsfilter: Auch ein nur noch widerrufenes Zertifikat
    # (Knopf „Widerrufen“, Widerruf vor einer gescheiterten Neuausstellung) lässt
    # die Post unsigniert — das blieb bis v1.12.146 ohne Zahl (Review 21.11.).
    vorhanden = (smime_store.get_signing_paths(sender, allow_backup=True)
                 or smime_store.get_signing_cert_path(sender))
    if not vorhanden:
        return False
    import stats
    stats.increment("smime_unsigniert_abgelaufen")
    log.warning("S/MIME: kein gültiges, unwiderrufenes Zertifikat für %s (abgelaufen oder "
                "widerrufen) — Mail geht UNSIGNIERT", sender)
    return True


def sign(message_bytes: bytes, sender: str, use_backup: bool = False) -> bytes | None:
    """
    Sign message_bytes with the sender's S/MIME certificate.
    Returns signed message bytes or None if no cert is available / signing fails.
    If use_backup=True, falls back to key.pem.bak when no key.pem is present.
    """
    # Widerrufene (v1.12.124) und abgelaufene (v1.12.145) Zertifikate signieren nicht.
    paths = smime_store.get_signing_paths(sender, allow_backup=use_backup, nur_unwiderrufen=True,
                                          nur_gueltig=True)
    if not paths:
        nur_abgelaufen(sender)
        return None

    cert_path, key_path = paths

    try:
        with tempfile.NamedTemporaryFile(suffix=".eml", delete=False) as tmp:
            tmp.write(message_bytes)
            tmp_path = tmp.name

        cmd = [
            "openssl", "smime", "-sign",
            "-in", tmp_path,
            "-signer", str(cert_path),
            "-inkey", str(key_path),
            "-md", "sha256",
            "-outform", "SMIME",
        ]
        # Zwischenzertifikate mitschicken (RFC 8551 §2.4.1) — ohne sie bildet
        # Outlook die Kette offline nicht und zeigt die Signatur zuerst
        # „ungültig“ (smime_store, Abschnitt Kette).
        kette = smime_store.kette_pfad(cert_path)
        if kette:
            cmd += ["-certfile", str(kette)]
        passin, umgebung = smime_store.openssl_passin()
        cmd += passin
        result = subprocess.run(
            cmd,
            env=umgebung,
            capture_output=True,
            timeout=15,
        )
        Path(tmp_path).unlink(missing_ok=True)

        if result.returncode != 0:
            log.error("openssl smime sign failed for %s: %s",
                      sender, result.stderr.decode(errors="replace"))
            return None

        # openssl puts envelope headers (To, From, Subject, …) only inside the
        # signed content, not on the outer multipart/signed wrapper. Graph API
        # needs them on the outer message to route the mail correctly.
        # Re-serialise via Python email library to add missing headers, then
        # normalise to CRLF (openssl outputs bare LF on Linux).
        original = _email_mod.message_from_bytes(message_bytes)
        signed_msg = _email_mod.message_from_bytes(result.stdout)
        import huelle
        huelle.uebernehmen(signed_msg, original)

        # Mark the outer wrapper so the EXO transport rule recognises this as
        # already processed and does not route it back through our connector.
        loop_detector.mark_as_signed(signed_msg)

        out = signed_msg.as_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        # Normalize legacy x- MIME type names to RFC 3851/5751 names
        out = out.replace(b"x-pkcs7-signature", b"pkcs7-signature")

        import stats
        stats.increment("smime_signed")
        log.info("S/MIME signed for sender=%s", sender)
        return out

    except Exception as exc:
        log.error("S/MIME signing error for %s: %s", sender, exc)
        return None


async def sign_async(message_bytes: bytes, sender: str) -> bytes | None:
    """
    Sign message_bytes for sender.
    Prefers Azure Key Vault if configured and the key exists there.
    Falls back to local openssl subprocess signing.
    Returns signed bytes or None if signing fails / no cert available.
    """
    if nur_abgelaufen(sender):
        return None                         # weder Key Vault noch lokal (Standard abgelaufen)
    try:
        import keyvault
        zustand = await keyvault.key_zustand(sender) if keyvault.is_configured() else keyvault.KEY_FEHLT
        if zustand in (keyvault.KEY_VERWEIGERT, keyvault.KEY_FEHLER):
            # Nicht „kein Schlüssel im Vault“, sondern „Vault nicht lesbar“ —
            # derselbe Weg wie bei einer Störung (strict: nicht signieren).
            raise RuntimeError(f"Schlüssel im Key Vault nicht lesbar ({zustand})")
        if zustand == keyvault.KEY_VORHANDEN:
            log.debug("S/MIME sign_async: trying Key Vault for %s", sender)
            cert_path = smime_store.get_signing_cert_path(sender, nur_unwiderrufen=True,
                                                          nur_gueltig=True)
            if cert_path and cert_path.exists():
                import cms_sign
                kette = smime_store.kette_pfad(cert_path)
                result = await cms_sign.sign_smime_keyvault(
                    message_bytes, sender, cert_path.read_bytes(),
                    kette.read_bytes() if kette else b"",
                )
                if result:
                    import stats
                    stats.increment("smime_signed")
                    log.info("S/MIME signed via Key Vault for sender=%s", sender)
                    return result
                log.warning("Key Vault signing failed for %s — falling back to local openssl", sender)
            else:
                log.warning(
                    "Key Vault key exists for %s but no local cert found — falling back to local openssl",
                    sender,
                )
    except Exception as exc:
        import settings_store
        if settings_store.get("KV_KEY_MODE") == "strict":
            log.error(
                "Key Vault unavailable for %s (strict mode, no fallback): %s", sender, exc
            )
            return None
        log.warning(
            "Key Vault unavailable for %s — trying local backup key: %s", sender, exc
        )

    # Fallback: local key or backup key (key.pem.bak) when KV is unavailable
    log.debug("S/MIME sign_async: using local openssl for %s", sender)
    return sign(message_bytes, sender, use_backup=True)
