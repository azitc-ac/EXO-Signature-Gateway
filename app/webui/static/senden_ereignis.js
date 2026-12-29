/* Add-in „Senden & S/MIME“ — Laufzeit (JS-only, ohne DOM).
 *
 * Knöpfe: setzen die Kopfzeile X-Exo-Smime (verschluesseln | signieren | keine)
 * per internetHeaders.setAsync; ein zweiter Druck auf denselben Knopf schaltet
 * auf „keine“ zurück. Das Gateway wertet die Kopfzeile aus (Signatur ohne/mit, Verschlüsselung).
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
 * OnMessageFromChanged, OnInfoBarDismissClicked): Sie zählen sich selbst. Ab Werk (S/MIME-Optionen
 * aus: smimeOpt = false im ausgelieferten Skript) kehren sie danach sofort zurück. Eingeschaltet
 * zeigt „Neue Mail“ den Hinweis zur Signatur, „Empfänger geändert“ die Zeile zu den Zertifikaten;
 * jedes Ereignis endet nach spätestens 2,5 s. Beim Senden hält Outlook (SoftBlock) nur eine mit
 * „Verschlüsseln“ gewählte Mail an, für deren Empfänger kein Zertifikat vorliegt und für die es kein
 * Portal gibt — alles andere (keine Anmeldung, Fehler, Zeitgrenze, Optionen aus) gibt frei.
 * Auf dem Handy (nur die ersten drei Ereignisse) läuft ein Add-in nach dem anderen, höchstens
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

  // Wird die Seite verlassen, geht der letzte gesammelte Zähler noch hinaus (keepalive).
  try { window.addEventListener('pagehide', function () { zaehlerMelden(); }); } catch (e) { /* Beiwerk */ }
  var KOPF = EXO_SENDEN.kopf;
  var gewaehlt = null;      // Wahl des Knopfs (oder des Vorschaltens) in dieser Laufzeit
  var HINWEIS_ID = 'exo-senden';
  // Stille Anmeldung (NAA → Exchange-Identität) aus dem gemeinsamen Baustein; ohne
  // Token bleibt es beim Senden wie bisher.
  var anmeldeWeg = ExoAnmeldung.erstelle(EXO_SENDEN);
  var KNOPF_GRENZE_MS = 3500;    // ein Knopfdruck endet spätestens dann mit event.completed()
  var TEXT = { verschluesseln: 'Wird verschlüsselt gesendet', signieren: 'Wird digital signiert gesendet',
               keine: 'Wird ohne S/MIME gesendet' };
  // Rein interne Mails stellt das Gateway normal zu: immer beim Standard „alle Mails verschlüsseln“, sonst je nach Einstellung
  // (ENC_INTERN_NORMAL). Die Leiste darf dann keine Verschlüsselung für jede Mail zusagen.
  var TEXT_AUSSER_INTERN = 'Wird verschlüsselt gesendet (nur an Kollegen: normal)';
  var ausStandard = false;       // „verschlüsseln“ kommt vom Standard des Nutzers, nicht von Knopf oder Betreff
  // Dasselbe beim Signieren: Ab Werk signiert das Gateway Mails nur an Kollegen nicht. Nennt die Zeile schon Zertifikate, ist
  // ein externer Empfänger dabei, und die Mail wird signiert.
  var TEXT_SIGNIERT_AUSSER_INTERN = 'Wird digital signiert gesendet (nur an Kollegen: nicht)';
  function artText(art) {
    if (art === 'signieren' && EXO_SENDEN.internUnsigniert === true && !zertText) return TEXT_SIGNIERT_AUSSER_INTERN;
    return art === 'verschluesseln' && (ausStandard || EXO_SENDEN.internNormal === true) ? TEXT_AUSSER_INTERN : TEXT[art];
  }

  // Fehler ins Gateway-Protokoll (dieselbe Meldeführung wie das Verfassen-Add-in, ohne Anmeldung):
  // Der Hinweis in Outlook sieht nur der Anwender. Ein gescheiterter Bericht bleibt folgenlos.
  function fehlerText(e) { return String((e && (e.errorCode || e.message)) || e); }
  var gemeldetDiagnose = {};
  // `art` 'messung': kein Fehler. Das Gateway schreibt es als Info und zählt es getrennt, damit es keinen Fehler verdrängt.
  function diagnose(text, art) {
    try {
      var t = String(text).slice(0, 300);
      if (gemeldetDiagnose[t] || !EXO_SENDEN.meldung) return;
      gemeldetDiagnose[t] = true;
      var adresse = '';
      try { adresse = String(Office.context.mailbox.userProfile.emailAddress || ''); } catch (e) { /* leer */ }
      fetch(EXO_SENDEN.meldung, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ quelle: 'senden', text: t, client: plattform(), postfach: adresse, art: art || '' })
      }).catch(function () { /* Beiwerk */ });
    } catch (e) { /* Beiwerk */ }
  }

  // Symbol der Infoleiste: eigene Bilder aus dem Manifest (Schloss, Siegel); das (i) nur für „ohne S/MIME“ und Meldungen.
  var SYMBOL = { verschluesseln: 'schloss16', signieren: 'siegel16', keine: 'info16' };
  function hinweis(text, id, symbol) { ExoAnmeldung.hinweisSetzen(text, id || HINWEIS_ID, symbol || 'info16'); }

  // Der Knopfzustand steht im Kopf am Entwurf. Gelesen wird schreibweisenunabhängig (Outlook gibt den Schlüssel
  // nicht überall so zurück, wie er gesetzt wurde); als zweite Quelle dient die Sitzungsablage des Entwurfs
  // (item.sessionData), in die der Knopf zusätzlich schreibt, danach die Wahl in dieser Laufzeit.
  var SITZUNG_SCHLUESSEL = 'exoSmime';
  function gueltig(w) { return w === 'verschluesseln' || w === 'signieren' ? w : ''; }
  // „keine“ ist eine Wahl (Knopf „Signieren“ abgewählt), kein leerer Zustand: nur sie verhindert den Standard „verschlüsseln“.
  function bekannt(w) { return gueltig(w) || (w === 'keine' ? w : ''); }
  function kopfWert(r) {
    if (!r || r.status !== Office.AsyncResultStatus.Succeeded || !r.value) return '';
    var w = r.value[KOPF];
    if (w === undefined) {
      Object.keys(r.value).forEach(function (k) { if (String(k).toLowerCase() === KOPF.toLowerCase()) w = r.value[k]; });
    }
    return String(w === undefined || w === null ? '' : w).trim().toLowerCase();
  }
  function sitzungLesen(item) {
    return new Promise(function (ok) {
      try {
        if (!item.sessionData || typeof item.sessionData.getAsync !== 'function') return ok('');
        item.sessionData.getAsync(SITZUNG_SCHLUESSEL, function (r) {
          ok(r && r.status === Office.AsyncResultStatus.Succeeded ? String(r.value || '').trim().toLowerCase() : '');
        });
      } catch (e) { ok(''); }
    });
  }
  // → { wert, quelle, roh }: quelle 'kopf' | 'sitzung' | 'laufzeit' | 'keine'; roh = was der Kopf lieferte (für die Diagnose).
  function lesenMitQuelle(item) {
    return new Promise(function (ok) {
      var roh = '';
      function weiter() {
        sitzungLesen(item).then(function (w) {
          if (bekannt(w)) return ok({ wert: w, quelle: 'sitzung', roh: roh });
          if (bekannt(gewaehlt)) return ok({ wert: gewaehlt, quelle: 'laufzeit', roh: roh });
          ok({ wert: 'keine', quelle: 'keine', roh: roh });
        });
      }
      try {
        if (!item.internetHeaders || typeof item.internetHeaders.getAsync !== 'function') return weiter();
        item.internetHeaders.getAsync([KOPF], function (r) {
          roh = kopfWert(r);
          if (bekannt(roh)) return ok({ wert: roh, quelle: 'kopf', roh: roh });
          weiter();
        });
      } catch (e) { weiter(); }
    });
  }
  function lesen(item) { return lesenMitQuelle(item).then(function (g) { return g.wert; }); }

  function setzen(item, wert) {
    return new Promise(function (ok) {
      try {
        var o = {}; o[KOPF] = wert;
        item.internetHeaders.setAsync(o, function (r) {
          var gesetzt = !!r && r.status === Office.AsyncResultStatus.Succeeded;
          try {                                   // Zweite Quelle für das Zurücklesen; ein Fehler ändert nichts
            if (gesetzt && item.sessionData && typeof item.sessionData.setAsync === 'function') {
              item.sessionData.setAsync(SITZUNG_SCHLUESSEL, wert, function () {});
            }
          } catch (e) { /* Beiwerk */ }
          ok(gesetzt);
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
        hinweis('In dieser Outlook-Version geht der Knopf nicht. Schreib das Kürzel zum Verschlüsseln in den Betreff, siehe Hilfe.', SMIME_ID);
        meldung.then(beenden, beenden);
        return;
      }
      var haupt = lesenMitStandard(item).then(function (jetzt) {
        // Abwählen von „Verschlüsseln“ führt zurück auf den Standard des Nutzers (signieren oder keine); nur wer
        // „Signieren“ selbst abwählt, sendet ausdrücklich ohne S/MIME.
        var neuWahl = jetzt !== ziel ? Promise.resolve(ziel)
          : (ziel === 'verschluesseln' ? standardModus() : Promise.resolve('keine'));
        return neuWahl.then(function (neu) { return setzen(item, neu).then(function (ok) {
          if (!ok) { hinweis('Das hat nicht geklappt. Klick noch einmal auf den Knopf.', SMIME_ID); return; }
          gewaehlt = neu;
          leisteZeigen(neu);                      // sofort die Art des Sendens …
          // … und danach mit dem Zustand der Zertifikate und den Hinweiswahlen des Nutzers: Der Knopf läuft in einer
          // eigenen Umgebung, die beides nicht kennt; ohne Neuberechnung verschwände der Zertifikatsteil aus der Leiste.
          if (EXO_SENDEN.smimeOpt === true) {
            return zertAktualisieren().then(function () { leisteZeigen(neu); }, function () { /* Beiwerk */ });
          }
        }); });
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
  // bewirken. Gemeldet wird gebündelt, höchstens einmal je Sekunde und Laufzeit (das erste Ereignis sofort,
  // jedes weitere spätestens eine Sekunde später), ohne Anmeldung und ohne Adresse; ein Fehler dabei ändert
  // nichts (Beiwerk). Der Abschluss des Ereignisses wartet nie darauf. Outlook beendet Ereignislaufzeiten
  // ohne Vorwarnung: je länger ein Zähler im Speicher bliebe, desto eher ginge er verloren.
  // Teilzeiten der Infoleiste (nur eingeschaltete S/MIME-Optionen, nur „Neue Mail“): wann waren Anmeldung, Optionen,
  // Zertifikatsabruf und Leiste fertig, gemessen ab dem Ereignis. Ab einer Sekunde Gesamtdauer geht EINE Zeile ins
  // Gateway-Protokoll (diagnose) — so ist sichtbar, wo die Zeit bleibt, wenn die Leiste spät erscheint.
  var Z = null, LEISTE_LANGSAM_MS = 1000;
  function marke(schritt) { try { if (Z && Z[schritt] === undefined) Z[schritt] = Date.now() - Z.start; } catch (e) { /* Beiwerk */ } }
  function zeitenMelden() {
    try {
      if (!Z || Z.leiste === undefined) return;
      var t = Z; Z = null;
      if (t.leiste < LEISTE_LANGSAM_MS) return;
      function ms(w) { return w === undefined ? '\u2013' : w + ' ms'; }
      diagnose('Leiste nach ' + t.leiste + ' ms (' + plattform() + '): Anmeldung ' + ms(t.anmeldung) + ', Optionen ' + ms(t.optionen)
        + ', Zertifikate ' + ms(t.zertifikate) + ' (\u2013 = nicht n\u00f6tig, Zwischenspeicher)');
    } catch (e) { /* Beiwerk */ }
  }
  var zaehler = {}, zuletztGemeldet = 0, ZAEHLER_ABSTAND_MS = 1000, zaehlerNachlauf = null;
  function zaehlerMelden() {
    try {
      if (!EXO_SENDEN.zaehler) return;
      if (!Object.keys(zaehler).length) return;
      var z = zaehler; zaehler = {}; zuletztGemeldet = Date.now();
      fetch(EXO_SENDEN.zaehler, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ client: plattform(), z: z }), keepalive: true }).catch(function () { /* Beiwerk */ });
    } catch (e) { /* Beiwerk */ }
  }
  function ereignis(name, event) {
    try {
      zaehler[name] = (zaehler[name] || 0) + 1;
      var seit = Date.now() - zuletztGemeldet;
      if (seit >= ZAEHLER_ABSTAND_MS) zaehlerMelden();
      else if (!zaehlerNachlauf) {
        // Innerhalb der Sekunde bleibt der Zähler im Speicher; ein einmaliger Nachlauf meldet den Rest, sobald
        // der Abstand um ist.
        zaehlerNachlauf = setTimeout(function () { zaehlerNachlauf = null; zaehlerMelden(); }, ZAEHLER_ABSTAND_MS - seit);
      }
      if (name === 'neueMail' && EXO_SENDEN.smimeOpt === true) { Z = { start: Date.now() }; }
    } catch (e) { /* Beiwerk */ }
    // Ab Werk (das Gateway hat die S/MIME-Optionen aus) steht im ausgelieferten Skript smimeOpt = false:
    // kein Abruf, kein Hinweis. Eingeschaltet wirkt nur, was unten steht — und jedes Ereignis endet nach
    // spätestens EREIGNIS_GRENZE_MS, egal was dabei schiefgeht.
    var arbeit = EXO_SENDEN.smimeOpt === true ? WIRKUNG[name] : null;
    if (name === 'neueMail') {
      // Das Vorschalten bei Antworten gehört zum Verschlüsseln selbst und läuft auch ohne die S/MIME-Optionen.
      arbeit = function () {
        // Fassung schon beim Beginn einer Mail melden: Sonst zeigte „Info“ nach einem Neustart von Outlook bis zum
        // nächsten Senden den alten Stand. Läuft nebenher und hält das Ereignis höchstens 2 s auf.
        var meldung = meldenBegrenzt();
        function danach() { return meldung; }
        return vorschalten().then(function (v) { return betreffBereinigen().then(function () { return v; }); }).then(function (v) {
          if (EXO_SENDEN.smimeOpt === true) return WIRKUNG.neueMail();
          return v ? leisteAktualisieren() : null;
        }).then(danach, danach);
      };
    }
    if (!arbeit) { sofortFertig(event); return; }
    var fertig = false;
    function ende() { if (fertig) return; fertig = true; sofortFertig(event); }
    setTimeout(ende, EREIGNIS_GRENZE_MS);
    try { Promise.resolve().then(arbeit).catch(function () { /* Beiwerk */ }).then(ende); } catch (e) { ende(); }
  }

  // ── S/MIME-Optionen: Konfiguration, Hinweise ───────────────────────────────────────────────
  // Die Konfiguration kommt aus dem Gateway (Standardwerte + eigene Wahl des Nutzers) und wird 15 min im
  // Speicher der Laufzeit gehalten. Ohne Anmeldung, ohne Antwort, bei Fehler: null — dann geschieht
  // nichts. Der Handler öffnet nie ein Fenster; ein Nutzer, der sich nie angemeldet hat, wird nie
  // aufgehalten (das Gateway bleibt der Schutz). Fehlschläge werden 2 min lang nicht erneut versucht.
  var EREIGNIS_GRENZE_MS = 2500, KONF_MS = 15 * 60 * 1000, KONF_FRISCH_MS = 60 * 1000, KONF_FEHLER_MS = 2 * 60 * 1000;
  var SMIME_ID = 'exo-smime';
  var konfSpeicher = null, konfHolt = null, konfFehlerBis = 0;
  function konfig(neu) {
    var jetzt = Date.now();
    if (!neu && konfSpeicher && jetzt - konfSpeicher.t < KONF_MS) return Promise.resolve(konfSpeicher.d);
    if (jetzt < konfFehlerBis || !EXO_SENDEN.optionen) return Promise.resolve(null);
    if (konfHolt) return konfHolt;
    function aus() { konfHolt = null; }
    konfHolt = anmeldeWeg.anmeldung().then(function (a) {
      marke('anmeldung');
      return fetch(EXO_SENDEN.optionen, { headers: anmeldeWeg.kopf(a) });
    }).then(function (r) { return r && r.ok ? r.json() : null; }).then(function (d) {
      marke('optionen');
      if (d && d.optionen) { konfSpeicher = { t: Date.now(), d: d }; return d; }
      konfFehlerBis = Date.now() + KONF_FEHLER_MS;
      return null;
    }, function () { konfFehlerBis = Date.now() + KONF_FEHLER_MS; return null; });
    konfHolt.then(aus, aus);
    return konfHolt;
  }
  // Der Nutzer kann die Optionen auf seiner Seite geändert haben. Beim Öffnen einer Mail steht die Leiste sofort mit dem
  // gemerkten Stand; ist er älter als eine Minute, wird nachgefragt und die Leiste berichtigt. → true, wenn er sich geändert hat.
  function konfigAuffrischen() {
    var alt = konfSpeicher;
    if (!alt || Date.now() - alt.t < KONF_FRISCH_MS) return Promise.resolve(false);
    return konfig(true).then(function (d) {
      return !!d && JSON.stringify([d.aktiv, d.optionen]) !== JSON.stringify([alt.d.aktiv, alt.d.optionen]);
    });
  }
  // Standard des Nutzers für die Art des Sendens: bei ausgeschalteten Optionen oder ohne Auskunft das heutige
  // Verhalten (signieren), sonst der wirksame Wert von „Alle Mails signieren“.
  function standardModus() {
    return konfig().then(function (d) {
      return (!d || d.aktiv !== true || wert(d, 'signieren')) ? 'signieren' : 'keine';
    }, function () { return 'signieren'; });
  }
  // Hinweiszeilen: ab Werk an. Aus ist nur, was der Nutzer abgewählt hat; ohne Auskunft bleibt es bei „an“.
  function hinweisAn(name) {
    var d = konfSpeicher && konfSpeicher.d;
    if (!d || d.aktiv !== true || !d.optionen || !d.optionen[name]) return true;
    return d.optionen[name].wert !== false;
  }
  // Wahl für den Knopf: Ohne ausdrückliche Wahl gilt der Standard „alle Mails verschlüsseln“, wenn der Nutzer ihn
  // eingeschaltet hat (das Gateway verfährt ebenso); sonst der Zustand am Entwurf.
  function lesenMitStandard(item) {
    return lesenMitQuelle(item).then(function (g) {
      if (g.quelle !== 'keine' || EXO_SENDEN.smimeOpt !== true) return g.wert;
      return konfig().then(function (d) { return wert(d, 'verschluesseln') ? 'verschluesseln' : g.wert; },
                           function () { return g.wert; });
    });
  }
  function wert(d, name) { return !!(d && d.aktiv === true && d.optionen && d.optionen[name] && d.optionen[name].wert === true); }
  function hinweisWeg(id) {
    try { Office.context.mailbox.item.notificationMessages.removeAsync(id); } catch (e) { /* kein Hinweis da */ }
  }
  function betreffLesen(item) {
    return ExoAnmeldung.asynk(function (cb) { item.subject.getAsync(cb); }).then(function (v) { return v || ''; },
                                                                              function () { return ''; });
  }
  function betreffVerschluesselt(betreff) {
    var k = EXO_SENDEN.betreff || {};
    return !!(k.trigger && String(betreff).toLowerCase().indexOf(k.trigger) !== -1);
  }

  // Antwort oder Weiterleitung einer entschlüsselten Mail (Betreff mit dem Vermerk des Gateways):
  // „Verschlüsseln“ wird sichtbar vorgeschaltet — derselbe Zustand wie der Knopf, der Nutzer kann ihn mit dem
  // Knopf abwählen. Unabhängig von den S/MIME-Optionen. → true, wenn vorgeschaltet (oder schon gewählt).
  function vorschalten() {
    var item = Office.context.mailbox.item, tag = (EXO_SENDEN.betreff || {}).tag;
    if (!tag || !item || !item.internetHeaders || typeof item.getComposeTypeAsync !== 'function') return Promise.resolve(false);
    return asynk(function (cb) { item.getComposeTypeAsync(cb); }).then(function (art) {
      if (!art || art.composeType === 'newMail') return false;
      return betreffLesen(item).then(function (betreff) {
        if (String(betreff).indexOf(tag) === -1) return false;
        return lesen(item).then(function (jetzt) {
          if (jetzt === 'verschluesseln') { gewaehlt = 'verschluesseln'; return true; }
          if (jetzt !== 'keine') return false;            // Nutzer hat schon „signieren“ gewählt: nichts überschreiben
          return setzen(item, 'verschluesseln').then(function (ok) {
            if (ok) gewaehlt = 'verschluesseln';
            return ok;
          });
        });
      });
    }).catch(function () { return false; });
  }
  // Vermerke des Gateways („[verschlüsselt …]“, „[signiert von …]“, „[Absender nicht bestätigt]“) aus dem Betreff einer
  // Antwort oder Weiterleitung nehmen — NACH dem Vorschalten, das sie als Erkennungszeichen braucht. Die Muster kommen vom
  // Gateway (der Betreiber kann die Vermerke umbenennen); leer, wenn er das Entfernen abgeschaltet hat. Beiwerk: Ein Fehler
  // lässt den Betreff, wie er ist (das Gateway entfernt die Vermerke beim Senden ohnehin).
  function betreffBereinigen() {
    var item = Office.context.mailbox.item, namen = (EXO_SENDEN.betreff || {}).entfernen || [];
    if (!namen.length || !item || !item.subject || typeof item.subject.setAsync !== 'function') return Promise.resolve(false);
    var muster = new RegExp('\\s*\\[(?:' + namen.map(function (n) {
      return String(n).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }).join('|') + ')[^\\]]*\\]', 'gi');
    return betreffLesen(item).then(function (alt) {
      var neu = String(alt).replace(muster, '').trim();
      if (!alt || neu === alt || !neu) return false;
      return asynk(function (cb) { item.subject.setAsync(neu, cb); }).then(function () { return true; });
    }).catch(function () { return false; });
  }
  // Zustand der Empfängerzertifikate (höchstens 20 Adressen, ein gebündelter Abruf) oder null.
  function zertifikateAbruf(empfaenger) {
    if (!EXO_SENDEN.zertifikate || !empfaenger) return Promise.resolve(null);
    return ExoAnmeldung.zertifikateAbruf(EXO_SENDEN.zertifikate, anmeldeWeg, empfaenger).catch(function () { return null; })
      .then(function (z) { marke('zertifikate'); return z; });
  }

  // EINE Leiste für alles, was S/MIME betrifft („exo-smime“): Outlook klappt ab 4 Leisten alle zusammen, und eine
  // Zeile je Aussage ließe sie widersprechen (Knopf „verschlüsselt“ neben „signiert“). Die Leiste trägt den
  // Gesamtzustand: Art des Sendens · Zustand der Empfängerzertifikate.
  var zertText = '';
  function leisteZeigen(modus) {
    // Steht eine Zertifikatszeile da, ohne dass eine Art des Sendens gewählt wäre (Standard „nicht signieren“),
    // nennt die Leiste die Art trotzdem: „Zertifikat: …“ allein sagt nicht, was mit der Mail geschieht.
    // Jede Zeile kann der Nutzer in den S/MIME-Optionen abwählen: die Art des Sendens („signiert/verschlüsselt“ und
    // „ohne S/MIME“ getrennt) und die Zertifikatsauswertung (zertText bleibt leer, wenn sie aus ist).
    var art = modus || (zertText ? 'keine' : '');
    var satz = art && hinweisAn(art === 'keine' ? 'hinweis_ohne' : 'hinweis_art') ? artText(art) : '';
    var teile = [satz, zertText].filter(Boolean).join(' \u00b7 ');
    if (teile) hinweis(teile, SMIME_ID, satz ? SYMBOL[art] : 'info16'); else hinweisWeg(SMIME_ID);
    marke('leiste'); zeitenMelden();
  }
  // Wie wird die Mail gesendet? Gewählter Knopf, sonst Kopf am Entwurf, #enc im Betreff, sonst die Vorgabe „signieren“.
  function modusErmitteln(d, item) {
    ausStandard = false;
    if (gewaehlt) return Promise.resolve(gewaehlt);
    return Promise.all([lesenMitQuelle(item), betreffLesen(item)]).then(function (w) {
      var g = w[0];
      if (g.wert === 'verschluesseln' || (d && d.aktiv === true && betreffVerschluesselt(w[1]))) return 'verschluesseln';
      if (g.wert === 'signieren') return 'signieren';
      if (g.quelle !== 'keine') return 'keine';                       // ausdrücklich abgewählt
      if (wert(d, 'verschluesseln')) { ausStandard = true; return 'verschluesseln'; }          // Standard des Nutzers (Gateway-Portal)
      return wert(d, 'signieren') ? 'signieren' : '';
    });
  }
  function leisteAktualisieren() {
    var item = Office.context.mailbox.item;
    var d = EXO_SENDEN.smimeOpt === true ? konfig() : Promise.resolve(null);
    return d.then(function (konf) { return modusErmitteln(konf, item); }).then(leisteZeigen);
  }
  // Zeile zu den Zertifikaten, wenn der Nutzer den Hinweis eingeschaltet hat (sonst leer).
  function zertAktualisieren() {
    var item = Office.context.mailbox.item;
    return konfig().then(function (d) {
      if (!wert(d, 'zertifikatshinweis')) { zertText = ''; return; }
      return Promise.all([ExoAnmeldung.empfaengerListe(item), betreffLesen(item)]).then(function (w) {
        if (!w[0]) { zertText = ''; return; }
        return zertifikateAbruf(w[0]).then(function (z) {
          var t = ExoAnmeldung.zertifikatText(z, w[1], { gewaehlt: gewaehlt === 'verschluesseln' });
          zertText = t ? t.text : '';
        });
      });
    });
  }

  var WIRKUNG = {
    // Neue Mail: Leiste mit der Art des Sendens (Standard „signieren“) und den Zertifikaten.
    neueMail: function () {
      function zeigen() { return zertAktualisieren().then(leisteAktualisieren); }
      return zeigen().then(konfigAuffrischen).then(function (geaendert) { return geaendert ? zeigen() : null; });
    },
    // Empfänger geändert: Zertifikatsteil der Leiste neu bestimmen.
    empfaenger: function () { return zertAktualisieren().then(leisteAktualisieren); }
  };

  // Beim Senden: Hat der Nutzer mit dem Knopf „Verschlüsseln“ gewählt, fehlt aber für einen Empfänger das
  // Zertifikat und gibt es kein Portal, würde das Gateway die Mail nicht zustellen. Dann (und nur dann)
  // weist Outlook vorher darauf hin — SoftBlock: der Nutzer kann trotzdem senden. → Text oder null.
  function verschluesselnPruefen(item) {
    if (EXO_SENDEN.smimeOpt !== true || !item) return Promise.resolve(null);
    // Jeder Ausstieg meldet sich einmal (feste Texte, nur der Kopfwert, keine Adressen): Sonst bliebe ein
    // stiller Ausstieg im Sendekontext unsichtbar.
    function aus(grund, art) { diagnose('Sperrpr\u00fcfung: ' + grund, art); return null; }
    return lesenMitQuelle(item).then(function (g) {
      if (g.wert !== 'verschluesseln') return aus('Wahl ' + g.wert + ' (' + g.quelle + ', Kopf=' + String(g.roh).slice(0, 20) + ')', 'messung');
      return konfig().then(function (d) {
        if (!d || d.aktiv !== true) return aus('keine Konfiguration');
        return ExoAnmeldung.empfaengerListe(item).then(function (empf) {
          if (!empf) return aus('keine Empf\u00e4nger', 'messung');
          if (empf.split(',').length > 20) return aus('zu viele Empf\u00e4nger', 'messung');        // zu viele für einen Abruf: Gateway entscheidet
          return zertifikateAbruf(empf).then(function (z) {
            if (!z) return aus('Abruf ohne Antwort');
            var t = ExoAnmeldung.zertifikatText(z, '', { gewaehlt: true });
            if (!t || !t.ohne.length) return aus('alle Empf\u00e4nger mit Zertifikat', 'messung');
            if (z.portal) return aus('Portal vorhanden', 'messung');
            var namen = t.ohne.slice(0, 3).join(', ') + (t.ohne.length > 3 ? ' u. a.' : '');
            diagnose('Sperrpr\u00fcfung: Hinweis gesetzt (' + t.ohne.length + ' ohne Zertifikat)', 'messung');
            return 'F\u00fcr ' + (t.ohne.length === 1 ? 'einen Empf\u00e4nger' : t.ohne.length + ' Empf\u00e4nger')
              + ' liegt kein Zertifikat vor (' + namen + '). Die verschl\u00fcsselte Mail w\u00fcrde nicht zugestellt. '
              + 'Entferne die Empf\u00e4nger oder schalte \u201eVerschl\u00fcsseln\u201c aus.';
          });
        });
      });
    }).catch(function (e) { return aus('Fehler ' + fehlerText(e)); });
  }
  function sofortFertig(event) {
    try { event.completed(); } catch (e) { /* nichts mehr zu tun */ }
  }

  // Schlussprüfung: Hat das Verfassen-Add-in eine andere Vorlage gesetzt, als die Route jetzt
  // für Von und Empfänger nennt (Wechsel nach dem letzten Ereignis, Client ohne Ereignis),
  // wird die Signatur EINMAL getauscht. Dasselbe, wenn nur Banner oder Disclaimer andere sind; eine von Hand
  // gewählte Signatur bleibt dabei. Beides nur, solange der Block im Entwurf unverändert dasteht.
  // Gesetzt wird nur bei bekannter Abweichung:
  //  - ohne Kennung im Kopf (Verfassen-Add-in lief nicht / Handy) bleibt alles, wie es ist,
  //  - Antwort, Weiterleitung und Nur-Text bleiben unberührt (dort entscheidet die Konversation).
  // Der Kopf zeigt, was das Verfassen-Add-in GESETZT hat, nicht, was im Text steht.
  // `stopp()` meldet, dass die Zeitgrenze schon verstrichen ist: dann wird nichts mehr geschrieben.
  function pruefen(item, stopp) {
    if (!item || !item.body || typeof item.body.setSignatureAsync !== 'function' ||
        typeof item.getComposeTypeAsync !== 'function' || !item.internetHeaders) return Promise.resolve();
    var anmeldung, kopf, adresse;
    return asynk(function (cb) { item.getComposeTypeAsync(cb); }).then(function (art) {
      if (!art || art.composeType !== 'newMail') return null;
      return asynk(function (cb) { item.body.getTypeAsync(cb); }).then(function (typ) {
        return typ === Office.CoercionType.Html ? ExoAnmeldung.block.lesen(item, EXO_SENDEN) : null;
      });
    }).then(function (alt) {
      if (!alt || (!alt.vorlage && !ExoAnmeldung.block.angabe(alt.wert, 'stand'))) return null;
      kopf = alt;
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
      adresse = EXO_SENDEN.api + '?client=' + encodeURIComponent(plattform) + '&anlass=senden';
      if (w[0]) adresse += '&von=' + encodeURIComponent(w[0]);
      if (w[1]) adresse += '&empfaenger=' + encodeURIComponent(w[1]);
      return holen('');
    }).then(function (d) {
      if (!d || stopp()) return null;
      var andere = !!(!kopf.hand && d.html && d.vorlage_kennung && kopf.vorlage && d.vorlage_kennung !== kopf.vorlage);
      // Signatur wie gehabt: Stimmen Banner und Disclaimer noch?
      var alt = ExoAnmeldung.block.angabe(kopf.wert, 'stand'), neu = ExoAnmeldung.block.angabe(d.kennzeichen, 'stand');
      if (!andere && (!alt || !neu || alt === neu || (!kopf.hand && (d.vorlage_kennung || '') !== kopf.vorlage))) return null;
      return ExoAnmeldung.block.pruefen(item, ExoAnmeldung.block.angabe(kopf.wert, 'block'), false).then(function (p) {
        if (!p.ja) {
          diagnose('Schlusspr\u00fcfung: ' + (andere ? 'Die Signatur passt' : 'Banner oder Disclaimer passen')
                   + ' nicht mehr, der Block im Entwurf ist aber ver\u00e4ndert oder gel\u00f6scht \u2013 nichts ersetzt (' + p.grund + ')');
          return null;
        }
        if (andere) return stopp() ? null : setzen(d, d.vorlage_kennung);
        return (kopf.hand ? holen(kopf.hand) : Promise.resolve(d)).then(function (n) {
          if (stopp()) return null;
          // Bestand der Block nur aus Banner/Disclaimer und gilt keiner mehr, kommt er heraus.
          if (!n.html && !kopf.vorlage) n = { html: '<span></span>', kennzeichen: n.kennzeichen };
          return n.html ? setzen(n, kopf.hand && d.vorlage_kennung || kopf.vorlage) : null;
        });
      });
    });

    function holen(hand) {
      return fetch(adresse + (hand ? '&hand=' + encodeURIComponent(hand) : ''), { headers: anmeldeWeg.kopf(anmeldung) })
        .then(function (r) {
          if (!r.ok) throw new Error('Gateway antwortet ' + r.status);
          return r.json();
        });
    }
    function setzen(d, kennung) {
      return asynk(function (cb) {
        item.body.setSignatureAsync(d.html, { coercionType: Office.CoercionType.Html }, cb);
      }).then(function () {
        var o = {};
        if (kennung) o[EXO_SENDEN.vorlagekopf] = kennung;
        if (d.kennzeichen && EXO_SENDEN.zusatzkopf) o[EXO_SENDEN.zusatzkopf] = d.kennzeichen;
        return asynk(function (cb) { item.internetHeaders.setAsync(o, cb); }).catch(function () { /* Beiwerk */ });
      }).then(function () { return ExoAnmeldung.block.standMerken(item,
              { html: d.html, wert: d.kennzeichen, hand: kopf.hand, vorlage: kennung });
      }).then(function () { hinweis('Signatur vor dem Senden angepasst'); });
    }
  }

  // Meldet dem Gateway die Fassung dieses Codes (Client + js), einmal je Tag und Client; das
  // Gateway hält sie fest, damit sichtbar ist, ob und wann Outlook das Add-in ausführt.
  // Beiwerk: Ein Fehler hier ändert nichts am Senden.
  var MELDE_KEY = 'exoSendenGemeldet';
  function tag() { var d = new Date(); return d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate(); }
  function plattform() {
    try { return String(Office.context.diagnostics.platform || '') + (EXO_SENDEN.test ? '-test' : ''); } catch (e) { return ''; }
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
    // Ohne Text wird gesendet; nur mit Text hält Outlook (SoftBlock) die Mail an, der Nutzer kann dennoch senden.
    function senden(sperrtext) {
      if (fertig) return;
      fertig = true;
      var antwort = { allowEvent: false, errorMessage: String(sperrtext || '').slice(0, 500) };
      // Mit SoftBlock im Manifest bietet Outlook nur „Nicht senden“. „Trotzdem senden“ gibt es mit der Wahl
      // PromptUser, die sich zur Laufzeit (Mailbox 1.14) ohne neues Manifest setzen lässt; ältere Clients
      // ignorieren die Angabe.
      try {
        var enums = Office.MailboxEnums && Office.MailboxEnums.SendModeOverride;
        if (enums && enums.PromptUser) antwort.sendModeOverride = enums.PromptUser;
      } catch (e) { /* älterer Client: bleibt bei SoftBlock */ }
      event.completed(sperrtext ? antwort : { allowEvent: true });
    }
    setTimeout(function () { senden(); }, GRENZE_MS);
    try {
      var sperre = verschluesselnPruefen(Office.context.mailbox.item);
      var meldung = meldenBegrenzt();
      var haupt = fetch(EXO_SENDEN.einstellung).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d || d.aktiv !== true) return null;
          return pruefen(Office.context.mailbox.item, function () { return fertig; });
        });
      // Die Sperrprüfung zählt nur, wenn sie rechtzeitig fertig ist; sonst gibt die Zeitgrenze oben frei.
      Promise.all([haupt.catch(function () {}), meldung.catch(function () {}), sperre.catch(function () { return null; })])
        .then(function (w) { senden(w[2]); }, function () { senden(); });
    } catch (e) { senden(); }
  }

})();
