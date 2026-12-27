// Aufgabenbereich „S/MIME-Optionen“: fünf Schalter und ein Sammelschalter für die Hinweise, jeder speichert sofort (reiner Schalter ohne
// Begleitfeld) und meldet am Ort, ob es gewirkt hat. Anmeldung wie der Handler (ExoAnmeldung).
// Läuft nach senden_laufzeit.js; EXO_SENDEN.optionen ist die Adresse der Optionen-Route.
(function () {
  'use strict';
  var _weg = null;
  function weg() { return _weg || (_weg = ExoAnmeldung.erstelle(EXO_SENDEN)); }
  var NAMEN = ['signieren', 'verschluesseln', 'zertifikatshinweis', 'hinweis_art', 'hinweis_ohne'];

  var _optionen = {};

  function el(id) { return document.getElementById(id); }
  function meldung(id, text, zustand) {
    var m = el('m-' + id);
    if (!m) return;
    m.textContent = text || '';
    m.setAttribute('data-zustand', zustand || '');
  }
  function status(text, zustand, technisch, knopf) {
    var s = el('status');
    el('anmelden').style.display = knopf ? '' : 'none';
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

  // Rückfall ohne stille Anmeldung: das Sitzungsmerkmal aus dem Anmeldefenster (gleicher Speicherplatz
  // wie /self und der Verfassen-Aufgabenbereich).
  var SITZUNG = 'exo_addin_session';
  function sitzung() { try { return localStorage.getItem(SITZUNG) || ''; } catch (e) { return ''; } }
  function sitzungMerken(wert) {
    try { if (wert) localStorage.setItem(SITZUNG, wert); else localStorage.removeItem(SITZUNG); }
    catch (e) { /* dann gilt es nur für diesen Aufruf */ }
  }

  // Kopf der Anmeldung: still (NAA bzw. Exchange-Identität), sonst das gemerkte Sitzungsmerkmal.
  // Beides fehlt: Ablehnung mit `anmeldung = true` — dann bietet die Seite den Anmelden-Knopf an.
  function kopfHolen() {
    return weg().anmeldung().then(function (a) {
      if (!a) throw new Error('Nicht angemeldet');
      return weg().kopf(a);
    }).catch(function (e) {
      var s = sitzung();
      if (s) return { 'X-Addin-Session': s };
      e.anmeldung = true;
      throw e;
    });
  }

  function aufrufen(methode, koerper) {
    return kopfHolen().then(function (kopf) {
      var opt = { method: methode, headers: kopf };
      if (koerper) { kopf['Content-Type'] = 'application/json'; opt.body = JSON.stringify(koerper); }
      return fetch(EXO_SENDEN.optionen, opt);
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) {
        if (!r.ok) {
          var e = new Error(d.detail || ('Fehler ' + r.status));
          e.http = r.status;
          if (r.status === 401 && sitzung()) { sitzungMerken(''); e.anmeldung = true; }   // Merkmal abgelaufen
          throw e;
        }
        return d;
      });
    });
  }

  function anmelden() {
    status('Anmeldefenster geöffnet …', 'laeuft');
    el('anmelden').style.display = 'none';
    ExoDialog.anmelden().then(function (t) {
      sitzungMerken(t);
      status('Lade …', 'laeuft');
      start();
    }, function (e) {
      status('Die Anmeldung wurde nicht abgeschlossen. Versuche es noch einmal.', 'fehler',
             (e && e.message) || '', true);
    });
  }

  function zeigen(d) {
    status('', '');
    el('aus-hinweis').style.display = d.aktiv ? 'none' : '';
    el('rahmen').style.display = d.aktiv ? '' : 'none';
    NAMEN.forEach(function (n) {
      var o = d.optionen[n] || {}, k = el('o-' + n);
      k.checked = !!o.wert;
      k.disabled = !d.aktiv || !o.aenderbar;
      var fest = el('z-' + n);
      if (fest) fest.style.display = (d.aktiv && !o.aenderbar) ? '' : 'none';
    });
    _optionen = d.optionen;
    hinweiseZeigen(d.aktiv);
    // Alle Mails verschlüsseln: ohne Versand über Link und Code nicht wählbar, dann fehlt die Zeile. Eingeschaltet
    // steht die gelbe Achtung-Zeile darunter.
    var v = d.optionen.verschluesseln || {}, t = el('t-verschluesseln');
    el('r-verschluesseln').style.display = v.aenderbar ? '' : 'none';
    t.className = v.wert ? 'warnung' : 'erklaerung';
    t.textContent = v.wert ? (v.hinweis || '') : 'Nur einschalten, wenn jede Mail nach außen verschlüsselt werden soll. Mails nur an Kollegen gehen normal.';
  }

  function hinweiseZeigen(aktiv) { hinweisSchalterZeigen(el('o-hinweise'), el('t-hinweise'), _optionen, aktiv); }
  function hinweiseSchalten() {
    var k = el('o-hinweise'), koerper = {};
    hinweiseAenderbar(_optionen).forEach(function (n) { koerper[n] = k.checked; });
    speichern('hinweise', koerper, function () { hinweiseZeigen(true); });
  }

  function schalten(name) {
    var k = el('o-' + name), wert = k.checked, koerper = {};
    koerper[name] = wert;
    speichern(name, koerper, function () { k.checked = !wert; k.disabled = false; });
  }

  // `zurueck` stellt nach einem Fehler die Anzeige auf den Stand des Servers.
  function speichern(name, koerper, zurueck) {
    var an = el('o-' + name).checked;
    el('o-' + name).disabled = true;
    meldung(name, 'Speichere …', 'laeuft');
    aufrufen('POST', koerper).then(function (d) {
      zeigen(d);
      NAMEN.concat('hinweise').forEach(function (n) {
        if (n !== name && el('m-' + n).getAttribute('data-zustand') === 'ok') meldung(n, '');
      });
      meldung(name, gespeichertMeldung(an), 'ok');
    }, function (e) {
      zurueck();
      meldung(name, e.http === 403 ? 'Deine IT hat das nicht freigegeben.' : 'Nicht gespeichert: ' + e.message, 'fehler');
    });
  }

  NAMEN.forEach(function (n) {
    el('o-' + n).addEventListener('change', function () {
      if (n === 'verschluesseln' && this.checked) {
        einschaltenBestaetigen(this, el('m-' + n), verschluesselnFrage(_optionen[n]), function () { schalten(n); });
        return;
      }
      schalten(n);
    });
  });
  el('o-hinweise').addEventListener('change', hinweiseSchalten);
  el('anmelden').addEventListener('click', anmelden);

  // „Info“ unten: Fassung dieses Add-ins in Outlook, mit derselben Anmeldung. Fehlt der Baustein, läuft alles andere weiter.
  var info = window.ExoInfo ? ExoInfo.einsetzen(el('info'), 'senden', kopfHolen) : null;

  function start() {
    if (info) info.laden();
    status('Lade …', 'laeuft');
    aufrufen('GET').then(function (d) { status('', ''); zeigen(d); },
      function (e) {
        melden('Optionen laden: ' + e.message);
        // Weder Schalter noch Aus-Satz: Die Vorgabewerte wären nicht die echten.
        if (e.anmeldung && ExoDialog.verfuegbar()) {
          status('Zum Laden deiner Einstellungen musst du dich einmal anmelden.', 'fehler', e.message, true);
          return;
        }
        status('Deine Einstellungen konnten gerade nicht geladen werden. Schließe den Bereich und öffne ihn erneut.',
               'fehler', e.message);
      });
  }
  window.exoOptionenZeigen = zeigen;           // für die Durchsicht der Zustände ohne Outlook
  window.exoOptionenStatus = status;
  window.exoOptionenStart = start;
  if (typeof Office !== 'undefined' && Office.onReady) {
    Office.onReady(function () { if (window.exoThemaOffice) window.exoThemaOffice(); start(); });
  }
})();
