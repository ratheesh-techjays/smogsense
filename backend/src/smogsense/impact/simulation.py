"""Time-resolved household exposure simulation (15-minute steps).

Model
-----
1. Outdoor PM2.5 for each step is linearly interpolated from the hourly forecast.
2. Home air follows the dynamic single-zone mass balance

       dC/dt = P·a_in·C_out + G(t)/V − (a_flush + k + CADR/V)·C

   integrated exactly over each step. Indoor sources G(t) (cooking, incense, heaters)
   are emitted at realistic times, and windows are opened at the household's usual
   hour. The day is repeated until indoor levels settle into a periodic steady state.
3. With a dedicated bedroom purifier and the door shut, the bedroom becomes its own
   zone during sleep, starting from the home's air at bedtime.
4. Each household member type (commuting adult, adult at home, child, elderly) follows
   its own timetable of micro-environments and activity levels:

       dose = Σ concentration × breathing rate × Δt

5. Results are reported per member and as a per-person household average.
   Effective PM2.5 = dose / air breathed, and 22 µg/m³ ≈ 1 cigarette a day.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from smogsense.impact import factors as F
from smogsense.models import BaselineExposure, HourlyPoint, MemberExposure

STEPS = round(24 / F.STEP_H)


@dataclass(frozen=True)
class DayContext:
    """Outdoor PM2.5 by hour of day (0-23), filled from the forecast."""

    pm25_by_hour: tuple[float, ...]

    @classmethod
    def from_hourly(cls, hourly: Sequence[HourlyPoint]) -> DayContext:
        if not hourly:
            raise ValueError("hourly forecast is empty")
        by_hour: dict[int, float] = {}
        for p in hourly:
            by_hour.setdefault(p.hour, p.pm25)
        mean = sum(by_hour.values()) / len(by_hour)
        return cls(tuple(by_hour.get(h, mean) for h in range(24)))

    @property
    def mean(self) -> float:
        return sum(self.pm25_by_hour) / 24

    def at(self, hour: float) -> float:
        """Linearly interpolated outdoor PM2.5 at a fractional clock hour."""
        h0 = math.floor(hour) % 24
        frac = hour - math.floor(hour)
        a, b = self.pm25_by_hour[h0], self.pm25_by_hour[(h0 + 1) % 24]
        return a + (b - a) * frac

    def window_mean(self, start: float, hours: float) -> float:
        if hours <= 0:
            return 0.0
        n = max(1, round(hours / F.STEP_H))
        return sum(self.at(start + (i + 0.5) * F.STEP_H) for i in range(n)) / n

    def outdoor_series(self) -> list[float]:
        # value at the middle of each step
        return [self.at((i + 0.5) * F.STEP_H) for i in range(STEPS)]


@dataclass(frozen=True)
class ModelParams:
    penetration: float
    ach_scale: float
    source_scale: float

    @classmethod
    def named(cls, name: str) -> ModelParams:
        return cls(**F.MODEL_PARAMS[name])


CENTRAL = ModelParams.named("central")


@dataclass(frozen=True)
class HomeState:
    """Inputs the indoor model needs (a subset of the full Scenario)."""

    volume_m3: float
    ach_infiltration: float
    ach_flush: float
    purifier_cadr_living: float
    purifier_cadr_bedroom: float
    airing_hour: float | None
    sources_mg_day: tuple[tuple[str, float], ...]  # (schedule name, mg/day)


def _in_window(t: float, start: float, length: float) -> bool:
    return (t - start) % 24 < length


def source_series(home: HomeState, params: ModelParams) -> list[float]:
    """Indoor emission rate (µg/h) for each step."""
    out = [0.0] * STEPS
    for name, mg_day in home.sources_mg_day:
        if mg_day <= 0:
            continue
        for start, length, share in F.SOURCE_SCHEDULE[name]:
            rate = mg_day * 1000 * share * params.source_scale / length
            for i in range(STEPS):
                if _in_window((i + 0.5) * F.STEP_H, start, length):
                    out[i] += rate
    return out


def _step(c: float, c_out: float, a_in: float, a_fl: float, cadr: float, v: float,
          g: float, p: ModelParams) -> float:  # fmt: skip
    lam = a_fl + F.DEPOSITION_PER_H + cadr / v
    c_ss = (p.penetration * a_in * c_out + g / v) / lam
    return c_ss + (c - c_ss) * math.exp(-lam * F.STEP_H)


def indoor_series(
    home: HomeState, ctx: DayContext, params: ModelParams = CENTRAL
) -> tuple[list[float], list[float]]:
    """(whole-home, bedroom-at-night) PM2.5 for each step of the day."""
    c_out = ctx.outdoor_series()
    g = source_series(home, params)
    a_in_base = home.ach_infiltration * params.ach_scale
    a_fl_base = home.ach_flush * params.ach_scale
    v = home.volume_m3

    def ach(i: int) -> tuple[float, float]:
        t = (i + 0.5) * F.STEP_H
        if home.airing_hour is not None and _in_window(t, home.airing_hour, F.AIRING_HOURS):
            return F.AIRING_ACH, F.AIRING_ACH
        return a_in_base, a_fl_base

    c = c_out[0] * params.penetration * 0.5
    home_c = [0.0] * STEPS
    for _day in range(F.SPINUP_DAYS + 1):
        for i in range(STEPS):
            a_in, a_fl = ach(i)
            c = _step(c, c_out[i], a_in, a_fl, home.purifier_cadr_living, v, g[i], params)
            home_c[i] = c

    if home.purifier_cadr_bedroom <= 0:
        return home_c, home_c

    # Door shut, own purifier: the bedroom is a separate zone through the night
    # (covering the longest sleep window, i.e. the children's).
    vb = F.BEDROOM_VOLUME_M3
    start = min(F.SLEEP_START.values())
    end = max(st + F.SLEEP_LENGTH[k] for k, st in F.SLEEP_START.items())
    n_sleep = round((end - start) / F.STEP_H)
    bed_c = list(home_c)
    i0 = round(start / F.STEP_H) % STEPS
    cb = home_c[(i0 - 1) % STEPS]
    for j in range(n_sleep):
        i = (i0 + j) % STEPS
        # smoke spreads through the home; the shut bedroom gets its volume share
        cb = _step(cb, c_out[i], a_in_base, a_fl_base, home.purifier_cadr_bedroom, vb,
                   g[i] * vb / v, params)  # fmt: skip
        bed_c[i] = cb
    return home_c, bed_c


# ----------------------------------------------------------------------------- members


@dataclass(frozen=True)
class Segment:
    start: float
    hours: float
    env: str  # outdoor | commute | office | school | school_travel | home
    activity: str  # rest | seated | active | exercise


@dataclass(frozen=True)
class MemberPlan:
    role: str
    label: str
    count: int
    body: str  # adult | child | elderly -> breathing rates / sleep pattern
    segments: tuple[Segment, ...]
    commute_factor: float = 1.0  # in-vehicle multiplier × (1 - mask)


def member_dose(
    plan: MemberPlan, ctx: DayContext, home_c: list[float], bed_c: list[float]
) -> tuple[float, float]:
    """(dose µg, air breathed m³) for one person following `plan` for one day."""
    vent = F.VENT[plan.body]
    sleep_start, sleep_len = F.SLEEP_START[plan.body], F.SLEEP_LENGTH[plan.body]
    c_out = ctx.outdoor_series()

    env = ["home"] * STEPS
    act = ["rest"] * STEPS
    for i in range(STEPS):
        if _in_window((i + 0.5) * F.STEP_H, sleep_start, sleep_len):
            env[i], act[i] = "bed", "sleep"
    for seg in plan.segments:
        for i in range(STEPS):
            if _in_window((i + 0.5) * F.STEP_H, seg.start, seg.hours):
                env[i], act[i] = seg.env, seg.activity

    dose = air = 0.0
    for i in range(STEPS):
        e = env[i]
        if e == "home":
            c = home_c[i]
        elif e == "bed":
            c = bed_c[i]
        elif e == "commute":
            c = c_out[i] * plan.commute_factor
        elif e == "office":
            c = c_out[i] * F.OFFICE_INDOOR_RATIO
        elif e == "school":
            c = c_out[i] * F.SCHOOL_INDOOR_RATIO
        elif e == "school_travel":
            c = c_out[i] * F.SCHOOL_TRAVEL_FACTOR
        else:  # outdoor
            c = c_out[i]
        m3 = vent[act[i]] * F.STEP_H
        dose += c * m3
        air += m3
    return dose, air


def summarise(
    members: Sequence[tuple[MemberPlan, float, float]],
    home_c: list[float],
    ctx: DayContext,
) -> BaselineExposure:
    """Build the household result from (plan, dose, air) per member type."""
    rows: list[MemberExposure] = []
    total_people = sum(p.count for p, _, _ in members) or 1
    dose_sum = eff_sum = 0.0
    for plan, dose, air in members:
        eff = dose / air if air else 0.0
        rows.append(
            MemberExposure(
                role=plan.role,  # type: ignore[arg-type]
                label=plan.label,
                count=plan.count,
                daily_dose_ug=round(dose, 1),
                effective_pm25=round(eff, 1),
                cigarettes_per_day=round(eff / F.CIGARETTE_EQUIV_UG_M3, 2),
            )
        )
        dose_sum += dose * plan.count
        eff_sum += eff * plan.count

    per_step = len(home_c) // 24
    indoor_hourly = [
        round(sum(home_c[h * per_step : (h + 1) * per_step]) / per_step, 1) for h in range(24)
    ]
    effective = eff_sum / total_people
    return BaselineExposure(
        daily_dose_ug=round(dose_sum / total_people, 1),
        effective_pm25=round(effective, 1),
        cigarettes_per_day=round(effective / F.CIGARETTE_EQUIV_UG_M3, 2),
        indoor_outdoor_ratio=round(sum(home_c) / len(home_c) / ctx.mean, 2) if ctx.mean else 0.0,
        members=rows,
        indoor_hourly=indoor_hourly,
    )
