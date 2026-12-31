"""Die Warteschlange verwirft nie still die älteste Mail — sie kann die einzige Kopie sein."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import pytest  # noqa: E402

import held_mails  # noqa: E402
import stats  # noqa: E402

ROH = b"From: a@firma.example\r\nTo: b@extern.example\r\nSubject: x\r\n\r\ntext\r\n"


def _halten(n=1):
    return [held_mails._hold("a@firma.example", ["b@extern.example"], ROH, reason="maintenance")
            for _ in range(n)]


def test_ueber_der_warnschwelle_bleibt_jede_mail_erhalten_und_wird_gezaehlt(monkeypatch):
    monkeypatch.setattr(held_mails, "_WARNSCHWELLE", 5)
    vorher = stats.get().get("held_ueber_schwelle", 0)
    ids = _halten(9)
    vorhanden = {m["id"] for m in held_mails.list_all()}
    assert set(ids) <= vorhanden and len(vorhanden) == 9, "keine Mail darf verschwinden"
    assert stats.get().get("held_ueber_schwelle", 0) - vorher == 4


def test_an_der_harten_grenze_wird_abgelehnt_statt_eine_aeltere_zu_verwerfen(monkeypatch):
    monkeypatch.setattr(held_mails, "_HARTE_GRENZE", 3)
    ids = _halten(3)
    vorher = stats.get().get("held_voll", 0)
    with pytest.raises(held_mails.WarteschlangeVoll):
        _halten(1)
    assert {m["id"] for m in held_mails.list_all()} == set(ids), "die drei bleiben unberührt"
    assert stats.get().get("held_voll", 0) - vorher == 1


def test_voll_grund_bei_anzahl_und_bei_platzmangel(monkeypatch):
    assert held_mails.voll_grund() is None
    monkeypatch.setattr(held_mails, "_HARTE_GRENZE", 2)
    _halten(2)
    assert "Grenze" in held_mails.voll_grund()
    monkeypatch.setattr(held_mails, "_HARTE_GRENZE", 100)
    assert held_mails.voll_grund() is None
    monkeypatch.setattr(held_mails, "_MIN_FREI_BYTES", 10 ** 18)
    assert "Speicherplatz" in held_mails.voll_grund()


@pytest.mark.parametrize("grund", ["anzahl", "platz"])
def test_volle_warteschlange_lehnt_vor_250_mit_451_ab(monkeypatch, grund):
    """Nichts wird angenommen, nichts verarbeitet, nichts zugestellt: Exchange/Absender wiederholt."""
    import asyncio
    import handler
    import reinject
    if grund == "anzahl":
        monkeypatch.setattr(held_mails, "_HARTE_GRENZE", 1)
        _halten(1)
    else:
        monkeypatch.setattr(held_mails, "_MIN_FREI_BYTES", 10 ** 18)
    zugestellt = []
    monkeypatch.setattr(reinject, "send", lambda *a, **k: zugestellt.append(a))
    vorher = stats.get().get("held_voll", 0)

    class _U:
        mail_from, rcpt_tos, content = "a@firma.example", ["b@extern.example"], ROH
    antwort = asyncio.run(handler.SignatureHandler().handle_DATA(None, object(), _U()))
    assert antwort.startswith("451 4.3.1"), antwort
    assert zugestellt == []
    assert stats.get().get("held_voll", 0) - vorher == 1


def test_band_zeigt_fuellstand_ab_der_warnschwelle(monkeypatch):
    from webui import deps
    monkeypatch.setattr(held_mails, "_WARNSCHWELLE", 3)
    _halten(2)
    assert deps._bilanz_gemeldet() is None
    _halten(1)
    stand = deps._bilanz_gemeldet()
    assert stand["voll"] == 3 and stand["voll_max"] == held_mails._HARTE_GRENZE


def test_teilzustellung_kuerzt_die_mail_auf_die_offenen_empfaenger():
    """Wiederholung/Freigabe scheitert nur für einen Empfänger: die übrigen sind angekommen und dürfen
    beim nächsten Versuch nicht noch einmal beliefert werden."""
    import reinject
    mid = held_mails._hold("a@firma.example", ["ok@extern.example", "spaeter@extern.example"], ROH,
                           reason="delivery_failed")
    fehler = reinject.ZustellungFehlgeschlagen("x", ["Spaeter@Extern.example"])
    assert held_mails.nach_teilzustellung_kuerzen(mid, fehler) is True
    assert held_mails.get_raw(mid)[1] == ["spaeter@extern.example"]
    # alle offen / ohne Angabe: nichts kürzen
    assert held_mails.nach_teilzustellung_kuerzen(mid, reinject.ZustellungFehlgeschlagen("x", ["spaeter@extern.example"])) is False
    assert held_mails.nach_teilzustellung_kuerzen(mid, RuntimeError("anderer Fehler")) is False


def _teilablehnung(monkeypatch):
    """Zustellweg: ok@ angenommen, spaeter@ vorläufig (451) abgelehnt."""
    import reinject
    import smtp_senden

    def senden(von, rcpts, inhalt, *a, **k):
        smtp = type("S", (), {"sendmail": lambda self, f, r, c: {"spaeter@extern.example": (451, b"spaeter")}})()
        smtp_senden.senden(smtp, von, rcpts, inhalt, weg="exchange_smtp")
    monkeypatch.setattr(reinject, "_senden", senden)
    monkeypatch.setattr(reinject, "_notfall_ausgerufen", lambda: False)


def test_wiederholung_mit_teilablehnung_beliefert_zugestellte_nicht_erneut(monkeypatch):
    import scheduler
    _teilablehnung(monkeypatch)
    mid = held_mails._hold("a@firma.example", ["ok@extern.example", "spaeter@extern.example"], ROH,
                           reason="delivery_failed")
    monkeypatch.setattr(held_mails, "due_for_retry", lambda now=None: [mid])
    scheduler._retry_held_deliveries()
    assert held_mails.get_raw(mid)[1] == ["spaeter@extern.example"], "ok@ ist zugestellt und darf nicht bleiben"


def test_heisser_pfad_misst_hoechstens_alle_fuenf_sekunden(monkeypatch):
    aufrufe = []
    monkeypatch.setattr(held_mails, "voll_grund", lambda: aufrufe.append(1) or None)
    zeit = [100.0]
    monkeypatch.setattr(held_mails, "_uhr", lambda: zeit[0])
    for _ in range(50):
        held_mails.voll_grund_gemerkt()
    assert len(aufrufe) == 1, "50 Mails in derselben Sekunde: eine Messung"
    zeit[0] += held_mails._VOLL_CACHE_S + 0.1
    held_mails.voll_grund_gemerkt()
    assert len(aufrufe) == 2


def test_wiederholung_mit_endgueltiger_und_vorlaeufiger_ablehnung_laesst_niemanden_ohne_ergebnis(monkeypatch):
    """ok@ angenommen, hart@ endgültig (550), spaeter@ vorläufig (451): hart@ bekommt Ergebnis „abgewiesen“
    samt Meldung an den eigenen Absender, nur spaeter@ bleibt liegen, ok@ wird als zugestellt vermerkt."""
    import ablehnung
    import reinject
    import scheduler
    import smtp_senden

    def senden(von, rcpts, inhalt, *a, **k):
        smtp = type("S", (), {"sendmail": lambda self, f, r, c: {
            "hart@extern.example": (550, b"unbekannt"), "spaeter@extern.example": (451, b"spaeter")}})()
        smtp_senden.senden(smtp, von, rcpts, inhalt, weg="exchange_smtp")
    monkeypatch.setattr(reinject, "_senden", senden)
    monkeypatch.setattr(reinject, "_notfall_ausgerufen", lambda: False)
    meldungen, vermerkt = [], []
    import handler
    monkeypatch.setattr(handler, "_send_ndr", lambda s, m=None, override_body=None, abgelehnt=None:
                        meldungen.append((s, sorted(abgelehnt or {}))))
    monkeypatch.setattr(held_mails, "merke_zugestellt", lambda inhalt, rcpts: vermerkt.append(list(rcpts)))
    audits = []
    import mail_audit
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: audits.append((kw["action"], kw["recipients"])))
    mid = held_mails._hold("a@firma.example",
                           ["ok@extern.example", "hart@extern.example", "spaeter@extern.example"], ROH,
                           reason="delivery_failed")
    monkeypatch.setattr(held_mails, "due_for_retry", lambda now=None: [mid])
    scheduler._retry_held_deliveries()
    assert meldungen == [("a@firma.example", ["hart@extern.example"])], "Meldung an den Absender fehlt"
    assert ("abgewiesen", ["hart@extern.example"]) in audits
    assert vermerkt == [["ok@extern.example"]]
    assert held_mails.get_raw(mid)[1] == ["spaeter@extern.example"]
    assert ablehnung  # Modul vorhanden


def test_wiederholung_nur_endgueltige_ablehnung_meldet_einmal_und_raeumt_auf(monkeypatch):
    import reinject
    import scheduler
    import smtp_senden
    import handler
    import mail_audit

    def senden(von, rcpts, inhalt, *a, **k):
        smtp = type("S", (), {"sendmail": lambda self, f, r, c: {"hart@extern.example": (550, b"unbekannt")}})()
        smtp_senden.senden(smtp, von, rcpts, inhalt, weg="exchange_smtp")
    monkeypatch.setattr(reinject, "_senden", senden)
    monkeypatch.setattr(reinject, "_notfall_ausgerufen", lambda: False)
    meldungen = []
    monkeypatch.setattr(handler, "_send_ndr", lambda s, m=None, override_body=None, abgelehnt=None:
                        meldungen.append(sorted(abgelehnt or {})))
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: None)
    mid = held_mails._hold("a@firma.example", ["ok@extern.example", "hart@extern.example"], ROH,
                           reason="delivery_failed")
    monkeypatch.setattr(held_mails, "due_for_retry", lambda now=None: [mid])
    scheduler._retry_held_deliveries()
    assert meldungen == [["hart@extern.example"]]
    assert held_mails.get_raw(mid) is None, "alle haben ein Ergebnis: die Mail ist erledigt"
