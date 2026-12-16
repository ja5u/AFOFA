import type { GraphEdge } from "../../../shared/api/assistant";
import type { ProductRecord } from "../../../shared/types/product";

type Link = {
  source: string; target: string; i: number; j: number;
  score: number; strong: boolean; shared: string[]; alternative: boolean;
};

// A sparse maximum spanning forest keeps the strongest available bridges.
// A missing relationship is never inferred from screen position.
export type NodeBounds = { half: number; above: number; below: number };

export function clusterLayout(products: ProductRecord[], edges: GraphEdge[], aspect = 1.8, bounds: NodeBounds[] = []) {
  const ids = products.map(p => p.identity.product_id);
  const titles = products.map(p => p.identity.name.trim().toLowerCase());
  const alternatives = products.map(p => new Set((p.alternatives ?? []).map(alt => {
    const id = alt.product_id || alt.url?.match(/\/p\/(\d+)(?:\/|$)/)?.[1];
    if (id) return String(id);
    const title = alt.name?.trim().toLowerCase();
    const index = titles.indexOf(title);
    return title && index >= 0 && index === titles.lastIndexOf(title) ? ids[index] : undefined;
  })));
  const names = products.map(p => new Map(p.features.catalog_entries
    .filter(f => f.name.trim()).map(f => [f.name.trim().toLowerCase(), f.name])));
  const key = (a: string, b: string) => JSON.stringify([a,b].sort());
  const strong = new Map(edges.filter(e => e.kind === "similar")
    .map(e => [key(e.source, e.target), e.similarity]));
  const pairs: Link[] = [];
  ids.forEach((source, i) => {
    for (let j = 0; j < i; j++) {
      const target = ids[j];
      const shared = [...names[i]].filter(([name]) => names[j].has(name)).map(([,label]) => label);
      const similarity = strong.get(key(source, target));
      const alternative = !shared.length && similarity === undefined &&
        (alternatives[i].has(target) || alternatives[j].has(source));
      if (!shared.length && similarity === undefined && !alternative) continue;
      const overlap = 2 * shared.length / Math.max(1, names[i].size + names[j].size);
      pairs.push({ i, j, source, target, shared, alternative, strong: similarity !== undefined,
        score: similarity ?? overlap });
    }
  });
  pairs.sort((a,b) => Number(b.strong) - Number(a.strong) || b.score - a.score || b.shared.length - a.shared.length);
  const components = ids.map((_, i) => i);
  const groups = components.slice();
  const links: Link[] = [];
  const degree = ids.map(() => 0);
  function add(pair: Link) {
    links.push(pair);
    degree[pair.i]++;
    degree[pair.j]++;
  }
  for (const pair of pairs) {
    const { i, j, score } = pair;
    if (components[i] === components[j]) continue;
    add(pair);
    const from = components[j];
    components.forEach((c,k) => { if (c === from) components[k] = components[i]; });
    const group = groups[j];
    if ((pair.strong || score >= .45) && groups.filter(g => g === group || g === groups[i]).length <= 9)
      groups.forEach((g,k) => { if (g === group) groups[k] = groups[i]; });
  }
  for (const pair of pairs) {
    if (links.includes(pair) || (!pair.strong && pair.score < .48)) continue;
    if (degree[pair.i] + degree[pair.j] <= 4 && Math.min(degree[pair.i],degree[pair.j]) === 1) add(pair);
  }

  // Relax a spring network in normalized space, then reserve room for labels.
  const stretch = Math.min(2.6, Math.max(.62, aspect)) ** .78;
  const nodes = products.map((product,i) => {
    const r = 55 * Math.sqrt(i + 1);
    return { product, x: r * Math.cos(i*2.4), y: r * Math.sin(i*2.4),
      group: groups[i], degree: degree[i], delay: Math.min(i*9, 350), dx: 0, dy: 0 };
  });
  const n = nodes.length;
  for (let t = 0; t < 380; t++) {
    const cooling = 1 - t/380;
    for (const p of nodes) {
      p.dx = -p.x * .035;
      p.dy = -p.y * .035;
    }
    for (let i = 0; i < n; i++) {
      const a = nodes[i];
      for (let j = 0; j < i; j++) {
        const b = nodes[j], x = a.x-b.x, y = a.y-b.y;
        const d = Math.max(1, Math.hypot(x,y));
        const push = 62000/(d*d*d);
        a.dx += x*push; b.dx -= x*push;
        a.dy += y*push; b.dy -= y*push;
      }
    }
    for (const edge of links) {
      const a = nodes[edge.i], b = nodes[edge.j], x = a.x-b.x, y = a.y-b.y;
      const d = Math.max(1, Math.hypot(x,y));
      const length = edge.strong ? 65 : 80 + 145 * (1-edge.score)**2;
      const pull = (d-length) / d * .31;
      a.dx -= x*pull; b.dx += x*pull;
      a.dy -= y*pull; b.dy += y*pull;
    }
    nodes.forEach((p,i) => {
      const d = Math.max(1, Math.hypot(p.dx,p.dy));
      const step = Math.min(.6, 35*cooling/d);
      p.x += p.dx*step; p.y += p.dy*step;
      if (!degree[i]) {
        const radius = Math.sqrt(n)*72;
        p.x = radius*Math.cos(i*2.4); p.y = radius*Math.sin(i*2.4);
      }
    });
  }
  nodes.forEach(p => { p.x *= stretch; });
  for (let t=0; t<80; t++) {
    let moved = false;
    nodes.forEach((a,i) => {
      for (let j=0; j<i; j++) {
        const b = nodes[j], x = a.x-b.x, y = a.y-b.y;
        const d = Math.hypot(x/150,y/108);
        if (d >= 1) continue;
        const shift = (1.001-d)/2;
        const dx = d ? x/d*shift : 76, dy = d ? y/d*shift : 0;
        a.x += dx; a.y += dy; b.x -= dx; b.y -= dy;
        moved = true;
      }
    });
    if (!moved) break;
  }
  // Reserve the actual wrapped name under each circle, using unscaled CSS pixels.
  const boxes = nodes.map((_,i) => bounds[i] ?? { half: 90, above: 42, below: 95 });
  for (let pass = 0; pass < 120; pass++) {
    let moved = false;
    nodes.forEach((a,i) => {
      for (let j=0; j<i; j++) {
        const b = nodes[j], left = boxes[i], right = boxes[j];
        const dx = left.half + right.half + 16 - Math.abs(a.x-b.x);
        const dy = (a.y < b.y ? left.below + right.above : right.below + left.above)
          + 14 - Math.abs(a.y-b.y);
        if (dx <= 0 || dy <= 0) continue;
        moved = true;
        if (dx < dy) {
          const shift = (a.x < b.x ? -1 : 1) * (dx+1)/2;
          a.x += shift; b.x -= shift;
        } else {
          const shift = (a.y < b.y ? -1 : 1) * (dy+1)/2;
          a.y += shift; b.y -= shift;
        }
      }
    });
    if (!moved) break;
  }
  const minX = n ? Math.min(...nodes.map((p,i)=>p.x-boxes[i].half)) : 0;
  const minY = n ? Math.min(...nodes.map((p,i)=>p.y-boxes[i].above)) : 0;
  nodes.forEach(p => { p.x += 12-minX; p.y += 12-minY; });
  const regions = [...new Set(groups)].flatMap(group => {
    const members = nodes.filter(p=>p.group === group);
    if (members.length < 2) return [];
    const xs = members.map(p=>p.x), ys = members.map(p=>p.y);
    return [{ group, x: Math.min(...xs)-120, y: Math.min(...ys)-105,
      width: Math.max(...xs)-Math.min(...xs)+240, height: Math.max(...ys)-Math.min(...ys)+210 }];
  });
  return { layoutNodes: nodes, regions, links,
    worldWidth: Math.max(0,...nodes.map((p,i)=>p.x+boxes[i].half))+12,
    worldHeight: Math.max(0,...nodes.map((p,i)=>p.y+boxes[i].below))+12 };
}
