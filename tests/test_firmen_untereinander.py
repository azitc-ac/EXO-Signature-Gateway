"""Mehrere Firmen in einem Tenant: Je Firma gilt Post an die anderen als intern oder extern (intern.alle_intern).

Nur Gestaltung und Verschlüsselungswunsch hängen daran. Wer zum Tenant gehört, entscheidet weiter `ist_intern`.
"""
import ast
from pathlib import Path

import pytest

import ews_organisation as eo
import intern
import settings_store

APP = Path(__file__).resolve().parent.parent / "app"
MAX, ERIKA, SHOP = "max@nord.example", "erika@sued.example", "info@nord-shop.example"
EXTERN, OHNE = "kunde@extern.example", "alt@frueher.example"


@pytest.fixture
def firmen(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    monkeypatch.setattr(intern, "_postfaecher", lambda: {MAX, ERIKA, SHOP})
    monkeypatch.setattr(intern, "_domaenen", lambda: {"nord.example", "nord-shop.example", "sued.example", "frueher.example"})
    settings_store.update({"EWS_ONPREM_NAME": "Nord", "ORGANISATION_DOMAENEN": "nord.example, nord-shop.example"})
    b = eo.hinzufuegen("Süd")
    eo.schreiben({"ORGANISATION_DOMAENEN": "sued.example"}, b)
    return b


def test_vorgabe_ist_intern(firmen):
    assert intern.alle_intern([ERIKA], MAX) and intern.alle_intern([MAX], ERIKA)


def test_es_zaehlt_die_firma_des_absenders(firmen):
    settings_store.update({"ORGANISATION_ANDERE": "extern"})
    assert not intern.alle_intern([ERIKA], MAX) and not intern.alle_intern([SHOP, ERIKA], "MAX@Nord.example")
    assert intern.alle_intern([SHOP], MAX), "zweite Domäne derselben Firma"
    assert intern.alle_intern([MAX], ERIKA), "die Gegenrichtung ist eigens einzustellen"
    assert intern.alle_intern([OHNE], MAX) and intern.alle_intern([MAX, ERIKA], OHNE), "ohne Zuordnung wie bisher"
    assert not intern.alle_intern([SHOP, EXTERN], MAX) and not intern.alle_intern([], MAX)


def test_nur_mit_mehreren_firmen(firmen):
    settings_store.update({"ORGANISATION_ANDERE": "extern"})
    eo.entfernen(firmen)
    assert intern.alle_intern([ERIKA], MAX), "eine übrig gebliebene Einstellung wirkt nicht"


def test_doppelt_eingetragene_domaene_gehoert_zu_keiner(firmen):
    settings_store.update({"ORGANISATION_ANDERE": "extern", "ORGANISATION_DOMAENEN": "nord.example, sued.example"})
    assert intern.firma(ERIKA) is None and intern.alle_intern([ERIKA], MAX)


def test_sicherheitspruefungen_bleiben_beim_tenant(firmen):
    """Sonst bekäme ein Absender der eigenen Firma keine Fehlermeldung, und eine gefälschte Adresse der anderen fiele nicht auf."""
    from email.message import EmailMessage

    import absender_echt
    import handler
    for org in eo.alle():
        eo.schreiben({"ORGANISATION_ANDERE": "extern"}, org)
    m = EmailMessage()
    m["From"] = ERIKA
    for a in (MAX, ERIKA, SHOP, OHNE):
        assert intern.ist_intern(a) and handler._ist_eigener_absender(a)
    assert absender_echt._eigene_adresse(MAX, m) and absender_echt._eigene_adresse(EXTERN, m)


def test_verschluesselungswunsch_an_die_andere_firma_bleibt_bestehen(firmen):
    """ENC_INTERN_NORMAL stellt interne Post trotz Wunsch normal zu; an die andere Firma ginge sie sonst im Klartext."""
    from email.message import EmailMessage

    import handler
    m = EmailMessage()
    m["To"] = ERIKA
    assert settings_store.get("ENC_INTERN_NORMAL") is True and handler._enc_intern_normal(m, MAX, [ERIKA])
    settings_store.update({"ORGANISATION_ANDERE": "extern"})
    assert not handler._enc_intern_normal(m, MAX, [ERIKA])
    del m["To"]
    m["To"] = f"{SHOP}, {ERIKA}"
    assert not handler._enc_intern_normal(m, MAX, [SHOP]), "auch wenn nur der Kopf sie nennt"


def _aufrufe(name):
    for datei in sorted(APP.rglob("*.py")):
        for n in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) == name:
                yield datei.name, n


def test_jeder_aufrufer_nennt_den_absender():
    """Ohne ihn wäre die Einstellung an dieser Stelle still wirkungslos."""
    alle = list(_aufrufe("alle_intern"))
    assert {d for d, _n in alle} == {"handler.py", "addin_verfassen.py", "app.py"} and len(alle) == 10
    for datei, n in alle:
        assert len(n.args) == 2 and getattr(n.args[1], "id", "") in ("sender", "ident", "absender"), (datei, n.lineno)


def test_die_regeln_je_firma_nutzt_nur_intern():
    """Wer die Firma an anderer Stelle auswertet, zieht die Einstellung leicht in eine Sicherheitsprüfung hinein."""
    fremd = [d.name for d in APP.rglob("*.py") if d.name not in ("intern.py", "ews_organisation.py", "settings_store.py", "einstellungen_register.py", "settings.py")
             and ("ORGANISATION_ANDERE" in d.read_text(encoding="utf-8") or "intern.firma(" in d.read_text(encoding="utf-8"))]
    assert fremd == []


@pytest.fixture
def seite(firmen):
    from fastapi.testclient import TestClient

    from webui.app import app
    from webui.deps import _require_admin
    app.dependency_overrides[_require_admin] = lambda: "admin"
    yield TestClient(app, base_url="https://testserver", follow_redirects=False), firmen
    app.dependency_overrides.pop(_require_admin, None)


def test_karte_zeigt_die_gewaehlte_firma_und_die_offenen_domaenen(seite):
    c, b = seite
    t = c.get(f"/settings/signature?org={b}").text
    assert 'value="sued.example"' in t and "gelten für alle als intern: frueher.example" in t
    r = c.post("/settings", json={"EWS_ORGANISATION": b, "ORGANISATION_DOMAENEN": "@Sued.example; frueher.example", "ORGANISATION_ANDERE": "extern"})
    assert r.json()["ok"] and eo.wert("ORGANISATION_DOMAENEN", b) == "sued.example, frueher.example" and settings_store.get("ORGANISATION_ANDERE") == "intern"
    assert "Alle bekannten Domänen des Tenants sind einer Firma zugeordnet" in c.get("/settings/signature").text


@pytest.mark.parametrize("felder, teil", [({"ORGANISATION_DOMAENEN": "nord.example"}, "gehört schon zur Firma „Nord“"),
                                          ({"ORGANISATION_DOMAENEN": "kein name"}, "keine Mail-Domäne"),
                                          ({"ORGANISATION_ANDERE": "egal"}, "intern“ oder „extern")])
def test_ungueltiges_wird_mit_grund_abgelehnt(seite, felder, teil):
    c, b = seite
    r = c.post("/settings", json={"EWS_ORGANISATION": b, **felder})
    assert r.status_code == 400 and teil in r.json()["error"]


def test_statuszeile_nach_dem_speichern_ohne_neuladen(seite):
    """Die Seite führt die Zeile über /api/firmen/stand nach; Text und Zustand aus derselben Quelle wie beim Laden."""
    c, b = seite
    assert c.get("/api/firmen/stand").json() == {"ok": True, "zustand": "warnung",
                                                 "text": "Keiner Firma zugeordnet, gelten für alle als intern: frueher.example"}
    c.post("/settings", json={"EWS_ORGANISATION": b, "ORGANISATION_DOMAENEN": "sued.example, frueher.example"})
    d = c.get("/api/firmen/stand").json()
    assert d["zustand"] == "ok" and d["text"] in c.get("/settings/signature").text


def test_bleibt_eine_firma_mit_zuordnung_bleiben_die_felder_erreichbar(seite):
    """Nach dem Entfernen der zweiten Firma wirkt die Zuordnung nicht mehr, bliebe aber gespeichert und gälte mit der
    nächsten Firma wieder. Solange etwas eingetragen ist, muss man sie ändern und leeren können."""
    c, b = seite
    eo.entfernen(b)
    assert not eo.mehrere()
    t = c.get("/settings/signature").text
    assert 'id="firma-domaenen"' in t and 'value="nord.example, nord-shop.example"' in t and 'id="firmen-rest"' in t
    assert 'id="firmen-stand"' not in t, "keine Aussage über offene Domänen, solange es nur eine Firma gibt"
    karte = t[t.index('id="firmen"') - 200:t.index('id="firmen"')]
    assert 'data-adv="einstellungen" style="display:none"' not in karte, "sichtbar auch ohne erweiterte Ansicht"
    r = c.post("/settings", json={"ORGANISATION_DOMAENEN": ""})
    assert r.json()["ok"]
    t = c.get("/settings/signature").text
    assert 'id="firma-domaenen"' not in t, "leer und intern: nichts mehr zu ändern, die Karte tritt zurück"


def test_weitere_domaenennamen_sagen_dass_sie_nur_bei_mehreren_organisationen_wirken():
    """notbetrieb_anmeldung._organisation liest die Namen nur bei mehreren Organisationen."""
    t = (APP / "webui/templates/notbetrieb.html").read_text(encoding="utf-8")
    feld = t[t.index('id="nb-ldap-domaenen"'):]
    feld = feld[:feld.index("</div></div>")]
    assert "Wirkt nur bei mehreren Organisationen" in feld and "ohne Wirkung" in feld
