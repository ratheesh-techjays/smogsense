import pytest

from smogsense.impact.aqi import (
    cigarettes_per_day,
    classify,
    classify_pm25,
    find_window,
    india_label,
    is_stagnant,
)
from smogsense.models import HourlyPoint


@pytest.mark.parametrize(
    ("pm25", "aqi", "level", "india"),
    [
        (0, 0, 0, "Good"),
        (9.0, 50, 0, "Good"),
        (35.4, 100, 1, "Satisfactory"),
        (55.4, 150, 2, "Satisfactory"),
        (125.4, 200, 3, "Very poor"),
        (225.4, 300, 4, "Very poor"),
        (300, 449, 5, "Severe"),
        (900, 500, 5, "Severe"),
    ],
)
def test_classify_breakpoints(pm25, aqi, level, india):
    cat = classify_pm25(pm25)
    assert (cat.aqi, cat.level, cat.india_label) == (aqi, level, india)


def test_cigarette_equivalence():
    assert cigarettes_per_day(22) == 1.0
    assert cigarettes_per_day(220) == 10.0


def _points(values: dict[int, float]) -> list[HourlyPoint]:
    return [HourlyPoint(time="", hour=h, pm25=v) for h, v in values.items()]


def test_find_window_picks_cleanest_waking_hours(winter_report):
    best = find_window(winter_report.hourly, "outdoor_activity", 2)
    assert best is not None
    assert (best.start_hour, best.end_hour) == (13, 15)


def test_find_window_ignores_night_hours():
    pts = _points({h: (1.0 if h == 3 else 100.0 + h) for h in range(24)})
    best = find_window(pts, "outdoor_activity", 1)
    assert best is not None and best.start_hour == 6


def test_worst_window(winter_report):
    worst = find_window(winter_report.hourly, "avoid", 3)
    assert worst is not None and worst.start_hour == 7


def test_window_requires_consecutive_hours():
    pts = _points({6: 10, 9: 10, 12: 50, 13: 50})
    best = find_window(pts, "outdoor_activity", 2)
    assert best is not None and best.start_hour == 12


def test_stagnant():
    assert is_stagnant([HourlyPoint(time="", hour=0, pm25=1, wind_kmh=3)])
    assert not is_stagnant([HourlyPoint(time="", hour=0, pm25=1, wind_kmh=12)])
    assert not is_stagnant([HourlyPoint(time="", hour=0, pm25=1)])


def test_pm10_can_dominate_the_aqi():
    cat = classify(pm25=20, pm10=300)  # dust storm: coarse particles drive the index
    assert cat.dominant_pollutant == "pm10"
    assert cat.aqi == 173
    assert classify(pm25=150, pm10=100).dominant_pollutant == "pm25"


def test_india_band_uses_worst_pollutant():
    assert india_label(25) == "Good"
    assert india_label(25, pm10=280) == "Poor"
    assert india_label(300) == "Severe"
