/* The school-letter reader without a photo: node tools/testing/test_letter.mjs
   letters.json holds five made-up letters (English and French); the last cases are what a photo typically breaks. */
import { createRequire } from 'module';
import fs from 'fs'; import os from 'os'; import path from 'path'; import { fileURLToPath } from 'url';
const here = path.dirname(fileURLToPath(import.meta.url)), tmp = path.join(os.tmpdir(), 'ftp-letter-' + process.pid + '.cjs');
fs.copyFileSync(path.join(here, '../../theme/assets/ftp-letter.js'), tmp);
const L = createRequire(import.meta.url)(tmp); fs.unlinkSync(tmp);
const T = JSON.parse(fs.readFileSync(path.join(here, 'letters.json'), 'utf8'));
let bad = 0;
const ok = (c, m) => { if (!c) { bad++; console.log('FAILED', m); } else console.log('ok    ', m); };
const read = (t, today) => L.parse(t, today || '2026-12-26');
const row = (i) => i.kind + ' ' + i.title + ' ' + (i.date ? i.date.options[0] + (i.date.ask ? '?' + i.date.ask : '') : '-') + (i.time ? ' ' + i.time : '');
const want = {
  en1: ['event Class is going to the Science Centre 2027-01-14 08:45', 'task Sign the permission slip 2027-01-08', 'bring Packed lunch without nuts 2027-01-14', 'bring Water bottle 2027-01-14', 'bring Warm coat 2027-01-14', 'bring Boots 2027-01-14'],
  fr1: ['event Sortie au musée 2027-01-21 08:30', "task Signer l'autorisation ci-jointe 2027-01-12", 'bring Lunch froid 2027-01-21', "bring Bouteille d'eau 2027-01-21", 'bring Bottes 2027-01-21', 'bring Manteau chaud 2027-01-21'],
  en2: ['event Winter concert 2027-02-11?year 18:00', 'event Dress rehearsal 2027-02-09?year 10:00', 'bring White shirt 2027-02-09?year', 'bring Black shoes 2027-02-09?year', 'event School photos 2027-04-03?order', 'task Order forms 2027-03-01?order'],
  fr2: ["event Spectacle d'hiver 2027-02-11?year 18:30", 'bring Chandail blanc 2027-02-11?year', 'bring Souliers noirs 2027-02-11?year', "event L'école sera fermée 2027-02-01?year", 'event Rencontre de parents 2027-03-05?order 17:00', 'task Confirmer votre présence 2027-02-26?year'],
};
for (const k in want) { const got = read(T[k].text, T[k].today).items.map(row); ok(JSON.stringify(got) === JSON.stringify(want[k]), k + (JSON.stringify(got) === JSON.stringify(want[k]) ? '' : ' got ' + JSON.stringify(got, null, 1))); }
for (const k of ['en1', 'fr1']) { const got = read(T[k].text.replace(/\n\s*\n/g, '\n'), T[k].today).items.map(row); ok(JSON.stringify(got) === JSON.stringify(want[k]), k + ' without blank lines ' + (JSON.stringify(got) === JSON.stringify(want[k]) ? '' : JSON.stringify(got))); }
{ const got = read(T.en1.text.replace('January 8, 2027.', 'January 8, 2027').replace(/2027\s*\n+On/, '2027\nOn')).items.map(row); ok(got.includes('bring Water bottle 2027-01-14'), 'a lost full stop does not move the bring list to the form date'); }
ok(read("L'école sera fermée le lundi ler février 2027.").items[0].date.options[0] === '2027-02-01', '"ler février" is the 1st');
ok(read('Swimming on 03/04.').asks.order && read('Swimming on 03/04.').asks.year, '03/04 is asked about');
ok(!read('Swimming on 03/04/2027.').asks.year && read('Swimming on 03/04/2027.').asks.order, '03/04/2027: only the order is asked');
ok(read('Swimming on Tuesday 14 January 2027.').items[0].date.warn === 'weekday', 'a weekday that does not fit is pointed out');
ok(read('Come on Friday at 9 am.').items[0].date.ask === 'weekday', 'a bare weekday is asked about');
ok(!read('Lunch costs $12.50 for 3/4 of the class.').items.some((i) => i.kind === 'event' && i.date.options[0].endsWith('12-50')), 'prices are not dates');
{ const got = read('Please return the signed form by\n\n7 May 2027.\n\nPlease bring a packed lunch on 14 May 2027.').items.map(row); ok(got.length === 2 && got[0].endsWith('2027-05-07') && got[1] === 'bring Packed lunch 2027-05-14', 'a gap in the middle of a sentence, and no date inside a title ' + got); }
ok(read('').items.length === 0 && read('Dear all, thank you!').items.length === 0, 'nothing found is nothing');
ok(read(T.en1.text).items.every((i) => i.line && i.line.length > 3), 'every suggestion carries its line');
console.log(bad ? bad + ' FAILED' : 'ALL OK'); process.exit(bad ? 1 : 0);
