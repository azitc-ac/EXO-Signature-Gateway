"""Quelle der Bausteine: Was die Oberfläche zu „Gateway: nein“ sagen muss.

Das Add-in setzt Signatur (und, wenn gewählt, Banner und Disclaimer) beim
Verfassen ein. Wer „Das Gateway fügt die Signatur an“ abschaltet, verzichtet
auf den Rückfall beim Versand. `LUECKEN` nennt je Baustein die Fälle, die dann OFFEN
sind. Die Oberfläche zeigt die Liste vor dem Abschalten und fragt vorher nach;
wird eine Lücke geschlossen, fällt ihr Eintrag weg
(tests/test_bausteinquelle_ui.py prüft Anzeige und Beleg im Code).
"""
from __future__ import annotations

# Gemeinsame Lücken, wenn das Gateway als Rückfall fehlt. `{name}` ist der Baustein.
# Jede Lücke nennt ihren Beleg im Code: (Datei, Muster) muss dort stehen
# (tests/test_bausteinquelle_ui.py). Das Nachziehen nach einem Empfänger- oder
# Absenderwechsel entfällt nur auf Clients, die die Ereignisse dazu nicht kennen.
VERFASSEN = "app/webui/routen/addin_verfassen.py"
_OHNE_OUTLOOK = ("ohne_outlook",
                 "{Name} fehlt bei Post, die nicht in Outlook geschrieben wird (Drucker, Skripte, "
                 "andere Mailprogramme): Das Add-in greift nur beim Verfassen in Outlook.",
                 (VERFASSEN, r'LaunchEvent Type="OnNewMessageCompose"'))
_CLIENT_OHNE_EREIGNIS = ("client_ohne_ereignis",
                         "{Name} fehlt oder zieht nicht nach in Outlook-Clients, denen die Ereignisse zum "
                         "Verfassen fehlen: neue Mail (Mailbox 1.10), Empfängerwechsel (1.11), "
                         "Absenderwechsel (1.13); mobil erst ab App-Stand 4.2352.0, 4.2425.0 bzw. 4.2502.0.",
                         (VERFASSEN, r'LaunchEvent Type="OnMessageFromChanged"'))
_PFLICHT = ("pflicht_disclaimer",
            "Ein Pflicht-Disclaimer lässt sich so nicht erzwingen: Wer das Add-in nicht lädt oder den "
            "Text löscht, sendet ohne ihn.",
            (VERFASSEN, r"def verfassen_signatur"))

JS = "app/webui/static/verfassen_ereignis.js"
_NUR_TEXT_MOBIL = ("nur_text_mobil",
                   "{Name} fehlt in Nur-Text-Mails auf Outlook mobil: Das Add-in kennzeichnet den Entwurf "
                   "dort nicht für das Gateway (Kopfzeilen sind für mobile Clients nicht dokumentiert) und "
                   "setzt deshalb nichts ein.",
                   (JS, r"function textMelden"))
_HYBRID_OHNE_ANBINDUNG = ("hybrid_ohne_anbindung",
                          "{Name} fehlt bei Antworten von Postfächern in der lokalen Exchange ohne Anbindung "
                          "an Exchange lokal: Das Add-in kennt die beantwortete Mail nicht, der Entwurf bleibt leer.",
                          (VERFASSEN, r"if weg != ews_onprem\.WEG_EWS"))
_PRIVAT_MOBIL = ("privat_mobil",
                 "Private Mails: Das Stichwort im Betreff wertet nur das Gateway aus. Das Add-in kennt die Wahl "
                 "„Privat“ nur im Aufgabenbereich, und deren Kennzeichnung per Kopfzeile ist für Outlook mobil "
                 "nicht dokumentiert — {name} steht dort auch in privaten Mails.",
                 (JS, r"PRIVAT_MERKER"))
_LETZTES_WORT = ("letztes_wort",
                 "Bei Antworten gilt, was das Add-in eingesetzt hat: Die Wahl „Letztes Wort bei Antworten“ "
                 "wirkt nur, solange das Gateway die Signatur baut — es ersetzt keine Signatur des Add-ins.",
                 ("app/handler.py", r"_sig_gw and _im_entwurf and _addin_wahl is not None"))

LUECKEN: dict[str, list[tuple[str, str, tuple[str, str]]]] = {
    "sig": [_OHNE_OUTLOOK, _CLIENT_OHNE_EREIGNIS, _NUR_TEXT_MOBIL, _HYBRID_OHNE_ANBINDUNG,
            _PRIVAT_MOBIL, _LETZTES_WORT],
    "banner": [_OHNE_OUTLOOK, _CLIENT_OHNE_EREIGNIS, _NUR_TEXT_MOBIL, _HYBRID_OHNE_ANBINDUNG, _PRIVAT_MOBIL],
    "disclaimer": [_PFLICHT, _OHNE_OUTLOOK, _CLIENT_OHNE_EREIGNIS, _NUR_TEXT_MOBIL,
                   _HYBRID_OHNE_ANBINDUNG, _PRIVAT_MOBIL],
}


def luecken(baustein: str, name: str) -> list[tuple[str, str]]:
    """(Kennung, Satz) der Lücken eines Bausteins, mit dessen Namen eingesetzt."""
    return [(k, t.replace("{Name}", name).replace("{name}", name)) for k, t, _ in LUECKEN.get(baustein, [])]


# Kurzfassung für die Box: Alltagssprache, ohne Versionen und Schnittstellen. Fälle derselben
# Gruppe erscheinen als EIN Punkt; die genauen Grenzen stehen unter „Details“ (LUECKEN).
KURZ = {
    "ohne_outlook": ("outlook", "in Mails, die nicht aus Outlook kommen (Drucker, Skripte, andere Programme)"),
    "client_ohne_ereignis": ("aelter", "in älteren Outlook-Versionen und teils auf dem Handy"),
    "nur_text_mobil": ("aelter", "in älteren Outlook-Versionen und teils auf dem Handy"),
    "privat_mobil": ("aelter", "in älteren Outlook-Versionen und teils auf dem Handy"),
    "hybrid_ohne_anbindung": ("hybrid", "bei Antworten aus Postfächern auf dem eigenen Exchange-Server (Hybrid), solange der Zugang "
                                       "dorthin im Gateway nicht eingerichtet ist"),
    "letztes_wort": ("antwort", "eine falsch gewählte Signatur (z. B. die lange statt der kurzen bei Antworten) "
                                "korrigiert niemand mehr"),
    "pflicht_disclaimer": ("pflicht", "als Pflichttext nicht erzwingbar: Wer ihn im Entwurf löscht, sendet ohne ihn"),
}
# Gruppen, die nur zu einem Baustein gehören — in der gemeinsamen Box mit dessen Namen davor.
BESONDERS = {"antwort": "sig", "pflicht": "disclaimer"}
NAMEN = {"sig": "Signatur", "banner": "Banner", "disclaimer": "Disclaimer"}


def hybrid_luecke() -> bool:
    """Gibt es ein verarbeitetes Hybrid-Postfach, dessen Zugang (EWS) nicht eingerichtet ist?
    Nur dann trifft der Punkt „Antworten aus Postfächern auf dem eigenen Exchange-Server“ zu."""
    import settings_store
    import ews_onprem
    mc = settings_store.get("MAILBOX_CONFIG") or {}
    hybrid = any(isinstance(c, dict) and c.get("hybrid") and (c.get("sig") or c.get("smime"))
                 for c in mc.values())
    return hybrid and not ews_onprem.konfiguriert()


def kurz_gemeinsam() -> list[str]:
    """Punkte, die für jeden betroffenen Baustein gelten (einmal genannt); der Hybrid-Punkt nur,
    wenn er zutrifft (hybrid_luecke)."""
    return [t for g, t in dict(KURZ.values()).items() if g not in BESONDERS
            and (g != "hybrid" or hybrid_luecke())]


def kurz_besonders() -> list[tuple[str, str]]:
    """(Baustein, Satz) der Punkte, die nur ein Baustein hat."""
    return [(BESONDERS[g], t) for g, t in dict(KURZ.values()).items() if g in BESONDERS]


BAUSTEINE = (
    ("sig", "Signatur"),
    ("banner", "Banner"),
    ("disclaimer", "Disclaimer"),
)

ABSCHNITT = "Quelle der Bausteine"     # Überschrift der Karte — Texte verweisen darauf


def zustand(baustein: str) -> tuple[bool, bool]:
    """(Add-in baut, Gateway baut) — dieselbe Quelle wie der Mailweg."""
    import policies
    return policies.addin_baut(baustein), policies.gateway_baut(baustein)


def zeile() -> str:
    """Eine Zeile für die Statusanzeige: wer baut was."""
    teile = []
    for b, name in BAUSTEINE:
        a, g = zustand(b)
        wer = "Add-in und Gateway" if a and g else "Add-in" if a else "Gateway" if g else "niemand"
        teile.append(f"{name}: {wer}")
    return " · ".join(teile)


def wieder(baustein: str) -> bool:
    """Die gespeicherte Wahl „gelöschten Baustein wieder einfügen“ — für die Anzeige,
    unabhängig davon, ob das Gateway den Baustein gerade anfügt (das prüft policies)."""
    import settings_store
    k = f"BAUSTEIN_{baustein.upper()}_WIEDER_EINFUEGEN"
    w = settings_store.get(k)
    return bool(settings_store.DEFAULTS[k] if w is None else w)
