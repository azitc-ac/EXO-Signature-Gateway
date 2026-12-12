/* Add-in „Senden & S/MIME“ — Laufzeit (JS-only, ohne DOM).
 *
 * Knöpfe: setzen die Kopfzeile X-Exo-Smime (verschluesseln | signieren | keine)
 * per internetHeaders.setAsync; ein zweiter Druck auf denselben Knopf schaltet
 * auf „keine“ zurück. Das Gateway wertet die Kopfzeile noch nicht aus.
 * Beim Senden (OnMessageSend, SendMode SoftBlock): Einstellung beim Gateway
 * abfragen, höchstens 3 s; die Nachricht wird in JEDEM Fall gesendet.
 * Jeder Weg endet in event.completed().
 *
 * SCHUTZ UND KOMFORT: Die Prüfung beim Senden ist Bedienkomfort, kein Sicherheitsmerkmal.
 * Sie kann ausfallen (Zeitgrenze, Fehler, Gateway nicht erreichbar, Client ohne Ereignis,
 * Handy) und gibt die Nachricht dann frei. Der Schutz sitzt allein im Gateway: Verlangt
 * eine Mail Verschlüsselung und gibt es für einen Empfänger kein Zertifikat, geht sie dort
 * nie im Klartext hinaus (Bericht an den Absender statt Zustellung).
 *
 * Weitere Ereignisse (OnNewMessageCompose, OnMessageRecipientsChanged,
 * OnMessageFromChanged, OnInfoBarDismissClicked) sind im Manifest eingetragen, damit das
 * Verhalten später ohne neue Bereitstellung vom Gateway kommt. Ab Werk kehren sie sofort
 * zurück; auf dem Handy (nur die ersten drei) läuft ein Add-in nach dem anderen, höchstens
 * 60 s (MS Learn) — ein Handler, der etwas tut, muss deshalb schnell und begrenzt sein. */
(function () {
  // Die Handler werden ZUERST registriert: Wirft später im Skript etwas beim Laden, kennt Outlook
  // die Handler trotzdem und wartet nicht bis zu seiner eigenen Zeitgrenze. Funktionsdeklarationen
  // sind hochgezogen; alles, was sie brauchen, wird erst beim Aufruf gelesen.
  try { if (Office.onReady) Office.onReady(function () {}); } catch (e) { /* Beiwerk */ }
  try {
    Office.actions.associate('knopfVerschluesseln', knopfVerschluesseln);
    Office.actions.associate('knopfSignieren', knopfSignieren);
    Office.actions.associate('beimSenden', beimSenden);
    Office.actions.associate('smimeNeueMail', function (e) { ereignis('neueMail', e); });
    Office.actions.associate('smimeEmpfaenger', function (e) { ereignis('empfaenger', e); });
    Office.actions.associate('smimeAbsender', function (e) { ereignis('absender', e); });
    Office.actions.associate('smimeInfoleiste', function (e) { ereignis('infoleiste', e); });
  } catch (e) { diagnose('Registrierung: ' + fehlerText(e)); }
  try {
    window.addEventListener('error', function (ev) {
      diagnose('Skriptfehler: ' + fehlerText(ev && (ev.error || ev.message)));
    });
  } catch (e) { /* Beiwerk */ }

  var KOPF = EXO_SENDEN.kopf;
  var HINWEIS_ID = 'exo-senden';
  // Stille Anmeldung (NAA → Exchange-Identität) aus dem gemeinsamen Baustein; ohne
  // Token bleibt es beim Senden wie bisher.
  var anmeldeWeg = ExoAnmeldung.erstelle(EXO_SENDEN);
  var KNOPF_GRENZE_MS = 3500;    // ein Knopfdruck endet spätestens dann mit event.completed()
  var TEXT = { verschluesseln: 'Wird verschlüsselt gesendet', signieren: 'Wird signiert gesendet',
               keine: 'Wird ohne S/MIME gesendet' };

  // Fehler ins Gateway-Protokoll (dieselbe Meldeführung wie das Verfassen-Add-in, ohne Anmeldung):
  // Der Hinweis in Outlook sieht nur der Anwender. Ein gescheiterter Bericht bleibt folgenlos.
  function fehlerText(e) { return String((e && (e.errorCode || e.message)) || e); }
  var gemeldetDiagnose = {};
  function diagnose(text) {
    try {
      var t = String(text).slice(0, 300);
      if (gemeldetDiagnose[t] || !EXO_SENDEN.meldung) return;
      gemeldetDiagnose[t] = true;
      var adresse = '';
      try { adresse = String(Office.context.mailbox.userProfile.emailAddress || ''); } catch (e) { /* leer */ }
      fetch(EXO_SENDEN.meldung, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ quelle: 'senden', text: t, client: plattform(), postfach: adresse })
      }).catch(function () { /* Beiwerk */ });
    } catch (e) { /* Beiwerk */ }
  }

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
    var fertig = false;
    function beenden() {
      if (fertig) return;
      fertig = true;
      try { event.completed(); } catch (e) { /* nichts mehr zu tun */ }
    }
    // Harte Grenze: Kein Hänger (Anmeldung, Kopfzeilen lesen/setzen) hält den Knopf länger auf.
    setTimeout(function () {
      if (!fertig) diagnose('Knopf: Zeitgrenze erreicht (' + ziel + ')');
      beenden();
    }, KNOPF_GRENZE_MS);
    try {
      var item = Office.context.mailbox.item;
      var meldung = meldenBegrenzt();      // Fassung melden — auch, wer nur klickt und nie sendet, wird gemessen
      if (!item || !item.internetHeaders) {
        hinweis('Dieser Outlook-Client unterstützt das Setzen nicht');
        meldung.then(beenden, beenden);
        return;
      }
      var haupt = lesen(item).then(function (jetzt) {
        var neu = jetzt === ziel ? 'keine' : ziel;
        return setzen(item, neu).then(function (ok) { hinweis(ok ? TEXT[neu] : 'Konnte nicht gesetzt werden'); });
      }).catch(function () { /* Beiwerk */ });
      Promise.all([haupt, meldung]).then(beenden, beenden);
    } catch (e) {
      diagnose('Knopf: ' + fehlerText(e));
      beenden();
    }
  }

  function knopfVerschluesseln(event) { umschalten(event, 'verschluesseln'); }
  function knopfSignieren(event) { umschalten(event, 'signieren'); }

  var asynk = ExoAnmeldung.asynk;
  var GRENZE_MS = 3000;          // harte Grenze beim Senden; Outlook zeigt nach 5 s einen Fortschrittsdialog

  // Ereignisse ohne Wirkung ab Werk: zählen und sofort zurückkehren, nichts lesen, nichts abrufen.
  // Der Zähler zeigt dem Gateway, OB und wie oft Outlook die Handler ausführt — bevor sie etwas
  // bewirken. Gemeldet wird gebündelt, höchstens alle 30 s je Laufzeit, ohne Anmeldung und ohne Adresse;
  // ein Fehler dabei ändert nichts (Beiwerk). Der Abschluss des Ereignisses wartet nie darauf.
  var zaehler = {}, zuletztGemeldet = 0, ZAEHLER_ABSTAND_MS = 30000;
  function zaehlerMelden() {
    try {
      if (!EXO_SENDEN.zaehler) return;
      var z = zaehler; zaehler = {}; zuletztGemeldet = Date.now();
      fetch(EXO_SENDEN.zaehler, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ client: plattform(), z: z }), keepalive: true }).catch(function () { /* Beiwerk */ });
    } catch (e) { /* Beiwerk */ }
  }
  function ereignis(name, event) {
    try {
      zaehler[name] = (zaehler[name] || 0) + 1;
      if (Date.now() - zuletztGemeldet >= ZAEHLER_ABSTAND_MS) zaehlerMelden();
    } catch (e) { /* Beiwerk */ }
    sofortFertig(event);
  }
  function sofortFertig(event) {
    try { event.completed(); } catch (e) { /* nichts mehr zu tun */ }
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
        ExoAnmeldung.empfaengerListe(item)]);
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

  // Meldet dem Gateway die Fassung dieses Codes (Client + js), einmal je Tag und Client; das
  // Gateway hält sie fest, damit sichtbar ist, ob und wann Outlook das Add-in ausführt.
  // Beiwerk: Ein Fehler hier ändert nichts am Senden.
  var MELDE_KEY = 'exoSendenGemeldet';
  function tag() { var d = new Date(); return d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate(); }
  function plattform() {
    try { return String(Office.context.diagnostics.platform || ''); } catch (e) { return ''; }
  }
  function schonGemeldet() {
    try { return window.localStorage.getItem(MELDE_KEY) === tag() + '|' + EXO_SENDEN.fassung + '|' + plattform(); }
    catch (e) { return false; }
  }
  function melden() {
    if (!EXO_SENDEN.laufzeit || schonGemeldet()) return Promise.resolve();
    return anmeldeWeg.anmeldung().then(function (a) {
      if (!a) return null;
      return fetch(EXO_SENDEN.laufzeit + '?client=' + encodeURIComponent(plattform())
                   + '&js=' + encodeURIComponent(EXO_SENDEN.fassung || ''), { headers: anmeldeWeg.kopf(a) });
    }).then(function (r) {
      if (r && r.ok) {
        try { window.localStorage.setItem(MELDE_KEY, tag() + '|' + EXO_SENDEN.fassung + '|' + plattform()); }
        catch (e) { /* ohne Speicher meldet jeder Aufruf erneut */ }
      }
    }).catch(function () { /* Beiwerk */ });
  }

  // Höchstens 2 s warten; Fehler und Hänger halten Knopf und Senden nie auf.
  function meldenBegrenzt() {
    var lauf = Promise.resolve().then(melden);       // ein synchroner Fehler wird zur Ablehnung
    return Promise.race([lauf, new Promise(function (ok) { setTimeout(ok, 2000); })]).catch(function (e) {
      diagnose('Fassungsmeldung: ' + fehlerText(e));
    });
  }

  // Fragt die Einstellung ab (Vorgabe aus) und prüft bei „an“ die Signatur; sendet in JEDEM Fall.
  // Die Meldung der Fassung läuft nebenher und hält das Senden höchstens 2 s auf.
  function beimSenden(event) {
    var fertig = false;
    function senden() { if (fertig) return; fertig = true; event.completed({ allowEvent: true }); }
    setTimeout(senden, GRENZE_MS);
    try {
      var meldung = meldenBegrenzt();
      var haupt = fetch(EXO_SENDEN.einstellung).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d || d.aktiv !== true) return null;
          return pruefen(Office.context.mailbox.item, function () { return fertig; });
        });
      Promise.all([haupt.catch(function () {}), meldung.catch(function () {})])
        .then(function () { senden(); }, function () { senden(); });
    } catch (e) { senden(); }
  }

})();
