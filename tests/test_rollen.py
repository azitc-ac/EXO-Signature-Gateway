"""Wirkt die Bearbeiter-Rolle auch wirklich? — echte Aufrufe, echte Sitzung.

Abgrenzung zu `test_wachen.py`: Dort steht die **Liste** — welche Adresse ohne
Verwaltungsrolle auskommt (`EDITOR_DARF`), und sie ist abschliessend. Das ist
eine Prüfung der Routentabelle: Sie liest ab, welche Wache an einer Route hängt.

Genau das ist ihre Grenze. Wäre `_require_admin` selbst wirkungslos — etwa weil
die Rolle nicht mehr aus dem Sitzungskeks gelesen wird oder ein Umbau die
Prüfung entschärft — bliebe dort alles grün, während jeder Bearbeiter alles
darf. Eine Wache, die nur behauptet zu wachen, ist schlimmer als keine: Man
verlässt sich auf sie.

Deshalb hier der Gegenbeweis mit einem echten Sitzungskeks und echten Aufrufen.

⚠️ Die Liste selbst gehört NICHT hierher. Zwei Listen für dieselbe Sache laufen
auseinander; `EDITOR_DARF` in `test_wachen.py` ist die eine Quelle.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

pytest.importorskip("starlette.testclient", reason="httpx wird für TestClient benötigt")


@pytest.fixture
def bearbeiter_sitzung(monkeypatch):
    """Angemeldeter Bearbeiter — echtes Sitzungskeks, keine übergangene Prüfung.

    Bewusst KEIN `dependency_overrides`: Damit würde genau die Prüfung ersetzt,
    die hier bewiesen werden soll.
    """
    from starlette.testclient import TestClient
    import sso
    from webui import app as wa

    # Sitzungsgeheimnis festlegen statt erzeugen lassen: `_get_secret()` würde
    # sonst über settings_store.update() in die echte settings.json schreiben.
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-rollenpruefung")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("bearbeiter@example.org", role=sso.ROLE_EDITOR)
    with TestClient(wa.app) as c:
        c.cookies.set(sso.SESSION_COOKIE, keks)
        yield c


@pytest.fixture
def verwaltungs_sitzung(monkeypatch):
    """Dasselbe mit Verwaltungsrolle — für die Gegenprobe."""
    from starlette.testclient import TestClient
    import sso
    from webui import app as wa

    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-rollenpruefung")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    with TestClient(wa.app) as c:
        c.cookies.set(sso.SESSION_COOKIE, keks)
        yield c


# Je eine Adresse aus den Bereichen, die dem Bearbeiter nicht zustehen.
VERBOTEN = [
    ("/api/mailboxes", "Betriebssicht auf alle Postfächer"),
    ("/api/settings/template-policies", "Zuweisung Vorlage → Postfach"),
    ("/api/smime/sammel/lauf", "Zertifikatsbestellung"),
    ("/api/admin-users", "Benutzerverwaltung"),
    ("/api/health/audit-log", "Protokollauszug"),
    ("/api/debug/aufzeichnung", "Debug-Aufzeichnung (ganze Mails)"),
    ("/api/test/acme-capture", "Debug-Aufzeichnung, alter Pfad"),
]


@pytest.mark.parametrize("adresse,zweck", VERBOTEN)
def test_bearbeiter_wird_abgewiesen(bearbeiter_sitzung, adresse, zweck):
    """⚠️ 403, nicht 401: Er IST angemeldet, ihm fehlt die Rolle. Ein 401 würde
    ihn auf die Anmeldeseite schicken, wo er sich im Kreis drehte."""
    antwort = bearbeiter_sitzung.get(adresse)
    assert antwort.status_code == 403, f"{adresse} ({zweck}) → {antwort.status_code}"


def test_bearbeiter_kommt_an_seine_vorlagen(bearbeiter_sitzung):
    """Die Gegenprobe. Ohne sie bewiese der Test oben nur, dass irgendetwas
    blockiert — womöglich die Anmeldung selbst."""
    antwort = bearbeiter_sitzung.get("/api/templates")
    assert antwort.status_code == 200, antwort.text[:200]
    assert "templates" in antwort.json()


@pytest.fixture
def self_sitzung(monkeypatch):
    """Sitzung eines Self-Service-Nutzers (ROLE_SELF)."""
    from starlette.testclient import TestClient
    import sso
    from webui import app as wa
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-rollenpruefung")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("max@beispiel.example", role=sso.ROLE_SELF)
    with TestClient(wa.app) as c:
        c.cookies.set(sso.SESSION_COOKIE, keks)
        yield c


@pytest.mark.parametrize("adresse,zweck",
                         VERBOTEN + [("/api/templates", "Vorlagen lesen/ändern")])
def test_self_service_nutzer_wird_abgewiesen(self_sitzung, adresse, zweck):
    """⚠️ Kernschutz: ROLE_SELF ist streng auf die
    Self-Endpunkte begrenzt. Eine Self-Sitzung darf WEDER an die Vorlagen
    NOCH an irgendeine Editor-/Verwaltungsroute. 403, nicht 401."""
    antwort = self_sitzung.get(adresse)
    assert antwort.status_code == 403, f"{adresse} ({zweck}) → {antwort.status_code}"


def test_bearbeiter_kann_keine_testmail_verschicken(bearbeiter_sitzung):
    """Die Route verschickt echte Mail mit frei wählbarem Absender und Empfänger."""
    antwort = bearbeiter_sitzung.post("/api/test-mail",
                                      json={"from_email": "a@x.example", "to_email": "b@x.example"})
    assert antwort.status_code == 403


@pytest.mark.parametrize("adresse,zweck", VERBOTEN)
def test_die_verwaltung_kommt_ueberall_hin(verwaltungs_sitzung, adresse, zweck):
    """⚠️ Ohne diese Gegenprobe wäre nicht gezeigt, dass das 403 an der ROLLE
    liegt. Eine kaputte Anmeldung träfe beide gleich — und sähe genauso aus."""
    antwort = verwaltungs_sitzung.get(adresse)
    assert antwort.status_code != 403, f"{adresse} ({zweck}) verweigert auch der Verwaltung"


def test_bearbeiter_per_addin_header_ist_kein_admin(monkeypatch):
    """⚠️ Rechteausweitung: `_get_session_user` akzeptiert das Token auch aus dem
    Kopffeld `X-Addin-Session` (Add-in-Weg). Läse `_get_session_role` nur
    den Cookie und gäbe sonst ADMIN zurück, würde ein Bearbeiter, der sein Token
    als Header OHNE Cookie schickt, zur Verwaltung. Editor-Token per
    Header an eine Admin-Route muss 403 ergeben; Rolle kommt aus demselben Weg.
    """
    from starlette.testclient import TestClient
    import sso
    from webui import app as wa
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-rollenpruefung")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)

    editor = sso.create_session_cookie("bearbeiter@example.org", role=sso.ROLE_EDITOR)
    with TestClient(wa.app) as c:
        antwort = c.get("/api/mailboxes", headers={"X-Addin-Session": editor})
    assert antwort.status_code == 403, f"Editor per Header nicht abgewiesen → {antwort.status_code}"

    # Gegenprobe: Verwaltungs-Token per Header wird weiterhin als Verwaltung
    # gelesen (die Rolle darf im Header-Pfad nicht generell verloren gehen).
    admin = sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN)
    with TestClient(wa.app) as c:
        antwortA = c.get("/api/mailboxes", headers={"X-Addin-Session": admin})
    assert antwortA.status_code != 403, f"Admin per Header fälschlich abgewiesen → {antwortA.status_code}"


@pytest.fixture
def kampagnen_sitzung(monkeypatch):
    """Angemeldeter Kampagnen-Manager — echtes Sitzungskeks."""
    from starlette.testclient import TestClient
    import sso
    from webui import app as wa
    monkeypatch.setattr(sso, "_get_secret", lambda: "testgeheimnis-fuer-die-rollenpruefung")
    # Widerruf (sso._noch_gueltig) ist hier nicht Gegenstand — eigene Tests
    # in test_sitzung_widerruf.py; die Testkonten stehen in keiner ADMIN_USERS.
    monkeypatch.setattr(sso, "_noch_gueltig", lambda p: True)
    keks = sso.create_session_cookie("marketing@example.org", role=sso.ROLE_CAMPAIGN)
    with TestClient(wa.app) as c:
        c.cookies.set(sso.SESSION_COOKIE, keks)
        yield c


def test_kampagnen_manager_darf_kampagnen(kampagnen_sitzung):
    """Die Gegenprobe zur Sperre: seine eigene Aufgabe muss er erreichen."""
    antwort = kampagnen_sitzung.get("/api/campaigns")
    assert antwort.status_code == 200, antwort.text[:200]
    assert "campaigns" in antwort.json()


@pytest.mark.parametrize("adresse,zweck", VERBOTEN)
def test_kampagnen_manager_kommt_nicht_an_admin_routen(kampagnen_sitzung, adresse, zweck):
    """⚠️ 403: Er ist angemeldet, aber die Kampagnen-Rolle ist eng — Postfächer,
    Zuweisungen, Zertifikate, Benutzerverwaltung, Protokoll bleiben verwehrt."""
    antwort = kampagnen_sitzung.get(adresse)
    assert antwort.status_code == 403, f"{adresse} ({zweck}) → {antwort.status_code}"


def test_bearbeiter_darf_keine_kampagnen(bearbeiter_sitzung):
    """Die Grenze in die andere Richtung: Ein Signatur-Editor darf Kampagnen NICHT
    verwalten — die Wache lässt nur admin/kampagnen."""
    antwort = bearbeiter_sitzung.get("/api/campaigns")
    assert antwort.status_code == 403, f"Editor an /api/campaigns → {antwort.status_code}"


def test_kampagnen_manager_kommt_an_vorlagen(kampagnen_sitzung):
    """Er baut seine Banner selbst: die Vorlagen-Routen (nur `_check_auth`) stehen
    ihm offen — bewusst, siehe KAMPAGNEN_DARF-Kommentar in test_wachen."""
    antwort = kampagnen_sitzung.get("/api/templates")
    assert antwort.status_code == 200, antwort.text[:200]


def test_schnittstellenbeschreibung_ist_abgeschaltet():
    """⚠️ FastAPI liefert /docs, /redoc und /openapi.json ohne Anmeldung aus.
    Das wäre die Landkarte aller Endpunkte samt Parametern. Wer Rechte einschränkt, legt nicht
    gleichzeitig die Landkarte der eigenen Angriffsfläche aus.
    """
    from webui.app import app
    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None
    pfade = {getattr(r, "path", "") for r in app.routes}
    assert not ({"/openapi.json", "/docs", "/redoc"} & pfade)


def test_self_sitzung_erreicht_die_verfassen_taskpane(self_sitzung):
    """Die Verfassen-Taskpane (/addin/compose) meldet Postfach-Nutzer mit
    ROLE_SELF an. /api/addin/signature und /api/addin/templates dürfen diese
    Rolle nicht mit 403 abweisen — sonst sähe jeder Nutzer ohne
    Verwaltungsrolle „Fehler beim Laden: HTTP 403“."""
    antwort = self_sitzung.get("/api/addin/templates", params={"email": "max@beispiel.example"})
    assert antwort.status_code == 200, antwort.text[:200]
    assert "templates" in antwort.json()


@pytest.mark.parametrize("adresse", ["/api/addin/templates", "/api/addin/signature"])
def test_self_sitzung_bekommt_nur_das_eigene_postfach(self_sitzung, adresse):
    """Gegenstück zur Öffnung: Eine Self-Sitzung darf über die Taskpane-
    Endpunkte kein FREMDES Postfach abfragen."""
    antwort = self_sitzung.get(adresse, params={"email": "chefin@beispiel.example"})
    assert antwort.status_code == 403, f"{adresse} → {antwort.status_code}"
