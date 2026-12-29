"""Umstieg auf eine neue Generation der Outlook-Manifeste — erst das Verfassen-Add-in, dann das Knopf-Add-in.

Mit Generation 2 zieht die Auswahl der Signatur vom Knopf-Add-in in das Verfassen-Add-in um. Outlook übernimmt ein
neues Manifest je Postfach bis zu drei Tage später, jedes zu seinem eigenen Zeitpunkt. Ein Postfach mit neuem
Knopf-Add-in und altem Verfassen-Add-in hätte keinen Weg mehr zur Auswahl. Deshalb gibt das Gateway das neue
Knopf-Manifest erst heraus, wenn das Verfassen-Add-in angekommen ist:

  bereit   Das neue Verfassen-Manifest liegt bereit, im Admin Center steht noch das alte.
  wartet   Es ist dort eingespielt, aber nicht jedes aktive Postfach meldet sich mit der neuen Generation.
  frei     Alle aktiven Postfächer sind umgestellt, oder das Hochladen liegt 72 Stunden zurück (so lange verteilt
           Exchange höchstens), oder ein Administrator hat freigegeben. Wird festgehalten: einmal frei, bleibt frei.

Den Zeitpunkt des Hochladens kennt das Gateway, wenn es selbst hochgeladen oder die Fassung im Admin Center gelesen hat.
Wurde von Hand hochgeladen und verweigert Exchange das Nachlesen, zählt die erste Meldung eines Postfachs mit der neuen
Fassung. Meldet sich keins, bleibt es bei „wartet“: Dann ist das Verfassen-Add-in vermutlich nirgends angekommen.

„Aktiv“ heißt: in den letzten 14 Tagen gemeldet (addin_laufzeit). Der Zustand liegt neben dieser Messung in derselben
Datenbank, nicht in settings.json: Er ist abgeleitet, kein Einstellwert.

Das Gate verhindert die HERAUSGABE des neuen Knopf-Manifests, nicht die Nutzung einer anderswo gesicherten Datei.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

import addin_laufzeit
import addin_verteilung

log = logging.getLogger(__name__)

# Jede Änderung am Manifest kostet jeden Betreiber ein Aktualisieren im Admin Center samt Zustimmung.
# Generation 2: neue Namen und Symbole aller Add-ins und der Teams-App, Knopf „Signatur einfügen“ im
# Verfassen-Add-in, Knopf-Add-in nur noch für Abwesenheit und Signaturwahl.
MANIFEST_GENERATION = 2

FRIST = addin_verteilung.FENSTER      # Verteilung laut Microsoft, ab dem Hochladen

AUS, BEREIT, WARTET, FREI = "aus", "bereit", "wartet", "frei"


def _tabelle(con) -> None:
    con.execute("CREATE TABLE IF NOT EXISTS umstieg (gen INTEGER PRIMARY KEY, frei_seit TEXT NOT NULL, "
                "grund TEXT NOT NULL, wer TEXT NOT NULL DEFAULT '')")


def _festgehalten(gen: int) -> dict | None:
    with addin_laufzeit._verbinden() as con:
        _tabelle(con)
        z = con.execute("SELECT frei_seit, grund, wer FROM umstieg WHERE gen=?", (gen,)).fetchone()
    return {"seit": z[0], "grund": z[1], "wer": z[2]} if z else None


def _festhalten(gen: int, grund: str, jetzt: datetime, wer: str = "") -> bool:
    """True, wenn dieser Aufruf die Freigabe gesetzt hat (und nicht ein früherer)."""
    with addin_laufzeit._verbinden() as con:
        _tabelle(con)
        n = con.execute("INSERT OR IGNORE INTO umstieg (gen, frei_seit, grund, wer) VALUES (?,?,?,?)",
                        (gen, jetzt.isoformat(), grund, wer)).rowcount
    return n > 0


def _katalog_stand() -> bool | None:
    """Steht im Admin Center schon die neue Fassung des Verfassen-Add-ins? None = nicht gelesen."""
    import addin_verteilung as av
    import settings_store
    soll = str((settings_store.get("_ADDIN_VERFASSEN_STAND") or {}).get("version") or "")
    ist = str(av.katalog("verfassen").get("version") or "").strip()
    return av.ist_aktuell(ist, soll) if soll and ist else None


def _hochgeladen() -> datetime | None:
    """Seit wann steht die neue Fassung des Verfassen-Add-ins im Admin Center? None = unbekannt."""
    import addin_verteilung as av
    return av._zeit(av.katalog("verfassen").get("gesehen") or "") if _katalog_stand() else None


def lage(jetzt: datetime | None = None) -> dict:
    """{zustand, aktiv, umgestellt, gemeldet, ohne, frist, seit, grund, wer}. Setzt die Freigabe, sobald ihr erstes
    Ereignis eingetreten ist."""
    gen = MANIFEST_GENERATION
    leer = {"aktiv": 0, "umgestellt": 0, "gemeldet": 0, "ohne": [], "frist": "", "seit": "", "grund": "", "wer": ""}
    if gen < 2:
        return {**leer, "zustand": AUS}
    fest = _festgehalten(gen)
    if fest:
        return {**leer, **fest, "zustand": FREI}
    jetzt = jetzt or addin_laufzeit._jetzt()
    z = addin_laufzeit.generationen(gen, jetzt)
    aus = {**leer, **{k: z[k] for k in ("aktiv", "umgestellt", "gemeldet")},
           "ohne": [{**o, "adresse": addin_laufzeit.anzeige(o["adresse"])} for o in z["ohne"]]}
    katalog = _katalog_stand()
    if not z["ohne"] and not z["gemeldet"] and katalog is not False:
        # Kein Postfach und kein Katalogstand mit älterem Verfassen-Add-in: kein Nebeneinander, nichts zu ordnen.
        # Nicht festgehalten: Taucht doch noch ein älteres auf, gilt die Reihenfolge.
        return {**aus, "zustand": FREI, "grund": "kein älteres Verfassen-Add-in im Einsatz"}
    erste = datetime.fromisoformat(z["erste"]) if z["erste"] else None
    ab = min((t for t in (erste, _hochgeladen()) if t), default=None)
    grund = ""
    if z["gemeldet"] and not z["ohne"]:
        grund = f"alle {z['aktiv']} aktiven Postfächer nutzen das neue Verfassen-Add-in"
    elif erste and jetzt - ab >= FRIST:
        grund = f"{addin_verteilung.STUNDEN} Stunden seit dem Hochladen des neuen Verfassen-Add-ins"
    if grund:
        if _festhalten(gen, grund, jetzt):
            log.info("Umstieg der Add-ins: Knopf-Add-in freigegeben — %s", grund)
        return {**aus, "zustand": FREI, "seit": jetzt.isoformat(), "grund": grund}
    if erste:
        aus["frist"] = (ab + FRIST).isoformat()
    return {**aus, "zustand": WARTET if z["gemeldet"] or katalog else BEREIT}


def eben_freigegeben(jetzt: datetime | None = None) -> bool:
    """Ist das Knopf-Add-in in den letzten zwei Tagen an die Reihe gekommen? Später ist eine neue Fassung ein eigener Anlass."""
    st = lage(jetzt)
    if st["zustand"] != FREI or not st["seit"]:
        return False
    return (jetzt or addin_laufzeit._jetzt()) - datetime.fromisoformat(st["seit"]) < timedelta(days=2)


def knopf_generation() -> int:
    """Welche Generation des Knopf-Manifests gilt gerade als Soll?"""
    return MANIFEST_GENERATION if lage()["zustand"] in (AUS, FREI) else MANIFEST_GENERATION - 1


def gesperrt() -> bool:
    """Wird das neue Knopf-Manifest noch zurückgehalten?"""
    return lage()["zustand"] in (BEREIT, WARTET)


def freigeben(wer: str) -> tuple[bool, str]:
    """Freigabe von Hand — nur, solange sich KEIN Postfach mit dem neuen Verfassen-Add-in gemeldet hat. Sobald eins
    es tut, läuft die Frist, und die Freigabe kommt von selbst."""
    st = lage()
    if st["zustand"] not in (BEREIT, WARTET):
        return False, "Das Knopf-Add-in ist bereits freigegeben."
    if st["gemeldet"]:
        return False, "Die Umstellung läuft; die Freigabe kommt von selbst."
    if _festhalten(MANIFEST_GENERATION, "von Hand freigegeben", addin_laufzeit._jetzt(), wer):
        log.warning("Umstieg der Add-ins: Knopf-Add-in von Hand freigegeben durch %s (Zustand %s, %d aktive "
                    "Postfächer, keins umgestellt)", wer, st["zustand"], st["aktiv"])
    return True, "Knopf-Add-in freigegeben."
