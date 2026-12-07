"""Deterministic exposure + emissions engine.

* `Scenario` captures every choice a household can change.
* `simulate()` runs the time-resolved model in `simulation.py` for every member.
* An action is a pure `Scenario -> Scenario` transformation. Its impact is the difference
  between two simulations, so several actions combine without double counting.
* Every exposure result is computed under three model parameter sets (tight / typical /
  leaky home) to give an honest uncertainty range.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from smogsense.impact import factors as F
from smogsense.impact.simulation import (
    CENTRAL,
    DayContext,
    HomeState,
    MemberPlan,
    ModelParams,
    Segment,
    indoor_series,
    member_dose,
    summarise,
)
from smogsense.models import (
    Action,
    ActionCategory,
    AirReport,
    BaselineExposure,
    CombinedImpact,
    HouseholdProfile,
    Impact,
)

__all__ = [
    "ACTION_SPECS",
    "SPECS_BY_ID",
    "DayContext",
    "Scenario",
    "annual_emissions",
    "baseline_exposure",
    "baseline_scenario",
    "combine_actions",
    "recommend_actions",
    "simulate",
]

PARAM_SETS = {name: ModelParams.named(name) for name in ("low", "central", "high")}
SMOGGY_MEAN_PM25 = 25.0  # below this, smog-specific indoor measures are not suggested
VERY_POLLUTED_PM25 = 55.0


@dataclass(frozen=True)
class Scenario:
    # household
    adults: int
    commuting_adults: int
    children: int
    elderly: int
    # commute
    commute_mode: str
    commute_km: float
    departure_hour: float
    commute_days_per_week: float
    mask_efficiency: float
    car_recirculation: bool
    car_occupancy: int
    idle_minutes: float
    # activities
    exercise_minutes: int
    exercise_hour: float
    exercise_indoors: bool
    children_school: bool
    child_play_minutes: int
    child_play_hour: float
    child_play_indoors: bool
    elderly_walk_minutes: int
    elderly_walk_hour: float
    elderly_walk_indoors: bool
    # home
    home_volume_m3: float
    ach_infiltration: float
    ach_flush: float
    purifier_cadr_living: float
    purifier_cadr_bedroom: float
    airing_hour: float | None
    sources: tuple[tuple[str, float], ...]
    # fuels / burning
    heating_fuel: str
    cooking_fuel: str
    waste_kg_week: float

    def source(self, name: str) -> float:
        return dict(self.sources).get(name, 0.0)

    def with_source(self, name: str, mg_day: float) -> Scenario:
        d = dict(self.sources)
        d[name] = max(0.0, mg_day)
        return replace(self, sources=tuple(sorted(d.items())))

    @property
    def home(self) -> HomeState:
        return HomeState(
            volume_m3=self.home_volume_m3,
            ach_infiltration=self.ach_infiltration,
            ach_flush=self.ach_flush,
            purifier_cadr_living=self.purifier_cadr_living,
            purifier_cadr_bedroom=self.purifier_cadr_bedroom,
            airing_hour=self.airing_hour,
            sources_mg_day=self.sources,
        )


def _cooking_mg(p: HouseholdProfile) -> float:
    s = F.SOURCE_MG_PER_DAY
    if p.cooking_fuel.value == "biomass":
        return s["biomass_cooking"]
    if p.cooking_fuel.value in ("lpg", "png"):
        return s["gas_frying_no_exhaust"] * (
            F.KITCHEN_EXHAUST_REMAINING if p.has_kitchen_exhaust else 1.0
        )
    return 0.0  # induction: negligible combustion particles


def _heating_mg(fuel: str) -> float:
    return {
        "coal_or_wood": F.SOURCE_MG_PER_DAY["coal_or_wood_heating"],
        "kerosene": F.SOURCE_MG_PER_DAY["kerosene_heating"],
    }.get(fuel, 0.0)


def baseline_scenario(p: HouseholdProfile) -> Scenario:
    mode = p.commute_mode.value
    commuting = 0 if mode == "wfh" else min(p.commuting_adults, p.adults)
    km = p.commute_km_one_way if commuting else 0.0
    return Scenario(
        adults=p.adults,
        commuting_adults=commuting,
        children=p.children,
        elderly=p.elderly,
        commute_mode=mode,
        commute_km=km,
        departure_hour=p.commute_departure_hour,
        commute_days_per_week=5.0 if commuting and km else 0.0,
        mask_efficiency=0.0,
        car_recirculation=False,
        car_occupancy=1,
        idle_minutes=F.IDLE_MINUTES_PER_DAY if km and mode in F.IDLE_FUEL_L_PER_H else 0.0,
        exercise_minutes=p.outdoor_exercise_minutes,
        exercise_hour=p.exercise_hour,
        exercise_indoors=False,
        children_school=p.children_attend_school,
        child_play_minutes=p.child_play_minutes if p.children else 0,
        child_play_hour=p.child_play_hour,
        child_play_indoors=False,
        elderly_walk_minutes=p.elderly_walk_minutes if p.elderly else 0,
        elderly_walk_hour=p.elderly_walk_hour,
        elderly_walk_indoors=False,
        home_volume_m3=F.HOME_VOLUME_M3[p.home_size.value],
        ach_infiltration=F.ACH_TYPICAL,
        ach_flush=F.ACH_TYPICAL,
        purifier_cadr_living=p.purifier_cadr_m3h if p.has_air_purifier else 0.0,
        purifier_cadr_bedroom=0.0,
        airing_hour=p.window_opening_hour,
        sources=tuple(
            sorted(
                {
                    "cooking": _cooking_mg(p),
                    "incense_or_coils": (
                        F.SOURCE_MG_PER_DAY["incense_or_coils"] if p.burns_incense_or_coils else 0
                    ),
                    "heating": _heating_mg(p.heating_fuel.value),
                }.items()
            )
        ),
        heating_fuel=p.heating_fuel.value,
        cooking_fuel=p.cooking_fuel.value,
        waste_kg_week=F.WASTE_BURNED_KG_PER_WEEK if p.burns_waste_or_leaves else 0.0,
    )


# -------------------------------------------------------------------------- member plans


def _leg_hours(s: Scenario) -> float:
    return min(4.0, s.commute_km / F.MODE_SPEED_KMH[s.commute_mode]) if s.commute_km else 0.0


def _commute_factor(s: Scenario) -> float:
    factor = F.MODE_EXPOSURE_FACTOR[s.commute_mode]
    if s.commute_mode == "car" and s.car_recirculation:
        factor = F.CAR_RECIRCULATION_FACTOR
    return factor * (1 - s.mask_efficiency)


def _exercise(s: Scenario) -> tuple[Segment, ...]:
    if not s.exercise_minutes:
        return ()
    env = "home" if s.exercise_indoors else "outdoor"
    return (Segment(s.exercise_hour, s.exercise_minutes / 60, env, "exercise"),)


def member_plans(s: Scenario) -> list[tuple[MemberPlan, MemberPlan | None]]:
    """[(plan on a working day, plan on a home day or None)] for each member type."""
    plans: list[tuple[MemberPlan, MemberPlan | None]] = []
    home_adults = s.adults - s.commuting_adults
    if s.commuting_adults and s.commute_km:
        leg = _leg_hours(s)
        act = "active" if s.commute_mode in F.ACTIVE_MODES else "seated"
        dep = s.departure_hour
        work_day = MemberPlan(
            role="commuter",
            label="Working adult",
            count=s.commuting_adults,
            body="adult",
            commute_factor=_commute_factor(s),
            segments=(
                Segment(dep, leg, "commute", act),
                Segment(dep + leg, max(0.0, 9 - leg), "office", "rest"),
                Segment(dep + 9, leg, "commute", act),
                *_exercise(s),
            ),
        )
        home_day = replace(work_day, segments=_exercise(s))
        plans.append((work_day, home_day))
    elif s.commuting_adults:
        home_adults += s.commuting_adults
    if home_adults > 0:
        plans.append(
            (
                MemberPlan("home_adult", "Adult at home", home_adults, "adult", _exercise(s)),
                None,
            )
        )
    if s.children:
        segs: list[Segment] = []
        if s.children_school:
            t = F.SCHOOL_TRAVEL_H
            segs += [
                Segment(F.SCHOOL_START - t, t, "school_travel", "active"),
                Segment(F.SCHOOL_START, F.SCHOOL_END - F.SCHOOL_START, "school", "rest"),
                Segment(F.SCHOOL_END, t, "school_travel", "active"),
            ]
        if s.child_play_minutes:
            env = "home" if s.child_play_indoors else "outdoor"
            segs.append(Segment(s.child_play_hour, s.child_play_minutes / 60, env, "exercise"))
        plans.append((MemberPlan("child", "Child", s.children, "child", tuple(segs)), None))
    if s.elderly:
        segs = []
        if s.elderly_walk_minutes:
            env = "home" if s.elderly_walk_indoors else "outdoor"
            segs.append(Segment(s.elderly_walk_hour, s.elderly_walk_minutes / 60, env, "active"))
        plans.append((MemberPlan("elderly", "Elderly", s.elderly, "elderly", tuple(segs)), None))
    return plans


def simulate(s: Scenario, ctx: DayContext, params: ModelParams = CENTRAL) -> BaselineExposure:
    home_c, bed_c = indoor_series(s.home, ctx, params)
    f = min(1.0, s.commute_days_per_week / 5)
    rows = []
    for work_plan, home_plan in member_plans(s):
        d1, a1 = member_dose(work_plan, ctx, home_c, bed_c)
        if home_plan is None:
            rows.append((work_plan, d1, a1))
            continue
        d0, a0 = member_dose(home_plan, ctx, home_c, bed_c)
        rows.append((work_plan, f * d1 + (1 - f) * d0, f * a1 + (1 - f) * a0))
    return summarise(rows, home_c, ctx)


def annual_emissions(s: Scenario) -> tuple[float, float]:
    """(PM2.5 g/year, CO2 kg/year) from this household's controllable choices.

    Commute emissions are for one commuter (the person who would make the switch).
    """
    pm_g = co2_kg = 0.0
    km_year = 2 * s.commute_km * F.WORK_DAYS_PER_YEAR * s.commute_days_per_week / 5
    share = s.car_occupancy if s.commute_mode == "car" else 1
    pm_g += km_year * F.MODE_PM25_MG_PER_KM[s.commute_mode] / 1000 / share
    co2_kg += km_year * F.MODE_CO2_G_PER_KM[s.commute_mode] / 1000 / share

    idle_l_h = F.IDLE_FUEL_L_PER_H.get(s.commute_mode, 0.0)
    idle_days = F.WORK_DAYS_PER_YEAR * s.commute_days_per_week / 5
    co2_kg += s.idle_minutes / 60 * idle_l_h * F.PETROL_CO2_KG_PER_L * idle_days

    pm_g += s.waste_kg_week * 52 * F.WASTE_PM25_G_PER_KG
    co2_kg += s.waste_kg_week * 52 * F.WASTE_CO2_KG_PER_KG

    if s.heating_fuel == "coal_or_wood":
        kg = F.COAL_HEATING_KG_PER_NIGHT * F.WINTER_DAYS
        pm_g += kg * F.COAL_PM25_G_PER_KG
        co2_kg += kg * F.COAL_CO2_KG_PER_KG
    elif s.heating_fuel == "kerosene":
        litres = F.KEROSENE_L_PER_NIGHT * F.WINTER_DAYS
        pm_g += litres * F.KEROSENE_PM25_G_PER_L
        co2_kg += litres * F.KEROSENE_CO2_KG_PER_L
    elif s.heating_fuel == "electric":
        co2_kg += F.ELECTRIC_HEATER_KWH_PER_NIGHT * F.WINTER_DAYS * F.GRID_CO2_KG_PER_KWH

    if s.cooking_fuel == "biomass":
        pm_g += F.BIOMASS_COOKING_KG_PER_DAY * 365 * F.BIOMASS_PM25_G_PER_KG
    return pm_g, co2_kg


# ------------------------------------------------------------------------------- actions

Transform = Callable[[Scenario, HouseholdProfile, DayContext], Scenario]
Predicate = Callable[[HouseholdProfile, Scenario, DayContext], bool]


@dataclass(frozen=True)
class ActionSpec:
    id: str
    category: ActionCategory
    title: str
    how_to: str
    effort: str
    applies: Predicate
    transform: Transform
    cost_inr: int = 0
    exclusive_group: str | None = None
    assumptions: tuple[str, ...] = ()


def best_start(ctx: DayContext, hours: float, earliest: int = 6, latest_end: int = 21) -> float:
    """Start hour of the cleanest waking-hours window of the given length."""
    starts = [h for h in range(earliest, latest_end) if h + hours <= latest_end + 1] or [15]
    return min(starts, key=lambda h: ctx.window_mean(h, hours))


def _gain(ctx: DayContext, hour: float, minutes: int) -> float:
    h = minutes / 60
    return ctx.window_mean(hour, h) - ctx.window_mean(best_start(ctx, h), h)


def _best_departure(s: Scenario, ctx: DayContext) -> float:
    leg = _leg_hours(s)
    options = [s.departure_hour + d for d in (-1, 0, 1, 2)]
    return min(options, key=lambda h: ctx.window_mean(h, leg) + ctx.window_mean(h + 9, leg))


def _commuter(p: HouseholdProfile, s: Scenario, ctx: DayContext) -> bool:
    return s.commuting_adults > 0 and s.commute_km > 0


def _exposed_commuter(p: HouseholdProfile, s: Scenario, ctx: DayContext) -> bool:
    return _commuter(p, s, ctx) and s.commute_mode not in ("car", "metro")


def _motorised_private(p: HouseholdProfile, s: Scenario, ctx: DayContext) -> bool:
    return (
        _commuter(p, s, ctx)
        and s.commute_mode in ("car", "two_wheeler", "auto_rickshaw")
        and s.commute_km > 2
    )


def _smoggy(ctx: DayContext) -> bool:
    return ctx.mean > SMOGGY_MEAN_PM25


ACTION_SPECS: tuple[ActionSpec, ...] = (
    # ------------------------------------------------------------------ routine
    ActionSpec(
        id="shift_exercise",
        category=ActionCategory.ROUTINE,
        title="Move your outdoor exercise to the cleanest hours",
        how_to="Winter smog peaks at night and early morning under the inversion layer. "
        "Walk or work out in the forecast's cleanest window instead, usually early afternoon.",
        effort="easy",
        applies=lambda p, s, ctx: (
            s.exercise_minutes > 0 and _gain(ctx, s.exercise_hour, s.exercise_minutes) > 5
        ),
        transform=lambda s, p, ctx: replace(
            s, exercise_hour=best_start(ctx, s.exercise_minutes / 60)
        ),
        exclusive_group="exercise",
    ),
    ActionSpec(
        id="exercise_indoors",
        category=ActionCategory.ROUTINE,
        title="Exercise indoors on very polluted days",
        how_to="Hard breathing during exercise pulls in 4-5x more air. On 'Unhealthy' days, "
        "do yoga, skipping or stairs indoors with the windows shut.",
        effort="easy",
        applies=lambda p, s, ctx: s.exercise_minutes > 0 and ctx.mean > VERY_POLLUTED_PM25,
        transform=lambda s, p, ctx: replace(s, exercise_indoors=True),
        exclusive_group="exercise",
    ),
    ActionSpec(
        id="shift_kids_play",
        category=ActionCategory.ROUTINE,
        title="Schedule children's outdoor play in the clean window",
        how_to="Children breathe more air per kg of body weight, and their lungs are still "
        "developing. Plan park time for the cleanest hours of the forecast.",
        effort="easy",
        applies=lambda p, s, ctx: (
            s.children > 0
            and s.child_play_minutes > 0
            and _gain(ctx, s.child_play_hour, s.child_play_minutes) > 5
        ),
        transform=lambda s, p, ctx: replace(
            s, child_play_hour=best_start(ctx, s.child_play_minutes / 60, earliest=14)
        ),
        exclusive_group="kids_play",
    ),
    ActionSpec(
        id="kids_play_indoors",
        category=ActionCategory.ROUTINE,
        title="Switch children's play indoors on smog days",
        how_to="Board games, dance or an indoor play area with filtered air. Keep running "
        "and sports for days when the AQI is under 100.",
        effort="easy",
        applies=lambda p, s, ctx: (
            s.children > 0 and s.child_play_minutes > 0 and ctx.mean > VERY_POLLUTED_PM25
        ),
        transform=lambda s, p, ctx: replace(s, child_play_indoors=True),
        exclusive_group="kids_play",
    ),
    ActionSpec(
        id="shift_elderly_walk",
        category=ActionCategory.ROUTINE,
        title="Move the elderly's morning walk to the afternoon",
        how_to="Early mornings are usually the dirtiest hours in winter. A walk after lunch "
        "is both cleaner and warmer, which is easier on the heart and lungs.",
        effort="easy",
        applies=lambda p, s, ctx: (
            s.elderly > 0
            and s.elderly_walk_minutes > 0
            and _gain(ctx, s.elderly_walk_hour, s.elderly_walk_minutes) > 5
        ),
        transform=lambda s, p, ctx: replace(
            s, elderly_walk_hour=best_start(ctx, s.elderly_walk_minutes / 60)
        ),
        exclusive_group="elderly_walk",
    ),
    ActionSpec(
        id="elderly_walk_indoors",
        category=ActionCategory.ROUTINE,
        title="Walk indoors or in a mall on the worst days",
        how_to="Walking laps inside the home, in a corridor or in an air-conditioned mall keeps "
        "the routine going without the smog.",
        effort="easy",
        applies=lambda p, s, ctx: (
            s.elderly > 0 and s.elderly_walk_minutes > 0 and ctx.mean > VERY_POLLUTED_PM25
        ),
        transform=lambda s, p, ctx: replace(s, elderly_walk_indoors=True),
        exclusive_group="elderly_walk",
    ),
    ActionSpec(
        id="n95_commute",
        category=ActionCategory.ROUTINE,
        title="Wear a well-fitted N95 while commuting",
        how_to="Choose N95/FFP2 with a nose clip, press it to your face and check for air "
        "leaks. Cloth and surgical masks filter very little PM2.5.",
        effort="easy",
        applies=_exposed_commuter,
        transform=lambda s, p, ctx: replace(s, mask_efficiency=F.MASK_EFFICIENCY["n95"]),
        cost_inr=F.COST_INR["n95_month"],
        assumptions=("Real-world fit-adjusted N95 efficiency of 70%.",),
    ),
    ActionSpec(
        id="shift_commute",
        category=ActionCategory.ROUTINE,
        title="Shift your commute by an hour",
        how_to="Leaving a little later lets the morning inversion lift. Ask for flexi-timing "
        "on the worst smog days.",
        effort="moderate",
        applies=lambda p, s, ctx: (
            _commuter(p, s, ctx) and _best_departure(s, ctx) != s.departure_hour
        ),
        transform=lambda s, p, ctx: replace(s, departure_hour=_best_departure(s, ctx)),
    ),
    ActionSpec(
        id="car_recirculation",
        category=ActionCategory.ROUTINE,
        title="Keep car windows up and the AC on recirculation",
        how_to="In traffic, switch the AC to recirculate mode so you don't pull in exhaust from "
        "the vehicle ahead. Replace the cabin filter every winter.",
        effort="easy",
        applies=lambda p, s, ctx: _commuter(p, s, ctx) and s.commute_mode == "car",
        transform=lambda s, p, ctx: replace(s, car_recirculation=True),
    ),
    # ------------------------------------------------------------------- indoor
    ActionSpec(
        id="timed_ventilation",
        category=ActionCategory.INDOOR,
        title="Air out your home in the clean window, keep it shut during smog peaks",
        how_to="Open windows wide for 20-30 minutes during the forecast's cleanest hour, not "
        "first thing in the morning. Keep them shut the rest of the day.",
        effort="easy",
        applies=lambda p, s, ctx: _smoggy(ctx),
        transform=lambda s, p, ctx: replace(
            s,
            airing_hour=best_start(ctx, F.AIRING_HOURS, earliest=8),
            ach_infiltration=s.ach_infiltration * F.ACH_TIMED_VENTILATION_FACTOR,
        ),
    ),
    ActionSpec(
        id="seal_gaps",
        category=ActionCategory.INDOOR,
        title="Weather-strip doors and windows",
        how_to="Put foam or rubber strips on window frames and a door snake at the bottom of "
        "doors. This blocks smog from leaking in.",
        effort="moderate",
        applies=lambda p, s, ctx: _smoggy(ctx),
        transform=lambda s, p, ctx: replace(
            s,
            ach_infiltration=s.ach_infiltration * F.ACH_SEALED_FACTOR,
            ach_flush=s.ach_flush * F.ACH_SEALED_FACTOR,
        ),
        cost_inr=F.COST_INR["weather_strip"],
    ),
    ActionSpec(
        id="bedroom_purifier",
        category=ActionCategory.INDOOR,
        title="Run your purifier in the bedroom with the door shut at night",
        how_to="You breathe about a third of your daily air while sleeping. A purifier is "
        "far more effective in a small closed room than in an open living area.",
        effort="easy",
        applies=lambda p, s, ctx: p.has_air_purifier and _smoggy(ctx),
        transform=lambda s, p, ctx: replace(s, purifier_cadr_bedroom=p.purifier_cadr_m3h),
        exclusive_group="bedroom_filter",
        assumptions=("The purifier runs in the living area by day and the bedroom at night.",),
    ),
    ActionSpec(
        id="diy_filter_fan",
        category=ActionCategory.INDOOR,
        title="Build a DIY filter fan for the bedroom",
        how_to="Strap a MERV-13 or HEPA-grade filter to the back of a box or table fan "
        "(Corsi-Rosenthal style). Run it at night with the door shut.",
        effort="moderate",
        applies=lambda p, s, ctx: not p.has_air_purifier and _smoggy(ctx),
        transform=lambda s, p, ctx: replace(s, purifier_cadr_bedroom=F.DIY_FILTER_FAN_CADR),
        cost_inr=F.COST_INR["diy_filter_fan"],
        exclusive_group="bedroom_filter",
        assumptions=("A DIY filter fan delivers about 300 m³/h of clean air.",),
    ),
    ActionSpec(
        id="buy_purifier",
        category=ActionCategory.INDOOR,
        title="Get a HEPA purifier for the main living area",
        how_to="Pick a true-HEPA purifier with a CADR of at least 300 m³/h and run it all day "
        "with the windows shut. Avoid ionisers and ozone generators.",
        effort="investment",
        applies=lambda p, s, ctx: not p.has_air_purifier and p.budget != "low" and _smoggy(ctx),
        transform=lambda s, p, ctx: replace(s, purifier_cadr_living=F.BUDGET_PURIFIER_CADR),
        cost_inr=F.COST_INR["budget_purifier"],
    ),
    ActionSpec(
        id="stop_incense_coils",
        category=ActionCategory.INDOOR,
        title="Replace incense and mosquito coils",
        how_to="Use mosquito nets, screens or plug-in repellents, and LED diyas or flowers for "
        "prayer. One coil can give off as much PM2.5 as about 100 cigarettes.",
        effort="easy",
        applies=lambda p, s, ctx: s.source("incense_or_coils") > 0,
        transform=lambda s, p, ctx: s.with_source("incense_or_coils", 0),
        cost_inr=F.COST_INR["mosquito_net"],
    ),
    ActionSpec(
        id="kitchen_exhaust",
        category=ActionCategory.INDOOR,
        title="Use an exhaust fan or chimney while cooking",
        how_to="Run the exhaust or chimney while you fry or make tadka, and for 10 minutes "
        "after. Keep lids on pans.",
        effort="moderate",
        applies=lambda p, s, ctx: s.cooking_fuel in ("lpg", "png") and not p.has_kitchen_exhaust,
        transform=lambda s, p, ctx: s.with_source(
            "cooking", s.source("cooking") * F.KITCHEN_EXHAUST_REMAINING
        ),
        cost_inr=F.COST_INR["kitchen_exhaust"],
    ),
    # --------------------------------------------------------------------- swaps
    ActionSpec(
        id="switch_to_metro",
        category=ActionCategory.SWAP,
        title="Switch your commute to metro or bus",
        how_to="Shared transit cuts emissions per person. Metro carriages are also cleaner "
        "inside than the open road.",
        effort="moderate",
        applies=_motorised_private,
        transform=lambda s, p, ctx: replace(
            s, commute_mode="metro", idle_minutes=0, mask_efficiency=0.0
        ),
        exclusive_group="commute_mode",
    ),
    ActionSpec(
        id="carpool",
        category=ActionCategory.SWAP,
        title="Carpool with a colleague or neighbour",
        how_to="Sharing the ride with one other person halves the emissions per person.",
        effort="moderate",
        applies=lambda p, s, ctx: _commuter(p, s, ctx) and s.commute_mode == "car",
        transform=lambda s, p, ctx: replace(s, car_occupancy=2),
        exclusive_group="commute_mode",
    ),
    ActionSpec(
        id="cycle_short_trips",
        category=ActionCategory.SWAP,
        title="Cycle or walk short commutes",
        how_to="For trips under 5 km, cycle on quieter streets away from main roads. Note: your "
        "own exposure may rise because you breathe harder.",
        effort="moderate",
        applies=lambda p, s, ctx: _motorised_private(p, s, ctx) and s.commute_km <= 5,
        transform=lambda s, p, ctx: replace(s, commute_mode="cycle", idle_minutes=0),
        exclusive_group="commute_mode",
    ),
    ActionSpec(
        id="wfh_one_day",
        category=ActionCategory.SWAP,
        title="Work from home one day a week in smog season",
        how_to="Agree on one remote day a week, ideally the day with the worst forecast.",
        effort="moderate",
        applies=_commuter,
        transform=lambda s, p, ctx: replace(
            s, commute_days_per_week=max(0.0, s.commute_days_per_week - 1)
        ),
    ),
    ActionSpec(
        id="engine_off_idling",
        category=ActionCategory.SWAP,
        title="Switch off the engine at signals longer than 30 seconds",
        how_to="Restarting a modern engine uses less fuel than idling for more than about "
        "10 seconds.",
        effort="easy",
        applies=lambda p, s, ctx: s.idle_minutes > 0,
        transform=lambda s, p, ctx: replace(s, idle_minutes=0),
        assumptions=("About 10 minutes of idling per commuting day.",),
    ),
    ActionSpec(
        id="clean_heating",
        category=ActionCategory.SWAP,
        title="Replace a coal, wood or kerosene heater with an electric one",
        how_to="An oil-filled radiator or fan heater adds no smoke indoors. Never sleep with "
        "an angithi burning: it also causes carbon-monoxide poisoning.",
        effort="investment",
        applies=lambda p, s, ctx: s.heating_fuel in ("coal_or_wood", "kerosene"),
        transform=lambda s, p, ctx: replace(s.with_source("heating", 0), heating_fuel="electric"),
        assumptions=("Electric heater: 5 kWh a night on India's grid (0.71 kg CO2/kWh).",),
    ),
    ActionSpec(
        id="clean_cooking",
        category=ActionCategory.SWAP,
        title="Move from a biomass chulha to LPG or induction",
        how_to="Use PMUY-subsidised LPG or an induction plate. A chulha fills the home with "
        "smoke every day.",
        effort="investment",
        applies=lambda p, s, ctx: s.cooking_fuel == "biomass",
        transform=lambda s, p, ctx: replace(
            s.with_source("cooking", F.SOURCE_MG_PER_DAY["gas_frying_no_exhaust"]),
            cooking_fuel="lpg",
        ),
    ),
    ActionSpec(
        id="stop_waste_burning",
        category=ActionCategory.SWAP,
        title="Compost leaves and hand over waste instead of burning it",
        how_to="Compost leaves and kitchen scraps, give dry waste to the municipal collector, "
        "and report open burning on your city's complaint app.",
        effort="easy",
        applies=lambda p, s, ctx: s.waste_kg_week > 0,
        transform=lambda s, p, ctx: replace(s, waste_kg_week=0.0),
        assumptions=("About 1 kg of waste or leaves burned per week.",),
    ),
)

SPECS_BY_ID = {a.id: a for a in ACTION_SPECS}
BASE_ASSUMPTIONS = (
    "Simulated in 15-minute steps for each family member's day: sleep, home, school, "
    "commute, work and exercise.",
    "Ranges cover tight to leaky homes and weaker to stronger indoor smoke sources.",
    "Screening-level estimates from published factors. Not medical advice.",
)


# ------------------------------------------------------------------------ impact maths


class _Evaluator:
    """Caches baseline simulations so many actions can be scored cheaply."""

    def __init__(self, profile: HouseholdProfile, report: AirReport) -> None:
        self.profile = profile
        self.ctx = DayContext.from_hourly(report.hourly)
        self.base = baseline_scenario(profile)
        self.base_runs = {k: simulate(self.base, self.ctx, p) for k, p in PARAM_SETS.items()}
        self.base_emissions = annual_emissions(self.base)

    def impact(
        self, new: Scenario, cost: int, notes: Sequence[str]
    ) -> tuple[Impact, BaselineExposure]:
        pcts: dict[str, float] = {}
        after_central: BaselineExposure | None = None
        for name, params in PARAM_SETS.items():
            b = self.base_runs[name]
            a = simulate(new, self.ctx, params)
            pcts[name] = _pct(b.daily_dose_ug, a.daily_dose_ug)
            if name == "central":
                after_central = a
        assert after_central is not None
        b = self.base_runs["central"]
        pm_b, co2_b = self.base_emissions
        pm_a, co2_a = annual_emissions(new)
        members = {
            mb.role: round(_pct(mb.daily_dose_ug, ma.daily_dose_ug), 1)
            for mb, ma in zip(b.members, after_central.members, strict=True)
        }
        impact = Impact(
            exposure_reduction_pct=round(pcts["central"], 1),
            exposure_reduction_range=(round(min(pcts.values()), 1), round(max(pcts.values()), 1)),
            member_reductions=members,
            daily_dose_avoided_ug=round(b.daily_dose_ug - after_central.daily_dose_ug, 1),
            cigarettes_avoided_per_day=round(
                b.cigarettes_per_day - after_central.cigarettes_per_day, 2
            ),
            pm25_emissions_avoided_g_per_year=round(pm_b - pm_a, 1),
            co2_avoided_kg_per_year=round(co2_b - co2_a, 1),
            one_time_cost_inr=cost,
            assumptions=list(notes),
        )
        return impact, after_central


def _pct(before: float, after: float) -> float:
    return (before - after) / before * 100 if before else 0.0


def _has_benefit(i: Impact) -> bool:
    return (
        i.exposure_reduction_pct > 0.2
        or i.co2_avoided_kg_per_year > 1
        or i.pm25_emissions_avoided_g_per_year > 1
    )


def _rank_key(a: Action) -> tuple[int, float]:
    order = list(ActionCategory).index(a.category)
    i = a.impact
    score = i.exposure_reduction_pct + i.co2_avoided_kg_per_year / 20
    score += i.pm25_emissions_avoided_g_per_year / 50
    return order, -score


def recommend_actions(profile: HouseholdProfile, report: AirReport) -> list[Action]:
    """Applicable actions with their own impact, best first within each category."""
    ev = _Evaluator(profile, report)
    actions: list[Action] = []
    for spec in ACTION_SPECS:
        if not spec.applies(profile, ev.base, ev.ctx):
            continue
        new = spec.transform(ev.base, profile, ev.ctx)
        impact, _ = ev.impact(new, spec.cost_inr, spec.assumptions)
        if not _has_benefit(impact):
            continue
        actions.append(
            Action(
                id=spec.id,
                category=spec.category,
                title=spec.title,
                how_to=spec.how_to,
                effort=spec.effort,  # type: ignore[arg-type]
                impact=impact,
            )
        )
    return sorted(actions, key=_rank_key)


def baseline_exposure(profile: HouseholdProfile, report: AirReport) -> BaselineExposure:
    return simulate(baseline_scenario(profile), DayContext.from_hourly(report.hourly))


def combine_actions(
    profile: HouseholdProfile, report: AirReport, action_ids: Sequence[str]
) -> CombinedImpact:
    """Apply several actions together; at most one per exclusive group (first wins)."""
    ev = _Evaluator(profile, report)
    scenario = ev.base
    used_groups: set[str] = set()
    applied: list[str] = []
    cost = 0
    notes = list(BASE_ASSUMPTIONS)
    for aid in dict.fromkeys(action_ids):
        spec = SPECS_BY_ID.get(aid)
        if spec is None or not spec.applies(profile, ev.base, ev.ctx):
            continue
        if spec.exclusive_group:
            if spec.exclusive_group in used_groups:
                continue
            used_groups.add(spec.exclusive_group)
        scenario = spec.transform(scenario, profile, ev.ctx)
        applied.append(aid)
        cost += spec.cost_inr
        notes.extend(spec.assumptions)
    impact, after = ev.impact(scenario, cost, notes)
    return CombinedImpact(
        action_ids=applied, baseline=ev.base_runs["central"], after=after, impact=impact
    )
