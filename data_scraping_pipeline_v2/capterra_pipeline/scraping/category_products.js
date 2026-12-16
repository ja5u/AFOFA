async ({cards, categoryUrl, pageNumber, delayMs, concurrency = 1}) => {
  const slots = new Array(cards.length);
  let firstError = null;
  let nextIndex = 0;

  function componentData(doc) {
    // Next.js sends JSON chunks split across script elements. Decode as data only.
    const chunks = [];
    for (const script of doc.scripts) {
      const match = /^\s*self\.__next_f\.push\(([\s\S]*)\);?\s*$/.exec(script.textContent);
      if (!match) continue;
      try {
        const [type, value] = JSON.parse(match[1]);
        if (type === 1 && typeof value === 'string') chunks.push(value);
      } catch {}
    }
    const out = {};
    for (const line of chunks.join('').split('\n')) {
      const row = /^[a-f\d]+:(\[.*|\{.*)$/i.exec(line);
      if (!row) continue;
      try {
        JSON.parse(row[1], (key, value) => {
          if (['usedFor','integrations'].includes(key) && Array.isArray(value) && value.some(x => x?.name)) out[key] = value;
          if (key === 'teamsUsageData' && Array.isArray(value?.teams)) out[key] = value;
          if (key === 'companySizeData' && Array.isArray(value?.data)) out[key] = value;
          if (key === 'topIndustriesData' && Array.isArray(value)) out[key] = value;
          if (value && Array.isArray(value.topIndustriesData)) out.industryReviews = value.totalReviews;
          return value;
        });
      } catch {}
    }
    return out;
  }

  async function fetchOne(card) {
    try {
      const response = await fetch(card.url, {mode: 'same-origin', signal: AbortSignal.timeout(60000)});
      if (!response.ok) return {error: {url: card.url, message: 'HTTP ' + response.status, status: response.status}};
      if (!new URL(response.url).pathname.startsWith('/p/' + card.product_id + '/')) {
        return {error: {url: card.url, message: 'Unexpected product redirect', status: 0}};
      }
      const html = await response.text();
      const doc = new DOMParser().parseFromString(html, 'text/html');
      if (/access denied|just a moment|attention required/i.test(doc.title)) {
        return {error: {url: card.url, message: doc.title, status: 403}};
      }
      if (!doc.querySelector('section#key-takeaways, section#features')) {
        return {error: {url: card.url, message: 'Product sections missing', status: 0}};
      }
      const base = doc.createElement('base');
      base.href = response.url;
      doc.head.prepend(base);
      const context = {...card, source_category_page: categoryUrl, listing_page: pageNumber};
      const data = componentData(doc);
      const record = await readProduct(doc, context, data);
      const count = record.features?.reported_feature_count;
      const captured = record.features?.captured_feature_count ?? record.features?.catalog_entries.length ?? 0;
      if (count && captured < count) {
        return {error: {url: card.url,
          message: `Incomplete feature catalog: captured ${captured} of ${count} source entries (${record.features.catalog_entries.length} unique names)`,
          status: 0}};
      }
      if (record.integration_coverage?.complete === false) {
        return {error: {url: card.url, message: 'Incomplete integrations', status: 0}};
      }
      const advertised = {company_size: data.companySizeData?.data?.length,
        top_job_functions: data.teamsUsageData?.teams?.length, top_industries: data.topIndustriesData?.length};
      if (doc.querySelector('section#users') && !Object.values(advertised).some(Boolean) && !record.who_uses) {
        return {error: {url: card.url, message: 'Audience section present without readable chart data', status: 0}};
      }
      for (const [title,key] of [['Company size','company_size'],['Top job functions','top_job_functions'],['Top industries','top_industries']]) {
        if ((advertised[key] || doc.querySelector('section#users')?.textContent.includes(title)) && !record.who_uses?.[key]) {
          return {error: {url: card.url, message: 'Incomplete chart: ' + title, status: 0}};
        }
      }
      return {record};
    } catch (error) {
      return {error: {url: card.url, message: String(error), status: 0}};
    }
  }

  async function worker() {
    while (!firstError && nextIndex < cards.length) {
      const idx = nextIndex++;
      const res = await fetchOne(cards[idx]);
      if (res.error) {
        if (!firstError) firstError = res.error;
        break;
      }
      slots[idx] = res.record;
      if (delayMs && !firstError && nextIndex < cards.length) {
        await new Promise(resolve => setTimeout(resolve, delayMs));
      }
    }
  }

  const workers = Math.max(1, Math.min(Number(concurrency) || 1, cards.length || 1));
  await Promise.all(Array.from({length: workers}, () => worker()));
  const records = slots.filter(Boolean);
  if (firstError) return {records, error: firstError};

  const has_next = [...document.querySelectorAll('a[rel~="next"], a[aria-label], button[aria-label]')]
    .some(el => (el.rel === 'next' || /^(?:go to )?next(?: page)?$/i.test(el.getAttribute('aria-label') || ''))
      && !el.matches(':disabled,[aria-disabled="true"]'));
  return {records, error: null, has_next};
}
