const VISUAL_COLORS = ["#1D4ED8", "#7C3AED", "#0F766E", "#C2410C", "#0369A1", "#BE123C"];

export function getProductVisual(name: string): { monogram: string; color: string } {
  const normalized = name.trim();
  let hash = 0;
  for (const character of normalized) hash = (hash * 31 + character.charCodeAt(0)) >>> 0;
  const words = normalized.split(/\s+/).filter(Boolean);
  const monogram = words.length > 1
    ? `${words[0][0]}${words[1][0]}`.toUpperCase()
    : normalized.slice(0, 2).toUpperCase();
  return { monogram, color: VISUAL_COLORS[hash % VISUAL_COLORS.length] };
}
