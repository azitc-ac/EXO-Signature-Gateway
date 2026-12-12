// Aufgabenbereich „S/MIME-Optionen“: drei Schalter, jeder speichert sofort (reiner Schalter ohne
// Begleitfeld) und meldet am Ort, ob es gewirkt hat. Anmeldung wie der Handler (ExoAnmeldung).
// Läuft nach senden_laufzeit.js; EXO_SENDEN.optionen ist die Adresse der Optionen-Route.
(function () {
  'use strict';
  var _weg = null;
  function weg() { return _weg || (_weg = ExoAnmeldung.erstelle(EXO_SENDEN)); }
  var NAMEN = ['signieren', 'zertifikatshinweis'];

  function el(id) { return document.getElementById(id); }
  function meldung(id, text, zustand) {
    var m = el('m-' + id);
    if (!m) return;
    m.textContent = text || '';
    m.setAttribute('data-zustand', zustand || '');
  }
  function status(text, zustand, technisch) {
    var s = el('status');
    s.textContent = text || '';
    s.setAttribute('data-zustand', zustand || '');
    el('details-text').textContent = technisch || '';
    el('details').style.display = technisch ? '' : 'none';
  }
  // Das Technische kommt ins Gateway-Protokoll (wie beim Handler), nicht in den Haupttext.
  function melden(text) {
    try {
      var plattform = '';
      try { plattform = String(Office.context.diagnostics.platform || ''); } catch (e) { /* leer */ }
      fetch(EXO_SENDEN.meldung, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ quelle: 'optionen', text: String(text).slice(0, 300), client: plattform }) })
        .catch(function () { /* Beiwerk */ });
    } catch (e) { /* Beiwerk */ }
  }

  function aufrufen(methode, koerper) {
    return weg().anmeldung().then(function (a) {
      if (!a) throw new Error('Nicht angemeldet');
      var kopf = weg().kopf(a);
      var opt = { method: methode, headers: kopf };
      if (koerper) { kopf['Content-Type'] = 'application/json'; opt.body = JSON.stringify(koerper); }
      return fetch(EXO_SENDEN.optionen, opt);
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) {
        if (!r.ok) { var e = new Error(d.detail || ('Fehler ' + r.status)); e.http = r.status; throw e; }
        return d;
      });
    });
  }

  function zeigen(d) {
    status('', '');
    el('aus-hinweis').style.display = d.aktiv ? 'none' : '';
    el('rahmen').style.display = d.aktiv ? '' : 'none';
    NAMEN.forEach(function (n) {
      var o = d.optionen[n], k = el('o-' + n);
      k.checked = !!o.wert;
      k.disabled = !d.aktiv || !o.aenderbar;
      el('z-' + n).style.display = (d.aktiv && !o.aenderbar) ? '' : 'none';
    });
    el('o-verschluesseln').checked = false;
    el('o-verschluesseln').disabled = true;
    el('t-verschluesseln').textContent = (d.optionen.verschluesseln || {}).hinweis || '';
  }

  function schalten(name) {
    var k = el('o-' + name), wert = k.checked, koerper = {};
    koerper[name] = wert;
    k.disabled = true;
    meldung(name, 'Speichere …', 'laeuft');
    aufrufen('POST', koerper).then(function (d) {
      zeigen(d);
      meldung(name, 'Gespeichert.', 'ok');
    }, function (e) {
      k.checked = !wert;
      k.disabled = false;
      meldung(name, e.http === 403 ? 'Dein Administrator hat das nicht freigegeben.' : 'Nicht gespeichert: ' + e.message, 'fehler');
    });
  }

  NAMEN.forEach(function (n) { el('o-' + n).addEventListener('change', function () { schalten(n); }); });

  function start() {
    status('Lade …', 'laeuft');
    aufrufen('GET').then(function (d) { status('', ''); zeigen(d); },
      function (e) {
        // Weder Schalter noch Aus-Satz: Die Vorgabewerte wären nicht die echten.
        status('Deine Einstellungen konnten gerade nicht geladen werden. Schließe den Bereich und öffne ihn erneut.',
               'fehler', e.message);
        melden('Optionen laden: ' + e.message);
      });
  }
  window.exoOptionenZeigen = zeigen;           // für die Durchsicht der Zustände ohne Outlook
  window.exoOptionenStatus = status;
  window.exoOptionenStart = start;
  if (typeof Office !== 'undefined' && Office.onReady) {
    Office.onReady(function () { if (window.exoThemaOffice) window.exoThemaOffice(); start(); });
  }
})();
