"""Eine unverarbeitet zurückgehaltene Mail, die Verschlüsselung verlangte, wird nie im Klartext freigegeben.

Die Freigabe schickt den gespeicherten Inhalt unverändert hinaus. Wurde das ORIGINAL zurückgehalten (Bilanz-
Lücke), wäre das bei verlangter Verschlüsselung Klartext — mit sichtbarem Auslöser im Betreff. Testdaten
erfunden."""
import pytest

pytest.importorskip("starlette.testclient", reason="httpx wird für TestClient benötigt")

ROH = b"From: a@firma.example\r\nTo: b@extern.example\r\nSubject: Vertrag #enc\r\n\r\nGeheim\r\n"


@pytest.fixture
def klient(monkeypatch):
    from starlette.testclient import TestClient
    import reinject
    from webui import app as wa
    gesendet = []
    monkeypatch.setattr(reinject, "send", lambda *a, **k: gesendet.append(a))
    wa.app.dependency_overrides[wa._require_admin] = lambda: "testadmin"
    with TestClient(wa.app) as c:
        yield c, gesendet
    wa.app.dependency_overrides.clear()


def test_verlangte_verschluesselung_sperrt_die_freigabe(klient):
    import held_mails
    c, gesendet = klient
    mid = held_mails.hold("a@firma.example", ["b@extern.example"], ROH, reason="bilanz_luecke",
                          verschluesselung_verlangt=True)
    r = c.post(f"/api/maintenance/mails/{mid}/release")
    assert r.status_code == 409 and "Klartext" in r.json()["error"]
    assert gesendet == [], "die Mail ging im Klartext hinaus"
    assert held_mails.get_raw(mid) is not None, "gesperrte Mail muss liegen bleiben (Löschen bleibt möglich)"
    assert c.delete(f"/api/maintenance/mails/{mid}").status_code == 200


def test_ohne_verlangte_verschluesselung_bleibt_die_freigabe_moeglich(klient):
    import held_mails
    c, gesendet = klient
    mid = held_mails.hold("a@firma.example", ["b@extern.example"], ROH.replace(b" #enc", b""),
                          reason="bilanz_luecke")
    assert c.post(f"/api/maintenance/mails/{mid}/release").status_code == 200
    assert len(gesendet) == 1
