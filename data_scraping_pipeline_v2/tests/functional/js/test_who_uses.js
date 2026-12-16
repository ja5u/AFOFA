// Offline tests for scraping/who_uses.js using jsdom (no browser, no network).
//   cd tests/functional/js && npm install && npm test
const fs = require('fs'), path = require('path'), assert = require('assert');
const { JSDOM } = require('jsdom');
const SCRIPT = fs.readFileSync(path.join(__dirname, '../../../capterra_pipeline/scraping/product_Details_fetch.js'), 'utf8');
const REAL = fs.readFileSync(path.join(__dirname, 'fixtures/who_uses_collapsed.html'), 'utf8');   // real page, collapsed state

const rect = (x, y, w, h) => `data-rect="${x},${y},${w},${h}"`;
const title = t => `<div class="flex justify-between"><span ${rect(12.7, 12.7, 100, 20)}>${t}</span><button aria-expanded="true"><svg class="lucide lucide-minus"></svg></button></div>`;
const based = `<div ${rect(20, 520, 200, 20)}>Based on 663 reviews</div>`;
const GREY = 'rgb(232, 232, 232)', BLUE = 'rgb(75, 175, 255)', DARK = 'rgb(102, 102, 102)';

// Company size bars: geometry copied from the real screenshot (bars 140..410 px = 100%..0%, axis 100/75/50/25)
// layout: 'container' = full-height container + grey top remainder + coloured bottom fill   (the layout that broke v1)
//         'pieces'    = grey top remainder + coloured bottom fill only
//         'track'     = full-height track + fill inside it
function companySize(layout, vals = [72, 14, 14]) {
  const tick = (t, cy) => `<span ${rect(20, cy - 10, 30, 20)}>${t}</span>`;
  const col = (cx, v, label, fill) => {
    const fh = 270 * v / 100, top = 410 - fh;
    const rem = `<div ${rect(cx - 6, 140, 12, 270 - fh)} data-paint="${GREY}"></div>`;
    const fil = `<div ${rect(cx - 6, top, 12, fh)} data-paint="${fill}"></div>`;
    const full = `${rect(cx - 6, 140, 12, 270)} data-paint="${GREY}"`;
    const body = layout === 'container' ? `<div ${full}>${rem}${fil}</div>` : layout === 'pieces' ? rem + fil : `<div ${full}>${fil}</div>`;
    return body + `<span ${rect(cx - 40, 425, 80, 20)}>${label}</span>`;
  };
  return title('Company size') + tick('100%', 140) + tick('75%', 207.5) + tick('50%', 275) + tick('25%', 342.5) +
    col(175, vals[0], 'Small business', BLUE) + col(315, vals[1], 'Midsize businesses', DARK) + col(455, vals[2], 'Enterprise', DARK) + based;
}
function jobFunctions() {
  const row = (c, l, p) => `<div class="flex flex-row items-center gap-2"><div class="w-2 h-2 rounded-full" style="background-color: ${c};"></div><div class="flex flex-row justify-between w-full"><span>${l}</span><span>${p}</span></div></div>`;
  return title('Top job functions') +
    `<div class="flex justify-between"><p>Customer Services &amp; Support</p><div class="badge"><svg class="lucide-trending-up"></svg><span>19%</span></div></div><div class="flex flex-col gap-3">` +
    row('rgb(0,60,110)', 'Customer Services &amp; Support', '19%') + row('rgb(0,111,193)', 'Administrative', '15%') + row('rgb(68,174,255)', 'Engineering', '12%') +
    row('rgb(121,199,255)', 'IT &amp; Software Development', '11%') + row('rgb(185,228,255)', 'Others', '44%') + `</div><div>Based on 663 reviews</div>`;
}

async function run({ layout = 'container', expand = true, vals, sizeHtml, direct = false } = {}) {
  const dom = new JSDOM(`<!doctype html><body><h1>Deel</h1>${REAL}</body>`, { runScripts: 'outside-only', url: 'https://www.capterra.com/p/205015/Deel/' });
  const w = dom.window;
  w.__CAPTERRA_FAST__ = true;
  w.HTMLElement.prototype.getBoundingClientRect = function () { const r = (this.getAttribute('data-rect') || '0,0,0,0').split(',').map(Number); return { left: r[0], top: r[1], width: r[2], height: r[3], right: r[0] + r[2], bottom: r[1] + r[3] }; };
  w.SVGElement.prototype.getBoundingClientRect = w.HTMLElement.prototype.getBoundingClientRect;
  w.getComputedStyle = el => { const p = el.getAttribute && el.getAttribute('data-paint'); return { fill: p || 'none', backgroundColor: p || 'rgba(0, 0, 0, 0)' }; };
  Object.defineProperty(w.HTMLElement.prototype, 'innerText', { get() { const p = []; const walk = n => { if (n.nodeType === 3) { const t = n.textContent.trim(); if (t) p.push(t); } else n.childNodes.forEach(walk); }; walk(this); return p.join('\n'); } });
  w.scrollTo = () => {};
  if (direct) {
    w.productContext = {product_id: '205015', name: 'Deel', url: w.location.href};
    w.document.body.insertAdjacentHTML('beforeend',
      '<section id="key-takeaways"><p>Free trial<br>available</p><p>Includes Free Version</p></section>' +
      '<section id="pricing"><div><div><span class="font-semibold">Plan</span><div><div>' +
      '<span class="font-semibold">$10</span><div>Per Month</div></div></div></div>' +
      '<div><p>It includes:</p><ul><li>Reports</li></ul></div></div></section>' +
      '<section id="features"><p>See all 2 features</p> ' +
      '<div><div><button aria-expanded="true">Time tracking</button></div><div><p>Track project hours accurately.</p></div></div>' +
      '<div><div><button aria-expanded="true">Staff permissions</button></div><div><p>Manage role based access.</p></div></div></section>' +
      '<section id="integrations" data-reported-integrations="2"><div class="flex-wrap gap-3">' +
      '<a href="https://example.test/slack"><span>Slack</span></a>' +
      '<a href="https://example.test/drive"><span>Google Drive</span></a></div></section>' +
      '<section id="support"><h3>Support</h3><ul><li><svg class="lucide-check"></svg>Email support</li>' +
      '<li><svg class="lucide-x"></svg>Phone support</li></ul><h3>Training</h3>' +
      '<ul><li><svg class="lucide-check"></svg>Live online</li></ul></section>' +
      '<div id="pros-cons"><h3>Pros</h3><div>90% positive reviews out of 100</div>' +
      '<p>Easy to configure.</p><div><span class="text-sm font-semibold">Fast setup</span></div>' +
      '<h3>Cons</h3><div>10% negative reviews out of 100</div><p>Reporting takes time.</p>' +
      '<div><span class="text-xs">Slow reports</span></div></div>');
  }
  if (expand) {
    const swap = { 'Company size': () => sizeHtml || companySize(layout, vals), 'Top job functions': jobFunctions };
    w.document.querySelectorAll('button').forEach(b => {
      const card = b.closest('[class*="rounded-xl"]'); if (!card) return;
      const name = card.querySelector('span').textContent.trim();
      if (swap[name] && b.querySelector('svg.lucide-plus')) b.addEventListener('click', () => { card.innerHTML = swap[name](); card.setAttribute('data-rect', '0,0,578.7,560'); });
    });
  }
  return JSON.parse(JSON.stringify(await w.eval(SCRIPT)));   // plain Node objects (jsdom objects live in another realm)
}

const EXPECT_SIZE = { 'Small business': 72, 'Midsize businesses': 14, 'Enterprise': 14 };
const INDUSTRIES = [['Information Technology and Services', 38], ['Computer Software', 22], ['Marketing and Advertising', 14], ['Translation and Localization', 13], ['Other', 13]];
const JOBS = [['Customer Services & Support', 19], ['Administrative', 15], ['Engineering', 12], ['IT & Software Development', 11], ['Others', 44]];
const pairs = s => s.items.map(i => [i.label, i.percent]);

const tests = {
  async 'category injection fetches product records sequentially and reads chart data without navigation'() {
    const dom = new JSDOM('', {url: 'https://example.test/catalog/', runScripts: 'outside-only'});
    const w = dom.window;
    const ids = ['1', '2'];
    const cards = ids.map(product_id => ({product_id, name: 'Demo', url: 'https://example.test/p/' + product_id + '/demo/'}));
    const props = {totalReviews: 10, usedFor: [{name: 'Project Management', slug: 'project-management-software'}],
      integrations: [{name: 'Slack', href: '/integrations/slack'}, {name: 'Google Drive', href: '/integrations/drive'}],
      companySizeData: {reviewCount: 10, data: [
      {name: 'Small business', value: 60}, {name: 'Midsize businesses', value: 25}, {name: 'Enterprise', value: 15}]},
      teamsUsageData: {reviewCount: 10, teams: [{name: 'Admin', value: 100}]},
      topIndustriesData: [{name: 'Architecture', value: 32}, {name: 'Construction', value: 26},
        {name: 'Engineering', value: 17}, {name: 'Design', value: 6}, {name: 'Retail', value: 4}]};
    const chunk = JSON.stringify([1, '8:' + JSON.stringify(props) + '\n']);
    const html = '<section id="key-takeaways"><h2>About Demo</h2><div><p>Details</p></div></section>' +
      '<section id="users">Who uses Demo?</section><script>self.__next_f.push(' + chunk + ')</script>';
    const calls = [];
    w.fetch = async url => { calls.push(url); return {url, ok: true, text: async () => html}; };
    const loop = fs.readFileSync(path.join(__dirname, '../../../capterra_pipeline/scraping/category_products.js'), 'utf8');
    const evaluate = w.eval('args => { const readProduct = (document, productContext, pageData) => (' +
      SCRIPT.trim().replace(/;$/, '') + '); return (' + loop + ')(args); }');
    const result = JSON.parse(JSON.stringify(await evaluate({cards, categoryUrl: w.location.href, pageNumber: 2})));
    assert.strictEqual(result.error, null);
    assert.deepStrictEqual(calls, cards.map(card => card.url));
    assert.deepStrictEqual(result.records.map(r => r.identity.product_id), ids);
    assert.strictEqual(w.location.pathname, '/catalog/');
    const chart = result.records[0].who_uses.top_industries;
    assert.strictEqual(chart.reviews, 10);
    assert.deepStrictEqual(chart.items.map(row => row.percent), [38, 30, 20, 7, 5]);
    assert.strictEqual(chart.items[4].label, 'Other');
    assert.strictEqual(result.records[0].overview.use_cases[0].name, 'Project Management');
    assert.deepStrictEqual(result.records[0].integrations.map(item => item.name), ['Slack', 'Google Drive']);
    dom.window.close();
  },
  async 'category injection with concurrency runs fetches in parallel and keeps partial successes on error'() {
    const dom = new JSDOM('', {url: 'https://example.test/catalog/', runScripts: 'outside-only'});
    const w = dom.window;
    const cards = ['1', '2', '3', '4'].map(product_id => ({
      product_id, name: 'Demo ' + product_id, url: 'https://example.test/p/' + product_id + '/demo/',
    }));
    const html = '<section id="key-takeaways"><h2>About</h2><div><p>Details</p></div></section>';
    let active = 0, maxActive = 0;
    w.fetch = async url => {
      active++;
      maxActive = Math.max(maxActive, active);
      await new Promise(r => setTimeout(r, 20));
      active--;
      if (url.includes('/p/3/')) return {url, ok: false, status: 429, text: async () => ''};
      return {url, ok: true, text: async () => html};
    };
    const loop = fs.readFileSync(path.join(__dirname, '../../../capterra_pipeline/scraping/category_products.js'), 'utf8');
    const evaluate = w.eval('args => { const readProduct = (document, productContext, pageData) => (' +
      SCRIPT.trim().replace(/;$/, '') + '); return (' + loop + ')(args); }');
    const res = JSON.parse(JSON.stringify(await evaluate({cards, categoryUrl: w.location.href, pageNumber: 1, concurrency: 3})));
    assert.ok(maxActive >= 2, `expected concurrent fetches, got maxActive=${maxActive}`);
    assert.strictEqual(res.error.status, 429);
    assert.ok(res.records.some(r => r.identity.product_id === '1'));
    dom.window.close();
  },
  async 'direct JSON reads plan price, trial flags and all three chart sections'() {
    const r = await run({ direct: true });
    assert.deepStrictEqual(r.pricing.plans, [{name: 'Plan', price: {label: '$10', amount: 10,
      currency_symbol: '$', billing_basis: ['Per Month']}, inclusions: ['Reports']}]);
    assert.strictEqual(r.pricing.free_trial, true);
    assert.strictEqual(r.pricing.free_version, true);
    assert.deepStrictEqual(r.who_uses.company_size.values_percent, EXPECT_SIZE);
    assert.deepStrictEqual(pairs(r.who_uses.top_job_functions), JOBS);
    assert.deepStrictEqual(pairs(r.who_uses.top_industries), INDUSTRIES);
    assert.ok(!('html' in r));
  },
  async 'direct JSON preserves named features, integrations, support flags and pros and cons'() {
    const r = await run({ direct: true });
    assert.deepStrictEqual(r.features.catalog_entries, [
      {name: 'Time tracking', points: ['Track project hours accurately.']},
      {name: 'Staff permissions', points: ['Manage role based access.']},
    ]);
    assert.strictEqual(r.features.reported_feature_count, 2);
    assert.strictEqual(r.features.captured_feature_count, 2);
    assert.deepStrictEqual(r.integrations.map(item => item.name), ['Slack', 'Google Drive']);
    assert.deepStrictEqual(r.integration_coverage, {reported: 2, captured: 2, complete: true});
    assert.deepStrictEqual(r.support_and_training.support, [
      {label: 'Email support', available: true}, {label: 'Phone support', available: false},
    ]);
    assert.deepStrictEqual(r.support_and_training.training, [{label: 'Live online', available: true}]);
    assert.deepStrictEqual(r.pros_and_cons.pros, [{heading: 'Pros', percent: 90, review_count: 100,
      summary: 'Easy to configure.', supporting_details: ['Fast setup']}]);
    assert.deepStrictEqual(r.pros_and_cons.cons, [{heading: 'Cons', percent: 10, review_count: 100,
      summary: 'Reporting takes time.', supporting_details: ['Slow reports']}]);
  },
  async 'REGRESSION: grey top remainder + coloured bottom fill (was 72/86/86)'() {
    const r = await run({ layout: 'container' });
    assert.deepStrictEqual(r.company_size.values_percent, EXPECT_SIZE);
    assert.deepStrictEqual(r.warnings, []);
  },
  async 'remainder + fill pieces, no container'() { assert.deepStrictEqual((await run({ layout: 'pieces' })).company_size.values_percent, EXPECT_SIZE); },
  async 'full-height track + fill inside it'() { assert.deepStrictEqual((await run({ layout: 'track' })).company_size.values_percent, EXPECT_SIZE); },
  async 'other values (60/25/15) and a 0% bar'() {
    assert.deepStrictEqual((await run({ vals: [60, 25, 15] })).company_size.values_percent, { 'Small business': 60, 'Midsize businesses': 25, 'Enterprise': 15 });
    assert.deepStrictEqual((await run({ vals: [90, 10, 0] })).company_size.values_percent, { 'Small business': 90, 'Midsize businesses': 10, 'Enterprise': 0 });
  },
  async 'job functions and industries are complete (incl. Others 44, Other 13)'() {
    const r = await run();
    assert.deepStrictEqual(pairs(r.top_job_functions), JOBS);
    assert.deepStrictEqual(pairs(r.top_industries), INDUSTRIES);
    assert.strictEqual(r.top_industries.reviews, 663);
  },
  async 'headline check is recorded'() { assert.deepStrictEqual((await run()).company_size.headline_check, { label: 'Small business', percent: 72 }); },
  async 'values that do not add up to 100 raise a warning (the old 72/86/86 bug)'() {
    const r = await run({ vals: [72, 86, 86] });
    assert.ok(r.warnings.some(w => /add up to 244/.test(w)), JSON.stringify(r.warnings));
  },
  async 'cards that cannot expand give warnings, never wrong numbers'() {
    const r = await run({ expand: false });
    assert.deepStrictEqual(r.company_size.values_percent, {});
    assert.ok(r.warnings.length >= 2);
    assert.deepStrictEqual(pairs(r.top_industries), INDUSTRIES);       // this one is open by default
  },
};
(async () => {
  let failed = 0;
  for (const [name, fn] of Object.entries(tests)) {
    try { await fn(); console.log('  ok   ', name); } catch (e) { failed++; console.log('  FAIL ', name, '\n        ', e.message.split('\n').slice(0, 6).join('\n         ')); }
  }
  console.log(failed ? `\n${failed} FAILED` : '\nall passed'); process.exit(failed ? 1 : 0);
})();
