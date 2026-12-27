"""Die Zeile unter „Automatisch erneuern“ nennt die Tage, an denen der Tageslauf wirklich ankündigt und bestellt.

Verglichen wird mit dem Zeitplaner selbst, Tag für Tag bis zum Ablauf. Rechnet eine Seite anders, wird es rot."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

import erneuerung_vorankuendigung as ev  # noqa: E402
import settings_store  # noqa: E402

ADRESSE = "a@x.example"
ABLAUF = datetime.now().replace(hour=12) + timedelta(days=90)


@pytest.fixture
def werte(monkeypatch):
    w = {"CERT_ORDER_DAYS": 14, ev.SCHLUESSEL: {}}
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w[k] if k in w else alt(k, *a, **kw))
    monkeypatch.setattr(settings_store, "force_update", lambda d: w.update(d))
    import einwilligung
    import notification
    monkeypatch.setattr(einwilligung, "liegt_vor", lambda e: None)
    monkeypatch.setattr(notification, "send_renewal_notice_admin", lambda *a: True)
    return w


def _cert(tage, **mehr):
    return {"expiry": ABLAUF.strftime("%d.%m.%Y"), "days_left": tage, **mehr}


def _lauf_bis_zur_bestellung(tage):
    """(Resttage bei der Ankündigung | None, bei der Bestellung), nach der Regel des Tageslaufs."""
    angekuendigt = None
    for rest in range(tage, -1, -1):
        was = ev.schritt(ADRESSE, _cert(rest))
        if was == "bestellen":
            return angekuendigt, rest
        if was == "ankuendigen":
            assert angekuendigt is None, "zweimal angekündigt"
            ev.ankuendigen(ADRESSE, _cert(rest), "CASTLE", settings_store.get("CERT_ORDER_DAYS"))
            angekuendigt = rest
    raise AssertionError("nie bestellt")


def _tag(rest):
    return (ABLAUF - timedelta(days=rest)).strftime("%d.%m.%Y")


@pytest.mark.parametrize("frist", [14, 5, 1, 40])
@pytest.mark.parametrize("tage", [90, 55, 54, 29, 28, 20, 15, 14, 3, 1, 0])
def test_plan_wie_der_tageslauf(werte, tage, frist):
    werte["CERT_ORDER_DAYS"] = frist
    plan = ev.plan(ADRESSE, _cert(tage))
    ankuendigung, bestellung = _lauf_bis_zur_bestellung(tage)
    assert plan == {"ankuendigung": "" if ankuendigung is None else "naechster_lauf" if ankuendigung == tage else _tag(ankuendigung),
                    "bestellung": "sofort" if bestellung == tage else _tag(bestellung), "bestellt": ""}


def test_nach_der_ankuendigung(werte):
    ev.ankuendigen(ADRESSE, _cert(20), "CASTLE", 14)
    assert ev.plan(ADRESSE, _cert(18)) == {"ankuendigung": "erfolgt", "bestellung": _tag(14), "bestellt": ""}


def test_nach_der_bestellung(werte):
    ev.versuch_vermerken(ADRESSE, _cert(3))
    ev.bestellt(ADRESSE)
    assert ev.plan(ADRESSE, _cert(3))["bestellt"] == datetime.now().strftime("%d.%m.%Y")


def test_ankuendigung_eines_frueheren_zertifikats_zaehlt_nicht(werte):
    ev.ankuendigen(ADRESSE, {"expiry": "01.01.2020"}, "CASTLE", 14)
    assert ev.plan(ADRESSE, _cert(90))["ankuendigung"] == _tag(28)


def test_widerrufen_wird_ohne_ankuendigung_bestellt(werte):
    ev.ankuendigen(ADRESSE, _cert(20), "CASTLE", 14)
    c = _cert(90, widerrufen=True)
    assert ev.schritt(ADRESSE, c) == "bestellen" and ev.plan(ADRESSE, c)["bestellung"] == "sofort"
