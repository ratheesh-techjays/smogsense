"""Rule-based plan narrative, used when Gemini is not configured or unavailable.

Keeps the app fully useful offline: the numbers still come from the impact engine.
"""

from smogsense.models import (
    Action,
    AirReport,
    BaselineExposure,
    HouseholdProfile,
    PlanNarrative,
    TimelineItem,
)


def _hh(hour: int) -> str:
    return f"{hour % 24:02d}:00"


def rules_narrative(
    report: AirReport, profile: HouseholdProfile, baseline: BaselineExposure, actions: list[Action]
) -> PlanNarrative:
    cat = report.category
    headline = (
        f"Air in {report.location.name} is '{cat.label}' right now (AQI {cat.aqi}). "
        f"Over the next 24 hours PM2.5 averages {report.pm25_24h_mean} µg/m³, like smoking "
        f"{report.cigarettes_per_day} cigarettes a day."
    )
    sensitive = []
    if profile.children:
        sensitive.append("children")
    if profile.elderly:
        sensitive.append("elderly members")
    if profile.respiratory_condition:
        sensitive.append("anyone with asthma or heart/lung disease")
    if profile.pregnant:
        sensitive.append("the expecting mother")
    if sensitive:
        health_note = (
            f"Keep {', '.join(sensitive)} indoors during the worst hours. Keep inhalers and "
            "medicines handy, and seek care for breathlessness or chest pain."
        )
    else:
        health_note = "Healthy adults can do light outdoor activity in the cleanest window."

    timeline: list[TimelineItem] = []
    if report.worst_window:
        w = report.worst_window
        timeline.append(
            TimelineItem(
                time=f"{_hh(w.start_hour)}-{_hh(w.end_hour)}",
                activity="Keep windows shut and avoid outdoor exertion",
                reason=f"Worst forecast hours (around {w.mean_pm25} µg/m³).",
            )
        )
    if report.best_ventilation_window:
        w = report.best_ventilation_window
        timeline.append(
            TimelineItem(
                time=_hh(w.start_hour),
                activity="Open windows for 15-20 minutes",
                reason=f"Cleanest hour of the day ({w.mean_pm25} µg/m³) flushes out indoor air.",
            )
        )
    if report.best_outdoor_window and profile.outdoor_exercise_minutes:
        w = report.best_outdoor_window
        timeline.append(
            TimelineItem(
                time=f"{_hh(w.start_hour)}-{_hh(w.end_hour)}",
                activity="Outdoor exercise or children's play",
                reason=f"Lowest PM2.5 window ({w.mean_pm25} µg/m³).",
            )
        )
    timeline.append(
        TimelineItem(
            time="22:00",
            activity="Close the bedroom door and run your purifier or filter fan",
            reason="You breathe about a third of your daily air while sleeping.",
        )
    )

    timeline.sort(key=lambda t: t.time)
    return PlanNarrative(
        headline=headline,
        health_note=health_note,
        timeline=timeline,
        priority_action_ids=[a.id for a in pick_priorities(actions)],
        action_explanations={a.id: explain_action(a) for a in actions},
        community_tip=COMMUNITY_TIP,
    )


COMMUNITY_TIP = (
    "Ask your RWA to stop leaf burning, set up a shared compost pit and share a WhatsApp "
    "air-quality alert each morning."
)
_ROLE_NAMES = {
    "commuter": "the working adult",
    "home_adult": "the adult at home",
    "child": "your child",
    "elderly": "your elderly family member",
}


def _priority_score(a: Action) -> float:
    i = a.impact
    score = i.exposure_reduction_pct + i.co2_avoided_kg_per_year / 15
    score += i.pm25_emissions_avoided_g_per_year / 40
    if a.effort == "investment":
        score *= 0.6
    if a.effort == "easy":
        score *= 1.2
    return score


def pick_priorities(actions: list[Action], n: int = 5) -> list[Action]:
    """Highest-impact picks across categories, favouring easy wins, one purifier upgrade."""
    ranked = sorted(actions, key=_priority_score, reverse=True)
    out: list[Action] = []
    for a in ranked:
        if a.id == "buy_purifier" and any(x.id == "diy_filter_fan" for x in out):
            continue
        if a.id == "diy_filter_fan" and any(x.id == "buy_purifier" for x in out):
            continue
        out.append(a)
        if len(out) == n:
            break
    return out


def explain_action(a: Action) -> str:
    i = a.impact
    parts: list[str] = []
    if i.exposure_reduction_pct > 0.2:
        lo, hi = i.exposure_reduction_range
        parts.append(
            f"Cuts your household's daily PM2.5 dose by {i.exposure_reduction_pct}% "
            f"(range {lo}-{hi}%)"
        )
        if i.member_reductions:
            role, pct = max(i.member_reductions.items(), key=lambda kv: kv[1])
            if pct > i.exposure_reduction_pct + 1:
                parts.append(f"and helps {_ROLE_NAMES.get(role, role)} most ({pct}%)")
    if i.co2_avoided_kg_per_year > 1 or i.pm25_emissions_avoided_g_per_year > 1:
        parts.append(
            f"{'and avoids' if parts else 'Avoids'} {i.co2_avoided_kg_per_year} kg CO2 and "
            f"{i.pm25_emissions_avoided_g_per_year} g PM2.5 a year"
        )
    return " ".join(parts) + "." if parts else a.how_to
