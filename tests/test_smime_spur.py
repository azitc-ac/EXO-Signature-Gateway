"""Das Mailprotokoll nennt je Mail das wirklich benutzte Zertifikat."""
import asyncio
import json
import sqlite3
import subprocess

import pytest
from cryptography import x509

import handler
import mail_audit
import smime_decrypt
import smime_encrypt
import smime_signer
import smime_spur
import smime_store
from test_enc_gemischte_empfaenger import ENC, MIT_A, MIT_B, _Sitzung, _Umschlag, anlage  # noqa: F401
from test_key_vault_schluessel_zum_zertifikat import EMAIL, MAIL, _slot, _standard, vault  # noqa: F401


@pytest.fixture
def protokoll(tmp_path, monkeypatch):
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "mail_audit.db")
    mail_audit.init_db()

    def zeile(aktion="smime_signed", **mehr):
        mail_audit.log_event(sender=EMAIL, recipients=["a@b.example"], subject="x", message_id="<1@x>", action=aktion,
                             smime=smime_spur.eintraege(aktion), **mehr)
        return json.loads(mail_audit.suchen()["events"][0]["smime"] or "[]")
    smime_spur.beginnen()
    return zeile


def zertifikat(ordner):
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(ordner / "k.pem"), "-out",
                    str(ordner / "c.pem"), "-days", "1", "-subj", "/CN=max@firma.at"], check=True, capture_output=True)
    return (ordner / "c.pem").read_bytes()


def _cert(slot):
    return x509.load_pem_x509_certificate((smime_store.SMIME_DIR / EMAIL / "certs" / slot / "cert.pem").read_bytes())


def _erwartet(slot, art, schluessel):
    c = _cert(slot)
    return {"art": art, "adresse": EMAIL, "bis": c.not_valid_after_utc.strftime("%Y-%m-%d"), "serie": format(c.serial_number, "X"),
            "aussteller": "", "schluessel": schluessel}


def test_signiert_aus_vault_vom_gateway_und_mit_der_kopie(vault, protokoll):  # noqa: F811
    alt, key = _slot("key.pem.bak")
    vault.importieren(key)
    neu, _ = _slot("key.pem")
    for slot, ort in ((neu, "Gateway"), (alt, "Key Vault")):
        _standard(slot)
        smime_spur.beginnen()
        assert asyncio.run(smime_signer.sign_async(MAIL, EMAIL))
        assert protokoll() == [_erwartet(slot, "signiert", ort)]
    vault.sign_status = 500
    smime_spur.beginnen()
    assert asyncio.run(smime_signer.sign_async(MAIL, EMAIL))
    assert protokoll() == [_erwartet(alt, "signiert", "Kopie auf dem Gateway")]


def _verschluesselt(slot):
    pfad = smime_store.SMIME_DIR / EMAIL / "certs" / slot / "cert.pem"
    r = subprocess.run(["openssl", "cms", "-encrypt", "-aes256", str(pfad)], input=MAIL, capture_output=True, check=True)
    return b"To: " + EMAIL.encode() + b"\r\n" + r.stdout


def test_entschluesselt_nennt_das_zertifikat_der_mail_nicht_den_standard(vault, protokoll, monkeypatch):  # noqa: F811
    import keyvault
    monkeypatch.setattr(keyvault, "is_configured", lambda: False)
    alt, _ = _slot("key.pem")
    _slot("key.pem")                                            # neuer Standard
    assert asyncio.run(smime_decrypt.decrypt(_verschluesselt(alt), EMAIL))
    assert protokoll("smime_decrypted") == [_erwartet(alt, "entschluesselt", "Gateway")]


def test_verschluesselt_nennt_jeden_empfaenger(vault, protokoll, monkeypatch):  # noqa: F811
    slot, _ = _slot()
    pfad = smime_store.SMIME_DIR / EMAIL / "certs" / slot / "cert.pem"
    monkeypatch.setattr(smime_store, "verschluesselungs_cert_path", lambda r: None if r.startswith("ohne") else pfad)
    import settings_store
    monkeypatch.setitem(settings_store._data, "CRL_CHECK", False)
    assert smime_encrypt.encrypt(MAIL, ["a@b.example", "ohne@b.example"]) == (None, ["ohne@b.example"])
    assert protokoll("smime_encrypted") == [], "gescheitert: nichts zu melden"
    assert smime_encrypt.encrypt(MAIL, ["a@b.example", "c@b.example"])[0]
    assert [(z["art"], z["adresse"]) for z in protokoll("smime_encrypted")] == [("verschluesselt", "a@b.example"),
                                                                               ("verschluesselt", "c@b.example")]
    assert protokoll("portal") == [], "über das Portal ging nichts Signiertes hinaus"
    smime_spur.beginnen()
    assert smime_encrypt.encrypt(MAIL, [f"n{i}@b.example" for i in range(25)])[0]
    z = protokoll("smime_encrypted")
    assert len(z) == 21 and z[-1] == {"weitere": 5}


def test_unlesbares_zertifikat_haelt_nichts_auf(protokoll):
    smime_spur.merken(smime_spur.SIGNIERT, EMAIL, b"kaputt")
    assert protokoll() == []


def test_bestehende_datenbank_bekommt_die_spalte(tmp_path, monkeypatch):
    pfad = tmp_path / "alt.db"
    with sqlite3.connect(pfad) as c:
        c.execute("CREATE TABLE mail_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, sender TEXT, recipients TEXT, subject TEXT, "
                  "message_id TEXT, action TEXT, size_bytes INTEGER, processing_ms INTEGER, error TEXT)")
        c.execute("INSERT INTO mail_log (ts, sender, action) VALUES ('2026-12-01T00:00:00Z', 'max@firma.at', 'smime_signed')")
    monkeypatch.setattr(mail_audit, "DB_PATH", pfad)
    mail_audit.init_db()
    assert mail_audit.suchen()["events"][0]["smime"] is None
    mail_audit.log_event(sender=EMAIL, recipients=[], subject="", message_id="", action="smime_signed", smime=[{"art": "signiert"}])
    assert json.loads(mail_audit.suchen()["events"][0]["smime"]) == [{"art": "signiert"}]


def test_der_mailweg_schreibt_die_angaben_in_die_zeile(anlage, tmp_path):  # noqa: F811
    """Zwei Mails nacheinander: Jede Zeile nennt nur ihr eigenes Zertifikat."""
    pem = zertifikat(tmp_path)
    zeilen = []

    def encrypt(_roh, rcpts):
        for r in rcpts:
            smime_spur.merken(smime_spur.VERSCHLUESSELT, r, pem)
        return ENC, []
    anlage["mp"].setattr(smime_encrypt, "encrypt", encrypt)
    anlage["mp"].setattr(mail_audit, "log_event", lambda **k: zeilen.append((k["action"], [z["adresse"] for z in k["smime"]])))

    async def beide():
        for r in (MIT_A, MIT_B):
            await handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag([r], r))
    asyncio.run(beide())
    assert zeilen == [("smime_encrypted", [MIT_A]), ("smime_encrypted", [MIT_B])]
