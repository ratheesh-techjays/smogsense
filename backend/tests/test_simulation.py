"""Physics sanity checks for the time-resolved indoor model."""

import pytest

from smogsense.impact import factors as F
from smogsense.impact.simulation import (
    CENTRAL,
    STEPS,
    DayContext,
    HomeState,
    MemberPlan,
    ModelParams,
    Segment,
    indoor_series,
    member_dose,
    source_series,
)

FLAT = DayContext(tuple([100.0] * 24))


def home(**kw) -> HomeState:
    base = dict(
        volume_m3=150,
        ach_infiltration=0.8,
        ach_flush=0.8,
        purifier_cadr_living=0.0,
        purifier_cadr_bedroom=0.0,
        airing_hour=None,
        sources_mg_day=(),
    )
    return HomeState(**(base | kw))


def test_steady_state_matches_analytic_solution():
    h, _ = indoor_series(home(), FLAT)
    expected = F.PENETRATION * 0.8 * 100 / (0.8 + F.DEPOSITION_PER_H)
    assert h[-1] == pytest.approx(expected, rel=1e-3)
    assert h[0] == pytest.approx(expected, rel=1e-2)  # periodic steady state reached


def test_purifier_reduces_indoor_levels_by_expected_factor():
    plain, _ = indoor_series(home(), FLAT)
    cleaned, _ = indoor_series(home(purifier_cadr_living=300), FLAT)
    lam_plain = 0.8 + F.DEPOSITION_PER_H
    lam_clean = lam_plain + 300 / 150
    assert cleaned[-1] / plain[-1] == pytest.approx(lam_plain / lam_clean, rel=1e-3)


def test_source_mass_is_conserved():
    g = source_series(home(sources_mg_day=(("cooking", 30.0),)), CENTRAL)
    assert sum(g) * F.STEP_H == pytest.approx(30_000, rel=1e-6)


def test_source_peaks_follow_schedule():
    g = source_series(home(sources_mg_day=(("heating", 1000.0),)), CENTRAL)
    step = lambda hour: int(hour / F.STEP_H)  # noqa: E731
    assert g[step(20)] > 0 and g[step(12)] == 0


def test_airing_lets_in_outdoor_air():
    dirty_morning = DayContext(tuple(300.0 if 7 <= h < 10 else 50.0 for h in range(24)))
    shut, _ = indoor_series(home(), dirty_morning)
    aired, _ = indoor_series(home(airing_hour=8), dirty_morning)
    assert max(aired) > max(shut)


def test_bedroom_zone_only_differs_at_night_with_bedroom_purifier():
    h, bed = indoor_series(home(purifier_cadr_bedroom=300), FLAT)
    night = int(2 / F.STEP_H)
    noon = int(12 / F.STEP_H)
    assert bed[night] < h[night] * 0.5
    assert bed[noon] == h[noon]


def test_sensitivity_params_order():
    lo, _ = indoor_series(home(), FLAT, ModelParams.named("low"))
    hi, _ = indoor_series(home(), FLAT, ModelParams.named("high"))
    assert lo[-1] < hi[-1]


def test_member_dose_integrates_breathing_rate():
    flat_home = [50.0] * STEPS
    plan = MemberPlan("home_adult", "Adult", 1, "adult", ())
    dose, air = member_dose(plan, FLAT, flat_home, flat_home)
    v = F.VENT["adult"]
    expected_air = v["sleep"] * 8 + v["rest"] * 16
    assert air == pytest.approx(expected_air)
    assert dose == pytest.approx(50 * expected_air)


def test_outdoor_exercise_adds_dose():
    flat_home = [50.0] * STEPS
    lazy = MemberPlan("home_adult", "Adult", 1, "adult", ())
    active = MemberPlan("home_adult", "Adult", 1, "adult", (Segment(7, 1, "outdoor", "exercise"),))
    d0, _ = member_dose(lazy, FLAT, flat_home, flat_home)
    d1, _ = member_dose(active, FLAT, flat_home, flat_home)
    v = F.VENT["adult"]
    assert d1 - d0 == pytest.approx(100 * v["exercise"] - 50 * v["rest"])


def test_interpolation_is_continuous():
    ctx = DayContext(tuple(float(h) for h in range(24)))
    assert ctx.at(5.5) == pytest.approx(5.5)
    assert ctx.at(23.5) == pytest.approx(11.5)  # wraps to hour 0
