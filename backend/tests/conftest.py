import os

import pytest

# Tests never call Gemini: force the rule-based path regardless of the developer's .env.
os.environ["GOOGLE_API_KEY"] = ""

from smogsense.impact.aqi import classify_pm25, find_window  # noqa: E402
from smogsense.models import AirReport, HourlyPoint, Location  # noqa: E402

# A typical Delhi winter day: dirty night/morning, clean early afternoon.
WINTER_DAY = {
    0: 180, 1: 185, 2: 190, 3: 188, 4: 185, 5: 190, 6: 210, 7: 240, 8: 250, 9: 230,
    10: 190, 11: 150, 12: 110, 13: 90, 14: 85, 15: 95, 16: 120, 17: 150, 18: 190,
    19: 220, 20: 230, 21: 225, 22: 210, 23: 195,
}  # fmt: skip


def make_report(pm_by_hour: dict[int, float] | None = None, wind: float = 4.0) -> AirReport:
    pm = pm_by_hour or WINTER_DAY
    hourly = [
        HourlyPoint(time=f"2026-12-07T{h:02d}:00", hour=h, pm25=v, wind_kmh=wind, temperature_c=12)
        for h, v in sorted(pm.items())
    ]
    cur = hourly[0].pm25
    return AirReport(
        location=Location(name="Delhi", latitude=28.61, longitude=77.21),
        source="test",
        observed_at=hourly[0].time,
        current_pm25=cur,
        current_pm10=None,
        current_no2=None,
        temperature_c=12,
        wind_kmh=wind,
        category=classify_pm25(cur),
        cigarettes_per_day=round(cur / 22, 1),
        hourly=hourly,
        best_outdoor_window=find_window(hourly, "outdoor_activity", 2),
        best_ventilation_window=find_window(hourly, "ventilation", 1),
        worst_window=find_window(hourly, "avoid", 3),
        stagnant_air=wind < 6,
        pm25_24h_mean=round(sum(p.pm25 for p in hourly) / len(hourly), 1),
        india_24h_label=classify_pm25(sum(p.pm25 for p in hourly) / len(hourly)).india_label,
    )


@pytest.fixture
def winter_report() -> AirReport:
    return make_report()


@pytest.fixture
def clean_report() -> AirReport:
    return make_report({h: 8.0 for h in range(24)}, wind=15)
