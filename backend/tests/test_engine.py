from dataclasses import replace

import pytest

from smogsense.impact import factors as F
from smogsense.impact.engine import (
    ACTION_SPECS,
    DayContext,
    annual_emissions,
    baseline_exposure,
    baseline_scenario,
    combine_actions,
    member_plans,
    recommend_actions,
    simulate,
)
from smogsense.models import HouseholdProfile


def ids(actions):
    return {a.id for a in actions}


def by_id(actions, aid):
    return next(a for a in actions if a.id == aid)


def test_action_ids_unique():
    all_ids = [a.id for a in ACTION_SPECS]
    assert len(all_ids) == len(set(all_ids))


def test_baseline_is_sane(winter_report):
    b = baseline_exposure(HouseholdProfile(), winter_report)
    assert b.daily_dose_ug > 0
    assert 0 < b.indoor_outdoor_ratio < 1
    assert len(b.indoor_hourly) == 24
    assert b.cigarettes_per_day == pytest.approx(b.effective_pm25 / 22, abs=0.01)


def test_clean_air_gives_low_exposure(clean_report):
    b = baseline_exposure(HouseholdProfile(cooking_fuel="induction"), clean_report)
    assert b.cigarettes_per_day < 0.5
    assert b.indoor_outdoor_ratio < 1


def test_members_follow_household(winter_report):
    p = HouseholdProfile(adults=2, commuting_adults=1, children=2, elderly=1)
    roles = {m.role: m.count for m in baseline_exposure(p, winter_report).members}
    assert roles == {"commuter": 1, "home_adult": 1, "child": 2, "elderly": 1}


def test_wfh_household_has_no_commuter(winter_report):
    p = HouseholdProfile(commute_mode="wfh", adults=2, commuting_adults=2)
    roles = {m.role: m.count for m in baseline_exposure(p, winter_report).members}
    assert roles == {"home_adult": 2}


def test_household_average_is_person_weighted(winter_report):
    b = baseline_exposure(HouseholdProfile(adults=1, children=3), winter_report)
    people = sum(m.count for m in b.members)
    avg = sum(m.effective_pm25 * m.count for m in b.members) / people
    assert b.effective_pm25 == pytest.approx(avg, abs=0.1)


def test_purifier_owner_breathes_less(winter_report):
    without = baseline_exposure(HouseholdProfile(), winter_report)
    with_p = baseline_exposure(HouseholdProfile(has_air_purifier=True), winter_report)
    assert with_p.daily_dose_ug < without.daily_dose_ug * 0.7


def test_indoor_sources_show_up_at_the_right_time(winter_report):
    b = baseline_exposure(HouseholdProfile(heating_fuel="coal_or_wood"), winter_report)
    # angithi burns 19:00-24:00: evening indoor air far dirtier than mid-afternoon
    assert b.indoor_hourly[21] > 2 * b.indoor_hourly[15]
    assert b.indoor_outdoor_ratio > 1


def test_every_recommended_action_has_a_benefit(winter_report):
    profile = HouseholdProfile(
        burns_incense_or_coils=True,
        burns_waste_or_leaves=True,
        heating_fuel="coal_or_wood",
        commute_mode="car",
        children=1,
        elderly=1,
    )
    for a in recommend_actions(profile, winter_report):
        i = a.impact
        assert (
            i.exposure_reduction_pct > 0
            or i.co2_avoided_kg_per_year > 0
            or i.pm25_emissions_avoided_g_per_year > 0
        ), a.id


def test_ranges_bracket_the_central_estimate(winter_report):
    p = HouseholdProfile(children=1, burns_incense_or_coils=True)
    for a in recommend_actions(p, winter_report):
        lo, hi = a.impact.exposure_reduction_range
        assert lo <= a.impact.exposure_reduction_pct <= hi, a.id


def test_profile_drives_applicability(winter_report):
    wfh = recommend_actions(HouseholdProfile(commute_mode="wfh"), winter_report)
    assert not ids(wfh) & {"n95_commute", "switch_to_metro", "wfh_one_day", "shift_commute"}

    owner = recommend_actions(HouseholdProfile(has_air_purifier=True), winter_report)
    assert "bedroom_purifier" in ids(owner)
    assert not ids(owner) & {"diy_filter_fan", "buy_purifier"}

    tight = recommend_actions(HouseholdProfile(budget="low"), winter_report)
    assert "buy_purifier" not in ids(tight)
    assert "diy_filter_fan" in ids(tight)

    no_kids = recommend_actions(HouseholdProfile(children=0, elderly=0), winter_report)
    assert not ids(no_kids) & {"shift_kids_play", "kids_play_indoors", "shift_elderly_walk"}


def test_member_specific_actions_help_that_member(winter_report):
    p = HouseholdProfile(children=1, elderly=1, child_play_hour=18, elderly_walk_hour=7)
    acts = recommend_actions(p, winter_report)
    kids = by_id(acts, "kids_play_indoors")
    assert kids.impact.member_reductions["child"] > 0
    assert kids.impact.member_reductions["commuter"] == 0
    walk = by_id(acts, "elderly_walk_indoors")
    assert walk.impact.member_reductions["elderly"] > 0


def test_clean_day_has_no_smog_only_actions(clean_report):
    got = ids(recommend_actions(HouseholdProfile(children=1, elderly=1), clean_report))
    assert not got & {
        "timed_ventilation",
        "seal_gaps",
        "exercise_indoors",
        "shift_exercise",
        "kids_play_indoors",
        "diy_filter_fan",
        "buy_purifier",
    }


def test_timed_ventilation_moves_airing_to_clean_hours(winter_report):
    p = HouseholdProfile(window_opening_hour=8)  # 08:00 is near the worst hour
    a = by_id(recommend_actions(p, winter_report), "timed_ventilation")
    assert a.impact.exposure_reduction_pct > 1


def test_stopping_coal_heater_is_large(winter_report):
    p = HouseholdProfile(heating_fuel="coal_or_wood")
    a = by_id(recommend_actions(p, winter_report), "clean_heating")
    assert a.impact.exposure_reduction_pct > 30
    assert a.impact.pm25_emissions_avoided_g_per_year == pytest.approx(
        F.COAL_HEATING_KG_PER_NIGHT * F.WINTER_DAYS * F.COAL_PM25_G_PER_KG
    )


def test_metro_switch_cuts_emissions(winter_report):
    p = HouseholdProfile(commute_mode="car", commute_km_one_way=10)
    a = by_id(recommend_actions(p, winter_report), "switch_to_metro")
    km = 2 * 10 * F.WORK_DAYS_PER_YEAR
    idle = F.IDLE_MINUTES_PER_DAY / 60 * 0.6 * F.PETROL_CO2_KG_PER_L * F.WORK_DAYS_PER_YEAR
    expected = km * (160 - 25) / 1000 + idle
    assert a.impact.co2_avoided_kg_per_year == pytest.approx(expected, rel=0.01)


def test_cycling_is_honest_about_higher_personal_dose(winter_report):
    p = HouseholdProfile(commute_mode="two_wheeler", commute_km_one_way=4)
    combined = combine_actions(p, winter_report, ["cycle_short_trips"])
    assert combined.impact.co2_avoided_kg_per_year > 0
    assert combined.impact.member_reductions["commuter"] < 5


def test_combined_respects_exclusive_groups(winter_report):
    p = HouseholdProfile(commute_mode="car", commute_km_one_way=4)
    combined = combine_actions(
        p, winter_report, ["switch_to_metro", "carpool", "cycle_short_trips"]
    )
    assert combined.action_ids == ["switch_to_metro"]


def test_combined_ignores_unknown_and_duplicate_ids(winter_report):
    combined = combine_actions(
        HouseholdProfile(), winter_report, ["timed_ventilation", "timed_ventilation", "nope"]
    )
    assert combined.action_ids == ["timed_ventilation"]


def test_combined_is_not_a_naive_sum(winter_report):
    p = HouseholdProfile(burns_incense_or_coils=True, children=1)
    actions = recommend_actions(p, winter_report)
    combined = combine_actions(p, winter_report, [a.id for a in actions])
    naive = sum(a.impact.exposure_reduction_pct for a in actions)
    assert 0 < combined.impact.exposure_reduction_pct < 100
    assert combined.impact.exposure_reduction_pct <= naive
    assert combined.after.daily_dose_ug < combined.baseline.daily_dose_ug


def test_wfh_day_weighting(winter_report):
    ctx = DayContext.from_hourly(winter_report.hourly)
    s = baseline_scenario(HouseholdProfile())
    full, four = simulate(s, ctx), simulate(replace(s, commute_days_per_week=4), ctx)
    assert four.daily_dose_ug != full.daily_dose_ug
    pm5, co5 = annual_emissions(s)
    pm4, co4 = annual_emissions(replace(s, commute_days_per_week=4))
    assert co4 == pytest.approx(co5 * 0.8)
    assert pm4 == pytest.approx(pm5 * 0.8)


def test_commuter_plan_has_two_commute_legs():
    s = baseline_scenario(HouseholdProfile(commute_km_one_way=10, commute_departure_hour=9))
    work_day, home_day = member_plans(s)[0]
    legs = [seg for seg in work_day.segments if seg.env == "commute"]
    assert [round(seg.start, 2) for seg in legs] == [9, 18]
    assert home_day is not None
    assert not any(seg.env == "commute" for seg in home_day.segments)
