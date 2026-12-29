"""Verteilung einer neuen Add-in-Fassung: Handlungsbedarf oder nur Warten?

ZWECK
-----
Steht ein Postfach noch auf der alten Fassung des Verfassen-Add-ins, ist das
nicht immer ein Auftrag „Admin Center → Integrierte Apps → Aktualisieren“:
Oft ist das längst geschehen, und Exchange verteilt die neue Fassung nur noch
Postfach für Postfach (einige aktuell, einige alt, einzelne ohne
Installation). Dann kann der Betreiber nichts tun und darf keine
Handlungsanweisung bekommen.

DIE EINE SOLL-FUNKTION (`einordnen`)
------------------------------------
Für Postfachprüfung (health_check) UND Abnahme/Aufgabe (abnahme) — damit beide
nicht auseinanderlaufen:

* AKTUELL         — das Postfach hat die Soll-Fassung (oder eine neuere).
* AKTUALISIEREN   — noch KEIN Postfach wurde je auf der Soll-Fassung gesehen:
                    Das Manifest-Update im Admin Center steht aus.
* VERTEILUNG      — mindestens ein Postfach hat sie schon, dieses noch nicht,
                    und seit dem ersten Sichten sind < 72 h vergangen. Kein
                    Handlungsbedarf: Exchange verteilt (laut Microsoft bis 72 h).
* ZUWEISUNG       — 72 h nach dem ersten Sichten noch nicht da: vermutlich ist
                    das Postfach nicht in der Zuweisung (Add-ins an alle).
* NICHT_INSTALLIERT — vor Ablauf des Fensters neutral (Teilzuweisung möglich,
                    oder die Verteilung kommt noch); danach wie ZUWEISUNG.

Den Zeitpunkt der Aktualisierung im Admin Center sieht das Gateway nicht. Die
Uhr startet deshalb beim frühesten Prüflauf, der ein Postfach auf der
Soll-Fassung sah (`_ADDIN_VERTEILUNG`, je Add-in und Soll-Fassung; eine neue
Soll-Fassung beginnt neu).

KATALOG (seit v1.12.161)
------------------------
`Get-App -OrganizationApp -PrivateCatalog` zeigt app-only die Fassung im
Katalog „Integrierte Apps“ (Minuten nach dem Klick auf „Aktualisieren“ schon
neu, das Postfach unter Umständen noch tagelang alt). Ist sie bekannt,
entscheidet SIE, ob aktualisiert wurde — nicht erst das erste Postfach. Die Uhr
startet dann beim ersten Prüflauf, der den Katalog auf der Soll-Fassung sah.
Ohne Katalogwert (Abfrage gescheitert, ältere Läufe) gilt die Regel oben.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import settings_store

KEY = "_ADDIN_VERTEILUNG"
# Wie lange Microsoft für die Verteilung braucht. Quelle: Microsoft Learn, „Deploy Office
# Add-ins in the Microsoft 365 admin center“ (…/microsoft-365/admin/manage/manage-deployment-of-add-ins):
# „Office Add-ins can take 24-72 hours to appear on the ribbon.“ und „Users might need to
# relaunch the relevant Office application to view the add-in icon on the ribbon.“
# 72 ist die Obergrenze dieser Angabe. Alle Texte nennen die Zahl aus dieser Konstante
# (tests/test_verteilung_frist.py); eine Verteilung seit über dieser Frist gilt als gescheitert.
STUNDEN = 72
FENSTER = timedelta(hours=STUNDEN)

AKTUELL = "aktuell"
AKTUALISIEREN = "aktualisieren"
VERTEILUNG = "verteilung"
ZUWEISUNG = "zuweisung"
NICHT_INSTALLIERT = "nicht_installiert"
# Exchange meldet dem Postfach keine Fassung, Outlook hat aber den Code des Add-ins gemeldet
# (addin_laufzeit). Get-App -Mailbox liefert Add-ins aus „Integrierte Apps“ laut Microsoft nicht;
# die Messung schlägt deshalb ein leeres Get-App-Ergebnis. Nur Anzeige und Abnahme kennen diese
# Lage, `einordnen` selbst liefert sie nie.
GEMESSEN = "gemessen"


def _tupel(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(t) for t in str(v).split("."))
    except ValueError:
        return (0,)


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def ist_aktuell(ist: str, soll: str) -> bool:
    return bool((ist or "").strip()) and _tupel(ist) >= _tupel(soll)


def erstmals(art: str, soll: str) -> datetime | None:
    """Frühester Prüflauf, der ein Postfach auf `soll` sah — None, wenn noch nie
    (oder nur für eine frühere Soll-Fassung)."""
    e = (settings_store.get(KEY) or {}).get(art) or {}
    if e.get("version") != soll or not e.get("erstmals"):
        return None
    try:
        return datetime.strptime(e["erstmals"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def gesehen(art: str, soll: str, ist: str, jetzt: datetime | None = None) -> None:
    """Ein Prüflauf sah ein Postfach mit Fassung `ist`. Ist es die Soll-Fassung
    und die Uhr läuft für sie noch nicht, startet sie jetzt."""
    if not ist_aktuell(ist, soll) or erstmals(art, soll) is not None:
        return
    stand = dict(settings_store.get(KEY) or {})
    stand[art] = {"version": soll, "erstmals": _iso(jetzt or _jetzt())}
    settings_store.force_update({KEY: stand})


KATALOG_KEY = "_ADDIN_KATALOG"
NACHLAUF = timedelta(hours=1)       # so lange gilt ein bestätigtes Hochladen, auch wenn Exchange das Add-in noch nicht nennt


def katalog_gelesen(art: str, version: str, jetzt: datetime | None = None,
                    zuweisung: dict | None = None) -> None:
    """Ein Prüflauf las die Katalogfassung `version` ("" = nicht im Katalog).
    `zuweisung`: {"gesendet": True} direkt nach dem Hochladen (an alle verlangt, noch nicht gelesen), sonst {"an": ProvidedTo, "standard": DefaultStateForUser, "benutzer": Zahl der Einträge der
    UserList} — nur Kennzahlen, die Liste selbst wird nicht gespeichert (bei vielen Postfächern groß)."""
    stand = dict(settings_store.get(KATALOG_KEY) or {})
    alt = stand.get(art) or {}
    jetzt = jetzt or _jetzt()
    zeit = _iso(jetzt)
    hochgeladen = _zeit(alt.get("gesehen")) if (alt.get("zuweisung") or {}).get("gesendet") else None
    if not version and hochgeladen and jetzt - hochgeladen < NACHLAUF:
        return                                       # Exchange kennt es noch nicht; „noch nicht hochgeladen“ wäre falsch
    eintrag = {"version": version, "gelesen": zeit,
               "gesehen": alt.get("gesehen") if alt.get("version") == version and alt.get("gesehen") else zeit}
    # None = nicht gefragt, der letzte Wert gilt weiter. Gefragt und keine Angabe erhalten ist etwas anderes: Der alte Wert
    # kann unsere eigene Annahme nach dem Hochladen sein und darf dann nicht als gelesen weitergelten.
    z = alt.get("zuweisung") if zuweisung is None else zuweisung
    if isinstance(z, dict):
        eintrag["zuweisung"] = {"an": str(z.get("an", "")), "standard": str(z.get("standard", "")),
                                "benutzer": int(z.get("benutzer") or 0), **({"gesendet": True} if z.get("gesendet") else {})}
    if alt != eintrag:
        stand[art] = eintrag
        settings_store.force_update({KATALOG_KEY: stand})


def durch_postfach_belegt(art: str, jetzt: datetime | None = None) -> None:
    """Ein Postfach benutzt erstmals die neue Generation des Manifests: Dann liegt sie im Admin Center, auch wenn sie von
    Hand hochgeladen wurde und Exchange das Nachlesen verweigert. Sonst bliebe die Aufgabe zum Hochladen für immer offen.
    Ein gelesener Katalogstand mit der Soll-Fassung bleibt, wie er ist (samt Zeitpunkt des Hochladens)."""
    import abnahme
    soll = str(abnahme._addin_stand(art).get("version") or "").strip()
    if not soll or ist_aktuell(str(katalog(art).get("version") or ""), soll):
        return
    katalog_gelesen(art, soll, jetzt)
    stand = dict(settings_store.get(KATALOG_KEY) or {})
    stand[art] = {**stand[art], "belegt": True}
    settings_store.force_update({KATALOG_KEY: stand})
    import aufgaben
    aufgaben.vergessen()


def katalog_gescheitert(art: str, grund: str) -> None:
    """Die Abfrage für dieses Add-in scheiterte. Der letzte Stand bleibt für Prüfungen stehen (eine Drosselung ist kein
    Befund), die Einrichtung zeigt ihn aber nicht mehr als heutigen. Die nächste gelungene Abfrage löscht den Vermerk."""
    stand = dict(settings_store.get(KATALOG_KEY) or {})
    eintrag = {**(stand.get(art) or {}), "fehler": grund[:200]}
    if eintrag != stand.get(art):
        stand[art] = eintrag
        settings_store.force_update({KATALOG_KEY: stand})


_VERWEIGERT = re.compile(r"\b403\b|\bForbidden\b|ErrorAccessDenied", re.I)
VERWEIGERT = "Microsoft verweigert dem Gateway diese Abfrage zurzeit (403)."


def verweigert(fehler: str) -> bool:
    """Lehnt Exchange die Abfrage ab, statt nur gestört zu sein? Dann ändert Warten nichts: Seit dem 26.12.2026
    beantwortet Exchange Online `Get-App -OrganizationApp` für App-Anmeldungen mit 403, mit Administrator-Anmeldung geht
    es (in zwei Tenants gemessen); `Get-App -Mailbox` geht weiter. Der letzte Stand gilt dann, mit Datum; neu liest ihn
    das Hochladen."""
    return bool(_VERWEIGERT.search(fehler or ""))


def fehler(art: str) -> str:
    """Grund der letzten gescheiterten Katalogabfrage, leer = die letzte gelang."""
    e = (settings_store.get(KATALOG_KEY) or {}).get(art)
    return str(e.get("fehler") or "") if isinstance(e, dict) else ""


def zuweisung_text(art: str) -> str:
    """Wem der Katalog das Add-in zuweist — „alle“, „bestimmte Benutzer (n)“ oder der Rohwert; leer, wenn
    nie gelesen. Quelle: Get-App -OrganizationApp -PrivateCatalog (ProvidedTo, UserList)."""
    z = (katalog(art).get("zuweisung") or {})
    an = str(z.get("an") or "").strip()
    if not an:
        return ""
    if an.lower() == "everyone":
        return "alle"
    if an.lower() == "specificusers":
        return f"bestimmte Benutzer ({int(z.get('benutzer') or 0)})"
    return an


def katalog(art: str) -> dict:
    """{"version", "gesehen", "gelesen"} — leer, wenn nie gelesen."""
    e = (settings_store.get(KATALOG_KEY) or {}).get(art)
    return e if isinstance(e, dict) and "version" in e else {}


def _zeit(s: str) -> datetime | None:
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def im_katalog_aktuell(art: str, soll: str) -> bool | None:
    """True/False, wenn der Katalog gelesen wurde — None, wenn unbekannt."""
    k = katalog(art)
    if not k:
        return None
    return ist_aktuell(k.get("version") or "", soll)


def einordnen(art: str, soll: str, ist: str, jetzt: datetime | None = None,
              seit: datetime | None = None) -> str:
    """Lage EINES Postfachs (siehe Modulkopf).

    `seit`: seit wann das Postfach im Gateway aktiviert ist (aktiviert_seit).
    Die 72-h-Frist läuft frühestens ab dann. Ein eben angelegtes Postfach
    bekommt das Add-in (an „Jeder“ zugewiesen) erst nach Stunden; zählte die
    Frist nur ab dem ersten Postfach mit der neuen Fassung, gälte es sofort
    als „seit über 72 Stunden nicht ausgeliefert“."""
    if ist_aktuell(ist, soll):
        return AKTUELL
    # Katalog alt: wie ohne Katalog (kein Postfach kann neuer sein als er).
    kat = im_katalog_aktuell(art, soll)
    beginn = erstmals(art, soll)
    if kat:
        k_beginn = _zeit(katalog(art).get("gesehen"))
        beginn = min(b for b in (beginn, k_beginn) if b) if (beginn or k_beginn) else None
    if beginn is None:
        return NICHT_INSTALLIERT if not (ist or "").strip() else AKTUALISIEREN
    if seit is not None and seit > beginn:
        beginn = seit
    if (jetzt or _jetzt()) - beginn < FENSTER:
        return NICHT_INSTALLIERT if not (ist or "").strip() else VERTEILUNG
    return ZUWEISUNG


BEREIT_UNBEKANNT = "unbekannt"
BEREIT_HOCHLADEN = "hochladen"
BEREIT_VERTEILUNG = "verteilung"
BEREIT_FERTIG = "fertig"


def bereitstellung(art: str, soll: str, jetzt: datetime | None = None) -> dict:
    """Stand der Bereitstellung als Ganzes (Einrichtungsassistent), nicht je
    Postfach: Zeigt der Katalog „Integrierte Apps“ die Soll-Fassung?

    * unbekannt  — Katalog nie gelesen oder die Abfrage scheiterte: der Handweg
                   bleibt, der Stand ist nicht behauptet.
    * hochladen  — Katalog hat die Soll-Fassung nicht: im Admin Center
                   hochladen bzw. aktualisieren.
    * verteilung — Katalog hat sie, seit < 72 h: Microsoft verteilt, weitermachen.
    * fertig     — seit ≥ 72 h im Katalog; ob jedes Postfach sie hat, zeigt
                   die Postfachprüfung (einordnen).
    `seit` ist der Zeitpunkt, zu dem ein Lauf die Fassung im Katalog erstmals
    sah — der Klick im Admin Center selbst ist dem Gateway nicht sichtbar."""
    kat = im_katalog_aktuell(art, soll)
    if kat is None:
        return {"zustand": BEREIT_UNBEKANNT, "seit": ""}
    if not kat:
        return {"zustand": BEREIT_HOCHLADEN, "seit": ""}
    seit = _zeit(katalog(art).get("gesehen"))
    jetzt = jetzt or _jetzt()
    zustand = BEREIT_VERTEILUNG if (seit is None or jetzt - seit < FENSTER) else BEREIT_FERTIG
    return {"zustand": zustand, "seit": _iso(seit) if seit else ""}


def bereitstellung_text(stand: dict) -> tuple[str, str]:
    """(Zustandsfarbe der Statuszeile, Satz) zu `bereitstellung()`."""
    z, seit = stand.get("zustand"), stand.get("seit") or ""
    if z == BEREIT_HOCHLADEN:
        return ("warnung", "Im Admin Center noch nicht bereitgestellt, oder dort liegt eine alte "
                           "Fassung. Lade das Add-in hoch (Schritte unten) und klicke danach auf „Stand prüfen“.")
    if z == BEREIT_VERTEILUNG:
        return ("ok", "Verteilung läuft" + (f" seit {settings_store.ortszeit(seit)}" if seit else "")
                + f". Microsoft verteilt das Add-in bis zu {STUNDEN} Stunden lang — du kannst mit der "
                  "Einrichtung weitermachen. Ein geöffnetes Outlook zeigt es oft erst nach einem Neustart.")
    if z == BEREIT_FERTIG:
        return ("ok", f"Im Katalog seit über {STUNDEN} Stunden. Ob jedes Postfach das Add-in hat, zeigt die Postfachprüfung.")
    return ("aus", "Stand wird abgefragt … Bleibt er unbekannt, liest „Stand prüfen“ den Katalog „Integrierte Apps“ "
                   "erneut; die Schritte unten gelten in jedem Fall.")


def bereitstellung_erledigt(zustand: str) -> bool:
    """Der Schritt „Add-in bereitstellen“ gilt als erledigt, sobald die Soll-Fassung
    im Katalog gesehen wurde (verteilung oder fertig)."""
    return zustand in (BEREIT_VERTEILUNG, BEREIT_FERTIG)


def _angekommen(art: str, soll: str, seit: str, aktive: set[str]) -> set[str]:
    """Aktive Postfächer mit der neuen Fassung. Zuerst zählt, welche Fassung Exchange dem Postfach meldet, dann beim
    Verfassen-Add-in die Generation, die Outlook meldet. Nur wo beides schweigt, gilt die Benutzung seit dem Hochladen:
    Sie zählte sonst auch das alte Add-in, das bis zum Austausch weiterarbeitet."""
    import addin_laufzeit
    import addin_umstieg
    import gesundheit_store
    import mailbox_match
    schluessel = mailbox_match.build_key_index(settings_store.get("MAILBOX_CONFIG") or {})
    gemeldet: dict[str, str] = {}
    for adresse, h in gesundheit_store.alle().items():
        c = ((h or {}).get("checks") or {}).get("addin_" + art) if isinstance(h, dict) else None
        if isinstance(c, dict) and (c.get("ist") or "").strip():
            gemeldet[schluessel.get(adresse.lower(), adresse)] = c["ist"].strip()
    neu = {pf for pf, ist in gemeldet.items() if ist_aktuell(ist, soll)}
    if art == "verfassen" and addin_umstieg.MANIFEST_GENERATION > 1:
        return aktive & (neu | addin_laufzeit.umgestellt(addin_umstieg.MANIFEST_GENERATION))
    return aktive & (neu | (addin_laufzeit.benutzt_seit(art, seit) - set(gemeldet)))


def uebersicht(addins: list[dict], jetzt: datetime | None = None) -> dict:
    """Je Add-in eine Zeile für die Einrichtung: Fassung im Gateway und im Admin Center, ob Hochladen nötig ist, und in
    wie vielen Postfächern Outlook es seit dem Hochladen benutzt hat. `addins`: [{art, name, fassung, grund}].

    status: aktuell | noetig | zuweisung (nicht allen zugewiesen) | unbekannt (Katalog nie gelesen oder die Abfrage
    scheiterte). Verweigert Exchange die Abfrage (`verweigert`), gilt der letzte Stand, und `sperre` sagt es."""
    import verarbeitung
    jetzt = jetzt or _jetzt()
    aktive = {k for k, v in (settings_store.get("MAILBOX_CONFIG") or {}).items() if verarbeitung.aktiv(v)}
    zeilen, gelesen, sperre = [], [], False
    for a in addins:
        art, soll, k = a["art"], a["fassung"], katalog(a["art"])
        dort = (k.get("version") or "").strip()
        gelesen += [k["gelesen"]] if k.get("gelesen") else []
        grund = fehler(art)
        sperre = sperre or verweigert(grund)
        z = {"art": art, "name": a["name"], "gateway": soll, "admin": dort, "hinweis": "", "verteilt": 0, "gesamt": len(aktive)}
        an, ohne_angabe = zuweisung_text(art), k.get("zuweisung") is not None and not zuweisung_text(art)
        if grund and not (verweigert(grund) and dort):
            z.update(status="unbekannt", hinweis=VERWEIGERT if verweigert(grund) else f"Abfrage gescheitert: {grund}")
        elif not k or not soll:
            z["status"] = "unbekannt"
        elif not dort:
            z.update(status="noetig", hinweis="noch nicht hochgeladen")
        elif not ist_aktuell(dort, soll):
            z.update(status="noetig", hinweis=a.get("grund") or "")
        elif an and an != "alle":
            z.update(status="zuweisung", hinweis=f"nicht allen zugewiesen, sondern: {an}")
        else:
            seit = _zeit(k.get("gesehen"))
            z["status"] = "aktuell"
            if _tupel(dort) > _tupel(soll + ".0" * (len(_tupel(dort)) - len(_tupel(soll)))):
                z["hinweis"] = f"Im Admin Center liegt eine neuere Fassung ({dort})."
            elif seit and jetzt - seit < FENSTER:
                z["hinweis"] = f"wird verteilt seit {settings_store.ortszeit(k['gesehen'])}"
            if (k.get("zuweisung") or {}).get("gesendet"):
                z["hinweis"] = "Zuweisung an alle gesendet, noch nicht bestätigt. „Neu prüfen“ liest sie nach."
            elif ohne_angabe:
                z["hinweis"] = "Wem es zugewiesen ist, gibt Exchange nicht an. Sieh im Admin Center unter „Integrierte Apps“ nach."
        if z["status"] in ("aktuell", "zuweisung") and k.get("gesehen"):
            z["verteilt"] = len(_angekommen(art, soll, k["gesehen"], aktive))
        zeilen.append(z)
    return {"zeilen": zeilen, "noetig": sum(z["status"] == "noetig" for z in zeilen),
            "unbekannt": sum(z["status"] == "unbekannt" for z in zeilen),
            "sperre": "" if not sperre else f"{VERWEIGERT} " + (
                "„Hochladen“ liest den Stand mit deiner Anmeldung neu und lädt nur hoch, was fehlt."
                if any(z["status"] in ("noetig", "unbekannt") for z in zeilen) else "Du musst nichts tun: Nach dem letzten bekannten Stand ist alles aktuell."),
            # Der älteste Stand: Der neueste ließe eine Zeile frisch aussehen, die es nicht ist.
            "gelesen": settings_store.ortszeit(min(gelesen)) if gelesen else ""}


ZUWEISUNG_WEG = ("Admin Center → Einstellungen → Integrierte Apps → Add-in → Benutzer: "
                 f"an alle (Jeder) zuweisen. Seit über {STUNDEN} Stunden hat Exchange die neue "
                 "Fassung diesem Postfach nicht ausgeliefert.")
AKTUALISIEREN_WEG = ("Einrichtung → Verfassen-Add-in → „Integrierte Apps öffnen“ → Add-in → "
                     f"Aktualisieren. Exchange verteilt die neue Fassung danach binnen bis "
                     f"zu {STUNDEN} Stunden.")


def aktualisieren_weg(art: str, rechte_neu: bool = False) -> str:
    """Weg zum Aktualisieren je Add-in — der Abschnitt in der Einrichtung
    unterscheidet sich, der Schritt im Admin Center nicht.

    „…und die neuen Berechtigungen bestätigen“ nur, wenn sich <Permissions>
    wirklich geändert hat (Stand `rechte_neu`, seit v1.12.161) — bis dahin
    stand es immer da, auch bei einem bloß neuen Namen."""
    weg = AKTUALISIEREN_WEG
    if rechte_neu:
        weg = weg.replace("Aktualisieren.", "Aktualisieren und die neuen Berechtigungen bestätigen.", 1)
    if art == "knopf":
        return weg.replace("Einrichtung → Verfassen-Add-in", "Einrichtung → Outlook Add-in → Knopf", 1)
    if art == "senden":
        return weg.replace("Einrichtung → Verfassen-Add-in", "Einrichtung → S/MIME-Optionen", 1)
    return weg


# ── Hybrid-Nutzer: Abruf statt Get-App (seit v1.12.69) ────────────────────────
#
# Für Hybrid-Nutzer stellt der Betreiber die Add-ins in Exchange LOKAL bereit
# (New-App in der Exchange-Verwaltungsshell) — das Microsoft 365 Admin Center
# kann es nicht („Add-in deployment to an Exchange on-premises Mailbox“ steht
# dort unter „nicht unterstützt“). Get-App, mit dem die Postfachprüfung die
# Fassung liest, gibt es nur in Exchange Online; die lokale Verwaltungsshell
# erreicht das Gateway nicht. Der einzige Beleg, dass die Bereitstellung wirkt,
# ist deshalb ein Abruf aus Outlook: Das Verfassen-Add-in holt die Signatur,
# der Knopf ebenso. Gemerkt wird je Postfach-Eintrag und Add-in der Tag des
# letzten Abrufs — höchstens ein Schreibvorgang je Tag und Add-in.

LOKAL_KEY = "_ADDIN_LOKAL"


def _eintrag_schluessel(adresse: str) -> str:
    import mailbox_match
    a = (adresse or "").strip().lower()
    return mailbox_match.match_sender_key(settings_store.get("MAILBOX_CONFIG") or {}, a) or a


def lokal_gesehen(adresse: str, art: str, client: str = "", jetzt: datetime | None = None) -> None:
    """Abruf des Add-ins `art` (verfassen|knopf) durch den Hybrid-Nutzer `adresse`.
    Nur für Hybrid-Nutzer aufrufen (exo_mailboxes.ist_hybrid)."""
    schluessel = _eintrag_schluessel(adresse)
    if not schluessel:
        return
    tag = (jetzt or _jetzt()).strftime("%Y-%m-%d")
    stand = settings_store.get(LOKAL_KEY) or {}
    alt = ((stand.get(schluessel) or {}).get(art) or {}) if isinstance(stand, dict) else {}
    if alt.get("tag") == tag:
        return
    neu = dict(stand) if isinstance(stand, dict) else {}
    eintrag = dict(neu.get(schluessel) or {})
    eintrag[art] = {"tag": tag, "client": (client or "")[:20]}
    neu[schluessel] = eintrag
    settings_store.force_update({LOKAL_KEY: neu})


def lokal_stand(adresse: str, art: str) -> dict:
    """{tag, client} des letzten Abrufs — {} wenn nie gesehen."""
    stand = settings_store.get(LOKAL_KEY) or {}
    if not isinstance(stand, dict):
        return {}
    return dict((stand.get(_eintrag_schluessel(adresse)) or {}).get(art) or {})
