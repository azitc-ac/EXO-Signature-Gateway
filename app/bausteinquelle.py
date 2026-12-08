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
    "hybrid_ohne_anbindung": ("hybrid", "bei Antworten aus Postfächern im lokalen Exchange ohne Anbindung"),
    "letztes_wort": ("antwort", "bei Antworten: es gilt, was das Add-in eingesetzt hat"),
    "pflicht_disclaimer": ("pflicht", "wenn jemand ihn löscht und das Add-in nicht geladen ist: "
                                      "Pflichttext lässt sich so nicht erzwingen"),
}
ARTIKEL = {"sig": "die Signatur", "banner": "der Banner", "disclaimer": "der Disclaimer"}


def kurz(baustein: str) -> list[str]:
    """Die Punkte der Box „Ohne Gateway fehlt …“: höchstens vier, Pflichttext zuletzt."""
    gesehen, aus = set(), []
    for kennung, _, _ in LUECKEN.get(baustein, []):
        gruppe, text = KURZ[kennung]
        if gruppe not in gesehen:
            gesehen.add(gruppe)
            aus.append((gruppe == "pflicht", text))
    return [t for _, t in sorted(aus, key=lambda x: x[0])]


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
