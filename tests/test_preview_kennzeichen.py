"""„Vorschau“: eine Liste, ein Abzeichen. Was in der Liste steht, ist in der Oberfläche gekennzeichnet, und umgekehrt."""
import re
from pathlib import Path

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

import preview_kennzeichen as pk
from preview_marke import HINWEIS
import settings_store

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
TEXTE = {p.name: p.read_text("utf-8") for p in VORLAGEN.glob("*.html")}
# Kennungen, die eine Vorlage weiterreicht statt sie direkt zu nennen
WEITERGEREICHT = {"graph-only": ("setup.html", "s.REINJECT_MODE == 'graph', 'graph-only')"),
                  "dmarc": ("_nav_protokolle.html", '"DMARC", "dmarc")')}


def _direkt():
    return {k for t in TEXTE.values() for k in re.findall(r"preview_(?:marke|hinweis)\('([^']+)'\)", t)}


def test_jede_kennung_der_liste_ist_gekennzeichnet_und_keine_andere():
    for k, (datei, stelle) in WEITERGEREICHT.items():
        assert stelle in TEXTE[datei], k
    benutzt = _direkt() | set(WEITERGEREICHT)
    assert not set(pk.PREVIEW) & pk.ERPROBT
    assert set(pk.PREVIEW) - benutzt == set(), "in der Liste, aber in der Oberfläche nicht gekennzeichnet"
    assert benutzt - set(pk.PREVIEW) - pk.ERPROBT == set(), "gekennzeichnet, aber nicht in der Liste"


def test_kein_abzeichen_von_hand():
    fund = [f"{n}: {m}" for n, t in TEXTE.items()
            for m in re.findall(r">\s*(PREVIEW|Preview|Vorschau|Beta|BETA)\s*</span>|(?:\(| )in Erprobung", t)
            if not (n == "notfall.html")]                 # dort ist „Vorschau“ die Beschriftung eines Knopfs
    assert not fund, fund


def test_erprobt_heisst_ohne_abzeichen(monkeypatch):
    assert ">Vorschau<" in pk.marke("dmarc") and HINWEIS in pk.hinweis("dmarc")
    monkeypatch.setattr(pk, "ERPROBT", frozenset({"dmarc"}))
    assert pk.marke("dmarc") == "" and pk.hinweis("dmarc") == ""
    with pytest.raises(KeyError):
        pk.marke("gibt-es-nicht")


@pytest.fixture()
def client(monkeypatch):
    from webui import app as webapp
    from webui.deps import _check_auth, _require_admin

    def angemeldet(request: Request) -> str:
        request.state.angemeldet = True
        return "admin"
    for d in (_require_admin, _check_auth):
        monkeypatch.setitem(webapp.app.dependency_overrides, d, angemeldet)
    for k, v in {"SETUP_COMPLETE": True, "HYBRID_POSTFAECHER": True}.items():
        monkeypatch.setitem(settings_store._data, k, v)
    import sso
    from webui.routen import setup as einrichtung          # prüft die Anmeldung selbst
    monkeypatch.setattr(einrichtung, "_get_session_user", lambda r: "admin")
    monkeypatch.setattr("webui.deps._get_session_role", lambda r: sso.ROLE_ADMIN)
    return TestClient(webapp.app)


@pytest.mark.parametrize("pfad,anker,kennung", [
    ("/setup", 'id="azure-tenant-box"', "azure-dns-anderer-tenant"),
    ("/settings/exchange-lokal", 'id="ews-org-verwalten"', "exchange-organisationen"),
])
def test_kennzeichen_und_hinweis_an_der_karte(client, monkeypatch, pfad, anker, kennung):
    def karte():
        t = client.get(pfad).text
        i = t.index(anker)
        return t[i:t.index("</details>", i)]
    k = karte()
    assert "preview-marke" in k.split("</summary>")[0] and HINWEIS in k.split("</summary>")[1]
    monkeypatch.setattr(pk, "ERPROBT", frozenset({kennung}))
    k = karte()
    assert "preview-marke" not in k and HINWEIS not in k


def test_nutzer_lesen_vorschau_statt_preview():
    """Sichtbarer Text der Oberfläche ist deutsch. Bezeichner im Code dürfen „preview“ heißen."""
    import re
    from pathlib import Path
    app = Path(pk.__file__).parent
    fund = [f"{p.name}: {m}" for p in (*app.rglob("*.html"), *app.rglob("*.py"))
            for m in re.findall(r"[>„ (]Preview[<“ .,):]", p.read_text(encoding="utf-8").replace("Authentication (Preview)", ""))]      # so heißt es bei Microsoft
    assert not fund, fund
