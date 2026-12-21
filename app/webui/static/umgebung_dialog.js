/* global caBedingungenZeigen */
/* Bestelldialog mit Umgebung (Produktion/Test) für Anbieter aus dem Hub-Katalog.
 *
 * Baut auf caBedingungenZeigen() aus common.js auf und ergänzt den geöffneten
 * Dialog:
 *   - Hinweiskasten: „Produktion (kostenpflichtig)“ mit Preis bzw. „[TEST]“,
 *   - Zustimmungssatz, der die Umgebung nennt,
 *   - ohne Bedingungs-Link entfällt nur der Link, nicht der Dialog.
 * Ohne `umgebung` (lokale Bezugswege) verhält sich alles wie bisher.
 *
 * Eine Bestellung gegen die Produktion ist so nie ohne sichtbare Bestätigung der
 * Umgebung möglich: Der Knopf bleibt gesperrt, bis der Haken gesetzt ist.
 */
function bestellungBestaetigen(betreff, caLabel, termsUrl, docs, knopfText, umgebung) {
  var ergebnis = caBedingungenZeigen(betreff, caLabel, termsUrl || '', docs, knopfText);
  if (!umgebung) return ergebnis;

  var cb = document.getElementById('_ca-terms-cb');
  var karte = cb && cb.closest('div[style*="max-width"]');
  if (!karte) return ergebnis;
  var istTest = umgebung.art === 'test';

  var titel = karte.querySelector('h3');
  if (titel) titel.textContent = 'Bestellung bestätigen';

  var hinweis = document.createElement('div');
  hinweis.className = 'umgebung-hinweis';
  hinweis.setAttribute('data-umgebung', istTest ? 'test' : 'prod');
  var fett = document.createElement('strong');
  fett.textContent = istTest ? '[TEST]' : 'Produktion (kostenpflichtig)';
  hinweis.appendChild(fett);
  var rest = istTest
    ? ' — Test-Umgebung der Zertifizierungsstelle. Die ausgestellten Zertifikate sind nicht vertrauenswürdig.'
    : (umgebung.preis ? ' — ' + umgebung.preis + ' je Zertifikat zzgl. MwSt.' : '.')
      + ' Diese Bestellung wird berechnet.';
  hinweis.appendChild(document.createTextNode(rest));
  if (titel) titel.insertAdjacentElement('afterend', hinweis); else karte.prepend(hinweis);

  var satz = cb.parentElement.querySelector('span');
  if (satz) {
    var mitBedingungen = !!termsUrl;
    satz.textContent = istTest
      ? 'Ich weiß, dass dies die Test-Umgebung ist und die Zertifikate nicht vertrauenswürdig sind'
        + (mitBedingungen ? ', und akzeptiere die Bedingungen.' : '.')
      : 'Ich bestelle in der Produktion (kostenpflichtig)'
        + (mitBedingungen ? ' und akzeptiere die Bedingungen der Zertifizierungsstelle.' : '.');
  }

  if (!termsUrl) {
    var link = karte.querySelector('a[href=""]');
    if (link && link.parentElement) link.parentElement.remove();
    var einleitung = karte.querySelector('p');
    if (einleitung) {
      einleitung.innerHTML = einleitung.innerHTML.replace(
        /\s*Als Zertifikatnehmer musst du\s+den Bedingungen der Zertifizierungsstelle zustimmen\./, '');
    }
  }
  return ergebnis;
}
