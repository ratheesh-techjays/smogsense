"""Function tools exposed to the ADK chat agent.

The household profile and home location live in session state, so the model never has to
re-type them (and cannot tamper with them).
"""

from google.adk.tools import ToolContext

from smogsense.impact.aqi import find_window
from smogsense.impact.engine import SPECS_BY_ID, combine_actions, recommend_actions
from smogsense.models import AirReport, HouseholdProfile, Location
from smogsense.providers import ProviderError, get_provider
from smogsense.services import build_report

PURPOSES = {"outdoor_activity", "ventilation"}


def _profile(ctx: ToolContext) -> HouseholdProfile:
    return HouseholdProfile.model_validate(ctx.state.get("profile", {}))


def _home(ctx: ToolContext) -> Location:
    return Location.model_validate(ctx.state["location"])


async def _report_for(place: str | None, ctx: ToolContext) -> AirReport:
    if place and place.strip().lower() != _home(ctx).name.lower():
        matches = await get_provider().geocode(place.strip()[:80], limit=1)
        if not matches:
            raise ProviderError(f"Could not find a place called '{place}'.")
        return await build_report(matches[0])
    return await build_report(_home(ctx))


def _summary(r: AirReport) -> dict:
    return {
        "place": r.location.name,
        "observed_at": r.observed_at,
        "pm25_ug_m3": r.current_pm25,
        "us_aqi": r.category.aqi,
        "category": r.category.label,
        "india_category": r.category.india_label,
        "cigarettes_per_day_equivalent": r.cigarettes_per_day,
        "temperature_c": r.temperature_c,
        "wind_kmh": r.wind_kmh,
        "stagnant_air": r.stagnant_air,
        "cleanest_2h_window": r.best_outdoor_window.model_dump() if r.best_outdoor_window else None,
        "worst_3h_window": r.worst_window.model_dump() if r.worst_window else None,
        "next_24h_pm25_by_hour": {p.time[11:16]: p.pm25 for p in r.hourly},
        "source": r.source,
    }


async def get_air_quality(tool_context: ToolContext, place: str = "") -> dict:
    """Current air quality and 24-hour PM2.5 forecast.

    Args:
        place: Optional city or locality name. Leave empty for the user's home location.
    """
    try:
        return _summary(await _report_for(place or None, tool_context))
    except ProviderError as exc:
        return {"error": str(exc)}


async def best_time_window(
    tool_context: ToolContext, purpose: str = "outdoor_activity", duration_hours: int = 1
) -> dict:
    """Find the cleanest window in the next 24 hours (between 06:00 and 22:00).

    Args:
        purpose: 'outdoor_activity' (exercise, play, errands) or 'ventilation' (opening windows).
        duration_hours: Length of the window in hours, 1-4.
    """
    purpose = purpose if purpose in PURPOSES else "outdoor_activity"
    try:
        report = await _report_for(None, tool_context)
    except ProviderError as exc:
        return {"error": str(exc)}
    window = find_window(report.hourly, purpose, max(1, min(4, int(duration_hours))))
    worst = report.worst_window
    return {
        "best_window": window.model_dump() if window else None,
        "avoid_window": worst.model_dump() if worst else None,
        "current_pm25": report.current_pm25,
    }


async def list_actions(tool_context: ToolContext) -> dict:
    """Actions that apply to this household today, each with its own modelled impact."""
    try:
        report = await _report_for(None, tool_context)
    except ProviderError as exc:
        return {"error": str(exc)}
    actions = recommend_actions(_profile(tool_context), report)
    return {
        "actions": [
            {
                "id": a.id,
                "category": a.category.value,
                "title": a.title,
                "effort": a.effort,
                "exposure_reduction_pct": a.impact.exposure_reduction_pct,
                "cigarettes_avoided_per_day": a.impact.cigarettes_avoided_per_day,
                "co2_avoided_kg_per_year": a.impact.co2_avoided_kg_per_year,
                "pm25_emissions_avoided_g_per_year": a.impact.pm25_emissions_avoided_g_per_year,
                "one_time_cost_inr": a.impact.one_time_cost_inr,
            }
            for a in actions
        ]
    }


async def estimate_impact(tool_context: ToolContext, action_ids: list[str]) -> dict:
    """Combined impact of doing several actions together (no double counting).

    Args:
        action_ids: Action ids from list_actions.
    """
    ids = [a for a in action_ids if a in SPECS_BY_ID][:20]
    if not ids:
        return {"error": "No valid action ids. Call list_actions first."}
    try:
        report = await _report_for(None, tool_context)
    except ProviderError as exc:
        return {"error": str(exc)}
    return combine_actions(_profile(tool_context), report, ids).model_dump()


ASSISTANT_TOOLS = [get_air_quality, best_time_window, list_actions, estimate_impact]
