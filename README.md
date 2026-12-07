# SmogSense: a clean-air coach for smog season

> A GenAI assistant that helps families and communities get through severe winter smog
> and urban air pollution. It suggests **low-emission daily routines**, **indoor air fixes**
> and **sustainable alternatives** tailored to your location and household, and **shows
> the impact of every choice in numbers.**

Built for **Prompt Wars, Challenge 6**, with **Gemini 3.8 Flash**, **Google ADK**, FastAPI and React.

---

## Contents

- [Why SmogSense](#why-smogsense)
- [Features](#features)
- [How it works](#how-it-works)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Using the app](#using-the-app)
- [API reference](#api-reference)
- [Testing and quality](#testing-and-quality)
- [Deployment](#deployment)
- [Project structure](#project-structure)
- [Security, privacy and accessibility](#security-privacy-and-accessibility)
- [Data sources and methodology](#data-sources-and-methodology)
- [Limitations and roadmap](#limitations-and-roadmap)

---

## Why SmogSense

Generic advice like "avoid going out when AQI is high" doesn't tell a family **what to do,
when, and how much it helps**. SmogSense combines:

1. **Live, local air forecasts.** Hourly PM2.5, PM10, NO₂, wind and temperature for any
   place on Earth.
2. **A model of your household's day.** A 15-minute simulation of indoor and outdoor air
   for each family member: the commuter, the adult at home, the child at school and the
   grandparent on a morning walk.
3. **Gemini as the explainer, not the calculator.** Every number comes from a tested
   model. Gemini turns the numbers into a warm, personal plan in your language, and a
   grounding check rejects any sentence that cites a number the model didn't produce.

## Features

| | |
|---|---|
| 🌫️ **Live air report** | AQI gauge (US EPA, PM2.5 and PM10 with dominant pollutant), India NAQI on 24-h means, cigarette equivalent, stagnant-air warning, cleanest and worst windows |
| ⏱️ **Hour-by-hour plan** | When to exercise, let kids play, air out the home and commute, based on the actual forecast |
| 👨‍👩‍👧 **Who breathes what** | Modelled daily dose for each family member, now and with your chosen actions |
| 🏠 **Indoor air fixes** | Bedroom purifier placement, DIY filter fan, timed ventilation, weather-stripping, kitchen exhaust, smoke-free habits |
| 🌱 **Greener swaps** | Metro or bus, carpooling, cycling, one work-from-home day, clean heating and cooking, no waste burning, engine-off at signals |
| 📊 **Clear impact** | For each action: % dose cut **with an uncertainty range**, cigarettes avoided, kg CO₂ and g PM2.5 not emitted per year, cost, and who benefits most |
| ➕ **Honest totals** | Combined impact is re-simulated, never summed, so overlapping choices aren't double-counted. Trade-offs (like cycling raising your own dose) are shown |
| 💬 **Ask SmogSense** | Chat that uses tools for live air data, best time windows and impact estimates |
| 🌐 **Multilingual** | Plans and chat in English, Hindi, Bengali, Punjabi, Marathi, Tamil, Telugu and Urdu |
| 📍 **Anywhere** | Search any city or use your location (shown as a city name, never a street address) |
| ✅ **Numbers verified** | Every figure Gemini writes is checked against the model |
| 🛟 **Works without AI** | If Gemini is unavailable, a rule-based plan built on the same numbers is served |

## How it works

```mermaid
flowchart LR
    UI[React + Vite UI] -->|/api| API[FastAPI]
    API --> P[Providers<br/>Open-Meteo, Nominatim]
    API --> E[Impact engine<br/>15-min simulation,<br/>actions, emissions]
    API --> A[Google ADK agents]
    A --> G[Gemini 3.8 Flash]
    A -. tools .-> E
    A --> V[Grounding check]
```

1. **Air data.** The Open-Meteo CAMS forecast and weather, cached, retried, and served from
   the last good copy if the source is down.
2. **Simulation.** A dynamic indoor mass balance,
   `dC/dt = P·a·C_out + G(t)/V − (a + k + CADR/V)·C`, with cooking, incense and heaters at
   realistic times. Each family member follows their own timetable, and
   dose = concentration × breathing rate × time.
3. **Actions.** Pure `Scenario → Scenario` transformations. The impact is the difference
   between two simulations, computed for tight, typical and leaky homes to give a range.
4. **AI.** The ADK `smog_planner` writes a structured plan, and `smog_assistant` answers
   questions using four tools.
5. **Grounding.** Invented action ids are dropped, and sentences with unverified numbers
   are replaced with deterministic text.

Full details, including diagrams, maths, design decisions and trade-offs, are in
**[ARCHITECTURE.md](ARCHITECTURE.md)**.

## Quick start

### Prerequisites

- **Python 3.13** with [uv](https://docs.astral.sh/uv/)
- **Node.js 22+** and npm
- A **Gemini API key** from [Google AI Studio](https://aistudio.google.com/apikey).
  This is optional: without it the app runs in rule-based mode.

### 1. Clone and configure

```bash
git clone https://github.com/<your-account>/smogsense.git
cd smogsense
cp .env.example .env        # then put your GOOGLE_API_KEY in .env
```

### 2. Run the backend (port 8080)

```bash
cd backend
uv sync
uv run uvicorn smogsense.main:app --port 8080
```

### 3. Run the frontend (port 5173)

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. The Vite dev server forwards `/api` to the backend.

### One-container alternative (Docker)

```bash
docker build -t smogsense .
docker run -p 8080:8080 --env-file .env smogsense
# open http://localhost:8080
```

## Configuration

All settings are environment variables, read from `.env` in the repository root. See
[`.env.example`](.env.example).

| Variable | Default | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` | *(empty)* | Gemini key. Enables AI plans and chat |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Model used by both agents |
| `GOOGLE_MAPS_API_KEY` | *(empty)* | Reserved for the planned Google Air Quality provider |
| `CACHE_TTL_SECONDS` | `900` | Air-data cache lifetime |
| `HTTP_TIMEOUT_SECONDS` | `10` | Upstream request timeout |
| `RATE_LIMIT_PER_MINUTE` | `30` | POST requests per IP per minute |
| `CORS_ORIGINS` | localhost:5173 | Allowed browser origins (JSON list) |

## Using the app

1. **Tell us about your household.**
   - **Location:** search your city or click **Use my location**.
   - **Who lives there:** adults, children, elderly, and whether anyone has a health condition.
   - **Your home:** size, heating and cooking fuel, purifier, when you usually open windows.
   - **Routines:** commute, exercise, kids' play and the elderly's walk times.
2. Click **Build my clean-air plan**. An animated loader tracks the real steps: air data,
   simulation, the Gemini plan, and the impact total. The dashboard then appears complete.
3. **Read the dashboard:**
   - **AQI card:** today's verdict and the cleanest and worst hours.
   - **Today's plan:** a timeline written for your family.
   - **Next 24 hours:** outdoor PM2.5 against your modelled indoor air. Hover over it or use the arrow keys.
   - **Who breathes what:** each person's dose.
   - **What you can do:** tick actions to see the combined impact update.
4. **Ask SmogSense** anything, for example *"Is it safe for my kids to play outside this evening?"*

## API reference

| Method | Path | Body or query | Returns |
|---|---|---|---|
| `GET` | `/api/health` | – | Status, whether the LLM is enabled, model |
| `GET` | `/api/geocode` | `q` | Matching places |
| `GET` | `/api/reverse-geocode` | `lat`, `lon` | City-level place for coordinates |
| `POST` | `/api/conditions` | `Location` | `AirReport`: AQI, hourly forecast, windows |
| `POST` | `/api/plan` | `{location, profile, language}` | `PlanResponse`: report, per-member baseline, actions, narrative |
| `POST` | `/api/impact` | `{location, profile, action_ids}` | `CombinedImpact`: before and after, range, emissions, cost |
| `POST` | `/api/chat` | `{message, session_id?, location, profile, language}` | `{session_id, reply}` |

Interactive docs are at **http://127.0.0.1:8080/docs** while the backend is running. All
contracts are defined in [`backend/src/smogsense/models.py`](backend/src/smogsense/models.py).

## Testing and quality

```bash
# backend
cd backend
uv run pytest -q
uv run ruff check . && uv run ruff format --check .

# frontend
cd frontend
npm test
npm run typecheck
npm run lint
```

| Area | What's covered |
|---|---|
| Physics | Analytic steady state, purifier factor, mass conservation, source timing, airing, bedroom zone |
| Engine | Per-member composition, applicability, uncertainty ranges, exclusive groups, non-additive totals, emissions maths |
| AQI | EPA breakpoints, PM10 dominance, India bands, time windows |
| AI safety | Invented numbers caught, real numbers pass, Gemini-compatible schema |
| Resilience | Retries, stale-data fallback, LRU cache, reverse-geocode throttling and rounding |
| API | Validation (422), provider errors (502), LLM unavailable (503), rate limiting, security headers |
| UI | Components, loader, end-to-end flow with a mocked API, single impact fetch |

Tests never call Gemini or the real network.

## Deployment

The `Dockerfile` builds the frontend and serves it from FastAPI together with the API, all
in one container, ready for **Google Cloud Run**:

```bash
gcloud run deploy smogsense --source . --region asia-south1 \
  --allow-unauthenticated \
  --set-secrets GOOGLE_API_KEY=gemini-api-key:latest
```

Store the key in **Secret Manager**, never in the image.

## Project structure

```
.
├── backend/                     FastAPI + Google ADK (Python 3.13, uv)
│   ├── src/smogsense/
│   │   ├── main.py              routes, middleware, SPA hosting
│   │   ├── models.py            API contracts
│   │   ├── services.py          AirReport builder
│   │   ├── providers/           Open-Meteo, Nominatim, cache
│   │   ├── impact/              factors, AQI, simulation, action engine
│   │   └── agent/               prompts, ADK runtime, tools, grounding, fallback
│   └── tests/                   pytest suites
├── frontend/                    React 19 + Vite + TypeScript
│   └── src/
│       ├── styles/tokens.css    design tokens (single source of visual truth)
│       ├── components/          dashboard, loader, chart, chat, ui/ primitives
│       ├── hooks/ lib/ api/
│       └── test/                Vitest + Testing Library
├── ARCHITECTURE.md              system design in depth
├── CLAUDE.md                    guide for AI coding agents
├── Dockerfile                   single-container build
└── .env.example                 configuration template
```

## Security, privacy and accessibility

- **Secrets:** keys stay on the server, read from `.env` (gitignored) or a secret manager.
- **Hardening:**
  - validated and size-limited inputs
  - per-IP rate limiting
  - a Content Security Policy and other security headers
  - generic error messages that don't leak upstream details
  - XSS-safe chat rendering
- **AI guardrails:** answers stay on topic, never invent numbers and never diagnose, and
  user text is treated as data rather than instructions.
- **Privacy:**
  - Your household profile stays in your browser's local storage and isn't stored on the server.
  - "Use my location" resolves only to a city, from coordinates rounded to about 1 km.
- **Accessibility:**
  - semantic landmarks and a skip link
  - keyboard-navigable tabs and chart
  - live regions for chat, progress and impact
  - a table view of the chart
  - text labels alongside every AQI colour
  - colour-blind-safe chart colours
  - dark mode and reduced-motion support

## Data sources and methodology

| Source | Used for |
|---|---|
| [Open-Meteo](https://open-meteo.com/) (CAMS) | Air-quality and weather forecasts, place search |
| [OpenStreetMap Nominatim](https://nominatim.org/) | City name from coordinates |
| Berkeley Earth (2015) | 22 µg/m³ PM2.5 for a day ≈ 1 cigarette |
| US EPA Exposure Factors Handbook | Breathing rates by age and activity |
| US EPA AQI (2024 revision) and India CPCB NAQI | Air-quality index bands |
| ICCT / ARAI | Vehicle emission factors |
| Wiedinmyer et al. 2014, Akagi et al. 2011 | Waste and biomass burning emission factors |
| Liu et al. 2003 | Mosquito-coil particle emissions |

All impact figures are **screening-level estimates** for guidance. They are **not medical
advice**. Anyone with breathlessness or chest pain should seek medical care.

## Limitations and roadmap

**Limitations**
- The global forecast grid is about 40 km (about 11 km in Europe), so street-level hot
  spots aren't resolved.
- Costs, the grid carbon factor and some wording are tuned for India. Air data, timing and
  the physics work worldwide.
- Chat sessions and the rate limiter live in memory, one process each.

**Roadmap**
- **Google Air Quality API:** about 500 m detail backed by ground stations, through the
  existing provider interface.
- **Region settings:** local AQI scale, currency, grid carbon factor and wording, chosen
  from the location's country.
- **Persistence:** saved households and daily alerts using Firestore or Cloud Scheduler.
- **Cloud Run deployment** with Secret Manager.
