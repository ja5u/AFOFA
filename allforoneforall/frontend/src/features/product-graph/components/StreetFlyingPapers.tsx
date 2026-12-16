import { useEffect, useMemo, useRef } from "react";
import { getProductVisual } from "../../../shared/data/demoCatalog";
import { DEMO_PRODUCTS } from "../../../shared/data/scrapedCatalog";
import type { ProductRecord } from "../../../shared/types/product";

type StreetFlyingPapersProps = {
  products?: ProductRecord[];
};

type PaperSheet = {
  id: string;
  name: string;
  monogram: string;
  color: string;
  category: string;
  priceLabel: string;
  freeVersion: boolean;
  freeTrial: boolean;
  scale: number;
  opacity: number;
};

type PaperPhysics = {
  x: number;
  y: number;
  vx: number;
  vy: number;
  phase: number;
  spinSpeed: number;
  flutterSpeed: number;
  baseYRatio: number;
  gustOffset: number;
};

export function StreetFlyingPapers({ products }: StreetFlyingPapersProps) {
  const sheets = useMemo<PaperSheet[]>(() => {
    const source = products && products.length >= 6 ? products : DEMO_PRODUCTS;
    const repeated = [...source, ...source].slice(0, 12);
    return repeated.map((p, idx) => {
      const visual = getProductVisual(p.identity.name);
      const depth = 0.72 + (idx % 4) * 0.11;
      return {
        id: `${p.identity.product_id}-${idx}`,
        name: p.identity.name,
        monogram: visual.monogram,
        color: visual.color,
        category: p.category,
        priceLabel: p.pricing.starting_price_label,
        freeVersion: p.pricing.free_version === true,
        freeTrial: p.pricing.free_trial === true,
        scale: depth,
        opacity: 0.42 + (idx % 4) * 0.12,
      };
    });
  }, [products]);

  const cardRefs = useRef<Array<HTMLDivElement | null>>([]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const vw = window.innerWidth;
    const vh = window.innerHeight;

    const states: PaperPhysics[] = sheets.map((sheet, idx) => {
      // Spread papers horizontally across the viewport initially, favoring upper/lower/edge lanes
      const colFrac = idx / sheets.length;
      const laneBands = [0.08, 0.2, 0.78, 0.88, 0.14, 0.84, 0.34, 0.66, 0.92, 0.11, 0.74, 0.5];
      const baseYRatio = laneBands[idx % laneBands.length];
      return {
        x: colFrac * (vw + 260) - 160,
        y: baseYRatio * vh,
        vx: (48 + (idx % 5) * 14) * sheet.scale,
        vy: -8 + (idx % 3) * 6,
        phase: idx * 1.17,
        spinSpeed: (idx % 2 === 0 ? 1 : -1) * (0.45 + (idx % 3) * 0.22),
        flutterSpeed: 1.4 + (idx % 4) * 0.35,
        baseYRatio,
        gustOffset: idx * 0.9,
      };
    });

    let rafId = 0;
    let lastTime = performance.now();

    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - lastTime) / 1000);
      lastTime = now;
      const w = window.innerWidth;
      const h = window.innerHeight;
      const t = now * 0.001;

      for (let i = 0; i < states.length; i++) {
        const s = states[i];
        const sheet = sheets[i];
        // Street-wind gust wave: variable horizontal breeze + gentle updrafts/downdrafts
        const gust = 1 + 0.42 * Math.sin(t * 0.7 + s.gustOffset) + 0.18 * Math.cos(t * 1.45 + s.phase);
        s.x += s.vx * gust * dt;

        const targetLift = Math.sin(t * 0.95 + s.phase) * 28 + Math.cos(t * 0.52 + s.gustOffset) * 16;
        s.y = s.baseYRatio * h + targetLift;

        if (s.x > w + 220) {
          s.x = -220;
          s.baseYRatio = ((s.baseYRatio * 100 + 27) % 86 + 6) / 100;
        }

        const el = cardRefs.current[i];
        if (el) {
          const rotZ = Math.sin(t * s.spinSpeed + s.phase) * 16 + (i % 2 === 0 ? -8 : 8);
          const rotX = Math.sin(t * s.flutterSpeed + s.phase) * 26;
          const rotY = Math.cos(t * (s.flutterSpeed * 0.85) + s.gustOffset) * 28;
          el.style.transform = `translate3d(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px, 0) scale(${sheet.scale}) perspective(650px) rotateX(${rotX.toFixed(1)}deg) rotateY(${rotY.toFixed(1)}deg) rotateZ(${rotZ.toFixed(1)}deg)`;
        }
      }

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [sheets]);

  return (
    <div className="street-papers-layer" aria-hidden="true">
      {sheets.map((sheet, idx) => (
        <div
          key={sheet.id}
          ref={(el) => {
            cardRefs.current[idx] = el;
          }}
          className="street-paper-sheet"
          style={{ opacity: sheet.opacity }}
        >
          <span className="street-paper-corner" />
          <div className="street-paper-head">
            <span className="street-paper-badge" style={{ background: sheet.color }}>
              {sheet.monogram}
            </span>
            <div className="street-paper-titles">
              <strong>{sheet.name}</strong>
              <small>{sheet.category}</small>
            </div>
          </div>
          <div className="street-paper-lines">
            <span className="street-paper-line street-paper-line-lg" />
            <span className="street-paper-line street-paper-line-sm" />
          </div>
          <div className="street-paper-foot">
            <span className="street-paper-price">{sheet.priceLabel}</span>
            <div className="street-paper-dots">
              {sheet.freeVersion && <i className="street-dot-free" />}
              {sheet.freeTrial && <i className="street-dot-trial" />}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
