import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import type { AirReport, PlanResponse } from "../api/types";

const hourly = Array.from({ length: 24 }, (_, h) => ({
  time: `2026-12-07T${String(h).padStart(2, "0")}:00`,
  hour: h,
  pm25: 40 + h,
}));

const report: AirReport = {
  location: { name: "Delhi", latitude: 28.6, longitude: 77.2 },
  source: "test",
  observed_at: "2026-12-07T10:00",
  current_pm25: 120,
  current_pm10: 200,
  current_no2: 30,
  temperature_c: 14,
  wind_kmh: 4,
  category: { aqi: 185, label: "Unhealthy", level: 3, india_label: "Very poor", dominant_pollutant: "pm25" },
  cigarettes_per_day: 5.5,
  hourly,
  best_outdoor_window: { start_hour: 13, end_hour: 15, mean_pm25: 53, purpose: "outdoor_activity" },
  best_ventilation_window: { start_hour: 14, end_hour: 15, mean_pm25: 54, purpose: "ventilation" },
  worst_window: { start_hour: 19, end_hour: 22, mean_pm25: 60, purpose: "avoid" },
  stagnant_air: true,
  pm25_24h_mean: 51.5,
  india_24h_label: "Satisfactory",
  stale: false,
};

const plan: PlanResponse = {
  report,
  baseline: {
    daily_dose_ug: 500,
    effective_pm25: 45,
    cigarettes_per_day: 2,
    indoor_outdoor_ratio: 0.7,
    indoor_hourly: Array(24).fill(30),
    members: [{ role: "commuter", label: "Working adult", count: 1, daily_dose_ug: 500, effective_pm25: 45, cigarettes_per_day: 2 }],
  },
  actions: [
    {
      id: "diy_filter_fan",
      category: "indoor",
      title: "Build a DIY filter fan for the bedroom",
      how_to: "Strap a filter to a fan.",
      effort: "moderate",
      impact: {
        exposure_reduction_pct: 22,
        exposure_reduction_range: [20, 24],
        member_reductions: { commuter: 22 },
        daily_dose_avoided_ug: 110,
        cigarettes_avoided_per_day: 0.4,
        pm25_emissions_avoided_g_per_year: 0,
        co2_avoided_kg_per_year: 0,
        one_time_cost_inr: 2500,
        assumptions: [],
      },
    },
  ],
  narrative: {
    headline: "Unhealthy air today.",
    health_note: "Keep windows shut in the evening.",
    timeline: [{ time: "13:00", activity: "Walk", reason: "Cleanest hours" }],
    priority_action_ids: ["diy_filter_fan"],
    action_explanations: { diy_filter_fan: "Cuts your household's dose by 22%." },
    community_tip: "Talk to your RWA.",
  },
  generated_by: "rules",
  grounding_fixes: 0,
};

function mockFetch() {
  let releasePlan: () => void = () => {};
  const planGate = new Promise<void>((r) => (releasePlan = r));
  const fetchMock = vi.fn(async (url: string) => {
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
    if (url.startsWith("/api/conditions")) return json(report);
    if (url.startsWith("/api/plan")) {
      await planGate;
      return json(plan);
    }
    if (url.startsWith("/api/impact"))
      return json({ action_ids: ["diy_filter_fan"], baseline: plan.baseline, after: plan.baseline, impact: plan.actions[0].impact });
    return json([]);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { releasePlan };
}

describe("App flow", () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem("ss.location", JSON.stringify(report.location));
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows one animated loader, then the complete dashboard at once", async () => {
    const { releasePlan } = mockFetch();
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: /build my clean-air plan/i }));

    // While loading: the loader only — no partial dashboard pieces.
    expect(await screen.findByText(/clearing the air for delhi/i)).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: /plan progress/i })).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole("listitem", { current: "step" })).toHaveTextContent(/simulating|writing/i),
    );
    expect(screen.queryByLabelText(/US AQI 185/)).not.toBeInTheDocument();
    expect(screen.queryByText("Who breathes what")).not.toBeInTheDocument();

    releasePlan();

    // Everything arrives together, including the impact numbers (no second loading state).
    expect(await screen.findByText("Unhealthy air today.")).toBeInTheDocument();
    expect(screen.getByLabelText(/US AQI 185/)).toBeInTheDocument();
    expect(screen.getByText("Who breathes what")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /DIY filter fan/ })).toBeChecked();
    expect(screen.getByText(/likely range 20–24%/i)).toBeInTheDocument();
    expect(screen.queryByText(/recalculating/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/clearing the air/i)).not.toBeInTheDocument();
  });

  it("re-fetches impact only when the selection changes", async () => {
    const { releasePlan } = mockFetch();
    releasePlan();
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: /build my clean-air plan/i }));
    await screen.findByText("Unhealthy air today.");
    const impactCalls = () =>
      (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.filter(([u]) => String(u).startsWith("/api/impact"))
        .length;
    expect(impactCalls()).toBe(1); // fetched during loading, reused by the dashboard
    await userEvent.click(screen.getByRole("checkbox", { name: /DIY filter fan/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /DIY filter fan/ }));
    await new Promise((r) => setTimeout(r, 400));
    expect(impactCalls()).toBe(1); // back to the seeded selection: no refetch
  });
});
