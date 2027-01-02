import asyncio
import contextvars
import email
import email.header
import email.utils
import email.message
import email.mime.multipart
import email.mime.text
import email.policy
import email.utils
import logging
import re
import smtplib
import threading
import time

import config
import graph_client
import absender_echt
import held_mails
import huelle
import loop_detector
import mail_audit
import nogw
import mail_processor
import reinject
import settings_store
import sig_thread
import smime_kopf
import smime_optionen
import signature_engine
import arbeiter_pool
import bilanz
import client_smime
import smtp_senden
import stats
import tenant_kopf

log = logging.getLogger(__name__)


def _smtp_bytes(msg: email.message.Message) -> bytes:
    """MIME → Bytes für den Reinject-/SMTP-Weg: IMMER policy=SMTP (CRLF).

    ⚠️ Ohne Policy erzeugt as_bytes() bare LF (\\n). Der SMTP-Reinject reicht die
    Bytes roh an Exchange weiter (smtplib normalisiert Bytes NICHT — nur
    Dot-Stuffing), und Exchange zerlegt ein Multipart mit bare-LF-Boundaries
    nicht → zugestellt wird ein leerer Body (an anderen Connectoren auch
    550 5.6.11 BareLinefeedsAreIllegal). CRLF ist zugleich die S/MIME-Kanonform,
    die die Signatur erwartet — bare LF bräche sie. Deshalb ist policy=SMTP an
    JEDEM Reinject-Serialisierungspunkt Pflicht (Geprüft: tests/test_reinject_crlf.py).

    Die Policy kommt aus `mime_policy`: SMTP, aber mit 998 statt 78 Zeichen je
    Zeile — sonst kodiert sie lange fremde Kopfzeilen (References mit der
    Exchange-Message-ID) nach RFC 2047, und beim Empfänger zerfällt die Kette.
    """
    import mime_policy
    return msg.as_bytes(policy=mime_policy.SMTP_REINJECT)


def _portal_base_url() -> str:
    import portal_store
    return portal_store.base_url()


def _match_rule_addr(pattern: str, addr: str) -> bool:
    """'' = beliebig; '@example.com' = Domain-Suffix; sonst exakte Adresse."""
    pattern = (pattern or "").strip().lower()
    if not pattern:
        return True
    addr = (addr or "").lower()
    if pattern.startswith("@"):
        return addr.endswith(pattern)
    return addr == pattern


def _eval_smime_rules(sender: str, recipients: list[str]) -> dict:
    """SMIME_AUTO_RULES auswerten → {"encrypt","sign","nosign": bool}.

    Empfänger-Muster greift, wenn MINDESTENS EIN Envelope-Empfänger passt
    (bifurkierte Forks werden damit einzeln bewertet). Bedingung "and":
    Absender UND Empfänger müssen passen (leeres Feld = beliebig);
    "or": eines von beiden genügt — leere Felder zählen dabei nicht als
    Treffer, sonst würde eine halb ausgefüllte Regel immer feuern."""
    out = {"encrypt": False, "sign": False, "nosign": False}
    for rule in settings_store.get("SMIME_AUTO_RULES") or []:
        action = rule.get("action") or ""
        s_pat = (rule.get("sender") or "").strip()
        r_pat = (rule.get("recipient") or "").strip()
        s_hit = _match_rule_addr(s_pat, sender)
        r_hit = any(_match_rule_addr(r_pat, r) for r in recipients) if recipients else not r_pat
        if (rule.get("mode") or "and") == "or":
            hit = (bool(s_pat) and s_hit) or (bool(r_pat) and r_hit)
        else:
            hit = s_hit and r_hit
        if hit and action in out:
            out[action] = True
    return out


# Number of SMTP transactions currently inside handle_DATA (asyncio single-thread, no lock needed)
_in_flight: int = 0

# Track recently-processed Message-IDs to schedule SENT_ITEMS_UPDATE cleanup
# only once per logical email (Exchange delivers multi-recipient mail as separate
# SMTP transactions, all with the same Message-ID).
_processed_mids: dict[str, float] = {}
_processed_mids_sperre = threading.Lock()      # Prüfen und Eintragen in EINEM Griff (mehrere Arbeiter-Fäden)
_MID_WINDOW_S = 120


def _is_first_for_mid(sender: str, mid: str) -> bool:
    """Return True (and register) only for the first processing of this sender+MID."""
    key = f"{sender.lower()}:{mid}"
    now = time.monotonic()
    with _processed_mids_sperre:
        for k in [k for k, t in _processed_mids.items() if now - t > _MID_WINDOW_S]:
            del _processed_mids[k]
        if key in _processed_mids:
            return False
        _processed_mids[key] = now
        return True


def _ohne_bearbeitung_grund(eingerichtet: bool, eintrag: dict, eigener: bool) -> str:
    """Warum ging eine Mail ohne Signatur und S/MIME weiter? Steht je Mail im Mailprotokoll, denn die Postfachliste
    zeigt nur den heutigen Stand, nicht den zum Zeitpunkt der Mail."""
    if settings_store.nur_notbetrieb():
        return "nur der Ausfallschutz ist eingerichtet"
    if not eigener:
        return "Absender gehört nicht zu diesem Tenant"
    if not eingerichtet:
        return "noch kein Postfach aktiviert"
    if eintrag:
        return "Signatur und S/MIME waren für dieses Postfach aus"
    return "Absenderadresse war im Gateway nicht aktiviert"


_AUFRAEUM_TAKT = (8, 20, 45)    # Sekunden zwischen den Suchdurchgängen


async def _cleanup_sent_item(
    sender: str, message_id: str, html_body: str,
    subject: str = "", to_recipients: list[str] | None = None,
    replace_all: bool = False, nur_duplikate: bool = False,
    rumpf_art: str = "html", behalten: str = "kopie", original_ergaenzen: bool = False,
) -> None:
    """In „Gesendete Elemente“ genau eine Fassung übrig lassen (graph_client.cleanup_sent_items).

    Drei Durchgänge mit wachsendem Abstand: Exchange legt die Kopie des Versands verzögert an.
    replace_all (verschlüsselt) und original_ergaenzen (digital signiert): Outlooks Original bleibt und bekommt den
    fertigen Text, die Kopie des Gateways geht. Sonst bleibt die Kopie, das Original geht.
    """
    for delay in _AUFRAEUM_TAKT:
        await asyncio.sleep(delay)
        result = await graph_client.cleanup_sent_items(
            sender, message_id, html_body,
            subject=subject, to_recipients=to_recipients or [],
            replace_all=replace_all, nur_duplikate=nur_duplikate,
            rumpf_art=rumpf_art, behalten=behalten,
            **({"original_ergaenzen": True} if original_ergaenzen else {}),
        )
        if result is None:           # permanent 4xx — no point retrying
            return
        if result:                   # True — success, stop retrying
            if not (replace_all or original_ergaenzen) and not (nur_duplikate and behalten == "original"):
                await _markierung_nehmen(sender, message_id)      # geblieben ist die Kopie des Gateways
            return
    # Nach dem letzten Durchgang keine zweite Kopie: Das Original bleibt
    # (signiert: nachgebessert). Auf dem SMTP-Weg der Normalfall; auf den
    # Graph-Wegen ein Hinweis auf eine sehr späte Kopie — dann stünden wieder
    # zwei Gesendete da, und diese Zeile ist der Beleg dafür.
    log.info("Gesendete Elemente %s: nach %d Durchgängen keine zweite Kopie "
             "gefunden (%s)", sender, len(_AUFRAEUM_TAKT), message_id)
    await _markierung_nehmen(sender, message_id)      # vielleicht war das eine gefundene Element die Kopie


async def _markierung_nehmen(sender: str, message_id: str) -> None:
    if settings_store.reinject_mode() != "smtp":      # über den Smarthost entsteht keine Kopie des Gateways
        import gesendete_markierung
        await gesendete_markierung.nachziehen(sender, message_id)


def _rebuild_acme_reply(msg: email.message.Message) -> email.message.EmailMessage | None:
    """Extract ACME response block from Exchange-modified mail and return a clean MIME.

    Exchange adds disclaimers and thread-history with bare LF before forwarding to
    external recipients.  Rebuilding from scratch avoids those additions and
    guarantees CRLF line endings throughout.
    """
    import re
    # Extract plain-text body (handles multipart and encoded payloads)
    body_text = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    body_text = payload.decode("utf-8", errors="replace")
                    break
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            body_text = payload.decode("utf-8", errors="replace")

    m = re.search(
        r'-----BEGIN ACME RESPONSE-----\r?\n([A-Za-z0-9_=-]+)\r?\n-----END ACME RESPONSE-----',
        body_text,
    )
    if not m:
        return None

    digest = m.group(1).strip()
    clean_body = (
        "-----BEGIN ACME RESPONSE-----\r\n"
        f"{digest}\r\n"
        "-----END ACME RESPONSE-----\r\n"
    )

    out = email.message.EmailMessage()
    out["From"] = msg.get("From", "")
    out["To"] = msg.get("To", "")
    out["Subject"] = msg.get("Subject", "")
    # Eigene Date/Message-ID: Unter ihr findet sich die Antwort im Postfix-Protokoll wieder (acme_antwort). NICHT die
    # der eingegangenen Fassung — unter der gilt die Mail beim Doppelschutz schon als zugestellt.
    out["Date"] = email.utils.formatdate(usegmt=True)
    out["Message-ID"] = email.utils.make_msgid(
        domain=email.utils.parseaddr(str(msg.get("From", "")))[1].rsplit("@", 1)[-1] or None)
    out["Auto-Submitted"] = "auto-generated"
    in_reply_to = (msg.get("In-Reply-To") or "").strip()
    references  = (msg.get("References") or in_reply_to).strip()
    if in_reply_to:
        out["In-Reply-To"] = in_reply_to
    if references:
        out["References"] = references
    out.set_content(clean_body, subtype="plain", charset="us-ascii")
    return out


# Banner/Disclaimer-Umfang (NOSIG_BEHAELT/KETTE_BEHAELT) entscheidet
# policies.zusatz_umfang — EINE Regel für Mailweg und Vorschau (vorschau.py).
# Die Textfassung hängt signature_engine.text_anhaengen an.
_txt_anhaengen = signature_engine.text_anhaengen


def _decode_subject(raw: str) -> str:
    """Decode RFC 2047 encoded subject header to plain Unicode."""
    try:
        return str(email.header.make_header(email.header.decode_header(raw or "")))
    except Exception:
        return raw or ""


def _encode_subject(text: str) -> str:
    """Return the subject ready to be assigned to a Message header."""
    try:
        text.encode("ascii")
        return text
    except UnicodeEncodeError:
        return email.header.Header(text, "utf-8").encode()


def _build_subject_tag(enc: bool, signer_name: str | None, unbestaetigt: bool = False) -> str:
    """Build [verschlüsselt] / [signiert von X] / [verschlüsselt, signiert von X].

    `unbestaetigt`: Die Signatur ließ sich nicht bestätigen, die Hülle wurde
    trotzdem entfernt → Warnvermerk (SMIME_TAG_UNBESTAETIGT) statt „signiert
    von". Er erscheint IMMER, auch wenn die übrigen Vermerke abgeschaltet sind:
    Er ersetzt die Warnung, die Outlook an der Hülle selbst gezeigt hätte."""
    parts = []
    if enc and settings_store.get("SMIME_TAG_ENCRYPTED_ENABLED") is not False:
        parts.append(settings_store.get("SMIME_TAG_ENCRYPTED") or "verschlüsselt")
    if unbestaetigt:
        parts.append(settings_store.get("SMIME_TAG_UNBESTAETIGT") or settings_store.DEFAULTS["SMIME_TAG_UNBESTAETIGT"])
    elif signer_name and settings_store.get("SMIME_TAG_SIGNED_ENABLED") is not False:
        tmpl = settings_store.get("SMIME_TAG_SIGNED") or "signiert von {signer}"
        parts.append(tmpl.replace("{signer}", signer_name))
    return f"[{', '.join(parts)}]" if parts else ""


def _unbestaetigt_entfernen(msg: email.message.Message, sender: str,
                            grund: str | None) -> bytes | None:
    """Hülle einer NICHT bestätigten Signatur trotzdem abnehmen (seit v1.12.33).

    Bis dahin ging solche Post signiert weiter, damit Outlook selbst warnt
    (smime_harvest: „ERST PRÜFEN, DANN ENTFERNEN"). Jetzt übernimmt der
    Betreff-Vermerk SMIME_TAG_UNBESTAETIGT die Warnung — einheitlich mit der
    bestätigten Post, deren Hülle das Gateway ohnehin entfernt, und auch auf
    Wegen, die eine Signaturhülle nicht abbilden können (Graph-Anlage).

    Eingesammelt wird dabei NICHTS Neues: Das hat strip_and_harvest schon nach
    seinen Regeln entschieden (nur bei inhaltlich gültiger Signatur). Keine
    Hülle (kein S/MIME, unvollständig) → None, nichts zu tun. Abgeschaltet
    mit SMIME_STRIP_INBOUND = false."""
    if grund in ("kein S/MIME", "unvollständig"):
        return None
    if settings_store.get("SMIME_STRIP_INBOUND") is False:
        return None
    import smime_harvest
    inhalt = smime_harvest.nur_entfernen(msg)
    if inhalt:
        stats.increment("smime_unbestaetigt")
        log.warning("S/MIME-Signatur von %s nicht bestätigt (%s) — Hülle entfernt, "
                    "Warnvermerk im Betreff", sender, grund)
    return inhalt


def _strip_subject_tags(subject: str) -> str:
    """Remove gateway-added [verschlüsselt …] / [signiert von …] /
    [Absender nicht bestätigt] blocks from subject."""
    pattern = r"\s*\[(?:" + "|".join(re.escape(p) for p in smime_kopf.vermerk_praefixe()) + r")[^\]]*\]"
    return re.sub(pattern, "", subject, flags=re.IGNORECASE).strip()


# Antwort-/Weiterleitungspräfix nach MS-OXCMAIL („Normalizing the Subject“):
# ein bis drei Zeichen, Doppelpunkt, Leerzeichen — „AW:“, „RE:“, „WG:“.
_BETREFF_PRAEFIX = re.compile(r"^\s*[^\s:\[\]]{1,3}:\s*")


def _betreff_setzen(msg: email.message.Message, betreff: str) -> None:
    """Betreff setzen und einen vorhandenen Thread-Topic angleichen.

    Exchange nimmt Thread-Topic als Unterhaltungsthema, wenn der Betreff
    darauf ENDET (MS-OXCMAIL, Conversation Topic), und behandelt alles davor
    wie „AW:“. Ein vorangestellter Tag „[signiert von …] Betreff“ verschwand
    dadurch in OWA, wenn Thread-Topic noch den alten Betreff trug; ein aus dem
    Betreff entfernter Trigger („#enc“) blieb im Thread-Topic sichtbar.
    Thread-Topic SOLL der Betreff ohne Präfix sein — so wird er gesetzt. Fehlt
    er, wird keiner angelegt."""
    if "Subject" in msg:
        del msg["Subject"]
    msg["Subject"] = _encode_subject(betreff)
    if "Thread-Topic" in msg:
        del msg["Thread-Topic"]
        msg["Thread-Topic"] = _encode_subject(_BETREFF_PRAEFIX.sub("", betreff, count=1))


def _mit_vermerk(betreff: str, vermerk: str) -> str:
    """Vermerk an den Betreff setzen: dahinter (Standard, auch ohne Wert) oder davor (SMIME_TAG_POSITION)."""
    if settings_store.get("SMIME_TAG_POSITION") == "prepend":
        return f"{vermerk} {betreff}".strip()
    return f"{betreff} {vermerk}".strip()


def _apply_subject_tag(msg: email.message.Message, tag: str, outer_subject: str) -> None:
    if not tag:
        return
    # Strip any previously-added gateway tags before prepending/appending the new one
    # so that ping-pong threads don't accumulate stacked [verschlüsselt] annotations.
    decoded = (
        _strip_subject_tags(_decode_subject(outer_subject))
        if settings_store.get("STRIP_SUBJECT_TAGS") is not False
        else _decode_subject(outer_subject)
    )
    new_subj = _mit_vermerk(decoded, tag)
    log.debug("Subject tag (inbound): %r → %r", outer_subject, new_subj)
    _betreff_setzen(msg, new_subj)


def _ist_eigener_absender(absender: str) -> bool:
    """Gehört der Absender zum Tenant (Postfach, eigene Domäne, Hybrid-Nutzer, Postfach-Konfiguration)?
    Nur an solche Absender gehen Unzustellbarkeitsmeldungen (Rückstreuung vermeiden), und nur bei solchen
    Absendern darf ein Verschlüsselungswunsch eine Mail anhalten."""
    import intern as _intern_ndr
    _pf, _dom = _intern_ndr._postfaecher(), _intern_ndr._domaenen()
    import exo_mailboxes as _exo_ndr
    import mailbox_match
    return bool(_intern_ndr.ist_intern(absender, _pf, _dom)
                or _exo_ndr.ist_hybrid(absender)           # Hybrid-Nutzer, auch nach Neustart (Markierung)
                or mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, absender))


def _client_enc_gewuenscht(msg) -> bool:
    """Hat der Absender ausdrücklich Verschlüsselung gewünscht — Betreff-Kürzel oder Knopf (Kopf X-Exo-Smime)?
    Die Standardwahl der S/MIME-Optionen zählt nicht."""
    kuerzel = (settings_store.get("ENC_TRIGGER") or "#enc").lower()
    if kuerzel in _decode_subject(msg.get("Subject", "")).lower():
        return True
    return smime_kopf.wunsch(msg.get(smime_kopf.KOPF), False, False)[0]


def _portal_rueckantwort(msg, recipients) -> bool:
    """Antwort auf eine Portal-Antwort, bei der deren Verfasser dabei ist (portal_bezug)? Umschlag UND An/Cc: Teilt Exchange
    die Mail auf, trägt der Teil an die übrigen Empfänger denselben Inhalt und wird ebenso geschützt. Kein Fehler hier
    darf die Mail aufhalten oder ungeschützt lassen: Lässt sich die Kennung nicht prüfen, zählt schon ihre Form."""
    import portal_bezug
    kopf = [a for _n, a in email.utils.getaddresses((msg.get_all("To") or []) + (msg.get_all("Cc") or [])) if a]
    try:
        return portal_bezug.ist_rueckantwort(msg, list(recipients) + kopf)
    except Exception as exc:                                        # noqa: BLE001
        log.error("Portal-Bezug nicht prüfbar: %s", exc)
        return portal_bezug.sieht_so_aus(msg)


_CLIENT_SIGNIERT_FEHLER = "Mail vom Absender signiert, Verschlüsselung nicht möglich"


def _regel_verlangt_enc(msg, sender, recipients) -> bool:
    """Greift eine S/MIME-Regel „verschlüsseln“ für diese Mail? Für Stellen VOR dem Postfach-Filter: Regeln gelten nur für
    Postfächer, deren Post das Gateway bearbeitet (Absender oder, bei „im Auftrag von“, die Von-Adresse)."""
    import mailbox_match
    cfg = {} if settings_store.nur_notbetrieb() else settings_store.get("MAILBOX_CONFIG") or {}
    von = email.utils.parseaddr(str(msg.get("From") or ""))[1]
    if not any(c.get("sig") or c.get("smime") for c in (mailbox_match.match_sender(cfg, a) or {} for a in (sender, von) if a)):
        return False
    return bool(_eval_smime_rules(sender, recipients)["encrypt"])


def _client_wunsch_unerfuellbar(msg, sender, recipients, client_grund: str) -> bool:
    """Vom Absender signiert, aber Verschlüsselung verlangt (Betreff-Kürzel, Knopf oder S/MIME-Regel): Das
    Gateway kann mit der Signatur des Absenders nicht zusätzlich verschlüsseln, ohne sie zu zerstören — also nie
    unverschlüsselt hinaus. Lässt sich die Art der Hülle nicht bestimmen, gilt dasselbe: Nur was sicher vom Absender
    verschlüsselt ist, geht mit diesem Wunsch weiter. Nicht bei der Standardwahl allein, nicht bei vom Absender verschlüsselter Post, nicht
    bei fremden Absendern, nicht bei rein interner Post mit ENC_INTERN_NORMAL (dort gilt der Wunsch als normal). Eine Regel
    hält keine Termine auf: Beim Partner käme sonst keine Einladung mehr an."""
    if (client_grund == client_smime.VERSCHLUESSELT or not _ist_eigener_absender(sender)
            or _enc_intern_normal(msg, sender, recipients)):
        return False
    return bool(_client_enc_gewuenscht(msg) or _portal_rueckantwort(msg, recipients)
                or (_regel_verlangt_enc(msg, sender, recipients) and not client_smime.ist_termin(msg)))


def _verschluesselung_verlangt(msg, sender, recipients) -> bool:
    """Verlangt irgendetwas, dass diese Mail verschlüsselt wird — Betreff-Kürzel, Knopf, Antwort auf eine Portal-Antwort,
    S/MIME-Regel oder die Standardwahl des Nutzers? Für Abkürzungen, die eine Mail VOR der eigentlichen Entscheidung
    unverändert weitergeben. Dieselben Ausnahmen wie dort: rein intern mit ENC_INTERN_NORMAL; die Standardwahl nie rein
    intern und nicht gegen eine ausdrückliche andere Wahl."""
    if _enc_intern_normal(msg, sender, recipients):
        return False
    if (_client_enc_gewuenscht(msg) or _portal_rueckantwort(msg, recipients)
            or _eval_smime_rules(sender, recipients)["encrypt"]):
        return True
    ohne = (settings_store.get("NODIGSIG_TRIGGER") or "#nodigsig").lower()
    if (not smime_optionen.aktiv() or ohne in _decode_subject(msg.get("Subject", "")).lower()
            or str(msg.get(smime_kopf.KOPF) or "").strip().lower() in ("signieren", "keine")
            or not smime_optionen.wirksam(sender)["verschluesseln"]):
        return False
    import intern
    kopf = [a for _n, a in email.utils.getaddresses((msg.get_all("To") or []) + (msg.get_all("Cc") or [])) if a]
    return not intern.alle_intern(list(recipients) + kopf, sender)


def _rueckfall_verboten(raw: bytes, sender, recipients, von_aussen: bool) -> bool:
    """Die Verarbeitung ist gescheitert, womöglich bevor der Wunsch gelesen war: Darf das Original im Klartext hinaus? Hier
    zählt im Zweifel der Schutz. Lässt sich der Wunsch nicht mehr sauber bestimmen (die Ursache kann dieselbe sein), genügt
    das Kürzel im Betreff oder der Kopf des Knopfes."""
    if von_aussen:
        return False
    try:
        msg = email.message_from_bytes(raw or b"")
        if loop_detector.is_signed(msg) or not _ist_eigener_absender(sender):
            return False
    except Exception:                                               # noqa: BLE001
        msg = None
    try:
        return _verschluesselung_verlangt(msg, sender, recipients)
    except Exception as exc:                                        # noqa: BLE001
        log.error("Verschlüsselungswunsch nach dem Fehler nicht prüfbar: %s", exc)
        kopf = (raw or b"").split(b"\r\n\r\n", 1)[0].lower()
        kuerzel = (settings_store.get("ENC_TRIGGER") or "#enc").lower()
        return (kuerzel in _betreff_aus(raw).lower() or kuerzel.encode() in kopf
                or f"{smime_kopf.KOPF}: verschluesseln".lower().encode() in kopf)


def _durchreichen_unerlaubt(msg, sender, recipients, von_aussen: bool) -> bool:
    """Für Post, die das Gateway unverändert weitergibt (Termine, automatisch erzeugte Mails), BEVOR es die Verschlüsselung
    prüft: Hat ein eigener Absender sie ausdrücklich verlangt, darf die Mail nicht im Klartext weiter."""
    return (not von_aussen and not loop_detector.is_signed(msg) and _client_enc_gewuenscht(msg)
            and _ist_eigener_absender(sender) and not _enc_intern_normal(msg, sender, recipients))


def _durchreichen_melden(sender, recipients, was: str, rat: str) -> None:
    _send_ndr(sender, recipients, override_body=f"Grund: {was} verschlüsselt der Mailserver nicht.\n{rat}\n")
    log.warning("Verschlüsselung von %s verlangt, aber nicht möglich (%s) — nicht gesendet, Meldung an den Absender", sender, was)
    stats.increment("smime_encrypt_fehler")
    bilanz.eintragen(recipients, bilanz.ABGEWIESEN, f"{was}: Verschlüsselung nicht möglich, Meldung an den Absender")


def _client_wunsch_melden(sender, recipients, msg) -> None:
    regel = not (_client_enc_gewuenscht(msg) or _portal_rueckantwort(msg, recipients))
    _send_ndr(sender, recipients, override_body=(
        ("Deine IT hat festgelegt, dass diese Mail nur verschlüsselt gesendet wird.\n" if regel else "") +
        "Grund: In deinem Outlook ist ein eigenes Zertifikat eingerichtet. Damit war die Mail schon digital signiert, und "
        "der Mailserver verschlüsselt nur Mails, die noch nicht signiert sind.\n"
        "Öffne sie unter „Gesendete Elemente“ und wähle „Erneut senden“. Entferne vor dem Senden unter Datei → "
        "Eigenschaften → Sicherheitseinstellungen den Haken „Digitale Signatur dieser Nachricht hinzufügen“. "
        + ("Sende sie dann" if regel else "Wähle „Verschlüsseln“ und sende") +
        ". Der Mailserver signiert und verschlüsselt die Mail dann.\n"))
    log.warning("Verschlüsselung von %s verlangt (%s), die Mail ist vom Absender signiert — "
                "nicht gesendet, Meldung an den Absender", sender, "S/MIME-Regel" if regel else "Absender")
    stats.increment("smime_encrypt_fehler")
    bilanz.eintragen(recipients, bilanz.ABGEWIESEN,
                     "Client-Signatur, Verschlüsselung nicht möglich, Meldung an den Absender")


def _enc_intern_normal(msg, sender, recipients) -> bool:
    """ENC_INTERN_NORMAL an und Umschlag samt An/Cc ausschließlich intern: der Wunsch gilt dann als „normal“."""
    if settings_store.get("ENC_INTERN_NORMAL") is not True:
        return False
    import intern as _intern_enc
    kopf = [a for _n, a in email.utils.getaddresses(
        (msg.get_all("To") or []) + (msg.get_all("Cc") or [])) if a]
    return bool(recipients) and bool(_intern_enc.alle_intern(list(recipients) + kopf, sender))


def _betreff_aus(roh) -> str:
    """Betreff einer noch nicht zerlegten Mail; nie ein Grund, sie nicht anzunehmen."""
    try:
        kopf = email.message_from_bytes((roh or b"").split(b"\r\n\r\n", 1)[0] + b"\r\n\r\n")
        return " ".join(_decode_subject(kopf.get("Subject", "")).split())[:200]
    except Exception:                                          # noqa: BLE001
        return ""


def _ablehnung_in_worten(text: str) -> str:
    """Was die Ablehnung für den Absender heißt. Der genaue Text steht darunter für die IT."""
    m = re.search(r"\b5\.(\d+)\.(\d+)", text or "")
    k = (m.group(1), m.group(2)) if m else ("", "")
    if k in (("1", "0"), ("1", "1"), ("1", "6"), ("1", "10"), ("4", "1")) or "user unknown" in (text or "").lower():
        return "Diese Adresse gibt es dort nicht."
    if k == ("2", "2"):
        return "Das Postfach ist voll."
    if k in (("2", "3"), ("3", "4")):
        return "Die Mail ist zu groß."
    if k == ("2", "1"):
        return "Das Postfach nimmt keine Mails an."
    if k[0] == "7":
        return "Der Mailserver dort lässt diese Mail nicht zu."
    return "Der Mailserver dort hat die Mail abgelehnt."


_VERSCHLUESSELN_AUS = (
    "Grund: Für dein Postfach ist Verschlüsseln nicht eingeschaltet.\n"
    "Frag deine IT, ob sie es einschaltet. Ist der Inhalt nicht vertraulich, sende die Mail ohne „Verschlüsseln“.\n")


def _send_ndr(original_sender: str, missing_certs: list[str] | None = None,
              override_body: str | None = None, abgelehnt: dict | None = None,
              grund: str = "Verschlüsseln nicht möglich", liste: list[str] | None = None,
              unverschluesselt: bool = False, ganz: bool = False) -> None:
    """Meldung an den eigenen Absender: Eine Mail kam nicht an. Baut Anfang und Ende für alle gleich.

    `override_body` ist der Teil dazwischen (Grund und was zu tun ist), `grund` steht im Betreff. `liste`: nur diese
    Empfänger sind betroffen. `unverschluesselt`: Verschlüsseln war verlangt — steht das Kürzel im Betreff, erklärt es
    ein Satz am Ende. `ganz`: `override_body` ist der ganze Text, und der Betreff sagt „Nicht angekommen“ statt „Nicht
    zugestellt“ (der fremde Mailserver hat abgelehnt, nicht dieser hier angehalten)."""
    # Nur Absender aus den eigenen Tenant-Domänen bekommen eine Meldung: Bei eingehender Post ist der
    # Absender oft gefälscht — eine Meldung an ihn wäre Rückstreuung (Backscatter). Sind weder
    # Postfächer noch Domänen bekannt (vor der Ersteinrichtung), lässt sich „intern“ nicht belegen: dann
    # keine Meldung — nur, wer als eigener Absender erkannt ist (Postfach-Konfiguration, Hybrid), bekommt sie.
    import intern as _intern_ndr
    _pf, _dom = _intern_ndr._postfaecher(), _intern_ndr._domaenen()
    if not _ist_eigener_absender(original_sender):
        log.warning("Unzustellbarkeitsmeldung an %s entfällt (Rückstreuung vermeiden): %s", original_sender,
                    "externer Absender" if (_pf or _dom) else "noch keine Postfächer oder Domänen bekannt")
        stats.increment("ndr_extern_unterdrueckt")
        return
    import ndr_bremse
    if not ndr_bremse.erlaubt(original_sender):
        log.error("Unzustellbarkeitsmeldung an %s unterdrückt: mehr als %d Meldungen in %d min — "
                  "Absender sendet fehlerhafte Post in Masse (Schleife oder Missbrauch?)",
                  original_sender, ndr_bremse.LIMIT, ndr_bremse.FENSTER_S // 60)
        stats.increment("ndr_unterdrueckt")
        return
    _bezug = _mail_in_arbeit.get() or ("", [])
    _betreff = _bezug[0] or "ohne Betreff"
    _an = ", ".join(_bezug[1][:5]) + (f" und {len(_bezug[1]) - 5} weitere" if len(_bezug[1]) > 5 else "")
    if abgelehnt:
        zeilen = "\n".join(f"  - {a}: {_ablehnung_in_worten(t)}" for a, (_c, t) in abgelehnt.items())
        fuer_it = "\n".join(f"  {a}: {c} {t[:160]}" for a, (c, t) in abgelehnt.items())
        _alle = {a.strip().lower() for a in _bezug[1]}
        body = (("Deine Mail ist NICHT angekommen, der Mailserver des Empfängers hat sie abgelehnt.\n\n"
                 if _alle and _alle <= {a.strip().lower() for a in abgelehnt} else
                 "Bei diesen Empfängern ist deine Mail NICHT angekommen, ihr Mailserver hat sie abgelehnt. "
                 "Alle übrigen haben sie bekommen.\n\n") + zeilen + "\n\n"
                "Das kannst du tun: Prüfe die Adresse auf Tippfehler und sende die Mail noch einmal. Stimmt die "
                "Adresse, gib diese Meldung an deine IT weiter.\n\n\nFür die IT:\n" + fuer_it + "\n")
        subject = "Nicht angekommen: Empfänger abgelehnt"
        if _bezug[1]:
            body = f"Es geht um deine Mail „{_betreff}“ an {_an}.\n\n" + body
    elif ganz:
        body, subject = override_body, f"Nicht angekommen: {grund}"
    else:
        # Notfall-Webmail: Dort wurde nichts abgeschickt, und die Mail steht nirgends unter „Gesendete Elemente“.
        _gesendet = "" if reinject.umgeleitet() else " Unter „Gesendete Elemente“ steht sie trotzdem."
        _mail = "Deine Mail" + (f" „{_betreff}“" if _bezug[1] else "")
        if missing_certs and not override_body:
            unverschluesselt = True
            override_body = (
                "Grund: Für diese Empfänger liegt kein S/MIME-Zertifikat vor:\n\n"
                + "\n".join(f"  - {m}" for m in missing_certs) +
                "\n\nLass dir von dem Empfänger eine digital signierte Mail schicken. Damit liegt das Zertifikat in der "
                "Regel vor, und du kannst erneut senden. Ist der Inhalt nicht vertraulich, sende die Mail ohne "
                "„Verschlüsseln“.\n")
            body = f"{_mail} wurde an keinen Empfänger zugestellt.{_gesendet}\n"
        elif liste:
            body = (f"{_mail} wurde an diese Empfänger nicht zugestellt:\n\n"
                    + "\n".join(f"  - {m}" for m in liste) + "\n\n")
        else:
            body = f"{_mail}{f' an {_an}' if _an else ''} wurde nicht zugestellt.{_gesendet}\n"
        body += override_body or ""
        _kuerzel = settings_store.get("ENC_TRIGGER") or "#enc"
        if unverschluesselt and _kuerzel.lower() in _bezug[0].lower():
            body += (f"\nIn deinem Betreff steht {_kuerzel}. Dieses Kürzel verschlüsselt eine Mail auch ohne den Knopf. "
                     "Lösche es, wenn du unverschlüsselt sendest.\n")
        subject = f"Nicht zugestellt: {grund}"
    # Nur eigene Absender kommen bis hierher (oben geprüft): Die Fußzeile nennt die Durchwahl der IT.
    import mitarbeiter
    body = body.rstrip("\n") + "\n\n" + mitarbeiter.fusszeile() + "\n"
    msg = email.mime.text.MIMEText(body, "plain", "utf-8")
    if abgelehnt:
        # RFC 3464: multipart/report mit maschinenlesbarem Status je Empfänger.
        bloecke = []
        kopf = email.message.Message()
        kopf["Reporting-MTA"] = f"dns; {settings_store.get('GATEWAY_NAME') or 'gateway'}"
        bloecke.append(kopf)
        for a, (c, t) in abgelehnt.items():
            blk = email.message.Message()
            blk["Final-Recipient"] = f"rfc822; {a}"
            blk["Action"] = "failed"
            blk["Status"] = "5.0.0"
            blk["Diagnostic-Code"] = f"smtp; {c} {' '.join(str(t).split())[:200]}"
            bloecke.append(blk)
        teil = email.message.Message()
        teil["Content-Type"] = "message/delivery-status"
        teil.set_payload(bloecke)
        bericht = email.mime.multipart.MIMEMultipart("report", report_type="delivery-status")
        bericht.attach(msg)
        bericht.attach(teil)
        msg = bericht
    # Als RFC-2047-Wort: Der Betreff enthält „ü“, und die SMTP-Policy schreibt
    # Kopfzeilen einer compat32-Nachricht nur als ASCII — roh eingesetzt brach
    # as_bytes() mit UnicodeEncodeError ab, und die Meldung ging nie hinaus.
    msg["Subject"] = email.header.Header(subject, "utf-8").encode()
    # Graph sendMail versendet immer als das angegebene Postfach — ein
    # abweichendes no-reply-From würde ErrorSendAsDenied auslösen. Die NDR
    # kommt daher vom Absender-Postfach selbst (existiert immer, ist intern).
    msg["From"] = original_sender
    msg["To"] = original_sender
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(
        domain=original_sender.split("@", 1)[-1] if "@" in original_sender else None)
    # Der Absender ist DL-Mitglied → die FromMemberOf-Regel routet die NDR
    # zurück zum Gateway. X-Sig-Applied sorgt dafür, dass sie dort unverändert
    # durchgereicht wird (keine Signatur, kein Loop). Auto-Submitted allein
    # trüge das NICHT: Graph sendMail verwirft den Kopf.
    msg["Auto-Submitted"] = "auto-replied"
    loop_detector.mark_as_signed(msg)
    import mime_policy
    ndr_bytes = msg.as_bytes(policy=mime_policy.SMTP_REINJECT)

    # Notbetrieb-Webmail: Exchange ist nicht erreichbar — die Meldung geht an
    # die Umleitung, das Webmail zeigt sie der Person an (notbetrieb_senden).
    import eigene_post
    betreff, mid = eigene_post.aus_mime(ndr_bytes)
    ok, weg = False, ""
    try:
        ok, weg = _ndr_zustellen(original_sender, ndr_bytes, missing_certs)
    finally:                                   # genau eine Zeile, auch wenn ein Weg scheitert und der nächste greift
        eigene_post.protokollieren(original_sender, [original_sender], betreff, mid, ok, weg=weg,
                                   fehler="kein Zustellweg nahm sie an", groesse=len(ndr_bytes))


def _ndr_zustellen(original_sender: str, ndr_bytes: bytes, missing_certs) -> tuple[bool, str]:
    """Die fertige Unzustellbarkeitsmeldung zustellen: (angenommen?, Weg)."""
    if reinject.umgeleitet():
        with bilanz.ausserhalb():
            reinject.send(original_sender, [original_sender], ndr_bytes)
        return True, "Notbetrieb"

    # Primär: Graph sendMail — Port 25 outbound ist z.B. in Azure blockiert,
    # der SMTP-Smarthost-Weg schlug dort mit "Network is unreachable" fehl.
    # Hybrid-Nutzer (seit v1.12.62 mit S/MIME): kein EXO-Postfach, Graph sendMail
    # ALS sie scheiterte sicher — gleich der Smarthost, ihr einziger Rückweg.
    import exo_mailboxes
    smtp_modus = settings_store.reinject_mode() == "smtp"
    hybrid = exo_mailboxes.ist_hybrid(original_sender)
    if hybrid:
        log.info("NDR für Hybrid-Nutzer %s — direkt über den Smarthost", original_sender)
    elif smtp_modus:
        # Im SMTP-Modus gehört auch die eigene Post über den Smarthost (Graph nur als Rückfall unten);
        # so entsteht auch keine Kopie in den Gesendeten Elementen des Absenders.
        log.info("NDR für %s — im SMTP-Modus über den Smarthost", original_sender)
    else:
        try:
            import graph_reinject
            if graph_reinject.send_via_graph_mime(original_sender, [original_sender], ndr_bytes):
                log.info("NDR sent via Graph to %s for missing certs: %s",
                         original_sender, missing_certs)
                return True, "Graph"
            log.warning("NDR via Graph returned False — trying SMTP smarthost")
        except Exception as exc:
            log.warning("NDR via Graph failed (%s) — trying SMTP smarthost", exc)

    import tls_ausgehend
    ctx = tls_ausgehend.kontext(pruefen=True)
    try:
        smarthost = config.EXO_SMARTHOST or settings_store.get("EXO_SMARTHOST") or ""
        port = int(settings_store.get("EXO_PORT") or 25)
        import aussenadresse
        with smtplib.SMTP(smarthost, port, timeout=15,
                          local_hostname=aussenadresse.ehlo_name()) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ctx)
            smtp.ehlo()
            smtp_senden.senden(smtp, "", [original_sender], ndr_bytes, weg="exchange_smtp")
        log.info("NDR sent to %s for missing certs: %s", original_sender, missing_certs)
        return True, "SMTP"
    except smtp_senden.ZustellstatusUnklar as exc:
        # Kein Rückfall auf Graph: die Meldung kann angekommen sein, eine zweite wäre ein Doppel.
        log.error("NDR an %s: Zustellstatus unklar (%s) — kein erneuter Versuch", original_sender, exc)
        return False, ""
    except Exception as exc:
        if smtp_modus and not hybrid:
            log.warning("NDR an %s: SMTP-Weg gescheitert (%s) — Rückfall Graph", original_sender, exc)
            try:
                import graph_reinject
                if graph_reinject.send_via_graph_mime(original_sender, [original_sender], ndr_bytes):
                    log.info("NDR sent via Graph (Rückfall) to %s for missing certs: %s",
                             original_sender, missing_certs)
                    return True, "Graph"
            except Exception as gexc:                                   # noqa: BLE001
                log.warning("NDR via Graph (Rückfall) failed: %s", gexc)
        log.error("Failed to send NDR to %s: %s", original_sender, exc)
        return False, ""


def _verschluesselung_im_inhalt(msg) -> bool:
    """Verlangt der (unverarbeitete) Inhalt Verschlüsselung? Betreff-Auslöser oder Kopf des Add-ins
    (X-Exo-Smime=verschluesseln). Regeltreffer sind hier nicht prüfbar — im Zweifel für die Sperre
    spricht, dass sie nur die Freigabe betrifft, nie die Zustellung."""
    try:
        betreff = _decode_subject(msg.get("Subject", "")).lower()
        trigger = (settings_store.get("ENC_TRIGGER") or "#enc").lower()
        if trigger in betreff:
            return True
        wert = str(msg.get(smime_kopf.KOPF) or "").strip().lower()
        return wert == "verschluesseln"
    except Exception:                                                   # noqa: BLE001
        return False


def _extract_mime_payload(msg_bytes: bytes, from_header: str, to_header: str,
                          cc_header: str, subject: str, date_header: str) -> dict:
    """Extract HTML body, plain text, and attachments from MIME bytes for portal storage."""
    import base64 as _b64
    try:
        msg = email.message_from_bytes(msg_bytes)
    except Exception:
        return {"from": from_header, "to": to_header, "cc": cc_header,
                "subject": subject, "date": date_header, "html": "", "text": "", "attachments": []}

    html_body, plain_body, attachments = "", "", []
    # Eingebettete Bilder (Content-ID, im HTML als „cid:…“). Das Portal zeigt die
    # Nachricht im Browser, und der kennt kein cid: — sonst stünde dort ein
    # kaputtes Bild (Logo der Signatur) und darunter derselbe Teil als Anhang.
    # Deshalb als data:-URI ins HTML; Anhang bleibt nur, was das HTML nicht
    # einbettet.
    bilder = mail_processor.eingebettete_bilder(msg)
    bild_cids = {b[0] for b in bilder}
    for part in (msg.walk() if msg.is_multipart() else [msg]):
        ct = part.get_content_type()
        cd = part.get("Content-Disposition", "")
        if part.get_payload() is None:
            continue
        if (part.get("Content-ID") or "").strip().strip("<>").strip() in bild_cids:
            continue                      # unten: eingebettet oder Anhang
        is_att = "attachment" in cd.lower() or bool(part.get_filename())
        if ct == "text/html" and not is_att and not html_body:
            try:
                charset = part.get_param("charset") or "utf-8"
                html_body = (part.get_payload(decode=True) or b"").decode(charset, errors="replace")
            except Exception:
                pass
        elif ct == "text/plain" and not is_att and not plain_body:
            try:
                charset = part.get_param("charset") or "utf-8"
                plain_body = (part.get_payload(decode=True) or b"").decode(charset, errors="replace")
            except Exception:
                pass
        elif is_att:
            try:
                data = part.get_payload(decode=True)
                if data:
                    fname = part.get_filename() or "attachment"
                    attachments.append({"name": fname, "type": ct,
                                        "data": _b64.b64encode(data).decode()})
            except Exception:
                pass
    html_body, benutzt = mail_processor.cid_als_data(html_body, bilder)
    attachments += [{"name": name, "type": typ, "data": _b64.b64encode(daten).decode()}
                    for cid, typ, daten, name in bilder if cid not in benutzt]
    return {"from": from_header, "to": to_header, "cc": cc_header or "",
            "subject": subject, "date": date_header,
            "html": html_body, "text": plain_body, "attachments": attachments}


def _restore_envelope_headers(inner_msg: email.message.Message,
                               outer_msg: email.message.Message) -> None:
    """Hülle ANLEGEN: der verschlüsselten Nachricht die Kopfzeilen des Originals geben."""
    huelle.uebernehmen(inner_msg, outer_msg)



def _geteilt_eigene_signatur(block: str, vorlagen: dict, cfg: dict, absender: str,
                             mailbox_cfg: dict, user_data, extra: dict) -> bool:
    """Trägt die Add-in-Signatur `block` eine Vorlage des geteilten Postfachs?
    Geprüft werden alle Vorlagen, die dort entstehen können: Signatur,
    Antwort-Signatur, interne, und was das Knopf-Add-in zur Wahl stellt."""
    import policies
    namen = {vorlagen.get(s) for s in ("sig", "min", "intern")}
    for wahl in (cfg.get("addin_templates"), policies.addin_freigabe(absender, mailbox_cfg)):
        if wahl == "*":
            namen.update(signature_engine.list_templates())
        elif isinstance(wahl, list):
            namen.update(wahl)
    leer = graph_client.UserData()
    for name in sorted(n for n in namen if n):
        html, _ = signature_engine.render(user_data, template_name=name, extra=extra)
        neutral, _ = signature_engine.render(leer, template_name=name, extra=extra)
        if mail_processor.traegt_vorlage(block, html, neutral):
            return True
    return False


# ── S/MIME eingeschaltet, aber unsigniert: gedrosselte Warnung ─────────────
_SMIME_UNSIGNIERT_PAUSE_S = 3600
_smime_unsigniert_zuletzt: dict[str, float] = {}


def smime_unsigniert_melden(absender: str) -> bool:
    """WARNING „S/MIME eingeschaltet, Post unsigniert“ — höchstens einmal je
    Absender und Stunde, damit ein Postfach ohne Zertifikat das Protokoll nicht
    flutet. True = gemeldet."""
    import time as _t
    a = (absender or "").strip().lower()
    jetzt = _t.monotonic()
    vorher = _smime_unsigniert_zuletzt.get(a)
    if vorher is not None and jetzt - vorher < _SMIME_UNSIGNIERT_PAUSE_S:
        return False
    _smime_unsigniert_zuletzt[a] = jetzt
    log.warning("S/MIME ist für %s eingeschaltet, aber Signieren war nicht möglich "
                "(kein Zertifikat oder Schlüssel) — Post geht unsigniert hinaus. "
                "Postfächer → S/MIME prüfen. (Nächste Meldung frühestens in 1 h.)", a)
    return True


# Zugelassene Einlieferung eines Geräts oder Logins, bis die Antwort feststeht (_relay_zaehlen).
# Betreff und Empfänger der Mail in Arbeit: Jede Meldung an den Absender nennt, um welche es geht.
_mail_in_arbeit: contextvars.ContextVar[tuple[str, list[str]] | None] = contextvars.ContextVar("mail_in_arbeit", default=None)
_relay_einlieferung: contextvars.ContextVar[dict | None] = contextvars.ContextVar("relay_einlieferung", default=None)


def _relay_zaehlen(antwort: str) -> None:
    """Gezählt wird nach der Antwort: Angenommen ist nur, was mit 2xx quittiert wurde. Bekommt das Gerät 4xx/5xx,
    wiederholt es oder gibt auf — als angenommen gezählt, stünde dieselbe Mail mehrfach in der Statistik."""
    e = _relay_einlieferung.get()
    if not e:
        return
    import relay_hosts
    import relay_stats
    if str(antwort).startswith("2"):
        if not e["identitaet"]:                 # „Letzte Mail“ und Tageszähler in der Geräteliste
            relay_hosts.merke_zustellung(e["ip"], tls=bool(e["tls"]))
        relay_stats.merke(**e)
    else:
        relay_stats.merke_abgelehnt(e["ip"], e["identitaet"])


class SignatureHandler:
    async def handle_PROXY(self, server, session, envelope, proxy_data):
        """PROXY-Vorspann einer eingetragenen Firewall (smtp_proxy.py).

        Wird nur gerufen, wenn der Listener den Vorspann verlangt hat — also nur
        für Verbindungen von eingetragenen Adressen. Ab hier gilt für die ganze
        Sitzung die Ursprungsadresse: Quell-IP-Prüfung, Relay, Tenant-Gate und
        Protokoll sehen Exchange, nicht die Firewall. False schließt die
        Verbindung (aiosmtpd), etwa beim v2-Befehl LOCAL ohne Ursprungsadresse.
        """
        import smtp_proxy
        ueber = (session.peer or ("",))[0]
        quelle = smtp_proxy.echte_quelle(proxy_data)
        if quelle is None:
            log.warning("SMTP: PROXY-Vorspann von %s ohne verwertbare Ursprungsadresse "
                        "— Verbindung geschlossen", ueber)
            return False
        session.peer = quelle
        server._echte_quelle = quelle       # überlebt STARTTLS (main._LenientSMTP)
        log.info("SMTP: Verbindung über Proxy %s, Ursprung %s", ueber, quelle[0])
        return True

    async def handle_RCPT(self, server, session, envelope, address, rcpt_options):
        """Wie aiosmtpd ohne Haken — außer im ausgerufenen Notfall: Dann prüft
        `notbetrieb_eingang` Post von außen schon hier (Empfänger, Greylisting).
        Endgültig entscheidet `handle_DATA`; ein Fehler hier lässt durch, weil
        die Prüfung dort wiederholt wird."""
        try:
            import notbetrieb_eingang
            antwort = notbetrieb_eingang.rcpt_pruefen(
                (session.peer or ("",))[0], session, envelope.mail_from or "", address,
                len(envelope.rcpt_tos))
        except Exception as exc:                                    # noqa: BLE001
            log.warning("Notfall-Eingang: Empfängerprüfung fehlgeschlagen: %s", exc)
            antwort = None
        if antwort:
            return antwort
        # Nennt der Absender dieselbe Adresse mehrfach (auch in anderer Schreibweise), bleibt es EIN Empfänger:
        # sonst bekäme er die Mail mehrfach zugestellt, und die Bilanz meldete „doppelt bedient“.
        if address.strip().lower() in {a.strip().lower() for a in envelope.rcpt_tos}:
            log.info("SMTP: Empfänger %s mehrfach genannt — nur einmal bedient", address)
            return "250 OK"
        envelope.rcpt_tos.append(address)
        envelope.rcpt_options.extend(rcpt_options)
        return "250 OK"

    async def handle_DATA(self, server, session, envelope):
        """Nimmt die Mail an (siehe `_handle_DATA`) und prüft danach die Empfänger-Bilanz."""
        # Warteschlange voll (Anzahl oder Platz): vorübergehend ablehnen, BEVOR die Mail angenommen wird —
        # Exchange bzw. der Absender wiederholt (bis zu 2 Tage). Danach wäre Zurückhalten nicht mehr möglich.
        voll = held_mails.voll_grund_gemerkt()
        if voll:
            stats.increment("held_voll")
            log.error("Warteschlange voll (%s) — Mail von %s vorübergehend abgelehnt (451)",
                      voll, envelope.mail_from)
            return "451 4.3.1 Warteschlange voll, bitte später erneut senden"
        arbeiter_pool.hauptschleife_merken()

        async def _bearbeiten():
            # Eigener Kontext je Mail (ContextVars der Bilanz, des Protokolls) im Arbeiter.
            bilanz.beginnen(list(envelope.rcpt_tos))
            import gesendete_kopie
            kopien = gesendete_kopie.beginnen()
            _relay_einlieferung.set(None)
            _mail_in_arbeit.set((_betreff_aus(envelope.content), list(envelope.rcpt_tos)))
            antwort = await self._handle_DATA(server, session, envelope)
            gesendete_kopie.aufraeumen(kopien, envelope.mail_from)
            _relay_zaehlen(antwort)
            if bilanz.PRUEFUNG and str(antwort).startswith("2"):
                stats.increment("bilanz_geprueft")
                self._bilanz_pruefen(envelope)
            return antwort

        lauf = arbeiter_pool.starten(_bearbeiten)
        if lauf is None:
            stats.increment("arbeiter_voll")
            log.error("Alle Arbeiter belegt — Mail von %s vorübergehend abgelehnt (451)", envelope.mail_from)
            return "451 4.3.2 Gateway ausgelastet, bitte später erneut senden"
        return await lauf

    def _bilanz_pruefen(self, envelope) -> None:
        """Jeder Empfänger einer angenommenen Mail hat genau ein Ergebnis (bilanz.py). Eine Lücke wird
        laut gemeldet und die Mail ZURÜCKGEHALTEN, statt still verloren zu gehen."""
        luecke, doppelt = bilanz.offen(), bilanz.doppelt()
        if not luecke and not doppelt:
            return
        absender = envelope.mail_from
        if luecke:
            log.error("BILANZ: %d von %d Empfängern ohne Ergebnis, Mail wird zurückgehalten: from=%s to=%s",
                      len(luecke), len(envelope.rcpt_tos), absender, luecke)
            stats.increment("bilanz_luecke")
        if doppelt:
            log.error("BILANZ: Empfänger doppelt bedient: from=%s %s", absender, doppelt)
            stats.increment("bilanz_doppelt")
        try:
            import mail_audit
            import email as _e
            kopf = _e.message_from_bytes(envelope.content[:65536])
            gemeinsam = dict(sender=absender, subject=str(kopf.get("Subject") or "")[:200],
                             message_id=str(kopf.get("Message-ID") or "").strip(),
                             size_bytes=len(envelope.content))
            if luecke:
                mail_audit.log_event(recipients=luecke, action="bilanz_luecke",
                                     error="ohne Ergebnis: " + ", ".join(luecke)[:250], **gemeinsam)
            if doppelt:
                mail_audit.log_event(recipients=list(doppelt), action="bilanz_doppelt",
                                     error="doppelt: " + ", ".join(doppelt)[:250], **gemeinsam)
        except Exception as exc:                                            # noqa: BLE001
            log.error("BILANZ: Audit fehlgeschlagen: %s", exc)
        if luecke:
            try:
                import held_mails
                # Das Original (unverarbeitet) wird zurückgehalten: Verlangte die Mail Verschlüsselung,
                # sperrt die Freigabe den Klartextversand (held_mails.freigabe_sperre).
                held_mails.hold(absender, luecke, envelope.content, reason="bilanz_luecke",
                                verschluesselung_verlangt=bilanz.verlangt_verschluesselung())
            except Exception as exc:                                        # noqa: BLE001
                log.error("BILANZ: Zurückhalten fehlgeschlagen — Mail für %s könnte verloren sein: %s", luecke, exc)
        if bilanz.STRENG:
            raise AssertionError(f"Empfänger-Bilanz: Lücke {luecke} / doppelt {doppelt} "
                                 f"/ Ergebnisse {bilanz.ergebnisse()}")

    async def _handle_DATA(self, server, session, envelope):
        # Trace-ID: ab hier trägt jede Log-Zeile dieser Transaktion den
        # "[mail:xxxxxxxx]"-Prefix (mail_trace.TraceFilter) — Suche nach der
        # ID liefert das komplette Bild der Nachricht
        import mail_trace
        mail_trace.new_trace()
        import smime_spur
        smime_spur.beginnen()
        # ── Source-IP allowlist (reject before any processing) ─────────────
        # Only Exchange Online's connector may reach :25; anything else could
        # abuse the gateway to inject/relay mail via the trusted connector.
        peer_ip = ""
        try:
            peer_ip = (session.peer or ("",))[0]
        except Exception:
            pass
        # Ohne Absenderadresse greift keine der Zugangsprüfungen unten (Quell-IP,
        # Tenant-Gate, Relay) — sie fragen alle `if peer_ip`. Eine Netz-
        # verbindung hat immer eine (PROXY ohne Ursprung schließt sie,
        # handle_PROXY). Der einzige gewollte Fall ohne Adresse ist der Aufruf
        # aus dem Notbetrieb-Webmail im Prozess; er kennzeichnet sich. Alles
        # andere wird abgewiesen statt still durchgelassen.
        import notbetrieb as _nb
        _nb.eingang_ordner.set("inbox")
        _nb.eingang_quelle.set(peer_ip)
        if not peer_ip and not getattr(session, "notbetrieb_intern", False):
            log.warning("SMTP: Einlieferung ohne Absenderadresse abgewiesen")
            return "554 5.7.1 Access denied"
        # Kommt die Verbindung aus einem Netz, das ausdruecklich fuer das
        # SMTP-Relay freigegeben ist? Dann gilt die Exchange-Adressliste nicht —
        # ein Drucker steht nun einmal nicht in Microsofts Adressbereichen.
        # Dafuer greifen die Grenzen aus `smtp_relay` (Absenderdomaene, Ziel).
        import smtp_relay
        # Ein vorgelagertes Gateway (Tenant-Weiterleitung) reicht Post aus
        # Exchange weiter: Es gilt wie der Connector und NICHT als Relay-Geraet.
        # Sonst traefen die Relay-Grenzen jede Post mit fremdem Absender — die
        # gesamte eingehende Post, die eine Transportregel herschickt (etwa
        # Bestaetigungsmails der CA).
        vorgelagert = smtp_relay.ist_vorgelagertes_gateway(peer_ip) if peer_ip else False
        aus_relay_netz = (not vorgelagert and smtp_relay.ist_relay_quelle(peer_ip)
                          if peer_ip else False)

        sender = envelope.mail_from
        recipients = envelope.rcpt_tos
        raw = envelope.content

        # Authentifizierte Einlieferung (Submission 587): Der Peer hat sich mit
        # dem Login einer Sende-Identität angemeldet. Das ersetzt die IP-Prüfung —
        # ein Gerät mit gültigem Login darf einliefern, gleich aus welchem Netz.
        _ident = (getattr(session, "auth_data", None)
                  if getattr(session, "authenticated", False) else None)

        # Notfall ausgerufen: Post von außen (MX zeigt aufs Gateway). Sie gilt
        # weder als Exchange-Connector noch als Relay — eigene Prüfung in
        # notbetrieb_eingang, danach der normale Weg für eingehende Post; die
        # Zustellung lenkt reinject in die Kopie. Eigene Exchange-Post (eigene
        # Tenant-Kennung) bleibt beim Connector-Weg.
        _notfall_eingang = None
        if not _ident:
            try:
                import notbetrieb_eingang
                _notfall_eingang = notbetrieb_eingang.quelle(peer_ip, session)
                if _notfall_eingang:
                    import email.parser as _ep
                    _kopf = _ep.BytesHeaderParser().parsebytes(raw)
                    _notfall_eingang = notbetrieb_eingang.quelle_nach_kopf(
                        _notfall_eingang, tenant_kopf.lesen(_kopf))
                    if _notfall_eingang == notbetrieb_eingang.CONNECTOR:
                        _notfall_eingang = None
            except Exception as exc:                                # noqa: BLE001
                # Im Zweifel zu: lieber eine Mail später als ein offenes Relay.
                log.error("Notfall-Eingang: Einordnung fehlgeschlagen: %s", exc)
                return "451 4.3.0 Vorübergehender Fehler"
            if _notfall_eingang:
                _nf_antwort = notbetrieb_eingang.data_pruefen(_notfall_eingang, peer_ip, recipients, len(raw))
                if _nf_antwort:
                    log.info("NOTFALL-EINGANG abgewiesen (%s): %s → %s: %s", _notfall_eingang,
                             sender, recipients[:3], _nf_antwort)
                    return _nf_antwort
                log.info("NOTFALL-EINGANG (%s): %s → %s (von %s)", _notfall_eingang,
                         sender, ", ".join(recipients[:3]), peer_ip)
                # Echtheit (SPF/DKIM/DMARC) — im Normalbetrieb prüft das Exchange.
                import notbetrieb_echtheit as _ne
                try:
                    _echt = await asyncio.to_thread(
                        _ne.pruefen, raw, sender or "", peer_ip, str(getattr(session, "host_name", "") or ""))
                except Exception as exc:                            # noqa: BLE001
                    log.error("Notfall-Eingang: Echtheitsprüfung fehlgeschlagen: %s", exc)
                    return "451 4.7.0 Vorübergehender Fehler"
                if _echt["entscheidung"] == _ne.ABWEISEN:
                    log.warning("NOTFALL-EINGANG abgewiesen: %s → %s: %s", sender, recipients[:3], _echt["grund"])
                    notbetrieb_eingang._zaehlen("unecht")
                    return "550 5.7.1 Absender nicht bestätigt (SPF/DKIM/DMARC)"
                if _echt["entscheidung"] == _ne.SPAETER:
                    log.info("NOTFALL-EINGANG später: %s", _echt["grund"])
                    return "451 4.7.0 Prüfung vorübergehend nicht möglich"
                raw = _ne.kopf_setzen(raw, _ne.kennung(), _echt["ar"])
                _nb.eingang_ordner.set(_echt["entscheidung"])
                if _echt["entscheidung"] == _ne.JUNK:
                    notbetrieb_eingang._zaehlen("junk")
                    log.info("NOTFALL-EINGANG in Junk-E-Mail: %s", _echt["grund"])

        # Relay-Post: verschlüsselt eingeliefert? Geht sie nach außen? (Tagesstatistik und Protokoll)
        _relay_tls = (bool(_ident.get("tls")) if _ident else bool(getattr(session, "ssl", None))
                      if aus_relay_netz else None)
        if _ident:
            import sende_identitaeten
            erlaubt, grund, antwort = sende_identitaeten.pruefe(_ident, sender, recipients)
            if not erlaubt:
                log.warning("Submission abgelehnt: %s", grund)
                try:
                    mail_audit.log_event(
                        sender=sender, recipients=recipients, subject="",
                        message_id="", action="relay_abgelehnt", error=grund,
                        relay_ip=peer_ip, relay_id=str(_ident.get("login", "")), tls=_relay_tls)
                except Exception:                       # noqa: BLE001
                    pass
                import relay_stats
                relay_stats.merke_abgelehnt(peer_ip, str(_ident.get("login", "")))
                return antwort
            log.info("Submission: %s → %s (Identität %s, von %s, TLS: %s)",
                     sender, ", ".join(recipients[:3]),
                     _ident.get("name") or _ident.get("login"), peer_ip,
                     "ja" if _ident.get("tls") else "NEIN")
            import relay_stats
            _relay_einlieferung.set({"ip": peer_ip, "absender": sender, "empfaenger": list(recipients),
                                     "bytes_": len(raw), "identitaet": str(_ident.get("login", "")),
                                     "tls": _relay_tls, "extern": relay_stats.geht_nach_aussen(recipients)})
            # Weiches Tageskontingent: nur ein Protokoll-Hinweis, KEINE Abweisung —
            # die Einlieferung läuft weiter. Nur prüfen, wenn überhaupt ein Limit
            # gesetzt ist (die allermeisten Identitäten haben keins).
            _kont = int(_ident.get("kontingent") or 0)
            if _kont:
                _heute_n = relay_stats.heute_zaehler(str(_ident.get("login", ""))) + 1      # diese hier mit
                if _heute_n > _kont:
                    log.warning("Sende-Identität %s über Tageskontingent (%d/%d) — "
                                "Einlieferung läuft weiter (weiches Limit)",
                                _ident.get("login") or "?", _heute_n, _kont)
        elif peer_ip and not aus_relay_netz and not vorgelagert and not _notfall_eingang:
            import exo_erkennung
            import smtp_acl
            # Exchange Online an Adresse und/oder Client-Zertifikat erkennen
            # (Stufe EXO_ERKENNUNG). Vorgabe: eins von beiden genügt — hinter
            # einer Firewall mit Source-NAT trägt das Zertifikat.
            _exo_ok, _exo_merkmal = exo_erkennung.pruefe(peer_ip, session)
            if _exo_ok and not smtp_acl.is_allowed(peer_ip):
                log.info("SMTP: %s am Client-Zertifikat als Exchange Online erkannt "
                         "(Adresse allein nicht zugelassen)", peer_ip)
            if not _exo_ok:
                log.warning("SMTP: rejected connection from %s — not an allowed "
                            "source (Exchange Online allowlist; Merkmal: %s, Stufe %s)",
                            peer_ip, _exo_merkmal, exo_erkennung.stufe())
                # Eigene Exchange-Post (eigene Tenant-Kennung)? → Band + Abnahme.
                exo_erkennung.merke_abweisung(peer_ip, raw)
                smtp_acl.record_reject(peer_ip)
                # Auch im übergreifenden Angriffs-Indikator vermerken (Tagesbericht
                # + Live-Panel), nicht nur in der ACL-eigenen Liste.
                try:
                    import anmelde_ereignisse
                    anmelde_ereignisse.merke("port25", peer_ip,
                                             "Quelle nicht in der Erlaubnisliste")
                except Exception:                       # noqa: BLE001
                    pass
                # ⚠️ Nur bei eingeschaltetem Relay merken. Sonst sammelte jedes
                # Gateway die Adressen jedes Spam-Bots, der je eine Sitzung bis
                # DATA gefuehrt hat — eine Liste, in der das eine neue Geraet
                # nicht mehr zu finden waere.
                #
                # KEIN `import settings_store` hier: Das Modul steht schon oben
                # (Zeile 19). Ein Import in einem Zweig macht den Namen fuer die
                # GANZE Funktion lokal — jede Mail, die diesen Zweig nicht
                # durchlaeuft, stirbt dann weiter unten an UnboundLocalError.
                if settings_store.get("SMTP_RELAY_ENABLED"):
                    import relay_hosts
                    relay_hosts.merke_abweisung(
                        peer_ip, sender, recipients,
                        "nicht in der Geräteliste")
                return "554 5.7.1 Access denied"

        # ⚠️ Die Relay-Pruefung steht NACH dem Einlesen von Absender und
        # Empfaengern, weil sie beide braucht — und VOR jeder Verarbeitung,
        # damit eine abgelehnte Nachricht das Gateway nicht erst durchlaeuft.
        # `not _ident`: eine authentifizierte Submission ist oben schon geprueft;
        # sie soll nicht zusaetzlich als IP-Relay behandelt werden.
        if aus_relay_netz and not _ident:
            erlaubt, grund, antwort = smtp_relay.pruefe(sender, recipients, peer_ip)
            if not erlaubt:
                log.warning("%s", grund)
                # ⚠️ Die Ablehnung gehoert ins Mail-Protokoll, nicht nur ins
                # Logbuch: Eine Grenze, deren Wirken nirgends nachschlagbar ist,
                # faellt unbemerkt aus. Ein
                # Drucker, der seit Wochen abgewiesen wird, waere sonst erst
                # auffindbar, solange die Logzeile noch im Puffer steht.
                try:
                    mail_audit.log_event(
                        sender=sender, recipients=recipients, subject="",
                        message_id="", action="relay_abgelehnt", error=grund,
                        relay_ip=peer_ip, tls=_relay_tls)
                except Exception:                       # noqa: BLE001
                    pass                                # Protokoll darf Post nie aufhalten
                # Auch hier merken: Ein EINGETRAGENES Geraet, das an der
                # Absender- oder Zielgrenze scheitert, ist der zweite haeufige
                # Fall — und ohne diesen Eintrag ebenso unsichtbar wie ein
                # unbekanntes. Die Uebersicht zeigt zu jeder Zeile, ob die
                # Adresse bereits in der Geraeteliste steht.
                import relay_hosts as _rh
                _rh.merke_abweisung(peer_ip, sender, recipients, grund)
                import relay_stats
                relay_stats.merke_abgelehnt(peer_ip)
                return antwort
            log.info("SMTP-Relay: %s → %s (von %s)",
                     sender, ", ".join(recipients[:3]), peer_ip)
            # Zeitpunkt, Tageszaehler und Statistik schreibt `_relay_zaehlen` fort,
            # sobald die Antwort feststeht: Gezaehlt wird angenommene Post, nicht
            # jeder Versuch — sonst zeigte die Uebersicht einen regen Drucker, der
            # in Wahrheit nur abgewiesen wird. `_relay_tls`: Fuer Relay-Geraete ist
            # STARTTLS keine Pflicht — ohne diese Angabe waere nicht erkennbar, wer
            # im Klartext liefert.
            import relay_stats
            _relay_einlieferung.set({"ip": peer_ip, "absender": sender, "empfaenger": list(recipients),
                                     "bytes_": len(raw), "identitaet": "",
                                     "tls": _relay_tls, "extern": relay_stats.geht_nach_aussen(recipients)})
        elif vorgelagert and not _ident:
            # Ab hier wie Post vom Connector (Tenant-Gate, Weiterleitung).
            # Gezaehlt wird trotzdem, damit die Geraeteliste zeigt, dass die
            # Weiterleitung lebt — nicht aber in relay_stats: Das ist die
            # Statistik eingelieferter Geraetepost, keine Exchange-Post.
            log.info("Vorgelagertes Gateway %s: %s → %s",
                     peer_ip, sender, ", ".join(recipients[:3]))
            import relay_hosts
            relay_hosts.merke_zustellung(peer_ip, tls=bool(getattr(session, "ssl", None)))
        wants_encryption = False  # tracked for fallback safety
        _t0 = time.monotonic()
        # Quelle einer per SMTP-Relay eingelieferten Nachricht — leer bei Post,
        # die auf dem regulaeren Exchange-Weg kommt. Damit wird jede Audit-Zeile
        # als Relay-Zeile erkennbar; die relay-fokussierte Protokollansicht filtert
        # genau darauf. relay_ip = Quell-IP (IP-Relay oder Geraet der Submission),
        # relay_id = die authentifizierte Sende-Identitaet (Login) — je nach
        # Auth-Stufe ist mal das eine, mal das andere die aussagekraeftige Groesse.
        _relay_quelle = peer_ip if (aus_relay_netz or _ident) else ""
        _relay_id = str(_ident.get("login", "")) if _ident else ""

        def _audit(action: str, *, subject: str = "", error: str | None = None) -> None:
            import eigene_post
            if eigene_post.ist_ruecklauf(_mid):
                # Eigene Post des Gateways, von Exchange noch einmal hergeschickt: keine zweite Zustellung derselben Mail.
                error = "Rücklauf einer Mail des Gateways selbst über Exchange" + (f"; {error}" if error else "")
            try:
                mail_audit.log_event(
                    sender=sender,
                    recipients=recipients,
                    subject=subject or _subject,
                    message_id=_mid,
                    action=action,
                    size_bytes=len(raw),
                    processing_ms=int((time.monotonic() - _t0) * 1000),
                    error=error,
                    relay_ip=_relay_quelle,
                    relay_id=_relay_id,
                    tls=_relay_tls if _relay_quelle else None,
                    smime=smime_spur.eintraege(action),
                )
            except Exception as exc:
                log.warning("mail_audit: _audit(%s) failed — dashboard/stats counter "
                            "will diverge from mail log for this event: %s", action, exc)

        _subject = ""
        _mid = ""

        global _in_flight
        _in_flight += 1
        try:
            msg = email.message_from_bytes(raw)
            _subject = _decode_subject(msg.get("Subject", ""))
            _mid = (msg.get("Message-ID") or "").strip()
            ct = msg.get_content_type().lower()
            # Anker-Zeile: verknüpft Absender/Empfänger/Message-ID mit der
            # Trace-ID — Suche nach Adresse oder MID liefert die [mail:…]-ID
            log.info("Eingang: from=%s to=%s subject=%r mid=%s",
                     sender, recipients, _subject[:80], _mid)
            # Eigene Absenderadresse, aber von außen angenommen? Nur auf dem Exchange-Weg: Geräte und angemeldete
            # Einlieferungen schreiben ihre Kopfzeilen selbst.
            _von_aussen = False
            _vom_connector = bool(peer_ip) and not aus_relay_netz and not _ident and not _notfall_eingang
            if not aus_relay_netz and not _ident and not _notfall_eingang:
                _echt_lage = absender_echt.einstufen(sender, msg)
                _von_aussen = _echt_lage != absender_echt.INTERN
                if _von_aussen:
                    stats.increment("absender_eigen_extern")
            absender_echt.von_aussen.set(_von_aussen)
            absender_echt.aus_exchange.set(_vom_connector and not _von_aussen)
            # Kopfzeilen nur auf Stufe DEBUG — zur Fehlersuche, etwa ob bei
            # „Senden als“ aus einem geteilten Postfach die Person noch erkennbar
            # ist (Sender, X-MS-Exchange-…). Werte gekürzt, Zeilenumbrüche raus.
            if log.isEnabledFor(logging.DEBUG):
                for _k, _v in msg.items():
                    log.debug("Kopfzeile: %s: %s", _k, " ".join(str(_v).split())[:300])

            # ── Tenant-Weiterleitung: Post eines eingetragenen FREMDEN Tenants
            # geht byte-genau an dessen Ziel (z. B. ein zweites Gateway im LAN,
            # wenn sich beide eine öffentliche IP und damit Port 25 teilen) —
            # vor jeder Verarbeitung, ohne Signatur, ohne DKIM-Eingriff.
            # Steht VOR dem Tenant-Gate und gilt unabhängig von dessen Schalter:
            # Ohne Route bleibt es bei der Abweisung unten. Scheitert der Hop,
            # antwortet das Gateway vorläufig (451) und Exchange Online stellt
            # erneut zu — KEINE eigene Warteschlange, deren Wiederholung über
            # `reinject.send()` den eigenen Smarthost träfe.
            # Nur für Post aus dem Exchange-Weg: Relay-Geräte und authentifizierte
            # Einlieferungen (587) sind lokal — dort stammt die Kennung nicht von
            # Exchange, sondern stünde so im Kopf, wie das Gerät sie schreibt.
            if peer_ip and not aus_relay_netz and not _ident and not _notfall_eingang:
                _fremd_tenant = tenant_kopf.lesen(msg)
                _eigen_tenant = (config.TENANT_ID or settings_store.get("TENANT_ID")
                                 or "").strip().lower()
                if _fremd_tenant and _fremd_tenant != _eigen_tenant:
                    import domain_routing
                    _tziel = domain_routing.route_fuer_tenant(_fremd_tenant)
                    if _tziel and domain_routing.ist_schleife(_fremd_tenant, _mid, recipients):
                        log.warning("Tenant-Weiterleitung %s → %s: mid=%s ging in %d s schon "
                                    "%d-mal weiter — Schleife, abgewiesen",
                                    _fremd_tenant, _tziel, _mid,
                                    domain_routing.SCHLEIFE_FENSTER_S,
                                    domain_routing.SCHLEIFE_MAX)
                        _audit("tenant_schleife",
                               error=f"Schleife Richtung {_tziel} (gleiche Nachricht "
                                     f"{domain_routing.SCHLEIFE_MAX}× weitergereicht)")
                        return "554 5.4.14 Routing-Schleife erkannt, Nachricht abgewiesen"
                    if _tziel:
                        import relay_stats
                        _abl_marke = smtp_senden.beginnen()
                        try:
                            await asyncio.to_thread(
                                reinject._relay_to_target, _tziel, sender, recipients, raw,
                                antwort_s=reinject.ANTWORT_NACH_DATEN_S)
                        except Exception as exc:              # noqa: BLE001
                            smtp_senden.beenden(_abl_marke)
                            log.error("Tenant-Weiterleitung %s → %s fehlgeschlagen: %s",
                                      _fremd_tenant, _tziel, exc)
                            relay_stats.merke_routing(
                                _tziel, len(raw), ok=False, absender=sender,
                                empfaenger=recipients, inhalt=raw,
                                fehler_text=f"{type(exc).__name__}: {exc}")
                            stats.increment("tenant_fehler")
                            _audit("tenant_fehler", error=f"Tenant-Weiterleitung→{_tziel}: {exc}")
                            return "451 4.4.0 Weiterleitung voruebergehend nicht moeglich"
                        # Teilablehnung beim zweiten Gateway: dieselbe Behandlung wie in send().
                        reinject.abgelehnte_nach_weiterleitung(
                            sender, recipients, raw, smtp_senden.beenden(_abl_marke))
                        domain_routing.merke_weiterleitung(_fremd_tenant, _mid, recipients)
                        relay_stats.merke_routing(_tziel, len(raw), ok=True,
                                                  absender=sender, empfaenger=recipients,
                                                  inhalt=raw)
                        _audit("tenant_weitergeleitet")
                        return "250 OK"

            # ── Tenant-Gate: Post aus dem EXO-IP-Raum muss aus dem EIGENEN
            # Tenant stammen. Microsofts Adressbereiche teilen sich ALLE
            # M365-Tenants; ohne diese Prüfung könnte ein fremder Tenant über
            # einen Outbound-Connector auf unseren Hostnamen den Gateway als
            # offenes Relay unter der Reputation des eigenen Tenants missbrauchen.
            # EXO stempelt `X-MS-Exchange-CrossTenant-Id` auf dem eigenen Connector;
            # ein fremder Tenant trägt seine eigene Kennung und kann unsere nicht
            # setzen. Relay-Geräte (aus_relay_netz) sind lokal und tragen den
            # Header nicht → ausgenommen. Nur über die Konfigurationsdatei
            # abschaltbar (RELAY_TENANT_CHECK, NOTNAGEL) — etwa für ein bewusst
            # mehrmandantiges Relay.
            # `not _ident`: Eine angemeldete Einlieferung (587) kommt von einem
            # Gerät, nicht aus Exchange — sie trägt nie eine Tenant-Kennung und
            # gehört weder in die Zählung noch unter die strenge Prüfung.
            # `_eigene_testmail`: die Testmail aus der Oberfläche (/api/test-mail) über
            # 127.0.0.1 — Einmal-Kennung, siehe testmail_kennung.py. Sie kommt nicht aus
            # Exchange; STRENG wiese sie sonst ab, ohne STRENG zählte sie als ohne Kopf.
            import testmail_kennung
            _eigene_testmail = testmail_kennung.einloesen(msg, peer_ip)
            if _eigene_testmail:
                log.info("SMTP: Testmail aus der Oberfläche (%s) — Herkunftsprüfung entfällt", peer_ip)
            if (peer_ip and not aus_relay_netz and not _ident and not _notfall_eingang
                    and not _eigene_testmail
                    and settings_store.get("RELAY_TENANT_CHECK") is not False):
                _own_tenant = (config.TENANT_ID or settings_store.get("TENANT_ID")
                               or "").strip().lower()
                _hdr_tenant = tenant_kopf.lesen(msg)
                if _own_tenant and _hdr_tenant and _hdr_tenant != _own_tenant:
                    log.warning("SMTP: rejected — CrossTenant-Id %r != eigener Tenant "
                                "(fremder Tenant über Connector?)", _hdr_tenant)
                    _audit("tenant_fremd", error="fremder Tenant")
                    return "554 5.7.1 Access denied: message not from this tenant"
                # Konnte NICHT geprüft werden → annehmen, aber sichtbar machen
                # (eine still ausfallende Schutzfunktion ist das Gefährliche).
                # Gezählt (stats tenant_ohne_kopf, Bezugsgröße tenant_geprueft):
                # Steht die Zahl nach einer Beobachtungszeit auf 0, empfiehlt die
                # Abnahme RELAY_TENANT_STRENG — dann wird solche Post abgewiesen.
                if not _own_tenant:
                    log.warning("SMTP: Herkunftsprüfung übersprungen — TENANT_ID nicht "
                                "gesetzt; Post von %s ohne CrossTenant-Prüfung angenommen", peer_ip)
                elif not _hdr_tenant:
                    if settings_store.get("RELAY_TENANT_STRENG") is True:
                        log.warning("SMTP: rejected — keine CrossTenant-Id im Kopf (Post von %s, "
                                    "strenge Herkunftsprüfung)", peer_ip)
                        _audit("tenant_fremd", error="keine Tenant-Kennung")
                        return "554 5.7.1 Access denied: message carries no tenant identifier"
                    stats.increment("tenant_ohne_kopf")
                    log.warning("SMTP: keine CrossTenant-Id im Kopf — Post von %s angenommen", peer_ip)
                else:
                    stats.increment("tenant_geprueft")

            # ── Regelprobe (regel_probe.py): Hat die Transportregel diese Mail
            # hergeschickt, greift sie für das Postfach — die Probe ist damit
            # erledigt und wird verworfen (250, keine Zustellung). Steht nach
            # dem Tenant-Gate (nur eigene Post) und VOR jedem Weg, der zustellt
            # (Harvest, ACME, Auto-Submitted, Kalender, S/MIME, Signatur) —
            # sonst ginge die Probe signiert in den Posteingang. Die Loop-
            # Erkennung braucht sie nicht: Die Probe trägt kein X-Sig-Applied.
            # Nur für Post vom Exchange-Weg; ein Relay-Gerät oder eine
            # Einlieferung über 587 kann keine Probe des Gateways sein.
            # ⚠️ Verworfen wird NUR bei einer offenen, vom Gateway ausgestellten
            # Kennung für genau dieses Postfach — sonst läuft die Mail normal
            # weiter (tests/test_regel_probe.py).
            if not aus_relay_netz and not _ident:
                import regel_probe
                _probe = regel_probe.erkennen(msg.get(regel_probe.KOPF, ""), _subject,
                                              sender, recipients)
                if _probe:
                    log.info("Regelprobe %s für %s: am Gateway angekommen nach %.1f s — "
                             "verworfen (Transportregel greift)", _probe["probe_id"],
                             _probe["adresse"], _probe["laufzeit_s"])
                    # Keine Zeile im Mail-Protokoll: Die Probe steht dort schon beim Senden (regel_probe._durchlauf),
                    # und ihr Betreff trägt die Kennung samt Geheimnis.
                    bilanz.eintragen(recipients, bilanz.VERWORFEN, "Regelprobe")
                    return "250 OK"

            # ── Harvest-only mode (BCC to harvest address) ────────────────────
            harvest_rcpt = (settings_store.get("SMIME_HARVEST_RCPT") or "").lower().strip()
            if harvest_rcpt and any(r.lower() == harvest_rcpt for r in recipients):
                import smime_harvest
                result = smime_harvest.extract_and_store(msg, raw=raw)
                log.info("S/MIME harvest-only: sender=%s cert=%s", sender, result)
                bilanz.eintragen(recipients, bilanz.VERWORFEN, "Zertifikatsernte (nur Sammeladresse)")
                return "250 OK"

            # ── ACME RFC 8823 challenge email interception ────────────────────
            # Must run before auto-submitted passthrough because CASTLE sends
            # challenge emails with Auto-Submitted: auto-generated.
            decoded_subject = _decode_subject(msg.get("Subject", ""))
            if decoded_subject.startswith("ACME: "):
                token_part1 = decoded_subject[6:].strip()
                import acme_state as _acme_state
                for rcpt in recipients:
                    pending = _acme_state.get_pending_order_for_challenge(rcpt.lower())
                    if pending:
                        log.info(
                            "ACME challenge email intercepted for %s (token-part1: %.8s…)",
                            rcpt.lower(), token_part1,
                        )
                        # Store the CA's From: address for the reply
                        ca_from = msg.get("From", "")
                        if "<" in ca_from:
                            ca_from = ca_from.split("<", 1)[1].rstrip(">").strip()
                        pending = {**pending, "from_address": ca_from or pending.get("from_address", "")}
                        _task = arbeiter_pool.hintergrund(
                            _acme_state.handle_challenge_email(pending, token_part1)
                        )
                        _acme_state._register_task(rcpt.lower(), _task)
                        bilanz.eintragen(recipients, bilanz.VERWORFEN,
                                         "ACME-Challenge, vom Gateway beantwortet")
                        return "250 OK"

            # ── Debug-Aufzeichnung (Admin-Schalter, ab Werk aus): nur bei laufender Aufzeichnung und nur,
            # wenn der Filter passt — nie allein wegen eines Betreffs oder Kopfs des Absenders. Steht hinter
            # Quell-IP-Prüfung und Tenant-Gate. Das Ergebnis nach dem Gateway hängt reinject.send an.
            import mime_observatory as _obs
            _obs.aufzeichnen(raw, sender, recipients, decoded_subject, msg,
                             "relay" if _relay_quelle else "exchange")

            # ── ACME challenge reply passthrough ──────────────────────────────
            # Exchange Online strips Auto-Submitted when routing through a
            # connector, so we can't rely on that header for replies sent via
            # Graph API sendMail.  Detect by subject prefix instead.
            # Guard: if X-Sig-Applied is already set, Exchange routed the
            # re-injected mail back through the connector — let loop detection
            # below handle it instead of creating a rapid re-inject loop.
            if decoded_subject.startswith("Re: ACME: ") and not loop_detector.is_signed(msg):
                log.info("ACME challenge reply passthrough (Re: ACME subject): from=%s to=%s",
                         sender, recipients)
                # Reconstruct a clean MIME instead of forwarding the Exchange-modified
                # message: Exchange adds disclaimer/thread-history with bare LF (\n),
                # which castle.cloud's MX (and our own SMTP) reject as bare linefeeds
                # (550 5.6.11 SMTPSEND.BareLinefeedsAreIllegal).
                clean = _rebuild_acme_reply(msg)
                if clean is not None:
                    import mime_policy
                    raw_out = clean.as_bytes(policy=mime_policy.SMTP_REINJECT)
                    log.info("ACME passthrough: rebuilt clean MIME (%d bytes)", len(raw_out))
                else:
                    # Fallback: at least normalise CRLF in whatever Exchange sent
                    raw_out = raw.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
                    log.warning("ACME passthrough: rebuild failed, forwarding CRLF-normalised Exchange copy")
                raw_out = loop_detector.mark_as_signed_bytes(raw_out)
                reinject.send(sender, recipients, raw_out)
                return "250 OK"

            # ── Auto-generated mail passthrough (Bookings, OOO, calendar replies) ──
            # RFC 3834: Auto-Submitted != "no" means auto-generated — skip all
            # processing (signature injection, S/MIME) and forward unchanged.
            auto_submitted = (msg.get("Auto-Submitted") or "").lower().strip()
            if auto_submitted and auto_submitted != "no":
                # Antworten (auto-replied, etwa Abwesenheit) übernehmen den Betreff einer fremden Mail; ein „#enc“ darin ist kein Wunsch.
                if (auto_submitted.strip().lower().startswith("auto-generated")
                        and _durchreichen_unerlaubt(msg, sender, recipients, _von_aussen)):
                    _durchreichen_melden(sender, recipients, "Automatisch erzeugte Mails (Kopfzeile „Auto-Submitted“)",
                                         "Stell das Programm so ein, dass es diese Kopfzeile nicht setzt, oder sende ohne Verschlüsselung.")
                    _audit("smime_encrypt_fehler", error="automatisch erzeugt, Verschlüsselung nicht möglich")
                    return "250 OK"
                log.info("Auto-generated mail (Auto-Submitted: %s) from=%s — forwarding as-is",
                         auto_submitted, sender)
                reinject.send(sender, recipients, loop_detector.mark_as_signed_bytes(raw))
                _audit("auto_submitted", error=f"als automatisch erzeugt gekennzeichnet ({auto_submitted[:60]})")
                return "250 OK"

            # ── Eigene Adresse, von außen, Echtheitsprüfung durchgefallen: anhalten ─
            # Weder zustellen (der Empfänger hielte sie für Post eines Kollegen) noch verwerfen: Ein Dienst, der für
            # die eigene Domäne sendet, ohne eingerichtet zu sein, sieht genauso aus. Der Admin entscheidet.
            if _von_aussen and _echt_lage == absender_echt.UNBESTAETIGT and not absender_echt.freigegeben.get():
                log.warning("Absender nicht bestätigt: %s kam von außen und fiel durch die Echtheitsprüfung — "
                            "zurückgehalten (to=%s)", sender, recipients)
                stats.increment("absender_unbestaetigt")
                held_mails.hold(sender, recipients, raw, reason=absender_echt.GRUND)
                _audit("absender_unbestaetigt", error="eigene Absenderadresse von außen, Echtheitsprüfung durchgefallen")
                return "250 OK"

            # ── Calendar item passthrough (Termine, Einladungen, iCalendar) ────
            # Besprechungsanfragen, Absagen und Updates werden unverändert weitergeleitet — keine Signatur, kein
            # S/MIME. Eine Mail mit angehängter Kalenderdatei ist keine Einladung und läuft normal weiter.
            if client_smime.hat_einladung(msg):
                if _durchreichen_unerlaubt(msg, sender, recipients, _von_aussen):
                    _durchreichen_melden(sender, recipients, "Termine und Einladungen",
                                         "Sende den Termin ohne Verschlüsselung und schreib Vertrauliches in eine eigene Mail.")
                    _audit("smime_encrypt_fehler", error="Termin oder Einladung, Verschlüsselung nicht möglich")
                    return "250 OK"
                log.info("Calendar item (text/calendar) from=%s — forwarding as-is", sender)
                reinject.send(sender, recipients, loop_detector.mark_as_signed_bytes(raw))
                _audit("calendar", error="Termin oder Einladung, bleibt unverändert")
                return "250 OK"

            # ── S/MIME des Absenders bei INTERNEN Absendern: unangetastet ─────
            # Verschlüsselt oder signiert ein interner Absender selbst (Outlook mit eigenem Zertifikat), ist
            # das Post des Postfachs nach außen oder an Kollegen — kein Eingang von außen. Nicht entschlüsseln
            # (die Verschlüsselung des Absenders gilt auch gegenüber dem Gateway), keine Signatur abnehmen.
            # Unbekannte Postfachliste (leerer Zwischenspeicher): alter Weg.
            if not loop_detector.is_signed(msg):
                import intern as _intern_client
                _oben = client_smime.oberste_ebene(msg)
                if _oben and _intern_client.ist_intern(sender) and not _von_aussen:
                    if _client_wunsch_unerfuellbar(msg, sender, recipients, _oben):
                        _client_wunsch_melden(sender, recipients, msg)
                        _audit("smime_encrypt_fehler", error=_CLIENT_SIGNIERT_FEHLER)
                        return "250 OK"
                    log.info("S/MIME des Absenders %s (%s) — unverändert weitergegeben", sender, _oben)
                    reinject.send(sender, recipients, loop_detector.mark_as_signed_bytes(raw))
                    _audit("durchgereicht", error=_oben)
                    return "250 OK"

            # ── Inbound S/MIME decryption (enveloped-data) ────────────────────
            # Must run before MAILBOX_CONFIG so that external senders (not in
            # the config) can still have encrypted mail decrypted for internal
            # recipients who have a private key.
            # Accept both the standard type and the legacy x- variant (openssl,
            # older Outlook versions).
            ct = ct.replace("application/x-pkcs7-mime", "application/pkcs7-mime")
            smime_type = (msg.get_param("smime-type") or "").lower()
            if ct == "application/pkcs7-mime" and smime_type == "enveloped-data":
                import smime_store as _ss
                import smime_decrypt
                import keyvault as _kv_mod
                _kv_ready = _kv_mod.is_configured()
                # Kandidat ist ein Empfänger, für den das Gateway ein Zertifikat führt (der Schlüssel liegt
                # lokal oder im Key Vault). „Key Vault bereit“ allein macht jeden Empfänger zum Kandidaten und
                # ließe einen erwarteten Fall (Empfänger ohne Gateway-Schlüssel) als Fehler laufen.
                decrypt_rcpt = next(
                    (r for r in recipients
                     if _ss.get_signing_paths(r.lower(), allow_backup=True)
                     or (_kv_ready and _ss.entschluessel_zertifikate(r))),
                    None,
                )
                if decrypt_rcpt:
                    decrypted = await smime_decrypt.decrypt(raw, decrypt_rcpt.lower())
                    if decrypted:
                        inner_msg = email.message_from_bytes(decrypted)
                        outer_subject = _decode_subject(msg.get("Subject", ""))
                        huelle.abnehmen(inner_msg, msg)
                        signer_name: str | None = None
                        unbestaetigt = False

                        # Encrypted mail may also be signed inside (sign-then-encrypt).
                        # Handle two S/MIME signing formats:
                        #   multipart/signed          — detached signature (RFC 3851 standard)
                        #   pkcs7-mime; signed-data   — one-step signing (used by Hotmail/OL)
                        inner_ct = inner_msg.get_content_type().lower().replace(
                            "application/x-pkcs7-mime", "application/pkcs7-mime")
                        inner_smime = (inner_msg.get_param("smime-type") or "").lower()
                        # „S/MIME-Signaturen eingehender Mails entfernen“ gilt auch für
                        # die innere Signatur entschlüsselter Post — ausgeschaltet bleibt
                        # sie stehen, und Outlook prüft sie selbst.
                        abnehmen = settings_store.get("SMIME_STRIP_INBOUND") is not False
                        if abnehmen and inner_ct == "multipart/signed":
                            inner_proto = (inner_msg.get_param("protocol") or "").lower()
                            if "pkcs7" in inner_proto:
                                import smime_harvest
                                stripped, signer_name, _grund = smime_harvest.strip_and_harvest(
                                    inner_msg, smime_harvest.kopf_adressen(msg) or [sender],
                                    raw=decrypted)
                                if not stripped:
                                    stripped = _unbestaetigt_entfernen(inner_msg, sender, _grund)
                                    unbestaetigt = bool(stripped)
                                if stripped:
                                    body_msg = email.message_from_bytes(stripped)
                                    huelle.abnehmen(body_msg, msg)
                                    inner_msg = body_msg
                        elif (abnehmen and inner_ct == "application/pkcs7-mime"
                              and inner_smime == "signed-data"):
                            import smime_harvest
                            stripped, signer_name, _grund = smime_harvest.strip_signed_data(
                                decrypted, smime_harvest.kopf_adressen(msg) or [sender])
                            if stripped:
                                body_msg = email.message_from_bytes(stripped)
                                huelle.abnehmen(body_msg, msg)
                                inner_msg = body_msg
                            else:
                                log.warning("signed-data nicht entfernt für %s (%s) — "
                                            "signiert zugestellt", sender, _grund)

                        tag = _build_subject_tag(enc=True, signer_name=signer_name,
                                                 unbestaetigt=unbestaetigt)
                        _apply_subject_tag(inner_msg, tag, outer_subject)
                        loop_detector.mark_as_signed(inner_msg)
                        reinject.send(sender, recipients, _smtp_bytes(inner_msg),
                                      force_mime=True)
                        stats.increment("processed")
                        stats.increment("smime_decrypted")
                        _audit("smime_decrypted")
                        log.info("S/MIME decrypted%s for %s",
                                 "+stripped" if signer_name else "", decrypt_rcpt)
                        return "250 OK"
                    if smime_decrypt.empfaenger_passt(raw, decrypt_rcpt.lower()) is False:
                        # Erwartbar: an ein Zertifikat verschlüsselt, das das Gateway nicht führt.
                        log.warning("S/MIME für %s an fremdes Zertifikat verschlüsselt — unverändert zugestellt",
                                    decrypt_rcpt)
                        _audit("durchgereicht", error="an fremdes Zertifikat verschlüsselt, "
                                                      "kein passender Schlüssel im Gateway")
                    else:
                        log.error("S/MIME decrypt failed for %s — forwarding encrypted", decrypt_rcpt)
                        stats.increment("smime_decrypt_fehler")
                        _audit("smime_decrypt_fehler",
                               error="Entschlüsselung fehlgeschlagen, verschlüsselt zugestellt")
                else:
                    log.warning("Encrypted inbound — no private key for %s, forwarding as-is",
                                recipients)
                    _audit("durchgereicht",
                           error="Verschlüsselt, kein Schlüssel für den Empfänger im Gateway")
                loop_detector.mark_as_signed(msg)
                reinject.send(sender, recipients, _smtp_bytes(msg))
                return "250 OK"

            # ── Inbound signed mail: strip + harvest (full-process mode) ──────
            # Also runs before MAILBOX_CONFIG so cert harvesting and signature
            # stripping work for all inbound senders, not just internal ones.
            if ct == "multipart/signed":
                protocol = (msg.get_param("protocol") or "").lower()
                if "pkcs7" in protocol:
                    parts = msg.get_payload()
                    inner_part = parts[0] if isinstance(parts, list) and parts else None

                    # Own signed mail returned via external forwarding (an
                    # external mailbox forwarding automatically): outer wrapper has X-Sig-Applied set by our
                    # signer. Strip the S/MIME and re-deliver to the actual SMTP
                    # recipients; the inner body's To: header still points at the
                    # original external address and must not be used for routing.
                    if loop_detector.is_signed(msg):
                        import smime_harvest
                        stripped = smime_harvest.nur_entfernen(msg)
                        if stripped:
                            inner_msg = email.message_from_bytes(stripped)
                            huelle.abnehmen(inner_msg, msg)
                            if "To" in inner_msg:
                                del inner_msg["To"]
                            inner_msg["To"] = ", ".join(recipients)
                            loop_detector.mark_as_signed(inner_msg)
                            reinject.send(sender, recipients, _smtp_bytes(inner_msg))
                            log.info("S/MIME own-mail forwarded: stripped and "
                                     "re-delivered from=%s to=%s", sender, recipients)
                        else:
                            # Nie still verwerfen: unverändert (signiert) zustellen, Outlook
                            # prüft die Signatur selbst.
                            log.warning("S/MIME own-mail forwarded: strip failed — "
                                        "unverändert zugestellt from=%s", sender)
                            reinject.send(sender, recipients, raw)
                        return "250 OK"

                    if inner_part and loop_detector.is_signed(inner_part):
                        # Weder verwerfen noch zustellen: Ob das eine Schleife ist oder eine
                        # bereits zugestellte Kopie, lässt sich der Mail nicht ansehen. Zurückhalten
                        # stoppt die Schleife, verliert nichts, der Admin gibt frei oder löscht.
                        log.error("Schleife vermutet: innere Hülle trägt unsere Signatur (from=%s) — "
                                  "Mail zurückgehalten", sender)
                        stats.increment("schleife_vermutet")
                        _enc_gesperrt = _verschluesselung_im_inhalt(msg)
                        held_mails.hold(sender, recipients, raw, reason="schleife_vermutet",
                                        verschluesselung_verlangt=_enc_gesperrt)
                        _audit("schleife_vermutet",
                               error="eigene innere Signatur" + ("; Verschlüsselung verlangt — "
                                                                  "Freigabe gesperrt, nur Löschen" if _enc_gesperrt else ""))
                        return "250 OK"

                    # Eigener Absender, den die Prüfung „intern“ oben nicht erfasst (etwa Hybrid-Nutzer), mit
                    # Verschlüsselungswunsch: Die Hülle würde hier abgenommen und die Mail unverschlüsselt und
                    # ohne Signatur zugestellt — stattdessen Meldung (gleiche Entscheidung wie beim Durchreichen).
                    if (not loop_detector.is_signed(msg) and not _von_aussen
                            and _client_wunsch_unerfuellbar(msg, sender, recipients, client_smime.SIGNIERT)):
                        _client_wunsch_melden(sender, recipients, msg)
                        _audit("smime_encrypt_fehler", error=_CLIENT_SIGNIERT_FEHLER)
                        return "250 OK"

                    if inner_part and not loop_detector.is_signed(inner_part):
                        if settings_store.get("SMIME_STRIP_INBOUND") is not False:
                            import smime_harvest
                            outer_subject = _decode_subject(msg.get("Subject", ""))
                            stripped, signer_name, _grund = smime_harvest.strip_and_harvest(
                                msg, smime_harvest.kopf_adressen(msg) or [sender], raw=raw)
                            unbestaetigt = False
                            if not stripped:
                                stripped = _unbestaetigt_entfernen(msg, sender, _grund)
                                unbestaetigt = bool(stripped)
                            if stripped:
                                inner_msg = email.message_from_bytes(stripped)
                                huelle.abnehmen(inner_msg, msg)
                                tag = _build_subject_tag(enc=False, signer_name=signer_name,
                                                         unbestaetigt=unbestaetigt)
                                _apply_subject_tag(inner_msg, tag, outer_subject)
                                loop_detector.mark_as_signed(inner_msg)
                                reinject.send(sender, recipients, _smtp_bytes(inner_msg))
                                stats.increment("processed")
                                stats.increment("smime_signiert_empfangen")
                                _audit("smime_signiert_empfangen", error=(
                                    f"Signatur nicht bestätigt ({_grund}), Hülle entfernt, "
                                    "Warnvermerk im Betreff" if unbestaetigt else None))
                                log.info("S/MIME inbound signed stripped from=%s signer=%s%s",
                                         sender, signer_name,
                                         " (nicht bestätigt, Warnvermerk)" if unbestaetigt else "")
                                return "250 OK"
                            # Hülle ließ sich nicht abnehmen (kein lesbarer Inhalt) —
                            # dann signiert weiter, Outlook urteilt selbst.
                            log.warning("S/MIME-Signatur von %s nicht bestätigt (%s) — "
                                        "signiert zugestellt", sender, _grund)
                            _fehler = f"Signatur nicht bestätigt ({_grund}), signiert zugestellt"
                        else:
                            log.debug("S/MIME inbound signed pass-through (strip disabled) from=%s", sender)
                            _fehler = None
                        loop_detector.mark_as_signed(msg)
                        reinject.send(sender, recipients, _smtp_bytes(msg))
                        # Auch ohne Entfernen ist es eine signiert empfangene Mail:
                        # Zähler und Protokoll zeigen jede, nicht nur die bearbeiteten.
                        # „Verarbeitet“ = jede Mail, die das Gateway bearbeitet ODER
                        # geprüft hat (mail_audit.AKTIONSGRUPPEN) — mit und ohne
                        # abgenommene Hülle.
                        stats.increment("processed")
                        stats.increment("smime_signiert_empfangen")
                        _audit("smime_signiert_empfangen", error=_fehler)
                        return "250 OK"

            # ── Active mailbox filter ──────────────────────────────────────────
            # Empty MAILBOX_CONFIG → nothing is processed (pass-through for all).
            # With entries: only senders with sig=true or smime=true are processed.
            # Inbound S/MIME (above) already ran regardless of this filter.
            import mailbox_match
            # „Nur Notbetrieb“: keine Signatur, kein S/MIME, auch nicht für alte Einträge — wie leere Konfiguration.
            _mailbox_cfg: dict = ({} if settings_store.nur_notbetrieb()
                                  else settings_store.get("MAILBOX_CONFIG") or {})
            _sender_cfg: dict = mailbox_match.match_sender(_mailbox_cfg, sender)
            # ── Senden im Auftrag von (geteiltes Postfach) ────────────────────
            # Exchange setzt dann den Umschlag-Absender auf die PERSON, From auf
            # das geteilte Postfach und Sender auf die Person. Signatur und
            # S/MIME gehören zum geteilten Postfach (Absenderadresse und
            # Signatur stimmen überein) — `_sig_absender`. Die Person bleibt als
            # `_bearbeiter` für die Vorlage ({{ bearbeiter.* }}). Umschlag,
            # Rückweg, Regeln und Protokoll bleiben beim echten Absender.
            # „Senden als“ braucht das nicht: Dort ist der Umschlag schon das
            # geteilte Postfach.
            _sig_absender = sender
            _bearbeiter = ""
            _von_kopf = email.utils.parseaddr(msg.get("From", ""))[1].strip().lower()
            _sender_kopf = email.utils.parseaddr(msg.get("Sender", ""))[1].strip().lower()
            if (_von_kopf and _sender_kopf and _von_kopf != _sender_kopf
                    and _sender_kopf == (sender or "").strip().lower()
                    and not mailbox_match.selbes_postfach(_mailbox_cfg, _von_kopf, _sender_kopf)):
                _von_cfg = mailbox_match.match_sender(_mailbox_cfg, _von_kopf)
                if _von_cfg.get("sig") or _von_cfg.get("smime"):
                    _sig_absender, _bearbeiter, _sender_cfg = _von_kopf, sender, _von_cfg
                    log.info("Im Auftrag von: %s schreibt für %s — Signatur und S/MIME von %s",
                             sender, _von_kopf, _von_kopf)
            # „Senden als“ aus dem Notbetrieb-Webmail: Die Person kennt nur das
            # Webmail (kein Sender-Kopf). Nur im Prozess gesetzt, nie aus der Mail.
            if not _bearbeiter and getattr(session, "notbetrieb_intern", False):
                import notbetrieb as _nb_wb
                _wb = (_nb_wb.webmail_bearbeiter.get() or "").strip().lower()
                if _wb and not mailbox_match.selbes_postfach(_mailbox_cfg, _wb, _sig_absender):
                    _bearbeiter = _wb
                    log.info("Senden als (Webmail): %s schreibt als %s — Bearbeiter %s",
                             _wb, _sig_absender, _wb)
            if not _mailbox_cfg or not (_sender_cfg.get("sig") or _sender_cfg.get("smime")):
                # INFO, nicht DEBUG: Sonst steht im Protokoll nur „re-inject OK“,
                # und niemand sieht, warum die Mail ohne Signatur ankam.
                # Ausdrücklicher Verschlüsselungswunsch (Betreff-Kürzel oder Knopf) eines eigenen Absenders:
                # nie im Klartext hinaus, sondern Unzustellbarkeitsmeldung. Nicht bei Post, die schon vom
                # Gateway bearbeitet wurde, und nicht bei fremden Absendern (eingehende Post: kein
                # Backscatter, nichts anhalten).
                _enc_kuerzel = (settings_store.get("ENC_TRIGGER") or "#enc").lower()
                _betreff_roh = _decode_subject(msg.get("Subject", ""))
                _wunsch_enc = (_enc_kuerzel in _betreff_roh.lower()
                               or smime_kopf.wunsch(msg.get(smime_kopf.KOPF), False, False)[0]
                               or _portal_rueckantwort(msg, recipients))
                if (_wunsch_enc and not loop_detector.is_signed(msg)
                        and _ist_eigener_absender(sender)):
                    _send_ndr(sender, recipients, override_body=_VERSCHLUESSELN_AUS, unverschluesselt=True)
                    log.warning("Verschlüsselung von %s verlangt, Absender im Gateway nicht aktiviert "
                                "(S/MIME nicht freigegeben) — nicht gesendet, Meldung an den Absender", sender)
                    stats.increment("smime_encrypt_fehler")
                    bilanz.eintragen(recipients, bilanz.ABGEWIESEN, "S/MIME nicht freigegeben, Meldung an den Absender")
                    _audit("smime_encrypt_fehler", error="S/MIME für den Absender nicht freigegeben")
                    return "250 OK"
                log.info("Keine Signatur: Absender %s ist im Gateway nicht aktiviert "
                         "(Postfächer → Signatur/S/MIME) — unverändert weitergeleitet", sender)
                # mark_as_signed_bytes ist PFLICHT wie auf jedem anderen Rückweg:
                # Diese durchgeleitete Fremd-Post geht zurück in den Exchange-
                # Transport. Wird sie von einer Regel wieder zum Gateway geroutet
                # (die Loop-Ausnahme greift nur bei gesetztem X-Sig-Applied), läuft
                # sie sonst endlos im Kreis bis „hop count exceeded" — etwa bei
                # eingehenden Newslettern an ein nicht-konfiguriertes Postfach.
                reinject.send(sender, recipients, loop_detector.mark_as_signed_bytes(raw))
                # ⚠️ Ein Relay-Gerät (Drucker, App) hat als Absender praktisch NIE ein
                # konfiguriertes Signatur-Postfach — seine Post läuft also GENAU
                # hier durch. Ohne diesen Audit-Eintrag füllte die Einlieferung
                # nur relay_stats (→ Statistik) und erschiene nirgends im
                # Mail-Protokoll. relay_ip/relay_id sind
                # in _relay_quelle/_relay_id bereits gesetzt, sobald es Relay-Post
                # ist — die relay-fokussierte Ansicht findet die Zeile dann.
                _audit("durchgereicht", error=_ohne_bearbeitung_grund(
                    bool(_mailbox_cfg), _sender_cfg, _ist_eigener_absender(sender)))
                return "250 OK"

            # ── Loop detection ────────────────────────────────────────────────
            if loop_detector.is_signed(msg):
                log.debug("Loop detected for mail from=%s, forwarding as-is", sender)
                reinject.send(sender, recipients, raw)
                return "250 OK"

            # ── Eigene Adresse von außen, ohne S/MIME: unverändert, nie Signatur ─
            if _von_aussen:
                log.info("Eigene Absenderadresse %s von außen — unverändert zugestellt, keine Signatur", sender)
                reinject.send(sender, recipients, loop_detector.mark_as_signed_bytes(raw))
                _audit("durchgereicht", error="eigene Absenderadresse von außen")
                return "250 OK"

            # ── Vom Absender verschlüsselt oder S/MIME-signiert: nicht anfassen ─
            # Vorlage, Signatur oder Neusignierung zerstörten dessen Signatur bzw. machten aus der Hülle eine
            # Anlage (Exchange liefert sie auch als TNEF mit Hülle im Anhang).
            _client_grund = client_smime.grund(msg)
            if _client_grund:
                if _client_wunsch_unerfuellbar(msg, sender, recipients, _client_grund):
                    _client_wunsch_melden(sender, recipients, msg)
                    _audit("smime_encrypt_fehler", error=_CLIENT_SIGNIERT_FEHLER)
                    return "250 OK"
                log.info("S/MIME des Absenders %s (%s) — unverändert weitergegeben", sender, _client_grund)
                reinject.send(sender, recipients, loop_detector.mark_as_signed_bytes(raw))
                _audit("durchgereicht", error=_client_grund)
                return "250 OK"

            # ── Internal-only mail: optionally skip signing entirely ───────────
            # The transport rule now routes ALL sender-DG mail through the
            # gateway unconditionally (a recipient-scoped condition here would
            # bifurcate mixed-recipient messages, and the internal fork would
            # bypass the gateway). That means purely-internal mail (every recipient a known
            # mailbox in this tenant) reaches us too now. Default: skip signing
            # for it, matching the old behaviour where a transport-rule
            # condition kept internal-only mail from ever reaching the gateway.
            # „Intern“ = Postfach des Tenants ODER eigene Domäne (intern.py, EINE
            # Definition mit dem Verfassen-Add-in). Ist eine interne Signatur
            # zugeordnet und das Gateway ihre Quelle, signiert das Gateway rein
            # interne Mail auch ohne SIGN_INTERNAL_ONLY_MAIL — mit dieser Vorlage.
            import intern as _intern
            import policies as _pol_frueh
            _alle_intern = _intern.alle_intern(recipients, sender)
            # Vorlagen-Auflösung (sig/min/intern/banner/disclaimer/oof) — EINE
            # Quelle für Hot-Path, Abwesenheit, Self-Service, Add-in und Vorschau
            # (policies.aufloesen: je Slot Postfach-Wahl, außer die greifende
            # Ebene — Gruppen-Regel oder Standardrichtlinie — schreibt fest).
            # Einmal berechnet, hier und unten benutzt.
            _vorlagen = _pol_frueh.aufloesen(_sig_absender, _mailbox_cfg, _sender_cfg)
            _gw_signiert_intern = _pol_frueh.gateway_signiert_intern(_vorlagen)
            _intern_nur_verschluesseln = False
            if not _gw_signiert_intern:
                import exo_mailboxes
                _known = exo_mailboxes.known_addresses()
                if _alle_intern:
                    # Exception: a bifurcated fork of a MIXED mail has an
                    # all-internal ENVELOPE but external recipients in its
                    # To/Cc HEADERS. In send_to_all mode that fork must be
                    # SIGNED and sent-to-all (reinject handles it), not skipped
                    # unsigned — otherwise the externals would receive the
                    # unsigned copy. Only a TRULY internal-only mail (no
                    # external in the headers) is skipped here.
                    import reinject as _rj
                    _fork_mode = (settings_store.get("GRAPH_MIXED_FORK_MODE") or "send_to_all").strip().lower()
                    _rmode = settings_store.reinject_mode()
                    _hdr_rcpts = _rj._header_recipients(raw)
                    _hdr_all_internal = (not _hdr_rcpts) or _intern.alle_intern(_hdr_rcpts, sender)
                    # A mixed fork is OUTBOUND from a tenant mailbox; an inbound
                    # external sender must never be treated as one (see the
                    # _sender_internal guard in reinject.send — otherwise duplicates).
                    _sender_internal = (sender or "").strip().lower() in _known
                    _is_mixed_fork = (_rmode in ("graph", "graph_plus")
                                       and _fork_mode == "send_to_all"
                                       and _sender_internal
                                       and not _hdr_all_internal)
                    # Verlangte Verschlüsselung geht vor: nur die Signatur entfällt, wie es für interne Post eingestellt ist.
                    _intern_nur_verschluesseln = (not _is_mixed_fork
                                                  and _verschluesselung_verlangt(msg, sender, recipients))
                    if _intern_nur_verschluesseln:
                        log.info("Interne Post von %s mit Verschlüsselungswunsch: wird verschlüsselt, ohne Textsignatur (Name, Telefon)", sender)
                    elif not _is_mixed_fork:
                        log.info("Keine Signatur: rein interne Post von %s an %s — "
                                 "„Rein interne Mails auch signieren“ ist aus "
                                 "(Einstellungen → Signatur); unverändert weitergeleitet",
                                 sender, ", ".join(recipients))
                        # mark_as_signed_bytes is MANDATORY here: the forwarded copy
                        # re-enters Exchange transport (esp. via the 587 path), and
                        # without X-Sig-Applied the FromMemberOf rule routes it right
                        # back to us — infinite loop.
                        reinject.send(sender, recipients,
                                      loop_detector.mark_as_signed_bytes(raw))
                        _audit("internal_only_skip", error="alle Empfänger intern, interne Mails bekommen keine Signatur")
                        return "250 OK"
                    log.debug("Bifurcated internal fork of a mixed mail (send_to_all) — "
                              "signing + send-to-all instead of skipping: %s", recipients)

            # ── Early #enc# cert check ────────────────────────────────────────
            subject = _decode_subject(msg.get("Subject", ""))
            # Vermerke des Gateways aus Antworten und Weiterleitungen nehmen („AW: [verschlüsselt] Vertrag“): Sie
            # beschreiben die empfangene Mail, nicht die ausgehende, und lösen nichts aus (Schalter wie beim Eingang).
            if settings_store.get("STRIP_SUBJECT_TAGS") is not False:
                _ohne_vermerk = _strip_subject_tags(subject)
                if _ohne_vermerk and _ohne_vermerk != subject.strip():
                    subject = _ohne_vermerk
                    _betreff_setzen(msg, subject)
                    log.info("Betreff-Vermerk des Gateways aus der ausgehenden Mail von %s entfernt", sender)
            enc_trigger = (settings_store.get("ENC_TRIGGER") or "#enc").lower()
            wants_encryption = enc_trigger in subject.lower()
            # Ausdrücklich verlangt (Betreff-Trigger, Knopf oder Verschlüsselungsregel).
            # Nur Ausdrückliches endet, wenn S/MIME für den Absender aus ist, in einer
            # Unzustellbarkeitsmeldung.
            # Der Vermerk „[verschlüsselt]“ im Betreff ist nur Anzeige und löst nichts aus: Bei
            # Antworten schaltet das Add-in „Verschlüsseln“ sichtbar vor (Kopf unten).
            _enc_ausdruecklich = wants_encryption
            _enc_standard = False        # Verschlüsselung nur aus der Standardwahl des Nutzers (S/MIME-Optionen)

            # ── Wahl der Knöpfe im Add-in „Senden & S/MIME“ (Kopf X-Exo-Smime) ──
            # Der Kopf geht nie hinaus; der Betreff-Auslöser hat Vorrang.
            _kopf_wert = msg.get(smime_kopf.KOPF)
            if smime_kopf.KOPF in msg:
                # Das bloße Eintreffen samt Wert festhalten (auch „signieren“, das sonst keine Spur
                # hinterlässt) — so ist nachvollziehbar, ob ein Client den Kopf überhaupt setzt.
                log.info("%s empfangen: %s von %s, Client: %s", smime_kopf.KOPF,
                         smime_kopf.anzeigewert(_kopf_wert), sender,
                         smime_kopf.anzeigewert(msg.get("X-Mailer") or msg.get("User-Agent")) or "unbekannt")
                del msg[smime_kopf.KOPF]
            _kopf_enc, _kopf_nodigsig = smime_kopf.wunsch(
                _kopf_wert,
                enc_trigger in subject.lower(),
                bool((settings_store.get("NODIGSIG_TRIGGER") or "#nodigsig").lower() in subject.lower()))
            if _kopf_enc and not wants_encryption:
                wants_encryption = True
                _enc_ausdruecklich = True
                log.info("Knopf „Verschlüsseln“ (%s) für %s", smime_kopf.KOPF, sender)
            # Antwort auf die Antwort aus dem Portal, an deren Verfasser: immer geschützt, auch ohne Add-in und gegen eine
            # andere Wahl dort. Erkannt an der Message-ID, nie am Betreff (portal_bezug).
            if not wants_encryption:
                if _portal_rueckantwort(msg, recipients):
                    wants_encryption = True
                    _enc_ausdruecklich = True
                    stats.increment("portal_rueckantwort_geschuetzt")
                    log.info("Antwort von %s auf eine Portal-Antwort: wird verschlüsselt", sender)

            # ── Signatur-/Signier-Trigger im Betreff ──────────────────────────
            #   #nosig    → HTML-Auto-Signatur für diese Mail unterdrücken
            #   #nodigsig → S/MIME- (digitale) Signatur für diese Mail unterdrücken
            # Beide Schlüsselwörter werden aus dem zugestellten Betreff entfernt
            # (analog zum #enc-Trigger), damit der Empfänger sie nicht sieht.
            _nosig_kw = (settings_store.get("NOSIG_TRIGGER") or "#nosig").lower()
            _nodigsig_kw = (settings_store.get("NODIGSIG_TRIGGER") or "#nodigsig").lower()
            suppress_html_sig = _intern_nur_verschluesseln or bool(_nosig_kw and _nosig_kw in subject.lower())
            suppress_smime_sig = bool(_nodigsig_kw and _nodigsig_kw in subject.lower())
            if _kopf_nodigsig:
                suppress_smime_sig = True
                log.info("Knopf „keine S/MIME-Signatur“ (%s) für %s", smime_kopf.KOPF, sender)
            # Standardwahl „alle Mails verschlüsseln“ (nur mit Gateway-Portal, wirksam() prüft es): gilt, solange
            # kein ausdrücklicher Wunsch vorliegt (Knopf „Signieren“/„keine“, Betreff-Trigger). Rein interne Mails
            # bleiben normal. Ist S/MIME für den Absender nicht freigegeben, endet die Mail wie bei #enc, Knopf
            # oder Regel in einer Unzustellbarkeitsmeldung — nie im Klartext.
            if (not wants_encryption and not suppress_smime_sig and smime_optionen.aktiv()
                    and str(_kopf_wert or "").strip().lower() not in ("signieren", "keine")
                    and smime_optionen.wirksam(sender)["verschluesseln"]):
                import intern as _intern_std
                _std_adressen = [a for _n, a in email.utils.getaddresses(
                    (msg.get_all("To") or []) + (msg.get_all("Cc") or [])) if a]
                if not (recipients and _intern_std.alle_intern(list(recipients) + _std_adressen, sender)):
                    wants_encryption = True
                    _enc_ausdruecklich = True
                    _enc_standard = True
                    log.info("S/MIME-Optionen: Standard „verschlüsseln“ für %s", sender)
            # Standardwahl des Nutzers (S/MIME-Optionen): „nicht signieren“, solange kein
            # ausdrücklicher Wunsch (Knopf, Betreff) vorliegt. Betreff-Trigger #enc bleibt unberührt.
            if (not suppress_smime_sig and not wants_encryption and smime_optionen.aktiv()
                    and smime_optionen.kopf_wirkung(
                        _kopf_wert, smime_optionen.wirksam(sender)["signieren"])):
                suppress_smime_sig = True
                log.info("S/MIME-Optionen: Standard „nicht signieren“ für %s", sender)
            # #nogw im Betreff (Admin-Schalter NOGW_ERLAUBT, ab Werk an): nur für diese Mail, nur als
            # ganzes Wort, Schreibweise egal. Das Kürzel wird aus dem Betreff entfernt; was dann mit
            # der Mail geschieht, entscheidet der Block „#nogw: unberührt durchreichen“ weiter unten (nach der Verschlüsselungsprüfung).
            _nogw = (settings_store.get("NOGW_ERLAUBT") is not False
                     and nogw.im_betreff(subject))
            _addin_sig_gesetzt = sig_thread.addin_signatur_gesetzt(msg)
            _addin_vorlage = sig_thread.addin_vorlage(msg)
            for _k in (sig_thread.VORLAGE_KOPF, sig_thread.HAND_KOPF):   # nur für die Add-ins, gehen nicht hinaus
                while _k in msg:
                    del msg[_k]
            if suppress_html_sig or suppress_smime_sig or _nogw:
                cleaned = nogw.entfernen(subject) if _nogw else subject
                for _kw in sorted({_nodigsig_kw, _nosig_kw} - {""},
                                  key=len, reverse=True):   # längeren Token zuerst entfernen
                    if _kw:
                        cleaned = re.sub(r"\s*" + re.escape(_kw) + r"\s*", " ",
                                         cleaned, flags=re.IGNORECASE)
                cleaned = cleaned.strip()
                subject = cleaned
                _betreff_setzen(msg, cleaned)
                log.info("Betreff-Trigger für %s: HTML-Sig unterdrücken=%s, S/MIME unterdrücken=%s, "
                         "nogw=%s", sender, suppress_html_sig, suppress_smime_sig, _nogw)

            # ── Automatische S/MIME-Regeln (Absender/Empfänger) ──────────────
            # Priorität: Betreff-Trigger (#nodigsig) > Regel "nosign" >
            # Regel "sign" > globaler/Postfach-Default
            _rule_hits = _eval_smime_rules(sender, recipients)
            if _rule_hits["encrypt"]:
                _enc_ausdruecklich = True
            if _rule_hits["encrypt"] and not wants_encryption:
                wants_encryption = True
                log.info("S/MIME-Regel: automatische Verschlüsselung %s → %s",
                         sender, recipients)
            if _rule_hits["nosign"] and not suppress_smime_sig:
                suppress_smime_sig = True
                log.info("S/MIME-Regel: Signierung unterdrückt für %s", sender)

            # ── #enc an ausschließlich interne Empfänger (ENC_INTERN_NORMAL) ───
            # Eigene Postfächer haben meist kein Empfängerzertifikat; ohne den
            # Schalter ginge die Mail ins Portal bzw. würde abgewiesen. NUR wenn
            # Umschlag UND An/Cc ausschließlich intern sind: Bei gemischten
            # Empfängern erreichte eine Teilzustellung im Graph-Modus
            # (send_to_all) alle Kopf-Empfänger — auch externe, unverschlüsselt.
            # Ist „intern“ unbekannt (leerer Zwischenspeicher), liefert
            # alle_intern False → unverändert.
            if wants_encryption and settings_store.get("ENC_INTERN_NORMAL") is True:
                import intern as _intern_enc
                _kopf_adressen = [a for _n, a in email.utils.getaddresses(
                    (msg.get_all("To") or []) + (msg.get_all("Cc") or [])) if a]
                if recipients and _intern_enc.alle_intern(list(recipients) + _kopf_adressen, sender):
                    wants_encryption = False
                    subject = re.sub(r"\s*" + re.escape(enc_trigger) + r"#?\s*", " ",
                                     subject, flags=re.IGNORECASE).strip()
                    _betreff_setzen(msg, subject)
                    stats.increment("enc_intern_normal")
                    log.info("#enc an ausschließlich interne Empfänger %s — normal zugestellt "
                             "(ENC_INTERN_NORMAL)", recipients)

            log.debug("Outbound from=%s subject=%r enc_trigger=%r wants_encryption=%s",
                      sender, subject, enc_trigger, wants_encryption)
            if wants_encryption:
                import smime_store as _ss
                missing_early = [r for r in recipients
                                 if not _ss.verschluesselungs_cert_path(r)]
                if missing_early:
                    if settings_store.get("SECURE_PORTAL_ENABLED"):
                        pass  # handled in the late S/MIME block below
                    else:
                        _send_ndr(sender, missing_early)
                        log.warning("Encryption blocked: no cert for %s — NDR sent to %s",
                                    missing_early, sender)
                        # Bedienfall, kein Gateway-Fehler: nicht in „errors“ zählen,
                        # aber mit Protokollzeile, damit das Mailprotokoll ihn zeigt.
                        stats.increment("ohne_zertifikat")
                        bilanz.eintragen(recipients, bilanz.ABGEWIESEN, "ohne Zertifikat, Meldung an den Absender")
                        _audit("ohne_zertifikat", error=f"kein Zertifikat für {', '.join(missing_early)[:200]}")
                        return "250 OK"

            # ── #nogw: unberührt durchreichen ─────────────────────────────────
            # Ohne Verschlüsselungswunsch (Betreff-Trigger, Knopf, Regel, Standardwahl) geht die Mail
            # ohne Signatur, Banner, Disclaimer und ohne S/MIME-Signierung des Gateways weiter — nur
            # das Kürzel fehlt im Betreff. MIT Verschlüsselungswunsch gewinnt die Verschlüsselung (nie
            # Klartext aus Versehen): #nogw lässt dann nur Signatur, Banner und Disclaimer weg.
            if _nogw and not wants_encryption:
                # mark_as_signed_bytes ist Pflicht: Die Kopie betritt den Exchange-Transport erneut,
                # ohne X-Sig-Applied holte die FromMemberOf-Regel sie zurück ans Gateway (Schleife).
                reinject.send(sender, recipients,
                              loop_detector.mark_as_signed_bytes(_smtp_bytes(msg)))
                stats.increment("nogw_durchgereicht")
                log.info("#nogw: Mail von %s unberührt durchgereicht (ohne Signatur, Banner, "
                         "Disclaimer und S/MIME)", sender)
                _audit("nogw_durchgereicht", subject="—", error="Absender hat #nogw in den Betreff geschrieben")
                return "250 OK"
            if _nogw:
                suppress_html_sig = True
                log.info("#nogw mit Verschlüsselung für %s: Verschlüsselung gilt, keine Signatur, "
                         "kein Banner, kein Disclaimer", sender)

            # ── Normal outbound: inject signature ─────────────────────────────
            # TNEF (winmail.dat) ZUERST entpacken: Alle Prüfungen unten lesen das
            # HTML — Kette („bereits in dieser Kette signiert“), Signatur des
            # Add-ins im Entwurf, interne Signatur. Entpackte erst inject(),
            # sähen sie bei TNEF-Post gar kein HTML, und eine Antwort per
            # Graph /reply bekäme die volle Signatur ein zweites Mal. inject()
            # entpackt erneut — dann ohne Wirkung, weil kein TNEF-Teil mehr da ist.
            msg = mail_processor._expand_tnef(msg)
            # Vor dem ersten Suchmuster. Wirft es, geht das Original unverändert hinaus (FALLBACK_ON_ERROR unten).
            import html_last
            html_last.pruefen(msg)
            user_data = await graph_client.get_user(_sig_absender)
            # {{ bearbeiter.* }} in Vorlagen: wer die Mail tatsächlich schreibt —
            # bei „im Auftrag von“ die Person, sonst der Postfachinhaber selbst.
            _bearbeiter_daten = (await graph_client.get_user(_bearbeiter)) if _bearbeiter else user_data
            _vorlage_extra = {"bearbeiter": _bearbeiter_daten}
            import policies as _policies_mod
            _force_sig = False

            # Minimalsignatur bei Antworten: Hat der Absender in DIESEM Thread
            # schon beigetragen (eigene "Von:"-Zeile im Zitat oder Gateway-Marker),
            # wird nicht der volle Block erneut angehängt — stattdessen die
            # konfigurierte Minimalsignatur, oder (wenn keine gewählt) gar nichts.
            # Die ERSTE eigene Mail im Thread (auch spät per To/Cc hinzugefügt)
            # bekommt die volle Signatur. #nosig-Trigger hat Vorrang.
            # Massgeblich ist, ob deine Signatur in der BEANTWORTETEN Mail zu
            # lesen ist (mail_processor.signatur_zu_lesen, dieselbe Prüfung wie
            # im Verfassen-Add-in): Gateway-Kennung oder Text der Signatur im
            # Zitat. Die Kennung allein reicht nicht — fremde Programme
            # verwerfen sie beim Zitieren. Jede signierte Mail irgendwo in
            # References als Kette zu werten, reicht ebenso wenig: Ein
            # Echo-Dienst, der auf die signierte Mail verweist, ohne sie zu
            # zitieren, nähme so die volle Signatur.
            # Zusätzlich: Ist die beantwortete Mail selbst deine signierte Mail
            # (In-Reply-To), gilt sie auch ohne Zitat.
            _bezuege = sig_thread.kennungen(msg)
            # Wahl des Verfassen-Add-ins (Kopf am Entwurf). Sie entscheidet NICHT
            # mit: Gälte der Kopf als Kette, nähme eine Fehlentscheidung des
            # Add-ins auch dem Gateway die Signatur.
            _addin_wahl = sig_thread.addin_wahl(msg)
            # Woran die Kette erkannt wurde — im Protokoll trennbar: "Kennung"
            # (diese Mail ist deine signierte, sig_thread), "Kennung im Zitat"
            # (markierter Block, der DIR gehört) oder "Text" (Zeilen deiner
            # Signatur im Zitat). Eine markierte Signatur eines Kollegen oder
            # eines anderen Gateways im Zitat zählt nicht.
            if sig_thread.kennt(_sig_absender, sig_thread.beantwortete(msg)):
                _kette_grund = "Kennung der beantworteten Mail"
            else:
                _kette_grund = {"kennung": "Kennung im Zitat", "text": "Text der Signatur im Zitat"}.get(
                    mail_processor.kette_grund(
                        msg, {_sig_absender.lower()},
                        signature_engine.erkennungs_zeilen(user_data, _vorlagen),
                        signature_engine.erkennungs_merkmale(user_data, _sig_absender)), "")
            _in_kette = bool(_kette_grund)

            # Bezugsgröße für die Kennzahl: ausgehende Mails, die überhaupt in
            # einer Kette stehen. Ohne sie wäre die Wirkungszahl unten nicht zu
            # deuten — eine Null hiesse dann entweder "hat nicht gegriffen"
            # oder "es gab nichts zu greifen".
            if _bezuege:
                stats.increment("antworten")

            _per_nosig = suppress_html_sig     # #nosig im Betreff (für Banner/Disclaimer)
            # Baut das Gateway die Signatur überhaupt? Sonst fasst es die des
            # Add-ins nicht an: keine Korrektur, kein Ersetzen. Welche Signatur hier gälte,
            # entscheidet über die Quelle: Die interne hat eigene Haken (BAUSTEIN_INTERN_*).
            import reinject as _rj_w
            _empf_alle_intern = (_alle_intern
                                 and _intern.alle_intern(_rj_w._header_recipients(raw) or recipients, sender))
            _sig_baustein = _pol_frueh.signatur_baustein(
                _pol_frueh.vorlage_waehlen(_vorlagen, _in_kette, _empf_alle_intern)[1])
            _sig_gw = _pol_frueh.gateway_baut(_sig_baustein)
            # Nur-Text-Entwurf mit Kopf des Add-ins: Der Kopf allein gilt nicht — löscht
            # die Nutzerin den Block, fügt das Gateway ihn wieder an. Dazu muss ein
            # Text-Block einer Vorlage (Signatur, Antwort-, interne Signatur) im
            # Entwurf stehen.
            _text_vom_addin = sig_thread.addin_text(msg)
            _text_kopf_gesetzt = _text_vom_addin
            if sig_thread.TEXT_KOPF in msg:
                del msg[sig_thread.TEXT_KOPF]
            if _text_vom_addin:
                _text_vom_addin = mail_processor.text_block_im_entwurf(msg, [
                    signature_engine.render(user_data, template_name=_vorlagen[k],
                                            extra=_vorlage_extra)[1]
                    for k in ("sig", "min", "intern") if _vorlagen.get(k)])
            _im_entwurf = (not suppress_html_sig
                           and (mail_processor._has_own_sig_in_compose_area(msg)
                                or _text_vom_addin))
            if _im_entwurf:
                # Der Client kann beim Wechsel einen alten Block stehen lassen; das Gateway
                # lässt den Entwurf wie er ist, aber der Betrieb soll es sehen.
                mail_processor.doppelte_addin_bloecke_melden(msg, sender)
            # Das Add-in hat die Signatur gesetzt (Kopf), im Verfassenbereich steht sie
            # aber nicht mehr: jemand hat sie gelöscht. Festgehalten VOR den Korrekturen
            # unten — dort entfernt das Gateway selbst den Block, das ist kein Löschen.
            # Die Wahl bei Antworten (Kopf) allein genügt nicht: Sie steht auch da, wenn das Add-in
            # keine Signatur baut oder sie für Outlook zu groß war.
            _sig_geloescht = (_sig_gw and not _im_entwurf and not suppress_html_sig
                              and ((_addin_wahl is not None and _addin_sig_gesetzt) or _text_kopf_gesetzt))
            if _sig_geloescht:
                _sig_wieder = _policies_mod.wieder_einfuegen(_sig_baustein)
                log.info("SIGNATUR: vom Nutzer im Entwurf gelöscht → %s für %s",
                         "wieder eingefügt" if _sig_wieder else "gelassen", sender)
            # Auf iPhone und Android sucht das Gateway dem Add-in die beantwortete Mail heraus
            # (Outlook nennt sie dort nicht); hier kennt es sie aus References.
            # Weicht die Wahl ab und hat das Gateway das letzte Wort, wird die
            # Signatur des Add-ins ersetzt. Nur mit Kopf — eine über den Knopf
            # eingefügte Signatur trägt keinen und bleibt unangetastet.
            if (_sig_gw and _im_entwurf and _addin_wahl is not None and _addin_wahl != _in_kette
                    and settings_store.antwort_letztes_wort() == "gateway"
                    and mail_processor.addin_signatur_entfernen(msg, signature_engine.render(
                        user_data, template_name=_vorlagen["min" if _addin_wahl else "sig"], extra=_vorlage_extra)[0])):
                _im_entwurf = False
                stats.increment("addin_korrigiert")
                log.info("ADDIN-KORREKTUR: Add-in wählte die %s, die beantwortete Mail verlangt "
                         "die %s — Signatur ersetzt für %s",
                         "Antwort-Signatur" if _addin_wahl else "volle Signatur",
                         "Antwort-Signatur" if _in_kette else "volle Signatur", sender)
            # Interne Signatur des Add-ins, aber ein externer Empfänger (Kopf-
            # Empfänger zählen mit: bei einer aufgeteilten Mail ist der Umschlag
            # intern, die Kopfzeilen nicht). Sie darf NIE nach außen gehen —
            # unabhängig von ANTWORT_LETZTES_WORT, #nosig und davon, wer die Signatur
            # baut: ersetzen durch die Signatur, die das Gateway für externe Empfänger
            # wählt, sonst nur entfernen. Erkannt am Kopf des Add-ins: Er nennt die
            # eingesetzte Vorlage auch dann, wenn jemand die Signatur bearbeitet hat.
            # Ohne Kopf (Handy) am Text.
            if not _empf_alle_intern and _vorlagen.get("intern") and _vorlagen["intern"] != _vorlagen.get("sig"):
                import interne_erkennung
                _i_html, _ = signature_engine.render(user_data, template_name=_vorlagen["intern"], extra=_vorlage_extra)
                _s_html, _ = signature_engine.render(user_data, template_name=_vorlagen["sig"], extra=_vorlage_extra)
                # „Erneut senden“ aus Outlook verliert die Kennung: dann am Text erkennen und kennzeichnen.
                _am_text = (not mail_processor._has_own_sig_in_compose_area(msg)
                            and interne_erkennung.kennzeichnen(msg, _i_html, _s_html))
                if not _am_text and interne_erkennung.aus_text_entfernen(msg, _i_html, _s_html):
                    _im_entwurf = False
                    stats.increment("intern_korrigiert")
                    log.warning("INTERN-KORREKTUR: interne Signatur im Nur-Text-Entwurf, aber externe Empfänger — entfernt für %s",
                                _sig_absender)
                _block = mail_processor.addin_signatur_html(msg)
                _laut_kopf = _addin_vorlage == sig_thread.vorlage_kennung(_vorlagen["intern"])
                if mail_processor._has_own_sig_in_compose_area(msg) and (_block or _laut_kopf):
                    _anteil = mail_processor.anteil_enthalten(_block, _i_html, _s_html)
                    if (_am_text or _laut_kopf or mail_processor.ist_vorlage(_block, _i_html, _s_html)
                            or (not _addin_vorlage and _anteil >= 0.5
                                and _anteil > mail_processor.anteil_enthalten(_block, _s_html, _i_html))):
                        if not mail_processor.interne_signatur_entfernen(msg, _i_html, _s_html, externe_behalten=not _sig_gw and not _per_nosig):
                            _send_ndr(sender, recipients, grund="Signatur für Kollegen in einer Mail nach außen", override_body=(
                                "Grund: Unter der Mail steht die Signatur für Kollegen, sie geht aber auch an Empfänger außerhalb "
                                "deiner Firma.\n"
                                "Öffne sie unter „Gesendete Elemente“, wähle „Erneut senden“, lösche die Signatur und sende. Die "
                                "richtige wird beim Senden eingesetzt.\n"))
                            log.error("INTERN-KORREKTUR: interne Signatur ließ sich nicht entfernen — Mail von %s an "
                                      "externe Empfänger nicht gesendet, Meldung an den Absender", sender)
                            bilanz.eintragen(recipients, bilanz.ABGEWIESEN, "interne Signatur nicht entfernbar, Meldung an den Absender")
                            stats.increment("intern_nicht_entfernbar")
                            _audit("error", error="interne Signatur ließ sich nicht entfernen, nicht gesendet")
                            return "250 OK"
                        _im_entwurf = False
                        stats.increment("intern_korrigiert")
                        log.warning("INTERN-KORREKTUR: interne Signatur im Entwurf%s, aber externe Empfänger — %s für %s%s",
                                    " (am Text erkannt, Kennung fehlt)" if _am_text else "",
                                    "ersetzt" if _sig_gw and not _per_nosig else "entfernt", _sig_absender,
                                    "" if mail_processor.ist_vorlage(_block, _i_html, "") else
                                    " (sie war bearbeitet; Änderungen in ihren Zeilen gehen dabei verloren)")
            # Geteiltes Postfach („im Auftrag von“ oder „Senden als“): Das Add-in
            # setzt beim Öffnen die Signatur der PERSON; den Wechsel der
            # Von-Adresse bekommt es nur mit OnMessageFromChanged mit (neues
            # Manifest, nicht jeder Client). Gehört die Signatur im Entwurf nicht
            # zum geteilten Postfach, ersetzt das Gateway sie — Absenderadresse
            # und Signatur stimmen überein. Bei „Senden
            # als“ ist die Person unbekannt; deshalb zählt, ob der Block die
            # Zeilen des geteilten Postfachs trägt, nicht, wem er sonst gehört.
            import exo_mailboxes as _exo_mb
            if _sig_gw and _im_entwurf and (_bearbeiter or _exo_mb.ist_geteilt(_sig_absender)):
                _block = mail_processor.addin_signatur_html(msg)
                if _block:
                    stats.increment("geteilt_entwurf")
                    if (not _geteilt_eigene_signatur(_block, _vorlagen, _sender_cfg, _sig_absender,
                                                     _mailbox_cfg, user_data, _vorlage_extra)
                            and mail_processor.addin_signatur_entfernen(msg)):
                        _im_entwurf = False
                        stats.increment("geteilt_korrigiert")
                        log.warning("GETEILT-KORREKTUR: Signatur im Entwurf gehört nicht zu %s "
                                    "(geschrieben von %s) — ersetzt", _sig_absender,
                                    _bearbeiter or sender)
            # Was das Gateway anhängt — DIESELBE Entscheidung wie jede Vorschau
            # des Richtlinienergebnisses (policies.entscheiden, vorschau.py;
            # tests/test_richtlinienergebnis.py hält beide gleich). Hier bleibt,
            # was nur der Mailweg weiss: Signatur des Add-ins im Entwurf (oben).
            _entscheid = _policies_mod.entscheiden(
                _sig_absender, in_kette=_in_kette, alle_intern=_empf_alle_intern,
                per_nosig=_per_nosig, mailbox_cfg=_mailbox_cfg,
                sender_cfg=_sender_cfg)
            if _nogw:
                # #nogw mit Verschlüsselung: nichts anhängen, auch kein Banner/Disclaimer.
                _entscheid = {**_entscheid, "zusatz": frozenset(), "banner": None, "disclaimer": None}
            if not _sig_gw:
                # Die Signatur kommt allein vom Add-in: das Gateway hängt keine
                # an und ändert keine (Banner/Disclaimer entscheidet _entscheid).
                suppress_html_sig = True
                log.info("SIGNATUR: für %s kommt sie nur vom Add-in — Gateway hängt keine an",
                         _sig_absender)
            elif _im_entwurf:
                suppress_html_sig = True
                log.info("Signatur bereits im Compose-Bereich (z.B. Add-in) — überspringe für %s", sender)
                if _addin_wahl is True:
                    # Das Verfassen-Add-in setzt auch bei Antworten die Signatur,
                    # nach derselben Regel (policies.antwort_vorlage), und
                    # kennzeichnet den Entwurf, wenn es die Antwort-Signatur statt
                    # des vollen Blocks gewählt hat. Die Wirkung tritt dann hier
                    # ein — ohne diese Zählung fiele „von N Antworten X Stapel
                    # verhindert" auf null, obwohl die Erkennung wirkt. Am Kopf, nicht an `_in_kette`: Ein von Hand
                    # eingefügter voller Block in einer Kette verhindert nichts.
                    stats.increment("stapel_verhindert")
                    log.info("SIG-KETTE: bereits in dieser Kette signiert — Signatur des "
                             "Add-ins im Verfassenbereich bleibt für %s", sender)
            elif _sig_geloescht and not _sig_wieder:
                suppress_html_sig = True
            elif (not suppress_html_sig
                    and _entscheid["grund"] == _policies_mod.GRUND_POSTFACH_OHNE_SIGNATUR):
                # Postfach nur für S/MIME freigeschaltet (Haken „Signatur“ aus):
                # keine Signatur, auch kein Banner/Disclaimer (_entscheid["zusatz"]
                # ist leer).
                suppress_html_sig = True
                log.info("SIGNATUR: %s hat keine Signatur (nur S/MIME) — nichts angehängt",
                         _sig_absender)
            elif not suppress_html_sig and _entscheid["art"] == "intern":
                # Alle Empfänger intern: interne Signatur — in einer Kette nur,
                # wenn INTERN_VOR_ANTWORT gesetzt ist (policies.vorlage_waehlen).
                template_name = _entscheid["signatur"]["vorlage"]
                _force_sig = True
                log.info("INTERN: alle Empfänger intern — Vorlage %r für %s",
                         template_name, _sig_absender)
            elif not suppress_html_sig and _entscheid["art"] == "antwort":
                # Ab der 2. eigenen Mail im Thread: Antwort-Signatur statt vollem Block.
                #
                # Gezählt wird hier, nicht oben bei der Erkennung: Die Zahl
                # erfasst die Wirkung, nicht den Befund. Steht die Mail zwar
                # in einer bekannten Kette, greift aber vorher schon ein anderer
                # Grund (#nosig, Signatur des Add-ins im Verfassenbereich), dann
                # ist der doppelte Block nicht hier verhindert worden — die Zahl
                # dürfte ihn sich dann auch nicht zuschreiben.
                #
                # Beide Ausgänge unten zählen: Minimalsignatur ODER gar keine —
                # in beiden Fällen bleibt der volle Block ein zweites Mal aus,
                # und genau das ist gemeint.
                stats.increment("stapel_verhindert")
                _min_tpl = "" if _entscheid["signatur_unterdrueckt"] else _entscheid["signatur"]["vorlage"]
                # Beide Zeilen tragen dasselbe Merkmal `SIG-KETTE:`, damit die
                # Erkennung im Protokoll unabhängig von der Konfiguration
                # nachprüfbar ist: Mit hinterlegter Antwort-Signatur erscheint
                # nur die eine Zeile, ohne nur die andere. `grep "SIG-KETTE"`
                # findet jeden Fall.
                if _min_tpl:
                    template_name = _min_tpl
                    _force_sig = True
                    log.info("SIG-KETTE: bereits in dieser Kette signiert — Antwort-Signatur %r "
                             "statt vollem Block für %s (erkannt: %s)", _min_tpl, sender, _kette_grund)
                else:
                    suppress_html_sig = True
                    log.info("SIG-KETTE: bereits in dieser Kette signiert — keine weitere "
                             "Signatur für %s (erkannt: %s)", sender, _kette_grund)

            if not suppress_html_sig and not _force_sig:
                template_name = _vorlagen["sig"]

            if suppress_html_sig:
                sig_html, sig_txt = "", ""
            else:
                sig_html, sig_txt = signature_engine.render(user_data, template_name=template_name,
                                                            extra=_vorlage_extra)

            # Banner und Disclaimer hängen NICHT an der Signatur. Stünden sie in
            # deren Zweig, entfielen sie mit ihr — auch dann, wenn das
            # Verfassen-Add-in die Signatur schon gesetzt hat: Jede so verfasste
            # Mail ginge ohne Pflicht-Disclaimer hinaus.
            # Was bleibt, entscheiden zwei Einstellungen: #nosig (NOSIG_BEHAELT)
            # und Antworten in einer Kette (KETTE_BEHAELT); sonst beide
            # (policies.zusatz_umfang, in policies.entscheiden).
            _zusatz = _entscheid["zusatz"]
            _zusatz_html, _zusatz_txt = "", ""
            # Was WIRKLICH angehängt wurde (Vorlagenname je Teil) — für die
            # Protokollzeile. `_zusatz` sagt nur, was angehängt werden DARF.
            _angehaengt: list[str] = []
            # Banner-Kampagne (Zeitfenster + optionale Zielgruppe) hat Vorrang:
            # ist zum Sendezeitpunkt eine passende Kampagne aktiv, gewinnt ihr
            # Banner über das der Richtlinie/des Postfachs. Unabhängig von der
            # Festschreibung — eine Kampagne ist ein Marketing-Vorgang, kein
            # Postfach-Attribut. Rein additiv, kein Mailfluss-Eingriff.
            # Auswahl in banner_campaigns.kampagne_fuer (über policies.entscheiden)
            # — dieselbe wie in den Vorschauen, und für DAS Postfach, dessen
            # Banner es ist — bei „im Auftrag von“ also nicht die Art (eigener
            # Banner/Richtlinie) der schreibenden Person.
            # Banner und Disclaimer in BEIDE Teile — HTML und Text. Nur im HTML
            # fehlten sie bei S/MIME-signierter Post, deren Textteil Exchange
            # nicht mehr anfassen kann, den Lesern der Textfassung; ohne
            # Signatur erzeugt Exchange den Textteil neu aus dem HTML.
            _zusatz_liste = signature_engine.zusatz_teile(_entscheid, user_data)
            # Hat das Verfassen-Add-in Banner/Disclaimer schon in den Entwurf gesetzt
            # (BAUSTEIN_*_ADDIN), hängt das Gateway sie nicht noch einmal an.
            # Vorher: Trägt der Entwurf noch den Banner einer anderen Kampagne, kommt er heraus —
            # sonst stünden zwei in der Mail. Nur wo das Gateway Banner baut (_zusatz ist danach gefiltert).
            # Auch für rein interne Post, die keinen Banner bekommt: Einer, der für externe Empfänger eingesetzt war, muss heraus.
            if "banner" in _zusatz or (_empf_alle_intern and not _nogw and _policies_mod.gateway_baut("banner")):
                import addin_block
                _teil = {t["slot"]: t for t in _zusatz_liste}
                _abgleich = addin_block.banner_abgleichen(
                    msg, _teil.get("banner"), _vorlagen.get("banner") or "", user_data, _teil.get("disclaimer"))
                if _abgleich == "entfernt":
                    log.info("BANNER: früherer Banner aus dem Entwurf genommen, %s für %s",
                             "der gültige wird angehängt" if "banner" in _teil else "zurzeit gilt keiner", sender)
                elif _abgleich == "belassen":
                    _zusatz_liste = [t for t in _zusatz_liste if t["slot"] != "banner"]
            _zusatz_geloescht: list[str] = []
            _schon = (mail_processor.zusatz_im_entwurf(
                msg, _zusatz_liste,
                geloescht_lassen={b for b in ("banner", "disclaimer")
                                  if not _policies_mod.wieder_einfuegen(b)},
                geloescht=_zusatz_geloescht) if _zusatz_liste else {})
            for _b in sorted(_zusatz_geloescht):
                log.info("ZUSATZ: %s vom Nutzer im Entwurf gelöscht → %s für %s", _b,
                         "wieder eingefügt" if _policies_mod.wieder_einfuegen(_b) else "gelassen", sender)
            if _schon:
                log.info("ZUSATZ: %s steht schon im Entwurf (%s) — nicht erneut angehängt für %s",
                         ", ".join(sorted(_schon)), ", ".join(sorted(set(_schon.values()))), sender)
                _zusatz_liste = [t for t in _zusatz_liste if t["slot"] not in _schon]
            if sig_thread.ZUSATZ_KOPF in msg:
                del msg[sig_thread.ZUSATZ_KOPF]
            _zusatz_html, _zusatz_txt = signature_engine.block_zusammensetzen("", "", _zusatz_liste)
            _angehaengt = [f"{'Banner' if t['slot'] == 'banner' else 'Disclaimer'} {t['vorlage']}"
                           for t in _zusatz_liste]
            if not suppress_html_sig:
                sig_html = sig_html + _zusatz_html
                if _zusatz_txt.strip():
                    sig_txt = _txt_anhaengen(sig_txt, _zusatz_txt)

            _img_mode = settings_store.get("SIG_IMAGE_MODE") or "auto"
            _use_cid = (
                True if _img_mode == "cid"
                else False if _img_mode == "inline"
                else not wants_encryption  # auto: CID for plain/signed, inline for encrypted
            )
            log.debug("Image mode: %r → use_cid_images=%s (wants_encryption=%s)",
                      _img_mode, _use_cid, wants_encryption)
            if suppress_html_sig and _zusatz_html:
                modified = mail_processor.inject(msg, _zusatz_html, _zusatz_txt,
                                                  use_cid_images=_use_cid, zusatz=True)
                outbound = _smtp_bytes(modified)
                log.info("HTML-Auto-Signatur unterdrückt für %s — angehängt: %s",
                         sender, ", ".join(_angehaengt))
            elif suppress_html_sig:
                modified = msg
                outbound = _smtp_bytes(msg)
                log.info("HTML-Auto-Signatur unterdrückt für %s", sender)
            else:
                # Eine Zeile je Signatur, in JEDEM Format — nicht nur der
                # HTML-Weg (in mail_processor): Auch eine signierte Nur-Text-Mail
                # hinterlässt eine Spur, welche Vorlage griff.
                log.info("SIGNATUR: Vorlage %r für %s (%s%s)", template_name, sender,
                         msg.get_content_type(),
                         f", Bearbeiter {_bearbeiter}" if _bearbeiter else "")
                modified = mail_processor.inject(msg, sig_html, sig_txt,
                                                  use_cid_images=_use_cid, force=_force_sig,
                                                  kette_geprueft=True)
                outbound = _smtp_bytes(modified)

            # ── S/MIME signing ─────────────────────────────────────────────────
            # Skip signing when encryption is requested: sign-then-encrypt
            # wraps the body in multipart/signed inside the pkcs7 envelope,
            # which some clients (Outlook Classic) render as blank after
            # decryption if the signing cert is not in their trust store.
            # For encrypted mail the pkcs7 envelope itself provides integrity.
            # Freigabe des Postfachs für S/MIME — entscheidet über Verschlüsseln.
            # Der globale Schalter „Signieren“ (SMIME_SIGNING_ENABLED) betrifft
            # nur das Signieren, nicht „#enc“ (sonst Unzustellbarkeit „S/MIME
            # nicht freigegeben“, obwohl das Postfach frei ist).
            _smime_erlaubt = not _mailbox_cfg or bool(_sender_cfg.get("smime", True))
            _smime_ok = (settings_store.get("SMIME_SIGNING_ENABLED") is not False
                         and _smime_erlaubt)
            # _smime_erlaubt steht vor #nodigsig: Die Signatur zu unterdrücken ist
            # kein Verzicht auf Verschlüsselung. „#enc #nodigsig“ darf die
            # Verschlüsselung nicht mit abschalten — sonst ginge die Mail im Klartext hinaus.
            if _smime_ok and suppress_smime_sig:
                _smime_ok = False
                log.info("S/MIME-Signierung durch %r-Trigger unterdrückt für %s", _nodigsig_kw, sender)
            if not _smime_ok and not suppress_smime_sig and _rule_hits["sign"]:
                _smime_ok = True
                log.info("S/MIME-Regel: Signierung erzwungen für %s", sender)
            _smime_signed = False
            log.debug("S/MIME signing: smime_ok=%s, wants_encryption=%s for %s",
                      _smime_ok, wants_encryption, sender)
            if not wants_encryption and _smime_ok:
                import smime_signer
                signed = await smime_signer.sign_async(outbound, _sig_absender)
                if signed:
                    outbound = signed
                    _smime_signed = True
                elif _bearbeiter:
                    # Im Auftrag eines geteilten Postfachs: nur DESSEN Zertifikat
                    # (Absenderadresse und Signatur stimmen überein). S/MIME ist
                    # dort eingeschaltet (_smime_ok), aber kein Zertifikat da.
                    log.warning("S/MIME: %s schreibt im Auftrag von %s, S/MIME ist für %s "
                                "eingeschaltet, aber kein Zertifikat vorhanden — unsigniert",
                                _bearbeiter, _sig_absender, _sig_absender)
                elif _sender_cfg.get("smime"):
                    # S/MIME am Postfach eingeschaltet, Signieren gescheitert (kein
                    # Zertifikat/Schlüssel): Die Post geht unsigniert hinaus. Nicht
                    # nur auf DEBUG melden — wer S/MIME eingeschaltet hat, merkte es
                    # sonst nicht.
                    smime_unsigniert_melden(_sig_absender)
            log.debug("S/MIME signing: signed=%s for %s", _smime_signed, sender)

            # ── S/MIME encryption (#enc# in subject) ─────────────────────────
            _sent_subject = subject  # updated below when encryption succeeds
            _verschluesselt = False
            if wants_encryption and not _smime_erlaubt:
                if _enc_ausdruecklich:
                    # Nie im Klartext hinaus.
                    import mitarbeiter
                    _send_ndr(sender, recipients, unverschluesselt=not _enc_standard, override_body=(
                        "Grund: „Alle meine Mails nach außen verschlüsseln“ ist eingeschaltet, Verschlüsseln ist für dein Postfach aber "
                        f"nicht freigegeben.\nSchalte es unter „{mitarbeiter.seite()}“ aus und sende erneut, oder frag deine "
                        "IT nach der Freigabe.\n"
                        if _enc_standard else _VERSCHLUESSELN_AUS))
                    log.warning("Encryption requested by %s, but S/MIME is disabled for "
                                "this mailbox — not sent, NDR", sender)
                    stats.increment("smime_encrypt_fehler")
                    bilanz.eintragen(recipients, bilanz.ABGEWIESEN, "S/MIME nicht freigegeben, Meldung an den Absender")
                    _audit("smime_encrypt_fehler", error="S/MIME für den Absender nicht freigegeben")
                    return "250 OK"
                wants_encryption = False
                log.info("Antwort-Tag verlangt Verschlüsselung, S/MIME ist für %s aber "
                         "aus — unverschlüsselt", sender)
            if wants_encryption:
                import smime_encrypt
                bilanz.verschluesselung_verlangt()
                # Trigger und alte Tags VOR dem Verschlüsseln aus Betreff und
                # Thread-Topic der inneren Nachricht nehmen — sonst trägt die
                # Hülle „#enc“ zum Empfänger, der es nach dem Entschlüsseln sieht.
                new_subject = re.sub(
                    r"\s*" + re.escape(enc_trigger) + r"#?\s*", " ",
                    subject, flags=re.IGNORECASE).strip()
                # Strip inbound gateway tags (e.g. [verschlüsselt, signiert von ...])
                # that appear in replies/forwards — they accumulate on each hop.
                if settings_store.get("STRIP_SUBJECT_TAGS") is not False:
                    new_subject = _strip_subject_tags(new_subject)
                _innen = email.message_from_bytes(outbound)
                _betreff_setzen(_innen, new_subject)
                outbound = _smtp_bytes(_innen)
                # Erst signieren, dann verschlüsseln: Nach dem Entschlüsseln sieht der Empfänger,
                # von wem die Nachricht stammt. Nach dem Betreff-Umbau oben —
                # ein Neuaufbau mit der email-Bibliothek NACH dem Signieren
                # könnte die Signatur brechen. Dieselben Schalter wie ohne
                # #enc (_smime_ok: global, je Postfach, #nodigsig, Regel).
                _klartext = outbound      # fürs Portal: ohne smime.p7s
                if _smime_ok:
                    import smime_signer
                    _signiert = await smime_signer.sign_async(outbound, _sig_absender)
                    if _signiert:
                        outbound = _signiert
                        _smime_signed = True
                encrypted, missing = smime_encrypt.encrypt(outbound, recipients)
                # Verschlüsselung gescheitert, obwohl alle Zertifikate da sind
                # (etwa EC-Zertifikat). Dann nie Klartext, sondern wie bei
                # fehlendem Zertifikat: Portal, sonst Unzustellbarkeit.
                _enc_fehler = not encrypted and not missing
                if _enc_fehler:
                    missing = list(recipients)
                    stats.increment("smime_encrypt_fehler")
                    log.error("S/MIME: Verschlüsselung für %s fehlgeschlagen — "
                              "Mail geht NICHT im Klartext hinaus", recipients)
                # Gemischte Empfänger: Wer ein gültiges Zertifikat hat, bekommt die Mail
                # verschlüsselt direkt (Umschlag nur an diese), alle übrigen gehen über das
                # Portal. `encrypt()` liefert bei einem fehlenden Zertifikat nur die FEHLENDEN
                # zurück — ohne diese Aufteilung bekämen die Empfänger mit Zertifikat nichts.
                _mit_zert: list[str] = []
                _enc_teil = None
                if missing and not _enc_fehler and settings_store.get("SECURE_PORTAL_ENABLED"):
                    _kandidaten = [r for r in recipients if r not in missing]
                    if _kandidaten:
                        _enc_teil, _miss_teil = smime_encrypt.encrypt(outbound, _kandidaten)
                        if _enc_teil and not _miss_teil:
                            _mit_zert = _kandidaten
                        else:
                            # Auch für sie nicht verschlüsselbar: alle über das Portal,
                            # nie Klartext.
                            _enc_teil = None
                            missing = list(recipients)
                            stats.increment("smime_encrypt_fehler")
                            log.error("S/MIME: Verschlüsselung für %s fehlgeschlagen — "
                                      "Portal für alle Empfänger", _kandidaten)
                if missing:
                    if settings_store.get("SECURE_PORTAL_ENABLED"):
                        import portal_store as _portal
                        import portal_zustellung as _pz
                        _sender_name = user_data.displayName or sender
                        # Trigger-Keyword aus dem Betreff entfernen — der Empfänger
                        # soll "#enc" nie sehen (analog zum Verschlüsselungspfad unten)
                        _p_subject = new_subject
                        _portal_payload = _extract_mime_payload(
                            _klartext,
                            _decode_subject(msg.get("From", "")),
                            _decode_subject(msg.get("To", "")),
                            _decode_subject(msg.get("Cc", "")),
                            _p_subject, msg.get("Date", ""))
                        _base_url = _portal_base_url()
                        _retention = _portal.aufbewahrung_tage()
                        _portal_fehler: list[str] = []
                        for _rcpt in missing:
                            try:
                                _tok, _key = _portal.create_message(
                                    sender, _sender_name, _rcpt, _p_subject, _portal_payload)
                                _portal_url = f"{_base_url}/portal/{_tok}#{_key}"
                                # Kommt die Benachrichtigung nicht an, wiederholt der Zeitplaner und meldet es
                                # zuletzt dem Absender (portal_zustellung).
                                _pz.benachrichtigen(_tok, _portal_url, sender, _sender_name, _rcpt, _p_subject,
                                                    _retention)
                                bilanz.eintragen([_rcpt], bilanz.PORTAL)
                                log.info("Portal message created for %s (%s)", _rcpt,
                                         "encryption failed" if _enc_fehler else "no cert")
                            except Exception as _exc:
                                log.error("Portal creation failed for %s: %s", _rcpt, _exc)
                                _portal_fehler.append(_rcpt)
                        if _portal_fehler:
                            # Nie still verlieren und nie im Klartext: Der Absender erfährt, für wen
                            # die Zustellung scheiterte, und sendet neu.
                            _send_ndr(sender, liste=_portal_fehler, grund="Verschlüsselte Nachricht", override_body=(
                                "Grund: Der Link zu deiner verschlüsselten Nachricht ließ sich nicht erstellen. Es wurde nichts "
                                "unverschlüsselt gesendet.\n"
                                "Sende die Mail später noch einmal. Klappt es wieder nicht, leite diese Meldung an deine IT "
                                "weiter.\n"))
                            stats.increment("smime_encrypt_fehler")
                            bilanz.eintragen(_portal_fehler, bilanz.ABGEWIESEN,
                                             "Portal fehlgeschlagen, Meldung an den Absender")
                            _audit("smime_encrypt_fehler", error="E-Mail-Portal fehlgeschlagen: "
                                   + ", ".join(_portal_fehler)[:200])
                        # EINE Protokollzeile je Mail, nicht je Empfänger — sonst
                        # zeigte das Mailprotokoll mehr Zeilen als die Zahl „Verarbeitet“.
                        if not _mit_zert:
                            if len(_portal_fehler) < len(missing):
                                _audit("portal")
                                stats.increment("processed")
                            return "250 OK"
                        # Gemischt: Portal für die Fehlenden ist angelegt, die übrigen gehen
                        # unten verschlüsselt hinaus (Umschlag nur an sie, Köpfe unverändert).
                        log.info("Portal für %s, verschlüsselt direkt an %s",
                                 missing, _mit_zert)
                        encrypted = _enc_teil
                        recipients = _mit_zert
                    elif _enc_fehler:
                        _send_ndr(sender, liste=missing, grund="Verschlüsseln fehlgeschlagen", override_body=(
                            "Grund: Das Verschlüsseln ist fehlgeschlagen. Es wurde nichts unverschlüsselt gesendet.\n"
                            "Leite diese Meldung an deine IT weiter.\n"))
                        log.warning("Encryption failed for %s — NDR sent to %s", missing, sender)
                        bilanz.eintragen(recipients, bilanz.ABGEWIESEN, "Verschlüsselung fehlgeschlagen, Meldung an den Absender")
                        _audit("smime_encrypt_fehler", error=f"Verschlüsselung für {', '.join(missing)[:200]} fehlgeschlagen, nicht gesendet")
                        return "250 OK"
                    else:
                        _send_ndr(sender, missing)
                        log.warning("Encryption blocked: no cert for %s — NDR sent to %s",
                                    missing, sender)
                        stats.increment("ohne_zertifikat")
                        bilanz.eintragen(recipients, bilanz.ABGEWIESEN, "ohne Zertifikat, Meldung an den Absender")
                        _audit("ohne_zertifikat", error=f"kein Zertifikat für {', '.join(missing)[:200]}")
                        return "250 OK"
                if encrypted:
                    log.debug(
                        "Subject (outbound enc): %r → delivery %r (trigger stripped)",
                        subject, new_subject,
                    )
                    # Sent Item subject gets the [verschlüsselt] tag so the sender sees
                    # at a glance that the mail was sent encrypted — symmetric to how
                    # decrypted inbound mails get the tag in the inbox.
                    _enc_tag = _build_subject_tag(enc=True, signer_name=None)
                    if _enc_tag:
                        _sent_subject = _mit_vermerk(new_subject, _enc_tag)
                    else:
                        _sent_subject = new_subject
                    log.debug(
                        "Subject (outbound enc): sent-item %r", _sent_subject,
                    )
                    enc_msg = email.message_from_bytes(encrypted)
                    # openssl smime -encrypt strips envelope headers — restore them
                    _restore_envelope_headers(enc_msg, msg)
                    # Mark so the outbound transport rule doesn't re-route through us
                    loop_detector.mark_as_signed(enc_msg)
                    _betreff_setzen(enc_msg, new_subject)
                    outbound = _smtp_bytes(enc_msg)
                    _verschluesselt = True
                    log.info("Mail encrypted for %s", recipients)

            # Jede Mail, die dieser Weg zurückgibt, trägt die Markierung — nicht
            # nur eine signierte. Fehlt sie (#nosig UND #nodigsig, oder #nosig bei
            # abgeschaltetem S/MIME), routet die FromMemberOf-Regel sie erneut
            # hierher; der Betreff ist dann schon ohne Trigger, und der zweite
            # Durchlauf signiert voll. Idempotent, wenn inject/S/MIME sie setzten.
            # Letzte Sperre vor jedem Versand: Wer verschlüsseln wollte, schickt
            # nur Verschlüsseltes. Jeder Zweig oben, der das verfehlt, endet
            # hier — nicht beim Empfänger.
            if wants_encryption and not _verschluesselt:
                log.error("S/MIME: Verschlüsselung verlangt, aber nicht erfolgt — "
                          "Versand an %s verweigert", recipients)
                stats.increment("smime_encrypt_fehler")
                _audit("smime_encrypt_fehler", error="Verschlüsselung verlangt, aber nicht erfolgt, nicht gesendet")
                return "554 5.7.1 Verschlüsselung fehlgeschlagen"

            outbound = loop_detector.mark_as_signed_bytes(outbound)

            if settings_store.get("MAINTENANCE_MODE"):
                held_mails.hold(sender, recipients, outbound, modified)
                stats.increment("held")
                log.warning(
                    "MAINTENANCE MODE: mail from=%s to=%s held (not delivered) — "
                    "%d mail(s) in queue", sender, recipients, held_mails.count()
                )
                _audit("held", error="Wartungsmodus ist eingeschaltet")
                return "250 OK"

            reinject.send(sender, recipients, outbound)
            stats.increment("processed")
            log.info("Mail processed OK: from=%s to=%s", sender, recipients)

            # Signiert UND verschlüsselt bekommt eine eigene Aktion: Unter
            # „smime_encrypted“ allein fehlte die Mail in der Liste von
            # „S/MIME signiert“, obwohl sie dort gezählt war.
            if _verschluesselt:
                _action = "smime_signiert_verschluesselt" if _smime_signed else "smime_encrypted"
            else:
                _action = "smime_signed" if _smime_signed else "signed"
            if reinject.zuletzt_eingereiht():
                # Bearbeitet, aber nicht zugestellt: in der Warteschlange.
                _audit("zustellfehler", error=f"Zustellung gescheitert, in der Warteschlange ({_action})")
            else:
                _audit(_action)

            # Diese Kennung merken, damit eine spätere Antwort in derselben
            # Kette erkannt wird. NUR wenn wirklich eine HTML-Signatur gesetzt
            # wurde — sonst würde eine unsignierte Mail (etwa mit #nosig) die
            # Signatur aller folgenden Antworten unterdrücken.
            #
            # Bifurkierte Mehr-Empfänger-Mails laufen mehrfach durch diese
            # Stelle, jede Fork mit derselben Message-ID; `merken` schreibt
            # deshalb mit INSERT OR IGNORE.
            if not suppress_html_sig:
                sig_thread.merken(sender, (msg.get("Message-ID") or "").strip())

            # Schedule Sent Item cleanup once per logical email.
            # send_via_graph_mime deduplicates sendMail calls internally so only the
            # first SMTP transaction actually creates a new Sent Item.  Scheduling
            # cleanup only from the first transaction avoids redundant Graph API calls.
            #
            # For encrypted mails the Sent Item copy is the S/MIME ciphertext — the
            # sender can't read their own sent mails. Always patch it with the
            # pre-encryption plaintext body so Sent Items stay readable.
            mid = msg.get("Message-ID", "").strip()
            import exo_mailboxes as _exo_hy
            import gesendete_kopie as _gk
            # Nicht im Notbetrieb: Die Gesendet-Kopie führt dort die Kopie, ein
            # Graph-Aufruf ins Postfach ginge ins Leere (oder, solange Exchange
            # läuft, an ein Postfach, das die Mail nie gesehen hat).
            _do_cleanup = (
                not reinject.umgeleitet()
                and mid
                and (wants_encryption or settings_store.get("SENT_ITEMS_UPDATE"))
                # Hybrid-Nutzer: „Gesendete Elemente“ liegen in der lokalen
                # Organisation, Graph erreicht sie nicht.
                and not _exo_hy.ist_hybrid(sender)
            )
            if _do_cleanup:
                # Nur-Text bleibt Nur-Text: Als <pre>-HTML eingesetzt, erschiene
                # der Eintrag danach als HTML. Auch Nur-Text MIT Anhang
                # (multipart/mixed ohne HTML-Teil) wird nachgebessert.
                rumpf, art = mail_processor.extract_html(modified), "html"
                if rumpf is not None:
                    rumpf = _gk.mit_logos(rumpf, modified)
                else:
                    rumpf, art = mail_processor.extract_text(modified), "text"
                # Die Kennung erst hier belegen: Wird nichts geplant, räumt gesendete_kopie nach dem Lauf auf.
                if rumpf and _is_first_for_mid(sender, mid):
                    arbeiter_pool.hintergrund(_cleanup_sent_item(
                        sender, mid, rumpf,
                        subject=_sent_subject,
                        to_recipients=recipients,
                        replace_all=wants_encryption,
                        rumpf_art=art,
                        original_ergaenzen=_smime_signed and not wants_encryption,
                    ))

            return "250 OK"

        except Exception as exc:
            log.error("Processing failed for mail from=%s: %s", sender, exc)
            stats.increment("errors")
            _audit("error", error=str(exc))
            if wants_encryption or _rueckfall_verboten(raw, sender, recipients, absender_echt.von_aussen.get()):
                # Never fall back to sending the original unencrypted mail.
                # The user explicitly requested encryption — deliver nothing rather
                # than reveal the plaintext.
                log.error("Encryption was requested but delivery failed — "
                          "suppressing fallback to prevent unencrypted delivery")
                bilanz.eintragen([r for r in recipients if r.strip().lower() not in bilanz.bearbeitet()],
                                 bilanz.ABGEWIESEN, "Verschlüsselung verlangt, Zustellung fehlgeschlagen")
                _send_ndr(sender, recipients, grund="Verschlüsselte Mail", override_body=(
                    "Es wurde nichts unverschlüsselt gesendet.\n"
                    "Sende sie später noch einmal. Klappt es wieder nicht, leite diese Meldung an deine IT weiter.\n\n"
                    f"Für die IT: {exc}\n"))
                return "250 OK"
            if settings_store.get("FALLBACK_ON_ERROR"):
                # Nur an Empfänger ohne Ergebnis: Hat der Hauptweg schon zugestellt (und
                # scheiterte erst danach, etwa beim Vermerken), ginge sonst dieselbe Mail
                # ein zweites Mal hinaus, diesmal unsigniert.
                _rest = [r for r in recipients if r.strip().lower() not in bilanz.bearbeitet()]
                if not _rest:
                    log.warning("Fallback entfällt: alle Empfänger sind schon bearbeitet (%s)", exc)
                    return "250 OK"
                log.info("Fallback: forwarding original mail from=%s to=%s", sender, _rest)
                try:
                    # Markiert wie jeder Rückweg: sonst kommt die Mail erneut
                    # hierher, scheitert erneut und kreist.
                    reinject.send(sender, _rest, loop_detector.mark_as_signed_bytes(raw))
                    stats.increment("fallback")
                    _audit("fallback", error=str(exc))
                except Exception as fallback_exc:
                    log.error("Fallback re-inject also failed: %s", fallback_exc)
                    return "451 Temporary processing error"
                return "250 OK"
            return "451 Temporary processing error"
        finally:
            _in_flight -= 1
