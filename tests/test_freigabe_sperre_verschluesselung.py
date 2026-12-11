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


# ── „Neu verarbeiten“ und die Sperre bei vermuteter Schleife ────────────────

@pytest.fixture
def handler_spion(monkeypatch):
    import handler
    aufrufe = {"antwort": "250 OK", "umschlaege": []}

    async def handle_DATA(self, server, session, envelope):
        aufrufe["umschlaege"].append((session, envelope.mail_from, list(envelope.rcpt_tos), envelope.content))
        return aufrufe["antwort"]
    monkeypatch.setattr(handler.SignatureHandler, "handle_DATA", handle_DATA)
    return aufrufe


def _halten(grund="bilanz_luecke", verlangt=True):
    import held_mails
    return held_mails.hold("a@firma.example", ["b@extern.example"], ROH, reason=grund,
                           verschluesselung_verlangt=verlangt)


def test_neu_verarbeiten_schickt_das_original_durch_den_handler_und_raeumt_auf(klient, handler_spion):
    import held_mails
    c, gesendet = klient
    mid = _halten()
    r = c.post(f"/api/maintenance/mails/{mid}/reprocess")
    assert r.status_code == 200, r.text
    (sitzung, von, an, inhalt), = handler_spion["umschlaege"]
    assert (von, an, inhalt) == ("a@firma.example", ["b@extern.example"], ROH)
    assert sitzung.notbetrieb_intern and sitzung.peer is None
    assert gesendet == [], "nie roh zustellen"
    assert held_mails.get_raw(mid) is None, "erledigte Mail muss aus der Warteschlange"


def test_neu_verarbeiten_abgelehnt_laesst_die_mail_liegen(klient, handler_spion):
    import held_mails
    c, _ = klient
    handler_spion["antwort"] = "554 5.7.1 Access denied"
    mid = _halten()
    r = c.post(f"/api/maintenance/mails/{mid}/reprocess")
    assert r.status_code == 502
    assert held_mails.get_raw(mid) is not None


def test_neu_verarbeiten_nur_fuer_gesperrte_mails(klient, handler_spion):
    c, _ = klient
    mid = _halten(verlangt=False)
    assert c.post(f"/api/maintenance/mails/{mid}/reprocess").status_code == 409
    assert handler_spion["umschlaege"] == []


def test_schleife_mit_verlangter_verschluesselung_nur_loeschen(klient, handler_spion):
    import held_mails
    c, gesendet = klient
    mid = _halten("schleife_vermutet", verlangt=True)
    r1 = c.post(f"/api/maintenance/mails/{mid}/release")
    r2 = c.post(f"/api/maintenance/mails/{mid}/reprocess")
    assert (r1.status_code, r2.status_code) == (409, 409)
    assert "Nur Löschen" in r1.json()["error"]
    assert gesendet == [] and handler_spion["umschlaege"] == []
    eintrag = [m for m in held_mails.list_all() if m["id"] == mid][0]
    assert eintrag["gesperrt"] and not eintrag["neu_verarbeiten"]


def test_schleife_ohne_verschluesselung_darf_freigegeben_werden(klient, handler_spion):
    c, gesendet = klient
    mid = _halten("schleife_vermutet", verlangt=False)
    assert c.post(f"/api/maintenance/mails/{mid}/release").status_code == 200
    assert len(gesendet) == 1


def test_liste_zeigt_neu_verarbeiten_nur_bei_gesperrten():
    import held_mails
    a, b = _halten(), _halten(verlangt=False)
    stand = {m["id"]: m for m in held_mails.list_all()}
    assert stand[a]["gesperrt"] and stand[a]["neu_verarbeiten"]
    assert not stand[b]["gesperrt"] and not stand[b]["neu_verarbeiten"]
