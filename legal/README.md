# legal/ — Rechtliche Dokumente

Dieses Verzeichnis enthält die rechtlich verbindlichen Dokumente des EXO Signature Gateway
und EXO Signature Hub — **ausschließlich auf Deutsch** (die deutschen Fassungen sind
maßgeblich).

---

## Zweck der Dokumente

| Dokument | Kurzname | Wann akzeptiert |
|---|---|---|
| Hub-Nutzungsbedingungen | `hub-terms` | Vor Herstellung der Hub-Verbindung (Gate A) |
| Lizenzbedingungen-Ergänzung | `license-supplement` | Vor Herstellung der Hub-Verbindung (Gate A) |
| Zahlungsbedingungen Rechnung | `payment-invoice` | Bei Antrag auf Rechnungskauf (Gate B) |
| Preisliste | `price-list` | Informationsdokument, keine explizite Zustimmung erforderlich |

---

## Versionierungsregeln (Semantische Versionierung)

```
MAJOR.MINOR
```

- **Major-Bump** (z. B. 1.0 → 2.0): Inhaltliche Änderung von Pflichten,
  Haftung oder wesentlichen Nutzungsrechten.

- **Minor-Bump** (z. B. 1.0 → 1.1): Klarstellungen, redaktionelle Korrekturen,
  Ergänzungen ohne Pflichtenänderung.

⚠️ **Die Höhe des Sprungs entscheidet NICHT darüber, ob erneut zugestimmt werden
muss — jede Textänderung tut das.** `has_valid_consent()` prüft Dokument-ID,
Version *und* die SHA-256-Prüfsumme des Dokumententexts; schon eine korrigierte
Tippfehlerstelle erzeugt eine neue Prüfsumme und macht die bisherige Zustimmung
ungültig. Einen Pfad „Minor-Bump ohne erneute Zustimmung" gibt es im Code nicht.

Das ist gewollt: Ziffer 13.3 der Nutzungsbedingungen kennt weder Frist noch
Zustimmungsfiktion. Änderungen werden wirksam, wenn der Kunde ihnen zustimmt.
Bis dahin gilt die bisherige Fassung fort und es können keine neuen
kostenpflichtigen Leistungen bezogen werden; der Mailfluss läuft unverändert
weiter.

Dokumente werden versioniert abgelegt (z. B. `hub-nutzungsbedingungen-v2.3.md`).
Abgelöste Fassungen bleiben über die Git-Historie zugänglich.

---

## Aktuelle Versionen

**Maßgeblich ist der EXO Signature Hub.** Angebundene Gateways fragen dort ab,
welche Fassung gilt, und zeigen deren Text (`app/rechtstexte.py`). Hier liegt der
Stand der Auslieferung als Rückfall: für die Zustimmung vor der Anbindung und für
Gateways ohne Anbindung.

`CURRENT_DOCUMENTS` in `app/legal_consent.py` nennt zu diesem Stand Fassung,
Anzeigename, Dateiname und ob ein Dokument zustimmungspflichtig ist.

Eine Tabelle der Fassungen steht hier bewusst nicht: Sie müsste von Hand
nachgezogen werden und könnte abweichen. `tools/legal-sync-check.py` vergleicht
den Rückfall mit der Quelle und übernimmt mit `--fix` neue Fassungen.
