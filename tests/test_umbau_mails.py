"""Protokolle → Mails (Suche im Mailprotokoll), Meldungen, Update-Aufgabe und Anmeldeseite — ohne Browser."""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import aufgaben
import mail_audit
import settings_store
import update_stand
from webui import deps

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
JETZT = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=5)


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "mail_audit.db")
    mail_audit.init_db()
    return tmp_path


def _mail(vor_min, an="kunde@beispiel.example", betreff="Angebot", aktion="signed", von="max.mustermann@firma.at"):
    ts = (JETZT - timedelta(minutes=vor_min)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with mail_audit._conn() as c:
        c.execute("INSERT INTO mail_log (ts, sender, recipients, subject, action) VALUES (?,?,?,?,?)",
                  (ts, von, json.dumps([an], ensure_ascii=False), betreff, aktion))


def _betreffe(**kw):
    return [e["subject"] for e in mail_audit.suchen(**kw)["events"]]


# ── Suche ────────────────────────────────────────────────────────────────────

def test_suche_findet_absender_empfaenger_und_betreff(db):
    _mail(1, betreff="A", an="erika.muster@beispiel.example")
    _mail(2, betreff="Rechnung B")
    _mail(3, betreff="C", von="buchhaltung@firma.at")
    assert _betreffe(text="ERIKA.muster") == ["A"]
    assert _betreffe(text="rechnung") == ["Rechnung B"]
    assert _betreffe(text="buchhaltung@") == ["C"]
    assert _betreffe(text="buchhaltung rechnung") == []          # jedes Wort muss vorkommen
    assert _betreffe(text="max rechnung") == ["Rechnung B"]


def test_suche_mit_umlaut_und_platzhalterzeichen(db):
    _mail(1, betreff="ÜBERGABE Büro")
    _mail(2, betreff="100% Rabatt")
    _mail(3, betreff="a_b\\c")
    _mail(4, betreff="1000 Rabatt axb")
    assert _betreffe(text="übergabe") == ["ÜBERGABE Büro"]
    assert _betreffe(text="100%") == ["100% Rabatt"]
    assert _betreffe(text="a_b\\") == ["a_b\\c"]
    assert _betreffe(text="' OR 1=1 --") == []


def test_seiten_lueckenlos_auch_bei_gleichem_zeitpunkt(db):
    for i in range(25):
        _mail(10 if i < 15 else 3000, betreff=str(i))           # 15 Mails in derselben Sekunde, 10 Tage zuvor
    gesehen, marke = [], ""
    for _ in range(10):
        d = mail_audit.suchen(limit=4, vor=marke)
        gesehen += [e["subject"] for e in d["events"]]
        marke = d["weiter"]
        if not marke:
            break
    assert sorted(gesehen, key=int) == [str(i) for i in range(25)] and len(gesehen) == 25
    assert mail_audit.suchen(limit=25)["weiter"] == ""          # genau voll: keine leere Folgeseite


def test_abgelaufene_zeit_nennt_den_stand_und_laesst_sich_fortsetzen(db):
    _mail(1, betreff="neu")
    _mail(60 * 24 * 5, betreff="gesucht")
    d = mail_audit.suchen(text="gesucht", budget_s=-1)
    assert d["events"] == [] and d["durchsucht_ab"] and d["weiter"]
    for _ in range(10):
        d = mail_audit.suchen(text="gesucht", budget_s=-1, vor=d["weiter"])
        if d["events"]:
            break
    assert [e["subject"] for e in d["events"]] == ["gesucht"]


def test_zeitraum_und_ergebnis_filtern(db):
    _mail(1, betreff="a", aktion="signed")
    _mail(2, betreff="b", aktion="smime_signiert_verschluesselt")
    _mail(60 * 24 * 4, betreff="alt", aktion="smime_encrypted")
    assert _betreffe(action="@smime_verschluesselt") == ["b", "alt"]
    ab = (JETZT.astimezone(settings_store.anzeige_zone()) - timedelta(days=1)).strftime("%Y-%m-%d")
    assert _betreffe(action="@smime_verschluesselt", date_from=ab) == ["b"]


def test_abfrage_nach_ergebnis_nutzt_den_zusammengesetzten_index(db):
    """Mit einem Index nur auf action läse jede Tagesscheibe alle Zeilen der häufigsten Aktion."""
    with mail_audit._conn() as c:
        c.execute("CREATE INDEX idx_action ON mail_log(action)")            # Stand älterer Installationen
    mail_audit.init_db()
    with mail_audit._conn() as c:
        namen = {r[1] for r in c.execute("PRAGMA index_list(mail_log)")}
        plan = " ".join(r[3] for r in c.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM mail_log WHERE ts >= ? AND ts < ? AND action = ? "
            "ORDER BY ts DESC, id DESC LIMIT 9", ("a", "b", "signed")))
    assert "idx_action" not in namen
    assert "idx_action_ts (action=? AND ts>? AND ts<?)" in plan and "TEMP B-TREE" not in plan, plan


def _client(monkeypatch, rolle=None):
    from starlette.testclient import TestClient

    import sso
    from webui import app as wa
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-mails")
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    c = TestClient(wa.app)
    if rolle:
        c.cookies.set(sso.SESSION_COOKIE, sso.create_session_cookie("x@example.org", role=rolle))
    return c


def test_mails_nur_fuer_die_verwaltung(db, monkeypatch):
    import sso
    _mail(1)
    assert _client(monkeypatch).get("/api/audit/suche").status_code == 401
    assert _client(monkeypatch, sso.ROLE_EDITOR).get("/api/audit/suche").status_code == 403
    assert _client(monkeypatch, sso.ROLE_EDITOR).get("/mails").status_code == 403
    c = _client(monkeypatch, sso.ROLE_ADMIN)
    d = c.get("/api/audit/suche").json()
    assert d["gesamt"] == 1 and d["events"][0]["recipients"] == ["kunde@beispiel.example"]
    assert c.get("/api/audit/suche?q=kunde").json()["gesamt"] is None
    assert c.get("/api/audit/suche?tag=unsinn-xx").status_code == 400
    assert c.get("/api/audit/suche?vor=kaputt").status_code == 200


# ── Reiter ───────────────────────────────────────────────────────────────────

def test_protokolle_haben_eine_gemeinsame_reiterleiste():
    nav = (VORLAGEN / "_nav_protokolle.html").read_text("utf-8")
    adressen = re.findall(r'^  \("\w+", "([^"]+)"', nav, re.M)
    assert adressen == ["/mails", "/log/warteschlange", "/log/aenderungen", "/log", "/log/dmarc"]
    for datei, aktiv in (("mails.html", "mails"), ("log.html", "technik"), ("warteschlange.html", "warteschlange"), ("dmarc.html", "dmarc")):
        t = (VORLAGEN / datei).read_text("utf-8")
        assert '{% include "_nav_protokolle.html" %}' in t and f"nav_aktiv = '{aktiv}'" in t, datei


# ── Bezeichnungen ────────────────────────────────────────────────────────────

def test_ergebnisse_sind_ausgeschrieben():
    base = (VORLAGEN / "base.html").read_text("utf-8")
    block = base[base.index("const AKTIONEN = {"):base.index("const AKTIONEN_FEHLER")]
    namen = re.findall(r":\s*\['([^']*)'", block)
    assert len(namen) > 20
    schlecht = [n for n in namen if re.search(r"\b(enc|dec|sign|Verschl|Entschl|Weiterl|fehlgeschl)\.", n)
                or n in ("Fallback", "Auto-Submit")]
    assert not schlecht, schlecht


# ── Bänder ───────────────────────────────────────────────────────────────────

def test_warteschlange_ist_ein_band(monkeypatch):
    g = deps.templates.env.globals
    monkeypatch.setitem(g, "zustellfehler_stand", lambda: {"wiederholt": 0, "aufgegeben": 2})
    monkeypatch.setitem(g, "ruecklauf_anzahl", lambda: 1)
    monkeypatch.setitem(g, "bilanz_gemeldet", lambda: {"voll": 900, "voll_max": 1000, "unklar": 1, "schleife": 0,
                                                       "luecke": 1, "doppelt": 0})
    req = SimpleNamespace(state=SimpleNamespace(user_role="admin", angemeldet=True), url=SimpleNamespace(path="/"))
    html = deps.templates.env.get_template("_betriebsbaender.html").render(request=req)
    assert html.count('href="/log/warteschlange"') == 1
    assert "5 Mails warten auf dich" in html
    for teil in ("2 nach 2 Tagen aufgegeben", "1 von Exchange zurückgekommen", "1 mit unklarem Zustellstatus",
                 "1 mit einem Empfänger ohne Ergebnis", "900 von 1000"):
        assert teil in html, teil
    assert "Schleife" not in re.sub(r"<!--.*?-->", "", html)


# ── Update-Aufgabe ───────────────────────────────────────────────────────────

@pytest.fixture
def stand(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(config, "VERSION", "1.2.3")
    werte = {"UPDATE_CHANNEL": "release", "TENANT_ID": "t", "CLIENT_ID": "c"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    monkeypatch.setattr(aufgaben, "AUFGABEN", ())
    aufgaben.vergessen()
    yield werte
    aufgaben.vergessen()


def _offen():
    aufgaben.vergessen()
    return [a["titel"] for a in aufgaben.offene()]


def test_update_erscheint_als_normale_aufgabe_bis_es_eingespielt_ist(stand, monkeypatch):
    import config
    assert _offen() == []
    update_stand.merken({"ok": True, "channel": "release", "latest": "1.3.0"})
    assert _offen() == ["Update auf v1.3.0 verfügbar"]
    a = aufgaben.offene()[0]
    assert not a["dringend"] and not a["banner"] and a["link"] == "/settings/betrieb#update"
    update_stand.merken({"ok": False, "error": "kein Netz"})     # gescheitert: Bekanntes bleibt
    assert _offen() == ["Update auf v1.3.0 verfügbar"]
    stand["UPDATE_CHANNEL"] = "nightly"                          # anderer Kanal: das Ergebnis gilt nicht mehr
    assert _offen() == []
    stand["UPDATE_CHANNEL"] = "release"
    monkeypatch.setattr(config, "VERSION", "1.3.0")
    assert _offen() == []


def test_taegliche_pruefung_nur_mit_einstellung_und_hoechstens_einmal_am_tag(stand, monkeypatch):
    import updater
    rufe = []

    def pruefen(kanal, version):
        rufe.append(kanal)
        return {"ok": False, "error": "kein Netz"}               # auch ein Fehlschlag zählt als Versuch
    monkeypatch.setattr(updater, "check_update", pruefen)
    for wert in (None, False, "false", ""):
        stand["UPDATE_PRUEFUNG"] = wert
        assert update_stand.taeglich_pruefen() is False
    assert rufe == [], "ohne die Einstellung darf nichts nach außen gehen"
    stand["UPDATE_PRUEFUNG"] = True
    assert update_stand.taeglich_pruefen() is True and update_stand.taeglich_pruefen() is False
    assert rufe == ["release"]
    d = update_stand._lesen()
    update_stand.secure_io.write_secret_json(update_stand._datei(), {**d, "geprueft": d["geprueft"] - update_stand.TAKT_S})
    assert update_stand.taeglich_pruefen() is True


def test_abfrage_verraet_nichts_ueber_die_installation(stand, monkeypatch):
    import updater
    urls = []

    def holen(url, **kw):
        urls.append(url)
        return json.dumps({"tag_name": "v1.2.3"})
    monkeypatch.setattr(updater._updater, "_get", holen)
    updater.check_update("release", "1.2.3")
    assert urls and all("?" not in u and "1.2.3" not in u for u in urls), urls
    assert not re.search(r"\d+\.\d+", updater._updater.user_agent)


# ── Anmeldeseite ─────────────────────────────────────────────────────────────

def test_anmeldeseite_ohne_menue_und_mit_blauem_kennwortknopf(monkeypatch):
    import sso
    monkeypatch.setattr(sso, "sso_configured", lambda: False)
    html = _client(monkeypatch).get("/auth/login").text
    assert 'href="/template"' not in html and "Keine Bootstrap-App" not in html
    for kennung in ("nav-toggle", "nav-online", "user-badge"):
        assert re.search(rf'id="{kennung}" hidden', html), kennung
    assert "Mitarbeiter können sich hier noch nicht" in html and "Kennwort aus der Installation" in html
    assert re.search(r'class="btn primary"[^>]*onclick="localLogin\(\)"', html)
    assert "btn-ms-login\"" not in html


def test_eingefuegte_anmeldeadresse_gibt_es_nicht_mehr(monkeypatch):
    c = _client(monkeypatch)
    assert "sso-paste" not in c.get("/auth/login").text
    assert c.post("/api/auth/sso-paste", json={"url": "x"}, headers={"Origin": "http://testserver"}).status_code in (404, 405)
