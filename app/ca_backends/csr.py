"""Schlüssel-/CSR-Erzeugung für CSR-basierte Zertifikatsbestellungen.

Der private Schlüssel entsteht IMMER lokal im Gateway und verlässt es nie —
nur der CSR geht zum Hub/zur CA.
"""


def generate_key_and_csr_pem(email: str, schluesseltyp: str | None = None) -> tuple[bytes, bytes]:
    """Schlüssel + PEM-CSR (CN + rfc822-SAN = E-Mail).

    Typ und Größe aus `smime_schluessel` (Einstellung SMIME_SCHLUESSELTYP,
    Vorgabe RSA-3072) — bis 03.12.2026 stand hier fest RSA-2048.
    Rückgabe: (key_pem, csr_pem).
    """
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization

    import smime_schluessel
    key = smime_schluessel.erzeugen(schluesseltyp)
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    csr = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, email)]))
        .add_extension(x509.SubjectAlternativeName([x509.RFC822Name(email)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    csr_pem = csr.public_bytes(serialization.Encoding.PEM)
    return key_pem, csr_pem
