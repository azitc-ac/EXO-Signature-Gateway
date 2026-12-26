"""Vorlagen-Editor im Browser: Bausteine, Bild, Menü „Weitere Aktionen“, unverändertes Speichern."""
import json
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "app"))

from test_ui_browser import browser, seite, server  # noqa: E402,F401

SEED = WURZEL / "app/seed_templates"
PIXEL = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


@pytest.fixture
def verz(tmp_path, monkeypatch):
    import config
    import settings_store
    import signature_engine
    v = tmp_path / "v"
    v.mkdir()
    (v / "signature.html").write_text("<p>Standard</p>", encoding="utf-8")
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(v))
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    signature_engine._reload_env()
    yield v
    signature_engine._reload_env()


def _anlegen(verz, name, bausteine, **meta):
    import template_builder
    m = {"version": 1, "kind": "signatur", "blocks": bausteine, **meta}
    (verz / f"{name}.html").write_text(template_builder.render_html(m), encoding="utf-8")
    (verz / f"{name}.meta.json").write_text(json.dumps(m), encoding="utf-8")


# Jede Bausteinart, dazu Werte, die der Editor heute so nicht mehr anbietet.
ALLES = [
    {"id": "1", "type": "greeting", "text": "Grüße", "italic": True},
    {"id": "2", "type": "name_field"},
    {"id": "3", "type": "field", "field": "jobTitle", "prefix": "Pos.:", "bedingung": "selbst"},
    {"id": "4", "type": "field", "field": "custom.alt"}, {"id": "5", "type": "field", "field": "custom_b.weg"},
    {"id": "6", "type": "field", "field": "bearbeiter.department", "bold": True},
    {"id": "7", "type": "field", "field": "fax"},
    {"id": "8", "type": "address", "one_line": True, "show_country": True},
    {"id": "9", "type": "phone", "field": "phone", "prefix": "T", "label": "Anruf"},
    {"id": "10", "type": "email_link", "label": "Schreib mir"}, {"id": "11", "type": "web_link"},
    {"id": "12", "type": "booking_link", "label": "Termin"},
    {"id": "13", "type": "social", "platform": "LinkedIn", "url": "https://example.org/x"},
    {"id": "14", "type": "text", "text": "**a**\n{{ user.city }}", "font": "Lato", "align": "center", "underline": True},
    {"id": "15", "type": "freetext", "html": "<b>{{ user.jobTitle }}</b>"},
    {"id": "16", "type": "logo", "url": PIXEL, "width": 40, "alt": "Firma", "link": "https://example.org"},
    {"id": "17", "type": "divider", "color": "#abc", "margin": 3}, {"id": "18", "type": "spacer", "height": 5},
    {"id": "19", "type": "badge", "label": "NEU", "html": "<i>x</i>"},
    {"id": "20", "type": "box", "radius": 8, "width": 300, "padding": 6, "children": [
        {"id": "21", "type": "two_col", "gap": 9, "left": [{"id": "22", "type": "mobile"}],
         "right": [{"id": "23", "type": "logo", "url": "https://example.org/l.png"}]}]},
]


def _ohne_id(x):
    if isinstance(x, dict):
        return {k: _ohne_id(v) for k, v in x.items() if k != "id"}
    return [_ohne_id(v) for v in x] if isinstance(x, list) else x


def _vorhanden():
    yield "Alles", ALLES
    for p in sorted(SEED.glob("*.meta.json")):
        yield p.name.split(".")[0], json.loads(p.read_text(encoding="utf-8"))["blocks"]


@pytest.mark.parametrize("name,bausteine", list(_vorhanden()), ids=lambda x: x if isinstance(x, str) else "")
def test_unveraendert_speichern_aendert_die_vorlage_nicht(seite, verz, name, bausteine):  # noqa: F811
    _anlegen(verz, "Bestand", bausteine)
    html = (verz / "Bestand.html").read_bytes()
    pg = seite("/template?name=Bestand", breite=1280)
    pg.wait_for_selector(".block-card")
    # Alles einmal aufklappen: Auch das Ansehen darf keinen Wert ändern.
    pg.evaluate("""() => { for (let i = 0; i < 3; i++)
        document.querySelectorAll('.auf-pfeil[aria-expanded=false]').forEach(p => p.click());
        document.querySelectorAll('#block-list details').forEach(d => { d.open = true; }); }""")
    pg.wait_for_timeout(200)
    if name == "Alles":          # auch ein Feld, das die Auswahl nicht kennt, steht dort mit seinem Wert
        gezeigt = pg.eval_on_selector_all(".block-card select[name=field]", "l => l.map(s => s.value)")
        assert gezeigt[:4] == ["jobTitle", "custom.alt", "custom_b.weg", "bearbeiter.department"] and "fax" in gezeigt
    assert pg.locator("#save-builder-btn").is_disabled(), "unverändert, aber als Änderung gemeldet"
    pg.evaluate("saveBuilder()")
    pg.wait_for_function("document.getElementById('save-ok').style.display === 'block'")
    assert (verz / "Bestand.html").read_bytes() == html
    neu = json.loads((verz / "Bestand.meta.json").read_text(encoding="utf-8"))
    alt = _ohne_id(bausteine)

    def telefon(x):      # beim Telefon trug `label` früher den Präfix; er wird ausgeschrieben, die Ausgabe bleibt gleich
        if isinstance(x, list):
            return [telefon(v) for v in x]
        x = {k: telefon(v) if isinstance(v, list) else v for k, v in x.items()}
        if x["type"] in ("phone", "mobile") and "prefix" not in x:
            x["prefix"] = x.pop("label", "Mobil:" if x["type"] == "mobile" else "Tel:")
        return x
    assert _ohne_id(neu["blocks"]) == telefon(alt)
    pg.context.close()


def test_neuer_baustein_offen_selten_gebrauchtes_zu(seite, verz):  # noqa: F811
    _anlegen(verz, "Test", [{"id": "1", "type": "greeting", "text": "Hallo"}])
    pg = seite("/template?name=Test", breite=1280)
    pg.wait_for_selector(".block-card")
    erste = pg.locator(".block-card").first
    assert erste.locator(".auf-pfeil").get_attribute("aria-expanded") == "false"
    pg.click("#add-block-wrap > button")
    pg.click("#block-picker >> text=Feld (beliebig)")
    karte = pg.locator(".block-card").last
    assert karte.locator("select[name=field]").is_visible()
    assert karte.locator(".auf-pfeil").get_attribute("aria-expanded") == "true"
    assert karte.locator("select[name=field] option:checked").inner_text() == "Position"
    assert karte.locator("select[name=field]").input_value() == "jobTitle"
    for selten in ("select[name=bedingung]", "input[name=bold]"):
        assert not karte.locator(selten).is_visible(), selten
    karte.locator("summary:has-text('Weitere Einstellungen')").click()
    for selten in ("select[name=bedingung]", "input[name=bold]"):
        assert karte.locator(selten).is_visible(), selten
    karte.locator("select[name=field]").select_option("department")
    assert karte.locator(".block-summe").inner_text() == "Abteilung"
    karte.locator(".auf-pfeil").click()
    assert not karte.locator("select[name=field]").is_visible()
    pg.context.close()


def test_neuer_baustein_in_einer_spalte_offen(seite, verz):  # noqa: F811
    _anlegen(verz, "Test", [{"id": "1", "type": "two_col", "left": [], "right": []}])
    pg = seite("/template?name=Test", breite=1280)
    pg.locator(".block-card .auf-pfeil").first.click()
    pg.evaluate("addColBlock('1', 'left', 'greeting')")
    unter = pg.locator(".col-block-item")
    assert unter.locator("input[name=text]").is_visible()
    unter.locator("input[name=text]").fill("Servus")
    assert unter.locator(".block-summe").inner_text() == "Servus"
    pg.context.close()


def test_einrahmen_steht_in_der_auswahl(seite, verz):  # noqa: F811
    _anlegen(verz, "Test", [{"id": "1", "type": "greeting", "text": "Hallo"}])
    pg = seite("/template?name=Test", breite=1280)
    pg.wait_for_selector(".block-card")
    assert not pg.locator("#einrahmen-btn").is_visible()
    pg.click("#add-block-wrap > button")
    knopf, liste = pg.locator("#add-block-wrap > button").bounding_box(), pg.locator("#block-picker").bounding_box()
    assert 0 <= liste["y"] - (knopf["y"] + knopf["height"]) < 12, "die Auswahl öffnet direkt unter ihrem Knopf"
    pg.click("#einrahmen-btn")
    assert not pg.locator("#block-picker").is_visible()
    assert pg.locator("#block-list > .block-card").count() == 1
    assert "Kasten" in pg.locator("#block-list > .block-card .block-type-badge").first.text_content()
    pg.context.close()


def test_bild_waehlen_und_entfernen(seite, verz):  # noqa: F811
    import base64
    _anlegen(verz, "Test", [{"id": "1", "type": "logo", "url": "", "width": 40}])
    pg = seite("/template?name=Test", breite=1280)
    pg.locator(".auf-pfeil").first.click()
    assert pg.get_by_label("oder Internetadresse des Bildes").is_visible()
    with pg.expect_file_chooser() as wahl:
        pg.get_by_role("button", name="Bild auswählen").click()
    wahl.value.set_files([{"name": "l.png", "mimeType": "image/png", "buffer": base64.b64decode(PIXEL.split(",")[1])}])
    pg.get_by_text("Bild ist in der Signatur enthalten (1 KB).").wait_for()
    assert pg.locator(".block-summe").inner_text() == "Bild enthalten"
    pg.get_by_role("button", name="Bild entfernen").click()
    assert pg.get_by_label("oder Internetadresse des Bildes").is_visible()
    assert pg.locator(".block-summe").inner_text() == "noch kein Bild"
    pg.context.close()


@pytest.mark.parametrize("breite", [393, 1280])
def test_menue_weitere_aktionen(seite, verz, breite):  # noqa: F811
    _anlegen(verz, "Test", [{"id": "1", "type": "greeting", "text": "Hallo"}])
    pg = seite("/template?name=Test", breite=breite)
    menue = pg.locator("#weitere-aktionen")
    eintraege = menue.locator("button")
    assert not eintraege.first.is_visible()
    menue.locator("summary").click()
    assert [t.strip(" …") for t in eintraege.all_inner_texts()] == [
        "Duplizieren", "Umbenennen", "Importieren", "Exportieren", "Löschen"]
    k = pg.locator(".aktionen-liste").bounding_box()
    assert k["x"] >= 0 and k["x"] + k["width"] <= breite
    pg.keyboard.press("Escape")
    assert not eintraege.first.is_visible()
    menue.locator("summary").click()
    pg.click("h1")
    assert not eintraege.first.is_visible()
    menue.locator("summary").click()
    pg.click("#export-knopf")
    assert pg.locator("#export-modal").is_visible() and not eintraege.first.is_visible()
    pg.context.close()


def test_neue_vorlage_beginnt_mit_beispiel(seite, verz):  # noqa: F811
    pg = seite("/template", breite=1280)
    pg.click("text=+ Neue Vorlage")
    muster = pg.locator("#neu-muster")
    assert muster.locator("option").all_inner_texts() == ["Mit Logo", "Kompakt", "Minimal", "Leer"]
    assert muster.input_value() == "Mit_Logo"
    pg.select_option("#neu-kind", "oof")
    assert not muster.is_visible()
    pg.select_option("#neu-kind", "disclaimer")
    assert muster.locator("option").all_inner_texts() == ["Vertraulichkeitshinweis", "Leer"]
    pg.select_option("#neu-kind", "signatur")
    pg.fill("#neu-name", "Büro Wien")
    pg.click("#neu-modal >> text=Anlegen")
    pg.wait_for_url("**/template?name=Buero_Wien")
    pg.wait_for_selector(".block-card")
    assert pg.locator("#block-list > .block-card").count() == 4
    pg.context.close()


# ── Nachrichten: mitgelieferten Text ansehen, dann speichern oder verwerfen ──────────────────────────────────────────
NACHRICHT = "cert_ready"


@pytest.fixture
def eigene_nachricht(verz, tmp_path, monkeypatch):
    import config
    import usermail
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path / "daten"))
    m = usermail.standard_meta(NACHRICHT)
    m["betreff"], m["vorgabe"] = "Mein Betreff", "veraltet"
    m["blocks"] = [{"id": "1", "type": "text", "text": "Mein eigener Text"}]
    m["global"] = {"base_color": "#aa0000"}
    _anlegen(verz, usermail.dateiname(NACHRICHT), m.pop("blocks"), **{k: v for k, v in m.items() if k != "version"})
    return verz / f"{usermail.dateiname(NACHRICHT)}.meta.json"


def _stand(pg):
    return pg.evaluate("""() => ({betreff: document.getElementById('um-betreff').value,
        farbe: document.getElementById('g-base-color').value,
        texte: [...document.querySelectorAll('#block-list textarea')].map(t => t.value).join('|'),
        gesperrt: document.getElementById('save-builder-btn').disabled,
        auswahl: document.getElementById('tpl-selector').selectedOptions[0].textContent.trim()})""")


def _geoeffnet(seite, name=NACHRICHT):  # noqa: F811
    pg = seite(f"/template?name=usermail_{name}")
    pg.wait_for_function("document.getElementById('um-betreff').value !== ''")
    pg.wait_for_function("document.getElementById('save-builder-btn').disabled")
    return pg


def test_mitgelieferter_text_wird_nur_geladen_und_laesst_sich_verwerfen(seite, eigene_nachricht):  # noqa: F811
    import usermail
    datei = eigene_nachricht.read_bytes()
    pg = _geoeffnet(seite)
    assert "mitgelieferter Text neu" in _stand(pg)["auswahl"] and pg.locator("#um-vorgabe-neuer").is_visible()
    pg.fill("#um-betreff", "Mein Betreff, noch offen")
    vorher = _stand(pg)
    pg.click("#um-laden-btn")
    pg.locator("#um-geladen-text", has_text="noch nicht gespeichert").wait_for()
    geladen = _stand(pg)
    assert geladen["betreff"] == usermail.VORLAGEN[NACHRICHT]["betreff"] and not geladen["gesperrt"]
    assert "Mein eigener Text" not in geladen["texte"] and geladen["farbe"] != "#aa0000"
    assert eigene_nachricht.read_bytes() == datei, "laden speichert nichts"
    pg.click("#um-laden-btn")                                   # zweimal geladen: verwerfen führt trotzdem zur eigenen
    pg.wait_for_function("!document.getElementById('um-laden-btn').disabled")
    pg.click("#um-verwerfen-btn")
    assert _stand(pg) == vorher and pg.locator("#um-geladen").is_hidden()
    assert eigene_nachricht.read_bytes() == datei


def test_geladener_text_gilt_nach_dem_speichern(seite, eigene_nachricht):  # noqa: F811
    pg = _geoeffnet(seite)
    pg.click("#um-laden-btn")
    pg.locator("#um-geladen").wait_for()
    pg.click("#save-builder-btn")
    pg.locator("#save-ok").wait_for()
    assert not eigene_nachricht.exists(), "keine Kopie der Vorgabe: spätere Verbesserungen kommen an"
    assert "angepasst" not in _stand(pg)["auswahl"]
    for weg in ("#um-geladen", "#um-abweichend", "#um-vorgabe-neuer"):
        assert pg.locator(weg).is_hidden(), weg
    pg.click("#um-laden-btn")
    pg.locator("#um-geladen-text", has_text="Hier steht schon der mitgelieferte Text.").wait_for()
    assert pg.locator("#um-verwerfen-btn").is_hidden() and _stand(pg)["gesperrt"]


def test_eigene_fassung_behalten_erledigt_den_hinweis(seite, eigene_nachricht):  # noqa: F811
    import usermail
    pg = _geoeffnet(seite)
    pg.click("#um-laden-btn")                                   # erst angesehen, dann für den eigenen entschieden
    pg.locator("#um-geladen").wait_for()
    pg.click("#um-behalten-btn")
    pg.locator("#save-ok").wait_for()
    m = json.loads(eigene_nachricht.read_text(encoding="utf-8"))
    assert m["betreff"] == "Mein Betreff" and [b["text"] for b in m["blocks"]] == ["Mein eigener Text"]
    assert not usermail.vorgabe_neuer(NACHRICHT) and pg.locator("#um-vorgabe-neuer").is_hidden()
    assert _stand(pg)["auswahl"].endswith("(angepasst)")


def test_eigene_fassung_speichern_zeigt_angepasst(seite, verz):  # noqa: F811
    pg = _geoeffnet(seite)
    assert "angepasst" not in _stand(pg)["auswahl"]
    pg.fill("#um-betreff", "Anders")
    pg.click("#save-builder-btn")
    pg.locator("#save-ok").wait_for()
    assert _stand(pg)["auswahl"].endswith("(angepasst)") and pg.locator("#um-abweichend").is_visible()
    assert "(angepasst)" in _geoeffnet(seite).locator("#tpl-selector option:checked").inner_text()


@pytest.mark.parametrize("name", ["cert_renewal", "portal_notification", "portal_otp"])
def test_mitgelieferte_fassung_gleicht_sich_selbst(seite, verz, name):  # noqa: F811
    """Auch mit eigenen Farben, Kästen und Bedingungen: Laden und Speichern legt keine Datei an."""
    pg = _geoeffnet(seite, name)
    pg.fill("#um-betreff", "Anders")
    pg.click("#um-laden-btn")
    pg.locator("#um-geladen").wait_for()
    assert _stand(pg)["gesperrt"], "der geladene Text ist der gespeicherte"
    assert not (verz / f"usermail_{name}.meta.json").exists()
