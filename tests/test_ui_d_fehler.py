"""S/MIME-Seiten: freigegebene Aussteller, wartende Zertifikate, Portal-Liste und Key-Vault-Texte."""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from test_ui_browser import browser, seite, server  # noqa: F401

import settings_store
import trust_store

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
EIGENER = "AB" * 32
AB_WERK = next(iter(trust_store.AB_WERK))
ERWEITERT = "localStorage.setItem('advsec_einstellungen', '1'); _initAdv('einstellungen');"


@pytest.fixture(autouse=True)
def freigaben_zuruecksetzen():
    vorher = dict(settings_store.get("TRUSTED_ISSUERS") or {})
    settings_store.update({"TRUSTED_ISSUERS": {}})
    yield
    settings_store.update({"TRUSTED_ISSUERS": vorher})


def _pem(adresse: str) -> bytes:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jetzt = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, adresse)]))
            .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Beispiel S/MIME CA")]))
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(jetzt - timedelta(days=1)).not_valid_after(jetzt + timedelta(days=200))
            .add_extension(x509.SubjectAlternativeName([x509.RFC822Name(adresse)]), critical=False)
            .sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.PEM)


# ── Freigegebene Aussteller ──────────────────────────────────────────────────

def test_liste_trennt_eigene_und_ab_werk():
    trust_store.freigeben(EIGENER, "Beispiel-CA (freigegeben)")
    trust_store.freigeben(AB_WERK, "zusätzlich von Hand")
    liste = {e["fingerabdruck"]: e for e in trust_store.freigaben_liste()}
    assert liste[EIGENER] == {"fingerabdruck": EIGENER, "bezeichnung": "Beispiel-CA", "ab_werk": False}
    assert liste[AB_WERK]["ab_werk"] is True


def test_zuruecknehmen_meldet_ob_es_gewirkt_hat():
    trust_store.freigeben(EIGENER, "Beispiel-CA")
    assert trust_store.freigabe_zuruecknehmen(EIGENER.lower()) is True
    assert EIGENER not in trust_store.freigaben()
    assert trust_store.freigabe_zuruecknehmen(EIGENER) is False


def test_uebernommenes_zertifikat_bleibt_nach_dem_zuruecknehmen():
    """Das sagt die Oberfläche zu: Verschlüsselt wird weiter mit dem Bestand."""
    import smime_store
    adresse = "bleibt@partner.example"
    trust_store.freigeben(EIGENER, "Beispiel-CA")
    smime_store.store_recipient_cert(adresse, _pem(adresse), herkunft="freigegeben")
    try:
        trust_store.freigabe_zuruecknehmen(EIGENER)
        assert smime_store.verschluesselungs_cert_path(adresse) is not None
    finally:
        smime_store.delete_recipient_cert(adresse)


def test_routen_nur_fuer_verwalter():
    from webui.deps import _require_admin
    from webui.routen import smime
    routen = [r for r in smime.router.routes if r.path.startswith("/api/smime/aussteller")]
    assert {m for r in routen for m in r.methods} == {"GET", "DELETE"}
    for r in routen:
        assert _require_admin in [d.call for d in r.dependant.dependencies], r.path


def test_freigabe_in_der_oberflaeche_zuruecknehmen(seite):  # noqa: F811
    trust_store.freigeben(EIGENER, "Beispiel <b>CA</b>")
    pg = seite("/settings/smime", breite=1440)
    pg.evaluate(ERWEITERT)
    zeilen = pg.locator("#aussteller-tbody tr")
    zeilen.nth(1).wait_for()
    assert "Beispiel <b>CA</b>" in zeilen.nth(0).inner_text()
    werk = zeilen.filter(has_text="ab Werk")
    assert werk.count() == 1 and werk.locator("button").count() == 0
    antwort = pg.evaluate("fp => sendJSON('DELETE', '/api/smime/aussteller/' + fp)", AB_WERK)
    assert not antwort["ok"] and antwort["http"] == 409
    zeilen.nth(0).get_by_role("button", name="Freigabe zurücknehmen").click()
    pg.locator("#aussteller-result", has_text="Freigabe zurückgenommen.").wait_for()
    pg.locator("#aussteller-tbody", has_text="noch keinen Aussteller").wait_for()
    assert EIGENER not in trust_store.freigaben()
    pg.context.close()


# ── Knöpfe an wartenden Zertifikaten und in der Durchsicht ───────────────────

@pytest.mark.parametrize("breite", [1440, 393])
def test_knoepfe_nicht_abgeschnitten(seite, monkeypatch, breite):  # noqa: F811
    import cert_wartestand
    import smime_harvest
    bis = (datetime.now(timezone.utc) + timedelta(days=200)).isoformat()
    gemeinsam = {"adresse": "buchhaltung@partner.example", "fingerabdruck": "CD" * 32,
                 "aussteller": "CN=Beispiel S/MIME CA,O=Beispiel-CA", "grund": "Aussteller unbekannt"}
    monkeypatch.setattr(cert_wartestand, "liste",
                        lambda: [{**gemeinsam, "gueltig_bis": bis, "seit": bis, "anzahl": 3}])
    monkeypatch.setattr(smime_harvest, "durchsicht",
                        lambda: [{**gemeinsam, "bis": bis, "selbst_ausgestellt": False}])
    pg = seite("/smime", breite=breite)
    for karte, anzahl in (("#wartend", 3), ("#durchsicht", 2)):
        lage = pg.evaluate("""k => { const c = document.querySelector(k), r = c.getBoundingClientRect().right;
            return [...c.querySelectorAll('td button.btn')].map(b => r - b.getBoundingClientRect().right); }""", karte)
        assert len(lage) == anzahl
        assert min(lage) >= 0, f"{karte}: Knopf ragt {-min(lage):.0f} px aus der Karte"
    # Die Entscheidung findet die Adresse weiterhin an ihrer Zeile.
    assert pg.evaluate("document.querySelector('#durchsicht td button.btn').closest('tr').dataset.adresse") \
        == gemeinsam["adresse"]
    pg.context.close()


# ── Portal-Nachrichten ───────────────────────────────────────────────────────

def test_portal_liste_ist_lesbar(seite):  # noqa: F811
    jetzt = datetime.now(timezone.utc)
    nachricht = {"token": "t1", "sender_email": "max@firma.at", "recipient_email": "p.meier@kanzlei.example",
                 "subject": "Vertragsentwurf", "created_at": jetzt.isoformat(),
                 "expires_at": (jetzt + timedelta(days=30)).isoformat(),
                 "read_at": None, "replied_at": None, "deleted": 0}

    def vorher(pg):
        pg.route("**/api/portal/admin/list*", lambda r: r.fulfill(json={
            "enabled": True, "retention_days": 30, "messages": [nachricht], "probleme": []}))
    pg = seite("/smime", breite=1440, vorher=vorher)
    pg.locator("#portal-msg-tbody tr").wait_for()
    gekuerzt = pg.evaluate("""() => [...document.querySelectorAll('#portal-msg-tabelle th, #portal-msg-tabelle td')]
        .filter(z => z.scrollWidth > z.clientWidth).map(z => z.textContent)""")
    assert gekuerzt == []
    erstellt = pg.locator("#portal-msg-tbody td").nth(3)
    assert re.fullmatch(r"\d\d\.\d\d\.\d{4}", erstellt.inner_text())
    assert re.search(r"\d\d:\d\d", erstellt.get_attribute("title")), "die Uhrzeit bleibt im Tooltip"
    pg.context.close()


# ── Key Vault ────────────────────────────────────────────────────────────────

def test_key_vault_texte_passen_zum_verhalten():
    import keyvault
    seite_smime = (VORLAGEN / "smime.html").read_text(encoding="utf-8")
    ablage = (VORLAGEN / "settings_smime.html").read_text(encoding="utf-8").split('id="schluesselablage"')[1]
    assert "Empfohlen: Schlüssel in Azure Key Vault" not in seite_smime
    assert "verlässt Azure nie" not in ablage, "im Modus mit Sicherung liegt eine Kopie auf dem Gateway"
    assert keyvault._kv_exportable() is False
    assert "exportable" not in ablage, "kein Modus legt Schlüssel exportierbar ab"


@pytest.mark.parametrize("modus,kopie", [("fallback", True), ("strict", False)])
def test_rueckfrage_beim_migrieren_nennt_den_modus(seite, modus, kopie):  # noqa: F811
    vorher = settings_store.get("KV_KEY_MODE")
    settings_store.update({"KV_KEY_MODE": modus})
    try:
        pg = seite("/smime", breite=1440)
        text = pg.evaluate("""() => { let t = ''; window.confirm = x => { t = x; return false; };
            migrateAllAndBackup(document.body); return t; }""")
        assert ("bleibt als key.pem.bak" in text) is kopie
        assert ("ohne Kopie gelöscht" in text) is not kopie
        assert ("ZIP-Backup" in text) is kopie, "bei „Strikt“ sperrt der Server den Download"
        pg.context.close()
    finally:
        settings_store.update({"KV_KEY_MODE": vorher})
