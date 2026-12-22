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
  function zertifikatText(d, betreff, knopf) {
    if (!d) return null;
    var status = d.status || {};
    var alle = Object.keys(status).filter(function (k) { return status[k] !== 'intern'; });
    if (!alle.length) return null;
    var ohne = alle.filter(function (k) { return status[k] !== 'da'; });
    var verlangt = knopf ? !!knopf.gewaehlt
                         : !!d.trigger && String(betreff || '').toLowerCase().indexOf(d.trigger) >= 0;
    var text = 'Alle Empf\u00e4nger haben ein Zertifikat';
    if (ohne.length) {
      text = 'Zertifikat: ' + ohne.length + ' von ' + alle.length + ' Empf\u00e4ngern ohne';
      if (d.portal) {
        text += verlangt ? ' \u2013 die Mail geht \u00fcber das Portal'
                         : ' \u2013 mit ' + (knopf ? '\u201eVerschl\u00fcsseln\u201c' : d.trigger) + ' geht die Mail \u00fcber das Portal';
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
    return weg.anmeldung().then(function (a) {
      return fetch(url + '?empfaenger=' + encodeURIComponent(empfaenger.split(',').slice(0, 20).join(',')),
                   { headers: weg.kopf(a) });
    }).then(function (r) { return r && r.ok ? r.json() : null; });
  }

  return { erstelle: erstelle, zertifikatText: zertifikatText, hinweisSetzen: hinweisSetzen,
           zertifikateAbruf: zertifikateAbruf, asynk: asynk, naaUnterstuetzt: naaUnterstuetzt,
           exchangeRueckfall: exchangeRueckfall, empfaengerListe: empfaengerListe };
}());
