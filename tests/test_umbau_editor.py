"""Vorlagen-Editor: neue Vorlage aus einem mitgelieferten Beispiel, „Benutzt von“, deutsche Feldnamen."""
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "app"))

import config  # noqa: E402
import settings_store  # noqa: E402
import signature_engine  # noqa: E402
import template_builder  # noqa: E402
import template_seed  # noqa: E402
from webui.routen import vorlagen  # noqa: E402

EDITOR = WURZEL / "app/webui/templates/template_editor.html"
SEED = Path(template_seed.SEED_DIR)


@pytest.fixture
def klient(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from webui import deps
    from webui.app import app
    (tmp_path / "v").mkdir()
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path / "v"))
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    (tmp_path / "v" / "signature.html").write_text("<p>Standard</p>", encoding="utf-8")
    signature_engine._reload_env()
    app.dependency_overrides[deps._check_auth] = lambda: "admin"
    try:
        yield TestClient(app), tmp_path / "v"
    finally:
        app.dependency_overrides.pop(deps._check_auth, None)
        signature_engine._reload_env()


# ── Beginnen mit ─────────────────────────────────────────────────────────────

def test_jedes_mitgelieferte_beispiel_steht_zur_wahl_und_hat_bausteine():
    angeboten = {n: art for art, liste in vorlagen.MUSTER.items() for n, _ in liste}
    assert set(angeboten) == {p.stem for p in SEED.glob("*.html")} - {"signature"}
    for name, art in angeboten.items():
        meta = json.loads((SEED / f"{name}.meta.json").read_text(encoding="utf-8"))
        assert meta["blocks"] and meta.get("kind", "signatur") == art, name


@pytest.mark.parametrize("art,muster", [(a, m) for a, liste in vorlagen.MUSTER.items() for m, _ in liste])
def test_neue_vorlage_aus_beispiel(klient, art, muster):
    c, verz = klient
    # Die Vorlage gleichen Namens ist geändert — begonnen wird trotzdem mit dem Beispiel.
    (verz / f"{muster}.html").write_text("<p>GEAENDERT</p>", encoding="utf-8")
    r = c.post("/api/templates/Neue/create", json={"kind": art, "muster": muster})
    assert r.status_code == 200, r.text
    meta = json.loads((verz / "Neue.meta.json").read_text(encoding="utf-8"))
    assert meta["kind"] == art
    assert meta["blocks"] == json.loads((SEED / f"{muster}.meta.json").read_text(encoding="utf-8"))["blocks"]
    assert (verz / "Neue.html").read_text(encoding="utf-8") == template_builder.render_html(meta)
    assert signature_engine.hat_bausteine("Neue") and not signature_engine.quelltext_neuer("Neue")
    assert not signature_engine.textfassung_eigen("Neue")


@pytest.mark.parametrize("art,muster", [("banner", "Kompakt"), ("signatur", "../../settings"), ("oof", "Minimal"),
                                        ("signatur", "signature")])
def test_unpassendes_beispiel_legt_nichts_an(klient, art, muster):
    c, verz = klient
    vorher = sorted(p.name for p in verz.iterdir())
    assert c.post("/api/templates/Neue/create", json={"kind": art, "muster": muster}).status_code == 400
    assert sorted(p.name for p in verz.iterdir()) == vorher


def test_leer_beginnt_ohne_bausteine(klient):
    c, verz = klient
    assert c.post("/api/templates/Neue/create", json={"kind": "signatur", "muster": ""}).status_code == 200
    assert (verz / "Neue.html").read_text(encoding="utf-8") == ""
    assert json.loads((verz / "Neue.meta.json").read_text(encoding="utf-8"))["blocks"] == []


# ── Benutzt von ──────────────────────────────────────────────────────────────

@pytest.fixture
def werte(monkeypatch):
    def setzen(**neu):
        alle = {"MAILBOX_CONFIG": {}, "TEMPLATE_POLICIES": {}, "CUSTOM_POLICIES": [], "INTERNAL_GROUPS": {},
                "DYNAMIC_GROUPS": {}, "BANNER_CAMPAIGNS": [], **neu}
        monkeypatch.setattr(settings_store, "get", lambda k: alle.get(k, settings_store.DEFAULTS.get(k)))
    return setzen


def _regel(gruppe, **slots):
    return {"condition_type": "group", "group_name": gruppe, "vorlagen": slots}


def test_benutzt_von_zaehlt_fuer_wen_die_vorlage_gilt(werte):
    werte(TEMPLATE_POLICIES={"sig": "A"}, INTERNAL_GROUPS={"Vertrieb": ["c@firma.at", "d@firma.at"]},
          CUSTOM_POLICIES=[_regel("Vertrieb", sig="B")],
          MAILBOX_CONFIG={"a@firma.at": {"sig": True}, "b@firma.at": {"sig": True, "template": "B"},
                          "c@firma.at": {"sig": True}, "d@firma.at": {"sig": True, "template": "C"},
                          "e@firma.at": {"smime": True}, "f@firma.at": {"smime": True, "template": "C"}})
    assert vorlagen._verwendung("A") == ["Standardrichtlinie", "1 Postfach"]
    assert vorlagen._verwendung("B") == ["Richtlinie „Vertrieb“", "3 Postfächer"]
    assert vorlagen._verwendung("C") == ["2 Postfächer (gewählt, gilt dort gerade nicht)"]
    assert vorlagen._verwendung("frei") == []


def test_benutzt_von_standardvorlage_ohne_eintrag_in_der_richtlinie(werte):
    werte(MAILBOX_CONFIG={"a@firma.at": {"sig": True}})
    assert vorlagen._verwendung("default") == ["Standardrichtlinie", "1 Postfach"]


def test_benutzt_von_addin_auswahl_und_viele_richtlinien(werte):
    werte(MAILBOX_CONFIG={"a@firma.at": {"sig": True, "addin_templates": ["A"]}, "b@firma.at": {"sig": True}},
          CUSTOM_POLICIES=[_regel(f"G{i}", banner="B") for i in range(4)])
    assert vorlagen._verwendung("A") == ["1 Postfach (im Add-in wählbar)"]
    assert vorlagen._verwendung("B") == ["4 Gruppen-Richtlinien"]


def test_benutzt_von_stimmt_mit_der_aufloesung_ueberein(werte):
    """Dieselbe Zahl wie `policies.aufloesen` je Postfach — auch für einen Eintrag mit Kennung statt Adresse."""
    import policies
    mc = {f"p{i}@firma.at": {"sig": i % 4 != 0, **({"template": "A"} if i % 3 == 0 else {}),
                             **({"min_template": ""} if i % 5 == 0 else {})} for i in range(60)}
    mc["0f3c"] = {"sig": True, "primary": "alt@firma.at"}
    werte(MAILBOX_CONFIG=mc, TEMPLATE_POLICIES={"sig": "B", "min": "A"},
          INTERNAL_GROUPS={"G": [f"p{i}@firma.at" for i in range(0, 60, 7)] + ["0f3c"]},
          CUSTOM_POLICIES=[_regel("G", sig="A", min="")])
    soll = sum(1 for k, c in mc.items() if c["sig"]
               and "A" in policies.aufloesen(k if "@" in k else c["primary"], mc).values())
    assert f"{soll} Postfächer" in vorlagen._verwendung("A")


def test_benutzt_von_bei_5000_postfaechern_schnell(werte):
    mc = {f"p{i}@firma.at": {"sig": True} for i in range(5000)}
    werte(MAILBOX_CONFIG=mc, INTERNAL_GROUPS={f"G{g}": list(mc)[g::20] for g in range(20)},
          CUSTOM_POLICIES=[_regel(f"G{g}", sig="A") for g in range(20)])
    ab = time.perf_counter()
    assert vorlagen._verwendung("A") == ["20 Gruppen-Richtlinien", "5.000 Postfächer"]
    assert time.perf_counter() - ab < 1.5, "je Postfach einzeln aufgelöst (n²)?"


def test_kopf_nennt_die_verwendung(klient, werte):
    c, verz = klient
    (verz / "Frei.html").write_text("<p>x</p>", encoding="utf-8")
    werte(MAILBOX_CONFIG={"a@firma.at": {"sig": True}})
    def zeile(name):
        t = re.search(r'id="benutzt-von"[^>]*>(.*?)</p>', c.get(f"/template?name={name}").text, re.S)
        return t and " ".join(re.sub(r"<[^>]+>", "", t.group(1)).split())
    assert zeile("default").startswith("Benutzt von: Standardrichtlinie, 1 Postfach")
    assert zeile("Frei").startswith("Noch nicht im Einsatz.")
    assert zeile("usermail_portal_notification") is None


# ── Feldnamen ────────────────────────────────────────────────────────────────

@pytest.mark.skipif(not shutil.which("node"), reason="node fehlt")
def test_feldnamen_deutsch_und_vollstaendig():
    t = EDITOR.read_text(encoding="utf-8")
    a = t.index("const FELD_TEXT = ")
    felder = re.search(r"const USER_FIELDS = \[.*?\];", t, re.S).group(0)
    js = t[a:t.index("// Wann der Baustein erscheint", a)] + felder + """
      console.log(JSON.stringify([USER_FIELDS.filter(f => varLabel(f) === f),
        ['jobTitle', 'bearbeiter.jobTitle', 'custom_u.team', 'custom.team', 'custom_b.team', 'fax'].map(f => varLabel(f)),
        varLabel('', 'phone')]));"""
    aus = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert aus.returncode == 0, aus.stderr
    assert json.loads(aus.stdout) == [[], [
        "Position", "Position (wer schreibt)", "team (eigene Variable)", "team (eigene Variable)",
        "team (eigene Variable, wer schreibt)", "fax"], "Telefon"]
