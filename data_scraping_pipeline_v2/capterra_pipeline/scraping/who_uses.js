/*
 * "Who uses <product>?" chart reader.
 * Runs INSIDE the product page (Playwright `page.evaluate`) and returns plain JSON:
 *   { warnings: [...],
 *     company_size:      { reviews, source, values_percent: {label: n}, ... },
 *     top_job_functions: { reviews, items: [{label, percent}] },
 *     top_industries:    { reviews, items: [{label, percent}] } }
 *
 * Collapsed cards only show a headline, so each card's "+" button is clicked first.
 * Company size bars carry no numbers: their value is measured from the bar height.
 */
(async () => {
  const interactive = !!document.defaultView;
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
  const initialHtml = interactive ? document.documentElement.outerHTML : null;

  /* ---------- locate a card (the page re-renders on expand, so always search fresh) ---------- */
  const findCard = key => {
    const tl = SECTIONS[key].toLowerCase();
    const el = deep(document.body).find(e => e.children.length === 0 && norm(e.textContent).toLowerCase() === tl);
    if (!el) return null;
    const others = Object.entries(SECTIONS).filter(([k]) => k !== key).map(([, v]) => v);
    const hasOther = n => others.some(o => (n.innerText || '').includes(o));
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
    const opened = await openCard(key);
    if (!opened) { result.warnings.push(`'${SECTIONS[key]}' card not found on this page`); continue; }
    const { card, headline, stillCollapsed } = opened;
    const base = reviews(card.innerText);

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

  if (interactive) {
    result.html = initialHtml;
    window.capterraResult = result;
  }
  return result;
})();
