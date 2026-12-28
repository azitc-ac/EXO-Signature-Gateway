"""Postfach ausscheiden: alles in einem Vorgang, aber die Schlüssel bleiben. Ein gescheiterter Schritt hält die übrigen nicht auf."""
import asyncio

import pytest

import acme_state
import ausscheiden
import einwilligung
import exo_mailboxes
import hub_orders
import selfservice
import settings_store
import smime_store
from test_aenderungsprotokoll import protokoll  # noqa: F401
from test_castle_wiederholung import EMAIL
from test_zertifikat_herkunft import _pem, _zert, ablage  # noqa: F401
from hilfen import webui_quelltext
from webui.routen import mailboxes as mb

ANDERE, NEBEN = "bleibt@firma.at", "alias@firma.at"


@pytest.fixture
def lage(ablage, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    werte = {
        "MAILBOX_CONFIG": {"g1": {"primary": EMAIL, "known_addresses": [EMAIL, NEBEN], "display_name": "Max", "sig": True, "smime": True,
                                  "verarbeiten": True, "bereit": True, "template": "Rot"},
                           "g2": {"primary": ANDERE, "known_addresses": [ANDERE], "sig": True, "verarbeiten": True, "bereit": True}},
        "INTERNAL_GROUPS": {"Vertrieb": ["g1", "g2"], "Technik": ["g2"], "Regel": []},
        "DYNAMIC_GROUPS": {"Regel": {"regel": {}, "immer": ["g1", "g2"], "nie": []}},
        "USER_OVERRIDES": {EMAIL: {"user.jobTitle": "x"}, ANDERE: {"user.jobTitle": "y"}}, "USER_WEBSITES": {},
        "USER_BOOKINGS": {EMAIL: "https://b.example"},
        "CA_USER_CONFIG": {EMAIL: {"backend": "castle_acme", "auto_renew": True, "notify_user": True}, ANDERE: {"auto_renew": True}},
        "AUSGESCHIEDEN": {}, "ADMIN_USERS": [], "NOTIFICATION_RECIPIENTS": [], "SMIME_AUTO_RULES": [], "NOTBETRIEB_PROBEGRUPPE": [],
        "CLIENT_ID": "", "TENANT_DOMAIN": ""}
    for k, v in werte.items():
        monkeypatch.setitem(settings_store._data, k, v)
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda *_a: [])
    monkeypatch.setattr(selfservice, "_TOKEN_FILE", tmp_path / "links.json")
    monkeypatch.setattr(selfservice, "_by_token", {})
    monkeypatch.setattr(einwilligung, "_pfad", lambda: tmp_path / "einwilligung.json")

    async def kein_netz(*_a, **_k):
        raise AssertionError("Widerruf ohne Haken")          # sonst ginge eine echte Anfrage an CASTLE hinaus
    monkeypatch.setattr(acme_state, "zertifikat_widerrufen", kein_netz)
    return ablage


def _los(widerrufen=False, email=EMAIL):
    return asyncio.run(mb.api_ausscheiden({"email": email, "widerrufen": widerrufen}, user="admin@firma.at"))


def _ablegen(aussteller="CASTLE Platform", email=EMAIL):
    return smime_store.store_pem_slot(email, *_pem(*_zert(100, aussteller)))


def test_alles_weg_nur_die_schluessel_bleiben(lage):
    _ablegen()
    selfservice.generate_token(EMAIL)
    einwilligung.erteilen(EMAIL, "admin")
    vorher = {s["id"] for s in ausscheiden.vorschau(EMAIL)["schritte"]}
    assert vorher == {"verarbeitung", "erneuerung", "links", "gruppen", "angaben"}
    assert settings_store.get("MAILBOX_CONFIG").keys() == {"g1", "g2"}, "die Vorschau ändert nichts"
    r = _los()
    assert r["vollstaendig"] and {s["id"] for s in r["schritte"]} == vorher
    g = settings_store.get
    assert g("MAILBOX_CONFIG").keys() == {"g2"}
    assert g("INTERNAL_GROUPS") == {"Vertrieb": ["g2"], "Technik": ["g2"], "Regel": []} and g("DYNAMIC_GROUPS")["Regel"]["immer"] == ["g2"]
    assert g("USER_OVERRIDES").keys() == {ANDERE} and g("USER_BOOKINGS") == {}
    assert g("CA_USER_CONFIG")[EMAIL] == {"backend": "castle_acme", "auto_renew": False, "notify_user": False}
    assert g("CA_USER_CONFIG")[ANDERE] == {"auto_renew": True}
    assert selfservice.get_token_info(EMAIL) is None and not einwilligung.liegt_vor(EMAIL)
    [z] = smime_store.list_user_certs(EMAIL)
    assert z["has_local_key"] and not z.get("widerrufen")
    v = ausscheiden.vermerk(NEBEN)
    assert v and v["von"] == "admin@firma.at" and v["schluessel"] == "g1"
    assert ("Postfach ausgeschieden", EMAIL) in lage()
    assert ausscheiden.vorschau(EMAIL)["schritte"] == []


def test_ein_gescheiterter_schritt_haelt_die_uebrigen_nicht_auf_und_laesst_sich_nachholen(lage, monkeypatch):
    _ablegen()
    echt = mb._speichern

    async def kaputt(body):
        raise RuntimeError("Exchange antwortet nicht")
    monkeypatch.setattr(mb, "_speichern", kaputt)
    r = _los()
    assert not r["vollstaendig"] and [s["id"] for s in r["schritte"] if not s["ok"]] == ["verarbeitung"]
    assert "Exchange antwortet nicht" in r["schritte"][0]["text"]
    assert settings_store.get("INTERNAL_GROUPS")["Vertrieb"] == ["g2"]
    monkeypatch.setattr(mb, "_speichern", echt)
    r = _los()
    assert r["vollstaendig"] and [s["id"] for s in r["schritte"]] == ["verarbeitung"]
    assert ("Ausscheiden nachgeholt", EMAIL) in lage()


def test_gruppen_lassen_sich_nachholen_wenn_das_postfach_schon_weg_ist(lage, monkeypatch):
    """Gruppen führen das Postfach unter seiner ExchangeGuid; die steht nach dem ersten Schritt nur noch im Vermerk."""
    _ablegen()
    echt = settings_store.aendern

    def aendern(k, *a, **kw):
        if k == "INTERNAL_GROUPS":
            raise OSError("Platte voll")
        return echt(k, *a, **kw)
    monkeypatch.setattr(settings_store, "aendern", aendern)
    assert not _los()["vollstaendig"] and "g1" in settings_store.get("INTERNAL_GROUPS")["Vertrieb"]
    monkeypatch.setattr(settings_store, "aendern", echt)
    assert _los()["vollstaendig"] and settings_store.get("INTERNAL_GROUPS")["Vertrieb"] == ["g2"]


def test_widerruf_nur_mit_haken_und_nur_bei_castle(lage, monkeypatch):
    _ablegen()
    _ablegen("Andere CA")
    rufe = []

    async def widerrufen(email, slot, grund, wer):
        rufe.append((email, grund, wer))
        return {"ok": False, "error": "CASTLE nicht erreichbar"}
    monkeypatch.setattr(acme_state, "zertifikat_widerrufen", widerrufen)
    v = ausscheiden.vorschau(EMAIL)
    assert v["zertifikate"] == 2 and v["widerrufbar"] == 1 and len(v["andere_aussteller"]) == 1
    assert _los()["vollstaendig"] and not rufe
    r = _los(widerrufen=True)
    assert rufe == [(EMAIL, "nicht_mehr_benoetigt", "admin@firma.at")]
    assert not r["vollstaendig"] and "CASTLE nicht erreichbar" in r["schritte"][-1]["text"]
    assert len(smime_store.list_user_certs(EMAIL)) == 2


def test_laufende_bestellungen_werden_abgebrochen(lage, monkeypatch):
    offen = [{"order_id": "o1", "email": EMAIL}, {"order_id": "o2", "email": ANDERE}]
    monkeypatch.setattr(hub_orders, "list_pending", lambda: list(offen))

    async def abbrechen(oid, actor=""):
        offen[:] = [o for o in offen if o["order_id"] != oid]
        return {"ok": False, "meldung": "Die Bestellung ist bereits ausgestellt und wurde eingespielt."}
    monkeypatch.setattr(hub_orders, "abbrechen", abbrechen)
    monkeypatch.setitem(acme_state._orders, EMAIL, {"email": EMAIL, "status": "waiting_challenge"})
    monkeypatch.setattr(acme_state, "_save_orders", lambda: None)
    assert "bestellung" in {s["id"] for s in ausscheiden.vorschau(EMAIL)["schritte"]}
    assert _los()["vollstaendig"], "schon ausgestellt ist kein Fehler, das Zertifikat liegt dann in der Ablage"
    assert [o["order_id"] for o in offen] == ["o2"] and not acme_state.laeuft(EMAIL)


def test_bestellung_bleibt_offen_wenn_der_abbruch_scheitert(lage, monkeypatch):
    monkeypatch.setattr(hub_orders, "list_pending", lambda: [{"order_id": "o1", "email": EMAIL}])

    async def abbrechen(oid, actor=""):
        return {"ok": False, "meldung": "Gerade nicht möglich."}
    monkeypatch.setattr(hub_orders, "abbrechen", abbrechen)
    r = _los()
    assert not r["vollstaendig"] and [s["id"] for s in r["schritte"] if not s["ok"]] == ["bestellung"]


def test_keine_erinnerung_an_aufbewahrte_zertifikate_auch_auf_der_nebenadresse(lage):
    _ablegen()
    _los()
    assert ausscheiden.ohne_ausgeschiedene([{"email": NEBEN}, {"email": ANDERE}]) == [{"email": ANDERE}]


def test_wieder_aktiviert_ist_nicht_mehr_ausgeschieden(lage):
    _ablegen()
    _los()
    assert ausscheiden.vermerk(EMAIL)
    asyncio.run(mb.api_save_mailboxes({"mailboxes": [{"email": ANDERE, "verarbeiten": True}], "teil": True}))
    assert ausscheiden.vermerk(EMAIL), "ein anderes Postfach ändert daran nichts"
    asyncio.run(mb.api_save_mailboxes({"mailboxes": [{"email": EMAIL, "verarbeiten": True}], "teil": True}))
    assert not ausscheiden.vermerk(EMAIL)


def test_ohne_zertifikat_bleibt_kein_vermerk(lage):
    assert _los()["vollstaendig"] and settings_store.get("AUSGESCHIEDEN") == {}


def test_entfernen_auf_der_smime_seite_loescht_auch_den_vermerk(lage):
    from webui.routen import smime
    _ablegen()
    _los()
    asyncio.run(smime.api_smime_entfernen(EMAIL, user="admin@firma.at"))
    assert not ausscheiden.vermerk(EMAIL) and smime_store.list_user_certs(EMAIL) == []


def test_rechte_werden_gezeigt_und_nicht_entzogen(lage, monkeypatch):
    for k, w in {"ADMIN_USERS": [{"upn": EMAIL, "role": "admin"}], "NOTIFICATION_RECIPIENTS": [NEBEN], "NOTBETRIEB_PROBEGRUPPE": [EMAIL],
                 "SMIME_AUTO_RULES": [{"action": "encrypt", "sender": EMAIL, "recipient": ""}]}.items():
        monkeypatch.setitem(settings_store._data, k, w)
    assert len(ausscheiden.vorschau(EMAIL)["rechte"]) == 4 and not ausscheiden.vorschau(ANDERE)["rechte"]
    _los()
    assert settings_store.get("ADMIN_USERS") and settings_store.get("NOTIFICATION_RECIPIENTS") == [NEBEN]


def test_ohne_adresse_abgelehnt(lage):
    assert asyncio.run(mb.api_ausscheiden({}, user="a")).status_code == 400
    assert asyncio.run(mb.api_ausscheiden_vorschau({"email": "g1"})).status_code == 400


# Wer alle Zertifikate durchgeht und dabei NICHT an einen Ablauf erinnert. Alles andere lässt Ausgeschiedene weg.
OHNE_ERINNERUNG = {("smime_store.py", "list_certs"),
                   ("abnahme.py", "_erneuerung_gescheitert"),      # nur Postfächer mit aktiviertem S/MIME
                   ("trust_store.py", "*"),                          # zählt Zertifikate je Aussteller
                   ("smime.py", "smime_page_v2"), ("smime.py", "api_smime_kv_status_refresh"),
                   ("app.py", "dashboard")}                          # filtert eine Zeile später, siehe unten


def test_jede_erinnerung_an_den_ablauf_laesst_ausgeschiedene_weg():
    import ast
    from pathlib import Path
    app = Path(ausscheiden.__file__).parent
    funde = []
    for p in app.rglob("*.py"):
        text = p.read_text(encoding="utf-8")
        if "list_certs()" not in text:
            continue
        for f in ast.walk(ast.parse(text)):
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = ast.get_source_segment(text, f)
                offen = q.count("list_certs()") - q.count("ohne_ausgeschiedene(smime_store.list_certs())")
                if offen > 0 and not {(p.name, f.name), (p.name, "*")} & OHNE_ERINNERUNG:
                    funde.append((p.name, f.name))
    assert not funde, f"erinnert auch an aufbewahrte Zertifikate: {funde}"
    assert "ausscheiden.ohne_ausgeschiedene(signing_certs)" in webui_quelltext()


def test_aufgabe_ablauf_ohne_erneuerung_nennt_ausgeschiedene_nicht(lage, monkeypatch):
    import abnahme
    smime_store.store_pem_slot(EMAIL, *_pem(*_zert(5)))
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {})
    assert abnahme._ablauf_ohne_erneuerung()["zustand"] == abnahme.OFFEN
    _los()
    assert abnahme._ablauf_ohne_erneuerung()["zustand"] == abnahme.OK


def test_speichern_ohne_wirkung_gilt_nicht_als_erledigt(lage, monkeypatch):
    _ablegen()

    async def nichts(body):
        return {"ok": True}
    monkeypatch.setattr(mb, "_speichern", nichts)
    r = _los()
    assert not r["vollstaendig"] and not next(s for s in r["schritte"] if s["id"] == "verarbeitung")["ok"]

    async def abgelehnt(body):
        return {"ok": False, "error": "gesperrt"}
    monkeypatch.setattr(mb, "_speichern", abgelehnt)
    assert "gesperrt" in _los()["schritte"][0]["text"]


def test_nicht_lesbare_zertifikate_am_ende_lassen_die_abschlusszeile_stehen(lage, monkeypatch):
    _ablegen()
    echt, n = ausscheiden._zertifikate, []

    def spaeter_kaputt(lg):
        n.append(1)
        if len(n) > 1:                                    # die Vorschau liest noch, danach nicht mehr
            raise OSError("Platte voll")
        return echt(lg)
    monkeypatch.setattr(ausscheiden, "_zertifikate", spaeter_kaputt)
    r = _los()
    assert not r["vollstaendig"] and "Platte voll" in r["schritte"][-1]["text"]
    assert ("Postfach ausgeschieden", EMAIL) in lage() and ausscheiden.vermerk(EMAIL)


def test_abgebrochene_bestellung_steht_mit_alt_und_neu_im_protokoll(lage, protokoll, monkeypatch):  # noqa: F811
    monkeypatch.setitem(acme_state._orders, EMAIL, {"email": EMAIL, "status": "waiting_challenge"})
    monkeypatch.setattr(acme_state, "_save_orders", lambda: None)
    _los()
    (z,) = [z for z in protokoll() if z["was"].startswith("Bestellung beim Ausscheiden")]
    assert z["alt"] == "läuft: CASTLE" and "beendet" in z["neu"]
