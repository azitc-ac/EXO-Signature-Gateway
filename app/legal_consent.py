"""Consent tracking for legal documents (SQLite, append-only).

Documents live in /app/legal/{lang}/ and are baked into the image. Für angebundene Gateways gilt die Fassung des Hubs
(rechtstexte.py); CURRENT_DOCUMENTS nennt den ausgelieferten Stand. Die GELTENDE Fassung liefert `fassung()`, nie der
Eintrag in CURRENT_DOCUMENTS.
Consent records are stored in /app/data/legal_consent.db.

Context → required document IDs:
  hub_connect     → hub-terms, license-supplement
  invoice_request → payment-invoice
"""
import hashlib
import logging
import sqlite3
import secure_io
from pathlib import Path
import config

log = logging.getLogger(__name__)

_LEGAL_DIR = Path("/app/legal")
_DB_PATH = Path(config.DATA_DIR) / "legal_consent.db"

# ── Document registry ────────────────────────────────────────────────────────
CURRENT_DOCUMENTS: dict[str, dict] = {
    "hub-terms": {
        "version": "3.4",
        "label_de": "Hub-Nutzungsbedingungen",
        "path_de": "de/hub-nutzungsbedingungen-v3.4.md",
    },
    "license-supplement": {
        "version": "4.0",
        "label_de": "Lizenzbedingungen-Ergänzung",
        "path_de": "de/lizenzbedingungen-ergaenzung-v4.0.md",
    },
    "payment-invoice": {
        "version": "1.2",
        "label_de": "Zahlungsbedingungen Rechnungskauf",
        "path_de": "de/zahlungsbedingungen-rechnung-v1.2.md",
    },
    "price-list": {
        "version": "1.8",
        "label_de": "Preisliste",
        "path_de": "de/preisliste-v1.8.md",
        "no_consent_required": True,
        "neu_melden": True,          # neue Fassung als Aufgabe mit Banner zeigen, ohne Zustimmung
    },
    # Eine Datenschutzerklärung ist eine INFORMATION nach Art. 13/14 DSGVO, keine
    # Willenserklärung — sie wird zur Kenntnis genommen, nicht akzeptiert. Daher
    # no_consent_required: sie erscheint in der Dokumentenliste und ist lesbar,
    # taucht aber in keinem Consent-Gate auf.
    "product-privacy": {
        "version": "1.11",
        "label_de": "Datenschutzerklärung (Gateway & Hub)",
        "path_de": "de/produkt-datenschutz-v1.11.md",
        "no_consent_required": True,
        "neu_melden": True,          # wie die Preisliste: neue Fassung als Aufgabe mit Banner, ohne Zustimmung
    },
    # Art. 28 Abs. 3 DSGVO verlangt, dass die Verarbeitung durch einen Vertrag
    # GEREGELT IST — der Vertrag muss also VOR der ersten Übermittlung stehen.
    # Deshalb echte Zustimmung (kein no_consent_required) und ein eigenes Gate
    # auf dem Support-Upload (CONTEXT_DOCUMENTS["support_upload"]).
    "dpa": {
        "version": "1.2",
        "label_de": "Auftragsverarbeitungsvertrag (Diagnosepakete)",
        "path_de": "de/auftragsverarbeitung-v1.2.md",
    },
}

CONTEXT_DOCUMENTS: dict[str, list[str]] = {
    "hub_connect":      ["hub-terms", "license-supplement"],
    "invoice_request":  ["payment-invoice"],
    # Der Rahmenvertrag gehört dazu: Ziffer 13.4 sperrt bis zur Zustimmung auch den Lizenzkauf.
    "license_purchase": ["license-supplement", "hub-terms"],
    # Diagnosepaket-Upload. Der AVV muss VOR der ersten Übermittlung
    # geschlossen sein (Art. 28 Abs. 3 DSGVO), nicht erst danach.
    "support_upload":   ["dpa"],
    # Gate D: Zahlungsmittel hinterlegen. Der Rahmenvertrag reicht; die Lizenzbedingungen-Ergänzung greift
    # beim Lizenzkauf (`license_purchase`), die Zahlungsbedingungen beim Rechnungskauf.
    "billing_charge":   ["hub-terms"],
}


# Stand des Schemas in PRAGMA user_version. Bei jeder Schemaänderung erhöhen
# und die Änderung in _conn() idempotent nachziehen.
_SCHEMA_STAND = 2


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(str(_DB_PATH))
    # SQLite legt die Datei mit der umask des Prozesses an (im Container 644).
    # `harden_tree()` beim Start räumt das auf — eine zur Laufzeit ENTSTEHENDE
    # Datenbank bliebe bis zum nächsten Neustart mitlesbar.
    secure_io.harden_file(_DB_PATH)
    c.row_factory = sqlite3.Row
    # Schema nur, wenn die Datei es noch nicht trägt — geöffnet wird bei jedem
    # Seitenaufbau (Aufgabe „Vertragsbedingungen“). `user_version`
    # liegt in der Datei selbst: Eine neue oder ersetzte Datenbank (Backup,
    # Test) beginnt bei 0 und bekommt das Schema, ohne Merker im Prozess.
    if c.execute("PRAGMA user_version").fetchone()[0] >= _SCHEMA_STAND:
        return c
    c.execute("""
        CREATE TABLE IF NOT EXISTS consents (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT NOT NULL,
            version     TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            context     TEXT NOT NULL DEFAULT '',
            accepted_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
        )
    """)
    # Wer zugestimmt hat (seit v1.11.53) — für den AVV-Beleg an den Hub. Ältere
    # Zeilen bleiben leer; nachträglich lässt sich das nicht ermitteln.
    spalten = {r[1] for r in c.execute("PRAGMA table_info(consents)")}
    if "accepted_by" not in spalten:
        c.execute("ALTER TABLE consents ADD COLUMN accepted_by TEXT NOT NULL DEFAULT ''")
    c.execute("CREATE TABLE IF NOT EXISTS am_hub (id INTEGER PRIMARY KEY CHECK (id = 1), stand TEXT NOT NULL)")
    c.execute(f"PRAGMA user_version = {_SCHEMA_STAND}")
    c.commit()
    return c


def _doc_path(doc_id: str, lang: str = "de") -> Path | None:
    # Deutsch ist die einzige (maßgebliche) Fassung; `lang` bleibt aus
    # Kompatibilität erhalten, wird aber nicht mehr unterschieden.
    doc = CURRENT_DOCUMENTS.get(doc_id)
    if not doc:
        return None
    return _LEGAL_DIR / doc["path_de"]


def _geltend(doc_id: str) -> tuple[str, bytes]:
    """(Fassung, Text) — vom Hub, sonst wie ausgeliefert. Fassung und Text immer zusammen aus EINER Quelle."""
    doc = CURRENT_DOCUMENTS.get(doc_id)
    if not doc:
        return "", b""
    import rechtstexte
    hub = rechtstexte.vom_hub(doc_id, doc["version"])
    if hub:
        return hub
    p = _doc_path(doc_id, "de")
    return doc["version"], (p.read_bytes() if p and p.exists() else b"")


def fassung(doc_id: str) -> str:
    """Geltende Fassung eines Dokuments, "" wenn unbekannt."""
    return _geltend(doc_id)[0]


def compute_document_hash(doc_id: str) -> str:
    """SHA-256 of the German (authoritative) document text."""
    text = _geltend(doc_id)[1]
    return hashlib.sha256(text).hexdigest() if text else ""


def get_document_text(doc_id: str, lang: str = "de") -> str:
    """Read Markdown text (Deutsch — die einzige gepflegte Fassung)."""
    return _geltend(doc_id)[1].decode("utf-8")


def document_title(doc_id: str, lang: str = "de") -> str:
    """Anzeigetitel eines Rechtstexts — die ERSTE Markdown-Überschrift (# …) des
    Dokuments. Eine Quelle: so stimmen Liste, Viewer-Überschrift und PDF immer mit
    dem überein, was IM Dokument steht. Fallback auf label_de bzw. die doc_id."""
    text = get_document_text(doc_id, lang)
    for zeile in text.splitlines():
        z = zeile.strip()
        if z.startswith("# "):
            return z[2:].strip()
    doc = CURRENT_DOCUMENTS.get(doc_id) or {}
    return doc.get(f"label_{lang}", doc.get("label_de", doc_id))


def current_versions() -> dict:
    """Welche Fassung je Dokument gerade gilt.

    Für Gegenstellen, die die Dokumente selbst nicht haben und die Aktualität
    eines Zustimmungsbelegs sonst nicht beurteilen können — sie würden einen
    Beleg über eine überholte Fassung durchgehen lassen.
    """
    return {k: fassung(k) for k in CURRENT_DOCUMENTS}


def has_valid_consent(document_id: str) -> bool:
    """True if the current version + content hash has been accepted."""
    doc = CURRENT_DOCUMENTS.get(document_id)
    if not doc:
        return False
    version = fassung(document_id)
    h = compute_document_hash(document_id)
    if not h:
        return False
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT id FROM consents WHERE document_id=? AND version=? AND content_hash=? LIMIT 1",
                (document_id, version, h),
            ).fetchone()
            return row is not None
    except Exception as e:
        log.error("legal_consent.has_valid_consent: %s", e)
        return False


def context_consented(context: str) -> bool:
    """True if all documents required for this context have valid consent."""
    return all(has_valid_consent(d) for d in CONTEXT_DOCUMENTS.get(context, []))


def pending_reconsent() -> list[dict]:
    """Dokumente, denen früher zugestimmt wurde und deren aktuelle Fassung offen ist.

    Bewusst verschieden von „noch nie zugestimmt": Auf einem frisch aufgesetzten
    Gateway ist noch zu gar nichts zugestimmt worden — dort führen die Gates
    (CONTEXT_DOCUMENTS) durch die Erstzustimmung, ein Hinweis wäre dort nur Lärm.
    Er gehört genau dorthin (seit v1.10.86 als Aufgabe im Sammelpunkt,
    `abnahme._vertragsbedingungen`), wo eine bestehende Zustimmung durch eine
    Textänderung ungültig geworden ist und der Betreiber sonst erst beim
    nächsten kostenpflichtigen Vorgang darüber stolpert.

    Rückgabe je Dokument: doc_id, Bezeichnungen, aktuelle Version und Prüfsumme
    sowie Version und Zeitpunkt der zuletzt erteilten Zustimmung.
    """
    try:
        return offene_fassungen()
    except Exception as e:
        log.error("legal_consent.pending_reconsent: %s", e)
        return []


def offene_fassungen() -> list[dict]:
    """Wie `pending_reconsent()`, aber ein Lesefehler wird geworfen statt zu
    einer leeren Liste. Für die Abnahme: Dort hiesse „leer“ sonst „zugestimmt“."""
    offen: list[dict] = []
    with _conn() as c:
        for doc_id, doc in CURRENT_DOCUMENTS.items():
            if doc.get("no_consent_required"):
                continue
            h = compute_document_hash(doc_id)
            if not h:
                # Datei fehlt oder ist unlesbar. Kein Banner: der Betreiber
                # könnte ohnehin nichts zustimmen, und has_valid_consent()
                # sperrt die Gates bereits.
                continue
            if has_valid_consent(doc_id):
                continue
            frueher = c.execute(
                "SELECT version, accepted_at FROM consents WHERE document_id=? "
                "ORDER BY id DESC LIMIT 1", (doc_id,),
            ).fetchone()
            if not frueher:
                continue                      # nie zugestimmt → Sache der Gates
            offen.append({
                "doc_id": doc_id,
                "label_de": doc.get("label_de", doc_id),
                "version": fassung(doc_id),
                "content_hash": h,
                "previous_version": frueher["version"],
                "previous_accepted_at": frueher["accepted_at"],
            })
    import zert_bedingungen
    zert = zert_bedingungen.offen()          # der Text liegt am Hub, nicht in CURRENT_DOCUMENTS
    return offen + ([zert] if zert else [])


def neue_informationen() -> list[dict]:
    """Informationsdokumente (`neu_melden`), deren geltende Fassung noch niemand angesehen hat.

    Auf einer neuen Installation nichts: Dort gibt es keine frühere Fassung, die sich geändert hätte. Als neu gilt eine
    Installation, solange noch keinem Text zugestimmt wurde; mit der ersten Zustimmung gilt die Fassung dieses Tages
    als bekannt (record_consent). Ein Lesefehler wird geworfen."""
    neu = []
    with _conn() as c:
        if not c.execute("SELECT 1 FROM consents LIMIT 1").fetchone():
            return []
        for doc_id, doc in CURRENT_DOCUMENTS.items():
            if not doc.get("neu_melden") or has_valid_consent(doc_id) or not compute_document_hash(doc_id):
                continue
            neu.append({"doc_id": doc_id, "label_de": doc.get("label_de", doc_id), "version": fassung(doc_id),
                        "content_hash": compute_document_hash(doc_id), "nur_info": True})
    return neu


def record_consent(document_id: str, version: str, content_hash: str,
                   context: str = "", accepted_by: str = "") -> bool:
    """Append a consent record. Returns True on success. Bei Informationsdokumenten steht der Eintrag für „angesehen“."""
    try:
        with _conn() as c:
            if not c.execute("SELECT 1 FROM consents LIMIT 1").fetchone():
                for doc_id, doc in CURRENT_DOCUMENTS.items():
                    if doc.get("neu_melden") and doc_id != document_id:
                        c.execute("INSERT INTO consents (document_id, version, content_hash, context, accepted_by) "
                                  "VALUES (?,?,?,?,?)", (doc_id, fassung(doc_id), compute_document_hash(doc_id),
                                                         "bei Ersteinrichtung bekannt", ""))
            c.execute(
                "INSERT INTO consents (document_id, version, content_hash, context, accepted_by) "
                "VALUES (?,?,?,?,?)",
                (document_id, version, content_hash, context or "", (accepted_by or "")[:200]),
            )
            return True
    except Exception as e:
        log.error("legal_consent.record_consent: %s", e)
        return False


def consent_status_all() -> dict:
    """For each document: version, labels, accepted bool, accepted_at."""
    result: dict[str, dict] = {}
    for doc_id, doc in CURRENT_DOCUMENTS.items():
        version = fassung(doc_id)
        h = compute_document_hash(doc_id)
        accepted_at = None
        if h:
            try:
                with _conn() as c:
                    row = c.execute(
                        "SELECT accepted_at FROM consents "
                        "WHERE document_id=? AND version=? AND content_hash=? "
                        "ORDER BY id DESC LIMIT 1",
                        (doc_id, version, h),
                    ).fetchone()
                    if row:
                        accepted_at = row["accepted_at"]
            except Exception:
                pass
        result[doc_id] = {
            "version": version,
            "label_de": doc.get("label_de", doc_id),
            "title": document_title(doc_id),          # aus der Dokument-H1 (Liste == Ansicht)
            "accepted": accepted_at is not None,
            "accepted_at": accepted_at,
            "no_consent_required": doc.get("no_consent_required", False),
        }
    return result


def am_hub() -> str:
    """Welchen Stand der Zustimmungen der Hub zuletzt bestätigt hat (hub_client.belege_nachreichen), leer = keinen."""
    with _conn() as c:
        zeile = c.execute("SELECT stand FROM am_hub").fetchone()
    return zeile["stand"] if zeile else ""


def am_hub_merken(stand: str) -> None:
    with _conn() as c:
        c.execute("INSERT OR REPLACE INTO am_hub (id, stand) VALUES (1, ?)", (stand,))


def get_consent_receipts_for_hub() -> list[dict]:
    """Return structured consent records for all hub_connect documents.
    Called by hub_client.register() to bundle receipts with the registration payload.
    Returns [{doc_id, version, content_hash, accepted_at}] for each accepted document,
    empty list if any document is not yet accepted."""
    doc_ids = CONTEXT_DOCUMENTS.get("hub_connect", [])
    receipts: list[dict] = []
    try:
        with _conn() as c:
            for doc_id in doc_ids:
                doc = CURRENT_DOCUMENTS.get(doc_id)
                if not doc:
                    continue
                version = fassung(doc_id)
                h = compute_document_hash(doc_id)
                if not h:
                    continue
                row = c.execute(
                    "SELECT accepted_at FROM consents "
                    "WHERE document_id=? AND version=? AND content_hash=? "
                    "ORDER BY id ASC LIMIT 1",
                    (doc_id, version, h),
                ).fetchone()
                if row:
                    receipts.append({
                        "doc_id": doc_id,
                        "doc_version": version,
                        "doc_hash": h,
                        "accepted_at": row["accepted_at"],
                    })
    except Exception as e:
        log.error("legal_consent.get_consent_receipts_for_hub: %s", e)
    return receipts


def avv_beleg() -> dict | None:
    """Beleg der Zustimmung zur AVV (Diagnosepakete) in der AKTUELLEN Fassung —
    geht mit jedem Diagnosepaket an den Hub, der ihn gegen seine eigene Kopie
    prüft und zum Kunden ablegt. None, wenn (noch) nicht zugestimmt."""
    doc = CURRENT_DOCUMENTS.get("dpa")
    h = compute_document_hash("dpa")
    if not doc or not h:
        return None
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT accepted_at, accepted_by FROM consents "
                "WHERE document_id='dpa' AND version=? AND content_hash=? "
                "ORDER BY id DESC LIMIT 1", (fassung("dpa"), h)).fetchone()
    except Exception as e:                                   # noqa: BLE001
        log.error("legal_consent.avv_beleg: %s", e)
        return None
    if not row:
        return None
    return {"doc_id": "dpa", "doc_version": fassung("dpa"), "doc_hash": h,
            "accepted_at": row["accepted_at"], "accepted_by": row["accepted_by"] or ""}


def get_consent_history(limit: int = 200) -> list[dict]:
    """Recent consent records, newest first."""
    try:
        with _conn() as c:
            rows = c.execute(
                "SELECT document_id, version, context, accepted_at FROM consents "
                "ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
    except Exception as e:
        log.error("legal_consent.get_consent_history: %s", e)
        return []
