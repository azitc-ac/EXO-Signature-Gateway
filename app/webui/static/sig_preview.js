/* Signatur-Vorschau in einem eigenen Dokument.
 *
 * WARUM EIN IFRAME
 * ----------------
 * Die Vorschau zeigt E-Mail-HTML, das beim Empfänger auf weißem Grund und
 * ohne unser Stylesheet erscheint. Per innerHTML in die Seite gesetzt,
 * griffen die Dark-Mode-Regeln hinein: `color:#1f2937` (Grundfarbe einer
 * Vorlage) würde zu `#cbd5e1`, `color:#6b7280` (gedämpft) zu `#94a3b8`.
 * Die Grundfarbe erschiene damit HELLER als die gedämpfte, und die Vorschau
 * widerspräche der Einstellung. Ein eigenes Dokument erbt nichts davon.
 *
 * Zweiter Grund: `sandbox` ohne `allow-scripts`. Ein Freitext-Block enthält
 * rohes HTML; über innerHTML führte etwa ein `<img onerror=…>` seinen Code in
 * der Oberfläche aus. Im Rahmen läuft nichts davon. `allow-same-origin`
 * bleibt, sonst käme man an die Höhe des Inhalts nicht heran.
 *
 * LINKS IN EINEM NEUEN TAB
 * ------------------------
 * Ein Klick auf einen Link der Vorschau würde die Seite IM Rahmen öffnen. Er
 * geht deshalb in einen neuen Tab — für ALLE Vorschauen mit gleichem Ursprung über
 * `vorschauLinksNeuerTab()` und `VORSCHAU_SANDBOX` (Warteschlange,
 * Portal laden diese Datei dafür mit). Die Vorlage selbst bleibt unverändert;
 * umgeschrieben wird nur das angezeigte Dokument.
 *
 * ⚠️ Warum nicht einfach <base target="_blank">: Der neue Tab muss die Sandbox
 * verlassen (`allow-popups-to-escape-sandbox`), sonst laufen dort keine Skripte
 * und viele Seiten bleiben leer. Mit `allow-same-origin` hätte ein Tab, der aus
 * einem `javascript:`-Link entsteht, dann den Ursprung des Gateways — eine
 * fremde Mail in Warteschlange oder Portal könnte so Code in der Oberfläche
 * ausführen. Deshalb bekommen NUR http(s)- und mailto-Links `_blank`, jeder
 * andere wird auf `_self` gezwungen (auch gegen ein `target` oder `<base>` aus
 * der Vorlage) und bleibt im skriptlosen Rahmen. `allow-scripts`, `allow-forms`
 * und `allow-top-navigation` kommen nie hinzu (tests/test_vorschau_links.py).
 * Die Notbetrieb-Rahmen (`sandbox=""`, CSP ohne Skripte, fremder Ursprung)
 * lösen das serverseitig: notbetrieb_lesen.mit_neuem_tab().
 */
'use strict';

const VORSCHAU_SANDBOX = 'allow-same-origin allow-popups allow-popups-to-escape-sandbox';
const _VORSCHAU_NEUER_TAB = /^(https?:|mailto:)/i;

/* Links eines Vorschau-Dokuments: http(s)/mailto → neuer Tab, alles andere
 * bleibt im Rahmen. Liefert die Zahl der umgestellten Links. */
function vorschauLinksNeuerTab(doc) {
  if (!doc || !doc.querySelectorAll) return 0;
  let n = 0;
  doc.querySelectorAll('a[href], area[href]').forEach(a => {
    if (_VORSCHAU_NEUER_TAB.test((a.getAttribute('href') || '').trim())) {
      a.setAttribute('target', '_blank');
      a.setAttribute('rel', 'noopener noreferrer');
      n++;
    } else {
      a.setAttribute('target', '_self');
    }
  });
  return n;
}

/* Dunkelmodus eines Mailprogramms, angenähert: Farben umkehren und den Farbton zurückdrehen (helle Flächen werden
 * dunkel, dunkle Schrift hell, Blau bleibt blau), Bilder doppelt umgekehrt, also unverändert. Ein Logo mit
 * durchsichtigem Grund zeigt so, ob es auf dunklem Grund lesbar bleibt. Nur die Anzeige im Rahmen; die Vorlage bleibt.
 * Eingeschaltet über data-vorschau-farbe="dunkel" am Kasten (vorschauDunkelSetzen). */
// Der Grund des Dokuments (unter dem Rumpf, im Rahmen etwas höher) wird gleich dunkel gesetzt.
const _VORSCHAU_DUNKEL_CSS = 'html.vorschau-dunkel{background:#000}'
  + 'html.vorschau-dunkel body{filter:invert(1) hue-rotate(180deg)}'
  + 'html.vorschau-dunkel img,html.vorschau-dunkel video{filter:invert(1) hue-rotate(180deg)}';

function vorschauDunkelSetzen(box, dunkel) {
  if (!box) return;
  box.dataset.vorschauFarbe = dunkel ? 'dunkel' : 'hell';
  box.querySelectorAll('iframe').forEach(rahmen => {
    try { rahmen.contentDocument.documentElement.classList.toggle('vorschau-dunkel', !!dunkel); } catch (e) { /* noch nicht geladen */ }
  });
}

/* `einpassen`: zu breite Signaturen verkleinern statt abschneiden. Für die schmalen Seiten der Mitarbeiter; im
 * Editor bleibt die Größe echt, dort zeigt gerade das Überstehen, was auf dem Telefon geschieht. */
function sigVorschau(box, html, einpassen) {
  if (!box) return;
  const rahmen = document.createElement('iframe');
  rahmen.setAttribute('sandbox', VORSCHAU_SANDBOX);
  rahmen.setAttribute('title', 'Signatur-Vorschau');
  rahmen.style.cssText = 'width:100%;border:0;background:#fff;display:block;min-height:60px';
  rahmen.srcdoc =
    '<!doctype html><html' + ((box.dataset || {}).vorschauFarbe === 'dunkel' ? ' class="vorschau-dunkel"' : '') + '>'
    + '<head><meta charset="utf-8">'
    + '<style>html,body{margin:0;padding:0;background:#fff;'
    + 'font-family:Calibri,Arial,sans-serif;font-size:11pt}'
    // Eigener Block: Sonst ragt der Abstand des ersten Absatzes aus dem Rumpf, und die Höhe fällt zu klein aus.
    + 'body{display:flow-root}'
    + _VORSCHAU_DUNKEL_CSS + '</style>'
    + '</head><body>' + (html || '') + '</body></html>';

  box.innerHTML = '';
  box.appendChild(rahmen);

  // Der Rahmen wächst nicht von selbst — die Höhe des Inhalts steht erst nach
  // dem Laden fest. Bilder kommen ggf. später; deshalb ein zweiter Anlauf.
  const anpassen = () => {
    try {
      const doc = rahmen.contentDocument;
      if (doc && doc.body && einpassen) {
        doc.body.style.zoom = 1;
        const breit = doc.documentElement.scrollWidth, platz = doc.documentElement.clientWidth;
        if (platz && breit > platz) doc.body.style.zoom = Math.max(0.5, platz / breit);
      }
      // Verkleinert zählt die gezeichnete Höhe samt Außenabständen, scrollHeight bliebe beim ungekürzten Maß.
      if (doc && doc.body) rahmen.style.height = ((einpassen ? Math.ceil(doc.documentElement.getBoundingClientRect().height) : doc.body.scrollHeight) + 8) + 'px';
    } catch (e) {
      rahmen.style.height = '260px';   // Notmaß, falls der Zugriff scheitert
    }
  };
  rahmen.addEventListener('load', () => {
    try { vorschauLinksNeuerTab(rahmen.contentDocument); } catch (e) { /* kein Zugriff: Links bleiben im Rahmen */ }
    anpassen(); setTimeout(anpassen, 400);
  });
  // Unsichtbar gefüllt (z. B. im geschlossenen <details>) misst scrollHeight 0
  // und der Rahmen blieb bei 60 px, auch nach dem Aufklappen. Der Beobachter
  // misst neu, sobald der Rahmen sichtbar wird oder seine Breite ändert; setzt
  // anpassen() dieselbe Höhe, meldet er nichts mehr (keine Schleife).
  if (typeof ResizeObserver === 'function') new ResizeObserver(anpassen).observe(rahmen);
}


/* Postfach- und „Schreibt“-Auswahl der Signatur-Vorschauen füllen.
 *
 * EINE Stelle für Vorlagen-Editor, Was-wäre-wenn-Vorschau und
 * Richtlinienergebnis.
 * `postfaecher` aus /api/mailboxes/namen ({email, name}). „Schreibt“ bekommt
 * dieselben Postfächer ohne die Leerzeile. Eine Adresse aus der Aufrufadresse
 * (`vorgabe`) geht vor, sonst das zuletzt gewählte bzw. erste Postfach.
 * Liefert, ob ein Postfach gewählt ist.
 */
/* Suchfeld über einer langen Postfachauswahl (Baustein personenAuswahl). Die Liste selbst bleibt: Wer sie
 * lieber aufklappt, kann das weiter. Bei wenigen Einträgen bleibt das Feld unsichtbar. */
const SUCHFELD_AB = 15;
/* global personenAuswahl */
function auswahlSuchfeld(sel) {
  if (!sel || typeof personenAuswahl !== 'function' || document.getElementById(sel.id + '-suche')) return;
  const huelle = document.createElement('span'), feld = document.createElement('input');
  huelle.className = 'pa-huelle auswahl-suche';
  feld.type = 'text';
  feld.id = sel.id + '-suche';
  feld.placeholder = 'Name oder Adresse suchen';
  feld.setAttribute('aria-label', (sel.labels && sel.labels[0] ? sel.labels[0].textContent.trim()
    : sel.getAttribute('aria-label') || 'Postfach') + ' suchen');
  feld.autocomplete = 'off';
  huelle.appendChild(feld);
  sel.before(huelle);
  personenAuswahl(feld, {
    eintraege: () => Array.from(sel.options).filter(o => o.value).map(o => {
      const m = /^(.*) <([^>]+)>$/.exec(o.textContent);
      return {wert: o.value, name: m ? m[1] : o.textContent, adresse: o.value};
    }),
    waehlen: (wert) => {
      sel.value = wert;
      feld.value = '';
      sel.dispatchEvent(new Event('change', {bubbles: true}));
    },
    leerText: 'Kein Postfach passt.',
  });
  const zeigen = () => { huelle.hidden = Array.from(sel.options).filter(o => o.value).length <= SUCHFELD_AB; };
  zeigen();
  new MutationObserver(zeigen).observe(sel, {childList: true});
}

/* global vorschauPostfachWaehlen */  // common.js — alle drei Seiten erben es über base.html
function vorschauPostfaecherFuellen(sel, schreibt, postfaecher, vorgabe) {
  const adressen = [];
  (postfaecher || []).forEach(m => {
    const o = document.createElement('option');
    o.value = m.email;
    o.textContent = m.name !== m.email ? `${m.name} <${m.email}>` : m.email;
    sel.appendChild(o);
    adressen.push(m.email);
  });
  auswahlSuchfeld(sel);
  auswahlSuchfeld(schreibt);
  if (schreibt) Array.from(sel.options).slice(1).forEach(o => schreibt.appendChild(o.cloneNode(true)));
  if (vorgabe && adressen.includes(vorgabe)) {
    sel.value = vorgabe;
    return true;
  }
  return Boolean(vorschauPostfachWaehlen(sel, adressen));
}
