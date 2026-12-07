"""FastAPI application: JSON API under /api plus the built React app (if present)."""

import logging
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from smogsense.agent.fallback import rules_narrative
from smogsense.agent.grounding import allowed_numbers
from smogsense.agent.runtime import (
    LlmUnavailableError,
    chat,
    generate_plan_narrative,
    ground_narrative,
)
from smogsense.config import get_settings
from smogsense.impact.engine import baseline_exposure, combine_actions, recommend_actions
from smogsense.models import (
    AirReport,
    ChatRequest,
    ChatResponse,
    CombinedImpact,
    ImpactRequest,
    Location,
    PlanRequest,
    PlanResponse,
)
from smogsense.providers import ProviderError, get_provider, get_reverse_geocoder
from smogsense.services import build_report

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("smogsense")

settings = get_settings()
app = FastAPI(title="SmogSense API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(self), camera=(), microphone=()",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' "
        "https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"
    ),
}

_hits: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def security_and_rate_limit(request: Request, call_next):
    request_id = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:12]
    started = time.perf_counter()
    if request.url.path.startswith("/api/") and request.method == "POST":
        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window = _hits[ip]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= settings.rate_limit_per_minute:
            return JSONResponse(
                {"detail": "Too many requests, please wait a minute."}, status_code=429
            )
        window.append(now)
    response = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
    response.headers["X-Request-ID"] = request_id
    if request.url.path.startswith("/api/"):
        log.info(
            "%s %s %s %.0fms rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - started) * 1000,
            request_id,
        )
    return response


async def _report(location: Location) -> AirReport:
    try:
        return await build_report(location)
    except ProviderError as exc:
        log.warning("air data unavailable: %s", exc)
        raise HTTPException(502, "Air-quality data is temporarily unavailable.") from exc


# ----------------------------------------------------------------------------- routes


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "llm": settings.llm_enabled, "model": settings.gemini_model}


@app.get("/api/geocode", response_model=list[Location])
async def geocode(q: str = Query(min_length=2, max_length=80)) -> list[Location]:
    try:
        return await get_provider().geocode(q.strip())
    except ProviderError as exc:
        raise HTTPException(502, "Location search is temporarily unavailable.") from exc


@app.get("/api/reverse-geocode", response_model=Location)
async def reverse_geocode(
    lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180)
) -> Location:
    """City-level name for the user's coordinates (used by "Use my location")."""
    try:
        return await get_reverse_geocoder().lookup(lat, lon)
    except ProviderError as exc:
        raise HTTPException(502, "Could not find a city name for your location.") from exc


@app.post("/api/conditions", response_model=AirReport)
async def conditions(location: Location) -> AirReport:
    return await _report(location)


@app.post("/api/plan", response_model=PlanResponse)
async def plan(req: PlanRequest) -> PlanResponse:
    report = await _report(req.location)
    baseline = baseline_exposure(req.profile, report)
    actions = recommend_actions(req.profile, report)
    rules = rules_narrative(report, req.profile, baseline, actions)
    narrative, source, fixes = rules, "rules", 0
    try:
        llm = await generate_plan_narrative(report, req.profile, baseline, actions, req.language)
        allowed = allowed_numbers(report, baseline, actions, req.profile)
        narrative, fixes = ground_narrative(llm, rules, allowed)
        source = "gemini"
    except LlmUnavailableError as exc:
        log.info("planner fallback: %s", exc)
    except Exception:  # model/network errors must never break the core experience
        log.exception("planner failed; using rule-based narrative")
    if not narrative.priority_action_ids:
        narrative = narrative.model_copy(update={"priority_action_ids": rules.priority_action_ids})
    return PlanResponse(
        report=report,
        baseline=baseline,
        actions=actions,
        narrative=narrative,
        generated_by=source,  # type: ignore[arg-type]
        grounding_fixes=fixes,
    )


@app.post("/api/impact", response_model=CombinedImpact)
async def impact(req: ImpactRequest) -> CombinedImpact:
    report = await _report(req.location)
    return combine_actions(req.profile, report, req.action_ids)


@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest) -> ChatResponse:
    try:
        session_id, reply = await chat(
            req.message, req.session_id, req.location, req.profile, req.language, user_id="web"
        )
    except LlmUnavailableError as exc:
        detail = (
            "The AI assistant is not configured on this server."
            if not settings.llm_enabled
            else "The assistant took too long to answer. Please try again."
        )
        raise HTTPException(503, detail) from exc
    except Exception as exc:
        log.exception("chat failed")
        raise HTTPException(502, "The assistant is unavailable right now. Try again.") from exc
    return ChatResponse(session_id=session_id, reply=reply)


# ----------------------------------------------------------------- static frontend

_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        candidate = (_DIST / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(_DIST):
            return FileResponse(candidate)
        return FileResponse(_DIST / "index.html")
