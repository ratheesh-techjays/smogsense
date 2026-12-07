import { render, screen, within } from "@testing-library/react";
import type { BaselineExposure, CombinedImpact } from "../api/types";
import { FamilyExposure } from "../components/FamilyExposure";
import { ImpactSummary } from "../components/ImpactSummary";
import { ProgressSteps } from "../components/ui/Loaders";
import { aqiAngle } from "../lib/gauge";

const baseline: BaselineExposure = {
  daily_dose_ug: 600,
  effective_pm25: 55,
  cigarettes_per_day: 2.5,
  indoor_outdoor_ratio: 0.8,
  indoor_hourly: Array(24).fill(40),
  members: [
    { role: "commuter", label: "Working adult", count: 1, daily_dose_ug: 610, effective_pm25: 53, cigarettes_per_day: 2.4 },
    { role: "child", label: "Child", count: 2, daily_dose_ug: 500, effective_pm25: 52, cigarettes_per_day: 2.36 },
  ],
};

const after: BaselineExposure = {
  ...baseline,
  cigarettes_per_day: 1.2,
  members: [
    { ...baseline.members[0], daily_dose_ug: 305, cigarettes_per_day: 1.2 },
    { ...baseline.members[1], daily_dose_ug: 250, cigarettes_per_day: 1.18 },
  ],
};

describe("aqiAngle", () => {
  it("maps band edges to equal arc segments", () => {
    expect(aqiAngle(0)).toBe(0);
    expect(aqiAngle(50)).toBeCloseTo(30);
    expect(aqiAngle(500)).toBeCloseTo(180);
    expect(aqiAngle(9999)).toBeCloseTo(180);
  });
});

describe("FamilyExposure", () => {
  it("lists every member with counts", () => {
    render(<FamilyExposure baseline={baseline} />);
    expect(screen.getByText("Working adult")).toBeInTheDocument();
    expect(screen.getByText("×2")).toBeInTheDocument();
    expect(screen.queryByText("With your picks")).not.toBeInTheDocument();
  });

  it("shows the per-member reduction once picks are applied", () => {
    render(<FamilyExposure baseline={baseline} after={after} />);
    expect(screen.getByText("With your picks")).toBeInTheDocument();
    expect(screen.getAllByText(/−50%/)).toHaveLength(2);
  });
});

describe("ImpactSummary", () => {
  const data: CombinedImpact = {
    action_ids: ["a"],
    baseline,
    after,
    impact: {
      exposure_reduction_pct: 49.6,
      exposure_reduction_range: [44, 55],
      member_reductions: {},
      daily_dose_avoided_ug: 295,
      cigarettes_avoided_per_day: 1.3,
      pm25_emissions_avoided_g_per_year: 0,
      co2_avoided_kg_per_year: 78,
      one_time_cost_inr: 0,
      assumptions: [],
    },
  };

  it("prompts when nothing is selected", () => {
    render(<ImpactSummary data={null} loading={false} error={null} selectedCount={0} />);
    expect(screen.getByText(/tick actions/i)).toBeInTheDocument();
  });

  it("shows a skeleton while the first result loads", () => {
    const { container } = render(<ImpactSummary data={null} loading error={null} selectedCount={2} />);
    expect(screen.getByText(/recalculating/i)).toBeInTheDocument();
    expect(container.querySelector("[aria-busy='true']")).not.toBeNull();
  });

  it("renders the headline numbers and range", () => {
    render(<ImpactSummary data={data} loading={false} error={null} selectedCount={2} />);
    expect(screen.getByText("50%")).toBeInTheDocument();
    expect(screen.getByText(/likely range 44–55%/i)).toBeInTheDocument();
    expect(screen.getByText(/overlap/i)).toBeInTheDocument(); // 2 selected, 1 applied
  });
});

describe("ProgressSteps", () => {
  it("marks steps done, active and pending", () => {
    render(
      <ProgressSteps
        current={1}
        steps={[
          { id: "a", label: "Air", detail: "" },
          { id: "b", label: "Model", detail: "" },
          { id: "c", label: "Plan", detail: "" },
        ]}
      />,
    );
    const items = within(screen.getByRole("list", { name: "Progress" })).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("completed");
    expect(items[1]).toHaveAttribute("aria-current", "step");
    expect(items[2]).toHaveTextContent("pending");
  });
});
