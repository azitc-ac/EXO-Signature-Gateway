"""Das Änderungsprotokoll sagt bei jedem Zertifikat, woher es kommt: Bestellung, Widerruf, Speichern.

„Automatische Erneuerung“ muss trennscharf sein, deshalb nennen auch die Wege von Hand ihre Herkunft, und jeder neue
Aufrufer fällt hier auf.
"""
import ast
import asyncio
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, Encoding, NoEncryption, PrivateFormat, pkcs12
from cryptography.x509.oid import NameOID

import acme_state
import hub_orders
import smime_store
import zertifikat_herkunft as zh
from test_aenderungsprotokoll import protokoll  # noqa: F401
from test_castle_wiederholung import EMAIL, welt  # noqa: F401

APP = Path(zh.__file__).parent


def _zert(tage, aussteller="CASTLE Platform"):
    k = ec.generate_private_key(ec.SECP256R1())
    jetzt = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, EMAIL)])
    c = (x509.CertificateBuilder().subject_name(name)
         .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "IRE1"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, aussteller)]))
         .public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(jetzt - timedelta(days=1)).not_valid_after(jetzt + timedelta(days=tage))
         .add_extension(x509.SubjectAlternativeName([x509.RFC822Name(EMAIL)]), False).sign(k, hashes.SHA256()))
    return c, k


def _pem(c, k):
    return c.public_bytes(Encoding.PEM), k.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())


@pytest.fixture
def ablage(tmp_path, monkeypatch, protokoll):  # noqa: F811
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path / "smime")
    monkeypatch.setattr(smime_store, "_key_encryption", NoEncryption)
    monkeypatch.setattr(hub_orders, "_DIR", tmp_path / "hub")
    return lambda: [(z["was"], z["ziel"]) for z in reversed(protokoll())]


def _tag(tage):
    return (datetime.now(timezone.utc) + timedelta(days=tage)).strftime("%d.%m.%Y")


@pytest.mark.parametrize("herkunft", [zh.AUTOMATISCH, zh.VON_HAND])
def test_castle_erneuerung_schreibt_start_widerruf_und_ablage(welt, ablage, monkeypatch, herkunft):  # noqa: F811
    """Der ganze Weg, das Zertifikat kommt in einer späteren Aufgabe und nach einem Neustart an."""
    import inspect
    import scheduler
    alt = smime_store.store_pem_slot(EMAIL, *_pem(*_zert(2)))
    vorher = len(ablage())

    async def widerrufen(email, client, fid, cert_path, key_path, reason, grund, wer):
        return True
    monkeypatch.setattr(acme_state, "_widerruf_ausfuehren", widerrufen)
    monkeypatch.setattr(acme_state, "_revoke_existing_cert_before_reissue", ECHTER_WIDERRUF)
    welt["antworten"] = ["201"]
    with zh.als(herkunft):
        asyncio.run(scheduler._samt_folgeaufgaben(acme_state.initiate_acme_order(EMAIL, {})))
    assert zh.aktuell() == ""
    order = acme_state.get_order(EMAIL)
    assert order["herkunft"] == herkunft, "ohne Eintrag im Vorgang ginge sie beim Neustart verloren"
    c, k = _zert(180)
    order = {**order, "cert_key_pem": _pem(c, k)[1].decode()}
    monkeypatch.setattr("notification.send_cert_renewal_success", lambda *a: True)
    asyncio.run(acme_state._zertifikat_uebernehmen(order, _pem(c, k)[0], EMAIL, "f"))
    neu = smime_store._slot_id(c)
    assert ablage()[vorher:] == [
        (f"{herkunft}: Erneuerung gestartet", f"{EMAIL} · CASTLE · bisheriges Zertifikat gültig bis {_tag(2)}"),
        (f"{herkunft}: Altes Zertifikat widerrufen (ersetzt)", f"{EMAIL} · {alt['slot_id']}"),
        (f"{herkunft}: Zertifikat gespeichert", f"{EMAIL} · {neu} · Aussteller {smime_store._friendly_issuer(c)} · gültig bis {_tag(180)}")]
    assert inspect.iscoroutinefunction(ECHTER_WIDERRUF)


ECHTER_WIDERRUF = acme_state._revoke_existing_cert_before_reissue


def test_erste_bestellung_heisst_nicht_erneuerung(ablage):
    with zh.als(zh.VON_HAND):
        zh.bestellung_gestartet(EMAIL, "CASTLE")
    assert ablage() == [("Von Hand bestellt: Bestellung gestartet", f"{EMAIL} · CASTLE")]


def test_ohne_einwilligung_kein_start_im_protokoll(welt, ablage, monkeypatch):  # noqa: F811
    import einwilligung

    def fehlt(email):
        raise acme_state.EinwilligungFehlt("fehlt")
    monkeypatch.setattr(einwilligung, "verlangen", fehlt)
    with pytest.raises(acme_state.EinwilligungFehlt), zh.als(zh.AUTOMATISCH):
        asyncio.run(acme_state.initiate_acme_order(EMAIL, {}))
    assert ablage() == []


@pytest.mark.parametrize("herkunft, erwartet", [(zh.AUTOMATISCH, zh.AUTOMATISCH), ("", zh.UNBEKANNT)])
def test_hub_bestellung_behaelt_die_herkunft_bis_zur_abholung(ablage, monkeypatch, herkunft, erwartet):
    import hub_client
    c, k = _zert(365, "Muster-CA")
    cert, key = _pem(c, k)
    with zh.als(herkunft):
        vorab = hub_orders.vorab_sichern(EMAIL, "muster", key, "CSR")
    hub_orders.vorab_uebernehmen(vorab, "o-1", 0)                 # ab hier ein anderer Lauf

    async def antwort(oid):
        return {"ok": True, "status": "issued", "cert_pem": cert.decode()}
    monkeypatch.setattr(hub_client, "cert_get_order", antwort)
    gemeldet = []
    monkeypatch.setattr(hub_orders, "_notify_issued", lambda e, p, info, order: gemeldet.append(info["herkunft"]))
    (meta,) = hub_orders.list_pending()
    assert asyncio.run(hub_orders._abholen(meta)) == 1
    ((was, ziel),) = ablage()
    assert was == f"{erwartet}: Zertifikat gespeichert" and f"gültig bis {_tag(365)}" in ziel
    assert gemeldet == [erwartet]


def test_hochladen_nennt_sich_so(ablage):
    c, k = _zert(90)
    p12 = pkcs12.serialize_key_and_certificates(b"x", k, c, None, BestAvailableEncryption(b"pw"))
    with zh.als(zh.HOCHGELADEN):
        smime_store.store_p12_slot(EMAIL, p12, "pw")
    smime_store.import_signing_pem(EMAIL, *_pem(*_zert(30)))
    assert [w for w, _z in ablage()] == ["Von Hand hochgeladen: Zertifikat gespeichert", "Aus einer Sicherung eingespielt: Zertifikat gespeichert"]


def test_jeder_aufrufer_nennt_eine_herkunft():
    """Wer bestellt oder ablegt, tut es in `zertifikat_herkunft.als(…)`, oder steht hier mit Grund."""
    ohne = {("ca_backends/hub_provider.py", "store_pem_slot"): "läuft noch im Kontext der Bestellung",
            ("smime_store.py", "store_p12_slot"): "Verträglichkeit, store_p12 hat keinen Aufrufer"}
    gesucht, gefunden = {"store_pem_slot", "store_p12_slot", "initiate_renewal"}, 0
    for p in APP.rglob("*.py"):
        baum = ast.parse(p.read_text(encoding="utf-8"))
        gedeckt = {id(k) for w in ast.walk(baum) if isinstance(w, ast.With) and any("herkunft.als(" in ast.unparse(i.context_expr) for i in w.items)
                   for k in ast.walk(w)}
        for k in ast.walk(baum):
            if isinstance(k, ast.Call) and (name := getattr(k.func, "attr", getattr(k.func, "id", ""))) in gesucht:
                gefunden += 1
                assert id(k) in gedeckt or (p.relative_to(APP).as_posix(), name) in ohne, f"{p.name}:{k.lineno} {name} ohne Herkunft"
    assert gefunden >= 9
    quelle = (APP / "scheduler.py").read_text(encoding="utf-8")
    assert re.search(r"als\(zertifikat_herkunft\.AUTOMATISCH\):\s+_erneuerung_starten\(backend\.initiate_renewal", quelle)
    for datei in ("acme_state.py", "ca_backends/hub_provider.py", "ca_backends/digicert_direct.py"):
        assert "zertifikat_herkunft.bestellung_gestartet(" in (APP / datei).read_text(encoding="utf-8"), datei


HERKUENFTE = {n: w for n, w in vars(zh).items() if n.isupper() and isinstance(w, str)}


def test_jede_herkunft_hat_einen_satz_fuer_die_mail():
    assert len(HERKUENFTE) >= 8
    assert set(HERKUENFTE.values()) == set(zh.MAIL_SATZ), "neue Herkunft: Satz in MAIL_SATZ eintragen"
    assert len(set(zh.MAIL_SATZ.values())) == len(zh.MAIL_SATZ)
    assert [h for h, s in zh.MAIL_SATZ.items() if "automatisch" in s] == [zh.AUTOMATISCH], "sonst ist „automatisch“ nicht trennscharf"


@pytest.mark.parametrize("herkunft", sorted(HERKUENFTE.values()))
@pytest.mark.parametrize("weg", ["castle", "hub"])
def test_erfolgsmail_nennt_weg_und_aussteller(ablage, monkeypatch, herkunft, weg):
    import notification
    da = []
    monkeypatch.setattr(notification, "_should_notify", lambda *_: True)
    monkeypatch.setattr(notification, "_get_notify_to", lambda: ["admin@firma.at"])
    monkeypatch.setattr(notification, "_graph_send", lambda to, betreff, html, **k: da.append((betreff, html)) or True)
    with zh.als(herkunft):
        info = smime_store.store_pem_slot(EMAIL, *_pem(*_zert(180)))
    notification.send_cert_renewal_success(EMAIL, info) if weg == "castle" else notification.send_hub_cert_issued(EMAIL, "Certum", info)
    ((betreff, html),) = da
    assert zh.MAIL_SATZ[herkunft] in html and "CASTLE Platform" in html and _tag(180) in html
    assert "Self-Service" not in html and "Subject" not in html
    titel = "S/MIME-Zertifikat erneuert" if herkunft == zh.AUTOMATISCH else "Neues S/MIME-Zertifikat"
    assert betreff == f"✓ {titel} – {EMAIL}"


def test_nicht_lesbares_bisheriges_zertifikat_haelt_keine_bestellung_auf(ablage, monkeypatch):
    """Sonst bliebe beim Hub die vorab gesicherte Bestellung liegen und sperrte jede weitere für das Postfach."""
    def kaputt(_email):
        raise OSError("Platte voll")
    monkeypatch.setattr(smime_store, "list_user_certs", kaputt)
    zh.bestellung_gestartet(EMAIL, "CASTLE")
    assert ablage() == [("Bestellung gestartet", f"{EMAIL} · CASTLE")]
