"""Ein laufender Postfachabruf darf niemanden aufhalten, der nur nachschlägt.

Ohne Verbindung zu Microsoft dauert er Minuten. Die Mailverarbeitung schlägt je Mail nach, ob ein Empfänger intern ist."""
import json
import threading
import time

import pytest

import exo_mailboxes as em
import smtp_acl

ALT = [{"primary": "alt@firma.at", "addresses": ["alt@firma.at"], "type": "UserMailbox", "guid": "1"}]
NEU = [{"primary": "neu@firma.at", "addresses": ["neu@firma.at"], "type": "UserMailbox", "guid": "2"}]


@pytest.fixture
def abruf(monkeypatch):
    """Abruf, der hängt, bis `frei` gesetzt ist; `ergebnis` bestimmt, was er liefert."""
    class A:
        laeuft, frei, zahl, ergebnis = threading.Event(), threading.Event(), 0, NEU
    a = A()

    def holen():
        a.zahl += 1
        a.laeuft.set()
        assert a.frei.wait(10)
        return list(a.ergebnis)
    monkeypatch.setattr(em, "fetch_mailboxes", holen)
    monkeypatch.setattr(em, "_cache", list(ALT))
    monkeypatch.setattr(em, "_cache_ts", em._ABGELAUFEN)
    monkeypatch.setattr(em, "_fehl_ts", 0.0)
    yield a
    a.frei.set()


def _faden(f, *arg):
    erg = []
    t = threading.Thread(target=lambda: erg.append(f(*arg)), daemon=True)
    t.start()
    return t, erg


def _sofort(f, *arg):
    t, erg = _faden(f, *arg)
    t.join(2)
    assert not t.is_alive(), f"{f.__name__} wartet auf den laufenden Abruf"
    return erg[0]


def test_nachschlagen_wartet_nicht_auf_den_abruf(abruf):
    t, _ = _faden(em.list_mailboxes, True)
    assert abruf.laeuft.wait(5)
    assert _sofort(em.known_addresses) == {"alt@firma.at"}
    for f in (em.ist_geteilt, em.ist_hybrid, em.anzeigename, em.hauptadresse, em.resolve_guid):
        _sofort(f, "alt@firma.at")
    _sofort(em.invalidate)
    assert _sofort(em.list_mailboxes) == ALT, "die Oberfläche zeigt so lange den alten Stand"
    abruf.frei.set(); t.join(5)
    assert abruf.zahl == 1 and em.known_addresses() == {"neu@firma.at"}


def test_ohne_stand_holt_nur_einer(abruf, monkeypatch):
    monkeypatch.setattr(em, "_cache", [])
    faeden = [_faden(em.list_mailboxes) for _ in range(5)]
    assert abruf.laeuft.wait(5)
    time.sleep(0.2)
    abruf.frei.set()
    for t, _ in faeden:
        t.join(5)
    assert abruf.zahl == 1 and all(erg == [NEU] for _, erg in faeden)


@pytest.mark.parametrize("force", [False, True])
def test_wartende_versuchen_es_nach_einem_fehlschlag_nicht_alle_erneut(abruf, monkeypatch, force):
    monkeypatch.setattr(em, "_cache", [])
    abruf.ergebnis = []
    faeden = [_faden(em.list_mailboxes, force)]
    assert abruf.laeuft.wait(5)
    faeden += [_faden(em.list_mailboxes, force) for _ in range(4)]
    time.sleep(0.2)
    abruf.frei.set()
    for t, _ in faeden:
        t.join(5)
    assert abruf.zahl == 1 and all(erg == [[]] for _, erg in faeden)
    em.list_mailboxes()
    assert abruf.zahl == 1, "ohne Stand gilt eine kurze Pause"
    em.list_mailboxes(True)
    assert abruf.zahl == 2, "der Knopf „Aktualisieren“ fragt immer"
    monkeypatch.setattr(em, "_fehl_ts", time.monotonic() - em.FEHL_PAUSE_LEER_S - 1)
    em.list_mailboxes()
    assert abruf.zahl == 3


def test_waehrend_des_abrufs_verworfen_gilt_danach_nicht_als_frisch(abruf):
    """Postfach angelegt, während ein Abruf lief: Sein Ergebnis kennt es vielleicht noch nicht."""
    t, _ = _faden(em.list_mailboxes, True)
    assert abruf.laeuft.wait(5)
    em.invalidate_cache()
    abruf.frei.set(); t.join(5)
    em.list_mailboxes()
    assert abruf.zahl == 2


def test_nach_ausnahme_ist_die_sperre_wieder_frei(monkeypatch, abruf):
    def kaputt():
        raise RuntimeError("x")
    monkeypatch.setattr(em, "fetch_mailboxes", kaputt)
    with pytest.raises(RuntimeError):
        em.list_mailboxes(True)
    monkeypatch.setattr(em, "fetch_mailboxes", lambda: NEU)
    assert _sofort(em.list_mailboxes, True) == NEU


def test_adressbereiche_erst_laden_dann_erneuern(tmp_path, monkeypatch, caplog):
    datei = tmp_path / "b.json"
    datei.write_text(json.dumps(["10.99.0.0/24", "10.98.0.0/24"]))
    monkeypatch.setattr(smtp_acl, "_CACHE_FILE", datei)
    monkeypatch.setattr(smtp_acl, "_networks", [])
    monkeypatch.setattr(smtp_acl, "_loaded", False)

    def kein_netz(*a, **k):
        raise OSError("kein Netz")
    monkeypatch.setattr(smtp_acl.httpx, "get", kein_netz)
    assert smtp_acl.refresh() == 2
    assert "keeping existing 2 ranges" in caplog.text
