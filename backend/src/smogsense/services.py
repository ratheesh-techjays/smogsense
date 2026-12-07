"""Glue between providers and the impact engine: builds the AirReport for a location."""

from statistics import fmean

from smogsense.impact.aqi import cigarettes_per_day, classify, find_window, india_label, is_stagnant
from smogsense.models import AirReport, Location
from smogsense.providers import get_provider


async def build_report(location: Location) -> AirReport:
    provider = get_provider()
    raw = await provider.conditions(location.latitude, location.longitude)
    pm25_mean = fmean(p.pm25 for p in raw.hourly)
    pm10_values = [p.pm10 for p in raw.hourly if p.pm10 is not None]
    pm10_mean = fmean(pm10_values) if pm10_values else None
    return AirReport(
        location=location,
        source=provider.name,
        observed_at=raw.observed_at,
        current_pm25=round(raw.current_pm25, 1),
        current_pm10=raw.current_pm10,
        current_no2=raw.current_no2,
        temperature_c=raw.temperature_c,
        wind_kmh=raw.wind_kmh,
        category=classify(raw.current_pm25, raw.current_pm10),
        cigarettes_per_day=cigarettes_per_day(pm25_mean),
        hourly=raw.hourly,
        best_outdoor_window=find_window(raw.hourly, "outdoor_activity", 2),
        best_ventilation_window=find_window(raw.hourly, "ventilation", 1),
        worst_window=find_window(raw.hourly, "avoid", 3),
        stagnant_air=is_stagnant(raw.hourly),
        pm25_24h_mean=round(pm25_mean, 1),
        india_24h_label=india_label(pm25_mean, pm10_mean),
        stale=raw.stale,
    )
