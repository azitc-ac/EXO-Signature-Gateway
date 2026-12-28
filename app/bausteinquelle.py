"""Quelle der Bausteine: Was die Oberfläche zu „Gateway: nein“ sagen muss.

Das Add-in setzt Signatur (und, wenn gewählt, Banner und Disclaimer) beim
Verfassen ein. Wer „Das Gateway fügt die Signatur an“ abschaltet, verzichtet
auf den Rückfall beim Versand. `LUECKEN` nennt je Baustein die Fälle, die dann OFFEN
sind. Die Oberfläche zeigt die Liste vor dem Abschalten und fragt vorher nach;
wird eine Lücke geschlossen, fällt ihr Eintrag weg
(tests/test_bausteinquelle_ui.py prüft Anzeige und Beleg im Code).
"""
from __future__ import annotations

import re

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
                         "Verfassen fehlen. Outlook für Windows (klassisch): neue Mail ab Version 2104 "
                         "(Build 13929.20296), Empfängerwechsel ab Version 2110 (Build 14527.20226), "
                         "Absenderwechsel ab Version 2304 (Build 16327.20248). Outlook-App auf iOS und Android: "
                         "neue Mail ab 4.2352.0, Empfängerwechsel ab 4.2425.0, Absenderwechsel ab 4.2502.0. "
                         "Outlook für Mac: nur mit der neuen Oberfläche (ab 16.38.506); eine Mindestversion je "
                         "Ereignis nennt Microsoft dafür nicht. Outlook im Web und das neue Outlook für Windows: "
                         "keine Versionsangabe, keine Einschränkung bekannt. Quelle: Microsoft Learn, "
                         "„Outlook API requirement sets“ und „Activate add-ins with events“.",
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
_LETZTES_WORT = ("letztes_wort",
                 "Bei Antworten gilt, was das Add-in eingesetzt hat: Die Wahl „Letztes Wort bei Antworten“ "
                 "wirkt nur, solange das Gateway die Signatur baut — es ersetzt keine Signatur des Add-ins.",
                 ("app/handler.py", r"_sig_gw and _im_entwurf and _addin_wahl is not None"))

LUECKEN: dict[str, list[tuple[str, str, tuple[str, str]]]] = {
    "sig": [_OHNE_OUTLOOK, _CLIENT_OHNE_EREIGNIS, _NUR_TEXT_MOBIL, _LETZTES_WORT],
    "banner": [_OHNE_OUTLOOK, _CLIENT_OHNE_EREIGNIS, _NUR_TEXT_MOBIL],
    "disclaimer": [_PFLICHT, _OHNE_OUTLOOK, _CLIENT_OHNE_EREIGNIS, _NUR_TEXT_MOBIL],
}


def luecken(baustein: str, name: str) -> list[tuple[str, str]]:
    """(Kennung, Satz) der Lücken eines Bausteins, mit dessen Namen eingesetzt."""
    return [(k, t.replace("{Name}", name).replace("{name}", name)) for k, t, _ in LUECKEN.get(baustein, [])]


# Kurzfassung für die Box: zwei Punkte in Alltagssprache; die Versionen stehen unter „Details“.
# Die Oberfläche setzt die Wörter je nach betroffenen Bausteinen ein (settings_signature.html).
NAMEN = {"sig": "Signatur", "banner": "Banner", "disclaimer": "Disclaimer"}
OHNE_OUTLOOK = "Mails, die nicht aus Outlook kommen (Drucker, Skripte, andere Programme), bekommen {objekt} nicht"
OBJEKT = {"sig": "die Signatur", "banner": "den Banner", "disclaimer": "den Disclaimer", "mehrere": "sie"}
KORREKTUR = "{teile} werden nicht korrigiert"
KORREKTUR_TEIL = {"sig": "gelöschte oder falsch gewählte Signaturen", "disclaimer": "gelöschte Disclaimer"}


def ohne_outlook(betroffen: list[str]) -> str:
    return OHNE_OUTLOOK.format(objekt=OBJEKT[betroffen[0]] if len(betroffen) == 1 else OBJEKT["mehrere"])


def korrektur(betroffen: list[str]) -> str:
    """Zweiter Punkt; leer, wenn weder Signatur noch Disclaimer betroffen sind."""
    teile = [KORREKTUR_TEIL[b] for b in ("sig", "disclaimer") if b in betroffen]
    return KORREKTUR.format(teile=" sowie ".join(teile)) if teile else ""


# Mindestversionen unter „Details“ (Microsoft Learn: „Outlook API requirement sets“, „Activate add-ins
# with events“, Mobil: „mobile-event-based“; Stand 08.12.2026). Spalten: Client, Signatur beim Verfassen
# (OnNewMessageCompose), Nachziehen bei Empfänger-/Absenderwechsel (OnMessageRecipientsChanged / FromChanged).
CLIENTS = (
    ("Outlook klassisch (Windows)", "≥ 2104 (Build 13929.20296)", "≥ 2110 / ≥ 2304"),
    ("Outlook für Mac (neue Oberfläche)", "≥ 16.38.506", "Empfängerwechsel funktioniert (getestet Dez. 2026), Absenderwechsel ungetestet"),
    ("Outlook-App iOS/Android", "≥ 4.2352.0", "≥ 4.2425.0 / ≥ 4.2502.0"),
    ("Outlook im Web, neues Outlook", "immer aktuell", "immer aktuell"),
)
CLIENTS_KOPF = ("Client", "Signatur beim Verfassen ab", "Nachziehen bei Empfänger-/ Absender-Wechsel ab")
# Die Langfassung steht in der Doku (öffentliches Repository), die Oberfläche verlinkt nur dorthin.
DOKU_DATEI = "docs/funktionen.md"
DOKU_ABSCHNITT = "Quelle der Bausteine: Add-in oder Gateway"
DOKU_URL = ("https://github.com/azitc-ac/EXO-Signature-Gateway/blob/main/" + DOKU_DATEI + "#"
            + "-".join(re.sub(r"[^\w\s-]", "", DOKU_ABSCHNITT.lower()).split()))


BAUSTEINE = (
    ("sig", "Signatur"),
    ("intern", "Interne Signatur"),
    ("banner", "Banner"),
    ("disclaimer", "Disclaimer"),
)

ABSCHNITT = "Quelle der Bausteine"     # Überschrift der Karte — Texte verweisen darauf


def zustand(baustein: str) -> tuple[bool, bool]:
    """(Add-in baut, Gateway baut) — dieselbe Quelle wie der Mailweg."""
    import policies
    return policies.addin_baut(baustein), policies.gateway_baut(baustein)


def wahl(baustein: str) -> str:
    """Stand als Wert der Auswahl im Einrichtungsassistenten; "" = niemand."""
    return {(True, False): "addin", (False, True): "gateway", (True, True): "beide"}.get(zustand(baustein), "")


def kurz() -> str:
    """Für den Kopf des Einrichtungsschritts: „Add-in: Signatur, Interne Signatur · Gateway: Banner, Disclaimer“."""
    je = {q: [name for b, name in BAUSTEINE if wahl(b) == q] for q in ("addin", "gateway", "beide", "")}
    return " · ".join(f"{t}: {', '.join(je[q])}" for q, t in (("addin", "Add-in"), ("gateway", "Gateway"), ("beide", "Beide"), ("", "Niemand")) if je[q])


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
