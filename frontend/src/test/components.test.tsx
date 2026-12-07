import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Action } from "../api/types";
import { DEFAULT_PROFILE } from "../api/types";
import { ActionCard, ImpactBadges } from "../components/ActionCard";
import { ProfileForm } from "../components/ProfileForm";

const action: Action = {
  id: "diy_filter_fan",
  category: "indoor",
  title: "Build a DIY filter fan for the bedroom",
  how_to: "Strap a filter to a fan.",
  effort: "moderate",
  impact: {
    exposure_reduction_pct: 42.5,
    exposure_reduction_range: [38, 47],
    member_reductions: { commuter: 30, child: 55 },
    daily_dose_avoided_ug: 900,
    cigarettes_avoided_per_day: 2.3,
    pm25_emissions_avoided_g_per_year: 0,
    co2_avoided_kg_per_year: 0,
    one_time_cost_inr: 2500,
    assumptions: [],
  },
};

describe("ImpactBadges", () => {
  it("shows exposure, cigarette and cost badges with real numbers", () => {
    render(<ImpactBadges impact={action.impact} />);
    expect(screen.getByText(/−42.5% family PM2.5 dose \(38–47%\)/)).toBeInTheDocument();
    expect(screen.getByText(/2.3 fewer cigarettes\/day/)).toBeInTheDocument();
    expect(screen.getByText(/2,500/)).toBeInTheDocument();
  });

  it("is honest when an action raises personal exposure", () => {
    render(<ImpactBadges impact={{ ...action.impact, exposure_reduction_pct: -8, cigarettes_avoided_per_day: 0, co2_avoided_kg_per_year: 120, one_time_cost_inr: 0 }} />);
    expect(screen.getByText(/\+8% family dose/)).toBeInTheDocument();
    expect(screen.getByText(/120 kg CO₂\/yr avoided/)).toBeInTheDocument();
    expect(screen.getByText("Free")).toBeInTheDocument();
  });
});

describe("ActionCard", () => {
  it("toggles selection through an accessible checkbox", async () => {
    const onToggle = vi.fn();
    render(<ActionCard action={action} priority selected={false} onToggle={onToggle} explanation="Because." />);
    await userEvent.click(screen.getByRole("checkbox", { name: action.title }));
    expect(onToggle).toHaveBeenCalledWith("diy_filter_fan");
    expect(screen.getByText("Top pick")).toBeInTheDocument();
  });
});

describe("ProfileForm", () => {
  const noop = () => {};
  it("cannot submit until a location is chosen", () => {
    render(
      <ProfileForm profile={DEFAULT_PROFILE} location={null} language="English" busy={false}
        onProfile={noop} onLocation={noop} onLanguage={noop} onSubmit={noop} />,
    );
    expect(screen.getByRole("button", { name: /build my clean-air plan/i })).toBeDisabled();
  });

  it("submits with a location and updates profile fields", async () => {
    const onSubmit = vi.fn();
    const onProfile = vi.fn();
    render(
      <ProfileForm profile={DEFAULT_PROFILE} location={{ name: "Delhi", latitude: 28.6, longitude: 77.2 }}
        language="English" busy={false} onProfile={onProfile} onLocation={noop} onLanguage={noop} onSubmit={onSubmit} />,
    );
    await userEvent.click(screen.getByLabelText(/we own an air purifier/i));
    expect(onProfile).toHaveBeenCalledWith(expect.objectContaining({ has_air_purifier: true }));
    await userEvent.click(screen.getByRole("button", { name: /build my clean-air plan/i }));
    expect(onSubmit).toHaveBeenCalled();
  });
});

describe("LocationSearch — use my location", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("names the city instead of 'My location'", async () => {
    const { LocationSearch } = await import("../components/LocationSearch");
    vi.stubGlobal("navigator", {
      ...navigator,
      geolocation: {
        getCurrentPosition: (ok: PositionCallback) =>
          ok({ coords: { latitude: 9.5916, longitude: 76.5222 } } as GeolocationPosition),
      },
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ name: "Kottayam", admin: "Kerala", country: "India", latitude: 9.59, longitude: 76.52 })),
      ),
    );
    const onChange = vi.fn();
    render(<LocationSearch value={null} onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: /use my location/i }));
    await vi.waitFor(() =>
      expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ name: "Kottayam", latitude: 9.592 })),
    );
    expect(screen.getByRole("combobox")).toHaveValue("Kottayam, Kerala, India");
  });

  it("falls back to 'My location' if the lookup fails", async () => {
    const { LocationSearch } = await import("../components/LocationSearch");
    vi.stubGlobal("navigator", {
      ...navigator,
      geolocation: {
        getCurrentPosition: (ok: PositionCallback) =>
          ok({ coords: { latitude: 1, longitude: 2 } } as GeolocationPosition),
      },
    });
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 502 })));
    const onChange = vi.fn();
    render(<LocationSearch value={null} onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: /use my location/i }));
    await vi.waitFor(() => expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ name: "My location" })));
  });
});
