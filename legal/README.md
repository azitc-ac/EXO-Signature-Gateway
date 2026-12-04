# legal/ — Rechtliche Dokumente

Dieses Verzeichnis enthält die rechtlich verbindlichen Dokumente des EXO Signature Gateway
und EXO Signature Hub — **ausschließlich auf Deutsch** (die deutschen Fassungen sind
maßgeblich; frühere englische Übersetzungen wurden entfernt).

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

**Einzige Quelle ist `CURRENT_DOCUMENTS` in `app/legal_consent.py`.** Dort stehen
Version, Anzeigename, Dateiname und — über `no_consent_required` —
ob das Dokument zustimmungspflichtig ist.

Eine Tabelle der Fassungen steht hier bewusst nicht: Sie müsste von Hand
nachgezogen werden und könnte vom Code abweichen.

Abgeleitete Formen, beide erzeugt und nicht gepflegt:

* `legal/index.json` — maschinenlesbar; der Hub liest sie und leitet daraus ab,
  was er unter `/legal/…` öffentlich ausliefert.
* die Kopie für den Hub unter `legal/`.

Beides erzeugt `python3 tools/legal-sync-check.py --fix`. Ohne `--fix` meldet das
Skript Abweichungen und beendet sich mit Exit-Code 1; es läuft in der Hub-CI.
`tests/test_legal_index.py` prüft zusätzlich im Gateway, dass `index.json` und
Registry sich decken und jede genannte Datei existiert.
