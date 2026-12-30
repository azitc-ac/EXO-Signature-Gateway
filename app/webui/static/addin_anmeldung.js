/* Stille Anmeldung der Outlook-Add-ins beim Gateway — EINE Quelle für
 *   - das Verfassen-Add-in (Ereignis-Laufzeit, /addin/verfassen/laufzeit.js),
 *   - den Aufgabenbereich des Knopf-Add-ins und den Teams-/Outlook-Tab (/self).
 *
 * Reihenfolge:
 *   1. NAA (MSAL createNestablePublicClientApplication + acquireTokenSilent):
 *      Entra-Zugriffstoken über das Konto, mit dem Outlook angemeldet ist.
 *   2. Exchange-Identitätstoken (Office.context.mailbox.getUserIdentityTokenAsync,
 *      Mailbox 1.1) — nur für Konten auf Exchange LOKAL. Microsoft: NAA kennt
 *      nur Microsoft-Konten und Entra-ID-Identitäten; Exchange-Online-Tokens sind
 *      in allen Tenants abgeschaltet, in Exchange lokal weiter unterstützt
 *      (MS Learn, „Nested app auth requirement sets“ und „Exchange identity
 *      token structure“). accountType „enterprise“ heisst laut MS Learn
 *      („Nested app authentication FAQ“): Postfach auf Exchange lokal.
 *   3. Ein Fenster öffnet dieser Baustein NIE — das entscheidet der Aufrufer
 *      (im Ereignis ist es verboten, im Aufgabenbereich der letzte Weg).
 *
 * Läuft auch in der JavaScript-only-Laufzeit von Classic Outlook: kein DOM,
 * kein window, kein localStorage — nur Office, msal, fetch und Promise.
 */
/* global Office, msal */
var ExoAnmeldung = (function () {
  'use strict';

  // NAA-Fehler, die „hier gibt es kein NAA“ bedeuten: MSAL fand keine
  // NAA-Brücke und scheiterte am Browser-Weg (Classic Outlook, Ereignis-
  // Laufzeit ohne Web Crypto: crypto_nonexistent).
  var NAA_FEHLT = { crypto_nonexistent: true, unsupported_method: true };
  // Konten, die nie ein Exchange-Identitätstoken bekommen (Exchange Online:
  // abgeschaltet; Outlook.com/Gmail: laut MS Learn nicht unterstützt).
  var CLOUD = { office365: true, outlookCom: true, gmail: true };

  function asynk(fn) {
    return new Promise(function (ok, fehler) {
      fn(function (r) {
        if (r.status === Office.AsyncResultStatus.Succeeded) ok(r.value);
        else fehler(new Error((r.error && r.error.message) || 'Office-Aufruf fehlgeschlagen'));
      });
    });
  }

  // isSetSupported('NestedAppAuth', '1.1') — die von Microsoft genannte
  // Laufzeitprüfung (im Outlook-Manifest nicht deklarierbar). Ohne Office-Host
  // (Teams-Tab) oder bei unbekannter Antwort: wie bisher NAA versuchen.
  function naaUnterstuetzt() {
    try { return Office.context.requirements.isSetSupported('NestedAppAuth', '1.1') !== false; }
    catch (e) { return true; }
  }

  function kontoArt() {
    try { return String(Office.context.mailbox.userProfile.accountType || ''); }
    catch (e) { return ''; }                     // Mailbox < 1.6 oder kein Office-Host
  }

  // Gibt es den Rückfall überhaupt? Office-Host mit der Schnittstelle, und kein Cloud-Konto.
  function exchangeMoeglich() {
    var mb = null;
    try { mb = Office.context.mailbox; } catch (e) { return false; }
    if (!mb || typeof mb.getUserIdentityTokenAsync !== 'function') return false;
    return CLOUD[kontoArt()] !== true;
  }

  // Nach einem NAA-Fehler: Exchange-Identitätstoken versuchen?
  function exchangeRueckfall(fehler) {
    if (!exchangeMoeglich()) return false;
    if (kontoArt() === 'enterprise' || !naaUnterstuetzt()) return true;
    return NAA_FEHLT[String((fehler && fehler.errorCode) || '')] === true;
  }

  function fehlerText(e) { return String((e && (e.errorCode || e.message)) || e); }

  // konf: {clientId, authority, scope, identkopf, sitzung?}
  function erstelle(konf) {
    var pca = null, sitzungVersucht = false;

    function naaToken() {
      if (typeof msal === 'undefined' || !konf.clientId || !konf.scope) {
        return Promise.reject(new Error('NAA nicht eingerichtet'));
      }
      if (!pca) {
        pca = msal.createNestablePublicClientApplication({
          auth: { clientId: konf.clientId, authority: konf.authority }
        });
      }
      // Nur still — acquireTokenPopup scheidet aus (im Ereignis verboten).
      return pca.then(function (app) {
        return app.acquireTokenSilent({ scopes: [konf.scope] });
      }).then(function (r) { return r.accessToken; });
    }

    function identitaet(naaFehler) {
      return asynk(function (cb) { Office.context.mailbox.getUserIdentityTokenAsync(cb); })
        .then(function (t) { return { art: 'exchange', wert: t }; }, function (e2) {
          throw new Error((naaFehler ? fehlerText(naaFehler) + '; ' : '') +
                          'Exchange-Identität: ' + ((e2 && e2.message) || e2));
        });
    }

    // {art: 'naa'|'exchange', wert} — oder Ablehnung mit dem Grund.
    function anmeldungHolen() {
      if (!naaUnterstuetzt() && exchangeMoeglich()) return identitaet(null);
      return naaToken().then(function (z) { return { art: 'naa', wert: z }; }, function (e) {
        if (!exchangeRueckfall(e)) throw e;
        return identitaet(e);
      });
    }

    // Ein Ereignis ruft die Anmeldung mehrfach nacheinander (Optionen, Zertifikate, Prüfung). Ein Token, das gerade
    // geholt wurde, gilt weiter (NAA-Token leben rund eine Stunde): Der zweite Aufruf wartet nicht noch einmal auf
    // MSAL, und laufen zwei gleichzeitig, teilen sie EINE Anfrage. Nur Erfolge werden gemerkt; ein Fehler bleibt
    // beim nächsten Aufruf frisch versuchbar.
    var TOKEN_MERK_MS = 60 * 1000, merk = null;
    function anmeldung() {
      if (merk && Date.now() - merk.t < TOKEN_MERK_MS) return merk.p;
      var eintrag = { t: Date.now(), p: null };
      eintrag.p = anmeldungHolen().then(null, function (e) { if (merk === eintrag) merk = null; throw e; });
      merk = eintrag;
      return eintrag.p;
    }

    function kopf(a) {
      var k = {};
      if (a.art === 'exchange') k[konf.identkopf] = a.wert;
      else k.Authorization = 'Bearer ' + a.wert;
      return k;
    }

    // Anmeldung → Self-Service-Sitzungsmerkmal (POST konf.sitzung). Je Instanz
    // EIN Versuch — die Seite legt je Aufruf eine an, ein zweiter Aufruf lehnt
    // sofort ab (kein Kreislauf 401 → still → 401 …).
    function sitzung() {
      if (sitzungVersucht) return Promise.reject(new Error('stille Anmeldung schon versucht'));
      sitzungVersucht = true;
      return anmeldung()
        .then(function (a) {
          // ?client= nur fürs Protokoll (Desktop/Web/Handy unterscheidbar).
          var plattform = '';
          try { plattform = String(Office.context.diagnostics.platform || ''); } catch (e) { /* leer */ }
          var ziel = konf.sitzung + (konf.sitzung.indexOf('?') === -1 ? '?' : '&')
                     + 'client=' + encodeURIComponent(plattform);
          return fetch(ziel, { method: 'POST', credentials: 'omit', headers: kopf(a) });
        })
        .then(function (r) {
          if (!r.ok) throw new Error('Gateway antwortet ' + r.status);
          return r.json();
        })
        .then(function (d) {
          if (!d || !d.token) throw new Error('kein Sitzungsmerkmal');
          return d.token;
        });
    }

    return { anmeldung: anmeldung, kopf: kopf, sitzung: sitzung };
  }

  // Alle Empfänger (An, Cc, Bcc) als kommagetrennte Liste, höchstens 100 — das Gateway
  // entscheidet daraus über die Signatur. Ein nicht lesbares Feld zählt als leer.
  function empfaengerListe(item) {
    function liste(obj) {
      if (!obj || typeof obj.getAsync !== 'function') return Promise.resolve([]);
      return asynk(function (cb) { obj.getAsync(cb); }).then(function (v) {
        return (v || []).map(function (e) { return e.emailAddress; }).filter(Boolean);
      }, function () { return []; });
    }
    return Promise.all([liste(item.to), liste(item.cc), liste(item.bcc)])
      .then(function (l) { return l[0].concat(l[1], l[2]).slice(0, 100).join(','); });
  }

  // Zeile zu den Empfängerzertifikaten aus der Antwort des Gateways (status/portal/trigger) — für das
  // Verfassen- und das Senden-Add-in dieselbe. → {text, ohne: [Adressen], alle: n} oder null, wenn kein
  // externer Empfänger eingetragen ist. `betreff` entscheidet, ob der Auslöser (z. B. #enc) schon steht.
  // Mit `knopf` (Senden-Add-in mit dem Knopf „Verschlüsseln“) nennt der Text den Knopf statt des Auslösers im Betreff;
  // `knopf.gewaehlt` ist wahr, wenn der Nutzer „Verschlüsseln“ schon gewählt hat.
  // `d.regel`: Eine Regel im Gateway verschlüsselt diese Mail ohnehin; dann zählt die Wahl des Nutzers nicht.
  function zertifikatText(d, betreff, knopf) {
    if (!d) return null;
    var status = d.status || {};
    var alle = Object.keys(status).filter(function (k) { return status[k] !== 'intern'; });
    if (!alle.length) return null;
    var ohne = alle.filter(function (k) { return status[k] !== 'da'; });
    var verlangt = knopf ? !!knopf.gewaehlt
                         : !!d.trigger && String(betreff || '').toLowerCase().indexOf(d.trigger) >= 0;
    var text = 'Alle Empf\u00e4nger haben ein Zertifikat';
    if (d.regel) {
      if (ohne.length) text = 'Zertifikat: ' + ohne.length + ' von ' + alle.length + ' Empf\u00e4ngern ohne';
      text += ' \u2013 Regel deiner IT: ' + (!ohne.length ? 'Die Mail wird verschl\u00fcsselt'
        : d.portal ? 'Die Mail geht \u00fcber das E-Mail-Portal' : 'Unverschl\u00fcsselt wird sie nicht zugestellt');
    } else if (ohne.length) {
      text = 'Zertifikat: ' + ohne.length + ' von ' + alle.length + ' Empf\u00e4ngern ohne';
      if (d.portal) {
        text += verlangt ? ' \u2013 die Mail geht \u00fcber das E-Mail-Portal'
                         : ' \u2013 mit ' + (knopf ? '\u201eVerschl\u00fcsseln\u201c' : d.trigger) + ' geht die Mail \u00fcber das E-Mail-Portal';
      }
    }
    return { text: text, ohne: ohne, alle: alle.length };
  }

  // Infoleiste am Entwurf (höchstens 150 Zeichen, Beiwerk: ein Fehler ändert nichts). `symbol` ist die Kennung eines
  // Bildes aus dem Manifest des Add-ins (Pflicht: jedes Add-in übergibt seine eigene Bild-ID, es gibt keine gemeinsame Vorgabe).
  // `symbol`: Bild-ID aus dem Manifest oder mehrere in Rangfolge. Lehnt Outlook eine ab (steht nicht im Manifest
  // dieses Postfachs), kommt die nächste.
  function hinweisSetzen(text, kennung, symbol) {
    var bilder = [].concat(symbol);
    try {
      Office.context.mailbox.item.notificationMessages.replaceAsync(kennung, {
        type: Office.MailboxEnums.ItemNotificationMessageType.InformationalMessage,
        message: String(text).slice(0, 150), icon: bilder[0], persistent: false
      }, function (r) {
        if (r && r.status === 'failed' && bilder.length > 1) hinweisSetzen(text, kennung, bilder.slice(1));
      });
    } catch (e) { /* Hinweis ist Beiwerk */ }
  }

  // Zustand der Empfängerzertifikate (ein gebündelter Abruf, höchstens 20 Adressen) mit der Anmeldung
  // von `weg` (ExoAnmeldung.erstelle). → Antwort des Gateways oder null (kein Erfolg); scheitert die
  // Anmeldung, wird abgelehnt — der Aufrufer entscheidet, ob das still bleibt.
  function zertifikateAbruf(url, weg, empfaenger) {
    var item = Office.context.mailbox.item || {};
    return Promise.all([weg.anmeldung(), vonHolen(item)]).then(function (w) {
      return fetch(url + '?empfaenger=' + encodeURIComponent(empfaenger.split(',').slice(0, 20).join(','))
                   + (w[1] ? '&von=' + encodeURIComponent(w[1]) : ''), { headers: weg.kopf(w[0]) });
    }).then(function (r) { return r && r.ok ? r.json() : null; });
  }

  // Zu `<div ...>` ab Position `ab` (direkt hinter dem öffnenden Tag) das Ende des
  // zugehörigen `</div>` — verschachtelte Divs mitgezählt; -1 bei kaputtem HTML.
  function divEnde(lower, ab) {
    var pos = ab, tiefe = 1;
    while (tiefe) {
      var auf = lower.indexOf('<div', pos), zu = lower.indexOf('</div>', pos);
      if (zu === -1) return -1;
      if (auf !== -1 && auf < zu) { tiefe++; pos = auf + 4; } else { tiefe--; pos = zu + 6; }
    }
    return pos;
  }

  // Von-Adresse des Entwurfs (Mailbox 1.7) — weicht sie vom angemeldeten
  // Nutzer ab, schreibt jemand aus einem geteilten Postfach. Fehlt die
  // Schnittstelle oder scheitert sie: leer, alles wie bisher.
  function vonHolen(item) {
    if (!item.from || typeof item.from.getAsync !== 'function') return Promise.resolve('');
    return asynk(function (cb) { item.from.getAsync(cb); })
      .then(function (v) { return (v && v.emailAddress) || ''; }, function () { return ''; });
  }

  // Betreff und Empfänger des Entwurfs — Rückfall, wenn Outlook keine
  // conversationId liefert (iOS im Antwortentwurf). Fehlt eine API oder
  // scheitert sie, bleibt der Wert leer; das Gateway kommt damit zurecht.
  function feld(obj, umwandeln) {
    if (!obj || typeof obj.getAsync !== 'function') return Promise.resolve('');
    return asynk(function (cb) { obj.getAsync(cb); }).then(umwandeln, function () { return ''; });
  }

  function adressliste(v) {
    return (v || []).map(function (e) { return e.emailAddress; }).filter(Boolean)
      .slice(0, 20).join(',');
  }

  function antwortAngaben(item, art) {
    return Promise.all([
      feld(item.subject, function (v) { return String(v || ''); }),
      feld(item.to, adressliste),
      // Cc unterscheidet „Allen antworten“ auf die eigene Mail von „Antworten“
      // auf die des Empfängers. null = nicht lesbar (dann zählt nur An).
      item.cc && typeof item.cc.getAsync === 'function'
        ? asynk(function (cb) { item.cc.getAsync(cb); }).then(adressliste, function () { return null; })
        : Promise.resolve(null)
    ]).then(function (w) {
      // inReplyTo (Mailbox 1.14) nennt die beantwortete Mail genau; wo es
      // fehlt (Outlook mobil bis 1.5), sucht das Gateway sie über Unterhaltung, Betreff und Empfänger heraus.
      var bezug = '';
      try { bezug = item.inReplyTo || ''; } catch (e) { /* ältere Clients */ }
      return { art: art, bezug: bezug, konversation: item.conversationId || '',
               betreff: w[0], an: w[1], cc: w[2] };
    });
  }

  // Die Angaben zur beantworteten Mail als Teil der Abfrage ('' bei einer neuen Mail).
  function antwortAdresse(antwort) {
    if (!antwort) return '';
    var a = '&art=' + encodeURIComponent(antwort.art);
    if (antwort.bezug) a += '&bezug=' + encodeURIComponent(antwort.bezug);
    if (antwort.konversation) a += '&konversation=' + encodeURIComponent(antwort.konversation);
    if (antwort.betreff) a += '&betreff=' + encodeURIComponent(antwort.betreff.slice(0, 255));
    if (antwort.an) a += '&an=' + encodeURIComponent(antwort.an);
    if (antwort.cc !== null) a += '&cc=' + encodeURIComponent(antwort.cc);
    return a;
  }

  // ── Der eingesetzte Block (Signatur, Banner, Disclaimer) ───────────────────
  // Gegenstück zu addin_block.py: Kennzeichen im Kopf lesen und prüfen, ob der Block im Entwurf noch
  // unverändert dasteht. Verglichen werden nur Buchstaben und Ziffern des sichtbaren Textes; Tags,
  // Leerraum und Sonderzeichen schreibt jeder Client um.
  var block = (function () {
    // Ab hier beginnt das Zitat einer Antwort (dieselben Merkmale wie in addin_compose.html, _QUOTE_RES).
    var ZITAT = new RegExp('<blockquote\\b|<div\\b[^>]*(?:\\bid\\s*=\\s*["\']?(?:x_)?(?:divrplyfwdmsg|divfwdmsg)|' +
      '\\bclass\\s*=\\s*["\'][^"\']*(?:gmail_quote|yahoo_quoted|moz-cite-prefix)|' +
      'style\\s*=\\s*["\'][^"\']*border-top\\s*:\\s*solid)', 'i');

    function kern(html) {
      return String(html || '').replace(/<!--[\s\S]*?-->/g, '').replace(/<(style|script)\b[\s\S]*?<\/\1>/gi, '')
        .replace(/<[^>]*>/g, '').replace(/&#?[A-Za-z0-9_]+;/g, '').replace(/[^A-Za-z0-9]+/g, '');
    }

    // Wert eines Feldes aus dem Kennzeichen „banner; stand=…; block=…“.
    function angabe(wert, name) {
      var felder = String(wert || '').split(';');
      for (var i = 1; i < felder.length; i++) {
        var f = felder[i].trim();
        if (f.indexOf(name + '=') === 0) return f.slice(name.length + 1).trim();
      }
      return '';
    }

    // Wo endet in `k` ein Textstück mit diesem Abdruck („Länge-Prüfwert“)? -1 = nirgends. Gleitendes Fenster.
    function fundEnde(k, abdruck) {
      var n = parseInt(abdruck, 10), ziel = parseInt(String(abdruck).split('-')[1], 16), M = 2147483647;
      if (!(n > 0) || k.length < n) return -1;
      var h = 0, hoch = 1, i;
      for (i = 0; i < n; i++) { h = (h * 257 + k.charCodeAt(i)) % M; if (i) hoch = (hoch * 257) % M; }
      for (i = n; ; i++) {
        if (h === ziel) return i;
        if (i >= k.length) return -1;
        // hoch·Zeichen bleibt unter 2^38, der Rest unter 2^40: genau in 53 Bit.
        h = (h - (hoch * k.charCodeAt(i - n)) % M + M) % M;
        h = (h * 257 + k.charCodeAt(i)) % M;
      }
    }

    function zitatAb(html) { var z = html.search(ZITAT); return z < 0 ? html.length : z; }

    function steht(html, abdruck) {
      var eigen = html.slice(0, zitatAb(html));
      // Outlook im Web hält die Signatur in div#Signature. Steht dort mehr als unser Block, hat jemand
      // hineingeschrieben; beim Neusetzen ginge das verloren.
      var h = /<div\b[^>]*\bid\s*=\s*["']?Signature(?![\w-])["']?[^>]*>/i.exec(eigen);
      if (h) {
        var ende = divEnde(eigen.toLowerCase(), h.index + h[0].length);
        if (ende < 0) return false;
        eigen = eigen.slice(h.index, ende);
      }
      var k = kern(eigen), n = parseInt(abdruck, 10);
      if (n === 0) {                                        // Block ohne Text: nur Bild
        var m = /<div\b[^>]*\bid\s*=\s*["']?(?:x_)?exo-(?:sig|zusatz)-s(?![\w-])["']?[^>]*>/i.exec(eigen);
        if (!m) return false;
        var bis = divEnde(eigen.toLowerCase(), m.index + m[0].length);
        return bis > 0 && /<img\b/i.test(eigen) && !kern(h ? eigen : eigen.slice(m.index, bis));
      }
      // Ohne div#Signature (Outlook classic) ist nicht zu sehen, wo der Signaturbereich endet. Der Block muss dann
      // das Letzte vor dem Zitat sein: Text dahinter kann hineingeschrieben sein und ginge beim Neusetzen verloren.
      if (h) return k.length === n && fundEnde(k, abdruck) >= 0;
      return amEnde(k, abdruck) || linieImBlock(html, k.length, abdruck);
    }

    function amEnde(k, abdruck) {
      var n = parseInt(abdruck, 10);
      return k.length >= n && fundEnde(k.slice(k.length - n), abdruck) >= 0;
    }

    // Eine Linie über Banner oder Disclaimer schreibt Word so um, dass sie wie der Beginn eines Zitats aussieht.
    // Beginnt der Block vor der ersten Fundstelle (`p` Zeichen Text) und reicht über sie hinaus, ist sie seine
    // eigene; enden muss er dann an einer späteren oder am Ende der Mail.
    function linieImBlock(html, p, abdruck) {
      var n = parseInt(abdruck, 10), alle = new RegExp(ZITAT.source, 'gi'), stellen = [html.length], m,
        linie = /border-top[^"']*$/i.test((ZITAT.exec(html) || [''])[0]);   // Zitat-Elemente gehören nie zum Block
      while ((m = alle.exec(html)) !== null) stellen.push(m.index);
      return stellen.some(function (z) {
        var k = kern(html.slice(0, z));
        return k.length > p && (k.length - n < p || (linie && k.length - n === p)) && amEnde(k, abdruck);
      });
    }

    // Nicht jeder Client gibt den Block so heraus, wie er gesetzt wurde: Er kann umgeschrieben sein oder, solange
    // niemand den Text angefasst hat, ganz fehlen (Outlook classic, office-js #3104). Deshalb merkt sich das Add-in
    // gleich nach dem Setzen, was es liest: Kommt später genau dasselbe, hat niemand etwas geändert.
    var STAND = 'exoLesestand';
    function pruefwert(text) {
      var h = 0;
      for (var i = 0; i < text.length; i++) h = (h * 257 + text.charCodeAt(i)) % 2147483647;
      return text.length + '-' + h.toString(16);
    }
    function holeHtml(item) { return asynk(function (cb) { item.body.getAsync(Office.CoercionType.Html, cb); }); }

    // Der Block in Stücken: An ihnen ist zu sehen, ob von einem Block noch etwas dasteht.
    function teile(html) {
      var k = kern(html), n = Math.max(8, Math.ceil(k.length / 6)), aus = [];
      for (var i = 0; i < k.length; i += n) if (k.length - i >= 8 || !i) aus.push(pruefwert(k.slice(i, i + n)));
      return aus;
    }
    // Ist vom Block nichts mehr da? Nur mit gemerkten Stücken zu beantworten, sonst nein.
    function fehltGanz(html, stand, block) {
      if (!stand || angabe(stand.wert, 'block') !== block || !stand.teile || !stand.teile.length) return false;
      var k = kern(html.slice(0, zitatAb(html)));
      return !stand.teile.some(function (t) { return fundEnde(k, t) >= 0; });
    }

    // Nach jedem Setzen des Blocks aufrufen, `was` = {html, wert: Kennzeichen, hand, vorlage} wie in den Köpfen. Diese
    // Ablage ist zugleich die zweite Quelle für `lesen`. Beiwerk: Ein Fehler ändert nichts am Einfügen.
    function standMerken(item, was) {
      var abdruck = angabe(was.wert, 'block');
      if (!abdruck || !item.sessionData || typeof item.sessionData.setAsync !== 'function') return Promise.resolve();
      var lesbar = item.body && typeof item.body.getAsync === 'function';
      return (lesbar ? holeHtml(item).catch(function () { return null; }) : Promise.resolve(null)).then(function (html) {
        var m = { wert: was.wert, hand: was.hand || '', vorlage: was.vorlage || '', teile: teile(was.html) };
        if (typeof html === 'string') { m.stand = pruefwert(html); m.lesbar = steht(html, abdruck); }
        return asynk(function (cb) { item.sessionData.setAsync(STAND, JSON.stringify(m), cb); });
      }).catch(function () { /* ohne Merker gilt der Block im Zweifel als geändert */ });
    }

    function gemerkterStand(item) {
      if (!item.sessionData || typeof item.sessionData.getAsync !== 'function') return Promise.resolve(null);
      return asynk(function (cb) { item.sessionData.getAsync(STAND, cb); })
        .then(function (v) {
          var m = v ? JSON.parse(v) : null;
          return m && typeof m.wert === 'string' ? m : null;
        }).catch(function () { return null; });
    }

    // Was das Add-in liest, für das Protokoll des Gateways: nur Zahlen und Ja/Nein, nie Text aus der Mail.
    // Kurz halten: Die ganze Meldung ist auf 300 Zeichen begrenzt.
    function befund(html, abdruck, stand) {
      var ganz = kern(html), vor = kern(html.slice(0, zitatAb(html))), ende = fundEnde(ganz, abdruck);
      return 'gelesen ' + html.length + ', Text ' + ganz.length + ', vor Zitat ' + vor.length +
        ', Block ' + (parseInt(abdruck, 10) || 0) + (ende < 0 ? ' nicht gefunden' : ' gefunden, dahinter ' + (ganz.length - ende)) +
        (!stand || !stand.stand ? '; kein Lesestand' : '; nach Einf\u00fcgen ' + parseInt(stand.stand, 10) +
          (angabe(stand.wert, 'block') === abdruck ? '' : ' (anderer Block ' + parseInt(angabe(stand.wert, 'block'), 10) + ')') +
          ', Block lesbar ' + (stand.lesbar ? 'ja' : 'nein') + ', gleich ' + (stand.stand === pruefwert(html) ? 'ja' : 'nein'));
    }

    // Promise<{ja, fehlt, grund}>; `grund` nennt auch bei ja, was gelesen wurde. Ohne Lese-API gilt auf dem Handy der Signaturbereich als unberührt (Outlook ersetzt dort
    // nur ihn), sonst im Zweifel nein.
    function pruefen(item, abdruck, mobil) {
      if (!abdruck) return Promise.resolve({ ja: false, grund: 'kein Abdruck' });
      if (!item.body || typeof item.body.getAsync !== 'function') return Promise.resolve({ ja: !!mobil, grund: 'Lesen nicht m\u00f6glich' });
      return holeHtml(item)
        .then(function (html) {
          if (typeof html !== 'string') return { ja: false, grund: 'nichts gelesen' };
          return gemerkterStand(item).then(function (stand) {
            return { ja: steht(html, abdruck) ||
                         !!stand && angabe(stand.wert, 'block') === abdruck && stand.stand === pruefwert(html),
                     fehlt: fehltGanz(html, stand, abdruck), grund: befund(html, abdruck, stand) };
          });
        }, function (e) { return { ja: !!mobil, grund: 'Lesen gescheitert: ' + ((e && (e.errorCode || e.code || e.name)) || 'unbekannt') }; });
    }

    // Köpfe am Entwurf → {wert: Kennzeichen, hand: Kennung der von Hand gewählten Vorlage, vorlage}; ohne API leer.
    // Gelesen wird unabhängig von der Schreibweise: Outlook gibt den Namen nicht überall so zurück, wie er gesetzt wurde.
    function koepfe(item, konf) {
      var leer = { wert: '', hand: '', vorlage: '' };
      if (!item.internetHeaders || typeof item.internetHeaders.getAsync !== 'function' || !konf.zusatzkopf) {
        return Promise.resolve(leer);
      }
      var namen = [konf.zusatzkopf, konf.handkopf, konf.vorlagekopf].filter(Boolean);
      return asynk(function (cb) { item.internetHeaders.getAsync(namen, cb); }).then(function (w) {
        var klein = {};
        Object.keys(w || {}).forEach(function (n) { klein[n.toLowerCase()] = w[n]; });
        function wert(n) { return String(klein[String(n || '').toLowerCase()] || ''); }
        var hand = wert(konf.handkopf);
        return { wert: wert(konf.zusatzkopf), hand: hand === 'nein' ? '' : hand, vorlage: wert(konf.vorlagekopf) };
      }, function () { return leer; });
    }

    // Was zuletzt eingesetzt wurde. Zwei Quellen: die Köpfe und die Ablage im Entwurf (sessionData, von standMerken).
    // Nicht jeder Client zeigt dem Ereignis die Köpfe, die der Aufgabenbereich gesetzt hat, und die Ablage kann je
    // Add-in getrennt sein. Nennen beide verschiedene Blöcke, gilt der, der wirklich im Entwurf steht.
    function lesen(item, konf) {
      return Promise.all([gemerkterStand(item), koepfe(item, konf)]).then(function (q) {
        var s = q[0], k = q[1], bs = s && angabe(s.wert, 'block'), bk = angabe(k.wert, 'block');
        if (!bs) return k;
        if (!bk || bs === bk) return s;
        return pruefen(item, bs, false).then(function (a) {
          return a.ja ? s : pruefen(item, bk, false).then(function (b) { return b.ja ? k : s; });
        });
      });
    }

    return { kern: kern, angabe: angabe, zitatAb: zitatAb, steht: steht, befund: befund, pruefen: pruefen,
             standMerken: standMerken, lesen: lesen };
  }());

  return { erstelle: erstelle, zertifikatText: zertifikatText, hinweisSetzen: hinweisSetzen,
           zertifikateAbruf: zertifikateAbruf, asynk: asynk, naaUnterstuetzt: naaUnterstuetzt,
           exchangeRueckfall: exchangeRueckfall, empfaengerListe: empfaengerListe,
           feld: feld, vonHolen: vonHolen, antwortAngaben: antwortAngaben, antwortAdresse: antwortAdresse,
           divEnde: divEnde, block: block };
}());
