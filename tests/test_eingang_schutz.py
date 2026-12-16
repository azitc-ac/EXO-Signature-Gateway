"""Dieselbe Nachricht wird nur einmal zugestellt — in jedem Zustellmodus, am gemeinsamen Eingang `reinject.send`.

Eine Wiedereinlieferung nach einem echten Fehlschlag MUSS zugestellt werden (kein Verlust)."""
from __future__ import annotations

import threading
import time

import pytest

import eingang_schutz
import reinject
import stats

ABS = "max@firma.example"
EMPF = ["erika@extern.example"]


def _mail(mid="<m1@firma.example>", datum="Mon, 14 Dec 2026 10:00:00 +0100", netz=""):
    kopf = f"From: {ABS}\r\nTo: {EMPF[0]}\r\nSubject: t\r\n"
    if mid:
        kopf += f"Message-ID: {mid}\r\n"
    if datum:
        kopf += f"Date: {datum}\r\n"
    if netz:
        kopf += f"X-MS-Exchange-CrossTenant-Network-Message-Id: {netz}\r\n"
    return (kopf + "\r\nText\r\n").encode()


@pytest.fixture
def zustellung(monkeypatch):
    """Ersetzt den Zustellweg; zählt Aufrufe, optional langsam oder scheiternd."""
    z = {"aufrufe": 0, "dauer": 0.0, "fehler_bis": 0, "eingereiht": False}
    sperre = threading.Lock()

    def _senden(mail_from, rcpt_tos, content_bytes, force_mime=False, queue_on_failure=True):
        with sperre:
            z["aufrufe"] += 1
            nr = z["aufrufe"]
        time.sleep(z["dauer"])
        if nr <= z["fehler_bis"]:
            raise RuntimeError("Smarthost nicht erreichbar")
        if z["eingereiht"]:
            reinject._eingereiht.get().update(r.lower() for r in rcpt_tos)
        return "smtp"
    monkeypatch.setattr(reinject, "_senden", _senden)
    monkeypatch.setattr(reinject, "_notfall_ausgerufen", lambda: False)
    return z


def _parallel(n, ziel):
    start = threading.Barrier(n)
    erg = [None] * n

    def lauf(i):
        start.wait()
        try:
            erg[i] = ziel(i)
        except Exception as exc:                                    # noqa: BLE001
            erg[i] = exc
    faeden = [threading.Thread(target=lauf, args=(i,)) for i in range(n)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    return erg


def _senden(roh, rcpt=None):
    return reinject.send(ABS, list(rcpt or EMPF), roh, queue_on_failure=False)


def test_fuenf_gleichzeitige_gleiche_nachrichten_eine_zustellung(zustellung):
    zustellung["dauer"] = 0.2
    vorher = stats.get().get("duplikat_unterdrueckt", 0)
    erg = _parallel(5, lambda i: _senden(_mail()))
    assert zustellung["aufrufe"] == 1, zustellung
    assert erg.count("smtp") == 1 and erg.count(None) == 4, erg
    assert stats.get().get("duplikat_unterdrueckt", 0) - vorher == 4


def test_wiederholung_nach_erfolg_im_fenster_ist_duplikat(zustellung):
    assert _senden(_mail()) == "smtp"
    assert _senden(_mail()) is None
    assert zustellung["aufrufe"] == 1


def test_wiedereinlieferung_nach_fehlschlag_wird_zugestellt(zustellung):
    """Der Kern: nach einem echten Fehlschlag ist nichts vorgemerkt, die Wiederholung sendet."""
    zustellung["fehler_bis"] = 1
    with pytest.raises(RuntimeError):
        _senden(_mail())
    assert _senden(_mail()) == "smtp"
    assert zustellung["aufrufe"] == 2


def test_wartende_sendet_selbst_wenn_die_erste_scheitert(zustellung):
    zustellung["dauer"] = 0.2
    zustellung["fehler_bis"] = 1
    erg = _parallel(4, lambda i: _senden(_mail()))
    fehler = [e for e in erg if isinstance(e, Exception)]
    assert len(fehler) == 1                       # die erste scheitert ehrlich
    assert erg.count("smtp") == 1 and erg.count(None) == 2, erg    # eine sendet, der Rest ist Duplikat
    assert zustellung["aufrufe"] == 2


def test_teilweise_eingereiht_ist_keine_vollstaendige_zustellung(zustellung):
    zustellung["eingereiht"] = True               # Empfänger in der Warteschlange: nichts vormerken
    _senden(_mail())
    zustellung["eingereiht"] = False
    assert _senden(_mail()) == "smtp"
    assert zustellung["aufrufe"] == 2


def test_andere_empfaengermenge_ist_unabhaengig(zustellung):
    _senden(_mail(), ["a@extern.example"])
    _senden(_mail(), ["b@extern.example"])
    assert zustellung["aufrufe"] == 2


def test_anderes_datum_ist_unabhaengig(zustellung):
    """Geräte, die jede Mail mit derselben Message-ID schreiben, unterscheiden sich im Date-Kopf."""
    _senden(_mail(datum="Mon, 14 Dec 2026 10:00:00 +0100"))
    _senden(_mail(datum="Mon, 14 Dec 2026 10:05:00 +0100"))
    assert zustellung["aufrufe"] == 2


def test_ohne_message_id_kein_schutz(zustellung):
    _senden(_mail(mid=""))
    _senden(_mail(mid=""))
    assert zustellung["aufrufe"] == 2


def test_nach_dem_fenster_wird_erneut_zugestellt(zustellung, monkeypatch):
    monkeypatch.setattr(eingang_schutz, "FENSTER_S", 0)
    _senden(_mail())
    time.sleep(0.01)
    _senden(_mail())
    assert zustellung["aufrufe"] == 2


def test_neue_kennung_wird_zugestellt_gezaehlt_nicht_geparkt(zustellung, monkeypatch):
    """Ob eine Wiedereinlieferung dieselbe Network-Message-Id trägt, ist nicht belegt: Post mit anderer Kennung
    wird zugestellt (mögliches Doppel), nie geparkt oder verworfen."""
    import held_mails
    geparkt = []
    monkeypatch.setattr(held_mails, "hold", lambda *a, **k: geparkt.append((a, k)))
    vorher = stats.get().get("wiedereinlieferung_neue_kennung", 0)
    _senden(_mail(netz="aaaa-1"))
    assert _senden(_mail(netz="bbbb-2")) == "smtp"
    assert zustellung["aufrufe"] == 2
    assert not geparkt
    assert stats.get().get("wiedereinlieferung_neue_kennung", 0) - vorher == 1


def test_gleiche_oder_fehlende_netzkennung_ist_duplikat(zustellung):
    _senden(_mail(netz="aaaa-1"))
    _senden(_mail(netz="aaaa-1"))
    _senden(_mail(netz=""))
    assert zustellung["aufrufe"] == 1


def test_unterdrueckte_einlieferung_steht_im_mail_protokoll(zustellung, tmp_path, monkeypatch):
    """Jede unterdrückte Doppeleinlieferung bekommt eine eigene Zeile `duplikat_unterdrueckt` (Betreff,
    Message-ID, Empfänger), die erste Zustellung keine."""
    import mail_audit
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "mail_audit.db")
    mail_audit.init_db()
    zustellung["dauer"] = 0.2
    _parallel(5, lambda i: _senden(_mail()))
    zeilen = mail_audit.query_events(action="duplikat_unterdrueckt")
    assert len(zeilen) == 4, zeilen
    assert all(z["message_id"] == "<m1@firma.example>" and z["subject"] == "t"
               and z["sender"] == ABS and EMPF[0] in str(z["recipients"]) for z in zeilen), zeilen
    assert mail_audit.count_events(action="duplikat_unterdrueckt") == 4


# ── Neustart mitten in der Zustellung ────────────────────────────────────────

def test_wiedereinlieferung_nach_neustart_nach_dem_senden_ist_ein_duplikat(zustellung):
    """Das Gateway stirbt, nachdem die Post hinausging, aber bevor Protokoll/Bilanz fertig sind und bevor
    Exchange das 250 bekommt. Exchange liefert ~60 s später erneut ein: nicht noch einmal nach außen."""
    mail = _mail()

    def stirbt_nach_dem_senden(*a, **k):
        zustellung["aufrufe"] += 1
        # Das Weiterreichen ist durch; danach kommt der Prozess nie mehr dazu, etwas festzuhalten.
        return "smtp"
    orig = reinject._senden
    reinject._senden = stirbt_nach_dem_senden
    try:
        class Tod(Exception):
            pass

        def bilanz_tot(*a, **k):
            raise Tod()
        import bilanz
        alt = bilanz.eintragen
        bilanz.eintragen = bilanz_tot
        try:
            with pytest.raises(Tod):
                reinject.send(ABS, EMPF, mail)
        finally:
            bilanz.eintragen = alt
    finally:
        reinject._senden = orig
    assert zustellung["aufrufe"] == 1
    eingang_schutz.neu_starten_fuer_tests()                       # Prozess neu: Speicher leer, Platte bleibt
    reinject._senden = orig                                       # der Zähler der Fixture sieht jedes Senden
    assert reinject.send(ABS, EMPF, mail) is None
    assert zustellung["aufrufe"] == 1, "die Wiedereinlieferung ging ein zweites Mal nach außen"


def test_neustart_waehrend_des_sendens_stellt_zu_und_meldet_den_unklaren_ausgang(zustellung, caplog):
    """Gestorben VOR einer Marke „gesendet“: Ob die Post hinausging, weiß niemand. Unterdrücken könnte sie
    verlieren — also zustellen, zählen und warnen."""
    mail = _mail()
    with eingang_schutz.uebergabe(ABS, EMPF, mail):               # Prozess stirbt innerhalb der Zustellung
        eingang_schutz.neu_starten_fuer_tests()
    reinject.send(ABS, EMPF, mail)
    assert zustellung["aufrufe"] == 1, "unklarer Ausgang darf Post nicht verschlucken"
    assert any("Ausgang der ersten Zustellung unbekannt" in r.message for r in caplog.records)


def test_marke_begonnen_im_selben_prozess_sperrt_nichts(zustellung):
    """Scheitert die erste Zustellung im selben Prozess, bleibt „begonnen“ stehen — die Wiederholung muss trotzdem
    zugestellt werden und gilt nicht als unklar."""
    zustellung["fehler_bis"] = 1
    mail = _mail()
    with pytest.raises(Exception):
        reinject.send(ABS, EMPF, mail, queue_on_failure=False)
    reinject.send(ABS, EMPF, mail)
    assert zustellung["aufrufe"] == 2


def test_schluessel_auf_der_platte_sind_hashwerte(zustellung):
    """Die Einträge hängen an Hashwerten; Angaben für den Nachtrag stehen nur im Wert und nicht mehr nach ihm."""
    import json
    reinject.send(ABS, EMPF, _mail())
    eintraege = json.loads(eingang_schutz._pfad().read_text(encoding="utf-8"))["eintraege"]
    assert all(len(k) == 32 and "@" not in k for k in eintraege)


@pytest.fixture
def audit(monkeypatch, tmp_path):
    import mail_audit
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "audit.db")
    monkeypatch.setattr(mail_audit, "_initialised", False)
    mail_audit.init_db()
    return mail_audit


def _zeilen(audit):
    with audit._lock, audit._conn() as c:
        return [(r["action"], r["message_id"], r["sender"], r["recipients"]) for r in
                c.execute("SELECT action, message_id, sender, recipients FROM mail_log ORDER BY id")]


def test_neustart_nach_dem_senden_vor_dem_eintrag_wird_nachgetragen(zustellung, audit):
    """Die erste Verarbeitung fehlte im Protokoll, wenn das Gateway zwischen Weiterreichen und Eintrag endete;
    die Wiedereinlieferung wurde dann als Duplikat unterdrückt und die Bilanz ging nicht auf."""
    mail = _mail()
    reinject.send(ABS, EMPF, mail)                          # gesendet; der Protokolleintrag kam nie
    eingang_schutz.neu_starten_fuer_tests()
    assert eingang_schutz.nachtragen() == 1
    zeilen = _zeilen(audit)
    assert len(zeilen) == 1 and zeilen[0][0] == "zugestellt_vor_neustart"
    assert zeilen[0][1] == "<m1@firma.example>" and zeilen[0][2] == ABS and "erika@extern.example" in zeilen[0][3]
    assert eingang_schutz.nachtragen() == 0                 # nicht ein zweites Mal
    assert len(_zeilen(audit)) == 1
    reinject.send(ABS, EMPF, mail)                          # Wiedereinlieferung: Duplikat, kein zweiter Versand
    assert zustellung["aufrufe"] == 1


def test_vorhandener_eintrag_wird_nicht_doppelt_nachgetragen(zustellung, audit):
    reinject.send(ABS, EMPF, _mail())
    audit.log_event(sender=ABS, recipients=EMPF, subject="t", message_id="<m1@firma.example>", action="signed")
    eingang_schutz.neu_starten_fuer_tests()
    assert eingang_schutz.nachtragen() == 0
    assert [z[0] for z in _zeilen(audit)] == ["signed"]


def test_unterdruecktes_duplikat_zaehlt_nicht_als_eintrag_der_ersten(zustellung, audit):
    mail = _mail()
    reinject.send(ABS, EMPF, mail)
    reinject.send(ABS, EMPF, mail)                          # Duplikat → duplikat_unterdrueckt im Protokoll
    eingang_schutz.neu_starten_fuer_tests()
    assert eingang_schutz.nachtragen() == 1
    assert sorted(z[0] for z in _zeilen(audit)) == ["duplikat_unterdrueckt", "zugestellt_vor_neustart"]


def test_nach_dem_nachtrag_stehen_keine_angaben_mehr_auf_der_platte(zustellung, audit):
    reinject.send(ABS, EMPF, _mail())
    eingang_schutz.neu_starten_fuer_tests()
    eingang_schutz.nachtragen()
    roh = eingang_schutz._pfad().read_text(encoding="utf-8")
    assert "firma.example" not in roh and "extern.example" not in roh and "m1@" not in roh


def test_alte_eintraege_werden_beim_laden_verworfen(zustellung, monkeypatch):
    mail = _mail()
    reinject.send(ABS, EMPF, mail)
    eingang_schutz.neu_starten_fuer_tests()
    monkeypatch.setattr(eingang_schutz, "FENSTER_S", -1)           # alles abgelaufen
    reinject.send(ABS, EMPF, mail)
    assert zustellung["aufrufe"] == 2


def test_beenden_wartet_auf_laufende_zustellung(zustellung):
    zustellung["dauer"] = 0.6
    t = threading.Thread(target=lambda: reinject.send(ABS, EMPF, _mail()))
    t.start()
    time.sleep(0.2)
    assert eingang_schutz.laufende() == 1
    assert eingang_schutz.warten_auf_laufende(5) == 0
    t.join()


def test_beenden_per_sigterm_und_ausreichende_frist():
    """Als PID 1 ignoriert Python SIGTERM ohne eigenen Handler; Docker tötete dann nach 10 s mitten in der
    Zustellung. main.py muss SIGTERM behandeln und auf laufende Zustellungen warten, und die Frist von Docker
    muss länger sein als diese Wartezeit."""
    import re
    from pathlib import Path
    wurzel = Path(__file__).resolve().parent.parent
    main = (wurzel / "app/main.py").read_text(encoding="utf-8")
    assert "signal.SIGTERM" in main and "warten_auf_laufende" in main
    warten = int(re.search(r"_BEENDEN_WARTEN_S = (\d+)", main).group(1))
    compose = (wurzel / "docker-compose.yml").read_text(encoding="utf-8")
    frist = int(re.search(r"stop_grace_period:\s*(\d+)s", compose).group(1))
    assert frist > warten
