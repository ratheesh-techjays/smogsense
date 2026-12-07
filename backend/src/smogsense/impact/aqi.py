"""AQI classification and clean/dirty time-window detection from an hourly forecast."""

from collections.abc import Sequence

from smogsense.impact.factors import CIGARETTE_EQUIV_UG_M3
from smogsense.models import AqiCategory, HourlyPoint, TimeWindow

# US EPA PM2.5 breakpoints (2024 revision): (C_low, C_high, I_low, I_high, label)
_US_BREAKPOINTS = [
    (0.0, 9.0, 0, 50, "Good"),
    (9.1, 35.4, 51, 100, "Moderate"),
    (35.5, 55.4, 101, 150, "Unhealthy for sensitive groups"),
    (55.5, 125.4, 151, 200, "Unhealthy"),
    (125.5, 225.4, 201, 300, "Very unhealthy"),
    (225.5, 325.4, 301, 500, "Hazardous"),
]
# US EPA PM10 breakpoints
_US_PM10_BREAKPOINTS = [
    (0, 54, 0, 50),
    (55, 154, 51, 100),
    (155, 254, 101, 150),
    (255, 354, 151, 200),
    (355, 424, 201, 300),
    (425, 604, 301, 500),
]
_US_LABELS = [b[4] for b in _US_BREAKPOINTS]
# India CPCB NAQI PM10 (24-h) bands, upper bounds µg/m³.
_INDIA_PM10_BANDS = [50, 100, 250, 350, 430, float("inf")]
# India CPCB NAQI PM2.5 (24-h) bands, upper bounds µg/m³.
_INDIA_BANDS = [
    (30, "Good"),
    (60, "Satisfactory"),
    (90, "Moderately polluted"),
    (120, "Poor"),
    (250, "Very poor"),
    (float("inf"), "Severe"),
]

WAKING_HOURS = range(6, 22)
STAGNANT_WIND_KMH = 6.0


def _sub_index(c: float, table: list) -> tuple[int, int]:
    """(AQI sub-index, level 0..5) using linear interpolation within the band."""
    for level, row in enumerate(table):
        c_lo, c_hi, i_lo, i_hi = row[:4]
        if c <= c_hi:
            return round((i_hi - i_lo) / (c_hi - c_lo) * (max(c, c_lo) - c_lo) + i_lo), level
    return 500, 5


def _india_level(pm25: float, pm10: float | None) -> int:
    lvl = next(i for i, (upper, _) in enumerate(_INDIA_BANDS) if pm25 <= upper)
    if pm10 is not None:
        lvl = max(lvl, next(i for i, upper in enumerate(_INDIA_PM10_BANDS) if pm10 <= upper))
    return lvl


def india_label(pm25: float, pm10: float | None = None) -> str:
    """India NAQI band: the worse of the PM2.5 and PM10 sub-indices."""
    return _INDIA_BANDS[_india_level(max(0.0, pm25), pm10)][1]


def classify(pm25: float, pm10: float | None = None) -> AqiCategory:
    """US AQI = max of the PM2.5 and PM10 sub-indices (EPA method), plus the India band."""
    c25 = max(0.0, round(pm25, 1))
    aqi, level = _sub_index(c25, _US_BREAKPOINTS)
    dominant = "pm25"
    if pm10 is not None:
        a10, l10 = _sub_index(max(0.0, round(pm10)), _US_PM10_BREAKPOINTS)
        if a10 > aqi:
            aqi, level, dominant = a10, l10, "pm10"
    return AqiCategory(
        aqi=aqi,
        label=_US_LABELS[level],
        level=level,
        india_label=india_label(c25, pm10),
        dominant_pollutant=dominant,  # type: ignore[arg-type]
    )


def classify_pm25(pm25: float) -> AqiCategory:
    c = max(0.0, round(pm25, 1))
    aqi, label, level = 500, "Hazardous", 5
    for level_idx, (c_lo, c_hi, i_lo, i_hi, name) in enumerate(_US_BREAKPOINTS):
        if c <= c_hi:
            aqi = round((i_hi - i_lo) / (c_hi - c_lo) * (max(c, c_lo) - c_lo) + i_lo)
            label, level = name, level_idx
            break
    india = next(name for upper, name in _INDIA_BANDS if c <= upper)
    return AqiCategory(aqi=aqi, label=label, level=level, india_label=india)


def cigarettes_per_day(pm25: float) -> float:
    return round(pm25 / CIGARETTE_EQUIV_UG_M3, 1)


def _window(points: Sequence[HourlyPoint], length: int, pick_min: bool) -> list[HourlyPoint]:
    best: list[HourlyPoint] = []
    best_mean: float | None = None
    for i in range(len(points) - length + 1):
        run = points[i : i + length]
        # must be consecutive clock hours
        if any((run[j + 1].hour - run[j].hour) % 24 != 1 for j in range(length - 1)):
            continue
        mean = sum(p.pm25 for p in run) / length
        if best_mean is None or (mean < best_mean if pick_min else mean > best_mean):
            best, best_mean = list(run), mean
    return best


def find_window(hourly: Sequence[HourlyPoint], purpose: str, length: int = 2) -> TimeWindow | None:
    """Cleanest (or dirtiest, for 'avoid') consecutive waking-hours window in the forecast."""
    waking = [p for p in hourly if p.hour in WAKING_HOURS]
    run = _window(waking, length, pick_min=purpose != "avoid")
    if not run:
        return None
    return TimeWindow(
        start_hour=run[0].hour,
        end_hour=(run[-1].hour + 1) % 24,
        mean_pm25=round(sum(p.pm25 for p in run) / len(run), 1),
        purpose=purpose,  # type: ignore[arg-type]
    )


def is_stagnant(hourly: Sequence[HourlyPoint]) -> bool:
    winds = [p.wind_kmh for p in hourly[:12] if p.wind_kmh is not None]
    return bool(winds) and sum(winds) / len(winds) < STAGNANT_WIND_KMH
