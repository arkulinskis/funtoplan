/* ftp-letter.js: the school letter, read on the person's own device. Nothing here talks to any server but the app's own files.
     FTPLetter.read(blob, onStep)   photo -> {text, sure, angle}   (Tesseract, Apache 2.0, about 8 MB, loaded on the first photo only)
     FTPLetter.parse(text, today)   text -> {items: [...], asks: {year, order}}   English and French
     FTPLetter.small(blob)          a smaller copy without location data, for people who want to keep the photo
   Every item carries the line of the letter it came from. A date without a year, or 03/04, comes back as a question.
   client_code/Pages/Letter shows it all; nothing is saved from here. Also loads in node for tools/testing/test_letter.mjs. */
(function (root) {
  'use strict';
  var MON = { jan: 1, janvier: 1, january: 1, feb: 2, fev: 2, fevr: 2, fevrier: 2, february: 2, mar: 3, mars: 3, march: 3, apr: 4, avr: 4, avril: 4, april: 4,
    may: 5, mai: 5, jun: 6, juin: 6, june: 6, jul: 7, juil: 7, juillet: 7, july: 7, aug: 8, aout: 8, august: 8, sep: 9, sept: 9, septembre: 9, september: 9,
    oct: 10, octobre: 10, october: 10, nov: 11, novembre: 11, november: 11, dec: 12, decembre: 12, december: 12 };
  var DOW = { sunday: 0, sun: 0, dimanche: 0, monday: 1, mon: 1, lundi: 1, tuesday: 2, tues: 2, tue: 2, mardi: 2, wednesday: 3, wed: 3, mercredi: 3,
    thursday: 4, thurs: 4, thu: 4, jeudi: 4, lun: 1, mer: 3, jeu: 4, ven: 5, vend: 5, dim: 0, friday: 5, fri: 5, vendredi: 5, saturday: 6, sat: 6, samedi: 6, sam: 6 };
  var M = Object.keys(MON).sort(function (a, b) { return b.length - a.length; }).join('|');
  var W = Object.keys(DOW).sort(function (a, b) { return b.length - a.length; }).join('|');
  function flat(s) { return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }   // same length per letter for é, è, û ...
  function iso(y, m, d) {
    var x = new Date(Date.UTC(y, m - 1, d));
    if (m < 1 || m > 12 || x.getUTCDate() !== d || x.getUTCMonth() !== m - 1) return null;
    return x.toISOString().slice(0, 10);
  }
  function dow(s) { return new Date(s + 'T00:00:00Z').getUTCDay(); }
  function shift(s, n) { var x = new Date(s + 'T00:00:00Z'); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); }

  /* ------------------------------------------------ dates and times in one sentence */
  function dates(sentence, today) {
    var f = flat(sentence).replace(new RegExp('\\b[li|]er(?=\\s+(?:' + M + ')\\b)', 'g'), '1er'), out = [], taken = [], m, re;   // a photo reads "1er" as "ler"
    function free(i, n) { return !taken.some(function (t) { return i < t[1] && i + n > t[0]; }); }
    function put(i, n, x) { if (free(i, n)) { taken.push([i, i + n]); x.at = i; x.len = n; out.push(x); } }
    var ty = +today.slice(0, 4), wd = '(?:\\b(' + W + ')\\b\\.?,?\\s*(?:the\\s+|le\\s+)?)?';
    function named(i, n, w, d, mo, y) {
      d = +d; mo = MON[mo];
      if (y) { y = +y; if (y < 100) y += 2000; var one = iso(y, mo, d); if (one) put(i, n, { options: [one], ask: null, w: w }); return; }
      var a = iso(ty, mo, d), b = iso(ty + 1, mo, d), z = iso(ty - 1, mo, d);
      if (!a && !b) return;
      var opts = [a, b].filter(function (s) { return s && s >= shift(today, -14); });
      if (!opts.length) opts = [b || a || z];
      put(i, n, { options: opts.slice(0, 2), ask: 'year', w: w });
    }
    re = new RegExp(wd + '\\b(\\d{1,2})(?:st|nd|rd|th|er|e)?\\s*(?:of\\s+)?\\b(' + M + ')\\b\\.?,?(?:\\s*(20\\d\\d))?', 'g');
    while ((m = re.exec(f))) named(m.index, m[0].length, m[1], m[2], m[3], m[4]);
    re = new RegExp(wd + '\\b(' + M + ')\\b\\.?\\s*(\\d{1,2})(?:st|nd|rd|th|er)?\\b(?![:h]\\d)(?:,?\\s*(20\\d\\d))?', 'g');
    while ((m = re.exec(f))) named(m.index, m[0].length, m[1], m[3], m[2], m[4]);
    re = /\b(20\d\d)-(\d{1,2})-(\d{1,2})\b/g;
    while ((m = re.exec(f))) { var s = iso(+m[1], +m[2], +m[3]); if (s) put(m.index, m[0].length, { options: [s], ask: null }); }
    re = new RegExp(wd + '\\b(\\d{1,2})\\s?[/.]\\s?(\\d{1,2})(?:\\s?[/.]\\s?(20\\d\\d|\\d\\d))?\\b(?!\\s?[/%])', 'g');
    while ((m = re.exec(f))) {
      var dot = m[0].indexOf('/') < 0, a = +m[2], b = +m[3], y = m[4] ? (+m[4] < 100 ? 2000 + +m[4] : +m[4]) : null;
      if (dot && !y) continue;                                   // 7.30 is a time or a price
      if (/[$€£]\s*$/.test(f.slice(0, m.index))) continue;
      var years = y ? [y] : [ty, ty + 1], day = [], mon = [];
      years.forEach(function (yy) { var p = iso(yy, b, a), q = iso(yy, a, b); if (p) day.push(p); if (q) mon.push(q); });
      function near(l) { var n = l.filter(function (s) { return y || s >= shift(today, -14); }); return n.length ? n : l.slice(-1); }
      day = near(day); mon = near(mon);
      if (!day.length && !mon.length) continue;
      var both = day.length && mon.length && a !== b;
      put(m.index, m[0].length, both ? { options: [day[0], mon[0]], ask: 'order', noyear: !y, w: m[1] } : { options: (day.length ? day : mon).slice(0, 2), ask: y ? null : 'year', w: m[1] });
    }
    re = new RegExp('\\b(' + W + ')\\b', 'g');
    while ((m = re.exec(f))) {
      if (m[1].length < 5 && !/^(?:lundi|mardi|jeudi)$/.test(m[1])) continue;   // "sat", "sun" and "mon" are words too
      if (/^s\b/.test(f.slice(m.index + m[0].length)) || /\b(?:every|each|chaque|tous les)\s+$/.test(f.slice(0, m.index))) continue;
      var n = (DOW[m[1]] - dow(today) + 7) % 7;
      put(m.index, m[0].length, { options: [shift(today, n || 7), shift(today, (n || 7) + 7)], ask: 'weekday', w: null });
    }
    out.sort(function (p, q) { return p.at - q.at; });
    out.forEach(function (x) {
      if (!x.w) return;
      var fit = x.options.filter(function (s) { return dow(s) === DOW[x.w]; });
      x.fits = fit.length === 1 ? fit[0] : null;
      if (!fit.length) x.warn = 'weekday';
    });
    return out;
  }
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function times(sentence) {
    var f = flat(sentence), out = [], m, re = /\b(\d{1,2})\s?(?::|h|\.)\s?([0-5]\d)\s?(a\.?m\.?|p\.?m\.?)?(?![\d/])|\b(\d{1,2})\s?(a\.?m\.?|p\.?m\.?)(?![a-z])|\b(\d{1,2})\s?h(?:eures?)?\b|\b(noon|midi)\b/g;
    while ((m = re.exec(f))) {
      var h, mi = 0, ap = '';
      if (m[7]) h = 12; else if (m[6]) h = +m[6]; else if (m[4]) { h = +m[4]; ap = m[5]; } else { h = +m[1]; mi = +m[2]; ap = m[3] || ''; if (/\d\s?\.\s?\d/.test(m[0]) && !ap) continue; }
      if (/[$€£]\s?$/.test(f.slice(0, m.index))) continue;
      if (/^p/.test(ap) && h < 12) h += 12;
      if (/^a/.test(ap) && h === 12) h = 0;
      if (h > 23) continue;
      out.push({ t: pad(h) + ':' + pad(mi), at: m.index, len: m[0].length, ap: ap, h: h });
    }
    // "from 6 to 8 pm": the first number belongs to the evening too
    var r = /\b(\d{1,2})(?::([0-5]\d))?\s?(?:-|–|to|until)\s?(\d{1,2})(?::([0-5]\d))?\s?(p\.?m\.?|a\.?m\.?)/.exec(f);
    if (r && +r[1] <= 12) {
      var a = +r[1] % 12, b = +r[3] % 12, pm = /^p/.test(r[5]);
      if (pm && a <= b) a += 12;
      out = out.filter(function (x) { return x.at < r.index || x.at >= r.index + r[0].length; });
      out.unshift({ t: pad(a) + ':' + (r[2] || '00'), at: r.index, len: r[0].length });
    }
    return out;
  }

  /* ------------------------------------------------ sentences and what they ask for */
  var DUE = /\b(?:by|before|no later than|deadline|due|until|return(?:ed)? (?:it |this |the \w+ )?(?:by|before)|avant|au plus tard|d'ici|date limite|jusqu'au|pour le)\b/;
  var FORM = /\b(?:sign(?:ed)?|permission|consent|slip|form|reply|rsvp|register|registration|pay(?:ment)?|fee|order|volunteer|signer|signe[er]?e?|autorisation|formulaire|coupon|talon|inscri\w+|paiement|payer|payez|cotisation|commander|remettre|retourner|rapporter|remplir|repond\w*|confirmer)\b/;
  var BRING = /\b(?:bring|brings|will need|needs?|must have|pack|please send|wear|apporter|apportez|amener|prevoir|prevoyez|fournir|avoir besoin d[eu']|aura besoin d[eu']|munir d[eu']|materiel|porter)\b/;
  var STOPBRING = /\b(?:bring (?:back|the form|the slip)|bring your child|needs? to (?:be|know|sign)|need(?:s)? (?:help|volunteers))\b/;
  var BULLET = /^\s*(?:[-*•·▪◦»>+]|[oO°e¢](?=\s+[a-zA-Z])|\d{1,2}[.)])\s+/;
  function clean(s) { return s.replace(/\s+/g, ' ').replace(/^[\s,;:.\-–•*·]+|[\s,;:\-–•*·]+$/g, ''); }
  function cap(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }
  function cutWords(s, n) { if (s.length <= n) return s; var c = s.slice(0, n); return c.slice(0, Math.max(c.lastIndexOf(' '), n - 20)).replace(/[\s,;:]+$/, '') + '…'; }

  /* a line that ends on one of these goes on in the next one, whatever gap the photo shows */
  var OPEN = /(?:^|\s)(?:by|before|on|at|until|from|the|a|an|and|to|of|for|with|is|le|la|les|l'|du|de|des|au|aux|avant|et|à|un|une|pour|avec|dès)$/i;
  function blocks(text) {
    var lines = text.replace(/\r/g, '').split('\n').map(function (l) { return l.replace(/\s+/g, ' ').trim(); }), out = [], cur = null;
    var wide = Math.max.apply(null, lines.map(function (l) { return l.length; }).concat([1]));
    lines.forEach(function (l, n) {
      if (/^(?:dear|hello|chers?|chères?|bonjour)\b[^.!?]{0,60},$/i.test(l)) { cur = null; return; }
      if (!l || !/[\p{L}\d]/u.test(l)) { if (!cur || !OPEN.test(cur.text)) cur = null; return; }
      var b = BULLET.test(l);
      if (b) { cur = { text: l.replace(BULLET, ''), bullet: true }; out.push(cur); if (/^\p{Lu}/u.test(lines[n + 1] || '')) cur = null; return; }
      var heading = l.length < 60 && !/[.,;:]$/.test(l) && (l === l.toUpperCase() || !cur);
      if (cur && !cur.closed && !(l === l.toUpperCase() && /\p{L}{4}/u.test(l))) {
        cur.text = /-$/.test(cur.text) ? cur.text.slice(0, -1) + l : cur.text + ' ' + l;
      } else { cur = { text: l, bullet: false, heading: heading }; out.push(cur); }
      // a photo often loses the blank lines: a short line with a new sentence under it ends its paragraph
      if (l.length < wide * 0.6 && !OPEN.test(l) && !/[,;:-]$/.test(l) && /^[\p{Lu}\d-]/u.test(lines[n + 1] || '')) cur.closed = true;
      if (/[:]$/.test(l) || (cur.heading && cur.text === l && l.length < 46 && l === l.toUpperCase())) cur.closed = true;
    });
    return out;
  }
  function sentences(t) {
    return t.replace(/\b(a|p)\.\s?m\./gi, '$1m').replace(/\b(20\d\d)\s+(?=\p{Lu}\p{Ll}+\s)/gu, '$1. ').replace(new RegExp('\\b(' + 'jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec|janv|févr|avr|juil|déc|mr|mrs|ms|mme|no|st|ste|mon|tue|tues|wed|thu|thurs|fri|sat|lun|mer|jeu|ven|vend|sam|dim' + ')\\.', 'gi'), '$1')
      .split(/(?<=[.!?])\s+(?=[\p{Lu}\d"«])/u).map(function (s) { return s.trim(); }).filter(Boolean);
  }
  function title(s, ds, ts, heading) {
    var bits = ds.concat(ts).sort(function (a, b) { return b.at - a.at; }), t = s;
    bits.forEach(function (x) { t = t.slice(0, x.at) + '\u0001' + t.slice(x.at + x.len); });
    t = t.replace(/\b(?:on|at|from|by|before|until|to|the|le|la|a|à|au|de|du|dès|avant|jusqu'au|entre|and|et)?\s*\u0001(?:\s*(?:to|until|and|-|–|à|au|et|a)?\s*\u0001)*/gi, ' \u0001 ');
    var part = t.split('\u0001').map(clean).filter(function (x) { return !/^(?:where|lieu|endroit|ou|où|time|heure)\s*:/i.test(x); }).sort(function (a, b) { return b.length - a.length; })[0] || '';
    part = part.replace(/^(?:(?:dear|chers?) [^,]+,|please note(?: that)?|we are (?:pleased|happy|excited) to (?:announce|invite you to)|nous avons le plaisir de vous (?:inviter à|annoncer)|veuillez noter que|just a reminder(?: that)?|reminder|rappel|date|when|quand)\s*[:,]?\s*/i, '')
      .replace(/\s+(?:are|is|sont|est)\s+(?:due|required|needed|expected|attendus?|requis)$/i, '').replace(/\s+(?:avant(?: le)?|before|by|and return it|et de la remettre avant)$/i, '')
      .replace(/\s+(?:on|at|is|are|sont|will be|will take place|takes place|aura lieu|se tiendra|sera|est|from|to|the|le|la|de|du|à|a|and|et|for|be|held|will)$/gi, '')
      .replace(/\s+(?:will take place|will be held|takes place|is|aura lieu|se tiendra|will be|on|from|à|le)$/i, '')
      .replace(/^(?:our|the|notre|la|le|les)\s+(?=\p{L}{4})/iu, '');
    part = clean(part);
    if (part.length < 5 && heading) part = clean(heading);
    if (part === part.toUpperCase()) part = part.toLowerCase();
    return cutWords(cap(part), 80);
  }
  function things(s) {
    var f = flat(s), m = BRING.exec(f);
    var rest = m ? s.slice(m.index + m[0].length) : s;
    rest = rest.replace(/^\s*(?:with (?:them|you|him|her)|avec (?:lui|elle|eux|vous)|en classe|à l'école|to school)?\s*:?\s*/i, '');
    rest = rest.split(/[.!?](?:\s|$)|\b(?:for the|for their|because|so that|as we|if |pour la|pour le|car |afin|si |on the day|ce jour-là|to school|à l'école|(?:on|le|for|pour|by)\s+\u0001|\u0001)/i)[0];
    return rest.split(/\s*[,;•]\s*|\s+(?:and|et|&|ainsi que|as well as)\s+/i).map(function (x) {
      return clean(x.replace(/^\s*(?:and|et|also|a|an|the|their|your|his|her|some|un|une|des|du|de la|de|d'|le|la|les|son|sa|ses|leur|votre|vos)\s+/i, '').replace(/^(?:a|an|their|un|une|d'|d’|l'|l’)\s*(?=\p{L}{3})/iu, function (z) { return /['’]$/.test(z) || /\s$/.test(z) ? '' : z; }));
    }).filter(function (x) { return x.length > 2 && x.length < 60 && /\p{L}{3}/u.test(x); }).slice(0, 10);
  }

  /* the date the letter was written: a short line near the top with only a date (and maybe a town) that isn't ahead of us */
  function topDate(text, today) {
    var n = 0;
    return text.split('\n').filter(function (l) {
      if (!l.trim() || ++n > 6) return true;
      var ds = dates(l, today); if (ds.length !== 1 || ds[0].ask === 'weekday' || times(l).length) return true;
      var rest = l.slice(0, ds[0].at) + l.slice(ds[0].at + ds[0].len);
      return !(rest.replace(/[^\p{L}]/gu, '').length < 16 && !/[:]/.test(rest) && ds[0].options[0] <= shift(today, 3));
    }).join('\n');
  }

  function parse(text, today) {
    var items = [], bs, last = null, heading = '', listFor = null, evNow = null;
    text = topDate(text || '', today); bs = blocks(text);
    function add(x) {
      var k = x.kind + '|' + flat(x.title) + '|' + (x.date ? x.date.options[0] : '');
      if (!x.title || items.some(function (i) { return i.k === k; })) return;
      x.k = k; x.id = 'l' + items.length; items.push(x);
    }
    bs.forEach(function (b, bi) {
      if (b.bullet && listFor) {
        things(b.text).forEach(function (t) { add({ kind: 'bring', title: cap(t), date: listFor.date, time: '', line: b.text }); });
        return;
      }
      if (!b.bullet && listFor && bi > listFor.bi) listFor = null;
      sentences(b.text).forEach(function (s, si) {
        var ds = dates(s, today), ts = times(s).filter(function (t) { return !ds.some(function (d) { return t.at < d.at + d.len && t.at + t.len > d.at; }); }), f = flat(s);
        var bring = BRING.test(f) && !STOPBRING.test(f), form = FORM.test(f) && (DUE.test(f) || /\b(?:please|merci|veuillez|must|doi[ts]|send)\b/.test(f) || ds.length);
        if (ds.length && !(form || DUE.test(f.slice(Math.max(0, ds[0].at - 26), ds[0].at + 1)))) last = ds[0];
        if (!ds.length && ts.length && evNow && evNow.bi === bi && !evNow.it.time && !form) { evNow.it.time = ts[0].t; evNow.it.line += ' ' + s; }
        if (bring) {
          var got = things(ds.slice().sort(function (a, b) { return b.at - a.at; }).reduce(function (t, d) { return t.slice(0, d.at) + '\u0001' + t.slice(d.at + d.len); }, s));
          var d = ds[0] || last;
          if (got.length && !(form && DUE.test(f))) got.forEach(function (t) { add({ kind: 'bring', title: cap(t), date: d || null, time: '', line: s }); });
          if (/:$/.test(b.text) || !got.length) listFor = { date: d || null, bi: bi };
          if (got.length || listFor) { if (!ds.length || (!ts.length && !/\b(?:trip|visit|sortie|party|fete|day|concert|meeting)\b/.test(f))) return; }
        }
        if (form) {
          var t = clean(s.replace(/^(?:please|merci de|veuillez|nous vous prions de)\s+/i, ''));
          var dd = ds.length ? ds[ds.length - 1] : null;
          add({ kind: 'task', title: title(t, dates(t, today), [], heading) || cutWords(cap(t), 80), date: dd, time: '', line: s });
          return;
        }
        if (!ds.length) return;
        var due = DUE.test(f.slice(Math.max(0, ds[0].at - 26), ds[0].at + 1));
        var name = title(s, ds, ts, heading), it = { kind: due ? 'task' : 'event', title: name, date: ds[0], time: due ? '' : (ts[0] ? ts[0].t : ''), line: s };
        add(it); if (!due) evNow = { bi: bi, it: it };
        // a second, different date in the same sentence is its own line ("concert on 12 May, rehearsal on 10 May")
        ds.slice(1, 4).forEach(function (d) {
          if (d.options[0] === ds[0].options[0] || /\b(?:to|until|au|-|–)\s*$/.test(f.slice(0, d.at))) return;
          var near = clean(s.slice(Math.max(0, s.lastIndexOf(',', d.at)), d.at).replace(/\b(?:on|le|the)\s*$/i, ''));
          add({ kind: 'event', title: cutWords(cap(near.length > 4 ? near : name), 80), date: d, time: '', line: s });
        });
      });
      if ((b.heading || b.closed) && !b.bullet && b.text.length < 70 && !dates(b.text, today).length) heading = b.text.replace(/:$/, '');
    });
    // a time on its own line ("Time: 9 am") belongs to the event just before it
    bs.forEach(function (b, bi) {
      if (!/^(?:time|when|heure|horaire|de|from|at|à)\b/i.test(b.text) || dates(b.text, today).length) return;
      var t = times(b.text)[0]; if (!t) return;
      var ev = items.filter(function (i) { return i.kind === 'event' && !i.time && bs.findIndex(function (z) { return z.text.indexOf(i.line) >= 0; }) <= bi; }).pop();
      if (ev) { ev.time = t.t; ev.line += '  ' + b.text; }
    });
    var asks = { year: false, order: false };
    items.forEach(function (i) { delete i.k; if (i.date) { if (i.date.ask === 'year' || i.date.noyear) asks.year = true; if (i.date.ask === 'order') asks.order = true; } });
    return { items: items.slice(0, 25), asks: asks };
  }

  /* ------------------------------------------------ the photo (browser only) */
  var loading = null, here = root.document && document.currentScript && document.currentScript.src || '';
  function asset(name) { return (here ? here.replace(/ftp-letter\.js.*$/, '') : new URL('_/theme/', location.href.split('#')[0]).href) + name + '?v=7'; }
  function script(src) { return new Promise(function (ok, no) { var s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = function () { s.remove(); no(new Error('load')); }; document.head.appendChild(s); }); }
  function bytes(name) { return fetch(asset(name)).then(function (r) { if (!r.ok) throw new Error('load'); return r.arrayBuffer(); }).then(function (b) { return new Uint8Array(b); }); }
  var step = function () {};
  function engine() {
    if (!loading) loading = script(asset('ocr-main.min.js')).then(function () { return Promise.all([bytes('ocr-eng.gz'), bytes('ocr-fra.gz')]); }).then(function (d) {
      return root.Tesseract.createWorker([{ code: 'eng', data: d[0] }, { code: 'fra', data: d[1] }], 1, {
        workerPath: asset('ocr-worker.min.js'), corePath: asset('ocr-core.wasm.js').replace(/\?.*$/, ''), cacheMethod: 'none',
        logger: function (m) { if (m.status === 'recognizing text') step('read', m.progress); } });
    }).catch(function (e) { loading = null; throw e; });
    return loading;
  }
  function draw(src, w, h, turn) {
    var c = document.createElement('canvas'), r = turn * Math.PI / 180, cw = Math.abs(w * Math.cos(r)) + Math.abs(h * Math.sin(r)), ch = Math.abs(w * Math.sin(r)) + Math.abs(h * Math.cos(r));
    c.width = Math.round(cw); c.height = Math.round(ch);
    var x = c.getContext('2d', { willReadFrequently: true }); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height);
    x.translate(c.width / 2, c.height / 2); x.rotate(r); x.drawImage(src, -w / 2, -h / 2, w, h); return c;
  }
  /* even out shadows and lamps: every spot is compared with the paper around it */
  function level(c) {
    var x = c.getContext('2d'), w = c.width, h = c.height, im = x.getImageData(0, 0, w, h), d = im.data, n = w * h, g = new Float32Array(n), i, s = 24;
    for (i = 0; i < n; i++) g[i] = d[i * 4] * 0.3 + d[i * 4 + 1] * 0.59 + d[i * 4 + 2] * 0.11;
    var bw = Math.ceil(w / s), bh = Math.ceil(h / s), bg = new Float32Array(bw * bh), bx, by;
    for (by = 0; by < bh; by++) for (bx = 0; bx < bw; bx++) {      // the paper's brightness in a tile: its 80th percentile
      var v = [];
      for (var yy = by * s; yy < Math.min(h, by * s + s); yy += 3) for (var xx = bx * s; xx < Math.min(w, bx * s + s); xx += 3) v.push(g[yy * w + xx]);
      v.sort(function (p, q) { return p - q; }); bg[by * bw + bx] = v[Math.floor(v.length * 0.8)] || 255;
    }
    var sm = new Float32Array(bg.length);
    for (by = 0; by < bh; by++) for (bx = 0; bx < bw; bx++) { var t = 0, k = 0, mx = 0; for (var a = -2; a <= 2; a++) for (var b = -2; b <= 2; b++) { var p = bg[(by + a) * bw + bx + b]; if (by + a >= 0 && by + a < bh && bx + b >= 0 && bx + b < bw) { t += p; k++; mx = Math.max(mx, p); } } sm[by * bw + bx] = (t / k + mx) / 2; }
    for (var y = 0; y < h; y++) for (var z = 0; z < w; z++) {
      var fx = Math.min(bw - 1.001, Math.max(0, z / s - 0.5)), fy = Math.min(bh - 1.001, Math.max(0, y / s - 0.5)), ix = fx | 0, iy = fy | 0, ux = fx - ix, uy = fy - iy, ix1 = Math.min(bw - 1, ix + 1), iy1 = Math.min(bh - 1, iy + 1);
      var q = (sm[iy * bw + ix] * (1 - ux) + sm[iy * bw + ix1] * ux) * (1 - uy) + (sm[iy1 * bw + ix] * (1 - ux) + sm[iy1 * bw + ix1] * ux) * uy;
      i = y * w + z; var o = Math.max(0, Math.min(255, ((g[i] / Math.max(12, q)) - 0.45) / 0.5 * 255));
      d[i * 4] = d[i * 4 + 1] = d[i * 4 + 2] = o;
    }
    x.putImageData(im, 0, 0); return c;
  }
  /* a dark photo is grainy: every point becomes the average of its neighbours before the paper is evened out */
  function calm(c) {
    var x = c.getContext('2d'), w = c.width, h = c.height, im = x.getImageData(0, 0, w, h), d = im.data, n = w * h, g = new Float32Array(n), i, sum = 0, rough = 0, k = 0;
    for (i = 0; i < n; i++) g[i] = d[i * 4] * 0.3 + d[i * 4 + 1] * 0.59 + d[i * 4 + 2] * 0.11;
    for (i = 1; i < n - 1; i += 7) { sum += g[i]; rough += Math.min(20, Math.abs(g[i] - (g[i - 1] + g[i + 1]) / 2)); k++; }
    if (rough / Math.max(1, sum) < 0.012) return c;
    var t = new Float32Array(n), y, z, pass = rough / sum > 0.03 ? 2 : 1;
    while (pass--) {
      for (y = 0; y < h; y++) for (z = 0; z < w; z++) { i = y * w + z; t[i] = (g[z ? i - 1 : i] + 2 * g[i] + g[z < w - 1 ? i + 1 : i]) / 4; }
      for (y = 0; y < h; y++) for (z = 0; z < w; z++) { i = y * w + z; g[i] = (t[y ? i - w : i] + 2 * t[i] + t[y < h - 1 ? i + w : i]) / 4; }
    }
    for (i = 0; i < n; i++) d[i * 4] = d[i * 4 + 1] = d[i * 4 + 2] = g[i];
    x.putImageData(im, 0, 0); return c;
  }
  /* a photo that is mostly noise can keep the reader busy for minutes: give up kindly */
  function soon(p) { return new Promise(function (ok, no) { var t = setTimeout(function () { stop(); no(new Error('slow')); }, 60000); p.then(function (v) { clearTimeout(t); ok(v); }, function (e) { clearTimeout(t); no(e); }); }); }
  /* how crooked: the angle whose rows alternate most sharply between text and gaps */
  function skew(c) {
    var w = 420, h = Math.max(1, Math.round(c.height * w / c.width)), t = document.createElement('canvas'); t.width = w; t.height = h;
    var x = t.getContext('2d', { willReadFrequently: true }); x.drawImage(c, 0, 0, w, h);
    var d = x.getImageData(0, 0, w, h).data, pts = [], i;
    for (i = 0; i < w * h; i++) if (d[i * 4] < 150) pts.push([i % w - w / 2, (i / w | 0) - h / 2]);
    if (pts.length < 60) return 0;
    if (pts.length > 14000) pts = pts.filter(function (p, k) { return k % Math.ceil(pts.length / 14000) === 0; });
    function score(a) { var s = Math.sin(a * Math.PI / 180), k = Math.cos(a * Math.PI / 180), rows = new Float32Array(1400), sum = 0; pts.forEach(function (p) { rows[Math.round(p[0] * s + p[1] * k) + 700]++; }); for (var r = 1; r < 1400; r++) { var q = rows[r] - rows[r - 1]; sum += q * q; } return sum; }
    var best = 0, top = score(0) * 1.02, a, v;
    for (a = -20; a <= 20; a += 1) { v = score(a); if (v > top) { top = v; best = a; } }
    var mid = best; for (a = mid - 0.9; a <= mid + 0.9; a += 0.3) { v = score(a); if (v > top) { top = v; best = a; } }
    return Math.abs(best) < 0.4 ? 0 : best;
  }
  async function read(blob, onStep) {
    step = onStep || function () {};
    var img; try { img = await createImageBitmap(blob, { imageOrientation: 'from-image' }); } catch (e) { throw new Error('photo'); }
    step('load', 0);
    var w = await engine(), long = Math.max(img.width, img.height), k = Math.min(2.2, 2300 / long); if (long < 500) k = 2.2;
    var ww = Math.round(img.width * k), hh = Math.round(img.height * k), best = null;
    async function go(turn, size) {
      size = size || 1;
      var c = level(calm(draw(img, ww * size, hh * size, turn))), s = skew(c);
      if (s) c = level(calm(draw(img, ww * size, hh * size, turn + s)));
      var r = await soon(w.recognize(c)), t = { text: r.data.text, sure: Math.round(r.data.confidence), angle: turn + s, words: (r.data.text.match(/\p{L}{3,}/gu) || []).length };
      if (!best || t.sure * Math.min(30, t.words) > best.sure * Math.min(30, best.words)) best = t;
      return t;
    }
    step('read', 0); await go(0);
    if (best.sure < 55 || best.words < 8) {        // maybe sideways or upside down: try that on a small copy first
      var first = best, turn = 0, top = 0;
      for (var t of [0, 90, 270, 180]) { step('turn', 0); best = null; var q = await go(t, 0.5), v = q.sure * Math.min(30, q.words); if (v > top * 1.15) { top = v; turn = t; } }
      best = first; if (turn) { step('read', 0); await go(turn); }
    }
    if (img.close) img.close();
    return best;
  }
  async function small(blob) {
    var img = await createImageBitmap(blob, { imageOrientation: 'from-image' }), k = Math.min(1, 1500 / Math.max(img.width, img.height));
    var c = draw(img, Math.round(img.width * k), Math.round(img.height * k), 0);
    return new Promise(function (ok) { c.toBlob(ok, 'image/jpeg', 0.8); });   // drawn again: no location or camera data inside
  }
  function stop() { var l = loading; loading = null; if (l) l.then(function (w) { w.terminate(); }).catch(function () {}); }

  var api = { parse: parse, read: read, small: small, stop: stop, dates: dates, times: times };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.FTPLetter = api;
})(typeof window !== 'undefined' ? window : globalThis);
