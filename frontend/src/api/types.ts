// Mirrors backend/src/smogsense/models.py

export type CommuteMode =
  | "walk"
  | "cycle"
  | "two_wheeler"
  | "car"
  | "auto_rickshaw"
  | "bus"
  | "metro"
  | "wfh";
export type HomeSize = "one_room" | "1bhk" | "2bhk" | "3bhk" | "house";
export type HeatingFuel = "none" | "electric" | "coal_or_wood" | "kerosene";
export type CookingFuel = "lpg" | "png" | "induction" | "biomass";

export interface Location {
  name: string;
  latitude: number;
  longitude: number;
  country?: string | null;
  admin?: string | null;
}

export interface HouseholdProfile {
  adults: number;
  children: number;
  elderly: number;
  respiratory_condition: boolean;
  pregnant: boolean;
  home_size: HomeSize;
  has_air_purifier: boolean;
  purifier_cadr_m3h: number;
  commute_mode: CommuteMode;
  commute_km_one_way: number;
  commute_departure_hour: number;
  outdoor_exercise_minutes: number;
  exercise_hour: number;
  heating_fuel: HeatingFuel;
  cooking_fuel: CookingFuel;
  has_kitchen_exhaust: boolean;
  burns_incense_or_coils: boolean;
  burns_waste_or_leaves: boolean;
  budget: "low" | "medium" | "high";
  commuting_adults: number;
  children_attend_school: boolean;
  child_play_minutes: number;
  child_play_hour: number;
  elderly_walk_minutes: number;
  elderly_walk_hour: number;
  window_opening_hour: number;
}

export interface HourlyPoint {
  time: string;
  hour: number;
  pm25: number;
  pm10?: number | null;
  no2?: number | null;
  temperature_c?: number | null;
  wind_kmh?: number | null;
}

export interface AqiCategory {
  aqi: number;
  label: string;
  level: number;
  india_label: string;
  dominant_pollutant: "pm25" | "pm10";
}

export interface TimeWindow {
  start_hour: number;
  end_hour: number;
  mean_pm25: number;
  purpose: "outdoor_activity" | "ventilation" | "avoid";
}

export interface AirReport {
  location: Location;
  source: string;
  observed_at: string;
  current_pm25: number;
  current_pm10: number | null;
  current_no2: number | null;
  temperature_c: number | null;
  wind_kmh: number | null;
  category: AqiCategory;
  cigarettes_per_day: number;
  hourly: HourlyPoint[];
  best_outdoor_window: TimeWindow | null;
  best_ventilation_window: TimeWindow | null;
  worst_window: TimeWindow | null;
  stagnant_air: boolean;
  pm25_24h_mean: number;
  india_24h_label: string;
  stale: boolean;
}

export interface Impact {
  exposure_reduction_pct: number;
  exposure_reduction_range: [number, number];
  member_reductions: Partial<Record<MemberRole, number>>;
  daily_dose_avoided_ug: number;
  cigarettes_avoided_per_day: number;
  pm25_emissions_avoided_g_per_year: number;
  co2_avoided_kg_per_year: number;
  one_time_cost_inr: number;
  assumptions: string[];
}

export type ActionCategory = "routine" | "indoor" | "swap";

export interface Action {
  id: string;
  category: ActionCategory;
  title: string;
  how_to: string;
  effort: "easy" | "moderate" | "investment";
  impact: Impact;
}

export type MemberRole = "commuter" | "home_adult" | "child" | "elderly";

export interface MemberExposure {
  role: MemberRole;
  label: string;
  count: number;
  daily_dose_ug: number;
  effective_pm25: number;
  cigarettes_per_day: number;
}

export interface BaselineExposure {
  daily_dose_ug: number;
  effective_pm25: number;
  cigarettes_per_day: number;
  indoor_outdoor_ratio: number;
  members: MemberExposure[];
  indoor_hourly: number[];
}

export interface TimelineItem {
  time: string;
  activity: string;
  reason: string;
}

export interface PlanNarrative {
  headline: string;
  health_note: string;
  timeline: TimelineItem[];
  priority_action_ids: string[];
  action_explanations: Record<string, string>;
  community_tip: string;
}

export interface PlanResponse {
  report: AirReport;
  baseline: BaselineExposure;
  actions: Action[];
  narrative: PlanNarrative;
  generated_by: "gemini" | "rules";
  grounding_fixes: number;
}

export interface CombinedImpact {
  action_ids: string[];
  baseline: BaselineExposure;
  after: BaselineExposure;
  impact: Impact;
}

export interface ChatResponse {
  session_id: string;
  reply: string;
}

export const DEFAULT_PROFILE: HouseholdProfile = {
  adults: 2,
  children: 0,
  elderly: 0,
  respiratory_condition: false,
  pregnant: false,
  home_size: "2bhk",
  has_air_purifier: false,
  purifier_cadr_m3h: 250,
  commute_mode: "two_wheeler",
  commute_km_one_way: 8,
  commute_departure_hour: 9,
  outdoor_exercise_minutes: 30,
  exercise_hour: 7,
  heating_fuel: "none",
  cooking_fuel: "lpg",
  has_kitchen_exhaust: false,
  burns_incense_or_coils: false,
  burns_waste_or_leaves: false,
  budget: "medium",
  commuting_adults: 1,
  children_attend_school: true,
  child_play_minutes: 60,
  child_play_hour: 16,
  elderly_walk_minutes: 30,
  elderly_walk_hour: 6,
  window_opening_hour: 8,
};
