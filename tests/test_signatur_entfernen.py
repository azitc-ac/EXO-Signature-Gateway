"""Entfernen von Signaturen vor dem Einfügen der eigenen.

`_strip_client_sig_divs()` erledigt zwei Dinge:

1. Signatur der Outlook-App (iPhone, Android) — an bekannten Div-IDs, eindeutig. Schalter `STRIP_CLIENT_SIGS_MOBILE`.
2. Eine früher vom Gateway selbst gesetzte Signatur — an unseren Markern, unabhängig vom Schalter.

Eine selbst erstellte Signatur aus Outlook am PC bleibt stehen.
"""
import pytest

import mail_processor as mp

EIGENE = (mp._SIG_MARKER_START
          + f'<div class="{mp._SIG_CLASS}">EIGENE-GATEWAY-SIGNATUR</div>'
          + mp._SIG_MARKER_END)
FREMD = '<div id="ms-outlook-mobile-signature">FREMDE-CLIENT-SIGNATUR</div>'
MAIL = ('<html><body><div>Antworttext</div>'
        + FREMD + EIGENE
        + '<blockquote type="cite">Zitierter Text</blockquote></body></html>')


@pytest.fixture
def schalter(monkeypatch):
    """Setzt STRIP_CLIENT_SIGS_MOBILE (FREMD ist eine Outlook-Mobile-Signatur →
    Weg 1); alle anderen Schlüssel liefern None."""
    def stellen(wert):
        monkeypatch.setattr(mp.settings_store, "get",
                            lambda k, *a, **kw: wert if k == "STRIP_CLIENT_SIGS_MOBILE" else None)
    return stellen


def test_schalter_aus_entfernt_trotzdem_die_eigene_signatur(schalter):
    """Sonst stünden bei einem zweiten Durchlauf zwei Gateway-Signaturen da.

    Die Schalterprüfung darf deshalb nicht ganz oben in der Funktion stehen
    und diesen Schritt mitnehmen — die Beschriftung spricht nur von
    Client-Signaturen.
    """
    schalter(False)
    aus = mp._strip_client_sig_divs(MAIL)
    assert "EIGENE-GATEWAY-SIGNATUR" not in aus, \
        "Die eigene Signatur muss unabhängig vom Schalter verschwinden"


def test_schalter_aus_laesst_fremde_signaturen_stehen(schalter):
    """Das ist der Zweck des Schalters — genau das und nichts anderes."""
    schalter(False)
    aus = mp._strip_client_sig_divs(MAIL)
    assert "FREMDE-CLIENT-SIGNATUR" in aus


def test_schalter_an_entfernt_beide(schalter):
    schalter(True)
    aus = mp._strip_client_sig_divs(MAIL)
    assert "EIGENE-GATEWAY-SIGNATUR" not in aus
    assert "FREMDE-CLIENT-SIGNATUR" not in aus


@pytest.mark.parametrize("wert", [True, False])
def test_der_zitierte_text_bleibt_immer(schalter, wert):
    schalter(wert)
    assert "Zitierter Text" in mp._strip_client_sig_divs(MAIL)


def test_eigene_signatur_aus_outlook_am_pc_bleibt_stehen(monkeypatch):
    """Auch mit einem noch gespeicherten Schalter der entfernten Desktop-Erkennung."""
    html = ('<html><body><div class="WordSection1"><p>Antworttext</p>'
            '<div><p>Viele Grüße<br>DESKTOP-SIGNATUR-XYZ</p></div></div></body></html>')
    monkeypatch.setattr(mp.settings_store, "get", lambda k, *a, **kw: True)
    assert mp._strip_client_sig_divs(html) == html
