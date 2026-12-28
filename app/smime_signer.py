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

import huelle
import loop_detector
import smime_spur
import smime_store

log = logging.getLogger(__name__)


def nur_abgelaufen(sender: str) -> bool:
    """Hat *sender* ein Signaturzertifikat, aber keines, das zeitlich gültig UND
    unwiderrufen ist? Dann geht die Mail unsigniert — und das
    wird hier sichtbar gemacht: Kennzahl `smime_unsigniert_abgelaufen` (Übersicht,
    Tagesbericht) und Protokoll. Die Verwaltung erfährt es zusätzlich aus der
    Ablaufmail (notification.send_cert_expiry_alert), die das so benennt.

    Mit dem abgelaufenen Zertifikat weiterzusignieren hiesse: Jeder Empfänger
    sähe eine ungültige Signatur."""
    gueltig = (smime_store.get_signing_paths(sender, allow_backup=True, nur_unwiderrufen=True,
                                             nur_gueltig=True)
               or smime_store.get_signing_cert_path(sender, nur_unwiderrufen=True, nur_gueltig=True))
    if gueltig:
        return False
    # „Vorhanden“ OHNE Widerrufsfilter: Auch ein nur noch widerrufenes Zertifikat
    # (Knopf „Widerrufen“, Widerruf vor einer gescheiterten Neuausstellung) lässt
    # die Post unsigniert — und muss ebenso gezählt werden.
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
            tmp.write(huelle.inhalt(message_bytes))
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

        # openssl gibt nur die Hülle mit Content-Type aus. To, From, Subject … kommen aus dem Original auf die äußere
        # Nachricht; Graph braucht sie dort zum Zustellen.
        # Re-serialise via Python email library to add missing headers, then
        # normalise to CRLF (openssl outputs bare LF on Linux).
        original = _email_mod.message_from_bytes(message_bytes)
        signed_msg = _email_mod.message_from_bytes(result.stdout)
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
        smime_spur.merken(smime_spur.SIGNIERT, sender, cert_path.read_bytes(), smime_spur.ort(key_path))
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
                cert_pem = cert_path.read_bytes()
                zustand, version = await keyvault.version_zum_zertifikat(sender, cert_pem)
                if zustand == keyvault.KEY_VORHANDEN:
                    kette = smime_store.kette_pfad(cert_path)
                    result = await cms_sign.sign_smime_keyvault(
                        message_bytes, sender, cert_pem, kette.read_bytes() if kette else b"", version=version)
                    if result:
                        import stats
                        stats.increment("smime_signed")
                        log.info("S/MIME signed via Key Vault for sender=%s", sender)
                        smime_spur.merken(smime_spur.SIGNIERT, sender, cert_pem, smime_spur.VAULT)
                        return result
                    # Als Störung behandeln: Im Modus „Strikt“ darf auch eine liegengebliebene Kopie nicht signieren.
                    raise RuntimeError("Signieren im Key Vault fehlgeschlagen")
                if zustand != keyvault.KEY_FEHLT:
                    raise RuntimeError(f"Schlüssel zum Zertifikat im Key Vault nicht bestimmbar ({zustand})")
                # Wie „kein Schlüssel im Vault“: Der Vault kennt nur Schlüssel anderer Zertifikate dieser Adresse.
                log.info("S/MIME: Schlüssel zum aktuellen Zertifikat von %s liegt nicht im Key Vault, "
                         "signiert wird mit dem lokalen Schlüssel", sender)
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
