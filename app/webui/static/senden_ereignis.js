/* Add-in „Senden & S/MIME“ — Laufzeit (JS-only, ohne DOM).
 *
 * Knöpfe: setzen die Kopfzeile X-Exo-Smime (verschluesseln | signieren | keine)
 * per internetHeaders.setAsync; ein zweiter Druck auf denselben Knopf schaltet
 * auf „keine“ zurück. Das Gateway wertet die Kopfzeile noch nicht aus.
 * Beim Senden (OnMessageSend, SendMode PromptUser): Einstellung beim Gateway
 * abfragen, höchstens 3 s; die Nachricht wird in JEDEM Fall gesendet.
 * Jeder Weg endet in event.completed(). */
(function () {
  var KOPF = EXO_SENDEN.kopf;
  var HINWEIS_ID = 'exo-senden';
  // Stille Anmeldung (NAA → Exchange-Identität) aus dem gemeinsamen Baustein; ohne
  // Token bleibt es beim Senden wie bisher.
  var anmeldeWeg = ExoAnmeldung.erstelle(EXO_SENDEN);
  var TEXT = { verschluesseln: 'Wird verschlüsselt gesendet', signieren: 'Wird signiert gesendet',
               keine: 'Wird ohne S/MIME gesendet' };

  function hinweis(text) {
    try {
      Office.context.mailbox.item.notificationMessages.replaceAsync(HINWEIS_ID, {
        type: Office.MailboxEnums.ItemNotificationMessageType.InformationalMessage,
        message: String(text).slice(0, 150), icon: 'icon16', persistent: false
      });
    } catch (e) { /* Beiwerk */ }
  }

  function lesen(item) {
    return new Promise(function (ok) {
      try {
        if (!item.internetHeaders || typeof item.internetHeaders.getAsync !== 'function') return ok('keine');
        item.internetHeaders.getAsync([KOPF], function (r) {
          var w = r && r.status === Office.AsyncResultStatus.Succeeded && r.value ? r.value[KOPF] : '';
          ok(w === 'verschluesseln' || w === 'signieren' ? w : 'keine');
        });
      } catch (e) { ok('keine'); }
    });
  }

  function setzen(item, wert) {
    return new Promise(function (ok) {
      try {
        var o = {}; o[KOPF] = wert;
        item.internetHeaders.setAsync(o, function (r) {
          ok(!!r && r.status === Office.AsyncResultStatus.Succeeded);
        });
      } catch (e) { ok(false); }
    });
  }

  function umschalten(event, ziel) {
    var item = Office.context.mailbox.item;
    if (!item || !item.internetHeaders) {
      hinweis('Dieser Outlook-Client unterstützt das Setzen nicht');
      return event.completed();
    }
    lesen(item).then(function (jetzt) {
      var neu = jetzt === ziel ? 'keine' : ziel;
      return setzen(item, neu).then(function (ok) { hinweis(ok ? TEXT[neu] : 'Konnte nicht gesetzt werden'); });
    }).catch(function () { /* Beiwerk */ }).then(function () { event.completed(); });
  }

  function knopfVerschluesseln(event) { umschalten(event, 'verschluesseln'); }
  function knopfSignieren(event) { umschalten(event, 'signieren'); }

  var asynk = ExoAnmeldung.asynk;
  var GRENZE_MS = 4500;          // Outlook wartet still höchstens 5 s auf den Handler

  function adressen(obj) {
    return asynk(function (cb) { obj.getAsync(cb); }).then(function (v) {
      return (v || []).map(function (e) { return e.emailAddress; }).filter(Boolean);
    }, function () { return []; });
  }

  function kennungLesen(item) {
    return new Promise(function (ok) {
      try {
        item.internetHeaders.getAsync([EXO_SENDEN.vorlagekopf], function (r) {
          ok(r && r.status === Office.AsyncResultStatus.Succeeded && r.value
             ? String(r.value[EXO_SENDEN.vorlagekopf] || '') : '');
        });
      } catch (e) { ok(''); }
    });
  }

  // Schlussprüfung: Hat das Verfassen-Add-in eine andere Vorlage gesetzt, als die Route jetzt
  // für Von und Empfänger nennt (Wechsel nach dem letzten Ereignis, Client ohne Ereignis),
  // wird die Signatur EINMAL getauscht. Gesetzt wird nur bei bekannter Abweichung:
  //  - ohne Kennung im Kopf (Verfassen-Add-in lief nicht / Handy) bleibt alles, wie es ist,
  //  - Antwort, Weiterleitung und Nur-Text bleiben unberührt (dort entscheidet die Konversation).
  // Der Kopf zeigt, was das Verfassen-Add-in GESETZT hat, nicht, was im Text steht.
  // `stopp()` meldet, dass die Zeitgrenze schon verstrichen ist: dann wird nichts mehr geschrieben.
  function pruefen(item, stopp) {
    if (!item || !item.body || typeof item.body.setSignatureAsync !== 'function' ||
        typeof item.getComposeTypeAsync !== 'function' || !item.internetHeaders) return Promise.resolve();
    var anmeldung, kennung;
    return asynk(function (cb) { item.getComposeTypeAsync(cb); }).then(function (art) {
      if (!art || art.composeType !== 'newMail') return null;
      return asynk(function (cb) { item.body.getTypeAsync(cb); }).then(function (typ) {
        return typ === Office.CoercionType.Html ? kennungLesen(item) : '';
      });
    }).then(function (alt) {
      if (!alt) return null;
      kennung = alt;
      return anmeldeWeg.anmeldung();
    }).then(function (a) {
      if (!a) return null;
      anmeldung = a;
      return Promise.all([
        asynk(function (cb) { item.from.getAsync(cb); }).then(function (v) { return (v && v.emailAddress) || ''; },
                                                           function () { return ''; }),
        Promise.all([adressen(item.to), adressen(item.cc), adressen(item.bcc)])
          .then(function (l) { return l[0].concat(l[1], l[2]).slice(0, 100).join(','); })]);
    }).then(function (w) {
      if (!w) return null;
      var plattform = '';
      try { plattform = String(Office.context.diagnostics.platform || ''); } catch (e) { /* leer */ }
      var adresse = EXO_SENDEN.api + '?client=' + encodeURIComponent(plattform) + '&anlass=senden';
      if (w[0]) adresse += '&von=' + encodeURIComponent(w[0]);
      if (w[1]) adresse += '&empfaenger=' + encodeURIComponent(w[1]);
      return fetch(adresse, { headers: anmeldeWeg.kopf(anmeldung) });
    }).then(function (r) {
      if (!r) return null;
      if (!r.ok) throw new Error('Gateway antwortet ' + r.status);
      return r.json();
    }).then(function (d) {
      if (!d || !d.html || !d.vorlage_kennung || d.vorlage_kennung === kennung || stopp()) return null;
      return asynk(function (cb) {
        item.body.setSignatureAsync(d.html, { coercionType: Office.CoercionType.Html }, cb);
      }).then(function () {
        var o = {}; o[EXO_SENDEN.vorlagekopf] = d.vorlage_kennung;
        return asynk(function (cb) { item.internetHeaders.setAsync(o, cb); }).catch(function () { /* Beiwerk */ });
      }).then(function () { hinweis('Signatur vor dem Senden angepasst'); });
    });
  }

  // Fragt die Einstellung ab (Vorgabe aus) und prüft bei „an“ die Signatur; sendet in JEDEM Fall.
  function beimSenden(event) {
    var fertig = false;
    function senden() { if (fertig) return; fertig = true; event.completed({ allowEvent: true }); }
    setTimeout(senden, GRENZE_MS);
    try {
      fetch(EXO_SENDEN.einstellung).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d || d.aktiv !== true) return null;
          return pruefen(Office.context.mailbox.item, function () { return fertig; });
        })
        .then(function () { senden(); }, function () { senden(); });
    } catch (e) { senden(); }
  }

  Office.actions.associate('knopfVerschluesseln', knopfVerschluesseln);
  Office.actions.associate('knopfSignieren', knopfSignieren);
  Office.actions.associate('beimSenden', beimSenden);
})();
