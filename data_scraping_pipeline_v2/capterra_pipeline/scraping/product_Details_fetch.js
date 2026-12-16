/*
 * Product page HTML + "Who uses <product>?" chart reader.
 * Runs INSIDE the product page (Playwright `page.evaluate`) and returns plain JSON:
 *   { html, warnings: [...],
 *     company_size:      { reviews, source, values_percent: {label: n}, ... },
 *     top_job_functions: { reviews, items: [{label, percent}] },
 *     top_industries:    { reviews, items: [{label, percent}] } }
 *
 * Collapsed cards only show a headline, so each card's "+" button is clicked first.
 * Company size bars carry no numbers: their value is measured from the bar height.
 */
(async () => {
  const interactive = !!document.defaultView;
  // The sample runner supplies this argument only for direct JSON extraction.
  const direct = typeof productContext !== 'undefined';
  const staticData = typeof pageData === 'undefined' ? null : pageData;
  const SECTIONS = {
    company_size: 'Company size',
    top_job_functions: 'Top job functions',
    top_industries: 'Top industries',
  };
  const COMPANY = [['Small business', /small/i], ['Midsize businesses', /mid/i], ['Enterprise', /enterprise/i]];
  const sleep = ms => new Promise(r => setTimeout(r, window.__CAPTERRA_FAST__ ? 1 : ms));
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const PCT = /^\d+(?:\.\d+)?%$/;
  const PCT_G = /\d+(?:\.\d+)?%/g;
  const SUM_TOLERANCE = 3;

  const deep = root => {
    const res = [];
    const walk = n => { for (const c of (n.children || [])) { res.push(c); walk(c); if (c.shadowRoot) walk(c.shadowRoot); } };
    walk(root); if (root.shadowRoot) walk(root.shadowRoot);
    return res;
  };
  const up = n => n.parentElement || (n.getRootNode && n.getRootNode().host) || null;
  const reviews = t => { const m = /Based on ([\d,]+) reviews/i.exec(t || ''); return m ? +m[1].replace(/,/g, '') : null; };
  const r1 = x => Math.round(x * 10) / 10;

  // let lazy sections render
  if (interactive) {
    try { for (let i = 1; i <= 20; i++) { window.scrollTo(0, document.body.scrollHeight * i / 20); await sleep(150); } } catch (e) {}
  }
  const all = (root, selector) => Array.from(root?.querySelectorAll(selector) || []);
  const text = node => norm(node?.textContent);
  const useCaseLinks = [];
  if (direct && interactive) {
    for (const button of all(document, '#key-takeaways button, #pros-cons button, section#pricing button')) {
      if (/^(read more|show more|expand to view all)$/i.test(text(button))) button.click();
    }
    // The use-case list can open separately from the integrations sheet.
    const useToggle = document.querySelector('#key-takeaways button[aria-label="See all use cases"]');
    if (useToggle) {
      useToggle.click();
      for (let i = 0; i < 20; i++) {
        const dialog = all(document, '[role="dialog"][data-state="open"]').find(el =>
          all(el, 'a[href*="-software/"]').length);
        if (dialog) {
          useCaseLinks.push(...all(dialog, 'a[href*="-software/"]'));
          all(dialog, 'button').find(b => /^close$/i.test(text(b) || b.getAttribute('aria-label')))?.click();
          break;
        }
        await sleep(50);
      }
    }
  }
  const integrationSection = () => document.querySelector('section#integrations');
  const toggle = Array.from(integrationSection()?.querySelectorAll('button') || [])
    .find(button => /^See all [\d,]+ integrations$/i.test(norm(button.textContent)));
  let integrationDialog;
  let extraNames = [];
  if (interactive && toggle) {
    const expected = Number(toggle.textContent.match(/[\d,]+/)[0].replace(/,/g, ''));
    toggle.click();
    for (let i = 0; i < 40; i++) {
      const grid = integrationSection()?.querySelector('.flex-wrap.gap-3');
      integrationDialog = Array.from(document.querySelectorAll('[role="dialog"][data-state="open"]'))
        .find(dialog => dialog.querySelector('input[aria-label="Search integrations"]'));
      if (integrationDialog) {
        extraNames = Array.from(integrationDialog.querySelectorAll('li'), row => norm(row.textContent)).filter(Boolean);
        if (new Set(extraNames).size >= expected) break;
      }
      if (grid && grid.children.length >= expected) break;
      await sleep(100);
    }
    integrationSection()?.setAttribute('data-reported-integrations', String(expected));
  }
  let initialHtml = null;
  if (interactive && !direct) {
    const snapshot = document.documentElement.cloneNode(true);
    if (integrationDialog) {
      const grid = snapshot.querySelector('section#integrations .flex-wrap.gap-3');
      if (grid) {
        const names = new Set(Array.from(grid.children, card => norm(card.textContent)));
        for (const name of extraNames) {
          if (names.has(name)) continue;
          names.add(name);
          const card = document.createElement('div');
          const label = document.createElement('span');
          label.textContent = name;
          card.append(label);
          grid.append(card);
        }
      }
      snapshot.querySelector('input[aria-label="Search integrations"]')?.closest('[role="dialog"]')?.remove();
      Array.from(integrationDialog.querySelectorAll('button')).find(b => norm(b.textContent) === 'Close')?.click();
    }
    initialHtml = snapshot.outerHTML;
  }
  if (direct && integrationDialog) {
    all(integrationDialog, 'button').find(b => text(b) === 'Close')?.click();
  }

  /* ---------- locate a card (the page re-renders on expand, so always search fresh) ---------- */
  const findCard = key => {
    const tl = SECTIONS[key].toLowerCase();
    const el = deep(document.body).find(e => e.children.length === 0 && norm(e.textContent).toLowerCase() === tl);
    if (!el) return null;
    const others = Object.entries(SECTIONS).filter(([k]) => k !== key).map(([, v]) => v);
    const hasOther = n => others.some(o => (n.innerText || n.textContent || '').includes(o));
    let card = el;
    while (up(card) && up(card) !== document.body && !hasOther(up(card))) card = up(card);
    return card;
  };

  const collapsedBtn = card => card.querySelector('button[aria-expanded="false"]') ||
    [...card.querySelectorAll('button')].find(b => b.querySelector('svg.lucide-plus, svg[class*="plus"]'));

  // "label ... NN%" rows (pie / donut legends, headline badge)
  const legendRows = card => {
    const seen = new Set(), items = [];
    deep(card).forEach(e => {
      const t = norm(e.textContent);
      if (e.children.length || !PCT.test(t)) return;
      let p = up(e), label = null;
      while (p && p !== card) {
        const txt = norm(p.innerText);
        if ((txt.match(PCT_G) || []).length > 1) break;
        const rest = norm(txt.replace(t, ''));
        if (rest) { label = rest; break; }
        p = up(p);
      }
      if (!label || /^based on/i.test(label)) return;
      const k = label.toLowerCase() + '|' + t;
      if (seen.has(k)) return;               // heading badge repeats the first legend row
      seen.add(k);
      items.push({ label, percent: parseFloat(t) });
    });
    return items;
  };

  async function openCard(key) {
    let card = findCard(key);
    if (!card) return null;
    const headline = legendRows(card);       // while collapsed this is just the headline
    const btn = collapsedBtn(card);
    if (interactive && btn) {
      btn.click();
      for (let i = 0; i < 16; i++) {          // wait up to ~4 s for it to open
        await sleep(250);
        card = findCard(key) || card;
        if (!collapsedBtn(card)) break;
      }
      await sleep(1200);                      // let bar / chart animations finish
      card = findCard(key) || card;
    }
    if (interactive && card.scrollIntoView) card.scrollIntoView({ block: 'center' });
    return { card, stillCollapsed: !!collapsedBtn(card), headline: btn ? headline : [] };
  }

  /* ---------- company size ---------- */
  const companyFromAttrs = card => {
    const out = {};
    deep(card).forEach(e => {
      for (const a of e.attributes) {
        if (!(a.name === 'aria-label' || a.name === 'title' || a.name.startsWith('data-')) || !/%/.test(a.value)) continue;
        for (const [name, re] of COMPANY) {
          const m = new RegExp(re.source + '[^%\\d]*?(\\d+(?:\\.\\d+)?)\\s*%', 'i').exec(a.value);
          if (m && !(name in out)) out[name] = parseFloat(m[1]);
        }
      }
    });
    return Object.keys(out).length === 3 ? out : {};
  };

  /*
   * Bars carry no numbers. Each bar column is made of stacked painted pieces:
   *   - a grey "remaining" piece anchored to the TOP, and
   *   - the coloured fill anchored to the BOTTOM (that is the value),
   * optionally inside a full-height container. The fill is therefore the piece resting on the
   * bottom edge - never "the tallest piece" (that picked the 86% grey remainder for 14% bars).
   * Value = fill height x (% per pixel from the 25/50/75/100% axis labels), else fill / full height.
   */
  const companyFromBars = card => {
    const colorOf = e => { const cs = getComputedStyle(e); const c = e instanceof SVGElement ? cs.fill : cs.backgroundColor;
      return (!c || c === 'none' || c === 'transparent' || /rgba\([^)]*,\s*0\)$/.test(c)) ? null : c; };
    const els = deep(card).map(e => ({ e, r: e.getBoundingClientRect() }))
      .filter(o => o.r.width >= 3 && o.r.width <= 60 && o.r.height >= 1 && !norm(o.e.textContent) && colorOf(o.e));
    const cx = o => o.r.left + o.r.width / 2;
    const groups = [];
    els.forEach(o => { const g = groups.find(g => Math.abs(g.x - cx(o)) < 6); g ? g.els.push(o) : groups.push({ x: cx(o), els: [o] }); });
    const cols = groups.map(g => {
      const top = Math.min(...g.els.map(o => o.r.top)), bottom = Math.max(...g.els.map(o => o.r.bottom));
      return { x: g.x, top, bottom, H: bottom - top, els: g.els };
    }).filter(c => c.H >= 100).sort((a, b) => a.x - b.x);
    if (cols.length !== COMPANY.length) return { values: {}, method: null, found: cols.length };

    cols.forEach(c => {
      const onBottom = c.els.filter(o => o.r.height < c.H * 0.98 && Math.abs(o.r.bottom - c.bottom) <= 2);
      c.fillH = onBottom.reduce((m, o) => Math.max(m, o.r.height), 0);      // none on the bottom edge = 0%
    });

    const minLeft = Math.min(...els.map(o => o.r.left));
    const ticks = deep(card).filter(e => e.children.length === 0 && PCT.test(norm(e.textContent)))
      .map(e => ({ v: parseFloat(norm(e.textContent)), r: e.getBoundingClientRect() })).filter(t => t.r.right <= minLeft + 2)
      .map(t => ({ v: t.v, y: t.r.top + t.r.height / 2 })).sort((a, b) => a.y - b.y);
    let perPx = null;
    if (ticks.length >= 2 && ticks[ticks.length - 1].y !== ticks[0].y)
      perPx = Math.abs((ticks[ticks.length - 1].v - ticks[0].v) / (ticks[ticks.length - 1].y - ticks[0].y));

    const values = Object.fromEntries(COMPANY.map(([n], i) =>
      [n, r1(perPx != null ? cols[i].fillH * perPx : cols[i].fillH / cols[i].H * 100)]));
    return { values, method: perPx != null ? 'bar height vs axis ticks' : 'bar height vs full bar height' };
  };

  /* ---------- run ---------- */
  const result = { warnings: [] };

  for (const key of Object.keys(SECTIONS)) {
    if (staticData && key === 'top_industries' && staticData.topIndustriesData?.length) {
      // The displayed pie groups entries after the fourth into Other and shows
      // whole percentages of the displayed series (largest-remainder rounding).
      const rows = staticData.topIndustriesData;
      if (rows.every(row => row.name && Number.isFinite(row.value) && row.value >= 0)) {
        const groups = rows.slice(0, 4).map(row => ({label: row.name, value: row.value}));
        if (rows.length > 4) groups.push({label: 'Other', value: rows.slice(4).reduce((n,r) => n + r.value, 0)});
        const sum = groups.reduce((n,r) => n + r.value, 0);
        if (sum > 0) {
          const items = groups.map(row => ({label: row.label, percent: Math.floor(row.value * 100 / sum)}));
          const remaining = 100 - items.reduce((n,r) => n + r.percent, 0);
          const order = groups.map((row,i) => ({i, fraction: row.value * 100 / sum - items[i].percent}))
            .sort((a,b) => b.fraction - a.fraction);
          for (const {i} of order.slice(0, remaining)) items[i].percent++;
          result[key] = {reviews: staticData.industryReviews ?? null, items};
          continue;
        }
      }
    }
    if (staticData && key === 'company_size' && Array.isArray(staticData.companySizeData?.data)) {
      const series = staticData.companySizeData;
      const rows = series.data.filter(row => row.name && Number.isFinite(row.value) && row.value >= 0 && row.value <= 100);
      if (rows.length === 3) {
        result[key] = {reviews: series.reviewCount, values_percent: Object.fromEntries(rows.map(row => [row.name, row.value]))};
        continue;
      }
    }
    if (staticData && key === 'top_job_functions' && Array.isArray(staticData.teamsUsageData?.teams)) {
      const series = staticData.teamsUsageData;
      result[key] = {reviews: series.reviewCount, items: series.teams
        .filter(row => row.name && Number.isFinite(row.value)).map(row => ({label: row.name, percent: row.value}))};
      continue;
    }
    const opened = await openCard(key);
    if (!opened) { result.warnings.push(`'${SECTIONS[key]}' card not found on this page`); continue; }
    const { card, headline, stillCollapsed } = opened;
    const base = reviews(card.innerText || card.textContent);

    if (key === 'company_size') {
      let values = companyFromAttrs(card), source = 'chart attributes (exact)', measured = null;
      if (!Object.keys(values).length && interactive) {
        const b = companyFromBars(card);
        measured = b.values;
        values = Object.fromEntries(Object.entries(b.values).map(([k, v]) => [k, Math.round(v)]));
        source = b.method;
        if (!Object.keys(values).length && !stillCollapsed)
          result.warnings.push(`Company size: found ${b.found} bar columns, expected 3`);
      }
      if (!interactive && !Object.keys(values).length)
        result.warnings.push('Company size percentages are unavailable in the fetched HTML');
      if (!Object.keys(values).length) { source = null; if (stillCollapsed) result.warnings.push('Company size card did not expand, so no bars to measure'); }
      const sum = Object.values(values).reduce((s, v) => s + v, 0);
      if (Object.keys(values).length === 3 && Math.abs(sum - 100) > SUM_TOLERANCE)
        result.warnings.push(`Company size values add up to ${sum}%, expected about 100%`);
      const h = headline.find(x => /small/i.test(x.label));            // headline shown while collapsed = exact value
      if (h && values['Small business'] != null && Math.abs(values['Small business'] - h.percent) > 2)
        result.warnings.push(`Company size: measured Small business ${values['Small business']}% but headline says ${h.percent}%`);
      result[key] = { reviews: base, source, values_percent: values, ...(measured ? { values_percent_measured: measured } : {}),
                      ...(h ? { headline_check: h } : {}) };
    } else {
      let items = legendRows(card);
      if (!interactive && stillCollapsed && items.length === 1 && items[0].percent !== 100) {
        result.warnings.push(SECTIONS[key] + ': only a collapsed headline was present in the fetched HTML');
        items = [];
      }
      if (!items.length) result.warnings.push(`No rows parsed for '${SECTIONS[key]}'`);
      else if (items.length === 1 && (stillCollapsed || headline.length)) result.warnings.push(
        `'${SECTIONS[key]}': only the headline was found - the card did not expand`);
      const sum = items.reduce((s, i) => s + i.percent, 0);
      if (sum > 100 + SUM_TOLERANCE) result.warnings.push(`'${SECTIONS[key]}' values add up to ${sum}%`);
      result[key] = { reviews: base, items };
    }
  }

  async function extractProduct(charts) {
    const section = id => document.querySelector('section#' + id);
    const points = value => (value || '').trim().split(/(?<=[.!?])\s+(?=[A-Z])|[\r\n]+/)
      .map(line => norm(line).replace(/^[-•]\s+/, '')).filter(Boolean);
    const links = anchors => {
      const items = new Map();
      for (const anchor of anchors) {
        const name = text(anchor);
        if (name && !items.has(anchor.href)) items.set(anchor.href, {name, url: anchor.href});
      }
      return [...items.values()];
    };
    const price = (label, basis) => {
      const data = {label};
      const match = /^(?:(up to|from|starting at)\s+)?([$€£])([\d,]+(?:\.\d+)?)(.*)$/i.exec(label);
      if (match) {
        data.amount = Number(match[3].replace(/,/g, ''));
        data.currency_symbol = match[2];
        if (match[1]) data.qualifier = match[1].toLowerCase();
        const unit = match[4].replace(/^[ .\/]+|[ .\/]+$/g, '');
        if (unit) data.unit = unit;
      }
      if (basis) data.billing_basis = basis.split(',').map(norm).filter(Boolean);
      return data;
    };
    const startingPrice = root => {
      const heading = all(root, 'p').find(p => /^starting price$/i.test(text(p)));
      const group = heading?.nextElementSibling;
      if (!group) return null;
      const first = group.firstElementChild;
      return price(text(first || group), text(first?.nextElementSibling || group.nextElementSibling));
    };

    const overview = section('key-takeaways');
    const [about, uses] = all(overview, 'h2');
    const whatIs = all(about?.nextElementSibling, 'p').flatMap(p => points(p.textContent));
    const useCases = links([...all(uses?.parentElement, 'a[href*="-software/"]'), ...useCaseLinks]);
    for (const item of staticData?.usedFor || []) {
      if (!item.name || !item.slug) continue;
      const url = new URL('/' + item.slug + '/', productContext.url).href;
      if (!useCases.some(link => link.url === url)) useCases.push({name: item.name, url});
    }
    const priceSection = section('pricing');
    const pricing = {plans: [], links: links(all(priceSection, 'a[href]'))};
    const starting = startingPrice(overview);
    if (starting) pricing.starting_price = starting;
    else if (/contact vendor for pricing/i.test(text(overview))) pricing.starting_price = price('Contact vendor for pricing');
    for (const [field, label] of [['free_trial', 'free trial'], ['free_version', 'free version']]) {
      const match = new RegExp(label + '\\s*(not available|not included|available|included)', 'i').exec(text(overview));
      if (match) pricing[field] = !/^not/i.test(match[1]);
      else if (new RegExp('includes\\s*' + label, 'i').test(text(overview))) pricing[field] = true;
    }
    for (const list of all(priceSection, 'ul')) {
      if (!/^it includes/i.test(text(list.previousElementSibling))) continue;
      const header = list.parentElement.parentElement.firstElementChild;
      const name = text(header?.firstElementChild);
      const amount = header?.children[1]?.querySelector('span.font-semibold') || header?.children[1]?.firstElementChild?.firstElementChild;
      if (name && amount) pricing.plans.push({name, price: price(text(amount), text(amount.nextElementSibling)),
        inclusions: all(list, 'li').map(text)});
    }

    const featureSection = section('features');
    let features = null;
    if (featureSection) {
      const opinion = /\breviewers\b|\b(?:users|customers) (?:think|say|report|find|like|love|mention|appreciate|note|wish|highlight)|^(?:a few|some) (?:mention|wish|report)/i;
      const factual = value => points(value).filter(point => !opinion.test(point));
      features = {summary_points: all(featureSection, 'section.bg-primary-10 p').filter(p => !/^Based on /i.test(text(p)))
        .flatMap(p => factual(p.textContent)), catalog_entries: []};
      const count = /(?:see all\s+)?([\d,]+) features\b/i.exec(text(featureSection));
      if (count) features.reported_feature_count = Number(count[1].replace(/,/g, ''));
      const entries = new Map();
      const addFeature = (name, description) => {
        if (!name) return;
        const key = name.toLowerCase();
        const entry = entries.get(key) || {name, points: []};
        entry.points = [...new Set([...entry.points, ...factual(description)])];
        entries.set(key, entry);
      };
      const featureButtons = () => all(featureSection, 'button[aria-expanded]');
      if (interactive && featureButtons().length < features.reported_feature_count) {
        all(featureSection, 'button').find(b => /^see all [\d,]+ features/i.test(text(b)))?.click();
        for (let i = 0; i < 30 && featureButtons().length < features.reported_feature_count; i++) await sleep(100);
      }
      for (const button of featureButtons()) {
        const name = text(button);
        const detail = () => button.parentElement?.nextElementSibling;
        if (interactive && !text(detail()) && button.getAttribute('aria-expanded') === 'false') {
          button.click();
          for (let i = 0; i < 10 && !text(detail()); i++) await sleep(50);
        }
        addFeature(name, text(detail()));
      }
      for (const label of all(featureSection, '[aria-label="Feature Label"]')) {
        const description = label.closest('.py-6')?.querySelector(':scope > p');
        if (description) addFeature(text(label.firstElementChild), text(description));
      }
      features.catalog_entries = [...entries.values()];
      // The advertised total counts source rows. catalog_entries merges repeated
      // feature names, so it can legitimately be smaller than the source count.
      features.captured_feature_count = featureButtons().length ||
        all(featureSection, '[aria-label="Feature Label"]').length;
    }

    const integrations = new Map();
    const grid = integrationSection()?.querySelector('.flex-wrap.gap-3');
    for (const card of grid?.children || []) {
      const name = text(card.querySelector('span'));
      const anchor = card.matches('a[href]') ? card : card.querySelector('a[href]');
      if (name) integrations.set(name.toLowerCase(), anchor ? {name, url: anchor.href} : {name});
    }
    for (const name of extraNames) {
      if (!integrations.has(name.toLowerCase())) integrations.set(name.toLowerCase(), {name});
    }
    for (const item of staticData?.integrations || []) {
      if (!item.name) continue;
      const name = norm(item.name);
      const entry = {name};
      if (item.href) entry.url = new URL(item.href, productContext.url).href;
      if (name && !integrations.has(name.toLowerCase())) integrations.set(name.toLowerCase(), entry);
    }
    const support = {};
    for (const list of all(section('support'), 'ul')) {
      const key = text(list.previousElementSibling).toLowerCase().replace(/\s+/g, '_');
      if (!['support','training','deployment','typical_users'].includes(key)) continue;
      support[key] = all(list, 'li').map(row => {
        const yes = !!row.querySelector('svg.lucide-check'), no = !!row.querySelector('svg.lucide-x');
        return {label: text(row), available: yes === no ? null : yes};
      });
    }

    const alternatives = [];
    for (const card of all(section('alternatives'), '.grid > div')) {
      const link = links(all(card, 'a[href*="/p/"]')).find(item => /\/p\/\d+\/[^/]+\/?$/.test(item.url));
      if (!link) continue;
      const options = all(card, 'p').find(p => text(p) === 'Pricing Options');
      alternatives.push({...link, starting_price: startingPrice(card),
        listed_pricing_options: all(options?.nextElementSibling, 'span').map(text).filter(Boolean)});
    }

    const who = {};
    for (const key of Object.keys(SECTIONS)) {
      const data = charts[key];
      if (!data) continue;
      if (key === 'company_size') {
        const values = Object.values(data.values_percent || {});
        if (!values.length || Math.abs(values.reduce((a,b) => a+b, 0) - 100) > SUM_TOLERANCE) continue;
        who[key] = {reviews: data.reviews, values_percent: data.values_percent};
        if (data.source?.includes('bar height')) who[key].note = "Measured from the chart's bar heights (the chart shows no numbers); accurate to about 1 point.";
      } else if (data.items?.length && data.items.reduce((sum,item) => sum+item.percent, 0) <= 100 + SUM_TOLERANCE) {
        who[key] = {reviews: data.reviews, items: data.items};
      }
    }
    const intro = all(section('users'), 'p,span,div').find(el => !el.children.length && /^Based on Capterra reviews/i.test(text(el)));
    if (intro && Object.keys(who).length) who.intro = text(intro);
    const {product_id, name, url, source_category_page, listing_page} = productContext;
    const record = {identity: {product_id, name, url}, overview: {what_is: whatIs, use_cases: useCases},
      pricing, features, who_uses: Object.keys(who).length ? who : null, integrations: [...integrations.values()],
      support_and_training: support, alternatives, source: {source_category_page, listing_page, scraped_at: new Date().toISOString()}};
    if (charts.warnings.length) record.source.chart_warnings = [...new Set(charts.warnings)].join('; ');
    const reported = integrationSection()?.getAttribute('data-reported-integrations') ||
      text(toggle).match(/see all ([\d,]+) integrations/i)?.[1].replace(/,/g, '');
    if (reported) record.integration_coverage = {reported: Number(reported), captured: integrations.size, complete: integrations.size >= Number(reported)};

    const feedback = document.querySelector('div#pros-cons');
    if (feedback) {
      const groups = {pros: [], cons: []};
      for (const summary of all(feedback, 'p')) {
        const metric = summary.previousElementSibling;
        const match = /([\d.]+)%\s*(positive|negative) reviews out of\s*([\d,]+)/i.exec(text(metric));
        if (!match) continue;
        const item = {heading: text(metric.previousElementSibling), percent: Number(match[1]),
          review_count: Number(match[3].replace(/,/g, '')), summary: text(summary)};
        const details = all(summary.nextElementSibling, '.text-sm.font-semibold,.text-xs,p').map(text).filter(Boolean);
        if (details.length) item.supporting_details = details;
        groups[match[2].toLowerCase() === 'positive' ? 'pros' : 'cons'].push(item);
      }
      record.pros_and_cons = groups;
    }
    return record;
  }

  if (direct) return await extractProduct(result);
  if (interactive) {
    result.html = initialHtml;
    window.capterraResult = result;
  }
  return result;
})();
