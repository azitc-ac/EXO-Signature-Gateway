"""Einstellungen → Signatur: Ordnung der Karten, Variablentabelle, Schutzfunktionen."""
import re
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))
sys.path.insert(0, str(WURZEL / "tests"))

pytest.importorskip("starlette.testclient", reason="httpx wird für TestClient benötigt")
import settings_store  # noqa: E402
import template_builder  # noqa: E402
from test_seiten import client  # noqa: E402,F401  (Fixture)

VORLAGE = (WURZEL / "app/webui/templates/settings_signature.html").read_text(encoding="utf-8")


def _seite(client, monkeypatch, **werte):  # noqa: F811
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: werte[k] if k in werte else echt(k, *a))
    sicht = settings_store.public_view
    monkeypatch.setattr(settings_store, "public_view", lambda: {**sicht(), **werte})
    r = client.get("/settings/signature")
    assert r.status_code == 200
    return r.text


# ── Kopfzeile gegen Mailschleifen: anzeigen, nicht ändern ────────────────────

def test_abweichende_kopfzeile_gilt_weiter_und_ist_sichtbar(client, monkeypatch):  # noqa: F811
    import loop_detector
    html = _seite(client, monkeypatch, LOOP_HEADER="X-Firma-Sig")
    assert loop_detector.header_name() == "X-Firma-Sig"
    assert '<code id="loop-header">X-Firma-Sig</code>' in html
    assert 'id="loop-header-abweichend"' in html


def test_standard_kopfzeile_ohne_hinweis(client, monkeypatch):  # noqa: F811
    html = _seite(client, monkeypatch, LOOP_HEADER="X-Sig-Applied")
    assert '<code id="loop-header">X-Sig-Applied</code>' in html
    assert 'id="loop-header-abweichend"' not in html


def test_seite_speichert_die_kopfzeile_nicht():
    """Schickte die Seite einen Wert mit, setzte jedes Speichern einen eigenen Namen zurück."""
    assert not re.search(r"\bLOOP_HEADER\s*:", VORLAGE)
    assert not re.search(r"<input[^>]*id=\"loop-header\"", VORLAGE)


@pytest.mark.parametrize("name,feld", [("SKIP_DUPLICATE_SIG", "skip-duplicate-sig"),
                                       ("SKIP_SIG_IN_THREAD", "skip-sig-in-thread")])
def test_schutzschalter_zeigen_den_geltenden_wert(client, monkeypatch, name, feld):  # noqa: F811
    for wert in (True, False):
        with monkeypatch.context() as m:
            html = _seite(client, m, **{name: wert})
        haken = re.search(rf'<input[^>]*id="{feld}"[^>]*>', html).group(0)
        assert (" checked" in haken) is wert


# ── Interne Mails ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("schalter,ohne_addin,sichtbar", [
    (False, False, False), (True, False, True), (False, True, True)])
def test_interne_auswahl_nur_wo_sie_wirkt(client, monkeypatch, schalter, ohne_addin, sichtbar):  # noqa: F811
    """Banner/Disclaimer intern wirken, sobald das Gateway interne Post signiert —
    auch allein über die Quelle „Gateway“ der internen Signatur (policies.gateway_signiert_intern)."""
    html = _seite(client, monkeypatch, SIGN_INTERNAL_ONLY_MAIL=schalter, BAUSTEIN_INTERN_GATEWAY=ohne_addin)
    zeile = re.search(r'<div[^>]*id="intern-behaelt-zeile"[^>]*>', html).group(0)
    assert (" hidden" not in zeile) is sichtbar


# ── Variablen ────────────────────────────────────────────────────────────────

def test_jede_variable_steht_genau_einmal_mit_deutschem_namen(client):  # noqa: F811
    html = client.get("/settings/signature").text
    tabelle = html[html.index('class="kv-table var-tabelle"'):]
    tabelle = tabelle[:tabelle.index("</table>")]
    zeilen = re.findall(r"<tr><td>([^<]+)</td><td><code>user\.(\w+)</code></td></tr>", tabelle)
    assert [f for _n, f in zeilen] == list(template_builder.USER_FELDER)
    assert not [(n, f) for n, f in zeilen if n == f], "Feld ohne deutsche Bezeichnung"


def test_eigene_variable_nennt_nur_die_zwei_heutigen_schreibweisen():
    fn = VORLAGE[VORLAGE.index("function _cvNamenZeigen"):]
    fn = fn[:fn.index("\n}")]
    assert "custom_u." in fn and "custom_b." in fn
    assert "user.custom." not in fn and "<code>custom." not in fn


@pytest.mark.parametrize("anker", ["overrides", "eigene-variablen", "variablen-uebersicht",
                                   "festschreiben", "loop-kennung"])
def test_bisherige_sprungziele_gibt_es_weiter(anker):
    assert VORLAGE.count(f'id="{anker}"') == 1


def test_felder_heissen_wie_im_editor():
    from webui.routen.settings import VARIABLEN_NAME
    editor = (WURZEL / "app/webui/templates/template_editor.html").read_text(encoding="utf-8")
    block = editor[editor.index("const FELD_TEXT = "):]
    assert dict(re.findall(r"\['(\w+)', '([^']+)'\]", block[:block.index("]);")])) == VARIABLEN_NAME
