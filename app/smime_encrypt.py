"""S/MIME encryption — Python CMS (cryptography + asn1crypto) primary, openssl fallback."""
import base64
import logging
import os
import subprocess
import tempfile
from pathlib import Path

import smime_spur
import smime_store

log = logging.getLogger(__name__)

# DER OID for id-envelopedData: 1.2.840.113549.1.7.3
_OID_ENVELOPED_DATA = bytes([
    0x06, 0x09,
    0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x07, 0x03,
])


def _der_len(n: int) -> bytes:
    """Minimal DER length encoding."""
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _pem_to_der(data: bytes) -> bytes:
    if b"-----BEGIN" not in data:
        return data
    lines = [l for l in data.splitlines() if l and not l.startswith(b"-----")]
    return base64.b64decode(b"".join(lines))


def encrypt(message_bytes: bytes, recipients: list[str]) -> tuple[bytes | None, list[str]]:
    """Wie _encrypt; bei Erfolg wird das Zertifikat je Empfänger fürs Mailprotokoll gemerkt."""
    benutzt: list[tuple[str, Path]] = []
    ergebnis, missing = _encrypt(message_bytes, recipients, benutzt)
    if ergebnis:
        for rcpt, pfad in benutzt:
            smime_spur.merken(smime_spur.VERSCHLUESSELT, rcpt, pfad.read_bytes())
    return ergebnis, missing


def _encrypt(message_bytes: bytes, recipients: list[str], benutzt: list[tuple[str, Path]]) -> tuple[bytes | None, list[str]]:
    """
    Encrypt message_bytes for all recipients (AES-256-CBC).

    Returns (encrypted_bytes, missing_emails).
    If any recipient cert is missing → (None, [missing...]).
    If encryption fails → (None, []).
    `benutzt` bekommt (Empfänger, Zertifikatsdatei).
    """
    cert_paths: list[Path] = []
    missing: list[str] = []

    for rcpt in recipients:
        # Eigene Postfächer (Schlüssel nur hier) zählen als „ohne Zertifikat“ —
        # siehe smime_store.verschluesselungs_cert_path.
        path = smime_store.verschluesselungs_cert_path(rcpt)
        if not path:
            missing.append(rcpt)
            continue
        # ⚠️ Ein vorhandenes Zertifikat ist noch kein gültiges. Die blosse
        # Anwesenheit genügt nicht — Empfängerzertifikate kommen zum Teil
        # automatisch herein (smime_harvest aus signierten Eingangsmails); ohne
        # Prüfung würde, was einmal im Bestand war, weiterbenutzt, und
        # Abgelaufene würden stillschweigend zum Verschlüsseln genommen.
        #
        # Ungültige zählen wie fehlende: Dafür gibt es beim Aufrufer bereits
        # einen Weg — das Nachrichtenportal, ersatzweise eine Unzustellbarkeits-
        # meldung. Die Nachricht geht also weiterhin hinaus, nur nicht an einen
        # Schlüssel, dem nicht mehr zu trauen ist.
        gueltig, grund = smime_store.zeitlich_gueltig(path)
        if not gueltig:
            log.warning("S/MIME: Zertifikat für %s wird NICHT benutzt — %s", rcpt, grund)
            import stats
            stats.increment("cert_ungueltig")
            missing.append(rcpt)
            continue

        # Stufe 2: Widerruf. Erst NACH der zeitlichen Prüfung — die braucht kein
        # Netz und sortiert die einfachen Fälle vorweg aus, bevor jemand eine
        # Sperrliste lädt.
        import settings_store as _ss
        if _ss.get("CRL_CHECK") is not False:
            import crl_check
            import stats
            ok, vermerk = crl_check.widerruf_geprueft(path)
            if not ok:
                # Widerruf und Störung getrennt zählen: Das eine gehört aus dem
                # Bestand entfernt, das andere ist womöglich die eigene Firewall.
                stats.increment("cert_widerrufen" if "widerrufen" in vermerk
                                else "cert_crl_unerreichbar")
                log.warning("S/MIME: Zertifikat für %s wird NICHT benutzt — %s", rcpt, vermerk)
                missing.append(rcpt)
                continue
            if vermerk:
                # Kein Verteilungspunkt im Zertifikat — kein Fehler, aber die
                # Prüfung greift hier nicht. Ohne Zahl bliebe unbemerkt, für
                # welchen Teil des Bestands das gilt.
                stats.increment("cert_ohne_crl")
                log.info("S/MIME: Zertifikat für %s %s — Widerruf nicht prüfbar", rcpt, vermerk)

        cert_paths.append(path)
        benutzt.append((rcpt, path))

    if missing:
        return None, missing

    import huelle
    message_bytes = huelle.inhalt(message_bytes)
    # Primary: native Python CMS — nur RSA (KeyTransRecipientInfo). EC-Empfänger
    # (z. B. CASTLE, P-256) brauchen KeyAgreeRecipientInfo (ECDH, RFC 5753) —
    # das kann `openssl cms`, und es geht dann gleich dorthin.
    if not all(_ist_rsa(p) for p in cert_paths):
        log.info("S/MIME: Empfänger mit Nicht-RSA-Zertifikat — Verschlüsselung über openssl cms")
        return _encrypt_openssl(message_bytes, [str(p) for p in cert_paths])
    try:
        result = _encrypt_cms(message_bytes, cert_paths)
        if result:
            import stats
            stats.increment("smime_encrypted")
            log.info("S/MIME encrypted (CMS) for %d recipient(s)", len(recipients))
            return result, []
    except Exception as exc:
        log.warning("CMS encrypt failed — falling back to openssl: %s", exc)

    # Fallback: openssl cms -binary — verschlüsselt die Bytes unverändert (alle Teile)
    return _encrypt_openssl(message_bytes, [str(p) for p in cert_paths])


def _ist_rsa(cert_path: Path) -> bool:
    from cryptography import x509 as _x509
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
    try:
        cert = _x509.load_der_x509_certificate(_pem_to_der(cert_path.read_bytes()))
        return isinstance(cert.public_key(), RSAPublicKey)
    except Exception:                                    # noqa: BLE001
        return False


def _encrypt_cms(message_bytes: bytes, cert_paths: list[Path]) -> bytes | None:
    """
    Build a CMS EnvelopedData that wraps ALL MIME parts intact.

    The entire MIME byte stream (multipart/related with CID images included) is
    encrypted as a single octet blob. Openssl smime -encrypt only took the first
    MIME part, silently dropping inline image parts. This implementation feeds the
    raw bytes to AES-256-CBC directly — nothing is stripped.
    """
    from cryptography import x509 as _x509
    from cryptography.hazmat.primitives.asymmetric import padding as _apad
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.padding import PKCS7 as _PKCS7
    from asn1crypto import cms as _cms, core as _core, x509 as _asn1_x509

    # ── 1. AES-256-CBC session key + IV ─────────────────────────────────────
    session_key = os.urandom(32)
    iv = os.urandom(16)

    padder = _PKCS7(128).padder()
    padded = padder.update(message_bytes) + padder.finalize()
    cipher = Cipher(algorithms.AES(session_key), modes.CBC(iv))
    enc = cipher.encryptor()
    enc_content = enc.update(padded) + enc.finalize()

    # ── 2. KeyTransRecipientInfo per recipient (RSA PKCS#1 v1.5) ────────────
    ri_list = []
    for cert_path in cert_paths:
        der = _pem_to_der(cert_path.read_bytes())

        crypt_cert = _x509.load_der_x509_certificate(der)
        pub_key = crypt_cert.public_key()
        if not isinstance(pub_key, RSAPublicKey):
            raise TypeError(
                f"Non-RSA recipient cert not supported in CMS encrypt: {cert_path.name}"
            )
        enc_key = pub_key.encrypt(session_key, _apad.PKCS1v15())

        asn1_cert = _asn1_x509.Certificate.load(der)
        tbs = asn1_cert["tbs_certificate"]

        ktri = _cms.KeyTransRecipientInfo({
            "version": _cms.CMSVersion(0),
            "rid": _cms.RecipientIdentifier(
                name="issuer_and_serial_number",
                value=_cms.IssuerAndSerialNumber({
                    "issuer": tbs["issuer"],
                    "serial_number": tbs["serial_number"],
                }),
            ),
            "key_encryption_algorithm": _cms.KeyEncryptionAlgorithm({
                "algorithm": _cms.KeyEncryptionAlgorithmId("rsa"),
            }),
            "encrypted_key": _core.OctetString(enc_key),
        })
        ri_list.append(_cms.RecipientInfo(name="ktri", value=ktri))

    # ── 3. EncryptedContentInfo ──────────────────────────────────────────────
    eci = _cms.EncryptedContentInfo({
        "content_type": _cms.ContentType("data"),
        "content_encryption_algorithm": _cms.EncryptionAlgorithm({
            "algorithm": _cms.EncryptionAlgorithmId("aes256_cbc"),
            "parameters": _core.OctetString(iv),
        }),
        "encrypted_content": _core.OctetString(enc_content),
    })

    # ── 4. EnvelopedData ─────────────────────────────────────────────────────
    env = _cms.EnvelopedData({
        "version": _cms.CMSVersion(0),
        "recipient_infos": _cms.RecipientInfos(ri_list),
        "encrypted_content_info": eci,
    })

    # ── 5. ContentInfo — manual DER (avoids asn1crypto OID-keyed Any quirks) ─
    env_der = env.dump()
    body = _OID_ENVELOPED_DATA + b"\xa0" + _der_len(len(env_der)) + env_der
    ci_der = b"\x30" + _der_len(len(body)) + body

    # ── 6. MIME wrapper ──────────────────────────────────────────────────────
    b64 = base64.encodebytes(ci_der).decode("ascii")
    return (
        b"MIME-Version: 1.0\r\n"
        b'Content-Disposition: attachment; filename="smime.p7m"\r\n'
        b'Content-Type: application/pkcs7-mime;'
        b' smime-type=enveloped-data; name="smime.p7m"\r\n'
        b"Content-Transfer-Encoding: base64\r\n"
        b"\r\n"
        + b64.encode("ascii")
    )


def _encrypt_openssl(
    message_bytes: bytes, cert_path_strs: list[str]
) -> tuple[bytes | None, list[str]]:
    """Verschlüsseln über `openssl cms` — für Nicht-RSA-Empfänger und als
    Rückfall. NICHT `openssl smime`: Das baut PKCS#7 und kennt nur RSA
    (KeyTransRecipientInfo); an einem EC-Zertifikat scheitert es mit „Error
    creating PKCS#7 structure“. `-binary` gibt die Bytes unverändert hinein,
    sodass alle MIME-Teile erhalten bleiben (entschlüsselt byte-identisch zum
    Original)."""
    try:
        with tempfile.NamedTemporaryFile(suffix=".eml", delete=False) as tmp:
            tmp.write(message_bytes)
            tmp_path = Path(tmp.name)

        result = subprocess.run(
            ["openssl", "cms", "-encrypt", "-aes256", "-binary",
             "-in", str(tmp_path)] + cert_path_strs,
            capture_output=True,
            timeout=15,
        )
        tmp_path.unlink(missing_ok=True)

        if result.returncode != 0:
            log.error("openssl cms -encrypt failed: %s",
                      result.stderr.decode(errors="replace")[:400])
            return None, []

        import stats
        stats.increment("smime_encrypted")
        log.info("S/MIME encrypted (openssl cms) for %d recipient(s)",
                 len(cert_path_strs))
        out = result.stdout.replace(b"application/x-pkcs7-mime",
                                    b"application/pkcs7-mime")
        return out, []

    except Exception as exc:
        log.error("S/MIME openssl encryption error: %s", exc)
        return None, []
