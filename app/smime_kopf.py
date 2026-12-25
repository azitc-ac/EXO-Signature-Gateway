"""Kopfzeile X-Exo-Smime: die Wahl der Knöpfe im Add-in „Senden & S/MIME“.

Die Knöpfe setzen den Kopf am Entwurf; das Gateway übersetzt ihn in dieselben
Entscheidungen wie die Betreff-Auslöser:

  verschluesseln  ≙ #enc       (Verschlüsseln verlangt)
  signieren       ≙ nichts     (normale Signatur, wie ohne Kopf)
  keine           ≙ #nodigsig  (keine digitale Signatur)

Der Betreff-Auslöser hat Vorrang: Er steht lesbar im Betreff und ist die
ausdrücklichere Eingabe, der Kopf dagegen unsichtbar und kann nach einem
Wechsel des Knopfs veraltet sein. Trägt der Betreff `#enc` oder `#nodigsig`,
zählt der Kopf nicht. Der Kopf wird in jedem Fall entfernt, bevor die Post
zugestellt wird (dafür sorgt der Handler).
"""
from __future__ import annotations

KOPF = "X-Exo-Smime"


def betreff_ausloeser() -> dict:
    """Die Betreff-Auslöser der Verschlüsselung als Text — EINE Quelle für Gateway und Add-in:
    `trigger` (kleingeschrieben, z. B. „#enc“) und `tag` (Anfang des Vermerks „[verschlüsselt“,
    leer, wenn der Vermerk abgeschaltet ist). Der Vermerk löst im Gateway nichts aus; das Add-in
    schaltet bei Antworten mit diesem Vermerk „Verschlüsseln“ vor."""
    import settings_store
    tag = ""
    if settings_store.get("SMIME_TAG_ENCRYPTED_ENABLED") is not False:
        tag = "[" + (settings_store.get("SMIME_TAG_ENCRYPTED") or "verschlüsselt")
    return {"trigger": (settings_store.get("ENC_TRIGGER") or "#enc").lower(), "tag": tag,
            "entfernen": vermerk_praefixe() if settings_store.get("STRIP_SUBJECT_TAGS") is not False else []}


def vermerk_praefixe() -> list[str]:
    """Anfänge der Betreff-Vermerke des Gateways (`[verschlüsselt …]`, `[signiert von …]`,
    `[Absender nicht bestätigt]`) — EINE Quelle für das Entfernen im Gateway (handler._strip_subject_tags)
    und im Add-in (Antworten und Weiterleitungen). Die frühere Vorgabe des letzten Vermerks bleibt dabei: Ältere Mails
    tragen sie noch."""
    import settings_store
    signiert = (settings_store.get("SMIME_TAG_SIGNED") or "signiert von {signer}").split("{signer}")[0]
    unbestaetigt = settings_store.get("SMIME_TAG_UNBESTAETIGT") or settings_store.DEFAULTS["SMIME_TAG_UNBESTAETIGT"]
    frueher = settings_store.VERMERK_UNBESTAETIGT_FRUEHER
    return [settings_store.get("SMIME_TAG_ENCRYPTED") or "verschlüsselt", signiert, unbestaetigt,
            *([frueher] if frueher != unbestaetigt else [])]


WERTE = ("verschluesseln", "signieren", "keine")


def anzeigewert(wert) -> str:
    """Kopfwert für eine Logzeile: eine Zeile, höchstens 60 Zeichen (der Wert kommt von außen)."""
    text = " ".join(str(wert or "").split())
    return text[:60] + ("…" if len(text) > 60 else "")


def wunsch(kopfwert: str | None, betreff_enc: bool, betreff_nodigsig: bool) -> tuple[bool, bool]:
    """(verschluesseln, ohne_digitale_signatur) aus dem Kopf — (False, False), wenn
    der Kopf fehlt, unbekannt ist oder der Betreff schon einen Auslöser trägt."""
    wert = (kopfwert or "").strip().lower()
    if wert not in WERTE or betreff_enc or betreff_nodigsig:
        return False, False
    return wert == "verschluesseln", wert == "keine"
