"""S/MIME-Seiten: Zustand in der Postfachzeile, Bezugswege, Einwilligung, Seiten für Postfachinhaber und Portal."""
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import ca_backends  # noqa: E402
import settings_store  # noqa: E402
import smime_store  # noqa: E402

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"


@pytest.fixture
def werte(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")

    def setzen(**neu):
        for k, v in neu.items():
            monkeypatch.setitem(settings_store._data, k, v)
    setzen(PORTAL_BRAND_NAME="", MAILBOX_CONFIG={}, CA_USER_CONFIG={}, SMIME_AUTO_ENROLL_CA="")
    return setzen


@pytest.fixture
def client(werte):
    from fastapi.testclient import TestClient
    from webui.app import app
    from webui.deps import _require_admin
    app.dependency_overrides[_require_admin] = lambda: "chefin@firma.at"
    yield TestClient(app)
    app.dependency_overrides.pop(_require_admin, None)


# ── Zustand in der zugeklappten Zeile ────────────────────────────────────────

def _c(slot="s1", tage=200, standard=True, **mehr):
    return {"slot_id": slot, "is_default": standard, "expiry": "11.07.2099", "days_left": tage, "expired": tage < 0,
            "warning": 0 <= tage < 30, "widerrufen": None, **mehr}


@pytest.mark.parametrize("certs, art, text", [
    ([], "kein", "kein Zertifikat"),
    ([_c()], "ok", "gültig bis 11.07.2099"),
    ([_c(tage=20)], "warnung", "läuft in 20 Tagen ab"),
    ([_c(tage=1)], "warnung", "läuft in 1 Tag ab"),
    ([_c(tage=0)], "warnung", "läuft in weniger als einem Tag ab"),
    ([_c(tage=-1)], "fehler", "abgelaufen"),
    ([_c(widerrufen={"am": "x"})], "fehler", "widerrufen"),
    ([{"slot_id": "s1", "is_default": True, "error": "kaputt", "expired": True, "expiry": "–"}], "fehler", "nicht lesbar"),
    ([_c("alt", tage=5, standard=False), _c("neu")], "ok", "gültig bis 11.07.2099"),
    ([_c(fremde_adresse="fremd@andere.example")], "fehler", "lautet auf eine andere Adresse"),
    ([_c(gilt_ab="14.01.2027")], "fehler", "gilt erst ab 14.01.2027, bis dahin wird nicht signiert"),
    ([_c(tage=-2), _c("neu", standard=False, gilt_ab="14.01.2027")], "fehler", "abgelaufen"),
])
def test_zustand_nennt_den_ablauf(certs, art, text):
    from webui.routen.smime import _zertifikat_stand
    stand = _zertifikat_stand("max@firma.at", certs)
    assert (stand["art"], stand["text"]) == (art, text)


def _paar(adresse, tage):
    key = ec.generate_private_key(ec.SECP256R1())
    jetzt = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, adresse)])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(jetzt - timedelta(days=400))
            .not_valid_after(jetzt + timedelta(days=tage, hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.RFC822Name(adresse)]), critical=False).sign(key, hashes.SHA256()))
    return (cert.public_bytes(serialization.Encoding.PEM),
            key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))


def test_zustand_folgt_dem_zertifikat_mit_dem_signiert_wird(werte, monkeypatch, tmp_path):
    """Ist der Standard abgelaufen und das Signieren weicht aus, ist das Postfach nicht „abgelaufen“."""
    from webui.routen.smime import _zertifikat_stand
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path / "smime")
    adresse = "max@firma.at"
    slots = [smime_store.store_pem_slot(adresse, *_paar(adresse, tage))["slot_id"] for tage in (100, -3)]
    smime_store.set_default_slot(adresse, slots[1])
    certs = smime_store.list_user_certs(adresse)
    assert next(c for c in certs if c["is_default"])["expired"], "Testlage stimmt nicht"
    assert _zertifikat_stand(adresse, certs)["art"] == "ok"


def test_postfaecher_mit_handlungsbedarf_zuerst(client, werte, monkeypatch):
    lage = {"a@firma.at": [_c()], "b@firma.at": [], "c@firma.at": [_c(tage=9)], "d@firma.at": [_c(tage=-2)]}
    werte(MAILBOX_CONFIG={e: {"primary": e, "smime": True} for e in lage})
    monkeypatch.setattr(smime_store, "list_certs", lambda: [])
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [dict(c, subject="x", issuer="y") for c in lage[e]])
    html = client.get("/smime").text
    assert re.findall(r'<strong style="font-size:14px">([^<]+)</strong>', html) == [
        "d@firma.at", "c@firma.at", "b@firma.at", "a@firma.at"]
    assert "1 Zertifikat<" not in html, "die Anzahl steht nur bei mehreren da"


# ── Bezugswege ───────────────────────────────────────────────────────────────

_HUB = [{"name": "hub:a", "label": "Anbieter A", "auto": True, "ready": True, "hub": True, "umgebung": "prod",
         "preis_text": "19,90 €", "liest_postfach": True},
        {"name": "hub:a_test", "label": "[TEST] Anbieter A", "auto": True, "ready": True, "hub": True, "umgebung": "test",
         "liest_postfach": True}]


def test_jeder_bezugsweg_steht_in_genau_einer_gruppe():
    alle = ca_backends.list_backends() + _HUB
    gruppen = {g["art"]: [b["name"] for b in g["wege"]] for g in ca_backends.weg_gruppen(alle)}
    assert sorted(n for wege in gruppen.values() for n in wege) == sorted(b["name"] for b in alle)
    assert set(gruppen["selten"]) == {"castle_acme_staging", "digicert_direct", "hub:a_test"}
    assert gruppen["selbst"] == ["assisted_manual"] and "hub:a" in gruppen["kaufen"] and "castle_acme" in gruppen["castle"]


def test_satz_je_weg_nennt_preis_vom_hub_und_die_vertrauensfrage():
    assert "19,90 €" in ca_backends.weg_satz(_HUB[0])
    assert "€" not in ca_backends.weg_satz({**_HUB[0], "preis_text": ""})
    assert "nicht vertrauenswürdig" in ca_backends.weg_satz(_HUB[1])
    assert "erst vertrauen" in ca_backends.weg_satz({"name": "castle_acme"})
    for datei in ("settings_smime.html", "smime.html"):
        assert not re.search(r"\d+,\d\d\s*(&nbsp;)?€ (je|/)\s*Zert", (VORLAGEN / datei).read_text(encoding="utf-8"))


@pytest.mark.parametrize("gespeichert, gewaehlt", [("", ""), ("hub:entfallen", ""), ("hub:a", "hub:a")])
def test_vorgabe_faellt_nie_still_auf_einen_kostenpflichtigen_weg(client, werte, monkeypatch, gespeichert, gewaehlt):
    async def wege():
        return _HUB + ca_backends.list_backends()
    monkeypatch.setattr(ca_backends, "list_backends_aktuell", wege)
    werte(SMIME_AUTO_ENROLL_CA=gespeichert)
    html = client.get("/settings/smime").text
    liste = html[html.index('<select id="auto-enroll-weg"'):]
    optionen = re.findall(r"<option([^>]*)>", liste[:liste.index("</select>")])
    assert [re.search(r'value="([^"]*)"', o).group(1) for o in optionen if re.search(r"\bselected\b", o)] == [gewaehlt]
    assert liste.index('label="Selten gebraucht"') < liste.index('value="hub:a_test"'), "Testwege stehen am Ende"


# ── Einwilligung je Postfach ─────────────────────────────────────────────────

@pytest.mark.parametrize("weg, zustand, sichtbar", [
    ("assisted_manual", "fehlt", False), ("digicert_direct", "fehlt", False),
    ("castle_acme", "fehlt", True), ("hub:a", "fehlt", True), ("unbekannt", "fehlt", True),
    ("assisted_manual", "erteilt", True), ("assisted_manual", "angefragt", True)])
def test_einwilligung_nur_ausgeblendet_wo_nicht_gelesen_wird(client, werte, monkeypatch, weg, zustand, sichtbar):
    """Erteilt oder angefragt bleibt sie sichtbar: Sie gilt weiter und muss sich widerrufen lassen."""
    import einwilligung
    jetzt = datetime.now(timezone.utc).isoformat()

    async def wege():
        return ca_backends.list_backends() + _HUB
    monkeypatch.setattr(ca_backends, "list_backends_aktuell", wege)
    monkeypatch.setattr(smime_store, "list_certs", lambda: [])
    monkeypatch.setattr(einwilligung, "zustand", lambda e: {"zustand": zustand, "von": "nutzer", "am": jetzt,
                                                            "erstellt": jetzt, "ablauf": jetzt})
    werte(MAILBOX_CONFIG={"g": {"primary": "max@firma.at", "smime": True}}, CA_USER_CONFIG={"max@firma.at": {"backend": weg}})
    kasten = re.search(r'<div class="einwilligung"[^>]*>', client.get("/smime").text).group(0)
    assert ("display:none" not in kasten) is sichtbar


def test_wege_ohne_einwilligung_lesen_das_postfach_nicht():
    liest = {b["name"]: b["liest_postfach"] for b in ca_backends.list_backends()}
    assert liest["castle_acme"] and liest["castle_acme_staging"]
    assert not liest["assisted_manual"] and not liest["digicert_direct"]


# ── Seiten für Postfachinhaber ───────────────────────────────────────────────

def test_einwilligung_nennt_kurzen_anbieter_und_firma(client, werte, monkeypatch, tmp_path):
    import config
    import einwilligung
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    link = "/einwilligung/" + einwilligung.anfrage_erstellen("max@firma.at", "castle_acme")
    werte(PORTAL_BRAND_NAME="Muster & Sohn")
    html = client.get(link).text
    assert "(derzeit CASTLE)" in html and "Muster &amp; Sohn" in html and "RFC" not in html
    werte(PORTAL_BRAND_NAME="")
    assert "ob das Postfach mir gehört" in " ".join(client.get(link).text.split())


@pytest.mark.parametrize("abschluss, satz", [(False, "Gleich kommt eine Mail von CASTLE, meist auf Englisch. Klick darin nichts an."),
                                             (True, "bekommst du gesammelt in einer Abschlussmail.")])
def test_nach_der_zustimmung_steht_da_was_noch_kommt(client, monkeypatch, tmp_path, abschluss, satz):
    import ca_mails
    import config
    import einwilligung
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ca_mails, "fasst_zusammen", lambda weg: abschluss)
    link = "/einwilligung/" + einwilligung.anfrage_erstellen("max@firma.at", "castle_acme")
    assert ("statt sie einzeln im Posteingang zu lassen" in client.get(link).text) is abschluss
    text = " ".join(client.post(link, data={"antwort": "ja"}).text.split())
    assert satz in text and ("Gleich kommt" in text) is not abschluss


def test_abgelaufener_link_zum_hochladen_fuehrt_zur_anleitung(client):
    r = client.get("/smime/renew/gibtsnicht")
    assert r.status_code == 403 and "Link abgelaufen" in r.text and "/self/hilfe?zu=erneuern" in r.text


def test_abwahl_nennt_den_kurzen_anbieter(client, werte, monkeypatch):
    import erneuerung_vorankuendigung as ev
    monkeypatch.setattr(ev, "abwahl_lesen", lambda t: {"email": "max@firma.at", "ablauf": "11.07.2099", "bestellung_ab": "",
                                                      "anbieter": "Lange Beschriftung mit Preis"})
    werte(CA_USER_CONFIG={"max@firma.at": {"backend": "castle_acme", "auto_renew": True}})
    html = client.get("/erneuerung/abwahl/x").text
    assert "<strong>CASTLE</strong>" in html and "Lange Beschriftung" not in html


def test_kurzname_eines_testanbieters_bleibt_als_test_erkennbar():
    from ca_backends.hub_provider import HubProviderBackend
    kurz = HubProviderBackend({"id": "a", "label": "Anbieter A", "umgebung": "test", "price_cents": 990}).get_kurzname()
    assert kurz == "Anbieter A (Test)"
    assert HubProviderBackend({"id": "a", "label": "Anbieter A", "price_cents": 990}).get_kurzname() == "Anbieter A"


def test_hochladen_erklaert_wozu_und_woher(client, werte, monkeypatch):
    import selfservice
    monkeypatch.setattr(selfservice, "validate_token", lambda t: "max@firma.at")
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [])
    werte(PORTAL_BRAND_NAME="Muster GmbH")
    html = client.get("/smime/renew/x").text
    assert "Zertifikatsdatei (.p12 oder .pfx)" in html and "von deiner IT" in html and "/self/hilfe?zu=erneuern" in html
    assert "PKCS12" not in html and "Muster GmbH" in html


# ── Portal ───────────────────────────────────────────────────────────────────

def test_code_seite_nennt_die_firma_oder_den_gateway_namen(client, werte):
    werte(PORTAL_BRAND_NAME="Muster GmbH", GATEWAY_NAME="Mailgateway Muster")
    html = client.get("/portal/gibtsnicht").text
    assert "<strong>Muster GmbH</strong> hat Ihnen" in html and "Mailgateway Muster" not in html
    werte(PORTAL_BRAND_NAME="")
    html = client.get("/portal/gibtsnicht").text
    assert "Hier liegt eine verschlüsselte Nachricht für Sie" in html and "Mailgateway Muster — " not in html


def test_code_seite_verraet_nichts_ueber_die_nachricht(client, werte, monkeypatch):
    """Vor dem Zugangscode darf die Seite weder Absender noch Bestand der Nachricht preisgeben."""
    import portal_store
    ohne = client.get("/portal/abc").text
    monkeypatch.setattr(portal_store, "get_message", lambda t: {"sender_email": "max@firma.at", "subject": "Geheim"})
    assert client.get("/portal/abc").text == ohne


# ── Ordnung der Einstellungsseite ────────────────────────────────────────────

def test_reihenfolge_der_karten():
    t = (VORLAGEN / "settings_smime.html").read_text(encoding="utf-8")
    karten = re.findall(r'<div class="settings-card" id="([^"]+)"', t)
    assert karten[:4] == ["auto-enroll-card", "schluesselablage", "signieren", "portal"]
    assert "smime" in karten, "die alte Sprungmarke bleibt gültig"
    ablage = t[t.index('id="schluesselablage"'):t.index('id="signieren"')]
    assert ablage.index('id="smime-key-encrypt"') < ablage.index('id="kv-url"')


def test_widerrufsdialog_klappt_den_hinweis_nicht_ein():
    t = (VORLAGEN / "smime.html").read_text(encoding="utf-8")
    absatz = re.search(r"<p ([^>]*)>\s*Das Gateway widerruft", t).group(1)
    assert 'data-clamp="nie"' in absatz


def test_abmelden_beendet_nur_die_eigene_sitzung(monkeypatch, tmp_path):
    import sitzung_ende
    import sso
    monkeypatch.setattr(sitzung_ende, "DATEI", tmp_path / "beendet.json")
    monkeypatch.setattr(sitzung_ende, "_beendet", None)
    monkeypatch.setattr(sso.time, "time", lambda jetzt=sso.time.time(): jetzt)      # beide in derselben Sekunde
    a, b = (sso.create_session_cookie("erika@firma.at", role=sso.ROLE_SELF) for _ in range(2))
    sitzung_ende.beenden(a, sso.SESSION_TTL)
    assert sso.verify_session_cookie(a) is None and sso.verify_session_cookie(b)
