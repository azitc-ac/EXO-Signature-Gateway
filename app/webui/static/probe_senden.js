/* Senden-Prüfung (OnMessageSend): Darf der Handler den Nachrichtentext ändern?
 *
 * Eigenes Diagnose-Add-in (addin_probe.py). Beim Senden
 * werden vier Wege nacheinander ausprobiert, je mit einer eigenen Markierung,
 * und der Text danach zurückgelesen:
 *   SET      body.setAsync        (ganzer Text, alter Text + Markierung)
 *   SIG      body.setSignatureAsync
 *   PREPEND  body.prependAsync
 *   SEL      body.setSelectedDataAsync
 * Zuerst wird das Format des Entwurfs gelesen (getTypeAsync): Nur-Text-Entwürfe
 * bekommen Text-Coercion und Markierungen ohne HTML, HTML-Entwürfe Html.
 * Steht im Betreff „nur-sig“, läuft NUR setSignatureAsync (Betriebsart nur-sig)
 * und das Ergebnis enthält einen Befund des Textes davor und danach (Anzahl der
 * Add-in-Kennungen, Lage der Markierung zum Zitat): Das belegt, ob der eine
 * Aufruf die Signatur des Verfassen-Add-ins ersetzt oder anhängt.
 * Das Ergebnis geht samt Client-Kennung an das Gateway (Protokollzeile
 * „Senden-Prüfung“). Die Nachricht wird immer gesendet (allowEvent: true).
 * Eine einzige Datei, ohne Importe (Classic Outlook).
 */
/* global Office, EXO_PROBE */
(function () {
  'use strict';
  var SCHRITT_MS = 2000;     // je Schritt; Handler bleibt unter fünf Sekunden

  function client() {
    var d = {};
    try {
      var k = Office.context.diagnostics;
      d = { host: String(k.hostName || ''), version: String(k.hostVersion || ''),
            plattform: String(k.platform || '') };
    } catch (e) { d = { host: '?', version: '?', plattform: '?' }; }
    var sets = {};
    ['1.8', '1.9', '1.10', '1.12', '1.13', '1.14', '1.15'].forEach(function (v) {
      try { sets[v] = Office.context.requirements.isSetSupported('Mailbox', v); } catch (e) { sets[v] = null; }
    });
    d.mailbox = sets;
    return d;
  }

  function melden(daten, fertig) {
    var erledigt = false;
    function ende() { if (!erledigt) { erledigt = true; fertig && fertig(); } }
    try {
      var x = new XMLHttpRequest();
      x.open('POST', EXO_PROBE.api, true);
      x.setRequestHeader('Content-Type', 'text/plain');
      x.timeout = 2500;
      x.onloadend = ende;
      x.send(JSON.stringify(daten));
    } catch (e) { ende(); }
  }

  // Ein Schritt mit Zeitgrenze: liefert immer ein Ergebnisobjekt.
  function schritt(weg, tun) {
    return new Promise(function (ok) {
      var fertig = false;
      function ab(r) { if (!fertig) { fertig = true; clearTimeout(t); ok(r); } }
      var t = setTimeout(function () { ab({ weg: weg, ok: false, fehler: 'Zeitüberschreitung' }); }, SCHRITT_MS);
      try { tun(ab); } catch (e) {
        ab({ weg: weg, ok: false, fehler: 'Ausnahme: ' + String((e && e.message) || e).slice(0, 80) });
      }
    });
  }

  var coercion = null;   // Text oder Html — nach getTypeAsync gesetzt

  function lesen(cb) {
    Office.context.mailbox.item.body.getAsync(coercion || Office.CoercionType.Html, function (r) {
      cb(r.status === Office.AsyncResultStatus.Succeeded ? String(r.value) : null);
    });
  }

  function zaehlen(text, nadel) {
    var n = 0, i = -1;
    while ((i = text.indexOf(nadel, i + 1)) >= 0) n++;
    return n;
  }

  // Befund über den gelesenen Text: nur Zahlen, nichts Inhaltliches.
  function befund(text, marke) {
    if (text === null) return null;
    var zitat = [text.indexOf('divRplyFwdMsg'), text.indexOf('<blockquote'), text.indexOf('appendonsend')]
      .filter(function (p) { return p >= 0; });
    var pos = marke ? text.indexOf(marke) : -1;
    return { laenge: text.length, exoId: zaehlen(text, 'id="exo-sig-s"'),
             exoStart: zaehlen(text, 'exo-sig-start'), markePos: pos,
             zitatPos: zitat.length ? Math.min.apply(null, zitat) : -1,
             markeAmEnde: pos >= 0 && pos >= text.length - 400 };
  }

  function formatLesen(cb) {
    try {
      Office.context.mailbox.item.body.getTypeAsync(function (r) {
        cb(r.status === Office.AsyncResultStatus.Succeeded ? String(r.value) : '?');
      });
    } catch (e) { cb('?'); }
  }

  function betreffLesen(cb) {
    try {
      Office.context.mailbox.item.subject.getAsync(function (r) {
        cb(r.status === Office.AsyncResultStatus.Succeeded ? String(r.value) : '');
      });
    } catch (e) { cb(''); }
  }

  // Aufruf `schreiben(cb)` ändert den Text; danach zurücklesen und die Markierung suchen.
  function weg(name, marke, schreiben) {
    return schritt(name, function (ab) {
      schreiben(function (r) {
        var gut = r.status === Office.AsyncResultStatus.Succeeded;
        var code = gut ? '' : String((r.error && (r.error.code + ' ' + r.error.message)) || 'Fehler').slice(0, 100);
        lesen(function (html) {
          ab({ weg: name, ok: gut, fehler: code, zurueckgelesen: html === null ? null : html.indexOf(marke) >= 0,
               danach: befund(html, marke) });
        });
      });
    });
  }

  function beimSenden(event) {
    var t0 = Date.now();
    var item = Office.context.mailbox.item;
    var marke = 'PROBE-' + new Date().toISOString().replace(/[-:.TZ]/g, '').slice(0, 14);
    var erg = { marke: marke, client: client(), schritte: [] };
    var fertigGemeldet = false;
    function beenden() {
      if (fertigGemeldet) return;
      fertigGemeldet = true;
      erg.dauer_ms = Date.now() - t0;
      erg.phase = 'ende';
      melden(erg, function () { event.completed({ allowEvent: true }); });
    }
    try {
      melden({ marke: marke, client: erg.client, phase: 'start' });
      formatLesen(function (typ) {
        erg.typ = typ;
        coercion = typ === 'text' ? Office.CoercionType.Text : Office.CoercionType.Html;
        var text = typ === 'text';
        var opt = { coercionType: coercion };
        // Markierung: bei Text ohne HTML, mit Zeilenumbruch davor und danach.
        function m(zusatz) { return text ? '\n' + marke + '-' + zusatz + '\n' : '<p>' + marke + '-' + zusatz + '</p>'; }
        betreffLesen(function (betreff) {
          var nurSig = /nur-sig/i.test(betreff);
          erg.modus = nurSig ? 'nur-sig' : 'alle';
          lesen(function (alt) {
            var vorher = befund(alt, null);
            var kette = nurSig
              ? weg('SIG', marke + '-SIG', function (cb) { item.body.setSignatureAsync(m('SIG'), opt, cb); })
                  .then(function (r) { r.vorher = vorher; erg.schritte.push(r); })
              : weg('SET', marke + '-SET', function (cb) {
                  item.body.setAsync(text ? (alt || '') + m('SET') : (alt || '') + m('SET'), opt, cb);
                }).then(function (r) {
                  erg.schritte.push(r);
                  return weg('SIG', marke + '-SIG', function (cb) { item.body.setSignatureAsync(m('SIG'), opt, cb); });
                }).then(function (r) {
                  erg.schritte.push(r);
                  return weg('PREPEND', marke + '-PREPEND', function (cb) { item.body.prependAsync(m('PREPEND'), opt, cb); });
                }).then(function (r) {
                  erg.schritte.push(r);
                  return weg('SEL', marke + '-SEL', function (cb) { item.body.setSelectedDataAsync(m('SEL'), opt, cb); });
                }).then(function (r) { erg.schritte.push(r); });
            kette.then(beenden, function () { erg.fehler = 'Kette abgebrochen'; beenden(); });
          });
        });
      });
      // Notbremse: nie länger als vier Sekunden im Handler.
      setTimeout(function () { erg.fehler = erg.fehler || 'Zeitgrenze'; beenden(); }, 4000);
    } catch (e) {
      erg.fehler = 'Ausnahme: ' + String((e && e.message) || e).slice(0, 100);
      beenden();
    }
  }

  if (Office.onReady) Office.onReady(function () {});
  Office.actions.associate('beimSenden', beimSenden);
})();
