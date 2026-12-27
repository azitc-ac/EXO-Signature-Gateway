"""Zertifikate für viele Postfächer auf einmal — Vorschau.

Einzeln bestellen ist bei zwanzig Postfächern mühsam und bei hundert nicht mehr
machbar. Voraussetzung für einen Sammellauf ist, dass das Gateway die
Bestätigung anstelle jedes einzelnen Postfachinhabers übernehmen kann
(`ca_bestaetigung`).

DIESES MODUL BESTELLT NICHTS. Es beantwortet ausschliesslich die Frage „was
würde passieren?" — und zwar bevor Geld fliesst. Das ist kein Beiwerk:

* **Kosten.** Die Deckung wird sonst je Bestellung geprüft, und jede Lücke löst
  eine eigene Nachladung aus — bei hundert Bestellungen hundertmal die
  Grundgebühr des Zahlungsdienstes. Der Gesamtbedarf gehört VOR den Lauf.
* **Kontingent.** Ein Monatslimit, das mitten im Lauf greift, hinterlässt einen
  halb erledigten Stand. Besser vorher wissen, wie weit es reicht.
* **Voraussetzungen.** Fehlt die Zustimmung zu den Bedingungen oder ist der
  Bezug gesperrt, scheitern alle Bestellungen gleichermassen — das einmal zu
  sagen ist brauchbarer als hundertmal.
"""
import logging
import threading

log = logging.getLogger(__name__)

# Bezugswege des Katalogs tragen dieses Präfix (ca_backends.get_backend).
HUB_PRAEFIX = "hub:"

# Woher das Geld kommt. ⚠️ Nicht dasselbe wie „Hub oder nicht": CASTLE ist
# kostenlos, DigiCert direkt läuft über den eigenen Vertrag des Betreibers, und
# nur der Katalog zieht vom Guthaben. Diese Unterscheidung muss die Vorschau
# treffen — „0,00 €" für DigiCert wäre keine fehlende Angabe, sondern eine
# falsche, und eine falsche Zahl wird geglaubt.
GUTHABEN = "guthaben"      # Katalog-Anbieter: Preis bekannt, Guthaben wird belastet
KOSTENLOS = "kostenlos"    # CASTLE ACME
FREMDVERTRAG = "fremd"     # DigiCert-Direktanbindung: Betrag hier nicht bekannt

_ABRECHNUNG = {
    "castle_acme": KOSTENLOS,
    "castle_acme_staging": KOSTENLOS,
    "digicert_direct": FREMDVERTRAG,
}


def abrechnungsart(provider_id: str) -> str | None:
    """Wie ein Bezugsweg abgerechnet wird — None, wenn er nicht sammelfähig ist.

    Sammelfähig ist ein Bezugsweg, der ohne Zutun des Postfachinhabers bestellen
    kann. `assisted_manual` kann das nicht (Anleitung + Upload von Hand) und
    taucht deshalb gar nicht erst auf.
    """
    if provider_id.startswith(HUB_PRAEFIX):
        return GUTHABEN
    return _ABRECHNUNG.get(provider_id)


# Zustände je Postfach. „bereit" ist der einzige, der bestellt würde.
BEREIT = "bereit"
HAT_ZERTIFIKAT = "hat_zertifikat"
KEIN_SMIME = "kein_smime"


def _gueltige_zertifikate(email: str) -> int:
    """Anzahl brauchbarer Zertifikate — abgelaufene, widerrufene und defekte zählen
    nicht. Zählten Widerrufene mit, gälte ein Postfach, dessen einziges
    Zertifikat widerrufen ist, als „hat Zertifikat“ und würde übersprungen,
    obwohl das Gateway damit nicht mehr signiert."""
    import smime_store
    from datetime import datetime
    heute = datetime.now()
    n = 0
    for c in smime_store.list_user_certs(email):
        if c.get("error") or c.get("widerrufen"):
            continue
        try:
            if datetime.strptime(c["expiry"], "%d.%m.%Y") > heute:
                n += 1
        except Exception:
            continue
    return n


def postfaecher() -> list[dict]:
    """Alle Postfächer mit ihrem Zustand — Grundlage jeder Auswahl."""
    import settings_store

    cfg = settings_store.get("MAILBOX_CONFIG") or {}
    aus = []
    for _guid, v in cfg.items():
        if not isinstance(v, dict):
            continue
        adresse = (v.get("primary") or "").strip().lower()
        if not adresse:
            continue
        anzahl = _gueltige_zertifikate(adresse)
        if not v.get("smime"):
            zustand = KEIN_SMIME
        elif anzahl:
            zustand = HAT_ZERTIFIKAT
        else:
            zustand = BEREIT
        aus.append({
            "email": adresse,
            "name": v.get("display_name") or "",
            "zustand": zustand,
            "zertifikate": anzahl,
        })
    return sorted(aus, key=lambda p: p["email"])


# Mindestbetrag einer Abbuchung (Stripe). Gegenstück: `config.STRIPE_MIN_CENTS` im Hub.
EINZUG_MINDEST_CENTS = 50


def _nachladebetrag(fehlt: int, rechte: dict) -> int:
    """Was der Hub für den Lauf in EINER Abbuchung einzieht: genau der fehlende Betrag,
    mindestens der Mindestbetrag (seit Hub 0.24.191/193; vorher ein Vielfaches des
    Aufladeschritts). Bewusst nachgebildet und nicht geschätzt: Ein Betrag, den wir
    ankündigen und der dann abweicht, ist schlimmer als gar keine Ankündigung."""
    if fehlt <= 0:
        return 0
    return max(int(fehlt), EINZUG_MINDEST_CENTS)


def hindernisse_blockieren(rechte: dict, fehlt: int, automatik: bool) -> bool:
    """Steht dem Start etwas ENTGEGEN? Ein angekündigter Nachladebetrag nicht.

    Die Unterscheidung ist der Kern: „Es werden 25 € eingezogen" ist eine
    Ankündigung, die bestätigt werden will — kein Hindernis. „Es fehlen 25 €"
    ohne Automatik ist eines.
    """
    if not rechte.get("ok"):
        return True
    return bool(fehlt) and not automatik


def _auto_confirm_setzen(adressen: list[str], provider_id: str, von: str = "admin") -> None:
    """Für diese Postfächer die Einwilligung des Administrators festhalten.

    ⚠️ Das ist eine Befugnis, keine Bequemlichkeit: Das Gateway liest dafür das
    Postfach des jeweiligen Nutzers und handelt in seinem Namen gegenüber der
    Zertifizierungsstelle. Deshalb nur, wenn der Betreiber es in der Rückfrage
    ausdrücklich bestätigt hat — und niemals stillschweigend als Vorgabe.
    Gespeichert in `einwilligung` (seit v1.10.35); das frühere
    `CA_USER_CONFIG[...].auto_confirm` gilt nicht mehr als Einwilligung.

    Der Bezugsweg wird mitgeschrieben: Ein Postfach ohne Bezugsweg fiele bei
    der nächsten Erneuerung auf `assisted_manual` zurück.
    """
    import einwilligung
    import settings_store
    einwilligung.erteilen_viele(adressen, von)

    def _festhalten(cfg):
        for adresse in adressen:
            eintrag = dict(cfg.get(adresse) or {})
            eintrag.setdefault("backend", provider_id)
            cfg[adresse] = eintrag
    settings_store.aendern("CA_USER_CONFIG", _festhalten, nur_bei_aenderung=False)
    log.info("Sammellauf: Einwilligung (%s) für %d Postfächer festgehalten", von, len(adressen))


def _zustimmung_fehlt(provider_id: str, beleg: str) -> str:
    """Leerer Text = alles in Ordnung, sonst die Begründung.

    Nur Anbieter mit hinterlegten Bedingungen verlangen einen Beleg; CASTLE und
    die Direktanbindungen führen keine.
    """
    if not provider_id.startswith(HUB_PRAEFIX) or beleg:
        return ""
    import hub_catalog
    prov = hub_catalog.get(provider_id[len(HUB_PRAEFIX):]) or {}
    if not prov.get("terms_url"):
        return ""
    return ("Den Bedingungen der Zertifizierungsstelle wurde noch nicht "
            f"zugestimmt ({prov.get('label') or provider_id}). Ohne diese "
            "Zustimmung lehnt sie jede Bestellung ab.")


async def vorschau(provider_id: str, adressen: list[str],
                   nur_zertifikate: bool = False) -> dict:
    """Was ein Sammellauf kosten und bewirken würde. Bestellt nichts.

    `adressen` ist die Auswahl des Betreibers; alles Weitere wird hier geprüft,
    nicht dort. Eine Oberfläche, die selbst entscheidet, wer „dran" ist, würde
    beim nächsten Umbau eine andere Antwort geben als der Server.
    """
    import ca_backends, hub_catalog, hub_client

    auswahl = [a.strip().lower() for a in (adressen or []) if a and a.strip()]
    bekannt = {p["email"]: p for p in postfaecher()}

    art = abrechnungsart(provider_id)
    if art is None:
        return {"ok": False,
                "hindernisse": ["Über diesen Bezugsweg lässt sich nicht sammelbestellen: "
                                "er verlangt für jedes Postfach einen Schritt von Hand."],
                "postfaecher": [], "bestellbar": 0, "kosten_cents": 0,
                "abrechnung": None}

    # Ist der Weg überhaupt einsatzbereit? Ohne diese Frage liefe ein Lauf über
    # die DigiCert-Direktanbindung ohne hinterlegten API-Schlüssel los und
    # scheiterte bei jedem einzelnen Postfach.
    backend = ca_backends.get_backend(provider_id)
    if backend.get_name() != provider_id or not backend.is_ready():
        grund = (backend.not_ready_reason() if backend.get_name() == provider_id
                 else f"Bezugsweg {provider_id!r} ist hier nicht eingerichtet.")
        return {"ok": False, "hindernisse": [grund or "Bezugsweg nicht einsatzbereit."],
                "postfaecher": [], "bestellbar": 0, "kosten_cents": 0, "abrechnung": art}

    # ⚠️ ALLE Preisgrössen hier vorbelegen, nicht erst im Guthaben-Zweig: Sie
    # werden unten unbedingt in die Antwort geschrieben; fehlt einer auf einem
    # Weg (etwa über CASTLE), bricht die Vorschau mit einem UnboundLocalError
    # ab — statische Prüfer finden das nicht, weil der Name existiert, nur eben
    # nicht auf jedem Weg. Bei kostenlosen und fremd abgerechneten Wegen sagt 0 hier
    # nichts über Steuer aus; die Angabe ist dort schlicht bedeutungslos.
    netto = brutto = ust = 0
    prov = {}
    # Nur der Katalogweg belastet das Guthaben — nur dort werden Preis,
    # Deckung und Kontingent überhaupt gebraucht.
    rechte = await hub_client.cert_eligibility() if art == GUTHABEN else {"ok": True}

    if art == GUTHABEN:
        # ⚠️ Katalog auffrischen, BEVOR der Preis gelesen wird. Ein frisch
        # gestarteter Prozess hat ihn noch nicht — und ein nicht gefundener
        # Anbieter fiele sonst still auf den Vorgabepreis zurück. Eine
        # Kostenvorschau, die im Zweifel eine falsche Zahl nennt, ist schlimmer
        # als gar keine: Sie wird geglaubt.
        try:
            await hub_catalog.refresh()
        except Exception as exc:
            log.warning("Anbieterkatalog nicht auffrischbar: %s", exc)

        # ⚠️ Die Oberfläche schickt den BEZUGSWEG ("hub:certum_test"), der
        # Katalog führt die ANBIETER ("certum_test"). Beides sieht ähnlich
        # aus und ist es nicht.
        prov = hub_catalog.get(provider_id[len(HUB_PRAEFIX):]) or {}
        if not prov:
            return {"ok": False,
                    "hindernisse": [f"Anbieter {provider_id!r} ist im Katalog nicht "
                                    f"vorhanden — ohne ihn lassen sich die Kosten "
                                    f"nicht bestimmen."],
                    "postfaecher": [], "bestellbar": 0, "kosten_cents": 0,
                    "abrechnung": art}

        roh = prov.get("price_cents")
        # Wie im Hub: 0 heisst kostenlos, fehlend heisst „Vorgabepreis".
        netto = int(roh) if roh is not None else int(rechte.get("cert_price_cents") or 0)
        ust = int(rechte.get("vat_percent", 19) or 0)
        brutto = (netto * (100 + ust) + 50) // 100

    zeilen = []
    for adresse in auswahl:
        p = bekannt.get(adresse)
        if not p and nur_zertifikate:
            # Aufrufer, die S/MIME gerade erst einschalten (Postfachseite): Die
            # Konfiguration ist noch nicht gespeichert, „nicht eingerichtet"
            # wäre hier eine Antwort auf die falsche Frage. Massgeblich ist
            # allein, ob schon ein gültiges Zertifikat vorliegt.
            p = {"email": adresse, "name": "",
                 "zustand": HAT_ZERTIFIKAT if _gueltige_zertifikate(adresse) else BEREIT}
        if not p:
            zeilen.append({"email": adresse, "zustand": "unbekannt",
                           "hinweis": "Postfach ist hier nicht eingerichtet."})
            continue
        zeilen.append({**p, "hinweis": {
            HAT_ZERTIFIKAT: "Hat bereits ein gültiges Zertifikat.",
            KEIN_SMIME: "S/MIME ist für dieses Postfach nicht aktiviert.",
        }.get(p["zustand"], "")})

    bestellbar = [z for z in zeilen if z.get("zustand") == BEREIT]

    # Kontingent: 0 heisst unbegrenzt.
    limit = int(rechte.get("monthly_limit") or 0)
    genutzt = int(rechte.get("used_this_month") or 0)
    frei = max(0, limit - genutzt) if limit else None
    gekappt = len(bestellbar) - frei if (frei is not None and len(bestellbar) > frei) else 0

    tatsaechlich = len(bestellbar) - gekappt
    kosten = tatsaechlich * brutto
    guthaben = int(rechte.get("balance_cents") or 0)
    rechnungskunde = rechte.get("billing_mode") == "invoice"

    # Was die automatische Aufladung ziehen würde. ⚠️ Bei einer Massenoperation
    # ist eine unangekündigte Abbuchung der teuerste Überraschungsmoment — der
    # Betrag gehört VOR den Start, nicht auf den Kontoauszug.
    fehlt = max(0, kosten - guthaben) if not rechnungskunde else 0
    automatik = bool(rechte.get("auto_topup_aktiv"))
    nachladung = _nachladebetrag(fehlt, rechte) if (fehlt and automatik) else 0

    hindernisse = []
    # ⚠️ „Nicht startbereit" ohne Grund ist eine Sackgasse: Der Betreiber sieht
    # einen abgelehnten Start und keinen Hinweis, was zu tun wäre. Auch der Fall
    # „gar nichts zu bestellen" ist deshalb ein Hindernis, obwohl er kein Fehler
    # im engeren Sinn ist.
    if not tatsaechlich:
        if not zeilen:
            hindernisse.append("Keine Postfächer ausgewählt.")
        elif gekappt:
            hindernisse.append(
                f"Monatskontingent erschöpft — {genutzt} von {limit} bereits genutzt.")
        else:
            hindernisse.append(
                "Für keines der ausgewählten Postfächer ist eine Bestellung nötig: "
                "sie haben bereits ein gültiges Zertifikat, oder S/MIME ist für sie "
                "nicht aktiviert.")
    if not rechte.get("ok"):
        hindernisse.append(rechte.get("reason") or rechte.get("error")
                           or "Zertifikatsbezug derzeit nicht möglich.")
    if gekappt:
        hindernisse.append(
            f"Monatskontingent reicht für {frei} von {len(bestellbar)} Bestellungen "
            f"({genutzt} von {limit} bereits genutzt).")
    if fehlt and automatik:
        hindernisse.append(
            f"Guthaben deckt den Lauf nicht ({guthaben/100:.2f} € von "
            f"{kosten/100:.2f} €). Für alle {tatsaechlich} Bestellungen zusammen werden "
            f"in EINER Abbuchung {nachladung/100:.2f} € von Ihrem Zahlungsmittel eingezogen.")
    elif fehlt:
        hindernisse.append(
            f"Guthaben deckt den Lauf nicht: {guthaben/100:.2f} € vorhanden, "
            f"{kosten/100:.2f} € nötig — es fehlen {fehlt/100:.2f} €. "
            f"Bitte vor dem Start aufladen.")

    return {
        "ok": True,
        "anbieter": {"id": provider_id, "label": prov.get("label") or provider_id,
                     "netto_cents": netto, "brutto_cents": brutto,
                     "vat_percent": ust},
        "postfaecher": zeilen,
        "bestellbar": tatsaechlich,
        "uebersprungen": len(zeilen) - tatsaechlich,
        "kosten_cents": kosten,
        "guthaben_cents": guthaben,
        "fehlbetrag_cents": fehlt,
        "automatik_aktiv": automatik,
        "nachladung_cents": nachladung,
        # Wie abgerechnet wird — die Oberfläche muss „kostenlos" und „über den
        # eigenen Vertrag" unterscheiden können. Ein Betrag von 0 heisst je nach
        # Art „umsonst" oder „hier nicht bekannt", und das ist nicht dasselbe.
        "abrechnung": art,
        "kosten_bekannt": art != FREMDVERTRAG,
        # Startbereit heisst: gedeckt, oder die Automatik schliesst die Lücke.
        "startbereit": bool(tatsaechlich) and not hindernisse_blockieren(
            rechte, fehlt, automatik),
        "kontingent_frei": frei,
        "hindernisse": hindernisse,
    }


# ── Der Lauf ─────────────────────────────────────────────────────────────────
# Ein Sammellauf ist langlebig: Hundert Bestellungen dauern Minuten und
# überleben keine Browser-Anfrage. Der Zustand liegt deshalb im Modul, wird
# fortlaufend geschrieben und ist über eine eigene Adresse abfragbar.
#
# ⚠️ NUR EIN LAUF GLEICHZEITIG. Zwei parallele Läufe würden dasselbe Guthaben
# verplanen und dieselben Postfächer doppelt bestellen — beides fällt erst auf,
# wenn das Geld weg ist.

LAEUFT = "laeuft"
PAUSIERT = "pausiert"          # Guthaben erschöpft, wartet auf Entscheidung
FERTIG = "fertig"
ABGEBROCHEN = "abgebrochen"

_lauf: dict | None = None


def _phase(adresse: str) -> str:
    """Wie weit ist die Bestellung für ein Postfach gediehen?

    „Erledigt“ heisst im Lauf nur: bei der Zertifizierungsstelle AUFGEGEBEN.
    Ausgestellt wird danach — bei CASTLE nach Challenge-Mail und Validierung,
    das dauert Minuten. Ohne diesen Stand stünde der Lauf auf „abgeschlossen“,
    während noch nichts ausgestellt ist.
    `ausgestellt` | ACME-Zustand (waiting_challenge, validating, …, error) | "".
    """
    if _gueltige_zertifikate(adresse):
        return "ausgestellt"
    import acme_state
    order = acme_state.get_order(adresse) or {}
    return order.get("status") or ""


def lauf_zustand() -> dict | None:
    """Aktueller Lauf oder None. Kopie — der Aufrufer soll nichts verändern.

    Dazu: `aktuell` (gerade in Arbeit) und je erfolgreich aufgegebener
    Bestellung ihre `phase` (siehe `_phase`)."""
    if not _lauf:
        return None
    z = dict(_lauf)
    z["aktuell"] = _lauf["offen"][0] if _lauf["status"] == LAEUFT and _lauf["offen"] else ""
    z["erledigt"] = [{**e, "phase": _phase(e["email"])} if e.get("ok") else dict(e)
                     for e in _lauf["erledigt"]]
    return z


def lauf_abbrechen() -> bool:
    """Bittet den Lauf, nach der laufenden Bestellung aufzuhören.

    Kein hartes Abbrechen: Eine Bestellung, die bereits bei der
    Zertifizierungsstelle liegt, lässt sich nicht zurücknehmen — sie muss
    zu Ende geführt und verbucht werden, sonst entsteht ein unbezahlter
    Vorgang im Hub.
    """
    if _lauf and _lauf["status"] in (LAEUFT, PAUSIERT):
        _lauf["abbruch_gewuenscht"] = True
        return True
    return False


async def lauf_starten(provider_id: str, adressen: list[str], actor: str = "",
                       ca_terms_accepted_at: str = "",
                       auto_confirm: bool = False) -> dict:
    """Startet einen Sammellauf im Hintergrund. Liefert den Anfangszustand.

    `ca_terms_accepted_at` ist der Beleg, dass jemand den Bedingungen der
    Zertifizierungsstelle zugestimmt hat. Er wird NICHT hier erzeugt: Ein
    Zeitstempel, den der Server sich selbst ausstellt, belegt nichts.
    """
    global _lauf
    import asyncio

    if _lauf and _lauf["status"] in (LAEUFT, PAUSIERT):
        return {"ok": False, "error": "Es läuft bereits ein Sammelvorgang."}

    # ⚠️ Fehlende Zustimmung VOR dem Start abfangen. Sonst scheitert ein
    # Sammellauf je Postfach einzeln an derselben Ursache — jede Bestellung
    # geht zur Gegenstelle, wird dort abgelehnt und kommt als Einzelfehler
    # zurück. Was für alle gleichermassen gilt, gehört vor den Lauf.
    fehlt = _zustimmung_fehlt(provider_id, ca_terms_accepted_at)
    if fehlt:
        return {"ok": False, "error": fehlt}

    # ⚠️ Deckung VOR dem Start prüfen, nicht erst bei der ersten Bestellung.
    # Ohne das startet ein Lauf über hundert Postfächer, bestellt fünf und bleibt
    # dann stehen — mit fünf Bestellungen, die niemand geplant hat. Die Vorschau
    # sagt dasselbe, aber zwischen ihr und dem Start kann Zeit vergehen.
    pruefung = await vorschau(provider_id, adressen)
    if not pruefung.get("ok"):
        return {"ok": False, "error": " ".join(pruefung.get("hindernisse") or
                                               ["Vorschau nicht möglich."])}
    if not pruefung.get("startbereit"):
        return {"ok": False, "error": " ".join(pruefung.get("hindernisse") or
                                               ["Der Lauf ist nicht startbereit."]),
                "fehlbetrag_cents": pruefung.get("fehlbetrag_cents", 0)}

    # ⚠️ NUR die bestellbaren übernehmen, nicht die übergebene Auswahl.
    #
    # Arbeitete der Lauf die gereichte Liste ab, legte er auch für Postfächer
    # Bestellungen an, die die Vorschau als „übersprungen“ ausweist. Bei einem
    # kostenpflichtigen Bezugsweg ist das eine bezahlte Bestellung für ein
    # Postfach, das schon versorgt ist; sichtbar wird es erst auf der Rechnung.
    #
    # Die Auswahl des Betreibers ist ein Wunsch, kein Auftrag: Was davon
    # tatsächlich zu bestellen ist, hat die Vorschau eine Zeile weiter oben
    # bereits entschieden.
    bestellbar = {z["email"] for z in pruefung.get("postfaecher", [])
                  if z.get("zustand") == BEREIT}
    offen = [a.strip().lower() for a in (adressen or [])
             if a and a.strip().lower() in bestellbar]
    if auto_confirm:
        _auto_confirm_setzen(offen, provider_id,
                             von="automatik" if actor == "auto-enrollment" else f"admin:{actor or '?'}")

    # Mehrere Bestellungen, für die Geld eingezogen werden müsste: EINE Abbuchung für den
    # ganzen Lauf statt eine je Zertifikat (der Hub merkt sie als Sammellauf vor). Ein
    # Hub ohne Sammellauf liefert eine leere Kennung: dann zahlt jede Bestellung einzeln.
    sammel_id = ""
    if (pruefung.get("abrechnung") == GUTHABEN and pruefung.get("fehlbetrag_cents")
            and len(offen) >= 2):
        import hub_client
        import uuid
        eingezogen = await hub_client.cert_sammel_start(provider_id[len(HUB_PRAEFIX):], len(offen),
                                                        uuid.uuid4().hex)
        if not eingezogen.get("ok"):
            return {"ok": False, "error": eingezogen.get("error") or "Die Zahlung ist nicht möglich.",
                    "fehlbetrag_cents": eingezogen.get("fehlbetrag_cents", 0)}
        sammel_id = eingezogen.get("sammel_id") or ""

    _lauf = {
        "sammel_id": sammel_id,
        "ca_terms_accepted_at": ca_terms_accepted_at,
        "status": LAEUFT, "anbieter": provider_id, "gestartet_von": actor,
        "offen": offen, "erledigt": [], "gesamt": len(offen),
        "fehlbetrag_cents": 0, "abbruch_gewuenscht": False, "meldung": "",
    }
    asyncio.create_task(_arbeiten())
    return {"ok": True, **lauf_zustand()}


async def lauf_fortsetzen() -> dict:
    """Nach dem Aufladen weitermachen — ohne die bereits erledigten zu wiederholen."""
    global _lauf
    import asyncio
    if not _lauf or _lauf["status"] != PAUSIERT:
        return {"ok": False, "error": "Kein angehaltener Sammelvorgang."}
    _lauf["status"] = LAEUFT
    _lauf["meldung"] = ""
    _lauf["fehlbetrag_cents"] = 0
    asyncio.create_task(_arbeiten())
    return {"ok": True, **lauf_zustand()}


async def _arbeiten() -> None:
    """Arbeitet die offene Liste ab (Hintergrund, wirft nie) und schreibt danach, auch bei Pause,
    Abbruch und Ausnahme, den gepufferten Bezugsweg (`_festhalten_schreiben`) in die Einstellungen."""
    try:
        _festhalten_nachholen()
        await _arbeiten_schleife()
    finally:
        _festhalten_schreiben()


async def _arbeiten_schleife() -> None:
    """Arbeitet die offene Liste ab. Läuft im Hintergrund, wirft nie."""
    import hub_client

    while _lauf and _lauf["status"] == LAEUFT and _lauf["offen"]:
        if _lauf.get("abbruch_gewuenscht"):
            _lauf["status"] = ABGEBROCHEN
            _lauf["meldung"] = "Auf Wunsch beendet."
            await _sammel_beenden()
            return

        adresse = _lauf["offen"][0]
        try:
            # ⚠️ Kurz vor der Bestellung noch einmal nachsehen. Ein Lauf über
            # hundert Postfächer dauert Minuten; in dieser Zeit kann ein
            # Zertifikat eingetroffen sein — aus einer Einzelbestellung, einer
            # automatischen Erneuerung oder einem Hochladen von Hand. Die
            # Prüfung beim Start ist dann veraltet, und bezahlt würde trotzdem.
            if _gueltige_zertifikate(adresse):
                ergebnis = {"email": adresse, "ok": False,
                            "grund": "Übersprungen: hat inzwischen ein gültiges Zertifikat."}
            else:
                ergebnis = await _eine_bestellung(adresse, _lauf["anbieter"],
                                                  _lauf.get("ca_terms_accepted_at", ""),
                                                  _lauf.get("sammel_id", ""))
        except Exception as exc:                      # nie den ganzen Lauf reissen lassen
            log.error("Sammellauf: %s unerwartet gescheitert: %s", adresse, exc)
            ergebnis = {"email": adresse, "ok": False, "grund": str(exc)[:200]}

        # ⚠️ Bei Guthabenmangel NICHT als erledigt vermerken: Die Adresse bleibt
        # vorn in der Liste und wird nach dem Aufladen als Erstes bestellt.
        if ergebnis.get("grund_kurz") == "grossauftrag":
            # Die Grenze betrifft den ganzen Lauf wie fehlendes Guthaben, hilft aber kein Aufladen:
            # anhalten, Adresse bleibt vorn.
            _lauf["status"] = PAUSIERT
            _lauf["meldung"] = ergebnis.get("grund") or "Betrag über der Grenze für Kartenzahlungen."
            return
        if ergebnis.get("grund_kurz") == "guthaben":
            _lauf["status"] = PAUSIERT
            _lauf["fehlbetrag_cents"] = int(ergebnis.get("fehlbetrag_cents") or 0)
            _lauf["meldung"] = ergebnis.get("grund") or "Guthaben erschöpft."
            return

        _lauf["offen"].pop(0)
        _lauf["erledigt"].append(ergebnis)

    if _lauf and _lauf["status"] == LAEUFT:
        _lauf["status"] = FERTIG
        gut = sum(1 for e in _lauf["erledigt"] if e.get("ok"))
        _lauf["meldung"] = f"{gut} von {_lauf['gesamt']} bestellt."
        await _sammel_beenden()


async def _sammel_beenden() -> None:
    """Den nicht verbrauchten Teil des gemeinsamen Einzugs zurückzahlen lassen (einmal je Lauf).
    Wirft nie; scheitert die Rückzahlung, bleibt der Betrag als Guthaben stehen."""
    sid = (_lauf or {}).pop("sammel_id", "") if _lauf else ""
    if not sid:
        return
    try:
        import hub_client
        erg = await hub_client.cert_sammel_beenden(sid)
        if erg.get("erstattet_cents"):
            _lauf["meldung"] = (_lauf.get("meldung", "") +
                                f" {erg['erstattet_cents']/100:.2f} € nicht verbrauchter Abbuchung zurückgezahlt.").strip()
    except Exception as exc:                          # nie den Lauf reissen lassen
        log.error("Sammellauf: Rest konnte nicht zurückgezahlt werden: %s", exc)


def _automatisch_erneuern(adresse: str, provider_id: str) -> None:
    """Nach gestarteter Sammel-/Auto-Bestellung: Bezugsweg und „Automatisch
    erneuern“ festhalten. Setzte nur der Haken in der Oberfläche `auto_renew`,
    erneuerte der tägliche Lauf so bestellte Postfächer nie, es käme nur die
    Ablaufwarnung an die Verwaltung. Ein ausdrücklich abgewählter
    Haken (auto_renew False) bleibt abgewählt."""
    # ⚠️ Nicht je Postfach in die Einstellungen schreiben: `aendern()` schreibt die ganze settings.json
    # (bei tausenden Postfächern mehrere hundert KiB je Aufruf, mal Zahl der Postfächer). Stattdessen
    # sofort in eine kleine Anhängedatei (O(1), übersteht einen Absturz) und gesammelt alle
    # FESTHALTEN_PUFFER Postfächer sowie bei Ende, Pause, Abbruch und Ausnahme in die Einstellungen.
    _festhalten_merken(adresse, provider_id)
    if len(_festhalten_offen) >= FESTHALTEN_PUFFER:
        _festhalten_schreiben()


FESTHALTEN_PUFFER = 50
_festhalten_offen: dict[str, str] = {}      # Adresse → Anbieter, noch nicht in CA_USER_CONFIG
_festhalten_sperre = threading.Lock()       # Vormerken und Schreiben können aus verschiedenen Fäden kommen


def _festhalten_journal():
    import config
    from pathlib import Path
    return Path(config.DATA_DIR) / "sammel_festhalten.jsonl"


def _festhalten_merken(adresse: str, provider_id: str) -> None:
    """Vormerken (Speicher und Anhängedatei, Rechte 600)."""
    import json
    import os
    with _festhalten_sperre:
        _festhalten_offen[adresse] = provider_id
    try:
        fd = os.open(_festhalten_journal(), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps({"a": adresse, "p": provider_id}) + "\n")
    except OSError as exc:
        log.warning("Sammellauf: Vormerkung des Bezugswegs für %s nicht gesichert: %s", adresse, exc)


def _festhalten_schreiben() -> None:
    """Alle vorgemerkten Postfächer in EINEM Schritt nach CA_USER_CONFIG; danach die Anhängedatei
    löschen. Wirft nie; scheitert das Schreiben, bleibt alles vorgemerkt (Speicher und Datei)."""
    with _festhalten_sperre:
        eintraege = dict(_festhalten_offen)
    if not eintraege:
        return
    import settings_store

    def _festhalten(cfg):
        for adresse, provider_id in eintraege.items():
            eintrag = dict(cfg.get(adresse) or {})
            # Bezugsweg = der Anbieter, über den gerade bestellt wurde. Ein setdefault
            # ließe einen alten, abweichenden stehen — verlängern würde dann ein anderer
            # Anbieter als der, der ausgestellt hat.
            eintrag["backend"] = provider_id
            eintrag.setdefault("auto_renew", True)
            if eintrag != (cfg.get(adresse) or {}):
                cfg[adresse] = eintrag
    try:
        settings_store.aendern("CA_USER_CONFIG", _festhalten)      # unverändert → nichts schreiben
    except Exception as exc:                                       # noqa: BLE001
        log.error("Sammellauf: Bezugsweg von %d Postfächern nicht festgehalten: %s", len(eintraege), exc)
        return
    with _festhalten_sperre:
        for adresse in eintraege:
            if _festhalten_offen.get(adresse) == eintraege[adresse]:
                _festhalten_offen.pop(adresse, None)
        leer = not _festhalten_offen
    if leer:
        try:
            _festhalten_journal().unlink(missing_ok=True)
        except OSError as exc:
            log.warning("Sammellauf: Anhängedatei nicht gelöscht: %s", exc)


def _festhalten_nachholen() -> None:
    """Vormerkungen eines abgebrochenen Laufs (Absturz, Neustart) aus der Anhängedatei übernehmen und
    festhalten. Ohne das fiele ein bereits bestelltes Postfach ohne Bezugsweg bei der nächsten
    Erneuerung auf `assisted_manual` zurück."""
    import json
    try:
        zeilen = _festhalten_journal().read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    n = 0
    for z in zeilen:
        try:
            e = json.loads(z)
            with _festhalten_sperre:
                _festhalten_offen[str(e["a"])] = str(e["p"])
            n += 1
        except (ValueError, KeyError, TypeError):
            continue                                  # halb geschriebene letzte Zeile
    if n:
        log.info("Sammellauf: %d vorgemerkte Bezugswege eines früheren Laufs werden festgehalten", n)
    _festhalten_schreiben()


async def _eine_bestellung(adresse: str, provider_id: str,
                           ca_terms_accepted_at: str = "", sammel_id: str = "") -> dict:
    """Eine einzelne Bestellung über denselben Weg wie die Einzelbestellung."""
    import ca_backends, settings_store

    cfg = dict((settings_store.get("CA_USER_CONFIG") or {}).get(adresse) or {})
    backend = ca_backends.get_backend(provider_id)
    # ⚠️ get_backend() liefert bei unbekanntem Namen NICHT None, sondern
    # `assisted_manual` — ein stiller Rückfall, der hier eine Bestellung über den
    # falschen Bezugsweg erzeugt hätte. Deshalb wird gegengeprüft, was man
    # bekommen hat, statt nur auf None zu prüfen.
    if not backend or backend.get_name() != provider_id:
        return {"email": adresse, "ok": False,
                "grund": f"Bezugsweg {provider_id} unbekannt — Lauf abgebrochen, "
                         f"damit nichts über einen anderen Weg bestellt wird."}
    try:
        # ⚠️ Der Zustimmungsbeleg MUSS mit. Ohne ihn lehnt die Gegenstelle bei
        # jedem Anbieter mit Bedingungen ab — jede Bestellung eines Sammellaufs
        # einzeln und erst nach dem Start.
        await backend.initiate_renewal(
            adresse, cfg, extra={"ca_terms_accepted_at": ca_terms_accepted_at,
                                 "sammel_id": sammel_id})
        _automatisch_erneuern(adresse, provider_id)
        return {"email": adresse, "ok": True, "grund": ""}
    except Exception as exc:
        import acme_state
        if isinstance(exc, acme_state.EinwilligungFehlt):
            # Kein Fehler des Laufs: Der Postfachinhaber wird gefragt; nach
            # seiner Zustimmung startet die Bestellung von selbst.
            import einwilligung
            if n := einwilligung.abgelehnt(adresse):
                return {"email": adresse, "ok": False,
                        "grund": f"Der Postfachinhaber hat am {settings_store.ortsdatum(n['am'])} {n.get('art', 'abgelehnt')}. Neu fragen "
                                 "kannst du ihn auf der S/MIME-Seite beim Postfach."}
            einwilligung.anfrage_senden(adresse, provider_id, ca_terms_accepted_at,
                                        von=(_lauf or {}).get("gestartet_von", ""))
            return {"email": adresse, "ok": False, "angefragt": True,
                    "grund": "Zustimmung beim Postfachinhaber angefragt — bestellt wird nach seiner Zustimmung."}
        text = str(exc)
        # Guthabenmangel ist der einzige Fehler, der den ganzen Lauf betrifft —
        # alle weiteren Bestellungen scheitern genauso. Deshalb gesondert.
        fehlbetrag = getattr(exc, "fehlbetrag_cents", 0)
        if hasattr(exc, "schwelle_cents"):                   # GrossauftragAbgelehnt: kein Aufladen
            return {"email": adresse, "ok": False, "grund": text[:200], "grund_kurz": "grossauftrag"}
        if "uthaben" in text or fehlbetrag:
            return {"email": adresse, "ok": False, "grund": text[:200],
                    "grund_kurz": "guthaben", "fehlbetrag_cents": fehlbetrag}
        return {"email": adresse, "ok": False, "grund": text[:200]}


async def auto_enroll_vorschau(adressen: list[str]) -> dict:
    """Was löst das Einschalten von S/MIME für diese Postfächer aus? (Bestellbar, Kosten, Hindernisse.)

    Gemeinsame Quelle der Rückfrage beim Speichern der Postfachliste und der Massenaktion auf
    Filtertreffer. Die Entscheidung liegt hier und nicht im Browser — dort sind weder der
    eingestellte Bezugsweg noch der Preis bekannt.

    ⚠️ `nur_zertifikate` ist zwingend: Die Postfächer werden GERADE erst eingeschaltet und stehen
    noch nicht in der gespeicherten Konfiguration; sonst gälten sie als „hier nicht eingerichtet“,
    die Vorschau meldete null bestellbare — bestellt würde trotzdem, denn der Lauf startet nach dem
    Speichern."""
    import settings_store
    adressen = [a for a in (adressen or []) if a]
    if not adressen:
        return {"aktiv": False, "grund": "keine neu eingeschalteten Postfächer"}
    if not settings_store.get("SMIME_AUTO_ENROLL"):
        return {"aktiv": False, "grund": "automatische Bestellung ist ausgeschaltet"}
    weg = (settings_store.get("SMIME_AUTO_ENROLL_CA") or "").strip()
    if not weg:
        return {"aktiv": False, "grund": "kein Bezugsweg gewählt"}
    v = await vorschau(weg, adressen, nur_zertifikate=True)
    return {
        "aktiv": True, "bezugsweg": weg,
        "bestellbar": v.get("bestellbar", 0),
        "kosten_cents": v.get("kosten_cents", 0),
        "nachladung_cents": v.get("nachladung_cents", 0),
        "guthaben_cents": v.get("guthaben_cents", 0),
        "abrechnung": v.get("abrechnung"),
        "kosten_bekannt": v.get("kosten_bekannt", True),
        "startbereit": v.get("startbereit", False),
        "hindernisse": v.get("hindernisse", []),
        "anbieter": (v.get("anbieter") or {}).get("label", weg),
    }
