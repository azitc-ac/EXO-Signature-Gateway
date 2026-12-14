"""Vorschau eines Sammellaufs — was würde passieren, bevor Geld fliesst.

Die Vorschau ist nicht Beiwerk, sondern der Kern des Vorhabens. Ohne sie würde
ein Sammellauf für hundert Postfächer hundert Einzelprüfungen auslösen, jede
Lücke eine eigene Nachladung mit eigener Grundgebühr, und ein Monatskontingent
könnte mitten im Lauf greifen und einen halb erledigten Stand hinterlassen.

Invarianten:

1. Bestellt würde nur, wer es nötig hat — wer schon ein gültiges Zertifikat hat
   oder für wen S/MIME gar nicht eingeschaltet ist, fällt heraus.
2. ⚠️ Abgelaufene Zertifikate zählen NICHT als Versorgung. Sonst überspringt der
   Lauf genau die Postfächer, die ihn am dringendsten brauchen.
3. Die Kosten stehen VOR dem Lauf fest, brutto, und werden gegen das Guthaben
   gehalten.
4. Ein Monatskontingent kappt die Menge sichtbar, statt mitten im Lauf zu greifen.
5. Fehlende Voraussetzungen werden EINMAL genannt, nicht je Postfach.
"""
import pytest

import sammelbestellung as sb


@pytest.fixture
def welt(monkeypatch):
    """Postfächer, Zertifikate und Hub-Auskunft ersetzen."""
    stand = {
        "mailboxes": {
            "g1": {"primary": "a@x.example", "display_name": "A", "smime": True},
            "g2": {"primary": "b@x.example", "display_name": "B", "smime": True},
            "g3": {"primary": "c@x.example", "display_name": "C", "smime": False},
        },
        "certs": {},                      # email -> [{expiry, error}]
        "rechte": {"ok": True, "reason": "", "balance_cents": 10000,
                   "cert_price_cents": 1000, "vat_percent": 19,
                   "monthly_limit": 0, "used_this_month": 0,
                   "billing_mode": "prepaid"},
        # ⚠️ Katalog-Kennung OHNE hub:-Präfix — so führt der Hub seine Anbieter.
        # Der Bezugsweg heisst "hub:certum", der Anbieter "certum". Solange der
        # Mock beides gleich behandelte, prüfte kein Test die Übersetzung.
        # `available` gehört dazu: die Vorschau prüft seit v1.7.221, ob der
        # Bezugsweg überhaupt einsatzbereit ist. Ein Katalogeintrag ohne dieses
        # Feld gilt als nicht verfügbar — real wie im Test.
        "provider": {"id": "certum", "label": "Certum", "price_cents": 123,
                     "available": True},
    }

    import settings_store, smime_store, hub_catalog, hub_client
    monkeypatch.setattr(settings_store, "get",
                        lambda k: stand["mailboxes"] if k == "MAILBOX_CONFIG" else None)
    monkeypatch.setattr(smime_store, "list_user_certs",
                        lambda e: stand["certs"].get(e, []))
    monkeypatch.setattr(hub_catalog, "get",
                        lambda pid: stand["provider"] if pid == stand["provider"]["id"] else None)

    async def _rechte():
        return stand["rechte"]
    monkeypatch.setattr(hub_client, "cert_eligibility", _rechte)
    monkeypatch.setattr(hub_client, "cert_is_registered", lambda: True)
    return stand


def _vorschau(adressen, provider="hub:certum"):
    import asyncio
    return asyncio.run(sb.vorschau(provider, adressen))


def test_nur_wer_es_noetig_hat_wird_bestellt(welt):
    welt["certs"]["a@x.example"] = [{"expiry": "01.01.2030"}]
    v = _vorschau(["a@x.example", "b@x.example", "c@x.example"])
    zustaende = {z["email"]: z["zustand"] for z in v["postfaecher"]}
    assert zustaende == {"a@x.example": sb.HAT_ZERTIFIKAT,
                         "b@x.example": sb.BEREIT,
                         "c@x.example": sb.KEIN_SMIME}
    assert v["bestellbar"] == 1


def test_abgelaufenes_zertifikat_zaehlt_nicht_als_versorgt(welt):
    """⚠️ Sonst überspringt der Lauf genau die Postfächer, die ihn brauchen."""
    welt["certs"]["a@x.example"] = [{"expiry": "01.01.2020"}]
    v = _vorschau(["a@x.example"])
    assert v["postfaecher"][0]["zustand"] == sb.BEREIT


def test_defektes_zertifikat_zaehlt_nicht(welt):
    welt["certs"]["a@x.example"] = [{"expiry": "01.01.2030", "error": "nicht lesbar"}]
    assert _vorschau(["a@x.example"])["bestellbar"] == 1


def test_kosten_stehen_vorher_fest_und_zwar_brutto(welt):
    v = _vorschau(["a@x.example", "b@x.example"])
    assert v["anbieter"]["netto_cents"] == 123            # Testwert, kein echter Preis
    assert v["anbieter"]["brutto_cents"] == 146          # 1,23 € + 19 % = 1,4637 → 1,46
    assert v["kosten_cents"] == 292                       # zwei Postfächer
    assert v["fehlbetrag_cents"] == 0                     # 100 € Guthaben reichen


def test_fehlbetrag_wird_beziffert(welt):
    welt["rechte"]["balance_cents"] = 100
    v = _vorschau(["a@x.example", "b@x.example"])
    assert v["fehlbetrag_cents"] == 192
    assert any("fehlen" in h for h in v["hindernisse"])


def test_kostenloser_anbieter_kostet_nichts(welt):
    """Preis 0 ist kostenlos, nicht „nicht gesetzt" — eine Verwechslung
    kostet echtes Geld."""
    welt["provider"]["price_cents"] = 0
    v = _vorschau(["a@x.example", "b@x.example"])
    assert v["kosten_cents"] == 0
    assert v["hindernisse"] == []


def test_kontingent_kappt_sichtbar(welt):
    """⚠️ Ein Limit, das mitten im Lauf greift, hinterlässt einen halben Stand."""
    welt["rechte"].update({"monthly_limit": 5, "used_this_month": 4})
    v = _vorschau(["a@x.example", "b@x.example"])
    assert v["bestellbar"] == 1
    assert v["kontingent_frei"] == 1
    assert any("Monatskontingent" in h for h in v["hindernisse"])


def test_fehlende_voraussetzung_wird_einmal_genannt(welt):
    welt["rechte"].update({"ok": False, "reason": "Bedingungen nicht akzeptiert."})
    v = _vorschau(["a@x.example", "b@x.example"])
    assert v["hindernisse"].count("Bedingungen nicht akzeptiert.") == 1


def test_unbekanntes_postfach_wird_benannt_statt_ignoriert(welt):
    v = _vorschau(["fremd@x.example"])
    assert v["postfaecher"][0]["zustand"] == "unbekannt"
    assert v["bestellbar"] == 0


def test_rechnungskunde_hat_keinen_fehlbetrag(welt):
    """Er zahlt über die Rechnung — Guthaben ist dort kein Kriterium."""
    welt["rechte"].update({"billing_mode": "invoice", "balance_cents": 0})
    v = _vorschau(["a@x.example", "b@x.example"])
    assert v["fehlbetrag_cents"] == 0
    assert not any("Guthaben" in h for h in v["hindernisse"])


def test_unbekannter_anbieter_nennt_keine_erfundenen_kosten(welt, monkeypatch):
    """⚠️ Ein nicht gefundener Anbieter darf nicht still auf den Vorgabepreis
    zurückfallen — die Vorschau zeigte sonst für einen kostenlosen Anbieter
    einen Preis je Postfach. Eine Kostenangabe, die im
    Zweifel rät, ist schlimmer als keine: Sie wird geglaubt."""
    import hub_catalog
    monkeypatch.setattr(hub_catalog, "get", lambda pid: None)
    v = _vorschau(["a@x.example"])
    assert v["ok"] is False
    assert v["kosten_cents"] == 0
    # Der Wortlaut kann sich ändern (da die Bereitschaft des Bezugswegs zuerst
    # geprüft wird, meldet der Hub-Stub „nicht verfügbar"). Die Sache bleibt:
    # kein Start, kein erfundener Preis, und ein Grund steht da.
    assert v["hindernisse"], "kein Grund genannt"


def test_katalog_wird_vor_der_preisfrage_aufgefrischt(welt, monkeypatch):
    """Ein frisch gestarteter Prozess hat den Katalog noch nicht."""
    gerufen = []
    import hub_catalog

    async def _refresh():
        gerufen.append(True)
    monkeypatch.setattr(hub_catalog, "refresh", _refresh)
    _vorschau(["a@x.example"])
    assert gerufen, "Katalog wurde nicht aufgefrischt"


# ── Der Lauf ─────────────────────────────────────────────────────────────────
"""
Ein Sammellauf über hundert Postfächer dauert Minuten. Drei Dinge entscheiden,
ob er brauchbar ist:

* ⚠️ Ein Fehler bei Postfach 37 darf die übrigen 63 nicht mitnehmen.
* ⚠️ Guthabenmangel betrifft ALLE folgenden gleichermassen — er gehört nicht als
  63 Einzelfehler protokolliert, sondern hält den Lauf an.
* Fortsetzen darf nichts wiederholen, sonst bestellt und bezahlt man doppelt.
"""


@pytest.fixture
def lauf(welt, monkeypatch):
    """Bestellungen ersetzen — je Adresse ein vorgegebenes Ergebnis.

    ⚠️ Baut auf `welt` auf, seit `lauf_starten()` die Deckung vorab prüft: Ohne
    die Hub-Antworten scheitert schon der Start, und die Tests prüften dann
    etwas ganz anderes als das Verhalten des Laufs.
    """
    import ca_backends, settings_store
    # c@x.example steht in `welt` ohne S/MIME — für die Lauf-Tests wird es gebraucht.
    welt["mailboxes"]["g3"]["smime"] = True
    plan = {}

    class _Backend:
        def get_name(self):
            return "hub:certum"

        def is_ready(self):
            return True

        def not_ready_reason(self):
            return ""

        async def initiate_renewal(self, email, cfg, extra=None):
            was = plan.get(email, "ok")
            if was == "ok":
                return True
            raise RuntimeError(was)

    monkeypatch.setattr(ca_backends, "get_backend", lambda pid: _Backend())
    # MAILBOX_CONFIG muss aus `welt` kommen — CA_USER_CONFIG ist hier leer.
    monkeypatch.setattr(settings_store, "get",
                        lambda k: welt["mailboxes"] if k == "MAILBOX_CONFIG" else {})
    sb._lauf = None
    yield plan
    sb._lauf = None


async def _durchlaufen(adressen, plan_start=True):
    import asyncio
    if plan_start:
        await sb.lauf_starten("hub:certum", adressen)
    for _ in range(40):
        await asyncio.sleep(0)
        z = sb.lauf_zustand()
        if z and z["status"] != sb.LAEUFT:
            return z
    return sb.lauf_zustand()


def test_ein_fehler_reisst_den_lauf_nicht_ab(lauf):
    import asyncio
    lauf["b@x.example"] = "CA lehnt ab"
    z = asyncio.run(_durchlaufen(["a@x.example", "b@x.example", "c@x.example"]))
    assert z["status"] == sb.FERTIG
    assert [e["email"] for e in z["erledigt"]] == ["a@x.example", "b@x.example", "c@x.example"]
    assert [e["ok"] for e in z["erledigt"]] == [True, False, True]


def test_guthabenmangel_haelt_an_statt_63_mal_zu_scheitern(lauf):
    import asyncio
    lauf["b@x.example"] = "Guthaben zu niedrig — es fehlen 9,90 €"
    z = asyncio.run(_durchlaufen(["a@x.example", "b@x.example", "c@x.example"]))
    assert z["status"] == sb.PAUSIERT
    assert len(z["erledigt"]) == 1, "hat trotz Guthabenmangel weitergemacht"
    assert z["offen"][0] == "b@x.example", "gescheiterte Adresse ist aus der Liste gefallen"


def test_fortsetzen_wiederholt_nichts(lauf):
    import asyncio

    async def ablauf():
        lauf["b@x.example"] = "Guthaben zu niedrig"
        await _durchlaufen(["a@x.example", "b@x.example", "c@x.example"])
        lauf.pop("b@x.example")                       # „aufgeladen"
        await sb.lauf_fortsetzen()
        return await _durchlaufen([], plan_start=False)

    z = asyncio.run(ablauf())
    assert z["status"] == sb.FERTIG
    emails = [e["email"] for e in z["erledigt"]]
    assert emails == ["a@x.example", "b@x.example", "c@x.example"]
    assert len(emails) == len(set(emails)), "eine Adresse wurde doppelt bestellt"


def test_zweiter_lauf_wird_abgelehnt(lauf):
    """⚠️ Zwei Läufe verplanen dasselbe Guthaben und bestellen dieselben
    Postfächer doppelt — beides fällt erst auf, wenn das Geld weg ist."""
    import asyncio

    async def ablauf():
        await sb.lauf_starten("hub:certum", ["a@x.example"])
        sb._lauf["status"] = sb.LAEUFT            # so tun, als liefe er noch
        return await sb.lauf_starten("hub:certum", ["b@x.example"])

    assert asyncio.run(ablauf())["ok"] is False


def test_abbruch_wirkt_nach_der_laufenden_bestellung(lauf):
    """Hart abbrechen ginge nicht: Eine Bestellung, die bei der
    Zertifizierungsstelle liegt, muss verbucht werden — sonst entsteht ein
    unbezahlter Vorgang."""
    import asyncio

    async def ablauf():
        await sb.lauf_starten("hub:certum", ["a@x.example", "b@x.example", "c@x.example"])
        sb.lauf_abbrechen()
        return await _durchlaufen([], plan_start=False)

    z = asyncio.run(ablauf())
    assert z["status"] == sb.ABGEBROCHEN
    assert len(z["erledigt"]) < 3


def test_unerwarteter_fehler_reisst_den_lauf_nicht_ab(lauf, monkeypatch):
    """⚠️ Der Test oben provoziert Fehler INNERHALB der Bestellung, und die
    fängt `_eine_bestellung` selbst ab. Die äussere Absicherung — für alles, was
    davor schiefgeht (Konfiguration nicht lesbar, Bezugsweg wirft beim
    Erzeugen) — braucht deshalb einen eigenen Test; ohne ihn bliebe ein
    entfernter `except` unbemerkt (Mutationstest).

    Bei hundert Postfächern ist genau das der teure Fall: Ein Ausrutscher bei
    Nummer 37 nimmt die restlichen 63 mit, und niemand weiss, wie weit der Lauf
    gekommen ist.
    """
    import asyncio

    echte = sb._eine_bestellung
    async def _stolpert(adresse, provider_id, ca_terms_accepted_at="", sammel_id=""):
        if adresse == "b@x.example":
            raise RuntimeError("Konfiguration nicht lesbar")
        return await echte(adresse, provider_id)
    monkeypatch.setattr(sb, "_eine_bestellung", _stolpert)

    z = asyncio.run(_durchlaufen(["a@x.example", "b@x.example", "c@x.example"]))

    assert z["status"] == sb.FERTIG, "Lauf wurde durch einen einzelnen Fehler beendet"
    assert [e["email"] for e in z["erledigt"]] == ["a@x.example", "b@x.example", "c@x.example"]
    assert [e["ok"] for e in z["erledigt"]] == [True, False, True]
    assert "Konfiguration" in z["erledigt"][1]["grund"]


# ── Deckung VOR dem Start ────────────────────────────────────────────────────
"""
Ein Sammellauf bewegt Geld; die Deckung wird deshalb vor dem Start geprüft.

Ein Lauf, der erst bei der ersten Bestellung merkt, dass das Guthaben nicht
reicht, hat dann schon bestellt — bei hundert Postfächern womöglich fünf, die
niemand geplant hat. Und bei aktiver Automatik wird abgebucht, ohne dass vorher
jemand eine Zahl gesehen hat.
"""


@pytest.fixture
def startprobe(welt, monkeypatch):
    """Bestellungen ersetzen, damit nur das Startverhalten geprüft wird."""
    import ca_backends, settings_store

    class _Backend:
        def get_name(self):
            return "hub:certum"

        def is_ready(self):
            return True

        def not_ready_reason(self):
            return ""

        async def initiate_renewal(self, email, cfg, extra=None):
            return True
    monkeypatch.setattr(ca_backends, "get_backend", lambda pid: _Backend())
    sb._lauf = None
    yield welt
    sb._lauf = None


def _starten(adressen):
    import asyncio
    return asyncio.run(sb.lauf_starten("hub:certum", adressen))


def test_ohne_deckung_und_ohne_automatik_startet_nichts(startprobe):
    """⚠️ Sonst bestellt der Lauf, bis das Guthaben leer ist, und hinterlässt
    einen halben Stand."""
    startprobe["rechte"].update({"balance_cents": 100, "auto_topup_aktiv": False})
    r = _starten(["a@x.example", "b@x.example"])
    assert r["ok"] is False
    assert "aufladen" in r["error"].lower()
    assert r.get("fehlbetrag_cents", 0) > 0, "Fehlbetrag nicht beziffert"
    assert sb.lauf_zustand() is None, "Lauf wurde trotzdem angelegt"


def test_mit_automatik_startet_er_und_nennt_den_betrag(startprobe, monkeypatch):
    """Die Automatik schliesst die Lücke — der Betrag ist eine Ankündigung, die
    bestätigt werden will, kein Hindernis."""
    import asyncio, hub_client

    async def _einzug(provider, anzahl, schluessel=""):
        return {"ok": True, "sammel_id": "sam_t"}

    async def _beenden(sid):
        return {"ok": True, "erstattet_cents": 0}
    monkeypatch.setattr(hub_client, "cert_sammel_start", _einzug)
    monkeypatch.setattr(hub_client, "cert_sammel_beenden", _beenden)
    startprobe["rechte"].update({"balance_cents": 100, "auto_topup_aktiv": True,
                                 "auto_topup_schritt_cents": 2500,
                                 "min_topup_cents": 2500, "max_topup_cents": 100000})
    v = asyncio.run(sb.vorschau("hub:certum", ["a@x.example", "b@x.example"]))
    assert v["startbereit"] is True
    # Der Hub zieht genau die Lücke ein: 2 × 1,46 € brutto (1,23 € netto, 19 %) − 1,00 € Guthaben
    # = 1,92 €; mindestens der Stripe-Mindestbetrag (0,50 €) ist damit erfüllt.
    assert v["nachladung_cents"] == 192, "Nachladebetrag falsch oder fehlt"
    assert any("1.92" in h and "EINER Abbuchung" in h
               for h in v["hindernisse"]), "Betrag wird nicht angekündigt"
    assert _starten(["a@x.example", "b@x.example"])["ok"] is True


def test_nachladebetrag_entspricht_der_rechnung_des_hubs(startprobe):
    """Der angezeigte Betrag ist der eingezogene: genau die Lücke, mindestens der
    Stripe-Mindestbetrag."""
    assert sb._nachladebetrag(2280, {}) == 2280
    assert sb._nachladebetrag(10, {}) == sb.EINZUG_MINDEST_CENTS == 50
    assert sb._nachladebetrag(0, {}) == 0


def test_fehlende_voraussetzung_verhindert_den_start(startprobe):
    startprobe["rechte"].update({"ok": False, "reason": "Bedingungen nicht akzeptiert."})
    r = _starten(["a@x.example"])
    assert r["ok"] is False
    assert "Bedingungen" in r["error"]


def test_ohne_bestellbare_postfaecher_startet_nichts(startprobe):
    startprobe["certs"]["a@x.example"] = [{"expiry": "01.01.2030"}]
    r = _starten(["a@x.example"])
    assert r["ok"] is False


def test_ohne_bestellbare_nennt_die_vorschau_den_grund(startprobe):
    """⚠️ „Nicht startbereit" ohne Grund ist eine Sackgasse — der Betreiber sieht
    eine Ablehnung und weiss nicht, was zu tun wäre."""
    import asyncio
    startprobe["certs"]["a@x.example"] = [{"expiry": "01.01.2030"}]
    v = asyncio.run(sb.vorschau("hub:certum", ["a@x.example"]))
    assert v["startbereit"] is False
    assert v["hindernisse"], "kein Grund genannt"
    assert "gültiges Zertifikat" in v["hindernisse"][0]

    leer = asyncio.run(sb.vorschau("hub:certum", []))
    assert leer["hindernisse"] == ["Keine Postfächer ausgewählt."]


def test_grund_verdraengt_nicht_den_guthabenhinweis(startprobe):
    """Beide Gründe können zugleich gelten; der Guthabenhinweis darf nicht
    verschwinden, nur weil zusätzlich nichts bestellbar ist."""
    import asyncio
    startprobe["rechte"].update({"balance_cents": 0, "auto_topup_aktiv": False})
    v = asyncio.run(sb.vorschau("hub:certum", ["a@x.example", "b@x.example"]))
    assert any("fehlen" in h for h in v["hindernisse"]), v["hindernisse"]


def test_falscher_bezugsweg_bestellt_nicht_ueber_einen_anderen(startprobe, monkeypatch):
    """⚠️ ca_backends.get_backend() faellt bei unbekanntem Namen still auf
    `assisted_manual` zurueck. Ohne diese Pruefung haette ein Sammellauf lautlos
    ueber den falschen Bezugsweg bestellt — bei hundert Postfaechern hundertmal.
    """
    import asyncio, ca_backends

    class _Falsch:
        def get_name(self):
            return "assisted_manual"          # NICHT das, wonach gefragt wurde

        async def initiate_renewal(self, email, cfg, extra=None):
            raise AssertionError("darf gar nicht erst bestellen")

    monkeypatch.setattr(ca_backends, "get_backend", lambda pid: _Falsch())
    r = asyncio.run(sb._eine_bestellung("a@x.example", "hub:certum"))
    assert r["ok"] is False
    assert "unbekannt" in r["grund"]


def test_handbetrieb_ist_nicht_sammelfaehig(startprobe):
    """`assisted_manual` verlangt je Postfach einen Schritt von Hand — ein
    Sammellauf darüber erzeugt nur hundert offene Vorgänge."""
    import asyncio
    v = asyncio.run(sb.vorschau("assisted_manual", ["a@x.example"]))
    assert v["ok"] is False
    assert "von Hand" in v["hindernisse"][0]
    assert v["abrechnung"] is None


# ── Bezugswege ohne Guthaben (CASTLE, DigiCert direkt) ───────────────────────
"""
CASTLE ist kostenlos und erneuert vollautomatisch — es gehört in den
Sammellauf. Maßgeblich ist nicht „kommt aus dem Katalog", sondern „kann ohne
Zutun des Postfachinhabers bestellen".

⚠️ Die drei Abrechnungsarten sind NICHT austauschbar. Ein Betrag von 0 heisst
bei CASTLE „kostenlos" und bei DigiCert direkt „hier nicht bekannt" — wer das
gleich behandelt, zeigt dem Betreiber eine Null, wo eine Rechnung von der
Zertifizierungsstelle kommt.
"""


@pytest.fixture
def bereit(welt, monkeypatch):
    """Alle statischen Bezugswege als einsatzbereit ausweisen."""
    import ca_backends

    echt = ca_backends.get_backend

    def _get(name):
        b = echt(name)
        monkeypatch.setattr(type(b), "is_ready", lambda self: True, raising=False)
        return b
    monkeypatch.setattr(ca_backends, "get_backend", _get)
    return welt


def test_castle_ist_sammelfaehig_und_kostenlos(bereit):
    import asyncio
    v = asyncio.run(sb.vorschau("castle_acme", ["a@x.example", "b@x.example"]))
    assert v["ok"] is True
    assert v["abrechnung"] == sb.KOSTENLOS
    assert v["bestellbar"] == 2
    assert v["kosten_cents"] == 0
    assert v["kosten_bekannt"] is True
    assert v["startbereit"] is True, "kostenlos, also nichts im Weg"


def test_castle_startet_auch_ohne_guthaben(bereit):
    """⚠️ Der eigentliche Punkt: Ein leeres Guthaben darf einen kostenlosen
    Bezugsweg nicht blockieren."""
    import asyncio
    bereit["rechte"].update({"balance_cents": 0, "ok": False,
                             "reason": "Kein Guthaben."})
    v = asyncio.run(sb.vorschau("castle_acme_staging", ["a@x.example"]))
    assert v["ok"] is True
    assert v["startbereit"] is True
    assert v["hindernisse"] == []
    assert v["fehlbetrag_cents"] == 0


def test_digicert_direkt_behauptet_keinen_preis(bereit):
    """⚠️ „0,00 €" wäre hier keine fehlende Angabe, sondern eine falsche: Die
    Rechnung kommt über den eigenen CertCentral-Vertrag."""
    import asyncio
    v = asyncio.run(sb.vorschau("digicert_direct", ["a@x.example"]))
    assert v["ok"] is True
    assert v["abrechnung"] == sb.FREMDVERTRAG
    assert v["kosten_bekannt"] is False


def test_nicht_eingerichteter_bezugsweg_startet_nicht(welt, monkeypatch):
    """Ohne API-Schlüssel liefe ein DigiCert-Lauf los und scheiterte bei jedem
    einzelnen Postfach."""
    import asyncio, ca_backends
    from ca_backends.digicert_direct import DigiCertDirectBackend
    monkeypatch.setattr(DigiCertDirectBackend, "is_ready", lambda self: False)
    v = asyncio.run(sb.vorschau("digicert_direct", ["a@x.example"]))
    assert v["ok"] is False
    assert "API-Key" in v["hindernisse"][0]


# ── Zustimmung zu den Bedingungen der Zertifizierungsstelle ──────────────────
"""
⚠️ Ohne Zustimmungsbeleg bekommt jede Bestellung eines Sammellaufs dieselbe
Absage — „Zustimmung zu den Bedingungen der Zertifizierungsstelle
erforderlich". Die Einzelbestellung holt den Beleg über einen Dialog; der
Sammellauf muss ihn ebenfalls mitgeben.

Zwei Regeln, beide hier geprüft:
  * Was für ALLE Bestellungen gleichermassen gilt, gehört vor den Lauf — eine
    gemeinsame Ursache soll nicht als viele Einzelfehler erscheinen.
  * Der Beleg darf nicht im Server entstehen. Ein Zeitstempel, den sich die
    Anwendung selbst ausstellt, belegt keine Zustimmung.
"""


@pytest.fixture
def mit_bedingungen(welt):
    welt["provider"]["terms_url"] = "https://example.org/bedingungen.pdf"
    return welt


def test_ohne_zustimmung_startet_kein_lauf(mit_bedingungen, startprobe):
    import asyncio
    r = asyncio.run(sb.lauf_starten("hub:certum", ["a@x.example", "b@x.example"]))
    assert r["ok"] is False
    assert "zugestimmt" in r["error"], r["error"]
    assert sb.lauf_zustand() is None, "Lauf wurde trotzdem angelegt"


def test_mit_zustimmung_laeuft_er(mit_bedingungen, startprobe):
    import asyncio
    r = asyncio.run(sb.lauf_starten("hub:certum", ["a@x.example", "b@x.example"],
                                    ca_terms_accepted_at="2026-08-20T10:00:00Z"))
    assert r["ok"] is True


def test_der_beleg_erreicht_die_bestellung(startprobe, monkeypatch):
    """⚠️ Der eigentliche Punkt: Er muss bis zur Zertifizierungsstelle kommen.
    Ein Beleg, der auf halbem Weg verlorengeht, sieht bis zur echten Bestellung
    wie eine funktionierende Zustimmung aus."""
    import asyncio, ca_backends
    gesehen = {}

    class _Backend:
        def get_name(self):
            return "hub:certum"

        def is_ready(self):
            return True

        def not_ready_reason(self):
            return ""

        async def initiate_renewal(self, email, cfg, extra=None):
            gesehen[email] = (extra or {}).get("ca_terms_accepted_at")
            return True

    monkeypatch.setattr(ca_backends, "get_backend", lambda pid: _Backend())
    asyncio.run(sb._eine_bestellung("a@x.example", "hub:certum", "2026-08-20T10:00:00Z"))
    assert gesehen["a@x.example"] == "2026-08-20T10:00:00Z"


def test_anbieter_ohne_bedingungen_brauchen_keinen_beleg(bereit):
    """CASTLE und die Direktanbindungen führen keine Bedingungen — dort wäre
    eine Zustimmungsabfrage eine Hürde ohne Gegenstand."""
    import asyncio
    v = asyncio.run(sb.vorschau("castle_acme", ["a@x.example"]))
    assert v["ok"] is True
    assert sb._zustimmung_fehlt("castle_acme", "") == ""


def test_vorschau_kennt_postfaecher_die_gerade_eingeschaltet_werden(welt):
    """⚠️ Die Rückfrage vor dem Speichern prüfte gegen die GESPEICHERTE
    Konfiguration — in der die Postfächer noch nicht stehen, weil sie gerade
    erst eingeschaltet werden. Ergebnis: null bestellbare, keine Rückfrage, und
    der Lauf startete danach trotzdem. Genau die stille Bestellung, die die
    Rückfrage verhindern sollte."""
    import asyncio
    v = asyncio.run(sb.vorschau("hub:certum", ["ganz.neu@x.example"], nur_zertifikate=True))
    assert v["bestellbar"] == 1, v
    ohne = asyncio.run(sb.vorschau("hub:certum", ["ganz.neu@x.example"]))
    assert ohne["bestellbar"] == 0, "ohne das Kennzeichen bleibt es beim alten Verhalten"


# ── Was übergeben wird, ist ein Wunsch — kein Auftrag ────────────────────────
"""
⚠️ Weist die Vorschau „3 bestellbar, 1 übersprungen" aus, darf der Lauf nicht
vier Bestellungen anlegen, nur weil ihm vier Postfächer gereicht wurden.

Tests, die nur bestellbare Postfächer in die Auswahl geben, sehen das nicht:
Bei ihnen ist „Auswahl == bestellbare Menge" nie eine Annahme, die schiefgehen
kann. Der teure Fall — jemand markiert alle Postfächer, ein paar davon sind
längst versorgt — wird hier eigens geprüft.
"""


def test_versorgte_postfaecher_werden_nicht_mitbestellt(lauf, monkeypatch):
    """Die Auswahl enthält ein Postfach, das bereits versorgt ist."""
    import asyncio, smime_store
    versorgt = {"b@x.example": [{"expiry": "01.01.2030"}]}
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: versorgt.get(e, []))

    z = asyncio.run(_durchlaufen(["a@x.example", "b@x.example", "c@x.example"]))
    bestellt = [e["email"] for e in z["erledigt"] if e.get("ok")]
    assert "b@x.example" not in bestellt, "für ein versorgtes Postfach wurde bestellt"
    assert z["gesamt"] == 2, f"Lauf umfasst {z['gesamt']} statt 2 Postfächer"


def test_zwischenzeitlich_versorgtes_postfach_wird_uebersprungen(lauf, monkeypatch):
    """⚠️ Ein Lauf über hundert Postfächer dauert Minuten. Trifft in dieser Zeit
    ein Zertifikat ein — aus einer Einzelbestellung, einer automatischen
    Erneuerung, einem Hochladen von Hand —, ist die Prüfung vom Start veraltet.
    Bezahlt würde trotzdem."""
    import asyncio
    import smime_store

    stand = {"a@x.example": [], "b@x.example": [], "c@x.example": []}
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: stand.get(e, []))

    echte = sb._eine_bestellung

    async def _bestellen(adresse, provider_id, beleg="", sammel_id=""):
        # Nach der ersten Bestellung trifft für b@x.example ein Zertifikat ein
        stand["b@x.example"] = [{"expiry": "01.01.2030"}]
        return await echte(adresse, provider_id, beleg, sammel_id)

    monkeypatch.setattr(sb, "_eine_bestellung", _bestellen)
    z = asyncio.run(_durchlaufen(["a@x.example", "b@x.example", "c@x.example"]))
    b = next(e for e in z["erledigt"] if e["email"] == "b@x.example")
    assert b["ok"] is False and "inzwischen" in b["grund"], b


def test_sammellauf_kann_die_bestaetigung_uebernehmen(lauf, monkeypatch):
    """⚠️ Ohne sie bleibt am Ende jedes Sammellaufs für jedes Postfach eine
    Mail liegen, die ein Mensch anklicken muss — bei hundert Postfächern genau
    der Engpass, den der Lauf abschaffen soll."""
    import asyncio, settings_store
    geschrieben = {}
    # ⚠️ monkeypatch, nicht direkt zuweisen: Eine ohne ihn ersetzte Funktion
    # bleibt nach dem Test stehen und wirft nachfolgende Tests um, die dann in
    # ein Wörterbuch statt in die Einstellungen schreiben.
    monkeypatch.setattr(settings_store, "update", lambda d: geschrieben.update(d))
    # Lesen, was geschrieben wurde — wie im Betrieb. Sonst überschreibt jeder
    # zweite Schreibvorgang den ersten mit dem leeren Ausgangsstand.
    alt_get = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: geschrieben[k] if k in geschrieben else alt_get(k, *a, **kw))

    import einwilligung
    erteilt = {}
    monkeypatch.setattr(einwilligung, "erteilen_viele",
                        lambda adressen, von: [erteilt.setdefault(e, von) for e in adressen])
    asyncio.run(sb.lauf_starten("hub:certum", ["a@x.example", "b@x.example"], auto_confirm=True, actor="chefin"))
    cfg = geschrieben.get("CA_USER_CONFIG", {})
    assert erteilt.get("a@x.example") == "admin:chefin", erteilt
    assert "auto_confirm" not in cfg.get("a@x.example", {}), "der alte Haken gilt nicht mehr"
    assert cfg.get("a@x.example", {}).get("backend") == "hub:certum", (
        "ohne Bezugsweg fiele der Eintrag bei der nächsten Erneuerung auf "
        "assisted_manual zurück — dort gibt es nichts zu bestätigen")


def test_ohne_haken_wird_nichts_gesetzt(lauf, monkeypatch):
    """Die Bestätigung ist eine Befugnis: Das Gateway liest dafür Mail im
    Postfach des Nutzers. Sie darf nicht stillschweigend entstehen."""
    import asyncio, settings_store
    geschrieben = {}
    monkeypatch.setattr(settings_store, "update", lambda d: geschrieben.update(d))
    import einwilligung
    monkeypatch.setattr(einwilligung, "erteilen",
                        lambda *a, **kw: pytest.fail("Einwilligung ohne Haken erteilt"))
    asyncio.run(sb.lauf_starten("hub:certum", ["a@x.example"]))
    # Seit v1.12.115 schreibt eine gestartete Bestellung Bezugsweg und
    # „Automatisch erneuern“ — aber nichts, was eine Befugnis wäre.
    for eintrag in (geschrieben.get("CA_USER_CONFIG") or {}).values():
        assert set(eintrag) <= {"backend", "auto_renew"}, eintrag


def test_lauf_zustand_zeigt_aktuell_und_stand_je_bestellung(monkeypatch):
    """„Erledigt“ heisst nur aufgegeben. Der Stand danach (Challenge, Validierung,
    ausgestellt) kommt je Postfach mit — sonst stand der Lauf auf
    „abgeschlossen“, während noch nichts ausgestellt war."""
    import acme_state
    monkeypatch.setattr(sb, "_gueltige_zertifikate", lambda a: 1 if a == "fertig@x.example" else 0)
    monkeypatch.setattr(acme_state, "get_order",
                        lambda a: {"status": "validating"} if a == "unterwegs@x.example" else None)
    monkeypatch.setattr(sb, "_lauf", {
        "status": sb.LAEUFT, "offen": ["als.naechstes@x.example"], "gesamt": 4,
        "erledigt": [{"email": "fertig@x.example", "ok": True, "grund": ""},
                     {"email": "unterwegs@x.example", "ok": True, "grund": ""},
                     {"email": "kaputt@x.example", "ok": False, "grund": "CA lehnt ab"}]})
    z = sb.lauf_zustand()
    assert z["aktuell"] == "als.naechstes@x.example"
    assert [e.get("phase") for e in z["erledigt"]] == ["ausgestellt", "validating", None]
    assert "phase" not in sb._lauf["erledigt"][0], "Zustand des Moduls darf nicht verändert werden"
    sb._lauf["status"] = sb.FERTIG
    assert sb.lauf_zustand()["aktuell"] == ""


def test_bezugsweg_wird_der_bestellende_anbieter(monkeypatch):
    """setdefault ließe einen alten, abweichenden Bezugsweg stehen — die
    Verlängerung liefe über einen anderen Anbieter. Eine bewusste
    Abwahl (auto_renew False) bleibt."""
    import settings_store
    werte = {"CA_USER_CONFIG": {"a@x.example": {"backend": "castle_acme", "auto_renew": False}}}
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))
    monkeypatch.setattr(settings_store, "update", lambda d: werte.update(d))
    sb._automatisch_erneuern("a@x.example", "hub:certum")
    sb._festhalten_schreiben()                      # vorgemerkt, geschrieben wird gesammelt
    assert werte["CA_USER_CONFIG"]["a@x.example"] == {"backend": "hub:certum", "auto_renew": False}


def test_zwei_jahre_eintrag_wird_mit_eigenem_preis_und_laufzeit_gezeigt_und_gerechnet(welt, monkeypatch):
    """Katalog mit 12- und 24-Monats-Eintrag derselben Stelle (Platzhalterbeträge):
    die Kostenvorschau rechnet je gewähltem Eintrag, die Bezeichnung nennt Laufzeit
    und Preis des Eintrags."""
    import hub_catalog
    from ca_backends.hub_provider import HubProviderBackend
    katalog = {"certum": {"id": "certum", "label": "Zertifikat (EU)", "price_cents": 123,
                          "validity_months": 12, "available": True},
               "certum_2j": {"id": "certum_2j", "label": "Zertifikat (EU), 2 Jahre", "price_cents": 246,
                             "validity_months": 24, "available": True}}
    monkeypatch.setattr(hub_catalog, "get", lambda pid: katalog.get(pid))
    ein = _vorschau(["a@x.example", "b@x.example"], "hub:certum")
    zwei = _vorschau(["a@x.example", "b@x.example"], "hub:certum_2j")
    assert ein["anbieter"]["netto_cents"] == 123 and zwei["anbieter"]["netto_cents"] == 246
    assert ein["kosten_cents"] == 292 and zwei["kosten_cents"] == 586   # 2 x brutto (1,46 bzw. 2,93 €)
    label = HubProviderBackend(katalog["certum_2j"]).get_label()
    assert "24 Monate" in label and "2,46" in label and "2 Jahre" in label


def test_vorankuendigung_rechnet_vom_echten_ablauf_nicht_von_zwoelf_monaten():
    """Die Ankündigung hängt am Ablaufdatum des Zertifikats; ein 24-Monats-Zertifikat
    wird 30 Tage vor SEINEM Ablauf (2028), nicht nach zwölf Monaten, angekündigt."""
    import erneuerung_vorankuendigung as ev
    assert ev._bestellung_ab("15.12.2028", 14) == "01.12.2028"


# ───────────────────────── Sammeleinzug (Hub ab 0.24.193) ─────────────────────────

@pytest.fixture
def einzug(startprobe, monkeypatch):
    """Hub-Aufrufe des Sammeleinzugs ersetzen und mitschreiben; Bestellungen merken ihre Kennung."""
    import hub_client
    aufrufe = {"start": [], "beenden": [], "bestellt": []}
    antwort = {"start": {"ok": True, "sammel_id": "sam_1", "eingezogen_cents": 2280},
               "beenden": {"ok": True, "erstattet_cents": 0}}

    async def start(provider, anzahl, schluessel=""):
        aufrufe["start"].append((provider, anzahl))
        aufrufe.setdefault("schluessel", []).append(schluessel)
        return antwort["start"]

    async def beenden(sid):
        aufrufe["beenden"].append(sid)
        return antwort["beenden"]
    monkeypatch.setattr(hub_client, "cert_sammel_start", start)
    monkeypatch.setattr(hub_client, "cert_sammel_beenden", beenden)

    import ca_backends

    class _B:
        def get_name(self): return "hub:certum"
        def is_ready(self): return True
        def not_ready_reason(self): return ""

        async def initiate_renewal(self, email, cfg, extra=None):
            aufrufe["bestellt"].append((email, (extra or {}).get("sammel_id")))
            return True
    monkeypatch.setattr(ca_backends, "get_backend", lambda pid: _B())
    startprobe["rechte"].update({"balance_cents": 100, "auto_topup_aktiv": True})
    startprobe["aufrufe"], startprobe["antwort"] = aufrufe, antwort
    return startprobe


def _lauf_abwarten(adressen):
    import asyncio

    async def ablauf():
        r = await sb.lauf_starten("hub:certum", adressen)
        for _ in range(60):
            await asyncio.sleep(0)
            z = sb.lauf_zustand()
            if z and z["status"] != sb.LAEUFT:
                break
        return r, sb.lauf_zustand()
    return asyncio.run(ablauf())


def test_sammellauf_zahlt_einmal_und_jede_bestellung_nennt_die_kennung(einzug):
    r, z = _lauf_abwarten(["a@x.example", "b@x.example"])
    a = einzug["aufrufe"]
    assert r["ok"] and z["status"] == sb.FERTIG
    assert a["start"] == [("certum", 2)], "genau EIN Einzug über beide Bestellungen, Katalogkennung ohne hub:"
    assert a["bestellt"] == [("a@x.example", "sam_1"), ("b@x.example", "sam_1")]
    assert a["beenden"] == ["sam_1"], "der Rest wird nach dem Lauf einmal zurückgefordert"
    assert len(a["schluessel"][0]) >= 16, "ohne Schlüssel ist ein wiederholter Aufruf nicht erkennbar"


def test_abgebrochener_lauf_fordert_den_rest_zurueck(einzug):
    import asyncio

    async def ablauf():
        await sb.lauf_starten("hub:certum", ["a@x.example", "b@x.example"])
        sb.lauf_abbrechen()
        for _ in range(60):
            await asyncio.sleep(0)
            z = sb.lauf_zustand()
            if z and z["status"] != sb.LAEUFT:
                break
    asyncio.run(ablauf())
    assert einzug["aufrufe"]["beenden"] == ["sam_1"]


def test_abgelehnte_zahlung_startet_keinen_lauf(einzug):
    einzug["antwort"]["start"] = {"ok": False, "grund": "zahlung", "fehlbetrag_cents": 2280,
                                  "error": "Die Zahlung über 22,80 € ist gescheitert."}
    r = _starten(["a@x.example", "b@x.example"])
    assert r["ok"] is False and "22,80" in r["error"] and r["fehlbetrag_cents"] == 2280
    assert sb.lauf_zustand() is None and einzug["aufrufe"]["bestellt"] == []


def test_aelterer_hub_ohne_sammellauf_bestellt_einzeln_wie_bisher(einzug):
    einzug["antwort"]["start"] = {"ok": True, "sammel_id": ""}
    r, z = _lauf_abwarten(["a@x.example", "b@x.example"])
    assert z["status"] == sb.FERTIG
    assert [k for _, k in einzug["aufrufe"]["bestellt"]] == ["", ""]
    assert einzug["aufrufe"]["beenden"] == []


def test_gedecktes_guthaben_braucht_keinen_sammeleinzug(einzug):
    einzug["rechte"]["balance_cents"] = 100000
    r, z = _lauf_abwarten(["a@x.example", "b@x.example"])
    assert z["status"] == sb.FERTIG and einzug["aufrufe"]["start"] == []


def test_einzelne_bestellung_braucht_keinen_sammeleinzug(einzug):
    r, z = _lauf_abwarten(["a@x.example"])
    assert z["status"] == sb.FERTIG and einzug["aufrufe"]["start"] == []


def test_grenze_fuer_kartenzahlungen_haelt_den_lauf_an(lauf, monkeypatch):
    import asyncio
    import hub_client
    import ca_backends

    class _Gross:
        def get_name(self): return "hub:certum"
        def is_ready(self): return True
        def not_ready_reason(self): return ""

        async def initiate_renewal(self, email, cfg, extra=None):
            if email == "b@x.example":
                raise hub_client.GrossauftragAbgelehnt("Über der Grenze.", 312000, 150000)
            return True
    monkeypatch.setattr(ca_backends, "get_backend", lambda pid: _Gross())
    z = asyncio.run(_durchlaufen(["a@x.example", "b@x.example", "c@x.example"]))
    assert z["status"] == sb.PAUSIERT and z["meldung"] == "Über der Grenze."
    assert len(z["erledigt"]) == 1 and z["offen"][0] == "b@x.example"


# ── Bezugsweg gesammelt festhalten (nicht je Postfach die ganze settings.json schreiben) ──────────

@pytest.fixture
def ca_speicher(monkeypatch):
    """settings_store.aendern ersetzen: zählt Schreibvorgänge, wendet die Änderung auf ein Wörterbuch an."""
    import settings_store
    sb._festhalten_offen.clear()
    sb._festhalten_journal().unlink(missing_ok=True)
    stand = {"CA_USER_CONFIG": {}, "schreibungen": 0}

    def _aendern(schluessel, fn, nur_bei_aenderung=True):
        import copy
        assert schluessel == "CA_USER_CONFIG"
        neu = copy.deepcopy(stand[schluessel])
        fn(neu)
        stand["schreibungen"] += 1
        stand[schluessel] = neu
        return True
    monkeypatch.setattr(settings_store, "aendern", _aendern)
    yield stand
    sb._festhalten_offen.clear()
    sb._festhalten_journal().unlink(missing_ok=True)


def test_bezugsweg_wird_gesammelt_geschrieben(ca_speicher):
    for i in range(250):
        sb._automatisch_erneuern(f"p{i:03d}@x.example", "hub:certum")
    sb._festhalten_schreiben()
    assert len(ca_speicher["CA_USER_CONFIG"]) == 250
    assert all(v == {"backend": "hub:certum", "auto_renew": True}
               for v in ca_speicher["CA_USER_CONFIG"].values())
    # Fester Wert, nicht die Konstante des Moduls: sonst bestünde der Test auch mit Puffer 1.
    assert ca_speicher["schreibungen"] <= 6, ca_speicher["schreibungen"]
    assert not sb._festhalten_journal().exists(), "Anhängedatei nach dem Schreiben löschen"


def test_lauf_schreibt_bei_ende_und_ausnahme_den_rest(ca_speicher, monkeypatch):
    import asyncio

    async def _schleife():
        for i in range(7):
            sb._automatisch_erneuern(f"q{i}@x.example", "hub:certum")
        raise RuntimeError("Absturz mitten im Lauf")
    monkeypatch.setattr(sb, "_arbeiten_schleife", _schleife)
    with pytest.raises(RuntimeError):
        asyncio.run(sb._arbeiten())
    assert len(ca_speicher["CA_USER_CONFIG"]) == 7, "finally muss den Puffer schreiben"


def test_lauf_ende_und_pause_schreiben_den_puffer(lauf, ca_speicher):
    import asyncio
    lauf["b@x.example"] = "Guthaben zu niedrig — es fehlen 9,90 €"
    z = asyncio.run(_durchlaufen(["a@x.example", "b@x.example", "c@x.example"]))
    assert z["status"] == sb.PAUSIERT
    assert set(ca_speicher["CA_USER_CONFIG"]) == {"a@x.example"}, "vor der Pause bestelltes Postfach"
    assert sb._festhalten_offen == {}


def test_vormerkung_uebersteht_einen_absturz(ca_speicher):
    """Neustart: Speicher leer, Anhängedatei da → der nächste Lauf holt den Bezugsweg nach."""
    for adresse in ("a@x.example", "b@x.example", "c@x.example"):
        sb._festhalten_merken(adresse, "hub:certum")
    with open(sb._festhalten_journal(), "a", encoding="utf-8") as f:
        f.write('{"a": "halb@x.exam')                 # abgerissene letzte Zeile
    sb._festhalten_offen.clear()                      # = Neustart
    sb._festhalten_nachholen()
    assert set(ca_speicher["CA_USER_CONFIG"]) == {"a@x.example", "b@x.example", "c@x.example"}
    assert not sb._festhalten_journal().exists()


def test_fehlgeschlagenes_schreiben_behaelt_die_vormerkung(ca_speicher, monkeypatch):
    import settings_store

    def _kaputt(*a, **kw):
        raise OSError("Platte voll")
    monkeypatch.setattr(settings_store, "aendern", _kaputt)
    sb._automatisch_erneuern("a@x.example", "hub:certum")
    sb._festhalten_schreiben()                        # wirft nicht
    assert sb._festhalten_offen == {"a@x.example": "hub:certum"}
    assert sb._festhalten_journal().exists()


def test_einwilligung_fuer_viele_ist_ein_schreibvorgang(monkeypatch):
    import einwilligung
    schreibungen = []
    monkeypatch.setattr(einwilligung, "_speichern", lambda d: schreibungen.append(len(d["erteilt"])))
    monkeypatch.setattr(einwilligung, "_laden", lambda: {"erteilt": {}, "anfragen": {
        "h1": {"email": "p001@x.example"}, "h2": {"email": "fremd@x.example"}}})
    einwilligung.erteilen_viele([f"p{i:03d}@x.example" for i in range(300)], "admin:chefin")
    assert schreibungen == [300], schreibungen


def test_einwilligung_viele_raeumt_nur_die_betroffenen_anfragen(monkeypatch):
    import einwilligung
    gespeichert = {}
    monkeypatch.setattr(einwilligung, "_speichern", lambda d: gespeichert.update(d))
    monkeypatch.setattr(einwilligung, "_laden", lambda: {"erteilt": {}, "anfragen": {
        "h1": {"email": "a@x.example"}, "h2": {"email": "fremd@x.example"}}})
    einwilligung.erteilen_viele(["A@x.example", "b@x.example"], "admin:chefin")
    assert set(gespeichert["erteilt"]) == {"a@x.example", "b@x.example"}
    assert set(gespeichert["anfragen"]) == {"h2"}


def test_keine_schleife_ueber_einzelschreibungen_im_sammellauf():
    """Strukturtest: weder `einwilligung.erteilen` noch `settings_store.aendern/update` in einer Schleife."""
    import ast
    import pathlib
    baum = ast.parse(pathlib.Path(sb.__file__).read_text(encoding="utf-8"))
    verboten = {"erteilen", "aendern", "update"}
    funde = []
    for fn in ast.walk(baum):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for schleife in (n for n in ast.walk(fn) if isinstance(n, (ast.For, ast.AsyncFor, ast.While))):
                for n in ast.walk(schleife):
                    if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                            and n.func.attr in verboten):
                        funde.append((fn.name, n.lineno, n.func.attr))
    assert not funde, f"Einzelschreibung in einer Schleife: {funde}"


def test_laufstart_holt_vormerkungen_eines_frueheren_laufs_nach(ca_speicher, monkeypatch):
    import asyncio

    async def _leer():
        return None
    monkeypatch.setattr(sb, "_arbeiten_schleife", _leer)
    sb._festhalten_merken("alt@x.example", "hub:certum")
    sb._festhalten_offen.clear()                      # Neustart nach Absturz
    asyncio.run(sb._arbeiten())
    assert set(ca_speicher["CA_USER_CONFIG"]) == {"alt@x.example"}
