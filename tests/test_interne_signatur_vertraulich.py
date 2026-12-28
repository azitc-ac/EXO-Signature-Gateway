"""Die interne Signatur geht nie an externe Empfänger — auch bearbeitet, doppelt, im Textteil und ohne Köpfe."""
import asyncio
import email
import logging

import pytest

import handler
import mail_processor
import sig_thread
import signature_engine
from test_richtlinienergebnis import ABS, EXTERN, _Sitzung, _Umschlag, anlage  # noqa: F401
from test_umbau_bausteine import HAND, VORLAGE, ZUSATZ, kampagne  # noqa: F401

pytestmark = pytest.mark.usefixtures("gateway_signiert")

INTERN = "<p>Max Muster</p><p>Raum 3.14</p><p>Durchwahl 123</p>"
GEHEIM = ("Raum", "3.14", "Durchwahl", "123")


@pytest.fixture
def firma(kampagne, monkeypatch):  # noqa: F811
    kampagne["TEMPLATE_POLICIES"] = {**kampagne["TEMPLATE_POLICIES"], "intern": "NurIntern"}
    echt = signature_engine.render

    def render(user_data, template_name="", **k):
        return (INTERN, "Max Muster\nRaum 3.14\nDurchwahl 123") if template_name == "NurIntern" else \
            echt(user_data, template_name=template_name, **k)
    monkeypatch.setattr(signature_engine, "render", render)
    monkeypatch.setattr(handler, "_send_ndr", lambda *a, **k: kampagne.setdefault("_ndr", []).append((a, k)))
    return kampagne


def _senden(firma, block, koepfe=None, betreff="Hallo", text=None):
    """(Textteil, HTML) beim Empfänger; None = nicht zugestellt."""
    if koepfe is None:
        koepfe = {VORLAGE: sig_thread.vorlage_kennung("NurIntern")}
    text = mail_processor._strip_to_lines(block) if text is None else text
    kopf = "".join(f"{k}: {v}\r\n" for k, v in koepfe.items())
    roh = (f"From: {ABS}\r\nTo: {EXTERN}\r\nSubject: {betreff}\r\nMessage-ID: <m1@firma.example>\r\n{kopf}MIME-Version: 1.0\r\n"
           f"Content-Type: multipart/alternative; boundary=b\r\n\r\n--b\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nGrüß dich\r\n"
           f"{text}\r\n--b\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<html><body><p>Grüß dich</p>{block}</body></html>\r\n--b--\r\n").encode()
    firma["_zugestellt"].clear()
    asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(ABS, [EXTERN], roh)))
    if not firma["_zugestellt"]:
        return None
    aus = next(a for a in firma["_zugestellt"][-1] if isinstance(a, (bytes, bytearray)))
    teile = {p.get_content_type(): p.get_payload(decode=True).decode("utf-8") for p in email.message_from_bytes(aus).walk()
             if p.get_content_maintype() == "text"}
    return teile["text/plain"], teile["text/html"]


def _sauber(aus, extern=True):
    for teil in aus:
        assert "Grüß dich" in teil and not [g for g in GEHEIM if g in teil], teil
        assert ("StdSig" in teil) is extern, teil


def _block(html=INTERN):
    return mail_processor.markiert(html)


@pytest.mark.parametrize("alt, neu", [
    ("", ""),
    ("Max Muster", "Max Muster MITTENDRIN"),               # eine Zeile verlängert
    ("Durchwahl 123", "Durchwahl 123, ab Mai 456"),        # die Ergänzung hängt an einer internen Angabe
    ("Raum 3.14", "Raum (neu) 3.14"),
    ("<p>Raum 3.14</p>", ""),
    ("</p><p>", " | "),                                    # Client zieht die Zeilen zusammen
])
def test_bearbeitete_interne_signatur_geht_nicht_hinaus(firma, alt, neu):
    _sauber(_senden(firma, _block(INTERN.replace(alt, neu) if alt else INTERN)))


def test_eigener_absatz_bleibt(firma):
    aus = _senden(firma, _block(INTERN.replace("</p>", "</p><p>Bin ab Montag wieder da</p>", 1)))
    _sauber(aus)
    assert all(t.count("Bin ab Montag wieder da") == 1 for t in aus)


@pytest.mark.parametrize("koepfe", [{}, {ZUSATZ: "keine; stand=1; block=0-0"}], ids=["Handy", "älteres Add-in"])
def test_ohne_kopf_entscheidet_der_text(firma, koepfe):
    _sauber(_senden(firma, _block(INTERN.replace("Max Muster", "Max Muster MITTENDRIN")), koepfe))


def test_zwei_stehen_gebliebene_bloecke(firma):
    _sauber(_senden(firma, _block() + _block()))


def test_nosig_haengt_keine_an_und_nimmt_die_interne_heraus(firma):
    _sauber(_senden(firma, _block(), betreff="Hallo #nosig"), extern=False)


def test_von_hand_gewaehlte_externe_signatur_bleibt(firma):
    """Der Kopf der Richtlinie nennt noch die interne, gewählt und eingesetzt ist eine andere."""
    block = _block("<p>Von Hand gewählt</p><p>Vertrieb Wien</p>")
    aus = _senden(firma, block, {VORLAGE: sig_thread.vorlage_kennung("NurIntern"), HAND: sig_thread.vorlage_kennung("Andere")})
    assert "Vertrieb Wien" in aus[1]


def test_nicht_entfernbar_heisst_nicht_gesendet(firma, monkeypatch, caplog):
    monkeypatch.setattr(mail_processor, "interne_signatur_entfernen", lambda *a, **k: False)
    gezaehlt = []
    monkeypatch.setattr(handler.stats, "increment", lambda k: gezaehlt.append(k) if k.startswith("intern_") else None)
    assert _senden(firma, _block()) is None
    assert "Erneut senden" in firma["_ndr"][0][1]["override_body"]
    assert gezaehlt == ["intern_nicht_entfernbar"], "gehäufte Fälle fallen im Tagesbericht auf"
    assert "außerhalb deiner Firma" in firma["_ndr"][0][1]["override_body"] and "nicht gesendet" in caplog.text


def test_protokoll_nennt_verlorene_aenderungen(firma, caplog):
    caplog.set_level(logging.WARNING)
    _senden(firma, _block(INTERN.replace("Max Muster", "Max Muster MITTENDRIN")))
    zeile = next(r.getMessage() for r in caplog.records if "INTERN-KORREKTUR" in r.getMessage())
    assert "Änderungen in ihren Zeilen gehen dabei verloren" in zeile and "MITTENDRIN" not in zeile


@pytest.mark.parametrize("koepfe", [None, {}, {ZUSATZ: "keine; stand=1; block=0-0"}], ids=["Kopf", "Handy", "älteres Add-in"])
@pytest.mark.parametrize("block", [INTERN, INTERN.replace("Max Muster", "Max Muster MITTENDRIN"), INTERN.replace("Raum", "Raum (neu)")])
def test_signatur_nur_vom_addin_die_interne_geht_trotzdem_nicht_hinaus(firma, block, koepfe):
    """Vorgabe neuer Installationen: Das Gateway hängt keine Signatur an, nimmt die interne aber weiter heraus."""
    firma["BAUSTEIN_SIG_GATEWAY"] = False
    aus = _senden(firma, _block(block), koepfe)
    assert aus, "zugestellt"
    _sauber(aus, extern=False)
