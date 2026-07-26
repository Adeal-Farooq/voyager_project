# VOYAGER — Bengaluru Multi-Modal Transit Navigator

Multi-modal transit route planning for Bengaluru, India. Combines GTFS bus data, metro, railway, walking, and ride-hailing options.

## Tech Stack

- **Backend**: Python 3.12, FastAPI, uvicorn (port 8000)
- **Frontend**: React 18, TypeScript, Vite (port 3000), Leaflet maps
- **Routing**: RAPTOR algorithm (primary), Graph-based fallback (legacy)
- **LLM**: OpenRouter / Gemini (optional — live pricing, place enrichment)

## Quick Start

### Backend
```powershell
cd VOYAGER
cp .env.example .env   # configure API keys
python -m uvicorn backend.main:app --reload --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npx vite --port 3000
```

### Run Tests
```powershell
$env:PYTHONPATH="."; python -m pytest tests/ -v
```

## Architecture

```
backend/
├── main.py                  # FastAPI entry point
├── core/                    # Config, database, spatial grid, perf logger
├── api/                     # Route planning, search endpoints
├── services/                # Transit service, GTFS loader, geocoding
├── models/                  # Pydantic request/response models
├── routing/                 # RAPTOR engine (primary routing)
├── app/journey/             # Journey builder, geometry, fares, instructions
├── app/services/            # Routing service, response converter
├── app/recommendation/      # Journey scoring, ranking, preference profiles
├── gtfs/                    # GTFS data loader and indices
├── engine/                  # Legacy graph-based router (fallback only)
└── agents/                  # LLM agents (langchain, pricing, reviews)

frontend/src/
├── App.tsx                  # Root with map, tabs, geolocation
├── pages/MainPage.tsx       # Orchestrator: search → results → map
├── components/
│   ├── AToBPanel.tsx        # Source/dest input + preferences
│   ├── RouteTimeline.tsx    # Journey cards + details panel
│   ├── MapView.tsx          # Leaflet map with route polylines
│   ├── JourneyCard.tsx      # Route summary card
│   ├── JourneyDetails.tsx   # Expanded journey with timeline
│   ├── ErrorDisplay.tsx     # Error/empty/no-routes states
│   ├── SearchPanel.tsx      # Place search for discovery
│   ├── NewsOverlay.tsx      # Travel advisories overlay
│   └── DiscoveryPanel.tsx   # Nearby places, reviews, hotels
├── types/index.ts           # TypeScript interfaces
├── services/api.ts          # API client
└── utils/helpers.ts         # Mode icons, colors, formatting
```

## Routing Engines

| Engine | Status | When Used |
|--------|--------|-----------|
| **RAPTOR** (primary) | Active | `ROUTING_ENGINE=raptor` (default) |
| **Graph** (legacy) | Fallback | `ROUTING_ENGINE=legacy`, or RAPTOR failure with `engine=auto` |

## Key Config

| Variable | Default | Description |
|----------|---------|-------------|
| `ROUTING_ENGINE` | `raptor` | `raptor`, `legacy`, or `auto` |
| `ROUTING_CACHE_TTL_SECONDS` | `600` | Route result cache TTL |
| `ROUTING_CACHE_MAX_SIZE` | `500` | Max cached routes |
| `DEBUG` | `false` | Enable debug mode |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | CORS origins (comma-separated) |

## API Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/routes/plan` | Primary route planning (RAPTOR engine) |
| GET | `/health` | Health check |
| GET | `/api/routing-stats` | Cache hit ratio, request count |
| POST | `/api/routing-cache-invalidate` | Clear route caches |
| GET | `/api/search/places` | Place search |

## Test Coverage

- `tests/test_routing.py` — 63 tests (RAPTOR, models, utils, walking, ranking, pipeline)
- `tests/test_journey_builder.py` — 52 tests (segments, geometry, fares, instructions, timeline)
- `tests/test_api_compatibility.py` — 23 tests (response schema, caching, backward compat)
- `tests/test_recommendation.py` — 31 tests (scoring, ranking, preferences, explanations)
- `tests/test_performance.py` — 29 tests (spatial grid, pre-indexed lookups, caches)
- `tests/test_gtfs.py` — Integration tests for GTFS data loading

Total: ~246 tests (all passing).

## Production Readiness Score: 7/10

### Strengths
- Clean RAPTOR routing with pre-indexed lookups
- Good test coverage (198 unit + performance, ~48 integration)
- Structured perf logging
- Spatial grid index (no external deps)
- CORS configurable via env var
- Parallel geometry building

### Weaknesses
- V1 legacy code not fully removed (engine/, transit_service.py, database.py)
- No authentication/rate limiting on API endpoints
- LLM API keys exposed in git history
- No production Docker health checks
- 40+ bare `except:` clauses mask errors
- Frontend uses inline styles (not CSS classes)
- TypeScript strict mode disabled
- No CI/CD pipeline
