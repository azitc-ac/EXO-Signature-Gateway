"""Fremde Platzhalter werden genannt; eine benutzte Vorlage lässt sich nur mit Ersatz löschen."""
from pathlib import Path

import pytest

import config
import settings_store
import vorlagen_fremd
from test_ui_browser import browser, seite, server  # noqa: F401


# ── Fremde Platzhalter ───────────────────────────────────────────────────────

@pytest.mark.parametrize("html,erwartet", [
    ("<p>{First name} {Last name}</p>", ["{First name}", "{Last name}"]),
    ("{rt}<b>{Phone}</b>{/rt}", ["{rt}", "{Phone}", "{/rt}"]),
    ("<p>{First <b>name</b>}</p>", ["{First name}"]),
    ("<p>{First&nbsp;name} {Last\n  name}</p>", ["{First name}", "{Last name}"]),
    ("%%DisplayName%%", ["%%DisplayName%%"]),
    ("{{ user.vorname }} {{ firma }}", ["{{ firma }}", "{{ user.vorname }}"]),
])
def test_fremdes_wird_genannt(html, erwartet):
    assert vorlagen_fremd.finden(html)["platzhalter"] == erwartet


@pytest.mark.parametrize("html", [
    "<style>a{color:red} td{x}</style>", "{{ user.givenName }}{% if user.mobilePhone %}{{ user.mobilePhone }}{% endif %}",
    "{% for z in custom_u %}{{ z }}{% endfor %}{% set a = 1 %}{{ a }}", "{{ custom_u.vertreter }}", "100 %% Einsatz, 5 { 6 }",
    "{{ oof.zeitraum }} {{ bearbeiter.displayName }}", '<span title="{&quot;a&quot;:1}">x</span>', "<!-- {First name} -->"])
def test_kein_fehlalarm(html):
    assert vorlagen_fremd.meldung(html) == ""


def test_mitgelieferte_vorlagen_sind_sauber():
    dateien = list((Path(vorlagen_fremd.__file__).parent / "seed_templates").glob("*.html"))
    assert len(dateien) > 5
    assert not {d.name: m for d in dateien if (m := vorlagen_fremd.meldung(d.read_text(encoding="utf-8")))}


def test_totes_bild_und_viele_platzhalter():
    m = vorlagen_fremd.meldung('<img src="cid:a@1"><img src="cid:b@1">' + "".join(f"{{Feld {i}}}" for i in range(20)))
    assert "2 Bilder fehlen" in m and "und 8 weitere" in m


# ── Löschen mit Ersatz ───────────────────────────────────────────────────────

@pytest.fixture
def lager(tmp_path, monkeypatch):
    import signature_engine
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    for n in ("signature", "Wien", "Graz"):
        (tmp_path / f"{n}.html").write_text(f"<p>{n}</p>", encoding="utf-8")
    (tmp_path / "Aktion.html").write_text("<p>B</p>", encoding="utf-8")
    (tmp_path / "Aktion.meta.json").write_text('{"kind": "banner"}', encoding="utf-8")
    for k, w in {"TEMPLATE_POLICIES": {"sig": "Wien", "addin": ["Wien", "Graz"]}, "BANNER_CAMPAIGNS": [],
                 "CUSTOM_POLICIES": [], "MAILBOX_CONFIG": {"max@firma.at": {"sig": True, "template": "Wien"}}}.items():
        monkeypatch.setitem(settings_store._data, k, w)
    signature_engine._reload_env()
    yield tmp_path
    signature_engine._reload_env()


@pytest.fixture
def client(lager):
    from fastapi.testclient import TestClient
    import webui.app as wa
    from webui import deps
    wa.app.dependency_overrides[deps._check_auth] = lambda: "admin"
    with TestClient(wa.app) as c:
        yield c
    wa.app.dependency_overrides.pop(deps._check_auth, None)


def test_benutzte_vorlage_nur_mit_ersatz(client, lager):
    r = client.delete("/api/templates/Wien")
    assert r.status_code == 409 and "Standardrichtlinie" in r.json()["detail"]
    assert (lager / "Wien.html").exists()
    for falsch in ("Aktion", "Wien", "Gibt_es_nicht"):
        assert client.delete("/api/templates/Wien", params={"ersatz": falsch}).status_code == 400, falsch
    assert (lager / "Wien.html").exists() and settings_store.get("TEMPLATE_POLICIES")["sig"] == "Wien"
    ersatz = client.get("/api/templates/Wien/verwendung").json()["ersatz"]
    assert {"default", "Graz"} <= set(ersatz) and not {"Wien", "Aktion"} & set(ersatz)
    assert client.delete("/api/templates/Wien", params={"ersatz": "Graz"}).status_code == 200
    assert not (lager / "Wien.html").exists()
    assert settings_store.get("TEMPLATE_POLICIES")["sig"] == "Graz"
    assert settings_store.get("TEMPLATE_POLICIES")["addin"] == ["Graz"], "keine doppelte Auswahl"
    assert settings_store.get("MAILBOX_CONFIG")["max@firma.at"]["template"] == "Graz"


def test_unbenutzte_ohne_ersatz_und_fehlende_404(client, lager):
    assert client.delete("/api/templates/Aktion").status_code == 200
    assert client.delete("/api/templates/Aktion").status_code == 404


def test_dialog_ersetzt_und_loescht(lager, seite):  # noqa: F811
    (lager / "Wien.html").write_text("<p>{First name}</p>", encoding="utf-8")
    pg = seite("/template?name=Wien", breite=1280)
    assert "{First name}" in pg.inner_text("#fremd-hinweis")
    pg.evaluate("() => { deleteTemplate('Wien'); }")
    pg.wait_for_selector("#loeschen-modal", state="visible")
    assert "Standardrichtlinie" in pg.inner_text("#loeschen-text") and pg.is_disabled("#loeschen-los")
    pg.keyboard.press("Escape")
    assert not pg.is_visible("#loeschen-modal") and (lager / "Wien.html").exists()
    pg.evaluate("() => { deleteTemplate('Wien'); }")
    pg.wait_for_selector("#loeschen-modal", state="visible")
    pg.select_option("#loeschen-ersatz", "Graz")
    pg.click("#loeschen-los")
    pg.wait_for_url("**name=Graz")
    assert not (lager / "Wien.html").exists() and not pg.is_visible("#fremd-hinweis")
    pg.context.close()
