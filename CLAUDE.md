# CLAUDE.md

Guidance for Claude Code (and other AI coding agents) working in this repository.
Read [ARCHITECTURE.md](ARCHITECTURE.md) for the full design.

## What this project is

**SmogSense** is a GenAI assistant that helps families get through severe winter smog. It
gives low-exposure routines, indoor air fixes and greener swaps, each with a quantified
impact. Backend: FastAPI + Google ADK + Gemini. Frontend: React + Vite.

## The one rule that matters most

**Code computes every number, and the LLM only explains numbers it was given.**

- Never ask Gemini to estimate an impact, a percentage or an emission. Add the calculation
  to the impact engine (`backend/src/smogsense/impact/`) instead.
- Every constant lives in `impact/factors.py`, with its source in a comment.
- LLM output goes through `agent/grounding.py`. Don't bypass `ground_narrative()` in `/api/plan`.
- The app must keep working without an LLM: `agent/fallback.py` builds the same plan from rules.

## Commands

Run from the repository root unless noted. The shell is Windows, using Git Bash or PowerShell.

```bash
# Backend (Python 3.13, uv)
cd backend
uv sync                                              # install
uv run uvicorn smogsense.main:app --port 8080        # run (no --reload, see gotchas)
uv run pytest -q                                     # unit + API tests
uv run ruff check . && uv run ruff format --check .  # lint and format

# Frontend (Node 22+)
cd frontend
npm install
npm run dev          # http://localhost:5173, proxies /api to 127.0.0.1:8080
npm test             # vitest
npm run typecheck    # tsc -b
npm run lint         # oxlint
npm run build        # production build into frontend/dist (served by FastAPI)
```

Before finishing any change, run **all four checks**: backend tests and lint, frontend
tests, and typecheck plus lint.

## Configuration

- Secrets live in a root `.env` (gitignored; copy `.env.example`). `GOOGLE_API_KEY` enables
  Gemini, and without it the app uses rule-based plans and chat returns 503.
- `GEMINI_MODEL` defaults to `gemini-3.8-flash`.
- Never commit `.env`, never print keys, and never put keys in frontend code.

## Conventions

### Backend
- All request and response shapes are Pydantic models in `models.py`. Keep
  `frontend/src/api/types.ts` in sync when you change them.
- Async I/O goes through `providers/`. Upstream failures raise `ProviderError`, and routes
  map them to generic 502 messages (no internal details).
- Ruff rules: E, F, I, B, UP, S, SIM, with line length 100.
- **Adding an action:** add an `ActionSpec` to `ACTION_SPECS` in `impact/engine.py` with an
  `applies` predicate and a pure `transform`. Use `exclusive_group` for mutually exclusive
  choices. Add a test in `tests/test_engine.py`. The UI, chat tools and grounding pick it
  up automatically.
- Simulation changes need a physics test in `tests/test_simulation.py`, for example an
  analytic steady state or mass conservation.

### Frontend
- **Styling uses design tokens only.** Use CSS variables from `src/styles/tokens.css`, never
  raw hex values or pixel sizes in components (except geometry inside SVG). New colours go
  into tokens, with dark-mode values as well.
- One CSS Module per component (`Component.module.css`).
- Shared primitives live in `components/ui/`: `Icon`, `Spinner`, `Skeleton`, `TypingDots`,
  `ProgressSteps`.
- The dashboard renders **only after all data is loaded** (`PlanLoader` covers loading).
  Don't reintroduce partial rendering.
- Accessibility is required:
  - labelled inputs and semantic landmarks
  - `aria-live` regions for changing content
  - focus order that matches the visual order (no CSS `order` on interactive elements)
  - a text label for every colour-coded meaning
- Render chat text with the safe formatter in `ChatPanel.tsx`, never `dangerouslySetInnerHTML`.

## Gotchas

- **Gemini response schemas can't contain dicts.** The Developer API rejects
  `additionalProperties`, so the planner uses `PlanDraft` (lists) and converts it to
  `PlanNarrative`. A test guards this (`test_llm_schema_has_no_additional_properties`).
- **Thinking level.** Agents use `ThinkingLevel.LOW`. The default made plans take about 31 s.
  Don't set temperature, top_p or top_k: Gemini 3.8 doesn't support them.
- **ADK 2.x:** `LlmAgent` accepts `output_schema` together with tools. Session state is
  passed through `state_delta` in `runner.run_async`.
- **Windows and `uvicorn --reload`:** the reloader can leave an orphaned worker holding port
  8080. Run without `--reload`, and restart by hand after backend edits.
- **Port 8000** may be used by other local projects, so this backend uses **8080**.
- **Nominatim** (reverse geocoding) allows at most 1 request per second and needs an
  identifying User-Agent. Both are handled in `providers/reverse.py`.
- **Tests never call Gemini or the network.** `conftest.py` clears `GOOGLE_API_KEY`, and
  HTTP is mocked with respx. Keep it that way.
- **jsdom gaps:** `ResizeObserver` is stubbed in `src/test/setup.ts`, and `element.scrollTo`
  is called with optional chaining.

## Where things are

| Need to… | Look in |
|---|---|
| Change exposure physics | `backend/src/smogsense/impact/simulation.py` |
| Add or tune an action | `backend/src/smogsense/impact/engine.py` (`ACTION_SPECS`) |
| Change a constant or source | `backend/src/smogsense/impact/factors.py` |
| Change AQI or windows | `backend/src/smogsense/impact/aqi.py` |
| Edit prompts or guardrails | `backend/src/smogsense/agent/prompts.py` |
| Change chat tools | `backend/src/smogsense/agent/tools.py` |
| Add an endpoint | `backend/src/smogsense/main.py` + `models.py` + `frontend/src/api/` |
| Change colours, type or spacing | `frontend/src/styles/tokens.css` |
| Change the loading experience | `frontend/src/components/PlanLoader.tsx` |
