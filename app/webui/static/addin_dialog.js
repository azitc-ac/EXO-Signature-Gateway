// Anmeldefenster der Add-ins: der Rückfall, wenn die stille Anmeldung (addin_anmeldung.js)
// scheitert — Cloud-Konto ohne NAA, fehlende Zustimmung. Nur für Aufgabenbereiche: In Ereignis-
// Handlern gibt es keinen Dialog. Die Anmeldeseite (/addin/auth-complete) reicht das signierte
// Sitzungsmerkmal per messageParent zurück; es geht danach als Kopf X-Addin-Session ans Gateway
// (der Keks des Dialogs wird nicht zuverlässig mit dem Aufgabenbereich geteilt).
/* global Office */
var ExoDialog = (function () {
  'use strict';
  function verfuegbar() {
    try { return !!(Office.context.ui && Office.context.ui.displayDialogAsync); } catch (e) { return false; }
  }
  // → Promise<Sitzungsmerkmal>; Ablehnung {code, message}. promptBeforeOpen bleibt beim Standard:
  // Outlook im Web zeigt dann seinen „Zulassen“-Hinweis, dessen Klick das Fenster erlaubt.
  function anmelden() {
    return new Promise(function (ok, fehler) {
      var url = window.location.origin + '/auth/login/microsoft?next=' + encodeURIComponent('/addin/auth-complete');
      Office.context.ui.displayDialogAsync(url, { height: 60, width: 30 }, function (res) {
        if (res.status !== Office.AsyncResultStatus.Succeeded) {
          fehler({ code: res.error && res.error.code, message: (res.error && res.error.message) || 'Fenster nicht geöffnet' });
          return;
        }
        var dlg = res.value, fertig = false;
        dlg.addEventHandler(Office.EventType.DialogMessageReceived, function (arg) {
          var antwort = {};
          try { antwort = JSON.parse(arg.message || '{}'); } catch (e) { /* unten abgelehnt */ }
          fertig = true;
          try { dlg.close(); } catch (e) { /* schon zu */ }
          if (antwort.status === 'ok' && antwort.token) ok(antwort.token);
          else fehler({ message: 'Anmeldung nicht abgeschlossen' });
        });
        dlg.addEventHandler(Office.EventType.DialogEventReceived, function () {
          if (!fertig) { fertig = true; fehler({ message: 'Anmeldefenster geschlossen' }); }
        });
      });
    });
  }
  return { verfuegbar: verfuegbar, anmelden: anmelden };
}());
