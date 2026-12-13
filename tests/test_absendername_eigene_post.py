"""Eigene Post des Gateways auf dem MIME-Weg trägt den Anzeigenamen im From.

Über Graph sendMail setzt Exchange den Namen des Postfachs selbst. Auf dem
Zustellweg (Modus smtp) baut das Gateway den Kopf: Ein From nur mit Adresse
zeigt dem Empfänger „AdeleV@firma.example“ statt „Adele Mustermann“.

Invarianten:
1. Der Name des ursprünglichen Absenders (Portal-Mails) steht im From.
2. Ohne genannten Namen kommt er aus dem Postfachabgleich (Zwischenspeicher,
   nie ein Abruf).
3. Unbekannt oder gleich der Adresse: nackte Adresse, kein Fehler.
4. Sonderzeichen (Umlaute, Komma, Anführungszeichen) liefern einen gültigen Kopf.
5. Der Weg über `_graph_send` im Modus smtp reicht den Namen bis in die Mail.
"""
import email
from email import policy

import pytest

import exo_mailboxes
import notification

ADRESSE = "adele@firma.example"


@pytest.fixture
def abgleich(monkeypatch):
    """Zwischenspeicher mit einem Postfach (Anzeigename + Alias)."""
    monkeypatch.setattr(exo_mailboxes, "_cache", [{
        "guid": "g1", "primary": ADRESSE, "addresses": ["a.mustermann@firma.example"],
        "display_name": "Adele Mustermann", "type": "UserMailbox"}])


def _von(roh: bytes):
    msg = email.message_from_bytes(roh, policy=policy.default)
    return msg["From"].addresses[0]


def _bauen(sender=ADRESSE, name=""):
    return notification._mime_bauen("an@extern.example", "Betreff", "<p>Hallo</p>", "",
                                    sender, None, name)


def test_name_aus_dem_postfachabgleich(abgleich):
    a = _von(_bauen())
    assert (a.display_name, a.addr_spec) == ("Adele Mustermann", ADRESSE)


def test_name_ueber_aliasadresse(abgleich):
    a = _von(_bauen(sender="a.mustermann@firma.example"))
    assert a.display_name == "Adele Mustermann"


def test_genannter_name_hat_vorrang(abgleich):
    a = _von(_bauen(name="Dr. Adele Muster"))
    assert a.display_name == "Dr. Adele Muster"


def test_unbekannter_absender_bleibt_nackte_adresse(abgleich):
    a = _von(_bauen(sender="niemand@firma.example"))
    assert (a.display_name, a.addr_spec) == ("", "niemand@firma.example")


def test_name_gleich_adresse_wird_nicht_doppelt_gezeigt(abgleich):
    a = _von(_bauen(name=ADRESSE))
    assert a.display_name == ""


@pytest.mark.parametrize("name", ["Müller, Åse", 'Adele "AV" Muster', "Zoë <x@y.example>"])
def test_sonderzeichen_ergeben_einen_gueltigen_kopf(name):
    a = _von(_bauen(name=name))
    assert a.addr_spec == ADRESSE
    assert a.display_name == name


def test_anzeigename_nie_ein_abruf(monkeypatch):
    def _nie(*a, **k):
        raise AssertionError("PowerShell-Abruf im Versandpfad")
    monkeypatch.setattr(exo_mailboxes, "fetch_mailboxes", _nie)
    monkeypatch.setattr(exo_mailboxes, "_cache", [])
    assert exo_mailboxes.anzeigename(ADRESSE) == ""


def test_zustellweg_im_smtp_modus_traegt_den_namen(abgleich, monkeypatch):
    import reinject
    import settings_store
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "smtp")
    monkeypatch.setattr(notification, "_extern_umgeleitet", lambda to: False)
    monkeypatch.setattr(notification, "_absender_hybrid", lambda s: False)
    gesendet = []
    monkeypatch.setattr(reinject, "send", lambda von, an, roh, *a, **k: gesendet.append(roh))
    assert notification._graph_send("an@extern.example", "Betreff", "<p>x</p>", sender=ADRESSE)
    a = _von(gesendet[0])
    assert (a.display_name, a.addr_spec) == ("Adele Mustermann", ADRESSE)


def test_portalmail_nennt_den_namen_des_absenders(monkeypatch):
    """Auch bei kaltem Zwischenspeicher: der Name kommt aus der Nachricht."""
    import reinject
    import settings_store
    monkeypatch.setattr(exo_mailboxes, "_cache", [])
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "smtp")
    monkeypatch.setattr(notification, "_extern_umgeleitet", lambda to: False)
    monkeypatch.setattr(notification, "_absender_hybrid", lambda s: False)
    monkeypatch.setattr(notification, "_vorlage_rendern",
                        lambda *a, **k: ("Betreff", "<p>Code</p>"))
    gesendet = []
    monkeypatch.setattr(reinject, "send", lambda von, an, roh, *a, **k: gesendet.append(roh))
    msg = {"recipient_email": "an@extern.example", "sender_email": ADRESSE,
           "sender_name": "Adele Mustermann"}
    import portal_store
    monkeypatch.setattr(portal_store, "OTP_VALIDITY_MIN", 10, raising=False)
    assert notification.send_portal_otp(msg, "123456")
    assert _von(gesendet[0]).display_name == "Adele Mustermann"
