/* Verfassen-Add-in: Gateway-Signatur beim Verfassen einfügen (OnNewMessageCompose —
 * neue Mail, Antwort, Weiterleitung).
 *
 * Wird von /addin/verfassen/laufzeit.js hinter MSAL (globalThis.msal), der
 * Konfiguration EXO_VERFASSEN und dem Anmelde-Baustein (addin_anmeldung.js)
 * ausgeliefert — Classic Outlook lädt nur diese EINE
 * Datei, ohne Importe und ohne Office.onReady (MS Learn, „Activate add-ins with
 * events"). Jeder Weg endet in event.completed(), sonst läuft das Add-in bis zum
 * Zeitlimit (≈300 s) weiter.
 */
/* global Office, EXO_VERFASSEN, EXO_MANIFEST_GEN, ExoAnmeldung */
(function () {
  'use strict';
  var HINWEIS_ID = 'exoVerfassen';
  // Zeitgrenze für den ganzen Ablauf: Bis zum Abruf beim Gateway vergehen etwa
  // 2 s (OWA) bis 15 s (klassisches Outlook, erster Start). Office bricht nach
  // 300 s ab, ohne dass der Server etwas erfährt. 60 s lassen einer langsamen
  // stillen Anmeldung ein Mehrfaches davon und bleiben weit unter den 300 s.
  var GRENZE_MS = (typeof EXO_VERFASSEN !== 'undefined' && EXO_VERFASSEN.grenze_ms) || 60000;
  var gemeldet = {};   // je Laufzeit nur einmal melden: Art → true
  // Anmeldung (NAA → Exchange-Identitätstoken) aus dem gemeinsamen Baustein
  // addin_anmeldung.js — dieselbe Reihenfolge wie im Aufgabenbereich (/self).
  // laufzeit.js liefert ihn vor dieser Datei aus (LAUFZEIT_TEILE).
  var anmeldeWeg = ExoAnmeldung.erstelle(EXO_VERFASSEN);
  var asynk = ExoAnmeldung.asynk;

  // Bild-ID des Verfassen-Manifests (Resources/bt:Images), eigene ID — nie in einem anderen Add-in verwendet.
  // Das Skript ist immer aktuell, das Manifest eines Postfachs nicht: Manifeste vor 1.17.17 kennen nur icon16.
  var HINWEIS_BILD = ['verf16', 'icon16'];
  function hinweis(text, kennung) { ExoAnmeldung.hinweisSetzen(text, kennung || HINWEIS_ID, HINWEIS_BILD); }

  // Auf dem Handy gibt es keinen Knopf beim Verfassen. Die Zeile sagt, welche
  // Signatur eingefügt wurde und wo man sie ändert: in der App unter „Apps“.
  // Am PC nur, wenn der Betreiber es einschaltet (VERFASSEN_HINWEIS_PC) — dann
  // mit dem Anlass, damit ein Wechsel nach Empfänger/Absender sichtbar wird.
  function mobil() {
    var p = plattform();
    return p === 'iOS' || p === 'Android';
  }

  var ANLASS_TEXT = { empfaenger: ' (Empf\u00e4nger ge\u00e4ndert)', absender: ' (Absender ge\u00e4ndert)' };

  function eingefuegtMelden(vorlage, anlass) {
    if (!vorlage) return;
    var handy = mobil();
    if (!handy && !EXO_VERFASSEN.hinweis_pc) return;
    hinweis('Signatur \u201e' + vorlage + '\u201c eingef\u00fcgt' + (ANLASS_TEXT[anlass] || '') +
            (handy ? ' \u2013 \u00e4ndern unter Apps \u2192 ' + (EXO_VERFASSEN.app || 'Signatur & Abwesenheit') : ''));
  }

  // Fehler auch ins Gateway-Protokoll — der Hinweis in Outlook ist nur für den
  // Anwender sichtbar. Ein gescheiterter Bericht bleibt folgenlos.
  // `art` und `schritt` kennzeichnen einen Abbruch VOR dem Abruf beim Gateway
  // (zeitgrenze, ohne_api, ohne_typ, fehler_vor_abruf; schritt = letzter erreichter
  // Schritt). Ohne Anmeldung (kein Token) nennt der Bericht das Postfach aus dem
  // Profil mit — das Gateway zählt es nur für ein bekanntes Postfach.
  function postfachAdresse() {
    try { return String(Office.context.mailbox.userProfile.emailAddress || ''); } catch (e) { return ''; }
  }
  function melden(text, zugriff, vorlage, art, schritt) {
    try {
      var kopf = { 'Content-Type': 'application/json' };
      if (zugriff) kopf.Authorization = 'Bearer ' + zugriff;
      fetch(EXO_VERFASSEN.meldung, {
        method: 'POST', headers: kopf,
        body: JSON.stringify({ quelle: 'verfassen', text: String(text).slice(0, 300),
                               client: plattform(), vorlage: vorlage || '',
                               art: art || '', schritt: String(schritt || '').slice(0, 60),
                               postfach: postfachAdresse() })
      }).catch(function () { /* Bericht ist Beiwerk */ });
    } catch (e) { /* Bericht ist Beiwerk */ }
  }
  // Stille Wege (der Client kann nichts setzen): einmal je Laufzeit melden.
  function meldenEinmal(art, text, schritt) {
    if (gemeldet[art]) return;
    gemeldet[art] = true;
    melden(text, '', '', art, schritt);
  }

  function tausender(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.'); }

  function plattform() {
    try { return String(Office.context.diagnostics.platform || ''); } catch (e) { return ''; }
  }

  // Alle Empfänger (An, Cc, Bcc) — das Gateway entscheidet daraus, ob die
  // interne Signatur gilt (intern.py: Postfach des Tenants oder eigene Domäne).
  function empfaengerHolen(item) {
    return ExoAnmeldung.empfaengerListe(item);
  }

  function signaturHolen(anm, antwort, von, empfaenger, anlass, beginn, hand) {
    var adresse = EXO_VERFASSEN.api + '?client=' + encodeURIComponent(plattform()) +
      '&anlass=' + encodeURIComponent(anlass || '') + '&js=' + encodeURIComponent(EXO_VERFASSEN.fassung || '');
    // Generation des Manifests in DIESEM Postfach (steht in der Laufzeitdatei, die das Manifest nennt).
    adresse += '&gen=' + (typeof EXO_MANIFEST_GEN === 'number' ? EXO_MANIFEST_GEN : 1);
    // Startzeit: vom Ereignis bis zu diesem Abruf, samt Anmeldung. Nur beim Öffnen einer Mail vergleichbar.
    if (anlass === 'start') adresse += '&ms=' + Math.max(0, Date.now() - beginn);
    if (von) adresse += '&von=' + encodeURIComponent(von);
    // Inline-Anhänge möglich (Mailbox 1.8): eingebettete Bilder kommen getrennt,
    // die 30.000-Zeichen-Grenze gilt dann nur fürs HTML (signatur_bilder.py).
    if (typeof Office.context.mailbox.item.addFileAttachmentFromBase64Async === 'function') adresse += '&inline=1';
    if (empfaenger) adresse += '&empfaenger=' + encodeURIComponent(empfaenger);
    adresse += ExoAnmeldung.antwortAdresse(antwort);
    if (hand) adresse += '&hand=' + encodeURIComponent(hand);
    return fetch(adresse, { headers: anmeldeWeg.kopf(anm) })
      .then(function (r) {
        if (!r.ok) throw new Error('Gateway antwortet ' + r.status);
        return r.json();
      });
  }

  // Kennzeichnet den Entwurf mit der Wahl des Add-ins: 1 = Antwort-Signatur,
  // 0 = volle. Das Gateway vergleicht sie beim Versand mit seiner eigenen
  // Entscheidung (ANTWORT_LETZTES_WORT) und zählt die Wirkung. Ohne die API
  // (Outlook mobil vor 4.2405) bleibt die Signatur des Add-ins unangetastet.
  function ketteMelden(item, kette) {
    if (!item.internetHeaders || typeof item.internetHeaders.setAsync !== 'function') {
      return Promise.resolve();
    }
    var kopf = {};
    kopf[EXO_VERFASSEN.kettenkopf] = kette ? '1' : '0';
    return asynk(function (cb) { item.internetHeaders.setAsync(kopf, cb); })
      .catch(function () { /* Zählung ist Beiwerk */ });
  }

  // Hält fest, welche Vorlage gesetzt wurde (Kennung, nicht Name). Das Add-in „Senden &
  // S/MIME“ vergleicht sie beim Senden mit der Wahl der Route. Beiwerk: ohne die
  // Kopf-API (Outlook mobil) entfällt die Schlussprüfung dort.
  function vorlageMelden(item, kennung) {
    if (!kennung || !item.internetHeaders || typeof item.internetHeaders.setAsync !== 'function'
        || !EXO_VERFASSEN.vorlagekopf) {
      return Promise.resolve();
    }
    var kopf = {};
    kopf[EXO_VERFASSEN.vorlagekopf] = kennung;
    return asynk(function (cb) { item.internetHeaders.setAsync(kopf, cb); })
      .catch(function () { /* Beiwerk */ });
  }

  // Kennzeichnet einen Nur-Text-Entwurf, in den das Add-in den Text-Block gesetzt
  // hat: Die HTML-Erkennung des Gateways findet dort nichts, ohne den Kopf stünde
  // der Block nach dem Versand doppelt. Ohne Kopf-API (mobil) gibt es keinen
  // Nur-Text-Weg, weil dort auch getTypeAsync fehlt.
  function textMelden(item) {
    if (!item.internetHeaders || typeof item.internetHeaders.setAsync !== 'function'
        || !EXO_VERFASSEN.textkopf) {
      return Promise.resolve(false);
    }
    var kopf = {};
    kopf[EXO_VERFASSEN.textkopf] = '1';
    return asynk(function (cb) { item.internetHeaders.setAsync(kopf, cb); })
      .then(function () { return true; }, function () { return false; });
  }

  // Kennzeichnet den Entwurf nach dem Einsetzen: welche Zusätze (Banner, Disclaimer) darin stehen, für
  // welchen Stand und mit welchem Abdruck (addin_block.py). Das Gateway hängt sie dann nicht noch einmal an.
  // Fehlt die API (Outlook mobil), erkennt es sie an Markierung oder Text. `handLoeschen`: Die von Hand
  // gewählte Signatur ist durch die der Richtlinie ersetzt.
  function zusatzMelden(item, sig, handLoeschen) {
    var wert = sig.kennzeichen || sig.zusatz.join(',');
    if (!item.internetHeaders || typeof item.internetHeaders.setAsync !== 'function' || !EXO_VERFASSEN.zusatzkopf) {
      return Promise.resolve();
    }
    var kopf = {};
    if (wert) kopf[EXO_VERFASSEN.zusatzkopf] = wert;
    if (handLoeschen) kopf[EXO_VERFASSEN.handkopf] = 'nein';
    if (!wert && !handLoeschen) return Promise.resolve();
    return asynk(function (cb) { item.internetHeaders.setAsync(kopf, cb); })
      .catch(function () { /* Beiwerk */ });
  }

  var feld = ExoAnmeldung.feld, antwortAngaben = ExoAnmeldung.antwortAngaben, vonHolen = ExoAnmeldung.vonHolen;

  // Nur-Text-Entwurf (etwa Explorer → „Senden an → E-Mail-Empfänger“):
  // setSignatureAsync mit HTML scheitert dort mit InvalidFormatError (MS Learn,
  // Office.Body). Dort setzt das Add-in den Text-Block mit Text-Format und kennzeichnet
  // den Entwurf per Kopf (textMelden), damit das Gateway ihn nicht noch einmal anhängt.
  // Fehlt getTypeAsync oder scheitert es, gilt der Entwurf als HTML wie bisher.
  function nurText(item) {
    if (typeof item.body.getTypeAsync !== 'function') return Promise.resolve(false);
    return asynk(function (cb) { item.body.getTypeAsync(cb); })
      .then(function (typ) { return typ === Office.CoercionType.Text; },
            function () { return false; });
  }

  var divEnde = ExoAnmeldung.divEnde;

  // Entfernt jeden eigenen Signaturblock (Marker exo-sig-s, mit oder ohne x_), der NICHT
  // mehr in der Hülle div#Signature steckt. Outlook im Web entfernt die Hülle, wenn man
  // die Signatur teilweise löscht; setSignatureAsync legt beim nächsten Wechsel dann eine
  // NEUE Hülle an und ersetzt den Rest nicht — er bliebe als zweite Signatur stehen.
  // Dasselbe für Banner und Disclaimer (exo-zusatz-s), dort nur vor dem Zitat.
  // Entfernt wird nur am eigenen Marker, nie anhand von Text. Rückgabe: {html, anzahl},
  // bei kaputtem HTML null (nichts anfassen).
  function verwaisteBloeckeEntfernen(html) {
    var lower = html.toLowerCase();
    var huellen = [], m;
    var hr = /<div\b[^>]*\bid\s*=\s*["']?(?:x_)?Signature(?![\w-])["']?[^>]*>/gi;
    while ((m = hr.exec(html)) !== null) {
      var e = divEnde(lower, m.index + m[0].length);
      if (e !== -1) huellen.push([m.index, e]);
    }
    var tr = /<div\b[^>]*\bid\s*=\s*["']?(?:x_)?exo-(sig|zusatz)-s(?![\w-])["']?[^>]*>/gi;
    var weg = [], zitat = ExoAnmeldung.block.zitatAb(html);
    while ((m = tr.exec(html)) !== null) {
      var start = m.index;
      if (m[1].toLowerCase() === 'zusatz' && start >= zitat) continue;
      var innen = huellen.some(function (s) { return start > s[0] && start < s[1]; });
      if (innen) continue;
      var ende = divEnde(lower, start + m[0].length);
      if (ende === -1) return null;
      weg.push([start, ende]);
      tr.lastIndex = ende;
    }
    var neu = html;
    for (var i = weg.length - 1; i >= 0; i--) neu = neu.slice(0, weg[i][0]) + neu.slice(weg[i][1]);
    return { html: neu, anzahl: weg.length };
  }

  // Vor dem Setzen der neuen Signatur: verwaiste eigene Blöcke aus dem Entwurf nehmen.
  // Ohne Lese-/Schreib-API für den Rumpf (mobil) oder bei einem Fehler bleibt alles wie es
  // war — dann sieht das Gateway beim Versand mehr als einen Block und protokolliert es.
  function verwaisteEntfernen(item) {
    if (!item.body || typeof item.body.getAsync !== 'function'
        || typeof item.body.setAsync !== 'function') {
      return Promise.resolve(false);
    }
    return asynk(function (cb) { item.body.getAsync(Office.CoercionType.Html, cb); })
      .then(function (html) {
        var r = typeof html === 'string' ? verwaisteBloeckeEntfernen(html) : null;
        if (!r || !r.anzahl) return false;
        return asynk(function (cb) {
          item.body.setAsync(r.html, { coercionType: Office.CoercionType.Html }, cb);
        }).then(function () { return true; });
      })
      .catch(function () { return false; });
  }

  // Bilder der Signatur als Inline-Anhang (MS Learn: addFileAttachmentFromBase64Async
  // mit isInline, HTML verweist per cid:Name). Schon angehängte (gleicher Name =
  // gleicher Inhalt) nicht noch einmal — die Signatur wird bei Empfänger- oder
  // Absenderwechsel neu gesetzt. Entfernen ist unnötig: Ein Inline-Anhang ohne
  // Verweis im HTML fällt weg (MS Learn, „Remove an attachment“).
  function bilderAnhaengen(item, bilder) {
    if (!bilder || !bilder.length) return Promise.resolve();
    var vorhanden = typeof item.getAttachmentsAsync !== 'function' ? Promise.resolve([])
      : asynk(function (cb) { item.getAttachmentsAsync(cb); })
          .then(function (liste) { return (liste || []).map(function (a) { return a.name; }); },
                function () { return []; });
    return vorhanden.then(function (namen) {
      return bilder.reduce(function (kette, b) {
        if (namen.indexOf(b.name) >= 0) return kette;
        return kette.then(function () {
          return asynk(function (cb) {
            item.addFileAttachmentFromBase64Async(b.base64, b.name, { isInline: true }, cb);
          });
        });
      }, Promise.resolve());
    });
  }

  // Zuletzt gesetzter Block dieses Entwurfs (sessionData, Mailbox 1.11 und Outlook mobil):
  // {v: Vorlage, k: Kennzeichen}. Bei Empfänger- oder Absenderwechsel nur neu setzen, wenn sich die
  // Wahl ändert. Fehlt die API (null), gilt der Kopf am Entwurf; fehlt auch der, wird jedes Mal gesetzt.
  var MERKER = 'exoSignatur';
  function gemerkt(item) {
    if (!item.sessionData || typeof item.sessionData.getAsync !== 'function') return Promise.resolve(null);
    return asynk(function (cb) { item.sessionData.getAsync(MERKER, cb); })
      .then(function (w) {
        if (!w) return { v: '', k: '', leer: true };
        try { var m = JSON.parse(w); if (m && typeof m.v === 'string') return m; } catch (e) { /* nur der Name */ }
        return { v: String(w), k: '' };
      }, function () { return { v: '', k: '', leer: true }; });
  }
  function merken(item, sig) {
    if (!item.sessionData || typeof item.sessionData.setAsync !== 'function') return Promise.resolve();
    return asynk(function (cb) {
      item.sessionData.setAsync(MERKER, JSON.stringify({ v: sig.vorlage, k: sig.kennzeichen }), cb);
    }).catch(function () { /* Merker ist Beiwerk */ });
  }

  // Was ist nach einem Wechsel zu tun? null = nichts, sonst der Block, der gesetzt wird.
  //  - Noch nichts eingesetzt (kein Abdruck bekannt): der Block der Richtlinie, wie beim Öffnen.
  //  - Andere Signaturvorlage, andere Zusätze oder anderes Postfach: neu setzen — aber nur, wenn der Block im
  //    Entwurf noch so dasteht, wie er eingesetzt wurde. Hat jemand hineingeschrieben oder ihn gelöscht,
  //    bleibt der Entwurf, wie er ist; Leiste und Protokoll nennen den Grund.
  //  - Von Hand gewählte Signatur: Sie bleibt, auch wenn die Richtlinie jetzt eine andere nennt; nur Banner und
  //    Disclaimer wechseln (`nochmal` holt sie). Steht sie dem neuen Absender nicht zu, gilt die Richtlinie. Eine
  //    interne Signatur geht auch so nicht nach außen: Das Gateway ersetzt sie beim Versand.
  //  - Absender gewechselt und vom Block ist nichts mehr da: Outlook classic räumt den Signaturbereich dabei selbst
  //    aus. Die Signatur des neuen Absenders kommt hinein, wie Outlook es mit seinen eigenen Signaturen hält.
  function wechselPruefen(item, sig, alt, nochmal, protokoll, anlass) {
    return ExoAnmeldung.block.lesen(item, EXO_VERFASSEN).then(function (k) {
      alt = alt || { v: '', k: '', leer: true };
      var vorher = k.wert || alt.k, abdruck = ExoAnmeldung.block.angabe(vorher, 'block');
      // Ohne Merker (wieder geöffneter Entwurf, Client ohne sessionData) sagt der Kopf, welche Vorlage gesetzt ist.
      var gleich = k.hand ? !!abdruck : alt.leer ? !!abdruck && k.vorlage === sig.kennung : alt.v === sig.vorlage;
      if (!gleich && !sig.html) return null;
      if (!abdruck) return gleich ? null : sig;
      if (gleich) {
        var standAlt = ExoAnmeldung.block.angabe(vorher, 'stand'),
            standNeu = ExoAnmeldung.block.angabe(sig.kennzeichen, 'stand');
        if (!standAlt || !standNeu || standAlt === standNeu) return null;
      }
      return ExoAnmeldung.block.pruefen(item, abdruck, mobil()).then(function (p) {
        if (!p.ja && !(anlass === 'absender' && p.fehlt)) {
          protokoll((gleich ? 'Banner oder Disclaimer passen' : 'Die Signatur passt') + ' nicht mehr zu Absender oder ' +
                    'Empfängern, der Block im Entwurf ist aber verändert oder gelöscht – nichts ersetzt (' + p.grund + ')');
          hinweis('Signatur nicht gewechselt, weil sie im Entwurf geändert oder gelöscht wurde.');
          return null;
        }
        // Auch der gelungene Wechsel in Outlook classic („PC“): Was der Client liest, ist nur so zu sehen.
        if (plattform() === 'PC') protokoll('Block im Entwurf ' + (p.ja ? 'unverändert' : 'von Outlook entfernt') +
                                              ', Wechsel (' + p.grund + ')', 'messung');
        if (!gleich) return sig;
        if (k.hand) {
          return nochmal(k.hand).then(function (h) {
            if (h.kennung !== k.hand) return sig.html ? sig : null;
            return h.html ? { html: h.html, text: h.text, vorlage: sig.vorlage, kennung: sig.kennung, bilder: h.bilder,
                              zusatz: h.zusatz, kennzeichen: h.kennzeichen, hand: true, handKennung: k.hand } : null;
          });
        }
        // Der Block bestand nur aus Banner/Disclaimer, und jetzt gilt keiner mehr.
        return sig.html ? sig : (sig.vorlage ? null : Object.assign({}, sig, { html: '<span></span>' }));
      });
    });
  }

  // EIN Ablauf für alle drei Ereignisse:
  //   'start'      — neue Mail, Antwort, Weiterleitung (OnNewMessageCompose)
  //   'empfaenger' — Empfänger geändert (OnMessageRecipientsChanged): interne
  //                  Signatur, solange alle intern sind, sonst die normale
  //   'absender'   — Von-Adresse geändert (OnMessageFromChanged): Signatur des
  //                  geteilten Postfachs
  // Bei den Änderungs-Ereignissen bleibt ein leerer Befund ohne Wirkung (die
  // Signatur bleibt stehen), und gesetzt wird nur, wenn sich die Wahl ändert.
  var abschlussWarten = null;       // Promise, auf das beenden() vor event.completed() wartet
  function signaturSetzen(event, anlass) {
    var beginn = Date.now();
    var item = Office.context.mailbox.item;
    var zugriff = '', vorlage = '';   // für die Fehlermeldung ans Gateway
    var start = anlass === 'start';
    var istText = false;              // Entwurf im Nur-Text-Format
    var schritt = 'Entwurfsformat lesen';   // letzter erreichter Schritt (für die Meldung)
    var routeDa = false;              // Antwort des Gateways liegt vor
    var erneut = null;                // derselbe Abruf noch einmal, mit der von Hand gewählten Vorlage
    var fertig = false, abgebrochen = false, uhr = null;
    function beenden() {
      if (fertig) return;
      fertig = true;
      clearTimeout(uhr);
      // Wartet beiEmpfaengern auf die Zertifikats-Zeile, endet der Handler erst danach.
      var warten = abschlussWarten;
      abschlussWarten = null;
      Promise.resolve(warten).then(function () { event.completed(); });
    }
    // Das Manifest verlangt nur Mailbox 1.5 (Outlook mobil). Fehlen die
    // Signatur-APIs, still beenden — ein Hinweis hilft dort niemandem.
    if (typeof item.getComposeTypeAsync !== 'function' || !item.body ||
        typeof item.body.setSignatureAsync !== 'function') {
      meldenEinmal('ohne_api', 'Client ohne getComposeTypeAsync oder setSignatureAsync \u2013 keine Signatur eingef\u00fcgt',
                   'Schnittstellen pr\u00fcfen');
      event.completed();
      return;
    }
    // Hängt etwas vor der Antwort des Gateways (etwa die stille Anmeldung), kommt
    // sonst nie ein Abruf und niemand erfährt davon: nach der Zeitgrenze melden
    // und den Ereignishandler beenden. Was danach doch noch eintrifft, schreibt nichts mehr.
    uhr = setTimeout(function () {
      if (fertig) return;
      abgebrochen = true;
      var text = 'Zeitüberschreitung ' + (routeDa ? 'nach' : 'vor') + ' Route-Aufruf, Schritt: ' + schritt;
      melden(text, zugriff, vorlage, routeDa ? 'fehler' : 'zeitgrenze', schritt);
      beenden();
    }, GRENZE_MS);
    nurText(item)
      .then(function (text) {
        istText = text;
        schritt = 'Art des Entwurfs lesen';
        return asynk(function (cb) { item.getComposeTypeAsync(cb); });
      })
      .then(function (art) {
        // Antwort/Weiterleitung: Das Gateway wendet dieselbe Regel an wie beim
        // Versand (volle Signatur beim ersten eigenen Beitrag, danach die
        // Antwort-Signatur) und braucht dafür die Konversation — über deren
        // Kennung oder, wo Outlook keine liefert, über Betreff und Empfänger.
        // Findet das Gateway sie nicht, bleibt der Entwurf leer und es
        // entscheidet beim Versand.
        if (!art) {
          meldenEinmal('ohne_typ', 'Client nennt die Art des Entwurfs nicht \u2013 keine Signatur eingef\u00fcgt', schritt);
          return null;
        }
        // Nur-Text-Entwurf, Empf\u00e4nger oder Absender ge\u00e4ndert: setSignatureAsync
        // ersetzt im Text-Format einen vorhandenen Block nicht (auch nicht den eigenen,
        // gemessen in OWA). Eine zweite Signatur w\u00e4re die Folge. Deshalb bleibt die
        // erste stehen, und die Leiste sagt, dass sie nicht wechselt.
        if (istText && !start) {
          hinweis('Im Nur-Text-Format wechselt die Signatur nicht automatisch.');
          return null;
        }
        var antwortArt = art.composeType !== 'newMail';
        schritt = 'Antwortangaben lesen';
        var angaben = !antwortArt ? Promise.resolve(null)
          : antwortAngaben(item, art.composeType === 'forward' ? 'forward' : 'reply');
        return angaben.then(function (antwort) {
          schritt = 'Anmeldung';
          return anmeldeWeg.anmeldung().then(function (a) {
            if (a.art === 'naa') zugriff = a.wert;
            schritt = 'Absender und Empf\u00e4nger lesen';
            return Promise.all([vonHolen(item), empfaengerHolen(item)]).then(function (w) {
              schritt = 'Abruf beim Gateway';
              erneut = function (hand) { return signaturHolen(a, antwort, w[0], w[1], anlass, beginn, hand); };
              return erneut('');
            });
          });
        }).then(function (d) {
          routeDa = true;
          schritt = 'Antwort des Gateways auswerten';
          var html = (d && d.html) || '';
          vorlage = (d && d.vorlage) || '';
          if (start && d && d.zu_gross) {
            // Das Gateway hat es protokolliert; hier nur der Hinweis an den Anwender.
            // Baut das Gateway die Signatur nicht, fügt sie niemand an.
            hinweis('Signatur \u201e' + vorlage + '\u201c ist f\u00fcr Outlook zu gro\u00df (' +
                    tausender(d.zu_gross) + ' Zeichen, erlaubt ' + tausender(d.max) + ') \u2013 ' +
                    (d.gateway === false ? 'sie wurde nicht eingef\u00fcgt.'
                                         : 'das Gateway f\u00fcgt sie beim Versand an.'));
          } else if (start && d && d.ohne_bilder) {
            hinweis('Signatur \u201e' + vorlage + '\u201c ist f\u00fcr Outlook zu gro\u00df \u2013 ' +
                    'eingef\u00fcgt ohne die eingebetteten Bilder.');
          }
          var ausAntwort = function (r) {
            return { html: (r && r.html) || '', text: (r && r.text) || '', vorlage: (r && r.vorlage) || '',
                     kennung: (r && r.vorlage_kennung) || '', kennzeichen: (r && r.kennzeichen) || '',
                     bilder: (r && r.bilder) || [], zusatz: (r && r.zusatz) || [] };
          };
          // Nur bei einer Antwort, für die das Gateway entschieden hat ("kette"
          // vorhanden) — dann prüft es beim Versand nach (ANTWORT_LETZTES_WORT).
          var entschieden = start && d && typeof d.kette === 'boolean' && antwortArt;
          return (entschieden ? ketteMelden(item, d.kette) : Promise.resolve())
            .then(function () {
              var sig = ausAntwort(d);
              if (start) return sig;
              return gemerkt(item).then(function (alt) {
                return wechselPruefen(item, sig, alt, function (hand) { return erneut(hand).then(ausAntwort); },
                                      function (text, art) { melden(text, zugriff, vorlage, art); }, anlass);
              });
            });
        }).then(function (sig) {
          if (!sig) return null;                          // Wahl unverändert oder nichts anzufassen
          // Nur-Text-Entwurf: der Text-Block mit Text-Format. HTML scheitert dort
          // mit InvalidFormatError (MS Learn Office.Body).
          var inhalt = istText ? sig.text : sig.html;
          if (!inhalt || abgebrochen) return null;
          schritt = 'Signatur setzen';
          // Nur-Text: erst der Kopf. Gelingt er nicht (Client ohne Kopf-API), bleibt
          // der Entwurf wie er ist und das Gateway signiert beim Versand — sonst
          // stünde der Block doppelt.
          return (istText ? textMelden(item) : Promise.resolve(true)).then(function (ok) {
            if (!ok || abgebrochen) return null;
            return asynk(function (cb) { item.disableClientSignatureAsync(cb); })
              .catch(function () { /* ohne Client-Signatur weiter */ })
              .then(function () { return istText ? null : verwaisteEntfernen(item); })
              .then(function () { return istText ? null : bilderAnhaengen(item, sig.bilder); })
              .then(function () {
                if (abgebrochen) return null;   // Zeitgrenze war schon abgelaufen
                return asynk(function (cb) {
                  item.body.setSignatureAsync(inhalt, {
                    coercionType: istText ? Office.CoercionType.Text : Office.CoercionType.Html }, cb);
                });
              })
              .then(function () { return merken(item, sig); })
              .then(function () { return istText ? null : ExoAnmeldung.block.standMerken(item,
                  { html: sig.html, wert: sig.kennzeichen, hand: sig.handKennung, vorlage: sig.kennung }); })
              .then(function () { return vorlageMelden(item, sig.kennung); })
              // Erst jetzt: Der Kopf sagt „eingesetzt“, fehlt der Block beim Versand, gilt er als gelöscht.
              .then(function () { return zusatzMelden(item, sig, !start && !sig.hand); })
              .then(function () { eingefuegtMelden(sig.vorlage, anlass); });
          });
        });
      })
      .catch(function (e) {
        if (fertig) return;
        var text = 'Gateway-Signatur nicht eingefügt: ' + ((e && (e.errorCode || e.message)) || e);
        hinweis(text);
        melden(text, zugriff, vorlage, routeDa ? 'fehler' : 'fehler_vor_abruf', schritt);
      })
      .then(beenden);
  }

  // Rückmeldung zu den Empfängerzertifikaten, sobald der Absender S/MIME hat (das Gateway
  // antwortet sonst ohne Zustände) und externe Empfänger eingetragen sind — unabhängig vom
  // Auslöser (z. B. #enc) im Betreff. Rein interne Mails: keine Zeile. Eine kurze Zeile am
  // Entwurf; ohne Antwort oder bei Fehler bleibt es still (Beiwerk).
  var ZERT_ID = 'exo-zertifikate';
  function zertifikateWeg(item) {
    try { item.notificationMessages.removeAsync(ZERT_ID); } catch (e) { /* kein Hinweis da */ }
  }
  function zertifikateHinweis() {
    var item = Office.context.mailbox.item;
    if (!item || !EXO_VERFASSEN.zertifikate || !item.notificationMessages) return Promise.resolve();
    return Promise.all([feld(item.subject, function (v) { return v || ''; }), empfaengerHolen(item)]).then(function (w) {
      var betreff = String(w[0]).toLowerCase(), empf = w[1];
      if (!empf) return zertifikateWeg(item);
      return ExoAnmeldung.zertifikateAbruf(EXO_VERFASSEN.zertifikate, anmeldeWeg, empf).then(function (d) {
        if (!d) return zertifikateWeg(item);
        var z = ExoAnmeldung.zertifikatText(d, betreff);
        if (!z) return zertifikateWeg(item);
        hinweis(z.text, ZERT_ID);
      });
    }).catch(function () { /* Beiwerk */ });
  }

  // Der Hinweis hängt an einem eigenen Abruf. Beendet signaturSetzen den Handler vorher
  // (event.completed()), beendet Outlook die Laufzeit, bevor die Zeile erscheint — deshalb
  // wartet das Beenden auf den Hinweis, höchstens ZERT_WARTEN_MS, Fehler still.
  var ZERT_WARTEN_MS = 3000;
  // EIN Weg für Start und Empfängerwechsel: Bei einer Antwort oder Weiterleitung stehen die Empfänger schon beim
  // Start im Entwurf, und es kommt kein Empfängerwechsel mehr. Hinweis und Signatur laufen nebeneinander; nur das
  // Beenden wartet auf den Hinweis (höchstens ZERT_WARTEN_MS).
  function mitZertifikatshinweis(event, anlass) {
    var hinweisFertig = zertifikateHinweis().catch(function () { /* Beiwerk */ });
    var zeitgrenze = new Promise(function (ok) { setTimeout(ok, ZERT_WARTEN_MS); });
    abschlussWarten = Promise.race([hinweisFertig, zeitgrenze]);
    signaturSetzen(event, anlass);
  }
  function beimVerfassen(event) { mitZertifikatshinweis(event, 'start'); }
  function beiEmpfaengern(event) { mitZertifikatshinweis(event, 'empfaenger'); }
  function beiAbsender(event) { signaturSetzen(event, 'absender'); }

  // OWA/neues Outlook laden die HTML-Seite und erwarten die Initialisierung.
  if (Office.onReady) Office.onReady(function () {});
  Office.actions.associate('beimVerfassen', beimVerfassen);
  Office.actions.associate('beiEmpfaengern', beiEmpfaengern);
  Office.actions.associate('beiAbsender', beiAbsender);
})();
