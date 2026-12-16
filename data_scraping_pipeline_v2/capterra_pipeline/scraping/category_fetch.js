async ({url, charts}) => {
  const response = await fetch(url, {mode: 'same-origin', signal: AbortSignal.timeout(60000)});
  const html = await response.text();
  let who = null;
  if (response.ok && charts) {
    try {
      const product = new DOMParser().parseFromString(html, 'text/html');
      who = await readCharts(product);
    } catch (error) {
      who = {warnings: ['Chart extraction failed: ' + error.message]};
    }
  }
  return [response.status, html, who];
}
