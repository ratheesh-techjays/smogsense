export const hourLabel = (hour: number): string => `${String(hour % 24).padStart(2, "0")}:00`;

export const windowLabel = (start: number, end: number): string =>
  `${hourLabel(start)}–${hourLabel(end)}`;

export const formatNumber = (value: number, digits = 0): string =>
  value.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: 0 });

export const formatInr = (value: number): string =>
  value.toLocaleString("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });

export const aqiLevelVar = (level: number, soft = false): string =>
  `var(--aqi-${Math.max(0, Math.min(5, level))}${soft ? "-soft" : ""})`;

/** US EPA (2024) PM2.5 → level 0..5, kept in sync with backend impact/aqi.py */
export const pm25Level = (pm25: number): number => {
  const uppers = [9.0, 35.4, 55.4, 125.4, 225.4];
  const idx = uppers.findIndex((u) => pm25 <= u);
  return idx === -1 ? 5 : idx;
};

export const LANGUAGES = [
  "English",
  "हिन्दी (Hindi)",
  "বাংলা (Bengali)",
  "ਪੰਜਾਬੀ (Punjabi)",
  "मराठी (Marathi)",
  "தமிழ் (Tamil)",
  "తెలుగు (Telugu)",
  "اردو (Urdu)",
] as const;
