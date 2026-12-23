"""Fallnetz: nach Verarbeitung/Entschlüsselung unzustellbare Post landet in der
Warteschlange (Grund „delivery_failed") statt verloren zu gehen — und der
Aufrufer wirft NICHT, sodass Exchange 250 OK bekommt (kein NDR, keine Dublette).
"""
from pathlib import Path

import held_mails
import reinject
import settings_store
import stats

_TPL = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"


def test_held_reason_und_count_nach_grund(tmp_path, monkeypatch):
    monkeypatch.setattr(held_mails, "_HELD_DIR", tmp_path)
    held_mails.hold("a@x.example", ["b@x.example"], b"From: a@x.example\r\n\r\nx", reason="delivery_failed")
    held_mails.hold("c@x.example", ["d@x.example"], b"From: c@x.example\r\n\r\ny")  # default = maintenance
    assert held_mails.count() == 2
    assert held_mails.count("delivery_failed") == 1
    assert held_mails.count("maintenance") == 1
    assert sorted(m["reason"] for m in held_mails.list_all()) == ["delivery_failed", "maintenance"]


def test_smtp_zustellfehler_wird_eingereiht_nicht_geworfen(monkeypatch):
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a: "smtp" if k == "REINJECT_MODE" else None)

    def boom(*a, **k):
        raise RuntimeError("smarthost down")
    monkeypatch.setattr(reinject, "_send_smtp", boom)

    cap = {}
    monkeypatch.setattr(held_mails, "hold",
                        lambda s, r, b, processed_msg=None, reason="maintenance":
                        cap.update(reason=reason, to=list(r)) or "id1")
    monkeypatch.setattr(stats, "increment", lambda *a, **k: None)

    # darf NICHT werfen
    reinject.send("a@x.example", ["b@x.example"], b"From: a@x.example\r\nTo: b@x.example\r\n\r\nbody")
    assert cap.get("reason") == "delivery_failed"
    assert cap.get("to") == ["b@x.example"]


def test_manueller_retry_wirft_statt_neu_einzureihen(monkeypatch):
    """queue_on_failure=False (Release-Route): erneuter Fehlschlag wirft, reiht
    NICHT neu ein — die Freigabe meldet ehrlich Fehler, Mail bleibt in der Queue."""
    import pytest
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a: "smtp" if k == "REINJECT_MODE" else None)
    monkeypatch.setattr(reinject, "_send_smtp",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    called = {"hold": False}
    monkeypatch.setattr(held_mails, "hold",
                        lambda *a, **k: called.update(hold=True) or "id")
    monkeypatch.setattr(stats, "increment", lambda *a, **k: None)
    with pytest.raises(RuntimeError):
        reinject.send("a@x.example", ["b@x.example"],
                      b"From: a@x.example\r\nTo: b@x.example\r\n\r\nbody", queue_on_failure=False)
    assert called["hold"] is False


# ── UI-Sichtbarkeit: Zustellfehler-Mails dürfen NICHT am Wartungsmodus hängen ──
# (Wäre die Warteschlange nur bei aktivem Wartungsmodus sichtbar, wüchsen
#  Zustellfehler-Mails unbemerkt an.)

def test_advanced_queue_nicht_allein_am_wartungsmodus():
    s = (_TPL / "warteschlange.html").read_text()
    # Queue wird beim Laden IMMER geholt, nicht nur wenn der Modus an ist.
    assert "if (_initialMode) window.loadHeldMails()" not in s
    # Die Karte steht immer da, unabhängig von Modus und Zahl der Mails.
    karte = s[s.index('id="warteschlange"') - 60:s.index('id="held-mails-table"') + 60]
    assert "display:none" not in karte and "{% if" not in karte


def test_dashboard_unterscheidet_zustellfehler_von_wartung():
    s = (_TPL / "dashboard.html").read_text()
    assert "delivery_failed_count" in s          # getrennte Zahl wird genutzt
    # eigenes, wartungsmodus-unabhängiges Band — seit v1.10.87 auf jeder Seite
    assert 'id="warteschlange-banner"' in (_TPL / "_betriebsbaender.html").read_text()
    # der pauschale Alt-Text darf nicht zurückkehren
    assert "held + ' Mail" not in s
