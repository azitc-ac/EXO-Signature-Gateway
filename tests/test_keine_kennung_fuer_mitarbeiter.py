"""Mitarbeiter lesen nie die Kennung eines Bezugswegs („castle_acme“, „hub:…“, „firma_test“).

Jede Mail und jede Seite, die ein Postfachinhaber sieht, wird für jeden Bezugsweg erzeugt: die eingebauten, die aus dem
Katalog und einen, den der Katalog nicht (mehr) kennt. Der Name läuft dabei über denselben Weg wie im Betrieb; ein Test,
der ihn selbst übergibt, fände die Kennung nicht."""
import asyncio
import re
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import ca_backends
import config
import einwilligung
import erneuerung_vorankuendigung as ev
import hub_catalog
import hub_client
import hub_orders
import notification
import settings_store
from ca_backends import hub_provider, registry

ADRESSE = "max@firma.example"
KATALOG = [{"id": "firma_a", "label": "Muster-Zertifikate", "umgebung": "prod", "price_cents": 990, "available": True,
            "validation": "mailbox"},
           {"id": "firma_a_test", "label": "Muster-Zertifikate", "umgebung": "test", "price_cents": 0, "available": True,
            "validation": "domain"}]
UNBEKANNT = "hub:nicht_im_katalog"
WEGE = [*registry._STATIC, *(f"hub:{p['id']}" for p in KATALOG), UNBEKANNT]
KENNUNGEN = [*registry._STATIC, "hub:", "firma_a", "nicht_im_katalog"]


@pytest.fixture
def post(monkeypatch, tmp_path):
    """Alle verschickten Mails als (Empfänger, Betreff + HTML)."""
    mails = []
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(hub_catalog, "_cache", {**hub_catalog._cache, "providers": KATALOG})
    monkeypatch.setattr(notification, "_graph_send", lambda an, betreff, html, *a, **k: mails.append((an, betreff + html)) or True)
    monkeypatch.setattr(notification, "_should_notify", lambda *_: True)
    monkeypatch.setattr(notification, "_get_notify_to", lambda: "it@firma.example")
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    for k, v in {"MAILBOX_CONFIG": {"g": {"primary": ADRESSE, "smime": True}}, "CA_USER_CONFIG": {}, ev.SCHLUESSEL: {}}.items():
        monkeypatch.setitem(settings_store._data, k, v)
    return mails


def _sauber(text: str, weg: str) -> None:
    gefunden = [k for k in KENNUNGEN if re.search(re.escape(k), text)]
    assert not gefunden, f"{weg}: {gefunden} in {re.sub('<[^>]+>', ' ', text)[:400]}"


def _cert(tage=20):
    return {"email": ADRESSE, "is_default": True, "days_left": tage,
            "expiry": (datetime.now() + timedelta(days=tage)).strftime("%d.%m.%Y")}


@pytest.mark.parametrize("weg", WEGE)
def test_mails_an_den_postfachinhaber(post, monkeypatch, weg):
    cfg = {"backend": weg, "auto_renew": True, "notify_user": True}
    import scheduler
    if ca_backends.get_backend(weg).can_auto_renew():             # fehlt die Zustimmung, ist das zugleich die Anfrage
        assert scheduler._automatisch_erneuern(ADRESSE, _cert(), cfg) == "angekuendigt"
    scheduler._send_user_renewal_notification(ADRESSE, _cert(), cfg, 30)
    einwilligung.anfrage_senden(ADRESSE, weg, erneut=True)
    if weg.startswith("hub:"):
        async def bestellen(*a, **k):
            return {"ok": True, "order_id": "1"}
        monkeypatch.setattr(hub_client, "cert_is_registered", lambda: True)
        monkeypatch.setattr(hub_client, "cert_order", bestellen)
        for name in ("vorab_sichern", "vorab_uebernehmen"):
            monkeypatch.setattr(hub_orders, name, lambda *a: "v")
        monkeypatch.setattr(hub_provider, "_generate_key_and_csr_pem", lambda e: (b"", b""))
        einwilligung.erteilen(ADRESSE, "nutzer")
        asyncio.run(ca_backends.get_backend(weg).initiate_renewal(ADRESSE, cfg))          # „gleich kommt eine Mail“, nur wenn die CA eine schickt
        name = hub_orders._ca_name(weg[4:])
        notification.send_user_cert_ready(ADRESSE, name)
        notification.send_user_cert_ready(ADRESSE, name, [{"name": "1.eml", "type": "x", "data": ""}])
    erwartet = 6 if weg == "hub:firma_a" else 5 if weg.startswith("hub:") else 3 if weg != "assisted_manual" else 2
    if weg == "digicert_direct":           # braucht keine Zustimmung: angekündigt wird nur der Verwaltung
        assert post.pop(0)[0] == "it@firma.example"
        erwartet = 2
    assert [an for an, _ in post] == [ADRESSE] * erwartet
    for _, text in post:
        _sauber(text, weg)


@pytest.mark.parametrize("weg", WEGE)
def test_seiten_fuer_den_postfachinhaber(post, monkeypatch, weg):
    import smime_store
    from webui.app import app

    async def nichts(self, *a, **k):
        return True
    monkeypatch.setattr(type(ca_backends.get_backend(weg)), "initiate_renewal", nichts)
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [_cert()])
    c = TestClient(app)
    ja = {"antwort": "ja", "lesen": "1", "im_namen": "1"}
    seiten = []
    for antwort in (ja, {"antwort": "ja"}, {"antwort": "nein"}):
        link = "/einwilligung/" + einwilligung.anfrage_erstellen(ADRESSE, weg)
        seiten += [c.get(link), c.post(link, data=antwort)]
    settings_store._data["CA_USER_CONFIG"] = {ADRESSE: {"backend": weg, "auto_renew": True}}
    einwilligung.widerrufen(ADRESSE)
    ev.ankuendigen(ADRESSE, _cert(), ca_backends.get_backend(weg).get_kurzname(), 14)
    link = re.search(r"/erneuerung/abwahl/[\w-]+", post[-1][1]).group(0)
    seiten += [c.get(link), c.post(link)]
    for r in seiten:
        assert r.status_code == 200
        _sauber(r.text, weg)


def test_der_katalog_im_test_wird_wirklich_benutzt(post):
    assert ca_backends.get_backend("hub:firma_a").get_kurzname() == "Muster-Zertifikate"
    assert ca_backends.get_backend(UNBEKANNT).get_kurzname() == ""


# ── Der Text sagt, was bei diesem Bezugsweg wirklich geschieht ──────────────────────────────────────────────────────
BEKANNT = ("prüft dafür per Mail, ob das Postfach dir gehört. Mit deiner Zustimmung", "prüft dafür per Mail, ob das Postfach mir gehört.")
UNKLAR = ("dafür eine Bestätigung per Mail, erledigt das mit deiner Zustimmung", "kann dafür eine Bestätigung per Mail verlangen.")
WORTLAUT = {"castle_acme": (BEKANNT, False), "castle_acme_staging": (BEKANNT, True), "hub:firma_a": (BEKANNT, False),
            "hub:firma_a_test": (UNKLAR, True), UNBEKANNT: (UNKLAR, False)}


@pytest.mark.parametrize("weg", WORTLAUT)
def test_zustimmung_beschreibt_den_wirklichen_ablauf(post, weg):
    from webui.app import app
    saetze, test = WORTLAUT[weg]
    einwilligung.anfrage_senden(ADRESSE, weg, erneut=True)
    mail = post[0][1]
    seite = TestClient(app).get(re.search(r"/einwilligung/[\w-]+", mail).group(0)).text
    name = ca_backends.get_backend(weg).get_kurzname()
    for text, satz, wessen in ((mail, saetze[0], "deiner"), (seite, saetze[1], "meiner")):
        text = " ".join(re.sub("<[^>]+>", "", text).split())
        assert satz in text and ("Testzertifikat" in text) is test
        # Die Zustimmung gilt für jede Zertifizierungsstelle: Der Name steht nur als Angabe dabei.
        assert f"Zertifizierungsstelle {wessen} Firma" + (f" (derzeit {name})" if name else "") + " " in text
        assert not re.search(r"[Dd]iese[rn]? (Zertifizierungs)?[Ss]telle|Ausgabestelle", text)


def test_jeder_weg_der_das_postfach_liest_hat_einen_wortlaut():
    """Kommt ein Bezugsweg dazu, gehört sein Ablauf hierher."""
    assert {w for w in WEGE if ca_backends.get_backend(w).liest_postfach()} == set(WORTLAUT)
