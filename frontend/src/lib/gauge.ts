// Geometry for the semicircular AQI gauge. Six US AQI bands are drawn as equal arcs.
export const BANDS = [
  [0, 50],
  [51, 100],
  [101, 150],
  [151, 200],
  [201, 300],
  [301, 500],
] as const;

export const R = 80;
export const CX = 100;
export const CY = 96;

export function polarPoint(deg: number, r = R): readonly [number, number] {
  const rad = ((180 - deg) * Math.PI) / 180;
  return [CX + r * Math.cos(rad), CY - r * Math.sin(rad)] as const;
}

/** Angle 0..180 for an AQI value (piecewise-linear within its band). */
export function aqiAngle(aqi: number): number {
  const per = 180 / BANDS.length;
  const v = Math.max(0, Math.min(500, aqi));
  const idx = BANDS.findIndex(([, hi]) => v <= hi);
  const [lo, hi] = BANDS[idx];
  const frac = (v - lo) / (hi - lo || 1);
  return idx * per + Math.max(0, Math.min(1, frac)) * per;
}
