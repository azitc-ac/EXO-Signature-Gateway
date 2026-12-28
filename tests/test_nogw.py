"""#nogw im Betreff: die Mail geht unberührt durch das Gateway.

Ohne Verschlüsselungswunsch: keine Signatur, kein Banner, kein Disclaimer, keine S/MIME-Signierung; nur das
Kürzel fehlt im Betreff. MIT Verschlüsselungswunsch gewinnt die Verschlüsselung (nie Klartext aus Versehen):
dann entfallen nur Signatur, Banner und Disclaimer. Durch den echten `handle_DATA`.
"""
import asyncio
from pathlib import Path
import email

import pytest

import handler
import nogw
import settings_store
from test_zusatz_ohne_signatur import ABS, _Sitzung, _Umschlag, _mail, anlage  # noqa: F401
import test_verschluesselung_nie_klartext as nk
from test_verschluesselung_nie_klartext import anlage as nk_anlage  # noqa: F401

pytestmark = pytest.mark.usefixtures("gateway_signiert")


def _lauf(anlage, content):
    asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(content)))
    daten = next(a for a in anlage["_zugestellt"][-1] if isinstance(a, (bytes, bytearray)))
    msg = email.message_from_bytes(daten)
    teil = next(p for p in msg.walk() if p.get_content_type() == "text/html")
    return msg, teil.get_payload(decode=True).decode()


# ── Erkennung: nur das ganze Wort, Schreibweise egal ───────────────────────────
@pytest.mark.parametrize("betreff,treffer", [
    ("Hallo #nogw", True), ("#NoGW Hallo", True), ("Hallo #nogw bitte", True), ("Hallo #nogw.", True),
    ("Hallo #nogwxyz", False), ("Hallo x#nogw", False), ("Hallo nogw", False), ("Hallo ##nogw", False),
    ("", False),
])
def test_erkennung_ganzes_wort(betreff, treffer):
    assert nogw.im_betreff(betreff) is treffer


def test_entfernen_laesst_rest_unveraendert():
    assert nogw.entfernen("Angebot #nogw Q4") == "Angebot Q4"
    assert nogw.entfernen("#NOGW Angebot") == "Angebot"
    assert nogw.entfernen("Angebot #nogw") == "Angebot"
    assert nogw.entfernen("Angebot #nogwxyz") == "Angebot #nogwxyz"


# ── Durchreichen ohne Verschlüsselung ──────────────────────────────────────────
def test_unberuehrt_durchgereicht_ohne_kuerzel_im_betreff(anlage):
    msg, text = _lauf(anlage, _mail(betreff="Angebot #nogw Q4"))
    assert msg["Subject"] == "Angebot Q4"
    assert "[Sig]" not in text and "[Ban]" not in text and "[Dis]" not in text
    assert "<p>Text</p>" in text
    assert msg["X-Sig-Applied"], "Schleifenschutz: ohne Marke holte die Transportregel die Mail zurück"


def test_gegenprobe_ohne_kuerzel_wird_signiert(anlage):
    _, text = _lauf(anlage, _mail(betreff="Angebot Q4"))
    assert "[Sig]" in text and "[Ban]" in text and "[Dis]" in text


def test_kuerzel_als_teilwort_loest_nichts_aus(anlage):
    msg, text = _lauf(anlage, _mail(betreff="Angebot #nogwxyz"))
    assert msg["Subject"] == "Angebot #nogwxyz" and "[Sig]" in text


def test_keine_smime_signierung(anlage, monkeypatch):
    anlage["SMIME_SIGNING_ENABLED"] = True
    anlage["MAILBOX_CONFIG"][ABS]["smime"] = True
    import smime_signer
    aufrufe = []

    async def sign_async(raw, absender):
        aufrufe.append(absender)
        return None
    monkeypatch.setattr(smime_signer, "sign_async", sign_async)
    _lauf(anlage, _mail(betreff="Angebot Q4"))
    assert aufrufe, "Gegenprobe: ohne #nogw wird signiert"
    aufrufe.clear()
    msg, text = _lauf(anlage, _mail(betreff="Angebot #nogw"))
    assert not aufrufe and "[Sig]" not in text


def test_gilt_nur_fuer_diese_mail_antwort_wird_normal_behandelt(anlage):
    _lauf(anlage, _mail(betreff="Angebot #nogw"))
    msg, text = _lauf(anlage, _mail(betreff="AW: Angebot"))
    assert "[Sig]" in text


def test_schalter_aus_kuerzel_bleibt_stehen_und_mail_wird_normal_signiert(anlage):
    anlage["NOGW_ERLAUBT"] = False
    msg, text = _lauf(anlage, _mail(betreff="Angebot #nogw"))
    assert "#nogw" in msg["Subject"] and "[Sig]" in text


def test_protokoll_und_zaehler(anlage, monkeypatch):
    ereignisse = []
    import mail_audit
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: ereignisse.append((kw["action"], kw["subject"])))
    _lauf(anlage, _mail(betreff="Streng geheimer Betreff #nogw"))
    assert ereignisse and ereignisse[-1][0] == "nogw_durchgereicht"
    assert "geheim" not in ereignisse[-1][1], "der Betreff gehört nicht ins Protokoll"


# ── Verschlüsselung gewinnt ────────────────────────────────────────────────────
def _text(roh: bytes) -> str:
    teil = next(p for p in email.message_from_bytes(roh).walk() if p.get_content_maintype() == "text")
    return teil.get_payload(decode=True).decode()


def _enc_lauf(a, betreff):
    import smime_encrypt
    gesehen = []

    def encrypt(raw, rcpts):
        gesehen.append(raw)
        return nk.ENC, []
    a["mp"].setattr(smime_encrypt, "encrypt", encrypt)
    asyncio.run(handler.SignatureHandler().handle_DATA(None, nk._Sitzung(), nk._Umschlag(nk._mail(betreff))))
    return gesehen


def test_nogw_mit_enc_wird_verschluesselt_ohne_signatur(request):
    a = request.getfixturevalue("nk_anlage")
    gesehen = _enc_lauf(a, "Vertrag #enc #nogw")
    assert len(gesehen) == 1, "die Verschlüsselung muss laufen"
    assert "[Sig]" not in _text(gesehen[0]), "keine Signatur"
    assert b"#nogw" not in gesehen[0] and b"Vertrag" in gesehen[0]
    assert a["zugestellt"] and nk.ENC.split(b"\r\n\r\n")[1] in a["zugestellt"][-1][2], \
        "verschlüsselt zugestellt, nie Klartext"
    assert "nogw_durchgereicht" not in a["ereignisse"]


def test_gegenprobe_enc_ohne_nogw_traegt_die_signatur(request):
    a = request.getfixturevalue("nk_anlage")
    gesehen = _enc_lauf(a, "Vertrag #enc")
    assert len(gesehen) == 1 and "[Sig]" in _text(gesehen[0])


# ── Altstand: entfernte #privat-Einstellungen werden gesichert, nicht gelöscht ──
def test_privat_werte_werden_vor_dem_loeschen_gesichert(tmp_path, monkeypatch):
    import json
    import settings_store as ss
    monkeypatch.setattr(ss, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(ss, "_data", {"PRIVAT_SIG_AKTIV": True, "PRIVAT_TRIGGER": "#privat",
                                      "PRIVAT_SIGNATUREN": {"max@firma.example": "Priv"}, "ANDERES": 1})
    monkeypatch.setattr(ss, "_save", lambda *a, **k: None)
    entfernt = ss.purge_obsolete()
    assert {"PRIVAT_SIG_AKTIV", "PRIVAT_TRIGGER", "PRIVAT_SIGNATUREN"} <= set(entfernt)
    sicherung = tmp_path / "settings.obsolete-privat.json"
    assert json.loads(sicherung.read_text("utf-8"))["PRIVAT_SIGNATUREN"] == {"max@firma.example": "Priv"}
    assert oct(sicherung.stat().st_mode & 0o777) == "0o600"
    assert "PRIVAT_SIG_AKTIV" not in ss._data and ss._data["ANDERES"] == 1


def test_vorhandene_sicherung_wird_nicht_ueberschrieben(tmp_path, monkeypatch):
    import settings_store as ss
    monkeypatch.setattr(ss, "SETTINGS_FILE", tmp_path / "settings.json")
    (tmp_path / "settings.obsolete-privat.json").write_text('{"alt": 1}')
    monkeypatch.setattr(ss, "_data", {"PRIVAT_SIG_AKTIV": True})
    monkeypatch.setattr(ss, "_save", lambda *a, **k: None)
    ss.purge_obsolete()
    assert (tmp_path / "settings.obsolete-privat.json").read_text() == '{"alt": 1}'


def test_nogw_schalter_ist_deklariert():
    import einstellungen_register as er
    assert settings_store.DEFAULTS["NOGW_ERLAUBT"] is True and "NOGW_ERLAUBT" in er.REGISTER
    assert "NOGW_ERLAUBT" in (Path(__file__).resolve().parent.parent / "docs/betrieb.md").read_text("utf-8")
