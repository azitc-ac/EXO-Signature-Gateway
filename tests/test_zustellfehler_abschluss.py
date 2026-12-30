"""Eine Mail aus dem Fallnetz (Zustellfehler), die später zugestellt wird, schließt ihren Fehler im Mail-Protokoll ab.

Das Gateway nimmt die Mail an (Exchange bekommt 250), legt sie bei einem vorübergehenden Zielfehler (etwa 451) in die
Warteschlange und stellt sie später zu. Die Zeile „Zustellfehler“ allein ließe den Admin eine zugestellte Mail für
verloren halten; deshalb folgt bei Erfolg die Zeile `verzoegert_zugestellt` — beim automatischen Nachstellen wie bei
der Freigabe in der Oberfläche."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import held_mails
import mail_audit

MAIL = (b"From: johanna@firma.example\r\nTo: adele@firma.example\r\nSubject: Quartalsbericht\r\n"
        b"Message-ID: <abc@firma.example>\r\n\r\nText\r\n")


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(held_mails, "_HELD_DIR", tmp_path / "held")
    (tmp_path / "held").mkdir()
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "audit.db")
    mail_audit.init_db()
    return tmp_path


def _faellig(mail_id):
    p = held_mails._HELD_DIR / f"{mail_id}.json"
    d = json.loads(p.read_text())
    d["next_retry"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    p.write_text(json.dumps(d))


def _zeilen():
    return mail_audit.query_events(action="verzoegert_zugestellt")


def test_nachgestellte_mail_schliesst_den_fehler_ab(umgebung, monkeypatch):
    import reinject
    import scheduler
    mid = held_mails.hold("johanna@firma.example", ["adele@firma.example"], MAIL, reason="delivery_failed")
    _faellig(mid)
    monkeypatch.setattr(reinject, "send", lambda *a, **kw: None)
    scheduler._retry_held_deliveries()
    (z,) = _zeilen()
    assert z["message_id"] == "<abc@firma.example>" and z["subject"] == "Quartalsbericht"
    assert z["sender"] == "johanna@firma.example" and "adele@firma.example" in str(z["recipients"])
    assert held_mails.get_raw(mid) is None            # und die Mail ist aus der Warteschlange


def test_abschlusszeile_auch_wenn_die_zustellung_die_kopie_selbst_austraegt(umgebung, monkeypatch, caplog):
    """So läuft es echt: `reinject.send` merkt die Zustellung und trägt gleiche Kopien aus, bevor der Takt sie abschließt."""
    import reinject
    import scheduler
    mail = MAIL.replace(b"\r\n\r\n", b"\r\nDate: Wed, 30 Dec 2026 15:27:45 +0100\r\n\r\n", 1)
    mid = held_mails.hold("johanna@firma.example", ["adele@firma.example"], mail, reason="delivery_failed")
    _faellig(mid)
    monkeypatch.setattr(reinject, "send", lambda *a, **kw: held_mails.merke_zugestellt(mail, ["adele@firma.example"]))
    scheduler._retry_held_deliveries()
    assert len(_zeilen()) == 1, "genau eine Zeile"
    assert held_mails.get_raw(mid) is None and "fehlgeschlagen" not in caplog.text


def test_gescheiterte_wiederholung_schreibt_keine_abschlusszeile(umgebung, monkeypatch):
    """Gegenprobe: Solange die Zustellung scheitert, bleibt es beim Fehler."""
    import reinject
    import scheduler
    mid = held_mails.hold("johanna@firma.example", ["adele@firma.example"], MAIL, reason="delivery_failed")
    _faellig(mid)

    def _fehl(*a, **kw):
        raise RuntimeError("451 4.3.2 Temporary server error")
    monkeypatch.setattr(reinject, "send", _fehl)
    scheduler._retry_held_deliveries()
    assert _zeilen() == []
    assert held_mails.get_raw(mid) is not None


def test_andere_gruende_sind_kein_zustellfehler(umgebung):
    """Gegenprobe: Wartungs- oder Schleifen-Haltung bekommt keine Abschlusszeile."""
    mid = held_mails.hold("johanna@firma.example", ["adele@firma.example"], MAIL, reason="maintenance")
    held_mails.zustellung_protokollieren(mid)
    assert _zeilen() == []


def test_freigabe_in_der_oberflaeche_ruft_den_abschluss():
    """Beide Wege, auf denen eine Fallnetz-Mail zugestellt wird, tragen die Zeile nach."""
    wurzel = Path(__file__).resolve().parent.parent / "app"
    for datei in ("scheduler.py", "webui/routen/betrieb.py"):
        text = (wurzel / datei).read_text(encoding="utf-8")
        assert "zustellung_protokollieren(mail_id)" in text, datei
