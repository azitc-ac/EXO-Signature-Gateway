"""Notfall-Anmeldung mit der Microsoft-Adresse, auch wenn sie nicht die UPN im lokalen AD ist.

Entra ordnet die Adresse genau einem AD-Konto zu; der Bind geht dann mit dessen SID ([MS-ADTS] 5.1.1.1.1, Namensform 9).
Geprüft: ein Bind je Versuch, ein Drossel-Zähler je Konto, unbekannte und mehrdeutige Adressen antworten wie ein falsches
Kennwort, und DOMÄNE\\name sowie UPN gehen wie bisher. Testdaten erfunden.
"""
import pytest

import ews_organisation as eo
import login_drossel
import notbetrieb
import notbetrieb_anmeldung as nba
from test_notbetrieb_organisationen import SID, firmen  # noqa: F401
from test_notbetrieb import graph, nb  # noqa: F401


@pytest.fixture
def eine(firmen):  # noqa: F811
    """Eine Organisation (Nord). Im AD heißt die UPN max@nord.local; die Microsoft-Adresse max@nord.example kennt der
    Domänencontroller nicht als Anmeldenamen."""
    firmen.nb[eo.KEY_WEITERE] = {}
    nord = firmen.konten["dc.nord.local"]
    pw_konto = nord.pop("max@nord.example")
    nord["max@nord.local"] = pw_konto
    login_drossel._FEHLER.clear()
    yield firmen
    login_drossel._FEHLER.clear()


def test_microsoft_adresse_meldet_mit_der_sid_an(eine):
    erg = nba.anmelden("max@nord.example", "geheim-a")
    assert erg["ok"] and erg["postfach"] == "max@nord.example"
    assert eine.gesehen == [("dc.nord.local", SID["max"].upper(), "geheim-a")]
    assert eine.filter and f"(objectSid={SID['max'].upper()})" in eine.filter[-1]


@pytest.mark.parametrize("name", ["NORD\\max", "max@nord.local"])
def test_windows_name_und_upn_wie_bisher(eine, name):
    erg = nba.anmelden(name, "geheim-a")
    assert erg["ok"], erg
    assert [n for _h, n, _k in eine.gesehen] == [name]


def test_falsches_kennwort_genau_ein_bind(eine):
    erg = nba.anmelden("max@nord.example", "falsch")
    assert not erg["ok"] and erg["error"] == nba.FALSCH
    assert len(eine.gesehen) == 1, "ein zweiter Bind zählte den Tippfehler doppelt für die Kontosperre im AD"


def test_unbekannte_adresse_bei_einer_firma_wie_bisher_mit_dem_namen(eine):
    erg = nba.anmelden("niemand@nord.example", "geheim-a")
    assert not erg["ok"] and erg["error"] == nba.FALSCH
    assert [n for _h, n, _k in eine.gesehen] == ["niemand@nord.example"]


def test_ein_zaehler_je_konto_fuer_adresse_und_windows_name(eine):
    """Erika hat einen eindeutigen Windows-Namen; Adresse und SUED\\erika zählen auf denselben Zähler."""
    eine.nb[eo.KEY_WEITERE] = {}
    eine.nb["NOTBETRIEB_LDAP_SERVER"], eine.nb["NOTBETRIEB_LDAP_BASIS"] = "ldaps://dc.sued.local", "DC=sued,DC=local"
    for _ in range(login_drossel._FREI + 1):
        assert not nba.anmelden("erika@sued.example", "falsch")["ok"]
    binds = len(eine.gesehen)
    erg = nba.anmelden("SUED\\erika", "geheim-b")
    assert not erg["ok"] and "Zu viele Fehlversuche" in erg["error"]
    assert len(eine.gesehen) == binds, "gesperrt heißt: kein Bind"


def test_erfolg_setzt_den_kontozaehler_zurueck(eine):
    for _ in range(2):
        nba.anmelden("max@nord.example", "falsch")
    assert nba.anmelden("max@nord.example", "geheim-a")["ok"]
    assert login_drossel._aktuelle(f"notbetrieb-konto:{SID['max'].lower()}") == []


def test_mehrdeutige_adresse_bindet_nicht_mit_einer_sid(eine):
    """Zwei AD-Konten mit derselben Adresse (mail): keine Zuordnung, der Bind nimmt den eingegebenen Namen."""
    with notbetrieb._conn() as conn:
        conn.execute("UPDATE ad_konten SET mail='team@nord.example' WHERE upn IN ('max@nord.example','erika@sued.example')")
        conn.commit()
    assert notbetrieb.ad_konto("team@nord.example") is None
    nba.anmelden("team@nord.example", "geheim-a")
    assert [n for _h, n, _k in eine.gesehen] == ["team@nord.example"]


# ── Mehrere Firmen ───────────────────────────────────────────────────────────

def test_mehrere_firmen_unbekannte_adresse_wie_falsches_kennwort(firmen):  # noqa: F811
    login_drossel._FEHLER.clear()
    erg = nba.anmelden("fremd@nord.example", "geheim-a", "198.51.100.7")
    assert not erg["ok"] and erg["error"] == nba.FALSCH and firmen.gesehen == []
    assert login_drossel._aktuelle("notbetrieb:fremd@nord.example"), "zählt wie ein falsches Kennwort"
    login_drossel._FEHLER.clear()


def test_mehrere_firmen_adresse_bindet_mit_sid_und_pruefung_bleibt(firmen):  # noqa: F811
    erg = nba.anmelden("max@sued.example", "geheim-c")
    assert erg["ok"] and erg["postfach"] == "max@sued.example"
    assert firmen.gesehen == [("dc.sued.local", SID["max_b"].upper(), "geheim-c")]
    # Nach dem Bind entscheidet weiter die SID-Prüfung (test_notbetrieb_organisationen).
    firmen.konten["dc.sued.local"]["max@sued.example"][1]["objectSid"] = [SID["erika"]]
    assert nba.anmelden("max@sued.example", "geheim-c")["error"] == nba.NICHT_ABGEGLICHEN


@pytest.fixture
def ohne_mail(eine):
    """Das Konto hat im AD die UPN max@nord.local und kein `mail`; das Postfach heißt in Exchange Online
    max@nord.example. Nur Entra kennt diese Zuordnung (über die SID)."""
    konto = eine.konten["dc.nord.local"]["max@nord.local"][1]
    konto["mail"], konto["userPrincipalName"] = [], ["max@nord.local"]
    return eine


@pytest.mark.parametrize("name", ["max@nord.example", "NORD\\max", "max@nord.local"])
def test_abweichende_adresse_oeffnet_das_postfach_aus_entra(ohne_mail, name):
    erg = nba.anmelden(name, "geheim-a")
    assert erg["ok"] and erg["postfach"] == "max@nord.example", erg


def test_mail_im_ad_zeigt_auf_ein_fremdes_postfach_es_gilt_das_eigene(ohne_mail):
    """Wer im AD `mail` setzen darf, trägt dort die Adresse eines anderen Postfachs ein. Entra kennt das Konto: kein
    Rückfall auf `mail`."""
    konto = ohne_mail.konten["dc.nord.local"]["max@nord.local"][1]
    konto["mail"], konto["proxyAddresses"] = ["erika@sued.example"], ["SMTP:erika@sued.example"]
    for name in ("NORD\\max", "max@nord.local", "max@nord.example"):
        erg = nba.anmelden(name, "geheim-a")
        assert erg["ok"] and erg["postfach"] == "max@nord.example", (name, erg)


def test_sid_unbekannt_dann_wie_bisher_aus_dem_ad(eine):
    """Entra kennt die SID nicht (Konto nur im lokalen AD oder Kontenliste nie gelesen): mail aus dem AD."""
    with notbetrieb._conn() as conn:
        conn.execute("DELETE FROM ad_konten WHERE sid=?", (SID["max"].lower(),))
        conn.commit()
    erg = nba.anmelden("NORD\\max", "geheim-a")
    assert erg["ok"] and erg["postfach"] == "max@nord.example", erg


def test_karte_nennt_die_folge_der_fehlenden_kontenliste(eine):
    import notbetrieb_bereitschaft as nbb
    with notbetrieb._conn() as conn:
        conn.execute("DELETE FROM meta WHERE k='ad_konten_gelesen'")
        conn.commit()
    p = nbb._ad_konten()
    assert p["zustand"] == "entfaellt", "nie gelesen ist kein Befund"
    assert "Microsoft-Adresse" in p["befund"] and "Name oder Kennwort falsch" in p["befund"], p
