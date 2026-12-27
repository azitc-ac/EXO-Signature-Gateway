// Anzeigename einer Vorlage. Die Standardvorlage heißt intern „default“
// (gespeichert in Zuordnungen, Richtlinien, Sicherungen) und in der Oberfläche
// „Standard“. Python-Gegenstück: signature_engine.anzeigename — beide hält
// tests/test_vorlage_standard_anzeige.py deckungsgleich.
function vorlageAnzeige(name) {
  return name === 'default' ? 'Standard' : (name || '');
}

// Dateiname zu einem frei eingetippten Vorlagennamen: „Grüße Büro Wien“ →
// „Gruesse_Buero_Wien“. Nur für NEUE Namen. Python-Gegenstück:
// webui/routen/vorlagen._neuer_name, deckungsgleich gehalten von tests/test_ui_b_fehler.py.
function vorlagenDateiname(name) {
  const UMSCHRIFT = {'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'Ä': 'Ae', 'Ö': 'Oe', 'Ü': 'Ue', 'ß': 'ss', 'ẞ': 'SS'};
  return String(name || '').normalize('NFC').replace(/[äöüÄÖÜßẞ]/g, z => UMSCHRIFT[z])
    .normalize('NFD').replace(/[^a-zA-Z0-9_\-\s]/g, '').trim().replace(/\s+/g, '_')
    .replace(/^[-_]+|[-_]+$/g, '');
}

// Name einer Vorlage auf den Seiten für Mitarbeiter: „Mit_Logo“ → „Mit Logo“. Die mitgelieferte „Minimal“ heißt dort
// „Nur Name“, weil das sagt, was unter der Mail steht. Gespeichert und in der Verwaltung bleibt der Dateiname.
function vorlageFuerMitarbeiter(name) {
  return name === 'Minimal' ? 'Nur Name' : vorlageAnzeige(name).replace(/_/g, ' ');
}
