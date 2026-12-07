"""ADK agents + runners: the daily-plan generator and the tool-using chat assistant."""

import asyncio
import json
import logging
import os
import uuid
from functools import lru_cache

from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import ValidationError

from smogsense.agent.grounding import ungrounded_numbers
from smogsense.agent.prompts import PLANNER_INSTRUCTION, assistant_instruction
from smogsense.agent.tools import ASSISTANT_TOOLS
from smogsense.config import get_settings
from smogsense.models import (
    Action,
    AirReport,
    BaselineExposure,
    HouseholdProfile,
    Location,
    PlanDraft,
    PlanNarrative,
)

log = logging.getLogger(__name__)
APP_NAME = "smogsense"
PLANNER_TIMEOUT_S = 45
PLANNER_ATTEMPTS = 2
CHAT_TIMEOUT_S = 45


class LlmUnavailableError(RuntimeError):
    pass


def _ensure_env() -> None:
    settings = get_settings()
    if not settings.llm_enabled:
        raise LlmUnavailableError("GOOGLE_API_KEY is not configured")
    # google-genai (used by ADK) reads credentials from the process environment.
    os.environ.setdefault("GOOGLE_API_KEY", settings.google_api_key)
    os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "FALSE")


def _assistant_instruction(ctx: ReadonlyContext) -> str:
    location = ctx.state.get("location") or {}
    return assistant_instruction(
        language=ctx.state.get("language", "English"), city=location.get("name", "their city")
    )


@lru_cache
def _sessions() -> InMemorySessionService:
    return InMemorySessionService()


@lru_cache
def _planner_runner() -> Runner:
    agent = LlmAgent(
        name="smog_planner",
        model=get_settings().gemini_model,
        description="Builds a personalised low-exposure plan for today.",
        instruction=PLANNER_INSTRUCTION,
        output_schema=PlanDraft,
        # Structured rewriting of given numbers needs little reasoning: keep latency low.
        generate_content_config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
        ),
        include_contents="none",
    )
    return Runner(agent=agent, app_name=APP_NAME, session_service=_sessions())


@lru_cache
def _assistant_runner() -> Runner:
    agent = LlmAgent(
        name="smog_assistant",
        model=get_settings().gemini_model,
        description="Answers air-quality questions using live data and the impact model.",
        instruction=_assistant_instruction,
        tools=ASSISTANT_TOOLS,
        generate_content_config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
        ),
    )
    return Runner(agent=agent, app_name=APP_NAME, session_service=_sessions())


async def _final_text(
    runner: Runner, user_id: str, session_id: str, text: str, state_delta: dict | None = None
) -> str:
    message = types.Content(role="user", parts=[types.Part(text=text)])
    final = ""
    async for event in runner.run_async(
        user_id=user_id, session_id=session_id, new_message=message, state_delta=state_delta
    ):
        if event.is_final_response() and event.content and event.content.parts:
            final = "".join(p.text or "" for p in event.content.parts if not p.thought)
    return final.strip()


async def generate_plan_narrative(
    report: AirReport,
    profile: HouseholdProfile,
    baseline: BaselineExposure,
    actions: list[Action],
    language: str,
) -> PlanNarrative:
    _ensure_env()
    runner = _planner_runner()
    session = await _sessions().create_session(app_name=APP_NAME, user_id="planner")
    payload = {
        "language": language,
        "air_report": report.model_dump(exclude={"hourly"})
        | {"hourly_pm25": {p.time[11:16]: p.pm25 for p in report.hourly}},
        "household": profile.model_dump(),
        "baseline_exposure": baseline.model_dump(),
        "candidate_actions": [a.model_dump(exclude={"how_to"}) for a in actions],
    }
    message = json.dumps(payload)
    try:
        for attempt in range(PLANNER_ATTEMPTS):
            try:
                text = await asyncio.wait_for(
                    _final_text(runner, "planner", session.id, message), PLANNER_TIMEOUT_S
                )
                narrative = PlanDraft.model_validate_json(_strip_fences(text)).to_narrative()
                return sanitize_narrative(narrative, {a.id for a in actions})
            except ValidationError as exc:  # malformed JSON from the model: worth one retry
                log.warning("planner output invalid (attempt %d): %s", attempt + 1, exc)
            except TimeoutError as exc:
                raise LlmUnavailableError("Planner timed out") from exc
        raise LlmUnavailableError("Planner returned malformed output")
    finally:
        await _sessions().delete_session(
            app_name=APP_NAME, user_id="planner", session_id=session.id
        )


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0]
    return text


def ground_narrative(
    n: PlanNarrative, fallback: PlanNarrative, allowed: set[float]
) -> tuple[PlanNarrative, int]:
    """Replace any LLM text that cites numbers not present in the model's data."""
    fixes = 0

    def check(text: str, replacement: str) -> str:
        nonlocal fixes
        bad = ungrounded_numbers(text, allowed)
        if bad:
            fixes += 1
            log.info("grounding: replaced text citing %s", bad)
            return replacement
        return text

    timeline = [t for t in n.timeline if not ungrounded_numbers(t.reason + t.activity, allowed)]
    if len(timeline) < len(n.timeline):
        fixes += len(n.timeline) - len(timeline)
    if len(timeline) < 3:
        timeline = fallback.timeline
    explanations = {
        k: check(v, fallback.action_explanations.get(k, ""))
        for k, v in n.action_explanations.items()
    }
    grounded = n.model_copy(
        update={
            "headline": check(n.headline, fallback.headline),
            "health_note": check(n.health_note, fallback.health_note),
            "community_tip": check(n.community_tip, fallback.community_tip),
            "timeline": timeline,
            # keep a deterministic explanation for every action the model skipped
            "action_explanations": fallback.action_explanations | explanations,
        }
    )
    return grounded, fixes


def sanitize_narrative(n: PlanNarrative, valid_ids: set[str]) -> PlanNarrative:
    """Drop any action ids the model invented."""
    ids = [i for i in dict.fromkeys(n.priority_action_ids) if i in valid_ids][:5]
    explanations = {k: v for k, v in n.action_explanations.items() if k in valid_ids}
    return n.model_copy(update={"priority_action_ids": ids, "action_explanations": explanations})


async def chat(
    message: str,
    session_id: str | None,
    location: Location,
    profile: HouseholdProfile,
    language: str,
    user_id: str,
) -> tuple[str, str]:
    _ensure_env()
    sessions = _sessions()
    state = {
        "profile": profile.model_dump(mode="json"),
        "location": location.model_dump(mode="json"),
        "language": language,
    }
    session = None
    if session_id:
        session = await sessions.get_session(
            app_name=APP_NAME, user_id=user_id, session_id=session_id
        )
    if session is None:
        session = await sessions.create_session(
            app_name=APP_NAME, user_id=user_id, state=state, session_id=uuid.uuid4().hex
        )

    # state_delta keeps profile/location in sync if the user edited them in the UI.
    try:
        reply = await asyncio.wait_for(
            _final_text(_assistant_runner(), user_id, session.id, message, state),
            CHAT_TIMEOUT_S,
        )
    except TimeoutError as exc:
        raise LlmUnavailableError("Assistant timed out") from exc
    return session.id, reply or "Sorry, I couldn't come up with an answer. Please try again."
