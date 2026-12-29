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
    monkeypatch.setattr(em, "_stand_schreiben", lambda e: None)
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


@pytest.fixture
def platte(tmp_path, monkeypatch):
    """Ein Neustart: Speicher leer, Datei bleibt."""
    import settings_store
    monkeypatch.setattr(em, "_STAND_DATEI", tmp_path / "liste.json")
    monkeypatch.setitem(settings_store._data, "TENANT_DOMAIN", "firma.onmicrosoft.com")

    def neustart():
        monkeypatch.setattr(em, "_cache", [])
        monkeypatch.setattr(em, "_cache_ts", 0.0)
        monkeypatch.setattr(em, "_fehl_ts", 0.0)
    neustart()
    monkeypatch.setattr(em, "fetch_mailboxes", lambda: list(ALT))
    em.list_mailboxes(True)
    neustart()
    return neustart


def test_nach_dem_neustart_ohne_microsoft_nimmt_das_relay_post_an(platte, monkeypatch):
    import relay_hosts
    import settings_store
    import smtp_relay
    monkeypatch.setitem(settings_store._data, "REINJECT_MODE", "smtp")
    monkeypatch.setattr(relay_hosts, "host", lambda ip: {"extern": 0})
    monkeypatch.setattr(em, "fetch_mailboxes", lambda: [])
    assert smtp_relay.pruefe("drucker@firma.at", ["alt@firma.at"], "10.99.0.5")[0] is False
    assert em.stand_laden() == 1
    em.list_mailboxes(True)
    assert smtp_relay.pruefe("drucker@firma.at", ["alt@firma.at"], "10.99.0.5")[0] is True
    assert smtp_relay.pruefe("drucker@firma.at", ["fremd@example.net"], "10.99.0.5")[0] is False


def test_gespeicherter_stand_wird_beim_naechsten_abruf_ersetzt(platte, monkeypatch):
    assert em.stand_laden() == 1
    monkeypatch.setattr(em, "fetch_mailboxes", lambda: list(NEU))
    assert em.list_mailboxes() == NEU, "gilt als abgelaufen"
    platte()
    em.stand_laden()
    assert em.known_addresses() == {"neu@firma.at"}


def test_datei_nur_fuer_den_dienst_lesbar_und_nur_fuer_denselben_tenant(platte, monkeypatch):
    import settings_store
    assert em._STAND_DATEI.stat().st_mode & 0o777 == 0o600
    monkeypatch.setitem(settings_store._data, "TENANT_DOMAIN", "andere.onmicrosoft.com")
    assert em.stand_laden() == 0 and em.known_addresses() == set()


@pytest.mark.parametrize("inhalt", ["", "[]", "{", '{"tenant": "firma.onmicrosoft.com", "postfaecher": null}'])
def test_kaputte_datei_verhindert_den_start_nicht(platte, inhalt):
    em._STAND_DATEI.write_text(inhalt)
    assert em.stand_laden() == 0


def test_gescheiterter_abruf_ueberschreibt_die_datei_nicht(platte, monkeypatch):
    monkeypatch.setattr(em, "fetch_mailboxes", lambda: [])
    em.list_mailboxes(True)
    assert em.stand_laden() == 1


def test_start_laedt_vor_dem_listener():
    from pathlib import Path
    quelle = (Path(em.__file__).parent / "main.py").read_text(encoding="utf-8")
    haupt = quelle[quelle.index("def main() -> None:"):]
    assert haupt.index("exo_mailboxes.stand_laden()") < haupt.index("scheduler.start()") < haupt.index("asyncio.run(")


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
