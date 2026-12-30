"""Einstellungen in Tagen (fristen.py): Eine negative Zahl leert kein Protokoll, eine übergroße hält den Start nicht auf."""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import aenderungsprotokoll
import fristen
import log_manager
import mail_audit
import portal_store
import settings_store

APP = Path(__file__).resolve().parent.parent / "app"
SCHLUESSEL = sorted(fristen.WERTE)


@pytest.fixture
def wert(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    return lambda k, w: settings_store._data.__setitem__(k, w)


@pytest.mark.parametrize("schluessel", SCHLUESSEL)
def test_vorgabe_ist_die_der_einstellungen_und_lesen_begrenzt(wert, schluessel):
    vorgabe = settings_store.DEFAULTS[schluessel]
    assert fristen.WERTE[schluessel][0] == vorgabe
    for w, soll in ((-5, vorgabe), (0, vorgabe), ("", vorgabe), (None, vorgabe), (True, vorgabe), ("1.5", vorgabe), ("quatsch", vorgabe),
                    (45, 45), (" 45 ", 45), (5000, 5000), (99_999_999, fristen.LESEN_BIS)):
        wert(schluessel, w)
        assert fristen.tage(schluessel) == soll, w
        datetime.now(timezone.utc) - timedelta(days=fristen.tage(schluessel))      # rechnet ohne OverflowError


@pytest.mark.parametrize("schluessel", SCHLUESSEL)
def test_speichern_weist_ab_statt_still_zu_ersetzen(schluessel):
    bis = fristen.WERTE[schluessel][1]
    for w in (-5, 0, "", None, True, "1.5", "1e3", "-5", bis + 1, 99_999_999):
        with pytest.raises(ValueError, match=f"von 1 bis {bis}"):
            fristen.pruefen({schluessel: w})
    clean = {schluessel: " 7 "}
    fristen.pruefen(clean)
    assert clean == {schluessel: 7}


def test_route_speichert_nichts_und_nennt_den_bereich(wert):
    from fastapi.testclient import TestClient
    from webui.app import app
    from webui.deps import _require_admin
    app.dependency_overrides[_require_admin] = lambda: "admin"
    try:
        r = TestClient(app).post("/settings", json={"LOG_RETENTION_DAYS": "-5", "LOG_LEVEL": "DEBUG"})
    finally:
        app.dependency_overrides.pop(_require_admin, None)
    assert r.status_code == 400 and "Log-Aufbewahrung" in r.json()["error"]
    assert settings_store.get("LOG_RETENTION_DAYS") == 30 and settings_store.get("LOG_LEVEL") != "DEBUG"


# ── Je Schlüssel: Das Löschen selbst, mit schon gespeichertem unbrauchbarem Wert ─────────────────

@pytest.fixture
def mailprotokoll(monkeypatch, tmp_path):
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "mail_audit.db")
    mail_audit.init_db()
    for aktion in ("signed", "smime_encrypted"):
        mail_audit.log_event(sender="a@firma.at", recipients=["b@firma.at"], subject="s", message_id=aktion, action=aktion)

    def anzahl():
        with mail_audit._conn() as c:
            return c.execute("SELECT COUNT(*) FROM mail_log").fetchone()[0]
    return anzahl


@pytest.mark.parametrize("schluessel", ["LOG_RETENTION_DAYS", "KRYPTO_LOG_RETENTION_DAYS"])
@pytest.mark.parametrize("zahl", [-5, 99_999_999])
def test_start_leert_das_mailprotokoll_nicht(wert, mailprotokoll, monkeypatch, schluessel, zahl):
    """Beide Fristen negativ bzw. übergroß: Das Aufräumen beim Start behält frische Zeilen und läuft durch."""
    wert("LOG_RETENTION_DAYS", zahl)
    wert(schluessel, zahl)
    mail_audit.prune_old_events(retention_days=fristen.tage("LOG_RETENTION_DAYS"),
                                langzeit_days=fristen.tage("KRYPTO_LOG_RETENTION_DAYS"))
    assert mailprotokoll() == 2


@pytest.mark.parametrize("zahl", [-5, 99_999_999])
def test_technisches_protokoll_bleibt(wert, monkeypatch, tmp_path, zahl):
    monkeypatch.setattr(log_manager, "LOG_DIR", tmp_path)
    datei = tmp_path / log_manager._LOG_FILENAME
    datei.write_text("Zeile\n")
    wert("LOG_RETENTION_DAYS", zahl)
    log_manager._cleanup(fristen.tage("LOG_RETENTION_DAYS"))
    assert datei.exists()


@pytest.mark.parametrize("zahl", [-5, 99_999_999])
def test_aenderungsprotokoll_bleibt(wert, monkeypatch, tmp_path, zahl):
    monkeypatch.setattr(aenderungsprotokoll, "_datei", getattr(aenderungsprotokoll, "_datei", None))
    aenderungsprotokoll.einrichten(tmp_path / "aenderungen.db")
    aenderungsprotokoll.merke("Betrieb", "Probe", system="Test")
    wert("AENDERUNGEN_RETENTION_DAYS", zahl)
    aenderungsprotokoll.aufraeumen(fristen.tage("AENDERUNGEN_RETENTION_DAYS"))
    assert len(aenderungsprotokoll.lesen()["zeilen"]) == 1


@pytest.mark.parametrize("zahl", [-5, 99_999_999])
def test_portalnachricht_ist_nicht_sofort_abgelaufen(wert, zahl):
    """Eine sofort abgelaufene Nachricht löscht der nächste Aufräumlauf, bevor der Empfänger sie lesen konnte."""
    wert("SECURE_PORTAL_RETENTION_DAYS", zahl)
    ablauf = datetime.now(timezone.utc) + timedelta(days=portal_store.aufbewahrung_tage())
    assert ablauf > datetime.now(timezone.utc) + timedelta(days=20)


# ── Kein zweiter Weg ─────────────────────────────────────────────────────────

def test_keine_frist_wird_an_fristen_vorbei_gelesen():
    funde = [f"{p.relative_to(APP)}: {m.group(0)}" for p in APP.rglob("*.py")
             if p.name not in ("fristen.py", "settings_store.py")        # Umstellungen brauchen den gespeicherten Wert selbst
             for m in re.finditer(r'get\(\s*["\'](?:%s)["\']' % "|".join(SCHLUESSEL), p.read_text(encoding="utf-8"))]
    assert not funde, "nur über fristen.tage(): " + "; ".join(funde)
    aufrufe = "".join(p.read_text(encoding="utf-8") for p in APP.rglob("*.py"))
    for k in SCHLUESSEL:
        assert f'fristen.tage("{k}")' in aufrufe, k


def test_seiten_schicken_den_eingetippten_wert():
    """`parseInt(…) || 30` machte aus „1.5“ eine 1 und aus einem leeren Feld die Vorgabe, gemeldet als „gespeichert“."""
    text = "".join(p.read_text(encoding="utf-8") for p in (APP / "webui" / "templates").glob("*.html"))
    for k in SCHLUESSEL:
        assert re.search(rf"{k}: feldWert\(", text), k
