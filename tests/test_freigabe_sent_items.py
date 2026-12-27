"""Freigabe aus dem Wartungsmodus räumt „Gesendete Elemente" auf.

Der normale Weg plant nach jeder verarbeiteten Mail eine Aufräumung ein, die
genau ein gesendetes Element übrig lässt. Die Freigabe muss das ebenso tun,
nicht nur `reinject.send()` rufen — sonst steht eine Mail an zwei Empfänger,
die Exchange in zwei Vorgänge teilt und die im Wartungsmodus einzeln
freigegeben werden, mehrfach in den gesendeten Elementen (Original, Fassung per
Graph `sendMail`, Fassung per SMTP).

Die Gegenrichtung ist hier genauso wichtig: Bei einer VERSCHLÜSSELTEN Mail
darf nicht aufgeräumt werden. Der Aufräumer behält die jüngste Fassung — das
wäre die Chiffre, und der Absender könnte seine eigene gesendete Mail nicht
mehr lesen.
"""
import pytest

pytest.importorskip("starlette.testclient", reason="httpx wird für TestClient benötigt")


def _mail(mid: str = "<abc@example.org>", verschluesselt: bool = False) -> bytes:
    if verschluesselt:
        # Verschlüsselt IN EINER HÜLLE, mit lesbarem Hinweistext davor.
        #
        # Die reine `application/pkcs7-mime`-Form taugt als Prüfung NICHT: Dort
        # findet `extract_html()` ohnehin nichts, die Aufräumung unterbliebe
        # also auch ohne den Schutz — der Test wäre aus dem falschen Grund
        # grün; ein Gegentest mit entferntem Schutz bliebe grün. Diese Form ist
        # der Fall, den nur der Schutz abfängt.
        return (
            f"From: erika@example.org\r\nTo: extern@example.com\r\n"
            f"Subject: Geheim\r\nMessage-ID: {mid}\r\n"
            'Content-Type: multipart/mixed; boundary="G"\r\n\r\n'
            "--G\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
            "<html><body><p>Diese Nachricht ist verschlüsselt.</p></body></html>\r\n"
            "--G\r\n"
            'Content-Type: application/pkcs7-mime; smime-type=enveloped-data; '
            'name="smime.p7m"\r\nContent-Transfer-Encoding: base64\r\n\r\n'
            "MIIBxyz==\r\n--G--\r\n"
        ).encode()
    return (
        f"From: erika@example.org\r\nTo: extern@example.com\r\n"
        f"Subject: Rechnung\r\nMessage-ID: {mid}\r\n"
        f"Content-Type: text/html; charset=utf-8\r\n\r\n"
        f"<html><body><p>Guten Tag</p></body></html>\r\n"
    ).encode()


@pytest.fixture
def freigabe(monkeypatch):
    """Klient + Aufzeichnung der geplanten Aufräumungen."""
    from starlette.testclient import TestClient
    import handler
    import held_mails
    import reinject
    import settings_store
    from webui import app as wa

    geplant = []

    async def merken(sender, mid, html, subject="", to_recipients=None, replace_all=False,
                     rumpf_art="html", original_ergaenzen=False):
        geplant.append({"sender": sender, "mid": mid, "html": html, "subject": subject,
                        "replace_all": replace_all, "rumpf_art": rumpf_art, "ergaenzen": original_ergaenzen})

    monkeypatch.setattr(handler, "_cleanup_sent_item", merken)
    # Das Fenster von _is_first_for_mid ist modulweit — sonst faerbte ein Test
    # den naechsten ein.
    handler._processed_mids.clear()
    monkeypatch.setattr(reinject, "send", lambda *a, **k: None)
    monkeypatch.setattr(held_mails, "delete", lambda mail_id: True)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: True if k == "SENT_ITEMS_UPDATE" else None)

    def stelle_bereit(roh: bytes, empfaenger=None):
        monkeypatch.setattr(held_mails, "get_raw",
                            lambda mail_id: ("erika@example.org",
                                             empfaenger or ["extern@example.com"], roh))

    wa.app.dependency_overrides[wa._require_admin] = lambda: "testadmin"
    with TestClient(wa.app) as c:
        yield c, geplant, stelle_bereit
    wa.app.dependency_overrides.clear()


def test_freigabe_plant_die_aufraeumung(freigabe):
    c, geplant, bereit = freigabe
    bereit(_mail())
    r = c.post("/api/maintenance/mails/m1/release")
    assert r.status_code == 200, r.text
    assert len(geplant) == 1, "keine Aufräumung geplant — Duplikate bleiben stehen"
    assert geplant[0]["mid"] == "<abc@example.org>"
    assert geplant[0]["replace_all"] is False
    assert "Guten Tag" in geplant[0]["html"]


def test_zweiter_vorgang_derselben_mail_raeumt_nicht_erneut(freigabe):
    """Exchange teilt eine Mail an mehrere Empfänger in getrennte Vorgänge.
    Beide werden freigegeben — aufgeräumt wird trotzdem nur einmal."""
    c, geplant, bereit = freigabe
    bereit(_mail())
    c.post("/api/maintenance/mails/m1/release")
    c.post("/api/maintenance/mails/m2/release")
    assert len(geplant) == 1, f"{len(geplant)} Aufräumungen für dieselbe Nachricht"


def test_verschluesselte_mail_wird_nicht_angetastet(freigabe):
    """Sonst bliebe die Chiffre stehen und der Klartext verschwände."""
    c, geplant, bereit = freigabe
    bereit(_mail(mid="<geheim@example.org>", verschluesselt=True))
    r = c.post("/api/maintenance/mails/m1/release")
    assert r.status_code == 200, r.text
    assert geplant == [], "verschlüsselte Mail wurde zum Aufräumen eingeplant"


def test_ohne_die_einstellung_passiert_nichts(freigabe, monkeypatch):
    """`SENT_ITEMS_UPDATE` aus heisst: Finger weg vom Postfach."""
    import settings_store
    c, geplant, bereit = freigabe
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: None)
    bereit(_mail(mid="<aus@example.org>"))
    r = c.post("/api/maintenance/mails/m1/release")
    assert r.status_code == 200, r.text
    assert geplant == []


def test_nur_text_mail_bleibt_nur_text(freigabe):
    """Auch eine Nur-Text-Mail (ohne HTML-Teil) wird in „Gesendete Elemente“
    nachgebessert."""
    c, geplant, bereit = freigabe
    roh = (b"From: erika@example.org\r\nTo: extern@example.com\r\nSubject: T\r\n"
           b"Message-ID: <txt@example.org>\r\nMIME-Version: 1.0\r\n"
           b"Content-Type: text/plain; charset=utf-8\r\n\r\nGuten Tag\r\n--\r\nSignatur\r\n")
    bereit(roh)
    r = c.post("/api/maintenance/mails/m1/release")
    assert r.status_code == 200, r.text
    assert len(geplant) == 1
    assert geplant[0]["rumpf_art"] == "text"
    assert geplant[0]["html"].startswith("Guten Tag") and "<pre>" not in geplant[0]["html"]


def test_signierte_mail_ergaenzt_das_original_mit_lesbarem_betreff(freigabe):
    from test_gesendete_kopie import _signierte
    c, geplant, bereit = freigabe
    bereit(_signierte().as_bytes())
    assert c.post("/api/maintenance/mails/m1/release").status_code == 200
    (g,) = geplant
    assert g["ergaenzen"] is True and g["subject"] == "Angebot für Sie" and "Hallo" in g["html"]
    bereit(_mail(mid="<ohne@example.org>"))
    c.post("/api/maintenance/mails/m2/release")
    assert geplant[1]["ergaenzen"] is False
