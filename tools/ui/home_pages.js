/* Click-through of the family pages, after tools/ui/seed.js in the same browser: a drawn school letter read on the device,
   letter to board, gifts claimed and given back, sitter link ended, two homes joined by a second family and ended, the
   kids' view and the kitchen tablet with their locks. Test addresses and invented names only. Resolves to {ok, log}. */
(async function () {
  const log = [], t0 = Date.now(), say = (m) => log.push(((Date.now() - t0) / 1000).toFixed(1) + 's ' + m);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) { const end = Date.now() + (ms || 30000); while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); } throw new Error('timed out waiting for: ' + what); }
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s)), seen = (e) => e && e.offsetParent !== null;
  const btn = (t, root) => Array.from((root || document).querySelectorAll('button')).find((b) => b.textContent.trim().replace(/\s+/g, ' ') === t && seen(b));
  const press = async (t, root) => (await until(() => btn(t, typeof root === 'string' ? $(root) : root), 'button "' + t + '"')).click();
  const body = () => ($('.content') || document.body).innerText;
  const has = (t, ms) => until(() => body().includes(t), 'the words "' + t + '"', ms);
  const ok = (c, m) => { if (!c) throw new Error('FAILED: ' + m); say('ok   ' + m); };
  function type(i, v) { i.focus(); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); i.dispatchEvent(new Event('change', { bubbles: true })); }
  async function go(hash) { if (location.hash !== hash) window.UI_READY = false; location.hash = hash; await until(() => window.UI_READY, hash); await sleep(500); }
  const call = async (a, p) => JSON.parse(await window.FTP.call(a, JSON.stringify(p || {})));
  const state = async () => (await call('bootstrap')).state;
  async function out() { await go('#family'); $$('button.setting').find((b) => /^Log out/.test(b.textContent.trim())).click(); await sleep(600); const y = btn('Log out', $('.modal')); if (y) y.click(); await until(() => /^#(landing|auth)/.test(location.hash) || !location.hash, 'signed out'); await sleep(800); }
  async function login(who) {
    await go('#auth'); await until(() => $$('.auth input.anvil-role-input').filter(seen).length === 2, 'the login form'); await sleep(1500);
    const b = $$('.auth input.anvil-role-input').filter(seen); type(b[0], who[0]); type(b[1], who[1]);
    $$('.auth .anvil-role-btn-block button').find((x) => /Log in/.test(x.textContent) && seen(x)).click(); await sleep(4000);
    say('     login message: ' + (($('.auth .anvil-role-err') || {}).textContent || 'none'));
    await until(() => window.UI_READY && !/^#(auth|landing)/.test(location.hash), 'signed in', 60000); await sleep(800);
  }
  const S = window.SEED;
  try {
    // ---- a letter: drawn here, read here
    await go('#letter');
    const cv = document.createElement('canvas'); cv.width = 1300; cv.height = 1500;
    const c = cv.getContext('2d'); c.fillStyle = '#fff'; c.fillRect(0, 0, 1300, 1500); c.fillStyle = '#111'; c.font = '34px Arial';
    ['Maple Hill School', '', 'Dear parents,', '', 'Our class goes to the science museum on 14 May 2027', 'at 9:15.', '', 'Please return the signed permission form by', '7 May 2027.', '', 'Please bring a packed lunch on 14 May 2027.', '', 'The book fair is on 03/06.', '', 'Kind regards,', 'The office'].forEach((t, i) => c.fillText(t, 90, 130 + i * 62));
    const blob = await new Promise((r) => cv.toBlob(r, 'image/png')), dt = new DataTransfer(); dt.items.add(new File([blob], 'letter.png', { type: 'image/png' }));
    const f = $('#hm-file'); f.files = dt.files; f.dispatchEvent(new Event('change', { bubbles: true }));
    const before = (await state()).items.length;
    await until(() => $$('.hm-find').length || /couldn't be read|No dates/.test(body()), 'the letter to be read', 120000);
    const finds = $$('.hm-find').map((x) => x.querySelector('input:not([type=checkbox])').value + ' | ' + x.querySelector('input[type=date]').value + ' | ' + x.querySelector('.hm-source').textContent.trim());
    finds.forEach((x) => say('     ' + x.replace(/[^ -~]/g, "'")));
    ok(finds.length >= 3 && finds.some((x) => x.includes('2027-05-14')) && finds.some((x) => x.includes('2027-05-07')), 'letter photo: ' + finds.length + ' suggestions with their dates');
    ok(finds.every((x) => /In the letter/.test(x)), 'every suggestion shows its line of the letter');
    ok((await state()).items.length === before, 'nothing is on the board before a grown-up confirms');
    ok(/which year/.test(body()) && /two ways/.test(body()), '03/06 without a year is asked about');
    await press('Put ' + finds.length + ' on the fridge'); await sleep(900);
    ok((await state()).items.length === before, 'an open question stops the button');
    for (const x of $$('.hm-find')) if (!x.querySelector('input[type=date]').value) x.querySelector('input[type=checkbox]').click();
    for (const x of $$('.hm-find')) { const t = x.querySelector('input[type=time]'); if (!t.value) type(t, '09:15'); }
    await sleep(300); $$('button').find((b) => /on the fridge$/.test(b.textContent) && seen(b)).click();
    await has('on the fridge.');
    ok((await state()).items.length > before, 'confirmed suggestions are on the board');

    // ---- gifts
    if (S.gifts) {
      await go(S.gifts); await press("I'll give this"); await press("Yes, I'll give this"); await has("You're giving this");
      ok(true, 'relative claims a gift without an account');
      await go(S.party); await has('1 of 3 chosen', 20000);
      ok(!/given by/i.test(body()), 'family sees that one is chosen, not by whom');
      await go(S.gifts); await press('Give it back'); await until(() => !/You're giving this/.test(body()), 'gift given back'); ok(true, 'the same phone can give it back');
    }
    // ---- sitter
    await go(S.sitter); await has('Everything for tonight');
    const sit = document.body.innerText; ok(/Peanuts/.test(sit) && /911/.test(sit) && !/Rivera|Wash the car|Lentil|Parent evening/.test(sit), 'sitter page: allergy and 911, nothing else of the family');
    ok($('meta[name=robots][content*=noindex]'), 'sitter page asks not to be indexed');
    await go('#babysitter'); await press('End it now'); await sleep(500); const sure = btn('End it', $('.modal')) || btn('End it now', $('.modal')); if (sure) sure.click(); await sleep(1500);
    await go(S.sitter); await has('This page has ended'); ok(true, 'an ended sitter link shows nothing');

    // ---- kids' view and its lock
    await go('#kids/' + S.ids.leo); await until(() => $('.hm-kdone'), 'the big button');
    const kid = (await state()).items.filter((i) => i.assignee === S.ids.leo && i.status === 'todo').length;
    location.hash = '#board'; await sleep(2500); ok($('.hm-kdone') && !seen($('.rail-item')), 'another address or Back stays in the kids\' view');
    $('.hm-kdone').click(); await until(() => $('.hm-koops'), 'the way back'); $('.hm-koops').click(); await until(() => $('.hm-kdone'), 'back after oops');
    for (let i = 0; i < 6 && $('.hm-kdone'); i++) { $('.hm-kdone').click(); await sleep(7500); }
    ok(!$('.hm-kdone') && $('.hm-kmain.done'), 'all of today\'s pictures done');
    const after = (await state()).items.filter((i) => i.assignee === S.ids.leo && i.status === 'todo' && i.due_date).length; ok(after < kid, 'finished jobs reached the board (' + kid + ' -> ' + after + ')');
    const cn = $('.hm-corner'); cn.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); await sleep(1000); cn.dispatchEvent(new PointerEvent('pointerup', { bubbles: true })); await sleep(2500);
    ok(!$('.hm-sum'), 'a short press on the corner does nothing');
    cn.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); await until(() => $('.hm-sum'), 'the sum');
    const q = $('.hm-kq').textContent.match(/\d+/g).map(Number); type($('.hm-sum input'), '1'); await press('Leave', '.hm-sum'); await sleep(600); ok($('.hm-sum'), 'a wrong answer stays');
    type($('.hm-sum input'), String(q[0] * q[1])); await press('Leave', '.hm-sum'); await until(() => location.hash === '#home', 'home after the sum'); ok(true, 'the sum lets a grown-up out');

    // ---- two homes
    await go('#homes'); const code = (await until(() => $('.hm-code'), 'code')).textContent.replace(/\s/g, '');
    await out(); await go('#auth/signup');
    const two = ['nd2' + Date.now() + '@example.com', 'Hb-' + Math.random().toString(36).slice(2) + '-Kq7'], b2 = $$('input.anvil-role-input'); type(b2[0], two[0]); type(b2[1], two[1]);
    const tk = $('.auth input[type=checkbox]'); if (tk && !tk.checked) tk.click(); await press('Create account'); await until(() => location.hash === '#start' && btn('Create board'), 'start page', 60000);
    await call('create_family', { family_name: 'Second home', display_name: 'Sam', avatar: '🐻', color: '#3b7de0', seed: false }); await call('bootstrap');
    await go('#home'); await go('#homes'); const i2 = await until(() => { const x = $$('.hm-stack input').filter(seen); return x.length >= 3 && x; }, 'the join form');
    type(i2.find((i) => /10 letters/.test(i.placeholder)), code); type(i2.find((i) => i.placeholder === 'Oak Road'), 'Oak Road'); await press('Join'); await has('Waiting for the other home'); ok(true, 'second home entered the code');
    ok(!/Rivera|Alex|Wash the car/.test(JSON.stringify(await state())), 'the second home got nothing of the first board');
    await out(); await login(S.login); await go('#homes'); await press('Yes, link the homes'); await has('propose a rhythm'); await press('Propose it'); await has('A new rhythm is proposed'); ok(true, 'first home confirmed and proposed a rhythm');
    const ln = $('input[aria-label="A line for the other home"]'); type(ln, 'Rain boots are in the car'); await press('Share this line'); await until(() => btn('Take back'), 'shared line');
    await out(); await login(two); await go('#homes'); await press('Agree'); await has('The next five weeks'); ok(/Rain boots are in the car/.test(body()), 'second home agreed and reads the shared line');
    ok(!/Rivera|Alex|Wash the car|Dentist/.test(JSON.stringify(await state())), 'still nothing else crossed over');
    window.SEED2 = two; document.body.dataset.shot = 'homes'; await sleep(400);
    const later = $$('.hm-cal button.hm-day'); later[later.length - 3].click(); await press('Ask', '.modal'); await until(() => /instead\?/.test(body()), 'the question about a day'); ok(true, 'asked to change a day, no reason wanted');
    await press('End the link'); await press('End it', '.modal'); await until(() => /Make a code/.test(body()), 'link ended'); ok(true, 'either home can end the link');
    await out(); await login(S.login); await go('#homes'); await until(() => /has ended/.test(body()), 'the first home hears it'); ok(!/Rain boots are in the car/.test(body()), 'shared lines are gone in both homes');

    // ---- kitchen tablet
    if (S.tablet) {
      await out(); await go(S.tablet); await press('Start on this device'); await until(() => $('.hm-tclock'), 'the tablet');
      const t = document.body.innerText; ok(!/Alex|Leo|City pool|Rivera/.test(t), 'tablet shows no names, places or notes');
      location.hash = '#auth'; await sleep(2500); ok($('.hm-tclock'), 'another address comes back to the tablet page');
      const p = $$('.hm-big:not(.plain):not(.on)')[0]; if (p) { p.click(); await until(() => $('.hm-big.on'), 'a tick'); ok(true, 'a child ticks something on the tablet'); }
      $('.hm-corner').click(); const pin = await until(() => $('.hm-sum input'), 'PIN'); type(pin, '1111'); await press('Leave', '.hm-sum'); await until(() => /not the PIN/.test($('.hm-sum').textContent), 'the no to a wrong PIN', 15000); ok(true, 'wrong PIN stays');
      type($('.hm-sum input'), '2468'); await press('Leave', '.hm-sum'); await until(() => /^#(landing|home|auth)/.test(location.hash), 'out with the PIN'); ok(true, 'the PIN lets a grown-up out');
    }
    say('PASSED'); return { ok: true, log };
  } catch (e) {
    say(String(e && e.message || e)); say('at ' + location.hash + ' | ' + body().replace(/\s+/g, ' ').slice(0, 400).replace(/[^ -~]/g, '?'));
    return { ok: false, log };
  }
})();
