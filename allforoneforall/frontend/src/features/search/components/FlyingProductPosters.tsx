import { useEffect, useRef, useState, type CSSProperties } from "react";

type FlyingProductPostersProps = {
  zone: "top" | "bottom";
  pointerRatio: { x: number; y: number } | null;
  onPickPoster: (query: string) => void;
};

type PosterProduct = {
  id: string;
  name: string;
  monogram: string;
  accent: string;
  softBg: string;
  category: string;
  tagline: string;
  badge: string;
  query: string;
};

type SlotConfig = {
  slotId: string;
  finalTilt: number;
  offsetY: string;
  startX: string;
  startY: string;
  initialDelay: string;
  depth: number;
  wideOnly?: boolean;
};

const CATALOG_POSTERS: PosterProduct[] = [
  { id: "notion", name: "Notion", monogram: "N", accent: "#0F172A", softBg: "#F1F5F9", category: "Note-Taking", tagline: "Relational DBs & wikis", badge: "Free tier", query: "I need a note-taking app that stores data in a database with a free version" },
  { id: "coda", name: "Coda", monogram: "C", accent: "#EA580C", softBg: "#FFF7ED", category: "Docs & Tables", tagline: "Live tables & packs", badge: "Free tier", query: "I need a doc tool with database tables and workflow packs" },
  { id: "obsidian", name: "Obsidian", monogram: "O", accent: "#7C3AED", softBg: "#F5F3FF", category: "Knowledge", tagline: "Local Markdown vault", badge: "$0 personal", query: "I need a private note-taking app with local database queries" },
  { id: "vwo", name: "VWO Testing", monogram: "V", accent: "#2563EB", softBg: "#EFF6FF", category: "AB Testing", tagline: "Split tests + WordPress", badge: "Free starter", query: "AB Testing software that connects with WordPress and offers a free trial" },
  { id: "airtable", name: "Airtable", monogram: "A", accent: "#0284C7", softBg: "#E0F2FE", category: "Databases", tagline: "Linked tables & views", badge: "Free plan", query: "I need a relational database app with rich notes" },
  { id: "culture-amp", name: "Culture Amp", monogram: "CA", accent: "#059669", softBg: "#ECFDF5", category: "360 Reviews", tagline: "Peer & manager feedback", badge: "Free trial", query: "I need 360 degree feedback software for confidential peer reviews" },
  { id: "clickup", name: "ClickUp", monogram: "CU", accent: "#4F46E5", softBg: "#EEF2FF", category: "Productivity", tagline: "Docs, tables & workflows", badge: "Free forever", query: "I need a productivity tool with docs and custom database fields" },
  { id: "unbounce", name: "Unbounce", monogram: "U", accent: "#DB2777", softBg: "#FDF2F8", category: "Landing Pages", tagline: "A/B variants + routing", badge: "Free trial", query: "AB Testing software for landing pages with WordPress" },
  { id: "lattice", name: "Lattice", monogram: "L", accent: "#0D9488", softBg: "#F0FDFA", category: "Performance", tagline: "360 cycles & OKR tracking", badge: "$11/seat", query: "360 degree feedback software integrated with Slack" },
  { id: "crazy-egg", name: "Crazy Egg", monogram: "CE", accent: "#D97706", softBg: "#FFFBEB", category: "Heatmaps", tagline: "Click maps + A/B tests", badge: "30-day trial", query: "Lightweight AB Testing software with heatmaps" },
];

const TOP_SLOTS: SlotConfig[] = [
  { slotId: "top-l", finalTilt: -4, offsetY: "4px", startX: "-110px", startY: "-80px", initialDelay: "0.08s", depth: 10 },
  { slotId: "top-c", finalTilt: 2, offsetY: "-6px", startX: "0px", startY: "-95px", initialDelay: "0.35s", depth: 12, wideOnly: true },
  { slotId: "top-r", finalTilt: 5, offsetY: "6px", startX: "110px", startY: "-80px", initialDelay: "0.22s", depth: 10 },
];

const BOTTOM_SLOTS: SlotConfig[] = [
  { slotId: "bot-l", finalTilt: 4, offsetY: "-4px", startX: "-110px", startY: "90px", initialDelay: "0.48s", depth: 10 },
  { slotId: "bot-c", finalTilt: -3, offsetY: "6px", startX: "0px", startY: "100px", initialDelay: "0.74s", depth: 12, wideOnly: true },
  { slotId: "bot-r", finalTilt: -5, offsetY: "-4px", startX: "110px", startY: "90px", initialDelay: "0.6s", depth: 10 },
];

export function FlyingProductPosters({
  zone,
  pointerRatio,
  onPickPoster,
}: FlyingProductPostersProps) {
  const slots = zone === "top" ? TOP_SLOTS : BOTTOM_SLOTS;
  const seedOffset = zone === "top" ? 0 : 3;

  const [slotState, setSlotState] = useState<Array<[number, number]>>(() =>
    slots.map((_, idx) => [(idx + seedOffset) % CATALOG_POSTERS.length, 0]),
  );
  const turnRef = useRef(0);

  useEffect(() => {
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) return;

    const timer = window.setInterval(() => {
      const slotToUpdate = turnRef.current % slots.length;
      turnRef.current += 1;
      setSlotState((prev) =>
        prev.map(([catIdx, gen], idx) => {
          if (idx !== slotToUpdate) return [catIdx, gen];
          return [(catIdx + 6) % CATALOG_POSTERS.length, gen + 1];
        }),
      );
    }, zone === "top" ? 3100 : 3700);

    return () => window.clearInterval(timer);
  }, [slots.length, zone]);

  const px = pointerRatio ? pointerRatio.x - 0.5 : 0;
  const py = pointerRatio ? pointerRatio.y - 0.5 : 0;

  return (
    <div
      className={`poster-shelf poster-shelf-${zone}`}
      aria-label={zone === "top" ? "Featured software top row" : "Featured software bottom row"}
    >
      {slots.map((slot, idx) => {
        const [catalogIdx, gen] = slotState[idx];
        const poster = CATALOG_POSTERS[catalogIdx % CATALOG_POSTERS.length];

        const slotStyle = {
          "--tilt": `${slot.finalTilt}deg`,
          "--offset-y": slot.offsetY,
          "--start-x": slot.startX,
          "--start-y": slot.startY,
          "--delay": gen === 0 ? slot.initialDelay : "0s",
        } as CSSProperties;

        const cardStyle = {
          "--parallax-x": `${(-px * slot.depth).toFixed(1)}px`,
          "--parallax-y": `${(-py * slot.depth).toFixed(1)}px`,
          "--poster-accent": poster.accent,
          "--poster-soft": poster.softBg,
        } as CSSProperties;

        return (
          <div
            key={`${slot.slotId}-${gen}`}
            className={`poster-slot ${slot.wideOnly ? "poster-wide-only" : ""}`}
            style={slotStyle}
          >
            <button
              type="button"
              className="product-poster"
              style={cardStyle}
              onClick={() => onPickPoster(poster.query)}
              title={`Explore ${poster.name} (${poster.category})`}
            >
              <span className="poster-tape" aria-hidden="true" />
              <div className="poster-header">
                <span className="poster-logo">{poster.monogram}</span>
                <span className="poster-cat">{poster.category}</span>
              </div>
              <strong className="poster-name">{poster.name}</strong>
              <p className="poster-tagline">{poster.tagline}</p>
              <div className="poster-footer">
                <span className="poster-badge">{poster.badge}</span>
              </div>
            </button>
          </div>
        );
      })}
    </div>
  );
}
