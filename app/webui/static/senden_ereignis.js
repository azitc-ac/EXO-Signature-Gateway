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

  // Platzhalter: fragt nur die Einstellung ab (Vorgabe aus) und sendet immer.
  function beimSenden(event) {
    var fertig = false;
    function senden() { if (fertig) return; fertig = true; event.completed({ allowEvent: true }); }
    setTimeout(senden, 2800);
    try {
      fetch(EXO_SENDEN.einstellung).then(function (r) { return r.ok ? r.json() : null; })
        .then(function () { senden(); }, function () { senden(); });
    } catch (e) { senden(); }
  }

  Office.actions.associate('knopfVerschluesseln', knopfVerschluesseln);
  Office.actions.associate('knopfSignieren', knopfSignieren);
  Office.actions.associate('beimSenden', beimSenden);
})();
