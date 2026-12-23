"""Der Guthabengrund muss vom Hub bis zur Oberfläche durchkommen.

Der Hub antwortet bei zu kleinem Guthaben mit HTTP 403 und einem
strukturierten Körper (`grund`, `fehlbetrag_cents`). Fasst
`hub_client.cert_order` 401 und 403 pauschal zu „Nicht freigegeben/ungültiger
Key" zusammen, schickt das den Betreiber zur Anbindung, obwohl nur Geld fehlt.

Schlimmer noch: Der Sammellauf erkennt Guthabenmangel an `fehlbetrag_cents`
bzw. am Wort „Guthaben" und hält dann an, statt hundertmal dasselbe zu
versuchen — aber nur, wenn der Grund bei ihm ankommt. Eine
Schutzfunktion, die wirkungslos mitläuft, sieht wie Sicherheit aus und ist keine.
"""
import sys, types, pathlib
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))
import hub_client


class _Antwort:
    def __init__(self, code, koerper):
        self.status_code, self._k = code, koerper
        self.headers = {"content-type": "application/json"}
        self.text = str(koerper)

    def json(self):
        return self._k


def _hub_antwortet(monkeypatch, antwort):
    class _Client:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, *a, **kw): return antwort
    monkeypatch.setattr(hub_client.httpx, "AsyncClient", lambda **kw: _Client())
    monkeypatch.setattr(hub_client, "_base", lambda: "https://hub.example")
    monkeypatch.setattr(hub_client, "_key", lambda: "k")
    monkeypatch.setattr(hub_client, "_cert_key", lambda: "k")
    monkeypatch.setattr(hub_client, "_gateway_headers", lambda *a, **kw: {})


GUTHABEN_403 = _Antwort(403, {
    "ok": False, "grund": "guthaben", "benoetigt_cents": 1190,
    "guthaben_cents": 100, "fehlbetrag_cents": 1090,
    "message": "Guthaben zu niedrig — Preis Certum: 10,00 € zzgl. MwSt."})


def test_guthaben_403_liefert_den_betrag(monkeypatch):
    """⚠️ Ohne das ist der Fehlbetrag nicht zu ermitteln — aus dem Fliesstext
    zurückzulesen bricht beim ersten Umformulieren."""
    import asyncio
    _hub_antwortet(monkeypatch, GUTHABEN_403)
    r = asyncio.run(hub_client.cert_order("a@x.example", "csr"))
    assert r["ok"] is False
    assert r["grund"] == "guthaben"
    assert r["fehlbetrag_cents"] == 1090
    assert r["benoetigt_cents"] == 1190
    assert "Key" not in r["error"], "meldet immer noch ein Anbindungsproblem"


def test_echtes_key_problem_bleibt_ein_key_problem(monkeypatch):
    """Die Gegenprobe: 403 ohne Guthabengrund darf NICHT als Geldmangel gelten,
    sonst lädt der Betreiber Guthaben nach, während der Schlüssel falsch ist."""
    import asyncio
    _hub_antwortet(monkeypatch, _Antwort(403, {"ok": False, "error": "forbidden"}))
    r = asyncio.run(hub_client.cert_order("a@x.example", "csr"))
    assert r.get("grund") != "guthaben"
    assert "Key" in r["error"]
    _hub_antwortet(monkeypatch, _Antwort(401, {"ok": False}))
    assert "Key" in asyncio.run(hub_client.cert_order("a@x.example", "csr"))["error"]


VERALTET = ("Die Nutzungsbedingungen für den Zertifikatsbezug liegen in Fassung 3 vor; zugestimmt wurde Fassung 2. "
            "Bitte im Gateway erneut zustimmen.")
KNOPF = "Einstellungen → S/MIME → Zertifikatsbezug → „Nutzungsbedingungen akzeptieren“"


def test_veraltete_bedingungen_werden_genannt_samt_weg(monkeypatch):
    import asyncio
    _hub_antwortet(monkeypatch, _Antwort(403, {"ok": False, "message": VERALTET}))
    r = asyncio.run(hub_client.cert_order("a@x.example", "csr"))
    assert r["ok"] is False and r["error"] == f"{VERALTET} Weg: {KNOPF}." and not r.get("unklar")
    # Der Weg führt zu einem Knopf, den es unter genau diesem Namen gibt.
    vorlagen = pathlib.Path(__file__).resolve().parent.parent / "app/webui/templates"
    assert ">Nutzungsbedingungen akzeptieren</button>" in (vorlagen / "_karte_zertifikatsbezug.html").read_text(encoding="utf-8")
    assert "Rechtliche Dokumente" in (vorlagen / "settings_connect.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("code, koerper, erwartet, weg", [
    (403, {"detail": "Zugang gesperrt. Bitte wenden Sie sich an den Anbieter. Grund: Test"}, "Zugang gesperrt", ""),
    (403, {"detail": "Konto nicht freigegeben (Status: pending)"}, "Konto nicht freigegeben", ""),
    (401, {"detail": "Ungültiger oder fehlender API-Key"}, "Ungültiger oder fehlender API-Key", ""),
    (400, {"detail": "Ziel-E-Mail und PEM-CSR erforderlich."}, "Ziel-E-Mail und PEM-CSR", ""),
    (409, {"message": "Diese Bestellung wird gerade bearbeitet."}, "wird gerade bearbeitet", ""),
    (422, {"detail": [{"loc": ["body"], "msg": "Feld fehlt"}, {"msg": "zu kurz"}]}, "Feld fehlt; zu kurz", ""),
    (403, {"message": "Für den Zertifikatsbezug fehlt noch: den Bedingungen für den Zertifikatsbezug zustimmen."},
     "fehlt noch", KNOPF),
    (403, {"detail": "Neue Fassung nicht bestätigt — Rahmenvertrag: es gilt Fassung 2, zugestimmt wurde Fassung 1."},
     "Rahmenvertrag", "Rechtliche Dokumente"),
    (403, {"error": "Forbidden"}, "Nicht freigegeben/ungültiger Key (HTTP 403).", ""),
    (403, {}, "Nicht freigegeben/ungültiger Key (HTTP 403).", ""),
    (403, ["unerwartet"], "Nicht freigegeben/ungültiger Key (HTTP 403).", ""),
])
def test_grund_des_hubs_geht_vor_pauschaltext(code, koerper, erwartet, weg):
    text = hub_client._fehlertext(_Antwort(code, koerper), hub_client.PAUSCHAL_KEIN_ZUGANG)
    assert erwartet in text and (weg in text if weg else "Weg:" not in text), text
    assert ("ungültiger Key" in text) is erwartet.startswith("Nicht freigegeben"), text


def test_antwort_ohne_json_nimmt_den_pauschaltext():
    a = _Antwort(403, None)
    a.json = lambda: (_ for _ in ()).throw(ValueError("kein JSON"))
    a.text = "<html><head><title>x</title></head><body>403 Forbidden</body></html>"
    assert hub_client._fehlertext(a, hub_client.PAUSCHAL_KEIN_ZUGANG) == "Nicht freigegeben/ungültiger Key (HTTP 403)."
    assert hub_client._fehlertext(a) == "Hub HTTP 403: 403 Forbidden"


def test_jeder_aufruf_nutzt_die_gemeinsame_fehlermeldung():
    """Kein Aufruf baut seine Meldung selbst — sonst fehlt dort wieder der Grund des Hubs."""
    quelle = pathlib.Path(hub_client.__file__).read_text(encoding="utf-8")
    baustein = quelle[quelle.index("def _fehlertext("):quelle.index("_GUID = re.compile")]
    rest = quelle.replace(baustein, "")
    assert "HTTP {r.status_code}" not in rest and "_antwort_text(r.text)" not in rest
    assert rest.count("_fehlertext(r") >= 27


def test_hub_provider_wirft_den_betrag_mit(monkeypatch):
    """Der Weg durch initiate_renewal() darf den Betrag nicht zu einem
    RuntimeError(text) einschmelzen."""
    import asyncio
    from ca_backends import hub_provider

    async def _order(*a, **kw):
        return {"ok": False, "grund": "guthaben", "fehlbetrag_cents": 1090,
                "benoetigt_cents": 1190, "guthaben_cents": 100,
                "error": "Guthaben zu niedrig."}
    monkeypatch.setattr(hub_client, "cert_order", _order)
    monkeypatch.setattr(hub_client, "cert_is_registered", lambda: True)
    # Bestellt wird nur mit Einwilligung (seit v1.10.40, einwilligung.verlangen).
    import einwilligung
    monkeypatch.setattr(einwilligung, "liegt_vor", lambda email: {"von": "test"})
    b = hub_provider.HubProviderBackend({"id": "certum", "label": "Certum"})
    with pytest.raises(hub_client.GuthabenReichtNicht) as exc:
        asyncio.run(b.initiate_renewal("a@x.example", {}))
    assert exc.value.fehlbetrag_cents == 1090
    assert exc.value.benoetigt_cents == 1190


def test_sammellauf_erkennt_den_mangel_am_betrag(monkeypatch):
    """Der eigentliche Zweck: Der Lauf hält an, statt hundertmal zu scheitern."""
    import asyncio, sammelbestellung as sb, ca_backends

    class _Backend:
        def get_name(self):
            return "hub:certum"

        def is_ready(self):
            return True

        def not_ready_reason(self):
            return ""

        async def initiate_renewal(self, email, cfg, extra=None):
            raise hub_client.GuthabenReichtNicht("Guthaben zu niedrig.", 1090, 1190, 100)
    monkeypatch.setattr(ca_backends, "get_backend", lambda pid: _Backend())
    r = asyncio.run(sb._eine_bestellung("a@x.example", "hub:certum"))
    assert r["ok"] is False
    assert r["grund_kurz"] == "guthaben", "Lauf erkennt den Guthabenmangel nicht"
    assert r["fehlbetrag_cents"] == 1090


def _hub_merkt_koerper(monkeypatch, antwort):
    gesehen = {}

    class _Client:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, **kw):
            gesehen["url"], gesehen["json"] = url, kw.get("json")
            return antwort
    monkeypatch.setattr(hub_client.httpx, "AsyncClient", lambda **kw: _Client())
    monkeypatch.setattr(hub_client, "_base", lambda: "https://hub.example")
    monkeypatch.setattr(hub_client, "_key", lambda: "k")
    monkeypatch.setattr(hub_client, "_cert_key", lambda: "k")
    monkeypatch.setattr(hub_client, "_gateway_headers", lambda *a, **kw: {})
    return gesehen


@pytest.mark.parametrize("grund", ["zahlung", "zahlungsmittel"])
def test_zahlungsgruende_des_hubs_sind_kein_schluesselproblem(monkeypatch, grund):
    """Seit Hub 0.24.191 meldet der Hub abgelehnte Zahlung und fehlendes Zahlungsmittel
    mit eigenem Grund; als „ungültiger Key“ würde der Betreiber zur Anbindung geschickt."""
    import asyncio
    _hub_antwortet(monkeypatch, _Antwort(403, {
        "ok": False, "grund": grund, "betrag_cents": 1190, "fehlbetrag_cents": 1190,
        "message": "Die Zahlung über 11,90 € ist gescheitert."}))
    r = asyncio.run(hub_client.cert_order("a@x.example", "csr"))
    assert r["ok"] is False and r["grund"] == grund and r["fehlbetrag_cents"] == 1190
    assert "Key" not in r["error"] and "11,90" in r["error"]


def test_hub_provider_macht_aus_zahlungsgrund_den_haltepunkt_des_laufs(monkeypatch):
    import asyncio
    from ca_backends import hub_provider
    assert "zahlung" in hub_client.ZAHLUNGSGRUENDE and "zahlungsmittel" in hub_client.ZAHLUNGSGRUENDE
    quelle = pathlib.Path(hub_provider.__file__).read_text(encoding="utf-8")
    assert "hub_client.ZAHLUNGSGRUENDE" in quelle, "hub_provider kennt die Zahlungsgründe nicht"


def test_bestellung_traegt_die_sammelkennung_zum_hub(monkeypatch):
    import asyncio
    gesehen = _hub_merkt_koerper(monkeypatch, _Antwort(200, {"ok": True, "status": "submitted"}))
    asyncio.run(hub_client.cert_order("a@x.example", "csr", sammel_id="sam_7"))
    assert gesehen["json"]["sammel_id"] == "sam_7"
    asyncio.run(hub_client.cert_order("a@x.example", "csr"))
    assert "sammel_id" not in gesehen["json"], "ohne Sammellauf darf keine Kennung mitgehen"


def test_sammeleinzug_antworten(monkeypatch):
    import asyncio
    g = _hub_merkt_koerper(monkeypatch, _Antwort(200, {"ok": True, "sammel_id": "sam_1",
                                                       "eingezogen_cents": 2280, "gesamt_cents": 2380}))
    r = asyncio.run(hub_client.cert_sammel_start("certum", 2))
    assert r["ok"] and r["sammel_id"] == "sam_1" and r["eingezogen_cents"] == 2280
    assert g["url"].endswith("/api/cert/sammel") and g["json"]["provider"] == "certum" and g["json"]["anzahl"] == 2
    _hub_antwortet(monkeypatch, _Antwort(404, {}))
    assert asyncio.run(hub_client.cert_sammel_start("certum", 2)) == {
        "ok": True, "sammel_id": "", "eingezogen_cents": 0, "gesamt_cents": 0}
    _hub_antwortet(monkeypatch, _Antwort(403, {"ok": False, "grund": "zahlungsmittel", "betrag_cents": 2280,
                                               "message": "Noch kein Zahlungsmittel hinterlegt."}))
    r = asyncio.run(hub_client.cert_sammel_start("certum", 2))
    assert r["ok"] is False and r["fehlbetrag_cents"] == 2280 and "Zahlungsmittel" in r["error"]
    _hub_antwortet(monkeypatch, _Antwort(200, {"ok": True, "erstattet_cents": 1000}))
    assert asyncio.run(hub_client.cert_sammel_beenden("sam_1")) == {"ok": True, "erstattet_cents": 1000}
