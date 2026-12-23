// Bereich „Info“ am Ende eines Aufgabenbereichs: Ist das Add-in in diesem Outlook aktuell? EIN Baustein für alle
// Aufgabenbereiche (Aussehen: addin_info.css, Daten und Sätze: routen/addin_info.py).
//   var info = ExoInfo.einsetzen(element, 'verfassen' | 'senden', kopf);
//   info.laden();        nach der Anmeldung (auch erneut)
//   info.abgemeldet();   Anzeige leeren
// `kopf()` liefert die Kopfzeilen der Anmeldung des Aufgabenbereichs, direkt oder als Promise; eine Ablehnung mit
// `anmeldung = true` heißt „nicht angemeldet“. Nichts hier wirft: Der übrige Aufgabenbereich läuft weiter.
/* global Office */
var ExoInfo = (function () {
  'use strict';
  var GRENZE_MS = 15000;
  // Was Office.context.diagnostics.platform nennen kann. Alles andere: Das benutzte Outlook ist nicht bestimmbar.
  var BEKANNT = ['PC', 'Mac', 'OfficeOnline', 'iOS', 'Android'];
  // Ist es nicht bestimmbar, zeigt der Kopf den Zustand, der am ehesten etwas zu tun gibt.
  var RANG = ['veraltet', 'seit_update', 'neuer', 'aktuell'];

  function knoten(art, klasse, text) {
    var k = document.createElement(art);
    if (klasse) k.className = klasse;
    if (text) k.textContent = text;
    return k;
  }

  function plattform() {
    try { return String(Office.context.diagnostics.platform || ''); } catch (e) { return ''; }
  }

  // → { zeile } das benutzte Outlook, { fehlt: true } es hat sich nicht gemeldet, {} nicht bestimmbar.
  // Meldet sich auch eine Testkopie des Add-ins, ist offen, zu welcher von beiden dieser Bereich gehört.
  function benutztes(outlooks) {
    var p = plattform(), zeile = null, test = false;
    outlooks.forEach(function (o) {
      if (o.client === p) zeile = o;
      if (o.client === p + '-test') test = true;
    });
    if (BEKANNT.indexOf(p) === -1 || test) return {};
    return zeile ? { zeile: zeile } : { fehlt: true };
  }

  function einsetzen(ziel, art, kopf) {
    var lauf = 0, gescheitert = false;
    var rahmen = knoten('details', 'exo-info'), titel = knoten('summary', '', 'Info');
    var zustand = knoten('span', 'exo-info-kopf'), inhalt = knoten('div', 'exo-info-inhalt');
    titel.appendChild(zustand);
    rahmen.appendChild(titel);
    rahmen.appendChild(inhalt);
    ziel.appendChild(rahmen);

    function zeigen(text, lage, teile) {
      zustand.textContent = text ? ': ' + text : '';
      zustand.setAttribute('data-zustand', lage);
      inhalt.textContent = '';
      teile.forEach(function (t) { inhalt.appendChild(t); });
    }
    function satz(text, lage) {
      var s = knoten('div', 'exo-info-satz', text);
      s.setAttribute('data-zustand', lage);
      return s;
    }

    function daten(d) {
      var hier = benutztes(d.outlooks), teile = [];
      var massgeblich = hier.zeile || (hier.fehlt ? null : d.outlooks.slice().sort(function (a, b) {
        return RANG.indexOf(a.lage) - RANG.indexOf(b.lage);
      })[0]);
      if (!massgeblich) teile.push(satz(d.ohne_meldung, 'ohne'));
      d.outlooks.slice().sort(function (a, b) { return (b === hier.zeile) - (a === hier.zeile); }).forEach(function (o) {
        var z = knoten('div', 'exo-info-outlook'), name = knoten('div', 'exo-info-name', 'Outlook (' + o.name + ')');
        if (o === hier.zeile) name.appendChild(knoten('span', 'exo-info-hier', 'benutzt du gerade'));
        z.appendChild(name);
        z.appendChild(knoten('div', '', 'Fassung ' + o.fassung + ', zuletzt gemeldet am ' + o.zuletzt));
        z.appendChild(satz(o.satz, o.lage));
        teile.push(z);
      });
      teile.push(knoten('div', 'exo-info-wert', 'Gateway heute: ' + d.gateway));
      teile.push(knoten('div', 'exo-info-wert', 'Manifest laut Gateway: ' + (d.manifest || 'unbekannt')));
      teile.push(knoten('div', 'exo-info-klein', 'Das Manifest ist der Eintrag des Add-ins „' + d.addin
        + '“ in Microsoft 365. Es ändert sich selten und darf älter sein als das Gateway.'));
      teile.push(knoten('div', 'exo-info-klein', d.hinweis));
      zeigen(massgeblich ? massgeblich.kopf : 'keine Meldung', massgeblich ? massgeblich.lage : 'ohne', teile);
    }

    function abgemeldet() {
      lauf++;
      gescheitert = false;
      zeigen('nicht angemeldet', 'ohne',
             [satz('Melde dich oben an. Dann steht hier, ob das Add-in in deinem Outlook aktuell ist.', 'ohne')]);
    }

    function laden() {
      var meiner = ++lauf;
      gescheitert = false;
      zeigen('wird geladen …', 'ohne', [satz('Wird geladen …', 'ohne')]);
      var abruf = Promise.resolve().then(kopf).then(function (k) {
        return fetch('/api/addin/info?art=' + encodeURIComponent(art), { headers: k });
      }).then(function (r) {
        if (!r.ok) throw { anmeldung: r.status === 401 };
        return r.json();
      });
      var grenze = new Promise(function (_, ab) { setTimeout(function () { ab(new Error('Zeitgrenze')); }, GRENZE_MS); });
      return Promise.race([abruf, grenze]).then(function (d) { if (meiner === lauf) daten(d); }).catch(function (e) {
        if (meiner !== lauf) return;
        if (e && e.anmeldung) { abgemeldet(); return; }
        gescheitert = true;
        zeigen('gerade nicht abrufbar', 'fehler', [satz('Der Stand konnte nicht geladen werden. Alles andere hier '
          + 'funktioniert weiter. Klapp „Info“ zu und wieder auf, um es noch einmal zu versuchen.', 'fehler')]);
      });
    }

    rahmen.addEventListener('toggle', function () { if (rahmen.open && gescheitert) laden(); });
    zeigen('', 'ohne', []);
    return { laden: laden, abgemeldet: abgemeldet };
  }

  return { einsetzen: einsetzen };
}());
