"""Banner-Kampagnen: ein Banner-Template zeitfenster- und gruppengesteuert zeigen.

Eine Kampagne sagt: „zeige Banner *T* von *Start* bis *Ende*, optional nur der
Gruppe *G*". Sie sitzt VOR dem bestehenden Banner (Richtlinie/Postfach): Ist zum
Sendezeitpunkt eine passende Kampagne aktiv, gewinnt ihr Banner. Ohne aktive
Kampagne bleibt alles wie zuvor.

KEIN Mailfluss-Risiko: rein additiv im Signatur-/Banner-Weg (handler.py), reine
Datumsprüfung — kein Loop-/Header-/Auto-Submitted-Thema.

Zeitkonvention wie im übrigen Gateway: UTC-ISO8601 (`datetime.now(timezone.utc)`,
`fromisoformat`), „Z"-Suffix wird akzeptiert. Leere Grenze = offen (Start leer:
läuft schon; Ende leer: läuft weiter). Leere Gruppe = alle.

Welche Postfächer eine Kampagne erreicht, hängt zusätzlich an ihrem REGULÄREN
Banner (dem ohne Kampagne): `fuer` nennt die Arten, die den Kampagnen-Banner
bekommen — "richtlinie" (Banner aus der Richtlinie), "eigen" (eigener Banner
am Postfach, gewählt und nicht festgeschrieben) und "ohne" (kein Banner). So bleibt
ein Postfach, für das bewusst kein Banner gilt, auch während einer Kampagne
ohne. Ältere Kampagnen ohne `fuer` übersetzt `fuer()`.

Reine Logik (`aktive_kampagne`) und Verwaltung (`liste/speichern/loeschen`) sind
getrennt: Erstere läuft im Mailpfad (auch im Subprozess denkbar) und schreibt
NIE; Letztere nutzt `settings_store.update` und gehört in den Web-Prozess.
"""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone

import settings_store

KEY = "BANNER_CAMPAIGNS"

ARTEN = ("richtlinie", "eigen", "ohne")


def fuer(camp: dict) -> list[str]:
    """Arten, die eine Kampagne erreicht. Ältere Kampagnen ohne `fuer`:
    mit `erzwingen` (v1.12.49) alle, sonst alle mit einem Banner."""
    roh = camp.get("fuer")
    if isinstance(roh, list):
        return [a for a in ARTEN if a in roh]
    return list(ARTEN) if camp.get("erzwingen") is True else ["richtlinie", "eigen"]


def art(regulaer: str, uebernimmt: bool) -> str:
    """Art eines Postfachs nach seinem regulären Banner (siehe `fuer`)."""
    if not (regulaer or "").strip():
        return "ohne"
    return "richtlinie" if uebernimmt else "eigen"


# ── Zeit ──────────────────────────────────────────────────────────────────────
def parse_zeit(roh) -> datetime | None:
    """ISO8601 → aware UTC-datetime, oder None bei leer/unlesbar. Akzeptiert „Z"."""
    s = (roh or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    # Naiv angegebene Zeit als UTC deuten (die Oberfläche liefert immer mit Zone).
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _aktiv(camp: dict, now: datetime) -> bool:
    if not camp.get("enabled", True):
        return False
    start = parse_zeit(camp.get("start"))
    ende = parse_zeit(camp.get("end"))
    if start and now < start:
        return False
    if ende and now > ende:
        return False
    return True


def _passt_gruppe(camp: dict, sender_key: str | None, internal_groups: dict) -> bool:
    gruppe = (camp.get("group") or "").strip()
    if not gruppe:
        return True                      # leere Gruppe = alle
    if not sender_key:
        return False
    return sender_key in (internal_groups.get(gruppe) or [])


def aktive_kampagne(campaigns, now: datetime, sender_key: str | None,
                    internal_groups: dict, postfach_art: str | None = None) -> str | None:
    """Banner-Template der ERSTEN aktiven, passenden Kampagne — sonst None.

    `postfach_art` (siehe `art`): nur Kampagnen, deren `fuer` sie enthält;
    None = ohne diese Einschränkung. Reihenfolge = Listenreihenfolge (erste
    gewinnt). Rein; kein Seiteneffekt.
    """
    camp = _erste_aktive(campaigns, now, sender_key, internal_groups, postfach_art)
    return (camp.get("banner") or "").strip() if camp else None


def _erste_aktive(campaigns, now: datetime, sender_key: str | None,
                  internal_groups: dict, postfach_art: str | None) -> dict | None:
    """Die Kampagne selbst (siehe `aktive_kampagne`) — für Leser, die ihren
    Namen brauchen (Vorschau: „Kampagne <Name>“)."""
    for camp in campaigns or []:
        if not isinstance(camp, dict):
            continue
        banner = (camp.get("banner") or "").strip()
        if not banner:
            continue
        if postfach_art is not None and postfach_art not in fuer(camp):
            continue
        if _aktiv(camp, now) and _passt_gruppe(camp, sender_key, internal_groups):
            return camp
    return None


def banner_fuer(sender: str, regulaer: str, now: datetime | None = None) -> str:
    """Banner, das `sender` zum Zeitpunkt `now` bekommt: das einer aktiven,
    passenden Kampagne, sonst `regulaer` (Richtlinie bzw. Postfach).

    Die EINE Stelle, an der Kampagnen den Banner bestimmen — für den Mailweg
    UND für jede Vorschau. Stünde die Auswahl nur im Mailweg, zeigten die
    Vorschauen während einer Kampagne den regulären Banner, also nicht das, was
    die Mail tatsächlich trägt. tests/test_banner_campaigns.py
    verlangt, dass jede Stelle, die den Banner eines Postfachs auflöst, hier
    (oder über `kampagne_fuer`) durchgeht.

    Lesend wie aktive_kampagne: kein Schreiben, auch im Mailpfad sicher.
    """
    return kampagne_fuer(sender, regulaer, now)[0]


def kampagne_fuer(sender: str, regulaer: str, now: datetime | None = None,
                  uebernimmt: bool | None = None,
                  mailbox_cfg: dict | None = None) -> tuple[str, dict | None]:
    """(Banner, greifende Kampagne oder None) — siehe `banner_fuer`.

    `uebernimmt`: Kommt der reguläre Banner aus einer Richtlinie (nicht aus
    der eigenen Wahl des Postfachs)? Die Auflösung weiss das bereits
    (`policies.aufloesen_mit_quelle`, Ebene ≠ Postfach) und reicht es durch;
    None = hier nachschlagen, mit derselben Lesart."""
    kampagnen = settings_store.get(KEY) or []
    if not kampagnen:
        return regulaer, None
    import gruppen
    import mailbox_match
    if mailbox_cfg is None:
        mailbox_cfg = settings_store.get("MAILBOX_CONFIG") or {}
    schluessel = mailbox_match.match_sender_key(mailbox_cfg, sender)
    if uebernimmt is None:
        import policies
        uebernimmt = (policies.aufloesen_mit_quelle(sender, mailbox_cfg)["banner"]["ebene"]
                      != policies.EBENE_POSTFACH)
    camp = _erste_aktive(kampagnen, now or datetime.now(timezone.utc),
                         schluessel, gruppen.interne_gruppen(),
                         art(regulaer, uebernimmt))
    if camp is None:
        return regulaer, None
    return (camp.get("banner") or "").strip(), camp


# ── Reichweite (Anzeige) ──────────────────────────────────────────────────────
_FUER_TEXT = {"richtlinie": "alle mit Richtlinien-Banner", "eigen": "alle mit individuellem Banner",
              "ohne": "alle ohne Banner"}


def _arten_je_postfach(mailbox_cfg: dict) -> dict[str, str]:
    """{Konfigurationsschlüssel: Art} aller Postfächer mit Signatur — nur sie bekommen einen Banner. Dieselbe Lesart
    wie `kampagne_fuer`, aber in EINEM Durchgang: je Postfach aufgelöst wäre es n²."""
    import policies
    adressen: dict[str, str] = {}
    for schluessel, cfg in mailbox_cfg.items():
        if not isinstance(cfg, dict) or not cfg.get("sig"):
            continue
        adresse = schluessel if "@" in schluessel else (cfg.get("primary") or next(iter(cfg.get("known_addresses") or []), ""))
        if adresse:
            adressen[schluessel] = str(adresse)
    std, fest = policies.standards_und_fest_alle(adressen.values(), mailbox_cfg)
    arten = {}
    for schluessel, adresse in adressen.items():
        cfg = mailbox_cfg[schluessel]
        eigen = "banner" not in fest[adresse] and policies.hat_eigene_wahl(cfg, "banner")
        regulaer = cfg.get(policies.SLOT_FELD["banner"]) if eigen else std[adresse]["banner"]
        arten[schluessel] = art(regulaer if isinstance(regulaer, str) else "", not eigen)
    return arten


def _ausdruecklich_ohne() -> dict[str, set]:
    """{Gruppe: Mitglieder}, für die eine Gruppen-Regel „— keine —“ als Banner festlegt."""
    import gruppen
    mitglieder = gruppen.interne_gruppen()
    return {p["group_name"]: set(mitglieder.get(p["group_name"]) or ()) for p in settings_store.get("CUSTOM_POLICIES") or []
            if isinstance(p, dict) and p.get("group_name") and (p.get("vorlagen") or {}).get("banner") == ""}


def reichweite(now: datetime | None = None) -> dict[str, dict]:
    """{Kampagnen-ID: {"erreicht", "von", "grund"}} für aktive und geplante Kampagnen.

    `von` = Postfächer der Zielgruppe mit Signatur, `erreicht` = davon jene, die den Banner bekommen: bei einer
    aktiven Kampagne jetzt (eine aktive weiter oben geht vor), bei einer geplanten nach heutigem Stand. `grund` steht
    nur bei `erreicht` = 0 und sagt, was zu tun ist."""
    now = now or datetime.now(timezone.utc)
    offen = [(c, s) for c in liste() if (s := status(c, now)) in ("aktiv", "geplant")]
    if not offen:
        return {}
    import gruppen
    import policies
    import signature_engine
    arten = _arten_je_postfach(settings_store.get("MAILBOX_CONFIG") or {})
    mitglieder = gruppen.interne_gruppen()
    abgeschaltet = not any(policies.baustein_quelle("banner"))
    ohne_banner = _ausdruecklich_ohne()
    vergeben: set[str] = set()              # Postfächer, die eine aktive Kampagne weiter oben schon hat
    aus = {}
    for camp, zustand in offen:
        gruppe = (camp.get("group") or "").strip()
        ziel = arten.keys() & set(mitglieder.get(gruppe) or ()) if gruppe else set(arten)
        gewaehlt = fuer(camp)
        passend = {k for k in ziel if arten[k] in gewaehlt}
        treffer = passend - vergeben if zustand == "aktiv" else passend
        banner = (camp.get("banner") or "").strip()
        if zustand == "aktiv" and banner:
            vergeben |= passend
        grund = ""
        if not banner or not signature_engine.vorlage_da(banner):
            grund = "Die Banner-Vorlage gibt es nicht mehr. Wähle eine andere."
        elif abgeschaltet:
            grund = "Banner sind unter Einstellungen → Signaturen abgeschaltet."
        elif not arten:
            grund = "Bei keinem Postfach ist die Signatur eingeschaltet."
        elif gruppe and gruppe not in mitglieder:
            grund = "Die Zielgruppe gibt es nicht mehr. Wähle eine andere."
        elif not ziel:
            grund = "In der Zielgruppe ist kein Postfach mit eingeschalteter Signatur."
        elif not passend:
            fehlend = " und ".join(f"„{_FUER_TEXT[a]}“" for a in ARTEN if a in {arten[k] for k in ziel})
            grund = f"Setze unter „Übernahme erzwingen für“ zusätzlich den Haken {fehlend}."
        elif not treffer:
            grund = "Eine andere aktive Kampagne weiter oben in der Liste geht vor."
        trotzdem = sorted(g for g, m in ohne_banner.items() if m & treffer) if "ohne" in gewaehlt and not grund else []
        aus[camp.get("id") or ""] = {"erreicht": 0 if grund else len(treffer), "von": len(ziel), "grund": grund, "trotz_regel": trotzdem}
    return aus


# ── Verwaltung (nur Web-Prozess) ──────────────────────────────────────────────
_ID_RE = re.compile(r"^kmp_[a-z0-9]{6,}$")


def liste() -> list[dict]:
    out = []
    for c in settings_store.get(KEY) or []:
        if isinstance(c, dict):
            out.append(c)
    return out


def _validiere(name: str, banner: str, start: str, end: str) -> tuple[str, str]:
    name = (name or "").strip()
    banner = (banner or "").strip()
    if not name:
        raise ValueError("Name fehlt.")
    if not banner:
        raise ValueError("Banner-Vorlage fehlt.")
    s = parse_zeit(start)
    e = parse_zeit(end)
    if start and s is None:
        raise ValueError("Startzeit ist unlesbar (erwartet ISO8601).")
    if end and e is None:
        raise ValueError("Endzeit ist unlesbar (erwartet ISO8601).")
    if s and e and e < s:
        raise ValueError("Ende liegt vor Start.")
    return name, banner


def _fuer_aus(daten: dict) -> list[str]:
    # Ohne Angabe dieselbe Lesart wie für gespeicherte Altkampagnen.
    gewaehlt = fuer(daten)
    if not gewaehlt:
        raise ValueError("Mindestens eine Art von Postfächern wählen — sonst erreicht "
                         "die Kampagne niemanden.")
    return gewaehlt


def speichern(daten: dict) -> dict:
    """Kampagne anlegen (ohne gültige id) oder ändern (mit id). Gibt den
    gespeicherten Datensatz zurück. NUR aus dem Web-Prozess (settings_store)."""
    name, banner = _validiere(daten.get("name", ""), daten.get("banner", ""),
                              daten.get("start", ""), daten.get("end", ""))
    rec = {
        "id": (daten.get("id") or "").strip(),
        "name": name,
        "banner": banner,
        "start": (daten.get("start") or "").strip(),
        "end": (daten.get("end") or "").strip(),
        "group": (daten.get("group") or "").strip(),
        "enabled": bool(daten.get("enabled", True)),
        "fuer": _fuer_aus(daten),
    }
    campaigns = liste()
    if rec["id"] and _ID_RE.match(rec["id"]):
        ersetzt = False
        for i, c in enumerate(campaigns):
            if c.get("id") == rec["id"]:
                campaigns[i] = rec
                ersetzt = True
                break
        if not ersetzt:
            campaigns.append(rec)
    else:
        rec["id"] = "kmp_" + secrets.token_hex(4)
        campaigns.append(rec)
    settings_store.update({KEY: campaigns})
    return rec


def loeschen(camp_id: str) -> bool:
    camp_id = (camp_id or "").strip()
    campaigns = liste()
    rest = [c for c in campaigns if c.get("id") != camp_id]
    if len(rest) == len(campaigns):
        return False
    settings_store.update({KEY: rest})
    return True


def verschieben(camp_id: str, richtung: str) -> bool:
    """Kampagne in der Rangfolge einen Platz nach oben oder unten; die obere gewinnt. False = nicht möglich."""
    campaigns = liste()
    i = next((n for n, c in enumerate(campaigns) if c.get("id") == (camp_id or "").strip()), None)
    if i is None or richtung not in ("hoch", "runter"):
        return False
    j = i - 1 if richtung == "hoch" else i + 1
    if not 0 <= j < len(campaigns):
        return False
    campaigns[i], campaigns[j] = campaigns[j], campaigns[i]
    settings_store.update({KEY: campaigns})
    return True


def beenden(camp_id: str, now: datetime | None = None) -> bool:
    """Ende einer laufenden Kampagne auf jetzt setzen. False = läuft nicht (mehr)."""
    now = now or datetime.now(timezone.utc)
    campaigns = liste()
    for i, c in enumerate(campaigns):
        if c.get("id") == (camp_id or "").strip() and status(c, now) == "aktiv":
            # Eine Sekunde zurück: `_aktiv` zählt den Endzeitpunkt selbst noch mit.
            campaigns[i] = {**c, "end": (now - timedelta(seconds=1)).isoformat(timespec="seconds").replace("+00:00", "Z")}
            settings_store.update({KEY: campaigns})
            return True
    return False


def status(camp: dict, now: datetime | None = None) -> str:
    """Für die Oberfläche: 'aus' | 'aktiv' | 'geplant' | 'abgelaufen'."""
    if not camp.get("enabled", True):
        return "aus"
    now = now or datetime.now(timezone.utc)
    start = parse_zeit(camp.get("start"))
    ende = parse_zeit(camp.get("end"))
    if start and now < start:
        return "geplant"
    if ende and now > ende:
        return "abgelaufen"
    return "aktiv"
