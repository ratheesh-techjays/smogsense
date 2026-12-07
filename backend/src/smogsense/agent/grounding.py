"""Numeric grounding check for LLM output.

Every number Gemini writes must be traceable to the data it was given: the air report,
the household's exposure, or the action impacts. Sentences that cite unknown numbers are
replaced with deterministic text, so a hallucinated "cuts exposure by 80%" never reaches
a family.
"""

import re
from collections.abc import Iterable

from smogsense.models import Action, AirReport, BaselineExposure, HouseholdProfile

_NUMBER = re.compile(r"(?<![\w.])[-−]?\d+(?:[.,]\d+)*(?:\.\d+)?")

# Small integers are everyday language ("2 children", "15-20 minutes", "3 times").
_ALWAYS_OK_MAX = 30


def _walk(value: object) -> Iterable[float]:
    if isinstance(value, bool):
        return
    if isinstance(value, int | float):
        yield float(value)
    elif isinstance(value, dict):
        for v in value.values():
            yield from _walk(v)
    elif isinstance(value, list | tuple):
        for v in value:
            yield from _walk(v)


def allowed_numbers(
    report: AirReport,
    baseline: BaselineExposure,
    actions: list[Action],
    profile: HouseholdProfile,
) -> set[float]:
    values: set[float] = set()
    for source in (
        report.model_dump(exclude={"location"}),
        baseline.model_dump(),
        [a.impact.model_dump() for a in actions],
        profile.model_dump(),
    ):
        values.update(_walk(source))
    # derived forms the model may legitimately use
    extra = set()
    for v in values:
        extra.update({round(v), round(v, 1), abs(v), round(abs(v)), round(abs(v), 1)})
    return values | extra


def _parse(token: str) -> float | None:
    token = token.replace("−", "-").replace(",", "")
    try:
        return float(token)
    except ValueError:
        return None


def _matches(v: float, a: float) -> bool:
    """Same value up to the rounding a writer would naturally apply."""
    a = abs(a)
    if v != int(v):  # decimals must match to their written precision
        return abs(v - a) <= 0.051
    if round(a) == v:
        return True
    return a >= 1000 and abs(v - a) / a <= 0.005  # "about 12,400" for 12,437


def ungrounded_numbers(text: str, allowed: set[float]) -> list[str]:
    """Numbers in `text` that do not match any value from the model's data."""
    bad = []
    for match in _NUMBER.finditer(text):
        value = _parse(match.group())
        if value is None:
            continue
        v = abs(value)
        if v <= _ALWAYS_OK_MAX and v == int(v):
            continue
        if (0 <= v <= 24 or 1900 <= v <= 2100) and v == int(v):  # clock hours, years
            continue
        if any(_matches(v, a) for a in allowed):
            continue
        bad.append(match.group())
    return bad
