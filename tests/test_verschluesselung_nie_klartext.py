"""Wer verschlüsseln will, schickt nie Klartext.

Gefahr: `smime_encrypt.encrypt()` scheitert (etwa an einem EC-Zertifikat) und
gibt (None, []) zurück — kein fehlendes Zertifikat, also weder Portal noch
Unzustellbarkeit. Fiele der Handler durch, ginge die Mail im KLARTEXT hinaus,
protokolliert als „smime_encrypted“.

Invarianten (durch den echten `handle_DATA`):
1. Scheitert die Verschlüsselung, geht nichts an reinject — Portal, sonst
   Unzustellbarkeit mit eigenem Text; Aktion `smime_encrypt_fehler`.
2. „smime_encrypted“ steht nur im Protokoll, wenn wirklich verschlüsselt wurde.
3. „#enc #nodigsig“ verschlüsselt (Signatur unterdrücken ≠ nicht verschlüsseln).
"""
import asyncio
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

import handler  # noqa: E402

ABS = "max@firma.example"
EMPF = "kunde@extern.example"


class _Sitzung:
    peer = ("40.92.10.10", 5000)
    ssl = None


class _Umschlag:
    def __init__(self, content):
        self.mail_from = ABS
        self.rcpt_tos = [EMPF]
        self.content = content


def _mail(betreff):
    return (f"From: {ABS}\r\nTo: {EMPF}\r\nSubject: {betreff}\r\n"
            f"Thread-Topic: {betreff}\r\n"
            "Message-ID: <x1@firma.example>\r\nMIME-Version: 1.0\r\n"
            "Content-Type: text/plain; charset=utf-8\r\n\r\nGeheimer Inhalt\r\n").encode()


@pytest.fixture
def anlage(monkeypatch):
    werte = {
        "REINJECT_MODE": "smtp", "SMTP_RELAY_ENABLED": False, "RELAY_TENANT_CHECK": False,
        "MAILBOX_CONFIG": {ABS: {"sig": True, "smime": True, "template": "Sig", "use_policy": False}},
        "SMIME_SIGNING_ENABLED": True, "SKIP_SIG_IN_THREAD": True,
        "NOSIG_TRIGGER": "#nosig", "NODIGSIG_TRIGGER": "#nodigsig", "ENC_TRIGGER": "#enc",
        "SIGN_INTERNAL_ONLY_MAIL": True, "SECURE_PORTAL_ENABLED": False,
        "TENANT_ID": "aaaaaaaa-1111-2222-3333-444444444444",
    }
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    import smtp_acl
    monkeypatch.setattr(smtp_acl, "is_allowed", lambda ip: True)
    monkeypatch.setattr(smtp_acl, "record_reject", lambda ip: None)
    zugestellt, ereignisse, ndr, portal = [], [], [], []
    import reinject
    monkeypatch.setattr(reinject, "send", lambda *a, **kw: zugestellt.append(a) or True)
    import mail_audit
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: ereignisse.append(kw["action"]))
    monkeypatch.setattr(handler, "_send_ndr", lambda s, m=None, override_body=None, liste=None, **k:
                        ndr.append((s, liste or m, override_body)))
    import graph_client

    async def _user(e):
        return graph_client.UserData(mail=e)
    monkeypatch.setattr(graph_client, "get_user", _user)
    import signature_engine
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, template_name=None, **kw: ("<p>[Sig]</p>", "[Sig]"))
    import sig_thread
    monkeypatch.setattr(sig_thread, "kennt", lambda s, b: False)
    monkeypatch.setattr(sig_thread, "merken", lambda s, m: None)
    import smime_store
    monkeypatch.setattr(smime_store, "get_recipient_cert_path", lambda r: Path("/x/cert.pem"))
    import portal_store
    monkeypatch.setattr(portal_store, "create_message",
                        lambda *a, **kw: portal.append(a) or ("tok", "key"))
    import notification
    monkeypatch.setattr(notification, "send_portal_notification", lambda *a, **kw: True)
    monkeypatch.setattr(handler, "_portal_base_url", lambda: "https://gw.example")
    return {"werte": werte, "zugestellt": zugestellt, "ereignisse": ereignisse,
            "ndr": ndr, "portal": portal, "mp": monkeypatch}


def _lauf(betreff):
    h = handler.SignatureHandler()
    return asyncio.run(h.handle_DATA(None, _Sitzung(), _Umschlag(_mail(betreff))))


def _verschluesselung(anlage, ergebnis):
    import smime_encrypt
    aufrufe = []
    anlage["innen"] = []
    anlage["mp"].setattr(smime_encrypt, "encrypt",
                         lambda raw, r: aufrufe.append(r) or anlage["innen"].append(raw)
                         or ergebnis)
    return aufrufe


def test_gescheitert_ohne_portal_kein_klartext_sondern_ndr(anlage):
    _verschluesselung(anlage, (None, []))
    assert _lauf("Vertrag #enc").startswith("250")
    assert anlage["zugestellt"] == []
    (s, m, text), = anlage["ndr"]
    assert s == ABS and m == [EMPF] and "nichts unverschlüsselt gesendet" in text
    assert anlage["ereignisse"] == ["smime_encrypt_fehler"]


def test_gescheitert_mit_portal_geht_ins_portal(anlage):
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True
    _verschluesselung(anlage, (None, []))
    assert _lauf("Vertrag #enc").startswith("250")
    assert anlage["zugestellt"] == []
    assert len(anlage["portal"]) == 1 and anlage["ereignisse"] == ["portal"]


ENC = (b"MIME-Version: 1.0\r\nContent-Type: application/pkcs7-mime; "
       b"smime-type=enveloped-data; name=\"smime.p7m\"\r\n"
       b"Content-Transfer-Encoding: base64\r\n\r\nQUJD\r\n")


def test_erfolg_wird_als_verschluesselt_protokolliert(anlage):
    _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc").startswith("250")
    (von, an, roh), = [z[:3] for z in anlage["zugestellt"]]
    assert b"Geheimer Inhalt" not in roh and b"pkcs7-mime" in roh
    assert anlage["ereignisse"] == ["smime_encrypted"]


def test_enc_mit_nodigsig_verschluesselt_trotzdem(anlage):
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc #nodigsig").startswith("250")
    assert aufrufe == [[EMPF]]
    (_, _, roh), = [z[:3] for z in anlage["zugestellt"]]
    assert b"Geheimer Inhalt" not in roh


def test_smime_aus_und_enc_verlangt_ndr_statt_klartext(anlage):
    anlage["werte"]["MAILBOX_CONFIG"][ABS]["smime"] = False
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc").startswith("250")
    assert anlage["zugestellt"] == [] and aufrufe == []
    (s, m, text), = anlage["ndr"]
    assert s == ABS and "Für dein Postfach" in text
    assert anlage["ereignisse"] == ["smime_encrypt_fehler"]


def test_antwort_tag_loest_keine_verschluesselung_aus(anlage):
    """Der vom Gateway gesetzte Vermerk im Betreff ist nur Anzeige: Ohne #enc, Knopf oder Regel wird nicht
    verschlüsselt (das Add-in schaltet bei Antworten „Verschlüsseln“ vor und setzt den Knopf-Kopf)."""
    anlage["werte"]["SMIME_TAG_ENCRYPTED"] = "enc-tag"
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("AW: [enc-tag] Vertrag").startswith("250")
    assert aufrufe == []
    # Gegenprobe: derselbe Aufbau verschlüsselt mit #enc — der Test oben prüft also etwas.
    assert _lauf("AW: [enc-tag] Vertrag #enc").startswith("250")
    assert aufrufe == [[EMPF]]


def test_smime_aus_und_nur_antwort_tag_bleibt_unverschluesselt(anlage):
    # Den Tag „[verschlüsselt“ kann auch ein fremder Betreff tragen — das ist
    # kein ausdrückliches Verlangen, die Mail geht wie bisher hinaus.
    anlage["werte"]["SMIME_TAG_ENCRYPTED"] = "enc-tag"
    anlage["werte"]["MAILBOX_CONFIG"][ABS]["smime"] = False
    _verschluesselung(anlage, (ENC, []))
    assert _lauf("AW: [enc-tag] Vertrag").startswith("250")
    assert len(anlage["zugestellt"]) == 1 and anlage["ndr"] == []


def test_trigger_verlaesst_das_haus_nicht_auch_nicht_in_der_huelle(anlage):
    """Verschlüsselt wird die ganze Nachricht samt Kopf. „#enc“ darf darin
    weder in Betreff noch in Thread-Topic stehen — beim Empfänger wäre es nach
    dem Entschlüsseln sichtbar (Thread-Topic als Unterhaltungsthema)."""
    _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc").startswith("250")
    import email
    innen = email.message_from_bytes(anlage["innen"][0])
    assert innen["Subject"] == "Vertrag" and innen["Thread-Topic"] == "Vertrag"
    (_, _, roh), = [z[:3] for z in anlage["zugestellt"]]
    aussen = email.message_from_bytes(roh)
    assert "#enc" not in aussen["Subject"]


def test_portal_betreff_ohne_trigger(anlage):
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True
    _verschluesselung(anlage, (None, []))
    assert _lauf("Vertrag #enc").startswith("250")
    (_, _, _, betreff, _), = anlage["portal"]
    assert betreff == "Vertrag"


# ── Signieren, dann verschlüsseln ─────────────────────────────────────────────
# Nur verschlüsselte „#enc“-Post ließe den Empfänger nach dem Entschlüsseln
# nicht erkennen, von wem sie stammt.

MARKE = b"X-Test-Signiert: ja\r\n"


def _signieren(anlage):
    import smime_signer
    signiert = []

    async def _sign(raw, absender):
        # Aufbau wie smime_signer: Kopf vorangestellt, multipart/signed mit
        # dem Inhalt und dem Signaturteil smime.p7s.
        signiert.append((absender, raw))
        kopf, _, rumpf = raw.partition(b"\r\n\r\n")
        kopf = b"\r\n".join(z for z in kopf.split(b"\r\n")
                            if not z.lower().startswith((b"content-type", b"mime-version")))
        return (MARKE + kopf + b"\r\nMIME-Version: 1.0\r\nContent-Type: multipart/signed; "
                b"protocol=\"application/pkcs7-signature\"; micalg=sha-256; boundary=\"G\"\r\n\r\n"
                b"--G\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n" + rumpf +
                b"\r\n--G\r\nContent-Type: application/pkcs7-signature; name=\"smime.p7s\"\r\n"
                b"Content-Disposition: attachment; filename=\"smime.p7s\"\r\n"
                b"Content-Transfer-Encoding: base64\r\n\r\nU0lH\r\n--G--\r\n")
    anlage["mp"].setattr(smime_signer, "sign_async", _sign)
    return signiert


def test_enc_wird_signiert_und_dann_verschluesselt(anlage):
    signiert = _signieren(anlage)
    _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc").startswith("250")
    (absender, roh), = signiert
    assert absender == ABS
    import email
    assert email.message_from_bytes(roh)["Subject"] == "Vertrag"   # Betreff VOR der Signatur bereinigt
    assert anlage["innen"][0].startswith(MARKE)                     # verschlüsselt wird die signierte Fassung


@pytest.mark.parametrize("betreff,werte", [
    ("Vertrag #enc #nodigsig", {}),
    # Globaler Schalter „Signieren“ aus: verschlüsselt wird trotzdem — er sperrt
    # #enc nicht. Verschlüsseln geht immer, wenn S/MIME für das Postfach
    # freigegeben ist.
    ("Vertrag #enc", {"SMIME_SIGNING_ENABLED": False}),
])
def test_ohne_signaturwunsch_nur_verschluesselt(anlage, betreff, werte):
    anlage["werte"].update(werte)
    signiert = _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf(betreff).startswith("250")
    assert anlage["ndr"] == []
    assert signiert == [] and aufrufe == [[EMPF]]
    assert not anlage["innen"][0].startswith(MARKE)


def test_portal_bekommt_die_unsignierte_fassung(anlage):
    """Sonst stünde die Signatur (smime.p7s) im Portal als Anhang."""
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True
    _signieren(anlage)
    _verschluesselung(anlage, (None, [EMPF]))
    assert _lauf("Vertrag #enc").startswith("250")
    (_, _, _, _, nutzlast), = anlage["portal"]
    assert "Geheimer Inhalt" in nutzlast["text"]
    assert nutzlast["attachments"] == []


# ── #enc an ausschließlich interne Empfänger (ENC_INTERN_NORMAL, v1.12.134) ──

def _intern(anlage, alle):
    import intern
    gefragt = []
    anlage["mp"].setattr(intern, "alle_intern", lambda adr, absender: gefragt.append(list(adr)) or alle)
    return gefragt


def test_enc_nur_intern_mit_schalter_normal_zugestellt(anlage):
    anlage["werte"]["ENC_INTERN_NORMAL"] = True
    gefragt = _intern(anlage, True)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc").startswith("250")
    assert aufrufe == [] and anlage["portal"] == [] and anlage["ndr"] == []
    (_, empf, raw), = [z[:3] for z in anlage["zugestellt"]]
    import email as _em
    m = _em.message_from_bytes(raw)
    assert empf == [EMPF] and "#enc" not in m["Subject"] and "#enc" not in (m["Thread-Topic"] or "")
    assert "Geheimer Inhalt" in m.get_payload(decode=True).decode()
    # Umschlag UND Kopf (An/Cc) wurden gefragt — nicht nur der Umschlag
    assert any(len(g) >= 2 and EMPF in g for g in gefragt), gefragt


def test_enc_gemischt_bleibt_verschluesselt(anlage):
    anlage["werte"]["ENC_INTERN_NORMAL"] = True
    _intern(anlage, False)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc").startswith("250")
    assert aufrufe == [[EMPF]]
    assert anlage["zugestellt"][0][2].startswith(b"MIME-Version") or b"pkcs7-mime" in anlage["zugestellt"][0][2]


def test_enc_intern_ohne_schalter_unveraendert(anlage):
    _intern(anlage, True)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc").startswith("250")
    assert aufrufe == [[EMPF]]


# ── Ausfälle auf dem Verschlüsselungsweg: nie Klartext, nie still verloren ───

def _klartext_hinaus(anlage) -> bool:
    return any(b"Geheimer Inhalt" in (a[2] if len(a) > 2 else b"") for a in anlage["zugestellt"])


def _aufgefangen(anlage) -> bool:
    """Die Mail ist nicht verloren: Meldung an den Absender, Portal oder Rückhalt in der Warteschlange."""
    import held_mails
    return bool(anlage["ndr"] or anlage["portal"] or held_mails.list_all())


def _ausfall_encrypt(anlage):
    import smime_encrypt

    def kaputt(raw, r):
        raise RuntimeError("Schlüsseltresor nicht erreichbar")
    anlage["mp"].setattr(smime_encrypt, "encrypt", kaputt)


def _ausfall_zertifikatssuche(anlage):
    import smime_store
    import smime_encrypt

    def kaputt(r):
        raise OSError("Zertifikatsspeicher nicht lesbar")
    anlage["mp"].setattr(smime_store, "get_recipient_cert_path", kaputt)
    anlage["mp"].setattr(smime_encrypt, "encrypt", lambda raw, r: smime_store.get_recipient_cert_path(r[0]))


def _ausfall_signieren(anlage):
    import smime_signer

    async def kaputt(raw, absender):
        raise RuntimeError("Signaturschlüssel nicht abrufbar")
    anlage["mp"].setattr(smime_signer, "sign_async", kaputt)
    _verschluesselung(anlage, (ENC, []))


def _ausfall_portal_anlegen(anlage):
    import portal_store
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True

    def kaputt(*a, **kw):
        raise OSError("Portal-Speicher voll")
    anlage["mp"].setattr(portal_store, "create_message", kaputt)
    _verschluesselung(anlage, (None, []))


def _ausfall_portal_benachrichtigung(anlage):
    import notification
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True

    def kaputt(*a, **kw):
        raise OSError("Benachrichtigung nicht sendbar")
    anlage["mp"].setattr(notification, "send_portal_notification", kaputt)
    _verschluesselung(anlage, (None, []))


@pytest.mark.parametrize("ausfall", [
    _ausfall_encrypt, _ausfall_zertifikatssuche, _ausfall_signieren,
    _ausfall_portal_anlegen, _ausfall_portal_benachrichtigung,
], ids=lambda f: f.__name__)
def test_ausfall_auf_dem_verschluesselungsweg_nie_klartext_nie_verloren(anlage, ausfall):
    ausfall(anlage)
    try:
        antwort = _lauf("Vertrag #enc")
    except Exception:                                           # noqa: BLE001
        antwort = "ausnahme"           # eine Ausnahme nach außen = vorläufig abgelehnt, nichts hinaus
    assert not _klartext_hinaus(anlage), "Klartext verlassen"
    # Entweder lehnt das Gateway ab (Absender wiederholt) oder die Mail ist aufgefangen.
    assert (not antwort.startswith("250")) or _aufgefangen(anlage), \
        f"Mail still verloren: Antwort {antwort!r}, nichts aufgefangen"


def test_portal_ausfall_meldet_dem_absender_genau_die_betroffenen(anlage):
    """Zwei Empfänger ohne Zertifikat, das Portal scheitert nur für einen: der Absender erfährt genau
    diesen, der andere ist im Portal — Protokoll „portal“ nur, wenn mindestens einer ankam."""
    import portal_store
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True
    _verschluesselung(anlage, (None, []))
    echt = portal_store.create_message

    def teils(sender, name, rcpt, *a, **kw):
        if rcpt == "zwei@extern.example":
            raise OSError("voll")
        return ("tok", "key")
    anlage["mp"].setattr(portal_store, "create_message", teils)
    umschlag = _Umschlag(_mail("Vertrag #enc"))
    umschlag.rcpt_tos = [EMPF, "zwei@extern.example"]
    assert asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), umschlag)).startswith("250")
    (s, m, text), = anlage["ndr"]
    assert m == ["zwei@extern.example"] and "nichts unverschlüsselt gesendet" in text
    assert anlage["ereignisse"] == ["smime_encrypt_fehler", "portal"]
    assert not _klartext_hinaus(anlage)


def test_portal_ausfall_fuer_alle_wird_nicht_als_portal_protokolliert(anlage):
    """Scheitert das Portal für jeden Empfänger, steht im Protokoll der Fehler — nicht „portal“."""
    _ausfall_portal_anlegen(anlage)
    assert _lauf("Vertrag #enc").startswith("250")
    assert anlage["ereignisse"] == ["smime_encrypt_fehler"]
    assert len(anlage["ndr"]) == 1


def _standard_verschluesseln(anlage):
    """Der Nutzer hat in den S/MIME-Optionen „Alle meine Mails nach außen verschlüsseln“ gewählt."""
    import smime_optionen
    mp = anlage["mp"]
    mp.setattr(smime_optionen, "aktiv", lambda: True)
    mp.setattr(smime_optionen, "wirksam", lambda a, eigene=None: {
        "signieren": True, "zertifikatshinweis": False, "hinweis_art": True, "hinweis_ohne": True,
        "verschluesseln": True})
    import intern
    mp.setattr(intern, "alle_intern", lambda adressen, absender: False)


def test_standardwahl_verschluesseln_ohne_freigabe_ndr_statt_klartext(anlage):
    _standard_verschluesseln(anlage)
    anlage["werte"]["MAILBOX_CONFIG"][ABS]["smime"] = False
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag").startswith("250")
    assert anlage["zugestellt"] == [] and aufrufe == []
    (s, m, text), = anlage["ndr"]
    assert s == ABS and "für dein Postfach" in text
    assert "Alle meine Mails nach außen verschlüsseln" in text and "#enc" not in text
    assert anlage["ereignisse"] == ["smime_encrypt_fehler"]


def test_standardwahl_verschluesseln_mit_freigabe_verschluesselt(anlage):
    # Gegenprobe zum Test oben: derselbe Aufbau, S/MIME freigegeben → verschlüsselt, keine Meldung.
    _standard_verschluesseln(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag").startswith("250")
    assert aufrufe == [[EMPF]] and anlage["ndr"] == []
    assert anlage["ereignisse"] == ["smime_encrypted"]


def test_enc_ohne_freigabe_behaelt_den_text_mit_trigger(anlage):
    anlage["werte"]["MAILBOX_CONFIG"][ABS]["smime"] = False
    _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc").startswith("250")
    (_, _, text), = anlage["ndr"]
    assert "nicht eingeschaltet" in text and "Alle meine Mails" not in text


# ── Absender im Gateway nicht aktiviert: Verschlüsselungswunsch wird nie ignoriert ──

def _nicht_aktiviert(anlage, eigen=True):
    anlage["werte"]["MAILBOX_CONFIG"] = {}
    anlage["mp"].setattr(handler, "_ist_eigener_absender", lambda a: eigen)


def test_nicht_aktivierter_absender_mit_enc_bekommt_meldung_statt_klartext(anlage):
    _nicht_aktiviert(anlage)
    assert _lauf("Vertrag #enc").startswith("250")
    assert anlage["zugestellt"] == []
    (s, _, text), = anlage["ndr"]
    assert s == ABS and "Für dein Postfach ist Verschlüsseln nicht eingeschaltet" in text
    assert anlage["ereignisse"] == ["smime_encrypt_fehler"]


def test_nicht_aktivierter_absender_ohne_enc_wird_unveraendert_durchgereicht(anlage):
    # Gegenprobe zum Test oben: ohne Verschlüsselungswunsch bleibt alles beim Alten.
    _nicht_aktiviert(anlage)
    assert _lauf("Vertrag").startswith("250")
    assert len(anlage["zugestellt"]) == 1 and anlage["ndr"] == []
    assert anlage["ereignisse"] == ["durchgereicht"]


def test_nicht_aktiviert_mit_knopf_verschluesseln_bekommt_meldung(anlage):
    _nicht_aktiviert(anlage)
    roh = _mail("Vertrag").replace(b"Subject:", b"X-Exo-Smime: verschluesseln\r\nSubject:", 1)
    h = handler.SignatureHandler()
    assert asyncio.run(h.handle_DATA(None, _Sitzung(), _Umschlag(roh))).startswith("250")
    assert anlage["zugestellt"] == [] and len(anlage["ndr"]) == 1


def test_fremder_absender_mit_enc_wird_nicht_angehalten(anlage):
    # Eingehende Post von außen mit „#enc“ im Betreff: weiter wie bisher, keine Meldung (Rückstreuung).
    _nicht_aktiviert(anlage, eigen=False)
    assert _lauf("Rabatt #enc").startswith("250")
    assert len(anlage["zugestellt"]) == 1 and anlage["ndr"] == []
    assert anlage["ereignisse"] == ["durchgereicht"]


def test_bereits_bearbeitete_post_mit_enc_wird_nicht_angehalten(anlage):
    import loop_detector
    _nicht_aktiviert(anlage)
    roh = loop_detector.mark_as_signed_bytes(_mail("Vertrag #enc"))
    h = handler.SignatureHandler()
    assert asyncio.run(h.handle_DATA(None, _Sitzung(), _Umschlag(roh))).startswith("250")
    assert len(anlage["zugestellt"]) == 1 and anlage["ndr"] == []


# ── „Rein interne Mails auch signieren“ aus (ab Werk): Die Abkürzung für interne Post darf den Wunsch nicht übergehen ──

def _ab_werk(anlage, kopf_intern):
    """Umschlag rein intern; An/Cc intern oder, beim internen Teil einer von Exchange aufgeteilten Mail, auch extern."""
    import intern
    anlage["werte"].update(SIGN_INTERNAL_ONLY_MAIL=False)
    anlage["mp"].setattr(intern, "alle_intern", lambda adr, absender: kopf_intern or not any("@anderswo.example" in a for a in adr))


def _gemischt(monkeypatch):
    """Interner Teil einer Mail, die auch an einen externen Empfänger geht."""
    echt = _mail
    monkeypatch.setattr(sys.modules[__name__], "_mail", lambda b: echt(b).replace(
        f"To: {EMPF}\r\n".encode(), f"To: {EMPF}, dritter@anderswo.example\r\n".encode()))


@pytest.mark.parametrize("wunsch", ["betreff", "knopf", "regel"])
@pytest.mark.parametrize("lage", ["auch intern verschluesseln", "interner teil einer gemischten"])
@pytest.mark.parametrize("ergebnis", ["zertifikat", "keins"])
def test_wunsch_gilt_auch_fuer_interne_empfaenger(anlage, monkeypatch, wunsch, lage, ergebnis):
    gemischt = lage.startswith("interner")
    _ab_werk(anlage, kopf_intern=not gemischt)
    anlage["werte"]["ENC_INTERN_NORMAL"] = gemischt          # gemischt gilt der Schalter nicht, sonst ist er aus
    if gemischt:
        _gemischt(monkeypatch)
    if wunsch == "regel":
        monkeypatch.setattr(handler, "_eval_smime_rules", lambda s, r: {"encrypt": True, "sign": False, "nosign": False})
    elif wunsch == "knopf":
        echt = sys.modules[__name__]._mail
        monkeypatch.setattr(sys.modules[__name__], "_mail", lambda b: b"X-Exo-Smime: verschluesseln\r\n" + echt(b))
    aufrufe = _verschluesselung(anlage, (ENC, []) if ergebnis == "zertifikat" else (None, [EMPF]))
    assert _lauf("Vertrag #enc" if wunsch == "betreff" else "Vertrag").startswith("250")
    assert not _klartext_hinaus(anlage), "trotz verlangter Verschlüsselung im Klartext an den Kollegen"
    assert anlage["zugestellt"] or anlage["ndr"], "weder verschlüsselt zugestellt noch gemeldet"
    if ergebnis == "zertifikat":
        assert aufrufe == [[EMPF]]


def test_interne_post_ohne_wunsch_geht_weiter_unveraendert(anlage):
    _ab_werk(anlage, kopf_intern=True)
    anlage["werte"]["ENC_INTERN_NORMAL"] = False
    assert _lauf("Vertrag").startswith("250")
    assert _klartext_hinaus(anlage) and anlage["ereignisse"] == ["internal_only_skip"]


def test_intern_normal_zustellen_bleibt_unveraendert_ohne_signatur(anlage):
    _ab_werk(anlage, kopf_intern=True)
    anlage["werte"]["ENC_INTERN_NORMAL"] = True
    assert _lauf("Vertrag #enc").startswith("250")
    assert _klartext_hinaus(anlage) and anlage["ereignisse"] == ["internal_only_skip"] and anlage["ndr"] == []


def test_standardwahl_gilt_fuer_den_internen_teil_einer_gemischten_mail(anlage, monkeypatch):
    _standard_verschluesseln(anlage)
    _ab_werk(anlage, kopf_intern=False)
    _gemischt(monkeypatch)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag").startswith("250")
    assert aufrufe == [[EMPF]] and not _klartext_hinaus(anlage)


def test_standardwahl_laesst_rein_interne_post_in_ruhe(anlage):
    _standard_verschluesseln(anlage)
    _ab_werk(anlage, kopf_intern=True)
    assert _lauf("Vertrag").startswith("250")
    assert _klartext_hinaus(anlage) and anlage["ereignisse"] == ["internal_only_skip"]


# ── Fehler, BEVOR der Wunsch gelesen ist: Der Rückfall mit dem Original darf ihn nicht übergehen ──

def _ausfall_vorlagen(anlage):
    import policies
    anlage["mp"].setattr(policies, "aufloesen", lambda *a, **k: 1 / 0)


def _ausfall_intern(anlage):
    """Dieselbe Ursache trifft auch die Prüfung des Wunsches."""
    import intern
    anlage["mp"].setattr(intern, "alle_intern", lambda *a, **k: 1 / 0)
    anlage["werte"]["ENC_INTERN_NORMAL"] = True


@pytest.mark.parametrize("ausfall", [_ausfall_vorlagen, _ausfall_intern], ids=lambda f: f.__name__)
@pytest.mark.parametrize("wunsch", ["betreff", "knopf"])
def test_frueher_fehler_schickt_das_original_nicht_im_klartext(anlage, monkeypatch, ausfall, wunsch):
    ausfall(anlage)
    anlage["werte"]["FALLBACK_ON_ERROR"] = True
    monkeypatch.setattr(handler, "_ist_eigener_absender", lambda a: True)
    if wunsch == "knopf":
        echt = sys.modules[__name__]._mail
        monkeypatch.setattr(sys.modules[__name__], "_mail", lambda b: b"X-Exo-Smime: verschluesseln\r\n" + echt(b))
    assert _lauf("Vertrag #enc" if wunsch == "betreff" else "Vertrag").startswith("250")
    assert not _klartext_hinaus(anlage) and len(anlage["ndr"]) == 1


def test_frueher_fehler_ohne_wunsch_faellt_wie_bisher_zurueck(anlage):
    _ausfall_vorlagen(anlage)
    anlage["werte"]["FALLBACK_ON_ERROR"] = True
    assert _lauf("Vertrag").startswith("250")
    assert _klartext_hinaus(anlage) and anlage["ndr"] == []


# ── Struktur: Wer eine Mail unverändert weitergibt, bevor über Verschlüsselung entschieden ist, prüft den Wunsch ──

_PRUEFUNGEN = ("_client_wunsch_unerfuellbar(", "_durchreichen_unerlaubt(", "_verschluesselung_verlangt(", "_wunsch_enc")
# Bedingung unmittelbar vor der Weitergabe → warum hier kein Wunsch übergangen wird.
_OHNE_PRUEFUNG = {
    'log.info("ACME passthrough: rebuilt clean MIME': "Antwort an die Zertifizierungsstelle, vom Gateway selbst erzeugt",
    "if loop_detector.is_signed(msg):": "vom Gateway schon bearbeitet, der Wunsch ist dort entschieden",
    "if _von_aussen:": "Post von außen, der Absender ist kein eigenes Postfach",
}


def test_jede_fruehe_weitergabe_prueft_den_wunsch():
    zeilen = (WURZEL / "app/handler.py").read_text(encoding="utf-8").splitlines()
    ab = next(i for i, z in enumerate(zeilen) if "async def _handle_DATA" in z)
    bis = next(i for i, z in enumerate(zeilen) if "wants_encryption = enc_trigger in" in z)
    lose = []
    for i in range(ab, bis):
        if "reinject.send(" not in zeilen[i]:
            continue
        ruf = " ".join(zeilen[i:i + 3])
        if "raw" not in ruf or "inner_msg" in ruf:               # entschlüsselte oder abgenommene Post von außen
            continue
        davor = "\n".join(zeilen[max(ab, i - 32):i])
        if not any(p in davor for p in _PRUEFUNGEN) and not any(a in davor for a in _OHNE_PRUEFUNG):
            lose.append(f"{i + 1}: {zeilen[i].strip()[:80]}")
    assert not lose, ("Mail wird unverändert weitergegeben, bevor über Verschlüsselung entschieden ist, ohne den Wunsch zu prüfen. "
                      f"_verschluesselung_verlangt fragen oder in _OHNE_PRUEFUNG begründen: {lose}")
