// Checks /after-christmas/: date switches, tracker (add/edit/delete/totals), Tide only when ticked, share text, delete my list.
// Needs a local server on :8765: PLAYWRIGHT=/path/index.mjs CHROMIUM=/path/chromium node tests/browser_after_christmas.mjs
const {chromium} = await import(process.env.PLAYWRIGHT || 'playwright');
const b = await chromium.launch(process.env.CHROMIUM ? {executablePath: process.env.CHROMIUM} : {});
const out = []; const ok = (n, c, x = '') => out.push((c ? 'PASS ' : 'FAIL ') + n + (x ? ' — ' + x : ''));
const PAGE = 'http://localhost:8765/after-christmas/';
async function open(q = '') {
  const ctx = await b.newContext({viewport: {width: 420, height: 900}, permissions: ['clipboard-read', 'clipboard-write']});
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
ok('4 rows', (await p.$$('#rows tr')).length === 4);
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
ok('list survives reload', (await p.$$('#rows tr')).length === 4 && await p.inputValue('#yearly') === '120');
// edit
await p.click('button[aria-label="Edit Jumper"]'); await p.check('#sold'); await p.fill('#final', '10'); await p.click('#addbtn');
ok('edit moves item to sold', await p.textContent('#t_sold') === '£25.00' && await p.textContent('#t_listed') === '£0.00');
ok('edit did not add a row', (await p.$$('#rows tr')).length === 4);
// single delete
await p.click('button[aria-label="Delete Scarf"]');
ok('row delete', (await p.$$('#rows tr')).length === 3);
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
await p.click('#del'); ok('first tap only arms', (await p.$$('#rows tr')).length === 3 && /Tap again/.test(await p.textContent('#del')));
await p.click('#del');
ok('second tap deletes everything', (await p.$$('#rows tr')).length === 0 && await p.evaluate(() => localStorage.getItem('mh_ac_v1')) === null && /Nothing here yet/.test(await p.textContent('#empty')));
ok('no page errors', p.errs.length === 0, p.errs.join('|'));
// nothing sent: no non-local requests were made by the page
const reqs = []; const ctx2 = await b.newContext(); const p2 = await ctx2.newPage();
p2.on('request', r => { if (!r.url().includes('localhost') && !/umami\.is/.test(r.url())) reqs.push(r.url()); });
await p2.route(u => !new URL(u.toString()).hostname.includes('localhost'), r => r.abort());
await p2.goto(PAGE); await p2.fill('#name', 'Secret thing'); await p2.click('#addbtn'); await p2.waitForTimeout(300);
ok('item data sends nothing off the device', reqs.length === 0, reqs.join(' '));
console.log(out.join('\n')); await b.close(); process.exit(out.some(l => l.startsWith('FAIL')) ? 1 : 0);
