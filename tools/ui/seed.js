/* Sample family for ND check and screenshots: a fresh account each run (desktop and phone run at the same time), a board
   with two kid seats, jobs, plans, door list, sitter notes, a birthday and links. Gives window.SEED addresses. */
(async function () {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), $$ = (s) => Array.from(document.querySelectorAll(s));
  async function until(fn, what, ms) { const end = Date.now() + (ms || 60000); while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); } throw new Error('seed: timed out waiting for ' + what + ' at ' + location.hash); }
  const btn = (t) => $$('button').find((b) => b.textContent.trim().replace(/\s+/g, ' ') === t && b.offsetParent !== null);
  function type(i, v) { i.focus(); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); i.dispatchEvent(new Event('change', { bubbles: true })); }
  async function call(a, p) { const r = JSON.parse(await window.FTP.call(a, JSON.stringify(p || {}))); if (r.failed) throw new Error('seed: ' + a + ' failed'); return r; }
  const day = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); };
  const at = (n, h, m) => { const d = new Date(); d.setDate(d.getDate() + n); d.setHours(h, m || 0, 0, 0); return d.toISOString(); };

  location.hash = '#auth/signup';
  await until(() => window.UI_READY && btn('Create account'), 'sign-up');
  const box = $$('input.anvil-role-input');
  const email = 'nd' + Date.now() + Math.random().toString(36).slice(2, 6) + '@example.com', pw = 'Hb-' + Math.random().toString(36).slice(2) + '-Kq7';
  type(box[0], email);
  type(box[1], pw);
  const tick = document.querySelector('.auth input[type=checkbox]'); if (tick && !tick.checked) tick.click();
  btn('Create account').click();
  await until(() => window.UI_READY && location.hash === '#start' && btn('Create board'), 'start page');
  await call('create_family', { family_name: 'The Rivera family', display_name: 'Alex', avatar: '🦊', color: '#f07c2a', seed: false });
  let st = (await call('bootstrap')).state;
  const me = st.me;
  await call('add_kid', { display_name: 'Leo', avatar: '🦖', color: '#2fa36b' });
  await call('add_kid', { display_name: 'Maya', avatar: '🦄', color: '#e0559a' });
  st = (await call('bootstrap')).state;
  const leo = st.members.find((m) => m.name === 'Leo').id, maya = st.members.find((m) => m.name === 'Maya').id;
  const card = (x) => call('save_item', Object.assign({ kind: 'task', priority: 'normal', points: 0, recurrence: 'none' }, x));
  await card({ title: 'Take out the recycling', due_date: day(0), points: 10 });
  await card({ title: 'Feed the cat', due_date: day(0), points: 5, assignee: leo });
  await card({ title: 'Tidy the toys', due_date: day(0), points: 5, assignee: leo });
  await card({ title: 'Practise the piano', due_date: day(0), points: 5, assignee: maya });
  await card({ title: 'Sign the school form', due_date: day(-1), assignee: me, priority: 'high' });
  await card({ title: 'Cook soup', due_date: day(0), points: 10, assignee: me });
  await card({ title: 'Wash the car', points: 25 });
  const ev = await card({ kind: 'event', title: 'Swimming lesson', event_at: at(0, 16, 30), location: 'City pool' });
  await card({ kind: 'event', title: 'Parent evening', event_at: at(2, 18, 0), location: 'School' });
  await card({ kind: 'event', title: 'Dentist for Maya', event_at: at(2, 17, 30) });
  await card({ kind: 'want', title: 'A new board game' });
  const doneId = (await card({ title: 'Set the table', due_date: day(0), points: 5, assignee: maya })).saved;
  await call('complete', { id: doneId, for_member: maya });
  const line = (x) => call('line_save', x), all = [0, 1, 2, 3, 4, 5, 6];
  await line({ kind: 'leave', label: 'Lunch box', member: leo, days: all, pic: '🍱' });
  await line({ kind: 'leave', label: 'Swimming bag', member: leo, event_word: 'swim', pic: '🏊' });
  await line({ kind: 'leave', label: 'Library book', member: maya, days: all, pic: '📚' });
  await line({ kind: 'routine', label: 'Bath', at: '18:30', member: leo });
  await line({ kind: 'routine', label: 'Two stories, then lights out', at: '19:30' });
  await line({ kind: 'allergy', label: 'Peanuts', value: 'The pen is in the hall drawer', member: maya });
  await line({ kind: 'phone', label: 'Grandma', value: '+1 555 0100' });
  await line({ kind: 'rule', label: 'Screens off at seven' });
  await call('plan_set', { day: day(0), slot: 'dinner', member: me, text: 'Lentil soup' });
  await call('plan_set', { day: day(0), slot: 'drive:' + ev.saved, member: me });
  await call('privacy_save', { country: 'CA' });
  const sit = await call('sitter_link', { day: day(0), kids: [leo, maya], parts: ['routine', 'allergy', 'phone', 'rule'], note: 'Back at eleven. Pizza is in the freezer.' });
  const party = (await call('party_save', { name: 'Maya', member: maya, day: day(20), at: '14:00', place: 'At home' })).party;
  for (const [n, f] of [['Noah', 'No nuts'], ['Ella', ''], ['Sofia', '']]) await call('guest_save', { party, name: n, food: f, coming: n === 'Ella' ? '' : 'yes' });
  for (const t of ['Watercolour set', 'A book about whales', 'Roller skates, size 31']) await call('gift_save', { party, title: t });
  await call('home_start', { label: 'Maple Street', kids: ['Leo', 'Maya'] });
  await call('tablet_save', { pin: '2468' });
  st = (await call('bootstrap')).state;
  window.SEED = { login: [email, pw], sitter: '#sitter/' + sit.link.token, party: '#birthday/' + party, ids: { me, leo, maya, party } };
  if (st.x.unlocked) {
    window.SEED.gifts = '#gifts/' + (await call('gift_link', { party })).link.token;
    window.SEED.tablet = '#tablet/' + (await call('tablet_link', { name: 'Kitchen' })).link.token;
  }
  location.hash = '#home';
  await until(() => window.UI_READY && location.hash === '#home' && document.querySelector('.hm-job'), 'Today with jobs');
  return window.SEED;
})();
