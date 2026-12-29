"""Betriebszustände als Band auf jeder Seite (v1.10.86).

Wartungsmodus, Zustellfehler und ein funktionsunfähiger Bypass-Wächter müssen
auf jeder Seite sichtbar sein, nicht nur auf der Übersicht. Geprüft:
1. die Bänder kommen aus base.html (Jinja-Globals), nicht mehr aus der Übersicht,
2. nur Admins sehen sie — die Ziele liegen unter „Erweitert“,
3. der Wächter-Zustand wird richtig eingeordnet (still / ohne Exchange / gesund),
   und ein aktiver Bypass erscheint nicht doppelt.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import aufgaben
from webui import deps

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"


def _alles_gemeldet(monkeypatch, wartung=None, fehler=0, waechter=None, lern=0, bypass=None, aufgegeben=0,
                    abbruch=None, platz=None):
    g = deps.templates.env.globals
    monkeypatch.setitem(g, "plattenplatz_gemeldet", lambda: platz)
    monkeypatch.setitem(g, "scheduler_abgebrochen", lambda: abbruch or [])
    monkeypatch.setitem(g, "wartung_gemeldet", lambda: wartung)
    monkeypatch.setitem(g, "zustellfehler_stand", lambda: {"wiederholt": fehler, "aufgegeben": aufgegeben})
    monkeypatch.setitem(g, "waechter_gemeldet", lambda: waechter)
    monkeypatch.setitem(g, "lernmodus_rest_min", lambda: lern)
    monkeypatch.setitem(g, "bypass_gemeldet", lambda: bypass)
    monkeypatch.setitem(g, "exo_abgewiesen_gemeldet", lambda: None)


def _seite(monkeypatch, rolle="admin", wartung=None, fehler=0, waechter=None,
           lern=0, bypass=None, angemeldet=True, aufgegeben=0, abbruch=None, platz=None):
    monkeypatch.setattr(aufgaben, "offene", lambda: [])
    _alles_gemeldet(monkeypatch, wartung, fehler, waechter, lern, bypass, aufgegeben, abbruch, platz)
    zustand = SimpleNamespace(user_role=rolle)
    if angemeldet:
        zustand.angemeldet = True
    req = SimpleNamespace(state=zustand, url=SimpleNamespace(path="/"))
    return deps.templates.env.get_template("base.html").render(request=req, active="")


def test_ohne_befund_kein_band(monkeypatch):
    html = _seite(monkeypatch)
    for kennung in ("wartung-banner", "warteschlange-banner", "waechter-banner"):
        assert f'id="{kennung}"' not in html


def test_baender_erscheinen_mit_zahlen_und_ziel(monkeypatch):
    html = _seite(monkeypatch, wartung={"aktiv": True, "zurueck": 3}, fehler=1,
                  waechter={"art": "still", "zuletzt": "noch nie", "fehler": ""})
    assert 'id="wartung-banner"' in html and "3 Mails zurückgehalten" in html
    assert 'id="warteschlange-banner"' in html and "1 Mail noch nicht zugestellt" in html
    assert 'id="waechter-banner"' in html and "meldet sich nicht" in html
    assert 'href="/settings/betrieb#maintenance"' in html and 'href="/log/warteschlange"' in html and 'href="/settings/betrieb#watchdog"' in html


def test_farben_zustellfehler_und_waechter_rot_wartung_gelb(monkeypatch):
    html = _seite(monkeypatch, wartung={"aktiv": True, "zurueck": 0}, fehler=2,
                  waechter={"art": "exo", "zuletzt": "x", "fehler": "403"})

    def stil(kennung):
        i = html.index(f'id="{kennung}"')
        return html[i:html.index(">", i)]
    assert "#fffbeb" in stil("wartung-banner")
    assert "#fef2f2" in stil("warteschlange-banner") and "#fef2f2" in stil("waechter-banner")


def test_waechter_fehlertext_maskiert(monkeypatch):
    html = _seite(monkeypatch, waechter={"art": "exo", "zuletzt": "x", "fehler": "<img src=x>"})
    assert "<img src=x>" not in html and "&lt;img" in html


_ALLE = dict(wartung={"aktiv": True, "zurueck": 1}, fehler=1, lern=5, bypass={"seit": "x"},
             waechter={"art": "still", "zuletzt": "x", "fehler": ""},
             abbruch=[{"name": "owa_signatur", "seit": 0, "grund": "x"}],
             platz={"grund": "prognose", "pct": 40.0, "free_mb": 9000.0,
                    "prognose": {"tage": 9.6, "zuwachs_mb_tag": 950.0},
                    "posten": [{"name": "notbetrieb", "mb": 5000.0, "hebel": "Fenster verkleinern"}]})
_KENNUNGEN = ("wartung-banner", "warteschlange-banner", "waechter-banner",
              "lernmodus-banner", "bypass-banner", "scheduler-abbruch-banner", "plattenplatz-banner")


def test_admin_sieht_alle_baender(monkeypatch):
    html = _seite(monkeypatch, **_ALLE)
    assert all(f'id="{k}"' in html for k in _KENNUNGEN)


@pytest.mark.parametrize("rolle,angemeldet", [("editor", True), ("admin", False)])
def test_nur_angemeldete_admins_sehen_baender(monkeypatch, rolle, angemeldet):
    """Bearbeiter können dort nichts tun. Und ohne Anmeldung steht `user_role`
    trotzdem auf „admin“ (Middleware) — die Anmeldeseite erbt base.html."""
    html = _seite(monkeypatch, rolle=rolle, angemeldet=angemeldet, **_ALLE)
    assert not [k for k in _KENNUNGEN if f'id="{k}"' in html]
    assert "setInterval(betriebsbaenderAuffrischen" not in html


# ── Durch die echte Anwendung: Anmeldeseite und Auffrisch-Endpunkt ───────────

def _client(monkeypatch, rolle=None):
    from starlette.testclient import TestClient
    import sso
    from webui import app as wa
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-baender")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    c = TestClient(wa.app)
    if rolle:
        c.cookies.set(sso.SESSION_COOKIE,
                      sso.create_session_cookie("x@example.org", role=rolle))
    return c


_AUFGABE = {"kennung": "smime-schluessel", "titel": "Geheimer Befund", "befund": "2 Schlüssel roh",
            "zu_tun": "", "link": "/x", "dringend": True, "seit": "", "stempel": "a", "laeuft": False}


def test_anmeldeseite_verraet_nichts(monkeypatch):
    """/auth/login zeigt ohne Anmeldung keine Aufgaben samt Befund."""
    pytest.importorskip("starlette.testclient")
    monkeypatch.setattr(aufgaben, "offene", lambda: [_AUFGABE])
    _alles_gemeldet(monkeypatch, **{k: v for k, v in _ALLE.items()})
    html = _client(monkeypatch).get("/auth/login").text
    assert "Anmelden" in html                                # die richtige Seite
    assert "Geheimer Befund" not in html and 'id="aufgaben-btn"' not in html
    assert not [k for k in _KENNUNGEN if f'id="{k}"' in html]


def test_auffrischen_nur_fuer_admins(monkeypatch):
    pytest.importorskip("starlette.testclient")
    import sso
    _alles_gemeldet(monkeypatch, **_ALLE)
    assert _client(monkeypatch).get("/api/betriebsbaender").status_code == 401
    assert _client(monkeypatch, sso.ROLE_EDITOR).get("/api/betriebsbaender").status_code == 403
    d = _client(monkeypatch, sso.ROLE_ADMIN).get("/api/betriebsbaender").json()
    assert d["ok"] and all(f'id="{k}"' in d["html"] for k in _KENNUNGEN)


def test_uebersicht_hat_keinen_eigenen_weg_mehr():
    """Die Bänder kommen nur aus base.html — kein zweiter Weg über die Übersicht."""
    s = (VORLAGEN / "dashboard.html").read_text("utf-8")
    for alt in ("maintenance-banner", "delivery-failed-banner", "watchdog-dash-banner",
                "fairuse-banner", "password_change_needed", "tls_warnung"):
        assert alt not in s, alt
    assert "fairuse-banner" not in (VORLAGEN / "mailboxes.html").read_text("utf-8")


# ── Einordnung des Wächters ──────────────────────────────────────────────────

def _iso(min_her):
    return (datetime.now(timezone.utc) - timedelta(minutes=min_her)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def waechter(monkeypatch):
    import settings_store
    import waechter_register
    import waechter_state
    zustand = {"an": True, "liste": [], "bypass": None}
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: zustand["an"] if k == "WATCHDOG_ENABLED" else d)
    monkeypatch.setattr(waechter_register, "liste", lambda: zustand["liste"])
    monkeypatch.setattr(waechter_state, "lesen", lambda: {})
    monkeypatch.setattr(deps, "_bypass_gemeldet", lambda: zustand["bypass"])
    return zustand


def test_waechter_frisch_gesehen_ist_gesund(waechter):
    waechter["liste"] = [{"last_seen": _iso(3)}]
    assert deps._waechter_gemeldet() is None


def test_waechter_verstummt(waechter):
    waechter["liste"] = [{"last_seen": _iso(deps.WAECHTER_STILL_MIN + 5)}]
    assert deps._waechter_gemeldet()["art"] == "still"


def test_ohne_waechter_heisst_es_auch_so(waechter):
    waechter["liste"] = []
    assert deps._waechter_gemeldet()["art"] == "keiner"


def test_waechter_nie_gesehen(waechter):
    waechter["liste"] = [{"last_seen": ""}]
    assert deps._waechter_gemeldet() == {"art": "still", "zuletzt": "noch nie", "fehler": ""}


def test_waechter_ohne_exchange(waechter):
    waechter["liste"] = [{"last_seen": _iso(1), "exo_error": "403 Transport Rules"}]
    assert deps._waechter_gemeldet()["art"] == "exo"


def test_aktiver_bypass_nicht_doppelt(waechter):
    waechter["liste"] = [{"last_seen": _iso(60)}]
    waechter["bypass"] = {"seit": "x"}
    assert deps._waechter_gemeldet() is None


def test_waechter_nicht_eingerichtet(waechter):
    waechter["an"] = False
    assert deps._waechter_gemeldet() is None


def test_wartung_zaehlt_zustellfehler_nicht_mit(monkeypatch):
    import held_mails
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: k == "MAINTENANCE_MODE" or d)
    # Zustellfehler und Rückläufe (v1.12.12) gehören nicht zur Wartung — „alle
    # minus delivery_failed“ hätte die Rückläufe als zurückgehalten gezählt.
    je_grund = {"maintenance": 5, "delivery_failed": 2, "ruecklauf": 3}
    monkeypatch.setattr(held_mails, "count",
                        lambda reason=None: sum(je_grund.values()) if reason is None
                        else je_grund.get(reason, 0))
    assert deps._wartung_gemeldet() == {"aktiv": True, "zurueck": 5}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: d)
    assert deps._wartung_gemeldet() == {"aktiv": False, "zurueck": 5}, "ausgeschaltet, aber es liegt noch Post"
    je_grund["maintenance"] = 0
    assert deps._wartung_gemeldet() is None


def test_nach_der_wartung_erinnert_das_band_an_liegende_mails(monkeypatch):
    html = _seite(monkeypatch, wartung={"aktiv": False, "zurueck": 1})
    text = " ".join(html[html.index('id="wartung-banner"'):][:900].split())
    assert "Noch nicht zugestellt" in text and "1 Mail liegt noch aus dem Wartungsmodus" in text and "/log/warteschlange" in text
    assert "Wartungsmodus aktiv" not in text



def test_band_bei_abgewiesener_eigener_exchange_post(monkeypatch):
    """Eigene Exchange-Post an Port 25 abgewiesen (exo_erkennung) — rotes Band
    mit Anzahl, Adresse und Ziel; ohne Befund kein Band."""
    assert 'id="exo-abgewiesen-banner"' not in _seite(monkeypatch)
    html = _seite(monkeypatch)
    monkeypatch.setitem(deps.templates.env.globals, "exo_abgewiesen_gemeldet",
                        lambda: {"anzahl": 3, "ip": "10.99.0.1", "zuletzt": "x"})
    req = SimpleNamespace(state=SimpleNamespace(user_role="admin", angemeldet=True),
                          url=SimpleNamespace(path="/"))
    html = deps.templates.env.get_template("base.html").render(request=req, active="")
    assert 'id="exo-abgewiesen-banner"' in html
    assert "3 Mails in den letzten" in html and "10.99.0.1" in html
    assert 'href="/settings/routing#quell-ip"' in html


def test_notfall_ausgerufen_als_band_nur_fuer_admins(monkeypatch):
    """Eine liegengebliebene Ausrufung lenkt den ganzen Mailfluss um — Band auf
    jeder Seite, mit der Zahl der noch nicht zurückgespielten Mails."""
    monkeypatch.setitem(deps.templates.env.globals, "notfall_gemeldet", lambda: {"lokal_offen": 4})
    html = _seite(monkeypatch)
    assert 'id="notfall-banner"' in html and "4 Mails im Notbetrieb angenommen" in html
    assert 'href="/notbetrieb"' in html
    assert 'id="notfall-banner"' not in _seite(monkeypatch, rolle="editor")
    monkeypatch.setitem(deps.templates.env.globals, "notfall_gemeldet", lambda: None)
    assert 'id="notfall-banner"' not in _seite(monkeypatch)


def test_aufgegebene_zustellfehler_versprechen_keine_wiederholung(monkeypatch):
    """Sind alle Mails nach Ablauf der Frist aufgegeben, darf das Banner nicht
    „werden automatisch erneut zugestellt“ versprechen."""
    html = _seite(monkeypatch, fehler=0, aufgegeben=11)
    band = html[html.index('id="warteschlange-banner"'):]
    band = band[:band.index("</div>")]
    assert "automatisch" not in band
    assert "11 Mails warten" in band and "11 nach 2 Tagen aufgegeben" in band
    html = _seite(monkeypatch, fehler=2, aufgegeben=1)
    band = html[html.index('id="warteschlange-banner"'):]
    band = band[:band.index("</div>")]
    assert "2 weitere werden automatisch erneut zugestellt" in band
    assert "1 Mail wartet" in band and "1 nach 2 Tagen aufgegeben" in band


def test_platzband_nennt_prognose_posten_und_hebel(monkeypatch):
    html = _seite(monkeypatch, platz={"grund": "prognose", "pct": 40.0, "free_mb": 9000.0,
                                      "prognose": {"tage": 9.6, "zuwachs_mb_tag": 950.0},
                                      "posten": [{"name": "notbetrieb", "mb": 5000.0, "hebel": "Fenster verkleinern"}]})
    assert 'id="plattenplatz-banner"' in html
    assert "reicht nur noch etwa 10 Tage" in html and "950 MB je Tag" in html
    assert "notbetrieb" in html and "Fenster verkleinern" in html and "Platte vergrößern" in html
    html = _seite(monkeypatch, platz={"grund": "belegung", "pct": 93.4, "free_mb": 100.0, "prognose": None, "posten": []})
    assert "zu 93 % belegt" in html and "reicht nur noch" not in html
