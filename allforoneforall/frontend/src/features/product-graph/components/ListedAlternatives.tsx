import type { ProductRecord } from "../../../shared/types/product";
import { getProductVisual } from "../../../shared/data/demoCatalog";

export function ListedAlternatives({ product, catalog, onSelect }: {
  product: ProductRecord;
  catalog: ProductRecord[];
  onSelect: (id: string) => void;
}) {
  const seen = new Set([product.identity.product_id]);
  const alternatives = product.alternatives.flatMap(alt => {
    const name = alt.name?.trim();
    if (!name || name.toLowerCase() === product.identity.name.trim().toLowerCase()) return [];
    const id = alt.product_id || alt.url?.match(/\/p\/(\d+)(?:\/|$)/)?.[1];
    const target = catalog.find(p => id ? p.identity.product_id === id :
      p.identity.name.trim().toLowerCase() === name.toLowerCase());
    const key = id || target?.identity.product_id || name.toLowerCase();
    if (seen.has(key)) return [];
    seen.add(key);
    return [{ alt, key, target }];
  });
  const center = getProductVisual(product.identity.name);
  const count = alternatives.length;
  const petals = alternatives.map((entry, i) => {
    const angle = i * 2 * Math.PI / count - (count === 2 ? 0 : Math.PI / 2);
    return { ...entry, x: 50 + 34 * Math.cos(angle), y: 50 + 34 * Math.sin(angle) };
  });
  return (
    <div className="listed-tree" key={product.identity.product_id}>
      <div className="alternative-flower" style={{ minHeight: Math.max(420, count * 84) }}>
        <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
          {petals.map(({ key, x, y }) => {
            const dx = (y - 50) * .28, dy = (50 - x) * .28;
            const mx = (50 + x) / 2, my = (50 + y) / 2;
            return <g key={key}>
              <path d={`M50 50 Q${mx+dx} ${my+dy} ${x} ${y} Q${mx-dx} ${my-dy} 50 50Z`} />
              <line x1="50" y1="50" x2={x} y2={y} vectorEffect="non-scaling-stroke" />
            </g>;
          })}
        </svg>
        <div className="listed-root">
          <b aria-hidden="true" style={{ background: center.color }}>{center.monogram}</b>
          <strong>{product.identity.name}</strong>
          <small>{count ? `${count} listed alternative${count === 1 ? "" : "s"}` : "No alternatives listed"}</small>
        </div>
        <ol aria-label="Listed alternatives">
        {petals.map(({ alt, target, key, x, y }, i) => {
          const visual = getProductVisual(alt.name);
          const content = <>
            <b aria-hidden="true" style={{ background: visual.color }}>{visual.monogram}</b>
            <span>{alt.name}</span>
            {alt.starting_price_label && <small>{alt.starting_price_label}</small>}
          </>;
          return (
            <li key={key} style={{ left: `${x}%`, top: `${y}%`, animationDelay: `${Math.min(i, 10) * 65}ms` }}>
              {target ? <button type="button" onClick={() => onSelect(target.identity.product_id)}>{content}</button>
                : <div>{content}</div>}
            </li>
          );
        })}
        </ol>
      </div>
    </div>
  );
}
