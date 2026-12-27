"""IT-Kontakt in den Mails an Mitarbeiter und der Betreff-Vermerk „Absender nicht bestätigt“."""
import pytest

import notification
import settings_store
import smime_kopf
import usermail


@pytest.fixture
def werte(monkeypatch):
    w: dict = {}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k: w[k] if k in w else echt(k))
    monkeypatch.setattr(usermail, "rendern", lambda schluessel, **_: ("Betreff", "<p>Text</p>"))
    import aussenadresse
    monkeypatch.setattr(aussenadresse, "basis", lambda: w.get("_basis", ""))
    w.update(PORTAL_BRAND_NAME="", IT_KONTAKT="")
    return w


def _html(schluessel: str = "einwilligung", **kw) -> str:
    return notification._vorlage_rendern(schluessel, **kw)[1]


def test_kontakt_steht_in_der_fusszeile_der_mitarbeitermails(werte):
    werte.update(IT_KONTAKT="  Helpdesk,\n Durchwahl 100. ", ADDIN_ENABLED=False, SELF_SERVICE_ENABLED=False)
    assert ">Automatische Nachricht deiner IT. IT: Helpdesk, Durchwahl 100.</p>" in _html()


@pytest.mark.parametrize("addin, selbst, hilfe", [(True, True, " Hilfe: in Outlook unter „Meine "), (False, True, " Hilfe: auf der Seite „Meine "),
                                                  (False, False, "")])
def test_die_fusszeile_nennt_den_weg_zur_hilfe_nur_wenn_es_ihn_gibt(werte, addin, selbst, hilfe):
    werte.update(ADDIN_ENABLED=addin, SELF_SERVICE_ENABLED=selbst, PORTAL_BRAND_NAME="Muster & Sohn")
    html = _html()
    assert "Automatische Nachricht von Muster &amp; Sohn." in html and "IT:" not in html
    assert (hilfe in html) if hilfe else ("Hilfe:" not in html)


def test_kontakt_wird_maskiert(werte):
    werte["IT_KONTAKT"] = '<a href="https://boese.example">Helpdesk</a>'
    assert "<a href" not in _html() and "&lt;a href" in _html()


def test_externe_portal_empfaenger_sehen_den_kontakt_nicht(werte):
    werte["IT_KONTAKT"] = "Helpdesk, Durchwahl 100"
    assert "Durchwahl 100" not in _html(footer=notification._portal_footer())


def test_antwort_aus_dem_portal_traegt_keinen_kontakt(werte):
    """Der Mitarbeiter beantwortet diese Mail nach außen, das Zitat nähme den Kontakt mit."""
    werte["IT_KONTAKT"] = "Helpdesk, Durchwahl 100"
    assert "portal_reply" in usermail.VORLAGEN and "Durchwahl 100" not in _html("portal_reply")


@pytest.mark.parametrize("alt, neu", [("Signatur nicht bestätigt", "Absender nicht bestätigt"),
                                      ("ACHTUNG ungeprüft", "ACHTUNG ungeprüft"), ("", "")])
def test_umstellung_trifft_nur_die_fruehere_vorgabe(alt, neu):
    daten, _ = settings_store._run_migrations({**settings_store.DEFAULTS, "_SCHEMA_VERSION": 11, "SMIME_TAG_UNBESTAETIGT": alt})
    assert daten["SMIME_TAG_UNBESTAETIGT"] == neu


@pytest.mark.parametrize("wert", ["Absender nicht bestätigt", "ACHTUNG ungeprüft", "Signatur nicht bestätigt"])
def test_eigener_und_frueherer_vermerk_werden_aus_antworten_entfernt(werte, wert):
    werte["SMIME_TAG_UNBESTAETIGT"] = wert
    praefixe = smime_kopf.vermerk_praefixe()
    assert wert in praefixe and praefixe.count("Signatur nicht bestätigt") == 1
