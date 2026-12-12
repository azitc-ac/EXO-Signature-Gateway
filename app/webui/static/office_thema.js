// Hell/Dunkel aus dem Design von Outlook — die EINE Auswertung für alle Seiten im Fensterbereich
// (addin_thema.js, /self). Outlook meldet keine Namen, nur Farben; isDarkTheme gibt es dort nicht.
(function () {
  'use strict';
  // 'dark' | 'light' | null (keine gültige Farbe) aus der Hintergrundfarbe, die Outlook meldet.
  window.exoThemaAusOffice = function () {
    try {
      var f = String((Office.context.officeTheme || {}).bodyBackgroundColor || '').replace('#', '');
      if (!/^[0-9a-f]{6}$/i.test(f)) return null;
      var hell = (parseInt(f.substr(0, 2), 16) * 299 + parseInt(f.substr(2, 2), 16) * 587
                  + parseInt(f.substr(4, 2), 16) * 114) / 1000;
      return hell < 128 ? 'dark' : 'light';
    } catch (e) { return null; }       // ohne Office-Design bleibt das System maßgeblich
  };
}());
