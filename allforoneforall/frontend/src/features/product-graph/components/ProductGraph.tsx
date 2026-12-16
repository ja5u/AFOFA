import {
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";
import type { GraphEdge } from "../../../shared/api/assistant";
import { getProductVisual } from "../../../shared/data/demoCatalog";
import type { ProductRecord } from "../../../shared/types/product";

type ProductGraphProps = {
  categories: string[];
  activeCategory: string;
  onSelectCategory: (category: string) => void;
  products: ProductRecord[];
  allCatalogProducts: ProductRecord[];
  edges?: GraphEdge[];
  totalConditionCount: number;
  totalPages: number;
  selectedProductId: string | null;
  onSelectProduct: (productId: string | null) => void;
  compareIds: string[];
  pageByCategory: Record<string, number>;
  onChangePage: (category: string, page: number) => void;
};

import { clusterLayout, type NodeBounds } from "../utils/clusterLayout";
import { ListedAlternatives } from "./ListedAlternatives";

export function ProductGraph({
  categories,
  activeCategory,
  onSelectCategory,
  products,
  allCatalogProducts,
  edges = [],
  totalConditionCount,
  totalPages,
  selectedProductId,
  onSelectProduct,
  compareIds,
  pageByCategory,
  onChangePage,
}: ProductGraphProps) {
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const [stageSize, setStageSize] = useState({ width: 1120, height: 560 });
  const displayProducts = useMemo(() => products.slice(0, 50), [products]);
  const currentPage = pageByCategory[activeCategory] ?? 1;

  const selectedProduct = useMemo(
    () =>
      displayProducts.find((p) => p.identity.product_id === selectedProductId) ??
      allCatalogProducts.find((p) => p.identity.product_id === selectedProductId) ??
      null,
    [displayProducts, allCatalogProducts, selectedProductId],
  );

  const [bounds, setBounds] = useState<NodeBounds[]>([]);
  useLayoutEffect(() => {
    if (!stageRef.current || selectedProduct) return;
    const anchors = Array.from(stageRef.current.querySelectorAll<HTMLElement>(".node-anchor"));
    const measure = () => {
      const next = anchors.map(anchor => {
        const caption = anchor.querySelector<HTMLElement>(".node-caption")!;
        const radius = anchor.offsetHeight / 2;
        return { half: Math.max(radius + 6, caption.offsetWidth / 2),
          above: radius + 6, below: radius + 4 + caption.offsetHeight };
      });
      setBounds(prev => JSON.stringify(prev) === JSON.stringify(next) ? prev : next);
    };
    measure();
    const observer = new ResizeObserver(measure);
    anchors.forEach(anchor => {
      observer.observe(anchor);
      observer.observe(anchor.querySelector(".node-caption")!);
    });
    return () => observer.disconnect();
  }, [displayProducts, selectedProduct]);

  const { layoutNodes, regions, links, worldWidth, worldHeight } = useMemo(
    () => clusterLayout(displayProducts, edges, stageSize.width/stageSize.height, bounds), [displayProducts, edges, stageSize, bounds],
  );

  useEffect(() => {
    const el = stageRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const { width, height } = entry.contentRect;
        if (width > 0 && height > 0) {
          setStageSize({ width, height });
        }
      }
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const nodeById = useMemo(
    () => Object.fromEntries(layoutNodes.map((n) => [n.product.identity.product_id, n])),
    [layoutNodes],
  );

  const hoveredNode = useMemo(
    () => (hoveredId ? nodeById[hoveredId] ?? null : null),
    [nodeById, hoveredId],
  );

  const featureCounts = displayProducts.map((p) => p.features.reported_feature_count);
  const minFeat = Math.min(...featureCounts, 12);
  const maxFeat = Math.max(...featureCounts, 40);

  function nodeSize(count: number): number {
    if (maxFeat === minFeat) return 38;
    const ratio = (count - minFeat) / (maxFeat - minFeat);
    return Math.round(42 + Math.sqrt(Math.max(0, ratio)) * 30);
  }

  const fit = Math.min(1.1, (stageSize.width - 16) / worldWidth, (stageSize.height - 16) / worldHeight);
  const frame = JSON.stringify([activeCategory,currentPage,stageSize.width,stageSize.height,worldWidth,worldHeight]);
  const initial = { frame, zoom: fit, x: (stageSize.width-worldWidth*fit)/2, y: (stageSize.height-worldHeight*fit)/2 };
  const [camera, setCamera] = useState(initial);
  const { zoom, ...pan } = camera.frame === frame ? camera : initial;
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const [isPanning,setIsPanning] = useState(false);

  function move(factor: number, cx = stageSize.width/2, cy = stageSize.height/2, dx = 0, dy = 0) {
    setCamera(old => {
      const prev = old.frame === frame ? old : initial;
      const z = Math.min(2.4, Math.max(fit, prev.zoom * factor));
      const clamp = (pos: number, viewport: number, world: number) => {
        const remaining = viewport-world*z;
        if (remaining >= 0) return remaining/2;
        return Math.max(remaining-28, Math.min(28, pos));
      };
      return { frame, zoom: z,
        x: clamp(cx + (prev.x-cx)*z/prev.zoom + dx, stageSize.width, worldWidth),
        y: clamp(cy + (prev.y-cy)*z/prev.zoom + dy, stageSize.height, worldHeight) };
    });
  }

  useEffect(() => {
    const el = stageRef.current;
    if (!el || selectedProduct) return;
    function wheel(event: WheelEvent) {
      if (!el) return;
      const rect = el.getBoundingClientRect();
      event.preventDefault();
      const delta = event.deltaY * (event.deltaMode === 1 ? 16 : 1);
      move(Math.exp(-Math.max(-160,Math.min(160,delta))*(event.ctrlKey ? .009 : .002)),
        event.clientX-rect.left, event.clientY-rect.top, -event.deltaX);
    }
    el.addEventListener("wheel",wheel,{passive:false});
    return () => el.removeEventListener("wheel",wheel);
  }, [frame,selectedProduct]);

  function handlePointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    if (event.button !== 0 || (event.target as Element).closest("button, a, input")) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    pointers.current.set(event.pointerId, { x:event.clientX, y:event.clientY });
    setIsPanning(true);
    setHoveredId(null);
  }

  function handlePointerMove(event: ReactPointerEvent<HTMLDivElement>) {
    const old = pointers.current.get(event.pointerId);
    if (!old) return;
    const x = event.clientX, y = event.clientY;
    const other = [...pointers.current.values()].find(p=>p !== old);
    pointers.current.set(event.pointerId,{x,y});
    if (!other) {
      move(1,0,0,x-old.x,y-old.y);
      return;
    }
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = Math.hypot(x-other.x,y-other.y)/Math.max(1,Math.hypot(old.x-other.x,old.y-other.y));
    move(ratio,(old.x+other.x)/2-rect.left,(old.y+other.y)/2-rect.top,(x-old.x)/2,(y-old.y)/2);
  }

  function handlePointerUp(event: ReactPointerEvent<HTMLDivElement>) {
    pointers.current.delete(event.pointerId);
    if (!pointers.current.size) setIsPanning(false);
  }

  const adjacent = links.filter(e => e.source === hoveredId || e.target === hoveredId);
  const neighbors = new Set(adjacent.flatMap(e => [e.source,e.target]));
  const closest = adjacent[0];
  const peer = closest && nodeById[closest.source === hoveredId ? closest.target : closest.source];
  const tooltipX = hoveredNode ? pan.x + zoom*hoveredNode.x : 0;
  const tooltipY = hoveredNode ? pan.y + zoom*hoveredNode.y : 0;

  return (
    <section
      className="panel graph-panel graph-panel-full"
      aria-label="Product graph"
      data-wireframe-label="FEATURE CLUSTERS"
    >
      <div className="graph-toolbar">
        <div className="category-tabs" role="tablist" aria-label="Matched categories">
          {categories.map((cat) => (
            <button
              key={cat}
              role="tab"
              type="button"
              aria-selected={cat === activeCategory}
              className={`category-tab ${cat === activeCategory ? "category-tab-active" : ""}`}
              onClick={() => onSelectCategory(cat)}
            >
              {cat}
            </button>
          ))}
        </div>

        {!selectedProduct && <div className="graph-zoom-controls" aria-label="Graph zoom and pan controls">
          <button
            type="button"
            className="mini-btn"
            onClick={() => move(1.3)}
            title="Zoom in"
            aria-label="Zoom in"
          >
            +
          </button>
          <span className="zoom-readout">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            className="mini-btn"
            onClick={() => move(1/1.3)}
            title="Zoom out"
            aria-label="Zoom out"
          >
            −
          </button>
          <button
            type="button"
            className="zoom-reset-btn"
            onClick={() => setCamera(initial)}
            title="Reset graph view"
          >
            Fit graph
          </button>
          <span className="zoom-pan-hint">
            Scroll to zoom · Drag to pan
          </span>
        </div>}
        <div className="graph-controls">
          <div className="page-controls" aria-label="Category graph pagination">
            <button
              type="button"
              className="mini-btn"
              disabled={currentPage <= 1}
              onClick={() => onChangePage(activeCategory, Math.max(1, currentPage - 1))}
            >
              ←
            </button>
            <span className="page-badge">
              {totalPages > 1
                ? `Page ${currentPage} of ${totalPages} · ${displayProducts.length} shown`
                : `${displayProducts.length} shown`}
            </span>
            <button
              type="button"
              className="mini-btn"
              disabled={currentPage >= totalPages}
              onClick={() => onChangePage(activeCategory, currentPage + 1)}
            >
              →
            </button>
          </div>

          {selectedProduct && (
            <button
              type="button"
              className="text-button"
              onClick={() => onSelectProduct(null)}
            >
              Back to clusters
            </button>
          )}
        </div>
      </div>

      <div
        ref={stageRef}
        className={`graph-stage ${isPanning ? "graph-stage-panning" : ""}`}
        onPointerDown={selectedProduct ? undefined : handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
        onLostPointerCapture={handlePointerUp}
      >
        <div className="graph-grid-bg" aria-hidden="true" />

        {selectedProduct ? (
          <ListedAlternatives product={selectedProduct} catalog={allCatalogProducts} onSelect={onSelectProduct} />
        ) : <>
        <div
          className="graph-world"
          key={activeCategory + currentPage}
          style={{
            width: `${worldWidth}px`,
            height: `${worldHeight}px`,
            transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
          }}
        >

          {regions.map((region, index) => (
            <div className="feature-region" key={region.group} aria-hidden="true"
              style={{ left: region.x, top: region.y, width: region.width, height: region.height,
                animationDelay: `${index * 20}ms` }}>

            </div>
          ))}
          <svg
            className="graph-edges"
            width={worldWidth}
            height={worldHeight}
            viewBox={`0 0 ${worldWidth} ${worldHeight}`}
            aria-hidden="true"
          >
            {links.map(edge => {
              const a = nodeById[edge.source], b = nodeById[edge.target];
              const active = hoveredId === edge.source || hoveredId === edge.target;
              if (!a || !b) return null;
              return <path key={JSON.stringify([edge.source,edge.target])}
                d={`M ${a.x} ${a.y} Q ${(a.x+b.x)/2 + (a.y-b.y)*.065} ${(a.y+b.y)/2 + (b.x-a.x)*.065} ${b.x} ${b.y}`}
                fill="none" stroke={active ? "#155ee6" : edge.alternative ? "#9956c9" : edge.strong ? "#4779cd" : "#55779b"}
                strokeDasharray={edge.strong ? undefined : "4 4"} vectorEffect="non-scaling-stroke"
                strokeWidth={active ? 2.25 : edge.strong ? 2 : 1.4}
                opacity={hoveredId ? active ? 1 : .14 : edge.strong ? .85 : .7}
                pointerEvents="stroke">
                <title>{a.product.identity.name} ↔ {b.product.identity.name} · {edge.alternative
                  ? "Listed alternative" : edge.shared.length
                  ? edge.shared.length + " shared features · " + edge.shared.slice(0,4).join(", ")
                  : "Similar feature profile"}</title>
              </path>;
            })}

          </svg>

          {layoutNodes.map((node) => {
            const pid = node.product.identity.product_id;
            const isSelected = pid === selectedProductId;
            const hasFreeVersion = node.product.pricing.free_version;
            const hasFreeTrial = node.product.pricing.free_trial;
            const ringClass =
              hasFreeVersion && hasFreeTrial
                ? "node-ring-free-both"
                : hasFreeVersion
                  ? "node-ring-free-version"
                  : hasFreeTrial
                    ? "node-ring-free-trial"
                    : hasFreeVersion === false && hasFreeTrial === false
                      ? "node-ring-paid"
                      : "node-ring-unknown";
            const matchedCount = node.product.matchedConditions?.length ?? 0;
            const size = nodeSize(node.product.features.reported_feature_count);
            const isCompared = compareIds.includes(pid);
            const visual = getProductVisual(node.product.identity.name);

            return (
              <div
                key={pid}
                className="node-anchor"
                style={{ left: node.x, top: node.y, animationDelay: `${node.delay}ms`,
                  opacity: hoveredNode && hoveredId !== pid && !neighbors.has(pid) ? 0.3 : 1 }}
              >
                <div
                  className={`node-ring-wrap ${ringClass} ${
                    isSelected ? "node-ring-selected" : ""
                  }`}
                >
                  <button
                    type="button"
                    className={`product-node ${isSelected ? "product-node-selected" : ""}`}
                    style={{
                      width: `${size}px`,
                      height: `${size}px`,
                      background: visual.color,
                    }}
                    onClick={() => {
                      setHoveredId(null);
                      onSelectProduct(pid);
                    }}
                    onMouseEnter={() => setHoveredId(pid)}
                    onFocus={() => setHoveredId(pid)}
                    onBlur={() => setHoveredId(null)}
                    onMouseLeave={() => setHoveredId((prev) => (prev === pid ? null : prev))}
                    aria-label={`${node.product.identity.name}, ${node.product.features.reported_feature_count} features`}
                  >
                    <span className="node-initials" style={{ fontSize: zoom < 0.72 ? 18 : 14 }}>{visual.monogram}</span>
                    {totalConditionCount > 0 && (
                      <span
                        className={`match-pip ${
                          matchedCount === totalConditionCount ? "match-pip-full" : ""
                        }`}
                        title={`${matchedCount}/${totalConditionCount} conditions matched`}
                      >
                        {matchedCount}/{totalConditionCount}
                      </span>
                    )}
                  </button>
                </div>

                <div className="node-caption" style={{ transform: `scale(${Math.min(1, 16/(22*zoom))})` }}>
                  <span className="node-name">{node.product.identity.name}</span>
                  {isCompared && <span className="compared-dot" title="In comparison tray">✓</span>}
                </div>
              </div>
            );
          })}

        </div>
          {hoveredNode && !isPanning && (
            <div
              className="node-tooltip"
              style={{
                left: Math.max(8, Math.min(stageSize.width-264, tooltipX-128)),
                top: tooltipY > stageSize.height/2 ? tooltipY-36*zoom-8 : tooltipY+36*zoom+8,
                transform: tooltipY > stageSize.height/2 ? "translateY(-100%)" : undefined,
              }}
            >
              <div className="tooltip-head">
                <strong>{hoveredNode.product.identity.name}</strong>
                <span className="tooltip-stars">
                  {hoveredNode.product.features.reported_feature_count} features
                </span>
              </div>
              <div className="tooltip-access-row">
                {hoveredNode.product.pricing.free_version && (
                  <span className="tooltip-badge tooltip-badge-free">Free version</span>
                )}
                {hoveredNode.product.pricing.free_trial && (
                  <span className="tooltip-badge tooltip-badge-trial">Free trial</span>
                )}
                {hoveredNode.product.pricing.free_version === false &&
                  hoveredNode.product.pricing.free_trial === false && (
                    <span className="tooltip-badge tooltip-badge-paid">Paid plan only</span>
                  )}
              </div>
              {hoveredNode.product.overview?.what_is?.[0] && (
                <p>{hoveredNode.product.overview.what_is[0].slice(0, 165)}</p>
              )}
              {peer && <div className="tooltip-alt-reason">
                <strong>{peer.product.identity.name}</strong> · {closest.shared.length
                  ? [closest.shared.length + (closest.shared.length === 1 ? " shared feature" : " shared features"), closest.shared.slice(0,2).join(", ")].join(" · ")
                  : closest.alternative ? "Listed alternative" : "Similar feature profile"}
              </div>}
              {!peer && <div>No feature link found on this page</div>}
            </div>
          )}
        </>}
      </div>

      {!selectedProduct && <div className="graph-legend">
        <span><i className="legend-dot legend-size" /> Size = feature count</span>
        <span><i className="legend-swatch legend-swatch-free" /> Free version</span>
        <span><i className="legend-swatch legend-swatch-trial" /> Free trial</span>
        <span><i className="legend-line-solid" /> Similar profiles</span>
        <span><i style={{ width: 18, borderTop: "2px dashed #6586aa" }} /> Shared features</span>
        {links.some(e=>e.alternative) && <span><i style={{ width: 18, borderTop: "2px dashed #9956c9" }} /> Listed alternative</span>}
        <span>Click a product to see its listed alternatives</span>
      </div>}
    </section>
  );
}
