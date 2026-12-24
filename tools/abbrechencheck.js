'use strict';
// Was geschieht nach „Abbrechen“ in einer Rückfrage? Liest alle Aufrufe von confirm() und meldet Stellen, an denen die Ablehnung
// etwas auslösen kann. Aufruf: node tools/abbrechencheck.js <Datei|Ordner>…   Ausgabe: JSON {anzahl, befunde: [{datei, zeile, grund}]}
const fs = require('fs');
const path = require('path');
const acorn = require('acorn');

const NETZ = /^(postJSON|sendJSON|sendeFormular|savePartial|fetch|api|senden|speichern|knopfAktion|submit)$/;

function skripte(html) {
  const aus = [], re = /<script\b(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/gi;
  let m;
  while ((m = re.exec(html))) aus.push({ code: m[1], ab: html.slice(0, m.index + m[0].indexOf('>') + 1).split('\n').length - 1 });
  // Rückfragen in Attributen: onclick="return confirm(…)"
  const at = /\son\w+="([^"]*\bconfirm\([^"]*)"/g;
  while ((m = at.exec(html))) aus.push({ code: 'function _a(){' + m[1].replace(/&quot;/g, '"') + '}', ab: html.slice(0, m.index).split('\n').length - 1 });
  return aus;
}
const ohneJinja = s => s.replace(/\{#[\s\S]*?#\}/g, m => m.replace(/[^\n]/g, ' ')).replace(/\{%[\s\S]*?%\}/g, m => m.replace(/[^\n]/g, ' '))
  .replace(/\{\{[\s\S]*?\}\}/g, m => '0' + m.slice(1).replace(/[^\n]/g, ' '));
function kinder(n) {
  const aus = [];
  for (const k in n) {
    const v = n[k];
    if (Array.isArray(v)) v.forEach(x => x && x.type && aus.push(x)); else if (v && v.type) aus.push(v);
  }
  return aus;
}
const name = c => c.callee.type === 'Identifier' ? c.callee.name : c.callee.property && c.callee.property.name;
function ruftNetz(n) {
  if (!n) return false;
  if (n.type === 'CallExpression' && NETZ.test(name(n) || '')) return true;
  return kinder(n).some(ruftNetz);
}
const fragt = n => !!n && ((n.type === 'CallExpression' && name(n) === 'confirm') || kinder(n).some(fragt));
function endet(n) {
  if (!n) return false;
  if (n.type === 'BlockStatement') return endet(n.body[n.body.length - 1]);
  return ['ReturnStatement', 'ThrowStatement', 'ContinueStatement', 'BreakStatement'].includes(n.type);
}
const istFunktion = n => /Function/.test(n.type);

function pruefen(kette) {              // kette: Knoten von der Wurzel bis zum confirm-Aufruf
  let i = kette.length - 1, nein = false;
  for (;;) {
    const n = kette[i], e = kette[i - 1];
    if (e.type === 'UnaryExpression' && e.operator === '!') nein = !nein;
    else if (!['LogicalExpression', 'AwaitExpression'].includes(e.type) && !(e.type === 'ConditionalExpression' && e.test !== n)) {
      if (e.type === 'ReturnStatement' || (istFunktion(e) && e.body === n)) return '';           // die Antwort geht an den Aufrufer
      if (e.type === 'ConditionalExpression' && e.test === n) {
        const nach = nein ? e.consequent : e.alternate;
        return ruftNetz(nach) ? 'nach „Abbrechen“ wird gesendet' : '';
      }
      if (e.type === 'IfStatement' && e.test === n) {
        const nach = nein ? e.consequent : e.alternate;
        if (ruftNetz(nach)) return 'nach „Abbrechen“ wird gesendet';
        if (nach && endet(nach)) return '';
        // Kein Ausstieg: Alles, was danach kommt, läuft auch nach „Abbrechen“.
        for (let j = i - 1; j > 0 && !istFunktion(kette[j]); j--) {
          const b = kette[j - 1], liste = b.type === 'BlockStatement' || b.type === 'Program' ? b.body : null;
          for (const s of liste ? liste.slice(liste.indexOf(kette[j]) + 1) : []) {
            if (s.type === 'IfStatement' && fragt(s.test) && endet(s.consequent)) return '';          // eigene Rückfrage davor
            if (ruftNetz(s)) return 'nach „Abbrechen“ läuft der Vorgang weiter';
          }
        }
        return '';
      }
      return 'die Antwort dient als Auswahl, nicht als Zustimmung (' + e.type + ')';
    }
    i--;
  }
}

function lauf(dateien) {
  const befunde = [];
  let anzahl = 0;
  dateien.forEach(datei => {
    const roh = fs.readFileSync(datei, 'utf8');
    (datei.endsWith('.js') ? [{ code: roh, ab: 0 }] : skripte(roh)).forEach(s => {
      if (!/\bconfirm\(/.test(s.code)) return;
      const baum = acorn.parse(ohneJinja(s.code), { ecmaVersion: 'latest', locations: true, allowReturnOutsideFunction: true, allowAwaitOutsideFunction: true });
      (function gehen(kette) {
        const n = kette[kette.length - 1];
        if (n.type === 'CallExpression' && name(n) === 'confirm') {
          anzahl++;
          const grund = pruefen(kette);
          if (grund) befunde.push({ datei: path.basename(datei), zeile: s.ab + n.loc.start.line, grund });
        }
        kinder(n).forEach(k => gehen(kette.concat(k)));
      })([baum]);
    });
  });
  return { anzahl, befunde };
}
const liste = [];
process.argv.slice(2).forEach(p => fs.statSync(p).isDirectory()
  ? fs.readdirSync(p).filter(f => /\.(html|js)$/.test(f)).forEach(f => liste.push(path.join(p, f))) : liste.push(p));
console.log(JSON.stringify(lauf(liste)));
