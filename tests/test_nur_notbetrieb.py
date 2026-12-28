"""Betriebsrolle „Nur Notbetrieb“: ein zweites Gateway neben dem produktiven, das ausschließlich den Ausfallschutz hält.

Zusage: Es legt nichts im Tenant an und ändert nichts, bearbeitet keine Post (keine Signatur, kein S/MIME) und
startet keinen Hintergrundlauf, der Objekte im Tenant liest oder schreibt — außer dem Abgleich der Kopie.
Jeder Teil hat einen Test, der ROT wird, wenn man ihn zurückbaut.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import settings_store

APP = Path(__file__).resolve().parent.parent / "app"


@pytest.fixture
def nur(monkeypatch):
    """Einstellungen im Wörterbuch; `werte` ändern, `nur.update(...)`."""
    werte = {"NOTBETRIEB_NUR": True, "NOTBETRIEB_AKTIV": True, "REINJECT_MODE": "smtp"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    return werte


# ── die Frage selbst ─────────────────────────────────────────────────────────

def test_rolle_gilt_nur_mit_eingeschaltetem_notbetrieb_und_ohne_addin_modus(nur):
    assert settings_store.nur_notbetrieb() is True
    nur["NOTBETRIEB_AKTIV"] = False
    assert settings_store.nur_notbetrieb() is False, "ohne Ausfallschutz gäbe es nichts zu tun"
    nur["NOTBETRIEB_AKTIV"] = True
    nur["REINJECT_MODE"] = "addin"
    assert settings_store.nur_notbetrieb() is False, "der Add-in-Modus hat keinen Listener, der Notbetrieb braucht ihn"
    nur["REINJECT_MODE"] = "smtp"
    nur["NOTBETRIEB_NUR"] = False
    assert settings_store.nur_notbetrieb() is False


def test_vorgabe_ist_aus():
    assert settings_store.DEFAULTS["NOTBETRIEB_NUR"] is False


def test_gateway_wird_nicht_gebraucht(nur):
    import verarbeitung
    assert verarbeitung.braucht_gateway() is False
    nur["NOTBETRIEB_NUR"] = False
    assert verarbeitung.braucht_gateway() is True


def test_abnahme_laesst_gatewaypruefungen_entfallen(nur):
    import abnahme

    def Pruefung():
        pass
    Pruefung.__name__ = next(iter(abnahme.NUR_MIT_GATEWAY))
    assert abnahme.gilt_im_modus(Pruefung) is False
    nur["NOTBETRIEB_NUR"] = False
    assert abnahme.gilt_im_modus(Pruefung) is True


# ── Hintergrundläufe: jeder ist eingeordnet, keiner fasst den Tenant an ──────

def _takte_im_quelltext() -> set[str]:
    q = (APP / "scheduler.py").read_text(encoding="utf-8")
    return set(re.findall(r"_job\('(_[a-z_]+)'", q))


def test_jeder_takt_ist_erlaubt_oder_ruht():
    import scheduler
    takte = _takte_im_quelltext()
    assert takte, "keine Takte gefunden — Suchmuster passt nicht mehr zur Schleife"
    eingeordnet = scheduler.NUR_NOTBETRIEB_ERLAUBT | scheduler.NUR_NOTBETRIEB_RUHT
    assert not (scheduler.NUR_NOTBETRIEB_ERLAUBT & scheduler.NUR_NOTBETRIEB_RUHT), "ein Takt steht in beiden Listen"
    assert takte - eingeordnet == set(), f"neuer Takt ohne Entscheidung für „Nur Notbetrieb“: {takte - eingeordnet}"
    assert eingeordnet - takte == set(), f"eingeordneter Takt, den es nicht mehr gibt: {eingeordnet - takte}"


def test_in_der_rolle_laufen_nur_die_erlaubten_takte(nur):
    import scheduler
    gelaufen = []
    for name in sorted(_takte_im_quelltext()):
        scheduler._job(name, lambda n=name: gelaufen.append(n))
    assert set(gelaufen) == scheduler.NUR_NOTBETRIEB_ERLAUBT


def test_ohne_die_rolle_laufen_alle_takte(nur):
    import scheduler
    nur["NOTBETRIEB_NUR"] = False
    gelaufen = []
    for name in sorted(_takte_im_quelltext()):
        scheduler._job(name, lambda n=name: gelaufen.append(n))
    assert set(gelaufen) == _takte_im_quelltext()


def test_tageslauf_ruehrt_den_tenant_nicht_an(nur, monkeypatch):
    """Zertifikatspflege und Aufräumen bleiben; S/MIME-Lebenszyklus, Lizenzprüfung und Tagesbericht ruhen."""
    import scheduler
    aufrufe = []
    boese = ["_check_smime_lifecycle", "_check_license_expiry"]
    for n in boese:
        monkeypatch.setattr(scheduler, n, lambda n=n: aufrufe.append(n))
    erlaubt = ["_check_tls_cert", "_check_smtp_cert", "_aufraeumen_taeglich"]
    ok = []
    for n in erlaubt:
        monkeypatch.setattr(scheduler, n, lambda n=n: ok.append(n))
    import azure_dns_app
    monkeypatch.setattr(azure_dns_app, "taeglich", lambda: None)
    import trust_store
    monkeypatch.setattr(trust_store, "aktualisieren", lambda: {})
    import notification
    monkeypatch.setattr(notification, "send_daily_report", lambda *a, **k: aufrufe.append("bericht"))
    nur["DAILY_REPORT_ENABLED"] = True
    nur["NOTIFICATION_MAILBOX"] = "a@firma.example"
    scheduler._run_daily()
    assert aufrufe == []
    assert ok == erlaubt


# ── Schritte des Assistenten, die im Tenant anlegen ──────────────────────────

def _funktionen_mit_powershell() -> list[tuple[str, list[str]]]:
    t = ast.parse((APP / "setup_wizard.py").read_text(encoding="utf-8"))
    out = []
    for n in t.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            q = ast.unparse(n)
            if "subprocess.run" in q or "pwsh" in q:
                out.append((n.name, [ast.unparse(d) for d in n.decorator_list]))
    return out


# lokal, ohne Tenant: erzeugt das Authentifizierungszertifikat bzw. prüft eine Anmeldung
OHNE_TENANT = {"_generate_auth_cert", "_run_verify_ps"}


def test_jede_powershell_funktion_im_assistenten_ist_gekennzeichnet():
    fehlt = [n for n, deko in _funktionen_mit_powershell() if n not in OHNE_TENANT and "tenant_schreiben" not in deko]
    assert fehlt == [], f"Funktionen mit PowerShell ohne @tenant_schreiben: {fehlt}"


def test_gekennzeichnete_funktion_tut_in_der_rolle_nichts(nur, monkeypatch):
    import subprocess

    import setup_wizard

    def nie(*a, **k):
        raise AssertionError("PowerShell gestartet")
    monkeypatch.setattr(subprocess, "run", nie)
    r = setup_wizard.run_exo_connector_setup("app", "firma.example", "gw.firma.example")
    assert r["ok"] is False and "Nur Notbetrieb" in r["output"]
    r = setup_wizard.run_mailbox_dg_update("app", "firma.example", ["a@firma.example"])
    assert r["ok"] is False
    r = setup_wizard.run_create_shared_mailbox("a", "A")
    assert r["ok"] is False


# ── Post: nichts bearbeiten ──────────────────────────────────────────────────

def test_handler_behandelt_die_konfiguration_in_der_rolle_wie_leer():
    q = (APP / "handler.py").read_text(encoding="utf-8")
    i = q.index("_mailbox_cfg: dict =")
    assert "nur_notbetrieb()" in q[i:i + 160], "Der Handler liest MAILBOX_CONFIG ohne Rücksicht auf die Rolle"


# ── Start: keine Abfrage von Tenant-Objekten ─────────────────────────────────

def test_start_fragt_den_tenant_in_der_rolle_nicht():
    main = (APP / "main.py").read_text(encoding="utf-8")
    import hilfen
    app = hilfen.webui_quelltext()
    for q, stelle in ((main, "_warm_domaenen, daemon"), (main, "_auto_ausnahme_pruefen, daemon"),
                      (app, "acme_state.resume_pending_polls()")):
        i = q.index(stelle)
        assert "nur_notbetrieb()" in q[max(0, i - 260):i], f"{stelle}: ohne Prüfung der Rolle davor"
