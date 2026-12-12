// Hell/Dunkel für die Aufgabenbereiche der Add-ins (Outlook-Fensterbereich).
// Rangfolge wie in /self: eigene Wahl (exo-theme) → Design von Outlook → System/Browser.
// Outlook meldet keine Namen, nur Farben (Office.context.officeTheme, Mailbox 1.14; isDarkTheme
// gibt es in Outlook nicht): dunkel, wenn der Hintergrund dunkel ist. Fehlt officeTheme (Handy,
// ältere Clients), bleibt das System maßgeblich.
// Benötigt office_thema.js (davor eingebunden).
(function () {
  'use strict';
  var wurzel = document.documentElement;
  var eigeneWahl = null;
  try { var w = localStorage.getItem('exo-theme'); if (w === 'dark' || w === 'light') eigeneWahl = w; } catch (e) { /* egal */ }
  var hostHatDesign = false;

  function setzen(t) { wurzel.setAttribute('data-theme', t); }
  function system() {
    return window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  setzen(eigeneWahl || system());

  // Nach Office.onReady aufrufen.
  window.exoThemaOffice = function () {
    var t = window.exoThemaAusOffice();
    if (!t) return;
    hostHatDesign = true;
    if (!eigeneWahl) setzen(t);
  };
  try {
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) {
      if (!eigeneWahl && !hostHatDesign) setzen(e.matches ? 'dark' : 'light');
    });
  } catch (e) { /* alte WebViews: dann gilt der Stand beim Laden */ }
}());
