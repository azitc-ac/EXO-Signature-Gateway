"""Massenaktion auf die Treffer eines Filters der Postfachliste (Planer, rein rechnend).

Der Server wählt die Treffer selbst (`filter_zeilen`), der Browser schickt nur Filter und Aktion.
Dieses Modul entscheidet je Zeile, ob die Aktion greift und warum nicht; es schreibt nichts.
Gespeichert wird über denselben Weg wie jede Teilspeicherung (`/api/mailboxes/save` mit `teil`),
damit Verarbeitungs-Sperre, Verteilerliste und die automatische Zertifikatsbestellung dieselben
Regeln anwenden — in EINEM Durchgang, also mit einem Sammellauf und einer Abbuchung.
"""
from __future__ import annotations

import policies as _pol

AKTIONEN = ("verarb_an", "verarb_aus", "sig_an", "sig_aus", "smime_an", "smime_aus",
            "vorlage", "auf_standard", "erneuern_an", "erneuern_aus", "melden_an", "melden_aus", "ruhend_verwerfen")

# Zertifikats-Schalter: Aktion → Feld in CA_USER_CONFIG. Sie laufen nicht über den Speicherweg der Postfachliste.
ZERT_FELD = {"erneuern": "auto_renew", "melden": "notify_user"}

# Ab dieser Zahl NEU zu bestellender Zertifikate muss der Admin die Zahl eintippen.
TIPPSCHUTZ_AB = 20

RESSOURCEN = ("room", "equipment")

# Gründe für übersprungene Zeilen (Anzeige in der Vorschau).
G_SCHON = "schon so gesetzt"
G_RESSOURCE = "Raum-/Gerätepostfach"
G_NICHT_AKTIV = "nicht aktiviert"
G_NICHT_BEREIT = "Exchange hat das Postfach noch nicht erfasst"
G_FEST = "durch eine Gruppe festgelegt"
G_NICHTS = "nichts zu ändern"
G_OHNE_SMIME = "S/MIME ist aus"
G_BESTELLT_NICHT = "Zertifikat wird anderweitig besorgt, nichts zu erneuern"


def _zeile(z: dict, **felder) -> dict:
    """Zeile für den Speicherweg: aktueller Haken-Stand plus die Änderung."""
    return {"email": z["email"], "sig": bool(z.get("sig")), "smime": bool(z.get("smime")),
            "verarbeiten": True, **felder}


def plane(zeilen: list[dict], aktion: str, spalte: str = "", wert=None) -> dict:
    """{'zeilen': [...für den Speicherweg...], 'uebersprungen': {grund: anzahl}, 'smime_neu': [adressen]}.

    `spalte` ist ein Slot (sig/min/oof/intern/banner/disclaimer), `wert` die Vorlage
    (`policies.STANDARD_WAHL` = folgt dem Standard, "" = ausdrücklich keine)."""
    if aktion not in AKTIONEN:
        raise ValueError(f"unbekannte Aktion {aktion!r}")
    if aktion == "vorlage":
        if spalte not in _pol.WAHL_SLOTS:
            raise ValueError(f"unbekannte Spalte {spalte!r}")
        if not isinstance(wert, str) or (spalte == "sig" and wert == ""):
            raise ValueError("ungültige Vorlage")
    aus: list[dict] = []
    weg: dict[str, int] = {}
    smime_neu: list[str] = []

    def lass(grund: str) -> None:
        weg[grund] = weg.get(grund, 0) + 1

    for z in zeilen:
        fest = z.get("fest") or {}
        aktiv = bool(z.get("verarbeiten"))
        if z.get("type") in RESSOURCEN and aktion in ("verarb_an", "sig_an", "smime_an"):
            lass(G_RESSOURCE)
            continue
        if aktion == "verarb_an":
            if aktiv:
                lass(G_SCHON)
            else:
                aus.append({"email": z["email"], "sig": False, "smime": False, "verarbeiten": True})
        elif aktion == "verarb_aus":
            if not aktiv:
                lass(G_NICHT_AKTIV)
            else:
                aus.append({"email": z["email"], "entfernen": True})
        elif aktion in ("sig_an", "smime_an", "sig_aus", "smime_aus"):
            feld, an = aktion.split("_")[0], aktion.endswith("_an")
            if not aktiv:
                lass(G_NICHT_AKTIV)
            elif bool(z.get(feld)) == an:
                lass(G_SCHON)
            elif an and not z.get("bereit"):
                lass(G_NICHT_BEREIT)
            else:
                aus.append(_zeile(z, **{feld: an}))
                if feld == "smime" and an:
                    smime_neu.append(z["email"].lower())
        elif aktion == "vorlage":
            feldname = _pol.SLOT_FELD[spalte]
            if not aktiv:
                lass(G_NICHT_AKTIV)
            elif spalte in fest:
                lass(G_FEST)
            elif (z.get(feldname) is None and wert == _pol.STANDARD_WAHL) or z.get(feldname) == wert:
                lass(G_SCHON)
            else:
                aus.append(_zeile(z, **{feldname: wert}))
        elif aktion == "auf_standard":
            felder = {}
            for slot in _pol.ALLE_SLOTS:
                if slot in fest:
                    continue
                f = _pol.SLOT_FELD[slot]
                v = z.get(f)
                if v is None or (slot == "sig" and v == ""):
                    continue
                felder[f] = _pol.STANDARD_WAHL
            if not aktiv:
                lass(G_NICHT_AKTIV)
            elif not felder:
                lass(G_NICHTS)
            else:
                aus.append(_zeile(z, **felder))
        else:  # ruhend_verwerfen
            ruhend = [_pol.SLOT_FELD[s] for s in _pol.ALLE_SLOTS
                      if s in fest and z.get(_pol.SLOT_FELD[s]) is not None]
            if not aktiv:
                lass(G_NICHT_AKTIV)
            elif not ruhend:
                lass(G_NICHTS)
            else:
                aus.append(_zeile(z, ruhend_verwerfen=ruhend))
    return {"zeilen": aus, "uebersprungen": weg, "smime_neu": smime_neu}


def zert_eintrag(cfg: dict | None) -> dict:
    """Der Eintrag mit beiden Schaltern ausdrücklich gesetzt, in seiner heutigen Wirkung.

    Fehlt `auto_renew`, gilt im Scheduler der Wert von `notify_user` — „benachrichtigen“ allein umzulegen schaltete sonst
    das Erneuern mit um. Ohne eigenen Bezugsweg bestellt ein solcher Eintrag nicht; er darf durch das Festschreiben nicht
    anfangen, über die Vorgabe zu kaufen."""
    cfg = dict(cfg or {})
    melden = bool(cfg.get("notify_user"))
    cfg["auto_renew"] = bool(cfg["auto_renew"]) if "auto_renew" in cfg else (melden and bool(cfg.get("backend")))
    cfg["notify_user"] = melden
    return cfg


def plane_zertifikat(zeilen: list[dict], aktion: str, ca_cfg: dict, weg_von) -> dict:
    """{'eintraege': {adresse: neuer Eintrag}, 'uebersprungen': {grund: anzahl}, 'wege': {bezugsweg: anzahl}}.

    `weg_von(eintrag)` → (Name des Bezugswegs, bestellt er selbst?). `wege` nur beim Einschalten der Erneuerung."""
    was, an = aktion.rsplit("_", 1)
    feld, an = ZERT_FELD[was], an == "an"
    neu: dict[str, dict] = {}
    weg: dict[str, int] = {}
    wege: dict[str, int] = {}
    for z in zeilen:
        adresse = z["email"].lower()
        eintrag = zert_eintrag(ca_cfg.get(adresse))
        name, bestellt = weg_von(eintrag)
        grund = (G_OHNE_SMIME if not z.get("smime") else
                 G_BESTELLT_NICHT if was == "erneuern" and an and not bestellt else
                 G_SCHON if eintrag[feld] == an else "")
        if grund:
            weg[grund] = weg.get(grund, 0) + 1
            continue
        neu[adresse] = {**eintrag, feld: an}
        if was == "erneuern" and an:
            wege[name] = wege.get(name, 0) + 1
    return {"eintraege": neu, "uebersprungen": weg, "wege": wege}
