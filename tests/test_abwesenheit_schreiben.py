"""Abwesenheits-Poll: Schreiben nur bei Änderung, ohne fremde Änderungen zu überschreiben; Kalender gebündelt.

Mengengerüst (N = Postfächer): Der Zustand (_OOO_STATE) hält je Postfach die zuletzt gesetzten Texte (kanonische HTML-
Fassungen, je einige hundert Byte bis wenige KB) und den Kalender-Cache; er liegt in settings.json, die bei JEDER
Speicherung der Oberfläche vollständig neu geschrieben wird. Der Poll schreibt Zustand und Zählung in EINEM
Vorgang, und nur wenn sich Zustand oder Zählung ändern; Zeitpunkt und Dauer eines unveränderten Laufs bleiben im
Speicher. Kalender: ein Bündel je 20 Postfächer statt ein Aufruf je
Postfach, Ablauf je Postfach um bis zu 20 % verkürzt und dadurch gestreut."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

import pytest

import abwesenheit
import settings_store


def _lauf(c):
    return asyncio.run(c)


@pytest.fixture
def speicher(monkeypatch, tmp_path):
    """Echter settings_store in einem Wegwerf-Ordner; zählt die Schreibvorgänge."""
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    schreibt = []
    echt = settings_store._save
    monkeypatch.setattr(settings_store, "_save", lambda: (schreibt.append(1), echt())[1])
    return schreibt


# ── sammelschreiben ──────────────────────────────────────────────────────────

def test_unveraendert_wird_nichts_geschrieben(speicher):
    settings_store.sammelschreiben(zusammenfuehren={"_OOO_STATE": {"a@x": {"render": "1"}}},
                                   ersetzen={"_OOO_LAST": {"gesamt": 1}})
    assert len(speicher) == 1
    assert settings_store.sammelschreiben(zusammenfuehren={"_OOO_STATE": {"a@x": {"render": "1"}}},
                                          ersetzen={"_OOO_LAST": {"gesamt": 1}}) is False
    assert len(speicher) == 1


def test_fluechtig_aktualisiert_den_lesestand_ohne_zu_schreiben(speicher):
    settings_store.sammelschreiben(ersetzen={"_OOO_LAST": {"gesamt": 1, "ts": "a"}})
    n = len(speicher)
    assert settings_store.sammelschreiben(fluechtig={"_OOO_LAST": {"gesamt": 1, "ts": "b"}}) is False
    assert len(speicher) == n and settings_store.get("_OOO_LAST")["ts"] == "b"


def test_fremder_eintrag_bleibt_beim_zusammenfuehren(speicher):
    settings_store.sammelschreiben(zusammenfuehren={"_OOO_STATE": {"a@x": {"v": 1}, "b@x": {"v": 1}}})
    settings_store.sammelschreiben(zusammenfuehren={"_OOO_STATE": {"b@x": {"v": 2}}})
    assert settings_store.get("_OOO_STATE") == {"a@x": {"v": 1}, "b@x": {"v": 2}}


# ── Poll: kein Lost-Update, ein Schreibvorgang ───────────────────────────────

def test_poll_ueberschreibt_aenderung_der_oberflaeche_nicht(speicher):
    """Der Poll liest den Zustand, die Oberfläche speichert währenddessen ihren Eintrag, der Poll schreibt seinen:
    BEIDE Änderungen müssen stehen (der Poll schreibt nur seine eigenen Einträge)."""
    settings_store.sammelschreiben(zusammenfuehren={"_OOO_STATE": {"a@x": {"render": "alt"}, "b@x": {"render": "alt"}}})
    state, vorher = abwesenheit._state_arbeitskopie()
    state["a@x"]["render"] = "vom Poll"                                 # der Poll ändert Postfach a
    abwesenheit._state_speichern({"b@x": {"render": "von der Oberfläche"}}, nur=["b@x"])   # UI speichert b
    abwesenheit._persist_last({"aktiv": True, "gesamt": 2}, state, vorher)
    st = settings_store.get("_OOO_STATE")
    assert st["a@x"]["render"] == "vom Poll" and st["b@x"]["render"] == "von der Oberfläche"


def test_poll_ohne_aenderung_schreibt_nichts(speicher):
    settings_store.sammelschreiben(zusammenfuehren={"_OOO_STATE": {"a@x": {"render": "1"}}},
                                   ersetzen={"_OOO_LAST": {"aktiv": True, "gesamt": 1, "gesetzt": 0, "unveraendert": 1,
                                                           "keine_vorlage": 0, "kein_zugriff": 0, "fehler": 0,
                                                           "uebersprungen": 0}})
    n = len(speicher)
    state, vorher = abwesenheit._state_arbeitskopie()
    abwesenheit._persist_last({"aktiv": True, "gesamt": 1, "gesetzt": 0, "unveraendert": 1, "keine_vorlage": 0,
                               "kein_zugriff": 0, "fehler": 0, "uebersprungen": 0, "dauer_s": 0.7}, state, vorher)
    assert len(speicher) == n, "ein Lauf ohne Änderung darf settings.json nicht schreiben"
    assert settings_store.get("_OOO_LAST")["dauer_s"] == 0.7           # Lesestand ist trotzdem aktuell


def test_zustand_und_zaehlung_in_einem_vorgang(speicher):
    state, vorher = abwesenheit._state_arbeitskopie()
    state["a@x"] = {"render": "neu"}
    abwesenheit._persist_last({"aktiv": True, "gesamt": 1, "gesetzt": 1}, state, vorher)
    assert len(speicher) == 1
    assert settings_store.get("_OOO_STATE")["a@x"] == {"render": "neu"} and settings_store.get("_OOO_LAST")["gesetzt"] == 1


def test_aenderung_der_zaehlung_wird_geschrieben(speicher):
    abwesenheit._persist_last({"aktiv": True, "gesamt": 1, "gesetzt": 1}, {}, {})
    n = len(speicher)
    abwesenheit._persist_last({"aktiv": True, "gesamt": 1, "gesetzt": 0, "fehler": 1}, {}, {})
    assert len(speicher) == n + 1


# ── Kalender: gebündelt und gestreut ─────────────────────────────────────────

class _Graph:
    def __init__(self, status=200):
        self.posts, self.kopfzeilen, self.status = [], [], status

    async def post(self, url, json=None, timeout=None, headers=None):
        self.posts.append(len(json["requests"]))
        self.kopfzeilen += [r.get("headers") for r in json["requests"]]
        antwort = {"responses": [{"id": r["id"], "status": self.status, "body": {"value": [], "error": {}}}
                                 for r in json["requests"]]}

        class R:
            status_code, headers, text = 200, {}, ""
            is_success = True

            def json(self):
                return antwort
        return R()


def test_kalender_wird_gebuendelt_mit_utc_kopf(monkeypatch):
    g = _Graph()

    class _Ctx:
        async def __aenter__(self):
            return g

        async def __aexit__(self, *a):
            return False
    monkeypatch.setattr(abwesenheit, "_http", lambda: _Ctx())
    monkeypatch.setattr(abwesenheit.graph_client, "_build_select_fields", lambda: "id")
    upns = [f"u{i}@firma.example" for i in range(45)]
    _lauf(abwesenheit._vorab_lesen([], "t", kalender=upns))        # nur Kalender-Teil: upns leer → nichts
    assert g.posts == []
    _lauf(abwesenheit._vorab_lesen(upns, "t", kalender=upns))
    # 45 Abwesenheits- plus 45 Profilabfragen = 90 → 4×20 + 10; 45 Kalender → 2×20 + 5
    assert sorted(g.posts) == sorted([20, 20, 20, 20, 10, 20, 20, 5])
    assert {'Prefer': 'outlook.timezone="UTC"'} in g.kopfzeilen
    assert len(abwesenheit._batch_kalender) == 45


def test_kalender_aus_dem_buendel_ohne_einzelabruf(monkeypatch):
    abwesenheit._batch_kalender["a@x"] = (200, {"value": []})

    class Boese:
        async def __aenter__(self):
            raise AssertionError("Einzelabruf trotz gebündelter Antwort")

        async def __aexit__(self, *a):
            return False
    monkeypatch.setattr(abwesenheit, "_http", lambda: Boese())
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda u: False)
    assert _lauf(abwesenheit._kalender_oof_events("a@x", "t")) == []


def test_kalender_403_aus_dem_buendel_ist_keine_terminlosigkeit(monkeypatch):
    abwesenheit._batch_kalender["a@x"] = (403, {"error": {"code": "ErrorAccessDenied"}})
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda u: False)
    with pytest.raises(PermissionError):
        _lauf(abwesenheit._kalender_oof_events("a@x", "t"))


def test_ablauf_ist_gestreut_und_nie_spaeter_als_eingestellt(monkeypatch):
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: 6 if k == "OOO_CALENDAR_REFRESH_HOURS" else d)
    faktoren = {abwesenheit._kal_faktor(f"u{i}@firma.example") for i in range(300)}
    assert len(faktoren) > 50 and 0.8 <= min(faktoren) and max(faktoren) <= 1.0
    assert abwesenheit._kal_faktor("A@X") == abwesenheit._kal_faktor("a@x")
    jetzt = datetime.now(timezone.utc)
    kal = {"ts": (jetzt - timedelta(hours=6)).isoformat(), "v": abwesenheit._KAL_STAND}
    assert abwesenheit._kal_abgelaufen("u1@x", kal, jetzt)                  # nach 6 h immer abgelaufen
    frisch = {"ts": (jetzt - timedelta(hours=4)).isoformat(), "v": abwesenheit._KAL_STAND}
    assert not abwesenheit._kal_abgelaufen("u1@x", frisch, jetzt)           # nach 4 h (< 0,8·6 = 4,8) nie
    assert abwesenheit._kal_abgelaufen("u1@x", {}, jetzt)


# ── EWS-Ausfall: eine Zeile statt einer je Postfach ──────────────────────────

def test_ews_ausfall_eine_warnung_statt_zeilen_je_postfach(monkeypatch, caplog):
    import ews_onprem

    def kaputt(*a, **k):
        raise ews_onprem.EwsFehler("verbindung", "Exchange nicht erreichbar")
    monkeypatch.setattr(ews_onprem, "_senden", kaputt)
    monkeypatch.setattr(ews_onprem, "_konfig_marke", lambda: "m")
    ews_onprem._ausfall.clear()
    with caplog.at_level(logging.INFO, logger="ews_onprem"):
        for i in range(5):
            with pytest.raises(ews_onprem.EwsFehler):
                ews_onprem._aufruf(f"u{i}@firma.example", "GetUserOofSettings", b"x")
    ews_onprem._ausfall.clear()
    zeilen = [r for r in caplog.records if r.levelno >= logging.INFO]
    assert len(zeilen) == 1 and "Anbindung gestört" in zeilen[0].getMessage() and "Exchange nicht erreichbar" in zeilen[0].getMessage()


def test_kalender_faellig_nur_wer_ihn_braucht_und_abgelaufen(monkeypatch):
    jetzt = datetime.now(timezone.utc)
    frisch = {"kal": {"ts": jetzt.isoformat(), "v": abwesenheit._KAL_STAND, "events": []}}
    alt = {"kal": {"ts": (jetzt - timedelta(hours=7)).isoformat(), "v": abwesenheit._KAL_STAND, "events": []}}
    state = {"frisch@x": frisch, "alt@x": alt, "ohne@x": alt, "ews@x": alt}
    cfgs = {"frisch@x": {}, "alt@x": {}, "ohne@x": {"keinkal": True}, "neu@x": {}, "ews@x": {}}
    postfaecher = [(u, c) for u, c in cfgs.items()]
    monkeypatch.setattr(abwesenheit, "kalender_lesen", lambda: True)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda u, m, c: "Firma")
    monkeypatch.setattr(abwesenheit, "_braucht_kalender", lambda c, t="": not c.get("keinkal"))
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: 6 if k == "OOO_CALENDAR_REFRESH_HOURS" else d)
    graph = ["frisch@x", "alt@x", "ohne@x", "neu@x"]            # ews@x ist Hybrid: nicht über Graph
    assert sorted(abwesenheit._kalender_faellig(graph, postfaecher, {}, state)) == ["alt@x", "neu@x"]
    monkeypatch.setattr(abwesenheit, "kalender_lesen", lambda: False)
    assert abwesenheit._kalender_faellig(graph, postfaecher, {}, state) == []


# ── Zustand: Kennungen statt Texte ───────────────────────────────────────────

_HTML = ("<div style=\"font-family:Calibri,Arial,sans-serif;font-size:11pt\"><p>Guten Tag,</p><p>ich bin bis zum "
         "01.01.2027 nicht im Büro und lese meine E-Mails nur eingeschränkt. In dringenden Fällen wende dich bitte "
         "an das Sekretariat unter +49 000 000000.</p><table><tr><td><b>Max Mustermann</b><br>Firma Beispiel GmbH"
         "<br>Musterstraße 1, 00000 Musterstadt</td></tr></table></div>") * 3




def test_zustand_je_postfach_ist_klein_und_texte_stehen_nicht_darin(monkeypatch):
    import json
    import signature_engine
    setting = {"status": "alwaysEnabled", "internalReplyMessage": "", "externalReplyMessage": ""}

    async def lesen(upn, tok):
        return "ok", setting

    async def patch(upn, tok, setting, html, html_extern=None, **k):
        return {"internalReplyMessage": html, "externalReplyMessage": html_extern or html}
    monkeypatch.setattr(abwesenheit, "_get_setting", lesen)
    monkeypatch.setattr(abwesenheit, "_patch_setting", patch)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, extra=None: (_HTML, "x"))
    state: dict = {}
    r = _lauf(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", state))
    assert r == abwesenheit.GESETZT
    neu = len(json.dumps(state["a@x.example"]))
    alt = len(json.dumps({"intern": _HTML, "extern": _HTML, "render": _HTML}))
    assert neu < 250 and alt > 3000, (neu, alt)           # Bytes je Postfach: Kennungen statt Volltexte
    assert not any(f in state["a@x.example"] for f in abwesenheit._TEXTFELDER)
    # zweiter Lauf, Exchange trägt jetzt den gesetzten Text: unverändert, kein PATCH
    setting.update(internalReplyMessage=_HTML, externalReplyMessage=_HTML)
    assert _lauf(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", state)) == abwesenheit.UNVERAENDERT


def test_eintrag_im_alten_aufbau_wird_ohne_neu_setzen_umgestellt(monkeypatch):
    import signature_engine
    setting = {"status": "alwaysEnabled", "internalReplyMessage": _HTML, "externalReplyMessage": _HTML}

    async def lesen(upn, tok):
        return "ok", setting

    async def patch(*a, **k):
        raise AssertionError("PATCH trotz unverändertem Text")
    monkeypatch.setattr(abwesenheit, "_get_setting", lesen)
    monkeypatch.setattr(abwesenheit, "_patch_setting", patch)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, extra=None: (_HTML, "x"))
    kal = {"ts": "2026-12-14T00:00:00+00:00", "events": [], "v": abwesenheit._KAL_STAND}
    state = {"a@x.example": {"intern": _HTML, "extern": _HTML, "render": _HTML, "kal": kal}}
    assert _lauf(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", state)) == abwesenheit.UNVERAENDERT
    e = state["a@x.example"]
    assert not any(f in e for f in abwesenheit._TEXTFELDER) and e["kal"] == kal and e["render_h"]


def test_geaenderter_text_wird_weiter_erkannt(monkeypatch):
    """Gegenstück: dieselbe Kennung darf nur bei gleichem Text gelten."""
    assert abwesenheit._marke("<p>a</p>") != abwesenheit._marke("<p>b</p>")
    assert abwesenheit._marke(None) is None and abwesenheit._marke("") is not None
    assert abwesenheit._gemerkt({"render": "<p>a</p>"}, "render") == abwesenheit._marke("<p>a</p>")
    assert abwesenheit._gemerkt({"render_h": "k"}, "render") == "k" and abwesenheit._gemerkt({}, "render") is None


def test_poll_stellt_auch_nicht_beruehrte_eintraege_auf_kennungen_um(monkeypatch, speicher):
    """Übersprungene Postfächer (Exchange nicht erreichbar) behalten sonst ihre Volltexte."""
    settings_store.sammelschreiben(zusammenfuehren={"_OOO_STATE": {
        "weg@x.example": {"intern": _HTML, "extern": _HTML, "render": _HTML, "kal": {"ts": "t", "events": []}}}},
        ersetzen={"OOO_ENABLED": True, "ABWESENHEIT_AKTIV": True})
    monkeypatch.setattr(abwesenheit, "zentral_aktiv", lambda: True)
    monkeypatch.setattr(abwesenheit, "_aktive_postfaecher", lambda cfg: [("weg@x.example", {})])

    async def token():
        return "t"

    async def setzen(*a, **k):
        return abwesenheit.UEBERSPRUNGEN
    monkeypatch.setattr(abwesenheit.graph_client, "_acquire_token_async", token)
    monkeypatch.setattr(abwesenheit, "setze_fuer_postfach", setzen)

    async def nichts(*a, **k):
        return None
    monkeypatch.setattr(abwesenheit, "_vorab_lesen", nichts)
    _lauf(abwesenheit.poll_alle())
    e = settings_store.get("_OOO_STATE")["weg@x.example"]
    assert not any(f in e for f in abwesenheit._TEXTFELDER) and e["render_h"] and e["kal"]["ts"] == "t"
