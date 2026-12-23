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
