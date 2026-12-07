"""Pydantic models shared by the API, the impact engine and the agents."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field

ShortText = Annotated[str, Field(max_length=120)]


class CommuteMode(StrEnum):
    WALK = "walk"
    CYCLE = "cycle"
    TWO_WHEELER = "two_wheeler"
    CAR = "car"
    AUTO_RICKSHAW = "auto_rickshaw"
    BUS = "bus"
    METRO = "metro"
    WORK_FROM_HOME = "wfh"


class HomeSize(StrEnum):
    ONE_ROOM = "one_room"
    ONE_BHK = "1bhk"
    TWO_BHK = "2bhk"
    THREE_BHK = "3bhk"
    HOUSE = "house"


class HeatingFuel(StrEnum):
    NONE = "none"
    ELECTRIC = "electric"
    COAL_OR_WOOD = "coal_or_wood"
    KEROSENE = "kerosene"


class CookingFuel(StrEnum):
    LPG = "lpg"
    PNG = "png"
    INDUCTION = "induction"
    BIOMASS = "biomass"


class Location(BaseModel):
    name: ShortText
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    country: ShortText | None = None
    admin: ShortText | None = None


class HouseholdProfile(BaseModel):
    """What we need to know about a family to tailor advice. All fields have safe defaults."""

    adults: int = Field(default=2, ge=1, le=12)
    children: int = Field(default=0, ge=0, le=12)
    elderly: int = Field(default=0, ge=0, le=12)
    respiratory_condition: bool = Field(
        default=False, description="Anyone with asthma, COPD, or heart/lung disease"
    )
    pregnant: bool = False
    home_size: HomeSize = HomeSize.TWO_BHK
    has_air_purifier: bool = False
    purifier_cadr_m3h: float = Field(default=250, ge=0, le=2000)
    commute_mode: CommuteMode = CommuteMode.TWO_WHEELER
    commute_km_one_way: float = Field(default=8, ge=0, le=150)
    commute_departure_hour: int = Field(default=9, ge=0, le=23)
    outdoor_exercise_minutes: int = Field(default=30, ge=0, le=300)
    exercise_hour: int = Field(default=7, ge=0, le=23)
    heating_fuel: HeatingFuel = HeatingFuel.NONE
    cooking_fuel: CookingFuel = CookingFuel.LPG
    has_kitchen_exhaust: bool = False
    burns_incense_or_coils: bool = False
    burns_waste_or_leaves: bool = False
    budget: Literal["low", "medium", "high"] = "medium"
    # finer-grained routine (all optional, sensible defaults)
    commuting_adults: int = Field(default=1, ge=0, le=12, description="Adults who travel to work")
    children_attend_school: bool = True
    child_play_minutes: int = Field(default=60, ge=0, le=300)
    child_play_hour: int = Field(default=16, ge=0, le=23)
    elderly_walk_minutes: int = Field(default=30, ge=0, le=240)
    elderly_walk_hour: int = Field(default=6, ge=0, le=23)
    window_opening_hour: int = Field(
        default=8, ge=0, le=23, description="When the home is usually aired out"
    )

    @property
    def household_size(self) -> int:
        return self.adults + self.children + self.elderly

    @property
    def has_sensitive_members(self) -> bool:
        return bool(self.children or self.elderly or self.respiratory_condition or self.pregnant)


class HourlyPoint(BaseModel):
    time: str
    hour: int
    pm25: float
    pm10: float | None = None
    no2: float | None = None
    temperature_c: float | None = None
    wind_kmh: float | None = None


class AqiCategory(BaseModel):
    aqi: int
    label: str
    level: int = Field(description="0 (good) .. 5 (hazardous); drives UI colour tokens")
    india_label: str
    dominant_pollutant: Literal["pm25", "pm10"] = "pm25"


class TimeWindow(BaseModel):
    start_hour: int
    end_hour: int
    mean_pm25: float
    purpose: Literal["outdoor_activity", "ventilation", "avoid"]


class AirReport(BaseModel):
    location: Location
    source: str
    observed_at: str
    current_pm25: float
    current_pm10: float | None
    current_no2: float | None
    temperature_c: float | None
    wind_kmh: float | None
    category: AqiCategory
    cigarettes_per_day: float = Field(description="Berkeley Earth equivalence (22 µg/m³ ≈ 1/day)")
    hourly: list[HourlyPoint]
    best_outdoor_window: TimeWindow | None
    best_ventilation_window: TimeWindow | None
    worst_window: TimeWindow | None
    stagnant_air: bool = Field(description="Low wind: pollutants accumulate near the ground")
    pm25_24h_mean: float = Field(description="Mean of the next 24 h forecast")
    india_24h_label: str = Field(description="India NAQI band from 24-h means (official basis)")
    stale: bool = Field(default=False, description="Upstream failed; last good data shown")


class Impact(BaseModel):
    """Deterministic impact numbers. The LLM explains these; it never invents them."""

    exposure_reduction_pct: float = 0.0
    exposure_reduction_range: tuple[float, float] = Field(
        default=(0.0, 0.0), description="Sensitivity range across leaky/tight homes"
    )
    member_reductions: dict[str, float] = Field(
        default_factory=dict, description="member role -> % dose reduction"
    )
    daily_dose_avoided_ug: float = 0.0
    cigarettes_avoided_per_day: float = 0.0
    pm25_emissions_avoided_g_per_year: float = 0.0
    co2_avoided_kg_per_year: float = 0.0
    one_time_cost_inr: int = 0
    assumptions: list[str] = Field(default_factory=list)


class ActionCategory(StrEnum):
    ROUTINE = "routine"
    INDOOR = "indoor"
    SWAP = "swap"


class Action(BaseModel):
    id: str
    category: ActionCategory
    title: str
    how_to: str
    effort: Literal["easy", "moderate", "investment"]
    impact: Impact


class MemberExposure(BaseModel):
    role: Literal["commuter", "home_adult", "child", "elderly"]
    label: str
    count: int
    daily_dose_ug: float
    effective_pm25: float
    cigarettes_per_day: float


class BaselineExposure(BaseModel):
    """Household average (per person) plus a per-member breakdown."""

    daily_dose_ug: float
    effective_pm25: float
    cigarettes_per_day: float
    indoor_outdoor_ratio: float
    members: list[MemberExposure] = Field(default_factory=list)
    indoor_hourly: list[float] = Field(
        default_factory=list, description="Modelled home PM2.5 for each hour 0-23"
    )


class TimelineItem(BaseModel):
    time: str = Field(description="e.g. '07:00' or '07:00-09:00'")
    activity: str
    reason: str


class PlanNarrative(BaseModel):
    """Structured output the planner agent must return."""

    headline: str = Field(description="One-sentence verdict for today, plain language")
    health_note: str = Field(
        description="Advice specific to the sensitive members of this household"
    )
    timeline: list[TimelineItem] = Field(description="Today's low-exposure routine, 4-7 items")
    priority_action_ids: list[str] = Field(description="Up to 5 action ids, most impactful first")
    action_explanations: dict[str, str] = Field(
        description="action id -> 1-2 sentences on why it matters for THIS family, citing numbers"
    )
    community_tip: str = Field(description="One thing to do with neighbours / society / school")


class ActionExplanation(BaseModel):
    action_id: str
    explanation: str = Field(description="1-2 sentences on why it matters for THIS family")


class PlanDraft(BaseModel):
    """What the planner LLM returns.

    Same content as PlanNarrative, but without dict fields: the Gemini Developer API does
    not accept `additionalProperties` in response schemas.
    """

    headline: str = Field(description="One-sentence verdict for today, plain language")
    health_note: str = Field(
        description="Advice specific to the sensitive members of this household"
    )
    timeline: list[TimelineItem] = Field(description="Today's low-exposure routine, 4-7 items")
    priority_action_ids: list[str] = Field(description="Up to 5 action ids, most impactful first")
    action_explanations: list[ActionExplanation] = Field(
        description="One entry per chosen action id, citing the given numbers exactly"
    )
    community_tip: str = Field(description="One thing to do with neighbours / society / school")

    def to_narrative(self) -> PlanNarrative:
        return PlanNarrative(
            headline=self.headline,
            health_note=self.health_note,
            timeline=self.timeline,
            priority_action_ids=self.priority_action_ids,
            action_explanations={e.action_id: e.explanation for e in self.action_explanations},
            community_tip=self.community_tip,
        )


class PlanResponse(BaseModel):
    report: AirReport
    baseline: BaselineExposure
    actions: list[Action]
    narrative: PlanNarrative
    generated_by: Literal["gemini", "rules"]
    grounding_fixes: int = Field(
        default=0, description="LLM sentences replaced because they cited unverified numbers"
    )


class PlanRequest(BaseModel):
    location: Location
    profile: HouseholdProfile = Field(default_factory=HouseholdProfile)
    language: ShortText = "English"


class ImpactRequest(BaseModel):
    location: Location
    profile: HouseholdProfile = Field(default_factory=HouseholdProfile)
    action_ids: list[Annotated[str, Field(max_length=60)]] = Field(max_length=30)


class CombinedImpact(BaseModel):
    action_ids: list[str]
    baseline: BaselineExposure
    after: BaselineExposure
    impact: Impact


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: Annotated[str, Field(max_length=64)] | None = None
    location: Location
    profile: HouseholdProfile = Field(default_factory=HouseholdProfile)
    language: ShortText = "English"


class ChatResponse(BaseModel):
    session_id: str
    reply: str
