"""Modus „Add-in“ (REINJECT_MODE=addin): nur Signaturen aus dem Verfassen-Add-in,
kein S/MIME — es fließt keine Post durch das Gateway.

Invarianten:
* EINE Frage `verarbeitung.braucht_gateway()` hinter jeder Stelle, die Gruppe,
  Regel, Connector oder Wartezeit erwartet.
* Alle Bausteine kommen vom Add-in, keiner vom Gateway.
* Jede Abnahme-Prüfung steht in NUR_MIT_GATEWAY oder in IMMER.
"""
from __future__ import annotations

import asyncio
from beispieldaten import setze  # noqa: E402
import re
from pathlib import Path

import pytest

import abnahme
import policies
import settings_store
import verarbeitung
from test_seiten import client  # noqa: F401  (Fixture)

WURZEL = Path(__file__).resolve().parent.parent


@pytest.fixture
def modus(monkeypatch):
    def setze(wert):
        monkeypatch.setattr(settings_store, "get",
                            lambda k, d=None: wert if k == "REINJECT_MODE" else
                            settings_store.DEFAULTS.get(k, d))
    return setze


def test_modus_wird_erkannt(modus):
    modus("addin")
    assert settings_store.reinject_mode() == "addin"
    assert settings_store.addin_modus() and not verarbeitung.braucht_gateway()
    for andere in ("smtp", "graph", "graph_plus", "imap", ""):
        modus(andere)
        assert not settings_store.addin_modus()
        assert verarbeitung.braucht_gateway()


def test_bausteine_alle_vom_addin(modus):
    modus("addin")
    for b in policies.BAUSTEINE:
        assert policies.addin_baut(b) and not policies.gateway_baut(b), b
    modus("smtp")                                   # dort gelten wieder die Vorgaben
    assert not policies.gateway_baut("sig") and policies.gateway_baut("banner")


def test_ohne_gateway_gibt_es_keine_wartezeit(modus):
    eintrag = {"primary": "a@firma.at", "sig": False, "smime": False, "verarbeiten": True}
    modus("smtp")
    assert verarbeitung.bereit(eintrag, {}) is False        # wartet auf Regelprobe
    assert verarbeitung.offen({"a": eintrag}, {}) == ["a@firma.at"]
    modus("addin")
    assert verarbeitung.bereit(eintrag, {}) is True
    assert verarbeitung.offen({"a": eintrag}, {}) == []
    assert verarbeitung.bereit({"sig": False}, {}) is False  # ohne Verarbeitung weiter nein


def test_gruppenlauf_wird_uebersprungen(modus, monkeypatch):
    import setup_wizard
    from webui.routen import mailboxes as mb
    aufrufe = []
    monkeypatch.setattr(setup_wizard, "run_mailbox_dg_update",
                        lambda *a, **k: aufrufe.append(a) or {"ok": True, "output": ""})
    modus("addin")
    asyncio.run(mb._run_dg_update_bg("app", "t.example", ["a@firma.at"]))
    assert aufrufe == [] and mb._dg_status["ok"] is True
    modus("smtp")
    asyncio.run(mb._run_dg_update_bg("app", "t.example", ["a@firma.at"]))
    assert len(aufrufe) == 1


def test_gesundheitslauf_fuellt_keine_gruppe(modus, monkeypatch):
    """Das PowerShell-Skript der Gesundheitsprüfung trägt Postfächer sonst selbst
    in die Verteilerliste ein (Add-DistributionGroupMember)."""
    import health_check
    skripte = []
    monkeypatch.setattr(health_check, "_AUTH_CERT_PATH", WURZEL / "tests" / "test_modus_addin.py")
    import subprocess
    def lauf(cmd, **k):                       # das Skript liegt als temporäre Datei vor
        skripte.append(Path(cmd[cmd.index("-File") + 1]).read_text(encoding="utf-8"))
        return type("R", (), {"returncode": 0, "stdout": "{}", "stderr": ""})()
    monkeypatch.setattr(subprocess, "run", lauf)
    for wert, erwartet in (("addin", "0"), ("smtp", "1")):
        skripte.clear()
        modus(wert)
        monkeypatch.setattr(settings_store, "get",
                            lambda k, d=None, w=wert: {"REINJECT_MODE": w, "CLIENT_ID": "x",
                                                       "TENANT_DOMAIN": "t.example"}.get(k, d))
        health_check._check_exo_batch_sync(["a@firma.at"])
        text = "\n".join(skripte)
        assert f"$dgPruefen = [int]'{erwartet}'" in text, (wert, text[:200])


def test_verbindungsaufbau_im_addin_modus_gesperrt(modus):
    from fastapi import HTTPException
    from webui.routen import setup as route
    modus("addin")
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.api_setup_exo_connector.__wrapped__(None, "admin")
                    if hasattr(route.api_setup_exo_connector, "__wrapped__")
                    else route.api_setup_exo_connector(None, "admin"))
    assert e.value.status_code == 409


# ── Abnahme: jede Prüfung entscheidet sich ──────────────────────────────────

def test_jede_pruefung_ist_zugeordnet():
    namen = {p.__name__ for p in abnahme.PRUEFUNGEN}
    assert set(abnahme.NUR_MIT_GATEWAY) <= namen, set(abnahme.NUR_MIT_GATEWAY) - namen
    # Alles, was nicht NUR_MIT_GATEWAY ist, gilt auch im Modus — die Ausnahmeliste
    # ist ausdrücklich NUR_MIT_GATEWAY; eine neue Prüfung gilt also überall, bis
    # jemand sie dort einträgt. Damit das eine Entscheidung ist, steht der Rest hier:
    IMMER = {"_nachrichten_vorgabe", "_neue_information", "_portal_zustellung", "_aussenadresse", "_tls", "_tls_neustart", "_anmeldung", "_naa", "_exchange",
             "_postfaecher", "_signaturvorlage", "_vorlage_standard_doppelt",
             "_implicit_anmeldung", "_gruppen_bezuege", "_addin_rollen", "_addin_bereitgestellt", "_addin_fassung", "_app_bereich", "_rechte_fehlen", "_addin_umstieg", "_addin_knopf_fassung", "_addin_senden_fassung", "_addin_senden_bereitgestellt",
             "_ews_anbindung", "_ews_zuordnung", "_ews_bereich", "_ews_gruppe", "_ews_kontowechsel", "_dynamische_gruppen_stand",
             "_richtlinien_ruhend", "_benachrichtigung", "_automatische_sicherung", "_verteilerliste_extern", "_anmeldenachweis", "_vertragsbedingungen",
             "_admin_passwort", "_update_dienst", "_daten_getrennt", "_fair_use", "_csp_berichte", "_aenderungsprotokoll",
             "_teams_katalog_signatur", "_teams_katalog_notfall"}
    unentschieden = namen - set(abnahme.NUR_MIT_GATEWAY) - IMMER
    assert not unentschieden, f"Prüfung ohne Entscheidung für den Modus Add-in: {sorted(unentschieden)}"
    assert not (set(abnahme.NUR_MIT_GATEWAY) & IMMER)


def test_gateway_pruefungen_entfallen_ohne_aufruf(modus, monkeypatch):
    """Die Prüfung läuft gar nicht erst (sie würde Lücken melden, die es nicht gibt)."""
    def bombe():
        raise AssertionError("darf im Modus Add-in nicht laufen")
    for name in abnahme.NUR_MIT_GATEWAY:
        monkeypatch.setattr(abnahme, name, bombe)
    bombe.__name__ = "_rueckweg"
    modus("addin")
    p = abnahme._ein_punkt(bombe)
    assert p["zustand"] == abnahme.ENTFAELLT and "Add-in" in p["befund"]
    modus("smtp")
    assert abnahme._ein_punkt(bombe)["zustand"] == abnahme.UNBEKANNT   # läuft, scheitert → unbekannt


def test_aussenerreichbarkeit_und_zertifikat_bleiben_pflicht():
    """Im Modus Add-in ist HTTPS von außen die einzige Abhängigkeit."""
    for n in ("_aussenadresse", "_tls", "_anmeldung"):
        assert n not in abnahme.NUR_MIT_GATEWAY


# ── Jede Stelle, die den Rückweg-Modus vergleicht, kennt den Modus ──────────

# datei → (Treffer, Behandlung). „behandelt“: Der Modus „addin“ wird dort
# ausdrücklich berücksichtigt. „ausnahme“: begründet unverändert richtig.
STELLEN = {
    "app/aenderungen_routen.py": (1, "ausnahme: nur der lesbare Name der Einstellung im Änderungsprotokoll"),
    "app/notification.py": (7, "ausnahme: eigene Post (auch Portal-Antworten) geht im Modus smtp über den Smarthost, sonst (auch addin) per Graph; Graph++-Ablage entfällt"),
    "app/einrichtung_hub.py": (1, "ausnahme: meldet addin als eigene Betriebsart an den Hub, verhält sich nicht danach"),
    "app/exo_gruppen.py": (1, "ausnahme: nur im Modus smtp; addin liefert keine Post"),
    "app/smtp_relay.py": (1, "ausnahme: Relay verlangt smtp, jeder andere Modus lehnt ab"),
    "app/exo_mailboxes.py": (1, "ausnahme: Hybrid-Nutzer nur im Modus smtp wirksam"),
    "app/setup_wizard.py": (5, "ausnahme: Postfach-Einstellungen/IMAP/FullAccess nur Graph(++); addin braucht sie nicht"),
    "app/health_check.py": (7, "behandelt: dgPruefen/braucht_gateway; IMAP-Prüfung nur graph_plus"),
    "app/reinject.py": (4, "ausnahme: Rückweg wird im Modus addin nie gerufen (kein Mailfluss, kein S/MIME)"),
    "app/regel_probe.py": (1, "ausnahme: Hinweis zur fehlenden Mail.Send-Berechtigung nur im Modus smtp; addin hat keine Regelprobe"),
    "app/handler.py": (3, "ausnahme: gemischte Forks nur in Graph-Modi; Unzustellbarkeitsmeldung nimmt nur im Modus smtp zuerst den Smarthost; addin liefert keine Post"),
    "app/acme_state.py": (5, "ausnahme: Log/Docstring und Name des Wegs im Mail-Protokoll; ACME nur mit S/MIME"),
    "app/acme_antwort.py": (1, "ausnahme: Routing-Ziel der Antwort an CASTLE nur im Modus smtp; ACME nur mit S/MIME"),
    "app/abnahme.py": (6, "behandelt: NUR_MIT_GATEWAY/gilt_im_modus; Eingangs-Connector nur in Graph-Modi bzw. smtp; _rueckweg und _graph_rueckfall entfallen; Ausnahmen im Mailfluss: mit addin läuft die Prüfung nicht (NUR_MIT_GATEWAY)"),
    "app/webui/app.py": (3, "ausnahme: Zähler und Testmail-Sperre verhalten sich wie Graph-Modi"),
    "app/webui/routen/setup.py": (7, "behandelt: Eingangs-Connector nur in Graph-Modi; Connector-Einrichtung gesperrt (braucht_gateway); Schrittliste je Betriebsart (setup_schritte)"),
    "app/webui/routen/settings.py": (4, "ausnahme: reicht den Wert an die Vorlage durch; Neustart-Hinweis; Wechsel stößt eingang_connector an"),
    "app/eingang_connector.py": (3, "behandelt: tut im Modus addin nichts (nur Graph-Modi und smtp)"),
    "app/webui/routen/relay.py": (1, "ausnahme: zeigt den Wert nur an"),
    "app/webui/routen/mailboxes.py": (0, "behandelt"),
    "app/sende_identitaeten.py": (1, "ausnahme: Kommentar"),
    "app/backup_manager.py": (1, "ausnahme: Kommentar"),
    "app/webui/routen/mail_routing.py": (1, "behandelt: gibt den Rückweg an die Seite"),
    "app/webui/templates/settings_routing.html": (6, "behandelt: eigener Text für „Nur Add-in“ (es läuft keine Post)"),
    "app/webui/templates/_mailfluss_zustellwege.html": (13, "behandelt: zeigt nur, was im Rückweg wirkt; „Nur Add-in“ zeigt keinen"),
    "app/webui/templates/setup.html": (26, "ausnahme: Anzeige des gewählten Modus; Schritte folgen setup_schritte (test_setup_schritte)"),
}
MUSTER = re.compile(r"reinject_mode|REINJECT_MODE")


def _treffer():
    from collections import Counter
    c = Counter()
    for pfad in list((WURZEL / "app").rglob("*.py")) + list((WURZEL / "app").rglob("*.html")) \
            + list((WURZEL / "app").rglob("*.js")):
        rel = pfad.relative_to(WURZEL).as_posix()
        if rel in ("app/settings_store.py", "app/einstellungen_register.py"):
            continue
        n = sum(1 for z in pfad.read_text(encoding="utf-8", errors="ignore").splitlines()
                if MUSTER.search(z))
        if n:
            c[rel] = n
    return c


def test_jede_vergleichsstelle_ist_entschieden():
    """Ein neuer Vergleich mit dem Rückweg-Modus (Python, Vorlage, JS) fällt hier
    auf: Er muss den Modus „addin“ behandeln oder begründet in STELLEN stehen.
    Wer Treffer hinzufügt, entscheidet für jede Stelle neu."""
    ist = _treffer()
    zuviel = {d: n for d, n in ist.items() if n > STELLEN.get(d, (0,))[0]}
    assert not zuviel, ("Neue Stellen mit REINJECT_MODE/reinject_mode — Modus addin "
                        f"behandeln und in STELLEN eintragen: {zuviel}")
    for d, (n, grund) in STELLEN.items():
        assert grund.split(":")[0] in ("behandelt", "ausnahme") or d.endswith("setup.html"), d


# ── Listener: in der Betriebsart Add-in wird nichts gebunden ────────────────

def _listener_lauf(monkeypatch, modus):
    import asyncio
    import main as hauptmodul
    gebunden = []

    class _Ctl:
        def __init__(self, *a, **kw):
            gebunden.append(kw.get("port"))
        def start(self): pass
        def stop(self): pass
    monkeypatch.setattr(hauptmodul, "_LenientController", _Ctl)
    monkeypatch.setattr(hauptmodul, "_build_tls_context", lambda: object())
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: modus)

    async def _stopp(_):
        raise asyncio.CancelledError
    monkeypatch.setattr(hauptmodul, "_beenden_abwarten", _stopp)
    monkeypatch.setattr(hauptmodul.asyncio, "sleep", _stopp)         # Betriebsart Add-in: wartet nur mit sleep
    try:
        asyncio.run(hauptmodul._run_smtp())
    except asyncio.CancelledError:
        pass
    return gebunden


def test_addin_modus_bindet_keinen_port(monkeypatch):
    assert _listener_lauf(monkeypatch, "addin") == []


def test_andere_modi_binden_25_und_587(monkeypatch):
    for modus in ("smtp", "graph", "graph_plus"):
        assert len(_listener_lauf(monkeypatch, modus)) == 2, modus


def test_health_erwartet_im_addin_modus_keinen_listener(monkeypatch):
    import health_check
    import runtime_state
    monkeypatch.setattr(runtime_state, "smtp_controller", None)
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "addin")
    assert health_check._smtp_listener_ok() is True
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "smtp")
    assert health_check._smtp_listener_ok() is False      # fehlender Listener bleibt ein Befund


# ── Wechsel auf „Nur Add-in“ bei vorhandenem Connector oder vorhandenen Regeln ──

@pytest.fixture
def admin_client(client):
    import config as _cfg
    settings_store.update({"ADMIN_PASSWORD_HASH": ""})
    client.auth = ("admin", _cfg.WEBUI_PASSWORD or "admin")
    return client


def _speichern(c, **werte):
    return c.post("/settings", json=werte)


@pytest.mark.parametrize("marke", ["EXO_CONNECTOR_CREATED", "SMIME_RULES_CREATED"])
def test_wechsel_auf_addin_ist_mit_connector_oder_regeln_gesperrt(admin_client, monkeypatch, marke):
    settings_store.update({"REINJECT_MODE": "smtp", "EXO_CONNECTOR_CREATED": False, "SMIME_RULES_CREATED": False,
                           marke: True})
    r = _speichern(admin_client, REINJECT_MODE="addin")
    assert r.status_code == 409 and "Rückbau" in r.json()["error"]
    assert settings_store.get("REINJECT_MODE") == "smtp", "Modus darf sich nicht geändert haben"
    # Der Listener bleibt: in der unverändert gebliebenen Betriebsart werden 25 und 587 gebunden.
    modus = settings_store.reinject_mode()
    assert modus == "smtp" and len(_listener_lauf(monkeypatch, modus)) == 2


def test_wechsel_auf_addin_ohne_connector_geht_und_verlangt_neustart(admin_client):
    settings_store.update({"REINJECT_MODE": "smtp", "EXO_CONNECTOR_CREATED": False, "SMIME_RULES_CREATED": False})
    r = _speichern(admin_client, REINJECT_MODE="addin")
    assert r.status_code == 200 and r.json()["neustart_noetig"] is True
    r = _speichern(admin_client, REINJECT_MODE="smtp")                 # zurück: wieder Neustart nötig
    assert r.json()["neustart_noetig"] is True
    r = _speichern(admin_client, LOG_LEVEL="INFO")                     # anderes Feld: kein Neustart
    assert r.json()["neustart_noetig"] is False


def test_bereits_im_addin_modus_wird_nicht_gesperrt(admin_client):
    settings_store.update({"REINJECT_MODE": "addin", "EXO_CONNECTOR_CREATED": True})
    assert _speichern(admin_client, REINJECT_MODE="addin").status_code == 200


def test_assistent_sperrt_relay_und_ausfallschutz_im_addin_modus():
    q = (Path(__file__).resolve().parent.parent / "app/webui/templates/setup.html").read_text(encoding="utf-8")
    assert "nbSchalter.disabled = nurAddin;" in q and "relayCb.disabled = nurAddin;" in q
    assert 'id="relay-nur-addin"' in q and 'id="notbetrieb-nur-addin"' in q
    assert "In den Modi <strong>Graph-only</strong> und <strong>Nur Add-in</strong>" in q
    # „Nur Add-in“ ist die erste Karte
    assert q.index("call modus_karte('addin'") < q.index("call modus_karte('smtp'")
    # Beim Öffnen der Seite gelten die Sperren schon (nicht erst nach dem Umschalten)
    assert "updateModeSelection();             // Sperren und Hinweise" in q
    assert "(mode !== 'smtp' && !nurAddin)" in q, "kein zweiter, widersprüchlicher Relay-Hinweis im Add-in-Modus"


# ── Zurück aus der Betriebsart Add-in: Gruppe füllen, Wartezeit nennen ───────

def _lauf_mit_aufzeichnung(monkeypatch):
    from webui.routen import mailboxes
    gerufen = []

    async def _auf(app_id, tenant, mitglieder, mit_app_bereich=True):
        # Aus dem Add-in-Modus zurück: mit App-Scope-Lauf (nur die Namensänderung lässt ihn weg).
        assert mit_app_bereich is True
        gerufen.append(list(mitglieder))
    monkeypatch.setattr(mailboxes, "_run_dg_update_bg", _auf)
    return gerufen


def test_wechsel_aus_addin_fuellt_die_gruppe(admin_client, monkeypatch):
    gerufen = _lauf_mit_aufzeichnung(monkeypatch)
    setze(settings_store, {
        "REINJECT_MODE": "addin", "EXO_CONNECTOR_CREATED": False, "SMIME_RULES_CREATED": False,
        "CLIENT_ID": "11111111-2222-3333-4444-555555555555", "TENANT_DOMAIN": "firma.example",
        "MAILBOX_CONFIG": {"a": {"primary": "max.mustermann@firma.example", "sig": True, "smime": False},
                           "b": {"primary": "kein.signatur@firma.example", "sig": False, "smime": False}}})
    r = _speichern(admin_client, REINJECT_MODE="smtp")
    assert r.status_code == 200 and r.json()["neustart_noetig"] is True
    assert "drei Stunden" in r.json()["hinweis"] and "1 Postfach" in r.json()["hinweis"]
    import time
    for _ in range(50):
        if gerufen:
            break
        time.sleep(0.05)
    assert gerufen == [["max.mustermann@firma.example"]], "nur verarbeitete Postfächer in die Liste"


def test_ohne_wechsel_aus_addin_wird_keine_gruppe_gefuellt(admin_client, monkeypatch):
    gerufen = _lauf_mit_aufzeichnung(monkeypatch)
    settings_store.update({"REINJECT_MODE": "smtp"})
    r = _speichern(admin_client, REINJECT_MODE="graph")
    assert r.json()["hinweis"] == "" and not gerufen


def test_scope_satz_nur_bei_least_privilege(client, monkeypatch):
    from test_setup_schritte import _seite, _schritt_html
    settings_store.update({"APP_ACCESS_POLICY_ENABLED": False})
    assert 'id="addin-scope-wartezeit"' not in _schritt_html(_seite(client, monkeypatch, "addin"))
    settings_store.update({"APP_ACCESS_POLICY_ENABLED": True})
    assert 'id="addin-scope-wartezeit"' in _schritt_html(_seite(client, monkeypatch, "addin"))


def test_sperre_nutzt_auch_die_gemessene_regel_in_exchange(admin_client, monkeypatch, tmp_path):
    """Die Marken können zurückgesetzt sein, obwohl die Regel in Exchange steht
    (Änderung der Loop-Kennung) — dann zählt die gelesene Regel, solange die Messung frisch ist."""
    import waechter_state
    from datetime import datetime, timedelta, timezone
    monkeypatch.setattr(waechter_state, "PFAD", tmp_path / "w.json")
    settings_store.update({"REINJECT_MODE": "smtp", "EXO_CONNECTOR_CREATED": False, "SMIME_RULES_CREATED": False})
    jetzt = datetime.now(timezone.utc)
    waechter_state.merge(rule_state="Enabled", rule_checked=jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"))
    assert _speichern(admin_client, REINJECT_MODE="addin").status_code == 409
    # alte Messung (Lesefehler überschreibt den Wert nicht) sperrt nicht für immer
    waechter_state.merge(rule_checked=(jetzt - timedelta(hours=49)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    assert _speichern(admin_client, REINJECT_MODE="addin").status_code == 200
    settings_store.update({"REINJECT_MODE": "smtp"})
    waechter_state.merge(rule_state="", rule_checked=jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"))
    assert _speichern(admin_client, REINJECT_MODE="addin").status_code == 200


def test_loop_kennung_setzt_marken_zurueck_obwohl_objekte_bleiben(admin_client):
    """Beleg für die Lücke, die die zweite Quelle der Sperre schließt."""
    settings_store.update({"REINJECT_MODE": "smtp", "LOOP_HEADER": "X-Sig-Applied",
                           "EXO_CONNECTOR_CREATED": True})
    assert _speichern(admin_client, LOOP_HEADER="X-Anders").status_code == 200
    assert settings_store.get("EXO_CONNECTOR_CREATED") is False
