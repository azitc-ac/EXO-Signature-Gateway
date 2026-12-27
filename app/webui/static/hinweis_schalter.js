// Sammelschalter „Beim Schreiben anzeigen, wie die Mail gesendet wird“ — für /self und den Aufgabenbereich in Outlook.
// Keine eigene Option: Er zeigt und setzt die drei Hinweise. Vom Betreiber festgelegte zählen nicht mit, er könnte sie
// nicht ändern.
function hinweiseAenderbar(optionen) {
  return ['zertifikatshinweis', 'hinweis_art', 'hinweis_ohne'].filter(function (n) { return (optionen[n] || {}).aenderbar; });
}
function hinweisSchalterZeigen(schalter, text, optionen, aktiv) {
  var namen = hinweiseAenderbar(optionen);
  var an = namen.filter(function (n) { return optionen[n].wert; }).length;
  schalter.checked = namen.length > 0 && an === namen.length;
  schalter.indeterminate = an > 0 && an < namen.length;
  schalter.disabled = !aktiv || !namen.length;
  text.textContent = schalter.indeterminate
    ? 'Zurzeit sind nur einige Hinweise an. Welche, siehst du unter „Mehr“.'
    : 'Schaltet alle Hinweise unter „Mehr“ gemeinsam.';
}

// Meldung nach dem Umlegen eines Schalters. Wer sie zeigt, nimmt sie bei den anderen Schaltern weg.
function gespeichertMeldung(an) { return '✓ Gespeichert, ab jetzt ' + (an ? 'eingeschaltet.' : 'ausgeschaltet.'); }

// Rückfrage am Ort, bevor ein Schalter mit weitreichender Folge gilt (Outlook sperrt window.confirm in Add-ins).
// Bis zur Bestätigung bleibt der Haken draußen und nichts wird gespeichert. `ziel` ist die Zeile unter dem Schalter.
function einschaltenBestaetigen(schalter, ziel, text, ja) {
  schalter.checked = false;
  schalter.disabled = true;
  ziel.textContent = '';
  ziel.setAttribute('data-zustand', '');
  var frage = document.createElement('div'), knoepfe = document.createElement('div');
  frage.textContent = text;
  frage.setAttribute('role', 'alert');
  function knopf(beschriftung, tun) {
    var k = document.createElement('button');
    k.type = 'button';
    k.textContent = beschriftung;
    k.style.cssText = 'margin:8px 8px 0 0;padding:6px 12px;font:inherit;cursor:pointer';
    k.addEventListener('click', function () { ziel.textContent = ''; schalter.disabled = false; tun(); });
    knoepfe.appendChild(k);
    return k;
  }
  knopf('Ja, alle Mails verschl\u00fcsseln', function () { schalter.checked = true; ja(); });
  var nein = knopf('Abbrechen', function () { schalter.focus(); });
  ziel.appendChild(frage);
  ziel.appendChild(knoepfe);
  nein.focus();
}
function verschluesselnFrage(option) {
  return 'Ab jetzt jede Mail verschl\u00fcsseln, die du schreibst? ' + ((option || {}).hinweis || '');
}
