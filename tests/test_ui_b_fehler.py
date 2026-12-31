"""Vorlagen-Editor und Kampagnen: Was die Oberfläche sagt, muss stimmen.

* Eine Kampagne nennt, wie viele Postfächer sie erreicht, und bei keinem den Grund.
* Die Vorschau zeigt den Entwurf, ohne ihn zu speichern.
* Vorlagennamen werden umgeschrieben statt gekürzt.
* Nachrichten nehmen nur Platzhalter an, die beim Versand gefüllt sind.
* Ein leerer oder fehlerhafter Quelltext wird nicht gespeichert.
"""
from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import banner_campaigns  # noqa: E402
import config  # noqa: E402
import policies  # noqa: E402
import settings_store  # noqa: E402
import signature_engine  # noqa: E402
import usermail  # noqa: E402

JETZT = datetime.now(timezone.utc)


# ── Kampagnen: Reichweite ────────────────────────────────────────────────────

@pytest.fixture
def lage(tmp_path, monkeypatch):
    """Einstellungen nur im Speicher; `werte` ist frei änderbar."""
    werte: dict = {}
    monkeypatch.setattr(settings_store, "get", lambda k: werte.get(k, settings_store.DEFAULTS.get(k)))
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    for n in ("signature", "Sommer", "Normal"):
        (tmp_path / f"{n}.html").write_text(f"<p>{n}</p>")
    signature_engine._reload_env()
    werte["MAILBOX_CONFIG"] = {f"p{i}@firma.at": {"sig": True} for i in range(3)}
    yield werte
    signature_engine._reload_env()


def _kampagne(kennung="kmp_aaaaaaaa", **felder) -> dict:
    return {"id": kennung, "name": "Aktion", "banner": "Sommer", "enabled": True, "fuer": ["richtlinie", "eigen"], **felder}


def _weite(kennung="kmp_aaaaaaaa") -> dict:
    return banner_campaigns.reichweite(JETZT)[kennung]


def test_kampagne_ohne_treffer_nennt_den_haken(lage):
    lage["BANNER_CAMPAIGNS"] = [_kampagne()]
    w = _weite()
    assert (w["erreicht"], w["von"]) == (0, 3)
    assert "„alle ohne Banner“" in w["grund"]
    lage["BANNER_CAMPAIGNS"] = [_kampagne(fuer=["richtlinie", "eigen", "ohne"])]
    assert _weite() == {"erreicht": 3, "von": 3, "grund": "", "trotz_regel": []}


@pytest.mark.parametrize("aenderung,felder,wort", [
    ({}, {"banner": "Weg"}, "Banner-Vorlage"),
    ({"BAUSTEIN_BANNER_GATEWAY": False, "BAUSTEIN_BANNER_ADDIN": False}, {}, "abgeschaltet"),
    ({"MAILBOX_CONFIG": {"p@firma.at": {"smime": True}}}, {}, "Bei keinem Postfach"),
    ({}, {"group": "Vertrieb"}, "Zielgruppe gibt es nicht mehr"),
    ({"INTERNAL_GROUPS": {"Vertrieb": []}}, {"group": "Vertrieb"}, "In der Zielgruppe"),
])
def test_grund_wenn_niemand_erreicht_wird(lage, aenderung, felder, wort):
    lage.update(aenderung)
    lage["BANNER_CAMPAIGNS"] = [_kampagne(fuer=list(banner_campaigns.ARTEN), **felder)]
    w = _weite()
    assert w["erreicht"] == 0 and wort in w["grund"]


def test_frueheres_in_der_liste_geht_vor_und_geplantes_zaehlt_eigens(lage):
    alle = list(banner_campaigns.ARTEN)
    bald = (JETZT + timedelta(days=2)).isoformat()
    vorbei = (JETZT - timedelta(days=2)).isoformat()
    lage["BANNER_CAMPAIGNS"] = [_kampagne(fuer=alle), _kampagne("kmp_bbbbbbbb", fuer=alle),
                                _kampagne("kmp_cccccccc", fuer=alle, start=bald),
                                _kampagne("kmp_dddddddd", fuer=alle, end=vorbei)]
    w = banner_campaigns.reichweite(JETZT)
    assert w["kmp_aaaaaaaa"]["erreicht"] == 3
    assert w["kmp_bbbbbbbb"]["erreicht"] == 0 and "weiter oben" in w["kmp_bbbbbbbb"]["grund"]
    assert w["kmp_cccccccc"]["erreicht"] == 3
    assert "kmp_dddddddd" not in w


def test_zahl_stimmt_mit_dem_mailweg_ueberein(lage):
    """Gegen `policies.entscheiden` gezählt — dieselbe Entscheidung, die der Versand trifft."""
    zufall = random.Random(4)
    mc = {}
    for i in range(60):
        cfg = {"sig": zufall.random() < .8, "smime": True}
        if zufall.random() < .5:
            cfg["banner_template"] = zufall.choice(["", "Normal"])
        if i % 2:
            mc[f"p{i}@firma.at"] = cfg
        else:
            mc[f"guid-{i}"] = {**cfg, "primary": f"p{i}@firma.at", "known_addresses": [f"p{i}@firma.at", f"q{i}@firma.at"]}
    schluessel = list(mc)
    lage.update(MAILBOX_CONFIG=mc, INTERNAL_GROUPS={"A": schluessel[:25], "B": schluessel[20:45]})
    for schalter in (True, False):
        for standard in ("", "Normal"):
            lage.update(TEMPLATE_POLICIES={"sig": "default", "banner": standard},
                        CUSTOM_POLICIES=[{"condition_type": "group", "group_name": "B", "vorlagen": {"banner": "Normal"}}])
            lage[policies.SCHALTER_GRUPPE] = schalter
            lage["BANNER_CAMPAIGNS"] = [
                _kampagne("kmp_aaaaaaaa", name="Eins", group="A", fuer=["ohne", "eigen"]),
                _kampagne("kmp_bbbbbbbb", name="Zwei", fuer=["richtlinie"]),
                _kampagne("kmp_cccccccc", name="Drei", group="B", fuer=["ohne", "eigen"])]
            gezaehlt = {"Eins": 0, "Zwei": 0, "Drei": 0}
            for k, cfg in mc.items():
                b = policies.entscheiden(cfg.get("primary") or k, in_kette=False, alle_intern=False, jetzt=JETZT)["banner"]
                if b and b["kampagne"]:
                    gezaehlt[b["kampagne"]] += 1
            w = banner_campaigns.reichweite(JETZT)
            assert [w[f"kmp_{z * 8}"]["erreicht"] for z in "abc"] == list(gezaehlt.values())
            assert sum(gezaehlt.values()) > 5


def test_reichweite_bei_5000_postfaechern_schnell(lage):
    mc = {f"guid-{i}": {"sig": True, "primary": f"p{i}@firma.at", "known_addresses": [f"p{i}@firma.at"]} for i in range(5000)}
    lage.update(MAILBOX_CONFIG=mc, INTERNAL_GROUPS={"A": list(mc)},
                CUSTOM_POLICIES=[{"condition_type": "group", "group_name": "A", "vorlagen": {"banner": "Normal"}}],
                BANNER_CAMPAIGNS=[_kampagne(f"kmp_{i:08d}", group="A") for i in range(10)])
    t0 = time.perf_counter()
    w = banner_campaigns.reichweite(JETZT)
    dauer = time.perf_counter() - t0
    assert w["kmp_00000000"]["erreicht"] == 5000
    # Je Postfach einzeln aufgelöst dauerte es Minuten; die Grenze ist für langsame Rechner weit gesteckt.
    print(f"{dauer:.3f} s")
    assert dauer < 3, f"{dauer:.2f} s"


# ── Routen des Editors ───────────────────────────────────────────────────────

@pytest.fixture
def klient(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import graph_client
    from webui import deps
    from webui.app import app

    async def _nutzer(email):
        return graph_client.UserData(displayName="Max Mustermann", givenName="Max", surname="Mustermann", mail=email)
    monkeypatch.setattr(graph_client, "get_user", _nutzer)
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "signature.html").write_text("<p>Std</p>")
    (tmp_path / "Kurz.html").write_text("<p>Kurz</p>")
    signature_engine._reload_env()
    app.dependency_overrides[deps._check_auth] = lambda: "admin"
    try:
        yield TestClient(app), tmp_path
    finally:
        app.dependency_overrides.pop(deps._check_auth, None)
        signature_engine._reload_env()


def _stand(verz: Path) -> dict:
    return {p.name: p.read_bytes() for p in verz.iterdir()}


@pytest.mark.parametrize("art", ["signatur", "banner", "disclaimer", "oof"])
def test_entwurf_wie_gespeichert_und_ohne_zu_schreiben(klient, art):
    c, verz = klient
    text = ("Hallo {{ user.displayName }} {{ user.givenName }}"
            + (" {{ oof.zeitraum }} {{ zeitraum }} {oof.period} {name} {abwesend_bis} {{ oof.abwesend_ab }}" if art == "oof" else ""))
    meta = {"version": 1, "kind": art, "blocks": [{"type": "text", "text": text}, {"type": "name_field", "field": "displayName"}]}
    assert c.post("/api/templates/Test/create", json={"kind": art}).status_code == 200
    vorher = _stand(verz)
    q = "?email=max@firma.at&template=Test"
    entwurf = c.post("/api/preview-data" + q, json=meta)
    assert entwurf.status_code == 200, entwurf.text
    assert _stand(verz) == vorher, "die Vorschau darf nichts schreiben"
    assert c.post("/api/templates/Test/meta", json=meta).status_code == 200
    assert "Max Mustermann" in entwurf.json()["html"]
    assert entwurf.json()["html"] == c.get("/api/preview-data" + q).json()["html"]


def test_entwurf_mit_fehler_wird_gemeldet(klient):
    c, _ = klient
    r = c.post("/api/preview-data?template=default", json={"blocks": [{"type": "text", "text": "{{ user. }}"}]})
    assert r.status_code == 400 and "nicht darstellen" in r.json()["detail"]


def test_entwurf_laeuft_in_der_sandbox(klient):
    c, _ = klient
    r = c.post("/api/preview-data?template=default",
               json={"blocks": [{"type": "freetext", "html": "{{ user.__class__.__mro__[1].__subclasses__() }}"}]})
    assert r.status_code == 400


def test_entwurf_verlangt_die_wache_der_vorschau():
    from webui import deps
    from webui.routen import vorlagen
    wege = [r for r in vorlagen.router.routes if r.path == "/api/preview-data"]
    assert {m for r in wege for m in r.methods} == {"GET", "POST"}
    assert all(deps._check_auth in [d.call for d in r.dependant.dependencies] for r in wege)


# ── Namen ────────────────────────────────────────────────────────────────────

NAMEN = {"Grüße Büro Wien": "Gruesse_Buero_Wien", "Grüße": "Gruesse", "Café  Größe": "Cafe_Groesse",
         "A & B": "A_B", " Kurz ": "Kurz", "a__b-c": "a__b-c", "ÄÖÜẞ": "AeOeUeSS", "../x": "x", "!!": "", "-_a_-": "a"}


def test_namen_python():
    from webui.routen.vorlagen import _neuer_name
    assert {n: _neuer_name(n) for n in NAMEN} == NAMEN


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_namen_js_wie_python():
    js = (WURZEL / "app/webui/static/vorlagen_name.js").read_text(encoding="utf-8")
    aus = subprocess.run(["node", "-e", f"{js}\nconsole.log(JSON.stringify({json.dumps(list(NAMEN))}.map(vorlagenDateiname)))"],
                         capture_output=True, text=True, check=True, timeout=30)
    assert json.loads(aus.stdout) == list(NAMEN.values())


@pytest.mark.parametrize("weg,rumpf", [
    ("/api/templates/Gr%C3%BC%C3%9Fe%20Wien/create", {"kind": "signatur"}),
    ("/api/templates/Kurz/rename", {"ziel": "Grüße Wien"}),
    ("/api/templates/Kurz/duplicate", {"ziel": "Grüße Wien"}),
])
def test_wege_schreiben_um(klient, monkeypatch, weg, rumpf):
    from webui.routen import vorlagen
    monkeypatch.setattr(vorlagen, "_vorlagenverweise_umbenennen", lambda a, n: {})
    c, verz = klient
    r = c.post(weg, json=rumpf)
    assert r.status_code == 200 and r.json()["name"] == "Gruesse_Wien", r.text
    assert (verz / "Gruesse_Wien.html").exists()


# ── Nachrichten an Inhaber und Externe ───────────────────────────────────────

def _nachricht(text: str, betreff: str = "Hallo") -> dict:
    return {"version": 1, "kind": "usermail", "betreff": betreff, "blocks": [{"type": "text", "text": text}]}


@pytest.mark.parametrize("meta,wort", [
    (_nachricht("{{ user.displayName }}"), "user.displayName"),
    (_nachricht("Von {{ absendr }}"), "absendr"),
    (_nachricht("Text", betreff="{{ bearbeiter.mail }}"), "bearbeiter.mail"),
    (_nachricht("{{ absender|gibtsnicht }}"), "gibtsnicht"),
    ({**_nachricht(""), "blocks": [{"type": "name_field", "field": "displayName"}]}, "user.displayName"),
])
def test_nachricht_mit_falschem_platzhalter_wird_abgelehnt(klient, meta, wort):
    c, verz = klient
    vorher = _stand(verz)
    r = c.post("/api/templates/usermail_portal_notification/meta", json=meta)
    assert r.status_code == 400 and wort in r.json()["detail"], r.text
    assert _stand(verz) == vorher
    v = c.post("/api/preview-data?template=usermail_portal_notification", json=meta)
    assert v.status_code == 400 and wort in v.json()["detail"]


def test_nachricht_mit_gueltigen_platzhaltern_wird_verschickt(klient):
    c, _ = klient
    meta = _nachricht("Eigener Text von {{ absender }} {% if zugangscode %}mit Code{% endif %}", betreff="Von {{ absender_name }}")
    v = c.post("/api/preview-data?template=usermail_portal_notification", json=meta).json()
    assert "Eigener Text" in v["html"] and v["betreff"] == "Von Erika Mustermann"
    assert c.post("/api/templates/usermail_portal_notification/meta", json=meta).status_code == 200
    betreff, html = usermail.rendern("portal_notification", **usermail.beispielwerte("portal_notification"))
    assert (betreff, html) == (v["betreff"], v["html"])


@pytest.mark.parametrize("schluessel", list(usermail.VORLAGEN))
def test_mitgelieferte_nachrichten_bestehen_die_pruefung(schluessel):
    assert usermail.entwurf_fehler(schluessel, usermail.standard_meta(schluessel)) is None
    assert set(usermail.beispielwerte(schluessel)) <= set(usermail.erlaubte_platzhalter(schluessel))
    for alt in usermail.fruehere_vorgaben(schluessel):
        assert usermail.entwurf_fehler(schluessel, alt) is None


def test_editor_einer_nachricht_ohne_signatur_hinweise(klient):
    c, _ = klient
    s = c.get("/template?name=usermail_portal_notification").text
    assert "baukasten-variablen-hilfe" not in s and "Vier Namensräume" not in s
    assert 'let TEMPLATE_KIND = "usermail"' in s
    assert "„usermail_portal_notification“" not in s
    assert "addBlock('name_field')\"" not in s and "addBlock('text')\"" in s
    assert "raw-save-btn\"" not in s
    signatur = c.get("/template").text
    assert "baukasten-variablen-hilfe" in signatur and "addBlock('name_field')\"" in signatur and 'id="raw-save-btn"' in signatur


# ── Quelltext ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("quelle,wort", [
    ("", "Die Vorlage ist leer"), (" \r\n ", "Die Vorlage ist leer"),
    ("<p>{{ user.displayName </p>", "enthält einen Fehler"), ("<p>{{ user.mail|gibtsnicht }}</p>", "enthält einen Fehler"),
])
def test_quelltext_abgelehnt_und_eingabe_bleibt(klient, quelle, wort):
    c, verz = klient
    vorher = _stand(verz)
    r = c.post("/template", data={"template_name": "Kurz", "html_content": quelle}, follow_redirects=False)
    assert r.status_code == 400 and wort in r.text
    assert _stand(verz) == vorher
    feld = re.search(r'<textarea id="html_content"[^>]*>(.*?)</textarea>', r.text, re.S).group(1)
    assert "Kurz" not in feld
    if "user" in quelle:
        assert "{{ user." in feld


def test_quelltext_gueltig_und_nachricht_nicht_ueber_den_quelltext(klient):
    c, verz = klient
    r = c.post("/template", data={"template_name": "Kurz", "html_content": "<p>{{ custom_u.x }}</p>"}, follow_redirects=False)
    assert r.status_code == 303 and (verz / "Kurz.html").read_text() == "<p>{{ custom_u.x }}</p>"
    r = c.post("/template", data={"template_name": "usermail_portal_notification", "html_content": "<p>x</p>"}, follow_redirects=False)
    assert r.status_code == 400 and "Bausteinen" in r.text
    assert not list(verz.glob("usermail_*"))


# ── Im Browser ───────────────────────────────────────────────────────────────

pytest.importorskip("playwright")
pytest.importorskip("uvicorn")
from test_ui_browser import browser, seite, server  # noqa: E402,F401


def test_vorschau_folgt_dem_tippen(klient, seite):  # noqa: F811
    c, verz = klient
    c.post("/api/templates/Test/create", json={"kind": "signatur"})
    c.post("/api/templates/Test/meta", json={"kind": "signatur", "blocks": [{"type": "greeting", "text": "Alter Gruß"}]})
    vorher = _stand(verz)
    pg = seite("/template?name=Test", breite=1280, vorher=lambda p: p.route(
        "**/api/mailboxes/namen", lambda r: r.fulfill(json={"mailboxes": [{"email": "max@firma.at", "name": "Max"}]})))
    rahmen = pg.frame_locator("#preview-box iframe")
    rahmen.get_by_text("Alter Gruß").wait_for(timeout=8000)
    pg.locator(".block-card-header").first.click()
    pg.wait_for_timeout(1200)           # das Zeichnen nach dem Laden abwarten — sonst käme der neue Text damit an
    pg.locator(".block-card input[name=text]").first.fill("Neuer Gruß")
    rahmen.get_by_text("Neuer Gruß").wait_for(timeout=8000)
    assert _stand(verz) == vorher
    pg.context.close()


_LOGO_SVG = ("data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='30'%3E"
             "%3Ctext x='0' y='22' font-size='22' fill='%231f2937'%3EFIRMA%3C/text%3E%3C/svg%3E")


@pytest.mark.parametrize("breite,thema", [(1280, "light"), (1280, "dark"), (393, "light")])
def test_vorschau_dunkel_nur_anzeige(klient, seite, breite, thema):  # noqa: F811
    """Umschalter „Dunkel“: Farben im Rahmen umgekehrt, Bilder unverändert, Hinweis sichtbar; bleibt beim
    Neuzeichnen und nach dem Neuladen; an der Vorlage ändert sich nichts."""
    c, verz = klient
    c.post("/api/templates/Test/create", json={"kind": "signatur"})
    c.post("/api/templates/Test/meta", json={"kind": "signatur", "blocks": [
        {"type": "greeting", "text": "Viele Grüße"},
        {"type": "freetext", "html": f'<p style="color:#0078d4">Max Mustermann</p><img alt="Logo" src="{_LOGO_SVG}">'}]})
    vorher = _stand(verz)
    pg = seite("/template?name=Test", breite=breite, thema=thema, vorher=lambda p: p.route(
        "**/api/mailboxes/namen", lambda r: r.fulfill(json={"mailboxes": [{"email": "max@firma.at", "name": "Max"}]})))
    rahmen = pg.frame_locator("#preview-box iframe")
    rahmen.get_by_text("Viele Grüße").wait_for(timeout=8000)

    def filter_von(sel):
        return rahmen.locator(sel).first.evaluate("e => getComputedStyle(e).filter")
    assert filter_von("body") == "none" and pg.locator("#vorschau-farbe-hinweis").is_hidden()
    pg.click("#vorschau-dunkel-btn")
    assert "invert(1)" in filter_von("body") and "invert(1)" in filter_von("img")
    # Auch der Streifen unter dem Rumpf ist dunkel, nicht weiß
    assert rahmen.locator("html").evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(0, 0, 0)"
    assert pg.locator("#vorschau-farbe-hinweis").is_visible()
    assert pg.get_attribute("#vorschau-dunkel-btn", "aria-pressed") == "true"
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Seite läuft über"
    ziel = os.environ.get("DURCHSICHT_DIR")
    if ziel:
        Path(ziel).mkdir(parents=True, exist_ok=True)
        pg.locator(".baukasten-vorschau").screenshot(path=str(Path(ziel) / f"vorschau_dunkel_{thema}_{breite}.png"))
    # Neu gezeichnet (neuer Rahmen) bleibt es dunkel
    pg.evaluate("refreshPreview()")
    pg.wait_for_timeout(800)
    rahmen.get_by_text("Viele Grüße").wait_for(timeout=8000)
    assert "invert(1)" in filter_von("body")
    pg.reload()
    rahmen = pg.frame_locator("#preview-box iframe")
    rahmen.get_by_text("Viele Grüße").wait_for(timeout=8000)
    assert "invert(1)" in filter_von("body"), "die Wahl bleibt nach dem Neuladen"
    pg.click("#vorschau-hell-btn")
    assert filter_von("body") == "none" and pg.locator("#vorschau-farbe-hinweis").is_hidden()
    assert _stand(verz) == vorher
    pg.context.close()


def test_namensdialog_zeigt_das_ergebnis(seite):  # noqa: F811
    pg = seite("/template", breite=1280)
    pg.evaluate("createNewTemplate()")
    assert pg.locator("#neu-name-hinweis").is_hidden()
    pg.locator("#neu-name").fill("Grüße Büro Wien")
    assert pg.locator("#neu-name-hinweis").inner_text() == "Wird angelegt als: Gruesse_Buero_Wien"
    pg.locator("#neu-name").fill("Kurz")
    assert pg.locator("#neu-name-hinweis").is_hidden()
    pg.context.close()


def test_kampagnenliste_warnt_bei_null(seite):  # noqa: F811
    def zeile(name, weite):
        return {**_kampagne(), "name": name, "status": "aktiv", "reichweite": weite}
    antwort = {"ok": True, "banners": ["Sommer"], "groups": [], "campaigns": [
        zeile("Leer", {"erreicht": 0, "von": 3, "grund": "Setze den Haken."}), zeile("Voll", {"erreicht": 2, "von": 3, "grund": ""})]}
    pg = seite("/kampagnen", vorher=lambda p: p.route("**/api/campaigns", lambda r: r.fulfill(json=antwort)))
    zeilen = pg.locator("#kampagnen-body tr")
    assert "erreicht kein Postfach" in zeilen.nth(0).inner_text() and "Setze den Haken." in zeilen.nth(0).inner_text()
    assert "erreicht 2 von 3 Postfächern" in zeilen.nth(1).inner_text()
    assert zeilen.nth(1).locator(".k-warnung").count() == 0
    kasten = zeilen.nth(0).locator(".k-warnung").bounding_box()
    assert kasten["x"] + kasten["width"] <= 393, "auf dem Telefon ohne Rollen sichtbar"
    pg.context.close()


def test_nachricht_ohne_verwaistes_mehr_ueber_der_vorschau(seite):  # noqa: F811
    pg = seite("/template?name=usermail_portal_notification")
    assert pg.locator("#vorschau-richtlinie-link").is_hidden()
    assert pg.locator(".baukasten-vorschau").get_by_text("mehr", exact=True).locator("visible=true").count() == 0
    pg.context.close()
