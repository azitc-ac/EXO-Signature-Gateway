"""S/MIME decryption — local key (openssl) or Azure Key Vault (RSA1_5 + symmetric)."""
import base64
import email as _email_mod
import email.policy
import logging
import re
import subprocess

import smime_spur
import smime_store

log = logging.getLogger(__name__)

# Name, Doppelpunkt und eine Zeile ohne Steuerzeichen (ein einzelner Doppelpunkt käme in Zufallsbytes zu oft vor).
_KOPFZEILE = re.compile(rb"[A-Za-z][!-9;-~]+[ \t]*:[^\x00-\x08\x0a-\x1f\x7f]*\r?\n")
_STEUERZEICHEN = re.compile(rb"[\x00-\x08\x0e-\x1f\x7f]")


def ist_nachricht(inhalt: bytes) -> bool:
    """Sieht der entschlüsselte Inhalt wie eine Nachricht aus? Kopfzeile am Anfang, sonst wenigstens lesbarer Text.

    ⚠️ Rückgabewert 0 von `openssl cms -decrypt` belegt das nicht. Passt der Sitzungsschlüssel nicht, rechnet OpenSSL
    absichtlich mit einem zufälligen weiter (Schutz gegen Bleichenbacher-Angriffe), und in etwa einem von 256 Fällen
    sind die Füllbytes trotzdem gültig: Es kommen Zufallsbytes heraus, ohne Fehlermeldung."""
    if _KOPFZEILE.match(inhalt):
        return True
    if _STEUERZEICHEN.search(inhalt):
        return False
    try:
        inhalt.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _schluessel_passt(cert_path, key_path) -> bool:
    """False nur bei nachgewiesen fremdem Schlüssel. Lässt sich eine der Dateien nicht lesen, entscheidet openssl."""
    from cryptography import x509 as _x509
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    try:
        paar = (_x509.load_pem_x509_certificate(cert_path.read_bytes()).public_key(),
                smime_store.schluessel_laden(key_path.read_bytes()).public_key())
        a, b = (k.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo) for k in paar)
    except Exception:                                       # noqa: BLE001
        return True
    return a == b


def _decrypt_local(message_bytes: bytes, recipient: str) -> bytes | None:
    """Decrypt using a local key file (key.pem or key.pem.bak).

    Alle Slots des Postfachs, der Standard zuerst (smime_store.entschluessel_paare):
    Nur mit dem Standard-Slot bliebe nach einer Erneuerung Post an das alte
    Zertifikat verschlüsselt."""
    paare = smime_store.entschluessel_paare(recipient)
    if not paare:
        return None
    fehler = []
    for cert_path, key_path in paare:
        ergebnis, grund = _decrypt_mit(message_bytes, recipient, cert_path, key_path)
        if ergebnis is not None:
            if (cert_path, key_path) != paare[0]:
                log.info("S/MIME decrypted for recipient=%s with non-default cert slot %s",
                         recipient, cert_path.parent.name)
            return ergebnis
        fehler.append(f"{cert_path.parent.name}: {grund.strip()}")
    if empfaenger_passt(message_bytes, recipient) is False:
        log.warning("S/MIME: Mail für %s ist an ein Zertifikat verschlüsselt, das das Gateway nicht führt "
                    "(%d Zertifikat(e) geprüft) — nicht entschlüsselbar", recipient, len(paare))
    else:
        log.error("openssl cms -decrypt failed for %s (%d Zertifikat(e) versucht): %s",
                  recipient, len(paare), "; ".join(fehler))
    return None


def _decrypt_mit(message_bytes: bytes, recipient: str, cert_path, key_path) -> tuple[bytes | None, str]:
    if not _schluessel_passt(cert_path, key_path):
        return None, "Schlüssel passt nicht zum Zertifikat"
    passin, umgebung = smime_store.openssl_passin()
    cmd = [
        # cms statt smime: `openssl smime` liest nur PKCS#7 und bricht an jeder
        # Hülle mit EC-Empfänger ab (KeyAgreeRecipientInfo) — auch wenn der
        # eigene Empfänger darin RSA ist. `cms` liest beides (PKCS#7-Hüllen
        # byte-identisch).
        "openssl", "cms", "-decrypt",
        "-recip", str(cert_path),
        "-inkey", str(key_path),
        *passin,
    ]
    try:
        result = subprocess.run(cmd, input=message_bytes, capture_output=True,
                                timeout=15, env=umgebung)
        if result.returncode != 0:
            return None, result.stderr.decode(errors="replace")[:400]
        if not ist_nachricht(result.stdout):
            return None, "Ergebnis ist keine lesbare Nachricht (Mail beschädigt oder falscher Schlüssel)"
        log.info("S/MIME decrypted (local key) for recipient=%s", recipient)
        smime_spur.merken(smime_spur.ENTSCHLUESSELT, recipient, cert_path.read_bytes(), smime_spur.ort(key_path))
        return result.stdout, ""
    except Exception as exc:
        return None, str(exc)


def _umschlag_lesen(message_bytes: bytes):
    """CMS-EnvelopedData einer S/MIME-Mail, sonst None."""
    import base64
    import email as _email_mod
    from asn1crypto import cms as _cms
    try:
        msg = _email_mod.message_from_bytes(message_bytes, policy=_email_mod.policy.compat32)
        der = msg.get_payload(decode=True)
        if not der:
            roh = msg.get_payload()
            if isinstance(roh, str):
                der = base64.b64decode("".join(z for z in roh.splitlines() if z and not z.startswith("-----")))
        ci = _cms.ContentInfo.load(der)
        return ci["content"] if ci["content_type"].native == "enveloped_data" else None
    except Exception:                                       # noqa: BLE001
        return None


def empfaenger_passt(message_bytes: bytes, recipient: str) -> bool | None:
    """Nennt die Mail einen Zertifikats-Empfänger (Aussteller + Seriennummer bzw. SKI), den das Gateway für dieses
    Postfach führt? True/False; None, wenn sich das nicht feststellen lässt (Hülle nicht lesbar).

    False heißt: Die Mail ist an ein fremdes Zertifikat verschlüsselt — ein erwarteter Fall, kein Fehler des
    Gateways. True bei gescheiterter Entschlüsselung heißt dagegen: Es gibt ein passendes Zertifikat, und trotzdem
    gelingt es nicht — dann ist etwas kaputt."""
    env = _umschlag_lesen(message_bytes)
    if env is None:
        return None
    from cryptography import x509 as _x509
    certs = []
    for pfad in smime_store.entschluessel_zertifikate(recipient):
        try:
            certs.append(_x509.load_pem_x509_certificate(pfad.read_bytes()))
        except Exception:                                   # noqa: BLE001
            continue
    if not certs:
        return False
    return next(_empfaenger(env, certs), None) is not None


def _nennt(rid, cert, asn1_cert) -> bool:
    """Meint diese Empfängerangabe das Zertifikat? Aussteller UND Seriennummer, oder SKI."""
    from cryptography import x509 as _x509
    if rid.name == "issuer_and_serial_number":
        return (asn1_cert is not None and rid.chosen["serial_number"].native == cert.serial_number
                and rid.chosen["issuer"] == asn1_cert.issuer)
    if rid.name == "subject_key_identifier":
        kennung = bytes(rid.chosen)
    elif rid.name == "r_key_id":
        kennung = rid.chosen[0].native                      # nach Position: asn1crypto benennt das Feld zweierlei
    else:
        return False
    try:
        return cert.extensions.get_extension_for_class(_x509.SubjectKeyIdentifier).value.digest == kennung
    except Exception:                                       # noqa: BLE001
        return False


def _empfaenger(env, certs):
    """Alle Empfängereinträge, die zu einem der Zertifikate passen: (Zertifikat, Art, verschlüsselter Schlüssel).

    Art `ktri` = RSA, `kari` = Schlüsselaustausch (EC, z. B. CASTLE). Bei `kari` steht die Empfängerangabe eine
    Ebene tiefer, und ein Eintrag kann mehrere Empfänger nennen."""
    from asn1crypto import x509 as _ax509
    from cryptography.hazmat.primitives import serialization
    adern = []
    for c in certs:
        try:
            adern.append(_ax509.Certificate.load(c.public_bytes(serialization.Encoding.DER)))
        except Exception:                                   # noqa: BLE001
            adern.append(None)
    for ri in env["recipient_infos"]:
        try:
            angaben = ([ri.chosen] if ri.name == "ktri"
                       else list(ri.chosen["recipient_encrypted_keys"]) if ri.name == "kari" else [])
            treffer = [(c, ri.name, a["encrypted_key"].native)
                       for a in angaben for c, ac in zip(certs, adern) if _nennt(a["rid"], c, ac)]
        except Exception:                                   # noqa: BLE001
            continue
        yield from treffer


async def _decrypt_keyvault(message_bytes: bytes, recipient: str) -> bytes | None:
    """
    Decrypt S/MIME EnvelopedData via Azure Key Vault.

    Flow:
      1. Parse the MIME message → extract DER-encoded CMS ContentInfo
      2. Find the KeyTransRecipientInfo matching our cert (by serial number)
      3. Call KV POST /keys/{name}/decrypt with RSA1_5 → get session key
      4. Decrypt the content with AES-CBC or 3DES-CBC using the session key
    """
    import httpx
    from asn1crypto import cms as _cms
    from cryptography import x509 as _x509
    from cryptography.hazmat.primitives.asymmetric import rsa as _rsa
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.padding import PKCS7 as _PKCS7Padding
    from cryptography.hazmat.primitives.serialization import Encoding as _Encoding
    import keyvault as _kv

    # ── 1. Extract DER payload from MIME message ─────────────────────────────
    try:
        msg = _email_mod.message_from_bytes(message_bytes, policy=_email_mod.policy.compat32)
        der = msg.get_payload(decode=True)
        if not der:
            raw_payload = msg.get_payload()
            if isinstance(raw_payload, str):
                # Strip PEM armour if present
                lines = [l for l in raw_payload.splitlines()
                         if l and not l.startswith("-----")]
                der = base64.b64decode("".join(lines))
        if not der:
            log.error("KV decrypt: cannot extract PKCS7 payload for %s", recipient)
            return None
    except Exception as exc:
        log.error("KV decrypt: MIME parse failed for %s: %s", recipient, exc)
        return None

    # ── 2. Parse CMS EnvelopedData ───────────────────────────────────────────
    try:
        ci = _cms.ContentInfo.load(der)
        if ci["content_type"].native != "enveloped_data":
            log.error("KV decrypt: not enveloped_data for %s", recipient)
            return None
        env = ci["content"]
    except Exception as exc:
        log.error("KV decrypt: CMS parse failed for %s: %s", recipient, exc)
        return None

    # ── 3. Alle Zertifikate des Postfachs laden (Standard zuerst) ────────────
    # Nach einer Erneuerung verschlüsseln Partner noch eine Weile an das ALTE
    # Zertifikat; der Empfängereintrag wird deshalb über alle Slots gesucht.
    certs = []
    for cert_path in smime_store.entschluessel_zertifikate(recipient):
        try:
            certs.append(_x509.load_pem_x509_certificate(cert_path.read_bytes()))
        except Exception as exc:
            log.warning("KV decrypt: cert load failed for %s (%s): %s", recipient, cert_path.parent.name, exc)
    if not certs:
        log.warning("KV decrypt: kein Zertifikat für %s im Gateway", recipient)
        return None

    # ── 4. Passenden Empfängereintrag (Aussteller + Seriennummer bzw. SKI) ───
    passend = list(_empfaenger(env, certs))
    treffer = next(((c, k) for c, art, k in passend if art == "ktri"), None)
    if treffer is None and passend:
        log.info("KV decrypt: Zertifikat von %s hat einen EC-Schlüssel, der Key Vault entschlüsselt hier nur RSA", recipient)
        return None
    if treffer is None:
        log.warning("KV decrypt: Mail für %s ist an ein fremdes Zertifikat verschlüsselt "
                    "(%d Zertifikat(e) geprüft)", recipient, len(certs))
        return None
    our_cert, encrypted_key = treffer
    ist_standard = our_cert is certs[0]
    version = None
    pub = our_cert.public_key()
    if isinstance(pub, _rsa.RSAPublicKey):
        zustand, version = await _kv.version_zum_zertifikat(recipient, our_cert.public_bytes(_Encoding.PEM))
        if zustand == _kv.KEY_FEHLT:
            # Kein Fehler: Nach einer Erneuerung liegt der Schlüssel zunächst nur auf dem Gateway, decrypt() nimmt dann den.
            log.info("KV decrypt: Schlüssel zum Zertifikat (Seriennummer %X) von %s liegt nicht im Key Vault",
                     our_cert.serial_number, recipient)
            return None
    if version is None and not ist_standard:
        log.error("KV decrypt: no Key Vault key version matches the older certificate "
                  "(serial=%s) of %s", our_cert.serial_number, recipient)
        return None

    # ── 5. KV RSA1_5 decrypt → session key ──────────────────────────────────
    try:
        kv_token = await _kv._get_kv_token()
        if not kv_token:
            log.error("KV decrypt: cannot get KV token for %s", recipient)
            return None
        key_name = _kv._email_to_key_name(recipient)
        if version:
            key_name = f"{key_name}/{version}"      # Schlüsselversion, die zu diesem Zertifikat gehört
        enc_b64 = base64.urlsafe_b64encode(encrypted_key).rstrip(b"=").decode()
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{_kv.vault_url()}/keys/{key_name}/decrypt?api-version=7.4",
                headers={"Authorization": f"Bearer {kv_token}",
                         "Content-Type": "application/json"},
                json={"alg": "RSA1_5", "value": enc_b64},
            )
        if resp.status_code == 403 and "KeyOperationForbidden" in resp.text:
            log.warning("KV decrypt: key missing decrypt op for %s — patching key_ops", recipient)
            patched = await _kv.patch_key_ops(recipient, version)
            if patched:
                async with httpx.AsyncClient(timeout=15) as client2:
                    resp = await client2.post(
                        f"{_kv.vault_url()}/keys/{key_name}/decrypt?api-version=7.4",
                        headers={"Authorization": f"Bearer {kv_token}",
                                 "Content-Type": "application/json"},
                        json={"alg": "RSA1_5", "value": enc_b64},
                    )
        if resp.status_code != 200:
            log.error("KV decrypt: RSA1_5 failed HTTP %s for %s: %s",
                      resp.status_code, recipient, resp.text[:300])
            return None
        result_b64 = resp.json()["value"]
        pad = (4 - len(result_b64) % 4) % 4
        session_key = base64.urlsafe_b64decode(result_b64 + "=" * pad)
    except Exception as exc:
        log.error("KV decrypt: session key decrypt failed for %s: %s", recipient, exc)
        return None

    # ── 6. Symmetric decrypt ─────────────────────────────────────────────────
    try:
        eci = env["encrypted_content_info"]
        algo = eci["content_encryption_algorithm"]
        algo_name = algo["algorithm"].native or ""

        encrypted_content = eci["encrypted_content"].native
        if not encrypted_content:
            log.error("KV decrypt: no encrypted content for %s", recipient)
            return None

        # Extract IV from algorithm parameters (OctetString for CBC modes)
        params = algo["parameters"]
        iv: bytes = bytes(params) if params is not None else b"\x00" * 16

        algo_lower = algo_name.lower()
        if "aes" in algo_lower:
            cipher: Cipher = Cipher(algorithms.AES(session_key), modes.CBC(iv))
            block_bits = 128
        elif "des" in algo_lower:
            # Eingehend vorgegeben: Absender, die noch 3DES verschlüsseln, lassen
            # sich nur so lesen. Das Gateway selbst verschlüsselt nie mit 3DES.
            cipher = Cipher(algorithms.TripleDES(session_key), modes.CBC(iv))  # nosec B304
            block_bits = 64
        else:
            log.error("KV decrypt: unsupported cipher '%s' for %s", algo_name, recipient)
            return None

        decryptor = cipher.decryptor()
        padded = decryptor.update(encrypted_content) + decryptor.finalize()

        unpadder = _PKCS7Padding(block_bits).unpadder()
        plaintext = unpadder.update(padded) + unpadder.finalize()

        if not ist_nachricht(plaintext):
            log.error("KV decrypt: Ergebnis für %s ist keine lesbare Nachricht (Mail beschädigt oder falscher Schlüssel)",
                      recipient)
            return None
        log.info("S/MIME decrypted (Key Vault) for recipient=%s", recipient)
        smime_spur.merken(smime_spur.ENTSCHLUESSELT, recipient, our_cert.public_bytes(_Encoding.PEM), smime_spur.VAULT)
        return plaintext

    except Exception as exc:
        log.error("KV decrypt: symmetric decrypt failed for %s: %s", recipient, exc)
        return None


async def decrypt(message_bytes: bytes, recipient: str) -> bytes | None:
    """
    Decrypt an S/MIME enveloped-data message for recipient.

    Priority:
      1. Azure Key Vault (RSA1_5) — primary when KV is configured
      2. Local key file (key.pem or key.pem.bak) — fallback if KV unreachable
    """
    import keyvault as _kv
    if _kv.is_configured():
        log.debug("S/MIME decrypt: trying Key Vault for %s", recipient)
        result = await _decrypt_keyvault(message_bytes, recipient)
        if result is not None:
            return result
        # Nicht über den Key Vault lesbar: lokaler Schlüssel oder Kopie. Warum, steht in der Zeile davor.
        local = _decrypt_local(message_bytes, recipient)
        if local is not None:
            return local
        log.warning("S/MIME decrypt: weder Key Vault noch ein lokaler Schlüssel entschlüsselt die Mail für %s", recipient)
        return None

    # No KV — local only
    log.debug("S/MIME decrypt: no KV configured, trying local key for %s", recipient)
    result = _decrypt_local(message_bytes, recipient)
    if result is None:
        log.warning("S/MIME decrypt: no local key and Key Vault not configured for %s", recipient)
    return result
