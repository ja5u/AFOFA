limit => {
  const cards = [];
  const seen = new Set();
  const productPath = /^\/p\/(\d+)\/([^/]+)/;
  function product(link) {
    const url = new URL(link.href, location.href);
    return url.origin === location.origin && url.pathname.match(productPath);
  }
  for (const link of document.querySelectorAll('a[href*="/p/"]')) {
    const match = product(link);
    if (!match || seen.has(match[1])) continue;
    seen.add(match[1]);
    let card = link;
    while (card.parentElement && !card.parentElement.matches('main, body, html')) {
      const links = card.parentElement.querySelectorAll('a[href*="/p/"]');
      if (Array.from(links).some(a => {
        const other = product(a);
        return other && other[1] !== match[1];
      })) break;
      card = card.parentElement;
    }
    cards.push(card.outerHTML);
    if (cards.length >= limit) break;
  }
  return cards;
}
