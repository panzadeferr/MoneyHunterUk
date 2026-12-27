// Checks /after-christmas/: date switches, tracker (add/edit/delete/totals), act-by dates, Return choice, checklists (at 360px), Tide only when ticked, share text, delete my list.
// Needs a local server on :8765: PLAYWRIGHT=/path/index.mjs CHROMIUM=/path/chromium node tests/browser_after_christmas.mjs
const {chromium} = await import(process.env.PLAYWRIGHT || 'playwright');
const b = await chromium.launch(process.env.CHROMIUM ? {executablePath: process.env.CHROMIUM} : {});
const out = []; const ok = (n, c, x = '') => out.push((c ? 'PASS ' : 'FAIL ') + n + (x ? ' — ' + x : ''));
const PAGE = 'http://localhost:8765/after-christmas/';
async function open(q = '', w = 420) {
  const ctx = await b.newContext({viewport: {width: w, height: 900}, permissions: ['clipboard-read', 'clipboard-write']});
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.route(u => !new URL(u.toString()).hostname.includes('localhost'), r => r.abort());
  await p.goto(PAGE + q); await p.waitForTimeout(300); p.errs = errs; return p;
}
// date switches
let p = await open('?mh_date=2026-12-14');
ok('soft launch headline', /Get ready: clear some space first/.test(await p.textContent('#lede')));
ok('soft launch small line', await p.isVisible('#softnote') && /Money may not arrive before Christmas/.test(await p.textContent('#softnote')));
ok('title is the Dilemma', /The After-Christmas Dilemma/.test(await p.textContent('h1')));
p = await open('?mh_date=2026-12-26');
ok('main launch headline', /Beat the Clutter Monster/.test(await p.textContent('#lede')) && !(await p.isVisible('#softnote')));
ok('offers visible in season', await p.isVisible('#vinted'));
ok('Lloyds block shows, no referral, own switch page', await p.isVisible('#lloyds') && (await p.$$eval('#lloyds a', as => as.map(a => a.href))).every(h => h === 'https://www.lloydsbank.com/current-accounts/switch.html'));
ok('Lloyds text keeps £200 and 3 direct debits', /£200/.test(await p.textContent('#lloyds')) && /3 active direct debits/.test(await p.textContent('#lloyds')));
ok('Lebara link present, labelled Ad and sponsored', await p.evaluate(()=>{const a=[...document.querySelectorAll('a')].find(x=>/aklam\.io/.test(x.href));return !!a&&/Ad/.test(a.textContent)&&/sponsored/.test(a.rel)}));
p = await open('?mh_date=2027-01-08');
ok('Lloyds still shown on 8 Jan 2027', await p.isVisible('#lloyds'));
p = await open('?mh_date=2027-01-09');
ok('Lloyds removes itself from 9 Jan 2027', !(await p.isVisible('#lloyds')));
p = await open('?mh_date=2027-03-01');
ok('season ended message', await p.isVisible('#ended') && !(await p.isVisible('#vinted')));
p = await open('?mh_date=2027-02-28');
ok('28 Feb is still in season', !(await p.isVisible('#ended')));
// tracker
p = await open('?mh_date=2026-12-27');
ok('empty state', /Nothing here yet/.test(await p.textContent('#empty')));
ok('Tide hidden by default', !(await p.isVisible('#tide')));
await p.fill('#name', 'Jumper'); await p.selectOption('#choice', 'Sell'); await p.selectOption('#where', 'Vinted'); await p.fill('#ask', '12.50'); await p.click('#addbtn');
await p.fill('#name', 'Lamp'); await p.selectOption('#choice', 'Sell'); await p.selectOption('#where', 'eBay'); await p.fill('#ask', '20'); await p.check('#sold'); await p.fill('#final', '15'); await p.click('#addbtn');
await p.fill('#name', 'Book'); await p.selectOption('#choice', 'Sell'); await p.fill('#ask', '5'); await p.check('#sold'); await p.fill('#final', '4'); await p.selectOption('#paid', 'voucher'); await p.click('#addbtn');
await p.fill('#name', 'Scarf'); await p.selectOption('#choice', 'Keep'); await p.click('#addbtn');
ok('4 rows', (await p.$$('#rows .item')).length === 4);
ok('sold cash = £15.00', await p.textContent('#t_sold') === '£15.00', await p.textContent('#t_sold'));
ok('still listed = £12.50', await p.textContent('#t_listed') === '£12.50', await p.textContent('#t_listed'));
ok('vouchers = £4.00', await p.textContent('#t_voucher') === '£4.00', await p.textContent('#t_voucher'));
ok('totals never summed', !(await p.textContent('.totals')).includes('£31.50'));
await p.fill('#yearly', '120');
// stored locally only
const stored = await p.evaluate(() => localStorage.getItem('mh_ac_v1'));
ok('saved in localStorage', /Jumper/.test(stored) && /"yearly":"120"/.test(stored));
// reload keeps list
await p.reload(); await p.waitForTimeout(200);
ok('list survives reload', (await p.$$('#rows .item')).length === 4 && await p.inputValue('#yearly') === '120');
// edit
await p.click('button[aria-label="Edit Jumper"]'); await p.check('#sold'); await p.fill('#final', '10'); await p.click('#addbtn');
ok('edit moves item to sold', await p.textContent('#t_sold') === '£25.00' && await p.textContent('#t_listed') === '£0.00');
ok('edit did not add a row', (await p.$$('#rows .item')).length === 4);
// single delete
await p.click('button[aria-label="Delete Scarf"]');
ok('row delete', (await p.$$('#rows .item')).length === 3);
// Tide only when ticked
await p.check('#biz');
ok('Tide shows when ticked', await p.isVisible('#tide'));
// markup rules on referral links
const links = await p.$$eval('a[data-ref]', as => as.map(a => ({h: a.href, r: a.rel})));
ok('every referral link is sponsored nofollow noopener', links.length >= 9 && links.every(l => /sponsored/.test(l.r) && /nofollow/.test(l.r) && /noopener/.test(l.r)), String(links.length));
const nonref = await p.$$eval('a[href^="http"]:not([data-ref])', as => as.map(a => a.href));
ok('plain links carry no referral', nonref.every(h => !/invite|share\.octopus|aklam|ref\/|onelink|cheddar|api\.tide|8TGF/.test(h)), nonref.join(' '));
ok('no Rakuten, no Trading.com', !/rakuten|trading\.com|trading 212/i.test(await p.content()));
ok('no "free money"/guaranteed', !/free money|guaranteed|risk-free|easy money/i.test(await p.textContent('body')));
// share text has no money or item names
await p.evaluate(() => { Object.defineProperty(navigator, 'share', {value: undefined, configurable: true}); });
await p.click('#share'); await p.waitForTimeout(200);
const msg = await p.textContent('#msg'); const clip = await p.evaluate(() => navigator.clipboard.readText().catch(() => ''));
ok('share text has no item names or £', !/Jumper|Lamp|Book|£/.test(clip + msg) && /3 decisions/.test(clip + msg), clip);
// delete my list needs two taps
await p.click('#del'); ok('first tap only arms', (await p.$$('#rows .item')).length === 3 && /Tap again/.test(await p.textContent('#del')));
await p.click('#del');
ok('second tap deletes everything', (await p.$$('#rows .item')).length === 0 && await p.evaluate(() => localStorage.getItem('mh_ac_v1')) === null && /Nothing here yet/.test(await p.textContent('#empty')));
ok('no page errors', p.errs.length === 0, p.errs.join('|'));
// nothing sent: no non-local requests were made by the page
const reqs = []; const ctx2 = await b.newContext(); const p2 = await ctx2.newPage();
p2.on('request', r => { if (!r.url().includes('localhost') && !/umami\.is/.test(r.url())) reqs.push(r.url()); });
await p2.route(u => !new URL(u.toString()).hostname.includes('localhost'), r => r.abort());
await p2.goto(PAGE); await p2.fill('#name', 'Secret thing'); await p2.click('#addbtn'); await p2.waitForTimeout(300);
ok('item data sends nothing off the device', reqs.length === 0, reqs.join(' '));
// Phase 1: act-by dates, Return choice, checklist (360px phone)
p = await open('?mh_date=2026-12-27', 360);
ok('Return choice exists', (await p.$$eval('#choice option', o => o.map(x => x.textContent))).join() === 'Keep,Sell,Swap,Donate,Return');
await p.fill('#name', 'Headphones'); await p.selectOption('#choice', 'Return'); await p.fill('#act', '2027-01-09'); await p.click('#addbtn');
await p.fill('#name', 'Jumper'); await p.selectOption('#choice', 'Sell'); await p.fill('#ask', '18'); await p.fill('#act', '2027-01-15'); await p.click('#addbtn');
await p.fill('#name', 'Mug'); await p.selectOption('#choice', 'Keep'); await p.click('#addbtn');
await p.fill('#name', 'Old gift card'); await p.selectOption('#choice', 'Donate'); await p.fill('#act', '2027-01-02'); await p.click('#addbtn');
const names = await p.$$eval('#rows .item h3', h => h.map(x => x.textContent));
ok('list sorted by nearest date, undated last', names.join() === 'Old gift card,Headphones,Jumper,Mug', names.join());
ok('next deadline box shows nearest date', /Next deadline: Old gift card, act by 2 Jan 2027 \(6 days\)/.test(await p.textContent('#next')), await p.textContent('#next'));
ok('deadline box has the typed-dates wording', /Dates are the ones you typed in\. Check the shop's own returns policy\./.test(await p.textContent('#next')));
ok('Headphones shows 13 days', /Act by 9 Jan 2027 \(13 days\)/.test(await p.textContent('#rows')));
// checklist per choice
const steps = async n => p.$$eval(`#rows .item:has(button[aria-label="Edit ${n}"]) .steps label`, l => l.map(x => x.textContent));
ok('Return checklist', (await steps('Headphones')).join('|') === "Found the receipt|Checked the shop's policy|Returned it");
ok('Sell checklist', (await steps('Jumper')).join('|') === 'Photos taken|Listed|Sold|Posted');
ok('Donate checklist', (await steps('Old gift card')).join('|') === 'Dropped off');
ok('Keep has no checklist', (await steps('Mug')).length === 0);
const card = n => `#rows .item:has(button[aria-label="Edit ${n}"])`;
await p.check(`${card('Old gift card')} input[data-step="0"]`);
ok('finished item leaves the deadline box', /Next deadline: Headphones, act by 9 Jan 2027 \(13 days\)/.test(await p.textContent('#next')), await p.textContent('#next'));
await p.check(`${card('Headphones')} input[data-step="0"]`); await p.check(`${card('Headphones')} input[data-step="1"]`);
await p.reload(); await p.waitForTimeout(200);
ok('ticks survive reload', await p.isChecked(`${card('Headphones')} input[data-step="1"]`) && !(await p.isChecked(`${card('Headphones')} input[data-step="2"]`)));
// Sold step opens edit with the price field
await p.check(`${card('Jumper')} input[data-step="2"]`);
ok('Sold step opens the edit form with Sold ticked', await p.isChecked('#sold') && await p.isVisible('#final') && /Save item/.test(await p.textContent('#addbtn')));
await p.fill('#final', '16'); await p.click('#addbtn');
ok('Sold step now ticked, cash total updated, other ticks kept', await p.isChecked(`${card('Jumper')} input[data-step="2"]`) && await p.textContent('#t_sold') === '£16.00');
await p.check(`${card('Jumper')} input[data-step="0"]`); await p.click(`button[aria-label="Edit Jumper"]`); await p.fill('#act', '2027-01-20'); await p.click('#addbtn');
ok('edit keeps checklist ticks', await p.isChecked(`${card('Jumper')} input[data-step="0"]`));
await p.uncheck(`${card('Jumper')} input[data-step="2"]`);
ok('untick Sold removes it from sold cash', await p.textContent('#t_sold') === '£0.00');
ok('no horizontal scroll at 360px', await p.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), await p.evaluate(() => document.documentElement.scrollWidth + '>' + document.documentElement.clientWidth));
ok('data stays in localStorage only', /"act":"2027-01-09"/.test(await p.evaluate(() => localStorage.getItem('mh_ac_v1'))));
// date passed
p = await open('?mh_date=2027-01-10', 360);
await p.evaluate(() => localStorage.setItem('mh_ac_v1', JSON.stringify({items: [{name: 'Late thing', choice: 'Return', act: '2027-01-09'}], yearly: '', biz: false}))); await p.reload(); await p.waitForTimeout(200);
ok('past date shows "date passed" and no deadline box', /date passed/.test(await p.textContent('#rows')) && !(await p.isVisible('#next')));
// old saved lists (no act or steps) still load
p = await open('?mh_date=2026-12-27', 360);
await p.evaluate(() => localStorage.setItem('mh_ac_v1', JSON.stringify({items: [{name: 'Old jumper', choice: 'Sell', where: 'eBay', ask: '10', sold: true, final: '8', paid: 'cash'}, {name: 'Old scarf', choice: 'Keep'}, {name: 'Bad', choice: 'Weird', steps: 'x', act: 'soon'}], yearly: '50', biz: false})));
await p.reload(); await p.waitForTimeout(200);
ok('old list loads: 3 cards, sold total kept, no errors', (await p.$$('#rows .item')).length === 3 && await p.textContent('#t_sold') === '£8.00' && p.errs.length === 0, p.errs.join('|'));
ok('old sold item shows Sold ticked', await p.isChecked(`${card('Old jumper')} input[data-step="2"]`));
ok('no deadline box without dates', !(await p.isVisible('#next')));
ok('bad stored values are cleaned', !(await p.textContent('#rows')).includes('soon') && /Keep/.test(await p.textContent(card('Bad'))));
// long name does not break the layout
await p.fill('#name', 'A'.repeat(60)); await p.click('#addbtn');
ok('long name fits at 360px', await p.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth));
ok('Phase 1 text has no forbidden words', !/free money|guaranteed|risk-free|easy money|\bfree\b/i.test((await p.textContent('#next')) + (await p.textContent('#rows'))));
// Phase 2: what would I keep, price check, Clutter Monster, chips, Lloyds countdown, Money Drop, tracking
p = await open('?mh_date=2026-12-27', 360);
ok('Lloyds countdown shows days left', /Offer ends 8 January 2027: 12 days left\./.test(await p.textContent('#lcount')), await p.textContent('#lcount'));
p = await open('?mh_date=2027-01-08', 360);
ok('Lloyds countdown last day', /Last day to start your switch: today/.test(await p.textContent('#lcount')));
p = await open('?mh_date=2026-12-27', 360);
ok('monster hidden with empty list', !(await p.isVisible('#monster')));
await p.click('#qchips button[data-q="Gadget"]');
ok('quick chip fills the name', await p.inputValue('#name') === 'Gadget');
await p.fill('#name', 'Red jumper & co'); await p.selectOption('#choice', 'Sell'); await p.fill('#ask', '20'); await p.fill('#fees', '2'); await p.fill('#post', '3.5'); await p.click('#addbtn');
ok('what would I keep = ask minus fees and postage, labelled estimate', /What would I keep\? £14\.50/.test(await p.textContent('#rows')) && /Your own estimate, not money you have\./.test(await p.textContent('#rows')), await p.textContent('#rows'));
const pc = await p.$$eval('#rows a[data-pc]', as => as.map(a => a.getAttribute('data-pc') + ' ' + a.href + ' ' + a.rel + ' ' + a.target));
ok('3 price-check links, new tab, no referral', pc.length === 3 && pc.every(x => /nofollow/.test(x) && /_blank/.test(x)) && !pc.some(x => /sponsored|ref|invite/.test(x)), pc.join(' | '));
ok('eBay link is sold items with the name encoded', pc.some(x => x.includes('https://www.ebay.co.uk/sch/i.html?_nkw=Red+jumper+%26+co&LH_Sold=1&LH_Complete=1')), pc.join(' | '));
ok('Vinted link has the name', pc.some(x => x.includes('https://www.vinted.co.uk/catalog?search_text=Red+jumper+%26+co')));
ok('Lens link is Google Lens, no name', pc.some(x => x.startsWith('lens https://lens.google.com/')));
ok('price-check wording', /Other people's prices, not a valuation\. Check condition and fees\./.test(await p.textContent('#rows')));
ok('monster shows 0 of 1', await p.isVisible('#monster') && /0 of 1 decided/.test(await p.textContent('#mtext')) && await p.evaluate(() => document.getElementById('b1').classList.contains('on')));
await p.fill('#name', 'Scarf'); await p.selectOption('#choice', 'Keep'); await p.click('#addbtn');
ok('Keep counts as decided: 1 of 2, bar 50%', /1 of 2 decided/.test(await p.textContent('#mtext')) && await p.getAttribute('#mbar', 'aria-valuenow') === '50');
await p.check('#rows .item:has(button[aria-label="Edit Red jumper & co"]) input[data-step="0"]');
const mt = await p.textContent('#monster'); ok('monster text has no money', !/£/.test(mt), mt);
ok('Money Drop box links to the newsletter page and privacy', (await p.getAttribute('#mdlink', 'href')) === '/newsletter.html' && /unsubscribe/i.test(await p.textContent('#mdh + .box')) && await p.$('#mdh + .box a[href="/privacy.html"]') !== null);
// tracking: price-check sends only the site, never the item name
const events = []; await p.evaluate(() => { window.__ev = []; window.mhTrack = (n, d) => window.__ev.push(n + ' ' + JSON.stringify(d || {})); });
await p.evaluate(() => document.querySelectorAll('a[data-pc]').forEach(a => a.addEventListener('click', e => e.preventDefault())));
await p.click('#rows a[data-pc="ebay"]');
const ev = await p.evaluate(() => window.__ev);
ok('price-check event has the site and no item name', ev.length === 1 && ev[0] === 'ac-price-check {"site":"ebay"}', ev.join(' | '));
ok('no horizontal scroll at 360px (phase 2)', await p.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth));
ok('phase 2 text has no forbidden words', !/free money|guaranteed|risk-free|easy money|worth/i.test((await p.textContent('#rows')) + (await p.textContent('#monster'))));
ok('no page errors (phase 2)', p.errs.length === 0, p.errs.join('|'));
console.log(out.join('\n')); await b.close(); process.exit(out.some(l => l.startsWith('FAIL')) ? 1 : 0);
